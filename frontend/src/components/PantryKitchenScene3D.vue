<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { BokehPass } from 'three/examples/jsm/postprocessing/BokehPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import type { PantryItem, RecipePlan } from '@/api/types'

interface KitchenProfile {
  conditions?: string[]
  goals?: string[]
  allergies?: string[]
  notes?: string
}

type KitchenTheme = 'clay' | 'tech'
type KitchenTone = 'fresh' | 'expiring' | 'expired'

interface ItemEntry {
  item: PantryItem
  group: any
  halo: any
  /** 食材所在柜格的固定锚点（不随食材呼吸/浮动，标签就贴在这里） */
  anchor: any
  baseY: number
  baseScale: number
  tone: KitchenTone
  phase: number
  /** 食材在 3×3 柜格中的列/行，用于把标签排成稳定的弧形分列。 */
  slotColumn: number
  slotRow: number
}

interface LabelRect {
  left: number
  top: number
  width: number
  height: number
}

interface Flyer {
  object: any
  start: any
  control: any
  end: any
  startedAt: number
  duration: number
  baseX: number
  baseY: number
  baseZ: number
  clone: boolean
}

interface Steamer {
  sprite: any
  life: number
  speed: number
  spread: number
  baseScale: number
  phase: number
}

interface BokehDust {
  sprite: any
  baseY: number
  amp: number
  phase: number
}

const props = withDefaults(
  defineProps<{
    items?: PantryItem[]
    profile?: KitchenProfile
    plan?: RecipePlan | null
    planning?: boolean
    cooking?: boolean
    cookTick?: number
    celebrateTick?: number
    theme?: KitchenTheme
    immersive?: boolean
    hudHeight?: number
    footerHeight?: number
    cabinetOpen?: boolean
    selectedId?: number | null
    drawerOpen?: boolean
    bookOpen?: boolean
    bookPage?: number
    bookPageCount?: number
    bookPageTitle?: string
    bookPageSubtitle?: string
    bookPageLines?: string[]
    compactLabels?: boolean
    cookMealIndex?: number
    cookIngredients?: string[]
  }>(),
  {
    items: () => [],
    profile: () => ({}),
    plan: null,
    planning: false,
    cooking: false,
    cookTick: 0,
    celebrateTick: 0,
    theme: 'clay',
    immersive: false,
    hudHeight: 104,
    footerHeight: 0,
    cabinetOpen: false,
    selectedId: null,
    drawerOpen: false,
    bookOpen: false,
    bookPage: 0,
    bookPageCount: 1,
    bookPageTitle: '智膳家庭菜谱',
    bookPageSubtitle: '',
    bookPageLines: () => [],
    compactLabels: false,
    cookMealIndex: 0,
    cookIngredients: () => [],
  },
)

const emit = defineEmits<{
  ready: []
  error: []
  selectChef: []
  selectItem: [item: PantryItem]
  toggleCabinet: []
  toggleBook: []
}>()

const hostRef = ref<HTMLElement | null>(null)
const labelRefs = new Map<number, HTMLElement>()
const summaryLabelRefs = new Map<string, HTMLElement>()
const cabinetHovered = ref(false)
const bookCalloutRef = ref<HTMLElement | null>(null)
const overflowLabelRef = ref<HTMLElement | null>(null)

const STATUS_ORDER: Record<string, number> = { expired: 0, expiring: 1, fresh: 2, no_expiry: 3 }

const sortedItems = computed(() =>
  [...props.items].sort((a, b) => {
    const statusDiff = (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9)
    if (statusDiff !== 0) return statusDiff
    return Number(a.days_left ?? 999) - Number(b.days_left ?? 999)
  }),
)
const visibleItems = computed(() => sortedItems.value.slice(0, 9))
const hiddenItems = computed(() => sortedItems.value.slice(9))
const overflowSummary = computed(() =>
  hiddenItems.value.length
    ? `另有 ${hiddenItems.value.length} 种：${hiddenItems.value
        .slice(0, 4)
        .map((item) => item.name)
        .join('、')}${hiddenItems.value.length > 4 ? '…' : ''}`
    : '',
)

function toneOf(item: PantryItem): KitchenTone {
  if (item.status === 'expired') return 'expired'
  if (item.status === 'expiring') return 'expiring'
  return 'fresh'
}

/**
 * 默认只露出最紧急的 4 个「名称+数量」标签；
 * 打开柜门、选中食材或鼠标悬停冰箱时再展开全部明细（最多 9 个柜格）。
 */
const previewItemIds = computed(() =>
  new Set(sortedItems.value.slice(0, props.compactLabels ? 2 : 4).map((item) => item.id)),
)
const showItemLabels = computed(
  () =>
    Boolean(props.cabinetOpen) ||
    Number(props.selectedId || 0) > 0 ||
    cabinetHovered.value,
)

/**
 * 默认只露 4 个重点/临期标签，剩余食材用一条「查看全部 N 项」提示收口；
 * 点提示或柜门后展开全部 9 个陈列格，再点一次收起。
 */
const overflowText = computed(() => {
  const total = props.items.length
  if (!total) return ''
  if (!props.cabinetOpen) {
    // 选中食材或悬停柜体时标签已经自动展开，不再重复显示“查看全部”入口。
    if (showItemLabels.value) return ''
    return total > previewItemIds.value.size ? `查看全部${total}项` : ''
  }
  if (overflowSummary.value) return `${overflowSummary.value} · 收起`
  return '收起全部标签'
})

const fridgeSummaryLabels = computed(() => {
  if (props.items.length) return []
  return [
    { key: 'empty', text: '库存 0 种', tone: 'fresh' as KitchenTone, anchor: new THREE.Vector3(cabinetBase.x, 2.64, cabinetBase.z + 0.43) },
    { key: 'hint', text: '打开柜门', tone: 'fresh' as KitchenTone, anchor: new THREE.Vector3(cabinetBase.x, 2.2, cabinetBase.z + 0.43) },
  ]
})

const bookHasPlan = computed(() => Boolean(props.plan?.meals?.length))

function setSummaryLabelRef(key: string, el: unknown) {
  if (el instanceof HTMLElement) summaryLabelRefs.set(key, el)
  else summaryLabelRefs.delete(key)
}

function setLabelRef(id: number, el: unknown) {
  if (el instanceof HTMLElement) labelRefs.set(id, el)
  else labelRefs.delete(id)
}

const labelSizes = new Map<number, { width: number; height: number }>()
const summaryLabelSizes = new Map<string, { width: number; height: number }>()
let overflowLabelSize = { width: 0, height: 0 }

/** 标签宽度会随“柜门展开 / 沉浸字号”变化，缓存实际尺寸，避免每帧读取布局。 */
function measureLabelSizes() {
  for (const entry of itemEntries) {
    const element = labelRefs.get(entry.item.id)
    if (!element) continue
    const width = element.offsetWidth
    const height = element.offsetHeight
    if (width > 0 && height > 0) labelSizes.set(entry.item.id, { width, height })
  }
  for (const label of fridgeSummaryLabels.value) {
    const element = summaryLabelRefs.get(label.key)
    if (!element) continue
    const width = element.offsetWidth
    const height = element.offsetHeight
    if (width > 0 && height > 0) summaryLabelSizes.set(label.key, { width, height })
  }
  const overflow = overflowLabelRef.value
  if (overflow) {
    const width = overflow.offsetWidth
    const height = overflow.offsetHeight
    if (width > 0 && height > 0) overflowLabelSize = { width, height }
  }
}

function overlapArea(a: LabelRect, b: LabelRect) {
  const width = Math.min(a.left + a.width, b.left + b.width) - Math.max(a.left, b.left)
  const height = Math.min(a.top + a.height, b.top + b.height) - Math.max(a.top, b.top)
  return width > 0 && height > 0 ? width * height : 0
}

/**
 * 以柜格锚点为基准做标签避让：
 * 优先正上方，随后逐级上下/左右错开；每个候选位置都限制在舞台安全区内。
 */
function findLabelSpot(
  baseLeft: number,
  baseTop: number,
  width: number,
  height: number,
  placed: LabelRect[],
  bounds: { left: number; top: number; right: number; bottom: number },
) {
  const stepX = Math.max(30, width * 0.68)
  const stepY = height + 7
  const offsets: Array<[number, number]> = [
    [0, 0],
    [0, -1],
    [0, 1],
    [1, 0],
    [-1, 0],
    [0, -2],
    [0, 2],
    [1, -1],
    [-1, -1],
    [1, 1],
    [-1, 1],
    [1, -2],
    [-1, -2],
    [1, 2],
    [-1, 2],
    [0, -3],
    [0, 3],
    [2, 0],
    [-2, 0],
    [2, -1],
    [-2, -1],
    [2, 1],
    [-2, 1],
    [0, -4],
    [0, 4],
    [2, -2],
    [-2, -2],
    [2, 2],
    [-2, 2],
  ]

  let best: LabelRect | null = null
  let bestOverlap = Number.POSITIVE_INFINITY
  for (const [ox, oy] of offsets) {
    const left = clamp(baseLeft + ox * stepX, bounds.left, Math.max(bounds.left, bounds.right - width))
    const top = clamp(baseTop + oy * stepY, bounds.top, Math.max(bounds.top, bounds.bottom - height))
    const rect: LabelRect = { left, top, width, height }
    let overlap = 0
    for (const other of placed) overlap += overlapArea(rect, other)
    if (overlap === 0) return rect
    if (overlap < bestOverlap) {
      bestOverlap = overlap
      best = rect
    }
  }
  return best || {
    left: clamp(baseLeft, bounds.left, Math.max(bounds.left, bounds.right - width)),
    top: clamp(baseTop, bounds.top, Math.max(bounds.top, bounds.bottom - height)),
    width,
    height,
  }
}

/* -------------------------------------------------------------------------- */
/* 生命周期状态                                                               */
/* -------------------------------------------------------------------------- */
let renderer: any = null
let scene: any = null
let camera: any = null
let controls: any = null
let composer: any = null
let bokehPass: any = null
let raf = 0
let running = false
let visible = true
let elapsed = 0
let lastFrame = 0
let lastInteraction = -999
let userInteracting = false
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let cleanupListeners: Array<() => void> = []
let pointerDown = { x: 0, y: 0, time: 0 }
let pointerDirty = false
let hoverThrottle = 0

let roomGroup: any = null
let cabinetItemsGroup: any = null
let interactive: any[] = []
let itemInteractive: any[] = []
let itemEntries: ItemEntry[] = []
let doorPivots: { left: any; right: any } | null = null
let drawerGroups: Array<{ group: any; open: boolean }> = []
let cabinetBase = { x: -2.85, y: 0, z: -2.75 }
let slotLocalX = [-0.7, 0, 0.7]
let slotBaseY = [0.3, 1.26, 2.22]
let slotLocalZ = 0.08

let chefRoot: any = null
let chefBody: any = null
let chefHead: any = null
let chefHat: any = null
let chefArmWave: any = null
let chefArmSpatula: any = null
let chefEyes: any[] = []
let chefShadow: any = null
let chefRimLight: any = null
/**
 * 角色只保留很小的 Y 轴偏转，正面站立：
 * 5.7° 已足够让身体略朝操作台，又不会让中轴线看起来歪斜。
 */
let chefBaseRotation = 0.1
/**
 * 厨师移到操作台正前方、地毯中心偏左的位置：
 * - x=0.3 离开冰箱与台面之间的缝隙，站在地毯主要区域；
 * - z=0.82 在台前一步，双脚完整落在毯面上；
 * - yaw=0.1 仅 5.7°，正对镜头、略偏向操作台。
 */
const CHEF_HOME = { x: 0.3, z: 0.82, yaw: 0.1 }
/** 角色整体缩到 86%，约比原版小 14%，避免像手办一样顶满画面。 */
const CHEF_SCALE = 0.86
// 灶台在厨师右前方，进入烹饪时先转身面向灶台，再走到台前；完成后回到 3/4 正面。
const CHEF_STOVE = { x: 1.82, z: -0.25, yaw: CHEF_HOME.yaw + Math.PI }
const CHEF_COOK_TURN_TIME = 0.7
const CHEF_COOK_WALK_TIME = 1.1
const CHEF_COOK_SETTLE_TIME = 0.28
const CHEF_COOK_PREP_TIME = 0.38
const CHEF_COOK_DEPLOY_TIME =
  CHEF_COOK_TURN_TIME + CHEF_COOK_WALK_TIME + CHEF_COOK_SETTLE_TIME + CHEF_COOK_PREP_TIME
/**
 * 相机固定在房间中轴线上，形成接近一点透视的正面构图：
 * - FOV 收到 38°，避免广角把地板网格和侧墙拉斜；
 * - 机位移到 z=9.3m 的正前方，略高于角色胸口，只保留约 7° 的轻俯角；
 * - lookAt 落在后墙与角色之间，后墙水平、左右墙线对称收束；
 * - 房间前墙顺势延到 10.6m，给窄 FOV 留足取景距离，不裁掉冰箱和灶台。
 */
const DEFAULT_FOV = 38
const DRAWER_MAX_SHIFT = 4.2
const BOOK_SHIFT_PX = 96
/** 抽屉打开时额外后撤约 7%，让厨师和灶台退到抽屉左侧安全区。 */
const DRAWER_DOLLY = 0.55
/** 烹饪步骤是更宽的右侧抽屉；同样要给厨师和灶台让出可见区域。 */
const COOK_DRAWER_WIDTH = 680
const CAMERA_TARGET = new THREE.Vector3(0, 1.5, -1.8)
const CAMERA_POSITION = new THREE.Vector3(0, 2.8, 9.3)

/**
 * 围合房间尺寸。正面机位需要比旧版更长的进深：
 * 相机 z=9.3，前墙在 10.6，始终留在室内；
 * 地面/天花板向四周多铺 1m 以上，避免任何轻微旋转看到地台边缘。
 */
const ROOM = {
  halfWidth: 6.6,
  backZ: -3.36,
  frontZ: 10.6,
  ceilingY: 4.9,
  centerZ: 3.62,
  depth: 13.96,
}

let currentDrawerShift = 0
let currentDrawerDolly = 0

function cameraDistance() {
  if (camera && controls) return camera.position.distanceTo(controls.target)
  return CAMERA_POSITION.distanceTo(CAMERA_TARGET)
}

/**
 * 最后一道保险：无论拖拽、滚轮还是抽屉横向让位叠加到什么极端角度，
 * 相机位置都被夹在四面墙以内，绝不穿出前墙/侧墙看到黑边。
 */
function clampCameraInsideRoom() {
  if (!camera || !controls) return
  const margin = 0.42
  camera.position.x = clamp(
    camera.position.x,
    -ROOM.halfWidth + margin,
    ROOM.halfWidth - margin,
  )
  camera.position.z = clamp(
    camera.position.z,
    ROOM.backZ + margin,
    ROOM.frontZ - margin,
  )
  camera.position.y = clamp(camera.position.y, 1.15, ROOM.ceilingY - 0.28)
  camera.lookAt(controls.target)
}

/**
 * 抽屉不是贴边浮层，而是真正吃掉了右侧宽度。
 * 这里只做水平让位与轻微后撤，不再为了“塞下整间房”把 FOV 拉到 70°；
 * 一旦 FOV 变大，厨师会从 38% 缩到 25%，正好违背“完整室内构图”的目标。
 */
function sideDrawerWidth(width: number) {
  if (props.drawerOpen) return Math.min(520, width * 0.94)
  if (props.cooking) return Math.min(COOK_DRAWER_WIDTH, width * 0.94)
  return 0
}

function baseFov() {
  return DEFAULT_FOV
}

/**
 * 画布仍铺满舞台，但相机取景区向左让出抽屉宽度。
 * 保持 38° 基准 FOV，只靠平移和后撤让出空间，人物比例稳定。
 */
function drawerFov() {
  return baseFov()
}

/**
 * 抽屉打开时把取景中心向右侧世界点偏移，画面里的厨房整体向左让位。
 * 这里必须取正值：负值会让整间厨房缩到画面右侧，恰好被抽屉盖住。
 */
function drawerViewShift() {
  const host = hostRef.value
  const width = host?.clientWidth || 1204
  const drawerWidth = sideDrawerWidth(width)
  if (!drawerWidth) return 0
  const height = host?.clientHeight || 838
  const fov = drawerFov()
  const distance = Math.max(0.5, cameraDistance())
  const visibleHeight = 2 * distance * Math.tan(THREE.MathUtils.degToRad(fov / 2))
  const pixelsPerWorld = height / Math.max(0.001, visibleHeight)
  return Math.min(DRAWER_MAX_SHIFT, drawerWidth / 2 / Math.max(1, pixelsPerWorld))
}

/**
 * 菜谱面板固定在左侧。它展开时把 3D 厨房整体向右让出约 96px，
 * 这样 chef、灶台和台面上的 3D 菜谱书不会被左侧纸页面板盖住。
 */
function bookViewShift() {
  if (!props.bookOpen || props.drawerOpen || props.cooking) return 0
  const host = hostRef.value
  const height = host?.clientHeight || 838
  const fov = drawerFov()
  const distance = Math.max(0.5, cameraDistance())
  const visibleHeight = 2 * distance * Math.tan(THREE.MathUtils.degToRad(fov / 2))
  const pixelsPerWorld = height / Math.max(0.001, visibleHeight)
  return -Math.min(1.3, BOOK_SHIFT_PX / Math.max(1, pixelsPerWorld))
}

function viewShift() {
  return drawerViewShift() + bookViewShift()
}

function drawerDollyTarget() {
  const width = hostRef.value?.clientWidth || 1204
  return sideDrawerWidth(width) > 0 ? DRAWER_DOLLY : 0
}

function applyDrawerDolly(delta: number) {
  if (!camera || !controls || Math.abs(delta) < 0.001) return
  const direction = camera.position.clone().sub(controls.target)
  if (direction.lengthSq() < 0.0001) return
  camera.position.addScaledVector(direction.normalize(), delta)
}

function syncDrawerView() {
  if (!camera || !controls) return
  // 先完成抽屉后撤，再按新的机位重算 FOV 和水平位移，避免三者互相追赶。
  const dolly = drawerDollyTarget()
  if (Math.abs(dolly - currentDrawerDolly) > 0.001) {
    applyDrawerDolly(dolly - currentDrawerDolly)
    currentDrawerDolly = dolly
  }
  const nextFov = drawerFov()
  if (Math.abs(camera.fov - nextFov) > 0.01) {
    camera.fov = nextFov
    camera.updateProjectionMatrix()
  }
  const shift = viewShift()
  const delta = shift - currentDrawerShift
  if (Math.abs(delta) > 0.001) {
    camera.position.x += delta
    controls.target.x += delta
    currentDrawerShift = shift
  }
  controls.update()
  clampCameraInsideRoom()
}

let chefCookStartedAt = -999
let chefCookUntil = -999
let chefCookActionAt = -999
const chefCookFrom = { x: CHEF_HOME.x, z: CHEF_HOME.z, yaw: CHEF_HOME.yaw }
let nextBlink = 2.2
let blinkUntil = 0
let waveUntil = 0
type ChefFocus = 'idle' | 'ingredients' | 'stove' | 'book'
let chefFocus: ChefFocus = 'idle'
let chefFocusStartedAt = -999
let chefFocusUntil = -999
let chefHeadYaw = 0
let chefGestureWeight = 0
let lastSelectedForChef: number | null = null

let potGroup: any = null
let potTop = new THREE.Vector3(2.7, 1.78, -1.35)
let fireRing: any = null
let fireLight: any = null
let fireMaterial: any = null
let steamers: Steamer[] = []
let steamBoostUntil = 0
let knifeGroup: any = null
let knifeBaseY = 1.2

let flyers: Flyer[] = []
let autoCookUntil = 0
let celebrateUntil = 0
let lastCookTick = 0
let lastCelebrateTick = 0

/* 3D 智膳家庭菜谱：奶油封面、薄荷/暖橙点缀、可开合和翻页 */
// 菜谱书放在台面靠前、偏右的位置：菜谱面板从左侧展开时，它和厨师仍在右半边可见。
const BOOK_POSITION = { x: 1.62, y: 1.055, z: -0.94 }
const BOOK_SIZE = { width: 0.58, height: 0.72, depth: 0.08 }
let bookRoot: any = null
let bookCoverPivot: any = null
let bookRightPage: any = null
let bookLeftPage: any = null
let bookLeafPivot: any = null
let bookLeafMesh: any = null
let bookOpenAmount = 0
let bookFlipStartedAt = -999
let bookFlipDirection = 1
const BOOK_FLIP_DURATION = 0.56
let bookLeftTexture: any = null
let bookRightTexture: any = null
let bookLastPage = 0

let hemiLight: any = null
let ambientLight: any = null
let keyLight: any = null
let windowLight: any = null
let lampLight: any = null
let cabinetLight: any = null
let rimLight: any = null
let leftWarmLight: any = null
let ceilingLight: any = null
let floorMesh: any = null
let windowPane: any = null

let bgClay: any = null
let bgTech: any = null
let tileClay: any = null
let tileTech: any = null
let windowTexture: any = null
let dotTexture: any = null
let ringTexture: any = null
let sharedTextures = new Set<any>()
let dustMaterial: any = null
let dustPoints: any = null
let bokehDust: BokehDust[] = []

const themeMaterials: Record<string, any> = {}
const themeGlass: any[] = []

const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
const clock = { last: 0 }

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function lerp(a: number, b: number, t: number) {
  return a + (b - a) * t
}

function disposeSubtree(root: any) {
  if (!root) return
  root.traverse((object: any) => {
    object.geometry?.dispose?.()
    const materials = Array.isArray(object.material)
      ? object.material
      : object.material
        ? [object.material]
        : []
    materials.forEach((material: any) => {
      for (const key of ['map', 'emissiveMap', 'alphaMap', 'roughnessMap']) {
        const texture = material?.[key]
        if (texture && !sharedTextures.has(texture)) texture.dispose?.()
      }
      material?.dispose?.()
    })
  })
}

/* -------------------------------------------------------------------------- */
/* 程序化纹理                                                                 */
/* -------------------------------------------------------------------------- */
function makeCanvasTexture(
  width: number,
  height: number,
  draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void,
) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (ctx) draw(ctx, width, height)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.anisotropy = Math.min(8, renderer?.capabilities?.getMaxAnisotropy?.() || 1)
  return texture
}

function seededRandom(seed: number) {
  let state = seed || 1
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}

function makeBackdrop(theme: KitchenTheme) {
  const texture = makeCanvasTexture(1024, 640, (ctx, w, h) => {
    const tech = theme === 'tech'
    const grad = ctx.createLinearGradient(0, 0, 0, h)
    if (tech) {
      grad.addColorStop(0, '#02070e')
      grad.addColorStop(0.52, '#06202e')
      grad.addColorStop(1, '#0a2b3a')
    } else {
      grad.addColorStop(0, '#061720')
      grad.addColorStop(0.5, '#0d313b')
      grad.addColorStop(1, '#2a2d35')
    }
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)

    const warm = ctx.createRadialGradient(w * 0.72, h * 0.34, 20, w * 0.72, h * 0.34, w * 0.6)
    if (tech) {
      warm.addColorStop(0, 'rgba(62, 224, 255, 0.32)')
      warm.addColorStop(0.45, 'rgba(22, 120, 160, 0.15)')
      warm.addColorStop(1, 'rgba(0, 0, 0, 0)')
    } else {
      warm.addColorStop(0, 'rgba(255, 183, 112, 0.48)')
      warm.addColorStop(0.45, 'rgba(238, 120, 96, 0.16)')
      warm.addColorStop(1, 'rgba(0, 0, 0, 0)')
    }
    ctx.fillStyle = warm
    ctx.fillRect(0, 0, w, h)

    const cool = ctx.createRadialGradient(w * 0.16, h * 0.68, 10, w * 0.16, h * 0.68, w * 0.5)
    cool.addColorStop(0, tech ? 'rgba(30, 140, 255, 0.24)' : 'rgba(80, 211, 177, 0.22)')
    cool.addColorStop(1, 'rgba(0, 0, 0, 0)')
    ctx.fillStyle = cool
    ctx.fillRect(0, 0, w, h)

    const rnd = seededRandom(tech ? 97 : 53)
    for (let index = 0; index < 34; index += 1) {
      const x = rnd() * w
      const y = rnd() * h
      const radius = 12 + rnd() * 72
      const alpha = 0.03 + rnd() * 0.09
      const dot = ctx.createRadialGradient(x, y, 0, x, y, radius)
      const color = tech
        ? index % 3 === 0
          ? '120, 230, 255'
          : '60, 150, 220'
        : index % 3 === 0
          ? '255, 218, 156'
          : index % 3 === 1
            ? '255, 150, 120'
            : '116, 226, 196'
      dot.addColorStop(0, `rgba(${color}, ${alpha})`)
      dot.addColorStop(0.7, `rgba(${color}, ${alpha * 0.4})`)
      dot.addColorStop(1, `rgba(${color}, 0)`)
      ctx.fillStyle = dot
      ctx.beginPath()
      ctx.arc(x, y, radius, 0, Math.PI * 2)
      ctx.fill()
    }

    for (let index = 0; index < 70; index += 1) {
      const x = rnd() * w
      const y = rnd() * h * 0.7
      const radius = 0.6 + rnd() * 1.6
      ctx.fillStyle = tech ? 'rgba(170, 242, 255, 0.42)' : 'rgba(255, 238, 198, 0.4)'
      ctx.beginPath()
      ctx.arc(x, y, radius, 0, Math.PI * 2)
      ctx.fill()
    }

    const vignette = ctx.createRadialGradient(w / 2, h / 2, h * 0.15, w / 2, h / 2, w * 0.72)
    vignette.addColorStop(0, 'rgba(0, 0, 0, 0)')
    vignette.addColorStop(1, 'rgba(0, 0, 0, 0.42)')
    ctx.fillStyle = vignette
    ctx.fillRect(0, 0, w, h)
  })
  sharedTextures.add(texture)
  return texture
}

