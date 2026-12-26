"""企业版「智膳云供」：门店、供货库存与要货协同数据。"""
from __future__ import annotations

import json
import math
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .user import utcnow

SUPPLY_CATEGORIES = {
    "vegetable": "蔬菜",
    "fruit": "水果",
    "meat": "肉禽",
    "seafood": "水产",
    "egg_dairy": "蛋奶",
    "staple": "主食",
    "bean": "豆制品",
    "condiment": "调味料",
    "other": "其他",
}

REQUEST_STATUS = {
    "pending": "待接单",
    "accepted": "已接单",
    "allocating": "配货中",
    "shipped": "已发货",
    "received": "已签收",
}

INVITE_TYPES = {
    "store": "门店邀请码",
    "supplier": "供货商邀请码",
}

BINDING_REQUEST_STATUS = {
    "pending": "待总部审批",
    "approved": "已通过",
    "rejected": "已驳回",
    "withdrawn": "已撤回",
}

BINDING_REQUEST_TYPES = {
    "unbind": "解绑当前供货网络",
    "adjust": "调整绑定关系",
}

# 三端模式由总部终审；双端模式在没有指挥台的部署里由供货网络 Owner 终审。
# 供货网络也没有 Owner 时，门店可在无未完成订单/锁定批次的前提下自助解绑。
BINDING_APPROVAL_MODES = {
    "command": "三端模式 · 总部终审",
    "supplier_owner": "双端模式 · 供货商 Owner 终审",
}

BINDING_REVIEW_ROLES = {
    "admin": "总部指挥台",
    "supplier_owner": "供货网络 Owner",
    "store_self_service": "门店自助",
}

AUDIT_ACTIONS = {
    "login": "登录",
    "view_dashboard": "查看看板",
    "view_order": "查看要货单",
    "view_store": "查看门店",
    "view_batch": "查看批次",
    "create_invite": "生成邀请码",
    "refresh_invite": "重置邀请码",
    "revoke_invite": "作废邀请码",
    "register_enterprise": "注册企业账号",
    "join_store": "绑定门店",
    "join_supplier": "绑定供货网络",
    "bind_enterprise": "账号绑定企业",
    "assign_enterprise": "指挥台分配企业身份",
    "request_unbind": "申请解绑",
    "withdraw_unbind_request": "撤回解绑申请",
    "approve_unbind_request": "通过解绑申请",
    "reject_unbind_request": "驳回解绑申请",
    "comment_binding_request": "提交绑定处理意见",
    "update_binding_approval_mode": "切换绑定审批模式",
    "self_service_unbind": "门店自助解绑",
    "force_unbind": "总部强制解绑",
    "review_custom_ingredient": "审核自定义食材",
    "update_profile": "更新个人资料",
    "update_contact": "更新联系资料",
    "apply_store_binding": "申请门店绑定",
    "approve_store_binding": "同意门店绑定",
    "reject_store_binding": "拒绝门店绑定",
    "cancel_store_binding": "撤销门店绑定申请",
    "unbind_store": "移除门店绑定",
    "create_request": "提交要货",
    "update_request": "修改要货",
    "withdraw_request": "撤回要货",
    "accept_request": "确认接单",
    "allocate_request": "确认配货",
    "ship_request": "发货",
    "update_logistics": "补录物流信息",
    "receive_request": "门店签收",
    "update_inventory": "修改库存效期",
    "forbidden": "越权拦截",
    "reset_demo": "重置演示数据",
}

URGENCY_LABELS = {
    "normal": "普通",
    "urgent": "加急",
}

STOCK_STATUS = {
    "sufficient": "库存充足",
    "low": "库存偏低",
    "shortage": "缺货",
}

# 缺货替代建议：保持与门店菜谱食材同一套口语名称，优先推荐同品类、可冷链替代的食材。
SUBSTITUTE_RULES = {
    "菠菜": ["油菜", "小白菜", "上海青"],
    "巴沙鱼柳": ["龙利鱼柳", "鳕鱼柳"],
    "西红柿": ["圣女果", "番茄罐头"],
    "鲜鸡蛋": ["鸭蛋", "鹌鹑蛋"],
    "上海青": ["油菜", "小白菜"],
    "低脂牛奶": ["全脂牛奶", "豆奶"],
    "冷鲜鸡胸肉": ["冷鲜鸡腿肉", "猪里脊"],
    "东北大米": ["珍珠米", "长粒香米"],
    "西兰花": ["菜花", "芥蓝"],
}


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value else None


