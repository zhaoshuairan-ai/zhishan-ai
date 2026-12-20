"""天气文案统一工具。"""
from __future__ import annotations

import re


def _temp(weather: dict) -> float | None:
    try:
        return float(weather.get("temperature"))
    except (TypeError, ValueError):
        return None


def _desc(weather: dict) -> str:
    return str(weather.get("description") or "").strip()


def weather_city(weather: dict) -> str:
    return str(weather.get("city") or "").strip() or "当前位置"


def weather_sentence(weather: dict) -> str:
    city = weather_city(weather)
    value = _temp(weather)
    temp_text = f"{weather.get('temperature')}℃" if value is not None else ""
    desc = _desc(weather)
    # 兼容上游把「城市 + 温度」也塞进 description 的情况，避免出现
    # 「今日北京 12℃ 北京 12℃ 小雨」这样的重复天气。
    if desc:
        desc = re.sub(rf"^(?:今日|今天)?\s*{re.escape(city)}\s*", "", desc)
        desc = re.sub(r"^\s*[-+]?\d+(?:\.\d+)?\s*(?:℃|°C)\s*", "", desc)
    return f"今日{city} {temp_text}{(' ' + desc) if desc else ''}".strip()


def is_cold_weather(weather: dict) -> bool:
    value = _temp(weather)
    desc = _desc(weather)
    condition = str(weather.get("condition") or "")
    return (
        (value is not None and value <= 15)
        or condition == "snow"
        or bool(re.search(r"雪|降温|寒|冰|冻", desc))
    )


def is_hot_weather(weather: dict) -> bool:
    value = _temp(weather)
    desc = _desc(weather)
    return (value is not None and value >= 28) or bool(
        re.search(r"热|高温|闷热|酷暑", desc)
    )


def weather_trace_step(weather: dict) -> str:
    base = weather_sentence(weather)
    if is_cold_weather(weather):
        return f"天气与环境感知：{base}，气温偏低，已优先安排温热菜谱并注意保暖。"
    if is_hot_weather(weather):
        return f"天气与环境感知：{base}，天气偏热，已搭配清爽解腻菜品并提醒补水。"
    return f"天气与环境感知：{base}，已结合当前天气调整菜品搭配。"


def weather_summary_prefix(weather: dict) -> str:
    base = weather_sentence(weather)
    if is_cold_weather(weather):
        return f"{base}，天气偏冷，已为您优先安排暖胃热汤/炖菜。"
    if is_hot_weather(weather):
        return f"{base}，天气偏热，已为您多搭配清爽解腻菜品。"
    return f"{base}，已按当前天气调整菜品搭配。"


def _looks_like_weather_claim(sentence: str) -> bool:
    text = str(sentence or "").strip()
    if not text:
        return False
    if re.search(r"(?:^|今日|今天|当前|天气|气温).{0,18}?\d+(?:\.\d+)?\s*(?:℃|°C)", text):
        return True
    if re.search(r"天气(?:晴|阴|雨|雪|多云|炎热|寒冷|降温|变化)|已开启天气联动|天气联动", text):
        return True
    if re.search(r"(?:今日|今天|当前).{0,12}?(?:晴|阴天|小雨|中雨|大雨|雷阵雨|阵雨|雪|霾|多云|降温)", text):
        return True
    return False


def strip_weather_claims(text: object) -> str:
    raw = str(text or "")
    sentences = re.split(r"(?<=[。！？!?；;\n])", raw)
    cleaned = "".join(
        sentence for sentence in sentences if not _looks_like_weather_claim(sentence)
    )
    cleaned = re.sub(r"已开启天气联动[^。；;]*[。；;]?", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


def sanitize_summary(summary: object, weather: dict) -> str:
    cleaned = strip_weather_claims(summary)
    return f"{weather_summary_prefix(weather)}{(' ' + cleaned) if cleaned else ''}".strip()


def sanitize_trace(lines: list | None, weather: dict) -> list[str]:
    source = []
    for line in lines or []:
        text = str(line)
        if not text.strip():
            continue
        if text.startswith("天气与环境感知") or text.startswith("天气联动"):
            continue
        if _looks_like_weather_claim(text):
            continue
        source.append(text)
    return [weather_trace_step(weather), *source]


__all__ = [
    "weather_city",
    "weather_sentence",
    "is_cold_weather",
    "is_hot_weather",
    "weather_trace_step",
    "weather_summary_prefix",
    "sanitize_summary",
    "sanitize_trace",
]
