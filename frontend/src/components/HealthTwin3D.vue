<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import HealthTwin2D from '@/components/HealthTwin2D.vue'

type RegionKey = 'cardiovascular' | 'metabolic' | 'joints' | 'stomach' | 'immune'
type RegionInfo = { key: RegionKey; label: string; icon: string; advice: string; color: string }

const props = withDefaults(
  defineProps<{
    conditions?: string[]
    goals?: string[]
    allergies?: string[]
    scanTick?: number
  }>(),
  {
    conditions: () => [],
    goals: () => [],
    allergies: () => [],
    scanTick: 0,
  },
)

const emit = defineEmits<{
  (event: 'select', payload: { key: RegionKey; label: string; advice: string }): void
}>()

const REGIONS: Record<RegionKey, RegionInfo> = {
  cardiovascular: {
    key: 'cardiovascular',
    label: '心血管',
    icon: '♥',
    advice: '高血压 / 高血脂：少盐少脂，优先清蒸、炖煮和凉拌；减少腌制品、油炸食品与肥肉。',
    color: '#ed867e',
  },
  metabolic: {
    key: 'metabolic',
    label: '代谢核心',
    icon: '◉',
    advice: '糖尿病 / 控糖：控制添加糖与精制主食，增加全谷物、豆类和绿叶蔬菜，规律进餐。',
    color: '#e4bc65',
  },
  joints: {
    key: 'joints',
    label: '关节粒子',
    icon: '✦',
    advice: '痛风 / 高尿酸：低嘌呤、少浓汤，减少海鲜、动物内脏和酒精，保证日常饮水。',
    color: '#86b9e9',
  },
  stomach: {
    key: 'stomach',
    label: '胃部区域',
    icon: '◌',
    advice: '胃炎 / 胃病：温和易消化，少食多餐，避免过辣、过冷、浓茶咖啡和空腹刺激。',
    color: '#a799df',
  },
  immune: {
    key: 'immune',
    label: '免疫护盾',
    icon: '⬡',
    advice: '过敏原拦截：命中花生、海鲜、虾等过敏原时先核对完整配料表，避免交叉污染。',
    color: '#e9837a',
  },
}

const allergyLabels: Record<string, string> = {
  peanut: '花生',
  peanuts: '花生',
  seafood: '海鲜',
  fish: '鱼',
  shrimp: '虾',
  crab: '蟹',
  shellfish: '贝类',
  milk: '牛奶',
  dairy: '乳制品',
  egg: '鸡蛋',
  eggs: '鸡蛋',
  soy: '大豆',
  gluten: '麸质',
}

const shell = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const webgl = ref(true)
const fullscreen = ref(false)
const hover = ref<RegionInfo | null>(null)
const selectedKey = ref<RegionKey>('cardiovascular')
let scanVisible = false
let scanUntil = 0

const regionList = computed(() =>
  (Object.keys(REGIONS) as RegionKey[]).map((key) => REGIONS[key]),
)

const active = computed(() => ({
  cardiovascular: props.conditions.some((item) => ['hypertension', 'hyperlipidemia', '高血脂', '高血压'].includes(item)),
  metabolic:
    props.conditions.some((item) => ['diabetes', '糖尿病', '控糖'].includes(item)) ||
    props.goals.includes('low_sugar'),
  joints: props.conditions.some((item) => ['gout', '痛风', '高尿酸'].includes(item)),
  stomach: props.conditions.some((item) => ['gastritis', '胃炎', '胃病'].includes(item)),
  immune: props.allergies.length > 0,
}))

const allergyNames = computed(() =>
  props.allergies.map((item) => allergyLabels[item] || item),
)

const riskLabels = computed(() => {
  const labels: string[] = []
  if (active.value.cardiovascular) labels.push('心血管 · 少盐少脂')
  if (active.value.metabolic) labels.push('代谢 · 控糖高纤维')
  if (active.value.joints) labels.push('关节 · 低嘌呤少浓汤')
  if (active.value.stomach) labels.push('胃部 · 温和易消化')
  if (active.value.immune) labels.push(`免疫 · ${allergyNames.value.join('/')}`)
  return labels
})

