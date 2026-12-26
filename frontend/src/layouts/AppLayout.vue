<script setup lang="ts">

import { computed, ref, watch } from 'vue'

import { useRoute, useRouter } from 'vue-router'

import { ElMessage, ElMessageBox } from 'element-plus'
import { systemApi } from '@/api'

import { useAuthStore } from '@/stores/auth'

import { useAppStore } from '@/stores/app'

import { useBreakpoint } from '@/composables/useBreakpoint'

import BrandMark from '@/components/BrandMark.vue'

import PantryReminder from '@/components/PantryReminder.vue'

import GlobalAiLauncher from '@/components/GlobalAiLauncher.vue'

import PersonalProfileDialog from '@/components/PersonalProfileDialog.vue'
import UserAvatar from '@/components/UserAvatar.vue'



const route = useRoute()

const router = useRouter()

const auth = useAuthStore()

// AI 食安智询官页面本身已有完整输入框，隐藏全局悬浮球避免遮挡；
// 健康画像保留右下角暖杏浮球，作为 HUD 的快捷提问入口。
const showGlobalAiLauncher = computed(
  () =>
    auth.isAuthenticated &&
    route.name !== 'assistant' &&
    route.path !== '/assistant' &&
    route.name !== 'pantry',
)

const isPantryKitchen = computed(() => route.name === 'pantry')
const isHealthProfile = computed(() => route.name === 'health-profile')

const app = useAppStore()

const { width } = useBreakpoint()



const drawerOpen = ref(false)
const profileOpen = ref(false)
const demoResetting = ref(false)

const canUseDemoMode = computed(
  () => auth.isDemoAccount || auth.user?.role === 'admin',
)




interface NavItem {

  name: string

  label: string

  icon: string

  short: string

  sub?: boolean

  query?: Record<string, string>

  badge?: string

}



const navItems: NavItem[] = [

  { name: 'home', label: '仪表盘', icon: 'DataBoard', short: '首页' },

  { name: 'analyze', label: '开始检测', icon: 'Camera', short: '检测' },

  { name: 'knowledge', label: '智膳智库', icon: 'Reading', short: '智库' },

  { name: 'health-profile', label: '健康画像', icon: 'User', short: '画像' },

  { name: 'pantry', label: '3D 智膳厨房', icon: 'Food', short: '厨房', query: { tab: 'ai' }, badge: 'AI 厨师' },

  { name: 'settings', label: '设置', icon: 'Setting', short: '设置' },

]



const mobileNav: NavItem[] = [

  { name: 'home', label: '首页', icon: 'DataBoard', short: '首页' },

  { name: 'analyze', label: '检测', icon: 'Camera', short: '检测' },

  { name: 'knowledge', label: '智膳智库', icon: 'Reading', short: '智库' },

  { name: 'pantry', label: '3D 智膳厨房', icon: 'Food', short: '厨房', query: { tab: 'ai' } },

  { name: 'settings', label: '我的', icon: 'User', short: '我的' },

]

const pageTitle = computed(() => (route.meta.title as string) || '智膳 AI')

/**
 * 手机端标题使用明确的短标题，避免把「3D 智膳厨房与 AI 厨师助手」压成省略号。
 * 桌面端仍使用完整的 route.meta.title，不影响原有信息层级。
 */
const mobilePageTitle = computed(() => {
  const shortTitles: Record<string, string> = {
    home: '智膳 AI',
    analyze: '开始检测',
    knowledge: '智膳智库',
    pantry: '3D智膳厨房',
    'health-profile': '健康画像',
    history: '历史记录',
    result: '分析结果',
    report: '分析报告',
    assistant: 'AI 食安智询',
    settings: '我的',
    login: '登录 / 注册',
  }
  return shortTitles[String(route.name || '')] || pageTitle.value
})

// 报告页在正文工具栏内提供明确的主返回，避免全局“返回”与“返回结果页”重复。
const showBack = computed(
  () => !['home', 'login', 'admin-login', 'report'].includes(String(route.name || '')),
)

// 手机端返回键：非首页且确实存在上一级历史时才显示
const mobileCanGoBack = computed(() => {
  if (!showBack.value) return false
  return Boolean(window.history.state?.back)
})

// 断点与全局规范对齐：<=768 手机端，769-1024 平板端，>1024 桌面端。
const isDesktop = computed(() => width.value > 768)

const userLabel = computed(() => {
  const username = String(auth.user?.username || '').trim()
  const nickname = String(auth.user?.display_name || '').trim()
  if (!username) return nickname || '未登录'
  if (!nickname || nickname === username) return username
  // 演示账号统一显示“demo（张三）”，避免侧栏一个名字、设置页另一个名字。
  if (auth.user?.is_demo) return `${username}（${nickname}）`
  return nickname
})

const isNewUser = computed(
  () =>
    Boolean(auth.user) &&
    !auth.user?.is_demo &&
    (!auth.user?.display_name?.trim() || auth.user?.display_name?.trim() === auth.user?.username),
)

const userRoleLabel = computed(() => {
  if (!auth.user) return '未登录'
  if (auth.user.is_demo) return '演示账号'
  return isNewUser.value ? '普通账号 · 昵称待完善' : '普通账号'
})

/**
 * 头像首字优先取真实昵称/姓名，不能取演示账号的用户名首字母。
 * 例如 demo（张三）应显示“张”，而不是“D”，并与家庭/设置页保持同一身份。
 */
const avatarName = computed(() => {
  const nickname = String(auth.user?.display_name || '').trim()
  const realName = String(auth.user?.real_name || '').trim()
  const username = String(auth.user?.username || '').trim()
  return nickname || realName || username || '智膳用户'
})



watch(

  () => route.fullPath,

  () => {

    drawerOpen.value = false

  }

)



function isActive(item: NavItem) {

  if (item.name === 'home') return route.name === 'home'

  if (item.name === 'history') return route.name === 'history' || route.name === 'result' || route.name === 'report'

  return route.name === item.name

}



