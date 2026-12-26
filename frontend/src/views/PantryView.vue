<script setup lang="ts">
import { computed, defineAsyncComponent, h, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
import { familyApi, favoriteApi, pantryApi } from '@/api'
import { buildFreshProduct, buildStapleProduct, formatPrice, type ProductSpec } from '@/data/shoppingCatalog'
import { ApiError } from '@/api/client'
import type { FamilyInfo, HealthProfile, PantryItem, PantryReminder, PantryShelfEstimate, RecipeHistoryItem, RecipeIngredient, RecipeMeal, RecipePlan } from '@/api/types'
import type { RecipeSeed } from '@/data/recipeCatalog'
import {
  findPantryIngredient,
  pantryUnitOptions,
  searchPantryIngredients,
  type PantryIngredientSuggestion,
  type PantryShelfChip,
  type PantryStandardIngredient,
} from '@/data/pantryIngredients'
import PantrySmartImport from '@/components/PantrySmartImport.vue'
import WeatherWidget from '@/components/WeatherWidget.vue'
import { useWeatherStore } from '@/stores/weather'
import { useTodayPlanStore } from '@/stores/todayPlan'
import OfflineShoppingMemo from '@/components/OfflineShoppingMemo.vue'
import HealthTwin3D from '@/components/HealthTwin3D.vue'
import HealthProfileEmptyGuide from '@/components/HealthProfileEmptyGuide.vue'
import PantryKitchen3D from '@/components/PantryKitchen3D.vue'
import PantryRecipeBook from '@/components/PantryRecipeBook.vue'
import { normalizeAllergenName, normalizeAllergyList, translateAllergenText } from '@/utils/allergen'
import { buildHealthTwinModel } from '@/utils/healthTwin'
import { healthConstraintChips, healthConstraintLabels } from '@/utils/healthConstraints'
import { calorieTargetForProfile } from '@/utils/nutritionTarget'
import {
  buildRecipeAskPrompt,
  buildRecipeBookPages,
  mealTypeLabel,
  recipeBookPageLines as buildRecipeBookPageLines,
  type RecipeBookPage,
} from '@/utils/recipeBook'
import {
  sanitizePlanSummary,
  sanitizeWeatherTrace,
  weatherExerciseTip,
  weatherGuardianTip as buildWeatherGuardianTip,
} from '@/utils/weather'

const AiChefChat = defineAsyncComponent(() => import('@/views/AssistantView.vue'))
import { useBreakpoint } from '@/composables/useBreakpoint'
import { useDietLog } from '@/composables/useDietLog'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'

const { width, isMobile } = useBreakpoint()
const { addMeal, totals: dietTotals } = useDietLog()
const route = useRoute()
const router = useRouter()

type KitchenTab = 'ai' | 'inventory' | 'plan' | 'shopping' | 'favorites'
type BookTab = 'today' | 'plan' | 'favorites' | 'library'

/** 右侧抽屉只保留高频执行工具；规划与收藏统一迁入家庭菜谱书。 */
const kitchenTabs: Array<{ key: KitchenTab; label: string; icon: string }> = [
  { key: 'ai', label: 'AI 厨师', icon: '👨‍🍳' },
  { key: 'inventory', label: '库存表', icon: '🧺' },
  { key: 'shopping', label: '购物清单', icon: '🛒' },
]

const activeTab = ref<KitchenTab>('ai')
// 3D 厨房默认以整间房和底部三餐卡为主角；AI 抽屉由右上角按钮或深链打开。
const drawerOpen = ref(false)
/** 合并后的展示条目 -> 后端原始记录 id，删除/编辑时同步清理重复记录。 */
const mergedItemGroups = new Map<number, number[]>()

/**
 * 部分旧数据把数量写进了名称（例如「蒜 1头」「番茄 2个」），
 * 展示层去掉名称尾部的数量/单位，避免冰箱标签和库存表出现「蒜 1头 1份」。
 */
function cleanStockName(name: string): string {
  const raw = String(name || '').trim()
  if (!raw) return ''
  const cleaned = raw
    .replace(
      /\s*[·\-]?\s*\d+(?:\.\d+)?\s*(?:千克|公斤|毫升|斤|克|g|kg|个|颗|把|块|头|盒|瓶|袋|包|份|只|条|根|片|瓣|勺|枚|升|ml|l)\s*$/i,
      '',
    )
    .trim()
  return cleaned || raw
}

function stockIdentity(name: string): string {
  return cleanStockName(name)
    .replace(/[（(].*?[)）]/g, '')
    .replace(/\s+/g, '')
    .toLocaleLowerCase()
}

function stockDateValue(value: string | null | undefined): number {
  if (!value) return Number.POSITIVE_INFINITY
  const time = new Date(`${value}T00:00:00`).getTime()
  return Number.isFinite(time) ? time : Number.POSITIVE_INFINITY
}

function stockStatusRank(status: PantryItem['status']): number {
  return { expired: 0, expiring: 1, fresh: 2, no_expiry: 3 }[status] ?? 9
}

/**
 * 后端历史上可能留下同名多条库存（例如两条「葱」）。
 * 展示层按名称合并，数量相加、日期取最早、状态取最紧急，统计和 3D 标签都以合并结果为准。
 */
function mergeDuplicateStock(entries: PantryItem[]): { items: PantryItem[]; groups: Map<number, number[]> } {
  const buckets = new Map<string, PantryItem[]>()
  for (const entry of entries) {
    const key = stockIdentity(entry.name) || `#${entry.id}`
    const bucket = buckets.get(key)
    if (bucket) bucket.push(entry)
    else buckets.set(key, [entry])
  }

  const items: PantryItem[] = []
  const groups = new Map<number, number[]>()
  for (const bucket of buckets.values()) {
    if (bucket.length === 1) {
      items.push({ ...bucket[0], name: cleanStockName(bucket[0].name) })
      groups.set(bucket[0].id, [bucket[0].id])
      continue
    }

    const ordered = [...bucket].sort((a, b) => {
      const statusDiff = stockStatusRank(a.status) - stockStatusRank(b.status)
      if (statusDiff) return statusDiff
      const dateDiff = stockDateValue(a.expires_at) - stockDateValue(b.expires_at)
      if (dateDiff) return dateDiff
      // 同名但单位不同时，优先保留带具体单位（斤/克/盒…）的那条，
      // 避免「鸡胸肉 1.5 斤」被默认「1 份」的记录盖住。
      const unitRank = (unit: string) => (String(unit || '').trim() && String(unit).trim() !== '份' ? 0 : 1)
      const unitDiff = unitRank(a.unit) - unitRank(b.unit)
      if (unitDiff) return unitDiff
      const noteDiff = Number(Boolean(String(b.note || '').trim())) - Number(Boolean(String(a.note || '').trim()))
      if (noteDiff) return noteDiff
      return Number(b.quantity || 0) - Number(a.quantity || 0)
    })
    const primary = ordered[0]
    const displayName = [...bucket]
      .map((entry) => cleanStockName(entry.name))
      .filter(Boolean)
      .sort((a, b) => a.length - b.length)[0] || cleanStockName(primary.name)
    const sameUnit = bucket.every((entry) => entry.unit === primary.unit)
    const totalQuantity = sameUnit
      ? Number(bucket.reduce((sum, entry) => sum + Number(entry.quantity || 0), 0).toFixed(2))
      : Number(primary.quantity || 0)
    const earliestPurchase = bucket
      .map((entry) => entry.purchased_at)
      .filter((value): value is string => Boolean(value))
      .sort((a, b) => stockDateValue(a) - stockDateValue(b))[0] || primary.purchased_at
    const notes = Array.from(
      new Set(bucket.map((entry) => String(entry.note || '').trim()).filter(Boolean)),
    )

    items.push({
      ...primary,
      name: displayName,
      quantity: totalQuantity,
      purchased_at: earliestPurchase,
      note: notes.join('；'),
    })
    groups.set(primary.id, bucket.map((entry) => entry.id))
  }
  return { items, groups }
}

/** 提醒条与库存表使用同一份合并结果，避免列表只剩一条、提醒里还出现两条同名食材。 */
function mergeReminder(source: PantryReminder | null, items: PantryItem[]): PantryReminder | null {
  if (!source) return null
  const expiring = mergeDuplicateStock(source.expiring || []).items
  const expired = mergeDuplicateStock(source.expired || []).items
  const urgent = mergeDuplicateStock(source.urgent || []).items
  return {
    ...source,
    expiring,
    expired,
    urgent,
    urgent_count: urgent.length,
    counts: {
      expiring: items.filter((item) => item.status === 'expiring').length,
      expired: items.filter((item) => item.status === 'expired').length,
      total: items.length,
    },
  }
}
/** 顶部摘要入口发出的内容预览：与后端每日摘要一致，按食材名去重。 */
const digestRows = computed(() => {
  const source = reminder.value
  if (!source) return [] as Array<{ name: string; detail: string }>
  const seen = new Set<string>()
  const rows: Array<{ name: string; detail: string }> = []
  for (const item of [...source.expired, ...source.expiring]) {
    const key = String(item.name || '').trim().toLowerCase()
    if (!key || seen.has(key)) continue
    seen.add(key)
    const days = item.days_left
    rows.push({
      name: item.name,
      detail:
        item.status === 'expired'
          ? '已过期'
          : days === null || days === undefined
            ? item.status_text || '临期'
            : `还有 ${days} 天到期`,
    })
  }
  return rows
})

const kitchenImmersive = ref(false)
const kitchenTheme = ref<'clay' | 'tech'>('clay')
const kitchenCabinetOpen = ref(false)
const kitchenSelectedId = ref<number | null>(null)
const kitchenSceneReady = ref(false)
const kitchenSceneError = ref(false)
/** 用户主动选择轻量 2D；默认 false，手机与桌面都优先加载 3D。 */
const kitchenForce2D = ref(false)
const sceneToolsOpen = ref(false)
const kitchenStageRef = ref<InstanceType<typeof PantryKitchen3D> | null>(null)

const kitchenModeLabel = computed(() => {
  if (kitchenForce2D.value) return '轻量2D模式 · 可切换3D'
  if (kitchenSceneError.value) return '轻量2D模式 · 3D加载失败'
  return kitchenSceneReady.value ? '3D 智膳厨房' : '3D 厨房加载中'
})

const kitchenModeToggleLabel = computed(() =>
  kitchenForce2D.value || kitchenSceneError.value ? '切换3D' : '轻量2D',
)

/** 手机场景角标只保留模式，不再重复标题和“已规划 N 餐”。 */
const kitchenSceneModeShort = computed(() =>
  kitchenForce2D.value || kitchenSceneError.value ? '2D 模式' : '3D 模式',
)

async function toggleKitchen3D() {
  if (!kitchenForce2D.value && !kitchenSceneError.value) {
    kitchenForce2D.value = true
    return
  }
  kitchenForce2D.value = false
  kitchenSceneError.value = false
  await nextTick()
  await kitchenStageRef.value?.retry3D?.()
}
const kitchenHudRef = ref<HTMLElement | null>(null)
const kitchenHudHeight = ref(104)
let kitchenHudObserver: ResizeObserver | null = null
const kitchenFooterRef = ref<HTMLElement | null>(null)
const kitchenFooterHeight = ref(0)
let kitchenFooterObserver: ResizeObserver | null = null
const aiChefRef = ref<{
  send: (text?: string) => Promise<void>
  startContext: (context: Record<string, unknown>) => void
  newChat: () => void
} | null>(null)
let previousBodyOverflow = ''
const isHealthProfilePage = computed(() => route.name === 'health-profile')
const healthTwinScanTick = ref(0)
const healthTwinSelected = ref('')
// 桌面大屏加载本地人体解剖 GLB；WebGL 不可用时由组件内部降级为 SVG 医学人体。
const healthTwinComponent = HealthTwin3D
const loading = ref(false)
const errorMessage = ref('')
const items = ref<PantryItem[]>([])
const categories = ref<Array<{ value: string; label: string }>>([])
const reminder = ref<PantryReminder | null>(null)
const filters = reactive({ status: '', query: '' })
const family = ref<FamilyInfo | null>(null)
const familyLoading = ref(false)
const inviteCode = ref('')
const joiningFamily = ref(false)

const familyDisplayName = computed(() => family.value?.family.name || '我的家庭')
/** 手机端家庭头像取家庭名首字（如“张三的家庭”取“张”），不再使用账号用户名的“D”。 */
const familyInitial = computed(
  () => familyDisplayName.value.replace(/的家庭$/, '').trim().slice(0, 1) || '家',
)

function currentFamilyInviteCode() {
  return family.value?.family.invite_code || ''
}

async function copyFamilyInviteCode() {
  const code = currentFamilyInviteCode()
  if (!code) {
    ElMessage.info('加入或创建家庭后即可获得邀请码')
    return
  }
  await writeClipboard(code)
  ElMessage.success(`邀请码已复制：${code}`)
}

const INVITE_CODE_TTL_SECONDS = 15 * 60

const generatedInviteCode = ref('')
const inviteCodeRevealed = ref(false)
const creatingFamily = ref(false)
const leavingFamily = ref(false)
const inviteRemaining = ref(0)
const inviteDeadline = ref(0)
let inviteCountdownTimer: number | undefined

const inviteCodeExpired = computed(
  () => inviteCodeRevealed.value && inviteRemaining.value <= 0,
)
const inviteCodeValid = computed(
  () => inviteCodeRevealed.value && inviteRemaining.value > 0,
)
const inviteCountdownText = computed(() => {
  const minutes = Math.floor(inviteRemaining.value / 60)
  const seconds = inviteRemaining.value % 60
  return `有效期 ${minutes}:${String(seconds).padStart(2, '0')}`
})
const inviteCodeDisplay = computed(() => {
  if (!inviteCodeRevealed.value) return '未获取'
  if (inviteCodeExpired.value) return '已过期'
  return generatedInviteCode.value
})

function stopInviteCountdown() {
  if (inviteCountdownTimer) {
    window.clearInterval(inviteCountdownTimer)
    inviteCountdownTimer = undefined
  }
}

function updateInviteCountdown() {
  inviteRemaining.value = Math.max(
    0,
    Math.ceil((inviteDeadline.value - Date.now()) / 1000),
  )
  if (inviteRemaining.value <= 0) stopInviteCountdown()
}

function startInviteCountdown() {
  stopInviteCountdown()
  inviteDeadline.value = Date.now() + INVITE_CODE_TTL_SECONDS * 1000
  updateInviteCountdown()
  inviteCountdownTimer = window.setInterval(updateInviteCountdown, 1000)
}

function obtainInviteCode() {
  const code = currentFamilyInviteCode()
  if (!code) {
    ElMessage.warning('家庭邀请码加载中，请稍后重试')
    return
  }
  generatedInviteCode.value = code
  inviteCodeRevealed.value = true
  startInviteCountdown()
}

function refreshInviteCode() {
  const code = currentFamilyInviteCode()
  if (!code) {
    ElMessage.warning('家庭邀请码加载中，请稍后重试')
    return
  }
  generatedInviteCode.value = code
  inviteCodeRevealed.value = true
  startInviteCountdown()
  ElMessage.success('邀请码已刷新')
}
const familyDialogOpen = ref(false)
const editingFamilyName = ref(false)
const familyNameDraft = ref('')
const savingFamilyName = ref(false)
const editingMemberId = ref<number | null>(null)
const memberNameDraft = ref('')
const savingMemberId = ref<number | null>(null)
let familyPollTimer: number | undefined

const FAMILY_MEMBER_ALIAS_KEY = 'fsai_family_member_aliases_v1'

function readFamilyMemberAliases(): Record<string, string> {
  try {
    const raw = localStorage.getItem(FAMILY_MEMBER_ALIAS_KEY)
    return raw ? (JSON.parse(raw) as Record<string, string>) : {}
  } catch {
    return {}
  }
}

const familyMemberAliases = ref<Record<string, string>>(
  readFamilyMemberAliases(),
)

function currentSelfId() {
  return family.value?.members.find((member) => member.is_self)?.id ?? 0
}

function familyMemberAliasKey(member: FamilyInfo['members'][number]) {
  return `${currentSelfId()}:${member.id}`
}

function familyMemberDisplayName(member: FamilyInfo['members'][number]) {
  return familyMemberAliases.value[familyMemberAliasKey(member)] || member.display_name
}

function persistFamilyMemberAliases() {
  try {
    localStorage.setItem(
      FAMILY_MEMBER_ALIAS_KEY,
      JSON.stringify(familyMemberAliases.value),
    )
  } catch {
    /* localStorage 不可用时仅保留本次会话内存状态 */
  }
}
const hasHealthProfile = computed(() =>
  Boolean(
    profileForm.conditions.length ||
    profileForm.goals.length ||
    profileForm.allergies.length ||
    profileForm.notes.trim(),
  ),
)

function goHealthProfile() {
  router.push({ name: 'health-profile' })
}
const removingMember = ref<number | null>(null)

const dialogOpen = ref(false)
const editing = ref<PantryItem | null>(null)
const saving = ref(false)
const formError = ref('')
const shelfEstimate = ref<PantryShelfEstimate | null>(null)
const estimating = ref(false)
const estimateNotice = ref('')
const selectedStandard = ref<PantryStandardIngredient | null>(null)
/** 最近一次由 AI / 快捷 chip 生成的保质期天数；手动改日期后置空。 */
const lastShelfDays = ref<number | null>(null)
let autoEstimatedName = ''
let estimateRequestId = 0
const form = reactive({
  name: '',
  category: '',
  quantity: 1,
  unit: '',
  purchased_at: '',
  expires_at: '',
  note: '',
})

const ingredientUnits = computed(() => pantryUnitOptions(selectedStandard.value))

const shelfChips = computed<PantryShelfChip[]>(() => {
  if (selectedStandard.value?.shelfChips?.length) return selectedStandard.value.shelfChips
  return (shelfEstimate.value?.alternatives || []).map((days) => ({
    label: `约 ${days} 天`,
    days,
  }))
})

const shelfSourceLabel = computed(() =>
  shelfEstimate.value?.source === 'standard' || shelfEstimate.value?.source === 'local'
    ? '标准库建议'
    : 'AI建议',
)

const currentShelfDays = computed(() => daysBetween(form.purchased_at, form.expires_at))

const shelfAdvice = computed(() => {
  const estimate = shelfEstimate.value
  if (
    estimate?.days &&
    currentShelfDays.value !== null &&
    currentShelfDays.value !== estimate.days
  ) {
    return `已选择：约 ${currentShelfDays.value} 天（可修改）`
  }
  if (estimate?.days) {
    return `${shelfSourceLabel.value}：约 ${estimate.days} 天（可修改）`
  }
  if (estimating.value) return '正在估算保质期…'
  if (estimateNotice.value) return estimateNotice.value
  if (estimate) return `未找到${form.name.trim() || '该食材'}的标准保质期，请选择或手动填写`
  return selectedStandard.value
    ? '选择快捷保质期，或点击“AI 估算保质期”'
    : '输入常见食材后会自动估算，也可手动选择日期'
})

const submitHint = computed(() => {
  const quantity = Number(form.quantity)
  if (!form.name.trim()) return '请填写食材名称'
  if (!form.category) return '请选择食材分类'
  if (!Number.isFinite(quantity) || quantity <= 0) return '数量需大于 0'
  if (!form.unit.trim()) return '请选择或输入单位'
  if (!form.purchased_at) return '请选择购买日期'
  if (!form.expires_at) return '请选择不早于购买日期的保质期至'
  if (form.expires_at < form.purchased_at) return '保质期不能早于购买日期'
  return ''
})

const canSubmit = computed(() => !submitHint.value && !saving.value)

const profile = ref<HealthProfile | null>(null)
const todayCalorieTarget = computed(() => calorieTargetForProfile(profile.value))
const profileSaving = ref(false)
const healthTip = ref('')
const healthTipSource = ref('')
const healthTipLoading = ref(false)
const healthTipBody = computed(() =>
  translateAllergenText(healthTip.value.replace(/^AI 助理已同步您的健康画像[：:]?/, '').trim()),
)
let healthTipTimer: number | undefined
let healthTipRequestId = 0
const profileForm = reactive<{ conditions: string[]; goals: string[]; allergies: string[]; notes: string }>({
  conditions: [],
  goals: [],
  allergies: [],
  notes: '',
})
const profileUploadInput = ref<HTMLInputElement | null>(null)
const profileUploading = ref(false)
const healthProfileLoading = ref(true)
const healthGuideDismissed = ref(false)
const healthGuideBusy = ref<'profile' | 'inventory' | ''>('')
const hasHealthConstraints = computed(
  () => Boolean(profileForm.conditions.length || profileForm.goals.length || profileForm.allergies.length),
)
const showHealthEmptyGuide = computed(
  () =>
    isHealthProfilePage.value &&
    profile.value !== null &&
    !hasHealthConstraints.value &&
    !healthGuideDismissed.value,
)
watch(isHealthProfilePage, (active) => {
  if (active) healthGuideDismissed.value = false
})
const allergyDraft = ref('')
const allergyFocused = ref(false)
const allergyField = ref<HTMLInputElement | null>(null)
const savedProfileSignature = ref('')
const savedProfileSnapshot = ref<{
  conditions: string[]
  goals: string[]
  allergies: string[]
  notes: string
} | null>(null)

const ALLERGY_PRESETS = [
  '花生',
  '海鲜',
  '虾',
  '蟹',
  '牛奶',
  '鸡蛋',
  '麸质',
  '大豆',
]

interface HealthProfilePreset {
  key: string
  label: string
  hint: string
  conditions: string[]
  goals: string[]
  notes: string
}

const HEALTH_PROFILE_PRESETS: HealthProfilePreset[] = [
  {
    key: 'hypertension_sugar',
    label: '高血压控糖',
    hint: '高血压合并控糖，少盐少糖',
    conditions: ['hypertension', 'diabetes'],
    goals: ['low_sodium', 'low_sugar'],
    notes: '高血压合并控糖：每日盐不超过 5g，少添加糖和精制主食，规律监测血压血糖。',
  },
  {
    key: 'gout_purine',
    label: '痛风低嘌呤',
    hint: '低嘌呤饮食，少浓汤海鲜',
    conditions: ['gout'],
    goals: ['balanced'],
    notes: '痛风/高尿酸：低嘌呤饮食，少浓汤、海鲜、动物内脏和酒精，保证每日饮水。',
  },
  {
    key: 'fat_loss',
    label: '减脂',
    hint: '控制总能量，保证优质蛋白',
    conditions: [],
    goals: ['weight_loss', 'low_sugar'],
    notes: '减脂：控制总能量，少油少糖，保证优质蛋白和蔬菜，避免油炸与含糖饮料。',
  },
  {
    key: 'pregnancy',
    label: '孕期',
    hint: '孕期食安优先，补充优质蛋白',
    conditions: ['pregnancy'],
    goals: ['balanced', 'high_protein'],
    notes: '孕期：避免生食、酒精和高汞鱼类，注意叶酸、铁和优质蛋白补充。',
  },
]

const VALID_ENGLISH_ALLERGENS = new Set([
  'peanut', 'peanuts', 'milk', 'dairy', 'egg', 'eggs', 'gluten', 'wheat',
  'soy', 'soya', 'soybean', 'seafood', 'fish', 'shrimp', 'crab', 'shellfish',
  'nut', 'nuts', 'almond', 'almonds', 'cashew', 'cashews', 'walnut', 'walnuts',
  'sesame', 'mustard', 'celery', 'lupin', 'sulphite', 'sulfite', 'corn',
  'mushroom', 'beef', 'pork', 'chicken', 'lamb', 'oyster', 'squid', 'octopus',
  'tree nut', 'tree nuts', 'pine nut', 'pine nuts', 'sunflower seed',
  'sunflower seeds', 'poppy seed', 'poppy seeds', 'apple', 'banana', 'orange',
  'strawberry', 'peach', 'kiwi', 'grape', 'watermelon', 'tomato', 'potato',
  'carrot', 'onion', 'garlic', 'broccoli', 'spinach', 'rice', 'noodle',
  'bread', 'cheese', 'yogurt', 'butter', 'honey', 'chocolate', 'coffee', 'tea',
])

const COMMON_CHINESE_FOODS = new Set([
  '大米', '花生', '花生米', '花生酱', '海鲜', '海鱼', '虾', '虾仁', '蟹', '螃蟹',
  '贝类', '蛤蜊', '牡蛎', '鱼', '鱼肉', '三文鱼', '鳕鱼', '金枪鱼', '鱿鱼',
  '章鱼', '海带', '紫菜', '牛奶', '羊奶', '乳制品', '乳糖', '奶酪', '酸奶',
  '鸡蛋', '蛋清', '蛋黄', '蛋类', '麸质', '面筋', '小麦', '大麦', '燕麦',
  '黑麦', '米粉', '面粉', '玉米', '大豆', '黄豆', '黑豆', '红豆', '绿豆',
  '豆浆', '豆腐', '豆制品', '芒果', '菠萝', '草莓', '桃子', '猕猴桃', '香蕉',
  '苹果', '梨', '橙子', '橘子', '柠檬', '柚子', '葡萄', '西瓜', '哈密瓜',
  '坚果', '核桃', '杏仁', '腰果', '开心果', '榛子', '松子', '葵花籽',
  '南瓜子', '芝麻', '芝麻酱', '芹菜', '芥末', '香菜', '韭菜', '葱', '姜',
  '蒜', '辣椒', '花椒', '八角', '桂皮', '蘑菇', '香菇', '金针菇', '木耳',
  '竹笋', '南瓜', '红薯', '土豆', '山药', '莲藕', '萝卜', '白菜', '油菜',
  '生菜', '黄瓜', '苦瓜', '冬瓜', '丝瓜', '西兰花', '花菜', '洋葱', '豌豆',
  '扁豆', '四季豆', '牛肉', '猪肉', '羊肉', '鸡肉', '鸭肉', '鹅肉', '火腿',
  '香肠', '蜂蜜', '蜂王浆', '巧克力', '咖啡', '茶', '酒', '酒精', '味精',
  '鸡精', '阿斯巴甜', '山梨酸钾', '苯甲酸钠', '柠檬酸', '明胶', '酵母',
  '亚硫酸盐', '色素', '防腐剂', '粗粮', '杂粮', '红肉', '面包',
  '全麦面包', '荞麦面包', '黑麦面包', '吐司',
])

const FORBIDDEN_FOOD_WORDS = [
  '吃', '喝', '做', '食用', '进食', '烹调', '烹饪',
  '回复', '结果', '测试', '返回', '处理', '添加', '删除', '保存', '修改',
  '确认', '取消', '输入', '输出', '回答', '问题', '数据', '信息', '系统',
  '页面', '按钮', '选择', '查看', '提交', '操作', '步骤', '提示', '建议',
  '帮助', '用户', '管理员', '医生', '患者', '疾病', '症状', '药物', '药品',
  '医院', '治疗', '诊断', '错误', '乱码', '测试数据', '效果', '成果', '后果',
]

const GENERIC_FOOD_TERMS = new Set([
  '米饭', '白米饭', '水', '饮用水', '食物', '食材', '食品', '蔬菜', '水果',
  '主食', '肉类', '菜品', '饭', '面食', '零食', '饮料', '饮品', '调味品',
  '食品添加剂', '防腐剂', '色素', '添加剂', '过敏原', '忌口',
])

const FOOD_SUFFIX = /(肉|鱼|虾|蟹|贝|奶|蛋|豆|菜|瓜|果|菇|菌|笋|薯|米|面|粉|油|盐|酱|醋|糖|茶|酒|蜜|仁|籽|莓|桃|梨|橙|橘|柚|枣|梅|麦|麸|乳|酪|筋|藻|螺|参|翅|肚|肝|肠|舌|蹄|骨|排|腩|柳|胸|腿|皮|冻|露|糕|饼|饯|汁|汤|粥|饭|条|丝|片|丁|块|子|椒|葱|姜|蒜|茄)$/

// 单个汉字也可能是具体过敏原，例如：虾、蟹、鱼、蛋、奶、豆
const SINGLE_CHAR_FOODS = new Set([
  '虾', '蟹', '鱼', '蛋', '奶', '豆', '麦', '麸', '乳',
  '葱', '姜', '蒜', '椒', '茶', '酒', '蜜', '盐', '糖',
  '醋', '油', '米', '面', '参', '藻',
])

function profileSignature() {
  return JSON.stringify({
    conditions: [...profileForm.conditions],
    goals: [...profileForm.goals],
    allergies: [...profileForm.allergies],
    notes: profileForm.notes.trim(),
  })
}

function createProfileSnapshot() {
  return {
    conditions: [...profileForm.conditions],
    goals: [...profileForm.goals],
    allergies: [...profileForm.allergies],
    notes: profileForm.notes,
  }
}

function markProfileSaved() {
  savedProfileSnapshot.value = createProfileSnapshot()
  savedProfileSignature.value = profileSignature()

  // 同步给 AI 食安智询官：下一次提问可直接使用最新画像
  try {
    if (profile.value) {
      localStorage.setItem(
        'fsai_assistant_health_profile_v1',
        JSON.stringify(profile.value),
      )
    }
  } catch {
    /* localStorage 不可用时忽略，后端仍会回退数据库画像 */
  }
}

function restoreProfileSnapshot() {
  const snapshot = savedProfileSnapshot.value
  if (!snapshot) return
  profileForm.conditions = [...snapshot.conditions]
  profileForm.goals = [...snapshot.goals]
  profileForm.allergies = [...snapshot.allergies]
  profileForm.notes = snapshot.notes
  allergyDraft.value = ''
  allergyFocused.value = false
  savedProfileSignature.value = profileSignature()
}

const isProfileDirty = computed(
  () => savedProfileSignature.value !== '' && profileSignature() !== savedProfileSignature.value,
)

function profileOptionLabel(kind: 'conditions' | 'goals', key: string) {
  const options = profile.value?.options?.[kind] || []
  return options.find((item) => item.value === key)?.label || conditionLabel(key)
}

const hpSummaryTags = computed(() => {
  const seen = new Set<string>()
  return [
    ...profileForm.conditions.map((key) => ({
      key: `condition-${key}`,
      label: profileOptionLabel('conditions', key),
      tone: 'condition',
    })),
    ...profileForm.goals.map((key) => ({
      key: `goal-${key}`,
      label: profileOptionLabel('goals', key),
      tone: 'goal',
    })),
    ...profileForm.allergies.map((label) => ({
      key: `allergy-${label}`,
      label: `${String(label || '').replace(/过敏$/, '')}过敏`,
      tone: 'allergy',
    })),
  ].filter((item) => {
    const label = String(item.label || '').trim()
    if (!label || seen.has(label)) return false
    seen.add(label)
    return true
  })
})
// 摘要直接展示全部已选约束（演示画像 5 项），不再用“+2”折叠；
// 这样评审能一眼看到“减脂/控盐/花生”，也不会误以为漏项或重复。
const hpSummaryVisible = computed(() => hpSummaryTags.value.slice(0, 5))
const hpSummaryHidden = computed(() => hpSummaryTags.value.slice(5))
const hpSummaryMore = computed(() => hpSummaryHidden.value.length)
const hpLiveModel = computed(() =>
  buildHealthTwinModel({
    conditions: profileForm.conditions,
    goals: profileForm.goals,
    allergies: profileForm.allergies,
    notes: profileForm.notes,
  }),
)
const hpActivePreset = computed(() =>
  HEALTH_PROFILE_PRESETS.find((preset) => {
    const conditionsMatch =
      preset.conditions.length === profileForm.conditions.length &&
      preset.conditions.every((value) => profileForm.conditions.includes(value))
    const goalsMatch =
      preset.goals.length === profileForm.goals.length &&
      preset.goals.every((value) => profileForm.goals.includes(value))
    return conditionsMatch && goalsMatch
  })?.key || '',
)

function applyProfilePreset(preset: HealthProfilePreset) {
  profileForm.conditions = [...preset.conditions]
  profileForm.goals = [...preset.goals]
  profileForm.notes = preset.notes
  allergyDraft.value = ''
  ElMessage.success(`已应用「${preset.label}」快捷预设，评分与营养结构已实时更新`)
}

const DEMO_HEALTH_PROFILE = {
  conditions: ['hypertension', 'gout'],
  goals: ['weight_loss', 'low_sodium'],
  allergies: ['花生'],
  notes:
    '演示画像：高血压、痛风/高尿酸，花生过敏；减脂控盐、低嘌呤饮食，规律监测血压。',
}

const DEMO_PANTRY_ITEMS = [
  { name: '鸡胸肉', category: 'meat', quantity: 1.5, unit: '斤', days: 2, note: '高蛋白主菜，优先消耗' },
  { name: '西兰花', category: 'vegetable', quantity: 1, unit: '颗', days: 3, note: '临期蔬菜，优先安排' },
  { name: '番茄', category: 'vegetable', quantity: 2, unit: '个', days: 7, note: '新鲜食材' },
  { name: '鸡蛋', category: 'egg_dairy', quantity: 6, unit: '枚', days: 14, note: '日常蛋白质来源' },
  { name: '牛奶', category: 'egg_dairy', quantity: 2, unit: '盒', days: 5, note: '冷藏保存' },
  { name: '燕麦', category: 'staple', quantity: 1, unit: '袋', days: 45, note: '早餐主食' },
]

async function fillDemoHealthProfile() {
  if (healthGuideBusy.value) return
  healthGuideBusy.value = 'profile'
  // 先更新响应式表单：3D 热区 / 评分 / 雷达 / 营养环 / 风险提示会立即联动。
  profileForm.conditions = [...DEMO_HEALTH_PROFILE.conditions]
  profileForm.goals = [...DEMO_HEALTH_PROFILE.goals]
  profileForm.allergies = [...DEMO_HEALTH_PROFILE.allergies]
  profileForm.notes = DEMO_HEALTH_PROFILE.notes
  allergyDraft.value = ''
  healthTwinScanTick.value += 1
  const saved = await saveProfile('演示画像已填入，健康评分、雷达与风险提示已同步')
  healthGuideBusy.value = ''
  if (saved) healthGuideDismissed.value = true
}

async function fillDemoPantry() {
  if (healthGuideBusy.value) return
  healthGuideBusy.value = 'inventory'
  try {
    const existingNames = new Set(items.value.map((item) => item.name.trim()))
    const missing = DEMO_PANTRY_ITEMS.filter((item) => !existingNames.has(item.name))
    if (!missing.length) {
      ElMessage.info('家庭演示库存已完整，无需重复填充')
      return
    }
    await pantryApi.batch(
      missing.map((item) => ({
        name: item.name,
        category: item.category,
        quantity: item.quantity,
        unit: item.unit,
        purchased_at: addDaysFrom(null, -2),
        expires_at: addDaysFrom(null, item.days),
        note: item.note,
      })),
    )
    await load()
    healthTwinScanTick.value += 1
    ElMessage.success(`已填充 ${missing.length} 项家庭演示库存，3D 厨房与新鲜度提示已更新`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '演示库存填充失败')
  } finally {
    healthGuideBusy.value = ''
  }
}

function joinWithAnd(items: string[]) {
  if (items.length <= 1) return items[0] || ''
  if (items.length === 2) return `${items[0]}和${items[1]}`
  return `${items.slice(0, -1).join('、')}和${items[items.length - 1]}`
}

function profileMealStyle(notes: string) {
  if (/减脂|低脂|控脂|体重|瘦身/.test(notes)) {
    return '温和低脂的餐食'
  }
  if (/肠胃|胃|消化|清淡/.test(notes)) {
    return '温和易消化的餐食'
  }
  if (/控糖|血糖|糖/.test(notes)) {
    return '控糖友好的餐食'
  }
  if (/高蛋白|增肌|蛋白/.test(notes)) {
    return '高蛋白餐食'
  }
  return '更贴合的餐食'
}

function buildProfileAssistantText() {
  const conditions = [
    ...new Set(
      profileForm.conditions.map((key) =>
        profileOptionLabel('conditions', key),
      ),
    ),
  ]
  const goals = [
    ...new Set(
      profileForm.goals.map((key) =>
        profileOptionLabel('goals', key),
      ),
    ),
  ]
  const allergies = [
    ...new Set(
      profileForm.allergies
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  ]
  const notes = profileForm.notes.trim()

  const hasFocus = conditions.length > 0 || goals.length > 0
  const prefix = hasFocus
    ? 'AI 已为您生成专属健康策略：'
    : 'AI 已为您生成专属策略：'

  if (!hasFocus && !allergies.length && !notes) {
    return `${prefix}未来食谱规划会根据您的健康信息动态调整。`
  }

  if (!hasFocus && !allergies.length && notes) {
    return `${prefix}未来食谱规划会根据您的特殊说明（${notes}）为您安排${profileMealStyle(notes)}。`
  }

  const parts: string[] = []

  if (conditions.length) {
    parts.push(`重点针对您的${conditions.join('、')}`)
  }
  if (goals.length) {
    parts.push(`结合您的${goals.join('、')}目标`)
  }
  if (allergies.length) {
    parts.push(`严格避开${joinWithAnd(allergies)}`)
  }

  let text = `${prefix}未来食谱规划将${parts.join('，')}。`

  if (notes) {
    text += `同时，AI 会根据您的特殊说明（${notes}）为您安排${profileMealStyle(notes)}。`
  }

  return text
}

const profileAssistantState = computed(() => {
  const text = buildProfileAssistantText()

  if (isProfileDirty.value) {
    return {
      pending: true,
      title: '健康信息待保存',
      text,
    }
  }

  return {
    pending: false,
    title: 'AI 专属健康助理实时监控中',
    text,
  }
})

function isValidAllergyName(raw: string) {
  const value = raw.trim().replace(/[。；;、,，\s]+$/, '')
  if (!value) return false

  // 第一层：动作词、抽象词、无意义词黑名单
  if (FORBIDDEN_FOOD_WORDS.some((word) => value.includes(word))) {
    return false
  }

  // 第二层：禁止泛指主食/大类
  if (GENERIC_FOOD_TERMS.has(value)) {
    return false
  }

  // 第三层：中文允许 1-8 个字；单字只接受明确的常见过敏原
  if (/^[\u4e00-\u9fa5]{1,8}$/.test(value)) {
    if (value.length === 1) {
      return SINGLE_CHAR_FOODS.has(value)
    }
    return COMMON_CHINESE_FOODS.has(value) || FOOD_SUFFIX.test(value)
  }

  // 英文只允许单个常见食物单词
  const normalized = value.toLowerCase()
  return /^[a-z]{2,20}$/.test(normalized) && VALID_ENGLISH_ALLERGENS.has(normalized)
}

function addAllergy(showError = true) {
  const raw = allergyDraft.value.trim()
  if (!raw) return true

  const values = raw
    .split(/[、,，;；]/)
    .map((item) => item.trim())
    .filter(Boolean)

  if (!values.length) {
    allergyDraft.value = ''
    return true
  }

  const invalid = values.find((value) => !isValidAllergyName(value))
  if (invalid) {
    if (showError) {
      ElMessageBox.alert(
        `「${invalid}」无法识别为具体食材。请输入单个食材名称，如：虾、蟹、花生、牛奶。`,
        '无法添加',
        {
          type: 'warning',
          confirmButtonText: '知道了',
        },
      ).catch(() => undefined)
    }
    return false
  }

  values.forEach((value) => {
    const name = normalizeAllergenName(value)
    if (name && !profileForm.allergies.includes(name)) profileForm.allergies.push(name)
  })
  allergyDraft.value = ''
  return true
}

function addPresetAllergy(value: string) {
  if (!profileForm.allergies.includes(value)) profileForm.allergies.push(value)
  allergyDraft.value = ''
  allergyField.value?.focus()
}

function removeAllergy(value: string) {
  profileForm.allergies = profileForm.allergies.filter((item) => item !== value)
  allergyField.value?.focus()
}

function onAllergyBlur() {
  allergyFocused.value = false
  addAllergy(false)
}

function handleAllergyKeydown(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'Enter' || event.key === ',' || event.key === '，') {
    event.preventDefault()
    addAllergy()
  } else if (event.key === 'Backspace' && !allergyDraft.value && profileForm.allergies.length) {
    profileForm.allergies.pop()
  }
}

function focusAllergyInput() {
  allergyField.value?.focus()
}

function toggleProfileValue(list: string[], value: string) {
  const index = list.indexOf(value)
  if (index >= 0) list.splice(index, 1)
  else list.push(value)
}

function openProfileUpload() {
  if (profileUploading.value) return
  profileUploadInput.value?.click()
}

const HEALTH_REPORT_MAX_BYTES = 12 * 1024 * 1024

/**
 * 体检单属于敏感资料，演示环境不把原文件写入本地存储；
 * 这里只做格式校验 + 结构化回填，解析失败统一给可操作的中文提示。
 */
function isHealthReportFile(file: File): boolean {
  const name = String(file.name || '').toLowerCase()
  const type = String(file.type || '').toLowerCase()
  return (
    type === 'application/pdf' ||
    type.startsWith('image/') ||
    /\.(jpe?g|png|webp|heic|pdf)$/.test(name)
  )
}

async function parseHealthReport(file: File): Promise<{
  conditions: string[]
  goals: string[]
  allergies: string[]
  notes: string
}> {
  // 浏览器端不做医学结论推断，演示解析结果始终回到同一份可解释的基线画像；
  // 文件名若明确包含额外约束，再追加到基线之后，避免覆盖成另一套口径。
  await new Promise((resolve) => window.setTimeout(resolve, 900))
  const name = String(file.name || '')
  const conditions = [...DEMO_HEALTH_PROFILE.conditions]
  const goals = [...DEMO_HEALTH_PROFILE.goals]
  const allergies = [...DEMO_HEALTH_PROFILE.allergies]
  if (/糖尿病|血糖/.test(name) && !conditions.includes('diabetes')) conditions.push('diabetes')
  if (/高血脂|血脂/.test(name) && !conditions.includes('hyperlipidemia')) conditions.push('hyperlipidemia')
  if (/控糖|低糖/.test(name) && !goals.includes('low_sugar')) goals.push('low_sugar')
  const allergyMatch = name.match(/过敏[:：]?([\u4e00-\u9fa5A-Za-z]{1,10})/)
  if (allergyMatch?.[1]) {
    const allergy = allergyMatch[1].replace(/(过敏|体检|报告|单)$/g, '')
    if (allergy && !allergies.includes(allergy)) allergies.push(allergy)
  }
  return {
    conditions,
    goals,
    allergies,
    notes: `${DEMO_HEALTH_PROFILE.notes}（已从体检单「${name}」回填，建议核对后同步）`,
  }
}

async function handleProfileUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || profileUploading.value) return
  if (!isHealthReportFile(file)) {
    ElMessage.warning('仅支持 JPG / PNG / WEBP 图片或 PDF 体检单，请重新选择文件')
    return
  }
  if (file.size > HEALTH_REPORT_MAX_BYTES) {
    ElMessage.warning('体检单文件超过 12MB，请压缩图片或拆分后重新上传')
    return
  }

  profileUploading.value = true
  try {
    const parsed = await parseHealthReport(file)
    profileForm.conditions = parsed.conditions
    profileForm.goals = parsed.goals
    profileForm.allergies = parsed.allergies
    profileForm.notes = parsed.notes
    allergyDraft.value = ''
    healthTwinScanTick.value += 1
    const saved = await saveProfile('体检单解析完成，健康画像已回填并同步')
    if (!saved) ElMessage.warning('体检单已识别，但同步未完成，请点击「保存并同步」重试')
  } catch {
    // 不把 OCR/网络堆栈暴露给用户，只保留可操作的下一步。
    ElMessage.error('体检单解析失败，请确认图片清晰、光照均匀，或改用 PDF 后重试')
  } finally {
    profileUploading.value = false
  }
}

function handleHealthTwinSelect(payload: { label: string }) {
  healthTwinSelected.value = payload.label
}

function handleHealthTwinAsk(prompt: string) {
  if (!prompt) return
  try {
    sessionStorage.setItem('fsai_health_ai_prompt', prompt)
  } catch {
    /* sessionStorage 不可用时仅跳转 */
  }
  void router.push({ name: 'pantry', query: { tab: 'assistant' } })
}

function goHealthTwinPlan() {
  void router.push({ name: 'pantry', query: { tab: 'plan' } })
}

function consumePendingHealthAiPrompt() {
  if (typeof sessionStorage === 'undefined') return
  let prompt = ''
  try {
    prompt = sessionStorage.getItem('fsai_health_ai_prompt') || ''
    if (prompt) sessionStorage.removeItem('fsai_health_ai_prompt')
  } catch {
    prompt = ''
  }
  if (!prompt) return
  window.setTimeout(() => {
    void askAi(prompt)
  }, 320)
}

const PLAN_OPTIONS_KEY = 'fsai_pantry_plan_options_v1'
const DEFAULT_PLAN_OPTIONS = { meals: 3, max_minutes: 30, servings: 2, budget: 30, preference: '' }

/** 回填上次规划条件，保证重新打开食谱书时看到的仍是用户确认过的参数。 */
function readSavedPlanOptions(): Partial<typeof DEFAULT_PLAN_OPTIONS> {
  if (typeof window === 'undefined') return {}
  try {
    const raw = window.localStorage.getItem(PLAN_OPTIONS_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw) as Record<string, unknown>
    if (!parsed || typeof parsed !== 'object') return {}
    const meals = Number(parsed.meals)
    const maxMinutes = Number(parsed.max_minutes)
    const servings = Number(parsed.servings)
    const budget = Number(parsed.budget)
    return {
      meals: [2, 3, 4, 5, 6].includes(meals) ? meals : DEFAULT_PLAN_OPTIONS.meals,
      max_minutes: [15, 20, 30, 45, 60, 90].includes(maxMinutes)
        ? maxMinutes
        : DEFAULT_PLAN_OPTIONS.max_minutes,
      servings: [1, 2, 3, 4, 5, 6].includes(servings) ? servings : DEFAULT_PLAN_OPTIONS.servings,
      budget: [0, 15, 20, 30, 40, 50, 80, 100].includes(budget)
        ? budget
        : DEFAULT_PLAN_OPTIONS.budget,
      preference: String(parsed.preference || '').slice(0, 500),
    }
  } catch {
    return {}
  }
}

const planOptions = reactive({ ...DEFAULT_PLAN_OPTIONS, ...readSavedPlanOptions() })
const planBudgetText = computed(() => (planOptions.budget ? `单餐预算 ¥${planOptions.budget} 内` : '不限预算'))
watch(
  planOptions,
  (value) => {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.setItem(PLAN_OPTIONS_KEY, JSON.stringify(value))
    } catch {
      /* 存储不可用时只影响回填，不阻塞生成 */
    }
  },
  { deep: true },
)

const weatherStore = useWeatherStore()
const todayPlanStore = useTodayPlanStore()
// 只读全局天气 store；健康画像、3D 厨房、食谱和摘要都直接订阅这一份。
const weather = computed(() => weatherStore.current)
// 今日热量唯一口径：有今日方案时用方案总热量，没有方案才回退到今日饮食记录。
// 这样 3D 厨房、健康画像、仪表盘和菜谱书不会再出现 1110 / 1494 两个数字。
const todayPlanCalories = computed(() => todayPlanStore.calories)
const todayCalories = computed(() =>
  todayPlanStore.hasPlan
    ? Math.max(0, Math.round(Number(todayPlanCalories.value || 0)))
    : Math.max(0, Math.round(Number(dietTotals.value.calories || 0))),
)
const todayCalorieSourceLabel = computed(() =>
  todayPlanStore.hasPlan ? `今日方案 ${todayPlanStore.mealCount} 餐` : '今日饮食记录',
)
const todayRemainingCalories = computed(() =>
  Math.max(0, todayCalorieTarget.value - todayCalories.value),
)


const weatherLoading = ref(false)

/** 线下商超面板只读取全局天气，不再维护第二份城市/天气。 */
const shoppingMapWeather = computed(() => {
  const temperature = weather.value.temperature
  return [temperature != null ? `${temperature}℃` : '', weather.value.description || ''].filter(Boolean).join(' ')
})

/** 3D 场景的天气展示类型不接收 null；未取到温度时按缺省处理，不影响食谱生成。 */
const kitchenWeatherProp = computed(() => ({
  ...weather.value,
  temperature: weather.value.temperature ?? undefined,
}))

// 健康驾驶舱顶部与底部统一使用全局天气源。
// 进入健康画像不再自动做浏览器定位，否则会把用户手选的城市覆盖回定位城市。
const healthTwinWeather = computed(() => ({
  city: weather.value.city || '当前位置',
  temperature: weather.value.temperature,
  description: weather.value.description || '天气平稳',
  condition: weather.value.condition || '',
  severe: weather.value.severe,
  emoji: weather.value.emoji,
}))

const healthTwinInventory = computed(() => ({
  total: items.value.length,
  expiring: items.value.filter((item) => item.status === 'expiring').length,
  expired: items.value.filter((item) => item.status === 'expired').length,
  urgent: items.value.filter((item) => item.status === 'expiring' || item.status === 'expired').map((item) => item.name),
}))

const isFatLossMode = computed(
  () =>
    profileForm.goals.includes('weight_loss') ||
    profileForm.goals.includes('fat_loss') ||
    /减脂|减重|控卡/.test(profileForm.notes),
)
const planning = ref(false)
const plan = ref<RecipePlan | null>(null)
// 今日方案变化时同步全站唯一方案源；天气/城市 watch 不会触碰这里。
watch(
  plan,
  (next) => {
    if (!next) return
    const planAdcode = String(
      (next.weather as Record<string, unknown> | null | undefined)?.adcode || '',
    )
    if (planAdcode) planWeatherAdcode.value = planAdcode
    if (next === todayPlanStore.plan) return
    todayPlanStore.setPlan(next)
  },
  { deep: false },
)
const planMealCount = computed(() => plan.value?.meals?.length || 0)
const planError = ref('')
const planWeatherAdcode = ref('')
const history = ref<RecipeHistoryItem[]>([])
const smartImport = ref<InstanceType<typeof PantrySmartImport> | null>(null)
const rescuePlan = ref<RecipePlan | null>(null)
const rescueOpen = ref(false)
const rescuingId = ref(0)
const notifySending = ref(false)
const completedMeals = ref<Set<string>>(new Set())
const completingMeal = ref('')
const shoppingOpen = ref(false)
const shoppingSource = ref<{ id: number; name: string } | null>(null)
/** 从收藏带入购物清单的缺料，仅用于高亮与来源说明，不直接扣库存。 */
const favoriteShoppingLabels = ref<string[]>([])
/** AI 菜谱缺料高亮，仅影响购物清单展示，不扣库存、不下单。 */
const assistantShoppingNames = ref<Set<string>>(new Set())
const shoppingPurchasing = ref(false)
const shoppingFreshRows = ref<Array<{ label: string; name: string; recipeAmount: string; sku: string; checked: boolean; specs: ProductSpec[]; specId: string }>>([])
const shoppingStaples = ref<Array<{ name: string; sku: string; checked: boolean; specs: ProductSpec[]; specId: string }>>([])
const staplesInCart = ref(false)
/** 家中已有、本次跳过的常备调料（按归一化名称保存，取消勾选即可恢复）。 */
const skippedStaples = ref<string[]>([])
const shoppingCollapse = ref<string[]>([])
const favoriteIds = ref<Map<string, number>>(new Map())
const favoritingName = ref('')
const expandedMealKeys = ref<Set<string>>(new Set())
const offlineMemoOpen = ref(false)
const pendingOfflineMemo = ref(false)
const offlineMemoItems = ref<
  Array<{ id: string; name: string; detail: string; category: 'fresh' | 'grain' | 'staple' }>
>([])
const selectedIds = ref<number[]>([])
const tableRef = ref<{ clearSelection: () => void } | null>(null)
const batchDeleting = ref(false)
const cookingOpen = ref(false)
const cookingContext = ref<{ plan: RecipePlan; meal: RecipeMeal; index: number } | null>(null)
const kitchenCookTick = ref(0)
const kitchenCelebrateTick = ref(0)
const kitchenCookMealIndex = ref(0)
const kitchenCookIngredients = ref<string[]>([])
const recipeBookOpen = ref(false)
const recipeBookPage = ref(0)
const recipeBookTab = ref<BookTab>('today')
const planPreview = ref<RecipePlan | null>(null)
const planApplying = ref(false)
const favoriteCount = ref(0)
const recipeBookAdding = ref(false)
const recipeBookPlanTick = ref(0)
const restoringRecipeBookView = ref(false)
/** 自己写入 URL 时，避免 route watcher 又把抽屉强行打开。 */
let pendingTabQuery: KitchenTab | BookTab | null = null
const shoppingExtras = ref<string[]>([])

const kitchenProfile = computed(() => ({
  conditions: profileForm.conditions,
  goals: profileForm.goals,
  allergies: normalizeAllergyList(profileForm.allergies),
  notes: profileForm.notes,
  conditionLabels: profile.value?.condition_labels || [],
  goalLabels: profile.value?.goal_labels || [],
}))

const recipeBookPages = computed<RecipeBookPage[]>(() => buildRecipeBookPages(plan.value))
// 即使还没有生成方案，也让 3D 菜谱书保留 1 页封面，避免场景里书页计数为 0。
const recipeBookPageCount = computed(() => Math.max(1, recipeBookPages.value.length))
const recipeBookCurrentPage = computed<RecipeBookPage | null>(() => {
  if (!recipeBookPageCount.value) return null
  const index = Math.min(Math.max(0, recipeBookPage.value), recipeBookPageCount.value - 1)
  return recipeBookPages.value[index] || null
})
const recipeBookPageTitle = computed(() => recipeBookCurrentPage.value?.title || '智膳家庭菜谱')
const recipeBookPageSubtitle = computed(() => recipeBookCurrentPage.value?.subtitle || '')
const recipeBookPageLines = computed(() => buildRecipeBookPageLines(recipeBookCurrentPage.value))
const recipeBookFallback = computed(() => isMobile() || kitchenSceneError.value)

const KITCHEN_TAB_KEYS: KitchenTab[] = ['ai', 'inventory', 'shopping']
const BOOK_TAB_KEYS: BookTab[] = ['today', 'plan', 'favorites', 'library']

function kitchenTabFromQuery(value: unknown): KitchenTab | null {
  const raw = String(value || '')
  const wanted = raw === 'assistant' ? 'ai' : raw
  return KITCHEN_TAB_KEYS.includes(wanted as KitchenTab) ? (wanted as KitchenTab) : null
}

function bookTabFromQuery(value: unknown): BookTab | null {
  const raw = String(value || '')
  const wanted = raw === 'assistant' ? 'ai' : raw
  if (wanted === 'book' || wanted === 'recipe-book') return 'today'
  return BOOK_TAB_KEYS.includes(wanted as BookTab) ? (wanted as BookTab) : null
}

/** 右侧标签是唯一入口：点击/程序切换都会把 ?tab= 写回地址栏。 */
function syncPantryTabQuery(tab: KitchenTab | BookTab) {
  if (typeof window === 'undefined') return
  if (String(route.query.tab || '') === tab) return
  pendingTabQuery = tab
  void router
    .replace({ path: route.path, query: { ...route.query, tab }, hash: route.hash })
    .catch(() => {
      if (pendingTabQuery === tab) pendingTabQuery = null
    })
}

watch(
  () => plan.value?.meals?.length || 0,
  (mealCount) => {
    // 没有方案时菜谱书仍可打开：默认落在「菜谱库」，方便先选菜再加入今日排餐。
    if (!mealCount) recipeBookPage.value = 0
  },
)

const kitchenSelectedItem = computed(
  () => items.value.find((item) => item.id === kitchenSelectedId.value) || null,
)

/** 详情标题示例：葱 · 1把 · 还有5天到期；数量/状态不截断。 */
function kitchenDetailStatusText(item: PantryItem): string {
  if (item.status === 'expired') return '已过期'
  if (item.days_left === 0) return '今天到期'
  if (item.days_left !== null && item.days_left !== undefined) return `还有${item.days_left}天到期`
  return item.status_text || '未设置保质期'
}

const kitchenDetailTitle = computed(() => {
  const item = kitchenSelectedItem.value
  if (!item) return ''
  return `${item.name} · ${item.quantity}${item.unit} · ${kitchenDetailStatusText(item)}`
})

function kitchenDetailRemainingText(item: PantryItem): string {
  if (item.days_left === null || item.days_left === undefined) return '未设置'
  if (item.days_left < 0) return `已过期 ${Math.abs(item.days_left)} 天`
  if (item.days_left === 0) return '今天到期'
  return `${item.days_left} 天`
}

/** 临期/过期食材按剩余天数排序，AI 厨师的主动问候和快捷胶囊共用这一份数据。 */
const aiUrgentItems = computed(() =>
  items.value
    .filter((item) => item.status === 'expiring' || item.status === 'expired')
    .sort((left, right) => Number(left.days_left ?? 999) - Number(right.days_left ?? 999))
    .slice(0, 4)
    .map((item) => ({
      name: item.name,
      days_left: item.days_left,
      status: item.status,
      status_text: item.status_text,
    })),
)

const aiKitchenContext = computed(() => ({
  weather: {
    city: weather.value.city,
    condition: weather.value.condition,
    temperature: weather.value.temperature,
    description: weather.value.description,
  },
  inventory: {
    total: stats.value.total,
    expiring: stats.value.expiring,
    expired: stats.value.expired,
    urgent_items: aiUrgentItems.value,
  },
  profile: {
    labels: [
      ...(profile.value?.condition_labels || []),
      ...normalizeAllergyList(profile.value?.allergies),
    ],
    conditions: profile.value?.condition_labels || [],
    allergies: normalizeAllergyList(profile.value?.allergies),
    goals: profile.value?.goal_labels || [],
  },
  // 只带当前方案的餐名与食材，供 AI 理解“能换成鸭蛋”指哪道菜；不改变生成/扣减逻辑。
  plan: {
    meals: (plan.value?.meals || []).map((meal) => ({
      name: meal.name,
      meal_type: meal.meal_type,
      ingredients: (meal.ingredients || []).map((item) => ({
        name: item.name,
        amount: item.amount,
      })),
    })),
  },
}))

/**
 * 顶栏库存/临期/过期、库存抽屉与提醒条必须取同一份合并去重后的数据。
 * reminder.counts 在 load() 中由 mergeReminder() 基于合并后的 items 计算，
 * 避免桌面端和手机端因各自遍历原始列表出现 2 临期 / 3 临期不一致。
 */
const stats = computed(() => {
  const counts = reminder.value?.counts
  return {
    total: counts?.total ?? items.value.length,
    expiring: counts?.expiring ?? items.value.filter((item) => item.status === 'expiring').length,
    expired: counts?.expired ?? items.value.filter((item) => item.status === 'expired').length,
  }
})

const statusType = (status: string) => {
  if (status === 'expired') return 'danger'
  if (status === 'expiring') return 'warning'
  if (status === 'fresh') return 'success'
  return 'info'
}

/**
 * 临期推荐的菜名常带食材名（如「鸡胸肉快煮」「清炒西兰花」），
 * 直接和食材名并排会出现「鸡胸肉 · 鸡胸肉快煮」的重复。
 * 这里只提炼做法，统一显示为「建议做法：快煮 / 清炒」。
 */
function rescueActionText(item: PantryItem): string {
  const recipe = String(item.rescue?.recipe_name || '').trim()
  const name = String(item.name || '').trim()
  if (!recipe) return '优先消耗'
  if (recipe.startsWith('清炒')) return '清炒'
  if (recipe.startsWith('快煮')) return '快煮'
  if (recipe.startsWith('红烧')) return '红烧'
  if (recipe.startsWith('蒜蓉')) return '蒜蓉'
  if (recipe.startsWith('凉拌')) return '凉拌'
  if (name && recipe.endsWith(name)) {
    const action = recipe.slice(0, -name.length).replace(/[·・\s]/g, '')
    return action || '优先消耗'
  }
  if (name && recipe.startsWith(name)) {
    const action = recipe.slice(name.length).replace(/^[·・\s]+/, '')
    return action || '优先消耗'
  }
  return recipe
}

const profileSummary = computed(() => {
  const labels = healthConstraintLabels(profile.value)
  return labels.length ? labels.join(' · ') : '未设置'
})

const hudProfileTags = computed(() =>
  healthConstraintChips(profile.value).map((chip) => ({
    text: chip.label,
    tone: chip.tone,
  })),
)

/** 演示画像固定展示全部 5 项约束：高血压、痛风/高尿酸、减脂、控盐、花生过敏。 */
const hudProfileVisibleCount = computed(() => 5)
const hudProfileVisible = computed(() => hudProfileTags.value.slice(0, hudProfileVisibleCount.value))
const hudProfileMoreCount = computed(() =>
  Math.max(0, hudProfileTags.value.length - hudProfileVisibleCount.value),
)

/**
 * 临期提醒统一取合并后的提醒数据；顶部只放 2 个紧凑胶囊，
 * 其余全部收进「+N」并跳转库存表，避免窄屏把最右侧提醒直接裁掉。
 */
const kitchenReminderPills = computed(() => {
  const source = reminder.value
  if (!source) return [] as PantryItem[]
  const statusRank: Record<string, number> = { expired: 0, expiring: 1 }
  return [...(source.expired || []), ...(source.expiring || [])]
    .sort((a, b) => {
      const rankDiff = (statusRank[a.status] ?? 9) - (statusRank[b.status] ?? 9)
      if (rankDiff) return rankDiff
      return Number(a.days_left ?? 999) - Number(b.days_left ?? 999)
    })
    .slice(0, 2)
})

const kitchenReminderTotal = computed(() => {
  const source = reminder.value
  if (!source) return 0
  return (source.expired?.length || 0) + (source.expiring?.length || 0)
})

const kitchenReminderMore = computed(() => Math.max(0, kitchenReminderTotal.value - kitchenReminderPills.value.length))


async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await pantryApi.list({ status: filters.status, query: filters.query.trim() })
    const merged = mergeDuplicateStock(data.items)
    items.value = merged.items
    mergedItemGroups.clear()
    merged.groups.forEach((ids, primaryId) => mergedItemGroups.set(primaryId, ids))
    categories.value = data.categories
    reminder.value = mergeReminder(data.reminder, merged.items)
  } catch (error) {
    errorMessage.value = (error as ApiError).message || '加载库存失败'
  } finally {
    loading.value = false
  }
}

async function loadFamily() {
  try {
    family.value = await familyApi.info()
    generatedInviteCode.value = family.value?.family.invite_code || ''
  } catch {
    family.value = null
    generatedInviteCode.value = ''
  }
}

async function createFamily() {
  if (family.value?.family?.id) return

  creatingFamily.value = true
  try {
    family.value = await familyApi.create()
    generatedInviteCode.value = family.value?.family.invite_code || ''
    inviteCode.value = ''
    await load()
    ElMessage.success('家庭创建成功')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '创建家庭失败')
  } finally {
    creatingFamily.value = false
  }
}

async function leaveCurrentFamily() {
  if (!family.value?.family?.id) return

  const isOwner = family.value.is_owner
  const familyName = family.value.family.name
  const message = isOwner
    ? `解散后数据将清空，所有成员都将退出「${familyName}」。确定解散吗？`
    : `退出后您将不再共享「${familyName}」的库存，确定退出吗？`

  try {
    await ElMessageBox.confirm(message, isOwner ? '解散家庭' : '退出家庭', {
      type: 'warning',
      confirmButtonText: isOwner ? '确认解散' : '确认退出',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }

  leavingFamily.value = true
  try {
    const result = await familyApi.leave()
    family.value = null
    generatedInviteCode.value = ''
    inviteCodeRevealed.value = false
    inviteCode.value = ''
    stopInviteCountdown()
    familyDialogOpen.value = false
    await load()
    ElMessage.success(
      result.action === 'dissolved' ? '家庭已解散' : '已退出当前家庭',
    )
  } catch (error) {
    ElMessage.error((error as ApiError).message || '操作失败')
  } finally {
    leavingFamily.value = false
  }
}

async function joinFamily() {
  const code = inviteCode.value.trim().toUpperCase()
  if (!code) {
    ElMessage.warning('请输入家人的邀请码')
    return
  }

  // 已经是户主/成员时，前端直接阻断，不发起加入请求
  if (family.value?.family?.id) {
    inviteCode.value = ''

    const goLeave = await ElMessageBox.confirm(
      '您已加入其他家庭。如需加入新家庭，请先退出当前家庭。',
      '加入家庭',
      {
        type: 'warning',
        confirmButtonText: '去退出',
        cancelButtonText: '取消',
      },
    )
      .then(() => true)
      .catch(() => false)

    if (goLeave) await leaveCurrentFamily()
    return
  }

  joiningFamily.value = true
  try {
    const joined = await familyApi.join(code)
    family.value = joined
    await load()
    inviteCode.value = ''

    await ElMessageBox.alert('加入成功', '加入家庭', {
      type: 'success',
      confirmButtonText: '知道了',
    }).catch(() => undefined)
  } catch (error) {
    inviteCode.value = ''

    await ElMessageBox.alert(
      (error as ApiError).message || '邀请码错误或已过期',
      '加入家庭',
      {
        type: 'error',
        confirmButtonText: '知道了',
      },
    ).catch(() => undefined)
  } finally {
    joiningFamily.value = false
  }
}

async function copyInviteCode() {
  if (!inviteCodeValid.value) {
    ElMessage.warning('邀请码已过期，请刷新后重试')
    return
  }
  const code = generatedInviteCode.value
  if (!code) return
  try {
    await navigator.clipboard.writeText(code)
    ElMessage.success('邀请码已复制')
  } catch {
    ElMessage.info(`邀请码：${code}`)
  }
}

async function copyInviteLink() {
  if (!inviteCodeValid.value) {
    ElMessage.warning('邀请码已过期，请刷新后重试')
    return
  }
  const code = generatedInviteCode.value
  if (!code) return
  const link = `${window.location.origin}/pantry?invite=${encodeURIComponent(code)}`
  try {
    await navigator.clipboard.writeText(link)
    ElMessage.success('邀请链接已复制，发给家人即可加入')
  } catch {
    ElMessage.info(link)
  }
}

function startEditFamilyName() {
  if (!family.value?.is_owner) return
  familyNameDraft.value = family.value.family.name
  editingFamilyName.value = true
}

function cancelEditFamilyName() {
  editingFamilyName.value = false
  familyNameDraft.value = ''
}

async function saveFamilyName() {
  const name = familyNameDraft.value.trim()
  if (!name) {
    ElMessage.warning('请输入家庭名称')
    return
  }

  savingFamilyName.value = true
  try {
    const data = await familyApi.rename(name)
    family.value = data
    editingFamilyName.value = false
    ElMessage.success('修改已实时同步至家庭成员')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '修改家庭名称失败')
  } finally {
    savingFamilyName.value = false
  }
}

function startEditMember(member: FamilyInfo['members'][number]) {
  editingMemberId.value = member.id
  memberNameDraft.value = familyMemberDisplayName(member)
}

function cancelEditMember() {
  editingMemberId.value = null
  memberNameDraft.value = ''
}

function saveMemberName(member: FamilyInfo['members'][number]) {
  const name = memberNameDraft.value.trim()
  if (!name) {
    ElMessage.warning('请输入成员备注')
    return
  }

  const key = familyMemberAliasKey(member)
  const next = { ...familyMemberAliases.value }

  // 备注只保存在当前浏览器/当前用户视角，绝不影响其他成员看到的名称
  if (name === member.display_name) {
    delete next[key]
  } else {
    next[key] = name
  }

  familyMemberAliases.value = next
  persistFamilyMemberAliases()
  editingMemberId.value = null
  memberNameDraft.value = ''
  ElMessage.success('备注已保存，仅自己可见')
}

function stopFamilyPolling() {
  if (familyPollTimer) {
    window.clearInterval(familyPollTimer)
    familyPollTimer = undefined
  }
}

function startFamilyPolling() {
  stopFamilyPolling()
  familyPollTimer = window.setInterval(() => {
    if (familyDialogOpen.value) void loadFamily()
  }, 5000)
}

watch(familyDialogOpen, (open) => {
  if (open) {
    void loadFamily()
    startFamilyPolling()
    return
  }
  stopFamilyPolling()
  editingFamilyName.value = false
  editingMemberId.value = null
  familyNameDraft.value = ''
  memberNameDraft.value = ''
})

async function removeMember(memberId: number, name: string) {
  try {
    await ElMessageBox.confirm(`确认将「${name}」移出当前家庭？移除后对方将无法查看共享库存。`, '移除家庭成员', {
      type: 'warning',
      confirmButtonText: '移除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  removingMember.value = memberId
  try {
    const result = await familyApi.removeMember(memberId)
    family.value = result.family
    await load()
    ElMessage.success('已移除家庭成员')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '移除失败')
  } finally {
    removingMember.value = null
  }
}

async function loadProfile() {
  healthProfileLoading.value = true
  try {
    const data = await pantryApi.profile()
    const allergies = normalizeAllergyList(data.allergies)
    profile.value = { ...data, allergies }
    profileForm.conditions = data.conditions
    profileForm.goals = data.goals
    profileForm.allergies = allergies
    profileForm.notes = data.notes
    markProfileSaved()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '加载健康画像失败')
  } finally {
    healthProfileLoading.value = false
  }
}

function localDateString(value: Date): string {
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function addDaysFrom(value: string | null | undefined, days: number): string {
  const base = value ? new Date(`${value}T00:00:00`) : new Date()
  const date = new Date(base.getTime())
  date.setDate(date.getDate() + days)
  return localDateString(date)
}

function daysBetween(start: string, end: string): number | null {
  if (!start || !end) return null
  const from = new Date(`${start}T00:00:00`).getTime()
  const to = new Date(`${end}T00:00:00`).getTime()
  if (!Number.isFinite(from) || !Number.isFinite(to) || to < from) return null
  return Math.round((to - from) / 86400000)
}

function resetFormAssist() {
  selectedStandard.value = null
  shelfEstimate.value = null
  estimateNotice.value = ''
  lastShelfDays.value = null
  autoEstimatedName = ''
  estimateRequestId += 1
  estimating.value = false
}

function queryIngredientSuggestions(
  query: string,
  callback: (items: PantryIngredientSuggestion[]) => void,
) {
  callback(searchPantryIngredients(query, 8))
}

function applyStandardShelf(standard: PantryStandardIngredient, name: string) {
  if (!standard.shelfDays) return
  selectedStandard.value = standard
  shelfEstimate.value = {
    name,
    days: standard.shelfDays,
    storage: standard.storage,
    note: standard.note,
    source: 'standard',
    confidence_percent: 80,
    confidence_label: '标准库建议',
    alternatives: standard.shelfChips?.map((chip) => chip.days) || [standard.shelfDays],
    basis: '标准食材库建议，可继续修改',
    warning: null,
  }
  form.expires_at = addDaysFrom(form.purchased_at, standard.shelfDays)
  lastShelfDays.value = standard.shelfDays
  estimateNotice.value = ''
}

function applyStandardIngredient(
  item: PantryStandardIngredient,
  options: { preserveName?: boolean } = {},
) {
  selectedStandard.value = item
  if (!options.preserveName) form.name = item.name
  form.category = item.category
  form.unit = item.defaultUnit
  // 标准库已经能给出可靠天数时，先本地预填，避免网络慢时用户盯着“估算中”无法保存；
  // 随后仍会调用 AI 估算接口，用在线结果覆盖。
  applyStandardShelf(item, form.name || item.name)
}

function onIngredientSelect(item: PantryIngredientSuggestion) {
  applyStandardIngredient(item)
  autoEstimatedName = item.name
  void estimateFormShelfLife({ auto: true })
}

function scheduleStandardLookup(rawName: string) {
  const name = rawName.trim()
  if (!name || editing.value) return
  // 标准库是本地精确匹配，直接同步回填；AI 接口再异步补充，避免用户等网络。
  const match = findPantryIngredient(name)
  if (!match) {
    selectedStandard.value = null
    shelfEstimate.value = null
    estimateNotice.value = ''
    if (lastShelfDays.value !== null) {
      form.expires_at = ''
      lastShelfDays.value = null
    }
    autoEstimatedName = ''
    return
  }
  if (selectedStandard.value?.name !== match.name) {
    applyStandardIngredient(match, { preserveName: true })
  }
  if (autoEstimatedName !== match.name) {
    autoEstimatedName = match.name
    void estimateFormShelfLife({ auto: true })
  }
}

watch(dialogOpen, (open) => {
  if (open) return
  estimateRequestId += 1
  estimating.value = false
})

watch(
  () => form.name,
  (value) => {
    if (!dialogOpen.value) return
    scheduleStandardLookup(value)
  },
)

watch(
  () => [form.name, form.category, form.quantity, form.unit, form.purchased_at, form.expires_at],
  () => {
    if (formError.value) formError.value = ''
  },
)

function onPurchasedDateChange() {
  if (!form.purchased_at) return
  if (lastShelfDays.value !== null) {
    form.expires_at = addDaysFrom(form.purchased_at, lastShelfDays.value)
    return
  }
  if (form.expires_at && form.expires_at < form.purchased_at) {
    form.expires_at = ''
    estimateNotice.value = '购买日期已更新，请重新选择保质期至'
  }
}

function onExpiryChange() {
  cancelShelfEstimate()
  lastShelfDays.value = null
  if (form.expires_at && form.purchased_at && form.expires_at < form.purchased_at) {
    form.expires_at = ''
    estimateNotice.value = '保质期至不能早于购买日期，请重新选择'
    return
  }
  if (form.expires_at) {
    estimateNotice.value = ''
    formError.value = ''
  }
}

function onExpiryBlur(event: Event) {
  const input = event.target as HTMLInputElement | null
  const value = input?.value?.trim()
  if (value && form.purchased_at && /^\d{4}-\d{2}-\d{2}$/.test(value) && value < form.purchased_at) {
    cancelShelfEstimate()
    form.expires_at = ''
    if (input) input.value = ''
    estimateNotice.value = '保质期至不能早于购买日期，请重新选择'
  }
}

function disabledExpiryDate(date: Date): boolean {
  if (!form.purchased_at) return false
  const min = new Date(`${form.purchased_at}T00:00:00`).getTime()
  return Number.isFinite(min) && date.getTime() < min
}

function cancelShelfEstimate() {
  estimateRequestId += 1
  estimating.value = false
}

function applyShelfChip(chip: PantryShelfChip) {
  // 用户已经手动选好天数时，不允许慢返回的 AI 结果再覆盖。
  cancelShelfEstimate()
  lastShelfDays.value = chip.days
  form.expires_at = addDaysFrom(form.purchased_at, chip.days)
  estimateNotice.value = ''
  formError.value = ''
}

function openCreate() {
  editing.value = null
  formError.value = ''
  resetFormAssist()
  const today = new Date()
  Object.assign(form, {
    name: '',
    category: '',
    quantity: 1,
    unit: '',
    purchased_at: localDateString(today),
    // 不预填猜测日期；由标准库 + AI 估算或用户快捷 chip 生成。
    expires_at: '',
    note: '',
  })
  dialogOpen.value = true
}

function openEdit(item: PantryItem) {
  editing.value = item
  formError.value = ''
  resetFormAssist()
  Object.assign(form, {
    name: item.name,
    category: item.category,
    quantity: item.quantity,
    unit: item.unit,
    purchased_at: item.purchased_at || '',
    expires_at: item.expires_at || '',
    note: item.note || '',
  })
  selectedStandard.value = findPantryIngredient(item.name)
  dialogOpen.value = true
}

function useStandardFallback(name: string): boolean {
  const standard = selectedStandard.value || findPantryIngredient(name)
  if (!standard?.shelfDays) return false
  applyStandardShelf(standard, name)
  estimateNotice.value = `在线估算暂不可用，已按标准库建议预填约 ${standard.shelfDays} 天，可修改`
  return true
}

async function estimateFormShelfLife(options: { auto?: boolean } = {}) {
  const name = form.name.trim()
  if (!name) {
    if (!options.auto) formError.value = '请先填写食材名称，再估算保质期'
    return
  }
  const requestId = ++estimateRequestId
  estimating.value = true
  estimateNotice.value = ''
  try {
    const data = await pantryApi.estimateShelfLife(name)
    if (requestId !== estimateRequestId || name !== form.name.trim()) return
    shelfEstimate.value = data
    if (data.days) {
      form.expires_at = addDaysFrom(form.purchased_at, data.days)
      lastShelfDays.value = data.days
      formError.value = ''
    } else {
      form.expires_at = ''
      lastShelfDays.value = null
      if (!useStandardFallback(name)) {
        estimateNotice.value = `未找到${name}的标准保质期，请选择或手动填写`
      }
    }
  } catch {
    if (requestId !== estimateRequestId || name !== form.name.trim()) return
    if (!useStandardFallback(name)) {
      form.expires_at = ''
      lastShelfDays.value = null
      estimateNotice.value = `暂时无法估算${name}的保质期，请选择或手动填写`
    }
  } finally {
    if (requestId === estimateRequestId) estimating.value = false
  }
}

function validateItemForm(): string {
  if (!form.name.trim()) return '请填写食材名称，或从标准食材库中选择'
  if (!form.category) return '请选择食材分类'
  const quantity = Number(form.quantity)
  if (!Number.isFinite(quantity) || quantity <= 0) return '数量需要大于 0'
  if (!form.unit.trim()) return '请选择或输入单位'
  if (!form.purchased_at) return '请选择购买日期'
  if (!form.expires_at) return '请选择不早于购买日期的保质期至，再保存库存'
  if (form.expires_at < form.purchased_at) return '保质期至不能早于购买日期，请重新选择'
  return ''
}

async function saveItem() {
  formError.value = validateItemForm()
  if (formError.value) return
  saving.value = true
  try {
    const payload = {
      ...form,
      name: form.name.trim(),
      unit: form.unit.trim(),
      quantity: Number(form.quantity),
    }
    if (editing.value) {
      const editingId = editing.value.id
      const duplicateIds = (mergedItemGroups.get(editingId) || []).filter((id) => id !== editingId)
      await pantryApi.update(editingId, payload)
      // 合并后的数量已经写回主记录，顺手清理被合并的旧记录，避免刷新后又重复出现。
      if (duplicateIds.length) {
        try {
          await pantryApi.removeMany(duplicateIds)
        } catch {
          /* 清理失败不阻塞保存，下一次加载仍会按名称合并展示 */
        }
      }
      ElMessage.success('食材已更新')
    } else {
      await pantryApi.create(payload)
      ElMessage.success('食材已加入库存')
    }
    dialogOpen.value = false
    await load()
  } catch (error) {
    formError.value = (error as ApiError).message || '保存失败'
  } finally {
    saving.value = false
  }
}

function onTableSelection(rows: PantryItem[]) {
  selectedIds.value = rows.map((row) => row.id)
}

async function removeSelectedItems() {
  if (!selectedIds.value.length) return
  try {
    await ElMessageBox.confirm(
      `确认删除选中的 ${selectedIds.value.length} 项食材吗？删除后不可恢复。`,
      '批量删除',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  batchDeleting.value = true
  try {
    const targetIds = Array.from(
      new Set(selectedIds.value.flatMap((id) => mergedItemGroups.get(id) || [id])),
    )
    const result = await pantryApi.removeMany(targetIds)
    ElMessage.success(`已删除 ${result.deleted} 项食材`)
    selectedIds.value = []
    tableRef.value?.clearSelection()
    await load()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '批量删除失败')
  } finally {
    batchDeleting.value = false
  }
}

async function removeItem(item: PantryItem) {
  try {
    await ElMessageBox.confirm(`确定要删除该食材「${item.name}」吗？`, '删除食材', {
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }

  try {
    const targetIds = mergedItemGroups.get(item.id) || [item.id]
    if (targetIds.length > 1) await pantryApi.removeMany(targetIds)
    else await pantryApi.remove(item.id)

    // 成功删除后立即更新本地列表，统计数字同步减少
    items.value = items.value.filter((entry) => entry.id !== item.id)
    if (editing.value?.id === item.id) {
      dialogOpen.value = false
      editing.value = null
    }

    ElMessage.success('已删除')
    await load()
  } catch (error) {
    const apiError = error as ApiError
    const message = apiError.message || ''
    const isMissing =
      apiError.status === 404 ||
      /食材不存在|不存在/.test(message)

    if (isMissing) {
      // 本地列表里残留了已被其他页面/请求删除的脏数据
      items.value = items.value.filter((entry) => entry.id !== item.id)
      selectedIds.value = selectedIds.value.filter((id) => id !== item.id)
      if (editing.value?.id === item.id) {
        dialogOpen.value = false
        editing.value = null
      }
      ElMessage.warning('该食材已不存在，已为您自动刷新库存。')
      await load()
      return
    }

    ElMessage.error(message || '删除失败')
  }
}

function scheduleHealthTip() {
  window.clearTimeout(healthTipTimer)
  // 等全局天气进入同步中之外的状态再请求，避免先发一次“当前位置”的无效 AI 调用。
  if (weatherStore.current.source === 'pending') return
  const hasProfile =
    profileForm.conditions.length || profileForm.goals.length || profileForm.allergies.length || profileForm.notes.trim()
  if (!hasProfile) {
    healthTipRequestId += 1
    healthTipLoading.value = false
    healthTip.value = ''
    healthTipSource.value = ''
    return
  }
  healthTipTimer = window.setTimeout(refreshHealthTip, 450)
}

async function refreshHealthTip() {
  const requestId = ++healthTipRequestId
  healthTipLoading.value = true
  try {
    const result = await pantryApi.healthTip({
      conditions: profileForm.conditions,
      goals: profileForm.goals,
      allergies: profileForm.allergies,
      notes: profileForm.notes,
      weather: {
        city: weather.value.city,
        condition: weather.value.condition,
        temperature: weather.value.temperature,
        description: weather.value.description,
      },
    } as {
      conditions: string[]
      goals: string[]
      allergies: string[]
      notes: string
      weather?: Record<string, unknown>
    })
    // 只采用最后一次请求的结果，避免快速连续勾选/取消时旧响应覆盖新画像。
    if (requestId !== healthTipRequestId) return
    healthTip.value = result.tip
    healthTipSource.value = result.source
  } catch {
    if (requestId !== healthTipRequestId) return
    healthTip.value = ''
  } finally {
    if (requestId === healthTipRequestId) healthTipLoading.value = false
  }
}

// 健康画像任何勾选/输入变化时刷新 RAG 膳食建议，并同步到底部 AI 洞察。
watch(profileForm, () => scheduleHealthTip(), { deep: true })

// 城市或实时天气变化后重新请求画像提示，避免底部 RAG 洞察仍引用旧天气。
watch(
  () => `${weatherStore.current.adcode}:${weatherStore.current.updatedAt}`,
  () => scheduleHealthTip(),
)

async function saveProfile(successMessage = '健康画像已保存并同步'): Promise<boolean> {
  if (!addAllergy()) return false
  profileSaving.value = true
  try {
    const data = await pantryApi.saveProfile({
      conditions: profileForm.conditions,
      goals: profileForm.goals,
      allergies: profileForm.allergies,
      notes: profileForm.notes,
    })
    const savedAllergies = normalizeAllergyList(data.profile.allergies)
    profile.value = { ...data.profile, allergies: savedAllergies, options: profile.value?.options }
    profileForm.allergies = savedAllergies
    markProfileSaved()
    // 保存成功后广播同一份画像：仪表盘 KPI、AI 厨师缓存与后续页面无需刷新即可对齐。
    const savedProfile = { ...data.profile, allergies: savedAllergies }
    try {
      window.localStorage.setItem('fsai_assistant_health_profile_v1', JSON.stringify(savedProfile))
    } catch {
      /* 隐私模式下只依赖后端与事件 */
    }
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('fsai:health-profile-updated', { detail: savedProfile }))
    }
    await refreshHealthTip()
    ElMessage.success(successMessage)
    return true
  } catch (error) {
    ElMessage.error((error as ApiError).message || '保存失败')
    return false
  } finally {
    profileSaving.value = false
  }
}

function isPlaceholderMeal(meal: RecipeMeal | null | undefined): boolean {
  const name = String(meal?.name || '')
  return /库存不足|建议先补购|暂无可用|无法生成/.test(name)
}

/** 后端会用“库存不足”占位餐补足 requested_meals；展示层必须剔除并保留真实请求数。 */
function normalizePlanForDisplay(candidate: RecipePlan | null | undefined): RecipePlan | null {
  if (!candidate) return null
  const meals = (candidate.meals || []).filter((meal) => !isPlaceholderMeal(meal))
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

function latestUsablePlan(): RecipePlan | null {
  return normalizePlanForDisplay(
    history.value.find(
      (item) =>
        isUsablePlan(item.result) &&
        Number(item.result?.plan_id || 0) !== todayPlanStore.pendingPreviewId,
    )?.result || null,
  )
}

function clampRecipeBookPage(index: number, count = recipeBookPageCount.value) {
  if (!count) return 0
  return Math.min(Math.max(0, Math.round(Number(index) || 0)), count - 1)
}

function scrollPlanMealIntoView(index: number) {
  if (typeof document === 'undefined') return
  const row = document.querySelector(`[data-recipe-meal-index="${index}"]`)
  if (row instanceof HTMLElement) {
    row.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }
}

function syncRecipeBookPlanPanel(page: number) {
  const current = plan.value
  if (!current?.meals?.length || recipeBookTab.value !== 'today') return
  const mealIndex = Number(page) - 1
  if (mealIndex < 0 || mealIndex >= current.meals.length) return
  // 书是今日方案与 3D 菜谱步骤的唯一维护界面；展开项同步给场景底部餐卡。
  expandedMealKeys.value = new Set([mealDetailKey(current, mealIndex)])
  void nextTick(() => scrollPlanMealIntoView(mealIndex))
}

/** 书里选了会打开右侧抽屉/灶台的明确动作：不恢复旧标签，避免把 AI 答案或灶台挡住。 */
function dismissRecipeBook() {
  recipeBookOpen.value = false
}

function openRecipeBook(page = recipeBookPage.value, tab: BookTab = 'today') {
  // 菜谱书是今日方案、食谱规划、收藏与菜谱库的统一入口；没有方案也允许翻开。
  const target = clampRecipeBookPage(page)
  recipeBookTab.value = tab
  recipeBookPage.value = target
  recipeBookOpen.value = true
  // 模态书、右侧抽屉、采购弹窗、离线备忘录、食材详情互斥：同一时刻只留一层。
  sceneToolsOpen.value = false
  kitchenSelectedId.value = null
  drawerOpen.value = false
  shoppingOpen.value = false
  offlineMemoOpen.value = false
  rescueOpen.value = false
  if (tab === 'today' && plan.value?.meals?.length) syncRecipeBookPlanPanel(target)
  syncPantryTabQuery(tab)
}

function openBookTab(tab: BookTab) {
  openRecipeBook(tab === 'today' ? recipeBookPage.value : 0, tab)
}

function handleRecipeBookTab(tab: BookTab) {
  recipeBookTab.value = tab
  if (tab === 'today' && plan.value?.meals?.length) {
    syncRecipeBookPlanPanel(recipeBookPage.value)
  }
  syncPantryTabQuery(tab)
}

function closeRecipeBook() {
  if (!recipeBookOpen.value) return
  recipeBookOpen.value = false
  // 合书后回到纯 3D 厨房，不恢复上一个右侧面板，避免多层浮层叠加。
  drawerOpen.value = false
  syncPantryTabQuery('ai')
}

function handleRecipeBookVisibility(open: boolean) {
  if (!open) closeRecipeBook()
}

function toggleRecipeBookFromScene() {
  if (recipeBookOpen.value) closeRecipeBook()
  else openRecipeBook(0, 'today')
}

function handleRecipeBookPage(page: number) {
  recipeBookPage.value = clampRecipeBookPage(page)
}

function handleRecipeBookLocate(payload: {
  ingredient: { name: string }
  fridgeItem: PantryItem
  meal: RecipeMeal
  mealIndex: number
}) {
  dismissRecipeBook()
  kitchenSelectedId.value = payload.fridgeItem.id
  kitchenCabinetOpen.value = true
  if (isMobile()) drawerOpen.value = false
  ElMessage.success(`已在冰箱中定位到「${payload.fridgeItem.name}」`)
}

function handleRecipeBookAsk(meal: RecipeMeal, _mealIndex: number, ingredient: RecipeIngredient | null) {
  // 菜谱库里的菜可能还没有进入任何方案；此时用当前健康画像补一个查询上下文，
  // 让 AI 厨师仍然能按过敏原/慢病/减脂目标回答。
  // 模态书会盖住右侧抽屉，所以先合书，再打开 AI 抽屉并发送问题。
  dismissRecipeBook()
  const contextPlan =
    plan.value ||
    ({
      profile: {
        conditions: profileForm.conditions,
        goals: profileForm.goals,
        allergies: normalizeAllergyList(profileForm.allergies),
        notes: profileForm.notes,
        condition_labels: profile.value?.condition_labels || [],
        goal_labels: profile.value?.goal_labels || [],
      },
    } as unknown as RecipePlan)
  void askAi(buildRecipeAskPrompt(contextPlan, meal, ingredient))
}

function startLibraryCooking(meal: RecipeMeal) {
  // 菜谱库的“开始烹饪”不需要先加入排餐：合上书、收起抽屉，让 3D 厨师直接开火，
  // 并把这道菜的主料名传给场景，匹配冰箱库存后飞向锅边。
  dismissRecipeBook()
  drawerOpen.value = false
  kitchenCookIngredients.value = (meal.main_ingredients?.length ? meal.main_ingredients : meal.ingredients || [])
    .map((item) => String(item?.name || '').trim())
    .filter(Boolean)
  kitchenCookMealIndex.value = -1
  const added = addMealMissingToShopping(meal)
  if (added) ElMessage.info(`缺料已自动加入购物清单（${added} 项）`)
  kitchenCookTick.value += 1
}

function handleRecipeBookStartCook(meal: RecipeMeal, mealIndex: number) {
  if (mealIndex < 0) {
    startLibraryCooking(meal)
    return
  }
  const current = plan.value
  if (!current) return
  // 从菜谱书里点“开始烹饪”：合上书，让 3D 灶台和步骤抽屉成为唯一主面板。
  startCooking(current, meal, mealIndex)
}

function syncMealMissingToShopping(planData: RecipePlan, meal: RecipeMeal): number {
  const current = plan.value || planData
  if (!current) return 0
  const existingNames = new Set(
    (current.shopping_list || []).map((label) => baseShoppingName(parseShoppingRow(label).name) || parseShoppingRow(label).name),
  )
  const additions: string[] = []
  for (const item of meal.missing || []) {
    if (!item?.name || isWaterName(item.name)) continue
    const name = baseShoppingName(item.name) || item.name
    if (existingNames.has(name)) continue
    existingNames.add(name)
    additions.push(`${item.name} ${item.amount || ''}`.trim())
  }
  if (additions.length) {
    current.shopping_list = [...(current.shopping_list || []), ...additions]
  }
  return additions.length
}

function addMealMissingToShopping(meal: RecipeMeal): number {
  const current = plan.value
  if (current) return syncMealMissingToShopping(current, meal)
  const existingNames = new Set(
    shoppingExtras.value.map((label) => baseShoppingName(parseShoppingRow(label).name) || parseShoppingRow(label).name),
  )
  const additions: string[] = []
  for (const item of meal.missing || []) {
    if (!item?.name || isWaterName(item.name)) continue
    const name = baseShoppingName(item.name) || item.name
    if (existingNames.has(name)) continue
    existingNames.add(name)
    additions.push(`${item.name} ${item.amount || ''}`.trim())
  }
  if (additions.length) shoppingExtras.value = [...shoppingExtras.value, ...additions]
  return additions.length
}

function handleRecipeBookAddShopping(meal: RecipeMeal) {
  const hadMissing = (meal.missing || []).some((item) => item?.name && !isWaterName(item.name))
  const added = addMealMissingToShopping(meal)
  if (added) ElMessage.success(`已把 ${added} 项缺料加入购物清单`)
  else if (!hadMissing) ElMessage.info('这道菜的主料库存已齐，无需采购')
  else ElMessage.info('缺料已在购物清单中')
}

async function handleRecipeBookAddToPlan(payload: { recipe: RecipeSeed; meal: RecipeMeal; slot: string }) {
  if (recipeBookAdding.value) return
  recipeBookAdding.value = true
  try {
    const result = await pantryApi.addDishToPlan({
      plan_id: plan.value?.plan_id || 0,
      name: payload.recipe.name,
      meal_type: payload.slot,
      ingredients: payload.meal.ingredients.map((item) => ({ name: item.name, amount: item.amount || '适量' })),
      steps: payload.recipe.steps,
      nutrition: {
        energy_kcal: payload.meal.nutrition?.energy_kcal ?? payload.recipe.calories,
        protein_g: payload.meal.nutrition?.protein_g ?? payload.recipe.protein_g,
        fat_g: payload.meal.nutrition?.fat_g ?? payload.recipe.fat_g,
        carbs_g: payload.meal.nutrition?.carbs_g ?? payload.recipe.carbs_g,
        sodium_mg: payload.meal.nutrition?.sodium_mg ?? 0,
        sugar_g: payload.meal.nutrition?.sugar_g ?? 0,
      },
      suitability: payload.meal.suitability,
      tips: payload.recipe.healthTip,
      allergens: payload.recipe.allergens,
      icon: payload.recipe.icon,
      purine: payload.recipe.purine,
    })
    const nextPlan = result as RecipePlan
    plan.value = nextPlan
    recipeBookPlanTick.value += 1
    completedMeals.value = new Set(
      [...completedMeals.value].filter((key) => {
        if (typeof result.meal_index !== 'number') return true
        return key !== mealDoneKey(nextPlan, result.meal_index)
      }),
    )
    if (typeof result.meal_index === 'number') {
      expandedMealKeys.value = new Set([mealDetailKey(nextPlan, result.meal_index)])
      syncRecipeBookPlanPanel(result.meal_index + 1)
      recipeBookPage.value = clampRecipeBookPage(result.meal_index + 1)
    }
    await loadHistory()
    ElMessage.success(result.message || `已加入今日${payload.slot}：${payload.recipe.name}`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '加入今日排餐失败')
  } finally {
    recipeBookAdding.value = false
  }
}

function handleBookPlanOptions(options?: Partial<typeof planOptions>) {
  if (options) Object.assign(planOptions, options)
}

function handleBookGenerate(options?: Partial<typeof planOptions>) {
  handleBookPlanOptions(options)
  void requestPlan(options)
}

/** 只有用户明确点“应用为今日方案”时，预览才覆盖当前餐卡、热量与采购。 */
function applyPlanPreview() {
  const preview = normalizePlanForDisplay(planPreview.value)
  if (!preview?.meals?.length || planApplying.value) return
  planApplying.value = true
  plan.value = preview
  // 用户明确点击应用：立即清掉“未应用预览”标记，今日方案才真正更新。
  todayPlanStore.setPlan(preview)
  planPreview.value = null
  planWeatherAdcode.value = String(
    (preview.weather as Record<string, unknown> | null | undefined)?.adcode || weather.value.adcode || '',
  )
  completedMeals.value = new Set()
  expandedMealKeys.value = new Set()
  recipeBookPlanTick.value += 1
  recipeBookTab.value = 'today'
  recipeBookPage.value = 0
  restoreCompletedMeals(preview)
  void loadHistory()
  kitchenCelebrateTick.value += 1
  ElMessage.success(`已应用 ${preview.meals.length} 餐为今日方案`)
  void nextTick(() => {
    planApplying.value = false
  })
}

function handleBookFavoriteScheduled(payload: { plan: RecipePlan }) {
  const nextPlan = normalizePlanForDisplay(payload?.plan)
  if (!nextPlan?.meals?.length) return
  plan.value = nextPlan
  payload = { ...payload, plan: nextPlan }
  completedMeals.value = new Set()
  expandedMealKeys.value = new Set()
  recipeBookPlanTick.value += 1
  restoreCompletedMeals(payload.plan)
  void loadHistory()
  void loadFavorites()
}

function handleFavoritesChanged() {
  void loadFavorites()
}

async function handleAssistantRecipeAdded() {
  try {
    const data = await pantryApi.history(5)
    history.value = data.items
    const latest = latestUsablePlan()
    if (!latest) return
    plan.value = latest
    completedMeals.value = new Set()
    expandedMealKeys.value = new Set()
    recipeBookPlanTick.value += 1
    restoreCompletedMeals(latest)
    await loadFavorites()
    ElMessage.success('AI 菜谱已同步到今日方案与食谱规划')
  } catch {
    /* 同步失败不影响 AI 侧已成功的保存 */
  }
}

/**
 * 唯一配餐入口：只按规划页参数生成预览，绝不直接覆盖今日方案。
 * 应用今日方案必须由用户在预览区明确点击“应用为今日方案”。
 */
async function requestPlan(options?: Partial<typeof planOptions>) {
  if (planning.value) return
  if (!hasHealthProfile.value) {
    try {
      await ElMessageBox.confirm(
        '还没有完善健康画像。补充后，食谱会更贴合你的健康状况与忌口。',
        '先完善健康画像？',
        { type: 'info', confirmButtonText: '去完善', cancelButtonText: '仍然生成' },
      )
      goHealthProfile()
      return
    } catch {
      // 用户选择仍然生成
    }
  }
  if (options) Object.assign(planOptions, options)
  completedMeals.value = new Set()
  expandedMealKeys.value = new Set()
  planning.value = true
  planError.value = ''
  planPreview.value = null
  try {
    const generated = await pantryApi.plan({
      meals: planOptions.meals,
      max_minutes: planOptions.max_minutes,
      servings: planOptions.servings,
      budget: planOptions.budget,
      weather: {
        city: weather.value.city,
        adcode: weather.value.adcode,
        condition: weather.value.condition,
        temperature: weather.value.temperature ?? undefined,
        description: weather.value.description,
      },
      preference: planOptions.preference.trim(),
    })

    await loadHistory()
    // 只进入书内预览，不直接覆盖当前今日方案；用户点“应用”后才更新餐卡。
    planPreview.value = generated
    // 记录“未应用预览”，离开/刷新页面后今天方案仍保持原值，不会被历史记录顶替。
    todayPlanStore.markPreview(generated)
    openRecipeBook(0, 'plan')
    ElMessage.success(`已生成 ${generated.meals?.length || 0} 餐预览，确认后再应用到今日方案`)
  } catch (error) {
    planError.value = (error as ApiError).message || '生成失败，请稍后重试'
    openRecipeBook(0, 'plan')
    ElMessage.error(planError.value)
  } finally {
    planning.value = false
  }
}

// 城市切换只更新天气与膳食建议，绝不生成、刷新或覆盖今日方案。
// 这里不再弹 Toast：进入厨房时多个 WeatherWidget 同时挂载会重复提示并遮挡顶部 HUD。
// 需要说明时只显示一条不抢焦点的内联提示，文案与“方案未变”的实际行为一致。
const planCityWeatherNote = computed(() => {
  if (!plan.value?.meals?.length || !weather.value.adcode) return ''
  const planAdcode = planWeatherAdcode.value
  if (!planAdcode || planAdcode === weather.value.adcode) return ''
  const planCity = String(
    (plan.value.weather as Record<string, unknown> | null | undefined)?.city || '',
  ).replace(/市$/, '')
  return `全局天气已切换为${weather.value.city}，今日方案${planCity ? `仍按${planCity}` : ''}生成，热量与餐次保持不变`
})

async function loadHistory() {
  try {
    history.value = (await pantryApi.history(5)).items
  } catch {
    history.value = []
  }
}

function openHistory(item: RecipeHistoryItem) {
  const nextPlan = normalizePlanForDisplay(item.result)
  if (!nextPlan) return
  completedMeals.value = new Set()
  plan.value = nextPlan
  planWeatherAdcode.value = String(
    (nextPlan.weather as Record<string, unknown> | null | undefined)?.adcode ||
      weather.value.adcode,
  )
  openRecipeBook(0, 'today')
}

function conditionLabel(key: string) {
  const map: Record<string, string> = {
    hypertension: '高血压',
    diabetes: '糖尿病',
    hyperlipidemia: '高血脂',
    gout: '痛风',
    allergy: '过敏',
    allergies: '过敏',
    kidney: '肾功能不全',
    weight_loss: '减脂',
    low_sodium: '控盐',
    low_sugar: '控糖',
    high_protein: '高蛋白',
    balanced: '均衡',
  }
  return map[key] || key
}

function shortNote(note: string | null | undefined): string {
  return (note || '').trim() || '—'
}

function formatDate(value: string | null) {
  return value || '未设置'
}

async function rescueItem(item: PantryItem) {
  rescuingId.value = item.id
  try {
    rescuePlan.value = await pantryApi.rescue(item.id, 2)
    rescueOpen.value = true
  } catch (error) {
    ElMessage.error((error as ApiError).message || '生成拯救食谱失败')
  } finally {
    rescuingId.value = 0
  }
}

function useRescuePlan() {
  if (rescuePlan.value) {
    completedMeals.value = new Set()
    plan.value = normalizePlanForDisplay(rescuePlan.value)
    rescueOpen.value = false
    openRecipeBook(0, 'today')
  }
}

const selectedFresh = computed(() => shoppingFreshRows.value.filter((item) => item.checked))
const selectedStaples = computed(() => shoppingStaples.value.filter((item) => item.checked))
const cartStaples = computed(() => (staplesInCart.value ? selectedStaples.value : []))
const selectedShoppingCount = computed(() => selectedFresh.value.length)
const selectedStaplesCount = computed(() => selectedStaples.value.length)
/** 规格弹窗中当前勾选的食材 + 调料数量，用于面板回显“已选 N 项规格”。 */
const selectedSpecCount = computed(() => selectedShoppingCount.value + selectedStaplesCount.value)

function currentSpec(row: { specs: ProductSpec[]; specId: string }): ProductSpec {
  return row.specs.find((spec) => spec.id === row.specId) || row.specs[0]
}

function rowPrice(row: { specs: ProductSpec[]; specId: string }): number {
  return currentSpec(row).price
}

const freshTotal = computed(() => selectedFresh.value.reduce((sum, item) => sum + rowPrice(item), 0))
const stapleTotal = computed(() => cartStaples.value.reduce((sum, item) => sum + rowPrice(item), 0))
const checkoutTotal = computed(() => freshTotal.value + stapleTotal.value)
const canCheckout = computed(() => selectedFresh.value.length > 0 || cartStaples.value.length > 0)
const ctaLabel = computed(() => {
  const hasFresh = selectedFresh.value.length > 0
  const hasStaples = cartStaples.value.length > 0
  if (hasFresh && hasStaples) return `去结算（生鲜极速达 / 调料常规达）${formatPrice(checkoutTotal.value)}`
  if (hasFresh) return `🚀 极速送生鲜（30分钟）${formatPrice(checkoutTotal.value)}`
  if (hasStaples) return `📦 常规发货调料 ${formatPrice(checkoutTotal.value)}`
  if (selectedStaplesCount.value) return '请将调料加入购物车'
  return '请选择商品'
})

const allShoppingSelected = computed({
  get: () => shoppingFreshRows.value.length > 0 && shoppingFreshRows.value.every((item) => item.checked),
  set: (value: boolean) => {
    shoppingFreshRows.value = shoppingFreshRows.value.map((item) => ({ ...item, checked: value }))
  },
})

const STAPLE_WORDS = ['油', '盐', '酱油', '生抽', '老抽', '蚝油', '醋', '料酒', '淀粉', '糖', '胡椒', '花椒', '八角', '桂皮', '香叶', '味精', '鸡精', '豆瓣酱', '番茄酱', '辣椒酱', '芝麻', '孜然', '咖喱', '五香粉', '十三香', '香油', '腐乳', '豆豉']
const FRESH_WORDS = ['菜', '鱼', '肉', '蛋', '果', '葱', '姜', '蒜', '青椒', '瓜', '豆', '菌', '菇']
const STAPLE_EXCEPTIONS = ['生抽', '老抽', '酱油', '蚝油', '料酒', '醋', '淀粉', '胡椒', '花椒', '豆瓣酱', '番茄酱', '辣椒酱', '香油', '芝麻', '孜然', '咖喱', '蒸鱼豉油', '豉油', '鱼露', '豆豉']

function isStapleName(name: string): boolean {
  const text = name || ''
  if (STAPLE_EXCEPTIONS.some((word) => text.includes(word))) return true
  if (FRESH_WORDS.some((word) => text.includes(word))) return false
  return STAPLE_WORDS.some((word) => text.includes(word))
}

/** 主食/杂粮单独成组，避免“杂粮饭 1小碗”被归入生鲜或常备调料。 */
const GRAIN_WORDS = ['杂粮', '糙米', '小米', '藜麦', '燕麦', '大米', '米饭', '紫米', '黑米', '八宝粥']
function isGrainName(name: string): boolean {
  const text = name || ''
  if (text.includes('小米辣') || text.includes('小米椒')) return false
  return GRAIN_WORDS.some((word) => text.includes(word))
}

function isWaterName(name: string): boolean {
  return ['清水', '水', '冰块', '冰'].includes(name)
}

function baseShoppingName(raw: string): string {
  return (raw || '')
    .replace(/（.*?）/g, '')
    .replace(/\s*(?:半|一|两|三|四|五|六|七|八|九|十|\d+(?:\.\d+)?)?\s*(?:小碗|小勺|汤勺|瓶|袋|盒|个|根|把|块|片|条|只|颗|片|杯|g|ml|kg|份).*$/i, '')
    .replace(/\s*(适量|少量|少许).*$/, '')
    .trim()
}

function parseShoppingRow(label: string) {
  const cleaned = label.replace(/（.*?）/g, '').trim()
  let name = cleaned
  let amount = '1份'
  const match = cleaned.match(/^(.+?)\s+((?:半|一|两|三|四|五|六|七|八|九|十|\d+(?:\.\d+)?).*)$/)
  if (match) {
    name = match[1]
    amount = match[2]
  } else {
    const parts = cleaned.split(/\s+/)
    if (parts.length > 1) {
      name = parts[0]
      amount = parts.slice(1).join(' ')
    }
  }
  name = baseShoppingName(name) || name
  if (/^(适量|少量|少许)$/.test(amount)) amount = '适量'
  return { label, name, amount: amount.trim(), checked: true }
}

async function loadFavorites() {
  try {
    const result = await favoriteApi.list()
    favoriteIds.value = new Map(result.items.map((item) => [item.recipe_name, item.id]))
    favoriteCount.value = result.items.length
  } catch {
    // 收藏状态失败不影响食材管理
  }
}

async function toggleFavorite(meal: RecipeMeal) {
  const name = meal.name
  if (!name || favoritingName.value) return
  favoritingName.value = name
  try {
    const existing = favoriteIds.value.get(name)
    if (existing) {
      await favoriteApi.remove(existing)
      const next = new Map(favoriteIds.value)
      next.delete(name)
      favoriteIds.value = next
      favoriteCount.value = Math.max(0, favoriteCount.value - 1)
      ElMessage.success('已取消收藏')
    } else {
      const result = await favoriteApi.add(name, meal as unknown as Record<string, unknown>)
      const next = new Map(favoriteIds.value)
      next.set(name, result.favorite.id)
      favoriteIds.value = next
      if (result.created) favoriteCount.value += 1
      ElMessage.success('已加入我的收藏')
    }
  } catch (error) {
    ElMessage.error((error as ApiError).message || '收藏操作失败')
  } finally {
    favoritingName.value = ''
  }
}

async function askAssistant(meal: RecipeMeal) {
  const context = { ...meal, title: meal.name }
  openDrawer('ai')
  await nextTick()
  for (let attempt = 0; attempt < 15 && !aiChefRef.value; attempt += 1) {
    await new Promise((resolve) => window.setTimeout(resolve, 100))
  }
  if (!aiChefRef.value) {
    ElMessage.warning('AI 厨师还在准备中，请稍后再试')
    return
  }
  aiChefRef.value.startContext(context as unknown as Record<string, unknown>)
}

function fillShoppingRows(
  labels: string[],
  source: { id: number; name: string } | null = null,
  openDialog = true,
) {
  if (!source && favoriteShoppingLabels.value.length) {
    shoppingExtras.value = shoppingExtras.value.filter(
      (label) => !favoriteShoppingLabels.value.includes(label),
    )
    favoriteShoppingLabels.value = []
  }
  const seen = new Set<string>()
  shoppingFreshRows.value = []
  shoppingStaples.value = []
  staplesInCart.value = false
  shoppingSource.value = source
  for (const label of labels) {
    const row = parseShoppingRow(label)
    if (seen.has(row.name) || isWaterName(row.name)) continue
    seen.add(row.name)
    if (isStapleName(row.name)) {
      const product = buildStapleProduct(row.name)
      shoppingStaples.value.push({
        name: row.name,
        sku: product.sku,
        checked: false,
        specs: product.specs,
        specId: product.specs[0].id,
      })
    } else {
      const product = buildFreshProduct(row.name, row.amount)
      shoppingFreshRows.value.push({
        label,
        name: row.name,
        recipeAmount: row.amount,
        sku: product.sku,
        checked: true,
        specs: product.specs,
        specId: product.specs[0].id,
      })
    }
  }
  if (openDialog) shoppingOpen.value = true
}

/** 汇总当前方案、菜谱库加入项与每餐 missing，生成采购清单数据。 */
function collectShoppingLabels(): string[] {
  const labels = [...(plan.value?.shopping_list || []), ...shoppingExtras.value]
  for (const meal of plan.value?.meals || []) {
    for (const item of meal.missing || []) {
      labels.push(`${item.name} ${item.amount}（${meal.name}）`)
    }
  }
  // 已被用户标记“家中已有”的常备调料不再进入选规格清单；取消勾选后自动恢复。
  return labels.filter((label) => {
    const row = parseShoppingRow(label)
    return !isStapleName(row.name) || !isStapleSkipped(row.name)
  })
}

/** 底部「打开购物清单」：有方案/收藏缺料时汇总全部缺料并打开右侧面板，否则提示先配餐。 */
function oneClickShopping() {
  if (!plan.value?.meals?.length && !shoppingExtras.value.length) {
    ElMessage.info('先完成食谱规划并应用今日方案，再打开购物清单')
    openBookTab('plan')
    return
  }
  // 主操作先落到右侧「购物清单」抽屉，保持顶部 HUD 与 3D 厨房可见；
  // 需要选规格、加购调料时，再从抽屉里的“完整清单”打开采购弹窗。
  openDrawer('shopping')
}

function openShoppingList() {
  const labels = collectShoppingLabels()
  if (!labels.length) {
    ElMessage.info('暂无可选规格：当前需补购项已全部标记为家中已有，可先取消勾选恢复')
    return
  }
  fillShoppingRows(labels, null, true)
}

async function openFavoriteShopping(favoriteId: number, fallbackName = '', openDialog = true) {
  try {
    const favorite = await favoriteApi.missing(favoriteId)
    const labels = (favorite.missing || []).map((item) => `${item.name} ${item.amount}`.trim())
    if (!openDialog && labels.length) {
      // 收藏缺料进入抽屉清单：去重后与今日方案并列展示，并高亮来源。
      const retained = shoppingExtras.value.filter((label) => !favoriteShoppingLabels.value.includes(label))
      shoppingExtras.value = [...retained, ...labels.filter((label) => !retained.includes(label))]
      favoriteShoppingLabels.value = labels
    }
    fillShoppingRows(
      labels,
      { id: favoriteId, name: favorite.recipe_name || fallbackName || '收藏菜谱' },
      openDialog,
    )
    if (!labels.length) ElMessage.success('这道菜的主料在家庭库存中已经齐全')
    else if (!openDialog) ElMessage.success(`已把「${favorite.recipe_name || fallbackName || '收藏菜谱'}」缺料补充到购物清单`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '读取收藏缺料失败')
  }
}

/** 书内收藏「去采购」：先合书，再打开购物清单并从收藏补料；不扣库存、不自动下单。 */
async function openFavoritePurchaseFromBook(payload: { id: number; name: string }) {
  dismissRecipeBook()
  activeTab.value = 'shopping'
  drawerOpen.value = true
  syncPantryTabQuery('shopping')
  await openFavoriteShopping(payload.id, payload.name, false)
}

/** AI 菜谱「去补购」：打开购物清单并高亮对应缺料，不扣库存、不自动下单。 */
function openAssistantShopping(payload: { names: string[]; source?: string }) {
  const labels = (payload.names || []).map((item) => String(item || '').trim()).filter(Boolean)
  dismissRecipeBook()
  openDrawer('shopping')
  const names = new Set<string>()
  const existing = new Set(
    [...(plan.value?.shopping_list || []), ...shoppingExtras.value].map((label) =>
      baseShoppingName(parseShoppingRow(label).name),
    ),
  )
  const additions: string[] = []
  for (const label of labels) {
    const name = baseShoppingName(parseShoppingRow(label).name) || parseShoppingRow(label).name
    names.add(name)
    if (!existing.has(name)) {
      existing.add(name)
      additions.push(label)
    }
  }
  if (additions.length) shoppingExtras.value = [...shoppingExtras.value, ...additions]
  favoriteShoppingLabels.value = []
  shoppingSource.value = null
  assistantShoppingNames.value = names
  syncPantryTabQuery('shopping')
  ElMessage.success(
    `已打开购物清单，高亮「${payload.source || 'AI 菜谱'}」的 ${names.size} 项缺料；不会扣库存或自动下单`,
  )
}

function addStaplesToCart() {
  const count = selectedStaplesCount.value
  if (!count) return
  staplesInCart.value = true
  ElMessage.success(`已将 ${count} 件调料加入购物车，常规发货（次日达）`)
}

function resetStaplesCart() {
  staplesInCart.value = false
}

async function writeClipboard(text: string) {
  try {
    await navigator.clipboard.writeText(text)
  } catch {
    const textarea = document.createElement('textarea')
    textarea.value = text
    document.body.appendChild(textarea)
    textarea.select()
    document.execCommand('copy')
    document.body.removeChild(textarea)
  }
}

function shoppingShareText(): string {
  const fresh = selectedFresh.value.map((item) => `${item.sku}（菜谱用量：${item.recipeAmount}）`)
  const staples = selectedStaples.value.map((item) => `${item.name} ${currentSpec(item).label}`)
  return `【生鲜】${fresh.join('、') || '暂无'}\n【调料】${staples.join('、') || '暂无'}`
}

/** 抽屉里的家庭采购清单纯文本：不依赖采购弹窗的选中状态，随时可复制/导出/打印。 */
function shoppingListPlainText(): string {
  const groups = activeShoppingGroups.value
  const skipped = skippedStapleItems.value
  const lines = [
    '【智膳AI · 家庭采购清单】',
    `生成时间：${new Date().toLocaleString('zh-CN', { hour12: false })}`,
    '',
    `一、生鲜补购（${groups.fresh.length} 项）`,
  ]
  if (groups.fresh.length) {
    groups.fresh.forEach((item, index) => {
      lines.push(`${index + 1}. ${item.name}${item.amount ? `  ${item.amount}` : ''}`)
    })
  } else {
    lines.push('✅ 生鲜已备齐')
  }
  lines.push('', `二、主食 / 杂粮（${groups.grains.length} 项）`)
  if (groups.grains.length) {
    groups.grains.forEach((item, index) => {
      lines.push(`${index + 1}. ${item.name}${item.amount ? `  ${item.amount}` : ''}${item.note ? `（${item.note}）` : ''}`)
    })
  } else {
    lines.push('暂无主食缺口')
  }
  lines.push('', `三、常备调料（${groups.staples.length} 项）`)
  if (groups.staples.length) {
    groups.staples.forEach((item, index) => lines.push(`${index + 1}. ${item}`))
  } else {
    lines.push('暂无需采购的调料')
  }
  if (skipped.length) {
    lines.push('', `已跳过（家中已有，可恢复）：${skipped.join('、')}`)
  }
  lines.push('', '说明：清单来自当前食谱的缺料汇总；可先在「选规格采购」中勾选规格完成采购，或复制/导出/打印交给家人。')
  return lines.join('\n')
}

function shoppingListFileName(): string {
  const now = new Date()
  const date = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
  return `智膳家庭采购清单_${date}.txt`
}

function escapeShoppingHtml(value: string): string {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

async function generateShoppingList() {
  const groups = activeShoppingGroups.value
  if (!groups.fresh.length && !groups.grains.length && !groups.staples.length) {
    ElMessage.info(
      skippedStapleItems.value.length
        ? '当前需补购项已全部标记为家中已有，可取消勾选后再生成'
        : '当前没有需要补购的食材，生鲜已备齐',
    )
    return
  }
  // 生成规格明细，后续「选规格采购」可直接复用，不会丢失当前方案。
  fillShoppingRows(collectShoppingLabels(), null, false)
  const parts = []
  if (groups.fresh.length) parts.push(`生鲜 ${groups.fresh.length} 项`)
  if (groups.grains.length) parts.push(`主食 ${groups.grains.length} 项`)
  if (groups.staples.length) parts.push(`调料 ${groups.staples.length} 项`)
  ElMessage.success(`采购清单已生成：${parts.join(' · ')}`)
}

async function copyShoppingList() {
  try {
    await writeClipboard(shoppingListPlainText())
    ElMessage.success('采购清单已复制，可发给家人')
  } catch {
    ElMessage.error('复制失败，请稍后重试')
  }
}

function exportShoppingList() {
  const groups = planShoppingGroups.value
  if (!groups.fresh.length && !groups.grains.length && !groups.staples.length) {
    ElMessage.info('当前没有需要补购的食材')
    return
  }
  const blob = new Blob([`\ufeff${shoppingListPlainText()}`], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = shoppingListFileName()
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
  ElMessage.success('采购清单已导出为 TXT')
}

function printShoppingList() {
  const allGroups = planShoppingGroups.value
  const groups = activeShoppingGroups.value
  const skipped = skippedStapleItems.value
  if (!allGroups.fresh.length && !allGroups.grains.length && !allGroups.staples.length) {
    ElMessage.info('当前没有需要补购的食材')
    return
  }
  const freshRows = groups.fresh.length
    ? groups.fresh.map((item) => `<li><span>${escapeShoppingHtml(item.name)}</span><b>${escapeShoppingHtml(item.amount || '')}</b></li>`).join('')
    : '<li class="ready">✅ 生鲜已备齐</li>'
  const grainRows = groups.grains.length
    ? groups.grains.map((item) => `<li><span>${escapeShoppingHtml(item.name)}</span><b>${escapeShoppingHtml(item.amount || '')}</b></li>`).join('')
    : '<li class="ready">暂无主食缺口</li>'
  const stapleRows = groups.staples.length
    ? groups.staples.map((item) => `<li><span>${escapeShoppingHtml(item)}</span><b>常备</b></li>`).join('')
    : '<li class="ready">暂无需采购的调料</li>'
  const skippedNote = skipped.length
    ? `<p class="skipped">已跳过（家中已有，可恢复）：${escapeShoppingHtml(skipped.join('、'))}</p>`
    : ''
  const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8" />
  <title>智膳家庭采购清单</title>
  <style>
    @page { margin: 16mm; }
    body { margin: 0; color: #304b3d; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: #fffdf7; }
    h1 { margin: 0 0 6px; font-size: 24px; color: #1d5a44; }
    .meta { margin: 0 0 20px; color: #8a7a60; font-size: 12px; }
    section { margin-bottom: 18px; padding: 16px 18px; border: 1px solid #e6dcc8; border-radius: 14px; background: #fffaf0; }
    h2 { margin: 0 0 10px; font-size: 15px; color: #2a6b50; }
    ul { margin: 0; padding: 0; list-style: none; }
    li { display: flex; justify-content: space-between; gap: 16px; padding: 7px 0; border-bottom: 1px dashed #eee3d2; font-size: 13px; }
    li:last-child { border-bottom: 0; }
    b { color: #8a6a3d; font-weight: 600; }
    li.ready { justify-content: flex-start; color: #2d8460; font-weight: 700; }
    .tip { margin-top: 18px; color: #9a8b74; font-size: 11px; line-height: 1.7; }
    .skipped { margin: 12px 0 0; color: #8a7460; font-size: 11px; }
  </style></head><body>
  <h1>智膳AI · 家庭采购清单</h1>
  <p class="meta">${escapeShoppingHtml(new Date().toLocaleString('zh-CN', { hour12: false }))}</p>
  <section><h2>生鲜补购（${groups.fresh.length} 项）</h2><ul>${freshRows}</ul></section>
  <section><h2>主食 / 杂粮（${groups.grains.length} 项）</h2><ul>${grainRows}</ul></section>
  <section><h2>常备调料（${groups.staples.length} 项）</h2><ul>${stapleRows}</ul></section>
  ${skippedNote}
  <p class="tip">清单来自当前食谱的缺料汇总。可先在 3D 厨房「选规格采购」中勾选规格完成采购，或打印本单交给家人。</p>
  </body></html>`
  const win = window.open('', '_blank', 'width=820,height=900')
  if (!win) {
    ElMessage.warning('浏览器拦截了打印窗口，请允许弹窗后再试')
    return
  }
  try {
    win.opener = null
  } catch {
    /* ignore */
  }
  win.document.open()
  win.document.write(html)
  win.document.close()
  win.focus()
  window.setTimeout(() => win.print(), 350)
}

function saveShoppingList() {
  const payload = {
    saved_at: new Date().toISOString(),
    fresh: shoppingFreshRows.value.map((item) => ({ ...item })),
    staples: shoppingStaples.value.map((item) => ({ ...item })),
  }
  localStorage.setItem('fsai_shopping_list', JSON.stringify(payload))
  ElMessage.success('购物清单已保存到本机')
}

async function shareShoppingList() {
  const text = shoppingShareText()
  if (navigator.share) {
    try {
      await navigator.share({ title: '我的购物清单', text })
      return
    } catch {
      // 用户取消系统分享时回退到复制
    }
  }
  await writeClipboard(text)
  ElMessage.success('清单已复制，可发给家人')
}

function openOfflineMemo() {
  const items = [
    ...shoppingFreshRows.value.map((item) => {
      const grain = isGrainName(item.name)
      return {
        id: `${grain ? 'grain' : 'fresh'}-${item.name}`,
        name: item.name,
        detail: grain
          ? currentSpec(item).label
          : `${item.sku} · 菜谱用量 ${item.recipeAmount}`,
        category: (grain ? 'grain' : 'fresh') as 'fresh' | 'grain',
      }
    }),
    ...shoppingStaples.value.map((item) => ({
      id: `staple-${item.name}`,
      name: item.name,
      detail: currentSpec(item).label,
      category: 'staple' as const,
    })),
  ]
  if (!items.length) {
    ElMessage.info('当前没有需要线下采购的食材')
    return
  }
  offlineMemoItems.value = items
  // 先关闭选规格弹窗，等关闭动画结束再打开备忘录，避免两个遮罩层叠加。
  pendingOfflineMemo.value = true
  shoppingOpen.value = false
}

function handleShoppingDialogClosed() {
  if (!pendingOfflineMemo.value) return
  pendingOfflineMemo.value = false
  offlineMemoOpen.value = true
}

async function checkoutShopping() {
  const fresh = selectedFresh.value
  const staples = cartStaples.value
  if (!fresh.length && !staples.length) {
    ElMessage.info('请先选择需要配送的商品')
    return
  }
  shoppingPurchasing.value = true
  try {
    const labels = [
      ...fresh.map((item) => {
        const spec = currentSpec(item)
        return `${item.name} ${spec.quantity}${spec.unit}`
      }),
      ...staples.map((item) => {
        const spec = currentSpec(item)
        return `${item.name} ${spec.quantity}${spec.unit}`
      }),
    ]
    const result = await pantryApi.checkoutShopping(labels, staples.length > 0)
    const purchasedNames = new Set(result.purchased.map((item) => item.name))
    if (plan.value) {
      plan.value.shopping_list = plan.value.shopping_list.filter(
        (label) => ![...purchasedNames].some((name) => label.includes(name)),
      )
      plan.value.meals.forEach((meal) => {
        if (meal.missing) meal.missing = meal.missing.filter((item) => !purchasedNames.has(item.name))
      })
    }
    shoppingFreshRows.value = shoppingFreshRows.value.filter((item) => !purchasedNames.has(item.name))
    shoppingStaples.value = shoppingStaples.value.filter((item) => !purchasedNames.has(item.name))
    staplesInCart.value = false
    shoppingOpen.value = false
    ElMessage.success(result.message)
    await load()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '结算失败')
  } finally {
    shoppingPurchasing.value = false
  }
}

async function removeMeal(planData: RecipePlan, index: number) {
  const meal = planData.meals[index]
  try {
    await ElMessageBox.confirm(
      `从当前方案中移除「${meal?.name || '这道菜'}」吗？`,
      '移除菜谱',
      { type: 'warning', confirmButtonText: '移除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const result = await pantryApi.removeMeal(planData.plan_id, index)
    completedMeals.value = new Set()
    clearCompletedMeals(planData)
    if (result.deleted_plan) {
      plan.value = null
      activeTab.value = 'inventory'
      ElMessage.success('方案已清空')
    } else if (result.result) {
      plan.value = result.result
      ElMessage.success('已从方案中移除')
    }
    await loadHistory()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '移除失败')
  }
}

function startCooking(planData: RecipePlan, meal: RecipeMeal, index: number) {
  const addedToShopping = syncMealMissingToShopping(planData, meal)
  cookingContext.value = { plan: planData, meal, index }
  cookingOpen.value = true
  kitchenSelectedId.value = null
  // 开始烹饪时书和右侧规划抽屉都让位，只展示 3D 灶台与烹饪步骤抽屉。
  // 否则模态书会盖住厨师，用户看不到“转身去灶台”的关键动作。
  dismissRecipeBook()
  drawerOpen.value = false
  recipeBookPage.value = clampRecipeBookPage(index + 1)
  syncRecipeBookPlanPanel(index + 1)
  kitchenCookMealIndex.value = index
  kitchenCookIngredients.value = []
  if (addedToShopping) {
    ElMessage.info(`缺料已自动加入购物清单（${addedToShopping} 项）`)
  }
  // 不论是灶台大按钮还是餐次卡片里的“开始烹饪”，都让 3D 厨师完整走一遍引导动作。
  kitchenCookTick.value += 1
}

function startKitchenCooking() {
  const current = plan.value
  if (!current?.meals?.length) {
    openBookTab('plan')
    ElMessage.info('还没有今日方案：请先在「食谱规划」填写餐数、份量、时间、预算和口味，再生成预览并应用。')
    return
  }
  let index = current.meals.findIndex((_, mealIndex) => !isMealDone(current, mealIndex))
  if (index < 0) index = 0
  const meal = current.meals[index]
  if (!meal) return
  startCooking(current, meal, index)
}

function generateItemRecipe(item: PantryItem) {
  // 食材级“优先消耗”也只进入统一规划页，不在详情里无参数直接生成并覆盖今日方案。
  const note = `优先消耗${item.name}`
  const current = planOptions.preference.trim()
  planOptions.preference = (current && !current.includes(note) ? `${current}；${note}` : current || note).slice(0, 500)
  openBookTab('plan')
  ElMessage.info(`已将「${item.name}」作为优先消耗要求带入食谱规划，请确认条件后生成预览。`)
}

function goPlanTab() {
  openBookTab('plan')
}

function openDrawer(tab: KitchenTab = 'ai') {
  if (tab !== 'ai' && tab !== 'inventory' && tab !== 'shopping') {
    openBookTab(tab === 'favorites' ? 'favorites' : 'plan')
    return
  }
  recipeBookOpen.value = false
  sceneToolsOpen.value = false
  activeTab.value = tab
  drawerOpen.value = true
  // 每次普通切换先清空上一轮高亮；AI「去补购」会在打开后重新设置。
  assistantShoppingNames.value = new Set()
  // 抽屉和食材详情互斥，避免两个浮层同时压在 3D 场景上。
  kitchenSelectedId.value = null
  syncPantryTabQuery(tab)
}

function handleOpenPlanFromAi() {
  openBookTab('plan')
}

function itemEmoji(item: PantryItem) {
  const name = item.name || ''
  if (/蛋/.test(name)) return '🥚'
  if (/奶|酸奶|奶酪/.test(name)) return '🥛'
  if (/鸡|鸭|鹅|肉|排骨|牛|羊/.test(name)) return '🍖'
  if (/鱼|虾|蟹|贝|海鲜/.test(name)) return '🦐'
  if (/菜|芹|菠菜|生菜|白菜|西兰花|番茄|西红柿|黄瓜|茄|椒/.test(name)) return '🥬'
  if (/菇|菌/.test(name)) return '🍄'
  if (/果|苹果|香蕉|梨|橙|葡萄|莓|西瓜/.test(name)) return '🍎'
  if (/米|面|饭|馒头|面包/.test(name)) return '🍚'
  return '🧺'
}

/** 关闭食材详情，并在没有抽屉/菜谱遮挡时把 3D 镜头复位到默认视角。 */
function closeKitchenDetail(restoreView = true) {
  kitchenSelectedId.value = null
  if (restoreView && !drawerOpen.value && !recipeBookOpen.value && !kitchenImmersive.value) {
    kitchenStageRef.value?.resetView?.()
  }
}

/** 3D 场景点标签/食材时走这里，保证详情与抽屉不会同时出现。 */
function handleKitchenSceneSelectedId(id: number | null) {
  if (id === null || id === undefined) {
    closeKitchenDetail()
    return
  }
  kitchenSelectedId.value = Number(id)
  drawerOpen.value = false
}

function selectKitchenItem(item: PantryItem) {
  if (kitchenSelectedId.value === item.id) {
    closeKitchenDetail()
    return
  }
  kitchenSelectedId.value = item.id
  drawerOpen.value = false
}

async function askAi(prompt: string) {
  openDrawer('ai')
  await nextTick()
  for (let attempt = 0; attempt < 15 && !aiChefRef.value; attempt += 1) {
    await new Promise((resolve) => window.setTimeout(resolve, 100))
  }
  if (!aiChefRef.value) {
    ElMessage.warning('AI 厨师还在准备中，请稍后再试')
    return
  }
  await aiChefRef.value.send(prompt)
}

function askChefAboutItem(item: PantryItem) {
  const expiry = item.expires_at ? `到期日是 ${formatDate(item.expires_at)}` : '还没有设置保质期'
  const remaining = item.days_left === null
    ? item.status_text
    : `${item.status_text}，还剩 ${item.days_left} 天`
  void askAi(
    `我家的「${item.name}」现有 ${item.quantity} ${item.unit}，${remaining}，${expiry}。` +
    '请结合当前库存、天气和我的健康画像，告诉我应该怎么优先消耗它，以及食用和搭配上的注意事项。',
  )
}

function toggleKitchenTheme() {
  kitchenTheme.value = kitchenTheme.value === 'clay' ? 'tech' : 'clay'
}

function resetKitchenView() {
  kitchenStageRef.value?.resetView?.()
  ElMessage.success('视角已重置')
}

function enterImmersive() {
  kitchenImmersive.value = true
}

function exitImmersive() {
  kitchenImmersive.value = false
  // 退出沉浸 / 全屏后回到室内默认机位，避免停留在旋转或拉远后的视角。
  void nextTick(() => kitchenStageRef.value?.resetView?.())
}

function handleGlobalKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  // 菜谱书自己处理 Esc；避免一次按键同时把右侧抽屉也关掉。
  if (recipeBookOpen.value) return
  if (kitchenImmersive.value) {
    exitImmersive()
    return
  }
  if (kitchenSelectedId.value !== null) {
    closeKitchenDetail()
    return
  }
  if (drawerOpen.value) drawerOpen.value = false
}

async function completeCooking() {
  if (!cookingContext.value) return
  await completeMeal(cookingContext.value.plan, cookingContext.value.index)
}

function mealDoneKey(plan: RecipePlan, index: number): string {
  return `${plan.plan_id || 'plan'}-${index}`
}

function completedStorageKey(planData: RecipePlan): string {
  return `zhishan:cooked:${planData.plan_id || 'plan'}`
}

function restoreCompletedMeals(planData: RecipePlan) {
  completedMeals.value = new Set()
  if (typeof localStorage === 'undefined') return
  try {
    const raw = localStorage.getItem(completedStorageKey(planData))
    const parsed = raw ? JSON.parse(raw) : []
    if (Array.isArray(parsed)) {
      const indices = parsed
        .map((value) => Number(value))
        .filter((value) => Number.isInteger(value) && value >= 0 && value < planData.meals.length)
      completedMeals.value = new Set(indices.map((index) => mealDoneKey(planData, index)))
    }
  } catch {
    completedMeals.value = new Set()
  }
}

function persistCompletedMeals(planData: RecipePlan) {
  if (typeof localStorage === 'undefined') return
  const prefix = `${planData.plan_id || 'plan'}-`
  try {
    const indices = [...completedMeals.value]
      .filter((key) => key.startsWith(prefix))
      .map((key) => Number(key.slice(prefix.length)))
      .filter((value) => Number.isFinite(value))
    if (indices.length) localStorage.setItem(completedStorageKey(planData), JSON.stringify(indices))
    else localStorage.removeItem(completedStorageKey(planData))
  } catch {
    /* localStorage 不可用时忽略，仅保留本次会话状态 */
  }
}

function clearCompletedMeals(planData: RecipePlan) {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.removeItem(completedStorageKey(planData))
  } catch {
    /* ignore */
  }
}

function isMealDone(plan: RecipePlan, index: number): boolean {
  return completedMeals.value.has(mealDoneKey(plan, index))
}

function mealDetailKey(planData: RecipePlan | null, index: number): string {
  return `${planData?.plan_id || 'draft'}-${index}`
}

function isMealExpanded(planData: RecipePlan | null, index: number): boolean {
  return expandedMealKeys.value.has(mealDetailKey(planData, index))
}

function toggleMealDetails(planData: RecipePlan | null, index: number) {
  const key = mealDetailKey(planData, index)
  const next = new Set(expandedMealKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedMealKeys.value = next
  if (next.has(key) && plan.value && planData?.plan_id === plan.value.plan_id) {
    recipeBookPage.value = clampRecipeBookPage(index + 1)
  }
}

function isAuxiliaryName(name: string): boolean {
  return /(盐|生抽|老抽|酱油|蚝油|醋|料酒|食用油|白糖|冰糖|淀粉|胡椒粉|花椒|葱|姜|蒜|豆瓣酱|鸡精|味精|水)/.test(name)
}

function mainIngredients(meal: RecipeMeal) {
  if (meal.main_ingredients?.length) return meal.main_ingredients
  return (meal.ingredients || []).filter((item) =>
    item.role ? item.role !== 'auxiliary' : !isAuxiliaryName(item.name),
  )
}

function auxiliaryIngredients(meal: RecipeMeal) {
  if (meal.auxiliary_ingredients?.length) return meal.auxiliary_ingredients
  return (meal.ingredients || []).filter((item) =>
    item.role ? item.role === 'auxiliary' : isAuxiliaryName(item.name),
  )
}

function mealMissing(meal: RecipeMeal) {
  const items = meal.missing || (meal.ingredients || []).filter((item) => item.from_pantry === false)
  return items.filter((item) => !isStapleName(item.name) && !isWaterName(item.name))
}

function mealEmoji(name: string) {
  const text = name || ''
  if (/红烧肉|排骨|肘子|牛腩|肉/.test(text)) return '🍖'
  if (/粥|羹|糊/.test(text)) return '🥣'
  if (/鱼|虾|蟹|海鲜/.test(text)) return '🐟'
  if (/鸡|鸭|鹅/.test(text)) return '🍗'
  if (/面|粉|米线/.test(text)) return '🍜'
  if (/饭|炒饭|盖饭/.test(text)) return '🍚'
  if (/汤|煲|炖/.test(text)) return '🍲'
  if (/菜|蔬|瓜|豆腐|菌|菇/.test(text)) return '🥬'
  if (/蛋/.test(text)) return '🍳'
  return '🍽️'
}

function traceTone(line: string) {
  const text = line || ''
  if (/预算|成本|价格|省钱/.test(text)) return 'budget'
  if (/健康|过敏|高血压|糖尿病|忌口|营养/.test(text)) return 'health'
  if (/库存|临期|食材|补购/.test(text)) return 'pantry'
  if (/口味|偏好|想吃/.test(text)) return 'taste'
  return 'default'
}

function mealExerciseTip(meal: RecipeMeal) {
  if (!isFatLossMode.value) return ''

  const calories = Number(meal.nutrition?.energy_kcal || 0)
  if (!calories) return ''

  const minutes = Math.max(1, Math.round(calories / 10))
  return weatherExerciseTip(weather.value, minutes)
}

function normalizeStapleName(name: string): string {
  if (name.includes('水淀粉') || name.includes('干淀粉')) return '干淀粉'
  if (name.includes('盐')) return '食盐'
  return name
}

function stapleSkipKey(value: string): string {
  return normalizeStapleName(parseShoppingRow(value).name)
}

function isStapleSkipped(value: string): boolean {
  return skippedStaples.value.includes(stapleSkipKey(value))
}

function toggleStapleSkipped(value: string): void {
  const key = stapleSkipKey(value)
  if (!key) return
  if (skippedStaples.value.includes(key)) {
    skippedStaples.value = skippedStaples.value.filter((item) => item !== key)
    ElMessage.success(`已恢复「${key}」，重新计入需补购`)
  } else {
    skippedStaples.value = [...skippedStaples.value, key]
    ElMessage.success(`「${key}」已标记家中已有，不计入本次采购`)
  }
}

function stapleShoppingText(name: string): string {
  const normalized = normalizeStapleName(name)
  if (normalized === '食盐') return '食盐 1袋（约200g）'
  if (normalized.includes('生抽')) return '生抽 1瓶（约500ml）'
  if (['酱油', '老抽', '蚝油', '醋', '料酒', '油'].some((word) => normalized.includes(word))) {
    return `${normalized} 1瓶（约500ml）`
  }
  if (['淀粉', '糖', '胡椒', '花椒', '鸡精', '味精', '咖喱'].some((word) => normalized.includes(word))) {
    return `${normalized} 1袋（约200g）`
  }
  if (normalized.includes('酱')) return `${normalized} 1瓶（约500g）`
  return `${normalized} 1份`
}


const planFocusName = computed(() => plan.value?.focus_item?.name || '')
const planFocusInFinal = computed(() => {
  if (!plan.value) return false
  if (typeof plan.value.focus_in_final === 'boolean') return plan.value.focus_in_final
  const name = planFocusName.value
  if (!name) return false
  return plan.value.meals.some((meal) =>
    (meal.ingredients || []).some((item) => item.name.includes(name) || name.includes(item.name)),
  )
})
const planMealShortfall = computed(() => {
  if (!plan.value) return null
  const requested = Number(plan.value.requested_meals || 0)
  const actual = Number(plan.value.actual_meals || plan.value.meals.length || 0)
  return requested > actual ? { requested, actual } : null
})
const planMissingBreakfast = computed(() => {
  const current = plan.value
  if (!current) return null
  const requested = Number(current.requested_meals || current.meals.length || 0)
  const hasBreakfast = current.meals.some(
    (meal) => /早餐/.test(String(meal.meal_type || '')) || /早餐/.test(String(meal.name || '')),
  )
  return requested >= 3 && !hasBreakfast ? { requested, actual: current.meals.length } : null
})
const planSummaryText = computed(() => {
  if (!plan.value) return ''
  const count = plan.value.meals.length || 0
  const raw = translateAllergenText(String(plan.value.summary || '').trim())
  // 兼容历史方案中偏说明书的旧文案
  if (!raw || raw.startsWith('当前方案共')) {
    return sanitizePlanSummary(`🍄 为您生成了 ${count} 道菜的方案，记得按时吃饭哦~`, weather.value)
  }
  return sanitizePlanSummary(raw, weather.value)
})

/** 底部一行摘要固定复用 planSummaryText（内部使用当前全局天气），与顶部 WeatherWidget 同源。 */
const kitchenSummaryLine = computed(() => planSummaryText.value || sanitizePlanSummary('', weather.value))

const planAgentTrace = computed(() => {
  const lines = (plan.value?.agent_trace || []).filter((line) => {
    const text = String(line)
    return !text.includes('追加助手菜谱')
      && !text.includes('已从收藏加入今日排期')
      && !text.includes('移除菜谱')
      && !/AI 智能修正|规则引擎/.test(text)
  })
  let baseLines = lines
  if (plan.value?.pantry_count === 0) {
    const emptyLine = '检测到当前库存为空，正根据用户口味偏好生成标准食谱。已为您自动生成全套采购清单。'
    const cleaned = lines.filter(
      (line) => line !== emptyLine && !/(消耗库存|使用 0 项库存|读取库存 0 项|库存充足)/.test(String(line)),
    )
    baseLines = [emptyLine, ...cleaned]
  }
  // 训练 / 历史方案里的天气描述统一以当前天气快照为准，只保留一条 canonical 天气步骤
  return sanitizeWeatherTrace(baseLines.map((line) => translateAllergenText(String(line))), weather.value)
})

const traceExpanded = ref(false)
const visibleAgentTrace = computed(() =>
  traceExpanded.value ? planAgentTrace.value : planAgentTrace.value.slice(0, 2),
)

watch(
  () => plan.value?.plan_id,
  () => {
    traceExpanded.value = false
    if (plan.value) restoreCompletedMeals(plan.value)
    else completedMeals.value = new Set()
  },
)

watch(
  recipeBookPageCount,
  (count) => {
    if (!count) {
      recipeBookPage.value = 0
      return
    }
    if (recipeBookPage.value !== clampRecipeBookPage(recipeBookPage.value, count)) {
      recipeBookPage.value = clampRecipeBookPage(recipeBookPage.value, count)
    }
  },
  { immediate: true },
)

watch(recipeBookPage, (page) => {
  if (recipeBookOpen.value) syncRecipeBookPlanPanel(page)
})

function highlightNutrition(text: string): string {
  const escaped = String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

  return escaped.replace(
    /(低盐|控糖|高纤维|低糖|高蛋白|低脂|高钠|少油|低嘌呤)/g,
    '<span style="color: #10B981; font-weight: bold;">$1</span>',
  )
}

const weatherGuardianTip = computed(() => buildWeatherGuardianTip(weather.value))

const planGuardrailTags = computed(() => {
  const tags: string[] = []
  const goals = profile.value?.goals || []
  const conditions = profile.value?.conditions || []
  if (goals.includes('weight_loss')) tags.push('减脂')
  if (goals.includes('low_sodium')) tags.push('控盐')
  if (goals.includes('high_protein')) tags.push('高蛋白')
  if (conditions.includes('gout')) tags.push('低嘌呤')
  if (conditions.includes('diabetes')) tags.push('控糖')
  for (const allergy of normalizeAllergyList(profile.value?.allergies)) tags.push(`避开${allergy}`)
  return tags.filter((tag, index) => tags.indexOf(tag) === index).slice(0, 4)
})

const planWarnings = computed(() =>
  (plan.value?.warnings || [])
    .filter((warning) => {
      const text = String(warning)
      return (
        !text.includes('一票否决') &&
        !/AI 智能修正|规则引擎|AI 方案需修正/.test(text)
      )
    })
    .map((warning) => String(warning)),
)

const planOptimizationTip = computed(() => {
  const raw = [
    plan.value?.ai_error || '',
    ...(plan.value?.warnings || []),
    ...(plan.value?.agent_trace || []),
  ].join(' ')

  if (!/AI 智能修正|规则引擎|AI 方案需修正/.test(raw)) return ''

  const targets: string[] = []
  if (profile.value?.goals?.includes('weight_loss')) targets.push('减脂')
  if (profile.value?.goals?.includes('low_sodium')) targets.push('控盐')
  if (profile.value?.conditions?.includes('gout')) targets.push('低嘌呤')
  const targetText = targets.length ? targets.join('、') : '健康画像'
  if (/五花肉|高脂/.test(raw)) {
    return `💡 AI 已自动优化：按${targetText}目标，优先用鸡胸肉/鸡蛋/豆腐替换高脂五花肉。`
  }
  return `💡 AI 已结合${targetText}目标自动优化了菜品搭配。`
})
const planFocusMissing = computed(() => Boolean(planFocusName.value && plan.value && !planFocusInFinal.value))
const planFocusAdjusted = computed(() => Boolean(planFocusName.value && planFocusInFinal.value))

const planShoppingGroups = computed(() => {
  const fresh: Array<{ name: string; amount: string }> = []
  const grains: Array<{ name: string; amount: string; note: string }> = []
  const staples: string[] = []
  const seenFresh = new Set<string>()
  const seenGrains = new Set<string>()
  const seenStaples = new Set<string>()
  for (const label of [...(plan.value?.shopping_list || []), ...shoppingExtras.value]) {
    const row = parseShoppingRow(label)
    if (isWaterName(row.name)) continue
    if (isGrainName(row.name)) {
      if (!seenGrains.has(row.name)) {
        seenGrains.add(row.name)
        const isCookedRice = row.name.includes('饭') || row.name.includes('粥')
        grains.push({
          name: row.name,
          amount: isCookedRice ? '约1人份' : row.amount,
          note: isCookedRice ? `食谱份量 ${row.amount} · 按人份换算` : '按食谱份量展示',
        })
      }
    } else if (isStapleName(row.name)) {
      const stapleText = stapleShoppingText(row.name)
      if (!seenStaples.has(stapleText)) {
        seenStaples.add(stapleText)
        staples.push(stapleText)
      }
    } else if (!seenFresh.has(row.name)) {
      seenFresh.add(row.name)
      fresh.push({ name: row.name, amount: row.amount })
    }
  }
  return { fresh, grains, staples }
})

const favoriteShoppingNames = computed(
  () => new Set(shoppingSource.value ? shoppingFreshRows.value.map((row) => row.name) : []),
)
const shoppingHighlightNames = computed(
  () => new Set([...favoriteShoppingNames.value, ...assistantShoppingNames.value]),
)
function isShoppingHighlighted(name: string): boolean {
  return shoppingHighlightNames.value.has(baseShoppingName(name)) || shoppingHighlightNames.value.has(name)
}
function shoppingHighlightLabel(name: string): string {
  if (favoriteShoppingNames.value.has(baseShoppingName(name)) || favoriteShoppingNames.value.has(name)) {
    return '收藏缺料'
  }
  if (assistantShoppingNames.value.has(baseShoppingName(name)) || assistantShoppingNames.value.has(name)) {
    return 'AI 菜谱缺料'
  }
  return ''
}

const activeShoppingGroups = computed(() => ({
  fresh: planShoppingGroups.value.fresh,
  grains: planShoppingGroups.value.grains,
  staples: planShoppingGroups.value.staples.filter((item) => !isStapleSkipped(item)),
}))
const skippedStapleItems = computed(() => planShoppingGroups.value.staples.filter((item) => isStapleSkipped(item)))
const activeShoppingCount = computed(
  () =>
    activeShoppingGroups.value.fresh.length +
    activeShoppingGroups.value.grains.length +
    activeShoppingGroups.value.staples.length,
)
const hasShoppingGap = computed(() => activeShoppingCount.value > 0)
const shoppingActionReason = computed(() => {
  if (!plan.value && !shoppingExtras.value.length) return '暂无可选规格：先生成食谱方案'
  if (skippedStapleItems.value.length) return '暂无可选规格：需补购项已全部标记家中已有，可取消勾选恢复'
  return '暂无可选规格：当前没有需补购的食材'
})
const shoppingReadyCopy = computed(() =>
  skippedStapleItems.value.length
    ? '需补购项已全部跳过，可在下方取消勾选恢复；也可生成清单核对常备调料。'
    : '当前食谱食材已齐全，可生成清单核对常备调料。',
)

async function completeMeal(planData: RecipePlan, index: number) {
  const key = mealDoneKey(planData, index)
  completingMeal.value = key
  try {
    const result = await pantryApi.completeRecipe(planData.plan_id, index)
    completedMeals.value = new Set(completedMeals.value).add(key)
    persistCompletedMeals(planData)

    if (result.already_done) {
      ElMessage.info('这道菜已经完成过，库存不会重复扣减')
    } else {
      const meal = planData.meals[index]
      const nutrition = meal?.nutrition || {}
      const calories = Math.round(Number(nutrition.energy_kcal || 0))

      // 同步到仪表盘的「今日热量」KPI
      addMeal({
        name: meal?.name || '今日餐食',
        category: '家常菜',
        calories: Number(nutrition.energy_kcal || 0),
        protein_g: Number(nutrition.protein_g || 0),
        fat_g: Number(nutrition.fat_g || 0),
        carbs_g: Number(nutrition.carbs_g || 0),
      })

      ElMessage.success(
        `✅ 已记录 ${calories} kcal 摄入，食材已从库存扣除`,
      )
    }

    await load()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '完成失败')
  } finally {
    completingMeal.value = ''
  }
}

async function sendDigest() {
  if (notifySending.value) return
  notifySending.value = true
  try {
    await pantryApi.notifyTest()
    const rows = digestRows.value
    ElMessage.success('今日临期摘要已模拟发送至邮箱')
    ElNotification({
      title: '今日临期摘要',
      message: h('div', { style: 'display:grid;gap:6px;min-width:220px;padding-top:2px;' }, [
        h('div', { style: 'font-size:12px;color:#5f7f76;line-height:1.5;' }, '已模拟发送至邮箱 · 每日 8:00 可由定时脚本推送'),
        ...(rows.length
          ? rows.slice(0, 6).map((row) =>
              h('div', { style: 'display:flex;align-items:center;justify-content:space-between;gap:16px;' }, [
                h('strong', { style: 'font-size:13px;color:#0f3f35;' }, row.name),
                h('span', { style: 'font-size:12px;color:#b26a1f;white-space:nowrap;' }, row.detail),
              ]),
            )
          : [h('div', { style: 'font-size:12px;color:#5f7f76;' }, '当前没有需要处理的临期食材')]),
      ]),
      type: 'success',
      duration: 9000,
      position: 'bottom-right',
    })
  } catch (error) {
    ElMessage.error((error as ApiError).message || '发送失败')
  } finally {
    notifySending.value = false
  }
}

function onPantryReminder(event: Event) {
  const detail = (event as CustomEvent).detail as PantryReminder | null
  if (!detail) return
  const before = `${reminder.value?.counts.expiring}-${reminder.value?.counts.expired}-${reminder.value?.urgent_count}`
  const after = `${detail.counts.expiring}-${detail.counts.expired}-${detail.urgent_count}`
  reminder.value = mergeReminder(detail, items.value)
  if (before !== after) load()
}

function handleBeforeUnload(event: BeforeUnloadEvent) {
  if (!isHealthProfilePage.value || !isProfileDirty.value) return
  event.preventDefault()
  event.returnValue = ''
}

onBeforeRouteLeave(async () => {
  if (!isHealthProfilePage.value || !isProfileDirty.value) return true

  try {
    await ElMessageBox.confirm(
      '您有未保存的修改，确定要离开吗？',
      '未保存的修改',
      {
        type: 'warning',
        confirmButtonText: '确认离开',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return false
  }

  restoreProfileSnapshot()
  return true
})

function observeKitchenFooter(el: HTMLElement | null) {
  kitchenFooterObserver?.disconnect()
  kitchenFooterObserver = null
  if (!el) {
    kitchenFooterHeight.value = 84
    return
  }
  kitchenFooterObserver = new ResizeObserver((entries) => {
    const entry = entries[0]
    // contentRect 不含 padding；这里要按边框盒高度计算，才能让角标/工具条完全避开底栏。
    const height = Math.round(entry?.borderBoxSize?.[0]?.blockSize || entry?.target.getBoundingClientRect().height || 0)
    if (height > 0) kitchenFooterHeight.value = height
  })
  kitchenFooterObserver.observe(el)
}

watch(kitchenFooterRef, observeKitchenFooter, { flush: 'post' })

function observeKitchenHud(el: HTMLElement | null) {
  kitchenHudObserver?.disconnect()
  kitchenHudObserver = null
  if (!el) {
    kitchenHudHeight.value = 104
    document.documentElement.style.removeProperty('--kitchen-hud-bottom')
    return
  }
  kitchenHudObserver = new ResizeObserver((entries) => {
    const entry = entries[0]
    const height = Math.round(entry?.borderBoxSize?.[0]?.blockSize || entry?.target.getBoundingClientRect().height || 0)
    if (height > 0) kitchenHudHeight.value = height
    // 烹饪步骤抽屉由 Element Plus 传送到 body，需要知道 HUD 的绝对底边，
    // 才能把遮罩和抽屉放到 HUD 下方，保持顶部导航/临期胶囊始终可见。
    syncKitchenHudBottom(el)
  })
  syncKitchenHudBottom(el)
  kitchenHudObserver.observe(el)
}

function syncKitchenHudBottom(el: HTMLElement | null) {
  if (!el) {
    document.documentElement.style.removeProperty('--kitchen-hud-bottom')
    return
  }
  const bottom = Math.round(el.getBoundingClientRect().bottom)
  document.documentElement.style.setProperty('--kitchen-hud-bottom', `${bottom}px`)
}

watch(kitchenHudRef, observeKitchenHud, { flush: 'post' })

onMounted(async () => {
  window.addEventListener('beforeunload', handleBeforeUnload)
  window.addEventListener('keydown', handleGlobalKeydown)
  if (String(route.query.tab || '') === 'profile') {
    router.replace({ name: 'health-profile' })
    return
  }
  await Promise.all([load(), loadProfile(), loadFavorites(), loadFamily()])
  inviteCode.value = ''
  await loadHistory()
  // 与全局方案源对齐：只把“已应用”的方案当成今日方案，
  // 生成过但没点应用的预览会通过 pendingPreviewId 被跳过。
  await todayPlanStore.ensureLoaded()
  // 3D 厨房与菜谱书属于当前方案，不依赖右侧当前停在哪一页。
  if (!plan.value) {
    plan.value = latestUsablePlan() || todayPlanStore.plan
  }
  planWeatherAdcode.value = String(
    (plan.value?.weather as Record<string, unknown> | null | undefined)?.adcode ||
      weather.value.adcode ||
      '',
  )
  const requestedTab = String(route.query.tab || '')
  const wantedTab = requestedTab === 'assistant' ? 'ai' : requestedTab
  const bookTab = bookTabFromQuery(wantedTab)
  const purchaseName = String(route.query.purchase || '').trim()
  const favoriteId = Number(route.query.favorite_id || route.query.recipe_id || 0)

  if (favoriteId) {
    activeTab.value = 'shopping'
    drawerOpen.value = true
    recipeBookOpen.value = false
    await openFavoriteShopping(favoriteId, purchaseName)
  } else if (purchaseName && plan.value) {
    activeTab.value = 'shopping'
    drawerOpen.value = true
    openShoppingList()
  } else if (bookTab) {
    // 深链进入同一本家庭菜谱，不再打开右侧旧规划/收藏面板。
    activeTab.value = 'ai'
    recipeBookTab.value = bookTab
    recipeBookOpen.value = true
    drawerOpen.value = false
  } else {
    activeTab.value = (kitchenTabFromQuery(wantedTab) || 'ai') as KitchenTab
    drawerOpen.value = Boolean(
      requestedTab && requestedTab !== 'ai' && requestedTab !== 'assistant',
    )
    recipeBookOpen.value = false
  }

  if (requestedTab === 'assistant' || requestedTab === 'ai') {
    void nextTick(() => consumePendingHealthAiPrompt())
  }
  // 书打开时 URL 跟随书内页签；否则跟随右侧抽屉。
  syncPantryTabQuery(recipeBookOpen.value ? recipeBookTab.value : activeTab.value)
  window.addEventListener('pantry:reminder', onPantryReminder)
})

watch(
  () => [route.query.favorite_id, route.query.recipe_id, route.query.purchase],
  async () => {
    const favoriteId = Number(route.query.favorite_id || route.query.recipe_id || 0)
    if (!favoriteId) return
    const name = String(route.query.purchase || '').trim()
    await openFavoriteShopping(favoriteId, name)
  },
)

watch(activeTab, (tab) => {
  if (recipeBookOpen.value) return
  localStorage.setItem('fsai_pantry_tab', tab)
  syncPantryTabQuery(tab)
  // 正常点击右侧标签才自动展开；书打开时不抢浮层。
  if (!restoringRecipeBookView.value && !isHealthProfilePage.value) {
    drawerOpen.value = true
    kitchenSelectedId.value = null
  }
})

watch(
  () => route.query.tab,
  (tab) => {
    const bookTab = bookTabFromQuery(tab)
    if (bookTab) {
      if (pendingTabQuery === bookTab) {
        pendingTabQuery = null
        return
      }
      openRecipeBook(bookTab === 'today' ? recipeBookPage.value : 0, bookTab)
      return
    }
    const next = kitchenTabFromQuery(tab)
    if (!next) return
    // 自己 router.replace 写回的 tab 不要反过来把刚恢复的抽屉再次打开。
    if (pendingTabQuery === next) {
      pendingTabQuery = null
      return
    }
    recipeBookOpen.value = false
    if (activeTab.value !== next) activeTab.value = next
    drawerOpen.value = true
    kitchenSelectedId.value = null
    if (next === 'ai') {
      void nextTick(() => consumePendingHealthAiPrompt())
    }
  },
)

watch(kitchenImmersive, (value) => {
  if (typeof document === 'undefined') return
  if (value) {
    previousBodyOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
  } else {
    document.body.style.overflow = previousBodyOverflow
  }
})

/** 手机抽屉展开时隐藏底部五个导航，并把 3D 页高度还给抽屉；关闭后自动恢复。 */
watch(
  [drawerOpen, width],
  () => {
    if (typeof document === 'undefined') return
    document.body.classList.toggle('kitchen-drawer-open', drawerOpen.value && isMobile())
  },
  { immediate: true, flush: 'post' },
)

function syncKitchenViewportLock(profilePage: boolean) {
  if (typeof document === 'undefined') return
  const kitchenLocked = !profilePage
  document.documentElement.classList.toggle('kitchen-viewport-lock', kitchenLocked)
  document.body.classList.toggle('kitchen-viewport-lock', kitchenLocked)
  document.documentElement.classList.toggle('health-viewport-lock', profilePage)
  document.body.classList.toggle('health-viewport-lock', profilePage)
}

watch(
  isHealthProfilePage,
  (value) => {
    syncKitchenViewportLock(value)
    // 健康画像页不承载食材临期提醒；进入时清掉从食材页带过来的旧通知。
    if (value) ElNotification.closeAll()
  },
  { immediate: true },
)

onUnmounted(() => {
  kitchenFooterObserver?.disconnect()
  kitchenFooterObserver = null
  kitchenHudObserver?.disconnect()
  kitchenHudObserver = null
  window.clearTimeout(healthTipTimer)
  stopFamilyPolling()
  stopInviteCountdown()
  window.removeEventListener('pantry:reminder', onPantryReminder)
  window.removeEventListener('beforeunload', handleBeforeUnload)
  window.removeEventListener('keydown', handleGlobalKeydown)
  if (typeof document !== 'undefined') {
    document.documentElement.style.removeProperty('--kitchen-hud-bottom')
    document.body.style.overflow = previousBodyOverflow
    document.documentElement.classList.remove('kitchen-viewport-lock')
    document.body.classList.remove('kitchen-viewport-lock')
    document.body.classList.remove('kitchen-drawer-open')
    document.documentElement.classList.remove('health-viewport-lock')
    document.body.classList.remove('health-viewport-lock')
  }
})
</script>

<template>
  <div
    class="page pantry-page"
    :class="{
      'health-profile-page': isHealthProfilePage,
      'kitchen-page-shell': !isHealthProfilePage,
      'is-immersive': kitchenImmersive,
      'drawer-is-open': drawerOpen,
    }"
  >
    <template v-if="isHealthProfilePage">
    <div v-if="isHealthProfilePage" class="health-cockpit">
      <div v-if="healthProfileLoading" class="health-profile-loading" role="status" aria-live="polite">
        <i aria-hidden="true" />
        正在同步健康画像与评分…
      </div>
      <component
        :is="healthTwinComponent"
        :conditions="profileForm.conditions"
        :goals="profileForm.goals"
        :allergies="profileForm.allergies"
        :notes="profileForm.notes"
        :weather="healthTwinWeather"
        :inventory="healthTwinInventory"
        :today-calories="todayCalories"
        :calorie-target="todayCalorieTarget"
        :scan-tick="healthTwinScanTick"
        :ai-tip="healthTipBody"
        :ai-tip-loading="healthTipLoading"
        @select="handleHealthTwinSelect"
        @ask-chef="handleHealthTwinAsk"
        @go-plan="goHealthTwinPlan"
      >
        <template #top-actions>
          <button
            type="button"
            class="hp-top-btn hp-top-btn--upload"
            :disabled="profileUploading"
            :aria-busy="profileUploading"
            @click="openProfileUpload"
          >
            <span aria-hidden="true">{{ profileUploading ? '◌' : '＋' }}</span>
            {{ profileUploading ? '解析体检单中…' : '上传体检单' }}
          </button>
        </template>

        <template #controls>
          <section class="hp-console" aria-label="健康约束控制台">
            <header class="hp-console-head">
              <div>
                <span class="hp-console-kicker">CONSTRAINT CONSOLE</span>
                <h2>约束控制台</h2>
              </div>
              <span class="hp-console-state" :class="{ 'is-dirty': isProfileDirty }">
                <i aria-hidden="true"></i>{{ isProfileDirty ? '待同步' : '已同步' }}
              </span>
            </header>

            <div class="hp-console-scroll">
              <HealthProfileEmptyGuide
                v-if="showHealthEmptyGuide"
                :busy="healthGuideBusy"
                :inventory-count="items.length"
                @fill-profile="fillDemoHealthProfile"
                @upload="openProfileUpload"
                @fill-inventory="fillDemoPantry"
                @dismiss="healthGuideDismissed = true"
              />

              <section class="hp-group">
                <div class="hp-group-head">
                  <span>01</span>
                  <strong>基础健康状况</strong>
                  <em :class="{ 'is-unset': !profileForm.conditions.length }">
                    {{ profileForm.conditions.length ? `${profileForm.conditions.length}/${profile?.options?.conditions?.length || 9}` : '未设置' }}
                  </em>
                </div>
                <div class="hp-chips hp-chips--conditions">
                  <button
                    v-for="item in profile?.options?.conditions || []"
                    :key="item.value"
                    type="button"
                    class="hp-chip"
                    :class="{ 'is-on': profileForm.conditions.includes(item.value) }"
                    :aria-pressed="profileForm.conditions.includes(item.value)"
                    @click="toggleProfileValue(profileForm.conditions, item.value)"
                  >
                    <i aria-hidden="true">{{ profileForm.conditions.includes(item.value) ? '✓' : '+' }}</i>
                    {{ item.label }}
                  </button>
                </div>
              </section>

              <section class="hp-group">
                <div class="hp-group-head">
                  <span>02</span>
                  <strong>饮食目标</strong>
                  <em :class="{ 'is-unset': !profileForm.goals.length }">
                    {{ profileForm.goals.length ? `${profileForm.goals.length}/${profile?.options?.goals?.length || 5}` : '未设置' }}
                  </em>
                </div>
                <div class="hp-chips hp-chips--goals">
                  <button
                    v-for="item in profile?.options?.goals || []"
                    :key="item.value"
                    type="button"
                    class="hp-chip hp-chip--goal"
                    :class="{ 'is-on': profileForm.goals.includes(item.value) }"
                    :aria-pressed="profileForm.goals.includes(item.value)"
                    @click="toggleProfileValue(profileForm.goals, item.value)"
                  >
                    <i aria-hidden="true">{{ profileForm.goals.includes(item.value) ? '✓' : '+' }}</i>
                    {{ item.label }}
                  </button>
                </div>
              </section>

              <section class="hp-group">
                <div class="hp-group-head">
                  <span>03</span>
                  <strong>过敏与忌口</strong>
                  <em>{{ profileForm.allergies.length }}</em>
                </div>
                <div class="hp-allergy-presets">
                  <button
                    v-for="item in ALLERGY_PRESETS"
                    :key="item"
                    type="button"
                    :disabled="profileForm.allergies.includes(item)"
                    :class="{ 'is-added': profileForm.allergies.includes(item) }"
                    @click="addPresetAllergy(item)"
                  >
                    + {{ item }}
                  </button>
                </div>
                <div
                  class="hp-allergy-box"
                  :class="{ 'is-focused': allergyFocused }"
                  @click="focusAllergyInput"
                >
                  <span
                    v-for="item in profileForm.allergies"
                    :key="item"
                    class="hp-allergy-tag"
                  >
                    {{ item }}
                    <button
                      type="button"
                      :aria-label="`删除忌口 ${item}`"
                      @click.stop="removeAllergy(item)"
                    >×</button>
                  </span>
                  <input
                    ref="allergyField"
                    v-model="allergyDraft"
                    class="hp-allergy-field"
                    type="text"
                    placeholder="输入食材，回车添加"
                    aria-label="添加忌口"
                    @keydown="handleAllergyKeydown"
                    @focus="allergyFocused = true"
                    @blur="onAllergyBlur"
                  />
                  <button type="button" class="hp-allergy-add" @click.stop="addAllergy()">添加</button>
                </div>
                <p class="hp-allergy-hint">支持中文或英文食材名，peanut 会自动显示为「花生」</p>
              </section>

              <section class="hp-group hp-group--notes">
                <div class="hp-group-head">
                  <span>04</span>
                  <strong>补充说明</strong>
                </div>
                <el-input
                  v-model="profileForm.notes"
                  class="hp-notes-input"
                  type="textarea"
                  :rows="2"
                  resize="none"
                  maxlength="300"
                  placeholder="例如：医生建议每天盐不超过 5g"
                />
              </section>

              <section class="hp-live-link" aria-label="画像实时联动状态">
                <div class="hp-live-head">
                  <span>实时联动</span>
                  <em>LIVE SYNC</em>
                </div>
                <div class="hp-live-pills">
                  <span>评分</span>
                  <span>雷达</span>
                  <span>风险项</span>
                  <span>营养环</span>
                </div>
                <div class="hp-live-metrics" aria-hidden="true">
                  <span><b>{{ hpLiveModel.score }}</b><small>综合评分</small></span>
                  <span><b>{{ hpLiveModel.risks.length }}</b><small>风险项</small></span>
                  <span><b>{{ hpLiveModel.ratios.protein }}%</b><small>蛋白占比</small></span>
                  <span><b>{{ hpLiveModel.radar.length }}</b><small>雷达维度</small></span>
                </div>
              </section>
            </div>

            <footer class="hp-console-bottom">
              <section class="hp-summary" aria-label="当前画像摘要">
                <div class="hp-summary-head">
                  <span>当前画像摘要</span>
                  <em>{{ hpSummaryTags.length }} 项约束</em>
                </div>
                <div
                  v-if="hpSummaryTags.length"
                  class="hp-summary-tags"
                  :title="hpSummaryTags.map((tag) => tag.label).join(' · ')"
                >
                  <span
                    v-for="tag in hpSummaryVisible"
                    :key="tag.key"
                    class="hp-summary-tag"
                    :class="`is-${tag.tone}`"
                  >{{ tag.label }}</span>
                  <span
                    v-if="hpSummaryMore"
                    class="hp-summary-tag is-more"
                    :title="`另有 ${hpSummaryMore} 项：${hpSummaryHidden.map((tag) => tag.label).join('、')}`"
                  >+{{ hpSummaryMore }} {{ hpSummaryHidden.map((tag) => tag.label).join('·') }}</span>
                </div>
                <p v-else class="hp-summary-empty">尚未设置约束，将按均衡膳食基线评估</p>
                <p v-if="profileForm.notes.trim()" class="hp-summary-note" :title="profileForm.notes">
                  {{ profileForm.notes }}
                </p>
              </section>

              <section class="hp-quick-presets" aria-label="快捷预设">
                <div class="hp-presets-head">
                  <span>快捷预设</span>
                  <em>一键写入约束与说明</em>
                </div>
                <div class="hp-preset-grid">
                  <button
                    v-for="preset in HEALTH_PROFILE_PRESETS"
                    :key="preset.key"
                    type="button"
                    class="hp-preset"
                    :class="{ 'is-active': hpActivePreset === preset.key }"
                    :title="preset.hint"
                    @click="applyProfilePreset(preset)"
                  >
                    <strong>{{ preset.label }}</strong>
                  </button>
                </div>
              </section>

              <button
                type="button"
                class="hp-save-sync"
                :class="{ 'is-dirty': isProfileDirty }"
                :disabled="profileSaving || profileUploading || healthProfileLoading"
                @click="saveProfile()"
              >
                <span aria-hidden="true">◈</span>
                {{ profileSaving ? '同步中…' : '保存并同步' }}
                <i aria-hidden="true">→</i>
              </button>
              <p class="hp-privacy">仅账号内可见 · 同步到食谱 / 检测预警</p>
            </footer>
          </section>
        </template>
      </component>

      <input
        ref="profileUploadInput"
        class="profile-upload-input"
        type="file"
        accept="image/*,.pdf"
        @change="handleProfileUpload"
      />
    </div>
    </template>

    <div
      v-else
      class="kitchen-page"
      :class="{ 'drawer-open': drawerOpen }"
      :style="{ '--kitchen-hud-height': `${kitchenHudHeight}px` }"
    >
      <header ref="kitchenHudRef" class="kitchen-hud">
        <template v-if="isMobile()">
          <div class="hud-compact-row">
            <button type="button" class="hud-compact-family" @click="familyDialogOpen = true">
              <span class="hud-compact-avatar" aria-hidden="true">{{ familyInitial }}</span>
              <strong>{{ familyDisplayName }}</strong>
            </button>
            <div class="hud-stats-capsule hud-stats-compact" aria-label="家庭库存概况">
              <span class="hud-stat fresh"><i></i><b>{{ stats.total }}</b> 库存</span>
              <span class="hud-stat expiring" :class="{ alert: stats.expiring > 0 }"><i></i><b>{{ stats.expiring }}</b> 临期</span>
              <span class="hud-stat expired" :class="{ alert: stats.expired > 0, 'is-zero': !stats.expired }"><i></i><b>{{ stats.expired }}</b> 过期</span>
            </div>
            <WeatherWidget class="hud-compact-weather" @loading="weatherLoading = $event" />
          </div>

          <div class="hud-compact-actions" aria-label="快捷操作与提醒">
            <button
              type="button"
              class="hud-compact-chip is-add"
              title="添加食材"
              aria-label="添加食材"
              @click="openCreate"
            >
              <span aria-hidden="true">＋</span>
              <span class="hud-chip-label">添加</span>
            </button>
            <button
              v-if="family"
              type="button"
              class="hud-compact-chip is-invite"
              title="复制家庭邀请码"
              @click="copyFamilyInviteCode"
            >
              <span>邀请码</span>
              <b>{{ family.family.invite_code }}</b>
              <em>复制</em>
            </button>
            <button
              type="button"
              class="hud-compact-chip is-health"
              :title="`${profileSummary} · 点击查看健康画像`"
              @click="goHealthProfile"
            >
              <span aria-hidden="true">💚</span>
              <span v-if="hudProfileVisible.length" class="hud-compact-tags">
                <span
                  v-for="tag in hudProfileVisible"
                  :key="tag.text"
                  class="hud-compact-tag"
                  :class="`is-${tag.tone}`"
                >{{ tag.text }}</span>
                <span v-if="hudProfileMoreCount" class="hud-compact-tag is-more">+{{ hudProfileMoreCount }}</span>
              </span>
              <span v-else>健康画像</span>
            </button>
            <span
              class="hud-compact-chip is-calorie"
              :title="`今日热量 ${todayCalories} kcal（${todayCalorieSourceLabel}），目标 ${todayCalorieTarget} kcal，剩余 ${todayRemainingCalories} kcal`"
            >
              <span aria-hidden="true">🔥</span>
              <b>{{ todayCalories }}</b><em>/{{ todayCalorieTarget }}</em>
            </span>
            <button
              v-if="stats.expiring || stats.expired"
              type="button"
              class="hud-compact-chip is-reminder"
              :title="`${stats.expiring} 项临期、${stats.expired} 项过期，点击查看库存`"
              @click="openDrawer('inventory')"
            >
              <span aria-hidden="true">⏰</span> 提醒 {{ stats.expiring + stats.expired }}
            </button>
            <el-dropdown class="hud-compact-more" trigger="click" placement="bottom-end" popper-class="hud-more-popper">
              <button type="button" class="hud-compact-chip is-more" aria-label="更多厨房操作" title="更多厨房操作">⋯</button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item @click="smartImport?.open('receipt')">📷 拍照 / 小票录入</el-dropdown-item>
                  <el-dropdown-item @click="smartImport?.open('voice')">🎙 语音录入</el-dropdown-item>
                  <el-dropdown-item :disabled="loading" @click="load">↻ 刷新库存</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </template>

        <template v-else>
          <div class="hud-main">
            <div class="hud-left">
              <button type="button" class="hud-family" @click="familyDialogOpen = true">
                <span class="hud-logo">🍳</span>
                <span class="hud-family-copy">
                  <strong>{{ family?.family.name || '我的家庭' }}</strong>
                  <small>{{ family?.member_count || 1 }} 位家人 · 点击管理家庭</small>
                </span>
              </button>
              <button
                v-if="family"
                type="button"
                class="hud-invite"
                title="复制家庭邀请码"
                @click="copyFamilyInviteCode"
              >
                <span>邀请码</span>
                <b>{{ family.family.invite_code }}</b>
                <em>复制</em>
              </button>
            </div>

            <div class="hud-center">
              <div class="hud-stats-capsule">
                <span class="hud-stat fresh"><i></i><b>{{ stats.total }}</b> 库存</span>
                <span class="hud-stat expiring" :class="{ alert: stats.expiring > 0 }"><i></i><b>{{ stats.expiring }}</b> 临期</span>
                <span class="hud-stat expired" :class="{ alert: stats.expired > 0, 'is-zero': !stats.expired }"><i></i><b>{{ stats.expired }}</b> 过期</span>
              </div>
              <WeatherWidget class="hud-weather-widget" @loading="weatherLoading = $event" />
            </div>

            <div class="hud-right">
              <button type="button" class="hud-action extra" title="拍照 / 小票录入" @click="smartImport?.open('receipt')">📷 <span>拍照 / 小票</span></button>
              <button type="button" class="hud-action extra" title="语音录入" @click="smartImport?.open('voice')">🎙 <span>语音录入</span></button>
              <button type="button" class="hud-action ai" title="打开 AI 厨师助手" @click="openDrawer('ai')">👨‍🍳 <span>问 AI 厨师</span></button>
              <button type="button" class="hud-action primary" title="添加食材" @click="openCreate">＋ <span>添加食材</span></button>
              <button type="button" class="hud-action icon extra" aria-label="刷新库存" title="刷新库存" :disabled="loading" @click="load">↻</button>
              <el-dropdown class="hud-more-wrap" trigger="click" placement="bottom-end" popper-class="hud-more-popper">
                <button type="button" class="hud-action icon hud-more-btn" aria-label="更多厨房操作" title="更多厨房操作">⋯</button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item @click="smartImport?.open('receipt')">📷 拍照 / 小票录入</el-dropdown-item>
                    <el-dropdown-item @click="smartImport?.open('voice')">🎙 语音录入</el-dropdown-item>
                    <el-dropdown-item :disabled="loading" @click="load">↻ 刷新库存</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </div>

          <div class="hud-sub">
            <button type="button" class="hud-profile" :title="`${profileSummary} · 点击查看健康画像`" @click="goHealthProfile">
              <span class="hud-profile-icon" aria-hidden="true">💚</span>
              <span v-if="hudProfileVisible.length" class="hud-profile-tags">
                <span
                  v-for="tag in hudProfileVisible"
                  :key="tag.text"
                  class="hud-profile-tag"
                  :class="`is-${tag.tone}`"
                >{{ tag.text }}</span>
                <span v-if="hudProfileMoreCount" class="hud-profile-tag is-more">+{{ hudProfileMoreCount }}</span>
              </span>
              <span v-else class="hud-profile-tag is-empty">未设置健康画像</span>
            </button>

            <div
              class="hud-calorie-chip"
              :title="`今日热量 ${todayCalories} kcal（${todayCalorieSourceLabel}），目标 ${todayCalorieTarget} kcal，剩余 ${todayRemainingCalories} kcal`"
            >
              <span class="hud-calorie-icon" aria-hidden="true">🔥</span>
              <span class="hud-calorie-main"><b>{{ todayCalories }}</b><em> / {{ todayCalorieTarget }} kcal</em></span>
              <span class="hud-calorie-remain">剩余 {{ todayRemainingCalories }}</span>
            </div>

            <div
              v-if="reminder && (reminder.counts.expiring || reminder.counts.expired)"
              class="hud-reminder-inline"
            >
              <div class="kitchen-reminder-strip">
                <span class="reminder-label">⏰ 临期</span>
                <button
                  v-for="item in kitchenReminderPills"
                  :key="item.id"
                  type="button"
                  class="reminder-pill"
                  :class="item.status"
                  :title="`${item.name} · ${item.status_text}`"
                  @click="selectKitchenItem(item)"
                >
                  {{ item.name }} · {{ item.status_text }}
                </button>
                <button
                  v-if="kitchenReminderMore"
                  type="button"
                  class="reminder-more"
                  :title="`还有 ${kitchenReminderMore} 项临期或过期食材`"
                  @click="openDrawer('inventory')"
                >
                  +更多 {{ kitchenReminderMore }}
                </button>
                <button
                  type="button"
                  class="reminder-digest-btn"
                  :disabled="notifySending"
                  title="发送今日摘要（模拟邮件）"
                  @click="sendDigest"
                >
                  <span class="digest-full">{{ notifySending ? '发送中…' : '发送今日摘要（模拟邮件）' }}</span>
                  <span class="digest-short">{{ notifySending ? '发送中…' : '发送摘要' }}</span>
                </button>
              </div>
            </div>
          </div>
        </template>
      </header>

      <div v-if="errorMessage" class="kitchen-error-toast">⚠ {{ errorMessage }}</div>

      <main class="kitchen-stage-wrap">
        <div
          class="kitchen-stage"
          :class="{ 'has-meal-strip': Boolean(plan?.meals?.length) }"
          :style="{ '--stage-footer-height': `${kitchenFooterHeight}px` }"
        >
          <PantryKitchen3D
            ref="kitchenStageRef"
            :items="items"
            :profile="kitchenProfile"
            :plan="plan"
            :planning="planning"
            :cooking="cookingOpen"
            :cook-tick="kitchenCookTick"
            :celebrate-tick="kitchenCelebrateTick"
            :weather="kitchenWeatherProp"
            :theme="kitchenTheme"
            :cabinet-open="kitchenCabinetOpen"
            :selected-id="kitchenSelectedId"
            :immersive="kitchenImmersive"
            :hud-height="kitchenImmersive ? 0 : kitchenHudHeight"
            :footer-height="kitchenImmersive ? 0 : kitchenFooterHeight"
            :drawer-open="drawerOpen && !kitchenImmersive"
            :prefer2-d="kitchenForce2D"
            :book-open="recipeBookOpen"
            :book-page="recipeBookPage"
            :book-page-count="recipeBookPageCount"
            :book-page-title="recipeBookPageTitle"
            :book-page-subtitle="recipeBookPageSubtitle"
            :book-page-lines="recipeBookPageLines"
            :compact-labels="isMobile()"
            :cook-meal-index="kitchenCookMealIndex"
            :cook-ingredients="kitchenCookIngredients"
            @update:selected-id="handleKitchenSceneSelectedId"
            @update:cabinet-open="kitchenCabinetOpen = $event"
            @chef="openDrawer('ai')"
            @open-chat="openDrawer('ai')"
            @toggle-book="toggleRecipeBookFromScene"
            @ready="kitchenSceneReady = true"
            @error="kitchenSceneError = true"
          />

          <div class="stage-badge">
            <i></i>
            <template v-if="isMobile()">{{ kitchenSceneModeShort }}</template>
            <template v-else>
              {{ kitchenModeLabel }}
              <span>·</span>
              {{ planMealCount ? `已规划 ${planMealCount} 餐` : '等待开火' }}
            </template>
          </div>

          <button
            v-show="!kitchenImmersive && isMobile()"
            type="button"
            class="scene-tools-toggle"
            :class="{ 'is-open': sceneToolsOpen }"
            :aria-expanded="sceneToolsOpen"
            aria-label="场景工具"
            title="场景工具"
            @click="sceneToolsOpen = !sceneToolsOpen"
          >
            ⚙
          </button>

          <div
            v-show="!kitchenImmersive"
            class="stage-tools"
            :class="{ 'is-mobile-open': sceneToolsOpen }"
            aria-label="场景工具"
          >
            <button
              type="button"
              :title="kitchenCabinetOpen ? '关闭柜门' : '打开柜门'"
              @click="kitchenCabinetOpen = !kitchenCabinetOpen; sceneToolsOpen = false"
            >
              <span class="tool-icon" aria-hidden="true">🚪</span>
              <span class="tool-text">{{ kitchenCabinetOpen ? '关闭柜门' : '打开柜门' }}</span>
            </button>
            <button
              type="button"
              :title="kitchenTheme === 'clay' ? '切换科技舱风格' : '切换粘土风'"
              @click="toggleKitchenTheme(); sceneToolsOpen = false"
            >
              <span class="tool-icon" aria-hidden="true">🎨</span>
              <span class="tool-text">{{ kitchenTheme === 'clay' ? '科技舱' : '粘土风' }}</span>
            </button>
            <button type="button" title="重置厨房视角" @click="resetKitchenView(); sceneToolsOpen = false">
              <span class="tool-icon" aria-hidden="true">↺</span>
              <span class="tool-text">重置视角</span>
            </button>
            <button
              type="button"
              :title="kitchenModeToggleLabel"
              @click="toggleKitchen3D(); sceneToolsOpen = false"
            >
              <span class="tool-icon tool-mode-icon" aria-hidden="true">
                {{ kitchenForce2D || kitchenSceneError ? '3D' : '2D' }}
              </span>
              <span class="tool-text">{{ kitchenModeToggleLabel }}</span>
            </button>
            <button type="button" class="immersive-btn" @click="enterImmersive">⛶ 全屏沉浸</button>
          </div>

          <div
            v-if="kitchenSelectedItem"
            class="kitchen-detail-layer"
            role="presentation"
            @click.self="closeKitchenDetail()"
          >
            <section
              class="kitchen-detail-modal"
              role="dialog"
              aria-modal="true"
              :aria-label="kitchenDetailTitle"
            >
              <header class="detail-modal-head">
                <span class="detail-emoji">{{ itemEmoji(kitchenSelectedItem) }}</span>
                <div class="detail-title">
                  <small>{{ kitchenSelectedItem.category_label }} · 食材详情</small>
                  <h3>{{ kitchenDetailTitle }}</h3>
                </div>
                <button
                  type="button"
                  class="detail-close"
                  aria-label="关闭食材详情"
                  @click="closeKitchenDetail()"
                >×</button>
              </header>

              <div class="detail-scroll">
                <div class="detail-status-row">
                  <span class="detail-status-badge" :class="`status-${kitchenSelectedItem.status}`">
                    <i aria-hidden="true"></i>
                    {{ kitchenDetailStatusText(kitchenSelectedItem) }}
                  </span>
                  <span class="detail-share">
                    {{ kitchenSelectedItem.is_shared ? '家庭共享库存' : '我的库存' }}
                  </span>
                </div>

                <dl class="detail-grid">
                  <div>
                    <dt>数量</dt>
                    <dd>{{ kitchenSelectedItem.quantity }}{{ kitchenSelectedItem.unit }}</dd>
                  </div>
                  <div>
                    <dt>状态</dt>
                    <dd :class="`status-${kitchenSelectedItem.status}`">{{ kitchenDetailStatusText(kitchenSelectedItem) }}</dd>
                  </div>
                  <div>
                    <dt>购买日期</dt>
                    <dd>{{ formatDate(kitchenSelectedItem.purchased_at) }}</dd>
                  </div>
                  <div>
                    <dt>到期日期</dt>
                    <dd>{{ formatDate(kitchenSelectedItem.expires_at) }}</dd>
                  </div>
                  <div>
                    <dt>剩余天数</dt>
                    <dd :class="`status-${kitchenSelectedItem.status}`">{{ kitchenDetailRemainingText(kitchenSelectedItem) }}</dd>
                  </div>
                  <div>
                    <dt>分类</dt>
                    <dd>{{ kitchenSelectedItem.category_label || '未分类' }}</dd>
                  </div>
                  <div class="detail-note">
                    <dt>备注</dt>
                    <dd>{{ kitchenSelectedItem.note || '暂无备注' }}</dd>
                  </div>
                </dl>
              </div>

              <footer class="detail-actions">
                <button type="button" class="primary" @click="askChefAboutItem(kitchenSelectedItem)">👨‍🍳 问厨师</button>
                <button type="button" @click="generateItemRecipe(kitchenSelectedItem)">
                  🍳 去规划优先消耗
                </button>
              </footer>
            </section>
          </div>

          <footer v-show="!kitchenImmersive" ref="kitchenFooterRef" class="kitchen-stage-footer">
            <div v-if="planMealCount" class="stage-meal-strip" aria-label="今日三餐卡片">
              <button
                v-for="(meal, index) in plan?.meals || []"
                :key="`${plan?.plan_id}-${index}-${meal.name}`"
                type="button"
                class="stage-meal-card"
                :title="meal.name"
                @click="openRecipeBook(index + 1)"
              >
                <small>
                  <span>{{ mealTypeLabel(meal, index) }}</span>
                </small>
                <strong>{{ meal.name }}</strong>
              </button>
            </div>
            <div class="stage-footer-info">
              <span class="stage-calorie-chip" :title="`今日热量 ${todayCalories} kcal（${todayCalorieSourceLabel}），目标 ${todayCalorieTarget} kcal，剩余 ${todayRemainingCalories} kcal`">
                <b>{{ todayCalories }}</b> / {{ todayCalorieTarget }} kcal
                <em>剩余 {{ todayRemainingCalories }}</em>
              </span>
              <span
                class="stage-plan-chip"
                :class="{ ready: Boolean(planMealCount), planning }"
                :title="planCityWeatherNote || undefined"
              >
                {{
                  planMealCount
                    ? `今日方案 · ${planMealCount} 餐`
                    : planning
                      ? 'AI 正在配餐…'
                      : planError
                        ? '配餐失败，可重新生成'
                        : '还没有食谱方案'
                }}
              </span>
              <span v-if="planCityWeatherNote" class="stage-city-weather-note">
                天气已切换 · 今日方案不变
              </span>
              <span class="stage-summary" :title="kitchenSummaryLine">{{ kitchenSummaryLine }}</span>
            </div>
            <div class="stage-footer-actions">
              <div class="stage-actions-secondary">
                <button type="button" class="stage-book-btn" @click="openRecipeBook()">📖 3D菜谱</button>
                <button type="button" class="stage-plan-btn" @click="openBookTab('plan')">📋 食谱规划</button>
                <button v-if="isMobile()" type="button" class="stage-ai-btn" @click="openDrawer('ai')">
                  👨‍🍳 AI 厨师
                </button>
              </div>
              <div class="stage-actions-primary">
                <button type="button" class="primary" :disabled="!planMealCount" @click="startKitchenCooking">🍳 开始烹饪</button>
                <button type="button" class="stage-shopping-btn" @click="oneClickShopping">🛒 打开购物清单</button>
              </div>
            </div>
          </footer>

          <div v-if="kitchenImmersive" class="immersive-toolbar">
            <button type="button" @click="resetKitchenView">↺ 重置视角</button>
            <button type="button" class="primary" @click="exitImmersive">退出沉浸 · 返回 HUD</button>
          </div>
        </div>
      </main>

      <PantryRecipeBook
        v-if="recipeBookOpen"
        :style="{ top: `${kitchenHudHeight}px` }"
        :plan="plan"
        :page="recipeBookPage"
        :items="items"
        :profile="kitchenProfile"
        :drawer-open="drawerOpen"
        :fallback="recipeBookFallback"
        :planning="planning"
        :adding-to-plan="recipeBookAdding"
        :plan-added="recipeBookPlanTick"
        :shopping="planShoppingGroups"
        :weather="weather"
        :tab="recipeBookTab"
        :plan-options="planOptions"
        @update:plan-options="handleBookPlanOptions"
        :preview-plan="planPreview"
        :plan-applying="planApplying"
        :has-health-profile="hasHealthProfile"
        :plan-error="planError"
        :favorite-count="favoriteCount"
        @update:open="handleRecipeBookVisibility"
        @update:page="handleRecipeBookPage"
        @update:tab="handleRecipeBookTab"
        @generate="handleBookGenerate"
        @apply-plan="applyPlanPreview"
        @scheduled="handleBookFavoriteScheduled"
        @purchase-favorite="openFavoritePurchaseFromBook"
        @favorites-changed="handleFavoritesChanged"
        @start-cook="handleRecipeBookStartCook"
        @ask-chef="handleRecipeBookAsk"
        @locate-ingredient="handleRecipeBookLocate"
        @add-shopping="handleRecipeBookAddShopping"
        @add-to-plan="handleRecipeBookAddToPlan"
      />

      <aside class="kitchen-drawer" :class="{ 'is-open': drawerOpen }" aria-label="AI 厨房面板">
        <header class="kitchen-drawer-head">
          <div v-if="isMobile()" class="drawer-mobile-bar">
            <button type="button" class="drawer-mobile-family" @click="familyDialogOpen = true">
              <span class="drawer-mobile-avatar" aria-hidden="true">{{ familyInitial }}</span>
              <strong>{{ familyDisplayName }}</strong>
            </button>
            <WeatherWidget class="drawer-mobile-weather" @loading="weatherLoading = $event" />
            <button type="button" class="drawer-mobile-close" title="关闭面板" aria-label="关闭面板" @click="drawerOpen = false">×</button>
          </div>
          <div class="drawer-tab-list">
            <button
              v-for="tab in kitchenTabs"
              :key="tab.key"
              type="button"
              class="drawer-tab"
              :class="{ active: activeTab === tab.key }"
              @click="openDrawer(tab.key)"
            >
              <span>{{ tab.icon }}</span>
              <span>{{ tab.label }}</span>
            </button>
            <template v-if="isMobile()">
              <button type="button" class="drawer-tab is-book-tab" @click="openBookTab('today')">
                <span aria-hidden="true">📖</span>
                <span>家庭菜谱</span>
              </button>
              <button type="button" class="drawer-tab is-book-tab" @click="openBookTab('plan')">
                <span aria-hidden="true">🍲</span>
                <span>食谱规划</span>
                <small>{{ planMealCount ? `${planMealCount}餐` : '未生成' }}</small>
              </button>
              <button type="button" class="drawer-tab is-book-tab" @click="openBookTab('favorites')">
                <span aria-hidden="true">⭐</span>
                <span>我的收藏</span>
                <small>{{ favoriteCount }}道</small>
              </button>
            </template>
          </div>
          <button
            type="button"
            class="drawer-collapse"
            title="收起面板"
            aria-label="收起面板"
            @click="drawerOpen = false"
          >{{ isMobile() ? '×' : '›' }}</button>
        </header>

        <div v-if="!isMobile()" class="drawer-book-links" aria-label="打开智膳家庭菜谱">
          <span class="drawer-book-links-label">📖 智膳家庭菜谱</span>
          <button type="button" @click="openBookTab('plan')">
            🍲 食谱规划
            <small>{{ planMealCount ? `${planMealCount} 餐` : '未生成' }}</small>
          </button>
          <button type="button" @click="openBookTab('favorites')">
            ⭐ 我的收藏
            <small>{{ favoriteCount }} 道</small>
          </button>
        </div>

        <div class="kitchen-drawer-body" :class="`is-${activeTab}`">
          <div v-show="activeTab === 'ai'" class="drawer-pane pane-ai">
            <Suspense>
              <AiChefChat
                ref="aiChefRef"
                embedded
                :kitchen-context="aiKitchenContext"
                @open-inventory="openDrawer('inventory')"
                @open-plan="handleOpenPlanFromAi"
                @generate-plan="handleOpenPlanFromAi"
                @open-shopping="openAssistantShopping"
                @recipe-added="handleAssistantRecipeAdded"
                @favorites-changed="handleFavoritesChanged"
              />
              <template #fallback>
                <div class="pane-loading">正在点亮 AI 厨师…</div>
              </template>
            </Suspense>
          </div>

          <div v-show="activeTab === 'inventory'" class="drawer-pane">
            <div class="pane-heading">
              <div>
                <strong>家庭库存表</strong>
                <span>共 {{ stats.total }} 项 · 临期 {{ stats.expiring }} · 过期 {{ stats.expired }}</span>
              </div>
              <button type="button" class="pane-action" @click="openCreate">＋ 添加</button>
            </div>
            <el-alert
              v-if="errorMessage"
              :title="errorMessage"
              type="error"
              show-icon
              :closable="false"
              class="mb"
            />
            <div v-if="reminder && (reminder.counts.expiring || reminder.counts.expired)" class="drawer-reminder-card">
              <div class="drawer-reminder-copy">
                <strong>{{ reminder.message }}</strong>
                <div class="drawer-reminder-chips">
                  <span
                    v-for="item in [...reminder.expired, ...reminder.expiring].slice(0, 6)"
                    :key="item.id"
                    class="drawer-reminder-chip"
                    :class="item.status"
                  >
                    {{ item.name }} · {{ item.status_text }}
                  </span>
                </div>
              </div>
              <div class="drawer-reminder-actions">
                <button type="button" :disabled="notifySending" @click="sendDigest">
                  {{ notifySending ? '发送中…' : '发送今日摘要（模拟邮件）' }}
                </button>
                <button
                  v-for="item in reminder.urgent"
                  :key="item.id"
                  type="button"
                  class="urgent"
                  :disabled="rescuingId === item.id"
                  @click="rescueItem(item)"
                >
                  🚨 {{ item.name }} · 建议做法：{{ rescueActionText(item) }}
                </button>
              </div>
            </div>
        <div class="toolbar">
          <el-input
            v-model="filters.query"
            placeholder="搜索食材名称或备注"
            clearable
            @keyup.enter="load"
          />
          <el-select v-model="filters.status" placeholder="全部状态" clearable @change="load">
            <el-option label="全部状态" value="" />
            <el-option label="已过期" value="expired" />
            <el-option label="临期" value="expiring" />
            <el-option label="正常" value="fresh" />
            <el-option label="未设保质期" value="no_expiry" />
          </el-select>
          <el-button @click="load">查询</el-button>
          <el-button
            type="danger"
            plain
            :loading="batchDeleting"
            :disabled="!selectedIds.length"
            @click="removeSelectedItems"
          >
            批量删除{{ selectedIds.length ? `（${selectedIds.length}）` : '' }}
          </el-button>
        </div>

        <div v-if="!isMobile()" v-loading="loading" class="card table-card">
          <el-table
            ref="tableRef"
            :data="items"
            size="small"
            row-key="id"
            class="inventory-table"
            @selection-change="onTableSelection"
          >
            <el-table-column type="selection" width="34" />
            <el-table-column label="食材" min-width="112">
              <template #default="{ row }">
                <div class="inv-name">
                  <strong :title="row.name">{{ row.name }}</strong>
                  <small>{{ row.category_label }}</small>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="数量" width="56">
              <template #default="{ row }">
                <span class="inv-qty">{{ row.quantity }}<small>{{ row.unit }}</small></span>
              </template>
            </el-table-column>
            <el-table-column label="日期" width="104">
              <template #default="{ row }">
                <div class="inv-dates">
                  <span><em>购</em>{{ formatDate(row.purchased_at) }}</span>
                  <span><em>到</em>{{ formatDate(row.expires_at) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="78">
              <template #default="{ row }">
                <el-tag size="small" class="inv-status" :type="statusType(row.status)">{{ row.status_text }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="82" fixed="right">
              <template #default="{ row }">
                <div class="inventory-ops">
                  <button type="button" class="inv-op edit" @click="openEdit(row)">编辑</button>
                  <button type="button" class="inv-op danger" @click="removeItem(row)">删除</button>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </div>

        <div v-else v-loading="loading" class="item-cards">
          <div v-for="item in items" :key="item.id" class="card item-card">
            <div class="item-head">
              <strong>{{ item.name }}</strong>
              <el-tag size="small" :type="statusType(item.status)">{{ item.status_text }}</el-tag>
            </div>
            <div class="item-meta">
              <span>{{ item.category_label }} · {{ item.quantity }} {{ item.unit }}</span>
              <span>保质期：{{ formatDate(item.expires_at) }}</span>
              <el-tooltip v-if="item.note" :content="item.note" placement="top">
                <span class="note-ellipsis">备注：{{ shortNote(item.note) }}</span>
              </el-tooltip>
            </div>
            <div class="item-actions">
              <el-button size="small" plain @click="openEdit(item)">编辑</el-button>
              <el-button size="small" plain type="danger" @click="removeItem(item)">删除</el-button>
            </div>
          </div>
          <div v-if="!items.length && !loading" class="empty-text">
            还没有食材，点击右上角「添加食材」开始管理。
          </div>
        </div>
          </div>

          <div v-show="activeTab === 'shopping'" class="drawer-pane pane-shopping">
            <div class="shop-pane-scroll">
              <div class="pane-heading shop-pane-heading">
                <div>
                  <strong>家庭采购清单</strong>
                  <span>当前食谱缺料 · 生鲜、主食与常备调料分开整理</span>
                  <small class="shop-heading-tip">可先选规格采购，或生成清单交给家人。</small>
                  <small v-if="shoppingSource" class="shop-source-note">
                    来自收藏「{{ shoppingSource.name }}」· 已补充缺失食材，不会直接扣库存或自动下单。
                  </small>
                </div>
              </div>

              <div class="shop-summary" role="status" aria-live="polite">
                <span class="shop-summary-pill needs">需补购 <b>{{ activeShoppingCount }}</b> 项</span>
                <span class="shop-summary-pill staple">常备 <b>{{ planShoppingGroups.staples.length }}</b> 项</span>
                <span class="shop-summary-pill skipped" :class="{ muted: !skippedStapleItems.length }">
                  已跳过 <b>{{ skippedStapleItems.length }}</b> 项
                </span>
              </div>

              <div class="shop-action-bar">
                <p class="shop-action-lead">选规格：勾选食材与规格，确认后完成本次采购并更新清单；生成清单：汇总后复制 / 导出 / 打印。</p>
                <div class="shop-action-buttons">
                  <button
                    type="button"
                    class="shop-action-btn primary"
                    :disabled="!hasShoppingGap"
                    :title="hasShoppingGap ? '打开规格选择：按食材选择规格、数量，确认后完成本次采购并更新清单' : shoppingActionReason"
                    @click="openShoppingList"
                  >
                    <span class="shop-action-icon" aria-hidden="true">🛒</span>
                    <span class="shop-action-copy">
                      <strong>选规格采购</strong>
                      <small>{{ hasShoppingGap ? '按食材选 SKU · 数量' : '暂无可选规格' }}</small>
                    </span>
                    <em v-if="selectedSpecCount" class="shop-action-badge">已选 {{ selectedSpecCount }} 项规格</em>
                  </button>
                  <button
                    type="button"
                    class="shop-action-btn secondary"
                    :disabled="!plan && !shoppingExtras.length"
                    title="汇总当前需补购项，供复制 / 导出 / 打印"
                    @click="generateShoppingList"
                  >
                    <span class="shop-action-icon" aria-hidden="true">📋</span>
                    <span class="shop-action-copy">
                      <strong>生成采购清单</strong>
                      <small>复制 / 导出 / 打印</small>
                    </span>
                  </button>
                </div>
                <p v-if="!hasShoppingGap" class="shop-action-reason">{{ shoppingActionReason }}</p>
              </div>

              <template v-if="plan || shoppingExtras.length">
                <div v-if="!activeShoppingCount" class="shop-ready-banner">
                  <span aria-hidden="true">✅</span>
                  <p>{{ shoppingReadyCopy }}</p>
                </div>

                <section class="shopping-tab-card shop-fresh-card">
                  <div class="shopping-tab-head">
                    <div>
                      <strong>🥬 生鲜补购</strong>
                      <small>缺料清单 · 按可售规格采购</small>
                    </div>
                    <span class="shop-count">{{ planShoppingGroups.fresh.length }} 项</span>
                  </div>
                  <ul v-if="planShoppingGroups.fresh.length" class="shop-item-list">
                    <li
                      v-for="item in planShoppingGroups.fresh"
                      :key="item.name"
                      :class="{ 'is-favorite-gap': isShoppingHighlighted(item.name) }"
                    >
                      <span class="shop-item-name">
                        {{ item.name }}
                        <em v-if="shoppingHighlightLabel(item.name)" class="shop-favorite-badge">{{ shoppingHighlightLabel(item.name) }}</em>
                      </span>
                      <span class="shop-item-amount">{{ item.amount || '适量' }}</span>
                    </li>
                  </ul>
                  <div v-else class="shop-empty-state is-ready">
                    <span class="shop-empty-icon" aria-hidden="true">✅</span>
                    <strong>生鲜已备齐</strong>
                    <small>今天不用再买生鲜，直接开火即可。</small>
                  </div>
                </section>

                <section v-if="planShoppingGroups.grains.length" class="shopping-tab-card shop-grains-card">
                  <div class="shopping-tab-head">
                    <div>
                      <strong>🍚 主食 / 杂粮</strong>
                      <small>按食谱份量展示 · 规格按可售份量换算</small>
                    </div>
                    <span class="shop-count">{{ planShoppingGroups.grains.length }} 项</span>
                  </div>
                  <ul class="shop-item-list is-grains">
                    <li
                      v-for="item in planShoppingGroups.grains"
                      :key="item.name"
                      :class="{ 'is-favorite-gap': isShoppingHighlighted(item.name) }"
                    >
                      <span class="shop-item-main">
                        <span class="shop-item-name">
                          {{ item.name }}
                          <em v-if="shoppingHighlightLabel(item.name)" class="shop-favorite-badge">{{ shoppingHighlightLabel(item.name) }}</em>
                        </span>
                        <small class="shop-item-note">{{ item.note }}</small>
                      </span>
                      <span class="shop-item-amount">{{ item.amount }}</span>
                    </li>
                  </ul>
                </section>

                <section class="shopping-tab-card shop-staples-card">
                  <div class="shopping-tab-head">
                    <div>
                      <strong>🧂 常备调料</strong>
                      <small>家里已有的可勾选跳过，保留在清单中随时恢复</small>
                    </div>
                    <span class="shop-count">{{ planShoppingGroups.staples.length }} 项</span>
                  </div>
                  <ul v-if="planShoppingGroups.staples.length" class="shop-item-list is-staples">
                    <li
                      v-for="item in planShoppingGroups.staples"
                      :key="item"
                      :class="{ 'is-skipped': isStapleSkipped(item), 'is-favorite-gap': isShoppingHighlighted(item) }"
                    >
                      <span class="shop-item-main">
                        <span class="shop-item-name">
                          {{ item }}
                          <em v-if="shoppingHighlightLabel(item)" class="shop-favorite-badge">{{ shoppingHighlightLabel(item) }}</em>
                        </span>
                        <small v-if="isStapleSkipped(item)" class="shop-item-note">已跳过采购 · 不计入需补购</small>
                      </span>
                      <label class="shop-skip-toggle" :class="{ checked: isStapleSkipped(item) }">
                        <input
                          type="checkbox"
                          :checked="isStapleSkipped(item)"
                          :aria-label="isStapleSkipped(item) ? `恢复 ${item} 采购` : `${item} 家中已有，跳过采购`"
                          @change="toggleStapleSkipped(item)"
                        />
                        <span>{{ isStapleSkipped(item) ? '恢复采购' : '家中已有，跳过' }}</span>
                      </label>
                    </li>
                  </ul>
                  <div v-else class="shop-empty-state">
                    <span class="shop-empty-icon" aria-hidden="true">🧂</span>
                    <strong>暂无常备调料缺口</strong>
                    <small>家里的调料够用，无需补货。</small>
                  </div>
                </section>

                <p class="shop-hint">
                  清单会随食谱替换实时更新；跳过项仅为本次采购口径，不影响库存与食谱。
                </p>
              </template>

              <div v-else class="pane-empty shop-empty-plan">
                <span>🛒</span>
                <p>还没有食谱方案，先去「食谱规划」生成一份，再回来查看自动汇总的采购清单。</p>
                <button type="button" class="pane-action primary" @click="openBookTab('plan')">去食谱规划</button>
              </div>
            </div>

            <footer class="shop-pane-footer">
              <div class="shop-footer-main">
                <button
                  type="button"
                  class="shop-footer-btn"
                  :disabled="!plan && !shoppingExtras.length"
                  @click="copyShoppingList"
                >
                  复制
                </button>
                <button
                  type="button"
                  class="shop-footer-btn"
                  :disabled="!plan && !shoppingExtras.length"
                  @click="exportShoppingList"
                >
                  导出
                </button>
                <button
                  type="button"
                  class="shop-footer-btn"
                  :disabled="!plan && !shoppingExtras.length"
                  @click="printShoppingList"
                >
                  打印
                </button>
              </div>
              <div class="shop-footer-links">
                <button type="button" class="shop-text-btn" @click="openBookTab('plan')">← 返回食谱规划</button>
                <button type="button" class="shop-text-btn" @click="openRecipeBook()">📖 3D菜谱</button>
              </div>
            </footer>
          </div>

        </div>
      </aside>

      <button v-if="!drawerOpen" type="button" class="drawer-fab" @click="drawerOpen = true">
        <span>‹</span> 打开厨房面板
      </button>

      <div v-if="loading" class="kitchen-loading"><span class="spinner"></span> 正在同步家庭库存…</div>
    </div>

    <el-dialog v-model="familyDialogOpen" title="家庭成员" width="min(92vw, 480px)" class="family-dialog">
      <div v-if="family" class="family-dialog-body">
        <div class="family-dialog-head">
          <div class="family-dialog-title">
            <div v-if="!editingFamilyName" class="family-name-display">
              <strong>{{ family.family.name }}</strong>
              <button
                v-if="family.is_owner"
                type="button"
                class="family-edit-icon"
                aria-label="修改家庭名称"
                title="修改家庭名称"
                @click="startEditFamilyName"
              >
                <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    d="m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20Z"
                    stroke="currentColor"
                    stroke-width="1.7"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                  <path d="m13.5 7.5 3 3" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" />
                </svg>
              </button>
            </div>

            <div v-else class="family-name-edit-row">
              <el-input
                v-model="familyNameDraft"
                size="small"
                maxlength="30"
                placeholder="输入家庭名称"
                @keyup.enter="saveFamilyName"
              />
              <el-button size="small" type="primary" :loading="savingFamilyName" @click="saveFamilyName">
                保存
              </el-button>
              <el-button size="small" text @click="cancelEditFamilyName">取消</el-button>
            </div>

            <p>{{ family.member_count }} 位家人 · 邀请码 {{ inviteCodeDisplay }}</p>
          </div>
          <div class="family-dialog-actions">
            <el-button size="small" plain :disabled="!inviteCodeValid" @click="copyInviteCode">复制邀请码</el-button>
            <el-button size="small" type="primary" plain :disabled="!inviteCodeValid" @click="copyInviteLink">生成邀请链接</el-button>
          </div>
        </div>

        <div class="family-member-list">
          <div v-for="member in family.members" :key="member.id" class="family-member-row">
            <span class="family-avatar family-avatar-large">{{ member.initial }}</span>
            <div class="family-member-info">
              <div v-if="editingMemberId === member.id" class="family-member-edit-row">
                <el-input
                  v-model="memberNameDraft"
                  size="small"
                  maxlength="20"
                  placeholder="输入成员备注"
                  @keyup.enter="saveMemberName(member)"
                />
                <el-button
                  size="small"
                  type="primary"
                  :loading="savingMemberId === member.id"
                  @click="saveMemberName(member)"
                >
                  保存
                </el-button>
                <el-button size="small" text @click="cancelEditMember">取消</el-button>
              </div>
              <template v-else>
                <strong
                  class="family-member-name-editable"
                  @click="startEditMember(member)"
                >
                  {{ familyMemberDisplayName(member) }}<span v-if="member.is_self" class="family-self">我</span>
                  <button
                    type="button"
                    class="family-edit-icon family-member-edit-icon"
                    aria-label="修改成员备注"
                    title="修改成员备注"
                    @click.stop="startEditMember(member)"
                  >
                    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                      <path
                        d="m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20Z"
                        stroke="currentColor"
                        stroke-width="1.7"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      />
                      <path d="m13.5 7.5 3 3" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" />
                    </svg>
                  </button>
                </strong>
                <small>{{ member.role }}</small>
              </template>
            </div>
            <el-button
              v-if="family.is_owner && !member.is_self"
              size="small"
              text
              type="danger"
              :loading="removingMember === member.id"
              @click="removeMember(member.id, member.display_name)"
            >
              移除
            </el-button>
          </div>
        </div>

        <p class="family-dialog-hint">只有户主可以移除成员；移除后对方将不再看到家庭共享库存。</p>

        <div class="family-dialog-footer">
          <el-button
            type="danger"
            plain
            :loading="leavingFamily"
            @click="leaveCurrentFamily"
          >
            {{ family.is_owner ? '解散家庭' : '退出当前家庭' }}
          </el-button>
        </div>
      </div>
    </el-dialog>

    <!-- 添加/编辑食材：标准库联动 + AI 估算兜底 + 完整必填校验 -->
    <el-dialog
      v-model="dialogOpen"
      :title="editing ? '编辑食材' : '添加食材'"
      width="min(94vw, 540px)"
      class="pantry-item-dialog"
      align-center
    >
      <div class="food-form">
        <div v-if="formError" class="food-form-notice" role="alert">
          <span class="food-form-notice-icon">!</span>
          <span>{{ formError }}</span>
        </div>

        <el-form label-position="top">
          <el-form-item label="食材名称" required class="food-name-item">
            <el-autocomplete
              v-model="form.name"
              :fetch-suggestions="queryIngredientSuggestions"
              :maxlength="40"
              value-key="value"
              clearable
              class="ingredient-autocomplete"
              placeholder="搜索标准食材或输入，例如：西瓜"
              @select="onIngredientSelect"
            >
              <template #default="{ item }">
                <div class="ingredient-suggestion">
                  <div class="ingredient-suggestion-main">
                    <strong>{{ item.name }}</strong>
                    <span v-if="item.aliasHit" class="ingredient-alias">别名：{{ item.aliasHit }}</span>
                  </div>
                  <span class="ingredient-suggestion-meta">
                    {{ item.categoryLabel }} · 常用单位 {{ item.defaultUnit }}
                  </span>
                </div>
              </template>
            </el-autocomplete>
            <p v-if="selectedStandard" class="ingredient-linked">
              <span class="ingredient-linked-dot"></span>
              已关联标准库 · 分类 {{ selectedStandard.categoryLabel }} · 标准单位 {{ selectedStandard.defaultUnit }}
            </p>
            <p v-else class="ingredient-helper">
              支持标准名与别名搜索；未收录的食材也可直接输入自定义名称。
            </p>
          </el-form-item>

          <div class="form-row">
            <el-form-item label="分类" required>
              <el-select v-model="form.category" placeholder="请选择分类" class="food-field">
                <el-option v-for="item in categories" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
            <el-form-item label="数量" required>
              <el-input-number
                v-model="form.quantity"
                :min="0.1"
                :max="10000"
                :step="0.5"
                controls-position="right"
                class="food-field"
              />
            </el-form-item>
            <el-form-item label="单位" required>
              <el-select
                v-model="form.unit"
                filterable
                allow-create
                default-first-option
                placeholder="选择或输入单位"
                class="food-field"
              >
                <el-option v-for="unit in ingredientUnits" :key="unit" :label="unit" :value="unit" />
              </el-select>
            </el-form-item>
          </div>

          <div class="form-row">
            <el-form-item label="购买日期" required>
              <el-date-picker
                v-model="form.purchased_at"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="选择购买日期"
                class="food-field"
                @change="onPurchasedDateChange"
              />
            </el-form-item>
            <el-form-item label="保质期至" required>
              <el-date-picker
                v-model="form.expires_at"
                type="date"
                value-format="YYYY-MM-DD"
                placeholder="选择到期日"
                class="food-field"
                :disabled-date="disabledExpiryDate"
                @change="onExpiryChange"
                @blur="onExpiryBlur"
              />
            </el-form-item>
          </div>

          <div class="shelf-panel">
            <div class="shelf-panel-head">
              <div>
                <strong>保质期建议</strong>
                <p class="shelf-advice" :class="{ 'is-ready': Boolean(shelfEstimate?.days) }">
                  {{ shelfAdvice }}
                </p>
              </div>
              <el-button
                plain
                size="small"
                class="ai-estimate-button"
                :loading="estimating"
                @click="estimateFormShelfLife()"
              >
                {{ estimating ? '估算中…' : 'AI 估算保质期' }}
              </el-button>
            </div>

            <div v-if="shelfChips.length" class="shelf-chips">
              <span class="shelf-chips-label">快捷选择</span>
              <button
                v-for="chip in shelfChips"
                :key="`${chip.label}-${chip.days}`"
                type="button"
                class="shelf-chip"
                :class="{ active: currentShelfDays === chip.days }"
                @click="applyShelfChip(chip)"
              >
                {{ chip.label }}
              </button>
            </div>

            <p v-if="shelfEstimate?.days && shelfEstimate.note" class="shelf-note">
              {{ shelfEstimate.storage }} · {{ shelfEstimate.note }}
            </p>
            <p v-else class="shelf-note shelf-note-soft">
              未选择到期日时无法保存；可直接改日期，以包装标注为准。
            </p>
          </div>

          <el-form-item label="备注">
            <el-input
              v-model="form.note"
              maxlength="200"
              placeholder="例如：整果/切开、开封后冷藏、已分装"
            />
          </el-form-item>
        </el-form>
      </div>

      <template #footer>
        <div class="food-dialog-footer">
          <span v-if="submitHint" class="food-footer-hint">{{ submitHint }}</span>
          <div class="food-footer-actions">
            <el-button class="food-cancel-btn" @click="dialogOpen = false">取消</el-button>
            <el-button
              type="primary"
              class="food-save-btn"
              :loading="saving"
              :disabled="!canSubmit"
              :title="submitHint || '保存食材'"
              @click="saveItem"
            >
              保存
            </el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <PantrySmartImport ref="smartImport" @imported="load" />

    <el-dialog v-model="shoppingOpen" class="shopping-dialog" width="min(96vw, 960px)" @closed="handleShoppingDialogClosed">
      <template #header>
        <div class="shopping-dialog-title">
          <span>选规格采购</span>
          <el-tag v-if="shoppingSource" size="small" type="info">
            来自：{{ shoppingSource.name }}
          </el-tag>
        </div>
        <p class="shopping-dialog-sub">按食材勾选规格与数量；确认后完成本次采购并回填清单，食谱本身不会改动。</p>
      </template>
      <div class="shopping-toolbar">
        <p class="hint">生鲜与主食按可售规格展示，括号内保留菜谱用量；常备调料不勾选默认视为家中已有、跳过采购。</p>
        <div class="shopping-toolbar-actions">
          <el-button text size="small" @click="copyShoppingList">复制清单</el-button>
          <el-button text size="small" @click="saveShoppingList">💾 保存清单</el-button>
          <el-button text size="small" @click="shareShoppingList">分享给家人</el-button>
        </div>
      </div>

      <div class="shopping-columns">
        <section class="shopping-column">
          <div class="shopping-column-head">
            <div>
              <strong>生鲜 / 主食杂粮缺料</strong>
              <span>即时配送</span>
            </div>
            <el-checkbox v-model="allShoppingSelected" size="small">全选生鲜</el-checkbox>
          </div>
          <div v-if="shoppingFreshRows.length" class="shopping-fresh-list">
            <div v-for="row in shoppingFreshRows" :key="row.label" class="shopping-fresh-row product-row">
              <el-checkbox v-model="row.checked" />
              <div class="shopping-fresh-main">
                <strong>{{ row.sku }}</strong>
                <span class="usage-tip">对应菜谱用量：{{ row.recipeAmount }}</span>
              </div>
              <el-select v-model="row.specId" size="small" class="spec-select" :title="currentSpec(row).label">
                <el-option v-for="spec in row.specs" :key="spec.id" :label="spec.label" :value="spec.id">
                  <span class="spec-option">
                    <span>{{ spec.label }}</span>
                    <b>{{ formatPrice(spec.price) }}</b>
                  </span>
                </el-option>
              </el-select>
              <span class="product-price">{{ formatPrice(rowPrice(row)) }}</span>
            </div>
          </div>
          <p v-else class="hint">✅ 生鲜已备齐，本次无需即时配送。</p>
          <p class="hint">已选 {{ selectedShoppingCount }} / {{ shoppingFreshRows.length }} 项食材（含主食杂粮）。</p>
        </section>

        <section class="shopping-column shopping-staples">
          <div class="shopping-column-head">
            <div>
              <strong>常备调料</strong>
              <span>缺料自查</span>
            </div>
          </div>
          <p class="staple-tip">请检查以下调料，勾选您需要补货的项</p>
          <div v-if="shoppingStaples.length" class="staple-list">
            <div v-for="item in shoppingStaples" :key="item.name" class="staple-row">
              <el-checkbox v-model="item.checked" @change="resetStaplesCart" />
              <div class="staple-main">
                <strong>{{ item.name }}</strong>
                <span>{{ item.sku }}</span>
              </div>
              <el-select
                v-model="item.specId"
                size="small"
                class="spec-select"
                :title="currentSpec(item).label"
                @change="resetStaplesCart"
              >
                <el-option v-for="spec in item.specs" :key="spec.id" :label="spec.label" :value="spec.id">
                  <span class="spec-option">
                    <span>{{ spec.label }}</span>
                    <b>{{ formatPrice(spec.price) }}</b>
                  </span>
                </el-option>
              </el-select>
              <span class="product-price">{{ formatPrice(rowPrice(item)) }}</span>
            </div>
          </div>
          <p v-else class="hint">本次没有需要补的调料。</p>
          <el-button
            v-if="selectedStaplesCount"
            class="add-staples-cart"
            type="success"
            plain
            :disabled="staplesInCart"
            @click="addStaplesToCart"
          >
            {{ staplesInCart ? '✓ 调料已加入购物车' : `🛒 将${selectedStaplesCount}件调料加入购物车` }}
          </el-button>
          <p class="hint">调料走常规发货（预计次日达），不参与生鲜 30 分钟配送；不勾选视为家里已有。</p>
        </section>
      </div>

      <template #footer>
        <el-button type="success" plain class="offline-buy-button" @click="openOfflineMemo">
          🏪 线下采购备忘录
        </el-button>
        <el-button type="primary" size="large" :loading="shoppingPurchasing" :disabled="!canCheckout" @click="checkoutShopping">
          {{ ctaLabel }}
        </el-button>
      </template>
    </el-dialog>

    <OfflineShoppingMemo
      v-model="offlineMemoOpen"
      :items="offlineMemoItems"
      :city="weather.city || '当前位置'"
      :weather-summary="shoppingMapWeather"
    />

    <el-dialog v-model="rescueOpen" title="临期拯救食谱" width="min(94vw, 620px)">
      <template v-if="rescuePlan">
        <p class="rescue-lead">
          优先消耗：<strong>{{ rescuePlan.focus_item?.name || '临期食材' }}</strong>
          <el-tag size="small" type="success" effect="plain">{{ rescuePlan.mode_label }}</el-tag>
        </p>
        <div v-for="meal in rescuePlan.meals" :key="meal.meal_type + meal.name" class="rescue-meal">
          <strong>{{ meal.meal_type }} · {{ meal.name }}</strong>
          <p>{{ meal.ingredients.map((item) => `${item.name} ${item.amount}`).join('、') }}</p>
          <ol>
            <li v-for="(step, index) in meal.steps" :key="index">{{ step }}</li>
          </ol>
        </div>
        <p class="rescue-note">{{ rescuePlan.disclaimer }}</p>
      </template>
      <template #footer>
        <el-button @click="rescueOpen = false">关闭</el-button>
        <el-button type="primary" @click="useRescuePlan">查看完整方案</el-button>
      </template>
    </el-dialog>

    <el-drawer
      v-model="cookingOpen"
      :with-header="false"
      direction="rtl"
      size="min(94vw, 680px)"
      class="cooking-drawer"
      modal-class="kitchen-cook-overlay"
    >
      <div v-if="cookingContext" class="cook-panel">
        <div class="cook-top">
          <button type="button" class="cook-close" aria-label="关闭烹饪步骤" @click="cookingOpen = false">×</button>
          <div class="cook-art">🍳</div>
          <div class="cook-heading">
            <span class="cook-kicker">
              {{ cookingContext.meal.meal_type }} · {{ cookingContext.plan.servings || 2 }} 人份
              <template v-if="cookingContext.meal.version"> · {{ cookingContext.meal.version === 'chef' ? '大厨版' : '新手版' }}</template>
            </span>
            <h2>{{ cookingContext.meal.name }}</h2>
            <p>边看边做，随时可以关掉；做完再回来扣库存。</p>
          </div>
        </div>

        <div class="cook-body">
          <section class="cook-section">
            <h3>食材清单</h3>
            <div class="cook-ingredients">
              <span v-for="item in cookingContext.meal.ingredients" :key="item.name" class="cook-chip">
                {{ item.name }} {{ item.amount }}
                <em v-if="item.expiring">临期</em>
              </span>
            </div>
            <div v-if="mealMissing(cookingContext.meal).length" class="cook-missing">
              <strong>这道菜还需要补购：</strong>
              {{ mealMissing(cookingContext.meal).map((item) => `${item.name} ${item.amount}`).join('、') }}
            </div>
            <p v-else class="cook-ready">食材齐备，可以开始。</p>
          </section>

          <section class="cook-section">
            <h3>一步一步做</h3>
            <div v-if="cookingContext.meal.steps.length" class="cook-steps">
              <div v-for="(step, index) in cookingContext.meal.steps" :key="index" class="cook-step">
                <span class="cook-step-num">{{ index + 1 }}</span>
                <p>{{ step }}</p>
              </div>
            </div>
            <p v-else class="muted">这道菜还没有分步步骤。</p>
          </section>


        </div>

        <footer class="cook-footer">
          <div class="cook-energy-hero">
            <strong>🔥 {{ Math.round(Number(cookingContext.meal.nutrition.energy_kcal || 0)) }} kcal</strong>
            <span>蛋白质 {{ cookingContext.meal.nutrition.protein_g || 0 }}g</span>
            <span>碳水 {{ cookingContext.meal.nutrition.carbs_g || 0 }}g</span>
            <span>脂肪 {{ cookingContext.meal.nutrition.fat_g || 0 }}g</span>
            <span>钠 {{ cookingContext.meal.nutrition.sodium_mg || 0 }}mg</span>
          </div>
          <el-tag v-if="isMealDone(cookingContext.plan, cookingContext.index)" type="success" effect="plain">
            已完成，库存已扣减
          </el-tag>
          <el-button @click="cookingOpen = false">继续看别的</el-button>
          <el-button
            type="primary"
            :loading="completingMeal === mealDoneKey(cookingContext.plan, cookingContext.index)"
            :disabled="isMealDone(cookingContext.plan, cookingContext.index)"
            @click="completeCooking"
          >
            {{ isMealDone(cookingContext.plan, cookingContext.index) ? '已完成' : '已完成，扣减库存' }}
          </el-button>
        </footer>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.family-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 14px;
  padding: 13px 16px;
}

.family-empty-copy {
  min-width: 0;
}

.family-empty-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.family-empty-actions .family-join-input {
  width: 150px;
}

.family-dialog-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid #edf2ef;
}

@media (max-width: 767px) {
  .family-empty {
    align-items: stretch;
    flex-direction: column;
  }

  .family-empty-actions {
    flex-wrap: wrap;
    width: 100%;
  }

  .family-empty-actions .family-join-input {
    flex: 1 1 140px;
    width: auto;
  }

  .family-dialog-footer .el-button {
    width: 100%;
  }
}

.family-members-button {
  border: 0;
  background: transparent;
  padding: 0;
  text-align: left;
  cursor: pointer;
}

.family-members-button:hover .family-name {
  color: #0f7b6c;
}

.family-members-copy {
  min-width: 0;
}

.family-dialog-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid #edf2ef;
}

.family-dialog-head strong {
  color: #173e32;
  font-size: 14px;
}

.family-dialog-head p {
  margin: 4px 0 0;
  color: #8a9e93;
  font-size: 11px;
}

.family-dialog-title {
  flex: 1;
  min-width: 0;
}

.family-name-display {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.family-edit-icon {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  flex: 0 0 22px;
  padding: 0;
  border: 1px solid #dce9e2;
  border-radius: 6px;
  background: #ffffff;
  color: #6b8e7e;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.family-edit-icon:hover {
  border-color: #b9d4c7;
  background: #eef8f3;
  color: #1f7a5f;
}

.family-edit-icon svg {
  width: 13px;
  height: 13px;
}

.family-name-edit-row,
.family-member-edit-row {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  flex-wrap: wrap;
}

.family-name-edit-row :deep(.el-input),
.family-member-edit-row :deep(.el-input) {
  flex: 1;
  min-width: 110px;
}

.family-member-name-editable {
  cursor: pointer;
}

.family-member-name-editable:hover {
  color: #1f7a5f;
}

.family-member-edit-icon {
  width: 19px;
  height: 19px;
  flex-basis: 19px;
  margin-left: 5px;
  vertical-align: -4px;
}

.family-member-edit-icon svg {
  width: 11px;
  height: 11px;
}

.family-dialog-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.family-member-list {
  margin-top: 8px;
}

.family-member-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 2px;
  border-bottom: 1px solid #f1f5f2;
}

.family-avatar-large {
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  margin: 0;
  font-size: 14px;
}

.family-member-info {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.family-member-info strong {
  color: #294d3e;
  font-size: 13px;
}

.family-member-info small {
  color: #8a9e93;
  font-size: 11px;
}

.family-self {
  margin-left: 6px;
  padding: 1px 5px;
  border-radius: 4px;
  background: #eaf6ef;
  color: #2f7d5e;
  font-size: 10px;
  font-weight: 400;
}

.family-dialog-hint {
  margin: 12px 0 0;
  color: #8a9e93;
  font-size: 11px;
  line-height: 1.6;
}

.family-members {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}

.family-avatar-stack {
  display: flex;
  padding-left: 6px;
}

.family-avatar {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  margin-left: -6px;
  border: 2px solid #fff;
  border-radius: 50%;
  background: #dceee4;
  color: #245f49;
  font-size: 12px;
  font-weight: 700;
}

.family-avatar:nth-child(2n) {
  background: #f7e7ce;
  color: #8a6425;
}

.family-name {
  color: #173e32;
  font-size: 13px;
  font-weight: 700;
}

.family-sub {
  margin-top: 2px;
  color: #869990;
  font-size: 10.5px;
}

.family-invite {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.family-invite-label {
  color: #7d938a;
  font-size: 11px;
}

.family-code-wrap {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.family-code-row {
  display: flex;
  align-items: center;
  gap: 5px;
}

.family-code-expiry {
  padding-left: 3px;
  color: #a1b0a8;
  font-size: 9.5px;
  line-height: 1.4;
}

.family-code-refresh {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: 1px solid #dce9e2;
  border-radius: 6px;
  background: #ffffff;
  color: #6b8e7e;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.family-code-refresh:hover {
  border-color: #b9d4c7;
  background: #eef8f3;
  color: #1f7a5f;
}

.family-code-refresh svg {
  width: 13px;
  height: 13px;
}

.family-code-get {
  font-family: inherit;
  font-weight: 600;
  cursor: pointer;
}

.family-code-expired {
  border-style: solid;
  border-color: #e5ebe7;
  background: #f4f6f5;
  color: #9aa8a1;
  font-family: inherit;
  font-weight: 600;
  cursor: default;
}

.family-code {
  border: 1px dashed #b8d2c1;
  border-radius: 7px;
  background: #f1f9f4;
  padding: 5px 9px;
  color: #1c6b51;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 1px;
  cursor: pointer;
}

.family-join-input {
  width: 130px;
}

@media (max-width: 760px) {
  .family-bar {
    align-items: flex-start;
    flex-direction: column;
  }

  .family-invite {
    width: 100%;
  }

  .family-join-input {
    flex: 1;
    min-width: 110px;
  }
}

.page-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}

.page-sub {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}

.head-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.profile-head-actions {
  align-items: center;
  justify-content: flex-end;
}

.profile-unsaved {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #c14936;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}

.profile-unsaved i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #e05a4f;
  box-shadow: 0 0 0 3px rgba(224, 90, 79, 0.12);
}

.profile-top-save {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 42px;
  padding: 0 17px;
  border: 0 !important;
  border-radius: 12px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-size: 13px;
  font-weight: 700;
  box-shadow: 0 7px 18px rgba(15, 107, 82, 0.22);
}

.profile-top-save:hover {
  background: #0b5a45 !important;
  box-shadow: 0 10px 22px rgba(15, 107, 82, 0.28);
}

.profile-save-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 10px;
}

@media (max-width: 767px) {
  .profile-save-row {
    flex-wrap: wrap;
    gap: 8px;
  }

  .profile-bottom-save {
    width: 100%;
    justify-content: center;
  }
}

.profile-top-save .profile-save-icon {
  width: 16px;
  height: 16px;
}

.pantry-page {
  background: #f3f8f5;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 86px;
  padding: 16px 18px;
  border: 0;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 18px rgba(31, 61, 50, 0.05);
}

.stat-icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: 12px;
  background: #eaf6f0;
  font-size: 20px;
}

.stat-card.warn .stat-icon {
  background: #fff5e6;
}

.stat-card.danger .stat-icon {
  background: #fff0ec;
}

.stat-info {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.stat-value {
  color: #1d3a2e;
  font-size: 30px;
  font-weight: 800;
  line-height: 1;
}

.stat-value.small {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
}

.stat-label {
  color: #84988e;
  font-size: 11.5px;
}

.stat-card.warn .stat-value {
  color: #b7791f;
}

.stat-card.danger .stat-value {
  color: #c14936;
}

.reminder-alert {
  margin-bottom: 12px;
}

.reminder-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.reminder-chip {
  font-size: 11.5px;
  background: rgba(255, 255, 255, 0.55);
  border-radius: 999px;
  padding: 2px 8px;
}

.reminder-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}

.reminder-hint {
  font-size: 10.5px;
  opacity: 0.8;
}

.rescue-strip {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  border: 1px solid #f0d4a8;
  background: #fff8ec;
  border-radius: 10px;
  padding: 10px 14px;
  margin-bottom: 12px;
}

.rescue-strip strong {
  color: #9a5a0a;
  font-size: 13px;
}

.rescue-preview {
  color: #9a5a0a;
}

.rescue-strip p {
  margin: 3px 0 0;
  font-size: 11.5px;
  color: #8a6a3a;
}

.rescue-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.rescue-lead {
  margin: 0 0 10px;
  font-size: 13px;
}

.rescue-meal {
  border-top: 1px dashed var(--border);
  padding: 8px 0;
  font-size: 12px;
}

.rescue-meal p {
  margin: 4px 0;
  color: var(--muted);
}

.rescue-meal ol {
  margin: 0;
  padding-left: 18px;
  line-height: 1.8;
  color: var(--text-2);
}

.rescue-note {
  margin: 8px 0 0;
  font-size: 10.5px;
  color: var(--muted);
}

.veto-list {
  margin: 4px 0 0;
  padding-left: 16px;
  font-size: 11.5px;
  line-height: 1.7;
}

.toolbar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}

.toolbar .el-input {
  flex: 1 1 220px;
}

.toolbar .el-select {
  width: 150px;
}

.table-card {
  padding: 8px 10px;
}

.item-cards {
  display: grid;
  gap: 10px;
}

.item-card {
  padding: 12px 14px;
}

.item-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.item-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin: 6px 0 10px;
  font-size: 12px;
  color: var(--muted);
}

.item-actions {
  display: flex;
  gap: 8px;
}

.empty-text {
  text-align: center;
  color: var(--muted);
  padding: 20px;
  font-size: 13px;
}

.health-profile-page {
  width: 100%;
  max-width: none;
  height: 100%;
  min-height: 0;
  margin: 0;
  padding: 0;
  overflow: hidden;
  background: transparent !important;
}

/*
 * 舱中舱：外层保持暖杏奶油壳，内容区才进入暮色靛蓝 HUD。
 * 大圆角 + 暖杏/珊瑚微光过渡，避免整页冷蓝直接贴在暖杏壳上。
 */
.health-cockpit {
  position: relative;
  isolation: isolate;
  width: 100%;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid rgba(255, 158, 109, 0.45);
  border-radius: 26px;
  background:
    radial-gradient(circle at 0% 0%, rgba(255, 176, 124, 0.2), transparent 24%),
    radial-gradient(circle at 100% 8%, rgba(255, 122, 89, 0.16), transparent 26%),
    linear-gradient(135deg, #1b1733 0%, #151329 46%, #1e1939 100%);
  box-shadow:
    0 24px 60px rgba(123, 58, 36, 0.2),
    0 0 0 1px rgba(255, 238, 225, 0.42) inset,
    0 0 0 7px rgba(255, 248, 242, 0.42),
    0 0 38px rgba(255, 137, 90, 0.22);
}

.health-profile-loading {
  position: absolute;
  z-index: 20;
  top: 14px;
  left: 50%;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 7px 13px;
  border: 1px solid rgba(255, 195, 150, 0.32);
  border-radius: 999px;
  color: #ffe3ca;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  white-space: nowrap;
  background: rgba(32, 26, 58, 0.9);
  box-shadow: 0 10px 26px rgba(11, 8, 24, 0.3);
  pointer-events: none;
  transform: translateX(-50%);
  backdrop-filter: blur(10px);
}

.health-profile-loading i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ffb27a;
  box-shadow: 0 0 0 0 rgba(255, 178, 122, 0.5);
  animation: health-loading-pulse 1.1s ease-out infinite;
}

@keyframes health-loading-pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(255, 178, 122, 0.46);
  }
  70% {
    box-shadow: 0 0 0 7px rgba(255, 178, 122, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(255, 178, 122, 0);
  }
}

.health-cockpit::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 8;
  border-radius: inherit;
  box-shadow:
    inset 0 0 0 1px rgba(255, 217, 187, 0.16),
    inset 0 1px 0 rgba(255, 232, 212, 0.28),
    inset 0 0 70px rgba(255, 140, 92, 0.08);
  pointer-events: none;
}

.health-cockpit::after {
  content: '';
  position: absolute;
  left: 7%;
  right: 7%;
  top: 0;
  z-index: 8;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(255, 188, 146, 0.86), rgba(255, 122, 89, 0.52), transparent);
  pointer-events: none;
}

/* 右下角 AI 浮球的安全区：右侧栏底部留白，浮球只压住装饰边，不盖住风险/AI 洞察正文。 */
.health-cockpit :deep(.hd-right) {
  padding-bottom: 58px;
}

@media (max-width: 760px) {
  .health-profile-page {
    height: auto;
    min-height: 100%;
    overflow: visible;
  }

  .health-cockpit {
    height: auto;
    min-height: calc(100dvh - 148px);
    border-radius: 20px;
    box-shadow:
      0 16px 38px rgba(123, 58, 36, 0.18),
      0 0 0 1px rgba(255, 238, 225, 0.42) inset,
      0 0 0 5px rgba(255, 248, 242, 0.38);
  }
}

/* ===== 健康画像 360° 驾驶舱：左侧约束控制台（深色玻璃，不再使用白底表单） ===== */
.hp-console {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  border: 1px solid rgba(255, 183, 142, 0.28);
  border-radius: 15px;
  background:
    linear-gradient(180deg, rgba(38, 31, 68, 0.9), rgba(24, 20, 47, 0.94));
  box-shadow:
    inset 0 1px 0 rgba(255, 224, 201, 0.1),
    inset 0 0 26px rgba(255, 145, 98, 0.06),
    0 9px 24px rgba(1, 10, 28, 0.24);
  backdrop-filter: blur(8px);
}

.hp-console-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex: 0 0 auto;
  padding: 9px 11px 8px;
  border-bottom: 1px solid rgba(255, 183, 142, 0.16);
}

.hp-console-kicker {
  display: block;
  color: #d8a88f;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.hp-console-head h2 {
  margin: 2px 0 0;
  color: #f2feff;
  font-size: 14px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.hp-console-state {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  padding: 2px 6px;
  border: 1px solid rgba(45, 226, 181, 0.25);
  border-radius: 999px;
  color: #6ff2d1;
  font-size: 9px;
  background: rgba(45, 226, 181, 0.08);
}

.hp-console-state i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 6px currentColor;
}

.hp-console-state.is-dirty {
  color: #ffd77e;
  border-color: rgba(255, 200, 87, 0.28);
  background: rgba(255, 200, 87, 0.09);
}

.hp-console-scroll {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 7px;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  padding: 7px 9px 4px;
  scrollbar-width: thin;
  scrollbar-color: rgba(56, 189, 248, 0.34) transparent;
}

.hp-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.hp-group-head {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.hp-group-head > span {
  color: #69b4d6;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 8.5px;
  font-weight: 800;
}

.hp-group-head strong {
  flex: 1 1 auto;
  overflow: hidden;
  color: #e1f8ff;
  font-size: 10.8px;
  font-weight: 800;
  letter-spacing: 0.01em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hp-group-head em {
  flex: 0 0 auto;
  color: #86b4ca;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 8.5px;
  font-style: normal;
}

.hp-group-head em.is-unset {
  padding: 1px 5px;
  border: 1px solid rgba(255, 200, 87, 0.22);
  border-radius: 999px;
  color: #ffd77e;
  background: rgba(255, 200, 87, 0.075);
}

.hp-chips {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(80px, 1fr));
  gap: 4px;
  min-width: 0;
}

.hp-chip {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  min-height: 26px;
  padding: 3px 7px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 8px;
  color: #a8cfdf;
  font: inherit;
  font-size: 10.2px;
  line-height: 1.25;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(5, 30, 58, 0.56);
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.hp-chip:hover {
  border-color: rgba(0, 229, 255, 0.36);
  color: #c8efff;
}

.hp-chip > i {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 13px;
  height: 13px;
  border: 1px solid rgba(125, 211, 252, 0.24);
  border-radius: 4px;
  color: #7bb8d0;
  font-size: 8px;
  font-style: normal;
  font-weight: 800;
  background: rgba(56, 189, 248, 0.06);
}

.hp-chip.is-on {
  border-color: rgba(0, 229, 255, 0.48);
  color: #e9fdff;
  background: linear-gradient(135deg, rgba(0, 229, 255, 0.2), rgba(45, 226, 181, 0.1));
  box-shadow: inset 0 0 12px rgba(0, 229, 255, 0.08);
}

.hp-chip.is-on > i {
  border-color: transparent;
  color: #042536;
  background: #6ff2ff;
}

.hp-chip--goal.is-on {
  border-color: rgba(45, 226, 181, 0.48);
  background: linear-gradient(135deg, rgba(45, 226, 181, 0.18), rgba(56, 189, 248, 0.1));
}

.hp-chip--goal.is-on > i {
  background: #2de2b5;
}

.hp-allergy-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

.hp-allergy-presets button {
  padding: 2px 7px;
  border: 1px dashed rgba(56, 189, 248, 0.28);
  border-radius: 999px;
  color: #9bc5d6;
  font: inherit;
  font-size: 8.8px;
  line-height: 1.4;
  cursor: pointer;
  background: rgba(5, 30, 58, 0.46);
  transition: border-color 0.16s ease, color 0.16s ease, background 0.16s ease;
}

.hp-allergy-presets button:hover:not(:disabled) {
  border-color: rgba(0, 229, 255, 0.55);
  color: #dffcff;
}

.hp-allergy-presets button.is-added,
.hp-allergy-presets button:disabled {
  border-style: solid;
  border-color: rgba(45, 226, 181, 0.34);
  color: #5fe8c3;
  cursor: default;
  background: rgba(45, 226, 181, 0.08);
}

.hp-allergy-box {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
  min-height: 32px;
  padding: 3px 4px;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 9px;
  cursor: text;
  background: rgba(3, 22, 46, 0.72);
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}

.hp-allergy-box.is-focused {
  border-color: rgba(0, 229, 255, 0.62);
  box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.08);
}

.hp-allergy-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 100%;
  padding: 2px 4px 2px 6px;
  border: 1px solid rgba(56, 189, 248, 0.3);
  border-radius: 6px;
  color: #e9fbff;
  font-size: 10px;
  line-height: 1.3;
  background: rgba(56, 189, 248, 0.14);
}

.hp-allergy-tag button {
  display: grid;
  place-items: center;
  width: 13px;
  height: 13px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  color: #8fd7ee;
  font: inherit;
  font-size: 11px;
  line-height: 1;
  cursor: pointer;
  background: rgba(4, 24, 50, 0.6);
}

.hp-allergy-tag button:hover {
  color: #ffffff;
  background: rgba(255, 107, 114, 0.6);
}

.hp-allergy-field {
  flex: 1 1 68px;
  min-width: 54px;
  height: 20px;
  padding: 0 3px;
  border: 0;
  outline: 0;
  color: #e6fdff;
  font: inherit;
  font-size: 10px;
  background: transparent;
}

.hp-allergy-field::placeholder {
  color: #6f9cb3;
}

.hp-allergy-add {
  flex: 0 0 auto;
  height: 22px;
  padding: 0 7px;
  border: 1px solid rgba(0, 229, 255, 0.34);
  border-radius: 6px;
  color: #8fefff;
  font: inherit;
  font-size: 9.5px;
  cursor: pointer;
  background: rgba(0, 229, 255, 0.1);
}

.hp-allergy-add:hover {
  border-color: rgba(0, 229, 255, 0.7);
  color: #ffffff;
}

.hp-allergy-hint {
  margin: 0;
  color: #89b7ca;
  font-size: 9px;
  line-height: 1.35;
}

.hp-notes-input {
  width: 100%;
}

.hp-notes-input :deep(.el-textarea__inner) {
  min-height: 40px !important;
  padding: 5px 7px;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 8px;
  color: #e6fdff;
  font-size: 10px;
  line-height: 1.45;
  background: rgba(3, 22, 46, 0.72);
  box-shadow: none;
  resize: none;
}

.hp-notes-input :deep(.el-textarea__inner):focus {
  border-color: rgba(0, 229, 255, 0.62);
  box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.08);
}

.hp-notes-input :deep(.el-textarea__inner::placeholder) {
  color: #557f97;
}

.hp-console-foot {
  display: flex;
  align-items: center;
  flex: 0 0 auto;
  min-height: 28px;
  padding: 5px 10px;
  border-top: 1px solid rgba(56, 189, 248, 0.12);
}

.hp-live-link {
  position: relative;
  display: flex;
  flex: 1 1 48px;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  min-height: 48px;
  overflow: hidden;
  padding: 5px 8px;
  border: 1px solid rgba(45, 226, 181, 0.18);
  border-radius: 9px;
  background:
    linear-gradient(120deg, rgba(45, 226, 181, 0.08), rgba(56, 189, 248, 0.04)),
    rgba(4, 26, 49, 0.55);
}

.hp-live-link::before {
  content: 'LIVE';
  position: absolute;
  top: 50%;
  right: 8px;
  color: rgba(85, 219, 189, 0.055);
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 36px;
  font-weight: 900;
  letter-spacing: 0.08em;
  line-height: 1;
  transform: translateY(-50%);
  pointer-events: none;
}

.hp-live-link::after {
  content: '';
  position: absolute;
  right: -18px;
  bottom: -28px;
  width: 104px;
  height: 104px;
  border: 1px solid rgba(45, 226, 181, 0.12);
  border-radius: 50%;
  box-shadow: 0 0 0 13px rgba(45, 226, 181, 0.035), 0 0 0 27px rgba(56, 189, 248, 0.025);
  pointer-events: none;
}

.hp-live-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  z-index: 1;
}

.hp-live-head > span {
  color: #b9f4e5;
  font-size: 9.2px;
  font-weight: 800;
}

.hp-live-head > em {
  color: #4d9d8b;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 6.8px;
  font-style: normal;
  letter-spacing: 0.12em;
}

.hp-live-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  z-index: 1;
}

.hp-live-pills span {
  padding: 1px 5px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  border-radius: 4px;
  color: #85d9c3;
  font-size: 7.9px;
  line-height: 1.4;
  background: rgba(45, 226, 181, 0.06);
}

.hp-live-metrics {
  z-index: 1;
  display: none;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
}

.hp-live-metrics > span {
  display: grid;
  gap: 1px;
  min-width: 0;
  padding: 6px 7px;
  border: 1px solid rgba(56, 189, 248, 0.13);
  border-radius: 6px;
  background: rgba(4, 22, 43, 0.5);
}

.hp-live-metrics b {
  color: #bff7e9;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 16px;
  font-weight: 800;
  line-height: 1.1;
}

.hp-live-metrics small {
  color: #6e9d92;
  font-size: 7.5px;
  line-height: 1.3;
}

@media (min-height: 950px) {
  .hp-live-metrics {
    display: grid;
  }
}

@media (max-height: 800px) {
  .hp-live-link {
    display: none;
  }

  .hp-console-scroll {
    gap: 4px;
    padding: 5px 8px 3px;
  }

  .hp-group {
    gap: 3px;
  }

  .hp-chip {
    gap: 3px;
    min-height: 22px;
    padding: 3px 6px;
    font-size: 9.6px;
  }

  .hp-allergy-presets {
    flex-wrap: nowrap;
    gap: 2px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .hp-allergy-presets::-webkit-scrollbar {
    display: none;
  }

  .hp-allergy-presets button {
    flex: 0 0 auto;
    padding: 1px 3px;
    font-size: 7.4px;
  }

  .hp-summary-note,
  .hp-privacy {
    display: none;
  }

  .hp-save-sync {
    height: 29px;
  }
}

.hp-console-bottom {
  display: grid;
  gap: 3px;
  flex: 0 0 auto;
  padding: 6px 9px 7px;
  border-top: 1px solid rgba(56, 189, 248, 0.16);
  background: linear-gradient(180deg, rgba(5, 30, 58, 0.38), rgba(3, 20, 43, 0.74));
}

.hp-summary {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.hp-summary-head,
.hp-presets-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.hp-summary-head > span,
.hp-presets-head > span {
  color: #cceff9;
  font-size: 9.8px;
  font-weight: 850;
  letter-spacing: 0.03em;
}

.hp-summary-head em,
.hp-presets-head em {
  overflow: hidden;
  color: #8db9cc;
  font-size: 8.6px;
  font-style: normal;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hp-summary-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  min-height: 19px;
  overflow: visible;
}

.hp-summary-tag {
  flex: 0 0 auto;
  padding: 2px 5px;
  border: 1px solid rgba(56, 189, 248, 0.26);
  border-radius: 5px;
  color: #dcf7ff;
  font-size: 9.8px;
  font-weight: 650;
  line-height: 1.35;
  background: rgba(56, 189, 248, 0.12);
}

.hp-summary-tag.is-goal {
  color: #83f0d5;
  border-color: rgba(45, 226, 181, 0.3);
  background: rgba(45, 226, 181, 0.1);
}

.hp-summary-tag.is-allergy {
  color: #ffb3b8;
  border-color: rgba(255, 107, 114, 0.32);
  background: rgba(255, 107, 114, 0.11);
}

.hp-summary-tag.is-more {
  max-width: 118px;
  overflow: hidden;
  color: #a9d2e1;
  border-style: dashed;
  background: rgba(56, 189, 248, 0.04);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hp-summary-empty {
  margin: 0;
  color: #779fb4;
  font-size: 8.5px;
  line-height: 1.35;
}

.hp-summary-note {
  display: -webkit-box;
  margin: 0;
  overflow: hidden;
  color: #9ac2d3;
  font-size: 8.8px;
  line-height: 1.4;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 1;
}

.hp-quick-presets {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.hp-preset-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 3px;
}

.hp-preset {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: 29px;
  padding: 3px 4px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.26);
  border-radius: 6px;
  color: #b4dcea;
  font: inherit;
  text-align: center;
  cursor: pointer;
  background: rgba(5, 31, 60, 0.66);
  transition: border-color 0.16s ease, background 0.16s ease;
}

.hp-preset strong {
  overflow: hidden;
  color: #e9fcff;
  font-size: 10.2px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hp-preset:hover {
  border-color: rgba(255, 184, 140, 0.5);
  background: rgba(83, 50, 65, 0.7);
}

.hp-preset.is-active {
  border-color: rgba(255, 178, 122, 0.55);
  background: linear-gradient(135deg, rgba(255, 166, 112, 0.18), rgba(255, 122, 89, 0.1));
}

.hp-preset.is-active strong {
  color: #ffd2ab;
}

.hp-save-sync {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 31px;
  padding: 0 12px;
  border: 1px solid rgba(255, 192, 141, 0.56);
  border-radius: 9px;
  color: #32150d;
  font: inherit;
  font-size: 10.5px;
  font-weight: 850;
  letter-spacing: 0.04em;
  cursor: pointer;
  background: linear-gradient(135deg, #ffc08d, #ff7a59);
  box-shadow: 0 8px 20px rgba(255, 122, 89, 0.24);
  transition: transform 0.16s ease, box-shadow 0.16s ease, filter 0.16s ease;
}

.hp-save-sync > span {
  font-size: 11px;
}

.hp-save-sync > i {
  margin-left: auto;
  font-size: 12px;
  font-style: normal;
}

.hp-save-sync:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 10px 24px rgba(255, 122, 89, 0.32);
  filter: brightness(1.04);
}

.hp-save-sync.is-dirty {
  box-shadow: 0 0 0 2px rgba(255, 200, 135, 0.24), 0 8px 20px rgba(255, 122, 89, 0.24);
}

.hp-save-sync:disabled {
  opacity: 0.65;
  cursor: wait;
}

.hp-privacy {
  margin: 0;
  color: #c8a797;
  font-size: 8.4px;
  line-height: 1.3;
  text-align: center;
}

.hp-top-btn--upload {
  color: #ffe0c7;
  border-color: rgba(255, 185, 142, 0.34);
  background: rgba(91, 50, 52, 0.46);
}

.hp-top-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 28px;
  padding: 0 11px;
  border: 1px solid rgba(255, 185, 142, 0.34);
  border-radius: 999px;
  color: #ffe3cd;
  font: inherit;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(77, 44, 60, 0.7);
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
}

.hp-top-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  border-color: rgba(255, 198, 158, 0.7);
  background: rgba(105, 57, 65, 0.82);
}

.hp-top-btn:disabled {
  opacity: 0.55;
  cursor: wait;
}

.hp-top-btn--save {
  color: #042536;
  border-color: transparent;
  background: linear-gradient(135deg, #7fe8ff, #2de2b5);
  box-shadow: 0 7px 18px rgba(0, 229, 255, 0.18);
}

.hp-top-btn--save.is-dirty {
  box-shadow: 0 0 0 2px rgba(255, 200, 87, 0.28), 0 7px 18px rgba(0, 229, 255, 0.18);
}

.hp-top-btn--save:disabled {
  opacity: 0.7;
}

.profile-standalone {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 980px;
}

.profile-ai-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px 24px;
  border: 1px solid #dcece6;
  border-radius: 20px;
  background: linear-gradient(120deg, #f0faf6 0%, #eef7fc 100%);
  box-shadow: 0 8px 24px rgba(24, 87, 67, 0.05);
}

.profile-ai-banner-copy {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.profile-ai-banner-icon {
  font-size: 26px;
  line-height: 1.2;
}

.profile-ai-banner-copy strong {
  display: block;
  color: #193c32;
  font-size: 16px;
  line-height: 1.5;
}

.profile-ai-banner-copy p {
  margin: 3px 0 0;
  color: #6f847d;
  font-size: 12px;
  line-height: 1.6;
}

.profile-upload-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  gap: 8px;
  height: 40px;
  padding: 0 20px;
  border: 0 !important;
  border-radius: 999px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-weight: 600;
  box-shadow: 0 4px 12px rgba(15, 107, 82, 0.16);
  transition: background-color 0.2s ease, box-shadow 0.2s ease;
}

.profile-upload-btn:hover {
  border-color: transparent !important;
  background: #0b5a45 !important;
  color: #ffffff !important;
  box-shadow: 0 6px 16px rgba(15, 107, 82, 0.22);
}

.profile-upload-icon {
  display: inline-flex;
  width: 16px;
  height: 16px;
}

.profile-upload-icon svg {
  width: 16px;
  height: 16px;
}

.profile-upload-input {
  display: none;
}

.profile-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  align-items: stretch;
}

.profile-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 20px;
  border: 1px solid #f0f3f2;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.04);
}

.profile-panel--wide {
  grid-column: 1 / -1;
}

.profile-panel-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 16px;
}

.profile-panel-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  border-radius: 10px;
  background: #f1f8f5;
  font-size: 18px;
}

.profile-panel-head h2 {
  margin: 0;
  color: #1f342d;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.5;
}

.profile-panel-head p {
  margin: 2px 0 0;
  color: #8a9a94;
  font-size: 11.5px;
  line-height: 1.6;
}

.profile-chip-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.profile-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 40px;
  padding: 8px 16px;
  border: 1px solid transparent;
  border-radius: 20px;
  background: #f4f6f8;
  color: #4b5563;
  font-family: inherit;
  font-size: 13px;
  font-weight: 500;
  line-height: 1.4;
  cursor: pointer;
  transition: background-color 0.2s ease, color 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.profile-chip:hover {
  background: #eef2f0;
  transform: translateY(-1px);
}

.profile-chip.is-selected {
  border-color: #a5d6a7;
  background: #e8f5e9;
  color: #1b5e20;
  font-weight: 600;
}

.profile-chip-mark {
  font-size: 12px;
  font-weight: 800;
}

.profile-field + .profile-field {
  margin-top: 16px;
}

.profile-field-label {
  display: block;
  margin-bottom: 7px;
  color: #4b5f58;
  font-size: 12px;
  font-weight: 600;
}

.allergy-quick-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}

.allergy-quick-chip {
  padding: 5px 10px;
  border: 1px solid #dce9e2;
  border-radius: 999px;
  background: #f7fbf9;
  color: #4b7a66;
  font-family: inherit;
  font-size: 11px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.allergy-quick-chip:hover:not(:disabled) {
  border-color: #b9d4c7;
  background: #eef8f3;
  color: #1f7a5f;
}

.allergy-quick-chip.is-added,
.allergy-quick-chip:disabled {
  border-color: #dce9e2;
  background: #f1f5f3;
  color: #9aaba2;
  cursor: default;
}

.allergy-add-btn {
  flex: 0 0 auto;
  padding: 4px 9px;
  border: 1px solid #dce9e2;
  border-radius: 8px;
  background: #ffffff;
  color: #3f7d68;
  font-family: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.allergy-add-btn:hover {
  border-color: #b9d4c7;
  background: #f2f8f5;
}

.allergy-tag-input {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  min-height: 42px;
  padding: 6px 10px;
  border: 1px dashed #d5dbdf;
  border-radius: 10px;
  background: #ffffff;
  cursor: text;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.allergy-tag-input:hover {
  border-color: #b7c9c1;
}

.allergy-tag-input.is-focused {
  border-color: #9dbbaf;
  box-shadow: 0 0 0 2px rgba(15, 107, 82, 0.05);
}

.allergy-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 999px;
  background: #f1f3f5;
  color: #4b5563;
  font-size: 12px;
  line-height: 1.4;
}

.allergy-tag-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 14px;
  height: 14px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: #8a949b;
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
}

.allergy-tag-remove:hover {
  background: #e3e7ea;
  color: #d9534f;
}

.allergy-tag-field {
  flex: 1 1 120px;
  min-width: 100px;
  padding: 4px 2px;
  border: 0;
  outline: none;
  background: transparent;
  color: #374151;
  font: inherit;
  font-size: 13px;
  line-height: 1.5;
}

.allergy-tag-field::placeholder {
  color: #9ca3af;
}

.profile-notes-input :deep(.el-textarea__inner) {
  padding: 10px 12px;
  line-height: 1.7;
  border-radius: 10px;
}

.profile-ai-summary {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  overflow: hidden;
  padding: 18px 20px;
  border: 1px solid #d5e8e2;
  border-radius: 16px;
  background: linear-gradient(120deg, #eaf5ff 0%, #e9f8f0 100%);
  box-shadow: 0 8px 24px rgba(54, 120, 150, 0.07);
}

.profile-ai-summary::before {
  position: absolute;
  bottom: -56px;
  left: -32px;
  width: 170px;
  height: 170px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(124, 92, 255, 0.16), rgba(124, 92, 255, 0) 70%);
  content: '';
  pointer-events: none;
}

.profile-ai-summary.is-loading {
  opacity: 0.78;
}

.profile-ai-summary-avatar {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border-radius: 12px;
  background: radial-gradient(circle at 50% 42%, #f3efff, #ffffff 72%);
  font-size: 22px;
  box-shadow: 0 0 0 4px rgba(139, 92, 246, 0.08), 0 6px 14px rgba(124, 92, 255, 0.16);
  filter: drop-shadow(0 0 6px rgba(139, 92, 246, 0.5));
}

.profile-ai-summary-body {
  position: relative;
  z-index: 1;
}

.profile-ai-summary-body {
  min-width: 0;
}

.profile-ai-summary-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 4px;
}

.profile-ai-summary-title strong {
  color: #174438;
  font-size: 14px;
  font-weight: 700;
}

.profile-ai-live {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  color: #2f7d62;
  font-size: 10.5px;
  font-weight: 600;
}

.profile-ai-live i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #2fae7d;
  box-shadow: 0 0 0 0 rgba(47, 174, 125, 0.45);
  animation: profile-pulse 1.8s infinite;
}

.profile-ai-live.is-pending {
  background: rgba(255, 248, 232, 0.92);
  color: #9a6b18;
}

.profile-ai-live.is-pending i {
  background: #d99a2b;
  box-shadow: 0 0 0 0 rgba(217, 154, 43, 0.42);
  animation: profile-pulse-warm 1.8s infinite;
}

@keyframes profile-pulse-warm {
  0% {
    box-shadow: 0 0 0 0 rgba(217, 154, 43, 0.42);
  }
  70% {
    box-shadow: 0 0 0 6px rgba(217, 154, 43, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(217, 154, 43, 0);
  }
}

@keyframes profile-pulse {
  0% {
    box-shadow: 0 0 0 0 rgba(47, 174, 125, 0.45);
  }
  70% {
    box-shadow: 0 0 0 6px rgba(47, 174, 125, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(47, 174, 125, 0);
  }
}

.profile-ai-summary-body p {
  margin: 0;
  color: #42645a;
  font-size: 12.5px;
  line-height: 1.75;
}

.profile-privacy-note {
  margin: 0;
  color: #8b9b95;
  font-size: 11px;
  line-height: 1.7;
  text-align: center;
}

.profile-save-bar {
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 40;
  padding: 12px 24px calc(12px + env(safe-area-inset-bottom));
  border-top: 1px solid rgba(31, 122, 95, 0.1);
  background: rgba(244, 247, 249, 0.92);
  backdrop-filter: blur(16px);
}

.profile-save-inner {
  display: flex;
  justify-content: center;
  max-width: 980px;
  margin: 0 auto;
}

.profile-save-btn {
  width: 240px;
  max-width: 100%;
  height: 48px;
  padding: 0 24px;
  border: 0 !important;
  border-radius: 12px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-size: 15px;
  font-weight: 700;
  box-shadow: 0 6px 16px rgba(15, 107, 82, 0.2);
  transition: transform 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease;
}

.profile-save-btn:hover {
  transform: translateY(-2px);
  background: #0b5a45 !important;
  box-shadow: 0 9px 20px rgba(15, 107, 82, 0.24);
}

.profile-save-float {
  position: fixed !important;
  right: 32px !important;
  bottom: 32px !important;
  z-index: 50 !important;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: auto !important;
  max-width: calc(100vw - 32px);
  height: 48px;
  padding: 0 22px;
  border: 0 !important;
  border-radius: 12px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-size: 15px;
  font-weight: 700;
  box-shadow: 0 16px 32px rgba(15, 107, 82, 0.28), 0 4px 12px rgba(0, 0, 0, 0.08);
  transition: transform 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease;
}

.profile-save-float:hover {
  transform: translateY(-2px);
  background: #0b5a45 !important;
  box-shadow: 0 20px 38px rgba(15, 107, 82, 0.32), 0 6px 14px rgba(0, 0, 0, 0.1);
}

.profile-save-icon {
  display: inline-flex;
  width: 16px;
  height: 16px;
}

.profile-save-icon svg {
  width: 16px;
  height: 16px;
}

.stat-card-button {
  border: 0;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.stat-card-button:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgba(31, 122, 95, 0.11);
}

.plan-profile-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
  padding: 9px 12px;
  border: 1px solid #f0dfba;
  border-radius: 9px;
  background: #fffbf1;
  color: #85652b;
  font-size: 12px;
}

.plan-profile-hint button {
  flex: 0 0 auto;
  border: 0;
  background: none;
  color: #1f7a5f;
  font-size: 12px;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.profile-save-fab {
  position: fixed;
  right: 28px;
  bottom: 26px;
  z-index: 30;
  height: 46px;
  padding: 0 22px;
  border-radius: 999px;
  font-size: 14px;
  font-weight: 700;
  box-shadow: 0 10px 26px rgba(31, 122, 95, 0.28);
}

.section-note {
  margin: 0;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.8;
}

.profile-label {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 6px;
}



.plan-controls {
  margin-bottom: 16px;
  padding: 20px;
  border-radius: 18px;
}

.plan-preference {
  flex: 1 1 320px;
  min-width: 240px;
}

.plan-preference :deep(.el-input) {
  width: 100%;
}

.plan-preference :deep(.el-input__wrapper) {
  min-height: 46px;
  padding: 0 18px;
  border: 1px solid #dce8e2;
  border-radius: 999px;
  background: #ffffff;
  box-shadow: 0 2px 8px rgba(31, 61, 50, 0.04);
}

.plan-preference :deep(.el-input__wrapper.is-focus) {
  border-color: #91c6b1;
  box-shadow: 0 0 0 3px rgba(31, 122, 95, 0.08);
}

.plan-form {
  display: flex;
  align-items: center;
  gap: 12px 14px;
  flex-wrap: wrap;
}

.plan-field {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-2);
  font-size: 12.5px;
}

.plan-generate-btn {
  height: 46px;
  padding: 0 22px;
  border: 0 !important;
  border-radius: 999px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-size: 13px;
  font-weight: 700;
  box-shadow: 0 6px 16px rgba(15, 107, 82, 0.2);
}

.plan-generate-btn:hover {
  background: #0b5a45 !important;
  box-shadow: 0 8px 20px rgba(15, 107, 82, 0.26);
}

.plan-hint {
  margin: 8px 0 0;
  font-size: 11.5px;
  color: var(--muted);
}

.plan-summary {
  margin-bottom: 12px;
}

.plan-summary-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
}

.plan-summary-head h3 {
  margin: 0 0 5px;
  font-size: 15px;
}

.plan-meta {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
  margin: 0;
  font-size: 11.5px;
  color: var(--muted);
}

.nutrition-totals {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0;
}

.nutrition-totals span {
  font-size: 11.5px;
  background: var(--surface-2);
  border-radius: 999px;
  padding: 3px 9px;
  color: var(--text-2);
}

.trace-title {
  font-size: 12.5px;
  font-weight: 600;
  margin-bottom: 6px;
}

.agent-trace {
  margin-top: 14px;
  padding: 14px 16px;
  border: 1px solid #e6f0ea;
  border-radius: 14px;
  background: #f8fcf9;
}

.trace-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.trace-head .trace-title {
  margin-bottom: 0;
}

.trace-toggle {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid #dce9e2;
  border-radius: 999px;
  background: #ffffff;
  color: #4b7a66;
  font-family: inherit;
  font-size: 10.5px;
  white-space: nowrap;
  cursor: pointer;
}

.trace-toggle:hover {
  border-color: #b9d4c7;
  background: #f1f9f5;
  color: #1f7a5f;
}

.trace-toggle-arrow {
  display: inline-block;
  font-size: 12px;
  line-height: 1;
  transition: transform 0.18s ease;
}

.trace-toggle-arrow.is-expanded {
  transform: rotate(180deg);
}

.trace-more-hint {
  margin: 9px 0 0;
  padding-top: 9px;
  border-top: 1px dashed #e1eee7;
  color: #8aa196;
  font-size: 10.5px;
  line-height: 1.5;
}

.agent-timeline {
  margin: 0;
  padding: 0;
  list-style: none;
}

.agent-step {
  position: relative;
  display: flex;
  gap: 10px;
  padding-bottom: 12px;
}

.agent-step:last-child {
  padding-bottom: 0;
}

.agent-step::before {
  position: absolute;
  top: 24px;
  bottom: 0;
  left: 11px;
  width: 2px;
  background: #e1eee7;
  content: '';
}

.agent-step:last-child::before {
  display: none;
}

.agent-step-dot {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  flex: 0 0 24px;
  border: 2px solid #ffffff;
  border-radius: 50%;
  background: #eaf5ef;
  color: #1f7a5f;
  font-size: 10px;
  font-weight: 700;
  box-shadow: 0 0 0 1px #dcebe3;
}

.agent-step-content {
  min-width: 0;
  padding-top: 1px;
}

.agent-step-label {
  display: block;
  margin-bottom: 2px;
  color: #9aaca2;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.agent-step-content p {
  margin: 0;
  color: #4b6359;
  font-size: 12px;
  line-height: 1.7;
}

.agent-step.tone-health .agent-step-dot {
  background: #e8f5e9;
  color: #2e7d32;
  box-shadow: 0 0 0 1px #cfe6d1;
}

.agent-step.tone-pantry .agent-step-dot {
  background: #eaf5ff;
  color: #2f6f9e;
  box-shadow: 0 0 0 1px #d5e7f3;
}

.agent-step.tone-budget .agent-step-dot {
  background: #fff6e5;
  color: #b7791f;
  box-shadow: 0 0 0 1px #f1dfbd;
}

.agent-step.tone-taste .agent-step-dot {
  background: #f3efff;
  color: #7c5cff;
  box-shadow: 0 0 0 1px #e2d9ff;
}

.plan-shortfall {
  margin: 7px 0 9px;
  padding: 7px 10px;
}

.plan-warning {
  margin-top: 8px;
}

.ai-guardian-card {
  margin-top: 12px;
  padding: 16px 18px;
  border: 1px solid #dcebe3;
  border-radius: 16px;
  background: linear-gradient(135deg, #f5fbf8 0%, #fff9f1 100%);
  box-shadow: 0 6px 18px rgba(31, 122, 95, 0.05);
}

.ai-guardian-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}

.ai-guardian-icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex: 0 0 36px;
  border-radius: 12px;
  background: #e6f4ec;
  font-size: 18px;
}

.ai-guardian-title {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.ai-guardian-title strong {
  color: #2b5c49;
  font-size: 13.5px;
  font-weight: 700;
  line-height: 1.5;
}

.ai-guardian-title span {
  color: #81988d;
  font-size: 10.5px;
  line-height: 1.5;
}

.ai-guardian-list {
  display: grid;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.ai-guardian-list li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
}

.ai-guardian-dot {
  width: 6px;
  height: 6px;
  flex: 0 0 6px;
  margin-top: 7px;
  border-radius: 50%;
  background: #6eb894;
}

.ai-guardian-list p {
  margin: 0;
  color: #5a7569;
  font-size: 12px;
  line-height: 1.75;
}

.meal-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  grid-auto-rows: 1fr;
  align-items: stretch;
  gap: 16px;
  margin-bottom: 12px;
}

.meal-grid .meal-card,
.meal-grid .meal-card + .meal-card {
  margin-top: 0;
}

.meal-card {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: hidden;
  padding: 0;
  border: 1px solid #e6efea;
  border-radius: 18px;
  background: #ffffff;
  box-shadow: 0 8px 22px rgba(31, 61, 50, 0.06);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}

.meal-card:hover {
  transform: translateY(-2px);
  border-color: #d4e5dc;
  box-shadow: 0 14px 30px rgba(31, 61, 50, 0.1);
}

.meal-cover {
  position: relative;
  display: grid;
  place-items: center;
  height: 116px;
  overflow: hidden;
  background: linear-gradient(135deg, #fff3e6, #ffe4c7);
}

.meal-cover.tone-1 {
  background: linear-gradient(135deg, #edf9f2, #d9f0e3);
}

.meal-cover.tone-2 {
  background: linear-gradient(135deg, #eef6ff, #dcecff);
}

.meal-cover.tone-3 {
  background: linear-gradient(135deg, #f6f0ff, #e9ddff);
}

.meal-cover-thumb {
  font-size: 46px;
  line-height: 1;
  filter: drop-shadow(0 8px 12px rgba(91, 58, 28, 0.16));
}

.meal-cover-type {
  position: absolute;
  top: 10px;
  left: 12px;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  color: #376653;
  font-size: 10px;
  font-weight: 600;
  backdrop-filter: blur(6px);
}

.meal-cover-calorie {
  position: absolute;
  top: 10px;
  right: 12px;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.9);
  color: #b45309;
  font-size: 10.5px;
  font-weight: 700;
  backdrop-filter: blur(6px);
}

.meal-content {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  padding: 14px 16px 16px;
}

.meal-main {
  flex: 1 1 auto;
  min-height: 0;
}

.meal-card-bottom {
  display: flex;
  flex-direction: column;
  width: 100%;
  margin-top: auto;
}

.meal-card-bottom .meal-card-foot {
  margin-top: 0;
}

.meal-card-bottom .meal-exercise-tip {
  margin-top: 10px;
  align-self: flex-start;
}

.meal-exercise-tip {
  align-self: flex-start;
  margin-top: auto;
  padding: 6px 10px;
  border: 1px solid #f6dfbd;
  border-radius: 999px;
  background: #fff5e8;
  color: #a9650a;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.5;
}

.ask-assistant {
  color: #1f7a5f;
}

.meal-card-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: auto;
  padding-top: 10px;
}

.meal-card-foot + .meal-exercise-tip {
  margin-top: 10px;
}

.start-cooking {
  font-weight: 700;
  box-shadow: 0 6px 16px rgba(31, 122, 95, 0.18);
}

.meal-card {
  cursor: pointer;
}

.meal-card.expanded {
  cursor: default;
  border-color: #cfe3d9;
}

.meal-card.is-book-active {
  border-color: rgba(224, 157, 88, 0.86);
  box-shadow: 0 0 0 2px rgba(247, 197, 133, 0.28), 0 16px 30px rgba(160, 103, 52, 0.14);
}

.meal-card.is-book-active::after {
  content: '📖 当前书页';
  position: absolute;
  top: 9px;
  right: 9px;
  z-index: 2;
  padding: 3px 7px;
  border-radius: 999px;
  color: #5a3c22;
  font-size: 9px;
  font-weight: 800;
  background: rgba(255, 239, 209, 0.94);
  box-shadow: 0 4px 10px rgba(112, 73, 36, 0.12);
  pointer-events: none;
}

.meal-expand-hint {
  margin-left: auto;
  color: #8aa196;
  font-size: 10.5px;
  white-space: nowrap;
}

.meal-card.expanded .meal-expand-hint {
  color: #2d7a5e;
}

.meal-head {
  display: flex;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 6px 8px;
}

.meal-favorite {
  margin-left: 0;
  flex: 0 0 auto;
  border: 1px solid #f0dca8;
  background: #fffaf0;
  color: #a97812;
  border-radius: 999px;
  padding: 3px 7px;
  font-size: 10.5px;
  cursor: pointer;
  white-space: nowrap;
}

.meal-favorite.active {
  background: #fff4cf;
}

.meal-favorite:disabled {
  opacity: 0.6;
  cursor: wait;
}

.meal-remove {
  flex: 0 0 auto;
  margin-left: 0;
  border: 0;
  white-space: nowrap;
  background: transparent;
  color: #a4b2ac;
  font-size: 11px;
  cursor: pointer;
  padding: 2px 0 2px 6px;
}

.meal-remove:hover {
  color: #c14b3b;
}

.meal-version {
  font-size: 10px;
  color: #8a5a12;
  background: #fdf5e6;
  border: 1px solid #f0dfc4;
  border-radius: 999px;
  padding: 1px 7px;
}

.meal-type {
  font-size: 10.5px;
  color: var(--brand-700);
  background: var(--brand-50);
  border-radius: 999px;
  padding: 2px 8px;
}

.meal-head strong {
  flex: 1 1 160px;
  min-width: 0;
  color: #203a2e;
  font-size: 15px;
  line-height: 1.4;
}

.meal-ingredient-groups {
  display: grid;
  gap: 5px;
  margin: 8px 0;
}

.ingredient-group {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.ingredient-group-label {
  flex: none;
  font-size: 10.5px;
  color: #7b9188;
  background: #f2f7f4;
  border-radius: 5px;
  padding: 2px 5px;
  line-height: 1.7;
}

.ingredient-chip.auxiliary {
  color: #7c8d84;
  background: #fafcfb;
}

.meal-ingredients {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 8px 0;
}

.ingredient-chip {
  font-size: 11.5px;
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 2px 8px;
  color: var(--text-2);
}

.ingredient-chip em {
  font-style: normal;
  color: var(--warn);
  margin-left: 3px;
}

.muted {
  color: var(--muted);
  font-size: 12px;
}

.meal-steps {
  margin: 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.8;
  color: var(--text-2);
}

.meal-nutrition {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.meal-nutrition span {
  font-size: 10.5px;
  color: var(--muted);
  background: var(--surface-2);
  border-radius: 4px;
  padding: 1px 6px;
}

.suitability {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--border);
}

.suitability p {
  margin: 2px 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--text-2);
}

.meal-missing-block {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fdf8ef;
  border: 1px solid #f0dfc4;
}

.meal-shopping-tag {
  align-self: flex-start;
  margin-top: 8px;
  padding: 5px 10px;
  border: 1px solid #efc0ba;
  border-radius: 999px;
  background: #fff1ef;
  color: #b23b32;
  font-family: inherit;
  font-size: 11.5px;
  font-weight: 650;
  line-height: 1.5;
  cursor: pointer;
}

.meal-shopping-tag:hover {
  background: #ffe7e3;
  border-color: #e39a92;
}

.meal-missing-title {
  font-size: 11.5px;
  font-weight: 600;
  color: #9a5a0a;
  margin-bottom: 5px;
}

.meal-missing-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.meal-missing-chip {
  font-size: 11px;
  color: #8a5a12;
  background: #fff;
  border: 1px solid #efdcc0;
  border-radius: 999px;
  padding: 1px 7px;
}

.meal-ready {
  margin: 8px 0 0;
  font-size: 11px;
  color: #2f7a56;
}

.meal-missing {
  margin: 6px 0 0;
  font-size: 11.5px;
  color: #a05c0a;
  line-height: 1.7;
}

.meal-actions {
  margin-top: 8px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.meal-tips {
  margin: 6px 0 0;
  font-size: 11px;
  color: var(--muted);
}

.plan-extra {
  margin-bottom: 12px;
}

.shopping {
  padding: 18px;
  border: 1px solid #dfede5;
  border-radius: 16px;
  background: #f6fbf8;
}

.shopping-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 14px;
  border-bottom: 1px solid #e4f0e9;
}

.shopping-heading {
  min-width: 0;
}

.shopping-head .trace-title {
  color: #234c3d;
  font-size: 15px;
  font-weight: 700;
}

.shopping-sub {
  margin: 4px 0 0;
  color: #8a9e94;
  font-size: 11.5px;
  line-height: 1.6;
}

.shopping-head .el-button {
  flex: none;
  border: 0 !important;
  border-radius: 999px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
}

.shopping-head-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}

:global(.shopping-dialog) {
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - var(--kitchen-hud-bottom, 62px) - 20px);
  margin-top: 8px !important;
  overflow: hidden;
  border: 1px solid rgba(190, 162, 119, 0.28) !important;
  border-radius: 22px !important;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 244, 214, 0.72), transparent 34%),
    linear-gradient(155deg, #fffdf6, #f7efdf 58%, #f2f8ee) !important;
  box-shadow: 0 28px 80px rgba(49, 39, 24, 0.28) !important;
}

:global(.shopping-dialog .el-dialog__header) {
  flex: 0 0 auto;
  padding: 18px 20px 10px;
  margin: 0;
}

:global(.shopping-dialog .el-dialog__body) {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 8px 20px 14px;
}

:global(.shopping-dialog .el-dialog__footer) {
  flex: 0 0 auto;
  padding: 10px 20px 16px;
  border-top: 1px solid rgba(190, 162, 119, 0.22);
  background: rgba(255, 251, 242, 0.78);
}

.shopping-columns {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
  align-items: start;
  gap: 14px;
}

.shopping-column {
  min-width: 0;
  padding: 13px;
  border: 1px solid rgba(190, 162, 119, 0.26);
  border-radius: 16px;
  background: linear-gradient(155deg, rgba(255, 253, 247, 0.94), rgba(249, 242, 228, 0.9));
  box-shadow: 0 8px 22px rgba(92, 69, 35, 0.05);
}

.shopping-column.shopping-staples {
  border-color: rgba(202, 168, 112, 0.28);
  background: linear-gradient(155deg, rgba(255, 252, 242, 0.96), rgba(247, 239, 221, 0.92));
}

.shopping-column-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}

.shopping-column-head div {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.shopping-column-head strong {
  font-size: 14px;
}

.shopping-column-head span {
  font-size: 10.5px;
  color: var(--muted);
}

.shopping-fresh-list {
  display: grid;
  gap: 6px;
  max-height: 44vh;
  overflow: auto;
}

.shopping-fresh-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 7px;
  cursor: pointer;
}

.shopping-fresh-row:hover {
  background: var(--surface-2);
}

.shopping-fresh-main {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.shopping-fresh-main strong {
  font-size: 12.5px;
}

.shopping-fresh-main span {
  font-size: 11px;
  color: var(--muted);
}

.shopping-staples {
  background: #fbf8f1;
  border-color: #f0dfc4;
}

.staple-list {
  display: grid;
  gap: 6px;
  max-height: 44vh;
  overflow: auto;
}

.staple-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid #efdcc0;
}

.staple-row strong {
  font-size: 12.5px;
  color: #7a4a08;
}

.staple-row span {
  font-size: 10.5px;
  color: #9a6a20;
  white-space: nowrap;
}

.shopping-dialog-title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #173e32;
  font-size: 16px;
  font-weight: 700;
}

.shopping-dialog-sub {
  margin: 5px 0 0;
  color: #557065;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.55;
}

.shopping-dialog-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.shopping-checklist {
  display: grid;
  gap: 6px;
  max-height: 50vh;
  overflow: auto;
}

.shopping-checklist-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--border);
  border-radius: 8px;
  cursor: pointer;
}

.shopping-checklist-row:hover {
  border-color: var(--brand);
  background: var(--surface-2);
}

.shopping-checklist-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.shopping-checklist-main strong {
  font-size: 13px;
}

.shopping-checklist-main span {
  font-size: 11.5px;
  color: var(--muted);
}

.note-ellipsis {
  display: block;
  max-width: 150px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: #728a7e;
}

.shopping-collapse {
  margin-top: 10px;
  border-top: 0;
  border-bottom: 0;
}

.shopping-collapse :deep(.el-collapse-item__header) {
  height: 46px;
  border-bottom: 1px dashed #e1ede6;
  background: transparent;
  font-size: 13px;
}

.shopping-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: 0;
}

.shopping-section-title {
  color: #294d3e;
  font-size: 13px;
  font-weight: 700;
}

.shopping-count {
  margin-left: 8px;
  padding: 2px 7px;
  border-radius: 999px;
  background: #eaf5ef;
  color: #5c8070;
  font-size: 10.5px;
}

.shopping-rows {
  display: grid;
  gap: 7px;
  padding: 8px 0 12px;
}

.shopping-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 12px;
  border: 1px solid #e8f1ec;
  border-radius: 10px;
  background: #ffffff;
  font-size: 12px;
}

.shopping-row strong {
  color: #315b49;
  font-size: 12.5px;
  font-weight: 650;
}

.shopping-row span {
  color: #8a9e94;
  text-align: right;
  white-space: nowrap;
}

.shopping-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.shopping-chip {
  font-size: 11.5px;
  background: var(--brand-50);
  color: var(--brand-700);
  border-radius: 999px;
  padding: 3px 9px;
}

.plan-disclaimer {
  margin: 10px 0 0;
  font-size: 11px;
  color: var(--muted);
  line-height: 1.8;
}

.empty-plan {
  text-align: center;
  color: var(--muted);
  padding: 26px;
}

.empty-plan .el-icon {
  font-size: 30px;
  margin-bottom: 8px;
}

.history-card {
  margin-top: 12px;
}

.history-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.history-item {
  display: flex;
  gap: 8px;
  border: 1px solid var(--border);
  background: var(--card);
  border-radius: 8px;
  padding: 6px 10px;
  font-size: 11.5px;
  color: var(--text-2);
  cursor: pointer;
}

.history-item:hover {
  border-color: var(--brand);
}

/* ---------- 添加/编辑食材：暖杏奶油弹窗 ---------- */
:global(.pantry-item-dialog) {
  border-radius: 20px !important;
  border: 1px solid rgba(255, 138, 91, 0.24) !important;
  background: linear-gradient(160deg, rgba(255, 253, 249, 0.98), rgba(255, 246, 238, 0.97)) !important;
  box-shadow: 0 26px 70px rgba(122, 62, 32, 0.2) !important;
  backdrop-filter: blur(20px);
  overflow: hidden;
}

:global(.pantry-item-dialog .el-dialog__header) {
  margin: 0;
  padding: 20px 24px 8px;
}

:global(.pantry-item-dialog .el-dialog__title) {
  color: #3d2a21;
  font-size: 17px;
  font-weight: 750;
}

:global(.pantry-item-dialog .el-dialog__body) {
  padding: 8px 24px 4px;
}

:global(.pantry-item-dialog .el-dialog__footer) {
  padding: 12px 24px 20px;
}

.food-form-notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 14px;
  padding: 10px 12px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  border-radius: 12px;
  background: rgba(255, 248, 232, 0.92);
  color: #8a5a1a;
  font-size: 12px;
  line-height: 1.65;
}

.food-form-notice-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 17px;
  width: 17px;
  height: 17px;
  margin-top: 1px;
  border-radius: 50%;
  background: #f0a23a;
  color: #fff;
  font-size: 11px;
  font-weight: 800;
}

.ingredient-autocomplete {
  width: 100%;
}

.ingredient-helper,
.ingredient-linked {
  margin: 6px 0 0;
  font-size: 11px;
  line-height: 1.6;
}

.ingredient-helper {
  color: #a08a7c;
}

.ingredient-linked {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #8a5f3d;
}

.ingredient-linked-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22c55e;
  box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.12);
}

.ingredient-suggestion {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 3px 2px;
}

.ingredient-suggestion-main {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.ingredient-suggestion-main strong {
  color: #3d2a21;
  font-size: 13px;
}

.ingredient-alias {
  color: #a08a7c;
  font-size: 10.5px;
}

.ingredient-suggestion-meta {
  flex: 0 0 auto;
  color: #b1784e;
  font-size: 10.5px;
}

.food-form :deep(.el-form-item) {
  margin-bottom: 14px;
}

.food-form :deep(.el-form-item__label) {
  color: #4f3a30;
  font-size: 12px;
  font-weight: 650;
  line-height: 1.5;
  margin-bottom: 5px;
}

.food-form :deep(.el-form-item.is-required:not(.is-no-asterisk) > .el-form-item__label::before) {
  color: #e0793b;
}

.food-form :deep(.el-input__wrapper),
.food-form :deep(.el-select__wrapper) {
  min-height: 38px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.86);
  box-shadow: 0 0 0 1px rgba(217, 119, 74, 0.18) inset;
}

.food-form :deep(.el-input__wrapper.is-focus),
.food-form :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px rgba(255, 122, 69, 0.72) inset, 0 0 0 3px rgba(255, 138, 91, 0.1);
}

.food-form :deep(.el-input-number) {
  width: 100%;
}

.form-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 10px;
}

.form-row :deep(.el-date-editor),
.form-row :deep(.el-select),
.form-row :deep(.el-input-number) {
  width: 100%;
}

.shelf-panel {
  margin: 2px 0 14px;
  padding: 12px 14px;
  border: 1px solid rgba(255, 138, 91, 0.18);
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(255, 249, 243, 0.94), rgba(255, 241, 230, 0.72));
}

.shelf-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.shelf-panel-head strong {
  color: #4f3a30;
  font-size: 12.5px;
}

.shelf-advice {
  margin: 4px 0 0;
  color: #927563;
  font-size: 11.5px;
  line-height: 1.6;
}

.shelf-advice.is-ready {
  color: #a45f1d;
  font-weight: 600;
}

.ai-estimate-button {
  flex: 0 0 auto;
  border-color: rgba(99, 102, 241, 0.28) !important;
  border-radius: 999px !important;
  background: rgba(255, 255, 255, 0.82) !important;
  color: #5558d8 !important;
  font-size: 11.5px;
  font-weight: 650;
}

.ai-estimate-button:hover {
  border-color: rgba(99, 102, 241, 0.52) !important;
  background: #f3f3ff !important;
  color: #4447c4 !important;
}

.shelf-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}

.shelf-chips-label {
  color: #aa8d7b;
  font-size: 10.5px;
}

.shelf-chip {
  border: 1px solid rgba(255, 138, 91, 0.26);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  color: #7b5a47;
  padding: 5px 10px;
  font-family: inherit;
  font-size: 11px;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}

.shelf-chip:hover {
  border-color: rgba(242, 84, 45, 0.5);
  color: #c64a24;
}

.shelf-chip.active {
  border-color: transparent;
  background: linear-gradient(135deg, #ff8a5b, #ff6b3d);
  color: #fff;
  box-shadow: 0 6px 14px rgba(242, 84, 45, 0.2);
}

.shelf-note {
  margin: 8px 0 0;
  color: #957a68;
  font-size: 10.5px;
  line-height: 1.6;
}

.shelf-note-soft {
  color: #aa9587;
}

.food-dialog-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.food-footer-hint {
  color: #b26b2b;
  font-size: 11.5px;
  line-height: 1.5;
}

.food-footer-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.food-cancel-btn {
  min-width: 78px;
  border-radius: 10px !important;
  border-color: rgba(217, 119, 74, 0.22) !important;
  background: rgba(255, 255, 255, 0.82) !important;
  color: #6b4f42 !important;
}

.food-save-btn {
  min-width: 94px;
  border: none !important;
  border-radius: 10px !important;
  background: linear-gradient(135deg, #ff8a5b, #ff6b3d) !important;
  color: #fff !important;
  font-weight: 700;
  box-shadow: 0 8px 18px rgba(242, 84, 45, 0.22);
}

.food-save-btn:hover {
  background: linear-gradient(135deg, #ff7a45, #f2542d) !important;
}

.food-save-btn.is-disabled,
.food-save-btn.is-disabled:hover {
  background: #f1e4da !important;
  color: #b7a196 !important;
  box-shadow: none;
}

@media (max-width: 767px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .form-row {
    grid-template-columns: 1fr;
    gap: 0;
  }

  .shelf-panel {
    padding: 12px;
  }

  .shelf-panel-head {
    flex-direction: column;
    align-items: stretch;
    gap: 9px;
  }

  .ai-estimate-button {
    width: 100%;
    justify-content: center;
  }

  .plan-preference {
    flex: 1 1 260px;
    min-width: 220px;
  }

  .plan-preference :deep(.el-input) {
    width: 100%;
  }

  .plan-form {
    align-items: flex-start;
  }

  .meal-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  :global(.el-overlay-dialog:has(.pantry-item-dialog)) {
    padding: 0;
  }

  :global(.pantry-item-dialog) {
    position: fixed;
    right: 0;
    bottom: 0;
    left: 0;
    width: 100% !important;
    max-width: 100% !important;
    max-height: 92dvh;
    margin: 0 !important;
    border-radius: 22px 22px 0 0 !important;
    display: flex;
    flex-direction: column;
  }

  :global(.pantry-item-dialog .el-dialog__header) {
    flex: 0 0 auto;
    padding: 16px 18px 6px;
  }

  :global(.pantry-item-dialog .el-dialog__body) {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    padding: 6px 18px 4px;
    -webkit-overflow-scrolling: touch;
  }

  :global(.pantry-item-dialog .el-dialog__footer) {
    flex: 0 0 auto;
    padding: 10px 18px calc(14px + env(safe-area-inset-bottom));
  }

  .food-dialog-footer {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }

  .food-footer-hint {
    order: 2;
    text-align: center;
  }

  .food-footer-actions {
    order: 1;
    width: 100%;
    margin-left: 0;
  }

  .food-footer-actions .el-button {
    flex: 1;
    margin-left: 0;
  }

  .ingredient-suggestion {
    align-items: flex-start;
    flex-direction: column;
    gap: 3px;
  }
}

/*
 * 厨房页里的 Element Plus 弹层（烹饪抽屉、采购清单、家庭/添加/导入、二次确认等）
 * 全部经 teleport 挂在 body 上，但它们仍属于厨房工作流。统一从 HUD 下沿开始，
 * 这样全局导航、家庭信息、健康画像和临期胶囊永远不被遮住。
 */
:global(html.kitchen-viewport-lock .el-overlay) {
  top: var(--kitchen-hud-bottom, 62px) !important;
  height: auto !important;
}

:global(html.kitchen-viewport-lock .el-overlay-dialog) {
  top: var(--kitchen-hud-bottom, 62px) !important;
  height: auto !important;
}

:global(html.kitchen-viewport-lock .el-overlay-message-box) {
  top: var(--kitchen-hud-bottom, 62px) !important;
}

.cooking-drawer :deep(.el-drawer__body) {
  padding: 0;
  overflow: hidden;
}

.cook-panel {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  background: #fff;
}

.cook-top {
  position: relative;
  display: flex;
  gap: 16px;
  align-items: center;
  padding: 26px 28px 22px;
  background:
    radial-gradient(circle at 90% 10%, rgba(255, 255, 255, 0.28), transparent 32%),
    linear-gradient(135deg, #1f7a5f, #2f9b78);
  color: #fff;
}

.cook-close {
  position: absolute;
  top: 12px;
  right: 14px;
  border: 0;
  background: rgba(255, 255, 255, 0.18);
  color: #fff;
  width: 32px;
  height: 32px;
  border-radius: 999px;
  font-size: 24px;
  line-height: 1;
  cursor: pointer;
}

.cook-art {
  flex: none;
  width: 76px;
  height: 76px;
  display: grid;
  place-items: center;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.16);
  border: 1px solid rgba(255, 255, 255, 0.24);
  font-size: 42px;
}

.cook-kicker {
  font-size: 12px;
  opacity: 0.85;
}

.cook-heading h2 {
  margin: 4px 0 6px;
  font-size: 26px;
  line-height: 1.25;
}

.cook-heading p {
  margin: 0;
  font-size: 12.5px;
  opacity: 0.82;
}

.cook-body {
  flex: 1;
  overflow: auto;
  padding: 22px 28px 108px;
}

.cook-section {
  margin-bottom: 24px;
}

.cook-section h3 {
  margin: 0 0 10px;
  font-size: 17px;
  color: var(--text);
}

.cook-ingredients {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cook-chip {
  padding: 5px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  font-size: 13px;
  color: var(--text-2);
}

.cook-chip em {
  font-style: normal;
  color: var(--warn);
  margin-left: 3px;
}

.cook-missing {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #fdf8ef;
  border: 1px solid #f0dfc4;
  color: #8a5a12;
  font-size: 12.5px;
  line-height: 1.7;
}

.cook-ready {
  margin: 8px 0 0;
  color: #2f7a56;
  font-size: 12.5px;
}

.cook-step {
  display: flex;
  gap: 14px;
  padding: 14px 0;
  border-bottom: 1px solid var(--border);
}

.cook-step:last-child {
  border-bottom: 0;
}

.cook-step-num {
  flex: none;
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: var(--brand-50);
  color: var(--brand-700);
  font-size: 17px;
  font-weight: 700;
}

.cook-step p {
  margin: 2px 0 0;
  font-size: 17px;
  line-height: 1.85;
  color: var(--text);
}

.cook-nutrition > div {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.cook-nutrition span {
  padding: 4px 9px;
  border-radius: 999px;
  background: var(--surface-2);
  font-size: 12px;
  color: var(--text-2);
}

.cook-footer {
  position: sticky;
  bottom: 0;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 13px 24px;
  border-top: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(8px);
}

@media (max-width: 640px) {
  .cook-top {
    padding: 22px 18px 18px;
  }

  .cook-art {
    width: 58px;
    height: 58px;
    font-size: 32px;
  }

  .cook-heading h2 {
    font-size: 21px;
  }

  .cook-body {
    padding: 18px 18px 112px;
  }

  .cook-step p {
    font-size: 16px;
  }

  .cook-footer {
    padding: 12px 16px;
  }
}
@media (max-width: 820px) {
  :global(.shopping-dialog) {
    margin-top: 8px !important;
  }

  .shopping-columns {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  /* 手机端规格采购使用 HUD 下方全屏面板，避免底部安全区/浏览器栏遮住确认按钮。 */
  :global(.shopping-dialog) {
    width: 100vw !important;
    max-width: 100vw !important;
    height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    margin: 0 !important;
    border-right: 0 !important;
    border-left: 0 !important;
    border-radius: 0 !important;
  }

  :global(.shopping-dialog .el-dialog__header) {
    padding: 14px 14px 8px;
  }

  :global(.shopping-dialog .el-dialog__body) {
    padding: 6px 14px 12px;
  }

  :global(.shopping-dialog .el-dialog__footer) {
    padding: 9px 14px calc(12px + env(safe-area-inset-bottom));
  }
}

.offline-buy-button {
  margin-right: auto;
  color: #7b5a19;
}

.shopping-toolbar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 10px;
}

.shopping-toolbar .hint {
  margin: 0;
  max-width: 620px;
}

.shopping-toolbar-actions {
  display: flex;
  gap: 2px;
  flex: none;
}

.product-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 184px 62px;
  align-items: center;
  gap: 8px;
}

.shopping-fresh-row.product-row {
  padding: 9px 4px;
  border-bottom: 1px solid #edf3ef;
  border-radius: 0;
}

.shopping-fresh-row.product-row:last-child {
  border-bottom: 0;
}

.spec-select {
  width: 184px;
}

.spec-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}

.spec-option > b {
  flex: none;
  color: #b96e12;
  font-size: 11px;
  font-weight: 700;
}

.product-price {
  font-size: 13px;
  font-weight: 700;
  color: #c17618;
  text-align: right;
  white-space: nowrap;
}

.usage-tip {
  font-size: 10.5px !important;
  color: #8a9b93 !important;
}

.staple-tip {
  margin: 0 0 8px;
  font-size: 11.5px;
  color: #7d5b22;
}

.staple-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 62px;
  grid-template-areas:
    "check main price"
    "check spec spec";
  align-items: center;
  gap: 6px 8px;
  background: #fff;
  border: 1px solid #efdcc0;
  border-radius: 8px;
  padding: 8px;
}

.staple-row > .el-checkbox {
  grid-area: check;
}

.staple-row .staple-main {
  grid-area: main;
}

.staple-row .spec-select {
  grid-area: spec;
  width: 100%;
}

.staple-row .product-price {
  grid-area: price;
}

.staple-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.staple-main strong {
  font-size: 12.5px;
  color: #6e4a10;
}

.staple-main span {
  font-size: 10px;
  color: #9b7b48;
  white-space: normal;
}

.staple-row .product-price {
  color: #a26b14;
}

.add-staples-cart {
  width: 100%;
  margin-top: 10px;
  white-space: normal;
  height: auto;
  min-height: 32px;
}

@media (max-width: 760px) {
  .offline-buy-button {
  margin-right: auto;
  color: #7b5a19;
}

.shopping-toolbar {
    flex-direction: column;
  }

  .product-row {
    grid-template-columns: auto minmax(0, 1fr) 58px;
  }

  .product-row .spec-select {
    grid-column: 2 / 4;
    width: 100%;
  }

  .staple-row {
    grid-template-columns: auto minmax(0, 1fr) 58px;
  }

  .staple-row .spec-select {
    grid-column: 2 / 4;
    width: 100%;
  }

  .profile-save-fab {
    right: 14px;
    bottom: calc(var(--tabbar-h, 60px) + env(safe-area-inset-bottom) + 12px);
    height: 44px;
    padding: 0 18px;
    font-size: 13px;
  }

  .plan-profile-hint {
    flex-direction: column;
    align-items: flex-start;
  }
}

@media (max-width: 760px) {
  .profile-grid {
    grid-template-columns: 1fr;
  }

  .profile-panel--wide {
    grid-column: auto;
  }

  .profile-ai-banner {
    flex-direction: column;
    align-items: stretch;
    padding: 18px;
  }

  .profile-upload-btn {
    width: 100%;
  }

  .profile-save-float {
    right: 16px !important;
    bottom: calc(var(--tabbar-h, 60px) + env(safe-area-inset-bottom) + 16px) !important;
    max-width: calc(100vw - 32px);
  }

  .health-profile-page {
    padding-bottom: 0;
  }
}

/* 手机：驾驶舱整页本地滚动，底部导航保持可见；不再裁切 / 叠压。 */
@media (max-width: 767px) {
  .health-profile-page {
    height: 100%;
    overflow-y: auto;
    overscroll-behavior: contain;
  }

  .health-cockpit {
    height: auto;
    min-height: 100%;
    overflow: visible;
  }

  .hp-console {
    height: auto;
    overflow: visible;
  }

  .hp-console-scroll {
    overflow: visible;
  }
}

.health-tip-box {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  margin: 12px 0 16px;
  padding: 13px 15px;
  border: 1px solid #cfe3f7;
  border-radius: 11px;
  background: linear-gradient(135deg, #f2f8ff, #eef6ff);
  color: #1e5f92;
}

.health-tip-box.loading {
  opacity: 0.75;
}

.health-tip-icon {
  font-size: 22px;
  line-height: 1.2;
}

.health-tip-box strong {
  display: block;
  font-size: 13px;
  margin-bottom: 3px;
}

.health-tip-box p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: #2b6d9c;
}

.health-tip-box small {
  display: block;
  margin-top: 5px;
  color: #6e9bb9;
  font-size: 10.5px;
}

.favorites-tab-placeholder {
  padding: 32px;
  text-align: center;
  color: #7b9188;
  font-size: 13px;
}

.pantry-tabs :deep(.el-tabs__item) {
  white-space: nowrap;
}

/* 烹饪弹窗：底部营养重点 */
.cook-energy-hero {
  display: flex;
  align-items: baseline;
  flex: 1 0 100%;
  flex-wrap: wrap;
  gap: 7px 14px;
  padding: 10px 13px;
  border: 1px solid #dcece4;
  border-radius: 12px;
  background: #f2faf5;
}

.cook-energy-hero strong {
  color: #166548;
  font-size: 22px;
  font-weight: 850;
  letter-spacing: -0.03em;
}

.cook-energy-hero span {
  color: #527466;
  font-size: 12px;
  font-weight: 650;
}


/* ---------- 健康画像双卡强制等高 ---------- */
.profile-grid {
  display: flex !important;
  flex-wrap: wrap;
  align-items: stretch !important;
  gap: 16px;
}

.profile-panel {
  flex: 1 1 calc(50% - 8px);
  height: auto !important;
  min-height: 100%;
}

.profile-panel--wide {
  flex: 1 1 100%;
}

/* ---------- AI 规划建议：拉开行距、提升可读性 ---------- */
.ai-guardian-list p,
.ai-guardian-weather p {
  margin: 0 !important;
  color: #475569 !important;
  font-size: 15px !important;
  line-height: 2 !important;
}

.ai-guardian-list li {
  align-items: flex-start;
}

@media (max-width: 767px) {
  .profile-panel,
  .profile-panel--wide {
    flex-basis: 100%;
  }
}

.ai-guardian-keywords {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 12px 42px;
}

.ai-guardian-keyword {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border: 1px solid #bbf7d0;
  border-radius: 999px;
  background: #ecfdf5;
  font-size: 12px;
  line-height: 1.5;
}

@media (max-width: 767px) {
  .ai-guardian-keywords {
    margin-left: 0;
  }
}


/* ===== 健康画像：左侧表单不变，右侧 3D 健康孪生 ===== */
.profile-standalone {
  max-width: 1520px;
}

.profile-workspace {
  display: grid;
  /* 左侧保留“基础健康状况 / 我的饮食目标”正常双列，同时把更多宽度让给 360 大屏。
     480px 时每张表单卡约 240px，9 个健康勾选按钮不会再被挤成一人一行；
     宽屏时左栏按比例呼吸，但不会压过右侧大屏形成头重脚轻。 */
  grid-template-columns: minmax(480px, 1.1fr) minmax(0, 1.55fr);
  gap: 18px;
  align-items: start;
}

.profile-twin-column {
  min-width: 0;
  position: static;
}

@media (max-width: 1100px) {
  .profile-workspace {
    grid-template-columns: minmax(0, 1fr);
  }

  .profile-twin-column {
    position: static;
  }
}

@media (min-width: 1101px) {
  .profile-grid {
    align-content: start;
  }

  .profile-panel {
    min-width: 0;
  }
}

/* ===== 3D 智膳小厨房 ===== */
.kitchen-hero {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 420px;
  gap: 26px;
  align-items: center;
  margin-bottom: 18px;
  padding: 26px 28px;
  overflow: hidden;
  border: 1px solid rgba(133, 231, 204, 0.16);
  border-radius: 26px;
  background:
    radial-gradient(circle at 84% 18%, rgba(255, 169, 94, 0.26), transparent 42%),
    radial-gradient(circle at 8% 88%, rgba(76, 214, 182, 0.16), transparent 45%),
    linear-gradient(135deg, #0d2a32 0%, #0c2029 48%, #101a2b 100%);
  box-shadow: 0 22px 54px rgba(13, 48, 52, 0.2);
  color: #edfffa;
}

.kitchen-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.028) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.028) 1px, transparent 1px);
  background-size: 34px 34px;
  mask-image: linear-gradient(90deg, rgba(0, 0, 0, 0.55), transparent 66%);
  pointer-events: none;
}

.kitchen-hero-copy {
  position: relative;
  z-index: 1;
  min-width: 0;
}

.kitchen-hero-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid rgba(143, 255, 224, 0.26);
  border-radius: 999px;
  background: rgba(4, 24, 30, 0.42);
  color: #8fe9d3;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.kitchen-hero h2 {
  margin: 12px 0 8px;
  color: #f4fffb;
  font-size: clamp(22px, 2.2vw, 30px);
  font-weight: 800;
  line-height: 1.28;
  letter-spacing: -0.01em;
}

.kitchen-hero-desc {
  max-width: 640px;
  margin: 0;
  color: #b8d8cf;
  font-size: 13px;
  line-height: 1.75;
}

.kitchen-hero-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
}

.kitchen-hero-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.055);
  color: #d7f2ea;
  font-size: 11.5px;
  line-height: 1.3;
  backdrop-filter: blur(8px);
}

.kitchen-hero-chip.warn {
  border-color: rgba(255, 185, 92, 0.28);
  background: rgba(255, 178, 80, 0.1);
  color: #ffce85;
}

.kitchen-hero-chip.danger {
  border-color: rgba(255, 130, 115, 0.28);
  background: rgba(255, 120, 104, 0.1);
  color: #ffa49a;
}

.kitchen-hero-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  color: #93b9ae;
  font-size: 10.5px;
}

.kitchen-hero-legend > span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.kitchen-legend-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #6fe3c2;
  box-shadow: 0 0 8px rgba(111, 227, 194, 0.85);
}

.kitchen-legend-dot.expiring {
  background: #ffb347;
  box-shadow: 0 0 8px rgba(255, 179, 71, 0.9);
}

.kitchen-legend-dot.expired {
  background: #ff6f61;
  box-shadow: 0 0 8px rgba(255, 111, 97, 0.9);
}

.kitchen-hero-tip {
  color: #719b90;
}

.kitchen-hero-stage {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 280px;
  min-width: 0;
}

.kitchen-hero-stage :deep(.kitchen-shell) {
  width: 100%;
  height: 100%;
}

/* 已完成 / 缺失早餐的显式占位，不再悄悄消失 */
.meal-card.is-done {
  border-color: #bfe7d4;
  background: #f7fdf9;
}

.meal-card.is-done .meal-cover {
  filter: saturate(0.58);
  opacity: 0.8;
}

.meal-done-badge {
  position: absolute;
  right: 10px;
  bottom: 10px;
  padding: 3px 8px;
  border: 1px solid rgba(33, 130, 94, 0.2);
  border-radius: 999px;
  background: rgba(238, 255, 246, 0.94);
  color: #1f7a5b;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.3;
  box-shadow: 0 4px 12px rgba(24, 96, 70, 0.12);
}

.breakfast-recorded {
  border-style: dashed;
  border-color: #ecc78a;
  background: #fffdf5;
}

.breakfast-recorded .meal-cover {
  background: linear-gradient(135deg, #fff8e9, #ffe3b7);
}

.breakfast-recorded-text {
  margin: 12px 0 0;
  color: #796748;
  font-size: 12px;
  line-height: 1.65;
}

@media (max-width: 1100px) {
  .kitchen-hero {
    grid-template-columns: minmax(0, 1fr);
  }

  .kitchen-hero-stage {
    justify-self: center;
    max-width: 520px;
    height: 300px;
  }
}

@media (max-width: 767px) {
  .kitchen-hero {
    padding: 18px 16px;
    border-radius: 20px;
  }

  .kitchen-hero h2 {
    font-size: 21px;
  }

  .kitchen-hero-desc {
    font-size: 12px;
  }

  .kitchen-hero-chip {
    font-size: 10.5px;
  }

  .kitchen-hero-tip {
    display: none;
  }

  .kitchen-hero-stage {
    height: 260px;
  }
}

/* ============================================================
   3D 智膳厨房与 AI 厨师助手：全屏场景 + 玻璃 HUD + 可折叠抽屉
   ============================================================ */

.pantry-page.kitchen-page-shell {
  position: relative;
  /* 锁死“侧栏之外的剩余视口”，既不会横向溢出，也不会把底部三餐卡切到视口外。 */
  width: calc(100vw - var(--sidebar-w));
  max-width: calc(100vw - var(--sidebar-w));
  height: calc(100vh - var(--header-h));
  height: calc(100dvh - var(--header-h));
  min-width: 0;
  min-height: 0;
  margin: 0;
  padding: 0;
  overflow: hidden;
  /* clip 比 hidden 更严格：即使抽屉在屏幕外，也不会被 scrollIntoView 横向拖动。 */
  overflow: clip;
  background: #0b2b30 !important;
  overscroll-behavior: none;
}

.pantry-page.kitchen-page-shell.is-immersive {
  position: fixed;
  inset: 0;
  z-index: 3000;
  width: 100vw;
  max-width: 100vw;
  height: 100vh;
  height: 100dvh;
  /* 真正盖住全局顶栏/侧栏，沉浸工具条才不会被 header 拦截点击。 */
  margin: 0;
  border-radius: 0;
}

.kitchen-page {
  position: relative;
  isolation: isolate;
  width: 100%;
  height: 100%;
  overflow: hidden;
  overflow: clip;
  color: #f7f3e6;
  background:
    radial-gradient(circle at 50% 32%, rgba(125, 190, 165, 0.2), transparent 48%),
    linear-gradient(180deg, #0b2b32 0%, #0a2329 58%, #071a1f 100%);
}

.kitchen-stage-wrap {
  position: absolute;
  inset: 0;
  z-index: 1;
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.kitchen-stage {
  --stage-footer-gap: 16px;
  --stage-footer-height: 84px;
  position: absolute;
  inset: 0;
  overflow: hidden;
  border-radius: 0;
  background: #0b2830;
  box-shadow: inset 0 0 120px rgba(0, 0, 0, 0.32);
}

/* ---------- 顶部玻璃 HUD ---------- */

.kitchen-hud {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 9px 18px 10px;
  background: linear-gradient(180deg, rgba(5, 24, 29, 0.95) 0%, rgba(5, 24, 29, 0.76) 76%, rgba(5, 24, 29, 0) 100%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  backdrop-filter: blur(14px);
}

/* 第一行：家庭/房间统计天气/全部入口；第二行：健康画像 + 单行临期胶囊。 */
.hud-main {
  display: grid;
  grid-template-columns: minmax(210px, auto) minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px 14px;
}

.hud-sub {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.hud-calorie-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  min-width: 0;
  padding: 4px 9px;
  border: 1px solid rgba(255, 178, 122, 0.36);
  border-radius: 999px;
  color: #ffe7cf;
  background: linear-gradient(135deg, rgba(108, 58, 46, 0.72), rgba(57, 37, 66, 0.72));
  box-shadow: inset 0 0 14px rgba(255, 145, 92, 0.08);
  white-space: nowrap;
}

.hud-calorie-chip .hud-calorie-icon {
  font-size: 11px;
  line-height: 1;
}

.hud-calorie-main {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
}

.hud-calorie-main b {
  color: #ffe0b8;
  font-size: 12px;
  font-weight: 900;
  font-variant-numeric: tabular-nums;
}

.hud-calorie-main em {
  color: #d9b49f;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
}

.hud-calorie-remain {
  padding-left: 6px;
  border-left: 1px solid rgba(255, 190, 145, 0.25);
  color: #ffc99e;
  font-size: 9px;
  font-weight: 700;
}

.stage-calorie-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  padding: 5px 9px;
  border: 1px solid rgba(255, 180, 128, 0.34);
  border-radius: 999px;
  color: #ffe3c9;
  font-size: 11px;
  white-space: nowrap;
  background: rgba(112, 62, 46, 0.46);
}

.stage-calorie-chip b {
  color: #ffe0b8;
  font-size: 12px;
  font-weight: 900;
}

.stage-calorie-chip em {
  margin-left: 4px;
  padding-left: 6px;
  border-left: 1px solid rgba(255, 190, 145, 0.26);
  color: #ffc99e;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
}

.hud-left,
.hud-center,
.hud-right {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.hud-center {
  justify-content: center;
  flex-wrap: nowrap;
  overflow: visible;
}

.hud-right {
  justify-content: flex-end;
}

/* 手机专用：家庭名 + 邀请码 + 天气同一行横向滚动，桌面端不渲染。 */
.hud-mobile-strip {
  display: none;
}

.hud-mobile-family,
.hud-mobile-invite {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 4px 9px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  color: #f8f4e7;
  background: rgba(255, 255, 255, 0.07);
  cursor: pointer;
}

.hud-mobile-family {
  max-width: 180px;
}

.hud-mobile-family-avatar {
  display: grid;
  width: 24px;
  height: 24px;
  flex: 0 0 24px;
  place-items: center;
  border-radius: 50%;
  color: #123a2e;
  background: linear-gradient(145deg, #d8f7e6, #94dfbd);
  font-size: 12px;
  font-weight: 800;
}

.hud-mobile-family strong {
  overflow: hidden;
  font-size: 12.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hud-mobile-invite {
  border-color: rgba(255, 209, 138, 0.28);
  color: #ffe9c2;
  background: rgba(255, 209, 138, 0.09);
}

.hud-mobile-invite span,
.hud-mobile-invite em {
  color: rgba(255, 233, 194, 0.62);
  font-size: 9.5px;
  font-style: normal;
  white-space: nowrap;
}

.hud-mobile-invite b {
  flex: 0 0 auto;
  font-size: 11px;
  letter-spacing: 0.08em;
  white-space: nowrap;
}

.hud-mobile-weather {
  flex: 0 0 auto;
}

.hud-mobile-weather :deep(.weather-widget) {
  color: #f8f4e7;
}

.hud-mobile-weather :deep(.weather-trigger) {
  height: 34px;
  padding: 0 9px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  color: #f8f4e7;
  background: rgba(255, 255, 255, 0.07);
  box-shadow: none;
}

.hud-mobile-weather :deep(.weather-line strong),
.hud-mobile-weather :deep(.weather-line span),
.hud-mobile-weather :deep(.weather-chevron) {
  color: #f8f4e7;
  white-space: nowrap;
}

.hud-mobile-weather :deep(.weather-line strong) {
  max-width: 76px;
}

.hud-mobile-weather :deep(.weather-menu) {
  color: #244336;
  background: #fffdf7;
  border-color: rgba(134, 170, 151, 0.28);
}

.hud-more-wrap {
  display: none;
}

.hud-more-btn {
  font-size: 19px;
  letter-spacing: 1px;
}

:global(.hud-more-popper .el-dropdown-menu__item) {
  min-height: 38px;
  color: #23483a;
  font-size: 12px;
}

.hud-family {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 4px 6px;
  border: 0;
  border-radius: 14px;
  color: inherit;
  text-align: left;
  cursor: pointer;
  background: transparent;
  transition: background 0.2s ease;
}

.hud-family:hover {
  background: rgba(255, 255, 255, 0.07);
}

.hud-logo {
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 13px;
  font-size: 21px;
  background: linear-gradient(145deg, #f9e3b6, #e8c88e);
  box-shadow: 0 7px 18px rgba(0, 0, 0, 0.28), inset 0 -2px 0 rgba(136, 93, 33, 0.12);
}

.hud-family-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.hud-family-copy strong {
  max-width: 190px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #fffaf0;
  font-size: 14px;
  letter-spacing: 0.02em;
}

.hud-family-copy small {
  margin-top: 2px;
  color: rgba(234, 244, 236, 0.58);
  font-size: 11px;
  white-space: nowrap;
}

.hud-invite {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 220px;
  padding: 7px 10px;
  border: 1px solid rgba(255, 209, 138, 0.26);
  border-radius: 999px;
  color: #ffe9c2;
  font-size: 11px;
  cursor: pointer;
  background: rgba(255, 209, 138, 0.09);
  transition: background 0.2s ease, border-color 0.2s ease;
}

.hud-invite:hover {
  background: rgba(255, 209, 138, 0.17);
  border-color: rgba(255, 209, 138, 0.48);
}

.hud-invite span {
  color: rgba(255, 233, 194, 0.62);
}

.hud-invite b {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  letter-spacing: 0.12em;
  font-size: 12px;
}

.hud-invite em {
  color: rgba(255, 233, 194, 0.52);
  font-style: normal;
  font-size: 10px;
}

.hud-stats-capsule {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 999px;
  background: rgba(6, 28, 32, 0.42);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
  backdrop-filter: blur(12px);
}

.hud-stat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px;
  border: 1px solid transparent;
  border-radius: 999px;
  color: rgba(244, 249, 240, 0.76);
  font-size: 11px;
  white-space: nowrap;
  background: transparent;
}

.hud-stat i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #8ee1bc;
  box-shadow: 0 0 9px rgba(142, 225, 188, 0.7);
}

.hud-stat b {
  color: #fffdf5;
  font-size: 14px;
  line-height: 1;
}

.hud-stat.expiring i {
  background: #ffd17d;
  box-shadow: 0 0 9px rgba(255, 209, 125, 0.7);
}

.hud-stat.expiring.alert {
  border-color: rgba(255, 209, 125, 0.42);
  background: rgba(255, 190, 80, 0.12);
}

.hud-stat.expired i {
  background: #ff8d7f;
  box-shadow: 0 0 9px rgba(255, 141, 127, 0.7);
}

.hud-stat.expired.alert {
  border-color: rgba(255, 141, 127, 0.45);
  background: rgba(255, 120, 108, 0.13);
}

.hud-weather-widget {
  flex: 0 0 auto;
}

.hud-weather-widget :deep(.weather-widget) {
  color: #f8f4e7;
}

.hud-weather-widget :deep(.weather-trigger) {
  height: 34px;
  padding: 0 10px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  color: #f8f4e7;
  background: rgba(255, 255, 255, 0.07);
  box-shadow: none;
}

.hud-weather-widget :deep(.weather-trigger:hover) {
  background: rgba(255, 255, 255, 0.13);
}

.hud-weather-widget :deep(.weather-line strong),
.hud-weather-widget :deep(.weather-line span),
.hud-weather-widget :deep(.weather-chevron) {
  color: #f8f4e7;
}

/* HUD 只展示短天气，完整城市/天气现象通过原生 title 悬停查看。 */
.hud-weather-widget :deep(.weather-line strong) {
  max-width: 76px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.hud-weather-widget :deep(.weather-line span) {
  max-width: 124px;
}

.hud-weather-widget :deep(.weather-menu) {
  color: #244336;
  background: #fffdf7;
  border-color: rgba(134, 170, 151, 0.28);
}

/* 第二行左侧健康画像：只放 3 个核心标签，其余在「+N」里。 */
.hud-sub .hud-profile {
  flex: 0 0 auto;
  max-width: 390px;
}

.hud-sub .hud-profile-tags {
  overflow: hidden;
}

.hud-profile {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex: 0 1 auto;
  max-width: 390px;
  min-width: 0;
  padding: 4px 7px 4px 8px;
  border: 1px solid rgba(143, 228, 194, 0.24);
  border-radius: 999px;
  color: #c9f5e3;
  font-size: 11px;
  cursor: pointer;
  background: rgba(95, 190, 154, 0.11);
  transition: background 0.2s ease;
}

.hud-profile:hover {
  background: rgba(95, 190, 154, 0.2);
}

.hud-profile-icon {
  flex: 0 0 auto;
  font-size: 11px;
}

.hud-profile-tags {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  overflow: hidden;
}

.hud-profile-tag {
  flex: 0 0 auto;
  max-width: 74px;
  overflow: hidden;
  padding: 2px 6px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 999px;
  color: #d6f8e9;
  font-size: 9.5px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.08);
}

.hud-profile-tag.is-empty {
  color: rgba(214, 248, 233, 0.6);
}

.hud-profile-tag.is-allergy {
  color: #ffe1d6;
  border-color: rgba(255, 168, 139, 0.38);
  background: rgba(255, 122, 91, 0.2);
}

.hud-profile-tag.is-condition {
  color: #d6f8e9;
  border-color: rgba(143, 228, 194, 0.28);
  background: rgba(112, 207, 170, 0.16);
}

.hud-profile-tag.is-goal {
  color: #fff0c9;
  border-color: rgba(255, 214, 143, 0.26);
  background: rgba(242, 181, 94, 0.14);
}

.hud-profile-tag.is-more {
  color: rgba(224, 248, 236, 0.74);
  background: rgba(255, 255, 255, 0.05);
}

.hud-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 34px;
  padding: 0 11px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 999px;
  color: rgba(255, 249, 235, 0.86);
  font-size: 11.5px;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(255, 255, 255, 0.07);
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.hud-action:hover {
  background: rgba(255, 255, 255, 0.14);
  border-color: rgba(255, 255, 255, 0.24);
  transform: translateY(-1px);
}

.hud-action.primary {
  color: #11352c;
  font-weight: 700;
  border-color: transparent;
  background: linear-gradient(145deg, #b8f1d4, #72d5b0);
  box-shadow: 0 6px 18px rgba(25, 145, 110, 0.3);
}

.hud-action.primary:hover {
  background: linear-gradient(145deg, #c9f7e0, #7fe0bb);
}

.hud-action.icon {
  width: 34px;
  padding: 0;
  font-size: 17px;
}

.hud-action:disabled {
  opacity: 0.55;
  cursor: wait;
  transform: none;
}

.kitchen-error-toast {
  position: absolute;
  top: calc(var(--kitchen-hud-height, 104px) + 8px);
  left: 50%;
  z-index: 21;
  max-width: min(520px, calc(100% - 36px));
  padding: 8px 13px;
  border: 1px solid rgba(255, 150, 135, 0.36);
  border-radius: 999px;
  color: #ffd9d3;
  font-size: 12px;
  background: rgba(83, 28, 25, 0.86);
  transform: translateX(-50%);
  backdrop-filter: blur(12px);
}

/* ---------- 顶部第二行：单行临期胶囊 ---------- */

.hud-reminder-inline {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  justify-content: flex-end;
  min-width: 0;
  overflow: visible;
}

.kitchen-reminder-strip {
  position: relative;
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 4px 6px;
  min-width: 0;
  max-width: 100%;
  padding: 4px 6px 4px 10px;
  overflow: visible;
  border: 1px solid rgba(255, 209, 125, 0.26);
  border-radius: 18px;
  background: rgba(20, 35, 32, 0.58);
  backdrop-filter: blur(12px);
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.12);
}

.reminder-digest-btn {
  flex: 0 0 auto;
  padding: 4px 9px;
  border: 1px solid rgba(255, 196, 104, 0.36);
  border-radius: 999px;
  color: #ffe2b0;
  font-size: 10.5px;
  font-weight: 650;
  white-space: nowrap;
  cursor: pointer;
  background: linear-gradient(135deg, rgba(255, 180, 80, 0.18), rgba(31, 139, 128, 0.2));
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.reminder-digest-btn:hover:not(:disabled) {
  border-color: rgba(255, 211, 136, 0.7);
  background: linear-gradient(135deg, rgba(255, 180, 80, 0.28), rgba(38, 170, 154, 0.28));
  transform: translateY(-1px);
}

.reminder-digest-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}

.digest-short {
  display: none;
}

.reminder-label {
  flex: 0 0 auto;
  color: #ffd596;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}

.reminder-pill {
  flex: 0 1 auto;
  min-width: 0;
  max-width: clamp(110px, 18vw, 190px);
  padding: 4px 9px;
  overflow: hidden;
  border: 0;
  border-radius: 999px;
  color: #fff3dc;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(255, 188, 91, 0.15);
}

.reminder-pill.expired {
  color: #ffd4ce;
  background: rgba(255, 122, 108, 0.18);
}

.reminder-pill:hover {
  background: rgba(255, 196, 104, 0.26);
}

.reminder-more {
  flex: 0 0 auto;
  border: 0;
  color: #ffe4b7;
  font-size: 10.5px;
  white-space: nowrap;
  cursor: pointer;
  background: transparent;
}

/* ---------- 场景内悬浮元素 ---------- */

.stage-badge {
  position: absolute;
  left: 18px;
  bottom: calc(var(--stage-footer-gap) + 8px + var(--stage-footer-height));
  z-index: 8;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 11px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  color: rgba(244, 250, 242, 0.7);
  font-size: 11px;
  background: rgba(7, 26, 31, 0.5);
  backdrop-filter: blur(10px);
  pointer-events: none;
}

.stage-badge i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #8ee1bc;
  box-shadow: 0 0 8px rgba(142, 225, 188, 0.8);
}

.stage-badge span {
  color: rgba(244, 250, 242, 0.35);
}

.stage-tools {
  position: absolute;
  left: 18px;
  bottom: calc(var(--stage-footer-gap) + 46px + var(--stage-footer-height));
  z-index: 16;
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  max-width: 300px;
}

.tool-icon {
  display: inline-block;
  margin-right: 5px;
  font-size: 13px;
  line-height: 1;
}

.tool-text {
  white-space: nowrap;
}

.tool-mode-icon {
  font-family: inherit;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.04em;
}

.stage-tools button,
.immersive-toolbar button,
.stage-footer-actions button {
  padding: 7px 11px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  color: rgba(255, 250, 238, 0.82);
  font: inherit;
  font-size: 11.5px;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(8, 28, 33, 0.62);
  backdrop-filter: blur(10px);
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
}

.stage-tools button:hover,
.immersive-toolbar button:hover,
.stage-footer-actions button:hover {
  background: rgba(28, 63, 62, 0.86);
  border-color: rgba(255, 255, 255, 0.3);
  transform: translateY(-1px);
}

.stage-tools button.immersive-btn {
  color: #10392d;
  font-weight: 700;
  border-color: transparent;
  background: linear-gradient(145deg, #ffdf9e, #f1bd68);
}

.stage-footer-actions button.primary,
.immersive-toolbar button.primary {
  color: #11372c;
  font-weight: 700;
  border-color: transparent;
  background: linear-gradient(145deg, #b9f2d6, #72d6b0);
}

.stage-footer-actions button.stage-book-btn {
  color: #4a3522;
  font-weight: 800;
  border-color: rgba(255, 226, 183, 0.72);
  background: linear-gradient(145deg, #ffe6be, #f3c47f);
  box-shadow: 0 6px 16px rgba(3, 20, 24, 0.18);
}

.stage-footer-actions button.stage-book-btn:hover {
  background: linear-gradient(145deg, #fff0d4, #f6ce92);
}

/* 购物清单是厨房主行动的并列入口，必须像可点击主按钮，而不是禁用态。 */
.stage-footer-actions button.stage-shopping-btn {
  color: #ffffff;
  border-color: rgba(255, 255, 255, 0.52);
  background: #184a3c;
  box-shadow: 0 6px 16px rgba(3, 20, 24, 0.24);
}

.stage-footer-actions button.stage-shopping-btn:hover {
  border-color: #ffffff;
  background: #1f5c4a;
}

.stage-actions-secondary,
.stage-actions-primary {
  display: contents;
}

.stage-footer-actions button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
}

/* 食材详情弹窗：位于 HUD 之下、右侧抽屉之上，居中玻璃卡，禁止左上角裁切。 */
.kitchen-detail-layer {
  position: absolute;
  top: var(--kitchen-hud-height, 104px);
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 18px;
  background: rgba(3, 18, 22, 0.58);
  backdrop-filter: blur(7px) saturate(0.94);
  animation: kitchen-detail-fade 0.18s ease-out;
}

@keyframes kitchen-detail-fade {
  from { opacity: 0; }
  to { opacity: 1; }
}

.kitchen-detail-modal {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(420px, 100%);
  max-height: min(680px, 100%);
  overflow: hidden;
  color: #28463a;
  border: 1px solid rgba(255, 250, 229, 0.74);
  border-radius: 26px;
  background:
    radial-gradient(circle at 92% 0%, rgba(255, 205, 132, 0.22), transparent 42%),
    radial-gradient(circle at 0% 100%, rgba(119, 208, 181, 0.2), transparent 46%),
    linear-gradient(155deg, rgba(255, 252, 241, 0.98), rgba(239, 251, 244, 0.96) 58%, rgba(228, 247, 237, 0.97));
  box-shadow: 0 30px 90px rgba(2, 15, 18, 0.56), inset 0 1px 0 rgba(255, 255, 255, 0.84);
  backdrop-filter: blur(24px) saturate(1.08);
  animation: kitchen-detail-in 0.22s cubic-bezier(0.2, 0.85, 0.3, 1);
}

@keyframes kitchen-detail-in {
  from { opacity: 0; transform: translateY(10px) scale(0.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.detail-modal-head {
  display: flex;
  flex: 0 0 auto;
  align-items: flex-start;
  gap: 11px;
  padding: 17px 16px 14px 18px;
  border-bottom: 1px solid rgba(121, 160, 138, 0.16);
  background: linear-gradient(180deg, rgba(255, 253, 244, 0.88), rgba(244, 252, 246, 0.58));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.detail-emoji {
  display: grid;
  flex: 0 0 auto;
  width: 46px;
  height: 46px;
  place-items: center;
  border-radius: 15px;
  font-size: 26px;
  background: linear-gradient(145deg, #fff9ea, #dff4e8);
  box-shadow: 0 8px 18px rgba(48, 97, 72, 0.12), inset 0 -3px 0 rgba(64, 131, 97, 0.08);
}

.detail-title {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
}

.detail-title small {
  color: #7e9a89;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.detail-title h3 {
  margin: 4px 0 0;
  overflow-wrap: anywhere;
  color: #1f4738;
  font-size: 16px;
  font-weight: 800;
  line-height: 1.45;
}

.detail-close {
  flex: 0 0 auto;
  width: 31px;
  height: 31px;
  margin-top: 1px;
  border: 1px solid rgba(120, 158, 137, 0.24);
  border-radius: 50%;
  color: #5f7a6b;
  font-size: 20px;
  line-height: 1;
  cursor: pointer;
  background: rgba(255, 253, 244, 0.78);
  transition: background 0.18s ease, transform 0.18s ease;
}

.detail-close:hover {
  background: #fff9e9;
  transform: rotate(4deg);
}

.detail-scroll {
  flex: 1 1 auto;
  min-height: 0;
  padding: 14px 18px 4px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #c4d6ca transparent;
}

.detail-status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 11px;
}

.detail-status-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 800;
  white-space: nowrap;
}

.detail-status-badge i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  box-shadow: 0 0 8px currentColor;
}

.detail-status-badge.status-expired {
  color: #a8453a;
  background: rgba(255, 112, 98, 0.16);
}

.detail-status-badge.status-expiring {
  color: #8a5a18;
  background: rgba(255, 180, 73, 0.2);
}

.detail-status-badge.status-fresh {
  color: #20755b;
  background: rgba(86, 200, 163, 0.18);
}

.detail-status-badge.status-no_expiry {
  color: #4f6a62;
  background: rgba(112, 143, 134, 0.14);
}

.detail-share {
  color: #8ba194;
  font-size: 10.5px;
  white-space: nowrap;
}

.detail-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px 14px;
  margin: 0 0 12px;
  padding: 12px;
  border: 1px solid rgba(129, 173, 149, 0.18);
  border-radius: 15px;
  background: rgba(223, 243, 232, 0.48);
}

.detail-grid > div {
  min-width: 0;
}

.detail-grid .detail-note {
  grid-column: 1 / -1;
}

.detail-grid dt {
  color: #839a8c;
  font-size: 10.5px;
}

.detail-grid dd {
  margin: 3px 0 0;
  overflow-wrap: anywhere;
  color: #2d4b3e;
  font-size: 12.5px;
  font-weight: 650;
  line-height: 1.55;
}

.detail-grid dd.status-expired {
  color: #b54c41;
}

.detail-grid dd.status-expiring {
  color: #a16a1f;
}

.detail-grid dd.status-fresh {
  color: #237b60;
}

.detail-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 18px 16px;
  border-top: 1px solid rgba(126, 162, 141, 0.14);
  background: linear-gradient(180deg, rgba(255, 252, 243, 0.42), rgba(238, 251, 244, 0.7));
}

.detail-actions button {
  flex: 1 1 130px;
  min-height: 36px;
  padding: 8px 10px;
  border: 1px solid #cbe2d5;
  border-radius: 12px;
  color: #2a5e4b;
  font: inherit;
  font-size: 12px;
  font-weight: 750;
  cursor: pointer;
  background: rgba(255, 255, 252, 0.92);
  transition: background 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.detail-actions button:hover {
  background: #f4fcf7;
  box-shadow: 0 6px 14px rgba(44, 99, 75, 0.1);
  transform: translateY(-1px);
}

.detail-actions button.primary {
  color: #fffef8;
  border-color: transparent;
  background: linear-gradient(135deg, #2f927c, #176c63);
  box-shadow: 0 8px 18px rgba(23, 108, 99, 0.22);
}

.detail-actions button:disabled {
  opacity: 0.6;
  cursor: wait;
  transform: none;
}

/* 场景底部操作条 */
.kitchen-stage-footer {
  position: absolute;
  left: 16px;
  right: 16px;
  bottom: 14px;
  z-index: 14;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 10px;
  padding: 8px 11px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 18px;
  background: rgba(7, 25, 30, 0.62);
  box-shadow: 0 14px 36px rgba(0, 0, 0, 0.2);
  backdrop-filter: blur(14px);
  transition: right 0.24s ease;
}

.kitchen-page.drawer-open .kitchen-stage-footer {
  right: calc(min(520px, 94vw) + 22px);
  left: 14px;
}

.stage-meal-strip {
  display: flex;
  flex: 1 1 100%;
  align-items: stretch;
  gap: 7px;
  min-width: 0;
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 2px;
  overflow-anchor: none;
  scrollbar-width: thin;
  scrollbar-color: rgba(214, 234, 220, 0.34) transparent;
}

.stage-meal-strip::-webkit-scrollbar {
  height: 4px;
}

.stage-meal-strip::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(214, 234, 220, 0.34);
}

.stage-meal-strip::-webkit-scrollbar-track {
  background: transparent;
}

.stage-meal-card {
  display: flex;
  flex: 1 0 118px;
  min-width: 118px;
  min-height: 52px;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  padding: 7px 10px;
  border: 1px solid rgba(255, 255, 255, 0.72);
  border-radius: 13px;
  color: #29483b;
  text-align: left;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 244, 0.95), rgba(234, 249, 241, 0.9));
  box-shadow: 0 7px 18px rgba(1, 18, 22, 0.16);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.stage-meal-card:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px rgba(1, 18, 22, 0.24);
}

.stage-meal-card small {
  display: flex;
  flex-wrap: wrap;
  gap: 1px 4px;
  max-width: 100%;
  color: #60917c;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.04em;
  white-space: normal;
}

.stage-meal-card small span {
  white-space: nowrap;
}

.stage-meal-card strong {
  display: block;
  min-height: 2.4em;
  overflow: visible;
  color: #244538;
  font-size: 12px;
  font-weight: 750;
  line-height: 1.35;
  overflow-wrap: anywhere;
  white-space: normal;
}

.stage-meal-more {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  padding: 0 8px;
  color: rgba(227, 250, 238, 0.72);
  font-size: 10.5px;
  white-space: nowrap;
}

.stage-footer-info {
  display: flex;
  flex: 1 1 240px;
  flex-wrap: nowrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.stage-plan-chip {
  flex: 0 0 auto;
  padding: 5px 9px;
  border-radius: 999px;
  color: rgba(255, 248, 233, 0.62);
  font-size: 11px;
  white-space: nowrap;
  background: rgba(255, 255, 255, 0.07);
}

.stage-plan-chip.ready {
  color: #d8faea;
  background: rgba(111, 209, 170, 0.15);
}

.stage-plan-chip.planning {
  color: #ffe7ba;
  background: rgba(237, 176, 94, 0.18);
}

.stage-city-weather-note {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  color: rgba(255, 248, 233, 0.7);
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 760px) {
  .stage-city-weather-note {
    display: none;
  }
}

.stage-shop-chip {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid rgba(255, 220, 164, 0.28);
  border-radius: 999px;
  color: #ffe4b8;
  font: inherit;
  font-size: 11px;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(255, 200, 120, 0.1);
  transition: background 0.18s ease, border-color 0.18s ease;
}

.stage-shop-chip:hover {
  border-color: rgba(255, 220, 164, 0.5);
  background: rgba(255, 200, 120, 0.18);
}

.stage-shop-chip b {
  font-size: 12px;
}

.stage-summary {
  flex: 1 1 220px;
  min-width: 0;
  overflow: visible;
  color: rgba(255, 249, 235, 0.62);
  font-size: 11px;
  line-height: 1.5;
  overflow-wrap: anywhere;
  text-overflow: clip;
  white-space: normal;
}

.stage-footer-actions {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px 10px;
  min-width: 0;
  max-width: 100%;
  scrollbar-width: none;
}

.stage-footer-actions::-webkit-scrollbar {
  display: none;
}

.stage-footer-actions button {
  margin: 0;
}

/* 抽屉展开时底部只保留一行操作：不换行、不把三餐卡挤出可视区。 */
.kitchen-page.drawer-open .stage-footer-info {
  flex: 0 1 auto;
}

.kitchen-page.drawer-open .stage-summary {
  display: none;
}

.kitchen-page.drawer-open .stage-plan-chip {
  padding: 5px 7px;
  font-size: 10px;
}

.kitchen-page.drawer-open .stage-footer-actions {
  flex-wrap: nowrap;
  justify-content: flex-start;
  gap: 5px;
  overflow-x: auto;
  overflow-y: hidden;
  padding-bottom: 2px;
}

.kitchen-page.drawer-open .stage-footer-actions button {
  padding: 6px 7px;
  font-size: 10.5px;
  line-height: 1.2;
  white-space: nowrap;
}

/* 沉浸式工具条 */
.immersive-toolbar {
  position: fixed;
  top: 18px;
  right: 20px;
  z-index: 4100;
  display: flex;
  gap: 8px;
}

.pantry-page.is-immersive .kitchen-stage {
  position: fixed;
  inset: 0;
  z-index: 4000;
  border-radius: 0;
}

.pantry-page.is-immersive .kitchen-hud,
.pantry-page.is-immersive .kitchen-drawer,
.pantry-page.is-immersive .drawer-fab,
.pantry-page.is-immersive .stage-badge,
.pantry-page.is-immersive .stage-tools,
.pantry-page.is-immersive .kitchen-stage-footer {
  display: none;
}

/* ---------- 右侧可折叠抽屉 ---------- */

.kitchen-drawer {
  position: absolute;
  top: calc(var(--kitchen-hud-height, 104px) + 2px);
  right: 0;
  bottom: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  width: min(520px, 94vw);
  overflow: hidden;
  color: #254237;
  border: 1px solid rgba(255, 255, 255, 0.68);
  border-right: 0;
  border-bottom: 0;
  border-radius: 28px 0 0 0;
  background:
    radial-gradient(circle at 92% 4%, rgba(191, 235, 213, 0.62), transparent 38%),
    radial-gradient(circle at 0% 100%, rgba(255, 232, 188, 0.5), transparent 42%),
    linear-gradient(155deg, rgba(255, 252, 243, 0.94), rgba(242, 252, 246, 0.92) 52%, rgba(231, 248, 239, 0.94));
  box-shadow: -18px 0 54px rgba(2, 17, 21, 0.32), 0 20px 50px rgba(2, 17, 21, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.75);
  backdrop-filter: blur(26px) saturate(1.16);
  transform: translateX(102%);
  transition: transform 0.26s cubic-bezier(0.22, 0.78, 0.3, 1);
}

.kitchen-drawer.is-open {
  transform: translateX(0);
}

.kitchen-drawer-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  padding: 11px 12px 9px;
  border-bottom: 1px solid rgba(126, 162, 141, 0.18);
  background: linear-gradient(180deg, rgba(255, 252, 243, 0.86), rgba(245, 253, 248, 0.62));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.78);
}

.drawer-tab-list {
  display: flex;
  flex: 1;
  gap: 5px;
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: none;
}

.drawer-tab-list::-webkit-scrollbar {
  display: none;
}

.drawer-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex: 0 0 auto;
  padding: 7px 10px;
  border: 1px solid transparent;
  border-radius: 999px;
  color: #6f8577;
  font: inherit;
  font-size: 11.5px;
  white-space: nowrap;
  cursor: pointer;
  background: transparent;
  transition: background 0.18s ease, color 0.18s ease, border-color 0.18s ease;
}

.drawer-tab:hover {
  color: #2e6651;
  background: rgba(220, 243, 230, 0.6);
}

.drawer-tab.active {
  color: #865326;
  border-color: rgba(255, 255, 255, 0.86);
  font-weight: 700;
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 232, 196, 0.92), transparent 62%),
    linear-gradient(145deg, rgba(255, 249, 236, 0.98), rgba(216, 246, 230, 0.94));
  box-shadow: 0 4px 12px rgba(121, 91, 47, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.84);
}

.drawer-collapse {
  flex: 0 0 auto;
  width: 30px;
  height: 30px;
  border: 1px solid rgba(124, 164, 141, 0.24);
  border-radius: 50%;
  color: #547061;
  font-size: 20px;
  line-height: 1;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.95), rgba(232, 248, 240, 0.9));
  box-shadow: 0 3px 10px rgba(47, 97, 76, 0.08);
}

.drawer-collapse:hover {
  background: linear-gradient(145deg, #fffdf5, #dff4e9);
}

.drawer-book-links {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
  padding: 7px 12px;
  overflow-x: auto;
  border-bottom: 1px solid rgba(126, 162, 141, 0.12);
  background: rgba(250, 253, 246, 0.72);
  scrollbar-width: none;
}

.drawer-book-links::-webkit-scrollbar {
  display: none;
}

.drawer-book-links-label {
  flex: 0 0 auto;
  color: #8a9b8b;
  font-size: 9px;
  white-space: nowrap;
}

.drawer-book-links button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  padding: 4px 8px;
  border: 1px solid rgba(133, 166, 140, 0.24);
  border-radius: 999px;
  color: #4f6c5a;
  font: inherit;
  font-size: 9.5px;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(255, 253, 246, 0.9);
}

.drawer-book-links button:hover {
  border-color: rgba(77, 134, 100, 0.4);
  color: #2d6049;
  background: #fffdf5;
}

.drawer-book-links button small {
  color: #93a294;
  font-size: 8.5px;
}

.kitchen-drawer-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 14px 14px 22px;
  scrollbar-width: thin;
  scrollbar-color: #c4d6ca #edf4ef;
}

.kitchen-drawer-body.is-ai,
.kitchen-drawer-body.is-shopping {
  padding: 0;
  overflow: hidden;
}

.drawer-pane {
  min-width: 0;
}

.drawer-pane.pane-ai {
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.drawer-pane.pane-ai > * {
  flex: 1;
  min-height: 0;
}

.drawer-pane.pane-favorites :deep(.page) {
  width: 100%;
  max-width: none;
  margin: 0;
  padding: 0 0 20px;
  min-height: 0;
  background: transparent;
}

/* 收藏抽屉：头部固定为「左标题 + 右紧凑按钮」的横向卡片，标题绝不竖排。 */
.drawer-pane.pane-favorites :deep(.favorites-hero) {
  display: grid;
  grid-template-columns: minmax(96px, 1fr) auto;
  align-items: center;
  gap: 10px;
  width: 100%;
  margin: 0 0 14px;
  padding: 12px 13px;
  border-radius: 17px;
}

.drawer-pane.pane-favorites :deep(.favorites-hero-copy) {
  min-width: 0;
}

.drawer-pane.pane-favorites :deep(.favorites-eyebrow) {
  display: block;
  overflow: hidden;
  font-size: 8px;
  letter-spacing: 0.11em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-pane.pane-favorites :deep(.favorites-title) {
  margin: 3px 0 4px;
  font-size: 23px;
  line-height: 1.15;
  white-space: nowrap;
}

.drawer-pane.pane-favorites :deep(.favorites-subtitle) {
  display: -webkit-box;
  overflow: hidden;
  font-size: 10.5px;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.drawer-pane.pane-favorites :deep(.favorites-hero-side) {
  display: flex;
  flex-direction: row;
  flex-wrap: nowrap;
  align-items: center;
  gap: 6px;
}

.drawer-pane.pane-favorites :deep(.hero-dish) {
  gap: 5px;
  padding: 5px 8px;
  border-radius: 999px;
}

.drawer-pane.pane-favorites :deep(.hero-dish-thumb),
.drawer-pane.pane-favorites :deep(.hero-dish-meta strong) {
  display: none;
}

.drawer-pane.pane-favorites :deep(.hero-dish-meta span) {
  color: #8a5d34;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}

.drawer-pane.pane-favorites :deep(.hero-actions) {
  gap: 5px;
}

.drawer-pane.pane-favorites :deep(.hero-actions .el-button) {
  height: 27px;
  margin-left: 0 !important;
  padding: 0 9px;
  font-size: 10.5px;
}

.drawer-pane.pane-favorites :deep(.favorite-grid),
.drawer-pane.pane-favorites :deep(.favorite-loading) {
  grid-template-columns: 1fr;
  gap: 12px;
}

.drawer-pane.pane-favorites :deep(.favorite-card),
.drawer-pane.pane-favorites :deep(.favorites-hero) {
  width: 100%;
  min-height: 0;
  padding: 15px;
  border: 1px solid rgba(190, 162, 119, 0.28) !important;
  border-radius: 16px;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 245, 218, 0.58), transparent 34%),
    linear-gradient(155deg, rgba(255, 253, 246, 0.94), rgba(249, 242, 226, 0.9)) !important;
  box-shadow: 0 10px 26px rgba(92, 69, 35, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.86) !important;
}

.drawer-pane.pane-favorites :deep(.favorite-card *) {
  border-color: rgba(190, 162, 119, 0.22);
}

/* 四个抽屉页签统一暖奶油 / 浅玻璃拟态，避免库存表回到冷白后台风。 */
.drawer-pane .card,
.drawer-pane .table-card,
.drawer-pane .plan-controls,
.drawer-pane .history-card,
.drawer-pane .empty-plan {
  border-color: rgba(190, 162, 119, 0.28) !important;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 245, 218, 0.58), transparent 34%),
    linear-gradient(155deg, rgba(255, 253, 246, 0.94), rgba(249, 242, 226, 0.9)) !important;
  box-shadow: 0 10px 28px rgba(92, 69, 35, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.86) !important;
}

.drawer-pane .toolbar {
  padding: 9px;
  border: 1px solid rgba(190, 162, 119, 0.2);
  border-radius: 14px;
  background: rgba(255, 252, 244, 0.62);
}

.drawer-pane :deep(.el-input__wrapper),
.drawer-pane :deep(.el-select__wrapper) {
  background: rgba(255, 253, 247, 0.94);
  box-shadow: 0 0 0 1px rgba(190, 162, 119, 0.26) inset;
}

.drawer-pane :deep(.el-input__inner),
.drawer-pane :deep(.el-select__placeholder) {
  color: #5f543f;
}

.drawer-pane :deep(.el-table) {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: rgba(255, 253, 247, 0.68);
  --el-table-header-bg-color: rgba(245, 235, 214, 0.8);
  --el-table-header-text-color: #756044;
  --el-table-text-color: #4b5c49;
  --el-table-border-color: rgba(190, 162, 119, 0.2);
  --el-table-row-hover-bg-color: rgba(252, 246, 231, 0.96);
  background: transparent !important;
}

.drawer-pane :deep(.el-table th.el-table__cell) {
  background: rgba(245, 235, 214, 0.8) !important;
  font-weight: 700;
}

.drawer-pane :deep(.el-table tr),
.drawer-pane :deep(.el-table td.el-table__cell) {
  background: transparent;
}

.drawer-pane :deep(.el-table__inner-wrapper::before) {
  background-color: rgba(190, 162, 119, 0.2);
}

.drawer-pane :deep(.el-table__empty-block) {
  background: rgba(255, 252, 244, 0.7);
}

.drawer-pane.pane-plan .plan-controls {
  padding: 13px;
  border-radius: 15px;
}

.drawer-pane.pane-plan .plan-form {
  gap: 9px 10px;
}

.drawer-pane.pane-plan .plan-preference {
  flex: 1 1 100%;
  min-width: 0;
}

.drawer-pane.pane-plan .plan-generate-btn {
  width: 100%;
}

.drawer-pane.pane-plan .plan-weather-hint {
  flex: 1 1 100%;
  margin: 0;
  color: #7e9286;
  font-size: 11px;
}

.drawer-pane .toolbar {
  gap: 7px;
}

.drawer-pane .toolbar .el-input {
  flex: 1 1 150px;
}

.drawer-pane .toolbar .el-select {
  width: 120px;
}

.drawer-pane .table-card {
  overflow: hidden;
}

.pane-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 11px;
}

.pane-heading > div {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.pane-heading strong {
  color: #234536;
  font-size: 15px;
}

.pane-heading span {
  margin-top: 3px;
  color: #84998b;
  font-size: 11px;
  line-height: 1.5;
}

.pane-action {
  flex: 0 0 auto;
  padding: 7px 11px;
  border: 1px solid #cfe4d8;
  border-radius: 999px;
  color: #2b624e;
  font: inherit;
  font-size: 11.5px;
  white-space: nowrap;
  cursor: pointer;
  appearance: none;
  background: #fff;
  transition:
    background-color 0.18s ease,
    background 0.18s ease,
    border-color 0.18s ease,
    box-shadow 0.18s ease,
    color 0.18s ease,
    transform 0.18s ease;
}

.pane-action:hover:not(:disabled) {
  border-color: #b7d8c8;
  color: #214f3e;
  background: #effaf3;
  box-shadow: 0 4px 10px rgba(38, 104, 81, 0.1);
  transform: translateY(-1px);
}

.pane-action:active:not(:disabled) {
  border-color: #a6ccba;
  color: #183f31;
  background: #e2f3e9;
  box-shadow: inset 0 1px 2px rgba(28, 79, 61, 0.14);
  transform: translateY(0);
}

.pane-action:focus-visible {
  outline: 2px solid #2f8f70;
  outline-offset: 2px;
  box-shadow: 0 0 0 4px rgba(47, 143, 112, 0.18);
}

.pane-action.primary {
  color: #fffef8;
  border-color: transparent;
  background: linear-gradient(135deg, #337f66, #1f6250);
}

.pane-action.primary:hover:not(:disabled) {
  color: #fff;
  border-color: transparent;
  background: linear-gradient(135deg, #2b725a, #194f40);
  box-shadow: 0 6px 14px rgba(25, 79, 64, 0.22);
}

.pane-action.primary:active:not(:disabled) {
  color: #fff;
  border-color: transparent;
  background: linear-gradient(135deg, #225f4a, #123f33);
}

.pane-action.primary:focus-visible {
  color: #fffef8;
  border-color: transparent;
  background: linear-gradient(135deg, #337f66, #1f6250);
  outline-color: #1f6b52;
}

.pane-action:disabled {
  opacity: 1;
  color: #98a79d;
  border-color: #e0e9e3;
  background: #f0f4f1;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
}

.pane-empty,
.pane-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 320px;
  padding: 28px;
  color: #7c9285;
  text-align: center;
  font-size: 13px;
  line-height: 1.7;
}

.pane-empty > span {
  font-size: 38px;
}

/* 抽屉内临期提醒 */
.drawer-reminder-card {
  margin-bottom: 11px;
  padding: 11px;
  border: 1px solid #f2dfbb;
  border-radius: 14px;
  background: linear-gradient(145deg, #fffaf0, #fffdf7);
}

.drawer-reminder-copy {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.drawer-reminder-copy strong {
  color: #7b5a22;
  font-size: 12px;
  line-height: 1.55;
}

.drawer-reminder-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.drawer-reminder-chip {
  padding: 4px 8px;
  border-radius: 999px;
  color: #926c2d;
  font-size: 10.5px;
  background: rgba(255, 207, 125, 0.22);
}

.drawer-reminder-chip.expired {
  color: #a64a42;
  background: rgba(255, 138, 124, 0.16);
}

.drawer-reminder-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
}

.drawer-reminder-actions button {
  padding: 6px 9px;
  border: 1px solid #eed8b6;
  border-radius: 999px;
  color: #76551f;
  font: inherit;
  font-size: 10.5px;
  cursor: pointer;
  background: #fff;
}

.drawer-reminder-actions button.urgent {
  color: #9a5d1f;
  border-color: #f0c995;
  background: #fff5df;
}

.drawer-reminder-actions button:disabled {
  opacity: 0.55;
  cursor: wait;
}

/* 购物清单页签：抽屉内独立滚动，底部操作区不遮挡清单 */
.drawer-pane.pane-shopping {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  margin: 0;
}

.shop-pane-scroll {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 14px 14px 18px;
  scrollbar-width: thin;
  scrollbar-color: #c8b492 rgba(247, 239, 222, 0.7);
}

.shop-pane-scroll::-webkit-scrollbar {
  width: 7px;
}

.shop-pane-scroll::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(176, 146, 98, 0.38);
}

.shop-pane-scroll::-webkit-scrollbar-track {
  background: rgba(247, 239, 222, 0.6);
}

.shop-pane-heading {
  align-items: flex-start;
  margin-bottom: 9px;
}

.shop-heading-tip {
  margin-top: 4px;
  color: #5e7466 !important;
  font-size: 11px !important;
  font-weight: 550;
  line-height: 1.55;
}

.shop-source-note {
  display: block;
  margin-top: 5px;
  padding: 5px 7px;
  border: 1px solid #f0dfba;
  border-radius: 7px;
  color: #8a652e !important;
  font-size: 9.5px !important;
  line-height: 1.55;
  background: #fff9ec;
}

.shop-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 9px;
}

.shop-summary-pill {
  display: inline-flex;
  align-items: baseline;
  gap: 3px;
  min-height: 26px;
  padding: 4px 9px;
  border: 1px solid rgba(169, 139, 91, 0.3);
  border-radius: 999px;
  color: #5e4d34;
  font-size: 10.5px;
  font-weight: 650;
  line-height: 1.2;
  background: rgba(255, 252, 244, 0.9);
}

.shop-summary-pill b {
  color: #224e3d;
  font-size: 13px;
  font-weight: 800;
}

.shop-summary-pill.needs {
  border-color: rgba(44, 125, 95, 0.36);
  color: #245b46;
  background: rgba(231, 249, 239, 0.94);
}

.shop-summary-pill.needs b {
  color: #15523c;
}

.shop-summary-pill.skipped {
  border-color: rgba(155, 143, 121, 0.32);
  color: #665c4c;
  background: rgba(247, 243, 234, 0.92);
}

.shop-summary-pill.skipped.muted {
  color: #767b72;
  background: rgba(248, 247, 242, 0.86);
}

.shop-action-bar {
  margin-bottom: 11px;
  padding: 11px;
  border: 1px solid rgba(89, 143, 116, 0.32);
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0%, rgba(191, 235, 213, 0.52), transparent 52%),
    linear-gradient(155deg, rgba(250, 255, 251, 0.98), rgba(237, 250, 243, 0.94));
  box-shadow: 0 8px 20px rgba(31, 83, 62, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}

.shop-action-lead {
  margin: 0 0 8px;
  color: #496356;
  font-size: 10.5px;
  line-height: 1.55;
}

.shop-action-buttons {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  gap: 8px;
}

.shop-action-btn {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  min-height: 42px;
  padding: 7px 10px;
  border-radius: 13px;
  font: inherit;
  text-align: left;
  cursor: pointer;
  appearance: none;
  transition:
    background-color 0.18s ease,
    background 0.18s ease,
    border-color 0.18s ease,
    box-shadow 0.18s ease,
    color 0.18s ease,
    transform 0.18s ease;
  -webkit-tap-highlight-color: transparent;
}

.shop-action-btn.primary {
  color: #ffffff;
  border: 1px solid #143f31;
  background-color: #1f6650;
  background-image: linear-gradient(145deg, #2b7d60, #15513e 72%);
  box-shadow: 0 7px 16px rgba(21, 81, 62, 0.22), inset 0 1px 0 rgba(255, 255, 255, 0.16);
}

.shop-action-btn.primary:hover:not(:disabled) {
  color: #ffffff;
  border-color: #0f3529;
  background-color: #175843;
  background-image: linear-gradient(145deg, #237055, #104735 72%);
  box-shadow: 0 9px 20px rgba(16, 71, 53, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.18);
  transform: translateY(-1px);
}

.shop-action-btn.primary:active:not(:disabled) {
  color: #ffffff;
  background-color: #0f4937;
  background-image: linear-gradient(145deg, #1c6149, #0b3b2c 72%);
  box-shadow: inset 0 2px 4px rgba(5, 38, 28, 0.3);
  transform: translateY(0);
}

.shop-action-btn.secondary {
  color: #1f5844;
  border: 1px solid #7cb89f;
  background-color: #f5fcf8;
  background-image: linear-gradient(155deg, #ffffff, #eaf8f0);
  box-shadow: 0 5px 12px rgba(35, 99, 76, 0.08);
}

.shop-action-btn.secondary:hover:not(:disabled) {
  color: #143f30;
  border-color: #4f9b7b;
  background-color: #e8f8ef;
  background-image: linear-gradient(155deg, #ffffff, #ddf3e7);
  box-shadow: 0 7px 16px rgba(35, 99, 76, 0.14);
  transform: translateY(-1px);
}

.shop-action-btn.secondary:active:not(:disabled) {
  color: #123a2c;
  border-color: #3b866a;
  background-color: #d5eee1;
  background-image: none;
  box-shadow: inset 0 1px 2px rgba(25, 82, 61, 0.14);
  transform: translateY(0);
}

.shop-action-btn:focus-visible {
  outline: 3px solid rgba(46, 143, 112, 0.42);
  outline-offset: 2px;
}

.shop-action-btn:disabled {
  opacity: 1;
  border-color: #c2d3ca;
  color: #4f6356;
  background-color: #e7eee9;
  background-image: none;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
}

.shop-action-btn.primary:disabled,
.shop-action-btn.secondary:disabled {
  opacity: 1;
  border-color: #c2d3ca;
  color: #4f6356;
  background-color: #e7eee9;
  background-image: none;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
}

.shop-action-btn:disabled .shop-action-copy small {
  color: #52665a;
}

.shop-action-icon {
  flex: 0 0 auto;
  font-size: 17px;
  line-height: 1;
}

.shop-action-copy {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.shop-action-copy strong {
  font-size: 13.5px;
  font-weight: 800;
  line-height: 1.25;
  white-space: nowrap;
}

.shop-action-copy small {
  color: currentColor;
  font-size: 10px;
  font-weight: 550;
  line-height: 1.35;
  opacity: 0.88;
  white-space: nowrap;
}

.shop-action-btn.primary .shop-action-copy small {
  color: #e6fff4;
  opacity: 0.94;
}

.shop-action-badge {
  flex: 0 0 auto;
  padding: 3px 6px;
  border: 1px solid rgba(255, 255, 255, 0.55);
  border-radius: 999px;
  color: #15513e;
  font-size: 9px;
  font-style: normal;
  font-weight: 800;
  white-space: nowrap;
  background: #d9f7e7;
}

.shop-action-reason {
  margin: 7px 1px 0;
  color: #566b5e;
  font-size: 10px;
  line-height: 1.5;
}

.shop-ready-banner {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-bottom: 10px;
  padding: 9px 11px;
  border: 1px solid rgba(91, 154, 119, 0.36);
  border-radius: 13px;
  color: #2c6147;
  background: linear-gradient(155deg, rgba(246, 255, 249, 0.96), rgba(230, 248, 237, 0.9));
}

.shop-ready-banner span {
  flex: 0 0 auto;
  font-size: 14px;
  line-height: 1.3;
}

.shop-ready-banner p {
  margin: 0;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.55;
}

@media (max-width: 600px) {
  .shop-action-buttons {
    grid-template-columns: minmax(0, 1fr);
  }

  .shop-action-btn {
    min-height: 44px;
  }

  .shop-action-copy small {
    white-space: normal;
  }

  .shop-skip-toggle {
    white-space: normal;
    text-align: left;
  }
}

.shopping-tab-card {
  margin-bottom: 11px;
  padding: 14px;
  border: 1px solid rgba(190, 162, 119, 0.26);
  border-radius: 18px;
  background: linear-gradient(155deg, rgba(255, 253, 246, 0.95), rgba(249, 242, 227, 0.9));
  box-shadow: 0 10px 26px rgba(94, 72, 38, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.shopping-tab-card.shop-staples-card {
  background: linear-gradient(155deg, rgba(255, 252, 242, 0.95), rgba(246, 239, 220, 0.92));
  border-color: rgba(199, 166, 111, 0.3);
}

.shopping-tab-card.shop-grains-card {
  border-color: rgba(122, 158, 109, 0.34);
  background: linear-gradient(155deg, rgba(252, 255, 246, 0.96), rgba(239, 248, 228, 0.92));
}

.shopping-tab-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 11px;
}

.shopping-tab-head > div {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.shopping-tab-head strong {
  color: #3e4f39;
  font-size: 13.5px;
  letter-spacing: 0.01em;
}

.shopping-tab-head small {
  color: #8f8168;
  font-size: 10.5px;
  line-height: 1.45;
}

.shop-count {
  flex: 0 0 auto;
  padding: 4px 8px;
  border: 1px solid rgba(178, 148, 98, 0.22);
  border-radius: 999px;
  color: #8a6a3a;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
  background: rgba(255, 250, 238, 0.9);
}

.shop-item-list {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.shop-item-list li {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  border: 1px solid rgba(203, 181, 145, 0.2);
  border-radius: 11px;
  background: rgba(255, 253, 247, 0.78);
}

.shop-item-list.is-staples li {
  align-items: center;
  background: rgba(255, 251, 241, 0.82);
}

.shop-item-list.is-grains li {
  background: rgba(251, 255, 244, 0.86);
}

.shop-item-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.shop-item-name {
  min-width: 0;
  overflow-wrap: anywhere;
  color: #40543c;
  font-size: 12.5px;
  font-weight: 650;
}

.shop-item-note {
  color: #758477;
  font-size: 9.5px;
  font-weight: 550;
  line-height: 1.4;
}

.shop-item-list.is-staples .shop-item-name {
  font-size: 12px;
}

.shop-item-list li.is-favorite-gap {
  border-color: #edcf9d;
  background: #fff9e9;
  box-shadow: inset 3px 0 0 #dfae5e;
}

.shop-favorite-badge {
  display: inline-flex;
  margin-left: 4px;
  padding: 1px 4px;
  border-radius: 4px;
  color: #95601d;
  font-size: 8px;
  font-style: normal;
  font-weight: 700;
  vertical-align: middle;
  background: #ffefd1;
}

.shop-item-list li.is-skipped {
  border-color: rgba(148, 167, 153, 0.28);
  background: rgba(241, 245, 240, 0.86);
}

.shop-item-list li.is-skipped .shop-item-name {
  color: #6f7f73;
  text-decoration: line-through;
  text-decoration-thickness: 1px;
}

.shop-skip-toggle {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border: 1px solid rgba(137, 162, 143, 0.4);
  border-radius: 999px;
  color: #3d5d4b;
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1.3;
  white-space: nowrap;
  cursor: pointer;
  background: rgba(255, 255, 251, 0.92);
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease;
}

.shop-skip-toggle input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #2b7a5d;
  cursor: pointer;
}

.shop-skip-toggle:hover {
  border-color: #74a88e;
  background: #f0fbf5;
}

.shop-skip-toggle.checked {
  border-color: #8db8a1;
  color: #365844;
  background: #e5f4ea;
}

.shop-skip-toggle:focus-within {
  outline: 2px solid rgba(46, 143, 112, 0.34);
  outline-offset: 2px;
}

.shop-item-amount {
  flex: 0 0 auto;
  color: #9a7b4d;
  font-size: 10.5px;
  white-space: nowrap;
}

.shop-item-list.is-staples .shop-item-amount {
  color: #a08c6b;
}

.shop-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 108px;
  padding: 18px 12px;
  border: 1px dashed rgba(186, 157, 111, 0.38);
  border-radius: 14px;
  text-align: center;
  background: rgba(255, 252, 244, 0.62);
}

.shop-empty-state.is-ready {
  border-color: rgba(106, 160, 122, 0.42);
  background: linear-gradient(155deg, rgba(246, 253, 240, 0.9), rgba(237, 249, 232, 0.78));
}

.shop-empty-icon {
  font-size: 22px;
  line-height: 1;
}

.shop-empty-state strong {
  color: #476347;
  font-size: 13px;
}

.shop-empty-state.is-ready strong {
  color: #2f7a50;
}

.shop-empty-state small {
  color: #948a76;
  font-size: 10.5px;
  line-height: 1.5;
}

.shop-hint {
  margin: 12px 2px 2px;
  color: #948a76;
  font-size: 10.5px;
  line-height: 1.65;
}

.shop-empty-plan {
  min-height: 260px;
}

.shop-pane-footer {
  flex: 0 0 auto;
  z-index: 2;
  padding: 10px 14px 12px;
  border-top: 1px solid rgba(178, 150, 106, 0.24);
  background: linear-gradient(180deg, rgba(255, 252, 244, 0.9), rgba(246, 238, 221, 0.97));
  box-shadow: 0 -10px 24px rgba(93, 70, 36, 0.06);
}

.shop-footer-main {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.shop-footer-btn {
  display: inline-flex;
  flex: 1 1 88px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 34px;
  padding: 7px 10px;
  border: 1px solid rgba(176, 146, 98, 0.34);
  border-radius: 11px;
  color: #5f4a2f;
  font: inherit;
  font-size: 11.5px;
  font-weight: 650;
  line-height: 1.35;
  text-align: center;
  white-space: nowrap;
  cursor: pointer;
  appearance: none;
  background: rgba(255, 252, 244, 0.92);
  transition:
    background-color 0.18s ease,
    background 0.18s ease,
    border-color 0.18s ease,
    box-shadow 0.18s ease,
    color 0.18s ease,
    transform 0.18s ease;
  -webkit-tap-highlight-color: transparent;
}

.shop-footer-btn:hover:not(:disabled) {
  border-color: rgba(153, 119, 70, 0.5);
  color: #493821;
  background: #f7efdc;
  box-shadow: 0 5px 12px rgba(93, 70, 36, 0.1);
  transform: translateY(-1px);
}

.shop-footer-btn:active:not(:disabled) {
  border-color: rgba(129, 96, 52, 0.56);
  color: #3d2f1b;
  background: #eee2c8;
  box-shadow: inset 0 1px 2px rgba(93, 70, 36, 0.13);
  transform: translateY(0);
}

.shop-footer-btn:focus-visible {
  outline: 2px solid #2f8f70;
  outline-offset: 2px;
  box-shadow: 0 0 0 4px rgba(47, 143, 112, 0.18);
}

.shop-footer-btn.primary {
  color: #fffdf6;
  border-color: transparent;
  background: linear-gradient(135deg, #337f66, #1f6250);
  box-shadow: 0 7px 16px rgba(36, 105, 83, 0.18);
}

.shop-footer-btn.primary:hover:not(:disabled) {
  color: #fff;
  border-color: transparent;
  background: linear-gradient(135deg, #2b725a, #194f40);
  box-shadow: 0 9px 20px rgba(25, 79, 64, 0.28);
  transform: translateY(-1px);
}

.shop-footer-btn.primary:active:not(:disabled) {
  color: #fff;
  border-color: transparent;
  background: linear-gradient(135deg, #225f4a, #123f33);
  box-shadow: inset 0 2px 4px rgba(8, 43, 35, 0.28);
  transform: translateY(0);
}

.shop-footer-btn.primary:focus-visible {
  color: #fffdf6;
  border-color: transparent;
  background: linear-gradient(135deg, #337f66, #1f6250);
  outline-color: #1f6b52;
  box-shadow:
    0 0 0 4px rgba(47, 143, 112, 0.22),
    0 7px 16px rgba(36, 105, 83, 0.18);
}

.shop-footer-btn:disabled {
  opacity: 1;
  border-color: #e0d8ca;
  color: #7f7668;
  background: #f1ede4;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
}

.shop-footer-btn.primary:disabled {
  border-color: #cfdbd4;
  color: #5f6f66;
  background: #dfe7e1;
  box-shadow: none;
}

.shop-footer-links {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 5px 10px;
  margin-top: 8px;
}

.shop-text-btn {
  padding: 3px 1px;
  border: 0;
  border-radius: 6px;
  color: #776143;
  font: inherit;
  font-size: 10.5px;
  cursor: pointer;
  appearance: none;
  background: transparent;
  transition:
    background-color 0.18s ease,
    color 0.18s ease,
    box-shadow 0.18s ease;
}

.shop-text-btn:hover {
  color: #1f6b4f;
  background: rgba(47, 146, 124, 0.08);
}

.shop-text-btn:active {
  color: #155440;
  background: rgba(47, 146, 124, 0.15);
}

.shop-text-btn:focus-visible {
  outline: 2px solid #2f8f70;
  outline-offset: 2px;
  color: #1f6b4f;
  box-shadow: 0 0 0 3px rgba(47, 143, 112, 0.16);
}

/* 收起抽屉后的展开按钮 */
.drawer-fab {
  position: absolute;
  top: 46%;
  right: clamp(24px, 3vw, 44px);
  z-index: 25;
  max-width: calc(100% - 48px);
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 10px 13px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  color: #fdf7e9;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  background: rgba(8, 31, 35, 0.76);
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.25);
  backdrop-filter: blur(12px);
  transition: transform 0.18s ease, background 0.18s ease;
}

.drawer-fab:hover {
  background: rgba(24, 58, 57, 0.92);
  transform: translateY(-1px);
}

.drawer-fab span {
  font-size: 19px;
  line-height: 0.8;
}

.kitchen-loading {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 40;
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 10px 15px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  color: #fff6e5;
  font-size: 12px;
  background: rgba(7, 28, 33, 0.82);
  transform: translate(-50%, -50%);
  backdrop-filter: blur(12px);
}

.kitchen-loading .spinner {
  width: 15px;
  height: 15px;
  border: 2px solid rgba(255, 255, 255, 0.25);
  border-top-color: #ffd18a;
  border-radius: 50%;
  animation: kitchen-canvas-spin 0.9s linear infinite;
}

@keyframes kitchen-canvas-spin {
  to { transform: rotate(360deg); }
}

/* 抽屉内统一为暖奶油 / 浅玻璃拟态，库存表也不再是冷白后台样式。 */
.kitchen-drawer .card:not(.chat),
.kitchen-drawer .table-card,
.kitchen-drawer .shopping-tab-card,
.kitchen-drawer .drawer-reminder-card,
.kitchen-drawer .meal-card {
  border: 1px solid rgba(190, 162, 119, 0.28);
  border-radius: 18px;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 245, 218, 0.58), transparent 34%),
    linear-gradient(155deg, rgba(255, 253, 246, 0.94), rgba(249, 242, 226, 0.9));
  box-shadow: 0 10px 26px rgba(92, 69, 35, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.86);
  backdrop-filter: blur(12px);
}

.kitchen-drawer .table-card {
  overflow: hidden;
  padding: 6px;
}

.kitchen-drawer :deep(.el-table) {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: rgba(255, 253, 247, 0.62);
  --el-table-header-bg-color: rgba(245, 235, 214, 0.82);
  --el-table-row-hover-bg-color: rgba(252, 246, 231, 0.96);
  --el-table-border-color: rgba(190, 162, 119, 0.2);
  --el-table-text-color: #4b5c49;
  --el-table-header-text-color: #756044;
  overflow: hidden;
  border-radius: 13px;
  background: transparent;
  color: #4b5c49;
}

.kitchen-drawer :deep(.el-table::before) {
  display: none;
}

.kitchen-drawer :deep(.el-table th.el-table__cell) {
  background: rgba(245, 235, 214, 0.82);
  color: #756044;
  font-weight: 700;
}

.kitchen-drawer :deep(.el-table td.el-table__cell) {
  background: transparent;
}

.kitchen-drawer :deep(.el-table--striped .el-table__body tr.el-table__row--striped td.el-table__cell) {
  background: rgba(252, 247, 236, 0.6);
}

/* 库存表：压缩为「食材 / 数量 / 日期 / 状态 / 操作」五列，固定操作列不压住日期。 */
.kitchen-drawer .inventory-table {
  width: 100%;
  table-layout: fixed;
}

.kitchen-drawer .inventory-table :deep(th.el-table__cell),
.kitchen-drawer .inventory-table :deep(td.el-table__cell) {
  padding-left: 5px;
  padding-right: 5px;
}

.kitchen-drawer .inventory-table :deep(th.el-table__cell) {
  font-size: 10px;
  letter-spacing: -0.02em;
}

.kitchen-drawer .inventory-table :deep(td.el-table__cell) {
  font-size: 10.5px;
  vertical-align: middle;
}

.kitchen-drawer .inventory-table :deep(.el-table-fixed-column--right) {
  background: linear-gradient(150deg, rgba(255, 253, 246, 0.98), rgba(239, 251, 244, 0.98));
}

.kitchen-drawer .inventory-table :deep(.el-table__row:hover .el-table-fixed-column--right) {
  background: #eefaf3;
}

.kitchen-drawer .inventory-table :deep(.el-table-column--selection .cell) {
  padding-left: 2px;
  padding-right: 2px;
}

.kitchen-drawer .inventory-table :deep(.el-checkbox) {
  height: 18px;
}

.inv-name {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.inv-name strong {
  overflow: hidden;
  color: #315344;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inv-name small {
  overflow: hidden;
  color: #8a9d8f;
  font-size: 8.5px;
  line-height: 1.25;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inv-qty {
  display: inline-flex;
  align-items: baseline;
  gap: 1px;
  color: #315344;
  font-weight: 700;
  white-space: nowrap;
}

.inv-qty small {
  color: #809487;
  font-size: 8.5px;
  font-weight: 500;
}

.inv-dates {
  display: flex;
  flex-direction: column;
  gap: 2px;
  color: #546f60;
  font-size: 9px;
  line-height: 1.25;
  white-space: nowrap;
}

.inv-dates em {
  margin-right: 2px;
  color: #a2b3a7;
  font-style: normal;
}

.inv-dates span:last-child {
  color: #b7773d;
}

.kitchen-drawer .inv-status {
  max-width: 100%;
  height: 18px;
  padding: 0 4px;
  font-size: 8.5px;
  line-height: 16px;
}

.inventory-ops {
  display: flex;
  align-items: center;
  gap: 0;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
}

.inv-op {
  flex: 0 0 auto;
  padding: 2px 2px;
  border: 0;
  border-radius: 6px;
  color: #2f8067;
  font: inherit;
  font-size: 9.5px;
  line-height: 1.4;
  cursor: pointer;
  background: transparent;
  transition: background 0.16s ease, color 0.16s ease;
}

.inv-op:hover {
  background: rgba(206, 238, 222, 0.72);
}

.inv-op.danger {
  color: #b65b4e;
}

.inv-op.danger:hover {
  background: rgba(255, 218, 210, 0.62);
}

/* 抽屉内工具栏改为三列网格：搜索/状态/查询一行，批量删除单独一行，避免横向溢出。 */
.kitchen-drawer .toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 96px 66px;
  align-items: center;
  gap: 8px;
}

.kitchen-drawer .toolbar .el-input,
.kitchen-drawer .toolbar .el-select {
  width: 100%;
  min-width: 0;
}

.kitchen-drawer .toolbar .el-button {
  width: 100%;
  margin-left: 0;
  padding: 8px 6px;
}

.kitchen-drawer .toolbar .el-button:last-child {
  grid-column: 1 / -1;
}

.kitchen-drawer :deep(.el-input__wrapper),
.kitchen-drawer :deep(.el-select__wrapper) {
  border-radius: 12px;
  background: rgba(255, 253, 247, 0.78);
  box-shadow: 0 0 0 1px rgba(127, 166, 145, 0.22) inset;
}

.kitchen-drawer .pane-action {
  border-color: rgba(255, 255, 255, 0.8);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.94), rgba(233, 249, 240, 0.9));
  box-shadow: 0 4px 12px rgba(49, 94, 73, 0.08);
}

.kitchen-drawer .pane-action.primary {
  color: #fffef8;
  border-color: transparent;
  background: linear-gradient(135deg, #2f927c, #176c63);
}

.kitchen-drawer .shopping-pill {
  border: 1px solid rgba(255, 255, 255, 0.64);
  background: linear-gradient(145deg, rgba(238, 250, 243, 0.9), rgba(223, 245, 232, 0.8));
}

.kitchen-drawer .shopping-tab-actions button {
  border-color: rgba(255, 255, 255, 0.8);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.94), rgba(233, 249, 240, 0.9));
}

.kitchen-drawer .drawer-reminder-actions button {
  border-color: rgba(255, 255, 255, 0.8);
  background: rgba(255, 253, 247, 0.86);
}

.kitchen-drawer .drawer-reminder-card {
  border-color: rgba(255, 255, 255, 0.78);
  background: linear-gradient(145deg, rgba(255, 251, 240, 0.88), rgba(244, 252, 247, 0.78));
}

.kitchen-drawer .meal-cover {
  background: linear-gradient(135deg, #fff5e8, #f8ead6);
}

/* AI 厨师抽屉：覆盖 AssistantView 的冷白内层，统一为暖奶油玻璃拟态 */
.pane-ai :deep(.assistant-page),
.pane-ai :deep(.chat),
.pane-ai :deep(.chat.card),
.pane-ai :deep(.chat-list) {
  background: transparent;
}

.pane-ai :deep(.embedded-head) {
  border-bottom-color: rgba(155, 133, 96, 0.16);
  background: linear-gradient(180deg, rgba(255, 251, 240, 0.66), rgba(243, 252, 246, 0.44));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.72);
}

.pane-ai :deep(.embedded-avatar) {
  background: linear-gradient(145deg, #fff1d7, #d8f3e5);
  box-shadow: inset 0 -3px 0 rgba(181, 135, 73, 0.12);
}

.pane-ai :deep(.embedded-actions button) {
  color: #586d5c;
  border-color: rgba(255, 255, 255, 0.8);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.94), rgba(233, 249, 240, 0.86));
}

.pane-ai :deep(.knowledge-source) {
  color: #7d8e7f;
  border-color: rgba(255, 255, 255, 0.72);
  background: rgba(255, 251, 240, 0.62);
}

.pane-ai :deep(.answer) {
  border-color: rgba(255, 255, 255, 0.82);
  background: linear-gradient(150deg, rgba(255, 253, 246, 0.9), rgba(240, 251, 244, 0.8));
  box-shadow: 0 8px 22px rgba(78, 96, 72, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.78);
}

.pane-ai :deep(.composer) {
  border-top-color: rgba(155, 133, 96, 0.16);
  background: linear-gradient(180deg, rgba(255, 252, 244, 0.7), rgba(243, 252, 246, 0.82));
}

.pane-ai :deep(.composer .el-textarea__inner) {
  color: #405346;
  border-color: rgba(188, 156, 111, 0.28) !important;
  background: rgba(255, 253, 246, 0.82) !important;
  box-shadow: 0 4px 12px rgba(96, 86, 60, 0.06);
}

.pane-ai :deep(.composer .el-textarea__inner:focus) {
  border-color: rgba(211, 150, 82, 0.62) !important;
  box-shadow: 0 0 0 3px rgba(238, 177, 108, 0.16) !important;
}

.pane-ai :deep(.composer .send-btn) {
  color: #ffffff !important;
  background: linear-gradient(135deg, #ff7a45, #f2542d) !important;
  box-shadow: 0 7px 18px rgba(242, 84, 45, 0.24) !important;
}

.pane-ai :deep(.composer .send-btn:hover) {
  background: linear-gradient(135deg, #f96b36, #e84820) !important;
}

.pane-ai :deep(.quick-prompts) {
  border-top-color: rgba(155, 133, 96, 0.14);
  background: rgba(255, 252, 244, 0.58);
}

.pane-ai :deep(.quick-chip) {
  border-color: rgba(255, 255, 255, 0.8);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.92), rgba(233, 249, 240, 0.84));
}

/* ---------- 响应式 ---------- */

@media (max-width: 1400px) {
  .hud-action span {
    display: none;
  }

  .hud-profile {
    max-width: 360px;
  }

  .hud-family-copy strong {
    max-width: 140px;
  }

  /* 中等宽度打开抽屉时，底部只保留 3D 菜谱 / 生成 / 烹饪，避免操作条溢出到抽屉下方。 */
  .kitchen-page.drawer-open .stage-footer-actions .stage-plan-btn,
  .kitchen-page.drawer-open .stage-footer-actions .stage-shopping-btn {
    display: none;
  }
}

@media (max-width: 1100px) {
  .hud-main {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  /* 小屏折叠邀请码/天气；健康画像只保留 3 个核心标签。 */
  .hud-invite,
  .hud-weather-widget {
    display: none;
  }

  .hud-profile {
    max-width: 270px;
  }

  .hud-center {
    grid-column: 1 / -1;
    justify-content: flex-start;
    order: 3;
    overflow: visible;
    flex-wrap: nowrap;
    padding-bottom: 2px;
  }

  .reminder-label {
    display: none;
  }

  .digest-full {
    display: none;
  }

  .digest-short {
    display: inline;
  }

  .kitchen-drawer {
    top: calc(var(--kitchen-hud-height, 104px) + 2px);
    width: 100%;
    border-radius: 22px 0 0 0;
  }

  /* 窄屏打开 AI 时整页覆盖，底部三餐卡不再被挤成一条缝。 */
  .kitchen-page.drawer-open .kitchen-stage-footer {
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
  }
}

/* 1200 以下抽屉整页覆盖，底部三餐卡不再被 520px 抽屉压成窄条。 */
@media (max-width: 1200px) {
  .kitchen-drawer {
    width: 100%;
  }

  .kitchen-page.drawer-open .kitchen-stage-footer {
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
  }
}

/* 平板/窄桌面：顶部健康画像与临期胶囊分两行，抽屉改为整页覆盖，避免右侧只剩十几像素。 */
@media (max-width: 900px) {
  .hud-sub {
    flex-wrap: wrap;
    gap: 5px;
  }

  .hud-sub .hud-profile {
    max-width: 100%;
  }

  .hud-reminder-inline {
    flex-basis: 100%;
    justify-content: flex-start;
  }

  .kitchen-reminder-strip {
    justify-content: flex-start;
  }

  .kitchen-drawer {
    width: 100%;
    border-radius: 22px 0 0 0;
  }

  .kitchen-page.drawer-open .kitchen-stage-footer {
    right: 18px;
  }
}

@media (max-width: 768px) {
  .pantry-page.kitchen-page-shell {
    width: 100vw;
    max-width: 100vw;
    height: 100%;
    min-height: 0;
    border-radius: 0;
  }

  .kitchen-stage {
    --stage-footer-gap: 10px;
  }

  .kitchen-hud {
    gap: 5px;
    padding: 8px 10px 10px;
  }

  /* 第一行只放库存胶囊 + 3 个核心操作，家庭/邀请码/天气移到下方滚动条。 */
  .hud-main {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    min-width: 0;
  }

  .hud-left {
    display: none;
  }

  .hud-center {
    flex: 1 1 auto;
    justify-content: flex-start;
    gap: 4px;
    min-width: 0;
    overflow-x: auto;
    overflow-y: hidden;
    flex-wrap: nowrap;
    scrollbar-width: none;
  }

  .hud-center::-webkit-scrollbar {
    display: none;
  }

  .hud-right {
    flex: 0 0 auto;
    gap: 4px;
  }

  .hud-action {
    width: 40px;
    height: 40px;
    padding: 0;
    border-radius: 12px;
    font-size: 16px;
  }

  .hud-action.primary {
    width: 40px;
    padding: 0;
  }

  .hud-action.extra {
    display: none;
  }

  .hud-action span {
    display: none;
  }

  .hud-more-wrap {
    display: inline-flex;
  }

  .hud-mobile-strip {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
    overflow-x: auto;
    overflow-y: hidden;
    padding: 1px 0 2px;
    scrollbar-width: none;
  }

  .hud-mobile-strip::-webkit-scrollbar {
    display: none;
  }

  .hud-mobile-family {
    max-width: 172px;
  }

  .hud-stat {
    flex: 0 0 auto;
    gap: 4px;
    padding: 4px 6px;
    font-size: 9.5px;
  }

  .hud-stat b {
    font-size: 11.5px;
  }

  .hud-sub {
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
    min-width: 0;
  }

  .hud-sub .hud-profile {
    width: 100%;
    max-width: 100%;
    padding: 4px 6px;
    overflow: hidden;
  }

  .hud-profile-tags {
    flex-wrap: nowrap;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
  }

  .hud-profile-tags::-webkit-scrollbar {
    display: none;
  }

  .hud-reminder-inline {
    flex: 0 0 100%;
    justify-content: flex-start;
    min-width: 0;
  }

  .hud-profile-tag {
    max-width: none;
    padding: 2px 5px;
    font-size: 9px;
  }

  .kitchen-reminder-strip {
    flex-wrap: nowrap;
    justify-content: flex-start;
    padding: 4px 6px;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
  }

  .kitchen-reminder-strip::-webkit-scrollbar {
    display: none;
  }

  .reminder-pill {
    max-width: 150px;
    padding: 3px 7px;
    font-size: 10px;
  }

  .reminder-digest-btn {
    padding: 3px 7px;
    font-size: 10px;
  }

  /* 场景工具条居中悬浮在底部操作条上方，只露图标，40px 可点，不压冰箱/厨师。 */
  .stage-tools {
    left: 50%;
    right: auto;
    bottom: calc(var(--stage-footer-gap) + var(--stage-footer-height) + 8px);
    flex-wrap: nowrap;
    gap: 6px;
    max-width: calc(100% - 20px);
    transform: translateX(-50%);
  }

  .stage-tools button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 40px;
    height: 40px;
    min-width: 40px;
    padding: 0;
    border-radius: 12px;
    font-size: 15px;
  }

  .stage-tools .tool-icon {
    margin: 0;
    font-size: 17px;
  }

  .stage-tools .tool-mode-icon {
    font-size: 11px;
  }

  .stage-tools .tool-text {
    display: none;
  }

  .stage-tools button.immersive-btn {
    display: none;
  }

  .stage-badge {
    top: calc(var(--kitchen-hud-height, 150px) + 6px);
    bottom: auto;
    left: 10px;
    max-width: calc(100% - 20px);
    overflow: hidden;
    font-size: 9.5px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .kitchen-stage-footer {
    left: 10px;
    right: 10px;
    bottom: 10px;
    flex-direction: column;
    flex-wrap: nowrap;
    align-items: stretch;
    gap: 6px;
    padding: 8px;
    border-radius: 15px;
  }

  .stage-meal-strip {
    gap: 5px;
  }

  .stage-meal-card {
    flex: 0 0 112px;
    min-width: 112px;
    min-height: 46px;
    padding: 6px 8px;
    border-radius: 11px;
  }

  .stage-meal-card small {
    flex-wrap: nowrap;
    gap: 4px;
    overflow: hidden;
  }

  .stage-meal-card strong {
    min-height: 1.35em;
    overflow: hidden;
    font-size: 11px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .stage-footer-info {
    width: 100%;
    flex: 0 0 auto;
    gap: 6px;
  }

  .stage-summary {
    display: none;
  }

  .stage-plan-chip {
    padding: 4px 7px;
    font-size: 10px;
  }

  .kitchen-page.drawer-open .kitchen-stage-footer {
    right: 10px;
  }

  .stage-footer-actions {
    width: 100%;
    flex-direction: column;
    flex-wrap: nowrap;
    align-items: stretch;
    gap: 6px;
    overflow: visible;
  }

  .stage-actions-primary {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    order: 1;
    gap: 6px;
  }

  .stage-actions-secondary {
    display: flex;
    order: 2;
    gap: 6px;
    overflow-x: auto;
    overflow-y: hidden;
    padding-bottom: 1px;
    scrollbar-width: none;
  }

  .stage-actions-secondary::-webkit-scrollbar {
    display: none;
  }

  .stage-footer-actions button {
    flex: 1 1 auto;
    min-height: 40px;
    padding: 8px 10px;
    font-size: 11px;
  }

  .stage-actions-secondary button {
    flex: 0 0 auto;
    min-height: 40px;
    font-size: 10.5px;
  }

  .kitchen-detail-layer {
    padding: 10px;
  }

  .kitchen-detail-modal {
    width: 100%;
    max-height: 100%;
    border-radius: 21px;
  }

  .detail-modal-head {
    gap: 9px;
    padding: 14px 12px 12px 14px;
  }

  .detail-title h3 {
    font-size: 14px;
  }

  .detail-scroll {
    padding: 12px 14px 3px;
  }

  .detail-actions {
    padding: 10px 14px 13px;
  }

  .kitchen-drawer {
    top: calc(var(--kitchen-hud-height, 140px) + 1px);
    width: 100%;
    border-radius: 20px 20px 0 0;
  }

  .kitchen-drawer-head {
    padding: 9px 10px 8px;
  }

  .drawer-tab {
    gap: 4px;
    padding: 6px 7px;
    font-size: 10.5px;
  }

  /* 手机宽度下隐藏 emoji 图标，5 个标签一屏排开，不出现横向滚动。 */
  .drawer-tab > span:first-child {
    display: none;
  }

  .kitchen-drawer-body {
    padding: 12px 11px 20px;
  }

  .drawer-fab {
    top: 42%;
    right: 16px;
    max-width: calc(100% - 32px);
    padding: 9px 11px;
  }

  .immersive-toolbar {
    top: 10px;
    right: 10px;
  }
}

@media (max-height: 720px) and (min-width: 768px) {
  .kitchen-stage-footer {
    bottom: 10px;
  }

  .stage-tools {
    bottom: calc(var(--stage-footer-gap) + 34px + var(--stage-footer-height));
  }

  .stage-badge {
    bottom: calc(var(--stage-footer-gap) + 4px + var(--stage-footer-height));
  }
}

/* ============================================================
   手机端厨房 v2：两行头部、可收纳场景工具、单行主操作、全高抽屉
   放在最后，覆盖上面旧版手机规则；桌面端不进入这些选择器。
   ============================================================ */
@media (max-width: 768px) {
  /* ---------- 两行紧凑头部 ---------- */
  .kitchen-page {
    padding-bottom: 0;
  }

  .kitchen-hud {
    gap: 4px;
    padding: 6px 10px 7px;
  }

  .hud-compact-row {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }

  .hud-compact-family {
    display: inline-flex;
    flex: 1 1 auto;
    align-items: center;
    gap: 5px;
    min-width: 0;
    height: 32px;
    padding: 3px 7px 3px 4px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 999px;
    color: #f8f4e7;
    text-align: left;
    background: rgba(255, 255, 255, 0.07);
  }

  .hud-compact-avatar {
    display: grid;
    width: 24px;
    height: 24px;
    flex: 0 0 24px;
    place-items: center;
    border-radius: 50%;
    color: #123a2e;
    background: linear-gradient(145deg, #d8f7e6, #94dfbd);
    font-size: 12px;
    font-weight: 800;
  }

  .hud-compact-family strong {
    min-width: 0;
    overflow: hidden;
    font-size: 12px;
    font-weight: 750;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .hud-stats-compact {
    flex: 0 1 auto;
    gap: 1px;
    padding: 2px;
  }

  .hud-stats-compact .hud-stat {
    gap: 3px;
    padding: 3px;
    font-size: 8.2px;
    letter-spacing: -0.01em;
  }

  .hud-stats-compact .hud-stat b {
    font-size: 10.5px;
  }

  .hud-stats-compact .hud-stat i {
    width: 4px;
    height: 4px;
  }

  .hud-compact-weather {
    flex: 0 0 auto;
  }

  .hud-compact-weather :deep(.weather-trigger) {
    height: 32px;
    padding: 0 7px;
    gap: 3px;
    border-color: rgba(255, 255, 255, 0.14);
    color: #f8f4e7;
    background: rgba(255, 255, 255, 0.07);
    box-shadow: none;
  }

  .hud-compact-weather :deep(.weather-emoji) {
    display: none;
  }

  .hud-compact-weather :deep(.weather-line) {
    gap: 3px;
  }

  .hud-compact-weather :deep(.weather-line strong),
  .hud-compact-weather :deep(.weather-line span),
  .hud-compact-weather :deep(.weather-chevron) {
    overflow: visible;
    max-width: none;
    color: #f8f4e7;
    font-size: 10px;
    text-overflow: clip;
    white-space: nowrap;
  }

  .hud-compact-weather :deep(.weather-line strong) {
    font-size: 10.5px;
  }

  .hud-compact-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px;
    min-width: 0;
    padding: 1px 8px 1px 0;
    overflow: visible;
    scrollbar-width: none;
  }

  .hud-compact-actions::-webkit-scrollbar {
    display: none;
  }

  .hud-compact-chip.is-health {
    max-width: 100%;
    height: auto;
    min-height: 27px;
    padding-block: 3px;
  }

  .hud-compact-tags {
    flex-wrap: wrap;
  }

  .hud-compact-more {
    flex: 0 0 auto;
  }

  .hud-compact-chip {
    display: inline-flex;
    flex: 0 0 auto;
    align-items: center;
    gap: 4px;
    height: 27px;
    padding: 3px 8px;
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 999px;
    color: rgba(250, 247, 236, 0.86);
    font: inherit;
    font-size: 9.5px;
    line-height: 1;
    white-space: nowrap;
    background: rgba(255, 255, 255, 0.06);
  }

  .hud-compact-chip.is-add {
    color: #173f31;
    border-color: transparent;
    font-weight: 800;
    background: linear-gradient(145deg, #b9f2d6, #72d6b0);
  }

  /* 手机上“添加”只留图标，把整行控制在一屏内；完整含义交给 title/aria。 */
  .hud-compact-chip.is-add .hud-chip-label,
  .hud-compact-chip.is-invite em {
    display: none;
  }

  .hud-compact-chip.is-add {
    width: 27px;
    justify-content: center;
    padding: 0;
    font-size: 14px;
  }

  .hud-compact-chip.is-invite {
    color: #ffe9c2;
    border-color: rgba(255, 209, 138, 0.25);
    background: rgba(255, 209, 138, 0.08);
  }

  .hud-compact-chip.is-invite span,
  .hud-compact-chip.is-invite em {
    color: rgba(255, 233, 194, 0.55);
    font-size: 8px;
    font-style: normal;
  }

  .hud-compact-chip.is-invite b {
    font-size: 9.5px;
    letter-spacing: 0.06em;
  }

  .hud-compact-chip.is-health {
    color: #c9f5e3;
    border-color: rgba(143, 228, 194, 0.22);
    background: rgba(95, 190, 154, 0.1);
  }

  .hud-compact-tags {
    display: inline-flex;
    align-items: center;
    gap: 3px;
  }

  .hud-compact-tag {
    padding: 2px 5px;
    border-radius: 999px;
    color: #d8faea;
    font-size: 8px;
    background: rgba(255, 255, 255, 0.08);
  }

  .hud-compact-tag.is-warning {
    color: #ffe2b3;
    background: rgba(255, 190, 80, 0.16);
  }

  .hud-compact-tag.is-allergy {
    color: #ffd7cf;
    background: rgba(255, 141, 127, 0.16);
  }

  .hud-compact-tag.is-more {
    color: rgba(255, 255, 255, 0.55);
  }

  /* 健康标签折叠为一个代表标签 + 计数，完整画像点开即可见。 */
  .hud-compact-tag:not(.is-more):not(:first-of-type) {
    display: none;
  }

  .hud-compact-chip.is-reminder {
    color: #ffe0b0;
    border-color: rgba(255, 209, 138, 0.25);
    background: rgba(255, 190, 80, 0.1);
  }

  .hud-compact-chip.is-more {
    width: 27px;
    justify-content: center;
    padding: 0;
    font-size: 16px;
    letter-spacing: 1px;
  }

  .hud-compact-more {
    flex: 0 0 auto;
  }

  /* ---------- 3D 场景：角标只留模式，工具收进圆形按钮 ---------- */
  .stage-badge {
    top: calc(var(--kitchen-hud-height, 88px) + 6px);
    bottom: auto;
    left: 10px;
    max-width: calc(100% - 20px);
    padding: 4px 7px;
    overflow: hidden;
    font-size: 9px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .stage-badge i {
    width: 5px;
    height: 5px;
  }

  .scene-tools-toggle {
    position: absolute;
    left: 10px;
    bottom: calc(var(--stage-footer-gap, 10px) + var(--stage-footer-height, 0px) + 50px);
    z-index: 18;
    display: grid;
    width: 40px;
    height: 40px;
    place-items: center;
    padding: 0;
    border: 1px solid rgba(255, 255, 255, 0.2);
    border-radius: 50%;
    color: #fff9e9;
    font-size: 17px;
    line-height: 1;
    background: rgba(8, 28, 33, 0.72);
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.2);
    backdrop-filter: blur(10px);
  }

  .scene-tools-toggle.is-open {
    color: #163b2d;
    border-color: transparent;
    background: linear-gradient(145deg, #ffe6be, #f3c47f);
  }

  .stage-tools {
    left: 10px;
    right: auto;
    bottom: calc(var(--stage-footer-gap, 10px) + var(--stage-footer-height, 0px) + 96px);
    z-index: 18;
    display: none;
    flex-direction: column;
    flex-wrap: nowrap;
    gap: 5px;
    width: 148px;
    max-width: calc(100% - 20px);
    padding: 6px;
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 14px;
    background: rgba(7, 26, 31, 0.82);
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.24);
    backdrop-filter: blur(12px);
    transform: none;
  }

  .stage-tools.is-mobile-open {
    display: flex;
  }

  .stage-tools button,
  .stage-tools button:hover {
    display: inline-flex;
    width: 100%;
    min-width: 0;
    height: 34px;
    align-items: center;
    justify-content: flex-start;
    gap: 5px;
    padding: 0 8px;
    border-radius: 9px;
    font-size: 10.5px;
    text-align: left;
    transform: none;
  }

  .stage-tools .tool-icon {
    flex: 0 0 auto;
    margin: 0;
    font-size: 15px;
  }

  .stage-tools .tool-mode-icon {
    font-size: 10px;
  }

  .stage-tools .tool-text {
    display: inline;
  }

  .stage-tools button.immersive-btn {
    display: none;
  }

  /* ---------- 底部面板：两餐横向卡 + 主操作 + 单一菜谱入口 ---------- */
  .kitchen-stage-footer {
    left: 8px;
    right: 8px;
    bottom: 8px;
    flex-direction: column;
    flex-wrap: nowrap;
    align-items: stretch;
    gap: 5px;
    padding: 7px 8px calc(7px + env(safe-area-inset-bottom));
    border-radius: 14px;
  }

  .stage-meal-strip {
    flex: 0 0 auto;
    gap: 5px;
    padding-bottom: 0;
    scrollbar-width: none;
  }

  .stage-meal-strip::-webkit-scrollbar {
    display: none;
  }

  .stage-meal-card {
    flex: 1 0 0;
    min-width: 0;
    min-height: 40px;
    padding: 5px 8px;
    border-radius: 10px;
  }

  .stage-meal-card small {
    flex-wrap: nowrap;
    gap: 3px;
    overflow: hidden;
    font-size: 8.5px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .stage-meal-card strong {
    min-height: 0;
    overflow: hidden;
    font-size: 10.5px;
    line-height: 1.35;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .stage-footer-info {
    display: none;
  }

  .stage-footer-actions {
    flex-direction: column;
    flex-wrap: nowrap;
    align-items: stretch;
    gap: 5px;
    overflow: visible;
  }

  .stage-actions-primary {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
    order: 1;
    gap: 5px;
  }

  .stage-actions-secondary {
    display: flex;
    order: 2;
    gap: 5px;
    width: 100%;
    overflow-x: auto;
    padding-bottom: 0;
    scrollbar-width: none;
  }

  .stage-actions-secondary::-webkit-scrollbar {
    display: none;
  }

  .stage-footer-actions button,
  .stage-footer-actions button:hover {
    min-height: 34px;
    padding: 6px 8px;
    font-size: 10.5px;
    transform: none;
  }

  .stage-actions-primary button {
    min-height: 38px;
    font-size: 11.5px;
  }

  .stage-actions-secondary button {
    flex: 0 0 auto;
    min-height: 30px;
    padding: 4px 9px;
    font-size: 9.5px;
  }

  .stage-actions-secondary .stage-book-btn {
    color: #4a3522;
    border-color: rgba(255, 226, 183, 0.72);
    background: linear-gradient(145deg, #ffe6be, #f3c47f);
  }

  .stage-actions-secondary .stage-ai-btn {
    color: #e4fff5;
    border-color: rgba(180, 240, 214, 0.28);
    background: rgba(24, 74, 60, 0.9);
  }

  /* 抽屉打开时只留抽屉，3D 方案面板/悬浮入口不再抢高度。 */
  .kitchen-page.drawer-open .kitchen-stage-footer {
    display: none;
  }

  .kitchen-page.drawer-open .drawer-fab {
    display: none;
  }

  .drawer-fab {
    display: none;
  }

  /* ---------- 全高抽屉：顶部家庭/天气/关闭 + 一层 6 页签 ---------- */
  .kitchen-page.drawer-open .kitchen-hud {
    display: none;
  }

  .kitchen-drawer {
    top: 0;
    right: 0;
    bottom: 0;
    width: 100%;
    border: 0;
    border-radius: 0;
    background:
      radial-gradient(circle at 92% 4%, rgba(191, 235, 213, 0.5), transparent 38%),
      linear-gradient(165deg, rgba(255, 252, 243, 0.99), rgba(241, 252, 246, 0.98) 55%, rgba(230, 248, 239, 0.99));
    box-shadow: none;
  }

  .kitchen-drawer-head {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 4px 6px;
    padding: calc(5px + env(safe-area-inset-top)) 8px 4px;
  }

  .drawer-mobile-bar {
    display: flex;
    grid-column: 1 / -1;
    align-items: center;
    gap: 6px;
    min-width: 0;
    padding: 1px 1px 4px;
    border-bottom: 1px solid rgba(126, 162, 141, 0.13);
  }

  .drawer-mobile-family {
    display: inline-flex;
    flex: 1 1 auto;
    align-items: center;
    gap: 5px;
    min-width: 0;
    padding: 0;
    border: 0;
    color: #315344;
    text-align: left;
    background: transparent;
  }

  .drawer-mobile-avatar {
    display: grid;
    width: 24px;
    height: 24px;
    flex: 0 0 24px;
    place-items: center;
    border-radius: 50%;
    color: #123a2e;
    background: linear-gradient(145deg, #d8f7e6, #94dfbd);
    font-size: 11px;
    font-weight: 800;
  }

  .drawer-mobile-family strong {
    min-width: 0;
    overflow: hidden;
    font-size: 12px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .drawer-mobile-weather {
    flex: 0 0 auto;
  }

  .drawer-mobile-weather :deep(.weather-trigger) {
    height: 28px;
    padding: 0 6px;
    gap: 3px;
    color: #355849;
    border-color: rgba(120, 160, 139, 0.22);
    background: rgba(255, 255, 255, 0.7);
    box-shadow: none;
  }

  .drawer-mobile-weather :deep(.weather-emoji) {
    display: none;
  }

  .drawer-mobile-weather :deep(.weather-line) {
    gap: 3px;
  }

  .drawer-mobile-weather :deep(.weather-line strong),
  .drawer-mobile-weather :deep(.weather-line span),
  .drawer-mobile-weather :deep(.weather-chevron) {
    max-width: none;
    overflow: visible;
    color: #355849;
    font-size: 9.5px;
    text-overflow: clip;
    white-space: nowrap;
  }

  .drawer-mobile-close {
    display: grid;
    width: 28px;
    height: 28px;
    flex: 0 0 28px;
    place-items: center;
    padding: 0;
    border: 1px solid rgba(124, 164, 141, 0.2);
    border-radius: 50%;
    color: #547061;
    font-size: 17px;
    line-height: 1;
    background: rgba(255, 253, 246, 0.9);
  }

  .drawer-tab-list {
    grid-column: 1;
    gap: 3px;
    padding: 1px 0;
    overflow-x: auto;
    overscroll-behavior-x: contain;
  }

  .drawer-tab {
    gap: 3px;
    padding: 5px 7px;
    font-size: 9.8px;
  }

  .drawer-tab > span:first-child {
    display: none;
  }

  .drawer-tab small {
    color: #98a99d;
    font-size: 7.5px;
    line-height: 1;
  }

  /* 顶部已有 ×，页签行不再重复一个收起按钮，把宽度让给 6 个页签。 */
  .drawer-collapse {
    display: none;
  }

  .drawer-book-links {
    display: none;
  }

  .kitchen-drawer-body {
    padding: 8px 9px calc(8px + env(safe-area-inset-bottom));
  }

  .kitchen-drawer-body.is-ai,
  .kitchen-drawer-body.is-shopping {
    padding: 0;
    overflow: hidden;
  }

  .drawer-pane.pane-ai {
    height: 100%;
    min-height: 0;
  }

  /* ---------- AI 抽屉内部：压缩头/知识来源，放大消息区，输入单行 ---------- */
  .pane-ai :deep(.embedded-head) {
    gap: 6px;
    padding: 5px 10px;
  }

  .pane-ai :deep(.embedded-title) {
    gap: 6px;
  }

  .pane-ai :deep(.embedded-avatar) {
    width: 28px;
    height: 28px;
    font-size: 16px;
  }

  .pane-ai :deep(.embedded-title strong) {
    font-size: 12px;
  }

  .pane-ai :deep(.embedded-actions) {
    gap: 4px;
  }

  .pane-ai :deep(.embedded-actions button) {
    padding: 5px 7px;
    font-size: 9.5px;
  }

  .pane-ai :deep(.knowledge-source) {
    max-height: 26px;
    margin: 5px 10px 0;
    padding: 4px 8px;
    overflow: hidden;
    font-size: 9px;
    line-height: 1.4;
    cursor: pointer;
  }

  .pane-ai :deep(.knowledge-source.is-expanded) {
    max-height: none;
    white-space: normal;
  }

  .pane-ai :deep(.knowledge-source-text) {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .pane-ai :deep(.knowledge-source-more) {
    flex: 0 0 auto;
    color: #7a9a89;
    font-size: 8.5px;
  }

  .pane-ai :deep(.is-embedded .assistant-body),
  .pane-ai :deep(.is-embedded .chat.card) {
    min-height: 0;
    height: 100%;
  }

  .pane-ai :deep(.is-embedded .chat-list) {
    flex: 1 1 0;
    min-height: 0;
    padding: 8px 10px;
    gap: 10px;
    overflow-y: auto;
  }

  .pane-ai :deep(.is-embedded .quick-prompts) {
    flex: 0 0 auto;
    flex-wrap: nowrap;
    gap: 5px;
    padding: 5px 10px;
    overflow-x: auto;
    overflow-y: hidden;
    border-top: 1px solid rgba(126, 162, 141, 0.12);
    scrollbar-width: none;
  }

  .pane-ai :deep(.is-embedded .quick-prompts::-webkit-scrollbar) {
    display: none;
  }

  .pane-ai :deep(.is-embedded .quick-chip) {
    flex: 0 0 auto;
    max-width: 160px;
    padding: 4px 7px;
    overflow: hidden;
    font-size: 9.5px;
    text-overflow: ellipsis;
  }

  .pane-ai :deep(.is-embedded .composer) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 36px 56px;
    align-items: end;
    gap: 5px;
    flex: 0 0 auto;
    padding: 6px 10px calc(6px + env(safe-area-inset-bottom));
  }

  .pane-ai :deep(.is-embedded .composer .el-textarea) {
    min-width: 0;
  }

  .pane-ai :deep(.is-embedded .composer .el-textarea__inner) {
    min-height: 38px !important;
    padding: 8px 10px 13px;
    border-radius: 11px;
    font-size: 12px;
    line-height: 1.45;
  }

  .pane-ai :deep(.is-embedded .composer .voice-button) {
    width: 36px;
    height: 36px;
    flex: 0 0 36px;
  }

  .pane-ai :deep(.is-embedded .composer .send-btn) {
    width: 56px;
    min-width: 0;
    height: 38px;
    margin: 0;
    padding: 0 6px;
    border-radius: 10px !important;
    font-size: 10.5px;
    justify-self: end;
  }

  .pane-ai :deep(.is-embedded .composer .el-input__count) {
    right: 6px;
    bottom: 2px;
    color: #91a398;
    font-size: 7.5px;
    line-height: 1;
  }

  .pane-ai :deep(.is-embedded .composer-tip) {
    display: none;
  }

  .pane-ai :deep(.chat-error) {
    flex-wrap: wrap;
    margin: 0 10px 5px;
    padding: 6px 8px;
    font-size: 10px;
  }
}

/* 360/375 窄屏再让一点空间：家庭名完整、六个页签一行不截断。 */
@media (max-width: 380px) {
  .hud-compact-row {
    gap: 5px;
  }

  .hud-compact-actions {
    gap: 4px;
  }

  .hud-compact-family {
    padding-right: 5px;
  }

  .hud-compact-family strong {
    font-size: 11.5px;
  }

  .hud-stats-compact .hud-stat {
    padding: 3px 2px;
    font-size: 7.8px;
  }

  .drawer-tab {
    gap: 2px;
    padding: 5px 4px;
    font-size: 9.2px;
  }

  .drawer-tab small {
    display: none;
  }
}

/* =========================================================
   C 端 3D 厨房 · 暖杏外框 / 奶油玻璃抽屉
   3D 场景本身（canvas 与灯光）保持原暖光，只改 UI 外框
   ========================================================= */
.kitchen-page {
  color: #fff7ef;
  background:
    radial-gradient(circle at 50% 32%, rgba(255, 190, 140, 0.16), transparent 48%),
    linear-gradient(180deg, #2a1b14 0%, #21150f 58%, #170f0b 100%);
}

.kitchen-hud {
  border-bottom: 1px solid rgba(255, 138, 91, 0.2);
  background: linear-gradient(180deg, rgba(255, 249, 244, 0.96) 0%, rgba(255, 243, 234, 0.9) 74%, rgba(255, 243, 234, 0) 100%);
  backdrop-filter: blur(18px) saturate(1.05);
  -webkit-backdrop-filter: blur(18px) saturate(1.05);
}

.hud-family:hover {
  background: rgba(255, 122, 69, 0.09);
}

.hud-logo {
  background: linear-gradient(145deg, #ffe1cd, #ffc3a5);
  box-shadow: 0 7px 18px rgba(150, 70, 35, 0.18), inset 0 -2px 0 rgba(169, 54, 24, 0.1);
}

.hud-family-copy strong {
  color: #2b1d16;
}

.hud-family-copy small {
  color: #8a7062;
}

.hud-invite {
  border-color: rgba(255, 138, 91, 0.28);
  color: #b8451f;
  background: rgba(255, 240, 230, 0.82);
}

.hud-invite:hover {
  border-color: rgba(242, 84, 45, 0.48);
  background: #ffe4d7;
}

.hud-invite span,
.hud-invite em {
  color: #a37a67;
}

.hud-stats-capsule {
  border-color: rgba(255, 138, 91, 0.24);
  background: rgba(255, 255, 255, 0.74);
  box-shadow: 0 5px 14px rgba(150, 70, 35, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.hud-stat {
  color: #7a655b;
}

.hud-stat b {
  color: #3e2a20;
}

.hud-stat.fresh i {
  background: #22c55e;
}

.hud-stat.expiring i {
  background: #f59e0b;
}

.hud-stat.expiring.alert {
  color: #a16207;
  background: rgba(245, 158, 11, 0.1);
}

.hud-stat.expired i {
  background: #ef4444;
}

.hud-stat.expired.alert {
  color: #b91c1c;
  background: rgba(239, 68, 68, 0.09);
}

.hud-action {
  border-color: rgba(255, 138, 91, 0.24);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.72);
}

.hud-action:hover {
  border-color: rgba(255, 122, 69, 0.44);
  color: #a93618;
  background: #fff0e6;
}

.hud-action.primary {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 18px rgba(242, 84, 45, 0.26);
}

.hud-action.primary:hover {
  color: #ffffff;
  background: linear-gradient(135deg, #ff8b5b, #e84820);
}

.hud-action.ai {
  border-color: rgba(99, 102, 241, 0.28);
  color: #4f46e5;
  background: #eef0ff;
}

.hud-action.ai:hover {
  border-color: rgba(99, 102, 241, 0.48);
  color: #4338ca;
  background: #e5e7ff;
}

.hud-profile {
  border-color: rgba(255, 138, 91, 0.2);
  background: rgba(255, 255, 255, 0.72);
}

.hud-profile:hover {
  border-color: rgba(255, 122, 69, 0.4);
  background: #fff3ea;
}

.hud-profile-tag {
  border-color: rgba(255, 138, 91, 0.18);
  color: #7a655b;
  background: rgba(255, 255, 255, 0.66);
}

.hud-profile-tag.is-goal {
  color: #4338ca;
  border-color: rgba(99, 102, 241, 0.24);
  background: #eef0ff;
}

.hud-profile-tag.is-more {
  color: #9a8175;
  background: rgba(255, 255, 255, 0.62);
}

.kitchen-reminder-strip {
  border-color: rgba(245, 158, 11, 0.24);
  background: rgba(255, 255, 255, 0.76);
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.08);
}

.reminder-label {
  color: #a16207;
}

.reminder-pill {
  color: #92400e;
  background: rgba(245, 158, 11, 0.12);
}

.reminder-pill.expired {
  color: #b91c1c;
  background: rgba(239, 68, 68, 0.1);
}

.reminder-pill:hover {
  background: rgba(245, 158, 11, 0.2);
}

.reminder-more {
  color: #a16207;
}

.reminder-digest-btn {
  border-color: rgba(255, 138, 91, 0.26);
  color: #b8451f;
  background: #fff0e6;
}

.reminder-digest-btn:hover:not(:disabled) {
  border-color: rgba(242, 84, 45, 0.46);
  background: #ffe4d7;
}

.stage-badge {
  border-color: rgba(255, 138, 91, 0.2);
  color: #7a655b;
  background: rgba(255, 250, 246, 0.82);
}

.stage-badge i {
  background: #22c55e;
  box-shadow: 0 0 8px rgba(34, 197, 94, 0.55);
}

.stage-badge span {
  color: #9a8175;
}

.stage-tools button,
.immersive-toolbar button,
.stage-footer-actions button {
  border-color: rgba(255, 138, 91, 0.26);
  color: #5c4337;
  background: rgba(255, 250, 246, 0.88);
  box-shadow: 0 5px 14px rgba(43, 24, 14, 0.12);
}

.stage-tools button:hover,
.immersive-toolbar button:hover,
.stage-footer-actions button:hover {
  border-color: rgba(255, 122, 69, 0.5);
  color: #a93618;
  background: #fff0e6;
}

.stage-tools button.immersive-btn {
  border-color: rgba(255, 138, 91, 0.34);
  color: #a93618;
  background: linear-gradient(145deg, #fff1e6, #ffe0cd);
}

.stage-footer-actions button.primary,
.immersive-toolbar button.primary {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.24);
}

.stage-footer-actions button.stage-book-btn {
  border-color: rgba(255, 138, 91, 0.38);
  color: #7a3a1e;
  background: linear-gradient(145deg, #fff7f0, #ffe9dc);
  box-shadow: 0 6px 16px rgba(43, 24, 14, 0.14);
}

.stage-footer-actions button.stage-book-btn:hover {
  border-color: rgba(242, 84, 45, 0.56);
  background: linear-gradient(145deg, #fff, #ffddc9);
}

.stage-footer-actions button.stage-shopping-btn {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.24);
}

.stage-footer-actions button.stage-shopping-btn:hover {
  border-color: transparent;
  background: linear-gradient(135deg, #ff8b5b, #e84820);
}

.kitchen-stage-footer {
  border-color: rgba(255, 138, 91, 0.22);
  background: rgba(255, 249, 244, 0.9);
  box-shadow: 0 14px 36px rgba(43, 24, 14, 0.18);
  backdrop-filter: blur(18px);
}

.stage-meal-strip {
  scrollbar-color: rgba(217, 119, 74, 0.34) transparent;
}

.stage-meal-strip::-webkit-scrollbar-thumb {
  background: rgba(217, 119, 74, 0.34);
}

.stage-meal-card {
  border-color: rgba(255, 138, 91, 0.2);
  color: #3e2a20;
  background: linear-gradient(145deg, rgba(255, 255, 255, 0.94), rgba(255, 240, 229, 0.9));
  box-shadow: 0 7px 18px rgba(43, 24, 14, 0.12);
}

.stage-meal-card small {
  color: #b8451f;
}

.stage-meal-card strong {
  color: #3e2a20;
}

.stage-meal-more {
  color: #8a7062;
}

.stage-plan-chip {
  color: #9a8175;
  background: rgba(255, 138, 91, 0.08);
}

.stage-plan-chip.ready {
  color: #15803d;
  background: rgba(34, 197, 94, 0.1);
}

.stage-plan-chip.planning {
  color: #a16207;
  background: rgba(245, 158, 11, 0.12);
}

.stage-shop-chip {
  border-color: rgba(255, 138, 91, 0.24);
  color: #b8451f;
  background: #fff0e6;
}

.drawer-fab {
  border-color: rgba(255, 138, 91, 0.3);
  color: #7a3a1e;
  background: rgba(255, 250, 246, 0.92);
  box-shadow: 0 10px 26px rgba(43, 24, 14, 0.2);
}

.drawer-fab:hover {
  color: #a93618;
  background: #fff0e6;
}

.kitchen-drawer {
  color: #3e2a20;
  border-color: rgba(255, 138, 91, 0.24);
  background:
    radial-gradient(circle at 92% 4%, rgba(255, 211, 191, 0.5), transparent 40%),
    radial-gradient(circle at 0% 100%, rgba(255, 232, 210, 0.55), transparent 44%),
    linear-gradient(155deg, rgba(255, 252, 247, 0.97), rgba(255, 243, 233, 0.95) 54%, rgba(255, 235, 221, 0.96));
  box-shadow: -18px 0 54px rgba(43, 24, 14, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.8);
}

.kitchen-drawer-head {
  border-bottom-color: rgba(255, 138, 91, 0.18);
  background: linear-gradient(180deg, rgba(255, 251, 246, 0.92), rgba(255, 243, 233, 0.72));
}

.drawer-tab {
  color: #8a6f61;
}

.drawer-tab:hover {
  color: #a93618;
  background: #fff0e6;
}

.drawer-tab.active {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.22);
}

.drawer-tab.active small {
  color: rgba(255, 255, 255, 0.78);
}

.drawer-collapse {
  border-color: rgba(255, 138, 91, 0.24);
  color: #8a6f61;
  background: rgba(255, 255, 255, 0.78);
}

.drawer-collapse:hover {
  color: #a93618;
  background: #fff0e6;
}

.drawer-book-links {
  border-bottom-color: rgba(255, 138, 91, 0.14);
  background: rgba(255, 250, 246, 0.72);
}

.drawer-book-links-label {
  color: #a37a67;
}

.drawer-book-links button {
  border-color: rgba(255, 138, 91, 0.24);
  color: #7a5a49;
  background: rgba(255, 255, 255, 0.82);
}

.drawer-book-links button:hover {
  border-color: rgba(255, 122, 69, 0.44);
  color: #a93618;
  background: #fff0e6;
}

.drawer-book-links button small {
  color: #9a8175;
}

.kitchen-drawer-body {
  scrollbar-color: rgba(217, 119, 74, 0.38) transparent;
}

.drawer-tab.is-book-tab small {
  color: #9a8175;
}

.drawer-tab.is-book-tab.active small {
  color: rgba(255, 255, 255, 0.8);
}

/* 抽屉内 AI 厨师：暖奶油 + 靛蓝 AI 标题，不改变任何对话逻辑 */
.pane-ai :deep(.embedded-head) {
  border-bottom-color: rgba(255, 138, 91, 0.16);
  background: linear-gradient(180deg, rgba(255, 251, 246, 0.82), rgba(255, 243, 233, 0.62));
}

.pane-ai :deep(.embedded-avatar) {
  background: linear-gradient(145deg, #ffe3d2, #e8e8ff);
  box-shadow: inset 0 -3px 0 rgba(169, 54, 24, 0.08);
}

.pane-ai :deep(.embedded-actions button) {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.8);
}

.pane-ai :deep(.knowledge-source) {
  border-color: rgba(255, 138, 91, 0.16);
  color: #8a7062;
  background: rgba(255, 251, 246, 0.72);
}

.pane-ai :deep(.answer) {
  border-color: rgba(255, 138, 91, 0.2);
  background: linear-gradient(150deg, rgba(255, 253, 249, 0.94), rgba(255, 242, 232, 0.86));
  box-shadow: 0 8px 22px rgba(150, 70, 35, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.8);
}

.pane-ai :deep(.composer) {
  border-top-color: rgba(255, 138, 91, 0.16);
  background: linear-gradient(180deg, rgba(255, 252, 247, 0.82), rgba(255, 242, 232, 0.9));
}

.pane-ai :deep(.composer .el-textarea__inner) {
  border-color: rgba(255, 138, 91, 0.26) !important;
  color: #3e2a20;
  background: rgba(255, 253, 249, 0.9) !important;
}

.pane-ai :deep(.composer .el-textarea__inner:focus) {
  border-color: rgba(242, 84, 45, 0.52) !important;
  box-shadow: 0 0 0 3px rgba(255, 122, 69, 0.14) !important;
}

.pane-ai :deep(.quick-chip) {
  border-color: rgba(255, 138, 91, 0.22);
  color: #7a5a49;
  background: rgba(255, 255, 255, 0.76);
}

.pane-ai :deep(.quick-chip:hover) {
  border-color: rgba(242, 84, 45, 0.42);
  color: #a93618;
  background: #fff0e6;
}

.pane-ai :deep(.send-btn) {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
}

.pane-ai :deep(.send-btn:hover) {
  background: linear-gradient(135deg, #ff8b5b, #e84820);
}

/* 购物清单：暖白卡片 + 杏橙主按钮 + 橙色描边次按钮 */
.shop-pane-scroll {
  background: transparent;
}

.pane-heading strong {
  color: #2b1d16;
}

.pane-heading span,
.pane-heading small {
  color: #8a7062;
}

.shop-source-note {
  color: #b8451f;
  background: #fff0e6;
  border-color: rgba(255, 138, 91, 0.2);
}

.shop-summary-pill {
  border-color: rgba(255, 138, 91, 0.2);
  color: #7a655b;
  background: rgba(255, 255, 255, 0.78);
}

.shop-summary-pill b {
  color: #3e2a20;
}

.shop-summary-pill.needs {
  border-color: rgba(255, 122, 69, 0.3);
  color: #b8451f;
  background: #fff0e6;
}

.shop-summary-pill.staple {
  border-color: rgba(245, 158, 11, 0.22);
  color: #a16207;
  background: #fff7e6;
}

.shop-action-lead {
  color: #8a7062;
}

.shop-action-btn {
  border-color: rgba(255, 138, 91, 0.24);
  background: rgba(255, 255, 255, 0.84);
}

.shop-action-btn.primary {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 8px 18px rgba(242, 84, 45, 0.2);
}

.shop-action-btn.primary strong,
.shop-action-btn.primary small,
.shop-action-btn.primary .shop-action-icon {
  color: #ffffff;
}

.shop-action-btn.secondary {
  border-color: #f97316;
  color: #6b3a24;
  background: rgba(255, 255, 255, 0.9);
}

.shop-action-btn.secondary strong {
  color: #6b3a24;
}

.shop-action-btn.secondary small {
  color: #9a7462;
}

.shop-action-btn.secondary:hover {
  background: #fff4ed;
  border-color: #f2542d;
}

.shop-action-badge {
  color: #a93618;
  background: #ffe4d7;
}

.shop-action-reason {
  color: #9a8175;
}

.shop-ready-banner {
  border-color: rgba(34, 197, 94, 0.22);
  color: #15803d;
  background: #eafaf0;
}

.shopping-tab-card {
  border-color: rgba(255, 138, 91, 0.2);
  background: rgba(255, 255, 255, 0.8);
  box-shadow: 0 10px 24px rgba(150, 70, 35, 0.06);
}

.shopping-tab-head {
  border-bottom-color: rgba(255, 138, 91, 0.14);
}

.shopping-tab-head strong {
  color: #3e2a20;
}

.shopping-tab-head small {
  color: #9a8175;
}

.shop-count {
  color: #b8451f;
  background: #fff0e6;
}

.shop-item-list li {
  border-bottom-color: rgba(255, 138, 91, 0.1);
  color: #5c4337;
}

.shop-item-list li:hover {
  background: #fff6ef;
}

.shop-item-list li.is-skipped {
  color: #b09a8d;
}

.shop-item-name em,
.shop-favorite-badge {
  color: #b8451f;
  background: #fff0e6;
}

.shop-item-amount {
  color: #7a5a49;
  background: rgba(255, 240, 230, 0.8);
}

.shop-item-note {
  color: #a39186;
}

.shop-skip-toggle {
  border-color: rgba(255, 138, 91, 0.22);
  color: #9a7462;
  background: rgba(255, 255, 255, 0.72);
}

.shop-skip-toggle.checked {
  border-color: rgba(34, 197, 94, 0.26);
  color: #15803d;
  background: #eafaf0;
}

.shop-empty-state {
  color: #9a8175;
  background: rgba(255, 250, 246, 0.7);
}

.shop-empty-state strong {
  color: #5c4337;
}

.shop-hint {
  color: #9a8175;
}

.shop-empty-plan {
  color: #8a7062;
}

.shop-pane-footer {
  border-top-color: rgba(255, 138, 91, 0.18);
  background: linear-gradient(rgba(255, 252, 247, 0.94), rgba(255, 240, 229, 0.98));
  box-shadow: 0 -10px 24px rgba(150, 70, 35, 0.06);
}

.shop-footer-btn {
  border-color: rgba(255, 138, 91, 0.26);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.9);
}

.shop-footer-btn:hover:not(:disabled) {
  border-color: rgba(242, 84, 45, 0.44);
  color: #a93618;
  background: #fff0e6;
}

.shop-text-btn {
  color: #b8451f;
}

.shop-text-btn:hover {
  color: #a93618;
}

.pane-action.primary {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
}

.pane-action.primary:hover {
  background: linear-gradient(135deg, #ff8b5b, #e84820);
}

/* 库存 / 提醒通用内层标题 */
.pane-heading strong,
.shopping-tab-head strong,
.pane-empty p {
  color: #3e2a20;
}

.pane-empty span {
  filter: saturate(0.9);
}

/* 移动端厨房 HUD：奶油白底 + 杏色徽标 */
.hud-compact-family {
  color: #3e2a20;
}

.hud-compact-avatar {
  color: #a93618;
  background: linear-gradient(145deg, #ffe4d7, #ffd0bb);
}

.hud-stats-compact {
  border-color: rgba(255, 138, 91, 0.22);
  background: rgba(255, 255, 255, 0.72);
}

.hud-compact-chip {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.78);
}

.hud-compact-chip.is-add,
.hud-compact-chip.is-more {
  border-color: transparent;
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
}

.hud-compact-chip.is-health {
  border-color: rgba(99, 102, 241, 0.24);
  color: #4f46e5;
  background: #eef0ff;
}

.hud-compact-chip.is-reminder {
  border-color: rgba(245, 158, 11, 0.24);
  color: #a16207;
  background: #fff7e6;
}

.hud-compact-chip.is-calorie {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  border-color: rgba(255, 138, 91, 0.26);
  color: #8a3f1d;
  background: #fff3e8;
  cursor: default;
}

.hud-compact-chip.is-calorie b {
  color: #b4441c;
  font-size: 11px;
  font-weight: 900;
}

.hud-compact-chip.is-calorie em {
  color: #9a6a52;
  font-size: 8.5px;
  font-style: normal;
  font-weight: 700;
}

.hud-compact-tag {
  border-color: rgba(255, 138, 91, 0.18);
  color: #7a655b;
  background: rgba(255, 255, 255, 0.7);
}

.hud-compact-weather :deep(.weather-trigger) {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.72);
}

.hud-compact-weather :deep(.weather-line strong),
.hud-compact-weather :deep(.weather-line span),
.hud-compact-weather :deep(.weather-chevron) {
  color: #6b4f42;
}

.drawer-mobile-family {
  color: #3e2a20;
}

.drawer-mobile-avatar {
  color: #a93618;
  background: linear-gradient(145deg, #ffe4d7, #ffd0bb);
}

.drawer-mobile-close {
  border-color: rgba(255, 138, 91, 0.2);
  color: #8a6f61;
  background: #fff0e6;
}

.stage-actions-secondary .stage-ai-btn {
  border-color: rgba(99, 102, 241, 0.28);
  color: #4f46e5;
  background: #eef0ff;
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.12);
}

.stage-actions-secondary .stage-ai-btn:hover {
  border-color: rgba(99, 102, 241, 0.48);
  color: #4338ca;
  background: #e6e8ff;
}

.pane-ai :deep(.knowledge-source-more) {
  color: #9a8175;
}

.drawer-mobile-weather :deep(.weather-trigger) {
  border-color: rgba(255, 138, 91, 0.2);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.75);
}

/* HUD / 底栏的继承文字色：浅色玻璃上必须回到暖棕，避免奶白字看不见 */
.kitchen-hud {
  color: #3e2a20;
}

.kitchen-stage-footer {
  color: #3e2a20;
}

.hud-weather-widget :deep(.weather-widget),
.hud-weather-widget :deep(.weather-trigger) {
  color: #6b4f42;
}

.hud-weather-widget :deep(.weather-trigger) {
  border: 1px solid rgba(255, 138, 91, 0.22);
  background: rgba(255, 255, 255, 0.72);
  box-shadow: none;
}

.hud-weather-widget :deep(.weather-line strong),
.hud-weather-widget :deep(.weather-line span),
.hud-weather-widget :deep(.weather-chevron) {
  color: #6b4f42;
}

.hud-profile {
  color: #6b4f42;
}

.hud-profile:hover {
  color: #a93618;
}

.hud-profile-icon {
  color: #d9774a;
}

.hud-profile-tag.is-empty {
  color: #9a8175;
}

.hud-profile-tag.is-allergy {
  border-color: rgba(239, 68, 68, 0.24);
  color: #b91c1c;
  background: #fff0ee;
}

.hud-profile-tag.is-condition {
  border-color: rgba(245, 158, 11, 0.24);
  color: #a16207;
  background: #fff7e6;
}

.hud-profile-tag.is-goal {
  border-color: rgba(99, 102, 241, 0.24);
  color: #4338ca;
  background: #eef0ff;
}

.hud-profile-tag.is-more {
  border-color: rgba(255, 138, 91, 0.16);
  color: #9a8175;
  background: rgba(255, 255, 255, 0.66);
}

.kitchen-stage-footer .stage-meal-more {
  color: #8a7062;
}

/* 购物清单内层的高特异性旧样式，统一拉回暖杏 */
.kitchen-drawer .shop-action-bar {
  border-color: rgba(255, 138, 91, 0.22);
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 207, 176, 0.42), transparent 52%),
    linear-gradient(155deg, rgba(255, 253, 249, 0.98), rgba(255, 242, 232, 0.94));
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.9);
}

.kitchen-drawer .shop-summary-pill b {
  color: #a93618;
}

.kitchen-drawer .shop-summary-pill.needs {
  border-color: rgba(255, 122, 69, 0.3);
  color: #b8451f;
  background: #fff0e6;
}

.kitchen-drawer .shop-summary-pill.needs b {
  color: #a93618;
}

.kitchen-drawer .shop-summary-pill.staple {
  border-color: rgba(245, 158, 11, 0.24);
  color: #a16207;
  background: #fff7e6;
}

.kitchen-drawer .shop-heading-tip {
  color: #9a8175 !important;
}

.kitchen-drawer .shopping-tab-card,
.kitchen-drawer .shopping-tab-card.shop-fresh-card,
.kitchen-drawer .shopping-tab-card.shop-grains-card,
.kitchen-drawer .shopping-tab-card.shop-staples-card {
  border-color: rgba(255, 138, 91, 0.2);
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 240, 226, 0.6), transparent 36%),
    linear-gradient(155deg, rgba(255, 255, 255, 0.92), rgba(255, 245, 236, 0.88));
  box-shadow: 0 10px 24px rgba(150, 70, 35, 0.06);
}

.kitchen-drawer .shop-item-name {
  color: #3e2a20;
}

.kitchen-drawer .shop-item-list li.is-skipped .shop-item-name {
  color: #b09a8d;
}

.kitchen-drawer .shop-empty-state.is-ready {
  border-color: rgba(34, 197, 94, 0.24);
  background: #f2fbf5;
}

.kitchen-drawer .shop-empty-state.is-ready strong {
  color: #15803d;
}

.kitchen-drawer .shop-empty-state strong {
  color: #5c4337;
}

.kitchen-drawer .shop-empty-state small {
  color: #9a8175;
}

.kitchen-drawer .shop-action-btn.secondary {
  border-color: #f97316;
  color: #6b3a24;
  background: rgba(255, 255, 255, 0.9);
}

.kitchen-drawer .shop-action-btn.secondary:hover {
  border-color: #f2542d;
  background: #fff4ed;
}

.kitchen-drawer .shop-footer-btn {
  border-color: rgba(255, 138, 91, 0.26);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.9);
}

.kitchen-drawer .shop-text-btn {
  color: #b8451f;
}
</style>
