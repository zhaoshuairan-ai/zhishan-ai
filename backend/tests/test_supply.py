"""企业版「智膳云供」供应链协同接口测试。"""
from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from app.extensions import db
from app.models import (
    HealthProfile,
    PantryItem,
    Store,
    SupplyAuditLog,
    SupplyInvite,
    SupplyInventory,
    SupplyRequest,
    SupplyStoreApplication,
    SupplySupplier,
    User,
)
from app.seed.supply_seed import seed_supply_demo
from app.utils.security import issue_session


def future_time(hours: int = 24) -> str:
    """接口测试中的期望到货/预计到达使用相对当前时间，避免日期过期。"""
    return (datetime.now() + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")


@pytest.fixture()
def supply_data(app):
    with app.app_context():
        seed_supply_demo(force=True)


class RoleClient:
    """测试替身：按历史 `?role=` 查询切换到真实的独立角色 Token。

    生产代码不读取测试头；这里只是让旧用例继续覆盖同一套后端权限，
    并另用显式 Token 用例证明跨角色 / 跨门店会被 403。
    """

    def __init__(self, client, tokens: dict[str, str]):
        self._client = client
        self._tokens = tokens

    def _dispatch(self, method: str, path: str, **kwargs):
        headers = kwargs.get("headers")
        if not headers or "Authorization" not in headers:
            return getattr(self._client, method)(path, **kwargs)
        if path.startswith("/api/supply/demo-reset"):
            return getattr(self._client, method)(path, **kwargs)

        query = parse_qs(urlsplit(path).query)
        role = (query.get("role") or [""])[0]
        token = self._tokens["admin"]
        if role == "store":
            store_id = int((query.get("store_id") or ["0"])[0] or 0)
            token = self._tokens.get(f"store:{store_id}") or self._tokens["store"]
        elif role == "supplier":
            token = self._tokens["supplier"]
        elif role == "admin":
            token = self._tokens["admin"]
        elif (
            path.startswith("/api/supply/dashboard")
            or path.startswith("/api/supply/ai-insights")
            or path.startswith("/api/supply/audit-logs")
        ):
            token = self._tokens["admin"]
        else:
            token = self._tokens["supplier"]

        rewritten = dict(headers)
        rewritten["Authorization"] = f"Bearer {token}"
        kwargs["headers"] = rewritten
        return getattr(self._client, method)(path, **kwargs)

    def get(self, path, **kwargs):
        return self._dispatch("get", path, **kwargs)

    def post(self, path, **kwargs):
        return self._dispatch("post", path, **kwargs)

    def put(self, path, **kwargs):
        return self._dispatch("put", path, **kwargs)

    def patch(self, path, **kwargs):
        return self._dispatch("patch", path, **kwargs)

    def delete(self, path, **kwargs):
        return self._dispatch("delete", path, **kwargs)

    def __getattr__(self, name):
        return getattr(self._client, name)


@pytest.fixture()
def client(app, supply_data):
    with app.app_context():
        tokens = {
            "admin": issue_session(User.query.filter_by(username="demo").one())[0],
            "supplier": issue_session(User.query.filter_by(username="supplier_demo").one())[0],
        }
        for user in User.query.filter_by(supply_role="store").all():
            tokens[f"store:{user.store_id}"] = issue_session(user)[0]
            if user.username == "store_demo":
                tokens["store"] = tokens[f"store:{user.store_id}"]
        return RoleClient(app.test_client(), tokens)


def test_supply_dashboard_requires_login(client):
    response = client.get("/api/supply/dashboard")
    assert response.status_code == 401
    assert response.get_json()["success"] is False


def test_supply_role_tokens_cannot_cross_portals(client, supply_data, app):
    raw = app.test_client()
    with app.app_context():
        store_user = User.query.filter_by(username="store_demo").one()
        supplier_user = User.query.filter_by(username="supplier_demo").one()
        admin_user = User.query.filter_by(username="demo").one()
        store_token = issue_session(store_user)[0]
        supplier_token = issue_session(supplier_user)[0]
        admin_token = issue_session(admin_user)[0]
        store_account_id = store_user.store_id

    store_headers = {"Authorization": f"Bearer {store_token}"}
    supplier_headers = {"Authorization": f"Bearer {supplier_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    ok_store = raw.get("/api/supply/dashboard?role=store", headers=store_headers)
    assert ok_store.status_code == 200, ok_store.get_json()
    assert ok_store.get_json()["data"]["scope"]["role"] == "store"
    assert len(ok_store.get_json()["data"]["stores"]) == 1
    store_session = raw.get("/api/supply/session", headers=store_headers)
    assert store_session.status_code == 200
    store_identity = store_session.get_json()["data"]
    assert store_identity["role"] == "store"
    assert store_identity["supplier"] is None
    assert store_identity["bound_store_count"] == 1

    with app.app_context():
        other_store = next(
            store.id
            for store in Store.query.order_by(Store.id.asc()).all()
            if store.id != store_account_id
        )
    cross_store = raw.get(
        f"/api/supply/dashboard?role=store&store_id={other_store}", headers=store_headers
    )
    assert cross_store.status_code == 403
    assert "本店" in cross_store.get_json()["message"]

    as_admin = raw.get("/api/supply/dashboard?role=admin", headers=store_headers)
    assert as_admin.status_code == 403
    assert as_admin.get_json()["code"] == 40300

    supplier_ok = raw.get("/api/supply/dashboard?role=supplier", headers=supplier_headers)
    assert supplier_ok.status_code == 200
    assert supplier_ok.get_json()["data"]["scope"]["role"] == "supplier"
    assert len(supplier_ok.get_json()["data"]["stores"]) == 3

    supplier_as_admin = raw.get("/api/supply/dashboard?role=admin", headers=supplier_headers)
    assert supplier_as_admin.status_code == 403

    admin_ok = raw.get("/api/supply/dashboard?role=admin", headers=admin_headers)
    assert admin_ok.status_code == 200
    assert len(admin_ok.get_json()["data"]["stores"]) == 4
    admin_as_store = raw.get("/api/supply/dashboard?role=store", headers=admin_headers)
    assert admin_as_store.status_code == 403

    with app.app_context():
        forbidden = SupplyAuditLog.query.filter_by(action="forbidden").all()
        assert len(forbidden) >= 2
        assert all(log.result == "failed" for log in forbidden)


def test_supply_auto_login_routes_by_account_role(app, supply_data):
    raw = app.test_client()
    expected = {
        "store_demo": "store",
        "supplier_demo": "supplier",
        "demo": "admin",
    }
    for name, role in expected.items():
        response = raw.post(
            "/api/supply/auth/login",
            json={"portal": "auto", "username": name, "password": "demo123456"},
        )
        assert response.status_code == 200, response.get_json()
        assert response.get_json()["data"]["session"]["role"] == role

    unbound_name = f"autologin{uuid4().hex[:8]}"
    registered = raw.post(
        "/api/auth/register",
        json={"username": unbound_name, "password": "Test123456", "display_name": "自动分流测试"},
    )
    assert registered.status_code == 201, registered.get_json()
    unbound = raw.post(
        "/api/supply/auth/login",
        json={"portal": "auto", "username": unbound_name, "password": "Test123456"},
    )
    assert unbound.status_code == 200, unbound.get_json()
    assert unbound.get_json()["data"]["session"]["onboarding_required"] is True
    assert unbound.get_json()["data"]["session"]["role"] == "store"

    bound = raw.post(
        "/api/supply/auth/login",
        json={
            "portal": "auto",
            "username": unbound_name,
            "password": "Test123456",
            "invite_code": "ST-2F7K",
        },
    )
    assert bound.status_code == 200, bound.get_json()
    session = bound.get_json()["data"]["session"]
    assert session["onboarding_required"] is False
    assert session["role"] == "store"
    assert session["store_id"]


def test_supply_login_entry_is_bound_to_account_role(app, supply_data):
    raw = app.test_client()
    login = raw.post(
        "/api/supply/auth/login",
        json={"portal": "store", "username": "store_demo", "password": "demo123456"},
    )
    assert login.status_code == 200, login.get_json()
    payload = login.get_json()["data"]
    assert payload["session"]["role"] == "store"
    with app.app_context():
        assert payload["session"]["store_id"] == Store.query.order_by(Store.id.asc()).first().id
    assert payload["user"]["supply_role"] == "store"
    # 演示账号登录后仍可在顶部切换演示身份，但正式门店账号不会出现该按钮。
    assert payload["session"]["can_demo_switch"] is True

    config = raw.get("/api/supply/auth/config")
    assert config.status_code == 200
    assert config.get_json()["data"]["demo_mode"] is True

    store_headers = {"Authorization": f"Bearer {payload['token']}"}
    reset_denied = raw.post("/api/supply/demo-reset", headers=store_headers, json={})
    assert reset_denied.status_code == 403

    wrong_portal = raw.post(
        "/api/supply/auth/login",
        json={"portal": "admin", "username": "store_demo", "password": "demo123456"},
    )
    assert wrong_portal.status_code == 403

    admin_wrong_portal = raw.post(
        "/api/supply/auth/login",
        json={"portal": "supplier", "username": "demo", "password": "demo123456"},
    )
    assert admin_wrong_portal.status_code == 403

    with app.app_context():
        demo_family = User.query.filter_by(username="demo").one()
        demo_family_token, _ = issue_session(demo_family)
    demo_headers = {"Authorization": f"Bearer {demo_family_token}"}

    demo = raw.post(
        "/api/supply/auth/demo-session",
        headers=demo_headers,
        json={"portal": "supplier"},
    )
    assert demo.status_code == 200, demo.get_json()
    assert demo.get_json()["data"]["session"]["role"] == "supplier"

    demo_store = raw.post(
        "/api/supply/auth/demo-session",
        headers=demo_headers,
        json={"portal": "store"},
    )
    assert demo_store.status_code == 200, demo_store.get_json()
    demo_store_session = demo_store.get_json()["data"]["session"]
    assert demo_store_session["role"] == "store"
    assert demo_store_session["store_name"] == "社区店"
    assert demo_store_session["can_demo_switch"] is True

    with app.app_context():
        east = Store.query.filter_by(code="ST-EAST-01").first()

    targeted_store = raw.post(
        "/api/supply/auth/demo-session",
        headers=demo_headers,
        json={"portal": "store", "store_id": east.id},
    )
    assert targeted_store.status_code == 200, targeted_store.get_json()
    targeted_session = targeted_store.get_json()["data"]["session"]
    assert targeted_session["store_id"] == east.id
    assert targeted_session["store_name"] == east.name

    missing_store = raw.post(
        "/api/supply/auth/demo-session",
        headers=demo_headers,
        json={"portal": "store", "store_id": 999999},
    )
    assert missing_store.status_code == 404


def test_supply_demo_session_rejects_normal_account_and_audits(app, supply_data):
    raw = app.test_client()
    registered = raw.post(
        "/api/auth/register",
        json={"username": "ordinary_demo_denied", "password": "Test123456"},
    )
    assert registered.status_code == 201, registered.get_json()
    data = registered.get_json()["data"]
    headers = {"Authorization": f"Bearer {data['token']}"}

    denied = raw.post(
        "/api/supply/auth/demo-session",
        headers=headers,
        json={"portal": "store"},
    )
    assert denied.status_code == 403
    assert "普通账号" in denied.get_json()["message"]

    with app.app_context():
        log = (
            SupplyAuditLog.query.filter_by(action="forbidden")
            .order_by(SupplyAuditLog.id.desc())
            .first()
        )
        assert log is not None
        assert log.user_id == data["user"]["id"]
        assert log.result == "failed"
        assert log.object_no == "POST /api/supply/auth/demo-session"
        assert "普通账号尝试创建企业演示会话" in log.detail

    anonymous = raw.post("/api/supply/auth/demo-session", json={"portal": "store"})
    assert anonymous.status_code == 401


def test_supply_public_demo_login_opens_three_roles(app, supply_data):
    """企业登录页一键演示：无需 C 端会话，但只能创建预置 demo 角色。"""
    raw = app.test_client()
    for portal in ("store", "supplier", "admin"):
        response = raw.post("/api/supply/auth/demo-login", json={"portal": portal})
        assert response.status_code == 200, response.get_json()
        data = response.get_json()["data"]
        assert data["session"]["role"] == portal
        assert data["token"]

    invalid = raw.post("/api/supply/auth/demo-login", json={"portal": "store_demo"})
    assert invalid.status_code == 400

    app.config["SUPPLY_DEMO_MODE"] = False
    try:
        disabled = raw.post("/api/supply/auth/demo-login", json={"portal": "store"})
        assert disabled.status_code == 403
    finally:
        app.config["SUPPLY_DEMO_MODE"] = True


def test_register_store_with_st_code_binds_supplier_immediately(app, supply_data):
    raw = app.test_client()
    with app.app_context():
        invite = SupplyInvite.query.filter_by(code_type="store", status="active").first()
        assert invite is not None
        invite_code = invite.code
        supplier_id = invite.supplier_id
        before_used = invite.used_count

    suffix = uuid4().hex[:6]
    response = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "store",
            "username": f"streg{suffix}",
            "password": "Store12345",
            "company_name": f"注册直连门店-{suffix}",
            "contact_name": "注册直连门店",
            "phone": "13800007777",
            "invite_code": invite_code,
        },
    )
    assert response.status_code == 201, response.get_json()
    session = response.get_json()["data"]["session"]
    assert session["role"] == "store"
    assert session["supplier_id"] == supplier_id
    assert session["supplier_name"]

    with app.app_context():
        store = Store.query.filter_by(name=f"注册直连门店-{suffix}").one()
        assert store.supplier_id == supplier_id
        used_invite = SupplyInvite.query.filter_by(code=invite_code).one()
        assert used_invite.used_count == before_used + 1
        assert SupplyAuditLog.query.filter_by(action="join_store", store_id=store.id).first() is not None


