<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyAuditList, SupplyDashboard } from '@/api/types'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const scope = { role: 'admin' as const }
const result = ref<SupplyAuditList | null>(null)
const loadingAudit = ref(false)
const dateRange = ref<[string, string] | null>(null)
const filters = reactive({
  role: '',
  store_id: '' as number | '',
  action: '',
  result: '',
  keyword: '',
  page: 1,
  per_page: 20,
})

const ACTION_LABELS: Record<string, string> = {
  login: '登录',
  view_dashboard: '查看看板',
  create_invite: '生成邀请码',
  refresh_invite: '刷新邀请码',
  revoke_invite: '作废邀请码',
  join_store: '绑定门店',
  join_supplier: '绑定供货网络',
  unbind_store: '移除门店绑定',
  create_request: '提交要货',
  update_request: '修改要货',
  withdraw_request: '撤回要货',
  accept_request: '确认接单',
  allocate_request: '确认配货',
  ship_request: '发货',
  receive_request: '门店签收',
  update_inventory: '修改库存效期',
  reset_demo: '重置演示数据',
}

const ACTION_OPTIONS = computed(() => {
  const base = result.value?.actions || ACTION_LABELS
  return Object.entries(base).map(([value, label]) => ({ value, label }))
})

const ROLE_OPTIONS = [
  { value: 'admin', label: '指挥台' },
  { value: 'supplier', label: '供货商' },
  { value: 'store', label: '门店' },
]

