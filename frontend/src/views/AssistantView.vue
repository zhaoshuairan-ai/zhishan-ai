<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import RecipeSummaryCard from '@/components/RecipeSummaryCard.vue'
import RecipeDetailDrawer from '@/components/RecipeDetailDrawer.vue'
import { useRoute, useRouter } from 'vue-router'
import { assistantApi, favoriteApi, pantryApi } from '@/api'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import type {
  AssistantAnswer,
  AssistantMessage,
  AssistantOverview,
  AssistantSession,
  AssistantSource,
  HealthProfile,
  PantryRecommendationDish,
  RecipeIngredient,
  RecipeOption,
} from '@/api/types'

const props = withDefaults(
  defineProps<{
    embedded?: boolean
    kitchenContext?: Record<string, unknown> | null
  }>(),
  {
    embedded: false,
    kitchenContext: null,
  },
)

const emit = defineEmits<{
  'open-inventory': []
  'open-plan': []
  'generate-plan': []
  'open-shopping': [payload: { names: string[]; source?: string }]
  'recipe-added': [payload: { plan_id: number; meals: unknown[] }]
  'favorites-changed': []
}>()

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const overview = ref<AssistantOverview | null>(null)
const sessions = ref<AssistantSession[]>([])

const HEALTH_PROFILE_CACHE_KEY = 'fsai_assistant_health_profile_v1'

function readCachedHealthProfile(): HealthProfile | null {
  try {
    const raw = localStorage.getItem(HEALTH_PROFILE_CACHE_KEY)
    return raw ? (JSON.parse(raw) as HealthProfile) : null
  } catch {
    return null
  }
}

const healthProfile = ref<HealthProfile | null>(readCachedHealthProfile())

async function loadAssistantHealthProfile(): Promise<HealthProfile | null> {
  try {
    const profile = await pantryApi.profile()
    healthProfile.value = profile
    try {
      localStorage.setItem(
        HEALTH_PROFILE_CACHE_KEY,
        JSON.stringify(profile),
      )
    } catch {
      /* localStorage 不可用时保留内存画像 */
    }
    return profile
  } catch {
    return healthProfile.value || readCachedHealthProfile()
  }
}
const sessionId = ref<number | null>(null)
const messages = ref<AssistantMessage[]>([])
const question = ref('')
const sending = ref(false)
const loadingSession = ref(false)
const errorMessage = ref('')
const historyOpen = ref(false)
const listRef = ref<HTMLElement | null>(null)
const inputRef = ref<{ focus: () => void; resizeTextarea?: () => void } | null>(null)
const expandedDishes = ref<Set<string>>(new Set())
const doneDishes = ref<Set<string>>(new Set())
const completingDish = ref('')
const savingRecipe = ref<number | null>(null)
const savedRecipeIds = ref<Set<number>>(new Set())
const favoriteIds = ref<Map<string, number>>(new Map())
const favoritingName = ref('')
const contextRecipe = ref<Record<string, unknown> | null>(null)
const contextTitle = computed(() => String(contextRecipe.value?.title || contextRecipe.value?.name || ''))
const isKnowledgeContext = computed(() => contextRecipe.value?.context_type === 'knowledge')
const contextSubject = computed(() =>
  isKnowledgeContext.value ? '这个成分' : contextRecipe.value?.meal_type ? '这道菜' : '这款食品',
)
const consumingRecipe = ref(false)
const activeRecipeMissing = ref<Array<{ name: string; amount: string }>>([])
const recipeDrawerOpen = ref(false)
const activeRecipeMessage = ref<AssistantMessage | null>(null)
const activeRecipeVersion = ref<'novice' | 'chef'>('novice')
const speechSupported = ref(false)
const speechOutputSupported = ref(false)
const listening = ref(false)
const speakingId = ref<number | null>(null)
const speechErrorShown = ref(false)
const knowledgeSourceOpen = ref(false)
let recognition: any = null
let voiceBase = ''
let voiceStartTimer: ReturnType<typeof setTimeout> | null = null


const stats = computed(() => overview.value?.stats)
const featured = computed(() => overview.value?.featured || [])
const hasMessages = computed(() => messages.value.length > 0)

// 空态/对话态切换时让多行输入框重新计算高度（Element Plus 不会自动收缩）
watch(hasMessages, async () => {
  await nextTick()
  inputRef.value?.resizeTextarea?.()
})
const currentSession = computed(() => sessions.value.find((item) => item.id === sessionId.value) || null)
const modeLabel = computed(() => stats.value?.mode_label || '检索直答（逐字来自知识库）')

const QUICK_PROMPTS = [
  { icon: '', label: '🍲 今天吃什么', prompt: '今天库存能做什么？请结合当前库存、临期食材、天气和我的健康画像，给我推荐今天的三餐。' },
  { icon: '', label: '⏰ 哪些临期', prompt: '我家有哪些临期或快过期的食材？请优先列出，并结合天气和健康画像告诉我今天怎么消耗。' },
  { icon: '', label: '🔍 查配料', prompt: '请帮我查一下这几种配料的作用和安全风险：' },
  { icon: '', label: '🩺 营养建议', prompt: '结合我的健康画像，请给我一些今天的营养建议。' },
  { icon: '', label: '🥬 食材相克', prompt: '请问以下两种食物可以一起吃吗？（例如：螃蟹和柿子）' },
  { icon: '', label: '📜 饮食禁忌', prompt: '请根据我的健康画像，帮我整理一下我最近的饮食禁忌。' },
]

function recordOf(value: unknown): Record<string, any> {
  return value && typeof value === 'object' ? (value as Record<string, any>) : {}
}

function textList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.map((item) => String(item || '').trim()).filter(Boolean)
}

const RECIPE_SAFETY_COPY =
  '菜谱为烹饪参考，不构成医疗或食品安全结论；生熟分开、肉蛋彻底加热，具体以食材实际状态为准。'

const LOCAL_GENERIC_STEPS = [
  '先把所有食材洗净、切好，调料提前放在手边；新手不要边炒边找调料。',
  '锅烧热后再放油，油面开始轻微晃动时下葱姜蒜等香料，小火炒香 10–20 秒，别炒焦。',
  '转中大火下主料快速翻炒；难熟的先下、易熟的后下，避免生熟不均。',
  '沿锅边淋少量料酒或清水，盖锅焖 1–2 分钟帮助食材熟透；时间按厚度调整。',
  '加盐、生抽等基础调料，先少放，尝味后再补，避免一次做咸。',
  '食材完全熟透、中心不再发白或带血水后出锅；剩菜及时冷藏，下次吃前热透。',
]

function friendlyAiError(raw?: string | null): string {
  const text = String(raw || '')
  if (!text) return ''
  if (
    /ConnectionError|Timeout|timed out|timeout|ECONN|Network|网络|连接|AI 菜谱生成失败|AI 选项生成失败/i.test(
      text,
    )
  ) {
    return 'AI 增强暂不可用，已保留可用的本地内容。'
  }
  if (/格式|解析|校验/.test(text)) return 'AI 返回内容未通过校验，已使用本地规则整理。'
  return 'AI 增强未能完成，已保留可用的本地内容。'
}

function friendlyRequestError(raw?: string | null): string {
  const text = String(raw || '')
  if (
    !text ||
    /ConnectionError|Timeout|timed out|timeout|ECONN|Network|Failed to fetch|AbortError|aborted|网络|连接|服务暂不可用|Error|Exception|HTTP|失败|超时|不可用|余额|balance/i.test(
      text,
    )
  ) {
    return 'AI 厨师暂时繁忙，已为你保留当前对话，可点击重试或使用本地规则做法。'
  }
  return text
}

function replacementNoteOf(message: AssistantMessage): string {
  const data = recipeDataOf(message)
  return String(data.replacement_note || '')
}

function recipeIngredientLines(message: AssistantMessage): string[] {
  const data = recipeDataOf(message)
  const raw = Array.isArray(data.ingredients) ? data.ingredients : []
  return raw
    .map((item) => {
      if (typeof item === 'string') return item.trim()
      if (item && typeof item === 'object') {
        const row = item as { name?: string; amount?: string }
        return `${row.name || ''} ${row.amount || ''}`.trim()
      }
      return ''
    })
    .filter(Boolean)
}

const kitchenContext = computed(() => recordOf(props.kitchenContext))
const kitchenWeather = computed(() => recordOf(kitchenContext.value.weather))
const kitchenInventory = computed(() => recordOf(kitchenContext.value.inventory))
const kitchenProfile = computed(() => recordOf(kitchenContext.value.profile))

function remainingText(days: unknown, statusText?: string) {
  const value = Number(days)
  if (!Number.isFinite(value)) return String(statusText || '临期')
  if (value < 0) return `已过期${Math.abs(Math.round(value))}天`
  if (value === 0) return '今天到期'
  return `还有${Math.round(value)}天`
}

const chefAddress = computed(() => {
  const user = auth.user
  return String(user?.real_name || user?.display_name || user?.username || '').trim()
})

function withChefAddress(text: string): string {
  return chefAddress.value ? `${chefAddress.value}，${text}` : text
}

const kitchenGreeting = computed(() => {
  const total = Number(kitchenInventory.value.total || 0)
  const expiring = Number(kitchenInventory.value.expiring || 0)
  const expired = Number(kitchenInventory.value.expired || 0)
  const urgentItems = Array.isArray(kitchenInventory.value.urgent_items)
    ? kitchenInventory.value.urgent_items
    : []
  const urgentText = urgentItems
    .slice(0, 3)
    .map((item: any) => `${String(item?.name || '食材')}${remainingText(item?.days_left, item?.status_text)}`)
    .join('、')
  const allergies = textList(kitchenProfile.value.allergies)
  const conditions = textList(kitchenProfile.value.conditions)
  const profileBits = [
    ...allergies.map((item) => (item.includes('过敏') ? item : `${item}过敏`)),
    ...conditions,
  ]
  const profileText = profileBits.length ? `已记录${profileBits.join('、')}。` : ''
  const weather = kitchenWeather.value
  const weatherText = weather.city
    ? `${weather.city} ${weather.temperature ?? '--'}℃ ${weather.description || weather.condition || ''}`.trim()
    : ''

  if (!total) {
    return {
      text: withChefAddress(
        `${profileText}家庭库存还是空的。可以先录入食材，也可以直接问我配料安全或食材相克。`,
      ),
      weatherText,
      contextChips: [
        { label: '库存待录入', tone: 'muted' },
        ...(allergies.length ? [{ label: `${allergies[0]}过敏`, tone: 'warning' }] : []),
        ...(conditions.length ? [{ label: conditions[0], tone: 'muted' }] : []),
        ...(weatherText ? [{ label: weatherText, tone: 'weather' }] : []),
      ],
    }
  }

  const stockLine = [`当前 ${total} 项库存`]
  if (expiring > 0) stockLine.push(`${expiring} 项临期`)
  else if (expired > 0) stockLine.push(`${expired} 项过期`)
  const urgentLine = urgentText ? `：${urgentText}` : ''
  const expiredLine = expiring > 0 && expired > 0 ? `，另有 ${expired} 项过期` : ''
  const question = expiring > 0
    ? '今天想优先消耗临期食材，还是查配料安全？'
    : '今天想先安排一餐，还是查配料安全？'
  const detailSeparator = urgentText && profileText ? '；' : '。'
  return {
    text: withChefAddress(
      `${stockLine.join('、')}${urgentLine}${expiredLine}${detailSeparator}${profileText}${question}`,
    ),
    weatherText,
    contextChips: [
      { label: `${total} 项库存`, tone: 'fresh' },
      ...(expiring || expired
        ? [{ label: expiring ? `${expiring} 项临期` : `${expired} 项过期`, tone: 'warning' }]
        : []),
      ...(allergies.length ? [{ label: `${allergies[0]}过敏`, tone: 'allergy' }] : []),
      ...(conditions.length ? [{ label: conditions[0], tone: 'muted' }] : []),
      ...(weatherText ? [{ label: weatherText, tone: 'weather' }] : []),
    ],
  }
})

const embeddedQuickPrompts = computed(() => {
  const expiring = Number(kitchenInventory.value.expiring || 0)
  const urgentItems = Array.isArray(kitchenInventory.value.urgent_items)
    ? kitchenInventory.value.urgent_items
    : []
  const expiringName = String(urgentItems[0]?.name || '')
  const allergies = textList(kitchenProfile.value.allergies)
  const conditions = textList(kitchenProfile.value.conditions)
  const mainAllergy = allergies[0] || ''
  // 配餐约束优先展示痛风/高尿酸，其次才是高血压，避免只显示第一个画像标签。
  const mainCondition =
    conditions.find((item) => /痛风|高尿酸/.test(item)) || conditions[0] || ''
  const restrictionBits = [
    mainAllergy ? mainAllergy.replace(/过敏$/, '') : '',
    mainCondition ? mainCondition.replace(/\/.*$/, '').replace(/（.*$/, '') : '',
  ].filter(Boolean)
  return [
    {
      icon: '🍲',
      label: '今天吃什么',
      prompt: '今天库存能做什么？请结合当前库存、临期食材、天气和我的健康画像，给我推荐今天的三餐。',
    },
    {
      icon: '⏰',
      label: expiring ? `优先消耗 ${expiring} 项临期` : '优先消耗临期',
      prompt: expiring
        ? `我家有 ${expiring} 项临期食材${expiringName ? `，先用${expiringName}` : ''}。请按到期先后给我安排今天怎么消耗，并避开我的饮食禁忌。`
        : '我家有哪些临期或快过期的食材？请优先列出，并告诉我今天怎么消耗。',
    },
    {
      icon: '🛡️',
      label: restrictionBits.length ? `避开${restrictionBits.join('/')}配餐` : '饮食禁忌配餐',
      prompt: `请结合我的健康画像${restrictionBits.length ? `（重点避开${restrictionBits.join('、')}）` : ''}，安排今天的三餐并说明替换理由。`,
    },
    {
      icon: '🔎',
      label: '查配料安全',
      prompt: '请帮我查一下这几种配料的作用和安全风险：',
    },
  ]
})

const activeQuickPrompts = computed(() => (props.embedded ? embeddedQuickPrompts.value : QUICK_PROMPTS))

const composerPlaceholder = computed(() => {
  if (!props.embedded) return '例如：隔夜菜到底能不能吃？西瓜和桃子一起吃会中毒吗？'
  const urgentItems = Array.isArray(kitchenInventory.value.urgent_items)
    ? kitchenInventory.value.urgent_items
    : []
  const urgentName = String(urgentItems[0]?.name || '')
  if (urgentName) return `问 AI 厨师：${urgentName}还能怎么做？`
  return '问 AI 厨师：今天吃什么？临期食材怎么消耗？配料是否安全？'
})

function showKitchenSources(message: AssistantMessage) {
  if (!props.embedded) return false
  const coverage = String(message.payload?.coverage || '')
  return Boolean(entryOf(message)) || ['inventory', 'profile', 'pantry_recipe'].includes(coverage)
}

const KITCHEN_STANDARDS = [
  { code: 'GB 2760-2024', name: '食品安全国家标准 食品添加剂使用标准' },
  { code: '《中国食物成分表》第6版', name: '中国疾病预防控制中心营养与健康所' },
  { code: '本站知识库', name: '已核对食品知识条目' },
]

function isKitchenGrounded(message: AssistantMessage) {
  const coverage = String(message.payload?.coverage || '')
  if (coverage === 'inventory' || coverage === 'pantry_recipe') return true
  return ['inventory_ai', 'inventory_rule', 'pantry_agent'].includes(message.mode)
}

function requestOneClickPlan() {
  if (props.embedded) {
    emit('generate-plan')
    return
  }
  router.push({ name: 'pantry', query: { tab: 'plan' } })
}

const FEATURED_ICONS = ['🔥', '❓', '🥗', '🧂', '🌙', '💧']

