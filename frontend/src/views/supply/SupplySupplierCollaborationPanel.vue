<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { supplyApi } from '@/api'
import type { SupplyBindingRequest, SupplyDashboard } from '@/api/types'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import SupplyApprovalPanel from './SupplyApprovalPanel.vue'
import SupplySupplierNetworkPanel from './SupplySupplierNetworkPanel.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  initialTab?: 'stores' | 'requests'
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [view: SupplyPortalView]
}>()

const portal = useSupplyPortalStore()
type CollaborationTab = 'stores' | 'requests'
const tab = ref<CollaborationTab>(props.initialTab === 'requests' ? 'requests' : 'stores')

watch(
  () => props.initialTab,
  (value) => {
    if (value) tab.value = value
  },
)

const pendingItems = ref<SupplyBindingRequest[]>([])

const pendingRequests = computed(() => portal.pendingBindingCount || pendingItems.value.length)
const reviewerLabel = computed(
  () => portal.identity?.binding_reviewer_label || '总部指挥台',
)
const boundStoreCount = computed(
  () => props.dashboard?.stores?.length ?? 0,
)
const latestPending = computed(() => pendingItems.value[0] || null)

async function loadPendingBindings(): Promise<void> {
  try {
    const data = await supplyApi.bindingRequests({ status: 'pending' })
    pendingItems.value = data.items
    portal.pendingBindingCount = data.summary.pending_count
  } catch {
    // 门店协同页仍可正常使用；角标与看板汇总会兜底。
  }
}

function refreshCollaboration(): void {
  emit('refresh')
  void loadPendingBindings()
}

onMounted(loadPendingBindings)
</script>

<template>
  <section id="supply-supplier-collaboration" class="supplier-collaboration">
    <header class="page-head">
      <div>
        <span class="kicker">STORE COLLABORATION · 绑定与申请统一入口</span>
        <h2>门店协同</h2>
        <p>
          当前网络、ST 门店邀请码、门店接入申请与解绑/调整申请集中在本页。
          普通门店接入、ST 码生成、接单发货由本网络完成；解绑/调整绑定关系在三端模式提交
          <b>总部终审</b>，双端无总部模式由 <b>供货商 Owner</b> 按规则审批。
        </p>
      </div>
      <div class="head-meta">
        <span>{{ boundStoreCount }} 家绑定门店</span>
        <span>{{ pendingRequests }} 条解绑/调整待审批</span>
        <el-button :loading="loading" @click="refreshCollaboration">
          <el-icon><Refresh /></el-icon>刷新数据
        </el-button>
      </div>
    </header>

    <div class="module-tabs" role="tablist" aria-label="门店协同二级页签">
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'stores'"
        :class="{ active: tab === 'stores' }"
        @click="tab = 'stores'"
      >
        <el-icon><Connection /></el-icon>
        门店与邀请码
        <em>{{ boundStoreCount }} 家已绑定</em>
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="tab === 'requests'"
        :class="{ active: tab === 'requests' }"
        @click="tab = 'requests'"
      >
        <el-icon><Stamp /></el-icon>
        解绑 / 调整申请
        <em v-if="pendingRequests" class="pending">{{ pendingRequests }} 条待审批</em>
        <em v-else>当前无待审批</em>
      </button>
    </div>

    <div class="scope-note">
      <el-icon><InfoFilled /></el-icon>
      <span>
        本页与门店端、总部指挥台读取同一份绑定申请数据；当前审批角色：
        <b>{{ reviewerLabel }}</b>。审批通过/驳回/撤回后三端状态、角标与审计同步更新。
      </span>
    </div>

    <button
      v-if="latestPending"
      type="button"
      class="pending-banner"
      @click="tab = 'requests'"
    >
      <span class="pending-dot" />
      <b>{{ latestPending.request_no }}</b>
      <span>{{ latestPending.store_name }} · {{ latestPending.request_type_label }}</span>
      <em>{{ latestPending.status_label }}</em>
      <span class="pending-go">查看处理 →</span>
    </button>

    <SupplySupplierNetworkPanel
      v-if="tab === 'stores'"
      embedded
      :dashboard="dashboard"
      :loading="loading"
      @refresh="refreshCollaboration"
    />
    <SupplyApprovalPanel
      v-else
      mode="supplier"
      :dashboard="dashboard"
      :loading="loading"
      @refresh="refreshCollaboration"
      @navigate="emit('navigate', $event)"
    />
  </section>
</template>

<style scoped>
.supplier-collaboration { display: flex; flex-direction: column; gap: 12px; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.page-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.page-head p { max-width: 830px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.65; }
.page-head p b { color: #2d6a52; }
.head-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; color: #5f7c6c; font-size: 9px; }
.head-meta > span { padding: 5px 9px; border-radius: 999px; background: #eff8f3; }
.module-tabs { display: flex; gap: 6px; padding: 5px; border: 1px solid #dceae0; border-radius: 12px; background: #fff; }
.module-tabs button { display: flex; flex: 1; align-items: center; justify-content: center; gap: 7px; padding: 10px 12px; border: 0; border-radius: 8px; color: #5e7b6b; background: transparent; font-size: 11px; font-weight: 680; cursor: pointer; }
.module-tabs button em { padding: 2px 7px; border-radius: 999px; color: #7f9588; background: #f1f7f4; font-size: 8px; font-style: normal; font-weight: 600; }
.module-tabs button em.pending { color: #9a5a20; background: #fff2df; }
.module-tabs button.active { color: #fff; background: linear-gradient(135deg, #176b50, #23815f); box-shadow: 0 8px 18px rgba(20, 93, 68, 0.18); }
.module-tabs button.active em { color: #d9f8e8; background: rgba(255, 255, 255, 0.16); }
.module-tabs button.active em.pending { color: #fff1d6; background: rgba(255, 255, 255, 0.18); }
.scope-note { display: flex; align-items: flex-start; gap: 7px; padding: 10px 12px; border: 1px solid #d8e9df; border-radius: 10px; color: #607c6c; background: #f7fcf9; font-size: 9px; line-height: 1.6; }
.scope-note .el-icon { flex: 0 0 auto; margin-top: 2px; color: #2c7c5e; }
.scope-note b { color: #185f47; }
.pending-banner { display: flex; align-items: center; gap: 9px; width: 100%; padding: 10px 13px; border: 1px solid #f0d9ae; border-radius: 10px; color: #6b4d20; background: #fffaf0; font-size: 10px; text-align: left; cursor: pointer; }
.pending-banner b { color: #8a571b; font-size: 11px; }
.pending-banner em { padding: 2px 7px; border-radius: 999px; color: #98601e; background: #ffefd2; font-size: 8px; font-style: normal; }
.pending-dot { width: 7px; height: 7px; border-radius: 50%; background: #d28b2c; box-shadow: 0 0 0 3px #f9e8ca; }
.pending-go { margin-left: auto; color: #1b7356; font-weight: 700; }
@media (max-width: 760px) {
  .page-head { flex-direction: column; align-items: stretch; }
  .module-tabs { flex-direction: column; }
}
</style>
