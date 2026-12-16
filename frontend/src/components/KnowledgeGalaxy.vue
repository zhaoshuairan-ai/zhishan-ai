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

const props = withDefaults(defineProps<{ items: GalaxyItem[]; query?: string }>(), {
  query: '',
})

const emit = defineEmits<{
  (event: 'open', item: GalaxyItem): void
  (event: 'ask', item: GalaxyItem): void
}>()

const CATEGORY_META: Record<string, { label: string; short: string; color: number; summary: string }> = {
  dish: {
    label: '常见菜品',
    short: '菜品',
    color: 0x2de2b5,
    summary: '常见菜品营养与做法参考，按常见份量估算热量与三大营养素。',
  },
  ingredient: {
    label: '常见配料',
    short: '配料',
    color: 0x38bdf8,
    summary: '配料的作用、使用场景与标签识别提示，帮助理解配料表。',
  },
  additive: {
    label: '食品添加剂',
    short: '添加剂',
    color: 0xff8e82,
    summary: '对照 GB 2760 说明添加剂功能、使用范围与消费提示。',
  },
  nutrition: {
    label: '营养术语',
    short: '营养',
    color: 0xffc857,
    summary: '解释 NRV、能量单位、钠、糖、反式脂肪等营养标签术语。',
  },
  label_rule: {
    label: '标签与核查规则',
    short: '标签规则',
    color: 0x9fd6ff,
    summary: '预包装食品标签、配料标示和营养标签的辅助核查规则。',
  },
  safety: {
    label: '食品安全常识',
    short: '食安科普',
    color: 0x8bdfc7,
    summary: '日常食品安全、储存、加热与高风险食品的科普通识。',
  },
}

const SOURCES = [
  { id: 'gb2760', label: 'GB 2760', full: 'GB 2760 食品添加剂使用标准', category: 'additive' },
  { id: 'gb28050', label: 'GB 28050', full: 'GB 28050 预包装食品营养标签通则', category: 'nutrition' },
  { id: 'food-table', label: '食物成分表', full: '《中国食物成分表》', category: 'dish' },
  { id: 'who', label: 'WHO', full: '世界卫生组织食安与营养资料', category: 'safety' },
]

interface GalaxyNode {
  type: NodeType
  key: string
  label: string
  fullLabel: string
  color: number
  group: any
  mesh: any
  labelObject: any
  item?: GalaxyItem
  parentKey?: string
}

interface FlowLink {
  from: any
  to: any
  curve: any
  line: any
  flow: any
  fromKey: string
  toKey: string
  baseOpacity: number
}

const shell = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const focusLabel = ref('')
const hover = ref<GalaxyNode | null>(null)
const selectedType = ref<'category' | 'entry' | 'source' | null>(null)
const selectedKey = ref<string | null>(null)
const webgl = ref(true)
const flowCount = ref(0)

const queryActive = computed(() => Boolean(props.query.trim()))
const normalizedQuery = computed(() => props.query.trim().toLowerCase())

const selectedItem = computed(() =>
  selectedType.value === 'entry'
    ? props.items.find((item) => item.key === selectedKey.value) || null
    : null,
)
const selectedCategory = computed(() =>
  selectedType.value === 'category' ? selectedKey.value : null,
)
const categoryButtons = computed(() =>
  (Object.keys(CATEGORY_META) as string[]).map((key) => ({
    key,
    label: CATEGORY_META[key].label,
    color: CATEGORY_META[key].color,
  })),
)

const selectedSource = computed(() =>
  selectedType.value === 'source'
    ? SOURCES.find((source) => source.id === selectedKey.value) || null
    : null,
)
const categoryEntries = computed(() => {
  const category = selectedCategory.value
  if (!category) return []
  return props.items.filter((item) => item.category === category).slice(0, 12)
})
const categoryInfo = computed(() =>
  selectedCategory.value ? CATEGORY_META[selectedCategory.value] || null : null,
)
const selectedCategoryMeta = computed(() =>
  selectedItem.value ? CATEGORY_META[selectedItem.value.category] || null : null,
)
const selectedTrace = computed(() => {
  const item = selectedItem.value
  if (!item) return []
  return [
    { label: '权威来源', text: item.sourceName || SOURCES.find((s) => s.category === item.category)?.full || '平台知识库' },
    { label: '知识条目', text: item.title },
    { label: '配料 / 风险', text: item.category === 'additive' ? 'GB 2760 使用范围与限量核查' : item.summary || item.categoryLabel },
    { label: '健康画像', text: '结合个人慢病、目标与过敏原约束' },
    { label: 'AI 解读', text: aiBreakdown(item) },
  ]
})