function goBack() {

  const back = window.history.state?.back

  if (back) router.back()

  else router.push({ name: 'home' })

}



function navigate(target: string | NavItem) {

  // 左侧导航属于同级切换，使用 replace 避免历史记录堆栈越来越深
  const name = typeof target === 'string' ? target : target.name
  const query = typeof target === 'string' ? undefined : target.query
  const sameTab = !query || String(route.query.tab || '') === String(query.tab || '')
  if (route.name !== name || !sameTab) {
    router.replace({ name, ...(query ? { query: { ...route.query, ...query } } : {}) })
  } else if (name === 'home') {
    // 已经在仪表盘时再次点击导航不会触发路由切换，主动回到问候区。
    const active = document.activeElement
    if (active instanceof HTMLElement) active.blur()
    const main = document.querySelector('.app-main')
    if (main instanceof HTMLElement) main.scrollTop = 0
    document.documentElement.scrollTop = 0
    document.body.scrollTop = 0
    window.scrollTo({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior })
  }

  drawerOpen.value = false

}

function enterSupplyPortal() {
  const from = route.fullPath || '/'
  try {
    sessionStorage.setItem('fsai_supply_return', from)
  } catch {
    /* ignore */
  }
  drawerOpen.value = false
  // 登录页直接分流：企业版使用独立账号体系，不再弹出中间角色/账号弹窗。
  void router.push({ name: 'supply-login' })
}

function openAccountSettings() {
  drawerOpen.value = false
  void router.replace({ name: 'settings', query: { ...route.query, account: '1' } })
}

function openProfileEditor() {
  drawerOpen.value = false
  profileOpen.value = true
}



async function handleLogout() {

  try {

    await ElMessageBox.confirm('确定要退出登录吗？分析记录会保留在服务器，下次登录仍可查看。', '退出登录', {

      confirmButtonText: '退出',

      cancelButtonText: '取消',

      type: 'warning',

    })

  } catch {

    return

  }

  await auth.logout()

  ElMessage.success('已退出登录')

  router.push({ name: 'login' })

}



async function handleDemoReset() {
  if (demoResetting.value) return
  try {
    await ElMessageBox.confirm(
      '将重置演示账号的近 14 天记录、健康画像、临期食材和知识库展示数据。其他账号数据不受影响。',
      '演示模式',
      { confirmButtonText: '一键重置', cancelButtonText: '取消', type: 'info' },
    )
  } catch {
    return
  }

  demoResetting.value = true
  try {
    const result = await systemApi.resetDemo()
    // 本地餐食/购物清单也清掉，重新载入后 Dashboard 会读重置后的今日方案热量。
    try {
      window.localStorage.removeItem('fsai_diet_log_v1')
      window.localStorage.removeItem('fsai_shopping_list')
      // 画像缓存也必须清掉，否则重置后分析页/AI 厨师仍可能读到旧的约束。
      window.localStorage.removeItem('fsai_assistant_health_profile_v1')
      window.localStorage.removeItem('fsai_health_profile_cache')
      window.localStorage.removeItem('fsai_analyze_cache')
      // 重置演示数据后回到固定评审城市，并允许下一次进入重新做一次定位确认。
      window.localStorage.removeItem('fsai_weather_city_v2')
      window.localStorage.removeItem('fsai_system_weather_v3')
      window.localStorage.removeItem('fsai_weather_auto_located_v1')
      // 清理按账号缓存的今日方案，避免重置后仍显示重置前的 1110/1494 旧方案。
      for (const key of Object.keys(window.localStorage)) {
        if (
          key.startsWith('fsai_today_plan_v1') ||
          key.startsWith('fsai_today_plan_preview_v1')
        ) {
          window.localStorage.removeItem(key)
        }
      }
    } catch {
      /* localStorage 不可用时忽略 */
    }
    ElMessage.success(
      `演示数据已重置：${result.records} 条记录，${result.pantry_items} 项食材，${result.knowledge_total} 条知识`,
    )
    window.setTimeout(() => window.location.reload(), 700)
  } catch (error) {
    ElMessage.error((error as { message?: string }).message || '演示数据重置失败')
  } finally {
    demoResetting.value = false
  }
}

async function handleInstall() {

  const accepted = await app.promptInstall()

  if (accepted) ElMessage.success('已开始安装，可从主屏幕启动')

}

</script>



