<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import {
  useWeatherStore,
  WEATHER_CITIES,
  type CityWeatherSnapshot,
  type SystemWeather,
  type WeatherCity,
} from '@/stores/weather'

const emit = defineEmits<{
  change: [weather: SystemWeather]
  loading: [value: boolean]
}>()

const store = useWeatherStore()
const auth = useAuthStore()
const { current, loading, locating, snapshotsLoading } = storeToRefs(store)

const rootRef = ref<HTMLElement | null>(null)
const open = ref(false)

const cityOptions = computed<WeatherCity[]>(() => {
  const active = { name: current.value.city, adcode: current.value.adcode }
  // 逆地理编码可能返回区级 adcode（如上海 310101），按城市名去重，
  // 避免下拉出现两个“上海”；选中项始终使用当前真实 adcode。
  const list = WEATHER_CITIES.map((city) =>
    city.name === active.name ? { ...city, adcode: active.adcode || city.adcode } : city,
  )
  if (active.adcode && active.name !== '当前位置' && !list.some((city) => city.name === active.name)) {
    list.unshift(active)
  }
  return list
})

const temperatureText = computed(() =>
  current.value.temperature === null || current.value.temperature === undefined
    ? '--'
    : `${current.value.temperature}℃`,
)
const loadingText = computed(() => (locating.value ? '定位中' : loading.value ? '同步中' : ''))
const sourceLabel = computed(() => {
  if (current.value.source === 'amap') return '高德天气'
  if (current.value.source === 'cache') return '本地缓存'
  if (current.value.source === 'unavailable') return '天气暂不可用'
  return '正在同步'
})
const updatedLabel = computed(() => {
  if (!current.value.updatedAt) return '待同步'
  const date = new Date(current.value.updatedAt)
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')} 更新`
})
const menuStatus = computed(() =>
  locating.value ? '定位中…' : loading.value ? '同步中…' : `${sourceLabel.value} · ${updatedLabel.value}`,
)
/** HUD 只展示短天气现象，完整描述放在 title 里，避免一行被硬截断。 */
const shortDescription = computed(() => {
  const raw = String(current.value.description || '').replace(/[（(].*?[)）]/g, '').trim()
  if (!raw) return ''
  const first = raw.split(/[，,、；;]/)[0]?.trim() || raw
  return first.length > 9 ? `${first.slice(0, 9)}…` : first
})
const weatherTitle = computed(() =>
  `${current.value.city || '当前位置'} ${temperatureText.value} ${current.value.description || ''} · ${sourceLabel.value}`.trim(),
)

function snapshotFor(city: WeatherCity): CityWeatherSnapshot | null {
  if (current.value.adcode === city.adcode && current.value.temperature !== null) {
    return current.value
  }
  return store.snapshotFor(city.adcode)
}

function cityTemperature(city: WeatherCity): string {
  if (current.value.adcode === city.adcode && current.value.temperature === null) {
    return loading.value ? '同步中' : '--'
  }
  const snapshot = snapshotFor(city)
  return snapshot && snapshot.temperature !== null ? `${snapshot.temperature}℃` : '--'
}

function cityDescription(city: WeatherCity): string {
  if (current.value.adcode === city.adcode && current.value.temperature === null) {
    if (loading.value) return '正在同步'
    return current.value.source === 'unavailable' ? '暂不可用' : '待同步'
  }
  const snapshot = snapshotFor(city)
  if (snapshot?.description) return snapshot.description
  if (current.value.source === 'unavailable') return '暂不可用'
  return snapshotsLoading.value ? '加载中' : '待同步'
}

watch(
  current,
  (next) => emit('change', { ...next }),
  { deep: true, immediate: true },
)

watch(
  loading,
  (value) => emit('loading', value),
  { immediate: true },
)

function toggleMenu() {
  open.value = !open.value
  if (open.value) void store.hydrateCityWeather()
}

/** 用户主动选城后写回个人资料，让健康画像/仪表盘/食谱规划继续共用同一天气城市。 */
function syncProfileCity(name: string) {
  const user = auth.user
  const city = String(name || '').trim()
  if (!user || !city || user.default_city === city) return
  void auth
    .updateFullProfile({
      display_name: user.display_name || user.username,
      real_name: user.real_name || user.display_name || user.username,
      avatar: user.avatar || '',
      phone: user.phone || '',
      email: user.email || '',
      default_city: city,
      family_name: user.family_name || '',
      note: user.note || '',
    })
    .catch(() => undefined)
}

async function selectCity(city: WeatherCity) {
  open.value = false
  const ok = await store.selectCity(city)
  if (ok) syncProfileCity(city.name)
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
  // 不主动弹定位授权；首次进入只加载已保存/默认城市的天气，
  // IP 定位最多生成一条可拒绝的建议，用户也可随时点“定位当前城市”。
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
      @click.stop="toggleMenu"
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
          <span class="weather-menu-status">{{ menuStatus }}</span>
        </div>

        <button
          v-for="city in cityOptions"
          :key="city.adcode"
          type="button"
          class="weather-city"
          :class="{ active: current.adcode === city.adcode }"
          role="option"
          :aria-selected="current.adcode === city.adcode"
          :title="`${city.name} ${cityTemperature(city)} ${cityDescription(city)}`"
          @click.stop="selectCity(city)"
        >
          <span class="weather-city-name">{{ city.name }}</span>
          <span class="weather-city-now">
            <b>{{ cityTemperature(city) }}</b>
            <small>{{ cityDescription(city) }}</small>
          </span>
        </button>

        <button
          type="button"
          class="weather-locate"
          :disabled="locating"
          :aria-busy="locating"
          @click.stop="locate"
        >
          <span aria-hidden="true">◎</span>
          {{ locating ? '正在定位…' : '定位当前城市' }}
        </button>
        <p v-if="store.errorMessage" class="weather-locate-hint" role="status">
          {{ store.errorMessage }}
        </p>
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
  width: 232px;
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
  gap: 10px;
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

.weather-city-name {
  flex: 0 0 auto;
  font-weight: 600;
}

.weather-city-now {
  display: inline-flex;
  align-items: baseline;
  justify-content: flex-end;
  gap: 5px;
  min-width: 0;
}

.weather-city-now b {
  color: #4c6b5d;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.weather-city-now small {
  max-width: 76px;
  overflow: hidden;
  color: #a0b2a9;
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.weather-city.active .weather-city-now b {
  color: #1f7a5f;
}

.weather-city.active .weather-city-now small {
  color: #6f9c88;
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

.weather-locate:hover:not(:disabled) {
  background: #f4faf7;
  color: #1f7a5f;
}

.weather-locate:disabled {
  cursor: wait;
  opacity: 0.7;
}

.weather-locate-hint {
  margin: 0;
  padding: 0 10px 9px;
  color: #9a6a35;
  font-size: 10.5px;
  line-height: 1.45;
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
