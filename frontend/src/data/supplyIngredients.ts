/**
 * 超市端要货食材目录。
 *
 * 复用「智膳厨房」现有菜品食材与家庭库存分类：
 * - 食材名来自 RECIPE_CATALOG 的 ingredients；
 * - 分类使用与 pantry / 供应链一致的 9 个分类；
 * - 供货库存中已有的食材会补上真实库存、参考供货商与规范采购单位；
 * - 别名只用于搜索命中，展示与提交仍使用标准食材名，避免自由文本绕过 SKU 口径。
 */
import type { SupplyInventory } from '@/api/types'
import { RECIPE_CATALOG } from './recipeCatalog'

export type SupplyIngredientCategory =
  | 'vegetable'
  | 'fruit'
  | 'meat'
  | 'seafood'
  | 'egg_dairy'
  | 'staple'
  | 'bean'
  | 'condiment'
  | 'other'

export interface SupplyUnitOption {
  unit: string
  /** 1 个该单位约等于多少 kg，用于标准计量换算。 */
  kg_per_unit: number
}

export interface SupplyUnitProfile {
  primary_unit: string
  unit_options: SupplyUnitOption[]
  unit_factors: Record<string, number>
  spec_note: string
  /** 整鱼等按条报货时的单条重量区间（kg），用于生成“2kg≈4-5条”。 */
  piece_min_kg?: number
  piece_max_kg?: number
}

export interface SupplyIngredientOption {
  name: string
  category: SupplyIngredientCategory
  categoryLabel: string
  /** 主采购单位（兼容旧字段）。 */
  unit: string
  primary_unit: string
  alternate_units: string[]
  unit_options: SupplyUnitOption[]
  unit_factors: Record<string, number>
  spec_note: string
  piece_min_kg?: number
  piece_max_kg?: number
  aliases: string[]
  source: 'inventory' | 'recipe' | 'common'
  stock_quantity?: number
  stock_unit?: string
  supplier_name?: string
  stock_status?: string
  stock_status_label?: string
}

export const SUPPLY_CATEGORY_META: Array<{ value: SupplyIngredientCategory; label: string }> = [
  { value: 'vegetable', label: '蔬菜' },
  { value: 'fruit', label: '水果' },
  { value: 'meat', label: '肉禽' },
  { value: 'seafood', label: '水产' },
  { value: 'egg_dairy', label: '蛋奶' },
  { value: 'staple', label: '主食' },
  { value: 'bean', label: '豆制品' },
  { value: 'condiment', label: '调味料' },
  { value: 'other', label: '其他' },
]

/** 采购单位白名单：只允许标准库配置的单位，不允许自由文本输入。 */
export const SUPPLY_UNIT_OPTIONS = ['kg', '箱', '袋', '桶', '瓶', '盒', '份', '个', '把', '斤', '条', '只']

const CATEGORY_LABELS = Object.fromEntries(
  SUPPLY_CATEGORY_META.map((item) => [item.value, item.label]),
) as Record<SupplyIngredientCategory, string>

/**
 * 同义词分组：第一个词作为该组标准名候选，其余词作为别名。
 * 只影响搜索/命中，不会把“西红柿”直接改写成“番茄”，避免覆盖库存原始口径。
 */
const ALIAS_GROUPS: string[][] = [
  ['西红柿', '番茄', '洋柿子'],
  ['鲜鸡蛋', '鸡蛋', '土鸡蛋', '柴鸡蛋'],
  ['土豆', '马铃薯', '洋芋'],
  ['菜花', '花菜', '花椰菜'],
  ['西兰花', '绿花菜', '青花菜'],
  ['上海青', '小白菜', '青菜', '油菜'],
  ['冷鲜鸡胸肉', '鸡胸肉', '鸡脯肉'],
  ['猪里脊', '里脊肉', '猪柳'],
  ['东北大米', '大米', '珍珠米', '长粒香米'],
  ['低脂牛奶', '牛奶', '纯牛奶'],
  ['巴沙鱼柳', '巴沙鱼', '龙利鱼柳'],
  ['花生油', '食用油', '调和油'],
  ['小葱', '香葱', '葱'],
  ['生姜', '姜', '老姜'],
  ['大蒜', '蒜', '蒜瓣'],
  ['青椒', '柿子椒', '甜椒'],
  ['茄子', '紫茄', '长茄'],
  ['黄瓜', '青瓜'],
  ['胡萝卜', '红萝卜'],
  ['洋葱', '圆葱'],
]

