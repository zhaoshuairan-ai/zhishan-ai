<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyAiInsight, SupplyDashboard, SupplyMetrics } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import { formatDate } from '@/utils/format'
import SupplyInviteCard from './SupplyInviteCard.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  navigate: [view: SupplyPortalView]
  refresh: []
}>()

const EMPTY_METRICS: SupplyMetrics = {
  stores: 0,
  requests: 0,
  today_requests: 0,
  today_received: 0,
  pending: 0,
  allocating: 0,
  shipped: 0,
  received: 0,
  open_requests: 0,
  urgent_open: 0,
  shortage_open: 0,
  inventory_alerts: 0,
  fulfillment_rate: 0,
  inventory_value: 0,
  updated_at: '',
}

const metrics = computed(() => props.dashboard?.metrics || EMPTY_METRICS)
const stores = computed(() => props.dashboard?.stores || [])
const requests = computed(() => props.dashboard?.requests || [])
const inventory = computed(() => props.dashboard?.inventory || [])
const ai = computed(() => props.dashboard?.ai || null)
const nearExpiryDays = computed(() => props.dashboard?.meta?.near_expiry_days ?? 3)
const supplierCollaboration = computed(
  () => props.dashboard?.collaboration?.supplier || null,
)
const supplierId = computed(
  () => props.dashboard?.scope?.supplier_id || supplierCollaboration.value?.id || null,
)

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function localDateKey(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function dateKey(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : localDateKey(date)
}

function parseBusinessDate(): Date {
  const raw = ai.value?.context.date
  if (raw) {
    const parsed = new Date(`${raw}T00:00:00`)
    if (!Number.isNaN(parsed.getTime())) return parsed
  }
  return new Date()
}

const businessDate = computed(() => localDateKey(parseBusinessDate()))
const weekday = computed(() => ai.value?.context.weekday || '')
const weather = computed(() => ai.value?.context.weather || '天气数据待同步')
const coverageDays = computed(() => ai.value?.context.coverage_days ?? 2)

const fulfillmentRate = computed(() => {
  const raw = Number(metrics.value.fulfillment_rate || 0)
  if (Number.isFinite(raw) && raw > 0) return Math.min(100, Math.round(raw))
  const total = metrics.value.requests
  return total ? Math.round((metrics.value.received / total) * 100) : 0
})

function isNearExpiry(days?: number | null, status?: string | null): boolean {
  if (status === 'near_expiry' || status === 'expired') return true
  return typeof days === 'number' && days <= nearExpiryDays.value
}

const nearExpiryBatchCount = computed(() => {
  const batches = new Set<string>()
  for (const row of inventory.value) {
    if (!isNearExpiry(row.days_to_expiry, row.freshness_status)) continue
    batches.add(row.batch_no || `inv-${row.id}`)
  }
  for (const item of requests.value) {
    if (!isNearExpiry(item.days_to_expiry, item.near_expiry ? 'near_expiry' : null)) continue
    batches.add(item.batch_no || `request-${item.id}`)
  }
  return batches.size
})

const ringStyle = computed(() => ({
  '--fulfillment-angle': `${fulfillmentRate.value * 3.6}deg`,
}))

interface KpiCard {
  key: string
  label: string
  value: number | string
  suffix?: string
  hint: string
  tone: string
  icon: string
  view?: SupplyPortalView
}

const kpis = computed<KpiCard[]>(() => [
  {
    key: 'stores',
    label: '绑定门店',
    value: metrics.value.stores,
    suffix: '家',
    hint: '仅本供货商协同范围',
    tone: 'green',
    icon: 'Shop',
    view: 'store',
  },
  {
    key: 'today',
    label: '今日新需求',
    value: metrics.value.today_requests,
    suffix: '单',
    hint: `累计需求 ${metrics.value.requests} 单`,
    tone: 'teal',
    icon: 'DocumentAdd',
    view: 'store',
  },
  {
    key: 'requests',
    label: '累计需求',
    value: metrics.value.requests,
    suffix: '单',
    hint: `待确认 ${metrics.value.pending}、配货中 ${metrics.value.allocating}、已发货 ${metrics.value.shipped}、已签收 ${metrics.value.received}`,
    tone: 'green',
    icon: 'Tickets',
    view: 'store',
  },
  {
    key: 'pending',
    label: '待确认',
    value: metrics.value.pending,
    suffix: '单',
    hint: '等待供货商接单',
    tone: 'amber',
    icon: 'Clock',
    view: 'supplier',
  },
  {
    key: 'allocating',
    label: '配货中',
    value: metrics.value.allocating,
    suffix: '单',
    hint: '已确认配货量',
    tone: 'blue',
    icon: 'Box',
    view: 'supplier',
  },
  {
    key: 'shipped',
    label: '已发货',
    value: metrics.value.shipped,
    suffix: '单',
    hint: '冷链在途待签收',
    tone: 'indigo',
    icon: 'Van',
    view: 'trace',
  },
  {
    key: 'received',
    label: '已签收',
    value: metrics.value.received,
    suffix: '单',
    hint: '门店完成验收',
    tone: 'green',
    icon: 'CircleCheck',
    view: 'trace',
  },
  {
    key: 'fulfillment',
    label: '履约完成率',
    value: fulfillmentRate.value,
    suffix: '%',
    hint: `已签收 ${metrics.value.received} / 累计 ${metrics.value.requests}`,

    tone: 'mint',
    icon: 'TrendCharts',
    view: 'overview',
  },
  {
    key: 'shortage',
    label: '缺口预警',
    value: metrics.value.shortage_open,
    suffix: '项',
    hint: '缺货待替代或调拨',
    tone: 'red',
    icon: 'Warning',
    view: 'supplier',
  },
  {
    key: 'near-expiry',
    label: '临期优先批次',
    value: nearExpiryBatchCount.value,
    suffix: '批',
    hint: `${nearExpiryDays.value} 天内到期优先`,
    tone: 'orange',
    icon: 'AlarmClock',
    view: 'trace',
  },
  {
    key: 'urgent',
    label: '紧急单',
    value: metrics.value.urgent_open,
    suffix: '单',
    hint: '加急且未签收',
    tone: 'rose',
    icon: 'Lightning',
    view: 'supplier',
  },
])

const storeStats = computed(() => {
  const rows = stores.value.map((store) => {
    const list = requests.value.filter((item) => item.store_id === store.id)
    const received = list.filter((item) => item.status === 'received').length
    const open = list.filter((item) => item.status !== 'received').length
    return {
      id: store.id,
      name: store.name,
      code: store.code,
      manager: store.manager,
      total: list.length,
      open,
      received,
      rate: list.length ? Math.round((received / list.length) * 100) : 0,
    }
  })
  const max = Math.max(1, ...rows.map((row) => row.total))
  return rows.map((row) => ({ ...row, width: Math.round((row.total / max) * 100) }))
})

const maxStoreDemand = computed(() => Math.max(1, ...storeStats.value.map((row) => row.total)))

const trendDays = computed(() => {
  const base = parseBusinessDate()
  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(base)
    date.setDate(base.getDate() - (6 - index))
    const key = localDateKey(date)
    const demand = requests.value.filter((item) => dateKey(item.created_at) === key).length
    const done = requests.value.filter((item) => dateKey(item.received_at) === key).length
    return {
      key,
      label: `${pad(date.getMonth() + 1)}/${pad(date.getDate())}`,
      demand,
      done,
    }
  })
})

