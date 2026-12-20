"""企业版「智膳云供」供应链协同接口测试。"""
from __future__ import annotations

import pytest

from app.extensions import db
from app.models import (
    Store,
    SupplyAuditLog,
    SupplyInvite,
    SupplyInventory,
    SupplyRequest,
    User,
)
from app.seed.supply_seed import seed_supply_demo


@pytest.fixture()
def supply_data(app):
    with app.app_context():
        seed_supply_demo(force=True)


def test_supply_dashboard_requires_login(client):
    response = client.get("/api/supply/dashboard")
    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_supply_dashboard_seed_state(client, auth, supply_data, app):
    response = client.get("/api/supply/dashboard?role=admin", headers=auth)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]

    assert len(data["stores"]) == 3
    assert len(data["inventory"]) == 15
    assert len(data["requests"]) == 8
    metrics = data["metrics"]
    assert metrics["pending"] == 2
    assert metrics["accepted"] == 1
    assert metrics["allocating"] == 2
    assert metrics["shipped"] == 1
    assert metrics["received"] == 2
    assert metrics["urgent_open"] == 1
    assert metrics["shortage_open"] == 1
    assert sum(item["count"] for item in metrics["status_distribution"]) == metrics["requests"] == 8
    assert metrics["fulfillment_rate"] == 25.0
    assert metrics["trends"]["requests"]["label"] == "较昨日"
    assert len(data["invites"]) >= 3
    assert {item["code_type"] for item in data["invites"]} == {"store", "supplier"}
    assert data["scope"]["role"] == "admin" or data["scope"]["role"] == "supplier"

    urgent = next(item for item in data["requests"] if item["urgency"] == "urgent")
    assert urgent["status"] == "pending"
    shortage = next(item for item in data["requests"] if item["substitute_name"])
    assert shortage["substitute_name"] == "龙利鱼柳"
    assert "低于要货量" in shortage["shortage_reason"]

    with app.app_context():
        assert Store.query.count() == 3
        assert SupplyInventory.query.count() == 15
        assert SupplyRequest.query.count() == 8


def test_supply_ai_insights_and_knowledge_refs(client, auth, supply_data):
    response = client.get("/api/supply/ai-insights", headers=auth)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]
    assert data["context"]["coverage_days"] >= 2
    assert {item["key"] for item in data["insights"]} == {"gap", "urgent", "near_expiry"}
    assert data["knowledge_sources"]
    assert data["groups"]
    for group in data["groups"]:
        assert group["knowledge_refs"]
        assert group["factors"]
        assert group["explanation"]

    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    assert dashboard["ai"]["insights"]
    assert dashboard["meta"]["near_expiry_days"] == 3
    assert all(item["knowledge_refs"] for item in dashboard["requests"])
    near_inventory = [item for item in dashboard["inventory"] if item["freshness_status"] == "near_expiry"]
    assert near_inventory
    assert all(item["expiry_at"] for item in near_inventory)


def test_supplier_can_mark_inventory_expiry(client, auth, supply_data, app):
    from datetime import timedelta

    from app.models.user import utcnow

    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    row = dashboard["inventory"][0]
    expiry = (utcnow() + timedelta(days=2)).isoformat()
    response = client.patch(
        f"/api/supply/inventory/{row['id']}/expiry",
        headers=auth,
        json={"expiry_at": expiry},
    )
    assert response.status_code == 200, response.get_json()
    updated = response.get_json()["data"]["inventory"]
    assert updated["freshness_status"] == "near_expiry"
    assert updated["days_to_expiry"] in (1, 2)

    cleared = client.patch(
        f"/api/supply/inventory/{row['id']}/expiry",
        headers=auth,
        json={"expiry_at": None},
    )
    assert cleared.status_code == 200
    assert cleared.get_json()["data"]["inventory"]["expiry_at"] is None


