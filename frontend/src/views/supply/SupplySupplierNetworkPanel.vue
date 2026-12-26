<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyInvite, SupplyStoreApplication } from '@/api/types'
import { useSupplyPortalStore } from '@/stores/supplyPortal'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  embedded?: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const scope = { role: 'supplier' as const }
const applications = ref<SupplyStoreApplication[]>([])
const invites = ref<SupplyInvite[]>([])
const loadingApplications = ref(false)
const loadingInvites = ref(false)
const actionId = ref<number | null>(null)
const createOpen = ref(false)
const creating = ref(false)
const recordOpen = ref(false)
const viewingInvite = ref<SupplyInvite | null>(null)

const createForm = reactive({
  label: '门店协同码 · 乡镇直连',
  expires_days: 7,
  single_use: false,
  max_uses: 10,
})

const portal = useSupplyPortalStore()
const reviewModeLabel = computed(
  () => portal.identity?.binding_approval_mode_label || '三端模式 · 总部终审',
)
const reviewerLabel = computed(
  () => portal.identity?.binding_reviewer_label || '总部指挥台',
)
const network = computed(() => props.dashboard?.collaboration?.supplier || null)
const networkName = computed(
  () => network.value?.name || props.dashboard?.scope?.supplier_name || '我的供货网络',
)
const boundStores = computed(() => props.dashboard?.stores || [])
const pendingApplications = computed(() =>
  applications.value.filter((item) => item.status === 'pending'),
)
const handledApplications = computed(() =>
  applications.value.filter((item) => item.status !== 'pending').slice(0, 6),
)
const storeInvites = computed(() =>
  invites.value
    .filter((item) => item.code_type === 'store')
    .sort((a, b) => {
      const aRevoked = a.status === 'revoked' ? 1 : 0
      const bRevoked = b.status === 'revoked' ? 1 : 0
      return aRevoked - bRevoked || b.id - a.id
    }),
)
const validStoreInvites = computed(() => storeInvites.value.filter((item) => item.is_valid))
const storeInviteStats = computed(() => ({
  total: storeInvites.value.length,
  active: validStoreInvites.value.length,
  revoked: storeInvites.value.filter((item) => item.status === 'revoked').length,
}))
const canManageInvites = computed(
  () => portal.identity?.role === 'supplier' && portal.identity?.is_network_owner !== false,
)
const networkSupCode = computed(() => network.value?.invite_code || '未配置')
const pendingCount = computed(() => pendingApplications.value.length)

function storeOpenRequests(storeId: number): number {
  return (props.dashboard?.requests || []).filter(
    (item) => item.store_id === storeId && item.status !== 'received',
  ).length
}

async function loadApplications() {
  loadingApplications.value = true
  try {
    const result = await supplyApi.storeApplications({ status: 'all' }, scope)
    applications.value = result.items
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '门店申请加载失败')
  } finally {
    loadingApplications.value = false
  }
}

async function loadInvites() {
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

async function loadAll() {
  await Promise.all([loadApplications(), loadInvites()])
}

function openCreate() {
  if (!canManageInvites.value) {
    ElMessage.warning('仅供货网络 Owner 可以生成 ST 门店码')
    return
  }
  createForm.label = '门店协同码 · 乡镇直连'
  createForm.expires_days = 7
  createForm.single_use = false
  createForm.max_uses = 10
  createOpen.value = true
}

async function submitCreate() {
  if (!canManageInvites.value) {
    ElMessage.warning('仅供货网络 Owner 可以生成 ST 门店码')
    return
  }
  if (!createForm.single_use && (!createForm.max_uses || createForm.max_uses < 1)) {
    ElMessage.warning('使用上限至少为 1')
    return
  }
  creating.value = true
  try {
    await supplyApi.createInvite(
      {
        code_type: 'store',
        label: createForm.label.trim(),
        expires_days: createForm.expires_days,
        single_use: createForm.single_use,
        max_uses: createForm.single_use ? 1 : createForm.max_uses,
      },
      scope,
    )
    ElMessage.success('门店邀请码已生成，可直接发给乡镇门店')
    createOpen.value = false
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '生成门店邀请码失败')
  } finally {
    creating.value = false
  }
}

