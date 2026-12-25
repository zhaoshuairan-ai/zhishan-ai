<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'

type MemoCategory = 'fresh' | 'grain' | 'staple'
type TravelMode = 'walk' | 'bike' | 'drive'
type MapView = 'memo' | 'map'
type NotifyType = 'success' | 'warning' | 'error' | 'info'
type LocationSource = 'gps' | 'ip' | 'city' | 'manual'

interface MemoItem {
  id: string
  name: string
  detail: string
  category?: MemoCategory
}

interface Store {
  id: string
  name: string
  address: string
  /** 高德返回的米数；文本搜索没有中心点时为空，不伪造距离。 */
  distance: number | null
  location: [number, number]
  type: string
  tel: string
  hours: string
}

interface GeoLocation {
  location: [number, number]
  address: string
  city: string
  district: string
}

interface RouteResult {
  distance: number
  duration: number
  mode: TravelMode
  points: Array<[number, number]>
}

const AMAP_KEY = String(import.meta.env.VITE_AMAP_KEY || '').trim()
const AMAP_SECURITY_CODE = String(import.meta.env.VITE_AMAP_SECURITY_CODE || '').trim()
const AMAP_REST = 'https://restapi.amap.com'
const DEFAULT_RADIUS = 3000
const MAX_RADIUS = 10000
const DEFAULT_POI_KEYWORDS = ['超市', '生鲜超市', '生鲜店', '菜市场', '便利店']

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    items: MemoItem[]
    city?: string
    weatherSummary?: string
  }>(),
  {
    city: '当前位置',
    weatherSummary: '',
  },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: boolean): void
}>()

const open = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const view = ref<MapView>('memo')
const checkedIds = ref<string[]>([])
const selectedStoreId = ref('')
const travelMode = ref<TravelMode>('walk')
const toast = ref<{ message: string; type: NotifyType } | null>(null)
let toastTimer: ReturnType<typeof setTimeout> | undefined

const stores = ref<Store[]>([])
const locating = ref(false)
const mapLoading = ref(false)
const mapError = ref('')
const locationNotice = ref('')
const locationSource = ref<LocationSource | ''>('')
const userLocation = ref<[number, number] | null>(null)
const actualCity = ref('')
const actualAddress = ref('')
const storesLoading = ref(false)
const storesError = ref('')
const activeKeyword = ref('')
const searchText = ref('')
const radius = ref(DEFAULT_RADIUS)
const routeInfo = ref<RouteResult | null>(null)
const routeLoading = ref(false)
const routeError = ref('')
const mapRef = ref<HTMLElement | null>(null)
const searchInputRef = ref<{ focus: () => void } | null>(null)
const mapInstance = shallowRef<any>(null)
const userMarker = shallowRef<any>(null)
const storeMarkers = shallowRef<any[]>([])
const routeOverlay = shallowRef<any>(null)
let amapLoader: Promise<void> | null = null

function normalizeCity(value: unknown): string {
  const raw = Array.isArray(value) ? value[0] : value
  return String(raw || '')
    .trim()
    .replace(/市$/, '')
    .replace(/特别行政区$/, '')
    .replace(/\s+/g, '')
}

function parseLocation(value: unknown): [number, number] | null {
  const parts = String(value || '')
    .split(',')
    .map((part) => Number(part.trim()))
  if (parts.length !== 2 || !Number.isFinite(parts[0]) || !Number.isFinite(parts[1])) return null
  return [parts[0], parts[1]]
}

function parsePolyline(value: unknown): Array<[number, number]> {
  if (Array.isArray(value)) {
    return value
      .map((point) => (Array.isArray(point) ? parseLocation(point.join(',')) : parseLocation(point)))
      .filter((point): point is [number, number] => Boolean(point))
  }
  return String(value || '')
    .split(';')
    .map((point) => parseLocation(point))
    .filter((point): point is [number, number] => Boolean(point))
}

function haversine(from: [number, number], to: [number, number]): number {
  const toRad = (value: number) => (value * Math.PI) / 180
  const earth = 6371000
  const dLat = toRad(to[1] - from[1])
  const dLng = toRad(to[0] - from[0])
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(from[1])) * Math.cos(toRad(to[1])) * Math.sin(dLng / 2) ** 2
  return Math.round(earth * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)))
}

function distanceText(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return '距离待定位'
  return value < 1000 ? `${Math.max(1, Math.round(value))}m` : `${(value / 1000).toFixed(1)}km`
}

function durationText(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '--'
  const minutes = Math.max(1, Math.round(seconds / 60))
  return `${minutes} 分钟`
}

function amapErrorText(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error || '')
  if (message === 'MISSING_AMAP_KEY') {
    return '未配置高德 Key，无法获取真实商超。请在 frontend/.env 设置 VITE_AMAP_KEY。'
  }
  if (message === 'AMAP_KEY_INVALID') {
    return '高德 Key 无效或未通过白名单校验，请检查 VITE_AMAP_KEY、VITE_AMAP_SECURITY_CODE 与域名白名单。'
  }
  if (message === 'NETWORK_ERROR') return '网络异常，暂时无法连接高德服务，请检查网络后重试。'
  if (message === 'GEOLOCATION_UNSUPPORTED') return '当前浏览器不支持定位，请手动搜索地址或打开高德地图。'
  if (message === 'GEOLOCATION_DENIED') return '定位权限被拒绝，请允许定位后重试，或手动搜索地址。'
  if (message === 'GEOLOCATION_TIMEOUT') return '定位超时，请到空旷处重试，或手动搜索地址。'
  return message || '高德服务暂时不可用，请稍后重试。'
}

const cityLabel = computed(() => normalizeCity(props.city) || '当前位置')
const cityMismatch = computed(
  () =>
    Boolean(actualCity.value) &&
    Boolean(cityLabel.value) &&
    cityLabel.value !== '当前位置' &&
    normalizeCity(actualCity.value) !== cityLabel.value,
)
const locationSourceLabel = computed(() => {
  if (locationSource.value === 'gps') return '高德 GPS 定位'
  if (locationSource.value === 'ip') return '高德 IP 定位'
  if (locationSource.value === 'city') return '全局城市中心'
  if (locationSource.value === 'manual') return '手动搜索中心'
  return '等待定位'
})
const radiusLabel = computed(() => `${(radius.value / 1000).toFixed(radius.value % 1000 ? 1 : 0)}km`)
const nextRadiusLabel = computed(() =>
  `${(Math.min(radius.value + 2000, MAX_RADIUS) / 1000).toFixed(
    Math.min(radius.value + 2000, MAX_RADIUS) % 1000 ? 1 : 0,
  )}km`,
)
const selectedStore = computed(
  () => stores.value.find((store) => store.id === selectedStoreId.value) || null,
)
const externalSearchUrl = computed(() => buildSearchUrl(searchText.value.trim() || '超市'))
const mapStatusText = computed(() =>
  locating.value
    ? '正在定位并获取附近商超…'
    : mapLoading.value
      ? '正在加载高德地图…'
      : '',
)

const travelOptions: Array<{ key: TravelMode; label: string; icon: string }> = [
  { key: 'walk', label: '步行', icon: '🚶' },
  { key: 'bike', label: '骑行', icon: '🚲' },
  { key: 'drive', label: '驾车', icon: '🚗' },
]
const activeTravelLabel = computed(
  () => travelOptions.find((option) => option.key === travelMode.value)?.label || '步行',
)

const dialogTitle = computed(() =>
  view.value === 'map' ? '附近商超·高德地图' : '线下采购备忘录',
)
const dialogWidth = computed(() =>
  view.value === 'memo' ? 'min(94vw, 540px)' : 'min(96vw, 720px)',
)
const backLabel = '← 关闭地图，返回线下采购备忘录'

watch(
  () => props.modelValue,
  (visible) => {
    if (!visible) {
      destroyMap()
      return
    }
    view.value = 'memo'
    // 关闭/切换弹窗不丢已购状态；只清理已经不在本次清单里的旧 id。
    checkedIds.value = checkedIds.value.filter((id) => props.items.some((item) => item.id === id))
    if (selectedStoreId.value && !stores.value.some((store) => store.id === selectedStoreId.value)) {
      selectedStoreId.value = ''
    }
  },
)

const doneCount = computed(() => props.items.filter((item) => checkedIds.value.includes(item.id)).length)
const progress = computed(() => {
  if (!props.items.length) return 0
  return Math.round((doneCount.value / props.items.length) * 100)
})

const categoryCounts = computed(() => {
  const counts: Record<MemoCategory, number> = { fresh: 0, grain: 0, staple: 0 }
  props.items.forEach((item) => {
    counts[item.category || 'fresh'] += 1
  })
  return counts
})

const scopeChips = computed(() => [
  {
    key: 'fresh' as const,
    icon: '🥬',
    label: categoryCounts.value.fresh ? `生鲜缺${categoryCounts.value.fresh}项` : '生鲜已备齐',
  },
  {
    key: 'grain' as const,
    icon: '🍚',
    label: categoryCounts.value.grain
      ? `主食杂粮缺${categoryCounts.value.grain}项`
      : '主食杂粮已备齐',
  },
  {
    key: 'staple' as const,
    icon: '🧂',
    label: categoryCounts.value.staple
      ? `常备调料缺${categoryCounts.value.staple}项`
      : '常备调料已备齐',
  },
])

