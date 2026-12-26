<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type {
  SupplyDashboard,
  SupplyKnowledgeRef,
  SupplyRequest,
  SupplyRequestStatus,
} from '@/api/types'
import { supplyUnitProfile, type SupplyIngredientCategory } from '@/data/supplyIngredients'
import { formatDate } from '@/utils/format'
import {
  copyText,
  downloadCsv,
  formatSupplyTime,
  pad2,
  shippedEtaLabel,
  supplyQuantityLabel,
  supplyStandardLabels,
  SUPPLY_STATUS_LABELS,
} from '@/utils/supply'
import { batchExpiryLabel } from '@/utils/supplyBatches'
import { supplyApi } from '@/api'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import SupplyLogisticsDialog from './SupplyLogisticsDialog.vue'
import SupplyTraceDrawer from './SupplyTraceDrawer.vue'

const portal = useSupplyPortalStore()

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  focusBatch?: string
  focusStatus?: string
  embedded?: boolean
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [payload: { view: 'trace' | 'receipt'; batchNo?: string; batchStatus?: string }]
}>()

interface BatchStore {
  id: number
  name: string
  status: SupplyRequestStatus | 'inventory'
  status_label: string
  request_no: string
  received_at: string | null
}

interface TraceBatch {
  key: string
  batch_no: string
  ingredient_name: string
  category: string
  category_label: string
  supplier_name: string
  trace_origin: string
  trace_code: string
  produced_at: string | null
  expiry_at: string | null
  days_to_expiry: number | null
  near_expiry: boolean
  stores: BatchStore[]
  /** 批次标准量（kg），用于跨单位汇总。 */
  quantity: number
  unit: string
  purchase_quantity: number
  purchase_unit: string
  status: SupplyRequestStatus | 'inventory'
  status_label: string
  knowledge_refs: SupplyKnowledgeRef[]
  logistics: SupplyRequest[]
}

const STATUS_RANK: Record<SupplyRequestStatus | 'inventory', number> = {
  pending: 0,
  accepted: 1,
  allocating: 2,
  shipped: 3,
  received: 4,
  inventory: 5,
}

interface StandardMeta {
  label: string
  ref: SupplyKnowledgeRef
}

const STANDARD_LIBRARY: Record<string, StandardMeta> = {
  gb2707: {
    label: 'GB 2707',
    ref: {
      entry_id: null,
      id: null,
      slug: 'gb2707',
      title: 'GB 2707 食品安全国家标准 鲜（冻）畜、禽产品',
      summary: '规定鲜、冻畜禽产品的感官、理化、污染物与微生物等要求，是生鲜鸡胸肉等肉禽批次优先引用的产品标准。',
      source_name: '国家卫生健康委员会',
      source_url: null,
      reason: '生鲜肉禽批次产品标准',
    },
  },
  gb2762: {
    label: 'GB 2762',
    ref: {
      entry_id: null,
      id: null,
      slug: 'gb2762',
      title: 'GB 2762 食品安全国家标准 食品中污染物限量',
      summary: '规定食品中铅、镉、汞、砷等污染物限量，用于核对食材与产地批次的重金属风险边界。',
      source_name: '国家卫生健康委员会',
      source_url: null,
      reason: '批次污染物限量引用',
    },
  },
  gb2760: {
    label: 'GB 2760',
    ref: {
      entry_id: null,
      id: null,
      slug: 'gb2760',
      title: 'GB 2760 食品安全国家标准 食品添加剂使用标准',
      summary: '规定食品添加剂的允许使用品种、使用范围和最大使用量；主要用于调味料、加工食品等添加剂场景。',
      source_name: '国家卫生健康委员会',
      source_url: null,
      reason: '添加剂场景标准引用',
    },
  },
  gb7718: {
    label: 'GB 7718',
    ref: {
      entry_id: null,
      id: null,
      slug: 'gb7718',
      title: 'GB 7718 食品安全国家标准 预包装食品标签通则',
      summary: '规定预包装食品标签的标示要求，用于核对调味料、主粮等预包装食材的标签信息。',
      source_name: '国家卫生健康委员会',
      source_url: null,
      reason: '预包装食材标签引用',
    },
  },
  chinaFoodComposition: {
    label: '中国食物成分表',
    ref: {
      entry_id: null,
      id: null,
      slug: 'china-food-composition',
      title: '中国食物成分表',
      summary: '提供食材能量、蛋白质、脂肪、碳水化合物及矿物质等基础营养数据，用于营养解释与配餐参考。',
      source_name: '中国疾病预防控制中心营养与健康所',
      source_url: null,
      reason: '批次营养与食材属性引用',
    },
  },
}

function standardsFor(category: string): StandardMeta[] {
  // 生鲜鸡胸肉等肉禽批次优先产品标准 + 污染物限量 + 食物成分表；GB 2760 不主动挂到生鲜肉上。
  if (category === 'meat') {
    return [
      STANDARD_LIBRARY.gb2707,
      STANDARD_LIBRARY.gb2762,
      STANDARD_LIBRARY.chinaFoodComposition,
    ]
  }
  if (category === 'condiment') {
    return [
      STANDARD_LIBRARY.gb2760,
      STANDARD_LIBRARY.gb7718,
      STANDARD_LIBRARY.chinaFoodComposition,
    ]
  }
  if (category === 'staple') {
    return [STANDARD_LIBRARY.gb7718, STANDARD_LIBRARY.chinaFoodComposition]
  }
  return [STANDARD_LIBRARY.gb2762, STANDARD_LIBRARY.chinaFoodComposition]
}

type BatchStatusFilter = 'all' | 'allocating' | 'shipped' | 'received' | 'near' | 'expired'

const batchQuery = ref('')
const batchFilter = ref<BatchStatusFilter>('all')
const ingredientFilter = ref('all')
const storeFilter = ref<'all' | number>('all')
const traceOpen = ref(false)
const traceMode = ref<'trace' | 'knowledge'>('trace')
const traceTitle = ref('')
const traceSubtitle = ref('')
const traceRefs = ref<SupplyKnowledgeRef[]>([])
const traceBatchNo = ref('')
const traceBatchExpiry = ref<string | null>(null)
const traceOrigin = ref('')
const traceCode = ref('')
const traceSupplier = ref('')
const traceStores = ref('')
const traceStatus = ref('')
const traceStandards = ref<string[]>([])

const consultOpen = ref(false)
const consultBatch = ref<TraceBatch | null>(null)
const logisticsOpen = ref(false)
const logisticsItem = ref<SupplyRequest | null>(null)

const requests = computed(() => props.dashboard?.requests || [])
const inventory = computed(() => props.dashboard?.inventory || [])
const nearExpiryDays = computed(() => props.dashboard?.meta?.near_expiry_days ?? 3)
const isStoreScope = computed(() => props.dashboard?.scope?.role === 'store')
const scopeStoreName = computed(() => props.dashboard?.scope?.store_name || '当前门店')
const scopeStoreNames = computed(() => props.dashboard?.scope?.bound_store_names || [])

