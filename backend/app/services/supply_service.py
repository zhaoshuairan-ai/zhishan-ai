"""企业版供应链协同业务：要货、配货、发货、签收与演示数据重置。"""
from __future__ import annotations

import json
import math
import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from flask import current_app
from sqlalchemy import or_

from ..extensions import db
from ..models import (
    AUDIT_ACTIONS,
    BINDING_APPROVAL_MODES,
    BINDING_REQUEST_STATUS,
    BINDING_REQUEST_TYPES,
    BINDING_REVIEW_ROLES,
    REQUEST_STATUS,
    SUBSTITUTE_RULES,
    SUPPLY_CATEGORIES,
    URGENCY_LABELS,
    KnowledgeEntry,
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
from ..utils.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ..utils.security import hash_password
from .supply_units import (
    inventory_standard_quantity,
    is_standard_ingredient,
    resolve_unit,
    standard_quantity as to_standard_quantity,
    standard_to_inventory_quantity,
)

OPEN_STATUSES = ("pending", "accepted", "allocating", "shipped")
NEAR_EXPIRY_DAYS = 3
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_DAYS = 7
DEMO_PERMISSION_NOTE = "权限由登录账号、角色、门店/供货商 ID 与邀请码绑定关系共同决定；前端菜单不可越权。"
SUPPLY_ROLE_LABELS = {"store": "门店端", "supplier": "供货商端", "admin": "指挥台"}
# 企业版演示与审计统一按中国标准时间切日，避免 UTC 日期导致“今日/昨日”与趋势错位。
# 使用固定 UTC+8，避免运行环境缺少 tzdata 时 ZoneInfo 无法加载。
APP_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


def _local_date(value: datetime | None) -> date | None:
    if value is None:
        return None
    aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return aware.astimezone(APP_TZ).date()


def _local_today() -> date:
    return datetime.now(APP_TZ).date()


def _utc_naive_for_local_day(day: date, *, next_day: bool = False) -> datetime:
    local = datetime.combine(day, time.min, tzinfo=APP_TZ)
    if next_day:
        local += timedelta(days=1)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


@dataclass
class SupplyScope:
    """一次请求的权限上下文：门店端只看本店，供货商端只看绑定门店。"""

    role: str
    store: Store | None = None
    supplier: SupplySupplier | None = None
    bound_stores: list[Store] = field(default_factory=list)

    @property
    def store_ids(self) -> list[int]:
        if self.role == "store":
            return [self.store.id] if self.store else []
        if self.role == "supplier":
            return [store.id for store in self.bound_stores]
        return [store.id for store in Store.query.order_by(Store.id.asc()).all()]

    @property
    def is_bound(self) -> bool:
        if self.role == "store":
            return bool(self.store and self.store.supplier_id)
        if self.role == "supplier":
            return bool(self.supplier)
        return True

    def store_options(self) -> list[dict]:
        """门店切换候选项只返回身份信息，不携带其他门店的 KPI/库存。"""
        if self.role == "supplier":
            return [store.to_public() for store in self.bound_stores]
        if self.role == "store":
            stores = [self.store] if self.store else []
        else:
            stores = Store.query.order_by(Store.id.asc()).all()
        return [
            {
                "id": store.id,
                "name": store.name,
                "code": store.code,
                "manager": store.manager,
                "supplier_id": store.supplier_id,
                "supplier_name": store.supplier.name if store.supplier else "",
                "collaboration_status": "bound" if store.supplier_id else "unbound",
                "collaboration_status_label": "已绑定供货商" if store.supplier_id else "未绑定供货商",
            }
            for store in stores
        ]

    def supplier_options(self) -> list[dict]:
        if self.role == "supplier":
            suppliers = [self.supplier] if self.supplier else []
        elif self.role == "store":
            suppliers = [self.store.supplier] if self.store and self.store.supplier else []
        else:
            suppliers = SupplySupplier.query.order_by(SupplySupplier.id.asc()).all()
        return [
            {
                "id": supplier.id,
                "name": supplier.name,
                "contact_name": supplier.contact_name,
                "phone": supplier.phone,
                "status": supplier.status,
                "bound_store_count": len(supplier.stores),
            }
            for supplier in suppliers
        ]

    def to_public(self) -> dict:
        supplier = self.supplier
        label = {"store": "门店端", "supplier": "供货商端", "admin": "指挥台"}.get(
            self.role, self.role
        )
        if self.role == "supplier":
            bound_names = [store.name for store in self.bound_stores]
            bound_count = len(self.bound_stores)
        elif self.role == "store":
            bound_names = [self.store.name] if self.store else []
            bound_count = 1 if self.store else 0
        else:
            stores = Store.query.order_by(Store.id.asc()).all()
            bound_names = [store.name for store in stores]
            bound_count = len(stores)
        return {
            "role": self.role,
            "role_label": label,
            "store_id": self.store.id if self.store else None,
            "store_name": self.store.name if self.store else "",
            "supplier_id": supplier.id if supplier else None,
            "supplier_name": supplier.name if supplier else "",
            "network_name": supplier.name if supplier else "",
            "bound_store_count": bound_count,
            "bound_store_names": bound_names,
            "global_store_count": Store.query.count() if self.role == "supplier" else bound_count,
            "is_bound": self.is_bound,
            "can_create_request": bool(self.role == "store" and self.is_bound),
            "permission_note": DEMO_PERMISSION_NOTE,
        }

# 演示用历史日均消耗，真实项目可替换为 POS/出库聚合；这里保留可解释的基准值。
HISTORY_DAILY = {
    "西红柿": 24,
    "鲜鸡蛋": 8,
    "巴沙鱼柳": 6,
    "上海青": 12,
    "低脂牛奶": 3,
    "冷鲜鸡胸肉": 8,
    "东北大米": 4,
    "西兰花": 5,
    "龙利鱼柳": 4,
}

KNOWLEDGE_FALLBACKS = {
    "shelf-life-storage": {
        "title": "保质期与贮存条件的关系",
        "source_name": "食品安全通用常识（教材级）",
        "summary": "保质期与贮存条件共同决定食品安全，冷链中断即使未过期也可能带来风险。",
    },
    "date-marking": {
        "title": "生产日期与保质期怎么看",
        "source_name": "GB 7718《食品安全国家标准 预包装食品标签通则》（名称引用）",
        "summary": "批次、生产日期与到期日应可追溯，临期批次应优先流转。",
    },
    "near-expiry-food": {
        "title": "临期食品能不能吃",
        "source_name": "食品安全通用常识（教材级）",
        "summary": "临期不等于变质，但应检查包装、贮存条件并按先进先出优先消耗。",
    },
    "product-standard-no": {
        "title": "产品标准号是什么",
        "source_name": "GB 7718《食品安全国家标准 预包装食品标签通则》（名称引用）",
        "summary": "产品标准号用于标识执行标准，是来源与合规核验的一部分。",
    },
    "nutrition-label-basics": {
        "title": "营养成分表的基本结构",
        "source_name": "GB 28050《食品安全国家标准 预包装食品营养标签通则》（名称引用）",
        "summary": "营养成分表按项目、每100g或每份及NRV%呈现，可作为食物成分参考。",
    },
    "ocr-vs-lab-test": {
        "title": "标签识别不能替代实验室检测",
        "source_name": "平台功能边界说明（工程性说明）",
        "summary": "批次、来源和标签信息是追溯线索，微生物、农残等安全指标仍需实验室检测。",
    },
}


def _as_float(value, field: str, *, minimum: float = 0.01) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field}必须是数字")
    if not math.isfinite(number) or number < minimum:
        raise ValidationError(f"{field}必须大于 0")
    return round(number, 2)


def _as_int(value, field: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field}必须是整数")
    return number


def _parse_datetime(value, field: str) -> datetime:
    if not value:
        return utcnow() + timedelta(days=1)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValidationError(f"{field}格式不正确，应为 ISO 日期时间")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _next_request_no() -> str:
    prefix = datetime.now().strftime("SQ%Y%m%d")
    serial = SupplyRequest.query.count() + 1
    for _ in range(1000):
        candidate = f"{prefix}-{serial:03d}"
        if not SupplyRequest.query.filter_by(request_no=candidate).first():
            return candidate
        serial += 1
    return f"{prefix}-{int(datetime.now().timestamp())}"


def _next_binding_request_no() -> str:
    prefix = datetime.now().strftime("BND%Y%m%d")
    serial = SupplyBindingRequest.query.count() + 1
    for _ in range(1000):
        candidate = f"{prefix}-{serial:03d}"
        if not SupplyBindingRequest.query.filter_by(request_no=candidate).first():
            return candidate
        serial += 1
    return f"{prefix}-{int(datetime.now().timestamp())}"


def _store_or_404(store_id: int) -> Store:
    store = db.session.get(Store, store_id)
    if not store:
        raise NotFoundError("门店不存在", details={"store_id": store_id})
    return store


def _request_or_404(request_id: int) -> SupplyRequest:
    item = db.session.get(SupplyRequest, request_id)
    if not item:
        raise NotFoundError("要货需求不存在", details={"request_id": request_id})
    return item


def _supplier_or_default(supplier_id: int | None = None) -> SupplySupplier | None:
    if supplier_id is not None:
        supplier = db.session.get(SupplySupplier, supplier_id)
        if not supplier:
            raise NotFoundError("供货商不存在", details={"supplier_id": supplier_id})
        return supplier
    return (
        SupplySupplier.query.filter_by(status="active")
        .order_by(SupplySupplier.id.asc())
        .first()
        or SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
    )


def resolve_scope(
    *,
    role: str | None = None,
    store_id: int | None = None,
    supplier_id: int | None = None,
) -> SupplyScope:
    """解析演示身份；正式版可在此替换为账号-企业-门店绑定关系。"""
    normalized = (role or "supplier").strip().lower()
    if normalized not in ("store", "supplier", "admin"):
        raise ValidationError("role 只能是 store、supplier 或 admin")
    if normalized == "admin":
        store = _store_or_404(store_id) if store_id else None
        supplier = _supplier_or_default(supplier_id) if supplier_id else None
        stores = Store.query.order_by(Store.id.asc()).all()
        return SupplyScope(
            role="admin",
            store=store,
            supplier=supplier,
            bound_stores=stores,
        )
    supplier = _supplier_or_default(supplier_id)
    if normalized == "store":
        store = _store_or_404(store_id) if store_id else Store.query.order_by(Store.id.asc()).first()
        if store is None:
            return SupplyScope(role="store")
        if supplier is not None and store.supplier_id and store.supplier_id != supplier.id:
            raise ForbiddenError("门店不属于该供货商")
        scoped_supplier = store.supplier
        bound = (
            Store.query.filter_by(supplier_id=scoped_supplier.id).order_by(Store.id.asc()).all()
            if scoped_supplier
            else []
        )
        return SupplyScope(role="store", store=store, supplier=scoped_supplier, bound_stores=bound)
    bound = (
        Store.query.filter_by(supplier_id=supplier.id).order_by(Store.id.asc()).all()
        if supplier
        else []
    )
    return SupplyScope(role="supplier", supplier=supplier, bound_stores=bound)


def role_for_user(user) -> str | None:
    """登录账号唯一的企业身份；管理员优先，其次门店 / 供货商。"""
    if user is None:
        return None
    if getattr(user, "role", "") == "admin":
        return "admin"
    role = getattr(user, "supply_role", None)
    return role if role in ("store", "supplier") else None


def resolve_scope_for_user(
    user,
    *,
    role: str | None = None,
    store_id: int | None = None,
    supplier_id: int | None = None,
) -> SupplyScope:
    """从登录 Token 解析作用域；query 中的 role / ID 只能与账号绑定一致。"""
    effective = role_for_user(user)
    if effective is None:
        raise ForbiddenError("该账号未开通企业版身份，请使用门店、供货商或管理员账号登录")

    requested = (role or "").strip().lower() or None
    if requested and requested not in ("store", "supplier", "admin"):
        raise ValidationError("role 只能是 store、supplier 或 admin")
    if requested and requested != effective:
        raise ForbiddenError(
            f"登录账号身份为「{SUPPLY_ROLE_LABELS.get(effective, effective)}」，"
            f"不能以「{SUPPLY_ROLE_LABELS.get(requested, requested)}」访问",
            details={"account_role": effective, "requested_role": requested},
        )

    if effective == "admin":
        scoped_store = _store_or_404(store_id) if store_id else None
        scoped_supplier = _supplier_or_default(supplier_id) if supplier_id else None
        stores = Store.query.order_by(Store.id.asc()).all()
        return SupplyScope(
            role="admin",
            store=scoped_store,
            supplier=scoped_supplier,
            bound_stores=stores,
        )

    if effective == "store":
        account_store_id = getattr(user, "store_id", None)
        if not account_store_id:
            raise ForbiddenError("门店账号尚未绑定门店，请先在登录页注册门店或使用门店账号登录")
        if store_id and int(store_id) != int(account_store_id):
            raise ForbiddenError(
                "门店账号只能访问本店数据",
                details={"account_store_id": account_store_id, "requested_store_id": store_id},
            )
        store = db.session.get(Store, int(account_store_id))
        if store is None:
            raise ForbiddenError("账号绑定门店已失效，请重新绑定")
        scoped_supplier = store.supplier
        if supplier_id and (scoped_supplier is None or int(supplier_id) != scoped_supplier.id):
            raise ForbiddenError("门店账号不能跨供货网络访问")
        bound = (
            Store.query.filter_by(supplier_id=scoped_supplier.id).order_by(Store.id.asc()).all()
            if scoped_supplier
            else []
        )
        return SupplyScope(role="store", store=store, supplier=scoped_supplier, bound_stores=bound)

    account_supplier_id = getattr(user, "supplier_id", None)
    if not account_supplier_id:
        raise ForbiddenError("供货商账号尚未绑定供货网络，请使用 SUP 邀请码绑定")
    supplier = db.session.get(SupplySupplier, int(account_supplier_id))
    if supplier is None:
        raise ForbiddenError("账号绑定供货网络已失效，请重新绑定")
    if supplier_id and int(supplier_id) != supplier.id:
        raise ForbiddenError(
            "供货商账号只能访问自身绑定网络",
            details={"account_supplier_id": supplier.id, "requested_supplier_id": supplier_id},
        )
    bound = Store.query.filter_by(supplier_id=supplier.id).order_by(Store.id.asc()).all()
    if store_id and int(store_id) not in {store.id for store in bound}:
        raise ForbiddenError("该门店不在当前供货商绑定网络内")
    return SupplyScope(role="supplier", supplier=supplier, bound_stores=bound)


def _contact_snapshot(role: str, *, store: Store | None = None, supplier: SupplySupplier | None = None) -> dict:
    if role == "supplier" and supplier is not None:
        return {
            "contact_name": supplier.contact_name or "",
            "phone": supplier.phone or "",
            "service_hours": supplier.service_hours or "",
            "supply_note": supplier.supply_note or "",
        }
    if role == "store" and store is not None:
        return {
            "contact_name": store.manager or "",
            "phone": store.phone or "",
            "business_hours": store.business_hours or "",
            "receiving_note": store.receiving_note or "",
            "display_note": store.display_note or "",
        }
    return {}


def _unbound_identity(user, portal: str) -> dict:
    """未绑定企业身份：只返回引导页需要的最小信息，绝不夹带默认门店/网络数据。"""
    normalized = portal if portal in ("store", "supplier") else "store"
    return {
        "role": normalized,
        "role_label": f"{SUPPLY_ROLE_LABELS[normalized]}（待绑定）",
        "portal": normalized,
        "account_name": getattr(user, "display_name", "") or getattr(user, "username", ""),
        "username": getattr(user, "username", ""),
        "user": user.to_public() if hasattr(user, "to_public") else {},
        "store": None,
        "supplier": None,
        "store_id": None,
        "store_name": "",
        "supplier_id": None,
        "supplier_name": "",
        "network_name": "未绑定供货网络",
        "bound_store_count": 0,
        "is_bound": False,
        "binding_status": "unbound",
        "onboarding_required": True,
        "binding_notice": "未绑定门店 / 未绑定供货网络",
        "contact": {},
        "can_edit_contact": False,
        "unbind_requested_at": None,
        "is_network_owner": False,
        "can_demo_switch": bool(getattr(user, "is_demo", False)),
        "demo_mode": bool(current_app.config.get("SUPPLY_DEMO_MODE", False)),
        "permission_note": "未绑定账号不能查看看板、提交要货或访问其他门店数据；请输入 ST / SUP 邀请码完成绑定。",
    }


def identity_for_user(user) -> dict:
    """返回前端登录后的只读身份快照，不包含其他门店 / 网络数据。

    未绑定账号也返回一个 onboarding 身份，但所有企业数据接口仍会因
    role_for_user 为空而拒绝，避免把默认测试门店当成新账号的绑定。
    """
    role = role_for_user(user)
    if role is None:
        portal = str(getattr(user, "enterprise_portal", "") or "").strip().lower()
        if portal not in ("store", "supplier"):
            raise ForbiddenError("该账号未开通企业版身份，请先输入邀请码绑定")
        return _unbound_identity(user, portal)

    store = db.session.get(Store, user.store_id) if role == "store" and user.store_id else None
    supplier = (
        db.session.get(SupplySupplier, user.supplier_id)
        if role == "supplier" and user.supplier_id
        else None
    )
    if role == "store" and store is None:
        return _unbound_identity(user, "store")
    if role == "supplier" and supplier is None:
        return _unbound_identity(user, "supplier")

    # 门店端只返回自身与所属网络名称，不返回供货商的绑定门店列表 / 邀请码。
    network_supplier = supplier if role == "supplier" else (store.supplier if store else None)
    if role == "admin":
        bound_count = Store.query.count()
        network_name = "全局供货网络"
    elif role == "store":
        bound_count = 1 if store else 0
        network_name = network_supplier.name if network_supplier else "未绑定供货网络"
    else:
        bound_count = (
            Store.query.filter_by(supplier_id=supplier.id).count() if supplier else 0
        )
        network_name = supplier.name if supplier else "未绑定供货网络"

    if role == "store":
        binding_notice = (
            f"已绑定至{store.name}（{store.code}） · {network_supplier.name}"
            if network_supplier
            else f"{store.name}（{store.code}）已建立 · 当前未绑定供货网络"
        )
    elif role == "supplier":
        binding_notice = f"已绑定至{supplier.name}"
    else:
        binding_notice = "指挥台 · 全局数据权限"

    latest_binding = None
    if role == "store" and store:
        latest_binding = (
            SupplyBindingRequest.query.filter_by(store_id=store.id, requester_role="store")
            .order_by(SupplyBindingRequest.created_at.desc(), SupplyBindingRequest.id.desc())
            .first()
        )
    elif role == "supplier" and supplier:
        latest_binding = (
            SupplyBindingRequest.query.filter_by(
                supplier_id=supplier.id, requester_role="supplier"
            )
            .order_by(SupplyBindingRequest.created_at.desc(), SupplyBindingRequest.id.desc())
            .first()
        )

    approval_scope = SupplyScope(role=role, store=store, supplier=network_supplier)
    approval_context = binding_approval_context(approval_scope, user)
    if role == "store" and store:
        current_blockers = binding_blockers(store)
    elif role == "supplier" and network_supplier:
        current_blockers = binding_network_blockers(network_supplier)
    else:
        current_blockers = None

    return {
        "role": role,
        "role_label": SUPPLY_ROLE_LABELS.get(role, role),
        "portal": role,
        "account_name": getattr(user, "display_name", "") or getattr(user, "username", ""),
        "username": getattr(user, "username", ""),
        "user": user.to_public() if hasattr(user, "to_public") else {},
        "store": store.to_public() if store else None,
        "supplier": supplier.to_public() if supplier else None,
        "store_id": store.id if store else None,
        "store_name": store.name if store else "",
        "supplier_id": network_supplier.id if network_supplier else None,
        "supplier_name": network_supplier.name if network_supplier else "",
        "network_name": network_name,
        "bound_store_count": bound_count,
        "is_bound": True
        if role == "admin"
        else (bool(store.supplier_id) if role == "store" and store else bool(supplier)),
        "binding_status": "bound" if (role == "admin" or network_supplier) else "network_unbound",
        "onboarding_required": False,
        "binding_notice": binding_notice,
        "contact": _contact_snapshot(role, store=store, supplier=supplier),
        "can_edit_contact": role in ("store", "supplier", "admin"),
        "unbind_requested_at": (
            latest_binding.created_at.isoformat() + "Z" if latest_binding else None
        ),
        "latest_binding_request": latest_binding.to_public() if latest_binding else None,
        "is_network_owner": bool(
            role == "supplier"
            and supplier
            and (supplier.owner_user_id is None or supplier.owner_user_id == user.id)
        ),
        "binding_approval_mode": approval_context["approval_mode"],
        "binding_approval_mode_label": approval_context["approval_mode_label"],
        "binding_reviewer_label": approval_context["reviewer_label"],
        "supplier_owner_configured": approval_context["owner_configured"],
        "can_review_binding_requests": approval_context["can_review"],
        "can_comment_binding_requests": approval_context["can_comment"],
        "can_self_unbind": approval_context["can_self_unbind"],
        "binding_blockers": current_blockers,
        # 仅指挥台演示管理员在门户内看到快捷演示入口；门店/供货商账号门户内不出现切换。
        "can_demo_switch": bool(getattr(user, "is_demo", False)),
        "demo_mode": bool(current_app.config.get("SUPPLY_DEMO_MODE", False)),
        "permission_note": DEMO_PERMISSION_NOTE,
    }


