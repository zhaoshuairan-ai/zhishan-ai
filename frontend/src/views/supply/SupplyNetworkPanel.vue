<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyInvite, SupplyUnboundAccount } from '@/api/types'
import type { SupplyPortalView } from '@/stores/supplyPortal'
import { isOpenSupplyRequest } from '@/utils/supply'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [view: SupplyPortalView]
}>()

const actionId = ref<number | null>(null)
const scope = { role: 'admin' as const }

const unbound = ref<SupplyUnboundAccount[]>([])
const unboundLoading = ref(false)
const assigning = ref(false)
const pendingOpen = ref(false)
const pendingKeyword = ref('')
const assignForm = ref({
  username: '',
  target_type: 'store' as 'store' | 'supplier',
  target_id: null as number | null,
})

const networks = computed(() => props.dashboard?.supplier_options || [])
const stores = computed(() => props.dashboard?.stores || [])
const invites = computed(() => props.dashboard?.invites || [])
const requests = computed(() => props.dashboard?.requests || [])
const globalStoreCount = computed(() => stores.value.length)
const networkStoreCount = computed(() => stores.value.filter((store) => store.supplier_id).length)
const independentStores = computed(() => stores.value.filter((store) => !store.supplier_id))
const networkOpenRequests = computed(() =>
  stores.value
    .filter((store) => store.supplier_id)
    .reduce((sum, store) => sum + storeOpenRequests(store.id), 0),
)
const activeInviteCount = computed(
  () => invites.value.filter((invite) => invite.is_valid).length,
)
const openBreakdown = computed(() =>
  stores.value
    .filter((store) => store.supplier_id)
    .map((store) => `${store.name.replace(/店$/, '')}${storeOpenRequests(store.id)}`)
    .join('/'),
)
const selectedAccount = computed(() =>
  unbound.value.find((account) => account.username === assignForm.value.username) || null,
)
const filteredAccounts = computed(() => {
  const query = pendingKeyword.value.trim().toLowerCase()
  if (!query) return unbound.value
  return unbound.value.filter((account) =>
    [account.username, account.display_name, account.real_name, account.phone]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(query),
  )
})
const targetOptions = computed(() =>
  assignForm.value.target_type === 'store'
    ? stores.value.map((store) => ({
        id: store.id,
        label: `${store.name} · ${store.code}`,
        network: store.supplier_name || '独立门店',
      }))
    : networks.value.map((supplier) => ({
        id: supplier.id,
        label: `${supplier.name} · ${supplier.bound_store_count} 家门店`,
        network: supplier.name,
      })),
)
const selectedTarget = computed(() =>
  targetOptions.value.find((target) => target.id === assignForm.value.target_id) || null,
)
const assignmentSummary = computed(() => {
  if (!selectedAccount.value || !selectedTarget.value) return null
  const targetType = assignForm.value.target_type
  const store =
    targetType === 'store' ? stores.value.find((item) => item.id === assignForm.value.target_id) : null
  const supplier =
    targetType === 'supplier'
      ? networks.value.find((item) => item.id === assignForm.value.target_id)
      : networks.value.find((item) => item.id === (store?.supplier_id || 0))
  return {
    account: `${selectedAccount.value.display_name || selectedAccount.value.username}（${selectedAccount.value.username}）`,
    role: targetType === 'store' ? '门店端 store' : '供货商端 supplier',
    target: selectedTarget.value.label,
    storeId: targetType === 'store' ? String(assignForm.value.target_id) : '—（网络级账号）',
    supplierId:
      targetType === 'supplier'
        ? String(assignForm.value.target_id)
        : String(store?.supplier_id ?? '—'),
    network: supplier?.name || '独立/暂无网络',
  }
})

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function phoneTail(account: SupplyUnboundAccount): string {
  if (account.phone_tail) return account.phone_tail
  const phone = (account.phone || '').replace(/\s/g, '')
  return phone ? phone.slice(-4) : '未留手机号'
}