function isNear(days?: number | null, explicit?: boolean): boolean {
  // 已过期（days < 0）单独统计，不能混进「临期」。
  if (typeof days === 'number' && days < 0) return false
  return Boolean(explicit) || (typeof days === 'number' && days <= nearExpiryDays.value)
}

function isExpired(batch: TraceBatch): boolean {
  return typeof batch.days_to_expiry === 'number' && batch.days_to_expiry < 0
}

function earliest(left?: string | null, right?: string | null): string | null {
  const values = [left, right].filter(Boolean) as string[]
  if (!values.length) return null
  return values.sort((a, b) => new Date(a).getTime() - new Date(b).getTime())[0] || null
}

function mergeRefs(target: SupplyKnowledgeRef[], refs?: SupplyKnowledgeRef[]): void {
  for (const ref of refs || []) {
    if (!target.some((item) => item.slug === ref.slug)) target.push(ref)
  }
}

function statusFor(batch: TraceBatch): SupplyRequestStatus | 'inventory' {
  const statuses = batch.stores.map((store) => store.status).filter((status) => status !== 'inventory')
  if (!statuses.length) return 'inventory'
  if (statuses.every((status) => status === 'received')) return 'received'
  if (statuses.some((status) => status === 'received')) return 'shipped'
  return statuses.sort((a, b) => STATUS_RANK[a] - STATUS_RANK[b])[statuses.length - 1] as SupplyRequestStatus
}

function batchStatusLabel(batch: TraceBatch): string {
  const statuses = batch.stores.map((store) => store.status).filter((status) => status !== 'inventory')
  if (!statuses.length) return '在库待发'
  if (statuses.every((status) => status === 'received')) return '已签收'
  if (statuses.some((status) => status === 'received')) return '部分签收 · 待补签'
  const status = statusFor(batch)
  if (status === 'allocating') return '配货中 · 尚未发货'
  if (status === 'shipped') return '已发货 · 待门店签收'
  return SUPPLY_STATUS_LABELS[status as SupplyRequestStatus] || '待配货'
}

function batchQuantityLabel(batch: TraceBatch): string {
  const units = new Set(batch.logistics.map((item) => item.unit))
  if (units.size <= 1 && batch.purchase_unit) {
    return supplyQuantityLabel(
      batch.purchase_quantity,
      batch.purchase_unit,
      batch.quantity,
      'kg',
    )
  }
  return `${batch.quantity}kg（标准量）`
}

function receiptTemperature(batch: TraceBatch): string {
  const row = batch.logistics.find((item) => item.receipt_temperature != null)
  return row?.receipt_temperature == null ? '温度未记录' : `${row.receipt_temperature}℃`
}

function receiptDifference(batch: TraceBatch): string {
  const row = batch.logistics.find((item) => Number(item.receipt_diff_quantity || 0) > 0)
  return row ? `差异 ${row.receipt_diff_quantity}${row.unit}` : '差异无'
}

function receiptNote(batch: TraceBatch): string {
  return batch.logistics.find((item) => item.receipt_note)?.receipt_note || ''
}

function standardLabelsFor(category: string): string[] {
  return supplyStandardLabels(category)
}

function knowledgeRefsFor(batch: TraceBatch): SupplyKnowledgeRef[] {
  const refs: SupplyKnowledgeRef[] = []
  mergeRefs(
    refs,
    standardsFor(batch.category).map((item) => item.ref),
  )
  mergeRefs(refs, batch.knowledge_refs)
  return refs
}

function logisticsFor(batch: TraceBatch): SupplyRequest | null {
  return batch.logistics.find((item) => item.tracking_no) || batch.logistics[0] || null
}

function openLogistics(item: SupplyRequest) {
  logisticsItem.value = item
  logisticsOpen.value = true
}

function copyTracking(item: SupplyRequest) {
  void copyText(item.tracking_no, '物流单号已复制')
}

const totalRequests = computed(() => requests.value.length)
const pendingRequestCount = computed(
  () => requests.value.filter((item) => item.status === 'pending').length,
)
const allocatingBatchCount = computed(
  () => batches.value.filter((batch) => statusFor(batch) === 'allocating').length,
)
const shippedBatchCount = computed(
  () => batches.value.filter((batch) => statusFor(batch) === 'shipped').length,
)

const batches = computed<TraceBatch[]>(() => {
  const map = new Map<string, TraceBatch>()

  for (const item of requests.value) {
    if (!item.batch_no) continue
    let batch = map.get(item.batch_no)
    if (!batch) {
      batch = {
        key: item.batch_no,
        batch_no: item.batch_no,
        ingredient_name: item.ingredient_name,
        category: item.category,
        category_label: item.category_label,
        supplier_name: item.supplier_name,
        trace_origin: item.trace_origin,
        trace_code: item.trace_code,
        produced_at: item.shipped_at || item.created_at,
        expiry_at: item.batch_expiry_at || null,
        days_to_expiry: item.days_to_expiry ?? null,
        near_expiry: isNear(item.days_to_expiry, item.near_expiry),
        stores: [],
        quantity: 0,
        unit: 'kg',
        purchase_quantity: 0,
        purchase_unit: item.unit,
        status: item.status,
        status_label: item.status_label,
        knowledge_refs: [],
        logistics: [],
      }
      map.set(item.batch_no, batch)
    }
    batch.logistics.push(item)
    batch.stores.push({
      id: item.store_id,
      name: item.store_name,
      status: item.status,
      status_label: item.status_label,
      request_no: item.request_no,
      received_at: item.received_at,
    })
    batch.quantity += Number(
      item.allocated_standard_quantity || item.standard_quantity || item.supplier_quantity || item.quantity,
    )
    batch.purchase_quantity += Number(item.supplier_quantity ?? item.quantity)
    batch.expiry_at = earliest(batch.expiry_at, item.batch_expiry_at || null)
    batch.days_to_expiry =
      batch.days_to_expiry === null ? item.days_to_expiry ?? null : Math.min(batch.days_to_expiry, item.days_to_expiry ?? batch.days_to_expiry)
    batch.near_expiry = batch.near_expiry || isNear(item.days_to_expiry, item.near_expiry)
    batch.produced_at = earliest(batch.produced_at, item.shipped_at || item.created_at)
    batch.status = statusFor(batch)
    batch.status_label = batchStatusLabel(batch)
    mergeRefs(batch.knowledge_refs, item.knowledge_refs)
  }

  // 超市端只能看到本店已下单/在途/已签收的批次，不展示供货商在库待发库存。
  for (const row of isStoreScope.value ? [] : inventory.value) {
    if (!row.batch_no) continue
    let batch = map.get(row.batch_no)
    if (!batch) {
      batch = {
        key: row.batch_no,
        batch_no: row.batch_no,
        ingredient_name: row.ingredient_name,
        category: row.category,
        category_label: row.category_label,
        supplier_name: row.supplier_name,
        trace_origin: row.trace_origin,
        trace_code: row.trace_code,
        produced_at: row.updated_at || row.created_at,
        expiry_at: row.expiry_at || null,
        days_to_expiry: row.days_to_expiry ?? null,
        near_expiry: isNear(row.days_to_expiry, row.freshness_status === 'near_expiry' || row.freshness_status === 'expired'),
        stores: [],
        quantity: Number(
          (
            row.available_quantity *
            (supplyUnitProfile(row.ingredient_name, row.category as SupplyIngredientCategory).unit_factors[
              row.unit
            ] ??
              (row.unit === 'kg' ? 1 : 0))
          ).toFixed(3),
        ),
        unit: 'kg',
        purchase_quantity: row.available_quantity,
        purchase_unit: row.unit,
        status: 'inventory',
        status_label: '在库待发',
        knowledge_refs: [],
        logistics: [],
      }
      map.set(row.batch_no, batch)
    }
    if (!batch.stores.some((store) => store.id === row.store_id)) {
      batch.stores.push({
        id: row.store_id,
        name: row.store_name,
        status: 'inventory',
        status_label: '在库待发',
        request_no: '—',
        received_at: null,
      })
    }
    batch.expiry_at = earliest(batch.expiry_at, row.expiry_at || null)
    batch.days_to_expiry =
      batch.days_to_expiry === null ? row.days_to_expiry ?? null : Math.min(batch.days_to_expiry, row.days_to_expiry ?? batch.days_to_expiry)
    batch.near_expiry =
      batch.near_expiry ||
      isNear(row.days_to_expiry, row.freshness_status === 'near_expiry' || row.freshness_status === 'expired')
    batch.produced_at = earliest(batch.produced_at, row.updated_at || row.created_at)
    mergeRefs(batch.knowledge_refs, row.knowledge_refs)
  }

  return Array.from(map.values())
    .map((batch) => {
      batch.status = statusFor(batch)
      batch.status_label = batchStatusLabel(batch)
      return batch
    })
    .sort((left, right) => {
      const leftExpired = isExpired(left) ? 1 : 0
      const rightExpired = isExpired(right) ? 1 : 0
      if (leftExpired !== rightExpired) return rightExpired - leftExpired
      if (left.near_expiry !== right.near_expiry) return left.near_expiry ? -1 : 1
      return new Date(right.produced_at || 0).getTime() - new Date(left.produced_at || 0).getTime()
    })
})

