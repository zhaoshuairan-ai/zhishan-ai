<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { dishApi, knowledgeApi, pantryApi } from '@/api'
import { ApiError } from '@/api/client'
import type { DishInfo, HealthProfile, KnowledgeEntry } from '@/api/types'
import { formatDate } from '@/utils/format'
import { useDietLog } from '@/composables/useDietLog'
import { useBreakpoint } from '@/composables/useBreakpoint'
import KnowledgeGalaxy2D from '@/components/KnowledgeGalaxy2D.vue'
import TraceChain from '@/components/TraceChain.vue'

const KnowledgeGalaxy = defineAsyncComponent(() => import('@/components/KnowledgeGalaxy.vue'))
const { isMobile } = useBreakpoint()
const showGalaxy3D = computed(() => !isMobile())

type TabKey = 'all' | 'ingredient' | 'dishes' | 'risk' | 'terms' | 'science' | 'rules'
type SourceKind = 'knowledge' | 'merged_dish'
type ViewMode = 'cards' | 'galaxy'

interface KnowledgeItem {
  type: 'knowledge'
  key: string
  title: string
  description: string
  entry: KnowledgeEntry
}

interface DishCard {
  type: 'dish'
  key: string
  title: string
  description: string
  dish?: DishInfo
  entry?: KnowledgeEntry
}

type HubItem = KnowledgeItem | DishCard

interface KnowledgeAiItem {
  id?: number
  title: string
  category: string
  category_label: string
  summary?: string
  source_name?: string
}

function knowledgeAiQuestion(item: KnowledgeAiItem): string {
  const name = item.title

  switch (item.category) {
    case 'dish':
      return `请帮我分析一下【${name}】的营养价值、热量，并结合我的健康画像看看适不适合我吃？`
    case 'ingredient':
      return `请帮我解读一下【${name}】的作用`
    case 'additive':
      return `请帮我评估一下【${name}】这个添加剂安全吗？`
    case 'nutrition':
      return `请用大白话解释【${name}】`
    case 'safety':
      return `请帮我详细科普一下关于【${name}】的食品安全知识。`
    default:
      return `请帮我解读一下【${name}】的科学含义，并结合日常饮食给我一些建议。`
  }
}

function askGlobalAi(item: KnowledgeAiItem) {
  const context = {
    context_type: 'knowledge',
    entry_id: item.id ?? null,
    title: item.title,
    name: item.title,
    category: item.category,
    category_label: item.category_label,
    summary: item.summary || '',
    source: item.source_name || '',
  }

  window.dispatchEvent(
    new CustomEvent('fsai:ask', {
      detail: {
        question: knowledgeAiQuestion(item),
        context,
      },
    }),
  )
}

interface SourceConfig {
  key: string
  label: string
  kind: SourceKind
  category?: string
}

interface RetrievalInfo {
  mode: string
  label: string
  query: string
  total_hits: number
  strategy: string
  channels: Array<{ name: string; weight: number; note: string }>
}

interface SourceState extends SourceConfig {
  page: number
  pages: number
  total: number
  items: HubItem[]
  hasMore: boolean
  retrieval?: RetrievalInfo
}

interface TabConfig {
  key: TabKey
  label: string
  fullLabel: string
  tone: KnowledgeTone
}

type KnowledgeTone =
  | 'dish'
  | 'ingredient'
  | 'additive'
  | 'nutrition'
  | 'safety'
  | 'label_rule'

const PAGE_SIZE = 12

/**
 * 后端 knowledge category 编码：
 * ingredient=常见配料，additive=食品添加剂，nutrition=营养术语，
 * safety=食品安全常识，label_rule=标签与核查规则。
 *
 * 「菜品」来自独立菜品营养库（/dishes），与知识库的「常见配料」一起
 * 组成膳食营养 Tab；所有内容都由接口返回，不再使用前端假数据。
 */
const tabSources: Record<TabKey, SourceConfig[]> = {
  // 精选总览：六个分类各取一组卡片，只展示一排，完整列表进入对应分类 Tab。
  all: [
    { key: 'all-dish', label: '常见菜品', kind: 'knowledge', category: 'dish' },
    { key: 'all-ingredient', label: '常见配料', kind: 'knowledge', category: 'ingredient' },
    { key: 'all-additive', label: '食品添加剂', kind: 'knowledge', category: 'additive' },
    { key: 'all-nutrition', label: '营养术语', kind: 'knowledge', category: 'nutrition' },
    { key: 'all-safety', label: '食品安全科普', kind: 'knowledge', category: 'safety' },
    { key: 'all-label-rule', label: '标签与核查规则', kind: 'knowledge', category: 'label_rule' },
  ],
  dishes: [
    // 只读取 knowledge 表中 category=dish 的已发布且已核验条目
    { key: 'dishes', label: '常见菜品', kind: 'knowledge', category: 'dish' },
  ],
  ingredient: [
    { key: 'ingredient', label: '常见配料', kind: 'knowledge', category: 'ingredient' },
  ],
  risk: [
    { key: 'additive', label: '食品添加剂', kind: 'knowledge', category: 'additive' },
  ],
  terms: [
    { key: 'terms', label: '营养术语', kind: 'knowledge', category: 'nutrition' },
  ],
  science: [
    { key: 'safety', label: '食品安全科普', kind: 'knowledge', category: 'safety' },
  ],
  rules: [
    { key: 'label_rule', label: '标签与核查规则', kind: 'knowledge', category: 'label_rule' },
  ],
}

const tabs: TabConfig[] = [
  { key: 'all', label: '精选总览', fullLabel: '精选总览', tone: 'dish' },
  { key: 'dishes', label: '菜品', fullLabel: '常见菜品', tone: 'dish' },
  { key: 'ingredient', label: '配料', fullLabel: '常见配料', tone: 'ingredient' },
  { key: 'risk', label: '添加剂', fullLabel: '食品添加剂', tone: 'additive' },
  { key: 'terms', label: '术语', fullLabel: '营养术语', tone: 'nutrition' },
  { key: 'science', label: '科普', fullLabel: '食品安全科普', tone: 'safety' },
  { key: 'rules', label: '规则', fullLabel: '标签与核查规则', tone: 'label_rule' },
]

/** 六类固定顺序，用于总数校验、分区排序和颜色映射。 */
const categoryOrder: Array<{ code: KnowledgeTone; label: string; short: string }> = [
  { code: 'dish', label: '菜品', short: '菜品' },
  { code: 'ingredient', label: '配料', short: '配料' },
  { code: 'additive', label: '添加剂', short: '添加剂' },
  { code: 'nutrition', label: '术语', short: '术语' },
  { code: 'safety', label: '科普', short: '科普' },
  { code: 'label_rule', label: '规则', short: '规则' },
]

const route = useRoute()
const router = useRouter()
const { addDish } = useDietLog()

const activeTab = ref<TabKey>('all')
const viewMode = ref<ViewMode>('cards')
const query = ref('')
const sections = ref<SourceState[]>([])
const loading = ref(true)
const loadingMore = ref(false)
const errorMessage = ref('')
const searchInvalid = ref(false)
/**
 * /api/knowledge 返回的分类总数才是“已发布口径”的唯一来源。
 * 顶部、Tab、星图、分区都从这份计数取值，避免再出现 92 / 55 / 12 三套数字。
 */
const categoryTotals = ref<Record<string, number>>({})

const drawerVisible = ref(false)
const detailLoading = ref(false)
const current = ref<KnowledgeEntry | null>(null)
const healthProfile = ref<HealthProfile | null>(null)
const related = ref<KnowledgeEntry[]>([])

const dishDrawerVisible = ref(false)
const dishCurrent = ref<DishInfo | null>(null)
const dishNutritionLoading = ref(false)
const dishNutritionError = ref('')

const searchPlaceholder = '搜索食物、菜品、配料或食安术语'
const normalizedQuery = computed(() => query.value.trim().toLowerCase())

const isSearchQueryValid = computed(() => {
  const keyword = normalizedQuery.value
  if (!keyword) return true

  const hasChinese = /[\u4e00-\u9fa5]/.test(keyword)
  const englishCount = (keyword.match(/[a-z]/g) || []).length

  return hasChinese || englishCount >= 2
})

const totalVisible = computed(() =>
  sections.value.reduce((sum, section) => sum + section.total, 0),
)

const activeTabLabel = computed(
  () =>
    tabs.find((tab) => tab.key === activeTab.value)?.fullLabel ||
    '精选总览',
)

/**
 * 全局“已发布”只保留一个口径：六类分类数量直接相加。
 * 这样顶部徽章、分类 Tab、分区标题三者永远能对上；
 * 后端 all 只作为分类字段缺失时的兜底，不再和分类合计混用。
 */
const totalPublished = computed(() => {
  const sum = categoryOrder.reduce(
    (total, category) => total + Number(categoryTotals.value[category.code] || 0),
    0,
  )
  if (sum > 0) return sum
  return Number(categoryTotals.value.all || 0)
})

const countBreakdown = computed(() => {
  const parts = categoryOrder.map(
    (category) => `${category.label} ${Number(categoryTotals.value[category.code] || 0)}`,
  )
  return `六类合计 ${totalPublished.value} 条：${parts.join(' · ')}`
})

/** Tab 与分区共用分类总数；all 使用六类合计，保证相加一致。 */
function tabCount(key: TabKey): number {
  if (key === 'all') return totalPublished.value
  const codes = tabSources[key]
    .map((source) => source.category)
    .filter((category): category is string => Boolean(category))
  if (!codes.length) return 0
  const counts = codes
    .map((code) => Number(categoryTotals.value[code] || 0))
    .filter((count) => Number.isFinite(count))
  return counts.reduce((sum, count) => sum + count, 0)
}

function absorbCategoryTotals(
  categories: Array<{ value: string; count: number }> | undefined,
) {
  if (!categories?.length) return
  const next = { ...categoryTotals.value }
  categories.forEach((category) => {
    if (category?.value && Number.isFinite(Number(category.count))) {
      next[category.value] = Number(category.count)
    }
  })
  categoryTotals.value = next
}

function switchView(mode: ViewMode) {
  if (viewMode.value === mode) return
  viewMode.value = mode
  if (mode === 'galaxy') void loadGalaxyPool()
}

function normalizeTone(value?: string): KnowledgeTone {
  return categoryOrder.some((category) => category.code === value)
    ? (value as KnowledgeTone)
    : 'nutrition'
}

function tabTone(key: TabKey): KnowledgeTone {
  return tabs.find((tab) => tab.key === key)?.tone || 'dish'
}

function tabFullLabel(key: TabKey): string {
  return tabs.find((tab) => tab.key === key)?.fullLabel || '精选总览'
}

function sectionTone(section: SourceState): KnowledgeTone {
  return normalizeTone(section.category)
}

function sectionTitle(section: SourceState): string {
  const configured = categoryOrder.find(
    (category) => category.code === section.category,
  )
  if (configured) {
    return section.category === 'dish' ? '常见菜品' : section.label || configured.label
  }
  return String(section.label || '知识分区').replace(/^[^\u4e00-\u9fa5A-Za-z]+/, '').trim()
}

function sectionUnit(category?: string): string {
  if (category === 'dish') return '道'
  if (category === 'ingredient') return '种'
  return '条'
}

/** 精选总览只做“每类 4 张”的速览；具体分类 Tab 才展示完整列表。 */
function sectionDisplayItems(section: SourceState): HubItem[] {
  if (activeTab.value === 'all' && !normalizedQuery.value) {
    return section.items.slice(0, 4)
  }
  return section.items
}

function sectionPublishedCount(section: SourceState): number {
  if (normalizedQuery.value) return section.total
  const fromTotal = Number(categoryTotals.value[section.category || ''] || 0)
  return fromTotal > 0 ? fromTotal : section.total
}

function sectionCountLabel(section: SourceState): string {
  if (normalizedQuery.value) return `命中 ${section.total} 条`
  return `共 ${sectionPublishedCount(section)} ${sectionUnit(section.category)}`
}

function sectionPickedCount(section: SourceState): number {
  return sectionDisplayItems(section).length
}

function tabForCategory(category?: string): TabKey {
  switch (category) {
    case 'ingredient':
      return 'ingredient'
    case 'dish':
      return 'dishes'
    case 'additive':
      return 'risk'
    case 'nutrition':
      return 'terms'
    case 'safety':
      return 'science'
    case 'label_rule':
      return 'rules'
    default:
      return 'all'
  }
}

function itemTone(item: HubItem): KnowledgeTone {
  if (item.type === 'dish') return 'dish'
  return normalizeTone(item.entry.category)
}

function itemCategoryShort(item: HubItem): string {
  const tone = itemTone(item)
  return categoryOrder.find((category) => category.code === tone)?.short || '知识'
}

function cardSourceFull(item: HubItem): string {
  const raw =
    item.type === 'dish'
      ? item.dish?.source || item.entry?.source_name || ''
      : item.entry.source_name || ''
  return raw || '平台已核验资料'
}

function cardSourceBadge(item: HubItem): string {
  const source = cardSourceFull(item)
  if (/GB\s*2760/i.test(source)) return 'GB 2760'
  if (/GB\s*28050/i.test(source)) return 'GB 28050'
  if (/GB\s*7718/i.test(source)) return 'GB 7718'
  if (/GB\s*14880/i.test(source)) return 'GB 14880'
  if (/中国食物成分表/.test(source)) return '中国食物成分表'
  const standard = source.match(/GB\s*\d{4,5}/i)?.[0]
  if (standard) return standard.replace(/\s+/g, ' ')
  if (/营养与食品卫生学|教材/.test(source)) return '营养学教材'
  if (/国际单位制/.test(source)) return '国际单位制'
  if (/中国营养学会/.test(source)) return '中国营养学会'
  if (/菜品/.test(source)) return '菜品营养库'
  if (/平台|审核|知识库/.test(source)) return '平台核验'
  return source.length > 10 ? '来源已核验' : source
}

function cardSummary(item: HubItem): string {
  if (item.type === 'dish') {
    return firstSentence(
      item.dish?.health_tip || item.entry?.summary || item.description,
      '营养数据按常见做法估算，点击 AI 营养拆解可按你的健康画像细化。',
    )
  }
  return firstSentence(
    item.entry.summary || item.description,
    '已通过来源核验，点击 AI 解读获取更通俗的饮食建议。',
  )
}

