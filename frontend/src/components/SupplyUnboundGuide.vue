<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Connection, OfficeBuilding, Promotion, Shop, UserFilled } from '@element-plus/icons-vue'
import { supplyApi } from '@/api'
import { ApiError } from '@/api/client'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import type { SupplySession } from '@/api/types'

const props = defineProps<{ identity?: SupplySession | null }>()
const emit = defineEmits<{ bound: [session: SupplySession] }>()

const portal = useSupplyPortalStore()
const mode = ref<'store' | 'supplier'>('store')
const loading = ref(false)
const form = reactive({
  invite_code: '',
  store_name: '',
  contact_name: '',
  phone: '',
})

watch(
  () => props.identity,
  (identity) => {
    mode.value = identity?.portal === 'supplier' ? 'supplier' : 'store'
    form.contact_name = identity?.user?.real_name || identity?.user?.display_name || ''
    form.phone = identity?.user?.phone || ''
    form.store_name = form.contact_name ? `${form.contact_name}的门店` : ''
  },
  { immediate: true },
)

watch(mode, (next) => {
  form.invite_code = ''
  if (next === 'store' && !form.store_name) {
    form.store_name = form.contact_name ? `${form.contact_name}的门店` : ''
  }
})

const codeHint = computed(() =>
  mode.value === 'store'
    ? 'ST 邀请码由供货商或指挥台发出，绑定后会创建独立门店并加入对应供货网络。'
    : 'SUP 邀请码由供货网络 Owner 或指挥台发出，绑定后进入该供货网络协同。',
)

