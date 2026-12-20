import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type { SupplyDashboard, SupplyRole, SupplyStore } from '@/api/types'

export type SupplyPortalView = 'overview' | 'store' | 'supplier' | 'trace'

const ROLE_KEY = 'fsai_supply_role'
const STORE_KEY = 'fsai_supply_current_store'

function readRole(): SupplyRole {
  if (typeof localStorage === 'undefined') return 'store'
  return localStorage.getItem(ROLE_KEY) === 'supplier' ? 'supplier' : 'store'
}

function readStore(): number | 'all' {
  if (typeof localStorage === 'undefined') return 'all'
  const id = Number(localStorage.getItem(STORE_KEY))
  return Number.isFinite(id) && id > 0 ? id : 'all'
}

/**
 * C 端与企业版共用的门户状态。
 * 仅保存 UI 角色/门店和刷新信号，不复制供应链接口数据，避免破坏现有接口与轮询。
 */
export const useSupplyPortalStore = defineStore('supplyPortal', () => {
  const role = ref<SupplyRole>(readRole())
  const storeId = ref<number | 'all'>(readStore())
  const activeView = ref<SupplyPortalView>('overview')
  const refreshNonce = ref(0)
  const resetNonce = ref(0)
  const stores = ref<SupplyStore[]>([])
  const updatedAt = ref('')

  const currentStore = computed(() =>
    storeId.value === 'all' ? null : stores.value.find((item) => item.id === storeId.value) ?? null,
  )

  function setRole(next: SupplyRole) {
    role.value = next
    if (typeof localStorage !== 'undefined') localStorage.setItem(ROLE_KEY, next)
  }

  function setStore(next: number | 'all') {
    storeId.value = next
    if (typeof localStorage !== 'undefined') {
      if (next === 'all') localStorage.removeItem(STORE_KEY)
      else localStorage.setItem(STORE_KEY, String(next))
    }
  }

  function setView(next: SupplyPortalView) {
    activeView.value = next
  }

  function requestRefresh() {
    refreshNonce.value += 1
  }

  function requestReset() {
    resetNonce.value += 1
  }

  function syncDashboard(dashboard: SupplyDashboard | null | undefined) {
    stores.value = dashboard?.stores ?? []
    updatedAt.value = dashboard?.metrics?.updated_at ?? ''
    if (storeId.value !== 'all' && !stores.value.some((item) => item.id === storeId.value)) {
      storeId.value = stores.value[0]?.id ?? 'all'
    }
  }

  return {
    role,
    storeId,
    activeView,
    refreshNonce,
    resetNonce,
    stores,
    updatedAt,
    currentStore,
    setRole,
    setStore,
    setView,
    requestRefresh,
    requestReset,
    syncDashboard,
  }
})