function makeTileTexture(theme: KitchenTheme) {
  const texture = makeCanvasTexture(512, 512, (ctx, w, h) => {
    const tech = theme === 'tech'
    const colors = tech
      ? ['#0b1f2b', '#0e2836', '#0a1924', '#12303f']
      : ['#c6875f', '#e0ac82', '#d5976d', '#edbf99']
    ctx.fillStyle = tech ? '#050e15' : '#4d2f24'
    ctx.fillRect(0, 0, w, h)
    const size = w / 4
    for (let row = 0; row < 4; row += 1) {
      for (let col = 0; col < 4; col += 1) {
        const color = colors[(row + col) % colors.length]
        const x = col * size + 6
        const y = row * size + 6
        const s = size - 12
        const radius = tech ? 8 : 24
        ctx.fillStyle = color
        ctx.beginPath()
        ctx.roundRect(x, y, s, s, radius)
        ctx.fill()
        const gloss = ctx.createLinearGradient(x, y, x + s, y + s)
        gloss.addColorStop(0, 'rgba(255,255,255,0.13)')
        gloss.addColorStop(0.45, 'rgba(255,255,255,0)')
        gloss.addColorStop(1, 'rgba(0,0,0,0.12)')
        ctx.fillStyle = gloss
        ctx.beginPath()
        ctx.roundRect(x, y, s, s, radius)
        ctx.fill()
        if (tech) {
          ctx.strokeStyle = 'rgba(80, 220, 255, 0.24)'
          ctx.lineWidth = 2
          ctx.beginPath()
          ctx.roundRect(x + 12, y + 12, s - 24, s - 24, 6)
          ctx.stroke()
        }
      }
    }
  })
  texture.wrapS = THREE.RepeatWrapping
  texture.wrapT = THREE.RepeatWrapping
  texture.repeat.set(4, 3)
  sharedTextures.add(texture)
  return texture
}

function makeWindowTexture() {
  const texture = makeCanvasTexture(512, 384, (ctx, w, h) => {
    const grad = ctx.createLinearGradient(0, 0, 0, h)
    grad.addColorStop(0, '#ffe9b8')
    grad.addColorStop(0.42, '#ffc477')
    grad.addColorStop(0.78, '#ff8f6f')
    grad.addColorStop(1, '#c96568')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)

    const sun = ctx.createRadialGradient(w * 0.68, h * 0.34, 4, w * 0.68, h * 0.34, 88)
    sun.addColorStop(0, 'rgba(255, 252, 226, 1)')
    sun.addColorStop(0.45, 'rgba(255, 238, 168, 0.9)')
    sun.addColorStop(1, 'rgba(255, 220, 150, 0)')
    ctx.fillStyle = sun
    ctx.beginPath()
    ctx.arc(w * 0.68, h * 0.34, 88, 0, Math.PI * 2)
    ctx.fill()

    const cloud = (x: number, y: number, scale: number, alpha: number) => {
      ctx.fillStyle = `rgba(255, 245, 226, ${alpha})`
      for (const [dx, dy, r] of [
        [0, 0, 34],
        [28, 8, 26],
        [-30, 8, 24],
        [12, -14, 24],
      ]) {
        ctx.beginPath()
        ctx.arc(x + dx * scale, y + dy * scale, r * scale, 0, Math.PI * 2)
        ctx.fill()
      }
    }
    cloud(w * 0.3, h * 0.3, 0.8, 0.42)
    cloud(w * 0.78, h * 0.56, 0.55, 0.22)

    ctx.fillStyle = 'rgba(156, 86, 92, 0.55)'
    ctx.beginPath()
    ctx.moveTo(0, h * 0.78)
    ctx.quadraticCurveTo(w * 0.26, h * 0.62, w * 0.48, h * 0.78)
    ctx.quadraticCurveTo(w * 0.7, h * 0.7, w, h * 0.8)
    ctx.lineTo(w, h)
    ctx.lineTo(0, h)
    ctx.closePath()
    ctx.fill()
  })
  sharedTextures.add(texture)
  return texture
}

function makeDotTexture() {
  const texture = makeCanvasTexture(128, 128, (ctx, w, h) => {
    const grad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2)
    grad.addColorStop(0, 'rgba(255,255,255,1)')
    grad.addColorStop(0.34, 'rgba(255,255,255,0.72)')
    grad.addColorStop(0.72, 'rgba(255,255,255,0.18)')
    grad.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)
  })
  sharedTextures.add(texture)
  return texture
}

function makeRingTexture() {
  const texture = makeCanvasTexture(128, 128, (ctx, w, h) => {
    const grad = ctx.createRadialGradient(w / 2, h / 2, w * 0.18, w / 2, h / 2, w * 0.5)
    grad.addColorStop(0, 'rgba(255,255,255,0)')
    grad.addColorStop(0.5, 'rgba(255,255,255,0)')
    grad.addColorStop(0.66, 'rgba(255,255,255,0.95)')
    grad.addColorStop(0.78, 'rgba(255,255,255,0.35)')
    grad.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)
  })
  sharedTextures.add(texture)
  return texture
}

/* -------------------------------------------------------------------------- */
/* 材质与几何辅助                                                             */
/* -------------------------------------------------------------------------- */
function clay(color: number, options: Record<string, unknown> = {}) {
  return new THREE.MeshPhysicalMaterial({
    color,
    roughness: 0.64,
    metalness: 0.02,
    clearcoat: 0.22,
    clearcoatRoughness: 0.58,
    sheen: 0.32,
    sheenRoughness: 0.82,
    sheenColor: new THREE.Color(0xffffff),
    ...options,
  })
}

function roundedBox(
  width: number,
  height: number,
  depth: number,
  radius: number,
  material: any,
  x = 0,
  y = 0,
  z = 0,
) {
  const geometry = new RoundedBoxGeometry(
    width,
    height,
    depth,
    2,
    Math.max(0.01, Math.min(radius, Math.min(width, height, depth) / 2 - 0.002)),
  )
  const mesh = new THREE.Mesh(geometry, material)
  mesh.position.set(x, y, z)
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function simpleBox(width: number, height: number, depth: number, material: any, x = 0, y = 0, z = 0) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), material)
  mesh.position.set(x, y, z)
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function sphere(radius: number, material: any, x = 0, y = 0, z = 0, sx = 1, sy = 1, sz = 1) {
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(radius, 20, 14), material)
  mesh.position.set(x, y, z)
  mesh.scale.set(sx, sy, sz)
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function cylinder(
  radiusTop: number,
  radiusBottom: number,
  height: number,
  material: any,
  x = 0,
  y = 0,
  z = 0,
  openEnded = false,
) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radiusTop, radiusBottom, height, 24, 1, openEnded), material)
  mesh.position.set(x, y, z)
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function registerInteractive(object: any, data: Record<string, unknown>, itemOwned = false) {
  object.traverse((child: any) => {
    if (!child.isMesh) return
    Object.assign(child.userData, data)
    if (itemOwned) child.userData.__itemOwned = true
    interactive.push(child)
    if (itemOwned) itemInteractive.push(child)
  })
}

/* -------------------------------------------------------------------------- */
/* 场景搭建                                                                   */
/* -------------------------------------------------------------------------- */
function buildLights() {
  hemiLight = new THREE.HemisphereLight(0xbff4ff, 0x633c2e, 1.25)
  ambientLight = new THREE.AmbientLight(0xffe4c8, 0.34)
  scene.add(hemiLight, ambientLight)

  keyLight = new THREE.DirectionalLight(0xffd7a6, 2.6)
  // 主光必须放在天花板下方，否则会被新增的围合屋顶挡住，室内会整体发黑。
  keyLight.position.set(4.2, 4.25, 4.25)
  keyLight.castShadow = true
  keyLight.shadow.mapSize.set(1024, 1024)
  keyLight.shadow.camera.near = 1
  keyLight.shadow.camera.far = 20
  keyLight.shadow.camera.left = -6
  keyLight.shadow.camera.right = 6
  keyLight.shadow.camera.top = 7
  keyLight.shadow.camera.bottom = -1
  keyLight.shadow.bias = -0.0006
  keyLight.shadow.radius = 4
  scene.add(keyLight)

  windowLight = new THREE.PointLight(0xffb36b, 38, 11, 2)
  windowLight.position.set(2.5, 3.15, -2.4)
  scene.add(windowLight)

  lampLight = new THREE.PointLight(0xffd39a, 26, 8, 2)
  lampLight.position.set(1.35, 3.1, 0.15)
  scene.add(lampLight)

  cabinetLight = new THREE.PointLight(0x8fffe0, 14, 5.5, 2)
  cabinetLight.position.set(-2.85, 2.1, -2.18)
  scene.add(cabinetLight)

  rimLight = new THREE.PointLight(0x6be3ff, 16, 10, 2)
  rimLight.position.set(-4.4, 3.2, 2.2)
  scene.add(rimLight)

  // 左侧深蓝墙面以前没有光源，画面会空出一大块；用暖色壁灯打亮置物架。
  leftWarmLight = new THREE.PointLight(0xffb36b, 20, 7.5, 2)
  leftWarmLight.position.set(-4.55, 3.35, -2.2)
  scene.add(leftWarmLight)

  // 天花板暖光：补亮前厅和左右侧墙，避免相机拉远后墙角变黑。
  ceilingLight = new THREE.PointLight(0xffdfb4, 15, 12, 2)
  ceilingLight.position.set(0.2, 4.3, 2.5)
  scene.add(ceilingLight)

  fireLight = new THREE.PointLight(0xff7b3a, 0, 4, 2)
  fireLight.position.set(2.7, 1.25, -1.35)
  scene.add(fireLight)

  // 窗户方向的暖色边缘光：从角色右后方擦过肩膀和帽子，
  // 让白色厨师服从背景里“脱”出来，而不是像一张贴片手办。
  chefRimLight = new THREE.PointLight(0xffbd7a, 9.5, 5.2, 2)
  chefRimLight.position.set(1.95, 2.65, -1.85)
  scene.add(chefRimLight)
}

function buildRoom() {
  roomGroup = new THREE.Group()
  scene.add(roomGroup)

  const doubleSide = THREE.DoubleSide
  const roomWidth = ROOM.halfWidth * 2
  const floorWidth = roomWidth + 1.6
  const floorDepth = ROOM.depth + 2.2

  // 地面先铺到墙外，相机再放在房间内部，任何角度都不会看到地台四边。
  themeMaterials.floor = new THREE.MeshStandardMaterial({
    map: tileClay,
    color: 0xffffff,
    roughness: 0.82,
    metalness: 0.02,
    side: doubleSide,
  })
  floorMesh = new THREE.Mesh(new THREE.PlaneGeometry(floorWidth, floorDepth), themeMaterials.floor)
  floorMesh.rotation.x = -Math.PI / 2
  floorMesh.position.set(0, 0, ROOM.centerZ)
  floorMesh.receiveShadow = true
  roomGroup.add(floorMesh)

  // 后墙 + 左右侧墙 + 前墙：四面围合，形成真正可旋转的室内空间。
  themeMaterials.wall = clay(0x2b6262, {
    roughness: 0.9,
    clearcoat: 0.04,
    sheen: 0.14,
    side: doubleSide,
  })
  const wall = new THREE.Mesh(
    new THREE.PlaneGeometry(roomWidth + 0.4, ROOM.ceilingY),
    themeMaterials.wall,
  )
  wall.position.set(0, ROOM.ceilingY / 2, ROOM.backZ)
  wall.receiveShadow = true
  roomGroup.add(wall)

  themeMaterials.sideWall = clay(0x245457, {
    roughness: 0.93,
    clearcoat: 0.02,
    sheen: 0.12,
    side: doubleSide,
  })
  const leftWall = new THREE.Mesh(
    new THREE.PlaneGeometry(ROOM.depth + 1.6, ROOM.ceilingY),
    themeMaterials.sideWall,
  )
  leftWall.rotation.y = Math.PI / 2
  leftWall.position.set(-ROOM.halfWidth, ROOM.ceilingY / 2, ROOM.centerZ)
  leftWall.receiveShadow = true
  roomGroup.add(leftWall)

  const rightWall = new THREE.Mesh(
    new THREE.PlaneGeometry(ROOM.depth + 1.6, ROOM.ceilingY),
    themeMaterials.sideWall,
  )
  rightWall.rotation.y = -Math.PI / 2
  rightWall.position.set(ROOM.halfWidth, ROOM.ceilingY / 2, ROOM.centerZ)
  rightWall.receiveShadow = true
  roomGroup.add(rightWall)

  // 前墙在相机背后，但在转视角和拉远时负责封死“虚空/黑边”。
  themeMaterials.frontWall = clay(0x28605f, {
    roughness: 0.91,
    clearcoat: 0.03,
    side: doubleSide,
  })
  const frontWall = new THREE.Mesh(
    new THREE.PlaneGeometry(roomWidth + 0.4, ROOM.ceilingY),
    themeMaterials.frontWall,
  )
  frontWall.rotation.y = Math.PI
  frontWall.position.set(0, ROOM.ceilingY / 2, ROOM.frontZ)
  frontWall.receiveShadow = true
  roomGroup.add(frontWall)

  buildCeiling()
  buildRoomTrim()

  // 墙面护板 / 装饰线
  themeMaterials.wallTrim = clay(0x4a7c74, { roughness: 0.86, clearcoat: 0.06 })
  for (let index = 0; index < 6; index += 1) {
    const panel = roundedBox(2.1, 1.1, 0.06, 0.05, themeMaterials.wallTrim, -5 + index * 2.15, 0.78, ROOM.backZ + 0.055)
    panel.castShadow = false
    roomGroup.add(panel)
  }
  const rail = roundedBox(12.4, 0.08, 0.1, 0.04, themeMaterials.wallTrim, 0, 1.38, ROOM.backZ + 0.075)
  rail.castShadow = false
  roomGroup.add(rail)

  // 地毯
  themeMaterials.rug = clay(0xe78776, { roughness: 0.98, clearcoat: 0, sheen: 0.1 })
  const rug = new THREE.Mesh(new THREE.CircleGeometry(1.62, 48), themeMaterials.rug)
  rug.rotation.x = -Math.PI / 2
  rug.position.set(1.0, 0.014, 0.75)
  rug.receiveShadow = true
  roomGroup.add(rug)
  const rugRing = new THREE.Mesh(
    new THREE.RingGeometry(1.42, 1.58, 48),
    new THREE.MeshBasicMaterial({ color: 0xffd9b5, transparent: true, opacity: 0.28, side: THREE.DoubleSide }),
  )
  rugRing.rotation.x = -Math.PI / 2
  rugRing.position.set(1.0, 0.018, 0.75)
  roomGroup.add(rugRing)

  buildWindow()
  buildWallShelf()
  buildLeftWallDecor()
  buildAboveFridgeDecor()
  buildPendantLamp()
  buildAmbientDust()
}

/** 天花板、木横梁、筒灯和吊顶线脚，补足“完整屋子”的上边界。 */
function buildCeiling() {
  themeMaterials.ceiling = clay(0xe9dcc8, {
    roughness: 0.96,
    clearcoat: 0.02,
    side: THREE.DoubleSide,
  })
  const ceiling = new THREE.Mesh(
    new THREE.PlaneGeometry(ROOM.halfWidth * 2 + 1.6, ROOM.depth + 2.2),
    themeMaterials.ceiling,
  )
  ceiling.rotation.x = Math.PI / 2
  ceiling.position.set(0, ROOM.ceilingY, ROOM.centerZ)
  ceiling.receiveShadow = true
  roomGroup.add(ceiling)

  themeMaterials.beam = clay(0x8d5b3d, { roughness: 0.8, clearcoat: 0.06 })
  const beamY = ROOM.ceilingY - 0.18
  for (const z of [-2.35, 0.95, 4.25]) {
    roomGroup.add(
      roundedBox(
        ROOM.halfWidth * 2 + 1.2,
        0.2,
        0.24,
        0.04,
        themeMaterials.beam,
        0,
        beamY,
        z,
      ),
    )
  }
  roomGroup.add(
    roundedBox(0.22, 0.2, ROOM.depth + 0.8, 0.04, themeMaterials.beam, 0, beamY, ROOM.centerZ),
  )

  // 筒灯发光面，给天花板一点暖色节奏，也避免顶部出现一整块暗面。
  const recessMat = new THREE.MeshBasicMaterial({ color: 0xffe6b8, toneMapped: false })
  for (const x of [-3.4, 0, 3.4]) {
    const disc = new THREE.Mesh(new THREE.CircleGeometry(0.16, 24), recessMat)
    disc.rotation.x = Math.PI / 2
    disc.position.set(x, ROOM.ceilingY - 0.025, 2.5)
    roomGroup.add(disc)
  }
}

/** 踢脚线、顶角线、墙角护木，让四面墙真正“接”起来。 */
function buildRoomTrim() {
  themeMaterials.baseboard = clay(0xd7c2a1, { roughness: 0.78, clearcoat: 0.08 })
  const baseboard = themeMaterials.baseboard
  roomGroup.add(
    roundedBox(ROOM.halfWidth * 2 - 0.12, 0.24, 0.1, 0.025, baseboard, 0, 0.12, ROOM.backZ + 0.07),
  )
  roomGroup.add(
    roundedBox(ROOM.halfWidth * 2 - 0.12, 0.24, 0.1, 0.025, baseboard, 0, 0.12, ROOM.frontZ - 0.07),
  )
  roomGroup.add(
    roundedBox(0.1, 0.24, ROOM.depth - 0.12, 0.025, baseboard, -ROOM.halfWidth + 0.07, 0.12, ROOM.centerZ),
  )
  roomGroup.add(
    roundedBox(0.1, 0.24, ROOM.depth - 0.12, 0.025, baseboard, ROOM.halfWidth - 0.07, 0.12, ROOM.centerZ),
  )

  // 顶角线
  const crownY = ROOM.ceilingY - 0.12
  roomGroup.add(
    roundedBox(ROOM.halfWidth * 2 - 0.1, 0.12, 0.1, 0.025, baseboard, 0, crownY, ROOM.backZ + 0.07),
  )
  roomGroup.add(
    roundedBox(ROOM.halfWidth * 2 - 0.1, 0.12, 0.1, 0.025, baseboard, 0, crownY, ROOM.frontZ - 0.07),
  )
  roomGroup.add(
    roundedBox(0.1, 0.12, ROOM.depth - 0.1, 0.025, baseboard, -ROOM.halfWidth + 0.07, crownY, ROOM.centerZ),
  )
  roomGroup.add(
    roundedBox(0.1, 0.12, ROOM.depth - 0.1, 0.025, baseboard, ROOM.halfWidth - 0.07, crownY, ROOM.centerZ),
  )

  // 四根墙角护木
  for (const x of [-ROOM.halfWidth + 0.08, ROOM.halfWidth - 0.08]) {
    for (const z of [ROOM.backZ + 0.08, ROOM.frontZ - 0.08]) {
      const post = roundedBox(0.14, ROOM.ceilingY - 0.2, 0.14, 0.025, baseboard, x, (ROOM.ceilingY - 0.2) / 2, z)
      post.castShadow = false
      roomGroup.add(post)
    }
  }
}

