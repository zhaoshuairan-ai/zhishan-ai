<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type {
  SupplyDashboard,
  SupplyReceiptAcceptancePayload,
  SupplyRequest,
} from '@/api/types'
import {
  copyText,
  countSupplyStatuses,
  downloadCsv,
  formatSupplyTime,
  pad2,
  shippedEtaLabel,
  supplyQuantityLabel,
} from '@/utils/supply'
import {
  batchExpiryLabel,
  batchNamesLabel,
  buildStoreBatches,
  isTodaySupplyTime,
  type StoreBatch,
} from '@/utils/supplyBatches'
import SupplyLogisticsDialog from './SupplyLogisticsDialog.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId: number | null
  /** 从本店要货的“去签收”跳入时，定位到对应批次。 */
  focusRequestId?: number
  focusBatchNo?: string
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [payload: { view: 'trace' | 'receipt'; batchNo?: string; batchStatus?: string }]
}>()

type ReceiptTab = 'pending' | 'received' | 'all'

const activeTab = ref<ReceiptTab>('pending')
const focusedBatchKey = ref('')
const selectedBatchKeys = ref<string[]>([])
const receiving = ref(false)
const lastSignedBatchNo = ref('')
const lastSignedCount = ref(0)
const logisticsOpen = ref(false)
const logisticsItem = ref<SupplyRequest | null>(null)

const acceptanceOpen = ref(false)
const acceptanceMode = ref<'single' | 'bulk'>('single')
const acceptanceBatch = ref<StoreBatch | null>(null)
const acceptanceForm = reactive<{
  temperature: number | null
  temperature_status: 'normal' | 'abnormal' | ''
  difference_quantity: number
  receipt_note: string
}>({
  temperature: 4,
  temperature_status: 'normal',
  difference_quantity: 0,
  receipt_note: '',
})

const store = computed(() => props.dashboard?.stores?.[0] || null)
const collaboration = computed(() => props.dashboard?.collaboration?.store || null)
const supplier = computed(() => collaboration.value?.supplier || null)
const scope = computed(() =>
  props.storeId ? { role: 'store' as const, store_id: props.storeId } : undefined,
)

const requestRows = computed(() => props.dashboard?.requests || [])
const requestCounts = computed(() => countSupplyStatuses(requestRows.value))
const totalRequestCount = computed(() => requestRows.value.length)
const allBatches = computed(() => buildStoreBatches(requestRows.value))
/** “全部签收记录”只含已发货/已签收批次，配货中尚未发货的批次不属于签收记录。 */
const signatureBatches = computed(() =>
  allBatches.value.filter(
    (batch) => batch.pending_requests.length > 0 || batch.received_requests.length > 0,
  ),
)
const pendingBatches = computed(() =>
  allBatches.value.filter((batch) => batch.pending_requests.length > 0),
)
const receivedBatches = computed(() =>
  allBatches.value.filter(
    (batch) => batch.pending_requests.length === 0 && batch.received_requests.length > 0,
  ),
)
const allocatingBatches = computed(() =>
  allBatches.value.filter((batch) => batch.stage === 'allocating'),
)
const pendingOrderCount = computed(() =>
  pendingBatches.value.reduce((sum, batch) => sum + batch.pending_requests.length, 0),
)
const todayReceivedBatches = computed(() =>
  allBatches.value.filter((batch) =>
    batch.received_requests.some((item) => isTodaySupplyTime(item.received_at)),
  ),
)
const todayReceivedBatchCount = computed(() => todayReceivedBatches.value.length)
const todayReceivedOrderCount = computed(
  () =>
    requestRows.value.filter(
      (item) => item.status === 'received' && isTodaySupplyTime(item.received_at),
    ).length,
)
const receivedOrderCount = computed(() =>
  allBatches.value.reduce((sum, batch) => sum + batch.received_requests.length, 0),
)
/** 签收页只用批次/需求同一份数据计算履约，不读另一套 metrics 口径。 */
const fulfillmentRate = computed(() => {
  if (!totalRequestCount.value) return 0
  return Math.round((receivedOrderCount.value / totalRequestCount.value) * 1000) / 10
})

const visibleBatches = computed(() => {
  if (activeTab.value === 'pending') return pendingBatches.value
  if (activeTab.value === 'received') return receivedBatches.value
  return signatureBatches.value
})

const tabs = computed<Array<{ key: ReceiptTab; label: string; count: number; hint: string }>>(() => [
  {
    key: 'pending',
    label: '待签收',
    count: pendingBatches.value.length,
    hint: '供货商已发货、等待本店验收的批次',
  },
  {
    key: 'received',
    label: '已签收',
    count: receivedBatches.value.length,
    hint: '本店已完成验收的批次档案',
  },
  {
    key: 'all',
    label: '全部签收记录',
    count: signatureBatches.value.length,
    hint: '已发货与已签收的批次记录，不含配货中',
  },
])

const activeHint = computed(
  () => tabs.value.find((item) => item.key === activeTab.value)?.hint || '',
)

const allPendingSelected = computed(
  () =>
    pendingBatches.value.length > 0 &&
    pendingBatches.value.every((batch) => selectedBatchKeys.value.includes(batch.key)),
)
const selectedPendingBatches = computed(() =>
  pendingBatches.value.filter((batch) => selectedBatchKeys.value.includes(batch.key)),
)
const selectedOrderCount = computed(() =>
  selectedPendingBatches.value.reduce((sum, batch) => sum + batch.pending_requests.length, 0),
)