const scopeNote = computed(() => {
  if (categoryCounts.value.fresh === 0 && props.items.length > 0) {
    return '口径说明：线上「生鲜补购」只统计生鲜；主食杂粮和常备调料单独计算，因此会出现“生鲜已备齐”但线下仍有待买项。'
  }
  return `口径说明：生鲜、主食杂粮、常备调料分开统计；线下备忘录共${props.items.length}项。`
})

function categoryLabel(category?: MemoCategory): string {
  if (category === 'grain') return '主食杂粮'
  if (category === 'staple') return '常备调料'
  return '生鲜'
}

function toggle(id: string) {
  if (checkedIds.value.includes(id)) {
    checkedIds.value = checkedIds.value.filter((value) => value !== id)
  } else {
    checkedIds.value = [...checkedIds.value, id]
  }
}

function markAllPurchased() {
  checkedIds.value = props.items.map((item) => item.id)
  notify('已标记为已到店/已购买，仅更新备忘录', 'success')
}

function memoText(): string {
  const lines = [
    '【智膳AI · 线下采购备忘录】',
    `城市：${cityLabel.value}`,
    `已选门店：${selectedStore.value ? `${selectedStore.value.name} · ${selectedStore.value.address}` : '未选择'}`,
    `分类口径：${scopeChips.value.map((chip) => chip.label).join(' / ')}`,
    `采购进度：${doneCount.value}/${props.items.length}`,
    '',
    ...props.items.map(
      (item) =>
        `${checkedIds.value.includes(item.id) ? '☑' : '☐'} [${categoryLabel(item.category)}] ${item.name} ${item.detail}`,
    ),
    '',
    '说明：这是线下采购备忘录，勾选不会扣库存，也不会触发线上结算。',
  ]
  return lines.join('\n')
}

/** 地图/备忘录内的反馈统一走单条轻量 Toast，任何操作都只保留一条。 */
function notify(message: string, type: NotifyType = 'success') {
  toast.value = { message, type }
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = null
    toastTimer = undefined
  }, 2200)
}

function toastIcon(type: NotifyType): string {
  if (type === 'warning') return '⚠️'
  if (type === 'error') return '⚠️'
  if (type === 'info') return 'ℹ️'
  return '✅'
}

onBeforeUnmount(() => {
  if (toastTimer) clearTimeout(toastTimer)
  destroyMap()
})

async function copyValue(text: string): Promise<boolean> {
  if (!text) return false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 浏览器拒绝剪贴板权限时走 textarea 兜底。
  }
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', 'readonly')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.select()
  let copied = false
  try {
    copied = document.execCommand('copy')
  } catch {
    copied = false
  }
  document.body.removeChild(textarea)
  return copied
}

async function copyText() {
  const copied = await copyValue(memoText())
  if (copied) {
    notify('线下采购清单已复制，可发给家人', 'success')
  } else {
    notify('复制失败，请手动选择清单文本', 'error')
  }
}

async function copyStoreAddress(store: Store | null = selectedStore.value) {
  const copied = await copyValue(store?.address || '')
  if (copied) {
    notify('门店地址已复制', 'success')
  } else {
    notify(store ? '地址复制失败，请手动选择地址' : '请先在地图上选择一家门店', 'error')
  }
}

/* ------------------------------------------------------------------ */
/* 高德 Web 服务：POI、逆地理编码、路线。Key 只来自 Vite 环境变量。      */
/* ------------------------------------------------------------------ */

async function amapRequest<T>(
  path: string,
  params: Record<string, string | undefined>,
  timeout = 12000,
): Promise<T> {
  if (!AMAP_KEY) throw new Error('MISSING_AMAP_KEY')
  const url = new URL(`${AMAP_REST}${path}`)
  url.searchParams.set('key', AMAP_KEY)
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') url.searchParams.set(key, value)
  })
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(url.toString(), { signal: controller.signal })
    if (!response.ok) throw new Error('NETWORK_ERROR')
    const data = (await response.json()) as T & {
      status?: string
      info?: string
      infocode?: string
    }
    if (String(data.status) !== '1') {
      const info = String(data.info || '')
      const code = String(data.infocode || '')
      if (/INVALID_USER_(KEY|SCODE)/i.test(info) || ['10001', '10007', '10009'].includes(code)) {
        throw new Error('AMAP_KEY_INVALID')
      }
      throw new Error(info ? `高德服务返回：${info}` : '高德服务返回异常，请稍后重试。')
    }
    return data
  } catch (error) {
    if ((error as { name?: string })?.name === 'AbortError') throw new Error('NETWORK_ERROR')
    if (error instanceof TypeError) throw new Error('NETWORK_ERROR')
    throw error
  } finally {
    clearTimeout(timer)
  }
}

async function amapV4Request<T>(
  path: string,
  params: Record<string, string | undefined>,
  timeout = 12000,
): Promise<T> {
  if (!AMAP_KEY) throw new Error('MISSING_AMAP_KEY')
  const url = new URL(`${AMAP_REST}${path}`)
  url.searchParams.set('key', AMAP_KEY)
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') url.searchParams.set(key, value)
  })
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(url.toString(), { signal: controller.signal })
    if (!response.ok) throw new Error('NETWORK_ERROR')
    const data = (await response.json()) as T & { errcode?: number; errmsg?: string }
    if (Number(data.errcode) !== 0) {
      const message = String(data.errmsg || '')
      if (/INVALID_USER_(KEY|SCODE)/i.test(message)) throw new Error('AMAP_KEY_INVALID')
      throw new Error(message ? `高德服务返回：${message}` : '高德服务返回异常，请稍后重试。')
    }
    return data
  } catch (error) {
    if ((error as { name?: string })?.name === 'AbortError') throw new Error('NETWORK_ERROR')
    if (error instanceof TypeError) throw new Error('NETWORK_ERROR')
    throw error
  } finally {
    clearTimeout(timer)
  }
}

async function geocodeAddress(address: string, cityHint?: string): Promise<GeoLocation> {
  const cityScope = cityHint ?? cityLabel.value
  const data = await amapRequest<{ geocodes?: any[] }>('/v3/geocode/geo', {
    address,
    city: cityScope === '当前位置' ? undefined : cityScope,
  })
  const geocode = data.geocodes?.[0]
  const location = parseLocation(geocode?.location)
  if (!location) throw new Error(`高德未找到「${address}」的坐标，请换一个地址或地标。`)
  return {
    location,
    address: String(geocode?.formatted_address || address),
    city: normalizeCity(geocode?.city) || normalizeCity(geocode?.province) || cityLabel.value,
    district: String(geocode?.district || ''),
  }
}

async function reverseGeocode(point: [number, number]): Promise<GeoLocation> {
  const data = await amapRequest<{ regeocode?: any }>('/v3/geocode/regeo', {
    location: point.join(','),
    extensions: 'base',
  })
  const regeocode = data.regeocode
  if (!regeocode) throw new Error('高德未返回当前位置的地址，请重试。')
  const component = regeocode.addressComponent || {}
  return {
    location: point,
    address: String(regeocode.formatted_address || ''),
    city: normalizeCity(component.city) || normalizeCity(component.province),
    district: String(component.district || ''),
  }
}

function getBrowserPosition(): Promise<[number, number]> {
  if (typeof navigator === 'undefined' || !navigator.geolocation) {
    return Promise.reject(new Error('GEOLOCATION_UNSUPPORTED'))
  }
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(
      (position) => resolve([position.coords.longitude, position.coords.latitude]),
      (error) => {
        if (error.code === error.PERMISSION_DENIED) reject(new Error('GEOLOCATION_DENIED'))
        else if (error.code === error.TIMEOUT) reject(new Error('GEOLOCATION_TIMEOUT'))
        else reject(new Error('GEOLOCATION_UNSUPPORTED'))
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 },
    )
  })
}

async function ipLocate(): Promise<GeoLocation> {
  const data = await amapRequest<{ city?: string; province?: string; rectangle?: string }>('/v3/ip', {})
  const city = normalizeCity(data.city) || normalizeCity(data.province)
  if (!city) throw new Error('高德 IP 定位未返回城市。')
  let location: [number, number] | null = null
  let address = `${city}（高德 IP 定位）`
  try {
    const geocode = await geocodeAddress(city, city)
    location = geocode.location
    address = geocode.address
  } catch {
    const rectangle = String(data.rectangle || '')
      .split(';')
      .map((point) => parseLocation(point))
      .filter((point): point is [number, number] => Boolean(point))
    if (rectangle.length === 2) {
      location = [
        (rectangle[0][0] + rectangle[1][0]) / 2,
        (rectangle[0][1] + rectangle[1][1]) / 2,
      ]
    }
  }
  if (!location) throw new Error('高德 IP 定位未返回可用坐标。')
  return { location, address, city, district: '' }
}

