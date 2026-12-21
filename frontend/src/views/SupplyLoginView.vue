<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  Back,
  CircleCheck,
  DataAnalysis,
  Key,
  Loading,
  Lock,
  Shop,
  User,
  Van,
  Warning,
} from '@element-plus/icons-vue'
import { supplyApi } from '@/api'
import SupplyAccessPanel from '@/components/SupplyAccessPanel.vue'
import { useAuthStore } from '@/stores/auth'
import { persistSupplySession } from '@/utils/supplySession'

type Portal = 'store' | 'supplier' | 'admin'

interface PortalEntry {
  key: Portal
  title: string
  subtitle: string
  badge: string
  icon: typeof Shop
  accent: string
  menus: string[]
  demoAccount: string
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const entries: PortalEntry[] = [
  {
    key: 'store',
    title: '门店端',
    subtitle: '注册本店后，用 ST 直接绑定或向供货商提交申请',
    badge: 'STORE',
    icon: Shop,
    accent: 'mint',
    menus: ['门店概览', '绑定供货商', '本店要货', '配货签收', '本店溯源'],
    demoAccount: 'store_community',
  },
  {
    key: 'supplier',
    title: '供货商端',
    subtitle: '注册即网络 Owner，自己生成 ST 码并审批门店',
    badge: 'SUPPLIER',
    icon: Van,
    accent: 'teal',
    menus: ['供货商概览', '门店协同', '待接单需求', '备货 / 发货', '物流与批次', '供货商溯源'],
    demoAccount: 'supplier_demo',
  },
  {
    key: 'admin',
    title: '指挥台',
    subtitle: '可选总部 / 连锁 / 演示管理员：全局 KPI、网络与审计',
    badge: 'COMMAND',
    icon: DataAnalysis,
    accent: 'amber',
    menus: ['总部总览', '双邀请码管理', '供货网络绑定', '审计日志'],
    demoAccount: 'demo',
  },
]

const queryPortal = String(route.query.portal || '') as Portal
const active = ref<Portal>(entries.some((item) => item.key === queryPortal) ? queryPortal : 'store')
const activeEntry = computed(() => entries.find((item) => item.key === active.value) || entries[0])
const loading = ref(false)
const registering = ref(false)
const demoOpen = ref(false)
const demoEnabled = ref(false)
const errorText = ref('')
const mode = ref<'login' | 'register'>(
  String(route.query.mode || '') === 'register' && active.value !== 'admin' ? 'register' : 'login',
)
// 企业登录页也可能被普通访客打开：演示入口只对 C 端演示账号 / 管理员显示。
const demoAccessAllowed = computed(
  () =>
    auth.isAuthenticated &&
    Boolean(auth.user?.is_demo || auth.user?.role === 'admin'),
)

const form = reactive({
  username: '',
  password: '',
  invite_code: '',
})

const registerForm = reactive({
  username: '',
  password: '',
  confirm_password: '',
  company_name: '',
  contact_name: '',
  phone: '',
  address: '',
})

function choosePortal(key: Portal) {
  active.value = key
  form.invite_code = ''
  errorText.value = ''
  if (key === 'admin') mode.value = 'login'
}

function switchMode(next: 'login' | 'register') {
  if (next === 'register' && active.value === 'admin') {
    active.value = 'store'
  }
  mode.value = next
  errorText.value = ''
}

function validateRegister(): string {
  if (active.value === 'admin') return '指挥台不开放自助注册，请使用管理员账号登录'
  if (!registerForm.username.trim()) return '请填写企业账号'
  if (!/^[A-Za-z0-9_\u4e00-\u9fa5]{3,20}$/.test(registerForm.username.trim())) {
    return '企业账号需为 3-20 位中文、字母、数字或下划线'
  }
  if (registerForm.password.length < 8 || !/[A-Za-z]/.test(registerForm.password) || !/\d/.test(registerForm.password)) {
    return '密码至少 8 位，且同时包含字母和数字'
  }
  if (registerForm.password !== registerForm.confirm_password) return '两次输入的密码不一致'
  if (!registerForm.company_name.trim()) {
    return active.value === 'store' ? '请填写门店名称' : '请填写供货网络名称'
  }
  if (!registerForm.contact_name.trim()) return '请填写联系人'
  if (!registerForm.phone.trim()) return '请填写联系电话'
  return ''
}

async function submitRegister() {
  const message = validateRegister()
  if (message) {
    errorText.value = message
    return
  }
  registering.value = true
  errorText.value = ''
  try {
    const result = await supplyApi.registerEnterprise({
      portal: active.value as 'store' | 'supplier',
      username: registerForm.username.trim(),
      password: registerForm.password,
      company_name: registerForm.company_name.trim(),
      contact_name: registerForm.contact_name.trim(),
      phone: registerForm.phone.trim(),
      address: registerForm.address.trim(),
      display_name: registerForm.contact_name.trim(),
    })
    finishLogin(result)
  } catch (error) {
    errorText.value = apiErrorMessage(error)
  } finally {
    registering.value = false
  }
}

function finishLogin(result: Awaited<ReturnType<typeof supplyApi.login>>) {
  // 企业账号只替换企业会话，不覆盖 C 端家庭账号；旧演示/门店缓存已由持久化函数清理。
  persistSupplySession(result)
  if (result.session.onboarding_required) {
    ElMessage.success('登录成功，请先绑定门店或供货网络')
  } else {
    ElMessage.success(result.binding_message || `已进入${result.session.role_label}`)
  }
  window.location.assign('/supply')
}

async function submit() {
  if (!form.username.trim() || !form.password) {
    errorText.value = '请输入账号和密码'
    return
  }
  if (active.value === 'admin' && form.invite_code.trim()) {
    errorText.value = '指挥台不需要邀请码，请使用管理员账号登录'
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    const result = await supplyApi.login({
      portal: active.value,
      username: form.username.trim(),
      password: form.password,
      invite_code: form.invite_code.trim() || undefined,
    })
    finishLogin(result)
  } catch (error) {
    errorText.value = apiErrorMessage(error)
  } finally {
    loading.value = false
  }
}

function apiErrorMessage(error: unknown): string {
  if (typeof error === 'object' && error !== null && 'message' in error) {
    return String((error as { message?: string }).message || '登录失败，请稍后重试')
  }
  return '登录失败，请稍后重试'
}

function backFamily() {
  router.push('/')
}

onMounted(async () => {
  try {
    const config = await supplyApi.authConfig()
    demoEnabled.value = Boolean(config.demo_mode)
  } catch {
    demoEnabled.value = false
  }
})
</script>

<template>
  <div class="supply-login-page">
    <header class="login-brandbar">
      <button type="button" class="brand-home" @click="backFamily">
        <span class="brand-mark">膳</span>
        <span>
          <strong>智膳云供</strong>
          <small>ENTERPRISE SUPPLY</small>
        </span>
      </button>
      <button type="button" class="family-link" @click="backFamily">
        <el-icon><Back /></el-icon>
        返回家庭端
      </button>
    </header>