const acceptanceTargets = computed<StoreBatch[]>(() => {
  if (acceptanceMode.value === 'bulk') return selectedPendingBatches.value
  return acceptanceBatch.value ? [acceptanceBatch.value] : []
})
const acceptanceOrderCount = computed(() =>
  acceptanceTargets.value.reduce((sum, batch) => sum + batch.pending_requests.length, 0),
)
const acceptanceUnits = computed(() =>
  Array.from(new Set(acceptanceTargets.value.map((batch) => batch.unit))).join(' / ') || 'kg',
)

const recentReceived = computed(() =>
  allBatches.value
    .filter((batch) => batch.received_requests.length > 0)
    .sort((left, right) =>
      String(right.received_at || '').localeCompare(String(left.received_at || '')),
    )
    .slice(0, 3),
)

const emptyCopy = computed(() => {
  if (activeTab.value === 'pending') {
    if (allocatingBatches.value.length) {
      return {
        title: '当前没有待签收批次',
        body: `你有 ${allocatingBatches.value.length} 个批次配货中、尚未发货；可前往『本店溯源』查看配货中批次，供货商发货后再来签收。`,
        primary: '查看配货中批次（去本店溯源）',
        secondary: '刷新同步',
      }
    }
    return {
      title: '当前没有待签收批次',
      body: signatureBatches.value.length
        ? '本店待签收批次已处理完，或供货商尚未发货。发货后会自动出现在这里。'
        : '本店还没有已发货批次。先到『本店要货』提交需求，供货商配货发货后批次会同步到这里。',
      primary: '查看全部批次（去本店溯源）',
      secondary: '刷新同步',
    }
  }
  if (activeTab.value === 'received') {
    return {
      title: '还没有已签收批次',
      body: '在「待签收」中完成到货验收后，签收批次与验收记录会归档到这里。',
      primary: '返回待签收',
      secondary: '刷新同步',
    }
  }
  return {
    title: '本店暂无批次记录',
    body: '供货商确认配货并生成批次号后，这里会显示待签收与已签收记录。',
    primary: '去本店溯源',
    secondary: '刷新同步',
  }
})

const preparingNote = computed(() => {
  if (activeTab.value !== 'pending' || !allocatingBatches.value.length) return ''
  return `另有 ${allocatingBatches.value.length} 个批次配货中、尚未发货，发货后会出现在待签收。`
})

watch(activeTab, () => {
  selectedBatchKeys.value = []
})

watch(
  pendingBatches,
  (rows) => {
    const keys = new Set(rows.map((batch) => batch.key))
    selectedBatchKeys.value = selectedBatchKeys.value.filter((key) => keys.has(key))
  },
  { deep: false },
)

