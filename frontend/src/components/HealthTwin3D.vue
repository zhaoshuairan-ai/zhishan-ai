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
let accentGroup: any = null
let holoMaterials: any[] = []
let heartGlow: any = null
let heartRing: any = null
let heartLine: any = null
let stomachGlow: any = null
let metabolicNode: any = null
let jointMotes: any[] = []
let allergyMotes: any[] = []
let allergyGroup: any = null
let headRim: any = null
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
  syncAccentScale()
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
  accentGroup = null
  holoMaterials = []
  heartGlow = null
  heartRing = null
  heartLine = null
  stomachGlow = null
  metabolicNode = null
  jointMotes = []
  allergyMotes = []
  allergyGroup = null
  headRim = null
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
 * 光晕始终在模型后方，避免遮挡少量热区光晕和头部面罩。
 */
function addModelAura() {
  modelAuraTexture = makeAuraTexture()
  if (!modelAuraTexture) return

  const auraMaterial = new THREE.SpriteMaterial({
    map: modelAuraTexture,
    color: 0x58dcff,
    transparent: true,
    opacity: 0.15,
    depthWrite: false,
    depthTest: true,
    blending: THREE.AdditiveBlending,
  })
  modelAura = new THREE.Sprite(auraMaterial)
  modelAura.renderOrder = 0
  modelAura.frustumCulled = false
  scene?.add(modelAura)

  const count = 46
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

/* -------------------------------------------------------------------------
 * 青蓝玻璃全息人体
 * 原始 GLB 只有一张“解剖贴图”，黄红肌肉/脏器都来自贴图。
 * 这里直接丢弃贴图，用自定义 Shader 重绘成低饱和青蓝玻璃；
 * 热区不再依赖贴图，而是用少量独立柔光 Sprite/细线叠加。
 * ---------------------------------------------------------------------- */

function makeSoftGlowTexture() {
  if (typeof document === 'undefined') return null
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 128
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64)
  gradient.addColorStop(0, 'rgba(255, 255, 255, 0.96)')
  gradient.addColorStop(0.18, 'rgba(255, 255, 255, 0.72)')
  gradient.addColorStop(0.48, 'rgba(255, 255, 255, 0.18)')
  gradient.addColorStop(1, 'rgba(255, 255, 255, 0)')
  ctx.fillStyle = gradient
  ctx.fillRect(0, 0, 128, 128)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.needsUpdate = true
  return texture
}

function registerHoloMaterial(material: any) {
  holoMaterials.push(material)
  return material
}

function makeBodyMaterial() {
  return registerHoloMaterial(
    new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 },
        uDeep: { value: new THREE.Color('#031826') },
        uCyan: { value: new THREE.Color('#44dcff') },
      },
      vertexShader: `
        varying vec3 vNormal;
        varying vec3 vView;
        varying vec3 vLocal;
        void main() {
          vLocal = position;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vNormal = normalize(normalMatrix * normal);
          vView = normalize(-mv.xyz);
          gl_Position = projectionMatrix * mv;
        }
      `,
      fragmentShader: `
        precision highp float;
        uniform float uTime;
        uniform vec3 uDeep;
        uniform vec3 uCyan;
        varying vec3 vNormal;
        varying vec3 vView;
        varying vec3 vLocal;

        void main() {
          float ndv = abs(dot(normalize(vNormal), normalize(vView)));
          float rim = pow(1.0 - clamp(ndv, 0.0, 1.0), 2.15);
          // 极细扫描线：只做一层很淡的呼吸光，不产生肌肉噪点。
          float scanPhase = fract(vLocal.y * 21.0 - uTime * 0.14);
          float scan = 1.0 - smoothstep(0.0, 0.032, abs(scanPhase - 0.5));
          float lowerCool = smoothstep(0.0, 0.34, vLocal.y);
          vec3 color = mix(uDeep, uCyan, clamp(rim * 1.05 + scan * 0.08, 0.0, 1.0));
          color += uCyan * lowerCool * 0.018;
          float alpha = 0.135 + rim * 0.33 + scan * 0.032;
          gl_FragColor = vec4(color, alpha);
        }
      `,
      transparent: true,
      depthWrite: false,
      depthTest: true,
      side: THREE.DoubleSide,
      blending: THREE.NormalBlending,
    }),
  )
}

