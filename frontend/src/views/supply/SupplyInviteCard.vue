<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyScopeParams, SupplySupplierCollaboration } from '@/api/types'

const props = withDefaults(
  defineProps<{
    collaboration: SupplySupplierCollaboration | null
    supplierId?: number | null
    loading?: boolean
    mode?: 'summary' | 'manage'
  }>(),
  { supplierId: null, loading: false, mode: 'summary' },
)

const emit = defineEmits<{
  refresh: []
}>()

const refreshing = ref(false)
const removingId = ref<number | null>(null)

const scope = computed<SupplyScopeParams>(() => ({
  role: 'supplier',
  supplier_id: props.supplierId ?? props.collaboration?.id ?? null,
}))

const expiryLabel = computed(() => {
  const raw = props.collaboration?.invite_expires_at
  if (!raw) return '未设置有效期'
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return raw
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
})

const remainingLabel = computed(() => {
  const raw = props.collaboration?.invite_expires_at
  if (!raw) return ''
  const diff = new Date(raw).getTime() - Date.now()
  if (diff <= 0) return '已过期，请刷新邀请码'
  const days = Math.ceil(diff / 86400000)
  return days <= 1 ? '24 小时内到期，请及时刷新' : `剩余 ${days} 天有效期`
})

async function copyInvite() {
  const code = props.collaboration?.invite_code
  if (!code) return
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(code)
    } else {
      const input = document.createElement('textarea')
      input.value = code
      input.style.position = 'fixed'
      input.style.opacity = '0'
      document.body.appendChild(input)
      input.select()
      document.execCommand('copy')
      document.body.removeChild(input)
    }
    ElMessage.success(`邀请码 ${code} 已复制`)
  } catch {
    ElMessage.warning(`复制失败，请手动记录邀请码：${code}`)
  }
}

