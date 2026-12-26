<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import type {
  SupplyBindingRequest,
  SupplyBindingRequestSummary,
  SupplyDashboard,
  SupplyRequest,
} from '@/api/types'
import { buildSupplyIngredients } from '@/data/supplyIngredients'
import { formatSupplyTime, supplyQuantityLabel } from '@/utils/supply'

const props = defineProps<{
  mode: 'admin' | 'supplier'
  dashboard: SupplyDashboard | null
  loading?: boolean
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [view: 'command-invites' | 'command-network']
}>()

const portal = useSupplyPortalStore()
const isAdmin = computed(() => props.mode === 'admin')
const requests = ref<SupplyBindingRequest[]>([])
const summary = ref<SupplyBindingRequestSummary>({
  total: 0,
  pending: 0,
  approved: 0,
  rejected: 0,
  withdrawn: 0,
  pending_count: 0,
})
const statusFilter = ref<'all' | 'pending' | 'approved' | 'rejected' | 'withdrawn'>('all')
const listLoading = ref(false)
const actionId = ref<number | null>(null)
const detailOpen = ref(false)
const detail = ref<SupplyBindingRequest | null>(null)
const customBusy = ref<number | null>(null)
const approvalMode = ref<'command' | 'supplier_owner'>(
  portal.identity?.binding_approval_mode || 'command',
)
const modeBusy = ref(false)
const demoBusy = ref(false)
const canReview = ref(false)
const canComment = ref(false)
const ownerConfigured = ref(true)
const reviewTarget = ref('总部指挥台')
const commentDraft = ref('')
const commentBusy = ref(false)

const standardNames = new Set(buildSupplyIngredients().map((item) => item.name))
const customRequests = computed(() =>
  (props.dashboard?.requests || []).filter(
    (item) =>
      item.ingredient_source === 'custom' &&
      !standardNames.has(item.ingredient_name.replace(/[（(].*?[）)]/g, '').trim()),
  ),
)
const pendingCustom = computed(() =>
  customRequests.value.filter((item) => item.ingredient_review_status === 'pending'),
)
const handledCustom = computed(() =>
  customRequests.value.filter((item) => item.ingredient_review_status !== 'pending').slice(0, 5),
)
const dualMode = computed(() => approvalMode.value === 'supplier_owner')
const modeSwitchVisible = computed(() => isAdmin.value)
const reviewerText = computed(() => {
  if (isAdmin.value) return dualMode.value ? '双端 · 供货商 Owner 终审（总部兜底）' : '三端 · 总部终审'
  if (!dualMode.value) return '只读 · 总部终审'
  if (canReview.value) return '供货商 Owner · 可终审'
  return ownerConfigured.value ? '只读 · 本网络 Owner 终审' : '只读 · 网络无 Owner'
})
const visibleRequests = computed(() =>
  statusFilter.value === 'all'
    ? requests.value
    : requests.value.filter((item) => item.status === statusFilter.value),
)
const statusTabs = computed(() => [
  { key: 'all' as const, label: '全部', count: summary.value.total },
  { key: 'pending' as const, label: '待审批', count: summary.value.pending },
  { key: 'approved' as const, label: '已通过', count: summary.value.approved },
  { key: 'rejected' as const, label: '已驳回', count: summary.value.rejected },
  { key: 'withdrawn' as const, label: '已撤回', count: summary.value.withdrawn },
])

async function loadRequests() {
  listLoading.value = true
  try {
    const data = await supplyApi.bindingRequests({})
    requests.value = data.items
    summary.value = data.summary
    approvalMode.value = data.approval_mode
    canReview.value = data.can_review
    canComment.value = data.can_comment
    ownerConfigured.value = data.owner_configured
    reviewTarget.value = data.reviewer_label
    portal.pendingBindingCount = data.summary.pending_count
    if (detail.value) {
      detail.value = data.items.find((item) => item.id === detail.value?.id) || detail.value
    }
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '绑定申请加载失败')
  } finally {
    listLoading.value = false
  }
}

function reloadAll() {
  emit('refresh')
  void loadRequests()
}

