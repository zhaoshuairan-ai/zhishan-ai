<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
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

const scope = { role: 'admin' as const }
const invites = ref<SupplyInvite[]>([])
const loadingInvites = ref(false)
const activeTab = ref<'all' | 'store' | 'supplier'>('all')
const statusFilter = ref<'all' | 'active' | 'revoked'>('all')
const keyword = ref('')
const createOpen = ref(false)
const creating = ref(false)
const actionId = ref<number | null>(null)
const recordOpen = ref(false)
const viewing = ref<SupplyInvite | null>(null)

const form = reactive({
  code_type: 'store' as 'store' | 'supplier',
  supplier_id: null as number | null,
  label: '',
  expires_days: 7,
  single_use: false,
  max_uses: 10,
})

const networks = computed(() => props.dashboard?.supplier_options || [])
const activeNetworkName = computed(
  () =>
    props.dashboard?.scope?.supplier_name ||
    networks.value[0]?.name ||
    '华北优鲜供应链',
)

const typeCounts = computed(() => ({
  all: invites.value.length,
  store: invites.value.filter((item) => item.code_type === 'store').length,
  supplier: invites.value.filter((item) => item.code_type === 'supplier').length,
}))

const summary = computed(() => {
  const store = invites.value.filter((item) => item.code_type === 'store')
  const supplier = invites.value.filter((item) => item.code_type === 'supplier')
  return {
    total: invites.value.length,
    store: typeCounts.value.store,
    storeActive: store.filter((item) => item.is_valid).length,
    storeRevoked: store.filter((item) => item.status === 'revoked').length,
    supplier: typeCounts.value.supplier,
    supplierActive: supplier.filter((item) => item.is_valid).length,
    active: invites.value.filter((item) => item.is_valid).length,
    revoked: invites.value.filter((item) => item.status === 'revoked').length,
  }
})

const filtered = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  return invites.value
    .filter((item) => activeTab.value === 'all' || item.code_type === activeTab.value)
    .filter((item) => {
      if (statusFilter.value === 'all') return true
      if (statusFilter.value === 'active') return item.status !== 'revoked' && item.is_valid
      return item.status === 'revoked'
    })
    .filter((item) => {
      if (!query) return true
      return [item.code, item.label, item.network_name, item.status_label]
        .join(' ')
        .toLowerCase()
        .includes(query)
    })
    .sort((a, b) => {
      const aRevoked = a.status === 'revoked' ? 1 : 0
      const bRevoked = b.status === 'revoked' ? 1 : 0
      return aRevoked - bRevoked || b.id - a.id
    })
})

const storeInvites = computed(() => filtered.value.filter((item) => item.code_type === 'store'))
const supplierInvites = computed(() => filtered.value.filter((item) => item.code_type === 'supplier'))
const hasValidStoreInvite = computed(() =>
  invites.value.some((item) => item.code_type === 'store' && item.is_valid),
)

function typeLabel(type: 'store' | 'supplier'): string {
  return type === 'store' ? '门店邀请码' : '供货商邀请码'
}

function typeTarget(type: 'store' | 'supplier'): string {
  return type === 'store'
    ? '绑定一个门店；门店账号登录后只能看到本店数据'
    : '绑定一个供货网络；供货账号登录后只能看到该网络门店'
}