const maxTrend = computed(() =>
  Math.max(1, ...trendDays.value.flatMap((day) => [day.demand, day.done])),
)

const aiInsights = computed<SupplyAiInsight[]>(() => {
  const list = ai.value?.insights || []
  if (list.length) return list
  return [
    {
      key: 'gap',
      title: '缺口预警',
      value: `${metrics.value.shortage_open} 项`,
      text: '当前缺货需求已进入替代或调拨队列，可在供货商配货台查看具体缺口。',
      tone: 'danger',
      group_keys: [],
    },
    {
      key: 'urgent',
      title: '紧急单',
      value: `${metrics.value.urgent_open} 单`,
      text: '加急未签收需求优先占用库存与冷链运力，建议先于普通单处理。',
      tone: 'amber',
      group_keys: [],
    },
    {
      key: 'near_expiry',
      title: '临期优先',
      value: `${nearExpiryBatchCount.value} 批`,
      text: '临期批次会优先分配并标记到期日，签收后可回到批次与溯源查看完整链路。',
      tone: 'teal',
      group_keys: [],
    },
  ]
})

function insightIcon(tone: string): string {
  if (tone === 'danger') return 'Warning'
  if (tone === 'amber') return 'AlarmClock'
  return 'Refresh'
}

function updatedLabel(): string {
  return metrics.value.updated_at
    ? `${formatDate(metrics.value.updated_at, true)} 更新`
    : '等待企业数据同步'
}