def bind_enterprise_account(user, payload: dict, *, ip: str = "") -> dict:
    """未绑定账号通过有效 ST/SUP 邀请码建立企业身份。

    - ST：为该账号创建独立门店，并立即绑定邀请码所属供货网络；
    - SUP：把账号加入邀请码所属供货网络。
    任何角色、绑定关系都只在这里显式写入，绝不从 query/localStorage 推断。
    """
    if getattr(user, "role", "") == "admin":
        raise ForbiddenError("管理员账号不需要绑定企业身份")
    mode = str(payload.get("mode") or payload.get("portal") or "").strip().lower()
    if mode not in ("store", "supplier"):
        raise ValidationError("绑定类型只能是 store 或 supplier")
    current_role = role_for_user(user)
    missing_target = (
        current_role == mode
        and ((mode == "store" and not user.store_id) or (mode == "supplier" and not user.supplier_id))
    )
    if current_role is not None and not missing_target:
        raise ConflictError("该账号已完成企业绑定，请到“绑定详情”查看或申请解绑")
    invite_code = str(payload.get("invite_code") or "").strip().upper()
    invite_type = "store" if mode == "store" else "supplier"
    invite = _find_invite(invite_code, invite_type)
    supplier = invite.supplier
    if supplier is None or supplier.status != "active":
        raise ConflictError("邀请码所属供货网络已停用")

    now = utcnow()
    actor = actor_from_user(user)
    actor["ip"] = ip
    bound_store: Store | None = None
    if mode == "store":
        store_name = str(payload.get("store_name") or "").strip()[:80]
        if not store_name:
            store_name = f"{getattr(user, 'display_name', '') or getattr(user, 'username', '')}的门店"
        contact_name = str(payload.get("contact_name") or getattr(user, "real_name", "") or getattr(user, "display_name", "") or getattr(user, "username", "")).strip()[:40]
        phone = str(payload.get("phone") or getattr(user, "phone", "") or "").strip()[:30]
        store = Store(
            name=store_name,
            code=_generate_store_code(),
            address=str(payload.get("address") or "").strip()[:200],
            manager=contact_name,
            phone=phone,
            display_note="通过 ST 邀请码绑定创建",
            business_hours=str(payload.get("business_hours") or "08:00-20:00")[:80],
            receiving_note=str(payload.get("receiving_note") or "")[:300],
            status="active",
            supplier_id=supplier.id,
            supplier_bound_at=now,
            created_at=now,
            updated_at=now,
        )
        db.session.add(store)
        db.session.flush()
        bound_store = store
        user.supply_role = "store"
        user.store_id = store.id
        user.supplier_id = None
        user.enterprise_portal = "store"
        _consume_invite(invite, role="store", store=store, supplier=supplier, actor=actor)
        detail = f"新账号使用 ST 邀请码绑定门店「{store.name}」至「{supplier.name}」"
        action = "join_store"
    else:
        user.supply_role = "supplier"
        user.supplier_id = supplier.id
        user.store_id = None
        user.enterprise_portal = "supplier"
        _consume_invite(invite, role="supplier", store=None, supplier=supplier, actor=actor)
        detail = f"新账号使用 SUP 邀请码绑定供货网络「{supplier.name}」"
        action = "join_supplier"

    record_audit(
        actor=actor,
        action=action,
        role=mode,
        store=bound_store,
        supplier=supplier,
        object_type="invite",
        object_id=invite.id,
        object_no=invite.code,
        detail=detail,
        commit=False,
    )
    db.session.commit()
    return {
        "session": identity_for_user(user),
        "user": user.to_public(),
        "message": (
            f"已绑定至门店「{bound_store.name}」"
            if mode == "store" and bound_store is not None
            else f"已绑定至供货网络「{supplier.name}」"
        ),
    }


def demo_user_for(role: str, store_id: int | None = None):
    """评委演示会话：只返回预置演示账号，不接受任意账号名。

    跨角色快捷跳转时允许指定演示门店，后端仍只从已绑定该门店的演示账号中挑选，
    不会把任意 store_id 变成新的数据权限。
    """
    from ..models import User

    normalized = (role or "").strip().lower()
    if normalized not in ("store", "supplier", "admin"):
        raise ValidationError("演示身份只能是 store、supplier 或 admin")

    if normalized == "store" and store_id is not None:
        try:
            target_store_id = int(store_id)
        except (TypeError, ValueError):
            raise ValidationError("store_id 必须是数字")
        user = User.query.filter_by(
            supply_role="store",
            store_id=target_store_id,
            is_demo=True,
        ).first()
        if user is None:
            raise NotFoundError("该门店没有可用的演示账号")
        return user

    # 门店端开场使用社区店：数据量适中，且能演示“未签收不点亮第五步”。
    usernames = {"store": "store_community", "supplier": "supplier_demo", "admin": "demo"}
    username = usernames[normalized]
    user = User.query.filter_by(username=username).first()
    if user is None:
        from ..seed.supply_seed import ensure_supply_accounts

        ensure_supply_accounts()
        user = User.query.filter_by(username=username).first()
    if user is None:
        raise NotFoundError("演示账号不存在，请先执行 flask init-db")
    return user


ENTERPRISE_USERNAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fa5]{3,20}$")


def _require_text(payload: dict, key: str, label: str, *, max_len: int) -> str:
    value = str(payload.get(key) or "").strip()
    if not value:
        raise ValidationError(f"请填写{label}")
    if len(value) > max_len:
        raise ValidationError(f"{label}不能超过 {max_len} 个字符")
    return value


def _generate_supplier_invite_code() -> str:
    for _ in range(100):
        code = "SUP-" + "".join(secrets.choice(INVITE_ALPHABET) for _ in range(4))
        if not SupplyInvite.query.filter_by(code=code).first() and not SupplySupplier.query.filter_by(
            invite_code=code
        ).first():
            return code
    raise ConflictError("供货网络邀请码生成失败，请重试")


def _generate_store_code() -> str:
    for _ in range(100):
        code = "SHOP-" + "".join(secrets.choice(INVITE_ALPHABET) for _ in range(6))
        if not Store.query.filter_by(code=code).first():
            return code
    raise ConflictError("门店编码生成失败，请重试")


def register_enterprise_account(payload: dict, *, ip: str = "") -> dict:
    """乡镇 B2B 自助注册：供货商创建自己的网络，门店创建自己的门店。

    注册后账号即获得对应企业身份，不需要指挥台分配；门店仍须通过 ST 码
    或供货商审批后才能发起要货。管理员/指挥台不开放自助注册。
    """
    portal = str(payload.get("portal") or "").strip().lower()
    if portal not in ("store", "supplier"):
        raise ValidationError("企业自助注册仅支持门店端或供货商端")
    username = _require_text(payload, "username", "企业账号", max_len=20)
    if not ENTERPRISE_USERNAME_RE.match(username):
        raise ValidationError("企业账号需为 3-20 位中文、字母、数字或下划线")
    password = str(payload.get("password") or "")
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidationError("密码至少 8 位，且同时包含字母和数字")
    if User.query.filter_by(username=username).first():
        raise ConflictError("该企业账号已被注册，请更换")
    contact_name = _require_text(payload, "contact_name", "联系人", max_len=40)
    phone = _require_text(payload, "phone", "联系电话", max_len=30)
    address = str(payload.get("address") or "").strip()[:200]
    display_name = str(payload.get("display_name") or "").strip()[:20] or contact_name
    invite_code = str(payload.get("invite_code") or "").strip().upper()
    if invite_code and portal == "supplier":
        raise ValidationError("供货商注册默认创建自己的供货网络，无需填写 SUP 邀请码")

    registration_invite = None
    if portal == "store" and invite_code:
        probe = SupplyInvite.query.filter_by(code=invite_code).first()
        if probe is None:
            raise ValidationError("邀请码不正确，请核对后重试")
        if probe.code_type not in ("store", "supplier"):
            raise ValidationError("邀请码类型不支持当前绑定入口")
        registration_invite = _find_invite(invite_code, probe.code_type)

    if portal == "supplier":
        network_name = _require_text(payload, "company_name", "供货网络名称", max_len=100)
        if SupplySupplier.query.filter_by(name=network_name).first():
            raise ConflictError("该供货网络名称已存在，请更换")
        now = utcnow()
        sup_code = _generate_supplier_invite_code()
        inherited_mode = configured_binding_approval_mode()
        existing_network = SupplySupplier.query.order_by(SupplySupplier.id.asc()).first()
        if existing_network and existing_network.approval_mode in BINDING_APPROVAL_MODES:
            inherited_mode = existing_network.approval_mode
        supplier = SupplySupplier(
            name=network_name,
            invite_code=sup_code,
            invite_expires_at=now + timedelta(days=INVITE_DAYS),
            contact_name=contact_name,
            phone=phone,
            address=address,
            approval_mode=inherited_mode,
            status="active",
            created_at=now,
            updated_at=now,
        )
        db.session.add(supplier)
        db.session.flush()
        user = User(
            username=username,
            display_name=display_name,
            password_hash=hash_password(password),
            is_demo=False,
            is_active=True,
            role="user",
            supply_role="supplier",
            supplier_id=supplier.id,
            created_at=now,
        )
        db.session.add(user)
        db.session.flush()
        supplier.owner_user_id = user.id
        db.session.add_all(
            [
                SupplyInvite(
                    code=sup_code,
                    code_type="supplier",
                    supplier_id=supplier.id,
                    label="供货网络接入码 · 注册赠送",
                    expires_at=now + timedelta(days=INVITE_DAYS),
                    max_uses=5,
                    single_use=False,
                    status="active",
                    created_by_user_id=user.id,
                    created_at=now,
                    updated_at=now,
                ),
                SupplyInvite(
                    code=_generate_invite_code("store"),
                    code_type="store",
                    supplier_id=supplier.id,
                    label="门店协同码 · 注册赠送",
                    expires_at=now + timedelta(days=INVITE_DAYS),
                    max_uses=10,
                    single_use=False,
                    status="active",
                    created_by_user_id=user.id,
                    created_at=now,
                    updated_at=now,
                ),
            ]
        )
        scope = SupplyScope(role="supplier", supplier=supplier, bound_stores=[])
        detail = f"供货商自助注册「{network_name}」，成为网络 Owner"
    else:
        store_name = _require_text(payload, "company_name", "门店名称", max_len=80)
        now = utcnow()
        store = Store(
            name=store_name,
            code=_generate_store_code(),
            address=address,
            manager=contact_name,
            phone=phone,
            status="active",
            supplier_id=None,
            supplier_bound_at=None,
            created_at=now,
            updated_at=now,
        )
        db.session.add(store)
        db.session.flush()
        user = User(
            username=username,
            display_name=display_name,
            password_hash=hash_password(password),
            is_demo=False,
            is_active=True,
            role="user",
            supply_role="store",
            store_id=store.id,
            created_at=now,
        )
        db.session.add(user)
        db.session.flush()
        scope = SupplyScope(role="store", store=store, bound_stores=[])
        detail = f"门店自助注册「{store_name}」，等待 ST 绑定或供货商审批"

        # 注册表单可选填 ST / SUP：ST 直接绑定，SUP 创建待审批申请。
        if registration_invite is not None:
            supplier = registration_invite.supplier
            actor = actor_from_user(user)
            actor["ip"] = ip
            if registration_invite.code_type == "store":
                store.supplier_id = supplier.id
                store.supplier_bound_at = utcnow()
                store.updated_at = utcnow()
                _consume_invite(
                    registration_invite,
                    role="store",
                    store=store,
                    supplier=supplier,
                    actor=actor,
                )
                record_audit(
                    actor=actor,
                    action="join_store",
                    scope=scope,
                    role="store",
                    store=store,
                    supplier=supplier,
                    object_type="invite",
                    object_id=registration_invite.id,
                    object_no=registration_invite.code,
                    detail=f"门店「{store_name}」注册时使用 ST 码直接绑定供货网络「{supplier.name}」",
                    commit=False,
                )
                detail += f"，使用 {registration_invite.code} 直接绑定供货网络「{supplier.name}」"
            else:
                now_application = utcnow()
                application = SupplyStoreApplication(
                    store_id=store.id,
                    supplier_id=supplier.id,
                    invite_id=registration_invite.id,
                    status="pending",
                    message="门店注册时使用 SUP 邀请码提交绑定申请",
                    applied_by_user_id=user.id,
                    created_at=now_application,
                    updated_at=now_application,
                )
                db.session.add(application)
                db.session.flush()
                record_audit(
                    actor=actor,
                    action="apply_store_binding",
                    scope=scope,
                    role="store",
                    store=store,
                    supplier=supplier,
                    object_type="store_application",
                    object_id=application.id,
                    object_no=store.code,
                    detail=(
                        f"门店「{store_name}」注册时使用 {registration_invite.code} "
                        f"申请加入供货网络「{supplier.name}」，等待对方审批"
                    ),
                    commit=False,
                )
                detail += f"，使用 {registration_invite.code} 提交供货网络「{supplier.name}」绑定申请"

    actor = actor_from_user(user)
    actor["ip"] = ip
    record_audit(
        actor=actor,
        action="register_enterprise",
        scope=scope,
        object_type="account",
        object_id=user.id,
        object_no=username,
        detail=detail,
        commit=False,
    )
    db.session.commit()
    return {"user": user, "scope": scope}


def _require_role(scope: SupplyScope | None, role: str) -> None:
    if scope is not None and scope.role != role:
        raise ForbiddenError(
            "当前账号角色无权执行该操作",
            details={"required_role": role, "current_role": scope.role},
        )


def _require_admin_or_supplier(scope: SupplyScope | None) -> None:
    if scope is not None and scope.role not in ("admin", "supplier"):
        raise ForbiddenError("仅供货商 Owner 或指挥台可以管理门店邀请码")


def _assert_supplier_owner(
    scope: SupplyScope | None,
    actor: dict | None,
    supplier: SupplySupplier | None = None,
) -> SupplySupplier:
    """供货网络管理权归 Owner；历史演示网络 owner_user_id 为空时兼容放行。"""
    if scope is None or scope.role == "admin":
        target = supplier or (scope.supplier if scope else None)
        if target is None:
            raise NotFoundError("供货网络不存在")
        return target
    if scope.role != "supplier" or scope.supplier is None:
        raise ForbiddenError("仅供货商 Owner 可以管理本网络")
    target = supplier or scope.supplier
    if target.id != scope.supplier.id:
        raise ForbiddenError("只能管理自己的供货网络")
    owner_user_id = getattr(target, "owner_user_id", None)
    actor_id = (actor or {}).get("id")
    if owner_user_id is not None and actor_id is not None and int(owner_user_id) != int(actor_id):
        raise ForbiddenError("当前账号不是该供货网络 Owner，不能管理门店与邀请码")
    return target


def _assert_invite_manageable(
    scope: SupplyScope | None,
    invite: SupplyInvite,
    actor: dict | None,
) -> None:
    if scope is None or scope.role == "admin":
        return
    if scope.role != "supplier" or scope.supplier is None:
        raise ForbiddenError("仅供货商 Owner 或指挥台可以管理邀请码")
    if invite.supplier_id != scope.supplier.id:
        raise ForbiddenError("只能管理自己供货网络的邀请码")
    _assert_supplier_owner(scope, actor)


def _require_store_bound(scope: SupplyScope | None, store_id: int | None = None) -> Store:
    store = _store_or_404(store_id) if store_id else (scope.store if scope else None)
    if store is None:
        raise NotFoundError("门店不存在")
    if scope is not None and scope.role == "store" and scope.store and store.id != scope.store.id:
        raise ForbiddenError("门店账号只能操作本店数据")
    if not store.supplier_id:
        raise ConflictError("门店尚未绑定供货商，请先输入企业协同邀请码")
    return store


def _ensure_request_access(item: SupplyRequest, scope: SupplyScope | None) -> None:
    if scope is None:
        return
    if scope.role == "admin":
        return
    if scope.role == "store":
        if not scope.store or item.store_id != scope.store.id:
            raise ForbiddenError("超市端只能访问本店要货数据")
        return
    if not scope.supplier or item.store_id not in scope.store_ids:
        raise ForbiddenError("该要货单不属于当前供货商的绑定门店")


def _generate_invite_code(code_type: str) -> str:
    prefix = "ST" if code_type == "store" else "SUP"
    for _ in range(100):
        code = f"{prefix}-" + "".join(secrets.choice(INVITE_ALPHABET) for _ in range(4))
        if not SupplyInvite.query.filter_by(code=code).first():
            return code
    raise ConflictError("邀请码生成失败，请重试")


def actor_from_user(user) -> dict:
    if user is None:
        return {"id": None, "username": "system", "display_name": "系统", "role": "", "ip": ""}
    return {
        "id": getattr(user, "id", None),
        "username": getattr(user, "username", "") or "system",
        "display_name": getattr(user, "display_name", "") or getattr(user, "username", "") or "系统",
        "role": role_for_user(user) or getattr(user, "role", "") or "",
        "ip": "",
    }


def record_audit(
    *,
    actor: dict | None,
    action: str,
    scope: SupplyScope | None = None,
    role: str | None = None,
    store: Store | None = None,
    supplier: SupplySupplier | None = None,
    object_type: str = "",
    object_id: int | None = None,
    object_no: str = "",
    result: str = "success",
    detail: str = "",
    commit: bool = True,
) -> SupplyAuditLog:
    actor = actor or {}
    resolved_role = role or (scope.role if scope else "")
    resolved_store = store or (scope.store if scope else None)
    resolved_supplier = supplier or (scope.supplier if scope else None)
    role_label = {"store": "门店", "supplier": "供货商", "admin": "指挥台"}.get(
        resolved_role, resolved_role or "系统"
    )
    log = SupplyAuditLog(
        user_id=actor.get("id"),
        username=str(actor.get("display_name") or actor.get("username") or "system")[:80],
        role=resolved_role,
        role_label=role_label,
        store_id=resolved_store.id if resolved_store else None,
        store_name=resolved_store.name if resolved_store else "",
        supplier_id=resolved_supplier.id if resolved_supplier else None,
        supplier_name=resolved_supplier.name if resolved_supplier else "",
        action=action,
        action_label=AUDIT_ACTIONS.get(action, action),
        object_type=object_type,
        object_id=object_id,
        object_no=str(object_no or "")[:100],
        result=result,
        detail=str(detail or "")[:2000],
        ip=str(actor.get("ip") or "")[:80],
        user_agent=str(actor.get("user_agent") or "")[:300],
    )
    db.session.add(log)
    if commit:
        db.session.commit()
    return log


