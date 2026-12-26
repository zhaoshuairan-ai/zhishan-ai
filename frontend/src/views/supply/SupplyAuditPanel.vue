<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyAuditList, SupplyAuditLog, SupplyDashboard } from '@/api/types'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  mode?: 'admin' | 'supplier'
}>()

const emit = defineEmits<{
  refresh: []
}>()

const isSupplierScope = computed(() => props.mode === 'supplier')
const scope = computed(() =>
  isSupplierScope.value
    ? { role: 'supplier' as const }
    : { role: 'admin' as const },
)
const result = ref<SupplyAuditList | null>(null)
const loadingAudit = ref(false)
const dateRange = ref<[string, string] | null>(null)
const detailOpen = ref(false)
const viewing = ref<SupplyAuditLog | null>(null)
const exporting = ref(false)
const filters = reactive({
  scope_type: '' as '' | 'global' | 'store' | 'supplier',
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
  view_order: '查看要货单',
  view_store: '查看门店',
  view_batch: '查看批次',
  create_invite: '生成邀请码',
  refresh_invite: '重置邀请码',
  revoke_invite: '作废邀请码',
  join_store: '绑定门店',
  join_supplier: '绑定供货网络',
  bind_enterprise: '账号绑定企业',
  assign_enterprise: '分配企业身份',
  request_unbind: '申请解绑',
  self_service_unbind: '门店自助解绑',
  approve_unbind_request: '通过解绑申请',
  reject_unbind_request: '驳回解绑申请',
  withdraw_unbind_request: '撤回解绑申请',
  comment_binding_request: '提交绑定处理意见',
  set_binding_approval_mode: '切换绑定审批模式',
  update_binding_approval_mode: '切换绑定审批模式',
  force_unbind: '总部强制解绑',
  forbidden: '越权拦截',
  unbind_store: '移除门店绑定',
  create_request: '提交要货',
  update_request: '修改要货',
  withdraw_request: '撤回要货',
  accept_request: '确认接单',
  allocate_request: '确认配货',
  ship_request: '发货',
  update_logistics: '补录物流信息',
  receive_request: '门店签收',
  update_inventory: '修改库存效期',
  reset_demo: '重置演示数据',
  review_custom_ingredient: '审核自定义食材',
}

const OBJECT_TYPE_LABELS: Record<string, string> = {
  binding_request: '申请单',
  request: '要货单',
  invite: '邀请码',
  store: '门店',
  supplier: '供货网络',
  batch: '批次',
  dashboard: '看板',
  session: '登录会话',
  inventory: '库存',
  account: '企业账号',
  store_application: '门店绑定申请',
  custom_ingredient: '自定义食材',
  system: '系统',
}

const ACTION_OPTIONS = computed(() => {
  const base = result.value?.actions || ACTION_LABELS
  return Object.entries(base)
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'))
})

const ROLE_OPTIONS = [
  { value: 'admin', label: '总部指挥台' },
  { value: 'supplier', label: '供货商' },
  { value: 'store', label: '门店' },
]

const SCOPE_OPTIONS = [
  { value: '', label: '全部范围' },
  { value: 'global', label: '全局 / 平台' },
  { value: 'store', label: '门店节点' },
  { value: 'supplier', label: '供货网络' },
]

const items = computed(() => result.value?.items || [])
const total = computed(() => result.value?.total || 0)
const summary = computed(() => {
  const source = result.value?.summary
  const fallback = props.dashboard?.audit_summary
  return {
    total: source?.total ?? fallback?.total ?? 0,
    operationsToday: source?.operations_today ?? fallback?.operations_today ?? fallback?.today ?? 0,
    loginsToday: source?.logins_today ?? fallback?.logins_today ?? 0,
    bindingOperations: source?.binding_operations ?? fallback?.binding_operations ?? 0,
    revokedInvites: source?.revoked_invites ?? fallback?.revoked_invites ?? 0,
  }
})
const currentSummaryLabel = computed(() => {
  if (isSupplierScope.value) return '本网络范围'
  if (filters.scope_type === 'global') return '全局范围'
  if (filters.scope_type === 'store') return '门店范围'
  if (filters.scope_type === 'supplier') return '供货网络范围'
  return '全部范围'
})

function formatTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19).replace('T', ' ')
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')} ${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}:${String(date.getSeconds()).padStart(2, '0')}`
}

