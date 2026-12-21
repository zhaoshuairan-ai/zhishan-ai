<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyStoreCollaboration, SupplySupplierSearchItem } from '@/api/types'
import { formatSupplyTime } from '@/utils/supply'

const props = defineProps<{
  collaboration: SupplyStoreCollaboration | null
  storeId: number | null
  storeName?: string
  loading?: boolean
}>()

const emit = defineEmits<{
  joined: []
}>()

type BindMode = 'st' | 'apply'

const mode = ref<BindMode>('st')
const stCode = ref('')
const supCode = ref('')
const keyword = ref('')
const results = ref<SupplySupplierSearchItem[]>([])
const searching = ref(false)
const submittingId = ref<number | 'sup' | 'st' | 'cancel' | null>(null)
const applyMessage = ref('')

const bound = computed(() => Boolean(props.collaboration?.bound))
const supplier = computed(() => props.collaboration?.supplier || null)
const boundStore = computed(() => props.collaboration?.store || null)
const boundAtLabel = computed(() =>
  boundStore.value?.supplier_bound_at ? formatSupplyTime(boundStore.value.supplier_bound_at) : '绑定时间待同步',
)
const pendingApplication = computed(() => props.collaboration?.pending_application || null)
const latestApplication = computed(() => props.collaboration?.application || null)
const showRejected = computed(
  () => !bound.value && !pendingApplication.value && latestApplication.value?.status === 'rejected',
)

async function joinWithStoreCode() {
  if (!props.storeId) {
    ElMessage.warning('请先选择本店')
    return
  }
  const code = stCode.value.trim().toUpperCase()
  if (!code) {
    ElMessage.warning('请输入门店邀请码，例如 ST-2F7K')
    return
  }
  if (!/^ST-[A-Z0-9]{4}$/.test(code)) {
    ElMessage.warning('门店邀请码格式应为 ST-XXXX（4 位字母或数字）')
    return
  }
  submittingId.value = 'st'
  try {
    const result = await supplyApi.joinCollaboration(
      { store_id: props.storeId, invite_code: code },
      { role: 'store', store_id: props.storeId },
    )
    ElMessage.success(
      result.already_bound
        ? '本店已在该供货商协同范围内'
        : `已加入 ${result.collaboration.store?.supplier?.name || '供货商'} 企业协同`,
    )
    stCode.value = ''
    emit('joined')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '加入企业协同失败，请核对邀请码')
  } finally {
    submittingId.value = null
  }
}

async function searchSuppliers() {
  if (!props.storeId) return
  searching.value = true
  try {
    const result = await supplyApi.searchSuppliers(keyword.value.trim())
    results.value = result.items
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '供货商搜索失败')
  } finally {
    searching.value = false
  }
}

async function applyBySupCode() {
  const code = supCode.value.trim().toUpperCase()
  if (!/^SUP-[A-Z0-9]{4}$/.test(code)) {
    ElMessage.warning('供货商邀请码格式应为 SUP-XXXX')
    return
  }
  await submitApplication({ invite_code: code }, 'sup')
}

async function applyToSupplier(item: SupplySupplierSearchItem) {
  await submitApplication({ supplier_id: item.id }, item.id)
}

async function submitApplication(
  payload: { invite_code?: string; supplier_id?: number },
  marker: number | 'sup',
) {
  if (!props.storeId) {
    ElMessage.warning('请先选择本店')
    return
  }
  submittingId.value = marker
  try {
    const result = await supplyApi.applyStoreBinding(
      { ...payload, message: applyMessage.value.trim() },
      { role: 'store', store_id: props.storeId },
    )
    ElMessage.success(result.message || '绑定申请已提交，等待供货商确认')
    supCode.value = ''
    applyMessage.value = ''
    emit('joined')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '提交申请失败')
  } finally {
    submittingId.value = null
  }
}

async function cancelApplication() {
  if (!props.storeId) return
  submittingId.value = 'cancel'
  try {
    const result = await supplyApi.cancelStoreApplication({ role: 'store', store_id: props.storeId })
    ElMessage.success(result.message || '申请已撤销')
    emit('joined')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '撤销申请失败')
  } finally {
    submittingId.value = null
  }
}
</script>

