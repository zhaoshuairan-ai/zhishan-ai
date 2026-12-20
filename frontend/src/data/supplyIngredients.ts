/**
 * 超市端要货食材目录。
 *
 * 复用「智膳厨房」现有菜品食材与家庭库存分类：
 * - 食材名来自 RECIPE_CATALOG 的 ingredients；
 * - 分类使用与 pantry / 供应链一致的 9 个分类；
 * - 供货库存中已有的食材会补上真实单位和分类。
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

export interface SupplyIngredientOption {
  name: string
  category: SupplyIngredientCategory
  categoryLabel: string
  unit: string
  source: 'inventory' | 'recipe' | 'common'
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

const CATEGORY_LABELS = Object.fromEntries(
  SUPPLY_CATEGORY_META.map((item) => [item.value, item.label]),
) as Record<SupplyIngredientCategory, string>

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
    /菜|瓜|茄|椒|菇|笋|萝卜|葱|姜|蒜|土豆|番茄|西红柿|西兰花|菠菜|生菜|芹|藕|玉米|山药|南瓜|冬瓜|丝瓜|苦瓜|青椒|彩椒/.test(
      name,
    )
  ) {
    return 'vegetable'
  }
  return 'other'
}

function inferUnit(name: string): string {
  if (/蛋|奶/.test(name)) return '箱'
  if (/米|面|粉丝|粉条/.test(name)) return '袋'
  if (/油|醋|酱油|料酒/.test(name)) return '桶'
  if (/鱼|虾|蟹|肉|鸡|鸭|菜|瓜|果|豆/.test(name)) return 'kg'
  return '份'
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

/**
 * 生成带分类的食材选项。
 * 供货库存中的食材优先，保证门店在要货时看到本店已有真实商品与单位。
 */
export function buildSupplyIngredients(inventory: SupplyInventory[] = []): SupplyIngredientOption[] {
  const map = new Map<string, SupplyIngredientOption>()

  for (const row of inventory) {
    const name = cleanName(row.ingredient_name)
    if (!isUsableName(name)) continue
    map.set(name, {
      name,
      category: (row.category as SupplyIngredientCategory) || inferCategory(name),
      categoryLabel: row.category_label || CATEGORY_LABELS[inferCategory(name)],
      unit: row.unit || inferUnit(name),
      source: 'inventory',
    })
  }

  for (const [name, category, unit] of COMMON_INGREDIENTS) {
    if (map.has(name)) continue
    map.set(name, {
      name,
      category,
      categoryLabel: CATEGORY_LABELS[category],
      unit,
      source: 'common',
    })
  }

  for (const recipe of RECIPE_CATALOG) {
    for (const [rawName] of recipe.ingredients) {
      const name = cleanName(rawName)
      if (!isUsableName(name) || map.has(name)) continue
      const category = inferCategory(name)
      map.set(name, {
        name,
        category,
        categoryLabel: CATEGORY_LABELS[category],
        unit: inferUnit(name),
        source: 'recipe',
      })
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

export function findSupplyIngredient(
  options: SupplyIngredientOption[],
  name: string,
): SupplyIngredientOption | undefined {
  return options.find((item) => item.name === name)
}

export function supplyCategoryLabel(category: string): string {
  return CATEGORY_LABELS[category as SupplyIngredientCategory] || category || '其他'
}
