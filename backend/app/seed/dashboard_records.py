"""Deterministic demo analysis history used by the dashboard.

The startup script calls this after database initialization. It intentionally
does not call OCR or an AI provider; it only creates representative database
rows so the dashboard is populated immediately after a reset.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from ..extensions import db
from ..models import AnalysisRecord, IngredientAnalysis, LabelCheck, User

SEED_MARKER = "dashboard_demo_v2"

# 14 天有起伏的演示记录：4,6,5,7,8,6,9,5,7,10,6,8,5,3（共 89 条）
# 今天只放 3 条、昨天 5 条，最近记录才能自然呈现“今天 + 昨天”的混合。
DAILY_COUNTS = [4, 6, 5, 7, 8, 6, 9, 5, 7, 10, 6, 8, 5, 3]

# 菜品、配料（2–5 种）、核查结论、OCR 来源、引用依据。
# 配料数量与来源刻意做成混合态，避免最近记录全部是“3 种配料 / 视觉模型”。
FOODS: list[tuple[str, list[str], str, str, list[str]]] = [
    ("香煎鸡胸藜麦饭", ["鸡胸肉", "西兰花", "藜麦", "橄榄油", "蒜"], "none_found", "dish_vision", ["中国食物成分表（第6版）", "GB 28050-2011"]),
    ("蓝莓酸奶燕麦杯", ["燕麦", "无糖酸奶", "蓝莓", "蜂蜜"], "none_found", "local_rapidocr", ["中国食物成分表（第6版）"]),
    ("牛油果全麦吐司", ["全麦吐司", "牛油果", "鸡蛋", "黑胡椒"], "needs_review", "dish_vision", ["GB 28050-2011", "中国居民膳食指南（2022）"]),
    ("番茄牛腩", ["牛腩", "番茄", "洋葱", "姜"], "needs_review", "local_rapidocr", ["中国食物成分表（第6版）"]),
    ("清蒸鲈鱼", ["鲈鱼", "姜", "葱", "蒸鱼豉油"], "none_found", "dish_vision", ["中国居民膳食指南（2022）", "GB 28050-2011"]),
    ("香菇青菜", ["香菇", "青菜", "蒜"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
    ("麻婆豆腐", ["豆腐", "猪肉末", "豆瓣酱", "花椒"], "needs_review", "local_rapidocr", ["GB 2760-2024"]),
    ("虾仁滑蛋", ["虾仁", "鸡蛋", "葱"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
    ("红烧肉", ["五花肉", "冰糖", "生抽", "姜"], "suspected", "local_rapidocr", ["中国居民膳食指南（2022）"]),
    ("炸鸡配可乐", ["鸡腿肉", "面包糠", "可乐", "食用油"], "suspected", "dish_vision", ["GB 28050-2011"]),
    ("青菜豆腐汤", ["青菜", "豆腐", "香菇"], "none_found", "local_rapidocr", ["中国食物成分表（第6版）"]),
    ("牛肉炒饭", ["牛肉", "米饭", "胡萝卜", "葱"], "needs_review", "dish_vision", ["中国食物成分表（第6版）"]),
    ("番茄鸡蛋面", ["西红柿", "鸡蛋", "面条"], "none_found", "local_rapidocr", ["GB 28050-2011"]),
    ("凉拌黄瓜", ["黄瓜", "蒜", "香油"], "none_found", "dish_vision", []),
    ("酸奶水果杯", ["酸奶", "草莓", "蓝莓"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
    ("西兰花炒虾仁", ["西兰花", "虾仁", "蒜", "橄榄油"], "none_found", "local_rapidocr", ["GB 28050-2011"]),
    ("南瓜小米粥", ["南瓜", "小米", "枸杞"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
    ("宫保鸡丁", ["鸡胸肉", "花生", "黄瓜", "干辣椒"], "suspected", "local_rapidocr", ["GB 2760-2024", "中国居民膳食指南（2022）"]),
    ("蒜蓉生菜", ["生菜", "蒜", "橄榄油"], "none_found", "dish_vision", []),
    ("三文鱼牛油果沙拉", ["三文鱼", "牛油果", "生菜", "圣女果", "橄榄油"], "none_found", "dish_vision", ["中国食物成分表（第6版）", "GB 28050-2011"]),
    ("酸辣土豆丝", ["土豆", "青椒", "干辣椒", "醋"], "needs_review", "local_rapidocr", ["GB 2760-2024"]),
    ("冬瓜排骨汤", ["排骨", "冬瓜", "姜", "葱"], "needs_review", "dish_vision", ["中国居民膳食指南（2022）"]),
    ("杂粮饭配鸡胸", ["糙米", "藜麦", "去皮鸡胸肉", "西兰花"], "none_found", "local_rapidocr", ["中国食物成分表（第6版）"]),
    ("香蕉燕麦奶昔", ["香蕉", "燕麦", "牛奶", "奇亚籽"], "none_found", "dish_vision", ["GB 28050-2011"]),
    ("蒜香烤鸡翅", ["鸡翅", "蒜", "蜂蜜", "生抽"], "suspected", "local_rapidocr", ["GB 2760-2024"]),
    ("清炒时蔬", ["荷兰豆", "胡萝卜", "木耳", "蒜"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
]

# 今天 / 昨天的最近记录固定为不同菜品、不同来源、不同配料数。
TODAY_OVERRIDES = {
    0: ("牛油果全麦吐司", ["全麦吐司", "牛油果", "鸡蛋", "黑胡椒"], "needs_review", "local_rapidocr", ["GB 28050-2011", "中国居民膳食指南（2022）"]),
    1: ("蓝莓酸奶燕麦杯", ["燕麦", "无糖酸奶", "蓝莓", "蜂蜜"], "none_found", "dish_vision", ["中国食物成分表（第6版）"]),
    2: ("香煎鸡胸藜麦饭", ["鸡胸肉", "西兰花", "藜麦", "橄榄油", "蒜"], "none_found", "dish_vision", ["中国食物成分表（第6版）", "GB 28050-2011"]),
}
YESTERDAY_OVERRIDES = {
    3: ("清蒸鲈鱼", ["鲈鱼", "姜", "葱", "蒸鱼豉油"], "none_found", "local_rapidocr", ["中国居民膳食指南（2022）"]),
    4: ("番茄牛腩", ["牛腩", "番茄", "洋葱", "姜"], "needs_review", "dish_vision", ["中国食物成分表（第6版）"]),
}

TODAY_TIMES = [time(8, 20), time(10, 5), time(11, 45)]
YESTERDAY_TIMES = [time(8, 10), time(12, 15), time(15, 30), time(18, 40), time(20, 10)]

SUMMARY = {
    "none_found": "配料表完整，未发现明显风险，可正常食用。",
    "needs_review": "AI 置信度较低，建议核对配料表与致敏原后再食用。",
    "suspected": "检测到高油高盐或疑似风险，建议人工复核并控制摄入。",
}


def _local_timezone():
    return datetime.now().astimezone().tzinfo or timezone(timedelta(hours=8))


def _to_utc_naive(local_dt: datetime) -> datetime:
    return local_dt.astimezone(timezone.utc).replace(tzinfo=None)


def _record_time(day_offset: int, index: int, day: date, local_tz) -> datetime:
    if day_offset == 0 and index < len(TODAY_TIMES):
        local_dt = datetime.combine(day, TODAY_TIMES[index], tzinfo=local_tz)
    elif day_offset == 1 and index < len(YESTERDAY_TIMES):
        local_dt = datetime.combine(day, YESTERDAY_TIMES[index], tzinfo=local_tz)
    else:
        hour = 9 + (index * 2 + day_offset) % 10
        minute = (index * 13 + day_offset * 7) % 60
        local_dt = datetime.combine(day, time(hour, minute), tzinfo=local_tz)
    return _to_utc_naive(local_dt)


def _food_for(day_offset: int, index: int):
    if day_offset == 0 and index in TODAY_OVERRIDES:
        return TODAY_OVERRIDES[index]
    if day_offset == 1 and index in YESTERDAY_OVERRIDES:
        return YESTERDAY_OVERRIDES[index]
    return FOODS[(day_offset * 9 + index) % len(FOODS)]


def seed_dashboard_records() -> dict:
    demo_username = "demo"
    user = User.query.filter_by(username=demo_username).first()
    if user is None:
        return {"created": 0, "total": 0, "message": "演示账号不存在，跳过仪表盘数据"}

    existing = AnalysisRecord.query.filter_by(note=SEED_MARKER).count()
    if existing:
        return {
            "created": sum(DAILY_COUNTS),
            "total": existing,
            "message": f"已有 {existing} 条仪表盘演示记录",
        }

    local_tz = _local_timezone()
    today = datetime.now(local_tz).date()
    created = 0
    for day_offset, count in enumerate(DAILY_COUNTS):
        # day_offset=0 是今天，13 是 14 天前。
        days_ago = 13 - day_offset
        day = today - timedelta(days=days_ago)
        for index in range(count):
            food, ingredients, overall, provider, citations = _food_for(days_ago, index)
            created_at = _record_time(days_ago, index, day, local_tz)
            record = AnalysisRecord(
                user_id=user.id,
                food_name=food,
                brand="",
                status="analyzed",
                data_source="real",
                analysis_mode="dish",
                ocr_provider=provider,
                overall_check=overall,
                summary=SUMMARY[overall],
                note=SEED_MARKER,
                is_demo=False,
                created_at=created_at,
                analyzed_at=created_at,
            )
            db.session.add(record)
            db.session.flush()

            db.session.add(
                IngredientAnalysis(
                    record_id=record.id,
                    mode="ai" if citations else "rule",
                    model="deepseek" if citations else None,
                    summary=SUMMARY[overall],
                    ingredients=[
                        {
                            "name": name,
                            "role": "main" if i < 2 else "auxiliary",
                            "explanation": "常见食材，按标签用量估算。",
                        }
                        for i, name in enumerate(ingredients)
                    ],
                    citations=citations,
                )
            )
            db.session.add(
                LabelCheck(
                    record_id=record.id,
                    ruleset_version="demo-seed-2026.12",
                    overall=overall,
                    items=[],
                    counts={
                        "pass": 4 if overall == "none_found" else 2,
                        "review": 2 if overall == "needs_review" else 0,
                        "suspected": 1 if overall == "suspected" else 0,
                    },
                    coverage={"seeded": True},
                )
            )
            created += 1

    user.display_name = "张三"
    db.session.commit()
    return {
        "created": created,
        "total": created,
        "message": f"已生成 {created} 条仪表盘演示记录",
    }
