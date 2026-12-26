<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyInvite, SupplyMetrics, SupplyRequest } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import { isOpenSupplyRequest, supplyQuantityLabel } from '@/utils/supply'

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
const inventory = computed(() => props.dashboard?.inventory || [])
const inviteRows = ref<SupplyInvite[]>(props.dashboard?.invites || [])
const inviteLoaded = ref(false)
const invites = computed(() =>
  inviteLoaded.value ? inviteRows.value : props.dashboard?.invites || [],
)
const networks = computed(() => props.dashboard?.supplier_options || [])
const inviteBusy = ref<number | null>(null)

async function loadInvites(): Promise<void> {
  try {
    const data = await supplyApi.invites({}, { role: 'admin' })
    inviteRows.value = data.items
    inviteLoaded.value = true
  } catch {
    // 看板兜底仍显示服务端 dashboard.invites，不把已有数据清空。
  }
}

function handleWindowFocus(): void {
  if (document.visibilityState === 'visible') void loadInvites()
}

onMounted(() => {
  void loadInvites()
  window.addEventListener('focus', handleWindowFocus)
})

onBeforeUnmount(() => {
  window.removeEventListener('focus', handleWindowFocus)
})
const pendingBinding = computed(
  () => props.dashboard?.binding_request_summary?.pending_count || 0,
)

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
    { key: 'accepted', label: '已接单', count: map.get('accepted') ?? metrics.value.accepted, tone: 'blue' },
    {
      key: 'allocating',
      label: '配货中',
      count: map.get('allocating') ?? metrics.value.allocating,
      tone: 'cyan',
    },
    { key: 'shipped', label: '已发货', count: map.get('shipped') ?? metrics.value.shipped, tone: 'purple' },
    { key: 'received', label: '已签收', count: map.get('received') ?? metrics.value.received, tone: 'green' },
  ]
})

const statusMax = computed(() => Math.max(1, ...statusRows.value.map((row) => row.count)))
const networkStoreCount = computed(() => stores.value.filter((store) => store.supplier_id).length)
const globalStoreCount = computed(() => metrics.value.stores || stores.value.length)
const pendingWarnings = computed(() => {
  const value = Number(metrics.value.pending_warnings || 0)
  if (value) return value
  const ids = new Set<number>()
  for (const item of requests.value) {
    if (item.status === 'received') continue
    if (item.urgency === 'urgent' || item.stock_status === 'shortage' || item.substitute_name) ids.add(item.id)
  }
  return ids.size
})
const auditTotal = computed(() => props.dashboard?.audit_summary?.total ?? 0)
const auditToday = computed(() => props.dashboard?.audit_summary?.today ?? 0)

function overdueInfo(item: SupplyRequest): { overdue: boolean; label: string } {
  if (!item.expected_at || item.status === 'received') return { overdue: false, label: '' }
  const expected = new Date(item.expected_at).getTime()
  if (Number.isNaN(expected) || expected >= Date.now()) return { overdue: false, label: '' }
  const totalMinutes = Math.max(1, Math.floor((Date.now() - expected) / 60000))
  if (totalMinutes < 60) return { overdue: true, label: `已超期 ${totalMinutes}分钟` }
  if (totalMinutes < 24 * 60) {
    const hours = Math.floor(totalMinutes / 60)
    const minutes = totalMinutes % 60
    return { overdue: true, label: `已超期 ${hours}小时${minutes ? `${minutes}分` : ''}` }
  }
  const days = Math.floor(totalMinutes / (24 * 60))
  const hours = Math.floor((totalMinutes % (24 * 60)) / 60)
  return { overdue: true, label: `已超期 ${days}天${hours ? `${hours}小时` : ''}` }
}

function isOverdue(item: SupplyRequest): boolean {
  return overdueInfo(item).overdue
}

function trendUnit(row: { key: string }): string {
  return row.key === 'fulfillment' ? '%' : row.key === 'shortage' ? '项' : '单'
}

function trendComparison(row: { key: string; trend: { current: number; previous: number } }): string {
  const unit = trendUnit(row)
  if (row.key === 'shortage') {
    return `今日新增缺口 ${metrics.value.today_shortage} 项；当前待处理预警 ${pendingWarnings.value} 条（加急${metrics.value.urgent_open}/缺口${metrics.value.shortage_open}，含跨日未处理）`
  }
  if (row.key === 'fulfillment') {
    return `已签收 ${metrics.value.received} / 累计 ${metrics.value.requests} 单`
  }
  return `今日 ${row.trend.current}${unit} / 昨日 ${row.trend.previous}${unit}`
}

function trendPill(row: { key: string; trend: { display: string; label: string; current: number; previous: number } }): string {
  if (row.key === 'shortage') return `${pendingWarnings.value} 条待处理`
  if (row.key === 'fulfillment') {
    return `今日 ${row.trend.current}% / 昨日 ${row.trend.previous}%`
  }
  return `${row.trend.display} ${row.trend.label}`
}

function trendPillClass(row: { key: string; trend: { display: string } }): string {
  if (row.key === 'shortage') return 'flat'
  return trendClass(row.trend.display)
}

function openHandleRequest(item: SupplyRequest): void {
  emit('open-request', item.id)
  ElMessage.info('已打开需求详情；指挥台可查看流转记录，接单/改期等操作请在对应门店或供货商端完成。')
}

function promptRenegotiate(item: SupplyRequest): void {
  emit('open-request', item.id)
  ElMessage.info(`已打开「${item.request_no}」详情，请在门店端重新约定到货时间。`)
}