function accountSource(account: SupplyUnboundAccount): string {
  return account.source || '家庭端注册账号'
}

async function loadUnbound(): Promise<void> {
  unboundLoading.value = true
  try {
    const data = await supplyApi.unboundAccounts()
    unbound.value = data.accounts || []
    if (
      assignForm.value.username &&
      !unbound.value.some((account) => account.username === assignForm.value.username)
    ) {
      assignForm.value = { username: '', target_type: 'store', target_id: null }
    }
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '待分配账号读取失败')
  } finally {
    unboundLoading.value = false
  }
}

function openPending(): void {
  pendingOpen.value = true
  if (!unbound.value.length) void loadUnbound()
}

function chooseAccount(account: SupplyUnboundAccount): void {
  assignForm.value.username = account.username
  pendingOpen.value = false
  ElMessage.success(`已选择 ${account.display_name || account.username}，请选择分配目标`)
}

async function assignAccount(): Promise<void> {
  if (!assignForm.value.username) {
    ElMessage.warning('请先从待分配账号中选择账号')
    openPending()
    return
  }
  if (!assignForm.value.target_id) {
    ElMessage.warning('请选择目标门店或供货网络')
    return
  }
  if (!assignmentSummary.value) return
  const summary = assignmentSummary.value
  try {
    await ElMessageBox.confirm(
      `账号：${summary.account}\n角色：${summary.role}\n目标：${summary.target}\nstore_id：${summary.storeId}　supplier_id：${summary.supplierId}\n\n确认后账号重新登录即进入对应工作台，并写入审计日志。`,
      '确认分配企业身份',
      {
        confirmButtonText: '确认分配',
        cancelButtonText: '返回检查',
        type: 'warning',
        customClass: 'supply-confirm-dialog',
      },
    )
  } catch {
    return
  }
  assigning.value = true
  try {
    await supplyApi.assignAccount({
      username: assignForm.value.username,
      target_type: assignForm.value.target_type,
      target_id: assignForm.value.target_id,
    })
    ElMessage.success('账号已分配并写入审计；该用户重新登录即可进入对应工作台')
    assignForm.value = { username: '', target_type: 'store', target_id: null }
    await loadUnbound()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '分配账号失败')
  } finally {
    assigning.value = false
  }
}

onMounted(() => {
  void loadUnbound()
})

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
  // 与门店端、指挥台共用同一状态集合，不能用“非已签收”兜底未来新增状态。
  return requests.value.filter(
    (item) => item.store_id === storeId && isOpenSupplyRequest(item),
  ).length
}

async function copyCode(code: string): Promise<void> {
  const value = code.split(' / ')[0]
  if (!value || value === '暂无有效码') return
  try {
    await navigator.clipboard.writeText(value)
    ElMessage.success(`已复制 ${value}`)
  } catch {
    ElMessage.info(`请手动复制：${value}`)
  }
}

