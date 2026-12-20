# -*- coding: utf-8 -*-
"""Generate the family recipe catalog from the dish nutrition database.

The nutrition numbers come from backend/app/data/dish_database.json (the same
source as 智膳智库), while ingredients / steps / health metadata are curated
here so the 3D recipe book can show actionable recipes, not just calorie cards.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "backend" / "app" / "data" / "dish_database.json"
OUTPUT = ROOT / "frontend" / "src" / "data" / "recipeCatalog.ts"

SPECIALS = [
    {
        "name": "麻辣鸡块",
        "aliases": ["辣子鸡块", "川味麻辣鸡", "麻辣鸡"],
        "category": "家常菜",
        "groups": ["家常菜"],
        "icon": "🍗",
        "calories_per_100g": 235,
        "protein_per_100g": 18.5,
        "fat_per_100g": 15.5,
        "carbs_per_100g": 5.5,
        "typical_portion_g": 200,
        "health_tip": "鸡肉提供优质蛋白，但麻辣做法油盐偏重；胃炎、高血压人群少放辣椒和盐，鸡皮可去皮减少脂肪。",
        "tip": "干辣椒和花椒用小火煸香即可，火大容易发苦。",
        "ingredients": [
            ["鸡腿肉", "400g"], ["干辣椒", "10个"], ["花椒", "1小勺"], ["姜", "4片"],
            ["蒜", "4瓣"], ["生抽", "1汤勺"], ["料酒", "1汤勺"], ["白糖", "1小勺"],
            ["食用油", "2汤勺"], ["熟芝麻", "1小勺"],
        ],
        "steps": [
            "鸡腿肉切小块，加料酒、生抽、姜片腌 15 分钟。",
            "锅里放食用油，中小火把鸡块煸到表面微黄，盛出。",
            "留底油，下干辣椒、花椒、姜蒜小火煸出香味。",
            "倒回鸡块，加生抽和白糖翻炒均匀。",
            "撒上熟芝麻即可出锅。",
        ],
        "allergens": ["鸡肉", "大豆", "芝麻"],
        "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium",
        "spicy": True, "stomach": False,
    },
    {
        "name": "红烧狮子头",
        "aliases": ["狮子头", "红烧肉丸", "扬州狮子头"],
        "category": "家常菜",
        "groups": ["家常菜"],
        "icon": "🍡",
        "calories_per_100g": 290,
        "protein_per_100g": 13.5,
        "fat_per_100g": 23.0,
        "carbs_per_100g": 6.5,
        "typical_portion_g": 200,
        "health_tip": "肉丸脂肪较高，减脂期控制份量；多配青菜，少用油炸，可改蒸后炖。",
        "tip": "肉糜顺一个方向搅上劲，狮子头才松软不散。",
        "ingredients": [
            ["猪肉末", "400g"], ["荸荠", "80g"], ["鸡蛋", "1个"], ["姜末", "1小勺"],
            ["生抽", "2汤勺"], ["老抽", "1小勺"], ["料酒", "1汤勺"], ["淀粉", "1汤勺"],
            ["小葱", "2根"], ["青菜", "200g"], ["食用油", "2汤勺"], ["清水", "500ml"],
        ],
        "steps": [
            "猪肉末加荸荠碎、鸡蛋、姜末、生抽和淀粉，顺一个方向搅上劲。",
            "手上蘸水，把肉糜团成四个大丸子。",
            "锅里刷油，把丸子煎到表面定型。",
            "加生抽、老抽、料酒和清水，小火炖 25 分钟。",
            "放入青菜再煮 2 分钟，收汁后撒葱花。",
        ],
        "allergens": ["猪肉", "鸡蛋", "大豆"],
        "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high",
        "spicy": False, "stomach": False,
    },
    {
        "name": "拍黄瓜",
        "aliases": ["凉拌黄瓜", "蒜泥拍黄瓜", "蓑衣黄瓜"],
        "category": "凉菜",
        "groups": ["家常菜"],
        "icon": "🥒",
        "calories_per_100g": 31.6,
        "protein_per_100g": 1.0,
        "fat_per_100g": 2.1,
        "carbs_per_100g": 3.8,
        "typical_portion_g": 200,
        "health_tip": "清爽低热量，适合减脂；花生过敏者一定去掉花生碎，高血压人群少放盐。",
        "tip": "黄瓜先用刀背拍裂再切段，比直接切片更入味。",
        "ingredients": [
            ["黄瓜", "2根"], ["蒜", "4瓣"], ["生抽", "1汤勺"], ["香醋", "1汤勺"],
            ["香油", "1小勺"], ["白糖", "1小勺"], ["小米椒", "2个"], ["熟花生碎", "1汤勺"], ["盐", "适量"],
        ],
        "steps": [
            "黄瓜洗净拍裂，切成小段，加少许盐腌 10 分钟后倒掉水分。",
            "蒜切末，小米椒切圈，和生抽、香醋、白糖、香油调成料汁。",
            "把料汁淋在黄瓜上拌匀。",
            "撒上熟花生碎，现拌现吃。",
        ],
        "allergens": ["花生", "芝麻", "大豆"],
        "purine": "low", "sodium": "medium", "sugar": "low", "fat": "low",
        "spicy": False, "stomach": False,
    },
    {
        "name": "水煮肉",
        "aliases": ["水煮肉片", "水煮滑肉", "川味水煮肉"],
        "category": "家常菜",
        "groups": ["家常菜", "汤羹"],
        "icon": "🌶️",
        "calories_per_100g": 187,
        "protein_per_100g": 9.8,
        "fat_per_100g": 14.2,
        "carbs_per_100g": 6.1,
        "typical_portion_g": 200,
        "health_tip": "肉片嫩滑，但红油和豆瓣酱钠高；痛风/高尿酸人群少吃，搭配蔬菜、少喝汤汁。",
        "tip": "肉片下锅后别急着搅，定型再滑散才不容易碎。",
        "ingredients": [
            ["猪里脊", "300g"], ["豆芽", "200g"], ["干辣椒", "8个"], ["花椒", "1小勺"],
            ["豆瓣酱", "1汤勺"], ["姜", "3片"], ["蒜", "4瓣"], ["生抽", "1汤勺"],
            ["料酒", "1汤勺"], ["淀粉", "1汤勺"], ["食用油", "2汤勺"], ["清水", "600ml"],
        ],
        "steps": [
            "猪里脊切薄片，加料酒、生抽和淀粉抓匀腌 10 分钟。",
            "豆芽焯水后铺在大碗底部。",
            "锅里少油炒香豆瓣酱、姜蒜，加清水煮开。",
            "把肉片一片片下锅，滑散煮到变色。",
            "连汤倒进碗里，撒干辣椒和花椒，淋一勺热油。",
        ],
        "allergens": ["猪肉", "大豆"],
        "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high",
        "spicy": True, "stomach": False,
    },
    {
        "name": "驴肉火烧",
        "aliases": ["保定驴肉火烧", "河间驴肉火烧"],
        "category": "主食",
        "groups": ["主食"],
        "icon": "🥙",
        "calories_per_100g": 280,
        "protein_per_100g": 13.6,
        "fat_per_100g": 10.4,
        "carbs_per_100g": 33.5,
        "typical_portion_g": 200,
        "health_tip": "驴肉高蛋白，火烧碳水足；减脂期可以只吃半个火烧，多配一份蔬菜。",
        "tip": "卤驴肉切薄片，夹入烤热的火烧，淋少许卤汁更香。",
        "ingredients": [
            ["驴肉", "300g"], ["火烧", "4个"], ["青椒", "1个"], ["香菜", "2根"],
            ["卤料包", "1包"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["姜", "3片"], ["清水", "1L"],
        ],
        "steps": [
            "驴肉冷水下锅焯水，洗净浮沫。",
            "加卤料包、生抽、老抽、姜和清水，小火卤 1.5 小时。",
            "捞出驴肉放凉后切薄片，青椒和香菜切碎。",
            "火烧烤热后剖开，夹入驴肉、青椒和香菜，淋一点卤汁。",
        ],
        "allergens": ["麸质", "大豆"],
        "purine": "medium", "sodium": "high", "sugar": "low", "fat": "medium",
        "spicy": False, "stomach": False,
    },
]

DETAILS = {
    "西红柿炒鸡蛋": {
        "icon": "🍅", "aliases": ["番茄炒蛋", "番茄炒鸡蛋"],
        "ingredients": [["西红柿", "2个"], ["鸡蛋", "3个"], ["小葱", "1根"], ["盐", "适量"], ["白糖", "1小勺"], ["食用油", "1汤勺"]],
        "steps": ["鸡蛋打散，热锅少油炒到刚凝固就盛出。", "西红柿切块下锅炒软，炒出汁水。", "加盐和少许白糖调味。", "倒回鸡蛋翻炒均匀，撒葱花出锅。"],
        "tip": "西红柿炒出汁后再回鸡蛋，味道更浓。",
        "allergens": ["鸡蛋"], "purine": "low", "sodium": "low", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "红烧肉": {
        "icon": "🥘", "aliases": ["红烧五花肉", "家常红烧肉"],
        "ingredients": [["五花肉", "500g"], ["冰糖", "20g"], ["生抽", "2汤勺"], ["老抽", "1汤勺"], ["料酒", "2汤勺"], ["姜", "4片"], ["八角", "1个"], ["桂皮", "1小段"], ["清水", "600ml"]],
        "steps": ["五花肉切块，冷水下锅焯水后捞出。", "锅里放少许油和冰糖，小火炒出糖色。", "下五花肉翻炒上色，加生抽、老抽、料酒、姜和香料。", "倒热水没过肉，小火焖 40 分钟，最后大火收汁。"],
        "tip": "想减少油脂，可先煸出部分肥油再炖。",
        "allergens": ["猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "兰州拉面": {
        "icon": "🍜", "aliases": ["兰州牛肉面", "牛肉拉面", "拉面"],
        "ingredients": [["拉面", "300g"], ["牛肉", "150g"], ["白萝卜", "150g"], ["香菜", "2根"], ["蒜苗", "2根"], ["辣椒油", "1汤勺"], ["盐", "适量"], ["牛骨汤", "1L"]],
        "steps": ["牛肉提前炖熟切片，白萝卜切片煮软。", "拉面按包装说明煮熟，捞进大碗。", "浇上滚烫的牛骨汤，放牛肉和萝卜。", "加香菜、蒜苗和一勺辣椒油。"],
        "tip": "汤底本身有咸味，盐先少放，尝过再补。",
        "allergens": ["麸质", "牛肉"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": True, "stomach": False,
    },
    "黄焖鸡米饭": {
        "icon": "🍛", "aliases": ["黄焖鸡饭", "黄焖鸡"],
        "ingredients": [["鸡腿肉", "400g"], ["香菇", "80g"], ["青椒", "1个"], ["土豆", "150g"], ["米饭", "2碗"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["冰糖", "10g"], ["姜", "3片"], ["清水", "500ml"]],
        "steps": ["鸡腿肉切块焯水，香菇和土豆切块。", "锅里放冰糖炒色，下鸡块翻炒。", "加生抽、老抽、姜、香菇、土豆和清水，小火焖 20 分钟。", "放青椒收汁，连汤汁一起浇在米饭上。"],
        "tip": "土豆切大块一点，焖久也不容易化。",
        "allergens": ["鸡肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": False, "stomach": False,
    },
    "清炒西兰花": {
        "icon": "🥦", "aliases": ["蒜蓉西兰花", "白灼西兰花"],
        "ingredients": [["西兰花", "1颗"], ["蒜", "3瓣"], ["盐", "适量"], ["食用油", "1汤勺"], ["淀粉", "1小勺"]],
        "steps": ["西兰花切小朵，用淡盐水泡洗干净。", "沸水焯 30 秒，捞出沥干。", "热锅少油，下蒜末炒香。", "倒西兰花大火快炒，加盐和少许水淀粉，断生即出锅。"],
        "tip": "焯水时间别长，颜色翠绿、口感更脆。",
        "allergens": [], "purine": "low", "sodium": "low", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "宫保鸡丁": {
        "icon": "🍗", "aliases": ["宫爆鸡丁", "宫保鸡丁盖饭"],
        "ingredients": [["鸡胸肉", "300g"], ["花生米", "50g"], ["干辣椒", "6个"], ["花椒", "1小勺"], ["葱", "2根"], ["姜", "3片"], ["蒜", "3瓣"], ["生抽", "1汤勺"], ["醋", "1汤勺"], ["白糖", "1小勺"], ["淀粉", "1汤勺"], ["食用油", "2汤勺"]],
        "steps": ["鸡胸肉切丁，加生抽和淀粉腌 10 分钟。", "用生抽、醋、白糖、淀粉和少许清水调成碗汁。", "锅里放油，滑炒鸡丁到变色盛出。", "下干辣椒、花椒、葱姜蒜炒香，倒回鸡丁和碗汁。", "汁收浓后拌入花生米。"],
        "tip": "花生米最后放，才能保持酥脆。",
        "allergens": ["鸡肉", "花生", "大豆"], "purine": "medium", "sodium": "medium", "sugar": "medium", "fat": "high", "spicy": True, "stomach": False,
    },
    "鱼香肉丝": {
        "icon": "🥕", "aliases": ["鱼香猪肉丝"],
        "ingredients": [["猪里脊", "250g"], ["木耳", "50g"], ["胡萝卜", "80g"], ["青椒", "1个"], ["姜", "3片"], ["蒜", "4瓣"], ["豆瓣酱", "1汤勺"], ["生抽", "1汤勺"], ["醋", "1汤勺"], ["白糖", "1小勺"], ["淀粉", "1汤勺"], ["食用油", "2汤勺"]],
        "steps": ["里脊切丝加生抽、淀粉腌好，木耳、胡萝卜、青椒切丝。", "生抽、醋、白糖、淀粉和清水调成鱼香汁。", "滑炒肉丝至变色盛出。", "炒香豆瓣酱、姜蒜，下配菜和肉丝，倒鱼香汁收浓。"],
        "tip": "鱼香汁提前调好，下锅后动作要快。",
        "allergens": ["猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": True, "stomach": False,
    },
    "麻婆豆腐": {
        "icon": "🌶️", "aliases": ["麻辣豆腐", "陈麻婆豆腐"],
        "ingredients": [["嫩豆腐", "400g"], ["猪肉末", "80g"], ["豆瓣酱", "1汤勺"], ["花椒粉", "1小勺"], ["姜", "2片"], ["蒜", "3瓣"], ["生抽", "1汤勺"], ["淀粉", "1小勺"], ["小葱", "1根"], ["食用油", "1汤勺"]],
        "steps": ["豆腐切块，放淡盐水里焯 1 分钟捞出。", "锅里少油炒散猪肉末，加豆瓣酱、姜蒜炒香。", "加清水、豆腐和生抽，小火煮 3 分钟。", "水淀粉勾芡，撒花椒粉和葱花。"],
        "tip": "豆腐下锅后轻推，不要大力翻拌。",
        "allergens": ["猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": True, "stomach": False,
    },
    "回锅肉": {
        "icon": "🥓", "aliases": ["川味回锅肉", "蒜苗回锅肉"],
        "ingredients": [["五花肉", "300g"], ["青蒜", "100g"], ["青椒", "1个"], ["豆瓣酱", "1汤勺"], ["豆豉", "1小勺"], ["生抽", "1汤勺"], ["白糖", "1小勺"], ["姜", "2片"]],
        "steps": ["五花肉整块煮 15 分钟，放凉切薄片。", "锅里少油，把肉片煸到微卷出油。", "下豆瓣酱、豆豉和姜片炒香。", "加青椒、青蒜、生抽和白糖，大火翻炒出锅。"],
        "tip": "肉片煮后再切，更容易切薄。",
        "allergens": ["猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "地三鲜": {
        "icon": "🍆", "aliases": ["东北地三鲜", "土豆茄子青椒"],
        "ingredients": [["土豆", "2个"], ["茄子", "1根"], ["青椒", "2个"], ["蒜", "3瓣"], ["生抽", "1汤勺"], ["蚝油", "1小勺"], ["白糖", "1小勺"], ["淀粉", "1小勺"], ["食用油", "3汤勺"]],
        "steps": ["土豆、茄子切滚刀块，青椒切块。", "少油把土豆煎到金黄，再把茄子煎软。", "锅里留底油炒香蒜末，加生抽、蚝油、白糖和少许水调汁。", "倒回土豆、茄子和青椒，翻炒裹匀。"],
        "tip": "用不粘锅少油煎代替油炸，热量低很多。",
        "allergens": ["海鲜", "贝类", "大豆"], "purine": "low", "sodium": "high", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "青椒土豆丝": {
        "icon": "🥔", "aliases": ["土豆丝", "酸辣土豆丝"],
        "ingredients": [["土豆", "2个"], ["青椒", "1个"], ["蒜", "2瓣"], ["醋", "1汤勺"], ["盐", "适量"], ["食用油", "1汤勺"]],
        "steps": ["土豆切细丝，泡水洗掉多余淀粉。", "青椒切丝，蒜切片。", "热锅少油炒香蒜和青椒。", "下土豆丝大火快炒，加醋和盐，断生就出锅。"],
        "tip": "土豆丝泡水后再炒，口感更脆、不粘锅。",
        "allergens": [], "purine": "low", "sodium": "low", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "干煸四季豆": {
        "icon": "🫛", "aliases": ["干煸豆角", "四季豆"],
        "ingredients": [["四季豆", "300g"], ["猪肉末", "80g"], ["干辣椒", "5个"], ["花椒", "1小勺"], ["姜", "2片"], ["蒜", "3瓣"], ["生抽", "1汤勺"], ["盐", "适量"], ["食用油", "2汤勺"]],
        "steps": ["四季豆去筋掰段，洗净后彻底沥干。", "锅里放少许油，把四季豆煸到表皮起皱。", "另起锅炒散肉末，加干辣椒、花椒、姜蒜。", "倒回四季豆，加生抽和盐炒匀。"],
        "tip": "四季豆一定要煸熟透，避免生豆角引起不适。",
        "allergens": ["猪肉", "大豆"], "purine": "low", "sodium": "medium", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "蒜蓉油麦菜": {
        "icon": "🥬", "aliases": ["清炒油麦菜", "蚝油油麦菜"],
        "ingredients": [["油麦菜", "300g"], ["蒜", "5瓣"], ["盐", "适量"], ["食用油", "1汤勺"], ["蚝油", "1小勺"]],
        "steps": ["油麦菜洗净切段，蒜切末。", "热锅少油爆香蒜末。", "下油麦菜大火快炒。", "加盐和蚝油，断生立刻出锅。"],
        "tip": "油麦菜出水快，全程大火、时间短。",
        "allergens": ["海鲜", "贝类", "大豆"], "purine": "low", "sodium": "medium", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "清蒸鲈鱼": {
        "icon": "🐟", "aliases": ["清蒸鱼", "蒸鲈鱼"],
        "ingredients": [["鲈鱼", "1条"], ["姜", "5片"], ["小葱", "3根"], ["蒸鱼豉油", "2汤勺"], ["料酒", "1汤勺"], ["食用油", "1汤勺"]],
        "steps": ["鲈鱼处理干净，两面划刀，抹料酒放姜葱。", "水开后上锅蒸 8-10 分钟。", "倒掉盘中腥水，铺上新的葱丝。", "淋蒸鱼豉油，再浇一勺热油。"],
        "tip": "鱼眼刚突出、鱼肉刚离骨时最嫩。",
        "allergens": ["鱼", "海鲜", "大豆"], "purine": "high", "sodium": "medium", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "红烧排骨": {
        "icon": "🍖", "aliases": ["红烧猪排骨", "家常排骨"],
        "ingredients": [["排骨", "500g"], ["冰糖", "15g"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["料酒", "1汤勺"], ["姜", "3片"], ["八角", "1个"], ["清水", "600ml"]],
        "steps": ["排骨冷水下锅焯水，捞出洗净。", "锅里放冰糖炒出糖色，下排骨翻炒。", "加生抽、老抽、料酒、姜、八角热水。", "小火焖 35 分钟，最后大火收汁。"],
        "tip": "收汁时勤翻动，汤汁挂匀即可，别收太干。",
        "allergens": ["猪肉", "大豆"], "purine": "high", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "糖醋里脊": {
        "icon": "🍖", "aliases": ["糖醋猪肉", "糖醋肉条"],
        "ingredients": [["猪里脊", "300g"], ["鸡蛋", "1个"], ["淀粉", "3汤勺"], ["番茄酱", "3汤勺"], ["白糖", "2汤勺"], ["醋", "1汤勺"], ["盐", "适量"], ["食用油", "400ml"]],
        "steps": ["里脊切条，加盐、鸡蛋和淀粉挂糊。", "油温六成热下肉条炸到金黄，捞出沥油。", "锅里留底油，加番茄酱、白糖、醋和少许水烧浓。", "下肉条翻匀，让每条都裹上糖醋汁。"],
        "tip": "给小朋友吃可以减糖，用空气炸锅也能做。",
        "allergens": ["猪肉", "鸡蛋", "麸质", "大豆"], "purine": "medium", "sodium": "medium", "sugar": "high", "fat": "high", "spicy": False, "stomach": False,
    },
    "锅包肉": {
        "icon": "🍖", "aliases": ["老式锅包肉", "东北锅包肉"],
        "ingredients": [["猪里脊", "300g"], ["淀粉", "4汤勺"], ["鸡蛋", "1个"], ["白糖", "2汤勺"], ["醋", "2汤勺"], ["番茄酱", "1汤勺"], ["姜", "2片"], ["食用油", "400ml"]],
        "steps": ["里脊切大片，用鸡蛋和淀粉调糊挂匀。", "油温六成热下肉片，炸定型后复炸一次。", "锅里留底油，加白糖、醋、番茄酱和姜丝烧汁。", "下肉片快速翻匀，出锅趁热吃。"],
        "tip": "复炸是酥脆的关键，油温要够。",
        "allergens": ["猪肉", "鸡蛋", "麸质"], "purine": "medium", "sodium": "low", "sugar": "high", "fat": "high", "spicy": False, "stomach": False,
    },
    "可乐鸡翅": {
        "icon": "🍗", "aliases": ["可乐鸡翅根", "可乐翅中"],
        "ingredients": [["鸡翅", "500g"], ["可乐", "330ml"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["姜", "3片"], ["料酒", "1汤勺"], ["食用油", "1汤勺"]],
        "steps": ["鸡翅划刀，冷水下锅焯水后沥干。", "锅里少油，把鸡翅煎到两面金黄。", "加姜、料酒、生抽、老抽和可乐。", "中小火焖 15 分钟，最后大火收汁。"],
        "tip": "用无糖可乐可明显减少糖分，但仍有焦糖色。",
        "allergens": ["鸡肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "high", "fat": "medium", "spicy": False, "stomach": False,
    },
    "木须肉": {
        "icon": "🍳", "aliases": ["木樨肉", "木耳鸡蛋炒肉"],
        "ingredients": [["猪里脊", "200g"], ["鸡蛋", "2个"], ["木耳", "50g"], ["黄瓜", "1根"], ["葱", "1根"], ["姜", "2片"], ["生抽", "1汤勺"], ["料酒", "1汤勺"], ["淀粉", "1小勺"], ["食用油", "2汤勺"]],
        "steps": ["里脊切片，加料酒、生抽、淀粉腌好。", "鸡蛋炒散盛出，木耳泡发，黄瓜切片。", "锅里炒香葱姜，下肉片炒变色。", "加木耳、黄瓜和鸡蛋，放盐翻炒均匀。"],
        "tip": "木耳提前泡发，但不要泡太久，当天泡当天用。",
        "allergens": ["猪肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "京酱肉丝": {
        "icon": "🫓", "aliases": ["京酱猪肉丝", "北京京酱肉丝"],
        "ingredients": [["猪里脊", "300g"], ["甜面酱", "2汤勺"], ["葱白", "2根"], ["豆腐皮", "4张"], ["姜", "2片"], ["料酒", "1汤勺"], ["白糖", "1小勺"], ["淀粉", "1小勺"], ["食用油", "2汤勺"]],
        "steps": ["里脊切丝，加料酒和淀粉腌好。", "葱白切细丝铺在盘底，豆腐皮切成小方。", "滑炒肉丝至变色盛出。", "锅里下甜面酱、白糖和少许水炒匀，倒回肉丝。", "把肉丝放在葱丝上，用豆腐皮卷着吃。"],
        "tip": "甜面酱本身很咸，基本不用再加盐。",
        "allergens": ["猪肉", "大豆", "麸质"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "水煮肉片": {
        "icon": "🌶️", "aliases": ["水煮里脊", "川味水煮肉片"],
        "ingredients": [["猪里脊", "300g"], ["豆芽", "200g"], ["莴笋", "100g"], ["干辣椒", "8个"], ["花椒", "1小勺"], ["豆瓣酱", "1汤勺"], ["姜", "3片"], ["蒜", "4瓣"], ["淀粉", "1汤勺"], ["食用油", "2汤勺"]],
        "steps": ["里脊切薄片，加料酒、生抽和淀粉腌好。", "豆芽和莴笋焯水，铺在大碗底部。", "炒香豆瓣酱、姜蒜，加清水烧开。", "下肉片滑熟，连汤倒进碗里。", "撒干辣椒和花椒，淋热油激香。"],
        "tip": "肉片切薄、上浆，是嫩滑的关键。",
        "allergens": ["猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "酸菜鱼": {
        "icon": "🐟", "aliases": ["酸菜鱼片", "老坛酸菜鱼"],
        "ingredients": [["草鱼", "1条"], ["酸菜", "250g"], ["泡椒", "5个"], ["姜", "4片"], ["蒜", "4瓣"], ["蛋清", "1个"], ["淀粉", "1汤勺"], ["盐", "适量"], ["食用油", "2汤勺"]],
        "steps": ["草鱼片成鱼片，加盐、蛋清和淀粉腌好。", "鱼骨煎香，加酸菜、泡椒、姜蒜和清水煮汤。", "把鱼骨和酸菜捞出垫碗，鱼片下汤煮到变白。", "连汤倒入碗中，淋热油即可。"],
        "tip": "鱼片下锅后转小火，避免煮老。",
        "allergens": ["鱼", "海鲜", "鸡蛋"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": True, "stomach": False,
    },
    "麻辣香锅": {
        "icon": "🍲", "aliases": ["麻辣干锅", "香锅"],
        "ingredients": [["虾", "200g"], ["鸡翅", "200g"], ["藕", "100g"], ["土豆", "150g"], ["木耳", "50g"], ["火锅底料", "50g"], ["干辣椒", "6个"], ["花椒", "1小勺"], ["花生碎", "1汤勺"], ["食用油", "2汤勺"]],
        "steps": ["虾去虾线，鸡翅划刀，土豆和藕切片。", "把耐煮的食材分别焯熟或煎熟。", "锅里少油炒香火锅底料、干辣椒和花椒。", "下虾、鸡翅和蔬菜翻炒，最后撒花生碎。"],
        "tip": "食材先预处理再炒，不容易夹生。",
        "allergens": ["虾", "海鲜", "鸡肉", "大豆", "花生"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "麻辣烫": {
        "icon": "🍲", "aliases": ["麻辣烫菜", "家庭麻辣烫"],
        "ingredients": [["虾", "150g"], ["牛肉丸", "150g"], ["豆腐皮", "100g"], ["青菜", "200g"], ["金针菇", "100g"], ["粉丝", "100g"], ["麻辣烫底料", "1包"], ["芝麻酱", "1汤勺"], ["花生碎", "1汤勺"]],
        "steps": ["底料加清水煮开。", "先下丸子、虾、豆腐皮和金针菇。", "再放青菜和粉丝，煮熟后捞进碗里。", "加芝麻酱和花生碎，浇上热汤。"],
        "tip": "粉丝最后放，煮久了容易糊汤。",
        "allergens": ["虾", "海鲜", "大豆", "花生", "芝麻", "牛肉", "麸质"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "重庆小面": {
        "icon": "🍜", "aliases": ["重庆面", "小面"],
        "ingredients": [["碱水面", "200g"], ["豌豆", "80g"], ["猪肉末", "80g"], ["辣椒油", "2汤勺"], ["花椒粉", "1小勺"], ["姜", "2片"], ["蒜", "3瓣"], ["生抽", "1汤勺"], ["醋", "1小勺"], ["葱花", "适量"], ["食用油", "1汤勺"]],
        "steps": ["豌豆提前煮软，猪肉末炒香。", "碗里放辣椒油、花椒粉、姜蒜水、生抽和醋。", "碱水面煮熟，捞进碗里。", "加豌豆、肉末和葱花，浇一勺热汤。"],
        "tip": "调料先放碗底，面条捞进去更容易拌开。",
        "allergens": ["麸质", "猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "热干面": {
        "icon": "🍝", "aliases": ["武汉热干面", "麻酱面"],
        "ingredients": [["碱水面", "200g"], ["芝麻酱", "2汤勺"], ["酸豆角", "50g"], ["萝卜干", "50g"], ["葱花", "适量"], ["生抽", "1汤勺"], ["辣椒油", "1小勺"], ["香油", "1小勺"]],
        "steps": ["碱水面煮熟后过凉、拌少许油摊开。", "芝麻酱用香油慢慢澥开。", "吃之前把面烫热沥干。", "加芝麻酱、生抽、辣椒油、酸豆角、萝卜干和葱花拌匀。"],
        "tip": "麻酱太稠时用温水一点点澥，别一次加太多。",
        "allergens": ["麸质", "芝麻", "大豆"], "purine": "low", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "炸酱面": {
        "icon": "🍜", "aliases": ["老北京炸酱面", "肉末炸酱面"],
        "ingredients": [["面条", "200g"], ["猪肉末", "150g"], ["黄瓜", "1根"], ["豆芽", "100g"], ["甜面酱", "2汤勺"], ["黄豆酱", "1汤勺"], ["葱", "1根"], ["姜", "2片"], ["食用油", "2汤勺"]],
        "steps": ["猪肉末炒散，下葱姜炒香。", "加甜面酱、黄豆酱和少许水，小火炸香。", "面条煮熟过水，黄瓜切丝，豆芽焯熟。", "面条上码黄瓜丝和豆芽，浇炸酱拌匀。"],
        "tip": "炸酱要小火慢炒，酱香才出得来。",
        "allergens": ["麸质", "猪肉", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "岐山臊子面": {
        "icon": "🍲", "aliases": ["臊子面", "陕西臊子面"],
        "ingredients": [["面条", "200g"], ["五花肉", "150g"], ["豆腐干", "80g"], ["木耳", "30g"], ["胡萝卜", "50g"], ["鸡蛋", "1个"], ["醋", "2汤勺"], ["辣椒面", "1小勺"], ["姜", "2片"], ["蒜", "3瓣"], ["食用油", "2汤勺"]],
        "steps": ["五花肉切丁煸出油，加醋、辣椒面、姜蒜炒成臊子。", "豆腐干、木耳、胡萝卜切丁炒熟。", "鸡蛋摊成蛋皮切丝。", "面条煮熟捞碗，浇臊子和热汤，撒蛋皮。"],
        "tip": "臊子一次多做些，拌面、夹馍都好吃。",
        "allergens": ["麸质", "猪肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "酸辣粉": {
        "icon": "🍜", "aliases": ["重庆酸辣粉", "手工酸辣粉"],
        "ingredients": [["红薯粉", "200g"], ["花生米", "50g"], ["酸豆角", "50g"], ["香菜", "2根"], ["辣椒油", "2汤勺"], ["醋", "2汤勺"], ["生抽", "1汤勺"], ["花椒粉", "1小勺"], ["高汤", "600ml"]],
        "steps": ["红薯粉提前泡软，煮到透明。", "碗里放辣椒油、醋、生抽和花椒粉。", "浇上热高汤，放入红薯粉。", "加酸豆角、花生米和香菜。"],
        "tip": "红薯粉不要煮过头，保持一点筋道。",
        "allergens": ["花生", "大豆"], "purine": "low", "sodium": "high", "sugar": "low", "fat": "high", "spicy": True, "stomach": False,
    },
    "螺蛳粉": {
        "icon": "🍜", "aliases": ["柳州螺蛳粉", "螺蛳粉汤"],
        "ingredients": [["米粉", "200g"], ["螺蛳汤", "600ml"], ["酸笋", "80g"], ["腐竹", "50g"], ["花生米", "50g"], ["木耳", "30g"], ["酸豆角", "50g"], ["辣椒油", "1汤勺"]],
        "steps": ["米粉泡软煮熟，酸笋、木耳、酸豆角焯熟。", "螺蛳汤煮开。", "米粉放碗里，浇上螺蛳汤。", "加酸笋、腐竹、花生米、木耳、酸豆角和辣椒油。"],
        "tip": "酸笋气味重，可先用清水冲一遍。",
        "allergens": ["海鲜", "贝类", "花生", "大豆"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": True, "stomach": False,
    },
    "过桥米线": {
        "icon": "🍜", "aliases": ["云南过桥米线", "米线"],
        "ingredients": [["米线", "200g"], ["鸡胸肉", "100g"], ["猪里脊", "80g"], ["虾", "80g"], ["鹌鹑蛋", "4个"], ["豆芽", "100g"], ["韭菜", "50g"], ["高汤", "800ml"], ["鸡油", "1汤勺"]],
        "steps": ["鸡肉和里脊切薄片，虾去壳，鹌鹑蛋煮熟。", "高汤烧滚，加鸡油封面，盛进大碗。", "先下肉片、虾和鹌鹑蛋。", "再下豆芽、韭菜和米线，焖 2 分钟。"],
        "tip": "汤要滚烫，生肉片才会被烫熟。",
        "allergens": ["鸡肉", "猪肉", "虾", "海鲜", "鸡蛋"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "扬州炒饭": {
        "icon": "🍚", "aliases": ["扬州蛋炒饭", "虾仁炒饭"],
        "ingredients": [["米饭", "2碗"], ["鸡蛋", "2个"], ["虾仁", "80g"], ["火腿", "50g"], ["胡萝卜", "50g"], ["青豆", "50g"], ["玉米粒", "50g"], ["葱", "1根"], ["盐", "适量"], ["食用油", "2汤勺"]],
        "steps": ["鸡蛋炒散盛出，虾仁、火腿、胡萝卜切丁炒熟。", "下米饭压散，大火翻炒。", "加青豆、玉米粒、鸡蛋和虾仁。", "加盐调味，撒葱花。"],
        "tip": "用隔夜饭更干爽，炒出来粒粒分明。",
        "allergens": ["鸡蛋", "虾", "海鲜", "猪肉"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "蛋炒饭": {
        "icon": "🍳", "aliases": ["鸡蛋炒饭", "家常蛋炒饭"],
        "ingredients": [["米饭", "2碗"], ["鸡蛋", "2个"], ["葱花", "适量"], ["盐", "适量"], ["食用油", "2汤勺"], ["生抽", "1小勺"]],
        "steps": ["鸡蛋打散，热锅少油炒散盛出。", "下米饭大火炒散。", "倒回鸡蛋，加盐和生抽。", "撒葱花翻炒均匀。"],
        "tip": "米饭下锅前先用手抓散，更容易炒匀。",
        "allergens": ["鸡蛋", "大豆"], "purine": "low", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "咖喱鸡饭": {
        "icon": "🍛", "aliases": ["咖喱鸡块饭", "日式咖喱鸡饭"],
        "ingredients": [["鸡腿肉", "300g"], ["土豆", "150g"], ["胡萝卜", "100g"], ["洋葱", "100g"], ["咖喱块", "100g"], ["米饭", "2碗"], ["食用油", "1汤勺"], ["清水", "500ml"]],
        "steps": ["鸡腿肉切块，土豆、胡萝卜、洋葱切块。", "锅里少油炒鸡肉至变色，下洋葱炒香。", "加土豆、胡萝卜和清水煮开。", "放咖喱块小火煮浓，浇在米饭上。"],
        "tip": "咖喱块有盐和糖，先少放盐。",
        "allergens": ["鸡肉", "麸质", "牛奶", "大豆"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": False,
    },
    "卤肉饭": {
        "icon": "🍛", "aliases": ["台湾卤肉饭", "卤肉盖饭"],
        "ingredients": [["五花肉", "400g"], ["鸡蛋", "2个"], ["米饭", "2碗"], ["生抽", "2汤勺"], ["老抽", "1汤勺"], ["冰糖", "15g"], ["八角", "1个"], ["桂皮", "1段"], ["姜", "3片"], ["清水", "500ml"]],
        "steps": ["五花肉切小丁，煸出部分油脂。", "加冰糖炒色，放生抽、老抽、姜、八角和桂皮。", "加清水和煮鸡蛋，小火卤 40 分钟。", "卤肉连汁浇在米饭上，配卤蛋。"],
        "tip": "卤肉切小一点，更入味，也更适合拌饭。",
        "allergens": ["猪肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "煲仔饭": {
        "icon": "🍲", "aliases": ["腊味煲仔饭", "砂锅饭"],
        "ingredients": [["大米", "200g"], ["腊肠", "100g"], ["青菜", "100g"], ["鸡蛋", "1个"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["香油", "1小勺"], ["清水", "250ml"]],
        "steps": ["大米浸泡 30 分钟，砂锅里加水煮到水快干。", "铺上腊肠片，沿锅边淋少许油。", "小火焖 10 分钟，打一个鸡蛋，放青菜。", "淋上生抽、老抽和香油，再焖 2 分钟。"],
        "tip": "锅巴靠沿锅边淋油和小火慢焖，别急着翻。",
        "allergens": ["猪肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "黄焖排骨饭": {
        "icon": "🍛", "aliases": ["黄焖排骨", "排骨饭"],
        "ingredients": [["排骨", "400g"], ["香菇", "80g"], ["土豆", "150g"], ["青椒", "1个"], ["米饭", "2碗"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["冰糖", "10g"], ["姜", "3片"], ["清水", "500ml"]],
        "steps": ["排骨焯水，香菇和土豆切块。", "锅里放冰糖炒色，下排骨翻炒。", "加生抽、老抽、姜、香菇、土豆和清水。", "小火焖 30 分钟，放青椒收汁，配米饭。"],
        "tip": "排骨多炖一会儿，肉更容易脱骨。",
        "allergens": ["猪肉", "大豆"], "purine": "high", "sodium": "high", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "鸡腿饭": {
        "icon": "🍗", "aliases": ["卤鸡腿饭", "鸡腿盖饭"],
        "ingredients": [["鸡腿", "2个"], ["米饭", "2碗"], ["西兰花", "150g"], ["鸡蛋", "1个"], ["生抽", "2汤勺"], ["老抽", "1小勺"], ["冰糖", "10g"], ["姜", "3片"], ["清水", "400ml"]],
        "steps": ["鸡腿划刀焯水，西兰花焯熟。", "鸡腿加生抽、老抽、冰糖、姜和清水卤 20 分钟。", "鸡蛋煮熟或卤熟。", "鸡腿切块，配米饭、卤蛋和西兰花，浇卤汁。"],
        "tip": "鸡皮脂肪多，减脂期可以去皮再卤。",
        "allergens": ["鸡肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "medium", "spicy": False, "stomach": False,
    },
    "烤鸭饭": {
        "icon": "🦆", "aliases": ["北京烤鸭饭", "烤鸭盖饭"],
        "ingredients": [["烤鸭", "300g"], ["米饭", "2碗"], ["黄瓜", "1根"], ["甜面酱", "2汤勺"], ["葱", "1根"], ["生菜", "100g"]],
        "steps": ["烤鸭切片，黄瓜切条，葱切丝，生菜洗净。", "米饭盛碗。", "码上烤鸭、黄瓜、生菜和葱丝。", "配甜面酱一起吃。"],
        "tip": "烤鸭本身油脂多，搭配黄瓜和生菜更清爽。",
        "allergens": ["麸质", "大豆"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "汉堡": {
        "icon": "🍔", "aliases": ["牛肉汉堡", "汉堡包"],
        "ingredients": [["汉堡胚", "2个"], ["牛肉饼", "2块"], ["生菜", "100g"], ["番茄", "1个"], ["芝士片", "2片"], ["沙拉酱", "2汤勺"], ["番茄酱", "2汤勺"]],
        "steps": ["牛肉饼煎熟，汉堡胚烤热。", "生菜洗净，番茄切片。", "汉堡胚上依次放生菜、番茄、牛肉饼和芝士。", "挤上沙拉酱和番茄酱，盖上上层面包。"],
        "tip": "用全麦汉堡胚、多放生菜，营养更均衡。",
        "allergens": ["麸质", "牛奶", "牛肉", "鸡蛋", "大豆"], "purine": "medium", "sodium": "high", "sugar": "medium", "fat": "high", "spicy": False, "stomach": False,
    },
    "炸鸡": {
        "icon": "🍗", "aliases": ["炸鸡腿", "香酥炸鸡"],
        "ingredients": [["鸡腿", "4个"], ["面粉", "3汤勺"], ["淀粉", "2汤勺"], ["鸡蛋", "1个"], ["盐", "适量"], ["黑胡椒", "1小勺"], ["食用油", "500ml"]],
        "steps": ["鸡腿划刀，加盐和黑胡椒腌 30 分钟。", "先裹蛋液，再裹面粉和淀粉。", "油温六成热下锅炸，转中小火炸熟。", "捞出沥油，喜欢更脆可以复炸 30 秒。"],
        "tip": "空气炸锅 200℃ 约 20 分钟，少油也好吃。",
        "allergens": ["鸡肉", "麸质", "鸡蛋"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "薯条": {
        "icon": "🍟", "aliases": ["炸薯条", "土豆条"],
        "ingredients": [["土豆", "2个"], ["盐", "适量"], ["食用油", "500ml"], ["番茄酱", "2汤勺"]],
        "steps": ["土豆切粗条，泡水去淀粉，焯水 1 分钟沥干。", "油温六成热下锅，炸到浅金黄捞出。", "升高油温复炸 30 秒，撒盐。", "配番茄酱食用。"],
        "tip": "烤箱或空气炸锅也能做，比油炸少油。",
        "allergens": [], "purine": "low", "sodium": "medium", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "披萨": {
        "icon": "🍕", "aliases": ["芝士披萨", "家庭披萨"],
        "ingredients": [["披萨饼底", "1张"], ["马苏里拉奶酪", "150g"], ["番茄酱", "3汤勺"], ["火腿", "80g"], ["青椒", "1个"], ["洋葱", "50g"], ["蘑菇", "50g"]],
        "steps": ["饼底抹番茄酱。", "铺一层奶酪，再放火腿、青椒、洋葱和蘑菇。", "表面再撒一层奶酪。", "烤箱 200℃ 烤 12-15 分钟。"],
        "tip": "蔬菜先吸干水分，饼底不容易湿软。",
        "allergens": ["麸质", "牛奶", "猪肉"], "purine": "medium", "sodium": "high", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "煎饺": {
        "icon": "🥟", "aliases": ["水煎饺", "锅贴"],
        "ingredients": [["饺子", "12个"], ["食用油", "1汤勺"], ["清水", "100ml"], ["黑芝麻", "1小勺"], ["葱花", "适量"]],
        "steps": ["平底锅刷油，摆入饺子。", "中火煎到饺子底部微黄。", "倒清水盖盖，焖到水干。", "再煎 1 分钟至底部酥脆，撒黑芝麻和葱花。"],
        "tip": "用不粘锅，水和油都不需要多。",
        "allergens": ["麸质", "猪肉", "大豆"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": False,
    },
    "小笼包": {
        "icon": "🥟", "aliases": ["小笼汤包", "灌汤小笼包"],
        "ingredients": [["面粉", "200g"], ["猪肉糜", "200g"], ["猪肉皮冻", "100g"], ["姜", "2片"], ["生抽", "1汤勺"], ["香油", "1小勺"], ["酵母", "2g"]],
        "steps": ["面粉加酵母和水发面。", "肉糜加姜、生抽、香油和皮冻拌匀。", "包成小笼包，醒发 10 分钟。", "上汽蒸 10 分钟，趁热吃。"],
        "tip": "皮冻是汤汁的来源，切碎后拌进馅里。",
        "allergens": ["麸质", "猪肉", "大豆", "芝麻"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "鲜肉包": {
        "icon": "🥟", "aliases": ["大肉包", "鲜肉大包"],
        "ingredients": [["面粉", "300g"], ["猪肉糜", "250g"], ["酵母", "3g"], ["葱", "2根"], ["姜", "2片"], ["生抽", "1汤勺"], ["香油", "1小勺"], ["盐", "适量"]],
        "steps": ["面粉加酵母和温水发至两倍大。", "肉糜加葱姜水、生抽、香油和盐搅上劲。", "包成包子，醒发 15 分钟。", "上汽蒸 15 分钟。"],
        "tip": "葱姜水分次加，肉馅更嫩。",
        "allergens": ["麸质", "猪肉", "大豆", "芝麻"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
    "油条": {
        "icon": "🥖", "aliases": ["炸油条", "老油条"],
        "ingredients": [["面粉", "250g"], ["酵母", "3g"], ["小苏打", "1g"], ["盐", "3g"], ["食用油", "500ml"], ["清水", "160ml"]],
        "steps": ["面粉加酵母、小苏打、盐和水和成软面团。", "冷藏发酵一夜，早上取出回温。", "擀成长条切段，两根叠在一起压一下。", "油温六成热下锅，不断翻动炸到金黄膨胀。"],
        "tip": "面团要软，冷藏发酵更蓬松。",
        "allergens": ["麸质"], "purine": "low", "sodium": "medium", "sugar": "low", "fat": "high", "spicy": False, "stomach": False,
    },
    "皮蛋瘦肉粥": {
        "icon": "🥣", "aliases": ["皮蛋粥", "瘦肉粥"],
        "ingredients": [["大米", "100g"], ["皮蛋", "2个"], ["猪里脊", "100g"], ["姜", "2片"], ["葱花", "适量"], ["盐", "适量"], ["清水", "1.2L"]],
        "steps": ["大米洗净，加清水煮成粥。", "里脊切丝腌好，皮蛋切丁。", "粥稠后放皮蛋丁、肉丝和姜丝。", "再煮 5 分钟，加盐，撒葱花。"],
        "tip": "肉丝最后放，煮老了口感会柴。",
        "allergens": ["猪肉", "鸡蛋"], "purine": "medium", "sodium": "medium", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "紫菜蛋花汤": {
        "icon": "🥣", "aliases": ["紫菜汤", "蛋花汤"],
        "ingredients": [["紫菜", "10g"], ["鸡蛋", "2个"], ["小葱", "1根"], ["盐", "适量"], ["香油", "1小勺"], ["清水", "600ml"]],
        "steps": ["紫菜用清水泡开，鸡蛋打散。", "锅里清水烧开，下紫菜。", "转小火，淋入蛋液搅成蛋花。", "加盐和香油，撒葱花。"],
        "tip": "淋蛋液时火要小，蛋花才细嫩。",
        "allergens": ["鸡蛋", "海鲜"], "purine": "medium", "sodium": "low", "sugar": "low", "fat": "low", "spicy": False, "stomach": True,
    },
    "玉米排骨汤": {
        "icon": "🌽", "aliases": ["排骨玉米汤", "玉米汤"],
        "ingredients": [["排骨", "400g"], ["玉米", "1根"], ["胡萝卜", "100g"], ["姜", "3片"], ["盐", "适量"], ["清水", "1.2L"]],
        "steps": ["排骨冷水下锅焯水，洗净。", "玉米和胡萝卜切段。", "排骨、玉米、胡萝卜和姜一起放锅里，加清水。", "大火煮开转小火 1 小时，出锅前加盐。"],
        "tip": "汤本身有肉香，盐最后少放一点就够。",
        "allergens": ["猪肉"], "purine": "high", "sodium": "low", "sugar": "low", "fat": "medium", "spicy": False, "stomach": True,
    },
}

GROUPS_BY_CATEGORY = {
    "面食": ["主食"],
    "米饭套餐": ["主食"],
    "快餐": ["主食"],
    "早餐": ["主食"],
    "汤粥": ["主食", "汤羹"],
    "家常菜": ["家常菜"],
    "凉菜": ["家常菜"],
    "主食": ["主食"],
    "汤羹": ["汤羹"],
}


def tags_for(groups: list[str], kcal: float, protein: float, fat: float, carbs: float, metadata: dict) -> list[str]:
    tags: list[str] = []
    for group in groups:
        if group not in tags:
            tags.append(group)
    if protein >= 18:
        tags.append("高蛋白")
    if kcal <= 350 and fat <= 15:
        tags.append("减脂")
    if carbs <= 35 and metadata["sugar"] == "low":
        tags.append("控糖")
    if metadata["purine"] == "low":
        tags.append("低嘌呤")
    if metadata.get("stomach"):
        tags.append("养胃")
    # Keep the order stable and remove duplicates.
    seen = set()
    result = []
    for tag in tags:
        if tag not in seen:
            seen.add(tag)
            result.append(tag)
    return result


def build_item(name: str, base: dict, metadata: dict) -> dict:
    portion = float(base.get("typical_portion_g") or metadata.get("typical_portion_g") or 200)
    per100 = {
        "kcal": float(base.get("calories_per_100g") or metadata.get("calories_per_100g") or 0),
        "protein": float(base.get("protein_per_100g") or metadata.get("protein_per_100g") or 0),
        "fat": float(base.get("fat_per_100g") or metadata.get("fat_per_100g") or 0),
        "carbs": float(base.get("carbs_per_100g") or metadata.get("carbs_per_100g") or 0),
    }
    kcal = round(per100["kcal"] * portion / 100, 1)
    protein = round(per100["protein"] * portion / 100, 1)
    fat = round(per100["fat"] * portion / 100, 1)
    carbs = round(per100["carbs"] * portion / 100, 1)
    category = base.get("category") or metadata.get("category") or "家常菜"
    groups = metadata.get("groups") or GROUPS_BY_CATEGORY.get(category, ["家常菜"])
    aliases = []
    for alias in (base.get("aliases") or []) + (metadata.get("aliases") or []):
        alias = str(alias).strip()
        if alias and alias != name and alias not in aliases:
            aliases.append(alias)
    health_tip = metadata.get("health_tip") or base.get("health_tip") or "少油少盐、食材彻底加热；慢病人群和过敏人群请结合医生建议。"
    return {
        "name": name,
        "aliases": aliases,
        "category": category,
        "groups": groups,
        "tags": tags_for(groups, kcal, protein, fat, carbs, metadata),
        "icon": metadata.get("icon") or "🍽️",
        "calories": kcal,
        "caloriesPer100g": round(per100["kcal"], 1),
        "portion_g": portion,
        "protein_g": protein,
        "fat_g": fat,
        "carbs_g": carbs,
        "ingredients": [[str(pair[0]), str(pair[1])] for pair in metadata.get("ingredients") or []],
        "steps": [str(step) for step in metadata.get("steps") or []],
        "healthTip": health_tip,
        "tip": metadata.get("tip") or "",
        "allergens": metadata.get("allergens") or [],
        "purine": metadata.get("purine") or "medium",
        "sodium": metadata.get("sodium") or "medium",
        "sugar": metadata.get("sugar") or "low",
        "fatLevel": metadata.get("fat") or "medium",
        "spicy": bool(metadata.get("spicy")),
        "source": "智膳智库 · 常见菜品",
    }


def main() -> None:
    database = json.loads(DATABASE.read_text(encoding="utf-8"))
    items: list[dict] = []
    for special in SPECIALS:
        items.append(build_item(special["name"], special, special))
    for base in database:
        name = base["dish_name"]
        metadata = DETAILS.get(name)
        if metadata is None:
            raise SystemExit(f"missing recipe metadata for {name}")
        items.append(build_item(name, base, metadata))

    header = """/* eslint-disable */