def test_supply_near_expiry_priority_allocation(client, auth, supply_data, app):
    from datetime import timedelta

    from app.models.user import utcnow

    with app.app_context():
        egg = (
            SupplyInventory.query.join(Store)
            .filter(Store.name == "城西店", SupplyInventory.ingredient_name == "鲜鸡蛋")
            .first()
        )
        assert egg is not None
        now = utcnow().replace(tzinfo=None)
        egg.expiry_at = now + timedelta(days=1)
        later = SupplyInventory(
            store_id=egg.store_id,
            supplier_name=egg.supplier_name,
            ingredient_name="鲜鸡蛋",
            category=egg.category,
            quantity=5,
            reserved_quantity=0,
            available_quantity=5,
            unit=egg.unit,
            unit_price=egg.unit_price,
            min_stock=egg.min_stock,
            batch_no="B-LATER-EGG",
            trace_origin=egg.trace_origin,
            trace_code="TRACE-LATER-EGG",
            expiry_at=now + timedelta(days=10),
        )
        db.session.add(later)
        db.session.commit()
        near_id = egg.id

    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    accepted = next(
        item
        for item in dashboard["requests"]
        if item["status"] == "accepted" and item["ingredient_name"] == "鲜鸡蛋"
    )
    response = client.post(
        f"/api/supply/requests/{accepted['id']}/allocate",
        headers=auth,
        json={"supplier_quantity": accepted["quantity"], "batch_no": "B-NEAR-EGG"},
    )
    assert response.status_code == 200, response.get_json()
    item = response.get_json()["data"]["request"]
    assert item["inventory_id"] == near_id
    assert item["near_expiry"] is True
    assert item["batch_expiry_at"]
    assert item["knowledge_refs"]


