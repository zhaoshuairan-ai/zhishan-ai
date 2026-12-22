<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyJoinResult } from '@/api/types'
import { useSupplyPortalStore } from '@/stores/supplyPortal'
import { apiErrorMessage, isForbidden, notifyOnce } from '@/utils/notice'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
  bound: [result: SupplyJoinResult]
}>()

const portal = useSupplyPortalStore()
const code = ref('')
const binding = ref(false)
const supplier = computed(() => props.dashboard?.collaboration?.supplier || null)
const scope = computed(() => props.dashboard?.scope || null)
const bound = computed(() => Boolean(supplier.value?.network_bound || scope.value?.is_bound))
const networkName = computed(
  () => supplier.value?.network_name || scope.value?.supplier_name || supplier.value?.name || '尚未绑定供货网络',
)
const stores = computed(() => props.dashboard?.stores || [])
const demoMode = computed(() => Boolean(portal.identity?.demo_mode))
const demoBound = computed(() => demoMode.value && bound.value)

function normalize(value: string): string {
  return value.trim().toUpperCase()
}

async function submit(): Promise<void> {
  const value = normalize(code.value)
  if (!value) {
    ElMessage.warning('请输入供货商邀请码 SUP-XXXX')
    return
  }
  if (!/^SUP-[A-Z0-9]{4}$/.test(value)) {
    ElMessage.warning('供货商邀请码格式应为 SUP-XXXX（4 位字母或数字）')
    return
  }
  binding.value = true
  try {
    const result = await supplyApi.joinSupplierNetwork({ invite_code: value }, { role: 'supplier' })
    const supplierId = result.supplier_id || result.collaboration?.supplier?.id || null
    if (supplierId) portal.supplierId = supplierId
    code.value = ''
    ElMessage.success(result.message || '已绑定供货网络，进入独立工作台')
    emit('bound', result)
    emit('refresh')
  } catch (error) {
    // 并发点击 / 多个接口同时 403 时只保留一条温和提示，不刷屏、不误报成功。
    if (isForbidden(error) && demoMode.value) {
      notifyOnce(
        '当前为供货商端演示身份，绑定变更需正式供货商账号或 SUP 邀请码',
        'warning',
        'supplier-bind:forbidden',
        3600,
      )
    } else if (isForbidden(error)) {
      notifyOnce(
        '当前账号没有绑定权限；新账号可自助注册成为 Owner，旧账号请使用有效 SUP 邀请码',
        'warning',
        'supplier-bind:forbidden',
        3600,
      )
    } else {
      notifyOnce(apiErrorMessage(error, '绑定失败，请核对邀请码类型'), 'error', 'supplier-bind:error')
    }
  } finally {
    binding.value = false
  }
}

function fillDemoCode(): void {
  code.value = 'SUP-8K2M'
}
</script>