function inviteTarget(invite: SupplyInvite | null): string {
  if (!invite) return '—'
  return (
    invite.binding_target_label ||
    invite.binding_target ||
    (invite.code_type === 'store' ? '待绑定门店' : invite.network_name || '待绑定供货网络')
  )
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function statusText(invite: SupplyInvite): string {
  if (invite.status === 'revoked') return '已作废'
  if (invite.is_expired) return '已过期'
  if (!invite.is_valid) return '余量用尽'
  return '有效'
}

function loadInvites(): Promise<void> {
  loadingInvites.value = true
  return supplyApi
    .invites({}, scope)
    .then((result) => {
      invites.value = result.items
    })
    .catch((error) => {
      ElMessage.error(error instanceof Error ? error.message : '邀请码加载失败')
    })
    .finally(() => {
      loadingInvites.value = false
    })
}

function openCreate(type: 'store' | 'supplier'): void {
  form.code_type = type
  form.supplier_id = props.dashboard?.scope?.supplier_id || networks.value[0]?.id || null
  form.label = type === 'store' ? '门店协同码' : '供货网络接入码'
  form.expires_days = 7
  form.single_use = false
  form.max_uses = type === 'store' ? 10 : 5
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  if (!form.supplier_id) {
    ElMessage.warning('请选择邀请码所属供货网络')
    return
  }
  if (!form.single_use && (!form.max_uses || form.max_uses < 1)) {
    ElMessage.warning('使用上限至少为 1')
    return
  }
  creating.value = true
  try {
    await supplyApi.createInvite(
      {
        code_type: form.code_type,
        supplier_id: form.supplier_id,
        label: form.label.trim() || typeLabel(form.code_type),
        expires_days: form.expires_days,
        single_use: form.single_use,
        max_uses: form.single_use ? 1 : form.max_uses,
      },
      scope,
    )
    ElMessage.success(`${typeLabel(form.code_type)}已生成，绑定目标不会因备注改变`)
    createOpen.value = false
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '生成邀请码失败')
  } finally {
    creating.value = false
  }
}

async function copyCode(invite: SupplyInvite): Promise<void> {
  try {
    await navigator.clipboard.writeText(invite.code)
    if (invite.status === 'revoked') {
      ElMessage.info(`已复制 ${invite.code}，仅供记录查看，不能用于绑定`)
    } else {
      ElMessage.success(`已复制 ${invite.code}`)
    }
  } catch {
    ElMessage.info(`请手动复制：${invite.code}`)
  }
}

function openRecord(invite: SupplyInvite): void {
  viewing.value = invite
  recordOpen.value = true
}