function buildWindow() {
  const group = new THREE.Group()
  group.position.set(2.55, 3.3, -3.3)
  roomGroup.add(group)

  const pane = new THREE.Mesh(
    new THREE.PlaneGeometry(2.35, 1.85),
    new THREE.MeshBasicMaterial({ map: windowTexture, toneMapped: false }),
  )
  pane.position.z = 0.035
  group.add(pane)
  windowPane = pane

  themeMaterials.windowFrame = clay(0x7d4c37, { roughness: 0.7, clearcoat: 0.1 })
  const frameWidth = 0.13
  const outerW = 2.62
  const outerH = 2.12
  group.add(roundedBox(outerW, frameWidth, 0.14, 0.04, themeMaterials.windowFrame, 0, outerH / 2, 0.08))
  group.add(roundedBox(outerW, frameWidth, 0.14, 0.04, themeMaterials.windowFrame, 0, -outerH / 2, 0.08))
  group.add(roundedBox(frameWidth, outerH, 0.14, 0.04, themeMaterials.windowFrame, -outerW / 2, 0, 0.08))
  group.add(roundedBox(frameWidth, outerH, 0.14, 0.04, themeMaterials.windowFrame, outerW / 2, 0, 0.08))
  group.add(roundedBox(0.07, 1.85, 0.09, 0.03, themeMaterials.windowFrame, 0, 0, 0.09))
  group.add(roundedBox(2.35, 0.07, 0.09, 0.03, themeMaterials.windowFrame, 0, 0, 0.09))
  const sill = roundedBox(2.82, 0.12, 0.26, 0.05, themeMaterials.windowFrame, 0, -outerH / 2 - 0.06, 0.16)
  group.add(sill)

  // 窗帘：用带波浪起伏的薄片，增加体积感
  const curtainGeom = new THREE.PlaneGeometry(0.62, 2.15, 12, 1)
  const positions = curtainGeom.attributes.position
  for (let index = 0; index < positions.count; index += 1) {
    const x = positions.getX(index)
    positions.setZ(index, Math.sin((x / 0.62) * Math.PI * 4) * 0.07)
  }
  curtainGeom.computeVertexNormals()
  const curtainMat = clay(0xd98f7c, {
    roughness: 0.95,
    clearcoat: 0,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0.92,
  })
  themeMaterials.curtain = curtainMat
  const leftCurtain = new THREE.Mesh(curtainGeom, curtainMat)
  leftCurtain.position.set(-1.42, 0.02, 0.2)
  leftCurtain.castShadow = true
  group.add(leftCurtain)
  const rightCurtain = new THREE.Mesh(curtainGeom, curtainMat)
  rightCurtain.position.set(1.42, 0.02, 0.2)
  rightCurtain.castShadow = true
  group.add(rightCurtain)

  const rod = cylinder(0.035, 0.035, 3.2, themeMaterials.windowFrame, 0, 1.18, 0.2)
  rod.rotation.z = Math.PI / 2
  group.add(rod)

  // 窗台暖光光束
  const beamTexture = makeCanvasTexture(128, 256, (ctx, w, h) => {
    const grad = ctx.createLinearGradient(0, 0, 0, h)
    grad.addColorStop(0, 'rgba(255, 211, 140, 0.5)')
    grad.addColorStop(0.5, 'rgba(255, 186, 114, 0.16)')
    grad.addColorStop(1, 'rgba(255, 170, 100, 0)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 0, w, h)
  })
  const beam = new THREE.Mesh(
    new THREE.PlaneGeometry(2.4, 4.2),
    new THREE.MeshBasicMaterial({
      map: beamTexture,
      transparent: true,
      opacity: 0.36,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    }),
  )
  beam.position.set(0.35, -1.6, 0.55)
  beam.rotation.x = -0.24
  beam.rotation.z = -0.18
  beam.userData.__beamTexture = beamTexture
  group.add(beam)
}

function buildWallShelf() {
  const group = new THREE.Group()
  group.position.set(-0.35, 2.95, -3.18)
  roomGroup.add(group)

  themeMaterials.shelfWood = clay(0xb78354, { roughness: 0.78, clearcoat: 0.06 })
  group.add(roundedBox(2.25, 0.09, 0.38, 0.04, themeMaterials.shelfWood, 0, 0, 0))
  const bracketMat = clay(0x6f4b36)
  group.add(roundedBox(0.1, 0.32, 0.3, 0.03, bracketMat, -0.82, -0.2, -0.02))
  group.add(roundedBox(0.1, 0.32, 0.3, 0.03, bracketMat, 0.82, -0.2, -0.02))

  const jarColors = [0xe8b56c, 0xc97858, 0x7fbf9d, 0xf2d6a2]
  jarColors.forEach((color, index) => {
    const jarMat = clay(color, {
      roughness: 0.32,
      clearcoat: 0.65,
      clearcoatRoughness: 0.2,
      transparent: true,
      opacity: 0.9,
    })
    const jar = cylinder(0.13, 0.14, 0.32, jarMat, -0.72 + index * 0.46, 0.2, 0)
    group.add(jar)
    const lidMat = clay(0x7a4b35)
    group.add(cylinder(0.14, 0.14, 0.07, lidMat, -0.72 + index * 0.46, 0.4, 0))
    group.add(sphere(0.12, clay(0xf4e8d2), -0.72 + index * 0.46, 0.2, 0, 1, 0.55, 1))
  })
}

function buildLeftWallDecor() {
  const group = new THREE.Group()
  group.position.set(-5.05, 0, -3.25)
  roomGroup.add(group)

  // 暖橡木饰面 + 竖向格栅，替换原本一整块深蓝空墙。
  const panelMat = clay(0xd6a873, { roughness: 0.82, clearcoat: 0.05 })
  const slatMat = clay(0xb78252, { roughness: 0.86, clearcoat: 0.03 })
  group.add(roundedBox(1.9, 2.78, 0.055, 0.08, panelMat, 0, 2.52, 0))
  for (let index = 0; index < 6; index += 1) {
    group.add(roundedBox(0.04, 2.56, 0.04, 0.02, slatMat, -0.75 + index * 0.3, 2.52, 0.045))
  }

  themeMaterials.leftShelfWood = clay(0x9a6a44, { roughness: 0.76, clearcoat: 0.08 })
  const shelfWood = themeMaterials.leftShelfWood
  group.add(roundedBox(1.78, 0.085, 0.34, 0.04, shelfWood, 0, 2.98, 0.15))
  group.add(roundedBox(1.78, 0.085, 0.34, 0.04, shelfWood, 0, 2.12, 0.15))
  // 小托架，避免层板悬空。
  group.add(roundedBox(0.08, 0.22, 0.25, 0.025, shelfWood, -0.65, 2.84, 0.06))
  group.add(roundedBox(0.08, 0.22, 0.25, 0.025, shelfWood, 0.65, 2.84, 0.06))
  group.add(roundedBox(0.08, 0.2, 0.25, 0.025, shelfWood, -0.65, 1.99, 0.06))
  group.add(roundedBox(0.08, 0.2, 0.25, 0.025, shelfWood, 0.65, 1.99, 0.06))

  // 上层：几本米色食谱 + 果酱罐，给左侧一点生活感。
  const bookColors = [0xefa76c, 0xd98c78, 0x8dbfa6]
  bookColors.forEach((color, index) => {
    const book = roundedBox(0.11, 0.32, 0.24, 0.02, clay(color), -0.58 + index * 0.15, 3.18, 0.15)
    book.rotation.z = index === 2 ? 0.16 : -0.04 + index * 0.03
    group.add(book)
  })
  const jarMat = clay(0xe9c58f, {
    roughness: 0.34,
    clearcoat: 0.55,
    transparent: true,
    opacity: 0.9,
  })
  group.add(cylinder(0.11, 0.125, 0.26, jarMat, 0.42, 3.14, 0.15))
  group.add(cylinder(0.12, 0.12, 0.06, clay(0x80523a), 0.42, 3.3, 0.15))
  group.add(sphere(0.075, clay(0xffefc8), 0.42, 3.18, 0.15, 1, 0.7, 1))

  // 下层：一盆香草 + 小陶罐。
  const potMat = clay(0xd58962, { roughness: 0.72, clearcoat: 0.08 })
  group.add(cylinder(0.16, 0.13, 0.24, potMat, -0.42, 2.28, 0.15))
  const leafMat = clay(0x62ad82, { roughness: 0.7, clearcoat: 0.05 })
  for (let index = 0; index < 5; index += 1) {
    const leaf = sphere(
      0.105,
      leafMat,
      -0.52 + index * 0.05,
      2.52 + (index % 2) * 0.08,
      0.15 + Math.sin(index * 1.4) * 0.07,
      0.75,
      1.1,
      0.55,
    )
    leaf.rotation.z = (index - 2) * 0.18
    group.add(leaf)
  }
  group.add(cylinder(0.12, 0.1, 0.2, clay(0xc7d9c8), 0.36, 2.26, 0.15))
  group.add(cylinder(0.13, 0.13, 0.05, clay(0x7e5640), 0.36, 2.39, 0.15))

  // 暖光壁灯本体，与 leftWarmLight 一起照亮左侧。
  const sconceMat = clay(0xffd49a, {
    roughness: 0.35,
    clearcoat: 0.3,
    emissive: 0xff9b50,
    emissiveIntensity: 0.72,
  })
  group.add(cylinder(0.2, 0.28, 0.22, sconceMat, 0, 3.67, 0.16))
  group.add(sphere(0.13, new THREE.MeshBasicMaterial({ color: 0xffe6bb, toneMapped: false }), 0, 3.55, 0.18))
}

function buildAboveFridgeDecor() {
  const group = new THREE.Group()
  group.position.set(-3.28, 3.48, -3.23)
  roomGroup.add(group)

  // 冰箱上方的暖色小餐牌/层板：抽屉展开时左侧仍能看到的暖色细节。
  group.add(roundedBox(1.44, 0.72, 0.055, 0.06, clay(0xdfb57f, { roughness: 0.84, clearcoat: 0.04 }), 0, 0.43, 0))
  for (let index = 0; index < 4; index += 1) {
    group.add(roundedBox(0.035, 0.58, 0.03, 0.015, clay(0xbe8b59), -0.48 + index * 0.32, 0.43, 0.045))
  }
  const shelf = clay(0x9a6a44, { roughness: 0.78, clearcoat: 0.06 })
  group.add(roundedBox(1.52, 0.07, 0.3, 0.03, shelf, 0, 0.04, 0.14))

  const bookColors = [0xe9a66c, 0xcf8776, 0x87b79f]
  bookColors.forEach((color, index) => {
    const book = roundedBox(0.1, 0.29, 0.22, 0.018, clay(color), -0.56 + index * 0.14, 0.22, 0.14)
    book.rotation.z = index === 2 ? 0.14 : -0.03 + index * 0.025
    group.add(book)
  })
  group.add(cylinder(0.1, 0.115, 0.22, clay(0xe8c38c, { roughness: 0.34, clearcoat: 0.5 }), 0.3, 0.18, 0.14))
  group.add(cylinder(0.11, 0.11, 0.05, clay(0x7f5138), 0.3, 0.32, 0.14))
  group.add(cylinder(0.13, 0.11, 0.2, clay(0xc77e5d), 0.62, 0.17, 0.14))
  const leafMat = clay(0x62ad82)
  for (let index = 0; index < 4; index += 1) {
    group.add(sphere(0.09, leafMat, 0.56 + index * 0.055, 0.34 + (index % 2) * 0.07, 0.14 + Math.sin(index) * 0.05, 0.75, 1, 0.55))
  }
}

function buildPendantLamp() {
  const group = new THREE.Group()
  group.name = 'pendantLamp'
  group.position.set(1.35, 4.55, 0.15)
  roomGroup.add(group)

  const cableMat = new THREE.MeshStandardMaterial({ color: 0x2a2622, roughness: 0.8 })
  // 4.9m 的新吊顶下，电线从灯罩顶端连到天花板，不再穿出屋顶。
  const cable = cylinder(0.015, 0.015, 1.35, cableMat, 0, -0.325, 0)
  cable.name = 'pendantLampCable'
  group.add(cable)
  group.add(cylinder(0.11, 0.11, 0.06, cableMat, 0, 0.33, 0))

  const shadeMat = clay(0xffc07c, {
    roughness: 0.5,
    clearcoat: 0.22,
    emissive: 0xff9a4d,
    emissiveIntensity: 0.35,
    side: THREE.DoubleSide,
  })
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.62, 0.52, 28, 1, true), shadeMat)
  shade.name = 'pendantLampShade'
  shade.position.y = -1.0
  shade.castShadow = true
  group.add(shade)
  const innerMat = new THREE.MeshBasicMaterial({ color: 0xffe3b1, side: THREE.BackSide })
  const inner = new THREE.Mesh(new THREE.ConeGeometry(0.58, 0.48, 28, 1, true), innerMat)
  inner.position.y = -1.0
  group.add(inner)

  const bulbMat = new THREE.MeshBasicMaterial({ color: 0xfff1ce, toneMapped: false })
  const bulb = sphere(0.13, bulbMat, 0, -1.08, 0)
  group.add(bulb)
  // 吊灯必须保持 4.55 的悬挂高度；这里不能把 group.y 重置为 0。
  // 否则灯罩和灯泡会落到地面以下，只剩一截黑色电线像无主的细杆一样立在厨师身后。
}

function buildAmbientDust() {
  const rnd = seededRandom(113)
  const positions: number[] = []
  for (let index = 0; index < 110; index += 1) {
    positions.push(
      (rnd() - 0.5) * 11,
      0.6 + rnd() * 4.6,
      -3.1 + rnd() * 5.4,
    )
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  dustMaterial = new THREE.PointsMaterial({
    map: dotTexture,
    color: 0xffe1b2,
    size: 0.055,
    transparent: true,
    opacity: 0.5,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  dustPoints = new THREE.Points(geometry, dustMaterial)
  roomGroup.add(dustPoints)

  // 远景 bokeh 光斑，强化景深与空间层次
  const bokehColors = [0xffc98b, 0x8fffe0, 0xff9c8f, 0x7dd3ff]
  for (let index = 0; index < 10; index += 1) {
    const material = new THREE.SpriteMaterial({
      map: dotTexture,
      color: bokehColors[index % bokehColors.length],
      transparent: true,
      opacity: 0.11 + rnd() * 0.08,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    const sprite = new THREE.Sprite(material)
    const size = 0.8 + rnd() * 1.5
    sprite.scale.set(size, size, 1)
    const baseY = 1.2 + rnd() * 3.6
    sprite.position.set((rnd() - 0.5) * 10, baseY, -3.05 + rnd() * 0.2)
    sprite.userData.__bokeh = true
    roomGroup.add(sprite)
    bokehDust.push({ sprite, baseY, amp: 0.1 + rnd() * 0.25, phase: rnd() * Math.PI * 2 })
  }
}

/* -------------------------------------------------------------------------- */
/* 智能食材柜                                                                 */
/* -------------------------------------------------------------------------- */
function buildCabinet() {
  const group = new THREE.Group()
  group.position.set(cabinetBase.x, cabinetBase.y, cabinetBase.z)
  roomGroup.add(group)

  themeMaterials.cabinetFrame = clay(0xd9c8a7, { roughness: 0.58, clearcoat: 0.22 })
  themeMaterials.cabinetInner = new THREE.MeshStandardMaterial({
    color: 0x0c252c,
    roughness: 0.86,
    metalness: 0.05,
    emissive: 0x0a3437,
    emissiveIntensity: 0.35,
  })
  themeMaterials.cabinetShelf = clay(0xbfa889, { roughness: 0.65, clearcoat: 0.12 })
  themeMaterials.cabinetLed = new THREE.MeshBasicMaterial({ color: 0x8fffe0, toneMapped: false })
  themeMaterials.glass = new THREE.MeshPhysicalMaterial({
    color: 0xbff8e8,
    roughness: 0.08,
    metalness: 0,
    transparent: true,
    opacity: 0.2,
    depthWrite: false,
    side: THREE.DoubleSide,
  })
  themeGlass.push(themeMaterials.glass)
  themeMaterials.handle = clay(0xf0c27a, {
    roughness: 0.28,
    metalness: 0.55,
    clearcoat: 0.4,
    emissive: 0x55300f,
    emissiveIntensity: 0.15,
  })

  const frame = themeMaterials.cabinetFrame
  const halfW = 1.25
  const height = 3.34

  group.add(roundedBox(0.14, height, 0.88, 0.06, frame, -halfW, height / 2, 0))
  group.add(roundedBox(0.14, height, 0.88, 0.06, frame, halfW, height / 2, 0))
  group.add(roundedBox(2.64, 0.15, 0.88, 0.06, frame, 0, height, 0))
  group.add(roundedBox(2.64, 0.2, 0.88, 0.06, frame, 0, 0.1, 0))
  group.add(roundedBox(2.38, 3.0, 0.08, 0.02, themeMaterials.cabinetInner, 0, height / 2 + 0.03, -0.4))

  const shelfYs = [1.16, 2.12, 3.06]
  shelfYs.forEach((y) => {
    group.add(roundedBox(2.38, 0.075, 0.78, 0.02, themeMaterials.cabinetShelf, 0, y, 0.0))
  })
  // 分格竖隔板
  for (const x of [-0.4, 0.4]) {
    for (let row = 0; row < 3; row += 1) {
      const centerY = (slotBaseY[row] + shelfYs[row] - 0.14) / 2
      group.add(roundedBox(0.05, 0.76, 0.66, 0.015, themeMaterials.cabinetShelf, x, centerY, -0.02))
    }
  }
  // 内部灯带
  for (const x of [-1.14, 1.14]) {
    const led = roundedBox(0.035, 2.9, 0.04, 0.015, themeMaterials.cabinetLed, x, 1.68, 0.36)
    led.castShadow = false
    group.add(led)
  }

  // 柜门
  const doorZ = 0.44
  const leftPivot = new THREE.Group()
  leftPivot.position.set(-halfW, 0, doorZ)
  const rightPivot = new THREE.Group()
  rightPivot.position.set(halfW, 0, doorZ)
  group.add(leftPivot, rightPivot)
  doorPivots = { left: leftPivot, right: rightPivot }

  const buildDoor = (pivot: any, direction: 1 | -1) => {
    const doorGroup = new THREE.Group()
    pivot.add(doorGroup)
    const width = 1.2
    const doorHeight = 3.06
    const centerX = direction * (width / 2)
    const glass = roundedBox(width - 0.1, doorHeight - 0.14, 0.025, 0.02, themeMaterials.glass, centerX, 1.68, 0)
    glass.castShadow = false
    glass.receiveShadow = false
    glass.renderOrder = 2
    doorGroup.add(glass)

    const bars: any[] = []
    bars.push(roundedBox(width, 0.085, 0.06, 0.03, frame, centerX, 3.16, 0.02))
    bars.push(roundedBox(width, 0.085, 0.06, 0.03, frame, centerX, 0.2, 0.02))
    bars.push(roundedBox(0.075, doorHeight, 0.06, 0.03, frame, direction * 0.04, 1.68, 0.02))
    bars.push(roundedBox(0.075, doorHeight, 0.06, 0.03, frame, direction * (width - 0.04), 1.68, 0.02))
    bars.forEach((bar) => doorGroup.add(bar))

    const handle = roundedBox(0.055, 0.42, 0.12, 0.03, themeMaterials.handle, direction * (width - 0.13), 1.66, 0.1)
    doorGroup.add(handle)

    // 玻璃上的柔和反光条
    const glint = new THREE.Mesh(
      new THREE.PlaneGeometry(0.08, doorHeight - 0.45),
      new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.08,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    )
    glint.position.set(centerX + direction * 0.2, 1.7, 0.03)
    glint.rotation.z = direction * 0.18
    doorGroup.add(glint)

    registerInteractive(handle, { kind: 'door' })
    registerInteractive(bars[2], { kind: 'door' })
    registerInteractive(bars[3], { kind: 'door' })
  }
  buildDoor(leftPivot, 1)
  buildDoor(rightPivot, -1)

  // 柜顶装饰
  const topDecor = new THREE.Group()
  topDecor.position.set(0.82, 3.35, -0.05)
  group.add(topDecor)
  topDecor.add(roundedBox(0.34, 0.28, 0.3, 0.06, clay(0xd8a46e), 0, 0.14, 0))
  const leafMat = clay(0x64b88b)
  for (let index = 0; index < 5; index += 1) {
    const leaf = sphere(0.12, leafMat, Math.cos(index * 1.26) * 0.16, 0.4 + (index % 2) * 0.08, Math.sin(index * 1.26) * 0.12, 0.9, 0.55, 0.7)
    leaf.rotation.z = index * 0.7
    topDecor.add(leaf)
  }

  cabinetItemsGroup = new THREE.Group()
  scene.add(cabinetItemsGroup)
}

function createHalo(tone: KitchenTone) {
  const color = tone === 'expired' ? 0xff6a5a : tone === 'expiring' ? 0xffb347 : 0x6fe3c2
  const material = new THREE.SpriteMaterial({
    map: ringTexture,
    color,
    transparent: true,
    opacity: tone === 'fresh' ? 0.42 : 0.68,
    depthWrite: false,
    depthTest: false,
    blending: THREE.AdditiveBlending,
  })
  const sprite = new THREE.Sprite(material)
  sprite.scale.set(0.76, 0.76, 1)
  sprite.renderOrder = 4
  return sprite
}

function createFoodModel(item: PantryItem) {
  const name = String(item.name || '')
  const group = new THREE.Group()

  if (/鸡胸|鸡柳|鸡肉/.test(name)) {
    const meat = clay(0xf2b6a3)
    const main = sphere(0.3, meat, 0, 0.21, 0, 1.14, 0.62, 0.76)
    group.add(main)
    const scoreMat = clay(0xcf806d)
    for (let index = -1; index <= 1; index += 1) {
      const score = simpleBox(0.035, 0.02, 0.34, scoreMat, index * 0.13, 0.37, 0)
      score.rotation.y = 0.28
      group.add(score)
    }
    return group
  }

  if (/西兰花|花菜|菜花/.test(name)) {
    group.add(cylinder(0.08, 0.1, 0.28, clay(0x8fce7a), 0, 0.14, 0))
    const crownMat = clay(0x4e9f63)
    const crownLight = clay(0x6fbd77)
    group.add(sphere(0.17, crownMat, 0, 0.38, 0, 1, 0.9, 1))
    for (let index = 0; index < 7; index += 1) {
      const angle = (index / 7) * Math.PI * 2
      group.add(
        sphere(
          0.125,
          index % 2 ? crownLight : crownMat,
          Math.cos(angle) * 0.18,
          0.42 + (index % 3) * 0.035,
          Math.sin(angle) * 0.16,
          1,
          0.9,
          1,
        ),
      )
    }
    return group
  }

  if (/番茄|西红柿/.test(name)) {
    group.add(sphere(0.25, clay(0xe14e3d), 0, 0.25, 0, 1, 0.92, 1))
    const leafMat = clay(0x4c9c56)
    group.add(cylinder(0.018, 0.018, 0.12, leafMat, 0, 0.52, 0))
    for (let index = 0; index < 5; index += 1) {
      const angle = (index / 5) * Math.PI * 2
      const leaf = sphere(0.075, leafMat, Math.cos(angle) * 0.11, 0.49, Math.sin(angle) * 0.11, 1.25, 0.28, 0.72)
      leaf.rotation.y = -angle
      group.add(leaf)
    }
    return group
  }

  if (/五花|猪肉|猪|肉/.test(name)) {
    const fat = clay(0xf4e2c4)
    const lean = clay(0xbb6a51)
    const skin = clay(0xe4ad69)
    const block = roundedBox(0.58, 0.36, 0.4, 0.11, lean, 0, 0.21, 0)
    group.add(block)
    group.add(roundedBox(0.6, 0.075, 0.42, 0.04, fat, 0, 0.29, 0))
    group.add(roundedBox(0.6, 0.065, 0.42, 0.04, fat, 0, 0.16, 0))
    group.add(roundedBox(0.6, 0.055, 0.42, 0.04, skin, 0, 0.39, 0))
    return group
  }

  if (/牛奶|鲜奶|酸奶|奶酪|奶/.test(name)) {
    const body = roundedBox(0.34, 0.55, 0.26, 0.07, clay(0xf7f1e4), 0, 0.3, 0)
    group.add(body)
    group.add(roundedBox(0.35, 0.15, 0.27, 0.03, clay(0x57a8dc), 0, 0.4, 0))
    group.add(cylinder(0.075, 0.075, 0.05, clay(0x3f8ec4), 0, 0.6, 0))
    const label = new THREE.Mesh(
      new THREE.CircleGeometry(0.085, 20),
      new THREE.MeshBasicMaterial({ color: 0xfff9ec }),
    )
    label.position.set(0, 0.27, 0.136)
    group.add(label)
    return group
  }

  if (/鸡蛋|鸭蛋|鹅蛋|蛋/.test(name)) {
    const trayMat = clay(0xdcc7a2)
    group.add(roundedBox(0.48, 0.06, 0.34, 0.04, trayMat, 0, 0.06, 0))
    const eggMat = clay(0xf5e6cb)
    for (const [x, z] of [
      [-0.14, -0.06],
      [0.14, -0.06],
      [0, 0.08],
    ]) {
      group.add(sphere(0.13, eggMat, x, 0.21, z, 0.9, 1.15, 0.9))
    }
    return group
  }

  if (/鱼|虾|蟹|海鲜/.test(name)) {
    const bodyMat = clay(0xe89072)
    group.add(sphere(0.27, bodyMat, 0, 0.24, 0, 1.35, 0.65, 0.6))
    const tail = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.25, 12), bodyMat)
    tail.rotation.z = -Math.PI / 2
    tail.position.set(-0.34, 0.24, 0)
    group.add(tail)
    group.add(sphere(0.035, clay(0x2a2026), 0.2, 0.29, 0.12))
    group.add(sphere(0.035, clay(0x2a2026), 0.2, 0.29, -0.12))
    return group
  }

  if (/豆腐|豆浆|豆/.test(name)) {
    group.add(roundedBox(0.42, 0.34, 0.36, 0.06, clay(0xf3ead3), 0, 0.2, 0))
    group.add(roundedBox(0.425, 0.7, 0.365, 0.04, clay(0x8ac9a2), 0, 0.2, 0))
    return group
  }

  if (/苹果|水果|香蕉|橙|梨|葡萄|莓|西瓜|桃/.test(name) || item.category === 'fruit') {
    const color = /香蕉/.test(name) ? 0xf2ce63 : /橙|橘/.test(name) ? 0xf09a4e : /葡萄/.test(name) ? 0x8561b8 : /莓/.test(name) ? 0xd9516d : 0xe36d5c
    group.add(sphere(0.25, clay(color), 0, 0.25, 0, 1, 0.94, 1))
    group.add(sphere(0.06, clay(0x5a9e58), 0.08, 0.5, 0, 1.5, 0.4, 0.8))
    return group
  }

  if (item.category === 'vegetable' || /菜|蔬|瓜|菇|菌/.test(name)) {
    const color = /黄瓜|青瓜/.test(name) ? 0x68b777 : /胡萝卜/.test(name) ? 0xe78a45 : /茄子/.test(name) ? 0x8f62b7 : 0x62b47c
    if (/黄瓜|青瓜/.test(name)) {
      const c = cylinder(0.1, 0.1, 0.52, clay(color), 0, 0.27, 0)
      c.rotation.z = 0.35
      group.add(c)
    } else if (/胡萝卜/.test(name)) {
      const c = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.55, 16), clay(color))
      c.position.y = 0.25
      c.rotation.z = 0.35
      c.castShadow = true
      group.add(c)
    } else {
      group.add(sphere(0.25, clay(color), 0, 0.23, 0, 1, 0.85, 1))
      group.add(sphere(0.13, clay(0x85c97b), 0.1, 0.42, 0, 1, 0.8, 1))
    }
    return group
  }

  const defaultColor =
    item.category === 'meat'
      ? 0xe49a86
      : item.category === 'seafood'
        ? 0x8eb6cd
        : item.category === 'dairy'
          ? 0xf1e7d2
          : item.category === 'staple'
            ? 0xdcc09a
            : 0xb99ad6
  group.add(roundedBox(0.48, 0.34, 0.38, 0.1, clay(defaultColor), 0, 0.2, 0))
  group.add(sphere(0.08, clay(0xfff4dd), 0.12, 0.4, 0.05, 1.2, 0.5, 1))
  return group
}

function syncItems() {
  if (!cabinetItemsGroup) return
  // 清理旧食材
  for (const entry of itemEntries) {
    disposeSubtree(entry.group)
    entry.halo?.material?.dispose?.()
    cabinetItemsGroup.remove(entry.group, entry.halo)
  }
  itemEntries = []
  interactive = interactive.filter((object) => !object.userData?.__itemOwned)
  itemInteractive = []

  const items = visibleItems.value

  items.forEach((item, index) => {
    const group = createFoodModel(item)
    const tone = toneOf(item)
    const box = new THREE.Box3().setFromObject(group)
    const size = new THREE.Vector3()
    box.getSize(size)
    const scale = Math.min(0.52 / Math.max(size.y, 0.001), 0.64 / Math.max(size.x, 0.001), 0.52 / Math.max(size.z, 0.001))
    group.scale.setScalar(clamp(scale, 0.55, 1.25))
    const scaledBox = new THREE.Box3().setFromObject(group)
    const offsetY = -scaledBox.min.y
    const slotX = cabinetBase.x + slotLocalX[index % 3]
    const slotY = cabinetBase.y + slotBaseY[Math.floor(index / 3)]
    const slotZ = cabinetBase.z + slotLocalZ
    group.position.set(slotX, slotY + offsetY, slotZ)
    group.rotation.y = (index % 2 ? 1 : -1) * 0.12
    registerInteractive(group, { kind: 'item', itemId: item.id }, true)
    group.traverse((child: any) => {
      if (child.isMesh) {
        child.castShadow = true
        child.receiveShadow = true
      }
    })
    cabinetItemsGroup.add(group)

    const halo = createHalo(tone)
    halo.position.set(slotX, group.position.y + 0.26, slotZ + 0.04)
    cabinetItemsGroup.add(halo)

    // 标签锚点固定在柜格前上方，食材上下浮动时标签不会跟着漂。
    const anchor = new THREE.Vector3(slotX, slotY + 0.86, slotZ + 0.34)
    itemEntries.push({
      item,
      group,
      halo,
      anchor,
      baseY: group.position.y,
      baseScale: group.scale.x,
      tone,
      phase: index * 1.37,
      slotColumn: index % 3,
      slotRow: Math.floor(index / 3),
    })
  })

  applySelection()
  nextTick(() => {
    measureLabelSizes()
    updateLabelPositions()
  })
}

/* -------------------------------------------------------------------------- */
/* 台面、灶台、抽屉                                                           */
/* -------------------------------------------------------------------------- */
function buildCounter() {
  const group = new THREE.Group()
  roomGroup.add(group)
  themeMaterials.counterBase = clay(0x7c4d37, { roughness: 0.78, clearcoat: 0.08 })
  themeMaterials.counterTop = clay(0xf1ddc0, { roughness: 0.58, clearcoat: 0.18 })
  themeMaterials.stove = clay(0x222d34, { roughness: 0.38, clearcoat: 0.5, metalness: 0.22 })

  group.add(roundedBox(4.34, 0.92, 1.1, 0.12, themeMaterials.counterBase, 1.7, 0.5, -1.36))
  const top = roundedBox(4.48, 0.13, 1.24, 0.1, themeMaterials.counterTop, 1.7, 0.99, -1.34)
  group.add(top)
  // 台面右侧挡水条
  const backsplash = roundedBox(4.4, 0.2, 0.08, 0.05, themeMaterials.counterTop, 1.7, 1.11, -1.94)
  group.add(backsplash)

  // 抽屉：开放式盒体（正面、左右侧板、底板、背板），顶部不封板，拉出后可直接看到内部。
  const drawerMat = clay(0x94603f, { roughness: 0.7, clearcoat: 0.12 })
  const drawerRecessMat = clay(0x3c281e, { roughness: 0.92, clearcoat: 0.02 })
  const handleMat = themeMaterials.handle
  const drawerSpecs = [
    { x: 0.35, width: 0.88 },
    { x: 1.32, width: 0.88 },
  ]
  drawerSpecs.forEach((spec, index) => {
    const drawer = new THREE.Group()
    drawer.position.set(spec.x, 0.63, -0.79)

    // 正面面板：保留原尺寸，略增厚度并保留圆角倒角；略微前移，给柜口留出真实门缝。
    const frontZ = 0.03
    const front = roundedBox(spec.width, 0.46, 0.065, 0.06, drawerMat, 0, 0, frontZ)

    // 抽屉盒体：比正面略窄，拉出后能清楚看到两侧板、底板和敞开的顶部。
    const boxWidth = spec.width - 0.07
    const boxHeight = 0.39
    const boxDepth = 0.64
    const panelThickness = 0.034
    const boxFrontZ = frontZ - 0.034
    const boxCenterZ = boxFrontZ - boxDepth / 2
    const sideX = boxWidth / 2 - panelThickness / 2
    const innerWidth = boxWidth - panelThickness * 2
    const innerHeight = boxHeight - panelThickness * 2
    const leftSide = roundedBox(
      panelThickness,
      boxHeight,
      boxDepth,
      0.014,
      drawerMat,
      -sideX,
      0,
      boxCenterZ,
    )
    const rightSide = roundedBox(
      panelThickness,
      boxHeight,
      boxDepth,
      0.014,
      drawerMat,
      sideX,
      0,
      boxCenterZ,
    )
    const bottomPanel = roundedBox(
      innerWidth,
      panelThickness,
      boxDepth,
      0.012,
      drawerMat,
      0,
      -boxHeight / 2 + panelThickness / 2,
      boxCenterZ,
    )
    const backPanel = roundedBox(
      innerWidth,
      innerHeight,
      0.028,
      0.012,
      drawerMat,
      0,
      0,
      boxFrontZ - boxDepth + 0.014,
    )

    // 简洁金色拉手 + 两个小连接座，保留原有 handle 材质。
    const handle = roundedBox(0.34, 0.055, 0.09, 0.024, handleMat, 0, 0.02, 0.105)
    const leftMount = roundedBox(0.045, 0.042, 0.055, 0.012, handleMat, -0.11, 0.02, 0.06)
    const rightMount = roundedBox(0.045, 0.042, 0.055, 0.012, handleMat, 0.11, 0.02, 0.06)

    drawer.add(front, leftSide, rightSide, bottomPanel, backPanel, handle, leftMount, rightMount)
    group.add(drawer)
    drawerGroups.push({ group: drawer, open: false })

    // 抽屉开启后整组侧板/底板/面板都能点击开合，不再是薄板局部响应。
    registerInteractive(drawer, { kind: 'drawer', drawerIndex: index })

    // 柜体正面的深色凹槽：形成门缝/分缝和柜口阴影，抽屉打开时也能看到暗色柜口。
    const recess = roundedBox(spec.width + 0.04, 0.5, 0.014, 0.018, drawerRecessMat, spec.x, 0.63, -0.806)
    recess.castShadow = false
    recess.receiveShadow = true
    group.add(recess)
  })

  // 灶台面板：点击时让厨师转头并抬起锅铲指向灶台，不改变原有烹饪流程。
  const stoveTop = roundedBox(1.34, 0.055, 0.9, 0.06, themeMaterials.stove, 2.72, 1.085, -1.34)
  group.add(stoveTop)
  registerInteractive(stoveTop, { kind: 'stove' })

  // 炉头
  const burnerMat = clay(0x182025, { roughness: 0.4, metalness: 0.3 })
  for (const x of [2.28, 3.12]) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.19, 0.03, 10, 30), burnerMat)
    ring.rotation.x = Math.PI / 2
    ring.position.set(x, 1.12, -1.34)
    group.add(ring)
  }

  buildPot(group)
  buildCuttingBoard(group)
  if (potGroup) registerInteractive(potGroup, { kind: 'stove' })
}

