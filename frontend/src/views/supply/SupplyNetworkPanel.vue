<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyInvite } from '@/api/types'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const actionId = ref<number | null>(null)
const scope = { role: 'admin' as const }

const networks = computed(() => props.dashboard?.supplier_options || [])
const stores = computed(() => props.dashboard?.stores || [])
const invites = computed(() => props.dashboard?.invites || [])

function networkStores(networkId: number) {
  return stores.value.filter((store) => store.supplier_id === networkId)
}

function networkInvites(networkId: number, type: 'store' | 'supplier'): SupplyInvite[] {
  return invites.value.filter(
    (invite) => invite.supplier_id === networkId && invite.code_type === type,
  )
}

function activeCodes(networkId: number, type: 'store' | 'supplier'): string {
  const list = networkInvites(networkId, type).filter((invite) => invite.is_valid)
  return list.map((invite) => invite.code).join(' / ') || '暂无有效码'
}

function storeOpenRequests(storeId: number): number {
  return (props.dashboard?.requests || []).filter(
    (item) => item.store_id === storeId && item.status !== 'received',
  ).length
}

async function unbind(storeId: number, storeName: string, networkName: string): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `解除「${storeName}」与「${networkName}」的绑定后，门店需重新输入 ST 邀请码才能提交要货。`,
      '解除门店绑定',
      { confirmButtonText: '确认解除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = storeId
  try {
    await supplyApi.unbindStore(storeId, scope)
    ElMessage.success('门店绑定已解除')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '解除绑定失败')
  } finally {
    actionId.value = null
  }
}
</script>

<template>
  <section id="supply-command-network" class="network-panel">
    <header class="panel-head">
      <div>
        <span class="kicker">NETWORK BINDING · 可选总部 / 平台视图</span>
        <h2>供货网络与门店绑定</h2>
        <p>总部 / 连锁 / 演示管理员可查看全部网络与绑定关系；普通乡镇由供货商 Owner 在自己的「门店协同」管理，门店只看到本店数据。</p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">{{ networks.length }} 个网络 · {{ stores.length }} 家门店</span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </header>

    <div class="network-grid">
      <article v-for="network in networks" :key="network.id" class="network-card">
        <header class="network-head">
          <div class="network-title">
            <span class="network-avatar">{{ network.name.slice(0, 1) }}</span>
            <div>
              <h3>{{ network.name }}</h3>
              <small>{{ network.contact_name }} · {{ network.phone }}</small>
            </div>
          </div>
          <span class="status-chip">{{ network.status === 'active' ? '运营中' : network.status }}</span>
        </header>

        <div class="network-stats">
          <div><span>绑定门店</span><strong>{{ networkStores(network.id).length }}</strong></div>
          <div><span>未完成需求</span><strong>{{ networkStores(network.id).reduce((sum, store) => sum + storeOpenRequests(store.id), 0) }}</strong></div>
          <div><span>有效邀请码</span><strong>{{ networkInvites(network.id, 'store').filter((item) => item.is_valid).length + networkInvites(network.id, 'supplier').filter((item) => item.is_valid).length }}</strong></div>
        </div>

        <div class="code-summary">
          <div><span class="mini-badge store">ST</span><b>门店码</b><code>{{ activeCodes(network.id, 'store') }}</code></div>
          <div><span class="mini-badge supplier">SUP</span><b>供货商码</b><code>{{ activeCodes(network.id, 'supplier') }}</code></div>
        </div>

        <div class="store-table">
          <div class="store-table-head"><span>绑定门店</span><span>负责人</span><span>未完成</span><span>状态</span><span>操作</span></div>
          <div v-for="store in networkStores(network.id)" :key="store.id" class="store-table-row">
            <span class="store-name"><b>{{ store.name }}</b><small>{{ store.code }}</small></span>
            <span>{{ store.manager }}</span>
            <span>{{ storeOpenRequests(store.id) }} 单</span>
            <span class="bound-chip">{{ store.collaboration_status_label || '已绑定' }}</span>
            <button type="button" class="unbind-btn" :disabled="actionId === store.id" @click="unbind(store.id, store.name, network.name)">
              解除绑定
            </button>
          </div>
          <p v-if="!networkStores(network.id).length" class="empty-line">该网络暂无绑定门店</p>
        </div>
      </article>

      <p v-if="!networks.length" class="empty-line">暂无供货网络，请先生成供货商邀请码并完成网络接入。</p>
    </div>

    <aside class="network-note">
      <el-icon><Lock /></el-icon>
      角色隔离由后端按 role + store_id / supplier_id 校验：门店超范围写入返回 403，供货商只能读取本网络门店。
    </aside>
  </section>