function focusIncomingBatch() {
  const requestId = Number(props.focusRequestId || 0)
  const batchNo = String(props.focusBatchNo || '')
  if (!requestId && !batchNo) {
    focusedBatchKey.value = ''
    return
  }
  const target = allBatches.value.find(
    (batch) =>
      (batchNo && batch.batch_no === batchNo) ||
      (requestId && batch.requests.some((item) => item.id === requestId)),
  )
  if (!target) {
    focusedBatchKey.value = ''
    return
  }
  focusedBatchKey.value = target.key
  activeTab.value = target.pending_requests.length
    ? 'pending'
    : target.received_requests.length
      ? 'received'
      : 'all'
  nextTick(() => {
    window.setTimeout(() => {
      const card = Array.from(document.querySelectorAll('.batch-receipt-card')).find(
        (node) => (node as HTMLElement).dataset.batchKey === target.key,
      ) as HTMLElement | undefined
      card?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 120)
  })
}

watch(
  () => [props.focusRequestId, props.focusBatchNo, allBatches.value],
  focusIncomingBatch,
  { immediate: true },
)

function formatTime(value: string | null | undefined): string {
  return formatSupplyTime(value)
}

function toggleSelected(key: string) {
  selectedBatchKeys.value = selectedBatchKeys.value.includes(key)
    ? selectedBatchKeys.value.filter((item) => item !== key)
    : [...selectedBatchKeys.value, key]
}

function toggleAllPending() {
  selectedBatchKeys.value = allPendingSelected.value
    ? []
    : pendingBatches.value.map((batch) => batch.key)
}

function resetAcceptanceForm(batch?: StoreBatch | null) {
  acceptanceForm.temperature = batch?.receipt_temperature ?? 4
  acceptanceForm.temperature_status = batch?.receipt_temperature_status || 'normal'
  acceptanceForm.difference_quantity = batch?.receipt_diff_quantity || 0
  acceptanceForm.receipt_note = ''
}

function openAcceptance(batch: StoreBatch) {
  acceptanceMode.value = 'single'
  acceptanceBatch.value = batch
  resetAcceptanceForm(batch)
  acceptanceOpen.value = true
}

function openBulkAcceptance() {
  if (!selectedPendingBatches.value.length) {
    ElMessage.warning('请先勾选需要签收的批次')
    return
  }
  acceptanceMode.value = 'bulk'
  acceptanceBatch.value = null
  resetAcceptanceForm()
  acceptanceOpen.value = true
}

function acceptancePayload(): SupplyReceiptAcceptancePayload {
  return {
    temperature: acceptanceForm.temperature,
    temperature_status: acceptanceForm.temperature_status,
    difference_quantity: Number(acceptanceForm.difference_quantity) || 0,
    receipt_note: acceptanceForm.receipt_note.trim(),
  }
}

async function submitAcceptance() {
  const targets = acceptanceTargets.value
  if (!targets.length) {
    ElMessage.warning('没有可签收的批次，请刷新后重试')
    return
  }
  if (
    acceptanceForm.temperature != null &&
    (acceptanceForm.temperature < -60 || acceptanceForm.temperature > 80)
  ) {
    ElMessage.warning('验收温度应在 -60℃ 到 80℃ 之间')
    return
  }
  if (Number(acceptanceForm.difference_quantity) > 0 && !acceptanceForm.receipt_note.trim()) {
    ElMessage.warning('有差异数量时请填写差异说明，便于供货商与总部核对')
    return
  }
  receiving.value = true
  const payload = acceptancePayload()
  let signedBatches = 0
  let signedOrders = 0
  const failed: string[] = []
  const signedBatchNo = targets[0]?.batch_no || ''
  for (const batch of targets) {
    let batchSuccess = 0
    for (const item of batch.pending_requests) {
      try {
        await supplyApi.receiveWithAcceptance(item.id, payload, scope.value)
        signedOrders += 1
        batchSuccess += 1
        selectedBatchKeys.value = selectedBatchKeys.value.filter((key) => key !== batch.key)
      } catch (error) {
        failed.push(
          `${batch.batch_no}：${error instanceof Error ? error.message : '签收失败'}`,
        )
      }
    }
    if (batchSuccess) signedBatches += 1
  }
  receiving.value = false
  if (signedBatches) {
    acceptanceOpen.value = false
    lastSignedBatchNo.value = signedBatchNo
    lastSignedCount.value = signedBatches
    ElMessage.success(
      `已签收 ${signedBatches} 个批次（${signedOrders} 单），KPI、履约率与批次溯源已同步`,
    )
    emit('refresh')
  }
  if (failed.length) {
    ElMessage.warning(`有记录未签收：${failed.slice(0, 2).join('；')}`)
  }
}

function openLogistics(batch: StoreBatch) {
  const item =
    batch.pending_requests[0] ||
    batch.received_requests[0] ||
    batch.requests[0] ||
    null
  logisticsItem.value = item
  logisticsOpen.value = true
}

function copyTracking(batch: StoreBatch) {
  void copyText(batch.tracking_no, '物流单号已复制')
}

function copyTraceCode(batch: StoreBatch) {
  void copyText(batch.trace_code, '追溯码已复制')
}

function viewTrace(batch: StoreBatch | string) {
  const batchNo = typeof batch === 'string' ? batch : batch.batch_no
  emit('navigate', { view: 'trace', batchNo })
}

function viewAllocatingTrace() {
  emit('navigate', { view: 'trace', batchStatus: 'allocating' })
}

function viewAllTrace() {
  emit('navigate', { view: 'trace' })
}

function arrivalLabel(batch: StoreBatch): string {
  if (batch.received_at) return `已到货 ${formatTime(batch.received_at)}`
  if (batch.stage === 'allocating') return '尚未发货'
  if (batch.estimated_arrival_at) {
    return batch.pending_requests[0]
      ? `预计 ${shippedEtaLabel(batch.pending_requests[0])}`
      : formatTime(batch.estimated_arrival_at)
  }
  return '待供货商填写'
}

function temperatureLabel(batch: StoreBatch): string {
  if (batch.receipt_temperature == null) return '未记录温度'
  return `${batch.receipt_temperature}℃ · ${batch.receipt_temperature_status_label}`
}

function batchQuantityLabel(batch: StoreBatch): string {
  const units = new Set(batch.requests.map((item) => item.unit))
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

function differenceLabel(batch: StoreBatch): string {
  if (!batch.receipt_diff_quantity) return '无差异'
  return `差异 ${batch.receipt_diff_quantity}${batch.receipt_diff_unit || batch.unit}`
}

function emptyPrimary() {
  if (activeTab.value === 'pending') {
    if (allocatingBatches.value.length) {
      viewAllocatingTrace()
      return
    }
    viewAllTrace()
    return
  }
  if (activeTab.value === 'received') {
    activeTab.value = 'pending'
    return
  }
  viewAllTrace()
}

function exportReceipts() {
  if (!visibleBatches.value.length) {
    ElMessage.warning('当前筛选下没有可导出的批次')
    return
  }
  const now = new Date()
  const stamp = `${now.getFullYear()}${pad2(now.getMonth() + 1)}${pad2(now.getDate())}`
  downloadCsv(
    `本店配货签收_${stamp}.csv`,
    [
      '批次号',
      '追溯码',
      '食材',
      '批次数量',
      '单位',
      '需求单数',
      '状态',
      '供货商',
      '物流公司',
      '运单号',
      '发货时间',
      '预计到货',
      '到期日',
      '临期/过期',
      '验收温度',
      '温控结果',
      '差异数量',
      '验收备注',
    ],
    visibleBatches.value.map((batch) => [
      batch.batch_no,
      batch.trace_code,
      batchNamesLabel(batch),
      batch.quantity,
      batch.unit,
      batch.request_nos.length,
      batch.status_label,
      batch.supplier_name,
      batch.carrier,
      batch.tracking_no,
      batch.shipped_at ? formatSupplyTime(batch.shipped_at) : '',
      batch.estimated_arrival_at ? formatSupplyTime(batch.estimated_arrival_at) : '',
      batch.expiry_at ? formatSupplyTime(batch.expiry_at) : '',
      batchExpiryLabel(batch, props.dashboard?.meta?.near_expiry_days ?? 3),
      batch.receipt_temperature == null ? '' : batch.receipt_temperature,
      batch.receipt_temperature_status_label,
      batch.receipt_diff_quantity || 0,
      batch.receipt_note,
    ]),
  )
  ElMessage.success(`已导出 ${visibleBatches.value.length} 个批次记录`)
}
</script>

<template>
  <section id="supply-receipt-workspace" class="receipt-panel" aria-label="本店配货签收">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">RECEIPT WORKSPACE · 03</span>
        <h2>配货签收</h2>
        <p>
          到货确认动作工作台：只处理已发货待签收与已签收批次，支持逐批/批量签收、温控与差异留痕；配货中需求请在要货或溯源台账查看。
        </p>
      </div>
      <div class="sync-line">
        <span class="scope-badge">本店签收 · {{ store?.name || '当前门店' }}</span>
        <span v-if="supplier" class="binding-mini">
          供货商 {{ supplier.name }} · 门店码 {{ store?.code || '—' }}
        </span>
        <span class="sync-dot" />
        <span>自动同步</span>
        <button type="button" class="sync-btn" :disabled="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>
          刷新
        </button>
      </div>
    </header>

    <div v-if="!props.dashboard" class="panel-skeleton">
      <el-skeleton :rows="6" animated />
    </div>

    <template v-else>
      <section class="receipt-kpis" aria-label="本店签收批次指标">
        <article class="receipt-kpi primary">
          <span>待签收批次</span>
          <strong>{{ pendingBatches.length }}</strong>
          <small>{{ pendingOrderCount }} 单已发货，等待本店验收</small>
        </article>
        <article class="receipt-kpi">
          <span>配货中待发</span>
          <strong>{{ allocatingBatches.length }}<em>批</em></strong>
          <small>已锁批次、尚未发货，不进入待签收</small>
        </article>
        <article class="receipt-kpi">
          <span>今日签收</span>
          <strong>{{ todayReceivedOrderCount }}<em>单</em></strong>
          <small>{{ todayReceivedBatchCount }} 批 · 按到店验收日期统计</small>
        </article>
        <article class="receipt-kpi">
          <span>累计签收</span>
          <strong>{{ receivedOrderCount }}<em>单</em></strong>
          <small>{{ receivedBatches.length }} 批已签收 / 累计需求 {{ totalRequestCount }} 单 · 履约 {{ fulfillmentRate }}%</small>
        </article>
      </section>

      <div v-if="preparingNote" class="preparing-note">
        <el-icon><InfoFilled /></el-icon>
        <span>{{ preparingNote }}</span>
        <button type="button" @click="viewAllocatingTrace">去本店溯源查看</button>
      </div>

      <section class="receipt-board">
        <header class="board-head">
          <div class="filter-tabs" role="tablist" aria-label="签收批次筛选">
            <button
              v-for="item in tabs"
              :key="item.key"
              type="button"
              role="tab"
              :aria-selected="activeTab === item.key"
              :class="{ active: activeTab === item.key }"
              @click="activeTab = item.key"
            >
              {{ item.label }}
              <span>{{ item.count }} 批</span>
            </button>
          </div>
          <span class="board-note">{{ activeHint }}</span>
        </header>

        <div class="receipt-toolbar">
          <div class="bulk-tools">
            <label class="select-all">
              <input
                type="checkbox"
                :checked="allPendingSelected"
                :disabled="!pendingBatches.length"
                @change="toggleAllPending"
              />
              全选待签收（{{ pendingBatches.length }} 批）
            </label>
            <button
              type="button"
              class="bulk-btn"
              :disabled="!selectedPendingBatches.length || receiving"
              @click="openBulkAcceptance"
            >
              <el-icon><Finished /></el-icon>
              {{ receiving ? '签收中…' : `批量签收（${selectedPendingBatches.length} 批 / ${selectedOrderCount} 单）` }}
            </button>
          </div>
          <div class="export-tools">
            <button type="button" class="ghost-btn" @click="exportReceipts">
              <el-icon><Download /></el-icon>
              导出当前批次
            </button>
          </div>
        </div>

        <div v-if="lastSignedBatchNo" class="signed-banner">
          <span class="signed-icon"><el-icon><CircleCheck /></el-icon></span>
          <div>
            <strong>
              已签收 {{ lastSignedCount }} 个批次<span v-if="lastSignedCount > 1">（最近批次 {{ lastSignedBatchNo }}）</span>
            </strong>
            <small>验收记录、KPI、履约率与批次溯源已同步；可继续核对或查看溯源档案。</small>
          </div>
          <button type="button" @click="viewTrace(lastSignedBatchNo)">
            查看该批次溯源
            <el-icon><ArrowRight /></el-icon>
          </button>
        </div>

        <div v-if="visibleBatches.length" class="batch-receipt-list">
          <article
            v-for="batch in visibleBatches"
            :key="batch.key"
            class="batch-receipt-card"
            :data-batch-key="batch.key"
            :class="{
              'is-near': batch.near_expiry,
              'is-expired': batch.expired,
              'is-received': batch.stage === 'received',
              'is-pending': batch.pending_requests.length > 0,
              'is-focused': focusedBatchKey === batch.key,
            }"
          >
            <header class="batch-receipt-head">
              <label v-if="batch.pending_requests.length" class="batch-check">
                <input
                  type="checkbox"
                  :checked="selectedBatchKeys.includes(batch.key)"
                  :aria-label="`选择批次 ${batch.batch_no}`"
                  @change="toggleSelected(batch.key)"
                />
              </label>
              <div class="batch-identity">
                <span class="batch-label">批次号</span>
                <strong>{{ batch.batch_no }}</strong>
                <button
                  v-if="batch.trace_code"
                  type="button"
                  class="trace-code"
                  title="复制追溯码"
                  @click="copyTraceCode(batch)"
                >
                  {{ batch.trace_code }}
                  <el-icon><CopyDocument /></el-icon>
                </button>
                <small v-else>追溯码待登记</small>
              </div>
              <div class="batch-badges">
                <span v-if="batch.expired" class="batch-badge expired">
                  <el-icon><Warning /></el-icon>
                  {{ batchExpiryLabel(batch, props.dashboard?.meta?.near_expiry_days ?? 3) }}
                </span>
                <span v-else-if="batch.near_expiry" class="batch-badge near">
                  <el-icon><AlarmClock /></el-icon>
                  {{ batchExpiryLabel(batch, props.dashboard?.meta?.near_expiry_days ?? 3) }}
                </span>
                <span class="batch-badge" :class="`stage-${batch.stage}`">
                  <i />
                  {{ batch.status_label }}
                </span>
              </div>
            </header>

            <div class="batch-receipt-body">
              <div class="batch-receipt-main">
                <div class="ingredient-line">
                  <strong>{{ batchNamesLabel(batch) }}</strong>
                  <b>{{ batchQuantityLabel(batch) }}</b>
                  <span v-if="batch.request_nos.length > 1">共 {{ batch.request_nos.length }} 单</span>
                  <span v-if="batch.pending_requests.length > 1" class="pending-order-pill">
                    待签 {{ batch.pending_requests.length }} 单
                  </span>
                </div>
                <div class="batch-meta">
                  <span><el-icon><OfficeBuilding /></el-icon> {{ batch.supplier_name }}</span>
                  <span v-if="batch.trace_origin"><el-icon><Location /></el-icon> {{ batch.trace_origin }}</span>
                  <span>{{ batch.category_label }}</span>
                </div>

                <div class="acceptance-grid">
                  <div class="acceptance-field">
                    <span>发货时间</span>
                    <b>{{ formatTime(batch.shipped_at) }}</b>
                  </div>
                  <div class="acceptance-field">
                    <span>到货 / 预计</span>
                    <b>{{ arrivalLabel(batch) }}</b>
                  </div>
                  <div class="acceptance-field">
                    <span>到期日 / 临期</span>
                    <b :class="{ 'field-warn': batch.near_expiry, 'field-expired': batch.expired }">
                      {{ formatTime(batch.expiry_at) }}
                    </b>
                    <small :class="{ 'field-warn': batch.near_expiry, 'field-expired': batch.expired }">
                      {{ batchExpiryLabel(batch, props.dashboard?.meta?.near_expiry_days ?? 3) }}
                    </small>
                  </div>
                  <div class="acceptance-field">
                    <span>冷链物流单</span>
                    <b v-if="batch.tracking_no" class="tracking-no">{{ batch.carrier || '物流' }} · {{ batch.tracking_no }}</b>
                    <b v-else>{{ batch.stage === 'allocating' ? '尚未发货，暂无物流单' : '物流单待补充' }}</b>
                    <div class="inline-links">
                      <button type="button" @click="openLogistics(batch)">查看物流</button>
                      <button v-if="batch.tracking_no" type="button" @click="copyTracking(batch)">复制单号</button>
                    </div>
                  </div>
                </div>

                <div v-if="batch.received_requests.length" class="acceptance-record">
                  <span class="record-label"><el-icon><CircleCheck /></el-icon> 验收记录</span>
                  <span v-if="batch.received_at">签收 {{ formatTime(batch.received_at) }}</span>
                  <span>{{ temperatureLabel(batch) }}</span>
                  <span>{{ differenceLabel(batch) }}</span>
                  <span v-if="batch.receipt_note" class="record-note">备注：{{ batch.receipt_note }}</span>
                  <span v-else class="record-note">未填写差异备注</span>
                </div>
              </div>

              <div class="batch-receipt-actions">
                <span v-if="batch.stage === 'allocating'" class="waiting-note">
                  <el-icon><Clock /></el-icon>
                  {{ batch.status_hint }}
                </span>
                <button
                  v-if="batch.pending_requests.length"
                  type="button"
                  class="ghost-btn record-btn"
                  @click="openAcceptance(batch)"
                >
                  <el-icon><EditPen /></el-icon>
                  温控 / 差异记录
                </button>
                <button
                  v-if="batch.pending_requests.length"
                  type="button"
                  class="receive-btn"
                  :disabled="receiving"
                  @click="openAcceptance(batch)"
                >
                  <el-icon><CircleCheck /></el-icon>
                  确认签收（{{ batch.pending_requests.length }} 单）
                </button>
                <button
                  v-else-if="batch.stage === 'received'"
                  type="button"
                  class="ghost-btn"
                  @click="viewTrace(batch)"
                >
                  查看该批次溯源
                  <el-icon><ArrowRight /></el-icon>
                </button>
                <button v-else type="button" class="ghost-btn" @click="viewTrace(batch)">
                  查看溯源档案
                </button>
              </div>
            </div>
          </article>
        </div>

        <div v-else class="empty-receipt">
          <span class="empty-icon"><el-icon><Finished /></el-icon></span>
          <strong>{{ emptyCopy.title }}</strong>
          <p>{{ emptyCopy.body }}</p>
          <div class="empty-actions">
            <button type="button" class="empty-primary" @click="emptyPrimary">
              {{ emptyCopy.primary }}
            </button>
            <button type="button" class="empty-action" @click="emit('refresh')">
              {{ emptyCopy.secondary }}
            </button>
          </div>
        </div>
      </section>

      <section class="recent-received">
        <header>
          <div>
            <span class="section-kicker">RECENT RECEIPTS</span>
            <h3>最近签收</h3>
            <small>仅显示最近 {{ recentReceived.length || 3 }} 个批次摘要，完整批次档案请到「本店溯源」。</small>
          </div>
          <div class="recent-links">
            <button type="button" @click="activeTab = 'received'">查看全部签收记录</button>
            <button type="button" @click="viewAllTrace">去本店溯源</button>
          </div>
        </header>
        <div v-if="recentReceived.length" class="recent-list">
          <button
            v-for="batch in recentReceived"
            :key="batch.key"
            type="button"
            class="recent-row"
            @click="viewTrace(batch)"
          >
            <span class="recent-batch">
              <strong>{{ batch.batch_no }}</strong>
              <small>{{ batchNamesLabel(batch) }} · {{ formatTime(batch.received_at) }}</small>
            </span>
            <span class="recent-qty">{{ batchQuantityLabel(batch) }}</span>
            <span class="recent-result">
              {{ temperatureLabel(batch) }}
              <small>{{ differenceLabel(batch) }}</small>
            </span>
            <el-icon><ArrowRight /></el-icon>
          </button>
        </div>
        <p v-else class="recent-empty">还没有签收记录；完成第一笔批次验收后会自动出现在这里。</p>
      </section>
    </template>

    <SupplyLogisticsDialog
      v-model="logisticsOpen"
      :item="logisticsItem"
      title="本店物流与批次"
    />

    <el-dialog
      v-model="acceptanceOpen"
      width="min(590px, calc(100vw - 24px))"
      class="receipt-acceptance-dialog"
      destroy-on-close
      :close-on-click-modal="false"
    >
      <template #header>
        <div class="acceptance-head">
          <span class="acceptance-icon"><el-icon><CircleCheck /></el-icon></span>
          <div>
            <span class="section-kicker">RECEIVING CHECK</span>
            <h3>{{ acceptanceMode === 'bulk' ? '批量签收 · 验收记录' : '签收 · 验收记录' }}</h3>
            <small>温控与差异只做验收留痕；签收后状态机、库存扣减与批次库存按原规则同步。</small>
          </div>
        </div>
      </template>

      <div class="acceptance-target">
        <template v-if="acceptanceMode === 'bulk'">
          <strong>将签收 {{ acceptanceTargets.length }} 个批次 / {{ acceptanceOrderCount }} 单</strong>
          <span>{{ acceptanceTargets.map((batch) => batch.batch_no).join('、') }}</span>
        </template>
        <template v-else-if="acceptanceBatch">
          <strong>{{ acceptanceBatch.batch_no }} · {{ batchNamesLabel(acceptanceBatch) }}</strong>
          <span>{{ batchQuantityLabel(acceptanceBatch) }} · {{ acceptanceBatch.supplier_name }}</span>
        </template>
      </div>

      <el-form label-position="top" class="acceptance-form">
        <div class="acceptance-form-grid">
          <el-form-item label="验收温度（℃）">
            <el-input-number
              v-model="acceptanceForm.temperature"
              :min="-60"
              :max="80"
              :step="0.5"
              controls-position="right"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item label="温控结果">
            <el-select v-model="acceptanceForm.temperature_status" style="width: 100%">
              <el-option label="温控正常" value="normal" />
              <el-option label="温控异常" value="abnormal" />
            </el-select>
          </el-form-item>
          <el-form-item :label="`差异数量（${acceptanceUnits}）`">
            <el-input-number
              v-model="acceptanceForm.difference_quantity"
              :min="0"
              :step="0.1"
              controls-position="right"
              style="width: 100%"
            />
          </el-form-item>
        </div>
        <el-form-item label="差异 / 温控备注">
          <el-input
            v-model="acceptanceForm.receipt_note"
            type="textarea"
            :rows="3"
            maxlength="300"
            show-word-limit
            placeholder="例如：外箱轻微压痕、到货温度偏高 2℃；无差异可留空"
          />
        </el-form-item>
      </el-form>

      <div class="acceptance-footnote">
        <el-icon><InfoFilled /></el-icon>
        <span>有差异数量时必须填写说明；该记录会写入审计，并在批次溯源中只读展示。</span>
      </div>

      <template #footer>
        <el-button @click="acceptanceOpen = false">取消</el-button>
        <el-button type="primary" :loading="receiving" @click="submitAcceptance">
          保存验收并签收{{ acceptanceMode === 'bulk' ? `（${acceptanceTargets.length} 批）` : '' }}
        </el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.receipt-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 16px;
  color: #173b2d;
}