function featuredIcon(index: number) {
  return FEATURED_ICONS[index % FEATURED_ICONS.length]
}

function fillQuickPrompt(prompt: string) {
  question.value = prompt
  nextTick(() => {
    inputRef.value?.focus()
    inputRef.value?.resizeTextarea?.()
  })
}

function formatTime(value?: string) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return `${String(date.getMonth() + 1).padStart(2, '0')}/${String(date.getDate()).padStart(2, '0')}`
}

function scrollToBottom() {
  nextTick(() => {
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  })
}

async function loadOverview() {
  try {
    overview.value = await assistantApi.overview()
  } catch {
    /* 概览失败不阻塞提问 */
  }
}

function isMeaningfulQuestion(value: string) {
  const text = String(value || '').trim()
  if (!text) return false
  // 纯数字、纯标点、1-4 位连续英文字母（如 9999 / asd）视为无意义提问
  if (/^\d+$/.test(text)) return false
  if (/^[\s\p{P}\p{S}]+$/u.test(text)) return false
  if (/^[a-zA-Z]{1,4}$/.test(text)) return false
  if (/^(.)\1{3,}$/.test(text)) return false
  return true
}

async function loadSessions() {
  try {
    const data = await assistantApi.sessions()
    const seen = new Set<string>()

    sessions.value = data.items.filter((item) => {
      if (!isMeaningfulQuestion(item.title)) return false

      const key = item.title
        .trim()
        .toLowerCase()
        .replace(/[，。！？、：:；;,.!?\s]+/g, '')

      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  } catch {
    /* 未登录或网络异常时保持空列表 */
  }
}

async function openSession(id: number) {
  if (contextRecipe.value) {
    clearContextMode()
    messages.value = []
  }
  if (id === sessionId.value) {
    historyOpen.value = false
    return
  }
  loadingSession.value = true
  try {
    const data = await assistantApi.session(id)
    sessionId.value = id
    messages.value = data.session.messages || []
    historyOpen.value = false
    scrollToBottom()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '无法打开该对话')
  } finally {
    loadingSession.value = false
  }
}

function newChat() {
  clearContextMode()
  contextRecipe.value = null
  sessionId.value = null
  messages.value = []
  question.value = ''
  errorMessage.value = ''
  historyOpen.value = false
  inputRef.value?.focus()
}

async function clearHistory() {
  if (!sessions.value.length) return
  try {
    await ElMessageBox.confirm(
      `将删除全部 ${sessions.value.length} 条历史对话，删除后无法恢复。`,
      '清空历史记录',
      { type: 'warning', confirmButtonText: '全部删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const result = await assistantApi.clearSessions()
    sessions.value = []
    newChat()
    ElMessage.success(`已清空 ${result.deleted} 条历史对话`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '清空失败')
  }
}

async function removeSession(id: number) {
  try {
    await ElMessageBox.confirm('删除后这段对话将无法恢复，确定删除吗？', '删除对话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await assistantApi.removeSession(id)
    sessions.value = sessions.value.filter((item) => item.id !== id)
    if (sessionId.value === id) newChat()
    ElMessage.success('已删除')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '删除失败')
  }
}

function toAssistantMessage(data: AssistantAnswer): AssistantMessage {
  return {
    id: data.message_id,
    role: 'assistant',
    content: data.answer,
    mode: data.mode,
    matched_slug: data.entry?.slug ?? null,
    sources: data.sources,
    payload: {
      sections: data.sections,
      coverage: data.coverage,
      evidence: data.evidence,
      matched: data.matched,
      entry: data.entry,
      related: data.related,
      mode_note: data.mode_note,
      ai: data.ai_check,
      ai_error: data.ai_error,
      context_used: data.context_used,
      recipe_title: data.recipe_title,
      recipe_source: data.recipe_source,
      recipe_subject: data.recipe_subject,
      recipe_options: data.recipe_options,
      recipe_summary: data.recipe_summary,
      recipe_versions: data.recipe_versions,
      recipe_data: data.recipe_data,
      pantry_plan_id: data.pantry_plan_id,
      pantry_dishes: data.pantry_dishes,
      pantry_shopping: data.pantry_shopping,
      pantry_trace: data.pantry_trace,
      pantry_servings: data.pantry_servings,
      action: data.action,
      action_label: data.action_label,
      inventory_items: data.inventory_items,
      used_items: data.used_items,
      safety_notes: data.safety_notes,
    },
    created_at: new Date().toISOString(),
  }
}

function pantryDishes(message: AssistantMessage): PantryRecommendationDish[] {
  return message.payload?.pantry_dishes || []
}

const STAPLE_WORDS = ['油', '盐', '酱油', '生抽', '老抽', '蚝油', '醋', '料酒', '淀粉', '糖', '胡椒', '花椒', '八角', '桂皮', '香叶', '味精', '鸡精', '豆瓣酱', '番茄酱', '辣椒酱', '芝麻', '孜然', '咖喱', '五香粉', '十三香', '香油', '腐乳', '豆豉']
const FRESH_WORDS = ['菜', '鱼', '肉', '蛋', '果', '葱', '姜', '蒜', '青椒', '瓜', '豆', '菌', '菇']
const STAPLE_EXCEPTIONS = ['生抽', '老抽', '酱油', '蚝油', '料酒', '醋', '淀粉', '胡椒', '花椒', '豆瓣酱', '番茄酱', '辣椒酱', '香油', '芝麻', '孜然', '咖喱', '蒸鱼豉油', '豉油', '鱼露', '豆豉']

const GRAIN_PATTERN = /杂粮|米饭|大米|糙米|燕麦|藜麦|面条|挂面|馒头|粥/

function isStapleName(name: string): boolean {
  const text = name || ''
  if (GRAIN_PATTERN.test(text)) return true
  if (STAPLE_EXCEPTIONS.some((word) => text.includes(word))) return true
  if (FRESH_WORDS.some((word) => text.includes(word))) return false
  return STAPLE_WORDS.some((word) => text.includes(word))
}

function canonicalPantryKey(name: string): string {
  const text = String(name || '')
    .replace(/[（(].*?[)）]/g, '')
    .replace(/\d+(?:\.\d+)?.*$/, '')
    .replace(/\s+/g, '')
    .trim()
  if (/食用油|植物油|花生油|菜籽油|玉米油|橄榄油|调和油|香油|^油$/.test(text)) return '食用油'
  if (/食盐|^盐$/.test(text)) return '食盐'
  if (/杂粮饭|杂粮米|米饭|大米|糙米|燕麦|藜麦/.test(text)) return '杂粮饭'
  return text
}

function pantryItemLabel(name: string, amount = ''): string {
  const key = canonicalPantryKey(name)
  if (key === '食用油') return '食用油少量'
  if (key === '食盐') return '食盐少量'
  if (key === '杂粮饭') {
    const value = String(amount || '').trim()
    return value ? `杂粮饭${value.replace(/\s+/g, '')}` : '杂粮饭1小碗（约150g）'
  }
  const value = String(amount || '').trim()
  return `${name}${value ? ` ${value}` : ''}`.trim()
}

function dishMain(dish: PantryRecommendationDish) {
  return (dish.ingredients || []).filter((item) => item.role !== 'auxiliary')
}

function dishAuxiliary(dish: PantryRecommendationDish) {
  return (dish.ingredients || []).filter((item) => item.role === 'auxiliary')
}

function dishMissing(dish: PantryRecommendationDish) {
  const seen = new Set<string>()
  const items: RecipeIngredient[] = []
  const push = (item: RecipeIngredient) => {
    if (item.role === 'auxiliary') return
    if (isStapleName(item.name)) return
    const key = canonicalPantryKey(item.name)
    if (!key || seen.has(key)) return
    seen.add(key)
    items.push(item)
  }
  for (const item of dish.missing || []) push(item)
  // 有些方案只把主食标成 from_pantry=false，没有写进 missing；这里按库存标记再兜底一次。
  for (const item of dish.ingredients || []) {
    if (item.from_pantry === false) push(item)
  }
  return items
}

/** 主料已齐时，仍要把油盐和主食单独列成“建议核对”，不能直接说整道菜都齐。 */
function dishPantryChecks(dish: PantryRecommendationDish): string[] {
  const seen = new Set<string>()
  const checks: string[] = []
  const push = (name: string, amount = '') => {
    if (!isStapleName(name)) return
    const key = canonicalPantryKey(name)
    if (seen.has(key)) return
    seen.add(key)
    checks.push(pantryItemLabel(name, amount))
  }
  for (const item of dish.missing || []) push(item.name, item.amount)
  for (const item of dish.ingredients || []) {
    if (item.from_pantry === false) push(item.name, item.amount)
  }
  return checks
}

function pantryShoppingList(message: AssistantMessage): string[] {
  const seen = new Set<string>()
  const items: string[] = []
  for (const raw of message.payload?.pantry_shopping || []) {
    const text = String(raw || '').trim()
    if (!text) continue
    const key = canonicalPantryKey(text)
    if (!key || seen.has(key)) continue
    seen.add(key)
    if (key === '食用油' || key === '食盐') items.push(pantryItemLabel(key))
    else if (key === '杂粮饭') {
      const amount = text.replace(/^杂粮饭\s*/, '').trim()
      items.push(pantryItemLabel('杂粮饭', amount))
    } else {
      items.push(text)
    }
  }
  return items
}

function pantryShoppingIsStaple(item: string): boolean {
  return isStapleName(item)
}

function dishShoppingNames(dish: PantryRecommendationDish): string[] {
  const labels = new Map<string, string>()
  for (const item of dish.missing || []) {
    labels.set(canonicalPantryKey(item.name), pantryItemLabel(item.name, item.amount))
  }
  for (const item of dish.ingredients || []) {
    if (item.from_pantry === false) {
      labels.set(canonicalPantryKey(item.name), pantryItemLabel(item.name, item.amount))
    }
  }
  return [...labels.values()]
}

function dishKey(message: AssistantMessage, dish: PantryRecommendationDish): string {
  return `${message.id}-${dish.meal_index}`
}

function isDishDone(message: AssistantMessage, dish: PantryRecommendationDish): boolean {
  return doneDishes.value.has(dishKey(message, dish))
}

function isDishExpanded(message: AssistantMessage, dish: PantryRecommendationDish): boolean {
  return expandedDishes.value.has(dishKey(message, dish))
}

function toggleDish(message: AssistantMessage, dish: PantryRecommendationDish) {
  const key = dishKey(message, dish)
  const next = new Set(expandedDishes.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedDishes.value = next
}

async function completeDish(message: AssistantMessage, dish: PantryRecommendationDish) {
  const planId = message.payload?.pantry_plan_id
  if (!planId) return
  const missing = dish.missing || []
  const replaced = /替换|鸭蛋版|换成/.test(dish.name)
  if (missing.length || replaced) {
    const missingText = missing.map((item) => `${item.name} ${item.amount}`).join('、')
    try {
      await ElMessageBox.confirm(
        `${replaced ? '这道菜使用了替换食材；' : ''}${missingText ? `还有未备齐：${missingText}。` : ''}完成时只会按现有库存实际扣减，不存在的食材不会误扣。确定继续吗？`,
        '扣减库存前确认',
        { type: 'warning', confirmButtonText: '确认完成', cancelButtonText: '先不扣' },
      )
    } catch {
      return
    }
  }
  const key = dishKey(message, dish)
  completingDish.value = key
  try {
    const result = await pantryApi.completeRecipe(planId, dish.meal_index)
    doneDishes.value = new Set(doneDishes.value).add(key)
    if (result.already_done) {
      ElMessage.info('这道菜已经完成过，库存不会重复扣减')
    } else {
      const consumed = result.consumed.map((item) => `${item.name} -${item.deducted}${item.unit}`).join('、')
      const estimated = result.consumed.filter((item) => item.estimated).length
      const skipped = (result.skipped || []).length
      const base = consumed ? `已完成，扣减：${consumed}` : '已完成，但没有可精确扣减的库存'
      if (estimated || skipped) {
        ElMessage.warning(`${base}${estimated ? `；${estimated} 项按 1 个库存单位估算扣减` : ''}${skipped ? `；${skipped} 项用量不明确未扣减` : ''}`)
      } else {
        ElMessage.success(base)
      }
    }
  } catch (error) {
    ElMessage.error((error as ApiError).message || '完成失败')
  } finally {
    completingDish.value = ''
  }
}

function goInventory() {
  if (props.embedded) {
    emit('open-inventory')
    return
  }
  router.push('/inventory')
}

function openShoppingForDish(dish: PantryRecommendationDish) {
  const names = dishShoppingNames(dish)
  if (!names.length) {
    ElMessage.info('这道菜没有需要补购的食材')
    return
  }
  if (props.embedded) {
    emit('open-shopping', { names, source: dish.name })
    ElMessage.info(`已打开购物清单，并高亮「${dish.name}」缺料；不会扣库存或自动下单`)
    return
  }
  router.push({
    name: 'pantry',
    query: { tab: 'shopping', purchase: names[0] },
  })
}

function openShoppingForMessage(message: AssistantMessage) {
  const names = pantryShoppingList(message)
  if (!names.length) {
    ElMessage.info('当前没有需要补购的食材')
    return
  }
  if (props.embedded) {
    emit('open-shopping', { names, source: 'AI 菜谱' })
    ElMessage.info('已打开购物清单并高亮缺料；不会扣库存或自动下单')
    return
  }
  router.push({ name: 'pantry', query: { tab: 'shopping', purchase: names[0] } })
}

function recipeNameOf(message: AssistantMessage): string {
  return String(message.payload?.recipe_title || (message.payload?.recipe_data as Record<string, unknown> | undefined)?.title || '')
}

function recipeDataOf(message: AssistantMessage): Record<string, unknown> {
  const data = message.payload?.recipe_data
  if (data && typeof data === 'object') return data as Record<string, unknown>
  return {
    title: recipeNameOf(message),
    ingredients: message.payload?.recipe_summary?.main_ingredients || [],
  }
}

function dishFavoriteData(dish: PantryRecommendationDish): Record<string, unknown> {
  return {
    title: dish.name,
    name: dish.name,
    ingredients: dish.ingredients,
    main_ingredients: dish.main_ingredients,
    auxiliary_ingredients: dish.auxiliary_ingredients,
    steps: dish.steps,
    nutrition: dish.nutrition,
    versions: dish.versions,
    tips: dish.tips,
  }
}

async function loadFavorites() {
  try {
    const result = await favoriteApi.list()
    favoriteIds.value = new Map(result.items.map((item) => [item.recipe_name, item.id]))
  } catch {
    // 收藏状态加载失败不影响问答主流程
  }
}

async function toggleFavorite(name: string, data: Record<string, unknown>) {
  if (!name || favoritingName.value) return
  favoritingName.value = name
  try {
    const existing = favoriteIds.value.get(name)
    if (existing) {
      await favoriteApi.remove(existing)
      const next = new Map(favoriteIds.value)
      next.delete(name)
      favoriteIds.value = next
      ElMessage.success('已取消收藏')
    } else {
      const result = await favoriteApi.add(name, data)
      const next = new Map(favoriteIds.value)
      next.set(name, result.favorite.id)
      favoriteIds.value = next
      ElMessage.success('已加入我的收藏')
    }
    emit('favorites-changed')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '收藏操作失败')
  } finally {
    favoritingName.value = ''
  }
}

function recipeIngredientsForConsume(message: AssistantMessage): Array<{ name: string; amount: string }> {
  const data = recipeDataOf(message)
  const raw = Array.isArray(data.ingredients) ? data.ingredients : []
  const result: Array<{ name: string; amount: string }> = []
  for (const value of raw) {
    if (typeof value === 'object' && value) {
      const item = value as { name?: string; amount?: string }
      if (item.name) result.push({ name: String(item.name), amount: String(item.amount || '') })
    } else {
      const text = String(value || '').trim()
      const match = text.match(/^(.+?)\s+([\d一二三四五六七八九十百半].*)$/)
      result.push(match ? { name: match[1].trim(), amount: match[2].trim() } : { name: text, amount: '' })
    }
  }
  return result
}

function isAuxName(name: string): boolean {
  return /(盐|生抽|老抽|酱油|蚝油|醋|料酒|食用油|白糖|冰糖|淀粉|胡椒粉|花椒|葱|姜|蒜|豆瓣酱|鸡精|味精|水)/.test(name)
}

async function refreshActiveRecipeMissing(message: AssistantMessage) {
  const ingredients = recipeIngredientsForConsume(message).filter(
    (item) => item.name && !isAuxName(item.name),
  )
  if (!ingredients.length) {
    activeRecipeMissing.value = []
    return
  }
  try {
    const pantry = await pantryApi.list()
    const names = (pantry.items || []).map((item) => item.name)
    activeRecipeMissing.value = ingredients.filter(
      (item) => !names.some((name) => name.includes(item.name) || item.name.includes(name)),
    )
  } catch {
    activeRecipeMissing.value = []
  }
}

async function consumeActiveRecipe() {
  const message = activeRecipeMessage.value
  if (!message || consumingRecipe.value) return
  if (activeRecipeMissing.value.length) {
    ElMessage.warning('还有主食材未补齐，请先采购后再开始做')
    return
  }
  const ingredients = recipeIngredientsForConsume(message)
  if (!ingredients.length) {
    ElMessage.warning('这道菜还没有可扣减的食材数据')
    return
  }
  consumingRecipe.value = true
  try {
    const result = await pantryApi.consumeRecipe(recipeNameOf(message), ingredients)
    if (result.consumed?.length) {
      ElMessage.success(`已完成烹饪，扣减 ${result.consumed.length} 项库存`)
      activeRecipeMissing.value = result.missing || []
    } else if (result.missing?.length) {
      ElMessage.warning('库存中没有找到对应食材，暂未扣减，请先补购')
    } else {
      ElMessage.info(result.message)
    }
  } catch (error) {
    ElMessage.error((error as ApiError).message || '扣减库存失败')
  } finally {
    consumingRecipe.value = false
  }
}

function addMissingToShopping() {
  const first = activeRecipeMissing.value[0]
  if (!first) return
  if (props.embedded) {
    emit('open-plan')
  } else {
    router.push({ name: 'pantry', query: { tab: 'plan', purchase: first.name } })
  }
  recipeDrawerOpen.value = false
  ElMessage.info(`已打开采购清单，请确认缺少的「${first.name}」`)
}

function goRecipePlan() {
  if (props.embedded) {
    emit('open-plan')
    return
  }
  router.push({ path: '/pantry', query: { tab: 'plan' } })
}

function openRecipeDetails(message: AssistantMessage, version: 'novice' | 'chef' = 'novice') {
  activeRecipeMessage.value = message
  activeRecipeVersion.value = version
  recipeDrawerOpen.value = true
  activeRecipeMissing.value = []
  refreshActiveRecipeMissing(message)
}

function chooseRecipeOption(option: RecipeOption) {
  if (sending.value) return
  send(`我选${option.title}，请给出做法`)
}

function saveActiveRecipe(version: 'novice' | 'chef' = 'novice') {
  if (activeRecipeMessage.value) saveRecipeToPlan(activeRecipeMessage.value, version)
}

async function saveRecipeToPlan(message: AssistantMessage, version: 'novice' | 'chef' = 'novice') {
  const id = message.id
  const alreadySaved = savedRecipeIds.value.has(id)
  if (message.payload?.local_fallback) {
    ElMessage.info('本地应急做法暂不能写入食谱规划，请等 AI 恢复后重试')
    return
  }
  savingRecipe.value = id
  try {
    const result = await pantryApi.addRecipeFromAssistant(id, version)
    savedRecipeIds.value = new Set(savedRecipeIds.value).add(id)
    emit('recipe-added', { plan_id: result.plan_id, meals: result.meals || [] })
    ElMessage.success(
      alreadySaved
        ? '已更新食谱规划中的菜谱版本，今日方案与计数已同步'
        : '已加入食谱规划，今日方案和「食谱规划」计数已同步',
    )
  } catch (error) {
    ElMessage.error((error as ApiError).message || '加入食谱失败')
  } finally {
    savingRecipe.value = null
  }
}

function parseContextFromRoute(): Record<string, unknown> | null {
  const raw = route.query.context
  const value = Array.isArray(raw) ? raw[0] : raw
  if (!value) return null
  try {
    const parsed = JSON.parse(String(value))
    return parsed && typeof parsed === 'object' ? parsed as Record<string, unknown> : null
  } catch {
    return null
  }
}

function clearContextMode() {
  if (!contextRecipe.value && !route.query.context) return
  contextRecipe.value = null
  if (!props.embedded && route.query.context) router.replace({ name: 'assistant' })
}

function renderContextGreeting() {
  const title = String(contextRecipe.value?.title || contextRecipe.value?.name || '这道菜')
  sessionId.value = null
  messages.value = [{
    id: -Date.now(),
    role: 'assistant',
    content: isKnowledgeContext.value
      ? `🤖：已为您切换到【${title}】专属问答模式。想了解它的用途、安全边界或健康替代吗？`
      : `🤖：已为您切换到【${title}】专属问答模式。关于${contextSubject.value}的火候、食材替换或营养禁忌，您想了解什么？`,
    mode: 'context_ai',
    matched_slug: null,
    sources: [],
    payload: { coverage: 'context', context_recipe: contextRecipe.value || undefined },
    created_at: new Date().toISOString(),
  }]
  question.value = ''
  scrollToBottom()
}

function startContext(context: Record<string, unknown>) {
  contextRecipe.value = context
  renderContextGreeting()
}

async function send(text?: string) {
  if (listening.value) stopVoice()
  const value = (text ?? question.value).trim()
  if (!value || sending.value) return
  if (value.length < 2) {
    ElMessage.warning('问题太短了，请多写几个字')
    return
  }
  if (!isMeaningfulQuestion(value)) {
    ElMessage.warning('请输入具体问题，纯数字或乱码不会保存到历史记录')
    return
  }
  messages.value.push({
    id: -Date.now(),
    role: 'user',
    content: value,
    mode: 'user',
    matched_slug: null,
    sources: [],
    payload: {},
    created_at: new Date().toISOString(),
  })
  question.value = ''
  sending.value = true
  errorMessage.value = ''
  scrollToBottom()
  try {
    const liveProfile = await loadAssistantHealthProfile()
    const requestContext = contextRecipe.value
      ? {
          ...contextRecipe.value,
          ...(props.kitchenContext ? { kitchen_context: props.kitchenContext } : {}),
        }
      : props.kitchenContext
        ? { kitchen_context: props.kitchenContext }
        : null
    const data = await assistantApi.ask(
      value,
      sessionId.value,
      requestContext,
      liveProfile,
    )
    sessionId.value = data.session_id
    messages.value.push(toAssistantMessage(data))
    await loadSessions()
  } catch (error) {
    messages.value.pop()
    question.value = value
    const raw = (error as ApiError).message || ''
    errorMessage.value = friendlyRequestError(raw)
    ElMessage.error(errorMessage.value)
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

function refreshSpeechOutputSupport() {
  const synth = window.speechSynthesis
  if (!synth) {
    speechOutputSupported.value = false
    return
  }
  const voices = synth.getVoices?.() || []
  // 语音列表在部分浏览器里异步加载；为空时先保留入口，等 voiceschanged 或兜底计时器再判断。
  if (!voices.length) return
  speechOutputSupported.value = voices.some((voice) => /zh|chinese|中文|普通话/i.test(`${voice.lang} ${voice.name}`))
}

function setupSpeech() {
  const w = window as any
  const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition
  speechSupported.value = Boolean(Ctor)
  if (!Ctor || recognition) return
  const instance = new Ctor()
  instance.lang = 'zh-CN'
  instance.continuous = false
  instance.interimResults = true
  instance.onstart = () => {
    listening.value = true
    if (voiceStartTimer) {
      clearTimeout(voiceStartTimer)
      voiceStartTimer = null
    }
  }
  instance.onresult = (event: any) => {
    let finalText = ''
    let interimText = ''
    for (let index = event.resultIndex || 0; index < event.results.length; index += 1) {
      const result = event.results[index]
      const transcript = result?.[0]?.transcript || ''
      if (result?.isFinal) finalText += transcript
      else interimText += transcript
    }
    const text = (finalText || interimText).trim()
    if (!text) return
    const combined = voiceBase ? `${voiceBase} ${text}` : text
    question.value = combined.slice(0, 200)
    nextTick(() => inputRef.value?.resizeTextarea?.())
  }
  instance.onend = () => {
    listening.value = false
  }
  instance.onerror = (event: any) => {
    listening.value = false
    if (voiceStartTimer) {
      clearTimeout(voiceStartTimer)
      voiceStartTimer = null
    }
    const code = event?.error || ''
    if (code === 'not-allowed' || code === 'service-not-allowed') {
      ElMessage.warning('麦克风权限被拒绝，请在浏览器地址栏允许麦克风后重试')
    } else if (code === 'no-speech') {
      ElMessage.info('没有听清，请靠近麦克风再说一次')
    } else if (code === 'audio-capture') {
      ElMessage.warning('没有找到麦克风设备')
    } else if (code !== 'aborted') {
      ElMessage.warning('语音识别失败，请改用文字输入')
    }
  }
  recognition = instance
}

function toggleVoice() {
  if (!speechSupported.value) {
    ElMessage.info('当前浏览器不支持语音识别，请使用 Chrome/Edge，或直接输入文字')
    return
  }
  if (listening.value) {
    stopVoice()
    return
  }
  voiceBase = question.value.trim()
  try {
    recognition?.start()
    if (voiceStartTimer) clearTimeout(voiceStartTimer)
    voiceStartTimer = setTimeout(() => {
      if (!listening.value) {
        ElMessage.info('语音识别未能启动，请检查麦克风权限后重试')
        stopVoice()
      }
    }, 1600)
  } catch {
    ElMessage.info('语音识别暂时不可用，请直接输入文字')
  }
}

function stopVoice() {
  if (voiceStartTimer) {
    clearTimeout(voiceStartTimer)
    voiceStartTimer = null
  }
  try {
    recognition?.stop()
  } catch {
    /* ignore */
  }
  listening.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    send()
  }
}

/** 把 AI 回答里的 [K1] 渲染成可读的引用角标 */
function segments(text: string) {
  const parts: Array<{ type: 'text' | 'cite'; value: string }> = []
  const pattern = /\[K(\d{1,2})\]/g
  let lastIndex = 0
  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0
    if (index > lastIndex) parts.push({ type: 'text', value: text.slice(lastIndex, index) })
    parts.push({ type: 'cite', value: match[1] })
    lastIndex = index + match[0].length
  }
  if (lastIndex < text.length) parts.push({ type: 'text', value: text.slice(lastIndex) })
  return parts
}

function plainText(text: string) {
  return text
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/`/g, '')
}

function needsIngredientPhoto(message: AssistantMessage) {
  if (message.role !== 'assistant') return false
  const text = [
    message.content,
    ...sectionsOf(message).map((section) => section.text),
  ].join(' ')

  return (
    /(?:配料表|包装标签|配料信息).{0,40}(?:没|未|还没|上传|发送|发来|提供|拍照)/.test(text) ||
    /(?:没|未|还没).{0,40}(?:配料表|包装标签|配料信息)/.test(text)
  )
}

function goIngredientPhoto() {
  router.push({ name: 'analyze' })
}

function paragraphs(text: string) {
  return plainText(text)
    .split(/\n{2,}/)
    .filter((item) => item.trim())
}

function relatedOf(message: AssistantMessage) {
  return message.payload?.related || []
}

function verifiedCount(sources: AssistantSource[]) {
  return sources.filter((item) => item.verified).length
}

function sectionsOf(message: AssistantMessage) {
  return message.payload?.sections || []
}

function isAiDegraded(message: AssistantMessage): boolean {
  return Boolean(
    message.payload?.ai_error &&
      (message.payload?.coverage === 'recipe' || message.payload?.coverage === 'recipe_options') &&
      (message.payload?.recipe_summary || sectionsOf(message).length),
  )
}

function messageAiError(message: AssistantMessage): string {
  return friendlyAiError(message.payload?.ai_error)
}

function previousUserText(message: AssistantMessage): string {
  const index = messages.value.findIndex((item) => item.id === message.id)
  for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
    const item = messages.value[cursor]
    if (item.role === 'user' && item.content.trim()) return item.content.trim()
  }
  return ''
}

async function retryAssistant(message: AssistantMessage) {
  if (sending.value) return
  const text = previousUserText(message)
  if (!text) {
    ElMessage.info('没有找到这条回答对应的问题，请在输入框重新提问')
    return
  }
  const index = messages.value.findIndex((item) => item.id === message.id)
  if (index >= 0) {
    messages.value.splice(index, 1)
    let userIndex = index - 1
    while (userIndex >= 0 && messages.value[userIndex]?.role !== 'user') userIndex -= 1
    if (userIndex >= 0) messages.value.splice(userIndex, 1)
  }
  await send(text)
}

function localDishTopic(text: string): string {
  const value = text
    .replace(/^(请问|麻烦|帮我|能不能|能|可以|请)\s*/g, '')
    .replace(/(怎么做|如何做|怎样做|的做法|做法|教程|步骤).*$/g, '')
    .replace(/[，。！？,.!?]/g, '')
    .trim()
  return value && value.length <= 14 ? value : '这道菜'
}

function useLocalRuleFallback() {
  const source = question.value.trim()
  if (!source) {
    ElMessage.info('请先在输入框写下想做的菜')
    return
  }
  const topic = localDishTopic(source)
  const title = `${topic} · 本地规则做法`
  const versions = {
    novice: { steps: LOCAL_GENERIC_STEPS, tips: ['先少放盐，尝味后再补。'] },
    chef: {
      steps: [
        ...LOCAL_GENERIC_STEPS,
        '大厨技巧：锅先烧到微微冒烟，再下冷油润锅，形成不粘面后再下主料。',
        '大厨技巧：出锅前转大火收汁或勾薄芡，再淋少量明油提亮。',
      ],
      tips: ['先少放盐，尝味后再补。', '所有“适量”都先少放，尝味后再调整。'],
    },
  }
  const sections = LOCAL_GENERIC_STEPS.map((step, index) => ({
    key: `step-${index}`,
    label: `第 ${index + 1} 步`,
    text: step,
  }))
  messages.value.push({
    id: -Date.now(),
    role: 'assistant',
    content: `AI 厨师暂时繁忙，先给你一套本地规则做法。\n\n${LOCAL_GENERIC_STEPS.map(
      (step, index) => `${index + 1}. ${step}`,
    ).join('\n')}`,
    mode: 'recipe_rule_fallback',
    matched_slug: null,
    sources: [],
    payload: {
      coverage: 'recipe',
      matched: true,
      sections,
      ai_error: null,
      local_fallback: true,
      recipe_title: title,
      recipe_source: '本地规则兜底（未调用大模型）',
      recipe_summary: {
        title,
        time: '约30分钟',
        difficulty: '新手',
        main_ingredients: ['主料 按现有食材', '基础调料 油盐'],
        safety: RECIPE_SAFETY_COPY,
      },
      recipe_versions: versions,
      recipe_data: {
        title,
        ingredients: ['主料 按现有食材准备', '基础调料 食用油、盐、生抽'],
        steps: LOCAL_GENERIC_STEPS,
        tips: ['先少放盐，尝味后再补。'],
        safety: [RECIPE_SAFETY_COPY],
        versions,
      },
    },
    created_at: new Date().toISOString(),
  })
  question.value = ''
  errorMessage.value = ''
  scrollToBottom()
  ElMessage.success('已切换到本地规则做法')
}

function speechTextOf(message: AssistantMessage) {
  const sections = sectionsOf(message)
  if (sections.length) {
    return sections.map((section) => `${section.label}：${section.text}`).join('。')
  }
  return String(message.content || '')
}

function toggleSpeak(message: AssistantMessage) {
  if (!speechOutputSupported.value || !window.speechSynthesis) {
    ElMessage.warning('当前环境不支持语音播报')
    return
  }

  const synth = window.speechSynthesis
  if (speakingId.value === message.id) {
    synth.cancel()
    speakingId.value = null
    return
  }

  synth.cancel()
  const text = speechTextOf(message)
    .replace(/\[K\d+\]/g, '')
    .replace(/[*_#>`]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  if (!text) return

  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = 'zh-CN'
  utterance.rate = 1
  utterance.pitch = 1
  utterance.onend = () => {
    if (speakingId.value === message.id) speakingId.value = null
  }
  utterance.onerror = () => {
    if (speakingId.value === message.id) speakingId.value = null
    speechOutputSupported.value = false
    if (!speechErrorShown.value) {
      speechErrorShown.value = true
      ElMessage.warning('语音播报暂不可用，当前环境可能不支持中文语音，请直接阅读文字')
    }
  }
  speakingId.value = message.id
  synth.speak(utterance)
}

function entryOf(message: AssistantMessage) {
  return message.payload?.entry || null
}

onMounted(async () => {
  setupSpeech()
  refreshSpeechOutputSupport()
  const synth = window.speechSynthesis
  if (synth) {
    synth.addEventListener?.('voiceschanged', refreshSpeechOutputSupport)
    window.setTimeout(() => {
      if (!synth.getVoices?.().length) speechOutputSupported.value = false
    }, 1500)
  }
  const routeContext = parseContextFromRoute()
  if (routeContext) contextRecipe.value = routeContext
  await Promise.all([
    loadOverview(),
    loadSessions(),
    loadFavorites(),
    loadAssistantHealthProfile(),
  ])
  if (contextRecipe.value) renderContextGreeting()

  const rawPrompt = route.query.prompt
  const initialPrompt = String(Array.isArray(rawPrompt) ? rawPrompt[0] : rawPrompt || '').trim()
  if (initialPrompt) {
    await send(initialPrompt)
    const query = { ...route.query }
    delete query.prompt
    if (props.embedded) query.tab = 'ai'
    router.replace({ name: props.embedded ? 'pantry' : 'assistant', query })
  }
})

defineExpose({
  send,
  newChat,
  startContext,
  clearContextMode,
})

onUnmounted(() => {
  try {
    recognition?.abort?.()
  } catch {
    /* ignore */
  }
  if (window.speechSynthesis) {
    window.speechSynthesis.removeEventListener?.('voiceschanged', refreshSpeechOutputSupport)
    window.speechSynthesis.cancel()
  }
  speakingId.value = null
  recognition = null
})
</script>

<template>
  <div class="assistant-page" :class="{ 'is-embedded': embedded }">
    <header v-if="embedded" class="embedded-head">
      <div class="embedded-title">
        <span class="embedded-avatar">👨‍🍳<i class="embedded-online" aria-hidden="true" /></span>
        <div class="embedded-title-copy">
          <strong>AI 厨师 · 食安智询官</strong>
          <small class="embedded-status">
            <i class="embedded-status-dot" aria-hidden="true" />
            已连接家庭库存<span>·</span>临期提醒<span>·</span>天气与健康画像
          </small>
        </div>
      </div>
      <div class="embedded-actions">
        <button type="button" @click="newChat">＋ 新对话</button>
        <button type="button" @click="historyOpen = true">🕘 历史</button>
      </div>
    </header>

    <header v-if="!embedded" class="assistant-hero card">
      <div class="hero-main">
        <div class="hero-badge">
          <el-icon><ChatDotRound /></el-icon>
          RAG 知识库问答
        </div>
        <h1>AI 食安智询官</h1>
        <p>
          基于 RAG 增强检索与权威知识库构建。解答食安疑惑、提供营养建议、规划家常菜谱，所有科普均带权威来源。
        </p>
        <div class="hero-meta">
          <el-tag size="small" type="success" effect="light">{{ modeLabel }}</el-tag>
          <span class="hero-stat">已核对 {{ stats?.verified ?? '—' }} 条 · 待核验 {{ stats?.pending ?? '—' }} 条</span>
        </div>
      </div>
      <div class="hero-actions">
        <el-button type="primary" @click="newChat">
          <el-icon><Plus /></el-icon>
          新对话
        </el-button>
        <el-button class="history-btn" plain @click="historyOpen = true">
          <el-icon><Clock /></el-icon>
          历史对话
        </el-button>
      </div>
    </header>

    <div class="assistant-body">
      <aside v-if="!embedded" class="session-panel card">
        <div class="panel-head">
          <span>历史对话</span>
          <div class="panel-head-actions">
            <el-button text size="small" @click="newChat">新建</el-button>
            <el-button text size="small" type="danger" :disabled="!sessions.length" @click="clearHistory">
              清空历史
            </el-button>
          </div>
        </div>
        <div v-if="!sessions.length" class="panel-empty">还没有对话，问一个问题就会生成</div>
        <ul v-else class="session-list session-list-main">
          <li
            v-for="item in sessions"
            :key="item.id"
            :class="{ active: item.id === sessionId }"
            @click="openSession(item.id)"
          >
            <div class="session-main">
              <div class="session-title" :title="item.title">
                {{ item.title }}
              </div>
              <span class="session-count">
                {{ item.message_count ?? 0 }} 条对话
              </span>
            </div>

            <div class="session-side">
              <span class="session-time">
                {{ formatTime(item.updated_at) }}
              </span>
              <el-icon
                class="session-del"
                aria-label="删除对话"
                @click.stop="removeSession(item.id)"
              >
                <Delete />
              </el-icon>
            </div>
          </li>
        </ul>
      </aside>

      <section class="chat card">
        <div
          class="knowledge-source"
          :class="{ 'is-expanded': knowledgeSourceOpen }"
          :role="embedded ? 'button' : undefined"
          :tabindex="embedded ? 0 : undefined"
          :aria-expanded="embedded ? knowledgeSourceOpen : undefined"
          :title="embedded ? '点击展开知识底座说明' : undefined"
          @click="embedded && (knowledgeSourceOpen = !knowledgeSourceOpen)"
          @keydown.enter.prevent="embedded && (knowledgeSourceOpen = !knowledgeSourceOpen)"
        >
          <span class="knowledge-source-icon" aria-hidden="true">🔐</span>
          <span class="knowledge-source-text">
            {{ embedded ? '已连接库存 · GB 2760 · 成分表' : '知识来源：中国食物成分表、GB 2760 国家标准' }}
          </span>
          <span v-if="embedded" class="knowledge-source-more">
            {{ knowledgeSourceOpen ? '收起' : '说明' }}
          </span>
        </div>

        <div ref="listRef" class="chat-list">
          <div v-if="!hasMessages" class="welcome" :class="{ 'chef-welcome': embedded }">
            <template v-if="embedded">
              <div class="chef-greeting">
                <div class="chef-greeting-avatar">
                  👨‍🍳
                  <i aria-hidden="true" />
                </div>
                <div class="chef-greeting-bubble">
                  <span class="chef-greeting-kicker">正在看你的家庭库存</span>
                  <p>{{ kitchenGreeting.text }}</p>
                  <div class="chef-context-chips">
                    <span
                      v-for="chip in kitchenGreeting.contextChips"
                      :key="`${chip.tone}-${chip.label}`"
                      class="chef-context-chip"
                      :class="`is-${chip.tone}`"
                    >
                      {{ chip.label }}
                    </span>
                  </div>
                </div>
              </div>
              <p class="chef-welcome-note">
                回答会结合库存、临期、天气与健康画像，并标注「GB 2760 / 食物成分表」来源。
              </p>
            </template>
            <template v-else>
              <div class="welcome-icon"><el-icon><Reading /></el-icon></div>
              <h2>从一个常见问题开始</h2>
              <p class="welcome-tip">
                每个回答都带「结论 / 为什么 / 依据 / 来源」；知识库没有的问题会说明情况，必要时给出 AI 补充回答。
              </p>
              <div class="suggestion-grid">
                <button
                  v-for="(item, index) in featured"
                  :key="item.slug"
                  type="button"
                  class="suggestion"
                  @click="send(item.question || item.title)"
                >
                  <span class="suggestion-icon" aria-hidden="true">{{ featuredIcon(index) }}</span>
                  <span class="suggestion-copy">
                    <span class="suggestion-title">{{ item.title }}</span>
                    <span class="suggestion-cat">{{ item.category_label }}</span>
                  </span>
                </button>
              </div>
              <div class="welcome-note">
                <el-icon><InfoFilled /></el-icon>
                本助手用于科普参考，不构成医疗诊断；身体不适请及时就医。
              </div>
            </template>
          </div>

          <template v-for="message in messages" :key="message.id">
            <div v-if="message.role === 'user'" class="bubble-row user">
              <div class="bubble user-bubble">{{ message.content }}</div>
            </div>

            <div v-else class="answer">
              <div class="answer-head">
                <span class="answer-avatar">
                  <span v-if="embedded" class="answer-chef" aria-hidden="true">👨‍🍳</span>
                  <el-icon v-else><ChatDotRound /></el-icon>
                </span>
                <div class="answer-head-main">
                  <template v-if="entryOf(message)">
                    <div class="answer-title">{{ entryOf(message)?.title }}</div>
                    <div class="answer-tags">
                      <el-tag size="small" effect="plain">{{ entryOf(message)?.category_label }}</el-tag>
                      <el-tag
                        size="small"
                        :type="entryOf(message)?.verification_status === 'verified' ? 'success' : 'warning'"
                        effect="light"
                      >
                        {{ entryOf(message)?.verification_label }}
                      </el-tag>
                      <el-tag v-if="message.payload?.coverage === 'related'" size="small" type="warning" effect="dark">
                        未直接命中
                      </el-tag>
                      <el-tag v-if="message.payload?.context_used" size="small" type="info" effect="plain">已结合上文</el-tag>
                      <span class="answer-mode">
                        {{ message.mode === 'ai' ? 'RAG 知识提炼 · 已溯源防幻觉' : message.mode === 'ai_rerank' ? 'AI 匹配相近条目 · 内容取自条目原文' : message.mode === 'ai_general' ? 'AI 补充回答' : '检索直答 · 未调用大模型' }}
                      </span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'recipe'">
                    <div class="answer-title">{{ message.payload?.recipe_title || '家常菜谱' }}</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">
                        {{ message.mode === 'recipe_ai' ? 'AI 烹饪步骤' : message.mode === 'recipe_replace' ? '按当前菜谱替换' : '菜谱整理' }}
                      </el-tag>
                      <span class="answer-mode">
                        {{ message.mode === 'recipe_ai' ? '按通用烹饪知识生成 · 非本站核验' : '新手版 / 大厨版可切换 · 非食品安全结论' }}
                      </span>
                      <el-tag v-if="message.payload?.context_used" size="small" type="info" effect="plain">已结合上文</el-tag>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'recipe_options'">
                    <div class="answer-title">推荐做法 · 先选一个</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">菜谱教练</el-tag>
                      <span class="answer-mode">先给 2–3 个方向，选定后再展开步骤</span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'context'">
                    <div class="answer-title">当前{{ contextSubject === '这款食品' ? '食品' : '菜谱' }}专属问答 · {{ contextTitle }}</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">已带入菜谱上下文</el-tag>
                      <span class="answer-mode">AI 会结合食材、步骤和营养回答省略追问</span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'pantry_recipe'">
                    <div class="answer-title">根据食材管家推荐 · {{ message.payload?.pantry_servings || 2 }} 人份</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">食材管家</el-tag>
                      <span class="answer-mode">已结合现有库存、份量与健康画像</span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'inventory'">
                    <div class="answer-title">结合食材库存的回答</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">食材管家</el-tag>
                      <span class="answer-mode">
                        已读取 {{ message.payload?.inventory_items?.length || 0 }} 项库存，结合问题回答
                      </span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'profile'">
                    <div class="answer-title">结合您的健康画像 · 专属建议</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="success" effect="plain">专属营养</el-tag>
                      <span class="answer-mode">已读取您的健康档案</span>
                    </div>
                  </template>
                  <template v-else-if="message.payload?.coverage === 'general'">
                    <div class="answer-title">AI 营养师综合建议</div>
                    <div class="answer-tags">
                      <el-tag size="small" type="info" effect="plain">AI 补充</el-tag>
                      <span class="answer-mode">结合常识与您的健康画像</span>
                      <el-tag v-if="message.payload?.context_used" size="small" type="info" effect="plain">已结合上文</el-tag>
                    </div>
                  </template>
                  <div v-else class="answer-title">未在国标库中匹配到完全一致的答案</div>
                  <div v-if="showKitchenSources(message)" class="answer-source-row" aria-label="回答来源">
                    <span>GB 2760</span>
                    <span>食物成分表</span>
                  </div>
                </div>
              </div>

              <div
                v-if="message.payload?.mode_note && message.payload?.coverage !== 'general' && message.payload?.coverage !== 'recipe'"
                class="mode-note"
              >
                <el-icon><InfoFilled /></el-icon>
                {{ message.payload.mode_note }}
              </div>

              <div v-if="message.payload?.coverage === 'general'" class="general-warning">
                <el-icon><InfoFilled /></el-icon>
                <span>涉及用药、中毒、过敏请务必咨询医生或药师。</span>
              </div>

              <div v-if="message.payload?.coverage === 'recipe'" class="general-warning recipe-safety-once">
                <el-icon><InfoFilled /></el-icon>
                <span>{{ RECIPE_SAFETY_COPY }}</span>
              </div>

              <div v-if="isAiDegraded(message)" class="recipe-degraded">
                <span>已使用本地规则引擎生成，AI增强暂不可用。</span>
                <button type="button" :disabled="sending" @click="retryAssistant(message)">重新生成</button>
              </div>

              <div
                v-if="message.payload?.coverage === 'recipe_options' && message.payload?.recipe_options?.length"
                class="recipe-option-grid"
              >
                <button
                  v-for="option in message.payload.recipe_options"
                  :key="option.title"
                  type="button"
                  class="recipe-option"
                  :disabled="sending"
                  @click="chooseRecipeOption(option)"
                >
                  <div class="recipe-option-head">
                    <strong>{{ option.title }}</strong>
                    <span>{{ option.time || '约30分钟' }}</span>
                  </div>
                  <div class="recipe-option-main">
                    <span v-for="item in option.main_ingredients" :key="item">{{ item }}</span>
                  </div>
                  <p v-if="option.safety" class="recipe-option-safety">⚠️ {{ option.safety }}</p>
                  <span class="recipe-option-cta">选这个做法 →</span>
                </button>
              </div>

              <template v-if="message.payload?.matched === false">
                <p class="unmatched-text">{{ message.content }}</p>
                <div v-if="relatedOf(message).length" class="related-block">
                  <span class="related-label">看看这些相关问题：</span>
                  <button
                    v-for="item in relatedOf(message)"
                    :key="item.slug"
                    type="button"
                    class="related-chip"
                    @click="send(item.title)"
                  >
                    {{ item.title }}
                  </button>
                </div>
              </template>

              <template v-else>
                <div v-if="message.payload?.coverage === 'inventory'" class="ai-answer inventory-answer">
                  <p v-for="(paragraph, index) in paragraphs(message.content)" :key="index">{{ paragraph }}</p>
                </div>
                <div v-if="message.payload?.action === 'jump_to_inventory'" class="inventory-action">
                  <el-button type="success" plain @click="goInventory">
                    {{ message.payload?.action_label || '管理我的冰箱库存' }}
                  </el-button>
                </div>
                <RecipeSummaryCard
                  v-if="message.payload?.coverage === 'recipe' && message.payload?.recipe_summary"
                  :summary="message.payload.recipe_summary"
                  :versions="message.payload.recipe_versions || null"
                  :ingredients="recipeIngredientLines(message)"
                  :note="replacementNoteOf(message)"
                  :show-safety="false"
                  :local-only="Boolean(message.payload?.local_fallback)"
                  :saved="savedRecipeIds.has(message.id)"
                  :saving="savingRecipe === message.id"
                  :favorite="favoriteIds.has(recipeNameOf(message))"
                  :favoriting="favoritingName === recipeNameOf(message)"
                  @view="openRecipeDetails(message, $event)"
                  @save="saveRecipeToPlan(message, $event)"
                  @favorite="toggleFavorite(recipeNameOf(message), recipeDataOf(message))"
                />
                <div v-if="sectionsOf(message).length && message.payload?.coverage !== 'recipe'" class="sections">
                  <div v-for="section in sectionsOf(message)" :key="section.key" class="section">
                    <div class="section-label">{{ section.label }}</div>
                    <p class="section-text">{{ section.text }}</p>
                  </div>
                </div>
                <div v-else-if="message.payload?.coverage !== 'recipe'" class="ai-answer">
                  <p v-for="(paragraph, index) in paragraphs(message.content)" :key="index">
                    <template v-for="(segment, segIndex) in segments(paragraph)" :key="segIndex">
                      <span v-if="segment.type === 'text'">{{ segment.value }}</span>
                      <sup v-else class="cite">{{ segment.value }}</sup>
                    </template>
                  </p>
                </div>

                <div v-if="needsIngredientPhoto(message)" class="ingredient-photo-action">
                  <el-button type="primary" plain @click="goIngredientPhoto">
                    <span class="emoji emoji1f4f7" aria-hidden="true">📷</span>
                    去拍照识别配料表
                  </el-button>
                </div>

                <div v-if="message.payload?.coverage === 'pantry_recipe' && pantryDishes(message).length" class="pantry-dishes">
                  <article
                    v-for="dish in pantryDishes(message)"
                    :key="dish.meal_index"
                    class="pantry-dish"
                  >
                    <div class="pantry-dish-head">
                      <div>
                        <span class="pantry-meal-type">{{ dish.meal_type }}</span>
                        <strong>{{ dish.name }}</strong>
                      </div>
                      <div class="pantry-dish-tags">
                        <button
                          type="button"
                          class="pantry-favorite"
                          :disabled="favoritingName === dish.name"
                          @click.stop="toggleFavorite(dish.name, dishFavoriteData(dish))"
                        >
                          {{ favoriteIds.has(dish.name) ? '⭐ 已收藏' : '☆ 收藏' }}
                        </button>
                        <el-tag v-if="dishMissing(dish).length" size="small" type="warning" effect="plain">
                          缺 {{ dishMissing(dish).length }} 项
                        </el-tag>
                        <el-tag v-if="isDishDone(message, dish)" size="small" type="success" effect="plain">已完成</el-tag>
                      </div>
                    </div>
                    <div class="pantry-ingredient-groups">
                      <div class="pantry-ingredient-group">
                        <span class="pantry-ingredient-label">主食材</span>
                        <div class="pantry-ingredients">
                          <span v-for="item in dishMain(dish)" :key="`${dish.meal_index}-${item.name}`" class="pantry-chip">
                            {{ item.name }} {{ item.amount }}
                            <em v-if="item.expiring">临期</em>
                          </span>
                        </div>
                      </div>
                      <div v-if="dishAuxiliary(dish).length" class="pantry-ingredient-group">
                        <span class="pantry-ingredient-label">辅料</span>
                        <div class="pantry-ingredients">
                          <span v-for="item in dishAuxiliary(dish)" :key="`${dish.meal_index}-${item.name}`" class="pantry-chip auxiliary">
                            {{ item.name }} {{ item.amount }}
                          </span>
                        </div>
                      </div>
                    </div>
                    <div v-if="dishMissing(dish).length" class="pantry-missing-block">
                      <div class="pantry-missing-title">主料需要补购（{{ dishMissing(dish).length }}）</div>
                      <div class="pantry-missing-chips">
                        <span v-for="item in dishMissing(dish)" :key="item.name" class="pantry-missing-chip">
                          {{ item.name }} {{ item.amount }}
                        </span>
                      </div>
                      <button type="button" class="pantry-buy-btn" @click="openShoppingForDish(dish)">
                        去补购并高亮
                      </button>
                    </div>
                    <div v-else class="pantry-ready-block">
                      <p class="pantry-ready">主料已齐，可以开始做</p>
                      <p v-if="dishPantryChecks(dish).length" class="pantry-staple-check">
                        常备调料/主食建议核对：{{ dishPantryChecks(dish).join('、') }}
                        <button type="button" class="pantry-buy-btn inline" @click="openShoppingForDish(dish)">
                          去核对
                        </button>
                      </p>
                    </div>
                    <div class="pantry-actions">
                      <el-button size="small" @click="toggleDish(message, dish)">
                        {{ isDishExpanded(message, dish) ? '收起步骤' : '查看步骤' }}
                      </el-button>
                      <el-button
                        size="small"
                        type="primary"
                        :loading="completingDish === dishKey(message, dish)"
                        :disabled="isDishDone(message, dish)"
                        @click="completeDish(message, dish)"
                      >
                        {{ isDishDone(message, dish) ? '已完成' : '已完成，扣减库存' }}
                      </el-button>
                    </div>
                    <ol v-if="isDishExpanded(message, dish)" class="pantry-steps">
                      <li v-for="(step, index) in dish.steps" :key="index">{{ step }}</li>
                    </ol>
                  </article>
                  <div v-if="pantryShoppingList(message).length" class="pantry-shopping">
                    <p v-if="pantryShoppingList(message).some((item) => !pantryShoppingIsStaple(item))">
                      全部可能需要补购：{{ pantryShoppingList(message).join('、') }}
                    </p>
                    <p v-else>
                      主料已齐，可以开始做；常备调料/主食建议核对：{{ pantryShoppingList(message).join('、') }}
                    </p>
                    <button type="button" class="pantry-buy-btn" @click="openShoppingForMessage(message)">
                      查看购物清单并高亮
                    </button>
                  </div>
                </div>

                <div v-if="!sectionsOf(message).length && message.payload?.evidence" class="evidence-block">
                  <span class="section-label">依据摘要</span>
                  <p class="section-text">{{ message.payload.evidence }}</p>
                </div>

                <div v-if="message.sources.length" class="sources">
                <div class="sources-hint">回答中的 [K1] 指向下方「{{ entryOf(message)?.title }}」条目的来源文档</div>
                  <div class="sources-title">
                    <el-icon><Link /></el-icon>
                    该条目的参考来源（{{ message.sources.length }}）
                    <span class="sources-verified">已核对 {{ verifiedCount(message.sources) }}</span>
                  </div>
                  <ol class="source-list">
                    <li v-for="(source, index) in message.sources" :key="source.id" class="source-item">
                      <span class="source-index">{{ index + 1 }}</span>
                      <div class="source-main">
                        <div class="source-name">
                          {{ source.name }}
                          <el-tag v-if="source.verified" size="small" type="success" effect="plain">已核对</el-tag>
                          <el-tooltip
                            v-else
                            :content="`来自${source.publisher || '机构'}官网或专栏的公开资料，未逐条核对原文，请以官方原文为准`"
                            placement="top"
                          >
                            <el-tag size="small" type="info" effect="plain">机构资料</el-tag>
                          </el-tooltip>
                        </div>
                        <div class="source-meta">
                          {{ source.publisher }}
                          <template v-if="source.year"> · {{ source.year }}</template>
                          <template v-if="source.kind_label"> · {{ source.kind_label }}</template>
                          <a v-if="source.url" :href="source.url" target="_blank" rel="noopener noreferrer">官网</a>
                        </div>
                      </div>
                    </li>
                  </ol>
                  <p class="sources-note">
                    「已核对」= 已核对到具体标准或文件名称；「机构资料」= 仅引用机构官网/专栏的公开资料，未逐条核对原文，请以官方原文为准。
                  </p>
                </div>

                <div v-if="isKitchenGrounded(message)" class="kitchen-standards">
                  <div class="kitchen-standards-head">
                    <strong>📚 来源标准</strong>
                    <span>库存 / 临期 / 天气 / 健康画像实时联动</span>
                  </div>
                  <div class="kitchen-standards-chips">
                    <span v-for="standard in KITCHEN_STANDARDS" :key="standard.code" class="kitchen-standard">
                      <b>{{ standard.code }}</b>
                      <em>{{ standard.name }}</em>
                    </span>
                  </div>
                  <p class="kitchen-standards-note">
                    库存与临期结论来自你的实时家庭食材数据；以上标准用于营养与食品安全判断参考，不替代专业医疗意见。
                  </p>
                </div>

                <div v-if="isKitchenGrounded(message)" class="answer-plan-cta">
                  <div class="answer-plan-cta-copy">
                    <strong>要不要直接把这一餐排进今日计划？</strong>
                    <span>按当前库存、临期、天气和健康画像，生成完整三餐与购物清单。</span>
                  </div>
                  <button type="button" class="answer-plan-btn" @click="requestOneClickPlan">
                    ✨ 去食谱规划
                  </button>
                </div>

                <div v-if="relatedOf(message).length" class="related-block">
                  <span class="related-label">还可以问：</span>
                  <button
                    v-for="item in relatedOf(message)"
                    :key="item.slug"
                    type="button"
                    class="related-chip"
                    @click="send(item.title)"
                  >
                    {{ item.title }}
                  </button>
                </div>
              </template>

              <div v-if="message.payload?.ai_error && !isAiDegraded(message)" class="ai-error">
                <span>{{ messageAiError(message) }}</span>
                <button type="button" :disabled="sending" @click="retryAssistant(message)">重新生成</button>
              </div>

              <div v-if="message.payload?.coverage === 'general'" class="general-tips">
                <p>可以补充品牌、配料或具体场景再问一次，答案会更贴近你的问题。</p>
                <p>想查看带来源的结论，可以试试「隔夜菜能不能吃」「阿斯巴甜」这类知识库已收录的问题。</p>
              </div>

              <div class="answer-tools">
                <button
                  type="button"
                  class="speak-btn"
                  :class="{ speaking: speakingId === message.id }"
                  :disabled="!speechOutputSupported"
                  :title="speechOutputSupported ? '朗读这条回答' : '当前环境不支持语音播报'"
                  :aria-label="
                    speechOutputSupported
                      ? speakingId === message.id
                        ? '停止语音播报'
                        : '语音播报'
                      : '当前环境不支持语音播报'
                  "
                  @click="toggleSpeak(message)"
                >
                  {{ speakingId === message.id ? '⏹ 停止播报' : '🔊 语音播报' }}
                </button>
              </div>

              <div class="answer-foot">
                <template v-if="message.payload?.coverage === 'general'">
                  以上内容由 AI 结合通用知识生成，仅供参考；具体产品请以包装标签与官方资料为准
                </template>
                <template v-else>
                  仅基于本站收录资料整理，不构成医疗或食品安全结论
                  <template v-if="message.payload?.ai?.dropped_sentences">
                    · 已剔除 {{ message.payload.ai.dropped_sentences }} 句无依据内容
                  </template>
                </template>
              </div>
            </div>
          </template>

          <div v-if="sending" class="thinking">
            <span class="dot" /><span class="dot" /><span class="dot" />
            正在检索知识库…
          </div>
        </div>

        <div v-if="errorMessage" class="chat-error" role="alert">
          <el-icon><WarningFilled /></el-icon>
          <span>{{ errorMessage }}</span>
          <el-button text size="small" :disabled="sending" @click="send()">重试</el-button>
          <el-button text size="small" :disabled="sending" @click="useLocalRuleFallback">
            使用本地规则做法
          </el-button>
        </div>

        <div class="quick-prompts" :class="{ 'is-scene': embedded }" aria-label="动态场景快捷提问">
          <span class="quick-prompts-label">{{ embedded ? '场景直达' : '快捷提问' }}</span>
          <button
            v-for="item in activeQuickPrompts"
            :key="item.label"
            type="button"
            class="quick-chip"
            :disabled="embedded && sending"
            :title="embedded ? `直接提问：${item.label}` : `填入提示词：${item.prompt}`"
            @click="embedded ? send(item.prompt) : fillQuickPrompt(item.prompt)"
          >
            <span v-if="item.icon" class="quick-chip-icon" aria-hidden="true">{{ item.icon }}</span>
            {{ item.label }}
          </button>
        </div>

        <div class="composer" :class="{ 'composer-large': !hasMessages && !embedded }">
          <el-input
            ref="inputRef"
            v-model="question"
            type="textarea"
            :autosize="embedded ? { minRows: 1, maxRows: 4 } : hasMessages ? { minRows: 1, maxRows: 4 } : { minRows: 2, maxRows: 5 }"
            resize="none"
            maxlength="200"
            show-word-limit
            :placeholder="composerPlaceholder"
            @keydown="onKeydown"
          />
          <el-tooltip
            :content="speechSupported ? (listening ? '停止语音输入' : '语音提问') : '当前浏览器不支持语音识别'"
            placement="top"
          >
            <el-button
              class="voice-button"
              :class="{ listening }"
              circle
              :disabled="sending || !speechSupported"
              aria-label="语音输入"
              @click="toggleVoice"
            >
              <el-icon><Microphone /></el-icon>
            </el-button>
          </el-tooltip>
          <el-button class="send-btn" type="primary" :loading="sending" :disabled="!question.trim()" @click="send()">
            提问
          </el-button>
        </div>
        <div class="composer-tip">
          <span v-if="listening" class="voice-status"><i class="voice-dot" />正在听，请说话…</span>
          <span v-else-if="embedded">已同步库存 / 健康画像 / 天气 · 回答仅作食安参考</span>
          <span v-else>Enter 发送，Shift + Enter 换行 · 当前对话{{ currentSession ? '已保存' : '尚未保存' }}</span>
        </div>
      </section>
    </div>

    <el-drawer v-model="historyOpen" title="历史对话" direction="rtl" size="min(86vw, 360px)">
      <div class="drawer-actions">
        <el-button type="primary" plain @click="newChat">开始新对话</el-button>
        <el-button type="danger" plain :disabled="!sessions.length" @click="clearHistory">清空历史</el-button>
      </div>
      <div v-if="!sessions.length" class="panel-empty">还没有对话</div>
      <ul v-else class="session-list drawer">
        <li
          v-for="item in sessions"
          :key="item.id"
          :class="{ active: item.id === sessionId }"
          @click="openSession(item.id)"
        >
          <div class="session-title">{{ item.title }}</div>
          <div class="session-meta">
            <span>{{ item.message_count ?? 0 }} 条</span>
            <span class="session-time">{{ formatTime(item.updated_at) }}</span>
            <el-icon class="session-del" @click.stop="removeSession(item.id)"><Delete /></el-icon>
          </div>
        </li>
      </ul>
    </el-drawer>

    <RecipeDetailDrawer
      :model-value="recipeDrawerOpen"
      :title="activeRecipeMessage?.payload?.recipe_title || '详细做法'"
      :summary="activeRecipeMessage?.payload?.recipe_summary || null"
      :sections="activeRecipeMessage?.payload?.sections || []"
      :versions="activeRecipeMessage?.payload?.recipe_versions || null"
      :default-version="activeRecipeVersion"
      :saved="activeRecipeMessage ? savedRecipeIds.has(activeRecipeMessage.id) : false"
      :saving="activeRecipeMessage ? savingRecipe === activeRecipeMessage.id : false"
      :nutrition="activeRecipeMessage ? (activeRecipeMessage.payload?.recipe_data as any)?.nutrition : null"
      :ingredients="activeRecipeMessage ? recipeIngredientsForConsume(activeRecipeMessage) : []"
      :missing="activeRecipeMissing"
      :consuming="consumingRecipe"
      @update:model-value="recipeDrawerOpen = $event"
      @save="saveActiveRecipe"
      @consume="consumeActiveRecipe"
      @add-to-shopping="addMissingToShopping"
    />
  </div>
</template>

<style scoped>
.assistant-page {
  display: grid;
  gap: 16px;
  background: #f3f8f5;
}

.assistant-page.is-embedded {
  display: flex;
  flex-direction: column;
  gap: 0;
  height: 100%;
  min-height: 0;
  background: transparent;
}

.embedded-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex: 0 0 auto;
  padding: 11px 14px;
  border-bottom: 1px solid rgba(134, 170, 151, 0.2);
  background: rgba(255, 255, 255, 0.58);
}

.embedded-title {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.embedded-avatar {
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 50%;
  font-size: 20px;
  background: #e1f5eb;
  box-shadow: inset 0 -2px 0 rgba(61, 145, 117, 0.12);
}

.embedded-title > div {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.embedded-title strong {
  font-size: 14px;
  color: #1d3e32;
}

.embedded-title small {
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  color: #7d9588;
}

.embedded-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}

.embedded-actions button {
  padding: 6px 9px;
  border: 1px solid rgba(134, 170, 151, 0.28);
  border-radius: 999px;
  color: #3e6857;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  background: rgba(255, 255, 255, 0.8);
  transition: background 0.18s ease, border-color 0.18s ease;
}

.embedded-actions button:hover {
  background: #f0fbf5;
  border-color: rgba(70, 150, 120, 0.4);
}

.is-embedded .assistant-body {
  display: flex;
  flex: 1;
  min-height: 0;
  gap: 0;
}

.is-embedded .assistant-body > .chat.card {
  flex: 1;
  width: 100%;
  min-height: 0;
  height: 100%;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.is-embedded .chat {
  min-height: 0;
}

.is-embedded .knowledge-source {
  margin: 10px 14px 0;
}

.is-embedded .chat-list {
  min-height: 0;
  max-height: none;
  flex: 1;
  padding: 12px 14px 16px;
}

.is-embedded .welcome {
  max-width: 100%;
}

.is-embedded .welcome h2 {
  font-size: 18px;
}

.is-embedded .suggestion-grid {
  grid-template-columns: 1fr;
}

@media (max-width: 767px) {
  .embedded-head {
    padding: 10px 12px;
  }

  .embedded-title small {
    display: none;
  }
}

.assistant-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px;
  background: linear-gradient(120deg, var(--brand-50), #ffffff 60%);
}

.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--brand-700);
  background: var(--card);
  border: 1px solid #cfe7e1;
  border-radius: 999px;
  padding: 3px 10px;
  margin-bottom: 8px;
}

.hero-main h1 {
  font-size: 22px;
  margin: 0 0 6px;
  color: var(--text-1);
}

.hero-main p {
  margin: 0;
  font-size: 13.5px;
  line-height: 1.75;
  color: var(--text-2);
  max-width: 720px;
}

.hero-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  flex-wrap: wrap;
}

