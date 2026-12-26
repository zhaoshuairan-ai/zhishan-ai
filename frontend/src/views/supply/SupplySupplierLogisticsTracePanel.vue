<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { SupplyDashboard } from '@/api/types'
import SupplySupplierLogisticsPanel from './SupplySupplierLogisticsPanel.vue'
import SupplyTracePanel from './SupplyTracePanel.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  initialTab?: 'logistics' | 'batches'
  focusBatch?: string
  focusStatus?: string
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [payload: { view: 'trace' | 'receipt'; batchNo?: string }]
}>()

type LedgerTab = 'logistics' | 'batches'
const tab = ref<LedgerTab>(props.initialTab === 'batches' ? 'batches' : 'logistics')

watch(
  () => props.initialTab,
  (value) => {
    if (value) tab.value = value
  },
)

const requests = computed(() => props.dashboard?.requests || [])
const inventory = computed(() => props.dashboard?.inventory || [])

const requestBatches = computed(
  () => new Set(requests.value.map((item) => item.batch_no).filter(Boolean)),
)
const inventoryBatches = computed(
  () => new Set(inventory.value.map((item) => item.batch_no).filter(Boolean)),
)
const batchCount = computed(
  () => new Set([...requestBatches.value, ...inventoryBatches.value]).size,
)
const linkedBatchCount = computed(() => requestBatches.value.size)
const inventoryOnlyBatchCount = computed(() =>
  Math.max(0, batchCount.value - linkedBatchCount.value),
)
const allocatingCount = computed(
  () => requests.value.filter((item) => item.status === 'allocating').length,
)
const shippedCount = computed(
  () => requests.value.filter((item) => item.status === 'shipped').length,
)
const receivedCount = computed(
  () => requests.value.filter((item) => item.status === 'received').length,
)
const nearBatchCount = computed(() => {
  const keys = new Set<string>()
  for (const item of inventory.value) {
    if (item.days_to_expiry === null || item.days_to_expiry === undefined) continue
    if (item.days_to_expiry < 0) continue
    if (item.freshness_status === 'near_expiry' || item.days_to_expiry <= 3) {
      keys.add(item.batch_no)
    }
  }
  return keys.size
})
const nearAvailableBatchCount = computed(() => {
  const keys = new Set<string>()
  for (const item of inventory.value) {
    if (item.available_quantity <= 0) continue
    if (item.days_to_expiry === null || item.days_to_expiry === undefined) continue
    if (item.days_to_expiry < 0 || item.days_to_expiry > 3) continue
    keys.add(item.batch_no)
  }
  return keys.size
})
const expiredCount = computed(
  () =>
    new Set(
      inventory.value
        .filter((item) => typeof item.days_to_expiry === 'number' && item.days_to_expiry < 0)
        .map((item) => item.batch_no),
    ).size,
)
const missingLogisticsCount = computed(
  () =>
    requests.value.filter(
      (item) =>
        ['shipped', 'received'].includes(item.status) &&
        (!item.carrier || !item.tracking_no),
    ).length,
)

function forwardNavigation(payload: { view: 'trace' | 'receipt'; batchNo?: string }): void {
  emit('navigate', payload)
}
</script>