/**
 * 独立冰箱放在右后墙角，和左侧智能食材柜、中部窗户/灶台形成完整厨房的三角。
 * 用实体门板而不是一张贴图，近景移动时不会穿帮。
 */
function buildRefrigerator() {
  const group = new THREE.Group()
  group.position.set(5.18, 0, -2.82)
  roomGroup.add(group)

  themeMaterials.fridgeBody = clay(0xdbe8df, { roughness: 0.48, clearcoat: 0.24 })
  themeMaterials.fridgeSide = clay(0xbfd2ca, { roughness: 0.62, clearcoat: 0.12 })
  themeMaterials.fridgeSeal = clay(0x6f8781, { roughness: 0.82 })
  themeMaterials.fridgeHandle = clay(0x9ca9a6, {
    roughness: 0.24,
    metalness: 0.62,
    clearcoat: 0.42,
  })

  const width = 1.34
  const height = 3.18
  const depth = 0.84
  const body = roundedBox(width, height, depth, 0.08, themeMaterials.fridgeBody, 0, height / 2, 0)
  group.add(body)

  // 侧板/背板收边，避免从斜侧看到单薄纸片。
  group.add(roundedBox(0.07, height - 0.1, depth + 0.02, 0.03, themeMaterials.fridgeSide, -width / 2, height / 2, 0))
  group.add(roundedBox(0.07, height - 0.1, depth + 0.02, 0.03, themeMaterials.fridgeSide, width / 2, height / 2, 0))
  group.add(roundedBox(width - 0.12, height - 0.14, 0.06, 0.03, themeMaterials.fridgeSide, 0, height / 2, -depth / 2))

  const frontZ = depth / 2 + 0.045
  // 上冷冻、下冷藏的双门结构。
  group.add(
    roundedBox(width - 0.12, 1.06, 0.085, 0.04, themeMaterials.fridgeBody, 0, 2.55, frontZ),
  )
  group.add(
    roundedBox(width - 0.12, 1.98, 0.085, 0.04, themeMaterials.fridgeBody, 0, 1.12, frontZ),
  )
  group.add(
    roundedBox(width - 0.16, 0.045, 0.05, 0.015, themeMaterials.fridgeSeal, 0, 2.0, frontZ + 0.055),
  )
  group.add(
    roundedBox(width - 0.16, 0.045, 0.05, 0.015, themeMaterials.fridgeSeal, 0, 0.12, frontZ + 0.055),
  )

  // 竖向金属拉手
  for (const y of [2.5, 1.22]) {
    group.add(
      roundedBox(0.055, 0.54, 0.08, 0.02, themeMaterials.fridgeHandle, -width / 2 + 0.19, y, frontZ + 0.08),
    )
    group.add(
      roundedBox(0.055, 0.08, 0.14, 0.02, themeMaterials.fridgeHandle, -width / 2 + 0.19, y + 0.23, frontZ + 0.04),
    )
    group.add(
      roundedBox(0.055, 0.08, 0.14, 0.02, themeMaterials.fridgeHandle, -width / 2 + 0.19, y - 0.23, frontZ + 0.04),
    )
  }

  // 冰箱门上的便签和磁贴，增加“有人住”的厨房细节。
  const noteMat = new THREE.MeshBasicMaterial({ color: 0xfff0b8, toneMapped: false })
  for (let index = 0; index < 3; index += 1) {
    const note = new THREE.Mesh(new THREE.PlaneGeometry(0.28, 0.34), noteMat)
    note.position.set(0.12 + index * 0.22, 1.62 + (index % 2) * 0.22, frontZ + 0.09)
    note.rotation.z = (-0.1 + index * 0.08)
    group.add(note)
  }
  const magnetMat = new THREE.MeshBasicMaterial({ color: 0xef9d6c, toneMapped: false })
  for (let index = 0; index < 3; index += 1) {
    group.add(sphere(0.035, magnetMat, 0.12 + index * 0.22, 1.79 + (index % 2) * 0.22, frontZ + 0.1))
  }

  // 顶部一小盆绿植，填满冰箱与天花板之间的空墙。
  group.add(roundedBox(0.34, 0.2, 0.34, 0.05, clay(0xb8754f), 0.3, height + 0.1, 0))
  const leafMat = clay(0x67b68c)
  for (let index = 0; index < 4; index += 1) {
    group.add(sphere(0.12, leafMat, 0.22 + index * 0.06, height + 0.26 + (index % 2) * 0.08, 0, 0.8, 1, 0.6))
  }
}

function buildPot(counterGroup: any) {
  themeMaterials.pot = clay(0xd89f5d, { roughness: 0.36, clearcoat: 0.42, metalness: 0.25 })
  themeMaterials.potRim = clay(0xf1c27d, { roughness: 0.3, clearcoat: 0.4, metalness: 0.3 })
  potGroup = new THREE.Group()
  potGroup.position.set(2.72, 1.12, -1.34)
  counterGroup.add(potGroup)

  const body = new THREE.Mesh(
    new THREE.CylinderGeometry(0.42, 0.36, 0.52, 30, 1, true),
    clay(0xd89f5d, {
      roughness: 0.36,
      clearcoat: 0.4,
      metalness: 0.3,
      side: THREE.DoubleSide,
    }),
  )
  body.position.y = 0.26
  body.castShadow = true
  body.receiveShadow = true
  potGroup.add(body)
  potGroup.add(cylinder(0.36, 0.36, 0.03, themeMaterials.pot, 0, 0.025, 0))
  potGroup.add(cylinder(0.42, 0.42, 0.055, themeMaterials.potRim, 0, 0.53, 0))
  potGroup.add(cylinder(0.37, 0.37, 0.025, clay(0xffcf73, { roughness: 0.45, clearcoat: 0.1 }), 0, 0.515, 0))

  // 汤面食材
  const soupBits = [0xf27b5b, 0x63b57b, 0xf1d28a, 0xd9d2c4]
  soupBits.forEach((color, index) => {
    const bit = sphere(0.075, clay(color), Math.cos(index * 1.7) * 0.2, 0.535, Math.sin(index * 1.7) * 0.18, 1, 0.45, 1)
    potGroup.add(bit)
  })

  // 锅耳
  const earMat = themeMaterials.potRim
  for (const x of [-0.47, 0.47]) {
    const ear = new THREE.Mesh(new THREE.TorusGeometry(0.12, 0.035, 10, 22, Math.PI), earMat)
    ear.rotation.x = Math.PI / 2
    ear.rotation.z = x < 0 ? Math.PI / 2 : -Math.PI / 2
    ear.position.set(x, 0.42, 0)
    potGroup.add(ear)
  }
  // 汤勺
  const ladle = new THREE.Group()
  ladle.position.set(0.24, 0.56, -0.1)
  ladle.rotation.z = -0.25
  const ladleHandle = cylinder(0.025, 0.03, 0.56, clay(0x8a5a35), 0, 0.28, 0)
  const ladleHead = sphere(0.1, clay(0xa6b0b2, { metalness: 0.65, roughness: 0.25 }), 0, 0.02, 0, 1, 0.45, 1)
  ladle.add(ladleHandle, ladleHead)
  potGroup.add(ladle)

  // 灶火
  fireMaterial = new THREE.MeshBasicMaterial({
    color: 0xff8a3d,
    transparent: true,
    opacity: 0.1,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
  })
  fireRing = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.035, 10, 36), fireMaterial)
  fireRing.rotation.x = Math.PI / 2
  fireRing.position.set(0, 0.055, 0)
  potGroup.add(fireRing)

  // 蒸汽精灵（对象池）
  for (let index = 0; index < 14; index += 1) {
    const material = new THREE.SpriteMaterial({
      map: dotTexture,
      color: 0xfff4e2,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    })
    const sprite = new THREE.Sprite(material)
    sprite.position.set(0, 0.9, 0)
    potGroup.add(sprite)
    steamers.push({
      sprite,
      life: index / 14,
      speed: 0.25 + (index % 5) * 0.035,
      spread: 0.18 + (index % 4) * 0.06,
      baseScale: 0.22 + (index % 3) * 0.08,
      phase: index * 0.77,
    })
  }

  potTop.set(2.72, 1.85, -1.34)
}

function buildCuttingBoard(counterGroup: any) {
  const group = new THREE.Group()
  group.position.set(0.66, 1.06, -1.16)
  counterGroup.add(group)
  group.add(roundedBox(1.06, 0.055, 0.58, 0.04, clay(0xc38c58), 0, 0, 0))

  // 砧板上的番茄与西兰花
  const tomato = sphere(0.12, clay(0xe15544), -0.26, 0.15, 0.02, 1, 0.9, 1)
  group.add(tomato)
  const tomato2 = sphere(0.1, clay(0xe96a4f), 0.3, 0.13, -0.12, 1, 0.9, 1)
  group.add(tomato2)
  const broccoli = new THREE.Group()
  broccoli.position.set(0.04, 0.08, 0.16)
  broccoli.add(cylinder(0.045, 0.055, 0.15, clay(0x91c979), 0, 0.08, 0))
  broccoli.add(sphere(0.11, clay(0x4f9e63), 0, 0.2, 0, 1, 0.8, 1))
  group.add(broccoli)
  // 切好的小丁
  for (let index = 0; index < 4; index += 1) {
    group.add(roundedBox(0.055, 0.05, 0.055, 0.015, clay(0xe66a50), -0.36 + index * 0.07, 0.06, 0.18))
  }

  knifeGroup = new THREE.Group()
  knifeGroup.position.set(0.06, 0.16, 0.06)
  knifeGroup.rotation.z = -0.35
  const blade = roundedBox(0.05, 0.5, 0.16, 0.015, clay(0xc8d0d3, { metalness: 0.7, roughness: 0.22, clearcoat: 0.5 }), 0, 0.23, 0)
  const handle = cylinder(0.035, 0.035, 0.24, clay(0x5d3b2a), 0, 0.55, 0)
  knifeGroup.add(blade, handle)
  knifeGroup.rotation.z = 0.25
  asGroup(group, knifeGroup)
  knifeBaseY = knifeGroup.position.y
}

function asGroup(parent: any, child: any) {
  parent.add(child)
}

/* -------------------------------------------------------------------------- */
/* 3D 智膳家庭菜谱：奶油封面、薄荷/暖橙点缀、开合与翻页                     */
/* -------------------------------------------------------------------------- */
function drawWrappedBookText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines = 3,
) {
  const chars = Array.from(String(text || ''))
  const lines: string[] = []
  let line = ''
  for (const char of chars) {
    const next = line + char
    if (ctx.measureText(next).width > maxWidth && line) {
      lines.push(line)
      line = char
      if (lines.length >= maxLines) break
    } else {
      line = next
    }
  }
  if (line && lines.length < maxLines) lines.push(line)
  const consumed = lines.join('').length
  if (lines.length && consumed < chars.length) {
    lines[lines.length - 1] = `${lines[lines.length - 1].slice(0, -1)}…`
  }
  lines.forEach((item, index) => {
    ctx.fillText(item, x, y + index * lineHeight)
  })
  return y + lines.length * lineHeight
}

