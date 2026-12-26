/**
 * 天气文案统一工具。
 * 顶部天气卡片、AI 专属健康护航、思考过程、运动建议都必须引用同一份天气快照，
 * 不能再让「6℃晴 / -6℃降温 / 8℃阴天」这类互相矛盾的说法同时出现。
 */
export interface WeatherLike {
  city?: string
  temperature?: number | string | null
  description?: string
  condition?: string
  severe?: boolean
}

/** 演示/降级统一口径：任何页面都不能再出现“上海 正在同步实时天气”。 */
export const CANONICAL_DEMO_WEATHER: WeatherLike = {
  city: '唐山',
  temperature: -7,
  description: '晴',
  condition: 'sunny',
  severe: false,
}

function isUsableWeather(weather: WeatherLike): boolean {
  const city = String(weather.city || '').trim()
  const desc = String(weather.description || '').trim()
  const temp = tempValue(weather)
  return Boolean(city) && temp !== null && Boolean(desc) && !/正在|同步|暂不可用|获取|当前位置/.test(`${city}${desc}`)
}

function copyWeather(weather: WeatherLike): WeatherLike {
  return isUsableWeather(weather) ? weather : CANONICAL_DEMO_WEATHER
}

function tempValue(weather: WeatherLike): number | null {
  const value = Number(weather.temperature)
  return Number.isFinite(value) ? value : null
}

function tempText(weather: WeatherLike): string {
  const value = tempValue(weather)
  if (value !== null) return `${weather.temperature}℃`
  return ''
}

function descText(weather: WeatherLike): string {
  return String(weather.description || '').trim()
}

export function weatherCity(weather: WeatherLike): string {
  return String(weather.city || '').trim() || '唐山'
}

export function weatherSentence(weather: WeatherLike): string {
  const safe = copyWeather(weather)
  const desc = descText(safe)
  return `今日${weatherCity(safe)} ${tempText(safe)}${desc ? ` ${desc}` : ''}`.replace(/\s+/g, ' ').trim()
}

export function isColdWeather(weather: WeatherLike): boolean {
  const safe = copyWeather(weather)
  const temp = tempValue(safe)
  const desc = descText(safe)
  const condition = String(safe.condition || '')
  return (
    (temp !== null && temp <= 15) ||
    condition === 'snow' ||
    /雪|降温|寒|冰|冻/.test(desc)
  )
}

export function isHotWeather(weather: WeatherLike): boolean {
  const safe = copyWeather(weather)
  const temp = tempValue(safe)
  const desc = descText(safe)
  return (temp !== null && temp >= 28) || /热|高温|闷热|酷暑/.test(desc)
}

export function isSunnySuitableForOutdoor(weather: WeatherLike): boolean {
  const safe = copyWeather(weather)
  const temp = tempValue(safe)
  const desc = descText(safe)
  const condition = String(safe.condition || '')
  return (
    condition === 'sunny' &&
    temp !== null &&
    temp >= 16 &&
    temp <= 28 &&
    !weather.severe &&
    !/雨|雪|霾|雾|降温|沙|尘|大风|阴/.test(desc)
  )
}

/** AI 专属健康护航文案：与顶部天气卡片使用同一份数据。 */
export function weatherGuardianTip(weather: WeatherLike): string {
  const base = weatherSentence(weather)
  if (isColdWeather(weather)) {
    return `🌡️ 环境感知：${base}，气温偏低，AI 已优先安排热食并减少生冷，请注意保暖。`
  }
  if (isHotWeather(weather)) {
    return `🌡️ 环境感知：${base}，天气炎热，AI 已为您多搭配清爽解腻的菜品，请注意补水。`
  }
  return `🌡️ 环境感知：${base}，AI 已结合天气调整菜品搭配，请注意适时增减衣物。`
}

