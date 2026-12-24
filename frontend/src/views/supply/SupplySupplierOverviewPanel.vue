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
  pending_warnings: 0,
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
const scope = computed(() => props.dashboard?.scope || null)
const supplier = computed(() => props.dashboard?.collaboration?.supplier || null)
const networkName = computed(
  () => supplier.value?.network_name || scope.value?.supplier_name || supplier.value?.name || '待绑定供货网络',
)
const bound = computed(() => Boolean(supplier.value?.network_bound || scope.value?.is_bound))
const pendingApplications = computed(
  () => supplier.value?.pending_application_count ?? 0,
)

const pendingRequests = computed(() =>
  requests.value.filter((item) => item.status === 'pending'),
)
const acceptedRequests = computed(() =>
  requests.value.filter((item) => item.status === 'accepted'),
)
const shippingRequests = computed(() =>
  requests.value.filter((item) => item.status === 'allocating'),
)
const receivedRequests = computed(() =>
  requests.value.filter((item) => item.status === 'received'),
)
// 缺口按“食材组”统计，和 AI 洞察的结构化 groups 使用同一口径。
const gapGroups = computed(() =>
  (props.dashboard?.ai?.groups || []).filter((group) => group.gap > 0),
)
const statusTotal = computed(
  () =>
    pendingRequests.value.length +
    acceptedRequests.value.length +
    shippingRequests.value.length +
    metrics.value.shipped +
    receivedRequests.value.length,
)

const urgent = computed(() =>
  [...requests.value]
    .filter((item) => item.status !== 'received' && (item.urgency === 'urgent' || item.stock_status === 'shortage' || item.substitute_name))
    .sort((a, b) => (a.urgency === b.urgency ? b.quantity - a.quantity : a.urgency === 'urgent' ? -1 : 1))
    .slice(0, 6),
)

const kpis = computed(() => [
  {
    key: 'pending',
    label: '待接单',
    value: pendingRequests.value.length,
    suffix: '单',
    hint: `${metrics.value.urgent_open} 单加急 · 五状态合计 ${statusTotal.value} 单`,
    // “今日新增”展示今日绝对增量，不再把“较昨日 -6”挂在今日新增后面。
    trend: {
      ...metrics.value.trends.requests,
      current: metrics.value.today_requests,
      previous: metrics.value.yesterday_requests,
      value: metrics.value.today_requests,
      display: `+${metrics.value.today_requests}`,
      direction: 'flat',
      label: '今日新增',
    },
    tone: 'amber',
  },
  {
    key: 'accepted',
    label: '已接单待备货',
    value: acceptedRequests.value.length,
    suffix: '单',
    hint: `${shippingRequests.value.length} 单配货中 · 累计 ${statusTotal.value} 单`,
    trend: {
      ...metrics.value.trends.received,
      current: metrics.value.today_received,
      previous: metrics.value.yesterday_received,
      value: metrics.value.today_received,
      display: `+${metrics.value.today_received}`,
      direction: 'flat',
      label: '今日签收',
    },
    tone: 'teal',
  },
  {
    key: 'shortage',
    label: '缺口 / 替代组',
    value: gapGroups.value.length,
    suffix: '组',
    hint: `当前 ${metrics.value.shortage_open} 单待补 · 与 AI 洞察同口径`,
    trend: metrics.value.trends.shortage,
    tone: 'coral',
  },
  {
    key: 'fulfillment',
    label: '履约完成率',
    value: Math.round(metrics.value.fulfillment_rate),
    suffix: '%',
    hint: `${metrics.value.received}/${metrics.value.requests} 已签收`,
    trend: metrics.value.trends.fulfillment,
    tone: 'green',
  },
])

const storeSummary = computed(() =>
  stores.value.map((store) => {
    const list = requests.value.filter((item) => item.store_id === store.id && item.status !== 'received')
    return {
      ...store,
      open: list.length,
      urgent: list.filter((item) => item.urgency === 'urgent').length,
      pending: list.filter((item) => item.status === 'pending').length,
    }
  }),
)