const items = computed(() => result.value?.items || [])
const total = computed(() => result.value?.total || 0)

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19).replace('T', ' ')
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}:${String(date.getSeconds()).padStart(2, '0')}`
}

async function load(): Promise<void> {
  loadingAudit.value = true
  try {
    result.value = await supplyApi.auditLogs(
      {
        audit_role: filters.role,
        store_id: filters.store_id || undefined,
        action: filters.action,
        result: filters.result,
        keyword: filters.keyword.trim(),
        date_from: dateRange.value?.[0],
        date_to: dateRange.value?.[1],
        page: filters.page,
        per_page: filters.per_page,
      },
      scope,
    )
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审计日志加载失败')
  } finally {
    loadingAudit.value = false
  }
}

function search(): void {
  filters.page = 1
  void load()
}

function reset(): void {
  filters.role = ''
  filters.store_id = ''
  filters.action = ''
  filters.result = ''
  filters.keyword = ''
  dateRange.value = null
  filters.page = 1
  void load()
}

function changePage(page: number): void {
  filters.page = page
  void load()
}

function changeSize(size: number): void {
  filters.per_page = size
  filters.page = 1
  void load()
}

function resultTone(value: string): string {
  return value === 'success' ? 'success' : 'failed'
}

function copyObject(value: string): void {
  if (!value) return
  void navigator.clipboard?.writeText(value)
}

onMounted(load)
</script>

<template>
  <section id="supply-audit" class="audit-panel">
    <header class="panel-head">
      <div>
        <span class="kicker">AUDIT TRAIL · 全链路操作审计</span>
        <h2>审计日志</h2>
        <p>覆盖登录、看板查看、门店/网络绑定、接单、配货、发货、签收、邀请码刷新与作废、库存效期变更。</p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">累计 {{ dashboard?.audit_summary?.total ?? total }} 条 · 今日 {{ dashboard?.audit_summary?.today ?? 0 }} 条</span>
        <el-button :loading="loadingAudit" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card"><span>审计总数</span><strong>{{ total }}</strong><small>当前筛选结果</small></article>
      <article class="summary-card coral"><span>今日登录</span><strong>{{ dashboard?.audit_summary?.today ?? 0 }}</strong><small>含角色与 IP</small></article>
      <article class="summary-card teal"><span>绑定类操作</span><strong>{{ (result?.action_counts?.join_store ?? 0) + (result?.action_counts?.join_supplier ?? 0) }}</strong><small>门店 + 供货网络</small></article>
      <article class="summary-card amber"><span>已作废邀请码</span><strong>{{ result?.action_counts?.revoke_invite ?? 0 }}</strong><small>关键操作强制留痕</small></article>
    </div>

    <div class="filter-card">
      <div class="filter-row">
        <label>
          <span>角色</span>
          <el-select v-model="filters.role" placeholder="全部角色" clearable size="small">
            <el-option v-for="item in ROLE_OPTIONS" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </label>
        <label>
          <span>门店</span>
          <el-select v-model="filters.store_id" placeholder="全部门店" clearable size="small">
            <el-option v-for="store in dashboard?.stores || []" :key="store.id" :label="store.name" :value="store.id" />
          </el-select>
        </label>
        <label>
          <span>操作类型</span>
          <el-select v-model="filters.action" placeholder="全部操作" clearable size="small">
            <el-option v-for="item in ACTION_OPTIONS" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </label>
        <label>
          <span>结果</span>
          <el-select v-model="filters.result" placeholder="全部结果" clearable size="small">
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
          </el-select>
        </label>
        <label class="date-field">
          <span>日期</span>
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            size="small"
            style="width: 100%"
          />
        </label>
        <label class="keyword-field">
          <span>关键词</span>
          <el-input v-model="filters.keyword" placeholder="用户 / 单号 / 门店 / 批次" clearable size="small" @keyup.enter="search" />
        </label>
      </div>
      <div class="filter-actions">
        <el-button size="small" @click="reset">重置</el-button>
        <el-button size="small" type="primary" @click="search">查询</el-button>
      </div>
    </div>

    <div class="audit-card">
      <div class="audit-table">
        <div class="audit-head">
          <span>时间</span>
          <span>用户 / 角色</span>
          <span>门店 / 网络</span>
          <span>操作</span>
          <span>对象</span>
          <span>结果</span>
          <span>详情 / IP</span>
        </div>
        <div class="audit-list">
          <article v-for="item in items" :key="item.id" class="audit-row">
            <span class="time-cell">{{ formatTime(item.created_at) }}</span>
            <span class="user-cell">
              <b>{{ item.username }}</b>
              <small>{{ item.role_label }}<template v-if="item.user_id"> · #{{ item.user_id }}</template></small>
            </span>
            <span class="scope-cell">
              <b>{{ item.store_name || item.supplier_name || '全局' }}</b>
              <small v-if="item.store_name && item.supplier_name">{{ item.supplier_name }}</small>
              <small v-else>{{ item.supplier_name ? '供货网络' : '指挥台' }}</small>
            </span>
            <span class="action-cell">
              <b>{{ item.action_label }}</b>
              <small>{{ item.action }}</small>
            </span>
            <span class="object-cell">
              <button v-if="item.object_no" type="button" @click="copyObject(item.object_no)">
                {{ item.object_no }} <el-icon><CopyDocument /></el-icon>
              </button>
              <small>{{ item.object_type || '—' }}<template v-if="item.object_id"> · #{{ item.object_id }}</template></small>
            </span>
            <span class="result-cell">
              <span class="result-tag" :class="resultTone(item.result)">{{ item.result === 'success' ? '成功' : '失败' }}</span>
            </span>
            <span class="detail-cell">
              <b>{{ item.detail || '—' }}</b>
              <small>{{ item.ip || '无 IP 记录' }}</small>
            </span>
          </article>
          <p v-if="!items.length && !loadingAudit" class="empty-line">当前筛选条件下没有审计日志。</p>
        </div>
      </div>
      <footer class="audit-foot">
        <span>共 {{ total }} 条 · 每页 {{ filters.per_page }} 条</span>
        <el-pagination
          :current-page="filters.page"
          :page-size="filters.per_page"
          :page-sizes="[10, 20, 50, 100]"
          :total="total"
          layout="sizes, prev, pager, next"
          small
          @current-change="changePage"
          @size-change="changeSize"
        />
      </footer>
    </div>

    <aside class="audit-note">
      <el-icon><Lock /></el-icon>
      审计日志仅指挥台可见；门店与供货商无法读取全局日志，后端会按角色返回 403。
    </aside>
  </section>
</template>

<style scoped>
.audit-panel { display: flex; flex-direction: column; gap: 12px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 800px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.summary-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; }
.summary-card { padding: 11px 13px; border: 1px solid #e1ece5; border-radius: 12px; background: #fff; }
.summary-card span { color: #718b7c; font-size: 9px; }
.summary-card strong { display: block; margin: 4px 0 1px; color: #173f2f; font-size: 22px; font-weight: 760; }
.summary-card small { color: #9bada2; font-size: 8px; }
.summary-card.coral { border-color: #f3d1c8; background: #fff9f7; }
.summary-card.teal { border-color: #cfe9dc; background: #f6fdf9; }
.summary-card.amber { border-color: #f0e2c4; background: #fffcf5; }
.filter-card { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 11px; border: 1px solid #e0ebe4; border-radius: 12px; background: #fff; }
.filter-row { display: flex; flex: 1; flex-wrap: wrap; gap: 9px; }
.filter-row label { display: flex; min-width: 120px; flex-direction: column; gap: 3px; }
.filter-row label > span { color: #7e9688; font-size: 8px; }
.filter-row :deep(.el-select) { width: 130px; }
.date-field { min-width: 220px !important; }
.keyword-field { min-width: 180px !important; }
.filter-actions { display: flex; gap: 5px; }
.audit-card { border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; overflow: hidden; }
.audit-head, .audit-row { display: grid; grid-template-columns: 0.85fr 0.85fr 1.05fr 0.85fr 0.95fr 0.5fr 1.5fr; gap: 8px; align-items: center; padding: 8px 12px; }
.audit-head { color: #8da095; background: #fafdfb; font-size: 8px; }
.audit-list { display: flex; flex-direction: column; }
.audit-row { border-top: 1px solid #f0f5f2; font-size: 8px; }
.audit-row:hover { background: #fbfdfb; }
.time-cell { color: #748c7d; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 8px; }
.user-cell, .scope-cell, .action-cell, .object-cell, .detail-cell { display: flex; min-width: 0; flex-direction: column; gap: 2px; }
.audit-row b { overflow: hidden; color: #345842; font-size: 9px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.audit-row small { overflow: hidden; color: #98aa9e; font-size: 7px; text-overflow: ellipsis; white-space: nowrap; }
.object-cell button { display: flex; align-items: center; gap: 2px; padding: 0; border: 0; overflow: hidden; color: #1b7356; background: transparent; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 8px; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.result-tag { padding: 2px 6px; border-radius: 999px; font-size: 8px; font-weight: 650; }
.result-tag.success { color: #1f7b59; background: #e2f6ec; }
.result-tag.failed { color: #b0543d; background: #fff0eb; }
.detail-cell b { color: #6f8879; font-weight: 500; }
.audit-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 12px; border-top: 1px solid #edf3ef; color: #91a598; font-size: 8px; }
.empty-line { padding: 30px; color: #9bada2; font-size: 10px; text-align: center; }
.audit-note { display: flex; align-items: center; gap: 6px; padding: 8px 10px; border-radius: 8px; color: #7d9186; background: #f5faf7; font-size: 8px; }

@media (max-width: 1100px) {
  .summary-grid { grid-template-columns: repeat(2, 1fr); }
  .audit-head { display: none; }
  .audit-row { grid-template-columns: 1fr 1fr; }
}

@media (max-width: 680px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid { grid-template-columns: 1fr; }
  .filter-row { flex-direction: column; }
  .filter-row label, .filter-row :deep(.el-select), .date-field, .keyword-field { width: 100%; min-width: 0 !important; }
  .audit-row { grid-template-columns: 1fr; }
}
</style>
