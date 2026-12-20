"""过敏原 / 忌口名称统一。"""
from __future__ import annotations

ALLERGEN_LABELS = {
    "peanut": "花生",
    "peanuts": "花生",
    "tree nut": "坚果",
    "tree nuts": "坚果",
    "nut": "坚果",
    "nuts": "坚果",
    "almond": "杏仁",
    "almonds": "杏仁",
    "cashew": "腰果",
    "cashews": "腰果",
    "walnut": "核桃",
    "walnuts": "核桃",
    "pistachio": "开心果",
    "pine nut": "松子",
    "pine nuts": "松子",
    "sesame": "芝麻",
    "milk": "牛奶",
    "dairy": "乳制品",
    "lactose": "乳糖",
    "cheese": "奶酪",
    "yogurt": "酸奶",
    "butter": "黄油",
    "egg": "鸡蛋",
    "eggs": "鸡蛋",
    "gluten": "麸质",
    "wheat": "小麦",
    "soy": "大豆",
    "soya": "大豆",
    "soybean": "大豆",
    "seafood": "海鲜",
    "fish": "鱼",
    "shrimp": "虾",
    "crab": "蟹",
    "shellfish": "贝类",
    "oyster": "牡蛎",
    "squid": "鱿鱼",
    "octopus": "章鱼",
    "mustard": "芥末",
    "celery": "芹菜",
    "lupin": "羽扇豆",
    "sulphite": "亚硫酸盐",
    "sulfite": "亚硫酸盐",
    "corn": "玉米",
    "mushroom": "蘑菇",
    "beef": "牛肉",
    "pork": "猪肉",
    "chicken": "鸡肉",
    "lamb": "羊肉",
    "tomato": "番茄",
    "potato": "土豆",
    "carrot": "胡萝卜",
    "onion": "洋葱",
    "garlic": "大蒜",
    "broccoli": "西兰花",
    "spinach": "菠菜",
    "rice": "大米",
    "noodle": "面条",
    "bread": "面包",
    "honey": "蜂蜜",
    "chocolate": "巧克力",
    "coffee": "咖啡",
    "tea": "茶",
}


def normalize_allergen_name(raw: object) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    return ALLERGEN_LABELS.get(text.lower(), text)


def normalize_allergy_list(values: object) -> list[str]:
    if not isinstance(values, (list, tuple)):
        return []
    result: list[str] = []
    for value in values:
        name = normalize_allergen_name(value)
        if name and name not in result:
            result.append(name)
    return result


__all__ = ["ALLERGEN_LABELS", "normalize_allergen_name", "normalize_allergy_list"]
