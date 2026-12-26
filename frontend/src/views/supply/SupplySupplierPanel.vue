<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type {
  SupplyAiGroup,
  SupplyAiInsight,
  SupplyBatchFailure,
  SupplyDashboard,
  SupplyInventory,
  SupplyKnowledgeRef,
  SupplyRequest,
  SupplyRequestStatus,
  SupplyUrgency,
} from '@/api/types'
import { supplyUnitProfile, type SupplyIngredientCategory } from '@/data/supplyIngredients'
import { supplyQuantityLabel } from '@/utils/supply'
import SupplyTraceDrawer from './SupplyTraceDrawer.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  initialStatus?: 'all' | SupplyRequestStatus
}>()

const emit = defineEmits<{
  refresh: []
}>()

const supplierCollaboration = computed(
  () => props.dashboard?.collaboration?.supplier || null,
)
const supplierScope = computed<{ role: 'supplier'; supplier_id?: number | null }>(() => {
  const supplierId =
    props.dashboard?.scope?.supplier_id || supplierCollaboration.value?.id || null
  return supplierId
    ? { role: 'supplier' as const, supplier_id: supplierId }
    : { role: 'supplier' as const }
})
const boundStoreLabel = computed(() => {
  const stores = props.dashboard?.stores || []
  return stores.length ? stores.map((store) => store.name).join(' / ') : '暂无绑定门店'
})

type UrgencyFilter = 'all' | SupplyUrgency
type StatusFilter = 'all' | SupplyRequestStatus

interface SupplierGroup {
  key: string
  ingredient_name: string
  category: string
  category_label: string
  unit: string
  requests: SupplyRequest[]
  total_quantity: number
  pending_quantity: number
  pending_count: number
  normal_pending: SupplyRequest[]
  allocating_count: number
  urgent_count: number
  stock: number
  gap: number
  suggested: number
  earliest: string | null
  status_counts: Record<SupplyRequestStatus, number>
}

interface AlternativeIngredient {
  name: string
  available: number
  unit: string
  stock_status: string
}

const urgencyFilter = ref<UrgencyFilter>('all')
const statusFilter = ref<StatusFilter>(props.initialStatus || 'all')
const query = ref('')
const actionLoading = ref(false)
const allocating = ref(false)
const allocateOpen = ref(false)
const allocateTarget = ref<SupplyRequest | null>(null)
const shipOpen = ref(false)
const shipping = ref(false)
const shipTarget = ref<SupplyRequest | null>(null)
const shipBatchIds = ref<number[]>([])
const shipForm = reactive({
  carrier: '顺丰冷链',
  tracking_no: '',
  estimated_arrival_at: '',
  batch_no: '',
  note: '',
})
const traceOpen = ref(false)
const traceTitle = ref('')
const traceSubtitle = ref('')
const traceRefs = ref<SupplyKnowledgeRef[]>([])
const traceBatchNo = ref('')
const traceBatchExpiry = ref<string | null>(null)
const traceOrigin = ref('')
const traceCode = ref('')
const expiryOpen = ref(false)
const expiryGroup = ref<SupplierGroup | null>(null)
const expirySaving = ref(false)
interface ExpiryRow {
  inventory: SupplyInventory
  expiry_input: string
}
const expiryRows = ref<ExpiryRow[]>([])

const allocateForm = reactive({
  supplier_quantity: 0,
  batch_no: '',
  trace_origin: '',
  trace_code: '',
  substitute_name: '',
  expected_ship_at: '',
})

