<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useWeatherStore } from '@/stores/weather'

interface WeatherState {
  city: string
  adcode: string
  emoji: string
  temperature: number | null
  description: string
  condition: string
  severe: boolean
}

type CityOption = {
  name: string
  adcode: string
}

const CITIES: CityOption[] = [
  { name: '唐山', adcode: '130200' },
  { name: '北京', adcode: '110000' },
  { name: '上海', adcode: '310000' },
  { name: '广州', adcode: '440100' },
  { name: '成都', adcode: '510100' },
]

const emit = defineEmits<{
  change: [weather: WeatherState]
  loading: [value: boolean]
}>()

const store = useWeatherStore()
const { current, loading, locating } = storeToRefs(store)

const rootRef = ref<HTMLElement | null>(null)
const open = ref(false)
const selectedAdcode = ref(current.value.adcode)

const temperatureText = computed(() =>
  current.value.temperature === null ? '--' : `${current.value.temperature}℃`,
)
const loadingText = computed(() => (locating.value ? '定位中' : loading.value ? '同步中' : ''))
/** HUD 只展示短天气现象，完整描述放在 title 里，避免一行被硬截断。 */
const shortDescription = computed(() => {
  const raw = String(current.value.description || '').replace(/[（(].*?[)）]/g, '').trim()
  if (!raw) return ''
  const first = raw.split(/[，,、；;]/)[0]?.trim() || raw
  return first.length > 9 ? `${first.slice(0, 9)}…` : first
})
const weatherTitle = computed(() =>
  `${current.value.city || '当前位置'} ${temperatureText.value} ${current.value.description || ''}`.trim(),
)

watch(
  current,
  (next) => {
    emit('change', { ...next })
    if (next.adcode) selectedAdcode.value = next.adcode
  },
  { deep: true, immediate: true },
)

watch(
  loading,
  (value) => emit('loading', value),
  { immediate: true },
)

function selectCity(city: CityOption) {
  open.value = false
  void store.loadCity(city.adcode, city.name).catch(() => undefined)
}

function locate() {
  open.value = false
  void store.locate()
}

function onDocumentClick(event: MouseEvent) {
  if (rootRef.value && !rootRef.value.contains(event.target as Node)) {
    open.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  // 不主动弹定位授权；先用高德 IP 定位拿到当前城市，用户需要更精确时可点击“定位当前城市”。
  void store.ensureLoaded()
})

onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
})
</script>

<template>
  <div ref="rootRef" class="weather-widget">
    <button
      type="button"
      class="weather-trigger"
      :class="{ 'is-open': open }"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :title="weatherTitle"
      @click.stop="open = !open"
    >
      <span class="weather-emoji" aria-hidden="true">{{ current.emoji }}</span>
      <span class="weather-line">
        <strong>{{ current.city }}</strong>
        <span>{{ temperatureText }} {{ shortDescription }}</span>
      </span>
      <span v-if="loadingText" class="weather-locating">{{ loadingText }}</span>
      <svg class="weather-chevron" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="m7 10 5 5 5-5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <Transition name="weather-menu">
      <div v-if="open" class="weather-menu" role="listbox">
        <div class="weather-menu-head">
          <span>选择城市</span>
          <span v-if="loading" class="weather-menu-status">{{ locating ? '定位中…' : '同步中…' }}</span>
        </div>

        <button
          v-for="city in CITIES"
          :key="city.adcode"
          type="button"
          class="weather-city"
          :class="{ active: selectedAdcode === city.adcode }"
          role="option"
          :aria-selected="selectedAdcode === city.adcode"
          @click.stop="selectCity(city)"
        >
          <span>{{ city.name }}</span>
          <span class="weather-city-code">{{ city.adcode.slice(0, 2) }}</span>
        </button>

        <button type="button" class="weather-locate" @click.stop="locate">
          <span aria-hidden="true">◎</span>
          定位当前城市
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.weather-widget {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.weather-trigger {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 40px;
  max-width: 100%;
  padding: 0 12px;
  border: 1px solid #dce8e2;
  border-radius: 999px;
  background: #ffffff;
  color: #4b6b5d;
  font-family: inherit;
  font-size: 12px;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(31, 61, 50, 0.04);
  transition: border-color 0.18s ease, box-shadow 0.18s ease, background-color 0.18s ease;
}

.weather-trigger:hover,
.weather-trigger.is-open {
  border-color: #b9d4c7;
  background: #f8fcfa;
  box-shadow: 0 5px 14px rgba(31, 61, 50, 0.07);
}

.weather-emoji {
  font-size: 16px;
  line-height: 1;
}

.weather-line {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  min-width: 0;
  white-space: nowrap;
}

.weather-line strong {
  color: #284d3f;
  font-size: 12px;
  font-weight: 700;
}

.weather-line span {
  overflow: hidden;
  color: #6e8a7d;
  font-size: 11.5px;
  text-overflow: ellipsis;
}

.weather-locating {
  flex: 0 0 auto;
  color: #91b7a7;
  font-size: 9.5px;
  white-space: nowrap;
}

.weather-chevron {
  flex: 0 0 auto;
  width: 13px;
  height: 13px;
  color: #8aa196;
  transition: transform 0.18s ease;
}

.weather-trigger.is-open .weather-chevron {
  transform: rotate(180deg);
}

.weather-menu {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  z-index: 80;
  width: 194px;
  padding: 6px;
  border: 1px solid #e3eee8;
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 14px 30px rgba(31, 61, 50, 0.14);
}

.weather-menu-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 8px 7px;
  color: #9aaba2;
  font-size: 10px;
}

.weather-menu-status {
  color: #74a18c;
  font-size: 9.5px;
}

.weather-city {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 8px 9px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: #4b6359;
  font-family: inherit;
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}

.weather-city:hover {
  background: #f4faf7;
}

.weather-city.active {
  background: #eaf5ef;
  color: #1f7a5f;
  font-weight: 600;
}

.weather-city-code {
  color: #a8b7af;
  font-size: 9.5px;
  font-weight: 400;
}

.weather-locate {
  display: flex;
  align-items: center;
  gap: 5px;
  width: 100%;
  margin-top: 4px;
  padding: 8px 9px;
  border: 0;
  border-top: 1px dashed #e8f0eb;
  border-radius: 0 0 9px 9px;
  background: transparent;
  color: #68917f;
  font-family: inherit;
  font-size: 11px;
  cursor: pointer;
}

.weather-locate:hover {
  background: #f4faf7;
  color: #1f7a5f;
}

.weather-menu-enter-active,
.weather-menu-leave-active {
  transition: opacity 0.15s ease, transform 0.15s ease;
}

.weather-menu-enter-from,
.weather-menu-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
