<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyDashboard, SupplyMetrics, SupplyRequest } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  navigate: [view: SupplyPortalView]
  refresh: []
  'open-request': [id: number]
}>()

const EMPTY: SupplyMetrics = {
  stores: 0,
  requests: 0,
  today_requests: 0,
  yesterday_requests: 0,
  today_received: 0,
  yesterday_received: 0,
  pending: 0,
  accepted: 0,
  allocating: 0,
  shipped: 0,
  received: 0,
  open_requests: 0,
  urgent_open: 0,
  shortage_open: 0,
  today_shortage: 0,
  yesterday_shortage: 0,
  inventory_alerts: 0,
  fulfillment_rate: 0,
  yesterday_fulfillment_rate: 0,
  status_distribution: [],
  trends: {
    requests: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    shortage: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    fulfillment: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    received: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
  },
  inventory_value: 0,
  updated_at: '',
}

const metrics = computed(() => props.dashboard?.metrics || EMPTY)
const requests = computed(() => props.dashboard?.requests || [])
const stores = computed(() => props.dashboard?.stores || [])
const inventory = computed(() => props.dashboard?.inventory || [])
const invites = computed(() => props.dashboard?.invites || [])
const networks = computed(() => props.dashboard?.supplier_options || [])

const fulfillment = computed(() => {
  const raw = Number(metrics.value.fulfillment_rate || 0)
  if (raw > 0) return Math.min(100, Math.round(raw))
  return metrics.value.requests
    ? Math.round((metrics.value.received / metrics.value.requests) * 100)
    : 0
})

const ringStyle = computed(() => ({ '--pct': `${fulfillment.value * 3.6}deg` }))

const statusRows = computed(() => {
  const map = new Map(metrics.value.status_distribution.map((row) => [row.key, row.count]))
  return [
    { key: 'pending', label: '待接单', count: map.get('pending') ?? metrics.value.pending, tone: 'amber' },
    { key: 'accepted', label: '已接单', count: map.get('accepted') ?? metrics.value.accepted, tone: 'teal' },
    {
      key: 'allocating',
      label: '配货中',
      count: map.get('allocating') ?? metrics.value.allocating,
      tone: 'blue',
    },
    { key: 'shipped', label: '已发货', count: map.get('shipped') ?? metrics.value.shipped, tone: 'indigo' },
    { key: 'received', label: '已签收', count: map.get('received') ?? metrics.value.received, tone: 'green' },
  ]
})

const statusMax = computed(() => Math.max(1, ...statusRows.value.map((row) => row.count)))

const urgentRequests = computed(() =>
  [...requests.value]
    .filter((item) => item.status !== 'received' && (item.urgency === 'urgent' || item.stock_status === 'shortage' || item.substitute_name))
    .sort((a, b) => (a.urgency === b.urgency ? b.quantity - a.quantity : a.urgency === 'urgent' ? -1 : 1))
    .slice(0, 6),
)

const storeDemand = computed(() => {
  const rows = stores.value.map((store) => {
    const list = requests.value.filter((item) => item.store_id === store.id && item.status !== 'received')
    return {
      id: store.id,
      name: store.name,
      code: store.code,
      demand: list.reduce((sum, item) => sum + item.quantity, 0),
      count: list.length,
      urgent: list.filter((item) => item.urgency === 'urgent').length,
      open: list.filter((item) => ['pending', 'accepted'].includes(item.status)).length,
    }
  })
  const max = Math.max(1, ...rows.map((row) => row.demand))
  return rows.sort((a, b) => b.demand - a.demand).map((row) => ({ ...row, ratio: row.demand / max }))
})

const inviteSummary = computed(() => {
  const store = invites.value.filter((item) => item.code_type === 'store' && item.is_valid)
  const supplier = invites.value.filter((item) => item.code_type === 'supplier' && item.is_valid)
  return {
    store: store.length,
    supplier: supplier.length,
    storeUsed: store.reduce((sum, item) => sum + item.used_count, 0),
    supplierUsed: supplier.reduce((sum, item) => sum + item.used_count, 0),
  }
})