.panel-intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
}

.section-kicker {
  color: #2d8464;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.12em;
}

.panel-intro h2 {
  margin: 5px 0 4px;
  color: #173b2d;
  font-size: 23px;
}

.panel-intro p {
  max-width: 780px;
  margin: 0;
  color: #7d9286;
  font-size: 10px;
  line-height: 1.7;
}

.sync-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 7px;
  color: #8ca095;
  font-size: 9px;
}

.scope-badge,
.binding-mini {
  padding: 5px 9px;
  border-radius: 999px;
  background: #e8f6ee;
  color: #287c5b;
  font-weight: 700;
}

.binding-mini {
  background: #f3f8f5;
  color: #5f7c6c;
  font-weight: 600;
}

.sync-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #2eb47c;
}

.sync-btn,
.ghost-btn,
.empty-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid #d5e6db;
  border-radius: 8px;
  background: #fff;
  color: #4e7561;
  font: inherit;
  font-size: 10px;
  font-weight: 650;
  cursor: pointer;
}

.sync-btn:disabled,
.ghost-btn:disabled,
.bulk-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.panel-skeleton {
  padding: 24px;
  border: 1px solid #e2ece6;
  border-radius: 16px;
  background: #fff;
}

.receipt-kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.receipt-kpi {
  position: relative;
  overflow: hidden;
  padding: 13px 15px;
  border: 1px solid #e2ece6;
  border-radius: 14px;
  background: #fff;
}