<template>
  <section id="supply-supplier-bind" class="supplier-bind">
    <header class="bind-head">
      <span class="kicker">NETWORK ACCESS · 独立供货商入口</span>
      <h2>绑定供货网络</h2>
      <p>
        新注册供货商会自动创建自己的网络并成为 Owner，通常无需此页；旧账号可输入平台 / 总部签发的 SUP 邀请码进入独立网络工作台，门店邀请码 ST-XXXX 不能在此使用。
      </p>
    </header>

    <div v-if="demoMode" class="demo-bind-note">
      <el-icon><InfoFilled /></el-icon>
      <span v-if="demoBound">
        当前为供货商端演示身份（{{ portal.identity?.account_name || '华北优鲜供货商' }}），已拥有演示网络的查看与绑定权限；
        演示操作不会修改正式网络。
      </span>
      <span v-else>
        当前为供货商端演示身份，可直接体验绑定流程；正式版绑定变更需正式供货商账号或 SUP 邀请码。
      </span>
    </div>

    <div class="bind-grid">
      <article class="bind-card">
        <div class="bind-status">
          <span class="status-dot" :class="{ on: bound }" />
          <div>
            <strong>{{ bound ? '供货网络已绑定' : '等待绑定供货网络' }}</strong>
            <small>{{ bound ? '当前工作台已按网络与门店 ID 隔离' : '绑定后才会加载网络需求与库存' }}</small>
          </div>
        </div>

        <label class="field-label" for="supplier-invite">供货商邀请码</label>
        <div class="code-row">
          <el-input
            id="supplier-invite"
            v-model="code"
            size="large"
            maxlength="8"
            placeholder="SUP-XXXX"
            clearable
            @keyup.enter="submit"
          />
          <el-button type="primary" size="large" :loading="binding" @click="submit">
            绑定网络
          </el-button>
        </div>
        <div class="code-hint">
          <span>仅接受 SUP-XXXX，错误类型会被后端 400 拒绝</span>
          <button type="button" @click="fillDemoCode">填入演示码 SUP-8K2M</button>
        </div>

        <div class="network-preview" :class="{ on: bound }">
          <div class="preview-head">
            <span>当前网络</span>
            <span class="net-badge">{{ bound ? '已绑定' : '未绑定' }}</span>
          </div>
          <strong>{{ networkName }}</strong>
          <p v-if="bound">
            {{ stores.length }} 家绑定门店 · {{ dashboard?.metrics?.requests ?? 0 }} 条网络需求 ·
            今日 {{ dashboard?.metrics?.today_requests ?? 0 }} 单
          </p>
          <p v-else>绑定成功后，只展示该网络被分配的门店、需求与库存，不展示其他网络数据。</p>
          <div v-if="bound" class="store-tags">
            <span v-for="store in stores" :key="store.id">{{ store.name }}</span>
          </div>
        </div>

        <div class="permission-box">
          <span class="permission-title"><el-icon><Lock /></el-icon>隔离边界</span>
          <ul>
            <li>不展示未分配门店与其他供货网络的任何数据</li>
            <li>不展示全局缺口、其他网络库存与指挥台审计</li>
            <li>商品、批次、发货与签收均按网络与门店 ID 校验</li>
            <li>演示模式可切换身份；正式版按账号、角色与邀请码隔离</li>
          </ul>
        </div>
      </article>

      <aside class="guide-card">
        <h3>供货商接入流程</h3>
        <ol>
          <li><b>自助注册</b><span>注册供货商账号，自动成为自己网络的 Owner</span></li>
          <li><b>已有网络</b><span>旧账号可输入平台 / 总部签发的 SUP 码加入网络</span></li>
          <li><b>门店协同</b><span>你生成 ST 码，或审批门店的 SUP / 搜索申请</span></li>
          <li><b>接单履约</b><span>接单 → 备货 → 填写物流发货 → 门店签收</span></li>
        </ol>
        <div class="guide-note">
          <el-icon><InfoFilled /></el-icon>
          门店码与供货商码完全独立：混用会被后端直接拒绝，并记录失败审计。
        </div>
        <div class="demo-code-card">
          <span>演示供货商邀请码</span>
          <strong>SUP-8K2M</strong>
          <small>7 天有效 · 演示网络接入码</small>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.supplier-bind { display: flex; flex-direction: column; gap: 14px; }