async function resolveLocation(): Promise<boolean> {
  locating.value = true
  locationNotice.value = ''
  try {
    try {
      const point = await getBrowserPosition()
      const geo = await reverseGeocode(point)
      userLocation.value = point
      actualCity.value = geo.city || cityLabel.value
      actualAddress.value = geo.address
      locationSource.value = 'gps'
      return true
    } catch (gpsError) {
      const gpsReason = amapErrorText(gpsError)
      try {
        const ip = await ipLocate()
        userLocation.value = ip.location
        actualCity.value = ip.city
        actualAddress.value = ip.address
        locationSource.value = 'ip'
        locationNotice.value = `浏览器定位不可用（${gpsReason}），已使用高德 IP 定位。IP 定位到城市级，可手动输入地址/地标获取更精确结果。`
        return true
      } catch (ipError) {
        const ipReason = amapErrorText(ipError)
        try {
          const globalCity = cityLabel.value
          if (!globalCity || globalCity === '当前位置') throw new Error('全局城市为空')
          const geo = await geocodeAddress(globalCity)
          userLocation.value = geo.location
          actualCity.value = globalCity
          actualAddress.value = geo.address
          locationSource.value = 'city'
          locationNotice.value = `未获取到精确定位（${gpsReason}；${ipReason}），已使用全局城市中心。可手动搜索地址或打开高德地图。`
          return true
        } catch (cityError) {
          mapError.value = `无法获取当前位置：${gpsReason}。高德 IP 定位也失败（${ipReason}），全局城市中心暂不可用（${amapErrorText(cityError)}）。请手动搜索地址/地标，或打开高德地图。`
          return false
        }
      }
    }
  } finally {
    locating.value = false
  }
}

async function loadAmap(): Promise<void> {
  if (!AMAP_KEY) throw new Error('MISSING_AMAP_KEY')
  const holder = window as unknown as {
    AMap?: unknown
    _AMapSecurityConfig?: { securityJsCode: string }
  }
  if (holder.AMap) return
  if (AMAP_SECURITY_CODE) {
    holder._AMapSecurityConfig = { securityJsCode: AMAP_SECURITY_CODE }
  }
  if (!amapLoader) {
    amapLoader = new Promise<void>((resolve, reject) => {
      const script = document.createElement('script')
      script.async = true
      script.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(AMAP_KEY)}&plugin=AMap.Scale,AMap.ToolBar`
      const timer = setTimeout(() => {
        script.remove()
        reject(new Error('高德地图 JS API 加载超时，请检查网络、Key 与安全密钥配置。'))
      }, 15000)
      script.onload = () => {
        clearTimeout(timer)
        if (holder.AMap) resolve()
        else reject(new Error('高德地图 JS API 加载完成但未初始化，请检查 Key 配置。'))
      }
      script.onerror = () => {
        clearTimeout(timer)
        reject(new Error('高德地图 JS API 加载失败，请检查网络、Key 与域名白名单。'))
      }
      document.head.appendChild(script)
    }).catch((error) => {
      amapLoader = null
      throw error
    })
  }
  await amapLoader
}

async function initMap(): Promise<void> {
  if (!userLocation.value) return
  const amap = (window as unknown as { AMap?: any }).AMap
  if (!amap) throw new Error('高德地图尚未加载，请稍后重试。')
  if (!mapRef.value) {
    await nextTick()
    if (!mapRef.value) throw new Error('地图容器未就绪，请重新打开地图。')
  }
  if (mapInstance.value) {
    mapInstance.value.resize()
    syncMarkers()
    return
  }
  const map = new amap.Map(mapRef.value, {
    center: userLocation.value,
    zoom: 14,
    viewMode: '2D',
    resizeEnable: true,
    showLabel: true,
  })
  if (amap.Scale) map.addControl(new amap.Scale())
  if (amap.ToolBar) {
    map.addControl(
      new amap.ToolBar({
        position: { top: '12px', right: '12px' },
      }),
    )
  }
  mapInstance.value = map
  syncMarkers()
}

function destroyMap() {
  clearRouteOverlay()
  routeInfo.value = null
  routeError.value = ''
  if (mapInstance.value) {
    mapInstance.value.destroy()
    mapInstance.value = null
  }
  userMarker.value = null
  storeMarkers.value = []
}

function syncMarkers() {
  const map = mapInstance.value
  const amap = (window as unknown as { AMap?: any }).AMap
  if (!map || !amap || !userLocation.value) return
  if (userMarker.value) map.remove(userMarker.value)
  if (storeMarkers.value.length) map.remove(storeMarkers.value)
  userMarker.value = new amap.Marker({
    position: userLocation.value,
    title: '我的位置',
    zIndex: 120,
  })
  map.add(userMarker.value)
  storeMarkers.value = stores.value.map((store) => {
    const marker = new amap.Marker({
      position: store.location,
      title: store.name,
      zIndex: selectedStoreId.value === store.id ? 130 : 100,
      extData: { id: store.id },
    })
    marker.on('click', () => {
      void selectStore(store.id)
    })
    return marker
  })
  if (storeMarkers.value.length) {
    map.add(storeMarkers.value)
    map.setFitView([...storeMarkers.value, userMarker.value], false, [50, 50, 50, 50])
  } else {
    map.setZoomAndCenter(14, userLocation.value)
  }
}

function clearRouteOverlay() {
  if (routeOverlay.value) {
    routeOverlay.value.setMap(null)
    routeOverlay.value = null
  }
}

async function selectStore(id: string) {
  const store = stores.value.find((item) => item.id === id)
  if (!store) return
  if (selectedStoreId.value !== id) {
    routeInfo.value = null
    routeError.value = ''
    clearRouteOverlay()
  }
  selectedStoreId.value = id
  if (mapInstance.value) mapInstance.value.setZoomAndCenter(15, store.location)
  await nextTick()
  const target = [...document.querySelectorAll<HTMLElement>('[data-store-id]')].find(
    (node) => node.dataset.storeId === store.id,
  )
  target?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}

async function initializeMapExperience() {
  mapLoading.value = true
  mapError.value = ''
  try {
    await loadAmap()
  } catch (error) {
    mapError.value = amapErrorText(error)
  }
  if (!userLocation.value) await resolveLocation()
  if (userLocation.value) {
    try {
      await initMap()
    } catch (error) {
      if (!mapError.value) mapError.value = amapErrorText(error)
    }
  }
  mapLoading.value = false
  if (userLocation.value) {
    if (!stores.value.length) await runSearch(activeKeyword.value, radius.value)
    else {
      await nextTick()
      syncMarkers()
    }
  } else if (mapError.value && !storesError.value) {
    // Key/网络/定位全部失败时不要把“无结果”当成真实空状态，直接展示配置或网络错误。
    storesError.value = mapError.value
  }
}

async function openMap() {
  view.value = 'map'
  await nextTick()
  await initializeMapExperience()
}

async function retryLocation() {
  destroyMap()
  userLocation.value = null
  actualCity.value = ''
  actualAddress.value = ''
  locationSource.value = ''
  stores.value = []
  storesError.value = ''
  selectedStoreId.value = ''
  activeKeyword.value = ''
  routeInfo.value = null
  routeError.value = ''
  await initializeMapExperience()
}

async function retrySearch() {
  await runSearch(activeKeyword.value, radius.value)
}

async function useGlobalCity() {
  locating.value = true
  mapError.value = ''
  stores.value = []
  selectedStoreId.value = ''
  routeInfo.value = null
  routeError.value = ''
  searchText.value = ''
  try {
    const geo = await geocodeAddress(cityLabel.value)
    userLocation.value = geo.location
    actualCity.value = cityLabel.value
    actualAddress.value = geo.address
    locationSource.value = 'city'
    locationNotice.value = `已切换到全局城市中心「${cityLabel.value}」搜索。`
    if (mapInstance.value) {
      mapInstance.value.setZoomAndCenter(14, geo.location)
      syncMarkers()
    } else {
      await initMap()
    }
    await runSearch('', DEFAULT_RADIUS)
  } catch (error) {
    mapError.value = amapErrorText(error)
  } finally {
    locating.value = false
  }
}

function buildSearchUrl(keyword: string): string {
  return `https://uri.amap.com/search?keyword=${encodeURIComponent(keyword || '超市')}&city=${encodeURIComponent(
    actualCity.value || cityLabel.value,
  )}&view=map&src=zhishan&coordinate=gaode&callnative=1`
}

function buildNavigationUrl(store: Store, mode: TravelMode): string {
  const params = new URLSearchParams()
  if (userLocation.value) {
    params.set('from', `${userLocation.value[0]},${userLocation.value[1]},我的位置`)
  }
  params.set('to', `${store.location[0]},${store.location[1]},${store.name}`)
  params.set('mode', mode === 'bike' ? 'ride' : mode === 'drive' ? 'car' : 'walk')
  params.set('src', 'zhishan')
  params.set('coordinate', 'gaode')
  params.set('callnative', '1')
  return `https://uri.amap.com/navigation?${params.toString()}`
}

function buildMarkerUrl(store: Store): string {
  return `https://uri.amap.com/marker?position=${store.location[0]},${store.location[1]}&name=${encodeURIComponent(
    store.name,
  )}&src=zhishan&coordinate=gaode&callnative=1`
}