.receipt-kpi::before {
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: #b9d6c4;
  content: '';
}

.receipt-kpi.primary {
  border-color: transparent;
  background: linear-gradient(145deg, #103f32, #176a54);
  color: #effbf5;
}

.receipt-kpi.primary::before {
  background: #65d3a4;
}

.receipt-kpi.alert {
  border-color: #f0e0c3;
  background: #fffdf8;
}

.receipt-kpi.alert::before {
  background: #d9ab5d;
}

.receipt-kpi span {
  display: block;
  color: #81998c;
  font-size: 10px;
}

.receipt-kpi.primary span,
.receipt-kpi.primary small {
  color: #b9ded0;
}

.receipt-kpi strong {
  display: block;
  margin: 3px 0 1px;
  color: #1d513c;
  font-size: 26px;
  line-height: 1.1;
}

.receipt-kpi.primary strong {
  color: #fff;
}

.receipt-kpi strong em {
  margin-left: 3px;
  font-size: 10px;
  font-style: normal;
  font-weight: 600;
}

.receipt-kpi small {
  color: #94a89c;
  font-size: 9px;
  line-height: 1.5;
}

.preparing-note {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  padding: 9px 12px;
  border: 1px solid #dce9e2;
  border-radius: 10px;
  background: #f7fbf9;
  color: #6d8577;
  font-size: 10px;
}

.preparing-note .el-icon {
  color: #b7893f;
}

.preparing-note button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.receipt-board {
  overflow: hidden;
  border: 1px solid #e2ece6;
  border-radius: 16px;
  background: #fff;
}

.board-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px 8px;
}

