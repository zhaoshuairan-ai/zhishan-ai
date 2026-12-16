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
    advice: '高血压 / 高血脂：优先控盐、减少油炸与饱和脂肪，增加蔬菜、全谷物和优质蛋白。',
    color: '#ef7d70',
  },
  metabolic: {
    key: 'metabolic',
    label: '代谢核心',
    icon: '◉',
    advice: '糖尿病 / 控糖：控制添加糖与精制碳水，主食粗细搭配，关注餐后血糖与总能量。',
    color: '#e6b95d',
  },
  joints: {
    key: 'joints',
    label: '关节粒子',
    icon: '✦',
    advice: '痛风 / 高尿酸：减少高嘌呤海鲜、动物内脏和浓肉汤，保证饮水，避免酒精。',
    color: '#7eb9f1',
  },
  stomach: {
    key: 'stomach',
    label: '胃部区域',
    icon: '◌',
    advice: '胃炎 / 胃病：少食多餐，避免过辣、过冷、浓茶咖啡与空腹刺激，晚餐不宜过饱。',
    color: '#9a8de2',
  },
  immune: {
    key: 'immune',
    label: '免疫护盾',
    icon: '⬡',
    advice: '过敏原拦截：配料或餐盘命中海鲜、虾、花生等过敏原时，先查看完整配料表并避免误食。',
    color: '#e88379',
  },
}

const shell = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const webgl = ref(true)
const fullscreen = ref(false)
const hover = ref<RegionInfo | null>(null)
const selectedKey = ref<RegionKey>('cardiovascular')
let scanVisible = false
let scanUntil = 0

const regionList = computed(() => (Object.keys(REGIONS) as RegionKey[]).map((key) => REGIONS[key]))

const active = computed(() => ({
  cardiovascular: props.conditions.some((item) => ['hypertension', 'hyperlipidemia', '高血脂', '高血压'].includes(item)),
  metabolic: props.conditions.some((item) => ['diabetes', '糖尿病', '控糖'].includes(item)) || props.goals.includes('low_sugar'),
  joints: props.conditions.some((item) => ['gout', '痛风', '高尿酸'].includes(item)),
  stomach: props.conditions.some((item) => ['gastritis', '胃炎', '胃病'].includes(item)),
  immune: props.allergies.length > 0,
}))

const ratios = computed(() => {
  const goals = props.goals
  if (goals.includes('high_protein')) return { carbs: 30, protein: 40, fat: 15, veggie: 15 }
  if (goals.includes('low_sugar')) return { carbs: 25, protein: 30, fat: 20, veggie: 25 }
  if (goals.includes('weight_loss')) return { carbs: 28, protein: 34, fat: 18, veggie: 20 }
  return { carbs: 42, protein: 24, fat: 14, veggie: 20 }
})

const selectedInfo = computed(() => REGIONS[selectedKey.value])
const riskLabels = computed(() => regionList.value.filter((item) => active.value[item.key]))