async function unbind(storeId: number, storeName: string, networkName: string): Promise<void> {
  const open = storeOpenRequests(storeId)
  const impact = openBreakdown.value || `${storeName}${open}`
  try {
    await ElMessageBox.confirm(
      `解除「${storeName}」与「${networkName}」的绑定后：\n\n· 该门店将无法再提交新的要货需求；\n· 存在未完成需求（${impact}），其中本店 ${open} 单；\n· 强制解绑后历史订单/库存/批次/审计保留，未完成单转“待重新分配”，由总部协调新的供货网络承接；\n· 重新绑定需使用新的有效 ST 邀请码。\n\n是否继续？`,
      open > 0 ? '存在未完成需求 · 强制解绑影响确认' : '总部强制解绑 · 二次确认',
      {
        confirmButtonText: open > 0 ? '继续强制解绑' : '确认强制解绑',
        cancelButtonText: '取消',
        type: 'warning',
        distinguishCancelAndClose: true,
      },
    )
  } catch {
    return
  }
  try {
    await ElMessageBox.confirm(
      `请再次确认：以总部指挥台身份解除「${storeName}」与「${networkName}」的绑定。\n` +
        (open > 0
          ? `本次有 ${open} 单未完成，将标记为待重新分配并保留在原供货网络处理队列。\n`
          : '') +
        '执行后会写入审计日志，历史订单/库存/批次全部保留。',
      '二次确认 · 强制解绑',
      { confirmButtonText: '确认解除', cancelButtonText: '返回', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = storeId
  try {
    await supplyApi.unbindStore(storeId, scope)
    ElMessage.success(
      open > 0
        ? `门店绑定已强制解除，${open} 条未完成单已转待重新分配并写入审计`
        : '门店绑定已解除，历史数据与审计已保留',
    )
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
        <span class="kicker">NETWORK BINDING · 总部 / 平台视图</span>
        <h2>供货网络与门店绑定</h2>
        <p>
          总部 / 连锁 / 演示管理员可查看全部网络与绑定关系；普通账号 / 单店由供货商 Owner 在自己的
          「门店协同」管理。门店只加载本店数据。
        </p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">
          {{ networks.length }} 个供货网络 · 全局 {{ globalStoreCount }} 家门店（当前网络已绑
          {{ networkStoreCount }} 家）
        </span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button @click="emit('navigate', 'command-invites')">邀请码</el-button>
        <el-button @click="emit('navigate', 'audit')">审计日志</el-button>
      </div>
    </header>

    <section class="scope-explainer">
      <div class="scope-metric">
        <span>全局门店</span>
        <strong>{{ globalStoreCount }}</strong>
        <small>平台内全部注册门店</small>
      </div>
      <div class="scope-metric active">
        <span>当前网络已绑</span>
        <strong>{{ networkStoreCount }}</strong>
        <small>{{ networks[0]?.name || '华北优鲜供应链' }}</small>
      </div>
      <div class="scope-metric independent">
        <span>独立/其他</span>
        <strong>{{ independentStores.length }}</strong>
        <small>
          {{ independentStores.map((store) => store.name).join('、') || '无' }}：未绑定当前华北优鲜网络或暂无要货需求
        </small>
      </div>
    </section>

    <section class="assign-card">
      <div class="assign-copy">
        <strong><el-icon><UserFilled /></el-icon> 账号分配</strong>
        <p>把尚未绑定企业的普通账号分配到已有门店或供货网络；分配后按角色、store_id、supplier_id 隔离，并写入审计。</p>
        <button type="button" class="pending-entry" @click="openPending">
          待分配账号 <b>{{ unbound.length }}</b>
          <span>查看名单 / 搜索 →</span>
        </button>
      </div>
      <div class="assign-form">
        <p v-if="!unbound.length && !unboundLoading" class="assign-empty">
          <el-icon><InfoFilled /></el-icon>
          当前无待分配普通账号；账号注册后会出现在这里，选择账号与目标后才能确认分配。
        </p>
        <button type="button" class="selected-account" @click="openPending">
          <template v-if="selectedAccount">
            <span class="account-avatar">{{ (selectedAccount.display_name || selectedAccount.username).slice(0, 1) }}</span>
            <span>
              <b>{{ selectedAccount.display_name || selectedAccount.username }}</b>
              <small>{{ selectedAccount.username }} · 手机尾号 {{ phoneTail(selectedAccount) }}</small>
            </span>
            <em>更换</em>
          </template>
          <template v-else>
            <span class="account-avatar empty">+</span>
            <span><b>选择待分配账号</b><small>姓名、手机尾号、注册时间、来源</small></span>
            <em>选择</em>
          </template>
        </button>
        <div class="assign-target-row">
          <div class="type-switch">
            <button type="button" :class="{ active: assignForm.target_type === 'store' }" @click="assignForm.target_type = 'store'; assignForm.target_id = null">
              门店
            </button>
            <button type="button" :class="{ active: assignForm.target_type === 'supplier' }" @click="assignForm.target_type = 'supplier'; assignForm.target_id = null">
              供货网络
            </button>
          </div>
          <el-select
            v-model="assignForm.target_id"
            filterable
            size="small"
            :placeholder="assignForm.target_type === 'store' ? '选择目标门店' : '选择目标供货网络'"
            class="assign-target-select"
          >
            <el-option
              v-for="target in targetOptions"
              :key="target.id"
              :label="target.label"
              :value="target.id"
            >
              <span>{{ target.label }}</span>
              <span class="target-option-note">{{ target.network }}</span>
            </el-option>
          </el-select>
          <el-button type="primary" :loading="assigning" :disabled="!unbound.length || !selectedAccount || !assignForm.target_id" @click="assignAccount">
            确认分配
          </el-button>
        </div>
        <div v-if="assignmentSummary" class="assign-preview">
          <span><em>角色</em>{{ assignmentSummary.role }}</span>
          <span><em>目标</em>{{ assignmentSummary.target }}</span>
          <span><em>store_id</em>{{ assignmentSummary.storeId }}</span>
          <span><em>supplier_id</em>{{ assignmentSummary.supplierId }}</span>
          <span><em>网络</em>{{ assignmentSummary.network }}</span>
        </div>
        <p v-else class="assign-hint">选择账号与目标后，这里会先展示角色 / store_id / supplier_id 摘要，再二次确认。</p>
      </div>
    </section>

    <div class="network-grid">
      <article v-for="network in networks" :key="network.id" class="network-card">
        <header class="network-head">
          <div class="network-title">
            <span class="network-avatar">{{ network.name.slice(0, 1) }}</span>
            <div>
              <h3>{{ network.name }}</h3>
              <small>{{ network.contact_name }} · {{ network.phone }} · 1 个供货网络</small>
            </div>
          </div>
          <span class="status-chip">{{ network.status === 'active' ? '运营中' : network.status }}</span>
        </header>

        <div class="network-stats">
          <div>
            <span>绑定门店</span>
            <strong>{{ networkStores(network.id).length }}</strong>
          </div>
          <div>
            <span>未完成需求</span>
            <strong>{{ networkStores(network.id).reduce((sum, store) => sum + storeOpenRequests(store.id), 0) }}</strong>
          </div>
          <div>
            <span>有效邀请码</span>
            <strong>{{ networkInvites(network.id, 'store').filter((item) => item.is_valid).length + networkInvites(network.id, 'supplier').filter((item) => item.is_valid).length }}</strong>
            <small>
              ST有效{{ networkInvites(network.id, 'store').filter((item) => item.is_valid).length }}
              / SUP有效{{ networkInvites(network.id, 'supplier').filter((item) => item.is_valid).length }}
            </small>
          </div>
        </div>

        <div class="network-store-chips" aria-label="绑定门店全量列表">
          <span v-for="store in networkStores(network.id)" :key="`chip-${store.id}`">
            {{ store.name }} <small>{{ store.code }}</small>
          </span>
          <span v-if="!networkStores(network.id).length" class="empty-chip">暂无绑定门店</span>
        </div>

        <div class="code-summary">
          <div>
            <span class="mini-badge store">ST</span><b>门店码</b>
            <code>{{ activeCodes(network.id, 'store') }}</code>
            <button type="button" title="复制门店码" @click="copyCode(activeCodes(network.id, 'store'))">
              <el-icon><CopyDocument /></el-icon>
            </button>
          </div>
          <div>
            <span class="mini-badge supplier">SUP</span><b>供货商码</b>
            <code>{{ activeCodes(network.id, 'supplier') }}</code>
            <button type="button" title="复制供货商码" @click="copyCode(activeCodes(network.id, 'supplier'))">
              <el-icon><CopyDocument /></el-icon>
            </button>
          </div>
        </div>

        <div class="network-links">
          <button type="button" @click="emit('navigate', 'command-invites')">
            管理有效邀请码（{{ networkInvites(network.id, 'store').filter((item) => item.is_valid).length + networkInvites(network.id, 'supplier').filter((item) => item.is_valid).length }}） →
          </button>
          <button type="button" @click="emit('navigate', 'audit')">查看绑定 / 解绑审计 →</button>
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
      角色隔离由后端按 role + store_id / supplier_id 校验：门店超范围写入返回 403，供货商只能读取本网络门店；
      网络未完成需求合计 {{ networkOpenRequests }} 单，与全局 {{ props.dashboard?.metrics?.open_requests ?? requests.filter(isOpenSupplyRequest).length }} 单同口径（独立门店 0 单）。
    </aside>

    <el-drawer v-model="pendingOpen" title="待分配账号" size="520px" class="supply-drawer">
      <div class="pending-body">
        <div class="pending-head">
          <div>
            <strong>{{ unbound.length }} 个未绑定账号</strong>
            <p>仅展示 role=user 且未绑定企业的普通账号；家庭端账号不能直接进入企业门户。</p>
          </div>
          <el-button size="small" :loading="unboundLoading" @click="loadUnbound">
            <el-icon><Refresh /></el-icon>刷新
          </el-button>
        </div>
        <el-input
          v-model="pendingKeyword"
          clearable
          size="small"
          placeholder="搜索姓名 / 用户名 / 手机号"
          class="pending-search"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <div v-loading="unboundLoading" class="pending-list">
          <article v-for="account in filteredAccounts" :key="account.id" class="pending-row">
            <span class="account-avatar">{{ (account.display_name || account.username).slice(0, 1) }}</span>
            <div class="pending-main">
              <strong>{{ account.display_name || account.username }}</strong>
              <small>{{ account.username }} · 手机尾号 {{ phoneTail(account) }}</small>
              <span>注册 {{ formatTime(account.created_at) }} · 来源 {{ accountSource(account) }}</span>
            </div>
            <button type="button" @click="chooseAccount(account)">选择</button>
          </article>
          <p v-if="!filteredAccounts.length" class="empty-line">没有匹配的待分配账号</p>
        </div>
      </div>
    </el-drawer>
  </section>
</template>

<style scoped>
.network-panel { display: flex; flex-direction: column; gap: 12px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #6e9b83; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(22px, 1.9vw, 29px); font-weight: 760; }
.panel-head p { max-width: 780px; margin: 0; color: #6f897b; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #315d48; background: #eff8f3; font-size: 9px; font-weight: 650; }
.scope-explainer { display: grid; grid-template-columns: 0.9fr 1fr 1.46fr; gap: 8px; padding: 9px; border: 1px solid #e0ece4; border-radius: 12px; background: #fff; }
.scope-metric { padding: 8px 11px; border-radius: 9px; background: #f7fbf8; }
.scope-metric span { display: block; color: #7c9486; font-size: 8px; }
.scope-metric strong { display: block; margin: 2px 0; color: #1c4b36; font-size: 19px; font-weight: 760; }
.scope-metric small { color: #8fa497; font-size: 8.5px; line-height: 1.45; }
.scope-metric.active { background: #f0faf5; }
.scope-metric.active strong { color: #1b7656; }
.scope-metric.independent { background: #faf8f1; }
.scope-metric.independent strong { color: #8a6b2c; }
.assign-card { display: flex; align-items: stretch; justify-content: space-between; gap: 16px; padding: 13px 15px; border: 1px solid #d5eadf; border-radius: 14px; background: linear-gradient(130deg, #f6fdf9, #fffdf7); }
.assign-copy { width: 34%; min-width: 240px; }
.assign-copy strong { display: flex; align-items: center; gap: 5px; color: #245642; font-size: 12px; }
.assign-copy p { margin: 4px 0 7px; color: #748c7f; font-size: 9.5px; line-height: 1.6; }
.pending-entry { display: inline-flex; align-items: center; gap: 5px; padding: 5px 8px; border: 1px solid #cde4d7; border-radius: 7px; color: #27654d; background: #fff; font-size: 9px; font-weight: 650; cursor: pointer; }
.pending-entry b { color: #0f6f50; font-size: 11px; }
.pending-entry span { color: #8da498; font-size: 8px; font-weight: 500; }
.assign-form { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 7px; }
.assign-empty {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  padding: 7px 9px;
  border: 1px dashed #d6e6dc;
  border-radius: 8px;
  color: #6d8377;
  background: #f8fcf9;
  font-size: 8.5px;
  line-height: 1.5;
}
.selected-account { display: flex; align-items: center; gap: 8px; width: 100%; padding: 7px 9px; border: 1px solid #d9e9df; border-radius: 9px; background: #fff; text-align: left; cursor: pointer; }
.selected-account > span:nth-child(2) { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.selected-account b { color: #295843; font-size: 10px; }
.selected-account small { color: #879d90; font-size: 8px; }
.selected-account em { margin-left: auto; color: #2b7c5c; font-size: 8px; font-style: normal; font-weight: 650; }
.account-avatar { display: inline-grid; width: 30px; height: 30px; flex: 0 0 30px; place-items: center; border-radius: 9px; color: #1c6d51; background: #e6f6ed; font-size: 11px; font-weight: 760; }
.account-avatar.empty { color: #7e9b8a; background: #f1f8f4; }
.assign-target-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.type-switch { display: inline-flex; padding: 2px; border: 1px solid #d9e7de; border-radius: 7px; background: #f4faf6; }
.type-switch button { padding: 4px 8px; border: 0; border-radius: 5px; color: #5e7f6d; background: transparent; font-size: 8.5px; font-weight: 650; cursor: pointer; }
.type-switch button.active { color: #fff; background: #1b6f53; }
.assign-target-select { width: 210px; }
.target-option-note { float: right; color: #93a79a; font-size: 9px; }
.assign-preview { display: flex; flex-wrap: wrap; gap: 4px 10px; padding: 6px 8px; border: 1px dashed #cfe3d6; border-radius: 7px; background: #fbfefc; }
.assign-preview span { color: #3b624e; font-size: 8.5px; }
.assign-preview em { margin-right: 4px; color: #8a9f92; font-style: normal; }
.assign-hint { margin: 0; color: #9aa99f; font-size: 8px; }
.network-grid { display: flex; flex-direction: column; gap: 12px; }
.network-card { padding: 15px; border: 1px solid #dceae0; border-radius: 15px; background: #fff; box-shadow: 0 9px 20px rgba(22, 77, 57, 0.045); }
.network-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.network-title { display: flex; align-items: center; gap: 9px; }
.network-avatar { display: inline-grid; width: 38px; height: 38px; place-items: center; border-radius: 11px; color: #1c6d51; background: #e6f6ed; font-size: 14px; font-weight: 760; }
.network-title h3 { margin: 0; color: #1d4734; font-size: 15px; font-weight: 720; }
.network-title small { color: #859b8e; font-size: 8px; }
.status-chip { padding: 2px 7px; border-radius: 999px; color: #1f7b59; background: #e2f6ec; font-size: 8px; font-weight: 650; }
.network-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 11px 0 9px; }
.network-stats div { padding: 9px 11px; border-radius: 10px; background: #f7fbf8; }
.network-stats span { display: block; color: #668172; font-size: 8px; }
.network-stats strong { display: block; margin-top: 3px; color: #1c4b36; font-size: 18px; font-weight: 750; }
.network-stats small { display: block; margin-top: 2px; color: #81988a; font-size: 7.5px; line-height: 1.4; }
.network-store-chips { display: flex; flex-wrap: wrap; gap: 4px; margin: 0 0 8px; }
.network-store-chips span { padding: 2px 6px; border: 1px solid #dcebe2; border-radius: 999px; color: #335e49; background: #f5fbf7; font-size: 8px; }
.network-store-chips small { color: #8aa093; font-size: 7.5px; }
.network-store-chips .empty-chip { color: #8a9d91; border-style: dashed; }
.code-summary { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-bottom: 8px; }
.code-summary > div { display: flex; align-items: center; gap: 6px; padding: 7px 9px; border: 1px dashed #dfeae3; border-radius: 8px; background: #fbfdfb; }
.mini-badge { padding: 2px 5px; border-radius: 5px; font-size: 8px; font-weight: 800; }
.mini-badge.store { color: #8a641c; background: #fff0ce; }
.mini-badge.supplier { color: #1d5b7c; background: #e3f2fa; }
.code-summary b { color: #4c6c58; font-size: 8px; }
.code-summary code { margin-left: auto; color: #1b6f53; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 9px; }
.code-summary button { display: inline-grid; width: 19px; height: 19px; place-items: center; border: 1px solid #dce9e1; border-radius: 4px; color: #5b806c; background: #fff; cursor: pointer; }
.network-links { display: flex; gap: 12px; margin: 1px 0 9px; }
.network-links button { border: 0; padding: 0; color: #267b5b; background: transparent; font-size: 8.5px; font-weight: 650; cursor: pointer; }
.store-table { border: 1px solid #e6efe9; border-radius: 9px; overflow: hidden; }
.store-table-head, .store-table-row { display: grid; grid-template-columns: 1.3fr 0.8fr 0.6fr 0.7fr 0.7fr; gap: 8px; align-items: center; padding: 7px 10px; font-size: 9px; }
.store-table-head { color: #789186; background: #f4fbF7; font-size: 8px; font-weight: 650; }
.store-table-row { border-top: 1px solid #f0f5f2; color: #5f7a6b; }
.store-name { display: flex; flex-direction: column; gap: 1px; }
.store-name b { color: #2d533f; font-size: 9px; }
.store-name small { color: #95a99c; font-size: 7px; }
.bound-chip { color: #1f7b59; font-size: 8px; }
.unbind-btn { justify-self: start; padding: 3px 7px; border: 1px solid #efd4ca; border-radius: 5px; color: #aa4935; background: #fff; font-size: 8px; cursor: pointer; }
.unbind-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.empty-line { padding: 13px; color: #9bada2; font-size: 9px; text-align: center; }
.network-note { display: flex; align-items: center; gap: 6px; padding: 9px 11px; border-radius: 9px; color: #6f8778; background: #f5faf7; font-size: 9px; line-height: 1.55; }
.pending-body { display: flex; flex-direction: column; gap: 10px; }
.pending-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.pending-head strong { color: #1f503a; font-size: 12px; }
.pending-head p { margin: 3px 0 0; color: #82978b; font-size: 9px; line-height: 1.55; }
.pending-search { width: 100%; }
.pending-list { display: flex; flex-direction: column; gap: 7px; }
.pending-row { display: flex; align-items: center; gap: 9px; padding: 9px; border: 1px solid #e3eee7; border-radius: 10px; background: #fbfdfb; }
.pending-main { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.pending-main strong { color: #2b573f; font-size: 10px; }
.pending-main small { color: #7f9588; font-size: 8.5px; }
.pending-main span { color: #94a79b; font-size: 8px; }
.pending-row > button { padding: 4px 9px; border: 1px solid #bddcc9; border-radius: 6px; color: #1f7051; background: #fff; font-size: 8px; font-weight: 650; cursor: pointer; }

@media (max-width: 1100px) {
  .assign-card { flex-direction: column; }
  .assign-copy { width: 100%; }
}

@media (max-width: 760px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .scope-explainer { grid-template-columns: 1fr; }
  .assign-target-row { align-items: stretch; }
  .assign-target-select { width: 100%; }
  .code-summary { grid-template-columns: 1fr; }
  .store-table-head { display: none; }
  .store-table-row { grid-template-columns: 1fr 1fr; }
}
</style>