/** 运动建议：只有晴天且温度适宜时才建议户外慢跑；阴冷 / 雨雪 / 雾霾改为室内。 */
export function weatherExerciseTip(weather: WeatherLike, minutes: number): string {
  const safe = copyWeather(weather)
  const desc = descText(safe)
  const temp = tempValue(safe)
  const condition = String(safe.condition || '')
  const tempPart = temp !== null ? `${weather.temperature}℃` : ''
  const minuteText = `${Math.max(1, Math.round(minutes))} 分钟`

  if (condition === 'rain' || /雨|雷/.test(desc)) {
    return `🏃 当前户外有雨，建议改为室内跳绳/健身操/瑜伽 ${minuteText}`
  }
  if (condition === 'snow' || /雪|冰|冻/.test(desc) || (temp !== null && temp <= 15) || /降温|寒/.test(desc)) {
    return `🏃 当前${desc || '气温偏低'}${tempPart}，建议改为室内跳绳/健身操/瑜伽 ${minuteText}`
  }
  if (condition === 'haze' || /霾|雾|污染|沙尘/.test(desc)) {
    return `🏃 当前空气质量不佳，建议改为室内低强度健身操/瑜伽 ${minuteText}`
  }
  if (isSunnySuitableForOutdoor(safe)) {
    return `🏃 天气适宜，建议去户外慢跑 ${minuteText}`
  }
  return `🏃 当前${desc || '天气一般'}${tempPart}，建议进行室内跳绳/健身操/瑜伽 ${minuteText}`
}

/** 判断一句话是否在描述天气（用于清洗模型编造的天气段落）。 */
function looksLikeWeatherClaim(sentence: string): boolean {
  const text = String(sentence || '').trim()
  if (!text) return false
  if (/正在(?:同步|获取)|实时天气|暂不可用|当前位置/.test(text)) return true
  if (/(?:^|今日|今天|当前|天气|气温).{0,18}?\d+(?:\.\d+)?\s*(?:℃|°C)/.test(text)) return true
  if (/天气(?:晴|阴|雨|雪|多云|炎热|寒冷|降温|变化)|已开启天气联动|天气联动/.test(text)) return true
  if (/(?:今日|今天|当前).{0,12}?(?:晴|阴天|小雨|中雨|大雨|雷阵雨|阵雨|雪|霾|多云|降温)/.test(text)) return true
  return false
}

/** 去掉文本中天气相关的句子，避免旧方案 / 模型旧结论与新天气冲突。 */
export function stripWeatherClaims(text: string | null | undefined): string {
  return String(text || '')
    .split(/(?<=[。！？!?；;\n])/)
    .filter((sentence) => !looksLikeWeatherClaim(sentence))
    .join('')
    .replace(/已开启天气联动[^。；;]*[。；;]?/g, '')
    .replace(/\s{2,}/g, ' ')
    .trim()
}

export function weatherSummaryPrefix(weather: WeatherLike): string {
  const base = weatherSentence(weather)
  if (isColdWeather(weather)) return `${base}，天气偏冷，已优先选择热食并减少生冷。`
  if (isHotWeather(weather)) return `${base}，天气偏热，已为您多搭配清爽解腻菜品。`
  return `${base}，已按当前天气调整菜品搭配。`
}

export function sanitizePlanSummary(summary: string | null | undefined, weather: WeatherLike): string {
  const cleaned = stripWeatherClaims(summary)
  return `${weatherSummaryPrefix(weather)}${cleaned ? ` ${cleaned}` : ''}`.trim()
}

export function weatherTraceStep(weather: WeatherLike): string {
  const base = weatherSentence(weather)
  if (isColdWeather(weather)) {
    return `天气与环境感知：${base}，气温偏低，已优先安排温热菜谱并注意保暖。`
  }
  if (isHotWeather(weather)) {
    return `天气与环境感知：${base}，天气偏热，已搭配清爽解腻菜品并提醒补水。`
  }
  return `天气与环境感知：${base}，已结合当前天气调整菜品搭配。`
}

/** 保留其余思考步骤，只保留一条与当前天气完全一致的「天气与环境感知」。 */
export function sanitizeWeatherTrace(lines: string[] | null | undefined, weather: WeatherLike): string[] {
  const source = (lines || []).map((line) => String(line)).filter((line) => {
    if (!line.trim()) return false
    if (/^天气与环境感知|^天气联动/.test(line)) return false
    return !looksLikeWeatherClaim(line)
  })
  return [weatherTraceStep(weather), ...source]
}
