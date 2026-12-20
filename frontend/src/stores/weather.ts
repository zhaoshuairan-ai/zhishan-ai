import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

/**
 * 全站唯一的天气数据源。
 *
 * 首页、食材管家、健康画像大屏都必须读取这里，而不是各自维护一份演示数据。
 * 首次进入时优先用高德 IP 定位拿到当前城市，再拉取实时天气；用户点击“定位当前城市”
 * 时再用浏览器精确定位。所有页面共享同一份结果，并通过 localStorage 跨路由/刷新复用。
 */
export interface SystemWeather {
  city: string
  adcode: string
  emoji: string
  temperature: number | null
  description: string
  condition: string
  severe: boolean
  source: 'amap' | 'cache' | 'pending' | 'unavailable'
  updatedAt: number
}

const CACHE_KEY = 'fsai_system_weather_v2'
const CACHE_TTL = 15 * 60 * 1000
const AMAP_KEY = String(import.meta.env.VITE_AMAP_KEY || '').trim()
const DEFAULT_CITY = { name: '唐山', adcode: '130200' }

const PLACEHOLDER_WEATHER: SystemWeather = {
  city: '当前位置',
  adcode: '',
  emoji: '🛰️',
  temperature: null,
  description: '正在获取实时天气',
  condition: '',
  severe: false,
  source: 'pending',
  updatedAt: 0,
}

function readCache(): SystemWeather | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<SystemWeather>
    if (!parsed || !parsed.city || !parsed.description) return null
    const temperature = parsed.temperature === null || parsed.temperature === undefined
      ? null
      : Number(parsed.temperature)
    return {
      city: String(parsed.city),
      adcode: String(parsed.adcode || ''),
      emoji: String(parsed.emoji || '🌤️'),
      temperature: Number.isFinite(temperature as number) ? temperature : null,
      description: String(parsed.description || ''),
      condition: String(parsed.condition || ''),
      severe: Boolean(parsed.severe),
      source: 'cache',
      updatedAt: Number(parsed.updatedAt || 0),
    }
  } catch {
    return null
  }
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

