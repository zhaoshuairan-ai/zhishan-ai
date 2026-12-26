<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import { clearSupplySession } from '@/api/client'
import SupplyAccessPanel from '@/components/SupplyAccessPanel.vue'
import EnterpriseContactDialog from '@/components/EnterpriseContactDialog.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import { useSupplyPortalStore, type SupplyPortalView } from '@/stores/supplyPortal'
import { notifyPermissionOnce } from '@/utils/notice'

interface PortalNavItem {
  key: SupplyPortalView
  label: string
  short: string
  icon: string
  description: string
}

const route = useRoute()
const router = useRouter()
const portal = useSupplyPortalStore()

const mobileMenuOpen = ref(false)
const refreshing = ref(false)
const accessOpen = ref(false)
const contentRef = ref<HTMLElement | null>(null)

const ADMIN_NAV: PortalNavItem[] = [
  {
    key: 'overview',
    label: '总部指挥台',
    short: '总部',
    icon: 'DataAnalysis',
    description: '全局 KPI、履约、门店需求、加急预警与审计追踪',
  },
  {
    key: 'command-invites',
    label: '双邀请码管理',
    short: '邀请码',
    icon: 'Ticket',
    description: '门店 ST / 供货商 SUP 独立生成与作废',
  },
  {
    key: 'command-network',
    label: '供货网络绑定',
    short: '网络',
    icon: 'Connection',
    description: '查看网络、绑定门店与解除关系',
  },
  {
    key: 'command-approvals',
    label: '审批待办',
    short: '审批',
    icon: 'Checked',
    description: '解绑/调整申请、自定义食材审核（按当前模式）',
  },
  {
    key: 'audit',
    label: '审计日志',
    short: '审计',
    icon: 'Document',
    description: '登录、查看、绑定、接单、发货、签收全链路',
  },
]

const SUPPLIER_NAV: PortalNavItem[] = [
  {
    key: 'supplier',
    label: '供货商概览',
    short: '概览',
    icon: 'DataAnalysis',
    description: '本网络 KPI、接单队列与门店负荷摘要',
  },
  {
    key: 'supplier-orders',
    label: '接单与配货',
    short: '接单',
    icon: 'Bell',
    description: '唯一订单动作工作台：接单、配货、批量发货',
  },
  {
    key: 'supplier-logistics',
    label: '物流与溯源',
    short: '物流',
    icon: 'Location',
    description: '物流发货与批次食安档案统一台账',
  },
  {
    key: 'supplier-network',
    label: '门店协同',
    short: '门店',
    icon: 'Connection',
    description: 'ST 码、门店申请、解绑/调整申请统一入口',
  },
]

const STORE_NAV: PortalNavItem[] = [
  {
    key: 'overview',
    label: '门店概览',
    short: '概览',
    icon: 'DataAnalysis',
    description: '本店 KPI、临期与履约趋势',
  },
  {
    key: 'store',
    label: '本店要货',
    short: '要货',
    icon: 'Shop',
    description: '绑定供货商后新增、修改与撤回',
  },
  {
    key: 'receipt',
    label: '配货签收',
    short: '签收',
    icon: 'Finished',
    description: '到货验收与批量签收',
  },
  {
    key: 'trace',
    label: '本店溯源',
    short: '溯源',
    icon: 'Box',
    description: '批次档案与临期查询（只读）',
  },
]

const navItems = computed<PortalNavItem[]>(() => {
  // 身份未完成校验或尚未绑定门店/网络时不渲染任何角色菜单。
  if (!portal.identity || portal.identity.onboarding_required) return []
  if (portal.role === 'admin') return ADMIN_NAV
  if (portal.role === 'supplier') return SUPPLIER_NAV
  return STORE_NAV
})

const ACTIVE_VIEWS: SupplyPortalView[] = [
  'overview',
  'store',
  'supplier',
  'supplier-orders',
  'supplier-fulfillment',
  'supplier-logistics',
  'supplier-bind',
  'supplier-network',
  'supplier-requests',
  'command-invites',
  'command-network',
  'command-approvals',
  'audit',
  'trace',
  'receipt',
  'binding',
]

const activeView = computed<SupplyPortalView>(() => {
  const raw = String(route.query.view || '')
  if (!ACTIVE_VIEWS.includes(raw as SupplyPortalView)) return 'overview'
  const view = raw as SupplyPortalView
  if (portal.role !== 'supplier') return view
  if (view === 'supplier-fulfillment') return 'supplier-orders'
  if (view === 'supplier-requests' || view === 'supplier-bind') return 'supplier-network'
  if (view === 'trace') return 'supplier-logistics'
  return view
})

const canReset = computed(
  () => portal.role === 'admin' && portal.identity?.user.role === 'admin',
)
const roleLabel = computed(() => portal.identity?.role_label || '身份校验中')
const accountName = computed(() => portal.identity?.account_name || '企业账号')
const accountScope = computed(() => {
  if (!portal.identity) return '正在校验 Token 与账号绑定关系'
  if (portal.identity.onboarding_required) return '未绑定门店 / 未绑定供货网络'
  if (portal.role === 'admin') return '全局协同与审计'
  if (portal.role === 'supplier') return portal.identity.network_name || '绑定供货网络'
  return portal.identity.store_name || '本店'
})
const canEditContact = computed(
  () => Boolean(portal.identity && !portal.identity.onboarding_required),
)
const canDemoSwitch = computed(
  () => Boolean(portal.identity?.can_demo_switch && portal.identity?.demo_mode),
)
const identityBadge = computed(() => {
  if (portal.identity?.onboarding_required) return '当前：待绑定'
  // 演示身份统一显示账号名，避免出现“当前：供货商端演示”与“华北优鲜供货商”两套叫法。
  return canDemoSwitch.value ? `当前：${accountName.value} · 演示` : `当前：${roleLabel.value}`
})
const currentStoreLabel = computed(() => {
  if (portal.storeId === 'all') return '全部门店'
  return portal.storeOptions.find((store) => store.id === portal.storeId)?.name || '选择门店'
})
const boundStoresLabel = computed(() => {
  const names = portal.scope?.bound_store_names?.length
    ? portal.scope.bound_store_names
    : portal.storeOptions.map((store) => store.name)
  return names.length ? names.join(' / ') : '暂无绑定门店'
})
const globalStoreCount = computed(() => portal.stores.length)
const currentNetworkStores = computed(() => {
  const supplierId = portal.scope?.supplier_id ?? portal.identity?.supplier_id
  if (!supplierId) return []
  return portal.stores.filter((store) => store.supplier_id === supplierId)
})
const currentNetworkStoreCount = computed(() => {
  if (portal.role === 'supplier') {
    return portal.stores.filter((store) => store.supplier_id === portal.supplierId).length
  }
  if (currentNetworkStores.value.length) return currentNetworkStores.value.length
  // 指挥台的 scope 是全局的 supplier_id 为空；当前演示网络取已绑定门店数。
  return portal.stores.filter((store) => store.supplier_id).length
})
const networkCount = computed(() => {
  const ids = new Set(portal.stores.map((store) => store.supplier_id).filter(Boolean))
  return ids.size || 1
})
const compactIdentity = computed(() => {
  if (!portal.identity) return '身份校验中'
  const demo = canDemoSwitch.value ? '演示' : roleLabel.value
  return `${accountName.value} · ${demo} / ${roleLabel.value}`
})
const scopeSummary = computed(() => {
  if (!portal.identity) return '正在校验账号与绑定关系…'
  if (portal.identity.onboarding_required) return '等待绑定企业身份'
  if (portal.role === 'admin') {
    return `全局供货网络 · ${globalStoreCount.value} 家门店 / ${networkCount.value} 个网络`
  }
  if (portal.role === 'supplier') {
    return `${accountScope.value} · ${currentNetworkStoreCount.value} 家绑定门店`
  }
  return `${accountScope.value} · 本店固定范围`
})