let renderer: any = null
let scene: any = null
let camera: any = null
let controls: any = null
let raf = 0
let resizeObserver: ResizeObserver | null = null
let visibilityObserver: IntersectionObserver | null = null
let visible = true
let bodyGroup: any = null
let plateGroup: any = null
let plateParts: Record<string, any> = {}
let shield: any = null
let scanRing: any = null
let regionMeshes: Record<RegionKey, any[]> = {
  cardiovascular: [],
  metabolic: [],
  joints: [],
  stomach: [],
  immune: [],
}
let interactive: any[] = []
let cleanupListeners: Array<() => void> = []
let lastPointer = { x: 0, y: 0 }
const clock = { start: 0 }

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function makeMat(color: number, opacity = 1, emissive = 0x000000) {
  return new THREE.MeshStandardMaterial({
    color,
    emissive,
    roughness: 0.45,
    metalness: 0.12,
    transparent: opacity < 1,
    opacity,
  })
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100)
  camera.position.set(0, 2.6, 9.6)
  camera.lookAt(0, 0.1, 0)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  scene.add(new THREE.AmbientLight(0xe4fff5, 1.15))
  const key = new THREE.DirectionalLight(0xffffff, 1.7)
  key.position.set(4, 6, 6)
  scene.add(key)
  const mint = new THREE.PointLight(0x59dfb4, 2.4, 18)
  mint.position.set(-4, 2, -2)
  scene.add(mint)

  bodyGroup = new THREE.Group()
  bodyGroup.position.set(-1.25, 0.1, 0)
  scene.add(bodyGroup)

  const coreMat = new THREE.MeshStandardMaterial({
    color: 0xc8f5e7,
    emissive: 0x3fcfa2,
    emissiveIntensity: 0.28,
    transparent: true,
    opacity: 0.34,
    roughness: 0.28,
    metalness: 0.05,
  })
  const limbMat = new THREE.MeshStandardMaterial({
    color: 0xb7ecd9,
    transparent: true,
    opacity: 0.3,
    roughness: 0.5,
  })
  const core = new THREE.Mesh(new THREE.SphereGeometry(0.78, 36, 28), coreMat)
  core.position.y = 0.48
  core.scale.set(0.8, 1.15, 0.58)
  bodyGroup.add(core)

  const head = new THREE.Mesh(new THREE.SphereGeometry(0.33, 28, 20), coreMat.clone())
  head.position.y = 1.72
  bodyGroup.add(head)

  const hip = new THREE.Mesh(new THREE.SphereGeometry(0.55, 28, 20), limbMat.clone())
  hip.position.y = -0.38
  hip.scale.set(0.85, 0.72, 0.55)
  bodyGroup.add(hip)

  const armGeo = new THREE.CylinderGeometry(0.11, 0.13, 1.15, 16)
  const armL = new THREE.Mesh(armGeo, limbMat.clone())
  armL.position.set(-0.68, 0.42, 0)
  armL.rotation.z = -0.34
  bodyGroup.add(armL)
  const armR = new THREE.Mesh(armGeo, limbMat.clone())
  armR.position.set(0.68, 0.42, 0)
  armR.rotation.z = 0.34
  bodyGroup.add(armR)

  const legGeo = new THREE.CylinderGeometry(0.13, 0.16, 1.25, 16)
  const legL = new THREE.Mesh(legGeo, limbMat.clone())
  legL.position.set(-0.24, -1.16, 0)
  bodyGroup.add(legL)
  const legR = new THREE.Mesh(legGeo.clone(), limbMat.clone())
  legR.position.set(0.24, -1.16, 0)
  bodyGroup.add(legR)

  // 心血管：左右两处心脏/血管节点
  const heartMat = makeMat(0xf3a19a, 1, 0x6b1815)
  const heartGeo = new THREE.SphereGeometry(0.2, 24, 18)
  const heartA = new THREE.Mesh(heartGeo, heartMat)
  heartA.position.set(-0.25, 0.83, 0.52)
  const heartB = new THREE.Mesh(heartGeo.clone(), heartMat.clone())
  heartB.position.set(0.25, 0.83, 0.48)
  regionMeshes.cardiovascular = [heartA, heartB]
  bodyGroup.add(heartA, heartB)
  ;[heartA, heartB].forEach((mesh) => {
    mesh.userData.region = 'cardiovascular'
    interactive.push(mesh)
  })

  // 代谢核心
  const metabolicMesh = new THREE.Mesh(new THREE.SphereGeometry(0.24, 24, 18), makeMat(0xf1d38c, 1, 0x4c3107))
  metabolicMesh.position.set(0, 0.28, 0.37)
  metabolicMesh.userData.region = 'metabolic'
  regionMeshes.metabolic = [metabolicMesh]
  interactive.push(metabolicMesh)
  bodyGroup.add(metabolicMesh)

  // 胃部
  const stomachMesh = new THREE.Mesh(new THREE.SphereGeometry(0.19, 24, 18), makeMat(0xb6a8ed, 1, 0x291d61))
  stomachMesh.position.set(0.27, 0.34, 0.4)
  stomachMesh.userData.region = 'stomach'
  regionMeshes.stomach = [stomachMesh]
  interactive.push(stomachMesh)
  bodyGroup.add(stomachMesh)

  // 痛风关节粒子
  const jointMat = makeMat(0x9cc7f1, 1, 0x1b3b61)
  const jointPositions = [
    [-0.66, 0.04, 0.28],
    [0.66, 0.04, 0.28],
    [-0.24, -1.34, 0.28],
    [0.24, -1.34, 0.28],
  ]
  regionMeshes.joints = jointPositions.map(([x, y, z]) => {
    const joint = new THREE.Mesh(new THREE.SphereGeometry(0.09, 18, 14), jointMat.clone())
    joint.position.set(x, y, z)
    joint.userData.region = 'joints'
    interactive.push(joint)
    bodyGroup.add(joint)
    return joint
  })

  // 过敏原护盾
  shield = new THREE.Mesh(
    new THREE.TorusGeometry(1.2, 0.035, 16, 80),
    new THREE.MeshStandardMaterial({
      color: 0xf06d64,
      emissive: 0xa51d17,
      emissiveIntensity: 0.5,
      transparent: true,
      opacity: 0.55,
      roughness: 0.32,
    }),
  )
  shield.rotation.x = Math.PI / 2
  shield.position.set(0, 0.35, 0)
  shield.userData.region = 'immune'
  regionMeshes.immune = [shield]
  interactive.push(shield)
  bodyGroup.add(shield)

  // 扫描环
  scanRing = new THREE.Mesh(
    new THREE.TorusGeometry(1.5, 0.022, 12, 90),
    new THREE.MeshBasicMaterial({ color: 0x39d5a3, transparent: true, opacity: 0, depthWrite: false }),
  )
  scanRing.rotation.x = Math.PI / 2
  scanRing.visible = false
  bodyGroup.add(scanRing)

  // 轻量 3D 营养餐盘
  plateGroup = new THREE.Group()
  plateGroup.position.set(2.7, -0.78, 0)
  scene.add(plateGroup)
  const plateBase = new THREE.Mesh(
    new THREE.CylinderGeometry(1.05, 0.92, 0.13, 48),
    new THREE.MeshStandardMaterial({ color: 0xf8fffc, roughness: 0.26, metalness: 0.06 }),
  )
  plateGroup.add(plateBase)
  const plateInner = new THREE.Mesh(
    new THREE.CylinderGeometry(0.86, 0.86, 0.035, 48),
    new THREE.MeshStandardMaterial({ color: 0xe0f7ec, roughness: 0.4 }),
  )
  plateInner.position.y = 0.095
  plateGroup.add(plateInner)
  const plateColors: Record<string, number> = {
    carbs: 0xf1d38c,
    protein: 0x74c9a9,
    fat: 0xf0a29a,
    veggie: 0x4ebf88,
  }
  plateParts = {}
  const partPositions: Record<string, [number, number, number]> = {
    carbs: [-0.27, 0.25, -0.18],
    protein: [0.27, 0.25, -0.18],
    fat: [-0.27, 0.25, 0.23],
    veggie: [0.27, 0.25, 0.23],
  }
  Object.keys(plateColors).forEach((key) => {
    const part = new THREE.Mesh(
      new THREE.CylinderGeometry(0.22, 0.26, 0.16, 24),
      makeMat(plateColors[key], 1, 0x153f2f),
    )
    const [x, y, z] = partPositions[key]
    part.position.set(x, y, z)
    part.userData.plateKey = key
    plateParts[key] = part
    plateGroup.add(part)
  })

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.06
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.65
  controls.minPolarAngle = 0.6
  controls.maxPolarAngle = 1.45
  controls.minDistance = 5.5
  controls.maxDistance = 15
  controls.target.set(0, 0.1, 0)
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
  applyPlateRatios()
  clock.start = performance.now()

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
    const t = (now - clock.start) / 1000
    controls?.update()

    // 激活区域轻微脉冲
    ;(Object.keys(regionMeshes) as RegionKey[]).forEach((key, index) => {
      const on = active.value[key]
      regionMeshes[key].forEach((mesh) => {
        if (key === 'immune') return
        const pulse = on ? 1 + Math.sin(t * 3.5 + index) * 0.08 : 1
        mesh.scale.setScalar(pulse)
      })
    })

    if (scanVisible) {
      scanRing.visible = true
      const progress = Math.min(1, Math.max(0, 1 - (scanUntil - now) / 2600))
      scanRing.position.y = -1.9 + progress * 4.4
      scanRing.material.opacity = 0.72 * Math.sin(Math.PI * progress)
      if (now >= scanUntil) {
        scanVisible = false
        scanRing.visible = false
      }
    } else if (scanRing) {
      scanRing.visible = false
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
        if (mesh.material) {
          mesh.material.opacity = on ? 0.55 : 0
        }
        return
      }
      if (mesh.material) {
        const baseColor = mesh.userData.baseColor ?? mesh.material.color.getHex()
        if (mesh.userData.baseColor == null) mesh.userData.baseColor = baseColor
        mesh.material.emissiveIntensity = on ? 0.72 : 0.04
        mesh.material.opacity = on ? 1 : 0.54
        mesh.material.transparent = !on
      }
    })
  })
}

