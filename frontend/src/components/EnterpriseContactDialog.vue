<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Connection,
  Lock,
  Message,
  OfficeBuilding,
  Phone,
  Shop,
  UserFilled,
  Warning,
} from '@element-plus/icons-vue'
import { supplyApi } from '@/api'
import { ApiError } from '@/api/client'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import type { SupplyBindingRequest, SupplySession } from '@/api/types'
import { formatSupplyTime } from '@/utils/supply'

const props = defineProps<{ modelValue: boolean; identity?: SupplySession | null }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; saved: [] }>()

const portal = useSupplyPortalStore()
const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})
const saving = ref(false)
const releaseLoading = ref(false)
const requestLoading = ref(false)
const releaseReason = ref('')
const bindingRequests = ref<SupplyBindingRequest[]>([])
const form = reactive({
  contact_name: '',
  phone: '',
  email: '',
  business_hours: '',
  receiving_note: '',
  display_note: '',
  service_hours: '',
  supply_note: '',
})

const role = computed(() => props.identity?.role || portal.role)
const isAdmin = computed(() => role.value === 'admin')
const isStore = computed(() => role.value === 'store')
const isSupplier = computed(() => role.value === 'supplier')
const latestRequest = computed<SupplyBindingRequest | null>(() => {
  const local = bindingRequests.value[0]
  if (local) return local
  return props.identity?.latest_binding_request || null
})
const pendingRequest = computed(
  () => bindingRequests.value.find((item) => item.status === 'pending') || null,
)
const historyRequests = computed(() => bindingRequests.value.slice(0, 6))
const unbindPending = computed(() => Boolean(pendingRequest.value))
const latestResult = computed(() => {
  const item = latestRequest.value
  if (!item || item.status === 'pending') return null
  return item
})
const approvalMode = computed(
  () => props.identity?.binding_approval_mode || portal.identity?.binding_approval_mode || 'command',
)
const dualMode = computed(() => approvalMode.value === 'supplier_owner')
const ownerConfigured = computed(
  () => props.identity?.supplier_owner_configured ?? portal.identity?.supplier_owner_configured ?? true,
)
const selfServiceFallback = computed(
  () => dualMode.value && !ownerConfigured.value,
)
const reviewerLabel = computed(() => {
  if (!dualMode.value) return '总部指挥台'
  return ownerConfigured.value ? '供货商 Owner' : '门店自助解绑'
})
const bindingBlockers = computed(
  () => props.identity?.binding_blockers || portal.identity?.binding_blockers || null,
)
const selfServiceBlocked = computed(
  () => selfServiceFallback.value && Boolean(bindingBlockers.value?.blocked),
)

const roleTitle = computed(() => {
  if (isAdmin.value) return '指挥台联系资料'
  return isStore.value ? '门店联系资料' : '供货网络联系资料'
})

const bindingTitle = computed(() => {
  if (isAdmin.value) return '指挥台 · 全局数据权限'
  if (isStore.value) return props.identity?.store_name || props.identity?.binding_notice || '当前门店'
  return props.identity?.supplier_name || props.identity?.network_name || '当前供货网络'
})

const storeCode = computed(() => props.identity?.store?.code || '—')
const boundAt = computed(() =>
  props.identity?.store?.supplier_bound_at
    ? formatSupplyTime(props.identity.store.supplier_bound_at)
    : '待同步',
)
const canRequestUnbind = computed(
  () => !isAdmin.value && (Boolean(props.identity?.is_bound) || Boolean(props.identity?.supplier_id)),
)

function fillForm() {
  const identity = props.identity
  const contact = identity?.contact || {}
  form.contact_name =
    contact.contact_name || identity?.user?.display_name || identity?.account_name || ''
  form.phone = contact.phone || identity?.user?.phone || ''
  form.email = identity?.user?.email || ''
  form.business_hours = contact.business_hours || ''
  form.receiving_note = contact.receiving_note || ''
  form.display_note = contact.display_note || ''
  form.service_hours = contact.service_hours || ''
  form.supply_note = contact.supply_note || ''
}