const ALIAS_BY_NAME = new Map<string, string[]>()
const CANONICAL_BY_NAME = new Map<string, string>()
for (const [canonical, ...aliases] of ALIAS_GROUPS) {
  for (const name of [canonical, ...aliases]) {
    CANONICAL_BY_NAME.set(name, canonical)
    ALIAS_BY_NAME.set(name, [canonical, ...aliases].filter((item) => item !== name))
  }
}

const NON_INGREDIENT_WORDS = new Set([
  '水',
  '清水',
  '热水',
  '温水',
  '凉水',
  '适量',
  '少许',
  '若干',
  '适量盐',
  '少许盐',
])

/** 现有菜品食材未覆盖到的常见门店生鲜，保持同一套分类口径。 */
const COMMON_INGREDIENTS: Array<[string, SupplyIngredientCategory, string]> = [
  ['苹果', 'fruit', 'kg'],
  ['香蕉', 'fruit', 'kg'],
  ['橙子', 'fruit', 'kg'],
  ['梨', 'fruit', 'kg'],
  ['葡萄', 'fruit', 'kg'],
  ['柠檬', 'fruit', 'kg'],
  ['鲳鱼', 'seafood', 'kg'],
  ['带鱼', 'seafood', 'kg'],
  ['黄花鱼', 'seafood', 'kg'],
]

function inferCategory(name: string): SupplyIngredientCategory {
  if (/鱼|虾|蟹|贝|鱿|海参|海带|紫菜|蛤|蚝|带鱼|鲈鱼|三文鱼/.test(name)) return 'seafood'
  if (/蛋|奶|芝士|黄油|酸奶|奶油/.test(name)) return 'egg_dairy'
  if (/豆腐|豆干|豆皮|腐竹|黄豆|绿豆|红豆|黑豆|豆浆|豆芽|豆角/.test(name)) return 'bean'
  if (/米|面|粉丝|粉条|馒头|面包|饭|年糕|饺子|馄饨|燕麦|藜麦|挂面/.test(name)) return 'staple'
  if (/油|盐|酱|醋|料酒|糖|淀粉|胡椒|花椒|八角|桂皮|香叶|味精|鸡精|蚝油|生抽|老抽|香油|孜然|咖喱|腐乳|豆豉/.test(name)) {
    return 'condiment'
  }
  if (/鸡|鸭|鹅|猪|牛|羊|肉|排骨|里脊|培根|火腿|香肠|腊肠/.test(name)) return 'meat'
  if (/苹果|香蕉|橙|梨|葡萄|莓|柠檬|桃|芒果|水果|西瓜|哈密瓜/.test(name)) return 'fruit'
  if (
    /菜|瓜|茄|椒|菇|笋|萝卜|葱|姜|蒜|土豆|番茄|西红柿|洋芋|西兰花|菠菜|生菜|芹|藕|玉米|山药|南瓜|冬瓜|丝瓜|苦瓜|青椒|彩椒/.test(
      name,
    )
  ) {
    return 'vegetable'
  }
  return 'other'
}

interface UnitProfileSeed {
  primary: string
  units: Record<string, number>
  spec_note?: string
  piece_min_kg?: number
  piece_max_kg?: number
}