def record_login(user, *, ip: str = "", detail: str = "", user_agent: str = "") -> None:
    actor = actor_from_user(user)
    actor["ip"] = ip
    actor["user_agent"] = user_agent
    resolved_role = role_for_user(user)
    if resolved_role not in ("store", "supplier", "admin"):
        # 家庭端普通账号登录不写入企业版审计，避免污染角色过滤。
        return
    store = (
        db.session.get(Store, user.store_id)
        if resolved_role == "store" and getattr(user, "store_id", None)
        else None
    )
    supplier = (
        db.session.get(SupplySupplier, user.supplier_id)
        if resolved_role == "supplier" and getattr(user, "supplier_id", None)
        else (store.supplier if store and store.supplier else None)
    )
    record_audit(
        actor=actor,
        action="login",
        role=resolved_role,
        store=store,
        supplier=supplier,
        object_type="session",
        object_no=getattr(user, "username", ""),
        detail=detail or f"登录{SUPPLY_ROLE_LABELS.get(resolved_role, resolved_role)}企业协同门户",
    )


VIEW_ACTIONS = {
    "order": ("view_order", "request"),
    "store": ("view_store", "store"),
    "batch": ("view_batch", "batch"),
}


def record_object_view(
    actor: dict | None,
    scope: SupplyScope,
    *,
    object_type: str,
    object_id: int | None = None,
    object_no: str = "",
    detail: str = "",
) -> SupplyAuditLog:
    """记录订单 / 门店 / 批次查看，先校验作用域再做短时去重。"""
    if object_type not in VIEW_ACTIONS:
        raise ValidationError("object_type 只能是 order、store 或 batch")
    action, resolved_type = VIEW_ACTIONS[object_type]
    if object_type == "order":
        item = _request_or_404(int(object_id or 0))
        _ensure_request_access(item, scope)
        object_id = item.id
        object_no = item.request_no
        store_name = item.store.name if item.store else ""
        detail = detail or f"查看要货单 {item.ingredient_name} · {store_name}"
    elif object_type == "store":
        store = _store_or_404(int(object_id or 0))
        if scope.role != "admin" and store.id not in scope.store_ids:
            raise ForbiddenError("当前身份无权查看该门店")
        object_id = store.id
        object_no = store.code
        detail = detail or f"查看门店 {store.name} · {store.code}"
    else:
        if not object_no:
            raise ValidationError("查看批次需要提供 object_no")
        candidates = SupplyRequest.query.filter_by(batch_no=object_no).all()
        if not candidates:
            raise NotFoundError("批次不存在", details={"batch_no": object_no})
        if scope.role != "admin" and not any(
            item.store_id in scope.store_ids for item in candidates
        ):
            raise ForbiddenError("当前身份无权查看该批次")
        object_id = candidates[0].id
        detail = detail or f"查看批次 {object_no}"

    cutoff = utcnow() - timedelta(minutes=2)
    existing_query = SupplyAuditLog.query.filter(
        SupplyAuditLog.action == action,
        SupplyAuditLog.object_no == object_no,
        SupplyAuditLog.created_at >= cutoff,
    )
    if actor and actor.get("id"):
        existing_query = existing_query.filter(SupplyAuditLog.user_id == actor.get("id"))
    existing = existing_query.order_by(SupplyAuditLog.id.desc()).first()
    if existing:
        return existing
    return record_audit(
        actor=actor,
        action=action,
        scope=scope,
        object_type=resolved_type,
        object_id=object_id,
        object_no=object_no,
        detail=detail,
    )


def record_view(actor: dict | None, scope: SupplyScope) -> None:
    """看板查看审计做 5 分钟去重，避免轮询写爆日志。"""
    if not actor or not actor.get("id"):
        return
    # 指挥台演示巡检不写只读查看，保证固定基线 49 条不随浏览漂移；
    # 门店/供货商查看仍按角色写入。
    if scope.role == "admin":
        return
    cutoff = utcnow() - timedelta(minutes=5)
    exists = (
        SupplyAuditLog.query.filter(
            SupplyAuditLog.user_id == actor.get("id"),
            SupplyAuditLog.action == "view_dashboard",
            SupplyAuditLog.role == scope.role,
            SupplyAuditLog.created_at >= cutoff,
        )
        .order_by(SupplyAuditLog.id.desc())
        .first()
    )
    if exists:
        return
    record_audit(
        actor=actor,
        action="view_dashboard",
        scope=scope,
        object_type="dashboard",
        object_no=f"{scope.role}:{scope.store.id if scope.store else scope.supplier.id if scope.supplier else 'all'}",
        detail=f"查看 {scope.to_public()['role_label']} 看板",
    )


def _invite_targets(invite: SupplyInvite) -> list[dict]:
    """把邀请码核销记录还原成真实的门店/供货网络绑定目标。

    邀请码本身只记录 used_count，真实门店在 supply_invite_uses 里；这里统一回填，
    避免前端拿“示例门店”硬编码冒充绑定对象。
    """
    uses = (
        SupplyInviteUse.query.filter_by(invite_id=invite.id)
        .order_by(SupplyInviteUse.used_at.asc(), SupplyInviteUse.id.asc())
        .all()
    )
    targets: list[dict] = []
    seen: set[str] = set()
    for use in uses:
        if use.store_id or use.store_name:
            store = db.session.get(Store, use.store_id) if use.store_id else None
            name = (store.name if store else use.store_name or "").strip()
            if not name:
                continue
            code = (store.code if store else "").strip()
            key = f"store:{use.store_id or name}"
            if key in seen:
                continue
            seen.add(key)
            targets.append(
                {
                    "type": "store",
                    "id": use.store_id,
                    "name": name,
                    "code": code,
                    "label": f"{name} {code}".strip(),
                }
            )
        elif use.supplier_id or use.supplier_name:
            supplier = (
                db.session.get(SupplySupplier, use.supplier_id) if use.supplier_id else None
            )
            name = (supplier.name if supplier else use.supplier_name or "").strip()
            if not name:
                continue
            key = f"supplier:{use.supplier_id or name}"
            if key in seen:
                continue
            seen.add(key)
            targets.append(
                {
                    "type": "supplier",
                    "id": use.supplier_id,
                    "name": name,
                    "code": "",
                    "label": name,
                }
            )
    return targets


def _invite_public(invite: SupplyInvite) -> dict:
    data = invite.to_public()
    targets = _invite_targets(invite)
    if not targets and invite.code_type == "supplier" and invite.supplier:
        targets = [
            {
                "type": "supplier",
                "id": invite.supplier_id,
                "name": invite.supplier.name,
                "code": "",
                "label": invite.supplier.name,
            }
        ]
    if targets:
        first = targets[0]
        suffix = f" 等 {len(targets)} 家" if len(targets) > 1 and first["type"] == "store" else ""
        data["binding_target"] = f"{first['label']}{suffix}"
        data["binding_target_label"] = data["binding_target"]
        data["binding_target_type"] = first["type"]
        data["binding_target_id"] = first["id"]
        data["binding_target_code"] = first["code"]
        data["binding_target_state"] = "bound"
    elif invite.code_type == "store" and invite.used_count > 0:
        data["binding_target"] = "历史核销记录已归档"
        data["binding_target_label"] = data["binding_target"]
        data["binding_target_type"] = "store"
        data["binding_target_id"] = None
        data["binding_target_code"] = ""
        data["binding_target_state"] = "archived"
    else:
        data["binding_target"] = (
            "待绑定门店" if invite.code_type == "store" else "待绑定供货网络"
        )
        data["binding_target_label"] = data["binding_target"]
        data["binding_target_type"] = invite.code_type
        data["binding_target_id"] = None
        data["binding_target_code"] = ""
        data["binding_target_state"] = "unused"
    data["binding_targets"] = targets
    return data


def _invite_public_list(invites: list[SupplyInvite]) -> list[dict]:
    return [_invite_public(invite) for invite in invites]


def list_invites(
    *,
    scope: SupplyScope | None,
    code_type: str = "",
    status: str = "",
    actor: dict | None = None,
) -> dict:
    _require_admin_or_supplier(scope)
    query = SupplyInvite.query
    if scope is not None and scope.role == "supplier":
        _assert_supplier_owner(scope, actor)
        query = query.filter(SupplyInvite.supplier_id == scope.supplier.id)
    if code_type in ("store", "supplier"):
        query = query.filter(SupplyInvite.code_type == code_type)
    if status:
        query = query.filter(SupplyInvite.status == status)
    invites = query.order_by(SupplyInvite.id.desc()).all()
    items = _invite_public_list(invites)
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "store": sum(1 for item in invites if item.code_type == "store"),
            "supplier": sum(1 for item in invites if item.code_type == "supplier"),
            "active": sum(1 for item in invites if item.is_valid),
            "revoked": sum(1 for item in invites if item.status == "revoked"),
        },
    }


def _invite_or_404(invite_id: int) -> SupplyInvite:
    invite = db.session.get(SupplyInvite, invite_id)
    if invite is None:
        raise NotFoundError("邀请码不存在", details={"invite_id": invite_id})
    return invite


def create_invite(
    payload: dict,
    *,
    scope: SupplyScope | None,
    actor: dict | None = None,
) -> dict:
    _require_admin_or_supplier(scope)
    code_type = str(payload.get("code_type") or "").strip().lower()
    if code_type not in ("store", "supplier"):
        raise ValidationError("code_type 只能是 store 或 supplier")
    if scope is not None and scope.role == "supplier":
        _assert_supplier_owner(scope, actor)
        if code_type != "store":
            raise ForbiddenError("供货商 Owner 只能生成门店邀请码 ST-XXXX；SUP 码由平台或总部生成")
        supplier = scope.supplier
    else:
        supplier = _supplier_or_default(payload.get("supplier_id"))
    if supplier is None:
        raise NotFoundError("请先创建供货网络")
    single_use = bool(payload.get("single_use", False))
    max_uses = 1 if single_use else max(0, _as_int(payload.get("max_uses") or 0, "使用次数上限"))
    days = max(1, min(90, _as_int(payload.get("expires_days") or INVITE_DAYS, "有效期天数")))
    invite = SupplyInvite(
        code=_generate_invite_code(code_type),
        code_type=code_type,
        supplier_id=supplier.id,
        label=str(payload.get("label") or "")[:100],
        expires_at=utcnow() + timedelta(days=days),
        max_uses=max_uses,
        single_use=single_use,
        used_count=0,
        status="active",
        created_by_user_id=(actor or {}).get("id"),
    )
    db.session.add(invite)
    db.session.flush()
    record_audit(
        actor=actor,
        action="create_invite",
        scope=scope,
        supplier=supplier,
        object_type="invite",
        object_id=invite.id,
        object_no=invite.code,
        detail=f"生成{'门店' if code_type == 'store' else '供货商'}邀请码，{'一次性' if single_use else '多次'}，{invite.usage_label}",
        commit=False,
    )
    db.session.commit()
    return {"invite": _invite_public(invite)}


def refresh_invite(
    invite_id: int,
    *,
    scope: SupplyScope | None,
    actor: dict | None = None,
    reset: str = "both",
) -> dict:
    """重置有效期/使用余量；不换码，也不恢复已作废码。"""
    _require_admin_or_supplier(scope)
    if reset not in ("both", "expiry", "uses"):
        raise ValidationError("reset 只能是 both、expiry 或 uses")
    invite = _invite_or_404(invite_id)
    _assert_invite_manageable(scope, invite, actor)
    if invite.status == "revoked":
        raise ConflictError("已作废邀请码不能重置，请重新生成新码")
    now = utcnow()
    if reset in ("both", "expiry"):
        invite.expires_at = now + timedelta(days=INVITE_DAYS)
    # 只重置余量计数；已核销绑定关系、历史订单和审计记录均保留。
    if reset in ("both", "uses"):
        invite.used_count = 0
    invite.updated_at = now
    detail = {
        "both": "重置邀请码有效期与使用余量；保留已绑定关系与历史审计",
        "expiry": "重置邀请码有效期为 7 天；保留已绑定关系与已用次数",
        "uses": "重置邀请码使用余量；保留已绑定关系与历史审计",
    }[reset]
    record_audit(
        actor=actor,
        action="refresh_invite",
        scope=scope,
        supplier=invite.supplier,
        object_type="invite",
        object_id=invite.id,
        object_no=invite.code,
        detail=detail,
        commit=False,
    )
    db.session.commit()
    return {"invite": _invite_public(invite), "reset": reset}


def revoke_invite(
    invite_id: int,
    *,
    scope: SupplyScope | None,
    actor: dict | None = None,
) -> dict:
    _require_admin_or_supplier(scope)
    invite = _invite_or_404(invite_id)
    _assert_invite_manageable(scope, invite, actor)
    if invite.status == "revoked":
        raise ConflictError("邀请码已作废，不可重复作废；如需继续邀请请生成新码")
    invite.status = "revoked"
    invite.revoked_at = utcnow()
    invite.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="revoke_invite",
        scope=scope,
        supplier=invite.supplier,
        object_type="invite",
        object_id=invite.id,
        object_no=invite.code,
        detail="作废邀请码；旧码立即失效，已绑定门店/网络与历史审计保留",
        commit=False,
    )
    db.session.commit()
    return {"invite": _invite_public(invite)}


def _find_invite(code: str, code_type: str) -> SupplyInvite:
    normalized = str(code or "").strip().upper()
    if not normalized:
        raise ValidationError("请输入邀请码")
    invite = SupplyInvite.query.filter_by(code=normalized).first()
    if invite is None:
        raise ValidationError("邀请码不正确，请核对后重试")
    if invite.code_type != code_type:
        other = "门店" if invite.code_type == "store" else "供货商"
        raise ValidationError(f"这是{other}邀请码，不能用于当前绑定入口")
    if invite.status == "revoked":
        raise ConflictError("邀请码已作废，请联系供货商 Owner 或平台重新生成")
    if invite.is_expired:
        raise ConflictError("邀请码已过期，请联系供货商 Owner 或平台刷新")
    if invite.max_uses > 0 and invite.used_count >= invite.max_uses:
        raise ConflictError("邀请码使用次数已用完，请联系供货商 Owner 或平台刷新")
    if invite.supplier is None or invite.supplier.status != "active":
        raise ConflictError("邀请码所属供货网络已停用")
    return invite


def _consume_invite(
    invite: SupplyInvite,
    *,
    role: str,
    store: Store | None,
    supplier: SupplySupplier | None,
    actor: dict | None,
) -> None:
    invite.used_count += 1
    invite.last_used_at = utcnow()
    invite.updated_at = utcnow()
    db.session.add(
        SupplyInviteUse(
            invite_id=invite.id,
            code=invite.code,
            code_type=invite.code_type,
            role=role,
            store_id=store.id if store else None,
            store_name=store.name if store else "",
            supplier_id=supplier.id if supplier else invite.supplier_id,
            supplier_name=supplier.name if supplier else (invite.supplier.name if invite.supplier else ""),
            user_id=(actor or {}).get("id"),
            username=(actor or {}).get("display_name") or (actor or {}).get("username") or "system",
        )
    )


def _supplier_collaboration(supplier: SupplySupplier | None, stores: list[Store]) -> dict | None:
    if supplier is None:
        return None
    invite = (
        SupplyInvite.query.filter_by(
            supplier_id=supplier.id, code_type="supplier", status="active"
        )
        .order_by(SupplyInvite.id.desc())
        .first()
    )
    return {
        **supplier.to_public(stores=stores),
        "role": "supplier",
        "network_bound": True,
        "invite_code": invite.code if invite else "",
        "invite_expires_at": invite.expires_at.isoformat() + "Z" if invite and invite.expires_at else None,
        "invite_valid": bool(invite and invite.is_valid),
        "invite_status": "valid" if invite and invite.is_valid else "expired",
        "invite_status_label": invite.status_label if invite else "未配置",
        "can_manage": True,
        "is_owner": bool(supplier.owner_user_id),
        "pending_application_count": SupplyStoreApplication.query.filter_by(
            supplier_id=supplier.id, status="pending"
        ).count(),
        "permission_note": DEMO_PERMISSION_NOTE,
    }


def _latest_store_application(store_id: int) -> SupplyStoreApplication | None:
    return (
        SupplyStoreApplication.query.filter_by(store_id=store_id)
        .order_by(SupplyStoreApplication.id.desc())
        .first()
    )


def _store_collaboration(scope: SupplyScope) -> dict:
    store = scope.store
    if store is None:
        return {
            "role": "store",
            "bound": False,
            "can_join": False,
            "can_create_request": False,
            "store": None,
            "supplier": None,
            "application": None,
            "permission_note": DEMO_PERMISSION_NOTE,
        }
    supplier = store.supplier
    application = _latest_store_application(store.id)
    return {
        "role": "store",
        "bound": bool(supplier),
        "can_join": not bool(supplier),
        "can_create_request": bool(supplier),
        "invite_type": "store",
        "invite_hint": "ST 码可直接绑定；SUP 码或搜索供货商需供货商同意",
        "store": store.to_public(),
        "supplier": (
            {
                "id": supplier.id,
                "name": supplier.name,
                "contact_name": supplier.contact_name,
                "phone": supplier.phone,
                "address": supplier.address,
            }
            if supplier
            else None
        ),
        "application": application.to_public() if application else None,
        "pending_application": (
            application.to_public()
            if application and application.status == "pending"
            else None
        ),
        "permission_note": DEMO_PERMISSION_NOTE,
    }


def collaboration_payload(scope: SupplyScope) -> dict:
    """统一的协同载荷：供货商侧 supplier 有值，门店侧 store 有值。"""
    if scope.role == "admin":
        invites = SupplyInvite.query.order_by(SupplyInvite.id.desc()).limit(8).all()
        return {
            "role": "admin",
            "supplier": None,
            "store": None,
            "invites": _invite_public_list(invites),
            "networks": scope.supplier_options(),
            "permission_note": DEMO_PERMISSION_NOTE,
        }
    if scope.role == "supplier":
        return {
            "role": "supplier",
            "supplier": _supplier_collaboration(scope.supplier, scope.bound_stores),
            "store": None,
            "permission_note": DEMO_PERMISSION_NOTE,
        }
    return {
        "role": "store",
        "supplier": None,
        "store": _store_collaboration(scope),
        "permission_note": DEMO_PERMISSION_NOTE,
    }


def get_collaboration(
    *,
    scope: SupplyScope | None = None,
    role: str | None = None,
    store_id: int | None = None,
    supplier_id: int | None = None,
) -> dict:
    return collaboration_payload(
        scope or resolve_scope(role=role, store_id=store_id, supplier_id=supplier_id)
    )


CONTACT_IMMUTABLE_FIELDS = {
    "store_name",
    "supplier_name",
    "network_name",
    "store_id",
    "supplier_id",
    "role",
    "supply_role",
    "owner_user_id",
}


def _contact_text(payload: dict, key: str, label: str, max_len: int, *, required: bool) -> str:
    value = str(payload.get(key) or "").strip()
    if required and not value:
        raise ValidationError(f"请填写{label}")
    if len(value) > max_len:
        raise ValidationError(f"{label}不能超过 {max_len} 个字符")
    return value


def update_contact_profile(user, payload: dict, *, scope: SupplyScope) -> dict:
    """按当前企业角色修改联系资料；名称、ID、网络与绑定关系一律拒绝。"""
    protected = sorted(CONTACT_IMMUTABLE_FIELDS.intersection(payload.keys()))
    if protected:
        actor = actor_from_user(user)
        record_audit(
            actor=actor,
            action="update_contact",
            scope=scope,
            object_type="account",
            object_id=user.id,
            object_no=user.username,
            result="failed",
            detail=f"拒绝修改企业敏感字段：{', '.join(protected)}",
        )
        raise ValidationError(
            "门店/供货商名称、角色和绑定关系不能直接修改，请走管理员审批或重新邀请码绑定",
            details={"immutable_fields": protected},
        )

    contact_name = _contact_text(payload, "contact_name", "联系人", 40, required=True)
    phone = _contact_text(payload, "phone", "联系电话", 30, required=True)
    if not re.search(r"\d{5,}", phone):
        raise ValidationError("联系电话格式不正确")

    if scope.role == "store":
        store = scope.store
        if store is None:
            raise NotFoundError("门店不存在")
        store.manager = contact_name
        store.phone = phone
        store.business_hours = _contact_text(payload, "business_hours", "营业/收货时间", 80, required=False)
        store.receiving_note = _contact_text(
            payload, "receiving_note", "收货注意事项", 300, required=False
        )
        store.display_note = _contact_text(
            payload, "display_note", "门店展示备注", 300, required=False
        )
        store.updated_at = utcnow()
        user.display_name = contact_name
        user.phone = phone
        detail = f"更新门店联系资料：{store.name} / {contact_name} / {phone}"
    elif scope.role == "supplier":
        supplier = scope.supplier
        if supplier is None:
            raise NotFoundError("供货网络不存在")
        supplier.contact_name = contact_name
        supplier.phone = phone
        supplier.service_hours = _contact_text(
            payload, "service_hours", "配送/客服时间", 80, required=False
        )
        supplier.supply_note = _contact_text(
            payload, "supply_note", "供货备注", 300, required=False
        )
        supplier.updated_at = utcnow()
        user.display_name = contact_name
        user.phone = phone
        detail = f"更新供货网络联系资料：{supplier.name} / {contact_name} / {phone}"
    else:
        email = _contact_text(payload, "email", "通知邮箱", 120, required=False)
        if email and not re.match(r"^[^@\s]{1,64}@[^@\s]{1,120}\.[A-Za-z]{2,8}$", email):
            raise ValidationError("通知邮箱格式不正确")
        user.display_name = contact_name
        user.phone = phone
        user.email = email or None
        detail = f"更新指挥台联系资料：{contact_name} / {phone}"

    db.session.commit()
    record_audit(
        actor=actor_from_user(user),
        action="update_contact",
        scope=scope,
        object_type="account",
        object_id=user.id,
        object_no=user.username,
        detail=detail,
    )
    return {
        "session": identity_for_user(user),
        "user": user.to_public(),
        "message": "联系资料已更新",
    }