.hero-stat {
  font-size: 12px;
  color: var(--muted);
}

.hero-actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.assistant-body {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  gap: 16px;
  align-items: stretch;
}

/* 全局 .card + .card 会给聊天区加 16px 上边距，导致左右两栏顶部和底部错位 */
.assistant-body > .chat.card {
  margin-top: 0;
}

.session-panel {
  position: sticky;
  top: 14px;
  align-self: stretch;
  height: 100%;
  max-height: calc(100vh - 120px);
  overflow: auto;
  padding: 14px;
  border: 1px solid #e6efe9;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 8px 24px rgba(31, 61, 50, 0.06);
  scrollbar-width: thin;
  scrollbar-color: #c7d2cc #f2f5f3;
  scrollbar-gutter: stable;
}

.session-panel::-webkit-scrollbar {
  width: 9px;
}

.session-panel::-webkit-scrollbar-track {
  border-radius: 999px;
  background: #f2f5f3;
}

.session-panel::-webkit-scrollbar-thumb {
  border: 2px solid #f2f5f3;
  border-radius: 999px;
  background: #c7d2cc;
}

.session-panel::-webkit-scrollbar-thumb:hover {
  background: #8fa198;
}

.panel-head-actions {
  display: flex;
  align-items: center;
  gap: 2px;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-2);
  padding: 2px 4px 8px;
}

