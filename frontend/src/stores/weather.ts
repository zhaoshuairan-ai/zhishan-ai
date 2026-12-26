import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { cachedUser } from '@/api/client'

/**
 * 全站唯一的天气数据源。
 *
 * 约定：
 * 1. 只有这个 store 可以请求、选择、降级和持久化城市天气；
 * 2. 页面只读 current / cityWeather，不再各自维护城市或温度；
 * 3. 用户主动选中的城市会写入 localStorage，刷新、返回其他页面都保持不变；
 * 4. 定位结果只生成“是否切换”的建议，用户确认前绝不改写全局城市；
 * 5. 天气接口失败时保留当前城市，只标记天气暂不可用并发一条去重提示。
 */
export interface SystemWeather {
  city: string
  adcode: string
  emoji: string
  temperature: number | null
  description: string
  condition: string
  severe: boolean
  /** 数据来源：高德实时、本地缓存、同步中、暂不可用。 */
  source: 'amap' | 'cache' | 'pending' | 'unavailable'
  /** 城市选择来源：用户主动切换、定位、默认降级或缓存恢复。 */
  origin: 'user' | 'auto' | 'fallback' | 'cache'
  updatedAt: number
}

export interface WeatherCity {
  name: string
  adcode: string
}

export interface CityWeatherSnapshot {
  city: string
  adcode: string
  emoji: string
  temperature: number | null
  description: string
  condition: string
  severe: boolean
  updatedAt: number
}

export interface WeatherNotice {
  id: number
  text: string
}

/**
 * 定位结果与全局城市不一致时，只生成这一条待确认建议。
 * 在用户明确点“同步为定位城市”之前，绝不改写全局城市。
 */
export interface WeatherLocationSuggestion {
  city: WeatherCity
  currentCity: string
  mode: 'auto' | 'manual'
}

/** 下拉里的固定城市；如果定位到列表外城市，组件会自动补一项当前城市。 */
export const WEATHER_CITIES: WeatherCity[] = [
  { name: '唐山', adcode: '130200' },
  { name: '北京', adcode: '110000' },
  { name: '上海', adcode: '310000' },
  { name: '广州', adcode: '440100' },
  { name: '成都', adcode: '510100' },
]

const CACHE_KEY = 'fsai_system_weather_v3'
// v2 起只有“用户主动选城/确认定位”才会写入，旧版自动 IP 选城结果全部忽略。
const SELECTION_KEY = 'fsai_weather_city_v2'
const SNAPSHOT_KEY = 'fsai_weather_city_snapshots_v1'
/** 自动定位只允许在首次进入时尝试一次；失败/取消也写入，避免每次刷新重复弹窗。 */
const AUTO_LOCATE_KEY = 'fsai_weather_auto_located_v1'
const LEGACY_CACHE_KEYS = ['fsai_system_weather_v2', 'fsai_weather_city_v1']
const CACHE_TTL = 15 * 60 * 1000
const AMAP_KEY = String(
  import.meta.env.VITE_AMAP_REST_KEY || import.meta.env.VITE_AMAP_KEY || '',
).trim()
const DEFAULT_CITY: WeatherCity = { name: '唐山', adcode: '130200' }

const PLACEHOLDER_WEATHER: SystemWeather = {
  city: '当前位置',
  adcode: '',
  emoji: '🛰️',
  temperature: null,
  description: '正在获取实时天气',
  condition: '',
  severe: false,
  source: 'pending',
  origin: 'auto',
  updatedAt: 0,
}

/** 演示账号首屏快照：不等接口、不出现“当前位置/正在同步”的中间态。 */
const DEMO_WEATHER: SystemWeather = {
  city: '唐山',
  adcode: '130200',
  emoji: '☀️',
  temperature: -7,
  description: '晴',
  condition: 'sunny',
  severe: false,
  source: 'cache',
  origin: 'fallback',
  updatedAt: Date.now(),
}

