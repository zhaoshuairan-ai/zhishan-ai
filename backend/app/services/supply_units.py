"""标准食材库的采购单位与标准计量换算。

单位只能从本模块的白名单中选取；门店提交时后端会重新计算标准 kg 量，
不信任前端传入的换算系数。这样门店可以按条/盒/袋报货，库存、供货商备货、
批次溯源与统计仍统一落到 kg。
"""
from __future__ import annotations

import re

# 标准食材库允许出现的采购单位。新增单位必须同时补充到 UNIT_TO_KG。
ALLOWED_UNITS = ("kg", "斤", "箱", "袋", "桶", "瓶", "盒", "份", "个", "把", "条", "只")

# 粗略标准换算，仅用于把采购单位落到 kg 计量口径；带鱼/鲳鱼等按实际规格另配。
UNIT_TO_KG = {
    "kg": 1.0,
    "斤": 0.5,
    "箱": 6.0,
    "袋": 25.0,
    "桶": 5.0,
    "瓶": 0.5,
    "盒": 0.6,
    "份": 0.5,
    "个": 0.06,
    "把": 0.4,
    "条": 0.5,
    "只": 0.5,
}

CATEGORY_UNITS: dict[str, dict[str, float]] = {
    "vegetable": {"kg": 1.0},
    "fruit": {"kg": 1.0},
    "meat": {"kg": 1.0},
    "seafood": {"kg": 1.0},
    "egg_dairy": {"箱": 6.0, "盒": 0.6, "个": 0.06, "kg": 1.0},
    "staple": {"袋": 25.0, "kg": 1.0},
    "bean": {"kg": 1.0, "盒": 0.3},
    "condiment": {"瓶": 0.5, "桶": 5.0, "kg": 1.0},
    "other": {"份": 0.5, "盒": 0.6, "个": 0.06, "kg": 1.0},
}

CATEGORY_PRIMARY = {
    "vegetable": "kg",
    "fruit": "kg",
    "meat": "kg",
    "seafood": "kg",
    "egg_dairy": "箱",
    "staple": "袋",
    "bean": "kg",
    "condiment": "瓶",
    "other": "份",
}

# 具体标准食材的规格配置。条/只的 kg 系数按单条均重维护。
ITEM_SPECS: dict[str, dict] = {
    "鲳鱼": {
        "primary": "kg",
        "units": {"kg": 1.0, "条": 0.45},
        "spec_note": "约400-500g/条",
    },
    "鲈鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.6}, "spec_note": "约500-700g/条"},
    "黄花鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.3}, "spec_note": "约250-350g/条"},
    "鲫鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.35}, "spec_note": "约300-400g/条"},
    "鲤鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 1.2}, "spec_note": "约1-1.4kg/条"},
    "草鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 1.5}, "spec_note": "约1.3-1.8kg/条"},
    "带鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.5}, "spec_note": "约400-600g/条"},
    "鲅鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.8}, "spec_note": "约700-900g/条"},
    "多宝鱼": {"primary": "kg", "units": {"kg": 1.0, "条": 0.8}, "spec_note": "约700-900g/条"},
    "鸡蛋": {
        "primary": "盒",
        "units": {"盒": 0.6, "个": 0.06, "箱": 6.0, "kg": 1.0},
        "spec_note": "约10枚/盒，55-65g/枚",
    },
    "鸭蛋": {
        "primary": "盒",
        "units": {"盒": 0.7, "个": 0.07, "箱": 7.0, "kg": 1.0},
        "spec_note": "约10枚/盒，65-75g/枚",
    },
    "鹌鹑蛋": {
        "primary": "盒",
        "units": {"盒": 0.3, "个": 0.01, "箱": 3.0, "kg": 1.0},
        "spec_note": "约30枚/盒，约10g/枚",
    },
    "东北大米": {"primary": "袋", "units": {"袋": 25.0, "kg": 1.0}, "spec_note": "25kg/袋"},
    "大米": {"primary": "袋", "units": {"袋": 25.0, "kg": 1.0}, "spec_note": "25kg/袋"},
    "面粉": {"primary": "袋", "units": {"袋": 25.0, "kg": 1.0}, "spec_note": "25kg/袋"},
    "低脂牛奶": {
        "primary": "箱",
        "units": {"箱": 6.0, "盒": 0.5, "kg": 1.0},
        "spec_note": "约12盒/箱，250ml/盒",
    },
    "牛奶": {
        "primary": "箱",
        "units": {"箱": 6.0, "盒": 0.5, "kg": 1.0},
        "spec_note": "约12盒/箱，250ml/盒",
    },
    "豆腐": {"primary": "盒", "units": {"盒": 0.3, "kg": 1.0}, "spec_note": "约300g/盒"},
}

