<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import HealthTwinDashboard from '@/components/HealthTwinDashboard.vue'
import HealthTwin2D from '@/components/HealthTwin2D.vue'
import type { HealthRegionKey } from '@/utils/healthTwin'

interface WeatherInput {
  city?: string
  temperature?: number | string | null
  description?: string
  condition?: string
  severe?: boolean
  emoji?: string
}

interface InventoryInput {
  total?: number
  expiring?: number
  expired?: number
  urgent?: string[]
}

const props = withDefaults(
  defineProps<{
    conditions?: string[]
    goals?: string[]
    allergies?: string[]
    notes?: string
    weather?: WeatherInput | null
    inventory?: InventoryInput | null
    todayCalories?: number
    scanTick?: number
    aiTip?: string
    aiTipLoading?: boolean
    force2d?: boolean
  }>(),
  {
    conditions: () => [],
    goals: () => [],
    allergies: () => [],
    notes: '',
    weather: null,
    inventory: null,
    todayCalories: 0,
    scanTick: 0,
    aiTip: '',
    aiTipLoading: false,
    force2d: false,
  },
)

const emit = defineEmits<{
  select: [payload: { key: HealthRegionKey; label: string; advice: string }]
  'ask-chef': [prompt: string]
  'go-plan': []
}>()

const dashboardRef = ref<InstanceType<typeof HealthTwinDashboard> | null>(null)
const host = ref<HTMLElement | null>(null)
const webgl = ref(typeof document !== 'undefined' && !props.force2d && supportsWebGL())

let renderer: any = null
let scene: any = null
let camera: any = null
let basePlane: any = null
let particles: any = null
let raf = 0
let running = false
let disposed = false
let visible = true
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let canvas: HTMLCanvasElement | null = null
let scanBoostUntil = 0
let lastFrame = 0
let elapsed = 0

const BASE_TARGET_Y = -0.16
const CAMERA_Z = 7.2
const MODEL_URL = '/assets/anatomy-body.glb'
const MODEL_BASE_YAW = -Math.PI / 2
const MODEL_HEIGHT_RATIO = 0.62
const MODEL_YAW_LIMIT = Math.PI / 4
const MODEL_RING_GAP = 20
const MODEL_MIN_HEIGHT = 2.7
const MODEL_MAX_HEIGHT = 3.65

const modelState = ref<'loading' | 'ready' | 'error'>('loading')
const modelProgress = ref(0)
const modelError = ref('')
const modelYaw = ref(0)
const dragging = ref(false)

let modelGroup: any = null
let modelRoot: any = null
let modelShell: any = null
let modelHalo: any = null
let modelAura: any = null
let modelAuraParticles: any = null
let modelAuraTexture: any = null
let modelBaseMetrics: { minY: number; centerX: number; centerZ: number; sizeY: number } | null = null
let modelDisplayHeight = 0
let modelHitMeshes: any[] = []
let modelLoadSeq = 0
let pointerId: number | null = null
let dragStartX = 0
let dragStartY = 0
let dragStartYaw = 0
let dragMoved = false
let suppressClickUntil = 0
let hoveredRegion: HealthRegionKey | null = null
const raycaster = new THREE.Raycaster()
const pointerVector = new THREE.Vector2()

function supportsWebGL() {
  try {
    const probe = document.createElement('canvas')
    return Boolean(probe.getContext('webgl2') || probe.getContext('webgl'))
  } catch {
    return false
  }
}

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function chooseRegion(key: HealthRegionKey) {
  dashboardRef.value?.selectRegion(key)
}

function hoverRegion(key: HealthRegionKey | null) {
  dashboardRef.value?.setHover(key)
}

function visibleHeight() {
  const fov = camera?.fov || 38
  return 2 * CAMERA_Z * Math.tan(THREE.MathUtils.degToRad(fov / 2))
}

function updateBaseY() {
  if (!basePlane || !particles) return
  // 底座中心落在舞台约 85% 的高度，与 SVG 人体脚底对齐。
  const y = BASE_TARGET_Y - visibleHeight() * 0.36
  basePlane.position.y = y
  particles.position.y = y
  if (modelGroup) modelGroup.position.y = y
}

function makeBaseMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uScan: { value: 0 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      precision highp float;
      uniform float uTime;
      uniform float uScan;
      varying vec2 vUv;

      void main() {
        vec2 p = (vUv - 0.5) * 3.6;
        float r = length(p);
        float a = atan(p.y, p.x);
        float alpha = 0.0;
        vec3 col = vec3(0.0);

        // 深蓝全息底盘：低亮度体积，不抢人体主体。
        float disc = 1.0 - smoothstep(0.0, 1.72, r);
        alpha += disc * 0.085;
        col += vec3(0.008, 0.055, 0.105) * disc * 0.34;

        // 冷青同心环；克制亮度，模拟磨砂玻璃下的导光圈。
        float rings = 0.0;
        rings += 1.0 - smoothstep(0.0, 0.014, abs(r - 0.72));
        rings += 1.0 - smoothstep(0.0, 0.016, abs(r - 1.02));
        rings += 1.0 - smoothstep(0.0, 0.013, abs(r - 1.34));
        alpha += rings * 0.38;
        col += vec3(0.22, 0.54, 0.62) * rings;

        // 内圈暗金能量环：只做微弱暖色提示，与经络呼应。
        float goldRing = 1.0 - smoothstep(0.0, 0.02, abs(r - 1.17));
        float goldTicks = step(0.72, fract(a * 5.729578));
        alpha += goldRing * (0.12 + goldTicks * 0.09);
        col += vec3(0.6, 0.43, 0.17) * goldRing * (0.35 + goldTicks * 0.2);

        // 断续冷青虚线环
        float dash = step(0.56, fract(a * 2.864789 + 0.5));
        float dashed = dash * (1.0 - smoothstep(0.0, 0.018, abs(r - 0.88)));
        alpha += dashed * 0.28;
        col += vec3(0.2, 0.63, 0.59) * dashed;

        // 细刻度与少量主刻度
        float ticks = step(0.88, fract(a * 11.459156));
        float tickBand = smoothstep(1.2, 1.22, r) * (1.0 - smoothstep(1.3, 1.32, r));
        alpha += ticks * tickBand * 0.28;
        col += vec3(0.4, 0.66, 0.67) * ticks * tickBand;
        float major = step(0.93, fract(a * 1.909859));
        alpha += major * tickBand * 0.18;
        col += vec3(0.58, 0.77, 0.72) * major * tickBand;

        // 极低速旋转扫描扇面
        float sweepAngle = mod(a - uTime * 0.32, 6.2831853);
        float sweep = exp(-sweepAngle * 2.4) * smoothstep(0.22, 0.82, r) * (1.0 - smoothstep(1.34, 1.4, r));
        alpha += sweep * 0.16;
        col += vec3(0.08, 0.38, 0.46) * sweep;

        // 由内向外的循环扫描环
        float scanR = 0.3 + 1.02 * fract(uTime * 0.075);
        float scan = (1.0 - smoothstep(0.0, 0.03, abs(r - scanR))) * (1.0 - smoothstep(1.32, 1.4, r));
        alpha += scan * (0.12 + uScan * 0.26);
        col += vec3(0.42, 0.67, 0.66) * scan * (0.28 + uScan * 0.6);

        // 外缘深蓝辉光
        float glow = 1.0 - smoothstep(0.0, 0.4, abs(r - 1.44));
        alpha += glow * 0.13;
        col += vec3(0.015, 0.16, 0.29) * glow;

        float fade = 1.0 - smoothstep(1.58, 1.8, r);
        alpha *= fade;
        gl_FragColor = vec4(col, clamp(alpha, 0.0, 1.0));
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  })
}