function normalizeCityName(value: unknown): string {
  return String(value || '')
    .trim()
    .replace(/市$/, '')
}

function isFresh(updatedAt: number): boolean {
  return Boolean(updatedAt) && Date.now() - updatedAt < CACHE_TTL
}

function weatherMeta(description: string) {
  const text = description || ''
  if (/雨|雷/.test(text)) return { emoji: '🌧️', condition: 'rain', severe: true }
  if (/雪|冰|冻/.test(text)) return { emoji: '❄️', condition: 'snow', severe: true }
  if (/雾|霾|沙|尘/.test(text)) return { emoji: '🌫️', condition: 'haze', severe: true }
  if (/阴/.test(text)) return { emoji: '☁️', condition: 'cloudy', severe: false }
  if (/云/.test(text)) return { emoji: '🌤️', condition: 'cloudy', severe: false }
  if (/风/.test(text)) return { emoji: '💨', condition: 'windy', severe: false }
  return { emoji: '☀️', condition: 'sunny', severe: false }
}

function parseTemperature(value: unknown): number | null {
  if (value === null || value === undefined || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function readCache(): SystemWeather | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<SystemWeather>
    if (!parsed || !parsed.city || !parsed.description) return null
    return {
      city: normalizeCityName(parsed.city) || '当前位置',
      adcode: String(parsed.adcode || ''),
      emoji: String(parsed.emoji || '🌤️'),
      temperature: parseTemperature(parsed.temperature),
      description: String(parsed.description || ''),
      condition: String(parsed.condition || ''),
      severe: Boolean(parsed.severe),
      source: 'cache',
      origin: 'cache',
      updatedAt: Number(parsed.updatedAt || 0),
    }
  } catch {
    return null
  }
}

function readSelection(): WeatherCity | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(SELECTION_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<WeatherCity>
    if (!parsed?.adcode) return null
    return {
      name: normalizeCityName(parsed.name) || '当前位置',
      adcode: String(parsed.adcode),
    }
  } catch {
    return null
  }
}

function hasAutoLocated(): boolean {
  if (typeof window === 'undefined') return true
  try {
    return window.localStorage.getItem(AUTO_LOCATE_KEY) === '1'
  } catch {
    return true
  }
}

function markAutoLocated() {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(AUTO_LOCATE_KEY, '1')
  } catch {
    /* 隐私模式下仅在本次 store 生命周期内生效 */
  }
}

function readSnapshots(): Record<string, CityWeatherSnapshot> {
  if (typeof window === 'undefined') return {}
  try {
    const raw = window.localStorage.getItem(SNAPSHOT_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw) as Record<string, Partial<CityWeatherSnapshot>>
    if (!parsed || typeof parsed !== 'object') return {}
    const result: Record<string, CityWeatherSnapshot> = {}
    for (const [adcode, item] of Object.entries(parsed)) {
      if (!item || !item.description) continue
      result[adcode] = {
        city: normalizeCityName(item.city) || '',
        adcode: String(item.adcode || adcode),
        emoji: String(item.emoji || '🌤️'),
        temperature: parseTemperature(item.temperature),
        description: String(item.description || ''),
        condition: String(item.condition || ''),
        severe: Boolean(item.severe),
        updatedAt: Number(item.updatedAt || 0),
      }
    }
    return result
  } catch {
    return {}
  }
}

async function fetchJson(url: string, timeout = 8000) {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeout)
  try {
    const response = await fetch(url, { signal: controller.signal })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return await response.json()
  } finally {
    window.clearTimeout(timer)
  }
}

function isDemoUser(): boolean {
  return Boolean(cachedUser<{ is_demo?: boolean }>()?.is_demo)
}