function makeRecipeBookCoverTexture() {
  return makeCanvasTexture(512, 640, (ctx, w, h) => {
    const paper = ctx.createLinearGradient(0, 0, w, h)
    paper.addColorStop(0, '#fff8e6')
    paper.addColorStop(0.55, '#f9ecd2')
    paper.addColorStop(1, '#eef8ed')
    ctx.fillStyle = paper
    ctx.fillRect(0, 0, w, h)

    // 薄荷绿装订带
    const mint = ctx.createLinearGradient(0, 0, 0, 46)
    mint.addColorStop(0, '#b7edda')
    mint.addColorStop(1, '#72c9ae')
    ctx.fillStyle = mint
    ctx.fillRect(0, 0, w, 42)
    ctx.fillStyle = 'rgba(255,255,255,0.6)'
    ctx.fillRect(0, 6, w, 3)

    // 暖橙圆日与薄荷叶
    ctx.fillStyle = 'rgba(244, 174, 100, 0.88)'
    ctx.beginPath()
    ctx.arc(410, 132, 58, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = 'rgba(255, 239, 204, 0.52)'
    ctx.beginPath()
    ctx.arc(396, 118, 24, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = '#77c5aa'
    ctx.lineWidth = 8
    ctx.lineCap = 'round'
    ctx.beginPath()
    ctx.moveTo(108, 160)
    ctx.quadraticCurveTo(144, 118, 188, 134)
    ctx.stroke()
    ctx.fillStyle = '#92d7bd'
    ctx.beginPath()
    ctx.ellipse(156, 123, 36, 18, -0.35, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#66bda2'
    ctx.beginPath()
    ctx.ellipse(132, 142, 26, 14, 0.48, 0, Math.PI * 2)
    ctx.fill()

    // 封面描边
    ctx.strokeStyle = 'rgba(122, 157, 129, 0.34)'
    ctx.lineWidth = 4
    ctx.strokeRect(24, 62, w - 48, h - 88)
    ctx.strokeStyle = 'rgba(246, 183, 111, 0.55)'
    ctx.lineWidth = 2
    ctx.strokeRect(36, 74, w - 72, h - 112)

    // 书名
    ctx.textAlign = 'center'
    ctx.fillStyle = '#2f5141'
    ctx.font = '900 76px "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif'
    ctx.fillText('智膳', w / 2, 304)
    ctx.fillText('家庭菜谱', w / 2, 392)
    ctx.fillStyle = '#8a9e8c'
    ctx.font = '700 15px "Microsoft YaHei", "PingFang SC", sans-serif'
    ctx.fillText('Z H I S H A N   F A M I L Y   C O O K B O O K', w / 2, 454)

    // 小标题与暖橙角标
    ctx.fillStyle = 'rgba(255,255,255,0.58)'
    ctx.fillRect(180, 488, 152, 2)
    ctx.fillStyle = '#6b9c83'
    ctx.font = '600 14px "Microsoft YaHei", "PingFang SC", sans-serif'
    ctx.fillText('今日食谱 · AI 配餐 · 翻开即做', w / 2, 520)
    ctx.fillStyle = '#f2ad62'
    ctx.beginPath()
    ctx.arc(430, 568, 22, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#fffaf0'
    ctx.font = '900 20px "Microsoft YaHei", "PingFang SC", sans-serif'
    ctx.fillText('食', 430, 575)

    // 左侧书脊阴影
    const spine = ctx.createLinearGradient(0, 0, 56, 0)
    spine.addColorStop(0, 'rgba(83, 107, 84, 0.26)')
    spine.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = spine
    ctx.fillRect(0, 0, 56, h)
    const sheen = ctx.createLinearGradient(0, 0, w, 0)
    sheen.addColorStop(0, 'rgba(255,255,255,0)')
    sheen.addColorStop(0.5, 'rgba(255,255,255,0.26)')
    sheen.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = sheen
    ctx.fillRect(0, 0, w, h)
  })
}

function makeRecipeBookPageTexture(side: 'left' | 'right') {
  const pageNumber = Math.max(1, Number(props.bookPage || 0) + 1)
  const pageCount = Math.max(1, Number(props.bookPageCount || 1))
  const title = String(props.bookPageTitle || '智膳家庭菜谱')
  const subtitle = String(props.bookPageSubtitle || '')
  const lines = (props.bookPageLines || []).map((line) => String(line || '')).filter(Boolean)

  return makeCanvasTexture(512, 640, (ctx, w, h) => {
    const paper = ctx.createLinearGradient(0, 0, w, h)
    paper.addColorStop(0, '#fffaf0')
    paper.addColorStop(0.52, '#fffdf7')
    paper.addColorStop(1, '#f4fbf5')
    ctx.fillStyle = paper
    ctx.fillRect(0, 0, w, h)

    // 薄荷绿页眉
    ctx.fillStyle = 'rgba(132, 211, 188, 0.28)'
    ctx.fillRect(0, 0, w, 14)
    ctx.fillStyle = 'rgba(255,255,255,0.7)'
    ctx.fillRect(0, 7, w, 3)

    ctx.textAlign = 'left'
    ctx.fillStyle = '#76a58d'
    ctx.font = '700 14px "Microsoft YaHei", "PingFang SC", sans-serif'
    ctx.fillText(side === 'left' ? '智膳家庭菜谱 · 今日食谱' : '智膳家庭菜谱 · 做法与贴士', 44, 66)

    ctx.fillStyle = '#2d5140'
    ctx.font = '900 38px "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif'
    ctx.fillText(side === 'left' ? '今日菜谱' : '这一页', 44, 122)

    // 暖橙标题分隔线
    ctx.fillStyle = '#e7a15a'
    ctx.fillRect(44, 140, 74, 3)
    ctx.fillStyle = 'rgba(133, 173, 148, 0.28)'
    ctx.fillRect(126, 141, w - 170, 1)

    if (side === 'left') {
      ctx.fillStyle = '#294838'
      ctx.font = '900 36px "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif'
      const nextY = drawWrappedBookText(ctx, title, 44, 202, w - 88, 46, 2)
      ctx.fillStyle = '#819486'
      ctx.font = '600 19px "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.fillText(subtitle || '三餐总览', 44, nextY + 26)

      ctx.fillStyle = '#f4fbf5'
      ctx.fillRect(44, nextY + 54, w - 88, 2)
      ctx.fillStyle = '#61796a'
      ctx.font = '600 21px "Microsoft YaHei", "PingFang SC", sans-serif'
      lines.slice(0, 5).forEach((line, index) => {
        ctx.fillStyle = index === 0 ? '#d58c4a' : '#8ea394'
        ctx.beginPath()
        ctx.arc(52, nextY + 94 + index * 54, 5, 0, Math.PI * 2)
        ctx.fill()
        ctx.fillStyle = '#5f7868'
        ctx.font = '600 20px "Microsoft YaHei", "PingFang SC", sans-serif'
        drawWrappedBookText(ctx, line, 72, nextY + 101 + index * 54, w - 120, 26, 1)
      })

      // 底部小印章
      ctx.fillStyle = 'rgba(127, 201, 176, 0.34)'
      ctx.beginPath()
      ctx.arc(w - 78, h - 74, 34, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#4c8068'
      ctx.font = '900 26px "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.textAlign = 'center'
      ctx.fillText('膳', w - 78, h - 65)
    } else {
      ctx.fillStyle = '#e59a50'
      ctx.font = '900 128px "Georgia", "Times New Roman", serif'
      ctx.fillText(String(pageNumber).padStart(2, '0'), 40, 286)
      ctx.fillStyle = '#8a9f8f'
      ctx.font = '700 18px "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.fillText(`/ ${String(pageCount).padStart(2, '0')} 页`, 40, 322)

      ctx.fillStyle = '#2f5141'
      ctx.font = '900 42px "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif'
      ctx.fillText('翻开书页', 40, 392)
      ctx.fillStyle = '#7c9282'
      ctx.font = '600 18px "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.fillText('把今天的配餐，做成一桌好饭。', 40, 430)

      ctx.fillStyle = 'rgba(235, 247, 240, 0.9)'
      ctx.fillRect(40, 462, w - 80, 2)
      lines.slice(0, 4).forEach((line, index) => {
        ctx.fillStyle = 'rgba(230, 166, 95, 0.8)'
        ctx.beginPath()
        ctx.arc(50, 495 + index * 34, 4, 0, Math.PI * 2)
        ctx.fill()
        ctx.fillStyle = '#718675'
        ctx.font = '600 17px "Microsoft YaHei", "PingFang SC", sans-serif'
        drawWrappedBookText(ctx, line, 66, 501 + index * 34, w - 114, 24, 1)
      })

      ctx.fillStyle = 'rgba(251, 235, 209, 0.9)'
      ctx.fillRect(40, h - 82, w - 80, 30)
      ctx.fillStyle = '#ad7d4d'
      ctx.font = '600 15px "Microsoft YaHei", "PingFang SC", sans-serif'
      ctx.fillText('点击书页或底部按钮翻页', 56, h - 61)
    }

    // 纸张轻微纹理
    const grain = ctx.createLinearGradient(0, 0, w, 0)
    grain.addColorStop(0, 'rgba(104, 92, 64, 0.06)')
    grain.addColorStop(0.5, 'rgba(255,255,255,0.12)')
    grain.addColorStop(0.5, 'rgba(117, 101, 69, 0.04)')
    grain.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = grain
    ctx.fillRect(0, 0, 18, h)
    ctx.fillRect(w - 18, 0, 18, h)
  })
}

function updateRecipeBookTextures() {
  if (!bookLeftPage || !bookRightPage || !bookLeafMesh) return
  const nextLeft = makeRecipeBookPageTexture('left')
  const nextRight = makeRecipeBookPageTexture('right')
  const oldLeft = bookLeftTexture
  const oldRight = bookRightTexture
  bookLeftTexture = nextLeft
  bookRightTexture = nextRight
  if (bookLeftPage.material) {
    bookLeftPage.material.map = nextLeft
    bookLeftPage.material.needsUpdate = true
  }
  if (bookRightPage.material) {
    bookRightPage.material.map = nextRight
    bookRightPage.material.needsUpdate = true
  }
  if (bookLeafMesh.material) {
    bookLeafMesh.material.map = nextRight
    bookLeafMesh.material.opacity = 0.96
    bookLeafMesh.material.needsUpdate = true
  }
  if (oldLeft && oldLeft !== nextLeft) oldLeft.dispose?.()
  if (oldRight && oldRight !== nextRight) oldRight.dispose?.()
}

function triggerBookPageTurn(direction = 1) {
  if (!bookLeafPivot) return
  bookFlipDirection = direction >= 0 ? 1 : -1
  bookFlipStartedAt = elapsed
  bookLeafPivot.visible = true
  bookLeafPivot.rotation.y = bookFlipDirection > 0 ? 0 : -Math.PI
}

function buildRecipeBook() {
  if (!scene) return
  const { width, height, depth } = BOOK_SIZE
  const centerY = height / 2 + 0.035
  bookRoot = new THREE.Group()
  bookRoot.position.set(BOOK_POSITION.x, BOOK_POSITION.y, BOOK_POSITION.z)
  bookRoot.rotation.y = -0.16
  bookRoot.rotation.x = -0.035
  scene.add(bookRoot)
  bookOpenAmount = props.bookOpen ? 1 : 0
  bookLastPage = Number(props.bookPage || 0)

  // 小木质书架底座与背撑，让书自然立在台面上
  const standMat = clay(0x805237, { roughness: 0.76, clearcoat: 0.1 })
  bookRoot.add(roundedBox(width + 0.16, 0.024, 0.22, 0.012, standMat, 0, 0.012, 0.035))
  const backRest = roundedBox(width + 0.1, 0.02, 0.2, 0.01, standMat, 0, 0.14, -0.105)
  backRest.rotation.x = -0.32
  bookRoot.add(backRest)

  // 内页块：奶油纸页，侧面略有厚度
  const paperMat = clay(0xfff4dd, { roughness: 0.86, clearcoat: 0.04 })
  bookRoot.add(roundedBox(width - 0.04, height - 0.05, depth - 0.018, 0.012, paperMat, 0, centerY, 0))

  // 右侧书页（打开后露出的右页）
  bookRightPage = new THREE.Mesh(
    new THREE.PlaneGeometry(width - 0.065, height - 0.075),
    new THREE.MeshBasicMaterial({ map: null, transparent: true, toneMapped: false }),
  )
  bookRightPage.position.set(0, centerY, 0.031)
  bookRoot.add(bookRightPage)

  // 封面绕左侧书脊翻开
  bookCoverPivot = new THREE.Group()
  bookCoverPivot.position.set(-width / 2, centerY, 0.058)
  bookRoot.add(bookCoverPivot)
  const coverMat = clay(0xf1dfbf, { roughness: 0.7, clearcoat: 0.16 })
  const cover = roundedBox(width, height, 0.03, 0.022, coverMat, width / 2, 0, 0)
  bookCoverPivot.add(cover)

  // 封面书名与装饰（不参与光照，保证文字清晰）
  const coverTitle = new THREE.Mesh(
    new THREE.PlaneGeometry(width - 0.018, height - 0.018),
    new THREE.MeshBasicMaterial({
      map: makeRecipeBookCoverTexture(),
      transparent: true,
      toneMapped: false,
    }),
  )
  coverTitle.position.set(width / 2, 0, 0.017)
  bookCoverPivot.add(coverTitle)

  // 左页：贴在封面内侧
  bookLeftPage = new THREE.Mesh(
    new THREE.PlaneGeometry(width - 0.065, height - 0.075),
    new THREE.MeshBasicMaterial({ map: null, side: THREE.DoubleSide, transparent: true, toneMapped: false }),
  )
  bookLeftPage.position.set(width / 2, 0, -0.018)
  bookLeftPage.rotation.y = Math.PI
  bookCoverPivot.add(bookLeftPage)

  // 暖橙书签带，给奶油封面一点暖色点缀
  bookCoverPivot.add(
    roundedBox(0.052, 0.17, 0.012, 0.006, clay(0xe5a05a, { roughness: 0.72, clearcoat: 0.1 }), width - 0.085, -height * 0.13, 0.019),
  )

  // 翻页薄片：从右页翻到左页
  bookLeafPivot = new THREE.Group()
  bookLeafPivot.position.set(-width / 2, centerY, 0.041)
  bookLeafPivot.visible = false
  bookRoot.add(bookLeafPivot)
  bookLeafMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(width - 0.055, height - 0.06),
    new THREE.MeshBasicMaterial({ map: null, side: THREE.DoubleSide, transparent: true, opacity: 0.96, toneMapped: false }),
  )
  bookLeafMesh.position.set(width / 2, 0, 0.004)
  bookLeafPivot.add(bookLeafMesh)

  registerInteractive(bookRoot, { kind: 'book' })
  updateRecipeBookTextures()
}

function animateRecipeBook(t: number) {
  if (!bookRoot || !bookCoverPivot) return
  const target = props.bookOpen ? 1 : 0
  bookOpenAmount = lerp(bookOpenAmount, target, 0.12)
  const eased = bookOpenAmount * bookOpenAmount * (3 - 2 * bookOpenAmount)
  bookCoverPivot.rotation.y = -Math.PI * 0.965 * eased
  bookRoot.position.y = BOOK_POSITION.y + 0.012 * eased + Math.sin(t * 1.4) * 0.0025 * (1 - eased)
  if (bookLeafPivot && bookLeafPivot.visible) {
    const progress = clamp((t - bookFlipStartedAt) / BOOK_FLIP_DURATION, 0, 1)
    const flipEase = progress * progress * (3 - 2 * progress)
    bookLeafPivot.rotation.y = bookFlipDirection > 0
      ? -Math.PI * flipEase
      : -Math.PI * (1 - flipEase)
    if (progress >= 1) {
      bookLeafPivot.visible = false
      bookLeafPivot.rotation.y = 0
    }
  }
}

/* -------------------------------------------------------------------------- */
/* Q 版厨师                                                                   */
/* -------------------------------------------------------------------------- */

/**
 * 厨师躯干轮廓：[高度, 半径]。
 * 用 Lathe 旋转成圆润的梨形，而不是两截圆柱/雪人球。
 */
const CHEF_TORSO_PROFILE: Array<[number, number]> = [
  [0.48, 0.16],
  [0.52, 0.22],
  [0.58, 0.268],
  [0.66, 0.30],
  [0.78, 0.322],
  [0.90, 0.345],
  [1.02, 0.355],
  [1.10, 0.335],
  [1.18, 0.278],
  [1.27, 0.19],
]

function chefTorsoRadiusAt(y: number) {
  const profile = CHEF_TORSO_PROFILE
  if (y <= profile[0][0]) return profile[0][1]
  for (let i = 0; i < profile.length - 1; i += 1) {
    const [y0, r0] = profile[i]
    const [y1, r1] = profile[i + 1]
    if (y > y1) continue
    const t = (y - y0) / (y1 - y0)
    return r0 + (r1 - r0) * t
  }
  return profile[profile.length - 1][1]
}

function chefCapsule(
  radius: number,
  length: number,
  material: any,
  x = 0,
  y = 0,
  z = 0,
  radialSegments = 16,
) {
  const mesh = new THREE.Mesh(
    new THREE.CapsuleGeometry(radius, length, 8, radialSegments),
    material,
  )
  mesh.position.set(x, y, z)
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function chefTube(
  points: Array<[number, number, number]>,
  radius: number,
  material: any,
  closed = false,
) {
  const curve = new THREE.CatmullRomCurve3(
    points.map(([x, y, z]) => new THREE.Vector3(x, y, z)),
    closed,
    'centripetal',
  )
  const mesh = new THREE.Mesh(
    new THREE.TubeGeometry(curve, closed ? 120 : 56, radius, 8, closed),
    material,
  )
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

/**
 * 立体曲面围裙：
 * - 前片从腰部包到身体两侧，胸片向上收窄，整体跟随躯干椭圆曲面；
 * - 双层顶点做出真实厚度，四周用浅色滚边管收口；
 * - 表面有极轻微褶皱起伏，避免像一块平板。
 * 没有使用 Plane / ExtrudeGeometry 贴片。
 */
function buildChefApron(apronMaterial: any, trimMaterial: any) {
  const group = new THREE.Group()
  group.name = 'chef-apron'

  // 下摆抬高到腰部以下一点，露出白色厨师裤和鞋，避免整个人像一只绿色桶。
  const bottom = 0.59
  const top = 1.105
  const cols = 40
  const rows = 16
  const thickness = 0.034
  const smooth = (value: number) => {
    const x = Math.max(0, Math.min(1, value))
    return x * x * (3 - 2 * x)
  }

  const halfAngleAt = (v: number) => {
    if (v <= 0.58) return 1.02 - 0.04 * smooth(v / 0.58)
    return 0.98 - 0.58 * smooth((v - 0.58) / 0.42)
  }

  const surfacePoint = (v: number, u: number, inset = 0) => {
    const y = bottom + (top - bottom) * v
    const half = halfAngleAt(v)
    const theta = -half + 2 * half * u
    const fold = Math.sin(u * Math.PI * 5.2 + v * 1.8) * 0.0035 * (0.35 + v)
    const radius = chefTorsoRadiusAt(y) + 0.036 - inset + fold
    return new THREE.Vector3(
      Math.sin(theta) * radius,
      y,
      Math.cos(theta) * radius * 0.82,
    )
  }

  const vertices: number[] = []
  const indices: number[] = []
  const outerCount = (rows + 1) * (cols + 1)
  for (let iv = 0; iv <= rows; iv += 1) {
    for (let iu = 0; iu <= cols; iu += 1) {
      const point = surfacePoint(iv / rows, iu / cols)
      vertices.push(point.x, point.y, point.z)
    }
  }
  for (let iv = 0; iv <= rows; iv += 1) {
    for (let iu = 0; iu <= cols; iu += 1) {
      const point = surfacePoint(iv / rows, iu / cols, thickness)
      vertices.push(point.x, point.y, point.z)
    }
  }

  for (let iv = 0; iv < rows; iv += 1) {
    for (let iu = 0; iu < cols; iu += 1) {
      const a = iv * (cols + 1) + iu
      const b = a + 1
      const c = (iv + 1) * (cols + 1) + iu
      const d = c + 1
      indices.push(a, b, c, b, d, c)
      const ia = outerCount + a
      const ib = outerCount + b
      const ic = outerCount + c
      const id = outerCount + d
      indices.push(ia, ic, ib, ib, ic, id)
    }
  }

  // 左右侧边、上下边缘补成实体，保证侧视也有厚度。
  for (let iv = 0; iv < rows; iv += 1) {
    const a = iv * (cols + 1)
    const c = (iv + 1) * (cols + 1)
    const ia = outerCount + a
    const ic = outerCount + c
    indices.push(a, ia, c, ia, ic, c)
    const b = a + cols
    const d = c + cols
    const ib = outerCount + b
    const id = outerCount + d
    indices.push(b, d, ib, ib, d, id)
  }
  for (let iu = 0; iu < cols; iu += 1) {
    const a = iu
    const b = a + 1
    const ia = outerCount + a
    const ib = outerCount + b
    indices.push(a, b, ia, ia, b, ib)
    const c = rows * (cols + 1) + iu
    const d = c + 1
    const ic = outerCount + c
    const id = outerCount + d
    indices.push(c, ic, d, ic, id, d)
  }

  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()

  const shellMaterial = apronMaterial.clone()
  shellMaterial.side = THREE.DoubleSide
  const shell = new THREE.Mesh(geometry, shellMaterial)
  shell.name = 'chef-apron-shell'
  shell.castShadow = true
  shell.receiveShadow = true
  group.add(shell)

  // 沿着围裙外轮廓绕一圈浅色滚边，边缘不再是纸片切面。
  const hem: any[] = []
  const pushHem = (v: number, u: number) => {
    const point = surfacePoint(v, u, -0.006)
    hem.push(point)
  }
  for (let iu = 0; iu < cols; iu += 1) pushHem(0, iu / cols)
  for (let iv = 1; iv < rows; iv += 1) pushHem(iv / rows, 1)
  for (let iu = cols; iu >= 0; iu -= 1) pushHem(1, iu / cols)
  for (let iv = rows - 1; iv > 0; iv -= 1) pushHem(iv / rows, 0)

  const hemCurve = new THREE.CatmullRomCurve3(hem, true, 'centripetal')
  const hemMesh = new THREE.Mesh(
    new THREE.TubeGeometry(hemCurve, 150, 0.015, 8, true),
    trimMaterial,
  )
  hemMesh.name = 'chef-apron-piping'
  hemMesh.castShadow = true
  hemMesh.receiveShadow = true
  group.add(hemMesh)

  return group
}

function buildChefTorso(coatMaterial: any) {
  const profile = new THREE.SplineCurve(
    CHEF_TORSO_PROFILE.map(([y, radius]) => new THREE.Vector2(radius, y)),
  ).getPoints(36)
  const geometry = new THREE.LatheGeometry(
    profile.map((point: any) => new THREE.Vector2(Math.max(0.06, point.x), point.y)),
    40,
  )
  const mesh = new THREE.Mesh(geometry, coatMaterial)
  mesh.name = 'chef-torso'
  mesh.scale.z = 0.82
  mesh.castShadow = true
  mesh.receiveShadow = true
  return mesh
}

function buildChefArm(
  side: number,
  coatMaterial: any,
  skinMaterial: any,
  cuffMaterial: any,
) {
  const shoulder = new THREE.Group()
  shoulder.name = side < 0 ? 'chef-arm-wave' : 'chef-arm-spatula'
  const hang = new THREE.Group()
  hang.rotation.z = side * 0.06
  shoulder.add(hang)

  const shoulderCap = sphere(0.125, coatMaterial, 0, -0.015, 0, 1, 0.92, 1)
  shoulderCap.name = 'chef-shoulder'
  hang.add(shoulderCap)

  const upperArm = chefCapsule(0.095, 0.15, coatMaterial, 0, -0.17, 0)
  upperArm.name = 'chef-upper-arm'
  hang.add(upperArm)

  const elbow = sphere(0.103, coatMaterial, 0, -0.315, 0)
  elbow.name = 'chef-elbow'
  hang.add(elbow)

  const forearmPivot = new THREE.Group()
  forearmPivot.position.set(0, -0.315, 0)
  forearmPivot.rotation.x = -0.18
  forearmPivot.rotation.z = -side * 0.04
  hang.add(forearmPivot)

  const forearm = chefCapsule(0.082, 0.13, coatMaterial, 0, -0.13, 0)
  forearm.name = 'chef-forearm'
  forearmPivot.add(forearm)

  const cuff = cylinder(0.11, 0.105, 0.072, cuffMaterial, 0, -0.205, 0)
  cuff.name = 'chef-cuff'
  forearmPivot.add(cuff)

  const hand = sphere(0.105, skinMaterial, 0, -0.252, 0.005, 1.03, 0.95, 1.1)
  hand.name = 'chef-hand'
  forearmPivot.add(hand)
  const thumb = sphere(0.034, skinMaterial, side * 0.067, -0.232, 0.072, 1.15, 0.9, 1.2)
  thumb.name = 'chef-thumb'
  forearmPivot.add(thumb)

  return shoulder
}

function buildChef() {

  chefRoot = new THREE.Group()
  chefRoot.position.set(CHEF_HOME.x, 0, CHEF_HOME.z)
  // 根节点只允许 Y 轴偏转；X/Z 必须严格为 0，身体中轴线才能垂直地面。
  chefRoot.rotation.set(0, chefBaseRotation, 0)
  chefRoot.scale.setScalar(CHEF_SCALE)
  scene.add(chefRoot)

  // 柔和接触阴影：径向渐变贴片比硬边圆形更像真实 AO，
  // 脚下中心更深、边缘完全透明；贴在毯面上、鞋底下方，脚底不会悬空。
  const shadowTexture = makeCanvasTexture(128, 128, (ctx, w, h) => {
    const gradient = ctx.createRadialGradient(w / 2, h / 2, 2, w / 2, h / 2, w * 0.48)
    gradient.addColorStop(0, 'rgba(24, 19, 15, 0.76)')
    gradient.addColorStop(0.3, 'rgba(24, 19, 15, 0.52)')
    gradient.addColorStop(0.64, 'rgba(24, 19, 15, 0.2)')
    gradient.addColorStop(1, 'rgba(24, 19, 15, 0)')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, w, h)
  })
  chefShadow = new THREE.Mesh(
    new THREE.PlaneGeometry(1.84, 1.1),
    new THREE.MeshBasicMaterial({
      map: shadowTexture,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
      toneMapped: false,
    }),
  )
  chefShadow.rotation.x = -Math.PI / 2
  // 地毯面在 y=0.014，阴影落在毯面上、脚底 0.016 之下。
  chefShadow.position.set(CHEF_HOME.x, 0.015, CHEF_HOME.z)
  chefShadow.renderOrder = 1
  scene.add(chefShadow)

  chefBody = new THREE.Group()
  chefBody.rotation.set(0, 0, 0)
  chefRoot.add(chefBody)

  const skin = clay(0xf4c6a3, { roughness: 0.82, clearcoat: 0.02, sheen: 0.22 })
  const skinShade = clay(0xe4ae8c, { roughness: 0.86, clearcoat: 0.01 })
  const coat = clay(0xfffaef, { roughness: 0.86, clearcoat: 0.03, sheen: 0.24 })
  const coatShade = clay(0xf3e7d3, { roughness: 0.9, clearcoat: 0.02 })
  const apronMat = clay(0x86d8c2, {
    roughness: 0.9,
    clearcoat: 0.02,
    sheen: 0.42,
    sheenColor: new THREE.Color(0xd6fff2),
  })
  const trimMat = clay(0xf8f1de, { roughness: 0.9, clearcoat: 0.02, sheen: 0.25 })
  const beltMat = clay(0x67c8b1, { roughness: 0.92, clearcoat: 0.01 })
  const pants = clay(0xf8f5ec, { roughness: 0.88, clearcoat: 0.03, sheen: 0.22 })
  // 白色厨师鞋，和奶油白裤装、薄荷围裙形成清爽的层次，不再是一整块深色。
  const shoe = clay(0xf4f8f5, { roughness: 0.6, clearcoat: 0.12 })
  const shoeSole = clay(0xbfd2cb, { roughness: 0.82, clearcoat: 0.04 })
  const shoeHighlight = clay(0xffffff, { roughness: 0.5, clearcoat: 0.16 })
  const pupil = clay(0x3b2b2d, { roughness: 0.52, clearcoat: 0.12 })
  const eyeWhite = clay(0xfff8ec, { roughness: 0.58, clearcoat: 0.04 })
  const cheek = clay(0xf29a9a, { roughness: 0.96, clearcoat: 0 })
  const mouthMat = clay(0x8b4a42, { roughness: 0.82, clearcoat: 0 })
  const browMat = clay(0x6b4b3e, { roughness: 0.92, clearcoat: 0 })
  const buttonMat = clay(0xefd9b6, { roughness: 0.7, clearcoat: 0.05 })
  const hatMat = clay(0xfffdf5, { roughness: 0.92, clearcoat: 0.01, sheen: 0.3 })

  // 自然直立站姿：双腿微开、脚掌完全朝前并平贴地面，不旋转任何腿骨。
  // 鞋底最低点约为 y=0.016，刚好落在地毯面 y=0.014 上方。
  for (const side of [-1, 1]) {
    const x = side * 0.19
    const hip = sphere(0.16, pants, x, 0.506, 0, 1, 0.92, 1.02)
    hip.name = side < 0 ? 'chef-pants-hip-left' : 'chef-pants-hip-right'
    const leg = chefCapsule(0.10, 0.22, pants, x, 0.356, 0)
    leg.name = side < 0 ? 'chef-pants-leg-left' : 'chef-pants-leg-right'
    const ankleCuff = cylinder(0.112, 0.105, 0.055, coatShade, x, 0.196, 0)
    ankleCuff.name = 'chef-pants-cuff'
    const sole = roundedBox(0.26, 0.055, 0.36, 0.065, shoeSole, x, 0.0435, 0.055)
    sole.name = 'chef-shoe-sole'
    const heel = roundedBox(0.12, 0.07, 0.12, 0.03, shoeSole, x, 0.0755, -0.08)
    heel.name = 'chef-shoe-heel'
    const shoeUpper = sphere(0.15, shoe, x, 0.1305, 0.072, 1.18, 0.7, 1.55)
    shoeUpper.name = 'chef-shoe'
    const toeHighlight = sphere(0.07, shoeHighlight, x, 0.1205, 0.205, 1.25, 0.5, 1.05)
    toeHighlight.name = 'chef-shoe-toe'
    chefBody.add(hip, leg, ankleCuff, sole, heel, shoeUpper, toeHighlight)
  }

  // 圆润的厨师服躯干（Lathe 曲面，不再是雪人球）
  const torso = buildChefTorso(coat)
  chefBody.add(torso)

  const neck = cylinder(0.145, 0.16, 0.18, skin, 0, 1.34, 0)
  neck.name = 'chef-neck'
  chefBody.add(neck)

  // 领口：柔软立领 + 两片立体翻领
  const collar = new THREE.Mesh(
    new THREE.CylinderGeometry(0.225, 0.255, 0.105, 28, 1, true),
    coatShade,
  )
  collar.name = 'chef-collar'
  collar.position.y = 1.16
  collar.scale.z = 0.84
  chefBody.add(collar)
  // 领片落在围裙胸片上沿两侧，不贴到下巴上，正面和 3/4 侧都能看到。
  for (const side of [-1, 1]) {
    const lapelUnder = roundedBox(0.175, 0.075, 0.05, 0.025, trimMat, side * 0.22, 1.105, 0.265)
    lapelUnder.rotation.z = side * 0.56
    lapelUnder.name = 'chef-lapel-trim'
    const lapel = roundedBox(0.15, 0.058, 0.052, 0.024, coat, side * 0.215, 1.11, 0.286)
    lapel.rotation.z = side * 0.56
    lapel.rotation.y = side * 0.16
    lapel.name = 'chef-lapel'
    chefBody.add(lapelUnder, lapel)
  }

  // 双排扣门襟在身体右侧，两颗小纽扣不会压到脸或围裙。
  const placket = roundedBox(0.05, 0.18, 0.025, 0.012, coatShade, 0.265, 1.07, 0.228)
  placket.rotation.y = -0.16
  placket.name = 'chef-placket'
  chefBody.add(placket)
  for (const y of [1.105, 1.02]) {
    const button = sphere(0.023, buttonMat, 0.286, y, 0.244, 1, 1, 0.55)
    button.name = 'chef-button'
    const buttonHole = sphere(0.008, browMat, 0.286, y, 0.256, 1, 1, 0.45)
    chefBody.add(button, buttonHole)
  }

  // 环绕躯干的立体围裙：曲面半身裙 + 收窄胸片 + 一圈浅色滚边
  const apronGroup = buildChefApron(apronMat, trimMat)
  chefBody.add(apronGroup)

  // 立体小口袋：浅色包边 + 薄荷布面 + 圆角袋口
  const pocketY = 0.735
  const pocketFrontZ = (chefTorsoRadiusAt(pocketY) + 0.036) * 0.82
  const pocketBorder = roundedBox(0.245, 0.165, 0.045, 0.035, trimMat, 0, pocketY, pocketFrontZ + 0.02)
  pocketBorder.name = 'chef-pocket-trim'
  const pocket = roundedBox(0.205, 0.13, 0.056, 0.028, apronMat, 0, pocketY + 0.004, pocketFrontZ + 0.043)
  pocket.name = 'chef-pocket'
  pocket.rotation.x = -0.045
  const pocketLip = roundedBox(0.215, 0.03, 0.062, 0.014, trimMat, 0, pocketY + 0.075, pocketFrontZ + 0.045)
  pocketLip.name = 'chef-pocket-lip'
  chefBody.add(pocketBorder, pocket, pocketLip)

  // 白色挂脖带绕过颈后
  const neckStrap = chefTube(
    [
      [-0.148, 1.095, 0.332],
      [-0.205, 1.215, 0.225],
      [-0.185, 1.305, 0.055],
      [-0.10, 1.33, -0.14],
      [0, 1.325, -0.235],
      [0.10, 1.33, -0.14],
      [0.185, 1.305, 0.055],
      [0.205, 1.215, 0.225],
      [0.148, 1.095, 0.332],
    ],
    0.026,
    trimMat,
  )
  neckStrap.name = 'chef-neck-strap'
  chefBody.add(neckStrap)
  for (const side of [-1, 1]) {
    const strapTab = roundedBox(0.05, 0.06, 0.035, 0.014, trimMat, side * 0.148, 1.10, 0.332)
    strapTab.rotation.z = side * 0.18
    strapTab.name = 'chef-strap-tab'
    chefBody.add(strapTab)
  }

  // 腰带绕到背后，两侧垂带 + 背后蝴蝶结
  const belt = new THREE.Mesh(new THREE.TorusGeometry(0.365, 0.032, 8, 48), beltMat)
  belt.name = 'chef-waist-belt'
  belt.rotation.x = Math.PI / 2
  belt.scale.y = 0.82
  belt.position.y = 0.845
  chefBody.add(belt)
  const beltEdge = new THREE.Mesh(new THREE.TorusGeometry(0.37, 0.01, 6, 48), trimMat)
  beltEdge.name = 'chef-waist-belt-trim'
  beltEdge.rotation.x = Math.PI / 2
  beltEdge.scale.y = 0.82
  beltEdge.position.y = 0.812
  chefBody.add(beltEdge)

  for (const side of [-1, 1]) {
    const tie = chefTube(
      [
        [side * 0.315, 0.85, 0.1],
        [side * 0.365, 0.83, -0.02],
        [side * 0.355, 0.75, -0.17],
        [side * 0.27, 0.69, -0.25],
      ],
      0.024,
      beltMat,
    )
    tie.name = 'chef-waist-tie'
    chefBody.add(tie)
    const tieTip = sphere(0.027, trimMat, side * 0.29, 0.69, -0.275, 1, 0.9, 1)
    tieTip.name = 'chef-waist-tie-tip'
    chefBody.add(tieTip)
  }

  const bow = new THREE.Group()
  bow.name = 'chef-waist-bow'
  bow.position.set(0, 0.86, -0.27)
  for (const side of [-1, 1]) {
    const loop = sphere(0.105, apronMat, side * 0.075, 0.012, 0, 1.45, 0.68, 0.32)
    loop.rotation.z = side * 0.52
    loop.name = 'chef-bow-loop'
    bow.add(loop)
    const loopTrim = sphere(0.058, trimMat, side * 0.066, 0.008, 0.012, 1.4, 0.56, 0.3)
    loopTrim.rotation.z = side * 0.52
    loopTrim.name = 'chef-bow-trim'
    bow.add(loopTrim)
  }
  const bowKnot = sphere(0.055, trimMat, 0, 0.005, 0.025, 1.05, 1, 0.75)
  bowKnot.name = 'chef-bow-knot'
  bow.add(bowKnot)
  chefBody.add(bow)

  // 手臂（肩部枢轴，肘部自然微屈；待机保持自然下垂/小幅前弯）
  chefArmWave = buildChefArm(-1, coat, skin, coatShade)
  chefArmWave.position.set(-0.43, 1.10, 0.02)
  // 左臂贴近身体，向前弯约 10°，手轻放在身前。
  chefArmWave.rotation.z = -0.16
  chefArmWave.rotation.x = -0.18
  chefBody.add(chefArmWave)

  chefArmSpatula = buildChefArm(1, coat, skin, coatShade)
  chefArmSpatula.position.set(0.43, 1.10, 0.02)
  // 右臂在腰前握小锅铲，肘部微收，不向侧面张开。
  chefArmSpatula.rotation.z = 0.12
  chefArmSpatula.rotation.x = -0.28
  chefBody.add(chefArmSpatula)

  // 锅铲：木柄 + 有厚度的圆角铲头
  const spatula = new THREE.Group()
  spatula.name = 'chef-spatula'
  spatula.position.set(0.026, -0.55, 0.072)
  spatula.rotation.x = -0.22
  const spatulaHandle = cylinder(0.024, 0.028, 0.55, clay(0xa66f42, { roughness: 0.86, clearcoat: 0.02 }), 0, 0.27, 0)
  const spatulaBlade = roundedBox(
    0.20,
    0.24,
    0.05,
    0.02,
    clay(0xcbd3d6, { metalness: 0.45, roughness: 0.38, clearcoat: 0.2 }),
    0,
    0.57,
    0,
  )
  spatulaBlade.rotation.x = 0.08
  spatula.add(spatulaHandle, spatulaBlade)
  chefArmSpatula.add(spatula)

  // 头
  chefHead = new THREE.Group()
  chefHead.position.set(0, 1.55, 0)
  chefBody.add(chefHead)
  const head = sphere(0.46, skin, 0, 0, 0, 1, 0.98, 0.96)
  head.name = 'chef-head'
  chefHead.add(head)
  const leftEar = sphere(0.125, skin, -0.44, 0.0, 0, 1, 1, 0.7)
  const rightEar = sphere(0.125, skin, 0.44, 0.0, 0, 1, 1, 0.7)
  leftEar.name = 'chef-ear'
  rightEar.name = 'chef-ear'
  chefHead.add(leftEar, rightEar)
  chefHead.add(sphere(0.10, cheek, -0.25, -0.09, 0.385, 1, 0.58, 0.32))
  chefHead.add(sphere(0.10, cheek, 0.25, -0.09, 0.385, 1, 0.58, 0.32))
  const nose = sphere(0.038, skinShade, 0, 0.005, 0.462, 1, 0.82, 0.7)
  nose.name = 'chef-nose'
  chefHead.add(nose)

  chefEyes = []
  for (const x of [-0.16, 0.16]) {
    const eye = new THREE.Group()
    eye.name = 'chef-eye'
    eye.position.set(x, 0.07, 0.425)
    const sclera = sphere(0.082, eyeWhite, 0, 0, 0, 1, 1.12, 0.34)
    sclera.name = 'chef-eye-white'
    const iris = sphere(0.052, pupil, 0, 0, 0.026, 1, 1.1, 0.32)
    iris.name = 'chef-pupil'
    const sparkle = sphere(0.014, new THREE.MeshBasicMaterial({ color: 0xffffff }), 0.018, 0.03, 0.057)
    sparkle.name = 'chef-eye-sparkle'
    eye.add(sclera, iris, sparkle)
    chefHead.add(eye)
    chefEyes.push(eye)
  }

  const leftBrow = new THREE.Mesh(new THREE.CapsuleGeometry(0.013, 0.08, 6, 10), browMat)
  leftBrow.rotation.z = Math.PI / 2
  leftBrow.position.set(-0.16, 0.235, 0.43)
  const rightBrow = leftBrow.clone()
  rightBrow.position.x = 0.16
  leftBrow.name = 'chef-brow'
  rightBrow.name = 'chef-brow'
  chefHead.add(leftBrow, rightBrow)

  const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.078, 0.019, 8, 24, Math.PI), mouthMat)
  mouth.rotation.z = Math.PI
  mouth.position.set(0, -0.09, 0.44)
  mouth.name = 'chef-smile'
  chefHead.add(mouth)

  // 蓬松奶油白蘑菇帽：软帽箍 + 交叠云朵，不用硬圆柱
  chefHat = new THREE.Group()
  chefHat.position.set(0, 0.35, 0)
  chefHead.add(chefHat)
  const hatBand = sphere(0.365, clay(0xf3e8d4, { roughness: 0.94, clearcoat: 0.01 }), 0, 0.035, 0, 1, 0.4, 1)
  hatBand.name = 'chef-hat-band'
  chefHat.add(hatBand)
  const hatRim = new THREE.Mesh(new THREE.TorusGeometry(0.36, 0.04, 8, 32), hatMat)
  hatRim.name = 'chef-hat-rim'
  hatRim.rotation.x = Math.PI / 2
  hatRim.scale.y = 0.84
  hatRim.position.y = 0.005
  chefHat.add(hatRim)
  const hatPuffs = [
    [0, 0.31, 0, 0.25],
    [-0.24, 0.27, 0.02, 0.19],
    [0.24, 0.27, 0.02, 0.19],
    [-0.12, 0.41, -0.04, 0.185],
    [0.12, 0.40, -0.03, 0.18],
    [0, 0.26, 0.18, 0.16],
    [-0.34, 0.17, 0.04, 0.15],
    [0.34, 0.17, 0.04, 0.15],
    [-0.18, 0.36, 0.11, 0.13],
    [0.18, 0.36, 0.11, 0.13],
  ]
  hatPuffs.forEach(([x, y, z, r]) => {
    const puff = sphere(r, hatMat, x, y, z, 1.02, 0.96, 1.02)
    puff.name = 'chef-hat-puff'
    chefHat.add(puff)
  })

  // 腮红 & 细节
  chefRoot.traverse((object: any) => {
    if (!object.isMesh) return
    object.castShadow = true
    object.receiveShadow = true
    object.userData.kind = 'chef'
    interactive.push(object)
  })
}

/* -------------------------------------------------------------------------- */
/* 场景初始化 / 动画                                                          */
/* -------------------------------------------------------------------------- */
function buildScene() {
  const host = hostRef.value
  if (!host) return

  scene = new THREE.Scene()
  bgClay = makeBackdrop('clay')
  bgTech = makeBackdrop('tech')
  tileClay = makeTileTexture('clay')
  tileTech = makeTileTexture('tech')
  windowTexture = makeWindowTexture()
  dotTexture = makeDotTexture()
  ringTexture = makeRingTexture()
  scene.background = props.theme === 'tech' ? bgTech : bgClay
  scene.fog = new THREE.FogExp2(props.theme === 'tech' ? 0x071a25 : 0x214846, 0.014)

  camera = new THREE.PerspectiveCamera(DEFAULT_FOV, 1.5, 0.1, 80)
  camera.position.copy(CAMERA_POSITION)
  currentDrawerDolly = drawerDollyTarget()
  const initialDirection = camera.position.clone().sub(CAMERA_TARGET)
  if (initialDirection.lengthSq() > 0.0001) {
    camera.position.addScaledVector(initialDirection.normalize(), currentDrawerDolly)
  }
  camera.fov = drawerFov()
  camera.updateProjectionMatrix()
  currentDrawerShift = viewShift()
  camera.position.x += currentDrawerShift
  camera.lookAt(CAMERA_TARGET.x + currentDrawerShift, CAMERA_TARGET.y, CAMERA_TARGET.z)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.08
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  renderer.setSize(Math.max(1, host.clientWidth), Math.max(1, host.clientHeight), false)
  host.appendChild(renderer.domElement)

  const canvas = renderer.domElement
  const onContextLost = (event: Event) => {
    event.preventDefault()
    stopLoop()
    emit('error')
  }
  canvas.addEventListener('webglcontextlost', onContextLost)
  cleanupListeners.push(() => canvas.removeEventListener('webglcontextlost', onContextLost))

  buildLights()
  buildRoom()
  buildCabinet()
  buildCounter()
  buildRefrigerator()
  buildRecipeBook()
  buildChef()
  syncItems()
  applyTheme(props.theme)

  controls = new OrbitControls(camera, canvas)
  controls.enableDamping = true
  controls.dampingFactor = 0.07
  controls.enablePan = false
  controls.enableZoom = true
  controls.rotateSpeed = 0.46
  controls.zoomSpeed = 0.7
  // 正面机位需要更长的观察距离：10.2m~12.4m，禁止贴脸或退到前墙外。
  controls.minDistance = 10.2
  controls.maxDistance = 12.4
  // 79°~86°：约 4°~11° 的轻俯视，后墙保持水平，不出现斜侧俯拍。
  controls.minPolarAngle = THREE.MathUtils.degToRad(79)
  controls.maxPolarAngle = THREE.MathUtils.degToRad(86)
  // 默认完全正面；手动拖动也最多只允许 ±5.7°，不把房间转成斜侧视角。
  controls.minAzimuthAngle = -0.1
  controls.maxAzimuthAngle = 0.1
  controls.target.set(
    CAMERA_TARGET.x + currentDrawerShift,
    CAMERA_TARGET.y,
    CAMERA_TARGET.z,
  )
  controls.update()
  clampCameraInsideRoom()
  controls.addEventListener('start', onControlStart)
  controls.addEventListener('end', onControlEnd)
  cleanupListeners.push(() => {
    controls?.removeEventListener?.('start', onControlStart)
    controls?.removeEventListener?.('end', onControlEnd)
  })

  // 后处理：景深（背景虚化，主体保持清晰）
  composer = new EffectComposer(renderer)
  composer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75))
  composer.addPass(new RenderPass(scene, camera))
  bokehPass = new BokehPass(scene, camera, {
    // 新机位到厨师约 8.8m：焦点落在角色身上，后墙只保留很轻的景深。
    focus: 8.8,
    aperture: props.immersive ? 0.00055 : 0.0003,
    maxblur: 0.005,
  })
  composer.addPass(bokehPass)
  composer.addPass(new OutputPass())
  composer.setSize(Math.max(1, host.clientWidth), Math.max(1, host.clientHeight))

  const resize = () => {
    if (!host || !renderer || !camera) return
    const width = Math.max(1, host.clientWidth)
    const height = Math.max(1, host.clientHeight)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    syncDrawerView()
    composer?.setSize(width, height)
    if (bokehPass?.uniforms?.aspect) bokehPass.uniforms.aspect.value = width / height
    updateLabelPositions()
  }
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host)
  resize()

  // 点击 / 悬停
  canvas.addEventListener('pointerdown', onPointerDown)
  canvas.addEventListener('pointerup', onPointerUp)
  canvas.addEventListener('pointermove', onPointerMove)
  canvas.addEventListener('pointerleave', onPointerLeave)
  cleanupListeners.push(() => {
    canvas.removeEventListener('pointerdown', onPointerDown)
    canvas.removeEventListener('pointerup', onPointerUp)
    canvas.removeEventListener('pointermove', onPointerMove)
    canvas.removeEventListener('pointerleave', onPointerLeave)
  })

  visibilityObserver = new IntersectionObserver(
    (entries) => {
      visible = entries.some((entry) => entry.isIntersecting)
      updateRunning()
    },
    { threshold: 0.05 },
  )
  visibilityObserver.observe(host)

  document.addEventListener('visibilitychange', onVisibilityChange)
  cleanupListeners.push(() => document.removeEventListener('visibilitychange', onVisibilityChange))

  // 先渲染一帧，再通知外壳隐藏 loading
  renderFrame(0.016)
  emit('ready')
  updateRunning()
}