function openExternalUrl(url: string) {
  try {
    const win = window.open(url, '_blank')
    if (win) {
      try {
        win.opener = null
      } catch {
        // 浏览器禁止改写 opener 时仍保留新窗口中的高德页面。
      }
      return
    }
  } catch {
    // 弹窗被拦截时退回当前标签页打开真实高德页面。
  }
  window.location.assign(url)
}

function openExternalSearch() {
  openExternalUrl(buildSearchUrl(searchText.value.trim() || activeKeyword.value || '超市'))
}

function openNavigation(store: Store | null = selectedStore.value) {
  if (!store) return
  if (!userLocation.value) {
    openExternalSearch()
    return
  }
  openExternalUrl(buildNavigationUrl(store, travelMode.value))
}

function openAmapMarker(store: Store | null = selectedStore.value) {
  if (!store) return
  openExternalUrl(buildMarkerUrl(store))
}

function focusSearchInput() {
  searchInputRef.value?.focus()
}

async function requestRoute(store: Store, mode: TravelMode): Promise<RouteResult> {
  if (!userLocation.value) throw new Error('缺少当前位置，无法绘制路线；可直接打开高德导航。')
  const origin = userLocation.value.join(',')
  const destination = store.location.join(',')
  if (mode === 'bike') {
    const data = await amapV4Request<{ data?: { paths?: any[] } }>('/v4/direction/bicycling', {
      origin,
      destination,
    })
    const path = data.data?.paths?.[0]
    if (!path) throw new Error('高德未返回骑行路线，请稍后重试或直接打开高德导航。')
    const points = [
      ...(path.steps || []).flatMap((step: any) => parsePolyline(step.polyline)),
      ...parsePolyline(path.polyline),
    ]
    if (!points.length) throw new Error('高德未返回骑行路线轨迹，请直接打开高德导航。')
    return {
      distance: Number(path.distance) || 0,
      duration: Number(path.duration) || 0,
      mode,
      points,
    }
  }
  const data = await amapRequest<{ route?: { paths?: any[] } }>(
    `/v3/direction/${mode === 'drive' ? 'driving' : 'walking'}`,
    { origin, destination, extensions: 'base' },
  )
  const path = data.route?.paths?.[0]
  if (!path) throw new Error('高德未返回路线，请稍后重试或直接打开高德导航。')
  const points = [
    ...(path.steps || []).flatMap((step: any) => parsePolyline(step.polyline)),
    ...parsePolyline(path.polyline),
  ]
  if (!points.length) throw new Error('高德未返回路线轨迹，请直接打开高德导航。')
  return {
    distance: Number(path.distance) || 0,
    duration: Number(path.duration) || 0,
    mode,
    points,
  }
}

async function loadRoute(store: Store) {
  if (!mapInstance.value) {
    routeError.value = '地图尚未就绪，可直接打开高德导航。'
    return
  }
  routeLoading.value = true
  routeError.value = ''
  routeInfo.value = null
  clearRouteOverlay()
  try {
    const route = await requestRoute(store, travelMode.value)
    const amap = (window as unknown as { AMap?: any }).AMap
    if (!amap || !mapInstance.value) throw new Error('地图尚未就绪，可直接打开高德导航。')
    const polyline = new amap.Polyline({
      path: route.points,
      strokeColor: '#247e62',
      strokeWeight: 6,
      strokeOpacity: 0.9,
      lineJoin: 'round',
      showDir: true,
      zIndex: 80,
    })
    polyline.setMap(mapInstance.value)
    routeOverlay.value = polyline
    routeInfo.value = route
    const selectedMarker = storeMarkers.value.find(
      (marker) => marker.getExtData?.()?.id === store.id,
    )
    const overlays = [polyline, userMarker.value, selectedMarker].filter(Boolean)
    mapInstance.value.setFitView(overlays, false, [60, 60, 60, 60])
  } catch (error) {
    routeError.value = amapErrorText(error)
  } finally {
    routeLoading.value = false
    await nextTick()
    // 从列表卡片点“查看路线”时列表曾滚动到卡片，这里把地图和路线摘要重新带回视野。
    document
      .querySelector('.offline-memo-dialog .map-shell')
      ?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }
}

async function viewRoute(store: Store) {
  await selectStore(store.id)
  travelMode.value = 'walk'
  routeError.value = ''
  if (!userLocation.value) {
    routeError.value = '缺少当前位置，无法绘制路线；可直接打开高德导航。'
    return
  }
  try {
    await loadAmap()
    await nextTick()
    await initMap()
  } catch (error) {
    routeError.value = amapErrorText(error)
    return
  }
  await loadRoute(store)
}

function setTravelMode(mode: TravelMode) {
  travelMode.value = mode
  if (selectedStore.value) void loadRoute(selectedStore.value)
}

async function fetchAround(keyword: string, center: [number, number], searchRadius: number) {
  const data = await amapRequest<{ pois?: any[] }>('/v3/place/around', {
    location: center.join(','),
    keywords: keyword,
    radius: String(searchRadius),
    offset: '10',
    page: '1',
    extensions: 'all',
    sortrule: 'distance',
  })
  return (data.pois || [])
    .map((poi) => normalizePoi(poi, center))
    .filter((poi): poi is Store => Boolean(poi))
}

async function fetchText(keyword: string, city: string) {
  const data = await amapRequest<{ pois?: any[] }>('/v3/place/text', {
    keywords: keyword,
    city,
    citylimit: 'true',
    offset: '20',
    page: '1',
    extensions: 'all',
  })
  return (data.pois || [])
    .map((poi) => normalizePoi(poi, userLocation.value))
    .filter((poi): poi is Store => Boolean(poi))
}

function normalizePoi(raw: any, center: [number, number] | null): Store | null {
  const location = parseLocation(raw?.location)
  if (!location) return null
  const name = String(raw?.name || '').trim()
  if (!name) return null
  const rawType = String(raw?.type || '')
  // 高德关键词检索会带出餐饮/生活服务等无关 POI，只保留真正买菜会去的购物类门店。
  if (/餐饮|住宿|公司企业|商务住宅|医疗|科教文化|交通设施|金融|政府|地名地址/.test(rawType)) {
    return null
  }
  const groceryType = /超级市场|超市|生鲜|菜市场|便利店|便民商店|食品店|果品市场|农贸市场/.test(
    rawType,
  )
  const groceryName = /超市|生鲜|菜市场|便利店|商店|食品|果蔬|果品|农贸/.test(name)
  if (!groceryType && !groceryName) return null
  const rawDistance = Number(raw?.distance)
  const distance =
    Number.isFinite(rawDistance) && rawDistance > 0
      ? Math.round(rawDistance)
      : center
        ? haversine(center, location)
        : null
  const bizExt = raw?.biz_ext || {}
  const hours = String(bizExt.opentime2 || bizExt.open_time || '').trim()
  const tel = Array.isArray(raw?.tel)
    ? raw.tel.filter(Boolean).join(' / ')
    : String(raw?.tel || '').trim()
  const type = String(raw?.type || '')
    .split(';')
    .filter(Boolean)
    .pop() || '商超'
  return {
    id: String(raw?.id || `${name}@${location.join(',')}`),
    name,
    address: String(raw?.address || '').trim() || '高德未返回详细地址',
    distance,
    location,
    type,
    tel,
    hours,
  }
}

function dedupeStores(list: Store[]): Store[] {
  const seen = new Set<string>()
  const result: Store[] = []
  for (const store of list) {
    const key = store.id || `${store.name}@${store.location.join(',')}`
    if (seen.has(key)) continue
    seen.add(key)
    result.push(store)
  }
  return result.sort((a, b) => {
    if (a.distance === null && b.distance === null) return a.name.localeCompare(b.name, 'zh-CN')
    if (a.distance === null) return 1
    if (b.distance === null) return -1
    return a.distance - b.distance
  })
}

async function collectAround(keyword: string, center: [number, number], searchRadius: number) {
  const keywords = keyword ? [keyword] : DEFAULT_POI_KEYWORDS
  const settled = await Promise.allSettled(
    keywords.map((item) => fetchAround(item, center, searchRadius)),
  )
  const results: Store[] = []
  const errors: unknown[] = []
  settled.forEach((item) => {
    if (item.status === 'fulfilled') results.push(...item.value)
    else errors.push(item.reason)
  })
  if (!results.length && errors.length) throw errors[0]
  return results
}

async function runSearch(keyword: string, targetRadius: number) {
  const normalizedKeyword = keyword.trim()
  activeKeyword.value = normalizedKeyword
  radius.value = Math.min(Math.max(targetRadius, DEFAULT_RADIUS), MAX_RADIUS)
  storesLoading.value = true
  storesError.value = ''
  routeInfo.value = null
  routeError.value = ''
  clearRouteOverlay()
  try {
    let results: Store[] = []
    if (!userLocation.value) {
      const city = actualCity.value || cityLabel.value
      if (!city || city === '当前位置') throw new Error('请先定位，或选择全局城市后手动搜索。')
      results = await fetchText(normalizedKeyword || '超市', city)
    } else {
      results = await collectAround(normalizedKeyword, userLocation.value, radius.value)
      if (results.length < 10 && radius.value < 5000) {
        radius.value = 5000
        results = await collectAround(normalizedKeyword, userLocation.value, radius.value)
      }
      if (normalizedKeyword && !results.length) {
        try {
          results = await fetchText(normalizedKeyword, actualCity.value || cityLabel.value)
        } catch {
          // 周边搜索已经成功但为空，文本搜索失败不覆盖空结果状态。
        }
      }
    }
    const previousId = selectedStoreId.value
    stores.value = dedupeStores(results).slice(0, 20)
    if (previousId && !stores.value.some((store) => store.id === previousId)) {
      selectedStoreId.value = ''
    }
  } catch (error) {
    stores.value = []
    selectedStoreId.value = ''
    storesError.value = amapErrorText(error)
  } finally {
    storesLoading.value = false
    await nextTick()
    syncMarkers()
  }
}

