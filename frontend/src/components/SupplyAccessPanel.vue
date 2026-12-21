<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyLoginResult, SupplyRole } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { persistSupplySession } from '@/utils/supplySession'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    currentRole?: SupplyRole | null
  }>(),
  { currentRole: null },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

interface DemoRoleOption {
  role: SupplyRole
  title: string
  scope: string
  description: string
  icon: string
  tone: 'mint' | 'teal' | 'deep'
}

const DEMO_ROLES: DemoRoleOption[] = [
  {
    role: 'store',
    title: '门店端演示',
    scope: '社区店 · 本店数据',
    description: '只看本店要货 · 配货签收 · 本店溯源',
    icon: 'Shop',
    tone: 'mint',
  },
  {
    role: 'supplier',
    title: '供货商端演示',
    scope: '华北优鲜供应链 · 绑定网络',
    description: '绑定网络 · 待接单 · 备货发货 · 物流批次 · 溯源',
    icon: 'Van',
    tone: 'teal',
  },
  {
    role: 'admin',
    title: '指挥台演示',
    scope: '管理员 · 全局数据',
    description: '全局 KPI · 双邀请码 · 网络绑定 · 审计日志',
    icon: 'DataAnalysis',
    tone: 'deep',
  },
]

const FORM_PORTALS: { key: SupplyRole; label: string }[] = [
  { key: 'store', label: '门店端' },
  { key: 'supplier', label: '供货商端' },
  { key: 'admin', label: '指挥台' },
]

const LAST_ROLE_KEY = 'fsai_supply_demo_role'

const auth = useAuthStore()
const demoEnabled = ref<boolean | null>(null)
const demoLoading = ref<SupplyRole | ''>('')
const demoError = ref('')
const showForm = ref(false)
const formLoading = ref(false)
const formError = ref('')
const lastRole = ref<SupplyRole>('admin')
const hasRememberedRole = ref(false)

