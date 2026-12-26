<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyRequest } from '@/api/types'
import { supplyQuantityLabel } from '@/utils/supply'
import SupplyLogisticsDialog from './SupplyLogisticsDialog.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  embedded?: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

type LogisticsTab = 'all' | 'shipped' | 'received' | 'missing'
const tab = ref<LogisticsTab>('all')
const keyword = ref('')
const viewOpen = ref(false)
const viewing = ref<SupplyRequest | null>(null)
const editOpen = ref(false)
const editing = ref<SupplyRequest | null>(null)
const editSaving = ref(false)
const editForm = reactive({
  carrier: '',
  tracking_no: '',
  estimated_arrival_at: '',
  note: '',
})

const allShipped = computed(() =>
  (props.dashboard?.requests || []).filter(
    (item) => item.status === 'shipped' || item.status === 'received',
  ),
)

const requests = computed(() =>
  [...allShipped.value]
    .filter((item) => {
      if (tab.value === 'all') return true
      if (tab.value === 'missing') return !item.carrier || !item.tracking_no
      return item.status === tab.value
    })
    .filter((item) => {
      const text = keyword.value.trim().toLowerCase()
      if (!text) return true
      return [item.store_name, item.ingredient_name, item.batch_no, item.carrier, item.tracking_no, item.request_no]
        .join(' ')
        .toLowerCase()
        .includes(text)
    })
    .sort((a, b) => (b.shipped_at || '').localeCompare(a.shipped_at || '')),
)

const shippedCount = computed(
  () => allShipped.value.filter((item) => item.status === 'shipped').length,
)
const receivedCount = computed(
  () => allShipped.value.filter((item) => item.status === 'received').length,
)
const logisticsMissing = computed(
  () => allShipped.value.filter((item) => !item.carrier || !item.tracking_no).length,
)
const nearExpiryBatches = computed(
  () =>
    (props.dashboard?.inventory || []).filter(
      (item) =>
        item.freshness_status === 'near_expiry' ||
        (typeof item.days_to_expiry === 'number' &&
          item.days_to_expiry >= 0 &&
          item.days_to_expiry <= 3),
    ).length,
)
const nearExpiryAvailableBatches = computed(
  () =>
    (props.dashboard?.inventory || []).filter(
      (item) =>
        item.available_quantity > 0 &&
        typeof item.days_to_expiry === 'number' &&
        item.days_to_expiry >= 0 &&
        item.days_to_expiry <= 3,
    ).length,
)
const nearExpiryNoStockBatches = computed(() =>
  Math.max(0, nearExpiryBatches.value - nearExpiryAvailableBatches.value),
)

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function statusTone(item: SupplyRequest): string {
  return item.status === 'received' ? 'mint' : 'indigo'
}

function copyTracking(value: string): void {
  if (!value) return
  void navigator.clipboard?.writeText(value)
}

function toInputValue(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19)
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

function toIso(value: string): string {
  if (!value) return ''
  const date = new Date(value.length === 16 ? `${value}:00` : value)
  return Number.isNaN(date.getTime()) ? value : date.toISOString()
}

function openView(item: SupplyRequest): void {
  viewing.value = item
  viewOpen.value = true
}

function openEdit(item: SupplyRequest): void {
  editing.value = item
  editForm.carrier = item.carrier || '顺丰冷链'
  editForm.tracking_no = item.tracking_no || ''
  editForm.estimated_arrival_at = toInputValue(item.estimated_arrival_at)
  editForm.note = item.shipping_note || ''
  editOpen.value = true
}

async function submitEdit(): Promise<void> {
  const item = editing.value
  if (!item) return
  if (!editForm.carrier.trim()) {
    ElMessage.warning('请填写物流公司')
    return
  }
  if (!editForm.tracking_no.trim()) {
    ElMessage.warning('请填写物流单号')
    return
  }
  editSaving.value = true
  try {
    await supplyApi.updateLogistics(item.id, {
      carrier: editForm.carrier.trim(),
      tracking_no: editForm.tracking_no.trim(),
      estimated_arrival_at: toIso(editForm.estimated_arrival_at),
      note: editForm.note.trim(),
    })
    ElMessage.success('物流信息已补录，订单状态与历史轨迹不变')
    editOpen.value = false
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '补录物流信息失败')
  } finally {
    editSaving.value = false
  }
}
</script>