const ingredientOptions = computed(() =>
  Array.from(new Set(batches.value.map((batch) => batch.ingredient_name))).sort((a, b) => a.localeCompare(b, 'zh-CN')),
)

const storeOptions = computed(() => {
  const map = new Map<number, string>()
  for (const batch of batches.value) {
    for (const store of batch.stores) map.set(store.id, store.name)
  }
  return Array.from(map.entries()).map(([id, name]) => ({ id, name }))
})

const filteredBatches = computed(() => {
  const keyword = batchQuery.value.trim().toLowerCase()
  return batches.value.filter((batch) => {
    if (keyword) {
      const haystack = [batch.batch_no, batch.trace_code, batch.ingredient_name, batch.supplier_name]
        .join(' ')
        .toLowerCase()
      if (!haystack.includes(keyword)) return false
    }
    if (ingredientFilter.value !== 'all' && batch.ingredient_name !== ingredientFilter.value) return false
    if (storeFilter.value !== 'all' && !batch.stores.some((store) => store.id === storeFilter.value)) return false
    if (batchFilter.value === 'near') {
      if (isExpired(batch) || !batch.near_expiry) return false
    } else if (batchFilter.value === 'expired') {
      if (!isExpired(batch)) return false
    } else if (batchFilter.value !== 'all') {
      const status = statusFor(batch)
      if (batchFilter.value === 'received') {
        if (status !== 'received') return false
      } else if (status !== batchFilter.value) {
        return false
      }
    }
    return true
  })
})

const nearCount = computed(
  () => batches.value.filter((batch) => !isExpired(batch) && batch.near_expiry).length,
)
const expiredCount = computed(() => batches.value.filter((batch) => isExpired(batch)).length)
const receivedBatchCount = computed(
  () => batches.value.filter((batch) => statusFor(batch) === 'received').length,
)
const coveredStoreCount = computed(() => storeOptions.value.length)
const batchFilters = computed<
  Array<{ key: BatchStatusFilter; label: string; count: number; hint: string }>
>(() => [
  {
    key: 'all',
    label: '全部批次',
    count: batches.value.length,
    hint: isStoreScope.value ? '本店全部已生成批次' : '本网络在库历史、配货中、在途与已签收批次',
  },
  {
    key: 'allocating',
    label: '配货中',
    count: allocatingBatchCount.value,
    hint: '已锁定批次、尚未发货，不计入在途或待签收',
  },
  {
    key: 'shipped',
    label: '已发货待签收',
    count: shippedBatchCount.value,
    hint: '供货商已发货，等待门店到货验收',
  },
  {
    key: 'received',
    label: '已签收',
    count: receivedBatchCount.value,
    hint: isStoreScope.value ? '本店已完成验收的批次' : '绑定门店已完成验收的批次',
  },
  { key: 'near', label: '临期', count: nearCount.value, hint: '库存临期标记口径；3 天内到期与无可用库存拆分开，详见顶部说明' },
  { key: 'expired', label: '过期', count: expiredCount.value, hint: '已超过到期日的批次' },
])

function exportBatches() {
  if (!filteredBatches.value.length) return
  const now = new Date()
  const stamp = `${now.getFullYear()}${pad2(now.getMonth() + 1)}${pad2(now.getDate())}`
  downloadCsv(
    `${isStoreScope.value ? '本店' : '供货网络'}批次溯源_${stamp}.csv`,
    ['批次号', '追溯码', '食材', '分类', '供货商', '产地/仓储', '生产/入仓', '到期日', '临期/过期', '签收状态', '物流公司', '运单号', '发货时间', '预计到货'],
    filteredBatches.value.map((batch) => {
      const logistics = logisticsFor(batch)
      return [
        batch.batch_no,
        batch.trace_code,
        batch.ingredient_name,
        batch.category_label,
        batch.supplier_name,
        batch.trace_origin,
        productionLabel(batch),
        formatSupplyTime(batch.expiry_at),
        expiryLabel(batch),
        batchStatusLabel(batch),
        logistics?.carrier || '',
        logistics?.tracking_no || '',
        logistics?.shipped_at ? formatSupplyTime(logistics.shipped_at) : '',
        logistics ? shippedEtaLabel(logistics) : '',
      ]
    }),
  )
}

const hasFilter = computed(
  () =>
    Boolean(batchQuery.value.trim()) ||
    batchFilter.value !== 'all' ||
    ingredientFilter.value !== 'all' ||
    storeFilter.value !== 'all',
)

function clearFilters() {
  batchQuery.value = ''
  batchFilter.value = 'all'
  ingredientFilter.value = 'all'
  storeFilter.value = 'all'
}