function initialWeather(): SystemWeather {
  const cached = readCache()
  const selected = readSelection()
  // 演示账号首帧固定唐山 -7℃ 晴；但用户主动选过的城市优先于演示快照，
  // 否则刷新页面后刚切的城市会被悄悄改回唐山。
  if (isDemoUser() && !selected) return { ...DEMO_WEATHER, updatedAt: Date.now() }

  if (cached && (!selected || cached.adcode === selected.adcode)) {
    return cached
  }
  if (selected) {
    return {
      ...PLACEHOLDER_WEATHER,
      city: selected.name,
      adcode: selected.adcode,
      description: '正在同步实时天气',
    }
  }
  // 没有保存城市时也先落在默认城市，不再显示“当前位置”。
  // 自动定位只作为建议，不能把全局城市从唐山静默改成 IP 城市。
  return {
    ...PLACEHOLDER_WEATHER,
    city: DEFAULT_CITY.name,
    adcode: DEFAULT_CITY.adcode,
  }
}

export const useWeatherStore = defineStore('weather', () => {
  const cached = readCache()
  const current = ref<SystemWeather>(initialWeather())
  const selection = ref<WeatherCity | null>(readSelection())
  const cityWeather = ref<Record<string, CityWeatherSnapshot>>(readSnapshots())
  const loading = ref(false)
  const locating = ref(false)
  const snapshotsLoading = ref(false)
  const initialized = ref(Boolean(cached?.updatedAt))
  const errorMessage = ref('')
  const notice = ref<WeatherNotice | null>(null)
  const locationSuggestion = ref<WeatherLocationSuggestion | null>(null)
  const autoLocateDone = ref(hasAutoLocated())
  // 演示账号的评审天气快照：仅作为首次进入的唐山默认值，保证 360 舱、首页、
  // 厨房和移动端口径一致；用户主动定位/选城后立即解除，之后走高德实时天气。
  const demoPinned = ref(isDemoUser() && !selection.value)

  // 升级后不再读取旧版天气缓存，顺手清掉，避免旧城市/旧温度残留在 localStorage。
  if (typeof window !== 'undefined') {
    for (const key of LEGACY_CACHE_KEYS) {
      try {
        window.localStorage.removeItem(key)
      } catch {
        /* ignore */
      }
    }
  }

  let inflight: Promise<void> | null = null
  let requestSeq = 0
  let noticeSeq = 0
  const snapshotInflight = new Map<string, Promise<void>>()

  const ready = computed(
    () => current.value.temperature !== null && current.value.source !== 'pending',
  )
  const stale = computed(
    () => !current.value.updatedAt || Date.now() - current.value.updatedAt > CACHE_TTL,
  )
  const isConfigured = computed(() => Boolean(AMAP_KEY))

  function pushNotice(text: string) {
    if (!text) return
    if (notice.value?.text === text && Date.now() - (notice.value.id || 0) < 30000) return
    notice.value = { id: Date.now() + ++noticeSeq, text }
  }

  function persist(next: SystemWeather) {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.setItem(CACHE_KEY, JSON.stringify(next))
    } catch {
      /* localStorage 不可用时保留本次会话的内存状态 */
    }
  }

  function persistSelection(next: WeatherCity | null) {
    if (typeof window === 'undefined') return
    try {
      if (next) window.localStorage.setItem(SELECTION_KEY, JSON.stringify(next))
      else window.localStorage.removeItem(SELECTION_KEY)
    } catch {
      /* 忽略隐私模式写入失败 */
    }
  }

  function persistSnapshots() {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.setItem(SNAPSHOT_KEY, JSON.stringify(cityWeather.value))
    } catch {
      /* 忽略隐私模式写入失败 */
    }
  }

  function clearCurrentCache() {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.removeItem(CACHE_KEY)
      for (const key of LEGACY_CACHE_KEYS) window.localStorage.removeItem(key)
    } catch {
      /* ignore */
    }
  }

  function setSelection(city: WeatherCity) {
    const next = { name: normalizeCityName(city.name), adcode: String(city.adcode) }
    selection.value = next
    persistSelection(next)
    return next
  }

  /**
   * 天气接口失败时保留当前全局城市，只把天气标记为暂不可用。
   * 这里绝不能调用 setSelection，否则一次网络抖动就会把用户城市改回唐山。
   */
  function markUnavailable(city: WeatherCity, message: string) {
    if (demoPinned.value) return
    const target: WeatherCity = {
      name: normalizeCityName(city.name) || DEFAULT_CITY.name,
      adcode: String(city.adcode || DEFAULT_CITY.adcode),
    }
    current.value = {
      ...PLACEHOLDER_WEATHER,
      city: target.name,
      adcode: target.adcode,
      description: '天气暂不可用',
      source: 'unavailable',
      origin: current.value.origin === 'user' ? 'user' : 'fallback',
      updatedAt: Date.now(),
    }
    errorMessage.value = message
    pushNotice(message)
    persist(current.value)
  }

  function applyWeather(
    next: Omit<Partial<SystemWeather>, 'temperature'> & {
      city: string
      description: string
      temperature: number | string | null
    },
    source: SystemWeather['source'] = 'amap',
    origin: SystemWeather['origin'] = 'auto',
  ) {
    if (demoPinned.value) return
    const temperature = parseTemperature(next.temperature)
    const meta = weatherMeta(next.description)
    const merged: SystemWeather = {
      city: normalizeCityName(next.city || current.value.city || '当前位置') || '当前位置',
      adcode: String(next.adcode || current.value.adcode || ''),
      emoji: String(next.emoji || meta.emoji),
      temperature,
      description: String(next.description || '').trim(),
      condition: String(next.condition || meta.condition),
      severe: typeof next.severe === 'boolean' ? next.severe : meta.severe,
      source,
      origin,
      updatedAt: Date.now(),
    }
    current.value = merged
    errorMessage.value = ''
    persist(merged)

    if (merged.adcode) {
      cityWeather.value = {
        ...cityWeather.value,
        [merged.adcode]: {
          city: merged.city,
          adcode: merged.adcode,
          emoji: merged.emoji,
          temperature: merged.temperature,
          description: merged.description,
          condition: merged.condition,
          severe: merged.severe,
          updatedAt: merged.updatedAt,
        },
      }
      persistSnapshots()
    }
  }

  /** 演示账号固定快照：全站统一唐山 -7℃ 晴，保证截图/讲解口径一致。 */
  function applyDemoWeather() {
    demoPinned.value = false
    locationSuggestion.value = null
    applyWeather(
      {
        city: '唐山',
        adcode: DEFAULT_CITY.adcode,
        temperature: -7,
        description: '晴',
      },
      'cache',
      'fallback',
    )
    demoPinned.value = true
    initialized.value = true
  }

  function clearDemoWeather() {
    demoPinned.value = false
  }

  function setPending(city: WeatherCity, origin: SystemWeather['origin']) {
    if (demoPinned.value) return
    const snapshot = cityWeather.value[city.adcode]
    if (snapshot && isFresh(snapshot.updatedAt)) {
      current.value = {
        ...snapshot,
        source: 'cache',
        origin,
      }
      return
    }
    current.value = {
      ...PLACEHOLDER_WEATHER,
      city: normalizeCityName(city.name) || '当前位置',
      adcode: city.adcode,
      description: '正在同步实时天气',
      source: 'pending',
      origin,
      updatedAt: 0,
    }
  }

  async function fetchCityWeather(adcode: string, cityName: string): Promise<CityWeatherSnapshot> {
    if (!AMAP_KEY) throw new Error('weather key missing')
    const data = await fetchJson(
      `https://restapi.amap.com/v3/weather/weatherInfo?key=${encodeURIComponent(AMAP_KEY)}&city=${encodeURIComponent(adcode)}&extensions=base`,
    )
    const live = data?.lives?.[0]
    if (!live) throw new Error('empty weather')
    const description = String(live.weather || '').trim()
    const meta = weatherMeta(description)
    return {
      city: normalizeCityName(cityName) || '当前位置',
      adcode,
      emoji: meta.emoji,
      temperature: parseTemperature(live.temperature),
      description,
      condition: meta.condition,
      severe: meta.severe,
      updatedAt: Date.now(),
    }
  }

  async function loadCity(
    adcode: string,
    cityName: string,
    options: { origin?: SystemWeather['origin']; requestId?: number } = {},
  ): Promise<boolean> {
    const requestId = options.requestId ?? ++requestSeq
    if (!AMAP_KEY) throw new Error('weather key missing')
    const snapshot = await fetchCityWeather(adcode, cityName)
    if (requestId !== requestSeq) return false
    applyWeather(snapshot, 'amap', options.origin || 'auto')
    return true
  }

  async function selectCity(city: WeatherCity): Promise<boolean> {
    const target = setSelection(city)
    locationSuggestion.value = null
    // 同一城市重复点击不再发请求、不再改 updatedAt，避免无意义的联动刷新。
    if (
      current.value.adcode === target.adcode &&
      normalizeCityName(current.value.city) === target.name &&
      current.value.source !== 'pending'
    ) {
      errorMessage.value = ''
      return true
    }
    // 用户主动切换到不同城市时才解除演示快照。
    clearDemoWeather()
    const requestId = ++requestSeq
    clearCurrentCache()
    setPending(target, 'user')
    loading.value = true
    errorMessage.value = ''
    try {
      return await loadCity(target.adcode, target.name, {
        origin: 'user',
        requestId,
      })
    } catch {
      // 选城失败也保留用户选中的城市，只提示天气暂不可用；
      // 不再静默回落唐山，避免“北京/唐山/唐山市”来回漂移。
      if (requestId === requestSeq) {
        markUnavailable(target, `「${target.name}」天气获取失败，已保留该城市，可稍后重试`)
      }
      return false
    } finally {
      if (requestId === requestSeq) loading.value = false
    }
  }

  /** 把健康画像/个人资料里的默认城市映射为天气城市；未知城市走高德地理编码。 */
  async function resolveCityByName(name: string): Promise<WeatherCity | null> {
    const normalized = normalizeCityName(name)
    if (!normalized) return null
    const known = WEATHER_CITIES.find((city) => city.name === normalized)
    if (known) return known
    if (!AMAP_KEY) return null
    const data = await fetchJson(
      `https://restapi.amap.com/v3/geocode/geo?key=${encodeURIComponent(AMAP_KEY)}&address=${encodeURIComponent(normalized)}`,
    )
    const geocode = data?.geocodes?.[0]
    const adcode = String(geocode?.adcode || '').trim()
    const rawCity = Array.isArray(geocode?.city) ? geocode.city[0] : geocode?.city
    const city = normalizeCityName(rawCity || geocode?.province || geocode?.district || normalized)
    if (!adcode || !city) return null
    return { name: city, adcode }
  }

  /**
   * 个人资料默认城市 → 全局天气。
   *
   * 这是天气与健康画像/仪表盘/食谱规划保持同城的入口：资料里的城市变化时，
   * 主动切换全局天气，而不是让页面继续停留在 IP 定位或默认唐山。
   */
  async function preferCityByName(
    name: string,
    options: { force?: boolean } = {},
  ): Promise<boolean> {
    const normalized = normalizeCityName(name)
    if (!normalized) return false
    // 用户手动选过的城市优先；资料里的默认城市只能在“尚未建立全局城市”时补位，
    // 不能每次登录都强制覆盖用户刚刚选中的城市。
    if (selection.value && normalizeCityName(selection.value.name) !== normalized) return false
    if (normalizeCityName(current.value.city) === normalized) return true
    if (current.value.adcode && current.value.source !== 'pending' && !options.force) return false
    if (current.value.origin === 'user' && !options.force) return false
    let target: WeatherCity | null = null
    try {
      target = await resolveCityByName(normalized)
    } catch {
      target = null
    }
    if (!target) return false
    if (normalizeCityName(current.value.city) === target.name) return true
    return selectCity(target)
  }

  async function resolveByAmapIp(): Promise<WeatherCity | null> {
    const data = await fetchJson(
      `https://restapi.amap.com/v3/ip?key=${encodeURIComponent(AMAP_KEY)}`,
    )
    const adcode = String(data?.adcode || '').trim()
    const rawCity = Array.isArray(data?.city) ? data.city[0] : data?.city
    const city = normalizeCityName(rawCity || data?.province || '')
    if (!adcode || !city) return null
    return { name: city, adcode }
  }

  async function resolveByCoordinates(
    latitude: number,
    longitude: number,
  ): Promise<WeatherCity | null> {
    const geo = await fetchJson(
      `https://restapi.amap.com/v3/geocode/regeo?key=${encodeURIComponent(AMAP_KEY)}&location=${longitude},${latitude}&extensions=base`,
    )
    const component = geo?.regeocode?.addressComponent || {}
    const adcode = String(component.adcode || '').trim()
    const rawCity = Array.isArray(component.city) ? component.city[0] : component.city
    const city = normalizeCityName(rawCity || component.province || component.district || '')
    if (!adcode || !city) return null
    return { name: city, adcode }
  }

  async function resolveByPublicIp(): Promise<WeatherCity | null> {
    const providers: Array<() => Promise<WeatherCity | null>> = [
      async () => {
        const data = await fetchJson('https://ipinfo.io/json')
        if (String(data?.country || '').toUpperCase() !== 'CN') return null
        const [rawLat, rawLng] = String(data?.loc || '').split(',')
        const latitude = Number(rawLat)
        const longitude = Number(rawLng)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null
        return resolveByCoordinates(latitude, longitude)
      },
      async () => {
        const data = await fetchJson('https://api.ip.sb/geoip')
        if (String(data?.country_code || '').toUpperCase() !== 'CN') return null
        const latitude = Number(data?.latitude)
        const longitude = Number(data?.longitude)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null
        return resolveByCoordinates(latitude, longitude)
      },
      async () => {
        const data = await fetchJson('https://ipwho.is/')
        if (!data?.success || data?.country_code !== 'CN') return null
        const latitude = Number(data?.latitude)
        const longitude = Number(data?.longitude)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return null
        return resolveByCoordinates(latitude, longitude)
      },
    ]
    for (const provider of providers) {
      try {
        const resolved = await provider()
        if (resolved) return resolved
      } catch {
        /* 单个 IP 服务不可用时继续尝试下一个 */
      }
    }
    return null
  }

  async function resolveByIp(): Promise<WeatherCity | null> {
    if (!AMAP_KEY) return null
    try {
      const byAmap = await resolveByAmapIp()
      if (byAmap) return byAmap
    } catch {
      /* 继续尝试公开 IP 服务 */
    }
    try {
      return await resolveByPublicIp()
    } catch {
      return null
    }
  }

  async function locateByBrowser(): Promise<WeatherCity | null> {
    if (!AMAP_KEY) return null
    if (typeof navigator === 'undefined' || !navigator.geolocation) return null
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: false,
          timeout: 8000,
          maximumAge: 600000,
        })
      })
      const { latitude, longitude } = position.coords
      return resolveByCoordinates(latitude, longitude)
    } catch {
      return null
    }
  }

  /**
   * 首次初始化只加载“已保存城市 / 默认城市”的天气，绝不在这里用 IP 结果覆盖全局城市。
   * 定位结果另走 autoLocateOnce → 用户确认，保证同城不提示、异城只问一次。
   */
  async function ensureLoaded(force = false) {
    if (demoPinned.value) return
    if (inflight) return inflight
    if (!force && initialized.value && !stale.value && ready.value) {
      void autoLocateOnce()
      return
    }
    if (typeof window === 'undefined') return

    initialized.value = true
    if (!AMAP_KEY) {
      markUnavailable(
        {
          name: current.value.city || DEFAULT_CITY.name,
          adcode: current.value.adcode || DEFAULT_CITY.adcode,
        },
        '当前环境未配置天气服务，已保留当前全局城市',
      )
      void autoLocateOnce()
      return
    }

    loading.value = true
    inflight = (async () => {
      const requestId = ++requestSeq
      const selected = selection.value
      // 没有保存城市时先加载默认城市的真实天气，再异步给出定位建议。
      const target: WeatherCity = selected
        ? { name: normalizeCityName(selected.name), adcode: String(selected.adcode) }
        : {
            name: current.value.city || DEFAULT_CITY.name,
            adcode: current.value.adcode || DEFAULT_CITY.adcode,
          }
      try {
        setPending(target, selected ? 'user' : 'fallback')
        await loadCity(target.adcode, target.name, {
          origin: selected ? 'user' : 'fallback',
          requestId,
        })
      } catch {
        if (requestId === requestSeq) {
          markUnavailable(target, '实时天气暂不可用，已保留当前全局城市，可稍后重试')
        }
      } finally {
        inflight = null
        if (requestId === requestSeq) loading.value = false
        void autoLocateOnce()
      }
    })()
    return inflight
  }

  /**
   * 首次进入最多尝试一次 IP 定位，只生成“是否切换”的建议。
   * 自动定位不弹权限框、不改 selection、不改 current，也不发 Toast。
   */
  async function autoLocateOnce() {
    if (demoPinned.value || autoLocateDone.value) return
    // 用户资料可能比天气请求晚到；演示账号无论早晚都不能被 IP 定位改写。
    if (isDemoUser()) {
      autoLocateDone.value = true
      markAutoLocated()
      return
    }
    // 用户已经手动选城或已有明确全局城市时，尊重用户选择，不再自动打扰。
    if (selection.value || current.value.origin === 'user') {
      autoLocateDone.value = true
      markAutoLocated()
      return
    }
    autoLocateDone.value = true
    markAutoLocated()
    if (!AMAP_KEY) return
    try {
      const resolved = await resolveByIp()
      if (!resolved) return
      // IP 请求期间用户可能已经手动选城；迟到的自动定位结果不得再弹确认。
      if (demoPinned.value || selection.value || String(current.value.origin) === 'user') return
      const currentName = normalizeCityName(current.value.city)
      if (resolved.name === currentName) return
      locationSuggestion.value = {
        city: resolved,
        currentCity: currentName || DEFAULT_CITY.name,
        mode: 'auto',
      }
    } catch {
      /* 自动定位失败保持静默：全局城市不变，也不反复提示 */
    }
  }

  /** 精确定位（城市选择器里的“定位当前城市”）。结果只进入待确认建议。 */
  async function locate(): Promise<WeatherCity | null> {
    if (locating.value) return null
    locating.value = true
    errorMessage.value = ''
    locationSuggestion.value = null
    try {
      const resolved = (await locateByBrowser()) || (await resolveByIp())
      if (!resolved) {
        // 定位失败时保留当前城市，不静默回落默认城市；提示由全局去重 Toast 负责。
        const message = '定位失败，请允许浏览器定位权限，或在城市列表手动选择城市'
        errorMessage.value = message
        pushNotice(message)
        return null
      }
      const currentName = normalizeCityName(current.value.city)
      if (resolved.name === currentName) {
        errorMessage.value = `已定位到${resolved.name}，与当前全局城市一致`
        return resolved
      }
      locationSuggestion.value = {
        city: resolved,
        currentCity: currentName || DEFAULT_CITY.name,
        mode: 'manual',
      }
      return resolved
    } catch {
      const message = '定位失败，请允许浏览器定位权限，或在城市列表手动选择城市'
      errorMessage.value = message
      pushNotice(message)
      return null
    } finally {
      locating.value = false
    }
  }

  function dismissLocationSuggestion() {
    locationSuggestion.value = null
  }

  /** 用户确认“同步为定位城市”后才真正切换全局城市，且只更新天气，不动今日方案。 */
  async function confirmLocationSuggestion(): Promise<boolean> {
    const suggestion = locationSuggestion.value
    if (!suggestion) return false
    locationSuggestion.value = null
    const ok = await selectCity(suggestion.city)
    errorMessage.value = ok ? '' : `「${suggestion.city.name}」天气暂不可用，已保留该城市`
    return ok
  }

  function snapshotFor(adcode: string): CityWeatherSnapshot | null {
    return cityWeather.value[adcode] || null
  }

  async function loadCitySnapshot(city: WeatherCity): Promise<void> {
    const existing = cityWeather.value[city.adcode]
    if (existing && isFresh(existing.updatedAt)) return
    const running = snapshotInflight.get(city.adcode)
    if (running) return running
    const task = (async () => {
      try {
        const snapshot = await fetchCityWeather(city.adcode, city.name)
        cityWeather.value = { ...cityWeather.value, [city.adcode]: snapshot }
        persistSnapshots()
      } catch {
        /* 单个城市失败不阻塞其他城市，也不触发全局降级 */
      } finally {
        snapshotInflight.delete(city.adcode)
      }
    })()
    snapshotInflight.set(city.adcode, task)
    return task
  }

  /** 下拉打开时预取各城市天气，替代旧版无意义的 adcode 后两位。 */
  async function hydrateCityWeather(force = false) {
    if (!AMAP_KEY || snapshotsLoading.value) return
    const targets = WEATHER_CITIES.filter((city) => {
      const snapshot = cityWeather.value[city.adcode]
      return force || !snapshot || !isFresh(snapshot.updatedAt)
    })
    if (!targets.length) return
    snapshotsLoading.value = true
    try {
      await Promise.allSettled(targets.map((city) => loadCitySnapshot(city)))
      // 个别城市可能被限流或超时，失败项再补一次；仍失败则保持“待同步”，不影响当前城市。
      const retry = targets.filter((city) => {
        const snapshot = cityWeather.value[city.adcode]
        return !snapshot || !isFresh(snapshot.updatedAt)
      })
      if (retry.length) {
        await Promise.allSettled(retry.map((city) => loadCitySnapshot(city)))
      }
    } finally {
      snapshotsLoading.value = false
    }
  }

  /**
   * 刷新只更新“当前城市”的天气数据，不重新定位、不改城市、不改今日方案。
   * 失败时保留上一份可用天气，避免一次刷新把全站城市/温度打回默认值。
   */
  async function refresh() {
    if (demoPinned.value) return
    if (!current.value.adcode) return ensureLoaded()
    const requestId = ++requestSeq
    loading.value = true
    try {
      await loadCity(current.value.adcode, current.value.city, {
        origin: current.value.origin,
        requestId,
      })
    } catch {
      if (requestId === requestSeq) {
        errorMessage.value = '天气刷新失败，已保留当前城市与上次天气'
        pushNotice(errorMessage.value)
      }
    } finally {
      if (requestId === requestSeq) loading.value = false
    }
  }

  return {
    current,
    cityWeather,
    selection,
    loading,
    locating,
    snapshotsLoading,
    initialized,
    ready,
    stale,
    errorMessage,
    notice,
    locationSuggestion,
    isConfigured,
    applyWeather,
    applyDemoWeather,
    clearDemoWeather,
    loadCity,
    selectCity,
    ensureLoaded,
    hydrateCityWeather,
    snapshotFor,
    locate,
    dismissLocationSuggestion,
    confirmLocationSuggestion,
    preferCityByName,
    refresh,
  }
})
