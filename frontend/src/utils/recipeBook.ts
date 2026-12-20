import type { PantryItem, RecipeIngredient, RecipeMeal, RecipePlan } from '@/api/types'

export type RecipeBookPageKind = 'overview' | 'meal'

export interface RecipeBookIngredientRow extends RecipeIngredient {
  /** 冰箱里是否已有（以后端 from_pantry + missing 双重判断） */
  inStock: boolean
  /** 是否需要补购 */
  missing: boolean
  statusLabel: string
  statusTone: 'stock' | 'expiring' | 'missing'
  fridgeItem: PantryItem | null
}

export interface RecipeBookPage {
  kind: RecipeBookPageKind
  key: string
  kicker: string
  title: string
  subtitle: string
  summary: string
  /** 总览页为 -1；菜谱页为 plan.meals 中的下标 */
  mealIndex: number
  meal: RecipeMeal | null
  meals: RecipeMeal[]
}

export interface RecipeBookHealthTip {
  label: string
  text: string
}

const MEAL_FALLBACK = ['早餐', '午餐', '晚餐', '加餐', '夜宵']

export function normalizeIngredientName(name: string): string {
  return String(name || '')
    .replace(/（.*?）/g, '')
    .replace(/\(.*?\)/g, '')
    .replace(/\s+/g, '')
    .trim()
    .toLocaleLowerCase()
}

export function mealCalories(meal: RecipeMeal | null | undefined): number {
  return Math.round(Number(meal?.nutrition?.energy_kcal || 0))
}

export function mealTypeLabel(meal: RecipeMeal | null | undefined, index = 0): string {
  return String(meal?.meal_type || MEAL_FALLBACK[index] || `第${index + 1}餐`)
}

export function buildRecipeBookPages(plan: RecipePlan | null | undefined): RecipeBookPage[] {
  const meals = (plan?.meals || []).filter(Boolean)
  if (!plan || !meals.length) return []
  const servings = Number(plan.servings || 0)
  return [
    {
      kind: 'overview',
      key: `overview-${plan.plan_id || 'draft'}`,
      kicker: '三餐总览',
      title: '今日三餐',
      subtitle: `${meals.length} 餐${servings ? ` · ${servings} 人份` : ''}`,
      summary: String(plan.summary || ''),
      mealIndex: -1,
      meal: null,
      meals,
    },
    ...meals.map((meal, index) => ({
      kind: 'meal' as const,
      key: `meal-${plan.plan_id || 'draft'}-${index}`,
      kicker: mealTypeLabel(meal, index),
      title: String(meal.name || '今日菜谱'),
      subtitle: `${mealCalories(meal)} kcal`,
      summary: String(meal.tips || ''),
      mealIndex: index,
      meal,
      meals,
    })),
  ]
}

function clipBookLine(value: string, max = 26): string {
  const text = String(value || '').replace(/\s+/g, ' ').trim()
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}

/** 3D 书页的简短行，最多 5 行，便于在 CanvasTexture 上阅读。 */
export function recipeBookPageLines(
  page: RecipeBookPage | null | undefined,
): string[] {
  if (!page) return []
  if (page.kind === 'overview') {
    return page.meals.slice(0, 4).map((meal, index) => {
      const calories = mealCalories(meal)
      return `${mealTypeLabel(meal, index)} · ${clipBookLine(meal.name || '今日菜谱', 16)}${calories ? ` · ${calories}kcal` : ''}`
    })
  }
  const meal = page.meal
  if (!meal) return []
  const rows = ingredientRows(meal)
  const inStock = rows.filter((row) => row.inStock).map((row) => row.name)
  const missing = rows.filter((row) => row.missing).map((row) => row.name)
  const lines: string[] = []
  if (inStock.length) lines.push(`食材：${clipBookLine(inStock.join('、'), 28)}（已有）`)
  if (missing.length) lines.push(`需购：${clipBookLine(missing.join('、'), 28)}`)
  const steps = (meal.steps || []).map((step) => String(step || '').trim()).filter(Boolean)
  if (steps[0]) lines.push(`做法：${clipBookLine(steps[0], 28)}`)
  if (steps[1]) lines.push(`继续：${clipBookLine(steps[1], 28)}`)
  const tip = String(meal.tips || '').trim()
  if (tip) lines.push(`贴士：${clipBookLine(tip, 30)}`)
  if (lines.length) return lines.slice(0, 5)
  return steps.slice(0, 4).map((step) => clipBookLine(step, 28))
}