export const useWeatherStore = defineStore('weather', () => {
  const cached = readCache()
  const current = ref<SystemWeather>(cached ? { ...cached, source: 'cache' } : { ...PLACEHOLDER_WEATHER })
  const loading = ref(false)
  const locating = ref(false)
  const initialized = ref(false)
  const errorMessage = ref('')

  let inflight: Promise<void> | null = null

  const ready = computed(() => current.value.temperature !== null && current.value.source !== 'pending')
  const stale = computed(() => !current.value.updatedAt || Date.now() - current.value.updatedAt > CACHE_TTL)
  const isConfigured = computed(() => Boolean(AMAP_KEY))

  function persist(next: SystemWeather) {
    if (typeof window === 'undefined') return
    try {
      window.localStorage.setItem(CACHE_KEY, JSON.stringify(next))
    } catch {
      /* localStorage 不可用时保留本次会话的内存状态 */
    }
  }

  function applyWeather(
    next: Omit<Partial<SystemWeather>, 'temperature'> & {
      city: string
      description: string
      temperature: number | string | null
    },
    source: SystemWeather['source'] = 'amap',
  ) {
    const rawTemp = next.temperature
    const temperature = rawTemp === null || rawTemp === '' ? null : Number(rawTemp)
    const meta = weatherMeta(next.description)
    const merged: SystemWeather = {
      city: String(next.city || current.value.city || '当前位置'),
      adcode: String(next.adcode || current.value.adcode || ''),
      emoji: String(next.emoji || meta.emoji),
      temperature: Number.isFinite(temperature as number) ? (temperature as number) : null,
      description: String(next.description || '').trim(),
      condition: String(next.condition || meta.condition),
      severe: typeof next.severe === 'boolean' ? next.severe : meta.severe,
      source,
      updatedAt: Date.now(),
    }
    current.value = merged
    persist(merged)
    errorMessage.value = ''
  }

  async function loadCity(adcode: string, cityName: string) {
    if (!AMAP_KEY) {
      if (!ready.value) errorMessage.value = '当前环境未配置天气服务，稍后将自动重试'
      return
    }
    const data = await fetchJson(
      `https://restapi.amap.com/v3/weather/weatherInfo?key=${encodeURIComponent(AMAP_KEY)}&city=${encodeURIComponent(adcode)}&extensions=base`,
    )
    const live = data?.lives?.[0]
    if (!live) throw new Error('empty weather')
    applyWeather({
      city: cityName,
      adcode,
      temperature: live.temperature,
      description: String(live.weather || ''),
      condition: weatherMeta(String(live.weather || '')).condition,
    })
  }

  async function loadByAmapIp() {
    const data = await fetchJson(
      `https://restapi.amap.com/v3/ip?key=${encodeURIComponent(AMAP_KEY)}`,
    )
    const adcode = String(data?.adcode || '').trim()
    const rawCity = Array.isArray(data?.city) ? data.city[0] : data?.city
    const city = String(rawCity || data?.province || '').trim()
    if (!adcode || !city) return false
    await loadCity(adcode, city)
    return true
  }

  /** 浏览器/公开 IP 拿到的经纬度统一走高德逆地理编码，再查实时天气。 */
  async function loadByCoordinates(latitude: number, longitude: number) {
    const geo = await fetchJson(
      `https://restapi.amap.com/v3/geocode/regeo?key=${encodeURIComponent(AMAP_KEY)}&location=${longitude},${latitude}&extensions=base`,
    )
    const component = geo?.regeocode?.addressComponent || {}
    const adcode = String(component.adcode || '').trim()
    const rawCity = Array.isArray(component.city) ? component.city[0] : component.city
    const city = String(rawCity || component.province || component.district || '').trim()
    if (!adcode || !city) return false
    await loadCity(adcode, city)
    return true
  }

  /**
   * 高德 IP 定位在部分网络/机房出口会返回空 adcode。
   * 这里用多个公开 IP 经纬度源依次兜底，避免只依赖单一服务被限流后直接落到默认城市。
   */
  async function loadByPublicIp() {
    const providers: Array<() => Promise<boolean>> = [
      async () => {
        const data = await fetchJson('https://ipinfo.io/json')
        if (String(data?.country || '').toUpperCase() !== 'CN') return false
        const [rawLat, rawLng] = String(data?.loc || '').split(',')
        const latitude = Number(rawLat)
        const longitude = Number(rawLng)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return false
        return loadByCoordinates(latitude, longitude)
      },
      async () => {
        const data = await fetchJson('https://api.ip.sb/geoip')
        if (String(data?.country_code || '').toUpperCase() !== 'CN') return false
        const latitude = Number(data?.latitude)
        const longitude = Number(data?.longitude)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return false
        return loadByCoordinates(latitude, longitude)
      },
      async () => {
        const data = await fetchJson('https://ipwho.is/')
        if (!data?.success || data?.country_code !== 'CN') return false
        const latitude = Number(data?.latitude)
        const longitude = Number(data?.longitude)
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return false
        return loadByCoordinates(latitude, longitude)
      },
    ]
    for (const provider of providers) {
      try {
        if (await provider()) return true
      } catch {
        /* 单个 IP 服务不可用时继续尝试下一个 */
      }
    }
    return false
  }

  /** 用户没有授予浏览器定位时，先尝试高德 IP，再尝试公开 IP 经纬度，最后用默认真实城市。 */
  async function loadByIp() {
    if (!AMAP_KEY) throw new Error('weather key missing')
    let located = false
    try {
      located = await loadByAmapIp()
    } catch {
      located = false
    }
    if (!located) {
      try {
        located = await loadByPublicIp()
      } catch {
        located = false
      }
    }
    if (!located) {
      // 不配置假温度：仍然调用高德实时天气，只是城市兜底为唐山。
      await loadCity(DEFAULT_CITY.adcode, DEFAULT_CITY.name)
    }
  }

  async function locateByBrowser() {
    if (!AMAP_KEY) return false
    if (typeof navigator === 'undefined' || !navigator.geolocation) return false
    try {
      const position = await new Promise<GeolocationPosition>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: false,
          timeout: 8000,
          maximumAge: 600000,
        })
      })
      const { latitude, longitude } = position.coords
      return loadByCoordinates(latitude, longitude)
    } catch {
      return false
    }
  }

  async function ensureLoaded(force = false) {
    if (inflight) return inflight
    if (!force && initialized.value && !stale.value && ready.value) return
    if (!force && !ready.value && !AMAP_KEY) {
      initialized.value = true
      errorMessage.value = '当前环境未配置天气服务'
      return
    }
    if (typeof window === 'undefined') return
    if (force && /^https?:/.test(window.location.protocol) && !AMAP_KEY) return

    initialized.value = true
    loading.value = true
    inflight = (async () => {
      try {
        await loadByIp()
      } catch {
        if (!ready.value) {
          errorMessage.value = '实时天气暂时不可用，正在使用最近一次定位结果'
          if (!cached) current.value = { ...PLACEHOLDER_WEATHER, description: '实时天气暂不可用', source: 'unavailable' }
        }
      } finally {
        loading.value = false
        inflight = null
      }
    })()
    return inflight
  }

  /** 精确定位（城市选择器里的“定位当前城市”）。定位失败时退回 IP 定位。 */
  async function locate() {
    if (locating.value) return
    locating.value = true
    loading.value = true
    try {
      const ok = await locateByBrowser()
      if (!ok) await loadByIp()
    } catch {
      try {
        await loadByIp()
      } catch {
        errorMessage.value = '定位失败，请检查位置权限或稍后重试'
      }
    } finally {
      locating.value = false
      loading.value = false
    }
  }

  function refresh() {
    return ensureLoaded(true)
  }

  if (cached && cached.updatedAt > 0) {
    initialized.value = true
  }

  return {
    current,
    loading,
    locating,
    initialized,
    ready,
    errorMessage,
    isConfigured,
    applyWeather,
    loadCity,
    ensureLoaded,
    locate,
    refresh,
  }
})
