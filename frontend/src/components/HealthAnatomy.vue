<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { normalizeAllergyList } from '@/utils/allergen'
import type { HealthRegionKey } from '@/utils/healthTwin'

interface JointPoint {
  x: number
  y: number
  particles: Array<{ x: number; y: number; r: number }>
}

const props = withDefaults(
  defineProps<{
    active: Record<HealthRegionKey, boolean>
    selected?: HealthRegionKey
    hovered?: HealthRegionKey | null
    scanning?: boolean
    paused?: boolean
    variant?: 'holo' | 'flat'
    allergens?: string[]
    goals?: string[]
  }>(),
  {
    selected: 'cardiovascular',
    hovered: null,
    scanning: false,
    paused: false,
    variant: 'holo',
    allergens: () => [],
    goals: () => [],
  },
)

const emit = defineEmits<{
  select: [key: HealthRegionKey]
  hover: [key: HealthRegionKey | null]
}>()

/**
 * 健康画像真正渲染的人体组件。
 *
 * 这里只使用“医学插画风格 SVG 路径”绘制人体轮廓、肌肉体积、器官和血管，
 * 不再使用骨架线框、肋骨、脊柱、晶格点阵来拼接人形。
 * 外层全息舞台只负责底座、扫描线与氛围，不参与人体轮廓。
 */
const safeAllergens = computed(() => normalizeAllergyList(props.allergens || []))

const immuneLabel = computed(() =>
  safeAllergens.value.length ? safeAllergens.value.join(' / ') : '未设置过敏原',
)

// 饮食目标也会在 3D/SVG 人体上点亮对应代谢区域（青色目标光环），
// 与疾病热区的红/金/橙风险色区分；调低目标或取消目标时热区会同步熄灭。
const goalFocus = computed<Set<HealthRegionKey>>(() => {
  const focus = new Set<HealthRegionKey>()
  const goals = (props.goals || []).map((goal) => String(goal || '').trim().toLowerCase())
  const hasGoal = (code: string, label: string) =>
    goals.some((goal) => goal === code || goal === label.toLowerCase())
  if (hasGoal('low_sodium', '控盐')) focus.add('cardiovascular')
  if (
    hasGoal('low_sugar', '控糖') ||
    hasGoal('weight_loss', '减脂') ||
    hasGoal('high_protein', '高蛋白')
  ) {
    focus.add('metabolic')
  }
  if (hasGoal('balanced', '均衡饮食')) focus.add('stomach')
  return focus
})

// 只标出腕、肘、膝、踝这些真实关节位置；每个关节使用柔和光环 + 少量粒子，
// 不再使用多边形“水晶”或方块拼关节。
const joints = computed<JointPoint[]>(() => {
  // 只保留膝、踝四个真实负重关节，避免腕/肘光点把四肢切得像机械关节。
  const centers: Array<[number, number]> = [
    [160, 520],
    [240, 520],
    [145, 650],
    [255, 650],
  ]
  return centers.map(([x, y], index) => ({
    x,
    y,
    particles: Array.from({ length: 5 }, (_, point) => {
      const angle = (Math.PI * 2 * point) / 5 + index * 0.7
      const radius = 11 + (point % 2) * 3
      return {
        x: Number((x + Math.cos(angle) * radius).toFixed(1)),
        y: Number((y + Math.sin(angle) * radius * 0.8).toFixed(1)),
        r: point % 2 === 0 ? 1.65 : 1.15,
      }
    }),
  }))
})

const shieldNodes = computed(() => {
  // 双层护盾只沿人体左右两侧向上/向下包裹，不在腰部横向闭合，
  // 因此不会出现“粉色呼啦圈”横穿腹部的问题。
  const nodes: Array<{ x: number; y: number; r: number }> = []
  for (const layer of [1, 0.94]) {
    for (const side of [-1, 1]) {
      for (let index = 0; index < 24; index += 1) {
        const y = 188 + index * 19
        const dy = (y - 430) / 268
        const half = 174 * layer * Math.sqrt(Math.max(0.04, 1 - dy * dy))
        nodes.push({
          x: Number((200 + side * half).toFixed(1)),
          y,
          r: layer === 1 ? 1.75 : 1.05,
        })
      }
    }
  }
  return nodes
})

/**
 * 中医经络层：只做视觉叠加，不参与器官热区命中。
 * 坐标与人体 SVG 的 400×700 viewBox 对齐，躯干为任脉/带脉，四肢为胃经、脾经、肾经与手臂阴阳经。
 */
const meridianPaths = [
  // 任脉：会阴沿腹胸正中上行至承浆。
  { d: 'M200 394C198 364 200 338 200 310C200 282 200 254 200 228C200 204 200 178 199 152C198 132 198 112 200 92' },
  // 足阳明胃经（左右）
  { d: 'M188 112C186 136 183 158 180 184C176 214 172 242 170 272C168 304 166 336 160 366C154 402 152 438 154 474C156 512 160 548 162 584C164 612 161 638 156 662' },
  { d: 'M212 112C214 136 217 158 220 184C224 214 228 242 230 272C232 304 234 336 240 366C246 402 248 438 246 474C244 512 240 548 238 584C236 612 239 638 244 662' },
  // 足太阴脾经（左右，偏内侧）
  { d: 'M184 106C180 140 176 172 174 204C172 238 168 270 166 302C162 338 158 372 154 406C154 442 160 472 170 500C178 530 180 570 176 610C174 638 160 660 148 674' },
  { d: 'M216 106C220 140 224 172 226 204C228 238 232 270 234 302C238 338 242 372 246 406C246 442 240 472 230 500C222 530 220 570 224 610C226 638 240 660 252 674' },
  // 足少阴肾经（左右）
  { d: 'M192 196C190 232 188 264 190 294C192 322 190 350 188 378C182 414 178 450 176 490C174 532 174 570 172 604C170 632 168 652 166 668' },
  { d: 'M208 196C210 232 212 264 210 294C208 322 210 350 212 378C218 414 222 450 224 490C226 532 226 570 228 604C230 632 232 652 234 668' },
  // 手三阴 / 手三阳（左右手臂）
  { d: 'M132 182C122 210 112 242 104 276C98 304 94 338 92 370C94 380 96 388 98 392' },
  { d: 'M268 182C278 210 288 242 296 276C302 304 306 338 308 370C306 380 304 388 302 392' },
  { d: 'M120 178C110 206 104 236 100 270C94 300 88 334 88 366C90 378 92 386 96 392' },
  { d: 'M280 178C290 206 296 236 300 270C306 300 312 334 312 366C310 378 308 386 304 392' },
  // 足厥阴肝经（左右，内侧上行）
  { d: 'M198 352C190 384 180 418 174 454C170 490 172 530 174 568C176 606 176 636 172 660' },
  { d: 'M202 352C210 384 220 418 226 454C230 490 228 530 226 568C224 606 224 636 228 660' },
  // 注：不再绘制横穿腰腹的“带脉”闭环，避免形成呼啦圈式横向线条。
]

const acupoints = [
  { x: 200, y: 92, r: 1.5 },
  { x: 200, y: 152, r: 1.15 },
  { x: 200, y: 205, r: 1.45 },
  { x: 200, y: 248, r: 1.1 },
  { x: 200, y: 285, r: 1.4 },
  { x: 200, y: 326, r: 1.15 },
  { x: 200, y: 390, r: 1.5 },
  { x: 180, y: 184, r: 1.2 },
  { x: 170, y: 272, r: 1.15 },
  { x: 160, y: 366, r: 1.3 },
  { x: 154, y: 474, r: 1.1 },
  { x: 164, y: 584, r: 1.25 },
  { x: 160, y: 650, r: 1.4 },
  { x: 220, y: 184, r: 1.2 },
  { x: 230, y: 272, r: 1.15 },
  { x: 240, y: 366, r: 1.3 },
  { x: 246, y: 474, r: 1.1 },
  { x: 238, y: 584, r: 1.25 },
  { x: 242, y: 650, r: 1.4 },
  { x: 174, y: 204, r: 1.05 },
  { x: 166, y: 302, r: 1.15 },
  { x: 154, y: 406, r: 1.2 },
  { x: 180, y: 526, r: 1 },
  { x: 176, y: 628, r: 1.2 },
  { x: 226, y: 204, r: 1.05 },
  { x: 234, y: 302, r: 1.15 },
  { x: 246, y: 406, r: 1.2 },
  { x: 220, y: 526, r: 1 },
  { x: 224, y: 628, r: 1.2 },
  { x: 190, y: 294, r: 1.15 },
  { x: 188, y: 378, r: 1.3 },
  { x: 176, y: 490, r: 1.1 },
  { x: 172, y: 604, r: 1.25 },
  { x: 210, y: 294, r: 1.15 },
  { x: 212, y: 378, r: 1.3 },
  { x: 224, y: 490, r: 1.1 },
  { x: 228, y: 604, r: 1.25 },
  { x: 100, y: 276, r: 1.15 },
  { x: 88, y: 390, r: 1.3 },
  { x: 94, y: 390, r: 1.1 },
  { x: 300, y: 276, r: 1.15 },
  { x: 312, y: 390, r: 1.3 },
  { x: 306, y: 390, r: 1.1 },
]