def test_supply_request_lifecycle(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    store_id = dashboard["stores"][0]["id"]
    store_scope = f"?role=store&store_id={store_id}"
    supplier_scope = "?role=supplier"

    created = client.post(
        f"/api/supply/requests{store_scope}",
        headers=auth,
        json={
            "store_id": store_id,
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 6,
            "unit": "箱",
            "expected_at": "2026-12-20T09:00:00",
            "urgency": "normal",
            "note": "接口测试要货",
        },
    )
    assert created.status_code == 201, created.get_json()
    item = created.get_json()["data"]["request"]
    assert item["status"] == "pending"
    request_id = item["id"]

    accepted = client.post(
        f"/api/supply/requests/{request_id}/accept{supplier_scope}", headers=auth
    )
    assert accepted.status_code == 200, accepted.get_json()
    assert accepted.get_json()["data"]["request"]["status"] == "accepted"
    assert accepted.get_json()["data"]["request"]["accepted_at"]

    allocated = client.post(
        f"/api/supply/requests/{request_id}/allocate{supplier_scope}",
        headers=auth,
        json={
            "supplier_quantity": 6,
            "batch_no": "B-TEST-001",
            "trace_origin": "测试基地",
            "trace_code": "TRACE-TEST-001",
        },
    )
    assert allocated.status_code == 200, allocated.get_json()
    allocated_item = allocated.get_json()["data"]["request"]
    assert allocated_item["status"] == "allocating"
    assert allocated_item["supplier_quantity"] == 6
    assert allocated_item["batch_no"] == "B-TEST-001"

    missing_logistics = client.post(
        f"/api/supply/requests/{request_id}/ship{supplier_scope}", headers=auth, json={}
    )
    assert missing_logistics.status_code == 400
    assert "物流" in missing_logistics.get_json()["message"]

    shipped = client.post(
        f"/api/supply/requests/{request_id}/ship{supplier_scope}",
        headers=auth,
        json={
            "carrier": "顺丰冷链",
            "tracking_no": "SF-TEST-0001",
            "estimated_arrival_at": "2026-12-21T09:00:00",
            "batch_no": "B-TEST-001",
            "note": "0-4℃ 冷链",
        },
    )
    assert shipped.status_code == 200, shipped.get_json()
    shipped_item = shipped.get_json()["data"]["request"]
    assert shipped_item["status"] == "shipped"
    assert shipped_item["carrier"] == "顺丰冷链"
    assert shipped_item["tracking_no"] == "SF-TEST-0001"
    assert shipped_item["estimated_arrival_at"]

    received = client.post(
        f"/api/supply/requests/{request_id}/receive{store_scope}", headers=auth, json={}
    )
    assert received.status_code == 200
    result = received.get_json()["data"]["request"]
    assert result["status"] == "received"
    assert result["received_at"]


def test_store_can_edit_and_withdraw_pending_request(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    store_id = dashboard["stores"][0]["id"]
    store_scope = f"?role=store&store_id={store_id}"
    payload = {
        "store_id": store_id,
        "ingredient_name": "鲜鸡蛋",
        "category": "egg_dairy",
        "quantity": 6,
        "unit": "箱",
        "expected_at": "2026-12-20T09:00:00",
        "urgency": "normal",
        "note": "待修改",
    }
    created = client.post(f"/api/supply/requests{store_scope}", headers=auth, json=payload)
    assert created.status_code == 201
    request_id = created.get_json()["data"]["request"]["id"]

    updated = client.put(
        f"/api/supply/requests/{request_id}{store_scope}",
        headers=auth,
        json={**payload, "quantity": 9, "urgency": "urgent", "note": "晚市前到店"},
    )
    assert updated.status_code == 200, updated.get_json()
    item = updated.get_json()["data"]["request"]
    assert item["quantity"] == 9
    assert item["urgency"] == "urgent"
    assert item["status"] == "pending"
    assert item["expected_ship_at"] is None

    withdrawn = client.delete(f"/api/supply/requests/{request_id}{store_scope}", headers=auth)
    assert withdrawn.status_code == 200, withdrawn.get_json()
    assert withdrawn.get_json()["data"]["request_no"] == item["request_no"]

    missing = client.put(
        f"/api/supply/requests/{request_id}{store_scope}",
        headers=auth,
        json={**payload, "quantity": 10},
    )
    assert missing.status_code == 404

    received = next(
        row
        for row in dashboard["requests"]
        if row["status"] == "received" and row["store_id"] == store_id
    )
    assert client.put(
        f"/api/supply/requests/{received['id']}{store_scope}",
        headers=auth,
        json={**payload, "quantity": 10},
    ).status_code == 409
    assert (
        client.delete(f"/api/supply/requests/{received['id']}{store_scope}", headers=auth).status_code
        == 409
    )


def test_supply_allocation_returns_expected_ship_time(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    pending = next(row for row in dashboard["requests"] if row["status"] == "pending")
    allocated = client.post(
        f"/api/supply/requests/{pending['id']}/allocate",
        headers=auth,
        json={
            "supplier_quantity": pending["quantity"],
            "batch_no": "B-SHIP-001",
            "trace_origin": "测试基地",
            "trace_code": "TRACE-SHIP-001",
            "expected_ship_at": "2026-12-20T16:00:00",
        },
    )
    assert allocated.status_code == 200, allocated.get_json()
    item = allocated.get_json()["data"]["request"]
    assert item["status"] == "allocating"
    assert item["expected_ship_at"] == "2026-12-20T16:00:00Z"


def test_supplier_batch_confirm_normal_uses_substitute_and_batch_ship(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    normal_pending = [
        item
        for item in dashboard["requests"]
        if item["status"] in ("pending", "accepted") and item["urgency"] == "normal"
    ]
    assert len(normal_pending) == 2
    assert "油菜" in dashboard["meta"]["substitutes"]["菠菜"]

    confirmed = client.post(
        "/api/supply/requests/batch-allocate",
        headers=auth,
        json={"request_ids": [item["id"] for item in normal_pending]},
    )
    assert confirmed.status_code == 200, confirmed.get_json()
    result = confirmed.get_json()["data"]
    assert result["count"] == 2
    assert result["failed"] == []
    assert all(item["status"] == "allocating" for item in result["allocated"])

    fish = next(item for item in result["allocated"] if item["ingredient_name"] == "巴沙鱼柳")
    assert fish["substitute_name"] == "龙利鱼柳"
    assert fish["supplier_quantity"] == fish["quantity"]
    assert fish["expected_ship_at"]

    shipped = client.post(
        "/api/supply/requests/batch-ship",
        headers=auth,
        json={
            "request_ids": [item["id"] for item in result["allocated"]],
            "carrier": "京东冷链",
            "tracking_no": "JD-BATCH-001",
            "estimated_arrival_at": "2026-12-21T08:00:00",
            "note": "批量冷链发运",
        },
    )
    assert shipped.status_code == 200, shipped.get_json()
    ship_result = shipped.get_json()["data"]
    assert ship_result["count"] == 2
    assert all(item["status"] == "shipped" for item in ship_result["shipped"])
    assert all(item["carrier"] == "京东冷链" for item in ship_result["shipped"])
    assert all(item["tracking_no"] == "JD-BATCH-001" for item in ship_result["shipped"])

    urgent = next(
        item for item in dashboard["requests"] if item["status"] == "pending" and item["urgency"] == "urgent"
    )
    refused = client.post(
        "/api/supply/requests/batch-allocate",
        headers=auth,
        json={"request_ids": [urgent["id"]]},
    )
    assert refused.status_code == 200
    assert refused.get_json()["data"]["count"] == 0
    assert "加急" in refused.get_json()["data"]["failed"][0]["reason"]


def test_supply_invalid_transition_is_rejected(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    received = next(item for item in dashboard["requests"] if item["status"] == "received")
    response = client.post(f"/api/supply/requests/{received['id']}/ship", headers=auth, json={})
    assert response.status_code == 409
    assert response.get_json()["success"] is False


def test_supply_demo_reset_requires_demo_or_admin(client, auth, supply_data, app):
    denied = client.post("/api/supply/demo-reset", headers=auth, json={})
    assert denied.status_code == 403

    with app.app_context():
        user = User.query.filter_by(username="tester").first()
        user.is_demo = True
        db.session.commit()

    reset = client.post("/api/supply/demo-reset", headers=auth, json={})
    assert reset.status_code == 200, reset.get_json()
    data = reset.get_json()["data"]
    assert data["stores"] == 3
    assert data["inventory"] == 15
    assert data["requests"] == 8
    assert len(data["dashboard"]["requests"]) == 8
    assert data["dashboard"]["metrics"]["urgent_open"] == 1


def test_view_audit_enforces_scope_and_records_order_store_batch(client, auth, supply_data):
    full = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    store = next(item for item in full["stores"] if item["name"] == "城东店")
    other = next(item for item in full["stores"] if item["name"] == "城西店")
    order = next(item for item in full["requests"] if item["store_id"] == store["id"])
    batch_no = next(item["batch_no"] for item in full["requests"] if item["batch_no"])

    viewed = client.post(
        f"/api/supply/view-audit?role=store&store_id={store['id']}",
        headers=auth,
        json={"object_type": "order", "object_id": order["id"]},
    )
    assert viewed.status_code == 200, viewed.get_json()
    assert viewed.get_json()["data"]["audit"]["action"] == "view_order"

    denied = client.post(
        f"/api/supply/view-audit?role=store&store_id={store['id']}",
        headers=auth,
        json={"object_type": "order", "object_id": next(item["id"] for item in full["requests"] if item["store_id"] == other["id"])},
    )
    assert denied.status_code == 403

    store_view = client.post(
        f"/api/supply/view-audit?role=store&store_id={store['id']}",
        headers=auth,
        json={"object_type": "store", "object_id": store["id"]},
    )
    assert store_view.status_code == 200
    assert store_view.get_json()["data"]["audit"]["action"] == "view_store"

    batch_view = client.post(
        "/api/supply/view-audit?role=supplier",
        headers=auth,
        json={"object_type": "batch", "object_no": batch_no},
    )
    assert batch_view.status_code == 200, batch_view.get_json()
    assert batch_view.get_json()["data"]["audit"]["action"] == "view_batch"

    logs = client.get(
        "/api/supply/audit-logs?role=admin&action=view_order", headers=auth
    ).get_json()["data"]
    assert logs["items"]
    assert all(item["action"] == "view_order" for item in logs["items"])


def test_store_scope_only_returns_current_store_data(client, auth, supply_data):
    full = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store = next(item for item in full["stores"] if item["name"] == "城东店")
    response = client.get(
        f"/api/supply/dashboard?role=store&store_id={store['id']}", headers=auth
    )
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]

    assert [item["id"] for item in data["stores"]] == [store["id"]]
    assert data["scope"]["role"] == "store"
    assert data["scope"]["store_id"] == store["id"]
    assert data["scope"]["can_create_request"] is True
    assert data["collaboration"]["store"]["bound"] is True
    assert data["collaboration"]["store"]["store"]["name"] == "城东店"
    assert data["store_options"]
    assert all(item["store_id"] == store["id"] for item in data["inventory"])
    assert all(item["store_id"] == store["id"] for item in data["requests"])
    assert data["metrics"]["stores"] == 1
    assert data["metrics"]["requests"] == len(data["requests"])
    assert data["ai"]["store_count"] == 1
    assert data["metrics"]["today_requests"] >= 0


def test_store_scope_cannot_cross_store_or_allocate(client, auth, supply_data):
    full = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store = next(item for item in full["stores"] if item["name"] == "城东店")
    other = next(item for item in full["stores"] if item["name"] == "城西店")
    pending = next(item for item in full["requests"] if item["store_id"] == store["id"] and item["status"] == "pending")

    allocate = client.post(
        f"/api/supply/requests/{pending['id']}/allocate?role=store&store_id={store['id']}",
        headers=auth,
        json={"supplier_quantity": pending["quantity"]},
    )
    assert allocate.status_code == 403

    cross_create = client.post(
        f"/api/supply/requests?role=store&store_id={store['id']}",
        headers=auth,
        json={
            "store_id": other["id"],
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 2,
            "unit": "箱",
            "expected_at": "2026-12-20T09:00:00",
            "urgency": "normal",
            "note": "跨店越权测试",
        },
    )
    assert cross_create.status_code == 403

    supplier_create = client.post(
        "/api/supply/requests?role=supplier",
        headers=auth,
        json={
            "store_id": store["id"],
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 2,
            "unit": "箱",
            "expected_at": "2026-12-20T09:00:00",
            "urgency": "normal",
            "note": "供货商越权测试",
        },
    )
    assert supplier_create.status_code == 403


def test_unbound_store_must_join_with_invite_before_requesting(client, auth, supply_data, app):
    full = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    store = next(item for item in full["stores"] if item["name"] == "城东店")
    removed = client.delete(
        f"/api/supply/collaboration/stores/{store['id']}?role=admin", headers=auth
    )
    assert removed.status_code == 200, removed.get_json()

    unbound = client.get(
        f"/api/supply/dashboard?role=store&store_id={store['id']}", headers=auth
    ).get_json()["data"]
    assert unbound["collaboration"]["store"]["bound"] is False
    assert unbound["scope"]["can_create_request"] is False
    assert unbound["inventory"] == []
    assert unbound["requests"] == []

    payload = {
        "store_id": store["id"],
        "ingredient_name": "鲜鸡蛋",
        "category": "egg_dairy",
        "quantity": 2,
        "unit": "箱",
        "expected_at": "2026-12-20T09:00:00",
        "urgency": "normal",
        "note": "绑定前不能提交",
    }
    blocked = client.post(
        f"/api/supply/requests?role=store&store_id={store['id']}",
        headers=auth,
        json=payload,
    )
    assert blocked.status_code == 409
    assert "邀请码" in blocked.get_json()["message"]

    wrong = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": "SUP-8K2M"},
    )
    assert wrong.status_code == 400
    assert "供货商邀请码" in wrong.get_json()["message"]

    joined = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": "st-2f7k"},
    )
    assert joined.status_code == 200, joined.get_json()
    assert (
        joined.get_json()["data"]["collaboration"]["store"]["store"]["collaboration_status"]
        == "bound"
    )

    created = client.post(
        f"/api/supply/requests?role=store&store_id={store['id']}",
        headers=auth,
        json=payload,
    )
    assert created.status_code == 201, created.get_json()


def test_invite_refresh_revoke_and_store_unbind(client, auth, supply_data, app):
    full = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    supplier_id = full["scope"]["supplier_id"] or full["supplier_options"][0]["id"]
    supplier_invite = next(
        item for item in full["invites"] if item["code_type"] == "supplier" and item["is_valid"]
    )
    store_invite = next(
        item for item in full["invites"] if item["code_type"] == "store" and item["is_valid"]
    )
    assert supplier_invite["code"].startswith("SUP-")
    assert store_invite["code"].startswith("ST-")

    refreshed = client.post(
        f"/api/supply/invites/{supplier_invite['id']}/refresh?role=admin", headers=auth
    )
    assert refreshed.status_code == 200, refreshed.get_json()
    refreshed_invite = refreshed.get_json()["data"]["invite"]
    assert refreshed_invite["code"] != supplier_invite["code"]
    assert refreshed_invite["code"].startswith("SUP-")
    assert refreshed_invite["used_count"] == 0

    # 旧供货商码立即失效
    old_supplier_code = client.post(
        "/api/supply/collaboration/supplier/join?role=supplier",
        headers=auth,
        json={"invite_code": supplier_invite["code"]},
    )
    assert old_supplier_code.status_code == 400

    revoked = client.post(
        f"/api/supply/invites/{store_invite['id']}/revoke?role=admin", headers=auth
    )
    assert revoked.status_code == 200
    assert revoked.get_json()["data"]["invite"]["status"] == "revoked"

    store = next(item for item in full["stores"] if item["name"] == "社区店")
    removed = client.delete(
        f"/api/supply/collaboration/stores/{store['id']}?role=admin", headers=auth
    )
    assert removed.status_code == 200, removed.get_json()

    supplier_view = client.get(
        f"/api/supply/dashboard?role=supplier&supplier_id={supplier_id}", headers=auth
    ).get_json()["data"]
    assert all(item["id"] != store["id"] for item in supplier_view["stores"])
    assert all(item["store_id"] != store["id"] for item in supplier_view["inventory"])
    assert all(item["store_id"] != store["id"] for item in supplier_view["requests"])

    blocked = client.post(
        f"/api/supply/requests?role=store&store_id={store['id']}",
        headers=auth,
        json={
            "store_id": store["id"],
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 2,
            "unit": "箱",
            "expected_at": "2026-12-20T09:00:00",
            "urgency": "normal",
            "note": "解绑后不能提交",
        },
    )
    assert blocked.status_code == 409

    revoked_code = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": store_invite["code"]},
    )
    assert revoked_code.status_code == 409
    assert "作废" in revoked_code.get_json()["message"]

    new_store_invite = client.post(
        "/api/supply/invites?role=admin",
        headers=auth,
        json={
            "code_type": "store",
            "supplier_id": supplier_id,
            "label": "社区店补位",
            "expires_days": 7,
            "single_use": True,
            "max_uses": 1,
        },
    )
    assert new_store_invite.status_code == 201, new_store_invite.get_json()
    new_code = new_store_invite.get_json()["data"]["invite"]["code"]
    assert new_code.startswith("ST-")

    rejoined = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": new_code},
    )
    assert rejoined.status_code == 200, rejoined.get_json()

    # 一次性邀请码二次使用被拒绝
    other = next(item for item in full["stores"] if item["name"] == "城西店")
    reused = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={other['id']}",
        headers=auth,
        json={"store_id": other["id"], "invite_code": new_code},
    )
    assert reused.status_code == 409
    assert "用完" in reused.get_json()["message"]

    with app.app_context():
        assert SupplyInvite.query.filter_by(code=new_code).first().used_count == 1


