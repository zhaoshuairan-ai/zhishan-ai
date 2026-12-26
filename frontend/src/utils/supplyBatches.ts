/**
 * 门店端批次口径：配货签收与本店溯源共用。
 *
 * 一个批次可能拆成多条要货单，因此「单」和「批」必须分开统计：
 * - 配货签收只处理已发货、可签收的批次；
 * - 本店溯源只读展示全部批次档案；
 * - 配货中（allocating）不能写成在途/待签收，只有 shipped 才是可签收。
 */
import type { SupplyKnowledgeRef, SupplyRequest } from '@/api/types'

export type StoreBatchStage = 'allocating' | 'shipped' | 'received'

export interface StoreBatch {
  key: string
  batch_no: string
  trace_code: string
  ingredient_names: string[]
  category: string
  category_label: string
  /** 批次标准量（kg），采购数量见 purchase_quantity/purchase_unit。 */
  quantity: number
  unit: string
  purchase_quantity: number
  purchase_unit: string
  supplier_name: string
  trace_origin: string
  requests: SupplyRequest[]
  pending_requests: SupplyRequest[]
  received_requests: SupplyRequest[]
  request_nos: string[]
  stage: StoreBatchStage
  status_label: string
  status_hint: string
  status_key: 'allocating' | 'shipped' | 'received'
  shipped_at: string | null
  received_at: string | null
  estimated_arrival_at: string | null
  expiry_at: string | null
  days_to_expiry: number | null
  near_expiry: boolean
  expired: boolean
  carrier: string
  tracking_no: string
  logistics_label: string
  knowledge_refs: SupplyKnowledgeRef[]
  receipt_temperature: number | null
  receipt_temperature_status: 'normal' | 'abnormal' | ''
  receipt_temperature_status_label: string
  receipt_diff_quantity: number
  receipt_diff_unit: string
  receipt_note: string
  received_by_request: SupplyRequest[]
}

function earliest(values: Array<string | null | undefined>): string | null {
  const rows = values.filter(Boolean) as string[]
  if (!rows.length) return null
  return rows.sort((a, b) => new Date(a).getTime() - new Date(b).getTime())[0] || null
}

function latest(values: Array<string | null | undefined>): string | null {
  const rows = values.filter(Boolean) as string[]
  if (!rows.length) return null
  return rows.sort((a, b) => new Date(b).getTime() - new Date(a).getTime())[0] || null
}

function mergeRefs(target: SupplyKnowledgeRef[], refs?: SupplyKnowledgeRef[]): void {
  for (const ref of refs || []) {
    if (!target.some((item) => item.slug === ref.slug)) target.push(ref)
  }
}

function stageOf(requests: SupplyRequest[]): StoreBatchStage {
  if (requests.length && requests.every((item) => item.status === 'received')) return 'received'
  if (requests.some((item) => item.status === 'shipped')) return 'shipped'
  return 'allocating'
}

function statusCopy(stage: StoreBatchStage, hasReceived: boolean): { label: string; hint: string } {
  if (stage === 'received') {
    return { label: '已签收', hint: '批次已验收，可在本店溯源查看档案' }
  }
  if (stage === 'shipped') {
    return hasReceived
      ? { label: '部分签收 · 待补签', hint: '同一批次仍有已发货记录待签收' }
      : { label: '已发货 · 待签收', hint: '供货商已发货，等待门店到货验收' }
  }
  return { label: '配货中 · 待供应商发货', hint: '尚未发货，暂无物流单，不能签收' }
}

/**
 * 把当前门店要货记录按批次号聚合。
 * 无批次号的待接单/已接单需求不属于签收/批次台账，会留给要货进度页处理。
 */
