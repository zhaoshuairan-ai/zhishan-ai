<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  Back,
  CircleCheck,
  Connection,
  DataAnalysis,
  InfoFilled,
  Loading,
  Lock,
  Shop,
  User,
  Van,
  Warning,
} from '@element-plus/icons-vue'
import { supplyApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { persistSupplySession } from '@/utils/supplySession'
import type { SupplyLoginResult, SupplyRole } from '@/api/types'

type LoginTab = 'login' | 'register'
type RegisterPortal = 'store' | 'supplier'

interface DemoItem {
  role: SupplyRole
  title: string
  scope: string
  description: string
  icon: typeof Shop
  tone: 'mint' | 'teal' | 'amber'
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const tab = ref<LoginTab>(String(route.query.mode || '') === 'register' ? 'register' : 'login')
const registerPortal = ref<RegisterPortal>(
  String(route.query.portal || '') === 'supplier' ? 'supplier' : 'store',
)
const loading = ref(false)
const registering = ref(false)
const errorText = ref('')
const demoReady = ref(false)
const demoEnabled = ref(false)
const demoLoading = ref<SupplyRole | ''>('')
const demoError = ref('')

const demoItems: DemoItem[] = [
  {
    role: 'store',
    title: '门店端演示',
    scope: '社区店 · 本店数据',
    description: '只看本店要货、配货签收与本店溯源，体验被隔离的门店工作台。',
    icon: Shop,
    tone: 'mint',
  },
  {
    role: 'supplier',
    title: '供货商端演示',
    scope: '华北优鲜供应链 · 绑定网络',
    description: '体验门店协同、待接单、备货发货、物流批次与供货商溯源。',
    icon: Van,
    tone: 'teal',
  },
  {
    role: 'admin',
    title: '指挥台演示',
    scope: '管理员 · 全局视图',
    description: '体验总部 KPI、双邀请码、供货网络绑定与全链路审计日志。',
    icon: DataAnalysis,
    tone: 'amber',
  },
]

const loginForm = reactive({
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

const demoAccessAllowed = computed(
  () =>
    auth.isAuthenticated &&
    Boolean(auth.user?.is_demo || auth.user?.role === 'admin'),
)

const demoGateText = computed(() => {
  if (!demoReady.value) return '正在校验演示配置…'
  if (!demoEnabled.value) return '当前部署已关闭演示模式，请使用企业账号登录'
  if (!demoAccessAllowed.value) {
    return '一键演示仅对 demo 演示账号或管理员开放，普通企业账号请使用账号登录'
  }
  return '演示会话独立，不写入你的普通账号数据'
})

function switchTab(next: LoginTab) {
  tab.value = next
  errorText.value = ''
}

function switchRegisterPortal(next: RegisterPortal) {
  if (registerPortal.value === next) return
  registerPortal.value = next
  errorText.value = ''
}

function validateRegister(): string {
  if (!registerForm.username.trim()) return '请填写企业账号'
  if (!/^[A-Za-z0-9_\u4e00-\u9fa5]{3,20}$/.test(registerForm.username.trim())) {
    return '企业账号需为 3-20 位中文、字母、数字或下划线'
  }
  if (
    registerForm.password.length < 8 ||
    !/[A-Za-z]/.test(registerForm.password) ||
    !/\d/.test(registerForm.password)
  ) {
    return '密码至少 8 位，且同时包含字母和数字'
  }
  if (registerForm.password !== registerForm.confirm_password) {
    return '两次输入的密码不一致'
  }
  if (!registerForm.company_name.trim()) {
    return registerPortal.value === 'store' ? '请填写门店名称' : '请填写供货网络名称'
  }
  if (!registerForm.contact_name.trim()) return '请填写联系人'
  if (!registerForm.phone.trim()) return '请填写联系电话'
  return ''
}

function apiErrorMessage(error: unknown, fallback: string): string {
  if (typeof error === 'object' && error !== null && 'message' in error) {
    return String((error as { message?: string }).message || fallback)
  }
  return fallback
}

function finishLogin(result: SupplyLoginResult) {
  // 企业账号只替换企业会话，不覆盖 C 端家庭账号；旧演示/门店缓存由持久化函数清理。
  persistSupplySession(result)
  if (result.session.onboarding_required) {
    ElMessage.success('登录成功，请先绑定门店或供货网络')
  } else {
    ElMessage.success(
      result.binding_message || `已自动进入${result.session.role_label || '企业工作台'}`,
    )
  }
  // 整页进入企业工作台，确保上一角色的菜单、路由与缓存不会残留。
  window.location.assign('/supply')
}

async function submitLogin() {
  if (!loginForm.username.trim() || !loginForm.password) {
    errorText.value = '请输入企业账号和密码'
    return
  }
  loading.value = true
  errorText.value = ''
  try {
    const result = await supplyApi.login({
      // 后端按企业账号角色自动分流；未绑定账号由 ST/SUP 邀请码决定引导端。
      portal: 'auto',
      username: loginForm.username.trim(),
      password: loginForm.password,
      invite_code: loginForm.invite_code.trim() || undefined,
    })
    finishLogin(result)
  } catch (error) {
    errorText.value = apiErrorMessage(error, '企业账号登录失败，请稍后重试')
  } finally {
    loading.value = false
  }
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
      portal: registerPortal.value,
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
    errorText.value = apiErrorMessage(error, '企业账号注册失败，请稍后重试')
  } finally {
    registering.value = false
  }
}

async function enterDemo(role: SupplyRole) {
  if (demoLoading.value) return
  if (!demoReady.value) {
    demoError.value = '正在校验演示配置，请稍后重试'
    return
  }
  if (!demoEnabled.value) {
    demoError.value = '当前部署已关闭演示模式，请使用企业账号登录'
    return
  }
  if (!demoAccessAllowed.value) {
    demoError.value = '一键演示仅对 demo 演示账号或管理员开放，请先返回家庭端登录 demo 账号'
    return
  }
  demoError.value = ''
  demoLoading.value = role
  ElMessage({
    message: '当前为演示角色，不修改你的普通账号数据',
    type: 'info',
    duration: 2200,
    grouping: true,
  })
  try {
    const result = await supplyApi.demoSession(role)
    finishLogin(result)
  } catch (error) {
    demoError.value = apiErrorMessage(error, '演示会话创建失败，请稍后重试')
    demoLoading.value = ''
  }
}

function backFamily() {
  void router.push(auth.isAuthenticated ? '/' : { name: 'login' })
}

onMounted(() => {
  if (auth.isAuthenticated) {
    void auth.fetchMe().catch(() => undefined)
  }
  void supplyApi
    .authConfig()
    .then((config) => {
      demoEnabled.value = Boolean(config.demo_mode)
    })
    .catch(() => {
      demoEnabled.value = false
    })
    .finally(() => {
      demoReady.value = true
    })
})
</script>

<template>
  <div class="supply-login-page">
    <header class="login-topbar">
      <button type="button" class="brand-home" @click="backFamily">
        <span class="brand-mark">膳</span>
        <span class="brand-copy">
          <strong>智膳云供</strong>
          <small>ENTERPRISE SUPPLY</small>
        </span>
      </button>
      <div class="topbar-actions">
        <span class="session-pill"><el-icon><Lock /></el-icon> 企业独立会话</span>
        <button type="button" class="family-link" @click="backFamily">
          <el-icon><Back /></el-icon>
          返回家庭端
        </button>
      </div>
    </header>

    <main class="login-main">
      <section class="story-panel">
        <span class="story-kicker"><el-icon><Connection /></el-icon> 企业协同 · 从真实绑定开始</span>
        <h1>供货商建网，<br />门店直连，<br /><em>指挥台只看全局。</em></h1>
        <p class="story-desc">
          智膳云供把乡镇供货商、门店与总部放进同一套可审计的协同网络。
          企业账号与个人 / 家庭账号相互独立，企业数据不会被个人账号继承。
        </p>

        <div class="flow-list">
          <article class="flow-item">
            <span class="flow-no">01</span>
            <div>
              <strong>供货商自助建网</strong>
              <p>注册即成为自己供货网络的 Owner，生成 ST 邀请码，直接审批门店、接单、备货、发货与批次溯源。</p>
            </div>
          </article>
          <article class="flow-item">
            <span class="flow-no">02</span>
            <div>
              <strong>门店凭 ST 直连，或用 SUP 申请</strong>
              <p>门店注册后输入 ST 邀请码立即绑定供货商；也可用 SUP 码提交申请，由供货网络 Owner 审批后生效。</p>
            </div>
          </article>
          <article class="flow-item">
            <span class="flow-no">03</span>
            <div>
              <strong>指挥台仅管理员 / 演示</strong>
              <p>总部、连锁或评委演示管理员使用指挥台查看全局网络、双邀请码与审计日志；普通企业账号按角色进入自己的工作台。</p>
            </div>
          </article>
        </div>

        <div class="story-security">
          <el-icon><Lock /></el-icon>
          <span>门店只看本店、供货商只看绑定网络；跨店 / 跨网络访问返回 403 并写入审计日志。</span>
        </div>
      </section>

      <section class="login-panel">
        <div class="panel-head">
          <span class="panel-kicker">ENTERPRISE ACCOUNT</span>
          <h2>企业版 · 智膳云供</h2>
          <p>个人 / 家庭账号与企业账号相互独立：企业版使用企业账号登录或注册，也可用有效 ST / SUP 邀请码绑定。</p>
        </div>

        <div class="mode-tabs" role="tablist" aria-label="企业账号操作">
          <button
            type="button"
            :class="{ active: tab === 'login' }"
            role="tab"
            :aria-selected="tab === 'login'"
            @click="switchTab('login')"
          >
            账号登录
          </button>
          <button
            type="button"
            :class="{ active: tab === 'register' }"
            role="tab"
            :aria-selected="tab === 'register'"
            @click="switchTab('register')"
          >
            注册企业账号
          </button>
        </div>

        <p v-if="errorText" class="login-error">
          <el-icon><Warning /></el-icon>
          {{ errorText }}
        </p>

        <el-form
          v-if="tab === 'login'"
          class="login-form"
          label-position="top"
          @submit.prevent="submitLogin"
        >
          <el-form-item label="企业账号">
            <el-input
              v-model="loginForm.username"
              size="large"
              autocomplete="username"
              placeholder="请输入企业账号"
            >
              <template #prefix><el-icon><User /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-form-item label="登录密码">
            <el-input
              v-model="loginForm.password"
              size="large"
              type="password"
              show-password
              autocomplete="current-password"
              placeholder="请输入登录密码"
              @keyup.enter="submitLogin"
            >
              <template #prefix><el-icon><Lock /></el-icon></template>
            </el-input>
          </el-form-item>
          <el-form-item label="ST / SUP 邀请码（选填）">
            <el-input
              v-model="loginForm.invite_code"
              size="large"
              maxlength="32"
              autocomplete="off"
              placeholder="已有企业账号可留空；未绑定账号填写邀请码"
              @keyup.enter="submitLogin"
            >
              <template #prefix><el-icon><Connection /></el-icon></template>
            </el-input>
            <p class="field-hint">
              系统会按账号角色自动进入门店端、供货商端或指挥台。新账号填写 ST 码创建门店并直连供货商，填写 SUP 码加入供货网络。
            </p>
          </el-form-item>

          <button type="button" class="submit-btn" :disabled="loading" @click="submitLogin">
            <el-icon v-if="loading" class="is-loading"><Loading /></el-icon>
            <span>{{ loading ? '正在校验企业身份…' : '登录企业工作台' }}</span>
            <el-icon v-if="!loading"><ArrowRight /></el-icon>
          </button>

          <p class="form-note">
            <el-icon><InfoFilled /></el-icon>
            未绑定账号会先进入空白引导页，绑定前不会加载任何企业看板、库存或要货数据。
          </p>
        </el-form>

        <el-form
          v-else
          class="login-form register-form"
          label-position="top"
          @submit.prevent="submitRegister"
        >
          <div class="register-role">
            <button
              type="button"
              :class="{ active: registerPortal === 'store' }"
              @click="switchRegisterPortal('store')"
            >
              <el-icon><Shop /></el-icon>
              注册门店
              <small>凭 ST 直连 / SUP 申请</small>
            </button>
            <button
              type="button"
              :class="{ active: registerPortal === 'supplier' }"
              @click="switchRegisterPortal('supplier')"
            >
              <el-icon><Van /></el-icon>
              注册供货商
              <small>自助建网并生成 ST 码</small>
            </button>
          </div>

          <el-form-item :label="registerPortal === 'store' ? '门店名称' : '供货网络名称'">
            <el-input
              v-model="registerForm.company_name"
              size="large"
              maxlength="100"
              :placeholder="registerPortal === 'store' ? '如：青石镇惠民超市' : '如：青石镇鲜达供应链'"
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
            <el-input
              v-model="registerForm.username"
              size="large"
              maxlength="20"
              autocomplete="username"
              placeholder="3-20 位字母、数字、中文或下划线"
            >
              <template #prefix><el-icon><User /></el-icon></template>
            </el-input>
          </el-form-item>
          <div class="register-row">
            <el-form-item label="密码">
              <el-input
                v-model="registerForm.password"
                size="large"
                type="password"
                show-password
                placeholder="至少 8 位，含字母和数字"
              />
            </el-form-item>
            <el-form-item label="确认密码">
              <el-input
                v-model="registerForm.confirm_password"
                size="large"
                type="password"
                show-password
                placeholder="再次输入密码"
                @keyup.enter="submitRegister"
              />
            </el-form-item>
          </div>

          <button type="button" class="submit-btn" :disabled="registering" @click="submitRegister">
            <el-icon v-if="registering" class="is-loading"><Loading /></el-icon>
            <span>{{ registering ? '正在创建企业账号…' : `注册并进入${registerPortal === 'store' ? '门店端' : '供货商端'}` }}</span>
            <el-icon v-if="!registering"><ArrowRight /></el-icon>
          </button>

          <p class="form-note">
            <el-icon><CircleCheck /></el-icon>
            {{ registerPortal === 'store'
              ? '注册后拥有独立门店身份，再用 ST 码绑定供货商或提交 SUP 申请。'
              : '注册后自动拥有自己的供货网络，可生成 ST 码并管理绑定门店。' }}
          </p>
        </el-form>

        <div class="panel-foot">
          <span><el-icon><Lock /></el-icon> 角色 / 门店 / 供货网络三重隔离</span>
          <span>操作留痕 · 可审计</span>
        </div>
      </section>
    </main>

    <section class="demo-dock">
      <header class="demo-head">
        <div>
          <span class="demo-kicker">DEMO EXPERIENCE</span>
          <h2>演示体验入口</h2>
          <p>门店端 / 供货商端 / 指挥台三端独立演示，方便快速查看完整协同链路。</p>
        </div>
        <span class="demo-gate" :class="{ locked: !demoEnabled || !demoAccessAllowed }">
          <el-icon><Lock /></el-icon>
          {{ demoGateText }}
        </span>
      </header>

      <div class="demo-grid">
        <button
          v-for="item in demoItems"
          :key="item.role"
          type="button"
          class="demo-card"
          :class="[`tone-${item.tone}`, { loading: demoLoading === item.role }]"
          :disabled="Boolean(demoLoading)"
          @click="enterDemo(item.role)"
        >
          <span class="demo-icon"><el-icon><component :is="item.icon" /></el-icon></span>
          <span class="demo-copy">
            <strong>{{ item.title }}</strong>
            <small>{{ item.scope }}</small>
            <span>{{ item.description }}</span>
          </span>
          <span class="demo-go">
            <span v-if="demoLoading === item.role" class="demo-loading">进入中</span>
            <template v-else>
              进入演示
              <el-icon><ArrowRight /></el-icon>
            </template>
          </span>
        </button>
      </div>

      <p v-if="demoError" class="demo-error">
        <el-icon><Warning /></el-icon>
        {{ demoError }}
      </p>
      <p v-else-if="!demoAccessAllowed" class="demo-help">
        想快速体验？请先返回家庭端登录 <strong>demo</strong> 演示账号，再进入企业版使用三端演示。
      </p>
    </section>

    <footer class="page-foot">
      <span>智膳云供 · 企业版</span>
      <span>供货商自助建网 · 门店直连 · 指挥台可选</span>
    </footer>
  </div>
</template>

<style scoped>
.supply-login-page {
  min-height: 100vh;
  color: #17372c;
  background:
    radial-gradient(circle at 6% 4%, rgba(79, 201, 143, 0.16), transparent 30%),
    radial-gradient(circle at 94% 8%, rgba(255, 214, 145, 0.2), transparent 28%),
    #eef6f0;
}

.login-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  max-width: 1240px;
  margin: 0 auto;
  padding: 22px 28px 10px;
}

.brand-home {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 0;
  border: 0;
  color: #173b2d;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  border-radius: 13px;
  color: #063226;
  background: linear-gradient(145deg, #d7ffe9, #8fe7b9);
  box-shadow: 0 10px 24px rgba(19, 102, 72, 0.18);
  font-size: 20px;
  font-weight: 900;
}

.brand-copy {
  display: grid;
  gap: 2px;
}

.brand-copy strong {
  color: #173b2d;
  font-size: 18px;
  letter-spacing: 0.02em;
}

.brand-copy small {
  color: #8a9f92;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.session-pill,
.family-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 34px;
  padding: 0 11px;
  border-radius: 9px;
  font-size: 10px;
  font-weight: 650;
}

.session-pill {
  color: #2f7259;
  background: #e4f4ea;
}

.family-link {
  border: 1px solid #d3e6d9;
  color: #4f6d5d;
  background: #fff;
  cursor: pointer;
}

.family-link:hover {
  border-color: #9fceb5;
  color: #166a4e;
}

.login-main {
  display: grid;
  grid-template-columns: minmax(0, 1.04fr) minmax(390px, 0.96fr);
  gap: 24px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 16px 28px 0;
}

.story-panel {
  position: relative;
  overflow: hidden;
  padding: 42px 40px 34px;
  border-radius: 26px;
  color: #e9fff5;
  background:
    radial-gradient(circle at 94% 6%, rgba(255, 214, 145, 0.28), transparent 30%),
    radial-gradient(circle at 0% 100%, rgba(88, 224, 164, 0.2), transparent 42%),
    linear-gradient(150deg, #0a4033 0%, #0d5844 52%, #0b4a3a 100%);
  box-shadow: 0 24px 60px rgba(13, 66, 48, 0.18);
}

.story-panel::after {
  position: absolute;
  right: -92px;
  bottom: -130px;
  width: 330px;
  height: 330px;
  border: 1px solid rgba(167, 241, 206, 0.2);
  border-radius: 50%;
  content: '';
}

.story-kicker {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #a9f2ce;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.story-panel h1 {
  position: relative;
  z-index: 1;
  margin: 20px 0 14px;
  color: #fff;
  font-size: clamp(32px, 3.5vw, 46px);
  font-weight: 850;
  line-height: 1.16;
  letter-spacing: -1.4px;
}

.story-panel h1 em {
  color: #ffe0a6;
  font-style: normal;
}

.story-desc {
  position: relative;
  z-index: 1;
  max-width: 560px;
  margin: 0;
  color: rgba(221, 250, 236, 0.78);
  font-size: 12.5px;
  line-height: 1.85;
}

.flow-list {
  position: relative;
  z-index: 1;
  display: grid;
  gap: 9px;
  margin-top: 24px;
}

.flow-item {
  display: grid;
  grid-template-columns: 36px minmax(0, 1fr);
  gap: 11px;
  padding: 12px 13px;
  border: 1px solid rgba(174, 242, 208, 0.16);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.055);
  backdrop-filter: blur(5px);
}

.flow-no {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid rgba(196, 255, 224, 0.18);
  border-radius: 10px;
  color: #baf7d6;
  background: rgba(126, 238, 177, 0.09);
  font-size: 10px;
  font-weight: 800;
}

.flow-item strong {
  color: #f3fff9;
  font-size: 12px;
  font-weight: 750;
}

.flow-item p {
  margin: 3px 0 0;
  color: rgba(216, 247, 232, 0.65);
  font-size: 10px;
  line-height: 1.65;
}

.story-security {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid rgba(173, 239, 205, 0.14);
  color: rgba(198, 241, 218, 0.6);
  font-size: 9.5px;
  line-height: 1.65;
}

.story-security .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.login-panel {
  align-self: start;
  padding: 28px 27px 20px;
  border: 1px solid rgba(199, 227, 211, 0.9);
  border-radius: 26px;
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 232, 190, 0.32), transparent 30%),
    rgba(255, 255, 255, 0.92);
  box-shadow: 0 22px 56px rgba(37, 91, 64, 0.1);
  backdrop-filter: blur(10px);
}

.panel-kicker {
  color: #6c9b82;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.panel-head h2 {
  margin: 7px 0 5px;
  color: #153d2d;
  font-size: 25px;
  font-weight: 850;
  letter-spacing: -0.5px;
}

.panel-head p {
  margin: 0;
  color: #7d9286;
  font-size: 10.5px;
  line-height: 1.7;
}

.mode-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px;
  margin: 20px 0 17px;
  padding: 4px;
  border-radius: 11px;
  background: #edf5ef;
}