<template>
  <section v-if="!bound" class="join-card" aria-label="绑定供货商">
    <div class="join-mark"><el-icon><Connection /></el-icon></div>
    <div class="join-copy">
      <span class="join-kicker">B2B DIRECT · 乡镇门店直连供货商</span>
      <h3>{{ storeName || '本店' }} 尚未绑定供货商</h3>
      <p v-if="!pendingApplication">
        ST 码由供货商 Owner 或平台生成，输入后立即绑定；也可以输入 SUP 码或搜索供货商，
        提交申请后由供货商同意。
      </p>

      <template v-if="pendingApplication">
        <div class="pending-box">
          <span class="pending-dot" />
          <div>
            <strong>等待「{{ pendingApplication.supplier_name }}」确认</strong>
            <p>
              申请编号 #{{ pendingApplication.id }} · {{ pendingApplication.status_label }}
              <template v-if="pendingApplication.message"> · {{ pendingApplication.message }}</template>
            </p>
            <small>供货商同意后即可提交要货；无需指挥台介入。</small>
          </div>
          <el-button
            size="small"
            :loading="submittingId === 'cancel'"
            @click="cancelApplication"
          >
            撤销申请
          </el-button>
        </div>
      </template>

      <template v-else>
        <p v-if="showRejected" class="rejected-note">
          上次申请已被「{{ latestApplication?.supplier_name }}」拒绝
          <template v-if="latestApplication?.review_note">：{{ latestApplication.review_note }}</template>
          ，可重新选择供货商。
        </p>

        <div class="bind-tabs">
          <button type="button" :class="{ active: mode === 'st' }" @click="mode = 'st'">
            ST 码直接绑定
          </button>
          <button type="button" :class="{ active: mode === 'apply' }" @click="mode = 'apply'">
            SUP 码 / 搜索申请
          </button>
        </div>

        <div v-if="mode === 'st'" class="join-form">
          <el-input
            v-model="stCode"
            class="join-input"
            maxlength="20"
            placeholder="输入门店邀请码，如 ST-2F7K"
            @keyup.enter="joinWithStoreCode"
          />
          <el-button type="primary" class="join-btn" :loading="submittingId === 'st'" @click="joinWithStoreCode">
            立即绑定
          </el-button>
        </div>

        <div v-else class="apply-panel">
          <div class="join-form">
            <el-input
              v-model="supCode"
              class="join-input"
              maxlength="20"
              placeholder="输入 SUP 邀请码，如 SUP-8K2M"
              @keyup.enter="applyBySupCode"
            />
            <el-button type="primary" class="join-btn" :loading="submittingId === 'sup'" @click="applyBySupCode">
              提交申请
            </el-button>
          </div>

          <div class="search-head">
            <span>或搜索乡镇供货商</span>
            <small>只展示公开联络信息，不暴露库存与订单</small>
          </div>
          <div class="join-form">
            <el-input
              v-model="keyword"
              class="join-input"
              placeholder="供货商名称 / 联系人 / 地址"
              @keyup.enter="searchSuppliers"
            />
            <el-button class="join-btn" :loading="searching" @click="searchSuppliers">搜索</el-button>
          </div>

          <div v-if="results.length" class="supplier-results">
            <article v-for="item in results" :key="item.id" class="supplier-result">
              <div>
                <strong>{{ item.name }}</strong>
                <p>{{ item.contact_name || '联系人待补充' }} · {{ item.phone || '电话待补充' }}</p>
                <small>{{ item.address || '地址待补充' }} · 已服务 {{ item.bound_store_count }} 家门店</small>
              </div>
              <el-button
                size="small"
                type="primary"
                plain
                :loading="submittingId === item.id"
                @click="applyToSupplier(item)"
              >
                申请绑定
              </el-button>
            </article>
          </div>
          <p v-else-if="searching" class="empty-search">正在搜索附近供货商…</p>
          <p v-else-if="keyword" class="empty-search">没有匹配的供货商，试试更短的关键词。</p>

          <el-input
            v-model="applyMessage"
            maxlength="300"
            placeholder="给供货商的申请备注（可选），如：青石镇惠民超市，日配蔬菜"
          />
        </div>

        <span class="join-hint">
          ST 码由供货商 Owner 或平台生成，立即生效；SUP 码与搜索申请需供货商同意，
          类型混用会被后端拒绝并写审计。
        </span>
      </template>
    </div>
  </section>

  <section v-else class="bound-banner" aria-label="本店企业协同状态">
    <span class="bound-icon"><el-icon><CircleCheck /></el-icon></span>
    <div>
      <strong>已绑定至 {{ supplier?.name || '供货商' }}</strong>
      <p>
        门店码 {{ boundStore?.code || '—' }} · 绑定于 {{ boundAtLabel }} · 仅本店数据可见
        <template v-if="supplier?.contact_name"> · 供货商联系人 {{ supplier.contact_name }} {{ supplier.phone }}</template>
      </p>
    </div>
  </section>