const form = reactive({
  portal: 'store' as SupplyRole,
  username: '',
  password: '',
  inviteCode: '',
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

/**
 * 一键演示只属于演示账号 / 管理员。
 * 普通个人账号即使看到入口，也只能走企业账号密码或邀请码登录；
 * 后端 demo-session 接口会再次强制校验，前端隐藏不是唯一防线。
 */
const demoAccessAllowed = computed(
  () =>
    auth.isAuthenticated &&
    Boolean(auth.user?.is_demo || auth.user?.role === 'admin'),
)

const showDemoRoles = computed(
  () => demoEnabled.value === true && demoAccessAllowed.value,
)

const noticeBlocked = computed(
  () => demoEnabled.value !== null && !showDemoRoles.value,
)

const accessNotice = computed(() => {
  if (demoEnabled.value === null) return '正在校验企业版入口配置…'
  if (!auth.isAuthenticated) {
    return '当前未登录演示账号；企业版使用独立企业账号登录，普通个人账号不会自动获得企业权限。如需快速演示请先登录 demo 演示账号'
  }
  if (!demoAccessAllowed.value) {
    return '当前为个人普通账号，企业版使用独立企业账号；请返回企业登录页使用企业账号或邀请码，如需快速演示请切换 demo 账号'
  }
  if (!demoEnabled.value) {
    return '当前部署已关闭演示模式，请使用企业账号或有效邀请码登录'
  }
  return '演示模式，正式版按账号与邀请码隔离'
})

const inviteVisible = computed(() => form.portal !== 'admin')

const invitePlaceholder = computed(() =>
  form.portal === 'store' ? 'ST 直接绑定 / SUP 提交申请（选填）' : 'SUP 邀请码（选填）',
)

const formHint = computed(() => {
  if (form.portal === 'store') {
    return 'ST 码立即绑定供货商；SUP 码提交申请待供货商同意。登录后也可在门店端搜索供货商。'
  }
  if (form.portal === 'supplier') {
    return '注册供货商账号后自动成为自己网络的 Owner；已有网络账号可直接登录。'
  }
  return '指挥台为可选总部 / 连锁 / 演示模式，仅限管理员账号登录。'
})

function roleBadge(role: SupplyRole): string {
  if (props.currentRole === role) return '当前身份'
  if (lastRole.value !== role) return ''
  return hasRememberedRole.value ? '上次使用' : '推荐开场'
}

function rememberRole(role: SupplyRole) {
  lastRole.value = role
  hasRememberedRole.value = true
  try {
    window.localStorage.setItem(LAST_ROLE_KEY, role)
  } catch {
    /* 隐私模式下忽略 */
  }
}

function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message
  return '会话创建失败，请稍后重试'
}

function finishLogin(result: SupplyLoginResult, role: SupplyRole) {
  rememberRole(role)
  // 仅写入企业会话；C 端家庭的 fsai_token / fsai_user 保持不变。
  persistSupplySession(result)
  visible.value = false
  // 整页重载：确保上一角色的菜单、路由和数据不会残留在当前页面。
  window.location.assign('/supply?view=overview')
}

async function enterDemo(role: SupplyRole) {
  if (demoLoading.value) return
  if (!demoAccessAllowed.value) {
    demoError.value = '当前账号没有一键演示权限，请使用企业账号或邀请码登录'
    showForm.value = true
    return
  }
  demoError.value = ''
  // 这是独立企业演示会话：不写 C 端 fsai_token / fsai_user。
  ElMessage({
    message: '当前为演示角色，不修改你的普通账号数据',
    type: 'info',
    duration: 2600,
    grouping: true,
    customClass: 'supply-demo-permission-message',
  })
  demoLoading.value = role
  try {
    const result = await supplyApi.demoSession(role)
    // 给权限提示留出可读时间；仍是一次点击进入，不增加确认步骤。
    await new Promise((resolve) => window.setTimeout(resolve, 620))
    if (!visible.value) {
      demoLoading.value = ''
      return
    }
    finishLogin(result, role)
  } catch (error) {
    demoError.value = errorMessage(error)
    demoLoading.value = ''
  }
}

async function submitForm() {
  if (formLoading.value) return
  if (!form.username.trim() || !form.password) {
    formError.value = '请输入企业账号和密码'
    return
  }
  formError.value = ''
  formLoading.value = true
  try {
    const result = await supplyApi.login({
      portal: form.portal,
      username: form.username.trim(),
      password: form.password,
      invite_code: inviteVisible.value ? form.inviteCode.trim() || undefined : undefined,
    })
    finishLogin(result, form.portal)
  } catch (error) {
    formError.value = errorMessage(error)
  } finally {
    formLoading.value = false
  }
}

async function loadAuthConfig() {
  try {
    const config = await supplyApi.authConfig()
    demoEnabled.value = Boolean(config.demo_mode)
    if (!demoEnabled.value || !demoAccessAllowed.value) showForm.value = true
  } catch {
    // 配置读取失败时仍允许发起演示会话，最终权限由后端校验。
    demoEnabled.value = true
    if (!demoAccessAllowed.value) showForm.value = true
  }
}

function openForm() {
  showForm.value = true
  form.portal = props.currentRole || lastRole.value
  formError.value = ''
}

watch(
  () => props.modelValue,
  (opened) => {
    if (!opened) return
    demoError.value = ''
    formError.value = ''
    demoLoading.value = ''
    // 普通账号直接展开登录/邀请码表单，绝不闪现三个演示角色。
    showForm.value = demoEnabled.value === false || !demoAccessAllowed.value
    form.portal = demoAccessAllowed.value ? props.currentRole || lastRole.value : 'store'
  },
)

watch(demoAccessAllowed, (allowed) => {
  if (!allowed) showForm.value = true
})

onMounted(() => {
  void loadAuthConfig()
  try {
    const saved = window.localStorage.getItem(LAST_ROLE_KEY)
    if (saved === 'store' || saved === 'supplier' || saved === 'admin') {
      lastRole.value = saved
      hasRememberedRole.value = true
    }
  } catch {
    /* ignore */
  }
})
</script>

<template>
  <el-dialog
    v-model="visible"
    width="520px"
    class="supply-access-dialog"
    :show-close="false"
    :close-on-click-modal="true"
    :lock-scroll="true"
    :modal="true"
    modal-class="supply-access-overlay"
    append-to-body
    align-center
  >
    <div class="access-shell">
      <button type="button" class="access-close" aria-label="关闭企业版入口" @click="visible = false">
        <el-icon><Close /></el-icon>
      </button>

      <header class="access-head">
        <div class="access-brand">
          <span class="access-logo">膳</span>
          <div>
            <span class="access-kicker">
              {{
                demoAccessAllowed
                  ? 'ENTERPRISE ACCESS · 企业版独立入口'
                  : 'ENTERPRISE ACCESS · 企业账号入口'
              }}
            </span>
            <strong>智膳云供</strong>
          </div>
        </div>
        <p class="access-notice" :class="{ 'is-blocked': noticeBlocked }">
          <el-icon><Warning /></el-icon>
          {{ accessNotice }}
        </p>
        <p v-if="showDemoRoles" class="access-isolation">
          <el-icon><Lock /></el-icon>
          点击任一演示角色：当前为演示角色，不修改你的普通账号数据
        </p>
      </header>

      <div v-if="demoEnabled === null" class="access-loading">
        <span class="loading-dot" />
        正在校验企业版入口配置…
      </div>

      <template v-else>
        <section v-if="showDemoRoles" class="access-roles" aria-label="演示角色">
          <button
            v-for="option in DEMO_ROLES"
            :key="option.role"
            type="button"
            class="access-role"
            :class="[`tone-${option.tone}`, { current: currentRole === option.role }]"
            :disabled="Boolean(demoLoading)"
            @click="enterDemo(option.role)"
          >
            <span class="role-icon"><el-icon><component :is="option.icon" /></el-icon></span>
            <span class="role-copy">
              <span class="role-title">
                {{ option.title }}
                <em v-if="roleBadge(option.role)">{{ roleBadge(option.role) }}</em>
              </span>
              <small>{{ option.scope }}</small>
              <span class="role-desc">{{ option.description }}</span>
            </span>
            <span class="role-go">
              <span v-if="demoLoading === option.role" class="role-loading">进入中</span>
              <el-icon v-else><ArrowRight /></el-icon>
            </span>
          </button>
        </section>

        <p v-if="demoError" class="access-error">{{ demoError }}</p>

        <section class="access-form-zone">
          <button
            v-if="showDemoRoles && !showForm"
            type="button"
            class="formal-link"
            aria-expanded="false"
            @click="openForm"
          >
            使用企业账号登录
            <el-icon><ArrowDown /></el-icon>
          </button>

          <form v-if="showForm || !demoAccessAllowed" class="formal-form" @submit.prevent="submitForm">
            <div class="formal-head">
              <div>
                <span class="formal-kicker">
                  {{ demoAccessAllowed ? 'FORMAL SIGN-IN' : 'ENTERPRISE ACCOUNT SIGN-IN' }}
                </span>
                <strong>企业账号登录</strong>
                <small v-if="!demoAccessAllowed">未绑定企业角色的账号可在下方输入有效 ST / SUP 邀请码完成绑定</small>
              </div>
              <button
                v-if="showDemoRoles"
                type="button"
                class="formal-collapse"
                @click="showForm = false"
              >
                收起
                <el-icon><ArrowUp /></el-icon>
              </button>
            </div>

            <p v-if="!demoAccessAllowed" class="formal-gate-note">
              <el-icon><Lock /></el-icon>
              企业版权限不会从个人普通账号自动继承；请使用企业账号登录，或用有效 ST / SUP 邀请码绑定。
            </p>

            <div class="portal-tabs" role="tablist" aria-label="企业登录入口">
              <button
                v-for="item in FORM_PORTALS"
                :key="item.key"
                type="button"
                class="portal-tab"
                :class="{ active: form.portal === item.key }"
                role="tab"
                :aria-selected="form.portal === item.key"
                @click="form.portal = item.key"
              >
                {{ item.label }}
              </button>
            </div>

            <label class="form-field">
              <span>企业账号</span>
              <el-input
                v-model="form.username"
                size="large"
                placeholder="请输入企业账号"
                autocomplete="username"
              />
            </label>

            <label class="form-field">
              <span>登录密码</span>
              <el-input
                v-model="form.password"
                size="large"
                type="password"
                show-password
                placeholder="请输入登录密码"
                autocomplete="current-password"
              />
            </label>

            <label v-if="inviteVisible" class="form-field">
              <span>
                {{ demoAccessAllowed ? '邀请码' : '输入企业邀请码绑定' }}
                <em>已绑定可留空</em>
              </span>
              <el-input
                v-model="form.inviteCode"
                size="large"
                :placeholder="invitePlaceholder"
                autocomplete="off"
              />
            </label>

            <p class="form-hint">{{ formHint }}</p>
            <p v-if="formError" class="access-error">{{ formError }}</p>

            <button type="submit" class="formal-submit" :disabled="formLoading">
              {{ formLoading ? '正在校验账号与权限…' : '登录企业工作台' }}
            </button>
            <p class="formal-register">
              还没有企业账号？
              <a href="/supply/login?mode=register&portal=store">注册门店</a>
              <span>/</span>
              <a href="/supply/login?mode=register&portal=supplier">注册供货商</a>
              <em>门店 / 供货商注册后使用企业账号登录；绑定关系由 ST / SUP 邀请码或指挥台维护。</em>
            </p>
          </form>
        </section>
      </template>

      <footer class="access-foot">
        <span><el-icon><Lock /></el-icon> Token 角色隔离</span>
        <span>越权访问返回 403 并写审计</span>
      </footer>
    </div>
  </el-dialog>
</template>

<style scoped>
.access-shell {
  position: relative;
  padding: 20px 20px 14px;
  max-height: min(88vh, 760px);
  overflow-y: auto;
  color: #effff7;
  background:
    radial-gradient(circle at 100% 0%, rgba(113, 245, 186, 0.17), transparent 45%),
    radial-gradient(circle at 0% 100%, rgba(72, 201, 151, 0.12), transparent 42%),
    linear-gradient(165deg, #082b21 0%, #0e4231 55%, #0a3528 100%);
}

.access-shell::-webkit-scrollbar {
  width: 5px;
}

.access-shell::-webkit-scrollbar-thumb {
  border-radius: 99px;
  background: rgba(174, 243, 207, 0.28);
}

.access-close {
  position: absolute;
  top: 12px;
  right: 12px;
  z-index: 2;
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border: 1px solid rgba(190, 246, 216, 0.2);
  border-radius: 8px;
  color: #c9efdb;
  background: rgba(255, 255, 255, 0.06);
  cursor: pointer;
}

.access-close:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.13);
}

