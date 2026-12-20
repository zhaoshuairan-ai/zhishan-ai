"""企业版「智膳云供」供应链协同接口。"""
from __future__ import annotations

from flask import Blueprint, g, request

from ..services import supply_service
from ..utils.errors import ForbiddenError, ValidationError
from ..utils.response import ok
from ..utils.security import login_required
from .common import json_body

bp = Blueprint("supply", __name__)


@bp.get("/supply/dashboard")
@login_required
def supply_dashboard():
    return ok(supply_service.get_dashboard())


@bp.get("/supply/ai-insights")
@login_required
def supply_ai_insights():
    return ok(supply_service.get_ai_insights())


@bp.get("/supply/stores")
@login_required
def supply_stores():
    return ok({"items": supply_service.list_stores()})


@bp.get("/supply/inventory")
@login_required
def supply_inventory():
    store_id = request.args.get("store_id")
    try:
        parsed_store_id = int(store_id) if store_id else None
    except (TypeError, ValueError):
        parsed_store_id = None
    return ok({"items": supply_service.list_inventory(store_id=parsed_store_id)})


@bp.patch("/supply/inventory/<int:inventory_id>/expiry")
@login_required
def update_supply_inventory_expiry(inventory_id: int):
    item = supply_service.update_inventory_expiry(inventory_id, json_body())
    return ok({"inventory": item}, "批次到期日已更新")


@bp.get("/supply/requests")
@login_required
def supply_requests():
    return ok(
        {
            "items": supply_service.list_requests(
                status=request.args.get("status", ""),
                query=request.args.get("query", ""),
            )
        }
    )


@bp.post("/supply/requests")
@login_required
def create_supply_request():
    item = supply_service.create_request(json_body())
    return ok({"request": item}, "要货需求已提交", 201)


@bp.put("/supply/requests/<int:request_id>")
@login_required
def update_supply_request(request_id: int):
    item = supply_service.update_request(request_id, json_body())
    return ok({"request": item}, "要货需求已更新")


@bp.delete("/supply/requests/<int:request_id>")
@login_required
def withdraw_supply_request(request_id: int):
    result = supply_service.withdraw_request(request_id)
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
    result = supply_service.batch_allocate(ids, payload)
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
    result = supply_service.batch_ship(ids)
    message = f"已发货 {result['count']} 条"
    if result["failed"]:
        message += f"，{len(result['failed'])} 条未处理"
    return ok(result, message)


@bp.post("/supply/requests/<int:request_id>/allocate")
@login_required
def allocate_supply_request(request_id: int):
    item = supply_service.allocate_request(request_id, json_body(required=False))
    return ok({"request": item}, "配货信息已确认，等待发货")


@bp.post("/supply/requests/<int:request_id>/ship")
@login_required
def ship_supply_request(request_id: int):
    item = supply_service.ship_request(request_id)
    return ok({"request": item}, "批次已发货")


@bp.post("/supply/requests/<int:request_id>/receive")
@login_required
def receive_supply_request(request_id: int):
    item = supply_service.receive_request(request_id)
    return ok({"request": item}, "门店已签收")


@bp.post("/supply/demo-reset")
@login_required
def reset_supply_demo():
    user = g.current_user
    if not (getattr(user, "is_demo", False) or getattr(user, "is_admin", False)):
        raise ForbiddenError("国赛演示重置仅对演示账号或管理员开放")
    result = supply_service.reset_demo()
    return ok(result, "企业版演示数据已重置")