function focusBatchRow(batchNo: string) {
  if (!batchNo) return
  nextTick(() => {
    window.setTimeout(() => {
      const target = Array.from(document.querySelectorAll('.batch-card')).find(
        (card) => card.querySelector('.batch-identity strong')?.textContent?.trim() === batchNo,
      )
      target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 120)
  })
}

watch(
  () => [props.focusBatch, props.focusStatus],
  ([batchNo, status]) => {
    if (status && ['allocating', 'shipped', 'received', 'near', 'expired'].includes(status)) {
      batchFilter.value = status as BatchStatusFilter
    } else if (!batchNo) {
      // 从左侧菜单重新进入溯源时清除上一次定位筛选，避免台账被旧条件锁住。
      batchFilter.value = 'all'
    }
    if (batchNo) {
      batchQuery.value = batchNo
      focusBatchRow(batchNo)
    } else {
      batchQuery.value = ''
    }
  },
  { immediate: true },
)

function goReceiptWorkspace() {
  emit('navigate', { view: 'receipt' })
}

function statusTone(status: SupplyRequestStatus | 'inventory'): string {
  return status === 'inventory' ? 'tone-inventory' : `tone-${status}`
}

function expiryLabel(batch: TraceBatch): string {
  return batchExpiryLabel(batch, nearExpiryDays.value)
}

function productionLabel(batch: TraceBatch): string {
  if (!batch.produced_at) return '未登记'
  return formatDate(batch.produced_at)
}

function storeNames(batch: TraceBatch): string {
  return batch.stores.map((store) => store.name).join('、') || '待分配门店'
}

function receivedCount(batch: TraceBatch): number {
  return batch.stores.filter((store) => store.status === 'received').length
}

/** 批次卡不把“未签收”写成 0/1 家；只有全部签收才显示 1/1 家已签收。 */
function receiptStatusLabel(batch: TraceBatch): string {
  const received = receivedCount(batch)
  const total = batch.stores.length
  const status = statusFor(batch)
  if (status === 'received' && total > 0 && received >= total) {
    return `已签收 · ${received}/${total} 家`
  }
  if (status === 'shipped' && received > 0) {
    return `部分签收 · ${received}/${total} 家，待其余门店`
  }
  if (status === 'allocating') return '配货中 · 尚未发货，未签收'
  return isStoreScope.value ? '本店未签收 · 待签收' : '待门店签收'
}

function goReceiptBatch(batch: TraceBatch) {
  emit('navigate', { view: 'receipt', batchNo: batch.batch_no })
}

function auditBatchView(batch: TraceBatch) {
  void supplyApi
    .recordView(
      { object_type: 'batch', object_no: batch.batch_no },
      {
        role: portal.role,
        store_id: portal.role === 'store' && portal.storeId !== 'all' ? portal.storeId : undefined,
        supplier_id: portal.role === 'supplier' ? portal.supplierId : undefined,
      },
    )
    .catch(() => {
      /* 查看审计失败不打断溯源 */
    })
}

function openTrace(batch: TraceBatch) {
  auditBatchView(batch)
  traceMode.value = 'trace'
  traceTitle.value = `${batch.ingredient_name} · 批次溯源链`
  traceSubtitle.value = `${batch.batch_no} · ${storeNames(batch)} · ${batchStatusLabel(batch)}`
  traceRefs.value = knowledgeRefsFor(batch)
  traceBatchNo.value = batch.batch_no
  traceBatchExpiry.value = batch.expiry_at
  traceOrigin.value = batch.trace_origin
  traceCode.value = batch.trace_code
  traceSupplier.value = batch.supplier_name
  traceStores.value = storeNames(batch)
  traceStatus.value = batchStatusLabel(batch)
  traceStandards.value = standardLabelsFor(batch.category)
  traceOpen.value = true
}

function openKnowledge(batch: TraceBatch) {
  auditBatchView(batch)
  traceMode.value = 'knowledge'
  traceTitle.value = `${batch.ingredient_name} · 知识库引用`
  traceSubtitle.value = `批次 ${batch.batch_no} · 标准与食安依据`
  traceRefs.value = knowledgeRefsFor(batch)
  traceBatchNo.value = batch.batch_no
  traceBatchExpiry.value = batch.expiry_at
  traceOrigin.value = batch.trace_origin
  traceCode.value = batch.trace_code
  traceSupplier.value = batch.supplier_name
  traceStores.value = storeNames(batch)
  traceStatus.value = batchStatusLabel(batch)
  traceStandards.value = standardLabelsFor(batch.category)
  traceOpen.value = true
}

function askAi(batch: TraceBatch) {
  consultBatch.value = batch
  consultOpen.value = true
}

function handleDrawerAsk(payload: { batchNo: string }) {
  const batch = batches.value.find((item) => item.batch_no === payload.batchNo)
  if (batch) askAi(batch)
}

const consultAnswer = computed(() => {
  const batch = consultBatch.value
  if (!batch) return ''
  const nearText = batch.near_expiry
    ? `该批次属于临期优先批次，当前${expiryLabel(batch)}，配货时应按先进先出优先发往门店，并在签收时复核效期。`
    : `该批次效期正常，仍建议按批次先进先出，并在签收时复核包装、温度与效期。`
  const received = receivedCount(batch)
  return [
    `批次 ${batch.batch_no} 的食材是「${batch.ingredient_name}」，来自${batch.supplier_name || '供货商'}，产地/仓储为${batch.trace_origin || '待补充'}。`,
    nearText,
    `本批次关联 ${batch.stores.length} 家门店，已签收 ${received} 家；签收记录可在本页批次卡片与门店要货列表中交叉核对。`,
    `食安标准请优先引用 ${standardLabelsFor(batch.category).join('、')}；批次、追溯码和知识引用只能作为追溯线索，微生物、农残等结论仍以实验室检测报告为准。`,
  ].join('')
})

function consultContext(batch: TraceBatch | null): string {
  if (!batch) return ''
  return [
    `批次号 ${batch.batch_no}`,
    `食材 ${batch.ingredient_name}`,
    `供应商/基地 ${batch.supplier_name || '待补充'}`,
    `产地/仓储 ${batch.trace_origin || '待补充'}`,
    `到期 ${formatDate(batch.expiry_at)} · ${expiryLabel(batch)}`,
    `发往门店 ${storeNames(batch)}`,
  ].join(' · ')
}
</script>

<template>
  <section id="supply-trace-workspace" class="trace-panel">
    <header v-if="!embedded" class="trace-hero">
      <div class="trace-hero-main">
        <div class="trace-kicker">
          <span class="trace-dot" />
          {{ isStoreScope ? 'STORE BATCH TRACE' : 'SUPPLIER BATCH TRACE' }}
          <span class="trace-sep" />
          {{ isStoreScope ? '本店只读溯源' : '绑定门店只读溯源' }}
        </div>
        <h2>{{ isStoreScope ? '本店批次与' : '批次与' }} <span>食安溯源</span></h2>
        <p>
          {{
            isStoreScope
              ? `批次档案·只读：记录 ${scopeStoreName} 已配货、已发货与已签收批次的追溯信息；签收动作请到『配货签收』。`
              : '按批次追踪绑定门店从供货商/基地、中心仓到签收的完整链路；临期批次优先展示，标准引用可回溯。'
          }}
        </p>
        <div class="trace-hero-stats">
          <span><b>{{ batches.length }}</b> 全部批次</span>
          <span><b>{{ allocatingBatchCount }}</b> 配货中</span>
          <span><b>{{ shippedBatchCount }}</b> 已发货待签收</span>
          <span><b>{{ receivedBatchCount }}</b> 已签收批次</span>
          <span><b>{{ nearCount }}</b> 临期 / <b>{{ expiredCount }}</b> 过期</span>
          <span v-if="!isStoreScope"><b>{{ coveredStoreCount }}</b> 家绑定门店</span>
        </div>
        <p v-if="isStoreScope" class="trace-stat-note">
          对应需求 {{ totalRequests }} 单；待接单 {{ pendingRequestCount }} 单尚未生成批次。
          已配货/在途 {{ allocatingBatchCount + shippedBatchCount }} 个批次（配货中
          {{ allocatingBatchCount }}、已发货 {{ shippedBatchCount }}）。
        </p>
      </div>
      <div class="trace-hero-side">
        <span class="readonly-badge">
          <el-icon><Lock /></el-icon>
          {{ isStoreScope ? '批次档案 · 只读' : '绑定门店 · 只读' }}
        </span>
        <p v-if="isStoreScope">
          只展示本店批次，不展示供货商库存或其他门店记录。签收/批量签收请到「配货签收」，本页不提供验收动作。
        </p>
        <p v-else>
          展示 {{ scopeStoreNames.length ? scopeStoreNames.join(' / ') : '已绑定门店' }} 的批次；不展示未绑定门店。
          需要处理缺口请回到供货商配货。
        </p>
        <div class="trace-hero-actions">
          <button type="button" class="trace-refresh" :disabled="loading" @click="emit('refresh')">
            <el-icon><Refresh /></el-icon>
            刷新批次
          </button>
          <button v-if="isStoreScope" type="button" class="trace-refresh strong" @click="goReceiptWorkspace">
            <el-icon><Finished /></el-icon>
            去配货签收
          </button>
        </div>
      </div>
    </header>

    <div class="batch-stat-strip" :aria-label="isStoreScope ? '本店批次口径统计' : '本网络批次口径统计'">
      <button
        v-for="item in batchFilters"
        :key="item.key"
        type="button"
        class="batch-stat-chip"
        :class="[`stat-${item.key}`, { active: batchFilter === item.key }]"
        :title="item.hint"
        @click="batchFilter = item.key"
      >
        <span>{{ item.label }}</span>
        <b>{{ item.count }}</b>
        <small>批</small>
      </button>
      <em title="一个需求单可拆成多个批次，批次也可合并多个需求单；单≠批">
        需求 {{ totalRequests }} 单 · 批次 {{ batches.length }} 个
        <i>单≠批</i>
      </em>
    </div>

    <div class="trace-toolbar">
      <div class="trace-filters">
        <el-input
          v-model="batchQuery"
          class="trace-search"
          clearable
          placeholder="搜索批次号 / 追溯码 / 食材"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="ingredientFilter" class="trace-select" placeholder="全部食材">
          <el-option label="全部食材" value="all" />
          <el-option v-for="name in ingredientOptions" :key="name" :label="name" :value="name" />
        </el-select>
        <el-select v-if="!isStoreScope" v-model="storeFilter" class="trace-select" placeholder="绑定门店">
          <el-option label="全部绑定门店" value="all" />
          <el-option v-for="store in storeOptions" :key="store.id" :label="store.name" :value="store.id" />
        </el-select>
        <button v-if="hasFilter" type="button" class="clear-filter" @click="clearFilters">清空筛选</button>
      </div>
      <div class="trace-toolbar-side">
        <span class="trace-count">当前显示 {{ filteredBatches.length }} / {{ batches.length }} 个批次</span>
        <button type="button" class="trace-export" :disabled="!filteredBatches.length" @click="exportBatches">
          <el-icon><Download /></el-icon>
          导出批次
        </button>
      </div>
    </div>

    <div v-if="loading && !dashboard" class="trace-skeleton">
      <el-skeleton :rows="8" animated />
    </div>

    <div v-else-if="!batches.length" class="trace-empty">
      <el-icon><Box /></el-icon>
      <b>还没有可追溯的批次</b>
      <span>
        {{
          isStoreScope
            ? '本店暂无已配货/已发货/已签收批次。供货商确认配货并生成批次后会同步到这里。'
            : '绑定门店暂无批次。供货商确认配货后会生成批次号，门店签收后即可在这里查到完整链路。'
        }}
      </span>
    </div>

    <div v-else-if="!filteredBatches.length" class="trace-empty">
      <el-icon><Search /></el-icon>
      <b>没有匹配的批次</b>
      <span>换个批次号、食材或门店筛选条件试试。</span>
      <button type="button" class="trace-clear-btn" @click="clearFilters">清空筛选</button>
    </div>

    <div v-else class="batch-list">
      <article
        v-for="batch in filteredBatches"
        :key="batch.key"
        class="batch-card"
        :class="{
          'is-near': batch.near_expiry && !isExpired(batch),
          'is-expired': isExpired(batch),
          'is-received': batch.stores.some((store) => store.status === 'received'),
        }"
      >
        <header class="batch-head">
          <div class="batch-identity">
            <span class="batch-label">批次号</span>
            <strong>{{ batch.batch_no }}</strong>
            <small>{{ batch.trace_code || '追溯码待登记' }}</small>
          </div>
          <div class="batch-badges">
            <span v-if="isExpired(batch)" class="batch-badge expired">
              <el-icon><Warning /></el-icon>
              {{ expiryLabel(batch) }}
            </span>
            <span v-else-if="batch.near_expiry" class="batch-badge near">
              <el-icon><AlarmClock /></el-icon>
              {{ expiryLabel(batch) }}
            </span>
            <span class="batch-badge" :class="statusTone(batch.status)">
              <i />
              {{ batchStatusLabel(batch) }}
            </span>
          </div>
        </header>

        <div class="batch-grid">
          <div class="batch-field batch-ingredient">
            <span>食材</span>
            <b>{{ batch.ingredient_name }}</b>
            <small>{{ batch.category_label }} · {{ batchQuantityLabel(batch) }}</small>
          </div>
          <div class="batch-field">
            <span>供应商 / 基地</span>
            <b>{{ batch.supplier_name || '待补充' }}</b>
          </div>
          <div class="batch-field">
            <span>产地 / 仓储</span>
            <b>{{ batch.trace_origin || '待补充' }}</b>
          </div>
          <div class="batch-field">
            <span>生产 / 入仓</span>
            <b>{{ productionLabel(batch) }}</b>
          </div>
          <div class="batch-field">
            <span>到期日</span>
            <b :class="{ 'field-warn': batch.near_expiry || isExpired(batch) }">{{ formatDate(batch.expiry_at) }}</b>
            <small :class="{ 'field-warn': batch.near_expiry, 'field-expired': isExpired(batch) }">{{ expiryLabel(batch) }}</small>
          </div>
          <div class="batch-field">
            <span>签收状态</span>
            <b>{{ receiptStatusLabel(batch) }}</b>
          </div>
        </div>

        <div v-if="receivedCount(batch)" class="batch-acceptance">
          <span class="batch-section-label">验收记录</span>
          <div class="acceptance-chips">
            <span><el-icon><Odometer /></el-icon>{{ receiptTemperature(batch) }}</span>
            <span><el-icon><ScaleToOriginal /></el-icon>{{ receiptDifference(batch) }}</span>
            <span v-if="receiptNote(batch)" class="acceptance-note">备注：{{ receiptNote(batch) }}</span>
            <span v-else class="acceptance-note">未填写差异备注</span>
          </div>
        </div>

        <div class="batch-stores">
          <span class="batch-section-label">发往门店</span>
          <div class="store-chips">
            <span
              v-for="store in batch.stores"
              :key="`${batch.key}-${store.id}-${store.request_no}`"
              class="store-chip"
              :class="statusTone(store.status)"
            >
              <i />
              {{ store.name }}
              <small>{{ store.status_label }}<template v-if="store.received_at"> · {{ formatDate(store.received_at) }}</template></small>
            </span>
          </div>
        </div>

        <div v-if="batch.logistics.length" class="batch-logistics">
          <span class="batch-section-label">物流信息</span>
          <div class="batch-logistics-list">
            <div
              v-for="item in batch.logistics.slice(0, 2)"
              :key="`${batch.key}-logistics-${item.id}`"
              class="batch-logistics-item"
            >
              <span class="logistics-carrier">
                <el-icon><Van /></el-icon>
                {{ item.carrier || (item.status === 'allocating' ? '尚未发货，暂无物流单' : '待填写物流') }}
                <b v-if="item.tracking_no">{{ item.tracking_no }}</b>
              </span>
              <small v-if="item.shipped_at">发货 {{ formatSupplyTime(item.shipped_at) }}</small>
              <small v-if="item.status === 'shipped'">预计 {{ shippedEtaLabel(item) }}</small>
              <small v-else-if="item.received_at">签收 {{ formatSupplyTime(item.received_at) }}</small>
              <span class="logistics-actions">
                <button v-if="item.tracking_no" type="button" @click="copyTracking(item)">复制单号</button>
                <button v-if="item.tracking_no || item.carrier" type="button" @click="openLogistics(item)">
                  查看物流
                </button>
                <small v-else class="logistics-pending">发货后生成物流单</small>
              </span>
            </div>
          </div>
        </div>

        <div class="batch-standards">
          <span class="batch-section-label">食安标准引用</span>
          <div class="standard-chips">
            <span v-for="label in standardLabelsFor(batch.category)" :key="label" class="standard-chip">
              <el-icon><Document /></el-icon>
              {{ label }}
            </span>
          </div>
        </div>

        <footer class="batch-actions">
          <span class="batch-ref-count">
            <el-icon><Link /></el-icon>
            知识引用 {{ knowledgeRefsFor(batch).length }} 条
          </span>
          <button
            v-if="isStoreScope && statusFor(batch) === 'shipped'"
            type="button"
            class="batch-action receipt-link"
            @click="goReceiptBatch(batch)"
          >
            <el-icon><Finished /></el-icon>
            去配货签收
          </button>
          <button type="button" class="batch-action primary" @click="openTrace(batch)">
            查看溯源链
            <el-icon><ArrowRight /></el-icon>
          </button>
          <button type="button" class="batch-action" @click="askAi(batch)">
            <el-icon><ChatDotRound /></el-icon>
            问 AI 营养师 / 食安智询官
          </button>
          <button type="button" class="batch-action" @click="openKnowledge(batch)">
            <el-icon><Collection /></el-icon>
            引用知识库
          </button>
        </footer>
      </article>
    </div>

    <footer class="trace-footnote">
      <span>
        <el-icon><Lock /></el-icon>
        {{ isStoreScope ? '本店只读视图 · 不含其他门店与供货商库存' : '绑定门店只读视图 · 不含未绑定门店' }}
      </span>
      <span>批次、追溯码与知识引用为追溯线索；检测结论以官方报告/实验室结果为准</span>
    </footer>

    <SupplyLogisticsDialog
      v-model="logisticsOpen"
      :item="logisticsItem"
      title="本店物流与批次"
    />

    <SupplyTraceDrawer
      v-model="traceOpen"
      :title="traceTitle"
      :subtitle="traceSubtitle"
      :refs="traceRefs"
      :batch-no="traceBatchNo"
      :batch-expiry="traceBatchExpiry"
      :trace-origin="traceOrigin"
      :trace-code="traceCode"
      :supplier-name="traceSupplier"
      :store-names="traceStores"
      :status-label="traceStatus"
      :standards="traceStandards"
      :mode="traceMode"
      @ask-ai="handleDrawerAsk"
    />

    <el-dialog
      v-model="consultOpen"
      width="600px"
      class="supply-consult-dialog"
      destroy-on-close
      :close-on-click-modal="false"
    >
      <template #header>
        <div class="consult-head">
          <span class="consult-icon"><el-icon><ChatDotRound /></el-icon></span>
          <div>
            <span class="section-kicker">FOOD SAFETY CONSULT</span>
            <h3>食安智询官 · {{ consultBatch?.ingredient_name || '批次咨询' }}</h3>
          </div>
          <span class="consult-badge">只读建议</span>
        </div>
      </template>
      <div v-if="consultBatch" class="consult-body">
        <div class="consult-context">{{ consultContext(consultBatch) }}</div>
        <div class="consult-question">
          <span>建议问题</span>
          <p>这批食材临期/批次链路是否支持优先配货？应该引用哪些食安标准？</p>
        </div>
        <div class="consult-answer">{{ consultAnswer }}</div>
        <div class="consult-standards">
          <span v-for="label in standardLabelsFor(consultBatch.category)" :key="label" class="standard-chip">
            {{ label }}
          </span>
        </div>
        <p class="consult-disclaimer">
          AI 建议基于当前批次、效期和知识引用生成，仅作食安与配货参考；标签、批次线索不等同于实验室检测结论。
        </p>
      </div>
      <template #footer>
        <el-button @click="consultOpen = false">关闭</el-button>
        <el-button type="primary" @click="consultOpen = false">已了解</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.trace-panel {
  display: flex;
  flex-direction: column;
  gap: 15px;
  color: var(--supply-ink, #142b25);
}

.trace-hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding: 25px 27px;
  border-radius: 22px;
  background:
    radial-gradient(circle at 88% 10%, rgba(102, 224, 168, 0.2), transparent 32%),
    linear-gradient(135deg, #0c2d25, #154738 60%, #0a2821);
  box-shadow: 0 20px 40px rgba(17, 67, 52, 0.15);
  color: #f1fff8;
}

.trace-kicker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  color: #9ce4c5;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.13em;
}

