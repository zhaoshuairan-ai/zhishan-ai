/**
 * C 端家庭库存标准食材库。
 *
 * 只用于录入时的名称联想、分类/单位/保质期建议；保存时仍提交标准名称与用户确认后的字段，
 * 不改变已有库存口径，也不依赖 B 端供应链的采购 SKU 数据。
 */

export type PantryIngredientCategory =
  | 'vegetable'
  | 'fruit'
  | 'meat'
  | 'seafood'
  | 'egg_dairy'
  | 'staple'
  | 'bean'
  | 'condiment'
  | 'other'

export interface PantryShelfChip {
  label: string
  days: number
  storage?: string
  note?: string
}

export interface PantryStandardIngredient {
  name: string
  aliases: string[]
  category: PantryIngredientCategory
  categoryLabel: string
  units: string[]
  defaultUnit: string
  shelfDays: number | null
  storage: string
  note: string
  shelfChips?: PantryShelfChip[]
}

export interface PantryIngredientSuggestion extends PantryStandardIngredient {
  /** el-autocomplete 约定的展示值。 */
  value: string
  aliasHit?: string
}

const CATEGORY_LABELS: Record<PantryIngredientCategory, string> = {
  vegetable: '蔬菜',
  fruit: '水果',
  meat: '肉禽',
  seafood: '水产',
  egg_dairy: '蛋奶',
  staple: '主食',
  bean: '豆制品',
  condiment: '调味料',
  other: '其他',
}

interface IngredientSeed {
  name: string
  category: PantryIngredientCategory
  defaultUnit: string
  units?: string[]
  aliases?: string[]
  shelfDays?: number | null
  storage?: string
  note?: string
  shelfChips?: PantryShelfChip[]
}

const COMMON_FRUIT_UNITS = ['个', '斤', 'kg', '盒', '份']

