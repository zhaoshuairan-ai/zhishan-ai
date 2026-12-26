import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { pantryApi } from '@/api'
import type { RecipePlan } from '@/api/types'
import { cachedUser } from '@/api/client'

/**
 * 今日方案的唯一全站数据源。
 *
 * 仪表盘、健康画像 / 3D 厨房、菜谱书和购物清单都读取这一份方案与热量，
 * 避免出现厨房 1110 kcal、首页 1494 kcal 的双口径。
 *
 * 重要约定：
 * 1. 只有「生成预览后明确应用」「打开历史方案」「AI 菜谱加入今日」才会更新；
 * 2. 切换城市、刷新天气、定位城市绝不改写本 store；
 * 3. 缓存按账号隔离，退出/切换账号时不会把上一个账号的方案带过去。
 */
const STORAGE_PREFIX = 'fsai_today_plan_v1'
const PREVIEW_PREFIX = 'fsai_today_plan_preview_v1'

function isPlaceholderMeal(meal: RecipePlan['meals'][number] | null | undefined): boolean {
  const name = String(meal?.name || '')
  return /库存不足|建议先补购|暂无可用|无法生成/.test(name)
}

function normalizePlan(candidate: RecipePlan | null | undefined): RecipePlan | null {
  if (!candidate) return null
  const meals = (candidate.meals || []).filter((meal) => !isPlaceholderMeal(meal))
  if (!meals.length) return null
  if (meals.length === (candidate.meals || []).length) return candidate
  return { ...candidate, meals, actual_meals: meals.length }
}

function isUsablePlan(candidate: RecipePlan | null | undefined): boolean {
  return Boolean(
    candidate?.meals?.some(
      (meal) =>
        !isPlaceholderMeal(meal) &&
        ((meal.ingredients || []).length > 0 ||
          (meal.main_ingredients || []).length > 0),
    ),
  )
}

function currentUserId(): string {
  const user = cachedUser<{ id?: number | string }>()
  return String(user?.id || 'guest')
}

function storageKey(userId: string): string {
  return `${STORAGE_PREFIX}:${userId}`
}

function previewKey(userId: string): string {
  return `${PREVIEW_PREFIX}:${userId}`
}

function readPendingPreviewId(userId: string): number {
  if (typeof window === 'undefined') return 0
  try {
    return Number(window.localStorage.getItem(previewKey(userId)) || 0)
  } catch {
    return 0
  }
}

function persistPendingPreviewId(userId: string, planId: number) {
  if (typeof window === 'undefined') return
  try {
    if (planId) window.localStorage.setItem(previewKey(userId), String(planId))
    else window.localStorage.removeItem(previewKey(userId))
  } catch {
    /* 隐私模式下仅保留本次会话内存态 */
  }
}

function readCachedPlan(userId: string): RecipePlan | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(storageKey(userId))
    if (!raw) return null
    return normalizePlan(JSON.parse(raw) as RecipePlan)
  } catch {
    return null
  }
}

function persistPlan(userId: string, plan: RecipePlan | null) {
  if (typeof window === 'undefined') return
  try {
    if (plan) {
      window.localStorage.setItem(storageKey(userId), JSON.stringify(plan))
    } else {
      window.localStorage.removeItem(storageKey(userId))
    }
  } catch {
    /* 隐私模式下保留内存态即可 */
  }
}