const ratios = computed(() => {
  const goals = props.goals
  if (goals.includes('high_protein')) return { carbs: 30, protein: 40, fat: 15, veggie: 15 }
  if (goals.includes('low_sugar')) return { carbs: 25, protein: 30, fat: 20, veggie: 25 }
  if (goals.includes('weight_loss')) return { carbs: 28, protein: 34, fat: 18, veggie: 20 }
  return { carbs: 42, protein: 24, fat: 14, veggie: 20 }
})

const ringStyle = computed(() => {
  const r = ratios.value
  const a = r.carbs
  const b = a + r.protein
  const c = b + r.fat
  return {
    background: `conic-gradient(#edc878 0 ${a}%, #5fc69b ${a}% ${b}%, #ed9a91 ${b}% ${c}%, #8dd9b7 ${c}% 100%)`,
  }
})

const selectedInfo = computed(() => REGIONS[selectedKey.value])

const selectedRiskText = computed(() => {
  if (selectedKey.value === 'immune') {
    return allergyNames.value.length ? `已拦截：${allergyNames.value.join(' / ')}` : '当前未添加过敏原'
  }
  const map: Record<Exclude<RegionKey, 'immune'>, string> = {
    cardiovascular: active.value.cardiovascular ? '高血压 / 高血脂 · 少盐少脂' : '心血管状态稳定',
    metabolic: active.value.metabolic ? '糖尿病 / 控糖 · 控糖高纤维' : '代谢状态稳定',
    joints: active.value.joints ? '痛风 / 高尿酸 · 低嘌呤少浓汤' : '关节状态稳定',
    stomach: active.value.stomach ? '胃炎 / 胃病 · 温和易消化' : '胃部状态稳定',
  }
  return map[selectedKey.value as Exclude<RegionKey, 'immune'>]
})

let renderer: any = null
let scene: any = null
let camera: any = null
let controls: any = null
let raf = 0
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let visible = true
let bodyGroup: any = null
let scanBand: any = null
let regionMeshes: Record<RegionKey, any[]> = {
  cardiovascular: [],
  metabolic: [],
  joints: [],
  stomach: [],
  immune: [],
}
let interactive: any[] = []
let cleanupListeners: Array<() => void> = []
let clockStart = 0

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function ellipsePoints(rx: number, rz: number, count: number, y = 0) {
  const result: number[] = []
  for (let i = 0; i < count; i += 1) {
    const angle = (i / count) * Math.PI * 2
    result.push(Math.cos(angle) * rx, y, Math.sin(angle) * rz)
  }
  return result
}

function pushSegment(target: number[], a: [number, number, number], b: [number, number, number]) {
  target.push(...a, ...b)
}

