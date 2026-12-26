"""企业版供应链演示数据：3 家门店、供货库存与 8 条要货需求。"""
from __future__ import annotations

import logging
from datetime import timedelta

from flask import current_app
from sqlalchemy import inspect, or_, text

from ..extensions import db
from ..models import (
    AUDIT_ACTIONS,
    Store,
    SupplyAuditLog,
    SupplyBindingRequest,
    SupplyInventory,
    SupplyInvite,
    SupplyInviteUse,
    SupplyRequest,
    SupplyStoreApplication,
    SupplySupplier,
    User,
)
from ..models.user import utcnow

logger = logging.getLogger(__name__)

# 演示效期：部分生鲜设置 1～3 天临期批次，用于展示“临期优先分配”。
EXPIRY_DAYS = {
    ("城东店", "西红柿"): 5,
    ("城东店", "上海青"): 2,
    ("城东店", "鲜鸡蛋"): 3,
    ("城东店", "东北大米"): 180,
    ("城东店", "冷鲜鸡胸肉"): 2,
    ("城西店", "鲜鸡蛋"): 3,
    ("城西店", "低脂牛奶"): 4,
    ("城西店", "巴沙鱼柳"): 1,
    ("城西店", "龙利鱼柳"): 6,
    ("城西店", "西兰花"): 2,
    ("社区店", "冷鲜鸡胸肉"): 2,
    ("社区店", "西红柿"): 5,
    ("社区店", "上海青"): 2,
    ("社区店", "东北大米"): 180,
}


def _inventory_rows() -> list[dict]:
    return [
        {
            "store": "城东店",
            "ingredient_name": "西红柿",
            "category": "vegetable",
            "quantity": 120,
            "reserved_quantity": 4,
            "available_quantity": 86,
            "unit": "kg",
            "unit_price": 6.8,
            "min_stock": 20,
            "batch_no": "B-E-2607A",
            "trace_origin": "山东寿光 · 合作社直采",
            "trace_code": "TR-E-2607A",
        },
        {
            "store": "城东店",
            "ingredient_name": "上海青",
            "category": "vegetable",
            "quantity": 90,
            "reserved_quantity": 0,
            "available_quantity": 70,
            "unit": "kg",
            "unit_price": 4.2,
            "min_stock": 15,
            "batch_no": "B-E-2607B",
            "trace_origin": "河北石家庄 · 城郊基地",
            "trace_code": "TR-E-2607B",
        },
        {
            "store": "城东店",
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 40,
            "reserved_quantity": 2,
            "available_quantity": 28,
            "unit": "箱",
            "unit_price": 128,
            "min_stock": 10,
            "batch_no": "B-E-2607C",
            "trace_origin": "河北正定 · 标准化蛋鸡场",
            "trace_code": "TR-E-2607C",
        },
        {
            "store": "城东店",
            "ingredient_name": "东北大米",
            "category": "staple",
            "quantity": 80,
            "reserved_quantity": 0,
            "available_quantity": 62,
            "unit": "袋",
            "unit_price": 98,
            "min_stock": 15,
            "batch_no": "B-E-2606D",
            "trace_origin": "黑龙江五常 · 核心产区",
            "trace_code": "TR-E-2606D",
        },
        {
            "store": "城东店",
            "ingredient_name": "冷鲜鸡胸肉",
            "category": "meat",
            "quantity": 50,
            "reserved_quantity": 6,
            "available_quantity": 32,
            "unit": "kg",
            "unit_price": 16.8,
            "min_stock": 10,
            "batch_no": "B-E-2607E",
            "trace_origin": "河北邯郸 · 冷链直配",
            "trace_code": "TR-E-2607E",
        },
        {
            "store": "城西店",
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 50,
            "reserved_quantity": 0,
            "available_quantity": 40,
            "unit": "箱",
            "unit_price": 126,
            "min_stock": 10,
            "batch_no": "B-W-2607A",
            "trace_origin": "河北正定 · 标准化蛋鸡场",
            "trace_code": "TR-W-2607A",
        },
        {
            "store": "城西店",
            "ingredient_name": "低脂牛奶",
            "category": "egg_dairy",
            "quantity": 40,
            "reserved_quantity": 0,
            "available_quantity": 22,
            "unit": "箱",
            "unit_price": 58,
            "min_stock": 12,
            "batch_no": "B-W-2607B",
            "trace_origin": "内蒙古呼和浩特 · 牧场直供",
            "trace_code": "TR-W-2607B",
        },
        {
            "store": "城西店",
            "ingredient_name": "巴沙鱼柳",
            "category": "seafood",
            "quantity": 20,
            "reserved_quantity": 0,
            "available_quantity": 0,
            "unit": "kg",
            "unit_price": 23.5,
            "min_stock": 5,
            "batch_no": "B-W-2606C",
            "trace_origin": "越南湄公河 · 冻品批次",
            "trace_code": "TR-W-2606C",
        },
        {
            "store": "城西店",
            "ingredient_name": "龙利鱼柳",
            "category": "seafood",
            "quantity": 20,
            "reserved_quantity": 0,
            "available_quantity": 18,
            "unit": "kg",
            "unit_price": 26.8,
            "min_stock": 5,
            "batch_no": "B-W-2607D",
            "trace_origin": "山东威海 · 替代水产批次",
            "trace_code": "TR-W-2607D",
        },
        {
            "store": "城西店",
            "ingredient_name": "西兰花",
            "category": "vegetable",
            "quantity": 40,
            "reserved_quantity": 4,
            "available_quantity": 26,
            "unit": "kg",
            "unit_price": 7.9,
            "min_stock": 8,
            "batch_no": "B-W-2607E",
            "trace_origin": "云南昆明 · 高原冷凉菜",
            "trace_code": "TR-W-2607E",
        },
        {
            "store": "社区店",
            "ingredient_name": "冷鲜鸡胸肉",
            "category": "meat",
            "quantity": 30,
            "reserved_quantity": 2,
            "available_quantity": 8,
            "unit": "kg",
            "unit_price": 17.2,
            "min_stock": 10,
            "batch_no": "B-C-2607A",
            "trace_origin": "河北邯郸 · 冷链直配",
            "trace_code": "TR-C-2607A",
        },
        {
            "store": "社区店",
            "ingredient_name": "西红柿",
            "category": "vegetable",
            "quantity": 40,
            "reserved_quantity": 0,
            "available_quantity": 25,
            "unit": "kg",
            "unit_price": 6.5,
            "min_stock": 8,
            "batch_no": "B-C-2607B",
            "trace_origin": "山东寿光 · 合作社直采",
            "trace_code": "TR-C-2607B",
        },
        {
            "store": "社区店",
            "ingredient_name": "上海青",
            "category": "vegetable",
            "quantity": 30,
            "reserved_quantity": 0,
            "available_quantity": 12,
            "unit": "kg",
            "unit_price": 4.5,
            "min_stock": 6,
            "batch_no": "B-C-2607C",
            "trace_origin": "河北石家庄 · 城郊基地",
            "trace_code": "TR-C-2607C",
        },
        {
            "store": "社区店",
            "ingredient_name": "东北大米",
            "category": "staple",
            "quantity": 40,
            "reserved_quantity": 0,
            "available_quantity": 30,
            "unit": "袋",
            "unit_price": 96,
            "min_stock": 10,
            "batch_no": "B-C-2606D",
            "trace_origin": "黑龙江五常 · 核心产区",
            "trace_code": "TR-C-2606D",
        },
        {
            "store": "社区店",
            "ingredient_name": "花生油",
            "category": "condiment",
            "quantity": 20,
            "reserved_quantity": 0,
            "available_quantity": 15,
            "unit": "桶",
            "unit_price": 79,
            "min_stock": 5,
            "batch_no": "B-C-2607E",
            "trace_origin": "山东青岛 · 压榨一级",
            "trace_code": "TR-C-2607E",
        },
    ]


