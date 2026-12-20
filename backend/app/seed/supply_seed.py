"""企业版供应链演示数据：3 家门店、供货库存与 8 条要货需求。"""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import inspect, text

from ..extensions import db
from ..models import Store, SupplyInventory, SupplyRequest, SupplySupplier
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
    """写入企业版演示数据；force=True 时先清空企业版三张表。"""
    if force:
        SupplyRequest.query.delete(synchronize_session=False)
        SupplyInventory.query.delete(synchronize_session=False)
        Store.query.delete(synchronize_session=False)
        SupplySupplier.query.delete(synchronize_session=False)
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
    supplier.status = "active"
    supplier.updated_at = now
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
            status="active",
            supplier_id=supplier.id,
            supplier_bound_at=now - timedelta(days=45),
            created_at=now - timedelta(days=90),
            updated_at=now,
        )
        db.session.add(store)
        stores[name] = store
    db.session.flush()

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

    request_specs = [
        {
            "store": "城东店",
            "ingredient_name": "西红柿",
            "category": "vegetable",
            "quantity": 60,
            "unit": "kg",
            "expected_at": now + timedelta(hours=4),
            "urgency": "urgent",
            "note": "晚市高峰前必须到店，优先安排冷链车。",
            "status": "pending",
            "supplier_quantity": None,
            "created_at": now - timedelta(minutes=26),
        },
        {
            "store": "社区店",
            "ingredient_name": "巴沙鱼柳",
            "category": "seafood",
            "quantity": 18,
            "unit": "kg",
            "expected_at": now + timedelta(days=1, hours=2),
            "urgency": "normal",
            "note": "周末套餐备货；原品缺货，建议龙利鱼柳同规格替代。",
            "status": "pending",
            "supplier_quantity": None,
            "substitute_name": "龙利鱼柳",
            "shortage_reason": "当前可配 0kg，低于要货量 18kg；建议使用龙利鱼柳替代",
            "created_at": now - timedelta(hours=2, minutes=10),
        },
        {
            "store": "城西店",
            "ingredient_name": "鲜鸡蛋",
            "category": "egg_dairy",
            "quantity": 30,
            "unit": "箱",
            "expected_at": now + timedelta(days=1, hours=1),
            "urgency": "normal",
            "note": "门店早餐档口常规补货。",
            "status": "pending",
            "supplier_quantity": None,
            "created_at": now - timedelta(hours=3, minutes=40),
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
            "created_at": now - timedelta(hours=6),
        },
        {
            "store": "城西店",
            "ingredient_name": "低脂牛奶",
            "category": "egg_dairy",
            "quantity": 20,
            "unit": "箱",
            "expected_at": now + timedelta(days=1, hours=4),
            "urgency": "normal",
            "note": "低温奶周二档期，配货后走冷藏车。",
            "status": "allocating",
            "supplier_quantity": 20,
            "expected_ship_at": now + timedelta(hours=22),
            "created_at": now - timedelta(hours=8),
        },
        {
            "store": "社区店",
            "ingredient_name": "冷鲜鸡胸肉",
            "category": "meat",
            "quantity": 25,
            "unit": "kg",
            "expected_at": now + timedelta(hours=2),
            "urgency": "normal",
            "note": "社区店周末轻食套餐备货。",
            "status": "shipped",
            "supplier_quantity": 25,
            "created_at": now - timedelta(hours=12),
            "shipped_at": now - timedelta(hours=2),
        },
        {
            "store": "城东店",
            "ingredient_name": "东北大米",
            "category": "staple",
            "quantity": 50,
            "unit": "袋",
            "expected_at": now - timedelta(hours=2),
            "urgency": "normal",
            "note": "月度主粮补货，已完成门店验收。",
            "status": "received",
            "supplier_quantity": 50,
            "created_at": now - timedelta(days=1, hours=3),
            "shipped_at": now - timedelta(hours=5),
            "received_at": now - timedelta(hours=1),
        },
        {
            "store": "城西店",
            "ingredient_name": "西兰花",
            "category": "vegetable",
            "quantity": 20,
            "unit": "kg",
            "expected_at": now - timedelta(hours=4),
            "urgency": "normal",
            "note": "轻食档口蔬菜补货，批次验收合格。",
            "status": "received",
            "supplier_quantity": 20,
            "created_at": now - timedelta(days=1, hours=6),
            "shipped_at": now - timedelta(hours=7),
            "received_at": now - timedelta(hours=3),
        },
    ]

    prefix = now.strftime("SQ%Y%m%d")
    for index, spec in enumerate(request_specs, start=1):
        key = (spec["store"], spec["ingredient_name"])
        inv = inventory.get(key)
        # 待确认阶段只展示需求，不提前生成发货批次；确认配货后才回传批次与溯源。
        assigned = spec["status"] in {"allocating", "shipped", "received"}
        batch_no = inv.batch_no if inv and assigned else ""
        trace_origin = inv.trace_origin if inv and assigned else ""
        trace_code = inv.trace_code if inv and assigned else ""
        if assigned:
            batch_no = batch_no or f"B-DEMO-{index:03d}"
            trace_origin = trace_origin or "华北中心仓"
            trace_code = trace_code or f"TRACE-{batch_no}"
        item = SupplyRequest(
            request_no=f"{prefix}-{index:03d}",
            store_id=stores[spec["store"]].id,
            inventory_id=inv.id if inv else None,
            ingredient_name=spec["ingredient_name"],
            category=spec["category"],
            quantity=spec["quantity"],
            unit=spec["unit"],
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
            created_at=spec["created_at"],
            updated_at=spec.get("received_at") or spec.get("shipped_at") or spec["created_at"],
            shipped_at=spec.get("shipped_at"),
            received_at=spec.get("received_at"),
        )
        db.session.add(item)

    db.session.commit()
    logger.info("企业版供应链演示数据已写入：%s 家门店，%s 条库存，%s 条要货", len(stores), len(inventory), len(request_specs))
    return {
        "created": len(request_specs),
        "stores": len(stores),
        "inventory": len(inventory),
        "requests": len(request_specs),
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
        ):
            if name not in columns:
                db.session.execute(text(f"ALTER TABLE stores ADD COLUMN {name} {ddl}"))
                logger.info("企业版供应链：已补充 stores.%s 字段", name)
    if "supply_requests" in tables:
        columns = {column["name"] for column in inspector.get_columns("supply_requests")}
        for name, ddl in (
            ("expected_ship_at", "DATETIME"),
            ("batch_expiry_at", "DATETIME"),
            ("knowledge_refs", "TEXT NOT NULL DEFAULT '[]'"),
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
    if expiry_added:
        # 旧演示库升级后没有效期：补上可解释的演示效期，避免“临期优先”功能上线即空。
        for item in SupplyInventory.query.filter(SupplyInventory.expiry_at.is_(None)).all():
            store_name = item.store.name if item.store else ""
            days = EXPIRY_DAYS.get((store_name, item.ingredient_name), 30)
            item.expiry_at = utcnow() + timedelta(days=days)
        db.session.commit()


def _ensure_supply_supplier() -> None:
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
    bound = False
    for store in Store.query.filter(Store.supplier_id.is_(None)).all():
        store.supplier_id = supplier.id
        store.supplier_bound_at = utcnow()
        bound = True
    if bound:
        db.session.commit()
        logger.info("企业版供应链：已将历史门店绑定到默认供货商")


def ensure_supply_schema() -> dict:
    """启动时确保企业版表存在，并在空库时写入演示数据。"""
    db.create_all()
    _ensure_supply_columns()
    if Store.query.count() == 0:
        return seed_supply_demo()
    _ensure_supply_supplier()
    return {
        "created": 0,
        "stores": Store.query.count(),
        "inventory": SupplyInventory.query.count(),
        "requests": SupplyRequest.query.count(),
    }