export function buildStoreBatches(requests: SupplyRequest[]): StoreBatch[] {
  const map = new Map<string, SupplyRequest[]>()
  for (const item of requests) {
    if (!item.batch_no) continue
    const rows = map.get(item.batch_no) || []
    rows.push(item)
    map.set(item.batch_no, rows)
  }

  const batches: StoreBatch[] = []
  for (const [batchNo, rows] of map.entries()) {
    const stage = stageOf(rows)
    const pending = rows.filter((item) => item.status === 'shipped')
    const receivedRows = rows.filter((item) => item.status === 'received')
    const copy = statusCopy(stage, receivedRows.length > 0)
    const days = rows
      .map((item) => item.days_to_expiry)
      .filter((value): value is number => typeof value === 'number')
    const daysToExpiry = days.length ? Math.min(...days) : null
    const expired = typeof daysToExpiry === 'number' && daysToExpiry < 0
    const nearExpiry = !expired && rows.some((item) => Boolean(item.near_expiry))
    const temperatureRow = receivedRows.find((item) => item.receipt_temperature != null)
    const statusRow = receivedRows.find((item) => item.receipt_temperature_status)
    const refs: SupplyKnowledgeRef[] = []
    for (const item of rows) mergeRefs(refs, item.knowledge_refs)
    const logisticsRow =
      rows.find((item) => item.tracking_no) || rows.find((item) => item.carrier) || rows[0]
    const names = Array.from(new Set(rows.map((item) => item.ingredient_name)))
    const requestNos = rows.map((item) => item.request_no)

    batches.push({
      key: batchNo,
      batch_no: batchNo,
      trace_code: rows.find((item) => item.trace_code)?.trace_code || '',
      ingredient_names: names,
      category: rows[0]?.category || 'other',
      category_label: rows[0]?.category_label || '其他',
      quantity: Number(
        rows
          .reduce(
            (sum, item) =>
              sum +
              Number(
                item.allocated_standard_quantity ||
                  item.standard_quantity ||
                  item.supplier_quantity ||
                  item.quantity ||
                  0,
              ),
            0,
          )
          .toFixed(3),
      ),
      unit: 'kg',
      purchase_quantity: Number(
        rows.reduce((sum, item) => sum + Number(item.supplier_quantity ?? item.quantity ?? 0), 0).toFixed(2),
      ),
      purchase_unit: rows[0]?.unit || 'kg',
      supplier_name: rows.find((item) => item.supplier_name)?.supplier_name || '待绑定供货商',
      trace_origin: rows.find((item) => item.trace_origin)?.trace_origin || '',
      requests: rows,
      pending_requests: pending,
      received_requests: receivedRows,
      request_nos: requestNos,
      stage,
      status_label: copy.label,
      status_hint: copy.hint,
      status_key: stage,
      shipped_at: earliest(rows.map((item) => item.shipped_at)),
      received_at: latest(receivedRows.map((item) => item.received_at)),
      estimated_arrival_at: earliest(rows.map((item) => item.estimated_arrival_at)),
      expiry_at: earliest(rows.map((item) => item.batch_expiry_at || null)),
      days_to_expiry: daysToExpiry,
      near_expiry: nearExpiry,
      expired,
      carrier: logisticsRow?.carrier || '',
      tracking_no: logisticsRow?.tracking_no || '',
      logistics_label: logisticsRow?.logistics_label || '待填写物流',
      knowledge_refs: refs,
      receipt_temperature: temperatureRow?.receipt_temperature ?? null,
      receipt_temperature_status:
        (statusRow?.receipt_temperature_status as 'normal' | 'abnormal' | '') || '',
      receipt_temperature_status_label:
        statusRow?.receipt_temperature_status_label || '未记录温控',
      receipt_diff_quantity: receivedRows.reduce(
        (max, item) => Math.max(max, Number(item.receipt_diff_quantity || 0)),
        0,
      ),
      receipt_diff_unit: receivedRows[0]?.unit || rows[0]?.unit || 'kg',
      receipt_note: receivedRows.find((item) => item.receipt_note)?.receipt_note || '',
      received_by_request: receivedRows,
    })
  }

  return batches.sort((left, right) => {
    if (left.stage !== right.stage) {
      const order: Record<StoreBatchStage, number> = { shipped: 0, allocating: 1, received: 2 }
      return order[left.stage] - order[right.stage]
    }
    if (left.near_expiry !== right.near_expiry) return left.near_expiry ? -1 : 1
    return new Date(right.shipped_at || right.received_at || 0).getTime() -
      new Date(left.shipped_at || left.received_at || 0).getTime()
  })
}

export function isTodaySupplyTime(value?: string | null): boolean {
  if (!value) return false
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return false
  const now = new Date()
  return (
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  )
}

export function batchExpiryLabel(
  batch: { days_to_expiry: number | null; expired?: boolean },
  nearDays = 3,
): string {
  if (batch.days_to_expiry === null || batch.days_to_expiry === undefined) return '效期未登记'
  if (batch.expired || batch.days_to_expiry < 0) return `已过期 ${Math.abs(batch.days_to_expiry)} 天`
  if (batch.days_to_expiry === 0) return '今日到期'
  if (batch.days_to_expiry <= nearDays) return `临期 ${batch.days_to_expiry} 天`
  return `${batch.days_to_expiry} 天后到期`
}

export function batchNamesLabel(batch: Pick<StoreBatch, 'ingredient_names'>): string {
  if (!batch.ingredient_names.length) return '未登记食材'
  return batch.ingredient_names.length > 2
    ? `${batch.ingredient_names.slice(0, 2).join('、')} 等 ${batch.ingredient_names.length} 种`
    : batch.ingredient_names.join('、')
}