/** 手机账户卡第二行：门店/网络范围必须明确，且不把“本店”误写成全局。 */
const mobileScopeLine = computed(() => {
  if (!portal.identity) return '正在校验账号与绑定关系'
  if (portal.identity.onboarding_required) return '待绑定企业身份'
  if (portal.role === 'admin') {
    return `全局供货网络 · ${globalStoreCount.value} 家门店`
  }
  if (portal.role === 'supplier') {
    return `${accountScope.value} · ${currentNetworkStoreCount.value} 家绑定门店`
  }
  return `${currentStoreLabel.value} · 本店固定范围`
})

const mobileRoleBadge = computed(() => {
  if (!canDemoSwitch.value) return roleLabel.value
  if (portal.role === 'store') return '演示 · 门店端'
  if (portal.role === 'supplier') return '演示 · 供货商端'
  return '演示 · 指挥台'
})

/** 权限条按角色显示真实范围；门店端绝不能出现“全局数据权限”。 */
const permissionLabel = computed(() => {
  // 会话恢复前不先渲染“全局”，避免门店端闪现越权文案。
  if (!portal.identity) {
    return '数据权限校验中 · 已按角色/门店ID/供货网络ID隔离'
  }
  if (portal.role === 'store') {
    return '本店数据权限 · 已按角色/门店ID/供货网络ID隔离'
  }
  if (portal.role === 'supplier') {
    return '绑定网络数据权限 · 已按角色/门店ID/供货网络ID隔离'
  }
  return '全局数据权限 · 已按角色/门店ID/供货网络ID隔离'
})

const showStoreMobileNav = computed(
  () => portal.role === 'store' && Boolean(portal.identity) && !portal.identity?.onboarding_required,
)
const updatedCompactLabel = computed(() => {
  if (!portal.updatedAt) return '尚未同步'
  const date = new Date(portal.updatedAt)
  if (Number.isNaN(date.getTime())) return '刚刚同步'
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')} 同步`
})
const storeCountLabel = computed(() => {
  if (!portal.identity) return '身份校验中'
  if (portal.identity.onboarding_required) return '尚未绑定企业身份'
  if (portal.role === 'admin') {
    return `全局 ${globalStoreCount.value} 家 · 当前网络 ${currentNetworkStoreCount.value} 家`
  }
  if (portal.role === 'supplier') return `${currentNetworkStoreCount.value} 家绑定门店`
  return '本店数据'
})
const scopeLabel = computed(() => {
  if (!portal.identity) return '正在校验账号身份…'
  if (portal.identity.onboarding_required) return '企业引导 · 等待绑定门店或供货网络'
  if (portal.role === 'admin') {
    if (activeView.value === 'audit') return '审计日志 · 全量角色与对象'
    if (activeView.value === 'command-invites') return '双邀请码 · 门店 ST / 供货商 SUP'
    if (activeView.value === 'command-network') return `供货网络 · ${boundStoresLabel.value}`
    if (activeView.value === 'command-approvals') return `审批待办 · ${portal.pendingBindingCount} 条待处理`
    return `指挥台总览 · ${boundStoresLabel.value}`
  }
  if (portal.role === 'store') {
    if (activeView.value === 'trace') return `本店溯源 · ${currentStoreLabel.value}`
    if (activeView.value === 'receipt') return `本店签收 · ${currentStoreLabel.value}`
    if (activeView.value === 'store') return `本店口径 · ${currentStoreLabel.value}`
    return `本店概览 · ${currentStoreLabel.value}`
  }
  if (activeView.value === 'audit') return '本网络审计 · 只读'
  if (activeView.value === 'trace') return `供货商溯源 · ${boundStoresLabel.value}`
  if (activeView.value === 'supplier-network' || activeView.value === 'supplier-requests' || activeView.value === 'supplier-bind') {
    return `门店协同 · ${portal.identity?.binding_reviewer_label || '按当前模式审批'}`
  }
  if (activeView.value === 'supplier-orders' || activeView.value === 'supplier-fulfillment') {
    return `接单与配货 · ${boundStoresLabel.value}`
  }
  if (activeView.value === 'supplier-logistics') return `物流与溯源 · ${boundStoresLabel.value}`
  return `供货商概览 · ${boundStoresLabel.value}`
})

const returnTarget = computed(() => {
  const fromQuery = safeFamilyPath(route.query.from)
  if (fromQuery) return fromQuery
  const stored = typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('fsai_supply_return') : ''
  return safeFamilyPath(stored) || '/'
})