const CATEGORY_UNIT_UNITS: Record<SupplyIngredientCategory, Record<string, number>> = {
  vegetable: { kg: 1 },
  fruit: { kg: 1 },
  meat: { kg: 1 },
  seafood: { kg: 1 },
  egg_dairy: { 箱: 6, 盒: 0.6, 个: 0.06, kg: 1 },
  staple: { 袋: 25, kg: 1 },
  bean: { kg: 1, 盒: 0.3 },
  condiment: { 瓶: 0.5, 桶: 5, kg: 1 },
  other: { 份: 0.5, 盒: 0.6, 个: 0.06, kg: 1 },
}

const CATEGORY_PRIMARY_UNIT: Record<SupplyIngredientCategory, string> = {
  vegetable: 'kg',
  fruit: 'kg',
  meat: 'kg',
  seafood: 'kg',
  egg_dairy: '箱',
  staple: '袋',
  bean: 'kg',
  condiment: '瓶',
  other: '份',
}

/** 具体标准食材的规格配置；系数按单条/单盒均重维护。 */
const ITEM_UNIT_PROFILES: Record<string, UnitProfileSeed> = {
  鲳鱼: {
    primary: 'kg',
    units: { kg: 1, 条: 0.45 },
    spec_note: '约400-500g/条',
    piece_min_kg: 0.4,
    piece_max_kg: 0.5,
  },
  鲈鱼: {
    primary: 'kg',
    units: { kg: 1, 条: 0.6 },
    spec_note: '约500-700g/条',
    piece_min_kg: 0.5,
    piece_max_kg: 0.7,
  },
  黄花鱼: {
    primary: 'kg',
    units: { kg: 1, 条: 0.3 },
    spec_note: '约250-350g/条',
    piece_min_kg: 0.25,
    piece_max_kg: 0.35,
  },
  带鱼: {
    primary: 'kg',
    units: { kg: 1, 条: 0.5 },
    spec_note: '约400-600g/条',
    piece_min_kg: 0.4,
    piece_max_kg: 0.6,
  },
  鸡蛋: {
    primary: '盒',
    units: { 盒: 0.6, 个: 0.06, 箱: 6, kg: 1 },
    spec_note: '约10枚/盒，55-65g/枚',
  },
  鸭蛋: {
    primary: '盒',
    units: { 盒: 0.7, 个: 0.07, 箱: 7, kg: 1 },
    spec_note: '约10枚/盒，65-75g/枚',
  },
  鹌鹑蛋: {
    primary: '盒',
    units: { 盒: 0.3, 个: 0.01, 箱: 3, kg: 1 },
    spec_note: '约30枚/盒，约10g/枚',
  },
  东北大米: { primary: '袋', units: { 袋: 25, kg: 1 }, spec_note: '25kg/袋' },
  大米: { primary: '袋', units: { 袋: 25, kg: 1 }, spec_note: '25kg/袋' },
  面粉: { primary: '袋', units: { 袋: 25, kg: 1 }, spec_note: '25kg/袋' },
  低脂牛奶: {
    primary: '箱',
    units: { 箱: 6, 盒: 0.5, kg: 1 },
    spec_note: '约12盒/箱，250ml/盒',
  },
  牛奶: {
    primary: '箱',
    units: { 箱: 6, 盒: 0.5, kg: 1 },
    spec_note: '约12盒/箱，250ml/盒',
  },
  豆腐: { primary: '盒', units: { 盒: 0.3, kg: 1 }, spec_note: '约300g/盒' },
}

function knownUnitProfile(name: string): UnitProfileSeed | undefined {
  if (ITEM_UNIT_PROFILES[name]) return ITEM_UNIT_PROFILES[name]
  if (name.includes('鸡蛋') && !name.includes('皮蛋')) return ITEM_UNIT_PROFILES.鸡蛋
  if (name.includes('鸭蛋') && !name.includes('咸鸭蛋')) return ITEM_UNIT_PROFILES.鸭蛋
  if (name.includes('鹌鹑蛋')) return ITEM_UNIT_PROFILES.鹌鹑蛋
  // 兼容“冷冻鲳鱼/鲜鲈鱼”等库存名，避免同一 SKU 因前缀不同丢失条/公斤换算。
  for (const [key, profile] of Object.entries(ITEM_UNIT_PROFILES)) {
    if (key.length >= 2 && name.includes(key)) return profile
  }
  return undefined
}

