<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { PantryItem, RecipePlan } from '@/api/types'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { normalizeAllergenName } from '@/utils/allergen'
import PantryKitchen2D from '@/components/PantryKitchen2D.vue'

interface KitchenProfile {
  conditions?: string[]
  goals?: string[]
  allergies?: string[]
  notes?: string
  conditionLabels?: string[]
  goalLabels?: string[]
}

interface KitchenWeather {
  city?: string
  emoji?: string
  temperature?: number | string
  description?: string
  condition?: string
  severe?: boolean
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
    weather?: KitchenWeather
    theme?: 'clay' | 'tech'
    cabinetOpen?: boolean
    selectedId?: number | null
    immersive?: boolean
    hudHeight?: number
    footerHeight?: number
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
    /** 用户主动选择“轻量 2D”时生效；手机端默认仍优先加载 3D。 */
    prefer2D?: boolean
  }>(),
  {
    items: () => [],
    profile: () => ({}),
    plan: null,
    planning: false,
    cooking: false,
    cookTick: 0,
    celebrateTick: 0,
    weather: () => ({}),
    theme: 'clay',
    cabinetOpen: false,
    selectedId: null,
    immersive: false,
    hudHeight: 104,
    footerHeight: 0,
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
    prefer2D: false,
  },
)

const emit = defineEmits<{
  'update:selectedId': [id: number | null]
  'update:cabinetOpen': [open: boolean]
  chef: []
  'open-chat': []
  ready: []
  error: []
  'toggle-book': []
}>()

const { width } = useBreakpoint()

/* Three.js 场景是独立 chunk：只有桌面端且 WebGL 可用时才动态 import */
const Scene3D = shallowRef<any>(null)
const sceneFailed = ref(false)
const sceneReady = ref(false)
const webglSupported = ref(true)
const loadingScene = ref(false)
const sceneRef = ref<any>(null)
const bubble = ref('')
const bubbleVisible = ref(false)
let bubbleTimer: number | undefined

const force2D = computed(() => props.prefer2D || !webglSupported.value || sceneFailed.value)

function supportsWebGL() {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'))
  } catch {
    return false
  }
}

async function loadScene3D() {
  if (Scene3D.value || loadingScene.value || sceneFailed.value || !webglSupported.value) return
  loadingScene.value = true
  try {
    const module = await import('@/components/PantryKitchenScene3D.vue')
    Scene3D.value = module.default
  } catch (error) {
    console.error('[PantryKitchen3D] Three.js scene load failed', error)
    sceneFailed.value = true
    sceneReady.value = false
    emit('error')
  } finally {
    loadingScene.value = false
  }
}

function onSceneReady() {
  sceneReady.value = true
  emit('ready')
}

function onSceneError() {
  sceneFailed.value = true
  sceneReady.value = false
  emit('error')
}

function statusLabel(item: PantryItem) {
  if (item.status_text) return item.status_text
  if (item.status === 'expired') return '已过期'
  if (item.status === 'expiring') return '临期'
  if (item.status === 'no_expiry') return '未设置保质期'
  return '新鲜'
}

function buildChefBubble() {
  const items = props.items || []
  const profile = props.profile || {}
  const weather = props.weather || {}
  const allergies = (profile.allergies || []).map((item) => normalizeAllergenName(String(item))).filter(Boolean)
  const conditions = profile.conditions || []
  const goals = profile.goals || []
  const labels = profile.conditionLabels || []
  const goalLabels = profile.goalLabels || []

  let profileHint = ''
  if (allergies.length) {
    profileHint = `已按健康画像避开${allergies.slice(0, 3).join('、')}过敏原。`
  } else if (conditions.some((item) => item === 'gout') || labels.some((item) => item.includes('痛风'))) {
    profileHint = '痛风期会少安排浓汤和高嘌呤食材。'
  } else if (goals.some((item) => item === 'weight_loss' || item === 'fat_loss') || goalLabels.some((item) => item.includes('减脂'))) {
    profileHint = '减脂期优先高蛋白、低脂搭配。'
  } else if (conditions.some((item) => item === 'hypertension') || labels.some((item) => item.includes('高血压'))) {
    profileHint = '高血压画像会优先少盐少油搭配。'
  }

  const weatherHint = weather.city
    ? `今日${weather.city} ${weather.temperature ?? '--'}℃ ${weather.description || ''}，`
    : ''

  if (!items.length) {
    return `${weatherHint}食材柜还空着，先点击「语音」或「拍照 / 小票」录入食材吧。${profileHint}`
  }

  const expired = items.filter((item) => item.status === 'expired')
  if (expired.length) {
    return `${weatherHint}${expired[0].name}已过期，建议立即清理、不要食用。${profileHint}`
  }

  const expiring = items
    .filter((item) => item.status === 'expiring')
    .sort((a, b) => Number(a.days_left ?? 999) - Number(b.days_left ?? 999))
  if (expiring.length) {
    const item = expiring[0]
    const days = Number(item.days_left)
    const when = Number.isFinite(days) ? (days <= 0 ? '今天' : `还有${Math.max(0, Math.round(days))}天`) : '即将'
    return `${weatherHint}${item.name}${when}到期，建议今天优先消耗。${profileHint}`
  }

  const soon = [...items].sort((a, b) => Number(a.days_left ?? 999) - Number(b.days_left ?? 999))[0]
  const days = Number(soon?.days_left)
  if (soon && Number.isFinite(days) && days <= 5) {
    return `${weatherHint}${soon.name}还有${Math.round(days)}天到期，建议优先安排。${profileHint}`
  }
  return `${weatherHint}食材柜里 ${items.length} 种食材状态不错，今天想吃点什么？${profileHint}`
}

