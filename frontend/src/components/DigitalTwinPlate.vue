<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

type FoodInfo = {
  name: string
  kcal: number
  protein: string
  tag: string
}

const props = withDefaults(
  defineProps<{
    calories?: number
    protein?: number
    mealLabel?: string
  }>(),
  {
    calories: 454,
    protein: 41,
    mealLabel: '午餐',
  },
)

const foodMeta: Record<string, FoodInfo> = {
  chicken: { name: '香煎鸡胸肉', kcal: 165, protein: '31g', tag: '高蛋白 · 低脂' },
  rice: { name: '糙米饭', kcal: 216, protein: '5g', tag: '优质碳水' },
  broccoli: { name: '清炒西兰花', kcal: 55, protein: '4g', tag: '临期优先' },
  tomato: { name: '番茄', kcal: 18, protein: '1g', tag: '维生素 C' },
}

const shell = ref<HTMLElement | null>(null)
const host = ref<HTMLElement | null>(null)
const webgl = ref(true)
const isFullscreen = ref(false)
const hover = ref<FoodInfo | null>(null)
const tooltipStyle = ref({ left: '18px', top: '64px' })

let renderer: any = null
let scene: any = null
let camera: any = null
let controls: any = null
let raf = 0
let resizeObserver: ResizeObserver | null = null
let interactive: any[] = []
const pointer = { x: 0, y: 0 }