function go(view: SupplyPortalView) {
  emit('navigate', view)
}

function storeDemandWidth(total: number): string {
  return `${Math.max(total ? 6 : 0, Math.round((total / maxStoreDemand.value) * 100))}%`
}

function trendHeight(value: number): string {
  return `${Math.max(value ? 8 : 2, Math.round((value / maxTrend.value) * 100))}%`
}
</script>

<template>
  <section id="supply-overview-workspace" class="overview-panel">
    <div class="overview-hero">
      <div class="hero-orb hero-orb--one" />
      <div class="hero-orb hero-orb--two" />
      <div class="hero-topline">
        <div class="hero-copy">
          <div class="hero-eyebrow">
            <span class="eyebrow-pulse" />
            ENTERPRISE SUPPLY COMMAND
            <span class="eyebrow-sep" />
            企业协同指挥台
          </div>
          <h1>企业供应链 <span>指挥台</span></h1>
          <p>
            从绑定门店缺料提报、供货商汇总配货到批次食安溯源，把协同范围内的要货、库存与履约状态收进一张实时看板。
          </p>
          <div class="hero-facts">
            <span><b>{{ metrics.stores }}</b> 家绑定门店</span>
            <span><b>{{ metrics.open_requests }}</b> 条进行中</span>
            <span><b>{{ metrics.urgent_open }}</b> 条加急</span>
            <span class="hero-updated">{{ updatedLabel() }}</span>
          </div>
        </div>

        <div class="hero-board">
          <div class="ring-card">
            <div class="fulfillment-ring" :style="ringStyle">
              <div class="ring-inner">
                <strong>{{ fulfillmentRate }}<small>%</small></strong>
                <span>履约完成率</span>
              </div>
            </div>
            <div class="ring-caption">
              <b>绑定门店履约</b>
              <small>{{ metrics.received }} 已签收 / {{ metrics.requests }} 累计需求</small>
            </div>
          </div>

          <div class="mini-distribution">
            <div class="mini-head">
              <span>绑定门店需求分布</span>
              <em>协同范围</em>
            </div>
            <div v-for="store in storeStats" :key="store.id" class="mini-store-row">
              <span class="mini-store-name">{{ store.name }}</span>
              <span class="mini-track"><i :style="{ width: storeDemandWidth(store.total) }" /></span>
              <b>{{ store.total }}</b>
            </div>
            <div v-if="!storeStats.length" class="mini-empty">暂无门店数据</div>
          </div>

          <div class="hero-actions">
            <button type="button" class="hero-action hero-action--primary" @click="go('store')">
              <el-icon><Shop /></el-icon>
              去门店要货
            </button>
            <button type="button" class="hero-action" @click="go('supplier')">
              <el-icon><Van /></el-icon>
              去供货商配货
            </button>
            <button type="button" class="hero-action" @click="go('trace')">
              <el-icon><Box /></el-icon>
              去批次溯源
            </button>
          </div>
        </div>
      </div>

      <div class="hero-bottomline">
        <span class="hero-date">
          <el-icon><Calendar /></el-icon>
          业务日 {{ businessDate }}<template v-if="weekday"> · {{ weekday }}</template>
        </span>
        <span>{{ weather }} · 建议覆盖 {{ coverageDays }} 天备货</span>
        <span class="hero-scope">统计口径：已绑定门店 · 按企业协同范围隔离</span>
      </div>
    </div>

    <div v-if="!dashboard" class="overview-skeleton">
      <el-skeleton :rows="8" animated />
    </div>

    <template v-else>
      <SupplyInviteCard
        :collaboration="supplierCollaboration"
        :supplier-id="supplierId"
        :loading="loading"
        mode="summary"
        @refresh="emit('refresh')"
      />

      <section class="overview-section">
        <div class="section-head">
          <div>
            <span class="section-kicker">ENTERPRISE KPI · LIVE</span>
            <h2>绑定门店实时指标</h2>
            <p>今日与累计需求、履约、缺口与批次风险统一口径；仅统计本供货商已绑定的门店。</p>
          </div>
          <span class="scope-chip">企业协同口径</span>
        </div>

        <div class="kpi-grid">
          <button
            v-for="kpi in kpis"
            :key="kpi.key"
            type="button"
            class="overview-kpi"
            :class="`tone-${kpi.tone}`"
            @click="kpi.view && go(kpi.view)"
          >
            <span class="kpi-top">
              <span class="kpi-icon"><el-icon><component :is="kpi.icon" /></el-icon></span>
              <span class="kpi-label">{{ kpi.label }}</span>
              <span class="kpi-go"><el-icon><ArrowRight /></el-icon></span>
            </span>
            <strong class="kpi-value">{{ kpi.value }}<small v-if="kpi.suffix">{{ kpi.suffix }}</small></strong>
            <span class="kpi-hint">{{ kpi.hint }}</span>
          </button>
        </div>
      </section>

      <section class="insight-section">
        <div class="section-head">
          <div>
            <span class="section-kicker">AI DAILY BRIEF</span>
            <h2>AI 今日洞察</h2>
            <p>结合缺口、加急、临期与历史消耗生成；只作为配货决策参考。</p>
          </div>
          <button type="button" class="text-action" @click="go('supplier')">
            去处理配货
            <el-icon><ArrowRight /></el-icon>
          </button>
        </div>

        <div class="insight-grid">
          <article
            v-for="insight in aiInsights"
            :key="insight.key"
            class="insight-card"
            :class="`tone-${insight.tone}`"
          >
            <div class="insight-icon"><el-icon><component :is="insightIcon(insight.tone)" /></el-icon></div>
            <div class="insight-body">
              <div class="insight-title">
                <span>{{ insight.title }}</span>
                <b>{{ insight.value }}</b>
              </div>
              <p>{{ insight.text }}</p>
            </div>
          </article>
        </div>

        <div class="ai-context-line">
          <span><el-icon><MagicStick /></el-icon> {{ ai?.context.data_note || '演示数据 · AI 规则建议' }}</span>
          <span v-if="ai?.generated_at">洞察生成 {{ formatDate(ai.generated_at, true) }}</span>
          <span>知识引用 {{ ai?.knowledge_sources.length || 0 }} 条</span>
        </div>
      </section>

      <section class="chart-grid">
        <article class="chart-card store-chart">
          <div class="chart-head">
            <div>
              <span class="section-kicker">STORE DEMAND</span>
              <h3>各门店需求分布</h3>
            </div>
            <span class="scope-chip">按门店口径</span>
          </div>
          <div class="store-bars">
            <div v-for="store in storeStats" :key="store.id" class="store-bar-row">
              <div class="store-bar-meta">
                <span class="store-bar-name">{{ store.name }}</span>
                <small>{{ store.code }} · {{ store.manager }}</small>
              </div>
              <div class="store-bar-track">
                <i :style="{ width: storeDemandWidth(store.total) }" />
                <span class="store-bar-open" :style="{ width: storeDemandWidth(store.open) }" />
              </div>
              <div class="store-bar-value">
                <b>{{ store.total }}</b>
                <small>进行 {{ store.open }} · 签收率 {{ store.rate }}%</small>
              </div>
            </div>
            <div v-if="!storeStats.length" class="chart-empty">暂无门店需求数据</div>
          </div>
          <div class="chart-legend">
            <span><i class="legend-total" /> 全部需求</span>
            <span><i class="legend-open" /> 进行中</span>
          </div>
        </article>

        <article class="chart-card trend-chart">
          <div class="chart-head">
            <div>
              <span class="section-kicker">7-DAY FULFILLMENT</span>
              <h3>近 7 日履约趋势</h3>
            </div>
            <span class="scope-chip">按业务日</span>
          </div>
          <div class="trend-bars">
            <div v-for="day in trendDays" :key="day.key" class="trend-day">
              <div class="trend-track">
                <i class="trend-demand" :style="{ height: trendHeight(day.demand) }" />
                <i class="trend-done" :style="{ height: trendHeight(day.done) }" />
              </div>
              <b>{{ day.demand }}/{{ day.done }}</b>
              <span>{{ day.label }}</span>
            </div>
          </div>
          <div class="chart-legend">
            <span><i class="legend-demand" /> 新建需求</span>
            <span><i class="legend-done" /> 完成签收</span>
            <span class="trend-note">单位：单</span>
          </div>
        </article>
      </section>

      <section class="overview-footer-strip">
        <div>
          <span class="section-kicker">OPERATING NOTE</span>
          <p>
            待确认 {{ metrics.pending }} · 配货中 {{ metrics.allocating }} · 已发货 {{ metrics.shipped }} ·
            已签收 {{ metrics.received }}，履约链路按“门店提报 → 供方配货 → 批次发货 → 门店签收”推进。
          </p>
        </div>
        <div class="footer-strip-actions">
          <button type="button" @click="go('supplier')">查看缺口与替代</button>
          <button type="button" @click="go('trace')">查看批次溯源</button>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.overview-panel {
  display: flex;
  flex-direction: column;
  gap: 18px;
  color: var(--supply-ink, #142b25);
}

.overview-hero {
  position: relative;
  overflow: hidden;
  padding: 30px 30px 18px;
  border-radius: 24px;
  background:
    radial-gradient(circle at 86% 18%, rgba(91, 214, 158, 0.2), transparent 30%),
    radial-gradient(circle at 10% 110%, rgba(54, 180, 138, 0.16), transparent 36%),
    linear-gradient(135deg, #0b3028 0%, #123f33 54%, #0a2821 100%);
  box-shadow: 0 24px 48px rgba(17, 67, 52, 0.18);
  color: #effff7;
}

.hero-orb {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  filter: blur(2px);
}

.hero-orb--one {
  top: -120px;
  right: 20%;
  width: 300px;
  height: 300px;
  border: 1px solid rgba(145, 248, 202, 0.14);
  box-shadow: 0 0 90px rgba(64, 204, 147, 0.12) inset;
}

.hero-orb--two {
  right: -80px;
  bottom: -120px;
  width: 260px;
  height: 260px;
  background: rgba(64, 203, 146, 0.08);
}

.hero-topline {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(390px, 0.86fr);
  gap: 28px;
  align-items: center;
}

.hero-eyebrow {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  color: #9fe3c8;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.13em;
}

.eyebrow-pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #77edb6;
  box-shadow: 0 0 0 4px rgba(119, 237, 182, 0.12);
}

.eyebrow-sep {
  width: 20px;
  height: 1px;
  background: rgba(159, 227, 200, 0.32);
}

.hero-copy h1 {
  margin: 13px 0 9px;
  color: #f5fff9;
  font-size: clamp(30px, 3.4vw, 44px);
  font-weight: 780;
  letter-spacing: -0.045em;
  line-height: 1.12;
}

.hero-copy h1 span {
  color: #8df3c2;
}

.hero-copy p {
  max-width: 640px;
  margin: 0;
  color: rgba(226, 250, 238, 0.7);
  font-size: 13px;
  line-height: 1.75;
}

.hero-facts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-top: 18px;
  color: rgba(218, 246, 232, 0.64);
  font-size: 11px;
}