.trace-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #7ff0b9;
  box-shadow: 0 0 0 4px rgba(127, 240, 185, 0.12);
}

.trace-sep {
  width: 18px;
  height: 1px;
  background: rgba(156, 228, 197, 0.3);
}

.trace-hero h2 {
  margin: 10px 0 7px;
  color: #f7fff9;
  font-size: 30px;
  font-weight: 780;
  letter-spacing: -0.04em;
}

.trace-hero h2 span {
  color: #88f1bf;
}

.trace-hero p {
  max-width: 700px;
  margin: 0;
  color: rgba(237, 255, 246, 0.92);
  font-size: 11px;
  line-height: 1.7;
}

.trace-hero-stats {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 17px;
  margin-top: 15px;
  color: rgba(223, 252, 236, 0.88);
  font-size: 10px;
}

.trace-hero-stats b {
  margin-right: 2px;
  color: #f2fff7;
  font-size: 17px;
}

.trace-stat-note {
  margin: 8px 0 0;
  color: rgba(201, 238, 219, 0.72);
  font-size: 9px;
  line-height: 1.6;
}

.trace-hero-side {
  max-width: 290px;
  flex: 0 0 290px;
  padding: 12px 13px;
  border: 1px solid rgba(174, 240, 208, 0.17);
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.055);
}