def test_register_store_with_sup_code_creates_pending_application(app, supply_data):
    raw = app.test_client()
    with app.app_context():
        invite = SupplyInvite.query.filter_by(code_type="supplier", status="active").first()
        assert invite is not None
        invite_code = invite.code
        supplier_id = invite.supplier_id

    suffix = uuid4().hex[:6]
    response = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "store",
            "username": f"supreg{suffix}",
            "password": "Store12345",
            "company_name": f"注册申请门店-{suffix}",
            "contact_name": "注册申请门店",
            "phone": "13800008888",
            "invite_code": invite_code,
        },
    )
    assert response.status_code == 201, response.get_json()
    session = response.get_json()["data"]["session"]
    assert session["role"] == "store"
    with app.app_context():
        store = Store.query.filter_by(name=f"注册申请门店-{suffix}").one()
        assert store.supplier_id is None
        application = SupplyStoreApplication.query.filter_by(
            store_id=store.id, supplier_id=supplier_id, status="pending"
        ).first()
        assert application is not None
        assert application.invite_id is not None


def test_enterprise_demo_logout_keeps_family_session(app, supply_data):
    raw = app.test_client()
    with app.app_context():
        family = User.query.filter_by(username="demo").first()
        family_token, _ = issue_session(family)

    demo = raw.post(
        "/api/supply/auth/demo-session",
        headers={"Authorization": f"Bearer {family_token}"},
        json={"portal": "admin"},
    )
    assert demo.status_code == 200, demo.get_json()
    supply_token = demo.get_json()["data"]["token"]
    assert supply_token != family_token

    logged_out = raw.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {supply_token}"},
    )
    assert logged_out.status_code == 200

    family_me = raw.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {family_token}"},
    )
    assert family_me.status_code == 200, family_me.get_json()
    assert family_me.get_json()["data"]["user"]["username"] == "demo"

    supply_me = raw.get(
        "/api/supply/session",
        headers={"Authorization": f"Bearer {supply_token}"},
    )
    assert supply_me.status_code == 401


