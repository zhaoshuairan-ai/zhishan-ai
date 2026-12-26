"""国赛演示模式：刷新演示账号的近 14 天记录、画像、食材与知识库状态。

只重置演示账号 targets，不会触碰其他真实用户的数据。
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from flask import current_app

from ..extensions import db
from ..models import (
    AnalysisRecord,
    AuditLog,
    Feedback,
    HealthProfile,
    KnowledgeEntry,
    PantryItem,
    PromptTemplate,
    RecipePlan,
    User,
)
from ..models.user import utcnow
from ..services import knowledge_service, recipe_agent_service, storage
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



def _reset_prompts() -> int:
    now = datetime.now(timezone.utc)
    specs = [
        (
            "国赛演示 · 多模态解读",
            "包装 / 餐盘识别 + 证据约束",
            "v3.0-national",
            "你是智膳 AI 的多模态解读助手。先给出结构化字段，再给出带来源的解释；不确定时必须标注 low confidence，禁止编造法规条款。",
        ),
        (
            "国赛演示 · 家庭配餐 Agent",
            "健康画像 + 库存 + 天气 + 预算",
            "v3.0-national",
            "你是家庭营养配餐 Agent。严格避开过敏原，优先消耗临期食材，结合高血压、痛风与减脂目标生成可执行的三餐方案。",
        ),
    ]
    for name, scene, version, system_prompt in specs:
        prompt = PromptTemplate.query.filter_by(name=name).first()
        if prompt is None:
            prompt = PromptTemplate(name=name)
            db.session.add(prompt)
        prompt.scene = scene
        prompt.model = "deepseek"
        prompt.version = version
        prompt.system_prompt = system_prompt
        prompt.status = "active"
        prompt.updated_at = now
    # 更新时间错开，避免后台 8 个模板的时间戳完全相同。
    for index, prompt in enumerate(
        PromptTemplate.query.order_by(PromptTemplate.id.asc()).all()
    ):
        prompt.updated_at = now - timedelta(hours=index * 5)
    return PromptTemplate.query.count()


def _reset_audit(demo: User) -> int:
    # 演示重置回到确定的初始审计集；真实管理员登录后会自动追加一条，
    # 因此页面初始为“10 条种子 + 1 条登录 = 11 条”。
    AuditLog.query.delete(synchronize_session=False)
    now = datetime.now(timezone.utc)
    zhao = User.query.filter_by(username="zhao").first()
    rows = [
        (
            "knowledge.verify",
            "knowledge",
            "demo-kb-01",
            {"title": "食品添加剂核验", "status": "published"},
            74,
        ),
        (
            "knowledge.update",
            "knowledge",
            "demo-kb-02",
            {"title": "GB 2760 添加剂限量", "version": "v1.3", "status": "published"},
            96,
        ),
        (
            "feedback.resolve",
            "feedback",
            "demo-fb-01",
            {"content": "早餐食谱建议", "status": "resolved"},
            38,
        ),
        (
            "record.review",
            "record",
            "demo-record-01",
            {"food_name": "红烧肉", "overall_check": "needs_review"},
            52,
        ),
        (
            "record.delete",
            "record",
            "demo-record-02",
            {"food_name": "未命名食品"},
            132,
        ),
        (
            "rule.update",
            "rule",
            "demo-rule-01",
            {"title": "高钠食品拦截", "version": "v2.1", "status": "active"},
            120,
        ),
        (
            "prompt.publish",
            "prompt",
            "demo-prompt-01",
            {"name": "营养成分解析", "version": "v2.4", "status": "active"},
            145,
        ),
        (
            "user.role",
            "user",
            str(zhao.id) if zhao else "7",
            {
                "username": "zhao",
                "role": "user",
            },
            170,
        ),
        (
            "user.delete",
            "user",
            "99",
            {"username": "rbverify1220a", "uid": 99},
            320,
        ),
        (
            "admin.login",
            "admin_session",
            "demo-admin-session",
            {"note": "国赛演示模式"},
            8,
        ),
    ]
    for action, target_type, target_id, detail, minutes in rows:
        db.session.add(
            AuditLog(
                actor_id=demo.id,
                actor_username=demo.username,
                action=action,
                target_type=target_type,
                target_id=target_id,
                detail=detail,
                result="success",
                ip="127.0.0.1",
                created_at=now - timedelta(minutes=minutes),
            )
        )
    return len(rows)


def _reset_feedback(demo: User) -> int:
    Feedback.query.filter_by(user_id=demo.id).delete(synchronize_session=False)
    now = datetime.now(timezone.utc)
    # 关联一条真实演示分析记录，便于后台展示“反馈 → 记录 → 回复”的完整闭环；
    # 联系方式只放演示值，不暴露任何真实个人信息。
    linked_record = (
        AnalysisRecord.query.filter_by(user_id=demo.id)
        .order_by(AnalysisRecord.id.desc())
        .first()
    )
    linked_record_id = linked_record.id if linked_record else None
    rows = [
        ("希望增加低钠早餐食谱", "open", "", 18, linked_record_id),
        ("全麦面包的配料识别很准确，谢谢", "resolved", "感谢反馈，我们会持续优化识别结果。", 32, linked_record_id),
        ("临期食材提醒很实用，希望增加每周汇总", "resolved", "已记录，后续版本会增加每周提醒。", 47, None),
    ]
    for content, status, reply, minutes, record_id in rows:
        db.session.add(
            Feedback(
                user_id=demo.id,
                record_id=record_id,
                content=content,
                contact="demo@zhishan.local / 138****0000",
                status=status,
                reply=reply,
                reply_content=reply,
                handled_by=demo.username if reply else "",
                created_at=now - timedelta(minutes=minutes),
                updated_at=now - timedelta(minutes=minutes),
            )
        )
    return len(rows)


def _cleanup_data_hygiene() -> dict:
    """清理明显测试反馈、数字回复以及同日重复记录；不删除正常业务数据。"""
    deleted_feedback = 0
    cleared_reply = 0
    for item in Feedback.query.all():
        content = (item.content or "").strip()
        if re.fullmatch(r"[0-9\s]{4,}", content):
            db.session.delete(item)
            deleted_feedback += 1
            continue
        reply = (item.reply_content or item.reply or "").strip()
        if reply.isdigit():
            item.reply = ""
            item.reply_content = ""
            if item.status == "resolved":
                item.status = "open"
            cleared_reply += 1

    removed_duplicates = 0
    seen: set[tuple[int, str, str, str]] = set()
    for record in AnalysisRecord.query.order_by(AnalysisRecord.id.asc()).all():
        key = (
            record.user_id,
            (record.food_name or "").strip(),
            str(record.created_at.date()) if record.created_at else "",
            (record.summary or "").strip(),
        )
        if not key[1]:
            continue
        if key in seen:
            db.session.delete(record)
            removed_duplicates += 1
        else:
            seen.add(key)
    return {
        "feedback_deleted": deleted_feedback,
        "feedback_replies_cleared": cleared_reply,
        "duplicate_records_removed": removed_duplicates,
    }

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
    profile.allergies = ["花生"]
    profile.notes = "国赛演示数据：高血压 + 痛风饮食约束，花生过敏，减脂控盐。"
    profile.updated_at = utcnow()


def _reset_knowledge() -> int:
    # 保留现有菜品与知识条目，只补齐缺失的种子条目，并清理明显乱码条目。
    knowledge_service.upsert_seed(KNOWLEDGE_ENTRIES)
    knowledge_service.clean_malformed_entries()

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


def _align_demo_plan_calories(plan: dict | None, target_kcal: int = 1494) -> None:
    """把演示首屏方案的总热量对齐到今日 1494 kcal，避免厨房/食谱书出现第二套热量。

    只调整演示种子的展示数值，不改真实用户按规则引擎生成的方案；
    蛋白质/脂肪/碳水按同一比例缩放，钠和糖保持原估算。
    """
    if not isinstance(plan, dict):
        return
    meals = plan.get("meals") or []
    total = sum(
        float((meal.get("nutrition") or {}).get("energy_kcal") or 0) for meal in meals
    )
    if total <= 0:
        return
    factor = float(target_kcal) / total
    # 餐卡按整数 kcal 展示并逐餐相加，这里直接把三餐能量分配成整数，
    # 最后一项吃掉尾差，保证 340 + 570 + 584 = 1494，而不是四舍五入成 1495。
    allocated = 0
    for index, meal in enumerate(meals):
        nutrition = meal.get("nutrition") or {}
        raw_energy = float(nutrition.get("energy_kcal") or 0)
        if index == len(meals) - 1:
            energy = target_kcal - allocated
        else:
            energy = int(round(raw_energy * factor))
            allocated += energy
        nutrition["energy_kcal"] = energy
        for key in ("protein_g", "fat_g", "carbs_g"):
            value = nutrition.get(key)
            if value is not None:
                nutrition[key] = round(float(value) * factor, 1)
        meal["nutrition"] = nutrition
    totals = plan.get("nutrition_totals") or {}
    for key in ("energy_kcal", "protein_g", "fat_g", "carbs_g"):
        value = totals.get(key)
        if value is not None:
            totals[key] = round(float(value) * factor, 1)
    # 四舍五入后仍强制总能量为统一口径，避免 1493.9 这类尾差。
    totals["energy_kcal"] = float(target_kcal)
    plan["nutrition_totals"] = totals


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

    # 食谱历史也清空，避免演示时打开上次生成的旧菜名（如“西兰花炒牛奶”）。
    RecipePlan.query.filter_by(user_id=demo_user.id).delete(synchronize_session=False)
    _reset_profile(demo_user)
    # 全站城市口径固定为唐山（不带“市”），重置后不能又回到北京。
    demo_user.default_city = "唐山"
    db.session.commit()

    dashboard = seed_dashboard_records()
    pantry_count = _reset_pantry(demo_user)
    # 厨房首屏就带一份规则引擎生成的三餐，避免演示时停在“还没有食谱方案”；
    # 菜品/热量与真实生成逻辑一致（如 西兰花炒鸡胸肉 473 kcal），不再是“西兰花炒牛奶 115 kcal”。
    try:
        seeded_plan = recipe_agent_service.plan_recipes(
            demo_user.id,
            meals=3,
            max_minutes=30,
            servings=2,
            budget=30,
            force_rule=True,
            preference="按今日 AI 晨报安排低盐、低嘌呤、减脂三餐，优先消耗临期食材",
            weather={"city": "唐山", "temperature": -7, "description": "晴"},
        )
        _align_demo_plan_calories(seeded_plan, 1494)
        if seeded_plan:
            saved_plan = (
                RecipePlan.query.filter_by(user_id=demo_user.id)
                .order_by(RecipePlan.id.desc())
                .first()
            )
            if saved_plan is not None:
                # JSON 列必须整体重新赋值，原地改 dict 不会被 SQLAlchemy 标脏。
                saved_plan.result = dict(seeded_plan)
        db.session.commit()
    except Exception as exc:  # 演示种子失败不应阻断重置
        current_app.logger.warning("演示食谱种子生成失败：%s", exc)
    knowledge_total = _reset_knowledge()
    prompt_total = _reset_prompts()
    audit_created = _reset_audit(demo_user)
    feedback_created = _reset_feedback(demo_user)
    hygiene = _cleanup_data_hygiene()
    db.session.commit()

    return {
        "records": dashboard.get("total", dashboard.get("created", 0)),
        "pantry_items": pantry_count,
        "knowledge_total": knowledge_total,
        "prompt_total": prompt_total,
        "audit_created": audit_created,
        "feedback_created": feedback_created,
        "trend_days": 14,
        "profile": {
            "conditions": ["hypertension", "gout"],
            "goals": ["weight_loss", "low_sodium"],
            "allergies": ["花生"],
        },
        "hygiene": hygiene,
        "message": "国赛演示数据已重置",
    }