function onControlStart() {
  userInteracting = true
  lastInteraction = elapsed
}

function onControlEnd() {
  userInteracting = false
  lastInteraction = elapsed
}

function onVisibilityChange() {
  updateRunning()
}

function updateRunning() {
  const shouldRun = visible && !document.hidden && Boolean(renderer) && !disposed
  if (shouldRun && !running) startLoop()
  else if (!shouldRun && running) stopLoop()
}

function startLoop() {
  if (running) return
  running = true
  lastFrame = performance.now()
  raf = requestAnimationFrame(animate)
}

function stopLoop() {
  running = false
  if (raf) cancelAnimationFrame(raf)
  raf = 0
}

function onPointerDown(event: PointerEvent) {
  pointerDown = { x: event.clientX, y: event.clientY, time: performance.now() }
}

function onPointerMove(event: PointerEvent) {
  if (!renderer || !camera) return
  const now = performance.now()
  if (now - hoverThrottle < 90) return
  hoverThrottle = now
  const hit = pick(event)
  const canvas = renderer.domElement
  canvas.style.cursor = hit?.object?.userData?.kind ? 'pointer' : 'grab'
  // 悬停冰箱柜门时展开全部食材标签，移开后回到 4 个紧急标签。
  const overCabinet = hit?.object?.userData?.kind === 'door'
  if (cabinetHovered.value !== overCabinet) cabinetHovered.value = overCabinet
}

function onPointerLeave() {
  if (renderer?.domElement) renderer.domElement.style.cursor = ''
  cabinetHovered.value = false
}

function onPointerUp(event: PointerEvent) {
  const moved = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y)
  const duration = performance.now() - pointerDown.time
  if (moved > 7 || duration > 450) return
  const hit = pick(event)
  if (!hit) return
  const data = hit.object?.userData || {}
  if (data.kind === 'chef') {
    triggerWave()
    emit('selectChef')
    return
  }
  if (data.kind === 'item') {
    const item = props.items.find((entry) => entry.id === Number(data.itemId))
    if (item) {
      focusChefOn('ingredients', 2.8)
      emit('selectItem', item)
    }
    return
  }
  if (data.kind === 'door') {
    focusChefOn('ingredients', 2.8)
    emit('toggleCabinet')
    return
  }
  if (data.kind === 'drawer') {
    const drawer = drawerGroups[Number(data.drawerIndex)]
    if (drawer) drawer.open = !drawer.open
    return
  }
  if (data.kind === 'stove') {
    focusChefOn('stove', 2.8)
    return
  }
  if (data.kind === 'book') {
    focusChefOn('book', 2.5)
    emit('toggleBook')
  }
}

function pick(event: PointerEvent) {
  if (!renderer || !camera) return null
  const rect = renderer.domElement.getBoundingClientRect()
  if (!rect.width || !rect.height) return null
  pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
  pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
  raycaster.setFromCamera(pointer, camera)
  const targets = interactive.filter((object) => object?.parent && object.visible)
  return raycaster.intersectObjects(targets, false)[0] || null
}

/* -------------------------------------------------------------------------- */
/* 主题、选择、动画触发                                                       */
/* -------------------------------------------------------------------------- */
function applyTheme(theme: KitchenTheme) {
  if (!scene) return
  const tech = theme === 'tech'
  scene.background = tech ? bgTech : bgClay
  if (scene.fog) {
    scene.fog.color.set(tech ? 0x071a25 : 0x214846)
    scene.fog.density = tech ? 0.018 : 0.014
  }
  themeMaterials.wall?.color.set(tech ? 0x0b2230 : 0x2b6262)
  themeMaterials.sideWall?.color.set(tech ? 0x081823 : 0x245457)
  themeMaterials.frontWall?.color.set(tech ? 0x0a1d29 : 0x28605f)
  themeMaterials.wallTrim?.color.set(tech ? 0x12384b : 0x4a7c74)
  themeMaterials.ceiling?.color.set(tech ? 0x0a1b25 : 0xe9dcc8)
  themeMaterials.beam?.color.set(tech ? 0x173847 : 0x8d5b3d)
  themeMaterials.baseboard?.color.set(tech ? 0x1b3d49 : 0xd7c2a1)
  themeMaterials.fridgeBody?.color.set(tech ? 0x17313d : 0xdbe8df)
  themeMaterials.fridgeSide?.color.set(tech ? 0x102733 : 0xbfd2ca)
  themeMaterials.fridgeSeal?.color.set(tech ? 0x2b5363 : 0x6f8781)
  themeMaterials.fridgeHandle?.color.set(tech ? 0x8ed8e8 : 0x9ca9a6)
  themeMaterials.windowFrame?.color.set(tech ? 0x2e4b5b : 0x7d4c37)
  themeMaterials.curtain?.color.set(tech ? 0x1b4a5e : 0xd98f7c)
  themeMaterials.rug?.color.set(tech ? 0x163a4a : 0xe78776)
  themeMaterials.shelfWood?.color.set(tech ? 0x29414f : 0xb78354)
  themeMaterials.cabinetFrame?.color.set(tech ? 0x244a5c : 0xd9c8a7)
  themeMaterials.cabinetShelf?.color.set(tech ? 0x1b3a49 : 0xbfa889)
  themeMaterials.cabinetInner?.color.set(tech ? 0x06141d : 0x0c252c)
  themeMaterials.cabinetInner?.emissive?.set(tech ? 0x0c4b63 : 0x0a3437)
  themeMaterials.cabinetLed?.color.set(tech ? 0x46f0ff : 0x8fffe0)
  themeMaterials.handle?.color.set(tech ? 0x9ad8e6 : 0xf0c27a)
  themeMaterials.counterBase?.color.set(tech ? 0x101c25 : 0x7c4d37)
  themeMaterials.counterTop?.color.set(tech ? 0x27414e : 0xf1ddc0)
  themeMaterials.stove?.color.set(tech ? 0x050b10 : 0x222d34)
  themeMaterials.pot?.color.set(tech ? 0x5f7685 : 0xd89f5d)
  themeMaterials.potRim?.color.set(tech ? 0x93acb9 : 0xf1c27d)
  themeMaterials.glass?.color?.set(tech ? 0x56d9ff : 0xbff8e8)
  themeMaterials.glass.opacity = tech ? 0.16 : 0.2
  themeGlass.forEach((material) => {
    material.color.set(tech ? 0x56d9ff : 0xbff8e8)
    material.opacity = tech ? 0.16 : 0.2
  })
  if (themeMaterials.floor) {
    themeMaterials.floor.map = tech ? tileTech : tileClay
    themeMaterials.floor.color.set(tech ? 0x9fb6c4 : 0xffffff)
    themeMaterials.floor.needsUpdate = true
  }
  hemiLight?.color.set(tech ? 0x7fe8ff : 0xbff4ff)
  hemiLight?.groundColor.set(tech ? 0x173a4a : 0x633c2e)
  hemiLight && (hemiLight.intensity = tech ? 1.0 : 1.25)
  ambientLight?.color.set(tech ? 0xd8f8ff : 0xffe4c8)
  ambientLight && (ambientLight.intensity = tech ? 0.4 : 0.34)
  keyLight?.color.set(tech ? 0xc8f7ff : 0xffd7a6)
  keyLight && (keyLight.intensity = tech ? 2.1 : 2.6)
  windowLight?.color.set(tech ? 0x5ee6ff : 0xffb36b)
  windowLight && (windowLight.intensity = tech ? 30 : 38)
  lampLight?.color.set(tech ? 0x9eefff : 0xffd39a)
  lampLight && (lampLight.intensity = tech ? 22 : 26)
  cabinetLight?.color.set(tech ? 0x5ff2ff : 0x8fffe0)
  cabinetLight && (cabinetLight.intensity = tech ? 20 : 14)
  rimLight?.color.set(tech ? 0x46f0ff : 0x6be3ff)
  rimLight && (rimLight.intensity = tech ? 22 : 16)
  ceilingLight?.color.set(tech ? 0xaeeeff : 0xffdfb4)
  ceilingLight && (ceilingLight.intensity = tech ? 12 : 15)
  dustMaterial?.color.set(tech ? 0x9cf4ff : 0xffe1b2)
  bokehDust.forEach((entry, index) => {
    const colors = tech ? [0x6ff2ff, 0x3cb7ff, 0x9dfff0, 0x4e8cff] : [0xffc98b, 0x8fffe0, 0xff9c8f, 0x7dd3ff]
    entry.sprite.material.color.set(colors[index % colors.length])
  })
}

function applySelection() {
  for (const entry of itemEntries) {
    const selected = Number(props.selectedId) === Number(entry.item.id)
    entry.group.userData.__selected = selected
  }
}

function triggerWave() {
  waveUntil = elapsed + 2.2
  lastInteraction = elapsed
}

/** DOM 食材标签的点击入口：即使重复点同一个食材，也重新触发指向动作。 */
function handleItemLabelClick(item: PantryItem) {
  focusChefOn('ingredients', 3)
  emit('selectItem', item)
}

/**
 * 角色对当前交互对象的短时注意：食材柜 / 灶台 / 菜谱。
 * 动画本身是渐入渐出的，不会在点击瞬间“瞬移”转头。
 */
function focusChefOn(target: Exclude<ChefFocus, 'idle'>, duration = 2.6) {
  chefFocus = target
  chefFocusStartedAt = elapsed
  chefFocusUntil = elapsed + duration
  lastInteraction = elapsed
}

function focusPoseWeight(t: number) {
  if (t >= chefFocusUntil || chefFocusStartedAt < 0) return 0
  const fadeIn = clamp((t - chefFocusStartedAt) / 0.32, 0, 1)
  const fadeOut = clamp((chefFocusUntil - t) / 0.4, 0, 1)
  return smoothStep(fadeIn) * smoothStep(fadeOut)
}

function smoothStep(value: number) {
  const x = clamp(value, 0, 1)
  return x * x * (3 - 2 * x)
}

