"""企业版「智膳云供」供应链协同接口测试。"""
from __future__ import annotations

import pytest

from app.extensions import db
from app.models import Store, SupplyInventory, SupplyRequest, User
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
    response = client.get("/api/supply/dashboard", headers=auth)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]

    assert len(data["stores"]) == 3
    assert len(data["inventory"]) == 15
    assert len(data["requests"]) == 8
    metrics = data["metrics"]
    assert metrics["pending"] == 3
    assert metrics["allocating"] == 2
    assert metrics["shipped"] == 1
    assert metrics["received"] == 2
    assert metrics["urgent_open"] == 1
    assert metrics["shortage_open"] == 1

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
    pending = next(
        item
        for item in dashboard["requests"]
        if item["status"] == "pending" and item["ingredient_name"] == "鲜鸡蛋"
    )
    response = client.post(
        f"/api/supply/requests/{pending['id']}/allocate",
        headers=auth,
        json={"supplier_quantity": pending["quantity"], "batch_no": "B-NEAR-EGG"},
    )
    assert response.status_code == 200, response.get_json()
    item = response.get_json()["data"]["request"]
    assert item["inventory_id"] == near_id
    assert item["near_expiry"] is True
    assert item["batch_expiry_at"]
    assert item["knowledge_refs"]


def test_supply_request_lifecycle(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store_id = dashboard["stores"][0]["id"]

    created = client.post(
        "/api/supply/requests",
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
    assert item["stock_status"] == "sufficient"
    request_id = item["id"]

    allocated = client.post(
        f"/api/supply/requests/{request_id}/allocate",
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

    shipped = client.post(f"/api/supply/requests/{request_id}/ship", headers=auth, json={})
    assert shipped.status_code == 200
    assert shipped.get_json()["data"]["request"]["status"] == "shipped"

    received = client.post(f"/api/supply/requests/{request_id}/receive", headers=auth, json={})
    assert received.status_code == 200
    result = received.get_json()["data"]["request"]
    assert result["status"] == "received"
    assert result["received_at"]


def test_store_can_edit_and_withdraw_pending_request(client, auth, supply_data):
    dashboard = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store_id = dashboard["stores"][0]["id"]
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
    created = client.post("/api/supply/requests", headers=auth, json=payload)
    assert created.status_code == 201
    request_id = created.get_json()["data"]["request"]["id"]

    updated = client.put(
        f"/api/supply/requests/{request_id}",
        headers=auth,
        json={**payload, "quantity": 9, "urgency": "urgent", "note": "晚市前到店"},
    )
    assert updated.status_code == 200, updated.get_json()
    item = updated.get_json()["data"]["request"]
    assert item["quantity"] == 9
    assert item["urgency"] == "urgent"
    assert item["status"] == "pending"
    assert item["expected_ship_at"] is None

    withdrawn = client.delete(f"/api/supply/requests/{request_id}", headers=auth)
    assert withdrawn.status_code == 200, withdrawn.get_json()
    assert withdrawn.get_json()["data"]["request_no"] == item["request_no"]

    missing = client.put(
        f"/api/supply/requests/{request_id}",
        headers=auth,
        json={**payload, "quantity": 10},
    )
    assert missing.status_code == 404

    received = next(row for row in dashboard["requests"] if row["status"] == "received")
    assert client.put(
        f"/api/supply/requests/{received['id']}",
        headers=auth,
        json={**payload, "quantity": 10},
    ).status_code == 409
    assert client.delete(f"/api/supply/requests/{received['id']}", headers=auth).status_code == 409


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
        item for item in dashboard["requests"] if item["status"] == "pending" and item["urgency"] == "normal"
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
        json={"request_ids": [item["id"] for item in result["allocated"]]},
    )
    assert shipped.status_code == 200, shipped.get_json()
    ship_result = shipped.get_json()["data"]
    assert ship_result["count"] == 2
    assert all(item["status"] == "shipped" for item in ship_result["shipped"])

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
    full = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store = next(item for item in full["stores"] if item["name"] == "城东店")
    with app.app_context():
        row = db.session.get(Store, store["id"])
        row.supplier_id = None
        row.supplier_bound_at = None
        db.session.commit()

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
        f"/api/supply/collaboration/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": "SUP-XXXX"},
    )
    assert wrong.status_code == 400

    joined = client.post(
        f"/api/supply/collaboration/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": "sup-8k2m"},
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


def test_supplier_invite_refresh_and_store_unbind(client, auth, supply_data):
    full = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    supplier_id = full["collaboration"]["supplier"]["id"]
    code = full["collaboration"]["supplier"]["invite_code"]
    assert code == "SUP-8K2M"
    assert full["collaboration"]["supplier"]["bound_store_count"] == 3

    refreshed = client.post(
        f"/api/supply/collaboration/invite/refresh?role=supplier&supplier_id={supplier_id}",
        headers=auth,
    )
    assert refreshed.status_code == 200, refreshed.get_json()
    supplier = refreshed.get_json()["data"]["supplier"]
    assert supplier["invite_code"] != code
    assert supplier["invite_valid"] is True
    new_code = supplier["invite_code"]

    store = next(item for item in full["stores"] if item["name"] == "社区店")
    removed = client.delete(
        f"/api/supply/collaboration/stores/{store['id']}?role=supplier&supplier_id={supplier_id}",
        headers=auth,
    )
    assert removed.status_code == 200, removed.get_json()
    assert removed.get_json()["data"]["supplier"]["bound_store_count"] == 2

    supplier_view = client.get(
        f"/api/supply/dashboard?role=supplier&supplier_id={supplier_id}", headers=auth
    ).get_json()["data"]
    assert all(item["id"] != store["id"] for item in supplier_view["stores"])
    assert all(item["store_id"] != store["id"] for item in supplier_view["inventory"])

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

    old_code = client.post(
        f"/api/supply/collaboration/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": code},
    )
    assert old_code.status_code == 400

    rejoined = client.post(
        f"/api/supply/collaboration/join?role=store&store_id={store['id']}",
        headers=auth,
        json={"store_id": store["id"], "invite_code": new_code},
    )
    assert rejoined.status_code == 200, rejoined.get_json()


def test_store_cannot_manage_invite_or_remove_bindings(client, auth, supply_data):
    full = client.get("/api/supply/dashboard", headers=auth).get_json()["data"]
    store = full["stores"][0]
    refresh = client.post(
        f"/api/supply/collaboration/invite/refresh?role=store&store_id={store['id']}",
        headers=auth,
    )
    assert refresh.status_code == 403
    remove = client.delete(
        f"/api/supply/collaboration/stores/{store['id']}?role=store&store_id={store['id']}",
        headers=auth,
    )
    assert remove.status_code == 403
