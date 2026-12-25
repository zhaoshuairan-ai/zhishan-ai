<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { dishApi, knowledgeApi } from '@/api'
import type { PantryItem, RecipeIngredient, RecipeMeal, RecipePlan } from '@/api/types'
import RecipeBookCard from '@/components/RecipeBookCard.vue'
import PantryBookFavorites from '@/components/PantryBookFavorites.vue'
import {
  RECIPE_CATALOG,
  type RecipeGroup,
  type RecipeHealthTag,
  type RecipeSeed,
} from '@/data/recipeCatalog'
import {
  buildHealthTips,
  buildRecipeBookPages,
  ingredientRows,
  mealCalories,
  mealTypeLabel,
  type RecipeBookIngredientRow,
  type RecipeBookPage,
} from '@/utils/recipeBook'
import { sanitizePlanSummary, weatherGuardianTip, type WeatherLike } from '@/utils/weather'

export interface RecipeBookPlanOptions {
  meals: number
  max_minutes: number
  servings: number
  budget: number
  preference: string
}

export type RecipeBookTab = 'today' | 'plan' | 'favorites' | 'library'

interface RecipeBookShopping {
  fresh: Array<{ name: string; amount: string }>
  grains?: Array<{ name: string; amount: string; note?: string }>
  staples: string[]
}

interface RecipeBookProfile {
  conditions?: string[]
  goals?: string[]
  allergies?: string[]
  notes?: string
  conditionLabels?: string[]
  goalLabels?: string[]
}

interface LibraryIngredientRow {
  name: string
  amount: string
  inStock: boolean
  staple: boolean
  needsShopping: boolean
  label: string
  fridgeItem?: PantryItem
}

interface LibraryRecipeStatus {
  recipe: RecipeSeed
  missing: number
  available: number
  mainCount: number
  canCook: boolean
}

interface RecipeWarning {
  tone: 'danger' | 'warning' | 'info'
  title: string
  text: string
}

const LIBRARY_PAGE_SIZE = 12
const LIBRARY_SIDE_SIZE = 6
const FILTER_CHIPS: Array<'全部' | RecipeGroup | RecipeHealthTag> = [
  '全部',
  '家常菜',
  '汤羹',
  '主食',
  '减脂',
  '控糖',
  '低嘌呤',
  '养胃',
  '高蛋白',
]
const SLOT_OPTIONS = ['早餐', '午餐', '晚餐', '加餐']
const STAPLE_WORDS = [
  '食用油', '橄榄油', '花生油', '香油', '辣椒油', '蚝油', '酱油', '生抽', '老抽',
  '香醋', '米醋', '陈醋', '白醋', '料酒', '淀粉', '白糖', '冰糖', '红糖', '盐',
  '胡椒粉', '胡椒', '花椒', '八角', '桂皮', '香叶', '味精', '鸡精', '豆瓣酱',
  '甜面酱', '黄豆酱', '番茄酱', '芝麻', '芝麻酱', '孜然', '咖喱', '五香粉',
  '十三香', '腐乳', '豆豉', '葱', '姜', '蒜', '香菜', '小米椒', '干辣椒',
  '泡椒', '辣椒面', '辣椒粉', '酵母', '小苏打', '沙拉酱', '火锅底料',
  '麻辣烫底料', '卤料包', '蒸鱼豉油', '辣椒酱', '花生酱', '蜂蜜', '清水', '水',
]
const INGREDIENT_ALIAS_GROUPS = [
  ['西红柿', '番茄'],
  ['土豆', '马铃薯'],
  ['花生', '花生米', '花生碎'],
  ['鸡蛋', '蛋', '蛋清', '蛋黄', '皮蛋', '鹌鹑蛋'],
  ['鸡腿', '鸡腿肉'],
  ['鸡胸肉', '鸡胸'],
  ['鸡肉', '鸡翅', '鸡翅根'],
  ['猪肉', '猪里脊', '五花肉', '猪肉末', '猪肉糜', '排骨', '猪排骨', '里脊', '肉末'],
  ['牛肉', '牛肉末', '牛肉饼', '牛里脊'],
  ['虾', '虾仁', '基围虾'],
  ['鱼', '鲈鱼', '草鱼', '鱼片'],
  ['豆腐', '嫩豆腐'],
  ['豆腐皮', '豆皮', '腐竹'],
  ['米饭', '大米'],
  ['牛奶', '纯牛奶'],
]
const ALLERGEN_FAMILIES: Record<string, string[]> = {
  小麦: ['小麦', '麸质'],
  麸质: ['麸质', '小麦'],
  海鲜: ['海鲜', '鱼', '虾', '蟹', '贝类', '牡蛎', '螺蛳', '鱿鱼', '章鱼'],
  鱼: ['鱼', '海鲜'],
  虾: ['虾', '海鲜'],
  蟹: ['蟹', '海鲜'],
  贝类: ['贝类', '牡蛎', '螺蛳', '海鲜'],
  牛奶: ['牛奶', '奶酪', '黄油', '酸奶', '乳制品'],
  乳制品: ['乳制品', '牛奶', '奶酪', '黄油', '酸奶'],
  鸡蛋: ['鸡蛋', '蛋'],
  大豆: ['大豆', '豆腐', '豆皮', '酱油', '生抽', '老抽', '豆瓣酱', '豆豉'],
  坚果: ['坚果', '杏仁', '腰果', '核桃', '开心果', '松子'],
  花生: ['花生'],
  芝麻: ['芝麻'],
}

interface SelectedIngredient {
  ingredient: RecipeBookIngredientRow
  meal: RecipeMeal
  mealIndex: number
}

const props = withDefaults(
  defineProps<{
    plan: RecipePlan | null
    page: number
    items?: PantryItem[]
    profile?: RecipeBookProfile
    drawerOpen?: boolean
    fallback?: boolean
    planning?: boolean
    addingToPlan?: boolean
    planAdded?: number
    shopping?: RecipeBookShopping
    weather?: WeatherLike
    tab?: RecipeBookTab
    planOptions?: RecipeBookPlanOptions
    previewPlan?: RecipePlan | null
    planApplying?: boolean
    hasHealthProfile?: boolean
    planError?: string
    favoriteCount?: number
  }>(),
  {
    items: () => [],
    profile: () => ({}),
    drawerOpen: false,
    fallback: false,
    planning: false,
    addingToPlan: false,
    planAdded: 0,
    shopping: () => ({ fresh: [], grains: [], staples: [] }),
    weather: () => ({}),
    tab: 'today',
    planOptions: () => ({ meals: 3, max_minutes: 30, servings: 2, budget: 30, preference: '' }),
    previewPlan: null,
    planApplying: false,
    hasHealthProfile: true,
    planError: '',
    favoriteCount: 0,
  },
)

const emit = defineEmits<{
  'update:open': [open: boolean]
  'update:page': [page: number]
  'update:tab': [tab: RecipeBookTab]
  'update:plan-options': [options: RecipeBookPlanOptions]
  generate: [options?: RecipeBookPlanOptions]
  'apply-plan': []
  scheduled: [payload: { plan: RecipePlan }]
  'purchase-favorite': [payload: { id: number; name: string }]
  'favorites-changed': []
  'start-cook': [meal: RecipeMeal, mealIndex: number]
  'ask-chef': [meal: RecipeMeal, mealIndex: number, ingredient: RecipeIngredient | null]
  'locate-ingredient': [
    payload: { ingredient: RecipeIngredient; fridgeItem: PantryItem; meal: RecipeMeal; mealIndex: number },
  ]
  'add-shopping': [meal: RecipeMeal, mealIndex: number]
  'add-to-plan': [payload: { recipe: RecipeSeed; meal: RecipeMeal; slot: string }]
}>()

const pages = computed<RecipeBookPage[]>(() => buildRecipeBookPages(props.plan))
const pageCount = computed(() => pages.value.length)
const maxPage = computed(() => Math.max(0, pageCount.value - 1))
const safePage = computed(() => {
  if (!pageCount.value) return 0
  return Math.min(Math.max(0, Math.round(Number(props.page) || 0)), maxPage.value)
})
const current = computed<RecipeBookPage | null>(() => pages.value[safePage.value] || null)
const isOverview = computed(() => current.value?.kind === 'overview')
const meal = computed<RecipeMeal | null>(() => current.value?.meal || null)
const ingredients = computed(() => ingredientRows(meal.value, props.items))
const healthTips = computed(() => buildHealthTips(meal.value, props.plan))
const missingCount = computed(() => ingredients.value.filter((row) => row.missing).length)
const missingRows = computed(() => ingredients.value.filter((row) => row.missing))
const calories = computed(() => mealCalories(meal.value))
/**
 * 旧方案里可能缓存了生成时的天气（例如 0℃），必须按当前全局天气重写，
 * 保证菜谱总览、HUD、三餐摘要和食谱规划说的是同一份天气。
 */
const overviewSummary = computed(() => {
  const raw = String(props.plan?.summary || '').trim()
  if (!raw) return ''
  return sanitizePlanSummary(raw, props.weather || {})
})
const totalMeals = computed(() => props.plan?.meals?.length || 0)
const totalCalories = computed(() =>
  (props.plan?.meals || []).reduce((sum, item) => sum + mealCalories(item), 0),
)
const calorieFormula = computed(() => {
  const values = (props.plan?.meals || []).map((item) => mealCalories(item)).filter((value) => value > 0)
  if (!values.length) return ''
  if (values.length === 1) return `${values[0]} kcal（餐卡取整值）`
  return `${values.join(' + ')} = ${totalCalories.value} kcal（按餐卡取整值逐餐相加）`
})
const totals = computed(() => {
  const raw = props.plan?.nutrition_totals || { energy_kcal: 0, protein_g: 0, sodium_mg: 0, sugar_g: 0 }
  return {
    energy_kcal: totalCalories.value || Math.round(Number(raw.energy_kcal || 0)),
    protein_g: Math.round(Number(raw.protein_g || 0)),
    sodium_mg: Math.round(Number(raw.sodium_mg || 0)),
    sugar_g: Math.round(Number(raw.sugar_g || 0)),
  }
})
const selectedIngredient = ref<SelectedIngredient | null>(null)
const direction = ref<'next' | 'prev'>('next')
const suppressClick = ref(false)
let suppressTimer: number | undefined

const pointer = ref({
  tracking: false,
  dragging: false,
  startX: 0,
  startY: 0,
  x: 0,
  pointerId: 0,
})

const activeTab = ref<RecipeBookTab>(props.tab || 'today')

const planDraft = reactive<RecipeBookPlanOptions>({ ...props.planOptions })
watch(
  () => props.planOptions,
  (options) => Object.assign(planDraft, options || {}),
  { deep: true },
)
watch(
  planDraft,
  (options) => emit('update:plan-options', { ...options }),
  { deep: true },
)
watch(
  () => props.tab,
  (tab) => {
    if (tab && tab !== activeTab.value) activeTab.value = tab
  },
)

const SLOT_SHORT: Record<string, string> = {
  早餐: '早',
  午餐: '午',
  晚餐: '晚',
  加餐: '加',
  夜宵: '夜',
}
const MEAL_COUNT_WORDS = ['', '一', '两', '三', '四', '五', '六']

type PlanLike = { meals?: RecipeMeal[] | null }

function mealSlots(plan: PlanLike | null | undefined): string[] {
  const meals = plan?.meals || []
  return meals.map((item, index) => {
    const label = mealTypeLabel(item, index)
    // 三餐用“早/午/晚”紧凑表达；两餐按需求保留“午餐/晚餐”全称。
    return meals.length === 3 ? SLOT_SHORT[label] || label : label
  })
}

function planTitle(plan: PlanLike | null | undefined, prefix = '今天吃'): string {
  const count = plan?.meals?.length || 0
  if (!count) return '今天还没有排餐'
  const word = MEAL_COUNT_WORDS[count] || String(count)
  return `${prefix}这${word}餐（${mealSlots(plan).join('/')}）`
}

const todayTitle = computed(() => planTitle(props.plan))
const appliedShortfall = computed(() => {
  const requested = Number(props.plan?.requested_meals || 0)
  const actual = props.plan?.meals?.length || 0
  return requested > actual ? { requested, actual } : null
})
const currentMealNames = computed(() => new Set((props.plan?.meals || []).map((item) => String(item.name || '').trim())))

const shoppingGapCopy = computed(() => {
  const fresh = props.shopping?.fresh || []
  const grains = props.shopping?.grains || []
  const staples = props.shopping?.staples || []
  if (fresh.length) return ''
  const stapleText = staples
    .map((item) => item.replace(/（.*?）/g, '').replace(/\s+/g, ''))
    .join('、')
  if (!stapleText && !grains.length) return '生鲜主料已备齐，常备调料也齐全，可以直接开火。'
  if (stapleText) return `生鲜主料已备齐；常备调料请确认：${stapleText}。`
  return '生鲜主料已备齐；常备调料也齐全。'
})
function isPlaceholderMeal(item: RecipeMeal | null | undefined): boolean {
  const name = String(item?.name || '')
  return /库存不足|建议先补购|暂无可用|无法生成/.test(name)
}

const previewMeals = computed(() =>
  (props.previewPlan?.meals || []).filter((item) => !isPlaceholderMeal(item)),
)
const previewPlaceholders = computed(() =>
  (props.previewPlan?.meals || []).filter((item) => isPlaceholderMeal(item)),
)
const previewCalories = computed(() =>
  previewMeals.value.reduce((sum, item) => sum + mealCalories(item), 0),
)
const previewCalorieFormula = computed(() => {
  const values = previewMeals.value.map((item) => mealCalories(item)).filter((value) => value > 0)
  if (!values.length) return ''
  return `${values.join(' + ')} = ${previewCalories.value} kcal（按餐卡取整值逐餐相加）`
})
const previewTitle = computed(() => {
  if (!props.previewPlan) return ''
  return planTitle({ ...props.previewPlan, meals: previewMeals.value }, '本次生成')
})
const previewShortfall = computed(() => {
  const plan = props.previewPlan
  if (!plan) return null
  const requested = Number(plan.requested_meals || planDraft.meals || 0)
  const actual = previewMeals.value.length
  if (requested > actual || previewPlaceholders.value.length) {
    return { requested, actual, placeholders: previewPlaceholders.value.length }
  }
  return null
})
const previewSlots = computed(() => mealSlots({ ...props.previewPlan, meals: previewMeals.value }))
const planGuardian = computed(() => props.previewPlan || props.plan)
const guardianWarnings = computed(() =>
  (planGuardian.value?.warnings || [])
    .map((warning) => String(warning))
    .filter(
      (warning) =>
        !/一票否决|规则引擎|AI 智能修正|AI 方案需修正/.test(warning),
    )
    .slice(0, 3),
)
const guardianTags = computed(() => {
  const tags: string[] = []
  const goals = props.profile?.goals || []
  const conditions = props.profile?.conditions || []
  if (goals.includes('weight_loss')) tags.push('减脂')
  if (goals.includes('low_sodium')) tags.push('控盐')
  if (goals.includes('high_protein')) tags.push('高蛋白')
  if (conditions.includes('gout')) tags.push('低嘌呤')
  if (conditions.includes('diabetes')) tags.push('控糖')
  for (const allergy of props.profile?.allergies || []) tags.push(`避开${allergy}`)
  return tags.filter((tag, index) => tags.indexOf(tag) === index).slice(0, 5)
})
const guardianWeather = computed(() => weatherGuardianTip(props.weather || {}))
const planWeatherText = computed(() => {
  const city = String(props.weather?.city || '当前城市').trim()
  const temperature = props.weather?.temperature
  const description = String(props.weather?.description || '天气平稳').trim()
  return `今日 ${city} ${temperature ?? '--'}°C ${description}`.replace(/\s+/g, ' ').trim()
})
const budgetLabel = computed(() =>
  planDraft.budget ? `单餐预算 ¥${planDraft.budget} 内` : '单餐不限预算',
)
const previewHealthTags = computed(() => {
  const tags: string[] = []
  const goals = props.profile?.goals || []
  const conditions = props.profile?.conditions || []
  if (goals.includes('weight_loss')) tags.push('减脂')
  if (goals.includes('low_sodium')) tags.push('控盐')
  if (goals.includes('high_protein')) tags.push('高蛋白')
  if (conditions.includes('hypertension')) tags.push('控血压')
  if (conditions.includes('gout')) tags.push('低嘌呤')
  if (conditions.includes('diabetes')) tags.push('控糖')
  for (const allergy of props.profile?.allergies || []) tags.push(`避开${allergy}`)
  return tags.filter((tag, index) => tags.indexOf(tag) === index)
})

function mainIngredientText(item: RecipeMeal): string {
  const list = (item.main_ingredients?.length ? item.main_ingredients : item.ingredients || [])
    .filter((ingredient) => ingredient.role !== 'auxiliary')
    .slice(0, 4)
  if (!list.length) return '主料以生成详情为准'
  return list.map((ingredient) => ingredient.name).filter(Boolean).join('、')
}

function missingIngredientText(item: RecipeMeal): string {
  return (item.missing || [])
    .map((ingredient) => ingredient.name)
    .filter(Boolean)
    .join('、')
}

function generateFromForm() {
  if (props.planning) return
  activeTab.value = 'plan'
  emit('update:tab', 'plan')
  emit('generate', {
    meals: Number(planDraft.meals),
    max_minutes: Number(planDraft.max_minutes),
    servings: Number(planDraft.servings),
    budget: Number(planDraft.budget),
    preference: planDraft.preference.trim(),
  })
}

function setBookTab(tab: RecipeBookTab) {
  activeTab.value = tab
  emit('update:tab', tab)
  if (tab === 'library') {
    libraryView.value = 'list'
    selectedRecipeName.value = ''
  } else {
    selectedIngredient.value = null
  }
}

const libraryView = ref<'list' | 'detail'>('list')
const searchQuery = ref('')
const categoryFilter = ref<'全部' | RecipeGroup | RecipeHealthTag>('全部')
const sortMode = ref<'default' | 'calories' | 'protein'>('default')
const pantryPriority = ref(false)
const onlyAvailable = ref(false)
const libraryPage = ref(0)
const selectedRecipeName = ref('')
const selectedSlot = ref('午餐')
const directoryOpen = ref(false)
const libraryLoading = ref(true)
const libraryError = ref('')
const pendingPlanSwitch = ref(false)
const catalog = ref<RecipeSeed[]>(cloneCatalog())
let pendingSwitchTimer: number | undefined