function startCookSequence() {
  // 先停掉挥手等闲置动作；厨师会在原地转身 180°，再走到灶台前停稳、举手准备，
  // 整套引导动作结束后才真正开始切菜、翻炒和加热。
  waveUntil = 0
  chefCookStartedAt = elapsed
  chefCookActionAt = elapsed + CHEF_COOK_DEPLOY_TIME
  chefCookUntil = chefCookActionAt + 6
  autoCookUntil = chefCookActionAt + 5.1
  steamBoostUntil = chefCookActionAt + 5.8
  // 自动生成食谱时烹饪点会同时触发庆祝；先完成引导动作，再开始庆祝。
  if (celebrateUntil > elapsed) celebrateUntil = Math.max(celebrateUntil, chefCookActionAt + 2.6)
  if (chefRoot) {
    chefCookFrom.x = chefRoot.position.x
    chefCookFrom.z = chefRoot.position.z
    chefCookFrom.yaw = chefRoot.rotation.y
  }
  lastInteraction = elapsed
  const actionDelay = Math.max(0, chefCookActionAt - elapsed) + 0.15
  const explicitIngredients = (props.cookIngredients || [])
    .map((name) => String(name || '').trim())
    .filter(Boolean)
  if (explicitIngredients.length) {
    // 菜谱库里点“开始烹饪”时，不一定先把菜加入今日排餐；
    // 直接按菜谱的食材名匹配冰箱库存，让对应食材飞向锅边。
    const matched = itemEntries.filter((entry) =>
      explicitIngredients.some(
        (name) => name && (name.includes(entry.item.name) || entry.item.name.includes(name)),
      ),
    )
    const targets = matched.length ? matched : itemEntries.slice(0, 3)
    targets.slice(0, 5).forEach((entry, index) => spawnFlyer(entry, index, actionDelay))
    return
  }
  const plan = props.plan
  if (!plan) {
    // 没有方案时，至少让临期食材在厨师就位后飞向锅边
    const urgent = itemEntries.slice(0, 3)
    urgent.forEach((entry, index) => spawnFlyer(entry, index, actionDelay))
    return
  }
  const meals = plan.meals || []
  const selectedMealIndex = Math.min(Math.max(0, Number(props.cookMealIndex) || 0), Math.max(0, meals.length - 1))
  const meal = meals[selectedMealIndex]
  const ingredientNames = (meal?.main_ingredients?.length ? meal.main_ingredients : meal?.ingredients || []).map(
    (item: any) => String(item?.name || ''),
  )
  const matched = itemEntries.filter((entry) =>
    ingredientNames.some((name) => name && (name.includes(entry.item.name) || entry.item.name.includes(name))),
  )
  const targets = matched.length ? matched : itemEntries.slice(0, 3)
  targets.slice(0, 5).forEach((entry, index) => spawnFlyer(entry, index, actionDelay))
}

function spawnFlyer(entry: ItemEntry, index: number, delay = 0) {
  const clone = entry.group.clone(true)
  clone.traverse((child: any) => {
    child.castShadow = false
    child.receiveShadow = false
    if (child.isMesh) {
      child.userData.kind = ''
    }
  })
  const start = entry.group.getWorldPosition(new THREE.Vector3())
  start.y += 0.25
  clone.position.copy(start)
  clone.scale.copy(entry.group.scale).multiplyScalar(0.82)
  clone.rotation.copy(entry.group.rotation)
  scene.add(clone)

  const control = start.clone().lerp(potTop, 0.5)
  control.y += 1.15 + index * 0.12
  flyers.push({
    object: clone,
    start,
    control,
    end: potTop.clone(),
    startedAt: elapsed + delay + index * 0.12,
    duration: 0.95,
    baseX: clone.scale.x,
    baseY: clone.scale.y,
    baseZ: clone.scale.z,
    clone: true,
  })
  // 让原食材高亮
  entry.halo.material.opacity = 0.95
  entry.group.userData.__cookPulse = elapsed + 2.4
}

function triggerCelebrate() {
  const deployRemaining = chefCookActionAt > elapsed ? chefCookActionAt - elapsed : 0
  celebrateUntil = elapsed + deployRemaining + 2.6
}

/** 引导动作（转身、就位、举手准备）结束后才激活炒菜、锅火、蒸汽和食材飞入。 */
function cookActionsActive(t: number) {
  // 火、蒸汽、翻炒都属于一次动作窗口；抽屉继续开着也不会把厨师永久锁在灶台前。
  return t >= chefCookActionAt && (t < autoCookUntil || flyers.length > 0)
}

/* -------------------------------------------------------------------------- */
/* 逐帧动画                                                                   */
/* -------------------------------------------------------------------------- */
function animate(now: number) {
  raf = requestAnimationFrame(animate)
  if (!running) return
  const rawDelta = Math.max(0, Math.min(0.05, (now - lastFrame) / 1000))
  lastFrame = now
  renderFrame(rawDelta)
  updateLabelPositions()
}

function renderFrame(delta: number) {
  if (!renderer || !scene || !camera) return
  elapsed += delta
  const t = elapsed

  // 不再自动左右巡视：正面一点透视是这间房的默认构图，避免相机漂移后
  // 地板网格与后墙看起来再次“歪掉”。用户仍可用鼠标做 ±5.7° 的轻量查看。
  controls?.update()
  clampCameraInsideRoom()

  // 食材状态脉动 / 选中缩放
  for (const entry of itemEntries) {
    const selected = Boolean(entry.group.userData.__selected)
    const cookPulse = Number(entry.group.userData.__cookPulse || 0) > t
    const targetScale = entry.baseScale * (selected ? 1.14 : cookPulse ? 1.08 : 1)
    const scale = lerp(entry.group.scale.x, targetScale, 0.14)
    entry.group.scale.setScalar(scale)
    const floatAmp = entry.tone === 'fresh' ? 0.006 : 0.012
    entry.group.position.y = entry.baseY + Math.sin(t * 1.6 + entry.phase) * floatAmp + (selected ? 0.025 : 0)
    entry.halo.position.y = entry.group.position.y + 0.26
    const pulseSpeed = entry.tone === 'expired' ? 7.5 : entry.tone === 'expiring' ? 4.2 : 1.4
    const pulse = 0.5 + 0.5 * Math.sin(t * pulseSpeed + entry.phase)
    const baseOpacity = entry.tone === 'fresh' ? 0.32 : 0.55
    entry.halo.material.opacity = cookPulse ? 0.95 : baseOpacity + pulse * (entry.tone === 'fresh' ? 0.16 : 0.42)
    const haloScale = 0.72 + pulse * (entry.tone === 'fresh' ? 0.06 : 0.12) + (cookPulse ? 0.12 : 0)
    entry.halo.scale.set(haloScale, haloScale, 1)
    if (cookPulse) entry.group.rotation.y = Math.sin(t * 9 + entry.phase) * 0.12
  }

  // 柜门开合
  if (doorPivots) {
    const open = Boolean(props.cabinetOpen)
    doorPivots.left.rotation.y = lerp(doorPivots.left.rotation.y, open ? -1.08 : 0, 0.12)
    doorPivots.right.rotation.y = lerp(doorPivots.right.rotation.y, open ? 1.08 : 0, 0.12)
  }
  // 抽屉滑动
  drawerGroups.forEach((drawer) => {
    const targetZ = drawer.open ? 0.36 : 0
    const nextZ = lerp((drawer.group.userData.__z ?? 0), targetZ, 0.14)
    drawer.group.userData.__z = nextZ
    drawer.group.position.z = -0.79 + nextZ
  })

  animateRecipeBook(t)
  animateChef(t)
  animatePot(t)
  animateFlyers(t)
  animateSteam(t)
  animateRoom(t)

  if (composer) composer.render()
  else renderer.render(scene, camera)
}

function animateChef(t: number) {
  if (!chefRoot || !chefBody) return
  const smooth = (value: number) => {
    const x = clamp(value, 0, 1)
    return x * x * (3 - 2 * x)
  }
  const deployPhase = t - chefCookStartedAt
  const deploying = deployPhase >= 0 && deployPhase < CHEF_COOK_DEPLOY_TIME
  const actionsActive = cookActionsActive(t)
  const celebrate = t < celebrateUntil
  const planning = props.planning && !celebrate
  // 只在一次烹饪动作的时间窗内留在灶台；右侧烹饪步骤抽屉是否还开着不再决定厨师朝向。
  const atStoveWindow = t >= chefCookStartedAt && t < chefCookUntil
  const prepStart = chefCookStartedAt + CHEF_COOK_TURN_TIME + CHEF_COOK_WALK_TIME + CHEF_COOK_SETTLE_TIME
  const prepPose = atStoveWindow ? smooth((t - prepStart) / CHEF_COOK_PREP_TIME) : 0

  let targetX = CHEF_HOME.x
  let targetZ = CHEF_HOME.z
  let targetYaw = chefBaseRotation
  let walking = false

  if (deploying) {
    // 站定原地转向后方灶台 → 直线走到灶台前的烹饪点 → 停稳 → 双手进入准备姿态。
    // 位置和朝向都用 smoothstep 驱动，避免边走边转或停稳后继续滑动。
    if (deployPhase < CHEF_COOK_TURN_TIME) {
      targetX = chefCookFrom.x
      targetZ = chefCookFrom.z
      const yawDelta = Math.atan2(
        Math.sin(CHEF_STOVE.yaw - chefCookFrom.yaw),
        Math.cos(CHEF_STOVE.yaw - chefCookFrom.yaw),
      )
      targetYaw = chefCookFrom.yaw + yawDelta * smooth(deployPhase / CHEF_COOK_TURN_TIME)
    } else if (deployPhase < CHEF_COOK_TURN_TIME + CHEF_COOK_WALK_TIME) {
      const walkBlend = smooth((deployPhase - CHEF_COOK_TURN_TIME) / CHEF_COOK_WALK_TIME)
      targetX = lerp(chefCookFrom.x, CHEF_STOVE.x, walkBlend)
      targetZ = lerp(chefCookFrom.z, CHEF_STOVE.z, walkBlend)
      targetYaw = CHEF_STOVE.yaw
      walking = true
    } else {
      targetX = CHEF_STOVE.x
      targetZ = CHEF_STOVE.z
      targetYaw = CHEF_STOVE.yaw
    }
    chefRoot.position.x = targetX
    chefRoot.position.z = targetZ
    chefRoot.rotation.y = targetYaw
  } else {
    if (atStoveWindow) {
      targetX = CHEF_STOVE.x
      targetZ = CHEF_STOVE.z
      targetYaw = CHEF_STOVE.yaw
    }
    const distanceToTarget =
      Math.abs(targetX - chefRoot.position.x) + Math.abs(targetZ - chefRoot.position.z)
    walking = distanceToTarget > 0.025
    chefRoot.position.x = lerp(chefRoot.position.x, targetX, 0.13)
    chefRoot.position.z = lerp(chefRoot.position.z, targetZ, 0.13)
    chefRoot.rotation.y = lerp(chefRoot.rotation.y, targetYaw, 0.075)
  }

  // 待机时根节点不上下浮动，双脚始终踩实毯面；只有走路和庆祝才允许位移。
  const breath = Math.sin(t * 1.55)
  const bob =
    (walking ? Math.abs(Math.sin(t * 10.5)) * 0.05 : 0) +
    (celebrate ? Math.abs(Math.sin(t * 8)) * 0.08 : 0)
  chefRoot.position.y = bob
  // 身体中轴线严格垂直：X/Z 不参与任何待机或呼吸动画。
  chefRoot.rotation.x = 0
  chefRoot.rotation.z = 0
  if (chefShadow) {
    chefShadow.position.x = chefRoot.position.x
    chefShadow.position.z = chefRoot.position.z
    // 走路时阴影稍稍拉开；站立时保持稳定，不被呼吸缩放带跑。
    chefShadow.scale.setScalar(walking ? 1.06 : 1)
  }
  chefBody.rotation.set(0, 0, 0)
  // 呼吸只做很轻微的躯干体积变化，从脚底向上生长，不带动身体倾斜。
  chefBody.scale.set(
    1 + breath * 0.004,
    1 + breath * 0.008,
    1 + breath * 0.004,
  )

  // 眨眼
  if (t > nextBlink) {
    blinkUntil = t + 0.14
    nextBlink = t + 2.6 + (Math.sin(t * 0.73) + 1) * 1.4
  }
  const blinking = t < blinkUntil || celebrate
  chefEyes.forEach((eye) => {
    eye.scale.y = lerp(eye.scale.y, blinking ? 0.12 : 1, 0.35)
  })

  // 头与帽子：交互时向食材柜（左）或灶台/菜谱（右）转头，
  // 待机时只做很轻的左右观察，避免正脸傻笑和机械式固定朝向。
  const focusWeight = focusPoseWeight(t)
  chefGestureWeight = lerp(chefGestureWeight, focusWeight, 0.09)
  if (chefHead) {
    let focusYaw = 0
    let focusNod = 0
    if (!atStoveWindow && !deploying && chefGestureWeight > 0.01) {
      if (chefFocus === 'ingredients') {
        focusYaw = -0.32
        focusNod = 0.03
      } else if (chefFocus === 'stove') {
        focusYaw = 0.28
        focusNod = -0.02
      } else if (chefFocus === 'book') {
        focusYaw = 0.24
        focusNod = 0.045
      }
    }
    const idleYaw = Math.sin(t * 0.48) * 0.045 + Math.sin(t * 0.17 + 1.1) * 0.018
    const targetHeadYaw = focusYaw * chefGestureWeight + idleYaw * (1 - chefGestureWeight)
    chefHeadYaw = lerp(chefHeadYaw, targetHeadYaw, 0.075)
    chefHead.rotation.y = chefHeadYaw
    const headTilt = planning
      ? Math.sin(t * 1.2) * 0.04
      : Math.sin(t * 1.1) * 0.012 + focusYaw * 0.015
    chefHead.rotation.z = lerp(chefHead.rotation.z, headTilt, 0.06)
    chefHead.rotation.x = lerp(
      chefHead.rotation.x,
      planning ? -0.12 : focusNod * chefGestureWeight,
      0.05,
    )
  }
  if (chefHat) {
    // 帽子滞后于头部的微小晃动，增加柔软织物的感觉。
    chefHat.rotation.z = Math.sin(t * 1.5) * 0.018 - chefHeadYaw * 0.1
    chefHat.position.y = 0.35 + Math.sin(t * 1.7) * 0.007
  }

  // 挥手 / 准备姿态 / 切菜 / 炒菜
  // 准备姿态用当前引导进度直接驱动，保证在切菜、翻炒的后续动作开始前双手已经到位。
  const prepReady = atStoveWindow && !actionsActive && t < chefCookActionAt && prepPose > 0
  if (chefArmWave) {
    if (celebrate) {
      chefArmWave.rotation.z = lerp(chefArmWave.rotation.z, -0.72, 0.14)
      chefArmWave.rotation.x = lerp(chefArmWave.rotation.x, -0.18, 0.1)
    } else if (prepReady) {
      chefArmWave.rotation.z = lerp(-0.16, 0.22, prepPose)
      chefArmWave.rotation.x = lerp(-0.18, -0.82, prepPose)
    } else if (atStoveWindow && actionsActive) {
      chefArmWave.rotation.z = lerp(chefArmWave.rotation.z, -0.18, 0.14)
      chefArmWave.rotation.x = lerp(chefArmWave.rotation.x, -0.2, 0.1)
    } else if (t < waveUntil) {
      // 只有用户点击厨师时才抬手；幅度收在身体轮廓附近，不再大幅横摆。
      chefArmWave.rotation.z = lerp(chefArmWave.rotation.z, -0.62 + Math.sin(t * 11) * 0.08, 0.2)
      chefArmWave.rotation.x = lerp(chefArmWave.rotation.x, -0.2, 0.12)
    } else {
      // 待机：左臂自然下垂、微微前弯；选中食材时只做小幅抬手示意。
      const idleZ = -0.16 + Math.sin(t * 0.9) * 0.02
      const idleX = -0.18 + Math.sin(t * 0.66 + 0.7) * 0.018
      const focusZ = chefFocus === 'ingredients' ? -0.32 : -0.1
      const focusX = chefFocus === 'ingredients' ? -0.3 : -0.12
      const targetZ = lerp(idleZ, focusZ, chefGestureWeight)
      const targetX = lerp(idleX, focusX, chefGestureWeight)
      chefArmWave.rotation.z = lerp(chefArmWave.rotation.z, targetZ, 0.13)
      chefArmWave.rotation.x = lerp(chefArmWave.rotation.x, targetX, 0.1)
    }
  }
  if (chefArmSpatula) {
    if (celebrate) {
      chefArmSpatula.rotation.z = lerp(chefArmSpatula.rotation.z, 0.9, 0.16)
      chefArmSpatula.rotation.x = lerp(chefArmSpatula.rotation.x, -0.3, 0.12)
    } else if (prepReady) {
      chefArmSpatula.rotation.z = lerp(0.12, -0.22, prepPose)
      chefArmSpatula.rotation.x = lerp(-0.28, -0.88, prepPose)
    } else if (atStoveWindow) {
      if (actionsActive) {
        chefArmSpatula.rotation.z = lerp(chefArmSpatula.rotation.z, 0.5, 0.14)
        chefArmSpatula.rotation.x = -1.08 + Math.sin(t * 7.2) * 0.34
      } else {
        chefArmSpatula.rotation.z = lerp(chefArmSpatula.rotation.z, 0.16, 0.1)
        chefArmSpatula.rotation.x = lerp(chefArmSpatula.rotation.x, -0.16, 0.12)
      }
    } else if (planning) {
      chefArmSpatula.rotation.z = lerp(chefArmSpatula.rotation.z, 0.52, 0.1)
      chefArmSpatula.rotation.x = lerp(chefArmSpatula.rotation.x, -0.55, 0.1)
    } else {
      // 右手始终握着小锅铲放在腰前；关注灶台/菜谱时只做小幅抬起。
      const idleZ = 0.12 + Math.sin(t * 1.15 + 0.4) * 0.018
      const idleX = -0.28 + Math.sin(t * 0.84) * 0.02
      const focusZ = chefFocus === 'stove' ? 0.34 : chefFocus === 'book' ? 0.28 : idleZ
      const focusX = chefFocus === 'stove' ? -0.45 : chefFocus === 'book' ? -0.4 : idleX
      chefArmSpatula.rotation.z = lerp(
        chefArmSpatula.rotation.z,
        lerp(idleZ, focusZ, chefGestureWeight),
        0.11,
      )
      chefArmSpatula.rotation.x = lerp(
        chefArmSpatula.rotation.x,
        lerp(idleX, focusX, chefGestureWeight),
        0.1,
      )
    }
  }

  // 砧板上的小刀
  if (knifeGroup) {
    const idleChopping = !deploying && !atStoveWindow && Math.sin(t * 0.8) > 0.86
    const chopping = actionsActive || planning || idleChopping
    knifeGroup.position.y = lerp(knifeGroup.position.y, knifeBaseY + (chopping ? Math.abs(Math.sin(t * 6.5)) * 0.1 : 0), 0.3)
    knifeGroup.rotation.z = 0.22 + Math.sin(t * (chopping ? 6.5 : 1.2)) * 0.08
  }
}

function animatePot(t: number) {
  const active = cookActionsActive(t)
  const steamBoost = t >= chefCookActionAt && t < steamBoostUntil
  const boost = Math.max(active ? 1 : 0, steamBoost ? 1 : 0)
  if (fireMaterial) {
    fireMaterial.opacity = 0.08 + boost * (0.55 + Math.sin(t * 12) * 0.16)
  }
  if (fireLight) {
    fireLight.intensity = boost * (12 + Math.sin(t * 10) * 3)
  }
  if (fireRing) {
    fireRing.visible = boost > 0.01
    const scale = 1 + boost * 0.1 * Math.sin(t * 9)
    fireRing.scale.set(scale, scale, 1)
  }
}

function animateSteam(t: number) {
  if (!potGroup) return
  const active = cookActionsActive(t)
  const boost = Math.max(active ? 1 : 0, t >= chefCookActionAt && t < steamBoostUntil ? 1.15 : 0)
  for (const steam of steamers) {
    steam.life += 0.016 * steam.speed * (0.55 + boost * 1.35)
    if (steam.life > 1) steam.life -= 1
    const life = steam.life
    const rise = life * 1.5
    steam.sprite.position.set(
      Math.sin(t * 0.9 + steam.phase) * steam.spread * (0.3 + life),
      0.58 + rise,
      Math.cos(t * 0.7 + steam.phase) * steam.spread * (0.3 + life),
    )
    const scale = steam.baseScale * (0.55 + life * 1.5) * (0.7 + boost * 0.5)
    steam.sprite.scale.set(scale, scale, 1)
    steam.sprite.material.opacity = Math.sin(Math.min(1, life) * Math.PI) * (0.12 + boost * 0.42)
    steam.sprite.visible = boost > 0.05 || active
  }
}

function animateFlyers(t: number) {
  if (!flyers.length) return
  const remaining: Flyer[] = []
  for (const flyer of flyers) {
    const raw = (t - flyer.startedAt) / flyer.duration
    if (raw < 0) {
      remaining.push(flyer)
      continue
    }
    if (raw >= 1) {
      scene.remove(flyer.object)
      // 到达锅边后给一点蒸汽爆点
      steamBoostUntil = Math.max(steamBoostUntil, t + 0.8)
      continue
    }
    const e = raw * raw * (3 - 2 * raw)
    const inverse = 1 - e
    flyer.object.position.set(
      inverse * inverse * flyer.start.x + 2 * inverse * e * flyer.control.x + e * e * flyer.end.x,
      inverse * inverse * flyer.start.y + 2 * inverse * e * flyer.control.y + e * e * flyer.end.y,
      inverse * inverse * flyer.start.z + 2 * inverse * e * flyer.control.z + e * e * flyer.end.z,
    )
    flyer.object.rotation.y += 0.06
    flyer.object.rotation.z = Math.sin(e * Math.PI) * 0.6
    const shrink = 1 - e * 0.35
    flyer.object.scale.set(flyer.baseX * shrink, flyer.baseY * shrink, flyer.baseZ * shrink)
    remaining.push(flyer)
  }
  flyers = remaining
}

function animateRoom(t: number) {
  if (dustPoints) dustPoints.rotation.y = Math.sin(t * 0.06) * 0.06
  if (dustMaterial) dustMaterial.opacity = 0.42 + Math.sin(t * 0.8) * 0.08
  bokehDust.forEach((entry) => {
    entry.sprite.position.y = entry.baseY + Math.sin(t * 0.35 + entry.phase) * entry.amp
    entry.sprite.material.opacity = 0.09 + Math.sin(t * 0.5 + entry.phase) * 0.03
  })
  if (windowLight) windowLight.intensity = (props.theme === 'tech' ? 30 : 38) + Math.sin(t * 1.7) * 2
  if (lampLight) lampLight.intensity = (props.theme === 'tech' ? 22 : 26) + Math.sin(t * 1.1 + 0.5) * 1.5
  if (leftWarmLight) leftWarmLight.intensity = 18 + Math.sin(t * 0.9 + 1.4) * 1.6
  if (cabinetLight) cabinetLight.intensity = (props.theme === 'tech' ? 20 : 14) + Math.sin(t * 2.1) * 1.2
}