<template>

  <div
    class="app-shell"
    :class="{
      'app-shell--kitchen': isPantryKitchen,
      'app-shell--health': isHealthProfile,
      'app-shell--consumer': true,
    }"
  >

    <!-- 桌面侧边导航 -->

    <aside v-if="isDesktop" class="app-sidebar">

      <div class="brand-area">

        <BrandMark tone="consumer" />

      </div>

      <nav class="side-nav">

        <button

          v-for="item in navItems"

          :key="item.name"

          type="button"

          class="nav-item"

          :class="{ active: isActive(item), sub: item.sub }"

          @click="navigate(item)"

        >

          <el-icon><component :is="item.icon" /></el-icon>

          <span>{{ item.label }}</span>

          <em v-if="item.badge" class="nav-badge">{{ item.badge }}</em>

        </button>

      </nav>

      <button type="button" class="enterprise-entry" @click="enterSupplyPortal">
        <span class="enterprise-entry-icon" aria-hidden="true"><el-icon><OfficeBuilding /></el-icon></span>
        <span class="enterprise-entry-copy">
          <span class="enterprise-entry-title">
            进入企业版 · 智膳云供
            <em>B端</em>
          </span>
          <small>门店要货 · 供货配货 · 批次溯源</small>
        </span>
        <el-icon class="enterprise-entry-arrow"><ArrowRight /></el-icon>
      </button>

      <div class="side-footer">

        <div class="service-chip" :class="{ offline: !app.online }">

          <span class="dot" />

          {{ app.online ? '在线' : '离线' }}

        </div>

        <div class="version">v{{ app.settings?.app.version || '1.0.0' }}</div>

        <div v-if="auth.isAuthenticated" class="user-box">

          <el-dropdown trigger="click" placement="top-start">

            <div class="user-trigger">

              <UserAvatar :avatar="auth.user?.avatar" :name="avatarName" :size="36" />

              <div class="user-meta">

                <div class="user-name">
                  <span>{{ userLabel }}</span>
                  <em v-if="isNewUser" class="new-user-badge">新用户</em>
                </div>

                <div class="user-role">{{ userRoleLabel }}</div>

              </div>

              <el-icon class="caret"><ArrowUp /></el-icon>

            </div>

            <template #dropdown>

              <el-dropdown-menu>

                <el-dropdown-item @click="openProfileEditor">编辑个人资料</el-dropdown-item>

                <el-dropdown-item @click="openAccountSettings">账号与安全</el-dropdown-item>

                <el-dropdown-item @click="navigate('settings')">设置与帮助</el-dropdown-item>

                <el-dropdown-item divided @click="handleLogout">退出登录</el-dropdown-item>

              </el-dropdown-menu>

            </template>

          </el-dropdown>

        </div>

        <el-button v-else type="primary" class="login-btn" @click="navigate('login')">登录 / 注册</el-button>

      </div>

    </aside>



    <!-- 移动端顶部栏 -->

    <header v-if="!isDesktop" class="mobile-header">
      <!-- 左侧固定区：九宫格常驻，二级页面再追加返回键 -->
      <div class="mobile-header-left">
        <button
          type="button"
          class="icon-btn"
          aria-label="打开菜单"
          title="打开菜单"
          @click="drawerOpen = true"
        >
          <el-icon><Menu /></el-icon>
        </button>

        <button
          v-if="mobileCanGoBack"
          type="button"
          class="icon-btn back-btn"
          aria-label="返回上一级"
          title="返回上一级"
          @click="goBack"
        >
          <el-icon><ArrowLeft /></el-icon>
        </button>
      </div>

      <!-- 中间标题区：绝对居中，不受两侧按钮影响 -->
      <div class="mobile-brand">
        <span class="mobile-title">{{ mobilePageTitle }}</span>
      </div>

      <!-- 右侧固定区：铃铛通知 + 当前账号头像 -->
      <div class="mobile-header-right">
        <PantryReminder />
        <button
          v-if="auth.isAuthenticated"
          type="button"
          class="icon-btn mobile-profile-btn"
          aria-label="编辑个人资料"
          title="编辑个人资料"
          @click="openProfileEditor"
        >
          <UserAvatar :avatar="auth.user?.avatar" :name="avatarName" :size="25" />
        </button>
      </div>
    </header>



    <!-- 桌面顶部条 -->

    <header v-if="isDesktop" class="app-header">

      <div class="header-left">

        <button v-if="showBack" type="button" class="back-btn" aria-label="返回上一级" title="返回上一级" @click="goBack">

          <el-icon><ArrowLeft /></el-icon>

          <span>返回</span>

        </button>

        <div class="header-title">

          <span class="crumb">智膳 AI</span>

          <el-icon class="crumb-sep"><ArrowRight /></el-icon>

          <span class="current">{{ pageTitle }}</span>

        </div>

      </div>

      <div class="header-actions">

        <span v-if="!app.online" class="chip chip-warn">离线模式</span>

        <button
          v-if="auth.isAuthenticated"
          type="button"
          class="header-profile"
          title="编辑个人资料"
          @click="openProfileEditor"
        >
          <UserAvatar :avatar="auth.user?.avatar" :name="avatarName" :size="26" />
          <span>{{ auth.user?.real_name || userLabel }}</span>
        </button>

        <PantryReminder />

        <el-button v-if="app.canInstall" text @click="handleInstall">

          <el-icon><Download /></el-icon>

          安装到主屏幕

        </el-button>

        <el-button text @click="navigate('knowledge')">

          <el-icon><Reading /></el-icon>

          智膳智库

        </el-button>

        <el-button
          v-if="canUseDemoMode"
          class="demo-mode-btn"
          text
          :loading="demoResetting"
          @click="handleDemoReset"
        >
          <el-icon><MagicStick /></el-icon>
          演示模式
        </el-button>

        <el-button v-if="auth.user?.role === 'admin'" text @click="router.push({ name: 'admin-dashboard' })">

          <el-icon><Setting /></el-icon>

          管理后台

        </el-button>

        <el-button type="primary" round @click="navigate('analyze')">

          <el-icon><Camera /></el-icon>

          开始检测

        </el-button>

      </div>

    </header>



    <main
      class="app-main"
      :class="{
        'app-main--kitchen': isPantryKitchen,
        'app-main--health': isHealthProfile,
        'pb-24 md:pb-0': !isPantryKitchen && !isHealthProfile,
      }"
    >

      <slot />

    </main>



    <!-- 移动端底部导航 -->

    <nav
      v-if="!isDesktop"
      class="mobile-tabbar fixed bottom-0 left-0 w-full z-50"
    >

      <button

        v-for="item in mobileNav"

        :key="item.name"

        type="button"

        class="tab-item"

        :class="{ active: isActive(item) }"

        @click="navigate(item)"

      >

        <el-icon><component :is="item.icon" /></el-icon>

        <span>{{ item.short }}</span>

      </button>

    </nav>



    <!-- 移动端抽屉菜单 -->

    <el-drawer v-model="drawerOpen" direction="ltr" size="78%" :with-header="false" class="nav-drawer">

      <div class="drawer-inner">

        <div class="drawer-brand">

          <BrandMark compact tone="consumer" />

        </div>

        <nav class="drawer-nav">

          <button

            v-for="item in navItems"

            :key="item.name"

            type="button"

            class="drawer-item"

            :class="{ active: isActive(item), sub: item.sub }"

            @click="navigate(item)"

          >

            <el-icon><component :is="item.icon" /></el-icon>

            <span>{{ item.label }}</span>

            <em v-if="item.badge" class="nav-badge">{{ item.badge }}</em>

            <el-icon class="arrow"><ArrowRight /></el-icon>

          </button>

        </nav>

        <button type="button" class="enterprise-entry drawer-enterprise-entry" @click="enterSupplyPortal">
          <span class="enterprise-entry-icon" aria-hidden="true"><el-icon><OfficeBuilding /></el-icon></span>
          <span class="enterprise-entry-copy">
            <span class="enterprise-entry-title">
              进入企业版 · 智膳云供
              <em>B端</em>
            </span>
            <small>门店要货 · 供货配货 · 批次溯源</small>
          </span>
          <el-icon class="enterprise-entry-arrow"><ArrowRight /></el-icon>
        </button>

        <div class="drawer-footer">

          <div v-if="auth.isAuthenticated" class="drawer-user">

            <UserAvatar :avatar="auth.user?.avatar" :name="avatarName" :size="36" />

            <div>

              <div class="user-name">
                <span>{{ userLabel }}</span>
                <em v-if="isNewUser" class="new-user-badge">新用户</em>
              </div>

              <div class="user-role">{{ userRoleLabel }}</div>

            </div>

          </div>

          <div v-else class="drawer-guest">未登录 · 登录后可跨设备查看记录</div>

          <button
            v-if="auth.isAuthenticated"
            type="button"
            class="drawer-profile-btn"
            @click="openProfileEditor"
          >
            编辑个人资料
          </button>

          <div class="drawer-actions">

            <el-button
              v-if="canUseDemoMode"
              class="demo-mode-btn"
              plain
              :loading="demoResetting"
              @click="handleDemoReset"
            >
              <el-icon><MagicStick /></el-icon>
              演示模式
            </el-button>

            <el-button v-if="auth.user?.role === 'admin'" plain @click="router.push({ name: 'admin-dashboard' })">

              管理后台

            </el-button>

            <el-button v-if="auth.isAuthenticated" plain @click="handleLogout">退出登录</el-button>

            <el-button v-else type="primary" @click="navigate('login')">登录 / 注册</el-button>

            <PantryReminder />

        <el-button v-if="app.canInstall" text @click="handleInstall">安装应用</el-button>

          </div>

          <p class="drawer-note">

            版本 v{{ app.settings?.app.version || '1.0.0' }} ·

            {{ app.settings?.ai.configured ? 'AI 已配置' : '当前为规则/演示模式' }}

          </p>

        </div>

      </div>

    </el-drawer>

    <PersonalProfileDialog v-model="profileOpen" />

    <GlobalAiLauncher v-if="showGlobalAiLauncher" />

  </div>