.readonly-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 999px;
  background: rgba(130, 238, 183, 0.13);
  color: #91efc1;
  font-size: 9px;
  font-weight: 650;
}

.trace-hero-side p {
  margin: 8px 0 10px;
  color: rgba(226, 250, 238, 0.84);
  font-size: 9px;
  line-height: 1.65;
}

.trace-refresh {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 9px;
  border: 1px solid rgba(171, 241, 207, 0.22);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(236, 255, 245, 0.78);
  font-size: 9px;
  cursor: pointer;
}

.trace-refresh:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.trace-hero-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.trace-refresh.strong {
  border-color: rgba(148, 241, 195, 0.35);
  background: rgba(120, 237, 180, 0.14);
  color: #c8ffe1;
  font-weight: 700;
}

.batch-stat-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 11px;
  border: 1px solid #e2ece6;
  border-radius: 12px;
  background: #fbfdfb;
}

.batch-stat-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: #f1f6f3;
  color: #607a6a;
  font: inherit;
  font-size: 9px;
  cursor: pointer;
}

.batch-stat-chip b {
  color: #285842;
  font-size: 11px;
}

.batch-stat-chip small {
  color: #94a69a;
  font-size: 8px;
}

.batch-stat-chip:hover,
.batch-stat-chip.active {
  border-color: #9bcdb3;
  background: #e9f7ef;
  color: #1d7153;
}