async function setMode(mode: 'command' | 'supplier_owner') {
  if (mode === approvalMode.value || modeBusy.value) return
  const target = mode === 'command' ? '三端模式：供货商只读，总部指挥台终审' : '双端模式：供货网络 Owner 可终审；无 Owner 时门店可在无未完成订单/锁定批次时自助解绑'
  try {
    await ElMessageBox.confirm(
      `将演示环境切换为${target}。当前仅为演示模式，切换只影响审批权归属，不修改正式门店/供货网络绑定；连接口只同步待审批申请，历史订单、库存、批次与审计不会改变。`,
      '切换绑定审批模式',
      { confirmButtonText: '确认切换', cancelButtonText: '取消', type: 'warning' },
    )
    await ElMessageBox.confirm(
      mode === 'command'
        ? '切换后供货商端只能查看和提交处理意见，不能通过/驳回。确认继续？'
        : '切换后本网络 Owner 可通过/驳回；总部仍保留兜底审批权。确认继续？',
      '再次确认',
      { confirmButtonText: '确认切换', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  modeBusy.value = true
  try {
    const result = await supplyApi.setBindingApprovalMode(mode)
    approvalMode.value = result.approval_mode
    ElMessage.success(result.message)
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审批模式切换失败')
  } finally {
    modeBusy.value = false
  }
}

async function createDemoBinding() {
  if (demoBusy.value) return
  demoBusy.value = true
  try {
    const result = await supplyApi.demoBindingRequest()
    ElMessage.success(result.message)
    statusFilter.value = 'pending'
    await loadRequests()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '生成演示待审批失败')
  } finally {
    demoBusy.value = false
  }
}

async function approve(item: SupplyBindingRequest) {
  const roleLabel = isAdmin.value ? '总部审批' : '供货商 Owner 审批'
  const message = item.requester_role === 'store'
    ? `通过后将立即解除「${item.store_name}」与「${item.supplier_name}」的绑定。系统会校验未完成订单与锁定批次；历史订单、库存、批次和审计记录全部保留，门店需使用新的 ST 邀请码或重新分配。`
    : `通过后记录已受理「${item.supplier_name}」的调整申请。系统会校验该网络下未完成订单与锁定批次；现有门店绑定不会自动清空。`
  try {
    await ElMessageBox.confirm(message, `${roleLabel} · 通过申请`, {
      confirmButtonText: '继续',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await ElMessageBox.confirm(
      `请再次确认以「${reviewTarget.value}」身份通过 ${item.request_no}。审批结果会同步门店端、供货商端、绑定关系与审计日志。`,
      '二次确认',
      { confirmButtonText: '确认通过', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = item.id
  try {
    const result = await supplyApi.reviewBindingRequest(item.id, 'approve')
    ElMessage.success(result.message)
    detailOpen.value = false
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审批失败，请稍后重试')
  } finally {
    actionId.value = null
  }
}

async function reject(item: SupplyBindingRequest) {
  const roleLabel = isAdmin.value ? '总部审批' : '供货商 Owner 审批'
  let note = ''
  try {
    const result = await ElMessageBox.prompt(
      '驳回后原绑定关系保持不变，申请人可修改原因后重新提交。',
      `${roleLabel} · 驳回申请`,
      {
        confirmButtonText: '下一步',
        cancelButtonText: '取消',
        inputPlaceholder: '填写驳回原因，申请人会看到该备注',
        inputType: 'textarea',
        inputValidator: (value: string) => (value || '').trim().length > 0 || '请填写驳回原因',
      },
    )
    note = String(result.value || '').trim()
    await ElMessageBox.confirm(
      `请再次确认驳回 ${item.request_no}。驳回原因会同步到申请人，并写入审计。`,
      '二次确认',
      { confirmButtonText: '确认驳回', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = item.id
  try {
    const result = await supplyApi.reviewBindingRequest(item.id, 'reject', note)
    ElMessage.success(result.message)
    detailOpen.value = false
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '驳回失败，请稍后重试')
  } finally {
    actionId.value = null
  }
}

async function submitComment() {
  const item = detail.value
  const note = commentDraft.value.trim()
  if (!item) return
  if (!note) {
    ElMessage.warning('请填写处理意见/异议备注')
    return
  }
  commentBusy.value = true
  try {
    const result = await supplyApi.commentBindingRequest(item.id, note)
    detail.value = result.request
    commentDraft.value = ''
    ElMessage.success(result.message)
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '处理意见提交失败')
  } finally {
    commentBusy.value = false
  }
}

async function forceUnbind(item: SupplyBindingRequest) {
  if (!item.store_id) return
  try {
    await ElMessageBox.confirm(
      `即将强制解除「${item.store_name}」与「${item.supplier_name}」的绑定，并办结本店待审批申请。历史订单、库存、批次和审计记录全部保留。`,
      '总部强制解绑',
      { confirmButtonText: '继续', cancelButtonText: '取消', type: 'error' },
    )
    await ElMessageBox.confirm(
      '强制解绑只允许总部执行；解除后门店必须重新绑定。确认继续？',
      '再次确认',
      { confirmButtonText: '确认解绑', cancelButtonText: '取消', type: 'error' },
    )
  } catch {
    return
  }
  actionId.value = item.id
  try {
    await supplyApi.unbindStore(item.store_id)
    ElMessage.success('总部已强制解绑，并同步办结待审批申请')
    detailOpen.value = false
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '强制解绑失败')
  } finally {
    actionId.value = null
  }
}

async function reviewCustom(item: SupplyRequest, decision: 'approve' | 'reject') {
  let note = ''
  if (decision === 'reject') {
    try {
      const result = await ElMessageBox.prompt(
        `驳回「${item.ingredient_name}」的自定义食材？要货单状态与库存不会改变。`,
        '驳回自定义食材',
        {
          confirmButtonText: '确认驳回',
          cancelButtonText: '取消',
          inputPlaceholder: '填写驳回原因',
          inputType: 'textarea',
          inputValidator: (value: string) => (value || '').trim().length > 0 || '请填写驳回原因',
        },
      )
      note = String(result.value || '').trim()
    } catch {
      return
    }
  } else {
    try {
      await ElMessageBox.confirm(
        `通过后「${item.ingredient_name}」标记为总部已审核；要货单状态、接单/配货流转与库存保持不变。`,
        '通过自定义食材',
        { confirmButtonText: '确认通过', cancelButtonText: '取消', type: 'success' },
      )
    } catch {
      return
    }
  }
  customBusy.value = item.id
  try {
    const result = await supplyApi.reviewCustomIngredient(item.id, decision, note)
    ElMessage.success(result.message)
    reloadAll()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '自定义食材审核失败')
  } finally {
    customBusy.value = null
  }
}

function openDetail(item: SupplyBindingRequest) {
  detail.value = item
  commentDraft.value = ''
  detailOpen.value = true
}

function tone(status: string): string {
  return `tone-${status}`
}

function timeText(value: string | null): string {
  return value ? formatSupplyTime(value) : '待同步'
}

onMounted(() => {
  void loadRequests()
})
</script>

<template>
  <section class="approval-panel">
    <header class="approval-hero">
      <div>
        <span class="approval-kicker">
          {{ isAdmin ? (dualMode ? 'COMMAND · DUAL MODE' : 'COMMAND GOVERNANCE') : (dualMode ? 'SUPPLIER OWNER REVIEW' : 'SUPPLIER READ-ONLY') }}
        </span>
        <h2>{{ isAdmin ? '绑定关系与自定义食材审批' : '与我网络相关的绑定申请' }}</h2>
        <p v-if="isAdmin && dualMode">
          当前为双端模式：没有指挥台的部署由供货网络 Owner 终审，总部保留兜底审批权。通过/驳回均二次确认，并校验未完成订单与锁定批次。
        </p>
        <p v-else-if="isAdmin">
          当前为三端模式：供货商端只读，解绑/调整由总部终审。通过门店申请才会真正解除绑定；审批、强制解绑都会写入审计并同步门店端。
        </p>
        <p v-else-if="dualMode">
          当前为双端模式，最终审批权在本供货网络 Owner。{{ canReview ? '你是本网络 Owner，可对待审批申请通过/驳回；' : '你的账号只读，可提交处理意见；' }}结果会同步门店端与审计。
        </p>
        <p v-else>
          当前为三端模式，门店或本网络提交的申请在这里只读展示，最终审批权在总部；可提交处理意见/异议备注，审批结果会同步门店端和审计日志。
        </p>
      </div>
      <div class="approval-actions">
        <span class="scope-pill">
          <el-icon><Lock /></el-icon>
          {{ reviewerText }}
        </span>
        <div v-if="modeSwitchVisible" class="mode-switch" aria-label="切换绑定审批模式">
          <button
            type="button"
            :class="{ active: approvalMode === 'command' }"
            :disabled="modeBusy"
            @click="setMode('command')"
          >三端 · 总部终审</button>
          <button
            type="button"
            :class="{ active: approvalMode === 'supplier_owner' }"
            :disabled="modeBusy"
            @click="setMode('supplier_owner')"
          >双端 · Owner 终审</button>
        </div>
        <el-button
          v-if="isAdmin"
          :loading="demoBusy"
          @click="createDemoBinding"
        >
          <el-icon><Plus /></el-icon>生成演示待审批
        </el-button>
        <el-button :loading="listLoading || loading" @click="reloadAll">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
      </div>
    </header>
    <p v-if="isAdmin" class="mode-demo-note">
      当前演示模式：切换仅影响审批权归属演示，不改正式绑定；每次切换均二次确认并写审计，避免误触。
    </p>

    <section class="summary-grid">
      <article class="summary-card pending">
        <span>{{ dualMode ? '待供货商 Owner 审批' : '待总部审批' }}</span>
        <strong>{{ summary.pending }}</strong>
        <small>{{ dualMode ? (ownerConfigured ? '本网络 Owner 可终审' : '无 Owner 时门店按规则自助解绑') : '门店提交后总部立即可见' }}</small>
      </article>
      <article class="summary-card approved">
        <span>已通过</span>
        <strong>{{ summary.approved }}</strong>
        <small>含总部强制解绑办结</small>
      </article>
      <article class="summary-card rejected">
        <span>已驳回</span>
        <strong>{{ summary.rejected }}</strong>
        <small>原绑定不变，可重新申请</small>
      </article>
      <article class="summary-card withdrawn">
        <span>已撤回</span>
        <strong>{{ summary.withdrawn }}</strong>
        <small>申请人主动撤回</small>
      </article>
    </section>

    <div class="approval-grid">
      <article class="approval-card">
        <header class="card-head">
          <div>
            <span class="card-kicker">BINDING REQUESTS</span>
            <h3>解绑 / 调整申请</h3>
          </div>
          <span class="card-count">{{ visibleRequests.length }} 条</span>
        </header>

        <div class="status-tabs" role="tablist" aria-label="按申请状态筛选">
          <button
            v-for="tab in statusTabs"
            :key="tab.key"
            type="button"
            role="tab"
            class="status-tab"
            :class="{ active: statusFilter === tab.key }"
            :aria-selected="statusFilter === tab.key"
            @click="statusFilter = tab.key"
          >
            {{ tab.label }}<em>{{ tab.count }}</em>
          </button>
        </div>

        <div v-if="listLoading && !requests.length" class="panel-empty">
          <el-icon class="is-loading"><Loading /></el-icon>
          <strong>正在读取申请</strong>
        </div>
        <div v-else-if="!visibleRequests.length" class="panel-empty">
          <el-icon><Checked /></el-icon>
          <strong>暂无{{ statusFilter === 'all' ? '' : statusTabs.find((tab) => tab.key === statusFilter)?.label }}申请</strong>
          <p>{{ isAdmin ? '门店/供货商提交申请后会立即出现在这里，并显示导航角标。' : '本网络暂无相关申请；门店提交后会同步展示。' }}</p>
        </div>
        <div v-else class="request-list">
          <article
            v-for="item in visibleRequests"
            :key="item.id"
            class="request-item"
            :class="tone(item.status)"
          >
            <div class="request-top">
              <div class="request-title">
                <b class="mono">{{ item.request_no }}</b>
                <span class="type-chip">{{ item.request_type_label }}</span>
                <span class="status-chip" :class="tone(item.status)">{{ item.status_label }}</span>
              </div>
              <small>{{ timeText(item.created_at) }}</small>
            </div>
            <div class="request-grid">
              <div>
                <span>申请对象</span>
                <strong>{{ item.requester_role === 'store' ? item.store_name || '门店' : item.supplier_name || '供货网络' }}</strong>
                <small v-if="item.requester_role === 'store'">{{ item.store_code || '—' }} · {{ item.supplier_name || '未绑定网络' }}</small>
                <small v-else>供货网络 · {{ item.supplier_name }}</small>
              </div>
              <div>
                <span>申请人</span>
                <strong>{{ item.requester_name || '—' }}</strong>
                <small>{{ item.requester_role_label }} · {{ item.requester_phone_masked || '电话未留' }}</small>
              </div>
              <div>
                <span>申请原因</span>
                <strong class="reason-text">{{ item.reason || '未填写原因' }}</strong>
              </div>
              <div>
                <span>当前绑定</span>
                <strong class="binding-text">{{ item.before_binding || '绑定关系待同步' }}</strong>
              </div>
            </div>
            <footer class="request-foot">
              <span v-if="item.status === 'pending'" class="foot-hint">
                <el-icon><Clock /></el-icon>
                {{ dualMode ? (canReview ? '等待你以供货商 Owner 身份终审' : '供货网络 Owner 审批中，本账号仅可查看/提交意见') : '总部审批中，本网络仅可查看/提交意见' }}
              </span>
              <span v-else class="foot-hint done">
                <el-icon><CircleCheck /></el-icon>
                <template v-if="item.status === 'rejected'">
                  驳回原因：{{ item.review_note || '未填写' }}
                  · 审批人 {{ item.reviewer_name || '—' }}
                  · {{ timeText(item.reviewed_at) }}
                </template>
                <template v-else-if="item.status === 'approved'">
                  审批通过 · {{ item.reviewer_name || '—' }} · {{ timeText(item.reviewed_at) }}
                </template>
                <template v-else>
                  申请人已撤回<template v-if="item.updated_at"> · {{ timeText(item.updated_at) }}</template>
                </template>
              </span>
              <div class="request-actions">
                <el-button text @click="openDetail(item)">查看详情</el-button>
                <template v-if="(isAdmin || canReview) && item.status === 'pending'">
                  <el-button type="primary" :loading="actionId === item.id" @click="approve(item)">通过</el-button>
                  <el-button plain @click="reject(item)">驳回</el-button>
                </template>
              </div>
            </footer>
          </article>
        </div>
      </article>

      <article v-if="isAdmin" class="approval-card custom-card">
        <header class="card-head">
          <div>
            <span class="card-kicker">CUSTOM SKU REVIEW</span>
            <h3>自定义食材待审核</h3>
          </div>
          <span class="card-count">{{ pendingCustom.length }} 条待审</span>
        </header>
        <p class="custom-note">
          门店在标准食材库未命中时才可自定义录入；此处与门店端自定义食材状态同源。已归入标准库的食材（如鲳鱼）不会出现在待审核。
        </p>
        <div v-if="!pendingCustom.length" class="panel-empty compact">
          <el-icon><CircleCheck /></el-icon>
          <strong>暂无待审核自定义食材</strong>
          <p>标准食材库命中时不会生成待审记录。</p>
        </div>
        <div v-else class="custom-list">
          <article v-for="item in pendingCustom" :key="item.id" class="custom-item">
            <div class="custom-top">
              <b>{{ item.ingredient_name }}</b>
              <span>
                {{ item.category_label }} ·
                {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
              </span>
            </div>
            <p>{{ item.store_name }} · {{ item.request_no }}</p>
            <small>{{ item.note || '未填写备注' }}</small>
            <div class="custom-actions">
              <el-button size="small" type="primary" :loading="customBusy === item.id" @click="reviewCustom(item, 'approve')">通过</el-button>
              <el-button size="small" plain @click="reviewCustom(item, 'reject')">驳回</el-button>
            </div>
          </article>
        </div>
        <div v-if="handledCustom.length" class="custom-history">
          <span>最近已审核</span>
          <div v-for="item in handledCustom" :key="item.id" class="custom-history-row">
            <b>{{ item.ingredient_name }}</b>
            <em :class="item.ingredient_review_status">{{ item.ingredient_review_status_label }}</em>
          </div>
        </div>
      </article>
    </div>

    <el-dialog v-model="detailOpen" title="申请详情" width="min(94vw, 620px)" append-to-body>
      <div v-if="detail" class="detail-body">
        <div class="detail-head">
          <div>
            <span>{{ detail.request_no }}</span>
            <strong>{{ detail.request_type_label }}</strong>
          </div>
          <span class="status-chip" :class="tone(detail.status)">{{ detail.status_label }}</span>
        </div>
        <dl class="detail-grid">
          <div><dt>申请对象</dt><dd>{{ detail.requester_role === 'store' ? detail.store_name : detail.supplier_name }}</dd></div>
          <div><dt>申请人</dt><dd>{{ detail.requester_name }} · {{ detail.requester_phone_masked || '电话未留' }}</dd></div>
          <div><dt>申请时间</dt><dd>{{ timeText(detail.created_at) }}</dd></div>
          <div><dt>当前绑定</dt><dd>{{ detail.before_binding || '—' }}</dd></div>
          <div><dt>审批模式</dt><dd>{{ detail.approval_mode_label }}</dd></div>
          <div><dt>审批角色</dt><dd>{{ detail.reviewer_role_label || (dualMode ? '供货网络 Owner' : '总部指挥台') }}</dd></div>
          <div><dt>审批人</dt><dd>{{ detail.reviewer_name || (detail.status === 'pending' ? '待审批' : '—') }}</dd></div>
          <div><dt>审批时间</dt><dd>{{ detail.status === 'pending' ? '待审批' : timeText(detail.reviewed_at) }}</dd></div>
          <div class="wide"><dt>申请原因</dt><dd>{{ detail.reason || '未填写' }}</dd></div>
          <div class="wide"><dt>审批结果</dt><dd>{{ detail.after_binding || (dualMode ? '待供货商 Owner 审批' : '待总部审批') }}</dd></div>
          <div class="wide"><dt>{{ detail.status === 'rejected' ? '驳回原因' : '审批备注' }}</dt><dd>{{ detail.review_note || '—' }}</dd></div>
          <div v-if="detail.supplier_note" class="wide supplier-opinion">
            <dt>供货商处理意见/异议</dt>
            <dd>{{ detail.supplier_note }}<template v-if="detail.supplier_noted_by_name"> · {{ detail.supplier_noted_by_name }}</template><template v-if="detail.supplier_noted_at"> · {{ timeText(detail.supplier_noted_at) }}</template></dd>
          </div>
        </dl>
        <div v-if="canComment && detail.status === 'pending'" class="opinion-form">
          <label>
            <span>供货商处理意见 / 异议备注</span>
            <el-input
              v-model="commentDraft"
              type="textarea"
              :rows="2"
              maxlength="300"
              show-word-limit
              placeholder="可填写核实情况、异议或补充说明；只留痕，不改变审批状态"
            />
          </label>
          <el-button type="primary" plain :loading="commentBusy" @click="submitComment">提交处理意见</el-button>
        </div>
        <div v-if="isAdmin && detail.status === 'pending' && detail.requester_role === 'store'" class="force-zone">
          <div>
            <strong>总部强制解绑</strong>
            <p>仅总部权限；立即解除绑定并办结本店待审批申请，历史订单/库存/审计保留。</p>
          </div>
          <el-button type="danger" plain :loading="actionId === detail.id" @click="forceUnbind(detail)">强制解绑</el-button>
        </div>
        <div v-if="isAdmin && detail.status === 'approved' && detail.requester_role === 'store'" class="rebind-guide">
          解绑已通过。门店需使用新的 ST 邀请码，或在
          <button type="button" @click="detailOpen = false; emit('navigate', 'command-invites')">双邀请码管理</button>
          生成新码后重新绑定。
        </div>
      </div>
      <template #footer>
        <div class="detail-footer">
          <el-button @click="detailOpen = false">关闭</el-button>
          <template v-if="(isAdmin || canReview) && detail?.status === 'pending'">
            <el-button plain @click="detail && reject(detail)">驳回</el-button>
            <el-button
              type="primary"
              :loading="actionId === detail?.id"
              @click="detail && approve(detail)"
            >{{ detail?.requester_role === 'store' ? '通过并解绑' : '通过申请' }}</el-button>
          </template>
        </div>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.approval-panel { display: flex; flex-direction: column; gap: 16px; color: #142b25; }
.approval-hero {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 20px;
  padding: 22px 24px; border: 1px solid rgba(36, 92, 70, 0.12); border-radius: 20px;
  background: radial-gradient(circle at 100% 0%, rgba(163, 219, 190, 0.28), transparent 38%), linear-gradient(135deg, #f7fdf9, #eef8f1 72%, #e8f4ec);
  box-shadow: 0 16px 40px rgba(30, 82, 58, 0.08);
}
.approval-kicker { color: #2f7b5c; font-size: 10px; font-weight: 800; letter-spacing: 0.16em; }
.approval-hero h2 { margin: 6px 0 7px; color: #133b2b; font-size: 24px; letter-spacing: -0.02em; }
.approval-hero p { max-width: 760px; margin: 0; color: #688173; font-size: 12px; line-height: 1.7; }
.approval-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.scope-pill { display: inline-flex; align-items: center; gap: 5px; padding: 7px 10px; border: 1px solid rgba(47, 123, 92, 0.18); border-radius: 999px; background: rgba(255, 255, 255, 0.7); color: #2f6b50; font-size: 10px; font-weight: 700; white-space: nowrap; }
.mode-demo-note { margin: -4px 0 0; padding: 7px 10px; border: 1px dashed rgba(179, 134, 58, 0.34); border-radius: 9px; color: #7e6229; background: #fffaf0; font-size: 9px; line-height: 1.55; }

.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.summary-card { padding: 16px 18px; border: 1px solid rgba(36, 92, 70, 0.11); border-radius: 16px; background: rgba(255, 255, 255, 0.82); box-shadow: 0 10px 24px rgba(30, 82, 58, 0.05); }
.summary-card span { color: #6b8276; font-size: 11px; font-weight: 700; }
.summary-card strong { display: block; margin: 6px 0 3px; color: #163b2b; font-size: 26px; line-height: 1.1; }
.summary-card small { color: #8a9e93; font-size: 9px; }
.summary-card.pending { border-color: rgba(214, 158, 68, 0.28); background: linear-gradient(145deg, #fffef8, #fff8e8); }
.summary-card.pending strong { color: #a56b1b; }
.summary-card.approved strong { color: #27805f; }
.summary-card.rejected strong { color: #b45b48; }
.summary-card.withdrawn strong { color: #75857c; }

.approval-grid { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(280px, 0.8fr); gap: 14px; align-items: start; }
.approval-card { min-width: 0; padding: 18px; border: 1px solid rgba(36, 92, 70, 0.11); border-radius: 18px; background: rgba(255, 255, 255, 0.88); box-shadow: 0 14px 34px rgba(30, 82, 58, 0.06); }
.card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.card-kicker { color: #4d8d70; font-size: 9px; font-weight: 800; letter-spacing: 0.14em; }
.card-head h3 { margin: 4px 0 0; color: #173d2d; font-size: 17px; }
.card-count { padding: 5px 9px; border-radius: 999px; background: #eef7f1; color: #39745a; font-size: 10px; font-weight: 700; white-space: nowrap; }

.status-tabs { display: flex; gap: 6px; margin: 14px 0 12px; overflow-x: auto; }
.status-tab { display: inline-flex; align-items: center; gap: 5px; padding: 7px 10px; border: 1px solid transparent; border-radius: 999px; background: #f2f8f4; color: #60796c; font-size: 10px; font-weight: 700; cursor: pointer; white-space: nowrap; }
.status-tab em { font-style: normal; opacity: 0.7; }
.status-tab.active { border-color: rgba(45, 118, 86, 0.24); background: #e3f4e9; color: #226b4d; }

.panel-empty { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 42px 14px; text-align: center; color: #8a9d93; }
.panel-empty .el-icon { color: #4f9b78; font-size: 26px; }
.panel-empty strong { color: #3f6352; font-size: 12px; }
.panel-empty p { max-width: 360px; margin: 0; font-size: 10px; line-height: 1.6; }
.panel-empty.compact { padding: 24px 10px; }

.request-list { display: flex; flex-direction: column; gap: 10px; }
.request-item { padding: 13px 14px; border: 1px solid rgba(41, 101, 75, 0.11); border-left: 3px solid #c8d8cf; border-radius: 12px; background: #fcfffd; }
.request-item.tone-pending { border-left-color: #d9a244; background: linear-gradient(135deg, #fffefb, #fffaf0); }
.request-item.tone-approved { border-left-color: #3c9b72; }
.request-item.tone-rejected { border-left-color: #c56c57; }
.request-item.tone-withdrawn { border-left-color: #98a79f; }
.request-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.request-title { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; min-width: 0; }
.request-title b { color: #244f3b; font-size: 11px; }
.request-top small { color: #8b9c93; font-size: 9px; white-space: nowrap; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; letter-spacing: 0.02em; }
.type-chip, .status-chip { padding: 3px 7px; border-radius: 999px; font-size: 9px; font-weight: 700; }
.type-chip { background: #eef6f1; color: #4d7b65; }
.status-chip.tone-pending { background: #fff3d8; color: #9a6518; }
.status-chip.tone-approved { background: #e3f7ec; color: #237957; }
.status-chip.tone-rejected { background: #fcebe7; color: #a44f3a; }
.status-chip.tone-withdrawn { background: #edf1ee; color: #687a70; }

.request-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 9px 14px; margin-top: 11px; }
.request-grid > div { min-width: 0; }
.request-grid span { display: block; margin-bottom: 3px; color: #8b9d93; font-size: 9px; }
.request-grid strong { display: block; color: #294f3d; font-size: 11px; font-weight: 650; line-height: 1.5; }
.request-grid small { display: block; margin-top: 2px; color: #8d9f95; font-size: 9px; line-height: 1.45; }
.reason-text { max-height: 42px; overflow: hidden; }
.binding-text { font-weight: 600; color: #416d57; }
.request-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 11px; padding-top: 9px; border-top: 1px dashed rgba(70, 112, 91, 0.16); }
.foot-hint { display: inline-flex; align-items: center; gap: 4px; color: #8c9e94; font-size: 9px; line-height: 1.45; }
.foot-hint.done { color: #54816a; }
.request-actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
.request-actions :deep(.el-button) { margin-left: 0; }

.custom-note { margin: 10px 0 12px; color: #7d9287; font-size: 10px; line-height: 1.6; }
.custom-list { display: flex; flex-direction: column; gap: 9px; }
.custom-item { padding: 11px; border: 1px solid rgba(214, 158, 68, 0.2); border-radius: 11px; background: #fffdf7; }
.custom-top { display: flex; justify-content: space-between; gap: 8px; }
.custom-top b { color: #4b3a20; font-size: 12px; }
.custom-top span { color: #9a7440; font-size: 9px; }
.custom-item p { margin: 5px 0 2px; color: #7c6b52; font-size: 9px; }
.custom-item small { color: #988a75; font-size: 9px; line-height: 1.5; }
.custom-actions { display: flex; justify-content: flex-end; margin-top: 8px; }
.custom-actions :deep(.el-button) { margin-left: 4px; }
.custom-history { margin-top: 12px; padding-top: 9px; border-top: 1px dashed rgba(115, 145, 129, 0.22); }
.custom-history > span { color: #93a39a; font-size: 8.5px; font-weight: 700; }
.custom-history-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 5px; }
.custom-history-row b { color: #506e5e; font-size: 9.5px; }
.custom-history-row em { padding: 2px 6px; border-radius: 999px; background: #edf5f0; color: #5f7c6c; font-size: 8px; font-style: normal; }
.custom-history-row em.approved { background: #e5f7ed; color: #247958; }
.custom-history-row em.rejected { background: #fcebe6; color: #a34f3a; }

.detail-body { display: flex; flex-direction: column; gap: 14px; }
.detail-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-bottom: 10px; border-bottom: 1px solid rgba(48, 96, 73, 0.13); }
.detail-head span { color: #7d9387; font-size: 10px; }
.detail-head strong { display: block; margin-top: 2px; color: #214b37; font-size: 16px; }
.detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 16px; margin: 0; }
.detail-grid > div { min-width: 0; }
.detail-grid .wide { grid-column: 1 / -1; }
.detail-grid dt { margin-bottom: 3px; color: #8b9e94; font-size: 9px; }
.detail-grid dd { margin: 0; color: #345c48; font-size: 11px; line-height: 1.6; word-break: break-word; }
.force-zone { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 11px 12px; border: 1px solid #f0d5cc; border-radius: 10px; background: #fff8f5; }
.force-zone strong { color: #a94e39; font-size: 11px; }
.force-zone p { margin: 3px 0 0; color: #a8887d; font-size: 9px; line-height: 1.5; }
.rebind-guide { padding: 10px 12px; border-radius: 10px; background: #edf8f1; color: #3c7158; font-size: 10px; line-height: 1.65; }
.rebind-guide button { padding: 0; border: 0; background: none; color: #1f7552; font: inherit; font-weight: 700; text-decoration: underline; cursor: pointer; }
.detail-footer { display: flex; justify-content: flex-end; gap: 6px; }
.detail-footer :deep(.el-button) { margin-left: 0; }
.supplier-opinion dd { color: #805a2c; }
.opinion-form { display: flex; flex-direction: column; gap: 8px; padding: 12px; border: 1px solid rgba(47, 123, 92, 0.16); border-radius: 12px; background: #f7fcf8; }
.opinion-form label { display: flex; flex-direction: column; gap: 5px; }
.opinion-form label span { color: #527360; font-size: 10px; font-weight: 700; }
.opinion-form :deep(.el-button) { align-self: flex-end; margin-left: 0; }

.mode-switch { display: inline-flex; padding: 3px; border: 1px solid rgba(47, 123, 92, 0.16); border-radius: 999px; background: rgba(255, 255, 255, 0.72); }
.mode-switch button { padding: 6px 9px; border: 0; border-radius: 999px; background: transparent; color: #71867a; font-size: 9px; font-weight: 700; cursor: pointer; white-space: nowrap; }
.mode-switch button.active { background: #226b4d; color: #fff; }
.mode-switch button:disabled { cursor: wait; opacity: 0.65; }

@media (max-width: 1080px) {
  .approval-grid { grid-template-columns: 1fr; }
  .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

@media (max-width: 680px) {
  .approval-hero { flex-direction: column; padding: 17px; }
  .approval-actions { width: 100%; justify-content: space-between; flex-wrap: wrap; }
  .mode-switch { order: 3; width: 100%; }
  .mode-switch button { flex: 1; }
  .summary-grid { gap: 8px; }
  .summary-card { padding: 12px; }
  .summary-card strong { font-size: 21px; }
  .approval-card { padding: 13px; }
  .request-grid { grid-template-columns: 1fr; }
  .request-foot { align-items: flex-start; flex-direction: column; }
  .request-actions { width: 100%; justify-content: flex-end; }
  .detail-grid { grid-template-columns: 1fr; }
  .force-zone { align-items: flex-start; flex-direction: column; }
}
</style>