function userDisplay(item: SupplyAuditLog): string {
  return item.username === 'demo' ? '张三' : item.username || '系统'
}

function roleDisplay(item: SupplyAuditLog): string {
  if (item.role === 'admin') return '总部指挥台'
  if (item.role === 'store') return '门店'
  if (item.role === 'supplier') return '供货商'
  return item.role_label || item.role || '未记录'
}

function nodeDisplay(item: SupplyAuditLog): { title: string; sub: string } {
  if (item.store_name) {
    return { title: item.store_name, sub: item.supplier_name || '门店节点' }
  }
  if (item.supplier_name) {
    return { title: item.supplier_name, sub: '供货网络（网络级）' }
  }
  return { title: '全局 / 平台', sub: '指挥台全局范围' }
}

function actionLabel(item: SupplyAuditLog): string {
  return item.action_label || ACTION_LABELS[item.action] || '其他操作'
}

function objectTypeLabel(item: SupplyAuditLog): string {
  if (!item.object_type) return '—'
  return OBJECT_TYPE_LABELS[item.object_type] || '业务对象'
}

function objectDisplay(item: SupplyAuditLog): { title: string; sub: string; raw: string } {
  const typeLabel = objectTypeLabel(item)
  const no = item.object_no || ''
  const raw = [item.object_type || '', no, item.object_id ? `#${item.object_id}` : '']
    .filter(Boolean)
    .join(' · ')
  if (!no) {
    return { title: typeLabel, sub: item.object_id ? `对象 ID #${item.object_id}` : '无对象编号', raw }
  }
  if (item.object_type === 'store') {
    return { title: `门店 ${item.store_name || no}`, sub: no, raw }
  }
  if (item.object_type === 'supplier') {
    return { title: `供货网络 ${item.supplier_name || no}`, sub: no, raw }
  }
  if (item.object_type === 'binding_request') {
    return { title: `申请单 ${no}`, sub: '绑定 / 解绑申请', raw }
  }
  return {
    title: `${typeLabel} ${no}`,
    sub: item.object_id ? `对象 ID #${item.object_id}` : typeLabel,
    raw,
  }
}

function resultKind(item: SupplyAuditLog): { key: string; label: string } {
  if (item.result === 'success') return { key: 'success', label: '成功' }
  const detail = item.detail || ''
  if (/拒绝|403|类型隔离|权限|禁止/.test(detail)) return { key: 'refused', label: '已拒绝' }
  return { key: 'failed', label: '失败' }
}

function beforeAfter(item: SupplyAuditLog): { before: string; after: string } {
  const action = item.action
  if (action === 'login') {
    return {
      before: '未建立企业版会话',
      after: `已建立 ${item.role_label || item.role} 会话，仅加载授权范围`,
    }
  }
  if (action === 'join_store' || action === 'join_supplier' || action === 'assign_enterprise') {
    return {
      before: '普通账号 / 未绑定企业身份',
      after: `已绑定${item.store_name ? `门店「${item.store_name}」` : item.supplier_name ? `网络「${item.supplier_name}」` : '企业身份'}`,
    }
  }
  if (action === 'unbind_store') {
    return {
      before: `门店「${item.store_name || item.object_no}」处于绑定状态`,
      after: '绑定已解除；历史订单、库存与审计保留，新要货停止',
    }
  }
  if (action === 'revoke_invite') {
    return {
      before: `邀请码 ${item.object_no} 可用于新绑定`,
      after: '已作废，不可用于新绑定；已绑定关系与历史保留',
    }
  }
  if (action === 'refresh_invite') {
    return {
      before: `邀请码 ${item.object_no} 原有效期 / 余量`,
      after: '有效期或余量已重置；邀请码与绑定关系不变',
    }
  }
  if (action === 'create_invite') {
    return {
      before: '未生成邀请码',
      after: `已生成 ${item.object_no}，类型与网络写入审计`,
    }
  }
  if (['accept_request', 'allocate_request', 'ship_request', 'receive_request'].includes(action)) {
    return {
      before: '上一流转节点',
      after: `已执行「${actionLabel(item)}」，对象 ${item.object_no || '—'}`,
    }
  }
  if (action === 'update_inventory') {
    return {
      before: '原库存 / 效期数据',
      after: `已更新批次 ${item.object_no || '—'} 的库存或效期记录`,
    }
  }
  if (action === 'reset_demo') {
    return {
      before: '重置前演示数据',
      after: '门店、要货、邀请码与审计基线已恢复',
    }
  }
  return {
    before: objectDisplay(item).title || '操作前状态',
    after: `已记录「${actionLabel(item)}」`,
  }
}

