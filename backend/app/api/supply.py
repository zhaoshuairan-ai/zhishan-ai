"""企业版「智膳云供」供应链协同接口。"""
from __future__ import annotations

from flask import Blueprint, g, request

from ..services import supply_service
from ..utils.errors import APIError, ForbiddenError, ValidationError
from ..utils.response import ok
from ..utils.security import login_required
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
    """解析当前请求的演示身份；未显式传 role 的旧调用保持兼容。"""
    role = request.args.get("role") or default_role
    if not role:
        return None
    return supply_service.resolve_scope(
        role=role,
        store_id=_int_arg("store_id"),
        supplier_id=_int_arg("supplier_id"),
    )


def _actor() -> dict:
    actor = supply_service.actor_from_user(getattr(g, "current_user", None))
    actor["ip"] = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()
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


@bp.get("/supply/dashboard")
@login_required
def supply_dashboard():
    scope = _scope_arg(default_role="supplier")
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


@bp.post("/supply/requests/<int:request_id>/receive")
@login_required
def receive_supply_request(request_id: int):
    item = supply_service.receive_request(
        request_id, scope=_scope_arg(default_role="store"), actor=_actor()
    )
    return ok({"request": item}, "门店已签收")


@bp.get("/supply/collaboration")
@login_required
def supply_collaboration():
    return ok(
        supply_service.get_collaboration(
            role=request.args.get("role") or "supplier",
            store_id=_int_arg("store_id"),
            supplier_id=_int_arg("supplier_id"),
        )
    )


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
    result = supply_service.refresh_invite(
        invite_id,
        scope=_scope_arg(default_role="admin"),
        actor=_actor(),
    )
    return ok(result, "邀请码已刷新，旧码立即失效")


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


@bp.post("/supply/demo-reset")
@login_required
def reset_supply_demo():
    user = g.current_user
    if not (getattr(user, "is_demo", False) or getattr(user, "is_admin", False)):
        raise ForbiddenError("国赛演示重置仅对演示账号或管理员开放")
    result = supply_service.reset_demo(
        _scope_arg(default_role="admin"), actor=_actor()
    )
    return ok(result, "企业版演示数据已重置")