def configured_binding_approval_mode() -> str:
    """部署级默认模式；数据库为空时使用，兼容无指挥台的独立部署。"""
    mode = str(current_app.config.get("SUPPLY_BINDING_APPROVAL_MODE") or "command").strip().lower()
    return mode if mode in BINDING_APPROVAL_MODES else "command"


def effective_binding_approval_mode(supplier: SupplySupplier | None = None) -> str:
    """网络显式配置优先，否则沿用部署默认；任何非法值都退回三端模式。"""
    mode = str(getattr(supplier, "approval_mode", "") or "").strip().lower()
    if mode in BINDING_APPROVAL_MODES:
        return mode
    return configured_binding_approval_mode()


def _binding_scope_supplier(scope: SupplyScope | None) -> SupplySupplier | None:
    if scope is None:
        return None
    if scope.role == "supplier":
        return scope.supplier
    if scope.role == "store":
        return scope.supplier
    return scope.supplier


def binding_approval_context(
    scope: SupplyScope | None, user=None, *, mode: str | None = None
) -> dict:
    """统一计算当前审批角色，避免前端各页面各自推断权限。"""
    supplier = _binding_scope_supplier(scope)
    effective = mode if mode in BINDING_APPROVAL_MODES else effective_binding_approval_mode(supplier)
    is_admin = bool(scope and scope.role == "admin")
    if is_admin and mode not in BINDING_APPROVAL_MODES:
        # 指挥台展示全局模式；只有全部网络一致时才显示该模式，否则按部署默认展示。
        modes = {
            effective_binding_approval_mode(row)
            for row in SupplySupplier.query.all()
        }
        effective = modes.pop() if len(modes) == 1 else configured_binding_approval_mode()
    owner_configured = bool(supplier and supplier.owner_user_id)
    is_owner = bool(
        supplier
        and owner_configured
        and getattr(user, "id", None) == supplier.owner_user_id
    )
    can_review = is_admin or (effective == "supplier_owner" and is_owner)
    can_comment = bool(scope and scope.role == "supplier" and supplier)
    can_self_unbind = bool(
        scope
        and scope.role == "store"
        and scope.store
        and scope.store.supplier_id
        and effective == "supplier_owner"
        and not owner_configured
    )
    if is_admin:
        reviewer_label = "总部指挥台"
    elif effective == "supplier_owner":
        reviewer_label = "供货网络 Owner" if owner_configured else "门店自助（网络未配置 Owner）"
    else:
        reviewer_label = "总部指挥台"
    return {
        "approval_mode": effective,
        "approval_mode_label": BINDING_APPROVAL_MODES.get(effective, effective),
        "reviewer_label": reviewer_label,
        "owner_configured": owner_configured,
        "is_owner": is_owner,
        "can_review": can_review,
        "can_comment": can_comment,
        "can_self_unbind": can_self_unbind,
    }


def binding_blockers(store: Store | None) -> dict:
    """未完成订单与锁定批次是解绑硬约束；只统计，不清理任何历史数据。"""
    if store is None:
        return {
            "open_requests": 0,
            "open_order_count": 0,
            "locked_batches": 0,
            "locked_quantity": 0.0,
            "blocked": False,
            "message": "",
        }
    status_counts = {
        status: SupplyRequest.query.filter_by(store_id=store.id, status=status).count()
        for status in OPEN_STATUSES
    }
    open_order_count = sum(status_counts.values())
    inventory_rows = SupplyInventory.query.filter_by(store_id=store.id).all()
    locked_batches = sum(
        1 for item in inventory_rows if float(item.reserved_quantity or 0) > 0
    )
    locked_quantity = round(
        sum(max(0.0, float(item.reserved_quantity or 0)) for item in inventory_rows), 3
    )
    blocked = bool(open_order_count or locked_batches)
    return {
        "open_requests": status_counts["pending"],
        "open_order_count": open_order_count,
        "status_counts": status_counts,
        "locked_batches": locked_batches,
        "locked_quantity": locked_quantity,
        "blocked": blocked,
        "message": (
            "存在未完成订单/锁定批次，需先处理或由供货商确认"
            if blocked
            else ""
        ),
    }


def binding_network_blockers(supplier: SupplySupplier | None, stores: list[Store] | None = None) -> dict:
    rows = stores if stores is not None else (
        Store.query.filter_by(supplier_id=supplier.id).all() if supplier else []
    )
    totals = {
        "open_order_count": 0,
        "locked_batches": 0,
        "locked_quantity": 0.0,
        "blocked": False,
        "stores": [],
    }
    for store in rows:
        detail = binding_blockers(store)
        if not detail["blocked"]:
            continue
        totals["open_order_count"] += detail["open_order_count"]
        totals["locked_batches"] += detail["locked_batches"]
        totals["locked_quantity"] += detail["locked_quantity"]
        totals["stores"].append(
            {
                "store_id": store.id,
                "store_name": store.name,
                "open_order_count": detail["open_order_count"],
                "locked_batches": detail["locked_batches"],
            }
        )
    totals["locked_quantity"] = round(totals["locked_quantity"], 3)
    totals["blocked"] = bool(totals["open_order_count"] or totals["locked_batches"])
    totals["message"] = (
        "存在未完成订单/锁定批次，需先处理或由供货商确认"
        if totals["blocked"]
        else ""
    )
    return totals


def assert_binding_not_blocked(store: Store | None) -> None:
    detail = binding_blockers(store)
    if detail["blocked"]:
        raise ConflictError(detail["message"], details={"binding_blockers": detail})


def _binding_reviewer(
    item: SupplyBindingRequest, scope: SupplyScope | None, user
) -> tuple[bool, str]:
    """返回 (是否可审, 实际操作角色)；总部始终兜底，Owner 仅限本网络。"""
    if scope is not None and scope.role == "admin":
        return True, "admin"
    supplier = item.supplier
    if (
        scope is not None
        and scope.role == "supplier"
        and scope.supplier is not None
        and supplier is not None
        and scope.supplier.id == supplier.id
        and effective_binding_approval_mode(supplier) == "supplier_owner"
        and supplier.owner_user_id is not None
        and supplier.owner_user_id == getattr(user, "id", None)
    ):
        return True, "supplier_owner"
    return False, ""


def _binding_request_or_404(request_id: int) -> SupplyBindingRequest:
    item = db.session.get(SupplyBindingRequest, request_id)
    if item is None:
        raise NotFoundError("绑定申请不存在", details={"request_id": request_id})
    return item


def _binding_requests_for_scope(scope: SupplyScope | None):
    query = SupplyBindingRequest.query
    if scope is None or scope.role == "admin":
        return query
    if scope.role == "store":
        if scope.store is None:
            return query.filter(SupplyBindingRequest.id.is_(None))
        return query.filter(SupplyBindingRequest.store_id == scope.store.id)
    if scope.supplier is None:
        return query.filter(SupplyBindingRequest.id.is_(None))
    return query.filter(SupplyBindingRequest.supplier_id == scope.supplier.id)


def binding_request_summary(scope: SupplyScope | None) -> dict:
    rows = _binding_requests_for_scope(scope).all()
    counts = {key: 0 for key in BINDING_REQUEST_STATUS}
    for item in rows:
        counts[item.status] = counts.get(item.status, 0) + 1
    return {
        "total": len(rows),
        "pending": counts.get("pending", 0),
        "approved": counts.get("approved", 0),
        "rejected": counts.get("rejected", 0),
        "withdrawn": counts.get("withdrawn", 0),
        "pending_count": counts.get("pending", 0),
    }


def list_binding_requests(
    *, status: str = "", scope: SupplyScope | None = None, user=None
) -> dict:
    """按登录作用域返回解绑/调整申请；门店看本店，供货商看本网络，总部看全部。"""
    if status and status not in BINDING_REQUEST_STATUS:
        raise ValidationError("申请状态不合法")
    query = _binding_requests_for_scope(scope)
    if status:
        query = query.filter(SupplyBindingRequest.status == status)
    rows = query.order_by(SupplyBindingRequest.created_at.desc(), SupplyBindingRequest.id.desc()).limit(120).all()
    context = binding_approval_context(scope, user)
    return {
        "items": [item.to_public() for item in rows],
        "summary": binding_request_summary(scope),
        "can_review": context["can_review"],
        "can_comment": context["can_comment"],
        "can_withdraw": bool(scope and scope.role in ("store", "supplier")),
        **{
            key: context[key]
            for key in (
                "approval_mode",
                "approval_mode_label",
                "reviewer_label",
                "owner_configured",
                "is_owner",
                "can_self_unbind",
            )
        },
        "status_options": [
            {"value": key, "label": label} for key, label in BINDING_REQUEST_STATUS.items()
        ],
        "type_options": [
            {"value": key, "label": label} for key, label in BINDING_REQUEST_TYPES.items()
        ],
    }


def ensure_demo_binding_request(*, user, scope: SupplyScope) -> dict:
    """指挥台一键生成/重置一条待审批申请，保证评委可完整演示审批闭环。

    这是演示数据入口：只补一条 pending 申请，不改变门店的真实绑定，也不写正式审计，
    因此不会推高“审计累计/今日”口径；正式审批通过/驳回仍走 review_binding_request。
    """
    if scope.role != "admin":
        raise ForbiddenError("只有总部指挥台可以生成演示待审批记录")
    bound_stores = (
        Store.query.filter(Store.supplier_id.isnot(None))
        .order_by(Store.id.asc())
        .all()
    )
    if not bound_stores:
        raise ConflictError("当前没有已绑定门店，无法生成解绑审批演示")
    preferred = sorted(
        bound_stores,
        key=lambda store: (
            0 if store.name == "社区店" else 1 if store.name == "城东店" else 2,
            store.id,
        ),
    )
    for store in preferred:
        pending = SupplyBindingRequest.query.filter_by(
            store_id=store.id, requester_role="store", status="pending"
        ).first()
        if pending:
            return {
                "created": False,
                "request": pending.to_public(),
                "message": f"已有待审批申请 {pending.request_no}，可直接演示通过/驳回闭环",
            }
    store = preferred[0]
    supplier = store.supplier
    if supplier is None:
        raise ConflictError("演示门店未绑定供货网络，无法生成解绑审批")
    now = utcnow()
    item = SupplyBindingRequest(
        request_no=_next_binding_request_no(),
        requester_role="store",
        requester_user_id=None,
        requester_name=store.manager or "演示店长",
        requester_phone=store.phone or "",
        store_id=store.id,
        supplier_id=supplier.id,
        request_type="unbind",
        reason=f"演示：{store.name}申请调整供货网络，等待审批闭环",
        status="pending",
        approval_mode=effective_binding_approval_mode(supplier),
        before_binding=f"{store.name} → {supplier.name}",
        created_at=now,
        updated_at=now,
    )
    store.unbind_requested_at = now
    store.unbind_reason = item.reason
    db.session.add(item)
    db.session.commit()
    return {
        "created": True,
        "request": item.to_public(),
        "message": f"已生成待审批申请 {item.request_no}，可在通过/驳回后查看门店端与供货商端同步",
    }


def request_enterprise_unbind(user, payload: dict, *, scope: SupplyScope) -> dict:
    """提交解绑/调整申请并写审计；不直接修改绑定关系，等待总部审批。"""
    reason = str(payload.get("reason") or "").strip()[:300]
    request_type = str(payload.get("request_type") or "").strip().lower()
    now = utcnow()
    if scope.role == "store":
        store = scope.store
        if store is None:
            raise NotFoundError("门店不存在")
        if not store.supplier_id:
            raise ConflictError("当前门店尚未绑定供货网络，无需提交解绑申请")
        pending = SupplyBindingRequest.query.filter_by(
            store_id=store.id, requester_role="store", status="pending"
        ).first()
        if pending:
            raise ConflictError("本店已有待审批的申请，请先等待结果或撤回后重提")
        supplier = store.supplier
        request_type = request_type if request_type in BINDING_REQUEST_TYPES else "unbind"
        before = f"{store.name} → {supplier.name if supplier else '未绑定供货网络'}"
        approval_context = binding_approval_context(scope, user)
        if approval_context["can_self_unbind"]:
            # 双端模式下连供货商 Owner 都没有时，门店可在无未完成订单/锁定批次时
            # 直接解绑；仍写申请记录与审计，历史订单、库存、批次、审计全部保留。
            assert_binding_not_blocked(store)
            item = SupplyBindingRequest(
                request_no=_next_binding_request_no(),
                requester_role="store",
                requester_user_id=user.id,
                requester_name=store.manager or getattr(user, "display_name", "") or store.name,
                requester_phone=store.phone or getattr(user, "phone", "") or "",
                store_id=store.id,
                supplier_id=store.supplier_id,
                request_type=request_type,
                reason=reason or "门店申请调整供货网络",
                status="approved",
                approval_mode=approval_context["approval_mode"],
                review_note="当前供货网络未配置 Owner，门店在无未完成订单/锁定批次时自助解绑",
                reviewer_role="store_self_service",
                reviewer_name="门店自助",
                before_binding=before,
                after_binding=f"{store.name} → 未绑定（门店自助解绑，可使用新邀请码重新绑定）",
                created_at=now,
                reviewed_at=now,
                updated_at=now,
            )
            store.supplier_id = None
            store.supplier_bound_at = None
            store.unbind_requested_at = None
            store.unbind_reason = ""
            store.updated_at = now
            db.session.add(item)
            db.session.flush()
            record_audit(
                actor=actor_from_user(user),
                action="self_service_unbind",
                scope=scope,
                store=store,
                supplier=supplier,
                object_type="binding_request",
                object_id=item.id,
                object_no=item.request_no,
                detail=f"门店自助解绑：{before}；当前网络未配置供货商 Owner；历史订单、库存、批次与审计全部保留",
                commit=False,
            )
            db.session.commit()
            return {
                "message": "已自助解绑；原绑定、历史订单与批次均保留，可使用新的 ST 邀请码重新绑定",
                "request": item.to_public(),
                "session": identity_for_user(user),
            }
        item = SupplyBindingRequest(
            request_no=_next_binding_request_no(),
            requester_role="store",
            requester_user_id=user.id,
            requester_name=store.manager or getattr(user, "display_name", "") or store.name,
            requester_phone=store.phone or getattr(user, "phone", "") or "",
            store_id=store.id,
            supplier_id=store.supplier_id,
            request_type=request_type,
            reason=reason or "门店申请调整供货网络",
            status="pending",
            approval_mode=approval_context["approval_mode"],
            before_binding=before,
            created_at=now,
        )
        store.unbind_requested_at = now
        store.unbind_reason = item.reason
        db.session.add(item)
        db.session.flush()
        record_audit(
            actor=actor_from_user(user),
            action="request_unbind",
            scope=scope,
            store=store,
            supplier=supplier,
            object_type="binding_request",
            object_id=item.id,
            object_no=item.request_no,
            detail=f"门店提交解绑/调整申请：{before}；原因：{item.reason}",
            commit=False,
        )
        db.session.commit()
        return {
            "message": "申请已提交至总部审批；审批前绑定关系、订单、库存与审计记录均保持不变",
            "request": item.to_public(),
            "session": identity_for_user(user),
        }
    if scope.role == "supplier":
        supplier = scope.supplier
        if supplier is None:
            raise NotFoundError("供货网络不存在")
        pending = SupplyBindingRequest.query.filter_by(
            supplier_id=supplier.id, requester_role="supplier", status="pending"
        ).first()
        if pending:
            raise ConflictError("本供货网络已有待审批的申请，请先等待结果或撤回后重提")
        request_type = request_type if request_type in BINDING_REQUEST_TYPES else "adjust"
        before = f"{supplier.name} · 供货网络绑定关系"
        approval_context = binding_approval_context(scope, user)
        if approval_context["approval_mode"] == "supplier_owner" and not approval_context["owner_configured"]:
            raise ConflictError(
                "当前供货网络未配置 Owner，无法提交需 Owner 终审的调整申请；请联系总部处理"
            )
        item = SupplyBindingRequest(
            request_no=_next_binding_request_no(),
            requester_role="supplier",
            requester_user_id=user.id,
            requester_name=supplier.contact_name or getattr(user, "display_name", "") or supplier.name,
            requester_phone=supplier.phone or getattr(user, "phone", "") or "",
            supplier_id=supplier.id,
            request_type=request_type,
            reason=reason or "供货商申请调整绑定关系",
            status="pending",
            approval_mode=approval_context["approval_mode"],
            before_binding=before,
            created_at=now,
        )
        supplier.unbind_requested_at = now
        supplier.unbind_reason = item.reason
        db.session.add(item)
        db.session.flush()
        record_audit(
            actor=actor_from_user(user),
            action="request_unbind",
            scope=scope,
            supplier=supplier,
            object_type="binding_request",
            object_id=item.id,
            object_no=item.request_no,
            detail=f"供货商提交调整绑定申请：{before}；原因：{item.reason}",
            commit=False,
        )
        db.session.commit()
        return {
            "message": "申请已提交至总部审批；审批前供货网络与门店绑定关系保持不变",
            "request": item.to_public(),
            "session": identity_for_user(user),
        }
    raise ForbiddenError("指挥台账号无需提交解绑申请")


def withdraw_binding_request(
    request_id: int, *, user, scope: SupplyScope
) -> dict:
    """申请人撤回待审批申请；已审批结果不可撤回，历史记录保留。"""
    if scope.role not in ("store", "supplier"):
        raise ForbiddenError("只有门店或供货商申请人可以撤回申请")
    item = _binding_request_or_404(request_id)
    if item.requester_user_id != getattr(user, "id", None):
        raise ForbiddenError("只能撤回本账号提交的申请")
    if item.status != "pending":
        raise ConflictError("仅待审批申请可以撤回")
    item.status = "withdrawn"
    item.review_note = "申请人主动撤回"
    item.reviewed_at = utcnow()
    item.reviewer_name = getattr(user, "display_name", "") or getattr(user, "username", "")
    item.after_binding = item.before_binding or "保持原绑定关系"
    if item.requester_role == "store" and item.store:
        item.store.unbind_requested_at = None
        item.store.unbind_reason = ""
    if item.requester_role == "supplier" and item.supplier:
        item.supplier.unbind_requested_at = None
        item.supplier.unbind_reason = ""
    record_audit(
        actor=actor_from_user(user),
        action="withdraw_unbind_request",
        scope=scope,
        store=item.store,
        supplier=item.supplier,
        object_type="binding_request",
        object_id=item.id,
        object_no=item.request_no,
        detail=f"撤回解绑/调整申请：{item.before_binding}；绑定关系保持不变",
        commit=False,
    )
    db.session.commit()
    return {
        "message": "申请已撤回，绑定关系保持不变；可修改原因后重新提交",
        "request": item.to_public(),
        "summary": binding_request_summary(scope),
    }