</template>

<style scoped>
.join-card {
  display: flex;
  gap: 14px;
  padding: 17px 19px;
  border: 1px solid #ecd8bd;
  border-radius: 17px;
  background:
    radial-gradient(circle at 100% 0%, rgba(243, 195, 118, 0.2), transparent 35%),
    linear-gradient(145deg, #fffdf7, #fff8ec);
  box-shadow: 0 10px 24px rgba(148, 103, 39, 0.06);
}

.join-mark {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: 13px;
  background: #f5e6ce;
  color: #a46f29;
  font-size: 19px;
}

.join-copy {
  flex: 1;
  min-width: 0;
}

.join-kicker {
  color: #a27436;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.1em;
}

.join-copy h3 {
  margin: 4px 0 3px;
  color: #4d3b22;
  font-size: 15px;
}

.join-copy > p {
  margin: 0;
  color: #8f7c62;
  font-size: 10px;
  line-height: 1.6;
}

.bind-tabs {
  display: inline-flex;
  gap: 4px;
  margin-top: 10px;
  padding: 3px;
  border-radius: 9px;
  background: #f3eadb;
}

.bind-tabs button {
  padding: 5px 9px;
  border: 0;
  border-radius: 7px;
  color: #9b7f55;
  background: transparent;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.bind-tabs button.active {
  color: #704d1e;
  background: #fff;
  box-shadow: 0 2px 6px rgba(130, 94, 40, 0.1);
}

.join-form {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  max-width: 620px;
}

.join-input {
  flex: 1;
}

.join-btn {
  flex: none;
  font-weight: 700;
}

.join-hint {
  display: block;
  margin-top: 7px;
  color: #a79378;
  font-size: 8px;
  line-height: 1.6;
}

.apply-panel {
  margin-top: 8px;
  padding-top: 2px;
}

.search-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-top: 11px;
  color: #8f7c62;
  font-size: 9px;
  font-weight: 700;
}

.search-head small {
  color: #b19c80;
  font-size: 8px;
  font-weight: 500;
}

.supplier-results {
  display: grid;
  gap: 6px;
  margin: 8px 0;
  max-height: 210px;
  overflow-y: auto;
}

.supplier-result {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 10px;
  border: 1px solid #eee0ca;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.7);
}

.supplier-result strong {
  display: block;
  color: #594323;
  font-size: 10px;
}

.supplier-result p,
.supplier-result small {
  display: block;
  margin: 2px 0 0;
  color: #9b876b;
  font-size: 8px;
  line-height: 1.5;
}

.empty-search {
  margin: 7px 0;
  color: #a79378;
  font-size: 9px;
}

.pending-box {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 11px;
  padding: 11px 12px;
  border: 1px solid #ecdcbf;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.72);
}

.pending-dot {
  width: 9px;
  height: 9px;
  flex: 0 0 9px;
  border-radius: 50%;
  background: #d79a35;
  box-shadow: 0 0 0 4px rgba(215, 154, 53, 0.14);
}

.pending-box > div {
  flex: 1;
  min-width: 0;
}

.pending-box strong {
  display: block;
  color: #704d1e;
  font-size: 10px;
}

.pending-box p,
.pending-box small {
  display: block;
  margin: 3px 0 0;
  color: #9b876b;
  font-size: 8px;
  line-height: 1.5;
}

.rejected-note {
  margin: 8px 0 0;
  padding: 7px 9px;
  border-radius: 7px;
  color: #9a5942;
  background: #fff1eb;
  font-size: 8px;
  line-height: 1.5;
}

.bound-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid #cfe7d8;
  border-radius: 13px;
  background: #f3fbf6;
}

.bound-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  border-radius: 9px;
  background: #dff4e7;
  color: #237b58;
}

.bound-banner strong {
  color: #24533e;
  font-size: 10px;
}

.bound-banner p {
  margin: 2px 0 0;
  color: #81988a;
  font-size: 9px;
  line-height: 1.5;
}

.bound-tag {
  flex: none;
  margin-left: auto;
  padding: 4px 8px;
  border-radius: 999px;
  background: #e0f5e8;
  color: #2a7d5a;
  font-size: 8px;
  font-weight: 700;
}

@media (max-width: 620px) {
  .join-card {
    flex-direction: column;
    padding: 14px;
  }

  .join-form,
  .pending-box {
    flex-direction: column;
    align-items: stretch;
  }

  .bound-banner {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .bound-tag {
    margin-left: 0;
  }
}
</style>