    <main class="login-main">
      <section class="login-hero">
        <span class="hero-kicker">DIRECT B2B · 乡镇供货商与门店直连</span>
        <h1>供货商就是 Owner，<br />门店直连，不必等指挥台。</h1>
        <p class="hero-desc">
          供货商注册后自动拥有自己的供货网络，可生成 ST 码、审批门店申请、接单发货；
          门店注册后用 ST 码直接绑定，或用 SUP 码 / 搜索供货商提交申请。
          只有总部、连锁或演示管理员才需要可选的指挥台。
        </p>

        <div class="hero-points">
          <span><el-icon><CircleCheck /></el-icon> 供货商自助建网</span>
          <span><el-icon><CircleCheck /></el-icon> ST 即时绑定 / SUP 审批</span>
          <span><el-icon><CircleCheck /></el-icon> 跨店 / 跨网络 403 + 审计</span>
        </div>

        <div class="entry-grid">
          <button
            v-for="entry in entries"
            :key="entry.key"
            type="button"
            class="entry-card"
            :class="[`accent-${entry.accent}`, { active: active === entry.key }]"
            @click="choosePortal(entry.key)"
          >
            <span class="entry-icon"><el-icon><component :is="entry.icon" /></el-icon></span>
            <span class="entry-copy">
              <em>{{ entry.badge }}</em>
              <strong>{{ entry.title }}</strong>
              <small>{{ entry.subtitle }}</small>
            </span>
            <el-icon class="entry-arrow"><ArrowRight /></el-icon>
          </button>
        </div>
      </section>

      <section class="login-panel">
        <div class="mode-switch">
          <button type="button" :class="{ active: mode === 'login' }" @click="switchMode('login')">账号登录</button>
          <button
            v-if="active !== 'admin'"
            type="button"
            :class="{ active: mode === 'register' }"
            @click="switchMode('register')"
          >
            注册企业账号
          </button>
        </div>