function cloneRecipe(recipe: RecipeSeed): RecipeSeed {
  return {
    ...recipe,
    aliases: [...recipe.aliases],
    groups: [...recipe.groups],
    tags: [...recipe.tags],
    ingredients: recipe.ingredients.map((pair) => [pair[0], pair[1]] as [string, string]),
    steps: [...recipe.steps],
    allergens: [...recipe.allergens],
  }
}

function cloneCatalog(): RecipeSeed[] {
  return RECIPE_CATALOG.map(cloneRecipe)
}

function normalizeText(value: unknown): string {
  return String(value ?? '')
    .toLowerCase()
    .replace(/[\s（）()、，,。·\-]/g, '')
}

function isStapleIngredient(name: string): boolean {
  const text = String(name || '').trim()
  if (!text) return false
  if (text === '清水' || text === '水') return true
  if (['油麦菜', '青菜', '油菜', '酸菜'].includes(text)) return false
  return STAPLE_WORDS.some((word) => text.includes(word))
}

function findPantryItem(name: string): PantryItem | undefined {
  const target = normalizeText(name)
  if (!target) return undefined
  const items = props.items || []
  const exact = items.find((item) => normalizeText(item.name) === target)
  if (exact) return exact
  const aliases = INGREDIENT_ALIAS_GROUPS.find((group) =>
    group.some((word) => target.includes(normalizeText(word)) || normalizeText(word).includes(target)),
  )
  if (aliases) {
    const matched = items.find((item) => {
      const itemName = normalizeText(item.name)
      return aliases.some((word) => {
        const alias = normalizeText(word)
        return itemName.includes(alias) || alias.includes(itemName)
      })
    })
    if (matched) return matched
  }
  return items.find((item) => {
    const itemName = normalizeText(item.name)
    return itemName.includes(target) || target.includes(itemName)
  })
}

function libraryIngredientRows(recipe: RecipeSeed): LibraryIngredientRow[] {
  return recipe.ingredients.map(([name, amount]) => {
    const fridgeItem = findPantryItem(name)
    const staple = isStapleIngredient(name)
    const inStock = Boolean(fridgeItem) || staple
    return {
      name,
      amount,
      inStock,
      staple,
      needsShopping: !inStock,
      label: fridgeItem ? '库存已有' : staple ? '常备' : '需采购',
      fridgeItem,
    }
  })
}

function libraryAvailability(recipe: RecipeSeed): LibraryRecipeStatus {
  const rows = libraryIngredientRows(recipe)
  const mainRows = rows.filter((row) => !row.staple)
  const missing = mainRows.filter((row) => row.needsShopping).length
  return {
    recipe,
    missing,
    available: Math.max(0, mainRows.length - missing),
    mainCount: mainRows.length,
    canCook: missing === 0,
  }
}

function librarySearchText(recipe: RecipeSeed): string {
  return normalizeText(
    [
      recipe.name,
      ...recipe.aliases,
      recipe.category,
      ...recipe.groups,
      ...recipe.tags,
      ...recipe.ingredients.map(([name]) => name),
    ].join(' '),
  )
}

const libraryStatuses = computed<LibraryRecipeStatus[]>(() =>
  catalog.value.map((recipe) => libraryAvailability(recipe)),
)

const catalogCount = computed(() => catalog.value.length)

const searchAndAvailabilityFiltered = computed(() => {
  const keyword = normalizeText(searchQuery.value)
  return libraryStatuses.value.filter((item) => {
    if (onlyAvailable.value && !item.canCook) return false
    if (!keyword) return true
    return librarySearchText(item.recipe).includes(keyword)
  })
})

function matchesCategory(item: LibraryRecipeStatus, filter: '全部' | RecipeGroup | RecipeHealthTag): boolean {
  if (filter === '全部') return true
  if (['家常菜', '汤羹', '主食'].includes(filter)) {
    return item.recipe.groups.includes(filter as RecipeGroup)
  }
  return item.recipe.tags.includes(filter as RecipeHealthTag)
}

const filterCounts = computed<Record<string, number>>(() => {
  const counts: Record<string, number> = { 全部: searchAndAvailabilityFiltered.value.length }
  for (const chip of FILTER_CHIPS) {
    if (chip === '全部') continue
    counts[chip] = searchAndAvailabilityFiltered.value.filter((item) => matchesCategory(item, chip)).length
  }
  return counts
})

const filteredLibrary = computed(() => {
  const filtered = searchAndAvailabilityFiltered.value.filter((item) =>
    matchesCategory(item, categoryFilter.value),
  )
  const list = [...filtered]
  if (pantryPriority.value) {
    list.sort((a, b) => {
      if (a.missing !== b.missing) return a.missing - b.missing
      if (a.available !== b.available) return b.available - a.available
      return a.recipe.calories - b.recipe.calories
    })
  }
  if (sortMode.value === 'calories') {
    list.sort((a, b) => a.recipe.calories - b.recipe.calories)
  } else if (sortMode.value === 'protein') {
    list.sort((a, b) => b.recipe.protein_g - a.recipe.protein_g)
  }
  return list
})

const libraryPageCount = computed(() => Math.max(1, Math.ceil(filteredLibrary.value.length / LIBRARY_PAGE_SIZE)))
const safeLibraryPage = computed(() =>
  Math.min(Math.max(0, libraryPage.value), Math.max(0, libraryPageCount.value - 1)),
)
const pagedLibrary = computed(() =>
  filteredLibrary.value.slice(safeLibraryPage.value * LIBRARY_PAGE_SIZE, (safeLibraryPage.value + 1) * LIBRARY_PAGE_SIZE),
)
const leftPageRecipes = computed(() => pagedLibrary.value.slice(0, LIBRARY_SIDE_SIZE))
const rightPageRecipes = computed(() => pagedLibrary.value.slice(LIBRARY_SIDE_SIZE, LIBRARY_PAGE_SIZE))
const libraryRangeLabel = computed(() => {
  if (!filteredLibrary.value.length) return '0 道菜'
  const start = safeLibraryPage.value * LIBRARY_PAGE_SIZE + 1
  const end = Math.min(filteredLibrary.value.length, (safeLibraryPage.value + 1) * LIBRARY_PAGE_SIZE)
  return `${start}-${end} / ${filteredLibrary.value.length}`
})

const selectedStatus = computed<LibraryRecipeStatus | null>(
  () => catalog.value.find((recipe) => recipe.name === selectedRecipeName.value)
    ? libraryAvailability(catalog.value.find((recipe) => recipe.name === selectedRecipeName.value) as RecipeSeed)
    : null,
)
const selectedRecipe = computed<RecipeSeed | null>(
  () => catalog.value.find((recipe) => recipe.name === selectedRecipeName.value) || null,
)
const selectedRecipeIngredientRows = computed<LibraryIngredientRow[]>(() =>
  selectedRecipe.value ? libraryIngredientRows(selectedRecipe.value) : [],
)
const selectedRecipeMissingCount = computed(() =>
  selectedRecipeIngredientRows.value.filter((row) => row.needsShopping).length,
)

const profileConditions = computed(() =>
  (props.profile?.conditions || []).map((item) => String(item).toLowerCase()),
)
const profileGoals = computed(() => (props.profile?.goals || []).map((item) => String(item).toLowerCase()))
const profileAllergies = computed(() =>
  (props.profile?.allergies || []).map((item) => String(item || '').trim()).filter(Boolean),
)

function allergenMatches(recipe: RecipeSeed): string[] {
  if (!profileAllergies.value.length) return []
  const recipeText = normalizeText([...recipe.allergens, ...recipe.ingredients.map(([name]) => name)].join(' '))
  const matches: string[] = []
  for (const allergy of profileAllergies.value) {
    const labels = ALLERGEN_FAMILIES[allergy] || [allergy]
    const hit = labels.find((label) => recipeText.includes(normalizeText(label)))
    if (hit) matches.push(`${allergy}（${hit}）`)
  }
  return matches
}

function recipeAllergyConflict(recipe: RecipeSeed): string[] {
  return allergenMatches(recipe)
}

const selectedAllergyMatches = computed(() =>
  selectedRecipe.value ? recipeAllergyConflict(selectedRecipe.value) : [],
)
const selectedAllergyConflict = computed(() => selectedAllergyMatches.value.length > 0)

const selectedRecipeWarnings = computed<RecipeWarning[]>(() => {
  const recipe = selectedRecipe.value
  if (!recipe) return []
  const warnings: RecipeWarning[] = []
  if (selectedAllergyMatches.value.length) {
    warnings.push({
      tone: 'danger',
      title: '过敏原拦截',
      text: `你的健康画像登记了「${selectedAllergyMatches.value.join('、')}」，这道菜含相关过敏原。请勿加入排餐或开始烹饪；如已误食并出现呼吸困难、皮疹等反应，请立即就医。`,
    })
  }
  const conditions = profileConditions.value
  const goals = profileGoals.value
  const has = (...words: string[]) =>
    conditions.some((item) => words.some((word) => item.includes(word))) ||
    (props.profile?.conditionLabels || []).some((item) => words.some((word) => String(item).includes(word)))
  if (has('gout', '痛风', '高尿酸')) {
    if (recipe.purine === 'high') {
      warnings.push({
        tone: 'danger',
        title: '高嘌呤风险',
        text: `${recipe.name}属于高嘌呤菜，痛风急性期应避免；缓解期也要控制份量，少喝汤汁。`,
      })
    } else if (recipe.purine === 'medium') {
      warnings.push({
        tone: 'warning',
        title: '中嘌呤提醒',
        text: '痛风/高尿酸人群建议控制份量，搭配蔬菜和足量饮水。',
      })
    }
  }
  if (has('hypertension', '高血压') && recipe.sodium === 'high') {
    warnings.push({
      tone: 'warning',
      title: '高钠提醒',
      text: '这道菜钠偏高；高血压人群少放盐、酱油和豆瓣酱，汤汁尽量少喝。',
    })
  }
  if (has('diabetes', '糖尿病') && (recipe.sugar === 'high' || recipe.carbs_g >= 60)) {
    warnings.push({
      tone: 'warning',
      title: '控糖提醒',
      text: '糖或主食碳水较高，糖尿病人群建议减少份量并监测血糖。',
    })
  }
  if (
    (goals.some((item) => item === 'weight_loss' || item === 'fat_loss') || has('weight_loss', '减脂')) &&
    (recipe.calories > 550 || recipe.fatLevel === 'high')
  ) {
    warnings.push({
      tone: 'warning',
      title: '减脂提醒',
      text: '热量或脂肪偏高，减脂期建议控制份量，搭配清炒蔬菜。',
    })
  }
  if (has('hyperlipidemia', '高血脂') && recipe.fatLevel === 'high') {
    warnings.push({
      tone: 'warning',
      title: '控脂提醒',
      text: '脂肪偏高，高血脂人群建议少油烹饪，去掉肥肉和皮。',
    })
  }
  if (has('gastritis', '胃炎', '胃病') && recipe.spicy) {
    warnings.push({
      tone: 'warning',
      title: '胃炎提醒',
      text: '这道菜辛辣，胃炎/胃病发作期建议避免，或改成不放辣椒的清淡做法。',
    })
  }
  if (has('kidney', '肾功能') && (recipe.protein_g >= 25 || recipe.sodium === 'high')) {
    warnings.push({
      tone: 'warning',
      title: '肾病饮食提醒',
      text: '蛋白质或钠较高，肾功能不全人群请按医生/营养师给定的份量食用。',
    })
  }
  if (conditions.includes('vegetarian') && recipe.allergens.some((item) => ['猪肉', '牛肉', '鸡肉', '羊肉'].includes(item))) {
    warnings.push({
      tone: 'warning',
      title: '素食提醒',
      text: '这道菜含肉类食材，与素食画像不符。',
    })
  }
  return warnings.slice(0, 5)
})

const selectedRecipeAlternatives = computed<LibraryRecipeStatus[]>(() => {
  const recipe = selectedRecipe.value
  if (!recipe || !selectedAllergyConflict.value) return []
  const groups = new Set(recipe.groups)
  return libraryStatuses.value
    .filter((item) => item.recipe.name !== recipe.name)
    .filter((item) => !recipeAllergyConflict(item.recipe).length)
    .sort((a, b) => {
      const aSimilar = a.recipe.groups.filter((group) => groups.has(group)).length
      const bSimilar = b.recipe.groups.filter((group) => groups.has(group)).length
      if (aSimilar !== bSimilar) return bSimilar - aSimilar
      if (a.canCook !== b.canCook) return a.canCook ? -1 : 1
      return a.recipe.calories - b.recipe.calories
    })
    .slice(0, 3)
})

const selectedRecipeHealthTags = computed<RecipeHealthTag[]>(() =>
  selectedRecipe.value
    ? selectedRecipe.value.tags.filter((tag) => ['高蛋白', '减脂', '控糖', '低嘌呤', '养胃'].includes(tag)).slice(0, 4)
    : [],
)

const selectedRecipeMeal = computed<RecipeMeal | null>(() => {
  const recipe = selectedRecipe.value
  if (!recipe) return null
  const rows = selectedRecipeIngredientRows.value
  const ingredients: RecipeIngredient[] = rows.map((row) => ({
    name: row.name,
    amount: row.amount,
    from_pantry: row.inStock,
    expiring: Boolean(row.fridgeItem && row.fridgeItem.status === 'expiring'),
    role: row.staple ? 'auxiliary' : 'main',
  }))
  const missing: RecipeIngredient[] = rows
    .filter((row) => row.needsShopping)
    .map((row) => ({
      name: row.name,
      amount: row.amount,
      from_pantry: false,
      expiring: false,
      role: 'main',
    }))
  const suitability: Record<string, string> = {}
  if (recipe.purine === 'low') suitability['低嘌呤'] = '嘌呤较低，适合日常轮换。'
  if (recipe.sodium === 'low') suitability['低盐'] = '钠含量估算较低，清淡烹饪更佳。'
  if (recipe.sugar === 'low' && recipe.carbs_g <= 35) suitability['控糖'] = '碳水适中，注意主食总量。'
  if (recipe.tags.includes('高蛋白')) suitability['高蛋白'] = '蛋白质较充足，有助于饱腹。'
  if (recipe.tags.includes('养胃')) suitability['养胃'] = '做法温和，适合肠胃敏感时。'
  if (recipe.spicy) suitability['胃炎注意'] = '含辣椒，胃炎发作期避免。'
  return {
    meal_type: selectedSlot.value,
    name: recipe.name,
    ingredients,
    main_ingredients: ingredients.filter((item) => item.role !== 'auxiliary'),
    auxiliary_ingredients: ingredients.filter((item) => item.role === 'auxiliary'),
    steps: recipe.steps,
    nutrition: {
      energy_kcal: recipe.calories,
      protein_g: recipe.protein_g,
      fat_g: recipe.fat_g,
      carbs_g: recipe.carbs_g,
      sodium_mg: recipe.sodium === 'high' ? 1200 : recipe.sodium === 'medium' ? 700 : 320,
      sugar_g: recipe.sugar === 'high' ? 25 : recipe.sugar === 'medium' ? 12 : 4,
    },
    suitability,
    tips: [recipe.healthTip, recipe.tip].filter(Boolean).join(' '),
    missing,
  }
})

const slotHasMeal = computed(() =>
  Boolean(props.plan?.meals?.some((item) => item.meal_type === selectedSlot.value)),
)
const addToPlanLabel = computed(() => {
  if (props.addingToPlan) return '正在加入今日排餐…'
  if (slotHasMeal.value && ['早餐', '午餐', '晚餐'].includes(selectedSlot.value)) {
    return `替换今日${selectedSlot.value}`
  }
  return `加入今日${selectedSlot.value}排餐`
})
const recipeDetailTagClass = (tag: string) => {
  if (tag === '高蛋白') return 'is-protein'
  if (tag === '低嘌呤') return 'is-purine'
  if (tag === '减脂') return 'is-light'
  if (tag === '养胃') return 'is-stomach'
  return ''
}

function riskLabel(level: string): string {
  if (level === 'high') return '高'
  if (level === 'medium') return '中'
  return '低'
}

const pageKey = computed(() => current.value?.key || 'empty')
const transitionName = computed(() => (props.fallback ? 'spread-fade' : `spread-${direction.value}`))

const dragStyle = computed(() => {
  if (!pointer.value.dragging) return undefined
  const rotate = props.fallback ? 0 : pointer.value.x / 22
  return {
    transform: `translateX(${pointer.value.x}px) rotateY(${rotate}deg)`,
    transition: 'none',
  }
})

watch(
  () => props.page,
  (next, previous) => {
    if (Number(next) < Number(previous)) direction.value = 'prev'
    else direction.value = 'next'
  },
)

watch(
  [() => props.page, pageCount],
  () => {
    if (pageCount.value && Number(props.page) !== safePage.value) emit('update:page', safePage.value)
  },
  { immediate: true },
)

watch(
  [() => props.page, () => props.plan?.plan_id, () => pageCount.value],
  () => {
    selectedIngredient.value = null
  },
)

watch(
  [searchQuery, categoryFilter, onlyAvailable, pantryPriority, sortMode],
  () => {
    libraryPage.value = 0
    if (libraryView.value === 'detail') libraryView.value = 'list'
  },
)

watch(libraryPageCount, (count) => {
  if (libraryPage.value > Math.max(0, count - 1)) libraryPage.value = Math.max(0, count - 1)
})

watch(
  () => props.plan?.meals?.length || 0,
  (count, previous) => {
    if (!count) {
      libraryView.value = 'list'
      return
    }
    if (!previous && !pendingPlanSwitch.value) setBookTab('today')
  },
)

function completePendingPlanSwitch() {
  if (!pendingPlanSwitch.value) return
  pendingPlanSwitch.value = false
  window.clearTimeout(pendingSwitchTimer)
  setBookTab('today')
  libraryView.value = 'list'
  selectedRecipeName.value = ''
}

watch(
  () =>
    `${props.plan?.plan_id || 0}:${(props.plan?.meals || [])
      .map((item) => `${item.meal_type}:${item.name}`)
      .join('|')}`,
  completePendingPlanSwitch,
)

// 重复加入同一道菜时，方案签名可能完全不变；用父组件的成功计数兜底切回方案页。
watch(() => props.planAdded, completePendingPlanSwitch)

function goTo(index: number) {
  if (!pageCount.value) return
  const target = Math.min(Math.max(0, index), maxPage.value)
  if (target !== safePage.value) emit('update:page', target)
}

function nextPage() {
  if (safePage.value < maxPage.value) goTo(safePage.value + 1)
}

function prevPage() {
  if (safePage.value > 0) goTo(safePage.value - 1)
}

function closeBook() {
  emit('update:open', false)
}

function goLibraryPage(index: number) {
  libraryPage.value = Math.min(Math.max(0, index), Math.max(0, libraryPageCount.value - 1))
}