.batch-stat-chip.active b {
  color: #1d7153;
}

.batch-stat-chip.stat-allocating {
  background: #f1f5fc;
  color: #4a6b9a;
}

.batch-stat-chip.stat-shipped {
  background: #eef2ff;
  color: #53669c;
}

.batch-stat-chip.stat-received {
  background: #edf8f1;
  color: #2c765a;
}

.batch-stat-chip.stat-near {
  background: #fff6e6;
  color: #956a27;
}

.batch-stat-chip.stat-expired {
  background: #fdf0ec;
  color: #a55242;
}

.batch-stat-strip em {
  margin-left: auto;
  color: #607c6c;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
}

.batch-stat-strip em i {
  margin-left: 3px;
  padding: 1px 4px;
  border-radius: 4px;
  background: #edf3ef;
  color: #8a9e92;
  font-size: 8px;
  font-style: normal;
  font-weight: 500;
}

.trace-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 11px 13px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 13px;
  background: #fff;
}

.trace-filters {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}

.trace-search {
  width: 238px;
}

.trace-select {
  width: 132px;
}

.clear-filter {
  border: 0;
  background: transparent;
  color: #2c8467;
  font-size: 10px;
  cursor: pointer;
}

.trace-toolbar-side {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
}

.trace-count {
  color: #95a79d;
  font-size: 9px;
}

.trace-export {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid #d5e6db;
  border-radius: 8px;
  background: #fff;
  color: #2f7358;
  font: inherit;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.trace-export:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.trace-skeleton {
  padding: 22px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 16px;
  background: #fff;
}

.batch-list {
  display: grid;
  max-height: min(68vh, 760px);
  gap: 11px;
  overflow-y: auto;
  padding-right: 4px;
  overscroll-behavior: contain;
}

.batch-card {
  padding: 16px 17px 13px;
  border: 1px solid #e1ebe5;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 7px 18px rgba(31, 78, 59, 0.035);
}

.batch-card.is-near {
  border-color: #ead9ba;
  background: linear-gradient(180deg, #fffdf8, #fff 32%);
}

.batch-card.is-expired {
  border-color: #e7c5bd;
  background: linear-gradient(180deg, #fff9f7, #fff 32%);
}

.batch-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding-bottom: 12px;
  border-bottom: 1px dashed #e4ede8;
}

.batch-identity {
  min-width: 0;
}

.batch-label {
  display: block;
  margin-bottom: 3px;
  color: #9bad9f;
  font-size: 8px;
  letter-spacing: 0.08em;
}

.batch-identity strong {
  display: block;
  overflow: hidden;
  color: #193f2f;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 16px;
  letter-spacing: -0.02em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-identity small {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  color: #9aada1;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
}

.batch-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 999px;
  font-size: 9px;
  font-weight: 650;
}

.batch-badge.near {
  background: #fff2dc;
  color: #9b6a1e;
}

.batch-badge.expired {
  background: #fdebe7;
  color: #ad4f3e;
}

.batch-badge.tone-pending {
  background: #f1f3f0;
  color: #7d8b82;
}

.batch-badge.tone-teal {
  background: #e8f7f1;
  color: #23755c;
}

.batch-badge.tone-allocating {
  background: #edf4ff;
  color: #4a70ad;
}

.batch-badge.tone-shipped {
  background: #eaf0ff;
  color: #536eb1;
}

.batch-badge.tone-received {
  background: #e8f8ef;
  color: #26815f;
}

.batch-badge.tone-inventory {
  background: #eef6f5;
  color: #4c8273;
}

.batch-badge i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}

.batch-grid {
  display: grid;
  grid-template-columns: 1.2fr 1.1fr 1.25fr 0.9fr 0.9fr 1fr;
  gap: 9px 13px;
  padding: 13px 0;
}

.batch-field {
  min-width: 0;
}

.batch-field span {
  display: block;
  margin-bottom: 4px;
  color: #9bada2;
  font-size: 8px;
}

.batch-field b {
  display: block;
  overflow: hidden;
  color: #315848;
  font-size: 11px;
  font-weight: 670;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-field small {
  display: block;
  overflow: hidden;
  margin-top: 2px;
  color: #96a99e;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-ingredient b {
  color: #163f2e;
  font-size: 13px;
}

.field-warn {
  color: #aa6e1b !important;
}

.field-expired {
  color: #ad4f3e !important;
}

.batch-stores,
.batch-standards,
.batch-logistics,
.batch-acceptance {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px 0;
  border-top: 1px dashed #edf3ef;
}

.batch-acceptance {
  align-items: center;
}

.acceptance-chips {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  min-width: 0;
}

.acceptance-chips span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border-radius: 6px;
  background: #f2f8f4;
  color: #537565;
  font-size: 8px;
}

.acceptance-chips .acceptance-note {
  max-width: 370px;
  overflow: hidden;
  background: #fbfdfb;
  color: #879b8e;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.batch-logistics-list {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  gap: 7px;
  min-width: 0;
}

.batch-logistics-item {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 9px;
  min-width: 0;
  padding: 6px 9px;
  border: 1px solid #e0ece5;
  border-radius: 9px;
  background: #f8fcfa;
  font-size: 9px;
}

.logistics-carrier {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: #356e56;
  font-weight: 700;
}

.logistics-carrier b {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-weight: 600;
}

.batch-logistics-item small {
  color: #8ba094;
  font-size: 8px;
}

.logistics-actions {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.logistics-pending {
  color: #9aaca0 !important;
  font-size: 8px !important;
}

.logistics-actions button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font: inherit;
  font-size: 8.5px;
  font-weight: 700;
  cursor: pointer;
}

.logistics-actions button:hover {
  text-decoration: underline;
}

.batch-section-label {
  flex: 0 0 70px;
  padding-top: 3px;
  color: #9aaba1;
  font-size: 8px;
}

.store-chips,
.standard-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.store-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border: 1px solid #e4eee8;
  border-radius: 7px;
  background: #fafdfb;
  color: #4f7160;
  font-size: 9px;
}