        <div class="panel-head">
          <span class="panel-badge">{{ activeEntry.badge }} PORTAL</span>
          <h2>{{ mode === 'register' ? `注册${activeEntry.title}` : `${activeEntry.title}登录` }}</h2>
          <p>
            {{
              mode === 'register'
                ? active === 'store'
                  ? '注册后立即拥有本店门店身份，再用 ST 码绑定或向供货商提交申请。'
                  : '注册后自动拥有自己的供货网络，可生成 ST 码、审批并管理绑定门店。'
                : activeEntry.subtitle
            }}
          </p>
        </div>

        <p v-if="mode === 'login' && active !== 'admin'" class="unbound-login-note">
          <el-icon><InfoFilled /></el-icon>
          新注册的普通账号默认<strong>未绑定门店 / 未绑定供货网络</strong>，可先登录，再通过 ST / SUP 邀请码完成绑定。
        </p>

        <ul v-if="mode === 'login'" class="menu-preview">
          <li v-for="menu in activeEntry.menus" :key="menu">{{ menu }}</li>
        </ul>

        <el-form v-if="mode === 'login'" class="login-form" label-position="top" @submit.prevent="submit">
          <el-form-item label="账号">
            <el-input v-model="form.username" size="large" autocomplete="username" placeholder="请输入企业账号">
              <template #prefix><el-icon><User /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="form.password"
              size="large"
              type="password"
              show-password
              autocomplete="current-password"
              placeholder="请输入登录密码"
              @keyup.enter="submit"
            >
              <template #prefix><el-icon><Lock /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-form-item v-if="active !== 'admin'" label="企业邀请码（可选）">
            <el-input
              v-model="form.invite_code"
              size="large"
              :placeholder="active === 'store' ? 'ST 直接绑定 / SUP 提交申请' : 'SUP-XXXX：绑定供货网络'"
              @keyup.enter="submit"
            >
              <template #prefix><el-icon><Key /></el-icon></template>
            </el-input>
            <p class="field-hint">
              {{
                active === 'store'
                  ? 'ST 码立即绑定供货商；SUP 码提交绑定申请，待供货商同意后生效。登录后也可在门店端搜索供货商。'
                  : '已有绑定网络可留空；新供货商注册后会自动拥有自己的网络。'
              }}
            </p>
          </el-form-item>
        </el-form>

        <el-form v-else class="login-form register-form" label-position="top" @submit.prevent="submitRegister">
          <el-form-item :label="active === 'store' ? '门店名称' : '供货网络名称'">
            <el-input
              v-model="registerForm.company_name"
              size="large"
              maxlength="100"
              :placeholder="active === 'store' ? '如：青石镇惠民超市' : '如：青石镇鲜达供应链'"
            >
              <template #prefix><el-icon><Shop /></el-icon></template>
            </el-input>
          </el-form-item>
          <div class="register-row">
            <el-form-item label="联系人">
              <el-input v-model="registerForm.contact_name" size="large" maxlength="40" placeholder="负责人姓名" />
            </el-form-item>
            <el-form-item label="联系电话">
              <el-input v-model="registerForm.phone" size="large" maxlength="30" placeholder="手机或座机" />
            </el-form-item>
          </div>
          <el-form-item label="地址（可选）">
            <el-input v-model="registerForm.address" size="large" maxlength="200" placeholder="乡镇 / 街道 / 门牌" />
          </el-form-item>
          <el-form-item label="企业账号">
            <el-input v-model="registerForm.username" size="large" maxlength="20" autocomplete="username" placeholder="3-20 位字母、数字、中文或下划线">
              <template #prefix><el-icon><User /></el-icon></template>
            </el-input>
          </el-form-item>
          <div class="register-row">
            <el-form-item label="密码">
              <el-input v-model="registerForm.password" size="large" type="password" show-password placeholder="至少 8 位，含字母和数字" />
            </el-form-item>
            <el-form-item label="确认密码">
              <el-input v-model="registerForm.confirm_password" size="large" type="password" show-password placeholder="再次输入密码" @keyup.enter="submitRegister" />
            </el-form-item>
          </div>
        </el-form>

        <p v-if="errorText" class="login-error"><el-icon><Warning /></el-icon>{{ errorText }}</p>