function makeParticles() {
  const count = 190
  const positions = new Float32Array(count * 3)
  const phases = new Float32Array(count)
  const colors = new Float32Array(count * 3)
  const coolDust = new THREE.Color('#a9c2bd')
  const goldDust = new THREE.Color('#d6ba7b')
  for (let i = 0; i < count; i += 1) {
    const angle = i * 2.399963
    const radius = 0.48 + ((i * 37) % 100) / 46
    positions[i * 3] = Math.cos(angle) * radius
    positions[i * 3 + 1] = ((i * 53) % 100) / 28
    positions[i * 3 + 2] = Math.sin(angle) * radius * 0.74
    phases[i] = (i * 0.618) % 1
    const dust = i % 13 === 0 ? goldDust : coolDust
    colors[i * 3] = dust.r
    colors[i * 3 + 1] = dust.g
    colors[i * 3 + 2] = dust.b
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('aPhase', new THREE.BufferAttribute(phases, 1))
  geometry.setAttribute('aColor', new THREE.BufferAttribute(colors, 3))
  const material = new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uSize: { value: 2.8 },
    },
    vertexShader: `
      attribute float aPhase;
      attribute vec3 aColor;
      uniform float uTime;
      uniform float uSize;
      varying float vFade;
      varying vec3 vColor;
      void main() {
        vec3 pos = position;
        pos.y = mod(position.y + uTime * 0.045 + aPhase, 3.55);
        vFade = smoothstep(0.0, 0.32, pos.y) * (1.0 - smoothstep(2.7, 3.55, pos.y));
        vColor = aColor;
        vec4 mv = modelViewMatrix * vec4(pos, 1.0);
        gl_PointSize = uSize * (0.75 + 0.4 * sin(aPhase * 29.0 + uTime * 1.2)) * (9.0 / max(1.0, -mv.z));
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      precision highp float;
      varying float vFade;
      varying vec3 vColor;
      void main() {
        vec2 c = gl_PointCoord - 0.5;
        float d = length(c);
        float a = 1.0 - smoothstep(0.04, 0.5, d);
        gl_FragColor = vec4(vColor, a * vFade * 0.42);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  })
  const points = new THREE.Points(geometry, material)
  points.frustumCulled = false
  return points
}

/** 读取绿色圆弧在舞台内的上沿，用来把人物头顶固定在圆弧下方。 */
function greenRingTop() {
  const stage = host.value?.closest('.hologram-stage') as HTMLElement | null
  const ring = stage?.querySelector('.hologram-goal-ring') as HTMLElement | null
  if (!ring || !host.value) return null
  const hostRect = host.value.getBoundingClientRect()
  const ringRect = ring.getBoundingClientRect()
  return ringRect.top - hostRect.top
}

/**
 * 高度不是鼠标缩放出来的，而是按绿色圆弧内框反算：
 * 脚底固定在底座中心，头顶刚好落在圆弧下沿，窗口变化时重新贴合。
 */
function targetModelHeight() {
  if (!host.value || !camera || !basePlane) return visibleHeight() * MODEL_HEIGHT_RATIO
  const ringTop = greenRingTop()
  if (ringTop === null) return visibleHeight() * MODEL_HEIGHT_RATIO

  const height = Math.max(1, host.value.clientHeight)
  const baseProjected = new THREE.Vector3(0, basePlane.position.y, 0).project(camera)
  const unitProjected = new THREE.Vector3(0, basePlane.position.y + 1, 0).project(camera)
  const baseScreenY = (1 - (baseProjected.y + 1) / 2) * height
  const pixelsPerUnit = Math.abs((baseProjected.y - unitProjected.y) / 2) * height
  if (!Number.isFinite(pixelsPerUnit) || pixelsPerUnit < 1) {
    return visibleHeight() * MODEL_HEIGHT_RATIO
  }
  const headScreenY = Math.max(14, ringTop + MODEL_RING_GAP)
  const fitted = (baseScreenY - headScreenY) / pixelsPerUnit
  return clamp(fitted, MODEL_MIN_HEIGHT, MODEL_MAX_HEIGHT)
}

function fitModelToViewport() {
  if (!modelRoot || !modelBaseMetrics) return
  const height = targetModelHeight()
  modelDisplayHeight = height
  const scale = height / Math.max(0.0001, modelBaseMetrics.sizeY)
  modelRoot.scale.setScalar(scale)
  modelRoot.position.set(
    -modelBaseMetrics.centerX * scale,
    -modelBaseMetrics.minY * scale,
    -modelBaseMetrics.centerZ * scale,
  )
  updateModelAura()
}

function disposeObject3D(root: any) {
  root?.traverse?.((object: any) => {
    object.geometry?.dispose?.()
    const materials = Array.isArray(object.material) ? object.material : [object.material]
    for (const material of materials) {
      material?.map?.dispose?.()
      if (material?.emissiveMap && material.emissiveMap !== material.map) material.emissiveMap.dispose?.()
      material?.dispose?.()
    }
  })
}

function disposeModel() {
  if (modelGroup && scene) scene.remove(modelGroup)
  disposeObject3D(modelGroup)
  modelGroup = null
  modelRoot = null
  modelShell = null
  modelHalo = null
  modelHitMeshes = []
  if (modelAura) modelAura.visible = false
  if (modelAuraParticles) modelAuraParticles.visible = false
}

function makeAuraTexture() {
  if (typeof document === 'undefined') return null
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 128
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  gradient.addColorStop(0, 'rgba(150, 250, 255, 0.94)')
  gradient.addColorStop(0.22, 'rgba(86, 232, 255, 0.5)')
  gradient.addColorStop(0.55, 'rgba(42, 196, 230, 0.14)')
  gradient.addColorStop(1, 'rgba(24, 160, 210, 0)')
  ctx.fillStyle = gradient
  ctx.fillRect(0, 0, 128, 128)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.needsUpdate = true
  return texture
}

/**
 * 人物外层柔光：背后一层低透明度蓝青光晕 + 少量上升粒子。
 * 光晕始终在模型后方，避免遮挡橙色脏器、经络和五官。
 */
function addModelAura() {
  modelAuraTexture = makeAuraTexture()
  if (!modelAuraTexture) return

  const auraMaterial = new THREE.SpriteMaterial({
    map: modelAuraTexture,
    color: 0x64e8ff,
    transparent: true,
    opacity: 0.2,
    depthWrite: false,
    depthTest: true,
    blending: THREE.AdditiveBlending,
  })
  modelAura = new THREE.Sprite(auraMaterial)
  modelAura.renderOrder = 0
  modelAura.frustumCulled = false
  scene?.add(modelAura)

  const count = 30
  const positions = new Float32Array(count * 3)
  const states: Array<{ x: number; z: number; y: number; speed: number; phase: number }> = []
  for (let index = 0; index < count; index += 1) {
    const angle = Math.random() * Math.PI * 2
    const radius = 0.68 + Math.random() * 0.34
    const x = Math.cos(angle) * radius
    const z = Math.sin(angle) * radius * 0.56
    const y = Math.random()
    positions[index * 3] = x
    positions[index * 3 + 1] = y
    positions[index * 3 + 2] = z
    states.push({ x, z, y, speed: 0.06 + Math.random() * 0.07, phase: Math.random() * Math.PI * 2 })
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  const material = new THREE.PointsMaterial({
    map: modelAuraTexture,
    color: 0x84efff,
    size: 0.045,
    transparent: true,
    opacity: 0.58,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    alphaTest: 0.02,
    sizeAttenuation: true,
  })
  modelAuraParticles = new THREE.Points(geometry, material)
  modelAuraParticles.frustumCulled = false
  modelAuraParticles.userData.motes = states
  scene?.add(modelAuraParticles)

  setModelAuraVisible(false)
  updateModelAura()
}

function setModelAuraVisible(visible: boolean) {
  if (modelAura) modelAura.visible = visible
  if (modelAuraParticles) modelAuraParticles.visible = visible
}

function updateModelAura() {
  const height = modelDisplayHeight || targetModelHeight()
  const baseY = basePlane?.position.y ?? 0
  if (modelAura) {
    modelAura.position.set(0, baseY + height * 0.52, -0.55)
    modelAura.scale.set(height * 0.76, height * 0.9, 1)
  }
  if (modelAuraParticles) {
    const states = modelAuraParticles.userData.motes as Array<{ y: number }> | undefined
    if (states) {
      for (const state of states) {
        if (state.y < 0 || state.y > 0.96) state.y = Math.random() * 0.84
      }
    }
  }
}

function updateAuraParticles(delta: number) {
  if (!modelAuraParticles || !modelAuraParticles.visible) return
  const height = modelDisplayHeight || targetModelHeight()
  const baseY = basePlane?.position.y ?? 0
  const states = modelAuraParticles.userData.motes as
    | Array<{ x: number; z: number; y: number; speed: number; phase: number }>
    | undefined
  if (!states) return
  const attribute = modelAuraParticles.geometry?.attributes?.position
  if (!attribute) return
  for (let index = 0; index < states.length; index += 1) {
    const state = states[index]
    state.y += state.speed * delta
    if (state.y > 0.96) state.y = 0.02
    const sway = Math.sin(elapsed * 0.7 + state.phase) * 0.018
    attribute.array[index * 3] = state.x + sway
    attribute.array[index * 3 + 1] = baseY + state.y * height
    attribute.array[index * 3 + 2] = state.z
  }
  attribute.needsUpdate = true
}

/**
 * 模型只保留一层很薄的青色菲涅尔壳；主体仍然使用原始 PBR 贴图，
 * 这样既不会出现黑底/灰底矩形，也能在深蓝背景上形成全息边缘光。
 */
function addHoloShell(root: any, sourceMesh: any) {
  const material = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 } },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vView;
      varying vec2 vUv;
      void main() {
        vUv = uv;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vView = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      precision highp float;
      uniform float uTime;
      varying vec3 vNormal;
      varying vec3 vView;
      varying vec2 vUv;
      void main() {
        float rim = pow(1.0 - clamp(dot(normalize(vNormal), normalize(vView)), 0.0, 1.0), 2.6);
        float scanBand = 0.035 * smoothstep(0.035, 0.0, abs(vUv.y - fract(uTime * 0.045)));
        float pulse = 0.84 + 0.16 * sin(uTime * 1.8);
        vec3 color = vec3(0.08, 0.62, 0.78);
        float alpha = (rim * 0.58 + scanBand) * pulse;
        gl_FragColor = vec4(color * (0.75 + rim * 0.9), alpha);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.FrontSide,
  })
  const shell = new THREE.Mesh(sourceMesh.geometry, material)
  shell.position.copy(sourceMesh.position)
  shell.quaternion.copy(sourceMesh.quaternion)
  shell.scale.copy(sourceMesh.scale).multiplyScalar(1.008)
  shell.renderOrder = 2
  shell.frustumCulled = false
  root.add(shell)
  modelShell = shell

  // 第二层更宽的外发光只渲染背面，只在轮廓外侧形成柔和光晕，不覆盖五官和体内结构。
  const haloMaterial = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 } },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vView = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      precision highp float;
      uniform float uTime;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        float edge = 1.0 - clamp(dot(normalize(vNormal), normalize(vView)), 0.0, 1.0);
        float glow = pow(edge, 1.45);
        float pulse = 0.72 + 0.28 * sin(uTime * 1.25);
        gl_FragColor = vec4(vec3(0.12, 0.72, 0.9) * (0.8 + glow), glow * 0.18 * pulse);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.BackSide,
  })
  const halo = new THREE.Mesh(sourceMesh.geometry, haloMaterial)
  halo.position.copy(sourceMesh.position)
  halo.quaternion.copy(sourceMesh.quaternion)
  halo.scale.copy(sourceMesh.scale).multiplyScalar(1.035)
  halo.renderOrder = 1
  halo.frustumCulled = false
  root.add(halo)
  modelHalo = halo
}

/**
 * 隐形器官命中体：跟随模型旋转，尺寸很小，不影响画面；
 * 用于保留原来“点人体器官切换建议”的交互。
 */
function addModelHits(root: any) {
  const hits: Array<{ key: HealthRegionKey; x: number; y: number; r: number }> = [
    { key: 'cardiovascular', x: 220, y: 224, r: 0.065 },
    { key: 'stomach', x: 232, y: 286, r: 0.055 },
    { key: 'metabolic', x: 192, y: 326, r: 0.07 },
    { key: 'immune', x: 200, y: 258, r: 0.11 },
    { key: 'joints', x: 73, y: 327, r: 0.036 },
    { key: 'joints', x: 327, y: 327, r: 0.036 },
    { key: 'joints', x: 43, y: 469, r: 0.036 },
    { key: 'joints', x: 357, y: 469, r: 0.036 },
    { key: 'joints', x: 160, y: 520, r: 0.042 },
    { key: 'joints', x: 240, y: 520, r: 0.042 },
    { key: 'joints', x: 145, y: 650, r: 0.042 },
    { key: 'joints', x: 255, y: 650, r: 0.042 },
  ]
  const geometry = new THREE.SphereGeometry(1, 12, 8)
  const material = new THREE.MeshBasicMaterial({
    transparent: true,
    opacity: 0,
    depthWrite: false,
    colorWrite: false,
  })
  const group = new THREE.Group()
  group.name = 'health-twin-region-hits'
  for (const hit of hits) {
    const mesh = new THREE.Mesh(geometry, material)
    // GLB 原始坐标：Y 为身高，Z 为左右，+X 为正面（模型最终会旋转到面向镜头）。
    mesh.position.set(0.085, 1 - hit.y / 700, ((hit.x - 200) / 400) * 0.56)
    mesh.scale.setScalar(hit.r)
    mesh.userData.region = hit.key
    mesh.frustumCulled = false
    group.add(mesh)
    modelHitMeshes.push(mesh)
  }
  root.add(group)
}

function applyModelTransform() {
  if (!modelGroup || !basePlane) return
  // 旋转中心就是底座中心轴线：只绕 Y 轴转，不倾斜、不平移、不缩放。
  modelGroup.position.set(0, basePlane.position.y, 0)
  modelGroup.rotation.set(0, MODEL_BASE_YAW + modelYaw.value, 0)
  modelGroup.scale.setScalar(1)
}

function loadModel() {
  if (!scene || disposed) return
  const sequence = ++modelLoadSeq
  disposeModel()
  modelState.value = 'loading'
  modelProgress.value = 0
  modelError.value = ''

  const loader = new GLTFLoader()
  loader.load(
    MODEL_URL,
    (gltf: any) => {
      if (disposed || sequence !== modelLoadSeq) {
        disposeObject3D(gltf.scene)
        return
      }
      const root = gltf.scene
      const box = new THREE.Box3().setFromObject(root)
      const size = box.getSize(new THREE.Vector3())
      const center = box.getCenter(new THREE.Vector3())
      modelBaseMetrics = {
        minY: box.min.y,
        centerX: center.x,
        centerZ: center.z,
        sizeY: size.y,
      }

      let sourceMesh: any = null
      root.traverse((object: any) => {
        if (!object.isMesh || !object.material) return
        sourceMesh = sourceMesh || object
        const materials = Array.isArray(object.material) ? object.material : [object.material]
        for (const material of materials) {
          if (material.map) {
            material.map.colorSpace = THREE.SRGBColorSpace
            material.map.anisotropy = Math.min(8, renderer?.capabilities?.getMaxAnisotropy?.() || 1)
          }
          material.transparent = true
          material.opacity = 0.94
          material.depthWrite = true
          material.side = THREE.DoubleSide
          material.roughness = 0.54
          material.metalness = 0.04
          material.color?.set?.('#e4f5f6')
          // 暖色自发光只抬亮贴图里偏橙黄的脏器/组织，不把整个模型洗成青色。
          material.emissive = new THREE.Color('#452113')
          material.emissiveMap = material.map || null
          material.emissiveIntensity = 0.9
          material.needsUpdate = true
        }
      })
      if (sourceMesh) addHoloShell(root, sourceMesh)
      addModelHits(root)

      modelRoot = root
      const group = new THREE.Group()
      group.rotation.order = 'YXZ'
      group.add(root)
      scene.add(group)
      modelGroup = group
      fitModelToViewport()
      applyModelTransform()
      setModelAuraVisible(true)
      modelState.value = 'ready'
      modelProgress.value = 1
      // 等绿色圆弧完成布局后再贴合一次，避免首帧拿到 0 尺寸。
      window.requestAnimationFrame(() => {
        if (!disposed && modelRoot === root) {
          fitModelToViewport()
          applyModelTransform()
        }
      })
    },
    (event: any) => {
      if (sequence !== modelLoadSeq) return
      if (event?.total) modelProgress.value = Math.min(0.98, event.loaded / event.total)
    },
    (error: any) => {
      if (disposed || sequence !== modelLoadSeq) return
      modelState.value = 'error'
      modelError.value = '模型文件无法加载，请检查网络或资源路径后重试。'
      setModelAuraVisible(false)
      console.warn('[health-twin] 3D 人体模型加载失败，保留全息底座。', error)
    },
  )
}

function retryModel() {
  if (disposed || !scene) return
  loadModel()
}

function pickRegion(event: PointerEvent) {
  if (!camera || !renderer || modelState.value !== 'ready' || !modelHitMeshes.length) return null
  const rect = renderer.domElement.getBoundingClientRect()
  if (!rect.width || !rect.height) return null
  pointerVector.set(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1,
  )
  raycaster.setFromCamera(pointerVector, camera)
  const intersections = raycaster.intersectObjects(modelHitMeshes, false)
  // 免疫护盾的命中体覆盖胸腹，优先级放到最后，避免盖住心脏/胃部/代谢。
  const priority: HealthRegionKey[] = ['cardiovascular', 'stomach', 'metabolic', 'joints', 'immune']
  for (const key of priority) {
    if (intersections.some((hit: any) => (hit.object as any).userData.region === key)) return key
  }
  return null
}

function beginDrag(event: PointerEvent) {
  if (event.button !== 0 || modelState.value !== 'ready') return
  const target = event.target as HTMLElement | null
  if (target?.closest('button')) return
  pointerId = event.pointerId
  dragStartX = event.clientX
  dragStartY = event.clientY
  dragStartYaw = modelYaw.value
  dragMoved = false
  dragging.value = true
  window.addEventListener('pointermove', moveDrag)
  window.addEventListener('pointerup', endDrag)
  window.addEventListener('pointercancel', endDrag)
}

function moveDrag(event: PointerEvent) {
  if (pointerId === null || event.pointerId !== pointerId) return
  const dx = event.clientX - dragStartX
  const dy = event.clientY - dragStartY
  if (Math.abs(dx) + Math.abs(dy) > 4) dragMoved = true
  if (!dragMoved) return
  // 只允许绕 Y 轴左右转；垂直拖动不再改变俯仰角。
  modelYaw.value = clamp(dragStartYaw + dx * 0.007, -MODEL_YAW_LIMIT, MODEL_YAW_LIMIT)
}

function endDrag(event?: PointerEvent) {
  if (event && pointerId !== null && event.pointerId !== pointerId) return
  if (dragMoved) suppressClickUntil = performance.now() + 180
  pointerId = null
  dragging.value = false
  window.removeEventListener('pointermove', moveDrag)
  window.removeEventListener('pointerup', endDrag)
  window.removeEventListener('pointercancel', endDrag)
}

function onPointerMove(event: PointerEvent) {
  if (pointerId !== null) {
    moveDrag(event)
    return
  }
  const next = pickRegion(event)
  if (next !== hoveredRegion) {
    hoveredRegion = next
    hoverRegion(next)
  }
}

function onPointerLeave() {
  if (hoveredRegion) {
    hoveredRegion = null
    hoverRegion(null)
  }
}

function onStageClick(event: MouseEvent) {
  if (performance.now() < suppressClickUntil) return
  const key = pickRegion(event as PointerEvent)
  if (key) chooseRegion(key)
}

function resetModelView() {
  modelYaw.value = 0
}

function buildScene() {
  if (!host.value) return
  const width = Math.max(1, host.value.clientWidth)
  const height = Math.max(1, host.value.clientHeight)
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 40)
  camera.position.set(0, 0.28, CAMERA_Z)
  camera.lookAt(0, BASE_TARGET_Y, 0)

  renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: true,
    powerPreference: 'high-performance',
  })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.8))
  renderer.setSize(width, height, false)
  renderer.setClearColor(0x000000, 0)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  host.value.appendChild(renderer.domElement)
  const canvasElement = renderer.domElement as HTMLCanvasElement
  canvas = canvasElement
  canvasElement.setAttribute('aria-hidden', 'true')
  canvasElement.addEventListener('webglcontextlost', onContextLost, false)

  const geometry = new THREE.PlaneGeometry(3.6, 3.6, 1, 1)
  const material = makeBaseMaterial()
  basePlane = new THREE.Mesh(geometry, material)
  basePlane.rotation.x = -Math.PI / 2
  scene.add(basePlane)

  particles = makeParticles()
  scene.add(particles)

  // 模型需要真实光照；底色仍然由透明 WebGL 画布和深蓝舞台提供。
  scene.add(new THREE.AmbientLight(0x9ed9e4, 1.75))
  const keyLight = new THREE.DirectionalLight(0xdcf9ff, 3.15)
  keyLight.position.set(3.4, 5.2, 5.5)
  scene.add(keyLight)
  const rimLight = new THREE.DirectionalLight(0x59c9df, 1.35)
  rimLight.position.set(-4.2, 2.4, 3.4)
  scene.add(rimLight)
  const frontFill = new THREE.PointLight(0x8fe8ff, 3.0, 6.5, 2)
  frontFill.position.set(0, 2.2, 2.7)
  scene.add(frontFill)
  const organWarmth = new THREE.PointLight(0xffa35e, 4.2, 1.9, 2)
  organWarmth.position.set(0.12, 0.55, 0.85)
  scene.add(organWarmth)

  updateBaseY()
  addModelAura()
  loadModel()
}

function onContextLost(event: Event) {
  event.preventDefault()
  webgl.value = false
}

function resize() {
  if (!host.value || !renderer || !camera) return
  const width = Math.max(1, host.value.clientWidth)
  const height = Math.max(1, host.value.clientHeight)
  renderer.setSize(width, height, false)
  camera.aspect = width / height
  camera.updateProjectionMatrix()
  updateBaseY()
  // 窗口变化时重新贴合绿圈，但不做鼠标滚轮缩放。
  fitModelToViewport()
  applyModelTransform()
  updateModelAura()
}

function startLoop() {
  if (running || disposed || !renderer || !visible || document.hidden) return
  running = true
  lastFrame = performance.now()
  raf = window.requestAnimationFrame(tick)
}

function stopLoop() {
  running = false
  window.cancelAnimationFrame(raf)
  raf = 0
}

function tick(now: number) {
  if (!running || !renderer || disposed) return
  raf = window.requestAnimationFrame(tick)
  const delta = Math.min(0.05, (now - lastFrame) / 1000)
  lastFrame = now
  elapsed += delta

  const material = basePlane?.material
  if (material?.uniforms) {
    material.uniforms.uTime.value = elapsed
    material.uniforms.uScan.value = clamp((scanBoostUntil - now) / 2400, 0, 1)
  }
  if (particles?.material?.uniforms) {
    particles.material.uniforms.uTime.value = elapsed
  }
  if (modelGroup) {
    applyModelTransform()
  }
  if (modelShell?.material?.uniforms?.uTime) {
    modelShell.material.uniforms.uTime.value = elapsed
  }
  if (modelHalo?.material?.uniforms?.uTime) {
    modelHalo.material.uniforms.uTime.value = elapsed
  }
  updateAuraParticles(delta)
  renderer.render(scene, camera)
}

function cleanup() {
  stopLoop()
  modelLoadSeq += 1
  resizeObserver?.disconnect()
  resizeObserver = null
  visibilityObserver?.disconnect()
  visibilityObserver = null
  document.removeEventListener('visibilitychange', onVisibilityChange)
  canvas?.removeEventListener('webglcontextlost', onContextLost)
  if (scene) {
    scene.traverse((object: any) => {
      if (object.geometry?.dispose) object.geometry.dispose()
      const materials = Array.isArray(object.material) ? object.material : [object.material]
      for (const item of materials) {
        item?.map?.dispose?.()
        if (item?.emissiveMap && item.emissiveMap !== item.map) item.emissiveMap.dispose?.()
        if (item?.dispose) item.dispose()
      }
    })
  }
  modelGroup = null
  modelRoot = null
  modelShell = null
  modelHalo = null
  modelAura = null
  modelAuraParticles = null
  modelAuraTexture = null
  modelBaseMetrics = null
  modelDisplayHeight = 0
  modelHitMeshes = []
  pointerId = null
  hoveredRegion = null
  window.removeEventListener('pointermove', moveDrag)
  window.removeEventListener('pointerup', endDrag)
  window.removeEventListener('pointercancel', endDrag)
  if (renderer) {
    renderer.dispose()
    if (typeof renderer.forceContextLoss === 'function') renderer.forceContextLoss()
    renderer.domElement?.remove()
  }
  if (canvas && canvas.parentElement) canvas.parentElement.removeChild(canvas)
  renderer = null
  scene = null
  camera = null
  basePlane = null
  particles = null
  canvas = null
  disposed = true
}

function onVisibilityChange() {
  if (document.hidden) stopLoop()
  else startLoop()
}

async function init() {
  if (!webgl.value || disposed) return
  await nextTick()
  try {
    buildScene()
    if (!host.value || !renderer) return
    resizeObserver = new ResizeObserver(resize)
    resizeObserver.observe(host.value)
    visibilityObserver = new IntersectionObserver(
      (entries) => {
        visible = entries.some((entry) => entry.isIntersecting)
        if (visible) startLoop()
        else stopLoop()
      },
      { threshold: 0.02 },
    )
    visibilityObserver.observe(host.value)
    document.addEventListener('visibilitychange', onVisibilityChange)
    startLoop()
  } catch (error) {
    console.warn('[health-twin] 全息底座初始化失败，已降级为 2D 医学人体。', error)
    cleanup()
    webgl.value = false
  }
}

watch(
  () => props.scanTick,
  (tickValue) => {
    if (tickValue) scanBoostUntil = performance.now() + 2400
  },
)

watch(webgl, (value) => {
  if (!value) {
    cleanup()
  }
})

watch(
  () => props.force2d,
  (force) => {
    if (force) {
      if (webgl.value) webgl.value = false
      return
    }
    if (typeof document === 'undefined' || webgl.value || !supportsWebGL()) return
    // 从移动端/2D 模式回到宽屏时重新挂载全息底座。
    disposed = false
    webgl.value = true
    void nextTick(() => init())
  },
)

onMounted(() => {
  if (webgl.value) void init()
})

onBeforeUnmount(() => {
  cleanup()
})
</script>

<template>
  <HealthTwin2D
    v-if="!webgl"
    :conditions="conditions"
    :goals="goals"
    :allergies="allergies"
    :notes="notes"
    :weather="weather"
    :inventory="inventory"
    :today-calories="todayCalories"
    :scan-tick="scanTick"
    :ai-tip="aiTip"
    :ai-tip-loading="aiTipLoading"
    @select="emit('select', $event)"
    @ask-chef="emit('ask-chef', $event)"
    @go-plan="emit('go-plan')"
  >
    <template #top-actions="slotProps">
      <slot name="top-actions" v-bind="slotProps" />
    </template>
    <template #controls="slotProps">
      <slot name="controls" v-bind="slotProps" />
    </template>
  </HealthTwin2D>
  <HealthTwinDashboard
    v-else
    ref="dashboardRef"
    :conditions="conditions"
    :goals="goals"
    :allergies="allergies"
    :notes="notes"
    :weather="weather"
    :inventory="inventory"
    :today-calories="todayCalories"
    :scan-tick="scanTick"
    :ai-tip="aiTip"
    :ai-tip-loading="aiTipLoading"
    @select="emit('select', $event)"
    @ask-chef="emit('ask-chef', $event)"
    @go-plan="emit('go-plan')"
  >
    <template #top-actions="slotProps">
      <slot name="top-actions" v-bind="slotProps" />
    </template>
    <template #controls="slotProps">
      <slot name="controls" v-bind="slotProps" />
    </template>
    <template #visual>
      <div
        class="health-twin-3d-stage"
        :class="{ 'is-dragging': dragging }"
        @pointerdown="beginDrag"
        @pointermove="onPointerMove"
        @pointerleave="onPointerLeave"
        @click="onStageClick"
        @dblclick="resetModelView"
      >
        <div ref="host" class="health-twin-base3d" aria-hidden="true" />
        <div v-if="modelState === 'loading'" class="health-twin-model-status" role="status" aria-live="polite">
          <i class="health-twin-model-spinner" aria-hidden="true" />
          <span>正在载入 3D 人体模型{{ modelProgress > 0 ? ` · ${Math.round(modelProgress * 100)}%` : '…' }}</span>
        </div>
        <div v-else-if="modelState === 'error'" class="health-twin-model-status is-error" role="alert">
          <strong>3D 人体模型加载失败</strong>
          <span>{{ modelError || '请检查模型资源后重试。' }}</span>
          <button type="button" class="health-twin-model-retry" @pointerdown.stop @click.stop="retryModel">重试</button>
        </div>
      </div>
    </template>
  </HealthTwinDashboard>
</template>

<style scoped>
.health-twin-3d-stage {
  position: absolute;
  inset: 0;
  overflow: hidden;
  cursor: grab;
  /* 只接管水平旋转，垂直手势仍交给页面滚动；滚轮不再绑定缩放。 */
  touch-action: pan-y;
  user-select: none;
  -webkit-user-select: none;
}

.health-twin-3d-stage.is-dragging {
  cursor: grabbing;
}

.health-twin-base3d {
  position: absolute;
  inset: 0;
  z-index: 0;
  pointer-events: none;
}

.health-twin-base3d :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
}

.health-twin-model-status {
  position: absolute;
  left: 50%;
  top: 52%;
  z-index: 4;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  max-width: min(360px, 78%);
  padding: 11px 18px;
  border: 1px solid rgba(112, 211, 230, 0.22);
  border-radius: 10px;
  background: rgba(4, 22, 36, 0.74);
  box-shadow: 0 0 26px rgba(38, 164, 191, 0.14), inset 0 0 20px rgba(33, 129, 151, 0.08);
  color: rgba(204, 241, 248, 0.9);
  font-size: 12px;
  letter-spacing: 0.06em;
  text-align: center;
  pointer-events: none;
  transform: translate(-50%, -50%);
  backdrop-filter: blur(5px);
}

.health-twin-model-status.is-error {
  gap: 5px;
  border-color: rgba(233, 163, 82, 0.34);
  color: #f0d5ad;
}

.health-twin-model-status strong {
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.health-twin-model-status span {
  color: rgba(190, 226, 233, 0.72);
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.health-twin-model-status.is-error span {
  color: rgba(232, 199, 154, 0.72);
}

.health-twin-model-spinner {
  width: 17px;
  height: 17px;
  border: 1.5px solid rgba(125, 220, 238, 0.18);
  border-top-color: rgba(135, 232, 250, 0.86);
  border-radius: 50%;
  animation: health-twin-model-spin 0.9s linear infinite;
}

.health-twin-model-retry {
  margin-top: 2px;
  padding: 4px 14px;
  border: 1px solid rgba(127, 218, 235, 0.32);
  border-radius: 999px;
  background: rgba(17, 77, 94, 0.55);
  color: #c9f1f8;
  font-size: 11px;
  letter-spacing: 0.08em;
  cursor: pointer;
  pointer-events: auto;
}

.health-twin-model-retry:hover {
  border-color: rgba(157, 238, 251, 0.6);
  background: rgba(25, 108, 128, 0.62);
}

@keyframes health-twin-model-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