async function manualSearch() {
  const keyword = searchText.value.trim()
  if (!keyword) {
    await resetSearch()
    return
  }
  await runSearch(keyword, DEFAULT_RADIUS)
}

async function resetSearch() {
  searchText.value = ''
  await runSearch('', DEFAULT_RADIUS)
}

async function expandSearch() {
  const nextRadius = Math.min(radius.value + 2000, MAX_RADIUS)
  await runSearch(activeKeyword.value, nextRadius)
}

function backToMemo() {
  destroyMap()
  view.value = 'memo'
}
</script>

<template>
  <el-dialog
    v-model="open"
    :title="dialogTitle"
    :width="dialogWidth"
    append-to-body
    class="offline-memo-dialog"
  >
    <template v-if="view === 'memo'">
      <div class="memo-hero">
        <div class="memo-emoji">🏪</div>
        <div>
          <span class="memo-kicker">OFFLINE SHOPPING</span>
          <h3>附近超市 · 边走边买</h3>
          <p>看到一样勾一样，买完再回来线上补。</p>
        </div>
      </div>

      <div class="memo-scope">
        <span
          v-for="chip in scopeChips"
          :key="chip.key"
          class="memo-scope-chip"
          :class="chip.key"
        >
          <span aria-hidden="true">{{ chip.icon }}</span>{{ chip.label }}
        </span>
        <span class="memo-scope-total">线下备忘录共{{ items.length }}项</span>
      </div>
      <p class="memo-scope-note">{{ scopeNote }}</p>

      <div class="memo-progress">
        <div class="memo-progress-head">
          <span>采购进度</span>
          <strong>{{ doneCount }}/{{ items.length }}</strong>
        </div>
        <el-progress :percentage="progress" :show-text="false" :stroke-width="7" color="#2f9b78" />
      </div>

      <div v-if="items.length" class="memo-list">
        <div v-for="item in items" :key="item.id" class="memo-row" :class="{ done: checkedIds.includes(item.id) }">
          <el-checkbox
            :model-value="checkedIds.includes(item.id)"
            @update:model-value="toggle(item.id)"
          />
          <div class="memo-main">
            <span class="memo-category" :class="item.category || 'fresh'">{{ categoryLabel(item.category) }}</span>
            <strong>{{ item.name }}</strong>
            <span>{{ item.detail }}</span>
          </div>
          <span class="memo-state">{{ checkedIds.includes(item.id) ? '已买' : '待买' }}</span>
        </div>
      </div>
      <p v-else class="memo-empty">当前没有需要线下采购的食材。</p>

      <p class="memo-note">这是线下采购备忘录，勾选不会扣库存，也不会触发线上结算。</p>

      <div v-if="selectedStore" class="memo-selected-store">
        <span>已选门店</span>
        <strong>{{ selectedStore.name }}</strong>
        <em>{{ selectedStore.address }}</em>
        <button type="button" @click="openMap">查看真实地图</button>
      </div>
    </template>

    <template v-else>
      <div class="map-hero">
        <div class="map-hero-copy">
          <span class="map-kicker">NEARBY STORES · AMAP REAL DATA</span>
          <h3>附近商超·高德地图</h3>
          <p v-if="actualCity" class="map-location-line">
            当前定位：{{ actualCity }}<span v-if="actualAddress"> · {{ actualAddress }}</span>
          </p>
          <p v-else class="map-location-line">正在获取真实定位…</p>
          <p class="map-global-line">
            全局城市：{{ cityLabel }} · {{ locationSourceLabel }}
            <span v-if="weatherSummary"> · {{ weatherSummary }}</span>
          </p>
        </div>
        <span class="map-real-badge">高德真实数据</span>
      </div>

      <div v-if="locationNotice" class="map-notice">
        <span>{{ locationNotice }}</span>
        <span class="map-notice-actions">
          <button type="button" @click="retryLocation">重试定位</button>
          <button type="button" @click="focusSearchInput">手动搜索</button>
          <a :href="externalSearchUrl" target="_blank" rel="noopener noreferrer">在高德搜索</a>
        </span>
      </div>

      <div v-if="cityMismatch" class="map-city-warning">
        <p>
          当前定位与全局城市不一致：定位 {{ actualCity }} · 全局 {{ cityLabel }}。地图按当前位置搜索，不会自动修改全局天气城市。
        </p>
        <button type="button" @click="useGlobalCity">按全局城市搜索</button>
      </div>

      <div class="map-search-row">
        <el-input
          ref="searchInputRef"
          v-model="searchText"
          clearable
          placeholder="搜索超市、生鲜店、菜市场，或具体店名/地址"
          @keyup.enter="manualSearch"
          @clear="resetSearch"
        >
          <template #prefix><span aria-hidden="true">🔍</span></template>
        </el-input>
        <el-button type="primary" :loading="storesLoading" @click="manualSearch">搜索</el-button>
        <el-button v-if="searchText" text @click="resetSearch">恢复附近</el-button>
      </div>
      <p class="map-search-hint">
        默认搜索：超市、生鲜超市、生鲜店、菜市场、便利店 · 半径 {{ radiusLabel }} · 结果按距离排序
        <span v-if="activeKeyword"> · 当前关键词：{{ activeKeyword }}</span>
      </p>

      <div class="map-shell">
        <div ref="mapRef" class="amap-canvas" aria-label="高德地图，显示当前位置与附近商超"></div>
        <div v-if="mapStatusText" class="map-overlay" role="status" aria-live="polite">
          <span class="map-spinner" aria-hidden="true"></span>
          <strong>{{ mapStatusText }}</strong>
        </div>
        <div v-else-if="mapError" class="map-overlay map-overlay--error">
          <strong>地图暂不可用</strong>
          <p>{{ mapError }}</p>
          <div class="map-overlay-actions">
            <button type="button" @click="retryLocation">重新定位/重试</button>
            <button type="button" @click="focusSearchInput">手动搜索</button>
            <a :href="externalSearchUrl" target="_blank" rel="noopener noreferrer">在高德地图搜索</a>
          </div>
        </div>
      </div>
      <p class="map-source-line">
        地图 / POI 来源：高德地图 · {{ locationSourceLabel }} · 当前返回 {{ stores.length }} 条真实结果
      </p>

      <div
        v-if="storesLoading"
        class="store-skeletons"
        role="status"
        aria-live="polite"
        aria-label="正在获取附近商超"
      >
        <div v-for="index in 3" :key="index" class="store-skeleton">
          <span></span><span></span><span></span>
        </div>
      </div>

      <div v-else-if="storesError" class="map-error-panel">
        <strong>附近商超获取失败</strong>
        <p>{{ storesError }}</p>
        <div class="map-error-actions">
          <el-button size="small" @click="retrySearch">重试</el-button>
          <el-button size="small" type="primary" plain @click="openExternalSearch">在高德地图搜索</el-button>
        </div>
      </div>

      <div v-else-if="!stores.length" class="map-empty">
        <strong>附近3-5km未搜索到超市/生鲜店</strong>
        <p>可扩大搜索范围，或打开高德地图查看更全的真实结果。</p>
        <div class="map-error-actions">
          <el-button size="small" type="primary" plain @click="expandSearch">扩大范围到 {{ nextRadiusLabel }}</el-button>
          <el-button size="small" @click="openExternalSearch">打开高德地图</el-button>
        </div>
      </div>

      <template v-else>
        <section v-if="selectedStore" class="store-focus">
          <div class="store-focus-head">
            <div>
              <span class="store-focus-eyebrow">已选门店 · 高德地图</span>
              <strong>{{ selectedStore.name }}</strong>
              <p>{{ selectedStore.address }}</p>
            </div>
            <b class="store-focus-distance">{{ distanceText(selectedStore.distance) }}</b>
          </div>
          <div class="store-meta-row">
            <span>{{ selectedStore.type }}</span>
            <span v-if="selectedStore.hours">营业 {{ selectedStore.hours }}</span>
            <span v-if="selectedStore.tel">电话 {{ selectedStore.tel }}</span>
            <span>来源：高德地图</span>
          </div>
          <div class="mode-tabs" role="tablist" aria-label="出行方式">
            <button
              v-for="option in travelOptions"
              :key="option.key"
              type="button"
              class="mode-tab"
              :class="{ active: travelMode === option.key }"
              role="tab"
              :aria-selected="travelMode === option.key"
              @click="setTravelMode(option.key)"
            >
              <span aria-hidden="true">{{ option.icon }}</span>{{ option.label }}
            </button>
          </div>
          <p v-if="routeLoading" class="route-summary route-summary--loading">正在向高德请求{{ activeTravelLabel }}路线…</p>
          <p v-else-if="routeError" class="route-summary route-summary--error">{{ routeError }}</p>
          <p v-else-if="routeInfo" class="route-summary">
            高德{{ activeTravelLabel }}路线 · 约 {{ durationText(routeInfo.duration) }} · 全程
            {{ distanceText(routeInfo.distance) }}
          </p>
          <p v-else class="route-summary route-summary--hint">选择出行方式并绘制路线，或直接打开高德导航。</p>
          <div class="store-focus-actions">
            <el-button size="small" @click="viewRoute(selectedStore)">查看路线</el-button>
            <el-button size="small" type="primary" @click="openNavigation(selectedStore)">高德导航</el-button>
            <el-button size="small" @click="copyStoreAddress(selectedStore)">复制地址</el-button>
            <el-button size="small" text @click="openAmapMarker(selectedStore)">在高德打开</el-button>
          </div>
        </section>

        <div class="store-list">
          <article
            v-for="store in stores"
            :key="store.id"
            class="store-card"
            :class="{ active: selectedStoreId === store.id }"
            :data-store-id="store.id"
            tabindex="0"
            @click="selectStore(store.id)"
            @keydown.enter.prevent="selectStore(store.id)"
          >
            <div class="store-card-head">
              <div>
                <strong>{{ store.name }}</strong>
                <span class="store-type">{{ store.type }}</span>
              </div>
              <b class="store-distance">{{ distanceText(store.distance) }}</b>
            </div>
            <p class="store-address">📍 {{ store.address }}</p>
            <div class="store-meta-row">
              <span v-if="store.hours">营业 {{ store.hours }}</span>
              <span v-if="store.tel">电话 {{ store.tel }}</span>
              <span class="store-source">来源：高德地图</span>
            </div>
            <div class="store-card-actions" @click.stop>
              <button type="button" @click="viewRoute(store)">查看路线</button>
              <button type="button" @click="openNavigation(store)">高德导航</button>
              <button type="button" @click="copyStoreAddress(store)">复制地址</button>
              <button type="button" @click="openAmapMarker(store)">在高德打开</button>
            </div>
          </article>
        </div>

        <div class="map-more-row">
          <el-button v-if="radius < 10000" plain size="small" @click="expandSearch">
            扩大范围到 {{ nextRadiusLabel }}
          </el-button>
          <el-button text size="small" @click="openExternalSearch">在高德地图继续搜索</el-button>
        </div>
      </template>
    </template>

    <section v-if="view !== 'memo'" class="map-pick-panel">
      <div class="map-pick-head">
        <strong>到店勾选</strong>
        <span>{{ doneCount }}/{{ items.length }}</span>
      </div>
      <p>勾选只更新备忘录，不扣库存、不触发线上结算。</p>
      <div class="map-pick-list">
        <label v-for="item in items" :key="item.id" class="map-pick-item" :class="{ done: checkedIds.includes(item.id) }">
          <input
            type="checkbox"
            :checked="checkedIds.includes(item.id)"
            @change="toggle(item.id)"
          />
          <span>{{ item.name }}</span>
          <em>{{ item.detail }}</em>
        </label>
      </div>
    </section>

    <template #footer>
      <template v-if="view === 'memo'">
        <el-button type="primary" class="memo-map-button" @click="openMap">🗺️ 打开附近商超地图</el-button>
        <el-button type="success" class="memo-copy-button" @click="copyText">📋 复制清单文本</el-button>
        <el-button text @click="open = false">关闭</el-button>
      </template>
      <template v-else>
        <el-button
          type="success"
          plain
          class="memo-mark-button"
          :disabled="!items.length || doneCount === items.length"
          @click="markAllPurchased"
        >
          ✅ 标记已到店 / 已购买
        </el-button>
        <el-button type="primary" class="memo-map-button" @click="backToMemo">{{ backLabel }}</el-button>
      </template>
    </template>
  </el-dialog>

  <Teleport to="body">
    <Transition name="offline-toast">
      <div
        v-if="toast"
        class="offline-inline-toast"
        :class="toast.type"
        role="status"
        aria-live="polite"
      >
        <span class="offline-toast-icon" aria-hidden="true">{{ toastIcon(toast.type) }}</span>
        <span>{{ toast.message }}</span>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