function promptUrgent(item: SupplyRequest): void {
  emit('open-request', item.id)
  ElMessage.info(`已打开「${item.request_no}」详情；加急标记需由所属门店在门店端提交。`)
}

const urgentRequests = computed(() =>
  [...requests.value]
    .filter(
      (item) =>
        item.status !== 'received' &&
        (item.urgency === 'urgent' ||
          item.stock_status === 'shortage' ||
          !!item.substitute_name ||
          isOverdue(item)),
    )
    .sort((a, b) => {
      if (a.urgency !== b.urgency) return a.urgency === 'urgent' ? -1 : 1
      const aOverdue = isOverdue(a) ? 1 : 0
      const bOverdue = isOverdue(b) ? 1 : 0
      if (aOverdue !== bOverdue) return bOverdue - aOverdue
      return Number(b.standard_quantity || b.quantity) - Number(a.standard_quantity || a.quantity)
    })
    .slice(0, 8),
)
const overdueOpenCount = computed(
  () => requests.value.filter((item) => item.status !== 'received' && isOverdue(item)).length,
)

interface DemandUnitRow {
  unit: string
  quantity: number
  standard: number
  count: number
  mixedFactor: boolean
}

function demandUnitRows(list: SupplyRequest[]): DemandUnitRow[] {
  const grouped = new Map<
    string,
    { quantity: number; standard: number; count: number; factors: Set<string> }
  >()
  for (const item of list) {
    const unit = item.unit || '单位'
    const quantity = Number(item.quantity || 0)
    const standard = Number(
      item.standard_quantity || (unit === 'kg' ? quantity : 0),
    )
    const row = grouped.get(unit) || {
      quantity: 0,
      standard: 0,
      count: 0,
      factors: new Set<string>(),
    }
    row.quantity += quantity
    row.standard += standard
    row.count += 1
    if (quantity > 0) {
      row.factors.add(String(Number((standard / quantity).toFixed(3))))
    }
    grouped.set(unit, row)
  }
  return [...grouped.entries()]
    .map(([unit, row]) => ({
      unit,
      quantity: Number(row.quantity.toFixed(2)),
      standard: Number(row.standard.toFixed(2)),
      count: row.count,
      mixedFactor: row.factors.size > 1,
    }))
    .sort((a, b) => (a.unit === 'kg' ? -1 : b.unit === 'kg' ? 1 : a.unit.localeCompare(b.unit, 'zh-CN')))
}

function formatDemandNumber(value: number): string {
  return String(Number(value.toFixed(2)))
}

function demandUnitText(row: DemandUnitRow): string {
  const quantity = formatDemandNumber(row.quantity)
  if (row.unit === 'kg') return `${quantity}kg`
  if (!row.standard) return `${quantity}${row.unit}`
  const factor = row.quantity ? row.standard / row.quantity : 0
  const factorText = row.mixedFactor
    ? '按各商品标准规格折算'
    : `${formatDemandNumber(factor)}kg/${row.unit}`
  return `${quantity}${row.unit}（约${formatDemandNumber(row.standard)}kg，${factorText}）`
}

function combineUnitRows(rows: DemandUnitRow[]): DemandUnitRow[] {
  const grouped = new Map<
    string,
    { quantity: number; standard: number; count: number; factors: Set<string> }
  >()
  for (const row of rows) {
    const bucket = grouped.get(row.unit) || {
      quantity: 0,
      standard: 0,
      count: 0,
      factors: new Set<string>(),
    }
    bucket.quantity += row.quantity
    bucket.standard += row.standard
    bucket.count += row.count
    if (row.quantity > 0) {
      bucket.factors.add(String(Number((row.standard / row.quantity).toFixed(3))))
    }
    grouped.set(row.unit, bucket)
  }
  return [...grouped.entries()].map(([unit, row]) => ({
    unit,
    quantity: Number(row.quantity.toFixed(2)),
    standard: Number(row.standard.toFixed(2)),
    count: row.count,
    mixedFactor: row.factors.size > 1,
  }))
}

