<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adminApi, type AuditLogItem } from '@/api/admin'
import { ApiError } from '@/api/client'
import { useBreakpoint } from '@/composables/useBreakpoint'
import { formatShanghaiDateTime } from '@/utils/datetime'

const { isMobile } = useBreakpoint()
const loading = ref(false)
const errorMessage = ref('')
const items = ref<AuditLogItem[]>([])
const actions = ref<Array<{ value: string; label: string }>>([])
const page = ref(1)
const pages = ref(1)
const total = ref(0)
const filters = reactive({ action: '', actor: '', result: '' })
const drawerOpen = ref(false)
const activeItem = ref<AuditLogItem | null>(null)
const exporting = ref(false)

async function load(reset = false) {
  if (reset) page.value = 1
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await adminApi.auditLogs({
      action: filters.action,
      actor: filters.actor.trim(),
      result: filters.result,
      page: page.value,
      per_page: 20,
    })
    items.value = data.items
    actions.value = data.actions
    pages.value = data.pages
    total.value = data.total
  } catch (error) {
    errorMessage.value = (error as ApiError).message || '加载失败'
  } finally {
    loading.value = false
  }
}

function openDetail(item: AuditLogItem) {
  activeItem.value = item
  drawerOpen.value = true
}

function formatTime(value: string) {
  return formatShanghaiDateTime(value)
}

function detailText(item: AuditLogItem) {
  return item.detail_text || '—'
}

const DETAIL_LABELS: Record<string, string> = {
  username: '用户名',
  uid: 'UID',
  display_name: '昵称',
  role: '平台角色',
  status: '状态',
  title: '标题',
  name: '名称',
  version: '版本',
  category: '分类',
  reason: '原因 / 说明',
  record_id: '分析记录 ID',
  food_name: '食品名称',
  target: '操作对象',
  count: '数量',
  source: '来源',
  action: '动作',
}

function detailEntries(item: AuditLogItem | null) {
  if (!item?.detail || typeof item.detail !== 'object') return []
  return Object.entries(item.detail).map(([key, value]) => ({
    key,
    label: DETAIL_LABELS[key] || key,
    value:
      value === null || value === undefined || value === ''
        ? '—'
        : typeof value === 'object'
          ? JSON.stringify(value)
          : String(value),
  }))
}

function csvCell(value: unknown) {
  const text = String(value ?? '')
  return `"${text.replace(/"/g, '""')}"`
}