async function loadBindingRequests() {
  if (isAdmin.value) return
  requestLoading.value = true
  try {
    const data = await supplyApi.bindingRequests({})
    bindingRequests.value = data.items
    portal.pendingBindingCount = data.summary.pending_count
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '申请状态加载失败')
  } finally {
    requestLoading.value = false
  }
}

watch(visible, (open) => {
  if (open) {
    fillForm()
    releaseReason.value = ''
    void loadBindingRequests()
  }
})

function maskPhone(value?: string | null): string {
  const phone = String(value || '')
  if (phone.length < 7) return phone || '电话待补充'
  return `${phone.slice(0, 3)}****${phone.slice(-4)}`
}

function requestTone(status: string): string {
  return `tone-${status}`
}

function requestTime(item: SupplyBindingRequest | null): string {
  return item?.created_at ? formatSupplyTime(item.created_at) : '待同步'
}

function validate(): string {
  if (!form.contact_name.trim()) return '联系人不能为空'
  if (!form.phone.trim()) return '联系电话不能为空'
  if (!/\d{5,}/.test(form.phone)) return '联系电话格式不正确'
  if (isAdmin.value && form.email.trim() && !/^[^@\s]{1,64}@[^@\s]{1,120}\.[A-Za-z]{2,8}$/.test(form.email.trim())) {
    return '通知邮箱格式不正确'
  }
  return ''
}

async function save() {
  const message = validate()
  if (message) {
    ElMessage.warning(message)
    return
  }
  const payload: Record<string, string> = {
    contact_name: form.contact_name.trim(),
    phone: form.phone.trim(),
  }
  if (isStore.value) {
    payload.business_hours = form.business_hours.trim()
    payload.receiving_note = form.receiving_note.trim()
    payload.display_note = form.display_note.trim()
  } else if (isSupplier.value) {
    payload.service_hours = form.service_hours.trim()
    payload.supply_note = form.supply_note.trim()
  } else {
    payload.email = form.email.trim()
  }
  saving.value = true
  try {
    const data = await supplyApi.updateContact(payload)
    portal.applyIdentity(data.session)
    ElMessage.success('联系资料已更新')
    emit('saved')
    visible.value = false
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '联系资料更新失败')
  } finally {
    saving.value = false
  }
}