.hero-facts b {
  margin-right: 2px;
  color: #f1fff7;
  font-size: 18px;
  font-weight: 760;
}

.hero-updated {
  padding-left: 12px;
  border-left: 1px solid rgba(190, 239, 216, 0.2);
  color: rgba(190, 239, 216, 0.5);
}

.hero-board {
  display: grid;
  gap: 10px;
  padding: 14px;
  border: 1px solid rgba(167, 239, 207, 0.15);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.055);
  backdrop-filter: blur(10px);
}

.ring-card {
  display: flex;
  align-items: center;
  gap: 14px;
}

.fulfillment-ring {
  width: 96px;
  height: 96px;
  flex: 0 0 96px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: conic-gradient(#77edb6 0 var(--fulfillment-angle), rgba(231, 255, 242, 0.12) var(--fulfillment-angle) 360deg);
  box-shadow: 0 0 28px rgba(57, 205, 142, 0.16);
}

.ring-inner {
  width: 76px;
  height: 76px;
  display: grid;
  place-content: center;
  gap: 2px;
  border-radius: 50%;
  background: #123e33;
  text-align: center;
}

.ring-inner strong {
  color: #f4fff9;
  font-size: 23px;
  line-height: 1;
  letter-spacing: -0.04em;
}

.ring-inner strong small {
  font-size: 11px;
  font-weight: 600;
}

.ring-inner span {
  color: rgba(196, 239, 216, 0.58);
  font-size: 9px;
}

.ring-caption b {
  display: block;
  color: #e9fff4;
  font-size: 13px;
}

.ring-caption small {
  display: block;
  margin-top: 5px;
  color: rgba(190, 233, 211, 0.54);
  font-size: 9px;
  line-height: 1.5;
}

.mini-distribution {
  padding: 10px 11px;
  border: 1px solid rgba(170, 239, 207, 0.1);
  border-radius: 12px;
  background: rgba(5, 31, 24, 0.24);
}

.mini-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
  color: rgba(226, 250, 238, 0.68);
  font-size: 10px;
}

