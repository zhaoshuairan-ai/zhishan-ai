<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyDashboard, SupplyRequestStatus } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import {
  countSupplyStatuses,
  isOpenSupplyRequest,
  supplyQuantityLabel,
  SUPPLY_STATUS_LABELS,
  SUPPLY_STATUS_ORDER,
} from '@/utils/supply'
import { isTodaySupplyTime } from '@/utils/supplyBatches'
import SupplyStoreBindingCard from './SupplyStoreBindingCard.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId: number | null
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [view: SupplyPortalView, status?: SupplyRequestStatus]
  'open-receipt': [payload: { requestId?: number; batchNo?: string }]
  'open-trace': [payload: { requestId?: number; batchNo?: string }]
}>()

const store = computed(() => props.dashboard?.stores?.[0] || null)
const collaboration = computed(() => props.dashboard?.collaboration?.store || null)
const requests = computed(() =>
  [...(props.dashboard?.requests || [])].sort((a, b) =>
    String(b.created_at || '').localeCompare(String(a.created_at || '')),
  ),
)
const recent = computed(() => requests.value.slice(0, 5))
// 所有门店端数字都从同一份 dashboard.requests 计算，杜绝 KPI / 步骤条 / 列表三套口径。
const counts = computed(() => countSupplyStatuses(requests.value))
const totalRequests = computed(() => requests.value.length)
const todayReceived = computed(
  () =>
    requests.value.filter(
      (item) => item.status === 'received' && isTodaySupplyTime(item.received_at),
    ).length,
)
const todayRequests = computed(
  () => requests.value.filter((item) => isTodaySupplyTime(item.created_at)).length,
)
const flowSteps = computed(() =>
  SUPPLY_STATUS_ORDER.map((key) => ({
    key,
    label: SUPPLY_STATUS_LABELS[key],
    count: counts.value[key],
    hint:
      key === 'pending'
        ? '等待供货商接单'
        : key === 'accepted'
          ? '供货商已接单，待锁定批次'
          : key === 'allocating'
            ? '已锁定批次，等待发货'
            : key === 'shipped'
              ? '在途，等待门店签收'
              : '本店验收完成，可查批次',
  })),
)
const flowSum = computed(() => SUPPLY_STATUS_ORDER.reduce((sum, key) => sum + counts.value[key], 0))
const fulfillment = computed(() =>
  totalRequests.value ? Math.round((counts.value.received / totalRequests.value) * 1000) / 10 : 0,
)
const pendingReceipts = computed(() => counts.value.shipped)
const openRequestRows = computed(() => requests.value.filter(isOpenSupplyRequest))
const openRequests = computed(() => openRequestRows.value.length)