const fallbackItems = [
  { name: '糙米饭', kcal: 216, color: '#f2d99f', x: '17%', y: '20%', w: '88px', h: '68px' },
  { name: '鸡胸肉', kcal: 165, color: '#e8a47f', x: '47%', y: '42%', w: '96px', h: '62px' },
  { name: '西兰花', kcal: 55, color: '#4fb981', x: '14%', y: '57%', w: '78px', h: '64px' },
  { name: '番茄', kcal: 18, color: '#ef7d70', x: '53%', y: '17%', w: '58px', h: '52px' },
]

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function flatMaterial(color: number, roughness = 0.82, extra: Record<string, unknown> = {}) {
  return new THREE.MeshStandardMaterial({
    color,
    roughness,
    metalness: 0.02,
    flatShading: true,
    ...extra,
  })
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100)
  camera.position.set(0, 3.35, 6.15)
  camera.lookAt(0, 0.05, 0)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.03
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  scene.add(new THREE.HemisphereLight(0xf4fff9, 0x7fb7a3, 1.25))
  const keyLight = new THREE.DirectionalLight(0xffffff, 2.2)
  keyLight.position.set(4.2, 7.5, 5.2)
  scene.add(keyLight)
  const fillLight = new THREE.DirectionalLight(0xd7fff1, 0.85)
  fillLight.position.set(-5, 3.2, 2)
  scene.add(fillLight)
  const mintGlow = new THREE.PointLight(0x5ce2b5, 2.2, 14)
  mintGlow.position.set(-2.8, 2.2, -2.4)
  scene.add(mintGlow)

  const plateGroup = new THREE.Group()
  plateGroup.name = 'digital-twin-plate'
  scene.add(plateGroup)

  // 低多边形薄荷玻璃盘：Lathe 车削出浅碟形，内外两层厚度，边缘用细玻璃环收口。
  const plateProfile: Array<[number, number]> = [
    [0, 0.015],
    [1.52, 0.012],
    [1.74, 0.03],
    [2.02, 0.085],
    [2.24, 0.19],
    [2.34, 0.31],
    [2.30, 0.37],
    [2.18, 0.355],
    [2.02, 0.215],
    [1.84, 0.125],
    [1.66, 0.105],
    [0, 0.105],
  ]
  const glassPlate = new THREE.MeshPhysicalMaterial({
    color: 0xd6fff1,
    roughness: 0.13,
    metalness: 0.02,
    clearcoat: 1,
    clearcoatRoughness: 0.06,
    transmission: 0.28,
    thickness: 0.9,
    transparent: true,
    opacity: 0.94,
    side: THREE.DoubleSide,
    flatShading: false,
  })
  const plate = new THREE.Mesh(
    new THREE.LatheGeometry(
      plateProfile.map(([radius, height]) => new THREE.Vector2(radius, height)),
      72,
    ),
    glassPlate,
  )
  plate.receiveShadow = true
  plateGroup.add(plate)

  const innerGlass = new THREE.Mesh(
    new THREE.CircleGeometry(1.7, 64),
    new THREE.MeshPhysicalMaterial({
      color: 0xbff4e5,
      roughness: 0.08,
      clearcoat: 1,
      clearcoatRoughness: 0.04,
      transparent: true,
      opacity: 0.42,
      side: THREE.DoubleSide,
    }),
  )
  innerGlass.rotation.x = -Math.PI / 2
  innerGlass.position.y = 0.112
  plateGroup.add(innerGlass)

  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(2.285, 0.034, 12, 96),
    new THREE.MeshPhysicalMaterial({
      color: 0xf4fffb,
      roughness: 0.06,
      clearcoat: 1,
      metalness: 0.06,
      transparent: true,
      opacity: 0.9,
    }),
  )
  rim.rotation.x = Math.PI / 2
  rim.position.y = 0.35
  plateGroup.add(rim)

  const halo = new THREE.Mesh(
    new THREE.RingGeometry(2.43, 2.49, 96),
    new THREE.MeshBasicMaterial({
      color: 0x8ee5c8,
      transparent: true,
      opacity: 0.38,
      side: THREE.DoubleSide,
    }),
  )
  halo.rotation.x = -Math.PI / 2
  halo.position.y = 0.005
  plateGroup.add(halo)

  const shadow = new THREE.Mesh(
    new THREE.CircleGeometry(2.7, 64),
    new THREE.MeshBasicMaterial({
      color: 0x2b6e58,
      transparent: true,
      opacity: 0.11,
      depthWrite: false,
    }),
  )
  shadow.rotation.x = -Math.PI / 2
  shadow.position.y = -0.025
  plateGroup.add(shadow)

  const addFood = (group: any, key: keyof typeof foodMeta) => {
    group.userData.foodKey = key
    group.traverse((child: any) => {
      if (child.isMesh) child.userData.foodKey = key
    })
    interactive.push(group)
    plateGroup.add(group)
  }

  // 糙米饭：不规则低多边形饭团 + 散落米粒，替换原来的黄色圆柱。
  const riceGroup = new THREE.Group()
  const riceMat = flatMaterial(0xf4e4b2, 0.92)
  const riceShade = flatMaterial(0xe8d49b, 0.94)
  const riceMound = new THREE.Mesh(new THREE.SphereGeometry(0.52, 9, 7), riceMat)
  riceMound.scale.set(1.12, 0.42, 0.88)
  riceMound.position.set(-0.64, 0.22, 0.12)
  riceMound.rotation.y = 0.42
  riceGroup.add(riceMound)
  for (let index = 0; index < 18; index += 1) {
    const angle = index * 2.399
    const radius = 0.16 + (index % 5) * 0.075
    const grain = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.048, 0),
      index % 3 === 0 ? riceShade : riceMat,
    )
    grain.scale.set(1.55, 0.55, 0.8)
    grain.rotation.set(index * 0.7, angle, index * 0.35)
    grain.position.set(
      -0.64 + Math.cos(angle) * radius,
      0.42 + (index % 3) * 0.025,
      0.12 + Math.sin(angle) * radius * 0.72,
    )
    riceGroup.add(grain)
  }
  addFood(riceGroup, 'rice')

  // 香煎鸡胸：四片带厚度的低多边形肉片 + 焦香烤痕，替换原来的红色方块。
  const chickenGroup = new THREE.Group()
  const chickenMat = flatMaterial(0xe9a47f, 0.74)
  const chickenEdge = flatMaterial(0xd88963, 0.8)
  const grillMat = flatMaterial(0x8e5137, 0.86)
  for (let index = 0; index < 4; index += 1) {
    const slice = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.145, 0.34 - index * 0.025, 3, 7),
      index === 3 ? chickenEdge : chickenMat,
    )
    slice.scale.z = 0.56
    slice.rotation.z = Math.PI / 2
    slice.rotation.y = -0.22 + index * 0.11
    slice.position.set(0.48 + index * 0.035, 0.235 + index * 0.018, 0.25 - index * 0.14)
    chickenGroup.add(slice)
    for (let mark = 0; mark < 2; mark += 1) {
      const line = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.014, 0.025), grillMat)
      line.position.set(
        slice.position.x - 0.03 + mark * 0.07,
        slice.position.y + 0.085,
        slice.position.z - 0.06 + mark * 0.11,
      )
      line.rotation.y = -0.24
      chickenGroup.add(line)
    }
  }
  addFood(chickenGroup, 'chicken')

  // 西兰花：六边形小茎 + 低多边形花球，颜色有层次，不再是一个绿色圆球。
  const broccoliGroup = new THREE.Group()
  const stemMat = flatMaterial(0xa8d9a3, 0.9)
  const floretMat = flatMaterial(0x3f9f6c, 0.86)
  const floretLight = flatMaterial(0x5cbc84, 0.84)
  const floretDark = flatMaterial(0x2e8157, 0.9)
  const floretPositions: Array<[number, number, number, number]> = [
    [-0.72, 0.31, 0.55, 0.2],
    [-0.5, 0.36, 0.66, 0.17],
    [-0.9, 0.33, 0.72, 0.15],
    [-0.62, 0.42, 0.8, 0.14],
    [-0.82, 0.38, 0.42, 0.13],
    [-0.46, 0.28, 0.5, 0.12],
  ]
  floretPositions.forEach(([x, y, z, radius], index) => {
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.062, 0.2, 6), stemMat)
    stem.position.set(x + 0.02, y - 0.12, z)
    stem.rotation.z = (index - 2) * 0.09
    broccoliGroup.add(stem)
    const floret = new THREE.Mesh(
      new THREE.DodecahedronGeometry(radius, 0),
      index % 3 === 0 ? floretDark : index % 2 === 0 ? floretLight : floretMat,
    )
    floret.position.set(x, y, z)
    floret.rotation.set(index * 0.4, index * 0.9, index * 0.2)
    floret.scale.set(1.05, 0.82, 1)
    broccoliGroup.add(floret)
  })
  addFood(broccoliGroup, 'broccoli')

  // 番茄：三颗低多边形番茄 + 绿色萼片，替换原来的红色小球。
  const tomatoGroup = new THREE.Group()
  const tomatoMat = flatMaterial(0xea6f5e, 0.68)
  const tomatoLight = flatMaterial(0xf48972, 0.7)
  const calyxMat = flatMaterial(0x4d9b62, 0.85)
  ;[
    [0.62, 0.245, -0.38, 0.17],
    [0.85, 0.225, -0.15, 0.14],
    [0.48, 0.22, -0.62, 0.12],
  ].forEach(([x, y, z, radius], index) => {
    const tomato = new THREE.Mesh(
      new THREE.IcosahedronGeometry(radius, 0),
      index === 1 ? tomatoLight : tomatoMat,
    )
    tomato.scale.y = 0.88
    tomato.position.set(x, y, z)
    tomato.rotation.set(index * 0.5, index * 0.7, 0)
    tomatoGroup.add(tomato)
    const calyx = new THREE.Mesh(new THREE.ConeGeometry(0.07, 0.035, 5), calyxMat)
    calyx.position.set(x, y + radius * 0.88, z)
    calyx.rotation.x = Math.PI
    tomatoGroup.add(calyx)
  })
  addFood(tomatoGroup, 'tomato')

  // 薄荷叶与几粒黑胡椒只做点缀，不参与悬停，保持盘面有“刚出锅”的细节。
  const herbMat = flatMaterial(0x2f8a5e, 0.88)
  for (let index = 0; index < 3; index += 1) {
    const leaf = new THREE.Mesh(new THREE.SphereGeometry(0.075, 5, 4), herbMat)
    leaf.scale.set(1.5, 0.18, 0.62)
    leaf.rotation.set(0.2, index * 1.9, 0.35)
    leaf.position.set(0.02 + index * 0.1, 0.43, 0.46 - index * 0.08)
    plateGroup.add(leaf)
  }
  const pepperMat = flatMaterial(0x3d342c, 0.95)
  for (let index = 0; index < 7; index += 1) {
    const pepper = new THREE.Mesh(new THREE.IcosahedronGeometry(0.018, 0), pepperMat)
    pepper.position.set(
      -0.2 + Math.cos(index * 2.1) * 0.45,
      0.43 + (index % 2) * 0.012,
      0.35 + Math.sin(index * 2.1) * 0.3,
    )
    plateGroup.add(pepper)
  }

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.065
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.55
  controls.minPolarAngle = 0.55
  controls.maxPolarAngle = 1.28
  controls.minDistance = 4.8
  controls.maxDistance = 9.5
  controls.target.set(0, 0.12, 0)
  controls.update()

  const resize = () => {
    if (!host.value || !renderer || !camera) return
    const width = Math.max(260, host.value.clientWidth)
    const height = Math.max(280, host.value.clientHeight)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  resize()
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(host.value)

  const raycaster = new THREE.Raycaster()
  const onMove = (event: PointerEvent) => {
    if (!renderer || !camera) return
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    raycaster.setFromCamera(pointer, camera)
    const hit = raycaster.intersectObjects(interactive, true)[0]
    const key = hit?.object?.userData?.foodKey as string | undefined
    hover.value = key && foodMeta[key] ? foodMeta[key] : null
    if (hover.value) {
      const left = Math.min(rect.width - 176, Math.max(12, event.clientX - rect.left + 16))
      const top = Math.min(rect.height - 96, Math.max(52, event.clientY - rect.top + 12))
      tooltipStyle.value = { left: `${left}px`, top: `${top}px` }
      renderer.domElement.style.cursor = 'pointer'
    } else {
      renderer.domElement.style.cursor = 'grab'
    }
  }
  const onLeave = () => {
    hover.value = null
    if (renderer) renderer.domElement.style.cursor = 'grab'
  }
  renderer.domElement.addEventListener('pointermove', onMove)
  renderer.domElement.addEventListener('pointerleave', onLeave)

  const startedAt = performance.now()
  const animate = () => {
    raf = requestAnimationFrame(animate)
    const elapsed = (performance.now() - startedAt) / 1000
    plateGroup.position.y = Math.sin(elapsed * 1.1) * 0.012
    controls?.update()
    renderer?.render(scene, camera)
  }
  animate()

  ;(renderer.domElement as any).__dshDispose = () => {
    renderer?.domElement?.removeEventListener('pointermove', onMove)
    renderer?.domElement?.removeEventListener('pointerleave', onLeave)
  }
}