<template>
  <section id="supply-supplier-logistics-trace" class="logistics-trace">
    <header class="page-head">
      <div>
        <span class="kicker">LOGISTICS & BATCH LEDGER · 唯一物流/批次台账</span>
        <h2>物流与溯源</h2>
        <p>
          物流发货与批次食安档案共用同一份发货/配货数据；本页只读，不提供门店签收动作，
          签收仍由门店端完成。
        </p>
      </div>
      <div class="head-meta">
        <span>{{ dashboard?.stores?.length ?? 0 }} 家绑定门店</span>
        <span>{{ batchCount }} 个批次</span>
        <span>缺失物流 {{ missingLogisticsCount }}</span>
        <el-button :loading="loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新台账
        </el-button>
      </div>
    </header>

    <div class="module-tabs" role="tablist" aria-label="物流与溯源二级页签">
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'logistics'"
        :class="{ active: tab === 'logistics' }"
        @click="tab = 'logistics'"
      >
        <el-icon><Van /></el-icon>
        物流发货
        <em>在途 {{ shippedCount }} · 已签收 {{ receivedCount }}</em>
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'batches'"
        :class="{ active: tab === 'batches' }"
        @click="tab = 'batches'"
      >
        <el-icon><Box /></el-icon>
        批次食安档案
        <em>{{ batchCount }} 批 · 调阅/导出</em>
      </button>
    </div>

    <aside class="ledger-note" aria-label="批次统计口径说明">
      <el-icon><InfoFilled /></el-icon>
      <div>
        <p>
          全部 <b>{{ batchCount }}</b> 个批次 = 已关联需求 <b>{{ linkedBatchCount }}</b> 批
          （配货中 {{ allocatingCount }} / 已发货待签收 {{ shippedCount }} / 已签收 {{ receivedCount }}）
          + 在库历史或尚未关联需求的 <b>{{ inventoryOnlyBatchCount }}</b> 批；单 ≠ 批，状态合计只统计已关联需求批次。
        </p>
        <p>
          临期 <b>{{ nearBatchCount }}</b> 批（库存临期标记，含无可用库存批次），其中
          <b>{{ nearAvailableBatchCount }}</b> 批为 3 天内到期且有可用库存；过期
          <b>{{ expiredCount }}</b> 批。配货中批次不称“在途/待签收”，只有已发货才计入待签收。
        </p>
      </div>
    </aside>

    <SupplySupplierLogisticsPanel
      v-if="tab === 'logistics'"
      embedded
      :dashboard="dashboard"
      :loading="loading"
      @refresh="emit('refresh')"
    />
    <SupplyTracePanel
      v-else
      embedded
      :dashboard="dashboard"
      :loading="loading"
      :focus-batch="focusBatch"
      :focus-status="focusStatus"
      @refresh="emit('refresh')"
      @navigate="forwardNavigation"
    />
  </section>
</template>

<style scoped>
.logistics-trace { display: flex; flex-direction: column; gap: 12px; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.page-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.page-head p { max-width: 760px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; color: #5f7c6c; font-size: 9px; }
.head-meta > span { padding: 5px 9px; border-radius: 999px; background: #eff8f3; }
.module-tabs { display: flex; gap: 6px; padding: 5px; border: 1px solid #dceae0; border-radius: 12px; background: #fff; }
.module-tabs button { display: flex; flex: 1; align-items: center; justify-content: center; gap: 7px; padding: 10px 12px; border: 0; border-radius: 8px; color: #5e7b6b; background: transparent; font-size: 11px; font-weight: 680; cursor: pointer; }
.module-tabs button em { padding: 2px 7px; border-radius: 999px; color: #7f9588; background: #f1f7f4; font-size: 8px; font-style: normal; font-weight: 600; }
.module-tabs button.active { color: #fff; background: linear-gradient(135deg, #176b50, #23815f); box-shadow: 0 8px 18px rgba(20, 93, 68, 0.18); }
.module-tabs button.active em { color: #d9f8e8; background: rgba(255, 255, 255, 0.16); }
.ledger-note { display: flex; align-items: flex-start; gap: 8px; padding: 11px 13px; border: 1px solid #d8e9df; border-radius: 11px; color: #597564; background: #f7fcf9; font-size: 9px; line-height: 1.65; }
.ledger-note .el-icon { flex: 0 0 auto; margin-top: 2px; color: #2c7c5e; }
.ledger-note p { margin: 0; }
.ledger-note p + p { margin-top: 3px; }
.ledger-note b { color: #185f47; }
@media (max-width: 760px) {
  .page-head { flex-direction: column; align-items: stretch; }
  .module-tabs { flex-direction: column; }
}
</style>