        <button
          v-if="mode === 'login'"
          type="button"
          class="submit-btn"
          :class="`accent-${activeEntry.accent}`"
          :disabled="loading"
          @click="submit"
        >
          <el-icon v-if="loading" class="is-loading"><Loading /></el-icon>
          <span>{{ loading ? '正在校验账号身份…' : `进入${activeEntry.title}` }}</span>
          <el-icon v-if="!loading"><ArrowRight /></el-icon>
        </button>
        <button
          v-else
          type="button"
          class="submit-btn"
          :class="`accent-${activeEntry.accent}`"
          :disabled="registering"
          @click="submitRegister"
        >
          <el-icon v-if="registering" class="is-loading"><Loading /></el-icon>
          <span>{{ registering ? '正在创建企业身份…' : `注册并进入${activeEntry.title}` }}</span>
          <el-icon v-if="!registering"><ArrowRight /></el-icon>
        </button>

        <p v-if="mode === 'login' && active !== 'admin'" class="register-entry">
          还没有企业账号？
          <button type="button" @click="switchMode('register')">注册门店 / 供货商</button>
          后即可直连协同。
        </p>

        <div v-if="mode === 'login' && demoEnabled && demoAccessAllowed" class="demo-account">
          <span>本端演示账号</span>
          <strong>{{ activeEntry.demoAccount }}</strong>
          <small>密码见部署配置，默认 demo123456</small>
        </div>

        <div v-if="mode === 'login' && demoEnabled && demoAccessAllowed" class="demo-entry">
          <button type="button" class="demo-btn" @click="demoOpen = true">
            <el-icon><Key /></el-icon>
            评委演示模式
          </button>
          <p>仅用于评委快速演示多角色闭环，正式版按账号与邀请码隔离</p>
        </div>

        <p v-else-if="mode === 'login' && demoEnabled" class="demo-gate-hint">
          <el-icon><Lock /></el-icon>
          一键演示仅对演示账号 / 管理员开放；请先使用 demo 演示账号进入家庭端，或使用企业账号密码 / 邀请码登录。
        </p>
      </section>
    </main>

    <SupplyAccessPanel v-model="demoOpen" />
  </div>
</template>

<style scoped>
.supply-login-page {
  min-height: 100vh;
  color: #17372c;
  background:
    radial-gradient(circle at 8% 4%, rgba(79, 201, 143, 0.16), transparent 32%),
    #eef5ef;
}

.login-brandbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 22px 30px;
}

.brand-home {
  display: inline-flex;
  align-items: center;
  gap: 11px;
  border: 0;
  background: transparent;
  color: #123a2c;
  cursor: pointer;
  text-align: left;
}