function itemMatches(item: GalaxyItem) {
  if (!normalizedQuery.value) return true
  const text = `${item.title} ${item.categoryLabel} ${item.summary || ''} ${item.sourceName || ''}`.toLowerCase()
  return text.includes(normalizedQuery.value)
}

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

let renderer: any = null
let labelRenderer: any = null
let scene: any = null
let galaxyRoot: any = null
let camera: any = null
let controls: any = null
let raf = 0
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let visible = true
let interactive: any[] = []
const nodes: GalaxyNode[] = []
const nodeByKey = new Map<string, GalaxyNode>()
const links: FlowLink[] = []
let selectedNode: GalaxyNode | null = null
let hoveredNode: GalaxyNode | null = null
let cameraGoalActive = false
const homeCamera = new THREE.Vector3(0, 3.15, 9.6)
const homeTarget = new THREE.Vector3(0, 0, 0)
const cameraGoal = homeCamera.clone()
const targetGoal = homeTarget.clone()
const clockStart = typeof performance !== 'undefined' ? performance.now() : 0

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function categoryPosition(index: number, total: number) {
  const angle = -Math.PI / 2 + (index / total) * Math.PI * 2
  return new THREE.Vector3(Math.cos(angle) * 2.15, (index % 2 === 0 ? 0.45 : -0.32), Math.sin(angle) * 2.15)
}

