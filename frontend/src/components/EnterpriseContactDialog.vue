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
import type { SupplySession } from '@/api/types'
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
const unbindPending = computed(() => Boolean(props.identity?.unbind_requested_at))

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

watch(visible, (open) => {
  if (open) fillForm()
})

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
    ElMessage.info('解绑/调整申请已提交，请等待供货商或指挥台处理')
    return
  }
  let reason = ''
  try {
    const result = await ElMessageBox.prompt(
      isStore.value
        ? '提交后将通知供货商 Owner 与指挥台审批。审批前门店仍保持绑定关系，是否继续？'
        : '提交后将通知指挥台处理，处理前供货网络与门店绑定关系不变。是否继续？',
      isStore.value ? '申请解绑 / 调整供货网络' : '申请调整绑定关系',
      {
        confirmButtonText: '提交申请',
        cancelButtonText: '取消',
        inputPlaceholder: '填写申请原因（选填，最多 300 字）',
        inputType: 'textarea',
        inputValidator: (value: string) => (value || '').length <= 300 || '原因不能超过 300 字',
      },
    )
    reason = String(result.value || '')
  } catch {
    return
  }
  releaseLoading.value = true
  try {
    const data = await supplyApi.requestUnbind(reason)
    portal.applyIdentity(data.session)
    ElMessage.success(data.message)
    emit('saved')
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '解绑申请提交失败')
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
            <p>门店码 {{ storeCode }} · 绑定供货商 {{ identity?.supplier_name || '未绑定供货网络' }}</p>
            <p>绑定时间 {{ boundAt }} · 联系人 {{ form.contact_name || identity?.account_name || '—' }} · {{ form.phone || '电话待补充' }}</p>
            <p>收货时间 {{ form.business_hours || '未设置' }} · 数据范围仅本店，不展示其他门店与供货商库存。</p>
          </template>
          <p v-else-if="isSupplier">
            网络 ID：SUP-{{ String(identity?.supplier_id || '—').padStart(4, '0') }} · 绑定门店：{{ identity?.bound_store_count || 0 }} 家
          </p>
          <p v-else>管理员角色不可在此切换；账号权限由后台统一维护。</p>
        </div>
        <span class="binding-lock"><el-icon><Lock /></el-icon> 只读</span>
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
        v-if="canRequestUnbind"
        class="release-card"
        :class="{ pending: unbindPending }"
      >
        <div>
          <strong>
            <el-icon><Warning /></el-icon>
            {{ unbindPending ? '解绑 / 调整申请已提交' : '需要更换绑定关系？' }}
          </strong>
          <p v-if="unbindPending">
            申请时间：{{ identity?.unbind_requested_at ? formatSupplyTime(identity.unbind_requested_at) : '已提交' }}。审批前不会自动解除绑定，也不会清空历史审计。
          </p>
          <p v-else>
            {{ isStore ? '可申请解绑当前供货网络，或请供货商调整协同范围。' : '可申请指挥台调整供货网络与门店绑定关系。' }}
          </p>
        </div>
        <el-button :loading="releaseLoading" plain @click="requestUnbind">
          {{ unbindPending ? '查看申请状态' : isStore ? '申请解绑 / 联系供货商调整' : '申请调整绑定关系' }}
        </el-button>
      </section>
    </div>

    <template #footer>
      <div class="contact-footer">
        <span>资料保存后会写入审计日志，历史审计操作人保留当时姓名。</span>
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
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 12px 14px;
  border: 1px dashed rgba(215, 196, 164, 0.86);
  border-radius: 14px;
  background: rgba(255, 252, 244, 0.85);
}
.release-card.pending {
  border-color: rgba(158, 202, 180, 0.9);
  background: rgba(243, 252, 247, 0.85);
}
.release-card strong {
  display: flex;
  align-items: center;
  gap: 5px;
  color: #6d5a3b;
  font-size: 11.5px;
}
.release-card.pending strong {
  color: #2e6b51;
}
.release-card p {
  margin: 3px 0 0;
  color: #95856f;
  font-size: 10.5px;
  line-height: 1.6;
}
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
    align-items: flex-end;
    flex-direction: column;
  }
  .contact-footer > span {
    display: none;
  }
}
</style>