.store-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #9bb2a5;
}

.store-chip small {
  color: #98aa9f;
  font-size: 8px;
}

.store-chip.tone-received {
  border-color: #cfe8da;
  background: #f2fbf6;
  color: #2c795c;
}

.store-chip.tone-received i {
  background: #3eab7f;
}

.store-chip.tone-shipped i {
  background: #647ec7;
}

.store-chip.tone-allocating i {
  background: #ba872e;
}

.store-chip.tone-inventory i {
  background: #6b9e8d;
}

.standard-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border-radius: 6px;
  background: #eef7f2;
  color: #417563;
  font-size: 8px;
}

.batch-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 7px;
  padding-top: 9px;
  border-top: 1px dashed #edf3ef;
}

.batch-ref-count {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-right: auto;
  color: #97a99e;
  font-size: 8px;
}

.batch-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 9px;
  border: 1px solid #d7e8dd;
  border-radius: 7px;
  background: #fff;
  color: #4d7461;
  font-size: 9px;
  font-weight: 600;
  cursor: pointer;
  transition: 0.16s ease;
}

.batch-action:hover {
  border-color: #acd0ba;
  background: #f7fcf8;
  color: #236d52;
}

.batch-action.primary {
  border-color: #b8ddc7;
  background: #eef9f2;
  color: #207555;
}

.batch-action.receipt-link {
  border-color: #d5e5f2;
  background: #f7fbff;
  color: #2f6ca8;
}

.trace-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7px;
  padding: 38px 18px;
  border: 1px dashed #d7e6dd;
  border-radius: 16px;
  background: #fbfdfb;
  color: #91a69a;
  text-align: center;
}

.trace-empty > .el-icon {
  color: #8cbda4;
  font-size: 26px;
}

.trace-empty b {
  color: #416756;
  font-size: 13px;
}

.trace-empty span {
  max-width: 520px;
  font-size: 10px;
  line-height: 1.6;
}

.trace-clear-btn {
  margin-top: 3px;
  padding: 6px 11px;
  border: 1px solid #cfe4d8;
  border-radius: 7px;
  background: #fff;
  color: #2d7c5e;
  font-size: 9px;
  cursor: pointer;
}

.trace-footnote {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding: 2px 3px;
  color: #9aaba1;
  font-size: 8px;
}

.trace-footnote span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.consult-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.consult-icon {
  display: grid;
  place-items: center;
  width: 35px;
  height: 35px;
  border-radius: 10px;
  background: #e8f7ef;
  color: #2b8968;
}

.consult-head h3 {
  margin: 3px 0 0;
  color: #183f30;
  font-size: 18px;
}

.consult-badge {
  margin-left: auto;
  padding: 3px 7px;
  border-radius: 999px;
  background: #f1f6f3;
  color: #799183;
  font-size: 8px;
}

.consult-body {
  display: grid;
  gap: 11px;
}

.consult-context {
  padding: 9px 11px;
  border-radius: 9px;
  background: #f3f9f5;
  color: #5d7b6b;
  font-size: 10px;
  line-height: 1.65;
}

.consult-question span {
  color: #9baa9f;
  font-size: 8px;
}

.consult-question p {
  margin: 3px 0 0;
  color: #446a57;
  font-size: 11px;
  font-weight: 600;
}

.consult-answer {
  padding: 13px 14px;
  border-left: 3px solid #58b98d;
  border-radius: 0 10px 10px 0;
  background: #f7fcf8;
  color: #426553;
  font-size: 11px;
  line-height: 1.85;
}

.consult-standards {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.consult-disclaimer {
  margin: 0;
  color: #9caa9f;
  font-size: 9px;
  line-height: 1.6;
}

@media (max-width: 1180px) {
  .trace-hero {
    align-items: flex-start;
    flex-direction: column;
  }

  .trace-hero-side {
    max-width: none;
    flex-basis: auto;
    width: 100%;
  }

  .batch-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

}

@media (max-width: 760px) {
  .trace-hero {
    padding: 20px 17px;
    border-radius: 17px;
  }

  .trace-hero h2 {
    font-size: 25px;
  }

  .trace-toolbar {
    align-items: stretch;
  }

  .trace-filters {
    width: 100%;
  }

  .trace-search,
  .trace-select {
    width: 100%;
  }

  .trace-count {
    align-self: flex-end;
  }

  .batch-card {
    padding: 13px;
  }

  .batch-head {
    gap: 8px;
  }

  .batch-identity strong {
    font-size: 13px;
  }

  .batch-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .batch-stores,
  .batch-standards,
  .batch-logistics,
  .batch-acceptance {
    flex-direction: column;
    gap: 5px;
  }

  .batch-section-label {
    flex-basis: auto;
  }

  .batch-actions {
    justify-content: flex-start;
  }

  .batch-ref-count {
    flex-basis: 100%;
    margin-bottom: 2px;
  }

  .batch-action {
    flex: 1;
    justify-content: center;
    min-width: 120px;
  }

  .trace-footnote {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>