/**
 * 标准食材库单位配置：主单位 + 可选辅助单位 + kg 换算系数 + 规格说明。
 * 所有单位都来自这张配置表，表单里不提供自由输入。
 */
export function supplyUnitProfile(name: string, category: SupplyIngredientCategory): SupplyUnitProfile {
  const categoryUnits = CATEGORY_UNIT_UNITS[category] || CATEGORY_UNIT_UNITS.other
  const known = knownUnitProfile(name)
  // 具体 SKU 的配置是完整单位白名单，不把分类默认单位混入。
  const units = known ? { ...known.units } : { ...categoryUnits }
  const primary = known?.primary || CATEGORY_PRIMARY_UNIT[category] || 'kg'
  const unitOptions = Object.entries(units).map(([unit, factor]) => ({
    unit,
    kg_per_unit: Number(factor.toFixed(4)),
  }))
  return {
    primary_unit: units[primary] ? primary : unitOptions[0]?.unit || 'kg',
    unit_options: unitOptions,
    unit_factors: Object.fromEntries(
      Object.entries(units).map(([unit, factor]) => [unit, Number(factor.toFixed(4))]),
    ),
    spec_note: known?.spec_note || '',
    piece_min_kg: known?.piece_min_kg,
    piece_max_kg: known?.piece_max_kg,
  }
}

/**
 * 规范采购单位：优先使用标准库主单位。生鲜按 kg、鸡蛋按盒、主食按袋、调味按瓶/桶。
 * 旧目录里“份”只允许用于其他类，避免出现“列表单位份、右侧单位 kg”。
 */
export function canonicalSupplyUnit(
  name: string,
  category: SupplyIngredientCategory,
  fallback?: string,
): string {
  const profile = supplyUnitProfile(name, category)
  if (profile.unit_options.some((item) => item.unit === profile.primary_unit)) {
    return profile.primary_unit
  }
  if (fallback && SUPPLY_UNIT_OPTIONS.includes(fallback)) return fallback
  return profile.unit_options[0]?.unit || '份'
}

function cleanName(raw: string): string {
  return raw
    .replace(/[（(].*?[）)]/g, '')
    .replace(/\s+/g, '')
    .trim()
}

function isUsableName(name: string): boolean {
  if (!name || name.length > 12) return false
  if (NON_INGREDIENT_WORDS.has(name)) return false
  if (/[0-9０-９]/.test(name)) return false
  if (/适量|少许|若干|按需/.test(name)) return false
  return true
}

function aliasKey(name: string): string {
  return CANONICAL_BY_NAME.get(name) || name
}

function aliasesFor(name: string): string[] {
  const aliases = ALIAS_BY_NAME.get(name) || []
  return [...new Set(aliases)].filter((item) => item !== name)
}

function upsertOption(
  map: Map<string, SupplyIngredientOption>,
  name: string,
  category: SupplyIngredientCategory,
  fallbackUnit: string,
  source: SupplyIngredientOption['source'],
): SupplyIngredientOption {
  const key = aliasKey(name)
  const existing = map.get(key)
  const profile = supplyUnitProfile(name, category)
  const unit = profile.primary_unit || canonicalSupplyUnit(name, category, fallbackUnit)
  if (existing) {
    existing.aliases = [...new Set([...existing.aliases, ...aliasesFor(name)])].filter(
      (item) => item !== existing.name,
    )
    if (source === 'inventory') existing.source = 'inventory'
    return existing
  }
  const option: SupplyIngredientOption = {
    name,
    category,
    categoryLabel: CATEGORY_LABELS[category],
    unit,
    primary_unit: unit,
    alternate_units: profile.unit_options
      .map((item) => item.unit)
      .filter((item) => item !== unit),
    unit_options: profile.unit_options,
    unit_factors: profile.unit_factors,
    spec_note: profile.spec_note,
    piece_min_kg: profile.piece_min_kg,
    piece_max_kg: profile.piece_max_kg,
    aliases: aliasesFor(name),
    source,
  }
  map.set(key, option)
  return option
}