function toggleFullscreen() {
  if (!shell.value) return
  if (!document.fullscreenElement) {
    shell.value.requestFullscreen?.().catch(() => undefined)
  } else {
    document.exitFullscreen?.().catch(() => undefined)
  }
}

function onFullscreenChange() {
  isFullscreen.value = document.fullscreenElement === shell.value
}

onMounted(() => {
  if (!supportsWebGL()) {
    webgl.value = false
    return
  }
  buildScene()
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  resizeObserver?.disconnect()
  controls?.dispose?.()
  ;(renderer?.domElement as any)?.__dshDispose?.()
  renderer?.dispose?.()
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})
</script>

<template>
  <div ref="shell" class="twin-shell" :class="{ 'is-fullscreen': isFullscreen }">
    <template v-if="webgl">
      <div ref="host" class="twin-canvas" />
      <div class="twin-hud">
        <span class="twin-meal-total">
          <b>{{ props.mealLabel }}</b>
          {{ Math.round(props.calories) }} kcal
          <i>·</i>
          蛋白质 {{ Math.round(props.protein) }}g
        </span>
        <span class="twin-hud-tools">
          <span>拖动旋转 · 滚轮缩放</span>
          <button type="button" class="twin-full-btn" @click="toggleFullscreen">
            {{ isFullscreen ? '退出全屏' : '全屏' }}
          </button>
        </span>
      </div>
      <div v-if="hover" class="twin-tooltip" :style="tooltipStyle">
        <strong>{{ hover.name }}</strong>
        <span>{{ hover.kcal }} kcal · 蛋白质 {{ hover.protein }}</span>
        <em>{{ hover.tag }}</em>
      </div>
      <div class="twin-plate-caption">
        <span class="twin-live-dot" />
        数字孪生餐盘 · 低多边形实时渲染
      </div>
    </template>

    <div v-else class="twin-fallback">
      <div class="fallback-plate">
        <span
          v-for="item in fallbackItems"
          :key="item.name"
          class="fallback-food"
          :style="{ background: item.color, left: item.x, top: item.y, width: item.w, height: item.h }"
        >
          <b>{{ item.name }}</b>
          <small>{{ item.kcal }} kcal</small>
        </span>
      </div>
      <p>当前设备不支持 WebGL，已自动切换为 2D 餐盘视图。</p>
    </div>

    <div class="twin-legend">
      <span><i style="background:#f2d99f" />糙米饭 216</span>
      <span><i style="background:#e8a47f" />鸡胸肉 165</span>
      <span><i style="background:#4fb981" />西兰花 55</span>
      <span><i style="background:#ef7d70" />番茄 18</span>
      <em>kcal</em>
    </div>
  </div>