function cardScopeLabel(item: HubItem): string {
  if (item.type === 'dish') return '营养口径'
  switch (itemTone(item)) {
    case 'ingredient':
      return '适用场景'
    case 'additive':
      return '使用范围'
    case 'safety':
      return '适用场景'
    case 'label_rule':
      return '适用标签'
    default:
      return '理解要点'
  }
}

function cardScopeValue(item: HubItem): string {
  if (item.type === 'dish') return '每 100g 可食部'
  const entry = item.entry
  return (
    entry.scope ||
    entry.verification_label ||
    (entry.version ? `已核验 · v${entry.version}` : '来源已核验')
  )
}

function cardHasMacros(item: HubItem): boolean {
  return cardMacroPills(item).length > 0
}

function cardKeywords(item: HubItem): string[] {
  if (item.type === 'dish') return []
  const raw = item.entry.keywords?.length
    ? item.entry.keywords
    : item.entry.aliases || []
  const seen = new Set<string>()
  return raw
    .map((keyword) => String(keyword || '').trim())
    .filter((keyword) => {
      if (!keyword || keyword === item.title || seen.has(keyword)) return false
      seen.add(keyword)
      return true
    })
    .slice(0, 3)
}

function cardSourceType(item: HubItem): string {
  if (item.type === 'dish') return '菜品营养库'
  return String(item.entry.source_type_label || '平台核验资料')
    .replace(/（.*?）/g, '')
    .trim()
}

function cardVerification(item: HubItem): string {
  const version = item.type === 'dish' ? item.entry?.version : item.entry.version
  return version ? `已核验 · v${version}` : '来源已核验'
}

function firstSentence(value: unknown, fallback: string): string {
  const text = String(value || '')
    .replace(/\s+/g, ' ')
    .trim()
  if (!text) return fallback
  const sentence = text.match(/^.*?[。！？!?]/)?.[0] || text
  return sentence.length > 86 ? `${sentence.slice(0, 86)}…` : sentence
}

function toGalaxyItem(item: HubItem) {
  return item.type === 'dish'
    ? {
        key: item.key,
        title: item.title,
        category: 'dish',
        categoryLabel: '常见菜品',
        kind: 'dish' as const,
        entryId: item.entry?.id,
        summary: item.description || item.entry?.summary || '',
        sourceName: item.entry?.source_name || '菜品营养库',
        version: item.entry?.version || '',
        calories:
          item.dish?.calories_per_100g ?? item.entry?.calories_per_100g ?? item.entry?.calories,
        protein: item.dish?.protein_per_100g ?? item.entry?.protein_per_100g ?? item.entry?.protein,
        fat: item.dish?.fat_per_100g ?? item.entry?.fat_per_100g ?? item.entry?.fat,
        carbs: item.dish?.carbs_per_100g ?? item.entry?.carbs_per_100g ?? item.entry?.carbs,
      }
    : {
        key: item.key,
        title: item.title,
        category: item.entry.category,
        categoryLabel: item.entry.category_label,
        kind: 'knowledge' as const,
        entryId: item.entry.id,
        summary: item.entry.summary,
        sourceName: item.entry.source_name,
        version: item.entry.version,
        calories: item.entry.calories_per_100g ?? item.entry.calories,
        protein: item.entry.protein_per_100g ?? item.entry.protein,
        fat: item.entry.fat_per_100g ?? item.entry.fat,
        carbs: item.entry.carbs_per_100g ?? item.entry.carbs,
      }
}

const constellationItems = computed(() =>
  sections.value.flatMap((section) => section.items.map((item) => toGalaxyItem(item))),
)

/**
 * 星系节点池使用全量已发布知识（分页拉完，当前约 92 条），而不是只拿
 * 卡片首屏的 36 条。这样搜索命中条目不会因为没有出现在首屏而“消失”，
 * 切到任一分类 Tab 时，星系也能展示该分类的完整分支。
 * 这里只复用现有 /knowledge 接口，不改接口契约。
 */
const galaxyPool = ref<Array<(typeof constellationItems.value)[number]>>([])
const galaxyPoolReady = ref(false)
const galaxyPoolLoading = ref(false)
const activePoolItems = computed(() => {
  if (!galaxyPoolReady.value) return []
  const configs = tabSources[activeTab.value]
  if (!configs?.length) return galaxyPool.value
  const categories = configs
    .map((source) => source.category)
    .filter((category): category is string => Boolean(category))
  if (!categories.length) return galaxyPool.value
  return galaxyPool.value.filter((item) => categories.includes(item.category))
})
const galaxyItems = computed(() =>
  activePoolItems.value.length ? activePoolItems.value : constellationItems.value,
)

/** 当前 Tab 的已发布总数：顶部、星图节点数、视图切换徽章共用。 */
const publishedTotal = computed(() => {
  const count = tabCount(activeTab.value)
  if (count > 0) return count
  return galaxyPoolReady.value
    ? activePoolItems.value.length
    : totalVisible.value
})

async function loadGalaxyPool() {
  if (galaxyPoolReady.value || galaxyPoolLoading.value) return
  galaxyPoolLoading.value = true
  try {
    const entries: KnowledgeEntry[] = []
    let page = 1
    let pages = 1
    do {
      const data = await knowledgeApi.list({ page, per_page: 50 })
      entries.push(...publishedOnly(data.items))
      pages = data.pages
      page += 1
    } while (page <= pages)

    const seen = new Set<string>()
    const items = entries
      .map((entry) => toKnowledgeItem(entry))
      .map((item) => toGalaxyItem(item))
      .filter((item) => {
        if (seen.has(item.key)) return false
        seen.add(item.key)
        return true
      })

    if (items.length) {
      galaxyPool.value = items
      galaxyPoolReady.value = true
    }
  } catch {
    /* 全量预载失败时保留接口首屏节点，不阻断星系展示 */
  } finally {
    galaxyPoolLoading.value = false
  }
}

const knowledgeProfileText = computed(() => {
  const profile = healthProfile.value
  if (!profile) return '尚未同步健康画像'
  const conditions = (profile.condition_labels || []).join('、') || '无慢病约束'
  const goals = (profile.goal_labels || []).join('、') || '均衡饮食'
  const allergies = (profile.allergies || []).join('、') || '无过敏原'
  return `${conditions} · ${goals} · 过敏原：${allergies}`
})

const ragRetrieval = computed<RetrievalInfo>(() => {
  const found = sections.value.find((section) => section.retrieval)?.retrieval
  if (found) {
    return {
      ...found,
      total_hits:
        activeTab.value === 'all'
          ? totalVisible.value
          : sections.value[0]?.total ?? totalVisible.value,
    }
  }
  return {
    mode: 'hybrid',
    label: 'RAG 混合检索',
    query: query.value.trim() || '全库浏览',
    total_hits: totalVisible.value,
    strategy: '关键词精确匹配 + 别名/关键词扩展 + 来源核验重排',
    channels: [
      { name: '关键词精确', weight: 0.55, note: '标题 / 别名' },
      { name: '关键词扩展', weight: 0.25, note: '关键词 / 摘要 / 正文' },
      { name: '来源核验重排', weight: 0.2, note: '已发布 + 已核验 + 来源完整度' },
    ],
  }
})

const isEmpty = computed(
  () =>
    !loading.value &&
    !searchInvalid.value &&
    sections.value.every((section) => section.items.length === 0),
)

const hasMore = computed(() => {
  // 全库概览是“每类 4 条”的轻量速览，不触发无限加载；具体分类才继续翻页。
  if (activeTab.value === 'all' && !normalizedQuery.value) return false
  return sections.value.some((section) => section.hasMore)
})

function formatCalories(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1)
}

function dishMacros(dish: DishInfo) {
  const energy = {
    carbs: dish.carbs_per_100g * 4,
    protein: dish.protein_per_100g * 4,
    fat: dish.fat_per_100g * 9,
  }
  const total = energy.carbs + energy.protein + energy.fat || 1
  return [
    {
      key: 'carbs',
      label: '碳水',
      percent: Math.round((energy.carbs / total) * 100),
      grams: dish.carbs_per_100g,
    },
    {
      key: 'protein',
      label: '蛋白质',
      percent: Math.round((energy.protein / total) * 100),
      grams: dish.protein_per_100g,
    },
    {
      key: 'fat',
      label: '脂肪',
      percent: Math.round((energy.fat / total) * 100),
      grams: dish.fat_per_100g,
    },
  ]
}

function portionCalories(dish: DishInfo): number {
  return Math.round((dish.calories_per_100g * dish.typical_portion_g) / 100)
}

function toKnowledgeItem(entry: KnowledgeEntry): HubItem {
  // 全库概览里也把菜品统一成菜品卡片，避免同一个“菜品”出现两种样式
  if (entry.category === 'dish') {
    return {
      type: 'dish',
      key: `dish-knowledge-${entry.id}`,
      title: entry.title,
      description: entry.summary || '暂无描述',
      entry,
    }
  }

  return {
    type: 'knowledge',
    key: `knowledge-${entry.id}`,
    title: entry.title,
    description: entry.summary,
    entry,
  }
}

function normalizeDishKey(value: string): string {
  return String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[\s()（）【】\[\],，、;；:：。.\-_]/g, '')
}

function mergeDishCards(
  entries: KnowledgeEntry[],
  dishes: DishInfo[],
): DishCard[] {
  const index = new Map<string, KnowledgeEntry>()

  entries.forEach((entry) => {
    [entry.title, ...(entry.aliases || [])].forEach((name) => {
      const key = normalizeDishKey(name)
      if (key && !index.has(key)) index.set(key, entry)
    })
  })

  const usedEntries = new Set<number>()
  const cards: DishCard[] = []

  dishes.forEach((dish) => {
    const matched = [dish.dish_name, ...(dish.aliases || [])]
      .map((name) => index.get(normalizeDishKey(name)))
      .find(Boolean)

    if (matched) usedEntries.add(matched.id)

    cards.push({
      type: 'dish',
      key: `dish-${dish.slug}`,
      title: dish.dish_name,
      description: matched?.summary || dish.health_tip || '暂无描述',
      dish,
      entry: matched,
    })
  })

  // 后台手动新增、但菜品热量库尚未收录的菜品
  entries.forEach((entry) => {
    if (usedEntries.has(entry.id)) return

    cards.push({
      type: 'dish',
      key: `dish-knowledge-${entry.id}`,
      title: entry.title,
      description: entry.summary || '暂无描述',
      entry,
    })
  })

  return cards
}

interface CardNutrition {
  calories: number
  carbs: number
  protein: number
  fat: number
}

function safeNumber(value: unknown): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
}

/** 菜品与知识条目统一从 per_100g 字段取数，卡片和详情抽屉同一口径。 */
function cardNutrition(item: HubItem): CardNutrition {
  if (item.type === 'dish') {
    const dish = item.dish
    const entry = item.entry
    return {
      calories: safeNumber(
        dish?.calories_per_100g ?? entry?.calories_per_100g ?? entry?.calories,
      ),
      carbs: safeNumber(
        dish?.carbs_per_100g ?? entry?.carbs_per_100g ?? entry?.carbs,
      ),
      protein: safeNumber(
        dish?.protein_per_100g ?? entry?.protein_per_100g ?? entry?.protein,
      ),
      fat: safeNumber(
        dish?.fat_per_100g ?? entry?.fat_per_100g ?? entry?.fat,
      ),
    }
  }

  const entry = item.entry
  return {
    calories: safeNumber(entry.calories_per_100g ?? entry.calories),
    carbs: safeNumber(entry.carbs_per_100g ?? entry.carbs),
    protein: safeNumber(entry.protein_per_100g ?? entry.protein),
    fat: safeNumber(entry.fat_per_100g ?? entry.fat),
  }
}

function cardCalorieValue(item: HubItem): string {
  const nutrition = cardNutrition(item)
  return nutrition.calories > 0 ? formatCalories(nutrition.calories) : ''
}

function cardMetricIcon(item: HubItem): string {
  return cardCategoryIcon(item)
}

function cardMetricLabel(item: HubItem): string {
  return cardCategoryShort(item)
}

function cardCategoryIcon(item: HubItem): string {
  if (item.type === 'dish') return '🍲'
  switch (item.entry.category) {
    case 'ingredient':
      return '🥬'
    case 'additive':
      return '🧪'
    case 'nutrition':
      return '📊'
    case 'safety':
      return '🛡️'
    case 'label_rule':
      return '🏷️'
    case 'dish':
      return '🍲'
    default:
      return '📚'
  }
}

function cardCategoryShort(item: HubItem): string {
  if (item.type === 'dish') return '菜品'
  switch (item.entry.category) {
    case 'ingredient':
      return '配料'
    case 'additive':
      return '添加剂'
    case 'nutrition':
      return '营养术语'
    case 'safety':
      return '食安科普'
    case 'label_rule':
      return '标签规则'
    case 'dish':
      return '菜品'
    default:
      return '知识条目'
  }
}

/** 卡片最多两个营养标签；不再重复“常见菜品 / 菜品已收录”。 */
function cardTags(item: HubItem): string[] {
  const nutrition = cardNutrition(item)
  const tags: string[] = []
  if (nutrition.protein >= 20) tags.push('高蛋白')
  if (nutrition.fat > 0 && nutrition.fat <= 5) tags.push('低脂')
  if (nutrition.carbs > 0 && nutrition.carbs <= 15) tags.push('低碳')
  if (nutrition.calories > 0 && nutrition.calories <= 150) tags.push('轻卡')
  return tags.slice(0, 2)
}

function cardMacroPills(item: HubItem) {
  const nutrition = cardNutrition(item)
  return [
    { key: 'carbs', label: '碳水', value: nutrition.carbs },
    { key: 'protein', label: '蛋白', value: nutrition.protein },
    { key: 'fat', label: '脂肪', value: nutrition.fat },
  ]
    .filter((pill) => pill.value > 0)
    .map((pill) => ({
      ...pill,
      text: `${pill.value % 1 === 0 ? pill.value : pill.value.toFixed(1)}g`,
    }))
}

/** 一句核心建议：菜品优先用健康提示，知识条目用摘要首句。 */
function cardAdvice(item: HubItem): string {
  if (item.type === 'dish') {
    return firstSentence(
      item.dish?.health_tip || item.entry?.summary || item.description,
      '按常见份量估算，实际热量随用油和份量变化。',
    )
  }
  return firstSentence(
    item.entry.usage_note || item.entry.summary || item.description,
    '已通过来源核验，点击查看完整解读。',
  )
}