function makeLabel(text: string, className: string, visible = true) {
  const el = document.createElement('div')
  el.className = `kg-label ${className}`
  el.textContent = text
  el.title = text
  if (!visible) el.style.display = 'none'
  const object = new CSS2DObject(el)
  object.visible = visible
  return object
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
      ? new THREE.SphereGeometry(size, 32, 24)
      : type === 'category'
        ? new THREE.OctahedronGeometry(size, 1)
        : type === 'source'
          ? new THREE.DodecahedronGeometry(size, 0)
          : new THREE.OctahedronGeometry(size, 0)
  const material = new THREE.MeshBasicMaterial({
    color,
    transparent: true,
    opacity: type === 'entry' ? 0.72 : 0.91,
    wireframe: type === 'core',
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  const mesh = new THREE.Mesh(geometry, material)
  mesh.userData.nodeKey = key
  mesh.userData.nodeType = type
  group.add(mesh)

  const haloGeometry = new THREE.BufferGeometry()
  haloGeometry.setAttribute(
    'position',
    new THREE.Float32BufferAttribute(
      Array.from({ length: type === 'entry' ? 26 : 42 }, (_, i) => {
        const angle = (i / (type === 'entry' ? 26 : 42)) * Math.PI * 2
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
      size: type === 'entry' ? 0.035 : 0.045,
      transparent: true,
      opacity: 0.5,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  group.add(halo)

  const labelObject = makeLabel(
    label,
    `kg-label--${type}`,
    type === 'source' || type === 'core',
  )
  labelObject.position.set(0, size * 2.2 + 0.22, 0)
  group.add(labelObject)

  const node: GalaxyNode = { type, key, label, fullLabel, color, group, mesh, labelObject, item, parentKey }
  nodes.push(node)
  nodeByKey.set(key, node)
  mesh.userData.node = node
  if (type !== 'core') interactive.push(mesh)
  galaxyRoot.add(group)
  return node
}

function makeLink(from: any, to: any, fromKey: string, toKey: string, color: number) {
  const mid = from.clone().add(to).multiplyScalar(0.5)
  mid.y += 0.38
  const curve = new THREE.QuadraticBezierCurve3(from.clone(), mid, to.clone())
  const geometry = new THREE.BufferGeometry().setFromPoints(curve.getPoints(26))
  const line = new THREE.Line(
    geometry,
    new THREE.LineDashedMaterial({
      color,
      transparent: true,
      opacity: 0.28,
      dashSize: 0.12,
      gapSize: 0.1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  line.computeLineDistances()
  galaxyRoot.add(line)

  const flowGeometry = new THREE.BufferGeometry()
  flowGeometry.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0], 3))
  const flow = new THREE.Points(
    flowGeometry,
    new THREE.PointsMaterial({
      color,
      size: 0.06,
      transparent: true,
      opacity: 0.78,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  galaxyRoot.add(flow)
  const link: FlowLink = {
    from: from.clone(),
    to: to.clone(),
    curve,
    line,
    flow,
    fromKey,
    toKey,
    baseOpacity: 0.28,
  }
  links.push(link)
  return link
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(0x06181a, 0.028)
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100)
  camera.position.copy(homeCamera)
  camera.lookAt(homeTarget)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  labelRenderer = new CSS2DRenderer()
  labelRenderer.domElement.style.position = 'absolute'
  labelRenderer.domElement.style.inset = '0'
  labelRenderer.domElement.style.pointerEvents = 'none'
  labelRenderer.domElement.style.zIndex = '2'
  host.value.appendChild(labelRenderer.domElement)

  scene.add(new THREE.AmbientLight(0xb8fff0, 1.5))
  const light = new THREE.PointLight(0x38bdf8, 2.5, 20)
  light.position.set(-4, 3, 4)
  scene.add(light)

  galaxyRoot = new THREE.Group()
  scene.add(galaxyRoot)

  // 中心智膳智库核心
  createNode('core', 'core', '智膳智库', '智膳智库 · 知识星系核心', new THREE.Vector3(0, 0, 0), 0x2de2b5, 0.58)

  // 六类知识轨道
  const categoryKeys = Object.keys(CATEGORY_META)
  const categoryNodes: GalaxyNode[] = []
  categoryKeys.forEach((key, index) => {
    const meta = CATEGORY_META[key]
    const pos = categoryPosition(index, categoryKeys.length)
    const node = createNode('category', key, meta.label, meta.label, pos, meta.color, 0.3)
    categoryNodes.push(node)
    makeLink(new THREE.Vector3(0, 0, 0), pos, 'core', key, 0x317f96)
  })
  makeLink(new THREE.Vector3(0, 0, 0), categoryNodes[0].group.position, 'core', 'dish', 0x317f96)

  // 外层权威来源节点
  SOURCES.forEach((source, index) => {
    const angle = -Math.PI / 2 + (index / SOURCES.length) * Math.PI * 2
    const pos = new THREE.Vector3(Math.cos(angle) * 5.0, index % 2 === 0 ? 1.3 : -1.25, Math.sin(angle) * 5.0)
    createNode('source', source.id, source.label, source.full, pos, 0x38bdf8, 0.23)
    makeLink(new THREE.Vector3(0, 0, 0), pos, 'core', source.id, 0x286f8d)
  })

  // 外层关键条目：限制 60 个，按分类均衡取样
  const grouped = new Map<string, GalaxyItem[]>()
  categoryKeys.forEach((key) => grouped.set(key, []))
  props.items.forEach((item) => {
    if (!grouped.has(item.category)) grouped.set(item.category, [])
    grouped.get(item.category)!.push(item)
  })
  let entryCount = 0
  categoryKeys.forEach((key, categoryIndex) => {
    const meta = CATEGORY_META[key]
    const parent = nodeByKey.get(key)
    if (!parent) return
    const entries = (grouped.get(key) || []).slice(0, 10)
    entries.forEach((item, index) => {
      if (entryCount >= 60) return
      const angle = (categoryIndex / categoryKeys.length) * Math.PI * 2
      const spread = entries.length > 1 ? (index / (entries.length - 1) - 0.5) * 1.2 : 0
      const pos = new THREE.Vector3(
        Math.cos(angle + spread) * (3.55 + (index % 2) * 0.28),
        (categoryIndex % 2 === 0 ? 0.45 : -0.32) + Math.sin(index * 1.6 + categoryIndex) * 0.52,
        Math.sin(angle + spread) * (3.55 + (index % 2) * 0.28),
      )
      const node = createNode('entry', item.key, item.title, `${item.title} · ${item.categoryLabel}`, pos, meta.color, 0.115, item, key)
      makeLink(parent.group.position, pos, key, item.key, meta.color)
      entryCount += 1
      void node
    })
  })
  flowCount.value = links.length

  // 轨道细环
  ;[2.15, 3.55, 5.0].forEach((radius, index) => {
    const points: number[] = []
    for (let i = 0; i < 120; i += 1) {
      const angle = (i / 120) * Math.PI * 2
      points.push(Math.cos(angle) * radius, index === 1 ? 0.42 : index === 2 ? 0.8 : -0.1, Math.sin(angle) * radius)
    }
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
    galaxyRoot.add(
      new THREE.LineLoop(
        geometry,
        new THREE.LineBasicMaterial({
          color: index === 1 ? 0x1d6c82 : 0x1a4d5a,
          transparent: true,
          opacity: index === 1 ? 0.32 : 0.26,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      ),
    )
  })

  // 以全部节点包围盒中心作为模型原点，确保整个知识星系真正居中
  const bounds = new THREE.Box3()
  nodes.forEach((node) => bounds.expandByPoint(node.group.position))
  const boundsCenter = bounds.getCenter(new THREE.Vector3())
  galaxyRoot.position.sub(boundsCenter)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.07
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.52
  controls.minDistance = 4.2
  controls.maxDistance = 16
  controls.target.copy(homeTarget)
  controls.update()

  const resize = () => {
    if (!host.value || !renderer || !camera || !labelRenderer) return
    const width = Math.max(300, host.value.clientWidth)
    const height = Math.max(420, host.value.clientHeight)
    renderer.setSize(width, height, false)
    labelRenderer.setSize(width, height)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  resize()
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)

  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  const pointerDown = { x: 0, y: 0 }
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
  }
  const onPointerMove = (event: PointerEvent) => {
    const hit = pick(event)
    const node = (hit?.object?.userData?.node as GalaxyNode | undefined) || null
    hoveredNode = node
    hover.value = node
    refreshStyles()
  }
  const onClick = (event: MouseEvent) => {
    if (Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y) > 6) return
    const hit = pick(event)
    const node = hit?.object?.userData?.node as GalaxyNode | undefined
    if (node) selectNode(node)
    else resetPanorama()
  }
  const onPointerLeave = () => {
    hoveredNode = null
    hover.value = null
    refreshStyles()
  }
  renderer.domElement.addEventListener('pointerdown', onPointerDown)
  renderer.domElement.addEventListener('pointermove', onPointerMove)
  renderer.domElement.addEventListener('click', onClick)
  renderer.domElement.addEventListener('pointerleave', onPointerLeave)
  cleanupListeners.push(() => {
    renderer?.domElement?.removeEventListener('pointerdown', onPointerDown)
    renderer?.domElement?.removeEventListener('pointermove', onPointerMove)
    renderer?.domElement?.removeEventListener('click', onClick)
    renderer?.domElement?.removeEventListener('pointerleave', onPointerLeave)
  })

  refreshStyles()
  visibilityObserver = new IntersectionObserver(
    (entries) => {
      visible = entries.some((entry) => entry.isIntersecting)
    },
    { threshold: 0.04 },
  )
  visibilityObserver.observe(shell.value || host.value)

  const animate = () => {
    raf = requestAnimationFrame(animate)
    if (!visible || !renderer || !scene || !camera) return
    const now = performance.now()
    const t = (now - clockStart) / 1000
    if (cameraGoalActive) {
      camera.position.lerp(cameraGoal, 0.065)
      controls.target.lerp(targetGoal, 0.065)
      if (camera.position.distanceTo(cameraGoal) < 0.025 && controls.target.distanceTo(targetGoal) < 0.025) {
        cameraGoalActive = false
      }
    }
    if (!selectedNode && !cameraGoalActive && controls) {
      controls.target.x += (0 - controls.target.x) * 0.08
      controls.target.y += (0 - controls.target.y) * 0.08
      controls.target.z += (0 - controls.target.z) * 0.08
    }
    controls.update()
    links.forEach((link, index) => {
      const progress = (t * 0.11 + index * 0.13) % 1
      const point = link.curve.getPoint(progress)
      link.flow.position.copy(point)
    })
    const pulse = 1 + Math.sin(t * 1.8) * 0.05
    const coreNode = nodeByKey.get('core')
    if (coreNode) coreNode.group.scale.setScalar(pulse)
    renderer.render(scene, camera)
    labelRenderer?.render(scene, camera)
  }
  animate()
}

let cleanupListeners: Array<() => void> = []

function nodeIsSelected(node: GalaxyNode) {
  return selectedType.value === node.type && selectedKey.value === node.key
}

function queryRelevant(node: GalaxyNode) {
  if (!queryActive.value) return true
  if (node.type === 'category') return node.key === selectedCategory.value || props.items.some((item) => item.category === node.key && itemMatches(item))
  if (node.type === 'entry') return Boolean(node.item && itemMatches(node.item))
  if (node.type === 'source') {
    const source = SOURCES.find((item) => item.id === node.key)
    return Boolean(source && `${source.full} ${source.label}`.toLowerCase().includes(normalizedQuery.value))
  }
  return true
}

function refreshStyles() {
  const hasSelection = selectedType.value !== null
  const selected = selectedNode
  const queryActiveNow = queryActive.value
  nodes.forEach((node) => {
    const selectedThis = selected ? selected === node : false
    const hoveredThis = hoveredNode === node
    const relevant = queryRelevant(node)
    const connected = selected
      ? node === selected ||
        (selected.type === 'category' && node.type === 'entry' && node.parentKey === selected.key) ||
        (selected.type === 'entry' && (node.key === selected.parentKey || node.type === 'category')) ||
        (selected.type === 'source' && node.type === 'core')
      : true
    let opacity = node.type === 'entry' ? 0.68 : 0.9
    if (hasSelection) opacity = connected ? 1 : 0.11
    if (queryActiveNow) opacity = relevant ? 1 : 0.1
    if (hoveredThis || selectedThis) opacity = 1
    const material = node.mesh.material as any
    material.opacity = opacity
    const base = node.type === 'entry' ? 0.115 : node.type === 'category' ? 0.3 : node.type === 'source' ? 0.23 : 0.58
    node.group.scale.setScalar(hoveredThis || selectedThis ? 1.55 : 1)
    if (node.labelObject) {
      const el = node.labelObject.element as HTMLDivElement
      const show =
        node.type === 'source' ||
        node.type === 'core' ||
        hoveredThis ||
        selectedThis
      node.labelObject.visible = show
      el.style.display = show ? '' : 'none'
      el.classList.toggle('is-active', hoveredThis || selectedThis)
    }
    void base
  })
  links.forEach((link) => {
    const connected =
      !hasSelection ||
      (selected &&
        ((selected.type === 'category' && (link.fromKey === selected.key || link.toKey === selected.key)) ||
          (selected.type === 'entry' && (link.fromKey === selected.key || link.toKey === selected.key || link.toKey === selected.parentKey)) ||
          (selected.type === 'source' && (link.fromKey === selected.key || link.toKey === 'core'))))
    const relevant = !queryActiveNow || props.items.some((item) => item.key === link.toKey && itemMatches(item))
    const opacity = connected && relevant ? 0.72 : 0.12
    ;(link.line.material as any).opacity = opacity
    ;(link.flow.material as any).opacity = opacity * 0.9
    link.flow.visible = opacity > 0.2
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

  const worldPos = node.group.getWorldPosition(new THREE.Vector3())
  targetGoal.copy(worldPos)
  const direction = worldPos.clone().normalize()
  cameraGoal.copy(worldPos).add(new THREE.Vector3(0, 1.2, 4.5).add(direction.multiplyScalar(0.25)))
  controls.autoRotate = false
  cameraGoalActive = true
}

function resetPanorama() {
  selectedNode = null
  selectedType.value = null
  selectedKey.value = null
  focusLabel.value = ''
  hoveredNode = null
  hover.value = null
  cameraGoal.copy(homeCamera)
  targetGoal.copy(homeTarget)
  // 立即把观察中心拉回智膳智库核心，避免从条目聚焦退出后画面偏心
  controls.target.set(0, 0, 0)
  controls.autoRotate = true
  cameraGoalActive = true
  refreshStyles()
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

watch(
  () => props.query,
  () => {
    if (queryActive.value) resetPanorama()
    refreshStyles()
  },
)

onMounted(async () => {
  if (!supportsWebGL()) {
    webgl.value = false
    return
  }
  await nextTick()
  if (!host.value) return
  buildScene()
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  cleanupListeners.forEach((fn) => fn())
  cleanupListeners = []
  resizeObserver?.disconnect()
  visibilityObserver?.disconnect()
  controls?.dispose?.()
  if (scene) {
    scene.traverse((object: any) => {
      object.geometry?.dispose?.()
      if (Array.isArray(object.material)) object.material.forEach((item: any) => item.dispose?.())
      else object.material?.dispose?.()
    })
  }
  renderer?.dispose?.()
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
})
</script>

<template>
  <KnowledgeGalaxy2D
    v-if="!webgl"
    :items="items"
    :query="query"
    @open="emit('open', $event)"
    @ask="emit('ask', $event)"
  />

  <div v-else ref="shell" class="kg-shell">
    <div class="kg-head">
      <div>
        <span class="kg-kicker">ZHI SHAN · KNOWLEDGE GALAXY</span>
        <h3>3D 智膳知识星系</h3>
      </div>
      <div class="kg-head-meta">
        <span>{{ flowCount }} 条知识链</span>
        <button type="button" class="kg-reset-btn" @click="resetPanorama">
          {{ selectedType ? '返回全景' : '居中全景' }}
        </button>
      </div>
    </div>

    <div class="kg-stage">
      <div ref="host" class="kg-canvas" />
      <div class="kg-hud kg-hud--tl">HOLO GALAXY / 3D TRACE</div>
      <div class="kg-hud kg-hud--tr">AUTO ORBIT · DRAG · SCROLL</div>
      <div class="kg-hud kg-hud--bl">CORE · 06 BRANCHES · {{ items.length }} NODES</div>
      <div class="kg-hud kg-hud--br">{{ queryActive ? `SEARCH: ${query.trim()}` : 'PANORAMA' }}</div>

      <div v-if="hover" class="kg-tip">
        <strong>{{ hover.fullLabel }}</strong>
        <span>{{ hover.type === 'category' ? '点击展开该分类' : hover.type === 'entry' ? '点击查看 3D 溯源链' : '权威来源节点' }}</span>
      </div>

      <aside v-if="selectedType" class="kg-panel">
        <header class="kg-panel-head">
          <div>
            <span class="kg-panel-kicker">{{ selectedType === 'category' ? 'CATEGORY' : selectedType === 'source' ? 'SOURCE' : 'KNOWLEDGE TRACE' }}</span>
            <h4 v-if="selectedItem">{{ selectedItem.title }}</h4>
            <h4 v-else-if="categoryInfo">{{ categoryInfo.label }}</h4>
            <h4 v-else-if="selectedSource">{{ selectedSource.full }}</h4>
          </div>
          <button type="button" class="kg-panel-close" @click="resetPanorama">×</button>
        </header>

        <template v-if="selectedCategory">
          <p class="kg-panel-desc">{{ categoryInfo?.summary }}</p>
          <div class="kg-panel-count">{{ categoryEntries.length }} 个已加载条目</div>
          <div class="kg-panel-list">
            <button
              v-for="item in categoryEntries"
              :key="item.key"
              type="button"
              class="kg-panel-item"
              @click="selectEntryFromPanel(item)"
            >
              <span>{{ item.title }}</span>
              <small>{{ item.sourceName || item.categoryLabel }}</small>
            </button>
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
            <span>来源定位</span>
            <p>权威标准与食物成分依据，用于解释知识条目、配料风险与营养数据。</p>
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
        @click="selectCategoryKey(item.key)"
      >
        <i :style="{ background: `#${item.color.toString(16).padStart(6, '0')}` }" />
        {{ item.label }}
      </button>
    </div>

    <div class="kg-foot">
      <span>中心：智膳智库</span>
      <span>内圈：六大分类</span>
      <span>外圈：关键条目</span>
      <span>最外层：权威来源</span>
    </div>
  </div>
</template>

<style scoped>
.kg-shell {
  position: relative;
  overflow: hidden;
  padding: 16px;
  border-radius: 22px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background:
    radial-gradient(circle at 78% 14%, rgba(56, 189, 248, 0.14), transparent 32%),
    radial-gradient(circle at 16% 84%, rgba(45, 226, 181, 0.10), transparent 30%),
    linear-gradient(155deg, #06181a 0%, #082428 52%, #0b2b33 100%);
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

.kg-reset-btn {
  padding: 5px 9px;
  border-radius: 999px;
  border: 1px solid rgba(45, 226, 181, 0.28);
  background: rgba(8, 38, 40, 0.7);
  color: #2de2b5;
  font-size: 9.5px;
  cursor: pointer;
}

.kg-stage {
  position: relative;
  overflow: hidden;
  margin-top: 10px;
  border-radius: 18px;
  border: 1px solid rgba(56, 189, 248, 0.16);
  background:
    radial-gradient(circle at 50% 46%, rgba(38, 169, 157, 0.18), transparent 48%),
    linear-gradient(180deg, rgba(3, 17, 19, 0.22), rgba(4, 24, 27, 0.58));
}

.kg-canvas {
  width: 100%;
  height: 560px;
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

.kg-hud--tl { left: 13px; top: 11px; }
.kg-hud--tr { right: 13px; top: 11px; color: #66c7e8; }
.kg-hud--bl { left: 13px; bottom: 11px; }
.kg-hud--br { right: 13px; bottom: 11px; color: #ffc857; }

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

/* 3D CSS2D 标签 */
:deep(.kg-label) {
  padding: 3px 7px;
  border-radius: 7px;
  border: 1px solid rgba(45, 226, 181, 0.18);
  background: rgba(3, 26, 29, 0.8);
  color: #aeeade;
  font-size: 10px;
  line-height: 1.25;
  white-space: nowrap;
  pointer-events: none;
  text-shadow: 0 0 8px rgba(45, 226, 181, 0.25);
}

:deep(.kg-label--category) {
  border-color: rgba(56, 189, 248, 0.3);
  color: #c9f4ff;
  font-size: 10.5px;
  font-weight: 750;
}

:deep(.kg-label--core) {
  border-color: rgba(45, 226, 181, 0.48);
  background: rgba(5, 42, 38, 0.9);
  color: #77ffe0;
  font-size: 12px;
  font-weight: 800;
}

:deep(.kg-label--source) {
  border-color: rgba(56, 189, 248, 0.25);
  color: #81c9e8;
}

:deep(.kg-label--entry) {
  border-color: rgba(255, 200, 87, 0.3);
  color: #ffe1a0;
  font-size: 10px;
}

:deep(.kg-label.is-active) {
  background: rgba(9, 52, 53, 0.96);
  border-color: rgba(45, 226, 181, 0.65);
  color: #ffffff;
  box-shadow: 0 0 18px rgba(45, 226, 181, 0.25);
}

.kg-panel {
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
  border: 1px solid rgba(45, 226, 181, 0.24);
  background: rgba(4, 27, 29, 0.92);
  box-shadow: 0 14px 34px rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(16px);
}

.kg-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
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
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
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
  overflow: hidden;
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg-panel-item small {
  flex: 0 0 auto;
  color: #73a99e;
  font-size: 8.5px;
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
  background: rgba(45, 226, 181, 0.1);
  color: #7fe8d1;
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
  border: 1px solid rgba(56, 189, 248, 0.16);
  background: rgba(7, 34, 38, 0.7);
}

.kg-ai-box span {
  color: #67d7c1;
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
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border-radius: 999px;
  border: 1px solid rgba(45, 226, 181, 0.16);
  background: rgba(8, 38, 40, 0.62);
  color: #a6d8cc;
  font-size: 9.5px;
  cursor: pointer;
}

.kg-category-btn i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.kg-category-btn:hover,
.kg-category-btn.is-active {
  border-color: rgba(45, 226, 181, 0.45);
  color: #effffb;
  background: rgba(12, 55, 56, 0.8);
}

@media (max-width: 767px) {
  .kg-canvas {
    height: 420px;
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
