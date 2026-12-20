<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyRequest, SupplyRequestStatus } from '@/api/types'
import SupplyTraceDrawer from './SupplyTraceDrawer.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId: number | null
}>()

const emit = defineEmits<{
  refresh: []
}>()

type ReceiptFilter = 'shipped' | 'allocating' | 'received'

const activeFilter = ref<ReceiptFilter>('shipped')
const receivingId = ref<number | null>(null)
const traceOpen = ref(false)
const traceItem = ref<SupplyRequest | null>(null)

const store = computed(() => props.dashboard?.stores?.[0] || null)
const scope = computed(() =>
  props.storeId ? { role: 'store' as const, store_id: props.storeId } : undefined,
)
const requests = computed(() => props.dashboard?.requests || [])
const shipped = computed(() => requests.value.filter((item) => item.status === 'shipped'))
const allocating = computed(() => requests.value.filter((item) => item.status === 'allocating'))
const received = computed(() => requests.value.filter((item) => item.status === 'received'))
const metrics = computed(() => props.dashboard?.metrics || null)

const filtered = computed(() => {
  if (activeFilter.value === 'shipped') return shipped.value
  if (activeFilter.value === 'allocating') return allocating.value
  return received.value
})

const filters: { key: ReceiptFilter; label: string; count: number; hint: string }[] = [
  { key: 'shipped', label: '待签收', count: 0, hint: '供货商已发货，等待门店验收' },
  { key: 'allocating', label: '配货中', count: 0, hint: '供货商已确认配货，等待装车' },
  { key: 'received', label: '已签收', count: 0, hint: '本店已确认收货，可查看批次溯源' },
]

const filterCards = computed(() =>
  filters.map((item) => ({
    ...item,
    count:
      item.key === 'shipped'
        ? shipped.value.length
        : item.key === 'allocating'
          ? allocating.value.length
          : received.value.length,
  })),
)

const statusLabel: Record<SupplyRequestStatus, string> = {
  pending: '待接单',
  accepted: '已接单',
  allocating: '配货中',
  shipped: '已发货',
  received: '已签收',
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

async function confirmReceive(item: SupplyRequest) {
  try {
    await ElMessageBox.confirm(
      `确认「${item.ingredient_name}」${item.supplier_quantity ?? item.quantity}${item.unit} 已到店并完成验收？`,
      '确认签收',
      { confirmButtonText: '确认签收', cancelButtonText: '再核对一下', type: 'warning' },
    )
  } catch {
    return
  }
  receivingId.value = item.id
  try {
    await supplyApi.receive(item.id, scope.value)
    ElMessage.success('已签收，本店配货进度与溯源数据已同步')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '签收失败')
  } finally {
    receivingId.value = null
  }
}

function openTrace(item: SupplyRequest) {
  traceItem.value = item
  traceOpen.value = true
}
</script>

<template>
  <section id="supply-receipt-workspace" class="receipt-panel" aria-label="本店配货签收">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">RECEIPT WORKSPACE · 03</span>
        <h2>配货签收</h2>
        <p>只显示本店在途、配货中与已签收记录；签收动作会同步给供货商，并生成本店批次溯源。</p>
      </div>
      <div class="sync-line">
        <span class="scope-badge">本店签收 · {{ store?.name || '当前门店' }}</span>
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
          <strong>{{ shipped.length }}</strong>
          <small>供货商已发货批次</small>
        </article>
        <article class="receipt-kpi">
          <span>配货中</span>
          <strong>{{ allocating.length }}</strong>
          <small>已确认配货、待装车</small>
        </article>
        <article class="receipt-kpi">
          <span>今日签收</span>
          <strong>{{ metrics?.today_received ?? 0 }}</strong>
          <small>本店今日已验收单数</small>
        </article>
        <article class="receipt-kpi">
          <span>累计签收</span>
          <strong>{{ metrics?.received ?? received.length }}</strong>
          <small>累计需求 {{ metrics?.requests ?? requests.length }} 单</small>
        </article>
      </section>

      <section class="receipt-board">
        <header class="board-head">
          <div class="filter-tabs" role="tablist" aria-label="签收状态筛选">
            <button
              v-for="item in filterCards"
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
          <span class="board-note">{{ filterCards.find((item) => item.key === activeFilter)?.hint }}</span>
        </header>

        <div v-if="filtered.length" class="receipt-list">
          <article v-for="item in filtered" :key="item.id" class="receipt-row">
            <div class="receipt-main">
              <div class="receipt-title">
                <strong>{{ item.ingredient_name }}</strong>
                <span class="status-pill" :class="`status-${item.status}`">{{ statusLabel[item.status] }}</span>
                <span v-if="item.urgency === 'urgent'" class="urgent-pill">加急</span>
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
                <span v-if="item.expected_ship_at"><el-icon><Van /></el-icon> 预计发车 {{ formatTime(item.expected_ship_at) }}</span>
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
                :disabled="receivingId === item.id"
                @click="confirmReceive(item)"
              >
                <el-icon><CircleCheck /></el-icon>
                {{ receivingId === item.id ? '签收中…' : '确认签收' }}
              </button>
              <span v-else-if="item.status === 'received'" class="received-note">
                <el-icon><CircleCheck /></el-icon>
                已签收
              </span>
              <span v-else class="waiting-note">等待供货商发货</span>
            </div>
          </article>
        </div>

        <div v-else class="empty-receipt">
          <span class="empty-icon"><el-icon><Finished /></el-icon></span>
          <strong>
            {{
              activeFilter === 'shipped'
                ? '暂无待签收批次'
                : activeFilter === 'allocating'
                  ? '暂无配货中的记录'
                  : '本店还没有已签收记录'
            }}
          </strong>
          <p>供货商确认配货或发货后，本店会实时同步在这里；本店只看到自己的订单。</p>
        </div>
      </section>
    </template>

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
    />
  </section>