:global(.offline-memo-dialog) {
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - var(--kitchen-hud-bottom, 62px) - 20px);
  margin-top: 8px !important;
  overflow: hidden;
  border: 1px solid rgba(151, 190, 168, 0.38) !important;
  border-radius: 22px !important;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 244, 214, 0.66), transparent 34%),
    linear-gradient(155deg, #fffdf7, #f2faf4 62%, #eef7ef) !important;
  box-shadow: 0 28px 80px rgba(31, 70, 51, 0.24) !important;
}

:global(.offline-memo-dialog .el-dialog__header) {
  flex: 0 0 auto;
  padding: 18px 20px 8px;
  margin: 0;
}

:global(.offline-memo-dialog .el-dialog__title) {
  color: #173e32;
  font-size: 17px;
  font-weight: 800;
}

:global(.offline-memo-dialog .el-dialog__body) {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 8px 20px 14px;
}

:global(.offline-memo-dialog .el-dialog__footer) {
  flex: 0 0 auto;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  padding: 10px 20px 16px;
  border-top: 1px solid rgba(151, 190, 168, 0.22);
  background: rgba(250, 255, 250, 0.8);
}

.offline-inline-toast {
  position: fixed;
  top: 18px;
  left: 50%;
  z-index: 3000;
  display: flex;
  align-items: center;
  gap: 7px;
  max-width: min(90vw, 420px);
  padding: 9px 13px;
  border: 1px solid #cfe3d8;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.98);
  box-shadow: 0 8px 24px rgba(31, 70, 51, 0.16);
  color: #27513f;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.45;
  pointer-events: none;
  transform: translateX(-50%);
}

.offline-inline-toast.warning {
  border-color: #ead9ac;
  background: #fffdf4;
  color: #725a20;
}

.offline-inline-toast.error {
  border-color: #edc8c3;
  background: #fff9f8;
  color: #82443b;
}

.offline-inline-toast.info {
  border-color: #cbdde9;
  background: #f8fcff;
  color: #365d70;
}

.offline-toast-icon {
  flex: none;
  font-size: 12px;
}

.offline-toast-enter-active,
.offline-toast-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.offline-toast-enter-from,
.offline-toast-leave-to {
  opacity: 0;
  transform: translate(-50%, -5px);
}

:global(.offline-memo-dialog .el-dialog__footer .el-button) {
  margin-left: 0;
}

.memo-hero {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 13px 14px;
  border-radius: 14px;
  background: linear-gradient(135deg, #eef8f1, #fbf7ec);
  border: 1px solid #dcece2;
}

.memo-emoji {
  flex: none;
  width: 48px;
  height: 48px;
  display: grid;
  place-items: center;
  border-radius: 13px;
  background: #fff;
  font-size: 27px;
  box-shadow: 0 4px 12px rgba(37, 91, 67, 0.08);
}

.memo-kicker,
.map-kicker {
  font-size: 9.5px;
  letter-spacing: 0.12em;
  color: #6d9483;
  font-weight: 700;
}

.memo-hero h3 {
  margin: 2px 0 3px;
  font-size: 17px;
  color: #1f3e31;
}

.memo-hero p {
  margin: 0;
  font-size: 11.5px;
  color: #6d887b;
}

.memo-scope {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 12px 0 5px;
}

.memo-scope-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid #d5e8dc;
  background: #f4fbf6;
  color: #2c6d53;
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1.35;
}

.memo-scope-chip.grain {
  border-color: #eadfbe;
  background: #fff9e8;
  color: #7a6025;
}

.memo-scope-chip.staple {
  border-color: #ecdcc5;
  background: #fff8ed;
  color: #7e5c2d;
}

.memo-scope-total {
  display: inline-flex;
  align-items: center;
  padding: 4px 8px;
  border-radius: 999px;
  background: #e7f3ea;
  color: #2f6b51;
  font-size: 10.5px;
  font-weight: 800;
}

.memo-scope-note {
  margin: 0 0 10px;
  color: #778b7f;
  font-size: 10.5px;
  line-height: 1.55;
}

.memo-progress {
  margin: 10px 2px 10px;
}

.memo-progress-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 6px;
  color: #61796c;
  font-size: 11.5px;
}

.memo-progress-head strong {
  color: #267456;
  font-size: 12.5px;
}

.memo-list {
  display: grid;
  gap: 7px;
  max-height: 38vh;
  overflow: auto;
  padding-right: 2px;
}

.memo-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid #dcebe1;
  border-radius: 10px;
  background: #fff;
  transition: background 0.15s, border-color 0.15s;
}

.memo-row.done {
  background: #f3faf5;
  border-color: #cbe6d6;
}

.memo-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.memo-category {
  align-self: flex-start;
  padding: 1px 5px;
  border-radius: 5px;
  background: #eef7f1;
  color: #34785b;
  font-size: 9px;
  font-weight: 800;
  line-height: 1.5;
}