.panel-empty {
  font-size: 12.5px;
  color: var(--muted);
  padding: 10px 6px;
  line-height: 1.7;
}

.session-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 4px;
}

.session-list-main li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0;
  min-width: 0;
  padding: 9px 10px;
  border-radius: 10px;
  cursor: pointer;
  border: 1px solid transparent;
}

.session-main {
  flex: 1;
  min-width: 0;
  margin-right: 16px;
}

.session-main .session-title {
  width: 100%;
  display: block;
}

.session-count {
  display: block;
  margin-top: 3px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.35;
}

.session-side {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  gap: 8px;
  white-space: nowrap;
}

.session-side .session-time {
  margin-left: 0;
}

.session-side .session-del {
  flex: 0 0 auto;
}

.session-list li {
  padding: 9px 10px;
  border-radius: 10px;
  cursor: pointer;
  border: 1px solid transparent;
}

.session-list li:hover {
  background: var(--brand-50);
}

.session-list li.active {
  background: var(--brand-50);
  border-color: #cfe7e1;
}

.session-title {
  font-size: 13px;
  color: var(--text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 4px;
  color: var(--muted);
  font-size: 11px;
}

.session-time {
  margin-left: auto;
  color: #9aaba2;
  font-variant-numeric: tabular-nums;
}

.session-del {
  margin-left: 0;
  cursor: pointer;
}

.session-del:hover {
  color: var(--danger);
}

.chat {
  display: flex;
  flex-direction: column;
  min-height: 520px;
  padding: 0;
  overflow: hidden;
  border: 1px solid #e6efe9;
  border-radius: 18px;
  background: #ffffff;
  box-shadow: 0 8px 24px rgba(31, 61, 50, 0.06);
}

.knowledge-source {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 14px 16px 0;
  padding: 8px 12px;
  border: 1px solid #e3f0e9;
  border-radius: 10px;
  background: #f5faf7;
  color: #6e8a7d;
  font-size: 11.5px;
  line-height: 1.6;
}

.knowledge-source-icon {
  font-size: 13px;
  line-height: 1;
}

.chat-list {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 16px;
  min-height: 380px;
  max-height: calc(100vh - 300px);
  padding: 18px;
  overflow-y: auto;
}

.welcome {
  margin: auto;
  text-align: center;
  max-width: 640px;
}

.welcome-icon {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  background: var(--brand-50);
  color: var(--brand-700);
  display: grid;
  place-items: center;
  font-size: 24px;
  margin: 0 auto 12px;
}

.welcome h2 {
  margin: 0 0 6px;
  font-size: 18px;
}

.welcome-tip {
  margin: 0 0 18px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
}

.suggestion-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
  text-align: left;
}