async function load(): Promise<void> {
  loadingAudit.value = true
  try {
    result.value = await supplyApi.auditLogs(
      {
        scope_type: filters.scope_type,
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
      scope.value,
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
  filters.scope_type = ''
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

function openDetail(item: SupplyAuditLog): void {
  viewing.value = item
  detailOpen.value = true
}

async function copyObject(value: string): Promise<void> {
  if (!value) return
  try {
    await navigator.clipboard.writeText(value)
    ElMessage.success(`已复制 ${value}`)
  } catch {
    ElMessage.info(`请手动复制：${value}`)
  }
}

function csvEscape(value: string | number | null | undefined): string {
  const text = String(value ?? '')
  return `"${text.replace(/"/g, '""')}"`
}

async function exportCsv(): Promise<void> {
  exporting.value = true
  try {
    const data = await supplyApi.auditLogs(
      {
        scope_type: filters.scope_type,
        audit_role: filters.role,
        store_id: filters.store_id || undefined,
        action: filters.action,
        result: filters.result,
        keyword: filters.keyword.trim(),
        date_from: dateRange.value?.[0],
        date_to: dateRange.value?.[1],
        page: 1,
        per_page: 500,
      },
      scope.value,
    )
    const header = ['时间', '操作人', '角色', '范围节点', '操作', '操作代码', '对象', '对象类型', '对象编号', '对象ID', '结果', '失败原因/详情', 'IP', 'UA']
    const rows = data.items.map((item) => [
      formatTime(item.created_at),
      userDisplay(item),
      roleDisplay(item),
      `${nodeDisplay(item).title} · ${nodeDisplay(item).sub}`,
      actionLabel(item),
      item.action,
      objectDisplay(item).title,
      objectTypeLabel(item),
      item.object_no,
      item.object_id ?? '',
      resultKind(item).label,
      item.detail,
      item.ip,
      item.user_agent || '',
    ])
    const csv = `\uFEFF${[header, ...rows].map((row) => row.map(csvEscape).join(',')).join('\r\n')}`
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `企业版审计日志-${new Date().toISOString().slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
    ElMessage.success(`已导出 ${data.items.length} 条（当前筛选，最多 500 条）`)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '导出失败')
  } finally {
    exporting.value = false
  }
}

onMounted(load)
</script>

<template>
  <section id="supply-audit" class="audit-panel">
    <header class="panel-head">
      <div>
        <span class="kicker">{{ isSupplierScope ? 'NETWORK AUDIT · 本网络操作留痕' : 'AUDIT TRAIL · 全链路操作审计' }}</span>
        <h2>{{ isSupplierScope ? '本网络审计' : '审计日志' }}</h2>
        <p>
          {{
            isSupplierScope
              ? '只读展示本供货网络及绑定门店的接单、配货、发货、签收、绑定申请与邀请码操作；不读取其他网络或指挥台全局日志。'
              : '覆盖登录、看板与详情查看、门店/网络绑定、接单、配货、发货、签收、邀请码刷新与作废、库存变动。'
          }}
        </p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">累计 {{ summary.total }} 条 · 今日 {{ summary.operationsToday }} 条</span>
        <el-button :loading="loadingAudit" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button>
        <el-button :loading="exporting" @click="exportCsv"><el-icon><Download /></el-icon>导出 CSV</el-button>
      </div>
    </header>

    <div class="summary-grid">
      <article class="summary-card">
        <span>审计累计</span><strong>{{ summary.total }}</strong>
        <small>{{ isSupplierScope ? '仅本网络 + 绑定门店' : '重置演示后基线 49 条' }}</small>
      </article>
      <article class="summary-card coral">
        <span>今日新增操作</span><strong>{{ summary.operationsToday }}</strong><small>含重置、登录与身份切换</small>
      </article>
      <article class="summary-card blue">
        <span>今日登录 / 切换身份</span><strong>{{ summary.loginsToday }}</strong><small>按账号、角色、IP 留痕</small>
      </article>
      <article class="summary-card teal">
        <span>绑定类操作</span><strong>{{ summary.bindingOperations }}</strong><small>门店 + 供货网络</small>
      </article>
      <article class="summary-card amber">
        <span>已作废邀请码</span><strong>{{ summary.revokedInvites }}</strong><small>作废不可恢复，记录保留</small>
      </article>
    </div>

    <div class="filter-card">
      <div class="filter-row">
        <label v-if="!isSupplierScope">
          <span>范围 / 节点</span>
          <el-select v-model="filters.scope_type" placeholder="全部范围" size="small">
            <el-option v-for="item in SCOPE_OPTIONS" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </label>
        <label v-if="!isSupplierScope">
          <span>角色</span>
          <el-select v-model="filters.role" placeholder="全部角色" clearable size="small">
            <el-option v-for="item in ROLE_OPTIONS" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </label>
        <label v-if="!isSupplierScope">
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
        <span class="filter-result-note">{{ currentSummaryLabel }} · 当前筛选 {{ total }} 条</span>
        <el-button size="small" @click="reset">重置</el-button>
        <el-button size="small" type="primary" @click="search">查询</el-button>
      </div>
    </div>

    <div class="audit-card">
      <div class="audit-table">
        <div class="audit-head">
          <span>时间</span>
          <span>操作人</span>
          <span>角色</span>
          <span>范围 / 节点</span>
          <span>操作</span>
          <span>对象</span>
          <span>结果</span>
          <span>详情 / IP</span>
        </div>
        <div class="audit-list">
          <article v-for="item in items" :key="item.id" class="audit-row" @click="openDetail(item)">
            <span class="time-cell">{{ formatTime(item.created_at) }}</span>
            <span class="user-cell">
              <b>{{ userDisplay(item) }}</b>
            </span>
            <span class="role-cell">
              <b>{{ roleDisplay(item) }}</b>
            </span>
            <span class="scope-cell">
              <b>{{ nodeDisplay(item).title }}</b>
              <small>{{ nodeDisplay(item).sub }}</small>
            </span>
            <span class="action-cell">
              <b>{{ actionLabel(item) }}</b>
              <small>{{ item.action }}</small>
            </span>
            <span class="object-cell" :title="objectDisplay(item).raw">
              <button v-if="item.object_no" type="button" @click.stop="copyObject(item.object_no)">
                {{ objectDisplay(item).title }} <el-icon><CopyDocument /></el-icon>
              </button>
              <b v-else>{{ objectDisplay(item).title }}</b>
              <small>{{ objectDisplay(item).sub }}</small>
            </span>
            <span class="result-cell">
              <span class="result-tag" :class="resultKind(item).key">{{ resultKind(item).label }}</span>
            </span>
            <span class="detail-cell">
              <b>{{ item.detail || '—' }}</b>
              <small>{{ item.ip || '无 IP 记录' }} · 点击查看详情</small>
            </span>
          </article>
          <p v-if="!items.length && !loadingAudit" class="empty-line">当前筛选条件下没有审计日志。</p>
        </div>
      </div>
      <footer class="audit-foot">
        <span>共 {{ total }} 条 · 每页 {{ filters.per_page }} 条 · 第 {{ filters.page }} / {{ result?.pages || 1 }} 页</span>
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
      {{
        isSupplierScope
          ? '本网络审计只读，只展示当前供货网络及绑定门店记录；其他网络与指挥台全局日志不可读。'
          : '全局审计仅指挥台可见；门店与供货商的网络审计按 supplier_id 隔离，后端按角色过滤。'
      }}
      成功 / 失败 / 已拒绝分别着色，失败原因保留在详情中。
    </aside>

    <el-drawer v-model="detailOpen" title="审计详情" size="480px" class="supply-drawer">
      <div v-if="viewing" class="detail-body">
        <div class="detail-head">
          <div>
            <span>{{ formatTime(viewing.created_at) }}</span>
            <h3>{{ actionLabel(viewing) }} <small>{{ viewing.action }}</small></h3>
          </div>
          <span class="result-tag" :class="resultKind(viewing).key">{{ resultKind(viewing).label }}</span>
        </div>
        <dl class="detail-grid">
          <div><dt>操作人</dt><dd>{{ userDisplay(viewing) }}</dd></div>
          <div><dt>角色</dt><dd>{{ roleDisplay(viewing) }}</dd></div>
          <div><dt>范围节点</dt><dd>{{ nodeDisplay(viewing).title }} · {{ nodeDisplay(viewing).sub }}</dd></div>
          <div><dt>门店 ID</dt><dd>{{ viewing.store_id ?? '—（非门店节点）' }}</dd></div>
          <div><dt>供货网络 ID</dt><dd>{{ viewing.supplier_id ?? '—（非网络节点）' }}</dd></div>
          <div><dt>对象</dt><dd>{{ objectDisplay(viewing).title }}<template v-if="objectDisplay(viewing).sub"> · {{ objectDisplay(viewing).sub }}</template></dd></div>
          <div><dt>对象 ID</dt><dd>{{ viewing.object_id ?? '—' }}</dd></div>
          <div><dt>IP</dt><dd>{{ viewing.ip || '未记录' }}</dd></div>
          <div class="wide"><dt>UA</dt><dd>{{ viewing.user_agent || '未单独采集' }}</dd></div>
        </dl>
        <div class="change-summary">
          <span class="summary-title">变更前后摘要</span>
          <div><em>变更前</em><p>{{ beforeAfter(viewing).before }}</p></div>
          <div><em>变更后</em><p>{{ beforeAfter(viewing).after }}</p></div>
        </div>
        <div class="detail-reason" :class="{ failed: viewing.result !== 'success' }">
          <span>{{ viewing.result === 'success' ? '操作详情' : '失败原因 / 操作详情' }}</span>
          <p>{{ viewing.detail || '无补充说明' }}</p>
        </div>
        <p class="detail-footnote">
          审计记录为只读快照，不可删除或修改；如需追责或导出，可使用列表右上角「导出 CSV」。
        </p>
      </div>
    </el-drawer>
  </section>
</template>

<style scoped>
.audit-panel { display: flex; flex-direction: column; gap: 11px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #6e9b83; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(22px, 1.9vw, 29px); font-weight: 760; }
.panel-head p { max-width: 820px; margin: 0; color: #6f897b; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #315d48; background: #eff8f3; font-size: 9px; font-weight: 650; }
.summary-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 8px; }
.summary-card { padding: 10px 12px; border: 1px solid #e1ece5; border-radius: 12px; background: #fff; }
.summary-card span { color: #668172; font-size: 8.5px; }
.summary-card strong { display: block; margin: 4px 0 1px; color: #173f2f; font-size: 22px; font-weight: 760; }
.summary-card small { color: #8fa497; font-size: 8px; line-height: 1.45; }
.summary-card.coral { border-color: #f3d1c8; background: #fff9f7; }
.summary-card.blue { border-color: #d3e2f3; background: #f7fbff; }
.summary-card.teal { border-color: #cfe9dc; background: #f6fdf9; }
.summary-card.amber { border-color: #f0e2c4; background: #fffcf5; }
.filter-card { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px; border: 1px solid #e0ebe4; border-radius: 12px; background: #fff; }
.filter-row { display: flex; flex: 1; flex-wrap: wrap; gap: 8px; }
.filter-row label { display: flex; min-width: 118px; flex-direction: column; gap: 3px; }
.filter-row label > span { color: #718b7d; font-size: 8px; }
.filter-row :deep(.el-select) { width: 130px; }
.date-field { min-width: 218px !important; }
.keyword-field { min-width: 176px !important; }
.filter-actions { display: flex; align-items: center; gap: 5px; }
.filter-result-note { margin-right: 4px; color: #8da095; font-size: 8px; }
.audit-card { border: 1px solid #e0ebe4; border-radius: 14px; background: #fff; overflow: hidden; }
.audit-head, .audit-row { display: grid; grid-template-columns: 0.82fr 0.82fr 0.78fr 1.05fr 0.9fr 1.35fr 0.52fr 1.4fr; gap: 7px; align-items: center; padding: 8px 12px; }
.audit-head { color: #718b7d; background: #f4fbf7; font-size: 8px; font-weight: 650; }
.audit-list { display: flex; flex-direction: column; }
.audit-row { border-top: 1px solid #f0f5f2; font-size: 8px; cursor: pointer; }
.audit-row:hover { background: #f9fdfa; }
.time-cell { color: #6f8879; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 8px; }
.user-cell, .role-cell, .scope-cell, .action-cell, .object-cell, .detail-cell { display: flex; min-width: 0; flex-direction: column; gap: 2px; }
.audit-row b { overflow: hidden; color: #345842; font-size: 9px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.audit-row small { overflow: hidden; color: #8ea397; font-size: 7px; text-overflow: ellipsis; white-space: nowrap; }
.object-cell button { display: flex; align-items: center; gap: 2px; padding: 0; border: 0; overflow: hidden; color: #1b7356; background: transparent; font-family: inherit; font-size: 8.5px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.result-tag { display: inline-block; width: fit-content; padding: 2px 6px; border-radius: 999px; font-size: 8px; font-weight: 650; white-space: nowrap; }
.result-tag.success { color: #1f7b59; background: #e2f6ec; }
.result-tag.failed { color: #aa4935; background: #fff0eb; }
.result-tag.refused { color: #8a5d14; background: #fff3d4; }
.detail-cell b { color: #607b6b; font-weight: 500; }
.audit-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 8px 12px; border-top: 1px solid #edf3ef; color: #8da095; font-size: 8px; }
.empty-line { padding: 30px; color: #9bada2; font-size: 10px; text-align: center; }
.audit-note { display: flex; align-items: center; gap: 6px; padding: 8px 10px; border-radius: 8px; color: #6f8778; background: #f5faf7; font-size: 8.5px; line-height: 1.55; }
.detail-body { display: flex; flex-direction: column; gap: 12px; }
.detail-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 13px; border: 1px solid #dceae0; border-radius: 11px; background: #f8fcf9; }
.detail-head span { color: #7e9487; font-size: 8.5px; }
.detail-head h3 { margin: 4px 0 0; color: #1d4c36; font-size: 15px; }
.detail-head h3 small { margin-left: 5px; color: #8da095; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 8px; font-weight: 500; }
.detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 14px; margin: 0; }
.detail-grid div { padding: 7px 0; border-bottom: 1px dashed #e7f0ea; }
.detail-grid div.wide { grid-column: 1 / -1; }
.detail-grid dt { color: #859b8d; font-size: 8px; }
.detail-grid dd { margin: 3px 0 0; color: #325441; font-size: 9px; line-height: 1.5; word-break: break-all; }
.change-summary { padding: 11px; border: 1px dashed #d5e7db; border-radius: 10px; background: #fbfefc; }
.summary-title { display: block; margin-bottom: 6px; color: #5d7c69; font-size: 8.5px; font-weight: 700; }
.change-summary div { display: flex; gap: 8px; padding: 4px 0; }
.change-summary em { flex: 0 0 44px; color: #879d90; font-size: 8.5px; font-style: normal; }
.change-summary p { margin: 0; color: #325441; font-size: 9px; line-height: 1.55; }
.detail-reason { padding: 10px; border-radius: 9px; background: #f5faf7; }
.detail-reason.failed { background: #fff8f5; border: 1px solid #f2d9cf; }
.detail-reason span { color: #7e9487; font-size: 8.5px; font-weight: 700; }
.detail-reason.failed span { color: #9f523d; }
.detail-reason p { margin: 5px 0 0; color: #315541; font-size: 9.5px; line-height: 1.6; }
.detail-footnote { margin: 0; color: #91a598; font-size: 8px; line-height: 1.55; }

@media (max-width: 1200px) {
  .summary-grid { grid-template-columns: repeat(3, 1fr); }
}

@media (max-width: 1100px) {
  .audit-head { display: none; }
  .audit-row { grid-template-columns: 1fr 1fr; }
}

@media (max-width: 680px) {
  .panel-head { flex-direction: column; align-items: flex-start; }
  .summary-grid { grid-template-columns: 1fr 1fr; }
  .filter-row { flex-direction: column; }
  .filter-row label, .filter-row :deep(.el-select), .date-field, .keyword-field { width: 100%; min-width: 0 !important; }
  .audit-row { grid-template-columns: 1fr; }
  .detail-grid { grid-template-columns: 1fr; }
  .audit-foot { align-items: flex-start; flex-direction: column; }
}
</style>