.memo-category.grain {
  background: #fff5dc;
  color: #785c1f;
}

.memo-category.staple {
  background: #fff0df;
  color: #7e5523;
}

.memo-main strong {
  font-size: 13px;
  color: #263f33;
}

.memo-row.done .memo-main strong {
  color: #83998d;
  text-decoration: line-through;
}

.memo-main span:not(.memo-category) {
  font-size: 10.5px;
  color: #71877b;
  line-height: 1.5;
}

.memo-state {
  margin-left: auto;
  flex: none;
  font-size: 10px;
  color: #7b9185;
  background: #f3f7f4;
  border-radius: 999px;
  padding: 2px 7px;
}

.memo-row.done .memo-state {
  color: #2f7a60;
  background: #e4f3e9;
}

.memo-empty {
  margin: 20px 0;
  color: #7d9185;
  text-align: center;
}

.memo-note {
  margin: 12px 0 0;
  color: #7f9488;
  font-size: 11px;
  line-height: 1.6;
}

.map-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.map-hero h3 {
  margin: 2px 0 3px;
  color: #1d3f31;
  font-size: 19px;
}

.map-hero p {
  margin: 0;
  color: #648174;
  font-size: 11px;
}

.store-list {
  display: grid;
  gap: 7px;
}

.store-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 10px 11px;
  border: 1px solid #d8e9de;
  border-radius: 11px;
  background: #fff;
  color: #324f3f;
  text-align: left;
  font: inherit;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}

.store-card:hover {
  border-color: #76b294;
  box-shadow: 0 6px 16px rgba(47, 108, 78, 0.1);
  transform: translateY(-1px);
}

.store-card:focus-visible {
  outline: 3px solid rgba(47, 155, 120, 0.34);
  outline-offset: 2px;
}

.store-card-top,
.store-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.store-card-top strong {
  color: #1f4634;
  font-size: 13px;
}

.store-card-top i {
  flex: none;
  padding: 2px 6px;
  border-radius: 999px;
  background: #e5f5e9;
  color: #2d7a57;
  font-size: 9.5px;
  font-style: normal;
  font-weight: 800;
}

.store-address {
  color: #60796b;
  font-size: 10.5px;
  line-height: 1.45;
}

.store-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
}

.store-meta b {
  color: #3e7058;
  font-size: 10px;
  font-weight: 650;
}

.store-card-foot em {
  color: #829589;
  font-size: 9.5px;
  font-style: normal;
}

.store-card-foot strong {
  flex: none;
  color: #2b7456;
  font-size: 10.5px;
}

.route-head {
  padding: 12px 13px;
  border: 1px solid #d7e9dd;
  border-radius: 13px;
  background: #f8fdf9;
}

.route-back {
  padding: 0;
  border: 0;
  background: transparent;
  color: #2d7558;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}

.route-head h3 {
  margin: 5px 0 3px;
  color: #1d4231;
  font-size: 18px;
}

.route-head p {
  margin: 0 0 7px;
  color: #5f7b6d;
  font-size: 11px;
  line-height: 1.5;
}

.mode-tabs {
  display: flex;
  gap: 6px;
  margin: 11px 0;
}

.mode-tab {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 0;
  min-height: 38px;
  padding: 5px 8px;
  border: 1px solid #d3e4d9;
  border-radius: 9px;
  background: #fff;
  color: #527263;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.mode-tab small {
  color: #7d9587;
  font-size: 9px;
  font-weight: 500;
}

.mode-tab.active {
  border-color: #2f8b6b;
  background: #e7f7ed;
  color: #1f684c;
  box-shadow: inset 0 0 0 1px rgba(47, 139, 107, 0.16);
}

.mode-tab:focus-visible {
  outline: 3px solid rgba(47, 155, 120, 0.34);
  outline-offset: 2px;
}

.route-steps {
  display: grid;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.route-steps li {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 7px 8px;
  border-bottom: 1px dashed #dfece4;
}

.route-steps li > span {
  display: grid;
  place-items: center;
  flex: none;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #e1f2e7;
  color: #2b7154;
  font-size: 9.5px;
  font-weight: 800;
}

.route-steps p {
  margin: 0;
  color: #3d5849;
  font-size: 11px;
  line-height: 1.55;
}

.route-arrival {
  margin: 10px 0;
  color: #2f7055;
  font-size: 11px;
  font-weight: 700;
}

.map-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin: 10px 0;
}

.map-actions :deep(.el-button) {
  margin-left: 0;
}

.map-fallback {
  margin: 8px 0;
  padding: 7px 9px;
  border-radius: 8px;
  background: #fff8e8;
  color: #7c5d25;
  font-size: 10.5px;
  line-height: 1.5;
}

/* 真实高德地图 / POI 样式 */
.map-hero {
  align-items: flex-start;
  padding: 12px 13px;
  border: 1px solid #d6eadc;
  border-radius: 14px;
  background:
    radial-gradient(circle at 100% 0%, rgba(232, 248, 236, 0.9), transparent 45%),
    linear-gradient(135deg, #fbfdf8, #eef9f2);
}

.map-hero-copy {
  min-width: 0;
}

.map-hero h3 {
  margin: 3px 0 4px;
  color: #173f30;
  font-size: 19px;
  letter-spacing: 0.01em;
}

.map-kicker {
  color: #4c8a6c;
  font-size: 9px;
}

.map-location-line {
  max-width: 100%;
  overflow: hidden;
  color: #355d4a;
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.map-global-line {
  margin-top: 2px !important;
  color: #708c7d !important;
  font-size: 10.5px !important;
}

.map-real-badge {
  flex: none;
  padding: 4px 8px;
  border: 1px solid #bfe3ca;
  border-radius: 999px;
  background: #e9f9ee;
  color: #23724f;
  font-size: 10px;
  font-weight: 800;
  white-space: nowrap;
}

.map-notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 8px;
  margin: 8px 0;
  padding: 7px 9px;
  border: 1px solid #cfe6d8;
  border-radius: 9px;
  background: #f4fbf6;
  color: #4f705e;
  font-size: 10.5px;
  line-height: 1.55;
}

.map-notice > span:first-child {
  flex: 1 1 280px;
}

.map-notice-actions {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 5px;
}

.map-notice-actions button,
.map-notice-actions a {
  padding: 2px 5px;
  border: 0;
  border-radius: 4px;
  background: #e2f3e8;
  color: #2b7053;
  font: inherit;
  font-size: 9.5px;
  font-weight: 800;
  text-decoration: none;
  cursor: pointer;
}

.map-city-warning {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  margin: 8px 0;
  padding: 8px 10px;
  border: 1px solid #ead9ac;
  border-radius: 10px;
  background: #fffaf0;
  color: #725a20;
}

.map-city-warning p {
  flex: 1 1 260px;
  margin: 0;
  font-size: 10.5px;
  line-height: 1.55;
}

.map-city-warning button {
  flex: none;
  padding: 5px 8px;
  border: 1px solid #d8bd7b;
  border-radius: 7px;
  background: #fff;
  color: #70551e;
  font: inherit;
  font-size: 10px;
  font-weight: 800;
  cursor: pointer;
}

.map-search-row {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 10px 0 4px;
}

.map-search-row :deep(.el-input) {
  flex: 1 1 auto;
  min-width: 0;
}

.map-search-row :deep(.el-button) {
  flex: none;
  margin-left: 0;
}

.map-search-hint {
  margin: 0 0 8px;
  color: #789083;
  font-size: 10px;
  line-height: 1.55;
}

.map-shell {
  position: relative;
  height: 302px;
  min-height: 262px;
  overflow: hidden;
  border: 1px solid #c5ddce;
  border-radius: 15px;
  background: #e8f0ea;
  box-shadow: 0 6px 18px rgba(35, 80, 57, 0.08);
}

.amap-canvas {
  width: 100%;
  height: 100%;
}

.amap-canvas :deep(.amap-container) {
  width: 100%;
  height: 100%;
}

.map-overlay {
  position: absolute;
  inset: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 20px;
  background: rgba(249, 255, 251, 0.93);
  color: #2e5c46;
  text-align: center;
}

.map-overlay strong {
  font-size: 13px;
}

.map-overlay p {
  max-width: 92%;
  margin: 0;
  color: #6a8476;
  font-size: 11px;
  line-height: 1.6;
}

.map-overlay--error {
  background: rgba(255, 253, 247, 0.96);
}

.map-overlay-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
  margin-top: 4px;
}

.map-overlay-actions button,
.map-overlay-actions a {
  padding: 5px 9px;
  border: 1px solid #c7e0d1;
  border-radius: 7px;
  background: #fff;
  color: #286c4f;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  text-decoration: none;
  cursor: pointer;
}

.map-overlay-actions button:first-child {
  border-color: #2f8b6b;
  background: #edf9f1;
}

.map-spinner {
  width: 22px;
  height: 22px;
  border: 3px solid #d5eadc;
  border-top-color: #2f8b6b;
  border-radius: 50%;
  animation: map-spin 0.8s linear infinite;
}

@keyframes map-spin {
  to {
    transform: rotate(360deg);
  }
}

.map-source-line {
  margin: 6px 1px 8px;
  color: #789083;
  font-size: 9.5px;
  line-height: 1.5;
}

.store-skeletons {
  display: grid;
  gap: 7px;
}

.store-skeleton {
  display: grid;
  gap: 6px;
  padding: 11px;
  border: 1px solid #e0ede5;
  border-radius: 11px;
  background: #fff;
}

.store-skeleton span {
  display: block;
  height: 9px;
  border-radius: 999px;
  background: linear-gradient(90deg, #edf5ef, #f8fcf9, #edf5ef);
  background-size: 200% 100%;
  animation: skeleton-shine 1.3s ease-in-out infinite;
}

.store-skeleton span:nth-child(1) {
  width: 44%;
  height: 12px;
}

.store-skeleton span:nth-child(2) {
  width: 78%;
}

.store-skeleton span:nth-child(3) {
  width: 55%;
}

@keyframes skeleton-shine {
  to {
    background-position: -200% 0;
  }
}

.map-error-panel,
.map-empty {
  padding: 14px;
  border: 1px solid #e3eadf;
  border-radius: 12px;
  background: #fffdf8;
  text-align: center;
}

.map-error-panel strong,
.map-empty strong {
  color: #365c47;
  font-size: 12.5px;
}

.map-error-panel p,
.map-empty p {
  margin: 5px 0 9px;
  color: #788c80;
  font-size: 10.5px;
  line-height: 1.6;
}

.map-error-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 7px;
}

.map-error-actions :deep(.el-button) {
  margin-left: 0;
}

.store-focus {
  margin: 8px 0 9px;
  padding: 11px;
  border: 1px solid #bfe0ca;
  border-radius: 13px;
  background: linear-gradient(145deg, #f9fffb, #eef9f1);
  box-shadow: 0 5px 16px rgba(40, 101, 71, 0.07);
}

.store-focus-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.store-focus-head > div {
  min-width: 0;
}

.store-focus-eyebrow {
  color: #4f8b6b;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.08em;
}

.store-focus-head strong {
  display: block;
  margin: 2px 0 3px;
  color: #194932;
  font-size: 15px;
}

.store-focus-head p {
  margin: 0;
  color: #5c7668;
  font-size: 10.5px;
  line-height: 1.5;
}

.store-focus-distance {
  flex: none;
  color: #23724f;
  font-size: 13px;
  white-space: nowrap;
}

.store-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-top: 6px;
  color: #6e8578;
  font-size: 9.5px;
  line-height: 1.5;
}

.store-meta-row span {
  overflow-wrap: anywhere;
}

.store-source {
  color: #36785a;
  font-weight: 750;
}

.mode-tabs {
  margin: 9px 0 7px;
}

.mode-tab {
  min-height: 32px;
  padding: 4px 8px;
  font-size: 10.5px;
}

.route-summary {
  margin: 5px 0;
  padding: 6px 8px;
  border-radius: 7px;
  background: #eef9f2;
  color: #2e6b50;
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1.5;
}

.route-summary--loading {
  color: #5c7668;
  font-weight: 500;
}

.route-summary--error {
  background: #fff8f1;
  color: #8a5a2b;
  font-weight: 600;
}

.route-summary--hint {
  background: #f7fbf8;
  color: #7c9184;
  font-weight: 500;
}

.store-focus-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.store-focus-actions :deep(.el-button) {
  margin-left: 0;
}

.store-card {
  gap: 5px;
  padding: 10px 11px;
  border-color: #d9e9df;
  background: #fff;
}

.store-card:hover {
  border-color: #77b596;
  box-shadow: 0 6px 16px rgba(38, 99, 69, 0.1);
  transform: translateY(-1px);
}

.store-card.active {
  border-color: #2f8b6b;
  background: #f6fdf8;
  box-shadow: 0 0 0 1px rgba(47, 139, 107, 0.16);
}

.store-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.store-card-head > div {
  min-width: 0;
}

.store-card-head strong {
  display: block;
  color: #1f4634;
  font-size: 13px;
  line-height: 1.4;
}

.store-type {
  display: inline-block;
  margin-top: 2px;
  color: #6f897b;
  font-size: 9px;
}

.store-distance {
  flex: none;
  color: #23724f;
  font-size: 12px;
  white-space: nowrap;
}

.store-address {
  margin: 0;
  color: #60796b;
  font-size: 10.5px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.store-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 2px;
}

.store-card-actions button {
  padding: 4px 7px;
  border: 1px solid #d2e6da;
  border-radius: 6px;
  background: #f8fdf9;
  color: #2c7053;
  font: inherit;
  font-size: 9.5px;
  font-weight: 700;
  cursor: pointer;
}

.store-card-actions button:hover {
  border-color: #8bc2a4;
  background: #edf9f1;
}

.store-card-actions button:nth-child(2) {
  border-color: #2f8b6b;
  background: #2f8b6b;
  color: #fff;
}

.map-more-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 7px;
  margin: 10px 0 0;
}

