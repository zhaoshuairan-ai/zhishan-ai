"""企业版「智膳云供」供应链协同接口。"""
from __future__ import annotations

from flask import Blueprint, current_app, g, request

from ..models import SupplyInvite, User
from ..services import supply_service
from ..utils.errors import APIError, ForbiddenError, ValidationError
from ..utils.response import ok
from ..utils.security import issue_session, login_required, verify_password
from .common import json_body

bp = Blueprint("supply", __name__)


def _int_arg(name: str) -> int | None:
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValidationError(f"{name} 必须是整数")
    return value


def _scope_arg(*, default_role: str | None = None):
    """从登录 Token 解析作用域；query 中的 role/ID 只能作为一致性断言。

    default_role 仅为旧调用保留，不再参与身份决定，避免 query 参数越权。
    """
    requested_role = request.args.get("role") or None
    try:
        scope = supply_service.resolve_scope_for_user(
            getattr(g, "current_user", None),
            role=requested_role,
            store_id=_int_arg("store_id"),
            supplier_id=_int_arg("supplier_id"),
        )
    except APIError:
        g.supply_forbidden = {
            "requested_role": requested_role,
            "path": request.path,
            "method": request.method,
        }
        raise
    g.supply_scope = scope
    return scope


@bp.after_request
def _audit_forbidden(response):
    """越权 403 统一写入审计，且不因审计失败覆盖原始错误。"""
    if response.status_code != 403 or not request.path.startswith("/api/supply"):
        return response
    try:
        actor = _actor()
        scope = getattr(g, "supply_scope", None)
        forbidden = getattr(g, "supply_forbidden", {}) or {}
        supply_service.record_audit(
            actor=actor,
            action="forbidden",
            scope=scope,
            role=scope.role if scope else (actor.get("role") or "unknown"),
            object_type="endpoint",
            object_no=f"{request.method} {request.path}"[:120],
            result="failed",
            detail=forbidden.get("detail")
            or (
                f"越权访问被拒绝：账号角色 {actor.get('role') or '未绑定'}，"
                f"请求角色 {forbidden.get('requested_role') or '未指定'}"
            ),
        )
    except Exception:  # noqa: BLE001 - 审计失败不覆盖原始 403
        from ..extensions import db

        db.session.rollback()
    return response


def _actor() -> dict:
    actor = supply_service.actor_from_user(getattr(g, "current_user", None))
    actor["ip"] = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()
    actor["user_agent"] = request.headers.get("User-Agent", "")
    return actor


def _ids_from(payload: dict) -> list[int]:
    request_ids = payload.get("request_ids")
    if not isinstance(request_ids, list):
        raise ValidationError("request_ids 必须是数组")
    ids: list[int] = []
    for value in request_ids:
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            raise ValidationError("request_ids 必须全部为数字")
    return ids


def _login_payload(user, *, demo_detail: str = "", record: bool = True) -> dict:
    token, session = issue_session(user)
    identity = supply_service.identity_for_user(user)
    if record:
        supply_service.record_login(
            user,
            ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
            detail=demo_detail or "",
            user_agent=request.headers.get("User-Agent", ""),
        )
    return {
        "token": token,
        "expires_at": session.expires_at.isoformat() + "Z",
        "user": user.to_public(),
        "session": identity,
    }


def _assert_portal_role(user: User, portal: str) -> None:
    """校验入口与账号角色；尚未绑定企业身份的普通账号允许进入引导页。"""
    if portal == "admin":
        if user.role != "admin":
            raise ForbiddenError("该账号不是管理员账号，不能进入指挥台")
        return
    if portal not in ("store", "supplier"):
        raise ValidationError("portal 只能是 store、supplier 或 admin")
    if user.role == "admin":
        raise ForbiddenError("管理员账号只能进入指挥台，不能切换为企业门店/供货商身份")
    if user.supply_role and user.supply_role != portal:
        raise ForbiddenError(
            f"该账号已绑定为「{supply_service.SUPPLY_ROLE_LABELS.get(user.supply_role, user.supply_role)}」，不能从其他入口进入"
        )