/**
 * 生成带分类的食材选项。
 * 供货库存中的食材优先，保证门店在要货时看到本店已有真实商品、库存与参考供货商。
 */
export function buildSupplyIngredients(inventory: SupplyInventory[] = []): SupplyIngredientOption[] {
  const map = new Map<string, SupplyIngredientOption>()

  for (const row of inventory) {
    const name = cleanName(row.ingredient_name)
    if (!isUsableName(name)) continue
    const category = (row.category as SupplyIngredientCategory) || inferCategory(name)
    const option = upsertOption(map, name, category, row.unit || 'kg', 'inventory')
    option.stock_quantity = row.available_quantity
    option.stock_unit = row.unit || option.unit
    option.supplier_name = row.supplier_name
    option.stock_status = row.stock_status
    option.stock_status_label = row.stock_status_label
  }

  for (const [name, category, unit] of COMMON_INGREDIENTS) {
    if (!isUsableName(name)) continue
    upsertOption(map, name, category, unit, 'common')
  }

  for (const recipe of RECIPE_CATALOG) {
    for (const [rawName] of recipe.ingredients) {
      const name = cleanName(rawName)
      if (!isUsableName(name)) continue
      const category = inferCategory(name)
      upsertOption(map, name, category, canonicalSupplyUnit(name, category), 'recipe')
    }
  }

  return [...map.values()].sort((a, b) => {
    const orderA = SUPPLY_CATEGORY_META.findIndex((item) => item.value === a.category)
    const orderB = SUPPLY_CATEGORY_META.findIndex((item) => item.value === b.category)
    return orderA - orderB || a.name.localeCompare(b.name, 'zh-CN')
  })
}

export function groupSupplyIngredients(
  options: SupplyIngredientOption[],
): Array<{ label: string; options: SupplyIngredientOption[] }> {
  return SUPPLY_CATEGORY_META.map((category) => ({
    label: category.label,
    options: options.filter((item) => item.category === category.value),
  })).filter((group) => group.options.length > 0)
}

/** 按名称、别名、分类和单位搜索；搜索“西红柿”会命中“番茄”。 */
export function matchSupplyIngredient(
  option: SupplyIngredientOption,
  keyword: string,
): boolean {
  const query = keyword.replace(/\s+/g, '').toLowerCase()
  if (!query) return true
  const haystack = [
    option.name,
    option.categoryLabel,
    option.primary_unit,
    ...option.unit_options.map((item) => item.unit),
    option.supplier_name || '',
    ...option.aliases,
  ]
    .join(' ')
    .toLowerCase()
  if (haystack.includes(query)) return true
  return aliasKey(option.name).toLowerCase().includes(query) || aliasKey(query) === aliasKey(option.name)
}

export function findSupplyIngredient(
  options: SupplyIngredientOption[],
  name: string,
): SupplyIngredientOption | undefined {
  const normalized = name.replace(/[（(].*?[）)]/g, '').replace(/\s+/g, '').trim()
  if (!normalized) return undefined
  const key = aliasKey(normalized)
  return (
    options.find((item) => item.name === normalized) ||
    options.find((item) => item.aliases.includes(normalized)) ||
    options.find((item) => aliasKey(item.name) === key)
  )
}

export function supplyCategoryLabel(category: string): string {
  return CATEGORY_LABELS[category as SupplyIngredientCategory] || category || '其他'
}