const trendRows = computed(() => [
  { key: 'requests', label: '今日需求', value: metrics.value.today_requests, suffix: '单', trend: metrics.value.trends.requests, icon: 'Document' },
  { key: 'shortage', label: '今日缺口', value: metrics.value.today_shortage, suffix: '项', trend: metrics.value.trends.shortage, icon: 'Warning' },
  { key: 'fulfillment', label: '履约完成率', value: fulfillment.value, suffix: '%', trend: metrics.value.trends.fulfillment, icon: 'CircleCheck' },
  { key: 'received', label: '今日签收', value: metrics.value.today_received, suffix: '单', trend: metrics.value.trends.received, icon: 'Finished' },
])

const ai = computed(() => props.dashboard?.ai || null)
const weather = computed(() => ai.value?.context.weather || '天气同步中')
const businessDate = computed(() => ai.value?.context.date || new Date().toISOString().slice(0, 10))

const weekTrend = computed(() => {
  const days: Array<{ label: string; date: string; requests: number; received: number }> = []
  const today = new Date()
  for (let offset = 6; offset >= 0; offset -= 1) {
    const date = new Date(today)
    date.setDate(today.getDate() - offset)
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
    const label = `${date.getMonth() + 1}/${date.getDate()}`
    const dayRequests = requests.value.filter((item) => item.created_at?.slice(0, 10) === key)
    days.push({
      label,
      date: key,
      requests: dayRequests.length,
      received: dayRequests.filter((item) => item.status === 'received').length,
    })
  }
  const max = Math.max(1, ...days.map((item) => item.requests))
  return days.map((item) => ({ ...item, height: Math.max(6, (item.requests / max) * 100) }))
})