async function exportLogs() {
  exporting.value = true
  try {
    const data = await adminApi.auditLogs({
      action: filters.action,
      actor: filters.actor.trim(),
      result: filters.result,
      page: 1,
      per_page: 200,
    })
    const header = ['操作人', '操作类型', '操作对象', '结果', '时间（Asia/Shanghai）', 'IP', '详情']
    const rows = data.items.map((item) => [
      item.actor_username || '系统/未登录',
      item.action_label,
      item.target_label || '—',
      item.result_label,
      formatTime(item.created_at),
      item.ip || '—',
      detailText(item),
    ])
    const content = [header, ...rows]
      .map((row) => row.map(csvCell).join(','))
      .join('\r\n')
    const blob = new Blob([`\uFEFF${content}`], {
      type: 'text/csv;charset=utf-8;',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `平台操作审计_${formatTime(new Date().toISOString()).slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${rows.length} 条平台操作审计记录`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(() => load())
</script>

<template>
  <div class="admin-page">
    <header class="page-head">
      <div>
        <h1 class="page-title">平台操作审计</h1>
        <p class="page-sub">
          仅记录平台管理员的登录、用户管理、知识库 / Prompt / 规则变更与记录删除；
          与 B 端企业供应链审计相互独立，不包含门店订单、配送或供货商结算操作。
        </p>
      </div>
      <div class="head-actions">
        <el-tag effect="plain" class="audit-count">共 {{ total }} 条</el-tag>
        <el-button :loading="exporting" @click="exportLogs">导出 CSV</el-button>
        <el-button :loading="loading" @click="load()">刷新</el-button>
      </div>
    </header>

    <div class="filter-bar card">
      <el-input v-model="filters.actor" placeholder="操作人用户名" clearable @keyup.enter="load(true)" />
      <el-select v-model="filters.action" placeholder="操作类型">
        <el-option label="全部类型" value="" />
        <el-option v-for="item in actions" :key="item.value" :label="item.label" :value="item.value" />
      </el-select>
      <el-select v-model="filters.result" placeholder="结果">
        <el-option label="全部结果" value="" />
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failure" />
        <el-option label="被拒绝" value="denied" />
      </el-select>
      <el-button type="primary" @click="load(true)">查询</el-button>
    </div>

    <el-alert v-if="errorMessage" :title="errorMessage" type="error" show-icon :closable="false" class="mb" />

    <div v-if="!isMobile()" v-loading="loading" class="card table-card">
      <el-table :data="items" row-key="id" size="small" stripe>
        <el-table-column label="操作人" width="118">
          <template #default="{ row }">
            <strong class="operator-cell">{{ row.actor_username || '系统/未登录' }}</strong>
          </template>
        </el-table-column>
        <el-table-column prop="action_label" label="操作类型" width="140" />
        <el-table-column label="操作对象" min-width="180">
          <template #default="{ row }">
            <span class="target-cell">{{ row.target_label || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结果" width="84">
          <template #default="{ row }">
            <el-tag
              size="small"
              effect="plain"
              class="audit-result-pill"
              :class="`is-${row.result}`"
            >
              {{ row.result_label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="时间" width="158">
          <template #default="{ row }">
            <span class="datetime-cell">{{ formatTime(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="详情" min-width="220">
          <template #default="{ row }">
            <span class="detail-text">{{ detailText(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="88" fixed="right">
          <template #default="{ row }">
            <el-button size="small" text type="primary" @click="openDetail(row)">查看详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div v-else v-loading="loading" class="audit-cards">
      <div v-for="item in items" :key="item.id" class="card audit-card" @click="openDetail(item)">
        <div class="audit-head">
          <strong>{{ item.action_label }}</strong>
          <el-tag
            size="small"
            effect="plain"
            class="audit-result-pill"
            :class="`is-${item.result}`"
          >
            {{ item.result_label }}
          </el-tag>
        </div>
        <div class="audit-meta">
          <span>{{ item.actor_username || '系统/未登录' }} · {{ formatTime(item.created_at) }}</span>
          <span>{{ item.target_label || '—' }}</span>
          <span class="detail-text">{{ detailText(item) }}</span>
        </div>
      </div>
      <div v-if="!items.length && !loading" class="empty-text">暂无审计日志</div>
    </div>

    <div class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="20"
        :total="total"
        layout="prev, pager, next"
        :disabled="loading"
        @current-change="load()"
      />
      <span class="pager-hint">共 {{ total }} 条 · 第 {{ page }} / {{ pages }} 页</span>
    </div>

    <el-drawer v-model="drawerOpen" title="平台操作审计详情" size="min(92vw, 540px)">
      <div v-if="activeItem" class="audit-detail-pane">
        <div class="audit-detail-head">
          <div>
            <strong>{{ activeItem.action_label }}</strong>
            <p>{{ activeItem.actor_username || '系统/未登录' }} · {{ formatTime(activeItem.created_at) }}</p>
          </div>
          <el-tag
            size="small"
            effect="plain"
            class="audit-result-pill"
            :class="`is-${activeItem.result}`"
          >
            {{ activeItem.result_label }}
          </el-tag>
        </div>

        <dl class="audit-detail-grid">
          <div><dt>操作人</dt><dd>{{ activeItem.actor_username || '系统/未登录' }}</dd></div>
          <div><dt>操作类型</dt><dd>{{ activeItem.action_label }}</dd></div>
          <div><dt>操作对象</dt><dd>{{ activeItem.target_label || '—' }}</dd></div>
          <div><dt>结果</dt><dd>{{ activeItem.result_label }}</dd></div>
          <div><dt>时间（Asia/Shanghai）</dt><dd>{{ formatTime(activeItem.created_at) }}</dd></div>
          <div><dt>IP</dt><dd>{{ activeItem.ip || '—' }}</dd></div>
        </dl>

        <section class="audit-detail-section">
          <h4>结构化详情</h4>
          <ul v-if="detailEntries(activeItem).length" class="audit-kv">
            <li v-for="entry in detailEntries(activeItem)" :key="entry.key">
              <span>{{ entry.label }}</span>
              <strong>{{ entry.value }}</strong>
            </li>
          </ul>
          <p v-else class="audit-raw">{{ detailText(activeItem) }}</p>
        </section>

        <p class="audit-detail-note">
          该记录仅来源于平台管理员操作，不包含 B 端企业门店订单、配送与供货商结算审计。
          删除对象的审计保留用户名与 UID 快照，避免 ID 复用造成误判。
        </p>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.page-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.page-sub {
  margin: 4px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.audit-count {
  border-color: rgba(99, 102, 241, 0.24);
  background: #eef0ff;
  color: #4f46e5;
  font-weight: 650;
}

.operator-cell {
  color: #3d2a21;
  font-size: 12px;
}

.target-cell {
  color: #4b3429;
  font-size: 12px;
  line-height: 1.5;
  word-break: break-word;
}

.datetime-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  color: #6b4f42;
}

.audit-detail-pane {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.audit-detail-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid rgba(255, 138, 91, 0.2);
  border-radius: 12px;
  background: #fff8f2;
}

.audit-detail-head strong {
  color: #3d2a21;
  font-size: 15px;
}

.audit-detail-head p {
  margin: 4px 0 0;
  color: #9a8175;
  font-size: 11.5px;
}

.audit-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
  margin: 0;
}

.audit-detail-grid > div {
  padding: 9px 11px;
  border: 1px solid rgba(255, 138, 91, 0.17);
  border-radius: 9px;
  background: #fffdf9;
}

.audit-detail-grid dt {
  color: #9a8175;
  font-size: 10.5px;
}

.audit-detail-grid dd {
  margin: 3px 0 0;
  color: #4b3429;
  font-size: 12px;
  line-height: 1.55;
  word-break: break-word;
}

.audit-detail-section h4 {
  margin: 0 0 8px;
  color: #6b4f42;
  font-size: 12px;
}

.audit-kv {
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1px solid rgba(255, 138, 91, 0.17);
  border-radius: 10px;
  overflow: hidden;
}

.audit-kv li {
  display: flex;
  justify-content: space-between;
  gap: 14px;
  padding: 8px 11px;
  background: #fffdf9;
}

.audit-kv li + li {
  border-top: 1px solid rgba(255, 138, 91, 0.12);
}

.audit-kv span {
  color: #9a8175;
  font-size: 11px;
  flex: none;
}

.audit-kv strong {
  color: #3d2a21;
  font-size: 11.5px;
  font-weight: 600;
  text-align: right;
  word-break: break-word;
}

.audit-raw {
  margin: 0;
  padding: 10px 12px;
  border-radius: 9px;
  background: #fff8f2;
  color: #6b4f42;
  font-size: 11.5px;
  line-height: 1.7;
}

.audit-detail-note {
  margin: 0;
  padding: 9px 11px;
  border-radius: 9px;
  background: #f4f5ff;
  color: #4f46e5;
  font-size: 10.5px;
  line-height: 1.65;
}

.filter-bar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  padding: 12px;
  margin-bottom: 12px;
}

.filter-bar .el-input {
  flex: 1 1 180px;
}

.filter-bar .el-select {
  width: 150px;
}

.table-card {
  padding: 8px 10px;
}

.table-card :deep(.el-table .cell) {
  font-size: 12.5px;
  line-height: 1.55;
}

.table-card :deep(.el-table__row) {
  height: 58px;
}

.detail-text {
  color: #657b70;
  font-size: 12.5px;
  line-height: 1.65;
  word-break: break-word;
}

.audit-result-pill {
  border-radius: 999px;
  font-weight: 650;
}

.audit-result-pill.is-success {
  border-color: #c9ead8;
  background: #edf9f2;
  color: #24744f;
}

.audit-result-pill.is-failure {
  border-color: #f0cbc8;
  background: #fff2f0;
  color: #b23b32;
}

.audit-result-pill.is-denied {
  border-color: #f0dfb2;
  background: #fff9e9;
  color: #9a6a14;
}

.audit-cards {
  display: grid;
  gap: 10px;
}

.audit-card {
  padding: 12px 14px;
  cursor: pointer;
}

.audit-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.audit-meta {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--muted);
}

.audit-detail {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--text-2);
  line-height: 1.7;
  word-break: break-word;
}

.pager {
  display: flex;
  justify-content: space-between;
  align-items: center;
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

@media (max-width: 767px) {
  .filter-bar .el-select {
    width: calc(50% - 4px);
  }
}
</style>