.mode-tabs button {
  min-height: 38px;
  border: 0;
  border-radius: 8px;
  color: #728779;
  background: transparent;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
}

.mode-tabs button.active {
  color: #0f674c;
  background: #fff;
  box-shadow: 0 3px 10px rgba(24, 91, 63, 0.1);
}

.login-error {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 0 0 12px;
  padding: 8px 10px;
  border: 1px solid #f0d0c3;
  border-radius: 9px;
  color: #ae4e36;
  background: #fff6f1;
  font-size: 10.5px;
  line-height: 1.55;
}

.login-form :deep(.el-form-item) {
  margin-bottom: 14px;
}

.login-form :deep(.el-form-item__label) {
  padding-bottom: 4px;
  color: #4e6859;
  font-size: 11px;
  font-weight: 650;
}

.login-form :deep(.el-input__wrapper) {
  border-radius: 9px;
  background: #fbfdfb;
  box-shadow: 0 0 0 1px #dcebe1 inset;
}

.login-form :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px #50b98b inset;
}

.field-hint {
  margin: 5px 0 0;
  color: #93a59a;
  font-size: 9px;
  line-height: 1.6;
}

.submit-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  min-height: 45px;
  margin-top: 4px;
  border: 0;
  border-radius: 10px;
  color: #063628;
  background: linear-gradient(135deg, #bdf4d5, #77dfa8);
  box-shadow: 0 10px 22px rgba(52, 167, 111, 0.18);
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}