function buildHumanCloud() {
  const pointPositions: number[] = []
  const linePositions: number[] = []

  const addRing = (
    y: number,
    rx: number,
    rz: number,
    segments: number,
    meridians = false,
  ) => {
    const ring: Array<[number, number, number]> = []
    for (let i = 0; i < segments; i += 1) {
      const angle = (i / segments) * Math.PI * 2
      const point: [number, number, number] = [
        Math.cos(angle) * rx,
        y,
        Math.sin(angle) * rz,
      ]
      ring.push(point)
      pointPositions.push(...point)
      if (i > 0) pushSegment(linePositions, ring[i - 1], point)
    }
    pushSegment(linePositions, ring[segments - 1], ring[0])
    if (meridians) {
      const previous: Array<[number, number, number]> = []
      // 由调用者在相邻环之间重建经线，避免闭包状态过多。
      previous.length = 0
      void previous
    }
    return ring
  }

  const bodyProfile = (y: number) => {
    if (y >= 1.64) {
      const t = Math.min(1, (y - 1.88) / 0.27)
      const r = Math.sqrt(Math.max(0, 1 - t * t))
      return { rx: Math.max(0.02, 0.27 * r), rz: Math.max(0.02, 0.24 * r) }
    }
    if (y >= 1.44) return { rx: 0.13, rz: 0.12 }
    const levels = [
      { y: -0.25, rx: 0.34, rz: 0.24 },
      { y: 0.15, rx: 0.44, rz: 0.28 },
      { y: 0.65, rx: 0.38, rz: 0.25 },
      { y: 1.06, rx: 0.47, rz: 0.28 },
      { y: 1.3, rx: 0.44, rz: 0.25 },
      { y: 1.44, rx: 0.16, rz: 0.14 },
    ]
    for (let i = 0; i < levels.length - 1; i += 1) {
      if (y >= levels[i].y && y <= levels[i + 1].y) {
        const t = (y - levels[i].y) / (levels[i + 1].y - levels[i].y)
        return {
          rx: levels[i].rx + (levels[i + 1].rx - levels[i].rx) * t,
          rz: levels[i].rz + (levels[i + 1].rz - levels[i].rz) * t,
        }
      }
    }
    return { rx: 0.16, rz: 0.14 }
  }

  const bodyRings = 30
  const radial = 30
  const ringStore: Array<Array<[number, number, number]>> = []
  for (let i = 0; i <= bodyRings; i += 1) {
    const y = -0.25 + (i / bodyRings) * 1.69
    const { rx, rz } = bodyProfile(y)
    const ring: Array<[number, number, number]> = []
    for (let j = 0; j < radial; j += 1) {
      const angle = (j / radial) * Math.PI * 2
      const point: [number, number, number] = [Math.cos(angle) * rx, y, Math.sin(angle) * rz]
      ring.push(point)
      pointPositions.push(...point)
      if (j > 0) pushSegment(linePositions, ring[j - 1], point)
    }
    pushSegment(linePositions, ring[radial - 1], ring[0])
    ringStore.push(ring)
    if (i > 0) {
      for (let j = 0; j < radial; j += 4) {
        pushSegment(linePositions, ringStore[i - 1][j], ring[j])
      }
    }
  }

  const pushTube = (
    curvePoints: Array<[number, number, number]>,
    startRadius: number,
    endRadius: number,
    ringCount: number,
    radialCount: number,
  ) => {
    const curve = new THREE.CatmullRomCurve3(curvePoints.map((p) => new THREE.Vector3(...p)))
    const rings: Array<Array<[number, number, number]>> = []
    for (let i = 0; i <= ringCount; i += 1) {
      const t = i / ringCount
      const center = curve.getPoint(t)
      const radius = startRadius + (endRadius - startRadius) * t
      const ring: Array<[number, number, number]> = []
      for (let j = 0; j < radialCount; j += 1) {
        const angle = (j / radialCount) * Math.PI * 2
        const point: [number, number, number] = [
          center.x + Math.cos(angle) * radius,
          center.y,
          center.z + Math.sin(angle) * radius,
        ]
        ring.push(point)
        pointPositions.push(...point)
        if (j > 0) pushSegment(linePositions, ring[j - 1], point)
      }
      pushSegment(linePositions, ring[radialCount - 1], ring[0])
      rings.push(ring)
      if (i > 0) {
        for (let j = 0; j < radialCount; j += 3) {
          pushSegment(linePositions, rings[i - 1][j], ring[j])
        }
      }
    }
  }

  // 手臂与腿部使用连续曲线管状点云，保持人体轮廓而非几何体拼接。
  pushTube(
    [
      [-0.43, 1.24, 0],
      [-0.65, 0.82, 0],
      [-0.76, 0.28, 0],
      [-0.78, -0.18, 0],
    ],
    0.115,
    0.075,
    14,
    14,
  )
  pushTube(
    [
      [0.43, 1.24, 0],
      [0.65, 0.82, 0],
      [0.76, 0.28, 0],
      [0.78, -0.18, 0],
    ],
    0.115,
    0.075,
    14,
    14,
  )
  pushTube(
    [
      [-0.21, -0.22, 0],
      [-0.23, -0.68, 0],
      [-0.24, -1.18, 0],
      [-0.24, -1.58, 0],
    ],
    0.16,
    0.105,
    16,
    14,
  )
  pushTube(
    [
      [0.21, -0.22, 0],
      [0.23, -0.68, 0],
      [0.24, -1.18, 0],
      [0.24, -1.58, 0],
    ],
    0.16,
    0.105,
    16,
    14,
  )

  // 中轴脊柱与肋弓线，增强医学线框感
  const spine: Array<[number, number, number]> = [
    [0, -0.25, 0],
    [0, 0.35, 0],
    [0, 0.95, 0],
    [0, 1.42, 0],
  ]
  for (let i = 1; i < spine.length; i += 1) pushSegment(linePositions, spine[i - 1], spine[i])
  for (let y = 0.72; y <= 1.16; y += 0.11) {
    const width = 0.35 - Math.abs(y - 0.94) * 0.3
    pushSegment(linePositions, [-width, y, 0.12], [0, y - 0.06, 0.28])
    pushSegment(linePositions, [0, y - 0.06, 0.28], [width, y, 0.12])
  }

  const pointsGeometry = new THREE.BufferGeometry()
  pointsGeometry.setAttribute('position', new THREE.Float32BufferAttribute(pointPositions, 3))
  const pointsMaterial = new THREE.PointsMaterial({
    color: 0x74d5b4,
    size: 0.024,
    transparent: true,
    opacity: 0.54,
    depthWrite: false,
    blending: THREE.NormalBlending,
  })
  const points = new THREE.Points(pointsGeometry, pointsMaterial)
  bodyGroup.add(points)

  const linesGeometry = new THREE.BufferGeometry()
  linesGeometry.setAttribute('position', new THREE.Float32BufferAttribute(linePositions, 3))
  const linesMaterial = new THREE.LineBasicMaterial({
    color: 0x62cfac,
    transparent: true,
    opacity: 0.29,
    depthWrite: false,
  })
  bodyGroup.add(new THREE.LineSegments(linesGeometry, linesMaterial))
}

