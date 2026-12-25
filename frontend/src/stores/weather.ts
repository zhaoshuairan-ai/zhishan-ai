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
 * 4. 天气接口失败时统一回落到 DEFAULT_CITY，并只发一条轻提示。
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

/** 下拉里的固定城市；如果定位到列表外城市，组件会自动补一项当前城市。 */
export const WEATHER_CITIES: WeatherCity[] = [
  { name: '北京', adcode: '110000' },
  { name: '上海', adcode: '310000' },
  { name: '广州', adcode: '440100' },
  { name: '成都', adcode: '510100' },
  { name: '唐山', adcode: '130200' },
]

const CACHE_KEY = 'fsai_system_weather_v3'
const SELECTION_KEY = 'fsai_weather_city_v1'
const SNAPSHOT_KEY = 'fsai_weather_city_snapshots_v1'
const LEGACY_CACHE_KEYS = ['fsai_system_weather_v2']
const CACHE_TTL = 15 * 60 * 1000
const AMAP_KEY = String(
  import.meta.env.VITE_AMAP_REST_KEY || import.meta.env.VITE_AMAP_KEY || '',
).trim()
const DEFAULT_CITY: WeatherCity = { name: '北京', adcode: '110000' }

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
  city: '北京',
  adcode: '110000',
  emoji: '☀️',
  temperature: -1,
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

function hasCustomSelection(): boolean {
  const selected = readSelection()
  return Boolean(selected && selected.adcode !== DEFAULT_CITY.adcode)
}