def _auto_portal_for_user(user: User, invite_code: str) -> str:
    """统一登录入口：按企业账号角色自动分流；未绑定账号按邀请码/上次入口选择引导端。"""
    if user.role == "admin":
        return "admin"
    if user.supply_role in ("store", "supplier"):
        return user.supply_role
    normalized_code = (invite_code or "").strip().upper()
    if normalized_code.startswith("SUP-"):
        return "supplier"
    if normalized_code.startswith("ST-"):
        return "store"
    remembered = (user.enterprise_portal or "").strip().lower()
    if remembered in ("store", "supplier"):
        return remembered
    return "store"


@bp.get("/supply/auth/config")
def supply_auth_config():
    return ok(
        {
            "demo_mode": bool(current_app.config.get("SUPPLY_DEMO_MODE", False)),
            "portals": [
                {"key": "store", "label": "门店端"},
                {"key": "supplier", "label": "供货商端"},
                {"key": "admin", "label": "指挥台"},
            ],
        }
    )


@bp.post("/supply/auth/register")
def supply_register():
    """门店 / 供货商自助注册，注册即获得对应企业身份，无需指挥台审批。"""
    result = supply_service.register_enterprise_account(
        json_body(),
        ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
    )
    return ok(
        _login_payload(result["user"]),
        "企业账号注册成功，已进入对应工作台",
        201,
    )


@bp.post("/supply/auth/login")
def supply_login():
    """统一企业登录：portal=auto 时按账号角色自动进入门店端/供货商端/指挥台。"""
    payload = json_body()
    portal = str(payload.get("portal") or "").strip().lower()
    if portal not in ("store", "supplier", "admin", "auto"):
        raise ValidationError("请选择企业账号登录入口")
    username = str(payload.get("username") or "").strip()
    password = str(payload.get("password") or "")
    if not username or not password:
        raise ValidationError("请输入账号和密码")
    user = User.query.filter_by(username=username).first()
    if user is None or not verify_password(user.password_hash, password):
        raise APIError("账号或密码错误", code=40101, status=401)
    if not user.is_active:
        raise ForbiddenError("该账号已被停用")

    invite_code = str(payload.get("invite_code") or "").strip()
    if portal == "auto":
        portal = _auto_portal_for_user(user, invite_code)
    _assert_portal_role(user, portal)

    if portal == "admin":
        if invite_code:
            raise ValidationError("指挥台不需要邀请码，请使用管理员账号登录")
        return ok(_login_payload(user), "已进入指挥台")

    # 账号尚未拥有企业角色：这是“未绑定”入口，不能自动分配默认门店/网络。
    # 只有用户主动提交有效 ST/SUP 邀请码时才写入企业角色和绑定关系。
    if not user.supply_role:
        if invite_code:
            result = supply_service.bind_enterprise_account(
                user,
                {
                    "mode": portal,
                    "invite_code": invite_code,
                    "store_name": str(payload.get("store_name") or "").strip(),
                    "contact_name": str(payload.get("contact_name") or "").strip(),
                    "phone": str(payload.get("phone") or "").strip(),
                },
                ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
            )
            return ok(
                {**_login_payload(user), "session": result["session"], "binding_message": result["message"]},
                result["message"],
            )
        from ..extensions import db

        user.enterprise_portal = portal
        db.session.commit()
        return ok(
            _login_payload(user, demo_detail="未绑定企业账号进入引导页"),
            f"已进入{ {'store': '门店端', 'supplier': '供货商端'}[portal] }，请先绑定门店/供货网络",
        )

    # 已绑定角色但缺少 ID（历史脏数据）：仍走引导，且不签发任何数据权限。
    if portal == "store" and not user.store_id:
        if invite_code:
            result = supply_service.bind_enterprise_account(
                user,
                {"mode": "store", "invite_code": invite_code},
                ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
            )
            return ok({**_login_payload(user), "session": result["session"]}, result["message"])
        return ok(_login_payload(user), "该账号尚未绑定门店，请先输入 ST 邀请码")
    if portal == "supplier" and not user.supplier_id:
        if invite_code:
            result = supply_service.bind_enterprise_account(
                user,
                {"mode": "supplier", "invite_code": invite_code},
                ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
            )
            return ok({**_login_payload(user), "session": result["session"]}, result["message"])
        return ok(_login_payload(user), "该账号尚未绑定供货网络，请先输入 SUP 邀请码")

    if invite_code:
        if portal == "store":
            scope = supply_service.resolve_scope_for_user(user, role="store")
            normalized_code = invite_code.strip().upper()
            invite = SupplyInvite.query.filter_by(code=normalized_code).first()
            if invite is not None and invite.code_type == "supplier":
                # SUP 码用于向供货商提交申请，需要对方同意后才绑定。
                supply_service.apply_store_binding(
                    {"store_id": user.store_id, "invite_code": normalized_code},
                    scope=scope,
                    actor=supply_service.actor_from_user(user),
                )
            else:
                supply_service.join_collaboration(
                    store_id=int(user.store_id),
                    invite_code=invite_code,
                    scope=scope,
                    actor=supply_service.actor_from_user(user),
                )
        elif portal == "supplier":
            scope = supply_service.resolve_scope_for_user(user, role="supplier")
            supply_service.join_supplier_network(
                invite_code=invite_code,
                scope=scope,
                actor=supply_service.actor_from_user(user),
            )

    return ok(_login_payload(user), f"已进入{ {'store': '门店端', 'supplier': '供货商端', 'admin': '指挥台'}[portal] }")