function formatQty(value: number, unit: string): string {
  return `${Number(value.toFixed(1))}${unit}`
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function trendLabel(display: string, label: string): string {
  if (label !== '较昨日') return `${label} · ${display}`
  return display.startsWith('+') ? '较昨日上升' : display.startsWith('-') ? '较昨日下降' : '与昨日持平'
}

function currentItem(item: SupplyRequest): void {
  emit('navigate', item.status === 'pending' ? 'supplier-orders' : 'supplier-fulfillment')
}
</script>

<template>
  <section id="supply-supplier-overview" class="supplier-overview">
    <header class="overview-hero">
      <div>
        <span class="kicker">SUPPLIER OWNER · 乡镇直连网络</span>
        <h2>{{ networkName }}</h2>
        <p>
          注册账号即该网络 Owner。你只看到本网络绑定门店；生成 ST 码、审批门店申请、
          接单发货都不需要指挥台。
        </p>
        <div class="hero-meta">
          <span class="network-status" :class="{ bound }">{{ bound ? 'Owner 已启用' : '待绑定网络' }}</span>
          <span>{{ stores.length }} 家绑定门店</span>
          <span>{{ metrics.requests }} 条网络需求</span>
          <span>{{ pendingApplications }} 条待审批</span>
        </div>
      </div>
      <div class="hero-actions">
        <button type="button" class="ghost-btn" @click="emit('navigate', 'supplier-orders')">
          <el-icon><Bell /></el-icon>待接单需求
          <em>{{ pendingRequests.length }}</em>
        </button>
        <button type="button" class="primary-btn" @click="emit('navigate', 'supplier-network')">
          <el-icon><Connection /></el-icon>门店协同
          <em>{{ pendingApplications }}</em>
        </button>
      </div>
    </header>

    <div v-if="loading && !dashboard" class="overview-skeleton"><el-skeleton :rows="6" animated /></div>

    <template v-else>
      <div class="kpi-grid">
        <article v-for="kpi in kpis" :key="kpi.key" class="kpi-card" :class="`tone-${kpi.tone}`">
          <div class="kpi-head">
            <span>{{ kpi.label }}</span>
            <span class="kpi-trend" :class="kpi.trend.direction">
              {{ kpi.trend.display }} <small>{{ kpi.trend.label }}</small>
            </span>
          </div>
          <strong>{{ kpi.value }}<small>{{ kpi.suffix }}</small></strong>
          <p>{{ kpi.hint }}</p>
          <span class="kpi-foot">{{ trendLabel(kpi.trend.display, kpi.trend.label) }}</span>
        </article>
      </div>

      <div class="overview-grid">
        <article class="panel-card">
          <header class="panel-head">
            <div><span class="panel-kicker">QUEUE</span><h3>接单与备货队列</h3></div>
            <button type="button" class="link-btn" @click="emit('navigate', 'supplier-fulfillment')">
              进入备货/发货 →
            </button>
          </header>
          <div class="queue-grid">
            <button type="button" class="queue-cell amber" @click="emit('navigate', 'supplier-orders')">
              <span>待接单</span><strong>{{ pendingRequests.length }}</strong><small>需确认接单</small>
            </button>
            <button type="button" class="queue-cell teal" @click="emit('navigate', 'supplier-fulfillment')">
              <span>已接单</span><strong>{{ acceptedRequests.length }}</strong><small>待锁定库存</small>
            </button>
            <button type="button" class="queue-cell blue" @click="emit('navigate', 'supplier-fulfillment')">
              <span>配货中</span><strong>{{ shippingRequests.length }}</strong><small>待填写物流</small>
            </button>
            <button type="button" class="queue-cell indigo" @click="emit('navigate', 'supplier-logistics')">
              <span>在途</span><strong>{{ metrics.shipped }}</strong><small>物流与批次</small>
            </button>
            <button type="button" class="queue-cell green" @click="emit('navigate', 'supplier-orders')">
              <span>已签收</span><strong>{{ receivedRequests.length }}</strong><small>历史完成</small>
            </button>
          </div>
          <div class="queue-note">
            <span>进行中 {{ metrics.open_requests }} 单 / 累计 {{ metrics.requests }} 单</span>
            <span>五状态合计 {{ statusTotal }} 单</span>
            <span>加急 {{ metrics.urgent_open }} 单 · 缺口 {{ gapGroups.length }} 组</span>
          </div>
        </article>

        <article class="panel-card">
          <header class="panel-head">
            <div><span class="panel-kicker">BOUND STORES</span><h3>绑定门店负荷</h3></div>
            <span class="soft-chip">仅本网络</span>
          </header>
          <div class="store-list">
            <div v-for="store in storeSummary" :key="store.id" class="store-row">
              <span class="store-avatar">{{ store.name.slice(0, 1) }}</span>
              <div class="store-copy">
                <b>{{ store.name }}</b>
                <small>{{ store.code }} · 未完成 {{ store.open }} 单</small>
              </div>
              <span v-if="store.urgent" class="store-tag coral">{{ store.urgent }} 加急</span>
              <span v-else class="store-tag mint">{{ store.pending }} 待接</span>
            </div>
            <p v-if="!storeSummary.length" class="empty-line">尚未绑定任何门店，请输入门店邀请码完成绑定。</p>
          </div>
        </article>

        <article class="panel-card urgent-card">
          <header class="panel-head">
            <div><span class="panel-kicker">PRIORITY</span><h3>加急 / 缺口置顶</h3></div>
            <span class="soft-chip danger">{{ urgent.length }} 条</span>
          </header>
          <div class="urgent-list">
            <button v-for="item in urgent" :key="item.id" type="button" class="urgent-row" @click="currentItem(item)">
              <span class="row-tags">
                <span v-if="item.urgency === 'urgent'" class="tag coral">加急</span>
                <span v-if="item.substitute_name" class="tag amber">替代 {{ item.substitute_name }}</span>
                <span v-else-if="item.stock_status === 'shortage'" class="tag amber">缺口</span>
                <span class="tag mint">{{ item.status_label }}</span>
              </span>
              <b>{{ item.store_name }} · {{ item.ingredient_name }}</b>
              <small>{{ formatQty(item.quantity, item.unit) }} · 期望 {{ formatTime(item.expected_at) }}</small>
            </button>
            <p v-if="!urgent.length" class="empty-line">暂无加急或缺口需求。</p>
          </div>
        </article>

        <article class="panel-card network-card">
          <header class="panel-head">
            <div><span class="panel-kicker">NETWORK SCOPE</span><h3>网络与隔离边界</h3></div>
            <span class="soft-chip">{{ bound ? '已绑定' : '未绑定' }}</span>
          </header>
          <dl class="scope-list">
            <div><dt>供货网络</dt><dd>{{ networkName }}</dd></div>
            <div><dt>网络联系人</dt><dd>{{ supplier?.contact_name || '—' }} · {{ supplier?.phone || '—' }}</dd></div>
            <div><dt>绑定门店</dt><dd>{{ stores.map((store) => store.name).join(' / ') || '暂无' }}</dd></div>
            <div><dt>数据范围</dt><dd>仅本网络绑定门店的需求、库存与批次</dd></div>
            <div><dt>不可见</dt><dd>未分配门店、其他网络库存、全局缺口与指挥台审计</dd></div>
          </dl>
          <button type="button" class="scope-action" @click="emit('navigate', 'supplier-bind')">
            <el-icon><Key /></el-icon>输入 SUP 邀请码绑定 / 切换网络
          </button>
        </article>
      </div>
    </template>
  </section>
</template>

<style scoped>
.supplier-overview { display: flex; flex-direction: column; gap: 14px; }

.overview-hero {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 24px 26px;
  border-radius: 18px;
  color: #f7fffb;
  background:
    radial-gradient(circle at 85% 8%, rgba(133, 230, 180, 0.22), transparent 36%),
    linear-gradient(135deg, #0d3b2c, #14553f 62%, #1a6b50);
  box-shadow: 0 16px 32px rgba(16, 74, 54, 0.2);
}

.kicker { color: #c4f7dc; font-size: 10px; font-weight: 750; letter-spacing: 0.16em; }
.overview-hero h2 { color: #ffffff; margin: 8px 0 6px; font-size: clamp(24px, 2.2vw, 34px); font-weight: 760; }
.overview-hero p { max-width: 720px; margin: 0; color: rgba(240, 255, 247, 0.94); font-size: 12px; line-height: 1.65; }
.hero-meta { display: flex; flex-wrap: wrap; gap: 7px 14px; margin-top: 13px; color: #dcf9e9; font-size: 10px; }
.network-status { padding: 2px 7px; border-radius: 999px; color: #ffd8c8; background: rgba(227, 122, 94, 0.2); }
.network-status.bound { color: #baf5d5; background: rgba(120, 227, 173, 0.16); }
.hero-actions { display: flex; flex-direction: column; gap: 8px; min-width: 160px; }
.ghost-btn, .primary-btn { display: inline-flex; align-items: center; gap: 7px; padding: 9px 12px; border-radius: 9px; font-size: 11px; font-weight: 650; cursor: pointer; }
.ghost-btn { border: 1px solid rgba(184, 245, 213, 0.3); color: #e9fff3; background: rgba(255, 255, 255, 0.08); }
.primary-btn { border: 0; color: #0d3d2c; background: #b9f2d4; }
.primary-btn em { margin-left: auto; padding: 1px 6px; border-radius: 999px; background: rgba(13, 61, 44, 0.13); font-size: 9px; font-style: normal; }

.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
.kpi-card { padding: 14px 15px; border: 1px solid #dceae0; border-radius: 14px; background: #fff; box-shadow: 0 8px 18px rgba(22, 77, 57, 0.04); }
.kpi-card.tone-coral { border-color: #f3d1c8; background: #fff9f7; }
.kpi-head { display: flex; align-items: center; gap: 6px; color: #52705f; font-size: 10px; font-weight: 650; }
.kpi-trend { margin-left: auto; padding: 2px 6px; border-radius: 999px; color: #52705f; background: #eef6f1; font-size: 9px; }
.kpi-trend.up { color: #176d52; background: #e4f6ec; }
.kpi-trend.down { color: #b4551f; background: #fff0e6; }
.kpi-trend small { opacity: 0.7; }
.kpi-card > strong { display: block; margin: 10px 0 3px; color: #123c2d; font-size: 28px; font-weight: 760; line-height: 1; }
.kpi-card > strong small { margin-left: 3px; color: #6a8375; font-size: 11px; }
.kpi-card p { margin: 0; color: #7d9186; font-size: 9px; }
.kpi-foot { display: block; margin-top: 9px; padding-top: 7px; border-top: 1px dashed #e4ede7; color: #9aada1; font-size: 8px; }

.overview-grid { display: grid; grid-template-columns: 1.1fr 1fr; gap: 12px; }
.panel-card { padding: 16px 17px; border: 1px solid #dceae0; border-radius: 14px; background: #fff; box-shadow: 0 8px 18px rgba(22, 77, 57, 0.04); }
.panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-bottom: 12px; }
.panel-kicker { color: #79a28c; font-size: 8px; font-weight: 750; letter-spacing: 0.14em; }
.panel-head h3 { margin: 3px 0 0; color: #183d2e; font-size: 14px; font-weight: 720; }
.soft-chip { padding: 3px 7px; border-radius: 999px; color: #517362; background: #eff7f2; font-size: 8px; white-space: nowrap; }
.soft-chip.danger { color: #b54b35; background: #fff0eb; }
.link-btn { padding: 0; border: 0; color: #1c7557; background: transparent; font-size: 9px; font-weight: 700; cursor: pointer; }

.queue-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 7px; }
.queue-cell { display: flex; flex-direction: column; gap: 2px; padding: 10px; border: 1px solid #e2ece6; border-radius: 10px; background: #f9fcfa; text-align: left; cursor: pointer; }
.queue-cell:hover { border-color: #b4d9c4; }
.queue-cell span { color: #5a7466; font-size: 9px; }
.queue-cell strong { color: #173f2f; font-size: 20px; font-weight: 750; }
.queue-cell small { color: #9bada2; font-size: 8px; }
.queue-cell.amber { background: #fffbf3; border-color: #f0e0bd; }
.queue-cell.teal { background: #f4fcf8; border-color: #cfe9dc; }
.queue-cell.blue { background: #f5faff; border-color: #cfe3f4; }
.queue-cell.indigo { background: #f7f7ff; border-color: #dde0f4; }
.queue-cell.green { background: #f3fbf6; border-color: #d2e9dc; }
.queue-note { display: flex; flex-wrap: wrap; gap: 6px 12px; margin-top: 10px; color: #84998c; font-size: 8px; }

.store-list { display: flex; flex-direction: column; gap: 8px; }
.store-row { display: flex; align-items: center; gap: 9px; padding: 7px 0; border-bottom: 1px dashed #e8f0eb; }
.store-row:last-child { border-bottom: 0; }
.store-avatar { display: inline-grid; width: 28px; height: 28px; place-items: center; border-radius: 9px; color: #1c6d51; background: #e6f6ed; font-size: 11px; font-weight: 750; }
.store-copy { display: flex; flex: 1; flex-direction: column; gap: 2px; }
.store-copy b { color: #29503d; font-size: 10px; }
.store-copy small { color: #94a99d; font-size: 8px; }
.store-tag { padding: 2px 6px; border-radius: 999px; font-size: 8px; font-weight: 650; }
.store-tag.coral { color: #b84931; background: #ffe4dc; }
.store-tag.mint { color: #1f7b59; background: #e2f6ec; }

.urgent-list { display: flex; flex-direction: column; gap: 6px; }
.urgent-row { display: flex; flex-direction: column; gap: 3px; padding: 8px 9px; border: 1px solid #f0e1d8; border-radius: 9px; background: #fffaf7; text-align: left; cursor: pointer; }
.urgent-row:hover { background: #fff3ec; }
.row-tags { display: flex; gap: 4px; }
.tag { padding: 1px 6px; border-radius: 999px; font-size: 8px; font-weight: 700; }
.tag.coral { color: #b84931; background: #ffe4dc; }
.tag.amber { color: #9a6616; background: #fff0ce; }
.tag.mint { color: #1f7b59; background: #e2f6ec; }
.urgent-row b { color: #3a5546; font-size: 10px; }
.urgent-row small { color: #9baca1; font-size: 8px; }

.scope-list { margin: 0; }
.scope-list div { display: flex; justify-content: space-between; gap: 10px; padding: 6px 0; border-bottom: 1px dashed #e8f0eb; font-size: 9px; }
.scope-list dt { color: #8ba094; }
.scope-list dd { margin: 0; color: #385847; text-align: right; }
.scope-action { display: flex; width: 100%; align-items: center; justify-content: center; gap: 6px; margin-top: 11px; padding: 8px; border: 1px solid #cbe5d7; border-radius: 8px; color: #1c6d51; background: #f4fbf7; font-size: 10px; font-weight: 650; cursor: pointer; }
.empty-line { margin: 5px 0; color: #9bada2; font-size: 9px; }
.overview-skeleton { padding: 20px; border: 1px solid #dceae0; border-radius: 14px; background: #fff; }

@media (max-width: 1050px) {
  .kpi-grid { grid-template-columns: repeat(2, 1fr); }
  .queue-grid { grid-template-columns: repeat(3, 1fr); }
  .overview-grid { grid-template-columns: 1fr; }
}

@media (max-width: 760px) {
  .overview-hero { flex-direction: column; align-items: stretch; padding: 19px; }
  .hero-actions { flex-direction: row; }
  .hero-actions button { flex: 1; }
  .kpi-grid, .queue-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>