function nextLibraryPage() {
  if (safeLibraryPage.value < libraryPageCount.value - 1) goLibraryPage(safeLibraryPage.value + 1)
}

function prevLibraryPage() {
  if (safeLibraryPage.value > 0) goLibraryPage(safeLibraryPage.value - 1)
}

function jumpCategory(chip: '全部' | RecipeGroup | RecipeHealthTag) {
  categoryFilter.value = chip
  libraryPage.value = 0
  libraryView.value = 'list'
  directoryOpen.value = false
}

function openRecipe(recipe: RecipeSeed) {
  selectedRecipeName.value = recipe.name
  selectedSlot.value = ['早餐', '午餐', '晚餐'].find((slot) =>
    Boolean(props.plan?.meals?.some((item) => item.meal_type === slot)),
  ) || '午餐'
  libraryView.value = 'detail'
  selectedIngredient.value = null
}

function backToLibrary() {
  libraryView.value = 'list'
  selectedRecipeName.value = ''
}

function addSelectedRecipeToPlan() {
  if (!selectedRecipeMeal.value || !selectedRecipe.value || selectedAllergyConflict.value) return
  if (props.addingToPlan) return
  pendingPlanSwitch.value = true
  window.clearTimeout(pendingSwitchTimer)
  pendingSwitchTimer = window.setTimeout(() => {
    pendingPlanSwitch.value = false
  }, 15000)
  emit('add-to-plan', {
    recipe: selectedRecipe.value,
    meal: selectedRecipeMeal.value,
    slot: selectedSlot.value,
  })
}

function startLibraryCooking() {
  if (!selectedRecipeMeal.value || selectedAllergyConflict.value) return
  emit('start-cook', selectedRecipeMeal.value, -1)
}

function askLibraryChef() {
  if (!selectedRecipeMeal.value) return
  emit('ask-chef', selectedRecipeMeal.value, -1, null)
}

function addLibraryToShopping() {
  if (!selectedRecipeMeal.value || selectedAllergyConflict.value) return
  emit('add-shopping', selectedRecipeMeal.value, -1)
}

function handleIngredient(row: RecipeBookIngredientRow) {
  if (!meal.value || !current.value) return
  // 缺料即使冰箱里有同名食材，也先打开详情说明“为什么仍建议补购”；
  // 库存已有的食材则直接定位到 3D 冰箱。
  if (row.fridgeItem && !row.missing) {
    emit('locate-ingredient', {
      ingredient: row,
      fridgeItem: row.fridgeItem,
      meal: meal.value,
      mealIndex: current.value.mealIndex,
    })
    return
  }
  selectedIngredient.value = {
    ingredient: row,
    meal: meal.value,
    mealIndex: current.value.mealIndex,
  }
}

function askChef() {
  if (!meal.value || !current.value) return
  emit('ask-chef', meal.value, current.value.mealIndex, null)
}

function startCooking() {
  if (!meal.value || !current.value) return
  emit('start-cook', meal.value, current.value.mealIndex)
}

function addMissingToShopping() {
  if (!meal.value || !current.value) return
  emit('add-shopping', meal.value, current.value.mealIndex)
}

function askChefAboutSelected() {
  const selected = selectedIngredient.value
  if (!selected) return
  emit('ask-chef', selected.meal, selected.mealIndex, selected.ingredient)
  selectedIngredient.value = null
}

function addSelectedToShopping() {
  const selected = selectedIngredient.value
  if (!selected) return
  emit('add-shopping', selected.meal, selected.mealIndex)
  selectedIngredient.value = null
}

function markDragHandled() {
  suppressClick.value = true
  window.clearTimeout(suppressTimer)
  suppressTimer = window.setTimeout(() => {
    suppressClick.value = false
  }, 0)
}

function onPointerDown(event: PointerEvent) {
  if (event.pointerType === 'mouse' && event.button !== 0) return
  const target = event.target as HTMLElement | null
  if (target?.closest('button, a, input, textarea, select, .ingredient-detail-card, .library-search')) return
  if (activeTab.value !== 'today') return
  if (safePage.value >= maxPage.value && safePage.value === 0) return
  pointer.value = {
    tracking: true,
    dragging: false,
    startX: event.clientX,
    startY: event.clientY,
    x: 0,
    pointerId: event.pointerId,
  }
}

function onPointerMove(event: PointerEvent) {
  const state = pointer.value
  if (!state.tracking || state.pointerId !== event.pointerId) return
  const dx = event.clientX - state.startX
  const dy = event.clientY - state.startY
  if (!state.dragging) {
    if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx)) {
      state.tracking = false
      return
    }
    if (Math.abs(dx) < 9 || Math.abs(dx) <= Math.abs(dy)) return
    state.dragging = true
    try {
      ;(event.currentTarget as HTMLElement | null)?.setPointerCapture?.(event.pointerId)
    } catch {
      /* 某些浏览器在拖动开始时不允许 capture，交给 pointerup 处理 */
    }
  }
  state.x = Math.max(-150, Math.min(150, dx))
}

function finishPointer(event?: PointerEvent) {
  const state = pointer.value
  if (!state.tracking) return
  const wasDragging = state.dragging
  const dx = state.x
  state.tracking = false
  state.dragging = false
  state.x = 0
  try {
    ;(event?.currentTarget as HTMLElement | null)?.releasePointerCapture?.(state.pointerId)
  } catch {
    /* ignore */
  }
  if (!wasDragging) return
  markDragHandled()
  if (activeTab.value === 'library') {
    if (dx <= -64) nextLibraryPage()
    else if (dx >= 64) prevLibraryPage()
    return
  }
  if (activeTab.value !== 'today') return
  if (dx <= -64) nextPage()
  else if (dx >= 64) prevPage()
}

function onPointerCancel() {
  const state = pointer.value
  state.tracking = false
  state.dragging = false
  state.x = 0
}

function onCaptureClick(event: MouseEvent) {
  if (!suppressClick.value) return
  event.preventDefault()
  event.stopPropagation()
  suppressClick.value = false
}

function onKeydown(event: KeyboardEvent) {
  const target = event.target as HTMLElement | null
  if (target && /INPUT|TEXTAREA|SELECT/.test(target.tagName)) return
  if (event.key === 'Escape') {
    event.preventDefault()
    closeBook()
    return
  }
  if (event.key === 'ArrowRight') {
    event.preventDefault()
    if (activeTab.value === 'library') nextLibraryPage()
    else if (activeTab.value === 'today') nextPage()
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    if (activeTab.value === 'library') prevLibraryPage()
    else if (activeTab.value === 'today') prevPage()
  }
}

function pageLabel(page: RecipeBookPage, index: number) {
  if (index === 0) return '总览'
  return mealTypeLabel(page.meal, page.mealIndex)
}

interface NutritionSource {
  caloriesPer100g: number
  proteinPer100g: number
  fatPer100g: number
  carbsPer100g: number
  portion?: number
  healthTip?: string
}

function roundOne(value: number): number {
  return Math.round(value * 10) / 10
}

async function loadLibraryNutrition() {
  libraryLoading.value = true
  libraryError.value = ''
  try {
    const [dishResult, knowledgeFirst] = await Promise.allSettled([
      dishApi.list({ page: 1, per_page: 60 }),
      knowledgeApi.list({ category: 'dish', page: 1, per_page: 50 }),
    ])
    const sources = new Map<string, NutritionSource>()
    if (dishResult.status === 'fulfilled') {
      for (const dish of dishResult.value.items || []) {
        sources.set(dish.dish_name, {
          caloriesPer100g: Number(dish.calories_per_100g || 0),
          proteinPer100g: Number(dish.protein_per_100g || 0),
          fatPer100g: Number(dish.fat_per_100g || 0),
          carbsPer100g: Number(dish.carbs_per_100g || 0),
          portion: Number(dish.typical_portion_g || 0) || undefined,
          healthTip: dish.health_tip || undefined,
        })
      }
    }
    const knowledgeItems: Array<{
      title?: string
      calories_per_100g?: number
      calories?: number
      protein_per_100g?: number
      protein?: number
      fat_per_100g?: number
      fat?: number
      carbs_per_100g?: number
      carbs?: number
      typical_portion_g?: number
    }> = []
    if (knowledgeFirst.status === 'fulfilled') {
      knowledgeItems.push(...(knowledgeFirst.value.items || []))
      const extraPages = Math.min(4, Math.max(0, Number(knowledgeFirst.value.pages || 1) - 1))
      if (extraPages > 0) {
        const pages = Array.from({ length: extraPages }, (_, index) => index + 2)
        const results = await Promise.allSettled(
          pages.map((page) => knowledgeApi.list({ category: 'dish', page, per_page: 50 })),
        )
        for (const result of results) {
          if (result.status === 'fulfilled') knowledgeItems.push(...(result.value.items || []))
        }
      }
    }
    for (const entry of knowledgeItems) {
      const name = String(entry.title || '').trim()
      if (!name) continue
      const caloriesPer100g = Number(entry.calories_per_100g || entry.calories || 0)
      if (!caloriesPer100g) continue
      sources.set(name, {
        caloriesPer100g,
        proteinPer100g: Number(entry.protein_per_100g || entry.protein || 0),
        fatPer100g: Number(entry.fat_per_100g || entry.fat || 0),
        carbsPer100g: Number(entry.carbs_per_100g || entry.carbs || 0),
        portion: Number(entry.typical_portion_g || 0) || undefined,
        healthTip: sources.get(name)?.healthTip,
      })
    }
    if (sources.size) {
      catalog.value = catalog.value.map((recipe) => {
        const source = sources.get(recipe.name)
        if (!source) return recipe
        const portion = source.portion || recipe.portion_g
        return {
          ...recipe,
          caloriesPer100g: roundOne(source.caloriesPer100g),
          portion_g: portion,
          calories: roundOne((source.caloriesPer100g * portion) / 100),
          protein_g: roundOne((source.proteinPer100g * portion) / 100),
          fat_g: roundOne((source.fatPer100g * portion) / 100),
          carbs_g: roundOne((source.carbsPer100g * portion) / 100),
          healthTip: source.healthTip || recipe.healthTip,
        }
      })
    }
  } catch {
    libraryError.value = '菜谱智库暂时离线，已使用内置菜谱数据'
  } finally {
    libraryLoading.value = false
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  void loadLibraryNutrition()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  window.clearTimeout(suppressTimer)
  window.clearTimeout(pendingSwitchTimer)
})
</script>