.mini-head em {
  color: #82efbd;
  font-size: 9px;
  font-style: normal;
}

.mini-store-row {
  display: grid;
  grid-template-columns: 65px minmax(0, 1fr) 24px;
  gap: 8px;
  align-items: center;
  margin-top: 6px;
  color: rgba(219, 247, 233, 0.7);
  font-size: 9px;
}

.mini-store-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini-track {
  height: 5px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(226, 255, 241, 0.1);
}

.mini-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #54d39b, #a0f6c9);
}

.mini-store-row b {
  color: #effff7;
  font-size: 10px;
  text-align: right;
}

.mini-empty {
  color: rgba(204, 238, 221, 0.42);
  font-size: 9px;
}

.hero-actions {
  display: flex;
  gap: 6px;
}

.hero-action {
  flex: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 8px 6px;
  border: 1px solid rgba(177, 241, 210, 0.2);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(235, 255, 245, 0.78);
  font-size: 9px;
  font-weight: 650;
  cursor: pointer;
  transition: 0.18s ease;
}

.hero-action:hover {
  border-color: rgba(159, 243, 203, 0.48);
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
}

.hero-action--primary {
  border-color: rgba(155, 244, 199, 0.42);
  background: #61d9a4;
  color: #0b3529;
}

.hero-action--primary:hover {
  background: #82e9b8;
  color: #082b21;
}