def review_binding_request(
    request_id: int,
    decision: str,
    *,
    note: str = "",
    user,
    scope: SupplyScope,
) -> dict:
    """总部或供货商 Owner 审批解绑/调整申请；通过门店申请时才真正清除绑定。"""
    decision = str(decision or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValidationError("审批结果只能是通过或驳回")
    item = _binding_request_or_404(request_id)
    can_review, reviewer_role = _binding_reviewer(item, scope, user)
    if not can_review:
        raise ForbiddenError(
            "当前审批模式下只有总部指挥台或本供货网络 Owner 可以审批绑定申请"
        )
    if item.status != "pending":
        raise ConflictError("该申请已处理，不能重复审批")
    note = str(note or "").strip()[:300]
    if decision == "reject" and not note:
        raise ValidationError("驳回必须填写原因")
    before = item.before_binding or "原绑定关系"
    after = before
    reviewer_label = BINDING_REVIEW_ROLES.get(reviewer_role, "审批人")
    action = "approve_unbind_request" if decision == "approve" else "reject_unbind_request"
    if decision == "approve" and item.requester_role == "store":
        store = item.store
        if store is None:
            raise NotFoundError("申请关联门店不存在")
        if store.supplier_id != item.supplier_id:
            raise ConflictError("门店当前绑定关系已变化，请驳回后重新提交申请")
        assert_binding_not_blocked(store)
        after = f"{store.name} → 未绑定（{reviewer_label}审批通过，可使用新邀请码重新绑定）"
        store.supplier_id = None
        store.supplier_bound_at = None
        store.unbind_requested_at = None
        store.unbind_reason = ""
        store.updated_at = utcnow()
    elif decision == "approve" and item.requester_role == "supplier":
        # 供货网络自身没有“直接解绑所有门店”的语义；通过只记录受理，
        # 具体门店关系由总部/网络 Owner 重新分配，避免误伤历史订单。
        blockers = binding_network_blockers(item.supplier)
        if blockers["blocked"]:
            raise ConflictError(blockers["message"], details={"binding_blockers": blockers})
        after = f"{item.supplier.name if item.supplier else '供货网络'} · 等待重新分配绑定关系"
        if item.supplier:
            item.supplier.unbind_requested_at = None
            item.supplier.unbind_reason = ""
    else:
        if item.store:
            item.store.unbind_requested_at = None
            item.store.unbind_reason = ""
        if item.supplier:
            item.supplier.unbind_requested_at = None
            item.supplier.unbind_reason = ""
        after = f"{before}（申请驳回，保持原绑定关系）"
    item.status = "approved" if decision == "approve" else "rejected"
    item.review_note = note or (
        f"{reviewer_label}已通过解绑/调整申请"
        if decision == "approve"
        else f"{reviewer_label}驳回申请"
    )
    item.reviewed_by_user_id = getattr(user, "id", None)
    item.reviewer_name = getattr(user, "display_name", "") or getattr(user, "username", "")
    item.reviewer_role = reviewer_role
    item.reviewed_at = utcnow()
    item.after_binding = after
    record_audit(
        actor=actor_from_user(user),
        action=action,
        scope=scope,
        store=item.store,
        supplier=item.supplier,
        object_type="binding_request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"{reviewer_label}{'通过' if decision == 'approve' else '驳回'}绑定申请："
            f"{before} → {after}；审批备注：{item.review_note}"
        ),
        commit=False,
    )
    db.session.commit()
    if decision == "approve" and item.requester_role == "store":
        message = "申请已通过，门店绑定已解除"
    elif decision == "approve":
        message = "申请已通过，将继续处理重新分配"
    else:
        message = "申请已驳回，申请人可修改原因后重新提交"
    return {
        "message": message,
        "request": item.to_public(),
        "summary": binding_request_summary(scope),
    }


def comment_binding_request(
    request_id: int, *, note: str, user, scope: SupplyScope
) -> dict:
    """供货商对绑定申请提交处理意见/异议备注；不改变状态与审批结果。"""
    if scope is None or scope.role != "supplier" or scope.supplier is None:
        raise ForbiddenError("只有供货商端可以提交绑定申请处理意见")
    item = _binding_request_or_404(request_id)
    if item.supplier_id != scope.supplier.id:
        raise ForbiddenError("只能对本供货网络的申请提交处理意见")
    if item.status != "pending":
        raise ConflictError("该申请已处理，不能再提交处理意见")
    text = str(note or "").strip()
    if not text:
        raise ValidationError("请填写处理意见/异议备注")
    item.supplier_note = text[:300]
    item.supplier_noted_by_user_id = getattr(user, "id", None)
    item.supplier_noted_by_name = (
        getattr(user, "display_name", "") or getattr(user, "username", "")
    )
    item.supplier_noted_at = utcnow()
    item.updated_at = utcnow()
    record_audit(
        actor=actor_from_user(user),
        action="comment_binding_request",
        scope=scope,
        store=item.store,
        supplier=item.supplier,
        object_type="binding_request",
        object_id=item.id,
        object_no=item.request_no,
        detail=f"供货商提交处理意见，不改变审批状态：{item.supplier_note}",
        commit=False,
    )
    db.session.commit()
    return {
        "message": "处理意见已记录，审批状态不变",
        "request": item.to_public(),
        "summary": binding_request_summary(scope),
    }


def set_binding_approval_mode(
    mode: str, *, user, scope: SupplyScope
) -> dict:
    """指挥台切换三端/双端审批模式；同时同步尚未处理的申请，避免入口错位。"""
    _require_role(scope, "admin")
    normalized = str(mode or "").strip().lower()
    if normalized not in BINDING_APPROVAL_MODES:
        raise ValidationError("审批模式只能是 command 或 supplier_owner")
    suppliers = SupplySupplier.query.all()
    for supplier in suppliers:
        supplier.approval_mode = normalized
        supplier.updated_at = utcnow()
    pending_requests = SupplyBindingRequest.query.filter_by(status="pending").all()
    for item in pending_requests:
        item.approval_mode = normalized
        item.updated_at = utcnow()
    record_audit(
        actor=actor_from_user(user),
        action="update_binding_approval_mode",
        scope=scope,
        object_type="binding_approval_mode",
        object_no=normalized,
        detail=(
            f"切换绑定申请审批模式为「{BINDING_APPROVAL_MODES[normalized]}」；"
            f"同步 {len(pending_requests)} 条待审批申请，历史绑定与订单不变"
        ),
        commit=False,
    )
    db.session.commit()
    return {
        "message": (
            "已切换为三端模式：供货商只读，总部指挥台终审"
            if normalized == "command"
            else "已切换为双端模式：本网络 Owner 可终审，无 Owner 时门店按规则自助解绑"
        ),
        "approval_mode": normalized,
        "approval_mode_label": BINDING_APPROVAL_MODES[normalized],
        "pending_count": len(pending_requests),
    }


def list_unbound_accounts() -> list[dict]:
    """指挥台可选择尚未绑定企业的普通账号进行分配。"""
    users = (
        User.query.filter(
            User.role == "user",
            User.supply_role.is_(None),
            # 只展示企业版注册后尚未分配身份的真实账号；家庭端账号与演示账号
            # 不属于企业待分配池，否则会把“0 个待分配”显示成大量家庭账号。
            User.enterprise_portal.isnot(None),
            User.is_demo.is_(False),
        )
        .order_by(User.created_at.desc())
        .limit(100)
        .all()
    )
    accounts: list[dict] = []
    for user in users:
        public = user.to_public()
        phone = str(getattr(user, "phone", "") or "")
        public["phone_tail"] = phone[-4:] if len(phone) >= 4 else phone
        public["source"] = (
            "企业版注册待分配"
            if getattr(user, "enterprise_portal", None)
            else "家庭端注册账号"
        )
        accounts.append(public)
    return accounts


def assign_enterprise_identity(
    *,
    username: str,
    target_type: str,
    target_id: int,
    actor: dict | None = None,
) -> dict:
    """指挥台显式分配门店/供货网络；这是“等待分配”落地入口，写审计。"""
    user = User.query.filter_by(username=str(username or "").strip()).first()
    if user is None:
        raise NotFoundError("待分配的账号不存在")
    if user.role == "admin":
        raise ForbiddenError("管理员账号不能分配为企业门店/供货商")
    if user.supply_role or user.store_id or user.supplier_id:
        raise ConflictError("该账号已完成企业绑定，请先由指挥台解绑后再分配")
    if target_type not in ("store", "supplier"):
        raise ValidationError("target_type 只能是 store 或 supplier")

    bound_store: Store | None = None
    bound_supplier: SupplySupplier | None = None
    if target_type == "store":
        bound_store = db.session.get(Store, int(target_id))
        if bound_store is None:
            raise NotFoundError("门店不存在")
        user.supply_role = "store"
        user.store_id = bound_store.id
        user.supplier_id = None
        user.enterprise_portal = "store"
    else:
        bound_supplier = db.session.get(SupplySupplier, int(target_id))
        if bound_supplier is None:
            raise NotFoundError("供货网络不存在")
        if bound_supplier.status != "active":
            raise ConflictError("供货网络已停用，不能分配账号")
        # 已有 Owner 时仅作为协同成员加入，不抢占 Owner 身份。
        if bound_supplier.owner_user_id is None:
            bound_supplier.owner_user_id = user.id
        user.supply_role = "supplier"
        user.supplier_id = bound_supplier.id
        user.store_id = None
        user.enterprise_portal = "supplier"

    record_audit(
        actor=actor or {},
        action="assign_enterprise",
        role="admin",
        store=bound_store,
        supplier=bound_supplier,
        object_type="account",
        object_id=user.id,
        object_no=user.username,
        detail=(
            f"指挥台将账号「{user.username}」分配到"
            f"{'门店「' + bound_store.name + '」' if bound_store else '供货网络「' + bound_supplier.name + '」'}"
        ),
        commit=False,
    )
    db.session.commit()
    return {"user": user.to_public(), "session": identity_for_user(user)}


def join_collaboration(
    *,
    store_id: int,
    invite_code: str,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "store")
    store = _store_or_404(store_id)
    if scope is not None and scope.store and store.id != scope.store.id:
        raise ForbiddenError("门店账号只能绑定本店")
    invite = _find_invite(invite_code, "store")
    supplier = invite.supplier
    if store.supplier_id and store.supplier_id != supplier.id:
        raise ConflictError(
            f"门店已绑定「{store.supplier.name if store.supplier else '其他供货商'}」，请先由供货商或指挥台解除绑定"
        )
    already_bound = store.supplier_id == supplier.id
    if not already_bound:
        store.supplier_id = supplier.id
        store.supplier_bound_at = utcnow()
        store.updated_at = utcnow()
        _consume_invite(invite, role="store", store=store, supplier=supplier, actor=actor)
    record_audit(
        actor=actor,
        action="join_store",
        scope=scope,
        role="store",
        store=store,
        supplier=supplier,
        object_type="invite",
        object_id=invite.id,
        object_no=invite.code,
        detail=f"门店使用门店邀请码绑定供货网络「{supplier.name}」" if not already_bound else "门店已绑定同一供货网络",
        commit=False,
    )
    db.session.commit()
    refreshed = resolve_scope(role="store", store_id=store.id, supplier_id=supplier.id)
    return {
        "already_bound": already_bound,
        "invite": _invite_public(invite),
        "collaboration": collaboration_payload(refreshed),
        "message": "已加入企业协同" if not already_bound else "门店已在该供货商的协同范围内",
    }


def join_supplier_network(
    *,
    invite_code: str,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "supplier")
    invite = _find_invite(invite_code, "supplier")
    supplier = invite.supplier
    if supplier is None:
        raise ConflictError("邀请码所属供货网络不存在")
    if scope is not None and scope.supplier and scope.supplier.id != supplier.id:
        raise ForbiddenError("供货商账号只能绑定自身账号所属的供货网络")
    already = (
        SupplyInviteUse.query.filter_by(
            invite_id=invite.id, supplier_id=supplier.id
        ).first()
        is not None
    )
    if not already:
        _consume_invite(invite, role="supplier", store=None, supplier=supplier, actor=actor)
        record_audit(
            actor=actor,
            action="join_supplier",
            scope=scope,
            role="supplier",
            supplier=supplier,
            object_type="invite",
            object_id=invite.id,
            object_no=invite.code,
            detail=f"供货商使用供货商邀请码绑定供货网络「{supplier.name}」",
            commit=False,
        )
        db.session.commit()
    refreshed = SupplyScope(
        role="supplier",
        supplier=supplier,
        bound_stores=Store.query.filter_by(supplier_id=supplier.id).order_by(Store.id.asc()).all(),
    )
    return {
        "already_bound": already,
        "invite": _invite_public(invite),
        "supplier_id": supplier.id,
        "collaboration": collaboration_payload(refreshed),
        "message": "已绑定供货网络" if not already else "已在该供货网络内",
    }


def search_suppliers(keyword: str, *, scope: SupplyScope | None) -> list[dict]:
    """门店搜索可申请的供货网络；只返回公开联络信息，不泄露库存与订单。"""
    _require_role(scope, "store")
    text = str(keyword or "").strip()
    query = SupplySupplier.query.filter(SupplySupplier.status == "active")
    if text:
        like = f"%{text}%"
        query = query.filter(
            or_(
                SupplySupplier.name.ilike(like),
                SupplySupplier.contact_name.ilike(like),
                SupplySupplier.address.ilike(like),
            )
        )
    suppliers = query.order_by(SupplySupplier.id.asc()).limit(30).all()
    return [
        {
            "id": supplier.id,
            "name": supplier.name,
            "contact_name": supplier.contact_name,
            "phone": supplier.phone,
            "address": supplier.address,
            "status": supplier.status,
            "bound_store_count": Store.query.filter_by(supplier_id=supplier.id).count(),
        }
        for supplier in suppliers
    ]


def apply_store_binding(
    payload: dict,
    *,
    scope: SupplyScope | None,
    actor: dict | None = None,
) -> dict:
    """门店用 SUP 码或搜索到的网络提交申请，等待供货商 Owner 审批。"""
    _require_role(scope, "store")
    store = scope.store if scope else None
    if store is None:
        raise ForbiddenError("当前账号没有可申请的门店")
    if store.supplier_id:
        raise ConflictError("本店已绑定供货网络，如需更换请先由供货商解除绑定")

    invite = None
    raw_code = str(payload.get("invite_code") or "").strip()
    raw_supplier_id = payload.get("supplier_id")
    supplier = None
    if raw_code:
        invite = _find_invite(raw_code, "supplier")
        supplier = invite.supplier
        if raw_supplier_id is not None and int(raw_supplier_id) != supplier.id:
            raise ValidationError("SUP 邀请码与所选供货商不一致")
    elif raw_supplier_id is not None:
        supplier = db.session.get(SupplySupplier, _as_int(raw_supplier_id, "供货商"))
        if supplier is None or supplier.status != "active":
            raise NotFoundError("供货网络不存在或已停用")
    else:
        raise ValidationError("请输入 SUP 邀请码，或选择一个供货网络")

    pending = SupplyStoreApplication.query.filter_by(
        store_id=store.id, status="pending"
    ).first()
    if pending:
        if pending.supplier_id == supplier.id:
            return {
                "already_pending": True,
                "application": pending.to_public(),
                "collaboration": collaboration_payload(scope),
                "message": "已提交过该供货网络的申请，请等待对方确认",
            }
        raise ConflictError(
            f"本店已有待「{pending.supplier.name if pending.supplier else '其他供货商'}」确认的申请，请先撤销"
        )

    application = SupplyStoreApplication(
        store_id=store.id,
        supplier_id=supplier.id,
        invite_id=invite.id if invite else None,
        status="pending",
        message=str(payload.get("message") or "").strip()[:300],
        applied_by_user_id=(actor or {}).get("id"),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.session.add(application)
    db.session.flush()
    record_audit(
        actor=actor,
        action="apply_store_binding",
        scope=scope,
        store=store,
        supplier=supplier,
        object_type="store_application",
        object_id=application.id,
        object_no=store.code,
        detail=(
            f"门店「{store.name}」申请加入供货网络「{supplier.name}」"
            + (f"，使用 {invite.code}" if invite else "，通过搜索供货商提交")
        ),
        commit=False,
    )
    db.session.commit()
    return {
        "already_pending": False,
        "application": application.to_public(),
        "collaboration": collaboration_payload(scope),
        "message": "绑定申请已提交，等待供货商确认",
    }


def cancel_store_application(
    *,
    scope: SupplyScope | None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "store")
    store = scope.store if scope else None
    if store is None:
        raise ForbiddenError("当前账号没有可操作的门店")
    application = SupplyStoreApplication.query.filter_by(
        store_id=store.id, status="pending"
    ).first()
    if application is None:
        raise NotFoundError("当前没有待确认的绑定申请")
    application.status = "cancelled"
    application.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="cancel_store_binding",
        scope=scope,
        store=store,
        supplier=application.supplier,
        object_type="store_application",
        object_id=application.id,
        object_no=store.code,
        detail=f"门店「{store.name}」撤销加入「{application.supplier.name if application.supplier else '供货网络'}」的申请",
        commit=False,
    )
    db.session.commit()
    return {
        "application": application.to_public(),
        "collaboration": collaboration_payload(scope),
        "message": "绑定申请已撤销",
    }


def list_store_applications(
    *,
    scope: SupplyScope | None,
    status: str = "pending",
    actor: dict | None = None,
) -> dict:
    _require_admin_or_supplier(scope)
    query = SupplyStoreApplication.query
    if scope is not None and scope.role == "supplier":
        _assert_supplier_owner(scope, actor)
        query = query.filter(SupplyStoreApplication.supplier_id == scope.supplier.id)
    normalized = str(status or "pending").strip().lower()
    if normalized not in ("all", "pending", "approved", "rejected", "cancelled"):
        raise ValidationError("status 只能是 all、pending、approved、rejected 或 cancelled")
    if normalized != "all":
        query = query.filter(SupplyStoreApplication.status == normalized)
    items = query.order_by(SupplyStoreApplication.id.desc()).all()
    pending_count = SupplyStoreApplication.query.filter_by(
        supplier_id=scope.supplier.id, status="pending"
    ).count() if scope is not None and scope.role == "supplier" and scope.supplier else (
        SupplyStoreApplication.query.filter_by(status="pending").count()
        if scope is not None and scope.role == "admin"
        else 0
    )
    return {
        "items": [item.to_public() for item in items],
        "pending_count": pending_count,
        "summary": {
            "total": len(items),
            "pending": sum(1 for item in items if item.status == "pending"),
            "approved": sum(1 for item in items if item.status == "approved"),
            "rejected": sum(1 for item in items if item.status == "rejected"),
        },
    }


def review_store_application(
    application_id: int,
    *,
    approve: bool,
    scope: SupplyScope | None,
    actor: dict | None = None,
    review_note: str = "",
) -> dict:
    """供货商 Owner 审批门店申请；同意后才写绑定并核销 SUP 码（如有）。"""
    _require_admin_or_supplier(scope)
    application = db.session.get(SupplyStoreApplication, application_id)
    if application is None:
        raise NotFoundError("绑定申请不存在", details={"application_id": application_id})
    supplier = application.supplier
    store = application.store
    if supplier is None or store is None:
        raise ConflictError("申请关联的门店或供货网络已失效")
    if scope is not None and scope.role == "supplier":
        _assert_supplier_owner(scope, actor, supplier)
        if scope.supplier is None or scope.supplier.id != supplier.id:
            raise ForbiddenError("只能审批自己供货网络的申请")
    if application.status != "pending":
        raise ConflictError(f"该申请已处理（{application.status_label}），不能重复审批")

    if approve:
        if store.supplier_id and store.supplier_id != supplier.id:
            raise ConflictError(
                f"门店已绑定「{store.supplier.name if store.supplier else '其他供货商'}」，不能重复绑定"
            )
        already_bound = store.supplier_id == supplier.id
        if application.invite_id:
            invite = db.session.get(SupplyInvite, application.invite_id)
            if invite is None or invite.supplier_id != supplier.id:
                raise ConflictError("申请关联的 SUP 邀请码已失效，请让门店改用搜索申请")
            invite = _find_invite(invite.code, "supplier")
            if not already_bound:
                _consume_invite(
                    invite,
                    role="store",
                    store=store,
                    supplier=supplier,
                    actor=actor,
                )
        if not already_bound:
            store.supplier_id = supplier.id
            store.supplier_bound_at = utcnow()
            store.updated_at = utcnow()
        application.status = "approved"
        detail = f"供货商「{supplier.name}」同意门店「{store.name}」加入网络"
    else:
        application.status = "rejected"
        detail = f"供货商「{supplier.name}」拒绝门店「{store.name}」的加入申请"

    application.review_note = str(review_note or "").strip()[:300]
    application.reviewed_by_user_id = (actor or {}).get("id")
    application.reviewed_at = utcnow()
    application.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="approve_store_binding" if approve else "reject_store_binding",
        scope=scope,
        role="supplier" if scope is None or scope.role == "supplier" else "admin",
        store=store,
        supplier=supplier,
        object_type="store_application",
        object_id=application.id,
        object_no=store.code,
        detail=detail + (f"；备注：{application.review_note}" if application.review_note else ""),
        commit=False,
    )
    db.session.commit()
    if scope is not None and scope.role == "supplier" and scope.supplier:
        refreshed = resolve_scope(role="supplier", supplier_id=scope.supplier.id)
    else:
        refreshed = resolve_scope(role="admin")
    return {
        "application": application.to_public(),
        "collaboration": collaboration_payload(refreshed),
        "message": "已同意门店绑定" if approve else "已拒绝门店绑定",
    }