@bp.get("/supply/session")
@login_required
def supply_session():
    return ok(supply_service.identity_for_user(g.current_user))


@bp.post("/supply/onboarding/bind")
@login_required
def supply_onboarding_bind():
    """未绑定账号使用 ST/SUP 邀请码完成企业绑定。"""
    result = supply_service.bind_enterprise_account(
        g.current_user,
        json_body(),
        ip=request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip(),
    )
    return ok(result, result["message"])


@bp.patch("/supply/profile/contact")
@login_required
def supply_contact_profile():
    """按当前角色更新联系人/电话/时间/备注；敏感字段由服务层拒绝并审计。"""
    scope = _scope_arg()
    result = supply_service.update_contact_profile(g.current_user, json_body(), scope=scope)
    return ok(result, "联系资料已更新")


@bp.post("/supply/binding/request-unbind")
@login_required
def supply_request_unbind():
    scope = _scope_arg()
    result = supply_service.request_enterprise_unbind(g.current_user, json_body(), scope=scope)
    return ok(result, result["message"])


@bp.get("/supply/binding/requests")
@login_required
def supply_binding_requests():
    """门店看本店、供货商看本网络、总部看全部的解绑/调整申请。"""
    return ok(
        supply_service.list_binding_requests(
            status=request.args.get("status", ""),
            scope=_scope_arg(),
            user=g.current_user,
        )
    )


@bp.post("/supply/binding/approval-mode")
@login_required
def set_supply_binding_approval_mode():
    payload = json_body()
    result = supply_service.set_binding_approval_mode(
        str(payload.get("approval_mode") or ""),
        user=g.current_user,
        scope=_scope_arg(default_role="admin"),
    )
    return ok(result, result["message"])


@bp.post("/supply/binding/requests/demo")
@login_required
def supply_demo_binding_request():
    """指挥台演示入口：一键生成/重置一条待审批解绑申请。"""
    result = supply_service.ensure_demo_binding_request(
        user=g.current_user,
        scope=_scope_arg(default_role="admin"),
    )
    return ok(result, result["message"], 201 if result.get("created") else 200)


@bp.post("/supply/binding/requests/<int:request_id>/withdraw")
@login_required
def withdraw_supply_binding_request(request_id: int):
    result = supply_service.withdraw_binding_request(
        request_id,
        user=g.current_user,
        scope=_scope_arg(),
    )
    return ok(result, result["message"])


@bp.post("/supply/binding/requests/<int:request_id>/review")
@login_required
def review_supply_binding_request(request_id: int):
    payload = json_body()
    result = supply_service.review_binding_request(
        request_id,
        str(payload.get("decision") or ""),
        note=str(payload.get("review_note") or ""),
        user=g.current_user,
        scope=_scope_arg(default_role="admin"),
    )
    return ok(result, result["message"])


@bp.post("/supply/binding/requests/<int:request_id>/comment")
@login_required
def comment_supply_binding_request(request_id: int):
    payload = json_body()
    result = supply_service.comment_binding_request(
        request_id,
        note=str(payload.get("supplier_note") or ""),
        user=g.current_user,
        scope=_scope_arg(),
    )
    return ok(result, result["message"])