function dishSummaryNeedsImprovement(entry: KnowledgeEntry): boolean {
  const summary = (entry.summary || '').trim()
  const title = (entry.title || '').trim()
  return !summary || summary === title || summary.length < 12
}

function dishNeedsNutrition(dish: DishInfo): boolean {
  return [
    dish.calories_per_100g,
    dish.carbs_per_100g,
    dish.protein_per_100g,
    dish.fat_per_100g,
  ].some((value) => !Number.isFinite(Number(value)) || Number(value) <= 0)
}

async function hydrateDishNutrition(
  entry: KnowledgeEntry,
  dish: DishInfo,
) {
  if (
    !entry.id ||
    (!dishNeedsNutrition(dish) &&
      !dishSummaryNeedsImprovement(entry))
  ) {
    return
  }

  dishNutritionLoading.value = true
  dishNutritionError.value = ''

  try {
    const result = await knowledgeApi.estimateNutrition({
      entry_id: entry.id,
      title: entry.title,
      description: entry.summary || entry.content || '',
    })

    if (result.entry) {
      Object.assign(entry, result.entry)
    } else {
      entry.calories_per_100g = result.nutrition.calories_per_100g
      entry.carbs_per_100g = result.nutrition.carbs_per_100g
      entry.protein_per_100g = result.nutrition.protein_per_100g
      entry.fat_per_100g = result.nutrition.fat_per_100g
      entry.typical_portion_g = result.nutrition.typical_portion_g
    }

    const updated = dishFromKnowledgeEntry(entry, entry.title)
    Object.assign(dish, updated)

    if (dishCurrent.value?.slug === dish.slug) {
      dishCurrent.value = { ...updated }
    }

    if (result.nutrition_ai?.status === 'failed') {
      dishNutritionError.value =
        result.nutrition_ai.message || 'AI 营养补全失败，请稍后重试'
    }
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 0
    dishNutritionError.value =
      status === 401
        ? '登录后可自动补全营养数据'
        : (error as ApiError).message || 'AI 营养补全失败，请稍后重试'
  } finally {
    dishNutritionLoading.value = false
  }
}

function dishFromKnowledgeEntry(
  entry: KnowledgeEntry,
  fallbackTitle: string,
): DishInfo {
  const number = (value: unknown) => {
    const parsed = Number(value)
    return Number.isFinite(parsed) && parsed > 0 ? parsed : 0
  }

  return {
    slug: entry.slug,
    dish_name: entry.title || fallbackTitle,
    aliases: entry.aliases || [],
    category: entry.category_label || '常见菜品',
    calories_per_100g: number(
      entry.calories_per_100g ?? entry.calories,
    ),
    protein_per_100g: number(
      entry.protein_per_100g ?? entry.protein,
    ),
    fat_per_100g: number(entry.fat_per_100g ?? entry.fat),
    carbs_per_100g: number(entry.carbs_per_100g ?? entry.carbs),
    typical_portion_g: Math.max(
      1,
      Number(entry.typical_portion_g || 200),
    ),
    health_tip:
      entry.summary?.trim() ||
      '菜品营养数据按常见做法估算，实际热量会因用油和份量有所差异。',
    source: entry.source_name || '平台菜品资料整理',
  }
}

function openCard(item: HubItem, event?: Event) {
  if (item.type === 'dish') {
    const dish =
      item.dish ||
      (item.entry
        ? dishFromKnowledgeEntry(item.entry, item.title)
        : null)

    if (!dish) return

    openDish(dish, event)

    if (
      item.entry &&
      (dishNeedsNutrition(dish) ||
        dishSummaryNeedsImprovement(item.entry))
    ) {
      void hydrateDishNutrition(item.entry, dish)
    }
    return
  }

  openEntry(item.entry.id, event)
}

function findHubItem(key: string) {
  return sections.value.flatMap((section) => section.items).find((candidate) => candidate.key === key)
}

type GalaxyNodePayload = {
  key: string
  title: string
  category: string
  categoryLabel: string
  kind: 'knowledge' | 'dish'
  entryId?: number
  summary?: string
  sourceName?: string
  version?: string
}

function openGalaxyItem(item: GalaxyNodePayload) {
  const found = findHubItem(item.key)
  if (found) {
    openCard(found)
    return
  }
  // 搜索时未命中的节点被淡化，但用户仍可能点开它；直接用条目 id 拉详情。
  if (item.entryId) openEntry(item.entryId)
}

function askGalaxyItem(item: GalaxyNodePayload) {
  const found = findHubItem(item.key)
  if (found) {
    if (found.type === 'dish') askDish(found)
    else askNutritionist(found.entry)
    return
  }
  askGlobalAi({
    id: item.entryId,
    title: item.title,
    category: item.category,
    category_label: item.categoryLabel,
    summary: item.summary || '',
    source_name: item.sourceName || '',
  })
}

function cardActionLabel(item: HubItem): string {
  if (item.type === 'dish') return 'AI 营养拆解'
  if (item.entry.category === 'additive') return 'AI 风险评估'
  if (item.entry.category === 'label_rule') return 'AI 规则解读'
  if (item.entry.category === 'safety') return 'AI 科普解读'
  return 'AI 营养解读'
}

function runCardAction(item: HubItem, event: Event) {
  event.stopPropagation()

  if (item.type === 'dish') {
    askDish(item)
  } else {
    askNutritionist(item.entry)
  }
}

/**
 * 后端公开接口已经只返回 published，这里再做一次前端防御，
 * 确保草稿 / 下架条目永远不会进入 C 端列表。
 */
function publishedOnly(entries: KnowledgeEntry[]): KnowledgeEntry[] {
  return entries.filter((entry) => entry.status === 'published')
}

async function searchKnowledgePage(
  source: SourceState,
  page: number,
): Promise<void> {
  const data = await knowledgeApi.list({
    page,
    per_page: PAGE_SIZE,
    category: source.category,
    query: query.value.trim() || undefined,
  })

  absorbCategoryTotals(data.categories)
  const items = publishedOnly(data.items).map(toKnowledgeItem)
  const known = new Set(source.items.map((item) => item.key))

  source.items.push(...items.filter((item) => !known.has(item.key)))
  source.page = data.page
  source.pages = data.pages
  source.total = data.total
  source.hasMore = source.page < source.pages
  source.retrieval = data.retrieval
}

async function loadMergedDishPage(source: SourceState): Promise<void> {
  const keyword = query.value.trim() || undefined

  const [knowledgeData, dishData] = await Promise.all([
    knowledgeApi.list({
      page: 1,
      per_page: 50,
      category: 'dish',
      query: keyword,
    }),
    dishApi.list({
      page: 1,
      per_page: 60,
      query: keyword,
    }),
  ])

  absorbCategoryTotals(knowledgeData.categories)
  const entries = publishedOnly(knowledgeData.items)
  const cards = mergeDishCards(entries, dishData.items)

  source.items = cards
  source.total = cards.length
  source.page = 1
  source.pages = 1
  source.hasMore = false
}

async function loadSourcePage(
  source: SourceState,
  page: number,
  token: number,
): Promise<void> {
  if (token !== requestVersion) return

  if (source.kind === 'knowledge') {
    await searchKnowledgePage(source, page)
  } else {
    await loadMergedDishPage(source)
  }
}

let requestVersion = 0
let searchTimer: number | undefined

async function loadFirstPage() {
  if (searchInvalid.value) return

  const token = ++requestVersion
  const configs = tabSources[activeTab.value]

  sections.value = configs.map((config) => ({
    ...config,
    page: 0,
    pages: 0,
    total: 0,
    items: [],
    hasMore: true,
  }))

  loading.value = true
  loadingMore.value = false
  errorMessage.value = ''

  try {
    const results = await Promise.allSettled(
      sections.value.map((source) =>
        loadSourcePage(source, 1, token),
      ),
    )

    if (token !== requestVersion) return

    const failed = results.find(
      (result): result is PromiseRejectedResult =>
        result.status === 'rejected',
    )

    if (failed) {
      const reason = failed.reason as ApiError
      errorMessage.value = reason?.message || '智膳智库加载失败'
    }
  } finally {
    if (token === requestVersion) loading.value = false
  }
}

async function loadNextPage() {
  if (loading.value || loadingMore.value || !hasMore.value) return

  const token = requestVersion
  const targets = sections.value.filter((source) => source.hasMore)
  if (!targets.length) return

  loadingMore.value = true

  try {
    const results = await Promise.allSettled(
      targets.map((source) =>
        loadSourcePage(source, source.page + 1, token),
      ),
    )

    if (token !== requestVersion) return

    const failed = results.find(
      (result): result is PromiseRejectedResult =>
        result.status === 'rejected',
    )

    if (failed) {
      const reason = failed.reason as ApiError
      errorMessage.value = reason?.message || '加载更多失败'
    }
  } finally {
    if (token === requestVersion) loadingMore.value = false
  }
}

function resolveTab(value: string): TabKey {
  const aliases: Record<string, TabKey> = {
    all: 'all',
    全库概览: 'all',
    全库知识: 'all',
    精选总览: 'all',
    精选: 'all',
    ingredient: 'ingredient',
    配料: 'ingredient',
    常见配料: 'ingredient',
    food: 'dishes',
    diet: 'dishes',
    dish: 'dishes',
    dishes: 'dishes',
    膳食营养: 'dishes',
    膳食热量图谱: 'dishes',
    菜品: 'dishes',
    菜品知识: 'dishes',
    菜品热量库: 'dishes',
    常见菜品: 'dishes',
    risk: 'risk',
    additive: 'risk',
    成分风险: 'risk',
    添加剂: 'risk',
    食品添加剂: 'risk',
    terms: 'terms',
    nutrition: 'terms',
    术语: 'terms',
    营养术语: 'terms',
    science: 'science',
    safety: 'science',
    食安科普: 'science',
    食品安全科普: 'science',
    食品安全常识: 'science',
    rules: 'rules',
    rule: 'rules',
    label_rule: 'rules',
    规则: 'rules',
    标签规则: 'rules',
    标签与核查规则: 'rules',
  }

  return aliases[value] || 'all'
}

function categoryQuery(): Record<string, string> {
  // 精选总览不带 category；具体分类才带分类参数，支持刷新和分享。
  return activeTab.value === 'all' ? {} : { category: activeTab.value }
}

async function selectTab(key: TabKey) {
  if (activeTab.value === key) return

  activeTab.value = key
  await router.replace({ query: categoryQuery() })
  void loadFirstPage()
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

watch(query, (value) => {
  if (searchTimer) window.clearTimeout(searchTimer)

  const keyword = value.trim()

  if (keyword && !isSearchQueryValid.value) {
    requestVersion += 1
    searchInvalid.value = true
    sections.value = []
    loading.value = false
    loadingMore.value = false
    errorMessage.value = ''
    return
  }

  searchInvalid.value = false
  searchTimer = window.setTimeout(() => {
    void loadFirstPage()
  }, 320)
})

const loadMoreSentinel = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

function observeSentinel() {
  if (!observer || !loadMoreSentinel.value) return

  observer.disconnect()
  observer.observe(loadMoreSentinel.value)
}

onMounted(async () => {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        void loadNextPage()
      }
    },
    { rootMargin: '320px 0px' },
  )

  activeTab.value = resolveTab(String(route.query.category || ''))
  try {
    healthProfile.value = await pantryApi.profile()
  } catch {
    healthProfile.value = null
  }
  await loadFirstPage()
  // 星图节点按需加载：只有真正切到“知识星图”时才补全全量数据，
  // 首屏只请求当前列表所需分类，避免无意义的并发请求。

  const dishSlug = String(route.query.dish || '')
  if (dishSlug) {
    const found = sections.value
      .flatMap((section) => section.items)
      .find(
        (item): item is DishCard =>
          item.type === 'dish' && item.dish?.slug === dishSlug,
      )

    if (found?.dish) {
      openDish(found.dish)
    } else {
      try {
        const data = await dishApi.detail(dishSlug)
        openDish(data.dish)
      } catch {
        /* 深链失效时保持列表页 */
      }
    }
  }

  const entryId = Number(route.query.entry)
  if (entryId) openEntry(entryId)

  await nextTick()
  observeSentinel()
})

watch([loading, loadingMore, hasMore, isEmpty], async () => {
  await nextTick()
  observeSentinel()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  if (searchTimer) window.clearTimeout(searchTimer)
})

let savedKnowledgeScrollY = 0

function rememberKnowledgeScroll() {
  if (!drawerVisible.value && !dishDrawerVisible.value) {
    savedKnowledgeScrollY = window.scrollY
  }
}

function restoreKnowledgeScroll() {
  window.requestAnimationFrame(() => {
    window.scrollTo(0, savedKnowledgeScrollY)
  })
}

function findKnowledgeItem(id: number): KnowledgeItem | undefined {
  for (const section of sections.value) {
    const found = section.items.find(
      (item): item is KnowledgeItem =>
        item.type === 'knowledge' && item.entry.id === id,
    )
    if (found) return found
  }
  return undefined
}

function openEntry(id: number, event?: Event) {
  event?.preventDefault()
  rememberKnowledgeScroll()
  drawerVisible.value = true
  detailLoading.value = true

  const found = findKnowledgeItem(id)
  current.value = found?.entry || null

  knowledgeApi
    .detail(id)
    .then((data) => {
      // 菜品统一走营养卡片，即使是从相关条目进入
      if (data.entry.category === 'dish') {
        drawerVisible.value = false
        current.value = null
        openDish(dishFromKnowledgeEntry(data.entry, data.entry.title))
        return
      }

      current.value = data.entry
      related.value = data.related
    })
    .catch((error) => {
      if (!current.value) {
        errorMessage.value = (error as ApiError).message || '条目加载失败'
      }
    })
    .finally(() => {
      detailLoading.value = false
    })
}

function closeDrawer() {
  drawerVisible.value = false
  restoreKnowledgeScroll()
}

function openDish(dish: DishInfo, event?: Event) {
  event?.preventDefault()
  rememberKnowledgeScroll()
  dishCurrent.value = dish
  dishDrawerVisible.value = true
}

function closeDishDrawer() {
  dishDrawerVisible.value = false
  dishCurrent.value = null
  restoreKnowledgeScroll()
}

function askNutritionist(entry: KnowledgeEntry) {
  askGlobalAi({
    id: entry.id,
    title: entry.title,
    category: entry.category,
    category_label: entry.category_label,
    summary: entry.summary,
    source_name: entry.source_name,
  })
}