def seed_supply_demo(*, force: bool = False) -> dict:
    """写入企业版演示数据；force=True 时只重建演示账号自己的数据。"""
    if force:
        # 只重置演示账号对应的门店、需求、库存与邀请码；自注册的乡镇供货商 /
        # 门店网络必须保留，不能让评委的一次“重置演示”清空真实企业数据。
        demo_users = User.query.filter_by(is_demo=True).all()
        demo_user_ids = [user.id for user in demo_users]
        demo_store_ids = {user.store_id for user in demo_users if user.store_id}
        demo_supplier_ids = {user.supplier_id for user in demo_users if user.supplier_id}
        demo_invites = (
            SupplyInvite.query.filter(SupplyInvite.supplier_id.in_(demo_supplier_ids)).all()
            if demo_supplier_ids
            else []
        )
        demo_invite_ids = [invite.id for invite in demo_invites]

        if demo_invite_ids:
            SupplyInviteUse.query.filter(
                SupplyInviteUse.invite_id.in_(demo_invite_ids)
            ).delete(synchronize_session=False)
        if demo_store_ids:
            SupplyInviteUse.query.filter(
                SupplyInviteUse.store_id.in_(demo_store_ids)
            ).delete(synchronize_session=False)
        if demo_store_ids or demo_supplier_ids:
            SupplyStoreApplication.query.filter(
                or_(
                    SupplyStoreApplication.store_id.in_(demo_store_ids)
                    if demo_store_ids
                    else False,
                    SupplyStoreApplication.supplier_id.in_(demo_supplier_ids)
                    if demo_supplier_ids
                    else False,
                )
            ).delete(synchronize_session=False)
            SupplyBindingRequest.query.filter(
                or_(
                    SupplyBindingRequest.store_id.in_(demo_store_ids)
                    if demo_store_ids
                    else False,
                    SupplyBindingRequest.supplier_id.in_(demo_supplier_ids)
                    if demo_supplier_ids
                    else False,
                )
            ).delete(synchronize_session=False)
        if demo_supplier_ids:
            # 演示重置回到部署默认审批模式（默认三端/总部终审）。
            SupplySupplier.query.filter(SupplySupplier.id.in_(demo_supplier_ids)).update(
                {SupplySupplier.approval_mode: ""}, synchronize_session=False
            )
        if demo_invite_ids:
            SupplyInvite.query.filter(SupplyInvite.id.in_(demo_invite_ids)).delete(
                synchronize_session=False
            )
        # 审计基线按演示口径重建：清空后再写入 48 条固定种子，
        # reset_demo 自身再写 1 条，因此重置后累计恒为 49。
        SupplyAuditLog.query.delete(synchronize_session=False)
        if demo_store_ids:
            SupplyRequest.query.filter(SupplyRequest.store_id.in_(demo_store_ids)).delete(
                synchronize_session=False
            )
            SupplyInventory.query.filter(
                SupplyInventory.store_id.in_(demo_store_ids)
            ).delete(synchronize_session=False)
            # 先解除所有指向演示门店的账号引用，避免删除门店后悬空。
            User.query.filter(User.store_id.in_(demo_store_ids)).update(
                {User.store_id: None}, synchronize_session=False
            )
            Store.query.filter(Store.id.in_(demo_store_ids)).delete(
                synchronize_session=False
            )
        if demo_user_ids:
            User.query.filter(User.id.in_(demo_user_ids)).update(
                {User.supplier_id: None}, synchronize_session=False
            )
        db.session.flush()
        # 重置后需要复用主键或重建同名对象，先清空 identity map，避免旧对象覆盖新对象。
        db.session.expunge_all()
    elif Store.query.count():
        return {
            "created": 0,
            "stores": Store.query.count(),
            "inventory": SupplyInventory.query.count(),
            "requests": SupplyRequest.query.count(),
        }

    now = utcnow()
    # 旧库或测试清理只删了门店、没有删供货商时，复用已有企业，避免邀请码唯一键冲突。
    supplier = SupplySupplier.query.filter_by(name="华北优鲜供应链").first()
    if supplier is None:
        supplier = SupplySupplier.query.filter_by(invite_code="SUP-8K2M").first()
    if supplier is None:
        supplier = SupplySupplier(
            name="华北优鲜供应链",
            invite_code="SUP-8K2M",
            contact_name="赵经理",
            phone="138****6688",
            address="石家庄市裕华区华北冷链集配中心",
            status="active",
            created_at=now - timedelta(days=120),
        )
        db.session.add(supplier)
    supplier.name = "华北优鲜供应链"
    supplier.invite_expires_at = now + timedelta(days=7)
    supplier.contact_name = "赵经理"
    supplier.phone = "138****6688"
    supplier.address = "石家庄市裕华区华北冷链集配中心"
    supplier.service_hours = "06:30-18:30（冷链配送）"
    supplier.supply_note = "生鲜优先冷链直配，临期批次随车附效期单。"
    supplier.status = "active"
    supplier.updated_at = now
    db.session.flush()

    invite_specs = [
        {
            "code": "ST-2F7K",
            "code_type": "store",
            "label": "门店协同码 · 演示",
            "max_uses": 10,
            "single_use": False,
            "used_count": 1,
            "status": "active",
            "expires_at": now + timedelta(days=7),
        },
        {
            "code": "SUP-8K2M",
            "code_type": "supplier",
            "label": "供货网络接入码 · 演示",
            "max_uses": 5,
            "single_use": False,
            "used_count": 1,
            "status": "active",
            "expires_at": now + timedelta(days=7),
        },
        {
            "code": "ST-9Q4T",
            "code_type": "store",
            "label": "已作废门店码 · 审计留痕",
            "max_uses": 1,
            "single_use": True,
            "used_count": 1,
            "status": "revoked",
            "expires_at": now + timedelta(days=7),
            "revoked_at": now - timedelta(hours=3),
        },
    ]
    invites: dict[str, SupplyInvite] = {}
    for spec in invite_specs:
        invite = SupplyInvite.query.filter_by(code=spec["code"]).first()
        if invite is None:
            invite = SupplyInvite(code=spec["code"], code_type=spec["code_type"])
            db.session.add(invite)
        invite.supplier_id = supplier.id
        invite.label = spec["label"]
        invite.max_uses = spec["max_uses"]
        invite.single_use = spec["single_use"]
        invite.used_count = spec["used_count"]
        invite.status = spec["status"]
        invite.expires_at = spec["expires_at"]
        invite.revoked_at = spec.get("revoked_at")
        invite.created_by_user_id = None
        invite.last_used_at = now - timedelta(hours=5) if spec["used_count"] else None
        invite.created_at = now - timedelta(days=2)
        invite.updated_at = now - timedelta(hours=3)
        invites[spec["code"]] = invite
    db.session.flush()

    store_specs = [
        ("城东店", "ST-EAST-01", "石家庄市长安区中山东路 88 号", "王店长", "138****1024"),
        ("城西店", "ST-WEST-02", "石家庄市桥西区槐安西路 36 号", "李店长", "139****2048"),
        ("社区店", "ST-COMM-03", "石家庄市裕华区社区生活中心 1F", "周店长", "137****4096"),
    ]
    stores: dict[str, Store] = {}
    for name, code, address, manager, phone in store_specs:
        store = Store(
            name=name,
            code=code,
            address=address,
            manager=manager,
            phone=phone,
            display_note="社区生鲜示范门店",
            business_hours="07:30-21:00",
            receiving_note="后门收货，冷链到货请先测温并核对批次效期。",
            status="active",
            supplier_id=supplier.id,
            supplier_bound_at=now - timedelta(days=45),
            created_at=now - timedelta(days=90),
            updated_at=now,
        )
        db.session.add(store)
        stores[name] = store
    db.session.flush()

    # 第 4 家门店作为“独立/暂无要货”样本保留：它不属于华北优鲜网络，
    # 因此全局门店数为 4，而当前网络的已绑定门店数仍是 3。
    huali = Store.query.filter_by(name="华理百货").first()
    if huali is None:
        huali = Store(
            name="华理百货",
            code="ST-HUALI-04",
            address="石家庄市新华区华理生活广场 2F",
            manager="陈店长",
            phone="136****5120",
            display_note="独立门店 · 暂未加入华北优鲜网络",
            business_hours="08:00-21:30",
            receiving_note="独立采购，暂无要货需求。",
            status="active",
            supplier_id=None,
            created_at=now - timedelta(days=60),
            updated_at=now,
        )
        db.session.add(huali)
    else:
        # 老库中可能已经由自注册流程创建；重置演示数据时只修正演示口径，
        # 不删除该门店的历史数据。
        huali.supplier_id = None
        huali.display_note = huali.display_note or "独立门店 · 暂未加入华北优鲜网络"
    db.session.flush()

    # 预置一条“门店发起、待总部终审”的解绑/调整申请，保证演示重置后
    # 供货商「门店协同」、门店「资料与绑定」与指挥台待办看到同一条 BND 单。
    # 使用社区店而不是演示门店账号所在的城东店，避免阻断门店端新提交验收。
    if not SupplyBindingRequest.query.filter_by(request_no="BND20261225-002").first():
        db.session.add(
            SupplyBindingRequest(
                request_no="BND20261225-002",
                requester_role="store",
                requester_user_id=None,
                requester_name="周店长",
                requester_phone="137****4096",
                store_id=stores["社区店"].id,
                supplier_id=supplier.id,
                request_type="unbind",
                reason="社区店搬迁后申请解除当前供货网络，待重新分配",
                status="pending",
                approval_mode="command",
                before_binding=f"社区店 → {supplier.name}",
                after_binding="待总部/供货商确认后重新分配供货网络",
                created_at=now - timedelta(hours=2),
                updated_at=now - timedelta(hours=2),
            )
        )

    db.session.add_all(
        [
            SupplyInviteUse(
                invite_id=invites["ST-2F7K"].id,
                code="ST-2F7K",
                code_type="store",
                role="store",
                store_id=stores["城东店"].id,
                store_name="城东店",
                supplier_id=supplier.id,
                supplier_name=supplier.name,
                user_id=None,
                username="演示店长",
                used_at=now - timedelta(hours=5),
            ),
            SupplyInviteUse(
                invite_id=invites["SUP-8K2M"].id,
                code="SUP-8K2M",
                code_type="supplier",
                role="supplier",
                store_id=None,
                store_name="",
                supplier_id=supplier.id,
                supplier_name=supplier.name,
                user_id=None,
                username="演示供货商",
                used_at=now - timedelta(hours=6),
            ),
        ]
    )

    inventory: dict[tuple[str, str], SupplyInventory] = {}
    for row in _inventory_rows():
        item = SupplyInventory(
            store_id=stores[row["store"]].id,
            supplier_name="华北优鲜供应链",
            ingredient_name=row["ingredient_name"],
            category=row["category"],
            quantity=row["quantity"],
            reserved_quantity=row["reserved_quantity"],
            available_quantity=row["available_quantity"],
            unit=row["unit"],
            unit_price=row["unit_price"],
            min_stock=row["min_stock"],
            batch_no=row["batch_no"],
            trace_origin=row["trace_origin"],
            trace_code=row["trace_code"],
            expiry_at=now + timedelta(days=EXPIRY_DAYS.get((row["store"], row["ingredient_name"]), 30)),
            created_at=now - timedelta(days=7),
            updated_at=now - timedelta(minutes=18),
        )
        db.session.add(item)
        inventory[(row["store"], row["ingredient_name"])] = item
    db.session.flush()

    # 统一日期口径（相对“当前时刻”生成）：
    # 今天 2 单待接单、昨天 4 单（其中 2 单已签收）、前天 2 单；
    # 合计 8 单、未完成 6 单、已签收 2 单、履约 25%，与近 7 日趋势逐日一致。
    request_specs = [
        {
            "store": "城东店",
            "ingredient_name": "西红柿",
            "category": "vegetable",
            "quantity": 60,
            "unit": "kg",
            "expected_at": now - timedelta(hours=2),
            "urgency": "urgent",
            "note": "晚市高峰前必须到店，已超过约定时间，优先安排冷链车。",
            "status": "pending",
            "supplier_quantity": None,
            "created_at": now - timedelta(hours=4),
        },
        {
            "store": "社区店",
            "ingredient_name": "东北大米",
            "category": "staple",
            "quantity": 24,
            "unit": "袋",
            "expected_at": now + timedelta(days=1, hours=2),
            "urgency": "normal",
            "note": "社区店周末套餐主粮补货，按常规车次配送。",
            "status": "pending",
            "supplier_quantity": None,
            "created_at": now - timedelta(minutes=80),
        },
        {
            "store": "城西店",
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 30,
            "unit": "箱",
            "expected_at": now + timedelta(days=1, hours=4),
            "urgency": "normal",
            "note": "门店早餐档口常规补货。",
            "status": "accepted",
            "supplier_quantity": None,
            "accepted_at": now - timedelta(days=1, hours=2, minutes=30),
            "created_at": now - timedelta(days=1, hours=4),
        },
        {
            "store": "社区店",
            "ingredient_name": "冷鲜鸡胸肉",
            "category": "meat",
            "quantity": 25,
            "unit": "kg",
            "expected_at": now + timedelta(hours=10),
            "urgency": "normal",
            "note": "社区店周末轻食套餐备货。",
            "status": "shipped",
            "supplier_quantity": 25,
            "created_at": now - timedelta(days=1, hours=6),
            "shipped_at": now - timedelta(days=1, hours=1),
        },
        {
            "store": "城东店",
            "ingredient_name": "东北大米",
            "category": "staple",
            "quantity": 50,
            "unit": "袋",
            "expected_at": now - timedelta(days=1, hours=2),
            "urgency": "normal",
            "note": "月度主粮补货，已完成门店验收。",
            "status": "received",
            "supplier_quantity": 50,
            "created_at": now - timedelta(days=1, hours=8),
            "shipped_at": now - timedelta(days=1, hours=5),
            "received_at": now - timedelta(days=1, hours=2),
        },
        {
            "store": "城西店",
            "ingredient_name": "西兰花",
            "category": "vegetable",
            "quantity": 25,
            "unit": "kg",
            "expected_at": now - timedelta(days=1, hours=4),
            "urgency": "normal",
            "note": "轻食档口蔬菜补货，批次验收合格。",
            "status": "received",
            "supplier_quantity": 25,
            "created_at": now - timedelta(days=1, hours=10),
            "shipped_at": now - timedelta(days=1, hours=7),
            "received_at": now - timedelta(days=1, hours=4),
        },
        {
            "store": "城东店",
            "ingredient_name": "上海青",
            "category": "vegetable",
            "quantity": 40,
            "unit": "kg",
            "expected_at": now + timedelta(days=1, hours=6),
            "urgency": "normal",
            "note": "按周度蔬菜计划配货。",
            "status": "allocating",
            "supplier_quantity": 40,
            "expected_ship_at": now + timedelta(hours=20),
            "created_at": now - timedelta(days=2, hours=6),
        },
        {
            "store": "社区店",
            "ingredient_name": "巴沙鱼柳",
            "category": "seafood",
            "quantity": 20,
            "unit": "kg",
            "expected_at": now + timedelta(days=2, hours=2),
            "urgency": "normal",
            "note": "周末套餐备货；原品缺货，建议龙利鱼柳同规格替代。",
            "status": "allocating",
            "supplier_quantity": 20,
            "expected_ship_at": now + timedelta(days=1, hours=4),
            "substitute_name": "龙利鱼柳",
            "shortage_reason": "当前可配 0kg，低于要货量 20kg；建议使用龙利鱼柳替代",
            "created_at": now - timedelta(days=2, hours=9),
        },
    ]

    from ..services.supply_units import unit_spec

    prefix = now.strftime("SQ%Y%m%d")
    for index, spec in enumerate(request_specs, start=1):
        key = (spec["store"], spec["ingredient_name"])
        inv = inventory.get(key)
        unit_meta = unit_spec(spec["ingredient_name"], spec["category"])
        unit_factor = float(unit_meta["unit_factors"].get(spec["unit"], 1.0))
        order_standard = round(float(spec["quantity"]) * unit_factor, 3)
        supplier_standard = (
            round(float(spec["supplier_quantity"]) * unit_factor, 3)
            if spec.get("supplier_quantity") is not None
            else 0
        )
        # 待确认阶段只展示需求，不提前生成发货批次；确认配货后才回传批次与溯源。
        assigned = spec["status"] in {"allocating", "shipped", "received"}
        batch_no = inv.batch_no if inv and assigned else ""
        trace_origin = inv.trace_origin if inv and assigned else ""
        trace_code = inv.trace_code if inv and assigned else ""
        if assigned:
            batch_no = batch_no or f"B-DEMO-{index:03d}"
            trace_origin = trace_origin or "华北中心仓"
            trace_code = trace_code or f"TRACE-{batch_no}"
        accepted_at = spec.get("accepted_at") or (
            spec["created_at"] + timedelta(minutes=25)
            if spec["status"] != "pending"
            else None
        )
        packed_at = (
            spec["created_at"] + timedelta(hours=1)
            if spec["status"] in {"allocating", "shipped", "received"}
            else None
        )
        has_logistics = spec["status"] in {"shipped", "received"}
        # 已发货的预计到货必须是未来时间；重置演示数据时以当前时刻重新计算。
        logistics_eta = spec["expected_at"]
        if spec["status"] == "shipped" and logistics_eta <= now:
            logistics_eta = now + timedelta(hours=2)
        item = SupplyRequest(
            request_no=f"{prefix}-{index:03d}",
            store_id=stores[spec["store"]].id,
            supplier_id=supplier.id,
            inventory_id=inv.id if inv else None,
            ingredient_name=spec["ingredient_name"],
            category=spec["category"],
            quantity=spec["quantity"],
            unit=spec["unit"],
            standard_unit="kg",
            unit_factor=unit_factor,
            standard_quantity=order_standard,
            allocated_standard_quantity=supplier_standard,
            expected_at=spec["expected_at"],
            expected_ship_at=spec.get("expected_ship_at") or spec.get("shipped_at"),
            urgency=spec["urgency"],
            note=spec["note"],
            status=spec["status"],
            supplier_name="华北优鲜供应链",
            supplier_quantity=spec.get("supplier_quantity"),
            batch_no=batch_no,
            trace_origin=trace_origin,
            trace_code=trace_code,
            batch_expiry_at=inv.expiry_at if inv and assigned else None,
            substitute_name=spec.get("substitute_name", ""),
            shortage_reason=spec.get("shortage_reason", ""),
            stock_status="shortage" if spec.get("substitute_name") else "sufficient",
            carrier="顺丰冷链" if has_logistics else "",
            tracking_no=f"SF{now:%y%m%d}{index:04d}" if has_logistics else "",
            estimated_arrival_at=logistics_eta if has_logistics else None,
            shipping_note=(
                "全程 0-4℃ 冷链，到店后请核对批次与温度记录"
                if has_logistics
                else ""
            ),
            created_at=spec["created_at"],
            updated_at=spec.get("received_at") or spec.get("shipped_at") or spec["created_at"],
            accepted_at=accepted_at,
            packed_at=packed_at,
            shipped_at=spec.get("shipped_at"),
            received_at=spec.get("received_at"),
        )
        db.session.add(item)

    db.session.commit()

    # 审计演示基线：恰好 48 条。重置演示数据时 reset_demo 会再写 1 条，
    # 因此重置后累计稳定为 49 条；今日 5 条登录 + 1 条重置 = 6 条今日操作。
    sample_requests = SupplyRequest.query.order_by(SupplyRequest.id.asc()).all()
    sample_by_name = {item.ingredient_name: item for item in sample_requests}
    audit_specs: list[tuple] = []

    # ---- 今日：5 条登录 / 演示身份切换，支撑“今日登录 5”。 ----
    today_logins = [
        ("张三", "admin", None, "session", "demo", "登录指挥台并进入总部总览"),
        ("王店长", "store", stores["城东店"], "session", "store_demo", "门店账号登录，仅加载城东店数据"),
        ("赵经理", "supplier", None, "session", "supplier_demo", "供货商账号登录，仅加载华北优鲜网络"),
        ("张三", "admin", None, "session", "demo", "一键演示：切换为指挥台身份"),
        ("周店长", "store", stores["社区店"], "session", "store_community", "门店账号登录，仅加载社区店数据"),
    ]
    for index, (username, role, store, object_type, object_no, detail) in enumerate(today_logins):
        audit_specs.append(
            (
                "login",
                role,
                store,
                supplier if role != "store" else supplier,
                object_type,
                object_no,
                now - timedelta(minutes=52 - index * 9),
                "success",
                detail,
                username,
            )
        )

    # ---- 历史：绑定 / 作废邀请码 / 订单流转，共 12 条。 ----
    audit_specs.extend(
        [
            (
                "join_supplier", "supplier", None, supplier, "invite", "SUP-8K2M",
                now - timedelta(days=1, hours=4), "success",
                "供货商使用 SUP 码进入独立工作台", "赵经理",
            ),
            (
                "join_store", "store", stores["城东店"], supplier, "invite", "ST-2F7K",
                now - timedelta(days=1, hours=3), "success",
                "城东店使用 ST 码加入华北优鲜网络", "王店长",
            ),
            (
                "join_store", "store", stores["城西店"], supplier, "invite", "SUP-8K2M",
                now - timedelta(days=1, hours=2), "failed",
                "类型隔离拒绝：门店入口不能使用供货商 SUP 码", "李店长",
            ),
            (
                "revoke_invite", "admin", None, supplier, "invite", "ST-9Q4T",
                now - timedelta(days=1, hours=1), "success",
                "作废已泄漏的门店邀请码；已绑定门店不受影响", "张三",
            ),
            (
                "accept_request", "supplier", stores["城西店"], supplier, "request",
                sample_by_name.get("鲜鸡蛋").request_no if sample_by_name.get("鲜鸡蛋") else "",
                now - timedelta(days=1, hours=2, minutes=30), "success",
                "赵经理确认接单鲜鸡蛋需求", "赵经理",
            ),
            (
                "ship_request", "supplier", stores["社区店"], supplier, "request",
                sample_by_name.get("冷鲜鸡胸肉").request_no if sample_by_name.get("冷鲜鸡胸肉") else "",
                now - timedelta(days=1, hours=1), "success",
                "冷鲜鸡胸肉批次已装车，顺丰冷链发往社区店", "赵经理",
            ),
            (
                "receive_request", "store", stores["城东店"], supplier, "request",
                sample_by_name.get("东北大米").request_no if sample_by_name.get("东北大米") else "",
                now - timedelta(days=1, hours=2), "success",
                "城东店验收东北大米，批次与效期核对通过", "王店长",
            ),
            (
                "receive_request", "store", stores["城西店"], supplier, "request",
                sample_by_name.get("西兰花").request_no if sample_by_name.get("西兰花") else "",
                now - timedelta(days=1, hours=4), "success",
                "城西店验收西兰花，冷链温度记录正常", "李店长",
            ),
            (
                "create_invite", "admin", None, supplier, "invite", "ST-2F7K",
                now - timedelta(days=2, hours=5), "success",
                "生成门店协同 ST 码，有效期 7 天", "张三",
            ),
            (
                "refresh_invite", "admin", None, supplier, "invite", "SUP-8K2M",
                now - timedelta(days=2, hours=4), "success",
                "重置供货商码有效期与余量", "张三",
            ),
            (
                "create_request", "store", stores["社区店"], supplier, "request",
                sample_by_name.get("东北大米").request_no if sample_by_name.get("东北大米") else "",
                now - timedelta(days=2, hours=3), "success",
                "社区店提交东北大米补货需求", "周店长",
            ),
            (
                "update_inventory", "store", stores["城西店"], supplier, "batch", "B-W-2606C",
                now - timedelta(days=2, hours=2), "success",
                "更新巴沙鱼柳批次效期并标记缺货", "李店长",
            ),
        ]
    )

    # ---- 历史：31 条查看/操作记录，覆盖看板、详情、批次与库存。 ----
    history_actions = [
        ("view_dashboard", "admin", None, "dashboard", "global"),
        ("view_order", "supplier", stores["城西店"], "request", ""),
        ("view_store", "admin", stores["城东店"], "store", "ST-EAST-01"),
        ("view_batch", "supplier", stores["社区店"], "batch", "B-C-2607A"),
        ("view_dashboard", "store", stores["城东店"], "dashboard", "ST-EAST-01"),
        ("view_order", "store", stores["城西店"], "request", ""),
        ("view_batch", "store", stores["城西店"], "batch", "B-W-2607A"),
        ("view_store", "supplier", stores["城东店"], "store", "ST-EAST-01"),
    ]
    request_numbers = [item.request_no for item in sample_requests]
    for index in range(31):
        action, role, store, object_type, object_no = history_actions[index % len(history_actions)]
        if object_type == "request" and not object_no:
            object_no = request_numbers[index % len(request_numbers)] if request_numbers else ""
        username = (
            "张三"
            if role == "admin"
            else "赵经理"
            if role == "supplier"
            else (store.manager if store else "王店长")
        )
        audit_specs.append(
            (
                action,
                role,
                store,
                supplier,
                object_type,
                object_no,
                now - timedelta(days=1 + (index % 6), hours=6 + (index % 9), minutes=index % 60),
                "success",
                "演示审计日志：可追溯角色、门店/网络与对象编号",
                username,
            )
        )

    role_labels = {"store": "门店", "supplier": "供货商", "admin": "指挥台"}
    for (
        action,
        role,
        audit_store,
        audit_supplier,
        object_type,
        object_no,
        created_at,
        result,
        detail,
        username,
    ) in audit_specs:
        db.session.add(
            SupplyAuditLog(
                user_id=None,
                username=username,
                role=role,
                role_label=role_labels.get(role, role),
                store_id=audit_store.id if audit_store else None,
                store_name=audit_store.name if audit_store else "",
                supplier_id=audit_supplier.id if audit_supplier else None,
                supplier_name=audit_supplier.name if audit_supplier else "",
                action=action,
                action_label=AUDIT_ACTIONS.get(action, action),
                object_type=object_type,
                object_id=None,
                object_no=object_no,
                result=result,
                detail=detail,
                ip="127.0.0.1",
                user_agent="Chrome / Windows · 企业版演示会话",
                created_at=created_at,
            )
        )
    logger.info("企业版演示审计基线：%s 条", len(audit_specs))
    db.session.commit()
    accounts = ensure_supply_accounts()
    logger.info("企业版供应链演示数据已写入：%s 家门店，%s 条库存，%s 条要货", len(stores), len(inventory), len(request_specs))
    return {
        "created": len(request_specs),
        "stores": len(stores),
        "inventory": len(inventory),
        "requests": len(request_specs),
        "accounts": accounts,
    }