<template>
  <section id="supply-supplier-logistics" class="logistics-panel">
    <header v-if="!embedded" class="panel-head">
      <div>
        <span class="kicker">LOGISTICS LEDGER · 物流发货台账</span>
        <h2>物流发货</h2>
        <p>仅展示本供货网络绑定门店的发货与签收记录，物流公司、运单号、预计到达和批次完整留痕。</p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">{{ dashboard?.stores?.length ?? 0 }} 家绑定门店</span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card indigo"><span>在途</span><strong>{{ shippedCount }}</strong><small>已发货待签收 · 仅此状态计在途</small></article>
      <article class="summary-card green"><span>已签收</span><strong>{{ receivedCount }}</strong><small>完成履约闭环</small></article>
      <article class="summary-card amber">
        <span>临期批次</span><strong>{{ nearExpiryBatches }}</strong>
        <small>3 天内到期 {{ nearExpiryAvailableBatches }} 批<template v-if="nearExpiryNoStockBatches"> · 另 {{ nearExpiryNoStockBatches }} 批无可用库存</template></small>
      </article>
      <article class="summary-card coral"><span>物流缺失</span><strong>{{ logisticsMissing }}</strong><small>需补齐运单信息</small></article>
    </div>

    <div class="filter-bar">
      <div class="tabs">
        <button type="button" :class="{ active: tab === 'all' }" @click="tab = 'all'">全部 {{ allShipped.length }}</button>
        <button type="button" :class="{ active: tab === 'shipped' }" @click="tab = 'shipped'">在途 {{ shippedCount }}</button>
        <button type="button" :class="{ active: tab === 'received' }" @click="tab = 'received'">已签收 {{ receivedCount }}</button>
        <button type="button" :class="{ active: tab === 'missing' }" @click="tab = 'missing'">物流缺失 {{ logisticsMissing }}</button>
      </div>
      <el-input v-model="keyword" class="search" placeholder="搜索门店 / 食材 / 批次 / 运单号" clearable />
    </div>

    <div class="logistics-card">
      <div class="logistics-head">
        <span>门店 / 需求</span>
        <span>批次与溯源</span>
        <span>物流信息</span>
        <span>时间</span>
        <span>状态</span>
        <span>操作</span>
      </div>
      <div class="logistics-list">
        <article v-for="item in requests" :key="item.id" class="logistics-row">
          <div class="cell">
            <b>{{ item.store_name }} · {{ item.ingredient_name }}</b>
            <small>
              {{ item.request_no }} ·
              {{
                supplyQuantityLabel(
                  item.supplier_quantity ?? item.quantity,
                  item.unit,
                  item.allocated_standard_quantity || item.standard_quantity,
                  item.standard_unit,
                )
              }}
            </small>
          </div>
          <div class="cell">
            <b class="mono">{{ item.batch_no || '—' }}</b>
            <small>{{ item.trace_origin || '未登记产地' }}</small>
            <small class="trace-code">{{ item.trace_code || '无溯源码' }}</small>
          </div>
          <div class="cell">
            <b>{{ item.carrier || '物流待补' }}</b>
            <button v-if="item.tracking_no" type="button" class="tracking" @click="copyTracking(item.tracking_no)">
              {{ item.tracking_no }} <el-icon><CopyDocument /></el-icon>
            </button>
            <small v-else class="danger">缺少运单号</small>
            <small>预计到达 {{ formatTime(item.estimated_arrival_at) }}</small>
          </div>
          <div class="cell">
            <small>发货 {{ formatTime(item.shipped_at) }}</small>
            <small>签收 {{ formatTime(item.received_at) }}</small>
          </div>
          <div class="cell status-cell">
            <span class="status-tag" :class="statusTone(item)">{{ item.status_label }}</span>
            <small v-if="item.status === 'shipped'">等待门店签收</small>
            <small v-else>批次已验收</small>
          </div>
          <div class="cell action-cell">
            <button type="button" class="row-link" @click="openView(item)">查看物流</button>
            <button type="button" class="row-link muted" @click="openEdit(item)">补录 / 修正</button>
          </div>
        </article>
        <p v-if="!requests.length" class="empty-line">当前筛选下没有物流记录。</p>
      </div>
    </div>

    <aside class="logistics-note">
      <el-icon><InfoFilled /></el-icon>
      发货时填写的物流公司与运单号会同步门店签收页；补录只修正物流信息，不改变订单状态与历史轨迹。
    </aside>

    <SupplyLogisticsDialog v-model="viewOpen" :item="viewing" title="物流发货详情" />

    <el-dialog v-model="editOpen" title="补录 / 修正物流信息" width="420px" align-center>
      <el-form label-position="top">
        <el-form-item label="物流公司">
          <el-input v-model="editForm.carrier" maxlength="80" />
        </el-form-item>
        <el-form-item label="物流单号">
          <el-input v-model="editForm.tracking_no" maxlength="80" />
        </el-form-item>
        <el-form-item label="预计到达时间">
          <el-date-picker
            v-model="editForm.estimated_arrival_at"
            type="datetime"
            format="YYYY-MM-DD HH:mm"
            value-format="YYYY-MM-DDTHH:mm:ss"
            class="full-width"
          />
        </el-form-item>
        <el-form-item label="物流备注">
          <el-input v-model="editForm.note" type="textarea" :rows="2" maxlength="300" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editOpen = false">取消</el-button>
        <el-button type="primary" :loading="editSaving" @click="submitEdit">保存补录</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.logistics-panel { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 760px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.summary-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; }
