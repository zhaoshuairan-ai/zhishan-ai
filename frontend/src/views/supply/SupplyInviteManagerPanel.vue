<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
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
const createOpen = ref(false)
const creating = ref(false)
const actionId = ref<number | null>(null)

const form = reactive({
  code_type: 'store' as 'store' | 'supplier',
  supplier_id: null as number | null,
  label: '',
  expires_days: 7,
  single_use: false,
  max_uses: 10,
})

const networks = computed(() => props.dashboard?.supplier_options || [])

const filtered = computed(() =>
  invites.value
    .filter((item) => activeTab.value === 'all' || item.code_type === activeTab.value)
    .filter((item) => {
      if (statusFilter.value === 'all') return true
      if (statusFilter.value === 'active') return item.is_valid
      return item.status === 'revoked'
    }),
)

const summary = computed(() => ({
  total: invites.value.length,
  store: invites.value.filter((item) => item.code_type === 'store').length,
  supplier: invites.value.filter((item) => item.code_type === 'supplier').length,
  active: invites.value.filter((item) => item.is_valid).length,
}))

const storeInvites = computed(() => filtered.value.filter((item) => item.code_type === 'store'))
const supplierInvites = computed(() => filtered.value.filter((item) => item.code_type === 'supplier'))

async function loadInvites(): Promise<void> {
  loadingInvites.value = true
  try {
    const result = await supplyApi.invites({}, scope)
    invites.value = result.items
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '邀请码加载失败')
  } finally {
    loadingInvites.value = false
  }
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
        label: form.label.trim(),
        expires_days: form.expires_days,
        single_use: form.single_use,
        max_uses: form.single_use ? 1 : form.max_uses,
      },
      scope,
    )
    ElMessage.success('邀请码已生成')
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
    ElMessage.success(`已复制 ${invite.code}`)
  } catch {
    ElMessage.info(`请手动复制：${invite.code}`)
  }
}

async function refreshInvite(invite: SupplyInvite): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `刷新后旧码 ${invite.code} 立即失效，并重新计算有效期与使用次数。`,
      '刷新邀请码',
      { confirmButtonText: '刷新', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = invite.id
  try {
    await supplyApi.refreshInvite(invite.id, scope)
    ElMessage.success('邀请码已刷新')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '刷新失败')
  } finally {
    actionId.value = null
  }
}

async function revokeInvite(invite: SupplyInvite): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `作废后 ${invite.code} 将无法再用于绑定，是否继续？`,
      '作废邀请码',
      { confirmButtonText: '确认作废', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = invite.id
  try {
    await supplyApi.revokeInvite(invite.id, scope)
    ElMessage.success('邀请码已作废')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '作废失败')
  } finally {
    actionId.value = null
  }
}

function typeLabel(type: 'store' | 'supplier'): string {
  return type === 'store' ? '门店邀请码' : '供货商邀请码'
}

function copyBlock(invite: SupplyInvite): void {
  void copyCode(invite)
}

onMounted(loadInvites)
</script>