const updatedLabel = computed(() => {
  const raw = portal.updatedAt
  if (!raw) return '等待企业数据同步'
  const date = new Date(raw)
  if (Number.isNaN(date.getTime())) return '企业数据已同步'
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())} 更新`
})

function safeFamilyPath(value: unknown): string {
  if (typeof value !== 'string') return ''
  const candidate = value.trim()
  if (!candidate.startsWith('/') || candidate.startsWith('//')) return ''
  if (candidate === '/supply' || candidate.startsWith('/supply?') || candidate.startsWith('/supply/')) return ''
  if (candidate === '/enterprise' || candidate.startsWith('/enterprise?') || candidate.startsWith('/enterprise/')) return ''
  return candidate
}

function rememberReturnPath() {
  const fromQuery = safeFamilyPath(route.query.from)
  if (!fromQuery) return
  try {
    sessionStorage.setItem('fsai_supply_return', fromQuery)
  } catch {
    /* ignore */
  }
}

function viewQuery(view: SupplyPortalView, includeStore = false): Record<string, string | string[]> {
  const query = { ...route.query } as Record<string, string | string[]>
  query.view = view
  delete query.tab
  delete query.status
  if (includeStore && portal.storeId !== 'all') query.store = String(portal.storeId)
  else delete query.store
  return query
}

function resetViewport(): void {
  const active = document.activeElement
  if (active instanceof HTMLElement) active.blur()
  // 双保险：外层页面和内部 .supply-content 可能分别持有滚动位置。
  if (contentRef.value) contentRef.value.scrollTop = 0
  document.documentElement.scrollTop = 0
  document.body.scrollTop = 0
  window.scrollTo({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior })
}

function scheduleViewportReset(): void {
  // 等 v-if 视图和列表数据完成本轮渲染后再回顶，避免高度变化把位置带回中部。
  void nextTick(() => {
    resetViewport()
    window.requestAnimationFrame(() => resetViewport())
  })
}

function goView(view: SupplyPortalView) {
  mobileMenuOpen.value = false
  const roleViews: Record<string, SupplyPortalView[]> = {
    store: ['overview', 'store', 'receipt', 'trace'],
    supplier: [
      'overview',
      'supplier',
      'supplier-orders',
      'supplier-logistics',
      'supplier-network',
      'audit',
    ],
    admin: ['overview', 'command-invites', 'command-network', 'command-approvals', 'audit', 'binding'],
  }
  if (!(roleViews[portal.role] || []).includes(view)) {
    // 同一越权视图连续点击也只提示一次，不再刷屏。
    notifyPermissionOnce()
    return
  }
  portal.setView(view)
  void router.replace({ name: 'supply', query: viewQuery(view) })
  scheduleViewportReset()
}

// 浏览器前进/后退或任何 query 变化也必须回顶；内部滚动容器由 scheduleViewportReset 清零。
watch(
  () => route.query.view,
  () => scheduleViewportReset(),
  { flush: 'post' },
)

function handleContactSaved() {
  portal.requestRefresh()
}

async function logoutSupply() {
  try {
    await ElMessageBox.confirm('退出后需要重新通过对应角色入口登录，是否继续？', '退出企业端', {
      confirmButtonText: '退出登录',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  // 只退出企业会话；C 端张三家庭的登录态完全不受影响。
  try {
    await supplyApi.logout()
  } catch {
    /* 网络异常也继续清理本地企业会话 */
  }
  clearSupplySession()
  portal.clearSession()
  router.replace({ name: 'supply-login' })
}

function refreshPortal() {
  if (refreshing.value) return
  refreshing.value = true
  portal.requestRefresh()
  window.setTimeout(() => {
    refreshing.value = false
  }, 700)
}

function resetDemo() {
  if (!canReset.value) {
    portalTip('当前账号没有演示数据重置权限', 'warning')
    return
  }
  portal.requestReset()
}

async function returnFamily() {
  try {
    await ElMessageBox.confirm(
      '家庭端与企业端账号、Token 与数据完全独立；将前往家庭端登录/演示入口，不会混用当前企业数据。',
      '前往家庭端（独立账号）',
      {
        confirmButtonText: '前往家庭端',
        cancelButtonText: '留在企业版',
        type: 'info',
      },
    )
  } catch {
    return
  }
  const target = returnTarget.value
  // 先完成导航再清理企业 Token，避免企业页面卸载时的轮询 401 把用户又弹回登录页。
  await router.push(target)
  clearSupplySession()
  portal.clearSession()
}

function portalTip(message: string, type: 'success' | 'warning' = 'success') {
  ElMessage({ message, type, duration: 1600 })
}

onMounted(() => {
  rememberReturnPath()
  scheduleViewportReset()
})
</script>

<template>
  <div class="supply-shell">
    <aside class="supply-sidebar">
      <div class="supply-brand">
        <div class="brand-mark" aria-hidden="true">膳</div>
        <div>
          <strong>智膳云供</strong>
          <span>ENTERPRISE SUPPLY</span>
        </div>
        <em class="brand-badge">B端</em>
      </div>

      <div v-if="portal.identity" class="portal-caption">
        <span>企业版独立门户</span>
        <small>{{
          portal.role === 'admin'
            ? '指挥台 · 全局网络与审计'
            : portal.role === 'supplier'
              ? '供货商协同 · 仅绑定网络门店'
              : '门店端 · 仅本店数据'
        }}</small>
      </div>

      <nav class="supply-menu" aria-label="企业版菜单">
        <button
          v-for="item in navItems"
          :key="item.key"
          type="button"
          class="supply-menu-item"
          :class="{ active: activeView === item.key }"
          @click="goView(item.key)"
        >
          <span class="menu-icon"><el-icon><component :is="item.icon" /></el-icon></span>
          <span class="menu-copy">
            <strong>{{ item.label }}</strong>
            <small>{{ item.description }}</small>
          </span>
          <span
            v-if="(item.key === 'command-approvals' || item.key === 'supplier-network') && portal.pendingBindingCount > 0"
            class="menu-pending-badge"
          >{{ portal.pendingBindingCount }}</span>
          <el-icon class="menu-arrow"><ArrowRight /></el-icon>
        </button>
      </nav>

      <div class="sidebar-foot">
        <div class="foot-note">
          <span class="foot-dot" />
          <span>家庭端与企业端账号/数据独立；企业三端按角色、门店ID、供货网络ID隔离</span>
        </div>
        <button type="button" class="family-return secondary-family" @click="returnFamily">
          <el-icon><Back /></el-icon>
          前往家庭端（独立账号）
        </button>
      </div>
    </aside>

    <div class="supply-main">
      <header class="supply-topbar compact-topbar">
        <div class="topbar-row topbar-row-primary">
          <div class="topbar-heading">
            <button type="button" class="mobile-menu-btn" aria-label="打开企业版菜单" @click="mobileMenuOpen = true">
              <el-icon><Menu /></el-icon>
            </button>
            <div class="topbar-title">
              <span class="topbar-kicker">ENTERPRISE SUPPLY PORTAL</span>
              <h1>智膳云供 <em>企业版</em></h1>
            </div>
            <span class="topbar-portal-badge">B端独立门户</span>
          </div>

          <div class="topbar-actions">
            <div class="account-card">
              <UserAvatar
                v-if="portal.identity"
                :avatar="portal.identity.user?.avatar"
                :name="accountName"
                :size="30"
              />
              <span class="identity-lock">
                <el-icon><Lock /></el-icon>
                {{ compactIdentity }}
              </span>
              <span class="account-copy">
                <strong>{{ accountName }}</strong>
                <small>{{ accountScope }}</small>
              </span>
              <button
                v-if="canEditContact"
                type="button"
                class="contact-entry-btn"
                title="个人与联系资料 / 绑定详情"
                @click="portal.openContact()"
              >
                <el-icon><UserFilled /></el-icon>
                资料与绑定
              </button>
              <button v-if="canDemoSwitch" type="button" class="demo-entry-btn" @click="accessOpen = true">
                <el-icon><SwitchButton /></el-icon>
                切换身份
              </button>
              <button
                v-if="portal.role === 'supplier'"
                type="button"
                class="contact-entry-btn"
                title="查看本网络审计日志"
                @click="goView('audit')"
              >
                <el-icon><Document /></el-icon>
                审计
              </button>
              <button type="button" class="logout-btn" @click="logoutSupply">
                退出
              </button>
            </div>
          </div>
        </div>

        <div v-if="portal.identity" class="mobile-account-card">
          <div class="mac-main">
            <UserAvatar
              :avatar="portal.identity.user?.avatar"
              :name="accountName"
              :size="34"
            />
            <div class="mac-role-block">
              <div class="mac-role-line">
                <strong>{{ accountName }}</strong>
                <span class="mac-role-badge">{{ mobileRoleBadge }}</span>
              </div>
              <small>{{ canDemoSwitch ? '企业演示账号' : roleLabel }}</small>
            </div>
            <div class="mac-actions">
              <button v-if="canDemoSwitch" type="button" class="mac-action" @click="accessOpen = true">
                切换身份
              </button>
              <button type="button" class="mac-action mac-more" @click="mobileMenuOpen = true">
                更多
              </button>
            </div>
          </div>
          <div class="mac-scope">
            <span class="mac-scope-text">{{ mobileScopeLine }}</span>
            <button type="button" class="mac-action" :class="{ spinning: refreshing }" @click="refreshPortal">
              刷新
            </button>
            <button type="button" class="mac-action mac-family" @click="returnFamily">
              前往家庭端
            </button>
          </div>
          <p v-if="canDemoSwitch" class="mac-demo-note">
            演示身份 · 正式版按账号与邀请码隔离
          </p>
        </div>

        <div class="topbar-row topbar-row-scope">
          <div class="topbar-scope-inline">
            <span class="live-chip"><i />企业协同在线</span>
            <strong>{{ scopeSummary }}</strong>
            <span class="scope-muted">{{ storeCountLabel }}</span>
            <span class="scope-muted">最后更新 {{ updatedCompactLabel }}</span>
            <span v-if="canDemoSwitch" class="demo-mode-chip">
              <el-icon><Warning /></el-icon>
              演示身份 · 正式版按账号与邀请码隔离
            </span>
          </div>
          <div class="topbar-utility">
            <button type="button" class="utility-btn" :class="{ spinning: refreshing }" @click="refreshPortal">
              <el-icon><Refresh /></el-icon>
              刷新
            </button>
            <button v-if="canReset" type="button" class="utility-btn reset-btn" @click="resetDemo">
              <el-icon><RefreshLeft /></el-icon>
              演示重置
            </button>
            <button type="button" class="utility-btn family-btn" @click="returnFamily">
              <el-icon><Back /></el-icon>
              前往家庭端（独立账号）
            </button>
          </div>
        </div>

        <div class="permission-strip">
          <span><el-icon><Lock /></el-icon>{{ permissionLabel }}</span>
          <button type="button" @click="portal.openContact()">查看绑定详情</button>
        </div>
      </header>

      <main ref="contentRef" class="supply-content">
        <slot />
      </main>
    </div>

    <nav v-if="showStoreMobileNav" class="store-mobile-nav" aria-label="门店端快捷导航">
      <button
        type="button"
        class="store-nav-item"
        :class="{ active: activeView === 'overview' }"
        @click="goView('overview')"
      >
        <el-icon><DataAnalysis /></el-icon>
        <span>本店看板</span>
      </button>
      <button
        type="button"
        class="store-nav-item"
        :class="{ active: activeView === 'receipt' }"
        @click="goView('receipt')"
      >
        <el-icon><Finished /></el-icon>
        <span>订单/签收</span>
      </button>
      <button type="button" class="store-nav-item" @click="portal.openContact()">
        <el-icon><UserFilled /></el-icon>
        <span>绑定详情</span>
      </button>
      <button v-if="canDemoSwitch" type="button" class="store-nav-item" @click="accessOpen = true">
        <el-icon><SwitchButton /></el-icon>
        <span>切换身份</span>
      </button>
      <button type="button" class="store-nav-item" title="前往家庭端（独立账号）" @click="returnFamily">
        <el-icon><Back /></el-icon>
        <span>前往家庭端</span>
      </button>
    </nav>

    <el-drawer v-model="mobileMenuOpen" direction="ltr" size="292px" :with-header="false" class="supply-mobile-drawer">
      <div class="mobile-drawer-inner">
        <div class="mobile-brand">
          <div class="brand-mark">膳</div>
          <div>
            <strong>智膳云供</strong>
            <span>企业版独立门户</span>
          </div>
        </div>
        <nav class="supply-menu" aria-label="企业版移动菜单">
          <button
            v-for="item in navItems"
            :key="item.key"
            type="button"
            class="supply-menu-item"
            :class="{ active: activeView === item.key }"
            @click="goView(item.key)"
          >
            <span class="menu-icon"><el-icon><component :is="item.icon" /></el-icon></span>
            <span class="menu-copy">
              <strong>{{ item.label }}</strong>
              <small>{{ item.description }}</small>
            </span>
            <span
              v-if="(item.key === 'command-approvals' || item.key === 'supplier-network') && portal.pendingBindingCount > 0"
              class="menu-pending-badge"
            >{{ portal.pendingBindingCount }}</span>
          </button>
        </nav>
        <div class="mobile-identity">
          <span class="identity-lock"><el-icon><Lock /></el-icon>{{ identityBadge }}</span>
          <strong>{{ accountName }}</strong>
          <small>{{ accountScope }}</small>
          <button
            v-if="canEditContact"
            type="button"
            class="mobile-contact-btn"
            @click="mobileMenuOpen = false; portal.openContact()"
          >
            <el-icon><UserFilled /></el-icon>
            资料与绑定详情
          </button>
          <button
            v-if="canDemoSwitch"
            type="button"
            class="mobile-demo-switch"
            @click="mobileMenuOpen = false; accessOpen = true"
          >
            <el-icon><SwitchButton /></el-icon>
            切换演示身份
          </button>
          <button
            v-if="portal.role === 'supplier'"
            type="button"
            class="mobile-contact-btn"
            @click="mobileMenuOpen = false; goView('audit')"
          >
            <el-icon><Document /></el-icon>
            本网络审计
          </button>
        </div>
        <button type="button" class="family-return mobile-family-return" @click="returnFamily">
          <el-icon><Back /></el-icon>
          前往家庭端（独立账号）
        </button>
        <button type="button" class="mobile-logout" @click="logoutSupply">退出企业端</button>
      </div>
    </el-drawer>

    <SupplyAccessPanel v-model="accessOpen" :current-role="portal.identity?.role || null" />

    <EnterpriseContactDialog
      v-model="portal.contactOpen"
      :identity="portal.identity"
      @saved="handleContactSaved"
    />
  </div>
</template>

<style scoped>
.supply-shell {
  --supply-deep: #0c2a24;
  --supply-deep-2: #123a30;
  --supply-green: #1f7259;
  --supply-green-bright: #2d9975;
  --supply-mint: #dff6e9;
  --supply-line: #d9e7dc;
  --supply-text: #18352b;
  --supply-muted: #6f8679;
  height: 100vh;
  min-height: 0;
  display: flex;
  overflow: hidden;
  background: linear-gradient(135deg, #f4fbf7 0%, #e9f6ef 55%, #dff2e8 100%);
  color: var(--supply-text);
}

.supply-sidebar {
  position: sticky;
  top: 0;
  z-index: 30;
  width: 252px;
  height: 100vh;
  flex: 0 0 252px;
  padding: 22px 16px 18px;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(circle at 20% 0%, rgba(74, 182, 137, 0.22), transparent 34%),
    linear-gradient(180deg, #0b2c25 0%, #102f27 55%, #0c251f 100%);
  color: #e9fff4;
  box-sizing: border-box;
  overflow: auto;
}

.supply-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 6px;
}

.brand-mark {
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  font-weight: 800;
  color: #0c3127;
  background: linear-gradient(145deg, #c8f7dc, #6be0ad);
  box-shadow: 0 8px 20px rgba(20, 120, 88, 0.25);
}

.supply-brand strong {
  display: block;
  font-size: 17px;
  letter-spacing: 0.06em;
}

.supply-brand span {
  display: block;
  margin-top: 3px;
  font-size: 9px;
  letter-spacing: 0.16em;
  color: rgba(214, 249, 231, 0.8);
}

.brand-badge {
  margin-left: auto;
  padding: 3px 7px;
  border: 1px solid rgba(119, 238, 187, 0.36);
  border-radius: 6px;
  font-size: 10px;
  font-style: normal;
  color: #89f0c0;
  background: rgba(53, 170, 125, 0.16);
}

.portal-caption {
  margin: 26px 6px 12px;
  padding-top: 16px;
  border-top: 1px solid rgba(193, 236, 218, 0.13);
}

.portal-caption span {
  display: block;
  color: rgba(232, 255, 244, 0.82);
  font-size: 12px;
  font-weight: 650;
}

.portal-caption small {
  display: block;
  margin-top: 5px;
  color: rgba(205, 240, 222, 0.78);
  font-size: 10px;
  line-height: 1.5;
}

.supply-menu {
  display: grid;
  gap: 6px;
  margin-top: 8px;
}

.supply-menu-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 10px;
  border: 1px solid transparent;
  border-radius: 12px;
  background: transparent;
  color: rgba(224, 249, 237, 0.74);
  text-align: left;
  cursor: pointer;
  transition: 0.18s ease;
}

.supply-menu-item:hover {
  background: rgba(255, 255, 255, 0.06);
  color: #f4fff9;
}

.supply-menu-item.active {
  border-color: rgba(115, 235, 180, 0.22);
  background: linear-gradient(90deg, rgba(48, 154, 113, 0.36), rgba(36, 122, 91, 0.12));
  color: #ffffff;
  box-shadow: inset 3px 0 0 #65e0ac;
}

.menu-icon {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: rgba(172, 255, 214, 0.09);
  color: #85e8b7;
}

.supply-menu-item.active .menu-icon {
  background: rgba(114, 236, 177, 0.18);
  color: #9df5c9;
}

.menu-copy {
  min-width: 0;
  display: grid;
  gap: 3px;
}

.menu-copy strong {
  font-size: 13px;
  font-weight: 650;
}

.menu-copy small {
  font-size: 9px;
  color: rgba(208, 241, 224, 0.7);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.supply-menu-item.active .menu-copy small {
  color: rgba(216, 250, 233, 0.62);
}

.menu-pending-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  margin-left: auto;
  padding: 0 6px;
  border-radius: 999px;
  background: #f0b45c;
  color: #203a2d;
  font-size: 10px;
  font-weight: 800;
  line-height: 1;
  box-shadow: 0 4px 12px rgba(240, 180, 92, 0.28);
}

.menu-pending-badge + .menu-arrow {
  margin-left: 4px;
}

.menu-arrow {
  margin-left: auto;
  font-size: 12px;
  opacity: 0;
  transform: translateX(-4px);
  transition: 0.18s ease;
}

.supply-menu-item:hover .menu-arrow,
.supply-menu-item.active .menu-arrow {
  opacity: 0.7;
  transform: translateX(0);
}

.sidebar-foot {
  margin-top: auto;
  padding-top: 18px;
}

.foot-note {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 6px 10px;
  font-size: 9px;
  color: rgba(214, 247, 230, 0.76);
}

.foot-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #6be4b1;
  box-shadow: 0 0 8px rgba(94, 234, 174, 0.8);
}

.family-return {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 10px;
  border: 1px solid rgba(193, 240, 218, 0.16);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.045);
  color: rgba(230, 255, 243, 0.76);
  font-size: 12px;
  cursor: pointer;
  transition: 0.18s ease;
}

.family-return:hover {
  border-color: rgba(134, 239, 188, 0.32);
  color: #fff;
  background: rgba(255, 255, 255, 0.08);
}

.supply-main {
  min-width: 0;
  height: 100vh;
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.supply-topbar {
  position: relative;
  top: auto;
  z-index: 40;
  flex: 0 0 auto;
  padding: 18px 26px 16px;
  border-bottom: 1px solid rgba(41, 105, 76, 0.13);
  background: rgba(247, 251, 247, 0.94);
  box-shadow: 0 8px 26px rgba(43, 91, 67, 0.045);
  backdrop-filter: blur(12px);
  overflow: visible;
}

.topbar-heading {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.topbar-kicker {
  display: block;
  margin-bottom: 5px;
  color: #799589;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.topbar-heading h1 {
  margin: 0;
  color: #14392b;
  font-size: 24px;
  line-height: 1.2;
  letter-spacing: 0.01em;
}

.topbar-heading h1 em {
  margin-left: 6px;
  padding: 3px 8px;
  border-radius: 6px;
  background: #dff5e7;
  color: #247d5c;
  font-size: 11px;
  font-style: normal;
  font-weight: 700;
  vertical-align: 3px;
}

.topbar-heading p {
  margin: 6px 0 0;
  max-width: 760px;
  color: #70867a;
  font-size: 11px;
  line-height: 1.65;
}

.topbar-actions {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}

.account-card {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 6px 7px 6px 6px;
  border: 1px solid #cfe1d4;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 5px 16px rgba(44, 91, 68, 0.08);
}

/* 手机专用账户卡与门店端底部导航；桌面端保持原有顶部账户卡。 */
.mobile-account-card {
  display: none;
}

.store-mobile-nav {
  display: none;
}

.identity-lock {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 9px;
  border-radius: 8px;
  color: #0f513b;
  background: #dff6e9;
  font-size: 9.5px;
  font-weight: 800;
  white-space: nowrap;
}

.account-copy {
  display: grid;
  gap: 2px;
  min-width: 110px;
}

.account-copy strong {
  color: #173f2f;
  font-size: 11px;
  font-weight: 700;
}

.account-copy small {
  color: #70887a;
  font-size: 8px;
}

.contact-entry-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 5px 7px;
  border: 1px solid #c8ddcf;
  border-radius: 7px;
  color: #376b54;
  background: #f7fcf9;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.contact-entry-btn:hover {
  border-color: #8ec9ab;
  background: #eefaf3;
}

.mobile-contact-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 7px;
  padding: 6px 9px;
  border: 1px solid rgba(162, 208, 186, 0.9);
  border-radius: 8px;
  color: #2e6b51;
  background: rgba(241, 252, 246, 0.9);
  font-size: 10px;
  font-weight: 700;
}

.demo-entry-btn,
.logout-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 5px 7px;
  border: 1px solid #b9ddc9;
  border-radius: 7px;
  color: #1b6a4e;
  background: #f0fbf5;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
  cursor: pointer;
}

.logout-btn {
  border-color: #d5e3da;
  color: #5f7a6b;
  background: #f7fbf8;
}

.demo-entry-btn:hover {
  border-color: #7fc5a3;
  background: #e7f8ef;
}

.logout-btn:hover {
  border-color: #a9cbb8;
  color: #205e44;
}

.bound-stores-chip {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 196px;
  max-width: 300px;
  padding: 7px 11px;
  border: 1px solid #cfe4d7;
  border-radius: 12px;
  background: linear-gradient(150deg, #ffffff, #eef8f1);
  box-shadow: 0 6px 16px rgba(44, 91, 68, 0.08);
}

.bound-chip-label {
  display: flex;
  align-items: center;
  gap: 4px;
  color: #7b9486;
  font-size: 8px;
  font-weight: 700;
}

.bound-stores-chip strong {
  overflow: hidden;
  color: #1e513d;
  font-size: 10px;
  font-weight: 750;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bound-stores-chip small {
  color: #97a99e;
  font-size: 8px;
}

.topbar-utility {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
}

.utility-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 7px 10px;
  border: 1px solid #d4e4d8;
  border-radius: 8px;
  background: #fff;
  color: #537565;
  font-size: 10px;
  font-weight: 600;
  cursor: pointer;
  transition: 0.18s ease;
}

.utility-btn:hover {
  border-color: #a9c9b4;
  color: #1c6b51;
  background: #f5fbf6;
}

.utility-btn:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.utility-btn.spinning .el-icon {
  animation: supply-spin 0.7s linear infinite;
}

.reset-btn {
  color: #98733e;
  border-color: #eadbc1;
  background: #fffaf0;
}

.family-btn {
  color: #1c6b51;
  border-color: #bcd9c6;
  background: #f2fbf5;
}

.topbar-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 9px;
  color: #9aaca0;
  font-size: 9px;
}

.live-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border-radius: 999px;
  background: #e7f7ed;
  color: #2c8b65;
}

.live-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #42c98d;
  box-shadow: 0 0 0 3px rgba(66, 201, 141, 0.16);
}

.demo-mode-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border: 1px solid #ead8ab;
  border-radius: 999px;
  color: #74581f;
  background: #fff9e9;
  font-weight: 650;
}

.scope-chip-top {
  padding: 2px 7px;
  border: 1px solid #e0ebe4;
  border-radius: 999px;
  background: #f7fbf8;
  color: #718b7d;
}

.supply-content {
  width: 100%;
  max-width: 1660px;
  flex: 1 1 auto;
  min-height: 0;
  margin: 0 auto;
  padding: 20px 26px 34px;
  box-sizing: border-box;
  overflow-x: hidden;
  overflow-y: auto;
  overscroll-behavior: contain;
  scroll-behavior: auto;
  scrollbar-gutter: stable;
}

.supply-content::-webkit-scrollbar {
  width: 8px;
}

.supply-content::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: #bfd5c8;
  background-clip: padding-box;
}

.supply-content::-webkit-scrollbar-track {
  background: transparent;
}

.mobile-menu-btn {
  display: none;
  width: 36px;
  height: 36px;
  flex: 0 0 36px;
  border: 1px solid #cee1d5;
  border-radius: 9px;
  background: #fff;
  color: #226c52;
  cursor: pointer;
}

.mobile-drawer-inner {
  min-height: 100%;
  padding: 22px 14px;
  background: #0c2a24;
  color: #e9fff4;
}

.mobile-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 8px 22px;
}

.mobile-brand strong {
  display: block;
  font-size: 17px;
}

.mobile-brand span {
  display: block;
  margin-top: 3px;
  color: rgba(202, 240, 221, 0.5);
  font-size: 10px;
}

.mobile-family-return {
  margin-top: 20px;
}

@keyframes supply-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1100px) {
  .supply-sidebar {
    width: 226px;
    flex-basis: 226px;
  }

  .supply-topbar {
    padding: 16px 20px 14px;
  }

  .supply-content {
    padding: 18px 20px 28px;
  }

  .topbar-utility {
    margin-left: 0;
  }
}

@media (max-width: 980px) {
  .supply-sidebar {
    display: none;
  }

  .mobile-menu-btn {
    display: grid;
    place-items: center;
  }

  .supply-topbar {
    position: relative;
  }

  .topbar-heading h1 {
    font-size: 21px;
  }

  .topbar-actions {
    align-items: flex-start;
  }

  .topbar-utility {
    width: 100%;
  }
}

/* 企业版顶部：双行 sticky，权限说明压缩为一条轻量横条。 */
.compact-topbar {
  position: sticky;
  top: 0;
  padding: 10px 24px 0;
}

.topbar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.topbar-row-primary {
  min-height: 48px;
}

.topbar-heading {
  align-items: center;
  min-width: 0;
}

.topbar-title {
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}

.topbar-title .topbar-kicker {
  margin: 0;
  font-size: 8px;
  white-space: nowrap;
}

.topbar-title h1 {
  font-size: 20px;
  white-space: nowrap;
}

.topbar-title h1 em {
  font-size: 10px;
  padding: 2px 6px;
  vertical-align: 2px;
}

.topbar-portal-badge {
  margin-left: 4px;
  padding: 3px 8px;
  border: 1px solid #d5e7db;
  border-radius: 999px;
  color: #6b8b7b;
  background: #f4faf6;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}

.topbar-row-primary .topbar-actions {
  margin: 0;
  align-items: center;
}

.topbar-row-primary .account-card {
  padding: 4px 5px;
  gap: 7px;
  box-shadow: none;
}

.topbar-row-primary .account-copy {
  min-width: 0;
}

.topbar-row-primary .account-copy small {
  display: none;
}

.topbar-row-scope {
  min-height: 34px;
  margin-top: 3px;
  padding-top: 5px;
  border-top: 1px dashed #e2ede6;
}

.topbar-scope-inline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
  color: #496b59;
  font-size: 10.5px;
}

.topbar-scope-inline > strong {
  color: #174d37;
  font-size: 11px;
  font-weight: 750;
}

.topbar-scope-inline .scope-muted {
  color: #8a9f92;
  font-size: 9.5px;
}

.topbar-scope-inline .demo-mode-chip {
  font-size: 9px;
}

.topbar-row-scope .topbar-utility {
  flex-wrap: nowrap;
}

.topbar-row-scope .utility-btn {
  padding: 5px 8px;
  font-size: 9.5px;
  white-space: nowrap;
}

.permission-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 26px;
  margin-top: 4px;
  padding: 3px 0;
  border-top: 1px solid #e7f0e9;
  color: #8a9d91;
  font-size: 9px;
}

.permission-strip > span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.permission-strip button {
  border: 0;
  padding: 0;
  color: #2c7c5c;
  background: transparent;
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.secondary-family {
  border-color: rgba(176, 220, 198, 0.12);
  background: transparent;
  color: rgba(218, 244, 230, 0.62);
  font-size: 10px;
}

@media (max-width: 1100px) {
  .topbar-scope-inline .scope-muted {
    display: none;
  }

  .topbar-title .topbar-kicker,
  .topbar-portal-badge {
    display: none;
  }
}

@media (max-width: 820px) {
  .topbar-row {
    flex-wrap: wrap;
    gap: 8px;
  }

  .topbar-row-primary .topbar-actions {
    width: 100%;
  }

  .topbar-row-primary .account-card {
    width: 100%;
  }

  .topbar-row-scope {
    align-items: flex-start;
    flex-direction: column;
  }

  .topbar-row-scope .topbar-utility {
    width: 100%;
  }

  .permission-strip {
    align-items: flex-start;
  }
}

@media (max-width: 620px) {
  .supply-topbar {
    padding: 14px 14px 12px;
  }

  .compact-topbar {
    padding: 8px 12px 0;
  }

  .topbar-scope-inline {
    gap: 5px;
  }

  .topbar-scope-inline .live-chip {
    display: none;
  }

  .topbar-row-scope .topbar-utility {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 5px;
  }

  .topbar-row-scope .utility-btn {
    justify-content: center;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .permission-strip > span {
    max-width: 78%;
    line-height: 1.45;
  }

  .supply-content {
    padding: 12px 12px 24px;
  }

  .topbar-heading h1 {
    font-size: 19px;
  }

  .topbar-heading p {
    font-size: 10px;
  }

  .topbar-kicker {
    font-size: 8px;
    letter-spacing: 0.08em;
  }

  .account-card {
    width: 100%;
    flex-wrap: wrap;
  }

  .account-copy {
    min-width: 0;
    flex: 1;
  }

  .bound-stores-chip {
    width: 100%;
    max-width: none;
  }

  .topbar-utility {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .utility-btn {
    justify-content: center;
    white-space: nowrap;
  }

  .topbar-meta {
    flex-wrap: wrap;
  }
}

@media (max-width: 768px) {
  .supply-topbar {
    padding: calc(8px + env(safe-area-inset-top)) 12px 0;
  }

  .topbar-row-primary {
    min-height: 44px;
    flex-wrap: nowrap;
    align-items: center;
    gap: 6px;
  }

  .topbar-heading {
    flex: 1 1 auto;
    min-width: 0;
    gap: 6px;
  }

  .topbar-title {
    min-width: 0;
  }

  .topbar-title h1 {
    overflow: hidden;
    font-size: 17px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .topbar-title h1 em {
    padding: 2px 5px;
    font-size: 9px;
    vertical-align: 1px;
  }

  /* 桌面账户卡在手机端隐藏，换成两行不挤压的专用卡。 */
  .topbar-row-primary .topbar-actions {
    display: none;
  }

  .mobile-account-card {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
    margin: 7px 0 2px;
    padding: 8px;
    border: 1px solid #d4e5da;
    border-radius: 11px;
    background: #fff;
    box-shadow: 0 4px 14px rgba(35, 82, 59, 0.06);
  }

  .mac-main,
  .mac-scope {
    display: flex;
    align-items: center;
    gap: 7px;
    min-width: 0;
  }

  .mac-role-block {
    display: flex;
    flex: 1 1 auto;
    flex-direction: column;
    gap: 1px;
    min-width: 0;
  }

  .mac-role-line {
    display: flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    flex-wrap: nowrap;
  }

  .mac-role-line strong {
    overflow: hidden;
    color: #173f2f;
    font-size: 13px;
    font-weight: 800;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mac-role-block small {
    overflow: hidden;
    color: #7b9184;
    font-size: 9px;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mac-role-badge {
    flex: 0 0 auto;
    padding: 2px 5px;
    border-radius: 999px;
    color: #1d6e52;
    background: #e3f6ec;
    font-size: 8.5px;
    font-weight: 750;
    white-space: nowrap;
  }

  .mac-actions {
    display: flex;
    flex: 0 0 auto;
    align-items: center;
    gap: 4px;
  }

  .mac-action {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 32px;
    padding: 4px 7px;
    border: 1px solid #cfe2d6;
    border-radius: 7px;
    color: #2e6b51;
    background: #f6fcf8;
    font-size: 9.5px;
    font-weight: 700;
    white-space: nowrap;
    cursor: pointer;
  }

  .mac-action.spinning {
    opacity: 0.6;
  }

  .mac-more {
    color: #496b59;
  }

  .mac-scope {
    padding-top: 6px;
    border-top: 1px dashed #e4eee8;
  }

  .mac-scope-text {
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
    color: #4e6c5c;
    font-size: 10px;
    font-weight: 650;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .mac-family {
    border-color: #b8dbc8;
    color: #1c6b51;
    background: #eefaf3;
  }

  .mac-demo-note {
    margin: 0;
    color: #8a9e92;
    font-size: 8.5px;
    line-height: 1.4;
  }

  .topbar-row-scope {
    display: none;
  }

  .permission-strip {
    flex-wrap: wrap;
    align-items: flex-start;
    gap: 2px 8px;
    min-height: 0;
    margin-top: 5px;
    padding: 4px 0 2px;
    font-size: 9px;
    line-height: 1.45;
  }

  .permission-strip > span {
    flex: 1 1 100%;
    max-width: 100%;
    min-width: 0;
  }

  .permission-strip button {
    margin-left: auto;
    padding: 1px 0;
    font-size: 9px;
  }

  .supply-content {
    padding: 10px 12px calc(84px + env(safe-area-inset-bottom));
  }

  .store-mobile-nav {
    position: fixed;
    right: 0;
    bottom: 0;
    left: 0;
    z-index: 65;
    display: flex;
    align-items: stretch;
    justify-content: space-around;
    gap: 2px;
    padding: 6px 4px calc(6px + env(safe-area-inset-bottom));
    border-top: 1px solid #d7e7dd;
    background: rgba(255, 255, 255, 0.97);
    box-shadow: 0 -8px 24px rgba(26, 61, 44, 0.08);
    backdrop-filter: blur(10px);
  }

  .store-nav-item {
    display: flex;
    flex: 1 1 0;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 2px;
    min-width: 0;
    min-height: 44px;
    padding: 3px 1px;
    border: 0;
    border-radius: 8px;
    color: #71887a;
    background: transparent;
    font-size: 9.5px;
    line-height: 1.2;
    white-space: nowrap;
    cursor: pointer;
  }

  .store-nav-item .el-icon {
    font-size: 17px;
  }

  .store-nav-item span {
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .store-nav-item.active {
    color: #176b50;
    background: #e9f8ef;
    font-weight: 800;
  }
}
</style>

<style>
.supply-mobile-drawer .el-drawer__body {
  padding: 0;
  background: #0c2a24;
}

.mobile-identity {
  display: grid;
  gap: 4px;
  margin: 12px 8px;
  padding: 12px;
  border: 1px solid rgba(151, 235, 196, 0.2);
  border-radius: 11px;
  color: #eafff4;
  background: rgba(255, 255, 255, 0.06);
}

.mobile-identity .identity-lock {
  width: fit-content;
  color: #083d2c;
}

.mobile-identity strong {
  font-size: 13px;
}

.mobile-identity small {
  color: #b9dcca;
  font-size: 10px;
}

.mobile-demo-switch {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  width: fit-content;
  margin-top: 5px;
  padding: 5px 8px;
  border: 1px solid rgba(153, 236, 190, 0.3);
  border-radius: 7px;
  color: #b9f6d4;
  background: rgba(117, 230, 168, 0.1);
  font-size: 9px;
  font-weight: 700;
  cursor: pointer;
}

.mobile-logout {
  width: calc(100% - 16px);
  margin: 0 8px 14px;
  padding: 9px;
  border: 1px solid rgba(183, 231, 207, 0.26);
  border-radius: 8px;
  color: #dcf8e9;
  background: rgba(255, 255, 255, 0.07);
  font-size: 10px;
  cursor: pointer;
}

/* ------------------------------------------------------------------
   B 端统一工作台皮肤：深玉绿侧栏 + 清透浅绿玻璃工作区
   仅作用于企业版 .supply-shell，不触达 C 端暖杏、健康画像与 3D 厨房。
------------------------------------------------------------------ */
.supply-shell {
  --b-workspace: linear-gradient(135deg, #f4fbf7 0%, #e9f6ef 55%, #dff2e8 100%);
  --b-glass: rgba(255, 255, 255, 0.84);
  --b-glass-line: rgba(45, 150, 110, 0.18);
  --b-glass-shadow: 0 10px 28px rgba(15, 100, 70, 0.08);
  background: #e9f6ef;
}

.supply-shell .supply-main {
  background:
    radial-gradient(ellipse 640px 380px at 6% -6%, rgba(123, 231, 179, 0.2), transparent 64%),
    radial-gradient(ellipse 560px 320px at 102% 8%, rgba(61, 184, 133, 0.12), transparent 62%),
    var(--b-workspace);
}

.supply-shell .supply-content {
  background: transparent;
  overflow-x: auto;
}

.supply-shell .supply-sidebar {
  border-right: 1px solid rgba(142, 238, 190, 0.13);
  background:
    radial-gradient(circle at 18% -6%, rgba(123, 242, 187, 0.26), transparent 38%),
    radial-gradient(circle at 94% 42%, rgba(45, 150, 110, 0.18), transparent 42%),
    linear-gradient(180deg, #092e25 0%, #0f3d31 48%, #092a22 100%);
  box-shadow: 18px 0 44px rgba(9, 56, 42, 0.12);
}

.supply-shell .supply-menu-item {
  border-radius: 13px;
  color: rgba(232, 255, 243, 0.8);
}

.supply-shell .supply-menu-item:hover {
  background: rgba(255, 255, 255, 0.095);
  color: #ffffff;
}

.supply-shell .supply-menu-item.active {
  border-color: rgba(198, 255, 224, 0.56);
  background: linear-gradient(135deg, #d5fbe5 0%, #9ceec2 52%, #72dfae 100%);
  color: #073a2a;
  box-shadow:
    0 10px 24px rgba(2, 43, 31, 0.24),
    inset 0 0 0 1px rgba(255, 255, 255, 0.42);
}

.supply-shell .supply-menu-item.active .menu-icon {
  background: rgba(255, 255, 255, 0.58);
  color: #0b5f44;
  box-shadow: inset 0 0 0 1px rgba(25, 121, 85, 0.12);
}

.supply-shell .supply-menu-item.active .menu-copy strong {
  color: #073a2a;
  font-weight: 760;
}

.supply-shell .supply-menu-item.active .menu-copy small {
  color: #23684f;
}

.supply-shell .supply-menu-item.active .menu-arrow {
  color: #0a5f44;
  opacity: 0.9;
}

.supply-shell .menu-copy strong {
  font-weight: 690;
  letter-spacing: 0.01em;
}

.supply-shell .family-return {
  border-color: rgba(164, 242, 202, 0.28);
  background: rgba(4, 35, 27, 0.3);
  color: rgba(235, 255, 245, 0.88);
}

.supply-shell .family-return:hover {
  border-color: rgba(178, 249, 212, 0.5);
  background: rgba(120, 231, 171, 0.12);
}

.supply-shell .supply-topbar {
  border-bottom-color: rgba(45, 150, 110, 0.16);
  background: rgba(255, 255, 255, 0.78);
  box-shadow: 0 8px 28px rgba(15, 100, 70, 0.055);
  backdrop-filter: blur(18px) saturate(1.06);
}

.supply-shell .account-card {
  border-color: var(--b-glass-line);
  background: rgba(255, 255, 255, 0.78);
  box-shadow: 0 8px 22px rgba(15, 100, 70, 0.07);
  backdrop-filter: blur(14px);
}

.supply-shell .utility-btn,
.supply-shell .contact-entry-btn,
.supply-shell .demo-entry-btn {
  border-color: rgba(45, 150, 110, 0.22);
  background: rgba(255, 255, 255, 0.76);
  color: #27644c;
}

.supply-shell .utility-btn:hover,
.supply-shell .contact-entry-btn:hover,
.supply-shell .demo-entry-btn:hover {
  border-color: rgba(32, 143, 101, 0.42);
  background: rgba(238, 251, 243, 0.95);
  color: #125d43;
}

.supply-shell .supply-content :is(
    .command-card,
    .invite-card,
    .network-card,
    .assign-card,
    .approval-card,
    .audit-card,
    .filter-card,
    .rule-card,
    .progress-card,
    .recent-card,
    .request-form-card,
    .request-locked-card,
    .request-board,
    .receipt-board,
    .recent-received,
    .supply-group,
    .batch-card,
    .join-card,
    .apply-panel,
    .bind-card,
    .guide-card,
    .panel-card,
    .application-card,
    .batch-receipt-card,
    .logistics-card,
    .scope-explainer,
    .supplier-network-strip
  ) {
  border: 1px solid var(--b-glass-line);
  border-radius: 18px;
  background: var(--b-glass);
  box-shadow: var(--b-glass-shadow);
  backdrop-filter: blur(16px) saturate(1.04);
  -webkit-backdrop-filter: blur(16px) saturate(1.04);
}

.supply-shell .supply-content .supply-group.supply-group {
  border: 1px solid var(--b-glass-line);
  box-shadow: var(--b-glass-shadow);
}

.supply-shell .supply-content .supply-group.is-shortage {
  border-left: 3px solid #c77b43;
}

.supply-shell .supply-content .supply-group.is-urgent .group-head {
  background: linear-gradient(100deg, rgba(255, 250, 240, 0.8), rgba(255, 255, 255, 0.34));
}

.supply-shell .supply-content :is(.card-head h2, .card-head h3, .card-head strong) {
  color: #154b36;
}

.supply-shell .supply-content .card-kicker {
  color: #4f8b6d;
}

.supply-shell .supply-content :is(.panel-head h2, .panel-intro h2) {
  color: #123f2d;
  letter-spacing: -0.01em;
}

.supply-shell .el-button {
  border-radius: 9px;
  font-weight: 650;
}

.supply-shell .el-button--primary:not(.is-plain):not(.is-text) {
  border-color: rgba(13, 92, 66, 0.2);
  background: linear-gradient(135deg, #0d513c 0%, #1b8a62 55%, #27b47f 100%);
  color: #ffffff;
  box-shadow: 0 6px 16px rgba(11, 90, 61, 0.18);
}

.supply-shell .el-button--primary:not(.is-plain):not(.is-text):hover {
  border-color: rgba(13, 92, 66, 0.28);
  background: linear-gradient(135deg, #0a4533 0%, #178058 55%, #23a975 100%);
  box-shadow: 0 8px 20px rgba(11, 90, 61, 0.24);
}

.supply-shell .el-button--primary.is-plain {
  border-color: rgba(45, 150, 110, 0.32);
  background: rgba(235, 250, 242, 0.9);
  color: #17664b;
}

.supply-shell .el-button--default:not(.is-text) {
  border-color: rgba(45, 150, 110, 0.24);
  background: rgba(255, 255, 255, 0.78);
  color: #1d5f47;
}

.supply-shell .el-button--default:not(.is-text):hover {
  border-color: rgba(32, 143, 101, 0.42);
  background: rgba(240, 252, 245, 0.96);
  color: #125d43;
}

.supply-shell .el-button--danger:not(.is-text) {
  border-color: rgba(190, 86, 72, 0.48);
  background: rgba(255, 255, 255, 0.78);
  color: #b24639;
  box-shadow: none;
}

.supply-shell .el-button--danger:not(.is-text):hover {
  border-color: #bf5d4f;
  background: #fff3f0;
  color: #9d382d;
}

.supply-shell .el-table {
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: rgba(255, 255, 255, 0.66);
  --el-table-header-bg-color: #edf8f1;
  --el-table-header-text-color: #2f6049;
  --el-table-text-color: #315b47;
  --el-table-border-color: rgba(45, 150, 110, 0.12);
  --el-table-row-hover-bg-color: #f1faf5;
  border-radius: 14px;
  overflow: hidden;
}

.supply-shell .el-table th.el-table__cell {
  height: 40px;
  background: #edf8f1;
  color: #2f6049;
  font-size: 10px;
  font-weight: 720;
}

.supply-shell .el-table td.el-table__cell {
  height: 44px;
  border-bottom-color: rgba(45, 150, 110, 0.1);
  font-size: 10.5px;
}

.supply-shell .el-table .cell {
  line-height: 1.45;
}

.supply-shell .el-table__body-wrapper,
.supply-shell .el-table__header-wrapper {
  overflow-x: auto;
}

.supply-shell .el-table table {
  min-width: 100%;
}

.supply-shell .supply-content .request-thead {
  background: linear-gradient(90deg, #eaf7f0, #f5fbf8);
  color: #3f6d57;
}

.supply-shell .supply-content :is(.audit-head, .audit-row) {
  padding: 10px 12px;
  min-height: 42px;
}

.supply-shell .supply-content .audit-head {
  background: linear-gradient(90deg, #edf8f1, #f7fcfa);
  color: #2f6049;
  font-size: 9.5px;
  font-weight: 720;
}

.supply-shell .supply-content .audit-row b {
  font-size: 9.5px;
}

.supply-shell .supply-content .audit-row small {
  font-size: 8px;
}

.supply-shell .supply-content :is(.status-pill, .status-chip, .result-tag, .stock-pill) {
  border: 1px solid rgba(45, 150, 110, 0.12);
  font-weight: 680;
}

.supply-shell .supply-content .hero-meta span:first-child {
  padding: 4px 9px;
  border: 1px solid rgba(184, 255, 218, 0.28);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
  color: #effff7;
  font-weight: 650;
}

@media (max-width: 1100px) {
  .supply-shell .supply-content {
    padding: 18px 20px 30px;
  }
}

@media (max-width: 760px) {
  .supply-shell .supply-content :is(
      .command-card,
      .invite-card,
      .network-card,
      .assign-card,
      .approval-card,
      .audit-card,
      .filter-card,
      .rule-card,
      .progress-card,
      .recent-card,
      .request-form-card,
      .request-locked-card,
      .request-board,
      .receipt-board,
      .recent-received,
      .supply-group,
      .batch-card,
      .join-card,
      .apply-panel,
      .bind-card,
      .guide-card,
      .panel-card,
      .application-card,
      .batch-receipt-card,
      .logistics-card,
      .scope-explainer,
      .supplier-network-strip
    ) {
    border-radius: 15px;
  }
}

</style>

