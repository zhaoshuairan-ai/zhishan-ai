import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type {
  SupplyDashboard,
  SupplyRole,
  SupplyScope,
  SupplySession,
  SupplyStore,
  SupplyStoreOption,
} from '@/api/types'

export type SupplyPortalView =
  | 'overview'
  | 'store'
  | 'supplier'
  | 'supplier-orders'
  | 'supplier-fulfillment'
  | 'supplier-logistics'
  | 'supplier-bind'
  | 'supplier-network'
  | 'command-invites'
  | 'command-network'
  | 'command-approvals'
  | 'supplier-requests'
  | 'audit'
  | 'trace'
  | 'receipt'
  | 'binding'

const LEGACY_ROLE_KEY = 'fsai_supply_role'
const LEGACY_STORE_KEY = 'fsai_supply_current_store'

/**
 * C 端与企业版共用的门户状态。
 * 企业角色只从 /supply/session 的登录账号身份写入，不再从 localStorage 或 URL 恢复，
 * 避免刷新后保留上一角色的菜单和数据。
 */
export const useSupplyPortalStore = defineStore('supplyPortal', () => {
  const role = ref<SupplyRole>('store')
  const storeId = ref<number | 'all'>('all')
  const activeView = ref<SupplyPortalView>('overview')
  const refreshNonce = ref(0)
  const resetNonce = ref(0)
  const stores = ref<SupplyStore[]>([])
  const storeOptions = ref<SupplyStoreOption[]>([])
  const scope = ref<SupplyScope | null>(null)
  const supplierId = ref<number | null>(null)
  const identity = ref<SupplySession | null>(null)
  const updatedAt = ref('')
  const contactOpen = ref(false)
  const pendingBindingCount = ref(0)

  const currentStore = computed<SupplyStoreOption | null>(() =>
    storeId.value === 'all'
      ? null
      : storeOptions.value.find((item) => item.id === storeId.value) ?? null,
  )

  function applyIdentity(session: SupplySession) {
    identity.value = session
    role.value = session.role
    storeId.value = session.role === 'store' && session.store_id ? session.store_id : 'all'
    supplierId.value = session.supplier_id ?? null
    // 清理旧版本留下的可切换身份缓存，正式版身份只由 Token 决定。
    if (typeof localStorage !== 'undefined') {
      localStorage.removeItem(LEGACY_ROLE_KEY)
      localStorage.removeItem(LEGACY_STORE_KEY)
    }
  }

  function clearSession() {
    role.value = 'store'
    storeId.value = 'all'
    supplierId.value = null
    identity.value = null
    stores.value = []
    storeOptions.value = []
    scope.value = null
    updatedAt.value = ''
    contactOpen.value = false
    pendingBindingCount.value = 0
    activeView.value = 'overview'
    if (typeof localStorage !== 'undefined') {
      localStorage.removeItem(LEGACY_ROLE_KEY)
      localStorage.removeItem(LEGACY_STORE_KEY)
    }
  }

  function setStore(next: number | 'all') {
    storeId.value = next
  }

  function setView(next: SupplyPortalView) {
    activeView.value = next
  }

  function requestRefresh() {
    refreshNonce.value += 1
  }

  function openContact() {
    contactOpen.value = true
  }

  function closeContact() {
    contactOpen.value = false
  }

  function requestReset() {
    resetNonce.value += 1
  }

  function syncDashboard(dashboard: SupplyDashboard | null | undefined) {
    stores.value = dashboard?.stores ?? []
    storeOptions.value = dashboard?.store_options ?? dashboard?.stores ?? []
    scope.value = dashboard?.scope ?? null
    supplierId.value = dashboard?.scope?.supplier_id ?? dashboard?.collaboration?.supplier?.id ?? null
    updatedAt.value = dashboard?.metrics?.updated_at ?? ''
    pendingBindingCount.value = dashboard?.binding_request_summary?.pending_count ?? 0
    if (storeId.value !== 'all' && !storeOptions.value.some((item) => item.id === storeId.value)) {
      storeId.value = storeOptions.value[0]?.id ?? 'all'
    }
  }

  return {
    role,
    storeId,
    activeView,
    refreshNonce,
    resetNonce,
    stores,
    storeOptions,
    scope,
    supplierId,
    identity,
    updatedAt,
    contactOpen,
    pendingBindingCount,
    currentStore,
    applyIdentity,
    clearSession,
    setStore,
    setView,
    openContact,
    closeContact,
    requestRefresh,
    requestReset,
    syncDashboard,
  }
})