<template>
  <section id="supply-command-invites" class="invite-manager">
    <header class="panel-head">
      <div>
        <span class="kicker">INVITE CONTROL · 双邀请码独立管理</span>
        <h2>门店 / 供货商双邀请码</h2>
        <p>
          这里是可选总部 / 连锁模式：供货商 Owner 也可在自己的「门店协同」生成 ST；
          SUP 由平台 / 总部签发。ST 只绑定门店，SUP 只绑定供货网络，类型混用会被后端拒绝并写审计。
        </p>
      </div>
      <div class="head-actions">
        <el-button :loading="loadingInvites" @click="loadInvites">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button @click="openCreate('store')"><el-icon><Shop /></el-icon>生成门店码</el-button>
        <el-button type="primary" @click="openCreate('supplier')">
          <el-icon><Connection /></el-icon>生成供货商码
        </el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card"><span>全部邀请码</span><strong>{{ summary.total }}</strong><small>独立类型与状态</small></article>
      <article class="summary-card store"><span>门店邀请码 ST</span><strong>{{ summary.store }}</strong><small>绑定单个门店</small></article>
      <article class="summary-card supplier"><span>供货商邀请码 SUP</span><strong>{{ summary.supplier }}</strong><small>绑定供货网络</small></article>
      <article class="summary-card active"><span>当前有效</span><strong>{{ summary.active }}</strong><small>未作废/未过期/有余量</small></article>
    </div>

    <div class="filter-bar">
      <div class="tabs">
        <button type="button" :class="{ active: activeTab === 'all' }" @click="activeTab = 'all'">全部</button>
        <button type="button" :class="{ active: activeTab === 'store' }" @click="activeTab = 'store'">门店码 ST-XXXX</button>
        <button type="button" :class="{ active: activeTab === 'supplier' }" @click="activeTab = 'supplier'">供货商码 SUP-XXXX</button>
      </div>
      <div class="status-filter">
        <button type="button" :class="{ active: statusFilter === 'all' }" @click="statusFilter = 'all'">全部状态</button>
        <button type="button" :class="{ active: statusFilter === 'active' }" @click="statusFilter = 'active'">有效</button>
        <button type="button" :class="{ active: statusFilter === 'revoked' }" @click="statusFilter = 'revoked'">已作废</button>
      </div>
    </div>

    <div v-if="loadingInvites && !invites.length" class="skeleton"><el-skeleton :rows="5" animated /></div>

    <div v-else class="invite-groups">
      <section v-if="activeTab !== 'supplier'" class="invite-group">
        <header class="group-head">
          <div><span class="group-badge store">ST</span><h3>门店邀请码</h3><small>ST-XXXX · 只能绑定门店</small></div>
          <button type="button" class="link-btn" @click="openCreate('store')">+ 生成门店码</button>
        </header>
        <div class="invite-grid">
          <article v-for="invite in storeInvites" :key="invite.id" class="invite-card" :class="{ revoked: !invite.is_valid }">
            <div class="card-top">
              <span class="type-chip store">门店码</span>
              <span class="status-chip" :class="{ valid: invite.is_valid }">{{ invite.status_label }}</span>
            </div>
            <div class="code-line">
              <strong>{{ invite.code }}</strong>
              <button type="button" class="icon-btn" title="复制邀请码" @click="copyBlock(invite)">
                <el-icon><CopyDocument /></el-icon>
              </button>
            </div>
            <p class="label-line">{{ invite.label || '未命名邀请码' }} · {{ invite.network_name }}</p>
            <dl class="meta-list">
              <div><dt>剩余时间</dt><dd>{{ invite.remaining_time_label }}</dd></div>
              <div><dt>使用次数</dt><dd>{{ invite.usage_label }} <span v-if="invite.remaining_uses !== null">（余 {{ invite.remaining_uses }}）</span></dd></div>
              <div><dt>使用方式</dt><dd>{{ invite.single_use ? '一次性' : '可多次' }}</dd></div>
              <div><dt>最近使用</dt><dd>{{ invite.last_used_at ? new Date(invite.last_used_at).toLocaleString('zh-CN') : '尚未使用' }}</dd></div>
            </dl>
            <div class="card-actions">
              <button type="button" :disabled="actionId === invite.id" @click="refreshInvite(invite)">刷新</button>
              <button type="button" class="danger" :disabled="!invite.is_valid || actionId === invite.id" @click="revokeInvite(invite)">作废</button>
            </div>
          </article>
          <p v-if="!storeInvites.length" class="empty-line">暂无门店邀请码</p>
        </div>
      </section>

      <section v-if="activeTab !== 'store'" class="invite-group">
        <header class="group-head">
          <div><span class="group-badge supplier">SUP</span><h3>供货商邀请码</h3><small>SUP-XXXX · 只能绑定供货网络</small></div>
          <button type="button" class="link-btn" @click="openCreate('supplier')">+ 生成供货商码</button>
        </header>
        <div class="invite-grid">
          <article v-for="invite in supplierInvites" :key="invite.id" class="invite-card supplier" :class="{ revoked: !invite.is_valid }">
            <div class="card-top">
              <span class="type-chip supplier">供货商码</span>
              <span class="status-chip" :class="{ valid: invite.is_valid }">{{ invite.status_label }}</span>
            </div>
            <div class="code-line">
              <strong>{{ invite.code }}</strong>
              <button type="button" class="icon-btn" title="复制邀请码" @click="copyBlock(invite)">
                <el-icon><CopyDocument /></el-icon>
              </button>
            </div>
            <p class="label-line">{{ invite.label || '未命名邀请码' }} · {{ invite.network_name }}</p>
            <dl class="meta-list">
              <div><dt>剩余时间</dt><dd>{{ invite.remaining_time_label }}</dd></div>
              <div><dt>使用次数</dt><dd>{{ invite.usage_label }} <span v-if="invite.remaining_uses !== null">（余 {{ invite.remaining_uses }}）</span></dd></div>
              <div><dt>使用方式</dt><dd>{{ invite.single_use ? '一次性' : '可多次' }}</dd></div>
              <div><dt>最近使用</dt><dd>{{ invite.last_used_at ? new Date(invite.last_used_at).toLocaleString('zh-CN') : '尚未使用' }}</dd></div>
            </dl>
            <div class="card-actions">
              <button type="button" :disabled="actionId === invite.id" @click="refreshInvite(invite)">刷新</button>
              <button type="button" class="danger" :disabled="!invite.is_valid || actionId === invite.id" @click="revokeInvite(invite)">作废</button>
            </div>
          </article>
          <p v-if="!supplierInvites.length" class="empty-line">暂无供货商邀请码</p>
        </div>
      </section>
    </div>

    <el-dialog v-model="createOpen" width="560px" class="supply-dialog" :close-on-click-modal="false">
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><Ticket /></el-icon></span>
          <div><h3>生成{{ typeLabel(form.code_type) }}</h3><p>类型、网络、有效期与使用规则均会记录审计</p></div>
        </div>
      </template>
      <el-form label-position="top">
        <el-form-item label="邀请码类型">
          <el-radio-group v-model="form.code_type">
            <el-radio-button value="store">门店 ST-XXXX</el-radio-button>
            <el-radio-button value="supplier">供货商 SUP-XXXX</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="所属供货网络" required>
          <el-select v-model="form.supplier_id" placeholder="选择网络" style="width: 100%">
            <el-option v-for="network in networks" :key="network.id" :label="`${network.name} · ${network.bound_store_count} 家门店`" :value="network.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="用途备注">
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
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">生成邀请码</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.invite-manager { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 760px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.summary-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; }
.summary-card { padding: 12px 14px; border: 1px solid #e1ece5; border-radius: 13px; background: #fff; }
.summary-card span { color: #718b7c; font-size: 9px; }
.summary-card strong { display: block; margin: 5px 0 1px; color: #173f2f; font-size: 24px; font-weight: 760; }
.summary-card small { color: #9bada2; font-size: 8px; }
.summary-card.store { border-color: #e7dcc0; background: #fffcf4; }
.summary-card.supplier { border-color: #cfe3f4; background: #f6fbff; }
.summary-card.active { border-color: #cfe9dc; background: #f7fcf9; }
.filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 10px; border: 1px solid #e1ece5; border-radius: 11px; background: #fff; }
.tabs, .status-filter { display: flex; gap: 4px; }
.tabs button, .status-filter button { padding: 5px 9px; border: 0; border-radius: 7px; color: #5e7b6b; background: transparent; font-size: 9px; font-weight: 650; cursor: pointer; }
.tabs button.active { color: #fff; background: #1b6f53; }
.status-filter button.active { color: #1b6f53; background: #eaf7f0; }
.invite-groups { display: flex; flex-direction: column; gap: 14px; }
.invite-group { padding: 14px; border: 1px solid #e0ebe4; border-radius: 15px; background: #fff; }
.group-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.group-head > div { display: flex; align-items: center; gap: 7px; }
.group-badge { display: inline-grid; width: 30px; height: 30px; place-items: center; border-radius: 9px; font-size: 9px; font-weight: 800; }
.group-badge.store { color: #8a641c; background: #fff0ce; }
.group-badge.supplier { color: #1d5b7c; background: #e3f2fa; }
.group-head h3 { margin: 0; color: #1d4734; font-size: 13px; font-weight: 720; }
.group-head small { color: #93a79a; font-size: 8px; }
.link-btn { padding: 0; border: 0; color: #1c7557; background: transparent; font-size: 9px; font-weight: 700; cursor: pointer; }
.invite-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 9px; }
.invite-card { padding: 12px; border: 1px solid #e5eee8; border-radius: 12px; background: #fbfdfb; }
.invite-card.supplier { background: #fafdff; }
.invite-card.revoked { opacity: 0.6; filter: grayscale(0.25); }
.card-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.type-chip, .status-chip { padding: 2px 6px; border-radius: 999px; font-size: 8px; font-weight: 650; }
.type-chip.store { color: #8a641c; background: #fff0ce; }
.type-chip.supplier { color: #1d5b7c; background: #e3f2fa; }
.status-chip { color: #b0543d; background: #fff0eb; }
.status-chip.valid { color: #1f7b59; background: #e2f6ec; }
.code-line { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin: 10px 0 3px; }
.code-line strong { color: #1a4733; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 19px; font-weight: 780; letter-spacing: 0.05em; }
.icon-btn { display: inline-grid; width: 24px; height: 24px; place-items: center; border: 1px solid #dceae0; border-radius: 6px; color: #4c7d65; background: #fff; cursor: pointer; }
.label-line { margin: 0 0 9px; color: #91a598; font-size: 8px; }
.meta-list { margin: 0; padding-top: 8px; border-top: 1px dashed #e6efe9; }
.meta-list div { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; font-size: 8px; }
.meta-list dt { color: #93a79a; }
.meta-list dd { margin: 0; color: #486653; text-align: right; }
.card-actions { display: flex; gap: 5px; margin-top: 9px; padding-top: 8px; border-top: 1px dashed #e6efe9; }
.card-actions button { flex: 1; padding: 5px; border: 1px solid #d5e7dc; border-radius: 6px; color: #307058; background: #fff; font-size: 8px; font-weight: 650; cursor: pointer; }
.card-actions button.danger { color: #b0543d; border-color: #f0d4cb; }
.card-actions button:disabled { cursor: not-allowed; opacity: 0.45; }
.empty-line { grid-column: 1 / -1; padding: 18px; color: #9bada2; font-size: 9px; text-align: center; }
.skeleton { padding: 18px; border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 10px; }
.dialog-heading { display: flex; align-items: center; gap: 10px; }
.dialog-icon { display: inline-grid; width: 36px; height: 36px; place-items: center; border-radius: 10px; color: #1d5b7c; background: #e3f2fa; }
.dialog-heading h3 { margin: 0; color: #1d4734; font-size: 14px; }
.dialog-heading p { margin: 2px 0 0; color: #91a598; font-size: 8px; }

@media (max-width: 1100px) {
  .invite-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 780px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid, .invite-grid { grid-template-columns: 1fr; }
  .form-grid { grid-template-columns: 1fr; }
}
</style>