def test_store_and_supplier_cannot_access_admin_modules(client, auth, supply_data):
    full = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    store = full["stores"][0]
    invite_id = full["invites"][0]["id"]
    store_scope = f"role=store&store_id={store['id']}"
    supplier_scope = "role=supplier"

    assert client.get(f"/api/supply/invites?{store_scope}", headers=auth).status_code == 403
    assert client.get(f"/api/supply/invites?{supplier_scope}", headers=auth).status_code == 403
    assert (
        client.post(
            f"/api/supply/invites?{store_scope}",
            headers=auth,
            json={"code_type": "store", "supplier_id": full["supplier_options"][0]["id"]},
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/supply/invites/{invite_id}/refresh?{store_scope}", headers=auth).status_code
        == 403
    )
    assert (
        client.post(f"/api/supply/invites/{invite_id}/revoke?{supplier_scope}", headers=auth).status_code
        == 403
    )
    assert client.get(f"/api/supply/audit-logs?{store_scope}", headers=auth).status_code == 403
    assert client.get(f"/api/supply/audit-logs?{supplier_scope}", headers=auth).status_code == 403
    assert (
        client.delete(
            f"/api/supply/collaboration/stores/{store['id']}?{store_scope}", headers=auth
        ).status_code
        == 403
    )

    # 指挥台不代门店/供货商执行履约写操作
    pending = next(item for item in full["requests"] if item["status"] == "pending")
    assert (
        client.post(
            f"/api/supply/requests/{pending['id']}/accept?role=admin", headers=auth
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/supply/requests/{pending['id']}/receive?role=admin", headers=auth
        ).status_code
        == 403
    )


def test_admin_global_scope_and_supplier_store_isolation(client, auth, supply_data):
    admin = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    assert admin["scope"]["role"] == "admin"
    assert admin["scope"]["role_label"] == "指挥台"
    assert len(admin["stores"]) == 3
    assert len(admin["store_options"]) == 3
    assert admin["invites"]
    assert admin["audit_summary"]["total"] >= 7

    supplier = client.get("/api/supply/dashboard?role=supplier", headers=auth).get_json()["data"]
    assert supplier["scope"]["role"] == "supplier"
    assert supplier["invites"] == []
    assert supplier["audit_summary"]["total"] == 0
    supplier_store_ids = {item["id"] for item in supplier["stores"]}
    assert all(item["store_id"] in supplier_store_ids for item in supplier["inventory"])
    assert all(item["store_id"] in supplier_store_ids for item in supplier["requests"])

    store = next(item for item in admin["stores"] if item["name"] == "城东店")
    store_view = client.get(
        f"/api/supply/dashboard?role=store&store_id={store['id']}", headers=auth
    ).get_json()["data"]
    assert [item["id"] for item in store_view["stores"]] == [store["id"]]
    assert len(store_view["store_options"]) == 1
    assert store_view["invites"] == []
    assert store_view["audit_summary"]["total"] == 0
    assert all(item["store_id"] == store["id"] for item in store_view["inventory"])
    assert all(item["store_id"] == store["id"] for item in store_view["requests"])
    assert store_view["scope"]["can_create_request"] is True

    # 供应链跨店写操作被拒绝
    other = next(item for item in admin["stores"] if item["name"] == "城西店")
    assert (
        client.post(
            f"/api/supply/requests?role=store&store_id={store['id']}",
            headers=auth,
            json={
                "store_id": other["id"],
                "ingredient_name": "鲜鸡蛋",
                "category": "egg_dairy",
                "quantity": 2,
                "unit": "箱",
                "expected_at": "2026-12-20T09:00:00",
                "urgency": "normal",
            },
        ).status_code
        == 403
    )


def test_audit_log_records_critical_operations_and_filters(client, auth, supply_data, app):
    admin = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    logs = client.get("/api/supply/audit-logs?role=admin", headers=auth)
    assert logs.status_code == 200, logs.get_json()
    payload = logs.get_json()["data"]
    actions = {item["action"] for item in payload["items"]}
    assert {"login", "join_supplier", "join_store", "ship_request", "receive_request", "revoke_invite"} <= actions
    assert {item["result"] for item in payload["items"]} == {"success", "failed"}
    assert any(item["result"] == "failed" for item in payload["items"])
    assert all(item["role"] in ("admin", "supplier", "store", "system") for item in payload["items"])
    assert payload["total"] >= 7

    failed = client.get(
        "/api/supply/audit-logs?role=admin&result=failed", headers=auth
    ).get_json()["data"]
    assert failed["items"]
    assert all(item["result"] == "failed" for item in failed["items"])

    filtered = client.get(
        "/api/supply/audit-logs?role=admin&action=ship_request", headers=auth
    ).get_json()["data"]
    assert filtered["items"]
    assert all(item["action"] == "ship_request" for item in filtered["items"])
    assert filtered["action_counts"]["ship_request"] >= 1

    role_filtered = client.get(
        "/api/supply/audit-logs?role=admin&audit_role=store", headers=auth
    )
    assert role_filtered.status_code == 200
    assert all(item["role"] == "store" for item in role_filtered.get_json()["data"]["items"])

    invite = next(item for item in admin["invites"] if item["is_valid"])
    refreshed = client.post(
        f"/api/supply/invites/{invite['id']}/refresh?role=admin", headers=auth
    )
    assert refreshed.status_code == 200
    after = client.get(
        "/api/supply/audit-logs?role=admin&action=refresh_invite", headers=auth
    ).get_json()["data"]
    assert after["items"]
    assert after["items"][0]["object_no"].startswith(("ST-", "SUP-"))




def test_invite_creation_rules_and_wrong_type_rejected(client, auth, supply_data, app):
    admin = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    supplier_id = admin["supplier_options"][0]["id"]
    created = client.post(
        "/api/supply/invites?role=admin",
        headers=auth,
        json={
            "code_type": "supplier",
            "supplier_id": supplier_id,
            "label": "国赛网络接入",
            "expires_days": 7,
            "single_use": False,
            "max_uses": 3,
        },
    )
    assert created.status_code == 201, created.get_json()
    invite = created.get_json()["data"]["invite"]
    assert invite["code"].startswith("SUP-")
    assert invite["max_uses"] == 3
    assert invite["is_valid"] is True
    assert invite["remaining_uses"] == 3
    assert invite["remaining_time_label"]
    assert invite["expires_at"]

    store = admin["stores"][0]
    wrong = client.post(
        f"/api/supply/collaboration/store/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": invite["code"]},
    )
    assert wrong.status_code == 400
    assert "供货商邀请码" in wrong.get_json()["message"]

    invalid_type = client.post(
        "/api/supply/invites?role=admin",
        headers=auth,
        json={"code_type": "vip", "supplier_id": supplier_id},
    )
    assert invalid_type.status_code == 400

    with app.app_context():
        row = SupplyInvite.query.filter_by(code=invite["code"]).first()
        assert row is not None
        assert row.code_type == "supplier"
        assert row.max_uses == 3