<template>
  <div
    class="pantry-recipe-book"
    :class="{ 'is-fallback': fallback, 'is-mobile': fallback }"
    role="presentation"
    @click.self="closeBook"
  >
    <section class="book-panel" role="dialog" aria-label="智膳家庭菜谱" aria-modal="true">
      <header class="book-topbar">
        <div class="book-brand">
          <span class="book-brand-icon" aria-hidden="true">📖</span>
          <div>
            <strong>智膳家庭菜谱</strong>
            <small>AI 配餐 · 暖奶油纸页 · 可翻页</small>
          </div>
        </div>
        <div class="book-topbar-actions">
          <button type="button" class="book-close" aria-label="合上菜谱" title="合上菜谱" @click="closeBook">×</button>
        </div>
      </header>

      <nav class="book-tabs" aria-label="菜谱书入口">
        <button
          type="button"
          class="book-tab"
          :class="{ active: activeTab === 'today' }"
          :aria-current="activeTab === 'today' ? 'page' : undefined"
          @click="setBookTab('today')"
        >
          <span class="book-tab-icon" aria-hidden="true">🍽️</span>
          <span>
            <strong>今日方案</strong>
            <small>{{ totalMeals ? `${totalMeals} 餐 · ${totalCalories} kcal` : '还没有排餐' }}</small>
          </span>
        </button>
        <button
          type="button"
          class="book-tab"
          :class="{ active: activeTab === 'plan' }"
          :aria-current="activeTab === 'plan' ? 'page' : undefined"
          @click="setBookTab('plan')"
        >
          <span class="book-tab-icon" aria-hidden="true">✨</span>
          <span>
            <strong>食谱规划</strong>
            <small>{{ previewPlan ? '生成预览待应用' : '按口味与库存生成' }}</small>
          </span>
        </button>
        <button
          type="button"
          class="book-tab"
          :class="{ active: activeTab === 'favorites' }"
          :aria-current="activeTab === 'favorites' ? 'page' : undefined"
          @click="setBookTab('favorites')"
        >
          <span class="book-tab-icon" aria-hidden="true">⭐</span>
          <span>
            <strong>我的收藏</strong>
            <small>{{ favoriteCount }} 道 · 可加入今日排期</small>
          </span>
        </button>
        <button
          type="button"
          class="book-tab"
          :class="{ active: activeTab === 'library' }"
          :aria-current="activeTab === 'library' ? 'page' : undefined"
          @click="setBookTab('library')"
        >
          <span class="book-tab-icon" aria-hidden="true">🔍</span>
          <span>
            <strong>菜谱库 / 想吃啥找啥</strong>
            <small>{{ catalogCount }} 道常见菜 · 按食材搜索</small>
          </span>
        </button>
      </nav>

      <template v-if="activeTab === 'today'">
      <div v-if="!pageCount" class="book-empty">
        <div class="book-cover-card">
          <span class="cover-script">ZHISHAN FAMILY COOKBOOK</span>
          <span class="cover-emblem" aria-hidden="true">🍊</span>
          <h2>智膳家庭菜谱</h2>
          <p>把今天的 AI 配餐，翻成一册有温度的菜谱。</p>
          <button type="button" class="cover-generate" @click="setBookTab('plan')">
            去食谱规划填写条件
          </button>
          <small>先确认餐数、份量、时间、预算和口味，再生成预览</small>
        </div>
      </div>

      <template v-else>
        <div class="book-stage">
          <button
            type="button"
            class="page-arrow prev"
            aria-label="上一页"
            :disabled="safePage <= 0"
            @click="prevPage"
          >
            ‹
          </button>

          <Transition :name="transitionName" mode="out-in">
            <div
              :key="pageKey"
              class="book-spread"
              :style="dragStyle"
              @pointerdown="onPointerDown"
              @pointermove="onPointerMove"
              @pointerup="finishPointer"
              @pointercancel="onPointerCancel"
              @click.capture="onCaptureClick"
            >
              <template v-if="isOverview">
                <section class="book-page left">
                  <div class="page-heading">
                    <span class="page-kicker">今日方案 · TODAY</span>
                    <h2>{{ todayTitle }}</h2>
                    <p class="page-note">标题与下方餐次严格一致；翻页或点选一餐，查看食材、步骤与健康提醒。</p>
                  </div>

                  <div class="overview-meals">
                    <button
                      v-for="(entry, index) in current?.meals || []"
                      :key="`${entry.meal_type}-${entry.name}-${index}`"
                      type="button"
                      class="overview-meal"
                      @click="goTo(index + 1)"
                    >
                      <span class="overview-meal-type">{{ mealTypeLabel(entry, index) }}</span>
                      <strong>{{ entry.name }}</strong>
                      <span class="overview-meal-meta">
                        🔥 {{ mealCalories(entry) }} kcal · 点击翻到这一页
                      </span>
                      <span class="overview-meal-arrow" aria-hidden="true">→</span>
                    </button>
                  </div>
                </section>

                <section class="book-page right">
                  <div class="page-heading">
                    <span class="page-kicker">一桌搭配 · NUTRITION</span>
                    <h2>营养与采购</h2>
                    <p class="page-note">今日 {{ totalMeals }} 餐 · {{ plan?.servings || 2 }} 人份</p>
                  </div>

                  <div class="macro-grid overview-macros">
                    <div class="macro-cell energy">
                      <small>总热量</small>
                      <strong>{{ totalCalories }}</strong>
                      <span>kcal</span>
                    </div>
                    <div class="macro-cell">
                      <small>蛋白质</small>
                      <strong>{{ Math.round(Number(totals.protein_g || 0)) }}</strong>
                      <span>g</span>
                    </div>
                    <div class="macro-cell">
                      <small>钠</small>
                      <strong>{{ Math.round(Number(totals.sodium_mg || 0)) }}</strong>
                      <span>mg</span>
                    </div>
                    <div class="macro-cell">
                      <small>糖</small>
                      <strong>{{ Math.round(Number(totals.sugar_g || 0)) }}</strong>
                      <span>g</span>
                    </div>
                  </div>

                  <p v-if="calorieFormula" class="overview-calorie-note">{{ calorieFormula }}</p>

                  <div class="overview-section">
                    <h3>🛒 还缺这些</h3>
                    <div v-if="shopping.fresh.length" class="shopping-pill-list">
                      <span v-for="item in shopping.fresh.slice(0, 8)" :key="item.name" class="shopping-pill">
                        {{ item.name }} <small>{{ item.amount }}</small>
                      </span>
                    </div>
                    <div v-else class="overview-empty-line">{{ shoppingGapCopy }}</div>
                    <div v-if="shopping.grains?.length" class="overview-grain-line">
                      主食杂粮还需：{{ shopping.grains.map((item) => item.name).join('、') }}
                    </div>
                    <div v-if="shopping.fresh.length && shopping.staples.length" class="shopping-staples">
                      <span v-for="item in shopping.staples.slice(0, 5)" :key="item">{{ item }}</span>
                    </div>
                  </div>

                  <p v-if="appliedShortfall" class="overview-shortfall-note">
                    本次请求 {{ appliedShortfall.requested }} 餐，因库存、时间或规则限制实际可执行
                    {{ appliedShortfall.actual }} 餐；缺少的餐次没有写入今日方案，可去采购后重新规划。
                  </p>
                  <p v-if="overviewSummary" class="overview-summary">{{ overviewSummary }}</p>
                  <button type="button" class="book-action primary overview-cta" @click="goTo(1)">
                    {{ pageCount > 1 ? '从第一餐开始 · 翻页 →' : '查看这一餐 →' }}
                  </button>
                </section>
              </template>

              <template v-else-if="meal">
                <section class="book-page left">
                  <div class="page-heading meal-heading">
                    <span class="page-kicker">{{ current?.kicker }} · RECIPE</span>
                    <h2>{{ meal.name }}</h2>
                    <div class="meal-tag-row">
                      <span class="meal-tag">🔥 {{ calories }} kcal</span>
                      <span v-if="meal.version" class="meal-tag">
                        {{ meal.version === 'chef' ? '大厨版' : '新手版' }}
                      </span>
                      <span v-if="missingRows.length" class="meal-tag is-warning">
                        缺 {{ missingRows.length }} 项
                      </span>
                    </div>
                  </div>

                  <div class="macro-grid">
                    <div class="macro-cell energy">
                      <small>热量</small>
                      <strong>{{ calories }}</strong>
                      <span>kcal</span>
                    </div>
                    <div class="macro-cell">
                      <small>碳水</small>
                      <strong>{{ Math.round(Number(meal.nutrition?.carbs_g || 0)) }}</strong>
                      <span>g</span>
                    </div>
                    <div class="macro-cell">
                      <small>蛋白质</small>
                      <strong>{{ Math.round(Number(meal.nutrition?.protein_g || 0)) }}</strong>
                      <span>g</span>
                    </div>
                    <div class="macro-cell">
                      <small>脂肪</small>
                      <strong>{{ Math.round(Number(meal.nutrition?.fat_g || 0)) }}</strong>
                      <span>g</span>
                    </div>
                  </div>

                  <div class="ingredient-head">
                    <h3>食材清单</h3>
                    <span>点击食材可定位冰箱</span>
                  </div>
                  <div class="ingredient-list">
                    <button
                      v-for="row in ingredients"
                      :key="`${row.name}-${row.statusTone}`"
                      type="button"
                      class="ingredient-row"
                      :class="[row.statusTone, { 'is-missing': row.missing }]"
                      @click.stop="handleIngredient(row)"
                    >
                      <span class="ingredient-dot" aria-hidden="true"></span>
                      <span class="ingredient-copy">
                        <strong>{{ row.name }}</strong>
                        <small>{{ row.amount || '适量' }}</small>
                      </span>
                      <span class="ingredient-status">{{ row.statusLabel }}</span>
                      <span class="ingredient-arrow" aria-hidden="true">›</span>
                    </button>
                    <p v-if="!ingredients.length" class="overview-empty-line">暂无食材明细，按家中现有食材烹饪即可。</p>
                  </div>
                </section>

                <section class="book-page right">
                  <div class="page-heading">
                    <span class="page-kicker">做法 · METHOD</span>
                    <h2>简单做，认真吃</h2>
                  </div>

                  <ol v-if="meal.steps?.length" class="step-list">
                    <li v-for="(step, index) in meal.steps" :key="index">{{ step }}</li>
                  </ol>
                  <p v-else class="overview-empty-line">暂无详细步骤，可按食材易熟程度依次下锅，少盐少油。</p>

                  <div class="tips-block">
                    <h3>健康提示</h3>
                    <ul v-if="healthTips.length" class="health-tips">
                      <li v-for="(tip, index) in healthTips" :key="`${tip.label}-${index}`">
                        <strong>{{ tip.label }}</strong>
                        <span>{{ tip.text }}</span>
                      </li>
                    </ul>
                    <p v-else class="overview-empty-line">少盐少油，食材充分加热；有慢性病或过敏请遵医嘱。</p>
                  </div>

                  <div class="meal-actions">
                    <button type="button" class="book-action primary" @click="startCooking">
                      🍳 开始烹饪
                    </button>
                    <button type="button" class="book-action" @click="askChef">
                      👨‍🍳 问 AI 厨师
                    </button>
                    <button
                      v-if="missingRows.length"
                      type="button"
                      class="book-action ghost"
                      @click="addMissingToShopping"
                    >
                      ＋ 缺料加入购物清单
                    </button>
                  </div>
                </section>
              </template>
            </div>
          </Transition>

          <button
            type="button"
            class="page-arrow next"
            aria-label="下一页"
            :disabled="safePage >= maxPage"
            @click="nextPage"
          >
            ›
          </button>
        </div>

        <footer class="book-footer">
          <div class="book-dots" aria-label="菜谱页">
            <button
              v-for="(entry, index) in pages"
              :key="entry.key"
              type="button"
              class="book-dot"
              :class="{ active: safePage === index }"
              :aria-current="safePage === index ? 'page' : undefined"
              @click="goTo(index)"
            >
              <span>{{ pageLabel(entry, index) }}</span>
            </button>
          </div>
          <div class="book-nav">
            <button type="button" :disabled="safePage <= 0" @click="prevPage">‹ 上一页</button>
            <span>{{ safePage + 1 }} / {{ pageCount }}</span>
            <button type="button" :disabled="safePage >= maxPage" @click="nextPage">下一页 ›</button>
          </div>
        </footer>
      </template>
      </template>

      <template v-else-if="activeTab === 'plan'">
        <div class="book-plan-shell">
          <header class="book-plan-head">
            <div>
              <span class="book-plan-kicker">FAMILY MEAL PLANNER</span>
              <h2>食谱规划</h2>
              <p>按家庭份量、时间和预算生成方案；先看预览，再决定是否应用为今日方案。</p>
            </div>
            <span class="book-plan-weather">{{ planWeatherText }}</span>
          </header>

          <p class="plan-condition-note">
            <span>本次规划条件</span>
            <strong>{{ planDraft.meals }} 餐</strong>
            <i>·</i>
            <strong>{{ planDraft.servings }} 人份</strong>
            <i>·</i>
            <strong>单餐 ≤ {{ planDraft.max_minutes }} 分钟</strong>
            <i>·</i>
            <strong>{{ budgetLabel }}</strong>
            <em>默认值 / 上次选择已回填</em>
          </p>

          <div class="book-plan-grid">
            <section class="book-plan-form" aria-label="生成食谱方案">
              <div class="plan-form-row">
                <label>
                  <span>规划餐数</span>
                  <select v-model.number="planDraft.meals">
                    <option v-for="count in [2, 3, 4, 5, 6]" :key="`meal-${count}`" :value="count">
                      {{ count }} 餐
                    </option>
                  </select>
                </label>
                <label>
                  <span>家庭份量</span>
                  <select v-model.number="planDraft.servings">
                    <option v-for="count in [1, 2, 3, 4, 5, 6]" :key="`serving-${count}`" :value="count">
                      {{ count }} 人份
                    </option>
                  </select>
                </label>
                <label>
                  <span>单餐时间</span>
                  <select v-model.number="planDraft.max_minutes">
                    <option v-for="minutes in [15, 20, 30, 45, 60, 90]" :key="`min-${minutes}`" :value="minutes">
                      {{ minutes }} 分钟
                    </option>
                  </select>
                </label>
                <label>
                  <span>单餐预算</span>
                  <select v-model.number="planDraft.budget">
                    <option :value="0">不限预算</option>
                    <option v-for="amount in [15, 20, 30, 40, 50, 80, 100]" :key="`budget-${amount}`" :value="amount">
                      ¥{{ amount }} 内
                    </option>
                  </select>
                </label>
              </div>

              <label class="plan-preference">
                <span>想吃什么 / 特殊要求</span>
                <textarea
                  v-model="planDraft.preference"
                  rows="3"
                  maxlength="500"
                  placeholder="例如：晚餐想吃鱼，少油少盐；早餐 20 分钟内完成；优先消耗临期食材"
                />
                <small>{{ planDraft.preference.length }} / 500</small>
              </label>

              <div class="plan-weather-note">
                <span aria-hidden="true">🌤️</span>
                <p>
                  {{ planWeatherText }} · 天气和城市与顶部 HUD、全局设置同源。
                </p>
              </div>

              <div class="plan-expiry-note">
                <strong>临期优先说明</strong>
                <p>生成方案优先推荐临期食材；实际库存消耗在「开始烹饪 / 确认烹饪」后扣减，生成与预览都不会扣库存。</p>
              </div>

              <button type="button" class="plan-generate-btn" :disabled="planning" @click="generateFromForm">
                {{ planning ? 'AI 正在按库存配餐…' : previewPlan ? '重新生成方案预览' : '生成食谱方案' }}
              </button>
              <p class="plan-generate-hint">
                生成结果会先停留在预览区，点击「应用为今日方案」后才会更新今日餐卡、总热量和营养采购。
              </p>
              <p v-if="planError" class="plan-error-note">{{ planError }}</p>

              <section class="plan-guardian-card">
                <div class="plan-guardian-title">
                  <span aria-hidden="true">🛡️</span>
                  <div>
                    <strong>AI 健康护航</strong>
                    <small>规则引擎复核过敏原、慢病禁忌与库存边界</small>
                  </div>
                </div>
                <div v-if="guardianTags.length" class="plan-guardian-tags">
                  <span v-for="tag in guardianTags" :key="`guard-${tag}`">{{ tag }}</span>
                </div>
                <ul>
                  <li v-if="!hasHealthProfile">还没有完整健康画像；建议先完善过敏原、慢病与目标，再生成个性化方案。</li>
                  <li v-if="guardianWeather">{{ guardianWeather }}</li>
                  <li v-for="(warning, index) in guardianWarnings" :key="`guard-warning-${index}`">{{ warning }}</li>
                  <li>生成结果会结合当前库存与临期食材；库存不足时只生成可执行的餐次，并在此明确提示。</li>
                </ul>
              </section>
            </section>

            <aside class="book-plan-preview" aria-label="食谱方案预览">
              <template v-if="previewPlan">
                <div class="plan-preview-head">
                  <span class="plan-preview-badge">本次生成 · 未应用</span>
                  <h3>{{ previewTitle }}</h3>
                  <p>
                    请求 {{ previewShortfall?.requested || previewPlan.requested_meals || previewMeals.length }} 餐，
                    实际可执行 {{ previewMeals.length }} 餐；应用前不会覆盖当前今日方案。
                  </p>
                </div>

                <p v-if="plan?.meals?.length" class="plan-preview-hold">
                  这是新预览（未应用），右侧展示的当前今日方案仍然保持不变。
                </p>

                <div v-if="previewShortfall" class="plan-shortfall">
                  <strong>为什么只有 {{ previewShortfall.actual }} 餐可执行？</strong>
                  <p>
                    你选择 {{ previewShortfall.requested }} 餐，但按当前库存、健康禁忌、单餐时间和规则引擎，
                    目前只能凑齐 {{ previewShortfall.actual }} 餐（{{ previewSlots.join('/') }}）。
                    <template v-if="previewShortfall.placeholders">
                      另有 {{ previewShortfall.placeholders }} 个餐次因库存不足只返回了“补购食材”占位提示，
                      不计入可执行餐次，也不会写进今日方案。
                    </template>
                    可先应用这些餐次，或去采购后重新生成。
                  </p>
                </div>

                <div class="plan-preview-totals">
                  <div>
                    <span>总能量</span>
                    <strong>{{ previewCalories }} kcal</strong>
                  </div>
                  <div>
                    <span>蛋白质</span>
                    <strong>{{ Math.round(Number(previewPlan.nutrition_totals?.protein_g || 0)) }} g</strong>
                  </div>
                  <div>
                    <span>钠</span>
                    <strong>{{ Math.round(Number(previewPlan.nutrition_totals?.sodium_mg || 0)) }} mg</strong>
                  </div>
                  <div>
                    <span>糖</span>
                    <strong>{{ Math.round(Number(previewPlan.nutrition_totals?.sugar_g || 0)) }} g</strong>
                  </div>
                </div>
                <p v-if="previewCalorieFormula" class="plan-calorie-formula">{{ previewCalorieFormula }}</p>

                <div class="plan-preview-checks" aria-label="本次生成条件核对">
                  <span>✅ 时间：单餐 ≤ {{ planDraft.max_minutes }} 分钟</span>
                  <span>✅ 预算：{{ budgetLabel }}</span>
                  <span v-for="tag in previewHealthTags" :key="`preview-health-${tag}`">✅ {{ tag }}</span>
                  <span v-if="!previewHealthTags.length">✅ 无特殊健康忌口</span>
                </div>

                <div class="plan-preview-meals">
                  <article v-for="(item, index) in previewMeals" :key="`preview-${index}-${item.name}`">
                    <span class="plan-meal-slot">{{ mealTypeLabel(item, index) }}</span>
                    <div>
                      <strong>{{ item.name }}</strong>
                      <small>🔥 {{ mealCalories(item) }} kcal · 主料：{{ mainIngredientText(item) }}</small>
                      <small v-if="item.missing?.length" class="plan-meal-missing">
                        🛒 需补购：{{ missingIngredientText(item) }}
                      </small>
                      <small v-else class="plan-meal-stocked">✅ 主料可由当前库存覆盖</small>
                    </div>
                  </article>
                </div>

                <button
                  type="button"
                  class="plan-apply-btn"
                  :disabled="planApplying || !previewMeals.length"
                  @click="emit('apply-plan')"
                >
                  {{ planApplying ? '正在应用…' : '应用为今日方案' }}
                </button>
                <small class="plan-apply-note">应用后更新今日方案、总热量、营养采购和 3D 场景底部餐卡。</small>

                <section v-if="plan?.meals?.length" class="plan-current-reference">
                  <div>
                    <span class="plan-current-reference-badge">当前今日方案 · 未被覆盖</span>
                    <strong>{{ totalMeals }} 餐 · {{ totalCalories }} kcal</strong>
                  </div>
                  <p>{{ plan.meals.map((item) => item.name).join(' / ') }}</p>
                </section>
              </template>

              <template v-else-if="plan?.meals?.length">
                <div class="plan-preview-head">
                  <span class="plan-preview-badge is-current">当前今日方案</span>
                  <h3>{{ todayTitle }}</h3>
                  <p>{{ totalMeals }} 餐 · {{ totalCalories }} kcal · 先填写左侧条件可生成新的预览。</p>
                </div>
                <div class="plan-current-meals">
                  <article v-for="(item, index) in plan.meals" :key="`current-${index}-${item.name}`">
                    <span class="plan-meal-slot">{{ mealTypeLabel(item, index) }}</span>
                    <div>
                      <strong>{{ item.name }}</strong>
                      <small>{{ mealCalories(item) }} kcal</small>
                    </div>
                  </article>
                </div>
                <p class="plan-current-note">
                  今日方案已保存并同步；重新生成时先看预览，不会直接覆盖。
                </p>
              </template>

              <div v-else class="plan-preview-empty">
                <span aria-hidden="true">📝</span>
                <h3>还没有今日方案</h3>
                <p>填好份量、时间和口味后生成第一份家庭食谱；预览确认后再应用。</p>
              </div>
            </aside>
          </div>
        </div>
      </template>

      <template v-else-if="activeTab === 'favorites'">
        <PantryBookFavorites
          :plan="plan"
          :count="favoriteCount"
          @scheduled="emit('scheduled', $event)"
          @purchase="emit('purchase-favorite', $event)"
          @removed="emit('favorites-changed')"
          @changed="emit('favorites-changed')"
        />
      </template>

      <template v-else>
        <div class="library-shell">
          <div class="library-search-row">
            <label class="library-search">
              <span aria-hidden="true">🔍</span>
              <input
                v-model="searchQuery"
                type="search"
                autocomplete="off"
                placeholder="搜索想吃的菜名/食材，如红烧肉、番茄"
                aria-label="搜索菜名或食材"
              />
              <button
                v-if="searchQuery"
                type="button"
                class="library-search-clear"
                aria-label="清空搜索"
                @click="searchQuery = ''"
              >
                ×
              </button>
            </label>
            <button
              type="button"
              class="library-directory-toggle"
              :class="{ active: directoryOpen }"
              @click="directoryOpen = !directoryOpen"
            >
              目录
            </button>
          </div>

          <div v-if="!plan?.meals?.length" class="library-hint">
            <span>还没有今日方案：搜一道想吃的菜，或去</span>
            <button type="button" @click="setBookTab('plan')">食谱规划填写条件</button>
          </div>

          <div v-if="libraryError" class="library-load-note">{{ libraryError }}</div>
          <div v-else-if="libraryLoading" class="library-load-note is-soft">正在和智膳智库同步菜谱营养…</div>

          <div v-if="directoryOpen" class="library-directory">
            <div class="directory-row">
              <span class="directory-label">按分类跳转</span>
              <div class="directory-chips">
                <button
                  v-for="chip in FILTER_CHIPS"
                  :key="`dir-${chip}`"
                  type="button"
                  :class="{ active: categoryFilter === chip }"
                  @click="jumpCategory(chip)"
                >
                  {{ chip }} <small>{{ filterCounts[chip] || 0 }}</small>
                </button>
              </div>
            </div>
            <div class="directory-row">
              <span class="directory-label">按页跳转</span>
              <div class="directory-chips">
                <button
                  v-for="index in libraryPageCount"
                  :key="`dir-page-${index}`"
                  type="button"
                  :class="{ active: safeLibraryPage === index - 1 }"
                  @click="goLibraryPage(index - 1); directoryOpen = false"
                >
                  第 {{ index }} 页
                </button>
              </div>
            </div>
          </div>

          <template v-if="libraryView === 'list'">
            <div class="library-filters" aria-label="菜谱分类">
              <button
                v-for="chip in FILTER_CHIPS"
                :key="chip"
                type="button"
                class="library-filter"
                :class="{ active: categoryFilter === chip }"
                @click="jumpCategory(chip)"
              >
                {{ chip }} <small>{{ filterCounts[chip] || 0 }}</small>
              </button>
            </div>

            <div class="library-controls">
              <label class="library-check">
                <input v-model="pantryPriority" type="checkbox" />
                <span>已有食材优先</span>
              </label>
              <label class="library-check">
                <input v-model="onlyAvailable" type="checkbox" />
                <span>只看现有食材可做</span>
              </label>
              <select v-model="sortMode" class="library-sort" aria-label="菜谱排序">
                <option value="default">默认排序</option>
                <option value="calories">热量从低到高</option>
                <option value="protein">蛋白质从高到低</option>
              </select>
              <span class="library-count">{{ libraryRangeLabel }}</span>
            </div>

            <div v-if="fallback" class="library-mobile-list">
              <div v-if="!filteredLibrary.length" class="library-empty">
                <span>🍳</span>
                <p>没有找到匹配的菜。换个关键词，或取消「只看现有食材可做」。</p>
                <button type="button" @click="searchQuery = ''; categoryFilter = '全部'; onlyAvailable = false">清空筛选</button>
              </div>
              <RecipeBookCard
                v-for="item in filteredLibrary"
                :key="`m-${item.recipe.name}`"
                :recipe="item.recipe"
                :missing="item.missing"
                :available="item.available"
                @open="openRecipe(item.recipe)"
              />
              <p v-if="filteredLibrary.length" class="library-mobile-end">
                共 {{ filteredLibrary.length }} 道菜 · 点一张卡片看食材和做法
              </p>
            </div>

            <template v-else>
              <div v-if="!filteredLibrary.length" class="library-empty library-empty-stage">
                <span>🍳</span>
                <p>没有找到匹配的菜。换个关键词，或取消「只看现有食材可做」。</p>
                <button type="button" @click="searchQuery = ''; categoryFilter = '全部'; onlyAvailable = false">清空筛选</button>
              </div>
              <div v-else class="book-stage library-stage">
                <button
                  type="button"
                  class="page-arrow prev"
                  aria-label="上一页菜谱"
                  :disabled="safeLibraryPage <= 0"
                  @click="prevLibraryPage"
                >
                  ‹
                </button>
                <Transition name="spread-fade" mode="out-in">
                  <div
                    :key="`lib-${safeLibraryPage}-${categoryFilter}-${searchQuery}-${onlyAvailable}-${pantryPriority}-${sortMode}`"
                    class="book-spread library-spread"
                    @pointerdown="onPointerDown"
                    @pointermove="onPointerMove"
                    @pointerup="finishPointer"
                    @pointercancel="onPointerCancel"
                    @click.capture="onCaptureClick"
                  >
                    <section class="book-page left library-page">
                      <div class="page-heading library-page-heading">
                        <span class="page-kicker">家庭菜谱库 · RECIPE INDEX</span>
                        <h2>{{ categoryFilter === '全部' ? '想吃啥，找啥' : categoryFilter }}</h2>
                        <p class="page-note">
                          {{ pantryPriority ? '已把现有食材能做的菜排在前面。' : '搜菜名、食材，点卡片看营养与做法。' }}
                        </p>
                      </div>
                      <div class="library-grid">
                        <RecipeBookCard
                          v-for="item in leftPageRecipes"
                          :key="`l-${item.recipe.name}`"
                          :recipe="item.recipe"
                          :missing="item.missing"
                          :available="item.available"
                          @open="openRecipe(item.recipe)"
                        />
                      </div>
                      <p v-if="!leftPageRecipes.length" class="library-page-empty">这一页还没有菜。</p>
                    </section>
                    <section class="book-page right library-page">
                      <div class="page-heading library-page-heading">
                        <span class="page-kicker">本页 {{ safeLibraryPage + 1 }} / {{ libraryPageCount }} · 共 {{ filteredLibrary.length }} 道</span>
                        <h2>继续翻，找灵感</h2>
                        <p class="page-note">每张卡片保留 2 个健康标签与采购数，分类和营养统计在下沿。点右侧箭头翻页。</p>
                      </div>
                      <div class="library-grid">
                        <RecipeBookCard
                          v-for="item in rightPageRecipes"
                          :key="`r-${item.recipe.name}`"
                          :recipe="item.recipe"
                          :missing="item.missing"
                          :available="item.available"
                          @open="openRecipe(item.recipe)"
                        />
                      </div>
                      <p v-if="!rightPageRecipes.length" class="library-page-empty">这一页只有左边的菜，翻到下一页看看。</p>
                    </section>
                  </div>
                </Transition>
                <button
                  type="button"
                  class="page-arrow next"
                  aria-label="下一页菜谱"
                  :disabled="safeLibraryPage >= libraryPageCount - 1"
                  @click="nextLibraryPage"
                >
                  ›
                </button>
              </div>

              <footer class="book-footer library-footer">
                <div class="book-dots" aria-label="菜谱库页码">
                  <button
                    v-for="index in libraryPageCount"
                    :key="`lib-dot-${index}`"
                    type="button"
                    class="book-dot"
                    :class="{ active: safeLibraryPage === index - 1 }"
                    :aria-current="safeLibraryPage === index - 1 ? 'page' : undefined"
                    @click="goLibraryPage(index - 1)"
                  >
                    {{ index }}
                  </button>
                </div>
                <div class="book-nav">
                  <button type="button" :disabled="safeLibraryPage <= 0" @click="prevLibraryPage">‹ 上一页</button>
                  <span>{{ safeLibraryPage + 1 }} / {{ libraryPageCount }}</span>
                  <button type="button" :disabled="safeLibraryPage >= libraryPageCount - 1" @click="nextLibraryPage">下一页 ›</button>
                </div>
              </footer>
            </template>
          </template>

          <template v-else-if="selectedRecipe">
            <div class="library-detail-shell">
              <div class="book-stage library-stage detail-stage">
                <div class="book-spread recipe-detail-spread">
                  <section class="book-page left recipe-detail-left">
                    <div class="recipe-detail-head">
                      <span class="recipe-detail-icon" aria-hidden="true">{{ selectedRecipe.icon }}</span>
                      <div>
                        <span class="page-kicker">{{ selectedRecipe.category }} · {{ selectedRecipe.source }}</span>
                        <h2>{{ selectedRecipe.name }}</h2>
                        <div class="recipe-health-tags">
                          <span
                            v-for="tag in selectedRecipeHealthTags"
                            :key="`detail-${tag}`"
                            class="recipe-health-tag"
                            :class="recipeDetailTagClass(tag)"
                          >
                            {{ tag }}
                          </span>
                          <span v-if="selectedRecipeMissingCount" class="recipe-health-tag is-shopping">
                            需采购 {{ selectedRecipeMissingCount }} 项
                          </span>
                          <span v-else class="recipe-health-tag is-ready">库存可做</span>
                        </div>
                      </div>
                    </div>

                    <div class="macro-grid recipe-macros">
                      <div class="macro-cell energy">
                        <small>每份热量</small>
                        <strong>{{ Math.round(selectedRecipe.calories) }}</strong>
                        <span>kcal</span>
                      </div>
                      <div class="macro-cell">
                        <small>碳水</small>
                        <strong>{{ Math.round(selectedRecipe.carbs_g) }}</strong>
                        <span>g</span>
                      </div>
                      <div class="macro-cell">
                        <small>蛋白质</small>
                        <strong>{{ Math.round(selectedRecipe.protein_g) }}</strong>
                        <span>g</span>
                      </div>
                      <div class="macro-cell">
                        <small>脂肪</small>
                        <strong>{{ Math.round(selectedRecipe.fat_g) }}</strong>
                        <span>g</span>
                      </div>
                    </div>
                    <p class="recipe-portion-note">
                      参考份量 {{ selectedRecipe.portion_g }}g · 嘌呤 {{ riskLabel(selectedRecipe.purine) }} · 钠 {{ riskLabel(selectedRecipe.sodium) }} · 添加糖 {{ riskLabel(selectedRecipe.sugar) }}
                    </p>

                    <div v-if="selectedRecipeWarnings.length" class="recipe-warning-list">
                      <div
                        v-for="(warning, index) in selectedRecipeWarnings"
                        :key="`warn-${index}`"
                        class="recipe-warning"
                        :class="`is-${warning.tone}`"
                      >
                        <strong>{{ warning.title }}</strong>
                        <span>{{ warning.text }}</span>
                      </div>
                    </div>

                    <div v-if="selectedAllergyConflict" class="recipe-alternatives">
                      <div class="recipe-alternatives-head">
                        <strong>换一道更安心的</strong>
                        <span>以下替代菜不含你登记的过敏原</span>
                      </div>
                      <div class="recipe-alternative-grid">
                        <RecipeBookCard
                          v-for="item in selectedRecipeAlternatives"
                          :key="`alt-${item.recipe.name}`"
                          :recipe="item.recipe"
                          :missing="item.missing"
                          :available="item.available"
                          compact
                          @open="openRecipe(item.recipe)"
                        />
                      </div>
                    </div>

                    <div class="recipe-ingredients">
                      <div class="recipe-section-head">
                        <h3>食材清单</h3>
                        <span>{{ selectedRecipeMissingCount ? `还差 ${selectedRecipeMissingCount} 项` : '库存已齐' }}</span>
                      </div>
                      <div class="recipe-ingredient-list">
                        <div
                          v-for="row in selectedRecipeIngredientRows"
                          :key="`ing-${row.name}`"
                          class="recipe-ingredient-row"
                          :class="{ 'needs-shopping': row.needsShopping, 'is-staple': row.staple }"
                        >
                          <span class="recipe-ingredient-status" :class="{ 'is-ready': row.inStock && !row.staple, 'is-staple': row.staple && !row.fridgeItem }">
                            {{ row.label }}
                          </span>
                          <strong>{{ row.name }}</strong>
                          <small>{{ row.amount }}</small>
                        </div>
                      </div>
                    </div>
                  </section>

                  <section class="book-page right recipe-detail-right">
                    <div class="page-heading">
                      <span class="page-kicker">做法 · METHOD</span>
                      <h2>一步一步做</h2>
                      <p class="page-note">共 {{ selectedRecipe.steps.length }} 步 · 少盐少油，食材充分加热</p>
                    </div>
                    <ol class="step-list recipe-steps">
                      <li v-for="(step, index) in selectedRecipe.steps" :key="`step-${index}`">{{ step }}</li>
                    </ol>

                    <div class="tips-block recipe-tips">
                      <h3>健康提示</h3>
                      <p class="recipe-tip-line">{{ selectedRecipe.healthTip }}</p>
                      <p v-if="selectedRecipe.tip" class="recipe-tip-line">💡 {{ selectedRecipe.tip }}</p>
                      <div v-if="selectedRecipe.allergens.length" class="recipe-allergen-line">
                        <strong>含过敏原：</strong>
                        <span v-for="allergen in selectedRecipe.allergens" :key="allergen">{{ allergen }}</span>
                      </div>
                      <p v-else class="recipe-allergen-line is-free">未标注常见过敏原，仍请核对酱料配料表。</p>
                    </div>

                    <div class="recipe-slot-picker">
                      <span>加入哪一餐</span>
                      <div class="recipe-slot-buttons">
                        <button
                          v-for="slot in SLOT_OPTIONS"
                          :key="slot"
                          type="button"
                          :class="{ active: selectedSlot === slot }"
                          :disabled="selectedAllergyConflict"
                          @click="selectedSlot = slot"
                        >
                          {{ slot }}
                        </button>
                      </div>
                    </div>

                    <div class="meal-actions library-actions">
                      <button
                        type="button"
                        class="book-action primary"
                        :disabled="selectedAllergyConflict || addingToPlan"
                        @click="addSelectedRecipeToPlan"
                      >
                        {{ addToPlanLabel }}
                      </button>
                      <button
                        type="button"
                        class="book-action primary"
                        :disabled="selectedAllergyConflict"
                        @click="startLibraryCooking"
                      >
                        🍳 开始烹饪
                      </button>
                      <button type="button" class="book-action" @click="askLibraryChef">
                        👨‍🍳 问 AI 厨师
                      </button>
                      <button
                        type="button"
                        class="book-action"
                        :disabled="selectedAllergyConflict"
                        @click="addLibraryToShopping"
                      >
                        ＋ 加采购清单
                      </button>
                      <button type="button" class="book-action ghost" @click="backToLibrary">
                        ← 返回菜谱库
                      </button>
                    </div>
                    <p v-if="selectedAllergyConflict" class="allergy-block-note">
                      已按健康画像拦截：这道菜不能加入排餐或开始烹饪。可以先看上面的替代菜。
                    </p>
                    <p class="recipe-disclaimer">营养与钠/糖为常见份量估算，不构成医学处方；慢病、孕期或过敏人群请遵医嘱。</p>
                  </section>
                </div>
              </div>
              <footer class="book-footer library-footer detail-footer">
                <button type="button" class="detail-footer-link" @click="setBookTab('today')">☰ 封面</button>
                <button type="button" class="detail-footer-link" @click="backToLibrary">← 返回菜谱库</button>
                <span class="detail-footer-note">点食材卡片可继续搜同类菜</span>
              </footer>
            </div>
          </template>
        </div>
      </template>

      <div v-if="selectedIngredient" class="ingredient-detail-backdrop" @click.self="selectedIngredient = null">
        <div class="ingredient-detail-card" role="dialog" aria-label="食材详情">
          <button
            type="button"
            class="ingredient-detail-close"
            aria-label="关闭食材详情"
            @click="selectedIngredient = null"
          >
            ×
          </button>
          <span class="detail-kicker">冰箱定位</span>
          <h3>{{ selectedIngredient.ingredient.name }}</h3>
          <p class="detail-amount">用量：{{ selectedIngredient.ingredient.amount || '适量' }}</p>
          <p class="detail-status" :class="selectedIngredient.ingredient.statusTone">
            {{ selectedIngredient.ingredient.statusLabel }}
          </p>
          <p class="detail-copy">
            {{
              selectedIngredient.ingredient.fridgeItem
                ? selectedIngredient.ingredient.missing
                  ? `冰箱里现有 ${selectedIngredient.ingredient.fridgeItem.quantity}${selectedIngredient.ingredient.fridgeItem.unit}，按本餐用量仍建议补购。`
                  : `冰箱里现有 ${selectedIngredient.ingredient.fridgeItem.quantity}${selectedIngredient.ingredient.fridgeItem.unit}。`
                : '冰箱库存里暂时没有定位到这项食材，已标记为需采购。'
            }}
          </p>
          <div class="detail-actions">
            <button type="button" class="book-action primary" @click="askChefAboutSelected">
              👨‍🍳 问 AI 替换
            </button>
            <button
              v-if="selectedIngredient.ingredient.missing"
              type="button"
              class="book-action"
              @click="addSelectedToShopping"
            >
              ＋ 加入购物清单
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.pantry-recipe-book {
  position: absolute;
  inset: 0;
  z-index: 70;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(14px, 2.4vh, 26px) clamp(16px, 2.8vw, 36px);
  overflow: hidden;
  pointer-events: auto;
  background: rgba(3, 18, 22, 0.62);
  backdrop-filter: blur(6px) saturate(0.94);
}