WHOLE_FISH_PATTERN = re.compile(r"鲳鱼|鲈鱼|黄花鱼|鲫鱼|鲤鱼|草鱼|带鱼|鲅鱼|多宝鱼")


def _known_spec(name: str) -> dict | None:
    clean = (name or "").strip()
    if clean in ITEM_SPECS:
        return ITEM_SPECS[clean]
    # 兼容“鲜鸡蛋/土鸡蛋”等库存名，仍落到同一套标准单位。
    if "鸡蛋" in clean and "皮蛋" not in clean:
        return ITEM_SPECS["鸡蛋"]
    if "鸭蛋" in clean and "咸鸭蛋" not in clean:
        return ITEM_SPECS["鸭蛋"]
    if "鹌鹑蛋" in clean:
        return ITEM_SPECS["鹌鹑蛋"]
    # 兼容“冷冻鲳鱼/鲜鲈鱼”等库存名，保证同一 SKU 的条/kg 换算一致。
    for key, spec in ITEM_SPECS.items():
        if len(key) >= 2 and key in clean:
            return spec
    return None


def is_standard_ingredient(name: str) -> bool:
    """名称命中标准食材规格库时，不应再作为自定义食材进入待审核队列。"""
    return _known_spec(name) is not None


def unit_spec(name: str, category: str) -> dict:
    """返回某标准食材允许的单位、主单位、换算系数与规格说明。"""
    category = category if category in CATEGORY_UNITS else "other"
    units = dict(CATEGORY_UNITS[category])
    primary = CATEGORY_PRIMARY[category]
    spec_note = ""
    known = _known_spec(name)
    if known:
        # 具体 SKU 的配置就是完整白名单，不与分类默认单位合并，避免整鱼被塞进“盒”。
        units = dict(known["units"])
        primary = known["primary"]
        spec_note = known.get("spec_note", "")
    elif WHOLE_FISH_PATTERN.search(name or ""):
        # 未逐一维护的整鱼：仍允许按条，但采用保守均重。
        units.update({"kg": 1.0, "条": 0.5})
        spec_note = "整鱼按实际规格过秤"
    return {
        "primary_unit": primary,
        "unit_options": [
            {"unit": unit, "kg_per_unit": round(factor, 4)}
            for unit, factor in units.items()
        ],
        "unit_factors": {unit: round(factor, 4) for unit, factor in units.items()},
        "spec_note": spec_note,
        "standard_unit": "kg",
    }


def resolve_unit(
    name: str,
    category: str,
    requested_unit: str | None,
    *,
    custom: bool = False,
) -> tuple[str, float, str]:
    """校验采购单位并返回 (采购单位, kg 系数, 标准单位)。

    标准食材只允许标准库配置的单位；自定义食材也必须落在全局白名单内，
    禁止通过自由文本写入新单位。
    """
    spec = unit_spec(name, category)
    unit = str(requested_unit or spec["primary_unit"]).strip()[:20]
    if not unit:
        unit = spec["primary_unit"]
    if unit not in ALLOWED_UNITS:
        raise ValueError(f"采购单位「{unit}」不在标准食材库允许范围内")
    if custom:
        return unit, float(UNIT_TO_KG.get(unit, 1.0)), "kg"
    factor = spec["unit_factors"].get(unit)
    if factor is None:
        allowed = " / ".join(item["unit"] for item in spec["unit_options"])
        raise ValueError(f"「{name}」仅支持标准库单位：{allowed}")
    return unit, float(factor), "kg"


def standard_quantity(quantity: float, factor: float) -> float:
    return round(max(0.0, float(quantity) * float(factor)), 3)


def inventory_standard_quantity(
    name: str, category: str, available: float, unit: str | None
) -> float:
    """把供货库存数量换算到 kg，用于与要货标准量比较。"""
    if not unit or unit == "kg":
        return round(float(available), 3)
    spec = unit_spec(name, category)
    factor = spec["unit_factors"].get(unit)
    if factor is None:
        factor = UNIT_TO_KG.get(unit, 1.0)
    return round(float(available) * factor, 3)


def standard_to_inventory_quantity(
    name: str, category: str, standard_qty: float, unit: str | None
) -> float:
    """把 kg 标准量换回库存自身的单位，用于扣减箱/袋库存。"""
    if not unit or unit == "kg":
        return round(float(standard_qty), 3)
    spec = unit_spec(name, category)
    factor = spec["unit_factors"].get(unit)
    if factor is None:
        factor = UNIT_TO_KG.get(unit, 1.0)
    return round(float(standard_qty) / max(factor, 0.0001), 3)