.bind-head { padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.bind-head h2 { margin: 5px 0 5px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.bind-head p { max-width: 760px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.demo-bind-note { display: flex; align-items: flex-start; gap: 7px; padding: 10px 13px; border: 1px solid #cfe8d9; border-radius: 11px; color: #2a6e52; background: #f3fbf6; font-size: 10px; line-height: 1.6; }
.demo-bind-note .el-icon { flex: 0 0 auto; margin-top: 2px; }
.bind-grid { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(260px, 0.75fr); gap: 14px; }
.bind-card, .guide-card { padding: 20px; border: 1px solid #dceae0; border-radius: 16px; background: #fff; box-shadow: 0 10px 22px rgba(22, 77, 57, 0.045); }
.bind-status { display: flex; align-items: center; gap: 9px; padding: 10px 12px; margin-bottom: 15px; border-radius: 11px; background: #f7fbf8; }
.status-dot { width: 9px; height: 9px; border-radius: 50%; background: #d4a55a; box-shadow: 0 0 0 4px rgba(212, 165, 90, 0.16); }
.status-dot.on { background: #1f9a70; box-shadow: 0 0 0 4px rgba(31, 154, 112, 0.16); }
.bind-status strong { display: block; color: #294d3b; font-size: 11px; }
.bind-status small { color: #91a598; font-size: 9px; }
.field-label { display: block; margin-bottom: 7px; color: #52705f; font-size: 10px; font-weight: 650; }
.code-row { display: flex; gap: 8px; }
.code-row :deep(.el-input__inner) { font-family: 'SFMono-Regular', Consolas, monospace; font-size: 16px; font-weight: 700; letter-spacing: 0.12em; }
.code-hint { display: flex; justify-content: space-between; gap: 8px; margin-top: 7px; color: #98aa9e; font-size: 8px; }
.code-hint button { padding: 0; border: 0; color: #1b7356; background: transparent; font-size: 8px; font-weight: 650; cursor: pointer; }
.network-preview { margin-top: 16px; padding: 13px; border: 1px dashed #dce9e1; border-radius: 11px; background: #fbfdfb; }
.network-preview.on { border-color: #b7ddc8; background: #f5fcf8; }
.preview-head { display: flex; justify-content: space-between; color: #8ba094; font-size: 9px; }
.net-badge { padding: 1px 6px; border-radius: 999px; color: #9a6616; background: #fff0ce; font-size: 8px; }
.network-preview.on .net-badge { color: #1f7b59; background: #e2f6ec; }
.network-preview strong { display: block; margin: 7px 0 4px; color: #1d4734; font-size: 17px; font-weight: 720; }
.network-preview p { margin: 0; color: #849b8d; font-size: 9px; line-height: 1.55; }
.store-tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 8px; }
.store-tags span { padding: 2px 6px; border-radius: 999px; color: #356a52; background: #e8f6ee; font-size: 8px; }
.permission-box { margin-top: 14px; padding: 12px; border-radius: 11px; background: #f7fbf8; }
.permission-title { display: inline-flex; align-items: center; gap: 5px; color: #436b57; font-size: 9px; font-weight: 700; }
.permission-box ul { margin: 7px 0 0; padding-left: 15px; color: #82998b; font-size: 9px; line-height: 1.7; }
.guide-card h3 { margin: 0 0 12px; color: #1d4734; font-size: 14px; font-weight: 720; }
.guide-card ol { display: flex; flex-direction: column; gap: 11px; margin: 0; padding: 0; list-style: none; counter-reset: step; }
.guide-card li { position: relative; padding-left: 26px; counter-increment: step; }
.guide-card li::before { position: absolute; left: 0; top: 0; display: grid; width: 18px; height: 18px; place-items: center; border-radius: 6px; color: #1b6f53; background: #e6f6ed; content: counter(step); font-size: 8px; font-weight: 750; }
.guide-card li b { display: block; color: #345943; font-size: 10px; }
.guide-card li span { color: #91a598; font-size: 8px; line-height: 1.5; }
.guide-note { display: flex; gap: 6px; margin-top: 15px; padding: 9px; border-radius: 8px; color: #8a6b2a; background: #fffaf0; font-size: 8px; line-height: 1.5; }
.demo-code-card { display: flex; flex-direction: column; gap: 2px; margin-top: 13px; padding: 11px; border: 1px solid #cde7d9; border-radius: 10px; background: #f4fcf7; }
.demo-code-card span { color: #7f9a89; font-size: 8px; }
.demo-code-card strong { color: #1a6e51; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 18px; letter-spacing: 0.12em; }
.demo-code-card small { color: #9bada2; font-size: 8px; }

@media (max-width: 900px) {
  .bind-grid { grid-template-columns: 1fr; }
}
</style>
