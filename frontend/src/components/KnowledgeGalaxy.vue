<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { CSS2DObject, CSS2DRenderer } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import KnowledgeGalaxy2D from '@/components/KnowledgeGalaxy2D.vue'

type GalaxyKind = 'knowledge' | 'dish'
type NodeType = 'core' | 'category' | 'entry' | 'source'
type GalaxyItem = {
  key: string
  title: string
  category: string
  categoryLabel: string
  kind: GalaxyKind
  entryId?: number
  summary?: string
  sourceName?: string
  version?: string
  calories?: number
  protein?: number
  fat?: number
  carbs?: number
}

const props = withDefaults(
  defineProps<{
    items: GalaxyItem[]
    query?: string
    profileText?: string
    /** 全库已发布知识总数；与已加载条目使用同一口径展示。 */
    total?: number
  }>(),
  {
    query: '',
    profileText: '',
    total: 0,
  },
)

const emit = defineEmits<{
  (event: 'open', item: GalaxyItem): void
  (event: 'ask', item: GalaxyItem): void
}>()

const CATEGORY_META: Record<string, { label: string; short: string; color: number; summary: string }> = {
  dish: {
    label: '常见菜品',
    short: '菜品',
    color: 0x2fd6b2,
    summary: '常见菜品营养与做法参考，按常见份量估算热量与三大营养素。',
  },
  ingredient: {
    label: '常见配料',
    short: '配料',
    color: 0x4c9de0,
    summary: '配料的作用、使用场景与标签识别提示，帮助理解配料表。',
  },
  additive: {
    label: '食品添加剂',
    short: '添加剂',
    color: 0xffa97f,
    summary: '对照 GB 2760 说明添加剂功能、使用范围与消费提示。',
  },
  nutrition: {
    label: '营养术语',
    short: '营养',
    color: 0xf0c96d,
    summary: '解释 NRV、能量单位、钠、糖、反式脂肪等营养标签术语。',
  },
  label_rule: {
    label: '标签与核查规则',
    short: '标签规则',
    color: 0xa99bff,
    summary: '预包装食品标签、配料标示和营养标签的辅助核查规则。',
  },
  safety: {
    label: '食安科普',
    short: '食安科普',
    color: 0x86d8c2,
    summary: '日常食品安全、储存、加热与高风险食品的科普通识。',
  },
}

const CATEGORY_KEYS = Object.keys(CATEGORY_META)
// 六类节点等角排布，但把条目数最多的两类放到对径位置，避免 55 条菜品
// 和 25 条配料挤在同一侧、另一侧只剩零星叶节点。空分类自然留在侧后方。
const CATEGORY_SLOT_PATTERN = [0, 3, 1, 4, 2, 5]
const categorySlotKeys = computed(() => {
  const counts = new Map<string, number>(CATEGORY_KEYS.map((key) => [key, 0]))
  props.items.forEach((item) => counts.set(item.category, (counts.get(item.category) || 0) + 1))
  const ranked = [...CATEGORY_KEYS].sort((a, b) => {
    const diff = (counts.get(b) || 0) - (counts.get(a) || 0)
    return diff !== 0 ? diff : CATEGORY_KEYS.indexOf(a) - CATEGORY_KEYS.indexOf(b)
  })
  const slots: string[] = []
  ranked.forEach((key, index) => {
    slots[CATEGORY_SLOT_PATTERN[index] ?? index] = key
  })
  return slots
})

/** 外层权威来源节点固定不动，不随分类切片或搜索改变。 */
const SOURCES = [
  { id: 'gb2760', label: 'GB 2760', full: 'GB 2760 食品添加剂使用标准', category: 'additive' },
  { id: 'gb28050', label: 'GB 28050', full: 'GB 28050 预包装食品营养标签通则', category: 'nutrition' },
  { id: 'gb7718', label: 'GB 7718', full: 'GB 7718 预包装食品标签通则', category: 'label_rule' },
  { id: 'food-table', label: '食物成分表', full: '《中国食物成分表》', category: 'dish' },
  { id: 'who', label: 'WHO', full: '世界卫生组织食安与营养资料', category: 'safety' },
]

interface LabelParts {
  object: any
  anchor: HTMLDivElement
  body: HTMLSpanElement
}

interface GalaxyNode {
  type: NodeType
  key: string
  label: string
  fullLabel: string
  color: number
  /** 节点本体半径，用于标签避让时保护核心球不被文字盖住。 */
  size: number
  group: any
  mesh: any
  halo: any
  labelObject: any
  labelEl: HTMLDivElement
  labelBody: HTMLSpanElement
  item?: GalaxyItem
  parentKey?: string
  rings?: any[]
  /** 节点光晕的屏幕投影半径，用于相机适配和标签安全区计算。 */
  visualRadius: number
}

interface FlowLink {
  fromKey: string
  toKey: string
  curve: any
  line: any
  flow: any
  baseOpacity: number
}

const shell = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const focusLabel = ref('')
const hover = ref<GalaxyNode | null>(null)
const selectedType = ref<'category' | 'entry' | 'source' | null>(null)
const selectedKey = ref<string | null>(null)
const webgl = ref(true)
const isFullscreen = ref(false)
const fallbackFullscreen = ref(false)
const fullscreenActive = computed(() => isFullscreen.value || fallbackFullscreen.value)

const queryActive = computed(() => Boolean(props.query.trim()))
// 「居中全景」只清除星系里的搜索高亮，不破坏父组件搜索框；再次输入 / 修改关键词时自动恢复高亮。
const searchSuppressed = ref(false)
const searchHighlightActive = computed(() => queryActive.value && !searchSuppressed.value)
const normalizedQuery = computed(() => props.query.trim().toLowerCase())
const leafCount = computed(() => props.items.length)
/** 右上角、左下角与页面顶部共用同一“已发布”口径，不再显示“已加载 X / 总计 Y”。 */
const totalCount = computed(() => Math.max(leafCount.value, Math.round(props.total || 0)))
const loadedSummary = computed(() => `共 ${totalCount.value} 个节点`)

function colorHex(color: number) {
  return `#${color.toString(16).padStart(6, '0')}`
}

function colorRgb(color: number) {
  return `${(color >> 16) & 255}, ${(color >> 8) & 255}, ${color & 255}`
}

function sourceForCategory(category: string) {
  return SOURCES.find((source) => source.category === category) || null
}

function itemMatches(item: GalaxyItem) {
  if (!normalizedQuery.value) return true
  const text = `${item.title} ${item.categoryLabel} ${item.summary || ''} ${item.sourceName || ''}`.toLowerCase()
  return text.includes(normalizedQuery.value)
}

const queryMatchCount = computed(() => (queryActive.value ? props.items.filter(itemMatches).length : 0))

const selectedItem = computed(() =>
  selectedType.value === 'entry' ? props.items.find((item) => item.key === selectedKey.value) || null : null,
)
const selectedCategory = computed(() => (selectedType.value === 'category' ? selectedKey.value : null))
const selectedSource = computed(() =>
  selectedType.value === 'source' ? SOURCES.find((source) => source.id === selectedKey.value) || null : null,
)
const selectedAccent = computed(() => {
  if (selectedType.value === 'category' && selectedCategory.value) {
    return CATEGORY_META[selectedCategory.value]?.color ?? 0x45d9e8
  }
  if (selectedType.value === 'entry' && selectedItem.value) {
    return CATEGORY_META[selectedItem.value.category]?.color ?? 0x45d9e8
  }
  return 0x45d9e8
})
const selectedAccentStyle = computed(() => ({
  '--kg-accent': colorHex(selectedAccent.value),
  '--kg-accent-rgb': colorRgb(selectedAccent.value),
}))
const categoryButtons = computed(() =>
  CATEGORY_KEYS.map((key) => ({
    key,
    label: CATEGORY_META[key].label,
    color: CATEGORY_META[key].color,
    hex: colorHex(CATEGORY_META[key].color),
    rgb: colorRgb(CATEGORY_META[key].color),
  })),
)
const categoryEntries = computed(() => {
  const category = selectedCategory.value
  if (!category) return []
  return props.items.filter((item) => item.category === category)
})
const sourceEntries = computed(() => {
  const source = selectedSource.value
  if (!source) return []
  return props.items.filter((item) => item.category === source.category).slice(0, 10)
})
const categoryInfo = computed(() =>
  selectedCategory.value ? CATEGORY_META[selectedCategory.value] || null : null,
)

function aiBreakdown(item: GalaxyItem) {
  if (item.kind === 'dish') {
    const parts = [item.summary || '按常见做法估算，实际热量随用油和份量变化。']
    if (item.calories) parts.push(`每 100g 约 ${Math.round(item.calories)} kcal。`)
    return parts.join(' ')
  }
  if (item.category === 'additive') {
    return `${item.summary || '按 GB 2760 核对使用范围。'} 阅读标签时关注具体名称、使用范围和同类添加剂叠加。`
  }
  if (item.category === 'nutrition') {
    return `${item.summary || '营养标签中的营养素参考值用于帮助理解摄入占比。'} 结合每日总能量与个人目标综合判断。`
  }
  return item.summary || '结合来源标准与健康画像进行证据约束式解读。'
}

const selectedTrace = computed(() => {
  const item = selectedItem.value
  if (!item) return []
  return [
    {
      label: '权威来源',
      text:
        item.sourceName ||
        sourceForCategory(item.category)?.full ||
        '平台知识库',
    },
    { label: '分类分支', text: item.categoryLabel },
    { label: '知识条目', text: item.title },
    {
      label: '配料 / 风险',
      text:
        item.category === 'additive'
          ? 'GB 2760 使用范围与限量核查'
          : item.summary || item.categoryLabel,
    },
    { label: '健康画像', text: props.profileText || '尚未同步健康画像' },
    { label: 'AI 解读', text: aiBreakdown(item) },
  ]
})

const categoryAiBreakdown = computed(() => {
  const info = categoryInfo.value
  if (!info) return ''
  const count = categoryEntries.value.length
  const source = sourceForCategory(selectedCategory.value || '')
  const first = categoryEntries.value[0]
  return `当前已展开 ${count} 条「${info.label}」知识，${source ? `以 ${source.full} 为主要溯源依据` : '来自平台知识库'}。${
    first ? `例如「${first.title}」：${first.summary || '可点开查看完整摘要与来源。'}` : '该分类暂未加载条目。'
  }`
})

/** 分类不是“终点”：右侧同时给出分类溯源链，方便判断这批知识来自哪条标准。 */
const categoryTrace = computed(() => {
  const category = selectedCategory.value
  const info = categoryInfo.value
  if (!category || !info) return []
  const source = sourceForCategory(category)
  return [
    { label: '星系核心', text: '智膳智库 · 统一知识入口' },
    { label: '分类分支', text: info.label },
    { label: '分类节点数', text: `${categoryEntries.value.length} 个` },
    { label: '权威来源', text: source?.full || '平台知识库' },
    { label: 'AI 解读', text: categoryAiBreakdown.value },
  ]
})

const sourceAiBreakdown = computed(() => {
  const source = selectedSource.value
  if (!source) return ''
  const category = CATEGORY_META[source.category]
  return `${source.full} 作用于「${category?.label || source.category}」分支。${
    category?.summary || ''
  } 当前包含 ${sourceEntries.value.length} 个节点，可继续点击条目查看溯源链与 AI 解读。`
})

const sourceTrace = computed(() => {
  const source = selectedSource.value
  if (!source) return []
  const category = CATEGORY_META[source.category]
  return [
    { label: '权威来源', text: source.full },
    { label: '对应分类', text: category?.label || source.category },
    { label: '来源节点数', text: `${sourceEntries.value.length} 个` },
    { label: 'AI 解读', text: sourceAiBreakdown.value },
  ]
})

let glowTexture: any = null
let coreMaterial: any = null
const coreRings: any[] = []
let renderer: any = null
let labelRenderer: any = null
let scene: any = null
let galaxyRoot: any = null
let camera: any = null
let controls: any = null
let raf = 0
let inView = true
let pageVisible = true
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let interactive: any[] = []
let cleanupListeners: Array<() => void> = []
const nodes: GalaxyNode[] = []
const nodeByKey = new Map<string, GalaxyNode>()
const links: FlowLink[] = []
let selectedNode: GalaxyNode | null = null
let hoveredNode: GalaxyNode | null = null
let cameraGoalActive = false
const HOME_DIRECTION = new THREE.Vector3(0, 0.235, 1).normalize()
const homeCamera = new THREE.Vector3(0, 3.35, 13.6)
const homeTarget = new THREE.Vector3(0, 0, 0)
const galaxyCenter = new THREE.Vector3(0, 0, 0)
let galaxyRadius = 8
let homeDistance = 24
const cameraGoal = homeCamera.clone()
const targetGoal = homeTarget.clone()
// 星云在画布中占“可用区域”的目标比例。可用区域先扣掉标签安全边距，
// 再以节点真实投影包围盒（而不是 AABB 球的直径）来适配，避免星云只占中间一小团。
// 国赛视觉口径：星云在扣除标签安全边距后的可用区域中占 60%～70%。
// 0.73 比旧版 0.64 约拉近 15%，同时保留外圈来源标签的呼吸空间。
const FIT_TARGET_FILL = 0.73
const FIT_PADDING = 22
const FIT_MIN_DISTANCE = 3.4
const FIT_MAX_DISTANCE = 300
let fitSamples: any[] = []
let fitCamera: any = null
let viewportFitTimer = 0
// 退出全屏后希望回到默认全景朝向（与初始/重置一致）；窗口缩放仍保留当前朝向。
let homeFitOnNextViewport = false
let rescaleViewport: (() => void) | null = null
let fullscreenFitTimer = 0
const clockStart = typeof performance !== 'undefined' ? performance.now() : 0

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