def test_supplier_can_onboard_with_sup_invite(app, supply_data):
    raw = app.test_client()
    registered = raw.post(
        "/api/auth/register",
        json={"username": "invitee_supplier", "password": "Test123456"},
    )
    assert registered.status_code == 201, registered.get_json()

    with app.app_context():
        invite = SupplyInvite.query.filter_by(code_type="supplier", status="active").first()
        assert invite is not None
        invite_code = invite.code

    login = raw.post(
        "/api/supply/auth/login",
        json={
            "portal": "supplier",
            "username": "invitee_supplier",
            "password": "Test123456",
            "invite_code": invite_code,
        },
    )
    assert login.status_code == 200, login.get_json()
    payload = login.get_json()["data"]
    assert payload["session"]["role"] == "supplier"
    assert payload["session"]["supplier_id"]
    assert payload["session"]["can_demo_switch"] is False
    assert payload["user"]["supply_role"] == "supplier"

    dashboard = raw.get(
        "/api/supply/dashboard?role=supplier",
        headers={"Authorization": f"Bearer {payload['token']}"},
    )
    assert dashboard.status_code == 200
    assert dashboard.get_json()["data"]["scope"]["role"] == "supplier"


def test_supply_demo_session_respects_demo_mode_switch(app, supply_data):
    raw = app.test_client()
    with app.app_context():
        demo_user = User.query.filter_by(username="demo").one()
        token, _ = issue_session(demo_user)
    headers = {"Authorization": f"Bearer {token}"}
    app.config["SUPPLY_DEMO_MODE"] = False
    try:
        config = raw.get("/api/supply/auth/config")
        assert config.status_code == 200
        assert config.get_json()["data"]["demo_mode"] is False
        denied = raw.post(
            "/api/supply/auth/demo-session",
            headers=headers,
            json={"portal": "admin"},
        )
        assert denied.status_code == 403
    finally:
        app.config["SUPPLY_DEMO_MODE"] = True