</template>



<style scoped>

.app-shell {

  min-height: 100vh;

  background: var(--bg);

}



/* ---------- 桌面侧栏 ---------- */

.app-sidebar {

  position: fixed;

  inset: 0 auto 0 0;

  width: var(--sidebar-w);

  background: var(--card);

  border-right: 1px solid var(--border);

  display: flex;

  flex-direction: column;

  padding: 18px 14px 16px;

  z-index: 20;

}



.brand-area {

  padding: 2px 6px 18px;

}



.side-nav {

  display: flex;

  flex-direction: column;

  gap: 4px;

  flex: 1;

  overflow-y: auto;

}

.enterprise-entry {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  width: 100%;
  margin: 10px 0 12px;
  padding: 11px 10px;
  border: 1px solid rgba(38, 139, 108, 0.28);
  border-radius: 12px;
  background:
    radial-gradient(circle at 0% 0%, rgba(109, 231, 184, 0.2), transparent 52%),
    linear-gradient(135deg, rgba(18, 94, 73, 0.96), rgba(12, 67, 54, 0.96));
  color: #ecfff6;
  text-align: left;
  cursor: pointer;
  box-shadow: 0 8px 18px rgba(13, 74, 57, 0.13);
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}

.enterprise-entry:hover {
  transform: translateY(-1px);
  border-color: rgba(133, 242, 195, 0.46);
  box-shadow: 0 12px 24px rgba(13, 74, 57, 0.2);
}

.enterprise-entry-icon {
  width: 29px;
  height: 29px;
  flex: 0 0 29px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(183, 255, 221, 0.23);
  border-radius: 8px;
  background: rgba(154, 250, 207, 0.1);
  color: #9af5c7;
  font-size: 15px;
}

.enterprise-entry-copy {
  min-width: 0;
  display: grid;
  gap: 4px;
}

.enterprise-entry-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
  color: #f2fff8;
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1.35;
}