.submit-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 13px 27px rgba(52, 167, 111, 0.24);
}

.submit-btn:disabled {
  cursor: wait;
  opacity: 0.72;
}

.form-note {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 12px 0 0;
  color: #8a9e92;
  font-size: 9px;
  line-height: 1.6;
}

.form-note .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: #5eb88d;
}

.register-role {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  margin-bottom: 15px;
}

.register-role button {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr);
  align-items: center;
  gap: 4px 6px;
  padding: 9px 10px;
  border: 1px solid #dcebe1;
  border-radius: 10px;
  color: #456b57;
  background: #f8fcf9;
  text-align: left;
  font-size: 11px;
  font-weight: 750;
  cursor: pointer;
}

.register-role button small {
  grid-column: 2;
  color: #91a49a;
  font-size: 8px;
  font-weight: 500;
  line-height: 1.35;
}

.register-role button.active {
  border-color: #73caa2;
  color: #0e684c;
  background: #e9f9f0;
  box-shadow: inset 0 0 0 1px rgba(82, 188, 137, 0.12);
}

.register-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 10px;
}

.panel-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 15px;
  padding-top: 11px;
  border-top: 1px solid #edf3ee;
  color: #9aaca1;
  font-size: 8px;
}

.panel-foot span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.demo-dock {
  max-width: 1180px;
  margin: 20px auto 0;
  padding: 22px 24px 20px;
  border: 1px solid rgba(196, 226, 208, 0.9);
  border-radius: 22px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 16px 38px rgba(40, 88, 63, 0.07);
  backdrop-filter: blur(8px);
}