def ensure_supply_accounts() -> dict:
    """维护独立的三端演示账号，账号身份由数据库字段固定，前端不能切换。"""
    from ..models import User
    from ..utils.security import hash_password

    supplier = SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
    # 按门店码固定演示账号，避免重置后自注册门店插入导致账号串店。
    stores_by_code = {
        store.code: store
        for store in Store.query.filter(Store.code.in_(["ST-EAST-01", "ST-WEST-02", "ST-COMM-03"])).all()
    }
    east = stores_by_code.get("ST-EAST-01")
    west = stores_by_code.get("ST-WEST-02") or east
    community = stores_by_code.get("ST-COMM-03") or east
    if not east or supplier is None:
        return {"created": 0, "accounts": []}

    password = str(current_app.config.get("DEMO_PASSWORD", "demo123456"))
    specs = [
        ("store_demo", "城东店店长", "store", east.id, None),
        ("store_west", "城西店店长", "store", west.id, None),
        ("store_community", "社区店店长", "store", community.id, None),
        ("supplier_demo", "华北优鲜供货商", "supplier", None, supplier.id),
    ]
    created = 0
    for username, display_name, role, store_id, supplier_id in specs:
        user = User.query.filter_by(username=username).first()
        if user is None:
            user = User(
                username=username,
                display_name=display_name,
                password_hash=hash_password(password),
                is_demo=True,
                is_active=True,
                role="user",
                supply_role=role,
                store_id=store_id,
                supplier_id=supplier_id,
                created_at=utcnow(),
            )
            db.session.add(user)
            created += 1
        else:
            user.display_name = display_name
            user.is_demo = True
            user.is_active = True
            user.role = "user"
            user.supply_role = role
            user.store_id = store_id
            user.supplier_id = supplier_id

    demo_username = str(current_app.config.get("DEMO_USERNAME", "demo"))
    demo = User.query.filter_by(username=demo_username).first()
    if demo is None:
        demo = User(
            username=demo_username,
            display_name="评委演示 · 指挥台",
            password_hash=hash_password(password),
            is_demo=True,
            is_active=True,
            role="admin",
            supply_role=None,
            store_id=None,
            supplier_id=None,
            created_at=utcnow(),
        )
        db.session.add(demo)
        created += 1
    elif demo.is_demo:
        demo.role = "admin"
        demo.supply_role = None
        demo.store_id = None
        demo.supplier_id = None
        demo.display_name = demo.display_name or "评委演示 · 指挥台"

    # 待分配账号示例：让“账号分配”抽屉能展示姓名、手机尾号、注册时间与来源。
    pending = User.query.filter_by(username="pending_demo").first()
    if pending is None:
        pending = User(
            username="pending_demo",
            display_name="李四",
            real_name="李四",
            phone="13800001234",
            password_hash=hash_password(password),
            is_demo=True,
            is_active=True,
            role="user",
            supply_role=None,
            store_id=None,
            supplier_id=None,
            enterprise_portal="store",
            created_at=utcnow() - timedelta(hours=3),
        )
        db.session.add(pending)
        created += 1
    elif pending.is_demo:
        pending.display_name = "李四"
        pending.real_name = pending.real_name or "李四"
        pending.phone = pending.phone or "13800001234"
        pending.role = "user"
        pending.supply_role = None
        pending.store_id = None
        pending.supplier_id = None
        pending.enterprise_portal = "store"

    # 演示网络补一个明确 Owner，便于验证供货商自助管理 ST 码与门店审批。
    supplier_demo_user = User.query.filter_by(username="supplier_demo").first()
    demo_supplier = SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
    if (
        supplier_demo_user is not None
        and demo_supplier is not None
        and demo_supplier.owner_user_id is None
    ):
        demo_supplier.owner_user_id = supplier_demo_user.id

    db.session.commit()
    return {
        "created": created,
        "accounts": ["store_demo", "store_west", "store_community", "supplier_demo", demo_username],
    }


