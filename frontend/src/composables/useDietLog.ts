import { computed, ref } from 'vue'
import { cachedUser } from '@/api/client'
import type { DishInfo } from '@/api/types'

const STORAGE_KEY = 'fsai_diet_log_v1'

export interface DietLogEntry {
  id: string
  slug: string
  dish_name: string
  category: string
  weight_g: number
  calories: number
  protein_g: number
  fat_g: number
  carbs_g: number
  /** 由食谱方案带入的主食材，旧记录没有该字段时由看板按菜名推断。 */
  main_ingredients?: string[]
  created_at: string
  day: string
}

function todayKey(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function readEntries(): DietLogEntry[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw) as DietLogEntry[]
    if (!Array.isArray(parsed)) return []
    return parsed.filter((entry) => entry?.day === todayKey())
  } catch {
    return []
  }
}

const entries = ref<DietLogEntry[]>(readEntries())

function persist() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries.value))
  } catch {
    /* 隐私模式下 localStorage 不可用时，保留内存态 */
  }
}

function makeId(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function atToday(hour: number, minute: number): string {
  const date = new Date()
  date.setHours(hour, minute, 0, 0)
  return date.toISOString()
}

const DEMO_MEALS: Array<Omit<DietLogEntry, 'id' | 'day' | 'created_at' | 'slug'> & {
  hour: number
  minute: number
}> = [
  {
    dish_name: '蓝莓燕麦酸奶杯',
    category: '早餐',
    weight_g: 320,
    calories: 386,
    protein_g: 18,
    fat_g: 11,
    carbs_g: 52,
    main_ingredients: ['蓝莓', '燕麦', '无糖酸奶'],
    hour: 8,
    minute: 15,
  },
  {
    dish_name: '香煎鸡胸糙米饭',
    category: '午餐',
    weight_g: 420,
    calories: 454,
    protein_g: 41,
    fat_g: 13,
    carbs_g: 46,
    main_ingredients: ['鸡胸肉', '糙米', '西兰花'],
    hour: 11,
    minute: 45,
  },
  {
    dish_name: '番茄豆腐汤配杂粮饭',
    category: '晚餐',
    weight_g: 460,
    calories: 498,
    protein_g: 26,
    fat_g: 14,
    carbs_g: 62,
    main_ingredients: ['番茄', '北豆腐', '杂粮饭'],
    hour: 18,
    minute: 20,
  },
  {
    dish_name: '无糖酸奶蓝莓',
    category: '加餐',
    weight_g: 180,
    calories: 156,
    protein_g: 8,
    fat_g: 4,
    carbs_g: 22,
    main_ingredients: ['无糖酸奶', '蓝莓'],
    hour: 15,
    minute: 30,
  },
]

let demoSeedChecked = false

/**
 * 演示账号首次进入时，写入一份可解释的今日饮食，保证“今日热量”不是 0。
 * 只在演示账号 + 今日无记录时执行一次，不覆盖用户后续手动添加/一键配餐的数据。
 */
export function seedDemoDietLog(): boolean {
  if (demoSeedChecked) return false
  const user = cachedUser<{ is_demo?: boolean }>()
  // 直接带 token 打开页面时，用户信息可能还没写入本地缓存；此时不锁定检查，
  // 等 Dashboard 监听 auth.user 后再补种一次，避免今日热量停在 0。
  if (!user?.is_demo) return false
  demoSeedChecked = true
  if (entries.value.length) return false
  entries.value = DEMO_MEALS.map((meal, index) => ({
    id: `demo-meal-${index + 1}`,
    slug: `demo-meal-${index + 1}`,
    dish_name: meal.dish_name,
    category: meal.category,
    weight_g: meal.weight_g,
    calories: meal.calories,
    protein_g: meal.protein_g,
    fat_g: meal.fat_g,
    carbs_g: meal.carbs_g,
    main_ingredients: meal.main_ingredients,
    created_at: atToday(meal.hour, meal.minute),
    day: todayKey(),
  }))
  persist()
  return true
}

export function useDietLog() {
  const totals = computed(() =>
    entries.value.reduce(
      (acc, entry) => {
        acc.calories += entry.calories
        acc.protein_g += entry.protein_g
        acc.fat_g += entry.fat_g
        acc.carbs_g += entry.carbs_g
        return acc
      },
      { calories: 0, protein_g: 0, fat_g: 0, carbs_g: 0 },
    ),
  )

  function addDish(dish: DishInfo, weightG?: number): DietLogEntry {
    const weight = Math.max(1, Number(weightG || dish.typical_portion_g || 100))
    const factor = weight / 100
    const entry: DietLogEntry = {
      id: makeId(),
      slug: dish.slug,
      dish_name: dish.dish_name,
      category: dish.category,
      weight_g: Math.round(weight),
      calories: Math.round(dish.calories_per_100g * factor * 10) / 10,
      protein_g: Math.round(dish.protein_per_100g * factor * 10) / 10,
      fat_g: Math.round(dish.fat_per_100g * factor * 10) / 10,
      carbs_g: Math.round(dish.carbs_per_100g * factor * 10) / 10,
      created_at: new Date().toISOString(),
      day: todayKey(),
    }
    entries.value = [...entries.value, entry]
    persist()
    return entry
  }

  function addMeal(input: {
    name: string
    calories: number
    protein_g: number
    fat_g: number
    carbs_g: number
    weight_g?: number
    category?: string
  }): DietLogEntry {
    const entry: DietLogEntry = {
      id: makeId(),
      slug: `record-${Date.now()}`,
      dish_name: input.name,
      category: input.category || '家常菜',
      weight_g: Math.max(0, Math.round(Number(input.weight_g || 0))),
      calories: Math.round(Number(input.calories) * 10) / 10,
      protein_g: Math.round(Number(input.protein_g) * 10) / 10,
      fat_g: Math.round(Number(input.fat_g) * 10) / 10,
      carbs_g: Math.round(Number(input.carbs_g) * 10) / 10,
      created_at: new Date().toISOString(),
      day: todayKey(),
    }
    entries.value = [...entries.value, entry]
    persist()
    return entry
  }

  /** 一键按晨报配餐：用新方案替换今日饮食，避免旧方案热量重复累计。 */
  function replaceToday(
    meals: Array<{
      name: string
      calories: number
      protein_g: number
      fat_g: number
      carbs_g: number
      weight_g?: number
      category?: string
      main_ingredients?: string[]
    }>,
  ) {
    entries.value = meals.map((meal, index) => ({
      id: makeId(),
      slug: `morning-plan-${Date.now()}-${index}`,
      dish_name: meal.name,
      category: meal.category || '家常菜',
      weight_g: Math.max(0, Math.round(Number(meal.weight_g || 0))),
      calories: Math.round(Number(meal.calories) * 10) / 10,
      protein_g: Math.round(Number(meal.protein_g) * 10) / 10,
      fat_g: Math.round(Number(meal.fat_g) * 10) / 10,
      carbs_g: Math.round(Number(meal.carbs_g) * 10) / 10,
      main_ingredients: (meal.main_ingredients || []).map((item) => String(item).trim()).filter(Boolean).slice(0, 4),
      created_at: new Date().toISOString(),
      day: todayKey(),
    }))
    persist()
    return entries.value
  }

  function removeEntry(id: string) {
    entries.value = entries.value.filter((entry) => entry.id !== id)
    persist()
  }

  function clearToday() {
    entries.value = []
    persist()
  }

  return { entries, totals, addDish, addMeal, replaceToday, removeEntry, clearToday }
}