function askDish(item: DishCard) {
  if (item.entry) {
    askNutritionist(item.entry)
    return
  }

  askGlobalAi({
    title: item.title,
    category: 'dish',
    category_label: '菜品',
    summary: item.description,
    source_name: '菜品营养库',
  })
}

function addDishToToday() {
  if (!dishCurrent.value) return
  const entry = addDish(dishCurrent.value)
  ElMessage.success(
    `已加入今日饮食：${dishCurrent.value.dish_name} · ${entry.calories} 大卡`,
  )
}
</script>

<template>
  <div class="page knowledge-page">
    <header class="kp-hub">
      <div class="kp-hub-main">
        <div class="kp-hub-brand">
          <span class="kp-eyebrow">ZHI SHAN · KNOWLEDGE HUB</span>
          <div class="kp-hub-title-line">
            <h1 class="kp-hub-title">智膳智库</h1>
            <span class="kp-published-badge" :title="countBreakdown">
              已发布 <strong>{{ loading ? '—' : totalPublished }}</strong>
            </span>
            <span class="kp-sync-pill" :class="{ 'is-loading': loading }">
              <i></i>
              {{ loading ? '后台同步中' : '后台已同步' }}
            </span>
          </div>
          <p class="kp-hub-sub">
            六大分类精选总览 · 可检索、可溯源、可直接交给 AI 解读
          </p>
        </div>

        <div class="kp-view-switch" role="group" aria-label="知识视图切换">
          <button
            type="button"
            :class="{ 'is-active': viewMode === 'cards' }"
            :aria-pressed="viewMode === 'cards'"
            @click="switchView('cards')"
          >
            <span class="kp-switch-ico" aria-hidden="true">▦</span> 卡片视图
          </button>
          <button
            type="button"
            :class="{ 'is-active': viewMode === 'galaxy' }"
            :aria-pressed="viewMode === 'galaxy'"
            @click="switchView('galaxy')"
          >
            <span class="kp-switch-ico" aria-hidden="true">✦</span> 知识星图
            <em>{{ publishedTotal }}</em>
          </button>
        </div>
      </div>

      <div class="kp-hub-search-row">
        <el-input
          v-model="query"
          class="kp-search-input"
          :placeholder="searchPlaceholder"
          size="default"
          clearable
          aria-label="搜索知识库"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>

        <el-popover
          placement="bottom-end"
          :width="330"
          trigger="click"
          popper-class="kp-rag-popover"
          :show-arrow="false"
        >
          <template #reference>
            <button type="button" class="kp-rag-pill" aria-label="查看 RAG 检索说明">
              <i class="kp-rag-dot"></i>
              <span>RAG 已启用</span>
              <small>来源可溯源</small>
            </button>
          </template>

          <div class="kp-rag-panel">
            <div class="kp-rag-panel-head">
              <div>
                <span>RETRIEVAL ENGINE</span>
                <strong>RAG 混合检索</strong>
              </div>
              <em>
                {{ normalizedQuery
                  ? `${ragRetrieval.total_hits} 条命中`
                  : `${ragRetrieval.total_hits} 条可检索` }}
              </em>
            </div>
            <p>{{ ragRetrieval.strategy }}</p>
            <div class="kp-rag-channels">
              <span v-for="channel in ragRetrieval.channels" :key="channel.name">
                <i></i>
                <strong>{{ channel.name }}</strong>
                <small>{{ channel.note }}</small>
              </span>
            </div>
            <footer>只检索已发布 + 已核验条目，结果可回到原始来源。</footer>
          </div>
        </el-popover>

        <span v-if="normalizedQuery" class="kp-search-hit">
          命中 <strong>{{ totalVisible }}</strong> 条
        </span>
        <span v-else class="kp-count-note" :title="countBreakdown">
          六类合计 <strong>{{ totalPublished }}</strong> 条
        </span>
      </div>

      <div class="kp-hub-category-row">
        <div class="kp-tabs" role="tablist" aria-label="智膳智库分类">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            type="button"
            role="tab"
            class="kp-tab"
            :class="[
              `kp-tab--${tab.tone}`,
              { 'is-active': activeTab === tab.key, 'is-all': tab.key === 'all' },
            ]"
            :aria-selected="activeTab === tab.key"
            :title="tab.fullLabel"
            @click="selectTab(tab.key)"
          >
            <span>{{ tab.label }}</span>
            <em v-if="tabCount(tab.key)">{{ tabCount(tab.key) }}</em>
          </button>
        </div>
        <span class="kp-count-rule" :title="countBreakdown">
          分类合计 {{ totalPublished }} · 口径一致
        </span>
      </div>
    </header>

    <div v-if="errorMessage" class="kp-notice kp-notice--error">
      <el-icon><WarningFilled /></el-icon>
      <span>{{ errorMessage }}</span>
      <button type="button" @click="loadFirstPage">重试</button>
    </div>

    <div v-if="searchInvalid" class="kp-state">
      <span class="kp-state-icon"><el-icon><Search /></el-icon></span>
      <h3>搜索关键词太短</h3>
      <p>请输入至少 1 个汉字或 2 个英文字母，并尝试菜名、配料或营养术语。</p>
    </div>

    <div
      v-else-if="loading && viewMode === 'cards'"
      class="kp-collection-grid kp-skeleton-grid"
      aria-label="知识加载中"
    >
      <div v-for="index in 8" :key="index" class="kp-card-skeleton"></div>
    </div>

    <div v-else-if="isEmpty && viewMode === 'cards'" class="kp-state">
      <span class="kp-state-icon"><el-icon><Search /></el-icon></span>
      <h3>{{ normalizedQuery ? '没有找到相关条目' : '该分类暂时没有已发布内容' }}</h3>
      <p>
        {{ normalizedQuery
          ? '换一个关键词，或切换上方分类继续浏览。'
          : '后台发布并审核通过后，内容会自动同步到这里。' }}
      </p>
    </div>

    <template v-else>
      <div
        v-if="viewMode === 'cards'"
        class="kp-cards-view"
        :class="{ 'is-overview': activeTab === 'all' && !normalizedQuery }"
      >
        <section
          v-for="section in sections"
          v-show="section.items.length"
          :key="section.key"
          class="kp-collection"
          :class="`kp-collection--${sectionTone(section)}`"
        >
          <header class="kp-collection-head">
            <div class="kp-collection-heading">
              <span class="kp-collection-dot" aria-hidden="true"></span>
              <h2>{{ sectionTitle(section) }}</h2>
              <span class="kp-collection-count">{{ sectionCountLabel(section) }}</span>
              <span
                v-if="activeTab === 'all' && !normalizedQuery"
                class="kp-collection-featured"
              >
                精选 {{ sectionPickedCount(section) }}
              </span>
            </div>

            <div class="kp-collection-side">
              <span v-if="normalizedQuery" class="kp-collection-hit">
                命中 {{ section.total }} 条
              </span>
              <button
                v-if="activeTab === 'all'"
                type="button"
                class="kp-collection-link"
                @click="selectTab(tabForCategory(section.category))"
              >
                查看全部
                <span aria-hidden="true">→</span>
              </button>
              <span v-else class="kp-collection-mode">
                {{ normalizedQuery ? '搜索结果' : '完整资料' }}
              </span>
            </div>
          </header>

          <div class="kp-collection-grid">
            <article
              v-for="item in sectionDisplayItems(section)"
              :key="item.key"
              class="kp-kb-card"
              :class="`kp-kb-card--${itemTone(item)}`"
              role="button"
              tabindex="0"
              :aria-label="`${item.title}，${cardActionLabel(item)}`"
              @click="openCard(item, $event)"
              @keydown.enter.self.prevent="openCard(item, $event)"
              @keydown.space.self.prevent="openCard(item, $event)"
            >
              <span class="kp-kb-accent" aria-hidden="true"></span>

              <header class="kp-kb-head">
                <span class="kp-kb-category">{{ itemCategoryShort(item) }}</span>
                <span class="kp-kb-source" :title="cardSourceFull(item)">
                  {{ cardSourceBadge(item) }}
                </span>
              </header>

              <h3 class="kp-kb-title">{{ item.title }}</h3>

              <template v-if="item.type === 'dish'">
                <div class="kp-kb-energy" :class="{ 'is-pending': !cardCalorieValue(item) }">
                  <strong>{{ cardCalorieValue(item) || '—' }}</strong>
                  <span>kcal<small>/100g</small></span>
                </div>

                <div v-if="cardHasMacros(item)" class="kp-kb-macros">
                  <span
                    v-for="macro in cardMacroPills(item)"
                    :key="macro.key"
                    class="kp-kb-macro"
                    :class="`kp-kb-macro--${macro.key}`"
                  >
                    {{ macro.label }} <b>{{ macro.text }}</b>
                  </span>
                </div>
                <div v-else class="kp-kb-macros-empty">营养数据待补全</div>
              </template>

              <template v-else>
                <div class="kp-kb-scope">
                  <span>{{ cardScopeLabel(item) }}</span>
                  <b :title="cardScopeValue(item)">{{ cardScopeValue(item) }}</b>
                </div>
              </template>

              <p class="kp-kb-summary">{{ cardSummary(item) }}</p>

              <template v-if="item.type !== 'dish'">
                <div v-if="cardKeywords(item).length" class="kp-kb-keywords">
                  <span v-for="keyword in cardKeywords(item)" :key="keyword">
                    #{{ keyword }}
                  </span>
                </div>
                <div class="kp-kb-meta">
                  <span class="kp-kb-source-type" :title="cardSourceType(item)">
                    来源类型 <b>{{ cardSourceType(item) }}</b>
                  </span>
                  <span class="kp-kb-verified">{{ cardVerification(item) }}</span>
                </div>
              </template>

              <footer class="kp-kb-foot">
                <button
                  type="button"
                  class="kp-kb-action"
                  @click.stop="runCardAction(item, $event)"
                >
                  {{ cardActionLabel(item) }}
                  <span aria-hidden="true">→</span>
                </button>
              </footer>
            </article>
          </div>
        </section>

        <div v-if="activeTab === 'all' && !normalizedQuery" class="kp-overview-foot">
          <span>精选总览：每类 4 张，完整内容请进入分类</span>
          <span :title="countBreakdown">{{ countBreakdown }}</span>
        </div>

        <div
          v-if="activeTab !== 'all' || normalizedQuery"
          ref="loadMoreSentinel"
          class="kp-load-more"
          aria-live="polite"
        >
          <span v-if="loadingMore">正在加载更多…</span>
          <span v-else-if="hasMore">继续下滑加载更多</span>
          <span v-else>已经到底了</span>
        </div>
      </div>

      <section v-else class="kp-galaxy-view">
        <div class="kp-galaxy-bar">
          <div class="kp-galaxy-title">
            <span>RELATION EXPLORER</span>
            <strong>知识星图 · 关系探索</strong>
          </div>
          <div class="kp-galaxy-meta">
            <span v-if="galaxyPoolLoading">星图同步中…</span>
            <span>{{ publishedTotal }} 个同源节点 · 点击节点查看详情与 AI 解读</span>
          </div>
        </div>

        <div class="kp-galaxy-frame">
          <KnowledgeGalaxy
            v-if="showGalaxy3D"
            :key="`${activeTab}|${galaxyItems.length}`"
            :items="galaxyItems"
            :query="normalizedQuery"
            :total="publishedTotal"
            :profile-text="knowledgeProfileText"
            @open="openGalaxyItem"
            @ask="askGalaxyItem"
          />
          <KnowledgeGalaxy2D
            v-else
            :key="`${activeTab}|${galaxyItems.length}`"
            :items="galaxyItems"
            :query="normalizedQuery"
            :profile-text="knowledgeProfileText"
            @open="openGalaxyItem"
            @ask="askGalaxyItem"
          />

          <div v-if="galaxyPoolLoading" class="kp-galaxy-loading" aria-live="polite">
            <span class="kp-galaxy-loader" aria-hidden="true"></span>
            <span>正在同步全部知识节点…</span>
          </div>
        </div>
      </section>
    </template>

    <p class="kp-footnote">
      数据来自后台知识库与菜品营养库，仅展示已发布、已核验内容；RAG 命中结果可回溯到原始来源。
      营养数值按常见做法估算，不构成医学或合规判定依据。
    </p>

    <el-drawer
      v-model="drawerVisible"
      :title="current?.title || '添加剂详情'"
      :size="'min(560px, 92vw)'"
      direction="rtl"
      @closed="closeDrawer"
    >
      <div v-if="current" class="flex flex-col gap-4 px-1 pb-4">
        <div class="flex flex-wrap gap-2">
          <span class="rounded-full bg-white border border-gray-200 px-2.5 py-1 text-[11px] text-gray-600">成分风险筛查</span>
          <span class="rounded-full bg-white border border-gray-200 px-2.5 py-1 text-[11px] text-gray-600">国标溯源</span>
          <span class="rounded-full bg-white border border-gray-200 px-2.5 py-1 text-[11px] text-gray-500">版本 {{ current.version }}</span>
        </div>

        <TraceChain
          :source="current.source_name"
          :source-type="current.source_type_label"
          :title="current.title"
          :category-label="current.category_label"
          :version="current.version"
          :ai-text="current.summary"
          :profile-text="knowledgeProfileText"
        />

        <p class="rounded-lg bg-white border border-gray-200 px-4 py-3 text-sm leading-7 text-gray-700">
          {{ current.summary }}
        </p>

        <div class="space-y-2 text-sm leading-7 text-gray-600">
          <template v-for="(paragraph, index) in (current.content || '').split('\n')" :key="index">
            <p v-if="paragraph.trim()">{{ paragraph }}</p>
          </template>
        </div>

        <div v-if="current.usage_note" class="rounded-lg border border-solid border-gray-200 bg-white p-4">
          <div class="text-sm font-semibold text-gray-800">怎么理解这条信息</div>
          <p class="mt-1 text-sm leading-7 text-gray-600">{{ current.usage_note }}</p>
        </div>

        <div class="rounded-lg border border-solid border-gray-200 bg-white p-4 text-xs text-gray-500">
          <div class="flex justify-between gap-3 py-1">
            <span class="text-gray-400">来源</span>
            <span class="text-right text-gray-700">{{ current.source_name }}</span>
          </div>
          <div class="flex justify-between gap-3 py-1">
            <span class="text-gray-400">来源类型</span>
            <span class="text-right text-gray-700">{{ current.source_type_label }}</span>
          </div>
          <div class="flex justify-between gap-3 py-1">
            <span class="text-gray-400">更新时间</span>
            <span class="text-right text-gray-700">{{ formatDate(current.updated_at, true) }}</span>
          </div>
          <a
            v-if="current.source_url"
            :href="current.source_url"
            target="_blank"
            rel="noopener"
            class="mt-2 inline-flex text-gray-700 hover:underline"
          >
            打开官方查询入口 →
          </a>
        </div>

        <div v-if="related.length">
          <div class="mb-2 text-sm font-semibold text-gray-700">相关条目</div>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="item in related"
              :key="item.id"
              type="button"
              class="rounded-full border border-solid border-gray-200 bg-white px-3 py-1 text-xs text-gray-600 hover:border-gray-300 hover:text-gray-800"
              @click="openEntry(item.id, $event)"
            >
              {{ item.title }}
            </button>
          </div>
        </div>

        <p class="text-xs leading-6 text-gray-400">
          本条目为概述性内容，未收录标准原文；涉及法规判定请以官方发布文本为准。
        </p>
      </div>
      <div v-else-if="detailLoading" class="mx-4 my-4 h-48 animate-pulse rounded-xl bg-gray-100" />
    </el-drawer>

    <el-drawer
      v-model="dishDrawerVisible"
      :with-header="false"
      :size="'min(560px, 94vw)'"
      direction="rtl"
      class="dish-detail-drawer"
      modal-class="dish-drawer-overlay"
      @closed="closeDishDrawer"
    >
      <div v-if="dishCurrent" class="dish-sheet">
        <header class="dish-sheet-head">
          <div class="dish-sheet-head-copy">
            <span class="dish-sheet-kicker">AI 营养拆解</span>
            <h2 class="dish-sheet-title">{{ dishCurrent.dish_name }}</h2>
            <div class="dish-sheet-tags">
              <span class="dish-sheet-tag dish-sheet-tag--green">{{ dishCurrent.category }}</span>
              <span class="dish-sheet-tag dish-sheet-tag--blue">数据已收录</span>
            </div>
          </div>
          <button type="button" class="dish-sheet-close" aria-label="关闭" @click="closeDishDrawer">
            ×
          </button>
        </header>

        <div class="dish-sheet-scroll">
          <TraceChain
            :source="dishCurrent.source"
            source-type="菜品营养库"
            :title="dishCurrent.dish_name"
            :category-label="dishCurrent.category"
            :ai-text="dishCurrent.health_tip"
            :profile-text="knowledgeProfileText"
          />

          <div class="dish-calorie-card">
            <div class="dish-calorie-main">
              <strong>{{ formatCalories(dishCurrent.calories_per_100g) }}</strong>
              <span>kcal / 100g</span>
            </div>
            <p>常见一份 {{ dishCurrent.typical_portion_g }}g ≈ {{ portionCalories(dishCurrent) }} kcal</p>
            <div class="dish-calorie-glow" aria-hidden="true" />
          </div>

          <p v-if="dishNutritionLoading" class="dish-nutrition-status">
            AI 正在补全营养数据…
          </p>
          <p v-else-if="dishNutritionError" class="dish-nutrition-status is-error">
            {{ dishNutritionError }}
          </p>

          <div class="dish-macro-section">
            <div class="dish-section-head">
              <strong>三大营养素</strong>
              <span>每 100g</span>
            </div>
            <div class="dish-macro-list">
              <div
                v-for="macro in dishMacros(dishCurrent)"
                :key="macro.key"
                class="dish-macro"
              >
                <div class="dish-macro-row">
                  <span class="dish-macro-name">{{ macro.label }}</span>
                  <strong class="dish-macro-grams">{{ macro.grams }}g</strong>
                  <span class="dish-macro-percent">{{ macro.percent }}%</span>
                </div>
                <div class="dish-macro-track">
                  <span
                    class="dish-macro-fill"
                    :class="`dish-macro-fill--${macro.key}`"
                    :style="{ width: `${Math.min(100, Math.max(3, macro.percent))}%` }"
                  />
                </div>
              </div>
            </div>
          </div>

          <div class="dish-tip-card">
            <div class="dish-tip-title">💡 营养建议</div>
            <p>{{ dishCurrent.health_tip }}</p>
          </div>

          <div class="dish-source-card">
            <span>数据来源</span>
            <strong>{{ dishCurrent.source }}</strong>
          </div>
        </div>

        <footer class="dish-sheet-footer">
          <button type="button" class="dish-sheet-add" @click="addDishToToday">
            加入今日饮食记录
          </button>
        </footer>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>