const SEEDS: IngredientSeed[] = [
  {
    name: '西瓜',
    category: 'fruit',
    defaultUnit: '个',
    units: COMMON_FRUIT_UNITS,
    aliases: ['无籽西瓜', '麒麟瓜', '8424西瓜', '8424', '小西瓜'],
    shelfDays: 5,
    storage: '冷藏',
    note: '整果冷藏约 5–7 天，切开后建议 1–2 天内吃完',
    shelfChips: [
      { label: '切开冷藏1天', days: 1, storage: '冷藏', note: '切开后密封，建议当天吃完' },
      { label: '切开冷藏2天', days: 2, storage: '冷藏', note: '切开后密封冷藏，尽快食用' },
      { label: '整果冷藏5天', days: 5, storage: '冷藏', note: '整果未切开，冷藏保存' },
      { label: '整果冷藏7天', days: 7, storage: '冷藏', note: '整果未切开，冷藏保存' },
    ],
  },
  {
    name: '苹果',
    category: 'fruit',
    defaultUnit: '个',
    units: COMMON_FRUIT_UNITS,
    aliases: ['红富士', '青苹果'],
    shelfDays: 14,
    storage: '冷藏',
    note: '冷藏可保存约两周',
    shelfChips: [
      { label: '冷藏7天', days: 7, storage: '冷藏' },
      { label: '冷藏14天', days: 14, storage: '冷藏' },
    ],
  },
  {
    name: '香蕉',
    category: 'fruit',
    defaultUnit: '把',
    units: ['把', '根', '斤', 'kg'],
    aliases: ['芭蕉'],
    shelfDays: 5,
    storage: '常温',
    note: '不宜冷藏，常温通风保存',
  },
  {
    name: '橙子',
    category: 'fruit',
    defaultUnit: '个',
    units: COMMON_FRUIT_UNITS,
    aliases: ['橙', '甜橙', '脐橙'],
    shelfDays: 14,
    storage: '冷藏',
  },
  {
    name: '葡萄',
    category: 'fruit',
    defaultUnit: '盒',
    units: ['盒', '串', '斤', 'kg', '份'],
    aliases: ['提子', '青提', '红提'],
    shelfDays: 4,
    storage: '冷藏',
    note: '冷藏保存，食用前再清洗',
    shelfChips: [
      { label: '冷藏2天', days: 2, storage: '冷藏' },
      { label: '冷藏4天', days: 4, storage: '冷藏' },
    ],
  },
  {
    name: '草莓',
    category: 'fruit',
    defaultUnit: '盒',
    units: ['盒', '斤', 'kg', '份'],
    aliases: ['奶油草莓'],
    shelfDays: 2,
    storage: '冷藏',
    note: '易碰伤，建议 1–2 天内食用',
  },
  {
    name: '梨',
    category: 'fruit',
    defaultUnit: '个',
    units: COMMON_FRUIT_UNITS,
    aliases: ['雪梨', '香梨', '鸭梨'],
    shelfDays: 14,
    storage: '冷藏',
  },
  {
    name: '蓝莓',
    category: 'fruit',
    defaultUnit: '盒',
    units: ['盒', '斤', 'kg', '份'],
    shelfDays: 4,
    storage: '冷藏',
  },
  {
    name: '番茄',
    category: 'vegetable',
    defaultUnit: '个',
    units: COMMON_FRUIT_UNITS,
    aliases: ['西红柿', '洋柿子'],
    shelfDays: 7,
    storage: '常温',
    note: '熟透后冷藏',
  },
  {
    name: '黄瓜',
    category: 'vegetable',
    defaultUnit: '根',
    units: ['根', '个', '斤', 'kg', '份'],
    aliases: ['青瓜'],
    shelfDays: 7,
    storage: '冷藏',
  },
  {
    name: '土豆',
    category: 'vegetable',
    defaultUnit: '个',
    units: ['个', '斤', 'kg', '袋', '份'],
    aliases: ['马铃薯', '洋芋'],
    shelfDays: 14,
    storage: '常温',
    note: '避光通风保存',
  },
  {
    name: '菠菜',
    category: 'vegetable',
    defaultUnit: '把',
    units: ['把', '斤', 'kg', '份'],
    aliases: ['菠菜叶'],
    shelfDays: 3,
    storage: '冷藏',
    note: '叶菜建议 3 天内食用',
  },
  {
    name: '生菜',
    category: 'vegetable',
    defaultUnit: '颗',
    units: ['颗', '把', '斤', 'kg', '份'],
    aliases: ['球生菜', '叶用莴苣'],
    shelfDays: 3,
    storage: '冷藏',
  },
  {
    name: '西兰花',
    category: 'vegetable',
    defaultUnit: '颗',
    units: ['颗', '个', '斤', 'kg', '份'],
    aliases: ['绿花菜', '青花菜'],
    shelfDays: 5,
    storage: '冷藏',
  },
  {
    name: '胡萝卜',
    category: 'vegetable',
    defaultUnit: '根',
    units: ['根', '个', '斤', 'kg', '份'],
    aliases: ['红萝卜'],
    shelfDays: 14,
    storage: '冷藏',
  },
  {
    name: '洋葱',
    category: 'vegetable',
    defaultUnit: '个',
    units: ['个', '斤', 'kg', '份'],
    aliases: ['圆葱'],
    shelfDays: 14,
    storage: '常温',
    note: '通风干燥保存',
  },
  {
    name: '青椒',
    category: 'vegetable',
    defaultUnit: '个',
    units: ['个', '斤', 'kg', '份'],
    aliases: ['柿子椒', '甜椒', '彩椒'],
    shelfDays: 7,
    storage: '冷藏',
  },
  {
    name: '茄子',
    category: 'vegetable',
    defaultUnit: '根',
    units: ['根', '个', '斤', 'kg', '份'],
    aliases: ['紫茄', '长茄'],
    shelfDays: 7,
    storage: '冷藏',
  },
  {
    name: '南瓜',
    category: 'vegetable',
    defaultUnit: '个',
    units: ['个', '斤', 'kg', '份'],
    shelfDays: 14,
    storage: '常温',
    note: '切开后冷藏并尽快食用',
  },
  {
    name: '冬瓜',
    category: 'vegetable',
    defaultUnit: '个',
    units: ['个', '斤', 'kg', '份'],
    shelfDays: 7,
    storage: '冷藏',
    note: '切开后冷藏',
  },
  {
    name: '香菇',
    category: 'vegetable',
    defaultUnit: '盒',
    units: ['盒', '斤', 'kg', '份'],
    aliases: ['蘑菇', '鲜香菇'],
    shelfDays: 3,
    storage: '冷藏',
  },
  {
    name: '玉米',
    category: 'vegetable',
    defaultUnit: '根',
    units: ['根', '个', '斤', 'kg', '份'],
    aliases: ['甜玉米', '糯玉米'],
    shelfDays: 3,
    storage: '冷藏',
  },
  {
    name: '鸡胸肉',
    category: 'meat',
    defaultUnit: '斤',
    units: ['斤', 'kg', '盒', '份'],
    aliases: ['鸡胸', '鸡脯肉', '冷鲜鸡胸肉'],
    shelfDays: 2,
    storage: '冷藏',
    note: '冷冻可延长至 90 天',
    shelfChips: [
      { label: '冷藏2天', days: 2, storage: '冷藏' },
      { label: '冷冻30天', days: 30, storage: '冷冻' },
      { label: '冷冻90天', days: 90, storage: '冷冻' },
    ],
  },
  {
    name: '鸡蛋',
    category: 'egg_dairy',
    defaultUnit: '个',
    units: ['个', '盒', '斤', '份'],
    aliases: ['鲜鸡蛋', '土鸡蛋', '柴鸡蛋'],
    shelfDays: 30,
    storage: '冷藏',
  },
  {
    name: '牛奶',
    category: 'egg_dairy',
    defaultUnit: '盒',
    units: ['盒', '瓶', '袋', 'L'],
    aliases: ['纯牛奶', '鲜奶', '巴氏奶'],
    shelfDays: 7,
    storage: '冷藏',
    note: '开封后尽快饮用',
    shelfChips: [
      { label: '开封冷藏3天', days: 3, storage: '冷藏' },
      { label: '未开封7天', days: 7, storage: '冷藏' },
    ],
  },
  {
    name: '酸奶',
    category: 'egg_dairy',
    defaultUnit: '盒',
    units: ['盒', '瓶', '杯', '份'],
    shelfDays: 14,
    storage: '冷藏',
    note: '按包装标注为准',
  },
  {
    name: '猪肉',
    category: 'meat',
    defaultUnit: '斤',
    units: ['斤', 'kg', '盒', '份'],
    aliases: ['猪里脊', '里脊肉', '猪柳', '猪肉末'],
    shelfDays: 2,
    storage: '冷藏',
    note: '冷冻可延长至 90 天',
  },
  {
    name: '牛肉',
    category: 'meat',
    defaultUnit: '斤',
    units: ['斤', 'kg', '盒', '份'],
    aliases: ['牛里脊', '牛腩', '牛肉片'],
    shelfDays: 3,
    storage: '冷藏',
    note: '冷冻可延长保存',
  },
  {
    name: '鲈鱼',
    category: 'seafood',
    defaultUnit: '条',
    units: ['条', '斤', 'kg', '份'],
    aliases: ['海鲈鱼'],
    shelfDays: 1,
    storage: '冷藏',
    note: '建议当天食用',
  },
  {
    name: '虾',
    category: 'seafood',
    defaultUnit: '斤',
    units: ['斤', 'kg', '盒', '份'],
    aliases: ['基围虾', '明虾', '鲜虾'],
    shelfDays: 1,
    storage: '冷藏',
    note: '建议当天食用，冷冻可延长',
  },
  {
    name: '豆腐',
    category: 'bean',
    defaultUnit: '盒',
    units: ['盒', '块', '斤', 'kg', '份'],
    aliases: ['北豆腐', '南豆腐', '嫩豆腐'],
    shelfDays: 3,
    storage: '冷藏',
  },
  {
    name: '大米',
    category: 'staple',
    defaultUnit: '袋',
    units: ['袋', '斤', 'kg', '份'],
    aliases: ['东北大米', '珍珠米', '长粒香米'],
    shelfDays: 365,
    storage: '常温',
    note: '密封防潮',
  },
  {
    name: '面包',
    category: 'staple',
    defaultUnit: '袋',
    units: ['袋', '个', '盒', '份'],
    aliases: ['吐司', '全麦面包'],
    shelfDays: 5,
    storage: '常温',
    note: '冷冻可延长保存',
  },
  {
    name: '燕麦',
    category: 'staple',
    defaultUnit: '袋',
    units: ['袋', '盒', '斤', 'kg', '份'],
    aliases: ['燕麦片', '即食燕麦'],
    shelfDays: 365,
    storage: '常温',
    note: '密封防潮',
  },
  {
    name: '面条',
    category: 'staple',
    defaultUnit: '袋',
    units: ['袋', '把', '斤', 'kg', '份'],
    aliases: ['挂面', '鲜面条'],
    shelfDays: 180,
    storage: '常温',
  },
  {
    name: '花生油',
    category: 'condiment',
    defaultUnit: '瓶',
    units: ['瓶', '桶', 'L', '份'],
    aliases: ['食用油', '调和油'],
    shelfDays: 540,
    storage: '常温',
    note: '避光密封',
  },
  {
    name: '酱油',
    category: 'condiment',
    defaultUnit: '瓶',
    units: ['瓶', '袋', '份'],
    aliases: ['生抽', '老抽'],
    shelfDays: 365,
    storage: '常温',
    note: '开封后冷藏',
  },
  {
    name: '蜂蜜',
    category: 'condiment',
    defaultUnit: '瓶',
    units: ['瓶', '罐', '份'],
    shelfDays: 730,
    storage: '常温',
  },
]