.suggestion {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border: 1px solid #e3eee8;
  border-radius: 14px;
  background: #f7fbf9;
  color: inherit;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.suggestion:hover {
  border-color: #a9d3c9;
  background: #ffffff;
  box-shadow: 0 8px 20px rgba(16, 94, 80, 0.09);
  transform: translateY(-2px);
}

.suggestion-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  border-radius: 10px;
  background: #eaf5ef;
  font-size: 15px;
}

.suggestion-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.suggestion-title {
  color: var(--text-1);
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.5;
}

.suggestion-cat {
  color: var(--muted);
  font-size: 11.5px;
}

.welcome-note {
  margin-top: 16px;
  font-size: 12px;
  color: var(--muted);
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.bubble-row {
  display: flex;
}

.bubble-row.user {
  justify-content: flex-end;
}

.bubble {
  max-width: min(84%, 620px);
  padding: 10px 14px;
  border-radius: 14px;
  font-size: var(--chat-font-size, 14px);
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}

.user-bubble {
  background: var(--brand-700);
  color: #fff;
  border-bottom-right-radius: 4px;
}

.answer {
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px 16px;
  background: var(--card);
}

.answer-head {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.answer-avatar {
  width: 30px;
  height: 30px;
  border-radius: 10px;
  background: var(--brand-50);
  color: var(--brand-700);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.answer-head-main {
  min-width: 0;
}

.answer-title {
  font-size: 14.5px;
  font-weight: 700;
  color: var(--text-1);
}

.answer-tags {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 5px;
  flex-wrap: wrap;
}

.answer-mode {
  font-size: 11.5px;
  color: var(--muted);
}

.mode-note {
  margin-top: 10px;
  font-size: 12px;
  color: #8a6d1f;
  background: #fdf8ee;
  border: 1px solid #f0e2c8;
  border-radius: 8px;
  padding: 7px 10px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.recipe-option-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.recipe-option {
  text-align: left;
  border: 1px solid #dce8e1;
  border-radius: 13px;
  background: linear-gradient(180deg, #fbfdfb, #fff);
  padding: 14px;
  cursor: pointer;
  transition: border-color 0.15s, transform 0.15s, box-shadow 0.15s;
  font: inherit;
}

.recipe-option:hover:not(:disabled) {
  border-color: #7fb49d;
  transform: translateY(-1px);
  box-shadow: 0 8px 20px rgba(31, 90, 71, 0.09);
}

.recipe-option:disabled {
  opacity: 0.65;
  cursor: wait;
}

.recipe-option-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: baseline;
}

.recipe-option-head strong {
  font-size: 16px;
  color: #183c30;
}

.recipe-option-head span {
  flex: none;
  font-size: 10.5px;
  color: #5d8a77;
  background: #eef7f1;
  border-radius: 999px;
  padding: 2px 7px;
}

.recipe-option-main {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  margin-top: 9px;
}

.recipe-option-main span {
  font-size: 11px;
  color: #6b8177;
  border: 1px solid #e5eee9;
  border-radius: 999px;
  padding: 1px 7px;
}

.recipe-option-safety {
  margin: 9px 0 0;
  color: #8a5a12;
  font-size: 11.5px;
  line-height: 1.6;
}

.recipe-option-cta {
  display: inline-block;
  margin-top: 10px;
  color: #1f7a5f;
  font-size: 12px;
  font-weight: 600;
}

.sections {
  margin-top: 12px;
  display: grid;
  gap: 10px;
}

.section-label {
  display: inline-block;
  font-size: 11.5px;
  font-weight: 700;
  color: var(--brand-700);
  background: var(--brand-50);
  border-radius: 6px;
  padding: 1px 7px;
  margin-bottom: 4px;
}

.section-text {
  margin: 0;
  font-size: var(--chat-font-size, 14px);
  line-height: 1.85;
  color: var(--text-2);
  white-space: pre-wrap;
}

.ai-answer {
  margin-top: 12px;
  font-size: var(--chat-font-size, 14px);
  line-height: 1.9;
  color: #374151 !important;
}

.ai-answer p {
  margin: 0 0 10px;
  color: #374151 !important;
  opacity: 1;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.ai-answer,
.ai-answer *,
.section-text,
.unmatched-text {
  color: #374151 !important;
  opacity: 1;
}

.section-text {
  white-space: pre-wrap;
  line-height: 1.9;
}

.cite {
  color: var(--brand-700);
  font-weight: 700;
  font-size: 11px;
  padding: 0 2px;
}

.unmatched-text {
  margin: 12px 0 0;
  font-size: 14px;
  line-height: 1.8;
  color: var(--text-2);
}

.evidence-block {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--surface-2);
  border: 1px solid var(--border);
}

.recipe-save-action {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin: 12px 0 4px;
}

.pantry-dishes {
  display: grid;
  gap: 10px;
  margin: 10px 0;
}

.pantry-dish {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px;
  background: var(--card);
}

.pantry-favorite {
  border: 1px solid #f0dca8;
  background: #fffaf0;
  color: #a97812;
  border-radius: 999px;
  padding: 3px 7px;
  font-size: 10.5px;
  cursor: pointer;
  white-space: nowrap;
}

.pantry-favorite:disabled {
  opacity: 0.6;
  cursor: wait;
}

.pantry-dish-head {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: flex-start;
}

.pantry-dish-head strong {
  font-size: 14px;
  margin-left: 6px;
}

.pantry-meal-type {
  font-size: 10.5px;
  color: var(--brand-700);
  background: var(--brand-50);
  border-radius: 999px;
  padding: 2px 7px;
}

.pantry-dish-tags {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}

.pantry-ingredient-groups {
  display: grid;
  gap: 4px;
  margin: 8px 0;
}

.pantry-ingredient-group {
  display: flex;
  align-items: flex-start;
  gap: 5px;
}

.pantry-ingredient-label {
  flex: none;
  font-size: 10px;
  color: #7b9188;
  background: #f2f7f4;
  border-radius: 5px;
  padding: 2px 5px;
  line-height: 1.65;
}

.pantry-chip.auxiliary {
  color: #7d8e84;
  background: #fafcfb;
}

.pantry-ingredients {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 8px 0;
}

.pantry-chip {
  font-size: 11.5px;
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 2px 8px;
  color: var(--text-2);
}

.pantry-chip em {
  font-style: normal;
  color: var(--warn);
  margin-left: 3px;
}

.pantry-missing-block {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fdf8ef;
  border: 1px solid #f0dfc4;
}

.pantry-missing-title {
  font-size: 11.5px;
  font-weight: 600;
  color: #9a5a0a;
  margin-bottom: 5px;
}

.pantry-missing-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.pantry-missing-chip {
  font-size: 11px;
  color: #8a5a12;
  background: #fff;
  border: 1px solid #efdcc0;
  border-radius: 999px;
  padding: 1px 7px;
}

.pantry-ready-block {
  margin-top: 8px;
}

.pantry-ready {
  margin: 0;
  font-size: 11px;
  color: #2f7a56;
}

.pantry-staple-check {
  margin: 5px 0 0;
  color: #8a6324;
  font-size: 11px;
  line-height: 1.65;
}

.pantry-buy-btn {
  margin-top: 6px;
  padding: 2px 8px;
  border: 1px solid #d8c49c;
  border-radius: 999px;
  color: #8a5a12;
  background: #fffdf8;
  font-size: 10.5px;
  cursor: pointer;
}

.pantry-buy-btn.inline {
  margin: 0 0 0 4px;
  padding: 1px 6px;
}

.pantry-buy-btn:hover {
  border-color: #b98d3d;
  background: #fff7e6;
}

.pantry-missing {
  margin: 4px 0;
  font-size: 11.5px;
  color: #a05c0a;
  line-height: 1.7;
}

.pantry-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.pantry-steps {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.8;
  color: var(--text-2);
}

.pantry-shopping {
  margin: 8px 0 0;
  padding: 7px 9px;
  border: 1px dashed #e4dccb;
  border-radius: 8px;
  font-size: 11px;
  color: var(--muted);
  line-height: 1.7;
}

.pantry-shopping p {
  margin: 0;
}

.inventory-answer {
  margin-top: 10px;
}

.inventory-action {
  margin: 12px 0 4px;
}

.ingredient-photo-action {
  margin: 12px 0 4px;
}

.sources {
  margin-top: 14px;
  border-top: 1px dashed var(--border);
  padding-top: 12px;
}

.general-warning {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: 8px;
  background: var(--warn-bg);
  border: 1px solid #f0dcb8;
  color: #8a5a12;
  font-size: 12.5px;
  display: flex;
  gap: 6px;
  align-items: flex-start;
  line-height: 1.7;
}

.general-tips {
  margin-top: 10px;
  padding-left: 2px;
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.9;
}

.general-tips p {
  margin: 0;
}

.ai-error {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
  padding: 7px 9px;
  border-radius: 8px;
  background: #fff6f4;
  border: 1px solid #f1d5cf;
  font-size: 11.5px;
  color: #8b2f26;
}

.ai-error button,
.recipe-degraded button {
  border: 0;
  padding: 0;
  background: transparent;
  color: #2f6f57;
  font-size: 11.5px;
  cursor: pointer;
  text-decoration: underline;
}

.recipe-degraded {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
  padding: 6px 9px;
  border-radius: 8px;
  background: #f5f8f6;
  border: 1px dashed #dbe5df;
  color: #63776d;
  font-size: 11px;
}

.recipe-degraded button:disabled,
.ai-error button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.speak-btn:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.sources-verified {
  margin-left: 6px;
  font-size: 11px;
  color: var(--brand-700);
  font-weight: 500;
}

.sources-note {
  margin: 8px 0 0;
  font-size: 11px;
  color: var(--muted);
  line-height: 1.7;
}

.kitchen-standards {
  margin-top: 14px;
  padding: 12px 13px;
  border: 1px solid rgba(255, 255, 255, 0.78);
  border-radius: 15px;
  background: linear-gradient(145deg, rgba(255, 252, 244, 0.86), rgba(236, 250, 243, 0.8));
  box-shadow: 0 8px 20px rgba(48, 94, 72, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.75);
}

.kitchen-standards-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 5px 10px;
  margin-bottom: 9px;
}

.kitchen-standards-head strong {
  color: #345a47;
  font-size: 12.5px;
}

.kitchen-standards-head span {
  color: #7e9788;
  font-size: 10.5px;
}

.kitchen-standards-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.kitchen-standard {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  padding: 5px 8px;
  border: 1px solid rgba(255, 255, 255, 0.7);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.48);
}

.kitchen-standard b {
  color: #245943;
  font-size: 10.5px;
  white-space: nowrap;
}

.kitchen-standard em {
  color: #6e8879;
  font-size: 10px;
  font-style: normal;
  line-height: 1.45;
}

.kitchen-standards-note {
  margin: 9px 0 0;
  color: #7c9184;
  font-size: 10.5px;
  line-height: 1.65;
}

.answer-plan-cta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 12px;
  padding: 12px 13px;
  border: 1px solid rgba(255, 255, 255, 0.78);
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0, rgba(255, 233, 190, 0.55), transparent 46%),
    linear-gradient(145deg, rgba(240, 252, 245, 0.92), rgba(222, 246, 232, 0.86));
  box-shadow: 0 8px 20px rgba(48, 94, 72, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.76);
}

