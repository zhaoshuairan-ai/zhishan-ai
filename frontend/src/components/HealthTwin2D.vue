<script setup lang="ts">
import { ref } from 'vue'
import HealthTwinDashboard from '@/components/HealthTwinDashboard.vue'
import HealthAnatomy from '@/components/HealthAnatomy.vue'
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
  },
)

const emit = defineEmits<{
  select: [payload: { key: HealthRegionKey; label: string; advice: string }]
  'ask-chef': [prompt: string]
  'go-plan': []
}>()

const dashboardRef = ref<InstanceType<typeof HealthTwinDashboard> | null>(null)

function chooseRegion(key: HealthRegionKey) {
  dashboardRef.value?.selectRegion(key)
}

function hoverRegion(key: HealthRegionKey | null) {
  dashboardRef.value?.setHover(key)
}
</script>

<template>
  <HealthTwinDashboard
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
    <template #visual="{ active, selected, hovered, scanning, paused }">
      <!-- WebGL 不可用 / 移动端：保留同一套高精度 SVG 人体、器官热区与全部 HUD 卡片 -->
      <div class="health-twin-2d-host" :class="{ 'is-scanning': scanning }">
        <HealthAnatomy
          variant="flat"
          :active="active"
          :selected="selected"
          :hovered="hovered"
          :scanning="scanning"
          :paused="paused"
          :allergens="allergies"
          :goals="goals"
          @select="chooseRegion"
          @hover="hoverRegion"
        />
        <span class="twin2d-mode">2D 医学人体风险图 · 安全降级模式</span>
      </div>
    </template>
  </HealthTwinDashboard>
</template>

<style scoped>
.health-twin-2d-host {
  position: absolute;
  inset: 0;
  overflow: hidden;
}

.twin2d-mode {
  position: absolute;
  top: 12px;
  left: 50%;
  z-index: 8;
  padding: 3px 9px;
  transform: translateX(-50%);
  border: 1px solid rgba(111, 220, 255, 0.18);
  border-radius: 999px;
  color: #8bcbe5;
  background: rgba(3, 24, 50, 0.68);
  font-size: 8.5px;
  letter-spacing: 0.04em;
  white-space: nowrap;
  pointer-events: none;
}
</style>