.access-head {
  padding-right: 28px;
}

.access-brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.access-logo {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  flex: 0 0 38px;
  border: 1px solid rgba(198, 255, 225, 0.32);
  border-radius: 12px;
  color: #083326;
  background: linear-gradient(145deg, #d6ffe9, #8ee8bd);
  box-shadow: 0 8px 22px rgba(1, 24, 16, 0.28);
  font-size: 19px;
  font-weight: 900;
}

.access-brand > div {
  display: grid;
  gap: 3px;
}

.access-kicker {
  color: rgba(196, 242, 219, 0.62);
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.access-brand strong {
  color: #fff;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.access-notice {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 10px 0 0;
  padding: 6px 9px;
  border: 1px solid rgba(243, 210, 135, 0.23);
  border-radius: 8px;
  color: #ffe6ae;
  background: rgba(242, 195, 91, 0.09);
  font-size: 9.5px;
  line-height: 1.5;
}

.access-notice .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.access-notice.is-blocked {
  border-color: rgba(255, 177, 133, 0.42);
  color: #ffd6bd;
  background: rgba(236, 119, 67, 0.14);
}

.access-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 34px 0 22px;
  color: rgba(212, 244, 228, 0.7);
  font-size: 10px;
}

.loading-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #86eab6;
  box-shadow: 0 0 0 5px rgba(134, 234, 182, 0.13);
  animation: access-pulse 1.1s ease-in-out infinite;
}

