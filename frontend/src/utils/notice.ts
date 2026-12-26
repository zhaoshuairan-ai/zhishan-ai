import { ElMessage } from 'element-plus'

import { ApiError } from '@/api/client'

type NoticeType = 'success' | 'warning' | 'info' | 'error'

const lastShown = new Map<string, number>()

/**
 * 同一个提示在冷却窗口内只展示一次。
 *
 * 企业版首屏会并发请求 session / dashboard / collaboration；某一端身份或
 * 网络绑定异常时，多个 catch 可能在同一帧里弹出相同 403，导致“刷屏”。
 * 这里按提示 key 去重，ElMessage 自身再按内容合并，保证最多一条。
 */
export function notifyOnce(
  message: string,
  type: NoticeType = 'warning',
  key = `${type}:${message}`,
  cooldown = 5000,
): void {
  const text = String(message || '').trim()
  if (!text) return
  const now = Date.now()
  if (now - (lastShown.get(key) || 0) < cooldown) return
  lastShown.set(key, now)
  ElMessage({
    message: text,
    type,
    duration: 3000,
    grouping: true,
    showClose: true,
  })
}

export function notifyPermissionOnce(
  message = '当前登录账号无权访问该端功能，请回到有权限的工作台',
): void {
  notifyOnce(message, 'warning', 'supply:permission', 3200)
}

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403
}

export function apiErrorMessage(error: unknown, fallback = '操作失败，请稍后重试'): string {
  if (error instanceof ApiError) return error.message || fallback
  if (error instanceof Error) return error.message || fallback
  return fallback
}