.summary-card { padding: 12px 14px; border: 1px solid #e1ece5; border-radius: 13px; background: #fff; }
.summary-card span { color: #718b7c; font-size: 9px; }
.summary-card strong { display: block; margin: 5px 0 1px; color: #173f2f; font-size: 24px; font-weight: 760; }
.summary-card small { color: #9bada2; font-size: 8px; }
.summary-card.indigo { border-color: #dde0f4; background: #fafaff; }
.summary-card.green { border-color: #d7eadf; background: #f7fcf9; }
.summary-card.amber { border-color: #f0e2c4; background: #fffcf5; }
.summary-card.coral { border-color: #f3d1c8; background: #fff9f7; }
.filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 10px; border: 1px solid #e1ece5; border-radius: 11px; background: #fff; }
.tabs { display: flex; gap: 4px; }
.tabs button { padding: 6px 11px; border: 0; border-radius: 7px; color: #5e7b6b; background: transparent; font-size: 10px; font-weight: 650; cursor: pointer; }
.tabs button.active { color: #fff; background: #1b6f53; }
.search { width: 280px; }
.logistics-card { border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; overflow: hidden; }
.logistics-head { display: grid; grid-template-columns: 1.1fr 1.1fr 1.2fr 0.9fr 0.55fr 0.55fr; gap: 10px; padding: 9px 13px; border-bottom: 1px solid #edf3ef; color: #8da095; background: #fafdfb; font-size: 9px; }
.logistics-list { display: flex; flex-direction: column; }
.logistics-row { display: grid; grid-template-columns: 1.1fr 1.1fr 1.2fr 0.9fr 0.55fr 0.55fr; gap: 10px; align-items: center; padding: 11px 13px; border-bottom: 1px solid #f0f5f2; }
.logistics-row:last-child { border-bottom: 0; }
.cell { display: flex; min-width: 0; flex-direction: column; gap: 3px; }
.cell b { color: #2d513e; font-size: 10px; font-weight: 650; }
.cell small { color: #93a79a; font-size: 8px; }
.mono { font-family: 'SFMono-Regular', Consolas, monospace; letter-spacing: 0.03em; }
.trace-code { color: #6a9680 !important; }
.tracking { display: inline-flex; align-items: center; gap: 3px; align-self: flex-start; padding: 0; border: 0; color: #1b7356; background: transparent; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 9px; font-weight: 650; cursor: pointer; }
.danger { color: #c15e42 !important; }
.action-cell { align-items: flex-start; gap: 5px; }
.row-link { align-self: flex-start; padding: 0; border: 0; color: #1b7356; background: transparent; font-size: 9px; font-weight: 650; cursor: pointer; }
.row-link.muted { color: #7d9186; }
.status-cell { align-items: flex-start; }
.full-width { width: 100%; }
.status-tag { padding: 3px 8px; border-radius: 999px; font-size: 8px; font-weight: 650; }
.status-tag.indigo { color: #4d5ca8; background: #eceefa; }
.status-tag.mint { color: #1f7b59; background: #e2f6ec; }
.empty-line { padding: 26px; color: #9bada2; font-size: 10px; text-align: center; }
.logistics-note { display: flex; align-items: center; gap: 6px; padding: 9px 11px; border-radius: 9px; color: #7d9186; background: #f5faf7; font-size: 9px; }

@media (max-width: 1000px) {
  .summary-grid { grid-template-columns: repeat(2, 1fr); }
  .logistics-head { display: none; }
  .logistics-row { grid-template-columns: 1fr 1fr; }
  .search { width: 100%; }
}

@media (max-width: 680px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid { grid-template-columns: 1fr; }
  .logistics-row { grid-template-columns: 1fr; }
}
</style>
