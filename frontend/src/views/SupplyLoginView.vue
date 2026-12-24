<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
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
  invite_code: '',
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
  const inviteCode = registerForm.invite_code.trim().toUpperCase()
  if (
    registerPortal.value === 'store' &&
    inviteCode &&
    !/^(ST|SUP)-[A-Z0-9]+$/.test(inviteCode)
  ) {
    return '邀请码需以 ST- 或 SUP- 开头，请核对后重试'
  }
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
      invite_code:
        registerPortal.value === 'store' ? registerForm.invite_code.trim().toUpperCase() : undefined,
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
  demoError.value = ''
  demoLoading.value = role
  ElMessage({
    message: '仅演示模式，不修改正式账号数据',
    type: 'info',
    duration: 2200,
    grouping: true,
  })
  try {
    // 企业登录页使用独立演示会话，不再要求先登录 C 端 demo 账号。
    const result = await supplyApi.demoLogin(role)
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
          前往家庭端（独立账号）
        </button>
      </div>
    </header>

    <section class="demo-quick" aria-label="演示体验入口">
      <div class="demo-quick-copy">
        <span class="demo-quick-kicker">DEMO EXPERIENCE</span>
        <strong>演示体验入口</strong>
        <small>
          <el-icon><CircleCheck /></el-icon>
          {{ demoReady && !demoEnabled ? '当前部署已关闭演示模式，请使用企业账号登录' : '仅演示模式，不修改正式账号数据' }}
        </small>
      </div>
      <div class="demo-quick-actions">
        <button
          v-for="item in demoItems"
          :key="item.role"
          type="button"
          class="demo-quick-btn"
          :class="[`tone-${item.tone}`, { loading: demoLoading === item.role }]"
          :disabled="Boolean(demoLoading)"
          @click="enterDemo(item.role)"
        >
          <span class="demo-quick-icon"><el-icon><component :is="item.icon" /></el-icon></span>
          <span class="demo-quick-title">{{ item.title }}</span>
          <span class="demo-quick-go">
            <template v-if="demoLoading === item.role">进入中…</template>
            <template v-else>进入 <el-icon><ArrowRight /></el-icon></template>
          </span>
        </button>
      </div>
      <p v-if="demoError" class="demo-quick-error">
        <el-icon><Warning /></el-icon>
        {{ demoError }}
      </p>
    </section>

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
              placeholder="已有企业角色账号可留空"
              @keyup.enter="submitLogin"
            >
              <template #prefix><el-icon><Connection /></el-icon></template>
            </el-input>
            <p class="field-hint">
              已有企业角色账号可留空；未绑定企业账号填 <strong>ST</strong> 绑定门店，或填
              <strong>SUP</strong> 申请绑定供货网络；注册供货商默认自建网络无需填 SUP。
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
          <div class="register-role-head">
            <span>选择企业身份 <em>必选</em></span>
            <small>门店与供货商使用不同工作台，注册后不可在页面自行切换角色。</small>
          </div>
          <div class="register-role" role="radiogroup" aria-label="选择企业身份">
            <button
              type="button"
              role="radio"
              :aria-checked="registerPortal === 'store'"
              :class="{ active: registerPortal === 'store' }"
              @click="switchRegisterPortal('store')"
            >
              <span class="role-radio"><span /></span>
              <el-icon><Shop /></el-icon>
              注册门店
              <small>ST 直接绑定 / SUP 提交申请</small>
            </button>
            <button
              type="button"
              role="radio"
              :aria-checked="registerPortal === 'supplier'"
              :class="{ active: registerPortal === 'supplier' }"
              @click="switchRegisterPortal('supplier')"
            >
              <span class="role-radio"><span /></span>
              <el-icon><Van /></el-icon>
              注册供货商
              <small>注册即创建自己的供货网络</small>
            </button>
          </div>
          <p class="register-admin-note">
            <el-icon><Lock /></el-icon>
            指挥台不开放自助注册，管理员 / 演示账号请从“账号登录”进入。
          </p>

          <el-form-item :label="registerPortal === 'store' ? '企业名称（门店）' : '企业名称（供货网络）'" required>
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
            <el-form-item label="联系人" required>
              <el-input v-model="registerForm.contact_name" size="large" maxlength="40" placeholder="负责人姓名" />
            </el-form-item>
            <el-form-item label="手机号" required>
              <el-input v-model="registerForm.phone" size="large" maxlength="30" placeholder="手机或座机" />
            </el-form-item>
          </div>
          <el-form-item label="地址（可选）">
            <el-input v-model="registerForm.address" size="large" maxlength="200" placeholder="乡镇 / 街道 / 门牌" />
          </el-form-item>
          <el-form-item v-if="registerPortal === 'store'" label="ST / SUP 邀请码（选填）">
            <el-input
              v-model="registerForm.invite_code"
              size="large"
              maxlength="32"
              autocomplete="off"
              placeholder="ST-XXXX 直接绑定，SUP-XXXX 提交申请"
            >
              <template #prefix><el-icon><Connection /></el-icon></template>
            </el-input>
            <p class="field-hint">
              填 <strong>ST</strong> 注册后直接绑定供货商；填 <strong>SUP</strong>
              提交绑定申请，由供货商审批；留空则先创建独立门店，之后再申请。
            </p>
          </el-form-item>
          <el-form-item label="企业账号" required>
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
            <el-form-item label="密码" required>
              <el-input
                v-model="registerForm.password"
                size="large"
                type="password"
                show-password
                placeholder="至少 8 位，含字母和数字"
              />
            </el-form-item>
            <el-form-item label="确认密码" required>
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
              ? '门店注册后凭 ST 直接绑定供货商，或填写 SUP 提交申请；也可先创建独立门店，之后再申请。'
              : '注册即创建自己的供货网络，自动生成 ST 邀请码，可立即管理门店、接单和发货。' }}
          </p>
        </el-form>

        <div class="panel-foot">
          <span><el-icon><Lock /></el-icon> 角色 / 门店 / 供货网络三重隔离</span>
          <span>操作留痕 · 可审计</span>
        </div>
      </section>
    </main>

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