.brand-mark {
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 13px;
  color: #fff;
  background: linear-gradient(145deg, #176149, #2e9f74);
  font-size: 20px;
  font-weight: 800;
  box-shadow: 0 8px 20px rgba(24, 96, 72, 0.2);
}

.brand-home strong {
  display: block;
  font-size: 17px;
  letter-spacing: 0.04em;
}

.brand-home small {
  display: block;
  margin-top: 2px;
  color: #628274;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.family-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid #cfe1d7;
  border-radius: 9px;
  color: #396653;
  background: rgba(255, 255, 255, 0.76);
  font-size: 11px;
  font-weight: 650;
  cursor: pointer;
}

.login-main {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(360px, 0.8fr);
  gap: 24px;
  max-width: 1280px;
  margin: 0 auto;
  padding: 4px 30px 42px;
}

.login-hero {
  position: relative;
  overflow: hidden;
  padding: 44px 44px 36px;
  border-radius: 26px;
  color: #f4fffa;
  background:
    radial-gradient(circle at 90% 8%, rgba(129, 239, 184, 0.2), transparent 32%),
    radial-gradient(circle at 12% 100%, rgba(54, 177, 126, 0.18), transparent 36%),
    linear-gradient(135deg, #0a3027 0%, #104638 55%, #17624a 100%);
  box-shadow: 0 24px 50px rgba(13, 67, 49, 0.2);
}

.login-hero::after {
  position: absolute;
  right: -80px;
  bottom: -120px;
  width: 360px;
  height: 360px;
  border: 1px solid rgba(174, 246, 210, 0.14);
  border-radius: 50%;
  box-shadow: 0 0 0 42px rgba(174, 246, 210, 0.04), 0 0 0 86px rgba(174, 246, 210, 0.025);
  content: '';
  pointer-events: none;
}

.hero-kicker {
  display: inline-block;
  color: #b8f5d5;
  font-size: 10px;
  font-weight: 760;
  letter-spacing: 0.16em;
}

.login-hero h1 {
  margin: 18px 0 18px;
  color: #ffffff;
  font-size: clamp(34px, 4.4vw, 58px);
  line-height: 1.14;
  letter-spacing: -0.02em;
}

.hero-desc {
  max-width: 720px;
  margin: 0;
  color: #d9f8e8;
  font-size: 13px;
  line-height: 1.9;
}

.hero-points {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin: 19px 0 30px;
  color: #b9f2d4;
  font-size: 10px;
  font-weight: 650;
}

.hero-points span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.entry-grid {
  position: relative;
  z-index: 1;
  display: grid;
  gap: 10px;
}

.entry-card {
  display: flex;
  align-items: center;
  gap: 13px;
  width: 100%;
  padding: 14px 15px;
  border: 1px solid rgba(191, 246, 218, 0.2);
  border-radius: 14px;
  color: #ecfff6;
  background: rgba(255, 255, 255, 0.065);
  text-align: left;
  cursor: pointer;
  transition: 0.18s ease;
}

.entry-card:hover {
  border-color: rgba(191, 246, 218, 0.46);
  background: rgba(255, 255, 255, 0.1);
}

.entry-card.active {
  border-color: #a9f2cb;
  background: rgba(255, 255, 255, 0.14);
  box-shadow: 0 0 0 1px rgba(169, 242, 203, 0.16) inset;
}

.entry-icon {
  flex: none;
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  color: #073a2a;
  background: #b6f3d2;
  font-size: 18px;
}

.entry-card.accent-teal .entry-icon {
  background: #b8efe8;
}

.entry-card.accent-amber .entry-icon {
  background: #ffe4ad;
}

.entry-copy {
  min-width: 0;
}

.entry-copy em {
  display: block;
  margin-bottom: 2px;
  color: #a8e7c7;
  font-size: 8px;
  font-style: normal;
  font-weight: 800;
  letter-spacing: 0.16em;
}

.entry-copy strong {
  display: block;
  color: #ffffff;
  font-size: 14px;
}

.entry-copy small {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  color: #c8eedb;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.entry-arrow {
  margin-left: auto;
  color: #9fe4c1;
}

.login-panel {
  align-self: start;
  padding: 30px 28px 26px;
  border: 1px solid #dcebe1;
  border-radius: 24px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow: 0 22px 48px rgba(31, 82, 60, 0.1);
}

.mode-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  margin-bottom: 20px;
  padding: 4px;
  border-radius: 11px;
  background: #eef6f1;
}

.mode-switch button {
  padding: 8px 10px;
  border: 0;
  border-radius: 8px;
  color: #628172;
  background: transparent;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.mode-switch button.active {
  color: #175d45;
  background: #ffffff;
  box-shadow: 0 3px 10px rgba(27, 83, 61, 0.1);
}

.register-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}

.register-entry {
  margin: 12px 0 0;
  color: #7d9387;
  font-size: 10px;
  line-height: 1.7;
  text-align: center;
}

.register-entry button {
  padding: 0;
  border: 0;
  color: #1b7356;
  background: transparent;
  font-size: 10px;
  font-weight: 750;
  cursor: pointer;
}

.panel-head h2 {
  margin: 9px 0 5px;
  color: #13392b;
  font-size: 25px;
}

.panel-head p {
  margin: 0;
  color: #6d8477;
  font-size: 11px;
  line-height: 1.7;
}

.panel-badge {
  color: #2b8d67;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.15em;
}

.unbound-login-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 2px 0 10px;
  padding: 8px 10px;
  border: 1px solid rgba(231, 201, 151, 0.7);
  border-radius: 10px;
  color: #7b6748;
  background: rgba(255, 250, 238, 0.9);
  font-size: 10.5px;
  line-height: 1.65;
}

.unbound-login-note .el-icon {
  margin-top: 2px;
  color: #d18e3e;
}

.unbound-login-note strong {
  color: #a96528;
}

.menu-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 16px 0 20px;
  padding: 0;
  list-style: none;
}

.menu-preview li {
  padding: 4px 8px;
  border: 1px solid #dcece3;
  border-radius: 999px;
  color: #426d59;
  background: #f5fbf7;
  font-size: 9px;
  font-weight: 650;
}

.login-form :deep(.el-form-item__label) {
  color: #3d6653;
  font-size: 11px;
  font-weight: 700;
}

.login-form :deep(.el-input__wrapper) {
  border-radius: 9px;
  box-shadow: 0 0 0 1px #d9e9df inset;
}