def test_supply_dashboard_seed_state(client, auth, supply_data, app):
    response = client.get("/api/supply/dashboard?role=admin", headers=auth)
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]

    assert len(data["stores"]) == 4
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
    assert metrics["fulfillment_rate"] == round(metrics["received"] / metrics["requests"] * 100, 1)
    assert metrics["trends"]["requests"]["label"] == "较昨日"
    assert metrics["trends"]["shortage"]["current"] == metrics["today_shortage"]
    assert len(data["invites"]) >= 3
    assert {item["code_type"] for item in data["invites"]} == {"store", "supplier"}
    assert data["scope"]["role"] == "admin" or data["scope"]["role"] == "supplier"

    urgent = next(item for item in data["requests"] if item["urgency"] == "urgent")
    assert urgent["status"] == "pending"
    shortage = next(item for item in data["requests"] if item["substitute_name"])
    assert shortage["substitute_name"] == "龙利鱼柳"
    assert "低于要货量" in shortage["shortage_reason"]

    with app.app_context():
        assert Store.query.count() == 4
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
            "expected_at": future_time(),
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
            "estimated_arrival_at": future_time(36),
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
        "expected_at": future_time(),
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
    assert {item["ingredient_name"] for item in normal_pending} == {"东北大米", "鲜鸡蛋"}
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

    # 巴沙鱼柳在演示基线中已进入配货中，并带龙利鱼柳替代；它不属于本轮待接单批处理。
    fish = next(item for item in dashboard["requests"] if item["ingredient_name"] == "巴沙鱼柳")
    assert fish["status"] == "allocating"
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
            "estimated_arrival_at": future_time(36),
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
        family_demo = User.query.filter_by(username="demo").first()
        family_pantry_before = PantryItem.query.filter_by(user_id=family_demo.id).count()
        family_profile_before = HealthProfile.query.filter_by(user_id=family_demo.id).count()
        family_name_before = family_demo.display_name

    reset = client.post("/api/supply/demo-reset", headers=auth, json={})
    assert reset.status_code == 200, reset.get_json()
    data = reset.get_json()["data"]
    assert data["stores"] == 4
    assert data["inventory"] == 15
    assert data["requests"] == 8
    assert len(data["dashboard"]["requests"]) == 8
    assert data["dashboard"]["metrics"]["urgent_open"] == 1

    # 企业版重置只重建三类企业演示数据，张三家庭的厨房库存与身份不受影响。
    with app.app_context():
        family_demo = User.query.filter_by(username="demo").first()
        assert family_demo.display_name == family_name_before
        assert family_demo.is_demo is True
        assert PantryItem.query.filter_by(user_id=family_demo.id).count() == family_pantry_before
        assert (
            HealthProfile.query.filter_by(user_id=family_demo.id).count()
            == family_profile_before
        )


