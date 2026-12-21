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
      <!-- 桌面与移动端统一使用同一套 SVG 全息人体，避免 GLB 头罩/手部在不同设备上失真。 -->
      <div class="health-twin-2d-host" :class="{ 'is-scanning': scanning }">
        <HealthAnatomy
          variant="holo"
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

</style>