@keyframes access-pulse {
  50% {
    opacity: 0.4;
    transform: scale(0.82);
  }
}

.access-isolation {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 6px 0 0;
  padding: 5px 9px;
  border: 1px solid rgba(121, 237, 189, 0.15);
  border-radius: 8px;
  color: #a8e9cc;
  background: rgba(74, 222, 158, 0.055);
  font-size: 9px;
  line-height: 1.45;
}

.access-isolation .el-icon {
  flex: 0 0 auto;
}

.access-roles {
  display: grid;
  gap: 8px;
  margin-top: 13px;
}

.access-role {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 11px;
  border: 1px solid rgba(171, 239, 203, 0.17);
  border-radius: 13px;
  color: #effff7;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.085), rgba(161, 239, 196, 0.045));
  text-align: left;
  cursor: pointer;
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
}

.access-role:hover {
  transform: translateY(-1px);
  border-color: rgba(165, 244, 203, 0.4);
  background: linear-gradient(135deg, rgba(187, 248, 215, 0.15), rgba(86, 204, 145, 0.08));
}

.access-role.current {
  border-color: rgba(143, 240, 190, 0.5);
  box-shadow: inset 0 0 0 1px rgba(143, 240, 190, 0.16);
}

.access-role:disabled {
  cursor: wait;
  opacity: 0.72;
}