function formatDate(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function trendClass(display: string): string {
  if (display.startsWith('+') || display.startsWith('-')) return display.startsWith('+') ? 'up' : 'down'
  return 'flat'
}

function formatQty(value: number, unit: string): string {
  return `${Number(value.toFixed(1))}${unit}`
}

function openRequest(item: SupplyRequest): void {
  emit('open-request', item.id)
}
</script>

<template>
  <section id="supply-command-overview" class="command-overview">
    <header class="command-hero">
      <div class="hero-copy">
        <span class="hero-kicker">COMMAND CENTER · 国赛协同指挥台</span>
        <h2>全局供应链协同指挥台</h2>
        <p>
          统一管理门店与供货网络绑定、双邀请码、履约状态与审计追踪；所有角色按账号、网络与门店 ID 隔离。
        </p>
        <div class="hero-meta">
          <span><i class="hero-dot" /> {{ businessDate }} · {{ weather }}</span>
          <span>{{ metrics.stores }} 家网络门店</span>
          <span>{{ networks.length }} 个供货网络</span>
          <span>履约 {{ fulfillment }}%</span>
        </div>
      </div>
      <div class="hero-actions">
        <button type="button" class="hero-btn primary" @click="emit('navigate', 'command-invites')">
          <el-icon><Ticket /></el-icon>双邀请码管理
        </button>
        <button type="button" class="hero-btn" @click="emit('navigate', 'command-network')">
          <el-icon><Connection /></el-icon>供货网络绑定
        </button>
        <button type="button" class="hero-btn" @click="emit('navigate', 'audit')">
          <el-icon><Document /></el-icon>审计日志
          <em>{{ dashboard?.audit_summary?.today ?? 0 }}</em>
        </button>
      </div>
    </header>

    <div v-if="loading && !dashboard" class="command-skeleton">
      <el-skeleton :rows="7" animated />
    </div>

    <template v-else>
      <section class="trend-grid" aria-label="今日关键指标与昨日对比">
        <article
          v-for="row in trendRows"
          :key="row.key"
          class="trend-card"
          :class="`tone-${row.key}`"
        >
          <div class="trend-top">
            <span class="trend-icon"><el-icon><component :is="row.icon" /></el-icon></span>
            <span class="trend-label">{{ row.label }}</span>
            <span class="trend-pill" :class="trendClass(row.trend.display)">
              {{ row.trend.display }} <small>{{ row.trend.label }}</small>
            </span>
          </div>
          <strong class="trend-value">{{ row.value }}<small>{{ row.suffix }}</small></strong>
          <p>
            今日 {{ row.trend.current }} / 昨日 {{ row.trend.previous }}
            <template v-if="row.key === 'shortage'"> · 加急 {{ metrics.urgent_open }} 单</template>
            <template v-if="row.key === 'fulfillment'"> · 累计签收 {{ metrics.received }} 单</template>
          </p>
        </article>
      </section>

      <div class="command-grid">
        <article class="command-card fulfillment-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">FULFILLMENT</span>
              <h3>履约完成率</h3>
            </div>
            <span class="soft-chip">今日 / 累计统一口径</span>
          </header>
          <div class="fulfillment-body">
            <div class="donut" :style="ringStyle">
              <div class="donut-hole">
                <strong>{{ fulfillment }}%</strong>
                <small>已签收 / 全部需求</small>
              </div>
            </div>
            <div class="donut-legend">
              <div><span class="legend-dot green" />已签收 <b>{{ metrics.received }}</b></div>
              <div><span class="legend-dot amber" />进行中 <b>{{ metrics.open_requests }}</b></div>
              <div><span class="legend-dot coral" />加急未完成 <b>{{ metrics.urgent_open }}</b></div>
              <p>待接单 {{ metrics.pending }} · 已接单 {{ metrics.accepted }} · 备货 {{ metrics.allocating }} · 在途 {{ metrics.shipped }}</p>
            </div>
          </div>
        </article>

        <article class="command-card status-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">STATUS FLOW</span>
              <h3>状态分布 · 接单到签收</h3>
            </div>
            <span class="soft-chip">加急置顶</span>
          </header>
          <div class="status-list">
            <div v-for="row in statusRows" :key="row.key" class="status-row">
              <span class="status-name"><i :class="`status-dot ${row.tone}`" />{{ row.label }}</span>
              <span class="status-bar">
                <i :class="`bar-fill ${row.tone}`" :style="{ width: `${(row.count / statusMax) * 100}%` }" />
              </span>
              <strong>{{ row.count }}</strong>
            </div>
          </div>
          <p class="status-note">
            待接单与已接单均计入未完成；已签收才计入履约率，避免状态求和与履约率口径不一致。
          </p>
        </article>

        <article class="command-card store-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">BOUND STORES</span>
              <h3>绑定门店需求分布</h3>
            </div>
            <span class="soft-chip">{{ stores.length }} 家</span>
          </header>
          <div class="store-demand-list">
            <div v-for="row in storeDemand" :key="row.id" class="store-demand-row">
              <div class="store-demand-head">
                <span><b>{{ row.name }}</b><small>{{ row.code }}</small></span>
                <span class="store-demand-num">{{ Number(row.demand.toFixed(1)) }} 单位</span>
              </div>
              <span class="demand-bar"><i :style="{ width: `${Math.max(4, row.ratio * 100)}%` }" /></span>
              <div class="store-demand-meta">
                <span>{{ row.count }} 单未完成</span>
                <span v-if="row.urgent" class="urgent-text">{{ row.urgent }} 单加急</span>
                <span v-else>无加急</span>
              </div>
            </div>
            <p v-if="!storeDemand.length" class="empty-line">暂无绑定门店</p>
          </div>
        </article>

        <article class="command-card alert-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">URGENT & SHORTAGE</span>
              <h3>加急 / 缺口预警</h3>
            </div>
            <span class="soft-chip danger">{{ urgentRequests.length }} 条待处理</span>
          </header>
          <div class="alert-list">
            <button
              v-for="item in urgentRequests"
              :key="item.id"
              type="button"
              class="alert-row"
              @click="openRequest(item)"
            >
              <span class="alert-tags">
                <span v-if="item.urgency === 'urgent'" class="tag coral">加急</span>
                <span v-if="item.stock_status === 'shortage' || item.substitute_name" class="tag amber">缺口</span>
                <span v-if="item.substitute_name" class="tag mint">替代 {{ item.substitute_name }}</span>
              </span>
              <span class="alert-name">{{ item.store_name }} · {{ item.ingredient_name }}</span>
              <span class="alert-meta">{{ formatQty(item.quantity, item.unit) }} · {{ item.status_label }} · {{ formatDate(item.expected_at) }}</span>
            </button>
            <p v-if="!urgentRequests.length" class="empty-line">当前没有加急或缺口需求，履约链路平稳。</p>
          </div>
        </article>
      </div>

      <div class="lower-grid">
        <article class="command-card week-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">7-DAY TREND</span>
              <h3>近 7 日需求与签收</h3>
            </div>
            <button type="button" class="link-btn" @click="emit('refresh')">刷新数据</button>
          </header>
          <div class="week-chart">
            <div v-for="day in weekTrend" :key="day.date" class="week-col">
              <span class="week-bars">
                <i class="week-bar requests" :style="{ height: `${day.height}%` }" :title="`${day.requests} 单需求`" />
                <i class="week-bar received" :style="{ height: `${Math.max(4, (day.received / Math.max(1, day.requests)) * 100)}%` }" :title="`${day.received} 单签收`" />
              </span>
              <small>{{ day.label }}</small>
            </div>
          </div>
          <div class="chart-legend">
            <span><i class="dot-green" />需求提交</span>
            <span><i class="dot-mint" />已完成签收</span>
            <span class="chart-note">累计 {{ metrics.requests }} 单 · 库存 {{ inventory.length }} 条</span>
          </div>
        </article>

        <article class="command-card invite-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">INVITE CONTROL</span>
              <h3>双邀请码 · 独立入口</h3>
            </div>
            <span class="soft-chip">不可混用</span>
          </header>
          <div class="invite-two">
            <button type="button" class="invite-type store" @click="emit('navigate', 'command-invites')">
              <span class="invite-icon">ST</span>
              <span><b>门店邀请码</b><small>ST-XXXX · 绑定单个门店</small></span>
              <strong>{{ inviteSummary.store }}<small>个有效</small></strong>
              <em>已使用 {{ inviteSummary.storeUsed }} 次</em>
            </button>
            <button type="button" class="invite-type supplier" @click="emit('navigate', 'command-invites')">
              <span class="invite-icon">SUP</span>
              <span><b>供货商邀请码</b><small>SUP-XXXX · 绑定供货网络</small></span>
              <strong>{{ inviteSummary.supplier }}<small>个有效</small></strong>
              <em>已使用 {{ inviteSummary.supplierUsed }} 次</em>
            </button>
          </div>
          <p class="invite-note">
            错误类型会被后端直接拒绝；邀请码支持有效期、使用上限、一次性开关、刷新、作废与复制。
          </p>
          <div class="audit-strip">
            <span><el-icon><Document /></el-icon>审计日志累计 {{ dashboard?.audit_summary?.total ?? 0 }} 条，今日 {{ dashboard?.audit_summary?.today ?? 0 }} 条</span>
            <button type="button" class="link-btn" @click="emit('navigate', 'audit')">查看审计 →</button>
          </div>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.command-overview {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.command-hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 22px;
  padding: 26px 28px;
  border-radius: 20px;
  color: #f7fffb;
  background:
    radial-gradient(circle at 88% 12%, rgba(126, 226, 177, 0.24), transparent 34%),
    linear-gradient(135deg, #0d3b2c 0%, #14553f 55%, #176d52 100%);
  box-shadow: 0 18px 36px rgba(16, 74, 54, 0.24);
}

.hero-kicker {
  display: inline-block;
  margin-bottom: 10px;
  color: #c4f7dc;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.18em;
}

.hero-copy h2 {
  margin: 0 0 8px;
  color: #ffffff;
  font-size: clamp(26px, 2.5vw, 38px);
  font-weight: 760;
  letter-spacing: 0.01em;
}

.hero-copy p {
  max-width: 720px;
  margin: 0;
  color: rgba(240, 255, 247, 0.95);
  font-size: 13px;
  line-height: 1.7;
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 16px;
  color: #dcf9e9;
  font-size: 11px;
}

.hero-meta span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.hero-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #78e3ad;
  box-shadow: 0 0 0 4px rgba(120, 227, 173, 0.18);
}

.hero-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 176px;
}