</template>

<style scoped>
.twin-shell {
  position: relative;
  width: 100%;
  min-height: 360px;
  border-radius: 20px;
  overflow: hidden;
  background:
    radial-gradient(circle at 50% 46%, rgba(219, 255, 239, 0.96), transparent 54%),
    radial-gradient(circle at 18% 88%, rgba(124, 224, 189, 0.2), transparent 40%),
    linear-gradient(145deg, #f9fffc, #e6faf1);
  border: 1px solid rgba(15, 169, 122, 0.14);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.9),
    0 18px 40px -30px rgba(8, 97, 72, 0.45);
}

.twin-shell.is-fullscreen {
  min-height: 100vh;
  border-radius: 0;
  background:
    radial-gradient(circle at 50% 45%, rgba(210, 255, 236, 0.98), transparent 58%),
    linear-gradient(145deg, #f8fffc, #e0f8ec);
}

.twin-canvas {
  width: 100%;
  height: 360px;
}

.is-fullscreen .twin-canvas {
  height: 100vh;
}

.twin-hud {
  position: absolute;
  top: 12px;
  left: 14px;
  right: 14px;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #4d7b6b;
  font-size: 11px;
  pointer-events: none;
}

.twin-meal-total {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 10px;
  border: 1px solid rgba(116, 206, 174, 0.36);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  color: #256b54;
  box-shadow: 0 6px 16px -12px rgba(9, 96, 69, 0.6);
  backdrop-filter: blur(8px);
}

.twin-meal-total b {
  color: #0d8c68;
  font-size: 11px;
}

.twin-meal-total i {
  color: #9fc4b6;
  font-style: normal;
}

.twin-hud-tools {
  display: inline-flex;
  align-items: center;
  gap: 9px;
}

.twin-full-btn {
  pointer-events: auto;
  padding: 5px 10px;
  border: 1px solid rgba(15, 169, 122, 0.22);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.78);
  color: #0b7b5b;
  font-size: 11px;
  cursor: pointer;
}