.book-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(1120px, 100%);
  max-width: 100%;
  min-width: 0;
  height: min(880px, 100%);
  max-height: 100%;
  container-type: inline-size;
  overflow: hidden;
  color: #36443a;
  border: 1px solid rgba(255, 255, 255, 0.72);
  border-radius: 30px;
  background:
    radial-gradient(circle at 92% 3%, rgba(255, 201, 125, 0.22), transparent 34%),
    radial-gradient(circle at 4% 92%, rgba(128, 207, 188, 0.18), transparent 40%),
    linear-gradient(155deg, rgba(255, 250, 237, 0.97), rgba(244, 253, 247, 0.94) 58%, rgba(233, 248, 241, 0.95));
  box-shadow: 0 32px 100px rgba(2, 15, 18, 0.58), inset 0 1px 0 rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(22px) saturate(1.08);
  pointer-events: auto;
  animation: book-panel-in 0.3s cubic-bezier(0.2, 0.85, 0.3, 1);
}

@keyframes book-panel-in {
  from {
    opacity: 0;
    transform: translateY(14px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.book-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex: 0 0 auto;
  padding: 12px 15px 10px 17px;
  border-bottom: 1px solid rgba(131, 159, 136, 0.18);
  background: linear-gradient(180deg, rgba(255, 252, 243, 0.78), rgba(247, 253, 247, 0.46));
}

.book-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.book-brand-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  border-radius: 12px;
  font-size: 19px;
  background: linear-gradient(145deg, #fff2d8, #d9f4e5);
  box-shadow: inset 0 -3px 0 rgba(110, 156, 123, 0.12), 0 5px 14px rgba(80, 120, 90, 0.08);
}

.book-brand > div {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.book-brand strong {
  overflow: hidden;
  color: #234338;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.02em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.book-brand small {
  margin-top: 2px;
  overflow: hidden;
  color: #84988a;
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.book-topbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.book-page-chip {
  padding: 4px 8px;
  border: 1px solid rgba(137, 168, 143, 0.2);
  border-radius: 999px;
  color: #6d8676;
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
  background: rgba(255, 252, 244, 0.62);
}

.book-close {
  width: 30px;
  height: 30px;
  border: 1px solid rgba(139, 167, 145, 0.22);
  border-radius: 50%;
  color: #657c6d;
  font-size: 20px;
  line-height: 1;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.96), rgba(231, 247, 239, 0.9));
  transition: transform 0.18s ease, background 0.18s ease;
}

.book-close:hover {
  transform: rotate(6deg) scale(1.04);
  background: #fffdf5;
}

/* ---------- 空状态：合上的封面 ---------- */
.book-empty {
  display: flex;
  flex: 1;
  min-height: 0;
  align-items: center;
  justify-content: center;
  padding: 20px;
  overflow: hidden;
}

.book-cover-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: min(380px, 100%);
  max-height: 100%;
  aspect-ratio: 0.78;
  padding: 30px 28px;
  overflow: hidden;
  text-align: center;
  border: 1px solid rgba(255, 255, 255, 0.76);
  border-radius: 24px 34px 34px 24px;
  background:
    radial-gradient(circle at 84% 12%, rgba(255, 178, 112, 0.34), transparent 35%),
    radial-gradient(circle at 14% 88%, rgba(110, 201, 174, 0.26), transparent 40%),
    linear-gradient(145deg, #fff7e4, #fbefd6 54%, #eef9ef);
  box-shadow: 0 22px 50px rgba(71, 93, 65, 0.18), inset 0 0 0 8px rgba(255, 255, 255, 0.36);
}

.book-cover-card::before {
  content: '';
  position: absolute;
  left: 16px;
  top: 18px;
  bottom: 18px;
  width: 10px;
  border-radius: 999px;
  background: linear-gradient(180deg, #8fd9c2, #5bb9a1 68%, #f2b36c);
  box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.35);
}

.book-cover-card::after {
  content: '';
  position: absolute;
  inset: 14px;
  border: 1px dashed rgba(121, 164, 139, 0.35);
  border-radius: 18px 26px 26px 18px;
  pointer-events: none;
}

.cover-script {
  color: #8c9e8b;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.2em;
}

.cover-emblem {
  margin-top: 10px;
  font-size: 42px;
  filter: drop-shadow(0 7px 8px rgba(221, 144, 70, 0.22));
}

.book-cover-card h2 {
  margin: 8px 0 6px;
  color: #264638;
  font-size: clamp(27px, 4vw, 38px);
  font-weight: 900;
  letter-spacing: 0.06em;
}

.book-cover-card p {
  max-width: 250px;
  margin: 0 0 20px;
  color: #718474;
  font-size: 12px;
  line-height: 1.7;
}

.cover-generate {
  position: relative;
  z-index: 1;
  padding: 11px 20px;
  border: 0;
  border-radius: 999px;
  color: #fffaf0;
  font: inherit;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
  background: linear-gradient(135deg, #e69a51, #d9783b);
  box-shadow: 0 10px 22px rgba(204, 120, 57, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.28);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.cover-generate:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 14px 28px rgba(204, 120, 57, 0.36);
}

.cover-generate:disabled {
  opacity: 0.64;
  cursor: wait;
}

.book-cover-card small {
  margin-top: 12px;
  color: #9aa899;
  font-size: 10px;
}

/* ---------- 书页 ---------- */
.book-stage {
  position: relative;
  flex: 1;
  min-height: 0;
  padding: 12px 34px 6px;
  perspective: 1500px;
}

.book-spread {
  position: absolute;
  inset: 8px 44px 6px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 20px 20px 16px 16px;
  background:
    linear-gradient(90deg, transparent 49.3%, rgba(153, 157, 128, 0.16) 49.7%, rgba(255, 255, 255, 0.52) 50%, rgba(153, 157, 128, 0.14) 50.3%, transparent 50.7%),
    linear-gradient(135deg, #fffaf0, #fffdf7 48%, #f6fcf6);
  box-shadow: 0 16px 34px rgba(55, 82, 58, 0.15), inset 0 1px 0 rgba(255, 255, 255, 0.82);
  touch-action: pan-y;
  user-select: none;
  transform-style: preserve-3d;
  backface-visibility: hidden;
}

.book-spread::before {
  content: '';
  position: absolute;
  left: 50%;
  top: 10px;
  bottom: 10px;
  width: 16px;
  transform: translateX(-50%);
  border-radius: 999px;
  background: linear-gradient(90deg, rgba(116, 106, 82, 0.06), rgba(255, 255, 255, 0.48), rgba(116, 106, 82, 0.08));
  filter: blur(3px);
  pointer-events: none;
}

.book-page {
  position: relative;
  min-width: 0;
  min-height: 0;
  padding: 18px 20px 16px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: rgba(145, 173, 149, 0.42) transparent;
}

.book-page.left {
  padding-right: 17px;
}

.book-page.right {
  padding-left: 17px;
}

.book-page::-webkit-scrollbar {
  width: 5px;
}

.book-page::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(145, 173, 149, 0.38);
}

.page-heading {
  margin-bottom: 12px;
}

.page-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border-radius: 999px;
  color: #598773;
  font-size: 9.5px;
  font-weight: 800;
  letter-spacing: 0.08em;
  background: rgba(210, 241, 228, 0.66);
}

.page-heading h2 {
  margin: 8px 0 4px;
  color: #254538;
  font-size: clamp(20px, 2.4vw, 28px);
  font-weight: 900;
  line-height: 1.22;
  letter-spacing: 0.01em;
}

.page-note {
  margin: 0;
  color: #8a9a8c;
  font-size: 10.5px;
  line-height: 1.55;
}

.meal-heading h2 {
  font-size: clamp(19px, 2.1vw, 25px);
}

.meal-tag-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 7px;
}

.meal-tag {
  padding: 3px 7px;
  border-radius: 999px;
  color: #5d7f69;
  font-size: 9.5px;
  background: rgba(224, 246, 235, 0.72);
}

.meal-tag.is-warning {
  color: #9a5b2e;
  background: rgba(255, 232, 199, 0.8);
}

/* 总览 */
.overview-meals {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.overview-meal {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  width: 100%;
  padding: 10px 28px 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.82);
  border-radius: 14px;
  color: #3e5847;
  text-align: left;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 245, 0.92), rgba(233, 248, 240, 0.78));
  box-shadow: 0 6px 15px rgba(62, 91, 67, 0.06);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.overview-meal:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 20px rgba(62, 91, 67, 0.12);
}