.answer-plan-cta-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.answer-plan-cta-copy strong {
  color: #254b3b;
  font-size: 12.5px;
}

.answer-plan-cta-copy span {
  color: #6f8879;
  font-size: 10.5px;
  line-height: 1.55;
}

.answer-plan-btn {
  flex: 0 0 auto;
  padding: 8px 12px;
  border: 0;
  border-radius: 999px;
  color: #113a2d;
  font: inherit;
  font-size: 11.5px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  background: linear-gradient(145deg, #ffdf9e, #f1bd68);
  box-shadow: 0 6px 16px rgba(176, 125, 47, 0.24);
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.answer-plan-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 9px 20px rgba(176, 125, 47, 0.3);
}

.sources-hint {
  font-size: 11.5px;
  color: var(--muted);
  margin-bottom: 6px;
}

.sources-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-2);
  margin-bottom: 8px;
}

.source-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 8px;
}

.source-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.source-index {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--brand-50);
  color: var(--brand-700);
  font-size: 11px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  margin-top: 2px;
}

.source-name {
  font-size: 13px;
  color: var(--text-1);
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.source-meta {
  font-size: 11.5px;
  color: var(--muted);
  margin-top: 2px;
}

.source-meta a {
  color: var(--brand-700);
  margin-left: 4px;
}

.related-block {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.related-label {
  font-size: 12px;
  color: var(--muted);
}

.related-chip {
  border: 1px solid var(--border);
  background: var(--surface-2);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 12px;
  color: var(--text-2);
  cursor: pointer;
}

.related-chip:hover {
  border-color: #9ed4c8;
  color: var(--brand-700);
}

.answer-foot {
  margin-top: 12px;
  font-size: 11px;
  color: var(--muted);
}

.thinking {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: var(--muted);
  padding-left: 4px;
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--brand-500, #0f8f7b);
  animation: blink 1s infinite ease-in-out;
}

.dot:nth-child(2) {
  animation-delay: 0.15s;
}

.dot:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes blink {
  0%,
  100% {
    opacity: 0.25;
  }
  50% {
    opacity: 1;
  }
}

.answer-tools {
  display: flex;
  justify-content: flex-start;
  margin-top: 10px;
}

.speak-btn {
  padding: 5px 10px;
  border: 1px solid #dce8e2;
  border-radius: 999px;
  background: #f8fcfa;
  color: #4b6b5d;
  font-family: inherit;
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease, color 0.16s ease;
}

.speak-btn:hover,
.speak-btn.speaking {
  border-color: #a9d3c9;
  background: #eaf5ef;
  color: #1f7a5f;
}

.chat-error {
  margin: 0 16px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--danger-bg);
  color: #8b2f26;
  font-size: 12.5px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.quick-prompts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 16px 0;
  border-top: 1px solid var(--border);
  background: var(--card);
}

.quick-prompts-label {
  color: var(--muted);
  font-size: 11px;
  margin-right: 2px;
}

.quick-chip {
  padding: 6px 12px;
  border: 1px solid #dce9e2;
  border-radius: 999px;
  background: #f4faf7;
  color: #316a59;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.2;
  cursor: pointer;
  box-shadow: 0 1px 2px rgba(31, 61, 50, 0.03);
  transition: border-color 0.16s ease, background 0.16s ease, transform 0.16s ease;
}

.quick-chip:hover {
  border-color: #a9d3c9;
  background: #eaf5ef;
  transform: translateY(-1px);
}

.quick-chip:active {
  transform: translateY(0);
}

.quick-chip:disabled {
  opacity: 0.55;
  cursor: wait;
  transform: none;
}

.composer {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  padding: 8px 16px 6px;
  background: var(--card);
}

.composer :deep(.el-textarea) {
  flex: 1;
}

.composer :deep(.el-textarea__inner) {
  padding: 10px 14px;
  border: 1px solid #dce8e2;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 3px 10px rgba(31, 61, 50, 0.05);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.composer :deep(.el-textarea__inner:hover) {
  border-color: #b7d4c7;
}

.composer :deep(.el-textarea__inner:focus) {
  border-color: #91c6b1;
  box-shadow: 0 0 0 3px rgba(15, 123, 108, 0.1);
}

/* 刚开始还没有对话时，输入框更大、更醒目，方便直接开始提问 */
.composer-large {
  padding: 16px 18px 10px;
  gap: 12px;
}

.composer-large :deep(.el-textarea__inner) {
  padding: 14px 16px;
  font-size: 14.5px;
  line-height: 1.7;
  border-radius: 12px;
  background: var(--surface-2);
  box-shadow: 0 0 0 1px var(--border) inset;
}

.composer-large :deep(.el-textarea__inner:hover) {
  box-shadow: 0 0 0 1px #a9d3c9 inset;
}

.composer-large :deep(.el-textarea__inner:focus) {
  background: var(--card);
  box-shadow: 0 0 0 2px rgba(15, 123, 108, 0.18) inset;
}

.composer-large :deep(.el-button) {
  height: 54px;
  padding: 0 26px;
  font-size: 15px;
  border-radius: 11px;
}

.composer :deep(.send-btn) {
  min-width: 78px;
  height: 40px;
  padding: 0 20px;
  border: 0 !important;
  border-radius: 12px !important;
  background: #0f6b52 !important;
  color: #ffffff !important;
  font-size: 13px;
  font-weight: 700;
  box-shadow: 0 6px 16px rgba(15, 107, 82, 0.2);
}

.composer :deep(.send-btn:hover) {
  background: #0b5a45 !important;
  box-shadow: 0 8px 18px rgba(15, 107, 82, 0.26);
}

.composer-large :deep(.send-btn) {
  height: 54px;
  font-size: 14px;
}

.composer :deep(.voice-button) {
  flex: 0 0 42px;
  width: 42px;
  height: 42px;
  padding: 0;
  border-radius: 50%;
  color: var(--brand-700);
}

.composer-large :deep(.voice-button) {
  height: 42px;
  width: 42px;
  padding: 0;
  border-radius: 50%;
}

.composer :deep(.voice-button.listening) {
  color: #c0392b;
  border-color: #e6a39b;
  background: #fdf1ef;
  animation: voice-pulse 1.4s ease-in-out infinite;
}

.voice-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #c0392b;
}