async function copyCode(invite: SupplyInvite | string) {
  const code = typeof invite === 'string' ? invite : invite.code
  try {
    await navigator.clipboard.writeText(code)
    if (typeof invite !== 'string' && invite.status === 'revoked') {
      ElMessage.info(`已复制 ${code}，仅供记录查看，不能用于绑定`)
    } else {
      ElMessage.success(`已复制 ${code}`)
    }
  } catch {
    ElMessage.info(`请手动复制：${code}`)
  }
}

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 16).replace('T', ' ')
  return `${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function openRecord(invite: SupplyInvite): void {
  viewingInvite.value = invite
  recordOpen.value = true
}

async function resetInvite(invite: SupplyInvite, reset: 'expiry' | 'uses') {
  if (!canManageInvites.value) {
    ElMessage.warning('仅供货网络 Owner 可以重置 ST 门店码')
    return
  }
  if (invite.status === 'revoked') {
    ElMessage.warning('已作废的 ST 码不可重置，请生成新的 ST 门店码')
    return
  }
  const copy =
    reset === 'expiry'
      ? `仅将 ${invite.code} 的有效期重置为 7 天；不换码、不恢复作废码、不影响已绑定门店，是否继续？`
      : `仅将 ${invite.code} 的使用余量重置为 ${invite.max_uses} 次；不换码、不恢复作废码、不影响已绑定门店，是否继续？`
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
    ElMessage.success(reset === 'expiry' ? '有效期已重置，邀请码未更换' : '使用余量已重置，邀请码未更换')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '重置失败')
  } finally {
    actionId.value = null
  }
}

async function revokeInvite(invite: SupplyInvite) {
  if (!canManageInvites.value) {
    ElMessage.warning('仅供货网络 Owner 可以作废 ST 门店码')
    return
  }
  if (invite.status === 'revoked') {
    ElMessage.warning('该 ST 码已作废，不能重复作废；如需新码请生成新的 ST 门店码')
    return
  }
  try {
    await ElMessageBox.confirm(
      `作废 ${invite.code} 后旧码立即失效，不能恢复、重置或刷新；已绑定门店/网络、历史订单与审计均保留。是否继续？`,
      '作废 ST 门店码（不可恢复）',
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
  // 总部/门店在另一窗口完成生成或作废后，回到本页立即拉取同一数据源。
  if (document.visibilityState === 'visible') void loadAll()
}

onBeforeUnmount(() => {
  window.removeEventListener('focus', handleWindowFocus)
})

async function approve(application: SupplyStoreApplication) {
  actionId.value = application.id
  try {
    await supplyApi.approveStoreApplication(application.id, '', scope)
    ElMessage.success(`已同意「${application.store_name}」加入网络`)
    await loadApplications()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审批失败')
  } finally {
    actionId.value = null
  }
}

async function reject(application: SupplyStoreApplication) {
  let note = ''
  try {
    const result = await ElMessageBox.prompt('可填写拒绝原因，门店端会看到该备注。', '拒绝门店申请', {
      confirmButtonText: '确认拒绝',
      cancelButtonText: '取消',
      inputPlaceholder: '如：配送范围暂不覆盖该乡镇',
      inputValue: '',
    })
    note = result.value || ''
  } catch {
    return
  }
  actionId.value = application.id
  try {
    await supplyApi.rejectStoreApplication(application.id, note, scope)
    ElMessage.success('已拒绝该门店申请')
    await loadApplications()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '拒绝失败')
  } finally {
    actionId.value = null
  }
}

onMounted(() => {
  void loadAll()
  window.addEventListener('focus', handleWindowFocus)
})
</script>

<template>
  <section class="supplier-network">
    <header v-if="!embedded" class="panel-head">
      <div>
        <span class="kicker">DIRECT B2B · 供货商 Owner 工作台</span>
        <h2>门店与邀请码</h2>
        <p>
          「{{ networkName }}」的 ST 码、门店接入与 Owner 信息在本页处理。
          门店接入、ST 码生成、接单发货由本网络完成；解绑/调整绑定关系按当前
          {{ reviewModeLabel }} 提交 {{ reviewerLabel }} 审批，供货商不直接移除门店。
        </p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">{{ boundStores.length }} 家绑定门店 · {{ pendingCount }} 条门店接入申请</span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新数据
        </el-button>
      </div>
    </header>

    <div class="network-summary">
      <article class="summary-card hero">
        <span>网络 Owner</span>
        <strong>{{ networkName }}</strong>
        <small>当前审批角色：{{ reviewerLabel }} · {{ reviewModeLabel }}</small>
      </article>
      <article class="summary-card">
        <span>绑定门店</span>
        <strong>{{ boundStores.length }}</strong>
        <small>只可查看本网络门店</small>
      </article>
      <article class="summary-card amber">
        <span>门店接入申请</span>
        <strong>{{ pendingCount }}</strong>
        <small>SUP 码 / 搜索申请；解绑另见申请 Tab</small>
      </article>
      <article class="summary-card">
        <span>有效 ST 码</span>
        <strong>{{ storeInviteStats.active }}</strong>
        <small>全部 {{ storeInviteStats.total }} · 已作废 {{ storeInviteStats.revoked }} · 作废码只读留档</small>
      </article>
    </div>

    <div class="network-grid">
      <div class="left-column">
        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">STORE REQUESTS · 待审批</span>
              <h3>门店绑定申请</h3>
              <p>SUP 码与搜索申请需你确认；ST 码由你生成后可直接绑定，不进入这里。</p>
            </div>
            <el-button size="small" :loading="loadingApplications" @click="loadApplications">刷新数据</el-button>
          </header>

          <div v-if="pendingApplications.length" class="application-list">
            <article v-for="application in pendingApplications" :key="application.id" class="application-card">
              <div class="application-main">
                <span class="store-avatar">{{ application.store_name.slice(0, 1) }}</span>
                <div>
                  <strong>{{ application.store_name }}</strong>
                  <p>
                    {{ application.store_manager || '负责人待补充' }} ·
                    {{ application.store_phone || '电话待补充' }} · {{ application.store_code }}
                  </p>
                  <small>
                    {{ application.store_address || '地址待补充' }}
                    <template v-if="application.invite_code"> · 通过 {{ application.invite_code }}</template>
                    <template v-else> · 通过搜索供货商提交</template>
                  </small>
                  <p v-if="application.message" class="apply-message">“{{ application.message }}”</p>
                </div>
              </div>
              <div class="application-actions">
                <el-button
                  type="primary"
                  size="small"
                  :loading="actionId === application.id"
                  @click="approve(application)"
                >
                  同意加入
                </el-button>
                <el-button size="small" :disabled="actionId === application.id" @click="reject(application)">
                  拒绝
                </el-button>
              </div>
            </article>
          </div>
          <p v-else class="empty-line">暂无待审批门店申请。把 SUP 码或网络名称发给附近门店即可。</p>

          <div v-if="handledApplications.length" class="handled-list">
            <span>最近处理</span>
            <div v-for="application in handledApplications" :key="application.id" class="handled-row">
              <b>{{ application.store_name }}</b>
              <em :class="application.status">{{ application.status_label }}</em>
              <small v-if="application.review_note">{{ application.review_note }}</small>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">BOUND STORES · 网络隔离</span>
              <h3>已绑定门店</h3>
              <p>供货商只读取本网络门店；门店只读取本店，不展示其他网络数据。</p>
            </div>
          </header>
          <div class="store-table">
            <div class="store-table-head">
              <span>门店</span><span>负责人</span><span>未完成</span><span>状态</span><span>解绑审批</span>
            </div>
            <div v-for="store in boundStores" :key="store.id" class="store-table-row">
              <span class="store-name"><b>{{ store.name }}</b><small>{{ store.code }}</small></span>
              <span>{{ store.manager }}</span>
              <span>{{ storeOpenRequests(store.id) }} 单</span>
              <span class="bound-chip">已绑定</span>
              <span class="approval-locked" :title="`解绑/调整按当前模式由${reviewerLabel}审批，供货商不直接移除门店`">
                <el-icon><Lock /></el-icon> {{ reviewerLabel }}审批
              </span>
            </div>
            <p v-if="!boundStores.length" class="empty-line">
              暂无绑定门店。生成 ST 码发给门店，或等待门店提交申请。
            </p>
          </div>
        </section>
      </div>

      <aside class="right-column">
        <section class="panel-card invite-card">
          <header class="card-head invite-card-head">
            <div>
              <span class="card-kicker">ST INVITES · 自建门店码</span>
              <h3>门店邀请码</h3>
              <p>ST-XXXX 由 Owner 直接生成；有效码可重置有效期/余量或作废，作废码只读留档。</p>
            </div>
            <div class="invite-head-actions">
              <el-button size="small" :loading="loadingInvites" @click="loadInvites">刷新数据</el-button>
              <el-button
                type="primary"
                size="small"
                :disabled="!canManageInvites"
                :title="canManageInvites ? '生成新的有效 ST 门店码' : '仅供货网络 Owner 可生成'"
                @click="openCreate"
              >
                + 生成 ST 门店码
              </el-button>
            </div>
          </header>

          <p v-if="portal.identity && !canManageInvites" class="invite-permission-note">
            当前账号不是供货网络 Owner，只能查看与复制作废记录；生成、重置、作废请由 Owner 操作。
          </p>

          <div v-if="!loadingInvites && !validStoreInvites.length" class="invite-empty-state">
            <strong>当前暂无有效 ST 门店码</strong>
            <p>请点击「+生成 ST 门店码」新建。已作废码不会因刷新或重置而复生。</p>
            <button type="button" :disabled="!canManageInvites" @click="openCreate">
              + 生成 ST 门店码
            </button>
          </div>

          <div v-if="storeInvites.length" class="invite-list">
            <article
              v-for="invite in storeInvites"
              :key="invite.id"
              class="invite-row"
              :class="{ revoked: invite.status === 'revoked' }"
            >
              <div class="invite-row-head">
                <div class="invite-code">
                  <strong>{{ invite.code }}</strong>
                  <small>{{ invite.label || '门店协同码' }}</small>
                </div>
                <span
                  class="invite-status-chip"
                  :class="{ revoked: invite.status === 'revoked', valid: invite.is_valid }"
                >
                  {{ invite.status_label }}
                </span>
              </div>
              <div class="invite-meta">
                <span>
                  有效期：{{ invite.status === 'revoked' ? '已失效' : invite.remaining_time_label }}
                </span>
                <span>使用：{{ invite.usage_label }}</span>
                <span class="invite-target">
                  绑定：{{ invite.binding_target_label || invite.binding_target || '待绑定门店' }}
                </span>
              </div>
              <div class="invite-actions">
                <button type="button" @click="copyCode(invite)">复制</button>
                <template v-if="invite.status === 'revoked'">
                  <button type="button" @click="openRecord(invite)">查看记录</button>
                </template>
                <template v-else>
                  <button
                    type="button"
                    :disabled="!canManageInvites || actionId === invite.id"
                    :title="canManageInvites ? '' : '仅供货网络 Owner 可操作'"
                    @click="resetInvite(invite, 'expiry')"
                  >
                    重置有效期
                  </button>
                  <button
                    type="button"
                    :disabled="!canManageInvites || actionId === invite.id"
                    :title="canManageInvites ? '' : '仅供货网络 Owner 可操作'"
                    @click="resetInvite(invite, 'uses')"
                  >
                    重置余量
                  </button>
                  <button
                    type="button"
                    class="danger"
                    :disabled="!canManageInvites || actionId === invite.id"
                    :title="canManageInvites ? '' : '仅供货网络 Owner 可操作'"
                    @click="revokeInvite(invite)"
                  >
                    作废
                  </button>
                </template>
              </div>
              <p v-if="invite.status === 'revoked'" class="revoked-hint">
                已作废，不可恢复、不可重置、不可刷新；如需新码请生成新的 ST 门店码。
              </p>
            </article>
          </div>
          <p v-else class="empty-line">
            暂无 ST 门店码记录，点击右上角「+生成 ST 门店码」新建。
          </p>
        </section>

        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">SUP CODE · 门店申请入口</span>
              <h3>网络接入码</h3>
              <p>门店输入该 SUP 码或搜索网络名称，向你提交绑定申请。</p>
            </div>
          </header>
          <div class="sup-box">
            <span>SUP</span>
            <strong>{{ networkSupCode }}</strong>
            <button type="button" @click="copyCode(networkSupCode)">复制</button>
          </div>
          <p class="sup-note">SUP 码不会直接绑定门店，必须由你同意；ST 码则由你主动发给门店并即时绑定。</p>
        </section>

        <section class="panel-card guide-card">
          <h3>乡镇直连流程</h3>
          <ol>
            <li><b>你生成 ST 码</b><span>发给附近门店，门店输入后立即绑定。</span></li>
            <li><b>或门店提交申请</b><span>门店用 SUP 码 / 搜索找到你，你在这里同意或拒绝。</span></li>
            <li><b>门店要货</b><span>门店只对本店提交需求，你只看到本网络门店。</span></li>
            <li><b>你接单发货</b><span>接单 → 备货 → 填物流公司与单号 → 门店签收。</span></li>
            <li><b>批次溯源</b><span>批次号、物流与签收全链路留痕并写审计。</span></li>
          </ol>
          <p class="guide-note">
            <el-icon><Lock /></el-icon>
            门店接入、ST 码生成、接单发货由本网络完成，不经过指挥台；
            解绑/调整绑定关系按当前 {{ reviewModeLabel }} 提交 {{ reviewerLabel }} 处理。
          </p>
        </section>
      </aside>
    </div>

    <el-dialog v-model="createOpen" title="生成 ST 门店邀请码" width="440px" align-center>
      <el-form label-position="top">
        <div class="target-preview">
          <span>绑定目标</span>
          <strong>待绑定门店（门店输入 ST 码后即时绑定，不改变已有绑定）</strong>
        </div>
        <el-form-item label="用途备注（可选）">
          <el-input v-model="createForm.label" maxlength="100" placeholder="如：青石镇门店协同码" />
        </el-form-item>
        <div class="dialog-row">
          <el-form-item label="有效期（天）">
            <el-input-number v-model="createForm.expires_days" :min="1" :max="90" controls-position="right" />
          </el-form-item>
          <el-form-item label="使用上限">
            <el-input-number
              v-model="createForm.max_uses"
              :min="1"
              :max="999"
              :disabled="createForm.single_use"
              controls-position="right"
            />
          </el-form-item>
        </div>
        <el-form-item>
          <el-checkbox v-model="createForm.single_use">一次性使用（使用后自动失效）</el-checkbox>
        </el-form-item>
        <p class="dialog-note">
          生成成功后有效 ST 码 +1，新码立即出现在本列表；总部指挥台与门店端读取同一份邀请码数据。
        </p>
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">确认生成</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="recordOpen" title="ST 门店码记录" size="380px">
      <div v-if="viewingInvite" class="record-body">
        <div class="record-code">
          <span>门店邀请码</span>
          <strong>{{ viewingInvite.code }}</strong>
          <em :class="{ revoked: viewingInvite.status === 'revoked' }">
            {{ viewingInvite.status_label }}
          </em>
        </div>
        <dl class="record-list">
          <div><dt>用途备注</dt><dd>{{ viewingInvite.label || '—' }}</dd></div>
          <div><dt>绑定目标</dt><dd>{{ viewingInvite.binding_target_label || viewingInvite.binding_target || '待绑定门店' }}</dd></div>
          <div><dt>有效期</dt><dd>{{ viewingInvite.status === 'revoked' ? '已失效' : viewingInvite.remaining_time_label }}</dd></div>
          <div><dt>使用情况</dt><dd>{{ viewingInvite.usage_label }}</dd></div>
          <div><dt>最近使用</dt><dd>{{ formatTime(viewingInvite.last_used_at) }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ formatTime(viewingInvite.created_at) }}</dd></div>
          <div v-if="viewingInvite.revoked_at">
            <dt>作废时间</dt><dd class="danger-text">{{ formatTime(viewingInvite.revoked_at) }}</dd>
          </div>
        </dl>
        <p class="record-tip">
          已作废 ST 码仅用于记录追溯，不可恢复、不可重置、不可刷新；如需继续邀请，请生成新的 ST 门店码。
        </p>
      </div>
    </el-drawer>
  </section>
</template>

<style scoped>
.supplier-network { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 780px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.network-summary { display: grid; grid-template-columns: 1.4fr repeat(3, 1fr); gap: 8px; }
.summary-card { padding: 12px 13px; border: 1px solid #dceae0; border-radius: 12px; background: #fff; }
.summary-card.hero { color: #f2fff8; background: linear-gradient(135deg, #0f3e2f, #1f7b59); }
.summary-card span { display: block; color: #88a294; font-size: 8px; }
.summary-card.hero span { color: #b9ebd3; }
.summary-card strong { display: block; margin-top: 3px; color: #1c4b36; font-size: 20px; font-weight: 760; }
.summary-card.hero strong { color: #fff; font-size: 16px; }
.summary-card small { display: block; margin-top: 3px; color: #9aada1; font-size: 8px; }
.summary-card.hero small { color: #b5dcc8; }
.summary-card.amber { border-color: #ecd8bd; background: #fffdf7; }
.network-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(300px, 0.75fr); gap: 12px; }
.left-column, .right-column { display: flex; flex-direction: column; gap: 12px; }
.panel-card { padding: 16px; border: 1px solid #dceae0; border-radius: 15px; background: #fff; box-shadow: 0 9px 20px rgba(22, 77, 57, 0.045); }
.card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 11px; }
.card-kicker { color: #7da48e; font-size: 8px; font-weight: 750; letter-spacing: 0.12em; }
.card-head h3 { margin: 3px 0; color: #1d4734; font-size: 14px; font-weight: 720; }
.card-head p { margin: 0; color: #91a598; font-size: 9px; line-height: 1.5; }
.application-list { display: flex; flex-direction: column; gap: 7px; }
.application-card { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 11px; border: 1px solid #eee1c9; border-radius: 10px; background: #fffdf8; }
.application-main { display: flex; gap: 9px; min-width: 0; }
.store-avatar { display: grid; width: 31px; height: 31px; flex: 0 0 31px; place-items: center; border-radius: 9px; color: #8a641c; background: #fff0ce; font-size: 11px; font-weight: 750; }
.application-main strong { display: block; color: #4d3b22; font-size: 10px; }
.application-main p, .application-main small { display: block; margin: 2px 0 0; color: #9a876d; font-size: 8px; line-height: 1.5; }
.apply-message { padding: 4px 6px; border-radius: 5px; color: #87683a !important; background: #fff6e7; }
.application-actions { display: flex; flex: none; gap: 5px; }
.handled-list { margin-top: 10px; padding-top: 8px; border-top: 1px dashed #edf3ef; }
.handled-list > span { display: block; margin-bottom: 4px; color: #9aada1; font-size: 8px; }
.handled-row { display: flex; align-items: center; gap: 7px; padding: 3px 0; color: #7d9186; font-size: 8px; }
.handled-row b { color: #356a52; }
.handled-row em { padding: 1px 5px; border-radius: 999px; font-style: normal; }
.handled-row em.approved { color: #1f7b59; background: #e2f6ec; }
.handled-row em.rejected { color: #a44b34; background: #fff0ea; }
.handled-row em.cancelled { color: #8a7a62; background: #f3f1eb; }
.handled-row small { margin-left: auto; color: #a79378; }
.store-table { border: 1px solid #edf3ef; border-radius: 9px; overflow: hidden; }
.store-table-head, .store-table-row { display: grid; grid-template-columns: 1.3fr 0.8fr 0.6fr 0.7fr 0.6fr; gap: 8px; align-items: center; padding: 7px 10px; font-size: 9px; }
.store-table-head { color: #8da095; background: #fafdfb; font-size: 8px; }
.store-table-row { border-top: 1px solid #f0f5f2; color: #6d8476; }
.store-name { display: flex; flex-direction: column; gap: 1px; }
.store-name b { color: #2d533f; font-size: 9px; }
.store-name small { color: #9bada2; font-size: 7px; }
.bound-chip { color: #1f7b59; font-size: 8px; }
.approval-locked { display: inline-flex; align-items: center; justify-self: start; gap: 3px; padding: 3px 7px; border: 1px solid #dbe5df; border-radius: 5px; background: #f5f9f6; color: #6e8277; font-size: 8px; font-weight: 700; white-space: nowrap; }
.invite-card-head { align-items: flex-start; }
.invite-head-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.invite-permission-note { margin: 0 0 9px; padding: 7px 9px; border-radius: 7px; color: #8a6a3d; background: #fcf7eb; font-size: 8.5px; line-height: 1.55; }
.invite-empty-state { margin-bottom: 9px; padding: 12px; border: 1px dashed #e5cf9f; border-radius: 10px; background: #fffcf5; text-align: center; }
.invite-empty-state strong { display: block; color: #7e5c21; font-size: 11px; }
.invite-empty-state p { margin: 4px 0 8px; color: #9b8256; font-size: 9px; line-height: 1.55; }
.invite-empty-state button { padding: 6px 12px; border: 0; border-radius: 7px; color: #fff; background: linear-gradient(135deg, #1b6f53, #23815f); font-size: 9px; font-weight: 700; cursor: pointer; }
.invite-empty-state button:disabled { opacity: 0.45; cursor: not-allowed; }
.invite-list { display: flex; flex-direction: column; gap: 7px; }
.invite-row { padding: 9px 10px; border: 1px solid #e4eee8; border-radius: 9px; background: #fbfdfb; }
.invite-row.revoked { border-style: dashed; background: #f7f9f7; }
.invite-row-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.invite-code { display: flex; align-items: baseline; gap: 7px; min-width: 0; }
.invite-code strong { color: #1b6f53; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 16px; letter-spacing: 0.1em; }
.invite-row.revoked .invite-code strong { color: #7d8d82; text-decoration: line-through; text-decoration-color: #b8c7bd; }
.invite-code small { overflow: hidden; color: #9bada2; font-size: 8px; text-overflow: ellipsis; white-space: nowrap; }
.invite-status-chip { flex: none; padding: 2px 6px; border-radius: 999px; color: #1f7b59; background: #e2f6ec; font-size: 8px; font-weight: 700; }
.invite-status-chip.revoked { color: #a44b34; background: #fff0ea; }
.invite-status-chip.valid { color: #1f7b59; background: #e2f6ec; }
.invite-meta { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 4px; color: #889d90; font-size: 8px; }
.invite-target { color: #5d8370; }
.invite-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 7px; }
.invite-actions button { padding: 0; border: 0; color: #1b7356; background: transparent; font-size: 8px; font-weight: 650; cursor: pointer; }
.invite-actions button.danger { color: #b0543d; }
.invite-actions button:disabled { opacity: 0.45; cursor: not-allowed; }
.revoked-hint { margin: 7px 0 0; padding-top: 6px; border-top: 1px dashed #e6e9e4; color: #9a7a55; font-size: 8px; line-height: 1.55; }
.sup-box { display: flex; align-items: center; gap: 8px; padding: 12px; border: 1px dashed #cde7d9; border-radius: 10px; background: #f4fcf7; }
.sup-box span { padding: 2px 6px; border-radius: 5px; color: #1d5b7c; background: #e3f2fa; font-size: 8px; font-weight: 800; }
.sup-box strong { color: #1a6e51; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 18px; letter-spacing: 0.12em; }
.sup-box button { margin-left: auto; padding: 4px 8px; border: 1px solid #bfe3cf; border-radius: 6px; color: #1b7356; background: #fff; font-size: 8px; cursor: pointer; }
.sup-note { margin: 8px 0 0; color: #91a598; font-size: 8px; line-height: 1.6; }
.guide-card h3 { margin: 0 0 10px; color: #1d4734; font-size: 14px; }
.guide-card ol { display: flex; flex-direction: column; gap: 9px; margin: 0; padding: 0; list-style: none; counter-reset: step; }
.guide-card li { position: relative; padding-left: 24px; counter-increment: step; }
.guide-card li::before { position: absolute; left: 0; top: 0; display: grid; width: 17px; height: 17px; place-items: center; border-radius: 5px; color: #1b6f53; background: #e6f6ed; content: counter(step); font-size: 8px; font-weight: 750; }
.guide-card li b { display: block; color: #345943; font-size: 9px; }
.guide-card li span { color: #91a598; font-size: 8px; line-height: 1.5; }
.guide-note { display: flex; gap: 6px; margin: 12px 0 0; padding: 8px; border-radius: 8px; color: #8a6b2a; background: #fffaf0; font-size: 8px; line-height: 1.5; }
.empty-line { padding: 12px; color: #9bada2; font-size: 9px; line-height: 1.6; text-align: center; }
.target-preview { display: flex; align-items: flex-start; gap: 8px; margin: 0 0 12px; padding: 8px 9px; border: 1px dashed #cfe3d6; border-radius: 8px; background: #f7fcf9; }
.target-preview span { flex: none; color: #7c9486; font-size: 9px; }
.target-preview strong { color: #245b43; font-size: 9px; font-weight: 650; line-height: 1.5; }
.dialog-note { margin: 0; padding: 8px 10px; border-radius: 8px; color: #7a725a; background: #fcf8ee; font-size: 9px; line-height: 1.55; }
.record-body { display: flex; flex-direction: column; gap: 12px; }
.record-code { display: flex; flex-direction: column; gap: 4px; padding: 13px; border: 1px solid #dcebe1; border-radius: 12px; background: #f7fcf9; }
.record-code span { color: #718e7e; font-size: 9px; }
.record-code strong { color: #174d37; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 23px; letter-spacing: 0.05em; }
.record-code em { width: fit-content; padding: 2px 7px; border-radius: 999px; color: #1f7b59; background: #e2f6ec; font-size: 8px; font-style: normal; font-weight: 700; }
.record-code em.revoked { color: #9e4a35; background: #fff0eb; }
.record-list { display: flex; flex-direction: column; margin: 0; }
.record-list div { display: flex; justify-content: space-between; gap: 12px; padding: 8px 0; border-bottom: 1px dashed #e8f0ea; }
.record-list dt { color: #859b8d; font-size: 9px; }
.record-list dd { margin: 0; color: #315442; font-size: 9.5px; text-align: right; }
.danger-text { color: #aa4935 !important; }
.record-tip { margin: 0; padding: 9px 10px; border-radius: 8px; color: #876d43; background: #fcf6e8; font-size: 9px; line-height: 1.55; }
.dialog-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
@media (max-width: 980px) {
  .network-grid { grid-template-columns: 1fr; }
  .network-summary { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 620px) {
  .panel-head, .application-card, .invite-card-head { flex-direction: column; align-items: flex-start; }
  .invite-head-actions { width: 100%; justify-content: flex-start; }
  .network-summary { grid-template-columns: 1fr; }
  .store-table-head { display: none; }
  .store-table-row { grid-template-columns: 1fr 1fr; }
  .dialog-row { grid-template-columns: 1fr; gap: 0; }
}
</style>