.knowledge-page {
  --kp-ink: #173d31;
  --kp-muted: #6b8378;
  --kp-line: #e0efe8;
  --kp-mint: #179b78;
  --kp-mint-deep: #0d7a5f;
  --kp-mint-soft: #eaf8f2;
  --kp-sky: #2a8fae;
  --kp-orange: #d08a3e;
  padding-bottom: 96px;
  color: var(--kp-ink);
}

/* ===== 顶部：浅色知识中枢 ===== */
.kp-hero {
  position: relative;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 28px;
  min-height: 188px;
  padding: 30px 32px;
  margin-bottom: 18px;
  overflow: hidden;
  border: 1px solid var(--kp-line);
  border-radius: 26px;
  background:
    radial-gradient(circle at 82% 8%, rgba(71, 194, 158, 0.18), transparent 34%),
    linear-gradient(135deg, #f8fdfa 0%, #eef9f5 52%, #edf7fb 100%);
  box-shadow: 0 20px 48px -38px rgba(10, 78, 60, 0.48);
}

.kp-hero-copy {
  position: relative;
  z-index: 2;
  max-width: 650px;
}

.kp-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #3a9a7d;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.13em;
}

.kp-title {
  margin: 8px 0 7px;
  color: #123b2f;
  font-size: 34px;
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -1px;
}

.kp-subtitle {
  max-width: 580px;
  margin: 0;
  color: #5f7e72;
  font-size: 13px;
  line-height: 1.8;
}

.kp-hero-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 15px;
}

.kp-sync-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 10px;
  border: 1px solid #d8eee5;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  color: #397862;
  font-size: 10px;
  font-weight: 650;
  backdrop-filter: blur(6px);
}

.kp-sync-pill i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #1eab82;
  box-shadow: 0 0 0 4px rgba(30, 171, 130, 0.12);
}

.kp-sync-pill.is-loading i {
  background: #d08a3e;
  box-shadow: 0 0 0 4px rgba(208, 138, 62, 0.12);
}

.kp-data-note {
  color: #87a196;
  font-size: 10px;
}

.kp-hero-stats {
  position: relative;
  z-index: 2;
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
}

.kp-total-card {
  min-width: 196px;
  padding: 17px 20px 15px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 18px 34px -26px rgba(9, 89, 66, 0.42);
  backdrop-filter: blur(8px);
}

.kp-total-label {
  display: block;
  color: #739083;
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.04em;
}

.kp-total-number {
  display: flex;
  align-items: baseline;
  gap: 4px;
  margin: 3px 0 2px;
}

.kp-total-number strong {
  color: #0c7b60;
  font-size: 40px;
  font-weight: 800;
  line-height: 1;
  letter-spacing: -1.5px;
  font-variant-numeric: tabular-nums;
}

.kp-total-number em {
  color: #749486;
  font-size: 11px;
  font-style: normal;
  font-weight: 600;
}

.kp-total-card small {
  color: #8ba297;
  font-size: 9px;
  white-space: nowrap;
}

.kp-hit-pill {
  padding: 6px 10px;
  border: 1px solid #d9ede5;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.78);
  color: #46806b;
  font-size: 10px;
  backdrop-filter: blur(6px);
}

.kp-hit-pill strong {
  color: #0d7a5f;
  font-size: 12px;
}

/* 轻量轨道装饰：呼应星图，但不形成第二块深色大屏 */
.kp-orbit {
  position: absolute;
  top: 50%;
  right: 230px;
  width: 200px;
  height: 200px;
  transform: translateY(-50%);
  opacity: 0.55;
  pointer-events: none;
}

.kp-orbit-ring {
  position: absolute;
  border: 1px dashed rgba(39, 151, 119, 0.24);
  border-radius: 50%;
}

.kp-orbit-ring--one {
  inset: 30px;
}

.kp-orbit-ring--two {
  inset: 6px;
  border-style: solid;
  border-color: rgba(42, 143, 174, 0.13);
}

.kp-orbit-dot {
  position: absolute;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #3fbf9b;
  box-shadow: 0 0 0 5px rgba(63, 191, 155, 0.1);
}

.kp-orbit-dot--one {
  top: 40px;
  left: 40px;
}

.kp-orbit-dot--two {
  right: 24px;
  bottom: 67px;
  width: 5px;
  height: 5px;
  background: #5aa9c0;
  box-shadow: 0 0 0 4px rgba(90, 169, 192, 0.1);
}

.kp-orbit-core {
  position: absolute;
  top: 50%;
  left: 50%;
  display: grid;
  width: 38px;
  height: 38px;
  place-items: center;
  transform: translate(-50%, -50%);
  border: 1px solid rgba(35, 151, 119, 0.2);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.72);
  color: #1f9b79;
  font-size: 15px;
  box-shadow: 0 8px 24px -14px rgba(16, 108, 83, 0.5);
}

/* ===== 搜索 / 分类 / 视图控制 ===== */
.kp-controls {
  padding: 16px;
  border: 1px solid var(--kp-line);
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.88);
  box-shadow: 0 16px 36px -34px rgba(9, 80, 60, 0.4);
}

.kp-search-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.kp-search-input {
  flex: 1 1 auto;
  min-width: 0;
}

.kp-search-input :deep(.el-input__wrapper) {
  min-height: 50px;
  padding: 0 16px;
  border-radius: 15px;
  background: #f3faf7;
  box-shadow: 0 0 0 1px #e2f0ea inset !important;
}

.kp-search-input :deep(.el-input__wrapper:hover) {
  background: #f6fcf9;
  box-shadow: 0 0 0 1px #cfe8de inset !important;
}

.kp-search-input :deep(.el-input__wrapper.is-focus) {
  background: #ffffff;
  box-shadow: 0 0 0 2px rgba(23, 155, 120, 0.2) inset !important;
}

.kp-search-input :deep(.el-input__inner) {
  color: #214b3b;
  font-size: 13px;
}

.kp-search-input :deep(.el-input__inner::placeholder) {
  color: #94aba0;
}

.kp-search-input :deep(.el-input__prefix) {
  color: #6e9c8b;
}

.kp-rag-pill {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 7px;
  height: 50px;
  padding: 0 14px;
  border: 1px solid #cfe9df;
  border-radius: 15px;
  background: #eefaf5;
  color: #187a5f;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}

.kp-rag-pill:hover {
  border-color: #addccb;
  background: #e5f8f0;
}

.kp-rag-pill small {
  padding-left: 7px;
  border-left: 1px solid #cfe9df;
  color: #699584;
  font-size: 9px;
  font-weight: 550;
}

.kp-rag-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #19a87f;
  box-shadow: 0 0 0 4px rgba(25, 168, 127, 0.11);
}

.kp-tabs {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 13px;
  padding: 4px;
  overflow-x: auto;
  overflow-y: hidden;
  border-radius: 14px;
  background: #f1f8f4;
  scrollbar-width: none;
  -ms-overflow-style: none;
  -webkit-overflow-scrolling: touch;
  overscroll-behavior-x: contain;
}

.kp-tabs::-webkit-scrollbar {
  display: none;
  width: 0;
  height: 0;
}

.kp-tab {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: #627d72;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}

.kp-tab:hover {
  color: #0f755b;
}

.kp-tab.is-active {
  background: #ffffff;
  color: #0d7a5f;
  box-shadow: 0 7px 16px -12px rgba(8, 80, 60, 0.5);
}

.kp-tab em {
  padding: 2px 5px;
  border-radius: 999px;
  background: rgba(23, 155, 120, 0.08);
  color: #5c927f;
  font-size: 9px;
  font-style: normal;
  line-height: 1.4;
}

.kp-tab.is-active em {
  background: #e6f8f1;
  color: #0d7a5f;
}

.kp-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 13px;
  padding-top: 13px;
  border-top: 1px solid #edf5f1;
}

.kp-toolbar-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.kp-toolbar-copy strong {
  overflow: hidden;
  color: #214b3b;
  font-size: 13px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-toolbar-copy span {
  color: #859c91;
  font-size: 10px;
}

.kp-view-switch {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border-radius: 11px;
  background: #f1f8f4;
}

.kp-view-switch button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #6b857a;
  font-size: 10px;
  font-weight: 650;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}

.kp-view-switch button:hover {
  color: #14785e;
}

.kp-view-switch button.is-active {
  background: #ffffff;
  color: #0d7a5f;
  box-shadow: 0 6px 14px -11px rgba(8, 80, 60, 0.48);
}

.kp-view-switch em {
  padding: 1px 4px;
  border-radius: 999px;
  background: #e7f7f0;
  color: #3d8a72;
  font-size: 8px;
  font-style: normal;
}

/* ===== 提示 / 空状态 / 骨架 ===== */
.kp-notice {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 16px 0;
  padding: 12px 15px;
  border: 1px solid #f0dfca;
  border-radius: 14px;
  background: #fffaf3;
  color: #8a5b2c;
  font-size: 12px;
}

.kp-notice button {
  margin-left: auto;
  padding: 5px 10px;
  border: 1px solid #e4c9a8;
  border-radius: 8px;
  background: #ffffff;
  color: #8a5b2c;
  font-size: 11px;
  font-weight: 650;
  cursor: pointer;
}

.kp-state {
  margin: 26px 0;
  padding: 46px 24px;
  border: 1px dashed #d8ebe2;
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.72);
  text-align: center;
}

.kp-state-icon {
  display: inline-grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border-radius: 14px;
  background: #eaf8f2;
  color: #1d9676;
  font-size: 19px;
}

.kp-state h3 {
  margin: 12px 0 5px;
  color: #315b4b;
  font-size: 15px;
  font-weight: 700;
}

.kp-state p {
  margin: 0;
  color: #8ba297;
  font-size: 11px;
  line-height: 1.8;
}

.kp-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 15px;
  align-items: stretch;
}

.kp-grid--loading {
  margin-top: 24px;
}