.voice-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #d64541;
  display: inline-block;
  animation: voice-pulse 1.1s ease-in-out infinite;
}

@keyframes voice-pulse {
  0%,
  100% {
    opacity: 1;
    box-shadow: 0 0 0 0 rgba(214, 69, 65, 0.25);
  }
  50% {
    opacity: 0.72;
    box-shadow: 0 0 0 6px rgba(214, 69, 65, 0);
  }
}

.composer-tip {
  padding: 0 16px 12px;
  font-size: 11px;
  color: var(--muted);
}

.drawer-actions {
  margin-bottom: 10px;
}

.session-list.drawer li {
  border: 1px solid var(--border);
  margin-bottom: 6px;
}

@media (max-width: 1023px) {
  .assistant-body {
    grid-template-columns: minmax(0, 1fr);
  }

  .session-panel {
    display: none;
  }

  .assistant-hero {
    flex-direction: column;
    padding: 16px;
  }

  .hero-actions {
    width: 100%;
  }

  .hero-actions .el-button {
    flex: 1;
  }

  .history-btn {
    display: inline-flex;
  }

  .chat-list {
    max-height: none;
    min-height: 320px;
    padding: 14px;
  }

  .suggestion-grid {
    grid-template-columns: 1fr;
  }

  .bubble {
    max-width: 92%;
  }

  /* 手机端：输入框吸附在底部导航上方，长对话里也能随时提问 */
  .chat {
    overflow: visible;
  }

  .quick-prompts {
    flex-wrap: nowrap;
    overflow-x: auto;
    padding: 9px 12px 0;
    scrollbar-width: none;
  }

  .quick-prompts::-webkit-scrollbar {
    display: none;
  }

  .quick-prompts-label {
    display: none;
  }

  .quick-chip {
    flex: 0 0 auto;
    font-size: 11.5px;
  }

  .composer {
    position: sticky;
    bottom: calc(var(--tabbar-h, 60px) + env(safe-area-inset-bottom) + 4px);
    z-index: 6;
    border-radius: 12px;
    box-shadow: 0 -4px 16px rgba(16, 36, 30, 0.08);
  }

  .composer-tip {
    display: none;
  }

  .composer-large {
    padding: 12px 12px 8px;
  }

  .composer-large :deep(.el-textarea__inner) {
    font-size: 14px;
    padding: 12px 14px;
  }

  .composer-large :deep(.el-button) {
    height: 48px;
    padding: 0 18px;
    font-size: 14px;
  }
}

@media (min-width: 1024px) {
  .history-btn {
    display: none;
  }
}

/* ===== 手机端专项（768px 以下）；桌面端保持原样 ===== */
@media (max-width: 767px) {
  .chat-list {
    /* 输入区已回到文档流，保留适度底部留白即可 */
    padding: 12px 12px 2.5rem;
  }

  .suggestion-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }

  .suggestion {
    width: 100%;
    padding: 12px;
  }

  .suggestion-title {
    font-size: 14px;
    line-height: 1.55;
  }

  .suggestion-cat {
    font-size: 11px;
  }

  .chat {
    overflow: visible;
  }

  /* 手机端取消悬浮，输入区正常跟在聊天列表下方 */
  .composer {
    position: static;
    bottom: auto;
    margin-top: 8px;
    flex-wrap: wrap;
    align-items: stretch;
    gap: 8px;
    padding: 8px 12px 10px;
    box-shadow: none;
  }

  .composer :deep(.el-textarea) {
    flex: 1 1 100%;
    width: 100%;
  }

  /* 手机端输入框更紧凑 */
  .composer :deep(.el-textarea__inner) {
    padding: 8px 13px;
    line-height: 1.5;
  }

  .composer :deep(.voice-button) {
    order: 2;
    flex: 0 0 42px;
    width: 42px;
    height: 40px;
  }

  .composer :deep(.send-btn) {
    order: 3;
    flex: 1 1 0;
    width: auto;
    height: 40px;
    min-width: 0;
    padding: 0 16px;
  }

  .composer-large {
    gap: 8px;
    padding: 10px 12px;
  }

  .composer-large :deep(.el-textarea__inner) {
    padding: 11px 13px;
    font-size: 14px;
  }

  .composer-large :deep(.el-button) {
    height: 40px;
    padding: 0 16px;
    font-size: 13px;
  }
}

/* ---------- 嵌入 3D 厨房：与抽屉保持奶油白 / 浅薄荷玻璃一致 ---------- */

.is-embedded .embedded-head {
  border-bottom-color: rgba(126, 162, 141, 0.16);
  background: linear-gradient(180deg, rgba(255, 252, 243, 0.82), rgba(245, 253, 248, 0.58));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.72);
}

.is-embedded .embedded-avatar {
  background: linear-gradient(145deg, #fff0d2, #ffe0b1);
  box-shadow: 0 4px 12px rgba(150, 108, 48, 0.16), inset 0 -2px 0 rgba(181, 126, 53, 0.12);
}

.is-embedded .embedded-actions button {
  border-color: rgba(255, 255, 255, 0.78);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.94), rgba(232, 248, 240, 0.9));
  box-shadow: 0 3px 10px rgba(48, 94, 72, 0.07);
}

.is-embedded .answer {
  border-color: rgba(255, 255, 255, 0.78);
  background: linear-gradient(150deg, rgba(255, 253, 246, 0.84), rgba(240, 251, 244, 0.78));
  box-shadow: 0 8px 22px rgba(48, 94, 72, 0.07), inset 0 1px 0 rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(10px);
}

.is-embedded .composer {
  border-top: 1px solid rgba(126, 162, 141, 0.16);
  background: linear-gradient(180deg, rgba(255, 252, 245, 0.72), rgba(244, 252, 247, 0.82));
  backdrop-filter: blur(12px);
}

.is-embedded .quick-prompts {
  border-top-color: rgba(126, 162, 141, 0.14);
  background: rgba(255, 252, 245, 0.56);
}

.is-embedded .quick-chip {
  border-color: rgba(255, 255, 255, 0.78);
  background: linear-gradient(145deg, rgba(255, 253, 246, 0.9), rgba(233, 249, 240, 0.84));
}

/* 头像 / 在线状态 */
.is-embedded .embedded-online {
  position: absolute;
  right: -1px;
  bottom: 1px;
  width: 10px;
  height: 10px;
  border: 2px solid #fffaf0;
  border-radius: 50%;
  background: #4cae87;
  box-shadow: 0 0 0 2px rgba(76, 174, 135, 0.12);
}

.is-embedded .embedded-avatar {
  position: relative;
  border: 1px solid rgba(255, 255, 255, 0.8);
}

.embedded-title-copy {
  min-width: 0;
}

.embedded-title-copy strong {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  letter-spacing: 0.01em;
}

.is-embedded .embedded-status {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 100%;
  color: #708778 !important;
  font-size: 10.5px !important;
  letter-spacing: 0.01em;
}