</template>

<style scoped>
.receipt-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 16px;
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
  gap: 7px;
  color: #8ca095;
  font-size: 9px;
}

.scope-badge {
  padding: 5px 9px;
  border-radius: 999px;
  background: #e8f6ee;
  color: #287c5b;
  font-weight: 700;
}

.sync-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #2eb47c;
}

.sync-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border: 1px solid #d5e6db;
  border-radius: 7px;
  background: #fff;
  color: #4e7561;
  font-size: 9px;
  cursor: pointer;
}

.receipt-kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.receipt-kpi {
  position: relative;
  overflow: hidden;
  padding: 13px 14px;
  border: 1px solid #e2ece6;
  border-radius: 14px;
  background: #fff;
}

.receipt-kpi::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: #b9d6c4;
}

.receipt-kpi.primary::before {
  background: #d49318;
}

.receipt-kpi span {
  color: #83988c;
  font-size: 9px;
}

.receipt-kpi strong {
  display: block;
  margin: 3px 0 2px;
  color: #193f2f;
  font-size: 24px;
  line-height: 1;
}

.receipt-kpi small {
  color: #9aac9f;
  font-size: 8px;
}

.receipt-board {
  border: 1px solid #e1ebe5;
  border-radius: 17px;
  background: #fff;
  box-shadow: 0 10px 28px rgba(25, 65, 46, 0.04);
}

.board-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 15px;
  border-bottom: 1px solid #edf2ee;
}

.filter-tabs {
  display: flex;
  gap: 4px;
}

.filter-tabs button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #70887b;
  font-size: 10px;
  font-weight: 650;
  cursor: pointer;
}

.filter-tabs button span {
  padding: 1px 5px;
  border-radius: 999px;
  background: #edf4ef;
  color: #7b9385;
  font-size: 8px;
}

.filter-tabs button.active {
  background: #176d52;
  color: #fff;
}

.filter-tabs button.active span {
  background: rgba(255, 255, 255, 0.18);
  color: #e8fff4;
}

.board-note {
  color: #95a89d;
  font-size: 8px;
}

.receipt-list {
  display: flex;
  flex-direction: column;
}

.receipt-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 15px;
  border-bottom: 1px solid #f0f4f1;
}

.receipt-row:last-child {
  border-bottom: 0;
}

.receipt-main {
  flex: 1;
  min-width: 0;
}

.receipt-title {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.receipt-title strong {
  color: #1f4937;
  font-size: 12px;
}

.status-pill,
.urgent-pill {
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 8px;
  font-weight: 700;
}

.status-shipped {
  background: #e6f1fb;
  color: #326d9e;
}

.status-allocating {
  background: #edeefb;
  color: #535fa8;
}

.status-received {
  background: #e5f6ec;
  color: #267854;
}

.status-pending {
  background: #fff3df;
  color: #9b6b24;
}

.urgent-pill {
  background: #fff0ed;
  color: #b55b45;
}

.receipt-meta,
.receipt-batch {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  margin-top: 4px;
  color: #8b9f93;
  font-size: 8px;
}

.receipt-batch span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.receipt-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 6px;
}

.ghost-btn {
  padding: 5px 8px;
  border: 1px solid #d9e7df;
  border-radius: 7px;
  background: #fff;
  color: #527761;
  font-size: 9px;
  cursor: pointer;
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
  font-size: 8px;
}

.received-note {
  color: #2a7d59;
}

.empty-receipt {
  display: flex;
  align-items: center;
  flex-direction: column;
  gap: 4px;
  padding: 36px 20px;
  text-align: center;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  margin-bottom: 4px;
  border-radius: 12px;
  background: #edf6f0;
  color: #3b8668;
  font-size: 18px;
}

.empty-receipt strong {
  color: #476756;
  font-size: 11px;
}

.empty-receipt p {
  max-width: 380px;
  margin: 0;
  color: #95a89d;
  font-size: 9px;
  line-height: 1.6;
}

@media (max-width: 900px) {
  .panel-intro {
    align-items: flex-start;
    flex-direction: column;
  }

  .receipt-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 620px) {
  .receipt-row {
    align-items: flex-start;
    flex-direction: column;
  }

  .receipt-actions {
    width: 100%;
  }

  .receipt-actions button {
    flex: 1;
    justify-content: center;
  }

  .board-head {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-tabs {
    width: 100%;
  }

  .filter-tabs button {
    flex: 1;
    justify-content: center;
  }
}
</style>