function localDateKey(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

const todayKey = computed(() => localDateKey(new Date().toISOString()))

const storeDemand = computed(() => {
  const rows = stores.value.map((store) => {
    const list = requests.value.filter((item) => item.store_id === store.id)
    // 与门店端共用同一个“未完成”口径，避免指挥台漏算 accepted 或把其他状态算进来。
    const openList = list.filter(isOpenSupplyRequest)
    const historicalOpen = openList.filter((item) => {
      const created = localDateKey(item.created_at)
      return Boolean(created && todayKey.value && created < todayKey.value)
    }).length
    const unitRows = demandUnitRows(list)
    return {
      id: store.id,
      name: store.name,
      code: store.code,
      independent: !store.supplier_id,
      count: list.length,
      open: openList.length,
      historicalOpen,
      received: list.length - openList.length,
      units: unitRows.map(demandUnitText).join(' / ') || '暂无要货',
      unitRows,
      urgent: openList.filter((item) => item.urgency === 'urgent').length,
    }
  })
  const max = Math.max(1, ...rows.map((row) => row.count))
  return rows
    .sort((a, b) => b.count - a.count || a.id - b.id)
    .map((row) => ({ ...row, ratio: row.count / max }))
})

const storeTotals = computed(() => {
  // 汇总只从明细行累加，保证“门店需求分布”的合计与逐店展示永远同源。
  const totalUnitRows = combineUnitRows(
    storeDemand.value.flatMap((store) => store.unitRows),
  )
  return {
    count: storeDemand.value.reduce((sum, store) => sum + store.count, 0),
    open: storeDemand.value.reduce((sum, store) => sum + store.open, 0),
    historicalOpen: storeDemand.value.reduce((sum, store) => sum + store.historicalOpen, 0),
    received: storeDemand.value.reduce((sum, store) => sum + store.received, 0),
    units: totalUnitRows.map(demandUnitText).join(' / '),
    unitRows: totalUnitRows,
  }
})

const inviteSummary = computed(() => {
  const store = invites.value.filter((item) => item.code_type === 'store')
  const supplier = invites.value.filter((item) => item.code_type === 'supplier')
  return {
    store: store.filter((item) => item.is_valid).length,
    storeRevoked: store.filter((item) => item.status === 'revoked').length,
    storeTotal: store.length,
    supplier: supplier.filter((item) => item.is_valid).length,
    supplierRevoked: supplier.filter((item) => item.status === 'revoked').length,
    supplierTotal: supplier.length,
  }
})

function pickInvite(type: 'store' | 'supplier'): SupplyInvite | null {
  return invites.value.find((item) => item.code_type === type && item.is_valid) || null
}

const activeStoreInvite = computed(() => pickInvite('store'))
const activeSupplierInvite = computed(() => pickInvite('supplier'))
function inviteTarget(invite: SupplyInvite | null): string {
  if (!invite) return '—'
  return (
    invite.binding_target_label ||
    invite.binding_target ||
    (invite.code_type === 'store' ? '待绑定门店' : invite.network_name || '待绑定供货网络')
  )
}

function inviteUsage(invite: SupplyInvite): string {
  return invite.single_use ? '一次性' : '多次使用'
}

function inviteBound(invite: SupplyInvite): string {
  return invite.code_type === 'store' ? `${invite.used_count} 家` : `${invite.used_count} 个网络`
}

async function copyInvite(invite: SupplyInvite | null): Promise<void> {
  if (!invite) return
  try {
    await navigator.clipboard.writeText(invite.code)
    ElMessage.success(`已复制 ${invite.code}`)
  } catch {
    ElMessage.info(`请手动复制：${invite.code}`)
  }
}

function openInviteManager(): void {
  emit('navigate', 'command-invites')
}

async function refreshInvite(invite: SupplyInvite | null): Promise<void> {
  if (!invite || inviteBusy.value) return
  try {
    await ElMessageBox.confirm(
      `将 ${invite.code} 的有效期重置为 7 天、使用余量重置为 ${invite.max_uses} 次；邀请码本身不更换，已绑定门店/网络不受影响。`,
      '重置有效期与余量',
      { confirmButtonText: '确认重置', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  inviteBusy.value = invite.id
  try {
    await supplyApi.refreshInvite(invite.id)
    ElMessage.success('有效期与余量已重置，邀请码未更换')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '重置邀请码失败')
  } finally {
    inviteBusy.value = null
  }
}

async function revokeInvite(invite: SupplyInvite | null): Promise<void> {
  if (!invite || inviteBusy.value) return
  try {
    await ElMessageBox.confirm(
      `作废后 ${invite.code} 将无法再用于绑定，是否继续？`,
      '作废邀请码',
      { confirmButtonText: '确认作废', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  inviteBusy.value = invite.id
  try {
    await supplyApi.revokeInvite(invite.id)
    ElMessage.success('邀请码已作废；已绑定关系与历史审计保留')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '作废邀请码失败')
  } finally {
    inviteBusy.value = null
  }
}

const trendRows = computed(() => [
  { key: 'requests', label: '今日新增要货', value: metrics.value.today_requests, suffix: '单', trend: metrics.value.trends.requests, icon: 'Document' },
  { key: 'shortage', label: '今日新增缺口', value: metrics.value.today_shortage, suffix: '项', trend: metrics.value.trends.shortage, icon: 'Warning' },
  { key: 'fulfillment', label: '今日履约完成率', value: fulfillment.value, suffix: '%', trend: metrics.value.trends.fulfillment, icon: 'CircleCheck' },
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
    const dayRequests = requests.value.filter((item) => {
      if (!item.created_at) return false
      const created = new Date(item.created_at)
      if (Number.isNaN(created.getTime())) return false
      const localKey = `${created.getFullYear()}-${String(created.getMonth() + 1).padStart(2, '0')}-${String(created.getDate()).padStart(2, '0')}`
      return localKey === key
    })
    days.push({
      label,
      date: key,
      requests: dayRequests.length,
      received: dayRequests.filter((item) => item.status === 'received').length,
    })
  }
  const max = Math.max(1, ...days.map((item) => item.requests))
  return days.map((item) => ({
    ...item,
    height: item.requests ? Math.max(8, (item.requests / max) * 100) : 0,
    receivedHeight: item.received ? Math.max(8, (item.received / max) * 100) : 0,
    zero: item.requests === 0,
  }))
})

const weekTotals = computed(() =>
  weekTrend.value.reduce(
    (total, day) => ({
      requests: total.requests + day.requests,
      received: total.received + day.received,
    }),
    { requests: 0, received: 0 },
  ),
)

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

function openRequest(item: SupplyRequest): void {
  emit('open-request', item.id)
}
</script>

<template>
  <section id="supply-command-overview" class="command-overview">
    <header class="command-hero">
      <div class="hero-copy">
        <span class="hero-kicker">COMMAND CENTER · 企业版</span>
        <h2>全局供应链协同指挥台</h2>
        <p>
          统一管理绑定、双邀请码、履约与审计；账号、角色、门店 ID、供货网络 ID 四重隔离。
        </p>
        <div class="hero-meta">
          <span><i class="hero-dot" /> {{ businessDate }} · {{ weather }}</span>
          <span>{{ globalStoreCount }} 家全局门店 · 当前网络已绑 {{ networkStoreCount }} 家</span>
          <span>{{ networks.length }} 个供货网络</span>
          <span>已签收 {{ metrics.received }}/{{ metrics.requests }} 单 = {{ fulfillment }}%</span>
        </div>
      </div>
      <div class="hero-actions">
        <button type="button" class="hero-btn primary" @click="emit('navigate', 'command-invites')">
          <el-icon><Ticket /></el-icon>双邀请码管理
          <em>{{ invites.filter((item) => item.is_valid).length }} 有效</em>
        </button>
        <button type="button" class="hero-btn" @click="emit('navigate', 'command-network')">
          <el-icon><Connection /></el-icon>供货网络绑定
          <em>{{ networkStoreCount }} 家已绑</em>
        </button>
        <button
          type="button"
          class="hero-btn approval-hero-btn"
          :class="{ 'has-pending': pendingBinding > 0 }"
          @click="emit('navigate', 'command-approvals')"
        >
          <el-icon><Checked /></el-icon>审批待办
          <em>{{ pendingBinding }} 条待处理</em>
        </button>
        <button type="button" class="hero-btn audit-hero-btn" @click="emit('navigate', 'audit')">
          <el-icon><Document /></el-icon>审计日志
          <em>累计 {{ auditTotal }} · 今日 {{ auditToday }}</em>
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
            <span class="trend-pill" :class="trendPillClass(row)">
              {{ trendPill(row) }}
            </span>
          </div>
          <strong class="trend-value">{{ row.value }}<small>{{ row.suffix }}</small></strong>
          <p :class="{ 'trend-explainer': row.key === 'shortage' }">
            {{ trendComparison(row) }}
            <template v-if="row.key === 'received' && metrics.today_received === 0">
              · 昨日签收 {{ metrics.yesterday_received }} 单
            </template>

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
              <p>待接单 {{ metrics.pending }} · 已接单 {{ metrics.accepted }} · 配货中 {{ metrics.allocating }} · 已发货 {{ metrics.shipped }}</p>
            </div>
          </div>
          <p class="fulfillment-formula">
            已签收 <b>{{ metrics.received }}</b> / 累计 <b>{{ metrics.requests }}</b> 单 =
            <strong>{{ fulfillment }}%</strong>
          </p>
          <p class="fulfillment-subset">
            加急未完成 {{ metrics.urgent_open }} 单为进行中 {{ metrics.open_requests }} 单的子集，不重复相加。
          </p>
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
            待接单 / 已接单 / 配货中 / 已发货均计入未完成；仅已签收计入履约率（已签收{{ metrics.received }} /
            累计{{ metrics.requests }}单 = {{ fulfillment }}%）。
          </p>
        </article>

        <article class="command-card store-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">STORE DEMAND</span>
              <h3>门店需求分布</h3>
            </div>
            <span class="soft-chip">全局 {{ globalStoreCount }} 家 · 当前网络 {{ networkStoreCount }} 家 · {{ storeTotals.count }} 单</span>
          </header>
          <div class="store-summary">
            <span><b>{{ storeTotals.count }}</b> 单需求</span>
            <span><b>{{ storeTotals.open }}</b> 单未完成</span>
            <span><b>{{ storeTotals.received }}</b> 单已签收</span>
          </div>
          <p class="store-units">单位分列：{{ storeTotals.units || '暂无要货' }}</p>
          <div v-if="storeTotals.unitRows.length" class="unit-summary-chips">
            <span v-for="row in storeTotals.unitRows" :key="row.unit">
              <b>{{ formatDemandNumber(row.quantity) }}{{ row.unit }}</b>
              <small v-if="row.unit !== 'kg' && row.standard">
                约 {{ formatDemandNumber(row.standard) }}kg · {{ row.count }} 单
              </small>
              <small v-else>{{ row.count }} 单</small>
            </span>
          </div>
          <p class="unit-merge-note">袋 / 箱按各自单位汇总，不跨单位折算；kg 为统一标准量。</p>
          <div class="store-demand-list">
            <div
              v-for="row in storeDemand"
              :key="row.id"
              class="store-demand-row"
              :class="{ 'is-empty-store': row.count === 0 }"
            >
              <div class="store-demand-head">
                <span>
                  <b>{{ row.name }}</b>
                  <small>{{ row.code }}</small>
                  <em v-if="row.independent" class="store-independent-tag">独立/暂无要货</em>
                </span>
                <span class="store-demand-num">{{ row.count ? `${row.count} 单` : '暂无要货' }}</span>
              </div>
              <template v-if="row.count">
                <span class="demand-bar"><i :style="{ width: `${Math.max(8, row.ratio * 100)}%` }" /></span>
                <div class="store-demand-meta">
                  <span class="store-unit-text">{{ row.units }}</span>
                  <span>
                    未完成 {{ row.open }} 单<template v-if="row.historicalOpen">（含历史跨日 {{ row.historicalOpen }} 单）</template>
                  </span>
                  <span v-if="row.urgent" class="urgent-text">{{ row.urgent }} 单加急</span>
                  <span v-else>无加急</span>
                </div>
              </template>
              <p v-else class="store-empty">未绑定当前华北优鲜网络或暂无要货需求</p>
            </div>
            <p v-if="!storeDemand.length" class="empty-line">暂无绑定门店</p>
          </div>
          <p class="store-total">
            {{ stores.length }} 家合计 <b>{{ storeTotals.count }}</b> 单 · 未完成 <b>{{ storeTotals.open }}</b> 单
            <template v-if="storeTotals.historicalOpen">（含历史跨日 {{ storeTotals.historicalOpen }} 单）</template> ·
            已签收 <b>{{ storeTotals.received }}</b> 单，与全局 {{ metrics.requests }} 单同口径；当前华北优鲜网络仅绑定 {{ networkStoreCount }} 家，独立门店单独列示。
          </p>
        </article>

        <article class="command-card alert-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">URGENT & SHORTAGE</span>
              <h3>加急 / 缺口预警</h3>
            </div>
            <span class="soft-chip danger">
              {{ urgentRequests.length }} 条待处理<template v-if="overdueOpenCount"> · 超期 {{ overdueOpenCount }}</template>
            </span>
          </header>
          <div class="alert-summary">
            <span class="alert-summary-urgent">加急 {{ metrics.urgent_open }}</span>
            <span class="alert-summary-shortage">缺口 {{ metrics.shortage_open }}</span>
            <span>替代建议已标注</span>
          </div>
          <p class="alert-explain">
            今日新增缺口 {{ metrics.today_shortage }} 项（当前待处理预警 {{ pendingWarnings }} 条，含跨日未处理；
            加急 {{ metrics.urgent_open }} 单与缺口预警可能重叠，不重复相加<template v-if="overdueOpenCount">；其中已超期 {{ overdueOpenCount }} 条</template>）。
          </p>
          <div class="alert-list">
            <article
              v-for="item in urgentRequests"
              :key="item.id"
              class="alert-row"
              :class="{
                'is-urgent': item.urgency === 'urgent',
                'is-shortage': item.stock_status === 'shortage' || !!item.substitute_name,
                'is-overdue': isOverdue(item),
              }"
            >
              <div class="alert-main">
                <span class="alert-tags">
                  <span v-if="item.urgency === 'urgent'" class="tag coral">加急</span>
                  <span v-if="item.stock_status === 'shortage' || item.substitute_name" class="tag amber">缺口</span>
                  <span v-if="item.substitute_name" class="tag mint">替代建议</span>
                  <span v-if="isOverdue(item)" class="tag expired">{{ overdueInfo(item).label }}</span>
                  <span class="tag plain">{{ item.status_label }}</span>
                </span>
                <span class="alert-name">{{ item.store_name }} · {{ item.ingredient_name }}</span>
                <span class="alert-meta">
                  需求
                  {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
                  · 期望 {{ formatDate(item.expected_at) }}
                </span>
                <span v-if="item.substitute_name" class="alert-substitute">
                  替代建议：<b>{{ item.substitute_name }}
                    {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
                  </b>
                </span>
              </div>
              <div class="alert-actions">
                <button type="button" class="alert-action read-only" @click="openRequest(item)">查看需求</button>
                <button
                  v-if="isOverdue(item)"
                  type="button"
                  class="alert-action"
                  @click="promptRenegotiate(item)"
                >
                  重新约定时间
                </button>
                <button
                  v-if="isOverdue(item)"
                  type="button"
                  class="alert-action"
                  @click="promptUrgent(item)"
                >
                  转加急
                </button>
                <button type="button" class="alert-action primary" @click="openHandleRequest(item)">去处理</button>
              </div>
            </article>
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
            <span class="soft-chip">按本地自然日口径</span>
          </header>
          <div class="week-chart">
            <div
              v-for="day in weekTrend"
              :key="day.date"
              class="week-col"
              :class="{ 'is-zero-day': day.zero }"
            >
              <span
                class="week-bars"
                :aria-label="`${day.label}：需求提交 ${day.requests} 单，已完成签收 ${day.received} 单`"
              >
                <i
                  class="week-bar requests"
                  :class="{ 'is-zero': day.requests === 0 }"
                  :style="{ height: `${day.height}%` }"
                  :title="`${day.label} 需求提交：${day.requests} 单`"
                />
                <i
                  class="week-bar received"
                  :class="{ 'is-zero': day.received === 0 }"
                  :style="{ height: `${day.receivedHeight}%` }"
                  :title="`${day.label} 已完成签收：${day.received} 单`"
                />
              </span>
              <span class="week-values">
                <b :class="{ zero: day.requests === 0 }">{{ day.requests }}</b>
                <i :class="{ zero: day.received === 0 }">{{ day.received }}</i>
              </span>
              <small>{{ day.label }}</small>
            </div>
          </div>
          <div class="chart-legend">
            <span><i class="dot-green" />需求提交</span>
            <span><i class="dot-mint" />已完成签收</span>
            <span class="chart-note">7 日提交 {{ weekTotals.requests }} 单 · 签收 {{ weekTotals.received }} 单</span>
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
            <article class="invite-type store">
              <div class="invite-type-head">
                <span class="invite-icon">ST</span>
                <span class="invite-title"><b>门店邀请码</b><small>有效 {{ inviteSummary.store }} · 作废 {{ inviteSummary.storeRevoked }} · 共 {{ inviteSummary.storeTotal }}</small></span>
                <strong>{{ inviteSummary.store }}<small>个有效</small></strong>
              </div>
              <template v-if="activeStoreInvite">
                <div class="invite-code-row">
                  <code>{{ activeStoreInvite.code }}</code>
                  <span class="invite-status">{{ activeStoreInvite.status_label }}</span>
                </div>
                <div class="invite-facts">
                  <span><em>有效期</em>{{ activeStoreInvite.remaining_time_label }}</span>
                  <span><em>使用方式</em>{{ inviteUsage(activeStoreInvite) }} · {{ activeStoreInvite.usage_label }}</span>
                  <span><em>已绑定</em>{{ inviteBound(activeStoreInvite) }}</span>
                  <span><em>绑定目标</em>{{ inviteTarget(activeStoreInvite) }}</span>
                </div>
              </template>
              <p v-else class="invite-empty">
                暂无有效门店邀请码<span v-if="inviteSummary.storeRevoked">（已作废 {{ inviteSummary.storeRevoked }} 个）</span>
              </p>
              <div class="invite-actions">
                <button type="button" :disabled="!activeStoreInvite" @click="copyInvite(activeStoreInvite)">复制</button>
                <button type="button" @click="openInviteManager">管理/查看</button>
                <button
                  type="button"
                  :disabled="!activeStoreInvite || inviteBusy !== null"
                  @click="refreshInvite(activeStoreInvite)"
                >
                  重置有效期/余量
                </button>
                <button
                  type="button"
                  class="danger"
                  :disabled="!activeStoreInvite || inviteBusy !== null"
                  @click="revokeInvite(activeStoreInvite)"
                >
                  作废
                </button>
              </div>
            </article>
            <article class="invite-type supplier">
              <div class="invite-type-head">
                <span class="invite-icon">SUP</span>
                <span class="invite-title"><b>供货商邀请码</b><small>有效 {{ inviteSummary.supplier }} · 作废 {{ inviteSummary.supplierRevoked }} · 共 {{ inviteSummary.supplierTotal }}</small></span>
                <strong>{{ inviteSummary.supplier }}<small>个有效</small></strong>
              </div>
              <template v-if="activeSupplierInvite">
                <div class="invite-code-row">
                  <code>{{ activeSupplierInvite.code }}</code>
                  <span class="invite-status">{{ activeSupplierInvite.status_label }}</span>
                </div>
                <div class="invite-facts">
                  <span><em>有效期</em>{{ activeSupplierInvite.remaining_time_label }}</span>
                  <span><em>使用方式</em>{{ inviteUsage(activeSupplierInvite) }} · {{ activeSupplierInvite.usage_label }}</span>
                  <span><em>已绑定</em>{{ inviteBound(activeSupplierInvite) }}</span>
                  <span><em>绑定目标</em>{{ inviteTarget(activeSupplierInvite) }}</span>
                </div>
              </template>
              <p v-else class="invite-empty">暂无有效供货商邀请码</p>
              <div class="invite-actions">
                <button type="button" :disabled="!activeSupplierInvite" @click="copyInvite(activeSupplierInvite)">复制</button>
                <button type="button" @click="openInviteManager">管理/查看</button>
                <button
                  type="button"
                  :disabled="!activeSupplierInvite || inviteBusy !== null"
                  @click="refreshInvite(activeSupplierInvite)"
                >
                  重置有效期/余量
                </button>
                <button
                  type="button"
                  class="danger"
                  :disabled="!activeSupplierInvite || inviteBusy !== null"
                  @click="revokeInvite(activeSupplierInvite)"
                >
                  作废
                </button>
              </div>
            </article>
          </div>
          <p class="invite-note">
            错误类型会被后端直接拒绝；重置只恢复有效期与余量、不更换邀请码；作废后旧码立即失效，已绑定门店/网络均保留。
          </p>
          <div class="audit-strip">
            <span><el-icon><Document /></el-icon>审计累计 {{ auditTotal }} 条 · 今日 {{ auditToday }} 条（今日登录 {{ dashboard?.audit_summary?.logins_today ?? 0 }} 条）</span>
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

.hero-btn.approval-hero-btn {
  border-color: rgba(240, 190, 110, 0.34);
  background: rgba(255, 244, 221, 0.1);
}

.hero-btn.approval-hero-btn.has-pending {
  border-color: rgba(255, 211, 142, 0.62);
  color: #fff5df;
  background: linear-gradient(135deg, rgba(214, 157, 70, 0.3), rgba(176, 119, 40, 0.2));
  box-shadow: 0 8px 20px rgba(34, 20, 8, 0.16);
}

.hero-btn.approval-hero-btn em {
  background: rgba(255, 238, 203, 0.18);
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

/* 首屏优先露出门店分布与加急/缺口预警，履约与状态分布在下一行。 */
.store-card {
  order: 1;
}

.alert-card {
  order: 2;
}

.fulfillment-card {
  order: 3;
}

.status-card {
  order: 4;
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
  font-size: 9.5px;
  font-weight: 650;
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
  color: #6f8679;
  font-size: 10px;
  line-height: 1.55;
}

.fulfillment-formula {
  margin: 12px 0 0;
  padding: 9px 11px;
  border: 1px solid #dcefe5;
  border-radius: 10px;
  background: #f5fcf8;
  color: #365d4a;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.55;
}

.fulfillment-formula b,
.fulfillment-formula strong {
  color: #176b50;
  font-size: 12.5px;
  font-weight: 800;
}

.fulfillment-subset {
  margin: 6px 0 0;
  color: #70877a;
  font-size: 10px;
  line-height: 1.55;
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
  font-size: 10.5px;
  font-weight: 650;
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
  color: #6c8376;
  font-size: 10px;
  line-height: 1.6;
}

.store-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 7px;
}

.store-summary span {
  padding: 3px 8px;
  border-radius: 999px;
  color: #5a7567;
  background: #f1f8f4;
  font-size: 9.5px;
  font-weight: 600;
}

.store-summary b {
  color: #1b664d;
  font-size: 12px;
  font-weight: 800;
}

.store-units {
  margin: 0 0 8px;
  color: #6f8678;
  font-size: 10px;
  line-height: 1.5;
}

.unit-summary-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 0 0 10px;
}

.unit-summary-chips span {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  padding: 3px 7px;
  border: 1px solid #e3efe8;
  border-radius: 7px;
  color: #4f6d5d;
  background: #f7fcf9;
  font-size: 8.5px;
}

.unit-summary-chips b {
  color: #175f47;
  font-size: 10px;
}

.unit-summary-chips small {
  color: #82988b;
  font-size: 8px;
}

.unit-merge-note {
  margin: -3px 0 10px;
  color: #8aa094;
  font-size: 8px;
  line-height: 1.5;
}

.store-demand-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.store-demand-row {
  padding-bottom: 9px;
  border-bottom: 1px dashed #e7f0ea;
}

.store-demand-row:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.store-demand-row.is-empty-store {
  opacity: 0.86;
}

.store-demand-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.store-demand-head b {
  color: #234a38;
  font-size: 12px;
}

.store-demand-head small {
  margin-left: 6px;
  color: #849d90;
  font-size: 9.5px;
}

.store-demand-num {
  color: #2f624d;
  font-size: 11px;
  font-weight: 750;
  white-space: nowrap;
}

.is-empty-store .store-demand-num {
  color: #9aac9f;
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
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  color: #718b7d;
  font-size: 9.5px;
}

.store-unit-text {
  color: #345e4a;
  font-weight: 650;
}

.store-empty {
  margin: 5px 0 0;
  color: #91a598;
  font-size: 9.5px;
}

.store-total {
  margin: 10px 0 0;
  padding-top: 8px;
  border-top: 1px dashed #e3eee7;
  color: #6d8578;
  font-size: 10px;
  line-height: 1.55;
}

.store-total b {
  color: #1d694f;
  font-weight: 800;
}

.urgent-text {
  color: #c55637;
  font-weight: 700;
}

.alert-summary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin: -3px 0 9px;
  color: #7b8f83;
  font-size: 9.5px;
}

.alert-summary span {
  padding: 2px 7px;
  border-radius: 999px;
  background: #f4f8f5;
}

.alert-summary-urgent {
  color: #b84b32 !important;
  background: #fff0ea !important;
  font-weight: 700;
}

.alert-summary-shortage {
  color: #956111 !important;
  background: #fff5dd !important;
  font-weight: 700;
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.alert-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 9px 10px;
  border: 1px solid #efdfd5;
  border-left: 3px solid #edb28f;
  border-radius: 10px;
  background: #fffaf7;
  text-align: left;
}

.alert-row.is-urgent {
  border-left-color: #d95f43;
  background: #fff7f4;
}

.alert-row.is-shortage {
  border-left-color: #d7a13e;
  background: #fffaf0;
}

.alert-row.is-urgent.is-shortage {
  border-left-color: #d95f43;
}

.alert-row.is-overdue {
  border-color: #efc4ba;
  border-left-color: #c9442f;
  background: #fff6f2;
  box-shadow: inset 0 0 0 1px rgba(201, 68, 47, 0.05);
}

.alert-main {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 3px;
}

.alert-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.tag {
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 8.5px;
  font-weight: 700;
}

.tag.coral { color: #b84931; background: #ffe4dc; }
.tag.amber { color: #9a6616; background: #fff0ce; }
.tag.mint { color: #1f7b59; background: #e2f6ec; }
.tag.plain { color: #6c8074; background: #edf3ef; }

.alert-name {
  color: #3a5546;
  font-size: 10.5px;
  font-weight: 700;
}

.alert-meta {
  color: #80968a;
  font-size: 9.5px;
}

.alert-substitute {
  color: #6d8578;
  font-size: 9.5px;
}

.alert-substitute b {
  color: #1b7556;
  font-weight: 750;
}

.alert-actions {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  gap: 4px;
}

.alert-action {
  padding: 3px 7px;
  border: 1px solid #d9e8df;
  border-radius: 7px;
  color: #2c6a51;
  background: #fff;
  font-size: 8.5px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.alert-action:hover {
  border-color: #a9d6bf;
  background: #f3fbf7;
}

.alert-action.primary {
  border-color: #b7ddca;
  color: #fff;
  background: #1b7658;
}

.alert-action.primary:hover {
  background: #155f47;
}

.lower-grid {
  display: grid;
  grid-template-columns: 1.1fr 1fr;
  gap: 14px;
}

.week-chart {
  display: flex;
  height: 128px;
  align-items: flex-end;
  gap: 10px;
  padding: 4px 4px 0;
}

.week-col {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.week-bars {
  position: relative;
  display: flex;
  width: 100%;
  height: 88px;
  align-items: flex-end;
  justify-content: center;
  gap: 3px;
}

.week-col.is-zero-day .week-bars::before {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: 58%;
  max-width: 30px;
  border: 1px dashed #dce9e2;
  border-radius: 5px;
  background: #f6faf8;
  content: '';
  transform: translateX(-50%);
}

.week-bar {
  position: relative;
  z-index: 1;
  width: 9px;
  min-height: 0;
  border-radius: 4px 4px 2px 2px;
  transition: height 0.25s ease;
}

.week-bar.requests {
  background: linear-gradient(180deg, #78d4ac, #278c68);
}

.week-bar.received {
  background: linear-gradient(180deg, #a9deca, #64b89d);
}

.week-bar.is-zero {
  height: 4px !important;
  min-height: 4px;
  border: 1px solid #dce9e2;
  background: #eaf3ee;
}

.week-values {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 9px;
  line-height: 1;
}

.week-values b {
  color: #176d52;
  font-weight: 800;
}

.week-values i {
  color: #4e927b;
  font-style: normal;
  font-weight: 700;
}

.week-values .zero {
  color: #a6b6ab;
  font-weight: 600;
}

.week-col small {
  color: #71897c;
  font-size: 9px;
}

.chart-legend {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 14px;
  margin-top: 8px;
  color: #60796c;
  font-size: 10px;
}

.chart-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.dot-green,
.dot-mint {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.dot-green { background: #278c68; }
.dot-mint { background: #64b89d; }

.chart-note {
  margin-left: auto;
  color: #71897c;
  font-weight: 600;
}

.invite-two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
}

.invite-type {
  display: flex;
  min-width: 0;
  flex-direction: column;
  padding: 11px;
  border: 1px solid #dcebe1;
  border-radius: 12px;
  background: linear-gradient(145deg, #fbfefc, #f4fbf7);
  text-align: left;
}

.invite-type.supplier {
  border-color: #dbe9f2;
  background: linear-gradient(145deg, #fbfdff, #f1f8fc);
}

.invite-type-head {
  display: grid;
  grid-template-columns: 32px 1fr auto;
  align-items: center;
  gap: 7px;
}

.invite-icon {
  display: inline-grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border-radius: 10px;
  color: #1b674c;
  background: #e1f5ea;
  font-size: 10px;
  font-weight: 800;
}

.invite-type.supplier .invite-icon {
  color: #1d5b7c;
  background: #e3f2fa;
}

.invite-title {
  min-width: 0;
}

.invite-title b {
  display: block;
  color: #29503d;
  font-size: 10.5px;
}

.invite-title small {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: #849b8e;
  font-size: 8.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.invite-type-head > strong {
  color: #1b644c;
  font-size: 17px;
  line-height: 1;
}

.invite-type-head > strong small {
  display: block;
  margin-top: 2px;
  color: #89a093;
  font-size: 7.5px;
  font-weight: 500;
  text-align: right;
}

.invite-code-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: 10px;
  padding: 7px 8px;
  border: 1px dashed #cfe4d8;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.8);
}

.invite-code-row code {
  color: #165b43;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.06em;
}

.invite-status {
  padding: 1px 6px;
  border-radius: 999px;
  color: #1a7355;
  background: #e5f7ee;
  font-size: 7.5px;
  font-weight: 700;
}

.invite-facts {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 7px;
  color: #5e796b;
  font-size: 9px;
  line-height: 1.35;
}

.invite-facts em {
  display: inline-block;
  width: 42px;
  margin-right: 3px;
  color: #8ca195;
  font-style: normal;
}

.invite-empty {
  margin: 10px 0 0;
  color: #90a498;
  font-size: 9px;
}

.invite-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px dashed #e1ece6;
}

.invite-actions button {
  flex: 1;
  min-width: 38px;
  padding: 4px 5px;
  border: 1px solid #d8e9df;
  border-radius: 6px;
  color: #2b624d;
  background: #fff;
  font-size: 8.5px;
  font-weight: 700;
  cursor: pointer;
}

.invite-actions button:hover:not(:disabled) {
  border-color: #a7d6be;
  background: #f2fbf7;
}

.invite-actions button.danger {
  border-color: #f0d4c8;
  color: #b34e36;
  background: #fff8f5;
}

.invite-actions button.danger:hover:not(:disabled) {
  border-color: #e4b5a3;
  background: #fff1ea;
}

.invite-actions button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.invite-note {
  margin: 9px 0;
  color: #768d80;
  font-size: 9.5px;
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

/* 压缩绿色指挥横幅约 35%，首屏尽快露出 KPI 与门店/预警。 */
.command-hero {
  align-items: center;
  gap: 16px;
  padding: 15px 20px;
  border-radius: 16px;
  box-shadow: 0 10px 22px rgba(16, 74, 54, 0.18);
}

.hero-kicker {
  margin-bottom: 4px;
  font-size: 9px;
  letter-spacing: 0.13em;
}

.hero-copy h2 {
  margin-bottom: 3px;
  font-size: clamp(22px, 1.8vw, 27px);
}

.hero-copy p {
  max-width: 690px;
  font-size: 11px;
  line-height: 1.5;
}

.hero-meta {
  gap: 4px 13px;
  margin-top: 7px;
  font-size: 9.5px;
}

.hero-actions {
  flex: 0 0 auto;
  flex-direction: row;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  min-width: 0;
}

.hero-btn {
  gap: 5px;
  padding: 7px 9px;
  border-radius: 8px;
  font-size: 10px;
}

.hero-btn em {
  padding: 1px 5px;
  font-size: 8.5px;
  white-space: nowrap;
}

.audit-hero-btn em {
  max-width: 150px;
}

.trend-explainer {
  color: #7f7256 !important;
  line-height: 1.55;
}

.store-independent-tag {
  display: inline-block;
  margin-left: 5px;
  padding: 1px 5px;
  border-radius: 999px;
  color: #7a6a4d;
  background: #f5efe2;
  font-size: 8px;
  font-style: normal;
  font-weight: 650;
  vertical-align: 1px;
}

.tag.expired {
  color: #a92d1f;
  background: #ffe1dc;
  border: 1px solid #f2b6ab;
  font-weight: 750;
}

.alert-explain {
  margin: 5px 0 7px;
  color: #8a7550;
  font-size: 9px;
  line-height: 1.55;
}

.alert-action.read-only {
  color: #64796d;
  background: #f6faf7;
}

.status-dot.cyan { background: #2aa9b8; }
.status-dot.purple { background: #8b72d9; }
.bar-fill.cyan { background: linear-gradient(90deg, #9adce2, #2aa9b8); }
.bar-fill.purple { background: linear-gradient(90deg, #c7b9ef, #8b72d9); }

@media (max-width: 1300px) {
  .command-hero {
    align-items: flex-start;
    flex-direction: column;
  }

  .hero-actions {
    justify-content: flex-start;
  }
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