@bp.get("/supply/binding/details")
@login_required
def supply_binding_details():
    session = supply_service.identity_for_user(g.current_user)
    return ok(
        {
            "session": session,
            "store_immutable": ["门店名称", "门店ID", "绑定供货网络"],
            "supplier_immutable": ["供货网络ID", "绑定门店关系"],
            "admin_immutable": ["角色", "指挥台权限"],
            "unbind_supported": session.get("role") in ("store", "supplier"),
        }
    )


@bp.post("/supply/auth/demo-login")
def supply_demo_login():
    """企业登录页的一键演示入口：只创建预置演示账号会话，不触碰正式账号数据。"""
    if not current_app.config.get("SUPPLY_DEMO_MODE", False):
        raise ForbiddenError("当前部署已关闭评委演示模式，请使用正式企业账号登录")
    payload = json_body()
    portal = str(payload.get("portal") or "").strip().lower()
    if portal not in ("store", "supplier", "admin"):
        raise ValidationError("演示身份只能是门店端、供货商端或指挥台")
    user = supply_service.demo_user_for(portal)
    return ok(
        _login_payload(
            user,
            demo_detail=f"企业登录页一键演示：以{ {'store': '门店端', 'supplier': '供货商端', 'admin': '指挥台'}[portal] }会话进入",
            # 指挥台演示登录不额外写审计：种子已含 5 条登录基线，
            # 避免评委点“一键演示”后累计从 49 漂到 50。
            record=portal != "admin",
        ),
        "演示会话已创建",
    )


@bp.post("/supply/auth/demo-session")
@login_required
def supply_demo_session():
    """仅演示账号 / 管理员可创建角色演示会话。

    普通 C 端账号即使知道接口地址也不能绕过入口权限；拒绝时由
    supply 蓝图的 after_request 统一写入 forbidden 审计。
    """
    payload = json_body()
    portal = str(payload.get("portal") or "").strip().lower()
    if not current_app.config.get("SUPPLY_DEMO_MODE", False):
        raise ForbiddenError("当前部署已关闭评委演示模式，请使用正式账号登录")

    actor_user = g.current_user
    is_demo_actor = bool(getattr(actor_user, "is_demo", False))
    is_admin_actor = getattr(actor_user, "role", "") == "admin"
    if not (is_demo_actor or is_admin_actor):
        g.supply_forbidden = {
            "requested_role": portal,
            "detail": (
                "普通账号尝试创建企业演示会话，已拒绝："
                "一键演示仅对演示账号或管理员开放，请使用企业账号/邀请码登录"
            ),
        }
        raise ForbiddenError(
            "普通账号不能使用一键演示，请使用企业账号密码或有效邀请码登录企业版"
        )

    user = supply_service.demo_user_for(portal, store_id=payload.get("store_id"))
    return ok(
        _login_payload(user, demo_detail=f"评委演示模式：以{ {'store': '门店端', 'supplier': '供货商端', 'admin': '指挥台'}[portal] }会话进入"),
        "评委演示会话已创建",
    )


@bp.get("/supply/dashboard")
@login_required
def supply_dashboard():
    scope = _scope_arg(default_role="supplier")
    # 指挥台总览/审计页会被频繁刷新；不把看板刷新写成审计事件，
    # 避免累计条数在总览与审计页之间因访问顺序漂移。详情查看仍单独写审计。
    if scope.role != "admin":
        supply_service.record_view(_actor(), scope)
    return ok(supply_service.get_dashboard(scope))


@bp.get("/supply/ai-insights")
@login_required
def supply_ai_insights():
    return ok(supply_service.get_ai_insights(_scope_arg(default_role="supplier")))


@bp.get("/supply/stores")
@login_required
def supply_stores():
    return ok({"items": supply_service.list_stores(_scope_arg(default_role="supplier"))})


@bp.get("/supply/inventory")
@login_required
def supply_inventory():
    return ok(
        {
            "items": supply_service.list_inventory(
                store_id=_int_arg("store_id"),
                scope=_scope_arg(default_role="supplier"),
            )
        }
    )