const yaw = ref(0)
const pitch = ref(0)
const zoom = ref(1)
const dragging = ref(false)
const rotated = ref(false)
let pointerId: number | null = null
let startX = 0
let startY = 0
let startYaw = 0
let startPitch = 0
let suppressClickUntil = 0

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value))
}

function beginDrag(event: PointerEvent) {
  if (props.variant !== 'holo' || event.button !== 0) return
  pointerId = event.pointerId
  startX = event.clientX
  startY = event.clientY
  startYaw = yaw.value
  startPitch = pitch.value
  dragging.value = true
  rotated.value = false
  window.addEventListener('pointermove', moveDrag)
  window.addEventListener('pointerup', endDrag)
  window.addEventListener('pointercancel', endDrag)
}

function moveDrag(event: PointerEvent) {
  if (pointerId === null || event.pointerId !== pointerId) return
  const dx = event.clientX - startX
  const dy = event.clientY - startY
  if (Math.abs(dx) + Math.abs(dy) > 4) {
    rotated.value = true
    yaw.value = clamp(startYaw + dx * 0.12, -15, 15)
    pitch.value = clamp(startPitch - dy * 0.075, -8, 8)
  }
}

function endDrag(event?: PointerEvent) {
  if (event && pointerId !== null && event.pointerId !== pointerId) return
  if (rotated.value) suppressClickUntil = performance.now() + 160
  pointerId = null
  dragging.value = false
  rotated.value = false
  window.removeEventListener('pointermove', moveDrag)
  window.removeEventListener('pointerup', endDrag)
  window.removeEventListener('pointercancel', endDrag)
}

function onWheel(event: WheelEvent) {
  if (props.variant !== 'holo') return
  event.preventDefault()
  zoom.value = clamp(zoom.value - event.deltaY * 0.0012, 0.88, 1.26)
}

function resetView() {
  yaw.value = 0
  pitch.value = 0
  zoom.value = 1
}

function choose(key: HealthRegionKey) {
  if (props.variant === 'holo' && performance.now() < suppressClickUntil) return
  emit('select', key)
}

function enter(key: HealthRegionKey) {
  emit('hover', key)
}

function leave(key: HealthRegionKey) {
  if (props.hovered === key) emit('hover', null)
}

function regionClass(key: HealthRegionKey) {
  return {
    'is-on': props.active[key],
    'is-goal': goalFocus.value.has(key),
    'is-selected': props.selected === key,
    'is-hovered': props.hovered === key,
  }
}

onBeforeUnmount(() => {
  window.removeEventListener('pointermove', moveDrag)
  window.removeEventListener('pointerup', endDrag)
  window.removeEventListener('pointercancel', endDrag)
})
</script>