.overview-meal-type {
  color: #6d9a82;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.08em;
}

.overview-meal strong {
  max-width: 100%;
  overflow: hidden;
  color: #2f4d3e;
  font-size: 13px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.overview-meal-meta {
  color: #8b9c8e;
  font-size: 9.5px;
}

.overview-meal-arrow {
  position: absolute;
  right: 11px;
  top: 50%;
  color: #d58b4d;
  font-size: 17px;
  transform: translateY(-50%);
}

/* 营养块 */
.macro-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 7px;
  margin: 10px 0 14px;
}

.overview-macros {
  margin-top: 4px;
}

.macro-cell {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  padding: 9px 8px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 13px;
  background: linear-gradient(145deg, rgba(255, 252, 243, 0.92), rgba(235, 248, 240, 0.7));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8);
}

.macro-cell.energy {
  background: linear-gradient(145deg, rgba(255, 243, 219, 0.96), rgba(255, 229, 194, 0.72));
}

.macro-cell small {
  overflow: hidden;
  color: #839487;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.macro-cell strong {
  color: #294739;
  font-size: 19px;
  font-weight: 900;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}

.macro-cell span {
  color: #95a496;
  font-size: 8.5px;
}

.overview-section {
  margin-top: 12px;
  padding-top: 11px;
  border-top: 1px dashed rgba(145, 167, 144, 0.26);
}

.overview-section h3,
.ingredient-head h3,
.tips-block h3 {
  margin: 0 0 7px;
  color: #3d5a48;
  font-size: 12px;
  font-weight: 800;
}

.shopping-pill-list {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.shopping-pill {
  padding: 5px 8px;
  border: 1px solid rgba(255, 255, 255, 0.82);
  border-radius: 999px;
  color: #587563;
  font-size: 10px;
  background: linear-gradient(145deg, rgba(255, 253, 245, 0.9), rgba(228, 247, 237, 0.72));
}

.shopping-pill small {
  color: #91a394;
  font-size: 9px;
}

.shopping-staples {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-top: 7px;
  color: #98a698;
  font-size: 9.5px;
  line-height: 1.6;
}

.overview-empty-line {
  margin: 0;
  color: #8a9a8c;
  font-size: 10.5px;
  line-height: 1.7;
}

.overview-calorie-note {
  margin: 7px 0 0;
  color: #93a295;
  font-size: 9px;
  line-height: 1.6;
}

.overview-grain-line {
  margin-top: 5px;
  color: #7f8f80;
  font-size: 9.5px;
  line-height: 1.6;
}

.overview-shortfall-note {
  margin: 10px 0 0;
  padding: 7px 9px;
  border: 1px solid #f0dfba;
  border-radius: 8px;
  color: #80622f;
  font-size: 9.5px;
  line-height: 1.6;
  background: #fff9ec;
}

.overview-summary {
  margin: 12px 0;
  padding: 10px 12px;
  border-left: 3px solid #e6ab69;
  border-radius: 0 12px 12px 0;
  color: #718474;
  font-size: 10.5px;
  line-height: 1.7;
  background: rgba(255, 247, 230, 0.58);
}

.overview-cta {
  margin-top: 4px;
}

/* 食材 */
.ingredient-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-top: 2px;
}

.ingredient-head span {
  color: #a3b0a2;
  font-size: 9px;
}

.ingredient-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ingredient-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 9px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 12px;
  color: #40594a;
  text-align: left;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.9), rgba(238, 250, 243, 0.68));
  box-shadow: 0 4px 11px rgba(62, 91, 67, 0.05);
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
}

.ingredient-row:hover {
  transform: translateX(2px);
  border-color: rgba(120, 196, 167, 0.5);
  box-shadow: 0 7px 15px rgba(62, 91, 67, 0.1);
}

.ingredient-row.is-missing {
  background: linear-gradient(145deg, rgba(255, 249, 238, 0.94), rgba(255, 237, 213, 0.64));
}

.ingredient-dot {
  width: 9px;
  height: 9px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #87d5b8;
  box-shadow: 0 0 0 3px rgba(135, 213, 184, 0.16);
}

.ingredient-row.expiring .ingredient-dot {
  background: #f0b35e;
  box-shadow: 0 0 0 3px rgba(240, 179, 94, 0.18);
}

.ingredient-row.missing .ingredient-dot {
  background: #e88362;
  box-shadow: 0 0 0 3px rgba(232, 131, 98, 0.16);
}

.ingredient-copy {
  display: flex;
  flex-direction: column;
  gap: 1px;
  flex: 1;
  min-width: 0;
}

.ingredient-copy strong {
  overflow: hidden;
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ingredient-copy small {
  overflow: hidden;
  color: #93a294;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ingredient-status {
  flex: 0 0 auto;
  padding: 4px 6px;
  border-radius: 999px;
  color: #477b61;
  font-size: 8.5px;
  font-weight: 700;
  background: rgba(213, 241, 228, 0.82);
}

.ingredient-row.expiring .ingredient-status {
  color: #8f5c24;
  background: rgba(255, 234, 206, 0.88);
}

.ingredient-row.missing .ingredient-status {
  color: #a24e34;
  background: rgba(255, 222, 205, 0.88);
}

.ingredient-arrow {
  flex: 0 0 auto;
  color: #b3bfb1;
  font-size: 16px;
  line-height: 1;
}

/* 做法与提示 */
.step-list {
  margin: 0 0 14px;
  padding: 0 0 0 18px;
  color: #526858;
  font-size: 11px;
  line-height: 1.75;
}

.step-list li + li {
  margin-top: 5px;
}

.tips-block {
  margin-top: 4px;
  padding: 11px 12px;
  border: 1px solid rgba(255, 255, 255, 0.82);
  border-radius: 14px;
  background: linear-gradient(145deg, rgba(255, 249, 236, 0.86), rgba(236, 250, 242, 0.62));
}

.health-tips {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.health-tips li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-left: 10px;
  border-left: 2px solid rgba(228, 163, 93, 0.62);
  color: #718173;
  font-size: 10px;
  line-height: 1.6;
}

.health-tips strong {
  color: #486250;
  font-size: 10px;
  font-weight: 800;
}

.meal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 14px;
}

.book-action {
  padding: 8px 12px;
  border: 1px solid rgba(137, 170, 144, 0.26);
  border-radius: 999px;
  color: #466553;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.94), rgba(233, 248, 240, 0.8));
  box-shadow: 0 4px 11px rgba(62, 91, 67, 0.06);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}

.book-action:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 8px 16px rgba(62, 91, 67, 0.11);
}

.book-action.primary {
  color: #fffaf0;
  border-color: transparent;
  background: linear-gradient(135deg, #dc8c48, #cb7438);
  box-shadow: 0 8px 18px rgba(198, 113, 51, 0.24);
}

.book-action.ghost {
  color: #8c6142;
  background: rgba(255, 244, 228, 0.64);
}

/* 翻页箭头 */
.page-arrow {
  position: absolute;
  top: 50%;
  z-index: 4;
  display: grid;
  place-items: center;
  width: 34px;
  height: 46px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 12px;
  color: #557763;
  font-size: 28px;
  line-height: 1;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.95), rgba(228, 247, 237, 0.86));
  box-shadow: 0 8px 20px rgba(49, 80, 56, 0.14);
  transform: translateY(-50%);
  transition: transform 0.16s ease, opacity 0.16s ease;
}

.page-arrow:hover:not(:disabled) {
  transform: translateY(-50%) scale(1.06);
}

.page-arrow:disabled {
  opacity: 0.3;
  cursor: default;
}

.page-arrow.prev {
  left: 6px;
}

.page-arrow.next {
  right: 6px;
}

/* 底部页签 */
.book-footer {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 7px 16px 12px;
  border-top: 1px solid rgba(131, 159, 136, 0.15);
  background: linear-gradient(180deg, rgba(249, 254, 247, 0.34), rgba(249, 253, 246, 0.78));
}

.book-dots {
  display: flex;
  gap: 6px;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}

.book-dots::-webkit-scrollbar {
  display: none;
}

.book-dot {
  flex: 0 0 auto;
  padding: 5px 9px;
  border: 1px solid transparent;
  border-radius: 999px;
  color: #8b9b8d;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: transparent;
  transition: background 0.16s ease, color 0.16s ease, border-color 0.16s ease;
}

.book-dot:hover {
  color: #456552;
  background: rgba(226, 246, 235, 0.56);
}

.book-dot.active {
  color: #355b47;
  border-color: rgba(255, 255, 255, 0.82);
  font-weight: 800;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.96), rgba(211, 241, 226, 0.86));
}

.book-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  color: #93a294;
  font-size: 9.5px;
  font-variant-numeric: tabular-nums;
}

.book-nav button {
  padding: 5px 8px;
  border: 1px solid rgba(137, 170, 144, 0.22);
  border-radius: 999px;
  color: #557663;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.62);
}

.book-nav button:disabled {
  opacity: 0.36;
  cursor: default;
}

/* 食材详情 */
.ingredient-detail-backdrop {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(35, 60, 43, 0.2);
  backdrop-filter: blur(3px);
}