.demo-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}

.demo-kicker {
  color: #72a088;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.13em;
}

.demo-head h2 {
  margin: 5px 0 4px;
  color: #1b4935;
  font-size: 17px;
  font-weight: 800;
}

.demo-head p {
  margin: 0;
  color: #8c9f93;
  font-size: 9.5px;
  line-height: 1.6;
}

.demo-gate {
  display: inline-flex;
  align-items: flex-start;
  gap: 4px;
  max-width: 300px;
  padding: 6px 8px;
  border-radius: 8px;
  color: #347658;
  background: #edf8f1;
  font-size: 8.5px;
  line-height: 1.5;
}

.demo-gate.locked {
  color: #8a7650;
  background: #fff7e8;
}

.demo-gate .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.demo-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin-top: 15px;
}

.demo-card {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr);
  grid-template-rows: auto auto;
  gap: 2px 9px;
  padding: 12px;
  border: 1px solid #dfede4;
  border-radius: 13px;
  color: #365d49;
  background: #fbfdfb;
  text-align: left;
  cursor: pointer;
  transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.demo-card:hover:not(:disabled) {
  transform: translateY(-2px);
  border-color: #9fd6b8;
  box-shadow: 0 9px 22px rgba(48, 123, 83, 0.1);
}

.demo-card:disabled {
  cursor: wait;
  opacity: 0.74;
}