async function resetInvite(invite: SupplyInvite, reset: 'expiry' | 'uses'): Promise<void> {
  if (invite.status === 'revoked') return
  const copy =
    reset === 'expiry'
      ? `将 ${invite.code} 的有效期重置为 7 天；邀请码不更换，已绑定门店/网络与已用次数均保留。`
      : `将 ${invite.code} 的使用余量重置为 ${invite.max_uses} 次；邀请码不更换，已绑定关系与历史审计均保留。`
  try {
    await ElMessageBox.confirm(copy, reset === 'expiry' ? '重置有效期' : '重置使用余量', {
      confirmButtonText: '确认重置',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  actionId.value = invite.id
  try {
    await supplyApi.refreshInvite(invite.id, scope, reset)
    ElMessage.success(reset === 'expiry' ? '有效期已重置' : '使用余量已重置')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '重置失败')
  } finally {
    actionId.value = null
  }
}

async function revokeInvite(invite: SupplyInvite): Promise<void> {
  if (invite.status === 'revoked') return
  try {
    await ElMessageBox.confirm(
      `作废 ${invite.code} 后，该码不能再用于新绑定；已绑定门店/网络、历史订单、库存与审计记录均保留。操作会写入审计日志，是否继续？`,
      '作废邀请码（不可恢复）',
      {
        confirmButtonText: '确认作废',
        cancelButtonText: '取消',
        type: 'error',
        distinguishCancelAndClose: true,
      },
    )
  } catch {
    return
  }
  actionId.value = invite.id
  try {
    await supplyApi.revokeInvite(invite.id, scope)
    ElMessage.success('邀请码已作废；已绑定关系与历史审计保留')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '作废失败')
  } finally {
    actionId.value = null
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
</script>

<template>
  <section id="supply-command-invites" class="invite-manager">
    <header class="panel-head">
      <div>
        <span class="kicker">INVITE CONTROL · 双邀请码独立管理</span>
        <h2>门店 / 供货商双邀请码</h2>
        <p>
          ST 码只绑定门店，SUP 码只绑定供货网络，类型混用会被后端拒绝并写审计。总部可集中签发，
          供货商 Owner 也可在自己的「门店协同」管理单店邀请。
        </p>
      </div>
      <div class="head-actions">
        <el-button :loading="loadingInvites" @click="loadInvites">
          <el-icon><Refresh /></el-icon>刷新数据
        </el-button>
        <el-button @click="openCreate('store')"><el-icon><Shop /></el-icon>生成门店码</el-button>
        <el-button type="primary" @click="openCreate('supplier')">
          <el-icon><Connection /></el-icon>生成供货商码
        </el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card"><span>全部邀请码</span><strong>{{ summary.total }}</strong><small>ST + SUP，含已作废</small></article>
      <article class="summary-card store"><span>门店邀请码 ST</span><strong>{{ summary.store }}</strong><small>ST 有效 {{ summary.storeActive }} · 已作废 {{ summary.storeRevoked }}</small></article>
      <article class="summary-card supplier"><span>供货商邀请码 SUP</span><strong>{{ summary.supplier }}</strong><small>SUP 有效 {{ summary.supplierActive }} · 与 ST 分开统计</small></article>
      <article class="summary-card active"><span>全部有效 / 作废</span><strong>{{ summary.active }} / {{ summary.revoked }}</strong><small>含 ST 与 SUP；同一数据源</small></article>
    </div>

    <div class="filter-bar">
      <div class="tabs">
        <button type="button" :class="{ active: activeTab === 'all' }" @click="activeTab = 'all'">
          全部 <em>{{ typeCounts.all }}</em>
        </button>
        <button type="button" :class="{ active: activeTab === 'store' }" @click="activeTab = 'store'">
          ST 门店码 <em>{{ typeCounts.store }}</em>
        </button>
        <button type="button" :class="{ active: activeTab === 'supplier' }" @click="activeTab = 'supplier'">
          SUP 供货商码 <em>{{ typeCounts.supplier }}</em>
        </button>
      </div>
      <div class="filter-right">
        <el-input
          v-model="keyword"
          clearable
          size="small"
          class="invite-search"
          placeholder="搜索邀请码 / 备注 / 网络"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <div class="status-filter">
          <button type="button" :class="{ active: statusFilter === 'all' }" @click="statusFilter = 'all'">全部状态</button>
          <button type="button" :class="{ active: statusFilter === 'active' }" @click="statusFilter = 'active'">有效</button>
          <button type="button" :class="{ active: statusFilter === 'revoked' }" @click="statusFilter = 'revoked'">已作废</button>
        </div>
      </div>
    </div>

    <div v-if="loadingInvites && !invites.length" class="skeleton"><el-skeleton :rows="5" animated /></div>

    <div v-else class="invite-groups">
      <section v-if="activeTab !== 'supplier'" class="invite-group">
        <header class="group-head">
          <div>
            <span class="group-badge store">ST</span>
            <h3>门店邀请码</h3>
            <small>ST-XXXX · 只能绑定门店 · 核销后展示真实绑定门店</small>
          </div>
          <button type="button" class="link-btn" @click="openCreate('store')">+ 生成门店码</button>
        </header>
        <div v-if="!hasValidStoreInvite" class="invite-empty-state">
          <strong>当前暂无有效 ST 门店码</strong>
          <p>已作废码不可恢复、不可重置、不可刷新；请点击「+ 生成门店码」新建。</p>
          <button type="button" @click="openCreate('store')">+ 生成门店码</button>
        </div>
        <div class="invite-grid">
          <article
            v-for="invite in storeInvites"
            :key="invite.id"
            class="invite-card"
            :class="{ revoked: invite.status === 'revoked' }"
          >
            <div class="card-top">
              <span class="type-chip store">门店码</span>
              <span class="status-chip" :class="{ valid: invite.is_valid, expired: invite.is_expired && invite.status !== 'revoked' }">
                {{ statusText(invite) }}
              </span>
            </div>
            <div class="code-line">
              <strong>{{ invite.code }}</strong>
              <button
                type="button"
                class="icon-btn"
                title="复制邀请码（已作废码仅供记录查看）"
                @click="copyCode(invite)"
              >
                <el-icon><CopyDocument /></el-icon>
              </button>
            </div>
            <p class="label-line">
              {{ invite.label || '未命名邀请码' }} · {{ invite.network_name }}
            </p>
            <dl class="meta-list">
              <div><dt>绑定目标</dt><dd>{{ inviteTarget(invite) }}</dd></div>
              <div><dt>剩余时间</dt><dd :class="{ 'danger-text': invite.status === 'revoked' }">{{ invite.status === 'revoked' ? '已失效' : invite.remaining_time_label }}</dd></div>
              <div>
                <dt>使用次数</dt>
                <dd>
                  {{ invite.usage_label }}
                  <span v-if="invite.remaining_uses !== null">（余 {{ invite.remaining_uses }}）</span>
                </dd>
              </div>
              <div><dt>最近使用</dt><dd>{{ formatTime(invite.last_used_at) }}</dd></div>
              <div v-if="invite.status === 'revoked'"><dt>作废时间</dt><dd class="danger-text">{{ formatTime(invite.revoked_at) }}</dd></div>
            </dl>
            <div class="card-actions">
              <template v-if="invite.status === 'revoked'">
                <button type="button" class="record-btn" @click="openRecord(invite)">查看记录</button>
                <span class="revoked-hint">已作废，不可恢复、不可重置、不可刷新</span>
              </template>
              <template v-else>
                <button type="button" :disabled="actionId === invite.id" @click="resetInvite(invite, 'expiry')">重置有效期</button>
                <button type="button" :disabled="actionId === invite.id" @click="resetInvite(invite, 'uses')">重置余量</button>
                <button
                  type="button"
                  class="danger"
                  :disabled="actionId === invite.id"
                  @click="revokeInvite(invite)"
                >
                  作废
                </button>
              </template>
            </div>
          </article>
          <p v-if="!storeInvites.length" class="empty-line">当前筛选下暂无门店邀请码</p>
        </div>
      </section>

      <section v-if="activeTab !== 'store'" class="invite-group">
        <header class="group-head">
          <div>
            <span class="group-badge supplier">SUP</span>
            <h3>供货商邀请码</h3>
            <small>SUP-XXXX · 只能绑定供货网络 · 当前网络：{{ activeNetworkName }}</small>
          </div>
          <button type="button" class="link-btn" @click="openCreate('supplier')">+ 生成供货商码</button>
        </header>
        <div class="invite-grid">
          <article
            v-for="invite in supplierInvites"
            :key="invite.id"
            class="invite-card supplier"
            :class="{ revoked: invite.status === 'revoked' }"
          >
            <div class="card-top">
              <span class="type-chip supplier">供货商码</span>
              <span class="status-chip" :class="{ valid: invite.is_valid, expired: invite.is_expired && invite.status !== 'revoked' }">
                {{ statusText(invite) }}
              </span>
            </div>
            <div class="code-line">
              <strong>{{ invite.code }}</strong>
              <button
                type="button"
                class="icon-btn"
                title="复制邀请码（已作废码仅供记录查看）"
                @click="copyCode(invite)"
              >
                <el-icon><CopyDocument /></el-icon>
              </button>
            </div>
            <p class="label-line">
              {{ invite.label || '未命名邀请码' }} · {{ invite.network_name }}
            </p>
            <dl class="meta-list">
              <div><dt>绑定目标</dt><dd>{{ inviteTarget(invite) }}</dd></div>
              <div><dt>剩余时间</dt><dd :class="{ 'danger-text': invite.status === 'revoked' }">{{ invite.status === 'revoked' ? '已失效' : invite.remaining_time_label }}</dd></div>
              <div>
                <dt>使用次数</dt>
                <dd>
                  {{ invite.usage_label }}
                  <span v-if="invite.remaining_uses !== null">（余 {{ invite.remaining_uses }}）</span>
                </dd>
              </div>
              <div><dt>最近使用</dt><dd>{{ formatTime(invite.last_used_at) }}</dd></div>
              <div v-if="invite.status === 'revoked'"><dt>作废时间</dt><dd class="danger-text">{{ formatTime(invite.revoked_at) }}</dd></div>
            </dl>
            <div class="card-actions">
              <template v-if="invite.status === 'revoked'">
                <button type="button" class="record-btn" @click="openRecord(invite)">查看记录</button>
                <span class="revoked-hint">已作废，不可恢复、不可重置、不可刷新</span>
              </template>
              <template v-else>
                <button type="button" :disabled="actionId === invite.id" @click="resetInvite(invite, 'expiry')">重置有效期</button>
                <button type="button" :disabled="actionId === invite.id" @click="resetInvite(invite, 'uses')">重置余量</button>
                <button
                  type="button"
                  class="danger"
                  :disabled="actionId === invite.id"
                  @click="revokeInvite(invite)"
                >
                  作废
                </button>
              </template>
            </div>
          </article>
          <p v-if="!supplierInvites.length" class="empty-line">当前筛选下暂无供货商邀请码</p>
        </div>
      </section>
    </div>

    <el-dialog v-model="createOpen" width="580px" class="supply-dialog" :close-on-click-modal="false">
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><Ticket /></el-icon></span>
          <div><h3>生成{{ typeLabel(form.code_type) }}</h3><p>类型、网络、有效期与使用规则均写入审计</p></div>
        </div>
      </template>
      <el-form label-position="top">
        <el-form-item label="邀请码类型">
          <el-radio-group v-model="form.code_type">
            <el-radio-button value="store">门店 ST-XXXX</el-radio-button>
            <el-radio-button value="supplier">供货商 SUP-XXXX</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <div class="target-preview">
          <span>绑定目标</span>
          <strong>{{ typeTarget(form.code_type) }}</strong>
        </div>
        <el-form-item label="所属供货网络" required>
          <el-select v-model="form.supplier_id" placeholder="选择网络" style="width: 100%">
            <el-option
              v-for="network in networks"
              :key="network.id"
              :label="`${network.name} · ${network.bound_store_count} 家门店`"
              :value="network.id"
            />
          </el-select>
          <span class="field-hint">当前演示固定为「{{ activeNetworkName }}」；邀请码不会跨网络生效。</span>
        </el-form-item>
        <el-form-item label="用途备注（仅便于识别，不改变绑定目标）">
          <el-input v-model="form.label" maxlength="100" placeholder="如 城东店补位 / 国赛演示" />
        </el-form-item>
        <div class="form-grid">
          <el-form-item label="有效期（天）">
            <el-input-number v-model="form.expires_days" :min="1" :max="90" style="width: 100%" />
          </el-form-item>
          <el-form-item label="使用次数上限">
            <el-input-number v-model="form.max_uses" :min="1" :max="999" :disabled="form.single_use" style="width: 100%" />
          </el-form-item>
        </div>
        <el-form-item label="一次性邀请码">
          <el-switch v-model="form.single_use" active-text="使用一次后自动失效" />
        </el-form-item>
        <p class="dialog-note">
          生成后可在卡片中分别「重置有效期 / 重置余量」；重置不换码，已绑定关系与历史审计均保留。
        </p>
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">生成邀请码</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="recordOpen" title="邀请码记录" size="420px" class="supply-drawer">
      <div v-if="viewing" class="record-body">
        <div class="record-code">
          <span>{{ typeLabel(viewing.code_type) }}</span>
          <strong>{{ viewing.code }}</strong>
          <em :class="{ revoked: viewing.status === 'revoked' }">{{ statusText(viewing) }}</em>
        </div>
        <dl class="record-list">
          <div><dt>所属网络</dt><dd>{{ viewing.network_name }}</dd></div>
          <div><dt>用途备注</dt><dd>{{ viewing.label || '—' }}</dd></div>
          <div><dt>绑定目标</dt><dd>{{ inviteTarget(viewing) }}</dd></div>
          <div><dt>有效期</dt><dd :class="{ 'danger-text': viewing.status === 'revoked' }">{{ viewing.status === 'revoked' ? '已失效' : viewing.remaining_time_label }}</dd></div>
          <div><dt>使用情况</dt><dd>{{ viewing.usage_label }}</dd></div>
          <div><dt>使用方式</dt><dd>{{ viewing.single_use ? '一次性' : '可多次' }}</dd></div>
          <div><dt>最近使用</dt><dd>{{ formatTime(viewing.last_used_at) }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ formatTime(viewing.created_at) }}</dd></div>
          <div v-if="viewing.revoked_at"><dt>作废时间</dt><dd>{{ formatTime(viewing.revoked_at) }}</dd></div>
        </dl>
        <div class="record-tip">
          已作废邀请码仅保留查看与审计追溯，不能复制、重置或恢复；如需继续邀请，请生成新码。
        </div>
      </div>
    </el-drawer>
  </section>
</template>

<style scoped>
.invite-manager { display: flex; flex-direction: column; gap: 12px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #6e9b83; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(22px, 1.9vw, 29px); font-weight: 760; }
.panel-head p { max-width: 780px; margin: 0; color: #6f897b; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.summary-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; }
.summary-card { padding: 11px 13px; border: 1px solid #e1ece5; border-radius: 12px; background: #fff; }
.summary-card span { color: #668172; font-size: 9px; }
.summary-card strong { display: block; margin: 4px 0 1px; color: #173f2f; font-size: 23px; font-weight: 760; }
.summary-card small { color: #8fa497; font-size: 8px; }
.summary-card.store { border-color: #e7dcc0; background: #fffcf4; }
.summary-card.supplier { border-color: #cfe3f4; background: #f6fbff; }
.summary-card.active { border-color: #cfe9dc; background: #f7fcf9; }
.filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 10px; border: 1px solid #e1ece5; border-radius: 11px; background: #fff; }
.tabs, .status-filter { display: flex; gap: 4px; flex-wrap: wrap; }
.tabs button, .status-filter button { padding: 5px 9px; border: 0; border-radius: 7px; color: #526f5f; background: transparent; font-size: 9px; font-weight: 650; cursor: pointer; }
.tabs button em { margin-left: 3px; font-style: normal; font-size: 8px; opacity: 0.72; }
.tabs button.active { color: #fff; background: #1b6f53; }
.status-filter button.active { color: #1b6f53; background: #eaf7f0; }
.filter-right { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.invite-search { width: 210px; }
.invite-groups { display: flex; flex-direction: column; gap: 13px; }
.invite-group { padding: 13px; border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; }
.group-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 9px; }
.group-head > div { display: flex; align-items: center; gap: 7px; }
.group-badge { display: inline-grid; width: 30px; height: 30px; place-items: center; border-radius: 9px; font-size: 9px; font-weight: 800; }
.group-badge.store { color: #8a641c; background: #fff0ce; }
.group-badge.supplier { color: #1d5b7c; background: #e3f2fa; }
.group-head h3 { margin: 0; color: #1d4734; font-size: 13px; font-weight: 720; }
.group-head small { color: #879c8e; font-size: 8px; }
.link-btn { padding: 0; border: 0; color: #1c7557; background: transparent; font-size: 9px; font-weight: 700; cursor: pointer; }
.invite-empty-state { margin-bottom: 9px; padding: 10px 12px; border: 1px dashed #e5cf9f; border-radius: 9px; background: #fffcf5; text-align: center; }
.invite-empty-state strong { display: block; color: #7e5c21; font-size: 10px; }
.invite-empty-state p { margin: 3px 0 7px; color: #9b8256; font-size: 8.5px; line-height: 1.55; }
.invite-empty-state button { padding: 5px 10px; border: 0; border-radius: 6px; color: #fff; background: #1b6f53; font-size: 8.5px; font-weight: 700; cursor: pointer; }
.invite-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.invite-card { padding: 12px; border: 1px solid #e5eee8; border-radius: 12px; background: #fbfdfb; }
.invite-card.supplier { background: #fafdff; }
.invite-card.revoked { opacity: 0.74; background: #f8faf8; border-style: dashed; }
.card-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.type-chip, .status-chip { padding: 2px 6px; border-radius: 999px; font-size: 8px; font-weight: 650; }
.type-chip.store { color: #8a641c; background: #fff0ce; }
.type-chip.supplier { color: #1d5b7c; background: #e3f2fa; }
.status-chip { color: #b0543d; background: #fff0eb; }
.status-chip.valid { color: #1f7b59; background: #e2f6ec; }
.status-chip.expired { color: #a15d1b; background: #fff2da; }
.code-line { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin: 9px 0 3px; }
.code-line strong { color: #1a4733; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 18px; font-weight: 780; letter-spacing: 0.05em; }
.invite-card.revoked .code-line strong { color: #6f8075; text-decoration: line-through; text-decoration-color: #b8c7bd; }
.icon-btn { display: inline-grid; width: 24px; height: 24px; place-items: center; border: 1px solid #dceae0; border-radius: 6px; color: #4c7d65; background: #fff; cursor: pointer; }
.label-line { margin: 0 0 8px; color: #879c8e; font-size: 8px; }
.meta-list { margin: 0; padding-top: 7px; border-top: 1px dashed #e6efe9; }
.meta-list div { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; font-size: 8px; }
.meta-list dt { color: #879c8e; }
.meta-list dd { margin: 0; color: #3c5c49; text-align: right; }
.danger-text { color: #aa4935 !important; }
.card-actions { display: flex; align-items: center; gap: 4px; margin-top: 8px; padding-top: 8px; border-top: 1px dashed #e6efe9; flex-wrap: wrap; }
.card-actions button { flex: 1 1 auto; padding: 5px 6px; border: 1px solid #d5e7dc; border-radius: 6px; color: #2e6b53; background: #fff; font-size: 8px; font-weight: 650; cursor: pointer; white-space: nowrap; }
.card-actions button.danger { color: #aa4935; border-color: #f0d4cb; background: #fffdfc; }
.card-actions button.record-btn { flex: 0 0 auto; border-color: #c9d9cf; color: #506c5d; background: #fff; }
.card-actions button:disabled { cursor: not-allowed; opacity: 0.45; }
.revoked-hint { color: #93a79a; font-size: 8px; }
.empty-line { grid-column: 1 / -1; padding: 18px; color: #9bada2; font-size: 9px; text-align: center; }
.skeleton { padding: 18px; border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 10px; }
.dialog-heading { display: flex; align-items: center; gap: 10px; }
.dialog-icon { display: inline-grid; width: 36px; height: 36px; place-items: center; border-radius: 10px; color: #1d5b7c; background: #e3f2fa; }
.dialog-heading h3 { margin: 0; color: #1d4734; font-size: 14px; }
.dialog-heading p { margin: 2px 0 0; color: #91a598; font-size: 8px; }
.target-preview { display: flex; align-items: center; gap: 8px; margin: -2px 0 14px; padding: 7px 9px; border: 1px dashed #cfe3d6; border-radius: 8px; background: #f7fcf9; }
.target-preview span { color: #7c9486; font-size: 9px; }
.target-preview strong { color: #245b43; font-size: 9.5px; font-weight: 650; }
.field-hint { display: block; margin-top: 4px; color: #8aa093; font-size: 8.5px; line-height: 1.5; }
.dialog-note { margin: 0; padding: 8px 10px; border-radius: 8px; color: #7a725a; background: #fcf8ee; font-size: 9px; line-height: 1.55; }
.record-body { display: flex; flex-direction: column; gap: 14px; }
.record-code { display: flex; flex-direction: column; gap: 5px; padding: 14px; border: 1px solid #dcebe1; border-radius: 12px; background: #f7fcf9; }
.record-code > span { color: #718e7e; font-size: 9px; }
.record-code strong { color: #174d37; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 24px; letter-spacing: 0.05em; }
.record-code em { width: fit-content; padding: 2px 7px; border-radius: 999px; color: #1f7b59; background: #e2f6ec; font-size: 8px; font-style: normal; font-weight: 700; }
.record-code em.revoked { color: #9e4a35; background: #fff0eb; }
.record-list { display: flex; flex-direction: column; gap: 1px; margin: 0; }
.record-list div { display: flex; justify-content: space-between; gap: 14px; padding: 8px 0; border-bottom: 1px dashed #e8f0ea; }
.record-list dt { color: #859b8d; font-size: 9px; }
.record-list dd { margin: 0; color: #315442; font-size: 9.5px; text-align: right; }
.record-tip { padding: 9px 10px; border-radius: 8px; color: #876d43; background: #fcf6e8; font-size: 9px; line-height: 1.55; }

@media (max-width: 1100px) {
  .invite-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 780px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid, .invite-grid { grid-template-columns: 1fr; }
  .form-grid { grid-template-columns: 1fr; }
  .invite-search { width: 100%; }
  .filter-right { width: 100%; }
  .filter-right .status-filter { width: 100%; }
}
</style>