.filter-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.filter-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: #f6faf7;
  color: #70877a;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
}

.filter-tabs button span {
  padding: 0 5px;
  border-radius: 999px;
  background: #e9f1ec;
  color: #5f796a;
  font-size: 9px;
  font-weight: 700;
}

.filter-tabs button.active {
  border-color: #b7dcc7;
  background: #eaf8f0;
  color: #1d7153;
}

.filter-tabs button.active span {
  background: #fff;
  color: #1d7153;
}

.board-note {
  color: #91a397;
  font-size: 9px;
  text-align: right;
}

.receipt-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 16px 10px;
  border-bottom: 1px solid #eef4f0;
}

.bulk-tools,
.export-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.select-all {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #728a7b;
  font-size: 10px;
  cursor: pointer;
}

.bulk-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid #bfe2d0;
  border-radius: 8px;
  background: #effaf4;
  color: #1d7757;
  font: inherit;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}

.signed-banner {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 16px 10px;
  padding: 9px 11px;
  border: 1px solid #c9e7d7;
  border-radius: 10px;
  background: #f0fbf5;
}

.signed-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  border-radius: 9px;
  background: #dff5e9;
  color: #24805d;
}

.signed-banner div {
  min-width: 0;
}

.signed-banner strong {
  display: block;
  color: #2b6249;
  font-size: 10px;
}

