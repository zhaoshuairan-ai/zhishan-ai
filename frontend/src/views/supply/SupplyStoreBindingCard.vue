<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyStoreCollaboration } from '@/api/types'

const props = defineProps<{
  collaboration: SupplyStoreCollaboration | null
  storeId: number | null
  storeName?: string
  loading?: boolean
}>()

const emit = defineEmits<{
  joined: []
}>()

const inviteCode = ref('')
const submitting = ref(false)

const bound = computed(() => Boolean(props.collaboration?.bound))
const supplier = computed(() => props.collaboration?.supplier || null)

async function join() {
  if (!props.storeId) {
    ElMessage.warning('请先选择本店')
    return
  }
  const code = inviteCode.value.trim().toUpperCase()
  if (!code) {
    ElMessage.warning('请输入门店邀请码，例如 ST-2F7K')
    return
  }
  if (!/^ST-[A-Z0-9]{4}$/.test(code)) {
    ElMessage.warning('门店邀请码格式应为 ST-XXXX（4 位字母或数字）')
    return
  }
  submitting.value = true
  try {
    const result = await supplyApi.joinCollaboration(
      { store_id: props.storeId, invite_code: code },
      { role: 'store', store_id: props.storeId },
    )
    ElMessage.success(
      result.already_bound ? '本店已在该供货商协同范围内' : `已加入 ${result.collaboration.store?.supplier?.name || '供货商'} 企业协同`,
    )
    inviteCode.value = ''
    emit('joined')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '加入企业协同失败，请核对邀请码')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section v-if="!bound" class="join-card" aria-label="输入供货商邀请码">
    <div class="join-mark"><el-icon><Connection /></el-icon></div>
    <div class="join-copy">
      <span class="join-kicker">企业协同 · 待加入</span>
      <h3>{{ storeName || '本店' }} 尚未绑定供货商</h3>
      <p>输入供货商提供的企业协同邀请码，绑定后才能提交要货、查看本店配货进度与批次溯源。</p>
      <div class="join-form">
        <el-input
          v-model="inviteCode"
          class="join-input"
          maxlength="20"
          placeholder="输入门店邀请码，如 ST-2F7K"
          @keyup.enter="join"
        />
        <el-button type="primary" class="join-btn" :loading="submitting" @click="join">
          加入企业协同
        </el-button>
      </div>
      <span class="join-hint">门店邀请码 ST-XXXX 由指挥台生成；供货商邀请码 SUP-XXXX 不能用于门店绑定。</span>
    </div>
  </section>

  <section v-else class="bound-banner" aria-label="本店企业协同状态">
    <span class="bound-icon"><el-icon><CircleCheck /></el-icon></span>
    <div>
      <strong>已加入 {{ supplier?.name || '供货商' }} 企业协同</strong>
      <p>
        本店数据已隔离：只能查看本店 KPI、要货、配货签收与本店批次溯源。
        <template v-if="supplier?.contact_name">联系人 {{ supplier.contact_name }} · {{ supplier.phone }}</template>
      </p>
    </div>
    <span class="bound-tag">本店已绑定</span>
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

.join-copy p {
  margin: 0;
  color: #8f7c62;
  font-size: 10px;
  line-height: 1.6;
}

.join-form {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  max-width: 440px;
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

  .join-form {
    flex-direction: column;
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
