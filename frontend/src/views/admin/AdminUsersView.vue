<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminApi, type AdminUserItem } from '@/api/admin'
import { ApiError } from '@/api/client'
import { useAdminStore } from '@/stores/admin'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { formatShanghaiDateTime } from '@/utils/datetime'

const { isMobile } = useBreakpoint()
const adminStore = useAdminStore()
const loading = ref(false)
const errorMessage = ref('')
const items = ref<AdminUserItem[]>([])
const stats = ref({
  total: 0,
  active: 0,
  disabled: 0,
  admin: 0,
  account_types: { admin: 0, store: 0, supplier: 0, family: 0, personal: 0 },
})
const page = ref(1)
const pages = ref(1)
const total = ref(0)
const filters = reactive({ q: '', status: '', role: '', account_type: '' })

type UserTab = 'all' | 'active' | 'disabled' | 'admin'
const activeTab = ref<UserTab>('all')

function syncActiveTab() {
  if (filters.role === 'admin') {
    activeTab.value = 'admin'
  } else if (filters.status === 'active') {
    activeTab.value = 'active'
  } else if (filters.status === 'disabled') {
    activeTab.value = 'disabled'
  } else {
    activeTab.value = 'all'
  }
}

function onAccountTypeChange() {
  activeTab.value = 'all'
  filters.status = ''
  filters.role = ''
  load(true)
}

function selectTab(tab: UserTab) {
  activeTab.value = tab
  filters.account_type = ''

  if (tab === 'active') {
    filters.status = 'active'
    filters.role = ''
  } else if (tab === 'disabled') {
    filters.status = 'disabled'
    filters.role = ''
  } else if (tab === 'admin') {
    filters.status = ''
    filters.role = 'admin'
  } else {
    filters.status = ''
    filters.role = ''
  }

  load(true)
}

// 不做前端二次过滤：分页总数必须与顶部 16 条统计一致。
const visibleItems = computed(() => items.value)

const accountTypeOptions = [
  { value: 'personal', label: '个人用户' },
  { value: 'family', label: '家庭用户' },
  { value: 'store', label: '企业 · 门店店长' },
  { value: 'supplier', label: '企业 · 供货商' },
  { value: 'admin', label: '平台管理员' },
]

function accountTagType(user: AdminUserItem) {
  if (user.account_type === 'admin') return 'info'
  if (user.account_type === 'store' || user.account_type === 'supplier') return 'warning'
  if (user.account_type === 'family') return 'success'
  return ''
}

function affiliationName(user: AdminUserItem) {
  if (user.company_name) return user.company_name
  if (user.account_type === 'family') return '家庭空间'
  if (user.account_type === 'personal') return '个人空间'
  return '—'
}

function recordHint(user: AdminUserItem) {
  if (user.account_type === 'store' || user.account_type === 'supplier') {
    return '企业账号不产生 C 端分析记录，0 条为正常'
  }
  return `${user.record_count} 条 C 端分析记录`
}

const tempPassword = ref('')
const tempDialog = ref(false)
const tempUser = ref('')

type UserAction = 'status' | 'role' | 'remove' | 'password'
const busyActions = ref<Set<string>>(new Set())
const currentUserId = computed(() => Number(adminStore.user?.id || 0))

function actionKey(user: AdminUserItem, action: UserAction) {
  return `${user.id}:${action}`
}

function isUserBusy(user: AdminUserItem, action: UserAction) {
  return busyActions.value.has(actionKey(user, action))
}

function setUserBusy(user: AdminUserItem, action: UserAction, value: boolean) {
  const next = new Set(busyActions.value)
  if (value) next.add(actionKey(user, action))
  else next.delete(actionKey(user, action))
  busyActions.value = next
}

function isSelf(user: AdminUserItem) {
  return Boolean(currentUserId.value && user.id === currentUserId.value)
}

function showActionError() {
  ElMessage.error('✖ 操作失败，请稍后重试')
}

const hasPrev = computed(() => page.value > 1)
const hasNext = computed(() => page.value < pages.value)

