<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import AppLayout from '@/layouts/AppLayout.vue'
import SupplyLayout from '@/layouts/SupplyLayout.vue'
import OfflineBanner from '@/components/OfflineBanner.vue'
import {
  AUTH_EXPIRED_EVENT,
  SUPPLY_AUTH_EXPIRED_EVENT,
  clearSupplySession,
  isSupplyAreaPath,
} from '@/api/client'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import { useWeatherStore } from '@/stores/weather'

const route = useRoute()
const router = useRouter()
const app = useAppStore()
const auth = useAuthStore()
const weatherStore = useWeatherStore()

const isBlank = computed(() => route.meta.layout === 'blank')
const isAdminArea = computed(() => route.path.startsWith('/admin'))
const isSupplyArea = computed(() => route.name === 'supply')

/**
 * C 端暖杏蜜桃主题只作用于家庭/个人空间：
 * - 健康画像保持深蓝 HUD，不挂载主题类；
 * - B 端企业云供、管理后台、企业登录保持原深绿/专业工作台；
 * - 3D 厨房只给外框和抽屉换肤，场景暖光由组件自身保持。
 */
const isConsumerTheme = computed(() => {
  if (isAdminArea.value || isSupplyArea.value) return false
  if (route.name === 'health-profile') return false
  if (route.name === 'admin-login' || route.name === 'supply-login') return false
  return true
})

function syncConsumerTheme(active: boolean) {
  if (typeof document === 'undefined') return
  document.body.classList.toggle('c-theme', active)
  document.documentElement.classList.toggle('c-theme', active)
}

watch(isConsumerTheme, syncConsumerTheme, { immediate: true })

const onVisibilityChange = () => refreshSession()
const onWindowFocus = () => refreshSession()

let lastSessionRefresh = 0
let weatherRefreshTimer: number | undefined
let syncedProfileCity = ''

function refreshSession(force = false) {
  if (document.visibilityState !== 'visible') return
  // 企业版页面只校验企业 Token；不能拿企业 Token 去刷新家庭账号资料。
  // 初始路由尚未 resolve 时也要按浏览器地址判断，否则会抢先调用 /auth/me。
  if (isSupplyArea.value || isSupplyAreaPath()) return
  if (!auth.isAuthenticated) return
  const now = Date.now()
  if (!force && now - lastSessionRefresh < 15000) return
  lastSessionRefresh = now
  auth.fetchMe().catch(() => undefined)
}

function onAuthExpired() {
  const wasSignedIn = auth.isAuthenticated
  auth.clearAuth()
  if (wasSignedIn && (route.meta.requiresAuth || route.name === 'home')) {
    ElMessage.warning('登录状态已失效，请重新登录')
    router.push({ name: 'login', query: { redirect: route.fullPath } })
  }
}

function onSupplyAuthExpired() {
  clearSupplySession()
  // 已回到家庭端时忽略迟到的 401，绝不再把用户弹回企业登录页。
  if (!isSupplyArea.value && !isSupplyAreaPath()) return
  if (route.name === 'supply-login') return
  ElMessage.warning('企业版会话已失效，请重新选择演示身份或登录')
  router.replace({ name: 'supply-login' })
}

onMounted(() => {
  app.initNetwork()
  window.addEventListener(AUTH_EXPIRED_EVENT, onAuthExpired)
  window.addEventListener(SUPPLY_AUTH_EXPIRED_EVENT, onSupplyAuthExpired)
  document.addEventListener('visibilitychange', onVisibilityChange)
  window.addEventListener('focus', onWindowFocus)
  if (auth.isAuthenticated && !isSupplyArea.value && !isSupplyAreaPath()) {
    auth.fetchMe().catch(() => undefined)
  }
  app.loadSettings().catch(() => undefined)
  // 天气只在这里初始化一次，所有页面共享同一份实时结果。
  // 登录页/企业端/管理端不预取天气：登录前没有账号城市，IP 定位结果会污染
  // 演示账号固定的北京快照，导致不同页面/不同会话城市漂移。
  const entryPath = typeof window === 'undefined' ? '' : window.location.pathname
  const onEntryPage = /\/login\/?$/.test(entryPath)
  const onBackoffice = entryPath.startsWith('/admin') || entryPath.startsWith('/supply')
  if (!onEntryPage && !onBackoffice) {
    void weatherStore.ensureLoaded()
    weatherRefreshTimer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void weatherStore.refresh()
    }, 15 * 60 * 1000)
  }
})

// 页面切换时刷新一次角色：被管理员提升后无需重新登录即可看到入口
watch(
  () => route.fullPath,
  () => refreshSession()
)

// 天气降级统一由 store 发一条轻提示，避免不同页面各自提示或显示不同城市。
watch(
  () => weatherStore.notice,
  (next) => {
    if (next?.text) ElMessage.warning(next.text)
  },
)

// 个人资料里的默认城市是健康画像/仪表盘/3D 厨房共用的天气城市来源。
// 资料变化时强制切换全局天气，避免出现「画像写唐山、HUD 还是北京」的分叉。
watch(
  () => String(auth.user?.default_city || '').trim(),
  (city) => {
    if (!city || city === syncedProfileCity) return
    // 演示账号固定评审快照（北京 -1℃ 晴），保证全站/截图与讲解口径一致；
    // 真实账号与演示账号切换其他城市仍走实时天气。
    if (auth.user?.is_demo && city === '北京') {
      weatherStore.applyDemoWeather()
      syncedProfileCity = city
      return
    }
    void weatherStore.preferCityByName(city, { force: true }).then((ok) => {
      if (ok) syncedProfileCity = city
    })
  },
  { immediate: true },
)

// 退出演示账号后解除固定天气，避免把评审快照带给真实账号。
watch(
  () => auth.user?.is_demo,
  (isDemo) => {
    if (isDemo !== true) weatherStore.clearDemoWeather()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  window.removeEventListener(AUTH_EXPIRED_EVENT, onAuthExpired)
  window.removeEventListener(SUPPLY_AUTH_EXPIRED_EVENT, onSupplyAuthExpired)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  window.removeEventListener('focus', onWindowFocus)
  window.clearInterval(weatherRefreshTimer)
  syncConsumerTheme(false)
})
</script>

<template>
  <OfflineBanner />
  <router-view v-if="isAdminArea" />
  <SupplyLayout v-else-if="isSupplyArea">
    <router-view v-slot="{ Component }">
      <component :is="Component" />
    </router-view>
  </SupplyLayout>
  <AppLayout v-else-if="!isBlank">
    <router-view v-slot="{ Component }">
      <component :is="Component" />
    </router-view>
  </AppLayout>
  <router-view v-else />
</template>