.demo-icon {
  display: grid;
  grid-row: span 2;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: #1a8b5b;
  background: #e4f8ec;
  font-size: 16px;
}

.tone-teal .demo-icon {
  color: #167c75;
  background: #e2f7f4;
}

.tone-amber .demo-icon {
  color: #a97724;
  background: #fff3d9;
}

.demo-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.demo-copy strong {
  color: #234d38;
  font-size: 11.5px;
  font-weight: 800;
}

.demo-copy small {
  overflow: hidden;
  color: #7c9a89;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.demo-copy span {
  grid-column: 1 / -1;
  margin-top: 4px;
  color: #8fa196;
  font-size: 8.5px;
  line-height: 1.5;
}

.demo-go {
  display: inline-flex;
  grid-column: 2;
  align-items: center;
  gap: 2px;
  margin-top: 4px;
  color: #23845b;
  font-size: 8.5px;
  font-weight: 750;
}

.demo-loading {
  color: #5f957a;
}

.demo-error,
.demo-help {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 11px 0 0;
  padding: 7px 9px;
  border-radius: 8px;
  font-size: 9px;
  line-height: 1.55;
}

.demo-error {
  color: #a24d36;
  background: #fff5ef;
}

.demo-help {
  color: #8b7a59;
  background: #fffbf2;
}