.role-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border: 1px solid rgba(194, 255, 223, 0.2);
  border-radius: 11px;
  color: #a7f4cb;
  background: rgba(92, 232, 158, 0.1);
  font-size: 18px;
}

.tone-teal .role-icon {
  color: #a9ece7;
  background: rgba(90, 220, 210, 0.1);
}

.tone-deep .role-icon {
  color: #ffe1a5;
  background: rgba(240, 192, 84, 0.1);
}

.role-copy {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.role-title {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  line-height: 1.3;
}

.role-title em {
  padding: 1px 5px;
  border: 1px solid rgba(255, 221, 147, 0.3);
  border-radius: 999px;
  color: #ffe2a3;
  background: rgba(246, 201, 104, 0.1);
  font-size: 7.5px;
  font-style: normal;
  font-weight: 700;
  white-space: nowrap;
}

.tone-mint .role-title em {
  border-color: rgba(165, 244, 203, 0.3);
  color: #b8f8d4;
  background: rgba(127, 236, 177, 0.1);
}

.role-copy small {
  overflow: hidden;
  color: #a7f1cb;
  font-size: 9.5px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-desc {
  overflow: hidden;
  color: rgba(220, 247, 233, 0.68);
  font-size: 9.5px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.role-go {
  display: grid;
  place-items: center;
  min-width: 26px;
  color: rgba(195, 245, 219, 0.7);
  font-size: 13px;
}

.role-loading {
  color: #b8f8d4;
  font-size: 8px;
  font-weight: 700;
  white-space: nowrap;
}

.access-error {
  margin: 8px 0 0;
  padding: 7px 9px;
  border: 1px solid rgba(255, 168, 168, 0.26);
  border-radius: 8px;
  color: #ffc9c9;
  background: rgba(255, 110, 110, 0.09);
  font-size: 9.5px;
  line-height: 1.5;
}

.access-form-zone {
  margin-top: 11px;
}

.formal-link {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  width: 100%;
  padding: 7px;
  border: 0;
  border-top: 1px dashed rgba(177, 239, 205, 0.18);
  color: rgba(206, 246, 226, 0.72);
  background: transparent;
  font-size: 9.5px;
  cursor: pointer;
}

.formal-link:hover {
  color: #c8ffdf;
}

.formal-form {
  display: grid;
  gap: 8px;
  padding: 11px;
  border: 1px solid rgba(177, 239, 205, 0.17);
  border-radius: 13px;
  background: rgba(3, 27, 19, 0.35);
}

.formal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.formal-head > div {
  display: grid;
  gap: 1px;
}

.formal-kicker {
  color: rgba(174, 236, 203, 0.55);
  font-size: 7.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
}

.formal-head strong {
  color: #f3fff8;
  font-size: 12px;
}

.formal-head small {
  max-width: 300px;
  color: rgba(205, 239, 221, 0.58);
  font-size: 8px;
  line-height: 1.5;
}

.formal-gate-note {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  margin: 0;
  padding: 5px 7px;
  border: 1px solid rgba(255, 178, 133, 0.18);
  border-radius: 7px;
  color: #ffd0b1;
  background: rgba(235, 114, 61, 0.1);
  font-size: 8px;
  line-height: 1.5;
}

.formal-gate-note .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
}

.formal-collapse {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 0;
  border: 0;
  color: rgba(198, 241, 218, 0.62);
  background: transparent;
  font-size: 8.5px;
  cursor: pointer;
}

.portal-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding: 3px;
  border: 1px solid rgba(177, 239, 205, 0.12);
  border-radius: 9px;
  background: rgba(0, 0, 0, 0.14);
}

.portal-tab {
  padding: 5px 4px;
  border: 0;
  border-radius: 6px;
  color: rgba(207, 241, 224, 0.68);
  background: transparent;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.portal-tab.active {
  color: #083326;
  background: #b8f4d2;
  box-shadow: 0 3px 10px rgba(3, 29, 20, 0.2);
}

.form-field {
  display: grid;
  gap: 4px;
}

.form-field > span {
  color: rgba(208, 243, 225, 0.7);
  font-size: 8.5px;
  font-weight: 650;
}

.form-field > span em {
  color: rgba(177, 226, 202, 0.45);
  font-style: normal;
}

.form-field :deep(.el-input__wrapper) {
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.94);
  box-shadow: 0 0 0 1px rgba(188, 237, 211, 0.22) inset;
}

.form-field :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px #71d9a5 inset;
}

