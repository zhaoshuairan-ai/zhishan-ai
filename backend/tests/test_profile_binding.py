"""个人资料 / 企业绑定 / 未绑定隔离回归测试。"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest

from app.extensions import db
from app.models import Store, SupplyAuditLog, SupplyInvite, SupplySupplier, User, utcnow
from app.seed.supply_seed import _ensure_supply_supplier, seed_supply_demo
from app.utils.security import issue_session


@pytest.fixture()
def supply_data(app):
    with app.app_context():
        seed_supply_demo(force=True)


def username(prefix: str) -> str:
    return f"{prefix}{uuid4().hex[:8]}"


def register(client, prefix: str = "bind") -> tuple[str, str, dict]:
    name = username(prefix)
    resp = client.post(
        "/api/auth/register",
        json={"username": name, "password": "Test123456", "display_name": f"用户{name[-4:]}"},
    )
    assert resp.status_code == 201, resp.get_json()
    data = resp.get_json()["data"]
    return name, data["token"], data["user"]


def supply_login(client, portal: str, name: str, invite_code: str | None = None):
    payload = {"portal": portal, "username": name, "password": "Test123456"}
    if invite_code:
        payload["invite_code"] = invite_code
    return client.post("/api/supply/auth/login", json=payload)


def make_invite(app, *, code_type="store", max_uses=2, used_count=0, status="active", expires_days=1):
    with app.app_context():
        supplier = SupplySupplier.query.filter_by(invite_code="SUP-8K2M").one()
        invite = SupplyInvite(
            code=f"{'ST' if code_type == 'store' else 'SUP'}-{uuid4().hex[:6].upper()}",
            code_type=code_type,
            supplier_id=supplier.id,
            label="测试邀请码",
            max_uses=max_uses,
            single_use=max_uses == 1,
            used_count=used_count,
            status=status,
            expires_at=utcnow() + timedelta(days=expires_days),
        )
        db.session.add(invite)
        db.session.commit()
        return invite.code


def test_new_account_starts_blank_and_cannot_read_dashboard(client, app, supply_data):
    name, c_token, user = register(client, "blank")
    assert user["supply_role"] is None
    assert user["store_id"] is None
    assert user["supplier_id"] is None

    login = supply_login(client, "store", name)
    assert login.status_code == 200, login.get_json()
    data = login.get_json()["data"]
    session = data["session"]
    assert session["onboarding_required"] is True
    assert session["is_bound"] is False
    assert session["store"] is None
    assert session["store_id"] is None
    assert session["supplier"] is None
    assert session["supplier_id"] is None
    assert "未绑定" in session["binding_notice"]

    headers = {"Authorization": f"Bearer {data['token']}"}
    current = client.get("/api/supply/session", headers=headers)
    assert current.status_code == 200
    assert current.get_json()["data"]["store"] is None

    dashboard = client.get("/api/supply/dashboard", headers=headers)
    assert dashboard.status_code == 403
    assert "未开通企业版身份" in dashboard.get_json()["message"]

    with app.app_context():
        fresh = User.query.filter_by(username=name).one()
        assert fresh.supply_role is None
        assert fresh.store_id is None
        assert fresh.supplier_id is None


def test_startup_migration_does_not_claim_new_store(client, app, supply_data):
    with app.app_context():
        store = Store(
            name="新注册未绑定门店",
            code=f"SHOP-{uuid4().hex[:6].upper()}",
            address="测试地址",
            manager="测试店长",
            phone="13900000000",
            status="active",
            supplier_id=None,
        )
        db.session.add(store)
        db.session.commit()
        store_id = store.id

        _ensure_supply_supplier()
        db.session.expire_all()
        assert db.session.get(Store, store_id).supplier_id is None


def test_store_binding_rejects_invalid_expired_revoked_and_exhausted(client, app, supply_data):
    name, _, _ = register(client, "invalid")
    login = supply_login(client, "store", name)
    token = login.get_json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}

    wrong = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": "ST-NOTEXIST"},
    )
    assert wrong.status_code == 400
    assert "邀请码不正确" in wrong.get_json()["message"]

    with app.app_context():
        revoked = SupplyInvite.query.filter_by(code="ST-9Q4T").one()
        assert revoked.status == "revoked"
    revoked_resp = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": "ST-9Q4T"},
    )
    assert revoked_resp.status_code == 409
    assert "已作废" in revoked_resp.get_json()["message"]

    expired_code = make_invite(app, expires_days=-1)
    expired = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": expired_code},
    )
    assert expired.status_code == 409
    assert "已过期" in expired.get_json()["message"]

    exhausted_code = make_invite(app, max_uses=1, used_count=1)
    exhausted = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": exhausted_code},
    )
    assert exhausted.status_code == 409
    assert "使用次数已用完" in exhausted.get_json()["message"]

    # 失败绑定不能给账号写入任何企业角色。
    with app.app_context():
        assert User.query.filter_by(username=name).one().supply_role is None


def test_store_binding_creates_isolated_store_and_audits(client, app, supply_data):
    code = make_invite(app)
    name, _, _ = register(client, "bindok")
    login = supply_login(client, "store", name)
    token = login.get_json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}

    bound = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={
            "mode": "store",
            "invite_code": code,
            "store_name": "独立绑定测试店",
            "contact_name": "赵店长",
            "phone": "13800138000",
        },
    )
    assert bound.status_code == 200, bound.get_json()
    session = bound.get_json()["data"]["session"]
    assert session["onboarding_required"] is False
    assert session["is_bound"] is True
    assert session["store_name"] == "独立绑定测试店"
    assert session["supplier_name"] == "华北优鲜供应链"
    assert session["binding_notice"].startswith("已绑定至独立绑定测试店")
    assert session["contact"]["contact_name"] == "赵店长"

    dashboard = client.get("/api/supply/dashboard", headers=headers)
    assert dashboard.status_code == 200, dashboard.get_json()
    assert dashboard.get_json()["data"]["scope"]["store_name"] == "独立绑定测试店"

    again = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": code},
    )
    assert again.status_code == 409
    assert "已完成企业绑定" in again.get_json()["message"]

    with app.app_context():
        actor = User.query.filter_by(username=name).one()
        assert actor.supply_role == "store"
        assert actor.store_id is not None
        assert Store.query.filter_by(id=actor.store_id).one().supplier_id is not None
        actions = {row.action for row in SupplyAuditLog.query.filter_by(user_id=actor.id).all()}
        assert "join_store" in actions


def test_supplier_binding_uses_sup_invite_and_keeps_scope(client, app, supply_data):
    name, _, _ = register(client, "supbind")
    login = supply_login(client, "supplier", name, invite_code="SUP-8K2M")
    assert login.status_code == 200, login.get_json()
    session = login.get_json()["data"]["session"]
    assert session["role"] == "supplier"
    assert session["onboarding_required"] is False
    assert session["supplier_id"] is not None
    assert session["supplier_name"] == "华北优鲜供应链"

    token = login.get_json()["data"]["token"]
    dashboard = client.get("/api/supply/dashboard?role=supplier", headers={"Authorization": f"Bearer {token}"})
    assert dashboard.status_code == 200

    with app.app_context():
        actor = User.query.filter_by(username=name).one()
        assert actor.supply_role == "supplier"
        assert actor.supplier_id == session["supplier_id"]
        assert {row.action for row in SupplyAuditLog.query.filter_by(user_id=actor.id).all()} >= {
            "join_supplier"
        }


def test_admin_can_assign_unbound_account_to_store_and_supplier(client, app, supply_data):
    name, _, _ = register(client, "assign")
    with app.app_context():
        # 指挥台待分配池只收企业版注册后尚未分配身份的真实账号。
        account = User.query.filter_by(username=name).one()
        account.enterprise_portal = "store"
        db.session.commit()
        admin_token = issue_session(User.query.filter_by(username="demo").one())[0]
        store = Store.query.filter_by(code="ST-EAST-01").one()
        store_id = store.id
    headers = {"Authorization": f"Bearer {admin_token}"}

    listed = client.get("/api/supply/admin/unbound-accounts", headers=headers)
    assert listed.status_code == 200
    assert name in {item["username"] for item in listed.get_json()["data"]["accounts"]}

    assigned = client.post(
        "/api/supply/admin/assign-account",
        headers=headers,
        json={"username": name, "target_type": "store", "target_id": store_id},
    )
    assert assigned.status_code == 200, assigned.get_json()
    assert assigned.get_json()["data"]["user"]["supply_role"] == "store"
    assert assigned.get_json()["data"]["user"]["store_id"] == store_id

    login = supply_login(client, "store", name)
    assert login.status_code == 200
    session = login.get_json()["data"]["session"]
    assert session["onboarding_required"] is False
    assert session["store_id"] == store_id

    # 已绑定账号不能被重复分配。
    again = client.post(
        "/api/supply/admin/assign-account",
        headers=headers,
        json={"username": name, "target_type": "store", "target_id": store_id},
    )
    assert again.status_code == 409

    with app.app_context():
        actor = User.query.filter_by(username=name).one()
        assert SupplyAuditLog.query.filter_by(
            object_id=actor.id, action="assign_enterprise", role="admin", result="success"
        ).count() == 1
        supplier_id = SupplySupplier.query.filter_by(invite_code="SUP-8K2M").one().id

    supplier_name, supplier_token, _ = register(client, "assignsup")
    # 普通账号不能自行调用指挥台分配接口。
    denied = client.post(
        "/api/supply/admin/assign-account",
        headers={"Authorization": f"Bearer {supplier_token}"},
        json={"username": supplier_name, "target_type": "supplier", "target_id": supplier_id},
    )
    assert denied.status_code == 403

    assigned_supplier = client.post(
        "/api/supply/admin/assign-account",
        headers=headers,
        json={"username": supplier_name, "target_type": "supplier", "target_id": supplier_id},
    )
    assert assigned_supplier.status_code == 200, assigned_supplier.get_json()
    supplier_session = supply_login(client, "supplier", supplier_name).get_json()["data"]["session"]
    assert supplier_session["onboarding_required"] is False
    assert supplier_session["supplier_id"] == supplier_id


def test_personal_profile_validation_and_immutable_fields(client, app, supply_data):
    name, token, _ = register(client, "profile")
    headers = {"Authorization": f"Bearer {token}"}

    updated = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={
            "display_name": "小赵",
            "real_name": "赵同学",
            "phone": "13800138000",
            "email": "zhao@example.com",
            "default_city": "上海",
            "family_name": "赵家小厨房",
            "note": "少油少盐",
            "avatar": "mint",
        },
    )
    assert updated.status_code == 200, updated.get_json()
    profile = updated.get_json()["data"]["profile"]
    assert profile["display_name"] == "小赵"
    assert profile["real_name"] == "赵同学"
    assert profile["phone"] == "13800138000"
    assert profile["default_city"] == "上海"
    assert profile["avatar"] == "mint"

    fetched = client.get("/api/auth/profile", headers=headers)
    assert fetched.status_code == 200
    assert fetched.get_json()["data"]["profile"]["family_name"] == "赵家小厨房"

    bad_phone = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"display_name": "小赵", "real_name": "赵同学", "phone": "abc"},
    )
    assert bad_phone.status_code == 400
    assert "手机号" in bad_phone.get_json()["message"]

    bad_email = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"display_name": "小赵", "real_name": "赵同学", "email": "not-an-email"},
    )
    assert bad_email.status_code == 400
    assert "邮箱" in bad_email.get_json()["message"]

    empty_name = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"display_name": "", "real_name": "赵同学"},
    )
    assert empty_name.status_code == 400

    immutable = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"display_name": "小赵", "real_name": "赵同学", "role": "admin", "store_id": 1},
    )
    assert immutable.status_code == 400
    assert "不能在此修改" in immutable.get_json()["message"]

    with app.app_context():
        current = User.query.filter_by(username=name).one()
        assert current.role == "user"
        assert current.store_id is None
        rejected = SupplyAuditLog.query.filter_by(
            user_id=current.id, action="update_profile", result="failed"
        ).all()
        assert rejected


def test_store_contact_update_syncs_user_and_rejects_sensitive_fields(client, app, supply_data):
    code = make_invite(app)
    name, _, _ = register(client, "contact")
    login = supply_login(client, "store", name)
    token = login.get_json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}
    bound = client.post(
        "/api/supply/onboarding/bind",
        headers=headers,
        json={"mode": "store", "invite_code": code, "store_name": "联系资料测试店"},
    )
    assert bound.status_code == 200, bound.get_json()
    store_id = bound.get_json()["data"]["session"]["store_id"]

    updated = client.patch(
        f"/api/supply/profile/contact?role=store&store_id={store_id}",
        headers=headers,
        json={
            "contact_name": "钱店长",
            "phone": "13900139000",
            "business_hours": "08:00-20:00",
            "receiving_note": "后门收货，先测温",
            "display_note": "社区生鲜店",
        },
    )
    assert updated.status_code == 200, updated.get_json()
    data = updated.get_json()["data"]
    assert data["session"]["account_name"] == "钱店长"
    assert data["session"]["contact"]["phone"] == "13900139000"
    assert data["session"]["contact"]["business_hours"] == "08:00-20:00"

    with app.app_context():
        store = db.session.get(Store, store_id)
        user = User.query.filter_by(username=name).one()
        assert store.manager == "钱店长"
        assert store.phone == "13900139000"
        assert store.receiving_note == "后门收货，先测温"
        assert user.display_name == "钱店长"
        assert user.phone == "13900139000"
        assert SupplyAuditLog.query.filter_by(
            user_id=user.id, action="update_contact", result="success"
        ).count() >= 1

    forbidden = client.patch(
        f"/api/supply/profile/contact?role=store&store_id={store_id}",
        headers=headers,
        json={"contact_name": "钱店长", "phone": "13900139000", "store_name": "伪造名称"},
    )
    assert forbidden.status_code == 400
    assert "不能直接修改" in forbidden.get_json()["message"]
    with app.app_context():
        user = User.query.filter_by(username=name).one()
        assert SupplyAuditLog.query.filter_by(
            user_id=user.id, action="update_contact", result="failed"
        ).count() >= 1

    released = client.post(
        f"/api/supply/binding/request-unbind?role=store&store_id={store_id}",
        headers=headers,
        json={"reason": "希望调整供货范围"},
    )
    assert released.status_code == 200
    assert "已提交" in released.get_json()["message"]
    with app.app_context():
        store = db.session.get(Store, store_id)
        assert store.unbind_requested_at is not None
        assert store.unbind_reason == "希望调整供货范围"
        assert SupplyAuditLog.query.filter_by(
            user_id=User.query.filter_by(username=name).one().id, action="request_unbind"
        ).count() == 1


def test_supplier_and_admin_contact_update(client, app, supply_data):
    # 供货商联系人同步到供货网络与账号显示名。
    name, _, _ = register(client, "supcontact")
    login = supply_login(client, "supplier", name, invite_code="SUP-8K2M")
    token = login.get_json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}
    updated = client.patch(
        "/api/supply/profile/contact?role=supplier",
        headers=headers,
        json={
            "contact_name": "孙经理",
            "phone": "13700137000",
            "service_hours": "06:00-18:00",
            "supply_note": "冷链优先",
        },
    )
    assert updated.status_code == 200, updated.get_json()
    assert updated.get_json()["data"]["session"]["contact"]["contact_name"] == "孙经理"
    with app.app_context():
        actor = User.query.filter_by(username=name).one()
        supplier = db.session.get(SupplySupplier, actor.supplier_id)
        assert supplier.contact_name == "孙经理"
        assert supplier.service_hours == "06:00-18:00"

    # 指挥台可改自己的显示名、电话和通知邮箱，但不能通过联系资料接口改角色。
    with app.app_context():
        admin = User.query.filter_by(username="demo").one()
        admin_token = issue_session(admin)[0]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    admin_update = client.patch(
        "/api/supply/profile/contact?role=admin",
        headers=admin_headers,
        json={"contact_name": "值班管理员", "phone": "13600136000", "email": "admin@example.com"},
    )
    assert admin_update.status_code == 200, admin_update.get_json()
    assert admin_update.get_json()["data"]["session"]["account_name"] == "值班管理员"
    with app.app_context():
        admin = User.query.filter_by(username="demo").one()
        assert admin.display_name == "值班管理员"
        assert admin.phone == "13600136000"
        assert admin.email == "admin@example.com"
