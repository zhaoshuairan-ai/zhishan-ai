"""健康画像提示：勾选症状后生成一句可执行的饮食提醒。"""
from __future__ import annotations

from flask import current_app

from ..utils.allergen import normalize_allergy_list
from ..utils.weather import weather_sentence

# 产品固定首句：先说明“围绕画像约束”，再给具体调整，避免模型泛泛而谈。
HEALTH_TIP_PREFIX = "严格围绕您的健康画像约束（少盐、少油、少加工肉）："
_LEGACY_PREFIXES = (
    "AI 助理已同步您的健康画像：",
    "AI 助理已同步您的健康画像:",
    "未来食谱规划将",
)


def _with_required_prefix(text: str) -> str:
    """把模型输出收敛为统一首句，兼容旧缓存与旧提示词。"""
    clean = (text or "").strip()
    if clean.startswith(HEALTH_TIP_PREFIX):
        return clean
    for prefix in _LEGACY_PREFIXES:
        if clean.startswith(prefix):
            clean = clean[len(prefix):].lstrip("，,：: ")
    return f"{HEALTH_TIP_PREFIX}{clean}"

CONDITION_LABELS = {
    "hypertension": "高血压",
    "diabetes": "糖尿病",
    "gout": "痛风",
    "pregnancy": "孕期",
    "kidney": "肾病",
}
GOAL_LABELS = {
    "fat_loss": "减脂",
    "low_sodium": "控盐",
    "low_sugar": "控糖",
    "high_protein": "高蛋白",
    "balanced": "均衡饮食",
}


def _weather_text(payload: dict) -> str:
    weather = payload.get("weather")
    if not isinstance(weather, dict) or not weather:
        return ""
    # 前端天气还在同步或已降级时，不把占位文案写进健康洞察。
    if weather.get("temperature") in (None, ""):
        return ""
    description = str(weather.get("description") or "")
    if not description or any(word in description for word in ("正在", "暂不可用")):
        return ""
    return weather_sentence(weather)


def _fallback(payload: dict) -> str:
    conditions = payload.get("conditions") or []
    goals = payload.get("goals") or []
    allergies = normalize_allergy_list(payload.get("allergies") or [])
    weather_text = _weather_text(payload)
    points: list[str] = []
    if "hypertension" in conditions:
        points.append("控盐≤5g，少酱油和加工肉")
    if "gout" in conditions:
        points.append("少浓汤、内脏和酒精")
    if "diabetes" in conditions:
        points.append("主食粗细搭配，避开含糖饮料")
    if "pregnancy" in conditions:
        points.append("食材彻底加热，避开酒精和生食")
    if "kidney" in conditions:
        points.append("蛋白质和钾按医生建议执行")
    if allergies:
        points.append("每餐避开花生等过敏原" if allergies == ["花生"] else f"每餐避开{'、'.join(allergies[:4])}")
    if "fat_loss" in goals or "weight_loss" in goals:
        points.append("优先蒸煮，主食一拳、蛋白一掌")
    if "low_sodium" in goals and "hypertension" not in conditions:
        points.append("默认少盐少酱料")
    if "high_protein" in goals:
        points.append("每餐一份优质蛋白")
    if "balanced" in goals and not points:
        points.append("主食、蔬菜和蛋白质按比例搭配")
    if not points:
        return ""
    # 只保留 3 个最关键的约束，避免首段堆成 5–6 个分句后占三四行。
    body = "；".join(points[:3])
    suffix = f"（{weather_text}）" if weather_text else ""
    return f"{HEALTH_TIP_PREFIX}食谱将{body}{suffix}。"


def _prompt(payload: dict) -> str:
    conditions = payload.get("conditions") or []
    goals = payload.get("goals") or []
    allergies = normalize_allergy_list(payload.get("allergies") or [])
    notes = str(payload.get("notes") or "").strip()
    condition_text = "、".join(CONDITION_LABELS.get(item, item) for item in conditions) or "无"
    goal_text = "、".join(GOAL_LABELS.get(item, item) for item in goals) or "无"
    allergy_text = "、".join(allergies[:10]) or "无"
    weather_text = _weather_text(payload)
    return (
        "你是家庭营养助理。请根据以下健康画像，用一句中文提醒用户未来食谱规划会如何调整。"
        "只输出一句 45–110 字的建议，不要诊断疾病，不要编造医学结论，不要使用 Markdown。"
        "如果涉及肾病、孕期或严重疾病，提醒用户以医生意见为准。\n"
        f"健康状况：{condition_text}\n饮食目标：{goal_text}\n过敏/忌口：{allergy_text}\n补充说明：{notes or '无'}\n"
        f"当前天气：{weather_text or '未提供'}\n"
        "如果提供了天气，必须自然带到当前城市与天气对食谱冷热、汤菜或补水的影响，且天气现象必须与给定描述一致。\n"
        f"首句必须原样以“{HEALTH_TIP_PREFIX}”开头，然后再写具体调整；不要使用“AI 助理已同步”或“未来食谱规划将”开头。"
    )


def generate(payload: dict) -> dict:
    conditions = payload.get("conditions") or []
    goals = payload.get("goals") or []
    allergies = payload.get("allergies") or []
    notes = str(payload.get("notes") or "").strip()
    if not conditions and not goals and not allergies and not notes:
        return {"tip": "", "source": "empty"}
    fallback = _fallback(payload)
    try:
        from .assistant_service import _chat

        raw = _chat(
            [
                {"role": "system", "content": _prompt(payload)},
                {"role": "user", "content": "请生成健康画像同步提示。"},
            ]
        )
        tip = _with_required_prefix((raw or "").strip().strip("。")) + "。"
        weather_text = _weather_text(payload)
        weather = payload.get("weather") if isinstance(payload.get("weather"), dict) else {}
        city = str(weather.get("city") or "").strip()
        description = str(weather.get("description") or "").strip()
        if weather_text and (city not in tip or description not in tip):
            # 模型偶尔忽略天气约束，这里补一句确定性的天气关联，保证切换城市后洞察可见。
            tip = tip.rstrip("。；; ") + f"；结合{weather_text}调整今日冷热与汤菜搭配。"
        if 10 <= len(tip) <= 260:
            return {"tip": tip, "source": "ai"}
    except Exception:
        pass
    return {"tip": fallback, "source": "rule"}


__all__ = ["generate"]
