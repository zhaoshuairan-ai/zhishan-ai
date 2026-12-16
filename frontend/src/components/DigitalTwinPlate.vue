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

let renderer: any = null
let scene: any = null
let camera: any = null
let controls: any = null
let raf = 0
let resizeObserver: ResizeObserver | null = null
let interactive: any[] = []
const pointer = { x: 0, y: 0 }

const fallbackItems = [
  { name: '鸡胸肉', kcal: 165, color: '#f2b7aa' },
  { name: '糙米饭', kcal: 216, color: '#f2d89b' },
  { name: '西兰花', kcal: 55, color: '#58c28f' },
]

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

function buildScene() {
  if (!host.value) return
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100)
  camera.position.set(0.2, 4.2, 7.2)
  camera.lookAt(0, 0.1, 0)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.setClearColor(0x000000, 0)
  host.value.appendChild(renderer.domElement)

  scene.add(new THREE.AmbientLight(0xdffdf1, 1.1))
  const key = new THREE.DirectionalLight(0xffffff, 1.7)
  key.position.set(4, 7, 5)
  scene.add(key)
  const mint = new THREE.PointLight(0x67e7b7, 2.4, 16)
  mint.position.set(-3, 2.5, -2)
  scene.add(mint)

  const materials = {
    ceramic: new THREE.MeshStandardMaterial({ color: 0xf7fffc, roughness: 0.28, metalness: 0.08 }),
    inner: new THREE.MeshStandardMaterial({ color: 0xdff7eb, roughness: 0.38, metalness: 0.02 }),
    rice: new THREE.MeshStandardMaterial({ color: 0xf2d99f, roughness: 0.75 }),
    chicken: new THREE.MeshStandardMaterial({ color: 0xf2b7aa, roughness: 0.62 }),
    broccoli: new THREE.MeshStandardMaterial({ color: 0x58c28f, roughness: 0.72 }),
    tomato: new THREE.MeshStandardMaterial({ color: 0xef7d70, roughness: 0.55 }),
    green: new THREE.MeshStandardMaterial({ color: 0x3eaa78, roughness: 0.7 }),
  }

  const plate = new THREE.Mesh(new THREE.CylinderGeometry(2.25, 2.05, 0.16, 64), materials.ceramic)
  plate.position.y = 0.0
  scene.add(plate)

  const inner = new THREE.Mesh(new THREE.CylinderGeometry(1.82, 1.82, 0.04, 64), materials.inner)
  inner.position.y = 0.11
  scene.add(inner)

  const rim = new THREE.Mesh(new THREE.TorusGeometry(2.16, 0.055, 16, 96), materials.ceramic)
  rim.rotation.x = Math.PI / 2
  rim.position.y = 0.1
  scene.add(rim)

  const addFood = (mesh: any, key: keyof typeof foodMeta, position: [number, number, number]) => {
    mesh.position.set(...position)
    mesh.userData.foodKey = key
    interactive.push(mesh)
    scene.add(mesh)
  }

  addFood(new THREE.Mesh(new THREE.CylinderGeometry(0.58, 0.65, 0.2, 32), materials.rice), 'rice', [-0.72, 0.28, -0.18])
  addFood(new THREE.Mesh(new THREE.BoxGeometry(0.86, 0.26, 0.5), materials.chicken), 'chicken', [0.68, 0.28, -0.38])
  addFood(new THREE.Mesh(new THREE.SphereGeometry(0.28, 24, 16), materials.broccoli), 'broccoli', [-0.25, 0.36, 0.66])
  addFood(new THREE.Mesh(new THREE.SphereGeometry(0.2, 20, 14), materials.green), 'broccoli', [-0.53, 0.35, 0.52])
  addFood(new THREE.Mesh(new THREE.SphereGeometry(0.22, 20, 14), materials.tomato), 'tomato', [0.42, 0.33, 0.55])
  addFood(new THREE.Mesh(new THREE.SphereGeometry(0.16, 18, 12), materials.tomato), 'tomato', [0.72, 0.32, 0.37])

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.06
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.7
  controls.minPolarAngle = 0.65
  controls.maxPolarAngle = 1.35
  controls.target.set(0, 0.1, 0)
  controls.update()

  const resize = () => {
    if (!host.value || !renderer || !camera) return
    const width = Math.max(240, host.value.clientWidth)
    const height = Math.max(240, host.value.clientHeight)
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
    const hit = raycaster.intersectObjects(interactive, false)[0]
    const key = hit?.object?.userData?.foodKey as string | undefined
    hover.value = key && foodMeta[key] ? foodMeta[key] : null
  }
  const onLeave = () => {
    hover.value = null
  }
  renderer.domElement.addEventListener('pointermove', onMove)
  renderer.domElement.addEventListener('pointerleave', onLeave)

  const animate = () => {
    raf = requestAnimationFrame(animate)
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
        <span>拖动旋转 · 滚轮缩放</span>
        <button type="button" class="twin-full-btn" @click="toggleFullscreen">
          {{ isFullscreen ? '退出全屏' : '全屏' }}
        </button>
      </div>
      <div v-if="hover" class="twin-tooltip">
        <strong>{{ hover.name }}</strong>
        <span>{{ hover.kcal }} kcal · 蛋白质 {{ hover.protein }}</span>
        <em>{{ hover.tag }}</em>
      </div>
    </template>

    <div v-else class="twin-fallback">
      <div class="fallback-plate">
        <span v-for="item in fallbackItems" :key="item.name" :style="{ background: item.color }">
          {{ item.name }}<small>{{ item.kcal }} kcal</small>
        </span>
      </div>
      <p>当前设备不支持 WebGL，已自动切换为 2D 餐盘视图。</p>
    </div>

    <div class="twin-legend">
      <span><i style="background:#f2b7aa" />鸡胸肉 165 kcal</span>
      <span><i style="background:#f2d99f" />糙米饭 216 kcal</span>
      <span><i style="background:#58c28f" />西兰花 55 kcal</span>
      <span><i style="background:#ef7d70" />番茄 18 kcal</span>
    </div>
  </div>
</template>

<style scoped>
.twin-shell {
  position: relative;
  width: 100%;
  min-height: 310px;
  border-radius: 20px;
  overflow: hidden;
  background:
    radial-gradient(circle at 50% 45%, rgba(210, 255, 236, 0.9), transparent 58%),
    linear-gradient(145deg, #f8fffc, #e8fbf2);
  border: 1px solid rgba(15, 169, 122, 0.14);
}

.twin-shell.is-fullscreen {
  min-height: 100vh;
  border-radius: 0;
  background:
    radial-gradient(circle at 50% 45%, rgba(210, 255, 236, 0.95), transparent 58%),
    linear-gradient(145deg, #f8fffc, #e8fbf2);
}

.twin-canvas {
  width: 100%;
  height: 310px;
}

.is-fullscreen .twin-canvas {
  height: 100vh;
}

.twin-hud {
  position: absolute;
  top: 12px;
  left: 14px;
  right: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #548071;
  font-size: 11px;
  pointer-events: none;
}

.twin-full-btn {
  pointer-events: auto;
  border: 1px solid rgba(15, 169, 122, 0.22);
  background: rgba(255, 255, 255, 0.78);
  color: #0b7b5b;
  border-radius: 999px;
  padding: 5px 10px;
  font-size: 11px;
  cursor: pointer;
}

.twin-tooltip {
  position: absolute;
  left: 16px;
  bottom: 16px;
  display: grid;
  gap: 2px;
  padding: 10px 12px;
  border-radius: 12px;
  background: rgba(11, 62, 48, 0.86);
  color: #eafff7;
  box-shadow: 0 10px 24px rgba(4, 45, 34, 0.18);
  backdrop-filter: blur(10px);
  pointer-events: none;
}

.twin-tooltip strong {
  font-size: 12px;
}

.twin-tooltip span {
  font-size: 11px;
}

.twin-tooltip em {
  font-style: normal;
  font-size: 10px;
  color: #9fe9ce;
}

.twin-legend {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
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
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}

.twin-tooltip + .twin-legend {
  opacity: 0;
}

.twin-fallback {
  min-height: 310px;
  display: grid;
  place-items: center;
  padding: 26px 16px 38px;
  color: #5e7f72;
  font-size: 12px;
}

.fallback-plate {
  width: 210px;
  height: 210px;
  border-radius: 50%;
  background: radial-gradient(circle, #ffffff 0 58%, #dff5e9 59% 65%, #fff 66%);
  border: 8px solid #f7fffc;
  box-shadow: 0 14px 30px rgba(10, 108, 78, 0.12);
  display: flex;
  flex-wrap: wrap;
  align-content: center;
  justify-content: center;
  gap: 10px;
}

.fallback-plate span {
  width: 72px;
  height: 60px;
  border-radius: 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #234b3c;
  font-size: 12px;
  font-weight: 700;
}

.fallback-plate small {
  font-size: 9px;
  font-weight: 500;
}

.twin-fallback p {
  margin: 12px 0 0;
}

@media (max-width: 767px) {
  .twin-shell,
  .twin-canvas {
    min-height: 260px;
    height: 260px;
  }
}
</style>