.demo-quick {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 18px;
  max-width: 1180px;
  margin: 4px auto 0;
  padding: 10px 12px 10px 16px;
  border: 1px solid rgba(174, 218, 193, 0.9);
  border-radius: 16px;
  background:
    linear-gradient(100deg, rgba(255, 255, 255, 0.96), rgba(240, 252, 245, 0.94)),
    #fff;
  box-shadow: 0 12px 30px rgba(35, 92, 63, 0.08);
}

.demo-quick-copy {
  display: grid;
  flex: 0 0 228px;
  gap: 2px;
}

.demo-quick-kicker {
  color: #6d9c83;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.16em;
}

.demo-quick-copy strong {
  color: #143f2d;
  font-size: 14px;
  font-weight: 850;
}

.demo-quick-copy small {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #9d4d17;
  font-size: 10.5px;
  font-weight: 750;
  line-height: 1.4;
}

.demo-quick-actions {
  display: grid;
  flex: 1;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
}

.demo-quick-btn {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 45px;
  padding: 7px 9px;
  border: 1px solid #d7eadf;
  border-radius: 10px;
  color: #285c43;
  background: #fbfefc;
  font-size: 11px;
  font-weight: 750;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, transform 0.15s ease, box-shadow 0.15s ease;
}

.demo-quick-btn:hover:not(:disabled) {
  border-color: #81cba7;
  transform: translateY(-1px);
  box-shadow: 0 7px 16px rgba(37, 124, 83, 0.12);
}

.demo-quick-btn:disabled {
  cursor: wait;
  opacity: 0.65;
}

.demo-quick-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 29px;
  height: 29px;
  border-radius: 8px;
  color: #0d6045;
  background: #e0f6e9;
  font-size: 15px;
}

.demo-quick-btn.tone-teal .demo-quick-icon {
  color: #0b5b60;
  background: #e0f4f2;
}

.demo-quick-btn.tone-amber .demo-quick-icon {
  color: #8a5615;
  background: #fff0d7;
}

.demo-quick-title {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
}

.demo-quick-go {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 1px;
  color: #318563;
  font-size: 9px;
  font-weight: 700;
}