.ingredient-detail-card {
  position: relative;
  width: min(340px, 100%);
  padding: 22px 20px 18px;
  border: 1px solid rgba(255, 255, 255, 0.82);
  border-radius: 20px;
  color: #3f5645;
  background:
    radial-gradient(circle at 92% 4%, rgba(255, 199, 126, 0.3), transparent 36%),
    linear-gradient(150deg, #fffaf0, #f1fbf4);
  box-shadow: 0 22px 55px rgba(37, 63, 43, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.8);
}

.ingredient-detail-close {
  position: absolute;
  top: 10px;
  right: 11px;
  width: 27px;
  height: 27px;
  border: 0;
  border-radius: 50%;
  color: #708373;
  font-size: 19px;
  line-height: 1;
  cursor: pointer;
  background: rgba(121, 145, 125, 0.1);
}

.detail-kicker {
  color: #7b9b84;
  font-size: 9.5px;
  font-weight: 800;
  letter-spacing: 0.12em;
}

.ingredient-detail-card h3 {
  margin: 7px 0 3px;
  color: #294838;
  font-size: 21px;
  font-weight: 900;
}

.detail-amount {
  margin: 0;
  color: #859788;
  font-size: 11px;
}

.detail-status {
  display: inline-flex;
  margin: 11px 0 8px;
  padding: 5px 9px;
  border-radius: 999px;
  color: #3f7a5e;
  font-size: 10px;
  font-weight: 800;
  background: rgba(211, 242, 227, 0.86);
}

.detail-status.missing {
  color: #a14e34;
  background: rgba(255, 224, 208, 0.88);
}

.detail-status.expiring {
  color: #8f5c24;
  background: rgba(255, 235, 207, 0.88);
}

.detail-copy {
  margin: 0 0 14px;
  color: #718474;
  font-size: 11px;
  line-height: 1.7;
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

/* 翻页动画：下一页从右向左翻出，上一页反向翻回 */
.spread-next-enter-active,
.spread-next-leave-active,
.spread-prev-enter-active,
.spread-prev-leave-active {
  animation-duration: 0.4s;
  animation-timing-function: cubic-bezier(0.22, 0.75, 0.3, 1);
  animation-fill-mode: both;
  transform-origin: left center;
  backface-visibility: hidden;
}

.spread-next-enter-active {
  animation-name: spread-next-in;
}

.spread-next-leave-active {
  animation-name: spread-next-out;
}

.spread-prev-enter-active {
  animation-name: spread-prev-in;
}

.spread-prev-leave-active {
  animation-name: spread-prev-out;
}

@keyframes spread-next-in {
  from {
    opacity: 0;
    transform: perspective(1400px) rotateY(18deg) translateX(8px);
  }
  to {
    opacity: 1;
    transform: perspective(1400px) rotateY(0deg) translateX(0);
  }
}

@keyframes spread-next-out {
  from {
    opacity: 1;
    transform: perspective(1400px) rotateY(0deg);
  }
  to {
    opacity: 0;
    transform: perspective(1400px) rotateY(-18deg);
  }
}

@keyframes spread-prev-in {
  from {
    opacity: 0;
    transform: perspective(1400px) rotateY(-18deg) translateX(-8px);
  }
  to {
    opacity: 1;
    transform: perspective(1400px) rotateY(0deg) translateX(0);
  }
}

@keyframes spread-prev-out {
  from {
    opacity: 1;
    transform: perspective(1400px) rotateY(0deg);
  }
  to {
    opacity: 0;
    transform: perspective(1400px) rotateY(18deg);
  }
}

.spread-fade-enter-active,
.spread-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.spread-fade-enter-from {
  opacity: 0;
  transform: translateX(10px);
}

.spread-fade-leave-to {
  opacity: 0;
  transform: translateX(-10px);
}

/* 移动端 / 无 WebGL：单栏可滚动的 2D 翻页卡 */
.pantry-recipe-book.is-fallback {
  pointer-events: auto;
  padding: 0;
  background: rgba(5, 22, 26, 0.74);
  backdrop-filter: blur(7px);
}

.is-fallback .book-panel {
  width: 100%;
  height: 100%;
  border: 0;
  border-radius: 0;
  background:
    radial-gradient(circle at 90% 2%, rgba(255, 199, 126, 0.22), transparent 34%),
    linear-gradient(160deg, #fffaf0, #f4fcf6 60%, #eaf8f0);
}

.is-fallback .book-topbar {
  padding-top: max(12px, env(safe-area-inset-top));
}

.is-fallback .book-stage {
  padding: 10px 38px 6px;
}

.is-fallback .book-spread {
  position: absolute;
  inset: 6px 38px 4px;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  overscroll-behavior: contain;
  border-radius: 16px;
  background: linear-gradient(160deg, #fffaf0, #fffdf7 50%, #f4fcf6);
}

.is-fallback .book-page {
  flex: 0 0 auto;
  overflow: visible;
  padding: 16px 16px 14px;
}

.is-fallback .book-page.left,
.is-fallback .book-page.right {
  padding: 16px 16px 14px;
}

.is-fallback .book-page.right {
  border-top: 1px dashed rgba(145, 167, 144, 0.3);
}

.is-fallback .book-spread::before {
  display: none;
}

.is-fallback .page-arrow {
  width: 30px;
  height: 42px;
  font-size: 24px;
}

.is-fallback .book-footer {
  padding-bottom: max(10px, env(safe-area-inset-bottom));
}

.is-fallback .book-nav {
  display: none;
}

/* 容器较窄时把双页书收成单页卡，保证小屏和抽屉打开时也能读 */
@container (max-width: 560px) {
  .book-spread {
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    overscroll-behavior: contain;
  }

  .book-page {
    flex: 0 0 auto;
    overflow: visible;
  }

  .book-page.left,
  .book-page.right {
    padding: 16px 16px 13px;
  }

  .book-page.right {
    border-top: 1px dashed rgba(145, 167, 144, 0.28);
  }

  .book-spread::before {
    display: none;
  }
}

@media (max-width: 1000px) {
  .pantry-recipe-book:not(.is-fallback) .book-panel {
    width: 100%;
  }
}

@media (max-width: 767px) {
  .pantry-recipe-book {
    right: 0 !important;
    padding: 0;
  }

  .pantry-recipe-book:not(.is-fallback) .book-panel {
    width: 100%;
    height: 100%;
    border: 0;
    border-radius: 0;
  }

  .book-spread {
    display: flex;
    flex-direction: column;
    overflow-y: auto;
    overscroll-behavior: contain;
  }

  .book-page {
    flex: 0 0 auto;
    overflow: visible;
  }

  .book-page.left,
  .book-page.right {
    padding: 16px 14px 13px;
  }

  .book-page.right {
    border-top: 1px dashed rgba(145, 167, 144, 0.28);
  }

  .book-spread::before {
    display: none;
  }

  .book-footer {
    flex-direction: column;
    align-items: stretch;
    gap: 6px;
  }

  .book-nav {
    justify-content: center;
  }
}

@media (prefers-reduced-motion: reduce) {
  .book-panel {
    animation: none;
  }

  .book-spread {
    transition: none !important;
  }

  .spread-next-enter-active,
  .spread-next-leave-active,
  .spread-prev-enter-active,
  .spread-prev-leave-active {
    animation-duration: 0.01s;
  }
}

/* ---------- 菜谱书顶部双入口 ---------- */
.book-cover-btn {
  padding: 5px 9px;
  border: 1px solid rgba(137, 168, 143, 0.22);
  border-radius: 999px;
  color: #5f7868;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.62);
}

.book-cover-btn:hover {
  color: #355b47;
  background: #fffdf5;
}

.book-tabs {
  display: flex;
  align-items: stretch;
  gap: 7px;
  flex: 0 0 auto;
  padding: 8px 14px;
  overflow-x: auto;
  border-bottom: 1px solid rgba(131, 159, 136, 0.16);
  background: linear-gradient(180deg, rgba(247, 253, 248, 0.58), rgba(255, 251, 240, 0.32));
  scrollbar-width: none;
}

.book-tabs::-webkit-scrollbar {
  display: none;
}

.book-tab {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1 1 0;
  min-width: 152px;
  padding: 8px 10px;
  border: 1px solid rgba(139, 171, 146, 0.2);
  border-radius: 15px;
  color: #4e6758;
  font: inherit;
  text-align: left;
  cursor: pointer;
  background: rgba(255, 252, 243, 0.55);
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease, box-shadow 0.16s ease;
}

.book-tab:hover {
  transform: translateY(-1px);
  border-color: rgba(95, 147, 112, 0.38);
}

.book-tab.active {
  border-color: rgba(255, 255, 255, 0.9);
  color: #274838;
  background: linear-gradient(145deg, rgba(255, 252, 241, 0.98), rgba(212, 242, 226, 0.92));
  box-shadow: 0 6px 16px rgba(60, 101, 74, 0.12);
}

.book-tab-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 10px;
  font-size: 16px;
  background: linear-gradient(145deg, #fff0d4, #dff5e7);
}

.book-tab > span:last-child {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.book-tab strong {
  overflow: hidden;
  font-size: 11.5px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.book-tab small {
  overflow: hidden;
  color: #8b9e8e;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ---------- 食谱规划 ---------- */
.book-plan-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  gap: 10px;
  padding: 12px 16px 16px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.book-plan-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex: 0 0 auto;
}

.book-plan-kicker {
  color: #9a8b6e;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.16em;
}

.book-plan-head h2 {
  margin: 3px 0;
  color: #2f4a3b;
  font-size: 22px;
  font-weight: 900;
}

.book-plan-head p {
  margin: 0;
  max-width: 600px;
  color: #7c8c7d;
  font-size: 11px;
  line-height: 1.65;
}

.book-plan-weather {
  flex: 0 0 auto;
  padding: 5px 9px;
  border: 1px solid #e9dcc0;
  border-radius: 999px;
  color: #866b45;
  font-size: 9.5px;
  white-space: nowrap;
  background: #fff9ea;
}

.plan-condition-note {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 0;
  padding: 7px 10px;
  border: 1px solid #dfeadf;
  border-radius: 10px;
  color: #6b806f;
  font-size: 9.5px;
  background: #f5fbf4;
}

.plan-condition-note > span {
  color: #8a9b8c;
  font-size: 8.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
}

.plan-condition-note strong {
  color: #356149;
  font-size: 9.5px;
}

.plan-condition-note i {
  color: #b3c1b4;
  font-style: normal;
}

.plan-condition-note em {
  margin-left: auto;
  color: #9aa99b;
  font-size: 8px;
  font-style: normal;
}

.book-plan-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);
  gap: 12px;
  flex: 0 0 auto;
  align-items: start;
}

.book-plan-form,
.book-plan-preview {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  padding: 12px;
  border: 1px solid rgba(142, 169, 143, 0.24);
  border-radius: 16px;
  background: linear-gradient(155deg, rgba(255, 252, 242, 0.96), rgba(247, 253, 247, 0.9));
  box-shadow: 0 8px 20px rgba(66, 92, 64, 0.06);
}

.plan-form-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.plan-form-row label,
.plan-preference {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  color: #5e7466;
  font-size: 9.5px;
  font-weight: 650;
}

.plan-form-row select,
.plan-preference textarea {
  width: 100%;
  min-width: 0;
  padding: 7px 8px;
  border: 1px solid rgba(138, 168, 144, 0.32);
  border-radius: 9px;
  outline: 0;
  color: #355441;
  font: inherit;
  font-size: 11px;
  background: #fffdf7;
}

.plan-form-row select:focus,
.plan-preference textarea:focus {
  border-color: #7db18f;
  box-shadow: 0 0 0 3px rgba(125, 177, 143, 0.12);
}

.plan-preference {
  position: relative;
}

.plan-preference textarea {
  resize: vertical;
  min-height: 64px;
  line-height: 1.55;
}

.plan-preference > small {
  position: absolute;
  right: 7px;
  bottom: 5px;
  color: #a2afa1;
  font-size: 8px;
  font-weight: 400;
}

.plan-weather-note,
.plan-expiry-note {
  display: flex;
  gap: 7px;
  padding: 7px 8px;
  border-radius: 9px;
  font-size: 9.5px;
  line-height: 1.55;
}

.plan-weather-note {
  border: 1px solid #dfeadf;
  color: #5a7562;
  background: #f5fbf4;
}

.plan-expiry-note {
  flex-direction: column;
  gap: 2px;
  border: 1px solid #f0dfba;
  color: #806a43;
  background: #fff9ec;
}

.plan-weather-note p,
.plan-expiry-note p {
  margin: 0;
}

.plan-expiry-note strong {
  color: #7a5724;
  font-size: 9.5px;
}

.plan-generate-btn,
.plan-apply-btn {
  width: 100%;
  min-height: 40px;
  padding: 8px 12px;
  border: 0;
  border-radius: 11px;
  color: #fff;
  font: inherit;
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  background: linear-gradient(145deg, #3a8563, #296248);
  box-shadow: 0 7px 16px rgba(45, 111, 82, 0.22);
}

.plan-generate-btn:disabled,
.plan-apply-btn:disabled {
  opacity: 0.62;
  cursor: not-allowed;
}

.plan-generate-hint,
.plan-apply-note {
  margin: -4px 0 0;
  color: #87968a;
  font-size: 8.5px;
  line-height: 1.55;
}

.plan-error-note {
  margin: 0;
  padding: 6px 8px;
  border-radius: 7px;
  color: #b24837;
  font-size: 9.5px;
  background: #fff0ec;
}

.plan-guardian-card {
  padding: 9px;
  border: 1px solid #dceadf;
  border-radius: 11px;
  background: #f7fcf6;
}

.plan-guardian-title {
  display: flex;
  align-items: center;
  gap: 7px;
}

.plan-guardian-title > span {
  font-size: 18px;
}

.plan-guardian-title div {
  display: flex;
  flex-direction: column;
}

.plan-guardian-title strong {
  color: #3c5b47;
  font-size: 10.5px;
}

.plan-guardian-title small {
  color: #8c9d8d;
  font-size: 8px;
}

.plan-guardian-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.plan-guardian-tags span {
  padding: 2px 6px;
  border-radius: 999px;
  color: #3e7659;
  font-size: 8.5px;
  background: #e8f7ec;
}

.plan-guardian-card ul {
  margin: 6px 0 0;
  padding-left: 15px;
  color: #6b8070;
  font-size: 9px;
  line-height: 1.65;
}

.plan-guardian-card li + li {
  margin-top: 2px;
}

.plan-preview-head h3 {
  margin: 4px 0 3px;
  color: #2f4a3b;
  font-size: 15px;
  font-weight: 850;
  line-height: 1.35;
}

.plan-preview-head p {
  margin: 0;
  color: #819183;
  font-size: 9.5px;
  line-height: 1.6;
}

.plan-preview-badge {
  display: inline-flex;
  padding: 3px 7px;
  border-radius: 999px;
  color: #9a6a27;
  font-size: 8.5px;
  font-weight: 750;
  background: #fff3db;
}

.plan-preview-badge.is-current {
  color: #397557;
  background: #eaf8ee;
}

.plan-preview-hold {
  margin: 0;
  padding: 6px 8px;
  border: 1px solid #f0dfba;
  border-radius: 8px;
  color: #806a43;
  font-size: 8.5px;
  line-height: 1.5;
  background: #fff8e9;
}

.plan-preview-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.plan-preview-checks span {
  padding: 3px 6px;
  border-radius: 999px;
  color: #387356;
  font-size: 8px;
  line-height: 1.3;
  background: #eaf8ee;
}

.plan-shortfall {
  padding: 8px;
  border: 1px solid #f1d9b1;
  border-radius: 9px;
  color: #7e5e2c;
  font-size: 9.5px;
  line-height: 1.6;
  background: #fff8e9;
}

.plan-shortfall strong {
  display: block;
  margin-bottom: 2px;
  color: #80541d;
  font-size: 10px;
}

.plan-shortfall p {
  margin: 0;
}

.plan-preview-totals {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 5px;
}

.plan-preview-totals div {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 6px;
  border-radius: 8px;
  background: #f3faf3;
}

.plan-preview-totals span {
  color: #8b9b8d;
  font-size: 8px;
}

.plan-preview-totals strong {
  color: #356149;
  font-size: 10.5px;
}

.plan-calorie-formula {
  margin: -4px 0 0;
  color: #96a496;
  font-size: 8.5px;
  line-height: 1.5;
}

.plan-preview-meals,
.plan-current-meals {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.plan-preview-meals article,
.plan-current-meals article {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 7px;
  border: 1px solid rgba(144, 172, 148, 0.2);
  border-radius: 8px;
  background: rgba(255, 253, 246, 0.8);
}

.plan-meal-slot {
  flex: 0 0 auto;
  padding: 2px 6px;
  border-radius: 6px;
  color: #4d745c;
  font-size: 8.5px;
  font-weight: 700;
  background: #eaf6ed;
}

.plan-preview-meals article > div,
.plan-current-meals article > div {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.plan-preview-meals strong,
.plan-current-meals strong {
  overflow: hidden;
  color: #3c5947;
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.plan-preview-meals small,
.plan-current-meals small {
  color: #8d9d8e;
  font-size: 8.5px;
  line-height: 1.45;
}

.plan-preview-meals .plan-meal-missing,
.plan-preview-meals .plan-meal-stocked {
  overflow-wrap: anywhere;
}

.plan-preview-meals .plan-meal-missing {
  color: #a06a2b;
}

.plan-preview-meals .plan-meal-stocked {
  color: #4f8567;
}

.plan-preview-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 220px;
  padding: 18px;
  text-align: center;
}

.plan-preview-empty > span {
  font-size: 32px;
}

.plan-preview-empty h3 {
  margin: 0;
  color: #3c5947;
  font-size: 14px;
}

.plan-preview-empty p {
  margin: 0;
  max-width: 280px;
  color: #8a9a8b;
  font-size: 9.5px;
  line-height: 1.65;
}

.plan-current-note {
  margin: 0;
  color: #8a9a8b;
  font-size: 9px;
  line-height: 1.6;
}

.plan-current-reference {
  padding: 8px;
  border: 1px dashed rgba(124, 153, 127, 0.5);
  border-radius: 9px;
  background: rgba(245, 251, 244, 0.78);
}

.plan-current-reference > div {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}

.plan-current-reference-badge {
  color: #397557;
  font-size: 8px;
  font-weight: 750;
}

.plan-current-reference strong {
  color: #41624d;
  font-size: 9px;
}

.plan-current-reference p {
  margin: 4px 0 0;
  color: #7f9182;
  font-size: 8.5px;
  line-height: 1.5;
}

/* ---------- 菜谱库 ---------- */
.library-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  gap: 8px;
  padding: 9px 12px 0;
}

.library-search-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.library-search {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 7px;
  min-width: 0;
  padding: 0 11px;
  border: 1px solid rgba(134, 167, 140, 0.28);
  border-radius: 14px;
  color: #7c9483;
  background: rgba(255, 253, 247, 0.82);
  box-shadow: inset 0 1px 2px rgba(75, 105, 80, 0.05);
}

.library-search:focus-within {
  border-color: rgba(86, 140, 102, 0.55);
  box-shadow: 0 0 0 3px rgba(132, 194, 151, 0.12);
}

.library-search input {
  width: 100%;
  min-width: 0;
  height: 36px;
  border: 0;
  outline: none;
  color: #2f493b;
  font: inherit;
  font-size: 12px;
  background: transparent;
}

.library-search input::placeholder {
  color: #99aa9b;
}

.library-search-clear {
  flex: 0 0 auto;
  padding: 2px 4px;
  border: 0;
  color: #8ca090;
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
  background: transparent;
}

.library-directory-toggle {
  flex: 0 0 auto;
  padding: 8px 11px;
  border: 1px solid rgba(134, 167, 140, 0.25);
  border-radius: 12px;
  color: #4f6c5b;
  font: inherit;
  font-size: 11px;
  cursor: pointer;
  background: rgba(255, 252, 243, 0.72);
}

.library-directory-toggle.active {
  color: #2f5a42;
  background: #e1f5e7;
}

.library-hint {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  padding: 7px 10px;
  border: 1px dashed rgba(211, 160, 82, 0.35);
  border-radius: 11px;
  color: #8d6a3e;
  font-size: 10px;
  background: rgba(255, 244, 221, 0.6);
}

.library-hint button {
  padding: 2px 6px;
  border: 0;
  border-radius: 6px;
  color: #a15a1f;
  font: inherit;
  font-size: 10px;
  font-weight: 800;
  cursor: pointer;
  background: rgba(255, 223, 180, 0.76);
}

.library-load-note {
  flex: 0 0 auto;
  padding: 5px 9px;
  border-radius: 8px;
  color: #a15a1f;
  font-size: 9.5px;
  background: rgba(255, 235, 207, 0.72);
}

.library-load-note.is-soft {
  color: #738a79;
  background: rgba(224, 243, 231, 0.55);
}

.library-directory {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 9px 10px;
  border: 1px solid rgba(139, 171, 146, 0.24);
  border-radius: 13px;
  background: rgba(255, 252, 244, 0.78);
}

.directory-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.directory-label {
  flex: 0 0 auto;
  padding-top: 4px;
  color: #87998a;
  font-size: 9.5px;
}

.directory-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-width: 0;
}

.directory-chips button {
  padding: 3px 7px;
  border: 1px solid rgba(143, 171, 148, 0.22);
  border-radius: 999px;
  color: #5f7868;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: rgba(255, 255, 250, 0.65);
}

.directory-chips button.active {
  color: #2f5a42;
  border-color: rgba(104, 161, 121, 0.45);
  background: #dff4e6;
}

.directory-chips small {
  color: #96a798;
  font-size: 8.5px;
}

.library-filters {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 5px;
}

.library-filter {
  padding: 5px 8px;
  border: 1px solid rgba(139, 169, 145, 0.22);
  border-radius: 999px;
  color: #5f7868;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.62);
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.library-filter:hover {
  color: #355b47;
  background: rgba(224, 245, 233, 0.72);
}

.library-filter.active {
  color: #fffdf5;
  border-color: #5d8d6c;
  font-weight: 800;
  background: linear-gradient(145deg, #6f9b79, #4f7e60);
}

.library-filter small {
  color: inherit;
  font-size: 8.5px;
  opacity: 0.7;
}

.library-controls {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 10px;
  color: #6c8373;
  font-size: 9.5px;
}

.library-check {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}

.library-check input {
  width: 13px;
  height: 13px;
  accent-color: #5c8d6d;
}

.library-sort {
  padding: 4px 6px;
  border: 1px solid rgba(139, 169, 145, 0.26);
  border-radius: 8px;
  color: #5b7564;
  font: inherit;
  font-size: 9.5px;
  outline: none;
  background: rgba(255, 252, 244, 0.8);
}

.library-count {
  margin-left: auto;
  color: #8d9e8f;
  font-size: 9px;
  font-variant-numeric: tabular-nums;
}

.library-stage {
  padding: 5px 36px 2px;
}

.library-page {
  padding: 13px 14px 12px;
}

.library-page-heading {
  margin-bottom: 9px;
}

.library-page-heading h2 {
  margin: 3px 0 2px;
  font-size: 18px;
}

.library-page-heading .page-note {
  margin: 0;
  font-size: 9.5px;
}

.library-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  align-content: start;
}

.library-page-empty {
  margin: 18px 0 0;
  color: #9aab9c;
  font-size: 10px;
  text-align: center;
}

.library-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 160px;
  color: #7f9384;
  text-align: center;
}

.library-empty-stage {
  min-height: 0;
  padding: 40px 18px;
}

.library-empty > span {
  font-size: 32px;
}

.library-empty p {
  max-width: 300px;
  margin: 0;
  font-size: 11px;
  line-height: 1.6;
}

.library-empty button {
  padding: 6px 11px;
  border: 1px solid rgba(134, 167, 140, 0.32);
  border-radius: 999px;
  color: #426a51;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.8);
}

.library-mobile-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 7px;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 2px 1px 18px;
}

.library-mobile-end {
  margin: 4px 0 0;
  color: #92a395;
  font-size: 9.5px;
  text-align: center;
}

.library-footer {
  flex: 0 0 auto;
}

/* ---------- 菜谱详情 ---------- */
.library-detail-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.detail-stage {
  padding-top: 3px;
}

.recipe-detail-spread {
  inset: 6px 36px 4px;
}

.recipe-detail-head {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  margin-bottom: 10px;
}

.recipe-detail-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 58px;
  height: 58px;
  border-radius: 18px;
  font-size: 32px;
  background: linear-gradient(145deg, #fff2d8, #dcf5e6);
  box-shadow: 0 8px 18px rgba(80, 120, 90, 0.1);
}

.recipe-detail-head > div {
  min-width: 0;
}

.recipe-detail-head h2 {
  margin: 3px 0 5px;
  color: #294437;
  font-size: 22px;
  line-height: 1.2;
}

.recipe-health-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.recipe-health-tag {
  padding: 3px 7px;
  border-radius: 999px;
  color: #557665;
  font-size: 9px;
  background: rgba(186, 225, 202, 0.46);
}

.recipe-health-tag.is-protein {
  color: #8a5222;
  background: rgba(255, 225, 189, 0.7);
}

.recipe-health-tag.is-purine {
  color: #3b6a87;
  background: rgba(205, 231, 247, 0.72);
}

.recipe-health-tag.is-light {
  color: #3f7552;
  background: rgba(191, 235, 201, 0.7);
}

.recipe-health-tag.is-stomach {
  color: #7a5f3e;
  background: rgba(242, 228, 197, 0.72);
}

.recipe-health-tag.is-shopping {
  color: #a15a1f;
  background: rgba(255, 224, 184, 0.75);
}

.recipe-health-tag.is-ready {
  color: #397458;
  background: rgba(184, 235, 199, 0.7);
}

.recipe-macros {
  margin-bottom: 6px;
}

.recipe-portion-note {
  margin: 0 0 9px;
  color: #8c9d8e;
  font-size: 9px;
  line-height: 1.5;
}

.recipe-warning-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 10px;
}

.recipe-warning {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 11px;
  font-size: 10px;
  line-height: 1.5;
}

.recipe-warning strong {
  font-size: 10.5px;
}

.recipe-warning span {
  opacity: 0.95;
}

.recipe-warning.is-danger {
  color: #8f2926;
  border-color: rgba(196, 78, 72, 0.36);
  background: rgba(255, 224, 220, 0.82);
}

.recipe-warning.is-warning {
  color: #93601f;
  border-color: rgba(211, 157, 74, 0.3);
  background: rgba(255, 239, 210, 0.76);
}

.recipe-warning.is-info {
  color: #4d6e82;
  border-color: rgba(119, 163, 188, 0.26);
  background: rgba(226, 243, 251, 0.75);
}

.recipe-alternatives {
  margin-bottom: 10px;
  padding: 9px;
  border: 1px solid rgba(136, 178, 150, 0.28);
  border-radius: 13px;
  background: rgba(236, 250, 241, 0.62);
}

.recipe-alternatives-head {
  display: flex;
  flex-direction: column;
  gap: 1px;
  margin-bottom: 6px;
}

.recipe-alternatives-head strong {
  color: #315b43;
  font-size: 10.5px;
}

.recipe-alternatives-head span {
  color: #839985;
  font-size: 9px;
}

.recipe-alternative-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 5px;
}

.recipe-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 5px;
}

.recipe-section-head h3 {
  margin: 0;
  color: #31513f;
  font-size: 11.5px;
}

.recipe-section-head span {
  color: #8a9c8d;
  font-size: 9px;
}

.recipe-ingredient-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.recipe-ingredient-row {
  display: grid;
  grid-template-columns: 58px minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px;
  padding: 5px 6px;
  border-bottom: 1px dashed rgba(145, 167, 144, 0.18);
  font-size: 10px;
}

.recipe-ingredient-row:last-child {
  border-bottom: 0;
}

.recipe-ingredient-row strong {
  overflow: hidden;
  color: #3c5343;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recipe-ingredient-row small {
  color: #8c9d8e;
  font-size: 9px;
}

.recipe-ingredient-row.needs-shopping strong {
  color: #a15a1f;
}

.recipe-ingredient-row.is-staple strong {
  color: #809283;
  font-weight: 500;
}

.recipe-ingredient-status {
  padding: 2px 5px;
  border-radius: 999px;
  color: #8b703e;
  font-size: 8.5px;
  text-align: center;
  white-space: nowrap;
  background: rgba(248, 232, 198, 0.65);
}

.recipe-ingredient-status.is-ready {
  color: #357155;
  background: rgba(188, 235, 203, 0.66);
}

.recipe-ingredient-status.is-staple {
  color: #718775;
  background: rgba(224, 238, 228, 0.7);
}

.recipe-ingredient-row.needs-shopping .recipe-ingredient-status {
  color: #9a4f17;
  background: rgba(255, 221, 180, 0.8);
}

.recipe-detail-right {
  display: flex;
  flex-direction: column;
}

.recipe-steps {
  margin-bottom: 10px;
}

.recipe-tips {
  margin-bottom: 10px;
}

.recipe-tip-line {
  margin: 0 0 4px;
  color: #5f7666;
  font-size: 10px;
  line-height: 1.55;
}

.recipe-allergen-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin-top: 5px;
  color: #9b6021;
  font-size: 9.5px;
}