async function requestUnbind() {
  if (unbindPending.value) {
    ElMessage.info('解绑/调整申请正在审批，审批前绑定关系保持不变')
    return
  }
  if (releaseReason.value.length > 300) {
    ElMessage.warning('申请原因不能超过 300 字')
    return
  }
  if (isStore.value && selfServiceBlocked.value) {
    ElMessage.error(bindingBlockers.value?.message || '存在未完成订单/锁定批次，需先处理或由供货商确认')
    return
  }
  try {
    await ElMessageBox.confirm(
      isStore.value
        ? (selfServiceFallback.value
          ? `当前网络未配置供货商 Owner，将立即解除「${props.identity?.store_name || '本店'}」的绑定。系统会校验未完成订单与锁定批次；历史订单、库存、批次与审计全部保留。`
          : `将向${reviewerLabel.value}提交「${props.identity?.store_name || '本店'}」的解绑/调整申请。审批前绑定关系、订单、库存与审计记录均保持不变；通过后需使用新的 ST 邀请码或重新分配。`)
        : `将向${reviewerLabel.value}提交供货网络调整申请。审批前供货网络与门店绑定关系保持不变。`,
      isStore.value ? '发起解绑 / 调整绑定申请' : '申请调整绑定关系',
      { confirmButtonText: selfServiceFallback.value ? '确认自助解绑' : `提交${reviewerLabel.value}审批`, cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  releaseLoading.value = true
  try {
    const data = await supplyApi.requestUnbind(
      releaseReason.value.trim(),
      isStore.value ? 'unbind' : 'adjust',
    )
    portal.applyIdentity(data.session)
    releaseReason.value = ''
    await loadBindingRequests()
    ElMessage.success(data.message)
    emit('saved')
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '解绑申请提交失败')
  } finally {
    releaseLoading.value = false
  }
}

async function withdrawRequest() {
  const item = pendingRequest.value
  if (!item) return
  try {
    await ElMessageBox.confirm(
      '撤回后本次申请作废，绑定关系保持不变；可修改原因后重新提交。',
      '撤回解绑/调整申请',
      { confirmButtonText: '确认撤回', cancelButtonText: '保留申请', type: 'warning' },
    )
  } catch {
    return
  }
  releaseLoading.value = true
  try {
    const data = await supplyApi.withdrawBindingRequest(item.id)
    await loadBindingRequests()
    ElMessage.success(data.message)
    emit('saved')
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '撤回失败，请稍后重试')
  } finally {
    releaseLoading.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    class="enterprise-contact-dialog"
    width="min(94vw, 640px)"
    :close-on-click-modal="false"
    append-to-body
  >
    <template #header>
      <div class="contact-head">
        <span class="contact-mark" :class="{ supplier: isSupplier, admin: isAdmin }">
          <el-icon><OfficeBuilding v-if="!isStore" /><Shop v-else /></el-icon>
        </span>
        <div>
          <strong>个人与联系资料</strong>
          <small>{{ roleTitle }} · 修改后同步企业顶栏、门店卡片与审计操作人</small>
        </div>
      </div>
    </template>

    <div class="contact-body">
      <section class="binding-card">
        <div class="binding-copy">
          <span class="binding-kicker"><el-icon><Connection /></el-icon> 当前绑定关系</span>
          <strong>{{ bindingTitle }}</strong>
          <template v-if="isStore">
            <p v-if="identity?.is_bound">门店码 {{ storeCode }} · 绑定供货商 {{ identity?.supplier_name || '未绑定供货网络' }}</p>
            <p v-else>门店码 {{ storeCode }} · 当前未绑定供货网络，可凭新 ST 邀请码重新绑定</p>
            <p v-if="identity?.is_bound">绑定时间 {{ boundAt }} · 联系人 {{ form.contact_name || identity?.account_name || '—' }} · {{ maskPhone(form.phone) }}</p>
            <p v-else>联系人 {{ form.contact_name || identity?.account_name || '—' }} · {{ maskPhone(form.phone) }}</p>
            <p>收货时间 {{ form.business_hours || '未设置' }} · 数据范围仅本店，不展示其他门店与供货商库存。</p>
          </template>
          <p v-else-if="isSupplier">
            网络 ID：SUP-{{ String(identity?.supplier_id || '—').padStart(4, '0') }} · 绑定门店：{{ identity?.bound_store_count || 0 }} 家
          </p>
          <p v-else>管理员角色不可在此切换；账号权限由后台统一维护。</p>
        </div>
        <span class="binding-lock" :class="{ unbound: isStore && !identity?.is_bound }">
          <el-icon><Lock /></el-icon>
          {{ isStore && !identity?.is_bound ? '已解绑' : '只读' }}
        </span>
      </section>

      <div v-if="identity?.binding_notice" class="bound-hint">
        <span class="bound-dot" />
        <span>{{ identity.binding_notice }}</span>
      </div>

      <section class="contact-form-card">
        <div class="form-section-title">
          <el-icon><UserFilled /></el-icon>
          <span>联系人与服务信息</span>
        </div>
        <div class="contact-grid">
          <label class="contact-field">
            <span>联系人 <em>*</em></span>
            <el-input v-model="form.contact_name" maxlength="40" placeholder="对外展示的联系人" />
          </label>
          <label class="contact-field">
            <span><el-icon><Phone /></el-icon> 联系电话 <em>*</em></span>
            <el-input v-model="form.phone" maxlength="30" placeholder="供货协同联系电话" />
          </label>
          <template v-if="isStore">
            <label class="contact-field">
              <span>营业 / 收货时间</span>
              <el-input v-model="form.business_hours" maxlength="80" placeholder="例如：07:30-21:00" />
            </label>
            <label class="contact-field">
              <span>门店展示备注</span>
              <el-input v-model="form.display_note" maxlength="300" placeholder="选填，展示在门店卡片" />
            </label>
            <label class="contact-field field-wide">
              <span>收货注意事项</span>
              <el-input
                v-model="form.receiving_note"
                type="textarea"
                :rows="2"
                maxlength="300"
                placeholder="例如：后门收货，冷链到货请先测温"
              />
            </label>
          </template>
          <template v-else-if="isSupplier">
            <label class="contact-field">
              <span>配送 / 客服时间</span>
              <el-input v-model="form.service_hours" maxlength="80" placeholder="例如：06:30-18:30" />
            </label>
            <label class="contact-field field-wide">
              <span>供货备注</span>
              <el-input
                v-model="form.supply_note"
                type="textarea"
                :rows="2"
                maxlength="300"
                placeholder="例如：生鲜优先冷链直配，临期批次随车附效期单"
              />
            </label>
          </template>
          <label v-else class="contact-field field-wide">
            <span><el-icon><Message /></el-icon> 通知邮箱</span>
            <el-input v-model="form.email" maxlength="120" placeholder="接收系统通知的邮箱" />
          </label>
        </div>
        <p class="immutable-tip">
          门店/供货商名称、角色、ID 与绑定关系不可直接修改；如需变更，请联系管理员审批或使用新的邀请码重新绑定。
        </p>
      </section>

      <section
        v-if="!isAdmin && (canRequestUnbind || latestRequest)"
        class="release-card"
        :class="{ pending: unbindPending, approved: latestResult?.status === 'approved', rejected: latestResult?.status === 'rejected' }"
      >
        <div class="release-head">
          <div>
            <strong>
              <el-icon><Warning /></el-icon>
              {{ unbindPending ? `解绑 / 调整申请 · 待${reviewerLabel}审批` : '需要更换绑定关系？' }}
            </strong>
            <p>
              这里与「保存联系资料」是两件事：保存只更新联系人信息，不会改变绑定；解绑/调整按当前
              {{ dualMode ? '双端' : '三端' }}模式提交{{ reviewerLabel }}处理。
            </p>
          </div>
          <span class="release-status-chip" :class="requestTone(latestRequest?.status || 'none')">
            {{ latestRequest?.status_label || '未提交申请' }}
          </span>
        </div>

        <div v-if="requestLoading" class="release-loading">
          <el-icon class="is-loading"><Loading /></el-icon> 正在读取总部审批状态…
        </div>

        <template v-else-if="unbindPending && pendingRequest">
          <div class="pending-request">
            <div>
              <span>申请单号</span>
              <b class="mono">{{ pendingRequest.request_no }}</b>
            </div>
            <div>
              <span>提交时间</span>
              <b>{{ requestTime(pendingRequest) }}</b>
            </div>
            <div>
              <span>申请原因</span>
              <b>{{ pendingRequest.reason || '未填写原因' }}</b>
            </div>
            <div>
              <span>当前绑定</span>
              <b>{{ pendingRequest.before_binding || '绑定关系待同步' }}</b>
            </div>
          </div>
          <div class="release-actions">
            <span class="release-hint">
              <el-icon><Lock /></el-icon>
              {{ reviewerLabel }}终审前不会自动解绑，也不会清空历史订单、库存与审计。
            </span>
            <div>
              <el-button :loading="requestLoading" @click="loadBindingRequests">刷新状态</el-button>
              <el-button :loading="releaseLoading" plain type="danger" @click="withdrawRequest">撤回申请</el-button>
            </div>
          </div>
        </template>

        <template v-else>
          <div v-if="latestResult" class="latest-result" :class="requestTone(latestResult.status)">
            <div>
              <strong>
                {{ latestResult.reviewer_role === 'store_self_service' ? '已自助解绑' : latestResult.status === 'approved' ? `${reviewerLabel}已通过申请` : latestResult.status === 'rejected' ? `${reviewerLabel}已驳回申请` : '申请已撤回' }}
              </strong>
              <p v-if="latestResult.status === 'approved' && isStore">
                绑定已解除。请使用新的 ST 邀请码重新绑定，或联系{{ dualMode ? '供货商 Owner/总部' : '总部' }}在「供货网络绑定」中重新分配。历史订单、库存、审计全部保留。
              </p>
              <p v-else-if="latestResult.status === 'approved'">
                调整申请已受理。具体门店绑定由{{ dualMode ? '供货商 Owner/总部' : '总部' }}重新分配，历史订单、库存与审计不受影响。
              </p>
              <p v-else-if="latestResult.status === 'rejected'">
                驳回原因：{{ latestResult.review_note || '未填写' }}。可修改申请原因后重新提交。
              </p>
              <p v-else>申请已撤回，绑定关系保持不变；可修改原因后重新提交。</p>
              <small>审批人：{{ latestResult.reviewer_name || reviewerLabel }}<template v-if="latestResult.reviewer_role_label"> · {{ latestResult.reviewer_role_label }}</template> · {{ latestResult.reviewed_at ? formatSupplyTime(latestResult.reviewed_at) : '时间待同步' }}</small>
            </div>
            <span class="status-badge" :class="requestTone(latestResult.status)">{{ latestResult.status_label }}</span>
          </div>

          <div v-if="canRequestUnbind" class="release-form">
            <label>
              <span>申请原因 / 备注</span>
              <el-input
                v-model="releaseReason"
                type="textarea"
                :rows="2"
                maxlength="300"
                show-word-limit
                placeholder="例如：门店搬迁后供货范围变化，申请调整供货网络"
              />
            </label>
            <div class="release-actions">
              <span class="release-hint">
                <el-icon><InfoFilled /></el-icon>
                <template v-if="selfServiceFallback && bindingBlockers?.blocked">
                  {{ bindingBlockers.message }}。当前有 {{ bindingBlockers.open_order_count }} 个未完成订单、{{ bindingBlockers.locked_batches }} 个锁定批次。
                </template>
                <template v-else-if="selfServiceFallback">
                  当前网络未配置供货商 Owner；无未完成订单/锁定批次时，门店可自助解绑。
                </template>
                <template v-else>
                  提交后{{ reviewerLabel }}立即出现待办；门店/供货商不能单方面解绑。
                </template>
              </span>
              <el-button
                type="primary"
                plain
                :loading="releaseLoading"
                :disabled="selfServiceBlocked"
                @click="requestUnbind"
              >
                {{ isStore ? (selfServiceFallback ? '校验并自助解绑' : '发起解绑 / 调整绑定申请') : '发起调整申请' }}
              </el-button>
            </div>
          </div>
          <div v-else class="rebind-only">
            <el-icon><InfoFilled /></el-icon>
            当前未绑定供货网络，暂不能提交解绑申请。请使用总部/供货商生成的 ST 邀请码重新绑定。
          </div>
        </template>

        <div v-if="historyRequests.length > 1 || (historyRequests.length === 1 && !unbindPending)" class="request-history">
          <span class="history-label">申请记录</span>
          <div v-for="item in historyRequests" :key="item.id" class="history-row">
            <b class="mono">{{ item.request_no }}</b>
            <span>{{ requestTime(item) }}</span>
            <em :class="requestTone(item.status)">{{ item.status_label }}</em>
          </div>
        </div>
      </section>
    </div>

    <template #footer>
      <div class="contact-footer">
        <span>「保存联系资料」只更新联系人/电话并写审计，不改变绑定关系；解绑/调整按当前{{ dualMode ? '双端' : '三端' }}模式单独提交{{ reviewerLabel }}处理。</span>
        <div>
          <el-button @click="visible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存联系资料</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script lang="ts">
export default { name: 'EnterpriseContactDialog' }
</script>

<style scoped>
.contact-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.contact-mark {
  display: inline-grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 14px;
  color: #1d684f;
  background: linear-gradient(145deg, #eafaf1, #bfe8d4);
}
.contact-mark.supplier {
  color: #8a6124;
  background: linear-gradient(145deg, #fff4da, #efd7a5);
}
.contact-mark.admin {
  color: #3c6278;
  background: linear-gradient(145deg, #edf7fb, #c6e0ea);
}
.contact-head strong {
  display: block;
  color: #194436;
  font-size: 17px;
}
.contact-head small {
  display: block;
  margin-top: 3px;
  color: #82968d;
  font-size: 11.5px;
}
.contact-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.binding-card {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 15px;
  border: 1px solid rgba(157, 213, 187, 0.72);
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 232, 186, 0.45), transparent 42%),
    linear-gradient(130deg, rgba(242, 253, 247, 0.98), rgba(255, 254, 249, 0.9));
}
.binding-kicker {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #4a8c72;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.04em;
}
.binding-copy strong {
  display: block;
  margin-top: 4px;
  color: #204e3e;
  font-size: 14px;
}
.binding-copy p {
  margin: 4px 0 0;
  color: #7b9188;
  font-size: 11px;
  line-height: 1.65;
}
.binding-lock.unbound {
  color: #9a6a2a;
  background: #fff4df;
}
.binding-lock {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: 0 0 auto;
  padding: 4px 7px;
  border-radius: 999px;
  color: #7d9289;
  background: rgba(255, 255, 255, 0.72);
  font-size: 10px;
}
.bound-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  border-radius: 10px;
  color: #3e6f5b;
  background: rgba(233, 249, 240, 0.78);
  font-size: 11px;
}
.bound-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #48a77e;
  box-shadow: 0 0 0 3px rgba(72, 167, 126, 0.13);
}
.contact-form-card {
  padding: 14px;
  border: 1px solid rgba(208, 230, 219, 0.9);
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.64);
}
.form-section-title {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 10px;
  color: #326a53;
  font-size: 12px;
  font-weight: 800;
}
.contact-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.contact-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.contact-field > span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #637b70;
  font-size: 11px;
  font-weight: 700;
}
.contact-field em {
  color: #dc8b3f;
  font-style: normal;
}
.field-wide {
  grid-column: span 2;
}
.immutable-tip {
  margin: 10px 0 0;
  color: #94a59e;
  font-size: 10.5px;
  line-height: 1.65;
}
.release-card {
  display: flex;
  flex-direction: column;
  gap: 11px;
  padding: 13px 15px;
  border: 1px dashed rgba(215, 196, 164, 0.86);
  border-radius: 14px;
  background: rgba(255, 252, 244, 0.85);
}
.release-card.pending {
  border-color: rgba(158, 202, 180, 0.9);
  background: rgba(243, 252, 247, 0.85);
}
.release-card.approved {
  border-color: rgba(121, 187, 153, 0.75);
  background: rgba(244, 252, 247, 0.9);
}
.release-card.rejected {
  border-color: rgba(217, 164, 147, 0.75);
  background: rgba(255, 249, 246, 0.9);
}
.release-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.release-head strong {
  display: flex;
  align-items: center;
  gap: 5px;
  color: #6d5a3b;
  font-size: 11.5px;
}
.release-card.pending .release-head strong {
  color: #2e6b51;
}
.release-head p {
  margin: 3px 0 0;
  color: #95856f;
  font-size: 10.5px;
  line-height: 1.6;
}
.release-status-chip {
  flex: none;
  padding: 4px 8px;
  border-radius: 999px;
  background: #f0f4f1;
  color: #75877d;
  font-size: 9px;
  font-weight: 750;
  white-space: nowrap;
}
.release-status-chip.tone-pending { background: #fff2d8; color: #976116; }
.release-status-chip.tone-approved { background: #e4f7ec; color: #257a58; }
.release-status-chip.tone-rejected { background: #fcebe7; color: #a34f3a; }
.release-status-chip.tone-withdrawn { background: #edf1ee; color: #687a70; }

.release-loading {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 8px 0;
  color: #7e9187;
  font-size: 10px;
}

.pending-request {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 12px;
  padding: 10px 11px;
  border: 1px solid rgba(174, 198, 186, 0.45);
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.66);
}
.pending-request > div { min-width: 0; }
.pending-request span { display: block; margin-bottom: 2px; color: #8ea097; font-size: 8.5px; }
.pending-request b { display: block; color: #345c48; font-size: 10px; line-height: 1.5; word-break: break-word; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }

.release-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.release-actions > div { display: flex; align-items: center; gap: 6px; flex: none; }
.release-actions :deep(.el-button) { margin-left: 0; }
.release-hint {
  display: inline-flex;
  align-items: flex-start;
  gap: 4px;
  color: #8c9d94;
  font-size: 9px;
  line-height: 1.5;
}
.release-hint .el-icon { margin-top: 1px; flex: none; }

.latest-result {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 11px;
  border-radius: 9px;
  background: #f4faf6;
}
.latest-result.tone-rejected { background: #fff4f0; }
.latest-result.tone-withdrawn { background: #f4f6f4; }
.latest-result strong { color: #2c6b50; font-size: 11px; }
.latest-result.tone-rejected strong { color: #a14f3a; }
.latest-result.tone-withdrawn strong { color: #6f8177; }
.latest-result p { margin: 3px 0; color: #6f8377; font-size: 9.5px; line-height: 1.6; }
.latest-result small { color: #95a49c; font-size: 8.5px; }
.status-badge {
  flex: none;
  padding: 3px 7px;
  border-radius: 999px;
  background: #e5f6ec;
  color: #267a58;
  font-size: 8.5px;
  font-weight: 750;
}
.status-badge.tone-rejected { background: #fbe9e3; color: #a44e38; }
.status-badge.tone-withdrawn { background: #e9eeeb; color: #6a7c72; }

.rebind-only { display: flex; align-items: flex-start; gap: 5px; padding: 8px 10px; border-radius: 8px; background: #f3f8f5; color: #71867a; font-size: 9.5px; line-height: 1.55; }
.rebind-only .el-icon { margin-top: 1px; flex: none; }
.release-form { display: flex; flex-direction: column; gap: 8px; }
.release-form label { display: flex; flex-direction: column; gap: 4px; }
.release-form label > span { color: #6a7c72; font-size: 10px; font-weight: 700; }

.request-history {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-top: 8px;
  border-top: 1px dashed rgba(115, 145, 129, 0.25);
}
.history-label { color: #92a29a; font-size: 8.5px; font-weight: 700; letter-spacing: 0.05em; }
.history-row { display: grid; grid-template-columns: 1fr auto auto; gap: 8px; align-items: center; color: #899b91; font-size: 8.5px; }
.history-row b { color: #5e776a; font-size: 8.5px; font-weight: 600; }
.history-row em { padding: 2px 6px; border-radius: 999px; background: #eef3f0; color: #6d8075; font-style: normal; }
.history-row em.tone-pending { background: #fff2d8; color: #956016; }
.history-row em.tone-approved { background: #e5f7ed; color: #247958; }
.history-row em.tone-rejected { background: #fcebe6; color: #a34f3a; }
.contact-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.contact-footer > span {
  color: #98a8a1;
  font-size: 10.5px;
}
:global(.enterprise-contact-dialog) {
  border-radius: 22px;
  background:
    radial-gradient(circle at 100% 0%, rgba(204, 238, 221, 0.55), transparent 34%),
    linear-gradient(145deg, #fffdf8, #f2fbf6 64%, #ecf7f1);
  box-shadow: 0 26px 70px rgba(26, 72, 56, 0.21);
}
:global(.enterprise-contact-dialog .el-dialog__header) {
  margin-right: 0;
  padding: 19px 22px 0;
}
:global(.enterprise-contact-dialog .el-dialog__body) {
  max-height: min(66vh, 650px);
  padding: 15px 22px 5px;
  overflow-y: auto;
  overscroll-behavior: contain;
}
:global(.enterprise-contact-dialog .el-dialog__footer) {
  padding: 10px 22px 19px;
}
@media (max-width: 640px) {
  .contact-grid {
    grid-template-columns: 1fr;
  }
  .field-wide {
    grid-column: auto;
  }
  .release-card,
  .contact-footer {
    align-items: stretch;
    flex-direction: column;
  }
  .release-head,
  .release-actions {
    align-items: flex-start;
    flex-direction: column;
  }
  .pending-request {
    grid-template-columns: 1fr;
  }
  .contact-footer > span {
    display: none;
  }
}
</style>