// ---------- 确定性星系布局 ----------
// 不使用无约束力导向或 Math.random 摆放知识节点：
//   · 6 个分类节点固定在内圈，角度由分类索引决定；
//   · 36 个叶节点按 Fibonacci 球面低差异序列落入六个带轻微扭转的球面扇区；
//   · 5 个权威来源固定在半径更大的外圈 HUD 轨道上；
//   · 所有坐标都以核心 (0,0,0) 为原点，刷新、搜索、重进页面都是同一张星图。
// 这样既能铺满画面，也能保证任何视口下都不会出现「全部挤到右下角」。
const GALAXY = { rx: 7.15, ry: 4.95, rz: 5.15 }
const CATEGORY_RADIUS = 3.05
const CATEGORY_TILT = 0.68
const SOURCE_RADIUS = 8.1
const SOURCE_RING_Y = -0.14

function fract(value: number) {
  return value - Math.floor(value)
}

function categoryAngle(index: number, total = CATEGORY_KEYS.length) {
  return (index / total) * Math.PI * 2
}

/** 内圈沿 x 轴倾斜 39°：六个分类在初始视角中呈近似正圆，不再压成一条扁平线。 */
function categoryPosition(index: number, total = CATEGORY_KEYS.length) {
  const angle = categoryAngle(index, total)
  return new THREE.Vector3(
    Math.cos(angle) * CATEGORY_RADIUS,
    -Math.sin(angle) * CATEGORY_RADIUS * Math.sin(CATEGORY_TILT),
    Math.sin(angle) * CATEGORY_RADIUS * Math.cos(CATEGORY_TILT),
  )
}

function sourcePosition(index: number) {
  const angle = categoryAngle(index, SOURCES.length) + 0.35
  return new THREE.Vector3(
    Math.cos(angle) * SOURCE_RADIUS,
    SOURCE_RING_Y + Math.sin(angle * 2) * 0.3,
    Math.sin(angle) * SOURCE_RADIUS,
  )
}

/**
 * 叶节点使用球面 Fibonacci 分布，再按分类切成六个球面扇区。
 * phi 从 0 到 π 覆盖上下两极，theta 在扇区内做黄金比例偏移；
 * 因此六个分类不会各自缩成一条平面旋臂，而是共同撑起一个饱满的球形星云。
 */
function leafPosition(categoryIndex: number, index: number, total: number) {
  const count = Math.max(total, 1)
  const u = (index + 0.5) / count
  const phi = Math.acos(1 - 2 * u)
  const v = fract((index + 1) * 0.61803398875 + categoryIndex * 0.271828)
  const band = (Math.PI * 2) / CATEGORY_KEYS.length
  const radial = 0.57 + 0.41 * Math.sqrt(fract((index + 1) * 0.754877666 + categoryIndex * 0.31415))
  // 扇区随半径轻微扭转，形成六条旋臂；叶子仍落在同一层球壳里，不会跑成平面。
  const theta =
    categoryAngle(categoryIndex) +
    (v - 0.5) * band * 0.96 +
    (phi - Math.PI / 2) * 0.22 +
    (radial - 0.57) * 0.95
  return new THREE.Vector3(
    Math.sin(phi) * Math.cos(theta) * GALAXY.rx * radial,
    Math.cos(phi) * GALAXY.ry * radial,
    Math.sin(phi) * Math.sin(theta) * GALAXY.rz * radial,
  )
}

/** 叶节点尺寸与重要度/关联度挂钩：带权威来源、版本、菜品或添加剂规则的节点更大。 */
function entryNodeSize(item: GalaxyItem) {
  let importance = 1
  if (item.sourceName) importance += 0.18
  if (item.version) importance += 0.1
  if (item.kind === 'dish') importance += 0.12
  if (item.category === 'additive' || item.category === 'label_rule') importance += 0.1
  return 0.075 + Math.min(importance, 1.6) * 0.04
}

function makeLabel(text: string, className: string, visible = true): LabelParts {
  // 外层锚点交给 CSS2DRenderer 跟随三维投影，内层标签由 layoutLabels()
  // 在屏幕空间做避让。这样可以保留三维投影，又能保证标签不互相压住。
  const anchor = document.createElement('div')
  anchor.className = 'kg-label-anchor'
  const body = document.createElement('span')
  body.className = `kg-label ${className}`
  body.textContent = text
  body.title = text
  anchor.appendChild(body)
  const object = new CSS2DObject(anchor)
  object.visible = visible
  if (!visible) anchor.style.display = 'none'
  return { object, anchor, body }
}

function makeGlowTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 128
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  gradient.addColorStop(0, 'rgba(255,255,255,1)')
  gradient.addColorStop(0.16, 'rgba(218,255,250,0.92)')
  gradient.addColorStop(0.42, 'rgba(108,225,235,0.36)')
  gradient.addColorStop(0.75, 'rgba(43,134,190,0.1)')
  gradient.addColorStop(1, 'rgba(0,0,0,0)')
  ctx.fillStyle = gradient
  ctx.fillRect(0, 0, 128, 128)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return texture
}

function makeNebulaTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 512
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  const blobs: Array<[number, number, number, string]> = [
    [262, 252, 218, 'rgba(14,124,146,0.34)'],
    [166, 218, 156, 'rgba(38,86,176,0.24)'],
    [374, 300, 182, 'rgba(92,72,172,0.2)'],
    [264, 128, 138, 'rgba(34,178,170,0.18)'],
    [350, 160, 112, 'rgba(34,116,180,0.14)'],
  ]
  blobs.forEach(([x, y, radius, color]) => {
    const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
    gradient.addColorStop(0, color)
    gradient.addColorStop(0.55, color.replace(/0\.\d+\)/, '0.08)'))
    gradient.addColorStop(1, 'rgba(0,0,0,0)')
    ctx.fillStyle = gradient
    ctx.beginPath()
    ctx.arc(x, y, radius, 0, Math.PI * 2)
    ctx.fill()
  })

  // 三旋臂柔光：只做背景体积，不与 3D 节点争抢。透明度压得很低，靠叠加出现层次。
  ctx.save()
  ctx.globalCompositeOperation = 'lighter'
  ctx.translate(256, 256)
  for (let arm = 0; arm < 3; arm += 1) {
    for (let step = 0; step < 26; step += 1) {
      const t = step / 25
      const angle = arm * ((Math.PI * 2) / 3) + t * 2.55
      const radius = 24 + t * 205
      const x = Math.cos(angle) * radius
      const y = Math.sin(angle) * radius * 0.56
      const blobRadius = 24 + (1 - t) * 28
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, blobRadius)
      gradient.addColorStop(0, `rgba(58,184,204,${0.055 * (1 - t * 0.55)})`)
      gradient.addColorStop(0.55, 'rgba(40,102,176,0.025)')
      gradient.addColorStop(1, 'rgba(0,0,0,0)')
      ctx.fillStyle = gradient
      ctx.beginPath()
      ctx.arc(x, y, blobRadius, 0, Math.PI * 2)
      ctx.fill()
    }
  }
  ctx.restore()

  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return texture
}

function createCoreMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColorA: { value: new THREE.Color(0x46f0d8) },
      uColorB: { value: new THREE.Color(0x1767d8) },
      uTime: { value: 0 },
    },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vView = normalize(-mvPosition.xyz);
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: `
      uniform vec3 uColorA;
      uniform vec3 uColorB;
      uniform float uTime;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        float fresnel = pow(1.0 - max(dot(normalize(vNormal), normalize(vView)), 0.0), 2.0);
        float flow = 0.5 + 0.5 * sin(vNormal.y * 3.2 + vNormal.x * 2.1 + uTime * 0.55);
        vec3 base = mix(uColorB, uColorA, flow);
        vec3 color = mix(base, vec3(0.75, 1.0, 0.96), fresnel * 0.78);
        gl_FragColor = vec4(color, 0.72 + fresnel * 0.24);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
}

function createNode(
  type: NodeType,
  key: string,
  label: string,
  fullLabel: string,
  position: any,
  color: number,
  size: number,
  item?: GalaxyItem,
  parentKey?: string,
) {
  const group = new THREE.Group()
  group.position.copy(position)
  const geometry =
    type === 'core'
      ? new THREE.SphereGeometry(size, 40, 30)
      : type === 'category'
        ? new THREE.SphereGeometry(size, 24, 18)
        : type === 'source'
          ? new THREE.OctahedronGeometry(size, 1)
          : new THREE.IcosahedronGeometry(size, 1)
  const material =
    type === 'core'
      ? createCoreMaterial()
      : new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity: type === 'entry' ? 0.76 : 0.94,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        })
  if (type === 'core') coreMaterial = material
  const mesh = new THREE.Mesh(geometry, material)
  mesh.userData.nodeKey = key
  mesh.userData.nodeType = type
  group.add(mesh)

  // 发光粒子球：用共享的径向渐变贴图，避免默认方块颗粒。
  const glow = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: glowTexture,
      color,
      transparent: true,
      opacity: type === 'core' ? 0.62 : type === 'category' ? 0.44 : type === 'source' ? 0.4 : 0.26,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  glow.scale.setScalar(
    type === 'core' ? size * 6.4 : type === 'category' ? size * 5.2 : type === 'source' ? size * 4.8 : size * 2.9,
  )
  group.add(glow)

  // 核心再套一层极淡的折射壳，强化“最大的青蓝发光核心”而不是和分类等大。
  if (type === 'core') {
    const shell = new THREE.Mesh(
      new THREE.SphereGeometry(size * 1.26, 32, 24),
      new THREE.MeshBasicMaterial({
        color: 0x62ddff,
        transparent: true,
        opacity: 0.13,
        side: THREE.BackSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    )
    group.add(shell)
  }

  // 核心和分类的能量环：薄、半透明、缓慢自转。
  const ringSpecs: Array<{ radius: number; tube: number; color: number; rotation: [number, number, number]; speed: number }> =
    type === 'core'
      ? [
          { radius: size * 1.46, tube: size * 0.014, color: 0x7df5ff, rotation: [Math.PI / 2, 0, 0], speed: 0.18 },
          { radius: size * 1.78, tube: size * 0.011, color: 0x668fff, rotation: [Math.PI / 2.45, 0.4, 0.2], speed: -0.14 },
          { radius: size * 2.08, tube: size * 0.009, color: 0x9c7dff, rotation: [Math.PI / 2, 2.1, 0.3], speed: 0.1 },
        ]
      : type === 'category'
        ? [{ radius: size * 1.68, tube: size * 0.026, color, rotation: [Math.PI / 2, 0.25, 0], speed: 0.22 }]
        : []
  const rings: any[] = []
  ringSpecs.forEach((spec) => {
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(spec.radius, spec.tube, 6, 96),
      new THREE.MeshBasicMaterial({
        color: spec.color,
        transparent: true,
        opacity: type === 'core' ? 0.62 : 0.38,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    )
    ring.rotation.set(...spec.rotation)
    ring.userData.speed = spec.speed
    group.add(ring)
    rings.push(ring)
    if (type === 'core') coreRings.push(ring)
  })

  // 环绕光点：每个节点周围保留一圈稀疏粒子，增强“星云”而不是实心图标。
  const haloCount = type === 'entry' ? 18 : 34
  const haloGeometry = new THREE.BufferGeometry()
  haloGeometry.setAttribute(
    'position',
    new THREE.Float32BufferAttribute(
      Array.from({ length: haloCount }, (_, i) => {
        const angle = (i / haloCount) * Math.PI * 2
        const radius = size * (1.55 + Math.sin(i * 1.7) * 0.14)
        return [Math.cos(angle) * radius, Math.sin(angle) * radius * 0.62, Math.sin(i * 2.1) * size * 0.7]
      }).flat(),
      3,
    ),
  )
  const halo = new THREE.Points(
    haloGeometry,
    new THREE.PointsMaterial({
      color,
      map: glowTexture,
      size: type === 'entry' ? 0.075 : 0.11,
      transparent: true,
      opacity: type === 'entry' ? 0.46 : 0.55,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    }),
  )
  group.add(halo)

  const labelParts = makeLabel(
    label,
    `kg-label--${type}`,
    type === 'source' || type === 'core' || type === 'category',
  )
  // 每个名称都继承节点/分类色，不再让所有条目统一显示成黄色。
  labelParts.body.style.setProperty('--kg-accent', colorHex(color))
  labelParts.body.style.setProperty('--kg-accent-rgb', colorRgb(color))
  // 来源/分类标签沿径向向外推，避免所有标签都堆在星系中心。
  // 分类标签沿倾斜内圈的法向推出，核心标签固定在球体上方。
  const labelRadial = new THREE.Vector3(position.x, 0, position.z)
  if (type === 'core') {
    labelParts.object.position.set(0, size * 1.9 + 0.72, 0)
  } else if (type === 'category') {
    const offset = position.clone().normalize().multiplyScalar(0.66)
    offset.y += 0.2
    labelParts.object.position.copy(offset)
  } else if (type === 'source') {
    labelRadial.normalize()
    labelParts.object.position.set(labelRadial.x * 1.08, 0.46, labelRadial.z * 1.08)
  } else {
    labelParts.object.position.set(0, size * 2.2 + 0.24, 0)
  }
  group.add(labelParts.object)

  const node: GalaxyNode = {
    type,
    key,
    label,
    fullLabel,
    color,
    size,
    group,
    mesh,
    halo,
    labelObject: labelParts.object,
    labelEl: labelParts.anchor,
    labelBody: labelParts.body,
    item,
    parentKey,
    rings,
    visualRadius:
      type === 'core'
        ? size * 4.1
        : type === 'category'
          ? size * 2.6
          : type === 'source'
            ? size * 2.4
            : size * 1.5,
  }
  // 标签既是 HUD，也是可点击入口。点击事件统一委托到容器，
  // 即使 OrbitControls 捕获了指针，也能根据坐标找到标签并选中同一个 3D 节点。
  labelParts.body.dataset.nodeKey = key
  labelParts.body.addEventListener('pointerenter', () => {
    hoveredNode = node
    hover.value = node
    pauseOrbitForHover()
    refreshStyles()
  })
  labelParts.body.addEventListener('pointerleave', () => {
    if (hoveredNode === node) {
      hoveredNode = null
      hover.value = null
      restoreOrbitAfterHover()
      refreshStyles()
    }
  })

  nodes.push(node)
  nodeByKey.set(key, node)
  mesh.userData.node = node
  if (type !== 'core') interactive.push(mesh)
  galaxyRoot.add(group)
  return node
}

function makeLink(
  from: any,
  to: any,
  fromKey: string,
  toKey: string,
  color: number,
  opacity = 0.28,
  withFlow = true,
) {
  const mid = from.clone().add(to).multiplyScalar(0.5)
  mid.y += 0.34
  const curve = new THREE.QuadraticBezierCurve3(from.clone(), mid, to.clone())
  const geometry = new THREE.BufferGeometry().setFromPoints(curve.getPoints(30))
  const line = new THREE.Line(
    geometry,
    new THREE.LineDashedMaterial({
      color,
      transparent: true,
      opacity,
      dashSize: 0.14,
      gapSize: 0.12,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  line.computeLineDistances()
  galaxyRoot.add(line)

  let flow: any = null
  if (withFlow) {
    const flowGeometry = new THREE.BufferGeometry()
    flowGeometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0], 3))
    flow = new THREE.Points(
      flowGeometry,
      new THREE.PointsMaterial({
        color,
        map: glowTexture,
        size: 0.085,
        transparent: true,
        opacity: 0.7,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        sizeAttenuation: true,
      }),
    )
    galaxyRoot.add(flow)
  }
  const link: FlowLink = {
    fromKey,
    toKey,
    curve,
    line,
    flow,
    baseOpacity: opacity,
  }
  links.push(link)
  return link
}

let starfield: any = null
let deepStars: any = null
let dustField: any = null
interface ArmFlow {
  curve: any
  flow: any
  offsets: number[]
}
const armFlows: ArmFlow[] = []

function deterministicRandom(seed = 20251117) {
  let state = seed >>> 0
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0
    return state / 4294967296
  }
}

/** 星点：分两层随机分布，带青蓝/冷白点色，避免背景像纯黑空洞。 */
function addStarfield() {
  const positions: number[] = []
  const colors: number[] = []
  const random = deterministicRandom()
  const palette = [new THREE.Color(0x86f4e7), new THREE.Color(0x87c9ff), new THREE.Color(0xffffff), new THREE.Color(0x9a9bff)]
  for (let i = 0; i < 1100; i += 1) {
    const theta = random() * Math.PI * 2
    const phi = Math.acos(2 * random() - 1)
    const radius = 8.6 + random() * 5.8
    positions.push(
      Math.sin(phi) * Math.cos(theta) * radius,
      Math.cos(phi) * radius * 0.7,
      Math.sin(phi) * Math.sin(theta) * radius,
    )
    const color = palette[Math.floor(random() * palette.length)]
    colors.push(color.r, color.g, color.b)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  starfield = new THREE.Points(
    geometry,
    new THREE.PointsMaterial({
      size: 0.085,
      map: glowTexture,
      vertexColors: true,
      transparent: true,
      opacity: 0.62,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    }),
  )
  galaxyRoot.add(starfield)
}

/** 远景星点：更小、更冷、更淡，为星云提供真正的前后景深，而不是一张贴图。 */
function addDeepStars() {
  const positions: number[] = []
  const colors: number[] = []
  const random = deterministicRandom(987321)
  const palette = [
    new THREE.Color(0x5bb7dd),
    new THREE.Color(0x5f85d6),
    new THREE.Color(0xa8d6ff),
  ]
  for (let i = 0; i < 720; i += 1) {
    const theta = random() * Math.PI * 2
    const phi = Math.acos(2 * random() - 1)
    const radius = 15.5 + random() * 13
    positions.push(
      Math.sin(phi) * Math.cos(theta) * radius,
      Math.cos(phi) * radius * 0.68,
      Math.sin(phi) * Math.sin(theta) * radius,
    )
    const color = palette[Math.floor(random() * palette.length)]
    colors.push(color.r, color.g, color.b)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  deepStars = new THREE.Points(
    geometry,
    new THREE.PointsMaterial({
      size: 0.055,
      map: glowTexture,
      vertexColors: true,
      transparent: true,
      opacity: 0.48,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    }),
  )
  galaxyRoot.add(deepStars)
}

/** 球状星云尘埃：比叶节点更淡，只提供体积感，不承担点击。 */
function addDustField() {
  const positions: number[] = []
  const colors: number[] = []
  const random = deterministicRandom(421337)
  const palette = [new THREE.Color(0x2aa5ba), new THREE.Color(0x397bc8), new THREE.Color(0x7856b8), new THREE.Color(0x46c7b6)]
  for (let i = 0; i < 680; i += 1) {
    const theta = random() * Math.PI * 2
    const phi = Math.acos(2 * random() - 1)
    const radial = 0.48 + Math.sqrt(random()) * 0.52
    positions.push(
      Math.sin(phi) * Math.cos(theta) * GALAXY.rx * radial,
      Math.cos(phi) * GALAXY.ry * radial,
      Math.sin(phi) * Math.sin(theta) * GALAXY.rz * radial,
    )
    const color = palette[Math.floor(random() * palette.length)]
    colors.push(color.r, color.g, color.b)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
  dustField = new THREE.Points(
    geometry,
    new THREE.PointsMaterial({
      size: 0.11,
      map: glowTexture,
      vertexColors: true,
      transparent: true,
      opacity: 0.2,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    }),
  )
  galaxyRoot.add(dustField)
}

/** 深空星云光晕：背景不是纯黑，而是以画面中心为圆心的青蓝/紫蓝渐变。 */
function addNebula() {
  const nebulaTexture = makeNebulaTexture()
  if (!nebulaTexture || !scene) return
  const nebula = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: nebulaTexture,
      transparent: true,
      opacity: 0.56,
      depthWrite: false,
      depthTest: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  nebula.position.set(0, 0.2, -2.4)
  nebula.scale.set(25, 16, 1)
  nebula.renderOrder = -100
  scene.add(nebula)
}

function addOrbitRing(radius: number, y: number, color: number, opacity: number, dashed = false) {
  const points: number[] = []
  for (let i = 0; i < 160; i += 1) {
    const angle = (i / 160) * Math.PI * 2
    points.push(Math.cos(angle) * radius, y, Math.sin(angle) * radius)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  const material = dashed
    ? new THREE.LineDashedMaterial({
        color,
        transparent: true,
        opacity,
        dashSize: 0.16,
        gapSize: 0.22,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      })
    : new THREE.LineBasicMaterial({
        color,
        transparent: true,
        opacity,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      })
  const line = new THREE.LineLoop(geometry, material)
  if (dashed) line.computeLineDistances()
  galaxyRoot.add(line)
  return line
}

/** 与分类内圈同倾角的轨道，视觉上让内圈、分类和球壳读数属于同一套坐标系。 */
function addTiltedOrbitRing(radius: number, tilt: number, color: number, opacity: number, dashed = false) {
  const points: number[] = []
  for (let i = 0; i < 192; i += 1) {
    const angle = (i / 192) * Math.PI * 2
    points.push(
      Math.cos(angle) * radius,
      -Math.sin(angle) * radius * Math.sin(tilt),
      Math.sin(angle) * radius * Math.cos(tilt),
    )
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  const material = dashed
    ? new THREE.LineDashedMaterial({
        color,
        transparent: true,
        opacity,
        dashSize: 0.18,
        gapSize: 0.24,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      })
    : new THREE.LineBasicMaterial({
        color,
        transparent: true,
        opacity,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      })
  const line = new THREE.LineLoop(geometry, material)
  if (dashed) line.computeLineDistances()
  galaxyRoot.add(line)
  return line
}

/** 外圈 HUD 轨道：让五个权威来源明确“落在轨道上”，而不是无依无靠地飘在画面边缘。 */
function addOuterHudRing() {
  addOrbitRing(SOURCE_RADIUS, SOURCE_RING_Y, 0x2c8fa8, 0.34, true)
  const tickPoints: number[] = []
  for (let i = 0; i < 72; i += 1) {
    const angle = (i / 72) * Math.PI * 2
    const long = i % 6 === 0
    const inner = SOURCE_RADIUS - (long ? 0.18 : 0.08)
    const outer = SOURCE_RADIUS + (long ? 0.24 : 0.12)
    tickPoints.push(
      Math.cos(angle) * inner,
      SOURCE_RING_Y,
      Math.sin(angle) * inner,
      Math.cos(angle) * outer,
      SOURCE_RING_Y,
      Math.sin(angle) * outer,
    )
  }
  const tickGeometry = new THREE.BufferGeometry()
  tickGeometry.setAttribute('position', new THREE.Float32BufferAttribute(tickPoints, 3))
  const ticks = new THREE.LineSegments(
    tickGeometry,
    new THREE.LineBasicMaterial({
      color: 0x3aa2b8,
      transparent: true,
      opacity: 0.34,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  galaxyRoot.add(ticks)
  addTiltedOrbitRing(CATEGORY_RADIUS, CATEGORY_TILT, 0x26758a, 0.2)
}

/** 球壳层次：三层极低透明度的球面轨道 + 一层高倾角弧带，给叶子一个“壳”的参照。 */
function addShellLayers() {
  addTiltedOrbitRing(4.35, 0.34, 0x2b8ca8, 0.12, true)
  addTiltedOrbitRing(5.55, 1.08, 0x2f6fb0, 0.1, true)
  addOrbitRing(4.95, 1.42, 0x3c8ec9, 0.085)
  addOrbitRing(6.55, -1.18, 0x276a98, 0.075)
  addTiltedOrbitRing(6.9, 0.2, 0x2a86ad, 0.09, true)
}

/**
 * 六条极淡的柔和旋臂：每条从分类内圈附近起步，向外扭转。
 * 以太赫兹级青蓝粒子为主，只在起点混入少量分类色；运动粒子沿曲线循环。
 */
function addSpiralArms() {
  const cyan = new THREE.Color(0x2d9fc4)
  const flowCyan = new THREE.Color(0x9ff6ff)
  categorySlotKeys.value.forEach((key, armIndex) => {
    const accent = new THREE.Color(CATEGORY_META[key].color)
    const baseAngle = categoryAngle(armIndex)
    const startY = -Math.sin(baseAngle) * CATEGORY_RADIUS * Math.sin(CATEGORY_TILT)
    const points: any[] = []
    const colors: number[] = []
    const segments = 52
    for (let j = 0; j <= segments; j += 1) {
      const s = j / segments
      const radius = CATEGORY_RADIUS + 0.3 + s * 3.95
      const theta = baseAngle + s * 1.22 + Math.sin(s * Math.PI * 2) * 0.06
      points.push(
        new THREE.Vector3(
          Math.cos(theta) * radius,
          startY * (1 - s) + Math.sin(s * Math.PI * 1.65 + armIndex * 0.78) * 0.48 - s * 0.1,
          Math.sin(theta) * radius * 0.74,
        ),
      )
      const color = accent.clone().lerp(cyan, Math.min(0.9, s * 1.35))
      colors.push(color.r, color.g, color.b)
    }

    const geometry = new THREE.BufferGeometry().setFromPoints(points)
    geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3))
    const lineMaterial = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.12,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    galaxyRoot.add(new THREE.Line(geometry, lineMaterial))

    const arm = new THREE.Points(
      geometry,
      new THREE.PointsMaterial({
        map: glowTexture,
        size: 0.16,
        vertexColors: true,
        transparent: true,
        opacity: 0.34,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        sizeAttenuation: true,
      }),
    )
    galaxyRoot.add(arm)

    const curve = new THREE.CatmullRomCurve3(points, false, 'catmullrom', 0.5)
    const offsets = [0.04, 0.2, 0.37, 0.55, 0.72, 0.9]
    const flowGeometry = new THREE.BufferGeometry()
    flowGeometry.setAttribute(
      'position',
      new THREE.Float32BufferAttribute(new Float32Array(offsets.length * 3), 3),
    )
    const flow = new THREE.Points(
      flowGeometry,
      new THREE.PointsMaterial({
        color: accent.clone().lerp(flowCyan, 0.62),
        map: glowTexture,
        size: 0.15,
        transparent: true,
        opacity: 0.72,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        sizeAttenuation: true,
      }),
    )
    galaxyRoot.add(flow)
    armFlows.push({ curve, flow, offsets })
  })
}

/**
 * 收集用于相机适配的真实节点采样点：
 *   - 每个节点的中心与光晕半径六向端点，而不是整个对象树的 AABB；
 *   - 标签锚点（来源标签已经推到外圈）；
 *   - 外圈来源轨道，避免只适配五个半透明节点时轨道被裁掉。
 *
 * 旧实现用 Box3.getBoundingSphere()，会把“来源圆环 + 叶节点球壳”的
 * AABB 对角线当成半径（约 12.5），实际节点只到 8 左右，导致退出全屏后
 * 相机被推到很远、星云缩成 30% 不到的一团。这里改用贴合点云的球。
 */
function buildFitSamples() {
  fitSamples = []
  if (!nodes.length) return
  const p = new THREE.Vector3()
  nodes.forEach((node) => {
    node.group.getWorldPosition(p)
    fitSamples.push(p.clone())
    const r = Math.max(node.visualRadius, 0.12)
    fitSamples.push(
      new THREE.Vector3(p.x + r, p.y, p.z),
      new THREE.Vector3(p.x - r, p.y, p.z),
      new THREE.Vector3(p.x, p.y + r, p.z),
      new THREE.Vector3(p.x, p.y - r, p.z),
      new THREE.Vector3(p.x, p.y, p.z + r),
      new THREE.Vector3(p.x, p.y, p.z - r),
    )
    node.labelObject.getWorldPosition(p)
    fitSamples.push(p.clone())
  })
  // 外圈 HUD 轨道是画面上真实可见的边界。
  const ringSegments = 36
  for (let i = 0; i < ringSegments; i += 1) {
    const angle = (i / ringSegments) * Math.PI * 2
    fitSamples.push(
      new THREE.Vector3(Math.cos(angle) * SOURCE_RADIUS, SOURCE_RING_Y, Math.sin(angle) * SOURCE_RADIUS),
    )
  }
}

function measureGalaxyBounds() {
  if (!nodes.length || !camera) return
  buildFitSamples()
  if (!fitSamples.length) return
  const sphere = new THREE.Sphere()
  // Sphere.setFromPoints 先取 AABB 中心，再取到所有采样点的最大距离。
  // 相比 Box3.getBoundingSphere() 的盒体对角线，这不会把空白角落算进半径。
  sphere.setFromPoints(fitSamples)
  galaxyCenter.copy(sphere.center)
  galaxyRadius = Math.max(sphere.radius, 1)
  updateHomeCamera()
  targetGoal.copy(homeTarget)
  cameraGoal.copy(homeCamera)
  camera.position.copy(homeCamera)
  camera.lookAt(homeTarget)
}

function createFitCamera(aspect: number) {
  if (!camera) return null
  if (!fitCamera) {
    fitCamera = new THREE.PerspectiveCamera(camera.fov, aspect, camera.near, camera.far)
    fitCamera.up.set(0, 1, 0)
  }
  fitCamera.fov = camera.fov
  fitCamera.aspect = Math.max(aspect, 0.2)
  fitCamera.near = camera.near
  fitCamera.far = camera.far
  fitCamera.zoom = 1
  fitCamera.updateProjectionMatrix()
  return fitCamera
}

const fitPoint = new THREE.Vector3()
const fitRight = new THREE.Vector3()
const fitUp = new THREE.Vector3()

/** 将采样点投影到当前画布，返回像素包围盒和包围盒中心。 */
function projectFitBox(target: any, direction: any, distance: number, width: number, height: number) {
  const cam = createFitCamera(width / height)
  if (!cam || !fitSamples.length) return null
  cam.position.copy(target).addScaledVector(direction, distance)
  cam.lookAt(target)
  cam.updateMatrixWorld()
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (let i = 0; i < fitSamples.length; i += 1) {
    fitPoint.copy(fitSamples[i]).project(cam)
    const x = (fitPoint.x * 0.5 + 0.5) * width
    const y = (-fitPoint.y * 0.5 + 0.5) * height
    if (x < minX) minX = x
    if (y < minY) minY = y
    if (x > maxX) maxX = x
    if (y > maxY) maxY = y
  }
  return {
    width: maxX - minX,
    height: maxY - minY,
    centerX: (minX + maxX) / 2,
    centerY: (minY + maxY) / 2,
    minX,
    minY,
    maxX,
    maxY,
  }
}

/**
 * 用真实投影包围盒求适配距离。目标不是“球体直径刚好顶满”，而是让
 * 星云（节点 + 外圈轨道 + 标签锚点）在扣掉标签安全边距后的区域里
 * 占 60%～70%，所以迭代求一个稳定的距离，而不是固定默认距离。
 */
function fitDistanceFor(target: any, direction: any) {
  if (!camera || !host.value) return null
  const width = Math.max(280, host.value.clientWidth)
  const height = Math.max(360, host.value.clientHeight)
  const aspect = width / height
  createFitCamera(aspect)
  const verticalFov = THREE.MathUtils.degToRad(camera.fov)
  const horizontalHalf = Math.atan(Math.tan(verticalFov / 2) * aspect)
  const limitingHalf = Math.min(verticalFov / 2, horizontalHalf)
  const usableW = Math.max(120, width - FIT_PADDING * 2)
  const usableH = Math.max(120, height - FIT_PADDING * 2)
  const targetW = usableW * FIT_TARGET_FILL
  const targetH = usableH * FIT_TARGET_FILL
  let distance = Math.max(FIT_MIN_DISTANCE, (galaxyRadius / Math.sin(limitingHalf)) * 1.02)
  let box = projectFitBox(target, direction, distance, width, height)
  for (let i = 0; i < 10; i += 1) {
    if (!box) break
    const ratio = Math.max(box.width / targetW, box.height / targetH)
    if (!Number.isFinite(ratio) || Math.abs(ratio - 1) < 0.004) break
    // 透视投影下近似 1:1 缩放；稍微欠阻尼，避免远近来回振荡。
    distance = THREE.MathUtils.clamp(
      distance * Math.pow(Math.max(ratio, 0.05), 0.86),
      FIT_MIN_DISTANCE,
      FIT_MAX_DISTANCE,
    )
    box = projectFitBox(target, direction, distance, width, height)
  }
  return { distance, box }
}

/** 计算适配后的全景视图；同时修正一个像素级的包围盒中心偏移。 */
function computeFitView(direction: any) {
  if (!camera || !host.value) return null
  const width = Math.max(280, host.value.clientWidth)
  const height = Math.max(360, host.value.clientHeight)
  const target = galaxyCenter.clone()
  let fit = fitDistanceFor(target, direction)
  if (!fit) return null
  const verticalFov = THREE.MathUtils.degToRad(camera.fov)
  for (let pass = 0; pass < 3; pass += 1) {
    if (!fit.box) break
    const dx = fit.box.centerX - width / 2
    const dy = fit.box.centerY - height / 2
    if (Math.abs(dx) < 0.6 && Math.abs(dy) < 0.6) break
    // fitDistanceFor 最后一次投影使用的临时相机，正好处在 target 与
    // direction 指定的视线上；用它取屏幕右/上轴，把包围盒中心推回画布中心。
    const worldPerPixel = (2 * fit.distance * Math.tan(verticalFov / 2)) / height
    fitRight.setFromMatrixColumn(fitCamera.matrixWorld, 0)
    fitUp.setFromMatrixColumn(fitCamera.matrixWorld, 1)
    target.addScaledVector(fitRight, dx * worldPerPixel)
    target.addScaledVector(fitUp, -dy * worldPerPixel)
    fit = fitDistanceFor(target, direction)
    if (!fit) return null
  }
  return { distance: fit.distance, target }
}

/** 重新计算当前容器/FOV 下的“适配后全景”相机与缩放上下限。 */
function updateHomeCamera() {
  if (!camera || !host.value) return
  const view = computeFitView(HOME_DIRECTION)
  if (!view) return
  homeDistance = view.distance
  homeTarget.copy(view.target)
  homeCamera.copy(homeTarget).addScaledVector(HOME_DIRECTION, homeDistance)
  if (controls) {
    // 下限防止贴到节点内部，上限防止滚轮把星云缩成尘埃。
    controls.minDistance = Math.max(FIT_MIN_DISTANCE, Math.min(5.8, galaxyRadius * 0.42))
    controls.maxDistance = Math.max(24, homeDistance * 1.55)
  }
}

/**
 * 适配相机：把当前视角（或重置时的默认朝向）放到 fit 计算出的距离上。
 * 重置用的是这个距离，不是历史上写死的 13.6 / 24；滚轮缩放后点“居中全景”
 * 也会重新算一次，因此总是回到适配后的全景距离。
 */
function fitToView(options: { preserveDirection?: boolean } = {}) {
  if (!camera || !controls || !host.value) return
  // 兜底同步宽高比：ResizeObserver 在少数 headless/低性能环境下会滞后，
  // 只更新 home 而不更新主相机 aspect 会把整团星云横向拉宽 30%+。
  const fitWidth = Math.max(280, host.value.clientWidth)
  const fitHeight = Math.max(360, host.value.clientHeight)
  const fitAspect = fitWidth / fitHeight
  if (Math.abs(camera.aspect - fitAspect) > 0.001) {
    camera.aspect = fitAspect
    camera.updateProjectionMatrix()
  }
  updateHomeCamera()
  if (options.preserveDirection) {
    const direction = camera.position.clone().sub(controls.target)
    if (direction.lengthSq() < 0.0001) direction.copy(HOME_DIRECTION)
    direction.normalize()
    // 自动旋转会改变当前方位角；透视下同一个半径在屏幕上的投影宽度并非
    // 完全恒定。全屏/缩放后的即时 fit 要按“当前朝向”重新求距离，否则会
    // 出现动画转到另一个角度后星云从 60% 变成 50% 或 74% 的跳动。
    const view = computeFitView(direction)
    if (!view) return
    cameraGoalActive = false
    controls.target.copy(view.target)
    camera.position.copy(view.target).addScaledVector(direction, view.distance)
    camera.lookAt(view.target)
    targetGoal.copy(view.target)
    cameraGoal.copy(camera.position)
    // 全屏/窗口变化完成后恢复应处的自转状态：有选中分支则保持聚焦，
    // 全景状态则继续缓慢自转，不会因为拖拽/缩放把自转永久关掉。
    controls.autoRotate = !selectedNode
    controls.update()
    layoutLabels()
    return
  }
  cameraGoalActive = false
  controls.target.copy(homeTarget)
  camera.position.copy(homeCamera)
  camera.lookAt(homeTarget)
  targetGoal.copy(homeTarget)
  cameraGoal.copy(camera.position)
  controls.autoRotate = !selectedNode
  controls.update()
  layoutLabels()
}

/**
 * 全屏切换、窗口缩放后至少等两个动画帧再 fit。
 * ResizeObserver 常在同一轮布局中触发多次；延迟后读到的才是最终容器尺寸。
 */
function scheduleViewportFit() {
  if (!camera || !controls) return
  // 不用 rAF 排队：ResizeObserver 在全屏/窗口切换时会连续触发多帧，之前的
  // cancel + 重新排两帧会在某些尺寸下永远等不到第二帧（退出全屏、再把窗口
  // 拉大时相机就停在旧尺寸的距离上）。用短防抖定时器，稳定后一定重新 fit。
  if (viewportFitTimer) window.clearTimeout(viewportFitTimer)
  viewportFitTimer = window.setTimeout(() => {
    viewportFitTimer = 0
    if (!camera || !controls || !host.value) return
    const useHomeView = homeFitOnNextViewport
    homeFitOnNextViewport = false
    // 尺寸变化时即使正在聚焦分支或相机过渡中，也必须结束过渡并重新适配，
    // 否则退出全屏后会停在旧的近景距离，整团星云缩在角落。
    if (useHomeView) fitToView()
    else fitToView({ preserveDirection: true })
  }, 90)
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(0x021316, 0.008)
  const initialWidth = Math.max(280, host.value.clientWidth)
  const initialHeight = Math.max(360, host.value.clientHeight)
  camera = new THREE.PerspectiveCamera(42, initialWidth / initialHeight, 0.1, 120)
  camera.position.copy(homeCamera)
  camera.lookAt(homeTarget)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  renderer.domElement.style.display = 'block'
  host.value.appendChild(renderer.domElement)

  labelRenderer = new CSS2DRenderer()
  labelRenderer.domElement.style.position = 'absolute'
  labelRenderer.domElement.style.inset = '0'
  labelRenderer.domElement.style.pointerEvents = 'none'
  labelRenderer.domElement.style.zIndex = '2'
  host.value.appendChild(labelRenderer.domElement)

  scene.add(new THREE.AmbientLight(0xb8fff0, 1.4))
  const light = new THREE.PointLight(0x38bdf8, 2.2, 22)
  light.position.set(-4, 3, 4)
  scene.add(light)

  glowTexture = makeGlowTexture()
  galaxyRoot = new THREE.Group()
  scene.add(galaxyRoot)
  addNebula()
  addStarfield()
  addDeepStars()
  addDustField()
  addShellLayers()
  addSpiralArms()

  const core = createNode('core', 'core', '智膳智库', '智膳智库 · 知识星系核心', new THREE.Vector3(0, 0, 0), 0x3fe6d2, 0.92)
  void core

  // 六个分类节点构成倾斜内圈；坐标由分类槽位唯一决定，永远围绕核心。
  categorySlotKeys.value.forEach((key, index) => {
    const meta = CATEGORY_META[key]
    const pos = categoryPosition(index)
    createNode('category', key, meta.label, meta.label, pos, meta.color, 0.275)
    makeLink(new THREE.Vector3(0, 0, 0), pos, 'core', key, 0x2d8a9c, 0.34)
  })

  // 叶节点使用球面 Fibonacci 序列，并按分类切成六个带扭转的球面扇区。
  const grouped = new Map<string, GalaxyItem[]>()
  CATEGORY_KEYS.forEach((key) => grouped.set(key, []))
  props.items.forEach((item) => {
    if (!grouped.has(item.category)) grouped.set(item.category, [])
    grouped.get(item.category)!.push(item)
  })
  categorySlotKeys.value.forEach((key, categoryIndex) => {
    const parent = nodeByKey.get(key)
    if (!parent) return
    const entries = grouped.get(key) || []
    const categoryPos = parent.group.position
    entries.forEach((item, index) => {
      const pos = leafPosition(categoryIndex, index, entries.length)
      createNode(
        'entry',
        item.key,
        item.title,
        `${item.title} · ${item.categoryLabel}`,
        pos,
        CATEGORY_META[key].color,
        entryNodeSize(item),
        item,
        key,
      )
      // 一半叶子连线带流动粒子，配合旋臂能量流；其余保持低透明细虚线，避免“乱毛线”。
      makeLink(categoryPos, pos, key, item.key, CATEGORY_META[key].color, 0.1, index % 2 === 0)
    })
  })

  // 固定外层权威来源：五个来源落在同一外圈轨道半径上，标签不会飘到左侧黑区。
  SOURCES.forEach((source, index) => {
    const pos = sourcePosition(index)
    createNode('source', source.id, source.label, source.full, pos, 0x66c7ef, 0.23)
    makeLink(new THREE.Vector3(0, 0, 0), pos, 'core', source.id, 0x286f8d, 0.22, false)
    const category = nodeByKey.get(source.category)
    if (category) makeLink(category.group.position, pos, source.category, source.id, 0x3b9dbb, 0.22, false)
  })

  addOuterHudRing()
  measureGalaxyBounds()

  // 控制器绑定在容器上而不是 canvas 上：指针落在 HTML 标签上时也仍可拖拽/滚轮缩放；
  // 点击节点只改变 autoRotate/相机焦点，绝不 dispose 控制器或停止 RAF 循环。
  controls = new OrbitControls(camera, host.value)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.07
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.32
  updateHomeCamera()
  controls.target.copy(homeTarget)
  camera.position.copy(homeCamera)
  camera.lookAt(homeTarget)
  controls.update()
  cameraGoal.copy(homeCamera)
  targetGoal.copy(homeTarget)

  const resize = () => {
    if (!host.value || !renderer || !camera || !labelRenderer) return
    const width = Math.max(280, host.value.clientWidth)
    const height = Math.max(360, host.value.clientHeight)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75))
    // 必须同步更新 canvas 的 CSS 尺寸：否则高 DPR 下 canvas 会按绘制缓冲尺寸显示，
    // 3D 节点被放大到右下角，而 CSS2D 标签却仍按容器尺寸居中，出现“标签在中间、节点在右下”。
    renderer.setSize(width, height)
    labelRenderer.setSize(width, height)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    // 先同步 home 距离，保证即使当前正在聚焦某个节点，稍后重置也能用到新比例下的适配距离。
    updateHomeCamera()
    // 立即按当前尺寸 fit 一次：SwiftShader/低性能设备或 headless 环境里，
    // rAF / 定时器可能被节流到秒级，只靠延迟回调会让 resize 后的相机停在旧距离。
    // 后续 ResizeObserver 的连续回调与延迟兜底会再按最终尺寸校准。
    if (controls && host.value) {
      const useHomeView = homeFitOnNextViewport
      homeFitOnNextViewport = false
      if (useHomeView) fitToView()
      else fitToView({ preserveDirection: true })
    }
    // 全屏/窗口变化时容器尺寸往往连续变化，延迟后按最终宽高再校准。
    // 即使正在聚焦分支或相机过渡中也要重新适配，避免退出全屏后停在旧尺寸。
    scheduleViewportFit()
  }
  rescaleViewport = resize
  resize()
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)
  // 与 ResizeObserver 互为兜底：某些 headless / 低性能环境里容器尺寸变了但
  // ResizeObserver 回调会延后，window.resize 能保证选中分支时也及时重算。
  window.addEventListener('resize', resize)
  cleanupListeners.push(() => window.removeEventListener('resize', resize))
  // 极少数无头/后台标签页里，尺寸变化既不发 ResizeObserver 也不发 window.resize。
  // 低成本的尺寸轮询确保这种情况也能自动 fit，避免退出全屏/改窗口后停在旧构图。
  const sizeProbe = window.setInterval(() => {
    if (!host.value || !renderer || !camera) return
    const width = Math.max(280, host.value.clientWidth)
    const height = Math.max(360, host.value.clientHeight)
    const size = renderer.getSize(new THREE.Vector2())
    if (Math.abs(size.x - width) > 1 || Math.abs(size.y - height) > 1) resize()
  }, 700)
  cleanupListeners.push(() => window.clearInterval(sizeProbe))

  // 任何拖拽/滚轮都会立刻终止焦点相机过渡，交还控制权；控制器始终 enabled。
  const onControlsStart = () => {
    cameraGoalActive = false
  }
  controls.addEventListener('start', onControlsStart)
  cleanupListeners.push(() => controls?.removeEventListener('start', onControlsStart))

  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  const pointerDown = { x: 0, y: 0 }
  let pressedLabelKey = ''
  const pick = (event: MouseEvent | PointerEvent) => {
    if (!renderer || !camera) return null
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    raycaster.setFromCamera(pointer, camera)
    return raycaster.intersectObjects(interactive.filter((mesh) => mesh.visible), false)[0] || null
  }
  const onPointerDown = (event: PointerEvent) => {
    pointerDown.x = event.clientX
    pointerDown.y = event.clientY
    const target = event.target as HTMLElement | null
    const pressed =
      target?.closest?.('.kg-label') ||
      (document.elementFromPoint(event.clientX, event.clientY) as HTMLElement | null)?.closest?.('.kg-label')
    // 记住按下瞬间命中的名称。指针按下后标签仍会随自动旋转/避让微移，
    // 抬起时以按下时的那一个为准，避免“点的是分类、却落到 canvas 或核心标签”。
    pressedLabelKey = pressed instanceof HTMLElement ? pressed.dataset.nodeKey || '' : ''
  }
  const onPointerMove = (event: PointerEvent) => {
    const hit = pick(event)
    const node = (hit?.object?.userData?.node as GalaxyNode | undefined) || null
    hoveredNode = node
    hover.value = node
    if (node) pauseOrbitForHover()
    else restoreOrbitAfterHover()
    refreshStyles()
  }
  const onClick = (event: MouseEvent) => {
    if (Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y) > 6) return
    const target = event.target as HTMLElement | null
    const label =
      target?.closest?.('.kg-label') ||
      (document.elementFromPoint(event.clientX, event.clientY) as HTMLElement | null)?.closest?.('.kg-label')
    const labelKey = pressedLabelKey || (label instanceof HTMLElement ? label.dataset.nodeKey || '' : '')
    if (labelKey) {
      const labelNode = nodeByKey.get(labelKey)
      if (labelNode) {
        event.stopPropagation()
        selectNode(labelNode)
        return
      }
    }
    const hit = pick(event)
    const node = hit?.object?.userData?.node as GalaxyNode | undefined
    if (node) selectNode(node)
    else resetPanorama({ clearSearch: true })
  }
  const onPointerLeave = (event: PointerEvent) => {
    // 指针从 canvas 移到 HTML 标签时不要立刻清掉 hover，否则叶子标签会在点击前消失。
    const related = event.relatedTarget as HTMLElement | null
    if (related?.closest?.('.kg-label')) return
    hoveredNode = null
    hover.value = null
    restoreOrbitAfterHover()
    refreshStyles()
  }
  host.value.addEventListener('pointerdown', onPointerDown)
  renderer.domElement.addEventListener('pointermove', onPointerMove)
  host.value.addEventListener('click', onClick)
  renderer.domElement.addEventListener('pointerleave', onPointerLeave)
  cleanupListeners.push(() => {
    host.value?.removeEventListener('pointerdown', onPointerDown)
    renderer?.domElement?.removeEventListener('pointermove', onPointerMove)
    host.value?.removeEventListener('click', onClick)
    renderer?.domElement?.removeEventListener('pointerleave', onPointerLeave)
  })

  refreshStyles()
  visibilityObserver = new IntersectionObserver(
    (entries) => {
      inView = entries.some((entry) => entry.isIntersecting)
      updateLoop()
    },
    { threshold: 0.02 },
  )
  visibilityObserver.observe(shell.value || host.value)

  const onVisibilityChange = () => {
    pageVisible = document.visibilityState !== 'hidden'
    updateLoop()
  }
  document.addEventListener('visibilitychange', onVisibilityChange)
  cleanupListeners.push(() => document.removeEventListener('visibilitychange', onVisibilityChange))

  startLoop()
  void core
}

function stopLoop() {
  if (raf) {
    cancelAnimationFrame(raf)
    raf = 0
  }
}

function updateLoop() {
  if (inView && pageVisible) {
    if (!raf) raf = requestAnimationFrame(animate)
  } else {
    stopLoop()
  }
}

function startLoop() {
  updateLoop()
}

let layoutFrame = 0
function animate() {
  raf = 0
  if (!inView || !pageVisible || !renderer || !scene || !camera) return
  raf = requestAnimationFrame(animate)
  const now = performance.now()
  const t = (now - clockStart) / 1000
  if (cameraGoalActive) {
    camera.position.lerp(cameraGoal, 0.07)
    controls.target.lerp(targetGoal, 0.07)
    if (camera.position.distanceTo(cameraGoal) < 0.025 && controls.target.distanceTo(targetGoal) < 0.025) {
      cameraGoalActive = false
    }
  }
  // 注意：不要在无选中时把 target 持续拉回 homeTarget。全屏/缩放后的
  // fitToView({ preserveDirection: true }) 会按当前朝向重新求出一个居中 target，
  // 若这里再把它拉回默认朝向的 target，相机虽然没动但观察中心变了，星云会
  // 在几帧内被“放大”到 80%+。重置和空白点击本身就会显式恢复 homeTarget。
  controls.update()
  links.forEach((link, index) => {
    if (!link.flow) return
    const progress = (t * 0.1 + index * 0.13) % 1
    link.flow.position.copy(link.curve.getPoint(progress))
  })
  armFlows.forEach((arm, armIndex) => {
    const attribute = arm.flow.geometry.attributes.position as any
    if (!attribute) return
    arm.offsets.forEach((offset, particleIndex) => {
      const point = arm.curve.getPoint((t * 0.035 + offset + armIndex * 0.047) % 1)
      attribute.setXYZ(particleIndex, point.x, point.y, point.z)
    })
    attribute.needsUpdate = true
  })
  const pulse = 1 + Math.sin(t * 1.5) * 0.04
  const coreNode = nodeByKey.get('core')
  if (coreNode) coreNode.group.scale.setScalar(pulse)
  if (coreMaterial) coreMaterial.uniforms.uTime.value = t
  nodes.forEach((node) => {
    node.rings?.forEach((ring: any) => {
      ring.rotation.z += ring.userData.speed * 0.006
    })
  })
  if (starfield) starfield.rotation.y = t * 0.012
  if (deepStars) deepStars.rotation.y = -t * 0.006
  if (dustField) dustField.rotation.y = -t * 0.008
  renderer.render(scene, camera)
  labelRenderer?.render(scene, camera)
  layoutFrame = (layoutFrame + 1) % 2
  if (layoutFrame === 0) layoutLabels()
}

function nodeMatches(node: GalaxyNode) {
  if (!searchHighlightActive.value) return true
  if (node.type === 'core') return true
  if (node.type === 'category') {
    if (node.key === selectedCategory.value) return true
    return props.items.some((item) => item.category === node.key && itemMatches(item))
  }
  if (node.type === 'entry') return Boolean(node.item && itemMatches(node.item))
  if (node.type === 'source') {
    const source = SOURCES.find((entry) => entry.id === node.key)
    return Boolean(source && props.items.some((item) => item.category === source.category && itemMatches(item)))
  }
  return true
}

function selectedChain() {
  const chain = new Set<string>()
  if (!selectedNode) return chain
  const selected = selectedNode
  chain.add('core')
  chain.add(selected.key)
  if (selected.type === 'entry') {
    if (selected.parentKey) chain.add(selected.parentKey)
    const source = sourceForCategory(selected.item?.category || '')
    if (source) chain.add(source.id)
  } else if (selected.type === 'category') {
    const source = sourceForCategory(selected.key)
    if (source) chain.add(source.id)
    nodes.forEach((node) => {
      if (node.type === 'entry' && node.parentKey === selected.key) chain.add(node.key)
    })
  } else if (selected.type === 'source') {
    const source = SOURCES.find((entry) => entry.id === selected.key)
    if (source) {
      chain.add(source.category)
      nodes.forEach((node) => {
        if (node.type === 'entry' && node.parentKey === source.category) chain.add(node.key)
      })
    }
  }
  return chain
}

function refreshStyles() {
  const selected = selectedNode
  const chain = selectedChain()
  const hasSelection = selectedType.value !== null
  const queryNow = searchHighlightActive.value
  nodes.forEach((node) => {
    const selectedThis = node === selected
    const hoveredThis = node === hoveredNode
    const relevant = nodeMatches(node)
    const connected = !selected || chain.has(node.key)
    const baseOpacity =
      node.type === 'entry' ? 0.74 : node.type === 'category' ? 0.9 : node.type === 'source' ? 0.88 : 0.95
    let opacity = baseOpacity
    if (hasSelection) opacity = connected ? baseOpacity : 0.085
    if (queryNow) opacity = relevant ? Math.max(opacity, 0.82) : 0.055
    if (selectedThis || hoveredThis) opacity = 1
    ;(node.mesh.material as any).opacity = opacity
    ;(node.halo.material as any).opacity = Math.min(0.7, opacity * 0.72)
    const branchChild =
      selected?.type === 'category' && node.type === 'entry' && node.parentKey === selected.key
    const scale = selectedThis
      ? 1.46
      : hoveredThis
        ? 1.28
        : queryNow && relevant && node.type === 'entry'
          ? 1.16
          : branchChild
            ? 1.16
            : 1
    node.group.scale.setScalar(scale)

    // 点开单条知识（entry）时是“钻取”状态：只保留核心与当前条目名称，
    // 分类/来源名称交给右侧溯源面板；否则近景下主标签会挤在叶子周围。
    const entryFocus = selected?.type === 'entry'
    const isMainLabel = node.type === 'source' || node.type === 'core' || node.type === 'category'
    const showLabel =
      (isMainLabel && (!entryFocus || node.key === 'core')) ||
      (queryNow && relevant && node.type === 'entry') ||
      selectedThis ||
      hoveredThis
    node.labelObject.visible = showLabel
    node.labelEl.style.display = showLabel ? '' : 'none'
    node.labelBody.classList.toggle('is-active', selectedThis || hoveredThis)
    node.labelBody.classList.toggle('is-match', queryNow && relevant)
    node.labelBody.classList.toggle('is-dim', queryNow && !relevant)
    // 聚焦某个分类/条目时，非溯源链上的分类与来源名称一起淡出，不能只剩节点变暗。
    node.labelBody.classList.toggle('is-muted', hasSelection && !connected)
  })

  links.forEach((link) => {
    const from = nodeByKey.get(link.fromKey)
    const to = nodeByKey.get(link.toKey)
    const queryRelevant =
      !queryNow ||
      ((!from || from.type === 'core' || nodeMatches(from)) &&
        (!to || to.type === 'core' || nodeMatches(to)))
    const chainRelevant =
      !selected ||
      (chain.has(link.fromKey) && chain.has(link.toKey))
    let opacity = link.baseOpacity
    if (hasSelection || queryNow) {
      opacity = queryRelevant && chainRelevant
        ? Math.min(0.6, link.baseOpacity * 2.4)
        : Math.max(0.022, link.baseOpacity * 0.25)
    }
    ;(link.line.material as any).opacity = opacity
    if (link.flow) {
      ;(link.flow.material as any).opacity = opacity * 0.9
      link.flow.visible = opacity > 0.16
    }
  })
}

/**
 * 自定义屏幕空间标签避让：
 *   · 主分类 / 核心 / 来源标签常显，叶子标签仅在选中、悬停或搜索命中时显示；
 *   · 来源标签的三维锚点已经推到外圈，屏幕空间避让再沿径向向外优先；
 *   · 用 16 个方向 × 8 个步长的候选位真正避让，避免所有标签都缩在中心。
 *
 * 锚点仍由 CSS2DRenderer 跟随三维投影，只移动内层标签；这样既保留节点联动，
 * 又不会因为标签抬升/避让把节点本身从星云里拔出去。
 */
function layoutLabels() {
  if (!host.value || !camera) return
  const width = host.value.clientWidth
  const height = host.value.clientHeight
  if (!width || !height) return
  const visible: Array<{
    node: GalaxyNode
    sx: number
    sy: number
    bw: number
    bh: number
    priority: number
    always: boolean
    prefX: number
    prefY: number
    radialX: number
    radialY: number
    source: boolean
  }> = []
  const temp = new THREE.Vector3()
  nodes.forEach((node) => {
    const body = node.labelBody
    body.style.transform = ''
    if (!node.labelObject.visible) return
    node.labelEl.style.visibility = 'visible'
    node.labelObject.getWorldPosition(temp)
    temp.project(camera)
    if (temp.z > 1) {
      node.labelEl.style.visibility = 'hidden'
      return
    }
    const sx = (temp.x * 0.5 + 0.5) * width
    const sy = (-temp.y * 0.5 + 0.5) * height
    const bw = body.offsetWidth || 0
    const bh = body.offsetHeight || 0
    if (!bw || !bh) return
    // 径向：从画布中心指向标签锚点。来源/分类标签优先沿这个方向向外避让，
    // 来源标签被避让到内侧时会额外扣分，保证“来源节点放外圈”。
    let rx = sx - width / 2
    let ry = sy - height / 2
    const radialLength = Math.hypot(rx, ry)
    if (radialLength < 1) {
      rx = 0
      ry = -1
    } else {
      rx /= radialLength
      ry /= radialLength
    }
    if (node.type === 'core') {
      rx = 0
      ry = -1
    }
    // 关键：核心/分类/来源的排版优先级必须固定，不能因为 hover/选中而重新排序。
    // 否则鼠标一移到某个标签上，它就会被提升到最高优先级并改变避让位置，
    // 标签会在光标下跳走，点击时落到 canvas 或另一个节点的标签上。
    // 叶子标签排在所有主标签之后；其中当前选中/悬停的叶子标签仍优先于普通命中叶子。
    const isMainLabel = node.type !== 'entry'
    const priority = isMainLabel
      ? node.type === 'core'
        ? 80
        : node.type === 'category'
          ? 75
          : 70
      : node === selectedNode
        ? 60
        : node === hoveredNode
          ? 55
          : 0
    const always = isMainLabel || node === selectedNode || node === hoveredNode
    visible.push({
      node,
      sx,
      sy,
      bw,
      bh,
      priority,
      always,
      prefX: rx,
      prefY: ry,
      radialX: rx,
      radialY: ry,
      source: node.type === 'source',
    })
  })
  visible.sort((a, b) => b.priority - a.priority)

  const placed: Array<{ x: number; y: number; w: number; h: number }> = []

  // 先把核心球的屏幕投影当作“禁止覆盖区”：分类/来源标签即使避让，
  // 也不能压在核心球上。核心本体始终是画面第一视觉层级。
  const coreNode = nodeByKey.get('core')
  if (coreNode) {
    const coreWorld = coreNode.group.getWorldPosition(new THREE.Vector3())
    const coreDistance = camera.position.distanceTo(coreWorld)
    const coreProjected = coreWorld.clone().project(camera)
    if (coreDistance > 0.1 && coreProjected.z < 1) {
      const focalPx = height / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov) / 2))
      const radiusPx = Math.max(18, (coreNode.size * coreNode.group.scale.x * focalPx) / coreDistance)
      const cx = (coreProjected.x * 0.5 + 0.5) * width
      const cy = (-coreProjected.y * 0.5 + 0.5) * height
      placed.push({
        x: cx - radiusPx * 1.08,
        y: cy - radiusPx * 1.08,
        w: radiusPx * 2.16,
        h: radiusPx * 2.16,
      })
    }
  }
  const overlaps = (box: { x: number; y: number; w: number; h: number }) =>
    placed.some(
      (other) =>
        box.x < other.x + other.w + 4 &&
        box.x + box.w + 4 > other.x &&
        box.y < other.y + other.h + 3 &&
        box.y + box.h + 3 > other.y,
    )
  const overlapArea = (box: { x: number; y: number; w: number; h: number }) =>
    placed.reduce((area, other) => {
      const x = Math.max(0, Math.min(box.x + box.w, other.x + other.w) - Math.max(box.x, other.x))
      const y = Math.max(0, Math.min(box.y + box.h, other.y + other.h) - Math.max(box.y, other.y))
      return area + x * y
    }, 0)

  const candidates = (
    item: { bw: number; bh: number; prefX: number; prefY: number; radialX: number; radialY: number; source: boolean },
  ) => {
    const stepX = item.bw / 2 + 7
    const stepY = item.bh / 2 + 7
    const result: Array<{ dx: number; dy: number; score: number }> = [{ dx: 0, dy: 0, score: 0 }]
    const directions: Array<{ ux: number; uy: number }> = []
    for (let i = 0; i < 24; i += 1) {
      const angle = (i / 24) * Math.PI * 2
      directions.push({ ux: Math.cos(angle), uy: Math.sin(angle) })
    }
    for (const distance of [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]) {
      for (const { ux, uy } of directions) {
        const align = ux * item.prefX + uy * item.prefY
        const inward = -(ux * item.radialX + uy * item.radialY)
        let score = distance * 1.08 + (1 - align) * 0.82
        if (item.source && inward > 0.05) score += inward * 4
        result.push({
          dx: ux * stepX * distance,
          dy: uy * stepY * distance,
          score,
        })
      }
    }
    result.sort((a, b) => a.score - b.score)
    return result
  }

  visible.forEach((item) => {
    const { node, sx, sy, bw, bh, always } = item
    let chosen: { dx: number; dy: number; box: { x: number; y: number; w: number; h: number } } | null = null
    let fallback: { dx: number; dy: number; box: { x: number; y: number; w: number; h: number } } | null = null
    let fallbackOverlap = Infinity
    for (const candidate of candidates(item)) {
      const box = {
        x: sx + candidate.dx - bw / 2,
        y: sy + candidate.dy - bh / 2,
        w: bw,
        h: bh,
      }
      if (box.x < 4 || box.y < 4 || box.x + box.w > width - 4 || box.y + box.h > height - 4) continue
      if (!overlaps(box)) {
        chosen = { dx: candidate.dx, dy: candidate.dy, box }
        break
      }
      if (always) {
        const area = overlapArea(box)
        if (area < fallbackOverlap) {
          fallbackOverlap = area
          fallback = { dx: candidate.dx, dy: candidate.dy, box }
        }
      }
    }
    if (chosen) {
      placed.push(chosen.box)
      node.labelBody.style.transform = `translate(calc(-50% + ${chosen.dx}px), calc(-50% + ${chosen.dy}px))`
    } else if (always) {
      // 核心 / 分类 / 来源、悬停或选中标签始终保留；实在避不开时选重叠面积最小的候选，
      // 而不是一律退回原位（退回原位会让所有主标签重新叠在星系中心）。
      // 聚焦分支后，某些焦点外标签的锚点会落在画布外；此时没有任何不越界的候选，
      // 隐藏它比留在画布边缘制造“标签飞出”干净得多。
      if (!fallback) {
        node.labelEl.style.visibility = 'hidden'
        return
      }
      placed.push(fallback.box)
      node.labelBody.style.transform = `translate(calc(-50% + ${fallback.dx}px), calc(-50% + ${fallback.dy}px))`
    } else {
      node.labelEl.style.visibility = 'hidden'
    }
  })
}

function selectNode(node: GalaxyNode) {
  selectedNode = node
  selectedType.value = node.type === 'core' ? null : (node.type as 'category' | 'entry' | 'source')
  selectedKey.value = node.type === 'core' ? null : node.key
  focusLabel.value = node.fullLabel
  refreshStyles()

  if (node.type === 'core') {
    resetPanorama()
    return
  }

  const target = node.group.getWorldPosition(new THREE.Vector3())
  if (node.type === 'category') {
    const leaves = nodes.filter((entry) => entry.type === 'entry' && entry.parentKey === node.key)
    if (leaves.length) {
      const center = new THREE.Vector3()
      leaves.forEach((leaf) => center.add(leaf.group.getWorldPosition(new THREE.Vector3())))
      center.multiplyScalar(1 / leaves.length)
      target.lerp(center, 0.45)
    }
  } else if (node.type === 'source') {
    const source = SOURCES.find((entry) => entry.id === node.key)
    if (source) {
      const category = nodeByKey.get(source.category)
      if (category) target.lerp(category.group.getWorldPosition(new THREE.Vector3()), 0.28)
    }
  }
  targetGoal.copy(target)
  const direction = target.clone().setY(0)
  if (direction.lengthSq() < 0.01) direction.set(0, 0, 1)
  direction.normalize()
  const desiredDistance = node.type === 'entry' ? 4.2 : node.type === 'category' ? 5.9 : 6.2
  // 焦点相机距离必须同时满足 OrbitControls 的 minDistance 约束，
  // 否则控制器每帧都会把相机拉回 minDistance，导致焦点过渡永远结束不了、拖拽像被“锁死”。
  const distance = Math.max(desiredDistance, (controls?.minDistance || 0) * 1.08)
  cameraGoal.copy(target).add(direction.multiplyScalar(distance))
  cameraGoal.y += 1.15
  controls.autoRotate = false
  cameraGoalActive = true
}

function resetPanorama(options: { clearSearch?: boolean } = {}) {
  selectedNode = null
  selectedType.value = null
  selectedKey.value = null
  focusLabel.value = ''
  hoveredNode = null
  hover.value = null
  if (options.clearSearch && queryActive.value) searchSuppressed.value = true
  cameraGoalActive = false
  if (controls) controls.autoRotate = true
  // 重置前按当前宽高重新算 fit：滚轮缩放、全屏退出或窗口变化后，
  // “居中全景”始终回到适配后的全景距离，而不是原始固定距离。
  if (controls) fitToView()
  else if (camera) {
    updateHomeCamera()
    camera.position.copy(homeCamera)
    camera.lookAt(homeTarget)
  }
  controls?.update()
  refreshStyles()
  layoutLabels()
}

/** 悬停节点/名称时暂停自转，避免用户瞄准的标签从光标下“跑走”；移开后恢复。 */
function pauseOrbitForHover() {
  if (controls && !selectedNode && !cameraGoalActive) controls.autoRotate = false
}

function restoreOrbitAfterHover() {
  if (controls && !selectedNode && !cameraGoalActive) controls.autoRotate = true
}

function selectCategoryKey(key: string) {
  const node = nodeByKey.get(key)
  if (node) selectNode(node)
}

function selectEntryFromPanel(item: GalaxyItem) {
  const node = nodeByKey.get(item.key)
  if (node) selectNode(node)
}

function openSelected() {
  if (selectedItem.value) emit('open', selectedItem.value)
}

function askSelected() {
  if (selectedItem.value) emit('ask', selectedItem.value)
}

function askCategory() {
  const key = selectedCategory.value
  const info = categoryInfo.value
  if (!key || !info) return
  emit('ask', {
    key: `category:${key}`,
    title: info.label,
    category: key,
    categoryLabel: info.label,
    kind: 'knowledge',
    summary: info.summary,
    sourceName: sourceForCategory(key)?.full,
  })
}

function askSource() {
  const source = selectedSource.value
  if (!source) return
  const category = CATEGORY_META[source.category]
  emit('ask', {
    key: `source:${source.id}`,
    title: source.full,
    category: source.category,
    categoryLabel: category?.label || source.category,
    kind: 'knowledge',
    summary: category?.summary,
    sourceName: source.full,
  })
}

async function toggleFullscreen() {
  const el = shell.value
  if (!el) return
  if (document.fullscreenElement) {
    try {
      await document.exitFullscreen()
    } catch {
      // ignore
    }
    return
  }
  if (fallbackFullscreen.value) {
    // 退出内嵌 WebView / 无 Fullscreen API 浏览器中的 CSS 全屏
    fallbackFullscreen.value = false
    return
  }
  if (isFullscreen.value) {
    try {
      await document.exitFullscreen()
    } catch {
      isFullscreen.value = false
    }
    return
  }
  if (document.fullscreenEnabled) {
    try {
      await el.requestFullscreen()
      return
    } catch {
      // 无用户手势、权限被拒绝或内嵌 WebView 不支持时，降级为 Teleport 全屏。
    }
  }
  fallbackFullscreen.value = true
}

function syncFullscreen() {
  isFullscreen.value = Boolean(shell.value && document.fullscreenElement === shell.value)
}

function onFullscreenKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && fallbackFullscreen.value) {
    fallbackFullscreen.value = false
  }
}

// 全屏样式切换（原生 Fullscreen API 或 Teleport 降级）会改变画布宽高。
// Teleport 降级退出全屏时容器会先被搬回原位置，ResizeObserver 不一定触发；
// 因此这里必须同步重算绘制缓冲/相机宽高，并用延迟 fit 兜底覆盖过渡时序差异。
watch(fullscreenActive, (active) => {
  if (!active) homeFitOnNextViewport = true
  nextTick(() => {
    rescaleViewport?.()
    scheduleViewportFit()
    if (fullscreenFitTimer) window.clearTimeout(fullscreenFitTimer)
    fullscreenFitTimer = window.setTimeout(() => {
      rescaleViewport?.()
      scheduleViewportFit()
    }, 260)
  })
})

watch(
  () => props.query,
  () => {
    searchSuppressed.value = false
    resetPanorama()
  },
)

onMounted(async () => {
  document.addEventListener('fullscreenchange', syncFullscreen)
  document.addEventListener('keydown', onFullscreenKeydown)
  if (!supportsWebGL()) {
    webgl.value = false
    return
  }
  await nextTick()
  if (!host.value) return
  try {
    buildScene()
    renderer?.domElement?.addEventListener(
      'webglcontextlost',
      (event: Event) => {
        event.preventDefault()
        webgl.value = false
        stopLoop()
      },
      { once: true },
    )
  } catch (error) {
    // WebGL 初始化/驱动异常时立即降级到 2D 分类关系图，避免整块区域白屏。
    webgl.value = false
    stopLoop()
    console.warn('[KnowledgeGalaxy] WebGL fallback to 2D:', error)
  }
})

onBeforeUnmount(() => {
  stopLoop()
  if (viewportFitTimer) window.clearTimeout(viewportFitTimer)
  if (fullscreenFitTimer) window.clearTimeout(fullscreenFitTimer)
  viewportFitTimer = 0
  fullscreenFitTimer = 0
  rescaleViewport = null
  document.removeEventListener('fullscreenchange', syncFullscreen)
  document.removeEventListener('keydown', onFullscreenKeydown)
  cleanupListeners.forEach((fn) => fn())
  cleanupListeners = []
  resizeObserver?.disconnect()
  visibilityObserver?.disconnect()
  controls?.dispose?.()
  if (scene) {
    scene.traverse((object: any) => {
      object.geometry?.dispose?.()
      const materials = Array.isArray(object.material) ? object.material : object.material ? [object.material] : []
      materials.forEach((material: any) => {
        material.map?.dispose?.()
        material.dispose?.()
      })
    })
  }
  glowTexture?.dispose?.()
  glowTexture = null
  coreMaterial = null
  coreRings.length = 0
  starfield = null
  deepStars = null
  dustField = null
  armFlows.length = 0
  renderer?.dispose?.()
  renderer?.forceContextLoss?.()
  if (renderer?.domElement?.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement)
  if (labelRenderer?.domElement?.parentNode) labelRenderer.domElement.parentNode.removeChild(labelRenderer.domElement)
  renderer = null
  labelRenderer = null
  scene = null
  galaxyRoot = null
  camera = null
  controls = null
  nodes.length = 0
  links.length = 0
  nodeByKey.clear()
  interactive = []
  selectedNode = null
  hoveredNode = null
  fitCamera = null
  fitSamples = []
})

defineExpose({
  fitToView,
  resetPanorama,
})
</script>

<template>
  <KnowledgeGalaxy2D
    v-if="!webgl"
    :items="items"
    :query="query"
    :profile-text="profileText"
    @open="emit('open', $event)"
    @ask="emit('ask', $event)"
  />

  <Teleport v-else to="body" :disabled="!fallbackFullscreen">
    <div ref="shell" class="kg-shell" :class="{ 'is-fullscreen': fullscreenActive }">
    <div class="kg-head">
      <div>
        <span class="kg-kicker">ZHI SHAN · KNOWLEDGE GALAXY</span>
        <h3>3D 智膳知识星系</h3>
      </div>
      <div class="kg-head-meta">
        <span v-if="profileText" class="kg-profile-chip" :title="profileText">画像已接入</span>
        <span class="kg-count-chip">{{ loadedSummary }}</span>
        <button
          type="button"
          class="kg-reset-btn"
          title="清除选中与搜索高亮，重置相机并恢复自动旋转"
          @click="resetPanorama({ clearSearch: true })"
        >
          居中全景
        </button>
        <button
          type="button"
          class="kg-fullscreen-btn"
          :aria-pressed="fullscreenActive"
          @click="toggleFullscreen"
        >
          {{ fullscreenActive ? '退出全景' : '展开全景' }}
        </button>
      </div>
    </div>

    <div class="kg-stage">
      <div ref="host" class="kg-canvas" />
      <div class="kg-hud kg-hud--tl">HOLO GALAXY / 3D TRACE</div>
      <div class="kg-hud kg-hud--tr">AUTO ORBIT · DRAG · SCROLL</div>
      <div class="kg-hud kg-hud--bl">CORE · 06 BRANCHES · {{ loadedSummary }}</div>
      <div class="kg-hud kg-hud--br">
        {{ searchHighlightActive ? `SEARCH: ${query.trim()} · ${queryMatchCount}` : 'PANORAMA' }}
      </div>

      <div v-if="hover" class="kg-tip">
        <strong>{{ hover.fullLabel }}</strong>
        <span>{{
          hover.type === 'category'
            ? '点击展开该分类'
            : hover.type === 'entry'
              ? '点击查看 3D 溯源链'
              : '权威来源节点'
        }}</span>
      </div>

      <aside v-if="selectedType" class="kg-panel" :style="selectedAccentStyle">
        <header class="kg-panel-head">
          <div>
            <span class="kg-panel-kicker">{{
              selectedType === 'category' ? 'CATEGORY' : selectedType === 'source' ? 'SOURCE' : 'KNOWLEDGE TRACE'
            }}</span>
            <h4 v-if="selectedItem">{{ selectedItem.title }}</h4>
            <h4 v-else-if="categoryInfo">{{ categoryInfo.label }}</h4>
            <h4 v-else-if="selectedSource">{{ selectedSource.full }}</h4>
          </div>
          <div class="kg-panel-head-actions">
            <button
              type="button"
              class="kg-panel-reset"
              @click="resetPanorama({ clearSearch: true })"
            >
              返回全景 / 重置视角
            </button>
            <button type="button" class="kg-panel-close" @click="resetPanorama({ clearSearch: true })">×</button>
          </div>
        </header>

        <template v-if="selectedCategory">
          <p class="kg-panel-desc">{{ categoryInfo?.summary }}</p>
          <div class="kg-ai-box">
            <span>AI 分类解读</span>
            <p>{{ categoryAiBreakdown }}</p>
          </div>
          <div class="kg-trace-chain">
            <template v-for="(step, index) in categoryTrace" :key="step.label">
              <div class="kg-trace-step">
                <em>{{ step.label }}</em>
                <strong>{{ step.text }}</strong>
              </div>
              <span v-if="index < categoryTrace.length - 1" class="kg-trace-arrow">→</span>
            </template>
          </div>
          <div class="kg-panel-count">共 {{ categoryEntries.length }} 个节点</div>
          <div class="kg-panel-list">
            <button
              v-for="item in categoryEntries"
              :key="item.key"
              type="button"
              class="kg-panel-item"
              :title="item.title"
              @click="selectEntryFromPanel(item)"
            >
              <span>{{ item.title }}</span>
              <small>{{ item.sourceName || item.categoryLabel }}</small>
            </button>
          </div>
          <div class="kg-panel-actions">
            <button type="button" class="kg-action" @click="askCategory">问 AI：展开这个分类</button>
          </div>
        </template>

        <template v-else-if="selectedItem">
          <div class="kg-panel-tags">
            <span>{{ selectedItem.categoryLabel }}</span>
            <span v-if="selectedItem.version">v{{ selectedItem.version }}</span>
            <span class="is-standard">{{ selectedItem.sourceName || '平台知识库' }}</span>
          </div>
          <p class="kg-panel-desc">{{ selectedItem.summary || '暂无摘要' }}</p>
          <div v-if="selectedItem.calories" class="kg-macro-row">
            <span>约 {{ Math.round(selectedItem.calories) }} kcal/100g</span>
            <span v-if="selectedItem.protein">蛋白 {{ selectedItem.protein }}g</span>
            <span v-if="selectedItem.fat">脂肪 {{ selectedItem.fat }}g</span>
            <span v-if="selectedItem.carbs">碳水 {{ selectedItem.carbs }}g</span>
          </div>
          <div class="kg-ai-box">
            <span>AI 营养拆解</span>
            <p>{{ aiBreakdown(selectedItem) }}</p>
          </div>
          <div class="kg-trace-chain">
            <template v-for="(step, index) in selectedTrace" :key="step.label">
              <div class="kg-trace-step">
                <em>{{ step.label }}</em>
                <strong>{{ step.text }}</strong>
              </div>
              <span v-if="index < selectedTrace.length - 1" class="kg-trace-arrow">→</span>
            </template>
          </div>
          <div class="kg-panel-actions">
            <button type="button" class="kg-action kg-action--primary" @click="openSelected">查看完整知识</button>
            <button type="button" class="kg-action" @click="askSelected">问 AI 营养师</button>
          </div>
        </template>

        <template v-else-if="selectedSource">
          <p class="kg-panel-desc">{{ selectedSource.full }}</p>
          <div class="kg-ai-box">
            <span>AI 来源解读</span>
            <p>{{ sourceAiBreakdown }}</p>
          </div>
          <div class="kg-trace-chain">
            <template v-for="(step, index) in sourceTrace" :key="step.label">
              <div class="kg-trace-step">
                <em>{{ step.label }}</em>
                <strong>{{ step.text }}</strong>
              </div>
              <span v-if="index < sourceTrace.length - 1" class="kg-trace-arrow">→</span>
            </template>
          </div>
          <div v-if="sourceEntries.length" class="kg-panel-list">
            <button
              v-for="item in sourceEntries"
              :key="item.key"
              type="button"
              class="kg-panel-item"
              :title="item.title"
              @click="selectEntryFromPanel(item)"
            >
              <span>{{ item.title }}</span>
              <small>{{ item.categoryLabel }}</small>
            </button>
          </div>
          <div class="kg-panel-actions">
            <button type="button" class="kg-action" @click="askSource">问 AI：解读这份来源</button>
          </div>
        </template>
      </aside>
    </div>

    <div class="kg-category-strip">
      <button
        v-for="item in categoryButtons"
        :key="item.key"
        type="button"
        class="kg-category-btn"
        :class="{ 'is-active': selectedCategory === item.key }"
        :style="{ '--kg-accent': item.hex, '--kg-accent-rgb': item.rgb }"
        @click="selectCategoryKey(item.key)"
      >
        <i :style="{ background: item.hex }" />
        {{ item.label }}
      </button>
    </div>

    <div class="kg-foot">
      <span>中心：智膳智库</span>
      <span>内圈：六大分类</span>
      <span>球壳：知识条目节点</span>
      <span>最外层：权威来源 HUD</span>
    </div>
    </div>
  </Teleport>
</template>

<style scoped>
.kg-shell {
  position: relative;
  overflow: hidden;
  padding: 16px;
  border-radius: 22px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background:
    radial-gradient(circle at 74% 10%, rgba(56, 165, 248, 0.16), transparent 34%),
    radial-gradient(circle at 14% 88%, rgba(45, 226, 181, 0.12), transparent 34%),
    linear-gradient(155deg, #04181f 0%, #082832 48%, #0b2d3f 100%);
  box-shadow:
    0 18px 42px rgba(5, 36, 38, 0.2),
    inset 0 1px 0 rgba(160, 255, 236, 0.1);
  color: #d9fff4;
}

.kg-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.kg-kicker {
  color: #77b8ae;
  font-size: 8.5px;
  font-weight: 750;
  letter-spacing: 0.1em;
}

.kg-head h3 {
  margin: 3px 0 0;
  color: #e5fff8;
  font-size: 18px;
  font-weight: 800;
}

.kg-head-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  color: #87b9b0;
  font-size: 10px;
}

.kg-profile-chip {
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid rgba(255, 200, 87, 0.22);
  background: rgba(255, 200, 87, 0.08);
  color: #ffd68a;
}

.kg-count-chip {
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.22);
  background: rgba(7, 34, 54, 0.62);
  color: #a6e2f4;
  font-variant-numeric: tabular-nums;
}

.kg-reset-btn,
.kg-fullscreen-btn {
  padding: 5px 9px;
  border-radius: 999px;
  border: 1px solid rgba(45, 226, 181, 0.28);
  background: rgba(8, 38, 40, 0.7);
  color: #2de2b5;
  font-size: 9.5px;
  cursor: pointer;
}

.kg-fullscreen-btn {
  border-color: rgba(56, 189, 248, 0.28);
  color: #9fe9ff;
}

.kg-stage {
  position: relative;
  overflow: hidden;
  margin-top: 10px;
  border-radius: 18px;
  border: 1px solid rgba(56, 189, 248, 0.16);
  background:
    radial-gradient(ellipse at 50% 46%, rgba(24, 153, 176, 0.2) 0%, rgba(16, 76, 118, 0.12) 38%, transparent 68%),
    radial-gradient(circle at 22% 28%, rgba(58, 97, 184, 0.12), transparent 42%),
    radial-gradient(circle at 82% 76%, rgba(91, 70, 164, 0.1), transparent 40%),
    linear-gradient(180deg, #031320 0%, #051d2e 50%, #04131d 100%);
}

.kg-canvas {
  position: relative;
  width: 100%;
  height: 560px;
  touch-action: none;
}

/* canvas 铺满容器，尺寸由 WebGLRenderer 同步；避免高 DPR 下显示尺寸与 CSS2D 投影错位。 */
.kg-canvas :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
}

.kg-hud {
  position: absolute;
  z-index: 3;
  color: #58c9ba;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.1em;
  pointer-events: none;
  text-shadow: 0 0 8px rgba(45, 226, 181, 0.35);
}

.kg-hud--tl {
  left: 13px;
  top: 11px;
}
.kg-hud--tr {
  right: 13px;
  top: 11px;
  color: #66c7e8;
}
.kg-hud--bl {
  left: 13px;
  bottom: 11px;
}
.kg-hud--br {
  right: 13px;
  bottom: 11px;
  color: #8fe8ff;
}

.kg-tip {
  position: absolute;
  left: 14px;
  top: 48px;
  z-index: 4;
  display: grid;
  gap: 3px;
  max-width: 260px;
  padding: 8px 10px;
  border-radius: 11px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: rgba(4, 30, 32, 0.92);
  color: #effffb;
  font-size: 10px;
  line-height: 1.45;
  pointer-events: none;
  backdrop-filter: blur(12px);
}

.kg-tip strong {
  color: #8dffe1;
  font-size: 11px;
}

.kg-tip span {
  color: #b8dcd5;
}

/* 3D CSS2D 标签：外层锚点由渲染器定位，内层标签由 layoutLabels 避让。 */
:deep(.kg-label-anchor) {
  position: absolute;
  top: 0;
  left: 0;
  width: 0;
  height: 0;
  line-height: 0;
  pointer-events: none;
  will-change: transform;
}

:deep(.kg-label) {
  --kg-accent: #86e8d8;
  --kg-accent-rgb: 134, 232, 216;
  position: absolute;
  top: 0;
  left: 0;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 200px;
  padding: 3px 8px;
  border-radius: 8px;
  border: 1px solid rgba(var(--kg-accent-rgb), 0.32);
  background: linear-gradient(180deg, rgba(4, 22, 38, 0.92), rgba(3, 16, 30, 0.84));
  color: #e3f8ff;
  font-size: 10.5px;
  line-height: 1.25;
  white-space: nowrap;
  pointer-events: auto;
  cursor: pointer;
  transform: translate(-50%, -50%);
  text-shadow: 0 0 9px rgba(var(--kg-accent-rgb), 0.25);
  box-shadow:
    0 4px 14px rgba(0, 0, 0, 0.2),
    inset 0 0 0 1px rgba(255, 255, 255, 0.025);
  backdrop-filter: blur(8px);
  transition: opacity 160ms ease, border-color 160ms ease, box-shadow 160ms ease;
}

/* 名称前的色点是分类图例到 3D 节点的第二重映射，黄/白/蓝不再脱离分类随机出现。 */
:deep(.kg-label)::before {
  width: 5px;
  height: 5px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--kg-accent);
  box-shadow: 0 0 8px rgba(var(--kg-accent-rgb), 0.85);
  content: '';
}

:deep(.kg-label--category) {
  padding: 4px 9px;
  color: #e9fbff;
  font-size: 11px;
  font-weight: 750;
}

:deep(.kg-label--core) {
  display: inline-grid;
  grid-template-columns: auto auto;
  justify-content: center;
  row-gap: 1px;
  padding: 6px 11px 5px;
  border-color: rgba(var(--kg-accent-rgb), 0.58);
  background: linear-gradient(180deg, rgba(6, 44, 58, 0.95), rgba(4, 24, 40, 0.92));
  color: #c8fff9;
  font-size: 14px;
  font-weight: 850;
  letter-spacing: 0.04em;
  box-shadow:
    0 0 24px rgba(var(--kg-accent-rgb), 0.2),
    0 4px 16px rgba(0, 0, 0, 0.26);
}

:deep(.kg-label--core)::after {
  grid-column: 1 / -1;
  color: rgba(var(--kg-accent-rgb), 0.72);
  font-size: 6.5px;
  font-weight: 800;
  letter-spacing: 0.24em;
  content: 'CORE';
}

:deep(.kg-label--source) {
  padding: 3px 7px;
  background: rgba(4, 25, 43, 0.88);
  color: #c5e9ff;
  font-size: 10px;
  letter-spacing: 0.02em;
}

:deep(.kg-label--entry) {
  max-width: 170px;
  color: #dff6ff;
  font-size: 10.5px;
  line-height: 1.35;
  text-align: left;
  white-space: normal;
  overflow-wrap: anywhere;
}

:deep(.kg-label.is-active) {
  border-color: rgba(var(--kg-accent-rgb), 0.72);
  background: linear-gradient(180deg, rgba(8, 48, 66, 0.96), rgba(4, 28, 44, 0.94));
  color: #ffffff;
  box-shadow:
    0 0 20px rgba(var(--kg-accent-rgb), 0.28),
    0 4px 14px rgba(0, 0, 0, 0.22);
}

:deep(.kg-label.is-match) {
  border-color: rgba(var(--kg-accent-rgb), 0.66);
  box-shadow:
    0 0 16px rgba(var(--kg-accent-rgb), 0.22),
    0 4px 14px rgba(0, 0, 0, 0.18);
}

:deep(.kg-label.is-dim) {
  opacity: 0.32;
}

/* 聚焦分支时，其他分类/来源的名称跟着淡出；只淡文字，不隐藏，方便重新点选。 */
:deep(.kg-label.is-muted) {
  opacity: 0.2;
  filter: saturate(0.55);
}

.kg-panel {
  --kg-accent: #86e8d8;
  --kg-accent-rgb: 134, 232, 216;
  position: absolute;
  top: 44px;
  right: 12px;
  bottom: 36px;
  z-index: 5;
  width: min(310px, calc(100% - 24px));
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 13px;
  overflow: auto;
  border-radius: 16px;
  border: 1px solid rgba(var(--kg-accent-rgb), 0.34);
  background: linear-gradient(165deg, rgba(4, 23, 43, 0.95), rgba(3, 16, 31, 0.93));
  box-shadow:
    0 14px 34px rgba(0, 0, 0, 0.3),
    inset 0 1px 0 rgba(var(--kg-accent-rgb), 0.08);
  backdrop-filter: blur(16px);
}

.kg-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.kg-panel-head > div:first-child {
  min-width: 0;
}

.kg-panel-head-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
}

.kg-panel-reset {
  padding: 4px 7px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.26);
  background: rgba(7, 36, 48, 0.85);
  color: #9fe9ff;
  font-size: 8px;
  line-height: 1.2;
  cursor: pointer;
}

.kg-panel-reset:hover {
  border-color: rgba(45, 226, 181, 0.55);
  color: #dffbf4;
}

.kg-panel-kicker {
  color: #6fa69e;
  font-size: 8px;
  font-weight: 750;
  letter-spacing: 0.1em;
}

.kg-panel-head h4 {
  margin: 3px 0 0;
  color: #effffb;
  font-size: 14px;
  line-height: 1.35;
}

.kg-panel-close {
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: rgba(5, 38, 40, 0.8);
  color: #93d9cc;
  cursor: pointer;
}

.kg-panel-desc {
  margin: 0;
  color: #a6c9c1;
  font-size: 10.5px;
  line-height: 1.6;
}

.kg-panel-count {
  color: #6da99d;
  font-size: 9.5px;
}

.kg-panel-list {
  display: grid;
  gap: 5px;
}

.kg-panel-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 3px;
  padding: 7px 9px;
  border-radius: 9px;
  border: 1px solid rgba(56, 189, 248, 0.13);
  background: rgba(7, 38, 41, 0.6);
  color: #d4f5ed;
  text-align: left;
  cursor: pointer;
}

.kg-panel-item:hover {
  border-color: rgba(45, 226, 181, 0.45);
}

.kg-panel-item span {
  min-width: 0;
  font-size: 10.5px;
  line-height: 1.45;
  white-space: normal;
  overflow-wrap: anywhere;
  text-overflow: clip;
  overflow: visible;
}

.kg-panel-item small {
  min-width: 0;
  overflow: hidden;
  color: #73a99e;
  font-size: 8.5px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-panel-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.kg-panel-tags span,
.kg-macro-row span {
  padding: 3px 6px;
  border-radius: 999px;
  background: rgba(var(--kg-accent-rgb), 0.11);
  color: var(--kg-accent);
  font-size: 8.5px;
}

.kg-panel-tags .is-standard {
  color: #ffd68a;
  background: rgba(255, 200, 87, 0.1);
}

.kg-macro-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.kg-ai-box {
  padding: 9px 10px;
  border-radius: 11px;
  border: 1px solid rgba(var(--kg-accent-rgb), 0.2);
  background: linear-gradient(180deg, rgba(var(--kg-accent-rgb), 0.07), rgba(6, 24, 42, 0.55));
}

.kg-ai-box span {
  color: var(--kg-accent);
  font-size: 9px;
  font-weight: 700;
}

.kg-ai-box p {
  margin: 4px 0 0;
  color: #a6c9c1;
  font-size: 10px;
  line-height: 1.55;
}

.kg-trace-chain {
  display: grid;
  gap: 5px;
}

.kg-trace-step {
  display: grid;
  gap: 2px;
  padding: 6px 8px;
  border-radius: 9px;
  border: 1px solid rgba(45, 226, 181, 0.12);
  background: rgba(6, 34, 36, 0.56);
}

.kg-trace-step em {
  color: #67b8aa;
  font-size: 8px;
  font-style: normal;
  letter-spacing: 0.05em;
}

.kg-trace-step strong {
  color: #c9eee5;
  font-size: 9.5px;
  font-weight: 500;
  line-height: 1.45;
}

.kg-trace-arrow {
  color: #3abca2;
  font-size: 11px;
  line-height: 1;
  text-align: center;
}

.kg-panel-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: auto;
  padding-top: 4px;
}

.kg-action {
  flex: 1;
  min-width: 110px;
  padding: 8px 9px;
  border-radius: 10px;
  border: 1px solid rgba(45, 226, 181, 0.24);
  background: rgba(7, 39, 41, 0.8);
  color: #a9e8dc;
  font-size: 10px;
  cursor: pointer;
}

.kg-action--primary {
  border-color: transparent;
  background: linear-gradient(135deg, #18bb94, #168dae);
  color: #031b1d;
  font-weight: 800;
}

.kg-foot {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin-top: 10px;
  color: #86b4ab;
  font-size: 9.5px;
}

.kg-category-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.kg-category-btn {
  --kg-accent: #86e8d8;
  --kg-accent-rgb: 134, 232, 216;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border-radius: 999px;
  border: 1px solid rgba(var(--kg-accent-rgb), 0.24);
  background: rgba(8, 38, 40, 0.62);
  color: rgba(var(--kg-accent-rgb), 0.86);
  font-size: 9.5px;
  cursor: pointer;
  transition: border-color 160ms ease, color 160ms ease, background 160ms ease;
}

.kg-category-btn i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  box-shadow: 0 0 7px rgba(var(--kg-accent-rgb), 0.8);
}

.kg-category-btn:hover {
  border-color: rgba(var(--kg-accent-rgb), 0.42);
  color: #effffb;
}

.kg-category-btn.is-active {
  border-color: rgba(var(--kg-accent-rgb), 0.72);
  color: var(--kg-accent);
  background: rgba(12, 55, 56, 0.8);
  box-shadow: 0 0 14px rgba(var(--kg-accent-rgb), 0.16);
}

/* 全屏：让星系画布吃掉屏幕高度，而不是只把外层卡片拉高。 */
.kg-shell:fullscreen,
.kg-shell.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 1000;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  width: 100vw;
  height: 100vh;
  border-radius: 0;
  padding: 18px 22px;
  background:
    radial-gradient(circle at 78% 14%, rgba(56, 189, 248, 0.16), transparent 32%),
    radial-gradient(circle at 16% 84%, rgba(45, 226, 181, 0.12), transparent 30%),
    linear-gradient(155deg, #031213 0%, #061f22 55%, #082831 100%);
}

.kg-shell:fullscreen .kg-stage,
.kg-shell.is-fullscreen .kg-stage {
  flex: 1;
  min-height: 0;
}

.kg-shell:fullscreen .kg-canvas,
.kg-shell.is-fullscreen .kg-canvas {
  height: 100%;
}

.kg-shell:fullscreen .kg-head h3,
.kg-shell.is-fullscreen .kg-head h3 {
  font-size: 20px;
}

@media (max-width: 767px) {
  .kg-canvas {
    height: 420px;
  }

  .kg-head {
    flex-wrap: wrap;
  }

  .kg-head-meta {
    justify-content: flex-start;
  }

  .kg-panel {
    position: static;
    width: auto;
    margin: 0 10px 10px;
    max-height: 360px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .kg-foot {
    display: none;
  }
}
</style>