def _json_list(raw: str | None) -> list:
    try:
        value = json.loads(raw or "[]")
        return value if isinstance(value, list) else []
    except (TypeError, ValueError):
        return []


class SupplySupplier(db.Model):
    """企业版供货商主体：邀请码、有效期与门店绑定关系。"""

    __tablename__ = "supply_suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    # 乡镇直连模式：注册供货商账号即该网络 Owner；历史演示网络允许为空（兼容旧库）。
    owner_user_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    invite_code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    contact_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    address: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    # 供货商联系资料：网络 ID、绑定门店关系由邀请码/指挥台维护。
    service_hours: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    supply_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unbind_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    unbind_reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # 空值表示沿用部署配置 SUPPLY_BINDING_APPROVAL_MODE，便于无指挥台部署整体切换。
    approval_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="", index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    stores = relationship("Store", back_populates="supplier", lazy="select")

    @property
    def invite_valid(self) -> bool:
        return bool(
            self.status == "active"
            and self.invite_code
            and self.invite_expires_at
            and self.invite_expires_at > utcnow().replace(tzinfo=None)
        )

    def to_public(self, *, stores: list["Store"] | None = None) -> dict:
        bound = stores if stores is not None else list(self.stores)
        return {
            "id": self.id,
            "name": self.name,
            "network_name": self.name,
            "owner_user_id": self.owner_user_id,
            "invite_code": self.invite_code,
            "invite_expires_at": _iso(self.invite_expires_at),
            "invite_valid": self.invite_valid,
            "invite_status": "valid" if self.invite_valid else "expired",
            "invite_status_label": "有效" if self.invite_valid else "已过期",
            "contact_name": self.contact_name,
            "phone": self.phone,
            "address": self.address,
            "service_hours": self.service_hours or "",
            "supply_note": self.supply_note or "",
            "unbind_requested_at": _iso(self.unbind_requested_at),
            "unbind_reason": self.unbind_reason or "",
            "approval_mode": self.approval_mode or "",
            "status": self.status,
            "bound_store_count": len(bound),
            "bound_stores": [store.to_public() for store in bound],
            "bound_store_names": [store.name for store in bound],
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyInvite(db.Model):
    """门店 / 供货商双邀请码，支持有效期、次数与一次性开关。"""

    __tablename__ = "supply_invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True, index=True)
    code_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    max_uses: Mapped[int] = mapped_column(nullable=False, default=0)
    single_use: Mapped[bool] = mapped_column(nullable=False, default=False)
    used_count: Mapped[int] = mapped_column(nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    supplier = relationship("SupplySupplier", lazy="joined")

    @property
    def is_expired(self) -> bool:
        return bool(
            self.expires_at and self.expires_at <= utcnow().replace(tzinfo=None)
        )

    @property
    def remaining_uses(self) -> int | None:
        if self.max_uses <= 0:
            return None
        return max(0, self.max_uses - self.used_count)

    @property
    def usage_label(self) -> str:
        return "不限次数" if self.max_uses <= 0 else f"{self.used_count}/{self.max_uses}"

    @property
    def is_valid(self) -> bool:
        return bool(
            self.status == "active"
            and not self.is_expired
            and (self.max_uses <= 0 or self.used_count < self.max_uses)
        )

    @property
    def status_label(self) -> str:
        if self.status == "revoked":
            return "已作废"
        if self.is_expired:
            return "已过期"
        if self.max_uses > 0 and self.used_count >= self.max_uses:
            return "已用完"
        return "有效"

    @property
    def remaining_time_label(self) -> str:
        if not self.expires_at:
            return "长期有效"
        diff = self.expires_at - utcnow().replace(tzinfo=None)
        if diff.total_seconds() <= 0:
            return "已过期"
        days = math.ceil(diff.total_seconds() / 86400)
        if days <= 1:
            hours = max(1, math.ceil(diff.total_seconds() / 3600))
            return f"剩余 {hours} 小时"
        return f"剩余 {days} 天"

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "code_type": self.code_type,
            "code_type_label": INVITE_TYPES.get(self.code_type, self.code_type),
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier.name if self.supplier else "",
            "network_name": self.supplier.name if self.supplier else "",
            "label": self.label,
            "expires_at": _iso(self.expires_at),
            "is_expired": self.is_expired,
            "max_uses": self.max_uses,
            "single_use": self.single_use,
            "used_count": self.used_count,
            "remaining_uses": self.remaining_uses,
            "usage_label": "不限次数" if self.max_uses <= 0 else f"{self.used_count}/{self.max_uses}",
            "remaining_time_label": self.remaining_time_label,
            "status": self.status,
            "status_label": self.status_label,
            "is_valid": self.is_valid,
            "last_used_at": _iso(self.last_used_at),
            "revoked_at": _iso(self.revoked_at),
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyInviteUse(db.Model):
    """邀请码核销记录，用于审计与次数统计。"""

    __tablename__ = "supply_invite_uses"

    id: Mapped[int] = mapped_column(primary_key=True)
    invite_id: Mapped[int] = mapped_column(
        ForeignKey("supply_invites.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    code_type: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    store_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    store_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    supplier_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    supplier_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    user_id: Mapped[int | None] = mapped_column(nullable=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    used_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    invite = relationship("SupplyInvite", lazy="joined")


class SupplyAuditLog(db.Model):
    """企业版操作审计：登录、查看、绑定、接单、发货、签收、邀请码与库存变更。"""

    __tablename__ = "supply_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="", index=True)
    role_label: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    store_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    store_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    supplier_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    supplier_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    action_label: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    object_type: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    object_id: Mapped[int | None] = mapped_column(nullable=True)
    object_no: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    result: Mapped[str] = mapped_column(String(20), nullable=False, default="success", index=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ip: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    user_agent: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role,
            "role_label": self.role_label,
            "store_id": self.store_id,
            "store_name": self.store_name,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "action": self.action,
            "action_label": self.action_label,
            "object_type": self.object_type,
            "object_id": self.object_id,
            "object_no": self.object_no,
            "result": self.result,
            "detail": self.detail,
            "ip": self.ip,
            "user_agent": self.user_agent or "",
            "created_at": _iso(self.created_at),
        }


class Store(db.Model):
    """企业版模拟门店。"""

    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    address: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    manager: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    # 门店联系资料：名称、编码和绑定网络由邀请码/指挥台维护，不允许前端直接改。
    display_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    business_hours: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    receiving_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    unbind_requested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    unbind_reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    supplier_bound_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("SupplySupplier", back_populates="stores", lazy="joined")

    def to_public(
        self,
        *,
        open_requests: int = 0,
        urgent_requests: int = 0,
        received_today: int = 0,
    ) -> dict:
        supplier = self.supplier
        return {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "address": self.address,
            "manager": self.manager,
            "phone": self.phone,
            "display_note": self.display_note or "",
            "business_hours": self.business_hours or "",
            "receiving_note": self.receiving_note or "",
            "unbind_requested_at": _iso(self.unbind_requested_at),
            "unbind_reason": self.unbind_reason or "",
            "status": self.status,
            "supplier_id": self.supplier_id,
            "supplier_name": supplier.name if supplier else "",
            "supplier_bound_at": _iso(self.supplier_bound_at),
            "collaboration_status": "bound" if supplier else "unbound",
            "collaboration_status_label": "已绑定供货商" if supplier else "未绑定供货商",
            "open_requests": open_requests,
            "urgent_requests": urgent_requests,
            "received_today": received_today,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyStoreApplication(db.Model):
    """门店 → 供货网络的直连申请；由供货商 Owner 审批，无需指挥台。

    ST 邀请码走即时绑定，不生成申请；SUP 邀请码或搜索供货商时生成申请，
    供货商同意后才写 stores.supplier_id，避免未经同意的单方面绑定。
    """

    __tablename__ = "supply_store_applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invite_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_invites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    message: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    review_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    applied_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    store = relationship("Store", lazy="joined")
    supplier = relationship("SupplySupplier", lazy="joined")
    invite = relationship("SupplyInvite", lazy="joined")

    @property
    def status_label(self) -> str:
        return {
            "pending": "待供货商确认",
            "approved": "已同意",
            "rejected": "已拒绝",
            "cancelled": "已撤销",
        }.get(self.status, self.status)

    def to_public(self) -> dict:
        store = self.store
        supplier = self.supplier
        return {
            "id": self.id,
            "store_id": self.store_id,
            "store_name": store.name if store else "",
            "store_code": store.code if store else "",
            "store_address": store.address if store else "",
            "store_manager": store.manager if store else "",
            "store_phone": store.phone if store else "",
            "supplier_id": self.supplier_id,
            "supplier_name": supplier.name if supplier else "",
            "invite_id": self.invite_id,
            "invite_code": self.invite.code if self.invite else "",
            "status": self.status,
            "status_label": self.status_label,
            "message": self.message,
            "review_note": self.review_note,
            "applied_by_user_id": self.applied_by_user_id,
            "reviewed_by_user_id": self.reviewed_by_user_id,
            "created_at": _iso(self.created_at),
            "reviewed_at": _iso(self.reviewed_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyBindingRequest(db.Model):
    """门店 / 供货商发起的解绑或调整绑定申请。

    默认三端模式由总部指挥台终审；双端模式由供货网络 Owner 终审。
    提交申请只写入本表，不改变 stores.supplier_id，历史订单、库存与
    审计也不随申请清空。供货商处理意见只留痕，不改变审批状态。
    """

    __tablename__ = "supply_binding_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    requester_role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    requester_user_id: Mapped[int | None] = mapped_column(nullable=True, index=True)
    requester_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    requester_phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    store_id: Mapped[int | None] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=True, index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    request_type: Mapped[str] = mapped_column(String(20), nullable=False, default="unbind")
    reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    # 提交时的审批模式快照；切换模式时会同步尚未处理的申请，避免状态文案与审批入口错位。
    approval_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="command", index=True)
    review_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    reviewed_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    reviewer_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    reviewer_role: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    # 供货商处理意见/异议备注：只留痕，不参与通过/驳回判定。
    supplier_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    supplier_noted_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    supplier_noted_by_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    supplier_noted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    before_binding: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    after_binding: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    store = relationship("Store", lazy="joined")
    supplier = relationship("SupplySupplier", lazy="joined")

    @property
    def status_label(self) -> str:
        if self.status == "pending" and self.approval_mode == "supplier_owner":
            return "待供货商 Owner 审批"
        return BINDING_REQUEST_STATUS.get(self.status, self.status)

    @property
    def approval_mode_label(self) -> str:
        return BINDING_APPROVAL_MODES.get(self.approval_mode, self.approval_mode)

    @property
    def request_type_label(self) -> str:
        return BINDING_REQUEST_TYPES.get(self.request_type, self.request_type)

    def to_public(self) -> dict:
        phone = self.requester_phone or ""
        masked_phone = f"{phone[:3]}****{phone[-4:]}" if len(phone) >= 7 else phone
        return {
            "id": self.id,
            "request_no": self.request_no,
            "requester_role": self.requester_role,
            "requester_role_label": "门店" if self.requester_role == "store" else "供货商",
            "requester_user_id": self.requester_user_id,
            "requester_name": self.requester_name,
            "requester_phone_masked": masked_phone,
            "store_id": self.store_id,
            "store_name": self.store.name if self.store else "",
            "store_code": self.store.code if self.store else "",
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier.name if self.supplier else "",
            "request_type": self.request_type,
            "request_type_label": self.request_type_label,
            "reason": self.reason,
            "status": self.status,
            "status_label": self.status_label,
            "approval_mode": self.approval_mode,
            "approval_mode_label": self.approval_mode_label,
            "review_note": self.review_note,
            "reviewed_by_user_id": self.reviewed_by_user_id,
            "reviewer_name": self.reviewer_name,
            "reviewer_role": self.reviewer_role,
            "reviewer_role_label": BINDING_REVIEW_ROLES.get(self.reviewer_role, self.reviewer_role),
            "supplier_note": self.supplier_note,
            "supplier_noted_by_user_id": self.supplier_noted_by_user_id,
            "supplier_noted_by_name": self.supplier_noted_by_name,
            "supplier_noted_at": _iso(self.supplier_noted_at),
            "before_binding": self.before_binding,
            "after_binding": self.after_binding,
            "created_at": _iso(self.created_at),
            "reviewed_at": _iso(self.reviewed_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyInventory(db.Model):
    """供货商在门店侧的可配货库存。"""

    __tablename__ = "supply_inventory"

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(100), nullable=False, default="华北优鲜供应链")
    ingredient_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="other", index=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    reserved_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    available_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg")
    unit_price: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    min_stock: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    batch_no: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    trace_origin: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    trace_code: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    expiry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    store = relationship("Store", lazy="joined")

    @property
    def stock_status(self) -> str:
        if self.available_quantity <= 0:
            return "shortage"
        if self.available_quantity <= self.min_stock:
            return "low"
        return "sufficient"

    @property
    def days_to_expiry(self) -> int | None:
        if not self.expiry_at:
            return None
        return (self.expiry_at - utcnow().replace(tzinfo=None)).days

    @property
    def freshness_status(self) -> str:
        days = self.days_to_expiry
        if days is None:
            return "unknown"
        if days < 0:
            return "expired"
        if days <= 3:
            return "near_expiry"
        return "fresh"

    def to_public(self) -> dict:
        stock_status = self.stock_status
        return {
            "id": self.id,
            "store_id": self.store_id,
            "store_name": self.store.name if self.store else "",
            "supplier_name": self.supplier_name,
            "ingredient_name": self.ingredient_name,
            "category": self.category,
            "category_label": SUPPLY_CATEGORIES.get(self.category, self.category),
            "quantity": round(self.quantity, 2),
            "reserved_quantity": round(self.reserved_quantity, 2),
            "available_quantity": round(self.available_quantity, 2),
            "unit": self.unit,
            "unit_price": round(self.unit_price, 2),
            "min_stock": round(self.min_stock, 2),
            "batch_no": self.batch_no,
            "trace_origin": self.trace_origin,
            "trace_code": self.trace_code,
            "expiry_at": _iso(self.expiry_at),
            "days_to_expiry": self.days_to_expiry,
            "freshness_status": self.freshness_status,
            "freshness_label": {
                "expired": "已过期",
                "near_expiry": "临期批次",
                "fresh": "效期正常",
                "unknown": "未登记效期",
            }.get(self.freshness_status, "未登记效期"),
            "stock_status": stock_status,
            "stock_status_label": STOCK_STATUS.get(stock_status, stock_status),
            "stock_ratio": round(
                max(0.0, min(1.0, self.available_quantity / self.quantity)) if self.quantity else 0, 3
            ),
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class SupplyRequest(db.Model):
    """门店要货需求与供货商配货记录。"""

    __tablename__ = "supply_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True
    )
    inventory_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_inventory.id", ondelete="SET NULL"), nullable=True, index=True
    )
    ingredient_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    # 标准食材库 vs 门店自定义录入；自定义必须标记待审核，不能伪装成标准 SKU。
    ingredient_source: Mapped[str] = mapped_column(String(20), nullable=False, default="standard", index=True)
    ingredient_review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="approved", index=True
    )
    ingredient_review_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    ingredient_reviewed_by_user_id: Mapped[int | None] = mapped_column(nullable=True)
    ingredient_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False, default=1)
    # 门店采购单位（条/盒/袋等）；standard_* 始终保留 kg 标准量，供库存/溯源/统计使用。
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg")
    standard_unit: Mapped[str] = mapped_column(String(20), nullable=False, default="kg")
    unit_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1)
    standard_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    allocated_standard_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    # 总部强制解绑后，原网络仍需继续处理未完成单；该标记用于提示“待重新分配”。
    reassign_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    expected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    expected_ship_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    urgency: Mapped[str] = mapped_column(String(20), nullable=False, default="normal", index=True)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(100), nullable=False, default="华北优鲜供应链")
    supplier_quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    batch_no: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    trace_origin: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    trace_code: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    batch_expiry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    knowledge_refs: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    substitute_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    shortage_reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    stock_status: Mapped[str] = mapped_column(String(20), nullable=False, default="sufficient")
    carrier: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    tracking_no: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    estimated_arrival_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    shipping_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    packed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # 门店验收记录：只做签收留痕，不参与订单状态机与库存扣减规则。
    receipt_temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    receipt_temperature_status: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    receipt_diff_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    receipt_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")

    store = relationship("Store", lazy="joined")
    inventory = relationship("SupplyInventory", lazy="joined")

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "request_no": self.request_no,
            "store_id": self.store_id,
            "store_name": self.store.name if self.store else "",
            "store_code": self.store.code if self.store else "",
            "inventory_id": self.inventory_id,
            "ingredient_name": self.ingredient_name,
            "category": self.category,
            "category_label": SUPPLY_CATEGORIES.get(self.category, self.category),
            "ingredient_source": self.ingredient_source or "standard",
            "ingredient_source_label": "自定义录入" if self.ingredient_source == "custom" else "标准食材库",
            "ingredient_review_status": self.ingredient_review_status or "approved",
            "ingredient_review_status_label": {
                "pending": "待总部审核",
                "approved": "已通过",
                "rejected": "已驳回",
            }.get(self.ingredient_review_status or "approved", self.ingredient_review_status),
            "ingredient_review_note": self.ingredient_review_note or "",
            "ingredient_reviewed_at": _iso(self.ingredient_reviewed_at),
            "quantity": round(self.quantity, 2),
            "unit": self.unit,
            "purchase_unit": self.unit,
            "standard_unit": self.standard_unit or "kg",
            "unit_factor": round(self.unit_factor or 1, 4),
            "standard_quantity": round(
                self.standard_quantity
                if self.standard_quantity is not None and self.standard_quantity > 0
                else self.quantity * (self.unit_factor or 1),
                3,
            ),
            "allocated_standard_quantity": round(self.allocated_standard_quantity or 0, 3),
            "reassign_required": bool(self.reassign_required),
            "expected_at": _iso(self.expected_at),
            "expected_ship_at": _iso(self.expected_ship_at),
            "urgency": self.urgency,
            "urgency_label": URGENCY_LABELS.get(self.urgency, self.urgency),
            "note": self.note,
            "status": self.status,
            "status_label": REQUEST_STATUS.get(self.status, self.status),
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "supplier_quantity": round(self.supplier_quantity, 2) if self.supplier_quantity is not None else None,
            "batch_no": self.batch_no,
            "trace_origin": self.trace_origin,
            "trace_code": self.trace_code,
            "batch_expiry_at": _iso(self.batch_expiry_at or (self.inventory.expiry_at if self.inventory else None)),
            "days_to_expiry": (
                (self.batch_expiry_at - utcnow().replace(tzinfo=None)).days
                if self.batch_expiry_at
                else (self.inventory.days_to_expiry if self.inventory else None)
            ),
            "near_expiry": bool(
                (self.batch_expiry_at or (self.inventory.expiry_at if self.inventory else None))
                and 0
                <= (
                    (self.batch_expiry_at or self.inventory.expiry_at)
                    - utcnow().replace(tzinfo=None)
                ).days
                <= 3
            ),
            "knowledge_refs": _json_list(self.knowledge_refs),
            "substitute_name": self.substitute_name,
            "shortage_reason": self.shortage_reason,
            "stock_status": self.stock_status,
            "stock_status_label": STOCK_STATUS.get(self.stock_status, self.stock_status),
            "carrier": self.carrier,
            "tracking_no": self.tracking_no,
            "estimated_arrival_at": _iso(self.estimated_arrival_at),
            "shipping_note": self.shipping_note,
            "logistics_label": (
                f"{self.carrier} · {self.tracking_no}" if self.carrier or self.tracking_no else "待填写物流"
            ),
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "accepted_at": _iso(self.accepted_at),
            "packed_at": _iso(self.packed_at),
            "shipped_at": _iso(self.shipped_at),
            "received_at": _iso(self.received_at),
            "receipt_temperature": (
                round(self.receipt_temperature, 1) if self.receipt_temperature is not None else None
            ),
            "receipt_temperature_status": self.receipt_temperature_status or "",
            "receipt_temperature_status_label": {
                "normal": "温控正常",
                "abnormal": "温控异常",
            }.get(self.receipt_temperature_status or "", "未记录温控"),
            "receipt_diff_quantity": round(self.receipt_diff_quantity or 0, 2),
            "receipt_note": self.receipt_note or "",
        }