.field-hint {
  margin: 6px 0 0;
  color: #849b8e;
  font-size: 9px;
  line-height: 1.6;
}

.login-error {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 2px 0 12px;
  padding: 9px 11px;
  border: 1px solid #f0d6cd;
  border-radius: 9px;
  color: #a44b34;
  background: #fff5f1;
  font-size: 10px;
  line-height: 1.6;
}

.submit-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  width: 100%;
  padding: 12px 16px;
  border: 0;
  border-radius: 10px;
  color: #ffffff;
  background: linear-gradient(135deg, #176548, #2d9b70);
  font-size: 12px;
  font-weight: 760;
  cursor: pointer;
}

.submit-btn.accent-teal {
  background: linear-gradient(135deg, #126057, #24948a);
}

.submit-btn.accent-amber {
  background: linear-gradient(135deg, #8a5a10, #c48b24);
}

.submit-btn:disabled {
  cursor: wait;
  opacity: 0.72;
}

.demo-account {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 8px;
  margin-top: 13px;
  padding: 9px 11px;
  border: 1px dashed #d7e7dc;
  border-radius: 9px;
  color: #70877a;
  font-size: 9px;
}

.demo-account strong {
  color: #1f6b4f;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 10px;
}

.demo-entry {
  margin-top: 17px;
  padding-top: 15px;
  border-top: 1px solid #edf3ee;
  text-align: center;
}

.demo-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 13px;
  border: 1px solid #d8c28f;
  border-radius: 9px;
  color: #7e5a16;
  background: #fffaf0;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}

.demo-entry p {
  margin: 7px 0 0;
  color: #a08a62;
  font-size: 8px;
  line-height: 1.6;
}

.demo-gate-hint {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  gap: 5px;
  margin: 15px 0 0;
  padding: 8px 10px;
  border: 1px dashed #e2c9b0;
  border-radius: 8px;
  color: #9a6a43;
  background: #fff8f1;
  font-size: 8.5px;
  line-height: 1.55;
  text-align: left;
}

.demo-gate-hint .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.demo-dialog-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.demo-dialog-icon {
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  color: #8b5d10;
  background: #fff0cd;
  font-size: 18px;
}

.demo-dialog-head h3 {
  margin: 3px 0 0;
  color: #243d31;
  font-size: 19px;
}

.section-kicker {
  color: #9a7a3f;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.demo-warning {
  padding: 12px 14px;
  border: 1px solid #edd7ad;
  border-radius: 10px;
  color: #74541a;
  background: #fff9ed;
  font-size: 10px;
  line-height: 1.7;
}

.demo-warning strong {
  display: block;
  font-size: 11px;
}

.demo-warning p {
  margin: 5px 0 0;
}

.demo-warning code {
  padding: 1px 4px;
  border-radius: 4px;
  background: #f4e8cb;
  font-size: 9px;
}

.demo-role-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
  margin-top: 14px;
}

.demo-role {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
  padding: 13px;
  border: 1px solid #dbe8df;
  border-radius: 11px;
  color: #173c2d;
  background: #f8fcf9;
  text-align: left;
  cursor: pointer;
}

.demo-role:hover {
  border-color: #9fd6b8;
  background: #f1fbf5;
}

.demo-role-icon {
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  color: #0d4f38;
  background: #c8f0db;
}

.demo-role.accent-teal .demo-role-icon {
  background: #c6efec;
}

.demo-role.accent-amber .demo-role-icon {
  background: #ffe7b8;
}

.demo-role strong {
  font-size: 12px;
}

.demo-role small {
  color: #6e8377;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 9px;
}

.demo-role em {
  margin-top: 3px;
  color: #2c8261;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
}

@media (max-width: 980px) {
  .login-main {
    grid-template-columns: 1fr;
    padding: 0 16px 28px;
  }

  .login-hero {
    padding: 30px 22px 24px;
  }

  .login-hero h1 {
    font-size: 36px;
  }

  .login-panel {
    padding: 24px 20px;
  }
}

@media (max-width: 620px) {
  .login-brandbar {
    padding: 16px;
  }

  .login-hero h1 {
    font-size: 30px;
  }

  .hero-desc {
    font-size: 12px;
  }

  .demo-role-grid {
    grid-template-columns: 1fr;
  }

  .entry-copy small {
    white-space: normal;
  }

  .register-row {
    grid-template-columns: 1fr;
    gap: 0;
  }
}
</style>
