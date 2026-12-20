<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyDashboard } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import SupplyStoreBindingCard from './SupplyStoreBindingCard.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId: number | null
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [view: SupplyPortalView]
}>()

const store = computed(() => props.dashboard?.stores?.[0] || null)
const metrics = computed(() => props.dashboard?.metrics || null)
const collaboration = computed(() => props.dashboard?.collaboration?.store || null)
const requests = computed(() =>
  [...(props.dashboard?.requests || [])].sort((a, b) =>
    String(b.created_at || '').localeCompare(String(a.created_at || '')),
  ),
)
const recent = computed(() => requests.value.slice(0, 5))
const statusBreakdown = computed(() => [
  { key: 'pending', label: '待接单', value: metrics.value?.pending ?? 0, tone: 'amber' },
  { key: 'accepted', label: '已接单', value: metrics.value?.accepted ?? 0, tone: 'teal' },
  { key: 'allocating', label: '配货中', value: metrics.value?.allocating ?? 0, tone: 'indigo' },
  { key: 'shipped', label: '已发货', value: metrics.value?.shipped ?? 0, tone: 'blue' },
  { key: 'received', label: '已签收', value: metrics.value?.received ?? 0, tone: 'green' },
])

const flowSteps = computed(() => {
  const pending = metrics.value?.pending ?? 0
  const accepted = metrics.value?.accepted ?? 0
  const allocating = metrics.value?.allocating ?? 0
  const shipped = metrics.value?.shipped ?? 0
  const received = metrics.value?.received ?? 0
  const total = metrics.value?.requests ?? 0
  return [
    {
      key: 'created',
      label: '门店要货',
      hint: `${total} 单累计`,
      done: total > 0,
      active: false,
    },
    {
      key: 'accepted',
      label: '供货商接单',
      hint: accepted + allocating + shipped + received > 0
        ? `${accepted + allocating + shipped + received} 单已接单`
        : `${pending} 单等待接单`,
      done: accepted + allocating + shipped + received > 0,
      active: pending > 0,
    },
    {
      key: 'allocating',
      label: '配货中',
      hint: allocating + shipped + received > 0
        ? `${allocating + shipped + received} 单进入配货`
        : `${accepted} 单待配货`,
      done: allocating + shipped + received > 0,
      active: accepted > 0,
    },
    {
      key: 'shipped',
      label: '已发货',
      hint: shipped + received > 0 ? `${shipped + received} 单已发出` : `${allocating} 单待发货`,
      done: shipped + received > 0,
      active: allocating > 0,
    },
    {
      key: 'received',
      label: '已签收',
      hint: `${received} 单完成验收`,
      done: received > 0,
      active: shipped > 0,
    },
  ]
})
const fulfillment = computed(() => metrics.value?.fulfillment_rate ?? 0)
const pendingReceipts = computed(
  () => requests.value.filter((item) => item.status === 'shipped').length,
)
const openRequests = computed(() => metrics.value?.open_requests ?? 0)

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
        <article class="overview-kpi hero">
          <div class="hero-main">
            <span class="kpi-label">今日新需求</span>
            <strong>{{ metrics?.today_requests ?? 0 }} <em>单</em></strong>
            <small>累计需求 {{ metrics?.requests ?? 0 }} 单</small>
          </div>
          <div class="hero-side">
            <span v-for="item in statusBreakdown" :key="item.key" class="hero-chip" :class="`tone-${item.tone}`">
              {{ item.label }} <strong>{{ item.value }}</strong>
            </span>
          </div>
          <p class="hero-formula">
            累计 {{ metrics?.requests ?? 0 }} 单 = 待接单 {{ metrics?.pending ?? 0 }} + 已接单
            {{ metrics?.accepted ?? 0 }} + 配货中 {{ metrics?.allocating ?? 0 }} + 已发货
            {{ metrics?.shipped ?? 0 }} + 已签收 {{ metrics?.received ?? 0 }}
          </p>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">履约完成率</span>
          <strong>{{ fulfillment }}<em>%</em></strong>
          <small>已签收 {{ metrics?.received ?? 0 }} / 累计 {{ metrics?.requests ?? 0 }}</small>
          <div class="mini-bar"><i :style="{ width: `${Math.min(fulfillment, 100)}%` }" /></div>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">今日已签收</span>
          <strong>{{ metrics?.today_received ?? 0 }}<em>单</em></strong>
          <small>待签收 {{ pendingReceipts }} 单 · 在途处理中</small>
        </article>

        <article class="overview-kpi">
          <span class="kpi-label">未完成需求</span>
          <strong>{{ openRequests }}<em>单</em></strong>
          <small>待确认/配货中/已发货，不含已签收</small>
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
              :class="{ done: step.done, active: step.active && !step.done }"
            >
              <span>{{ String(index + 1).padStart(2, '0') }}</span>
              <strong>{{ step.label }}</strong>
              <small>{{ step.hint }}</small>
            </div>
          </div>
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
              @click="emit('navigate', 'store')"
            >
              <span class="recent-main">
                <strong>{{ item.ingredient_name }}</strong>
                <small>{{ item.request_no }} · {{ item.quantity }}{{ item.unit }}</small>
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

.overview-kpi.hero {
  background:
    radial-gradient(circle at 100% 0%, rgba(124, 214, 168, 0.2), transparent 38%),
    linear-gradient(145deg, #ffffff, #f2fbf5);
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

@media (max-width: 720px) {
  .panel-intro {
    align-items: flex-start;
    flex-direction: column;
  }

  .overview-kpis {
    grid-template-columns: 1fr;
  }

  .flow-steps {
    flex-wrap: wrap;
  }

  .flow-step {
    flex: 1 1 30%;
  }
}
</style>