.hero-bottomline {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 22px;
  padding-top: 13px;
  border-top: 1px solid rgba(182, 239, 213, 0.12);
  color: rgba(197, 236, 218, 0.52);
  font-size: 9px;
}

.hero-date {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: rgba(217, 248, 233, 0.74);
}

.hero-scope {
  margin-left: auto;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(115, 229, 174, 0.1);
  color: #90eac0;
}

.overview-skeleton {
  padding: 24px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 18px;
  background: #fff;
}

.overview-section,
.insight-section {
  padding: 20px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 10px 24px rgba(31, 78, 59, 0.04);
}

.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 15px;
}

.section-kicker {
  display: block;
  color: #8aa398;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.13em;
}

.section-head h2 {
  margin: 4px 0 4px;
  color: #173c2f;
  font-size: 21px;
  font-weight: 760;
  letter-spacing: -0.025em;
}

.section-head p {
  margin: 0;
  color: #7f9289;
  font-size: 11px;
  line-height: 1.65;
}

.scope-chip {
  flex: none;
  padding: 4px 9px;
  border: 1px solid #dbeae1;
  border-radius: 999px;
  background: #f4faf6;
  color: #6d8b7c;
  font-size: 9px;
  white-space: nowrap;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 9px;
}

.overview-kpi {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 7px;
  min-width: 0;
  padding: 13px;
  border: 1px solid #e4ece7;
  border-radius: 13px;
  background: #fbfdfb;
  text-align: left;
  cursor: pointer;
  transition: 0.18s ease;
}