.embedded-status > span {
  color: rgba(112, 135, 120, 0.5);
}

.embedded-status-dot {
  width: 5px;
  height: 5px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #49b089;
  box-shadow: 0 0 0 3px rgba(73, 176, 137, 0.12);
}

/* 空状态：主动问候，而不是静态题库 */
.is-embedded .welcome.chef-welcome {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 100%;
  margin: 0;
  padding-top: 3px;
  text-align: left;
}

.chef-greeting {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.chef-greeting-avatar {
  position: relative;
  width: 44px;
  height: 44px;
  flex: 0 0 44px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.86);
  border-radius: 16px;
  font-size: 23px;
  background: linear-gradient(145deg, #fff2d9, #d9f5e6);
  box-shadow: 0 6px 16px rgba(112, 88, 47, 0.1), inset 0 -2px 0 rgba(181, 135, 73, 0.1);
}

.chef-greeting-avatar i {
  position: absolute;
  right: 1px;
  bottom: 2px;
  width: 9px;
  height: 9px;
  border: 2px solid #fffaf0;
  border-radius: 50%;
  background: #4cae87;
}

.chef-greeting-bubble {
  position: relative;
  flex: 1;
  min-width: 0;
  padding: 12px 13px 11px;
  border: 1px solid rgba(255, 255, 255, 0.86);
  border-radius: 5px 18px 18px 18px;
  background:
    radial-gradient(circle at 100% 0%, rgba(215, 244, 230, 0.72), transparent 46%),
    linear-gradient(150deg, rgba(255, 253, 246, 0.96), rgba(241, 252, 245, 0.9));
  box-shadow: 0 10px 24px rgba(77, 98, 76, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.chef-greeting-bubble::before {
  content: '';
  position: absolute;
  left: -6px;
  top: 10px;
  width: 10px;
  height: 10px;
  border-left: 1px solid rgba(255, 255, 255, 0.86);
  border-bottom: 1px solid rgba(255, 255, 255, 0.86);
  background: #fffcf4;
  transform: rotate(45deg);
  border-radius: 0 0 0 3px;
}

.chef-greeting-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 5px;
  color: #9b7a4b;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.chef-greeting-kicker::before {
  content: '';
  width: 12px;
  height: 1px;
  background: rgba(181, 135, 73, 0.5);
}

.chef-greeting-bubble p {
  margin: 0;
  color: #385347;
  font-size: 13px;
  line-height: 1.72;
  word-break: break-word;
}

.chef-context-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 9px;
}

.chef-context-chip {
  display: inline-flex;
  align-items: center;
  max-width: 100%;
  padding: 3px 8px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.8);
  border-radius: 999px;
  color: #587164;
  font-size: 9.5px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
  background: rgba(255, 253, 246, 0.72);
}

.chef-context-chip.is-fresh {
  color: #38775f;
  background: rgba(223, 247, 233, 0.82);
}

.chef-context-chip.is-warning {
  color: #9a642e;
  background: rgba(255, 238, 210, 0.9);
}

.chef-context-chip.is-allergy {
  color: #9a554d;
  background: rgba(255, 232, 225, 0.82);
}

.chef-context-chip.is-weather {
  color: #4d7088;
  background: rgba(229, 244, 249, 0.82);
}

.chef-welcome-note {
  margin: 0;
  padding-left: 54px;
  color: #869a8d;
  font-size: 10.5px;
  line-height: 1.6;
}

/* AI 回答：厨师头像 + 来源徽标 */
.is-embedded .answer-avatar {
  width: 32px;
  height: 32px;
  border: 1px solid rgba(255, 255, 255, 0.82);
  border-radius: 11px;
  background: linear-gradient(145deg, #fff1d7, #d9f4e5);
  box-shadow: 0 4px 12px rgba(108, 86, 47, 0.09);
}

.answer-chef {
  font-size: 17px;
  line-height: 1;
}

.answer-source-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 6px;
}

.answer-source-row span {
  display: inline-flex;
  align-items: center;
  padding: 2px 7px;
  border: 1px solid rgba(188, 156, 111, 0.18);
  border-radius: 999px;
  color: #8b7350;
  font-size: 9px;
  line-height: 1.5;
  background: rgba(255, 249, 237, 0.72);
}

/* 用户气泡：薄荷深青，和暖白回答形成清晰层级 */
.is-embedded .user-bubble {
  border: 1px solid rgba(255, 255, 255, 0.22);
  color: #f5fffa;
  background: linear-gradient(135deg, #3f9a7d 0%, #2a7461 58%, #1f5f52 100%);
  box-shadow: 0 8px 20px rgba(30, 91, 75, 0.18);
}

/* 场景胶囊：最多 4 个，自动换行不横向裁切 */
.is-embedded .quick-prompts {
  padding: 8px 12px 2px;
  gap: 6px;
}

.is-embedded .quick-prompts-label {
  display: none;
}

.is-embedded .quick-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 1 1 calc(50% - 6px);
  justify-content: flex-start;
  padding: 6px 9px;
  overflow: hidden;
  color: #3f6554;
  font-size: 11px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.quick-chip-icon {
  flex: 0 0 auto;
  font-size: 12px;
  line-height: 1;
}

.is-embedded .composer {
  padding: 8px 12px 4px;
}

.is-embedded .composer-tip {
  padding: 0 13px 8px;
  color: #8b9c91;
  font-size: 9.5px;
}

@media (max-width: 767px) {
  .answer-plan-cta {
    flex-direction: column;
    align-items: stretch;
  }

  .answer-plan-btn {
    width: 100%;
  }
}

/* =========================================================
   C 端 AI 厨师 · 暖杏对话 + 靛蓝 AI 标识
   ========================================================= */
.assistant-page {
  background: transparent;
}

.embedded-head {
  border-bottom-color: rgba(255, 138, 91, 0.16);
  background: rgba(255, 251, 246, 0.66);
}

.embedded-avatar {
  background: linear-gradient(145deg, #ffe3d2, #e8e8ff);
  box-shadow: inset 0 -2px 0 rgba(169, 54, 24, 0.08);
}

.embedded-title strong {
  color: #2b1d16;
}

.embedded-title small {
  color: #9a8175;
}

.embedded-actions button {
  border-color: rgba(255, 138, 91, 0.24);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.82);
}

.embedded-actions button:hover {
  border-color: rgba(255, 122, 69, 0.44);
  color: #a93618;
  background: #fff0e6;
}

.chat {
  border-color: rgba(255, 138, 91, 0.2);
  background: rgba(255, 253, 249, 0.8);
  box-shadow: 0 8px 24px rgba(150, 70, 35, 0.06);
}

.knowledge-source {
  border-color: rgba(255, 138, 91, 0.18);
  color: #8a7062;
  background: #fff8f2;
}

.welcome-icon {
  color: #4f46e5;
  background: #eef0ff;
}

.suggestion {
  border-color: rgba(255, 138, 91, 0.2);
  background: #fff9f4;
}

.suggestion:hover {
  border-color: rgba(255, 122, 69, 0.38);
  background: #ffffff;
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.09);
}

.suggestion-icon {
  background: #fff0e6;
}

.suggestion-title {
  color: #3e2a20;
}

.user-bubble {
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  color: #ffffff;
}

.answer {
  border-color: rgba(255, 138, 91, 0.2);
  background: rgba(255, 253, 249, 0.9);
}

.answer-avatar {
  color: #4f46e5;
  background: #eef0ff;
}

.answer-title {
  color: #2b1d16;
}

.mode-note {
  color: #a16207;
  border-color: rgba(245, 158, 11, 0.24);
  background: #fff8e9;
}

.recipe-option {
  border-color: rgba(255, 138, 91, 0.22);
  background: linear-gradient(180deg, #fffdf9, #fff7f1);
}

.recipe-option:hover:not(:disabled) {
  border-color: rgba(255, 122, 69, 0.42);
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.1);
}

.recipe-option-head strong {
  color: #2b1d16;
}

.recipe-option-head span {
  color: #b8451f;
  background: #fff0e6;
}

.recipe-option-main span {
  border-color: rgba(255, 138, 91, 0.18);
  color: #8a7062;
}

.recipe-option-safety {
  color: #a16207;
}

.recipe-option-cta {
  color: #b8451f;
}

.section-label {
  color: #4f46e5;
  background: #eef0ff;
}

.answer-plan-cta {
  border-color: rgba(255, 138, 91, 0.2);
  background:
    radial-gradient(circle at 100% 0, rgba(255, 225, 200, 0.55), transparent 46%),
    linear-gradient(145deg, rgba(255, 251, 246, 0.94), rgba(255, 242, 232, 0.9));
  box-shadow: 0 8px 20px rgba(150, 70, 35, 0.08);
}

.answer-plan-cta-copy strong {
  color: #3e2a20;
}

.answer-plan-cta-copy span {
  color: #8a7062;
}

.answer-plan-btn {
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.24);
}

.answer-plan-btn:hover {
  box-shadow: 0 9px 20px rgba(242, 84, 45, 0.3);
}

.source-index {
  color: #4f46e5;
  background: #eef0ff;
}

.source-meta a {
  color: #b8451f;
}

.related-chip {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: #fff8f2;
}

.related-chip:hover {
  border-color: rgba(255, 122, 69, 0.44);
  color: #a93618;
}

.speak-btn {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: #fff8f2;
}

.speak-btn:hover,
.speak-btn.speaking {
  border-color: rgba(255, 122, 69, 0.44);
  color: #a93618;
  background: #fff0e6;
}

.quick-prompts {
  border-top-color: rgba(255, 138, 91, 0.16);
  background: rgba(255, 251, 246, 0.72);
}

.quick-chip {
  border-color: rgba(255, 138, 91, 0.22);
  color: #6b4f42;
  background: #fff8f2;
}

.quick-chip:hover {
  border-color: rgba(255, 122, 69, 0.44);
  background: #fff0e6;
}

.composer {
  background: rgba(255, 251, 246, 0.72);
}

.composer :deep(.el-textarea__inner) {
  border-color: rgba(255, 138, 91, 0.24);
  background: #fffdf9;
  box-shadow: 0 3px 10px rgba(150, 70, 35, 0.05);
}

.composer :deep(.el-textarea__inner:hover) {
  border-color: rgba(255, 122, 69, 0.4);
}

.composer :deep(.el-textarea__inner:focus) {
  border-color: #f97316;
  box-shadow: 0 0 0 3px rgba(255, 122, 69, 0.14);
}

.composer-large :deep(.el-textarea__inner) {
  background: #fffaf4;
  box-shadow: 0 0 0 1px rgba(255, 138, 91, 0.22) inset;
}

.composer-large :deep(.el-textarea__inner:hover) {
  box-shadow: 0 0 0 1px rgba(255, 122, 69, 0.4) inset;
}

.composer-large :deep(.el-textarea__inner:focus) {
  background: #fffdf9;
  box-shadow: 0 0 0 2px rgba(255, 122, 69, 0.24) inset;
}

.composer :deep(.send-btn) {
  background: linear-gradient(135deg, #ff7a45, #f2542d) !important;
  color: #ffffff !important;
  box-shadow: 0 6px 16px rgba(242, 84, 45, 0.22);
}

.composer :deep(.send-btn:hover) {
  background: linear-gradient(135deg, #ff8b5b, #e84820) !important;
  box-shadow: 0 8px 18px rgba(242, 84, 45, 0.28);
}

.composer :deep(.voice-button) {
  color: #b8451f;
}

.composer-tip,
.is-embedded .composer-tip {
  color: #9a8175;
}

/* 嵌入 3D 厨房时的高特异性覆盖：与抽屉奶油玻璃保持一致 */
.is-embedded .embedded-head {
  border-bottom-color: rgba(255, 138, 91, 0.16) !important;
  background: linear-gradient(180deg, rgba(255, 251, 246, 0.86), rgba(255, 243, 233, 0.68)) !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.72);
}

.is-embedded .embedded-avatar {
  border-color: rgba(255, 138, 91, 0.2);
  background: linear-gradient(145deg, #ffe3d2, #e8e8ff);
  box-shadow: 0 4px 12px rgba(150, 70, 35, 0.12), inset 0 -2px 0 rgba(169, 54, 24, 0.08);
}

.is-embedded .embedded-title strong,
.is-embedded .embedded-title-copy strong {
  color: #2b1d16;
}

.is-embedded .embedded-title small {
  color: #9a8175;
}

.is-embedded .embedded-actions button {
  border-color: rgba(255, 138, 91, 0.22) !important;
  color: #6b4f42 !important;
  background: rgba(255, 255, 255, 0.84) !important;
  box-shadow: 0 3px 10px rgba(150, 70, 35, 0.06);
}

.is-embedded .embedded-actions button:hover {
  border-color: rgba(255, 122, 69, 0.44) !important;
  color: #a93618 !important;
  background: #fff0e6 !important;
}

.is-embedded .embedded-status {
  color: #9a8175 !important;
}

.embedded-status > span {
  color: rgba(154, 129, 117, 0.7);
}

.embedded-status-dot,
.embedded-online {
  background: #22c55e;
  box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.1);
}

.is-embedded .quick-prompts,
.quick-prompts.is-scene {
  border-top-color: rgba(255, 138, 91, 0.16) !important;
  background: rgba(255, 251, 246, 0.72);
}

.is-embedded .quick-chip,
.quick-prompts.is-scene .quick-chip {
  border-color: rgba(255, 138, 91, 0.22) !important;
  color: #6b4f42 !important;
  background: #fff8f2 !important;
}

.is-embedded .quick-chip:hover,
.quick-prompts.is-scene .quick-chip:hover {
  border-color: rgba(255, 122, 69, 0.44) !important;
  color: #a93618 !important;
  background: #fff0e6 !important;
}

.quick-chip-icon {
  color: #d9774a;
}

.is-embedded .composer {
  border-top-color: rgba(255, 138, 91, 0.16) !important;
  background: rgba(255, 251, 246, 0.76) !important;
}

.chef-greeting-avatar {
  border-color: rgba(255, 138, 91, 0.2);
  background: linear-gradient(145deg, #ffe5d4, #e8e8ff);
  box-shadow: 0 6px 16px rgba(150, 70, 35, 0.1), inset 0 -2px 0 rgba(169, 54, 24, 0.08);
}

.chef-greeting-avatar i {
  border-color: #fffaf0;
  background: #22c55e;
}

.chef-greeting-bubble {
  border-color: rgba(255, 138, 91, 0.2);
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 218, 195, 0.62), transparent 46%),
    linear-gradient(150deg, rgba(255, 253, 249, 0.96), rgba(255, 242, 232, 0.9));
  box-shadow: 0 10px 24px rgba(150, 70, 35, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.chef-greeting-bubble::before {
  border-color: rgba(255, 138, 91, 0.2);
  background: #fffaf4;
}

.chef-greeting-bubble p {
  color: #5c4337;
}

.chef-greeting-kicker {
  color: #b8451f;
}

.chef-greeting-kicker::before {
  background: rgba(217, 119, 74, 0.5);
}

.chef-context-chip {
  border-color: rgba(255, 138, 91, 0.18);
  color: #7a5a49;
  background: rgba(255, 255, 255, 0.7);
}

.chef-context-chip.is-fresh {
  border-color: rgba(34, 197, 94, 0.2);
  color: #15803d;
  background: #eafaf0;
}

.chef-context-chip.is-warning {
  border-color: rgba(245, 158, 11, 0.22);
  color: #a16207;
  background: #fff7e6;
}

.chef-context-chip.is-allergy {
  border-color: rgba(239, 68, 68, 0.2);
  color: #b91c1c;
  background: #fff0ee;
}

.chef-context-chip.is-weather {
  border-color: rgba(99, 102, 241, 0.2);
  color: #4338ca;
  background: #eef0ff;
}

.chef-welcome-note {
  color: #9a8175;
}
</style>