def test_demo_reset_preserves_self_registered_networks(client, admin_auth, supply_data, app):
    raw = app.test_client()
    suffix = uuid4().hex[:6]
    supplier = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "supplier",
            "username": f"keepsup{suffix}",
            "password": "Owner12345",
            "company_name": f"保留测试供应链-{suffix}",
            "contact_name": "保留 Owner",
            "phone": "13800001212",
        },
    )
    assert supplier.status_code == 201, supplier.get_json()
    supplier_data = supplier.get_json()["data"]
    supplier_headers = {"Authorization": f"Bearer {supplier_data['token']}"}
    supplier_id = supplier_data["session"]["supplier_id"]

    store = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "store",
            "username": f"keepstore{suffix}",
            "password": "Store12345",
            "company_name": f"保留测试门店-{suffix}",
            "contact_name": "保留门店",
            "phone": "13800001313",
        },
    )
    assert store.status_code == 201, store.get_json()
    store_data = store.get_json()["data"]
    store_headers = {"Authorization": f"Bearer {store_data['token']}"}
    store_id = store_data["session"]["store_id"]

    invite = raw.post(
        "/api/supply/invites",
        headers=supplier_headers,
        json={"code_type": "store", "label": "保留码", "max_uses": 2},
    )
    assert invite.status_code == 201, invite.get_json()
    st_code = invite.get_json()["data"]["invite"]["code"]
    joined = raw.post(
        f"/api/supply/collaboration/store/join?store_id={store_id}",
        headers=store_headers,
        json={"store_id": store_id, "invite_code": st_code},
    )
    assert joined.status_code == 200, joined.get_json()

    reset = client.post("/api/supply/demo-reset", headers=admin_auth, json={})
    assert reset.status_code == 200, reset.get_json()

    with app.app_context():
        assert SupplySupplier.query.filter_by(id=supplier_id).count() == 1
        kept_store = Store.query.filter_by(id=store_id).first()
        assert kept_store is not None
        assert kept_store.supplier_id == supplier_id
        assert SupplyInvite.query.filter_by(code=st_code, supplier_id=supplier_id).count() == 1
        assert User.query.filter_by(username=supplier_data["user"]["username"]).count() == 1

    # 真实网络的企业 Token 在演示重置后仍然有效，且仍能看到自己的 1 家门店。
    dashboard = raw.get("/api/supply/dashboard", headers=supplier_headers)
    assert dashboard.status_code == 200, dashboard.get_json()
    data = dashboard.get_json()["data"]
    assert data["scope"]["supplier_id"] == supplier_id
    assert [item["id"] for item in data["stores"]] == [store_id]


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
            "expected_at": future_time(),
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
            "expected_at": future_time(),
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
        "expected_at": future_time(),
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
    # 重置只恢复有效期/余量，不更换邀请码；已绑定关系也保持不变。
    assert refreshed_invite["code"] == supplier_invite["code"]
    assert refreshed_invite["code"].startswith("SUP-")
    assert refreshed_invite["used_count"] == 0

    revoked = client.post(
        f"/api/supply/invites/{store_invite['id']}/revoke?role=admin", headers=auth
    )
    assert revoked.status_code == 200
    assert revoked.get_json()["data"]["invite"]["status"] == "revoked"
    # 已作废码只能留档：不可重置、不可重复作废。
    assert (
        client.post(
            f"/api/supply/invites/{store_invite['id']}/refresh?role=admin", headers=auth
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/supply/invites/{store_invite['id']}/revoke?role=admin", headers=auth
        ).status_code
        == 409
    )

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
            "expected_at": future_time(),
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
    # 已作废码按规则不可重置；这里取有效码验证越权/Owner 重置边界。
    invite_id = next(item for item in full["invites"] if item["is_valid"])["id"]
    store_scope = f"role=store&store_id={store['id']}"
    supplier_scope = "role=supplier"

    assert client.get(f"/api/supply/invites?{store_scope}", headers=auth).status_code == 403
    supplier_invites = client.get(f"/api/supply/invites?{supplier_scope}", headers=auth)
    assert supplier_invites.status_code == 200
    supplier_network_id = full["supplier_options"][0]["id"]
    assert supplier_invites.get_json()["data"]["items"]
    assert all(
        item["supplier_id"] == supplier_network_id
        for item in supplier_invites.get_json()["data"]["items"]
    )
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
    # 供货商 Owner 可以管理自己网络的邀请码（含刷新），但门店仍不允许。
    assert (
        client.post(f"/api/supply/invites/{invite_id}/refresh?{supplier_scope}", headers=auth).status_code
        == 200
    )
    assert client.get(f"/api/supply/audit-logs?{store_scope}", headers=auth).status_code == 403
    # 供货商 Owner 可查看本网络审计，但不能借此读取指挥台全局审计。
    assert client.get(f"/api/supply/audit-logs?{supplier_scope}", headers=auth).status_code == 200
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
    assert len(admin["stores"]) == 4
    assert len(admin["store_options"]) == 4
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
                "expected_at": future_time(),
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