</template>

<style scoped>
.network-panel { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 760px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.network-grid { display: flex; flex-direction: column; gap: 12px; }
.network-card { padding: 17px; border: 1px solid #dceae0; border-radius: 15px; background: #fff; box-shadow: 0 9px 20px rgba(22, 77, 57, 0.045); }
.network-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.network-title { display: flex; align-items: center; gap: 9px; }
.network-avatar { display: inline-grid; width: 38px; height: 38px; place-items: center; border-radius: 11px; color: #1c6d51; background: #e6f6ed; font-size: 14px; font-weight: 760; }
.network-title h3 { margin: 0; color: #1d4734; font-size: 15px; font-weight: 720; }
.network-title small { color: #91a598; font-size: 8px; }
.status-chip { padding: 2px 7px; border-radius: 999px; color: #1f7b59; background: #e2f6ec; font-size: 8px; font-weight: 650; }
.network-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 12px 0; }
.network-stats div { padding: 9px 11px; border-radius: 10px; background: #f7fbf8; }
.network-stats span { display: block; color: #7e9688; font-size: 8px; }
.network-stats strong { display: block; margin-top: 3px; color: #1c4b36; font-size: 18px; font-weight: 750; }
.code-summary { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-bottom: 11px; }
.code-summary > div { display: flex; align-items: center; gap: 6px; padding: 7px 9px; border: 1px dashed #dfeae3; border-radius: 8px; background: #fbfdfb; }
.mini-badge { padding: 2px 5px; border-radius: 5px; font-size: 8px; font-weight: 800; }
.mini-badge.store { color: #8a641c; background: #fff0ce; }
.mini-badge.supplier { color: #1d5b7c; background: #e3f2fa; }
.code-summary b { color: #4c6c58; font-size: 8px; }
.code-summary code { margin-left: auto; color: #1b6f53; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 9px; }
.store-table { border: 1px solid #edf3ef; border-radius: 9px; overflow: hidden; }
.store-table-head, .store-table-row { display: grid; grid-template-columns: 1.3fr 0.8fr 0.6fr 0.7fr 0.7fr; gap: 8px; align-items: center; padding: 7px 10px; font-size: 9px; }
.store-table-head { color: #8da095; background: #fafdfb; font-size: 8px; }
.store-table-row { border-top: 1px solid #f0f5f2; color: #6d8476; }
.store-name { display: flex; flex-direction: column; gap: 1px; }
.store-name b { color: #2d533f; font-size: 9px; }
.store-name small { color: #9bada2; font-size: 7px; }
.bound-chip { color: #1f7b59; font-size: 8px; }
.unbind-btn { justify-self: start; padding: 3px 7px; border: 1px solid #efd4ca; border-radius: 5px; color: #b0543d; background: #fff; font-size: 8px; cursor: pointer; }
.unbind-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.empty-line { padding: 13px; color: #9bada2; font-size: 9px; text-align: center; }
.network-note { display: flex; align-items: center; gap: 6px; padding: 9px 11px; border-radius: 9px; color: #7d9186; background: #f5faf7; font-size: 9px; }

@media (max-width: 760px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .code-summary { grid-template-columns: 1fr; }
  .store-table-head { display: none; }
  .store-table-row { grid-template-columns: 1fr 1fr; }
}
</style>