def _ensure_supply_columns() -> None:
    """兼容已经存在的企业版旧表：补上效期、AI 溯源、预计发货与协同绑定字段。"""
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    if "stores" in tables:
        columns = {column["name"] for column in inspector.get_columns("stores")}
        for name, ddl in (
            ("supplier_id", "INTEGER"),
            ("supplier_bound_at", "DATETIME"),
            ("display_note", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("business_hours", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("receiving_note", "TEXT NOT NULL DEFAULT ''"),
            ("unbind_requested_at", "DATETIME"),
            ("unbind_reason", "VARCHAR(300) NOT NULL DEFAULT ''"),
        ):
            if name not in columns:
                db.session.execute(text(f"ALTER TABLE stores ADD COLUMN {name} {ddl}"))
                logger.info("企业版供应链：已补充 stores.%s 字段", name)
    if "supply_suppliers" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_suppliers")}
        for name, ddl in (
            ("owner_user_id", "INTEGER"),
            ("service_hours", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("supply_note", "TEXT NOT NULL DEFAULT ''"),
            ("unbind_requested_at", "DATETIME"),
            ("unbind_reason", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("approval_mode", "VARCHAR(20) NOT NULL DEFAULT ''"),
        ):
            if name not in columns:
                db.session.execute(text(f"ALTER TABLE supply_suppliers ADD COLUMN {name} {ddl}"))
                logger.info("企业版供应链：已补充 supply_suppliers.%s 字段", name)
    if "supply_binding_requests" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_binding_requests")}
        for name, ddl in (
            ("approval_mode", "VARCHAR(20) NOT NULL DEFAULT 'command'"),
            ("reviewer_role", "VARCHAR(20) NOT NULL DEFAULT ''"),
            ("supplier_note", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("supplier_noted_by_user_id", "INTEGER"),
            ("supplier_noted_by_name", "VARCHAR(40) NOT NULL DEFAULT ''"),
            ("supplier_noted_at", "DATETIME"),
        ):
            if name not in columns:
                db.session.execute(
                    text(f"ALTER TABLE supply_binding_requests ADD COLUMN {name} {ddl}")
                )
                logger.info("企业版供应链：已补充 supply_binding_requests.%s 字段", name)
    if "users" in tables:
        columns = {column["name"] for column in inspector.get_columns("users")}
        for name, ddl in (
            ("supply_role", "VARCHAR(20)"),
            ("store_id", "INTEGER"),
            ("supplier_id", "INTEGER"),
            ("enterprise_portal", "VARCHAR(20)"),
            ("real_name", "VARCHAR(40) NOT NULL DEFAULT ''"),
            ("avatar", "TEXT NOT NULL DEFAULT ''"),
            ("phone", "VARCHAR(30) NOT NULL DEFAULT ''"),
            ("default_city", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("family_name", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("note", "TEXT NOT NULL DEFAULT ''"),
        ):
            if name not in columns:
                db.session.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
                logger.info("企业版供应链：已补充 users.%s 字段", name)
    if "supply_audit_logs" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_audit_logs")}
        if "user_agent" not in columns:
            db.session.execute(
                text("ALTER TABLE supply_audit_logs ADD COLUMN user_agent VARCHAR(300) NOT NULL DEFAULT ''")
            )
            logger.info("企业版供应链：已补充 supply_audit_logs.user_agent 字段")
    if "supply_requests" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_requests")}
        for name, ddl in (
            ("expected_ship_at", "DATETIME"),
            ("batch_expiry_at", "DATETIME"),
            ("knowledge_refs", "TEXT NOT NULL DEFAULT '[]'"),
            ("supplier_id", "INTEGER"),
            ("accepted_at", "DATETIME"),
            ("packed_at", "DATETIME"),
            ("carrier", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("tracking_no", "VARCHAR(80) NOT NULL DEFAULT ''"),
            ("estimated_arrival_at", "DATETIME"),
            ("shipping_note", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("ingredient_source", "VARCHAR(20) NOT NULL DEFAULT 'standard'"),
            ("ingredient_review_status", "VARCHAR(20) NOT NULL DEFAULT 'approved'"),
            ("ingredient_review_note", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("ingredient_reviewed_by_user_id", "INTEGER"),
            ("ingredient_reviewed_at", "DATETIME"),
            ("receipt_temperature", "FLOAT"),
            ("receipt_temperature_status", "VARCHAR(20) NOT NULL DEFAULT ''"),
            ("receipt_diff_quantity", "FLOAT NOT NULL DEFAULT 0"),
            ("receipt_note", "VARCHAR(300) NOT NULL DEFAULT ''"),
            ("standard_unit", "VARCHAR(20) NOT NULL DEFAULT 'kg'"),
            ("unit_factor", "FLOAT NOT NULL DEFAULT 1"),
            ("standard_quantity", "FLOAT NOT NULL DEFAULT 0"),
            ("allocated_standard_quantity", "FLOAT NOT NULL DEFAULT 0"),
            ("reassign_required", "BOOLEAN NOT NULL DEFAULT 0"),
        ):
            if name not in columns:
                db.session.execute(text(f"ALTER TABLE supply_requests ADD COLUMN {name} {ddl}"))
                logger.info("企业版供应链：已补充 supply_requests.%s 字段", name)
    expiry_added = False
    if "supply_inventory" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_inventory")}
        if "expiry_at" not in columns:
            db.session.execute(text("ALTER TABLE supply_inventory ADD COLUMN expiry_at DATETIME"))
            expiry_added = True
            logger.info("企业版供应链：已补充 supply_inventory.expiry_at 字段")
    db.session.commit()
    if "supply_requests" in tables:
        # 旧库升级：按标准库单位系数回填 kg 标准量，避免历史 50 袋被当成 50kg。
        from ..services.supply_units import unit_spec

        backfilled = 0
        for item in SupplyRequest.query.filter(
            (SupplyRequest.standard_quantity.is_(None)) | (SupplyRequest.standard_quantity <= 0)
        ).all():
            spec = unit_spec(item.ingredient_name, item.category)
            factor = float(spec["unit_factors"].get(item.unit, 1.0))
            item.standard_unit = "kg"
            item.unit_factor = factor
            item.standard_quantity = round(float(item.quantity) * factor, 3)
            if item.supplier_quantity is not None:
                item.allocated_standard_quantity = round(
                    float(item.supplier_quantity) * factor, 3
                )
            backfilled += 1
        if backfilled:
            logger.info("企业版供应链：已回填 %s 条要货单的 kg 标准量", backfilled)
            db.session.commit()
    if "users" in tables:
        # 旧账号没有“真实称呼”时用昵称/用户名兜底，避免资料弹窗出现空称呼。
        try:
            db.session.execute(
                text(
                    "UPDATE users SET real_name = COALESCE(NULLIF(display_name, ''), username) "
                    "WHERE real_name IS NULL OR real_name = ''"
                )
            )
            db.session.commit()
        except Exception:  # noqa: BLE001 - 旧库字段尚未就绪时不影响启动
            db.session.rollback()
    if expiry_added:
        # 旧演示库升级后没有效期：补上可解释的演示效期，避免“临期优先”功能上线即空。
        for item in SupplyInventory.query.filter(SupplyInventory.expiry_at.is_(None)).all():
            store_name = item.store.name if item.store else ""
            days = EXPIRY_DAYS.get((store_name, item.ingredient_name), 30)
            item.expiry_at = utcnow() + timedelta(days=days)
        db.session.commit()
    if "supply_requests" in tables:
        # 历史自定义食材如果已归入标准库（例如鲳鱼），自动改为标准并办结审核，
        # 保证门店端与指挥台待审核列表同源，不出现“标准食材仍待审核”。
        from ..services.supply_units import is_standard_ingredient

        normalized = 0
        for item in SupplyRequest.query.filter_by(ingredient_source="custom").all():
            if not is_standard_ingredient(item.ingredient_name):
                continue
            item.ingredient_source = "standard"
            item.ingredient_review_status = "approved"
            item.ingredient_review_note = "已归入标准食材库，无需重复审核"
            item.ingredient_reviewed_at = item.ingredient_reviewed_at or utcnow()
            item.updated_at = utcnow()
            normalized += 1
        if normalized:
            db.session.commit()
            logger.info("企业版供应链：已将 %s 条标准食材从自定义待审核中归并", normalized)


def _ensure_supply_supplier() -> SupplySupplier | None:
    """旧库升级：保证存在默认供货商，并把尚未绑定的历史门店纳入协同。"""
    supplier = SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
    if supplier is None:
        now = utcnow()
        supplier = SupplySupplier(
            name="华北优鲜供应链",
            invite_code="SUP-8K2M",
            invite_expires_at=now + timedelta(days=7),
            contact_name="赵经理",
            phone="138****6688",
            address="石家庄市裕华区华北冷链集配中心",
            status="active",
            created_at=now - timedelta(days=120),
            updated_at=now,
        )
        db.session.add(supplier)
        db.session.flush()
    # 仅迁移旧版内置演示门店；新注册门店必须保持未绑定，等待 ST 邀请码/审批，
    # 不能在服务重启时被默认测试网络自动“认领”。
    demo_codes = {"ST-EAST-01", "ST-WEST-02", "ST-COMM-03"}
    bound = False
    for store in Store.query.filter(
        Store.supplier_id.is_(None), Store.code.in_(demo_codes)
    ).all():
        store.supplier_id = supplier.id
        store.supplier_bound_at = utcnow()
        bound = True
    if bound:
        db.session.commit()
        logger.info("企业版供应链：已将历史演示门店绑定到默认供货商")
    return supplier


def _ensure_demo_invites(supplier: SupplySupplier) -> None:
    if SupplyInvite.query.count() > 0:
        return
    now = utcnow()
    for code, code_type, label, max_uses in (
        ("ST-2F7K", "store", "门店协同码 · 演示", 10),
        ("SUP-8K2M", "supplier", "供货网络接入码 · 演示", 5),
    ):
        db.session.add(
            SupplyInvite(
                code=code,
                code_type=code_type,
                supplier_id=supplier.id,
                label=label,
                expires_at=now + timedelta(days=7),
                max_uses=max_uses,
                single_use=False,
                used_count=0,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
    db.session.commit()
    logger.info("企业版供应链：已补种门店/供货商双邀请码")


def _migrate_legacy_unbind_requests() -> None:
    """把旧版本仅写时间戳的解绑申请迁移为可审批的申请单，避免死链。

    旧字段 stores/suppliers.unbind_requested_at 仍保留用于兼容；迁移只补齐
    没有对应申请单的历史记录，重复启动不会重复生成。
    """
    created = 0
    for store in Store.query.filter(Store.unbind_requested_at.is_not(None)).all():
        pending = SupplyBindingRequest.query.filter_by(
            store_id=store.id, status="pending"
        ).first()
        if pending or not store.supplier_id:
            continue
        request_no = f"BND-LS{store.id:04d}"
        if SupplyBindingRequest.query.filter_by(request_no=request_no).first():
            continue
        db.session.add(
            SupplyBindingRequest(
                request_no=request_no,
                requester_role="store",
                requester_user_id=None,
                requester_name=store.manager or store.name,
                requester_phone=store.phone or "",
                store_id=store.id,
                supplier_id=store.supplier_id,
                request_type="unbind",
                reason=store.unbind_reason or "门店申请调整供货网络（历史申请迁移）",
                status="pending",
                before_binding=f"{store.name} → {store.supplier.name if store.supplier else '未绑定'}",
                created_at=store.unbind_requested_at or utcnow(),
            )
        )
        created += 1
    for supplier in SupplySupplier.query.filter(SupplySupplier.unbind_requested_at.is_not(None)).all():
        pending = SupplyBindingRequest.query.filter_by(
            supplier_id=supplier.id, requester_role="supplier", status="pending"
        ).first()
        if pending:
            continue
        request_no = f"BND-LP{supplier.id:04d}"
        if SupplyBindingRequest.query.filter_by(request_no=request_no).first():
            continue
        db.session.add(
            SupplyBindingRequest(
                request_no=request_no,
                requester_role="supplier",
                requester_user_id=None,
                requester_name=supplier.contact_name or supplier.name,
                requester_phone=supplier.phone or "",
                supplier_id=supplier.id,
                request_type="adjust",
                reason=supplier.unbind_reason or "供货商申请调整绑定关系（历史申请迁移）",
                status="pending",
                before_binding=f"{supplier.name} · 供货网络绑定关系",
                created_at=supplier.unbind_requested_at or utcnow(),
            )
        )
        created += 1
    if created:
        db.session.commit()
        logger.info("企业版供应链：已迁移 %s 条历史解绑申请", created)


def ensure_supply_schema() -> dict:
    """启动时确保企业版表存在，并在空库时写入演示数据。"""
    db.create_all()
    _ensure_supply_columns()
    _migrate_legacy_unbind_requests()
    if Store.query.count() == 0:
        return seed_supply_demo()
    supplier = _ensure_supply_supplier() or SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
    if supplier is not None:
        _ensure_demo_invites(supplier)
        changed = False
        for item in SupplyRequest.query.filter(SupplyRequest.supplier_id.is_(None)).all():
            item.supplier_id = item.store.supplier_id if item.store else supplier.id
            changed = True
        if changed:
            db.session.commit()
    ensure_supply_accounts()
    return {
        "created": 0,
        "stores": Store.query.count(),
        "inventory": SupplyInventory.query.count(),
        "requests": SupplyRequest.query.count(),
    }