export const useTodayPlanStore = defineStore('todayPlan', () => {
  let activeUserId = currentUserId()
  let requestSeq = 0
  const plan = ref<RecipePlan | null>(readCachedPlan(activeUserId))
  /** 已生成但尚未点“应用为今日方案”的预览 id；重进页面时必须跳过它。 */
  const pendingPreviewId = ref(readPendingPreviewId(activeUserId))
  const loaded = ref(Boolean(plan.value))
  const loading = ref(false)
  const error = ref('')
  let inflight: Promise<void> | null = null

  const mealCount = computed(() => plan.value?.meals?.length || 0)
  const hasPlan = computed(() => mealCount.value > 0)

  const calories = computed(() => {
    if (!plan.value) return 0
    const declared = Math.round(Number(plan.value.nutrition_totals?.energy_kcal || 0))
    if (declared > 0) return declared
    return Math.round(
      (plan.value.meals || []).reduce(
        (sum, meal) => sum + Number(meal.nutrition?.energy_kcal || 0),
        0,
      ),
    )
  })

  const totals = computed(() => {
    const meals = plan.value?.meals || []
    const declared = plan.value?.nutrition_totals
    const sum = meals.reduce(
      (acc, meal) => {
        acc.calories += Number(meal.nutrition?.energy_kcal || 0)
        acc.protein_g += Number(meal.nutrition?.protein_g || 0)
        acc.fat_g += Number(meal.nutrition?.fat_g || 0)
        acc.carbs_g += Number(meal.nutrition?.carbs_g || 0)
        return acc
      },
      { calories: 0, protein_g: 0, fat_g: 0, carbs_g: 0 },
    )
    return {
      calories: calories.value || Math.round(sum.calories),
      protein_g: Math.round(Number(declared?.protein_g || sum.protein_g || 0)),
      fat_g: Math.round(sum.fat_g),
      carbs_g: Math.round(sum.carbs_g),
    }
  })

  function persistCurrent() {
    persistPlan(activeUserId, plan.value)
  }

  function clearPreview() {
    pendingPreviewId.value = 0
    persistPendingPreviewId(activeUserId, 0)
  }

  /** 预览生成后只登记“未应用 id”，绝不改今日方案。 */
  function markPreview(next: RecipePlan | null) {
    const planId = Number(next?.plan_id || 0)
    pendingPreviewId.value = planId
    persistPendingPreviewId(activeUserId, planId)
  }

  function setPlan(
    next: RecipePlan | null,
    options: { keepPreview?: boolean } = {},
  ) {
    plan.value = normalizePlan(next)
    loaded.value = true
    error.value = ''
    if (!options.keepPreview) clearPreview()
    persistCurrent()
  }

  function syncUser(userId?: number | string) {
    const nextId = String(userId || 'guest')
    if (nextId === activeUserId) return
    activeUserId = nextId
    requestSeq += 1
    inflight = null
    loading.value = false
    plan.value = readCachedPlan(activeUserId)
    pendingPreviewId.value = readPendingPreviewId(activeUserId)
    loaded.value = Boolean(plan.value)
    error.value = ''
  }

  async function ensureLoaded(force = false): Promise<void> {
    if (inflight) return inflight
    if (!force && loaded.value) return
    const seq = ++requestSeq
    const requestUserId = activeUserId
    inflight = (async () => {
      loading.value = true
      error.value = ''
      const baselinePlanId = plan.value?.plan_id || 0
      try {
        const data = await pantryApi.history(5)
        // 请求期间切换账号/退出：旧账号响应绝不能写进新账号。
        if (seq !== requestSeq || requestUserId !== activeUserId) return
        // 请求期间用户可能刚应用了新方案；此时不能被较旧的历史响应覆盖。
        if ((plan.value?.plan_id || 0) !== baselinePlanId) return
        const latest = (data.items || [])
          .map((item) => normalizePlan(item.result))
          .find(
            (item): item is RecipePlan =>
              Boolean(item) &&
              isUsablePlan(item) &&
              Number(item?.plan_id || 0) !== pendingPreviewId.value,
          )
        setPlan(latest || null, { keepPreview: true })
        loaded.value = true
      } catch (err) {
        if (seq === requestSeq && requestUserId === activeUserId) {
          error.value = (err as Error)?.message || '今日方案加载失败'
        }
        // 失败不标记 loaded，登录态恢复/页面重试时还能再拉一次；
        // 已有缓存继续保留，绝不在页面之间清空成 0。
      } finally {
        if (seq === requestSeq) {
          loading.value = false
          inflight = null
        }
      }
    })()
    return inflight
  }

  return {
    plan,
    loaded,
    loading,
    error,
    pendingPreviewId,
    mealCount,
    hasPlan,
    calories,
    totals,
    setPlan,
    markPreview,
    clearPreview,
    ensureLoaded,
    syncUser,
  }
})