.demo-error .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.page-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 16px 28px 24px;
  color: #9aada1;
  font-size: 8.5px;
}

@media (max-width: 1023px) {
  .login-main {
    grid-template-columns: minmax(0, 1fr);
  }

  .story-panel {
    padding: 34px 30px 28px;
  }

  .story-panel h1 {
    font-size: 38px;
  }

  .login-panel {
    width: 100%;
  }
}

@media (max-width: 760px) {
  .login-topbar {
    padding: 16px 16px 8px;
  }

  .session-pill {
    display: none;
  }

  .login-main {
    padding: 10px 16px 0;
    gap: 14px;
  }

  .story-panel {
    padding: 27px 21px 22px;
    border-radius: 20px;
  }

  .story-panel h1 {
    margin: 16px 0 11px;
    font-size: 31px;
    letter-spacing: -0.9px;
  }

  .story-desc {
    font-size: 11.5px;
  }

  .flow-list {
    margin-top: 17px;
  }

  .flow-item {
    padding: 10px 11px;
  }

  .login-panel {
    padding: 22px 18px 16px;
    border-radius: 20px;
  }

  .panel-head h2 {
    font-size: 22px;
  }

  .demo-dock {
    margin: 14px 16px 0;
    padding: 18px 16px 16px;
    border-radius: 18px;
  }

  .demo-head {
    flex-direction: column;
    gap: 9px;
  }

  .demo-gate {
    max-width: none;
  }

  .demo-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .page-foot {
    flex-direction: column;
    align-items: flex-start;
    padding: 14px 18px 22px;
  }
}

@media (max-width: 480px) {
  .brand-copy strong {
    font-size: 16px;
  }

  .story-panel h1 {
    font-size: 28px;
  }

  .register-role {
    grid-template-columns: minmax(0, 1fr);
  }

  .register-row {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