.signed-banner small {
  display: block;
  margin-top: 1px;
  color: #7d9487;
  font-size: 9px;
}

.signed-banner button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: auto;
  padding: 5px 8px;
  border: 1px solid #b9ddca;
  border-radius: 7px;
  background: #fff;
  color: #1d7757;
  font: inherit;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.batch-receipt-list {
  display: flex;
  flex-direction: column;
  max-height: min(58vh, 620px);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.batch-receipt-card {
  padding: 13px 16px;
  border-bottom: 1px solid #eef4f0;
  background: #fff;
}

.batch-receipt-card:last-child {
  border-bottom: 0;
}

.batch-receipt-card.is-near {
  background: linear-gradient(180deg, #fffdf8, #fff 42%);
}

.batch-receipt-card.is-expired {
  background: linear-gradient(180deg, #fff8f6, #fff 42%);
}

.batch-receipt-card.is-focused {
  box-shadow: inset 3px 0 0 #2d8a67;
  background: linear-gradient(180deg, #f1fbf6, #fff 55%);
}

.batch-receipt-head {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.batch-check {
  padding-top: 11px;
}

.batch-check input {
  width: 14px;
  height: 14px;
  margin: 0;
  accent-color: #238764;
}

.batch-identity {
  min-width: 0;
  flex: 1;
}

.batch-label {
  display: block;
  margin-bottom: 2px;
  color: #9aada1;
  font-size: 8px;
  letter-spacing: 0.08em;
}

.batch-identity strong {
  display: block;
  overflow: hidden;
  color: #173f2f;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 15px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trace-code {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-top: 2px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #7e9588;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 8px;
  cursor: pointer;
}

.batch-identity small {
  display: block;
  margin-top: 2px;
  color: #9aada1;
  font-size: 8px;
}

.batch-badges {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 5px;
}

.batch-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 999px;
  font-size: 8px;
  font-weight: 700;
}

.batch-badge i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}

.batch-badge.near {
  background: #fff2dc;
  color: #9b6a1e;
}

.batch-badge.expired {
  background: #fdebe7;
  color: #ad4f3e;
}

.batch-badge.stage-allocating {
  background: #edf4ff;
  color: #4a70ad;
}

.batch-badge.stage-shipped {
  background: #eaf0ff;
  color: #536eb1;
}

.batch-badge.stage-received {
  background: #e8f8ef;
  color: #26815f;
}

.batch-receipt-body {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding-top: 8px;
}

.batch-receipt-main {
  min-width: 0;
  flex: 1;
}

.ingredient-line {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
}

.ingredient-line strong {
  color: #214b38;
  font-size: 13px;
}

.ingredient-line b {
  color: #1d6d50;
  font-size: 12px;
}

.ingredient-line span {
  color: #93a69a;
  font-size: 9px;
}

.pending-order-pill {
  padding: 2px 6px;
  border-radius: 999px;
  background: #eef4ff;
  color: #536eb1 !important;
  font-weight: 700;
}

.batch-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 11px;
  margin-top: 4px;
  color: #899e91;
  font-size: 9px;
}

.batch-meta span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.acceptance-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px 12px;
  margin-top: 9px;
  padding: 9px 10px;
  border: 1px solid #eef4f0;
  border-radius: 10px;
  background: #fbfdfb;
}

.acceptance-field {
  min-width: 0;
}

.acceptance-field span {
  display: block;
  color: #9aada1;
  font-size: 8px;
}

.acceptance-field b {
  display: block;
  overflow: hidden;
  margin-top: 2px;
  color: #3f6553;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.acceptance-field small {
  display: block;
  overflow: hidden;
  margin-top: 1px;
  color: #98aa9f;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tracking-no {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.inline-links {
  display: flex;
  gap: 7px;
  margin-top: 3px;
}

.inline-links button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font: inherit;
  font-size: 8px;
  font-weight: 700;
  cursor: pointer;
}