def unbind_store(
    store_id: int,
    scope: SupplyScope | None,
    *,
    actor: dict | None = None,
) -> dict:
    if scope is None or scope.role != "admin":
        raise ForbiddenError("门店/供货商不能单方面解绑；请提交审批，仅指挥台管理员可强制解绑")
    store = _store_or_404(store_id)
    old_supplier = store.supplier
    # 总部强制解绑保留处理未完成单的能力：不再用未完成订单/锁定批次阻断，
    # 而是把未完成单标记为“待重新分配”，原供货网络仍可继续处理。
    open_requests = SupplyRequest.query.filter(
        SupplyRequest.store_id == store.id,
        SupplyRequest.status.in_(OPEN_STATUSES),
    ).all()
    for request in open_requests:
        request.reassign_required = True
        request.updated_at = utcnow()
    store.supplier_id = None
    store.supplier_bound_at = None
    store.unbind_requested_at = None
    store.unbind_reason = ""
    store.updated_at = utcnow()
    # 强制解绑后，本店待审批申请视为已处理，避免门店端继续显示“待审批”死链。
    pending_requests = SupplyBindingRequest.query.filter_by(
        store_id=store.id, status="pending"
    ).all()
    for request in pending_requests:
        request.status = "approved"
        request.review_note = "总部执行强制解绑，申请一并办结"
        request.reviewed_by_user_id = (actor or {}).get("id")
        request.reviewer_name = (actor or {}).get("display_name", "")
        request.reviewer_role = "admin"
        request.reviewed_at = utcnow()
        request.after_binding = f"{store.name} → 未绑定（总部强制解绑）"
        request.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="force_unbind",
        scope=scope,
        role="admin",
        store=store,
        supplier=old_supplier,
        object_type="store",
        object_id=store.id,
        object_no=store.code,
        detail=(
            f"总部强制解除门店「{store.name}」与供货网络「{old_supplier.name if old_supplier else '—'}」的绑定；"
            f"历史订单、库存、批次与审计全部保留；{len(open_requests)} 条未完成单转待重新分配；"
            f"同时办结 {len(pending_requests)} 条待审批申请"
        ),
        commit=False,
    )
    db.session.commit()
    if scope is not None and scope.role == "supplier" and scope.supplier:
        refreshed = resolve_scope(role="supplier", supplier_id=scope.supplier.id)
    else:
        refreshed = resolve_scope(role="admin")
    return collaboration_payload(refreshed)


def _parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ValidationError("日期格式应为 YYYY-MM-DD")