function applyPlateRatios() {
  const values = ratios.value
  ;(Object.keys(plateParts) as Array<keyof typeof values>).forEach((key) => {
    const part = plateParts[key]
    if (!part) return
    const ratio = Number(values[key]) || 25
    const scale = 0.58 + ratio / 100
    part.scale.set(scale, 0.8 + ratio / 180, scale)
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
  if (scanRing) scanRing.visible = true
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
    applyPlateRatios()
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
  plateGroup = null
  shield = null
  scanRing = null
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
        <span class="twin3d-kicker">HEALTH TWIN · 3D HOLOGRAM</span>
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

    <div class="twin3d-plate">
      <span class="twin3d-plate-title">营养餐盘</span>
      <span>碳水 {{ ratios.carbs }}%</span>
      <span>蛋白 {{ ratios.protein }}%</span>
      <span>脂肪 {{ ratios.fat }}%</span>
      <span>蔬果 {{ ratios.veggie }}%</span>
    </div>

    <div class="twin3d-advice">
      <strong>{{ selectedInfo.icon }} {{ selectedInfo.label }}</strong>
      <p>{{ selectedInfo.advice }}</p>
    </div>
  </div>
</template>

<style scoped>
.health-twin-3d {
  position: relative;
  overflow: hidden;
  min-height: 560px;
  padding: 16px 16px 14px;
  border-radius: 22px;
  border: 1px solid rgba(15, 169, 122, 0.14);
  background:
    radial-gradient(circle at 78% 18%, rgba(109, 233, 190, 0.26), transparent 34%),
    radial-gradient(circle at 16% 86%, rgba(255, 226, 165, 0.18), transparent 32%),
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
  height: 430px;
  margin-top: 4px;
}

.is-fullscreen .twin3d-canvas {
  height: calc(100vh - 250px);
  min-height: 400px;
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

.twin3d-plate {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 9px;
  margin-top: 9px;
  color: #6d8d7f;
  font-size: 9.5px;
}

.twin3d-plate-title {
  padding: 2px 6px;
  border-radius: 5px;
  background: #e7f8ef;
  color: #4e9475;
  font-weight: 700;
}

.twin3d-advice {
  margin-top: 8px;
  padding: 9px 11px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(15, 169, 122, 0.1);
}

.twin3d-advice strong {
  color: #2d5b49;
  font-size: 11px;
}

.twin3d-advice p {
  margin: 3px 0 0;
  color: #769486;
  font-size: 10px;
  line-height: 1.55;
}

@media (max-width: 767px) {
  .health-twin-3d {
    min-height: 480px;
  }

  .twin3d-canvas {
    height: 340px;
  }
}
</style>