function ellipsoidCloud(
  center: [number, number, number],
  rx: number,
  ry: number,
  rz: number,
  count: number,
) {
  const positions: number[] = []
  for (let i = 0; i < count; i += 1) {
    const phi = Math.acos(1 - (2 * (i + 0.5)) / count)
    const theta = Math.PI * (1 + Math.sqrt(5)) * i
    const jitter = 1 + Math.sin(i * 1.7) * 0.06
    positions.push(
      center[0] + Math.sin(phi) * Math.cos(theta) * rx * jitter,
      center[1] + Math.cos(phi) * ry * jitter,
      center[2] + Math.sin(phi) * Math.sin(theta) * rz * jitter,
    )
  }
  return positions
}

function makeCluster(
  positions: number[],
  color: number,
  size: number,
  region: RegionKey,
) {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  const material = new THREE.PointsMaterial({
    color,
    size,
    transparent: true,
    opacity: 0.45,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  const cloud = new THREE.Points(geometry, material)
  cloud.userData.region = region
  cloud.userData.baseSize = size
  return cloud
}

function buildRegions() {
  const heartPositions = [
    ...ellipsoidCloud([-0.18, 1.02, 0.16], 0.17, 0.18, 0.13, 90),
    ...ellipsoidCloud([0.18, 1.02, 0.16], 0.17, 0.18, 0.13, 90),
  ]
  const metabolicPositions = ellipsoidCloud([0, 0.36, 0.16], 0.26, 0.22, 0.16, 140)
  const stomachPositions = ellipsoidCloud([0.23, 0.56, 0.16], 0.17, 0.18, 0.14, 90)
  const jointPositions = [
    ...ellipsoidCloud([-0.64, 0.82, 0.1], 0.075, 0.075, 0.06, 26),
    ...ellipsoidCloud([0.64, 0.82, 0.1], 0.075, 0.075, 0.06, 26),
    ...ellipsoidCloud([-0.24, -1.2, 0.1], 0.075, 0.075, 0.06, 26),
    ...ellipsoidCloud([0.24, -1.2, 0.1], 0.075, 0.075, 0.06, 26),
  ]
  const immunePositions = [
    ...ellipsePoints(0.98, 0.55, 160, 0.28),
    ...ellipsePoints(0.94, 0.52, 160, 1.2),
  ]

  const clusters: Array<[RegionKey, number[], number, number]> = [
    ['cardiovascular', heartPositions, 0xed867e, 0.072],
    ['metabolic', metabolicPositions, 0xe4bc65, 0.066],
    ['stomach', stomachPositions, 0xa799df, 0.07],
    ['joints', jointPositions, 0x86b9e9, 0.082],
    ['immune', immunePositions, 0xe9837a, 0.07],
  ]

  clusters.forEach(([key, positions, color, size]) => {
    const cloud = makeCluster(positions, color, size, key)
    regionMeshes[key] = [cloud]
    interactive.push(cloud)
    bodyGroup.add(cloud)
  })
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100)
  camera.position.set(0, 1.8, 8.8)
  camera.lookAt(0, 0.15, 0)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  scene.add(new THREE.AmbientLight(0xe4fff5, 1.5))
  const key = new THREE.DirectionalLight(0xffffff, 1.2)
  key.position.set(4, 6, 6)
  scene.add(key)
  const mint = new THREE.PointLight(0x5de0b5, 2.2, 18)
  mint.position.set(-4, 2, -2)
  scene.add(mint)

  bodyGroup = new THREE.Group()
  bodyGroup.position.set(0, 0.05, 0)
  scene.add(bodyGroup)

  buildHumanCloud()
  buildRegions()

  // 上下扫描光带
  const scanGeometry = new THREE.BufferGeometry()
  const scanPoints = ellipsePoints(1.12, 0.63, 120, 0)
  scanGeometry.setAttribute('position', new THREE.Float32BufferAttribute(scanPoints, 3))
  scanBand = new THREE.LineLoop(
    scanGeometry,
    new THREE.LineBasicMaterial({
      color: 0x49dfb0,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    }),
  )
  scanBand.position.y = -1.7
  scanBand.visible = false
  bodyGroup.add(scanBand)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.06
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.55
  controls.minPolarAngle = 0.6
  controls.maxPolarAngle = 1.48
  controls.minDistance = 5.2
  controls.maxDistance = 14
  controls.target.set(0, 0.05, 0)
  controls.update()

  const resize = () => {
    if (!host.value || !renderer || !camera) return
    const width = Math.max(240, host.value.clientWidth)
    const height = Math.max(300, host.value.clientHeight)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  resize()
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)

  const raycaster = new THREE.Raycaster()
  raycaster.params.Points.threshold = 0.16
  const pointer = new THREE.Vector2()
  const pick = (event: MouseEvent | PointerEvent) => {
    if (!renderer || !camera) return null
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    raycaster.setFromCamera(pointer, camera)
    return raycaster.intersectObjects(interactive.filter((mesh) => mesh.visible), false)[0] || null
  }
  const onMove = (event: PointerEvent) => {
    const hit = pick(event)
    const key = hit?.object?.userData?.region as RegionKey | undefined
    hover.value = key ? REGIONS[key] : null
  }
  const onClick = (event: MouseEvent) => {
    const hit = pick(event)
    const key = hit?.object?.userData?.region as RegionKey | undefined
    if (key) selectRegion(key)
  }
  const onLeave = () => {
    hover.value = null
  }
  renderer.domElement.addEventListener('pointermove', onMove)
  renderer.domElement.addEventListener('click', onClick)
  renderer.domElement.addEventListener('pointerleave', onLeave)
  cleanupListeners.push(() => {
    renderer?.domElement?.removeEventListener('pointermove', onMove)
    renderer?.domElement?.removeEventListener('click', onClick)
    renderer?.domElement?.removeEventListener('pointerleave', onLeave)
  })

  applyRegionState()
  clockStart = performance.now()

  visibilityObserver = new IntersectionObserver(
    (entries) => {
      visible = entries.some((entry) => entry.isIntersecting)
    },
    { threshold: 0.05 },
  )
  visibilityObserver.observe(shell.value || host.value)

  const animate = () => {
    raf = requestAnimationFrame(animate)
    if (!visible || !renderer || !scene || !camera) return
    const now = performance.now()
    const t = (now - clockStart) / 1000
    controls?.update()

    // 呼吸浮动，而不是整块几何体弹跳
    bodyGroup.position.y = 0.05 + Math.sin(t * 0.9) * 0.035
    bodyGroup.scale.setScalar(1 + Math.sin(t * 0.9) * 0.008)

    ;(Object.keys(regionMeshes) as RegionKey[]).forEach((key, index) => {
      const on = active.value[key]
      regionMeshes[key].forEach((mesh) => {
        if (key === 'immune') {
          mesh.visible = on
          if (mesh.material) mesh.material.opacity = on ? 0.65 + Math.sin(t * 2.5) * 0.12 : 0
          return
        }
        const size = Number(mesh.userData.baseSize || 0.07)
        if (mesh.material) {
          mesh.material.size = on ? size * (1.12 + Math.sin(t * 3.1 + index) * 0.12) : size * 0.72
          mesh.material.opacity = on ? 1 : 0.42
        }
      })
    })

    if (scanVisible) {
      scanBand.visible = true
      const progress = Math.min(1, Math.max(0, 1 - (scanUntil - now) / 2600))
      scanBand.position.y = -1.7 + progress * 3.9
      scanBand.material.opacity = 0.72 * Math.sin(Math.PI * progress)
      if (now >= scanUntil) {
        scanVisible = false
        scanBand.visible = false
      }
    } else if (scanBand) {
      scanBand.visible = false
    }

    renderer.render(scene, camera)
  }
  animate()
}

function applyRegionState() {
  ;(Object.keys(regionMeshes) as RegionKey[]).forEach((key) => {
    const on = active.value[key]
    regionMeshes[key].forEach((mesh) => {
      if (key === 'immune') {
        mesh.visible = on
        if (mesh.material) mesh.material.opacity = on ? 0.65 : 0
        return
      }
      const size = Number(mesh.userData.baseSize || 0.07)
      if (mesh.material) {
        mesh.material.opacity = on ? 1 : 0.42
        mesh.material.size = on ? size * 1.12 : size * 0.72
      }
    })
  })
}

function selectRegion(key: RegionKey) {
  selectedKey.value = key
  hover.value = null
  emit('select', {
    key,
    label: REGIONS[key].label,
    advice: REGIONS[key].advice,
  })
}

function selectFrom2D(payload: { key: RegionKey; label: string; advice: string }) {
  selectedKey.value = payload.key
  emit('select', payload)
}

function playScan() {
  if (!webgl.value) return
  scanVisible = true
  scanUntil = performance.now() + 2600
  if (scanBand) scanBand.visible = true
}

async function toggleFullscreen() {
  if (!shell.value) return
  try {
    if (!document.fullscreenElement) await shell.value.requestFullscreen?.()
    else await document.exitFullscreen?.()
  } catch {
    /* 浏览器拒绝全屏时保持普通模式 */
  }
}

function onFullscreenChange() {
  fullscreen.value = document.fullscreenElement === shell.value
}

watch(
  () => [props.conditions.join(','), props.goals.join(','), props.allergies.join(',')],
  () => {
    applyRegionState()
  },
)

watch(
  () => props.scanTick,
  () => {
    playScan()
  },
)

onMounted(async () => {
  if (!supportsWebGL()) {
    webgl.value = false
    return
  }
  await nextTick()
  buildScene()
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  cleanupListeners.forEach((fn) => fn())
  cleanupListeners = []
  resizeObserver?.disconnect()
  visibilityObserver?.disconnect()
  controls?.dispose?.()
  if (scene) {
    scene.traverse((object: any) => {
      object.geometry?.dispose?.()
      const material = object.material
      if (Array.isArray(material)) material.forEach((item) => item.dispose?.())
      else material?.dispose?.()
    })
  }
  renderer?.dispose?.()
  if (renderer?.domElement?.parentNode) {
    renderer.domElement.parentNode.removeChild(renderer.domElement)
  }
  renderer = null
  scene = null
  camera = null
  controls = null
  bodyGroup = null
  scanBand = null
  regionMeshes = { cardiovascular: [], metabolic: [], joints: [], stomach: [], immune: [] }
  interactive = []
})
</script>

<template>
  <HealthTwin2D
    v-if="!webgl"
    :conditions="conditions"
    :goals="goals"
    :allergies="allergies"
    @select="selectFrom2D"
  />

  <div v-else ref="shell" class="health-twin-3d" :class="{ 'is-fullscreen': fullscreen }">
    <div class="twin3d-head">
      <div>
        <span class="twin3d-kicker">HEALTH TWIN · LIGHT HOLOGRAM</span>
        <h3>3D 健康孪生</h3>
      </div>
      <div class="twin3d-head-actions">
        <span class="twin3d-chip">拖拽旋转 · 自动旋转</span>
        <button type="button" class="twin3d-full-btn" @click="toggleFullscreen">
          {{ fullscreen ? '退出全屏' : '全屏' }}
        </button>
      </div>
    </div>

    <div ref="host" class="twin3d-canvas" />

    <div v-if="hover" class="twin3d-hover">
      <strong>{{ hover.icon }} {{ hover.label }}</strong>
      <span>{{ hover.advice }}</span>
    </div>

    <div class="twin3d-regions">
      <button
        v-for="item in regionList"
        :key="item.key"
        type="button"
        class="twin3d-region"
        :class="{ active: active[item.key], selected: selectedKey === item.key }"
        @click="selectRegion(item.key)"
      >
        <i :style="{ background: item.color }" />
        {{ item.icon }} {{ item.label }}
      </button>
    </div>

    <div v-if="riskLabels.length" class="twin3d-risk-labels">
      <span v-for="label in riskLabels" :key="label">{{ label }}</span>
    </div>

    <div class="twin3d-advice">
      <strong>{{ selectedInfo.icon }} {{ selectedInfo.label }}</strong>
      <span>{{ selectedRiskText }}</span>
      <p>{{ selectedInfo.advice }}</p>
    </div>

    <div class="twin3d-ring-wrap">
      <div class="twin3d-ring">
        <div class="twin3d-ring-face" :style="ringStyle">
          <div class="twin3d-ring-center">
            <span>膳食代谢餐盘</span>
            <strong>{{ ratios.carbs }}%</strong>
            <small>碳水优先</small>
          </div>
        </div>
      </div>
      <div class="twin3d-ring-legend">
        <span><i style="background:#edc878" />碳水 {{ ratios.carbs }}%</span>
        <span><i style="background:#5fc69b" />蛋白 {{ ratios.protein }}%</span>
        <span><i style="background:#ed9a91" />脂肪 {{ ratios.fat }}%</span>
        <span><i style="background:#8dd9b7" />蔬果 {{ ratios.veggie }}%</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.health-twin-3d {
  position: relative;
  overflow: hidden;
  min-height: 680px;
  padding: 16px 16px 14px;
  border-radius: 22px;
  border: 1px solid rgba(15, 169, 122, 0.14);
  background:
    radial-gradient(circle at 78% 18%, rgba(109, 233, 190, 0.24), transparent 34%),
    radial-gradient(circle at 16% 86%, rgba(255, 226, 165, 0.14), transparent 32%),
    linear-gradient(155deg, #fbfffd, #eafcf3);
  box-shadow: 0 14px 34px rgba(10, 108, 78, 0.09);
}

.health-twin-3d.is-fullscreen {
  min-height: 100vh;
  border-radius: 0;
  background:
    radial-gradient(circle at 70% 20%, rgba(109, 233, 190, 0.28), transparent 36%),
    linear-gradient(155deg, #fbfffd, #eafcf3);
}

.twin3d-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.twin3d-kicker {
  color: #8ba79b;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.twin3d-head h3 {
  margin: 3px 0 0;
  color: #214b3a;
  font-size: 18px;
  font-weight: 800;
}

.twin3d-head-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
}

.twin3d-chip,
.twin3d-full-btn {
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid rgba(15, 169, 122, 0.16);
  background: rgba(255, 255, 255, 0.72);
  color: #4e816b;
  font-size: 9.5px;
  white-space: nowrap;
}

.twin3d-full-btn {
  cursor: pointer;
  color: #0b8060;
  font-weight: 700;
}

.twin3d-canvas {
  width: 100%;
  height: 470px;
  margin-top: 4px;
}

.is-fullscreen .twin3d-canvas {
  height: calc(100vh - 330px);
  min-height: 420px;
}

.twin3d-hover {
  position: absolute;
  left: 16px;
  top: 84px;
  z-index: 3;
  display: grid;
  gap: 3px;
  max-width: 230px;
  padding: 8px 10px;
  border-radius: 11px;
  background: rgba(11, 62, 48, 0.9);
  color: #eafff7;
  font-size: 10px;
  line-height: 1.45;
  box-shadow: 0 8px 20px rgba(4, 45, 34, 0.18);
  pointer-events: none;
}

.twin3d-hover strong {
  font-size: 11px;
}

.twin3d-hover span {
  color: #bdf4df;
}

.twin3d-regions {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 2px;
}

.twin3d-region {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 999px;
  border: 1px solid rgba(15, 169, 122, 0.12);
  background: rgba(255, 255, 255, 0.72);
  color: #648173;
  font-size: 9.5px;
  cursor: pointer;
}

.twin3d-region i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.twin3d-region.active {
  border-color: rgba(232, 123, 112, 0.45);
  color: #b7574d;
  background: #fff8f6;
}

.twin3d-region.selected {
  box-shadow: 0 0 0 2px rgba(15, 169, 122, 0.14);
}

.twin3d-risk-labels {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 7px;
}

.twin3d-risk-labels span {
  padding: 3px 7px;
  border-radius: 999px;
  background: #fff0ed;
  color: #b96157;
  font-size: 9px;
}

.twin3d-advice {
  margin-top: 8px;
  padding: 9px 11px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(15, 169, 122, 0.1);
  display: grid;
  gap: 2px;
}

.twin3d-advice strong {
  color: #2d5b49;
  font-size: 11px;
}

.twin3d-advice > span {
  color: #6d9a84;
  font-size: 9.5px;
}

.twin3d-advice p {
  margin: 2px 0 0;
  color: #769486;
  font-size: 10px;
  line-height: 1.55;
}

/* 底部玻璃拟态立体营养环 */
.twin3d-ring-wrap {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 10px;
  padding: 11px 12px;
  border-radius: 17px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  background: rgba(255, 255, 255, 0.48);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.86),
    0 9px 24px rgba(10, 108, 78, 0.08);
  backdrop-filter: blur(16px) saturate(125%);
}

.twin3d-ring {
  flex: 0 0 106px;
  width: 106px;
  height: 106px;
  perspective: 520px;
}

.twin3d-ring-face {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  display: grid;
  place-items: center;
  transform: rotateX(18deg) rotateY(-8deg);
  box-shadow:
    0 15px 20px rgba(11, 100, 74, 0.16),
    inset 0 0 0 1px rgba(255, 255, 255, 0.62);
  transition: transform 0.35s ease;
}

.twin3d-ring-face:hover {
  transform: rotateX(8deg) rotateY(4deg) scale(1.04);
}

.twin3d-ring-center {
  width: 76px;
  height: 76px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 1px;
  background: radial-gradient(circle at 35% 25%, #ffffff, #effdf7 75%);
  box-shadow: 0 5px 12px rgba(10, 108, 78, 0.12);
  text-align: center;
}

.twin3d-ring-center span {
  color: #7c9e90;
  font-size: 7px;
}

.twin3d-ring-center strong {
  color: #1f6d52;
  font-size: 17px;
  line-height: 1;
}

.twin3d-ring-center small {
  color: #8ba99d;
  font-size: 7px;
}

.twin3d-ring-legend {
  min-width: 0;
  flex: 1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 8px;
  color: #658577;
  font-size: 9.5px;
}

.twin3d-ring-legend span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.twin3d-ring-legend i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

@media (max-width: 767px) {
  .health-twin-3d {
    min-height: 560px;
  }

  .twin3d-canvas {
    height: 360px;
  }

  .twin3d-ring-wrap {
    flex-direction: column;
    align-items: stretch;
  }

  .twin3d-ring {
    align-self: center;
  }
}
</style>