<template>
  <div
    class="health-anatomy"
    :class="[
      `is-${variant}`,
      {
        'is-scanning': scanning,
        'is-paused': paused,
        'is-dragging': dragging,
      },
    ]"
  >
    <div class="anatomy-floor" aria-hidden="true">
      <svg viewBox="0 0 520 170" preserveAspectRatio="xMidYMid meet">
        <defs>
          <radialGradient id="ha-floor-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#8ff2ff" stop-opacity="0.24" />
            <stop offset="52%" stop-color="#259fbe" stop-opacity="0.12" />
            <stop offset="100%" stop-color="#072d43" stop-opacity="0" />
          </radialGradient>
          <linearGradient id="ha-floor-arc" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#1f97b7" stop-opacity="0" />
            <stop offset="50%" stop-color="#a4f7ff" stop-opacity="0.7" />
            <stop offset="100%" stop-color="#1f97b7" stop-opacity="0" />
          </linearGradient>
        </defs>
        <ellipse cx="260" cy="86" rx="218" ry="56" fill="url(#ha-floor-glow)" />
        <ellipse class="floor-ring floor-ring--outer" cx="260" cy="86" rx="190" ry="46" fill="none" stroke="url(#ha-floor-arc)" stroke-width="1.45" />
        <ellipse class="floor-ring floor-ring--dash" cx="260" cy="86" rx="158" ry="37" fill="none" stroke="#62dcf1" stroke-opacity="0.34" stroke-dasharray="4 9" stroke-width="1.05" />
        <ellipse cx="260" cy="86" rx="132" ry="31" fill="none" stroke="#38bdf8" stroke-opacity="0.22" stroke-width="0.9" />
        <ellipse cx="260" cy="86" rx="108" ry="25" fill="none" stroke="#8ff2ff" stroke-opacity="0.28" stroke-width="0.8" />
        <path d="M54 86h34M432 86h34M260 27v26M260 119v26" stroke="#8ff2ff" stroke-opacity="0.4" stroke-width="1" />
        <g class="floor-ticks">
          <path d="M260 33v9M260 130v9M116 86h11M393 86h11" />
          <circle cx="260" cy="86" r="3.2" />
        </g>
      </svg>
    </div>

    <div
      class="anatomy-stage"
      @pointerdown="beginDrag"
      @wheel="onWheel"
      @dblclick="resetView"
    >
      <div
        class="anatomy-body-pos"
        :style="{
          '--anatomy-yaw': `${yaw}deg`,
          '--anatomy-pitch': `${pitch}deg`,
          '--anatomy-zoom': zoom,
        }"
      >
        <div class="anatomy-auto">
          <div class="anatomy-rotor">
            <!-- 后层：玻璃人体轮廓、肌肉体积、胸腹脏器、血管与面部。无骨架线框。 -->
            <svg
              class="anatomy-layer anatomy-layer--back"
              viewBox="0 0 400 700"
              role="img"
              aria-label="写实正面医学解剖人体，叠加心脏、脏器与中医经络"
            >
              <defs>
                <linearGradient id="ha-lung-fill" x1="0" y1="0" x2="0.65" y2="1">
                  <stop offset="0%" stop-color="#849b96" stop-opacity="0.2" />
                  <stop offset="58%" stop-color="#4e6966" stop-opacity="0.11" />
                  <stop offset="100%" stop-color="#2a4244" stop-opacity="0.05" />
                </linearGradient>
                <radialGradient id="ha-liver-fill" cx="46%" cy="42%" r="66%">
                  <stop offset="0%" stop-color="#6b4033" stop-opacity="0.36" />
                  <stop offset="62%" stop-color="#4a2d25" stop-opacity="0.2" />
                  <stop offset="100%" stop-color="#291c19" stop-opacity="0.07" />
                </radialGradient>
                <radialGradient id="ha-kidney-fill" cx="50%" cy="45%" r="60%">
                  <stop offset="0%" stop-color="#786a5d" stop-opacity="0.2" />
                  <stop offset="100%" stop-color="#3a3834" stop-opacity="0.06" />
                </radialGradient>
                <linearGradient id="ha-brain-fill" x1="0" y1="0" x2="0.8" y2="1">
                  <stop offset="0%" stop-color="#a3a0a2" stop-opacity="0.18" />
                  <stop offset="100%" stop-color="#5c5b62" stop-opacity="0.06" />
                </linearGradient>
                <linearGradient id="ha-pancreas-fill" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stop-color="#8f6b43" stop-opacity="0.26" />
                  <stop offset="100%" stop-color="#4e3a26" stop-opacity="0.08" />
                </linearGradient>
                <!-- 青蓝玻璃人体：用路径而不是贴图/蛋形面罩，头部与手指轮廓保持真实。 -->
                <linearGradient id="ha-body-glass" x1="0.12" y1="0" x2="0.7" y2="1">
                  <stop offset="0%" stop-color="#d8fbff" stop-opacity="0.34" />
                  <stop offset="16%" stop-color="#79e8ff" stop-opacity="0.24" />
                  <stop offset="52%" stop-color="#2db6d4" stop-opacity="0.17" />
                  <stop offset="100%" stop-color="#0a5873" stop-opacity="0.3" />
                </linearGradient>
                <linearGradient id="ha-body-edge" x1="0" y1="0" x2="0.4" y2="1">
                  <stop offset="0%" stop-color="#d8fdff" stop-opacity="0.95" />
                  <stop offset="48%" stop-color="#65e9ff" stop-opacity="0.68" />
                  <stop offset="100%" stop-color="#138eaf" stop-opacity="0.9" />
                </linearGradient>
                <radialGradient id="ha-face-mask" cx="50%" cy="38%" r="62%">
                  <stop offset="0%" stop-color="#c4f8ff" stop-opacity="0.18" />
                  <stop offset="58%" stop-color="#5edcf4" stop-opacity="0.11" />
                  <stop offset="100%" stop-color="#0d5f78" stop-opacity="0" />
                </radialGradient>
                <linearGradient id="ha-body-sheen" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stop-color="#ffffff" stop-opacity="0" />
                  <stop offset="42%" stop-color="#d8fdff" stop-opacity="0.42" />
                  <stop offset="58%" stop-color="#8ff2ff" stop-opacity="0.2" />
                  <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
                </linearGradient>
                <filter id="ha-soft-glow" x="-35%" y="-30%" width="170%" height="166%">
                  <feGaussianBlur stdDeviation="2.2" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <filter id="ha-organ-shadow" x="-30%" y="-30%" width="160%" height="166%">
                  <feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#031b33" flood-opacity="0.5" />
                </filter>
                <filter id="ha-body-aura" x="-25%" y="-15%" width="150%" height="130%">
                  <feGaussianBlur stdDeviation="4.4" result="bodyBlur" />
                  <feMerge>
                    <feMergeNode in="bodyBlur" />
                    <feMergeNode in="bodyBlur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <clipPath id="ha-body-clip">
                  <use href="#ha-head" />
                  <use href="#ha-neck" />
                  <use href="#ha-torso" />
                  <use href="#ha-arm-left" />
                  <use href="#ha-arm-left" transform="translate(400 0) scale(-1 1)" />
                  <use href="#ha-leg-left" />
                  <use href="#ha-leg-left" transform="translate(400 0) scale(-1 1)" />
                </clipPath>
                <g id="ha-head">
                  <path d="M200 24C184 24 170 32 165 47C162 58 162 70 165 81C168 94 174 104 183 112C189 118 194 121 200 121C206 121 211 118 217 112C226 104 232 94 235 81C238 70 238 58 235 47C230 32 216 24 200 24Z" />
                  <path d="M165 69C158 66 153 74 155 83C156 91 161 95 166 93C163 86 162 77 165 69Z" />
                  <path d="M235 69C242 66 247 74 245 83C244 91 239 95 234 93C237 86 238 77 235 69Z" />
                </g>
                <path id="ha-neck" d="M181 111C183 124 179 136 173 146C181 154 190 158 200 158C210 158 219 154 227 146C221 136 217 124 219 111C212 116 206 117 200 117C194 117 188 116 181 111Z" />
                <path id="ha-torso" d="M200 143C184 143 173 149 166 159C154 162 143 167 134 175C124 184 120 197 122 211C124 229 130 247 135 264C139 279 138 296 134 311C130 327 129 344 135 358C141 371 152 380 164 386C174 391 181 398 187 407C192 414 196 419 200 419C204 419 208 414 213 407C219 398 226 391 236 386C248 380 259 371 265 358C271 344 270 327 266 311C262 296 261 279 265 264C270 247 276 229 278 211C280 197 276 184 266 175C257 167 246 162 234 159C227 149 216 143 200 143Z" />
                <path id="ha-arm-left" d="M133 168C116 171 104 181 96 197C88 215 81 237 75 259C69 282 64 305 60 327C56 349 52 371 49 391C46 411 42 431 39 450C36 468 33 483 32 494C31 503 35 509 42 508C49 507 54 500 55 491C56 482 54 471 56 460C59 443 63 424 67 405C71 386 76 367 81 348C86 326 92 303 98 281C104 258 112 236 120 216C126 202 133 190 141 180Z" />
                <path id="ha-leg-left" d="M165 383C151 387 142 398 139 412C135 431 136 451 138 470C140 490 139 509 136 527C133 546 133 565 136 583C139 601 139 619 136 635C133 650 127 663 120 674C114 683 118 691 128 693C139 695 149 688 153 677C158 664 158 651 155 637C152 622 155 607 158 591C162 572 165 553 167 534C169 513 172 493 177 474C182 455 188 438 195 423C199 415 200 409 200 403Z" />
                <path id="ha-hand-left" d="M32 497C27 502 24 509 25 517C26 526 32 534 40 536C47 537 53 532 54 524C55 516 51 508 46 502C41 497 36 495 32 497Z" />
                <path id="ha-hand-detail-left" d="M29 527C26 535 25 544 27 549C29 552 33 550 34 545L37 529M36 531C34 540 34 549 36 553C39 556 42 553 43 547L44 531M43 531C43 540 44 549 46 552C49 554 52 551 52 545L50 530M49 527C51 535 53 543 55 546C58 547 60 544 59 538L56 524M27 507C22 510 19 516 21 521C23 525 27 524 29 520L32 510" />
                <path id="ha-foot-left" d="M120 673C116 680 115 689 119 694C125 700 136 698 144 692C151 687 154 678 152 672C145 669 138 668 132 670Z" />
              </defs>

              <!-- 人体本体：半透明医学玻璃轮廓 + 边缘发光，不用贴图，不出现空白发光蛋。 -->
              <g class="anatomy-glass-body" filter="url(#ha-body-aura)">
                <use href="#ha-leg-left" />
                <use href="#ha-leg-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-foot-left" />
                <use href="#ha-foot-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-arm-left" />
                <use href="#ha-arm-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-hand-left" />
                <use href="#ha-hand-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-torso" />
                <use href="#ha-neck" />
                <use href="#ha-head" />
                <path class="anatomy-face-mask" d="M200 31C185 31 176 44 176 64C176 86 186 106 200 112C214 106 224 86 224 64C224 44 215 31 200 31Z" />
              </g>
              <g class="anatomy-body-outline">
                <use href="#ha-leg-left" />
                <use href="#ha-leg-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-foot-left" />
                <use href="#ha-foot-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-arm-left" />
                <use href="#ha-arm-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-hand-left" />
                <use href="#ha-hand-left" transform="translate(400 0) scale(-1 1)" />
                <use href="#ha-torso" />
                <use href="#ha-neck" />
                <use href="#ha-head" />
              </g>
              <g class="anatomy-hand-detail">
                <use href="#ha-hand-detail-left" />
                <use href="#ha-hand-detail-left" transform="translate(400 0) scale(-1 1)" />
              </g>

              <g class="body-inner" clip-path="url(#ha-body-clip)">
                <!-- 脑 -->
                <g class="anatomy-brain" filter="url(#ha-soft-glow)">
                  <path d="M181 57C178 43 189 34 200 34C211 34 222 43 219 57C224 60 225 67 222 72C220 77 216 78 213 77C211 84 206 89 200 89C194 89 189 84 187 77C184 78 180 77 178 72C175 67 176 60 181 57Z" fill="url(#ha-brain-fill)" />
                  <path d="M200 35V88M185 51C190 46 196 46 200 50M215 51C210 46 204 46 200 50M183 63C189 60 195 61 200 64M217 63C211 60 205 61 200 64M187 75C192 72 197 73 200 76M213 75C208 72 203 73 200 76" />
                </g>

                <!-- 双肺、气管与支气管 -->
                <g class="anatomy-lungs" filter="url(#ha-soft-glow)">
                  <path d="M194 197C176 193 160 207 154 228C149 246 149 267 155 283C161 297 175 303 186 297C193 293 195 283 194 272Z" />
                  <path d="M206 197C224 193 240 207 246 228C251 246 251 267 245 283C239 297 225 303 214 297C207 293 205 283 206 272Z" />
                  <path d="M199 150C199 168 198 181 196 195M201 150C201 168 202 181 204 195" />
                  <path d="M190 207C183 222 179 243 180 263M210 207C217 222 221 243 220 263" />
                  <path d="M190 205C184 220 179 237 175 248M183 222C177 232 173 243 172 253M210 205C216 220 221 237 225 248M217 222C223 232 227 243 228 253" />
                </g>

                <!-- 肝脏、胰腺、双肾、肠道、膀胱（柔和底层，不抢热区） -->
                <g class="anatomy-soft-organs" filter="url(#ha-organ-shadow)">
                  <path d="M153 282C144 286 142 299 150 311C158 324 173 332 190 332C198 332 202 327 201 319C200 308 191 298 178 290C169 283 160 280 153 282Z" fill="url(#ha-liver-fill)" />
                  <path d="M153 286C160 296 174 306 192 312" />
                  <path class="pancreas" d="M176 304C188 299 208 300 226 308C234 312 235 318 227 319C212 314 198 314 185 319C176 322 170 313 176 304Z" fill="url(#ha-pancreas-fill)" />
                  <path class="kidney" d="M155 306C146 311 145 325 151 337C156 345 164 345 166 335C167 325 164 315 160 309C158 306 156 305 155 306Z" fill="url(#ha-kidney-fill)" />
                  <path class="kidney" d="M245 306C254 311 255 325 249 337C244 345 236 345 234 335C233 325 236 315 240 309C242 306 244 305 245 306Z" fill="url(#ha-kidney-fill)" />
                  <g class="intestines">
                    <path d="M150 338C163 329 181 329 194 337C207 345 224 344 250 337" />
                    <path d="M148 348C162 341 178 344 189 352C201 360 221 360 252 350" />
                    <path d="M154 359C171 354 185 362 198 367C212 372 230 369 246 360" />
                    <path d="M167 374C182 370 195 376 207 379C218 381 231 378 241 371" />
                    <path d="M179 329C175 343 178 356 188 364M207 328C214 342 215 354 209 367M232 330C236 342 237 352 233 361" />
                  </g>
                  <ellipse class="bladder" cx="200" cy="386" rx="14" ry="10" />
                </g>

                <!-- 脊柱与椎体细线：增加医学插画的深度层次，不抢器官热区。 -->
                <g class="anatomy-spine" filter="url(#ha-soft-glow)">
                  <path class="spine-line" d="M200 158C198 198 199 238 200 278C201 320 200 360 200 402" />
                  <path class="spine-vertebrae" d="M192 176H208M191 194H209M192 212H208M191 230H209M192 248H208M191 266H209M192 284H208M191 302H209M192 320H208M191 338H209M193 356H207M194 374H206M196 392H204" />
                  <path class="spine-ribs" d="M200 214C184 218 169 225 158 236M200 250C180 254 161 262 148 274M200 286C178 290 158 298 146 310M200 232C216 236 231 243 242 254M200 268C220 272 239 280 252 292M200 304C222 308 242 316 254 328" />
                </g>

                <!-- 大血管：只保留主要走向，避免变成“血管线框”。 -->
                <g class="anatomy-vessels">
                  <path class="artery" d="M214 225C214 209 225 203 234 209C243 215 246 225 243 237C240 248 237 259 234 271C230 287 226 303 225 320C224 344 213 362 200 388" />
                  <path class="artery" d="M200 150C195 138 190 126 187 111M204 150C209 138 214 126 216 111" />
                  <path class="artery" d="M198 356C180 378 160 392 143 402M202 356C220 378 240 392 257 402M188 384C181 421 170 456 158 493M212 384C219 421 230 456 242 493" />
                  <path class="vein" d="M208 231C200 216 190 213 180 219M205 277C180 287 152 280 140 266M208 292C194 304 176 321 160 338" />
                </g>
              </g>

              <!-- 面部与体表细节：只做极细的医学轮廓线，让头部清楚是“人”，而不是空白发光蛋。 -->
              <g class="anatomy-face-lines">
                <path d="M180 65C184 62 190 62 194 65M206 65C210 62 216 62 220 65" />
                <path d="M181 77C184 79 189 79 193 77M207 77C211 79 216 79 219 77" />
                <path d="M200 62C198 70 196 80 199 86C200 88 202 88 203 86M196 87C198 89 201 89 203 87" />
                <path d="M192 98C196 96 198 97 200 99C202 97 204 96 208 98M193 102C197 105 203 105 207 102" />
                <path d="M194 111C197 113 203 113 206 111M176 81C180 91 185 101 192 108M224 81C220 91 215 101 208 108" />
                <path d="M186 146C178 151 171 156 166 162M214 146C222 151 229 156 234 162" />
                <path d="M160 190C170 196 180 200 190 201M240 190C230 196 220 200 210 201" />
                <path d="M172 379C180 375 189 376 196 381M228 379C220 375 211 376 204 381" />
                <path d="M154 516C158 519 162 519 166 516M234 516C238 519 242 519 246 516" />
                <path d="M139 646C143 649 147 649 151 646M249 646C253 649 257 649 261 646" />
              </g>

            </svg>

            <!-- 前层：器官热区 + 身体扫描标注。 -->
            <svg
              class="anatomy-layer anatomy-layer--front"
              viewBox="0 0 400 700"
              role="group"
              aria-label="器官健康热区"
            >
              <defs>
                <radialGradient id="ha-heart-fill" cx="45%" cy="38%" r="70%">
                  <stop offset="0%" stop-color="#ffb08a" stop-opacity="0.92" />
                  <stop offset="45%" stop-color="#e85b56" stop-opacity="0.8" />
                  <stop offset="100%" stop-color="#7d252d" stop-opacity="0.52" />
                </radialGradient>
                <radialGradient id="ha-heart-halo" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ff8a66" stop-opacity="0.34" />
                  <stop offset="46%" stop-color="#e2564f" stop-opacity="0.13" />
                  <stop offset="100%" stop-color="#7b323b" stop-opacity="0" />
                </radialGradient>
                <radialGradient id="ha-stomach-fill" cx="45%" cy="35%" r="70%">
                  <stop offset="0%" stop-color="#ffc07a" stop-opacity="0.86" />
                  <stop offset="48%" stop-color="#e8843d" stop-opacity="0.74" />
                  <stop offset="100%" stop-color="#7b3a1f" stop-opacity="0.52" />
                </radialGradient>
                <radialGradient id="ha-stomach-halo" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ffb15e" stop-opacity="0.3" />
                  <stop offset="55%" stop-color="#c76a2c" stop-opacity="0.1" />
                  <stop offset="100%" stop-color="#7e5c3a" stop-opacity="0" />
                </radialGradient>
                <radialGradient id="ha-metabolic-fill" cx="50%" cy="40%" r="68%">
                  <stop offset="0%" stop-color="#ffe6a3" stop-opacity="0.92" />
                  <stop offset="52%" stop-color="#f1bb54" stop-opacity="0.8" />
                  <stop offset="100%" stop-color="#7b5a1d" stop-opacity="0.52" />
                </radialGradient>
                <radialGradient id="ha-metabolic-halo" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#ffd77a" stop-opacity="0.28" />
                  <stop offset="58%" stop-color="#c8963a" stop-opacity="0.09" />
                  <stop offset="100%" stop-color="#96733d" stop-opacity="0" />
                </radialGradient>
                <radialGradient id="ha-joint-fill" cx="45%" cy="40%" r="60%">
                  <stop offset="0%" stop-color="#ffc0ea" stop-opacity="0.92" />
                  <stop offset="46%" stop-color="#d77bff" stop-opacity="0.8" />
                  <stop offset="100%" stop-color="#702f73" stop-opacity="0.56" />
                </radialGradient>
                <radialGradient id="ha-joint-halo" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stop-color="#e18aff" stop-opacity="0.3" />
                  <stop offset="55%" stop-color="#b15bd0" stop-opacity="0.1" />
                  <stop offset="100%" stop-color="#8f7642" stop-opacity="0" />
                </radialGradient>
                <radialGradient id="ha-shield-fill" cx="50%" cy="45%" r="60%">
                  <stop offset="0%" stop-color="#ff9497" stop-opacity="0" />
                  <stop offset="58%" stop-color="#ff7a80" stop-opacity="0.06" />
                  <stop offset="100%" stop-color="#ff5e6e" stop-opacity="0.16" />
                </radialGradient>
                <linearGradient id="ha-shield-stroke" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#ffa6a0" stop-opacity="0.4" />
                  <stop offset="34%" stop-color="#ff6b6e" stop-opacity="0.82" />
                  <stop offset="72%" stop-color="#ff8b7c" stop-opacity="0.68" />
                  <stop offset="100%" stop-color="#ff5e6e" stop-opacity="0.32" />
                </linearGradient>
                <linearGradient id="ha-meridian-gold" x1="0" y1="0" x2="0.72" y2="1">
                  <stop offset="0%" stop-color="#f4dfa6" stop-opacity="0.62" />
                  <stop offset="42%" stop-color="#d9b266" stop-opacity="0.54" />
                  <stop offset="100%" stop-color="#b88a43" stop-opacity="0.38" />
                </linearGradient>
                <filter id="ha-front-glow" x="-55%" y="-55%" width="210%" height="210%">
                  <feGaussianBlur stdDeviation="5.6" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
                <filter id="ha-organ-soft" x="-40%" y="-40%" width="180%" height="180%">
                  <feGaussianBlur stdDeviation="1.2" result="blur" />
                  <feMerge>
                    <feMergeNode in="blur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>

              <!-- 心血管：胸腔内心脏位置的一小团珊瑚红光晕 + 细线圈，不再横穿胸口做“靶心/喇叭”。 -->
              <g
                class="region region--cardiovascular"
                :class="regionClass('cardiovascular')"
                role="button"
                tabindex="0"
                aria-label="心血管热区：点击查看控盐与心血管膳食建议"
                data-hotspot="cardiovascular"
                @pointerenter="enter('cardiovascular')"
                @pointerleave="leave('cardiovascular')"
                @click.stop="choose('cardiovascular')"
                @keydown.enter.prevent="choose('cardiovascular')"
                @keydown.space.prevent="choose('cardiovascular')"
              >
                <ellipse class="region-halo heart-halo" cx="220" cy="246" rx="33" ry="37" fill="url(#ha-heart-halo)" />
                <g class="heart-vessels">
                  <path d="M216 229C215 217 223 210 232 214C240 218 243 227 239 235" />
                  <path d="M213 232C206 222 197 219 190 223" />
                  <path d="M223 228C229 218 240 216 246 222" />
                  <path class="heart-artery" d="M224 231C220 238 221 247 226 253M234 233C238 239 239 246 236 252" />
                </g>
                <path
                  class="organ organ--heart"
                  d="M218 225C211 219 200 222 196 233C191 244 198 256 208 265C214 270 222 272 228 267C237 260 243 250 241 239C239 230 232 224 225 225C222 225 220 227 218 225Z"
                  fill="url(#ha-heart-fill)"
                />
                <path class="organ-detail" d="M214 234C211 242 212 250 217 257M225 232C230 238 232 247 230 254M220 228C218 235 219 243 222 249" />
                <circle class="heart-ring" cx="220" cy="246" r="24" />
                <g class="heat-particles">
                  <circle cx="202" cy="236" r="1.15" />
                  <circle cx="239" cy="238" r="0.9" />
                  <circle cx="228" cy="263" r="0.95" />
                </g>
                <circle class="region-hit" cx="220" cy="246" r="34" fill="transparent" pointer-events="all" />
              </g>

              <!-- 胃部：橙色 -->
              <g
                class="region region--stomach"
                :class="regionClass('stomach')"
                role="button"
                tabindex="0"
                aria-label="胃部热区：点击查看温和易消化膳食建议"
                data-hotspot="stomach"
                @pointerenter="enter('stomach')"
                @pointerleave="leave('stomach')"
                @click.stop="choose('stomach')"
                @keydown.enter.prevent="choose('stomach')"
                @keydown.space.prevent="choose('stomach')"
              >
                <ellipse class="region-halo" cx="235" cy="298" rx="31" ry="28" fill="url(#ha-stomach-halo)" />
                <path
                  class="organ organ--stomach"
                  d="M224 281C231 273 247 272 256 281C264 290 259 301 252 308C246 315 237 320 227 317C219 315 214 307 214 298C214 290 217 285 224 281Z"
                  fill="url(#ha-stomach-fill)"
                />
                <path class="organ-detail" d="M226 283C238 278 251 282 253 291C254 299 246 306 237 310M219 295C220 306 227 313 236 315" />
                <path class="organ-detail organ-detail--soft" d="M216 305C210 312 208 320 214 325C220 329 225 328 228 323" />
                <path class="rugae" d="M224 286C231 284 238 285 244 288M223 294C230 292 237 293 243 296M228 303C234 302 240 303 244 306" />
                <circle class="organ-ring organ-ring--stomach" cx="235" cy="298" r="21" />
                <g class="heat-particles heat-particles--stomach">
                  <circle cx="217" cy="287" r="1" />
                  <circle cx="252" cy="290" r="0.9" />
                  <circle cx="240" cy="313" r="1.05" />
                </g>
                <circle class="region-hit" cx="235" cy="299" r="30" fill="transparent" pointer-events="all" />
              </g>

              <!-- 腹部代谢核心：金色 -->
              <g
                class="region region--metabolic"
                :class="regionClass('metabolic')"
                role="button"
                tabindex="0"
                aria-label="代谢核心热区：点击查看控糖与全谷物膳食建议"
                data-hotspot="metabolic"
                @pointerenter="enter('metabolic')"
                @pointerleave="leave('metabolic')"
                @click.stop="choose('metabolic')"
                @keydown.enter.prevent="choose('metabolic')"
                @keydown.space.prevent="choose('metabolic')"
              >
                <ellipse class="region-halo metabolic-halo" cx="200" cy="342" rx="38" ry="31" fill="url(#ha-metabolic-halo)" />
                <circle class="metabolic-ring" cx="200" cy="342" r="13" />
                <circle class="metabolic-core" cx="200" cy="342" r="4.8" fill="url(#ha-metabolic-fill)" />
                <g class="metabolic-satellites">
                  <circle cx="180" cy="330" r="1.5" />
                  <circle cx="220" cy="331" r="1.25" />
                  <circle cx="174" cy="350" r="1.1" />
                  <circle cx="226" cy="350" r="1.4" />
                  <circle cx="192" cy="362" r="1.05" />
                  <circle cx="210" cy="360" r="1.2" />
                  <path d="M188 334L194 338M206 338L212 334M184 346L190 345M210 345L216 346" />
                </g>
                <circle class="region-hit" cx="200" cy="342" r="31" fill="transparent" pointer-events="all" />
              </g>

              <!-- 膝、踝：紫红微粒与细线圈，只标记负重关节，不再把所有关节做成机械晶体。 -->
              <g
                class="region region--joints"
                :class="regionClass('joints')"
                role="button"
                tabindex="0"
                aria-label="关节热区：点击查看低嘌呤与关节养护建议"
                data-hotspot="joints"
                @pointerenter="enter('joints')"
                @pointerleave="leave('joints')"
                @click.stop="choose('joints')"
                @keydown.enter.prevent="choose('joints')"
                @keydown.space.prevent="choose('joints')"
              >
                <g v-for="(joint, index) in joints" :key="`joint-${index}`" class="joint-node">
                  <circle class="joint-halo" :cx="joint.x" :cy="joint.y" r="15" fill="url(#ha-joint-halo)" />
                  <circle class="joint-ring" :cx="joint.x" :cy="joint.y" r="8" />
                  <circle class="joint-core" :cx="joint.x" :cy="joint.y" r="3.1" fill="url(#ha-joint-fill)" />
                  <circle
                    v-for="(particle, pIndex) in joint.particles"
                    :key="`particle-${index}-${pIndex}`"
                    class="joint-particle"
                    :cx="particle.x"
                    :cy="particle.y"
                    :r="particle.r"
                  />
                  <circle class="joint-hit" :cx="joint.x" :cy="joint.y" r="16" fill="transparent" pointer-events="all" />
                </g>
              </g>

              <!-- 免疫护盾：只沿人体左右两侧包裹的双层珊瑚红点阵/弧线，不横穿腰腹。 -->
              <g
                v-if="active.immune"
                class="region region--immune"
                :class="regionClass('immune')"
                role="button"
                tabindex="0"
                :aria-label="`免疫护盾：${immuneLabel}`"
                data-hotspot="immune"
                @pointerenter="enter('immune')"
                @pointerleave="leave('immune')"
                @click.stop="choose('immune')"
                @keydown.enter.prevent="choose('immune')"
                @keydown.space.prevent="choose('immune')"
              >
                <path
                  class="immune-shield immune-shield--outer"
                  d="M146 176C104 209 80 275 70 352C61 431 69 515 93 588C106 630 122 662 139 680"
                  fill="none"
                  stroke="url(#ha-shield-stroke)"
                  stroke-width="1.9"
                  stroke-dasharray="2 8"
                  stroke-linecap="round"
                  filter="url(#ha-front-glow)"
                />
                <path
                  class="immune-shield immune-shield--outer"
                  d="M254 176C296 209 320 275 330 352C339 431 331 515 307 588C294 630 278 662 261 680"
                  fill="none"
                  stroke="url(#ha-shield-stroke)"
                  stroke-width="1.9"
                  stroke-dasharray="2 8"
                  stroke-linecap="round"
                  filter="url(#ha-front-glow)"
                />
                <path
                  class="immune-shield immune-shield--inner"
                  d="M154 194C117 225 96 284 88 355C81 426 89 498 110 562C122 600 136 630 151 653"
                  fill="none"
                  stroke="url(#ha-shield-stroke)"
                  stroke-width="1.05"
                  stroke-dasharray="9 15"
                  stroke-linecap="round"
                />
                <path
                  class="immune-shield immune-shield--inner"
                  d="M246 194C283 225 304 284 312 355C319 426 311 498 290 562C278 600 264 630 249 653"
                  fill="none"
                  stroke="url(#ha-shield-stroke)"
                  stroke-width="1.05"
                  stroke-dasharray="9 15"
                  stroke-linecap="round"
                />
                <g class="immune-nodes">
                  <circle
                    v-for="(node, index) in shieldNodes"
                    :key="`node-${index}`"
                    :cx="node.x"
                    :cy="node.y"
                    :r="node.r"
                  />
                </g>
                <path
                  class="immune-hit"
                  d="M146 176C104 209 80 275 70 352C61 431 69 515 93 588C106 630 122 662 139 680M254 176C296 209 320 275 330 352C339 431 331 515 307 588C294 630 278 662 261 680"
                  fill="none"
                  stroke="transparent"
                  stroke-width="18"
                  pointer-events="stroke"
                />
              </g>

              <!-- 中医经络层：暖金细线从躯干贯穿四肢，穴位光点只做视觉提示。 -->
              <g class="meridian-layer" aria-hidden="true" pointer-events="none">
                <g class="meridian-lines meridian-lines--base">
                  <path
                    v-for="(path, index) in meridianPaths"
                    :key="`meridian-base-${index}`"
                    :d="path.d"
                    class="meridian-line"
                  />
                </g>
                <g class="meridian-lines meridian-lines--flow">
                  <path
                    v-for="(path, index) in meridianPaths"
                    :key="`meridian-flow-${index}`"
                    :d="path.d"
                    class="meridian-line meridian-line--flow"
                    :style="{ animationDelay: `${index * -0.55}s` }"
                  />
                </g>
                <g class="meridian-points">
                  <circle
                    v-for="(point, index) in acupoints"
                    :key="`acupoint-${index}`"
                    class="acupoint"
                    :cx="point.x"
                    :cy="point.y"
                    :r="point.r"
                    :style="{ animationDelay: `${index * -0.37}s` }"
                  />
                  <circle
                    v-for="(point, index) in acupoints.filter((_, pointIndex) => pointIndex % 6 === 0)"
                    :key="`acupoint-halo-${index}`"
                    class="acupoint-halo"
                    :cx="point.x"
                    :cy="point.y"
                    :r="point.r * 3.6"
                    :style="{ animationDelay: `${index * -0.8}s` }"
                  />
                </g>
              </g>
            </svg>
          </div>
        </div>

        <i class="anatomy-scanline" aria-hidden="true" />
      </div>
    </div>

    <button
      v-if="active.immune"
      type="button"
      class="shield-tag"
      :title="`过敏原护盾：${immuneLabel}`"
      @click.stop="choose('immune')"
      @pointerenter="enter('immune')"
      @pointerleave="leave('immune')"
    >
      <i aria-hidden="true" />
      <span>
        <small>ALLERGEN DEFENSE</small>
        <strong>过敏原护盾 · {{ immuneLabel }}</strong>
      </span>
      <b aria-hidden="true" />
    </button>

    <div v-if="variant === 'holo'" class="anatomy-hint" aria-hidden="true">
      <span>拖拽旋转</span>
      <i></i>
      <span>滚轮缩放</span>
      <i></i>
      <span>双击复位</span>
    </div>
  </div>
