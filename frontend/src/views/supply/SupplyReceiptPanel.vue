<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyRequest, SupplyRequestStatus } from '@/api/types'
import {
  copyText,
  countSupplyStatuses,
  downloadCsv,
  formatSupplyTime,
  logisticsSummary,
  pad2,
  shippedEtaLabel,
  supplyStandardLabels,
  SUPPLY_STATUS_LABELS,
  SUPPLY_STATUS_ORDER,
  SUPPLY_STATUS_TONES,
} from '@/utils/supply'
import SupplyLogisticsDialog from './SupplyLogisticsDialog.vue'
import SupplyTraceDrawer from './SupplyTraceDrawer.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId: number | null
}>()

const emit = defineEmits<{
  refresh: []
}>()

type ReceiptFilter = 'all' | SupplyRequestStatus

const activeFilter = ref<ReceiptFilter>('shipped')
const receivingId = ref<number | null>(null)
const bulkReceiving = ref(false)
const selectedIds = ref<number[]>([])
const traceOpen = ref(false)
const traceItem = ref<SupplyRequest | null>(null)
const logisticsOpen = ref(false)
const logisticsItem = ref<SupplyRequest | null>(null)

const store = computed(() => props.dashboard?.stores?.[0] || null)
const collaboration = computed(() => props.dashboard?.collaboration?.store || null)
const supplier = computed(() => collaboration.value?.supplier || null)
const scope = computed(() =>
  props.storeId ? { role: 'store' as const, store_id: props.storeId } : undefined,
)
const requests = computed(() => props.dashboard?.requests || [])
const counts = computed(() => countSupplyStatuses(requests.value))
const totalRequests = computed(() => requests.value.length)
const shipped = computed(() => requests.value.filter((item) => item.status === 'shipped'))
const received = computed(() => requests.value.filter((item) => item.status === 'received'))
const metrics = computed(() => props.dashboard?.metrics || null)

const filters = computed<Array<{ key: ReceiptFilter; label: string; count: number; hint: string }>>(() => [
  { key: 'all', label: '全部记录', count: totalRequests.value, hint: '本店全部要货流转记录' },
  ...SUPPLY_STATUS_ORDER.map((key) => ({
    key,
    label: SUPPLY_STATUS_LABELS[key],
    count: counts.value[key],
    hint:
      key === 'pending'
        ? '等待供货商接单，暂不能签收'
        : key === 'accepted'
          ? '供货商已接单，等待锁定批次'
          : key === 'allocating'
            ? '供货商已确认配货，等待装车'
            : key === 'shipped'
              ? '供货商已发货，等待门店验收'
              : '本店已确认收货，可查看批次溯源',
  })),
])

const filtered = computed(() => {
  if (activeFilter.value === 'all') return requests.value
  return requests.value.filter((item) => item.status === activeFilter.value)
})

const activeHint = computed(
  () => filters.value.find((item) => item.key === activeFilter.value)?.hint || '',
)

const traceStandards = computed(() =>
  traceItem.value ? supplyStandardLabels(traceItem.value.category) : [],
)

const recentReceived = computed(() =>
  [...received.value]
    .sort((a, b) => String(b.received_at || '').localeCompare(String(a.received_at || '')))
    .slice(0, 4),
)

const allShippedSelected = computed(
  () => shipped.value.length > 0 && shipped.value.every((item) => selectedIds.value.includes(item.id)),
)

const nextSuggestion = computed(() => {
  if (shipped.value.length) {
    return `有 ${shipped.value.length} 单已发货待签收，建议先核对运单号、批次效期与到货温度，再批量签收。`
  }
  if (counts.value.allocating) {
    return `有 ${counts.value.allocating} 单配货中，建议提前安排收货人与冷库库位，等待供货商发货。`
  }
  if (counts.value.pending || counts.value.accepted) {
    return `有 ${counts.value.pending + counts.value.accepted} 单待接单/已接单，可在「本店要货」查看供方配货进度。`
  }
  return '本店暂无在途批次；可在「本店要货」提交新需求，供货商接单后会同步到这里。'
})

watch(activeFilter, () => {
  selectedIds.value = []
})

function formatTime(value: string | null | undefined): string {
  return formatSupplyTime(value)
}

function toggleSelected(id: number) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id]
}

function toggleAllShipped() {
  selectedIds.value = allShippedSelected.value ? [] : shipped.value.map((item) => item.id)
}