.map-more-row :deep(.el-button) {
  margin-left: 0;
}

.memo-selected-store {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px 8px;
  margin-top: 10px;
  padding: 8px 9px;
  border: 1px solid #cfe6d8;
  border-radius: 9px;
  background: #f4fbf6;
}

.memo-selected-store span {
  padding: 1px 5px;
  border-radius: 4px;
  background: #e1f3e7;
  color: #2e7053;
  font-size: 9px;
  font-weight: 800;
}

.memo-selected-store strong {
  color: #26533e;
  font-size: 11px;
}

.memo-selected-store em {
  min-width: 0;
  color: #6c8477;
  font-size: 9.5px;
  font-style: normal;
  overflow-wrap: anywhere;
}

.memo-selected-store button {
  margin-left: auto;
  padding: 3px 6px;
  border: 0;
  background: transparent;
  color: #2c7557;
  font: inherit;
  font-size: 9.5px;
  font-weight: 800;
  cursor: pointer;
}

.map-pick-panel {
  margin-top: 12px;
  padding: 10px 11px;
  border: 1px solid #d6e8dc;
  border-radius: 12px;
  background: #fbfefb;
}

.map-pick-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 3px;
}

.map-pick-head strong {
  color: #2c5a43;
  font-size: 12px;
}

.map-pick-head span {
  color: #2f7a5b;
  font-size: 11px;
  font-weight: 800;
}

.map-pick-panel > p {
  margin: 0 0 7px;
  color: #7b9183;
  font-size: 9.5px;
}

.map-pick-list {
  display: grid;
  gap: 5px;
}

.map-pick-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 5px 6px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid #e5efe8;
  color: #3b5949;
  font-size: 10.5px;
  cursor: pointer;
}

.map-pick-item.done {
  background: #f0f9f3;
  border-color: #c9e6d4;
}

.map-pick-item input {
  width: 14px;
  height: 14px;
  accent-color: #2f8b6b;
  cursor: pointer;
}

.map-pick-item em {
  margin-left: auto;
  color: #81968a;
  font-size: 9.5px;
  font-style: normal;
  text-align: right;
}

.memo-map-button {
  min-height: 38px;
  font-weight: 800;
}

.memo-copy-button {
  min-height: 38px;
}

@media (max-width: 820px) {
  :global(.offline-memo-dialog) {
    margin-top: 8px !important;
  }
}

@media (max-width: 768px) {
  /* 线下备忘录/高德地图手机端全屏，底部按钮避开 Home 指示条。 */
  :global(.offline-memo-dialog) {
    width: 100vw !important;
    max-width: 100vw !important;
    height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    margin: 0 !important;
    border-right: 0 !important;
    border-left: 0 !important;
    border-radius: 0 !important;
  }

  :global(.offline-memo-dialog .el-dialog__header) {
    padding: 14px 14px 8px;
  }

  :global(.offline-memo-dialog .el-dialog__body) {
    padding: 6px 14px 12px;
  }

  :global(.offline-memo-dialog .el-dialog__footer) {
    padding: 9px 14px calc(12px + env(safe-area-inset-bottom));
  }
}

@media (max-width: 560px) {

  :global(.offline-memo-dialog .el-dialog__footer) {
    flex-direction: column;
  }

  :global(.offline-memo-dialog .el-dialog__footer .el-button) {
    width: 100%;
  }

  .map-shell {
    height: 262px;
    min-height: 262px;
  }

  .map-hero {
    padding: 10px;
  }

  .map-hero h3 {
    font-size: 17px;
  }

  .map-real-badge {
    padding: 3px 6px;
    font-size: 9px;
  }

  .map-search-row {
    flex-wrap: wrap;
  }

  .map-search-row :deep(.el-input) {
    flex: 1 1 100%;
  }

  .map-search-row :deep(.el-button) {
    flex: 1;
  }

  .store-focus-actions :deep(.el-button),
  .map-error-actions :deep(.el-button) {
    flex: 1 1 calc(50% - 5px);
  }

  .mode-tab {
    gap: 3px;
  }

  .map-pick-item {
    flex-wrap: wrap;
  }

  .map-pick-item em {
    width: 100%;
    margin-left: 21px;
    text-align: left;
  }
}
</style>