export function ingredientRows(
  meal: RecipeMeal | null | undefined,
  items?: PantryItem[] | null,
): RecipeBookIngredientRow[] {
  if (!meal) return []
  const missingNames = new Set(
    (meal.missing || []).map((item) => normalizeIngredientName(item.name)).filter(Boolean),
  )
  const map = new Map<string, RecipeBookIngredientRow>()

  const add = (item: RecipeIngredient, forceMissing = false) => {
    const name = String(item.name || '').trim()
    if (!name) return
    const key = normalizeIngredientName(name)
    const wasMissing = forceMissing || missingNames.has(key) || item.from_pantry === false
    const existing = map.get(key)
    if (existing) {
      if (wasMissing || !existing.inStock) {
        existing.missing = true
        existing.inStock = false
        existing.statusTone = 'missing'
        existing.statusLabel = '需采购'
      }
      return
    }
    const inStock = !wasMissing
    const expiring = Boolean(item.expiring) && inStock
    map.set(key, {
      ...item,
      name,
      inStock,
      missing: !inStock,
      statusTone: inStock ? (expiring ? 'expiring' : 'stock') : 'missing',
      statusLabel: inStock ? (expiring ? '库存已有 · 临期' : '库存已有') : '需采购',
      fridgeItem: null,
    })
  }

  for (const item of meal.ingredients || []) add(item)
  for (const item of meal.missing || []) add({ ...item, from_pantry: false } as RecipeIngredient, true)

  for (const row of map.values()) {
    row.fridgeItem = findFridgeItem(row, items)
  }
  return [...map.values()]
}

export function findFridgeItem(
  ingredient: Pick<RecipeIngredient, 'name'> | null | undefined,
  items: PantryItem[] | null | undefined,
): PantryItem | null {
  const needle = normalizeIngredientName(ingredient?.name || '')
  if (!needle) return null
  const matches = (items || []).filter((item) => {
    const hay = normalizeIngredientName(item.name)
    if (!hay) return false
    return hay === needle || hay.includes(needle) || needle.includes(hay)
  })
  if (!matches.length) return null
  return [...matches].sort((a, b) => {
    const left = Number(a.days_left ?? 999)
    const right = Number(b.days_left ?? 999)
    if (left !== right) return left - right
    return Number(a.id) - Number(b.id)
  })[0]
}

export function attachFridgeMatches(
  rows: RecipeBookIngredientRow[],
  items: PantryItem[] | null | undefined,
): RecipeBookIngredientRow[] {
  return rows.map((row) => ({
    ...row,
    fridgeItem: findFridgeItem(row, items),
  }))
}

function suitabilityLabel(key: string): string {
  const normalized = String(key || '').trim().toLowerCase()
  const map: Record<string, string> = {
    hypertension: '高血压 · 低盐',
    low_sodium: '控盐',
    diabetes: '糖尿病 · 控糖',
    low_sugar: '控糖',
    gout: '痛风 · 低嘌呤',
    hyperuricemia: '高尿酸 · 低嘌呤',
    allergy: '过敏原',
    allergies: '过敏原',
    weight_loss: '减脂',
    fat_loss: '减脂',
    high_protein: '高蛋白',
    balanced: '均衡饮食',
    kidney: '肾功能',
    hyperlipidemia: '血脂',
  }
  return map[normalized] || key || '健康提示'
}

function includesAny(text: string, pattern: RegExp): boolean {
  return pattern.test(text)
}

/**
 * 健康提示：优先使用后端返回的 suitability，再根据画像补足
 * 低盐、控糖、低嘌呤、花生/海鲜过敏等关键提醒。
 */