const URGENCY_TABS: Array<{ key: UrgencyFilter; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'urgent', label: '加急' },
  { key: 'normal', label: '普通' },
]

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function toInputValue(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

function toIso(value: string): string {
  if (!value) return ''
  const date = new Date(value.length === 16 ? `${value}:00` : value)
  return Number.isNaN(date.getTime()) ? value : date.toISOString()
}

function defaultShipAt(): string {
  const date = new Date()
  date.setHours(date.getHours() + 12)
  return toInputValue(date.toISOString())
}

function formatDateTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function formatQty(value: number, unit: string): string {
  return `${Number(value.toFixed(1))}${unit}`
}

function relativeTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const minutes = Math.max(0, Math.round((Date.now() - date.getTime()) / 60000))
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.round(hours / 24)} 天前`
}

const requests = computed(() => props.dashboard?.requests || [])
const inventory = computed(() => props.dashboard?.inventory || [])
const substituteRules = computed(() => props.dashboard?.meta?.substitutes || {})
const aiInsights = computed(() => props.dashboard?.ai)
const aiGroups = computed(() => {
  const map = new Map<string, SupplyAiGroup>()
  for (const group of aiInsights.value?.groups || []) map.set(group.key, group)
  return map
})
const aiCards = computed<SupplyAiInsight[]>(() => aiInsights.value?.insights || [])

function aiFor(group: SupplierGroup): SupplyAiGroup | undefined {
  return (
    aiGroups.value.get(group.key) ||
    [...aiGroups.value.values()].find((item) => item.ingredient_name === group.ingredient_name)
  )
}

function groupSuggested(group: SupplierGroup): number {
  return aiFor(group)?.suggested_allocate ?? group.suggested
}

function groupSubstituteFill(group: SupplierGroup): number {
  const alternative = alternativeFor(group.ingredient_name)
  return alternative && alternative.available > 0
    ? Number(Math.min(group.gap, alternative.available).toFixed(3))
    : 0
}

function groupNearExpiry(group: SupplierGroup): number {
  return aiFor(group)?.near_expiry_quantity ?? 0
}

function groupKnowledgeRefs(group: SupplierGroup): SupplyKnowledgeRef[] {
  return aiFor(group)?.knowledge_refs || []
}

function groupFactors(group: SupplierGroup) {
  return aiFor(group)?.factors || []
}

/** 供货商侧聚合库存也统一折算 kg，与门店要货标准量同口径。 */
function stockFor(ingredientName: string, category: string): number {
  const profile = supplyUnitProfile(ingredientName, category as SupplyIngredientCategory)
  return Number(
    inventory.value
      .filter((row) => row.ingredient_name === ingredientName)
      .reduce(
        (sum, row) =>
          sum + row.available_quantity * (profile.unit_factors[row.unit] ?? (row.unit === 'kg' ? 1 : 0)),
        0,
      )
      .toFixed(3),
  )
}

function alternativesForIngredient(
  ingredientName: string,
  extraNames: string[] = [],
): AlternativeIngredient[] {
  const names = new Set<string>([...(substituteRules.value[ingredientName] || []), ...extraNames])
  return [...names].map((name) => {
    const rows = inventory.value.filter((row) => row.ingredient_name === name)
    const profile = supplyUnitProfile(name, (rows[0]?.category as SupplyIngredientCategory) || 'other')
    return {
      name,
      available: Number(
        rows
          .reduce(
            (sum, row) =>
              sum +
              row.available_quantity * (profile.unit_factors[row.unit] ?? (row.unit === 'kg' ? 1 : 0)),
            0,
          )
          .toFixed(3),
      ),
      unit: 'kg',
      stock_status: rows[0]?.stock_status_label || '暂无库存',
    }
  })
}

function alternativeFor(ingredientName: string): AlternativeIngredient | null {
  return alternativesForIngredient(ingredientName)[0] || null
}

function groupsFrom(source: SupplyRequest[]): SupplierGroup[] {
  const map = new Map<string, SupplierGroup>()
  for (const item of source) {
    const key = item.ingredient_name
    let group = map.get(key)
    if (!group) {
      group = {
        key,
        ingredient_name: item.ingredient_name,
        category: item.category,
        category_label: item.category_label,
        unit: 'kg',
        requests: [],
        total_quantity: 0,
        pending_quantity: 0,
        pending_count: 0,
        normal_pending: [],
        allocating_count: 0,
        urgent_count: 0,
        stock: 0,
        gap: 0,
        suggested: 0,
        earliest: null,
        status_counts: { pending: 0, accepted: 0, allocating: 0, shipped: 0, received: 0 },
      }
      map.set(key, group)
    }
    group.requests.push(item)
    group.total_quantity += item.standard_quantity || item.quantity
    group.status_counts[item.status] += 1
    if (item.status === 'pending' || item.status === 'accepted') {
      group.pending_count += 1
      group.pending_quantity += item.standard_quantity || item.quantity
      if (item.urgency === 'normal') group.normal_pending.push(item)
    }
    if (item.status === 'allocating') group.allocating_count += 1
    if (item.urgency === 'urgent' && item.status !== 'received') group.urgent_count += 1
    if (item.expected_at && (!group.earliest || new Date(item.expected_at) < new Date(group.earliest))) {
      group.earliest = item.expected_at
    }
  }

  for (const group of map.values()) {
    group.stock = stockFor(group.ingredient_name, group.category)
    group.gap = Math.max(0, Number((group.pending_quantity - group.stock).toFixed(3)))
    group.suggested = Math.min(group.pending_quantity, group.stock)
    group.total_quantity = Number(group.total_quantity.toFixed(3))
    group.pending_quantity = Number(group.pending_quantity.toFixed(3))
    group.suggested = Number(group.suggested.toFixed(3))
  }

  return [...map.values()].sort((a, b) => {
    const urgentRankA = a.urgent_count > 0 ? 0 : 1
    const urgentRankB = b.urgent_count > 0 ? 0 : 1
    if (urgentRankA !== urgentRankB) return urgentRankA - urgentRankB
    const workflowRank = (group: SupplierGroup): number => {
      if (group.pending_count > 0) return 0
      if (group.allocating_count > 0) return 1
      if (group.status_counts.shipped > 0) return 2
      return 3
    }
    const workflowRankA = workflowRank(a)
    const workflowRankB = workflowRank(b)
    if (workflowRankA !== workflowRankB) return workflowRankA - workflowRankB
    const timeA = a.earliest ? new Date(a.earliest).getTime() : Number.MAX_SAFE_INTEGER
    const timeB = b.earliest ? new Date(b.earliest).getTime() : Number.MAX_SAFE_INTEGER
    return timeA - timeB || a.ingredient_name.localeCompare(b.ingredient_name, 'zh-CN')
  })
}

const allGroups = computed(() => groupsFrom(requests.value))
const groups = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  const source = requests.value.filter((item) => {
    if (urgencyFilter.value !== 'all' && item.urgency !== urgencyFilter.value) return false
    if (statusFilter.value !== 'all' && item.status !== statusFilter.value) return false
    if (!keyword) return true
    return [item.ingredient_name, item.category_label, item.store_name, item.request_no, item.note]
      .join(' ')
      .toLowerCase()
      .includes(keyword)
  })
  return groupsFrom(source)
})

watch(
  () => props.initialStatus,
  (value) => {
    if (value) statusFilter.value = value
  },
)

const statusTabs = computed(() => [
  { key: 'all' as const, label: '全部', count: requests.value.length },
  { key: 'pending' as const, label: '待接单', count: requests.value.filter((item) => item.status === 'pending').length },
  { key: 'accepted' as const, label: '已接单', count: requests.value.filter((item) => item.status === 'accepted').length },
  { key: 'allocating' as const, label: '配货中', count: requests.value.filter((item) => item.status === 'allocating').length },
  { key: 'shipped' as const, label: '已发货', count: requests.value.filter((item) => item.status === 'shipped').length },
  { key: 'received' as const, label: '已签收', count: requests.value.filter((item) => item.status === 'received').length },
])

const todayRequests = computed(() => {
  const today = new Date().toDateString()
  return requests.value.filter((item) => item.created_at && new Date(item.created_at).toDateString() === today)
})

const todayUnitCount = computed(() => new Set(todayRequests.value.map((item) => item.unit)).size)

const todayUnitSummary = computed(() => {
  const units = new Map<string, number>()
  for (const item of todayRequests.value) {
    units.set(item.unit, (units.get(item.unit) || 0) + Number(item.quantity || 0))
  }
  return [...units.entries()]
    .map(([unit, value]) => `${Number(value.toFixed(2))}${unit}`)
    .join(' / ')
})

const pendingCount = computed(
  () => requests.value.filter((item) => item.status === 'pending').length,
)
const acceptedCount = computed(
  () => requests.value.filter((item) => item.status === 'accepted').length,
)
const receivedCount = computed(
  () => requests.value.filter((item) => item.status === 'received').length,
)
const shortageGroupCount = computed(() => allGroups.value.filter((group) => group.gap > 0).length)

const batchNormalRequests = computed(() =>
  requests.value.filter((item) => item.status === 'pending' && item.urgency === 'normal'),
)

const kpis = computed(() => [
  {
    key: 'pending',
    label: '待接单',
    value: String(pendingCount.value),
    hint: `${batchNormalRequests.value.length} 条普通单可批量确认`,
    tone: 'amber',
  },
  {
    key: 'accepted',
    label: '已接单待备货',
    value: String(acceptedCount.value),
    hint: '接单后进入配货，锁定批次再发货',
    tone: 'blue',
  },
  {
    key: 'shortage',
    label: '缺口 / 替代组',
    value: String(shortageGroupCount.value),
    hint: 'AI 食材组缺口为 0 时仍需关注替代建议',
    tone: 'red',
  },
  {
    key: 'fulfillment',
    label: '履约完成率',
    value: `${Math.round(Number(props.dashboard?.metrics.fulfillment_rate || 0))}%`,
    hint: `已签收 ${receivedCount.value} / 需求 ${requests.value.length} 单`,
    tone: 'green',
  },
])

const syncLabel = computed(() => {
  const value = props.dashboard?.metrics.updated_at
  if (!value) return '等待同步'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '刚刚同步'
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
})

function groupAdvice(group: SupplierGroup): string {
  const ai = aiFor(group)
  if (ai?.explanation) return ai.explanation
  if (!group.pending_count) {
    if (group.allocating_count) return '该组已锁定库存，建议尽快安排冷链发货。'
    return '该组已完成配货流转，仅保留批次与签收记录。'
  }
  if (group.gap <= 0) {
    return `可供库存覆盖，无需追加；本组建议配货 ${formatQty(group.suggested, group.unit)}，加急需求优先安排。`
  }
  const alternative = alternativeFor(group.ingredient_name)
  if (alternative && alternative.available > 0) {
    const fill = Math.min(group.gap, alternative.available)
    const remaining = Math.max(0, Number((group.gap - fill).toFixed(3)))
    const tail = remaining > 0 ? `，剩余 ${formatQty(remaining, group.unit)} 建议跨仓调拨` : ''
    return `当前缺口 ${formatQty(group.gap, group.unit)}，AI 建议优先用「${alternative.name}」替代补足 ${formatQty(fill, alternative.unit || group.unit)}${tail}。`
  }
  return `当前缺口 ${formatQty(group.gap, group.unit)}，暂无同分类可替代库存，建议跨仓调拨后人工确认。`
}

function groupAlternatives(group: SupplierGroup): AlternativeIngredient[] {
  return alternativesForIngredient(
    group.ingredient_name,
    group.requests.map((item) => item.substitute_name).filter(Boolean),
  )
}

const allocateAlternatives = computed(() =>
  allocateTarget.value
    ? alternativesForIngredient(
        allocateTarget.value.ingredient_name,
        allocateTarget.value.substitute_name ? [allocateTarget.value.substitute_name] : [],
      )
    : [],
)

const allocateNearExpiry = computed(() => {
  const target = allocateTarget.value
  if (!target) return 0
  const profile = supplyUnitProfile(target.ingredient_name, target.category as SupplyIngredientCategory)
  return inventory.value
    .filter(
      (row) =>
        row.ingredient_name === target.ingredient_name &&
        row.available_quantity > 0 &&
        (row.freshness_status === 'near_expiry' ||
          (row.days_to_expiry !== null && row.days_to_expiry !== undefined && row.days_to_expiry <= 3)),
    )
    .reduce(
      (sum, row) =>
        sum + row.available_quantity * (profile.unit_factors[row.unit] ?? (row.unit === 'kg' ? 1 : 0)),
      0,
    )
})

const allocateStandardQuantity = computed(() => {
  const target = allocateTarget.value
  if (!target) return 0
  const profile = supplyUnitProfile(target.ingredient_name, target.category as SupplyIngredientCategory)
  return Number(
    ((Number(allocateForm.supplier_quantity) || 0) * (profile.unit_factors[target.unit] || 1)).toFixed(3),
  )
})

function groupStatusSummary(group: SupplierGroup): string {
  const labels: string[] = []
  if (group.status_counts.pending) labels.push(`待接单 ${group.status_counts.pending}`)
  if (group.status_counts.accepted) labels.push(`已接单 ${group.status_counts.accepted}`)
  if (group.status_counts.allocating) labels.push(`配货中 ${group.status_counts.allocating}`)
  if (group.status_counts.shipped) labels.push(`已发货 ${group.status_counts.shipped}`)
  if (group.status_counts.received) labels.push(`已签收 ${group.status_counts.received}`)
  return labels.join(' · ')
}

function canBatchGroup(group: SupplierGroup): boolean {
  return group.normal_pending.length > 0
}

function canShipGroup(group: SupplierGroup): boolean {
  return group.allocating_count > 0
}

function statusTone(status: SupplyRequestStatus): string {
  return `tone-${status}`
}

function openAllocate(item: SupplyRequest) {
  const stock = inventory.value.find(
    (row) =>
      row.ingredient_name === (item.substitute_name || item.ingredient_name) &&
      row.store_id === item.store_id,
  )
  const stamp = new Date()
  const batch = `B${stamp.getFullYear()}${pad(stamp.getMonth() + 1)}${pad(stamp.getDate())}-${String(item.id).padStart(3, '0')}`
  const alternative = alternativeFor(item.ingredient_name)
  allocateTarget.value = item
  Object.assign(allocateForm, {
    supplier_quantity: item.quantity,
    batch_no: item.batch_no || batch,
    trace_origin: item.trace_origin || stock?.trace_origin || '华北中心仓 · 冷链集配',
    trace_code: item.trace_code || stock?.trace_code || `TRACE-${batch}`,
    substitute_name: item.substitute_name || (alternative?.available ? alternative.name : ''),
    expected_ship_at: toInputValue(item.expected_ship_at) || defaultShipAt(),
  })
  allocateOpen.value = true
}

async function submitAllocate() {
  const item = allocateTarget.value
  if (!item) return
  if (!allocateForm.supplier_quantity || allocateForm.supplier_quantity <= 0) {
    ElMessage.warning('请填写供货商配货量')
    return
  }
  if (allocateForm.supplier_quantity > item.quantity) {
    ElMessage.warning('配货量不能大于要货量')
    return
  }
  if (!allocateForm.batch_no.trim()) {
    ElMessage.warning('请填写批次号')
    return
  }
  allocating.value = true
  try {
    await supplyApi.allocate(
      item.id,
      {
        supplier_quantity: Number(allocateForm.supplier_quantity),
        batch_no: allocateForm.batch_no.trim(),
        trace_origin: allocateForm.trace_origin.trim(),
        trace_code: allocateForm.trace_code.trim(),
        substitute_name: allocateForm.substitute_name.trim(),
        expected_ship_at: toIso(allocateForm.expected_ship_at),
      },
      supplierScope.value,
    )
    ElMessage.success('配货已确认，可继续安排发货')
    allocateOpen.value = false
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '确认配货失败')
  } finally {
    allocating.value = false
  }
}

function batchResultMessage(count: number, failed: SupplyBatchFailure[], action: string): string {
  if (!failed.length) return `${action}成功 ${count} 条`
  const detail = failed
    .slice(0, 2)
    .map((item) => `${item.request_no || item.id}：${item.reason}`)
    .join('；')
  return `${action}成功 ${count} 条，${failed.length} 条未处理（${detail}${failed.length > 2 ? '…' : ''}）`
}

async function batchAllocateNormal() {
  const targets = batchNormalRequests.value
  if (!targets.length) {
    ElMessage.info('当前没有可批量确认的普通需求')
    return
  }
  try {
    await ElMessageBox.confirm(
      `将批量确认 ${targets.length} 条普通待接单需求，接单后进入备货队列；加急单请单条确认。`,
      '批量确认接单',
      { confirmButtonText: '批量接单', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionLoading.value = true
  try {
    const result = await supplyApi.batchAccept(
      { request_ids: targets.map((item) => item.id) },
      supplierScope.value,
    )
    const message = batchResultMessage(result.count, result.failed, '批量接单')
    if (result.failed.length) ElMessage.warning(message)
    else ElMessage.success(message)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '批量接单失败')
  } finally {
    actionLoading.value = false
  }
}

async function batchAllocateGroup(group: SupplierGroup) {
  const targets = group.normal_pending.filter((item) => item.status === 'pending')
  if (!targets.length) {
    ElMessage.info('该食材组没有可批量确认的普通需求')
    return
  }
  actionLoading.value = true
  try {
    const result = await supplyApi.batchAccept(
      { request_ids: targets.map((item) => item.id) },
      supplierScope.value,
    )
    const message = batchResultMessage(result.count, result.failed, `${group.ingredient_name} 批量接单`)
    if (result.failed.length) ElMessage.warning(message)
    else ElMessage.success(message)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '批量接单失败')
  } finally {
    actionLoading.value = false
  }
}

async function accept(item: SupplyRequest) {
  actionLoading.value = true
  try {
    await supplyApi.accept(item.id, supplierScope.value)
    ElMessage.success(`已接单「${item.ingredient_name}」，请安排备货`)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '接单失败')
  } finally {
    actionLoading.value = false
  }
}

function openShip(item: SupplyRequest) {
  shipTarget.value = item
  shipBatchIds.value = []
  shipForm.carrier = item.carrier || '顺丰冷链'
  shipForm.tracking_no = item.tracking_no || `SF${Date.now().toString().slice(-10)}`
  shipForm.estimated_arrival_at = toInputValue(item.estimated_arrival_at) || defaultShipAt()
  shipForm.batch_no = item.batch_no
  shipForm.note = item.shipping_note || ''
  shipOpen.value = true
}

async function submitShip() {
  if (!shipForm.carrier.trim()) {
    ElMessage.warning('请填写物流公司')
    return
  }
  if (!shipForm.tracking_no.trim()) {
    ElMessage.warning('请填写物流单号')
    return
  }
  shipping.value = true
  try {
    const payload = {
      carrier: shipForm.carrier.trim(),
      tracking_no: shipForm.tracking_no.trim(),
      estimated_arrival_at: toIso(shipForm.estimated_arrival_at) || '',
      batch_no: shipForm.batch_no.trim(),
      note: shipForm.note.trim(),
    }
    if (shipBatchIds.value.length) {
      const result = await supplyApi.batchShip(
        { request_ids: shipBatchIds.value, ...payload },
        supplierScope.value,
      )
      const message = batchResultMessage(result.count, result.failed, '批量发货')
      if (result.failed.length) ElMessage.warning(message)
      else ElMessage.success(message)
    } else if (shipTarget.value) {
      await supplyApi.ship(shipTarget.value.id, payload, supplierScope.value)
      ElMessage.success('已发货，物流与批次信息已同步门店')
    }
    shipOpen.value = false
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '发货失败')
  } finally {
    shipping.value = false
  }
}

async function batchShipGroup(group: SupplierGroup) {
  const ids = group.requests.filter((item) => item.status === 'allocating').map((item) => item.id)
  if (!ids.length) return
  shipTarget.value = null
  shipBatchIds.value = ids
  shipForm.carrier = '顺丰冷链'
  shipForm.tracking_no = `SF${Date.now().toString().slice(-10)}`
  shipForm.estimated_arrival_at = defaultShipAt()
  shipForm.batch_no = group.requests.find((item) => item.batch_no)?.batch_no || ''
  shipForm.note = ''
  shipOpen.value = true
}

function openSubstituteAllocate(group: SupplierGroup) {
  const target = group.requests.find(
    (item) => item.status === 'accepted' || item.status === 'pending',
  )
  if (target) openAllocate(target)
}

function expiryText(days?: number | null): string {
  if (days === null || days === undefined) return '效期未登记'
  if (days < 0) return '已过期'
  if (days === 0) return '今日到期'
  return `${days} 天到期`
}

function openTrace(item: SupplyRequest, group: SupplierGroup) {
  traceRefs.value = item.knowledge_refs?.length
    ? item.knowledge_refs
    : groupKnowledgeRefs(group)
  traceTitle.value = `${item.ingredient_name} · 批次溯源`
  traceSubtitle.value = `${item.store_name} · ${item.request_no}${item.substitute_name ? ` · 替代 ${item.substitute_name}` : ''}`
  traceBatchNo.value = item.batch_no
  traceBatchExpiry.value = item.batch_expiry_at || null
  traceOrigin.value = item.trace_origin
  traceCode.value = item.trace_code
  traceOpen.value = true
}

function groupInventory(group: SupplierGroup): SupplyInventory[] {
  return inventory.value.filter(
    (row) =>
      row.ingredient_name === group.ingredient_name &&
      row.unit === group.unit &&
      row.available_quantity > 0,
  )
}

function openExpiryDialog(group: SupplierGroup) {
  expiryGroup.value = group
  expiryRows.value = groupInventory(group).map((row) => ({
    inventory: row,
    expiry_input: toInputValue(row.expiry_at),
  }))
  expiryOpen.value = true
}

function rowExpiryState(value: string): { label: string; near: boolean } {
  if (!value) return { label: '未设置', near: false }
  const target = new Date(value)
  if (Number.isNaN(target.getTime())) return { label: '日期无效', near: false }
  const days = Math.floor((target.getTime() - Date.now()) / 86400000)
  if (days < 0) return { label: '已过期', near: true }
  if (days === 0) return { label: '今日到期', near: true }
  if (days <= 3) return { label: `${days} 天到期 · 临期`, near: true }
  return { label: `${days} 天到期`, near: false }
}

async function saveExpiry() {
  if (!expiryRows.value.length) return
  expirySaving.value = true
  try {
    await Promise.all(
      expiryRows.value.map((row) =>
        supplyApi.updateInventoryExpiry(
          row.inventory.id,
          row.expiry_input ? toIso(row.expiry_input) : null,
          supplierScope.value,
        ),
      ),
    )
    ElMessage.success('批次到期日已更新，临期批次将优先分配')
    expiryOpen.value = false
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '更新批次效期失败')
  } finally {
    expirySaving.value = false
  }
}

function openGroupTrace(group: SupplierGroup) {
  traceRefs.value = groupKnowledgeRefs(group)
  traceTitle.value = `${group.ingredient_name} · AI 配货依据`
  traceSubtitle.value = `${group.category_label} · 临期优先 / 同分类替代 / 历史消耗`
  traceBatchNo.value = ''
  traceBatchExpiry.value = null
  traceOrigin.value = ''
  traceCode.value = ''
  traceOpen.value = true
}

function openNearExpiryTrace() {
  const nearGroup = (aiInsights.value?.groups || []).find((group) => group.near_expiry_quantity > 0)
  const firstBatch = nearGroup?.near_expiry_batches[0]
  traceRefs.value = nearGroup?.knowledge_refs || aiInsights.value?.knowledge_sources || []
  traceTitle.value = firstBatch
    ? `${firstBatch.ingredient_name} · 临期批次优先`
    : '临期批次优先消耗'
  traceSubtitle.value = firstBatch
    ? `${firstBatch.store_name} · 批次 ${firstBatch.batch_no} · 还有 ${firstBatch.days_to_expiry} 天到期`
    : aiInsights.value?.insights.find((insight) => insight.key === 'near_expiry')?.text ||
      '按先进先出优先分配临期批次，减少损耗。'
  traceBatchNo.value = firstBatch?.batch_no || ''
  traceBatchExpiry.value = firstBatch?.expiry_at || null
  traceOrigin.value = ''
  traceCode.value = ''
  traceOpen.value = true
}

function handleInsight(insight: SupplyAiInsight) {
  if (insight.key === 'urgent') {
    urgencyFilter.value = 'urgent'
    statusFilter.value = 'pending'
    query.value = ''
    return
  }
  if (insight.key === 'gap') {
    urgencyFilter.value = 'all'
    statusFilter.value = 'pending'
    const firstKey = insight.group_keys[0]
    query.value = firstKey ? firstKey.split('::')[0] : ''
    return
  }
  if (insight.key === 'near_expiry') {
    openNearExpiryTrace()
    return
  }
}

const aiContextLabel = computed(() => {
  const context = aiInsights.value?.context
  if (!context) return ''
  return `${context.date} ${context.weekday} · ${context.weather} · ${context.festival} · 场景因子`
})
</script>

<template>
  <div id="supply-supplier-workspace" class="supplier-panel">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">ORDER & FULFILLMENT WORKBENCH · 02</span>
        <h2>接单与配货</h2>
        <p>
          唯一订单动作工作台：按食材聚合、按门店展开，完成确认接单、批量接单、确认配货与批量发货。
          状态数量与概览、门店端、总部端同源。
        </p>
        <p class="today-unit-line">
          今日新增 {{ todayRequests.length }} 单 · {{ todayUnitCount }} 种单位
          <template v-if="todayUnitSummary">（{{ todayUnitSummary }}）</template>
          ；不做 kg 与袋直接相加。
        </p>
      </div>
      <div class="head-actions">
        <span class="scope-badge">本网络口径 · {{ boundStoreLabel }}</span>
        <span class="sync-line"><i class="live-dot" />自动同步 · {{ syncLabel }}</span>
        <button type="button" class="sync-btn" :disabled="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>
          刷新
        </button>
        <el-button
          type="primary"
          class="batch-btn"
          :loading="actionLoading"
          :disabled="!batchNormalRequests.length"
          @click="batchAllocateNormal"
        >
          <el-icon><Finished /></el-icon>
          批量确认接单
          <span v-if="batchNormalRequests.length" class="batch-count">{{ batchNormalRequests.length }}</span>
        </el-button>
      </div>
    </header>

    <div v-if="!props.dashboard" class="panel-skeleton">
      <el-skeleton :rows="6" animated />
    </div>

    <template v-else>
      <section class="supplier-network-strip" aria-label="供货网络范围">
        <span class="network-label"><el-icon><Connection /></el-icon>接单与配货 · 绑定网络</span>
        <strong>
          {{
            props.dashboard?.scope?.supplier_name ||
            supplierCollaboration?.network_name ||
            supplierCollaboration?.name ||
            '待绑定供货网络'
          }}
        </strong>
        <span class="network-meta">{{ props.dashboard?.stores?.length ?? 0 }} 家绑定门店</span>
        <span class="network-meta">{{ inventory.length }} 条网络库存</span>
        <span class="network-meta">仅本网络需求与批次可见</span>
      </section>

      <section class="supplier-kpis" aria-label="供货商关键指标">
        <article v-for="kpi in kpis" :key="kpi.key" class="supplier-kpi" :class="`tone-${kpi.tone}`">
          <span class="kpi-label">{{ kpi.label }}</span>
          <strong>{{ kpi.value }}</strong>
          <small>{{ kpi.hint }}</small>
          <i class="kpi-mark" />
        </article>
      </section>

      <section v-if="aiCards.length" class="ai-insight-section" aria-label="AI 今日洞察">
        <div class="ai-insight-head">
          <div>
            <span class="ai-insight-kicker"><el-icon><MagicStick /></el-icon> AI 今日洞察</span>
            <h3>先看风险，再安排配货</h3>
          </div>
          <span class="ai-context">{{ aiContextLabel }}</span>
        </div>
        <div class="ai-insight-grid">
          <button
            v-for="insight in aiCards"
            :key="insight.key"
            type="button"
            class="ai-insight-card"
            :class="`tone-${insight.tone}`"
            @click="handleInsight(insight)"
          >
            <span class="ai-card-top">
              <span class="ai-card-icon"><el-icon><MagicStick /></el-icon></span>
              <span class="ai-card-title">{{ insight.title }}</span>
              <strong>{{ insight.value }}</strong>
            </span>
            <p>{{ insight.text }}</p>
            <span class="ai-card-action">
              {{ insight.key === 'near_expiry' ? '查看引用' : '筛选相关需求' }}
              <el-icon><ArrowRight /></el-icon>
            </span>
          </button>
        </div>
      </section>

      <section class="filter-card">
        <div class="filter-urgency">
          <span class="filter-label">紧急程度</span>
          <button
            v-for="item in URGENCY_TABS"
            :key="item.key"
            type="button"
            class="filter-pill"
            :class="{ active: urgencyFilter === item.key }"
            @click="urgencyFilter = item.key"
          >
            {{ item.label }}
          </button>
        </div>
        <div class="status-tabs" role="tablist" aria-label="按状态筛选供货需求">
          <button
            v-for="tab in statusTabs"
            :key="tab.key"
            type="button"
            role="tab"
            class="status-tab"
            :class="{ active: statusFilter === tab.key }"
            :aria-selected="statusFilter === tab.key"
            @click="statusFilter = tab.key"
          >
            {{ tab.label }}
            <em>{{ tab.count }}</em>
          </button>
        </div>
        <el-input v-model="query" class="search-input" placeholder="搜索食材 / 门店 / 单号" clearable>
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
      </section>

      <section v-if="groups.length" class="group-list">
        <article
          v-for="(group, index) in groups"
          :key="group.key"
          class="supply-group"
          :class="{ 'is-urgent': group.urgent_count > 0, 'is-shortage': group.gap > 0 }"
        >
          <header class="group-head">
            <div class="group-identity">
              <span class="group-index">{{ String(index + 1).padStart(2, '0') }}</span>
              <div class="ingredient-avatar" :class="`category-${group.category}`">
                {{ group.ingredient_name.slice(0, 1) }}
              </div>
              <div class="group-title">
                <div class="group-name-line">
                  <h3>{{ group.ingredient_name }}</h3>
                  <span v-if="group.urgent_count" class="urgent-badge">加急 {{ group.urgent_count }}</span>
                  <span v-if="groupNearExpiry(group) > 0" class="expiry-badge">
                    临期优先 {{ formatQty(groupNearExpiry(group), group.unit) }}
                  </span>
                  <span v-if="group.gap > 0" class="shortage-badge">缺口预警</span>
                  <span v-else class="stock-badge">库存可覆盖</span>
                </div>
                <p>{{ group.category_label }} · {{ groupStatusSummary(group) }}</p>
              </div>
            </div>

            <div class="group-metrics">
              <div>
                <span>总需求</span>
                <b>{{ formatQty(group.total_quantity, group.unit) }}</b>
              </div>
              <div>
                <span>可供库存</span>
                <b>{{ formatQty(group.stock, group.unit) }}</b>
              </div>
              <div :class="{ danger: group.gap > 0 }">
                <span>缺口</span>
                <b>{{ formatQty(group.gap, group.unit) }}</b>
              </div>
              <div class="suggested">
                <span>
                  <el-icon><MagicStick /></el-icon>
                  {{ group.gap > 0 ? 'AI 替代补货量' : 'AI 建议配货量' }}
                </span>
                <b v-if="group.gap > 0 && groupSubstituteFill(group) > 0">
                  {{ formatQty(groupSubstituteFill(group), group.unit) }}
                </b>
                <b v-else-if="group.gap > 0" class="danger">待跨仓调拨</b>
                <b v-else>{{ group.pending_count ? formatQty(groupSuggested(group), group.unit) : '—' }}</b>
                <small v-if="group.gap > 0 && groupSubstituteFill(group) > 0" class="suggested-note">
                  用「{{ alternativeFor(group.ingredient_name)?.name }}」替代 · 与 AI 洞察同口径
                </small>
                <small v-else-if="aiFor(group)" class="suggested-note">
                  覆盖 {{ aiFor(group)?.coverage_days }} 天 · 已计入天气与节日
                </small>
              </div>
            </div>

            <div class="group-actions">
              <el-button
                v-if="groupInventory(group).length"
                size="small"
                class="expiry-btn"
                @click="openExpiryDialog(group)"
              >
                <el-icon><Clock /></el-icon>
                临期标记
              </el-button>
              <el-button
                v-if="group.pending_count"
                size="small"
                type="primary"
                plain
                :loading="actionLoading"
                @click="
                  group.normal_pending.some((item) => item.status === 'pending')
                    ? batchAllocateGroup(group)
                    : openSubstituteAllocate(group)
                "
              >
                {{
                  group.normal_pending.some((item) => item.status === 'pending')
                    ? '批量接单'
                    : '确认配货'
                }}
              </el-button>
              <el-button
                v-if="group.gap > 0 && group.pending_count"
                size="small"
                class="substitute-btn"
                @click="openSubstituteAllocate(group)"
              >
                替代配货
              </el-button>
              <el-button
                v-if="canShipGroup(group)"
                size="small"
                :loading="actionLoading"
                @click="batchShipGroup(group)"
              >
                一键发货
              </el-button>
            </div>
          </header>

          <div class="ai-advice">
            <span class="ai-label"><el-icon><MagicStick /></el-icon>AI 配货建议</span>
            <p>{{ groupAdvice(group) }}</p>
            <div v-if="groupFactors(group).length" class="ai-factor-line">
              <span v-for="factor in groupFactors(group)" :key="factor.label" class="ai-factor">
                {{ factor.label }} <b>{{ factor.value }}</b>
                <em>{{ factor.impact }}</em>
              </span>
            </div>
            <div v-if="groupKnowledgeRefs(group).length" class="knowledge-line">
              <span>知识引用</span>
              <button
                v-for="ref in groupKnowledgeRefs(group).slice(0, 2)"
                :key="ref.slug"
                type="button"
                class="knowledge-chip"
                :title="ref.source_name"
                @click="openGroupTrace(group)"
              >
                <el-icon><Document /></el-icon>
                {{ ref.title }}
              </button>
              <button type="button" class="knowledge-more" @click="openGroupTrace(group)">查看全部 →</button>
            </div>
            <div v-if="groupAlternatives(group).length && group.gap > 0" class="alternative-line">
              <span>替代推荐</span>
              <button
                v-for="alt in groupAlternatives(group).slice(0, 3)"
                :key="alt.name"
                type="button"
                class="alternative-chip"
                @click="openSubstituteAllocate(group)"
              >
                {{ alt.name }} · {{ alt.available > 0 ? `可补 ${formatQty(alt.available, alt.unit)}` : '暂无库存' }}
              </button>
              <span v-if="aiFor(group)?.substitute" class="substitute-reason">
                推荐理由：{{ aiFor(group)?.substitute?.reason }}
              </span>
            </div>
          </div>

          <details class="store-details" :open="group.pending_count > 0 || group.urgent_count > 0">
            <summary>
              <span>各门店明细</span>
              <span class="detail-count">{{ group.requests.length }} 条</span>
              <span class="detail-hint">展开 / 收起</span>
            </summary>
            <div class="store-list">
              <div class="store-list-head">
                <span>门店 / 单号</span>
                <span>要货</span>
                <span>期望到货</span>
                <span>紧急程度</span>
                <span>状态</span>
                <span>供方配货</span>
                <span>操作</span>
              </div>
              <div
                v-for="item in group.requests"
                :key="item.id"
                class="store-row"
                :class="{ urgent: item.urgency === 'urgent' }"
              >
                <div class="store-cell store-id" data-label="门店 / 单号">
                  <b>{{ item.store_name }}</b>
                  <small class="mono">{{ item.request_no }} · {{ relativeTime(item.created_at) }}</small>
                </div>
                <div class="store-cell store-qty" data-label="要货">
                  <b>{{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}</b>
                </div>
                <div class="store-cell" data-label="期望到货">
                  <b>{{ formatDateTime(item.expected_at) }}</b>
                  <small>{{ item.note || '无备注' }}</small>
                </div>
                <div class="store-cell" data-label="紧急程度">
                  <span class="urgency-pill" :class="item.urgency">{{ item.urgency === 'urgent' ? '加急' : '普通' }}</span>
                </div>
                <div class="store-cell" data-label="状态">
                  <span class="supply-status-pill" :class="statusTone(item.status)">
                    <i />{{ item.status_label }}
                  </span>
                </div>
                <div class="store-cell store-supplier" data-label="供方配货">
                  <template v-if="item.supplier_quantity !== null">
                    <b>
                      {{
                        supplyQuantityLabel(
                          item.supplier_quantity,
                          item.unit,
                          item.allocated_standard_quantity || item.standard_quantity,
                          item.standard_unit,
                        )
                      }}
                    </b>
                    <small>{{ item.batch_no || '批次待生成' }}</small>
                    <span v-if="item.near_expiry" class="row-expiry-badge">
                      {{ expiryText(item.days_to_expiry) }} · 优先
                    </span>
                    <button
                      v-if="item.batch_no"
                      type="button"
                      class="trace-link"
                      @click="openTrace(item, group)"
                    >
                      批次溯源 · 引用
                    </button>
                  </template>
                  <span v-else class="muted-cell">待供方确认</span>
                </div>
                <div class="store-cell store-actions" data-label="操作">
                  <button v-if="item.status === 'pending'" type="button" class="text-action primary" @click="accept(item)">
                    确认接单
                  </button>
                  <button v-else-if="item.status === 'accepted'" type="button" class="text-action primary" @click="openAllocate(item)">
                    配货
                  </button>
                  <button v-else-if="item.status === 'allocating'" type="button" class="text-action primary" @click="openShip(item)">
                    发货
                  </button>
                  <span v-else-if="item.status === 'shipped'" class="muted-cell">等待签收</span>
                  <span v-else class="muted-cell success">已完成</span>
                </div>
              </div>
            </div>
          </details>
        </article>
      </section>

      <div v-else class="group-empty">
        <el-icon><Document /></el-icon>
        <b>当前筛选下没有供货需求</b>
        <span>调整紧急程度或状态筛选，或等待门店提交新的要货需求。</span>
      </div>
    </template>

    <el-dialog v-model="allocateOpen" width="620px" class="supply-dialog" :close-on-click-modal="false" destroy-on-close>
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><SetUp /></el-icon></span>
          <div>
            <span class="section-kicker">SUPPLIER ALLOCATION</span>
            <h3>确认配货与发货批次</h3>
          </div>
        </div>
      </template>
      <div v-if="allocateTarget" class="allocate-summary">
        <div>
          <span>{{ allocateTarget.store_name }} · {{ allocateTarget.request_no }}</span>
          <b>{{ allocateTarget.ingredient_name }}</b>
          <small>
            要货
            {{
              supplyQuantityLabel(
                allocateTarget.quantity,
                allocateTarget.unit,
                allocateTarget.standard_quantity,
                allocateTarget.standard_unit,
              )
            }}
            · 期望 {{ formatDateTime(allocateTarget.expected_at) }}
          </small>
        </div>
        <span class="supply-status-pill" :class="statusTone(allocateTarget.status)">
          <i />{{ allocateTarget.status_label }}
        </span>
      </div>
      <div v-if="allocateNearExpiry > 0" class="dialog-alert near-expiry-alert">
        <el-icon><Clock /></el-icon>
        <span>
          该食材有 <b>{{ formatQty(allocateNearExpiry, 'kg') }}</b> 临期库存（标准量）；
          系统会按到期日升序优先锁定临期批次，并在配货记录中带出该批次到期日与知识引用。
        </span>
      </div>
      <div
        v-if="allocateTarget && allocateAlternatives.length && (allocateTarget.stock_status === 'shortage' || allocateTarget.substitute_name)"
        class="dialog-alert"
      >
        <el-icon><WarningFilled /></el-icon>
        <span>
          缺货时可使用替代食材：
          <b>{{ allocateAlternatives.map((alt) => alt.name).join(' / ') }}</b>。
          填写替代食材后，系统按替代品库存锁定批次。
        </span>
      </div>
      <el-form label-position="top" class="supply-form">
        <div class="form-grid">
          <el-form-item label="供货商配货量">
            <el-input-number
              v-model="allocateForm.supplier_quantity"
              :min="0.5"
              :max="allocateTarget?.quantity || undefined"
              :step="1"
              :precision="1"
              controls-position="right"
            />
            <small v-if="allocateTarget && allocateTarget.unit !== 'kg'" class="allocate-conversion">
              约 {{ allocateStandardQuantity }}kg 标准量，入库与批次按此计量
            </small>
          </el-form-item>
          <el-form-item label="配货单位">
            <el-input :model-value="allocateTarget?.unit || 'kg'" disabled />
          </el-form-item>
          <el-form-item label="替代食材（缺货时填写）">
            <el-input v-model="allocateForm.substitute_name" placeholder="如：龙利鱼柳 / 油菜" maxlength="40" />
          </el-form-item>
          <el-form-item label="预计发货时间">
            <el-date-picker
              v-model="allocateForm.expected_ship_at"
              type="datetime"
              format="YYYY-MM-DD HH:mm"
              value-format="YYYY-MM-DDTHH:mm:ss"
              class="full-width"
            />
          </el-form-item>
          <el-form-item label="批次号">
            <el-input v-model="allocateForm.batch_no" maxlength="60" />
          </el-form-item>
          <el-form-item label="溯源产地 / 基地">
            <el-input v-model="allocateForm.trace_origin" maxlength="100" />
          </el-form-item>
          <el-form-item label="溯源编码" class="form-span-2">
            <el-input v-model="allocateForm.trace_code" maxlength="80" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="allocateOpen = false">取消</el-button>
        <el-button type="primary" :loading="allocating" @click="submitAllocate">确认配货</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="shipOpen" width="620px" class="supply-dialog" :close-on-click-modal="false" destroy-on-close>
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><Van /></el-icon></span>
          <div>
            <h3>发货 · 物流与批次</h3>
            <p>
              {{
                shipBatchIds.length
                  ? `批量发货 ${shipBatchIds.length} 条备货单`
                  : `${shipTarget?.store_name || ''} · ${shipTarget?.ingredient_name || ''}`
              }}
            </p>
          </div>
        </div>
      </template>
      <el-form label-position="top" class="supply-form ship-form">
        <div class="form-grid">
          <el-form-item label="物流公司" required>
            <el-input v-model="shipForm.carrier" placeholder="如 顺丰冷链 / 京东冷链" />
          </el-form-item>
          <el-form-item label="物流单号" required>
            <el-input v-model="shipForm.tracking_no" placeholder="填写可追踪的运单号" />
          </el-form-item>
          <el-form-item label="预计到达时间">
            <el-date-picker
              v-model="shipForm.estimated_arrival_at"
              type="datetime"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选择预计到店时间"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="批次号">
            <el-input v-model="shipForm.batch_no" placeholder="沿用配货批次或重新指定" />
          </el-form-item>
        </div>
        <el-form-item label="物流备注">
          <el-input
            v-model="shipForm.note"
            type="textarea"
            :rows="3"
            maxlength="300"
            show-word-limit
            placeholder="如 全程 0-4℃ 冷链、到店核对批次与温度记录"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="shipOpen = false">取消</el-button>
        <el-button type="primary" :loading="shipping" @click="submitShip">
          确认发货并同步门店
        </el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="expiryOpen" width="620px" class="supply-dialog" :close-on-click-modal="false" destroy-on-close>
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><Clock /></el-icon></span>
          <div>
            <span class="section-kicker">BATCH FRESHNESS</span>
            <h3>标记临期批次 · {{ expiryGroup?.ingredient_name }}</h3>
          </div>
        </div>
      </template>
      <p class="expiry-tip">
        设置每个批次的到期日；系统以 3 天为临期阈值，自动在供货商端和门店端提示，
        配货时按到期日从近到远优先锁定批次。
      </p>
      <div class="expiry-list">
        <div v-for="row in expiryRows" :key="row.inventory.id" class="expiry-row">
          <div class="expiry-row-main">
            <b>{{ row.inventory.batch_no || '未登记批次' }}</b>
            <small>
              {{ row.inventory.store_name }} · 可供 {{ formatQty(row.inventory.available_quantity, row.inventory.unit) }}
            </small>
          </div>
          <el-date-picker
            v-model="row.expiry_input"
            type="datetime"
            format="YYYY-MM-DD HH:mm"
            value-format="YYYY-MM-DDTHH:mm:ss"
            placeholder="选择到期时间"
            class="expiry-picker"
          />
          <span
            v-if="row.expiry_input"
            class="expiry-state"
            :class="{ near: rowExpiryState(row.expiry_input).near }"
          >
            {{ rowExpiryState(row.expiry_input).label }}
          </span>
        </div>
        <el-empty v-if="!expiryRows.length" description="该食材暂无可标记库存" :image-size="64" />
      </div>
      <template #footer>
        <el-button @click="expiryOpen = false">取消</el-button>
        <el-button type="primary" :loading="expirySaving" :disabled="!expiryRows.length" @click="saveExpiry">
          保存批次效期
        </el-button>
      </template>
    </el-dialog>

    <SupplyTraceDrawer
      v-model="traceOpen"
      :title="traceTitle"
      :subtitle="traceSubtitle"
      :refs="traceRefs"
      :batch-no="traceBatchNo"
      :batch-expiry="traceBatchExpiry"
      :trace-origin="traceOrigin"
      :trace-code="traceCode"
    />
  </div>
</template>

<style scoped>
.supplier-panel {
  display: flex;
  flex-direction: column;
  gap: 15px;
  margin-top: 16px;
  color: var(--supply-ink, #142b25);
}

.section-kicker {
  color: #0f7b6c;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

:global(.supply-dialog) { max-width: 92vw; }
:global(.supply-dialog .el-dialog__body) { padding-top: 5px; }

.dialog-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.dialog-icon {
  display: grid;
  width: 38px;
  height: 38px;
  place-items: center;
  border-radius: 10px;
  background: #e7f5f0;
  color: #0f7b6c;
  font-size: 17px;
}

.dialog-heading h3 {
  margin: 3px 0 0;
  color: #1d372e;
  font-size: 16px;
  font-weight: 750;
}

.dialog-alert {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-bottom: 13px;
  padding: 9px 11px;
  border: 1px solid #f0dfc8;
  border-radius: 9px;
  background: #fffbf4;
  color: #896c48;
  font-size: 11px;
  line-height: 1.6;
}

.dialog-alert .el-icon { flex-shrink: 0; margin-top: 2px; color: #b7813c; }
.dialog-alert b { color: #9a6227; }
.dialog-alert.near-expiry-alert {
  border-color: #cbe6da;
  background: #f1fbf6;
  color: #4f7566;
}
.dialog-alert.near-expiry-alert .el-icon { color: #17816a; }
.dialog-alert.near-expiry-alert b { color: #0f7b6c; }

.supply-form .form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 13px;
}

.supply-form .form-grid :deep(.el-form-item) { margin-bottom: 11px; }
.supply-form .form-grid :deep(.el-input-number) { width: 100%; }
.supply-form .form-span-2 { grid-column: 1 / -1; }
.full-width { width: 100%; }

@media (max-width: 700px) {
  :global(.supply-dialog) { width: 92vw !important; }
  .supply-form .form-grid { grid-template-columns: 1fr; }
  .supply-form .form-span-2 { grid-column: auto; }
}

.panel-intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 2px 2px 0;
}

.panel-intro h2 {
  margin: 4px 0 5px;
  color: var(--supply-ink, #142b25);
  font-size: 23px;
  font-weight: 750;
  letter-spacing: -0.02em;
}

.panel-intro p {
  margin: 0;
  color: var(--supply-muted, #71827b);
  font-size: 13px;
  line-height: 1.65;
}

.today-unit-line {
  margin-top: 5px !important;
  color: #527360 !important;
  font-size: 10px !important;
  font-weight: 600;
}

.head-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}

.scope-badge {
  padding: 3px 8px;
  border: 1px solid #d9e9df;
  border-radius: 999px;
  background: #f3faf6;
  color: #4f7d68;
  font-size: 9px;
  font-weight: 650;
  white-space: nowrap;
}

.sync-line {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--supply-muted, #71827b);
  font-size: 11.5px;
  white-space: nowrap;
}

.live-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #19a974;
  box-shadow: 0 0 0 4px rgba(25, 169, 116, 0.12);
}

.sync-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 9px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 8px;
  background: #fff;
  color: var(--supply-mint, #0f7b6c);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.sync-btn:disabled { opacity: 0.55; cursor: wait; }

.batch-btn { display: inline-flex; align-items: center; gap: 5px; }
.batch-count {
  display: inline-grid;
  min-width: 17px;
  height: 17px;
  margin-left: 2px;
  place-items: center;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.2);
  font-size: 10px;
}

.supplier-network-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 13px;
  padding: 10px 14px;
  border: 1px solid #cfe7da;
  border-radius: 12px;
  color: #4d6b5a;
  background: #f5fcf8;
  font-size: 9px;
}

.supplier-network-strip .network-label { display: inline-flex; align-items: center; gap: 4px; color: #7e9688; }
.supplier-network-strip strong { color: #1b5f45; font-size: 12px; }
.supplier-network-strip .network-meta { padding: 2px 6px; border-radius: 999px; background: #e8f5ee; color: #4d7560; }

.supplier-kpis {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 11px;
}

.supplier-kpi {
  position: relative;
  min-height: 112px;
  overflow: hidden;
  padding: 16px 17px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 15px;
  background: #fff;
  box-shadow: 0 10px 28px rgba(20, 43, 37, 0.04);
}

.supplier-kpi.tone-green {
  border-color: transparent;
  background: linear-gradient(140deg, #123d32 0%, #0f5e4d 100%);
  color: #f3fbf7;
}

.kpi-label {
  display: block;
  color: inherit;
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  opacity: 0.72;
}

.supplier-kpi strong {
  display: block;
  margin: 10px 0 4px;
  color: var(--supply-ink, #142b25);
  font-size: 28px;
  line-height: 1;
  letter-spacing: -0.04em;
}

.supplier-kpi.tone-green strong { color: #f7fffb; }
.supplier-kpi.tone-amber strong { color: #a56c18; }
.supplier-kpi.tone-blue strong { color: #2f6ca8; }
.supplier-kpi.tone-red strong { color: #b1553c; }
.supplier-kpi.tone-indigo strong { color: #4e5caf; }

.supplier-kpi small {
  display: block;
  overflow: hidden;
  color: var(--supply-muted, #71827b);
  font-size: 10.5px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.supplier-kpi.tone-green small { color: rgba(235, 255, 247, 0.68); }

.kpi-mark {
  position: absolute;
  right: -20px;
  bottom: -35px;
  width: 90px;
  height: 90px;
  border: 1px solid rgba(15, 123, 108, 0.12);
  border-radius: 50%;
  box-shadow: 0 0 0 14px rgba(15, 123, 108, 0.035);
}

.supplier-kpi.tone-green .kpi-mark {
  border-color: rgba(255, 255, 255, 0.13);
  box-shadow: 0 0 0 14px rgba(255, 255, 255, 0.04);
}

.ai-insight-section {
  padding: 14px;
  border: 1px solid #d8e9df;
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0, rgba(64, 168, 132, 0.13), transparent 38%),
    linear-gradient(135deg, #f4fbf7, #fff);
}
.ai-insight-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.ai-insight-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #0f7b6c;
  font-size: 9.5px;
  font-weight: 800;
  letter-spacing: 0.1em;
}
.ai-insight-head h3 {
  margin: 4px 0 0;
  color: #1d3a30;
  font-size: 14px;
  font-weight: 750;
}
.ai-context {
  color: #81958b;
  font-size: 10px;
  line-height: 1.5;
  text-align: right;
}
.ai-insight-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}
.ai-insight-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6px;
  padding: 11px 12px;
  border: 1px solid #e0ebe5;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.86);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
}
.ai-insight-card:hover {
  transform: translateY(-1px);
  border-color: #b9d9cb;
  box-shadow: 0 8px 20px rgba(24, 91, 70, 0.08);
}
.ai-insight-card.tone-danger { border-left: 3px solid #c77b43; }
.ai-insight-card.tone-amber { border-left: 3px solid #d5a13c; }
.ai-insight-card.tone-teal { border-left: 3px solid #2c9c83; }
.ai-card-top {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}
.ai-card-icon {
  display: inline-grid;
  width: 21px;
  height: 21px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 6px;
  background: #eaf6f0;
  color: #0f7b6c;
  font-size: 11px;
}
.ai-card-title {
  overflow: hidden;
  color: #4b6459;
  font-size: 10.5px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ai-card-top strong {
  margin-left: auto;
  color: #1c3d32;
  font-size: 14px;
  font-weight: 780;
  white-space: nowrap;
}
.ai-insight-card p {
  display: -webkit-box;
  overflow: hidden;
  margin: 0;
  color: #71847a;
  font-size: 10.5px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}
.ai-card-action {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin-top: auto;
  color: #0f7b6c;
  font-size: 9.5px;
  font-weight: 700;
}

.filter-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 14px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 13px;
  background: #fff;
}

.filter-urgency {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  gap: 3px;
}

.filter-label {
  margin-right: 5px;
  color: #8b9992;
  font-size: 10.5px;
  font-weight: 700;
}

.filter-pill {
  padding: 5px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #7c8a83;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.filter-pill:hover { background: #f3f9f6; color: #0f7b6c; }
.filter-pill.active { background: #e7f5f0; color: #0f7b6c; font-weight: 700; }

.status-tabs {
  display: flex;
  align-items: center;
  flex: 1;
  gap: 2px;
  overflow-x: auto;
  scrollbar-width: none;
}

.status-tabs::-webkit-scrollbar { display: none; }

.status-tab {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  padding: 6px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #7c8a83;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.status-tab:hover { background: #f3f9f6; color: #0f7b6c; }
.status-tab.active { background: #e7f5f0; color: #0f7b6c; font-weight: 700; }
.status-tab em {
  padding: 1px 4px;
  border-radius: 999px;
  background: rgba(15, 123, 108, 0.08);
  font-size: 9.5px;
  font-style: normal;
}

.search-input { width: 210px; flex-shrink: 0; }

.group-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.supply-group {
  overflow: hidden;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 12px 32px rgba(20, 43, 37, 0.045);
}

.supply-group.is-urgent {
  border-color: #f0d2b0;
  box-shadow: 0 12px 30px rgba(173, 102, 35, 0.07);
}

.supply-group.is-shortage { border-left: 3px solid #c77b43; }

.group-head {
  display: grid;
  grid-template-columns: minmax(280px, 1.25fr) minmax(380px, 1.5fr) auto;
  align-items: center;
  gap: 16px;
  padding: 16px 19px;
}

.supply-group.is-urgent .group-head { background: linear-gradient(100deg, #fffdf8, #fff); }

.group-identity {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}

.group-index {
  color: #a7b4ad;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10px;
  font-weight: 700;
}

.ingredient-avatar {
  display: grid;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  place-items: center;
  border-radius: 12px;
  background: #e9f6f0;
  color: #0f7b6c;
  font-size: 17px;
  font-weight: 750;
}

.ingredient-avatar.category-seafood { background: #eaf2fa; color: #3471a6; }
.ingredient-avatar.category-meat { background: #faeee9; color: #b45f42; }
.ingredient-avatar.category-egg_dairy { background: #fff7e7; color: #aa781e; }
.ingredient-avatar.category-staple { background: #f4efe4; color: #8c6c34; }

.group-title { min-width: 0; }
.group-name-line { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
.group-name-line h3 {
  margin: 0;
  color: var(--supply-ink, #142b25);
  font-size: 16px;
  font-weight: 750;
}

.group-title p {
  overflow: hidden;
  margin: 3px 0 0;
  color: #899790;
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.urgent-badge,
.shortage-badge,
.stock-badge,
.expiry-badge {
  padding: 2px 5px;
  border-radius: 4px;
  font-size: 9.5px;
  font-weight: 700;
}

.urgent-badge { background: #fff0df; color: #b56a1f; }
.shortage-badge { background: #fdf0e6; color: #b4653c; }
.stock-badge { background: #eaf8f0; color: #19845c; }
.expiry-badge { background: #e8f7f3; color: #157963; border: 1px dashed #b7ded2; }

.group-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 6px;
}

.group-metrics > div {
  min-width: 0;
  padding: 7px 9px;
  border-left: 1px solid #eef3f0;
}

.group-metrics span {
  display: flex;
  align-items: center;
  gap: 3px;
  overflow: hidden;
  color: #91a098;
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-metrics b {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  color: #2b4239;
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.group-metrics .danger b { color: #b45e37; }
.group-metrics .suggested b { color: #0f7b6c; }
.group-metrics .suggested b.danger { color: #b45e37; }
.suggested-note {
  display: block;
  margin-top: 2px;
  color: #91a29a;
  font-size: 8.5px;
  font-weight: 500;
  white-space: nowrap;
}

.group-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 5px;
}

.substitute-btn {
  border-color: #ebd5bd;
  background: #fffaf3;
  color: #a36b2d;
}
.expiry-btn {
  border-color: #cfe5dc;
  background: #f7fcfa;
  color: #167c69;
}
.expiry-tip {
  margin: 0 0 10px;
  color: #71847a;
  font-size: 11px;
  line-height: 1.6;
}
.expiry-list { display: grid; gap: 7px; max-height: 42vh; overflow-y: auto; }
.expiry-row {
  display: grid;
  grid-template-columns: minmax(120px, 1fr) minmax(170px, 0.95fr) auto;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border: 1px solid #e2ede7;
  border-radius: 9px;
  background: #fbfdfc;
}
.expiry-row-main b { display: block; color: #25453a; font-size: 11.5px; }
.expiry-row-main small { display: block; margin-top: 2px; color: #8fa198; font-size: 9.5px; }
.expiry-picker { width: 100%; }
.expiry-state {
  padding: 2px 5px;
  border-radius: 4px;
  background: #eef5f1;
  color: #678076;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}
.expiry-state.near { background: #fff1dd; color: #a8681d; }

.ai-advice {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 9px 19px;
  border-top: 1px solid #f0f5f2;
  background: #fbfdfc;
}

.ai-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  color: #0f7b6c;
  font-size: 10px;
  font-weight: 750;
}

.ai-advice p {
  flex: 1;
  min-width: 180px;
  margin: 0;
  color: #687a71;
  font-size: 11.5px;
  line-height: 1.55;
}

.ai-factor-line {
  display: flex;
  flex-basis: 100%;
  flex-wrap: wrap;
  gap: 4px 8px;
  padding-top: 3px;
}
.ai-factor {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #f1f8f4;
  color: #81948a;
  font-size: 9px;
}
.ai-factor b { color: #3d6558; font-weight: 700; }
.ai-factor em {
  color: #b1854a;
  font-style: normal;
  font-weight: 600;
}
.knowledge-line {
  display: flex;
  flex-basis: 100%;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}
.knowledge-line > span {
  color: #a1aea7;
  font-size: 9.5px;
}
.knowledge-chip,
.knowledge-more {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 220px;
  overflow: hidden;
  padding: 2px 6px;
  border: 1px solid #dbe9e2;
  border-radius: 4px;
  background: #fff;
  color: #4c7667;
  font: inherit;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.knowledge-chip:hover,
.knowledge-more:hover { border-color: #9bc9b7; color: #0f7b6c; }
.knowledge-more { flex-shrink: 0; border-color: transparent; background: transparent; color: #0f7b6c; }

.alternative-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.alternative-line > span {
  color: #a1aea7;
  font-size: 10px;
}

.alternative-chip {
  padding: 3px 7px;
  border: 1px solid #f0dcc3;
  border-radius: 5px;
  background: #fffaf2;
  color: #a16a2f;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
}

.alternative-chip:hover { border-color: #d8ad78; }
.substitute-reason {
  flex-basis: 100%;
  color: #9b815e;
  font-size: 9.5px;
  line-height: 1.5;
}

.store-details { border-top: 1px solid #eef3f0; }
.store-details summary {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 10px 19px;
  color: #64766d;
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
  list-style: none;
}

.store-details summary::-webkit-details-marker { display: none; }
.store-details summary::before {
  width: 0;
  height: 0;
  border-top: 4px solid transparent;
  border-bottom: 4px solid transparent;
  border-left: 5px solid #8ba099;
  content: '';
  transition: transform 0.18s ease;
}

.store-details[open] summary::before { transform: rotate(90deg); }

.detail-count {
  padding: 1px 5px;
  border-radius: 999px;
  background: #eef5f1;
  color: #6c8076;
  font-size: 9.5px;
}

.detail-hint {
  margin-left: auto;
  color: #a6b2ac;
  font-size: 9.5px;
  font-weight: 400;
}

.store-list { padding: 0 13px 8px; }

.store-list-head,
.store-row {
  display: grid;
  grid-template-columns: minmax(150px, 1.25fr) 76px 112px 70px 90px minmax(110px, 1fr) 90px;
  align-items: center;
  gap: 8px;
  padding: 0 6px;
}

.store-list-head {
  min-height: 29px;
  color: #a1aea7;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.store-row {
  min-height: 52px;
  border-top: 1px solid #f0f4f2;
}

.store-row.urgent { background: #fffdf9; }

.store-cell { min-width: 0; font-size: 11.5px; }
.store-cell b {
  display: block;
  overflow: hidden;
  color: #2b4239;
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-cell small {
  display: block;
  overflow: hidden;
  margin-top: 2px;
  color: #9aa8a1;
  font-size: 9.5px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mono {
  color: #0f7b6c !important;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 9.5px !important;
}

.row-expiry-badge {
  display: inline-block;
  margin-top: 3px;
  padding: 1px 4px;
  border-radius: 3px;
  background: #e8f7f3;
  color: #157963;
  font-size: 8.5px;
  font-weight: 700;
  white-space: nowrap;
}
.trace-link {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #0f7b6c;
  font: inherit;
  font-size: 9px;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.trace-link:hover { text-decoration: underline; }

.urgency-pill {
  display: inline-block;
  min-width: 36px;
  padding: 2px 5px;
  border-radius: 4px;
  background: #f2f6f3;
  color: #6d7f76;
  font-size: 9.5px;
  font-weight: 700;
  text-align: center;
}

.urgency-pill.urgent { background: #fff0df; color: #b3641e; }

.supply-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 6px;
  border-radius: 999px;
  font-size: 9.5px;
  font-weight: 700;
}

.supply-status-pill i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}

.supply-status-pill.tone-pending { background: #fff6e6; color: #a56c18; }
.supply-status-pill.tone-allocating { background: #edf5ff; color: #2f6ca8; }
.supply-status-pill.tone-shipped { background: #eef1ff; color: #4b5caf; }
.supply-status-pill.tone-received { background: #eaf8f0; color: #19845c; }

.muted-cell { color: #9ca9a2; font-size: 10.5px; }
.muted-cell.success { color: #19845c; }

.text-action {
  padding: 0;
  border: 0;
  background: transparent;
  color: #0f7b6c;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}

.text-action:hover { text-decoration: underline; }

.group-empty {
  display: flex;
  min-height: 240px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 17px;
  background: #fff;
  color: #96a39d;
  text-align: center;
}

.group-empty .el-icon { color: #b4c2bb; font-size: 28px; }
.group-empty b { color: #53645c; font-size: 13px; }
.group-empty span { font-size: 11.5px; }

.allocate-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 13px;
  padding: 12px 14px;
  border: 1px solid #e3f0ea;
  border-radius: 11px;
  background: #f6fbf8;
}

.allocate-summary span { display: block; color: #8a9991; font-size: 10.5px; }
.allocate-summary b { display: block; margin: 3px 0; color: #213b32; font-size: 15px; }
.allocate-summary small { color: #8a9991; font-size: 10.5px; }
.allocate-conversion { display: block; margin-top: 4px; color: #2a7357; font-size: 9.5px; font-weight: 600; }

@media (max-width: 1240px) {
  .group-head { grid-template-columns: minmax(260px, 1fr) minmax(320px, 1.2fr); }
  .group-actions { grid-column: 1 / -1; justify-content: flex-start; }
}

@media (max-width: 960px) {
  .panel-intro { align-items: flex-start; flex-direction: column; gap: 9px; }
  .head-actions { width: 100%; justify-content: flex-start; }
  .supplier-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .filter-card { align-items: stretch; flex-direction: column; gap: 8px; }
  .search-input { width: 100%; }
  .group-head { grid-template-columns: 1fr; gap: 10px; }
  .group-metrics { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .group-actions { grid-column: auto; justify-content: flex-start; }
  .store-list-head,
  .store-row { grid-template-columns: minmax(130px, 1.2fr) 68px 102px 64px 84px minmax(100px, 1fr) 84px; }
}

@media (max-width: 700px) {
  .supplier-panel { gap: 12px; }
  .panel-intro h2 { font-size: 20px; }
  .sync-line { white-space: normal; }
  .batch-btn { width: 100%; justify-content: center; }
  .supplier-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .supplier-kpi { min-height: 104px; padding: 13px 14px; }
  .supplier-kpi strong { font-size: 24px; }
  .ai-insight-section { padding: 12px; }
  .ai-insight-head { flex-direction: column; gap: 5px; }
  .ai-context { text-align: left; }
  .ai-insight-grid { grid-template-columns: 1fr; }
  .ai-insight-card p { -webkit-line-clamp: 4; }
  .knowledge-chip { max-width: 160px; }
  .expiry-row { grid-template-columns: 1fr auto; gap: 6px 8px; }
  .expiry-picker { grid-column: 1 / -1; }
  .group-head { padding: 14px; }
  .group-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .group-metrics > div { padding: 6px 4px; border-left: 0; border-top: 1px solid #eef3f0; }
  .group-metrics > div:nth-child(-n + 2) { border-top: 0; }
  .group-actions { gap: 4px; }
  .ai-advice { align-items: flex-start; flex-direction: column; gap: 4px; padding: 9px 14px; }
  .ai-advice p { min-width: 0; }
  .store-details summary { padding: 10px 14px; }
  .store-list { padding: 0 14px 8px; }
  .store-list-head { display: none; }
  .store-row {
    display: grid;
    min-height: 0;
    grid-template-columns: 1fr 1fr;
    gap: 10px 12px;
    padding: 12px 0;
  }
  .store-row + .store-row { border-top: 1px dashed #edf2ef; }
  .store-cell { position: relative; padding-top: 12px; }
  .store-cell::before {
    position: absolute;
    top: 0;
    left: 0;
    color: #a4b0aa;
    content: attr(data-label);
    font-size: 9px;
    font-weight: 700;
  }
  .store-id,
  .store-actions { grid-column: 1 / -1; }
  .store-actions { padding-top: 10px; border-top: 1px dashed #edf2ef; }
  .store-supplier { grid-column: auto; }
  .detail-hint { display: none; }
}
</style>