.recipe-allergen-line strong {
  color: #7e5a2f;
}

.recipe-allergen-line span {
  padding: 2px 5px;
  border-radius: 999px;
  background: rgba(255, 227, 191, 0.7);
}

.recipe-allergen-line.is-free {
  color: #7d947f;
}

.recipe-slot-picker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin: 2px 0 9px;
  color: #6f8575;
  font-size: 10px;
}

.recipe-slot-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.recipe-slot-buttons button {
  padding: 4px 8px;
  border: 1px solid rgba(137, 171, 144, 0.28);
  border-radius: 999px;
  color: #5f7868;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.7);
}

.recipe-slot-buttons button.active {
  color: #fffdf5;
  border-color: #5c8b6b;
  font-weight: 800;
  background: linear-gradient(145deg, #729d7c, #4f7d5e);
}

.recipe-slot-buttons button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.library-actions {
  margin-top: 0;
}

.library-actions .book-action {
  font-size: 10px;
}

.allergy-block-note {
  margin: 8px 0 0;
  padding: 7px 9px;
  border: 1px solid rgba(196, 78, 72, 0.28);
  border-radius: 9px;
  color: #8f2926;
  font-size: 9.5px;
  background: rgba(255, 224, 220, 0.65);
}

.recipe-disclaimer {
  margin: 8px 0 0;
  color: #9aab9c;
  font-size: 8.5px;
  line-height: 1.5;
}

.detail-footer {
  justify-content: flex-start;
  gap: 10px;
}

.detail-footer-link {
  padding: 4px 8px;
  border: 1px solid rgba(134, 167, 140, 0.24);
  border-radius: 999px;
  color: #4b6c58;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: rgba(255, 252, 244, 0.7);
}

.detail-footer-link:hover {
  background: #fffdf5;
}

.detail-footer-note {
  margin-left: auto;
  color: #93a495;
  font-size: 9px;
}

.is-fallback .library-shell {
  padding: 9px 10px 0;
  gap: 7px;
}

.is-fallback .library-search input {
  height: 38px;
  font-size: 13px;
}

.is-fallback .library-filters {
  flex-wrap: nowrap;
  overflow-x: auto;
  padding-bottom: 2px;
  scrollbar-width: none;
}

.is-fallback .library-filters::-webkit-scrollbar {
  display: none;
}

.is-fallback .library-filter {
  flex: 0 0 auto;
}

.is-fallback .library-stage {
  padding: 6px 28px 0;
}

.is-fallback .book-spread.recipe-detail-spread {
  inset: 6px 28px 4px;
  border-radius: 14px;
}

.is-fallback .library-mobile-list {
  padding-bottom: max(16px, env(safe-area-inset-bottom));
}

@container (max-width: 560px) {
  .book-tab {
    padding: 7px 8px;
    gap: 6px;
  }

  .book-tab-icon {
    width: 26px;
    height: 26px;
    font-size: 14px;
  }

  .book-tab small {
    display: none;
  }

  .book-controls {
    gap: 4px 8px;
  }

  .library-controls {
    gap: 4px 8px;
  }

  .library-count {
    margin-left: 0;
  }

  .recipe-detail-spread {
    inset: 6px 28px 4px;
  }

  .recipe-detail-head h2 {
    font-size: 20px;
  }
}

@container (max-width: 820px) {
  .book-plan-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 767px) {
  .pantry-recipe-book {
    position: fixed;
    inset: 0 !important;
    width: 100vw;
    height: 100dvh;
    padding: 0;
  }

  .book-panel {
    width: 100%;
    height: 100%;
    max-height: none;
    border: 0;
    border-radius: 0;
  }

  .book-topbar {
    padding-top: max(11px, env(safe-area-inset-top));
  }

  .book-tabs {
    position: sticky;
    top: 0;
    z-index: 4;
    padding: 7px 10px;
    background: rgba(252, 253, 246, 0.97);
    backdrop-filter: blur(10px);
  }

  .book-tab {
    flex: 0 0 148px;
    min-width: 148px;
    padding: 7px 8px;
  }

  .book-footer {
    padding-bottom: max(12px, env(safe-area-inset-bottom));
  }

  .book-plan-shell {
    padding: 10px 12px max(18px, env(safe-area-inset-bottom));
  }

  .book-plan-head {
    flex-direction: column;
    gap: 5px;
  }

  .book-plan-head h2 {
    font-size: 20px;
  }

  .book-plan-weather {
    align-self: flex-start;
  }

  .plan-preview-totals {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .book-tab strong {
    font-size: 11px;
  }

  .book-tab small {
    display: none;
  }

  .library-page {
    padding: 14px 14px 12px;
  }

  .library-detail-shell .book-stage {
    padding: 6px 28px 0;
  }

  .detail-footer-note {
    display: none;
  }

  .recipe-detail-right {
    padding-bottom: 18px;
  }
}

/* =========================================================
   C 端 3D 菜谱书 · 暖杏奶油纸张与靛蓝 AI 辅助
   保留原有翻页 / 规划 / 应用逻辑，仅统一视觉
   ========================================================= */
.book-panel {
  color: #3e2a20;
  border-color: rgba(255, 138, 91, 0.24);
  background:
    radial-gradient(circle at 92% 3%, rgba(255, 201, 155, 0.3), transparent 36%),
    radial-gradient(circle at 4% 92%, rgba(255, 226, 205, 0.35), transparent 42%),
    linear-gradient(155deg, rgba(255, 252, 247, 0.98), rgba(255, 244, 234, 0.96) 58%, rgba(255, 235, 221, 0.97));
  box-shadow: 0 32px 100px rgba(43, 24, 14, 0.5), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.book-topbar {
  border-bottom-color: rgba(255, 138, 91, 0.18);
  background: linear-gradient(180deg, rgba(255, 252, 247, 0.9), rgba(255, 243, 233, 0.58));
}

.book-brand-icon {
  background: linear-gradient(145deg, #ffe6d4, #ffe0c6);
  box-shadow: inset 0 -3px 0 rgba(169, 54, 24, 0.08), 0 5px 14px rgba(150, 70, 35, 0.1);
}

.book-brand strong {
  color: #2b1d16;
}

.book-brand small {
  color: #9a8175;
}

.book-page-chip {
  border-color: rgba(255, 138, 91, 0.22);
  color: #8a6f61;
  background: rgba(255, 255, 255, 0.68);
}

.book-close {
  border-color: rgba(255, 138, 91, 0.24);
  color: #8a6f61;
  background: linear-gradient(145deg, rgba(255, 255, 255, 0.96), rgba(255, 240, 230, 0.9));
}

.book-close:hover {
  color: #a93618;
  background: #fff0e6;
}

.book-tabs {
  border-bottom-color: rgba(255, 138, 91, 0.16);
  background: linear-gradient(180deg, rgba(255, 252, 247, 0.72), rgba(255, 243, 233, 0.46));
}

.book-tab {
  border-color: rgba(255, 138, 91, 0.2);
  color: #7a5a49;
  background: rgba(255, 255, 255, 0.62);
}

.book-tab:hover {
  border-color: rgba(255, 122, 69, 0.4);
  color: #a93618;
  background: #fff7f1;
}

.book-tab.active {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.24);
}

.book-tab.active small {
  color: rgba(255, 255, 255, 0.78);
}

.book-tab-icon {
  background: linear-gradient(145deg, #fff0e4, #ffe0cc);
}

.book-tab.active .book-tab-icon {
  background: rgba(255, 255, 255, 0.18);
}

.book-tab small {
  color: #9a8175;
}

.book-plan-kicker {
  color: #b8451f;
}

.book-plan-head h2 {
  color: #2b1d16;
}

.book-plan-head p {
  color: #8a7062;
}

.book-plan-weather {
  border-color: rgba(255, 138, 91, 0.24);
  color: #9a5a32;
  background: #fff4ea;
}

.plan-condition-note {
  border-color: rgba(255, 138, 91, 0.2);
  color: #7a655b;
  background: rgba(255, 250, 246, 0.82);
}

.plan-condition-note > span,
.plan-condition-note em {
  color: #a37a67;
}

.plan-condition-note strong {
  color: #a93618;
}

.plan-condition-note i {
  color: #d3b7a7;
}

.book-plan-form,
.book-plan-preview {
  border-color: rgba(255, 138, 91, 0.22);
  background: linear-gradient(155deg, rgba(255, 253, 249, 0.96), rgba(255, 244, 234, 0.9));
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.06);
}

.plan-form-row label,
.plan-preference {
  color: #7a5a49;
}

.plan-form-row select,
.plan-preference textarea {
  border-color: rgba(255, 138, 91, 0.3);
  color: #3e2a20;
  background: #fffdf9;
}

.plan-form-row select:focus,
.plan-preference textarea:focus {
  border-color: #f97316;
  box-shadow: 0 0 0 3px rgba(255, 122, 69, 0.14);
}

.plan-preference > small {
  color: #b09a8d;
}

.plan-weather-note {
  border-color: rgba(255, 138, 91, 0.18);
  color: #7a655b;
  background: #fff7f1;
}

.plan-expiry-note {
  border-color: rgba(245, 158, 11, 0.24);
  color: #8a6224;
  background: #fff8e9;
}

.plan-expiry-note strong {
  color: #a16207;
}

.plan-generate-btn,
.plan-apply-btn {
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 7px 16px rgba(242, 84, 45, 0.24);
}

.plan-generate-btn:hover:not(:disabled),
.plan-apply-btn:hover:not(:disabled) {
  background: linear-gradient(135deg, #ff8b5b, #e84820);
}

.plan-generate-hint,
.plan-apply-note {
  color: #9a8175;
}

.plan-error-note {
  color: #b91c1c;
  background: #fff0ee;
}

.plan-guardian-card {
  border-color: rgba(99, 102, 241, 0.2);
  background: #f4f3ff;
}

.plan-guardian-title strong {
  color: #4338ca;
}

.plan-guardian-title small {
  color: #8a86a8;
}

.plan-guardian-tags span {
  color: #4f46e5;
  background: #e8e9ff;
}

.plan-guardian-card ul {
  color: #6f6b8f;
}

.plan-preview-head h3 {
  color: #2b1d16;
}

.plan-preview-head p {
  color: #9a8175;
}

.plan-preview-badge {
  color: #a16207;
  background: #fff4dc;
}

.plan-preview-badge.is-current {
  color: #15803d;
  background: #eafaf0;
}

.plan-preview-hold,
.plan-shortfall {
  border-color: rgba(245, 158, 11, 0.24);
  color: #8a6224;
  background: #fff8e9;
}

.plan-shortfall strong {
  color: #a16207;
}

.plan-preview-checks span {
  color: #15803d;
  background: #eafaf0;
}

.plan-preview-totals div {
  background: #fff7f1;
}

.plan-preview-totals span {
  color: #9a8175;
}

.plan-preview-totals strong {
  color: #a93618;
}

.plan-calorie-formula {
  color: #a39186;
}

.plan-preview-meals article,
.plan-current-meals article {
  border-color: rgba(255, 138, 91, 0.18);
  background: rgba(255, 253, 249, 0.86);
}

.plan-meal-slot {
  color: #b8451f;
  background: #fff0e6;
}

.plan-preview-meals strong,
.plan-current-meals strong {
  color: #3e2a20;
}

.plan-preview-meals small,
.plan-current-meals small {
  color: #9a8175;
}

.plan-preview-meals .plan-meal-missing {
  color: #b45309;
}

.plan-preview-meals .plan-meal-stocked {
  color: #15803d;
}

.plan-preview-empty h3 {
  color: #3e2a20;
}

.plan-preview-empty p,
.plan-current-note {
  color: #9a8175;
}

.plan-current-reference {
  border-color: rgba(255, 138, 91, 0.3);
  background: rgba(255, 249, 244, 0.82);
}

.plan-current-reference-badge {
  color: #15803d;
}

.plan-current-reference strong {
  color: #5c4337;
}

.plan-current-reference p {
  color: #9a8175;
}

/* 菜谱详情与收藏 */
.recipe-detail-spread {
  color: #3e2a20;
  background: linear-gradient(155deg, rgba(255, 253, 249, 0.96), rgba(255, 243, 233, 0.92));
}

.recipe-detail-head h2 {
  color: #2b1d16;
}

.recipe-health-tag {
  border-color: rgba(255, 138, 91, 0.2);
  color: #7a655b;
  background: #fff7f1;
}

.recipe-health-tag.is-protein {
  color: #4338ca;
  background: #eef0ff;
  border-color: rgba(99, 102, 241, 0.22);
}

.recipe-health-tag.is-ready {
  color: #15803d;
  background: #eafaf0;
  border-color: rgba(34, 197, 94, 0.2);
}

.recipe-health-tag.is-shopping {
  color: #b45309;
  background: #fff7e6;
  border-color: rgba(245, 158, 11, 0.22);
}

.recipe-warning {
  border-color: rgba(255, 138, 91, 0.18);
  background: #fff7f1;
}

.recipe-warning.is-danger {
  border-color: rgba(239, 68, 68, 0.2);
  background: #fff0ee;
}

.recipe-warning.is-warning {
  border-color: rgba(245, 158, 11, 0.22);
  background: #fff7e6;
}

.recipe-warning.is-info {
  border-color: rgba(99, 102, 241, 0.2);
  background: #eef0ff;
}

.recipe-section-head h3,
.recipe-alternatives-head strong,
.recipe-ingredient-row strong {
  color: #3e2a20;
}

.recipe-section-head span,
.recipe-alternatives-head span,
.recipe-ingredient-row small,
.recipe-portion-note {
  color: #9a8175;
}

.recipe-ingredient-row {
  border-bottom-color: rgba(255, 138, 91, 0.12);
}

.recipe-ingredient-status.is-ready {
  color: #15803d;
  background: #eafaf0;
}

.recipe-ingredient-status.is-staple {
  color: #a16207;
  background: #fff7e6;
}

.recipe-ingredient-row.needs-shopping .recipe-ingredient-status {
  color: #b45309;
  background: #fff0e6;
}

.recipe-slot-buttons button {
  border-color: rgba(255, 138, 91, 0.22);
  color: #7a5a49;
  background: rgba(255, 255, 255, 0.78);
}

.recipe-slot-buttons button.active {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
}

.recipe-disclaimer {
  border-color: rgba(255, 138, 91, 0.16);
  color: #9a8175;
  background: rgba(255, 255, 255, 0.55);
}
</style>