function withAliases(name: string): string[] {
  return [name]
}

export const PANTRY_INGREDIENT_LIBRARY: PantryStandardIngredient[] = SEEDS.map((seed) => ({
  name: seed.name,
  aliases: seed.aliases || withAliases(seed.name).slice(1),
  category: seed.category,
  categoryLabel: CATEGORY_LABELS[seed.category],
  units: seed.units || [seed.defaultUnit],
  defaultUnit: seed.defaultUnit,
  shelfDays: seed.shelfDays ?? null,
  storage: seed.storage || '常温',
  note: seed.note || '',
  shelfChips: seed.shelfChips || [],
}))

const BY_NAME = new Map<string, PantryStandardIngredient>()
for (const item of PANTRY_INGREDIENT_LIBRARY) {
  BY_NAME.set(item.name, item)
  for (const alias of item.aliases) BY_NAME.set(alias, item)
}

function normalize(value: string): string {
  return value.trim().replace(/\s+/g, '').toLowerCase()
}

/** 精确命中标准名或别名；命中别名时仍返回标准名。 */
export function findPantryIngredient(name: string): PantryStandardIngredient | null {
  const key = normalize(name)
  if (!key) return null
  return BY_NAME.get(key) || null
}

/** 搜索联想：标准名优先、别名命中其次，最多返回 8 项。 */
export function searchPantryIngredients(
  query: string,
  limit = 8,
): PantryIngredientSuggestion[] {
  const key = normalize(query)
  const scored: Array<{ item: PantryStandardIngredient; score: number; aliasHit?: string }> = []
  for (const item of PANTRY_INGREDIENT_LIBRARY) {
    const name = normalize(item.name)
    let score = 0
    let aliasHit: string | undefined
    if (!key) {
      scored.push({ item, score: 0 })
      continue
    }
    if (name === key) score = 100
    else if (name.startsWith(key)) score = 80
    else if (name.includes(key)) score = 60
    for (const alias of item.aliases) {
      const aliasKey = normalize(alias)
      if (aliasKey === key) {
        score = Math.max(score, 95)
        aliasHit = aliasHit || alias
      } else if (aliasKey.startsWith(key)) {
        score = Math.max(score, 72)
        aliasHit = aliasHit || alias
      } else if (aliasKey.includes(key)) {
        score = Math.max(score, 50)
        aliasHit = aliasHit || alias
      }
    }
    if (score > 0) scored.push({ item, score, aliasHit })
  }
  return scored
    .sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name, 'zh-CN'))
    .slice(0, limit)
    .map(({ item, aliasHit }) => ({
      ...item,
      value: item.name,
      aliasHit: aliasHit && normalize(aliasHit) !== normalize(item.name) ? aliasHit : undefined,
    }))
}

/** 标准单位 + 常见单位兜底，允许用户自定义但不会落成空值。 */
export function pantryUnitOptions(item?: PantryStandardIngredient | null): string[] {
  const common = ['个', '斤', 'kg', '盒', '份', '袋', '瓶', '把', '根', '颗', '条', '块', '杯', 'L']
  return Array.from(new Set([...(item?.units || []), ...common]))
}

export const PANTRY_CATEGORY_LABELS = CATEGORY_LABELS
