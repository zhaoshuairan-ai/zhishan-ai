"""企业版「智膳云供」供应链协同接口。"""
from __future__ import annotations

from flask import Blueprint, g, request

from ..services import supply_service
from ..utils.errors import ForbiddenError, ValidationError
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


@bp.get("/supply/dashboard")
@login_required
def supply_dashboard():
    return ok(supply_service.get_dashboard(_scope_arg(default_role="supplier")))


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
        inventory_id, json_body(), scope=_scope_arg(default_role="supplier")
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
    item = supply_service.create_request(json_body(), scope=_scope_arg())
    return ok({"request": item}, "要货需求已提交", 201)


@bp.put("/supply/requests/<int:request_id>")
@login_required
def update_supply_request(request_id: int):
    item = supply_service.update_request(request_id, json_body(), scope=_scope_arg())
    return ok({"request": item}, "要货需求已更新")


@bp.delete("/supply/requests/<int:request_id>")
@login_required
def withdraw_supply_request(request_id: int):
    result = supply_service.withdraw_request(request_id, scope=_scope_arg())
    return ok(result, "要货需求已撤回")


@bp.post("/supply/requests/batch-allocate")
@login_required
def batch_allocate_supply_requests():
    payload = json_body()
    request_ids = payload.get("request_ids")
    if not isinstance(request_ids, list):
        raise ValidationError("request_ids 必须是数组")
    ids = []
    for value in request_ids:
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            raise ValidationError("request_ids 必须全部为数字")
    result = supply_service.batch_allocate(
        ids, payload, scope=_scope_arg(default_role="supplier")
    )
    message = f"已确认配货 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条需人工处理"
    return ok(result, message)


@bp.post("/supply/requests/batch-ship")
@login_required
def batch_ship_supply_requests():
    payload = json_body()
    request_ids = payload.get("request_ids")
    if not isinstance(request_ids, list):
        raise ValidationError("request_ids 必须是数组")
    ids = []
    for value in request_ids:
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            raise ValidationError("request_ids 必须全部为数字")
    result = supply_service.batch_ship(ids, scope=_scope_arg(default_role="supplier"))
    message = f"已发货 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条未处理"
    return ok(result, message)


@bp.post("/supply/requests/<int:request_id>/allocate")
@login_required
def allocate_supply_request(request_id: int):
    item = supply_service.allocate_request(
        request_id, json_body(required=False), scope=_scope_arg(default_role="supplier")
    )
    return ok({"request": item}, "配货信息已确认，等待发货")


@bp.post("/supply/requests/<int:request_id>/ship")
@login_required
def ship_supply_request(request_id: int):
    item = supply_service.ship_request(
        request_id, scope=_scope_arg(default_role="supplier")
    )
    return ok({"request": item}, "批次已发货")


@bp.post("/supply/requests/<int:request_id>/receive")
@login_required
def receive_supply_request(request_id: int):
    item = supply_service.receive_request(request_id, scope=_scope_arg())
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
        scope=_scope_arg(),
    )
    return ok(result, result.get("message") or "已加入企业协同")


@bp.post("/supply/collaboration/invite/refresh")
@login_required
def refresh_supply_invite():
    result = supply_service.refresh_invite(_scope_arg(default_role="supplier"))
    return ok(result, "企业协同邀请码已刷新")


@bp.delete("/supply/collaboration/stores/<int:store_id>")
@login_required
def remove_supply_bound_store(store_id: int):
    result = supply_service.unbind_store(store_id, _scope_arg(default_role="supplier"))
    return ok(result, "门店绑定已移除")


@bp.post("/supply/demo-reset")
@login_required
def reset_supply_demo():
    user = g.current_user
    if not (getattr(user, "is_demo", False) or getattr(user, "is_admin", False)):
        raise ForbiddenError("国赛演示重置仅对演示账号或管理员开放")
    result = supply_service.reset_demo(_scope_arg(default_role="supplier"))
    return ok(result, "企业版演示数据已重置")