function initialWeather(): SystemWeather {
  // 演示账号首帧就固定为北京 -1℃ 晴，避免先闪一下“上海/正在同步”再被覆盖。
  // 但用户主动定位/选过其他城市后，必须尊重已保存的选择，刷新不能又跳回北京。
  if (isDemoUser() && !hasCustomSelection()) return { ...DEMO_WEATHER, updatedAt: Date.now() }
  const cached = readCache()
  const selected = readSelection()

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
  return { ...PLACEHOLDER_WEATHER }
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
  // 演示账号的评审天气快照：仅作为首次进入的北京默认值，保证 360 舱、首页、
  // 厨房和移动端口径一致；用户主动定位/选城后立即解除，之后走高德实时天气。
  const demoPinned = ref(isDemoUser() && !hasCustomSelection())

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

  /** 演示账号初始快照：只作为首屏默认，用户定位/选城后自动解除。 */
  function applyDemoWeather() {
    // 已经保存了其他城市的主动选择时，不能用演示快照把用户定位结果盖回北京。
    if (hasCustomSelection()) {
      demoPinned.value = false
      return
    }
    demoPinned.value = false
    applyWeather(
      {
        city: '北京',
        adcode: DEFAULT_CITY.adcode,
        temperature: -1,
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

  async function fallbackToDefault(message: string) {
    if (demoPinned.value) return
    const requestId = ++requestSeq
    const fallback = setSelection(DEFAULT_CITY)
    clearCurrentCache()
    setPending(fallback, 'fallback')
    loading.value = true
    errorMessage.value = message
    pushNotice(message)
    try {
      if (AMAP_KEY) {
        await loadCity(fallback.adcode, fallback.name, {
          origin: 'fallback',
          requestId,
        })
      } else {
        throw new Error('weather key missing')
      }
    } catch {
      if (requestId === requestSeq) {
        current.value = {
          ...PLACEHOLDER_WEATHER,
          city: fallback.name,
          adcode: fallback.adcode,
          description: '天气暂不可用',
          source: 'unavailable',
          origin: 'fallback',
          updatedAt: Date.now(),
        }
        persist(current.value)
      }
    } finally {
      if (requestId === requestSeq) loading.value = false
    }
  }

  async function selectCity(city: WeatherCity): Promise<boolean> {
    // 用户主动选城必须解除演示快照，否则请求成功也会被 applyWeather 拦截。
    clearDemoWeather()
    const target = setSelection(city)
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
      if (requestId === requestSeq) {
        await fallbackToDefault(`「${target.name}」天气获取失败，已统一回到${DEFAULT_CITY.name}`)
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
   * 主动切换全局天气，而不是让页面继续停留在 IP 定位或默认北京。
   */
  async function preferCityByName(
    name: string,
    options: { force?: boolean } = {},
  ): Promise<boolean> {
    const normalized = normalizeCityName(name)
    if (!normalized) return false
    // 用户/资料主动切换城市时解除演示快照，回到真实天气。
    demoPinned.value = false
    let target: WeatherCity | null = null
    try {
      target = await resolveCityByName(normalized)
    } catch {
      target = null
    }
    if (!target) return false
    if (normalizeCityName(current.value.city) === target.name) return true
    if (!options.force && current.value.origin === 'user') return false
    // 首次启动（尚未 ensureLoaded）只落 selection，由 store 统一发起唯一一次请求。
    if (!initialized.value || !selection.value) {
      const selected = setSelection(target)
      setPending(selected, 'auto')
      return true
    }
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

  async function ensureLoaded(force = false) {
    if (demoPinned.value) return
    if (inflight) return inflight
    if (!force && initialized.value && !stale.value && ready.value) return
    if (!force && !ready.value && !AMAP_KEY) {
      initialized.value = true
      errorMessage.value = '当前环境未配置天气服务'
      await fallbackToDefault(`天气服务未配置，已统一显示默认城市${DEFAULT_CITY.name}`)
      return
    }
    if (typeof window === 'undefined') return

    initialized.value = true
    loading.value = true
    inflight = (async () => {
      const requestId = ++requestSeq
      try {
        const selected = selection.value
        if (selected) {
          setPending(selected, current.value.origin === 'user' ? 'user' : 'auto')
          await loadCity(selected.adcode, selected.name, {
            origin: current.value.origin === 'user' ? 'user' : 'auto',
            requestId,
          })
          return
        }

        const resolved = await resolveByIp()
        if (requestId !== requestSeq) return
        // 等待 IP 定位期间，个人资料默认城市可能刚写入 selection；
        // 此时必须以资料城市为准，不能让迟到的 IP 结果把唐山覆盖回上海/北京。
        const preferredDuringResolve = selection.value
        if (preferredDuringResolve) {
          setPending(preferredDuringResolve, 'auto')
          await loadCity(preferredDuringResolve.adcode, preferredDuringResolve.name, {
            origin: 'auto',
            requestId,
          })
          return
        }
        if (resolved) {
          const target = setSelection(resolved)
          setPending(target, 'auto')
          await loadCity(target.adcode, target.name, { origin: 'auto', requestId })
          return
        }
        await fallbackToDefault(`定位失败，已统一显示默认城市${DEFAULT_CITY.name}`)
      } catch {
        if (requestId === requestSeq) {
          await fallbackToDefault(`实时天气暂不可用，已统一显示默认城市${DEFAULT_CITY.name}`)
        }
      } finally {
        // 降级会递增 requestSeq，这里必须无条件释放 inflight，否则之后永远返回旧 Promise。
        inflight = null
        if (requestId === requestSeq) loading.value = false
      }
    })()
    return inflight
  }

  /** 精确定位（城市选择器里的“定位当前城市”）。 */
  async function locate() {
    if (locating.value) return
    // 精确定位是用户主动操作，先解除演示快照；否则后面的 setPending/applyWeather 都会被拦截。
    clearDemoWeather()
    locating.value = true
    loading.value = true
    const requestId = ++requestSeq
    try {
      const resolved = (await locateByBrowser()) || (await resolveByIp())
      if (requestId !== requestSeq) return
      if (!resolved) {
        // 定位失败时保留当前城市，不要静默把用户切回北京。
        const message = '定位失败，请允许浏览器定位权限，或在城市列表手动选择唐山等城市'
        errorMessage.value = message
        pushNotice(message)
        return
      }
      const target = setSelection(resolved)
      clearCurrentCache()
      setPending(target, 'auto')
      await loadCity(target.adcode, target.name, { origin: 'auto', requestId })
    } catch {
      if (requestId === requestSeq) {
        const message = '定位失败，请允许浏览器定位权限，或在城市列表手动选择城市'
        errorMessage.value = message
        pushNotice(message)
      }
    } finally {
      if (requestId === requestSeq) loading.value = false
      locating.value = false
    }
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

  function refresh() {
    return ensureLoaded(true)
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
    preferCityByName,
    refresh,
  }
})
