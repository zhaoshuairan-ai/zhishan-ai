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
    advice: '高血压 / 高血脂：少盐少脂，优先清蒸、炖煮；减少腌制品、油炸食品和肥肉。',
    color: '#ff6b6b',
  },
  metabolic: {
    key: 'metabolic',
    label: '代谢核心',
    icon: '◉',
    advice: '糖尿病 / 控糖：控制添加糖与精制主食，增加全谷物、豆类和绿叶蔬菜，规律进餐。',
    color: '#ffc857',
  },
  joints: {
    key: 'joints',
    label: '关节粒子',
    icon: '✦',
    advice: '痛风 / 高尿酸：低嘌呤，少浓汤，减少海鲜、动物内脏和酒精，保证日常饮水。',
    color: '#d06bff',
  },
  stomach: {
    key: 'stomach',
    label: '胃部区域',
    icon: '◌',
    advice: '胃炎 / 胃病：温和易消化，少食多餐，避免过辣、过冷、浓茶咖啡和空腹刺激。',
    color: '#ff9a4d',
  },
  immune: {
    key: 'immune',
    label: '免疫护盾',
    icon: '⬡',
    advice: '过敏原拦截：命中花生、海鲜、虾等过敏原时先核对完整配料表，避免交叉污染。',
    color: '#ff6b6b',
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
const scanPercent = ref(0)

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

const allergyNames = computed(() => props.allergies.map((item) => allergyLabels[item] || item))

const riskLabels = computed(() => {
  const labels: string[] = []
  if (active.value.cardiovascular) labels.push('心血管 · 少盐少脂')
  if (active.value.metabolic) labels.push('代谢 · 控糖高纤维')
  if (active.value.joints) labels.push('关节 · 低嘌呤')
  if (active.value.stomach) labels.push('胃部 · 温和易消化')
  if (active.value.immune) labels.push(`免疫 · ${allergyNames.value.join('/')}`)
  return labels
})

const riskIndex = computed(() => {
  const count = (Object.keys(active.value) as RegionKey[]).filter((key) => active.value[key]).length
  return Math.min(99, 12 + count * 17 + Math.min(2, props.allergies.length) * 6)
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
    background: `conic-gradient(#ffc857 0 ${a}%, #2de2b5 ${a}% ${b}%, #ff6b6b ${b}% ${c}%, #38bdf8 ${c}% 100%)`,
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
    joints: active.value.joints ? '痛风 / 高尿酸 · 低嘌呤' : '关节状态稳定',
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
let shieldPoints: any = null
let shieldLines: any[] = []
let regionMeshes: Record<RegionKey, any[]> = {
  cardiovascular: [],
  metabolic: [],
  joints: [],
  stomach: [],
  immune: [],
}
let regionExtras: Record<RegionKey, any[]> = {
  cardiovascular: [],
  metabolic: [],
  joints: [],
  stomach: [],
  immune: [],
}
let interactive: any[] = []
let cleanupListeners: Array<() => void> = []
let clockStart = 0
let scanVisible = false
let scanUntil = 0
let lastHudUpdate = 0
let bodyMaterials: any[] = []
let bodyGeometries: any[] = []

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

function profileAt(y: number) {
  if (y >= 1.64) {
    const t = Math.min(1, (y - 1.89) / 0.27)
    const r = Math.sqrt(Math.max(0, 1 - t * t))
    return { rx: Math.max(0.018, 0.29 * r), rz: Math.max(0.018, 0.26 * r) }
  }
  if (y >= 1.46) return { rx: 0.13, rz: 0.12 }
  const levels = [
    { y: -0.28, rx: 0.35, rz: 0.25 },
    { y: 0.05, rx: 0.43, rz: 0.28 },
    { y: 0.42, rx: 0.42, rz: 0.27 },
    { y: 0.8, rx: 0.46, rz: 0.28 },
    { y: 1.1, rx: 0.49, rz: 0.29 },
    { y: 1.32, rx: 0.45, rz: 0.27 },
    { y: 1.46, rx: 0.16, rz: 0.14 },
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

function makeEllipseRing(y: number, rx: number, rz: number, radial: number): Array<[number, number, number]> {
  return Array.from({ length: radial }, (_, i) => {
    const angle = (i / radial) * Math.PI * 2
    return [Math.cos(angle) * rx, y, Math.sin(angle) * rz] as [number, number, number]
  })
}

function makeTorsoRings(): Array<Array<[number, number, number]>> {
  const rings: Array<Array<[number, number, number]>> = []
  const count = 40
  for (let i = 0; i <= count; i += 1) {
    const y = -0.28 + (i / count) * 2.44
    const { rx, rz } = profileAt(y)
    rings.push(makeEllipseRing(y, rx, rz, 48))
  }
  return rings
}

function tubeRings(
  controlPoints: Array<[number, number, number]>,
  startRadius: number,
  endRadius: number,
  ringCount: number,
  radial: number,
) {
  const curve = new THREE.CatmullRomCurve3(controlPoints.map((p) => new THREE.Vector3(...p)))
  const rings: Array<Array<[number, number, number]>> = []
  for (let i = 0; i <= ringCount; i += 1) {
    const t = i / ringCount
    const center = curve.getPoint(t)
    const radius = startRadius + (endRadius - startRadius) * t
    rings.push(
      Array.from({ length: radial }, (_, j) => {
        const angle = (j / radial) * Math.PI * 2
        return [
          center.x + Math.cos(angle) * radius,
          center.y,
          center.z + Math.sin(angle) * radius,
        ] as [number, number, number]
      }),
    )
  }
  return rings
}

function createParametricSurface(rings: Array<Array<[number, number, number]>>) {
  const positions: number[] = []
  const indices: number[] = []
  const radial = rings[0].length
  rings.forEach((ring) => ring.forEach((point) => positions.push(...point)))
  for (let i = 0; i < rings.length - 1; i += 1) {
    for (let j = 0; j < radial; j += 1) {
      const next = (j + 1) % radial
      const a = i * radial + j
      const b = i * radial + next
      const c = (i + 1) * radial + j
      const d = (i + 1) * radial + next
      indices.push(a, b, c, b, d, c)
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  bodyGeometries.push(geometry)
  return geometry
}

function makeFresnelMaterial(color = 0x2de2b5, rim = 0x38bdf8) {
  const material = new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(color) },
      uRim: { value: new THREE.Color(rim) },
      uOpacity: { value: 0.08 },
      uRimStrength: { value: 0.65 },
    },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vViewDir;
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vViewDir = normalize(-mvPosition.xyz);
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform vec3 uRim;
      uniform float uOpacity;
      uniform float uRimStrength;
      varying vec3 vNormal;
      varying vec3 vViewDir;
      void main() {
        float fresnel = pow(1.0 - abs(dot(normalize(vNormal), normalize(vViewDir))), 2.2);
        vec3 color = mix(uColor, uRim, fresnel);
        float alpha = uOpacity + fresnel * uRimStrength;
        gl_FragColor = vec4(color, alpha);
      }
    `,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
  })
  bodyMaterials.push(material)
  return material
}

function addBodyPart(
  rings: Array<Array<[number, number, number]>>,
  surfaceMaterial: any,
  lineMaterial: any,
  pointMaterial: any,
  pointStride = 1,
) {
  const geometry = createParametricSurface(rings)
  bodyGroup.add(new THREE.Mesh(geometry, surfaceMaterial))

  const linePositions: number[] = []
  const pointPositions: number[] = []
  const radial = rings[0].length
  rings.forEach((ring, i) => {
    for (let j = 0; j < radial; j += 1) {
      if (j % pointStride === 0) pointPositions.push(...ring[j])
      if (j > 0 && j % 2 === 0) {
        linePositions.push(...ring[j - 1], ...ring[j])
      }
    }
    if (i > 0 && i % 2 === 0) {
      for (let j = 0; j < radial; j += 5) {
        linePositions.push(...rings[i - 1][j], ...ring[j])
      }
    }
  })

  if (pointPositions.length) {
    const pointGeometry = new THREE.BufferGeometry()
    pointGeometry.setAttribute('position', new THREE.Float32BufferAttribute(pointPositions, 3))
    bodyGeometries.push(pointGeometry)
    bodyGroup.add(new THREE.Points(pointGeometry, pointMaterial))
  }
  if (linePositions.length) {
    const lineGeometry = new THREE.BufferGeometry()
    lineGeometry.setAttribute('position', new THREE.Float32BufferAttribute(linePositions, 3))
    bodyGeometries.push(lineGeometry)
    bodyGroup.add(new THREE.LineSegments(lineGeometry, lineMaterial))
  }
}

function buildBody() {
  const surface = makeFresnelMaterial(0x2de2b5, 0x38bdf8)
  const lineMaterial = new THREE.LineBasicMaterial({
    color: 0x2de2b5,
    transparent: true,
    opacity: 0.28,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  const pointMaterial = new THREE.PointsMaterial({
    color: 0x76f7d4,
    size: 0.021,
    transparent: true,
    opacity: 0.68,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  bodyMaterials.push(lineMaterial, pointMaterial)

  addBodyPart(makeTorsoRings(), surface, lineMaterial, pointMaterial, 2)

  addBodyPart(
    tubeRings([[-0.45, 1.28, 0], [-0.7, 0.88, 0.02], [-0.82, 0.34, 0.04], [-0.86, -0.12, 0.05], [-0.88, -0.32, 0.06]], 0.115, 0.07, 22, 20),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )
  addBodyPart(
    tubeRings([[0.45, 1.28, 0], [0.7, 0.88, 0.02], [0.82, 0.34, 0.04], [0.86, -0.12, 0.05], [0.88, -0.32, 0.06]], 0.115, 0.07, 22, 20),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )
  addBodyPart(
    tubeRings([[-0.21, -0.25, 0], [-0.23, -0.7, 0], [-0.25, -1.18, 0], [-0.25, -1.55, 0]], 0.165, 0.105, 26, 20),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )
  addBodyPart(
    tubeRings([[0.21, -0.25, 0], [0.23, -0.7, 0], [0.25, -1.18, 0], [0.25, -1.55, 0]], 0.165, 0.105, 26, 20),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )
  addBodyPart(
    tubeRings([[-0.25, -1.55, 0], [-0.25, -1.62, 0.18], [-0.25, -1.64, 0.42]], 0.105, 0.065, 10, 16),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )
  addBodyPart(
    tubeRings([[0.25, -1.55, 0], [0.25, -1.62, 0.18], [0.25, -1.64, 0.42]], 0.105, 0.065, 10, 16),
    surface,
    lineMaterial,
    pointMaterial,
    2,
  )

  // 脊柱与肋弓线：在体积人体内部增加解剖轮廓
  const structure: number[] = []
  const spine: Array<[number, number, number]> = [
    [0, -1.35, -0.02],
    [0, -0.7, -0.04],
    [0, 0, -0.02],
    [0, 0.7, 0],
    [0, 1.35, 0],
    [0, 1.65, 0],
  ]
  for (let i = 1; i < spine.length; i += 1) structure.push(...spine[i - 1], ...spine[i])
  for (let y = 0.62; y <= 1.18; y += 0.09) {
    const width = 0.38 - Math.abs(y - 0.92) * 0.28
    structure.push(-width, y, 0.05, 0, y - 0.06, 0.3, 0, y - 0.06, 0.3, width, y, 0.05)
  }
  const structureGeometry = new THREE.BufferGeometry()
  structureGeometry.setAttribute('position', new THREE.Float32BufferAttribute(structure, 3))
  bodyGeometries.push(structureGeometry)
  bodyGroup.add(
    new THREE.LineSegments(
      structureGeometry,
      new THREE.LineBasicMaterial({
        color: 0x38bdf8,
        transparent: true,
        opacity: 0.42,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    ),
  )
}

function ellipsoidCloud(center: [number, number, number], rx: number, ry: number, rz: number, count: number) {
  const positions: number[] = []
  for (let i = 0; i < count; i += 1) {
    const phi = Math.acos(1 - (2 * (i + 0.5)) / count)
    const theta = Math.PI * (1 + Math.sqrt(5)) * i
    const jitter = 1 + Math.sin(i * 1.7) * 0.07
    positions.push(
      center[0] + Math.sin(phi) * Math.cos(theta) * rx * jitter,
      center[1] + Math.cos(phi) * ry * jitter,
      center[2] + Math.sin(phi) * Math.sin(theta) * rz * jitter,
    )
  }
  return positions
}

function makeCluster(positions: number[], color: number, size: number, region: RegionKey) {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  const material = new THREE.PointsMaterial({
    color,
    size,
    transparent: true,
    opacity: 0.66,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  const cloud = new THREE.Points(geometry, material)
  cloud.userData.region = region
  cloud.userData.baseSize = size
  return cloud
}

function makeWaveLine(points: number[], color: number) {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3))
  const line = new THREE.Line(
    geometry,
    new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity: 0.8,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  return line
}

function buildRegions() {
  const heart = makeCluster(
    [
      ...ellipsoidCloud([-0.18, 1.03, 0.18], 0.17, 0.18, 0.13, 90),
      ...ellipsoidCloud([0.18, 1.03, 0.18], 0.17, 0.18, 0.13, 90),
    ],
    0xff6b6b,
    0.05,
    'cardiovascular',
  )
  const metabolic = makeCluster(ellipsoidCloud([0, 0.38, 0.18], 0.25, 0.22, 0.16, 140), 0xffc857, 0.045, 'metabolic')
  const stomach = makeCluster(ellipsoidCloud([0.22, 0.58, 0.17], 0.17, 0.18, 0.14, 90), 0xff9a4d, 0.048, 'stomach')
  const joints = makeCluster(
    [
      ...ellipsoidCloud([-0.86, -0.12, 0.08], 0.07, 0.07, 0.055, 28),
      ...ellipsoidCloud([0.86, -0.12, 0.08], 0.07, 0.07, 0.055, 28),
      ...ellipsoidCloud([-0.24, -1.18, 0.08], 0.075, 0.075, 0.06, 28),
      ...ellipsoidCloud([0.24, -1.18, 0.08], 0.075, 0.075, 0.06, 28),
      ...ellipsoidCloud([-0.25, -1.55, 0.06], 0.065, 0.065, 0.05, 24),
      ...ellipsoidCloud([0.25, -1.55, 0.06], 0.065, 0.065, 0.05, 24),
    ],
    0xd06bff,
    0.06,
    'joints',
  )

  shieldPoints = makeCluster(
    ellipsoidCloud([0, 0.5, 0], 1.12, 1.32, 0.7, 420),
    0xff6b6b,
    0.032,
    'immune',
  )
  shieldPoints.visible = false

  ;[
    [heart, 'cardiovascular'],
    [metabolic, 'metabolic'],
    [stomach, 'stomach'],
    [joints, 'joints'],
    [shieldPoints, 'immune'],
  ].forEach(([cloud, key]) => {
    const typedKey = key as RegionKey
    regionMeshes[typedKey] = [cloud]
    interactive.push(cloud)
    bodyGroup.add(cloud)
  })

  // 心电波形
  const ecgPoints: number[] = []
  const ecgBase = Array.from({ length: 44 }, (_, i) => {
    const x = -0.62 + (i / 43) * 1.24
    const y = 1.1
    const phase = i % 11
    const dy = phase === 3 ? 0.16 : phase === 5 ? -0.12 : phase === 7 ? 0.08 : 0
    return [x, y + dy, 0.5] as [number, number, number]
  })
  for (let i = 1; i < ecgBase.length; i += 1) ecgPoints.push(...ecgBase[i - 1], ...ecgBase[i])
  const ecgLine = makeWaveLine(ecgPoints, 0xff6b6b)
  regionExtras.cardiovascular = [ecgLine]
  bodyGroup.add(ecgLine)

  // 血糖曲线
  const sugarPoints: number[] = []
  for (let i = 0; i < 40; i += 1) {
    const t = i / 39
    const x = -0.5 + t * 1.0
    const y = 0.3 + Math.sin(t * Math.PI * 2.4) * 0.12 + t * 0.14
    const z = 0.47
    if (i > 0) {
      const prevX = -0.5 + ((i - 1) / 39) * 1.0
      const prevY = 0.3 + Math.sin(((i - 1) / 39) * Math.PI * 2.4) * 0.12 + ((i - 1) / 39) * 0.14
      sugarPoints.push(prevX, prevY, z, x, y, z)
    }
  }
  const sugarLine = makeWaveLine(sugarPoints, 0xffc857)
  regionExtras.metabolic = [sugarLine]
  bodyGroup.add(sugarLine)

  // 关节结晶：使用点云与短线框呼应
  const jointCrystalPoints: number[] = []
  const crystalCenters: Array<[number, number, number]> = [
    [-0.86, -0.12, 0.12],
    [0.86, -0.12, 0.12],
    [-0.24, -1.18, 0.12],
    [0.24, -1.18, 0.12],
  ]
  crystalCenters.forEach(([cx, cy, cz]) => {
    for (let i = 0; i < 22; i += 1) {
      const angle = (i / 22) * Math.PI * 2
      jointCrystalPoints.push(cx + Math.cos(angle) * 0.11, cy + Math.sin(angle) * 0.11, cz + Math.sin(i) * 0.04)
    }
  })
  const crystalLine = makeWaveLine(jointCrystalPoints, 0xd06bff)
  regionExtras.joints = [crystalLine]
  bodyGroup.add(crystalLine)


  // 器官引线：从热区指到外侧，避免标签直接堆在人体上
  const leaders: Array<[number, number, number, number, number, number, number]> = [
    [-0.2, 1.03, 0.2, -0.85, 1.45, 0.2, 0xff6b6b],
    [0, 0.38, 0.2, 0.78, 0.5, 0.2, 0xffc857],
    [-0.24, -1.18, 0.2, -0.92, -1.18, 0.2, 0xd06bff],
    [0.22, 0.58, 0.2, 0.86, 0.78, 0.2, 0xff9a4d],
  ]
  leaders.forEach(([x1, y1, z1, x2, y2, z2, color]) => {
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.Float32BufferAttribute([x1, y1, z1, x2, y2, z2], 3))
    const line = new THREE.Line(
      geometry,
      new THREE.LineBasicMaterial({
        color,
        transparent: true,
        opacity: 0.4,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    )
    bodyGroup.add(line)
  })
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(0x06181a, 0.026)
  camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100)
  camera.position.set(0, 1.35, 7.8)
  camera.lookAt(0, 0.12, 0)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  scene.add(new THREE.AmbientLight(0x9bdfff, 1.2))
  const key = new THREE.DirectionalLight(0xc6fff0, 1.8)
  key.position.set(4, 6, 6)
  scene.add(key)
  const blue = new THREE.PointLight(0x38bdf8, 2.2, 16)
  blue.position.set(-4, 2, 2)
  scene.add(blue)

  bodyGroup = new THREE.Group()
  bodyGroup.position.set(0, 0.05, 0)
  scene.add(bodyGroup)

  buildBody()
  buildRegions()

  // 网格地面与底座光环：提供空间纵深，不是平面人体网格
  const grid = new THREE.GridHelper(7.2, 32, 0x1e6f78, 0x123f46)
  grid.position.y = -1.72
  ;(grid.material as any).transparent = true
  ;(grid.material as any).opacity = 0.3
  bodyGroup.add(grid)
  const baseGeometry = new THREE.BufferGeometry()
  baseGeometry.setAttribute('position', new THREE.Float32BufferAttribute(ellipsePoints(1.62, 1.02, 120, -1.7), 3))
  const baseRing = new THREE.LineLoop(
    baseGeometry,
    new THREE.LineBasicMaterial({
      color: 0x38bdf8,
      transparent: true,
      opacity: 0.36,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  bodyGroup.add(baseRing)

  // 背景悬浮粒子，增强空间纵深
  const dustPositions: number[] = []
  for (let i = 0; i < 180; i += 1) {
    const angle = i * 2.399
    const radius = 1.2 + ((i * 37) % 100) / 28
    dustPositions.push(
      Math.cos(angle) * radius,
      -1.2 + ((i * 53) % 100) / 28,
      -1.3 + ((i * 29) % 100) / 42,
    )
  }
  const dustGeometry = new THREE.BufferGeometry()
  dustGeometry.setAttribute('position', new THREE.Float32BufferAttribute(dustPositions, 3))
  bodyGroup.add(
    new THREE.Points(
      dustGeometry,
      new THREE.PointsMaterial({
        color: 0x6cd9e8,
        size: 0.018,
        transparent: true,
        opacity: 0.28,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    ),
  )

  // 上下扫描光带
  const scanGeometry = new THREE.BufferGeometry()
  scanGeometry.setAttribute('position', new THREE.Float32BufferAttribute(ellipsePoints(1.12, 0.66, 130, 0), 3))
  scanBand = new THREE.LineLoop(
    scanGeometry,
    new THREE.LineBasicMaterial({
      color: 0x2de2b5,
      transparent: true,
      opacity: 0,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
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
  controls.autoRotateSpeed = 0.62
  controls.minPolarAngle = 0.58
  controls.maxPolarAngle = 1.48
  controls.minDistance = 5.4
  controls.maxDistance = 14
  controls.target.set(0, 0.12, 0)
  controls.update()

  const resize = () => {
    if (!host.value || !renderer || !camera) return
    const width = Math.max(240, host.value.clientWidth)
    const height = Math.max(320, host.value.clientHeight)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  resize()
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)

  const raycaster = new THREE.Raycaster()
  raycaster.params.Points.threshold = 0.17
  const pointer = new THREE.Vector2()
  const pick = (event: PointerEvent | MouseEvent) => {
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

    bodyGroup.position.y = 0.05 + Math.sin(t * 0.9) * 0.035
    bodyGroup.scale.setScalar(1 + Math.sin(t * 0.9) * 0.008)
    // 轻微扫描呼吸
    bodyMaterials.forEach((material, index) => {
      if (material.uniforms?.uRimStrength) {
        material.uniforms.uRimStrength.value = 0.58 + Math.sin(t * 1.4 + index) * 0.1
      }
    })

    ;(Object.keys(regionMeshes) as RegionKey[]).forEach((key, index) => {
      const on = active.value[key]
      regionMeshes[key].forEach((mesh) => {
        if (key === 'immune') {
          mesh.visible = on
          if (mesh.material) mesh.material.opacity = on ? 0.62 + Math.sin(t * 2.4) * 0.1 : 0
          return
        }
        const baseSize = Number(mesh.userData.baseSize || 0.05)
        if (mesh.material) {
          mesh.material.size = on ? baseSize * (1.15 + Math.sin(t * 3.2 + index) * 0.16) : baseSize * 0.65
          mesh.material.opacity = on ? 0.95 : 0.32
        }
      })
      regionExtras[key].forEach((extra) => {
        extra.visible = on
        if (extra.material) extra.material.opacity = on ? 0.72 + Math.sin(t * 2.2) * 0.12 : 0.25
      })
    })
    shieldLines.forEach((line) => {
      line.visible = active.value.immune
    })

    if (scanVisible) {
      scanBand.visible = true
      const progress = Math.min(1, Math.max(0, 1 - (scanUntil - now) / 2600))
      scanBand.position.y = -1.7 + progress * 3.85
      scanBand.material.opacity = 0.8 * Math.sin(Math.PI * progress)
      if (now >= scanUntil) {
        scanVisible = false
        scanBand.visible = false
      }
    } else if (scanBand) {
      scanBand.visible = false
    }

    if (now - lastHudUpdate > 160) {
      scanPercent.value = Math.round((t * 11 + 5) % 100)
      lastHudUpdate = now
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
        if (mesh.material) mesh.material.opacity = on ? 0.62 : 0
        return
      }
      const baseSize = Number(mesh.userData.baseSize || 0.05)
      if (mesh.material) {
        mesh.material.opacity = on ? 0.95 : 0.32
        mesh.material.size = on ? baseSize * 1.15 : baseSize * 0.65
      }
    })
    regionExtras[key].forEach((extra) => {
      extra.visible = on
      if (extra.material) extra.material.opacity = on ? 0.72 : 0.25
    })
  })
  shieldLines.forEach((line) => {
    line.visible = active.value.immune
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
  bodyGeometries.forEach((geometry) => geometry?.dispose?.())
  bodyMaterials.forEach((material) => material?.dispose?.())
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
  shieldPoints = null
  shieldLines = []
  regionMeshes = { cardiovascular: [], metabolic: [], joints: [], stomach: [], immune: [] }
  regionExtras = { cardiovascular: [], metabolic: [], joints: [], stomach: [], immune: [] }
  interactive = []
  bodyMaterials = []
  bodyGeometries = []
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
        <span class="twin3d-kicker">HEALTH TWIN · HOLOGRAPHIC CHAMBER</span>
        <h3>3D 健康孪生</h3>
      </div>
      <div class="twin3d-head-actions">
        <span class="twin3d-chip">拖拽旋转 · 自动旋转</span>
        <button type="button" class="twin3d-full-btn" @click="toggleFullscreen">
          {{ fullscreen ? '退出全屏' : '全屏' }}
        </button>
      </div>
    </div>

    <div class="twin3d-stage">
      <div ref="host" class="twin3d-canvas" />
      <div class="twin3d-hud twin3d-hud--tl">HOLO / HEALTH TWIN</div>
      <div class="twin3d-hud twin3d-hud--tr">BIO-SCAN ACTIVE</div>
      <div class="twin3d-hud twin3d-hud--bl">
        <span>SCAN {{ String(scanPercent).padStart(2, '0') }}%</span>
        <i><b :style="{ width: `${scanPercent}%` }" /></i>
      </div>
      <div class="twin3d-hud twin3d-hud--br">RISK INDEX {{ riskIndex }}</div>
      <div class="twin3d-hud-line" aria-hidden="true" />
    </div>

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
        @mouseenter="hover = item"
        @mouseleave="hover = null"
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
            <span>HOLO MEAL</span>
            <strong>{{ ratios.carbs }}%</strong>
            <small>碳水比例</small>
          </div>
        </div>
      </div>
      <div class="twin3d-ring-legend">
        <span><i style="background:#ffc857" />碳水 {{ ratios.carbs }}%</span>
        <span><i style="background:#2de2b5" />蛋白 {{ ratios.protein }}%</span>
        <span><i style="background:#ff6b6b" />脂肪 {{ ratios.fat }}%</span>
        <span><i style="background:#38bdf8" />蔬果 {{ ratios.veggie }}%</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.health-twin-3d {
  position: relative;
  overflow: hidden;
  padding: 16px;
  border-radius: 24px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background:
    radial-gradient(circle at 75% 12%, rgba(56, 189, 248, 0.15), transparent 32%),
    linear-gradient(155deg, #06181a 0%, #082326 52%, #0b2b30 100%);
  box-shadow:
    0 18px 42px rgba(5, 36, 38, 0.22),
    inset 0 1px 0 rgba(160, 255, 236, 0.12);
  color: #d9fff4;
}

.health-twin-3d.is-fullscreen {
  min-height: 100vh;
  border-radius: 0;
}

.twin3d-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  position: relative;
  z-index: 2;
}

.twin3d-kicker {
  color: #77b8ae;
  font-size: 8.5px;
  font-weight: 750;
  letter-spacing: 0.1em;
}

.twin3d-head h3 {
  margin: 3px 0 0;
  color: #e5fff8;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.02em;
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
  border: 1px solid rgba(45, 226, 181, 0.25);
  background: rgba(8, 38, 40, 0.68);
  color: #95dcd1;
  font-size: 9.5px;
  white-space: nowrap;
}

.twin3d-full-btn {
  cursor: pointer;
  color: #2de2b5;
  font-weight: 700;
}

.twin3d-stage {
  position: relative;
  margin-top: 4px;
  border-radius: 18px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.16);
  background:
    radial-gradient(circle at 50% 45%, rgba(38, 169, 157, 0.2), transparent 48%),
    linear-gradient(180deg, rgba(3, 17, 19, 0.18), rgba(4, 24, 27, 0.55));
}

.twin3d-canvas {
  width: 100%;
  height: 470px;
}

.is-fullscreen .twin3d-canvas {
  height: calc(100vh - 390px);
  min-height: 430px;
}

.twin3d-hud {
  position: absolute;
  z-index: 2;
  color: #58c9ba;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.12em;
  pointer-events: none;
  text-shadow: 0 0 8px rgba(45, 226, 181, 0.35);
}

.twin3d-hud--tl { left: 13px; top: 11px; }
.twin3d-hud--tr { right: 13px; top: 11px; color: #66c7e8; }
.twin3d-hud--bl { left: 13px; bottom: 11px; display: flex; align-items: center; gap: 7px; }
.twin3d-hud--br { right: 13px; bottom: 11px; color: #ffc857; }

.twin3d-hud--bl i {
  width: 70px;
  height: 3px;
  border-radius: 999px;
  background: rgba(45, 226, 181, 0.16);
  overflow: hidden;
}

.twin3d-hud--bl b {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2de2b5, #38bdf8);
  transition: width 0.18s linear;
}

.twin3d-hud-line {
  position: absolute;
  left: 0;
  right: 0;
  top: 48%;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(45, 226, 181, 0.22), transparent);
  pointer-events: none;
}

.twin3d-hover {
  position: absolute;
  left: 16px;
  top: 78px;
  z-index: 5;
  display: grid;
  gap: 3px;
  max-width: 230px;
  padding: 9px 11px;
  border-radius: 12px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: rgba(4, 30, 32, 0.92);
  color: #effffb;
  font-size: 10px;
  line-height: 1.45;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.25);
  backdrop-filter: blur(12px);
  pointer-events: none;
}

.twin3d-hover strong {
  font-size: 11px;
  color: #8dffe1;
}

.twin3d-hover span {
  color: #b8dcd5;
}

.twin3d-regions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.twin3d-region {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border-radius: 999px;
  border: 1px solid rgba(45, 226, 181, 0.15);
  background: rgba(8, 38, 40, 0.62);
  color: #91bdb4;
  font-size: 9.5px;
  cursor: pointer;
  transition: border-color 0.2s ease, color 0.2s ease, background 0.2s ease;
}

.twin3d-region i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.twin3d-region.active {
  border-color: rgba(255, 107, 107, 0.45);
  color: #ffb7b2;
  background: rgba(80, 30, 33, 0.46);
}

.twin3d-region.selected {
  box-shadow: 0 0 0 2px rgba(45, 226, 181, 0.18);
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
  border: 1px solid rgba(255, 107, 107, 0.2);
  background: rgba(80, 30, 33, 0.4);
  color: #ffb1aa;
  font-size: 9px;
}

.twin3d-advice {
  margin-top: 10px;
  padding: 10px 11px;
  border-radius: 13px;
  border: 1px solid rgba(56, 189, 248, 0.15);
  background: rgba(5, 30, 33, 0.62);
  display: grid;
  gap: 2px;
}

.twin3d-advice strong {
  color: #dffff7;
  font-size: 11px;
}

.twin3d-advice > span {
  color: #67d7c1;
  font-size: 9.5px;
}

.twin3d-advice p {
  margin: 2px 0 0;
  color: #93bdb5;
  font-size: 10px;
  line-height: 1.55;
}

.twin3d-ring-wrap {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 12px;
  padding: 13px 14px;
  border-radius: 18px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: linear-gradient(145deg, rgba(7, 37, 39, 0.78), rgba(9, 43, 46, 0.52));
  box-shadow:
    inset 0 1px 0 rgba(151, 255, 232, 0.1),
    0 10px 26px rgba(0, 0, 0, 0.16);
  backdrop-filter: blur(16px) saturate(120%);
}

.twin3d-ring {
  flex: 0 0 116px;
  width: 116px;
  height: 116px;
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
    0 16px 22px rgba(0, 0, 0, 0.22),
    inset 0 0 0 1px rgba(255, 255, 255, 0.18);
  transition: transform 0.35s ease;
}

.twin3d-ring-face:hover {
  transform: rotateX(8deg) rotateY(4deg) scale(1.04);
}

.twin3d-ring-center {
  width: 82px;
  height: 82px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 1px;
  background: radial-gradient(circle at 35% 25%, #16464a, #061c1e 72%);
  box-shadow:
    inset 0 0 0 1px rgba(45, 226, 181, 0.25),
    0 5px 15px rgba(0, 0, 0, 0.3);
  text-align: center;
}

.twin3d-ring-center span {
  color: #69b9ab;
  font-size: 6.5px;
  letter-spacing: 0.08em;
}

.twin3d-ring-center strong {
  color: #b9fff0;
  font-size: 18px;
  line-height: 1;
}

.twin3d-ring-center small {
  color: #6c9e95;
  font-size: 7px;
}

.twin3d-ring-legend {
  min-width: 0;
  flex: 1;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 10px;
  color: #a4cfc6;
  font-size: 9.5px;
}

.twin3d-ring-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.twin3d-ring-legend i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

@media (max-width: 767px) {
  .health-twin-3d {
    padding: 12px;
  }

  .twin3d-canvas {
    height: 350px;
  }

  .twin3d-ring-wrap {
    flex-direction: column;
    align-items: stretch;
  }

  .twin3d-ring {
    align-self: center;
  }
}

@media (prefers-reduced-motion: reduce) {
  .twin3d-ring-face {
    transition: none;
  }
}
</style>
