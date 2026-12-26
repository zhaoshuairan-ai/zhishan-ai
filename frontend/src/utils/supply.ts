/**
 * 企业版门店端共用口径：状态字典、时间展示、导出与复制。
 *
 * 门店端的 KPI、步骤条、状态筛选和列表都从这里取同一套状态名称，
 * 避免出现「待接单 / 待确认」混用或某处漏算 accepted 状态。
 */
import { ElMessage } from 'element-plus'
import type { SupplyRequest, SupplyRequestStatus } from '@/api/types'

export const SUPPLY_STATUS_ORDER: SupplyRequestStatus[] = [
  'pending',
  'accepted',
  'allocating',
  'shipped',
  'received',
]

export const SUPPLY_STATUS_LABELS: Record<SupplyRequestStatus, string> = {
  pending: '待接单',
  accepted: '已接单',
  allocating: '配货中',
  shipped: '已发货',
  received: '已签收',
}

export const SUPPLY_STATUS_TONES: Record<SupplyRequestStatus, string> = {
  pending: 'amber',
  accepted: 'teal',
  allocating: 'indigo',
  shipped: 'blue',
  received: 'green',
}

export type SupplyStatusCounts = Record<SupplyRequestStatus, number>

/** 门店端与指挥台共用“未完成”口径：仅已签收算完成，其余四种进行中状态都算未完成。 */
export function isOpenSupplyStatus(status: SupplyRequestStatus): boolean {
  return status === 'pending' || status === 'accepted' || status === 'allocating' || status === 'shipped'
}

export function isOpenSupplyRequest(item: Pick<SupplyRequest, 'status'>): boolean {
  return isOpenSupplyStatus(item.status)
}

export function emptyStatusCounts(): SupplyStatusCounts {
  return { pending: 0, accepted: 0, allocating: 0, shipped: 0, received: 0 }
}

export function countSupplyStatuses(requests: SupplyRequest[]): SupplyStatusCounts {
  const counts = emptyStatusCounts()
  for (const item of requests) {
    if (item.status in counts) counts[item.status] += 1
  }
  return counts
}

export function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

export function formatSupplyQuantity(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '0'
  return String(Number(Number(value).toFixed(3)))
}

/**
 * 采购单位 + kg 标准量：例如「2条（约0.9kg）」「2kg」。
 * 各端列表统一调用，避免门店看条、供货商看 kg 的口径冲突。
 */
export function supplyQuantityLabel(
  quantity: number | null | undefined,
  unit: string | null | undefined,
  standardQuantity?: number | null,
  standardUnit = 'kg',
): string {
  const purchaseUnit = unit || standardUnit || 'kg'
  const purchase = `${formatSupplyQuantity(quantity)}${purchaseUnit}`
  if (purchaseUnit === (standardUnit || 'kg')) return purchase
  if (!standardQuantity || standardQuantity <= 0) return purchase
  return `${purchase}（约${formatSupplyQuantity(standardQuantity)}${standardUnit || 'kg'}）`
}

/** 只显示 kg 标准量，用于供货商备货/批次溯源表头。 */
export function supplyStandardLabel(
  standardQuantity?: number | null,
  standardUnit = 'kg',
): string {
  if (!standardQuantity || standardQuantity <= 0) return '—'
  return `${formatSupplyQuantity(standardQuantity)}${standardUnit || 'kg'}`
}

/** 门店列表统一使用「MM-DD HH:mm」，跨年时补年份，避免误读旧数据。 */
export function formatSupplyTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const now = new Date()
  const datePart =
    date.getFullYear() === now.getFullYear()
      ? `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
      : `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
  return `${datePart} ${pad2(date.getHours())}:${pad2(date.getMinutes())}`
}

export function formatSupplyDateTimeInput(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19)
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}T${pad2(date.getHours())}:${pad2(date.getMinutes())}:00`
}

export function isPastTime(value?: string | null): boolean {
  if (!value) return false
  const date = new Date(value)
  return !Number.isNaN(date.getTime()) && date.getTime() < Date.now()
}

/** el-date-picker 的本地时间字符串提交前显式转 UTC ISO，避免浏览器与后端时区错位。 */
export function localDateTimeToIso(value: string): string {
  if (!value) return ''
  const localValue = value.length === 16 ? `${value}:00` : value
  const date = new Date(localValue)
  return Number.isNaN(date.getTime()) ? value : date.toISOString()
}

/** 已发货/待签收的预计送达只展示未来时间；历史数据已过点则改成可执行提示。 */
export function shippedEtaLabel(item: SupplyRequest): string {
  if (!item.estimated_arrival_at) return '待供货商填写'
  if (isPastTime(item.estimated_arrival_at)) return '预计已到店 · 请尽快签收'
  return formatSupplyTime(item.estimated_arrival_at)
}

export function logisticsSummary(item: SupplyRequest): string {
  if (!item.carrier && !item.tracking_no) return '待填写物流'
  return [item.carrier, item.tracking_no].filter(Boolean).join(' · ')
}

/**
 * 批次标准口径：生鲜肉禽优先 GB 2707 + GB 2762 + 中国食物成分表；
 * GB 2760 只在调味料/添加剂场景出现，避免挂到生鲜鸡胸肉批次上。
 */
export function supplyStandardLabels(category: string): string[] {
  if (category === 'meat') return ['GB 2707', 'GB 2762', '中国食物成分表']
  if (category === 'condiment') return ['GB 2760', 'GB 7718', '中国食物成分表']
  if (category === 'staple') return ['GB 7718', '中国食物成分表']
  return ['GB 2762', '中国食物成分表']
}

export async function copyText(value: string, success = '已复制到剪贴板'): Promise<boolean> {
  const text = String(value || '').trim()
  if (!text) {
    ElMessage.warning('暂无可复制的内容')
    return false
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      const textarea = document.createElement('textarea')
      textarea.value = text
      textarea.setAttribute('readonly', '')
      textarea.style.position = 'fixed'
      textarea.style.opacity = '0'
      document.body.appendChild(textarea)
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
    ElMessage.success(success)
    return true
  } catch {
    ElMessage.error('复制失败，请手动选择单号复制')
    return false
  }
}

function csvCell(value: unknown): string {
  let text = String(value ?? '')
  // 防止表格软件把门店备注当成公式执行。
  if (/^[=+\-@]/.test(text)) text = `'${text}`
  return `"${text.replace(/"/g, '""')}"`
}

/** 导出带 BOM 的 CSV，Excel 直接打开不乱码。 */
export function downloadCsv(
  filename: string,
  headers: string[],
  rows: Array<Array<string | number | null | undefined>>,
): void {
  const body = [headers, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n')
  const blob = new Blob([`\ufeff${body}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