.overview-kpi:hover {
  transform: translateY(-2px);
  border-color: #b9d8c7;
  box-shadow: 0 10px 20px rgba(35, 104, 76, 0.08);
}

.kpi-top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.kpi-icon {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 7px;
  background: #e9f6ee;
  color: #2d8867;
  font-size: 12px;
}

.kpi-label {
  overflow: hidden;
  color: #698175;
  font-size: 10px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kpi-go {
  margin-left: auto;
  color: #b3c6bb;
  font-size: 10px;
}

.kpi-value {
  color: #183d2f;
  font-size: 25px;
  font-weight: 780;
  letter-spacing: -0.04em;
  line-height: 1;
}

.kpi-value small {
  margin-left: 3px;
  color: #81968b;
  font-size: 10px;
  font-weight: 600;
}

.kpi-hint {
  overflow: hidden;
  color: #96a89f;
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tone-amber .kpi-icon,
.tone-orange .kpi-icon {
  background: #fff5e1;
  color: #b27b1c;
}

.tone-red .kpi-icon,
.tone-rose .kpi-icon {
  background: #fff0ef;
  color: #c34d46;
}

.tone-blue .kpi-icon,
.tone-indigo .kpi-icon {
  background: #edf3ff;
  color: #4b70b9;
}

.tone-mint .kpi-icon,
.tone-teal .kpi-icon {
  background: #e8f8f2;
  color: #1b9574;
}

.text-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 0;
  background: transparent;
  color: #2a8466;
  font-size: 10px;
  font-weight: 650;
  cursor: pointer;
}

.text-action:hover {
  color: #126448;
}

.insight-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.insight-card {
  display: flex;
  gap: 10px;
  padding: 13px;
  border: 1px solid #e5eee8;
  border-radius: 13px;
  background: linear-gradient(145deg, #fbfdfb, #f5faf6);
}

.insight-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: 9px;
  background: #eaf7ef;
  color: #2b8967;
}

.insight-card.tone-danger .insight-icon {
  background: #fff1ef;
  color: #c45545;
}

.insight-card.tone-amber .insight-icon {
  background: #fff6e5;
  color: #b17a20;
}

.insight-body {
  min-width: 0;
}

.insight-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.insight-title span {
  color: #315747;
  font-size: 11px;
  font-weight: 700;
}

.insight-title b {
  color: #1e4b39;
  font-size: 15px;
  letter-spacing: -0.02em;
}

.insight-body p {
  margin: 5px 0 0;
  color: #7d9287;
  font-size: 10px;
  line-height: 1.65;
}

.ai-context-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 11px;
  color: #93a69c;
  font-size: 9px;
}

.ai-context-line span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.chart-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  gap: 16px;
}

.chart-card {
  min-width: 0;
  padding: 18px 19px 14px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 10px 24px rgba(31, 78, 59, 0.04);
}

.chart-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 15px;
}

.chart-head h3 {
  margin: 4px 0 0;
  color: #1b3f32;
  font-size: 17px;
  font-weight: 740;
}

.store-bars {
  display: grid;
  gap: 12px;
}

.store-bar-row {
  display: grid;
  grid-template-columns: 112px minmax(0, 1fr) 94px;
  gap: 10px;
  align-items: center;
}

.store-bar-meta {
  min-width: 0;
}