def test_supplier_self_registration_becomes_owner_with_st_code(app):
    raw = app.test_client()
    suffix = uuid4().hex[:6]
    username = f"sup{suffix}"
    response = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "supplier",
            "username": username,
            "password": "Owner12345",
            "company_name": f"青石镇鲜达供应链-{suffix}",
            "contact_name": "周 Owner",
            "phone": "13800001111",
            "address": "青石镇产业园 1 号",
        },
    )
    assert response.status_code == 201, response.get_json()
    data = response.get_json()["data"]
    token = data["token"]
    identity = data["session"]
    assert identity["role"] == "supplier"
    assert identity["is_network_owner"] is True
    assert identity["is_bound"] is True
    assert identity["supplier"]["owner_user_id"] == data["user"]["id"]

    headers = {"Authorization": f"Bearer {token}"}
    dashboard = raw.get("/api/supply/dashboard", headers=headers)
    assert dashboard.status_code == 200, dashboard.get_json()
    supplier_scope = dashboard.get_json()["data"]["scope"]
    assert supplier_scope["role"] == "supplier"
    assert supplier_scope["supplier_name"] == f"青石镇鲜达供应链-{suffix}"
    collaboration = dashboard.get_json()["data"]["collaboration"]["supplier"]
    assert collaboration["is_owner"] is True
    assert collaboration["pending_application_count"] == 0

    invites = raw.get("/api/supply/invites", headers=headers)
    assert invites.status_code == 200
    invite_types = {item["code_type"] for item in invites.get_json()["data"]["items"]}
    assert invite_types == {"store", "supplier"}

    sup_attempt = raw.post(
        "/api/supply/invites",
        headers=headers,
        json={"code_type": "supplier", "label": "越权 SUP"},
    )
    assert sup_attempt.status_code == 403
    assert "只能生成门店邀请码" in sup_attempt.get_json()["message"]

    st_created = raw.post(
        "/api/supply/invites",
        headers=headers,
        json={
            "code_type": "store",
            "label": "青石镇门店协同",
            "expires_days": 7,
            "max_uses": 5,
            "single_use": False,
        },
    )
    assert st_created.status_code == 201, st_created.get_json()
    st_code = st_created.get_json()["data"]["invite"]["code"]
    assert st_code.startswith("ST-")

    with app.app_context():
        user = User.query.filter_by(username=username).first()
        supplier = SupplySupplier.query.filter_by(id=identity["supplier_id"]).first()
        assert user is not None and supplier is not None
        assert supplier.owner_user_id == user.id
        assert SupplyInvite.query.filter_by(code=st_code, supplier_id=supplier.id).first() is not None
        audit = SupplyAuditLog.query.filter_by(
            action="register_enterprise", object_no=username
        ).first()
        assert audit is not None