.twin-full-btn:hover {
  border-color: rgba(15, 169, 122, 0.42);
  background: #fff;
}

.twin-tooltip {
  position: absolute;
  z-index: 4;
  display: grid;
  gap: 2px;
  min-width: 158px;
  max-width: 180px;
  padding: 10px 12px;
  border: 1px solid rgba(151, 233, 205, 0.24);
  border-radius: 12px;
  background: rgba(9, 58, 44, 0.9);
  color: #eafff7;
  box-shadow: 0 12px 28px rgba(4, 45, 34, 0.22);
  backdrop-filter: blur(10px);
  pointer-events: none;
  transform: translateZ(0);
}

.twin-tooltip strong {
  font-size: 12px;
  letter-spacing: 0.02em;
}

.twin-tooltip span {
  color: #c9f7e7;
  font-size: 11px;
}

.twin-tooltip em {
  margin-top: 2px;
  color: #9fe9ce;
  font-size: 10px;
  font-style: normal;
}

.twin-plate-caption {
  position: absolute;
  right: 16px;
  bottom: 40px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #7da596;
  font-size: 9px;
  letter-spacing: 0.02em;
  pointer-events: none;
}

.twin-live-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #34b98b;
  box-shadow: 0 0 0 3px rgba(52, 185, 139, 0.12);
}

.twin-legend {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 10px;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px 12px;
  color: #56786a;
  font-size: 10px;
  pointer-events: none;
}

.twin-legend span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.twin-legend i {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.twin-legend em {
  color: #89a89b;
  font-size: 9px;
  font-style: normal;
}

.twin-fallback {
  display: grid;
  min-height: 360px;
  place-items: center;
  padding: 28px 16px 40px;
  color: #5e7f72;
  font-size: 12px;
}

.fallback-plate {
  position: relative;
  width: 240px;
  height: 240px;
  border: 9px solid #f7fffc;
  border-radius: 50%;
  background:
    radial-gradient(circle at 50% 50%, #fcfffd 0 56%, #d8f6e7 57% 63%, #f7fffc 64%),
    #fff;
  box-shadow: 0 16px 34px rgba(10, 108, 78, 0.13);
}

.fallback-food {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border-radius: 46% 54% 52% 48% / 55% 45% 55% 45%;
  color: #234b3c;
  font-size: 11px;
  font-weight: 700;
  text-align: center;
  box-shadow: inset 0 -6px 12px rgba(73, 99, 82, 0.08);
}

.fallback-food b {
  font-size: 11px;
  font-weight: 800;
}

.fallback-food small {
  margin-top: 2px;
  font-size: 9px;
  font-weight: 500;
}

.twin-fallback p {
  margin: 12px 0 0;
}

@media (max-width: 767px) {
  .twin-shell,
  .twin-fallback {
    min-height: 300px;
  }

  .twin-canvas {
    height: 300px;
  }

  .twin-hud-tools > span {
    display: none;
  }

  .twin-legend {
    gap: 6px 9px;
    font-size: 9px;
  }
}
</style>