function handleChefClick() {
  bubble.value = buildChefBubble()
  bubbleVisible.value = true
  window.clearTimeout(bubbleTimer)
  bubbleTimer = window.setTimeout(() => {
    bubbleVisible.value = false
  }, 7000)
  emit('chef')
}

function closeBubble() {
  bubbleVisible.value = false
  window.clearTimeout(bubbleTimer)
}

function openChat() {
  closeBubble()
  emit('open-chat')
}

function selectItem(item: PantryItem) {
  bubbleVisible.value = false
  emit('update:selectedId', props.selectedId === item.id ? null : item.id)
}

function toggleCabinet() {
  emit('update:cabinetOpen', !props.cabinetOpen)
}

function resetView() {
  sceneRef.value?.resetView?.()
}

function triggerWave() {
  sceneRef.value?.triggerWave?.()
}

function startCookSequence() {
  sceneRef.value?.startCookSequence?.()
}

function openBubble() {
  bubble.value = buildChefBubble()
  bubbleVisible.value = true
}

/** 2D 模式下用户点击“切换 3D”：重新检测 WebGL 并重试加载场景。 */
async function retry3D() {
  webglSupported.value = supportsWebGL()
  if (!webglSupported.value) return
  Scene3D.value = null
  sceneFailed.value = false
  sceneReady.value = false
  await loadScene3D()
}

watch(force2D, (value) => {
  if (value) sceneReady.value = false
})

watch(
  () => props.items,
  (items) => {
    if (props.selectedId !== null && !items.some((item) => item.id === props.selectedId)) {
      emit('update:selectedId', null)
    }
  },
)

watch(
  () => props.plan?.plan_id,
  () => {
    bubbleVisible.value = false
  },
)

watch(width, () => {
  loadScene3D()
})

watch(
  () => props.prefer2D,
  (prefer2D) => {
    if (!prefer2D && !force2D.value) loadScene3D()
  },
)

onMounted(() => {
  webglSupported.value = supportsWebGL()
  if (!webglSupported.value) {
    sceneFailed.value = true
    sceneReady.value = false
    emit('error')
  }
  // 手机端也优先加载 3D；只有 WebGL 不可用、加载失败或用户主动选“轻量 2D”时才降级。
  if (webglSupported.value) loadScene3D()
})

onBeforeUnmount(() => {
  window.clearTimeout(bubbleTimer)
})

defineExpose({
  resetView,
  triggerWave,
  startCookSequence,
  openBubble,
  closeBubble,
  retry3D,
})
</script>

<template>
  <div class="kitchen-canvas">
    <PantryKitchen2D
      v-if="force2D"
      :items="items"
      :selected-id="selectedId"
      :cabinet-open="cabinetOpen"
      :cooking="cooking"
      :planning="planning"
      :cook-tick="cookTick"
      :theme="theme"
      @select="selectItem"
      @chef="handleChefClick"
      @toggle-cabinet="toggleCabinet"
      @book="emit('toggle-book')"
    />
    <component
      :is="Scene3D"
      v-else-if="Scene3D"
      ref="sceneRef"
      :items="items"
      :profile="profile"
      :plan="plan"
      :planning="planning"
      :cooking="cooking"
      :cook-tick="cookTick"
      :celebrate-tick="celebrateTick"
      :theme="theme"
      :immersive="true"
      :hud-height="hudHeight"
      :footer-height="footerHeight"
      :cabinet-open="cabinetOpen"
      :selected-id="selectedId"
      :drawer-open="drawerOpen"
      :book-open="bookOpen"
      :book-page="bookPage"
      :book-page-count="bookPageCount"
      :book-page-title="bookPageTitle"
      :book-page-subtitle="bookPageSubtitle"
      :book-page-lines="bookPageLines"
      :compact-labels="compactLabels"
      :cook-meal-index="cookMealIndex"
      :cook-ingredients="cookIngredients"
      @select-chef="handleChefClick"
      @select-item="selectItem"
      @toggle-cabinet="toggleCabinet"
      @toggle-book="emit('toggle-book')"
      @ready="onSceneReady"
      @error="onSceneError"
    />

    <div v-if="!force2D && (loadingScene || !sceneReady)" class="kitchen-canvas-loading">
      <span class="canvas-spinner"></span>
      <span>正在搭建 3D 智膳厨房…</span>
    </div>

    <div v-if="force2D" class="kitchen-fallback-note">
      {{ sceneFailed || !webglSupported ? 'WebGL 不可用，已切换为轻量 2D 模式' : '轻量 2D 模式 · 可切换 3D' }}
    </div>

    <div
      v-if="bubbleVisible"
      class="kitchen-chef-bubble"
      role="status"
      :style="{ top: `calc(${hudHeight}px + 14px)` }"
    >
      <span class="bubble-avatar">👨‍🍳</span>
      <div class="bubble-copy">
        <p>{{ bubble }}</p>
        <div class="bubble-actions">
          <button type="button" @click="openChat">和厨师聊聊 →</button>
          <button type="button" class="bubble-close" aria-label="关闭提示" @click="closeBubble">×</button>
        </div>
      </div>
    </div>

    <div
      v-if="!force2D && sceneReady"
      class="kitchen-interaction-hint"
      :style="{ bottom: `calc(${footerHeight}px + 28px)` }"
    >
      <span>🖱 拖拽旋转 · 滚轮缩放</span>
      <span>👆 点击厨师、柜门、食材或菜谱书</span>
    </div>
  </div>