export function buildHealthTips(
  meal: RecipeMeal | null | undefined,
  plan: RecipePlan | null | undefined,
): RecipeBookHealthTip[] {
  if (!meal) return []
  const tips: RecipeBookHealthTip[] = []
  const seen = new Set<string>()
  const add = (label: string, text: string) => {
    const cleanLabel = String(label || '健康提示').trim()
    const cleanText = String(text || '').trim()
    if (!cleanText) return
    const key = `${cleanLabel}|${cleanText}`.replace(/\s+/g, '')
    if (seen.has(key)) return
    seen.add(key)
    tips.push({ label: cleanLabel, text: cleanText })
  }

  for (const [key, value] of Object.entries(meal.suitability || {})) {
    if (!value) continue
    add(suitabilityLabel(key), String(value))
  }

  const profile = plan?.profile
  const conditions = (profile?.conditions || []).map((item) => String(item).toLowerCase())
  const conditionLabels = profile?.condition_labels || []
  const conditionText = [...conditions, ...conditionLabels].join(' ')
  const allergies = (profile?.allergies || []).map((item) => String(item)).filter(Boolean)
  const currentText = tips.map((tip) => `${tip.label} ${tip.text}`).join(' ')

  if (
    (conditions.some((item) => item === 'hypertension') || /高血压/.test(conditionText)) &&
    !includesAny(currentText, /低盐|控盐|少盐|少钠|钠/)
  ) {
    add('低盐', '少放盐、酱油和蚝油，出锅前再调味；汤菜尽量少喝汤。')
  }
  if (
    (conditions.some((item) => item === 'diabetes') || /糖尿病/.test(conditionText)) &&
    !includesAny(currentText, /控糖|低糖|少糖|糖/)
  ) {
    add('控糖', '不加糖、少勾芡，主食定量，搭配足量蔬菜和蛋白质。')
  }
  if (
    (conditions.some((item) => item === 'gout') || /痛风|高尿酸/.test(conditionText)) &&
    !includesAny(currentText, /低嘌呤|嘌呤|浓汤/)
  ) {
    add('低嘌呤', '少喝浓汤，肉类先焯水；避免海鲜、动物内脏和酒精。')
  }
  if (allergies.some((item) => /花生/.test(item)) && !includesAny(currentText, /花生/)) {
    add('避开花生', '花生及花生制品（花生油、花生酱）都要避开，留意酱料配料表。')
  }
  if (allergies.some((item) => /海鲜|虾|蟹|贝|鱼/.test(item)) && !includesAny(currentText, /海鲜|虾|蟹|贝/)) {
    add('避开海鲜', '避开鱼虾蟹贝等海鲜及海鲜制品，生熟砧板和锅具分开使用。')
  }
  if (allergies.length && !includesAny(currentText, /过敏/)) {
    add('过敏原', `已按画像避开花生/海鲜等过敏原：${allergies.join('、')}；食用前请再次确认配料。`)
  }
  if (
    (conditions.length || conditionLabels.length || allergies.length) &&
    !includesAny(currentText, /遵医嘱|医生|营养师/)
  ) {
    add('温馨提示', '食谱仅作日常参考，慢性病或过敏人群请结合医生/营养师建议。')
  }
  if (meal.tips) {
    const text = String(meal.tips)
    if (!includesAny(currentText, new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))) {
      add('营养师提示', text)
    }
  }
  return tips.slice(0, 7)
}

export function buildRecipeAskPrompt(
  plan: RecipePlan | null | undefined,
  meal: RecipeMeal,
  ingredient?: RecipeIngredient | null,
): string {
  const profile = plan?.profile
  const labels = [
    ...(profile?.condition_labels || []),
    ...(profile?.goal_labels || []),
  ].filter(Boolean)
  const allergies = (profile?.allergies || []).filter(Boolean)
  const missing = (meal.missing || []).map((item) => item.name).filter(Boolean)
  const health = [
    labels.length ? `健康目标：${labels.join('、')}` : '',
    allergies.length ? `过敏原：${allergies.join('、')}` : '',
    missing.length ? `当前缺料：${missing.join('、')}` : '',
  ]
    .filter(Boolean)
    .join('；')

  const base =
    `请以 AI 厨师的身份，结合我的健康画像${health ? `（${health}）` : ''}，` +
    `解释「${meal.name}」这道菜的烹饪关键、适合我的原因，` +
    '并给出缺少食材的替代方案和用量建议。'

  if (ingredient?.name) {
    return (
      `请以 AI 厨师的身份，解释「${meal.name}」里的「${ingredient.name}」` +
      `（用量：${ingredient.amount || '适量'}）在菜里的作用；` +
      '如果冰箱里没有它，可以换成哪些常见食材？请给出 1-2 个替换方案和用量，' +
      '同时注意我的健康画像和过敏原。'
    )
  }
  return base
}