.kp-skeleton {
  height: 278px;
  border: 1px solid #eef7f2;
  border-radius: 18px;
  background: linear-gradient(100deg, #f4fbf8 20%, #eaf6f0 40%, #f4fbf8 60%);
  background-size: 220% 100%;
  animation: kp-shimmer 1.4s ease-in-out infinite;
}

@keyframes kp-shimmer {
  0% {
    background-position: 110% 0;
  }
  100% {
    background-position: -110% 0;
  }
}

/* ===== 分区与卡片 ===== */
.kp-cards-view {
  margin-top: 25px;
}

.kp-section {
  margin-bottom: 30px;
}

.kp-section:last-of-type {
  margin-bottom: 18px;
}

.kp-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 12px;
}

.kp-section-heading {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
}

.kp-section-icon {
  display: inline-grid;
  flex: 0 0 auto;
  width: 29px;
  height: 29px;
  place-items: center;
  border: 1px solid #def1e8;
  border-radius: 9px;
  background: #effaf5;
  font-size: 14px;
}

.kp-section-heading h2 {
  margin: 0;
  overflow: hidden;
  color: #1e4738;
  font-size: 16px;
  font-weight: 750;
  letter-spacing: -0.2px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-section-side {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.kp-section-count {
  padding: 4px 8px;
  border: 1px solid #e3f0ea;
  border-radius: 999px;
  background: #f5faf8;
  color: #789286;
  font-size: 10px;
  white-space: nowrap;
}

.kp-section-link {
  padding: 4px 1px;
  border: 0;
  background: transparent;
  color: #16886a;
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.kp-section-link:hover {
  color: #0b604a;
}

.kp-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 276px;
  padding: 17px 17px 15px;
  overflow: hidden;
  border: 1px solid #e4f0ea;
  border-radius: 18px;
  background: #ffffff;
  box-shadow: 0 14px 28px -26px rgba(10, 72, 56, 0.4);
  cursor: pointer;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}

.kp-card::before {
  position: absolute;
  inset: 0 0 auto;
  height: 3px;
  background: linear-gradient(90deg, #36c29b 0%, #56aec4 55%, #e7b16f 100%);
  opacity: 0;
  content: "";
  transition: opacity 0.2s ease;
}

.kp-card:hover {
  border-color: #c7e7db;
  box-shadow: 0 22px 40px -30px rgba(10, 72, 56, 0.48);
  transform: translateY(-3px);
}

.kp-card:hover::before {
  opacity: 1;
}

.kp-card:focus-visible {
  outline: 2px solid #1aa37f;
  outline-offset: 2px;
}

.kp-card-tags {
  display: flex;
  align-items: center;
  gap: 5px;
  min-height: 21px;
  margin-bottom: 3px;
}

.kp-card-tag {
  display: inline-flex;
  align-items: center;
  padding: 2px 7px;
  border-radius: 6px;
  background: #eaf8f2;
  color: #177b60;
  font-size: 10px;
  font-weight: 700;
  line-height: 1.6;
}

.kp-card-tag:nth-child(2) {
  background: #fff5e9;
  color: #9f6828;
}

.kp-card-title {
  display: -webkit-box;
  min-height: 2.7em;
  margin: 1px 0 7px;
  overflow: hidden;
  color: #173f32;
  font-size: 16px;
  font-weight: 750;
  line-height: 1.35;
  letter-spacing: -0.2px;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.kp-card-metric {
  display: flex;
  align-items: baseline;
  gap: 5px;
  min-height: 51px;
  margin: 1px 0 7px;
}

.kp-card-metric strong {
  color: #0d8b69;
  font-size: 37px;
  font-weight: 800;
  line-height: 1;
  letter-spacing: -1.4px;
  font-variant-numeric: tabular-nums;
}

.kp-metric-unit {
  color: #5e8375;
  font-size: 11px;
  font-weight: 700;
}

.kp-metric-unit small {
  margin-left: 1px;
  color: #9aafa5;
  font-size: 8px;
  font-weight: 550;
}

.kp-card-metric.is-concept {
  align-items: center;
  gap: 10px;
}

.kp-metric-icon {
  display: inline-grid;
  flex: 0 0 auto;
  width: 43px;
  height: 43px;
  place-items: center;
  border: 1px solid #e0f1e9;
  border-radius: 13px;
  background: #f0faf6;
  font-size: 21px;
}

.kp-metric-label {
  color: #34705b;
  font-size: 12px;
  font-weight: 700;
}

.kp-macros {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  min-height: 27px;
  margin-bottom: 5px;
}

.kp-macro {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border-radius: 7px;
  font-size: 10px;
  font-weight: 550;
  line-height: 1.5;
  white-space: nowrap;
}

.kp-macro strong {
  font-size: 11px;
  font-weight: 750;
}

.kp-macro--carbs {
  background: #ebf7fb;
  color: #2b7f9b;
}

.kp-macro--protein {
  background: #eaf8f2;
  color: #1a7c60;
}

.kp-macro--fat {
  background: #fff5e9;
  color: #a56b27;
}

.kp-advice {
  display: -webkit-box;
  min-height: 3.4em;
  margin: 0 0 11px;
  overflow: hidden;
  color: #657f74;
  font-size: 12px;
  line-height: 1.7;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.kp-card-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: auto;
}

.kp-card-action {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 31px;
  padding: 0 10px;
  border: 1px solid #cfeade;
  border-radius: 9px;
  background: #f4fbf8;
  color: #12785d;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease;
}

.kp-card-action span {
  font-size: 12px;
  transition: transform 0.18s ease;
}

.kp-card-action:hover {
  border-color: #a9ddca;
  background: #e4f7ef;
}

.kp-card-action:hover span {
  transform: translateX(2px);
}

.kp-overview-note {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 2px 0 4px;
  padding: 12px 15px;
  border: 1px dashed #d6ebe2;
  border-radius: 14px;
  background: #f8fcfa;
  color: #789286;
  font-size: 10px;
}

.kp-load-more {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 44px;
  padding: 18px 0 4px;
  color: #8aa397;
  font-size: 10px;
  letter-spacing: 0.04em;
}

.kp-footnote {
  max-width: 860px;
  margin: 27px auto 0;
  color: #96aaa0;
  font-size: 9px;
  line-height: 1.9;
  text-align: center;
}

.knowledge-page :deep(.el-drawer__body) {
  padding-top: 4px;
}

/* ===== AI 营养拆解抽屉 ===== */
:global(.dish-drawer-overlay) {
  background: rgba(8, 20, 16, 0.42) !important;
  backdrop-filter: blur(2px);
}

:global(.dish-detail-drawer.el-drawer) {
  overflow: hidden;
  border-radius: 24px 0 0 24px;
  background: #f8fbf9;
  box-shadow: -28px 0 70px rgba(7, 28, 20, 0.28), -2px 0 0 rgba(255, 255, 255, 0.5) inset;
}

:global(.dish-detail-drawer .el-drawer__body) {
  display: flex;
  min-height: 0;
  padding: 0;
}

.dish-sheet {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  min-height: 0;
  background: linear-gradient(180deg, #f4faf6 0%, #fbfcfb 34%, #ffffff 100%);
}

.dish-sheet-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 26px 26px 20px;
  border-bottom: 1px solid rgba(24, 74, 55, 0.08);
  background:
    radial-gradient(circle at 88% 0%, rgba(177, 226, 204, 0.52), transparent 42%),
    linear-gradient(135deg, #eff9f3 0%, #f8fcfa 72%);
}

.dish-sheet-head-copy {
  min-width: 0;
}

.dish-sheet-kicker {
  display: block;
  margin-bottom: 7px;
  color: #6f9686;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.dish-sheet-title {
  margin: 0;
  color: #102f23;
  font-size: clamp(25px, 3vw, 32px);
  font-weight: 850;
  line-height: 1.2;
  letter-spacing: -0.04em;
}

.dish-sheet-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 13px;
}

.dish-sheet-tag {
  display: inline-flex;
  align-items: center;
  padding: 5px 10px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 650;
  line-height: 1.3;
}

.dish-sheet-tag--green {
  border-color: #cfe9dd;
  background: #e9f8f0;
  color: #2c7659;
}

.dish-sheet-tag--blue {
  border-color: #d9e8f3;
  background: #eef7fc;
  color: #46758c;
}

.dish-sheet-close {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  padding: 0 0 2px;
  border: 1px solid rgba(22, 70, 52, 0.1);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.72);
  color: #6a8a7c;
  font-family: inherit;
  font-size: 23px;
  font-weight: 300;
  line-height: 1;
  cursor: pointer;
  transition: background 0.16s ease, color 0.16s ease, transform 0.16s ease;
}

.dish-sheet-close:hover {
  background: #ffffff;
  color: #1e6049;
  transform: rotate(3deg);
}

.dish-sheet-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 26px 24px;
  scrollbar-width: thin;
  scrollbar-color: #c7d7cf transparent;
}

.dish-sheet-scroll::-webkit-scrollbar {
  width: 7px;
}

.dish-sheet-scroll::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: #c7d7cf;
}

.dish-nutrition-status {
  margin: -2px 0 14px;
  padding: 8px 12px;
  border-radius: 10px;
  background: #eef8f2;
  color: #277154;
  font-size: 12px;
  line-height: 1.6;
}

.dish-nutrition-status.is-error {
  background: #fff2f0;
  color: #b23b32;
}

.dish-calorie-card {
  position: relative;
  overflow: hidden;
  padding: 22px 24px;
  border: 1px solid #d6ebdf;
  border-radius: 20px;
  background:
    linear-gradient(135deg, #e8f7ee 0%, #f3fbf6 55%, #ecf7f3 100%);
  box-shadow: 0 12px 30px rgba(35, 103, 73, 0.08);
}

.dish-calorie-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.dish-calorie-main strong {
  color: #143f2e;
  font-size: 42px;
  font-weight: 850;
  line-height: 1;
  letter-spacing: -0.055em;
}

.dish-calorie-main span {
  color: #5f8876;
  font-size: 11.5px;
  font-weight: 650;
}

.dish-calorie-card p {
  position: relative;
  z-index: 1;
  margin: 10px 0 0;
  color: #658576;
  font-size: 12px;
  line-height: 1.6;
}

.dish-calorie-glow {
  position: absolute;
  right: -34px;
  bottom: -48px;
  width: 170px;
  height: 170px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(112, 199, 157, 0.28), transparent 68%);
  pointer-events: none;
}

.dish-macro-section {
  margin-top: 24px;
}

.dish-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.dish-section-head strong {
  color: #173d2e;
  font-size: 13px;
  font-weight: 800;
}

.dish-section-head span {
  color: #91a69c;
  font-size: 10.5px;
}

.dish-macro-list {
  display: grid;
  gap: 13px;
  padding: 16px;
  border: 1px solid #e5efe9;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 18px rgba(24, 64, 48, 0.035);
}

.dish-macro-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 10px;
}

.dish-macro-name {
  color: #44685a;
  font-size: 12px;
  font-weight: 650;
}

.dish-macro-grams {
  color: #1d4837;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.dish-macro-percent {
  width: 32px;
  color: #9aafa5;
  font-size: 10.5px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.dish-macro-track {
  height: 6px;
  margin-top: 7px;
  overflow: hidden;
  border-radius: 999px;
  background: #edf3ef;
}

.dish-macro-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  transition: width 0.35s ease;
}