async function confirmReceive(item: SupplyRequest) {
  try {
    await ElMessageBox.confirm(
      `确认「${item.ingredient_name}」${item.supplier_quantity ?? item.quantity}${item.unit} 已到店并完成验收？批次 ${item.batch_no || '待补充'}。`,
      '确认签收',
      { confirmButtonText: '确认签收', cancelButtonText: '再核对一下', type: 'warning' },
    )
  } catch {
    return
  }
  receivingId.value = item.id
  try {
    await supplyApi.receive(item.id, scope.value)
    ElMessage.success('已签收，本店 KPI、履约率、步骤条与批次溯源已同步')
    selectedIds.value = selectedIds.value.filter((id) => id !== item.id)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '签收失败')
  } finally {
    receivingId.value = null
  }
}

async function bulkReceive() {
  const targets = shipped.value.filter((item) => selectedIds.value.includes(item.id))
  if (!targets.length) {
    ElMessage.warning('请先勾选需要签收的已发货记录')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认批量签收 ${targets.length} 单？系统将逐单核对状态并同步供货商与批次溯源。`,
      '批量签收',
      { confirmButtonText: `签收 ${targets.length} 单`, cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  bulkReceiving.value = true
  let success = 0
  const failed: string[] = []
  for (const item of targets) {
    try {
      await supplyApi.receive(item.id, scope.value)
      success += 1
      selectedIds.value = selectedIds.value.filter((id) => id !== item.id)
    } catch (error) {
      failed.push(`${item.request_no}：${error instanceof Error ? error.message : '签收失败'}`)
    }
  }
  bulkReceiving.value = false
  if (success) {
    ElMessage.success(`已批量签收 ${success} 单，KPI 与批次状态已同步`)
    emit('refresh')
  }
  if (failed.length) {
    ElMessage.warning(`有 ${failed.length} 单未签收：${failed.slice(0, 2).join('；')}`)
  }
}

function openTrace(item: SupplyRequest) {
  traceItem.value = item
  traceOpen.value = true
}

function openLogistics(item: SupplyRequest) {
  logisticsItem.value = item
  logisticsOpen.value = true
}

function copyTracking(item: SupplyRequest) {
  void copyText(item.tracking_no, '物流单号已复制')
}

function exportReceipts() {
  if (!filtered.value.length) {
    ElMessage.warning('当前筛选下没有可导出的记录')
    return
  }
  const now = new Date()
  const stamp = `${now.getFullYear()}${pad2(now.getMonth() + 1)}${pad2(now.getDate())}`
  downloadCsv(
    `本店配货签收_${stamp}.csv`,
    ['单号', '门店', '食材', '要货数量', '状态', '供货商', '物流公司', '运单号', '发货时间', '预计到货', '批次号', '批次到期'],
    filtered.value.map((item) => [
      item.request_no,
      item.store_name,
      item.ingredient_name,
      `${item.quantity}${item.unit}`,
      SUPPLY_STATUS_LABELS[item.status],
      item.supplier_name,
      item.carrier,
      item.tracking_no,
      item.shipped_at ? formatSupplyTime(item.shipped_at) : '',
      item.status === 'shipped' ? shippedEtaLabel(item) : formatSupplyTime(item.estimated_arrival_at),
      item.batch_no,
      item.batch_expiry_at ? formatSupplyTime(item.batch_expiry_at) : '',
    ]),
  )
  ElMessage.success(`已导出 ${filtered.value.length} 条签收记录`)
}
</script>

<template>
  <section id="supply-receipt-workspace" class="receipt-panel" aria-label="本店配货签收">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">RECEIPT WORKSPACE · 03</span>
        <h2>配货签收</h2>
        <p>只显示本店在途、配货中与已签收记录；签收后同步更新 KPI、履约率、步骤条与批次溯源。</p>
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
      <section class="receipt-kpis" aria-label="本店签收指标">
        <article class="receipt-kpi primary">
          <span>待签收</span>
          <strong>{{ counts.shipped }}</strong>
          <small>供货商已发货，等待验收</small>
        </article>
        <article class="receipt-kpi">
          <span>配货中</span>
          <strong>{{ counts.allocating }}</strong>
          <small>已锁定批次，等待装车</small>
        </article>
        <article class="receipt-kpi">
          <span>今日签收</span>
          <strong>{{ metrics?.today_received ?? 0 }}</strong>
          <small>本店今日已验收单数</small>
        </article>
        <article class="receipt-kpi">
          <span>累计签收</span>
          <strong>{{ counts.received }}</strong>
          <small>累计需求 {{ totalRequests }} 单 · 履约 {{ totalRequests ? Math.round((counts.received / totalRequests) * 1000) / 10 : 0 }}%</small>
        </article>
      </section>

      <div class="status-strip" aria-label="本店需求状态合计">
        <span>状态合计</span>
        <button
          v-for="key in SUPPLY_STATUS_ORDER"
          :key="key"
          type="button"
          class="status-chip"
          :class="[`tone-${SUPPLY_STATUS_TONES[key]}`, { active: activeFilter === key }]"
          @click="activeFilter = key"
        >
          {{ SUPPLY_STATUS_LABELS[key] }} <b>{{ counts[key] }}</b>
        </button>
        <em>合计 {{ totalRequests }} 单</em>
      </div>

      <section class="receipt-board">
        <header class="board-head">
          <div class="filter-tabs" role="tablist" aria-label="签收状态筛选">
            <button
              v-for="item in filters"
              :key="item.key"
              type="button"
              role="tab"
              :aria-selected="activeFilter === item.key"
              :class="{ active: activeFilter === item.key }"
              @click="activeFilter = item.key"
            >
              {{ item.label }}
              <span>{{ item.count }}</span>
            </button>
          </div>
          <span class="board-note">{{ activeHint }}</span>
        </header>

        <div class="receipt-toolbar">
          <div class="bulk-tools">
            <label class="select-all">
              <input
                type="checkbox"
                :checked="allShippedSelected"
                :disabled="!shipped.length"
                @change="toggleAllShipped"
              />
              全选待签收（{{ shipped.length }}）
            </label>
            <button
              type="button"
              class="bulk-btn"
              :disabled="!selectedIds.length || bulkReceiving"
              @click="bulkReceive"
            >
              <el-icon><Finished /></el-icon>
              {{ bulkReceiving ? '批量签收中…' : `批量签收（${selectedIds.length}）` }}
            </button>
          </div>
          <div class="export-tools">
            <button type="button" class="ghost-btn" @click="exportReceipts">
              <el-icon><Download /></el-icon>
              导出当前记录
            </button>
          </div>
        </div>

        <div v-if="filtered.length" class="receipt-list">
          <article v-for="item in filtered" :key="item.id" class="receipt-row">
            <div class="receipt-main">
              <div class="receipt-title">
                <input
                  v-if="item.status === 'shipped'"
                  type="checkbox"
                  class="row-check"
                  :checked="selectedIds.includes(item.id)"
                  :aria-label="`选择 ${item.request_no}`"
                  @change="toggleSelected(item.id)"
                />
                <strong>{{ item.ingredient_name }}</strong>
                <span class="status-pill" :class="`status-${item.status}`">{{ SUPPLY_STATUS_LABELS[item.status] }}</span>
                <span v-if="item.urgency === 'urgent'" class="urgent-pill">加急</span>
                <span v-if="item.near_expiry" class="near-pill">临期优先</span>
              </div>
              <div class="receipt-meta">
                <span>{{ item.request_no }}</span>
                <span>要货 {{ item.quantity }}{{ item.unit }}</span>
                <span v-if="item.supplier_quantity != null">配货 {{ item.supplier_quantity }}{{ item.unit }}</span>
                <span>期望到货 {{ formatTime(item.expected_at) }}</span>
              </div>
              <div class="receipt-batch">
                <span v-if="item.batch_no"><el-icon><Box /></el-icon> 批次 {{ item.batch_no }}</span>
                <span v-if="item.trace_origin"><el-icon><Location /></el-icon> {{ item.trace_origin }}</span>
                <span v-if="item.batch_expiry_at" :class="{ 'expiry-warn': item.near_expiry }">
                  <el-icon><Timer /></el-icon> 到期 {{ formatTime(item.batch_expiry_at) }}
                </span>
              </div>
              <div v-if="item.carrier || item.tracking_no" class="receipt-logistics">
                <span><el-icon><Van /></el-icon> {{ logisticsSummary(item) }}</span>
                <span v-if="item.shipped_at">发货 {{ formatTime(item.shipped_at) }}</span>
                <span v-if="item.status === 'shipped'">预计到货 {{ shippedEtaLabel(item) }}</span>
                <button type="button" class="link-btn" @click="openLogistics(item)">查看物流</button>
                <button v-if="item.tracking_no" type="button" class="link-btn" @click="copyTracking(item)">
                  复制单号
                </button>
              </div>
            </div>
            <div class="receipt-actions">
              <button type="button" class="ghost-btn" @click="openTrace(item)">
                查看溯源
              </button>
              <button
                v-if="item.status === 'shipped'"
                type="button"
                class="receive-btn"
                :disabled="receivingId === item.id || bulkReceiving"
                @click="confirmReceive(item)"
              >
                <el-icon><CircleCheck /></el-icon>
                {{ receivingId === item.id ? '签收中…' : '确认签收' }}
              </button>
              <span v-else-if="item.status === 'received'" class="received-note">
                <el-icon><CircleCheck /></el-icon>
                {{ formatTime(item.received_at) }} 已签收
              </span>
              <span v-else class="waiting-note">
                {{ item.status === 'pending' ? '等待供货商接单' : item.status === 'accepted' ? '等待锁定批次' : '等待供货商发货' }}
              </span>
            </div>
          </article>
        </div>

        <div v-else class="empty-receipt">
          <span class="empty-icon"><el-icon><Finished /></el-icon></span>
          <strong>
            {{
              activeFilter === 'shipped'
                ? '暂无待签收批次'
                : activeFilter === 'all'
                  ? '本店还没有要货记录'
                  : `暂无${filters.find((item) => item.key === activeFilter)?.label || ''}记录`
            }}
          </strong>
          <p>{{ nextSuggestion }}</p>
          <button type="button" class="empty-action" @click="emit('refresh')">刷新同步</button>
        </div>
      </section>

      <div class="receipt-bottom">
        <section class="next-card">
          <span class="next-icon"><el-icon><MagicStick /></el-icon></span>
          <div>
            <strong>下一步建议</strong>
            <p>{{ nextSuggestion }}</p>
          </div>
        </section>

        <section class="recent-received">
          <header>
            <div>
              <span class="section-kicker">RECENT RECEIPTS</span>
              <h3>最近签收</h3>
            </div>
            <button type="button" class="link-btn" @click="activeFilter = 'received'">查看全部</button>
          </header>
          <div v-if="recentReceived.length" class="recent-list">
            <button
              v-for="item in recentReceived"
              :key="item.id"
              type="button"
              class="recent-row"
              @click="openTrace(item)"
            >
              <span>
                <strong>{{ item.ingredient_name }}</strong>
                <small>{{ item.batch_no || '批次待补' }} · {{ formatTime(item.received_at) }}</small>
              </span>
              <span class="recent-qty">{{ item.supplier_quantity ?? item.quantity }}{{ item.unit }}</span>
            </button>
          </div>
          <p v-else class="recent-empty">还没有签收记录；完成第一笔签收后会自动出现在这里。</p>
        </section>
      </div>
    </template>

    <SupplyLogisticsDialog
      v-model="logisticsOpen"
      :item="logisticsItem"
      title="本店物流与批次"
    />

    <SupplyTraceDrawer
      v-model="traceOpen"
      :title="traceItem ? `${traceItem.ingredient_name} · 本店批次溯源` : '本店批次溯源'"
      :subtitle="traceItem ? `${traceItem.request_no} · ${traceItem.store_name}` : ''"
      :refs="traceItem?.knowledge_refs || []"
      :batch-no="traceItem?.batch_no || ''"
      :batch-expiry="traceItem?.batch_expiry_at || null"
      :trace-origin="traceItem?.trace_origin || ''"
      :trace-code="traceItem?.trace_code || ''"
      :supplier-name="traceItem?.supplier_name || ''"
      :store-names="traceItem?.store_name || ''"
      :status-label="traceItem?.status_label || ''"
      :standards="traceStandards"
    />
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
  max-width: 760px;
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
  background: linear-gradient(145deg, #103f32, #176a54);
  color: #effbf5;
  border-color: transparent;
}

.receipt-kpi.primary::before {
  background: #65d3a4;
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

.receipt-kpi small {
  color: #94a89c;
  font-size: 9px;
}

.status-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 11px;
  border: 1px solid #e2ece6;
  border-radius: 12px;
  background: #fbfdfb;
}

.status-strip > span {
  margin-right: 3px;
  color: #8b9f93;
  font-size: 9px;
  font-weight: 700;
}

.status-strip > em {
  margin-left: auto;
  color: #5f7d6d;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
}

.status-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: #f0f6f2;
  color: #607a6a;
  font: inherit;
  font-size: 9px;
  cursor: pointer;
}

.status-chip b {
  font-size: 10px;
}

.status-chip.active {
  border-color: #8cc8ab;
  box-shadow: 0 0 0 2px rgba(80, 168, 128, 0.1);
}

.status-chip.tone-amber { background: #fff5e3; color: #9a6b26; }
.status-chip.tone-teal { background: #e4f6ef; color: #23755c; }
.status-chip.tone-indigo { background: #eef0fb; color: #555fa8; }
.status-chip.tone-blue { background: #eaf3fb; color: #396f9d; }
.status-chip.tone-green { background: #e8f7ee; color: #2a7c59; }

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

.receipt-list {
  max-height: min(52vh, 520px);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.receipt-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 16px;
  border-bottom: 1px solid #f0f5f2;
}

.receipt-row:last-child {
  border-bottom: 0;
}

.receipt-main {
  min-width: 0;
}

.receipt-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.row-check {
  width: 13px;
  height: 13px;
  margin: 0;
  accent-color: #238764;
}

.receipt-title strong {
  color: #234b39;
  font-size: 13px;
}

.status-pill,
.urgent-pill,
.near-pill {
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 8px;
  font-weight: 700;
}

.status-pill.status-pending { background: #fff5e3; color: #9a6b26; }
.status-pill.status-accepted { background: #e4f6ef; color: #23755c; }
.status-pill.status-allocating { background: #edf5ff; color: #2f6ca8; }
.status-pill.status-shipped { background: #eef1ff; color: #4b5caf; }
.status-pill.status-received { background: #e8f7ee; color: #2a7c59; }
.urgent-pill { background: #fdecea; color: #b54b36; }
.near-pill { background: #fff4e2; color: #9a6824; }

.receipt-meta,
.receipt-batch,
.receipt-logistics {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 12px;
  margin-top: 5px;
  color: #91a397;
  font-size: 9px;
}

.receipt-batch span,
.receipt-logistics span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.receipt-logistics {
  color: #487764;
}

.receipt-batch .expiry-warn {
  color: #a16b22;
  font-weight: 700;
}

.link-btn {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font: inherit;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.link-btn:hover {
  text-decoration: underline;
}

.receipt-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 7px;
  flex: 0 0 auto;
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

.received-note,
.waiting-note {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: #779084;
  font-size: 9px;
}

.received-note {
  color: #2a7d59;
}

.empty-receipt {
  display: flex;
  align-items: center;
  flex-direction: column;
  gap: 5px;
  padding: 30px 20px;
  text-align: center;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: #f0f7f3;
  color: #7ca18e;
  font-size: 19px;
}

.empty-receipt strong {
  color: #446452;
  font-size: 12px;
}

.empty-receipt p {
  max-width: 480px;
  margin: 0;
  color: #93a79a;
  font-size: 10px;
  line-height: 1.65;
}

.empty-action {
  margin-top: 3px;
}

.receipt-bottom {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 12px;
}

.next-card,
.recent-received {
  padding: 13px 15px;
  border: 1px solid #e2ece6;
  border-radius: 14px;
  background: #fff;
}

.next-card {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  background: #f9fdfb;
}

.next-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: 9px;
  background: #e7f7ef;
  color: #23835f;
}

.next-card strong {
  color: #2b5943;
  font-size: 11px;
}

.next-card p {
  margin: 3px 0 0;
  color: #789184;
  font-size: 10px;
  line-height: 1.65;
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

.recent-list {
  display: flex;
  flex-direction: column;
  margin-top: 6px;
}

.recent-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 6px 0;
  border: 0;
  border-bottom: 1px solid #f1f5f2;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.recent-row:last-child {
  border-bottom: 0;
}

.recent-row strong {
  display: block;
  color: #3c604c;
  font-size: 10px;
}

.recent-row small {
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

.recent-empty {
  margin: 9px 0 0;
  color: #9aaca1;
  font-size: 10px;
}

@media (max-width: 1100px) {
  .receipt-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .receipt-bottom {
    grid-template-columns: 1fr;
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

  .receipt-row {
    flex-direction: column;
  }

  .receipt-actions {
    justify-content: flex-start;
  }

}

@media (max-width: 520px) {
  .receipt-kpis {
    grid-template-columns: 1fr;
  }
}
</style>