.enterprise-entry-title em {
  padding: 1px 5px;
  border: 1px solid rgba(158, 255, 213, 0.3);
  border-radius: 4px;
  background: rgba(123, 238, 183, 0.13);
  color: #9af5c7;
  font-size: 8px;
  font-style: normal;
  font-weight: 650;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.enterprise-entry-copy small {
  color: rgba(208, 244, 227, 0.56);
  font-size: 9px;
  line-height: 1.55;
}

.enterprise-entry-arrow {
  margin-left: auto;
  margin-top: 5px;
  color: rgba(177, 247, 214, 0.58);
  font-size: 12px;
}

.drawer-enterprise-entry {
  margin: 12px 0 14px;
}



.nav-item.sub {

  padding-left: 34px;

  font-size: 12.5px;

}



.nav-item {

  display: flex;

  align-items: center;

  gap: 10px;

  width: 100%;

  padding: 10px 12px;

  border: none;

  background: transparent;

  border-radius: 10px;

  color: var(--text-2);

  font-size: 14.5px;

  cursor: pointer;

  text-align: left;

  transition: background 0.16s ease, color 0.16s ease;

}



.nav-item:hover {

  background: var(--brand-50);

  color: var(--brand-600);

}



.nav-item.active {

  background: var(--brand-100);

  color: var(--brand-700);

  font-weight: 600;

}



.side-footer {

  border-top: 1px solid var(--border);

  padding-top: 12px;

  display: flex;

  flex-direction: column;

  gap: 8px;

}



.service-chip {

  display: inline-flex;

  align-items: center;

  gap: 6px;

  font-size: 12px;

  color: var(--ok);

}



.service-chip .dot {

  width: 7px;

  height: 7px;

  border-radius: 50%;

  background: var(--ok);

  box-shadow: 0 0 0 3px rgba(47, 158, 111, 0.15);

}



.service-chip.offline {

  color: var(--warn);

}



.service-chip.offline .dot {

  background: var(--warn);

  box-shadow: 0 0 0 3px rgba(196, 122, 8, 0.15);

}



.version {

  font-size: 11.5px;

  color: var(--muted);

}



.user-box {

  margin-top: 4px;

}

.drawer-profile-btn {
  width: 100%;
  margin-top: 8px;
  padding: 8px 10px;
  border: 1px solid rgba(190, 222, 207, 0.85);
  border-radius: 10px;
  color: #2b6a53;
  background: rgba(244, 252, 247, 0.9);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.drawer-profile-btn:hover {
  border-color: #83c7aa;
  background: #ecfaf2;
}



.user-trigger {

  display: flex;

  align-items: center;

  gap: 9px;

  padding: 8px;

  border-radius: 12px;

  background: var(--brand-50);

  cursor: pointer;

  width: 100%;

}



.avatar {

  width: 34px;

  height: 34px;

  border-radius: 50%;

  background: var(--brand);

  color: #fff;

  display: grid;

  place-items: center;

  font-weight: 700;

  font-size: 15px;

  flex: 0 0 auto;

}



.user-meta {

  min-width: 0;

  flex: 1;

}



.user-name {

  display: flex;

  align-items: center;

  gap: 5px;

  min-width: 0;

  font-size: 13.5px;

  font-weight: 600;

  white-space: nowrap;

  overflow: hidden;

}

.user-name > span {

  min-width: 0;

  overflow: hidden;

  text-overflow: ellipsis;

}

.new-user-badge {

  flex: 0 0 auto;

  padding: 1px 5px;

  border: 1px solid rgba(67, 203, 160, 0.32);

  border-radius: 999px;

  color: #177c5f;

  background: rgba(67, 203, 160, 0.12);

  font-size: 8.5px;

  font-style: normal;

  font-weight: 700;

  letter-spacing: 0.03em;

}



.user-role {

  font-size: 11.5px;

  color: var(--muted);

}



.caret {

  color: var(--muted);

  font-size: 12px;

}



.login-btn {

  width: 100%;

}



/* ---------- 桌面顶栏 ---------- */

.app-header {

  position: sticky;

  top: 0;

  z-index: 15;

  height: var(--header-h);

  margin-left: var(--sidebar-w);

  padding: 0 26px;

  background: rgba(255, 255, 255, 0.9);

  backdrop-filter: blur(8px);

  border-bottom: 1px solid var(--border);

  display: flex;

  align-items: center;

  justify-content: space-between;

  gap: 16px;

}



.header-left {

  display: flex;

  align-items: center;

  gap: 10px;

  min-width: 0;

}



.back-btn {

  display: inline-flex;

  align-items: center;

  gap: 4px;

  border: 1px solid #dce8e1;

  background: #fff;

  color: #49695a;

  border-radius: 8px;

  padding: 6px 9px;

  font-size: 12px;

  cursor: pointer;

  white-space: nowrap;

}



.back-btn:hover {

  border-color: #9bc7b0;

  color: #1f7a5f;

  background: #f5fbf7;

}



.back-btn .el-icon {

  font-size: 14px;

}



.header-title {

  display: flex;

  align-items: center;

  gap: 7px;

  font-size: 14px;

  color: var(--muted);

  min-width: 0;

}



.crumb-sep {

  font-size: 11px;

}



.current {

  color: var(--text);

  font-weight: 600;

  font-size: 15px;

  white-space: nowrap;

  overflow: hidden;

  text-overflow: ellipsis;

}



.header-actions {

  display: flex;

  align-items: center;

  gap: 6px;

}

.header-profile {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  max-width: 150px;
  margin-right: 2px;
  padding: 4px 9px 4px 4px;
  border: 1px solid rgba(191, 223, 208, 0.9);
  border-radius: 999px;
  color: #285d49;
  background: rgba(247, 253, 249, 0.9);
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
  transition: border-color 0.16s ease, background 0.16s ease;
}

.header-profile span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-profile:hover {
  border-color: #83c7aa;
  background: #eefaf3;
}

.mobile-profile-btn {
  display: inline-grid;
  place-items: center;
  padding: 0;
}



/* ---------- 主区域 ---------- */

.app-main {

  margin-left: var(--sidebar-w);

  min-height: calc(100vh - var(--header-h));

}

.app-shell.app-shell--kitchen {
  height: 100vh;
  height: 100dvh;
  min-height: 0 !important;
  margin: 0;
  padding: 0;
  overflow: hidden;
  overscroll-behavior: none;
  background: #0b2b30 !important;
}

.app-main.app-main--kitchen {
  height: calc(100vh - var(--header-h));
  height: calc(100dvh - var(--header-h));
  min-height: 0 !important;
  padding: 0 !important;
  overflow: hidden;
  background: #0b2b30 !important;
}

.app-shell.app-shell--health {
  height: 100vh;
  height: 100dvh;
  min-height: 0 !important;
  margin: 0;
  padding: 0;
  overflow: hidden;
  overscroll-behavior: none;
  background:
    radial-gradient(circle at 92% 4%, rgba(255, 170, 120, 0.2), transparent 30%),
    linear-gradient(135deg, #fff7ef 0%, #ffeadc 52%, #ffe1d2 100%) !important;
}

/* 暖杏外壳与深靛蓝 HUD 之间的过渡：HUD 只占内容舱，不覆盖侧栏/顶栏。 */
.app-main.app-main--health {
  height: calc(100vh - var(--header-h));
  height: calc(100dvh - var(--header-h));
  min-height: 0 !important;
  padding: 14px clamp(12px, 1.4vw, 22px) 16px !important;
  overflow: hidden;
  background:
    radial-gradient(circle at 92% 2%, rgba(255, 160, 108, 0.2), transparent 34%),
    radial-gradient(circle at 4% 96%, rgba(249, 115, 92, 0.1), transparent 32%),
    linear-gradient(135deg, #fff8f1 0%, #ffeadc 58%, #ffe2d3 100%) !important;
}

.nav-badge {
  margin-left: auto;
  padding: 2px 6px;
  border-radius: 999px;
  color: #2c6b53;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.5;
  white-space: nowrap;
  background: rgba(108, 197, 162, 0.16);
}

.nav-item.active .nav-badge {
  color: #1e5c46;
  background: rgba(255, 255, 255, 0.72);
}

.app-sidebar .nav-item.active .nav-badge {
  color: #fff;
  background: rgba(255, 255, 255, 0.18);
}

@media (max-width: 768px) {
  .app-main.app-main--kitchen {
    height: calc(100vh - 56px - var(--tabbar-h, 60px) - env(safe-area-inset-bottom));
    height: calc(100dvh - 56px - var(--tabbar-h, 60px) - env(safe-area-inset-bottom));
  }

  /* 厨房抽屉打开时隐藏全局头/底部导航，把整个手机视口让给抽屉。 */
  :global(body.kitchen-drawer-open .mobile-tabbar),
  :global(body.kitchen-drawer-open .mobile-header) {
    display: none !important;
  }

  :global(body.kitchen-drawer-open .app-main.app-main--kitchen) {
    height: 100vh;
    height: 100dvh;
  }

  .app-shell.app-shell--health {
    height: 100vh;
    height: 100dvh;
  }

  .app-main.app-main--health {
    height: calc(100vh - 56px - var(--tabbar-h, 60px) - env(safe-area-inset-bottom));
    height: calc(100dvh - 56px - var(--tabbar-h, 60px) - env(safe-area-inset-bottom));
    padding: 8px 8px 10px !important;
    overflow-x: hidden;
    overflow-y: auto;
    overscroll-behavior: contain;
  }
}



/* ---------- 移动端 ---------- */

.mobile-header {

  position: sticky;

  top: 0;

  z-index: 15;

  height: 56px;

  display: flex;

  align-items: center;

  justify-content: space-between;

  gap: 8px;

  padding: 0 10px;

  background: rgba(255, 255, 255, 0.94);

  backdrop-filter: blur(8px);

  border-bottom: 1px solid var(--border);

}



.mobile-header-left,
.mobile-header-right {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  flex: 0 0 auto;
}

.mobile-header-left {
  min-width: 40px;
  gap: 8px;
}

.mobile-header-right {
  gap: 0;
}

.mobile-header .back-btn {

  border: 0;

  background: transparent;

  padding: 0;

  width: 34px;

}

.icon-btn.compact {
  width: 32px;
  height: 32px;
  font-size: 17px;
}



.icon-btn {

  width: 40px;

  height: 40px;

  border: none;

  background: transparent;

  border-radius: 10px;

  display: grid;

  place-items: center;

  color: var(--text-2);

  font-size: 19px;

  cursor: pointer;

}



.icon-btn:active {

  background: var(--brand-50);

}



.mobile-brand {

  position: absolute;
  left: 50%;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  max-width: calc(100% - 184px);
  transform: translateX(-50%);
  pointer-events: none;

}



.mini-mark {

  width: 26px;

  height: 26px;

  border-radius: 8px;

  background: linear-gradient(140deg, var(--brand), #14a08c);

  color: #fff;

  display: grid;

  place-items: center;

  font-size: 14px;

  font-weight: 700;

  flex: 0 0 auto;

}



.mobile-title {

  max-width: 100%;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.2;
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: clip;

}



.offline-dot {

  width: 9px;

  height: 9px;

  border-radius: 50%;

  background: var(--warn);

}



.mobile-tabbar {

  position: fixed;

  left: 0;

  right: 0;

  bottom: 0;

  z-index: 50;

  display: flex;

  width: 100%;
  min-height: var(--tabbar-h, 60px);

  background: rgba(255, 255, 255, 0.97);

  backdrop-filter: blur(10px);

  border-top: 1px solid var(--border);

  padding: 5px 4px calc(5px + env(safe-area-inset-bottom));

}



.tab-item {

  flex: 1;

  border: none;

  background: transparent;

  display: flex;

  flex-direction: column;

  align-items: center;

  gap: 2px;

  padding: 5px 0;

  color: var(--muted);

  font-size: 11px;

  cursor: pointer;

  border-radius: 10px;

  min-height: 48px;

}



.tab-item .el-icon {

  font-size: 20px;

}



.tab-item.active {

  color: var(--brand);

  font-weight: 600;

}



.tab-item:active {

  background: var(--brand-50);

}



/* ---------- 抽屉 ---------- */

.drawer-inner {

  display: flex;

  flex-direction: column;

  height: 100%;

  padding: 18px 14px calc(18px + env(safe-area-inset-bottom));

}



.drawer-brand {

  padding: 4px 6px 16px;

}



.drawer-nav {

  flex: 1;

  display: flex;

  flex-direction: column;

  gap: 2px;

  overflow-y: auto;

}



.drawer-item {

  display: flex;

  align-items: center;

  gap: 11px;

  padding: 13px 12px;

  border: none;

  background: transparent;

  border-radius: 11px;

  color: var(--text-2);

  font-size: 15px;

  text-align: left;

  width: 100%;

  cursor: pointer;

  min-height: 48px;

}



.drawer-item.sub {

  padding-left: 34px;

  font-size: 13.5px;

}



.drawer-item .arrow {

  margin-left: auto;

  color: var(--border-strong);

  font-size: 12px;

}



.drawer-item.active {

  background: var(--brand-100);

  color: var(--brand-700);

  font-weight: 600;

}



.drawer-footer {

  border-top: 1px solid var(--border);

  padding-top: 12px;

}



.drawer-user {

  display: flex;

  align-items: center;

  gap: 10px;

  margin-bottom: 10px;

}



.drawer-guest {

  font-size: 13px;

  color: var(--muted);

  margin-bottom: 10px;

}



.drawer-actions {

  display: flex;

  gap: 8px;

  flex-wrap: wrap;

}



.drawer-note {

  margin-top: 12px;

  font-size: 11.5px;

  color: var(--muted);

}



@media (max-width: 768px) {

  .app-main {

    margin-left: 0;

    /* 给固定底部导航留出空间，避免页面内容与输入框被盖住 */

    /* pb-24：底部导航约 60px + 24px 安全间距 + 安全区 */
    padding-bottom: calc(var(--tabbar-h, 60px) + env(safe-area-inset-bottom) + 36px);

  }

}



/* ---------- 专业营养师工作台：深橄榄绿侧栏 ---------- */
.app-sidebar {
  background: var(--sidebar-bg);
  border-right: 1px solid var(--sidebar-border);
  color: var(--sidebar-text);
}

.app-sidebar .brand-area :deep(.brand-name) {
  color: #ffffff;
}

.app-sidebar .brand-area :deep(.brand-name span) {
  color: #ffffff;
  background: rgba(255, 255, 255, 0.12);
}

.app-sidebar .brand-area :deep(.brand-sub) {
  color: var(--sidebar-text);
}

.app-sidebar .side-footer {
  border-top-color: var(--sidebar-border);
}

.app-sidebar .nav-item {
  color: var(--sidebar-text);
}

.app-sidebar .nav-item:hover {
  background: rgba(255, 255, 255, 0.07);
  color: var(--sidebar-text-hover);
}

.app-sidebar .nav-item.active {
  background: var(--sidebar-active);
  color: #ffffff;
  font-weight: 650;
}

.app-sidebar .nav-item.active .el-icon {
  color: #ffffff;
}

.app-sidebar .service-chip {
  color: #b7d6c2;
}

.app-sidebar .version {
  color: var(--sidebar-text);
}

.app-sidebar .user-trigger {
  background: rgba(255, 255, 255, 0.06);
}

.app-sidebar .user-name {
  color: #ffffff;
}

.app-sidebar .user-role {
  color: var(--sidebar-text);
}

.app-sidebar .caret {
  color: var(--sidebar-text);
}

.app-sidebar .avatar {
  background: var(--sidebar-active);
}

/* =========================================================
   C 端家庭空间：暖杏蜜桃侧栏与奶油玻璃顶栏
   只作用于 app-shell--consumer，健康画像 / B 端不受影响
   ========================================================= */
.app-shell--consumer .app-sidebar {
  background: linear-gradient(180deg, #fff8f1 0%, #ffebdd 100%);
  border-right: 1px solid rgba(255, 138, 91, 0.22);
  box-shadow: 8px 0 30px rgba(150, 70, 35, 0.06);
  color: #6b4f42;
  backdrop-filter: blur(20px) saturate(1.05);
  -webkit-backdrop-filter: blur(20px) saturate(1.05);
}

.app-shell--consumer .app-sidebar .side-top {
  border-bottom: 1px solid rgba(150, 90, 60, 0.1);
}

.app-shell--consumer .app-sidebar .brand-area :deep(.brand-name) {
  color: #2b1d16;
}

.app-shell--consumer .app-sidebar .brand-area :deep(.brand-name span) {
  color: #c2410c;
  background: #ffeadf;
}

.app-shell--consumer .app-sidebar .brand-area :deep(.brand-sub) {
  color: #9a7e70;
}

.app-shell--consumer .app-sidebar .nav-item {
  color: #6b4f42;
  font-weight: 600;
  transition: background 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}

.app-shell--consumer .app-sidebar .nav-item .el-icon {
  color: #d9774a;
  transition: color 0.18s ease;
}

.app-shell--consumer .app-sidebar .nav-item:hover {
  background: rgba(255, 122, 69, 0.09);
  color: #a93618;
}

.app-shell--consumer .app-sidebar .nav-item.active {
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  color: #ffffff;
  font-weight: 700;
  box-shadow: 0 9px 20px rgba(242, 84, 45, 0.25), inset 0 1px 0 rgba(255, 255, 255, 0.24);
}

.app-shell--consumer .app-sidebar .nav-item.active .el-icon {
  color: #ffffff;
}

.app-shell--consumer .app-sidebar .nav-badge {
  color: #ffffff;
  background: #6366f1;
  box-shadow: 0 4px 10px rgba(99, 102, 241, 0.28);
}

.app-shell--consumer .app-sidebar .nav-item.active .nav-badge {
  color: #f2542d;
  background: #ffffff;
  box-shadow: none;
}

.app-shell--consumer .app-sidebar .enterprise-entry {
  border: 1px solid rgba(255, 138, 91, 0.3);
  color: #fff3ea;
  background:
    radial-gradient(circle at 0% 0%, rgba(255, 122, 69, 0.28), transparent 55%),
    linear-gradient(135deg, rgba(74, 43, 35, 0.97), rgba(43, 29, 22, 0.97));
  box-shadow: 0 8px 20px rgba(92, 48, 30, 0.14);
}

.app-shell--consumer .app-sidebar .enterprise-entry:hover {
  border-color: rgba(255, 154, 98, 0.6);
  box-shadow: 0 12px 26px rgba(92, 48, 30, 0.2);
}

.app-shell--consumer .app-sidebar .enterprise-entry-icon {
  border: 1px solid rgba(255, 173, 124, 0.26);
  color: #ffd7c2;
  background: rgba(255, 255, 255, 0.09);
}

.app-shell--consumer .app-sidebar .enterprise-entry-title {
  color: #fff8f2;
}

.app-shell--consumer .app-sidebar .enterprise-entry-title em {
  border: 1px solid rgba(165, 180, 252, 0.3);
  color: #c7d2fe;
  background: rgba(99, 102, 241, 0.25);
}

.app-shell--consumer .app-sidebar .enterprise-entry small {
  color: rgba(255, 236, 224, 0.62);
}

.app-shell--consumer .app-sidebar .enterprise-entry-arrow {
  color: rgba(255, 215, 194, 0.7);
}

.app-shell--consumer .app-sidebar .side-footer {
  border-top-color: rgba(150, 90, 60, 0.12);
}

.app-shell--consumer .app-sidebar .service-chip {
  color: #15803d;
  background: rgba(34, 197, 94, 0.08);
}

.app-shell--consumer .app-sidebar .version {
  color: #9a8175;
}

.app-shell--consumer .app-sidebar .user-trigger {
  border: 1px solid rgba(255, 138, 91, 0.18);
  background: rgba(255, 255, 255, 0.56);
}

.app-shell--consumer .app-sidebar .user-name {
  color: #2b1d16;
}

.app-shell--consumer .app-sidebar .user-role {
  color: #9a8175;
}

.app-shell--consumer .app-sidebar .caret {
  color: #b07d68;
}

.app-shell--consumer .app-sidebar .avatar {
  color: #a93618;
  background: #ffe4d7;
}

.app-shell--consumer .app-header {
  border-color: rgba(255, 138, 91, 0.18) !important;
  border-bottom: 1px solid rgba(255, 138, 91, 0.18) !important;
  background: rgba(255, 249, 244, 0.82) !important;
  box-shadow: 0 8px 30px rgba(150, 70, 35, 0.05);
  backdrop-filter: blur(18px) saturate(1.05);
  -webkit-backdrop-filter: blur(18px) saturate(1.05);
}

.app-shell--consumer .header-title .crumb {
  color: #b07d68;
}

.app-shell--consumer .header-title .current {
  color: #2b1d16;
}

.app-shell--consumer .header-title .crumb-sep {
  color: #d9a58e;
}

.app-shell--consumer .header-actions :deep(.el-button.is-text) {
  color: #6b4f42;
}

.app-shell--consumer .header-actions :deep(.el-button.is-text:hover) {
  color: #c2410c;
  background: #fff0e6;
}

.app-shell--consumer .header-actions :deep(.demo-mode-btn) {
  border-color: rgba(255, 138, 91, 0.24) !important;
  color: #b8451f !important;
  background: #fff3ea !important;
}

.app-shell--consumer .header-actions :deep(.demo-mode-btn:hover) {
  border-color: rgba(255, 122, 69, 0.46) !important;
  color: #a93618 !important;
  background: #ffe9dc !important;
}

.app-shell--consumer .header-profile {
  border: 1px solid rgba(255, 138, 91, 0.2);
  color: #6b4f42;
  background: rgba(255, 255, 255, 0.62);
}

.app-shell--consumer .header-profile:hover {
  border-color: rgba(255, 122, 69, 0.4);
  background: #fff3ea;
  color: #a93618;
}

.app-shell--consumer .back-btn {
  color: #7a655b;
  background: rgba(255, 255, 255, 0.7);
}

.app-shell--consumer .back-btn:hover {
  color: #c2410c;
  background: #fff0e6;
}

.app-shell--consumer .mobile-header {
  border-color: rgba(255, 138, 91, 0.18) !important;
  border-bottom: 1px solid rgba(255, 138, 91, 0.18) !important;
  background: rgba(255, 249, 244, 0.92) !important;
  color: #2b1d16;
  backdrop-filter: blur(16px);
}

.app-shell--consumer .mobile-header .mobile-title,
.app-shell--consumer .mobile-header .icon-btn {
  color: #2b1d16;
}

.app-shell--consumer .mobile-tabbar {
  border-color: rgba(255, 138, 91, 0.2) !important;
  border-top: 1px solid rgba(255, 138, 91, 0.2) !important;
  background: rgba(255, 248, 241, 0.94) !important;
  box-shadow: 0 -10px 30px rgba(150, 70, 35, 0.08);
  backdrop-filter: blur(18px);
}

.app-shell--consumer .mobile-tabbar .tab-item {
  color: #9a8175;
}

.app-shell--consumer .mobile-tabbar .tab-item .el-icon {
  color: #b58973;
}

.app-shell--consumer .mobile-tabbar .tab-item.active {
  color: #e84820;
}

.app-shell--consumer .mobile-tabbar .tab-item.active .el-icon {
  color: #f2542d;
}

.app-shell--consumer .mobile-tabbar .tab-item.active::after {
  background: linear-gradient(135deg, #ff7a45, #f2542d);
}

.app-shell--consumer .drawer-item {
  color: #6b4f42;
}

.app-shell--consumer .drawer-item .el-icon {
  color: #d9774a;
}

.app-shell--consumer .drawer-item.active {
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 8px 18px rgba(242, 84, 45, 0.22);
}

.app-shell--consumer .drawer-item.active .el-icon {
  color: #ffffff;
}

.app-shell--consumer .drawer-item.active .arrow {
  color: rgba(255, 255, 255, 0.8);
}

.app-shell--consumer .drawer-profile-btn {
  border-color: rgba(255, 138, 91, 0.2);
  color: #6b4f42;
  background: #fff3ea;
}

.app-shell--consumer .drawer-user .user-name {
  color: #2b1d16;
}

.app-shell--consumer .drawer-user .user-role {
  color: #9a8175;
}
</style>