async function submit() {
  const code = form.invite_code.trim().toUpperCase()
  if (!code) {
    ElMessage.warning(`请输入 ${mode.value === 'store' ? 'ST' : 'SUP'} 邀请码`)
    return
  }
  if (mode.value === 'store' && !form.store_name.trim()) {
    ElMessage.warning('请填写门店名称')
    return
  }
  loading.value = true
  try {
    const data = await supplyApi.bindEnterprise({
      mode: mode.value,
      invite_code: code,
      store_name: mode.value === 'store' ? form.store_name.trim() : undefined,
      contact_name: form.contact_name.trim() || undefined,
      phone: form.phone.trim() || undefined,
    })
    portal.applyIdentity(data.session)
    ElMessage.success(data.message || '企业绑定完成')
    emit('bound', data.session)
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '企业绑定失败，请稍后重试')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="unbound-guide">
    <div class="guide-hero">
      <span class="guide-orbit" aria-hidden="true" />
      <div class="guide-hero-copy">
        <span class="guide-kicker"><el-icon><Connection /></el-icon> ENTERPRISE ONBOARDING</span>
        <h2>先绑定，再开始企业协同</h2>
        <p>
          当前账号<strong>未绑定门店 / 未绑定供货网络</strong>。为避免看到其他门店数据，
          绑定前不会加载任何企业看板、库存或要货记录。
        </p>
      </div>
      <div class="guide-status">
        <span class="status-dot" />
        <div>
          <strong>待绑定</strong>
          <small>独立账号 · 空白企业状态</small>
        </div>
      </div>
    </div>

    <div class="guide-grid">
      <article class="guide-card" :class="{ active: mode === 'store' }">
        <button type="button" class="mode-head" @click="mode = 'store'">
          <span class="mode-icon store"><el-icon><Shop /></el-icon></span>
          <span class="mode-copy">
            <strong>我是门店</strong>
            <small>输入供货商发出的 ST 邀请码</small>
          </span>
          <span class="mode-radio" :class="{ checked: mode === 'store' }" />
        </button>
        <ul>
          <li>创建属于本账号的独立门店，不继承演示门店。</li>
          <li>绑定后自动加入邀请码所属供货网络。</li>
          <li>门店名称、ID 与绑定网络需由邀请码/指挥台维护。</li>
        </ul>
      </article>

      <article class="guide-card" :class="{ active: mode === 'supplier' }">
        <button type="button" class="mode-head" @click="mode = 'supplier'">
          <span class="mode-icon supplier"><el-icon><OfficeBuilding /></el-icon></span>
          <span class="mode-copy">
            <strong>我是供货商</strong>
            <small>输入指挥台发出的 SUP 邀请码</small>
          </span>
          <span class="mode-radio" :class="{ checked: mode === 'supplier' }" />
        </button>
        <ul>
          <li>加入已有的供货网络，成为协同成员。</li>
          <li>可查看本网络门店、库存与要货，不越权访问其他网络。</li>
          <li>网络 ID、绑定门店关系不可在资料页直接修改。</li>
        </ul>
      </article>
    </div>

    <div class="guide-form">
      <div class="form-head">
        <span class="form-mark">{{ mode === 'store' ? 'ST' : 'SUP' }}</span>
        <div>
          <strong>{{ mode === 'store' ? '绑定门店邀请码' : '绑定供货网络邀请码' }}</strong>
          <p>{{ codeHint }}</p>
        </div>
      </div>

      <div class="form-grid">
        <label class="guide-field code-field">
          <span>{{ mode === 'store' ? 'ST 邀请码' : 'SUP 邀请码' }} <em>*</em></span>
          <el-input
            v-model="form.invite_code"
            size="large"
            maxlength="32"
            :placeholder="mode === 'store' ? '例如 ST-AB12' : '例如 SUP-AB12'"
            @keyup.enter="submit"
          />
        </label>
        <label v-if="mode === 'store'" class="guide-field">
          <span>门店名称 <em>*</em></span>
          <el-input v-model="form.store_name" size="large" maxlength="80" placeholder="例如：华理百货" />
        </label>
        <label class="guide-field">
          <span><el-icon><UserFilled /></el-icon> 联系人</span>
          <el-input v-model="form.contact_name" size="large" maxlength="40" placeholder="门店/网络联系人" />
        </label>
        <label class="guide-field">
          <span>联系电话</span>
          <el-input v-model="form.phone" size="large" maxlength="30" placeholder="选填，便于供货协同" />
        </label>
      </div>

      <div class="form-actions">
        <p>
          邀请码无效、已过期、次数用完或已被其他账号占用时会被拒绝；
          也可以等待供货商 / 指挥台在后台为你分配后重新登录。
        </p>
        <el-button type="primary" size="large" :loading="loading" @click="submit">
          <el-icon><Promotion /></el-icon>
          验证并绑定
        </el-button>
      </div>
    </div>

    <footer class="guide-foot">
      <span><el-icon><Connection /></el-icon> 绑定关系写入后会记录审计日志，可在「绑定详情」查看。</span>
      <span>账号：{{ identity?.username || '—' }}</span>
    </footer>
  </section>
</template>

<style scoped>
.unbound-guide {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1120px;
  margin: 0 auto;
  padding: 6px 0 22px;
}
.guide-hero {
  position: relative;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  overflow: hidden;
  padding: 24px 26px;
  border: 1px solid rgba(150, 211, 183, 0.55);
  border-radius: 22px;
  background:
    radial-gradient(circle at 88% 12%, rgba(255, 224, 166, 0.55), transparent 34%),
    radial-gradient(circle at 10% 0%, rgba(198, 239, 220, 0.8), transparent 48%),
    linear-gradient(135deg, rgba(255, 253, 246, 0.97), rgba(237, 250, 243, 0.93));
  box-shadow: 0 18px 44px rgba(39, 103, 80, 0.1);
}
.guide-orbit {
  position: absolute;
  right: -70px;
  bottom: -120px;
  width: 280px;
  height: 280px;
  border: 1px solid rgba(112, 190, 157, 0.28);
  border-radius: 50%;
}
.guide-orbit::after {
  content: '';
  position: absolute;
  inset: 42px;
  border: 1px dashed rgba(112, 190, 157, 0.22);
  border-radius: 50%;
}
.guide-hero-copy {
  position: relative;
  z-index: 1;
  max-width: 680px;
}
.guide-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #2f7d60;
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.09em;
}
.guide-hero h2 {
  margin: 8px 0 7px;
  color: #173f35;
  font-size: clamp(21px, 2.4vw, 28px);
  letter-spacing: -0.02em;
}
.guide-hero p {
  margin: 0;
  color: #607a70;
  font-size: 12.5px;
  line-height: 1.8;
}
.guide-hero p strong {
  color: #b56c2f;
}
.guide-status {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 9px;
  flex: 0 0 auto;
  padding: 10px 14px;
  border: 1px solid rgba(207, 224, 214, 0.9);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.68);
  backdrop-filter: blur(6px);
}
.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #e9a347;
  box-shadow: 0 0 0 4px rgba(233, 163, 71, 0.16);
}
.guide-status strong {
  display: block;
  color: #3d5f52;
  font-size: 12px;
}
.guide-status small {
  display: block;
  margin-top: 2px;
  color: #91a39b;
  font-size: 10.5px;
}
.guide-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.guide-card {
  padding: 14px 16px 12px;
  border: 1px solid rgba(201, 224, 212, 0.9);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.64);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.guide-card.active {
  border-color: rgba(117, 191, 158, 0.95);
  box-shadow: 0 12px 28px rgba(52, 120, 94, 0.11);
}
.mode-head {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.mode-icon {
  display: inline-grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  font-size: 18px;
}
.mode-icon.store {
  color: #1f7256;
  background: linear-gradient(145deg, #e7faf0, #bfe8d3);
}
.mode-icon.supplier {
  color: #8b6225;
  background: linear-gradient(145deg, #fff4d8, #f2d8a4);
}
.mode-copy {
  flex: 1;
  min-width: 0;
}
.mode-copy strong {
  display: block;
  color: #234b3d;
  font-size: 13.5px;
}
.mode-copy small {
  display: block;
  margin-top: 2px;
  color: #8a9d95;
  font-size: 10.5px;
}
.mode-radio {
  width: 15px;
  height: 15px;
  border: 1.5px solid #b8d4c6;
  border-radius: 50%;
  background: #fff;
}
.mode-radio.checked {
  border-color: #54a984;
  box-shadow: inset 0 0 0 3px #54a984;
}
.guide-card ul {
  display: grid;
  gap: 5px;
  margin: 11px 0 0;
  padding: 0;
  list-style: none;
}
.guide-card li {
  position: relative;
  padding-left: 13px;
  color: #72877e;
  font-size: 11px;
  line-height: 1.65;
}
.guide-card li::before {
  content: '';
  position: absolute;
  top: 7px;
  left: 1px;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #8bc9ae;
}
.guide-form {
  padding: 18px;
  border: 1px solid rgba(196, 225, 210, 0.95);
  border-radius: 20px;
  background:
    linear-gradient(150deg, rgba(255, 255, 255, 0.92), rgba(241, 252, 246, 0.88));
  box-shadow: 0 14px 34px rgba(39, 103, 80, 0.08);
}
.form-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.form-mark {
  display: inline-grid;
  place-items: center;
  min-width: 40px;
  height: 28px;
  padding: 0 8px;
  border-radius: 8px;
  color: #fff;
  background: linear-gradient(145deg, #2f7f61, #1f5c47);
  font-size: 10.5px;
  font-weight: 900;
  letter-spacing: 0.04em;
}
.form-head strong {
  display: block;
  color: #244d3f;
  font-size: 13.5px;
}
.form-head p {
  margin: 3px 0 0;
  color: #8b9e96;
  font-size: 11px;
  line-height: 1.6;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.guide-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.guide-field > span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #5f786e;
  font-size: 11px;
  font-weight: 700;
}
.guide-field em {
  color: #d98237;
  font-style: normal;
}
.code-field {
  grid-column: span 2;
}
.code-field :deep(.el-input__inner) {
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 14px;
}
.form-actions p {
  max-width: 660px;
  margin: 0;
  color: #93a49d;
  font-size: 10.5px;
  line-height: 1.65;
}
.guide-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 4px;
  color: #8da098;
  font-size: 10.5px;
}
.guide-foot span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
@media (max-width: 760px) {
  .guide-hero {
    flex-direction: column;
    padding: 19px;
  }
  .guide-grid,
  .form-grid {
    grid-template-columns: 1fr;
  }
  .code-field {
    grid-column: auto;
  }
  .form-actions {
    align-items: flex-end;
    flex-direction: column;
  }
  .form-actions .el-button {
    width: 100%;
  }
  .guide-foot {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