</template>

<style scoped>
.health-anatomy {
  position: absolute;
  inset: 0;
  container-type: size;
  overflow: hidden;
  pointer-events: none;
  user-select: none;
}

.anatomy-stage {
  position: absolute;
  inset: 0;
  pointer-events: auto;
}

.is-holo .anatomy-stage {
  cursor: grab;
  touch-action: none;
}

.is-holo.is-dragging .anatomy-stage {
  cursor: grabbing;
}

.anatomy-body-pos {
  position: absolute;
  top: 6.5%;
  left: 50%;
  height: min(calc(100cqh - 126px), calc((100cqw - 210px) * 1.75));
  aspect-ratio: 400 / 700;
  transform: translateX(-50%);
  transform-style: preserve-3d;
  pointer-events: auto;
  transition: height 0.25s ease;
}

.is-flat .anatomy-body-pos {
  top: 6%;
  height: min(calc(100cqh - 118px), calc((100cqw - 196px) * 1.75));
}

.is-holo .anatomy-body-pos {
  perspective: 1100px;
}

.anatomy-auto,
.anatomy-rotor {
  position: absolute;
  inset: 0;
  transform-style: preserve-3d;
}

.is-holo .anatomy-auto {
  animation: anatomy-sway 14s ease-in-out infinite;
}

