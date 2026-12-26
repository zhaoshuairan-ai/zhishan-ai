/**
 * 管理后台统一时间展示。
 *
 * 后端统一存 UTC，接口以 ISO（通常带 Z）返回；浏览器本地时区不一定是
 * Asia/Shanghai，因此不能直接截取字符串，否则会出现 05:xx 与 15:xx 混用。
 */
const SHANGHAI_FORMATTER = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

function normalizeIso(value: string): string {
  // 兼容后端部分接口产生的 "+00:00Z" 组合后缀；直接 new Date 会得到 Invalid Date。
  const text = value.trim().replace(' ', 'T').replace(/([+-]\d{2}:?\d{2})Z$/i, '$1')
  if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(text)) return text
  return `${text}Z`
}

export function formatShanghaiDateTime(
  value: string | null | undefined,
  options: { seconds?: boolean; fallback?: string } = {},
): string {
  if (!value) return options.fallback ?? '—'
  const text = String(value).trim()
  if (!text) return options.fallback ?? '—'
  const date = new Date(normalizeIso(text))
  if (Number.isNaN(date.getTime())) {
    return text.replace('T', ' ').slice(0, options.seconds === false ? 16 : 19)
  }

  const parts = SHANGHAI_FORMATTER.formatToParts(date)
  const read = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((part) => part.type === type)?.value || ''
  const clock = `${read('hour')}:${read('minute')}${
    options.seconds === false ? '' : `:${read('second')}`
  }`
  return `${read('year')}-${read('month')}-${read('day')} ${clock}`
}

export function formatShanghaiDate(value: string | null | undefined): string {
  const text = formatShanghaiDateTime(value)
  return text === '—' ? text : text.slice(0, 10)
}