/**
 * 家庭菜谱书数据（55 道常见菜）。
 *
 * 营养数据来自「智膳智库」常见菜品库（backend/app/data/dish_database.json），
 * 这里同时附带食材、步骤、健康标签、过敏原和嘌呤等级，供 3D 菜谱书详情页使用。
 * 运行 frontend/scripts/build_recipe_catalog.py 可重新生成。
 */
export type RecipeGroup = '家常菜' | '汤羹' | '主食'
export type RecipeHealthTag = '家常菜' | '汤羹' | '主食' | '减脂' | '控糖' | '低嘌呤' | '养胃' | '高蛋白'
export type RecipeRiskLevel = 'low' | 'medium' | 'high'

export interface RecipeSeed {
  name: string
  aliases: string[]
  category: string
  groups: RecipeGroup[]
  tags: RecipeHealthTag[]
  icon: string
  calories: number
  caloriesPer100g: number
  portion_g: number
  protein_g: number
  fat_g: number
  carbs_g: number
  ingredients: Array<[string, string]>
  steps: string[]
  healthTip: string
  tip: string
  allergens: string[]
  purine: RecipeRiskLevel
  sodium: RecipeRiskLevel
  sugar: RecipeRiskLevel
  fatLevel: RecipeRiskLevel
  spicy: boolean
  source: string
}

export const RECIPE_CATALOG: RecipeSeed[] = """
    body = json.dumps(items, ensure_ascii=False, indent=2)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(header + body + "\n", encoding="utf-8")
    print(f"wrote {len(items)} recipes to {OUTPUT}")


if __name__ == "__main__":
    main()