/* -------------------------------------------------------------------------- */
/* DOM 标签投影                                                               */
/* -------------------------------------------------------------------------- */
function updateLabelPositions() {
  if (!camera || !hostRef.value || !renderer) return
  const rect = hostRef.value.getBoundingClientRect()
  if (!rect.width || !rect.height) return

  const vector = new THREE.Vector3()
  const placed: LabelRect[] = []
  const drawerWidth = props.drawerOpen ? Math.min(520, rect.width * 0.94) : 0
  const footerInset = props.footerHeight > 0 ? props.footerHeight + 32 : 132
  const bounds = {
    left: 8,
    top: Math.max(8, Number(props.hudHeight || 0) + 10),
    right: Math.max(120, rect.width - 8 - drawerWidth),
    bottom: Math.max(148, rect.height - footerInset),
  }
  const hide = (element: HTMLElement) => {
    element.style.opacity = '0'
    element.style.pointerEvents = 'none'
  }

  // 3D 菜谱书提示：没有方案时提示“点击生成今日食谱”，有方案时提示翻开。
  const bookCallout = bookCalloutRef.value
  if (bookCallout) {
    if (props.bookOpen) {
      hide(bookCallout)
    } else {
      vector
        .set(BOOK_POSITION.x, BOOK_POSITION.y + BOOK_SIZE.height + 0.26, BOOK_POSITION.z + 0.12)
        .project(camera)
      const behind = vector.z > 1
      const offscreen = vector.x < -1.15 || vector.x > 1.15 || vector.y < -1.15 || vector.y > 1.15
      if (behind || offscreen) {
        hide(bookCallout)
      } else {
        const width = bookCallout.offsetWidth || 132
        const height = bookCallout.offsetHeight || 26
        const centerX = (vector.x * 0.5 + 0.5) * rect.width
        const anchorY = (-vector.y * 0.5 + 0.5) * rect.height
        const left = clamp(centerX - width / 2, bounds.left, Math.max(bounds.left, bounds.right - width))
        const top = clamp(anchorY - height - 8, bounds.top, Math.max(bounds.top, bounds.bottom - height))
        bookCallout.style.transform = `translate3d(${left.toFixed(1)}px, ${top.toFixed(1)}px, 0)`
        bookCallout.style.opacity = '1'
        bookCallout.style.pointerEvents = 'auto'
        placed.push({ left, top, width, height })
      }
    }
  }

  // 柜门合上时只显示 3 个汇总标签；打开柜门/选中食材后切换为明细标签。
  const detailsVisible = showItemLabels.value
  const fallbackWidth = detailsVisible ? 88 : 36
  const fallbackHeight = detailsVisible ? 20 : 16
  // 以柜体中心为锚，把标签排成稳定的分列弧线；不再让 9 个标签各自
  // 从柜格投影点向四周乱挤，导致互相遮挡。
  const cabinetScreen = new THREE.Vector3(cabinetBase.x, 1.95, cabinetBase.z + 0.4).project(camera)
  const cabinetCenterX = (cabinetScreen.x * 0.5 + 0.5) * rect.width
  const cabinetCenterY = (-cabinetScreen.y * 0.5 + 0.5) * rect.height
  const selectedId = Number(props.selectedId || 0)

  for (const label of fridgeSummaryLabels.value) {
    const element = summaryLabelRefs.get(label.key)
    if (!element) continue
    if (detailsVisible) {
      hide(element)
      continue
    }
    vector.copy(label.anchor).project(camera)
    const behind = vector.z > 1
    const offscreen = vector.x < -1.12 || vector.x > 1.12 || vector.y < -1.12 || vector.y > 1.12
    if (behind || offscreen) {
      hide(element)
      continue
    }
    const size = summaryLabelSizes.get(label.key) || { width: fallbackWidth, height: fallbackHeight }
    const width = size.width
    const height = size.height
    const centerX = (vector.x * 0.5 + 0.5) * rect.width
    const anchorY = (-vector.y * 0.5 + 0.5) * rect.height
    const baseLeft = centerX - width / 2
    const baseTop = anchorY - height - 7
    const spot = findLabelSpot(baseLeft, baseTop, width, height, placed, bounds)
    placed.push(spot)
    element.style.transform = `translate3d(${spot.left.toFixed(1)}px, ${spot.top.toFixed(1)}px, 0)`
    element.style.opacity = '1'
    element.style.pointerEvents = 'auto'
  }

  // 选中项优先占位，其他标签再避让，保证点击后目标标签不会被挤走。
  const orderedEntries = [...itemEntries].sort((a, b) => {
    const aSelected = Number(a.item.id === selectedId)
    const bSelected = Number(b.item.id === selectedId)
    return bSelected - aSelected
  })

  for (const entry of orderedEntries) {
    const element = labelRefs.get(entry.item.id)
    if (!element) continue
    const isPreview = previewItemIds.value.has(entry.item.id)
    if (!detailsVisible && !isPreview) {
      hide(element)
      continue
    }
    // 用柜格锚点投影，而不是食材模型本身；这样标签不会随着呼吸浮动乱跑。
    vector.copy(entry.anchor).project(camera)
    const behind = vector.z > 1
    const offscreen = vector.x < -1.12 || vector.x > 1.12 || vector.y < -1.12 || vector.y > 1.12
    if (behind || offscreen) {
      hide(element)
      continue
    }

    const size = labelSizes.get(entry.item.id) || { width: fallbackWidth, height: fallbackHeight }
    const width = size.width
    const height = size.height
    let baseLeft = 0
    let baseTop = 0
    if (detailsVisible) {
      // 展开态：3 列 × 3 行，沿柜体正前方形成向左右张开的浅弧。
      // 列距按标签宽度自适应，行距留 12px，9 个标签也不会叠在一起。
      const laneStep = Math.max(74, width + 15)
      const laneCenter = cabinetCenterX + (entry.slotColumn - 1) * laneStep
      const rowStep = height + 12
      const arcDrop = Math.abs(entry.slotColumn - 1) * 6
      baseLeft = laneCenter - width / 2
      baseTop = cabinetCenterY - 64 + entry.slotRow * rowStep + arcDrop
    } else {
      // 收起态：只保留最紧急的 4 项，2×2 靠近柜体，不再铺满冰箱正面。
      const previewIndex = Math.max(
        0,
        visibleItems.value.findIndex((item) => item.id === entry.item.id),
      )
      const laneStep = Math.max(66, width + 12)
      const laneCenter = cabinetCenterX + ((previewIndex % 2) - 0.5) * laneStep
      baseLeft = laneCenter - width / 2
      baseTop = cabinetCenterY - 54 + Math.floor(previewIndex / 2) * (height + 11)
    }

    const spot = findLabelSpot(baseLeft, baseTop, width, height, placed, bounds)
    placed.push(spot)

    element.style.transform = `translate3d(${spot.left.toFixed(1)}px, ${spot.top.toFixed(1)}px, 0)`
    element.style.opacity = '1'
    element.style.pointerEvents = 'auto'
  }

  // 冰箱只有 9 个陈列格；多出来的食材用一条汇总标签说明，保证总数与库存列表一致。
  const overflow = overflowLabelRef.value
  if (overflow) {
    vector.set(cabinetBase.x, 0.74, cabinetBase.z + 0.48).project(camera)
    if (vector.z > 1 || vector.x < -1.12 || vector.x > 1.12 || vector.y < -1.12 || vector.y > 1.12) {
      hide(overflow)
    } else {
      const width = overflowLabelSize.width || 166
      const height = overflowLabelSize.height || 24
      const centerX = (vector.x * 0.5 + 0.5) * rect.width
      const anchorY = (-vector.y * 0.5 + 0.5) * rect.height
      const spot = findLabelSpot(centerX - width / 2, anchorY - height - 7, width, height, placed, bounds)
      placed.push(spot)
      overflow.style.transform = `translate3d(${spot.left.toFixed(1)}px, ${spot.top.toFixed(1)}px, 0)`
      overflow.style.opacity = '1'
      overflow.style.pointerEvents = 'auto'
    }
  }
}

/* -------------------------------------------------------------------------- */
/* 生命周期                                                                   */
/* -------------------------------------------------------------------------- */
let disposed = false

onMounted(async () => {
  await nextTick()
  try {
    buildScene()
  } catch (error) {
    console.error('[PantryKitchenScene3D] init failed', error)
    stopLoop()
    emit('error')
  }
})

onBeforeUnmount(() => {
  disposed = true
  stopLoop()
  resizeObserver?.disconnect()
  visibilityObserver?.disconnect()
  cleanupListeners.forEach((fn) => fn())
  cleanupListeners = []
  controls?.dispose?.()
  flyers.forEach((flyer) => scene?.remove(flyer.object))
  flyers = []
  if (scene) {
    scene.traverse((object: any) => {
      if (object.userData?.__beamTexture && !sharedTextures.has(object.userData.__beamTexture)) {
        object.userData.__beamTexture.dispose?.()
      }
    })
    disposeSubtree(scene)
  }
  sharedTextures.forEach((texture) => texture.dispose?.())
  sharedTextures.clear()
  composer?.dispose?.()
  renderer?.dispose?.()
  try {
    renderer?.forceContextLoss?.()
  } catch {
    /* ignore */
  }
  if (renderer?.domElement?.parentNode) {
    renderer.domElement.parentNode.removeChild(renderer.domElement)
  }
  renderer = null
  scene = null
  camera = null
  controls = null
  composer = null
  bokehPass = null
  itemEntries = []
  interactive = []
  itemInteractive = []
  steamers = []
  bokehDust = []
  doorPivots = null
  drawerGroups = []
  bookRoot = null
  bookCoverPivot = null
  bookRightPage = null
  bookLeftPage = null
  bookLeafPivot = null
  bookLeafMesh = null
  bookLeftTexture = null
  bookRightTexture = null
  labelRefs.clear()
})

watch(
  () => props.items.map((item) => `${item.id}:${item.quantity}:${item.unit}:${item.status}:${item.name}`).join('|'),
  () => {
    if (scene) syncItems()
  },
)

watch(
  () => props.selectedId,
  (id) => {
    applySelection()
    const nextId = Number(id || 0)
    if (nextId > 0 && nextId !== lastSelectedForChef) {
      lastSelectedForChef = nextId
      focusChefOn('ingredients', 3)
    } else if (!nextId) {
      lastSelectedForChef = null
    }
    nextTick(() => {
      measureLabelSizes()
      updateLabelPositions()
    })
  },
)

watch(showItemLabels, async () => {
  await nextTick()
  measureLabelSizes()
  updateLabelPositions()
})

watch(
  () => props.cabinetOpen,
  async (open) => {
    /* 柜门开合在逐帧动画中平滑过渡；标签尺寸需等 DOM 状态更新后重新测量。 */
    if (open) focusChefOn('ingredients', 3.2)
    await nextTick()
    measureLabelSizes()
    updateLabelPositions()
  },
)

watch(
  () => props.drawerOpen,
  (open) => {
    if (!camera) return
    // 抽屉开合时调整视野与取景中心，让冰箱标签、厨师和灶台同时留在左侧可见区域。
    syncDrawerView()
    controls?.update()
    lastInteraction = elapsed
    updateLabelPositions()
  },
  { flush: 'post' },
)

watch(
  () => props.cooking,
  () => {
    if (!camera) return
    // 烹饪步骤抽屉比右侧功能抽屉更宽，开合时同样把灶台和厨师让到可见区域。
    syncDrawerView()
    controls?.update()
    lastInteraction = elapsed
    updateLabelPositions()
  },
  { flush: 'post' },
)

watch(
  () =>
    [
      props.bookPage,
      props.bookPageTitle,
      props.bookPageSubtitle,
      props.bookPageCount,
      (props.bookPageLines || []).join('|'),
    ].join('\u0001'),
  () => {
    if (bookRoot) updateRecipeBookTextures()
  },
)

watch(
  () => props.bookPage,
  (next) => {
    const nextPage = Number(next || 0)
    if (!bookRoot) {
      bookLastPage = nextPage
      return
    }
    if (nextPage !== bookLastPage) {
      if (props.bookOpen) triggerBookPageTurn(nextPage > bookLastPage ? 1 : -1)
      bookLastPage = nextPage
    }
  },
)

watch(
  () => props.bookOpen,
  (open) => {
    if (open) focusChefOn('book', 2.8)
    if (open && bookRoot) updateRecipeBookTextures()
    if (!open && bookLeafPivot) {
      bookLeafPivot.visible = false
      bookLeafPivot.rotation.y = 0
    }
    syncDrawerView()
    lastInteraction = elapsed
    updateLabelPositions()
  },
)

watch(
  () => props.theme,
  (theme) => applyTheme(theme),
)

watch(
  () => props.immersive,
  async (immersive) => {
    if (bokehPass?.uniforms?.aperture) {
      bokehPass.uniforms.aperture.value = immersive ? 0.00055 : 0.00032
    }
    lastInteraction = elapsed
    await nextTick()
    measureLabelSizes()
    updateLabelPositions()
  },
)

watch(
  () => props.planning,
  (planning) => {
    if (planning) lastInteraction = elapsed
  },
)

watch(
  () => props.cookTick,
  (tick) => {
    if (!tick || tick === lastCookTick) return
    lastCookTick = tick
    nextTick(() => {
      if (scene) startCookSequence()
    })
  },
)

watch(
  () => props.celebrateTick,
  (tick) => {
    if (!tick || tick === lastCelebrateTick) return
    lastCelebrateTick = tick
    triggerCelebrate()
  },
)

function resetView() {
  if (!camera || !controls) return
  userInteracting = false
  lastInteraction = elapsed
  controls.target.set(CAMERA_TARGET.x, CAMERA_TARGET.y, CAMERA_TARGET.z)
  camera.position.copy(CAMERA_POSITION)
  currentDrawerDolly = drawerDollyTarget()
  const resetDirection = camera.position.clone().sub(controls.target)
  if (resetDirection.lengthSq() > 0.0001) {
    camera.position.addScaledVector(resetDirection.normalize(), currentDrawerDolly)
  }
  camera.fov = drawerFov()
  camera.updateProjectionMatrix()
  currentDrawerShift = viewShift()
  camera.position.x += currentDrawerShift
  controls.target.x += currentDrawerShift
  camera.lookAt(
    CAMERA_TARGET.x + currentDrawerShift,
    CAMERA_TARGET.y,
    CAMERA_TARGET.z,
  )
  controls.update()
  clampCameraInsideRoom()
  updateLabelPositions()
}

defineExpose({
  triggerWave,
  startCookSequence,
  resetView,
})

</script>

<template>
  <div ref="hostRef" class="k3d-host">
    <div class="k3d-label-layer" :class="{ 'is-immersive': immersive }">
      <button
        v-for="label in fridgeSummaryLabels"
        :key="label.key"
        :ref="(el) => setSummaryLabelRef(label.key, el)"
        type="button"
        class="k3d-summary-label"
        :class="`is-${label.tone}`"
        :title="label.text"
        @click.stop="emit('toggleCabinet')"
      >
        <span class="k3d-label-dot" aria-hidden="true"></span>
        <span>{{ label.text }}</span>
      </button>

      <button
        v-for="entry in visibleItems"
        v-show="showItemLabels || previewItemIds.has(entry.id)"
        :key="entry.id"
        :ref="(el) => setLabelRef(entry.id, el)"
        type="button"
        class="k3d-item-label"
        :class="[
          toneOf(entry),
          showItemLabels ? 'is-expanded' : previewItemIds.has(entry.id) ? 'is-preview' : 'is-compact',
          { 'is-selected': Number(selectedId) === entry.id },
        ]"
        :aria-label="`${entry.name} ${entry.quantity}${entry.unit}`"
        :title="`${entry.name} ${entry.quantity}${entry.unit}`"
        @click.stop="handleItemLabelClick(entry)"
      >
        <span class="k3d-label-dot" aria-hidden="true"></span>
        <span class="k3d-label-name">{{ entry.name }}</span>
        <span class="k3d-label-qty">{{ entry.quantity }}{{ entry.unit }}</span>
      </button>

      <button
        v-if="overflowText"
        ref="overflowLabelRef"
        type="button"
        class="k3d-overflow-label"
        :class="{ 'is-cta': !cabinetOpen }"
        :title="cabinetOpen ? '收起冰箱食材标签' : `展开全部 ${items.length} 项食材标签`"
        @click.stop="emit('toggleCabinet')"
      >
        {{ overflowText }}
      </button>

      <button
        v-if="!bookOpen"
        ref="bookCalloutRef"
        type="button"
        class="k3d-book-callout"
        :class="{ 'is-empty': !bookHasPlan }"
        @click.stop="emit('toggleBook')"
      >
        <span class="k3d-book-callout-icon" aria-hidden="true">📖</span>
        <span>{{ bookHasPlan ? '点击翻开 3D 菜谱' : '点击翻开菜谱，去食谱规划' }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.k3d-host {
  position: absolute;
  inset: 0;
  overflow: hidden;
  background: #071a22;
}

.k3d-host :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
  touch-action: none;
}

.k3d-label-layer {
  position: absolute;
  inset: 0;
  z-index: 2;
  pointer-events: none;
  overflow: hidden;
}

.k3d-item-label,
.k3d-summary-label,
.k3d-book-callout,
.k3d-overflow-label {
  position: absolute;
  top: 0;
  left: 0;
  display: inline-flex;
  align-items: center;
  border: 1px solid rgba(255, 255, 255, 0.78);
  border-radius: 999px;
  color: #3d5b4b;
  font-family: inherit;
  line-height: 1.3;
  white-space: nowrap;
  box-shadow: 0 6px 16px rgba(4, 22, 24, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(12px) saturate(1.08);
  cursor: pointer;
  pointer-events: auto;
  transition: border-color 0.18s ease, background-color 0.18s ease, box-shadow 0.18s ease;
  will-change: transform;
}

.k3d-item-label {
  gap: 5px;
  max-width: 112px;
  padding: 3px 8px;
  border-color: rgba(138, 231, 197, 0.62);
  background: linear-gradient(145deg, rgba(253, 255, 248, 0.95), rgba(226, 248, 238, 0.92));
  font-size: 10.5px;
}

/* 默认预览标签比柜门内的明细略轻，但保持可读的名称+数量。 */
.k3d-item-label.is-preview {
  padding: 3px 8px;
  font-size: 10px;
}

/* 点击食材后，选中标签成为唯一的高亮展开项；其余标签只做背景陈列。 */
.k3d-item-label.is-selected {
  z-index: 3;
  border-color: rgba(255, 255, 255, 0.98);
  background: linear-gradient(145deg, #fffdf1, #bdf3da);
  color: #153e2e;
  box-shadow:
    0 0 0 3px rgba(124, 232, 190, 0.24),
    0 10px 25px rgba(4, 22, 24, 0.36),
    inset 0 1px 0 #fff;
}

.k3d-item-label.is-selected .k3d-label-name {
  max-width: 92px;
  font-size: 11px;
}

.k3d-item-label.is-selected .k3d-label-qty {
  color: #1f5a43;
  font-size: 10.5px;
  font-weight: 800;
}

/* 食材状态色：临期琥珀、过期珊瑚红、正常薄荷绿。 */
.k3d-item-label.expiring {
  border-color: rgba(255, 193, 96, 0.82);
  background: linear-gradient(145deg, rgba(255, 252, 239, 0.96), rgba(255, 229, 184, 0.94));
  color: #704619;
}

.k3d-item-label.expired {
  border-color: rgba(255, 130, 114, 0.86);
  background: linear-gradient(145deg, rgba(255, 250, 245, 0.96), rgba(255, 214, 203, 0.95));
  color: #7d332a;
}

.k3d-item-label.fresh {
  border-color: rgba(130, 229, 193, 0.68);
  color: #2b5d49;
}

.k3d-item-label:hover,
.k3d-summary-label:hover,
.k3d-book-callout:hover {
  border-color: rgba(255, 255, 255, 0.98);
  background: linear-gradient(145deg, #fffdf5, #e2f7ea);
  box-shadow: 0 9px 22px rgba(4, 22, 24, 0.34), inset 0 1px 0 #fff;
}

/* 平时显示“食材名 + 数量”的短标签，点开柜门后再放大展开。 */
.k3d-item-label.is-compact {
  gap: 4px;
  max-width: 112px;
  padding: 2px 7px;
  border-color: rgba(255, 255, 255, 0.58);
  background: rgba(255, 250, 240, 0.84);
  font-size: 9px;
}

.k3d-overflow-label {
  max-width: 248px;
  padding: 5px 10px;
  overflow: hidden;
  color: #6b5a3d;
  font-size: 10px;
  font-weight: 650;
  text-overflow: ellipsis;
  cursor: pointer;
  pointer-events: auto;
  background: linear-gradient(145deg, rgba(255, 249, 231, 0.94), rgba(246, 233, 204, 0.9));
}

.k3d-overflow-label.is-cta {
  border-color: rgba(255, 214, 151, 0.94);
  color: #6b4a1f;
  background: linear-gradient(145deg, rgba(255, 246, 220, 0.98), rgba(255, 222, 169, 0.96));
  box-shadow: 0 7px 18px rgba(4, 22, 24, 0.3), 0 0 0 3px rgba(255, 190, 94, 0.12);
}

.k3d-summary-label {
  gap: 6px;
  padding: 5px 10px;
  border-color: rgba(255, 255, 255, 0.86);
  background: linear-gradient(145deg, rgba(255, 252, 243, 0.96), rgba(231, 249, 239, 0.94));
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.01em;
}

.k3d-summary-label.is-expiring {
  background: linear-gradient(145deg, rgba(255, 250, 232, 0.97), rgba(255, 231, 187, 0.94));
  color: #8b5d2e;
}

.k3d-summary-label.is-expired {
  background: linear-gradient(145deg, rgba(255, 246, 237, 0.97), rgba(255, 216, 204, 0.94));
  color: #914b40;
}

.k3d-book-callout {
  gap: 6px;
  padding: 6px 12px;
  border-color: rgba(255, 255, 255, 0.9);
  background: linear-gradient(145deg, rgba(255, 251, 238, 0.97), rgba(214, 247, 229, 0.95));
  color: #2d5a46;
  font-size: 11.5px;
  font-weight: 700;
  box-shadow: 0 9px 22px rgba(4, 22, 24, 0.34), 0 0 0 3px rgba(255, 196, 122, 0.14);
}

.k3d-book-callout.is-empty {
  background: linear-gradient(145deg, rgba(255, 250, 232, 0.97), rgba(255, 226, 191, 0.95));
  color: #7a5228;
}

.k3d-book-callout-icon {
  font-size: 13px;
  line-height: 1;
}

.k3d-item-label.is-compact .k3d-label-name {
  display: inline;
  max-width: 48px;
  font-size: 9px;
}

.k3d-item-label.is-compact .k3d-label-dot {
  width: 5px;
  height: 5px;
}

.k3d-item-label.is-compact .k3d-label-qty {
  font-size: 8.5px;
}

.k3d-label-layer.is-immersive .k3d-item-label {
  max-width: 132px;
  gap: 6px;
  padding: 4px 9px;
  font-size: 12px;
}

.k3d-label-layer.is-immersive .k3d-item-label.is-compact {
  gap: 4px;
  max-width: 124px;
  padding: 2px 7px;
  font-size: 9px;
}

.k3d-label-layer.is-immersive .k3d-item-label.is-compact .k3d-label-name {
  max-width: 54px;
}

.k3d-label-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #6fe3c2;
  box-shadow: 0 0 8px rgba(111, 227, 194, 0.9);
}

.k3d-item-label.expiring .k3d-label-dot {
  background: #ffb347;
  box-shadow: 0 0 8px rgba(255, 179, 71, 0.95);
}

.k3d-item-label.expired .k3d-label-dot {
  background: #ff6f61;
  box-shadow: 0 0 8px rgba(255, 111, 97, 0.95);
}

.k3d-summary-label.is-expiring .k3d-label-dot {
  background: #e89a37;
  box-shadow: 0 0 8px rgba(232, 154, 55, 0.72);
}

.k3d-summary-label.is-expired .k3d-label-dot {
  background: #dd6b5d;
  box-shadow: 0 0 8px rgba(221, 107, 93, 0.72);
}

.k3d-label-name {
  min-width: 0;
  max-width: 66px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 700;
}

.k3d-label-qty {
  flex: 0 0 auto;
  color: #8a7352;
  font-size: 9px;
}

.k3d-label-layer.is-immersive .k3d-label-qty {
  font-size: 10.5px;
}

.k3d-label-layer.is-immersive .k3d-label-name {
  max-width: 78px;
}

/* C 端暖杏主题：只给 3D 场景上的 2D 标签换暖色，Three.js 场景灯光不动 */
.k3d-item-label,
.k3d-summary-label,
.k3d-book-callout,
.k3d-overflow-label {
  border-color: rgba(255, 205, 176, 0.72);
  color: #5c3a28;
  box-shadow: 0 6px 16px rgba(43, 24, 14, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.82);
}

.k3d-item-label {
  background: linear-gradient(145deg, rgba(255, 253, 248, 0.96), rgba(255, 235, 221, 0.94));
}

.k3d-item-label.fresh {
  border-color: rgba(255, 184, 145, 0.68);
  color: #5c3a28;
}

.k3d-item-label.is-selected {
  border-color: rgba(255, 255, 255, 0.98);
  background: linear-gradient(145deg, #fffdf7, #ffd9c1);
  color: #3e2116;
  box-shadow:
    0 0 0 3px rgba(255, 145, 94, 0.24),
    0 10px 25px rgba(43, 24, 14, 0.36),
    inset 0 1px 0 #fff;
}

.k3d-item-label.is-selected .k3d-label-qty {
  color: #a93618;
}

.k3d-item-label:hover,
.k3d-summary-label:hover,
.k3d-book-callout:hover {
  border-color: rgba(255, 255, 255, 0.98);
  background: linear-gradient(145deg, #fffdf8, #ffe3d1);
  box-shadow: 0 9px 22px rgba(43, 24, 14, 0.34), inset 0 1px 0 #fff;
}

.k3d-item-label.is-compact {
  border-color: rgba(255, 255, 255, 0.66);
  background: rgba(255, 249, 243, 0.88);
}

.k3d-summary-label {
  background: linear-gradient(145deg, rgba(255, 252, 247, 0.96), rgba(255, 235, 221, 0.94));
}

.k3d-book-callout {
  border-color: rgba(255, 205, 176, 0.86);
  background: linear-gradient(145deg, rgba(255, 252, 246, 0.98), rgba(255, 224, 204, 0.95));
  color: #6b3a24;
  box-shadow: 0 9px 22px rgba(43, 24, 14, 0.34), 0 0 0 3px rgba(255, 168, 114, 0.14);
}

.k3d-book-callout.is-empty {
  background: linear-gradient(145deg, rgba(255, 250, 240, 0.98), rgba(255, 220, 190, 0.96));
  color: #7a3f22;
}

.k3d-label-dot {
  background: #22c55e;
}

.k3d-item-label.expiring .k3d-label-dot,
.k3d-summary-label.is-expiring .k3d-label-dot {
  background: #f59e0b;
}

.k3d-item-label.expired .k3d-label-dot,
.k3d-summary-label.is-expired .k3d-label-dot {
  background: #ef4444;
}

.k3d-label-qty {
  color: #9a6a4e;
}
</style>