</template>

<style scoped>
.kitchen-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: #0e2c33;
}

.kitchen-canvas :deep(.k3d-host),
.kitchen-canvas :deep(.kitchen-2d) {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.kitchen-canvas-loading {
  position: absolute;
  inset: 0;
  z-index: 4;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: #fff7e8;
  font-size: 13px;
  letter-spacing: 0.08em;
  background: radial-gradient(circle at 50% 42%, rgba(87, 160, 146, 0.38), rgba(9, 31, 37, 0.92) 68%);
}

.canvas-spinner {
  width: 34px;
  height: 34px;
  border: 3px solid rgba(255, 255, 255, 0.22);
  border-top-color: #ffd08a;
  border-radius: 50%;
  animation: kitchen-canvas-spin 0.9s linear infinite;
}

@keyframes kitchen-canvas-spin {
  to { transform: rotate(360deg); }
}

.kitchen-fallback-note {
  position: absolute;
  left: 18px;
  bottom: 18px;
  z-index: 5;
  padding: 8px 12px;
  border-radius: 999px;
  color: #9bf0da;
  font-size: 12px;
  background: rgba(10, 34, 39, 0.72);
  border: 1px solid rgba(155, 240, 218, 0.25);
  backdrop-filter: blur(10px);
}

.kitchen-chef-bubble {
  position: absolute;
  left: clamp(16px, 4vw, 48px);
  top: clamp(98px, 14vh, 164px);
  z-index: 8;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  max-width: min(480px, calc(100% - 32px));
  padding: 14px 16px;
  border-radius: 22px 22px 22px 6px;
  color: #25392f;
  background: linear-gradient(145deg, rgba(255, 253, 243, 0.97), rgba(245, 255, 249, 0.94));
  border: 1px solid rgba(255, 255, 255, 0.8);
  box-shadow: 0 16px 44px rgba(5, 25, 28, 0.34);
  backdrop-filter: blur(16px);
  animation: bubble-in 0.25s ease-out;
}

@keyframes bubble-in {
  from { opacity: 0; transform: translateY(8px) scale(0.97); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.bubble-avatar {
  flex: 0 0 auto;
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  font-size: 25px;
  border-radius: 50%;
  background: #ffe9bf;
  box-shadow: inset 0 -3px 0 rgba(205, 154, 71, 0.15);
}

.bubble-copy {
  min-width: 0;
}

.bubble-copy p {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
}

.bubble-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
}

.bubble-actions button {
  border: 0;
  cursor: pointer;
  font: inherit;
}

.bubble-actions button:first-child {
  padding: 7px 12px;
  border-radius: 999px;
  color: #fffaf0;
  font-size: 12px;
  font-weight: 700;
  background: linear-gradient(135deg, #2c8f7c, #176a62);
}

.bubble-close {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  color: #5c6e63;
  font-size: 18px;
  line-height: 1;
  background: rgba(100, 120, 106, 0.1);
}

.kitchen-interaction-hint {
  position: absolute;
  left: 50%;
  bottom: 108px;
  z-index: 6;
  display: flex;
  gap: 16px;
  transform: translateX(-50%);
  padding: 7px 14px;
  border-radius: 999px;
  color: rgba(255, 247, 232, 0.74);
  font-size: 12px;
  white-space: nowrap;
  background: rgba(7, 26, 31, 0.46);
  border: 1px solid rgba(255, 255, 255, 0.1);
  backdrop-filter: blur(8px);
  pointer-events: none;
}

@media (max-width: 767px) {
  .kitchen-interaction-hint {
    display: none;
  }

  .kitchen-chef-bubble {
    left: 12px;
    right: 12px;
    top: 14px;
    max-width: none;
  }
}
</style>