.hero-btn {
  display: inline-flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
  padding: 10px 13px;
  border: 1px solid rgba(184, 245, 213, 0.3);
  border-radius: 10px;
  color: #e9fff3;
  background: rgba(255, 255, 255, 0.08);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}

.hero-btn:hover {
  background: rgba(255, 255, 255, 0.16);
}

.hero-btn.primary {
  border-color: transparent;
  color: #0d3d2c;
  background: #b9f2d4;
}

.hero-btn em {
  margin-left: auto;
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(13, 61, 44, 0.12);
  font-style: normal;
  font-size: 10px;
}

.trend-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.trend-card {
  padding: 16px 17px;
  border: 1px solid #dceae0;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 10px 22px rgba(22, 77, 57, 0.05);
}

.trend-card.tone-shortage {
  border-color: #f3d1c8;
  background: linear-gradient(145deg, #fffaf8, #fff3ef);
}

.trend-top {
  display: flex;
  align-items: center;
  gap: 7px;
}

.trend-icon {
  display: inline-grid;
  width: 26px;
  height: 26px;
  place-items: center;
  border-radius: 8px;
  color: #1b7054;
  background: #e9f7ef;
}

.tone-shortage .trend-icon {
  color: #c14c32;
  background: #ffeae3;
}

.trend-label {
  color: #52705f;
  font-size: 11px;
  font-weight: 650;
}

.trend-pill {
  margin-left: auto;
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
}

.trend-pill small {
  font-weight: 500;
  opacity: 0.7;
}

.trend-pill.up {
  color: #176d52;
  background: #e4f6ec;
}

.trend-pill.down {
  color: #b4551f;
  background: #fff0e6;
}

.trend-pill.flat {
  color: #728579;
  background: #eef3ef;
}

.trend-value {
  display: block;
  margin: 12px 0 4px;
  color: #123c2d;
  font-size: 32px;
  font-weight: 760;
  line-height: 1;
}

.trend-value small {
  margin-left: 4px;
  color: #6a8375;
  font-size: 12px;
  font-weight: 600;
}

.trend-card p {
  margin: 0;
  color: #7b9084;
  font-size: 10px;
}

.command-grid {
  display: grid;
  grid-template-columns: 1.15fr 1fr;
  gap: 14px;
}

.command-card {
  padding: 18px 19px;
  border: 1px solid #dceae0;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 10px 22px rgba(22, 77, 57, 0.045);
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.card-kicker {
  color: #79a28c;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.14em;
}

.card-head h3 {
  margin: 3px 0 0;
  color: #183d2e;
  font-size: 15px;
  font-weight: 720;
}

.soft-chip {
  padding: 4px 8px;
  border-radius: 999px;
  color: #517362;
  background: #eff7f2;
  font-size: 9px;
  white-space: nowrap;
}

.soft-chip.danger {
  color: #b54b35;
  background: #fff0eb;
}

.fulfillment-body {
  display: flex;
  align-items: center;
  gap: 24px;
}

.donut {
  position: relative;
  display: grid;
  width: 132px;
  height: 132px;
  flex: 0 0 132px;
  place-items: center;
  border-radius: 50%;
  background: conic-gradient(#1c805f 0 var(--pct), #e9f2ec var(--pct) 360deg);
}

.donut::after {
  position: absolute;
  width: 96px;
  height: 96px;
  border-radius: 50%;
  background: #fff;
  content: '';
}

.donut-hole {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  text-align: center;
}

.donut-hole strong {
  color: #15543e;
  font-size: 25px;
  font-weight: 780;
}

.donut-hole small {
  max-width: 72px;
  color: #8aa294;
  font-size: 8px;
  line-height: 1.35;
}

.donut-legend {
  display: flex;
  flex-direction: column;
  gap: 8px;
  color: #587465;
  font-size: 11px;
}

.donut-legend div {
  display: flex;
  align-items: center;
  gap: 7px;
}

.donut-legend b {
  margin-left: auto;
  color: #173f2f;
}

.donut-legend p {
  margin: 2px 0 0;
  color: #90a498;
  font-size: 9px;
  line-height: 1.5;
}

.legend-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.legend-dot.green { background: #1c805f; }
.legend-dot.amber { background: #e2b45f; }
.legend-dot.coral { background: #e37a5e; }

.status-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.status-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.status-name {
  display: inline-flex;
  width: 64px;
  align-items: center;
  gap: 5px;
  color: #506c5d;
  font-size: 10px;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.status-dot.amber { background: #e2ad4c; }
.status-dot.teal { background: #46ad91; }
.status-dot.blue { background: #5c9bd8; }
.status-dot.indigo { background: #7586d6; }
.status-dot.green { background: #2c9a72; }

.status-bar {
  flex: 1;
  height: 7px;
  overflow: hidden;
  border-radius: 999px;
  background: #f0f5f2;
}

.bar-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
}

.bar-fill.amber { background: linear-gradient(90deg, #f0c674, #dfa83e); }
.bar-fill.teal { background: linear-gradient(90deg, #83d7bf, #3da787); }
.bar-fill.blue { background: linear-gradient(90deg, #94c6ef, #5c9bd8); }
.bar-fill.indigo { background: linear-gradient(90deg, #aeb9ec, #7586d6); }
.bar-fill.green { background: linear-gradient(90deg, #83d9b3, #2c9a72); }

.status-row strong {
  width: 20px;
  color: #173f2f;
  font-size: 12px;
  text-align: right;
}

.status-note {
  margin: 14px 0 0;
  padding-top: 10px;
  border-top: 1px dashed #e1ece5;
  color: #91a498;
  font-size: 9px;
  line-height: 1.55;
}

.store-demand-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.store-demand-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.store-demand-head b {
  color: #234a38;
  font-size: 11px;
}

.store-demand-head small {
  margin-left: 6px;
  color: #94a99d;
  font-size: 9px;
}

.store-demand-num {
  color: #3e6854;
  font-size: 10px;
  font-weight: 650;
}

.demand-bar {
  display: block;
  height: 6px;
  margin: 6px 0 5px;
  overflow: hidden;
  border-radius: 999px;
  background: #f0f6f2;
}

.demand-bar i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #89d9b8, #2f9c74);
}

.store-demand-meta {
  display: flex;
  justify-content: space-between;
  color: #93a79a;
  font-size: 9px;
}

.urgent-text {
  color: #cf6a4e;
  font-weight: 650;
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.alert-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 10px;
  border: 1px solid #f0e1d8;
  border-radius: 10px;
  background: #fffaf7;
  text-align: left;
  cursor: pointer;
}

.alert-row:hover {
  border-color: #e7bda9;
  background: #fff5ef;
}

.alert-tags {
  display: flex;
  gap: 4px;
}

.tag {
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 8px;
  font-weight: 700;
}

.tag.coral { color: #b84931; background: #ffe4dc; }
.tag.amber { color: #9a6616; background: #fff0ce; }
.tag.mint { color: #1f7b59; background: #e2f6ec; }

.alert-name {
  color: #3a5546;
  font-size: 10px;
  font-weight: 650;
}

.alert-meta {
  color: #9baca1;
  font-size: 9px;
}

.lower-grid {
  display: grid;
  grid-template-columns: 1.1fr 1fr;
  gap: 14px;
}

.week-chart {
  display: flex;
  height: 108px;
  align-items: flex-end;
  gap: 12px;
  padding: 4px 4px 0;
}

.week-col {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  gap: 5px;
}

.week-bars {
  display: flex;
  width: 100%;
  height: 88px;
  align-items: flex-end;
  justify-content: center;
  gap: 3px;
}

.week-bar {
  width: 9px;
  min-height: 4px;
  border-radius: 4px 4px 2px 2px;
}

.week-bar.requests {
  background: linear-gradient(180deg, #79d2ad, #2f9c74);
}

.week-bar.received {
  background: #d5e9df;
}

.week-col small {
  color: #91a79a;
  font-size: 8px;
}

.chart-legend {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 8px;
  color: #758d7f;
  font-size: 9px;
}

.chart-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.dot-green,
.dot-mint {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.dot-green { background: #2f9c74; }
.dot-mint { background: #d5e9df; }

.chart-note {
  margin-left: auto;
  color: #9bada2;
}

.invite-two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
}

.invite-type {
  display: grid;
  grid-template-columns: 34px 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 10px;
  border: 1px solid #dcebe1;
  border-radius: 12px;
  background: #f8fcf9;
  text-align: left;
  cursor: pointer;
}

.invite-type:hover {
  border-color: #acd8c0;
  background: #f2fbf6;
}

.invite-icon {
  display: inline-grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border-radius: 10px;
  color: #1b674c;
  background: #e1f5ea;
  font-size: 11px;
  font-weight: 800;
}

.invite-type.supplier .invite-icon {
  color: #1d5b7c;
  background: #e3f2fa;
}

.invite-type b {
  display: block;
  color: #29503d;
  font-size: 10px;
}

.invite-type small {
  display: block;
  margin-top: 2px;
  color: #91a699;
  font-size: 8px;
}

.invite-type strong {
  color: #1b644c;
  font-size: 17px;
}

.invite-type strong small {
  display: inline;
  margin-left: 1px;
  font-size: 7px;
}

.invite-type em {
  grid-column: 1 / -1;
  color: #9bada1;
  font-size: 8px;
  font-style: normal;
}

.invite-note {
  margin: 10px 0;
  color: #8fa298;
  font-size: 9px;
  line-height: 1.55;
}

.audit-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px dashed #e0ebe4;
  color: #738c7d;
  font-size: 9px;
}

.audit-strip span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.link-btn {
  padding: 0;
  border: 0;
  color: #1c7557;
  background: transparent;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.empty-line {
  margin: 8px 0;
  color: #9bada2;
  font-size: 10px;
}

.command-skeleton {
  padding: 20px;
  border: 1px solid #dceae0;
  border-radius: 16px;
  background: #fff;
}

@media (max-width: 1100px) {
  .trend-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .command-grid,
  .lower-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .command-hero {
    flex-direction: column;
    align-items: stretch;
    padding: 20px;
  }

  .hero-actions {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .hero-btn {
    flex: 1;
    min-width: 130px;
  }

  .trend-grid {
    grid-template-columns: 1fr;
  }

  .fulfillment-body {
    flex-direction: column;
    align-items: flex-start;
  }

  .invite-two {
    grid-template-columns: 1fr;
  }
}
</style>