def test_store_self_registration_direct_st_binding_and_full_fulfillment(app):
    raw = app.test_client()
    suffix = uuid4().hex[:6]
    supplier_register = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "supplier",
            "username": f"supful{suffix}",
            "password": "Owner12345",
            "company_name": f"直连测试供应链-{suffix}",
            "contact_name": "直连供货商",
            "phone": "13800002222",
        },
    )
    assert supplier_register.status_code == 201, supplier_register.get_json()
    supplier_data = supplier_register.get_json()["data"]
    supplier_headers = {"Authorization": f"Bearer {supplier_data['token']}"}

    store_register = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "store",
            "username": f"storeful{suffix}",
            "password": "Store12345",
            "company_name": f"直连测试门店-{suffix}",
            "contact_name": "直连门店",
            "phone": "13800003333",
        },
    )
    assert store_register.status_code == 201, store_register.get_json()
    store_data = store_register.get_json()["data"]
    store_headers = {"Authorization": f"Bearer {store_data['token']}"}
    store_id = store_data["session"]["store_id"]
    assert store_data["session"]["is_bound"] is False

    st_created = raw.post(
        "/api/supply/invites",
        headers=supplier_headers,
        json={"code_type": "store", "label": "直连门店码", "max_uses": 1},
    )
    assert st_created.status_code == 201, st_created.get_json()
    st_code = st_created.get_json()["data"]["invite"]["code"]

    joined = raw.post(
        f"/api/supply/collaboration/store/join?store_id={store_id}",
        headers=store_headers,
        json={"store_id": store_id, "invite_code": st_code},
    )
    assert joined.status_code == 200, joined.get_json()
    assert joined.get_json()["data"]["collaboration"]["store"]["supplier"]["id"] == supplier_data["session"]["supplier_id"]

    created = raw.post(
        "/api/supply/requests",
        headers=store_headers,
        json={
            "store_id": store_id,
            "ingredient_name": "直连鲜蔬菜",
            "category": "vegetable",
            "quantity": 8,
            "unit": "kg",
            "expected_at": future_time(48),
            "urgency": "normal",
            "note": "自注册直连要货",
        },
    )
    assert created.status_code == 201, created.get_json()
    request_id = created.get_json()["data"]["request"]["id"]

    accepted = raw.post(f"/api/supply/requests/{request_id}/accept", headers=supplier_headers)
    assert accepted.status_code == 200, accepted.get_json()
    allocated = raw.post(
        f"/api/supply/requests/{request_id}/allocate",
        headers=supplier_headers,
        json={"supplier_quantity": 8, "batch_no": "B-DIRECT-001", "trace_origin": "青石镇基地"},
    )
    assert allocated.status_code == 200, allocated.get_json()
    shipped = raw.post(
        f"/api/supply/requests/{request_id}/ship",
        headers=supplier_headers,
        json={
            "carrier": "直连冷链",
            "tracking_no": "DIRECT-0001",
            "estimated_arrival_at": future_time(60),
            "note": "乡镇直配",
        },
    )
    assert shipped.status_code == 200, shipped.get_json()
    received = raw.post(f"/api/supply/requests/{request_id}/receive", headers=store_headers, json={})
    assert received.status_code == 200, received.get_json()
    received_item = received.get_json()["data"]["request"]
    assert received_item["status"] == "received"
    assert received_item["batch_no"] == "B-DIRECT-001"
    assert received_item["tracking_no"] == "DIRECT-0001"

    # 另一家供货商不能接该网络门店的单，也不能读其数据。
    other_supplier = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "supplier",
            "username": f"supother{suffix}",
            "password": "Owner12345",
            "company_name": f"其他供应链-{suffix}",
            "contact_name": "其他供货商",
            "phone": "13800004444",
        },
    )
    assert other_supplier.status_code == 201, other_supplier.get_json()
    other_headers = {"Authorization": f"Bearer {other_supplier.get_json()['data']['token']}"}
    assert raw.post(
        f"/api/supply/requests/{request_id}/accept", headers=other_headers
    ).status_code == 403
    assert raw.post(
        f"/api/supply/requests/{request_id}/ship",
        headers=other_headers,
        json={"carrier": "越权物流", "tracking_no": "X"},
    ).status_code == 403

    with app.app_context():
        actions = {
            row.action
            for row in SupplyAuditLog.query.filter_by(
                object_type="request", object_id=request_id
            ).all()
        }
        assert {
            "create_request",
            "accept_request",
            "allocate_request",
            "ship_request",
            "receive_request",
        }.issubset(actions)
        assert SupplyInvite.query.filter_by(code=st_code).first().used_count == 1


