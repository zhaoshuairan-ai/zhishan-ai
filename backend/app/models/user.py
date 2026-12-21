"""用户与会话令牌。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    # 个人资料：只允许账号本人修改昵称/称呼/联系方式，角色、用户名和绑定关系不在此列。
    real_name: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    avatar: Mapped[str] = mapped_column(Text, nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    default_city: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    family_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False, index=True)  # user | admin
    # 企业版账号身份：门店 / 供货商；管理员使用 role=admin，不写入 supply_role。
    # 这三个字段由指挥台或邀请码绑定流程维护，前端 query 参数不能覆盖。
    supply_role: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    # 尚未完成企业绑定时，仅记录用户主动选择的入口（store/supplier），不等于企业角色。
    enterprise_portal: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    store_id: Mapped[int | None] = mapped_column(
        ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("supply_suppliers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("families.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sessions = relationship("AuthSession", back_populates="user", cascade="all, delete-orphan")
    records = relationship("AnalysisRecord", back_populates="user", cascade="all, delete-orphan")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name or self.username,
            "real_name": self.real_name or self.display_name or self.username,
            "avatar": self.avatar or "",
            "phone": self.phone or "",
            "email": self.email,
            "default_city": self.default_city or "",
            "family_name": self.family_name or "",
            "note": self.note or "",
            "is_demo": bool(self.is_demo),
            "is_active": bool(self.is_active),
            "role": self.role,
            "supply_role": self.supply_role,
            "enterprise_portal": self.enterprise_portal,
            "store_id": self.store_id,
            "supplier_id": self.supplier_id,
            "family_id": self.family_id,
            "created_at": self.created_at.isoformat() + "Z" if self.created_at else None,
        }


class AuthSession(db.Model):
    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    user = relationship("User", back_populates="sessions")
