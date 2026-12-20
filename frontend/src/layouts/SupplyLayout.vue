<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useSupplyPortalStore, type SupplyPortalView } from '@/stores/supplyPortal'

interface PortalNavItem {
  key: SupplyPortalView
  label: string
  short: string
  icon: string
  description: string
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const portal = useSupplyPortalStore()

const mobileMenuOpen = ref(false)
const storeMenuOpen = ref(false)
const storePickerRef = ref<HTMLElement | null>(null)
const refreshing = ref(false)

const SUPPLIER_NAV: PortalNavItem[] = [
  {
    key: 'overview',
    label: '企业概览',
    short: '概览',
    icon: 'DataAnalysis',
    description: '绑定门店 KPI、洞察与协同状态',
  },
  {
    key: 'supplier',
    label: '供货商配货',
    short: '配货',
    icon: 'Van',
    description: '汇总需求、缺口与一键发货',
  },
  {
    key: 'trace',
    label: '批次溯源',
    short: '溯源',
    icon: 'Box',
    description: '全部绑定门店的批次与食安链路',
  },
  {
    key: 'binding',
    label: '门店绑定管理',
    short: '绑定',
    icon: 'Connection',
    description: '邀请码、有效期与已绑定门店',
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
    description: '在途批次、到货验收与本店进度',
  },
  {
    key: 'trace',
    label: '本店溯源',
    short: '溯源',
    icon: 'Box',
    description: '只看本店签收/在途批次',
  },
]

const navItems = computed<PortalNavItem[]>(() =>
  portal.role === 'supplier' ? SUPPLIER_NAV : STORE_NAV,
)

const activeView = computed<SupplyPortalView>(() => {
  const raw = String(route.query.view || '')
  if (
    raw === 'store' ||
    raw === 'supplier' ||
    raw === 'trace' ||
    raw === 'receipt' ||
    raw === 'binding'
  ) {
    return raw
  }
  return 'overview'
})

const canReset = computed(() => auth.isDemoAccount || auth.user?.role === 'admin')
const currentStoreLabel = computed(() => {
  if (portal.storeId === 'all') return '全部门店'
  return portal.storeOptions.find((store) => store.id === portal.storeId)?.name || '选择门店'
})
const currentStoreCode = computed(() => {
  if (portal.storeId === 'all') return '跨门店汇总'
  const store = portal.storeOptions.find((item) => item.id === portal.storeId)
  return store ? `${store.code} · ${store.manager}` : '企业版门店'
})
const boundStoresLabel = computed(() => {
  const names = portal.scope?.bound_store_names?.length
    ? portal.scope.bound_store_names
    : portal.storeOptions.map((store) => store.name)
  return names.length ? names.join(' / ') : '暂无绑定门店'
})
const storeCountLabel = computed(() =>
  portal.role === 'supplier' ? `${portal.scope?.bound_store_count ?? 0} 家绑定门店` : '本店数据',
)
const scopeLabel = computed(() => {
  if (portal.role === 'store') {
    if (activeView.value === 'trace') return `本店溯源 · ${currentStoreLabel.value}`
    if (activeView.value === 'receipt') return `本店签收 · ${currentStoreLabel.value}`
    if (activeView.value === 'store') return `本店口径 · ${currentStoreLabel.value}`
    return `本店概览 · ${currentStoreLabel.value}`
  }
  if (activeView.value === 'trace') return `绑定门店批次 · ${boundStoresLabel.value}`
  if (activeView.value === 'binding') return `企业协同 · ${boundStoresLabel.value}`
  if (activeView.value === 'supplier') return `供货商口径 · ${boundStoresLabel.value}`
  return `企业概览 · ${boundStoresLabel.value}`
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
  if (includeStore && portal.storeId !== 'all') query.store = String(portal.storeId)
  else delete query.store
  return query
}

function goView(view: SupplyPortalView) {
  mobileMenuOpen.value = false
  storeMenuOpen.value = false
  if ((view === 'store' || view === 'receipt') && portal.role !== 'store') {
    portalTip('请先切换到超市端演示身份', 'warning')
    return
  }
  if ((view === 'supplier' || view === 'binding') && portal.role !== 'supplier') {
    portalTip('请先切换到供货商端演示身份', 'warning')
    return
  }
  if (portal.role === 'store' && portal.storeId === 'all') {
    const firstStore = portal.storeOptions[0]?.id
    if (firstStore) portal.setStore(firstStore)
  }
  portal.setView(view)

  router.replace({
    name: 'supply',
    query: viewQuery(view, portal.role === 'store'),
  })

  window.setTimeout(() => {
    if (view === 'overview') {
      window.scrollTo({ top: 0, behavior: 'smooth' })
      return
    }
    const selectors: Record<string, string> = {
      store: '#supply-store-workspace',
      supplier: '#supply-supplier-workspace',
      trace: '#supply-trace-workspace',
      receipt: '#supply-receipt-workspace',
      binding: '#supply-binding-workspace',
    }
    const element = document.querySelector(selectors[view]) as HTMLElement | null
    element?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, 220)
}

function switchRole(next: 'store' | 'supplier') {
  if (portal.role === next) return
  portal.setRole(next)
  portalTip(next === 'store' ? '演示身份：超市端 · 数据仅限本店' : '演示身份：供货商端 · 仅限绑定门店')
  const current = activeView.value
  const target: SupplyPortalView =
    current === 'overview' || current === 'trace'
      ? current
      : next === 'store'
        ? 'store'
        : 'supplier'
  if (next === 'store' && portal.storeId === 'all') {
    const firstStore = portal.storeOptions[0]?.id
    if (firstStore) portal.setStore(firstStore)
  }
  router.replace({
    name: 'supply',
    query: viewQuery(target, next === 'store'),
  })
}

function switchStore(value: number | 'all') {
  if (portal.role !== 'store') return
  const next = value === 'all' ? portal.storeOptions[0]?.id ?? 'all' : value
  portal.setStore(next)
  storeMenuOpen.value = false
  if (typeof next === 'number') {
    router.replace({
      name: 'supply',
      query: viewQuery(activeView.value, true),
    })
  }
}

function toggleStoreMenu() {
  storeMenuOpen.value = !storeMenuOpen.value
}

function handleDocumentClick(event: MouseEvent) {
  if (!storePickerRef.value) return
  if (!storePickerRef.value.contains(event.target as Node)) storeMenuOpen.value = false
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

function returnFamily() {
  router.push(returnTarget.value)
}

function portalTip(message: string, type: 'success' | 'warning' = 'success') {
  ElMessage({ message, type, duration: 1600 })
}

onMounted(async () => {
  rememberReturnPath()
  document.addEventListener('click', handleDocumentClick)
  window.scrollTo({ top: 0, behavior: 'auto' })
  // 直接访问 /supply 时也让顶部门店/绑定门店信息立即可用；已有数据时不重复请求。
  if (portal.stores.length && portal.storeOptions.length) return
  try {
    const data = await supplyApi.dashboard({
      role: portal.role,
      store_id: portal.storeId === 'all' ? undefined : portal.storeId,
      supplier_id: portal.supplierId,
    })
    portal.syncDashboard(data)
    if (portal.role === 'store' && portal.storeId === 'all') {
      const firstStore = portal.storeOptions[0]?.id
      if (firstStore) portal.setStore(firstStore)
    }
  } catch {
    /* SupplyView 会继续展示自己的加载/错误态 */
  }
})

onUnmounted(() => {
  document.removeEventListener('click', handleDocumentClick)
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

      <div class="portal-caption">
        <span>企业版独立门户</span>
        <small>{{ portal.role === 'supplier' ? '供货商协同 · 仅绑定门店' : '超市端 · 仅本店数据' }}</small>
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
          <el-icon class="menu-arrow"><ArrowRight /></el-icon>
        </button>
      </nav>

      <div class="sidebar-foot">
        <div class="foot-note">
          <span class="foot-dot" />
          <span>家庭端与门店端数据独立</span>
        </div>
        <button type="button" class="family-return" @click="returnFamily">
          <el-icon><Back /></el-icon>
          返回家庭端
        </button>
      </div>
    </aside>

    <div class="supply-main">
      <header class="supply-topbar">
        <div class="topbar-heading">
          <button type="button" class="mobile-menu-btn" aria-label="打开企业版菜单" @click="mobileMenuOpen = true">
            <el-icon><Menu /></el-icon>
          </button>
          <div>
            <span class="topbar-kicker">ENTERPRISE SUPPLY PORTAL · 企业版独立门户</span>
            <h1>智膳云供 <em>企业版</em></h1>
            <p>承接家庭与门店缺料/临期补货，打通多门店要货、供货商汇总配货与食安溯源</p>
          </div>
        </div>

        <div class="topbar-actions">
          <div class="role-switch-block">
            <span class="role-switch-label">演示身份切换</span>
            <div class="role-segment" role="tablist" aria-label="切换企业版演示身份">
              <button
                type="button"
                class="role-option"
                :class="{ active: portal.role === 'store' }"
                title="切换到超市端：仅看本店数据"
                @click="switchRole('store')"
              >
                <span class="role-dot store-dot" />
                超市端
                <small>门店要货</small>
              </button>
              <button
                type="button"
                class="role-option"
                :class="{ active: portal.role === 'supplier' }"
                title="切换到供货商端：仅看绑定门店"
                @click="switchRole('supplier')"
              >
                <span class="role-dot supplier-dot" />
                供货商端
                <small>绑定门店</small>
              </button>
            </div>
            <small class="demo-mode-note">国赛演示模式，可切换身份；正式版按账号与邀请码隔离</small>
          </div>

          <div
            v-if="portal.role === 'store'"
            ref="storePickerRef"
            class="store-switcher"
            :class="{ open: storeMenuOpen }"
            @click.stop
          >
            <span class="store-switcher-label">当前门店</span>
            <button
              type="button"
              class="store-picker"
              :aria-expanded="storeMenuOpen"
              aria-haspopup="listbox"
              @click="toggleStoreMenu"
            >
              <span class="store-picker-copy">
                <strong>{{ currentStoreLabel }}</strong>
                <small>{{ currentStoreCode }}</small>
              </span>
              <el-icon class="store-picker-caret" :class="{ rotate: storeMenuOpen }"><ArrowDown /></el-icon>
            </button>

            <div v-if="storeMenuOpen" class="store-menu" role="listbox" aria-label="切换门店">
              <button
                v-for="store in portal.storeOptions"
                :key="store.id"
                type="button"
                class="store-menu-item"
                :class="{ active: portal.storeId === store.id }"
                role="option"
                :aria-selected="portal.storeId === store.id"
                @click="switchStore(store.id)"
              >
                <span class="store-menu-copy">
                  <strong>{{ store.name }}</strong>
                  <small>{{ store.code }} · {{ store.manager }}<template v-if="store.collaboration_status === 'unbound'"> · 未绑定</template></small>
                </span>
                <el-icon v-if="portal.storeId === store.id" class="store-check"><Check /></el-icon>
              </button>
              <p v-if="!portal.storeOptions.length" class="store-menu-empty">门店数据加载中…</p>
            </div>
          </div>

          <div v-else class="bound-stores-chip" title="供货商只能查看已绑定门店">
            <span class="bound-chip-label"><el-icon><Connection /></el-icon> 已绑定门店</span>
            <strong>{{ boundStoresLabel }}</strong>
            <small>{{ portal.scope?.bound_store_count ?? 0 }} 家 · 仅本企业协同范围</small>
          </div>

          <div class="topbar-utility">
            <button type="button" class="utility-btn" :class="{ spinning: refreshing }" @click="refreshPortal">
              <el-icon><Refresh /></el-icon>
              刷新
            </button>
            <button type="button" class="utility-btn reset-btn" :disabled="!canReset" @click="resetDemo">
              <el-icon><RefreshLeft /></el-icon>
              演示重置
            </button>
            <button type="button" class="utility-btn family-btn" @click="returnFamily">
              <el-icon><Back /></el-icon>
              返回家庭端
            </button>
          </div>
        </div>

        <div class="topbar-meta">
          <span class="live-chip"><i />企业协同在线</span>
          <span class="scope-chip-top">{{ scopeLabel }}</span>
          <span>{{ storeCountLabel }}</span>
          <span>{{ updatedLabel }}</span>
        </div>
      </header>

      <main class="supply-content">
        <slot />
      </main>
    </div>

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
          </button>
        </nav>
        <button type="button" class="family-return mobile-family-return" @click="returnFamily">
          <el-icon><Back /></el-icon>
          返回家庭端
        </button>
      </div>
    </el-drawer>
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
  min-height: 100vh;
  display: flex;
  background: #eef4ef;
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
  color: rgba(205, 245, 225, 0.52);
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
  color: rgba(196, 231, 215, 0.4);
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
  color: rgba(201, 235, 219, 0.42);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.supply-menu-item.active .menu-copy small {
  color: rgba(216, 250, 233, 0.62);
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
  color: rgba(202, 237, 219, 0.4);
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
  flex: 1;
  display: flex;
  flex-direction: column;
}

.supply-topbar {
  position: sticky;
  top: 0;
  z-index: 40;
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

.role-switch-block {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.role-switch-label {
  padding-left: 2px;
  color: #789185;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.demo-mode-note {
  max-width: 250px;
  padding-left: 2px;
  color: #9aac9f;
  font-size: 8px;
  line-height: 1.4;
}

.role-segment {
  display: flex;
  align-items: stretch;
  padding: 3px;
  border: 1px solid #cfe1d4;
  border-radius: 10px;
  background: #eef6f0;
}

.role-option {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 96px;
  padding: 7px 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: #466b5a;
  font-size: 11px;
  font-weight: 650;
  cursor: pointer;
  transition: 0.18s ease;
}

.role-option small {
  color: #91a99b;
  font-size: 8px;
  font-weight: 500;
}

.role-option.active {
  background: #176d52;
  color: #fff;
  box-shadow: 0 4px 10px rgba(23, 109, 82, 0.2);
}

.role-option.active small {
  color: rgba(225, 255, 240, 0.62);
}

.role-option.locked {
  cursor: not-allowed;
  opacity: 0.52;
}

.role-option.locked.active {
  opacity: 0.72;
}

.role-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  flex: 0 0 5px;
}

.store-dot {
  background: #e5b75d;
}

.supplier-dot {
  background: #67d7a3;
}

.store-switcher {
  position: relative;
  z-index: 90;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 4px 8px 4px 10px;
  border: 1px solid #d5e5d9;
  border-radius: 12px;
  background: #fff;
  color: #879d90;
  font-size: 10px;
  box-shadow: 0 5px 16px rgba(44, 91, 68, 0.09);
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

.store-switcher-label {
  flex: none;
  color: #8fa398;
  font-size: 9px;
  white-space: nowrap;
}

.store-picker {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 154px;
  padding: 2px 1px 2px 6px;
  border: 0;
  background: transparent;
  color: #264e3d;
  text-align: left;
  cursor: pointer;
}

.store-picker-copy {
  min-width: 0;
  flex: 1;
}

.store-picker-copy strong {
  display: block;
  overflow: hidden;
  max-width: 148px;
  color: #244c3b;
  font-size: 11px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-picker-copy small {
  display: block;
  overflow: hidden;
  max-width: 148px;
  margin-top: 2px;
  color: #97a99e;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-picker-caret {
  flex: none;
  color: #8aa297;
  font-size: 11px;
  transition: transform 0.18s ease;
}

.store-picker-caret.rotate {
  transform: rotate(180deg);
}

.store-menu {
  position: absolute;
  top: calc(100% + 7px);
  left: 0;
  z-index: 120;
  width: 252px;
  padding: 6px;
  border: 1px solid #dce9e1;
  border-radius: 13px;
  background: #fff;
  box-shadow: 0 18px 42px rgba(25, 70, 51, 0.2), 0 3px 10px rgba(25, 70, 51, 0.08);
}

.store-menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #466958;
  text-align: left;
  cursor: pointer;
}

.store-menu-item:hover {
  background: #f1f9f4;
}

.store-menu-item.active {
  background: #eaf7ef;
}

.store-menu-copy {
  min-width: 0;
  flex: 1;
}

.store-menu-copy strong {
  display: block;
  overflow: hidden;
  color: #2d5946;
  font-size: 11px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-menu-copy small {
  display: block;
  overflow: hidden;
  margin-top: 2px;
  color: #9aaca1;
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.store-check {
  flex: none;
  color: #2f9974;
  font-size: 12px;
}

.store-menu-empty {
  margin: 6px 8px;
  color: #9aaca1;
  font-size: 9px;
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
  margin: 0 auto;
  padding: 20px 26px 34px;
  box-sizing: border-box;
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

@media (max-width: 620px) {
  .supply-topbar {
    padding: 14px 14px 12px;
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

  .role-switch-block {
    width: 100%;
  }

  .role-segment {
    width: 100%;
  }

  .demo-mode-note {
    max-width: none;
  }

  .bound-stores-chip {
    width: 100%;
    max-width: none;
  }

  .role-option {
    flex: 1;
    justify-content: center;
  }

  .store-switcher {
    width: 100%;
    justify-content: space-between;
  }

  .store-picker {
    flex: 1;
    min-width: 0;
  }

  .store-picker-copy strong,
  .store-picker-copy small {
    max-width: none;
  }

  .store-menu {
    width: 100%;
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
</style>

<style>
.supply-mobile-drawer .el-drawer__body {
  padding: 0;
  background: #0c2a24;
}
</style>