async function load(reset = false) {
  if (reset) page.value = 1
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await adminApi.users({
      q: filters.q.trim(),
      status: filters.status,
      role: filters.role,
      account_type: filters.account_type,
      page: page.value,
      per_page: 16,
    })
    items.value = data.items
    stats.value = {
      ...data.stats,
      account_types: data.stats.account_types || {
        admin: 0,
        store: 0,
        supplier: 0,
        family: 0,
        personal: 0,
      },
    }
    pages.value = data.pages
    total.value = data.total
  } catch (error) {
    errorMessage.value = (error as ApiError).message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function toggleActive(user: AdminUserItem) {
  if (isSelf(user)) {
    ElMessage.warning('不能停用当前登录的管理员账号')
    return
  }

  const next = !user.is_active
  try {
    await ElMessageBox.confirm(
      next
        ? `将恢复「${user.username}（${user.display_name}）」的登录权限，操作会写入平台操作审计。`
        : `停用后「${user.username}（${user.display_name}）」将无法登录 C 端；历史记录与家庭数据保留，操作会写入平台操作审计。`,
      next ? '恢复用户账号' : '停用用户账号',
      {
        confirmButtonText: next ? '确认恢复' : '确认停用',
        cancelButtonText: '取消',
        type: next ? 'info' : 'warning',
      },
    )
  } catch {
    return
  }

  setUserBusy(user, 'status', true)
  try {
    await adminApi.updateUserStatus(
      user.id,
      next ? 'active' : 'disabled',
    )
    ElMessage.success('✅ 用户状态已更新')
    await load()
  } catch (error) {
    console.error(error)
    showActionError()
  } finally {
    setUserBusy(user, 'status', false)
  }
}

async function toggleRole(user: AdminUserItem) {
  if (isSelf(user)) {
    ElMessage.warning('不能修改当前登录账号的角色')
    return
  }

  const next = user.role === 'admin' ? 'user' : 'admin'
  try {
    await ElMessageBox.confirm(
      next === 'admin'
        ? `将「${user.username}」提升为平台管理员后可进入本后台，并拥有用户、记录、知识库与审计权限。是否继续？`
        : `取消「${user.username}」的管理员权限后，其将无法再进入平台管理后台，C 端账号身份不受影响。是否继续？`,
      next === 'admin' ? '设为平台管理员' : '取消管理员权限',
      {
        confirmButtonText: next === 'admin' ? '确认设为管理员' : '确认取消',
        cancelButtonText: '取消',
        type: 'warning',
      },
    )
  } catch {
    return
  }

  setUserBusy(user, 'role', true)
  try {
    await adminApi.setUserRole(user.id, next)
    ElMessage.success('✅ 用户角色已更新')
    await load()
  } catch (error) {
    console.error(error)
    showActionError()
  } finally {
    setUserBusy(user, 'role', false)
  }
}

async function deleteUser(user: AdminUserItem) {
  if (isSelf(user)) {
    ElMessage.warning('不能删除当前登录的管理员账号')
    return
  }

  try {
    await ElMessageBox.confirm(
      `删除后将同时清理「${user.username}（UID ${user.id}）」的账号、${user.record_count} 条分析记录、反馈、健康画像、食材库存与关联图片，且不可恢复。系统会写入平台操作审计（保留用户名 + UID 快照）。`,
      '删除用户账号',
      {
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        type: 'error',
        distinguishCancelAndClose: true,
      },
    )
  } catch {
    return
  }

  setUserBusy(user, 'remove', true)
  try {
    await adminApi.deleteUser(user.id)
    ElMessage.success('🗑️ 用户已删除')
    await load()
  } catch (error) {
    console.error(error)
    showActionError()
  } finally {
    setUserBusy(user, 'remove', false)
  }
}

async function resetPassword(user: AdminUserItem) {
  try {
    await ElMessageBox.confirm(
      `将为「${user.username}」生成一次性临时密码；旧登录会话不会立即失效，操作会写入平台操作审计。`,
      '重置用户密码',
      { confirmButtonText: '确认重置', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  setUserBusy(user, 'password', true)
  try {
    const data = await adminApi.resetPassword(user.id)
    tempUser.value = user.username
    tempPassword.value = data.temporary_password
    tempDialog.value = true
    ElMessage.success('✅ 临时密码已生成')
  } catch (error) {
    console.error(error)
    showActionError()
  } finally {
    setUserBusy(user, 'password', false)
  }
}

async function copyPassword() {
  try {
    await navigator.clipboard.writeText(tempPassword.value)
    ElMessage.success('已复制临时密码')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

function formatTime(value: string | null) {
  return formatShanghaiDateTime(value)
}

onMounted(() => load())
</script>

<template>
  <div class="admin-page">
    <header class="page-head">
      <div>
        <h1 class="page-title">用户管理</h1>
        <p class="page-sub">可搜索、按状态与角色筛选；密码永不显示，只能通过重置流程生成临时密码。</p>
      </div>
      <el-button :loading="loading" @click="load()">刷新</el-button>
    </header>

    <div class="stat-strip user-tabs">
      <button
        type="button"
        class="user-tab"
        :class="{ active: activeTab === 'all' }"
        @click="selectTab('all')"
      >
        全部 <b>{{ stats.total }}</b>
      </button>
      <button
        type="button"
        class="user-tab"
        :class="{ active: activeTab === 'active' }"
        @click="selectTab('active')"
      >
        启用 <b>{{ stats.active }}</b>
      </button>
      <button
        type="button"
        class="user-tab"
        :class="{ active: activeTab === 'disabled' }"
        @click="selectTab('disabled')"
      >
        停用 <b>{{ stats.disabled }}</b>
      </button>
      <button
        type="button"
        class="user-tab"
        :class="{ active: activeTab === 'admin' }"
        @click="selectTab('admin')"
      >
        管理员 <b>{{ stats.admin }}</b>
      </button>
    </div>

    <p class="account-summary">
      账号构成：平台管理员 {{ stats.account_types.admin }} · 企业门店店长 {{ stats.account_types.store }} ·
      供货商 {{ stats.account_types.supplier }} · 家庭用户 {{ stats.account_types.family }} · 个人用户 {{ stats.account_types.personal }}。
      企业账号不产生 C 端分析记录，记录数为 0 属正常。
    </p>

    <div class="filter-bar card">
      <el-input v-model="filters.q" placeholder="搜索用户名或昵称" clearable @keyup.enter="load(true)" />
      <el-select
        v-model="filters.account_type"
        placeholder="账号类型 / 企业角色"
        clearable
        @change="onAccountTypeChange"
      >
        <el-option label="全部账号类型" value="" />
        <el-option
          v-for="item in accountTypeOptions"
          :key="item.value"
          :label="item.label"
          :value="item.value"
        />
      </el-select>
      <el-select
        v-model="filters.status"
        placeholder="账号状态"
        clearable
        @change="syncActiveTab(); load(true)"
      >
        <el-option label="全部状态" value="" />
        <el-option label="启用" value="active" />
        <el-option label="停用" value="disabled" />
      </el-select>
      <el-select
        v-model="filters.role"
        placeholder="平台角色"
        clearable
        @change="syncActiveTab(); load(true)"
      >
        <el-option label="全部角色" value="" />
        <el-option label="普通用户" value="user" />
        <el-option label="管理员" value="admin" />
      </el-select>
      <el-button type="primary" @click="load(true)">查询</el-button>
    </div>

    <el-alert v-if="errorMessage" :title="errorMessage" type="error" show-icon :closable="false" class="mb" />

    <!-- 桌面表格 -->
    <div v-if="!isMobile()" v-loading="loading" class="card table-card">
      <el-table :data="visibleItems" row-key="id" size="small" stripe>
        <el-table-column label="用户 / UID" min-width="160">
          <template #default="{ row }">
            <div class="user-name-cell">
              <strong>{{ row.username }}</strong>
              <small>{{ row.display_name }} · UID {{ row.id }}</small>
              <span v-if="row.is_demo" class="demo-pill">演示</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="账号类型" width="136">
          <template #default="{ row }">
            <div class="account-type-cell">
              <el-tag :type="accountTagType(row)" size="small">{{ row.account_type_label }}</el-tag>
              <small>{{ row.role_label }}</small>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="所属企业 / 门店" min-width="132">
          <template #default="{ row }">
            <div class="affiliation-cell">
              <strong>{{ affiliationName(row) }}</strong>
              <small>{{ row.company_name ? row.company_label : '个人 / 家庭空间' }}</small>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="绑定网络" min-width="120">
          <template #default="{ row }">
            <span :class="{ 'muted-cell': !row.binding_network }">{{ row.binding_network || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="78">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'danger'" size="small">
              {{ row.is_active ? '启用' : '已停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="记录数" width="70" align="center">
          <template #default="{ row }">
            <span :title="recordHint(row)">{{ row.record_count }}</span>
          </template>
        </el-table-column>
        <el-table-column label="最近登录" width="154">
          <template #default="{ row }">
            <span class="datetime-cell">{{ formatTime(row.last_login_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button
              size="small"
              :type="row.is_active ? 'danger' : 'success'"
              text
              :loading="isUserBusy(row, 'status')"
              :disabled="isSelf(row) || isUserBusy(row, 'status')"
              @click="toggleActive(row)"
            >
              {{ row.is_active ? '停用' : '恢复' }}
            </el-button>
            <el-button
              size="small"
              text
              type="primary"
              :loading="isUserBusy(row, 'password')"
              @click="resetPassword(row)"
            >
              重置密码
            </el-button>
            <el-button
              size="small"
              text
              type="warning"
              :loading="isUserBusy(row, 'role')"
              :disabled="isSelf(row) || isUserBusy(row, 'role')"
              @click="toggleRole(row)"
            >
              {{ row.role === 'admin' ? '取消管理员' : '设为管理员' }}
            </el-button>
            <el-button
              size="small"
              text
              type="danger"
              :loading="isUserBusy(row, 'remove')"
              :disabled="isSelf(row) || isUserBusy(row, 'remove')"
              @click="deleteUser(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 手机端卡片 -->
    <div v-else v-loading="loading" class="user-cards">
      <div v-for="user in visibleItems" :key="user.id" class="card user-card">
        <div class="user-head">
          <strong>{{ user.username }}</strong>
          <el-tag :type="user.is_active ? 'success' : 'danger'" size="small">
            {{ user.is_active ? '启用' : '已停用' }}
          </el-tag>
        </div>
        <div class="user-meta">
          <span>{{ user.display_name }} · UID {{ user.id }} · {{ user.role_label }}</span>
          <span>
            <el-tag :type="accountTagType(user)" size="small">{{ user.account_type_label }}</el-tag>
            · {{ affiliationName(user) }}
          </span>
          <span>绑定网络：{{ user.binding_network || '—' }}</span>
          <span>{{ user.record_count }} 条记录 · 最近登录：{{ formatTime(user.last_login_at) }}</span>
        </div>
        <div class="user-actions">
          <el-button
            size="small"
            :type="user.is_active ? 'danger' : 'success'"
            plain
            :loading="isUserBusy(user, 'status')"
            :disabled="isSelf(user) || isUserBusy(user, 'status')"
            @click="toggleActive(user)"
          >
            {{ user.is_active ? '停用' : '恢复' }}
          </el-button>
          <el-button
            size="small"
            plain
            type="primary"
            :loading="isUserBusy(user, 'password')"
            @click="resetPassword(user)"
          >
            重置密码
          </el-button>
          <el-button
            size="small"
            plain
            type="warning"
            :loading="isUserBusy(user, 'role')"
            :disabled="isSelf(user) || isUserBusy(user, 'role')"
            @click="toggleRole(user)"
          >
            {{ user.role === 'admin' ? '取消管理员' : '设为管理员' }}
          </el-button>
          <el-button
            size="small"
            plain
            type="danger"
            :loading="isUserBusy(user, 'remove')"
            :disabled="isSelf(user) || isUserBusy(user, 'remove')"
            @click="deleteUser(user)"
          >
            删除
          </el-button>
        </div>
      </div>
      <div v-if="!visibleItems.length && !loading" class="empty-text">没有符合条件的用户</div>
    </div>

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="16"
        :total="total"
        layout="prev, pager, next"
        :disabled="loading"
        @current-change="load()"
      />
      <span class="pager-hint">共 {{ total }} 条 · 第 {{ page }} / {{ pages }} 页</span>
    </div>

    <el-dialog v-model="tempDialog" title="临时密码（仅显示一次）" width="min(92vw, 420px)">
      <p class="temp-tip">用户「{{ tempUser }}」的临时密码：</p>
      <div class="temp-password">{{ tempPassword }}</div>
      <p class="temp-tip">请通过安全渠道转交，并提醒用户登录后立即修改。该密码不会再次显示。</p>
      <template #footer>
        <el-button @click="copyPassword">复制</el-button>
        <el-button type="primary" @click="tempDialog = false">我已记录</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}

.page-sub {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}

.stat-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  padding: 0 2px;
  border-bottom: 0;
  font-size: 13px;
  color: var(--text-2);
}

.user-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid #f1ded2;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.7);
  color: #6b4f42;
  font: inherit;
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  transition: color 0.18s ease, background 0.18s ease;
}

.user-tab b {
  display: inline-flex;
  min-width: 18px;
  justify-content: center;
  padding: 1px 5px;
  border-radius: 999px;
  background: #fff0e8;
  color: #a93618;
  font-size: 10.5px;
  font-weight: 600;
}

.user-tab:hover {
  color: #d94a25;
}

.user-tab.active {
  color: #ffffff;
  font-weight: 700;
}

.user-tab.active b {
  background: rgba(255, 255, 255, 0.22);
  color: #ffffff;
}

.user-tab.active::after {
  display: none;
}

.account-summary {
  margin: 0 0 12px;
  padding: 9px 12px;
  border: 1px solid rgba(255, 138, 91, 0.2);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.62);
  color: #8a6d5e;
  font-size: 11.5px;
  line-height: 1.7;
}

.user-name-cell,
.account-type-cell,
.affiliation-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.user-name-cell strong,
.affiliation-cell strong {
  color: #3d2a21;
  font-size: 12.5px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.user-name-cell small,
.account-type-cell small,
.affiliation-cell small {
  color: #9a8175;
  font-size: 10.5px;
  line-height: 1.35;
  white-space: nowrap;
}

.account-type-cell :deep(.el-tag) {
  align-self: flex-start;
}

.demo-pill {
  align-self: flex-start;
  padding: 0 5px;
  border-radius: 999px;
  background: #eef0ff;
  color: #4f46e5;
  font-size: 9.5px;
  line-height: 15px;
}

.datetime-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  color: #6b4f42;
}

.muted-cell {
  color: #9a8175;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px;
  margin-bottom: 12px;
}

.filter-bar .el-input {
  flex: 1 1 200px;
}

.filter-bar .el-select {
  width: 156px;
}

.filter-bar .el-select:first-of-type {
  width: 188px;
}

.table-card {
  padding: 8px 10px;
}

.user-cards {
  display: grid;
  gap: 10px;
}

.user-card {
  padding: 12px 14px;
}

.user-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.user-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin: 6px 0 10px;
  font-size: 12px;
  color: var(--muted);
}

.user-actions {
  display: flex;
  gap: 8px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 14px;
  flex-wrap: wrap;
}

.pager-hint {
  font-size: 12px;
  color: var(--muted);
}

.empty-text {
  text-align: center;
  color: var(--muted);
  padding: 18px;
  font-size: 13px;
}

.temp-tip {
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.7;
  margin: 0 0 8px;
}

.temp-password {
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 20px;
  letter-spacing: 1px;
  background: #f4f8f6;
  border: 1px dashed var(--border);
  border-radius: 8px;
  padding: 12px;
  text-align: center;
  margin-bottom: 10px;
}

@media (max-width: 767px) {
  .filter-bar .el-select {
    width: calc(50% - 4px);
    flex: 1 1 calc(50% - 4px);
  }
}
</style>