.demo-quick-error {
  display: flex;
  flex-basis: 100%;
  align-items: flex-start;
  gap: 5px;
  margin: 0;
  padding: 6px 9px;
  border-radius: 8px;
  color: #98422c;
  background: #fff3ed;
  font-size: 10px;
  line-height: 1.5;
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
  grid-template-columns: 44px minmax(0, 1fr);
  gap: 12px;
  padding: 13px 14px;
  border: 1px solid rgba(174, 242, 208, 0.24);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.075);
  backdrop-filter: blur(5px);
}

.flow-no {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1px solid rgba(196, 255, 224, 0.32);
  border-radius: 11px;
  color: #d8ffeb;
  background: rgba(126, 238, 177, 0.16);
  font-size: 13px;
  font-weight: 850;
  letter-spacing: 0.02em;
}

.flow-item strong {
  color: #ffffff;
  font-size: 14px;
  font-weight: 800;
  line-height: 1.35;
}

.flow-item p {
  margin: 4px 0 0;
  color: rgba(224, 251, 237, 0.8);
  font-size: 11.5px;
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
  border-top: 1px solid rgba(173, 239, 205, 0.26);
  color: rgba(222, 250, 235, 0.82);
  font-size: 11px;
  line-height: 1.7;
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
  color: #7d9487;
  font-size: 10px;
  line-height: 1.65;
}

.field-hint strong {
  color: #2e7658;
  font-weight: 800;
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

.register-role-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 3px 10px;
  margin-bottom: 7px;
}

.register-role-head > span {
  color: #345d49;
  font-size: 11px;
  font-weight: 800;
}

.register-role-head em {
  margin-left: 4px;
  color: #c06a31;
  font-size: 8.5px;
  font-style: normal;
  font-weight: 700;
}

.register-role-head small {
  color: #718b7c;
  font-size: 9.5px;
  line-height: 1.45;
}

.register-role {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  margin-bottom: 8px;
}

.register-role button {
  display: grid;
  grid-template-columns: 13px 19px minmax(0, 1fr);
  align-items: center;
  gap: 4px 5px;
  padding: 10px 9px;
  border: 1px solid #dcebe1;
  border-radius: 10px;
  color: #456b57;
  background: #f8fcf9;
  text-align: left;
  font-size: 11px;
  font-weight: 750;
  cursor: pointer;
}

.role-radio {
  display: grid;
  place-items: center;
  width: 12px;
  height: 12px;
  border: 1px solid #b8d2c2;
  border-radius: 50%;
  background: #fff;
}

.role-radio span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: transparent;
}

.register-role button small {
  grid-column: 2 / 4;
  color: #728b7c;
  font-size: 9.5px;
  font-weight: 500;
  line-height: 1.35;
}

.register-role button.active {
  border-color: #73caa2;
  color: #0e684c;
  background: #e9f9f0;
  box-shadow: inset 0 0 0 1px rgba(82, 188, 137, 0.12);
}

.register-role button.active .role-radio {
  border-color: #3aa878;
}

.register-role button.active .role-radio span {
  background: #2f9d6e;
}

.register-admin-note {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 0 0 13px;
  padding: 7px 9px;
  border: 1px dashed #dfd5c7;
  border-radius: 8px;
  color: #745d44;
  background: #fffcf6;
  font-size: 9.5px;
  line-height: 1.5;
}

.register-admin-note .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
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
  border-top: 1px solid #e5efe8;
  color: #657d6f;
  font-size: 10px;
  font-weight: 600;
}

.panel-foot span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.page-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  max-width: 1180px;
  margin: 0 auto;
  padding: 16px 28px 24px;
  color: #6d8577;
  font-size: 10.5px;
  font-weight: 600;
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

  .demo-quick {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    margin: 8px 16px 0;
    padding: 10px 12px;
  }

  .demo-quick-copy {
    flex: 0 0 auto;
  }

  .demo-quick-actions {
    gap: 5px;
  }

  .demo-quick-btn {
    flex-direction: column;
    justify-content: center;
    gap: 3px;
    min-height: 54px;
    padding: 6px 3px;
    font-size: 10px;
    text-align: center;
  }

  .demo-quick-icon {
    width: 25px;
    height: 25px;
    font-size: 13px;
  }

  .demo-quick-go {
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
