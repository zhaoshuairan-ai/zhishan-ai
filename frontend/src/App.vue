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

const onVisibilityChange = () => refreshSession()
const onWindowFocus = () => refreshSession()

let lastSessionRefresh = 0
let weatherRefreshTimer: number | undefined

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
  // 天气只在这里初始化一次，首页、食材管家、健康画像大屏共享同一份实时结果。
  void weatherStore.ensureLoaded()
  weatherRefreshTimer = window.setInterval(() => {
    // 健康画像使用页面内的浏览器定位结果，避免 15 分钟后被 IP 兜底城市覆盖。
    if (document.visibilityState === 'visible' && route.name !== 'health-profile') {
      void weatherStore.refresh()
    }
  }, 15 * 60 * 1000)
})

// 页面切换时刷新一次角色：被管理员提升后无需重新登录即可看到入口
watch(
  () => route.fullPath,
  () => refreshSession()
)

onBeforeUnmount(() => {
  window.removeEventListener(AUTH_EXPIRED_EVENT, onAuthExpired)
  window.removeEventListener(SUPPLY_AUTH_EXPIRED_EVENT, onSupplyAuthExpired)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  window.removeEventListener('focus', onWindowFocus)
  window.clearInterval(weatherRefreshTimer)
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