def list_audit_logs(
    *,
    scope: SupplyScope | None,
    role: str = "",
    scope_type: str = "",
    store_id: int | None = None,
    action: str = "",
    result: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    keyword: str = "",
    page: int = 1,
    per_page: int = 20,
) -> dict:
    if scope is None or scope.role not in ("admin", "supplier"):
        raise ForbiddenError("当前账号角色无权查看审计日志")
    query = SupplyAuditLog.query
    if scope.role == "supplier":
        # 供货商只能读本网络日志；门店级订单日志同时带 supplier_id，仍归本网络可见。
        if scope.supplier is None:
            raise ForbiddenError("当前账号尚未绑定供货网络")
        query = query.filter(SupplyAuditLog.supplier_id == scope.supplier.id)
        role = ""
        scope_type = ""
        store_id = None
    else:
        if role:
            query = query.filter(SupplyAuditLog.role == role)
        if scope_type == "global":
            query = query.filter(
                SupplyAuditLog.store_id.is_(None),
                SupplyAuditLog.supplier_id.is_(None),
            )
        elif scope_type == "store":
            query = query.filter(SupplyAuditLog.store_id.isnot(None))
        elif scope_type == "supplier":
            # 网络级操作不绑定具体门店；门店绑定记录归入门店范围，避免双重计数。
            query = query.filter(
                SupplyAuditLog.supplier_id.isnot(None),
                SupplyAuditLog.store_id.is_(None),
            )
        if store_id:
            query = query.filter(SupplyAuditLog.store_id == store_id)
    if action:
        query = query.filter(SupplyAuditLog.action == action)
    if result:
        query = query.filter(SupplyAuditLog.result == result)
    start = _parse_day(date_from)
    end = _parse_day(date_to)
    if start:
        query = query.filter(SupplyAuditLog.created_at >= _utc_naive_for_local_day(start))
    if end:
        query = query.filter(
            SupplyAuditLog.created_at < _utc_naive_for_local_day(end, next_day=True)
        )
    if keyword:
        like = f"%{str(keyword).strip()}%"
        query = query.filter(
            or_(
                SupplyAuditLog.username.like(like),
                SupplyAuditLog.object_no.like(like),
                SupplyAuditLog.store_name.like(like),
                SupplyAuditLog.supplier_name.like(like),
                SupplyAuditLog.detail.like(like),
            )
        )
    page = max(1, page)
    per_page = max(1, min(100, per_page))
    total = query.count()
    items = (
        query.order_by(SupplyAuditLog.created_at.desc(), SupplyAuditLog.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )
    action_counts = {
        action_key: query.filter(SupplyAuditLog.action == action_key).count()
        for action_key in ("login", "join_store", "join_supplier", "accept_request", "ship_request", "receive_request", "revoke_invite")
    }
    return {
        "items": [item.to_public() for item in items],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": math.ceil(total / per_page) if total else 0,
        "action_counts": action_counts,
        "actions": AUDIT_ACTIONS,
        "summary": _audit_summary(
            supplier_id=scope.supplier.id if scope.role == "supplier" and scope.supplier else None
        ),
    }


def _find_inventory(store_id: int, ingredient_name: str) -> SupplyInventory | None:
    # 临期优先：先按有效期升序，再按可供量降序；没有登记效期的批次排最后。
    return (
        SupplyInventory.query.filter_by(store_id=store_id, ingredient_name=ingredient_name)
        .order_by(
            SupplyInventory.expiry_at.is_(None),
            SupplyInventory.expiry_at.asc(),
            SupplyInventory.available_quantity.desc(),
        )
        .first()
    )


def _find_inventory_any_store(
    ingredient_name: str, store_ids: list[int] | None = None
) -> SupplyInventory | None:
    sql = SupplyInventory.query.filter_by(ingredient_name=ingredient_name)
    if store_ids:
        sql = sql.filter(SupplyInventory.store_id.in_(store_ids))
    return (
        sql.order_by(
            SupplyInventory.expiry_at.is_(None),
            SupplyInventory.expiry_at.asc(),
            SupplyInventory.available_quantity.desc(),
        )
        .first()
    )


def _stock_for(
    store_id: int,
    ingredient_name: str,
    category: str,
    quantity: float,
    standard_qty: float,
) -> tuple[str, str, SupplyInventory | None]:
    """库存始终按 kg 标准量比较，避免“2条”直接和 kg 库存相减。"""
    inventory = _find_inventory(store_id, ingredient_name)
    if not inventory or inventory.available_quantity <= 0:
        available = inventory.available_quantity if inventory else 0
        available_kg = inventory_standard_quantity(
            ingredient_name, category, available, inventory.unit if inventory else "kg"
        )
        return (
            "shortage",
            f"当前可配 {available_kg:g}kg，低于标准要货量 {standard_qty:g}kg",
            inventory,
        )
    available_kg = inventory_standard_quantity(
        ingredient_name, category, inventory.available_quantity, inventory.unit
    )
    if available_kg < standard_qty:
        return (
            "shortage",
            f"当前可配 {available_kg:g}kg，缺口 {standard_qty - available_kg:g}kg"
            f"（采购量 {quantity:g}）",
            inventory,
        )
    min_stock_kg = inventory_standard_quantity(
        ingredient_name, category, inventory.min_stock, inventory.unit
    )
    if available_kg <= min_stock_kg:
        return "low", "配货后可能低于安全库存", inventory
    return "sufficient", "", inventory


def _store_stats(stores: list[Store], requests: list[SupplyRequest]) -> dict[int, dict]:
    today = _local_today()
    stats = {
        store.id: {"open_requests": 0, "urgent_requests": 0, "received_today": 0}
        for store in stores
    }
    for item in requests:
        bucket = stats.setdefault(
            item.store_id, {"open_requests": 0, "urgent_requests": 0, "received_today": 0}
        )
        if item.status in OPEN_STATUSES:
            bucket["open_requests"] += 1
            if item.urgency == "urgent":
                bucket["urgent_requests"] += 1
        if item.status == "received" and _local_date(item.received_at) == today:
            bucket["received_today"] += 1
    return stats


def _delta(current: float, previous: float, suffix: str = "") -> dict:
    change = round(current - previous, 1)
    return {
        "value": change,
        "display": f"{'+' if change > 0 else ''}{change:g}{suffix}",
        "direction": "up" if change > 0 else "down" if change < 0 else "flat",
    }


def _metrics(stores: list[Store], inventory: list[SupplyInventory], requests: list[SupplyRequest]) -> dict:
    status_counts = {key: 0 for key in REQUEST_STATUS}
    for item in requests:
        status_counts[item.status] = status_counts.get(item.status, 0) + 1
    open_requests = [item for item in requests if item.status in OPEN_STATUSES]
    urgent_open = [item for item in open_requests if item.urgency == "urgent"]
    shortage_open = [
        item for item in open_requests if item.stock_status == "shortage" or item.substitute_name
    ]
    inventory_alerts = [item for item in inventory if item.stock_status in {"low", "shortage"}]
    received = status_counts.get("received", 0)
    today = _local_today()
    yesterday = today - timedelta(days=1)
    today_requests = sum(
        1 for item in requests if _local_date(item.created_at) == today
    )
    yesterday_requests = sum(
        1 for item in requests if _local_date(item.created_at) == yesterday
    )
    today_received = sum(
        1
        for item in requests
        if item.status == "received" and _local_date(item.received_at) == today
    )
    yesterday_received = sum(
        1
        for item in requests
        if item.status == "received" and _local_date(item.received_at) == yesterday
    )
    today_shortage = sum(
        1
        for item in requests
        if _local_date(item.created_at) == today
        and (item.stock_status == "shortage" or item.substitute_name)
    )
    yesterday_shortage = sum(
        1
        for item in requests
        if _local_date(item.created_at) == yesterday
        and (item.stock_status == "shortage" or item.substitute_name)
    )
    fulfillment_rate = round(received / len(requests) * 100, 1) if requests else 0
    prior = [
        item for item in requests if _local_date(item.created_at) and _local_date(item.created_at) < today
    ]
    # 昨日累计口径：只统计昨天结束前已签收的旧需求，避免把今天签收算进昨日。
    # 分母沿用当前全部需求池（8 单），保证“已签收 2 / 累计 8 = 25%”在今日/昨日展示一致。
    prior_received = sum(
        1
        for item in prior
        if item.status == "received"
        and _local_date(item.received_at)
        and _local_date(item.received_at) < today
    )
    prior_rate = round(prior_received / len(requests) * 100, 1) if requests else 0
    pending_warnings = [
        item
        for item in open_requests
        if item.urgency == "urgent" or item.stock_status == "shortage" or item.substitute_name
    ]
    return {
        "stores": len(stores),
        "requests": len(requests),
        "today_requests": today_requests,
        "yesterday_requests": yesterday_requests,
        "today_received": today_received,
        "yesterday_received": yesterday_received,
        "pending": status_counts.get("pending", 0),
        "accepted": status_counts.get("accepted", 0),
        "allocating": status_counts.get("allocating", 0),
        "shipped": status_counts.get("shipped", 0),
        "received": received,
        "open_requests": len(open_requests),
        "urgent_open": len(urgent_open),
        "shortage_open": len(shortage_open),
        "pending_warnings": len(pending_warnings),
        "today_shortage": today_shortage,
        "yesterday_shortage": yesterday_shortage,
        "inventory_alerts": len(inventory_alerts),
        "fulfillment_rate": fulfillment_rate,
        "yesterday_fulfillment_rate": prior_rate,
        "status_distribution": [
            {
                "key": key,
                "label": REQUEST_STATUS[key],
                "count": status_counts.get(key, 0),
            }
            for key in REQUEST_STATUS
        ],
        "trends": {
            "requests": {
                "current": today_requests,
                "previous": yesterday_requests,
                **_delta(today_requests, yesterday_requests, " 单"),
                "label": "较昨日",
            },
            "shortage": {
                "current": today_shortage,
                "previous": yesterday_shortage,
                # current 与 display 必须来自同一个口径，避免出现“今日 0 项，却显示 -1 项”。
                **_delta(today_shortage, yesterday_shortage, " 项"),
                "label": "较昨日",
            },
            "fulfillment": {
                "current": fulfillment_rate,
                "previous": prior_rate,
                **_delta(fulfillment_rate, prior_rate, "%"),
                "label": "较昨日",
            },
            "received": {
                "current": today_received,
                "previous": yesterday_received,
                **_delta(today_received, yesterday_received, " 单"),
                "label": "较昨日",
            },
        },
        "inventory_value": round(
            sum(item.quantity * item.unit_price for item in inventory), 2
        ),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def _knowledge_refs_for(
    ingredient_name: str,
    category: str,
    *,
    near_expiry: bool = False,
) -> list[dict]:
    """复用现有智库条目作为批次/标准引用；不复制知识正文，只返回跳转所需元数据。"""
    wanted: list[tuple[str, str]] = [
        ("shelf-life-storage", "保质期与贮存条件决定临期优先顺序"),
        ("date-marking", "批次号、生产日期与到期日核验"),
    ]
    if category in ("meat", "seafood", "egg_dairy") or near_expiry:
        wanted.append(("near-expiry-food", "临期/冷链风险提示"))
    if category == "staple":
        wanted.append(("product-standard-no", "主粮来源与执行标准核验"))
    wanted.append(("nutrition-label-basics", "食物成分/营养参考（名称级）"))
    wanted.append(("ocr-vs-lab-test", "溯源信息不等同实验室检测"))

    slugs = [slug for slug, _ in wanted]
    entries = {
        entry.slug: entry
        for entry in KnowledgeEntry.query.filter(
            KnowledgeEntry.slug.in_(slugs),
            KnowledgeEntry.status == "published",
        ).all()
    }
    refs: list[dict] = []
    seen: set[str] = set()
    for slug, reason in wanted:
        if slug in seen:
            continue
        seen.add(slug)
        entry = entries.get(slug)
        fallback = KNOWLEDGE_FALLBACKS.get(slug, {})
        refs.append(
            {
                "entry_id": entry.id if entry else None,
                "id": entry.id if entry else None,
                "slug": slug,
                "title": entry.title if entry else fallback.get("title", slug),
                "summary": entry.summary if entry else fallback.get("summary", ""),
                "source_name": entry.source_name if entry else fallback.get("source_name", ""),
                "source_url": entry.source_url if entry else None,
                "reason": reason,
                "ingredient_name": ingredient_name,
            }
        )
        if len(refs) >= 4:
            break
    return refs


def _near_expiry_batches(inventory: list[SupplyInventory], *, ingredient: str | None = None) -> list[dict]:
    now = utcnow().replace(tzinfo=None)
    rows = []
    for item in inventory:
        if ingredient and item.ingredient_name != ingredient:
            continue
        if not item.expiry_at or item.available_quantity <= 0:
            continue
        days = (item.expiry_at - now).days
        if 0 <= days <= NEAR_EXPIRY_DAYS:
            rows.append(
                {
                    "inventory_id": item.id,
                    "store_name": item.store.name if item.store else "",
                    "ingredient_name": item.ingredient_name,
                    "batch_no": item.batch_no,
                    "quantity": item.available_quantity,
                    "unit": item.unit,
                    "expiry_at": item.expiry_at.isoformat() + "Z",
                    "days_to_expiry": days,
                }
            )
    rows.sort(key=lambda row: (row["days_to_expiry"], row["inventory_id"]))
    return rows


def _ai_context() -> dict:
    now = utcnow()
    weekday = "一二三四五六日"[now.weekday()]
    weekend = now.weekday() >= 5
    cold = now.month in (11, 12, 1, 2, 3)
    if (now.month == 12 and now.day >= 15) or (now.month == 1 and now.day <= 5):
        festival = "年末 / 元旦备货"
    elif now.month in (1, 2):
        festival = "春节备货"
    else:
        festival = "常规经营周期"
    return {
        "date": now.date().isoformat(),
        "weekday": f"周{weekday}",
        "weekend": weekend,
        "cold_weather": cold,
        # 企业版指挥台与 C 端评审快照共用“唐山 -7°C 晴”，避免只显示温度、缺城市。
        "weather": "唐山 -7°C 晴" if cold else "唐山常规气温",
        "weather_city": "唐山",
        "weather_temperature": -7 if cold else 20,
        "weather_description": "晴" if cold else "常规",
        "weather_note": "演示场景因子；接入真实气象接口后可替换为门店所在城市天气。",
        "festival": festival,
        "coverage_days": 2 + (1 if weekend else 0) + (1 if festival != "常规经营周期" else 0),
        "data_note": "历史消耗采用演示日均基准；天气与节日为可解释场景因子。",
    }


def _group_category_label(category: str) -> str:
    return SUPPLY_CATEGORIES.get(category, category)


def _substitute_for(ingredient_name: str, category: str, inventory: list[SupplyInventory]) -> dict | None:
    names = list(SUBSTITUTE_RULES.get(ingredient_name, []))
    if not names:
        names = [
            item.ingredient_name
            for item in inventory
            if item.category == category and item.ingredient_name != ingredient_name
        ]
    for name in names:
        rows = [item for item in inventory if item.ingredient_name == name and item.available_quantity > 0]
        if not rows:
            continue
        same_category = any(item.category == category for item in rows)
        reason = (
            f"与「{ingredient_name}」同属{_group_category_label(category)}，可同规格替代，维持菜品结构"
            if same_category
            else f"口感/工艺接近「{ingredient_name}」，可同规格替代"
        )
        return {
            "name": name,
            "available": round(sum(item.available_quantity for item in rows), 1),
            "unit": rows[0].unit,
            "reason": reason,
            "same_category": same_category,
        }
    return None


def _build_ai_groups(
    inventory: list[SupplyInventory],
    requests: list[SupplyRequest],
    context: dict,
) -> list[dict]:
    grouped: dict[str, dict] = {}
    for item in requests:
        if item.status not in ("pending", "accepted", "allocating"):
            continue
        key = f"{item.ingredient_name}::{item.unit}"
        group = grouped.setdefault(
            key,
            {
                "key": key,
                "ingredient_name": item.ingredient_name,
                "category": item.category,
                "category_label": SUPPLY_CATEGORIES.get(item.category, item.category),
                "unit": item.unit,
                "requests": [],
            },
        )
        group["requests"].append(item)

    groups: list[dict] = []
    for key, group in grouped.items():
        ingredient = group["ingredient_name"]
        category = group["category"]
        unit = group["unit"]
        pending = [item for item in group["requests"] if item.status == "pending"]
        # 已接单但尚未配货的需求同样要占库存，缺口口径与前端“待接单+已接单”保持一致。
        demand = [item for item in group["requests"] if item.status in ("pending", "accepted")]
        pending_quantity = sum(item.quantity for item in pending)
        demand_quantity = sum(item.quantity for item in demand)
        total_open = sum(item.quantity for item in group["requests"])
        urgent_pending = any(item.urgency == "urgent" for item in pending)
        stock_rows = [
            item
            for item in inventory
            if item.ingredient_name == ingredient and item.unit == unit
        ]
        stock = round(sum(item.available_quantity for item in stock_rows), 1)
        near_batches = _near_expiry_batches(stock_rows)
        near_quantity = round(sum(item["quantity"] for item in near_batches), 1)
        history_daily = HISTORY_DAILY.get(ingredient)
        if not history_daily:
            history_total = sum(
                item.quantity
                for item in requests
                if item.ingredient_name == ingredient and item.status in ("allocating", "shipped", "received")
            )
            history_daily = round(max(1, history_total / 14), 1)

        coverage = int(context["coverage_days"])
        weather_factor = 1.03 if context["cold_weather"] else 1.0
        urgency_factor = 1.1 if urgent_pending else 1.0
        target = history_daily * coverage * weather_factor * urgency_factor
        # 避免过量：建议要货量不超过当前待处理需求（待接单+已接单），库存已覆盖目标时不建议追加。
        recommended_order = min(demand_quantity, max(0, round(target - stock, 1)))
        suggested_allocate = min(demand_quantity, stock)
        gap = max(0, round(demand_quantity - stock, 1))
        substitute = _substitute_for(ingredient, category, inventory)

        factors = [
            {"label": "历史日均", "value": f"{history_daily:g}{unit}/日", "impact": "基准"},
            {"label": "当前库存", "value": f"{stock:g}{unit}", "impact": "已覆盖" if stock >= target else "需补充"},
            {
                "label": "临期批次",
                "value": f"{near_quantity:g}{unit}" if near_quantity else "无",
                "impact": "优先分配" if near_quantity else "无临期",
            },
            {
                "label": "天气/节日",
                "value": f"{context['weather']} · {context['festival']}",
                "impact": f"覆盖 {coverage} 天",
            },
            {
                "label": "紧急程度",
                "value": "加急" if urgent_pending else "普通",
                "impact": "+10%" if urgent_pending else "常规",
            },
        ]

        if gap > 0 and substitute:
            fill = min(gap, substitute["available"])
            remaining = round(gap - fill, 1)
            tail = (
                f"，剩余 {remaining:g}{unit} 建议跨仓调拨"
                if remaining > 0
                else ""
            )
            explanation = (
                f"当前缺口 {gap:g}{unit}，AI 建议优先用「{substitute['name']}」"
                f"替代补足 {fill:g}{substitute['unit']}{tail}。"
            )
        elif gap > 0:
            explanation = (
                f"当前缺口 {gap:g}{unit}，暂无可替代库存，"
                "建议跨仓调拨并优先保障加急单。"
            )
        elif demand_quantity:
            explanation = (
                f"可供库存覆盖本组 {demand_quantity:g}{unit} 需求，无需追加；"
                f"建议配货 {suggested_allocate:g}{unit}。"
            )
        else:
            explanation = "本组已进入配货/发货阶段，建议关注临期批次优先出库。"

        groups.append(
            {
                **{key: value for key, value in group.items() if key != "requests"},
                "total_open": round(total_open, 1),
                "pending_quantity": round(pending_quantity, 1),
                "pending_count": len(pending),
                "demand_quantity": round(demand_quantity, 1),
                "demand_count": len(demand),
                "urgent": urgent_pending,
                "stock": stock,
                "gap": gap,
                "suggested_allocate": round(suggested_allocate, 1),
                "recommended_order": recommended_order,
                "history_daily": round(history_daily, 1),
                "target": round(target, 1),
                "coverage_days": coverage,
                "near_expiry_quantity": near_quantity,
                "near_expiry_batches": near_batches,
                "substitute": substitute,
                "factors": factors,
                "explanation": explanation,
                "knowledge_refs": _knowledge_refs_for(
                    ingredient,
                    category,
                    near_expiry=bool(near_batches),
                ),
            }
        )

    groups.sort(key=lambda item: (0 if item["urgent"] else 1, 0 if item["gap"] > 0 else 1, item["key"]))
    return groups


def build_ai_insights(
    stores: list[Store],
    inventory: list[SupplyInventory],
    requests: list[SupplyRequest],
) -> dict:
    context = _ai_context()
    groups = _build_ai_groups(inventory, requests, context)
    gap_groups = [item for item in groups if item["gap"] > 0]
    urgent_requests = [
        item for item in requests if item.status in ("pending", "accepted") and item.urgency == "urgent"
    ]
    near_batches = _near_expiry_batches(inventory)

    gap_units = {item["unit"] for item in gap_groups}
    gap_unit = gap_units.pop() if len(gap_units) == 1 else "单位"
    gap_text = (
        f"{len(gap_groups)} 个食材组存在缺口，合计 "
        f"{round(sum(item['gap'] for item in gap_groups), 1):g}{gap_unit}；"
        "建议先锁定现有库存，再使用同分类替代或跨仓调拨。"
        if gap_groups
        else "当前没有食材组缺口，库存可覆盖待处理需求。"
    )
    urgent_text = (
        f"{len(urgent_requests)} 张加急单待确认；最早一单来自"
        f"「{urgent_requests[0].store.name if urgent_requests[0].store else ''} · {urgent_requests[0].ingredient_name}」，"
        "建议优先配货并预留冷链运力。"
        if urgent_requests
        else "当前没有待确认加急单，按普通需求节奏处理即可。"
    )
    near_text = (
        f"{len(near_batches)} 个批次将在 {NEAR_EXPIRY_DAYS} 天内到期，合计 "
        f"{round(sum(item['quantity'] for item in near_batches), 1)} 单位；"
        "建议按先进先出优先分配，减少损耗。"
        if near_batches
        else "当前没有 3 天内到期批次，按正常效期顺序出库。"
    )

    knowledge_sources: list[dict] = []
    seen_sources: set[str] = set()
    for group in groups:
        for ref in group["knowledge_refs"]:
            if ref["slug"] in seen_sources:
                continue
            seen_sources.add(ref["slug"])
            knowledge_sources.append(ref)
            if len(knowledge_sources) >= 5:
                break
        if len(knowledge_sources) >= 5:
            break

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "context": context,
        "groups": groups,
        "insights": [
            {
                "key": "gap",
                "title": "今日缺口预警",
                "value": f"{len(gap_groups)} 组",
                "text": gap_text,
                "tone": "danger",
                "group_keys": [item["key"] for item in gap_groups],
            },
            {
                "key": "urgent",
                "title": "紧急单建议",
                "value": f"{len(urgent_requests)} 单",
                "text": urgent_text,
                "tone": "amber",
                "group_keys": [
                    f"{item.ingredient_name}::{item.unit}" for item in urgent_requests
                ],
            },
            {
                "key": "near_expiry",
                "title": "临期优先消耗建议",
                "value": f"{len(near_batches)} 批",
                "text": near_text,
                "tone": "teal",
                "group_keys": [],
            },
        ],
        "knowledge_sources": knowledge_sources,
        "store_count": len(stores),
    }


def _scoped_entities(scope: SupplyScope) -> tuple[list[Store], list[SupplyInventory], list[SupplyRequest]]:
    if scope.role == "store":
        stores = [scope.store] if scope.store else []
        if not scope.store or not scope.store.supplier_id:
            return stores, [], []
        store_ids = [scope.store.id]
    elif scope.role == "supplier":
        stores = list(scope.bound_stores)
        store_ids = [store.id for store in stores]
    else:
        stores = Store.query.order_by(Store.id.asc()).all()
        store_ids = [store.id for store in stores]
    if not store_ids and scope.role != "supplier":
        return stores, [], []
    inventory = (
        SupplyInventory.query.filter(SupplyInventory.store_id.in_(store_ids))
        .order_by(SupplyInventory.store_id.asc(), SupplyInventory.id.asc())
        .all()
        if store_ids
        else []
    )
    requests = (
        SupplyRequest.query.filter(SupplyRequest.store_id.in_(store_ids))
        .order_by(SupplyRequest.created_at.desc(), SupplyRequest.id.desc())
        .all()
        if store_ids
        else []
    )
    return stores, inventory, requests


def _audit_summary(*, supplier_id: int | None = None) -> dict:
    """审计口径：指挥台为全局；供货商仅统计本网络，避免全局数字泄漏。"""
    today_start = _utc_naive_for_local_day(_local_today())
    base = SupplyAuditLog.query
    if supplier_id is not None:
        base = base.filter(SupplyAuditLog.supplier_id == supplier_id)
    today_query = base.filter(SupplyAuditLog.created_at >= today_start)
    return {
        "total": base.count(),
        "today": today_query.count(),
        "operations_today": today_query.count(),
        "logins_today": today_query.filter(SupplyAuditLog.action == "login").count(),
        "binding_operations": base.filter(
            SupplyAuditLog.action.in_(("join_store", "join_supplier", "bind_enterprise", "assign_enterprise"))
        ).count(),
        "revoked_invites": base.filter(
            SupplyAuditLog.action == "revoke_invite",
            SupplyAuditLog.result == "success",
        ).count(),
    }


def get_ai_insights(scope: SupplyScope | None = None) -> dict:
    scoped = scope or resolve_scope(role="supplier")
    stores, inventory, requests = _scoped_entities(scoped)
    return build_ai_insights(stores, inventory, requests)


def get_dashboard(scope: SupplyScope | None = None) -> dict:
    scoped = scope or resolve_scope(role="supplier")
    stores, inventory, requests = _scoped_entities(scoped)
    store_stats = _store_stats(stores, requests)
    status_order = {"pending": 0, "allocating": 1, "shipped": 2, "received": 3}
    requests.sort(
        key=lambda item: (
            0 if item.urgency == "urgent" and item.status in OPEN_STATUSES else 1,
            status_order.get(item.status, 9),
            item.expected_at or datetime.max,
            item.id,
        )
    )
    inventory_public: list[dict] = []
    for item in inventory:
        public = item.to_public()
        public["knowledge_refs"] = _knowledge_refs_for(
            item.ingredient_name,
            item.category,
            near_expiry=item.freshness_status == "near_expiry",
        )
        inventory_public.append(public)

    requests_public: list[dict] = []
    for item in requests:
        public = item.to_public()
        if not public.get("knowledge_refs"):
            public["knowledge_refs"] = _knowledge_refs_for(
                item.ingredient_name,
                item.category,
                near_expiry=bool(public.get("near_expiry")),
            )
        requests_public.append(public)

    invites = (
        SupplyInvite.query.order_by(SupplyInvite.id.desc()).all()
        if scoped.role == "admin"
        else []
    )
    audit_summary = _audit_summary() if scoped.role == "admin" else {
        "total": 0,
        "today": 0,
        "operations_today": 0,
        "logins_today": 0,
        "binding_operations": 0,
        "revoked_invites": 0,
    }
    return {
        "stores": [store.to_public(**store_stats.get(store.id, {})) for store in stores],
        "store_options": scoped.store_options(),
        "supplier_options": scoped.supplier_options(),
        "scope": scoped.to_public(),
        "collaboration": collaboration_payload(scoped),
        "binding_request_summary": binding_request_summary(scoped),
        "invites": [_invite_public(invite) for invite in invites],
        "audit_summary": audit_summary,
        "inventory": inventory_public,
        "requests": requests_public,
        "metrics": _metrics(stores, inventory, requests),
        "ai": build_ai_insights(stores, inventory, requests),
        "meta": {
            "categories": SUPPLY_CATEGORIES,
            "statuses": REQUEST_STATUS,
            "urgencies": URGENCY_LABELS,
            "substitutes": SUBSTITUTE_RULES,
            "near_expiry_days": NEAR_EXPIRY_DAYS,
            "knowledge_note": "来源引用复用智膳智库，标准原文与检测结论以官方文本/实验室结果为准。",
            "demo_mode": True,
            "permission_note": DEMO_PERMISSION_NOTE,
            "role_isolation": {
                "store": "store_only_current_store",
                "supplier": "supplier_bound_stores",
                "admin": "command_all_networks",
            }.get(scoped.role, "supplier_bound_stores"),
        },
    }


def list_requests(*, status: str = "", query: str = "", scope: SupplyScope | None = None) -> list[dict]:
    scoped = scope or resolve_scope(role="supplier")
    if status and status not in REQUEST_STATUS:
        raise ValidationError("未知的要货状态")
    _, _, requests = _scoped_entities(scoped)
    results: list[dict] = []
    keyword = query.strip().lower()
    for item in requests:
        if status and item.status != status:
            continue
        if keyword:
            haystack = " ".join(
                [item.ingredient_name, item.request_no, item.store.name if item.store else ""]
            ).lower()
            if keyword not in haystack:
                continue
        public = item.to_public()
        if not public.get("knowledge_refs"):
            public["knowledge_refs"] = _knowledge_refs_for(
                item.ingredient_name,
                item.category,
                near_expiry=bool(public.get("near_expiry")),
            )
        results.append(public)
    return results


def list_inventory(*, store_id: int | None = None, scope: SupplyScope | None = None) -> list[dict]:
    scoped = scope or resolve_scope(role="supplier")
    _, inventory, _ = _scoped_entities(scoped)
    if store_id is not None:
        inventory = [item for item in inventory if item.store_id == store_id]
    results = []
    for item in inventory:
        public = item.to_public()
        public["knowledge_refs"] = _knowledge_refs_for(
            item.ingredient_name,
            item.category,
            near_expiry=item.freshness_status == "near_expiry",
        )
        results.append(public)
    return results


def list_stores(scope: SupplyScope | None = None) -> list[dict]:
    scoped = scope or resolve_scope(role="supplier")
    stores, _, requests = _scoped_entities(scoped)
    stats = _store_stats(stores, requests)
    return [store.to_public(**stats.get(store.id, {})) for store in stores]


def update_inventory_expiry(
    inventory_id: int,
    payload: dict,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """供货商标记批次到期日；系统据此计算临期优先级。"""
    _require_role(scope, "supplier")
    item = db.session.get(SupplyInventory, inventory_id)
    if not item:
        raise NotFoundError("库存批次不存在", details={"inventory_id": inventory_id})
    if scope is not None and (
        not scope.supplier or not item.store or item.store.supplier_id != scope.supplier.id
    ):
        raise ForbiddenError("该批次不属于当前供货商的绑定门店")
    raw_expiry = payload.get("expiry_at")
    if raw_expiry:
        item.expiry_at = _parse_datetime(raw_expiry, "批次到期时间")
    else:
        item.expiry_at = None
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="update_inventory",
        scope=scope,
        store=item.store,
        object_type="batch",
        object_id=item.id,
        object_no=item.batch_no,
        detail=f"更新「{item.ingredient_name}」批次效期为 {raw_expiry or '未设置'}",
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def create_request(
    payload: dict, *, scope: SupplyScope | None = None, actor: dict | None = None
) -> dict:
    _require_role(scope, "store")
    store_id = _as_int(payload.get("store_id"), "门店")
    store = _require_store_bound(scope, store_id)
    ingredient_name = str(payload.get("ingredient_name") or "").strip()
    if not ingredient_name:
        raise ValidationError("请填写食材名称")
    if len(ingredient_name) > 100:
        raise ValidationError("食材名称过长")
    custom_ingredient = payload.get("custom_ingredient") in (True, 1, "1", "true", "True")
    # 标准库已收录的名称（如鲳鱼）即使旧前端误传 custom，也不能再进入待审核。
    if custom_ingredient and is_standard_ingredient(ingredient_name):
        custom_ingredient = False
    quantity = _as_float(payload.get("quantity"), "要货数量")
    category = str(payload.get("category") or "other").strip()
    if category not in SUPPLY_CATEGORIES:
        category = "other"
    try:
        unit, unit_factor, standard_unit = resolve_unit(
            ingredient_name,
            category,
            str(payload.get("unit") or "").strip()[:20] or None,
            custom=custom_ingredient,
        )
    except ValueError as error:
        raise ValidationError(str(error)) from error
    standard_qty = to_standard_quantity(quantity, unit_factor)
    urgency = str(payload.get("urgency") or "normal").strip()
    if urgency not in URGENCY_LABELS:
        urgency = "normal"
    expected_at = _parse_datetime(payload.get("expected_at"), "期望到货时间")
    if expected_at <= utcnow().replace(tzinfo=None):
        raise ValidationError("期望到货时间必须晚于当前时间")
    note = str(payload.get("note") or "").strip()[:500]
    stock_status, shortage_reason, inventory = _stock_for(
        store_id, ingredient_name, category, quantity, standard_qty
    )

    item = SupplyRequest(
        request_no=_next_request_no(),
        store_id=store_id,
        inventory_id=inventory.id if inventory else None,
        ingredient_name=ingredient_name,
        category=category,
        ingredient_source="custom" if custom_ingredient else "standard",
        ingredient_review_status="pending" if custom_ingredient else "approved",
        ingredient_review_note="门店自定义录入，等待总部审核" if custom_ingredient else "",
        quantity=quantity,
        unit=unit,
        standard_unit=standard_unit,
        unit_factor=unit_factor,
        standard_quantity=standard_qty,
        allocated_standard_quantity=0,
        expected_at=expected_at,
        expected_ship_at=None,
        urgency=urgency,
        note=note,
        status="pending",
        supplier_id=store.supplier_id,
        supplier_name=store.supplier.name if store.supplier else (inventory.supplier_name if inventory else ""),
        stock_status=stock_status,
        shortage_reason=shortage_reason,
        batch_no="",
        trace_origin="",
        trace_code="",
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.session.add(item)
    db.session.flush()
    record_audit(
        actor=actor,
        action="create_request",
        scope=scope,
        store=store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"提交要货「{item.ingredient_name} {item.quantity:g}{item.unit}」"
            + ("（自定义食材，待总部审核）" if custom_ingredient else "")
        ),
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def update_request(
    request_id: int,
    payload: dict,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """门店只能在「待确认」阶段修改要货内容。"""
    _require_role(scope, "store")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status != "pending":
        raise ConflictError("只有待确认的要货单可以修改")
    store_id = _as_int(payload.get("store_id", item.store_id), "门店")
    store = _require_store_bound(scope, store_id)
    ingredient_name = str(payload.get("ingredient_name", item.ingredient_name) or "").strip()
    if not ingredient_name:
        raise ValidationError("请填写食材名称")
    if len(ingredient_name) > 100:
        raise ValidationError("食材名称过长")
    quantity = _as_float(payload.get("quantity", item.quantity), "要货数量")
    category = str(payload.get("category", item.category) or "other").strip()
    if category not in SUPPLY_CATEGORIES:
        category = "other"
    custom_ingredient = item.ingredient_source == "custom"
    try:
        unit, unit_factor, standard_unit = resolve_unit(
            ingredient_name,
            category,
            str(payload.get("unit", item.unit) or "").strip()[:20] or None,
            custom=custom_ingredient,
        )
    except ValueError as error:
        raise ValidationError(str(error)) from error
    standard_qty = to_standard_quantity(quantity, unit_factor)
    urgency = str(payload.get("urgency", item.urgency) or "normal").strip()
    if urgency not in URGENCY_LABELS:
        urgency = "normal"
    expected_at = _parse_datetime(payload.get("expected_at", item.expected_at), "期望到货时间")
    if expected_at <= utcnow().replace(tzinfo=None):
        raise ValidationError("期望到货时间必须晚于当前时间")
    note = str(payload.get("note", item.note) or "").strip()[:500]
    stock_status, shortage_reason, inventory = _stock_for(
        store_id, ingredient_name, category, quantity, standard_qty
    )

    item.store_id = store_id
    item.inventory_id = inventory.id if inventory else None
    item.ingredient_name = ingredient_name
    item.category = category
    item.quantity = quantity
    item.unit = unit
    item.standard_unit = standard_unit
    item.unit_factor = unit_factor
    item.standard_quantity = standard_qty
    item.allocated_standard_quantity = 0
    item.expected_at = expected_at
    item.expected_ship_at = None
    item.urgency = urgency
    item.note = note
    item.supplier_id = store.supplier_id
    item.supplier_name = store.supplier.name if store.supplier else (inventory.supplier_name if inventory else "")
    item.stock_status = stock_status
    item.shortage_reason = shortage_reason
    item.batch_no = ""
    item.trace_origin = ""
    item.trace_code = ""
    item.batch_expiry_at = None
    item.knowledge_refs = "[]"
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="update_request",
        scope=scope,
        store=store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=f"修改要货「{item.ingredient_name} {item.quantity:g}{item.unit}」",
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def review_custom_ingredient(
    request_id: int,
    decision: str,
    *,
    note: str = "",
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """总部审核门店自定义食材；只改审核标记，不改变要货状态机与库存。"""
    _require_role(scope, "admin")
    decision = str(decision or "").strip().lower()
    if decision not in ("approve", "reject"):
        raise ValidationError("审核结果只能是通过或驳回")
    item = _request_or_404(request_id)
    if item.ingredient_source != "custom":
        raise ConflictError("该要货使用标准食材库，无需自定义审核")
    if item.ingredient_review_status != "pending":
        raise ConflictError("该自定义食材已审核，不能重复处理")
    item.ingredient_review_status = "approved" if decision == "approve" else "rejected"
    item.ingredient_review_note = str(note or "").strip()[:300] or (
        "总部已通过自定义食材" if decision == "approve" else "总部驳回自定义食材"
    )
    item.ingredient_reviewed_by_user_id = (actor or {}).get("id")
    item.ingredient_reviewed_at = utcnow()
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="review_custom_ingredient",
        scope=scope,
        store=item.store,
        supplier=item.store.supplier if item.store else None,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"{'通过' if decision == 'approve' else '驳回'}自定义食材审核："
            f"{item.ingredient_name}；备注：{item.ingredient_review_note}"
        ),
        commit=False,
    )
    db.session.commit()
    return {
        "request": item.to_public(),
        "message": "自定义食材已通过审核，要货单状态保持不变" if decision == "approve" else "自定义食材已驳回，要货单与库存状态保持不变",
    }


def withdraw_request(
    request_id: int, *, scope: SupplyScope | None = None, actor: dict | None = None
) -> dict:
    """门店撤回尚未确认的要货单。"""
    _require_role(scope, "store")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status != "pending":
        raise ConflictError("只有待确认的要货单可以撤回")
    request_no = item.request_no
    record_audit(
        actor=actor,
        action="withdraw_request",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=request_no,
        detail=f"撤回要货「{item.ingredient_name}」",
        commit=False,
    )
    db.session.delete(item)
    db.session.commit()
    return {"deleted_id": request_id, "request_no": request_no}


def allocate_request(
    request_id: int,
    payload: dict,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "supplier")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status not in ("pending", "accepted"):
        raise ConflictError("只有待接单或已接单的要货单可以配货")
    quantity = _as_float(payload.get("supplier_quantity") or item.quantity, "配货数量")
    if quantity > item.quantity:
        raise ValidationError("配货数量不能大于要货数量")
    substitute_name = str(payload.get("substitute_name") or item.substitute_name or "").strip()[:100]
    batch_no = str(payload.get("batch_no") or "").strip()[:80]
    if not batch_no:
        batch_no = f"B{datetime.now():%Y%m%d}-{item.id:03d}"
    trace_origin = str(payload.get("trace_origin") or "").strip()[:120]
    trace_code = str(payload.get("trace_code") or "").strip()[:100]
    expected_ship_at = _parse_datetime(
        payload.get("expected_ship_at"),
        "预计发货时间",
    ) if payload.get("expected_ship_at") else utcnow() + timedelta(hours=12)
    if not trace_code:
        trace_code = f"TRACE-{batch_no}"

    inventory = None
    inventory_id = payload.get("inventory_id")
    if inventory_id:
        inventory = db.session.get(SupplyInventory, _as_int(inventory_id, "库存记录"))
    if inventory is None:
        inventory = _find_inventory(item.store_id, substitute_name or item.ingredient_name)
    if inventory is None or (substitute_name and inventory.available_quantity <= 0):
        if substitute_name:
            inventory = _find_inventory_any_store(
                substitute_name, scope.store_ids if scope is not None else None
            )
    if inventory is None:
        inventory = item.inventory

    if inventory is not None:
        allocated_standard = to_standard_quantity(quantity, item.unit_factor or 1)
        available_kg = inventory_standard_quantity(
            item.ingredient_name, item.category, inventory.available_quantity, inventory.unit
        )
        deduct_kg = min(max(available_kg, 0), allocated_standard)
        deduct_stock = standard_to_inventory_quantity(
            item.ingredient_name, item.category, deduct_kg, inventory.unit
        )
        inventory.available_quantity = round(max(0, inventory.available_quantity - deduct_stock), 3)
        inventory.reserved_quantity = round(inventory.reserved_quantity + deduct_stock, 3)
        inventory.updated_at = utcnow()
        item.inventory_id = inventory.id
        item.supplier_name = inventory.supplier_name
        item.allocated_standard_quantity = round(deduct_kg, 3)
        if not trace_origin:
            trace_origin = inventory.trace_origin
        if not trace_code or trace_code == f"TRACE-{batch_no}":
            trace_code = inventory.trace_code or trace_code
        if substitute_name:
            item.stock_status = "sufficient" if deduct_kg >= allocated_standard else "shortage"
            item.shortage_reason = f"原品缺货，使用「{substitute_name}」替代配货"
            if deduct_kg < allocated_standard:
                item.shortage_reason += f"；当前仅可锁定 {deduct_kg:g}kg"
        elif deduct_kg < allocated_standard:
            item.stock_status = "shortage"
            gap = round(allocated_standard - deduct_kg, 3)
            item.shortage_reason = (
                f"当前仅可锁定 {deduct_kg:g}kg，缺口 {gap:g}kg，"
                "建议跨仓调拨或替代配货"
            )
        else:
            item.stock_status = "sufficient"
    elif substitute_name:
        item.stock_status = "sufficient"
        item.shortage_reason = f"原品缺货，使用「{substitute_name}」替代配货"
    else:
        item.stock_status = "shortage"
        item.shortage_reason = item.shortage_reason or "未匹配到可用库存，按跨仓调拨处理"

    item.supplier_quantity = quantity
    if inventory is None:
        # 没有匹配库存时按跨仓调拨处理，仅补标准量用于批次展示，不能当作已锁库存。
        item.allocated_standard_quantity = to_standard_quantity(quantity, item.unit_factor or 1)
    item.batch_no = batch_no
    item.trace_origin = trace_origin or "华北中心仓"
    item.trace_code = trace_code
    item.expected_ship_at = expected_ship_at
    item.substitute_name = substitute_name
    item.batch_expiry_at = inventory.expiry_at if inventory is not None else None
    item.knowledge_refs = json.dumps(
        _knowledge_refs_for(
            substitute_name or item.ingredient_name,
            item.category,
            near_expiry=bool(
                item.batch_expiry_at
                and 0
                <= (item.batch_expiry_at - utcnow().replace(tzinfo=None)).days
                <= NEAR_EXPIRY_DAYS
            ),
        ),
        ensure_ascii=False,
    )
    if item.accepted_at is None:
        item.accepted_at = utcnow()
    item.packed_at = utcnow()
    item.supplier_id = scope.supplier.id if scope and scope.supplier else item.supplier_id
    item.status = "allocating"
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="allocate_request",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"配货「{item.ingredient_name}」{quantity:g}{item.unit}，批次 {item.batch_no}"
            + (f"，替代「{item.substitute_name}」" if item.substitute_name else "")
        ),
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def accept_request(
    request_id: int, *, scope: SupplyScope | None = None, actor: dict | None = None
) -> dict:
    """供货商确认接单，进入备货队列；不改变门店端的等待状态展示。"""
    _require_role(scope, "supplier")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status != "pending":
        raise ConflictError("只有待接单的要货单可以确认接单")
    item.status = "accepted"
    item.accepted_at = utcnow()
    item.supplier_id = scope.supplier.id if scope and scope.supplier else item.supplier_id
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="accept_request",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=f"确认接单「{item.ingredient_name} {item.quantity:g}{item.unit}」",
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def ship_request(
    request_id: int,
    payload: dict | None = None,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "supplier")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status != "allocating":
        raise ConflictError("只有配货中的要货单可以发货")
    data = payload or {}
    carrier = str(data.get("carrier") or item.carrier or "").strip()[:80]
    tracking_no = str(data.get("tracking_no") or item.tracking_no or "").strip()[:80]
    if not carrier:
        raise ValidationError("请填写物流公司")
    if not tracking_no:
        raise ValidationError("请填写物流单号")
    estimated_arrival_at = (
        _parse_datetime(data.get("estimated_arrival_at"), "预计到达时间")
        if data.get("estimated_arrival_at")
        else item.estimated_arrival_at
    )
    if estimated_arrival_at is None:
        estimated_arrival_at = utcnow() + timedelta(hours=12)
    if estimated_arrival_at <= utcnow().replace(tzinfo=None):
        raise ValidationError("预计到达时间必须晚于当前时间")
    batch_no = str(data.get("batch_no") or item.batch_no or "").strip()[:80]
    if batch_no:
        item.batch_no = batch_no
    item.carrier = carrier
    item.tracking_no = tracking_no
    item.estimated_arrival_at = estimated_arrival_at
    item.shipping_note = str(data.get("note") or item.shipping_note or "").strip()[:300]
    item.status = "shipped"
    item.shipped_at = utcnow()
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="ship_request",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"发货「{item.ingredient_name}」{item.supplier_quantity or item.quantity:g}{item.unit}，"
            f"{carrier} {tracking_no}，批次 {item.batch_no}"
        ),
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def update_logistics_info(
    request_id: int,
    payload: dict | None = None,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """发货后补录/修正物流信息，不改订单状态、不删除原有流转记录。"""
    _require_role(scope, "supplier")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status not in ("shipped", "received"):
        raise ConflictError("只有已发货或已签收的要货单可以补录物流信息")
    data = payload or {}
    carrier = str(data.get("carrier", item.carrier) or "").strip()[:80]
    tracking_no = str(data.get("tracking_no", item.tracking_no) or "").strip()[:80]
    if not carrier:
        raise ValidationError("请填写物流公司")
    if not tracking_no:
        raise ValidationError("请填写物流单号")
    estimated_arrival_at = item.estimated_arrival_at
    if data.get("estimated_arrival_at"):
        estimated_arrival_at = _parse_datetime(data.get("estimated_arrival_at"), "预计到达时间")
        if estimated_arrival_at is None:
            raise ValidationError("预计到达时间格式不正确")
    before = f"{item.carrier or '物流待补'} {item.tracking_no or '单号待补'}"
    item.carrier = carrier
    item.tracking_no = tracking_no
    item.estimated_arrival_at = estimated_arrival_at
    item.shipping_note = str(data.get("note", item.shipping_note) or "").strip()[:300]
    item.updated_at = utcnow()
    record_audit(
        actor=actor,
        action="update_logistics",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=(
            f"补录物流「{item.ingredient_name}」：{before} → {carrier} {tracking_no}；"
            "订单状态与历史轨迹保持不变"
        ),
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def receive_request(
    request_id: int,
    payload: dict | None = None,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    _require_role(scope, "store")
    item = _request_or_404(request_id)
    _ensure_request_access(item, scope)
    if item.status != "shipped":
        raise ConflictError("只有已发货的要货单可以签收")
    quantity = item.supplier_quantity if item.supplier_quantity is not None else item.quantity
    acceptance = payload or {}
    temperature_raw = acceptance.get("temperature")
    temperature: float | None = None
    if temperature_raw not in (None, ""):
        try:
            temperature = float(temperature_raw)
        except (TypeError, ValueError):
            raise ValidationError("验收温度必须是数字")
        if not math.isfinite(temperature) or temperature < -60 or temperature > 80:
            raise ValidationError("验收温度应在 -60℃ 到 80℃ 之间")
        temperature = round(temperature, 1)
    temperature_status = str(acceptance.get("temperature_status") or "").strip().lower()
    if temperature_status and temperature_status not in ("normal", "abnormal"):
        raise ValidationError("温控结果只能是正常或异常")
    diff_raw = acceptance.get("difference_quantity", 0)
    try:
        diff_quantity = 0.0 if diff_raw in (None, "") else float(diff_raw)
    except (TypeError, ValueError):
        raise ValidationError("差异数量必须是数字")
    if not math.isfinite(diff_quantity) or diff_quantity < 0:
        raise ValidationError("差异数量不能为负数")
    diff_quantity = round(diff_quantity, 2)
    receipt_note = str(acceptance.get("receipt_note") or "").strip()[:300]
    if diff_quantity > 0 and not receipt_note:
        raise ValidationError("有差异数量时请填写差异说明")
    inventory = item.inventory
    if inventory is not None:
        received_standard = item.allocated_standard_quantity or item.standard_quantity
        received_stock = standard_to_inventory_quantity(
            item.ingredient_name, item.category, received_standard, inventory.unit
        )
        inventory.reserved_quantity = round(
            max(0, inventory.reserved_quantity - received_stock), 3
        )
        inventory.quantity = round(max(0, inventory.quantity - received_stock), 3)
        inventory.updated_at = utcnow()
    item.status = "received"
    item.received_at = utcnow()
    item.receipt_temperature = temperature
    item.receipt_temperature_status = temperature_status
    item.receipt_diff_quantity = round(diff_quantity, 2)
    item.receipt_note = receipt_note
    item.updated_at = utcnow()
    detail = f"签收「{item.ingredient_name}」{quantity:g}{item.unit}，批次 {item.batch_no or '待补'}"
    if temperature is not None:
        status_text = {"normal": "温控正常", "abnormal": "温控异常"}.get(temperature_status, "未标记温控")
        detail += f"；验收温度 {temperature:g}℃（{status_text}）"
    if diff_quantity:
        detail += f"；差异 {diff_quantity:g}{item.unit}"
    if receipt_note:
        detail += f"；验收备注：{receipt_note}"
    record_audit(
        actor=actor,
        action="receive_request",
        scope=scope,
        store=item.store,
        object_type="request",
        object_id=item.id,
        object_no=item.request_no,
        detail=detail,
        commit=False,
    )
    db.session.commit()
    return item.to_public()


def batch_accept(
    request_ids: list[int], *, scope: SupplyScope | None = None, actor: dict | None = None
) -> dict:
    """批量确认接单；逐单返回失败原因，避免一张异常单阻断整批。"""
    _require_role(scope, "supplier")
    if not request_ids:
        raise ValidationError("请选择要接单的需求")
    ids = list(dict.fromkeys(request_ids))
    items = SupplyRequest.query.filter(SupplyRequest.id.in_(ids)).all()
    by_id = {item.id: item for item in items}
    accepted: list[dict] = []
    failed: list[dict] = []
    for request_id in ids:
        item = by_id.get(request_id)
        if item is None:
            failed.append({"id": request_id, "reason": "需求不存在"})
            continue
        try:
            accepted.append(accept_request(item.id, scope=scope, actor=actor))
        except Exception as exc:  # noqa: BLE001 - 批量操作逐单返回
            db.session.rollback()
            failed.append({"id": item.id, "request_no": item.request_no, "reason": str(exc)})
    return {"accepted": accepted, "failed": failed, "count": len(accepted)}


def batch_allocate(
    request_ids: list[int],
    payload: dict,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """批量确认普通需求；库存不足的单据跳过并返回原因，交由人工替代配货。"""
    _require_role(scope, "supplier")
    if not request_ids:
        raise ValidationError("请选择要配货的需求")
    ids = list(dict.fromkeys(request_ids))
    items = SupplyRequest.query.filter(SupplyRequest.id.in_(ids)).all()
    by_id = {item.id: item for item in items}
    allocated: list[dict] = []
    failed: list[dict] = []

    for request_id in ids:
        item = by_id.get(request_id)
        if item is None:
            failed.append({"id": request_id, "reason": "需求不存在"})
            continue
        try:
            _ensure_request_access(item, scope)
        except ForbiddenError as exc:
            failed.append({"id": item.id, "request_no": item.request_no, "reason": str(exc)})
            continue
        if item.status not in ("pending", "accepted"):
            failed.append({"id": item.id, "request_no": item.request_no, "reason": "只有待接单/已接单需求可以配货"})
            continue
        if item.urgency != "normal":
            failed.append({"id": item.id, "request_no": item.request_no, "reason": "加急单请单条确认配货"})
            continue
        check_name = item.substitute_name or item.ingredient_name
        inventory = _find_inventory(item.store_id, check_name)
        if inventory is None or inventory.available_quantity <= 0:
            if item.substitute_name:
                inventory = _find_inventory_any_store(
                    check_name, scope.store_ids if scope is not None else None
                )
        available_kg = (
            inventory_standard_quantity(
                item.ingredient_name, item.category, inventory.available_quantity, inventory.unit
            )
            if inventory is not None
            else 0
        )
        if inventory is None or available_kg + 0.0001 < item.standard_quantity:
            failed.append(
                {
                    "id": item.id,
                    "request_no": item.request_no,
                    "reason": "可供库存不足，建议使用替代食材或单条配货",
                }
            )
            continue
        try:
            result = allocate_request(
                item.id,
                {
                    **payload,
                    "supplier_quantity": item.quantity,
                },
                scope=scope,
                actor=actor,
            )
            allocated.append(result)
        except Exception as exc:  # noqa: BLE001 - 批量操作需要逐单返回失败原因
            db.session.rollback()
            failed.append({"id": item.id, "request_no": item.request_no, "reason": str(exc)})

    return {"allocated": allocated, "failed": failed, "count": len(allocated)}


def batch_ship(
    request_ids: list[int],
    payload: dict | None = None,
    *,
    scope: SupplyScope | None = None,
    actor: dict | None = None,
) -> dict:
    """一键发货：只处理配货中的单据，统一物流信息，其他状态返回失败原因。"""
    _require_role(scope, "supplier")
    if not request_ids:
        raise ValidationError("请选择要发货的需求")
    ids = list(dict.fromkeys(request_ids))
    items = SupplyRequest.query.filter(SupplyRequest.id.in_(ids)).all()
    by_id = {item.id: item for item in items}
    shipped: list[dict] = []
    failed: list[dict] = []
    for request_id in ids:
        item = by_id.get(request_id)
        if item is None:
            failed.append({"id": request_id, "reason": "需求不存在"})
            continue
        try:
            _ensure_request_access(item, scope)
            shipped.append(ship_request(item.id, payload or {}, scope=scope, actor=actor))
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            failed.append({"id": item.id, "request_no": item.request_no, "reason": str(exc)})
    return {"shipped": shipped, "failed": failed, "count": len(shipped)}


def reset_demo(scope: SupplyScope | None = None, *, actor: dict | None = None) -> dict:
    store_code = scope.store.code if scope and scope.store else None
    supplier_name = scope.supplier.name if scope and scope.supplier else None
    # seed_supply_demo(force=True) 只清理演示账号自己的门店 / 需求 / 库存 /
    # 邀请码 / 审计；自注册的乡镇供货网络与门店数据保持不变。
    from ..seed.supply_seed import seed_supply_demo

    result = seed_supply_demo(force=True)
    # 对外返回全局门店数（含独立门店），与指挥台“全局 4 家”口径一致。
    result["stores"] = Store.query.count()
    seeded_store = Store.query.filter_by(code=store_code).first() if store_code else None
    seeded_supplier = (
        SupplySupplier.query.filter_by(name=supplier_name).first() if supplier_name else None
    )
    refreshed = resolve_scope(
        role=scope.role if scope else "supplier",
        store_id=seeded_store.id if seeded_store else None,
        supplier_id=seeded_supplier.id if seeded_supplier else None,
    )
    record_audit(
        actor=actor,
        action="reset_demo",
        scope=refreshed,
        object_type="demo",
        object_no="enterprise",
        detail="重置企业版演示数据：双邀请码、绑定关系、供货工作台与审计日志",
        commit=False,
    )
    db.session.commit()
    result["dashboard"] = get_dashboard(refreshed)
    return result


def supply_summary() -> dict:
    """给系统后台/演示重置提供轻量统计。"""
    return {
        "stores": Store.query.count(),
        "inventory": SupplyInventory.query.count(),
        "requests": SupplyRequest.query.count(),
    }