.form-hint {
  margin: 0;
  color: rgba(190, 231, 211, 0.52);
  font-size: 8.5px;
  line-height: 1.55;
}

.formal-submit {
  width: 100%;
  margin-top: 2px;
  padding: 8px;
  border: 0;
  border-radius: 8px;
  color: #073428;
  background: linear-gradient(135deg, #c6ffe0, #82e7b2);
  font-size: 10px;
  font-weight: 800;
  cursor: pointer;
}

.formal-submit:disabled {
  cursor: wait;
  opacity: 0.7;
}

.formal-register {
  margin: 1px 0 0;
  color: rgba(192, 230, 211, 0.55);
  font-size: 8px;
  line-height: 1.6;
}

.formal-register a {
  color: #9ff0c6;
  font-weight: 700;
  text-decoration: none;
}

.formal-register em {
  display: block;
  margin-top: 1px;
  color: rgba(172, 215, 193, 0.4);
  font-style: normal;
}

.access-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(173, 235, 202, 0.12);
  color: rgba(184, 226, 206, 0.48);
  font-size: 8px;
}

.access-foot span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

@media (max-width: 560px) {
  .access-shell {
    padding: 16px 14px 12px;
  }

  .role-desc {
    white-space: normal;
  }

  .access-role {
    grid-template-columns: 34px minmax(0, 1fr) auto;
    gap: 8px;
    padding: 9px;
  }

  .role-icon {
    width: 34px;
    height: 34px;
    font-size: 16px;
  }

  .role-title {
    font-size: 12px;
  }

  .access-foot {
    flex-wrap: wrap;
  }
}
</style>

<style>
/* 这段必须是非 scoped：el-dialog 通过 teleport 挂到 body，遮罩与弹窗都在组件 DOM 之外。 */
.el-overlay.supply-access-overlay {
  background-color: rgba(2, 12, 24, 0.74) !important;
  backdrop-filter: blur(7px) saturate(0.9);
  -webkit-backdrop-filter: blur(7px) saturate(0.9);
}

/* 厨房页会把普通弹层下移到 HUD 下沿；企业版入口需要覆盖整页，避免顶部漏出未遮罩区域。 */
html.kitchen-viewport-lock .el-overlay.supply-access-overlay {
  top: 0 !important;
  height: 100% !important;
}

html.kitchen-viewport-lock .supply-access-overlay .el-overlay-dialog {
  top: 0 !important;
  height: 100% !important;
}

.supply-access-overlay .el-overlay-dialog {
  padding: 22px;
}

.supply-demo-permission-message {
  z-index: 3000 !important;
}

.supply-access-dialog.el-dialog {
  max-width: calc(100vw - 24px);
  padding: 0;
  overflow: hidden;
  border: 1px solid rgba(181, 244, 210, 0.22);
  border-radius: 22px;
  background: #082b21;
  box-shadow: 0 32px 90px rgba(3, 29, 20, 0.58);
}

@media (max-width: 640px) {
  .supply-access-overlay .el-overlay-dialog {
    padding: 10px;
  }

  .supply-access-dialog.el-dialog {
    width: calc(100vw - 20px) !important;
    max-width: calc(100vw - 20px);
  }
}

.supply-access-dialog .el-dialog__header {
  display: none;
}

.supply-access-dialog .el-dialog__body {
  padding: 0;
}
</style>