.anatomy-rotor {
  transform: rotateX(var(--anatomy-pitch, 0deg)) rotateY(var(--anatomy-yaw, 0deg))
    scale(var(--anatomy-zoom, 1));
}

.anatomy-layer {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: visible;
  pointer-events: none;
}

.anatomy-layer--back {
  z-index: 1;
}

.anatomy-layer--front {
  z-index: 3;
  pointer-events: auto;
}

.is-holo .anatomy-layer--back {
  transform: translateZ(-18px);
}

.is-holo .anatomy-layer--front {
  transform: translateZ(14px);
}

/* ---------- 半透明医学玻璃人体与内部叠加层 ---------- */
.anatomy-glass-body {
  opacity: 0.94;
  pointer-events: none;
}

.anatomy-glass-body use {
  fill: url(#ha-body-glass);
  stroke: url(#ha-body-edge);
  stroke-width: 1.15;
  stroke-linejoin: round;
}

.anatomy-face-mask {
  fill: url(#ha-face-mask);
  stroke: none;
  filter: blur(0.3px);
}

.anatomy-body-outline {
  pointer-events: none;
  opacity: 0.78;
}

.anatomy-body-outline use {
  fill: none;
  stroke: url(#ha-body-edge);
  stroke-width: 1.35;
  stroke-linejoin: round;
  filter: drop-shadow(0 0 3px rgba(83, 226, 255, 0.4));
}

.anatomy-hand-detail {
  pointer-events: none;
}

.anatomy-hand-detail use {
  fill: none;
  stroke: rgba(160, 243, 255, 0.58);
  stroke-width: 0.78;
  stroke-linecap: round;
}

.anatomy-face-lines {
  fill: none;
  stroke: rgba(163, 244, 255, 0.46);
  stroke-width: 0.72;
  stroke-linecap: round;
  stroke-linejoin: round;
  opacity: 0.78;
  pointer-events: none;
}

.anatomy-brain {
  opacity: 0.48;
}

.anatomy-brain path:first-child {
  stroke: rgba(190, 196, 190, 0.22);
  stroke-width: 0.7;
}

.anatomy-brain path:not(:first-child) {
  fill: none;
  stroke: rgba(190, 198, 192, 0.17);
  stroke-width: 0.7;
  stroke-linecap: round;
}

.anatomy-lungs path:first-child,
.anatomy-lungs path:nth-child(2) {
  stroke: rgba(143, 168, 158, 0.34);
  stroke-width: 1.05;
}

.anatomy-lungs path:not(:first-child):not(:nth-child(2)) {
  fill: none;
  stroke: rgba(148, 171, 160, 0.22);
  stroke-width: 0.8;
  stroke-linecap: round;
}

.anatomy-soft-organs > path:first-child,
.anatomy-soft-organs > path.pancreas,
.anatomy-soft-organs > path.kidney,
.anatomy-soft-organs > ellipse.bladder {
  stroke: rgba(155, 136, 119, 0.3);
  stroke-width: 0.8;
}

.anatomy-soft-organs > path:not(:first-child):not(.pancreas):not(.kidney) {
  fill: none;
  stroke: rgba(150, 128, 110, 0.25);
  stroke-width: 0.8;
  stroke-linecap: round;
}

.anatomy-soft-organs .pancreas {
  stroke: rgba(172, 143, 97, 0.28);
}

.anatomy-soft-organs .kidney {
  stroke: rgba(139, 130, 118, 0.3);
}

.anatomy-soft-organs .intestines path {
  fill: none;
  stroke: rgba(153, 127, 108, 0.3);
  stroke-width: 2;
  stroke-linecap: round;
}

.anatomy-soft-organs .bladder {
  fill: rgba(100, 120, 118, 0.12);
  stroke: rgba(133, 156, 151, 0.3);
}

.anatomy-spine {
  pointer-events: none;
}

.anatomy-spine .spine-line {
  fill: none;
  stroke: rgba(190, 204, 194, 0.28);
  stroke-width: 1.7;
  stroke-linecap: round;
  filter: drop-shadow(0 0 3px rgba(126, 161, 156, 0.24));
}

.anatomy-spine .spine-vertebrae {
  fill: none;
  stroke: rgba(186, 202, 193, 0.26);
  stroke-width: 1;
  stroke-linecap: round;
}

.anatomy-spine .spine-ribs {
  fill: none;
  stroke: rgba(144, 169, 162, 0.15);
  stroke-width: 0.7;
  stroke-linecap: round;
}

.anatomy-vessels path {
  fill: none;
  stroke-width: 1.1;
  stroke-linecap: round;
  opacity: 0.36;
}

.anatomy-vessels .artery {
  stroke: #9c5554;
  stroke-dasharray: 220;
  animation: blood-flow 9s linear infinite;
}

.anatomy-vessels .vein {
  stroke: #6f8f92;
  opacity: 0.28;
}

/* ---------- 器官热区 ---------- */
/* ---------- 中医经络：暖金细线与穴位微光 ---------- */
.meridian-layer {
  pointer-events: none;
}

.meridian-lines {
  fill: none;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.meridian-line {
  fill: none;
  stroke: url(#ha-meridian-gold);
  stroke-width: 1.12;
  opacity: 0.56;
  filter: drop-shadow(0 0 2.4px rgba(213, 173, 92, 0.28));
}

.meridian-line--flow {
  stroke: #f2dca2;
  stroke-width: 0.78;
  stroke-dasharray: 2 24;
  opacity: 0.72;
  animation: meridian-flow 9s linear infinite;
  filter: drop-shadow(0 0 2.8px rgba(235, 193, 99, 0.44));
}

.meridian-points {
  filter: drop-shadow(0 0 3px rgba(223, 180, 91, 0.5));
}

.acupoint {
  fill: #f4dda4;
  opacity: 0.72;
  animation: acupoint-pulse 4.2s ease-in-out infinite;
}

.acupoint-halo {
  fill: none;
  stroke: rgba(228, 192, 116, 0.28);
  stroke-width: 0.5;
  opacity: 0.36;
  transform-box: fill-box;
  transform-origin: center;
  animation: acupoint-halo 5.4s ease-in-out infinite;
}

@keyframes meridian-flow {
  from {
    stroke-dashoffset: 0;
  }
  to {
    stroke-dashoffset: -104;
  }
}

@keyframes acupoint-pulse {
  0%,
  100% {
    opacity: 0.38;
  }
  50% {
    opacity: 0.88;
  }
}

@keyframes acupoint-halo {
  0%,
  100% {
    opacity: 0.16;
    transform: scale(0.92);
  }
  50% {
    opacity: 0.46;
    transform: scale(1.12);
  }
}

.region {
  cursor: pointer;
  outline: none;
}

.region:focus-visible .region-halo,
.region:focus-visible .joint-halo,
.region:focus-visible .joint-ring,
.region:focus-visible .immune-shield--inner,
.shield-tag:focus-visible {
  opacity: 1;
  animation: anatomy-focus 1.4s ease-in-out infinite;
}

.region-halo {
  opacity: 0.4;
  filter: blur(3.2px);
  transition: opacity 0.25s ease;
}

.organ {
  opacity: 0.64;
  filter: blur(0.5px) saturate(0.92);
  mix-blend-mode: normal;
  transform-box: fill-box;
  transform-origin: center;
  transition: opacity 0.28s ease, filter 0.28s ease;
}

.heart-ring,
.organ-ring {
  fill: none;
  stroke: rgba(255, 151, 121, 0.66);
  stroke-width: 0.9;
  stroke-dasharray: 2.5 4;
  opacity: 0.48;
  pointer-events: none;
}

.organ-ring--stomach {
  stroke: rgba(255, 177, 93, 0.58);
}

.metabolic-ring {
  fill: none;
  stroke: rgba(255, 215, 122, 0.7);
  stroke-width: 0.9;
  stroke-dasharray: 2 3.5;
  opacity: 0.5;
  pointer-events: none;
}

.metabolic-satellites {
  fill: rgba(255, 226, 148, 0.9);
  filter: drop-shadow(0 0 3px rgba(255, 193, 78, 0.82));
  opacity: 0.62;
  pointer-events: none;
}

.metabolic-satellites path {
  fill: none;
  stroke: rgba(255, 215, 122, 0.48);
  stroke-width: 0.7;
  stroke-linecap: round;
}

.organ-detail {
  fill: none;
  stroke: rgba(206, 194, 175, 0.34);
  stroke-width: 1.05;
  stroke-linecap: round;
  opacity: 0.52;
}

.organ-detail--soft {
  stroke: rgba(180, 151, 124, 0.32);
}

.region--stomach .organ-detail {
  stroke: rgba(205, 178, 142, 0.38);
}

.rugae {
  fill: none;
  stroke: rgba(194, 166, 125, 0.32);
  stroke-width: 0.9;
  stroke-linecap: round;
  opacity: 0.48;
}

.region--cardiovascular .heart-vessels path {
  fill: none;
  stroke: rgba(173, 85, 84, 0.5);
  stroke-width: 1.7;
  stroke-linecap: round;
}

.region--cardiovascular .heart-artery {
  stroke: rgba(195, 149, 91, 0.52) !important;
  stroke-width: 1.1 !important;
}

.region--cardiovascular .heart-vessels {
  opacity: 0.55;
  transition: opacity 0.28s ease;
}

.region--cardiovascular .on .heart-vessels,
.region--cardiovascular.is-on .heart-vessels,
.region--cardiovascular.is-selected .heart-vessels {
  opacity: 1;
}

.ecg-line,
.glucose-line {
  fill: none;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
  opacity: 0.36;
  stroke-dasharray: 360;
  animation: ecg-draw 3.4s linear infinite;
}

.ecg-line {
  stroke: #d7bb84;
}

.glucose-line {
  stroke: #ddc58b;
  stroke-dasharray: 200;
  animation: glucose-draw 4.2s linear infinite;
}

.gastric-wave {
  fill: none;
  stroke: rgba(192, 157, 106, 0.5);
  stroke-width: 1.05;
  stroke-linecap: round;
  stroke-dasharray: 3 5;
  opacity: 0.2;
  animation: gastric-drift 4.8s linear infinite;
}

.heat-particles {
  fill: rgba(255, 176, 143, 0.9);
  filter: drop-shadow(0 0 3px rgba(255, 104, 92, 0.68));
  opacity: 0.52;
  pointer-events: none;
}

.heat-particles--stomach {
  fill: rgba(255, 194, 116, 0.92);
  filter: drop-shadow(0 0 3px rgba(255, 143, 58, 0.7));
}

.region.is-on .heat-particles {
  opacity: 0.66;
  animation: heat-particle-breathe 2.4s ease-in-out infinite;
}

.region--cardiovascular.is-on .heat-particles {
  fill: rgba(204, 163, 150, 0.76);
  filter: drop-shadow(0 0 4px rgba(165, 88, 84, 0.62));
}

.region--metabolic.is-on .heat-particles {
  fill: rgba(226, 205, 159, 0.78);
  filter: drop-shadow(0 0 4px rgba(186, 150, 83, 0.6));
}

.region.is-on .gastric-wave {
  opacity: 0.82;
}

.glucose-dot {
  fill: #fff1bd;
  opacity: 0.35;
  filter: drop-shadow(0 0 5px #ffd65f);
}

.metabolic-core {
  fill: #fff1b0;
  opacity: 0.78;
  filter: drop-shadow(0 0 8px #ffd35e);
  transform-box: fill-box;
  transform-origin: center;
}

.region.is-on .organ {
  opacity: 0.62;
  filter: blur(0.45px) saturate(0.98) drop-shadow(0 0 7px rgba(208, 191, 160, 0.24));
  animation: organ-breathe 2.6s ease-in-out infinite;
}

.region--cardiovascular.is-on .organ {
  filter: saturate(1.04) drop-shadow(0 0 7px rgba(165, 82, 81, 0.5));
  animation: heart-beat 1.25s ease-in-out infinite;
}

.region--stomach.is-on .organ {
  filter: saturate(0.95) drop-shadow(0 0 7px rgba(156, 119, 80, 0.46));
}

.region--metabolic.is-on .organ {
  filter: saturate(0.98) drop-shadow(0 0 7px rgba(185, 151, 87, 0.46));
}

.region.is-on .region-halo {
  opacity: 1;
  animation: halo-breathe 2.6s ease-in-out infinite;
}

/* 目标焦点：不改变疾病风险色，只叠加青色目标光环 */
.region.is-goal {
  --goal-glow: rgba(147, 193, 186, 0.5);
}

/* 疾病热区已激活时保留红/金/橙风险色；目标只负责叠加青色目标焦点 */
.region.is-goal:not(.is-on) .region-halo {
  opacity: 0.4;
  animation: goal-halo-breathe 2.2s ease-in-out infinite;
}

.region.is-goal:not(.is-on) .organ {
  opacity: 0.66;
  filter: drop-shadow(0 0 5px rgba(147, 193, 186, 0.32));
}

@keyframes goal-halo-breathe {
  0%,
  100% {
    opacity: 0.28;
  }
  50% {
    opacity: 0.7;
  }
}

.region.is-on .ecg-line {
  opacity: 0.95;
}

.region.is-on .glucose-line {
  opacity: 0.95;
}

.region.is-on .glucose-dot {
  opacity: 1;
  animation: dot-blink 1.5s ease-in-out infinite;
}

.region.is-on .metabolic-core {
  opacity: 1;
  animation: core-pulse 1.8s ease-in-out infinite;
}

.region.is-on .metabolic-ring,
.region.is-on .heart-ring,
.region.is-on .organ-ring {
  opacity: 0.95;
  animation: ring-breathe 2.4s ease-in-out infinite;
}

.region.is-on .metabolic-satellites {
  opacity: 1;
  animation: heat-particle-breathe 2.6s ease-in-out infinite;
}

.region.is-on .heart-artery {
  animation: vessel-pulse 2.2s ease-in-out infinite;
}

.region.is-on .rugae {
  opacity: 0.9;
}

.joint-halo,
.joint-ring,
.joint-core,
.joint-particle {
  opacity: 0.68;
  transition: opacity 0.28s ease;
}

.joint-halo {
  opacity: 0.48;
}

.joint-ring {
  fill: none;
  stroke: rgba(225, 151, 255, 0.78);
  stroke-width: 0.9;
  stroke-dasharray: 2 3;
}

.joint-core {
  filter: drop-shadow(0 0 5px rgba(216, 101, 255, 0.82));
  transform-box: fill-box;
  transform-origin: center;
}

.joint-particle {
  fill: rgba(255, 166, 226, 0.9);
  filter: drop-shadow(0 0 2.5px rgba(225, 87, 255, 0.62));
}

.joint-hit {
  opacity: 1;
}

.region.is-on .joint-halo {
  opacity: 1;
  animation: halo-breathe 2.2s ease-in-out infinite;
}

.region.is-on .joint-ring {
  opacity: 0.95;
  animation: joint-ring-spin 7s linear infinite;
  transform-box: fill-box;
  transform-origin: center;
}

.region.is-on .joint-core {
  opacity: 1;
  animation: joint-core-pulse 1.9s ease-in-out infinite;
}

.region.is-on .joint-particle {
  opacity: 0.95;
  animation: particle-float 2.8s ease-in-out infinite;
}

.immune-shield {
  pointer-events: none;
  transition: opacity 0.28s ease;
}

.immune-shield--outer {
  opacity: 0.78;
  animation: shield-breathe 3.8s ease-in-out infinite;
  filter: drop-shadow(0 0 6px rgba(255, 95, 104, 0.54));
}

.immune-shield--inner {
  opacity: 0.5;
  animation: shield-dash 12s linear infinite;
}

.immune-nodes {
  fill: #ffb2ad;
  opacity: 0.86;
  filter: drop-shadow(0 0 4px rgba(255, 92, 108, 0.9));
  animation: node-pulse 2.8s ease-in-out infinite;
}

.immune-hit {
  cursor: pointer;
}

.shield-tag {
  position: absolute;
  top: 19.5%;
  left: 1.4%;
  z-index: 7;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  max-width: 146px;
  padding: 6px 8px 6px 7px;
  border: 1px solid rgba(255, 117, 124, 0.48);
  border-radius: 8px;
  color: #ffd9d5;
  font: inherit;
  text-align: left;
  cursor: pointer;
  background: linear-gradient(135deg, rgba(62, 18, 34, 0.9), rgba(18, 29, 55, 0.9));
  box-shadow: 0 6px 18px rgba(34, 7, 20, 0.36), inset 0 0 12px rgba(255, 93, 109, 0.1);
  backdrop-filter: blur(7px);
}

.shield-tag > i {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  margin-top: 4px;
  border-radius: 50%;
  background: #ff8c90;
  box-shadow: 0 0 8px #ff5c6a, 0 0 0 3px rgba(255, 92, 106, 0.12);
}

.shield-tag > span {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.shield-tag small {
  overflow: hidden;
  color: #f0a0a7;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 7.4px;
  letter-spacing: 0.08em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shield-tag strong {
  overflow: hidden;
  color: #ffe2de;
  font-size: 10.2px;
  font-weight: 800;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.shield-tag > b {
  position: absolute;
  left: 100%;
  top: 27px;
  width: 58px;
  height: 1.4px;
  background: linear-gradient(90deg, rgba(255, 123, 129, 0.78), transparent);
}

.shield-tag:hover {
  border-color: rgba(255, 145, 145, 0.62);
  background: linear-gradient(135deg, rgba(72, 24, 40, 0.9), rgba(23, 35, 62, 0.88));
}

.region.is-hovered .organ,
.region.is-selected .organ {
  filter: brightness(1.22) saturate(1.28) drop-shadow(0 0 12px rgba(205, 248, 255, 0.65));
}

.region.is-hovered .joint-core,
.region.is-selected .joint-core {
  opacity: 1;
  filter: brightness(1.18) drop-shadow(0 0 9px rgba(255, 151, 235, 0.95));
}

.region.is-hovered .immune-shield,
.region.is-selected .immune-shield {
  opacity: 0.88;
}

.region.is-selected .organ {
  filter: brightness(1.15) saturate(1.2) drop-shadow(0 0 12px rgba(205, 248, 255, 0.5));
}

/* 上传体检单后的全局扫描：底层和热区同步增亮。 */
.is-scanning .anatomy-layer--back {
  filter: brightness(1.18) saturate(1.12);
}

.is-scanning .region.is-on .organ,
.is-scanning .region.is-on .joint-core,
.is-scanning .region.is-on .immune-shield {
  animation-duration: 1.05s;
}

.anatomy-scanline {
  position: absolute;
  left: 5%;
  right: 5%;
  top: 2%;
  z-index: 4;
  height: 2px;
  border-radius: 999px;
  background: linear-gradient(90deg, transparent, rgba(129, 247, 255, 0.85), rgba(255, 255, 255, 0.98), rgba(129, 247, 255, 0.85), transparent);
  box-shadow: 0 0 12px rgba(64, 225, 255, 0.95), 0 0 36px rgba(64, 225, 255, 0.5);
  opacity: 0.48;
  pointer-events: none;
  animation: anatomy-scan 5.2s linear infinite;
}

.anatomy-scanline::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  top: -15px;
  height: 32px;
  background: linear-gradient(180deg, transparent, rgba(74, 225, 255, 0.18));
}

.is-scanning .anatomy-scanline {
  opacity: 1;
  animation-duration: 2.1s;
}

.is-paused * {
  animation-play-state: paused !important;
}

.anatomy-hint {
  position: absolute;
  left: 50%;
  bottom: 2px;
  z-index: 7;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  transform: translateX(-50%);
  border: 1px solid rgba(115, 223, 255, 0.14);
  border-radius: 999px;
  color: rgba(122, 181, 207, 0.72);
  background: rgba(3, 24, 50, 0.5);
  font-size: 8.5px;
  white-space: nowrap;
  pointer-events: none;
}

.anatomy-hint i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: rgba(118, 218, 246, 0.55);
}

.anatomy-floor {
  position: absolute;
  left: 50%;
  bottom: 0.6%;
  z-index: 0;
  width: min(92%, 540px);
  height: 25%;
  transform: translateX(-50%);
  opacity: 0.94;
  pointer-events: none;
}

.floor-ring--outer {
  transform-box: fill-box;
  transform-origin: center;
  animation: floor-ring-breathe 4.6s ease-in-out infinite;
}

.floor-ring--dash {
  transform-box: fill-box;
  transform-origin: center;
  animation: floor-ring-spin 24s linear infinite;
}

.floor-ticks {
  fill: rgba(143, 242, 255, 0.7);
  stroke: rgba(143, 242, 255, 0.42);
  stroke-width: 1;
}

@keyframes floor-ring-breathe {
  0%,
  100% {
    opacity: 0.48;
  }
  50% {
    opacity: 1;
  }
}

@keyframes floor-ring-spin {
  to {
    transform: rotate(360deg);
  }
}

.anatomy-floor svg {
  width: 100%;
  height: 100%;
  overflow: visible;
}

.is-flat .anatomy-scanline {
  display: none;
}

@keyframes anatomy-sway {
  0%,
  100% {
    transform: rotateY(-5deg) rotateX(0.5deg);
  }
  50% {
    transform: rotateY(5deg) rotateX(-0.5deg);
  }
}

@keyframes anatomy-scan {
  0% {
    top: 3%;
    opacity: 0;
  }
  12% {
    opacity: 0.55;
  }
  85% {
    opacity: 0.55;
  }
  100% {
    top: 96%;
    opacity: 0;
  }
}

@keyframes blood-flow {
  from {
    stroke-dashoffset: 440;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes ecg-draw {
  from {
    stroke-dashoffset: 360;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes glucose-draw {
  from {
    stroke-dashoffset: 200;
  }
  to {
    stroke-dashoffset: 0;
  }
}

@keyframes organ-breathe {
  0%,
  100% {
    opacity: 0.86;
  }
  50% {
    opacity: 1;
  }
}

@keyframes heart-beat {
  0%,
  100% {
    opacity: 0.86;
    transform: scale(0.98);
  }
  8% {
    opacity: 1;
    transform: scale(1.035);
  }
  16% {
    transform: scale(1);
  }
  55% {
    opacity: 0.94;
    transform: scale(0.995);
  }
}

@keyframes halo-breathe {
  0%,
  100% {
    opacity: 0.5;
  }
  50% {
    opacity: 1;
  }
}

@keyframes core-pulse {
  0%,
  100% {
    opacity: 0.55;
    transform: scale(0.9);
  }
  50% {
    opacity: 1;
    transform: scale(1.14);
  }
}

@keyframes ring-breathe {
  0%,
  100% {
    opacity: 0.5;
  }
  50% {
    opacity: 1;
  }
}

@keyframes dot-blink {
  0%,
  100% {
    opacity: 0.45;
  }
  50% {
    opacity: 1;
  }
}

@keyframes joint-ring-spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@keyframes joint-core-pulse {
  0%,
  100% {
    opacity: 0.75;
    transform: scale(0.92);
  }
  50% {
    opacity: 1;
    transform: scale(1.08);
  }
}

@keyframes particle-float {
  0%,
  100% {
    opacity: 0.45;
  }
  50% {
    opacity: 1;
  }
}

@keyframes vessel-pulse {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

@keyframes shield-breathe {
  0%,
  100% {
    opacity: 0.58;
  }
  50% {
    opacity: 0.92;
  }
}

@keyframes gastric-drift {
  from {
    stroke-dashoffset: 0;
  }
  to {
    stroke-dashoffset: -48;
  }
}

@keyframes heat-particle-breathe {
  0%,
  100% {
    opacity: 0.38;
  }
  50% {
    opacity: 0.94;
  }
}

@keyframes shield-dash {
  from {
    stroke-dashoffset: 0;
  }
  to {
    stroke-dashoffset: -160;
  }
}

@keyframes node-pulse {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

@keyframes anatomy-focus {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

@media (max-width: 760px) {
  .anatomy-hint,
  .shield-tag {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .is-holo .anatomy-auto,
  .anatomy-vessels .artery,
  .ecg-line,
  .glucose-line,
  .region.is-on .organ,
  .region.is-on .region-halo,
  .region.is-on .joint-halo,
  .region.is-on .joint-ring,
  .region.is-on .joint-core,
  .region.is-on .joint-particle,
  .immune-shield,
  .immune-nodes,
  .gastric-wave,
  .heat-particles,
  .meridian-line--flow,
  .acupoint,
  .acupoint-halo,
  .anatomy-scanline {
    animation: none;
  }
}
</style>