function localDateKey(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** 未完成需求中跨日未处理的部分，必须在卡片上明确标注，避免与总部“当日口径”误读。 */
const historicalOpen = computed(() => {
  const today = localDateKey(new Date().toISOString())
  return openRequestRows.value.filter((item) => {
    const created = localDateKey(item.created_at)
    return Boolean(created && today && created < today)
  }).length
})

const openScopeNote = computed(() =>
  historicalOpen.value
    ? `含历史跨日 ${historicalOpen.value} 单 · 总计 ${openRequests.value} 单`
    : '全部为今日/进行中 · 不含已签收',
)
/** KPI 副文案必须直接展开四种未完成状态，不再使用“进行中”这类模糊口径。 */
const openBreakdown = computed(
  () =>
    `未完成需求 ${openRequests.value} 单（待接单 ${counts.value.pending}/已接单 ${counts.value.accepted}/配货中 ${counts.value.allocating}/已发货 ${counts.value.shipped}，不含已签收）`,
)

function openRecent(item: (typeof recent.value)[number]): void {
  if (item.status === 'shipped') {
    emit('open-receipt', { requestId: item.id, batchNo: item.batch_no || undefined })
    return
  }
  if (item.status === 'received') {
    emit('open-trace', { requestId: item.id, batchNo: item.batch_no || undefined })
    return
  }
  emit('navigate', 'store', item.status)
}

function navigateForStatus(status: string): void {
  // 已发货进入签收页；已签收进入只读溯源档案；其余状态进入要货列表并预设筛选。
  if (status === 'shipped') {
    emit('navigate', 'receipt')
    return
  }
  if (status === 'received') {
    emit('navigate', 'trace')
    return
  }
  emit('navigate', 'store', status as SupplyRequestStatus)
}

const statusTone: Record<string, string> = {
  pending: 'amber',
  accepted: 'teal',
  allocating: 'indigo',
  shipped: 'blue',
  received: 'green',
}

function shortDate(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}
</script>

<template>
  <section class="store-overview" aria-label="本店概览">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">STORE OVERVIEW · 00</span>
        <h2>门店概览</h2>
        <p>只看 {{ store?.name || '本店' }} 自己的要货、配货进度与签收结果；其他门店与供货商全局库存不可见。</p>
      </div>
      <div class="head-actions">
        <span class="scope-badge">本店口径 · {{ store?.name || '当前门店' }}</span>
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
      <SupplyStoreBindingCard
        :collaboration="collaboration"
        :store-id="props.storeId"
        :store-name="store?.name"
        :loading="props.loading"
        @joined="emit('refresh')"
      />

      <section class="overview-kpis" aria-label="本店核心指标">
        <article class="overview-kpi">
          <span class="kpi-label">今日已签收</span>
          <strong>{{ todayReceived }}<em>单</em></strong>
          <small>今日新需求 {{ todayRequests }} 单 · 累计 {{ totalRequests }} 单</small>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">未完成需求</span>
          <strong>{{ openRequests }}<em>单</em></strong>
          <small :title="openScopeNote">{{ openBreakdown }}</small>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">待签收</span>
          <strong>{{ pendingReceipts }}<em>单</em></strong>
          <small>已发货在途 · 等待本店验收</small>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">履约完成率</span>
          <strong>{{ fulfillment }}<em>%</em></strong>
          <small>已签收 {{ counts.received }} / 累计 {{ totalRequests }}</small>
          <div class="mini-bar"><i :style="{ width: `${Math.min(fulfillment, 100)}%` }" /></div>
        </article>
      </section>

      <div class="overview-grid">
        <section class="progress-card">
          <header>
            <div>
              <span class="card-kicker">FULFILLMENT FLOW</span>
              <h3>本店配货进度</h3>
            </div>
            <button type="button" class="text-btn" @click="emit('navigate', 'receipt')">
              去签收 <el-icon><ArrowRight /></el-icon>
            </button>
          </header>
          <div class="flow-steps">
            <div
              v-for="(step, index) in flowSteps"
              :key="step.key"
              class="flow-step"
              :class="{ done: step.count > 0 }"
              role="button"
              tabindex="0"
              :aria-label="`查看${step.label} ${step.count} 单`"
              @click="navigateForStatus(step.key)"
              @keydown.enter.prevent="navigateForStatus(step.key)"
              @keydown.space.prevent="navigateForStatus(step.key)"
            >
              <span>{{ String(index + 1).padStart(2, '0') }}</span>
              <strong>{{ step.label }}</strong>
              <em>{{ step.count }} 单</em>
              <small>{{ step.hint }}</small>
            </div>
          </div>
          <p class="flow-total">
            五个状态合计 <b>{{ flowSum }}</b> 单 = 累计需求 <b>{{ totalRequests }}</b> 单
            <span>（待接单 + 已接单 + 配货中 + 已发货 + 已签收，不重复累计）</span>
          </p>
          <div class="quick-actions">
            <button type="button" @click="emit('navigate', 'store')">
              <el-icon><Shop /></el-icon> 新增本店要货
            </button>
            <button type="button" @click="emit('navigate', 'receipt')">
              <el-icon><Finished /></el-icon> 配货签收
            </button>
            <button type="button" @click="emit('navigate', 'trace')">
              <el-icon><Box /></el-icon> 本店溯源
            </button>
          </div>
        </section>

        <section class="recent-card">
          <header>
            <div>
              <span class="card-kicker">RECENT REQUESTS</span>
              <h3>本店最近要货</h3>
            </div>
            <button type="button" class="text-btn" @click="emit('navigate', 'store')">
              全部要货 <el-icon><ArrowRight /></el-icon>
            </button>
          </header>
          <div v-if="recent.length" class="recent-list">
            <button
              v-for="item in recent"
              :key="item.id"
              type="button"
              class="recent-row"
              :title="item.status === 'shipped' ? '去配货签收定位该需求' : item.status === 'received' ? '去本店溯源查看批次' : '去本店要货查看需求'"
              @click="openRecent(item)"
            >
              <span class="recent-main">
                <strong>{{ item.ingredient_name }}</strong>
                <small>
                  {{ item.request_no }} ·
                  {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
                </small>
              </span>
              <span class="recent-status" :class="`tone-${statusTone[item.status]}`">
                {{ item.status_label }}
              </span>
              <span class="recent-time">{{ shortDate(item.created_at) }}</span>
            </button>
          </div>
          <p v-else class="empty-note">本店还没有要货记录，绑定供货商后可提交第一条需求。</p>
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.store-overview {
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

.head-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}

.scope-badge {
  padding: 5px 9px;
  border-radius: 999px;
  background: #e8f6ee;
  color: #287c5b;
  font-size: 9px;
  font-weight: 700;
}

.sync-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border: 1px solid #d5e6db;
  border-radius: 7px;
  background: #fff;
  color: #4e7561;
  font-size: 9px;
  cursor: pointer;
}

.overview-kpis {
  display: grid;
  grid-template-columns: 1.8fr repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.overview-kpi {
  min-width: 0;
  padding: 14px 15px;
  border: 1px solid #e2ece6;
  border-radius: 15px;
  background: #fff;
}

.overview-kpi:first-child {
  background:
    radial-gradient(circle at 100% 0%, rgba(124, 214, 168, 0.2), transparent 38%),
    linear-gradient(145deg, #ffffff, #f2fbf5);
}

@media (min-width: 1101px) {
  .overview-kpi:first-child strong {
    font-size: 34px;
  }
}

.hero-main {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 5px;
}

.kpi-label {
  color: #84988c;
  font-size: 9px;
}

.overview-kpi strong {
  color: #173f2e;
  font-size: 26px;
  line-height: 1.1;
}

.overview-kpi strong em {
  margin-left: 2px;
  color: #7f9789;
  font-size: 9px;
  font-style: normal;
  font-weight: 600;
}

.overview-kpi small {
  display: block;
  margin-top: 3px;
  color: #93a69a;
  font-size: 8px;
  line-height: 1.5;
}

.hero-side {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 8px;
}

.hero-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 999px;
  background: #f0f6f2;
  color: #607a6a;
  font-size: 8px;
}

.hero-chip strong {
  font-size: 9px;
}

.hero-chip.tone-amber { background: #fff5e3; color: #9a6b26; }
.hero-chip.tone-teal { background: #e4f6ef; color: #23755c; }
.hero-chip.tone-indigo { background: #eef0fb; color: #555fa8; }
.hero-chip.tone-blue { background: #eaf3fb; color: #396f9d; }
.hero-chip.tone-green { background: #e8f7ee; color: #2a7c59; }

.hero-formula {
  margin: 7px 0 0;
  color: #8ca094;
  font-size: 8px;
  line-height: 1.5;
}

.mini-bar {
  height: 4px;
  margin-top: 7px;
  overflow: hidden;
  border-radius: 999px;
  background: #edf3ef;
}

.mini-bar i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2d9b70, #79d6a7);
}

.overview-grid {
  display: grid;
  grid-template-columns: 1.15fr 0.85fr;
  gap: 12px;
}

.progress-card,
.recent-card {
  padding: 15px 16px;
  border: 1px solid #e1ebe5;
  border-radius: 16px;
  background: #fff;
}

.progress-card header,
.recent-card header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.card-kicker {
  color: #9aada2;
  font-size: 7px;
  font-weight: 800;
  letter-spacing: 0.1em;
}

.progress-card h3,
.recent-card h3 {
  margin: 3px 0 0;
  color: #234b39;
  font-size: 13px;
}

.text-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 0;
  border: 0;
  background: transparent;
  color: #2c8261;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.flow-steps {
  display: flex;
  gap: 4px;
  margin-top: 12px;
}

.flow-step {
  position: relative;
  flex: 1;
  min-width: 0;
  padding: 8px 7px;
  border: 1px solid #edf2ee;
  border-radius: 10px;
  background: #fbfdfb;
  cursor: pointer;
}

.flow-step:hover,
.flow-step:focus-visible {
  border-color: #9fcdb5;
  background: #f2fbf6;
  outline: none;
}

.flow-step.done {
  border-color: #cde8d8;
  background: #f4fbf7;
}

.flow-step.active {
  border-color: #f0dfbc;
  background: #fffdf6;
  box-shadow: 0 0 0 1px rgba(226, 180, 95, 0.12) inset;
}

.flow-step span {
  color: #bccdc2;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 8px;
}

.flow-step strong {
  display: block;
  margin-top: 2px;
  color: #476a57;
  font-size: 9px;
}

.flow-step em {
  position: absolute;
  top: 7px;
  right: 7px;
  color: #2d7e5e;
  font-size: 10px;
  font-style: normal;
  font-weight: 800;
}

.flow-step.done em {
  color: #176f51;
}

.flow-total {
  margin: 9px 0 0;
  color: #6d8879;
  font-size: 9px;
  line-height: 1.6;
}

.flow-total b {
  color: #1b664c;
}

.flow-total span {
  color: #9aada2;
}

.flow-step small {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: #94a89b;
  font-size: 7px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}

.quick-actions button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 9px;
  border: 1px solid #d9e8df;
  border-radius: 8px;
  background: #fff;
  color: #3f6b54;
  font-size: 9px;
  font-weight: 650;
  cursor: pointer;
}

.quick-actions button:hover {
  border-color: #9fcdb5;
  background: #f3fbf6;
}

.recent-list {
  display: flex;
  flex-direction: column;
  margin-top: 8px;
}

.recent-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 2px;
  border: 0;
  border-bottom: 1px solid #f0f4f1;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.recent-row:last-child {
  border-bottom: 0;
}

.recent-main {
  flex: 1;
  min-width: 0;
}

.recent-main strong {
  display: block;
  color: #2c523f;
  font-size: 10px;
}

.recent-main small {
  display: block;
  overflow: hidden;
  margin-top: 1px;
  color: #97aa9e;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-status {
  flex: none;
  padding: 2px 6px;
  border-radius: 999px;
  background: #eef5f0;
  color: #698272;
  font-size: 8px;
}

.recent-status.tone-amber { background: #fff5e3; color: #9a6b26; }
.recent-status.tone-teal { background: #e4f6ef; color: #23755c; }
.recent-status.tone-indigo { background: #eef0fb; color: #555fa8; }
.recent-status.tone-blue { background: #eaf3fb; color: #396f9d; }
.recent-status.tone-green { background: #e8f7ee; color: #2a7c59; }

.recent-time {
  flex: none;
  color: #a2b2a7;
  font-size: 8px;
}

.empty-note {
  margin: 12px 0 0;
  padding: 12px;
  border-radius: 9px;
  background: #f8fbf9;
  color: #94a89b;
  font-size: 9px;
  line-height: 1.6;
}

@media (max-width: 1100px) {
  .overview-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .overview-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .panel-intro {
    align-items: flex-start;
    flex-direction: column;
    gap: 6px;
  }

  .panel-intro h2 {
    margin: 3px 0;
    font-size: 18px;
  }

  .panel-intro p {
    display: -webkit-box;
    overflow: hidden;
    font-size: 9px;
    line-height: 1.45;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }

  .head-actions {
    width: 100%;
    justify-content: space-between;
  }

  .scope-badge {
    max-width: 68%;
    overflow: hidden;
    padding: 4px 7px;
    font-size: 8.5px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .sync-btn {
    min-height: 32px;
    white-space: nowrap;
  }

  /* 4 个 KPI 压缩成 2×2 网格，首屏保留配货进度入口。 */
  /* 已绑定横幅不挡首屏：KPI 与配货进度优先，绑定详情保留在下方可滚动查看。 */
  .overview-kpis {
    order: 1;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }

  .overview-grid {
    order: 2;
  }

  :deep(.bound-banner) {
    order: 3;
  }

  .store-overview {
    gap: 10px;
  }

  .overview-kpi {
    min-height: 78px;
    padding: 9px 10px;
    border-radius: 12px;
  }

  .overview-kpi strong {
    font-size: 22px;
  }

  .overview-kpi strong em {
    font-size: 8px;
  }

  .kpi-label {
    font-size: 8.5px;
  }

  .overview-kpi small {
    display: -webkit-box;
    overflow: hidden;
    margin-top: 2px;
    font-size: 8px;
    line-height: 1.35;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }

  .mini-bar {
    margin-top: 5px;
  }

  .overview-grid {
    gap: 8px;
  }

  .progress-card,
  .recent-card {
    padding: 11px;
    border-radius: 13px;
  }

  .progress-card header,
  .recent-card header {
    gap: 6px;
  }

  .flow-steps {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 5px;
    margin-top: 8px;
  }

  .flow-step {
    min-height: 64px;
    padding: 7px;
    border-radius: 9px;
  }

  .flow-step em {
    position: static;
    display: block;
    margin-top: 2px;
    font-size: 9px;
  }

  .flow-step small {
    display: -webkit-box;
    overflow: hidden;
    white-space: normal;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }

  .flow-total {
    font-size: 8.5px;
  }

  .quick-actions {
    gap: 5px;
  }

  .quick-actions button {
    flex: 1 1 auto;
    min-height: 36px;
    justify-content: center;
    white-space: nowrap;
  }
}
</style>