.store-bar-name {
  display: block;
  overflow: hidden;
  color: #315a49;
  font-size: 11px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-bar-meta small {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  color: #9aaca2;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-bar-track {
  position: relative;
  height: 9px;
  overflow: hidden;
  border-radius: 999px;
  background: #edf4ef;
}

.store-bar-track i {
  position: absolute;
  inset: 0 auto 0 0;
  min-width: 0;
  border-radius: inherit;
  background: linear-gradient(90deg, #8bcdb1, #bce6d2);
}

.store-bar-track .store-bar-open {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2b8d6c, #64c99e);
  opacity: 0.85;
}

.store-bar-value {
  text-align: right;
}

.store-bar-value b {
  color: #1c4b37;
  font-size: 15px;
}

.store-bar-value small {
  display: block;
  margin-top: 2px;
  color: #94a79d;
  font-size: 8px;
  white-space: nowrap;
}

.chart-legend {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 15px;
  padding-top: 10px;
  border-top: 1px dashed #e1ebe5;
  color: #8fa196;
  font-size: 9px;
}

.chart-legend span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.chart-legend i {
  width: 7px;
  height: 7px;
  border-radius: 2px;
}

.legend-total {
  background: #c3e6d5;
}

.legend-open {
  background: #3c9875;
}

.legend-demand {
  background: #9dc9b6;
}

.legend-done {
  background: #267f60;
}

.trend-note {
  margin-left: auto;
}

.trend-bars {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 8px;
  align-items: end;
  min-height: 142px;
}

.trend-day {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.trend-track {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 3px;
  width: 100%;
  height: 92px;
  padding: 0 4px;
  border-bottom: 1px solid #e3ece7;
  box-sizing: border-box;
}

.trend-track i {
  display: block;
  width: 9px;
  min-height: 2px;
  border-radius: 4px 4px 1px 1px;
  transition: height 0.3s ease;
}

.trend-demand {
  background: #b6dac9;
}

.trend-done {
  background: #3f9876;
}

.trend-day b {
  color: #4b6c5b;
  font-size: 9px;
  font-weight: 650;
}

.trend-day span {
  color: #9aaca2;
  font-size: 8px;
  white-space: nowrap;
}

.chart-empty {
  padding: 22px 0;
  color: #9bada3;
  font-size: 11px;
  text-align: center;
}

.overview-footer-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 15px 18px;
  border: 1px solid #dcebe2;
  border-radius: 15px;
  background: linear-gradient(135deg, #f5fbf7, #eef8f2);
}

.overview-footer-strip p {
  margin: 5px 0 0;
  color: #70897b;
  font-size: 10px;
  line-height: 1.7;
}

.footer-strip-actions {
  display: flex;
  gap: 7px;
  flex: none;
}

.footer-strip-actions button {
  padding: 8px 11px;
  border: 1px solid #cbe0d4;
  border-radius: 8px;
  background: #fff;
  color: #307a5e;
  font-size: 9px;
  font-weight: 650;
  cursor: pointer;
}

.footer-strip-actions button:hover {
  border-color: #98c9ae;
  background: #f8fdfa;
}

@media (max-width: 1180px) {
  .hero-topline {
    grid-template-columns: minmax(0, 1fr);
  }

  .hero-board {
    grid-template-columns: minmax(170px, 0.8fr) minmax(0, 1.2fr);
    align-items: center;
  }

  .hero-actions {
    grid-column: 1 / -1;
  }

  .kpi-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .chart-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .insight-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .overview-hero {
    padding: 24px 20px 15px;
  }
}

@media (max-width: 720px) {
  .overview-panel {
    gap: 13px;
  }

  .overview-section,
  .insight-section,
  .chart-card {
    padding: 15px;
    border-radius: 15px;
  }

  .hero-board {
    grid-template-columns: minmax(0, 1fr);
  }

  .hero-actions {
    flex-wrap: wrap;
  }

  .hero-action {
    min-width: 30%;
  }

  .hero-bottomline {
    gap: 7px 12px;
  }

  .hero-scope {
    margin-left: 0;
  }

  .section-head {
    flex-direction: column;
    gap: 7px;
  }

  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .overview-kpi {
    padding: 11px;
  }

  .kpi-value {
    font-size: 22px;
  }

  .store-bar-row {
    grid-template-columns: 92px minmax(0, 1fr);
  }

  .store-bar-value {
    grid-column: 2;
    display: flex;
    align-items: baseline;
    justify-content: flex-end;
    gap: 6px;
    margin-top: -4px;
  }

  .store-bar-value small {
    margin: 0;
  }

  .overview-footer-strip {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .footer-strip-actions {
    width: 100%;
  }

  .footer-strip-actions button {
    flex: 1;
  }
}
</style>