def test_store_sup_search_application_approve_reject_and_cancel(client, auth, supply_data, app):
    raw = app.test_client()
    admin = client.get("/api/supply/dashboard?role=admin", headers=auth).get_json()["data"]
    supplier = admin["supplier_options"][0]
    sup_invite = next(
        item
        for item in admin["invites"]
        if item["code_type"] == "supplier" and item["is_valid"]
    )
    suffix = uuid4().hex[:6]

    def register_store(label: str) -> tuple[dict, dict[str, str], int]:
        response = raw.post(
            "/api/supply/auth/register",
            json={
                "portal": "store",
                "username": f"apply{suffix}{label}",
                "password": "Store12345",
                "company_name": f"申请测试门店-{label}-{suffix}",
                "contact_name": f"申请人{label}",
                "phone": "13800005555",
            },
        )
        assert response.status_code == 201, response.get_json()
        data = response.get_json()["data"]
        return data, {"Authorization": f"Bearer {data['token']}"}, data["session"]["store_id"]

    store_one, headers_one, store_one_id = register_store("a")
    applied = raw.post(
        f"/api/supply/collaboration/store/apply?store_id={store_one_id}",
        headers=headers_one,
        json={"invite_code": sup_invite["code"], "message": "本店做社区生鲜，申请日配"},
    )
    assert applied.status_code == 200, applied.get_json()
    application = applied.get_json()["data"]["application"]
    assert application["status"] == "pending"
    assert application["supplier_id"] == supplier["id"]
    assert application["message"] == "本店做社区生鲜，申请日配"

    pending_dashboard = raw.get("/api/supply/dashboard", headers=headers_one).get_json()["data"]
    assert pending_dashboard["collaboration"]["store"]["bound"] is False
    assert pending_dashboard["collaboration"]["store"]["pending_application"]["id"] == application["id"]

    # 非本网络供货商不能审批，也不能看到这条申请。
    other_supplier = raw.post(
        "/api/supply/auth/register",
        json={
            "portal": "supplier",
            "username": f"supapprove{suffix}",
            "password": "Owner12345",
            "company_name": f"审批隔离供应链-{suffix}",
            "contact_name": "其他 Owner",
            "phone": "13800006666",
        },
    )
    assert other_supplier.status_code == 201, other_supplier.get_json()
    other_headers = {"Authorization": f"Bearer {other_supplier.get_json()['data']['token']}"}
    assert raw.post(
        f"/api/supply/store-applications/{application['id']}/approve",
        headers=other_headers,
        json={},
    ).status_code == 403
    other_list = raw.get("/api/supply/store-applications?status=all", headers=other_headers)
    assert other_list.status_code == 200
    assert all(item["id"] != application["id"] for item in other_list.get_json()["data"]["items"])

    supplier_list = client.get(
        "/api/supply/store-applications?status=pending&role=supplier", headers=auth
    )
    assert supplier_list.status_code == 200
    assert any(item["id"] == application["id"] for item in supplier_list.get_json()["data"]["items"])

    approved = client.post(
        f"/api/supply/store-applications/{application['id']}/approve?role=supplier",
        headers=auth,
        json={"review_note": "欢迎加入，次日开始配送"},
    )
    assert approved.status_code == 200, approved.get_json()
    bound_dashboard = raw.get("/api/supply/dashboard", headers=headers_one).get_json()["data"]
    assert bound_dashboard["collaboration"]["store"]["bound"] is True
    assert bound_dashboard["collaboration"]["store"]["supplier"]["id"] == supplier["id"]

    # 搜索申请 → 门店撤销 → 再申请 → 供货商拒绝。
    store_two, headers_two, store_two_id = register_store("b")
    searched = raw.get("/api/supply/suppliers/search", headers=headers_two)
    assert searched.status_code == 200
    found = searched.get_json()["data"]["items"]
    assert any(item["id"] == supplier["id"] for item in found)
    assert all("inventory" not in item and "requests" not in item for item in found)

    searched_apply = raw.post(
        f"/api/supply/collaboration/store/apply?store_id={store_two_id}",
        headers=headers_two,
        json={"supplier_id": supplier["id"], "message": "通过搜索申请"},
    )
    assert searched_apply.status_code == 200, searched_apply.get_json()
    second_id = searched_apply.get_json()["data"]["application"]["id"]

    cancelled = raw.post(
        f"/api/supply/collaboration/store/application/cancel?store_id={store_two_id}",
        headers=headers_two,
        json={},
    )
    assert cancelled.status_code == 200, cancelled.get_json()
    assert cancelled.get_json()["data"]["application"]["status"] == "cancelled"

    reapplied = raw.post(
        f"/api/supply/collaboration/store/apply?store_id={store_two_id}",
        headers=headers_two,
        json={"invite_code": sup_invite["code"], "message": "撤销后重新申请"},
    )
    assert reapplied.status_code == 200, reapplied.get_json()
    third_id = reapplied.get_json()["data"]["application"]["id"]
    assert third_id != second_id

    rejected = client.post(
        f"/api/supply/store-applications/{third_id}/reject?role=supplier",
        headers=auth,
        json={"review_note": "配送范围暂不覆盖该乡镇"},
    )
    assert rejected.status_code == 200, rejected.get_json()
    rejected_store = raw.get("/api/supply/dashboard", headers=headers_two).get_json()["data"]
    latest = rejected_store["collaboration"]["store"]["application"]
    assert latest["status"] == "rejected"
    assert latest["review_note"] == "配送范围暂不覆盖该乡镇"
    assert rejected_store["collaboration"]["store"]["bound"] is False

    # 门店登录时直接输入 SUP 码也应生成待审批申请，而不是立即绑定。
    store_three, _, store_three_id = register_store("c")
    login_with_sup = raw.post(
        "/api/supply/auth/login",
        json={
            "portal": "store",
            "username": f"apply{suffix}c",
            "password": "Store12345",
            "invite_code": sup_invite["code"],
        },
    )
    assert login_with_sup.status_code == 200, login_with_sup.get_json()
    login_data = login_with_sup.get_json()["data"]
    login_headers = {"Authorization": f"Bearer {login_data['token']}"}
    login_dashboard = raw.get("/api/supply/dashboard", headers=login_headers).get_json()["data"]
    assert login_dashboard["collaboration"]["store"]["bound"] is False
    assert (
        login_dashboard["collaboration"]["store"]["pending_application"]["supplier_id"]
        == supplier["id"]
    )
    assert store_three["session"]["store_id"] == store_three_id

    with app.app_context():
        assert SupplyStoreApplication.query.filter_by(id=application["id"]).first().status == "approved"
        assert SupplyStoreApplication.query.filter_by(id=third_id).first().status == "rejected"
        actions = {
            row.action
            for row in SupplyAuditLog.query.filter(
                SupplyAuditLog.action.in_(
                    [
                        "apply_store_binding",
                        "cancel_store_binding",
                        "approve_store_binding",
                        "reject_store_binding",
                    ]
                )
            ).all()
        }
        assert actions == {
            "apply_store_binding",
            "cancel_store_binding",
            "approve_store_binding",
            "reject_store_binding",
        }
