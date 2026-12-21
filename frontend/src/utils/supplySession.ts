import type { SupplyLoginResult, SupplyRole } from '@/api/types'
import { clearSupplySession, setSupplySession } from '@/api/client'
import { supplyApi } from '@/api'
import { useSupplyPortalStore } from '@/stores/supplyPortal'

/**
 * 只写入企业版 Token 与门户身份，绝不修改 fsai_token / fsai_user。
 * C 端家庭账号（张三家庭）始终保持自己的会话与数据。
 */
export function persistSupplySession(result: SupplyLoginResult): void {
  // 企业登录也属于“切换账号”：先清旧企业 Token/演示角色/门店缓存，再写新身份。
  clearSupplySession()
  setSupplySession(result.token, result.expires_at)
  const portal = useSupplyPortalStore()
  portal.clearSession()
  portal.applyIdentity(result.session)
}

export interface SupplyJumpTarget {
  view?: string
  requestId?: number
  storeId?: number
}

export function supplyPortalUrl(target: SupplyJumpTarget = {}): string {
  const params = new URLSearchParams()
  params.set('view', target.view || 'overview')
  if (target.storeId) params.set('store', String(target.storeId))
  if (target.requestId) params.set('request', String(target.requestId))
  return `/supply?${params.toString()}`
}

/**
 * 业务链连续演示：企业演示会话之间切换角色，
 * 只重新签发企业 Token，不改家庭 Token，也不重置订单状态。
 */
export async function switchSupplyDemo(
  role: SupplyRole,
  target: SupplyJumpTarget = {},
): Promise<void> {
  const result = await supplyApi.demoSession(
    role,
    target.storeId ? { store_id: target.storeId } : undefined,
  )
  persistSupplySession(result)
  try {
    localStorage.setItem('fsai_supply_demo_role', role)
  } catch {
    /* 隐私模式下忽略 */
  }
  window.location.assign(supplyPortalUrl(target))
}
