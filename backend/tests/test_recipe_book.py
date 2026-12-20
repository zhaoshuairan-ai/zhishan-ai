"""家庭菜谱库 → 今日排餐联动接口测试。"""
from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import register_user


def _auth(client, username="recipe_book_tester"):
    token = register_user(client, username=username)
    return {"Authorization": f"Bearer {token}"}


def _add_pantry(client, auth, name="黄瓜", category="vegetable"):
    return client.post(
        "/api/pantry",
        headers=auth,
        json={
            "name": name,
            "category": category,
            "quantity": 2,
            "unit": "份",
            "purchased_at": date.today().isoformat(),
            "expires_at": (date.today() + timedelta(days=3)).isoformat(),
            "note": "",
        },
    )


def _dish(name="拍黄瓜", meal_type="午餐", ingredients=None, allergens=None):
    return {
        "name": name,
        "meal_type": meal_type,
        "ingredients": ingredients
        or [
            {"name": "黄瓜", "amount": "1 根"},
            {"name": "蒜", "amount": "2 瓣"},
            {"name": "生抽", "amount": "1 勺"},
        ],
        "steps": ["黄瓜拍碎切段。", "加蒜末、生抽拌匀。"],
        "nutrition": {"energy_kcal": 96, "protein_g": 3.2, "fat_g": 4.1, "carbs_g": 12.6, "sodium_mg": 620, "sugar_g": 5},
        "tips": "少盐更清爽。",
        "allergens": allergens or ["芝麻"],
        "icon": "🥒",
        "purine": "low",
    }


def test_add_dish_creates_plan_and_replaces_same_meal(client):
    auth = _auth(client)
    _add_pantry(client, auth)
    first = client.post("/api/recipes/add-dish", headers=auth, json=_dish())
    assert first.status_code == 201, first.get_json()
    plan = first.get_json()["data"]
    assert plan["plan_id"] > 0
    assert plan["mode"] == "manual_dish"
    assert plan["meals"][0]["meal_type"] == "午餐"
    assert plan["meals"][0]["name"] == "拍黄瓜"
    assert plan["replaced"] is False
    cucumber = next(item for item in plan["meals"][0]["ingredients"] if item["name"] == "黄瓜")
    assert cucumber["from_pantry"] is True
    assert plan["meals"][0]["missing"] == []

    second = client.post(
        "/api/recipes/add-dish",
        headers=auth,
        json={
            **_dish(
                name="西红柿炒鸡蛋",
                ingredients=[
                    {"name": "西红柿", "amount": "2 个"},
                    {"name": "鸡蛋", "amount": "3 个"},
                    {"name": "盐", "amount": "少许"},
                ],
                allergens=["鸡蛋"],
            ),
            "plan_id": plan["plan_id"],
        },
    )
    assert second.status_code == 201, second.get_json()
    replaced = second.get_json()["data"]
    assert replaced["plan_id"] == plan["plan_id"]
    assert replaced["replaced"] is True
    assert replaced["meal_index"] == 0
    assert len(replaced["meals"]) == 1
    assert replaced["meals"][0]["name"] == "西红柿炒鸡蛋"
    assert len(replaced["meals"][0]["missing"]) == 2


def test_add_dish_allergy_guard_and_snack_append(client):
    auth = _auth(client)
    client.put("/api/health-profile", headers=auth, json={"allergies": ["花生"]})
    blocked = client.post(
        "/api/recipes/add-dish",
        headers=auth,
        json=_dish(
            name="宫保鸡丁",
            ingredients=[
                {"name": "鸡胸肉", "amount": "200g"},
                {"name": "花生米", "amount": "50g"},
                {"name": "干辣椒", "amount": "5 个"},
            ],
            allergens=["花生"],
        ),
    )
    assert blocked.status_code == 400
    assert "过敏" in (blocked.get_json().get("message") or "")

    client.put("/api/health-profile", headers=auth, json={"allergies": []})
    created = client.post("/api/recipes/add-dish", headers=auth, json=_dish(meal_type="早餐"))
    assert created.status_code == 201, created.get_json()
    plan = created.get_json()["data"]
    appended = client.post(
        "/api/recipes/add-dish",
        headers=auth,
        json={
            **_dish(
                name="紫菜蛋花汤",
                meal_type="加餐",
                ingredients=[
                    {"name": "紫菜", "amount": "5g"},
                    {"name": "鸡蛋", "amount": "1 个"},
                    {"name": "盐", "amount": "少许"},
                ],
                allergens=["鸡蛋", "海鲜"],
            ),
            "plan_id": plan["plan_id"],
        },
    )
    assert appended.status_code == 201, appended.get_json()
    result = appended.get_json()["data"]
    assert result["plan_id"] == plan["plan_id"]
    assert result["replaced"] is False
    assert [meal["meal_type"] for meal in result["meals"]] == ["早餐", "加餐"]
