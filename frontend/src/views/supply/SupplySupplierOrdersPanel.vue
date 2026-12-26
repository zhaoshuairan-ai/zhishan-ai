<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyRequest } from '@/api/types'
import { supplyUnitProfile, type SupplyIngredientCategory } from '@/data/supplyIngredients'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import { supplyQuantityLabel } from '@/utils/supply'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const portal = useSupplyPortalStore()
const selected = ref<number[]>([])
const accepting = ref(false)
const batchAccepting = ref(false)
const tab = ref<'pending' | 'accepted'>('pending')
const urgencyFilter = ref<'all' | 'urgent' | 'normal'>('all')
const URGENCY_TABS: Array<{ key: 'all' | 'urgent' | 'normal'; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'urgent', label: '加急' },
  { key: 'normal', label: '普通' },
]

const scope = computed(() => {
  const id = props.dashboard?.scope?.supplier_id || props.dashboard?.collaboration?.supplier?.id
  return id ? { role: 'supplier' as const, supplier_id: id } : { role: 'supplier' as const }
})

const inventory = computed(() => props.dashboard?.inventory || [])
const aiGroups = computed(() => props.dashboard?.ai?.groups || [])

const requests = computed(() =>
  [...(props.dashboard?.requests || [])]
    .filter((item) => item.status === tab.value)
    .filter((item) => urgencyFilter.value === 'all' || item.urgency === urgencyFilter.value)
    .sort((a, b) => {
      const urgent = Number(b.urgency === 'urgent') - Number(a.urgency === 'urgent')
      if (urgent) return urgent
      const shortage = Number(Boolean(b.substitute_name || b.stock_status === 'shortage')) -
        Number(Boolean(a.substitute_name || a.stock_status === 'shortage'))
      if (shortage) return shortage
      return (a.expected_at || '').localeCompare(b.expected_at || '')
    }),
)

const pendingCount = computed(
  () => (props.dashboard?.requests || []).filter((item) => item.status === 'pending').length,
)
const acceptedCount = computed(
  () => (props.dashboard?.requests || []).filter((item) => item.status === 'accepted').length,
)
const urgentCount = computed(
  () =>
    (props.dashboard?.requests || []).filter(
      (item) => item.status === 'pending' && item.urgency === 'urgent',
    ).length,
)
const shortageGroupCount = computed(
  () => (props.dashboard?.ai?.groups || []).filter((group) => group.gap > 0).length,
)
const selectableIds = computed(() =>
  requests.value.filter((item) => item.status === 'pending').map((item) => item.id),
)
const allSelected = computed(
  () => selectableIds.value.length > 0 && selectableIds.value.every((id) => selected.value.includes(id)),
)

function toggleAll(): void {
  selected.value = allSelected.value ? [] : [...selectableIds.value]
}

function toggle(id: number): void {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((value) => value !== id)
    : [...selected.value, id]
}

/** 库存统一折算到 kg，避免“2条”和 kg 库存直接相减。 */
function stockKgOf(name: string, category: string): number {
  const profile = supplyUnitProfile(name, category as SupplyIngredientCategory)
  return Number(
    inventory.value
      .filter((row) => row.ingredient_name === name)
      .reduce(
        (sum, row) =>
          sum + row.available_quantity * (profile.unit_factors[row.unit] ?? (row.unit === 'kg' ? 1 : 0)),
        0,
      )
      .toFixed(3),
  )
}

// 可供量必须按“原品”统计；替代品库存单独展示，不能拿替代库存把原品缺口抹成 0。
function stockFor(item: SupplyRequest): number {
  return stockKgOf(item.ingredient_name, item.category)
}

function substituteStockFor(item: SupplyRequest): number {
  const substitute = substituteFor(item)
  if (!substitute) return 0
  return stockKgOf(substitute.name, item.category)
}

function aiGroup(item: SupplyRequest) {
  return aiGroups.value.find((group) => group.ingredient_name === item.ingredient_name)
}

function substituteFor(item: SupplyRequest) {
  return aiGroup(item)?.substitute || null
}

function gapFor(item: SupplyRequest): number {
  const required = item.standard_quantity || item.quantity
  return Number(Math.max(0, required - stockFor(item)).toFixed(3))
}

function substituteFillFor(item: SupplyRequest): number {
  return Number(Math.min(gapFor(item), substituteStockFor(item)).toFixed(1))
}