.field-warn {
  color: #a16b22 !important;
}

.field-expired {
  color: #ad4f3e !important;
}

.acceptance-record {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 10px;
  margin-top: 7px;
  padding: 7px 9px;
  border-radius: 8px;
  background: #f3faf6;
  color: #527664;
  font-size: 9px;
}

.record-label {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: #2a7d59;
  font-weight: 700;
}

.record-note {
  color: #7f9588;
}

.batch-receipt-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  width: 214px;
  flex: 0 0 214px;
}

.waiting-note {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  width: 100%;
  justify-content: flex-end;
  color: #7c9185;
  font-size: 9px;
}

.record-btn {
  color: #3e7360;
}

.receive-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px;
  border: 0;
  border-radius: 8px;
  background: #176d52;
  color: #fff;
  font: inherit;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.receive-btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.empty-receipt {
  display: flex;
  align-items: center;
  flex-direction: column;
  gap: 6px;
  padding: 34px 20px;
  text-align: center;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 12px;
  background: #f0f7f3;
  color: #7ca18e;
  font-size: 20px;
}

.empty-receipt strong {
  color: #446452;
  font-size: 13px;
}

.empty-receipt p {
  max-width: 540px;
  margin: 0;
  color: #93a79a;
  font-size: 10px;
  line-height: 1.7;
}

.empty-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: center;
  gap: 7px;
  margin-top: 3px;
}

.empty-primary {
  padding: 6px 10px;
  border: 1px solid #b9ddca;
  border-radius: 8px;
  background: #eef9f2;
  color: #1d7757;
  font: inherit;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}

.recent-received {
  padding: 13px 15px;
  border: 1px solid #e2ece6;
  border-radius: 14px;
  background: #fff;
}

.recent-received header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.recent-received h3 {
  margin: 3px 0 0;
  color: #2b5943;
  font-size: 13px;
}

.recent-received header small {
  display: block;
  margin-top: 2px;
  color: #94a79b;
  font-size: 8px;
}

.recent-links {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.recent-links button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font: inherit;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.recent-list {
  display: flex;
  flex-direction: column;
  margin-top: 6px;
}

.recent-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 7px 0;
  border: 0;
  border-bottom: 1px solid #f1f5f2;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.recent-row:last-child {
  border-bottom: 0;
}

.recent-batch {
  min-width: 0;
  flex: 1;
}

.recent-batch strong {
  display: block;
  color: #3c604c;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 10px;
}

.recent-batch small {
  display: block;
  margin-top: 1px;
  color: #98aa9e;
  font-size: 8px;
}

.recent-qty {
  flex: none;
  color: #557967;
  font-size: 10px;
  font-weight: 700;
}

.recent-result {
  flex: 0 0 150px;
  color: #4f7562;
  font-size: 9px;
  text-align: right;
}

.recent-result small {
  display: block;
  color: #96a89c;
  font-size: 8px;
}

.recent-row > .el-icon {
  color: #8db29e;
}

.recent-empty {
  margin: 9px 0 0;
  color: #9aaca1;
  font-size: 10px;
}

.acceptance-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.acceptance-icon {
  display: grid;
  place-items: center;
  width: 35px;
  height: 35px;
  flex: 0 0 35px;
  border-radius: 10px;
  background: #e8f7ef;
  color: #2b8968;
}

.acceptance-head h3 {
  margin: 3px 0 2px;
  color: #183f30;
  font-size: 18px;
}

.acceptance-head small {
  display: block;
  color: #91a196;
  font-size: 9px;
  line-height: 1.5;
}

.acceptance-target {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 9px 11px;
  border-radius: 9px;
  background: #f3f9f5;
}

.acceptance-target strong {
  color: #2e6049;
  font-size: 11px;
}

.acceptance-target span {
  color: #7f9488;
  font-size: 9px;
}

.acceptance-form {
  margin-top: 12px;
}

.acceptance-form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 10px;
}

.acceptance-footnote {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  color: #95a79c;
  font-size: 9px;
  line-height: 1.55;
}

.acceptance-footnote .el-icon {
  margin-top: 2px;
  color: #b7893f;
}

@media (max-width: 1180px) {
  .acceptance-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .batch-receipt-actions {
    width: 190px;
    flex-basis: 190px;
  }
}

@media (max-width: 1100px) {
  .receipt-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 860px) {
  .batch-receipt-body {
    flex-direction: column;
  }

  .batch-receipt-actions {
    width: 100%;
    flex-basis: auto;
    justify-content: flex-start;
  }

  .waiting-note {
    width: auto;
    justify-content: flex-start;
  }
}

@media (max-width: 760px) {
  .panel-intro {
    align-items: flex-start;
    flex-direction: column;
  }

  .sync-line {
    justify-content: flex-start;
  }

  .board-head,
  .receipt-toolbar {
    align-items: flex-start;
    flex-direction: column;
  }

  .board-note {
    text-align: left;
  }

  .signed-banner {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .signed-banner button {
    margin-left: 37px;
  }

  .acceptance-form-grid {
    grid-template-columns: 1fr;
  }

  .recent-received header {
    flex-direction: column;
  }

  .recent-result {
    display: none;
  }
}

@media (max-width: 520px) {
  .receipt-kpis {
    grid-template-columns: 1fr;
  }

  .acceptance-grid {
    grid-template-columns: 1fr;
  }
}
</style>