async function refreshInvite() {
  if (refreshing.value || !props.supplierId) return
  try {
    await ElMessageBox.confirm(
      '刷新后旧邀请码立即失效，已绑定门店不受影响。是否继续？',
      '刷新企业协同邀请码',
      { confirmButtonText: '刷新邀请码', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  refreshing.value = true
  try {
    await supplyApi.refreshInvite(scope.value)
    ElMessage.success('邀请码已刷新，请将新邀请码发给待加入门店')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '刷新邀请码失败')
  } finally {
    refreshing.value = false
  }
}

async function unbind(storeId: number, storeName: string) {
  try {
    await ElMessageBox.confirm(
      `移除「${storeName}」后，该门店将无法提交要货，也看不到本供货商的库存与批次。是否继续？`,
      '移除绑定门店',
      { confirmButtonText: '移除绑定', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  removingId.value = storeId
  try {
    await supplyApi.unbindStore(storeId, scope.value)
    ElMessage.success(`已移除「${storeName}」的企业协同绑定`)
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '移除绑定门店失败')
  } finally {
    removingId.value = null
  }
}
</script>

<template>
  <section class="invite-card" :class="{ 'is-manage': mode === 'manage' }" aria-label="企业协同邀请码">
    <header class="invite-head">
      <div>
        <span class="invite-kicker"><el-icon><Connection /></el-icon> 企业协同邀请码</span>
        <h3>邀请门店加入 {{ collaboration?.name || '本供货商' }} 的协同网络</h3>
        <p>门店输入邀请码后才可提交要货；正式版按账号、企业与邀请码隔离数据。</p>
      </div>
      <span class="invite-state" :class="{ expired: collaboration && !collaboration.invite_valid }">
        <i />
        {{ collaboration?.invite_status_label || '未配置' }}
      </span>
    </header>

    <div class="invite-code-row">
      <div class="invite-code-box">
        <small>邀请码 · 发给门店管理员</small>
        <strong>{{ collaboration?.invite_code || '尚未生成' }}</strong>
      </div>
      <div class="invite-actions">
        <button type="button" class="invite-btn primary" :disabled="!collaboration" @click="copyInvite">
          <el-icon><CopyDocument /></el-icon>
          复制邀请码
        </button>
        <button
          type="button"
          class="invite-btn"
          :disabled="refreshing || loading || !supplierId"
          @click="refreshInvite"
        >
          <el-icon class="refresh-icon" :class="{ spinning: refreshing }"><Refresh /></el-icon>
          {{ refreshing ? '刷新中…' : '刷新邀请码' }}
        </button>
      </div>
    </div>

    <div class="invite-meta">
      <span><el-icon><Calendar /></el-icon> 有效期至 {{ expiryLabel }}</span>
      <span v-if="remainingLabel" class="invite-remaining">{{ remainingLabel }}</span>
      <span><el-icon><OfficeBuilding /></el-icon> {{ collaboration?.bound_store_count || 0 }} 家已绑定门店</span>
    </div>

    <div class="bound-store-block">
      <div class="bound-store-head">
        <strong>已绑定门店</strong>
        <span>门店绑定后只能在本店范围要货</span>
      </div>
      <div v-if="collaboration?.bound_stores?.length" class="bound-store-list">
        <article v-for="store in collaboration.bound_stores" :key="store.id" class="bound-store-item">
          <span class="bound-store-mark"><el-icon><Shop /></el-icon></span>
          <div class="bound-store-copy">
            <strong>{{ store.name }}</strong>
            <small>{{ store.code }} · {{ store.manager }}</small>
            <small v-if="store.supplier_bound_at">绑定于 {{ store.supplier_bound_at.slice(0, 10) }}</small>
          </div>
          <span class="bound-store-status">已绑定</span>
          <button
            type="button"
            class="unbind-btn"
            :disabled="removingId === store.id || loading"
            @click="unbind(store.id, store.name)"
          >
            {{ removingId === store.id ? '移除中…' : '移除' }}
          </button>
        </article>
      </div>
      <p v-else class="bound-empty">还没有门店绑定。把上方邀请码发给门店管理员即可加入协同。</p>
    </div>

    <footer class="invite-foot">
      <span>国赛演示模式，可切换身份；正式版按账号与邀请码隔离</span>
      <span>邀请码刷新后旧码立即失效</span>
    </footer>
  </section>
</template>

<style scoped>
.invite-card {
  border: 1px solid #cfe4d7;
  border-radius: 18px;
  padding: 18px 20px;
  background:
    radial-gradient(circle at 92% 0%, rgba(131, 224, 176, 0.22), transparent 28%),
    linear-gradient(145deg, #ffffff 0%, #f4fbf6 100%);
  box-shadow: 0 12px 30px rgba(35, 86, 61, 0.07);
}

.invite-card.is-manage {
  padding: 24px 26px;
}

.invite-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.invite-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #257c5d;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.1em;
}

.invite-head h3 {
  margin: 7px 0 4px;
  color: #173e2e;
  font-size: 16px;
  line-height: 1.35;
}

.invite-head p {
  margin: 0;
  color: #7f9588;
  font-size: 10px;
  line-height: 1.6;
}

.invite-state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex: none;
  padding: 5px 9px;
  border-radius: 999px;
  background: #e5f7ec;
  color: #1f7a56;
  font-size: 9px;
  font-weight: 750;
}

.invite-state i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #2bb47a;
}

.invite-state.expired {
  background: #fff1e5;
  color: #a86726;
}

.invite-state.expired i {
  background: #d58a3f;
}

.invite-code-row {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 14px;
  margin-top: 15px;
}

.invite-code-box {
  flex: 1;
  min-width: 0;
  padding: 10px 16px;
  border: 1px dashed #a9d8be;
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.8);
}

.invite-code-box small {
  display: block;
  color: #81998a;
  font-size: 8px;
  letter-spacing: 0.06em;
}

.invite-code-box strong {
  display: block;
  margin-top: 3px;
  color: #145b40;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 26px;
  letter-spacing: 0.16em;
  line-height: 1.15;
}

.invite-actions {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.invite-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-width: 112px;
  padding: 7px 10px;
  border: 1px solid #cfe4d7;
  border-radius: 9px;
  background: #fff;
  color: #326b50;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}

.invite-btn.primary {
  border-color: #176d52;
  background: #176d52;
  color: #fff;
}

.invite-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.refresh-icon.spinning {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.invite-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 10px;
  color: #80988a;
  font-size: 9px;
}

.invite-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.invite-remaining {
  color: #a66b27;
  font-weight: 700;
}

.bound-store-block {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed #dbe9df;
}

.bound-store-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.bound-store-head strong {
  color: #2a5743;
  font-size: 11px;
}

.bound-store-head span {
  color: #97a99e;
  font-size: 8px;
}

.bound-store-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 7px;
  margin-top: 8px;
}

.bound-store-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border: 1px solid #e1eee5;
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.86);
}

.bound-store-mark {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  border-radius: 9px;
  background: #e5f6ec;
  color: #237a59;
}

.bound-store-copy {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
}

.bound-store-copy strong {
  color: #254e3c;
  font-size: 10px;
}

.bound-store-copy small {
  overflow: hidden;
  color: #91a69a;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bound-store-status {
  flex: none;
  padding: 3px 7px;
  border-radius: 999px;
  background: #e9f7ef;
  color: #2c815e;
  font-size: 8px;
  font-weight: 700;
}

.unbind-btn {
  flex: none;
  padding: 4px 7px;
  border: 1px solid #efd9cb;
  border-radius: 7px;
  background: #fff8f3;
  color: #b06d3d;
  font-size: 8px;
  cursor: pointer;
}

.unbind-btn:hover {
  border-color: #dfb08a;
  color: #8e4f23;
}

.unbind-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.bound-empty {
  margin: 8px 0 0;
  padding: 10px 12px;
  border-radius: 9px;
  background: #f7faf7;
  color: #8ba094;
  font-size: 9px;
}

.invite-foot {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  margin-top: 12px;
  color: #9aac9f;
  font-size: 8px;
}

@media (max-width: 720px) {
  .invite-card {
    padding: 15px;
  }

  .invite-head {
    flex-direction: column;
  }

  .invite-code-row {
    flex-direction: column;
  }

  .invite-actions {
    flex-direction: row;
  }

  .invite-btn {
    flex: 1;
  }

  .invite-code-box strong {
    font-size: 23px;
  }

  .bound-store-head {
    flex-direction: column;
    gap: 3px;
  }

  .invite-foot {
    flex-direction: column;
  }
}
</style>