function formatQty(value: number | null | undefined, unit: string): string {
  if (value === null || value === undefined) return '—'
  return `${Number(value.toFixed(1))}${unit}`
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

async function accept(item: SupplyRequest): Promise<void> {
  accepting.value = true
  try {
    await supplyApi.accept(item.id, scope.value)
    ElMessage.success(`已接单「${item.store_name} · ${item.ingredient_name}」`)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '接单失败')
  } finally {
    accepting.value = false
  }
}

async function batchAccept(): Promise<void> {
  if (!selected.value.length) {
    ElMessage.warning('请先选择待接单需求')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认接单 ${selected.value.length} 条需求？接单后进入备货队列，可在「备货/发货」继续配货。`,
      '批量确认接单',
      { confirmButtonText: '确认接单', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  batchAccepting.value = true
  try {
    const result = await supplyApi.batchAccept({ request_ids: selected.value }, scope.value)
    if (result.failed.length) {
      ElMessage.warning(`已接单 ${result.count} 条，${result.failed.length} 条需人工处理`)
    } else {
      ElMessage.success(`已接单 ${result.count} 条，进入备货队列`)
    }
    selected.value = []
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '批量接单失败')
  } finally {
    batchAccepting.value = false
  }
}

function setUrgency(value: 'all' | 'urgent' | 'normal'): void {
  urgencyFilter.value = value
}

function openSubstitute(item: SupplyRequest): void {
  const substitute = substituteFor(item)
  const gap = gapFor(item)
  if (gap <= 0) {
    ElMessage.info('可供库存覆盖，无需追加替代；接单后按原品配货即可。')
    return
  }
  if (!substitute) {
    ElMessage.info(`当前缺口 ${formatQty(gap, 'kg')}，暂无同分类替代库存，建议跨仓调拨。`)
    return
  }
  const fill = substituteFillFor(item)
  const remaining = Number((gap - fill).toFixed(1))
  ElMessage.info(
    remaining > 0
      ? `当前缺口 ${formatQty(gap, 'kg')}，AI 建议优先用「${substitute.name}」补 ${formatQty(fill, 'kg')}，剩余 ${formatQty(remaining, 'kg')} 跨仓调拨。`
      : `当前缺口 ${formatQty(gap, 'kg')}，AI 建议优先用「${substitute.name}」替代补足 ${formatQty(fill, 'kg')}。`,
  )
}
</script>

<template>
  <section id="supply-supplier-orders" class="orders-panel">
    <header class="panel-head">
      <div>
        <span class="kicker">PENDING ORDERS · 仅绑定网络</span>
        <h2>待接单需求</h2>
        <p>加急、缺口与替代需求置顶；接单后进入备货队列，门店端同步“已接单”。</p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">供货商口径 · {{ portal.scope?.supplier_name || dashboard?.scope?.supplier_name || '绑定网络' }}</span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button type="primary" :loading="batchAccepting" :disabled="!selected.length" @click="batchAccept">
          批量接单
          <span v-if="selected.length" class="count">{{ selected.length }}</span>
        </el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card amber">
        <span>待接单</span><strong>{{ pendingCount }}</strong><small>含加急 {{ urgentCount }} 单</small>
      </article>
      <article class="summary-card teal">
        <span>已接单待备货</span><strong>{{ acceptedCount }}</strong><small>进入备货队列</small>
      </article>
      <article class="summary-card coral">
        <span>缺口 / 替代组</span><strong>{{ shortageGroupCount }}</strong>
        <small>当前 {{ dashboard?.metrics?.shortage_open ?? 0 }} 单待处理</small>
      </article>
      <article class="summary-card green">
        <span>绑定门店</span><strong>{{ dashboard?.stores?.length ?? 0 }}</strong><small>仅本网络可见</small>
      </article>
      <article class="summary-card blue">
        <span>网络累计</span><strong>{{ dashboard?.metrics?.requests ?? 0 }}</strong>
        <small>进行中 {{ dashboard?.metrics?.open_requests ?? 0 }} / 已签收 {{ dashboard?.metrics?.received ?? 0 }}</small>
      </article>
    </div>

    <div class="filter-bar">
      <div class="tabs">
        <button type="button" :class="{ active: tab === 'pending' }" @click="tab = 'pending'">
          待接单 <b>{{ pendingCount }}</b>
        </button>
        <button type="button" :class="{ active: tab === 'accepted' }" @click="tab = 'accepted'">
          已接单待备货 <b>{{ acceptedCount }}</b>
        </button>
      </div>
      <div class="urgency">
        <span>紧急程度</span>
        <button
          v-for="item in URGENCY_TABS"
          :key="item.key"
          type="button"
          class="pill"
          :class="{ active: urgencyFilter === item.key }"
          @click="setUrgency(item.key)"
        >
          {{ item.label }}
        </button>
      </div>
    </div>

    <div v-if="props.loading && !props.dashboard" class="skeleton"><el-skeleton :rows="6" animated /></div>

    <div v-else class="table-card">
      <div class="table-head">
        <label class="check">
          <input type="checkbox" :checked="allSelected" :disabled="!selectableIds.length" @change="toggleAll" />
          全选
        </label>
        <span>{{ requests.length }} 条需求 · 加急优先置顶</span>
      </div>
      <div class="order-list">
        <article
          v-for="item in requests"
          :key="item.id"
          class="order-row"
          :class="{ urgent: item.urgency === 'urgent', shortage: item.substitute_name || item.stock_status === 'shortage' }"
        >
          <label v-if="item.status === 'pending'" class="check">
            <input type="checkbox" :checked="selected.includes(item.id)" @change="toggle(item.id)" />
          </label>
          <span v-else class="check-placeholder">—</span>
          <div class="order-main">
            <div class="order-title">
              <span v-if="item.urgency === 'urgent'" class="tag coral">加急</span>
              <span v-if="item.substitute_name || item.stock_status === 'shortage'" class="tag amber">缺口</span>
              <strong>{{ item.store_name }} · {{ item.ingredient_name }}</strong>
              <span class="request-no">{{ item.request_no }}</span>
            </div>
            <div class="order-meta">
              <span>
                要货
                {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
              </span>
              <span>期望到店 {{ formatTime(item.expected_at) }}</span>
              <span>可供 {{ formatQty(stockFor(item), 'kg') }}（标准量）</span>
              <span :class="{ danger: gapFor(item) > 0 }">缺口 {{ formatQty(gapFor(item), 'kg') }}</span>
            </div>
            <p v-if="item.note" class="order-note">{{ item.note }}</p>
          </div>
          <div class="substitute-box" :class="{ active: item.substitute_name || substituteFor(item) }">
            <span class="subs-label"><el-icon><MagicStick /></el-icon>AI 替代建议</span>
            <template v-if="item.substitute_name || substituteFor(item)">
              <b>{{ item.substitute_name || substituteFor(item)?.name }}</b>
              <small v-if="gapFor(item) > 0 && substituteFillFor(item) > 0">
                当前缺口 {{ formatQty(gapFor(item), 'kg') }}，AI 建议优先用「{{
                  item.substitute_name || substituteFor(item)?.name
                }}」替代补足 {{ formatQty(substituteFillFor(item), 'kg') }}
              </small>
              <small v-else-if="gapFor(item) > 0">当前缺口 {{ formatQty(gapFor(item), 'kg') }}，替代库存不足，建议跨仓调拨</small>
              <small v-else>可供库存覆盖，无需追加替代</small>
              <button type="button" class="subs-link" @click="openSubstitute(item)">查看可用库存</button>
            </template>
            <template v-else>
              <b>{{ gapFor(item) > 0 ? '暂无替代库存' : '库存可覆盖' }}</b>
              <small v-if="gapFor(item) > 0">当前缺口 {{ formatQty(gapFor(item), 'kg') }}，建议跨仓调拨</small>
              <small v-else>可供库存覆盖，无需追加</small>
            </template>
          </div>
          <div class="order-actions">
            <button
              v-if="item.status === 'pending'"
              type="button"
              class="accept-btn"
              :disabled="accepting"
              @click="accept(item)"
            >
              确认接单
            </button>
            <span v-else class="accepted-chip">已接单 · 待备货</span>
            <span class="status-label">{{ item.status_label }}</span>
          </div>
        </article>
        <p v-if="!requests.length" class="empty-line">当前没有{{ tab === 'pending' ? '待接单' : '已接单' }}需求。</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.orders-panel { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 4px 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { margin: 0; color: #7e9387; font-size: 11px; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.count { margin-left: 5px; padding: 0 5px; border-radius: 999px; background: rgba(255, 255, 255, 0.28); font-size: 9px; }
.summary-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 9px; }
.summary-card { padding: 12px 14px; border: 1px solid #e1ece5; border-radius: 13px; background: #fff; }
.summary-card span { color: #718b7c; font-size: 9px; }
.summary-card strong { display: block; margin: 5px 0 1px; color: #173f2f; font-size: 24px; font-weight: 760; }
.summary-card small { color: #9bada2; font-size: 8px; }
.summary-card.amber { border-color: #f0e2c4; background: #fffcf5; }
.summary-card.teal { border-color: #cfe9dc; background: #f6fdf9; }
.summary-card.coral { border-color: #f3d1c8; background: #fff9f7; }
.summary-card.green { border-color: #d7eadf; background: #f7fcf9; }
.summary-card.blue { border-color: #d4e4f2; background: #f7fbff; }
.filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 9px 11px; border: 1px solid #e1ece5; border-radius: 11px; background: #fff; }
.tabs { display: flex; gap: 4px; }
.tabs button { padding: 6px 11px; border: 0; border-radius: 7px; color: #5e7b6b; background: transparent; font-size: 10px; font-weight: 650; cursor: pointer; }
.tabs button.active { color: #fff; background: #1b6f53; }
.tabs b { margin-left: 3px; opacity: 0.8; }
.urgency { display: flex; align-items: center; gap: 5px; color: #8ca094; font-size: 9px; }
.pill { padding: 4px 9px; border: 1px solid #dfeae4; border-radius: 999px; color: #607b6c; background: #fff; font-size: 9px; cursor: pointer; }
.pill.active { border-color: #1b6f53; color: #1b6f53; background: #eef9f3; }
.table-card { border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; overflow: hidden; }
.table-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 9px 13px; border-bottom: 1px solid #edf3ef; color: #8da095; background: #fafdfb; font-size: 9px; }
.check { display: inline-flex; align-items: center; gap: 5px; color: #6f8779; font-size: 9px; cursor: pointer; }
.check input { accent-color: #1b6f53; }
.check-placeholder { width: 13px; color: #bdcbc1; font-size: 9px; text-align: center; }
.order-list { display: flex; flex-direction: column; }
.order-row { display: grid; grid-template-columns: 18px minmax(0, 1.35fr) minmax(0, 1fr) 108px; align-items: center; gap: 11px; padding: 11px 13px; border-bottom: 1px solid #f0f5f2; }
.order-row:last-child { border-bottom: 0; }
.order-row.urgent { background: linear-gradient(90deg, #fff8f4, #fff 42%); }
.order-row.shortage { box-shadow: inset 3px 0 0 #e5b15a; }
.order-main { min-width: 0; }
.order-title { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.order-title strong { color: #244b39; font-size: 11px; }
.request-no { color: #9bada2; font-size: 8px; }
.tag { padding: 1px 6px; border-radius: 999px; font-size: 8px; font-weight: 700; }
.tag.coral { color: #b84931; background: #ffe4dc; }
.tag.amber { color: #9a6616; background: #fff0ce; }
.order-meta { display: flex; flex-wrap: wrap; gap: 5px 11px; margin-top: 5px; color: #7f9588; font-size: 9px; }
.order-meta .danger { color: #c15e42; font-weight: 650; }
.order-note { margin: 5px 0 0; color: #9bada2; font-size: 8px; }
.substitute-box { display: flex; flex-direction: column; gap: 2px; padding: 7px 9px; border: 1px dashed #dce9e1; border-radius: 8px; background: #fbfdfb; }
.substitute-box.active { border-color: #eecf9a; background: #fffdf6; }
.subs-label { display: inline-flex; align-items: center; gap: 3px; color: #92a598; font-size: 8px; }
.substitute-box b { color: #3d5b49; font-size: 9px; }
.substitute-box small { color: #94a89b; font-size: 8px; line-height: 1.4; }
.subs-link { align-self: flex-start; padding: 0; border: 0; color: #1b7356; background: transparent; font-size: 8px; font-weight: 650; cursor: pointer; }
.order-actions { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
.accept-btn { padding: 7px 12px; border: 0; border-radius: 8px; color: #fff; background: #1b6f53; font-size: 10px; font-weight: 650; cursor: pointer; }
.accept-btn:hover { background: #145840; }
.accepted-chip { padding: 4px 8px; border-radius: 999px; color: #1f7b59; background: #e6f7ee; font-size: 8px; font-weight: 650; }
.status-label { color: #9bada2; font-size: 8px; }
.empty-line { padding: 26px; color: #9bada2; font-size: 10px; text-align: center; }
.skeleton { padding: 18px; border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; }

@media (max-width: 1050px) {
  .summary-grid { grid-template-columns: repeat(2, 1fr); }
  .order-row { grid-template-columns: 18px 1fr; }
  .substitute-box, .order-actions { grid-column: 2; align-items: flex-start; }
  .order-actions { flex-direction: row; align-items: center; }
}

@media (max-width: 680px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid { grid-template-columns: 1fr; }
}
</style>