@bp.patch("/supply/inventory/<int:inventory_id>/expiry")
@login_required
def update_supply_inventory_expiry(inventory_id: int):
    item = supply_service.update_inventory_expiry(
        inventory_id,
        json_body(),
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok({"inventory": item}, "批次到期日已更新")


@bp.get("/supply/requests")
@login_required
def supply_requests():
    return ok(
        {
            "items": supply_service.list_requests(
                status=request.args.get("status", ""),
                query=request.args.get("query", ""),
                scope=_scope_arg(default_role="supplier"),
            )
        }
    )


@bp.post("/supply/requests")
@login_required
def create_supply_request():
    item = supply_service.create_request(
        json_body(), scope=_scope_arg(default_role="store"), actor=_actor()
    )
    return ok({"request": item}, "要货需求已提交", 201)


@bp.put("/supply/requests/<int:request_id>")
@login_required
def update_supply_request(request_id: int):
    item = supply_service.update_request(
        request_id,
        json_body(),
        scope=_scope_arg(default_role="store"),
        actor=_actor(),
    )
    return ok({"request": item}, "要货需求已更新")


@bp.post("/supply/requests/<int:request_id>/ingredient-review")
@login_required
def review_supply_custom_ingredient(request_id: int):
    payload = json_body()
    result = supply_service.review_custom_ingredient(
        request_id,
        str(payload.get("decision") or ""),
        note=str(payload.get("review_note") or ""),
        scope=_scope_arg(default_role="admin"),
        actor=_actor(),
    )
    return ok(result, result["message"])


@bp.delete("/supply/requests/<int:request_id>")
@login_required
def withdraw_supply_request(request_id: int):
    result = supply_service.withdraw_request(
        request_id, scope=_scope_arg(default_role="store"), actor=_actor()
    )
    return ok(result, "要货需求已撤回")


@bp.post("/supply/requests/batch-accept")
@login_required
def batch_accept_supply_requests():
    payload = json_body()
    result = supply_service.batch_accept(
        _ids_from(payload),
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    message = f"已确认接单 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条需人工处理"
    return ok(result, message)


@bp.post("/supply/requests/<int:request_id>/accept")
@login_required
def accept_supply_request(request_id: int):
    item = supply_service.accept_request(
        request_id,
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok({"request": item}, "已确认接单，进入备货队列")


@bp.post("/supply/requests/batch-allocate")
@login_required
def batch_allocate_supply_requests():
    payload = json_body()
    result = supply_service.batch_allocate(
        _ids_from(payload),
        payload,
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    message = f"已确认配货 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条需人工处理"
    return ok(result, message)


@bp.post("/supply/requests/batch-ship")
@login_required
def batch_ship_supply_requests():
    payload = json_body()
    result = supply_service.batch_ship(
        _ids_from(payload),
        payload,
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    message = f"已发货 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条未处理"
    return ok(result, message)


@bp.post("/supply/requests/<int:request_id>/allocate")
@login_required
def allocate_supply_request(request_id: int):
    item = supply_service.allocate_request(
        request_id,
        json_body(required=False),
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok({"request": item}, "配货信息已确认，等待发货")


@bp.post("/supply/requests/<int:request_id>/ship")
@login_required
def ship_supply_request(request_id: int):
    item = supply_service.ship_request(
        request_id,
        json_body(required=False),
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok({"request": item}, "批次已发货，物流信息已同步")


@bp.post("/supply/requests/<int:request_id>/logistics")
@login_required
def update_supply_logistics(request_id: int):
    item = supply_service.update_logistics_info(
        request_id,
        json_body(required=False),
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok({"request": item}, "物流信息已补录，订单状态与历史轨迹不变")


@bp.post("/supply/requests/<int:request_id>/receive")
@login_required
def receive_supply_request(request_id: int):
    item = supply_service.receive_request(
        request_id,
        json_body(required=False),
        scope=_scope_arg(default_role="store"),
        actor=_actor(),
    )
    return ok({"request": item}, "门店已签收")


@bp.get("/supply/collaboration")
@login_required
def supply_collaboration():
    return ok(supply_service.get_collaboration(scope=_scope_arg()))


@bp.post("/supply/collaboration/store/join")
@login_required
def join_store_collaboration():
    payload = json_body()
    try:
        store_id = int(payload.get("store_id"))
    except (TypeError, ValueError):
        raise ValidationError("store_id 必须是整数")
    scope = _scope_arg(default_role="store")
    actor = _actor()
    try:
        result = supply_service.join_collaboration(
            store_id=store_id,
            invite_code=str(payload.get("invite_code") or ""),
            scope=scope,
            actor=actor,
        )
    except APIError as exc:
        supply_service.record_audit(
            actor=actor,
            action="join_store",
            scope=scope,
            result="failed",
            object_type="invite",
            object_no=str(payload.get("invite_code") or "")[:100],
            detail=f"门店绑定失败：{exc.message}",
        )
        raise
    return ok(result, result.get("message") or "已加入企业协同")


# 旧版门店邀请码入口保留兼容，统一要求 ST-XXXX。
@bp.post("/supply/collaboration/join")
@login_required
def join_supply_collaboration():
    payload = json_body()
    try:
        store_id = int(payload.get("store_id"))
    except (TypeError, ValueError):
        raise ValidationError("store_id 必须是整数")
    result = supply_service.join_collaboration(
        store_id=store_id,
        invite_code=str(payload.get("invite_code") or ""),
        scope=_scope_arg(default_role="store"),
        actor=_actor(),
    )
    return ok(result, result.get("message") or "已加入企业协同")


@bp.get("/supply/suppliers/search")
@login_required
def search_supply_suppliers():
    """门店搜索可申请的供货网络；仅返回公开联络信息。"""
    return ok(
        {
            "items": supply_service.search_suppliers(
                request.args.get("keyword", ""),
                scope=_scope_arg(default_role="store"),
            )
        }
    )


@bp.post("/supply/collaboration/store/apply")
@login_required
def apply_store_binding():
    result = supply_service.apply_store_binding(
        json_body(),
        scope=_scope_arg(default_role="store"),
        actor=_actor(),
    )
    return ok(result, result.get("message") or "绑定申请已提交")


@bp.post("/supply/collaboration/store/application/cancel")
@login_required
def cancel_store_binding_application():
    result = supply_service.cancel_store_application(
        scope=_scope_arg(default_role="store"),
        actor=_actor(),
    )
    return ok(result, result.get("message") or "绑定申请已撤销")


@bp.get("/supply/store-applications")
@login_required
def supply_store_applications():
    return ok(
        supply_service.list_store_applications(
            scope=_scope_arg(default_role="supplier"),
            status=request.args.get("status", "pending"),
            actor=_actor(),
        )
    )


@bp.post("/supply/store-applications/<int:application_id>/approve")
@login_required
def approve_store_binding_application(application_id: int):
    result = supply_service.review_store_application(
        application_id,
        approve=True,
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
        review_note=str(json_body().get("review_note") or ""),
    )
    return ok(result, result.get("message") or "已同意门店绑定")


@bp.post("/supply/store-applications/<int:application_id>/reject")
@login_required
def reject_store_binding_application(application_id: int):
    result = supply_service.review_store_application(
        application_id,
        approve=False,
        scope=_scope_arg(default_role="supplier"),
        actor=_actor(),
        review_note=str(json_body().get("review_note") or ""),
    )
    return ok(result, result.get("message") or "已拒绝门店绑定")


@bp.post("/supply/collaboration/supplier/join")
@login_required
def join_supplier_network():
    payload = json_body()
    scope = _scope_arg(default_role="supplier")
    actor = _actor()
    try:
        result = supply_service.join_supplier_network(
            invite_code=str(payload.get("invite_code") or ""),
            scope=scope,
            actor=actor,
        )
    except APIError as exc:
        supply_service.record_audit(
            actor=actor,
            action="join_supplier",
            scope=scope,
            result="failed",
            object_type="invite",
            object_no=str(payload.get("invite_code") or "")[:100],
            detail=f"供货网络绑定失败：{exc.message}",
        )
        raise
    return ok(result, result.get("message") or "已绑定供货网络")


@bp.get("/supply/invites")
@login_required
def supply_invites():
    return ok(
        supply_service.list_invites(
            scope=_scope_arg(default_role="admin"),
            code_type=request.args.get("code_type", ""),
            status=request.args.get("status", ""),
            actor=_actor(),
        )
    )


@bp.post("/supply/invites")
@login_required
def create_supply_invite():
    result = supply_service.create_invite(
        json_body(),
        scope=_scope_arg(default_role="admin"),
        actor=_actor(),
    )
    return ok(result, "邀请码已生成", 201)


@bp.post("/supply/invites/<int:invite_id>/refresh")
@login_required
def refresh_supply_invite(invite_id: int):
    body = request.get_json(silent=True) or {}
    result = supply_service.refresh_invite(
        invite_id,
        scope=_scope_arg(default_role="admin"),
        actor=_actor(),
        reset=str(body.get("reset") or "both"),
    )
    message = {
        "expiry": "有效期已重置为 7 天，邀请码与已绑定关系保持不变",
        "uses": "使用余量已重置，邀请码与已绑定关系保持不变",
        "both": "有效期与余量已重置，已绑定门店/网络保持不变",
    }.get(result.get("reset", "both"), "邀请码已重置")
    return ok(result, message)


@bp.post("/supply/invites/<int:invite_id>/revoke")
@login_required
def revoke_supply_invite(invite_id: int):
    result = supply_service.revoke_invite(
        invite_id,
        scope=_scope_arg(default_role="admin"),
        actor=_actor(),
    )
    return ok(result, "邀请码已作废")


@bp.post("/supply/view-audit")
@login_required
def audit_supply_view():
    payload = json_body()
    item = supply_service.record_object_view(
        _actor(),
        _scope_arg(default_role="supplier"),
        object_type=str(payload.get("object_type") or ""),
        object_id=payload.get("object_id"),
        object_no=str(payload.get("object_no") or ""),
        detail=str(payload.get("detail") or ""),
    )
    return ok({"audit": item.to_public()}, "查看已记录")


@bp.get("/supply/audit-logs")
@login_required
def supply_audit_logs():
    return ok(
        supply_service.list_audit_logs(
            scope=_scope_arg(default_role="admin"),
            role=request.args.get("audit_role", ""),
            scope_type=request.args.get("scope_type", ""),
            store_id=_int_arg("store_id"),
            action=request.args.get("action", ""),
            result=request.args.get("result", ""),
            date_from=request.args.get("date_from"),
            date_to=request.args.get("date_to"),
            keyword=request.args.get("keyword", ""),
            page=_int_arg("page") or 1,
            per_page=_int_arg("per_page") or 20,
        )
    )


@bp.delete("/supply/collaboration/stores/<int:store_id>")
@login_required
def remove_supply_bound_store(store_id: int):
    result = supply_service.unbind_store(
        store_id,
        _scope_arg(default_role="supplier"),
        actor=_actor(),
    )
    return ok(result, "门店绑定已移除")


@bp.get("/supply/admin/unbound-accounts")
@login_required
def supply_unbound_accounts():
    if g.current_user.role != "admin":
        raise ForbiddenError("只有指挥台可以查看待分配账号")
    return ok({"accounts": supply_service.list_unbound_accounts()})


@bp.post("/supply/admin/assign-account")
@login_required
def supply_assign_account():
    if g.current_user.role != "admin":
        raise ForbiddenError("只有指挥台可以分配企业身份")
    payload = json_body()
    try:
        target_id = int(payload.get("target_id") or 0)
    except (TypeError, ValueError):
        raise ValidationError("target_id 必须是整数") from None
    result = supply_service.assign_enterprise_identity(
        username=str(payload.get("username") or ""),
        target_type=str(payload.get("target_type") or ""),
        target_id=target_id,
        actor=_actor(),
    )
    return ok(
        result,
        f"已将账号分配给{'门店' if payload.get('target_type') == 'store' else '供货网络'}",
    )


@bp.post("/supply/demo-reset")
@login_required
def reset_supply_demo():
    user = g.current_user
    resolved_role = supply_service.role_for_user(user)
    if not (getattr(user, "role", "") == "admin" or (getattr(user, "is_demo", False) and resolved_role is None)):
        raise ForbiddenError("企业版演示重置仅对指挥台演示管理员开放")
    if supply_service.role_for_user(user):
        scope = _scope_arg()
    else:
        # 已标记为演示账号但尚未绑定企业身份的评委账号，重置时使用全局演示作用域。
        scope = supply_service.resolve_scope(role="admin")
        g.supply_scope = scope
    result = supply_service.reset_demo(scope, actor=_actor())
    return ok(result, "企业版演示数据已重置")
