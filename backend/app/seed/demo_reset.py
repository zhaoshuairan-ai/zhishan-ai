"""国赛演示模式：刷新演示账号的近 14 天记录、画像、食材与知识库状态。

只重置演示账号 targets，不会触碰其他真实用户的数据。
"""
from __future__ import annotations

from datetime import date, timedelta

from flask import current_app

from ..extensions import db
from ..models import AnalysisRecord, HealthProfile, KnowledgeEntry, PantryItem, User
from ..models.user import utcnow
from ..services import knowledge_service, storage
from ..utils.errors import ForbiddenError, NotFoundError
from .dashboard_records import seed_dashboard_records
from .knowledge_seed import KNOWLEDGE_ENTRIES


def _target_demo_user(current_user: User) -> User:
    username = current_app.config.get("DEMO_USERNAME", "demo")
    demo = User.query.filter_by(username=username).first()
    if demo is None:
        raise NotFoundError("演示账号不存在，请先初始化数据库")

    if current_user.id != demo.id and getattr(current_user, "role", "") != "admin":
        raise ForbiddenError("国赛演示模式仅对演示账号或管理员开放")
    return demo


def _reset_pantry(user: User) -> int:
    PantryItem.query.filter_by(user_id=user.id).delete(synchronize_session=False)

    today = date.today()
    rows = [
        ("鸡胸肉", "meat", 1.5, "斤", 2, "高蛋白主菜，优先消耗"),
        ("西兰花", "vegetable", 1, "颗", 3, "临期蔬菜，优先安排"),
        ("番茄", "vegetable", 2, "个", 7, "新鲜食材"),
        ("鸡蛋", "egg_dairy", 6, "枚", 14, "日常蛋白质来源"),
        ("牛奶", "egg_dairy", 2, "盒", 5, "冷藏保存"),
        ("燕麦", "staple", 1, "袋", 45, "早餐主食"),
    ]
    for name, category, quantity, unit, days, note in rows:
        db.session.add(
            PantryItem(
                user_id=user.id,
                name=name,
                category=category,
                quantity=quantity,
                unit=unit,
                purchased_at=today - timedelta(days=2),
                expires_at=today + timedelta(days=days),
                note=note,
            )
        )
    return len(rows)


def _reset_profile(user: User) -> None:
    profile = HealthProfile.query.filter_by(user_id=user.id).first()
    if profile is None:
        profile = HealthProfile(user_id=user.id)
        db.session.add(profile)

    profile.conditions = ["hypertension", "gout"]
    profile.goals = ["weight_loss", "low_sodium"]
    profile.allergies = ["peanut"]
    profile.notes = "国赛演示数据：高血压 + 痛风饮食约束，花生过敏，减脂控盐。"
    profile.updated_at = utcnow()


def _reset_knowledge() -> int:
    # 保留现有菜品与知识条目，只补齐缺失的种子条目。
    knowledge_service.upsert_seed(KNOWLEDGE_ENTRIES)

    # 演示环境保证 C 端可见内容完整；不删除任何知识条目。
    KnowledgeEntry.query.update(
        {
            KnowledgeEntry.status: "published",
            KnowledgeEntry.verification_status: "verified",
        },
        synchronize_session=False,
    )
    db.session.commit()
    return KnowledgeEntry.query.count()


def reset_demo_data(current_user: User) -> dict:
    demo_user = _target_demo_user(current_user)

    # 记录：只清理演示账号的历史记录，避免趋势图混入旧日期。
    records = AnalysisRecord.query.filter_by(user_id=demo_user.id).all()
    stored_names: list[str] = []
    for record in records:
        if record.image is not None:
            stored_names.append(record.image.stored_name)
        db.session.delete(record)
    db.session.flush()

    for stored_name in stored_names:
        try:
            storage.delete_image(stored_name)
        except Exception:
            current_app.logger.warning("演示模式清理图片失败：%s", stored_name)

    _reset_profile(demo_user)
    db.session.commit()

    dashboard = seed_dashboard_records()
    pantry_count = _reset_pantry(demo_user)
    knowledge_total = _reset_knowledge()
    db.session.commit()

    return {
        "records": dashboard.get("total", dashboard.get("created", 0)),
        "pantry_items": pantry_count,
        "knowledge_total": knowledge_total,
        "trend_days": 14,
        "profile": {
            "conditions": ["hypertension", "gout"],
            "goals": ["weight_loss", "low_sodium"],
            "allergies": ["peanut"],
        },
        "message": "国赛演示数据已重置",
    }