function makeHeadMaterial() {
  return registerHoloMaterial(
    new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 } },
      vertexShader: `
        varying vec3 vNormal;
        varying vec3 vView;
        varying vec3 vLocal;
        void main() {
          vLocal = position;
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
        varying vec3 vLocal;
        void main() {
          float ndv = abs(dot(normalize(vNormal), normalize(vView)));
          float rim = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.75);
          float visor = smoothstep(0.35, 0.82, vLocal.x) * (1.0 - smoothstep(0.48, 0.82, abs(vLocal.y)));
          float band = 1.0 - smoothstep(0.0, 0.055, abs(fract(vLocal.y * 8.0 - uTime * 0.07) - 0.5));
          vec3 deep = vec3(0.025, 0.13, 0.22);
          vec3 cyan = vec3(0.22, 0.82, 1.0);
          vec3 color = mix(deep, cyan, clamp(rim * 0.95 + visor * 0.12 + band * 0.05, 0.0, 1.0));
          float alpha = 0.3 + rim * 0.34 + visor * 0.06 + band * 0.02;
          gl_FragColor = vec4(color, alpha);
        }
      `,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.NormalBlending,
    }),
  )
}

function makeHeadGlowMaterial() {
  return registerHoloMaterial(
    new THREE.ShaderMaterial({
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
          float edge = 1.0 - clamp(abs(dot(normalize(vNormal), normalize(vView))), 0.0, 1.0);
          float glow = pow(edge, 1.5);
          float pulse = 0.82 + 0.18 * sin(uTime * 1.4);
          gl_FragColor = vec4(vec3(0.16, 0.72, 1.0) * (0.9 + glow), glow * 0.22 * pulse);
        }
      `,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.BackSide,
    }),
  )
}

function addGlowSprite(
  parent: any,
  texture: any,
  color: number,
  position: [number, number, number],
  size: number,
  opacity: number,
) {
  const material = new THREE.SpriteMaterial({
    map: texture,
    color,
    transparent: true,
    opacity,
    depthWrite: false,
    // 热区属于 HUD 表达，始终浮在玻璃人体表面，避免被透明人体深度遮掉。
    depthTest: false,
    // 热区使用普通混合，避免红/橙叠在青蓝人体上被加色洗成灰白。
    blending: THREE.NormalBlending,
  })
  const sprite = new THREE.Sprite(material)
  sprite.position.set(...position)
  sprite.scale.set(size, size, 1)
  sprite.renderOrder = 5
  parent.add(sprite)
  return sprite
}

function hasAllergyShield() {
  return props.allergies.some((item) => String(item || '').trim().length > 0)
}

function buildHologramAccents(root: any) {
  const group = new THREE.Group()
  group.name = 'health-twin-hologram-accents'
  accentGroup = group
  root.add(group)

  const glowTexture = makeSoftGlowTexture()
  if (!glowTexture) return

  // 头部：光滑的青色面罩 + 一圈很细的轮廓光，彻底盖掉骷髅眼窝/牙齿等贴图细节。
  const head = new THREE.Group()
  head.position.set(0.012, 0.895, 0)
  group.add(head)

  const maskGeometry = new THREE.SphereGeometry(1, 64, 48)
  const mask = new THREE.Mesh(maskGeometry, makeHeadMaterial())
  mask.scale.set(0.078, 0.104, 0.071)
  mask.renderOrder = 4
  head.add(mask)

  headRim = new THREE.Mesh(maskGeometry, makeHeadGlowMaterial())
  headRim.scale.set(0.082, 0.109, 0.075)
  headRim.renderOrder = 3
  head.add(headRim)

  // 面罩前脸只给一层柔光，不画眼睛/嘴，避免任何“人脸恐怖谷”。
  const visor = new THREE.Mesh(
    new THREE.SphereGeometry(1, 48, 32),
    new THREE.MeshBasicMaterial({
      color: 0x57ddff,
      transparent: true,
      opacity: 0.1,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    }),
  )
  visor.position.set(0.064, 0.004, 0)
  visor.scale.set(0.009, 0.072, 0.056)
  visor.renderOrder = 5
  head.add(visor)

  // 极细椭圆面罩轮廓，只做“全息显示面”的边界，不形成五官。
  const faceRingPoints: any[] = []
  for (let index = 0; index < 64; index += 1) {
    const angle = (index / 64) * Math.PI * 2
    faceRingPoints.push(
      new THREE.Vector3(
        0.078,
        0.004 + Math.cos(angle) * 0.071,
        Math.sin(angle) * 0.052,
      ),
    )
  }
  const faceRing = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(faceRingPoints),
    new THREE.LineBasicMaterial({
      color: 0x83ecff,
      transparent: true,
      opacity: 0.34,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    }),
  )
  faceRing.renderOrder = 6
  head.add(faceRing)

  // 心脏：一小团红/琥珀柔光 + 细线环 + 极小心电折线。
  heartGlow = addGlowSprite(group, glowTexture, 0xff4f4d, [0.116, 0.682, 0.018], 0.086, 0.58)
  heartRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.043, 0.0022, 8, 48),
    new THREE.MeshBasicMaterial({
      color: 0xff9a74,
      transparent: true,
      opacity: 0.78,
      depthWrite: false,
      blending: THREE.NormalBlending,
    }),
  )
  heartRing.position.set(0.12, 0.682, 0.018)
  heartRing.rotation.y = Math.PI / 2
  heartRing.renderOrder = 5
  group.add(heartRing)

  const ecgPoints: any[] = []
  const ecgShape = [0, 0, 0.004, -0.004, 0.016, -0.011, 0.004, 0.002, 0.006, 0, 0]
  for (let index = 0; index < 48; index += 1) {
    const progress = index / 47
    const shapeIndex = Math.min(ecgShape.length - 1, Math.floor(progress * ecgShape.length))
    ecgPoints.push(
      new THREE.Vector3(
        0.124,
        0.664 + (ecgShape[shapeIndex] || 0) * 1.8,
        -0.045 + progress * 0.09,
      ),
    )
  }
  heartLine = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(ecgPoints),
    new THREE.LineBasicMaterial({
      color: 0xffb08e,
      transparent: true,
      opacity: 0.82,
      depthWrite: false,
      blending: THREE.NormalBlending,
    }),
  )
  heartLine.renderOrder = 6
  group.add(heartLine)

  // 胃部：只有一小点橙色光晕，不铺满腹腔。
  stomachGlow = addGlowSprite(group, glowTexture, 0xff9a3d, [0.112, 0.585, 0.044], 0.062, 0.36)

  // 腹部代谢核心：小金色节点 + 很细的能量光点。
  const metabolicGeometry = new THREE.SphereGeometry(0.0075, 16, 12)
  metabolicNode = new THREE.Mesh(
    metabolicGeometry,
    new THREE.MeshBasicMaterial({
      color: 0xffcf68,
      transparent: true,
      opacity: 0.96,
      depthWrite: false,
      blending: THREE.NormalBlending,
    }),
  )
  metabolicNode.position.set(0.112, 0.525, -0.008)
  metabolicNode.renderOrder = 6
  group.add(metabolicNode)
  addGlowSprite(group, glowTexture, 0xffc04f, [0.112, 0.525, -0.008], 0.046, 0.3)

  // 膝/踝：紫红小粒子，只在关节位置点一下。
  const jointPositions: Array<[number, number, number]> = [
    [0.092, 0.278, 0.076],
    [0.092, 0.278, -0.076],
    [0.086, 0.075, 0.062],
    [0.086, 0.075, -0.062],
  ]
  for (const position of jointPositions) {
    const mote = addGlowSprite(group, glowTexture, 0xbf72ff, position, 0.022, 0.72)
    jointMotes.push(mote)
  }

  // 过敏护盾：只在胸腹外圈撒少量红色粒子，绝不进入头部区域。
  allergyGroup = new THREE.Group()
  allergyGroup.visible = hasAllergyShield()
  group.add(allergyGroup)

  for (let index = 0; index < 20; index += 1) {
    const angle = (index / 20) * Math.PI * 2
    const position: [number, number, number] = [
      0.098 + Math.cos(angle * 2) * 0.014,
      0.6 + Math.sin(angle) * 0.135,
      Math.cos(angle) * 0.265,
    ]
    const mote = addGlowSprite(allergyGroup, glowTexture, 0xff4f63, position, 0.016, 0.62)
    allergyMotes.push(mote)
  }

  // 护盾粒子外圈再加一条断续的红色细弧，强调“过敏防线”但不填色。
  const shieldPoints: any[] = []
  for (let index = 0; index < 72; index += 1) {
    const angle = (index / 72) * Math.PI * 2
    shieldPoints.push(
      new THREE.Vector3(
         0.088,
        0.6 + Math.sin(angle) * 0.145,
        Math.cos(angle) * 0.27,
      ),
    )
  }
  const shieldArc = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(shieldPoints),
    new THREE.LineBasicMaterial({
      color: 0xff5c6d,
      transparent: true,
      opacity: 0.26,
      depthWrite: false,
      blending: THREE.NormalBlending,
    }),
  )
  shieldArc.renderOrder = 5
  allergyGroup.add(shieldArc)

  group.scale.setScalar(modelDisplayHeight || targetModelHeight())
}

function syncAccentScale() {
  if (accentGroup) accentGroup.scale.setScalar(modelDisplayHeight || targetModelHeight())
}

function applyHologramMaterial(root: any) {
  const bodyMaterial = makeBodyMaterial()
  root.traverse((object: any) => {
    if (!object.isMesh || !object.material) return
    const materials = Array.isArray(object.material) ? object.material : [object.material]
    for (const material of materials) {
      material?.map?.dispose?.()
      if (material?.emissiveMap && material.emissiveMap !== material.map) material.emissiveMap.dispose?.()
      material?.dispose?.()
    }
    object.material = bodyMaterial
    object.renderOrder = 2
    object.frustumCulled = false
  })
}

function animateHologramAccents() {
  const pulse = 0.5 + 0.5 * Math.sin(elapsed * 2.2)
  if (heartGlow) {
    const material = heartGlow.material
    if (material) material.opacity = 0.44 + pulse * 0.2
    const size = 0.084 + pulse * 0.012
    heartGlow.scale.set(size, size, 1)
  }
  if (heartRing) {
    const scale = 1 + pulse * 0.08
    heartRing.scale.set(scale, scale, 1)
    if (heartRing.material) heartRing.material.opacity = 0.58 + pulse * 0.2
  }
  if (heartLine?.material) {
    heartLine.material.opacity = 0.58 + pulse * 0.24
  }
  if (stomachGlow?.material) {
    stomachGlow.material.opacity = 0.28 + pulse * 0.12
  }
  if (metabolicNode?.material) {
    metabolicNode.material.opacity = 0.68 + pulse * 0.26
  }
  const jointPulse = 0.52 + 0.26 * (0.5 + 0.5 * Math.sin(elapsed * 2.8 + 1.2))
  for (const mote of jointMotes) {
    if (mote.material) mote.material.opacity = jointPulse
  }
  const allergyPulse = 0.42 + 0.2 * (0.5 + 0.5 * Math.sin(elapsed * 1.4))
  for (const mote of allergyMotes) {
    if (mote.material) mote.material.opacity = allergyPulse
  }
}

/**
 * 在玻璃人体外再叠一层很薄的青色菲涅尔边缘光。
 * 只勾轮廓，不覆盖胸腹内部，避免把青蓝人体重新洗成暖色。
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
        vec3 color = vec3(0.1, 0.7, 0.92);
        float alpha = (rim * 0.42 + scanBand * 0.7) * pulse;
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
  shell.renderOrder = 3
  shell.frustumCulled = false
  root.add(shell)
  modelShell = shell

  // 第二层更宽的外发光只渲染背面，只在轮廓外侧形成柔和光晕，不覆盖面罩和少量热区。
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
        if (object.isMesh && object.material && !sourceMesh) sourceMesh = object
      })
      // 不再使用解剖贴图；全身统一重绘为青蓝透明玻璃材质。
      applyHologramMaterial(root)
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
      buildHologramAccents(group)
      syncAccentScale()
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
  // 全身只保留冷色补光；红/橙/金只由热区 Sprite 局部表达。
  const chestFill = new THREE.PointLight(0x3fcfff, 1.8, 3.2, 2)
  chestFill.position.set(0.3, 0.8, 1.2)
  scene.add(chestFill)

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
  for (const material of holoMaterials) {
    if (material?.uniforms?.uTime) material.uniforms.uTime.value = elapsed
  }
  animateHologramAccents()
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
  accentGroup = null
  holoMaterials = []
  heartGlow = null
  heartRing = null
  heartLine = null
  stomachGlow = null
  metabolicNode = null
  jointMotes = []
  allergyMotes = []
  allergyGroup = null
  headRim = null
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

watch(
  () => props.allergies,
  () => {
    if (allergyGroup) allergyGroup.visible = hasAllergyShield()
  },
  { deep: true },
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