.dish-macro-fill--carbs {
  background: linear-gradient(90deg, #e7b85d, #d99a2b);
}

.dish-macro-fill--protein {
  background: linear-gradient(90deg, #63c59b, #2f9c72);
}

.dish-macro-fill--fat {
  background: linear-gradient(90deg, #e49a70, #d57848);
}

.dish-tip-card {
  margin-top: 18px;
  padding: 16px 17px;
  border: 1px solid #e5efe9;
  border-radius: 16px;
  background: #ffffff;
}

.dish-tip-title {
  color: #244d3c;
  font-size: 12px;
  font-weight: 800;
}

.dish-tip-card p {
  margin: 7px 0 0;
  color: #607d70;
  font-size: 12.5px;
  line-height: 1.8;
}

.dish-source-card {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-top: 14px;
  padding: 11px 3px;
  border-top: 1px dashed #e3ece7;
  color: #96a89f;
  font-size: 10.5px;
  line-height: 1.6;
}

.dish-source-card strong {
  max-width: 70%;
  color: #678174;
  font-weight: 500;
  text-align: right;
}

.dish-sheet-footer {
  flex: 0 0 auto;
  padding: 14px 26px 22px;
  border-top: 1px solid rgba(24, 74, 55, 0.08);
  background: rgba(255, 255, 255, 0.94);
  box-shadow: 0 -12px 28px rgba(24, 64, 48, 0.06);
  backdrop-filter: blur(8px);
}

.dish-sheet-add {
  width: 100%;
  min-height: 48px;
  padding: 0 20px;
  border: 0;
  border-radius: 14px;
  background: #0f6b52;
  color: #ffffff;
  font-family: inherit;
  font-size: 13.5px;
  font-weight: 750;
  letter-spacing: 0.01em;
  cursor: pointer;
  box-shadow: 0 10px 24px rgba(15, 107, 82, 0.28);
  transition: background 0.16s ease, transform 0.16s ease, box-shadow 0.16s ease;
}

.dish-sheet-add:hover {
  background: #0b5a45;
  box-shadow: 0 13px 28px rgba(15, 107, 82, 0.34);
  transform: translateY(-1px);
}

.dish-sheet-add:active {
  transform: translateY(0);
}



/* ===== RAG 轻量说明层：只解释能力，不把权重铺在主页面 ===== */
:global(.kp-rag-popover) {
  padding: 0 !important;
  overflow: hidden;
  border: 1px solid #dceee7 !important;
  border-radius: 16px !important;
  background: #ffffff !important;
  box-shadow: 0 24px 50px -28px rgba(8, 70, 55, 0.4) !important;
}

.kp-rag-panel {
  padding: 15px;
  background: linear-gradient(155deg, #ffffff 0%, #f5fcf9 100%);
}

.kp-rag-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.kp-rag-panel-head span {
  display: block;
  color: #86a297;
  font-size: 8px;
  font-weight: 750;
  letter-spacing: 0.1em;
}

.kp-rag-panel-head strong {
  display: block;
  margin-top: 2px;
  color: #1e503f;
  font-size: 14px;
  font-weight: 750;
}

.kp-rag-panel-head em {
  flex: 0 0 auto;
  padding: 4px 8px;
  border-radius: 999px;
  background: #eaf8f2;
  color: #1b8065;
  font-size: 9px;
  font-style: normal;
  white-space: nowrap;
}

.kp-rag-panel p {
  margin: 8px 0 10px;
  color: #708b7f;
  font-size: 10px;
  line-height: 1.7;
}

.kp-rag-channels {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.kp-rag-channels span {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 8px;
  border: 1px solid #e7f3ed;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.75);
}

.kp-rag-channels i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #34b18d;
}

.kp-rag-channels strong {
  color: #3d7460;
  font-size: 9px;
  font-weight: 700;
}

.kp-rag-channels small {
  margin-left: auto;
  color: #98aea3;
  font-size: 8px;
}

.kp-rag-panel footer {
  margin-top: 10px;
  padding-top: 9px;
  border-top: 1px solid #e8f3ee;
  color: #9aafa4;
  font-size: 8px;
  line-height: 1.6;
}

/* ===== 星图独立探索舱：深色只存在这一块 ===== */
.kp-galaxy-view {
  margin-top: 24px;
}

.kp-galaxy-bar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 10px;
  padding: 0 4px;
}

.kp-galaxy-title span {
  display: block;
  color: #59a18a;
  font-size: 8px;
  font-weight: 750;
  letter-spacing: 0.12em;
}

.kp-galaxy-title strong {
  display: block;
  margin-top: 2px;
  color: #1e4738;
  font-size: 17px;
  font-weight: 750;
  letter-spacing: -0.2px;
}

.kp-galaxy-meta {
  display: flex;
  align-items: center;
  gap: 9px;
  color: #829a8f;
  font-size: 9px;
}

.kp-galaxy-meta span + span {
  padding-left: 9px;
  border-left: 1px solid #dcece5;
}

.kp-galaxy-frame {
  position: relative;
  padding: 8px;
  border: 1px solid #dceee7;
  border-radius: 26px;
  background: linear-gradient(140deg, #f1fbf7 0%, #edf7fb 100%);
  box-shadow: 0 24px 50px -38px rgba(8, 70, 55, 0.5);
}

.kp-galaxy-loading {
  position: absolute;
  z-index: 12;
  inset: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  border-radius: 20px;
  background: rgba(6, 25, 30, 0.72);
  color: #b9e9da;
  font-size: 11px;
  letter-spacing: 0.04em;
  backdrop-filter: blur(7px);
}

.kp-galaxy-loader {
  width: 13px;
  height: 13px;
  border: 1.5px solid rgba(185, 233, 218, 0.25);
  border-top-color: #72e0bd;
  border-radius: 50%;
  animation: kp-galaxy-spin 0.8s linear infinite;
}

@keyframes kp-galaxy-spin {
  to {
    transform: rotate(360deg);
  }
}

.kp-galaxy-frame :deep(.kg-shell) {
  overflow: hidden;
  border: 0 !important;
  border-radius: 20px !important;
  box-shadow: none !important;
}

.kp-galaxy-frame :deep(.kg-stage) {
  height: min(66vh, 660px);
  min-height: 470px;
}

.kp-galaxy-frame :deep(.kg2d-shell) {
  overflow: hidden;
  border-radius: 20px !important;
}

/* ===== 响应式：桌面 4 列，中屏 3 列，平板 2 列，手机 1 列 ===== */
@media (max-width: 1366px) {
  /* 中等宽度下让轨道装饰让位给标题与总数卡，避免压字。 */
  .kp-orbit {
    display: none;
  }
}

@media (max-width: 1280px) {
  .kp-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

/* 三列时全库速览只放 3 张，避免每节第四个卡片单独掉到下一行。 */
@media (min-width: 961px) and (max-width: 1280px) {
  .kp-cards-view.is-overview .kp-card:nth-child(4) {
    display: none;
  }
}

@media (max-width: 960px) {
  .kp-hero {
    align-items: flex-start;
    flex-direction: column;
    gap: 18px;
  }

  .kp-hero-stats {
    flex-direction: row;
    align-items: stretch;
    width: 100%;
  }

  .kp-total-card {
    flex: 1;
    min-width: 0;
  }

  .kp-orbit {
    right: 18px;
    opacity: 0.38;
  }

  .kp-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 767px) {
  .knowledge-page {
    padding-bottom: 84px;
  }

  .kp-hero {
    min-height: 0;
    padding: 21px 19px;
    border-radius: 21px;
  }

  .kp-title {
    font-size: 27px;
  }

  .kp-subtitle {
    font-size: 12px;
  }

  .kp-orbit {
    display: none;
  }

  .kp-total-card {
    padding: 13px 15px;
  }

  .kp-total-number strong {
    font-size: 32px;
  }

  .kp-total-card small {
    white-space: normal;
  }

  .kp-controls {
    padding: 12px;
    border-radius: 18px;
  }

  .kp-search-row {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }

  .kp-rag-pill {
    justify-content: center;
    height: 40px;
    border-radius: 11px;
  }

  .kp-search-input :deep(.el-input__wrapper) {
    min-height: 46px;
    border-radius: 12px;
  }

  .kp-tabs {
    margin-top: 10px;
  }

  .kp-tab {
    padding: 7px 10px;
    font-size: 11px;
  }

  .kp-toolbar {
    align-items: flex-start;
    flex-direction: column;
    gap: 9px;
  }

  .kp-view-switch {
    width: 100%;
  }

  .kp-view-switch button {
    flex: 1;
    justify-content: center;
  }

  .kp-section-head {
    align-items: flex-start;
  }

  .kp-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }

  .kp-card {
    min-height: 250px;
  }

  .kp-card-title {
    font-size: 16px;
  }

  .kp-overview-note {
    align-items: flex-start;
    flex-direction: column;
    gap: 4px;
  }

  .kp-galaxy-bar {
    align-items: flex-start;
    flex-direction: column;
    gap: 5px;
  }

  .kp-galaxy-frame {
    padding: 5px;
    border-radius: 20px;
  }

  .kp-galaxy-frame :deep(.kg-stage) {
    height: 430px;
    min-height: 390px;
  }

  .kp-footnote {
    padding: 0 8px;
    font-size: 8px;
  }
}

/* ==========================================================================
   2026 国赛最终版：精选总览 / 高级知识卡片 / 明确双视图
   说明：旧样式保留在文件上半部分以兼容抽屉与星图，这里做最终视觉覆盖。
   ========================================================================== */

.knowledge-page {
  --kp-ink: #173d31;
  --kp-muted: #6f867b;
  --kp-line: #e2efe8;
  padding: 0 0 68px;
  color: var(--kp-ink);
}

/* ===== 吸顶紧凑工具条 ===== */
.kp-hub {
  position: sticky;
  top: 62px;
  z-index: 14;
  margin-bottom: 22px;
  overflow: hidden;
  border: 1px solid rgba(213, 232, 223, 0.95);
  border-radius: 22px;
  background:
    radial-gradient(circle at 8% -20%, rgba(145, 207, 181, 0.18), transparent 38%),
    linear-gradient(135deg, rgba(250, 254, 251, 0.97), rgba(243, 250, 246, 0.94));
  box-shadow:
    0 18px 42px -34px rgba(12, 76, 58, 0.45),
    0 1px 0 rgba(255, 255, 255, 0.9) inset;
  backdrop-filter: blur(18px);
}

.kp-hub-main {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 12px 18px 6px;
}

.kp-hub-brand {
  flex: 1 1 auto;
  min-width: 0;
}

.kp-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #3f9278;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.kp-hub-title-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px;
  margin-top: 3px;
}

.kp-hub-title {
  margin: 0;
  color: #123b2f;
  font-size: 28px;
  font-weight: 850;
  line-height: 1.15;
  letter-spacing: -0.9px;
}

.kp-published-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 24px;
  padding: 0 9px;
  border: 1px solid #cfe8db;
  border-radius: 999px;
  background: #eaf7ef;
  color: #376f5b;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.01em;
  white-space: nowrap;
}

.kp-published-badge strong {
  color: #156349;
  font-size: 14px;
  font-weight: 850;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.kp-sync-pill {
  height: 24px;
  padding: 0 8px;
  border-color: #dbece3;
  background: rgba(255, 255, 255, 0.66);
  color: #5d8372;
  font-size: 9px;
  font-weight: 650;
  letter-spacing: 0.01em;
}

.kp-sync-pill i {
  width: 5px;
  height: 5px;
  box-shadow: 0 0 0 3px rgba(30, 171, 130, 0.1);
}

.kp-hub-sub {
  max-width: 700px;
  margin: 2px 0 0;
  overflow: hidden;
  color: #789086;
  font-size: 10.5px;
  line-height: 1.55;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 视图切换：右上角，二选一 */
.kp-view-switch {
  flex: 0 0 auto;
  gap: 2px;
  padding: 3px;
  border: 1px solid #e0ede6;
  border-radius: 12px;
  background: rgba(237, 247, 241, 0.88);
  box-shadow: 0 8px 18px -16px rgba(8, 80, 60, 0.4);
}

.kp-view-switch button {
  gap: 5px;
  height: 31px;
  padding: 0 11px;
  border-radius: 9px;
  color: #628176;
  font-size: 10.5px;
  font-weight: 700;
}

.kp-view-switch button.is-active {
  background: #1f6d56;
  color: #ffffff;
  box-shadow: 0 9px 18px -13px rgba(9, 76, 56, 0.8);
}

.kp-view-switch button.is-active:hover {
  color: #ffffff;
}

.kp-switch-ico {
  font-size: 11px;
  line-height: 1;
  opacity: 0.9;
}

.kp-view-switch em {
  padding: 1px 5px;
  background: rgba(23, 155, 120, 0.12);
  color: #3d8a72;
  font-size: 8.5px;
  font-weight: 750;
}

.kp-view-switch button.is-active em {
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
}

/* 搜索 / RAG / 计数 */
.kp-hub-search-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 18px 7px;
}

.kp-search-input {
  flex: 1 1 auto;
  min-width: 0;
}

.kp-search-input :deep(.el-input__wrapper) {
  min-height: 38px;
  padding: 0 12px;
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 0 0 1px #dfede6 inset !important;
}

.kp-search-input :deep(.el-input__wrapper:hover) {
  background: #ffffff;
  box-shadow: 0 0 0 1px #c9e4d8 inset !important;
}

.kp-search-input :deep(.el-input__wrapper.is-focus) {
  background: #ffffff;
  box-shadow: 0 0 0 2px rgba(31, 132, 101, 0.18) inset !important;
}

.kp-search-input :deep(.el-input__inner) {
  color: #214b3b;
  font-size: 12px;
}

.kp-search-input :deep(.el-input__inner::placeholder) {
  color: #94a99f;
}

.kp-search-input :deep(.el-input__prefix) {
  color: #6b9a88;
}

.kp-rag-pill {
  height: 38px;
  padding: 0 11px;
  border-radius: 11px;
  background: rgba(238, 249, 243, 0.9);
  font-size: 10px;
}

.kp-rag-pill small {
  font-size: 8.5px;
}

.kp-count-note,
.kp-search-hit {
  flex: 0 0 auto;
  color: #7f988c;
  font-size: 9.5px;
  font-weight: 600;
  white-space: nowrap;
}

.kp-count-note strong,
.kp-search-hit strong {
  color: #226a51;
  font-size: 11px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}

.kp-search-hit {
  padding: 5px 9px;
  border: 1px solid #dcece4;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.7);
  color: #557969;
}

/* 分类胶囊：低饱和小面积分类色 */
.kp-hub-category-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 18px 9px;
}

.kp-tabs {
  flex: 1 1 auto;
  gap: 4px;
  margin-top: 0;
  padding: 3px;
  border: 1px solid #e7f1ec;
  border-radius: 12px;
  background: rgba(242, 249, 245, 0.82);
}

.kp-tab {
  gap: 5px;
  height: 29px;
  padding: 0 10px;
  border-radius: 8px;
  color: #668176;
  font-size: 10.5px;
  font-weight: 680;
}

.kp-tab:hover {
  color: #2b6b55;
  background: rgba(255, 255, 255, 0.55);
}

.kp-tab.is-active {
  background: var(--tab-soft, #eaf7f0);
  color: var(--tab-ink, #1c624b);
  box-shadow: 0 6px 14px -12px rgba(8, 80, 60, 0.48);
}

.kp-tab.is-all.is-active {
  background: #1f6d56;
  color: #ffffff;
}

.kp-tab em {
  padding: 1px 5px;
  border-radius: 999px;
  background: rgba(25, 80, 60, 0.055);
  color: #648477;
  font-size: 8.5px;
  font-weight: 750;
}

.kp-tab.is-active em {
  background: rgba(255, 255, 255, 0.68);
  color: var(--tab-ink, #1c624b);
}

.kp-tab.is-all.is-active em {
  background: rgba(255, 255, 255, 0.17);
  color: #ffffff;
}

.kp-tab--dish {
  --tab-soft: #eaf7ef;
  --tab-ink: #2f7058;
}

.kp-tab--ingredient {
  --tab-soft: #eaf5f7;
  --tab-ink: #336f7f;
}

.kp-tab--additive {
  --tab-soft: #fdf0e9;
  --tab-ink: #925d43;
}

.kp-tab--nutrition {
  --tab-soft: #f2eef9;
  --tab-ink: #6c5a8e;
}

.kp-tab--safety {
  --tab-soft: #edf4fb;
  --tab-ink: #426f92;
}

.kp-tab--label_rule {
  --tab-soft: #fcf2e5;
  --tab-ink: #8a652d;
}

.kp-count-rule {
  flex: 0 0 auto;
  color: #93a79d;
  font-size: 9px;
  font-weight: 600;
  white-space: nowrap;
}

/* ===== 卡片视图与精选分区 ===== */
.kp-cards-view {
  margin-top: 4px;
}

.kp-collection {
  --section: #5b9f82;
  --section-soft: #eaf7ef;
  --section-ink: #2f7058;
}

.kp-collection + .kp-collection {
  margin-top: 26px;
  padding-top: 24px;
  border-top: 1px solid #e1eee7;
}

.kp-collection--dish {
  --section: #64a184;
  --section-soft: #eaf7ef;
  --section-ink: #2f7058;
}

.kp-collection--ingredient {
  --section: #5f9aa9;
  --section-soft: #eaf5f7;
  --section-ink: #336f7f;
}

.kp-collection--additive {
  --section: #c28468;
  --section-soft: #fdf0e9;
  --section-ink: #925d43;
}

.kp-collection--nutrition {
  --section: #8977ac;
  --section-soft: #f2eef9;
  --section-ink: #6c5a8e;
}

.kp-collection--safety {
  --section: #7298ba;
  --section-soft: #edf4fb;
  --section-ink: #426f92;
}

.kp-collection--label_rule {
  --section: #c69a5c;
  --section-soft: #fcf2e5;
  --section-ink: #8a652d;
}

.kp-collection-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 12px;
}

.kp-collection-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.kp-collection-dot {
  display: inline-block;
  flex: 0 0 auto;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--section);
  box-shadow: 0 0 0 4px var(--section-soft);
}

.kp-collection-heading h2 {
  margin: 0;
  color: #234b3b;
  font-size: 17px;
  font-weight: 800;
  line-height: 1.35;
  letter-spacing: -0.25px;
}

.kp-collection-count {
  padding: 2px 7px;
  border: 1px solid #e3efe8;
  border-radius: 999px;
  background: #f7fbf9;
  color: #7e978b;
  font-size: 9px;
  font-weight: 650;
  white-space: nowrap;
}

.kp-collection-featured {
  padding: 2px 7px;
  border-radius: 5px;
  background: var(--section-soft);
  color: var(--section-ink);
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}

.kp-collection-side {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.kp-collection-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 0;
  border: 0;
  background: transparent;
  color: var(--section-ink);
  font-size: 10.5px;
  font-weight: 750;
  cursor: pointer;
  transition: color 0.16s ease;
}

.kp-collection-link span {
  font-size: 12px;
  transition: transform 0.16s ease;
}

.kp-collection-link:hover {
  color: var(--section);
}

.kp-collection-link:hover span {
  transform: translateX(2px);
}

.kp-collection-mode,
.kp-collection-hit {
  color: #94a79d;
  font-size: 9px;
  font-weight: 600;
  white-space: nowrap;
}

.kp-collection-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  align-items: stretch;
}

/* ===== 统一高级知识卡片 ===== */
.kp-kb-card {
  --accent: #5b9f82;
  --tint: #ecf7f1;
  --ink: #2d6c53;
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 322px;
  padding: 14px 15px 13px;
  overflow: hidden;
  border: 1px solid rgba(211, 230, 220, 0.9);
  border-radius: 18px;
  background:
    linear-gradient(155deg, rgba(255, 255, 255, 0.97) 0%, rgba(247, 252, 249, 0.91) 68%, rgba(241, 249, 245, 0.9) 100%);
  box-shadow:
    0 14px 30px -27px rgba(11, 73, 56, 0.45),
    0 1px 0 rgba(255, 255, 255, 0.95) inset;
  backdrop-filter: blur(10px);
  cursor: pointer;
  transition:
    transform 0.2s ease,
    border-color 0.2s ease,
    box-shadow 0.2s ease;
}

.kp-kb-card::after {
  position: absolute;
  top: -52px;
  right: -48px;
  width: 126px;
  height: 126px;
  border-radius: 50%;
  background: radial-gradient(circle, var(--tint), transparent 66%);
  opacity: 0.68;
  content: "";
  pointer-events: none;
}

.kp-kb-card:hover {
  border-color: rgba(180, 216, 200, 0.95);
  box-shadow:
    0 22px 40px -31px rgba(11, 73, 56, 0.55),
    0 1px 0 rgba(255, 255, 255, 0.98) inset;
  transform: translateY(-3px);
}

.kp-kb-card:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.kp-kb-card--dish {
  --accent: #64a184;
  --tint: #eaf7ef;
  --ink: #2f7058;
}

.kp-kb-card--ingredient {
  --accent: #5f9aa9;
  --tint: #eaf5f7;
  --ink: #336f7f;
}

.kp-kb-card--additive {
  --accent: #c28468;
  --tint: #fdf0e9;
  --ink: #925d43;
}

.kp-kb-card--nutrition {
  --accent: #8977ac;
  --tint: #f2eef9;
  --ink: #6c5a8e;
}

.kp-kb-card--safety {
  --accent: #7298ba;
  --tint: #edf4fb;
  --ink: #426f92;
}

.kp-kb-card--label_rule {
  --accent: #c69a5c;
  --tint: #fcf2e5;
  --ink: #8a652d;
}

.kp-kb-accent {
  position: absolute;
  top: 0;
  left: 0;
  width: 62px;
  height: 3px;
  border-radius: 0 0 4px 0;
  background: var(--accent);
  opacity: 0.82;
}

.kp-kb-head {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-height: 21px;
  margin-bottom: 7px;
}

.kp-kb-category {
  display: inline-flex;
  align-items: center;
  height: 19px;
  padding: 0 7px;
  border-radius: 6px;
  background: var(--tint);
  color: var(--ink);
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

.kp-kb-source {
  max-width: 58%;
  overflow: hidden;
  padding: 2px 6px;
  border: 1px solid #e4eee8;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.68);
  color: #7e968b;
  font-size: 8.5px;
  font-weight: 650;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-kb-title {
  position: relative;
  z-index: 1;
  display: -webkit-box;
  min-height: 2.7em;
  margin: 0 0 7px;
  overflow: hidden;
  color: #153c2e;
  font-size: 16px;
  font-weight: 780;
  line-height: 1.34;
  letter-spacing: -0.2px;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.kp-kb-energy {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: baseline;
  gap: 5px;
  min-height: 45px;
  margin: 0 0 4px;
}

.kp-kb-energy strong {
  color: var(--ink);
  font-size: 36px;
  font-weight: 850;
  line-height: 1;
  letter-spacing: -1.4px;
  font-variant-numeric: tabular-nums;
}

.kp-kb-energy > span {
  color: #668477;
  font-size: 10px;
  font-weight: 700;
}

.kp-kb-energy small {
  margin-left: 1px;
  color: #9aafa5;
  font-size: 8px;
  font-weight: 550;
}

.kp-kb-energy.is-pending strong {
  color: #a9bbb2;
}

.kp-kb-macros {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  min-height: 23px;
  margin-bottom: 7px;
}

.kp-kb-macro {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 6px;
  border-radius: 5px;
  font-size: 9px;
  font-weight: 550;
  line-height: 1.5;
  white-space: nowrap;
}

.kp-kb-macro b {
  font-size: 9.5px;
  font-weight: 760;
}

.kp-kb-macro--carbs {
  background: #edf6fa;
  color: #3f7f95;
}

.kp-kb-macro--protein {
  background: #eaf7f0;
  color: #2c745b;
}

.kp-kb-macro--fat {
  background: #fdf3e8;
  color: #96663a;
}

.kp-kb-macros-empty {
  display: flex;
  align-items: center;
  min-height: 23px;
  margin-bottom: 7px;
  color: #9cafA5;
  font-size: 9px;
}

.kp-kb-scope {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 24px;
  margin: 0 0 7px;
  padding: 3px 8px;
  border: 1px solid #edf4f0;
  border-radius: 6px;
  background: rgba(248, 252, 250, 0.86);
}

.kp-kb-scope span {
  flex: 0 0 auto;
  color: #93a79c;
  font-size: 8.5px;
  font-weight: 650;
}

.kp-kb-scope b {
  min-width: 0;
  overflow: hidden;
  color: #5f7d6e;
  font-size: 9.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-kb-summary {
  display: -webkit-box;
  min-height: 3.4em;
  margin: 0 0 9px;
  overflow: hidden;
  color: #657f73;
  font-size: 11.5px;
  line-height: 1.65;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.kp-kb-keywords {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 20px;
  margin: 0 0 5px;
  overflow: hidden;
}

.kp-kb-keywords span {
  max-width: 33%;
  overflow: hidden;
  padding: 2px 6px;
  border-radius: 5px;
  background: #f1f8f4;
  color: #6d897b;
  font-size: 8.5px;
  font-weight: 600;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-kb-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 7px;
  min-height: 16px;
  margin: 0 0 7px;
  color: #9aada2;
  font-size: 8px;
  line-height: 1.45;
}

.kp-kb-source-type {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kp-kb-source-type b {
  margin-left: 2px;
  color: #748d80;
  font-weight: 650;
}

.kp-kb-verified {
  flex: 0 0 auto;
  color: #7f9a8d;
  font-weight: 650;
  white-space: nowrap;
}

.kp-kb-foot {
  display: flex;
  align-items: flex-end;
  margin-top: auto;
  padding-top: 9px;
  border-top: 1px solid #edf4f0;
}

.kp-kb-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  height: 36px;
  padding: 0 10px;
  border: 0;
  border-radius: 9px;
  background: #1f6d56;
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 750;
  white-space: nowrap;
  cursor: pointer;
  transition: background-color 0.18s ease, transform 0.18s ease;
}

.kp-kb-action span {
  font-size: 12px;
  transition: transform 0.18s ease;
}

.kp-kb-action:hover {
  background: #195b49;
}

.kp-kb-action:hover span {
  transform: translateX(2px);
}

/* 分区底部说明 */
.kp-overview-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 18px;
  margin: 27px 0 0;
  padding: 13px 16px;
  border-top: 1px dashed #dcebe3;
  color: #91a59a;
  font-size: 9px;
  line-height: 1.7;
}

.kp-overview-foot span:last-child {
  color: #7b9588;
  font-weight: 650;
  text-align: right;
}

/* 加载骨架 */
.kp-skeleton-grid {
  margin-top: 6px;
}

.kp-card-skeleton {
  height: 322px;
  border: 1px solid #edf6f1;
  border-radius: 18px;
  background: linear-gradient(100deg, #f3faf6 20%, #e8f5ee 40%, #f3faf6 60%);
  background-size: 220% 100%;
  animation: kp-shimmer 1.4s ease-in-out infinite;
}

/* ===== 星图视图：独立关系探索，不与卡片上下堆叠 ===== */
.kp-galaxy-view {
  margin-top: 4px;
}

.kp-galaxy-bar {
  border-radius: 18px 18px 0 0;
}

.kp-galaxy-frame {
  border-radius: 0 0 22px 22px;
}

/* ===== 响应式 ===== */
@media (max-width: 1180px) {
  .kp-collection-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .kp-kb-card {
    min-height: 306px;
  }

  .kp-card-skeleton {
    height: 306px;
  }
}

@media (max-width: 900px) {
  .knowledge-page {
    padding-right: 12px;
    padding-left: 12px;
  }

  .kp-hub-main {
    flex-wrap: nowrap;
    gap: 9px;
    padding: 13px 15px 8px;
  }

  .kp-hub-brand {
    flex: 1 1 0;
    min-width: 0;
  }

  .kp-hub-sub {
    white-space: normal;
  }

  .kp-view-switch {
    order: 0;
  }

  .kp-hub-search-row {
    padding: 0 15px 8px;
  }

  .kp-hub-category-row {
    align-items: stretch;
    flex-direction: column;
    gap: 5px;
    padding: 0 15px 10px;
  }

  .kp-count-rule {
    display: none;
  }

  .kp-count-note {
    margin-left: auto;
  }
}

@media (max-width: 620px) {
  .kp-hub {
    top: 56px;
    margin-bottom: 15px;
    border-radius: 17px;
  }

  .kp-hub-main {
    flex-wrap: wrap;
    gap: 7px;
    padding: 11px 12px 7px;
  }

  .kp-hub-brand {
    flex: 1 1 100%;
  }

  .kp-hub-title {
    font-size: 22px;
    letter-spacing: -0.6px;
  }

  .kp-published-badge {
    height: 22px;
    padding: 0 7px;
    font-size: 8.5px;
  }

  .kp-published-badge strong {
    font-size: 12px;
  }

  .kp-sync-pill {
    height: 22px;
    padding: 0 6px;
    font-size: 8px;
  }

  .kp-hub-sub {
    display: none;
  }

  .kp-view-switch {
    display: grid;
    width: 100%;
    grid-template-columns: 1fr 1fr;
  }

  .kp-view-switch button {
    justify-content: center;
    height: 30px;
    font-size: 10px;
  }

  .kp-hub-search-row {
    flex-wrap: wrap;
    gap: 6px;
    padding: 0 12px 7px;
  }

  .kp-search-input {
    flex: 1 1 0;
    width: 0;
    min-width: 0;
  }

  .kp-search-input :deep(.el-input__wrapper) {
    min-height: 36px;
  }

  .kp-rag-pill {
    height: 34px;
    font-size: 9.5px;
  }

  .kp-rag-pill small {
    display: none;
  }

  .kp-count-note {
    display: none;
  }

  .kp-search-hit {
    margin-left: auto;
    font-size: 8.5px;
  }

  .kp-hub-category-row {
    padding: 0 12px 9px;
  }

  .kp-tabs {
    width: 100%;
  }

  .kp-tab {
    height: 28px;
    padding: 0 8px;
    font-size: 9.5px;
  }

  .kp-tab em {
    font-size: 8px;
  }

  .kp-collection + .kp-collection {
    margin-top: 20px;
    padding-top: 18px;
  }

  .kp-collection-head {
    align-items: flex-start;
    gap: 8px;
  }

  .kp-collection-heading {
    gap: 6px;
    row-gap: 4px;
  }

  .kp-collection-heading h2 {
    font-size: 15px;
  }

  .kp-collection-count,
  .kp-collection-featured {
    font-size: 8px;
  }

  .kp-collection-side {
    gap: 4px;
    padding-top: 1px;
  }

  .kp-collection-link {
    font-size: 9.5px;
  }

  .kp-collection-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }

  .kp-kb-card {
    min-height: 260px;
    padding: 13px 13px 12px;
  }

  .kp-kb-title {
    min-height: 0;
    font-size: 15.5px;
  }

  .kp-kb-energy {
    min-height: 41px;
  }

  .kp-kb-energy strong {
    font-size: 33px;
  }

  .kp-kb-summary {
    min-height: 3.3em;
    font-size: 11px;
  }

  .kp-kb-action {
    height: 35px;
  }

  .kp-overview-foot {
    align-items: flex-start;
    flex-direction: column;
    gap: 4px;
    margin-top: 20px;
    padding: 12px 8px;
  }

  .kp-overview-foot span:last-child {
    text-align: left;
  }

  .kp-card-skeleton {
    height: 286px;
  }

  .kp-galaxy-bar {
    padding: 12px 13px;
  }

  .kp-galaxy-title strong {
    font-size: 14px;
  }

  .kp-galaxy-meta {
    font-size: 9px;
  }
}

</style>
