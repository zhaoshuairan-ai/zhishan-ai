<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type {
  SupplyAllocatePayload,
  SupplyCreateRequestPayload,
  SupplyDashboard,
  SupplyInventory,
  SupplyMetrics,
  SupplyRequest,
  SupplyRequestStatus,
  SupplyRole,
  SupplyStockStatus,
} from '@/api/types'
import { useSupplyPortalStore, type SupplyPortalView } from '@/stores/supplyPortal'
import { switchSupplyDemo } from '@/utils/supplySession'
import { localDateTimeToIso } from '@/utils/supply'
import { isForbidden, notifyPermissionOnce } from '@/utils/notice'
import SupplyApprovalPanel from './supply/SupplyApprovalPanel.vue'
import SupplyAuditPanel from './supply/SupplyAuditPanel.vue'
import SupplyCommandOverviewPanel from './supply/SupplyCommandOverviewPanel.vue'
import SupplyInviteManagerPanel from './supply/SupplyInviteManagerPanel.vue'
import SupplyNetworkPanel from './supply/SupplyNetworkPanel.vue'
import SupplyReceiptPanel from './supply/SupplyReceiptPanel.vue'
import SupplyStoreOverviewPanel from './supply/SupplyStoreOverviewPanel.vue'
import SupplyStorePanel from './supply/SupplyStorePanel.vue'
import SupplySupplierCollaborationPanel from './supply/SupplySupplierCollaborationPanel.vue'
import SupplySupplierLogisticsTracePanel from './supply/SupplySupplierLogisticsTracePanel.vue'
import SupplySupplierOverviewPanel from './supply/SupplySupplierOverviewPanel.vue'
import SupplySupplierPanel from './supply/SupplySupplierPanel.vue'
import SupplyTracePanel from './supply/SupplyTracePanel.vue'
import SupplyUnboundGuide from '@/components/SupplyUnboundGuide.vue'

const route = useRoute()
const router = useRouter()
const portal = useSupplyPortalStore()
const { role } = storeToRefs(portal)
const storePanelKey = ref(0)

const VIEWS: SupplyPortalView[] = [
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

const rawView = computed<SupplyPortalView>(() => {
  const raw = String(route.query.view || '')
  return VIEWS.includes(raw as SupplyPortalView) ? (raw as SupplyPortalView) : 'overview'
})

const activeView = computed<SupplyPortalView>(() => {
  const raw = rawView.value
  if (role.value !== 'supplier') return raw
  // 旧链接兼容：合并后的供货商路由在内部统一到 4 个一级页面。
  if (raw === 'supplier-fulfillment') return 'supplier-orders'
  if (raw === 'supplier-requests' || raw === 'supplier-bind') return 'supplier-network'
  if (raw === 'trace') return 'supplier-logistics'
  return raw
})

const supplierOrderStatus = computed<'all' | SupplyRequestStatus>(() => {
  const requested = String(route.query.status || '')
  if (requested === 'all') return 'all'
  if (['pending', 'accepted', 'allocating', 'shipped', 'received'].includes(requested)) {
    return requested as SupplyRequestStatus
  }
  if (rawView.value === 'supplier-fulfillment') return 'all'
  return 'pending'
})

const supplierLogisticsTab = computed<'logistics' | 'batches'>(() => {
  const tab = String(route.query.supplier_tab || route.query.tab || '')
  if (tab === 'batches' || rawView.value === 'trace') return 'batches'
  return 'logistics'
})

const supplierCollaborationTab = computed<'stores' | 'requests'>(() =>
  rawView.value === 'supplier-requests' ||
  String(route.query.supplier_tab || route.query.tab || '') === 'requests'
    ? 'requests'
    : 'stores',
)

const storeFilter = computed<'all' | number>({
  get: () => portal.storeId,
  set: (value) => portal.setStore(value),
})

const traceFocusBatch = computed(() => String(route.query.batch || ''))
const traceFocusStatus = computed(() => String(route.query.batch_status || ''))
const receiptFocusBatch = computed(() => String(route.query.receipt_batch || ''))
const receiptFocusRequest = computed(() => Number(route.query.receipt_request || 0))

const pantryPrefillItems = computed(() =>
  String(route.query.items || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 12),
)

const ROLE_VIEWS: Record<'store' | 'supplier' | 'admin', SupplyPortalView[]> = {
  store: ['overview', 'store', 'receipt', 'trace'],
  supplier: ['overview', 'supplier', 'supplier-orders', 'supplier-logistics', 'supplier-network', 'audit'],
  admin: ['overview', 'command-invites', 'command-network', 'command-approvals', 'audit', 'binding'],
}

const sessionLoading = ref(true)
const sessionReady = ref(false)
const sessionError = ref('')

const onboardingRequired = computed(
  () => portal.identity?.onboarding_required === true,
)

function canAccess(view: SupplyPortalView): boolean {
  return (ROLE_VIEWS[role.value] || []).includes(view)
}

function defaultViewForRole(): SupplyPortalView {
  return 'overview'
}

const dashboard = ref<SupplyDashboard | null>(null)
const loading = ref(true)
const refreshing = ref(false)
const loadError = ref('')
const actionLoading = ref(false)

const statusFilter = ref<'all' | SupplyRequestStatus>('all')
const storeInitialStatus = ref<'all' | SupplyRequestStatus>('all')
const urgencyOnly = ref(false)
const query = ref('')

const detailOpen = ref(false)
const selected = ref<SupplyRequest | null>(null)

const createOpen = ref(false)
const creating = ref(false)
const allocateOpen = ref(false)
const allocating = ref(false)
const allocateTarget = ref<SupplyRequest | null>(null)

const EMPTY_METRICS: SupplyMetrics = {
  stores: 0,
  requests: 0,
  today_requests: 0,
  yesterday_requests: 0,
  today_received: 0,
  yesterday_received: 0,
  pending: 0,
  accepted: 0,
  allocating: 0,
  shipped: 0,
  received: 0,
  open_requests: 0,
  urgent_open: 0,
  shortage_open: 0,
  pending_warnings: 0,
  today_shortage: 0,
  yesterday_shortage: 0,
  inventory_alerts: 0,
  fulfillment_rate: 0,
  yesterday_fulfillment_rate: 0,
  status_distribution: [
    { key: 'pending', label: '待接单', count: 0 },
    { key: 'accepted', label: '已接单', count: 0 },
    { key: 'allocating', label: '配货中', count: 0 },
    { key: 'shipped', label: '已发货', count: 0 },
    { key: 'received', label: '已签收', count: 0 },
  ],
  trends: {
    requests: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    shortage: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    fulfillment: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
    received: { current: 0, previous: 0, value: 0, display: '0', direction: 'flat', label: '较昨日' },
  },
  inventory_value: 0,
  updated_at: '',
}

const STATUS_TONE: Record<SupplyRequestStatus, string> = {
  pending: 'amber',
  accepted: 'teal',
  allocating: 'blue',
  shipped: 'indigo',
  received: 'green',
}

const STOCK_TONE: Record<SupplyStockStatus, string> = {
  sufficient: 'green',
  low: 'amber',
  shortage: 'red',
}

const CATEGORY_TONE: Record<string, string> = {
  vegetable: 'leaf',
  fruit: 'fruit',
  meat: 'meat',
  seafood: 'sea',
  egg_dairy: 'dairy',
  staple: 'grain',
  bean: 'bean',
  condiment: 'sauce',
  other: 'other',
}

const UNIT_OPTIONS = ['kg', '箱', '袋', '桶', '盒', '份', '瓶']

function defaultExpected(): string {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  date.setHours(9, 0, 0, 0)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(
    date.getMinutes(),
  )}:00`
}

const createForm = reactive<SupplyCreateRequestPayload>({
  store_id: 1,
  ingredient_name: '',
  category: 'vegetable',
  quantity: 20,
  unit: 'kg',
  expected_at: defaultExpected(),
  urgency: 'normal',
  note: '',
})

const allocateForm = reactive<
  SupplyAllocatePayload & { note: string }
>({
  supplier_quantity: 0,
  batch_no: '',
  trace_origin: '',
  trace_code: '',
  substitute_name: '',
  note: '',
  inventory_id: null,
})

const metrics = computed<SupplyMetrics>(() => dashboard.value?.metrics ?? EMPTY_METRICS)
const stores = computed(() => dashboard.value?.stores ?? [])
const inventory = computed(() => dashboard.value?.inventory ?? [])
const requests = computed(() => dashboard.value?.requests ?? [])

const categoryOptions = computed(() => {
  const entries = Object.entries(dashboard.value?.meta?.categories ?? {})
  return entries.length
    ? entries.map(([value, label]) => ({ value, label }))
    : [
        { value: 'vegetable', label: '蔬菜' },
        { value: 'meat', label: '肉禽' },
        { value: 'seafood', label: '水产' },
        { value: 'egg_dairy', label: '蛋奶' },
        { value: 'staple', label: '主食' },
        { value: 'other', label: '其他' },
      ]
})

const statusTabs = computed(() => [
  { key: 'all' as const, label: '全部', count: metrics.value.requests },
  { key: 'pending' as const, label: '待接单', count: metrics.value.pending },
  { key: 'accepted' as const, label: '已接单', count: metrics.value.accepted },
  { key: 'allocating' as const, label: '配货中', count: metrics.value.allocating },
  { key: 'shipped' as const, label: '已发货', count: metrics.value.shipped },
  { key: 'received' as const, label: '已签收', count: metrics.value.received },
])

const filteredRequests = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return requests.value.filter((item) => {
    if (statusFilter.value !== 'all' && item.status !== statusFilter.value) return false
    if (storeFilter.value !== 'all' && item.store_id !== storeFilter.value) return false
    if (urgencyOnly.value && item.urgency !== 'urgent') return false
    if (
      keyword &&
      ![item.ingredient_name, item.request_no, item.store_name, item.supplier_name]
        .join(' ')
        .toLowerCase()
        .includes(keyword)
    ) {
      return false
    }
    return true
  })
})

const activeStore = computed(() =>
  storeFilter.value === 'all' ? null : stores.value.find((item) => item.id === storeFilter.value) ?? null,
)

const inventoryTop = computed(() =>
  [...inventory.value]
    .filter((item) => storeFilter.value === 'all' || item.store_id === storeFilter.value)
    .sort((a, b) => {
      const priority: Record<SupplyStockStatus, number> = { shortage: 0, low: 1, sufficient: 2 }
      return priority[a.stock_status] - priority[b.stock_status] || a.stock_ratio - b.stock_ratio
    })
    .slice(0, 4),
)

const exceptionRequests = computed(() =>
  requests.value
    .filter(
      (item) =>
        item.status !== 'received' &&
        (item.urgency === 'urgent' || item.stock_status === 'shortage' || Boolean(item.substitute_name)),
    )
    .slice(0, 4),
)

const canReset = computed(
  () => portal.role === 'admin' && portal.identity?.user.role === 'admin',
)
const roleActionHint = computed(() =>
  role.value === 'store' ? '提交要货后，由供货商确认配货并回传批次' : '优先处理加急单与缺货替代，再安排冷链发货',
)

const updatedLabel = computed(() => {
  if (!metrics.value.updated_at) return '—'
  return formatTime(metrics.value.updated_at)
})

const detailTimeline = computed(() => {
  const item = selected.value
  if (!item) return []
  const steps = [
    {
      label: '需求提报',
      desc: `${item.store_name} 发起 ${formatQty(item.quantity, item.unit)} 要货`,
      time: item.created_at,
      done: true,
      tone: 'green',
    },
    {
      label: '供货接单',
      desc:
        item.status === 'pending'
          ? '等待供货商接单'
          : `${item.supplier_name || '供货商'} 已接单，进入备货队列`,
      time: item.accepted_at,
      done: item.status !== 'pending',
      tone: 'teal',
    },
    {
      label: '备货配货',
      desc: item.supplier_quantity
        ? `配货 ${formatQty(item.supplier_quantity, item.unit)} · ${item.supplier_name}`
        : '等待供货商锁定库存与批次',
      time: item.packed_at,
      done: ['allocating', 'shipped', 'received'].includes(item.status),
      tone: 'blue',
    },
    {
      label: '批次发货',
      desc: item.batch_no ? `批次 ${item.batch_no}` : '待生成批次与溯源信息',
      time: item.shipped_at,
      done: Boolean(item.shipped_at) || item.status === 'shipped' || item.status === 'received',
      tone: 'indigo',
    },
    {
      label: '门店签收',
      desc: item.received_at ? `${item.store_name} 已完成验收` : '等待门店到货验收',
      time: item.received_at,
      done: item.status === 'received',
      tone: 'amber',
    },
  ]
  return steps
})

/**
 * 企业版所有端统一回顶：释放焦点，并同时复位外层页面与内部滚动容器。
 * 不再按视图查找 section 做 scrollIntoView——那正是切菜单后页面跳到中部的根因。
 */
function resetViewport(): void {
  const active = document.activeElement
  if (active instanceof HTMLElement) active.blur()
  const content = document.querySelector('.supply-content') as HTMLElement | null
  if (content) content.scrollTop = 0
  document.documentElement.scrollTop = 0
  document.body.scrollTop = 0
  window.scrollTo({ top: 0, left: 0, behavior: 'instant' as ScrollBehavior })
}

function openView(view: SupplyPortalView) {
  if (!canAccess(view)) {
    notifyPermissionOnce()
    return
  }
  portal.setView(view)
  const nextQuery = { ...route.query } as Record<string, string | string[]>
  nextQuery.view = view
  delete nextQuery.store
  delete nextQuery.status
  delete nextQuery.tab
  delete nextQuery.supplier_tab
  delete nextQuery.batch
  delete nextQuery.batch_status
  delete nextQuery.receipt_batch
  delete nextQuery.receipt_request
  // 回顶交给 route.query.view watcher，避免在组件内再做 scrollIntoView 造成二次跳动。
  void router.replace({ name: 'supply', query: nextQuery })
}

function openSupplierOrders(status: 'all' | SupplyRequestStatus = 'all'): void {
  if (!canAccess('supplier-orders')) {
    notifyPermissionOnce()
    return
  }
  portal.setView('supplier-orders')
  const nextQuery = { ...route.query } as Record<string, string | string[]>
  nextQuery.view = 'supplier-orders'
  nextQuery.status = status
  delete nextQuery.tab
  delete nextQuery.supplier_tab
  delete nextQuery.batch
  delete nextQuery.batch_status
  delete nextQuery.receipt_batch
  delete nextQuery.receipt_request
  void router.replace({ name: 'supply', query: nextQuery })
}

function openReceiptTarget(payload: { batchNo?: string; requestId?: number } = {}) {
  if (!canAccess('receipt')) {
    notifyPermissionOnce()
    return
  }
  portal.setView('receipt')
  const nextQuery = { ...route.query } as Record<string, string | string[]>
  nextQuery.view = 'receipt'
  delete nextQuery.store
  delete nextQuery.batch
  delete nextQuery.batch_status
  if (payload.batchNo) nextQuery.receipt_batch = payload.batchNo
  else delete nextQuery.receipt_batch
  if (payload.requestId) nextQuery.receipt_request = String(payload.requestId)
  else delete nextQuery.receipt_request
  void router.replace({ name: 'supply', query: nextQuery })
}

function openTraceTarget(payload: { batchNo?: string; batchStatus?: string }) {
  if (!canAccess('trace')) {
    notifyPermissionOnce()
    return
  }
  portal.setView('trace')
  const nextQuery = { ...route.query } as Record<string, string | string[]>
  nextQuery.view = 'trace'
  delete nextQuery.store
  delete nextQuery.receipt_batch
  delete nextQuery.receipt_request
  if (payload.batchNo) nextQuery.batch = payload.batchNo
  else delete nextQuery.batch
  if (payload.batchStatus) nextQuery.batch_status = payload.batchStatus
  else delete nextQuery.batch_status
  void router.replace({ name: 'supply', query: nextQuery })
}

function handleReceiptNavigate(payload: {
  view: 'trace' | 'receipt'
  batchNo?: string
  batchStatus?: string
}) {
  if (payload.view === 'trace') openTraceTarget(payload)
  else openReceiptTarget(payload)
}

function handleTraceNavigate(payload: { view: 'trace' | 'receipt'; batchNo?: string }) {
  if (payload.view === 'receipt') openReceiptTarget({ batchNo: payload.batchNo })
  else openView('trace')
}

function handleStoreNavigate(payload: {
  view: 'receipt' | 'trace'
  requestId?: number
  batchNo?: string
}) {
  if (payload.view === 'receipt') {
    openReceiptTarget({ requestId: payload.requestId, batchNo: payload.batchNo })
    return
  }
  openTraceTarget({ batchNo: payload.batchNo })
}

function handleOverviewReceipt(payload: { requestId?: number; batchNo?: string }) {
  openReceiptTarget(payload)
}

function handleOverviewTrace(payload: { batchNo?: string }) {
  openTraceTarget({ batchNo: payload.batchNo })
}

function openStoreView(view: SupplyPortalView, status?: SupplyRequestStatus): void {
  // 从本店配货进度点入时带上状态筛选；直接进店则恢复全部，避免筛选被意外继承。
  statusFilter.value = status || 'all'
  storeInitialStatus.value = status || 'all'
  openView(view)
}

let loadSequence = 0

async function load(options: { silent?: boolean } = {}) {
  // 未绑定账号连看板都不请求：后端会拒绝，前端也不展示任何旧数据。
  if (onboardingRequired.value) {
    loading.value = false
    refreshing.value = false
    return
  }
  const sequence = ++loadSequence
  if (options.silent) refreshing.value = true
  else loading.value = true
  loadError.value = ''
  try {
    const data = await supplyApi.dashboard({
      role: role.value,
      store_id: portal.storeId === 'all' ? undefined : portal.storeId,
      supplier_id:
        role.value === 'supplier' || role.value === 'admin' ? portal.supplierId : undefined,
    })
    // 身份/门店切换很快时，旧请求可能后返回；只接受最新一次请求的数据。
    if (sequence !== loadSequence) return
    dashboard.value = data
    portal.syncDashboard(data)
    syncSelected()
    openRequestFromRoute()
  } catch (error) {
    if (sequence !== loadSequence) return
    loadError.value = errorMessage(error)
    // 403 用页面内错误条说明边界，不再叠加多条红色 toast；轮询也不会反复弹。
    if (isForbidden(error)) {
      if (pollTimer !== undefined) window.clearInterval(pollTimer)
      if (pollTimer !== undefined) pollTimer = undefined
      notifyPermissionOnce('当前账号无权读取该供货网络数据，请检查绑定关系')
    } else if (!dashboard.value) {
      ElMessage.error(loadError.value)
    }
  } finally {
    if (sequence === loadSequence) {
      loading.value = false
      refreshing.value = false
    }
  }
}

async function initSession() {
  sessionLoading.value = true
  sessionError.value = ''
  try {
    const session = await supplyApi.session()
    portal.applyIdentity(session)
    if (session.onboarding_required) {
      // 保持当前账号的空白企业状态，停留在引导页；不加载任何看板/门店数据。
      sessionReady.value = true
      loading.value = false
      dashboard.value = null
      return
    }
    if (!canAccess(activeView.value)) {
      portal.setView(defaultViewForRole())
      const nextQuery = { ...route.query, view: defaultViewForRole() } as Record<string, string | string[]>
      delete nextQuery.store
      await router.replace({ name: 'supply', query: nextQuery })
    }
    sessionReady.value = true
    await load()
  } catch (error) {
    sessionError.value = errorMessage(error)
    portal.clearSession()
  } finally {
    sessionLoading.value = false
  }
}

async function onEnterpriseBound() {
  ElMessage.success('企业绑定完成，正在加载本账号的工作台')
  await initSession()
}

function syncSelected() {
  if (!selected.value) return
  const fresh = requests.value.find((item) => item.id === selected.value?.id)
  selected.value = fresh ?? null
  if (!fresh) detailOpen.value = false
}

function openRequestFromRoute() {
  const requestId = Number(route.query.request)
  if (!Number.isInteger(requestId) || requestId <= 0) return
  const item = requests.value.find((entry) => entry.id === requestId)
  if (!item) return
  openDetail(item)
  // request 只作为跨角色跳转的一次性定位参数，打开详情后从 URL 移除。
  const nextQuery = { ...route.query }
  delete nextQuery.request
  void router.replace({ name: 'supply', query: nextQuery })
}

function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message
  return '操作未完成，请稍后重试'
}

function auditView(
  objectType: 'order' | 'store' | 'batch',
  payload: { object_id?: number; object_no?: string },
) {
  // 指挥台总览/详情用于演示巡检，不把只读查看写入审计，避免“累计 49”随浏览漂移；
  // 看板与详情查看仍由种子基线覆盖并在审计页展示。
  if (role.value === 'admin') return
  void supplyApi
    .recordView(
      { object_type: objectType, ...payload },
      {
        role: role.value,
        store_id: role.value === 'store' && portal.storeId !== 'all' ? portal.storeId : undefined,
        supplier_id: role.value === 'supplier' ? portal.supplierId : undefined,
      },
    )
    .catch(() => {
      /* 查看审计失败不打断业务 */
    })
}

function openDetail(item: SupplyRequest) {
  selected.value = item
  detailOpen.value = true
  auditView('order', { object_id: item.id, object_no: item.request_no })
}

function openRequestById(id: number) {
  const item = requests.value.find((entry) => entry.id === id)
  if (item) openDetail(item)
}

const jumpingRole = ref<SupplyRole | ''>('')
const canCrossRoleJump = computed(
  () => Boolean(portal.identity?.demo_mode && portal.identity?.can_demo_switch),
)

async function jumpToRole(target: 'store' | 'supplier', item: SupplyRequest) {
  if (jumpingRole.value || !canCrossRoleJump.value) return
  jumpingRole.value = target
  try {
    // 只切换企业演示身份，订单状态保存在服务端，不在切换时重置。
    await switchSupplyDemo(target, {
      view: target === 'store' ? 'receipt' : 'supplier-orders',
      requestId: item.id,
      storeId: target === 'store' ? item.store_id : undefined,
    })
  } catch (error) {
    jumpingRole.value = ''
    ElMessage.error(errorMessage(error))
  }
}

function filterByStore(storeId: number | 'all') {
  storeFilter.value = storeFilter.value === storeId ? 'all' : storeId
}

function openCreate() {
  const preferredStore =
    storeFilter.value === 'all' ? stores.value[0]?.id : storeFilter.value
  Object.assign(createForm, {
    store_id: preferredStore ?? 1,
    ingredient_name: '',
    category: 'vegetable',
    quantity: 20,
    unit: 'kg',
    expected_at: defaultExpected(),
    urgency: 'normal',
    note: '',
  })
  createOpen.value = true
}

function suggestCategory() {
  const name = createForm.ingredient_name.trim()
  if (!name) return
  const matched = inventory.value.find(
    (item) =>
      item.ingredient_name === name &&
      (storeFilter.value === 'all' || item.store_id === storeFilter.value),
  )
  if (matched) {
    createForm.category = matched.category
    createForm.unit = matched.unit
  }
}

async function submitCreate() {
  if (!createForm.store_id) {
    ElMessage.warning('请选择要货门店')
    return
  }
  if (!createForm.ingredient_name.trim()) {
    ElMessage.warning('请填写食材名称')
    return
  }
  if (!createForm.quantity || createForm.quantity <= 0) {
    ElMessage.warning('要货数量需大于 0')
    return
  }
  if (!createForm.expected_at) {
    ElMessage.warning('请选择期望到货时间')
    return
  }
  const expected = new Date(createForm.expected_at)
  if (Number.isNaN(expected.getTime()) || expected.getTime() <= Date.now()) {
    ElMessage.warning('期望到货时间必须晚于当前时间')
    return
  }
  creating.value = true
  try {
    const result = await supplyApi.createRequest({
      ...createForm,
      ingredient_name: createForm.ingredient_name.trim(),
      expected_at: localDateTimeToIso(createForm.expected_at),
      note: createForm.note.trim(),
    })
    createOpen.value = false
    await load({ silent: true })
    if (result.request.stock_status === 'shortage') {
      ElMessage.warning(
        `要货单 ${result.request.request_no} 已提交；当前库存存在缺口，供货商将给出替代方案。`,
      )
    } else {
      ElMessage.success(`要货单 ${result.request.request_no} 已提交，等待供货商接单`)
    }
    openDetail(result.request)
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    creating.value = false
  }
}

function findSubstituteInventory(item: SupplyRequest): SupplyInventory | undefined {
  if (!item.substitute_name) return undefined
  return inventory.value.find(
    (row) => row.store_id === item.store_id && row.ingredient_name === item.substitute_name,
  )
}

function openAllocate(item: SupplyRequest) {
  const targetInventory =
    (item.substitute_name ? findSubstituteInventory(item) : undefined) ??
    inventory.value.find((row) => row.store_id === item.store_id && row.ingredient_name === item.ingredient_name) ??
    inventory.value.find((row) => row.id === item.inventory_id)
  const stamp = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  const batch = `B${stamp.getFullYear()}${pad(stamp.getMonth() + 1)}${pad(stamp.getDate())}-${String(
    item.id,
  ).padStart(3, '0')}`
  allocateTarget.value = item
  Object.assign(allocateForm, {
    supplier_quantity: item.quantity,
    batch_no: item.batch_no || batch,
    trace_origin: item.trace_origin || targetInventory?.trace_origin || '华北中心仓 · 冷链集配',
    trace_code: item.trace_code || targetInventory?.trace_code || `TRACE-${batch}`,
    substitute_name: item.substitute_name || '',
    note: item.note || '',
    inventory_id: targetInventory?.id ?? item.inventory_id ?? null,
  })
  allocateOpen.value = true
}

async function submitAllocate() {
  const item = allocateTarget.value
  if (!item) return
  if (!allocateForm.supplier_quantity || allocateForm.supplier_quantity <= 0) {
    ElMessage.warning('请填写供货商配货量')
    return
  }
  if (allocateForm.supplier_quantity > item.quantity) {
    ElMessage.warning('配货量不能大于要货量')
    return
  }
  if (!allocateForm.batch_no.trim()) {
    ElMessage.warning('请填写批次号')
    return
  }
  allocating.value = true
  try {
    await supplyApi.allocate(item.id, {
      ...allocateForm,
      batch_no: allocateForm.batch_no.trim(),
      trace_origin: allocateForm.trace_origin.trim(),
      trace_code: allocateForm.trace_code.trim(),
      substitute_name: allocateForm.substitute_name.trim(),
    })
    allocateOpen.value = false
    await load({ silent: true })
    ElMessage.success('配货信息已确认，批次可继续发货')
  } catch (error) {
    ElMessage.error(errorMessage(error))
  } finally {
    allocating.value = false
  }
}

async function ship(item: SupplyRequest) {
  try {
    await ElMessageBox.confirm(
      `确认将 ${item.ingredient_name}（批次 ${item.batch_no || '待生成'}）安排发货？`,
      '确认发货',
      { confirmButtonText: '确认发货', cancelButtonText: '再检查一下', type: 'warning' },
    )
    actionLoading.value = true
    const eta = new Date(Date.now() + 12 * 60 * 60 * 1000)
    await supplyApi.ship(
      item.id,
      {
        carrier: '顺丰冷链',
        tracking_no: `SF${Date.now().toString().slice(-12)}`,
        estimated_arrival_at: eta.toISOString().slice(0, 19),
        batch_no: item.batch_no || '',
        note: '全程 0-4℃ 冷链，到店核对批次与温度记录',
      },
      role.value === 'supplier'
        ? { role: 'supplier', supplier_id: portal.supplierId }
        : { role: 'admin', supplier_id: portal.supplierId },
    )
    await load({ silent: true })
    ElMessage.success('批次已发货，门店端将收到到货提醒')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(errorMessage(error))
  } finally {
    actionLoading.value = false
  }
}

async function receive(item: SupplyRequest) {
  try {
    await ElMessageBox.confirm(
      `确认 ${item.store_name} 已收到 ${item.ingredient_name} ${formatQty(
        item.supplier_quantity ?? item.quantity,
        item.unit,
      )}？签收后将计入履约统计。`,
      '门店签收',
      { confirmButtonText: '确认签收', cancelButtonText: '暂不签收', type: 'success' },
    )
    actionLoading.value = true
    await supplyApi.receive(item.id)
    await load({ silent: true })
    ElMessage.success('门店签收完成，履约数据已更新')
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(errorMessage(error))
  } finally {
    actionLoading.value = false
  }
}

async function resetDemo() {
  if (!canReset.value) return
  try {
    await ElMessageBox.confirm(
      '将清空并重建企业版演示数据：全局 4 家门店（当前网络绑定 3 家）、15 条供货库存、8 条要货协同单与 49 条审计基线。门店、库存、批次、状态与审计都会恢复到演示初始态，家庭版数据不受影响。',
      '演示模式 · 重置企业版',
      { confirmButtonText: '一键重置', cancelButtonText: '取消', type: 'warning' },
    )
    actionLoading.value = true
    const result = await supplyApi.resetDemo({
      role: role.value,
      store_id: role.value === 'store' && portal.storeId !== 'all' ? portal.storeId : undefined,
      supplier_id: portal.supplierId,
    })
    dashboard.value = result.dashboard
    selected.value = null
    detailOpen.value = false
    createOpen.value = false
    allocateOpen.value = false
    statusFilter.value = 'all'
    urgencyOnly.value = false
    query.value = ''
    storePanelKey.value += 1
    portal.syncDashboard(result.dashboard)
    if (activeView.value === 'store' && portal.storeId === 'all') {
      const firstStore = portal.stores[0]?.id
      if (firstStore) portal.setStore(firstStore)
    }
    ElMessage.success(`演示数据已重置：${result.stores} 家门店 / ${result.requests} 条要货，日期与批次已刷新`)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(errorMessage(error))
  } finally {
    actionLoading.value = false
  }
}

function canAllocate(item: SupplyRequest): boolean {
  return role.value === 'supplier' && item.status === 'pending'
}

function canShip(item: SupplyRequest): boolean {
  return role.value === 'supplier' && item.status === 'allocating'
}

function canReceive(item: SupplyRequest): boolean {
  return role.value === 'store' && item.status === 'shipped'
}

function rowAction(item: SupplyRequest): 'allocate' | 'ship' | 'receive' | 'detail' {
  if (canAllocate(item)) return 'allocate'
  if (canShip(item)) return 'ship'
  if (canReceive(item)) return 'receive'
  return 'detail'
}

function rowActionLabel(item: SupplyRequest): string {
  const action = rowAction(item)
  if (action === 'allocate') return '去配货'
  if (action === 'ship') return '发货'
  if (action === 'receive') return '签收'
  return '详情'
}

function handleRowAction(item: SupplyRequest) {
  const action = rowAction(item)
  if (action === 'allocate') openAllocate(item)
  else if (action === 'ship') void ship(item)
  else if (action === 'receive') void receive(item)
  else openDetail(item)
}

function statusTone(status: SupplyRequestStatus): string {
  return STATUS_TONE[status] || 'gray'
}

function stockTone(status: SupplyStockStatus): string {
  return STOCK_TONE[status] || 'gray'
}

function categoryTone(category: string): string {
  return CATEGORY_TONE[category] || 'other'
}

function isOverdue(item: SupplyRequest): boolean {
  if (!item.expected_at || item.status === 'received') return false
  return new Date(item.expected_at).getTime() < Date.now()
}

function disabledPastDate(date: Date): boolean {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return date.getTime() < today.getTime()
}

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function formatDateTime(value: string | null | undefined): string {
  if (!value) return '待确认'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日 ${String(date.getHours()).padStart(
    2,
    '0',
  )}:${String(date.getMinutes()).padStart(2, '0')}`
}

function formatRelative(value: string | null | undefined): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const diff = Date.now() - date.getTime()
  const minutes = Math.max(0, Math.round(diff / 60000))
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.round(hours / 24)} 天前`
}

function formatQty(value: number | null | undefined, unit: string): string {
  if (value === null || value === undefined) return '—'
  return `${Number(value.toFixed(2))}${unit}`
}

function formatMoney(value: number): string {
  return `¥${value.toLocaleString('zh-CN', { maximumFractionDigits: 0 })}`
}

watch(
  () => route.query.view,
  () => {
    portal.setView(activeView.value)
    void nextTick(() => {
      resetViewport()
      // 路由切换后组件可能刚挂载，再用一帧兜底，确保没有被输入框滚动锚点带偏。
      window.requestAnimationFrame(() => resetViewport())
    })
    if (sessionReady.value && !canAccess(activeView.value)) {
      notifyPermissionOnce('当前账号无权查看该视图，已返回本角色默认工作台')
      void router.replace({ name: 'supply', query: { ...route.query, view: defaultViewForRole() } })
    }
  },
  { immediate: true },
)

watch(
  () => portal.storeId,
  (storeId) => {
    if (!sessionReady.value) return
    void load()
    if (role.value === 'store' && storeId !== 'all') {
      auditView('store', { object_id: storeId })
    }
  },
)

watch(
  () => portal.refreshNonce,
  () => {
    void load({ silent: true })
  },
)

watch(
  () => portal.resetNonce,
  () => {
    void resetDemo()
  },
)

let pollTimer: number | undefined

onMounted(() => {
  void initSession()
  pollTimer = window.setInterval(() => {
    if (
      sessionReady.value &&
      !onboardingRequired.value &&
      document.visibilityState === 'visible' &&
      !loading.value &&
      !refreshing.value
    ) {
      void load({ silent: true })
    }
  }, 12000)
})

onUnmounted(() => {
  if (pollTimer !== undefined) window.clearInterval(pollTimer)
})
</script>

<template>
  <div class="supply-page">
    <div v-if="sessionLoading" class="session-gate">
      <span class="session-spinner" />
      <strong>正在校验登录账号身份…</strong>
      <p>只加载该账号被授权端口的菜单与数据</p>
    </div>

    <div v-else-if="sessionError" class="session-gate session-gate-error">
      <strong>当前账号无法进入企业版</strong>
      <p>{{ sessionError }}</p>
      <button type="button" @click="router.replace({ name: 'supply-login' })">返回企业版登录</button>
    </div>

    <template v-else>
    <SupplyUnboundGuide
      v-if="onboardingRequired"
      :identity="portal.identity"
      @bound="onEnterpriseBound"
    />

    <div v-else class="supply-bound-content">
      <!-- 门店端的绑定主提示统一放在概览/要货的绑定卡片与各视图小字中，避免顶部绿条重复。 -->
      <div v-if="portal.identity?.binding_notice && role !== 'store'" class="binding-notice">
        <span class="binding-notice-dot" aria-hidden="true" />
        <span class="binding-notice-text">
          <strong>{{ portal.identity.binding_notice }}</strong>
          <small v-if="portal.identity.binding_status === 'network_unbound'">
            当前门店尚未加入供货网络，可向供货商提交 SUP 绑定申请。
          </small>
          <small v-else>当前账号的数据范围已按绑定关系隔离。</small>
        </span>
        <button type="button" @click="portal.openContact()">查看绑定详情</button>
      </div>

    <SupplyStoreOverviewPanel
      v-if="activeView === 'overview' && role === 'store'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :store-id="portal.storeId === 'all' ? null : portal.storeId"
      @navigate="openStoreView"
      @open-receipt="handleOverviewReceipt"
      @open-trace="handleOverviewTrace"
      @refresh="load({ silent: true })"
    />

    <SupplySupplierOverviewPanel
      v-else-if="activeView === 'overview' && role === 'supplier'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @navigate="openView"
      @refresh="load({ silent: true })"
    />

    <SupplyCommandOverviewPanel
      v-else-if="activeView === 'overview'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @navigate="openView"
      @refresh="load({ silent: true })"
      @open-request="openRequestById"
    />

    <template v-else-if="activeView === 'store' && role === 'store'">
      <div v-if="pantryPrefillItems.length" class="pantry-transfer-banner">
        <span class="transfer-icon"><el-icon><ShoppingCart /></el-icon></span>
        <div class="transfer-copy">
          <strong>已从家庭端购物清单带入缺料</strong>
          <p>{{ pantryPrefillItems.join('、') }}</p>
        </div>
        <span class="transfer-hint">已填入门店要货草稿，补充数量与到货时间后即可提交</span>
      </div>

      <SupplyStorePanel
        id="supply-store-workspace"
        :key="storePanelKey"
        :dashboard="dashboard"
        :loading="loading || refreshing"
        :store-id="portal.storeId === 'all' ? null : portal.storeId"
        :prefill-items="pantryPrefillItems"
        :initial-status="storeInitialStatus"
        @navigate="handleStoreNavigate"
        @refresh="load({ silent: true })"
      />
    </template>

    <SupplyReceiptPanel
      v-else-if="activeView === 'receipt' && role === 'store'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :store-id="portal.storeId === 'all' ? null : portal.storeId"
      :focus-request-id="receiptFocusRequest"
      :focus-batch-no="receiptFocusBatch"
      @refresh="load({ silent: true })"
      @navigate="handleReceiptNavigate"
    />

    <SupplySupplierOverviewPanel
      v-else-if="activeView === 'supplier' && role === 'supplier'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @navigate="openView"
      @open-orders="openSupplierOrders"
      @refresh="load({ silent: true })"
    />

    <SupplySupplierPanel
      v-else-if="activeView === 'supplier-orders' && role === 'supplier'"
      id="supply-supplier-orders"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :initial-status="supplierOrderStatus"
      @refresh="load({ silent: true })"
    />

    <SupplySupplierLogisticsTracePanel
      v-else-if="activeView === 'supplier-logistics' && role === 'supplier'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :initial-tab="supplierLogisticsTab"
      :focus-batch="traceFocusBatch"
      :focus-status="traceFocusStatus"
      @refresh="load({ silent: true })"
      @navigate="handleTraceNavigate"
    />

    <SupplySupplierCollaborationPanel
      v-else-if="activeView === 'supplier-network' && role === 'supplier'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :initial-tab="supplierCollaborationTab"
      @refresh="load({ silent: true })"
      @navigate="openView"
    />

    <SupplyInviteManagerPanel
      v-else-if="activeView === 'command-invites' && role === 'admin'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @refresh="load({ silent: true })"
    />

    <SupplyNetworkPanel
      v-else-if="(activeView === 'command-network' || activeView === 'binding') && role === 'admin'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @refresh="load({ silent: true })"
      @navigate="openView"
    />

    <SupplyApprovalPanel
      v-else-if="activeView === 'command-approvals' && role === 'admin'"
      mode="admin"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @refresh="load({ silent: true })"
      @navigate="openView"
    />

    <SupplyAuditPanel
      v-else-if="activeView === 'audit' && (role === 'admin' || role === 'supplier')"
      :mode="role === 'supplier' ? 'supplier' : 'admin'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      @refresh="load({ silent: true })"
    />

    <SupplyTracePanel
      v-else-if="activeView === 'trace' && role === 'store'"
      :dashboard="dashboard"
      :loading="loading || refreshing"
      :focus-batch="traceFocusBatch"
      :focus-status="traceFocusStatus"
      @refresh="load({ silent: true })"
      @navigate="handleTraceNavigate"
    />

    <footer class="supply-footnote">
      <span><el-icon><OfficeBuilding /></el-icon> 智膳云供 · 企业版供应链协同</span>
      <span>
        {{
          role === 'store'
            ? `本店口径：${dashboard?.scope?.store_name || '当前门店'} / ${inventory.length} 条本店库存 / ${metrics.requests} 条本店要货`
            : role === 'supplier'
              ? `供货网络口径：${dashboard?.scope?.supplier_name || dashboard?.collaboration?.supplier?.name || '绑定网络'} / ${inventory.length} 条网络库存 / ${metrics.requests} 条网络要货`
              : `指挥台全局口径：${metrics.stores} 家绑定门店 / ${metrics.requests} 单需求 / 库存 ${inventory.length} 条 / 未完成 ${metrics.open_requests} 单 / 已签收 ${metrics.received} 单 / 履约 ${Math.round(Number(metrics.fulfillment_rate || 0))}%（加急未完成 ${metrics.urgent_open} 单为进行中子集，不重复相加）`
        }}
      </span>
      <span>角色与门店范围变化后自动重载 · 正式版按账号与邀请码隔离</span>
    </footer>
    </div>

    <!-- 新建要货 -->
    <el-dialog
      v-model="createOpen"
      width="590px"
      class="supply-dialog"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon"><el-icon><Plus /></el-icon></span>
          <div>
            <span class="section-kicker">NEW PURCHASE REQUEST</span>
            <h3>新建门店要货</h3>
          </div>
        </div>
      </template>
      <div class="dialog-note">
        提交后进入「待接单」，供货商确认配货量并回传批次后，门店可跟踪到货与签收。
      </div>
      <el-form label-position="top" class="supply-form">
        <div class="form-grid">
          <el-form-item label="要货门店" class="form-span-2">
            <el-select v-model="createForm.store_id" placeholder="选择门店">
              <el-option v-for="store in stores" :key="store.id" :label="`${store.name} · ${store.code}`" :value="store.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="食材名称">
            <el-input
              v-model="createForm.ingredient_name"
              placeholder="如：西红柿 / 鲜鸡蛋"
              maxlength="40"
              @blur="suggestCategory"
            />
          </el-form-item>
          <el-form-item label="食材分类">
            <el-select v-model="createForm.category">
              <el-option v-for="option in categoryOptions" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="要货数量">
            <el-input-number v-model="createForm.quantity" :min="0.5" :step="1" :precision="1" controls-position="right" />
          </el-form-item>
          <el-form-item label="单位">
            <el-select v-model="createForm.unit" filterable allow-create default-first-option>
              <el-option v-for="unit in UNIT_OPTIONS" :key="unit" :label="unit" :value="unit" />
            </el-select>
          </el-form-item>
          <el-form-item label="期望到货时间" class="form-span-2">
            <el-date-picker
              v-model="createForm.expected_at"
              type="datetime"
              format="YYYY-MM-DD HH:mm"
              value-format="YYYY-MM-DDTHH:mm:ss"
              placeholder="选择未来日期与时间"
              :disabled-date="disabledPastDate"
              class="full-width"
            />
          </el-form-item>
          <el-form-item label="紧急程度" class="form-span-2">
            <el-radio-group v-model="createForm.urgency" class="urgency-group">
              <el-radio-button label="normal">普通</el-radio-button>
              <el-radio-button label="urgent">加急</el-radio-button>
            </el-radio-group>
            <span class="field-hint">加急单会在看板置顶，并提示供货商优先处理。</span>
          </el-form-item>
          <el-form-item label="备注" class="form-span-2">
            <el-input
              v-model="createForm.note"
              type="textarea"
              :rows="3"
              maxlength="500"
              show-word-limit
              placeholder="如：晚市高峰前必须到店，优先安排冷链车"
            />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">提交要货</el-button>
      </template>
    </el-dialog>

    <!-- 供货配货 -->
    <el-dialog
      v-model="allocateOpen"
      width="620px"
      class="supply-dialog"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <template #header>
        <div class="dialog-heading">
          <span class="dialog-icon blue"><el-icon><SetUp /></el-icon></span>
          <div>
            <span class="section-kicker">SUPPLIER ALLOCATION</span>
            <h3>确认配货与批次</h3>
          </div>
        </div>
      </template>
      <div v-if="allocateTarget" class="allocate-summary">
        <div>
          <span>{{ allocateTarget.store_name }} · {{ allocateTarget.request_no }}</span>
          <b>{{ allocateTarget.ingredient_name }}</b>
          <small>要货 {{ formatQty(allocateTarget.quantity, allocateTarget.unit) }} · 期望 {{ formatDateTime(allocateTarget.expected_at) }}</small>
        </div>
        <span class="status-pill" :class="`tone-${statusTone(allocateTarget.status)}`">
          <i /> {{ allocateTarget.status_label }}
        </span>
      </div>
      <div v-if="allocateTarget?.substitute_name" class="dialog-alert">
        <el-icon><WarningFilled /></el-icon>
        <span>
          原品库存缺口：{{ allocateTarget.shortage_reason || '当前无可配库存' }}；建议使用
          <b>{{ allocateTarget.substitute_name }}</b> 替代，请在下方确认。
        </span>
      </div>
      <el-form label-position="top" class="supply-form">
        <div class="form-grid">
          <el-form-item label="供货商配货量">
            <el-input-number
              v-model="allocateForm.supplier_quantity"
              :min="0.5"
              :max="allocateTarget?.quantity || undefined"
              :step="1"
              :precision="1"
              controls-position="right"
            />
          </el-form-item>
          <el-form-item label="配货单位">
            <el-input :model-value="allocateTarget?.unit || 'kg'" disabled />
          </el-form-item>
          <el-form-item label="替代食材（缺货时填写）">
            <el-input v-model="allocateForm.substitute_name" placeholder="如：龙利鱼柳" maxlength="40" />
          </el-form-item>
          <el-form-item label="批次号">
            <el-input v-model="allocateForm.batch_no" placeholder="B20261219-001" maxlength="60" />
          </el-form-item>
          <el-form-item label="溯源产地 / 基地">
            <el-input v-model="allocateForm.trace_origin" placeholder="如：山东寿光 · 合作社直采" maxlength="100" />
          </el-form-item>
          <el-form-item label="溯源编码">
            <el-input v-model="allocateForm.trace_code" placeholder="TRACE-xxxx" maxlength="80" />
          </el-form-item>
          <el-form-item label="配货备注" class="form-span-2">
            <el-input v-model="allocateForm.note" type="textarea" :rows="2" maxlength="300" placeholder="如：替代品同规格，冷链车 06:30 发车" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="allocateOpen = false">取消</el-button>
        <el-button type="primary" :loading="allocating" @click="submitAllocate">确认配货</el-button>
      </template>
    </el-dialog>

    <!-- 要货详情 -->
    <el-drawer v-model="detailOpen" size="440px" class="supply-drawer" :with-header="false">
      <div v-if="selected" class="detail-panel">
        <header class="detail-head">
          <div>
            <span class="section-kicker">REQUEST DETAIL</span>
            <h3>{{ selected.ingredient_name }}</h3>
            <p class="mono">{{ selected.request_no }}</p>
          </div>
          <button type="button" class="drawer-close" @click="detailOpen = false">
            <el-icon><Close /></el-icon>
          </button>
        </header>

        <div class="detail-status-row">
          <span class="status-pill large" :class="`tone-${statusTone(selected.status)}`">
            <i /> {{ selected.status_label }}
          </span>
          <span v-if="selected.urgency === 'urgent'" class="urgent-flag">加急单</span>
          <span v-if="selected.substitute_name" class="substitute-flag">替代配货</span>
          <span v-if="selected.reassign_required" class="reassign-flag">待重新分配</span>
        </div>

        <div class="detail-store">
          <span class="detail-store-icon"><el-icon><Shop /></el-icon></span>
          <div>
            <b>{{ selected.store_name }}</b>
            <span>{{ selected.store_code }} · 期望 {{ formatDateTime(selected.expected_at) }}</span>
          </div>
          <span class="detail-store-qty">{{ formatQty(selected.quantity, selected.unit) }}</span>
        </div>

        <div class="detail-grid">
          <div><span>食材分类</span><b>{{ selected.category_label }}</b></div>
          <div><span>要货数量</span><b>{{ formatQty(selected.quantity, selected.unit) }}</b></div>
          <div><span>供货商配货量</span><b>{{ formatQty(selected.supplier_quantity, selected.unit) }}</b></div>
          <div><span>紧急程度</span><b :class="{ 'danger-text': selected.urgency === 'urgent' }">{{ selected.urgency_label }}</b></div>
          <div class="span-2"><span>供货主体</span><b>{{ selected.supplier_name }}</b></div>
          <div class="span-2"><span>创建 / 更新</span><b>{{ formatTime(selected.created_at) }} / {{ formatTime(selected.updated_at) }}</b></div>
        </div>

        <div v-if="selected.shortage_reason || selected.substitute_name" class="detail-alert">
          <el-icon><WarningFilled /></el-icon>
          <div>
            <b>缺货 / 替代提示</b>
            <p>{{ selected.shortage_reason || '原品存在库存缺口，已安排替代方案。' }}</p>
            <span v-if="selected.substitute_name">替代食材：{{ selected.substitute_name }}</span>
          </div>
        </div>

        <section class="trace-card">
          <header>
            <span class="section-kicker">BATCH TRACE</span>
            <h4>批次与溯源</h4>
          </header>
          <div v-if="selected.batch_no" class="trace-fields">
            <div><span>批次号</span><b class="mono">{{ selected.batch_no }}</b></div>
            <div><span>溯源产地</span><b>{{ selected.trace_origin || '—' }}</b></div>
            <div><span>溯源编码</span><b class="mono">{{ selected.trace_code || '—' }}</b></div>
          </div>
          <div v-else class="trace-empty">尚未生成批次，供货商确认配货后自动回传。</div>
        </section>

        <section class="timeline-card">
          <header>
            <span class="section-kicker">COLLABORATION TIMELINE</span>
            <h4>协同进度</h4>
          </header>
          <div class="timeline">
            <div v-for="(step, index) in detailTimeline" :key="step.label" class="timeline-item" :class="{ done: step.done }">
              <span class="timeline-dot" :class="`tone-${step.tone}`">
                <el-icon v-if="step.done"><Check /></el-icon>
                <span v-else>{{ index + 1 }}</span>
              </span>
              <div class="timeline-copy">
                <b>{{ step.label }}</b>
                <p>{{ step.desc }}</p>
                <small>{{ step.time ? formatTime(step.time) : '等待中' }}</small>
              </div>
            </div>
          </div>
        </section>

        <section v-if="selected.note" class="detail-note">
          <span>门店备注</span>
          <p>{{ selected.note }}</p>
        </section>

        <section v-if="canCrossRoleJump" class="detail-role-jump">
          <header>
            <span class="section-kicker">ONE-CLICK HANDOFF</span>
            <h4>换角色，继续这条业务链</h4>
          </header>
          <div class="jump-grid">
            <button
              v-if="role !== 'supplier'"
              type="button"
              :disabled="Boolean(jumpingRole)"
              @click="jumpToRole('supplier', selected)"
            >
              <el-icon><Van /></el-icon>
              <span>
                <b>{{ jumpingRole === 'supplier' ? '正在切换…' : '以供货商视角处理' }}</b>
                <small>{{ selected.supplier_name }} · 接单 / 备货 / 发货</small>
              </span>
            </button>
            <button
              v-if="role !== 'store'"
              type="button"
              :disabled="Boolean(jumpingRole)"
              @click="jumpToRole('store', selected)"
            >
              <el-icon><Shop /></el-icon>
              <span>
                <b>{{ jumpingRole === 'store' ? '正在切换…' : '以门店视角签收' }}</b>
                <small>{{ selected.store_name }} · 签收 / 溯源</small>
              </span>
            </button>
          </div>
          <p>只切换企业演示身份；订单状态、批次、库存与审计记录保持连续。</p>
        </section>

        <footer class="detail-actions">
          <el-button plain @click="detailOpen = false">关闭</el-button>
          <el-button
            v-if="canAllocate(selected)"
            type="primary"
            :loading="actionLoading"
            @click="openAllocate(selected)"
          >
            去配货
          </el-button>
          <el-button
            v-else-if="canShip(selected)"
            type="primary"
            :loading="actionLoading"
            @click="ship(selected)"
          >
            确认发货
          </el-button>
          <el-button
            v-else-if="canReceive(selected)"
            type="primary"
            :loading="actionLoading"
            @click="receive(selected)"
          >
            确认签收
          </el-button>
        </footer>
      </div>
    </el-drawer>
    </template>
  </div>
</template>

<style scoped>
.supply-page {
  --supply-ink: #142b25;
  --supply-deep: #123d32;
  --supply-mint: #0f7b6c;
  --supply-mint-soft: #e7f5f0;
  --supply-line: #e4ebe7;
  --supply-muted: #71827b;
  --supply-canvas: #f6faf8;
  max-width: 1580px;
  margin: 0 auto;
  padding: 0 2px 4px;
  color: var(--supply-ink);
}

.supply-bound-content {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.binding-notice {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid rgba(166, 214, 191, 0.72);
  border-radius: 12px;
  background:
    linear-gradient(120deg, rgba(240, 252, 246, 0.96), rgba(250, 254, 251, 0.9));
  box-shadow: 0 6px 16px rgba(40, 105, 81, 0.05);
}

.binding-notice-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #3fa47d;
  box-shadow: 0 0 0 4px rgba(63, 164, 125, 0.12);
}

.binding-notice-text {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 3px 9px;
}

.binding-notice-text strong {
  color: #245c47;
  font-size: 11.5px;
  font-weight: 800;
}

.binding-notice-text small {
  color: #81968c;
  font-size: 10.5px;
}

.binding-notice button {
  flex: 0 0 auto;
  padding: 5px 9px;
  border: 1px solid rgba(154, 205, 181, 0.85);
  border-radius: 999px;
  color: #2b7258;
  background: #fff;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}

.binding-notice button:hover {
  border-color: #66b593;
  background: #f1fbf6;
}

.session-gate {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 72px 24px;
  border: 1px solid var(--supply-line);
  border-radius: 18px;
  background: #fff;
  text-align: center;
}

.session-gate strong {
  color: #174b3a;
  font-size: 16px;
}

.session-gate p {
  margin: 0;
  color: #71857a;
  font-size: 11px;
}

.session-gate button {
  margin-top: 8px;
  padding: 9px 15px;
  border: 0;
  border-radius: 8px;
  color: #fff;
  background: #176d52;
  font-size: 11px;
  cursor: pointer;
}

.session-gate-error {
  border-color: #eed7cd;
  background: #fffaf7;
}

.session-spinner {
  width: 26px;
  height: 26px;
  border: 3px solid #d9ece2;
  border-top-color: #23845f;
  border-radius: 50%;
  animation: session-spin 0.8s linear infinite;
}

@keyframes session-spin {
  to {
    transform: rotate(360deg);
  }
}

.supply-hero {
  position: relative;
  overflow: hidden;
  border-radius: 22px;
  padding: 28px 30px 20px;
  color: #f5fbf8;
  background:
    radial-gradient(circle at 86% -12%, rgba(240, 162, 50, 0.3), transparent 38%),
    radial-gradient(circle at 6% 110%, rgba(63, 185, 148, 0.22), transparent 35%),
    linear-gradient(118deg, #0e2b24 0%, #143c32 54%, #1a493b 100%);
  box-shadow: 0 24px 55px -30px rgba(11, 45, 36, 0.7);
}

.supply-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  opacity: 0.14;
  pointer-events: none;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.07) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.07) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: linear-gradient(90deg, rgba(0, 0, 0, 0.6), transparent 75%);
}

.hero-glow {
  position: absolute;
  border-radius: 999px;
  filter: blur(2px);
  pointer-events: none;
}

.hero-glow--one {
  width: 7px;
  height: 7px;
  right: 31%;
  top: 28px;
  background: #f0a232;
  box-shadow: 0 0 0 5px rgba(240, 162, 50, 0.14);
}

.hero-glow--two {
  width: 5px;
  height: 5px;
  right: 17%;
  bottom: 68px;
  background: #67d8b7;
  box-shadow: 0 0 0 5px rgba(103, 216, 183, 0.1);
}

.hero-grid {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(360px, 0.9fr);
  gap: 30px;
  align-items: start;
}

.hero-grid--single {
  grid-template-columns: minmax(0, 1fr);
}

.pantry-transfer-banner {
  display: flex;
  align-items: center;
  gap: 11px;
  margin: 14px 0 18px;
  padding: 11px 14px;
  border: 1px solid #c9e7d4;
  border-radius: 12px;
  background: linear-gradient(90deg, #f0fbf3, #fbfef9);
  color: #2c5f49;
}

.transfer-icon {
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: #dff4e6;
  color: #1d7a57;
}

.transfer-copy {
  min-width: 0;
}

.transfer-copy strong {
  display: block;
  font-size: 12px;
}

.transfer-copy p {
  margin: 3px 0 0;
  overflow: hidden;
  color: #4a7b64;
  font-size: 11px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.transfer-hint {
  margin-left: auto;
  color: #7b9a89;
  font-size: 10px;
  white-space: nowrap;
}

@media (max-width: 720px) {
  .pantry-transfer-banner {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .transfer-hint {
    width: 100%;
    margin-left: 41px;
    white-space: normal;
  }
}

.hero-eyebrow {
  display: flex;
  align-items: center;
  gap: 9px;
  color: #9fd9c8;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

.eyebrow-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #62d8b3;
  box-shadow: 0 0 0 4px rgba(98, 216, 179, 0.14);
}

.eyebrow-divider {
  width: 1px;
  height: 11px;
  background: rgba(255, 255, 255, 0.2);
  margin: 0 2px;
}

.hero-copy h1 {
  margin: 12px 0 8px;
  color: #f5fbf8;
  font-size: clamp(26px, 2.6vw, 36px);
  line-height: 1.18;
  letter-spacing: -0.02em;
  font-weight: 700;
}

.hero-copy h1 span {
  margin-left: 6px;
  color: #8ce4cb;
  font-weight: 500;
}

.hero-desc {
  max-width: 630px;
  margin: 0;
  color: rgba(239, 251, 246, 0.72);
  font-size: 13px;
  line-height: 1.8;
}

.hero-facts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0;
  margin-top: 18px;
  color: rgba(239, 251, 246, 0.7);
  font-size: 11.5px;
}

.hero-facts > span {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  padding: 0 14px;
  border-left: 1px solid rgba(255, 255, 255, 0.13);
}

.hero-facts > span:first-child {
  padding-left: 0;
  border-left: 0;
}

.hero-facts b {
  color: #ffffff;
  font-size: 17px;
  font-weight: 700;
}

.hero-facts .hero-updated {
  padding-right: 0;
  color: rgba(239, 251, 246, 0.45);
  font-size: 10.5px;
}

.hero-control {
  padding: 14px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 16px;
  background: rgba(8, 31, 25, 0.3);
  backdrop-filter: blur(14px);
}

.control-topline {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 10px;
}

.control-label {
  color: #cee9df;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.role-scope {
  color: rgba(239, 251, 246, 0.45);
  font-size: 10px;
  text-align: right;
}

.role-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.08);
}

.role-option {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  color: rgba(239, 251, 246, 0.65);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: 0.2s ease;
}

.role-option .el-icon {
  flex: 0 0 auto;
  font-size: 17px;
}

.role-option span {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.role-option b {
  color: inherit;
  font-size: 12.5px;
  line-height: 1.35;
}

.role-option small {
  overflow: hidden;
  color: rgba(239, 251, 246, 0.42);
  font-size: 9.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.role-option:hover {
  color: #ffffff;
  background: rgba(255, 255, 255, 0.06);
}

.role-option.active {
  border-color: rgba(146, 232, 206, 0.3);
  color: #123d32;
  background: #f4fcf8;
  box-shadow: 0 6px 18px rgba(2, 17, 12, 0.2);
}

.role-option.active small {
  color: #648278;
}

.hero-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 11px;
}

.demo-hint {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: rgba(239, 251, 246, 0.46);
  font-size: 10px;
}

.demo-hint i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #f0a232;
}

.reset-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 9px;
  border: 1px solid rgba(240, 162, 50, 0.32);
  border-radius: 7px;
  color: #f5c06f;
  background: rgba(240, 162, 50, 0.08);
  font-size: 10.5px;
  cursor: pointer;
  transition: 0.2s ease;
}

.reset-btn:hover {
  border-color: rgba(240, 162, 50, 0.6);
  background: rgba(240, 162, 50, 0.16);
}

.reset-btn:disabled {
  opacity: 0.5;
  cursor: wait;
}

.hero-flow {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 20px;
  margin-top: 23px;
  padding-top: 15px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
}

.flow-caption {
  flex: 0 0 auto;
  color: rgba(239, 251, 246, 0.4);
  font-size: 10px;
  letter-spacing: 0.08em;
}

.flow-steps {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.flow-step {
  display: flex;
  align-items: center;
  gap: 6px;
  color: rgba(239, 251, 246, 0.52);
  font-size: 10.5px;
  white-space: nowrap;
}

.flow-step.current {
  color: #a9eed8;
}

.flow-index {
  color: rgba(239, 251, 246, 0.3);
  font-size: 9px;
  letter-spacing: 0.04em;
}

.flow-step.current .flow-index {
  color: #f5c06f;
}

.flow-line {
  width: 26px;
  height: 1px;
  background: rgba(255, 255, 255, 0.15);
}

.flow-tip {
  margin-left: auto;
  color: rgba(239, 251, 246, 0.42);
  font-size: 10px;
  text-align: right;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-top: 16px;
}

.kpi-card {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: flex-start;
  gap: 11px;
  min-height: 92px;
  padding: 16px 15px;
  border: 1px solid var(--supply-line);
  border-radius: 14px;
  background: #ffffff;
  box-shadow: 0 7px 22px -18px rgba(15, 55, 43, 0.35);
}

.kpi-card::after {
  content: '';
  position: absolute;
  inset: 0 auto auto 0;
  width: 100%;
  height: 2px;
  opacity: 0.85;
}

.kpi-amber::after { background: #e7a338; }
.kpi-blue::after { background: #4e85bc; }
.kpi-indigo::after { background: #6b75b6; }
.kpi-green::after { background: #2f9e6f; }
.kpi-red::after { background: #cf5b4d; }

.kpi-icon {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  font-size: 16px;
}

.kpi-amber .kpi-icon { color: #b9770d; background: #fdf3e0; }
.kpi-blue .kpi-icon { color: #2f6fb0; background: #eaf2fb; }
.kpi-indigo .kpi-icon { color: #5a64a4; background: #eef0fb; }
.kpi-green .kpi-icon { color: #2f8a62; background: #e8f6ef; }
.kpi-red .kpi-icon { color: #c24c40; background: #fdecea; }

.kpi-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.kpi-copy > span {
  color: var(--supply-muted);
  font-size: 11px;
  line-height: 1.3;
}

.kpi-copy strong {
  color: var(--supply-ink);
  font-size: 25px;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.03em;
}

.kpi-copy small {
  overflow: hidden;
  color: #8a9a93;
  font-size: 9.5px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kpi-corner {
  position: absolute;
  right: 11px;
  bottom: 8px;
  color: #d5dfda;
  font-size: 7px;
  font-weight: 700;
  letter-spacing: 0.11em;
}

.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 324px;
  gap: 16px;
  align-items: start;
  margin-top: 16px;
}

.board-card {
  overflow: hidden;
  border: 1px solid var(--supply-line);
  border-radius: 17px;
  background: #ffffff;
  box-shadow: 0 8px 24px -22px rgba(15, 55, 43, 0.4);
}

.board-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 19px 20px 15px;
}

.section-kicker {
  display: block;
  color: #91a49b;
  font-size: 8px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.board-title h2,
.side-head h3 {
  margin: 4px 0 0;
  color: var(--supply-ink);
  font-size: 17px;
  line-height: 1.35;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.board-title p {
  margin: 4px 0 0;
  color: #85968e;
  font-size: 11px;
}

.board-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.search-input {
  width: 200px;
}

.store-select {
  width: 112px;
}

.create-btn {
  height: 32px;
  padding: 0 12px;
  font-size: 12px;
}

.board-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 20px 11px;
  border-bottom: 1px solid #edf2ef;
}

.status-tabs {
  display: flex;
  align-items: center;
  gap: 3px;
  overflow-x: auto;
  scrollbar-width: none;
}

.status-tabs::-webkit-scrollbar {
  display: none;
}

.status-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 9px;
  border: 0;
  border-radius: 7px;
  color: #778980;
  background: transparent;
  font-size: 11px;
  white-space: nowrap;
  cursor: pointer;
  transition: 0.16s ease;
}

.status-tab em {
  display: inline-grid;
  place-items: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 5px;
  color: #8b9a93;
  background: #f0f4f2;
  font-size: 9px;
  font-style: normal;
}

.status-tab:hover {
  color: var(--supply-mint);
  background: #f6faf8;
}

.status-tab.active {
  color: #0b6558;
  background: #e8f6f0;
  font-weight: 600;
}

.status-tab.active em {
  color: #0b6558;
  background: #d5eee5;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 0 0 auto;
}

.urgent-toggle,
.refresh-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 7px;
  border: 1px solid transparent;
  border-radius: 6px;
  color: #87968f;
  background: transparent;
  font-size: 10px;
  cursor: pointer;
}

.urgent-toggle:hover,
.refresh-btn:hover {
  color: #b84b3e;
  background: #fdf4f2;
}

.urgent-toggle.active {
  border-color: #f1d3ce;
  color: #b84b3e;
  background: #fdf4f2;
}

.urgent-toggle em {
  display: inline-grid;
  place-items: center;
  min-width: 15px;
  height: 15px;
  border-radius: 4px;
  color: #b84b3e;
  background: #f9e3df;
  font-size: 9px;
  font-style: normal;
}

.urgent-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #cf5b4d;
}

.refresh-btn {
  color: #9aa8a1;
}

.refresh-btn .el-icon {
  font-size: 12px;
}

.refresh-btn.spinning .el-icon {
  animation: supply-spin 0.8s linear infinite;
}

@keyframes supply-spin {
  to { transform: rotate(360deg); }
}

.request-table {
  min-height: 240px;
}

.table-head,
.request-row {
  display: grid;
  grid-template-columns: minmax(160px, 1.45fr) 92px 112px minmax(116px, 1fr) 86px 76px;
  gap: 12px;
  align-items: center;
}

.table-head {
  padding: 9px 20px;
  color: #879a91;
  background: #f8fbf9;
  border-bottom: 1px solid #edf2ef;
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
}

.table-head .align-right {
  text-align: right;
}

.request-row {
  position: relative;
  padding: 13px 20px;
  border-bottom: 1px solid #eff4f1;
  cursor: pointer;
  transition: background 0.16s ease;
}

.request-row:last-child {
  border-bottom: 0;
}

.request-row:hover {
  background: #fbfdfc;
}

.request-row.is-urgent {
  box-shadow: inset 2px 0 0 #e39b33;
}

.request-main {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.ingredient-avatar {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  color: #2b5f4e;
  background: #e8f5ef;
  font-size: 13px;
  font-weight: 700;
}

.ingredient-avatar.tone-leaf { color: #2f7557; background: #e7f5ed; }
.ingredient-avatar.tone-fruit { color: #b56a1d; background: #fdf1df; }
.ingredient-avatar.tone-meat { color: #b34e43; background: #fbeae7; }
.ingredient-avatar.tone-sea { color: #357c9c; background: #e8f3f8; }
.ingredient-avatar.tone-dairy { color: #88722c; background: #f8f2dd; }
.ingredient-avatar.tone-grain { color: #936b36; background: #f6efe2; }
.ingredient-avatar.tone-bean { color: #6c7d3b; background: #f0f4e3; }
.ingredient-avatar.tone-sauce { color: #9a5e47; background: #f7ece7; }
.ingredient-avatar.tone-other { color: #657b73; background: #eef3f1; }

.request-identity {
  min-width: 0;
}

.ingredient-line {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.ingredient-line b {
  overflow: hidden;
  color: #1a332b;
  font-size: 13.5px;
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.urgent-flag,
.substitute-flag,
.reassign-flag {
  flex: 0 0 auto;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 8px;
  line-height: 1.45;
  font-weight: 600;
}

.reassign-flag {
  color: #6b4fa0;
  background: #eee7fb;
  border: 1px solid #d9c9f2;
}

.urgent-flag {
  color: #b4473a;
  background: #fbe8e4;
}

.substitute-flag {
  color: #8a6b24;
  background: #fbf2d9;
}

.request-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 2px;
  color: #8b9b94;
  font-size: 10px;
  white-space: nowrap;
}

.request-meta i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #bdc9c3;
}

.mono {
  font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
  font-size: 9.5px;
  letter-spacing: -0.02em;
}

.cell-demand,
.cell-arrival,
.cell-supply,
.cell-status {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 2px;
}

.cell-demand b,
.cell-arrival b,
.cell-supply b {
  color: #334c43;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.35;
}

.cell-demand span,
.cell-arrival span,
.cell-supply span {
  overflow: hidden;
  color: #91a098;
  font-size: 9.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.cell-arrival.overdue b {
  color: #bb5245;
}

.cell-arrival.overdue span {
  color: #c17a6e;
}

.cell-supply .batch-line {
  color: #8b9d95;
}

.waiting-text {
  color: #b3802a !important;
}

.cell-status {
  align-items: flex-start;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  width: fit-content;
  padding: 3px 7px;
  border-radius: 5px;
  font-size: 9.5px;
  font-weight: 600;
  line-height: 1.4;
  white-space: nowrap;
}

.status-pill i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
}

.status-pill.large {
  padding: 4px 9px;
  font-size: 10px;
}

.tone-amber { color: #a66d10; background: #fdf3df; }
.tone-blue { color: #2e6fa5; background: #eaf2fa; }
.tone-indigo { color: #5d64a7; background: #eef0fb; }
.tone-green { color: #2b8760; background: #e7f5ed; }
.tone-red { color: #b94c40; background: #fbeae7; }
.tone-gray { color: #70847b; background: #f0f4f2; }

.stock-note {
  font-size: 8px;
}

.stock-amber { color: #a66d10; }
.stock-red { color: #b94c40; }
.stock-green { color: #2b8760; }

.cell-action {
  display: flex;
  justify-content: flex-end;
}

.row-action {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 5px 7px;
  border: 1px solid #e0e9e4;
  border-radius: 6px;
  color: #648078;
  background: #ffffff;
  font-size: 10px;
  white-space: nowrap;
  cursor: pointer;
  transition: 0.16s ease;
}

.row-action .el-icon {
  font-size: 9px;
}

.row-action:hover {
  border-color: #b9d8cd;
  color: #0b6558;
  background: #f5fbf8;
}

.row-action.primary {
  border-color: #cbe4da;
  color: #0b6558;
  background: #f2faf6;
}

.row-shortage {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 8px 0 -3px 44px;
  padding: 5px 8px;
  border: 1px solid #f3e5c8;
  border-radius: 6px;
  color: #996d29;
  background: #fdf9ef;
  font-size: 9px;
  line-height: 1.45;
}

.row-shortage .el-icon {
  flex: 0 0 auto;
  color: #d39a3d;
  font-size: 11px;
}

.row-shortage span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-shortage b {
  flex: 0 0 auto;
  color: #88601f;
  font-weight: 600;
}

.board-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 270px;
  padding: 28px;
  color: #8c9e95;
  text-align: center;
}

.board-empty > .el-icon {
  margin-bottom: 4px;
  color: #b6c7bf;
  font-size: 27px;
}

.board-empty b {
  color: #506860;
  font-size: 13px;
  font-weight: 600;
}

.board-empty p {
  max-width: 360px;
  margin: 0;
  color: #91a29a;
  font-size: 10.5px;
  line-height: 1.6;
}

.board-empty .el-button {
  margin-top: 8px;
}

.board-empty.error-state > .el-icon {
  color: #d38c35;
}

.board-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 20px;
  border-top: 1px solid #edf2ef;
  color: #9aa9a1;
  background: #fbfdfc;
  font-size: 9px;
}

.footer-legend {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.legend-dot {
  width: 5px;
  height: 5px;
  margin-left: 7px;
  border-radius: 50%;
  background: currentColor;
}

.side-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.side-card {
  overflow: hidden;
  border: 1px solid var(--supply-line);
  border-radius: 15px;
  background: #ffffff;
  box-shadow: 0 7px 20px -20px rgba(15, 55, 43, 0.4);
}

.side-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  padding: 14px 15px 10px;
}

.side-head h3 {
  font-size: 13.5px;
}

.side-count,
.text-btn {
  margin-top: 1px;
  color: #98a69f;
  font-size: 8.5px;
  white-space: nowrap;
}

.text-btn {
  padding: 0;
  border: 0;
  color: #0f7b6c;
  background: transparent;
  cursor: pointer;
}

.store-row {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 9px 15px;
  border: 0;
  border-top: 1px solid #f1f5f3;
  color: #29443a;
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: 0.16s ease;
}

.store-row:hover,
.store-row.active {
  background: #f5fbf8;
}

.store-row.active {
  box-shadow: inset 2px 0 0 #0f7b6c;
}

.store-index {
  flex: 0 0 auto;
  color: #b0c0b8;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.03em;
}

.store-info {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.store-info b {
  font-size: 11px;
  font-weight: 600;
}

.store-info small {
  overflow: hidden;
  color: #96a59e;
  font-size: 8.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.store-stats {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  flex: 0 0 auto;
  gap: 0;
}

.store-stats b {
  color: #2c5a49;
  font-size: 13px;
  line-height: 1.2;
}

.store-stats small {
  color: #9eaba4;
  font-size: 7.5px;
}

.store-urgent {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 16px;
  height: 16px;
  border-radius: 5px;
  color: #b84b3e;
  background: #fbe8e4;
  font-size: 8px;
  font-weight: 700;
}

.store-detail {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  padding: 8px 15px 10px;
  color: #7c8f86;
  background: #fbfdfc;
  font-size: 9px;
  line-height: 1.5;
}

.store-detail .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: #9cb0a6;
}

.store-detail.muted {
  color: #a0aea7;
}

.inventory-list {
  padding: 0 15px;
}

.inventory-row {
  padding: 8px 0;
  border-top: 1px solid #f1f5f3;
}

.inventory-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.inventory-name {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 0;
}

.inventory-name b {
  color: #314c41;
  font-size: 10px;
  font-weight: 600;
}

.inventory-name small {
  color: #9ba9a2;
  font-size: 8px;
}

.inventory-value {
  display: flex;
  align-items: baseline;
  gap: 2px;
  white-space: nowrap;
}

.inventory-value b {
  color: #315347;
  font-size: 10px;
  font-weight: 600;
}

.inventory-value small {
  color: #a2afa8;
  font-size: 8px;
}

.stock-bar {
  overflow: hidden;
  height: 3px;
  margin-top: 6px;
  border-radius: 99px;
  background: #edf3f0;
}

.stock-bar span {
  display: block;
  height: 100%;
  min-width: 4px;
  border-radius: inherit;
}

.fill-green { background: #50ac85; }
.fill-amber { background: #e3a646; }
.fill-red { background: #cf6c5e; }

.inventory-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-top: 3px;
}

.stock-label {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 8px;
}

.stock-label i {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: currentColor;
}

.inventory-foot .mono {
  overflow: hidden;
  color: #a3b0a9;
  font-size: 7.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.inventory-footer,
.exception-footer {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 15px;
  border-top: 1px solid #f1f5f3;
  color: #9ca9a2;
  background: #fbfdfc;
  font-size: 8px;
}

.side-empty {
  padding: 14px 15px;
  color: #99a8a1;
  font-size: 9.5px;
  line-height: 1.6;
}

.side-empty.success {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  color: #6d8e7e;
}

.side-empty.success .el-icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: #4f9e7c;
}

.exception-card {
  border-color: #f0e4d2;
}

.side-alert-count {
  display: grid;
  place-items: center;
  min-width: 18px;
  height: 18px;
  border-radius: 5px;
  color: #a66d10;
  background: #fdf3df;
  font-size: 9px;
  font-weight: 700;
}

.exception-list {
  padding: 0 8px 4px;
}

.exception-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 7px;
  border: 0;
  border-radius: 8px;
  color: #3a5047;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.exception-row:hover {
  background: #fcfaf5;
}

.exception-icon {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  border-radius: 7px;
  font-size: 11px;
}

.exception-icon.urgent {
  color: #b84b3e;
  background: #fbeae7;
}

.exception-icon.substitute {
  color: #a07824;
  background: #fbf2db;
}

.exception-copy {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.exception-copy b {
  overflow: hidden;
  font-size: 9.5px;
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.exception-copy small {
  overflow: hidden;
  color: #98a69f;
  font-size: 8px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.exception-arrow {
  flex: 0 0 auto;
  color: #bdc9c2;
  font-size: 10px;
}

.exception-footer {
  border-color: #f4ecdf;
  background: #fdfbf7;
}

.supply-footnote {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
  padding: 8px 10px;
  border: 1px solid #e5efe9;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.55);
  color: #6f8378;
  font-size: 10px;
  line-height: 1.6;
}

.supply-footnote span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.supply-footnote .el-icon {
  color: #7a9b8c;
}

/* ---------- 弹窗 / 抽屉 ---------- */
:global(.supply-dialog) {
  border-radius: 16px;
  overflow: hidden;
}

:global(.supply-dialog .el-dialog__header) {
  margin: 0;
  padding: 17px 21px 13px;
  border-bottom: 1px solid #edf2ef;
}

:global(.supply-dialog .el-dialog__body) {
  padding: 16px 21px 10px;
}

:global(.supply-dialog .el-dialog__footer) {
  padding: 11px 21px 15px;
  border-top: 1px solid #edf2ef;
}

.dialog-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.dialog-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  color: #0f7b6c;
  background: #e8f6f0;
  font-size: 15px;
}

.dialog-icon.blue {
  color: #2f6fb0;
  background: #eaf2fb;
}

.dialog-heading h3 {
  margin: 3px 0 0;
  color: #19352b;
  font-size: 16px;
  line-height: 1.3;
  font-weight: 700;
}

.dialog-note {
  margin-bottom: 13px;
  padding: 9px 11px;
  border-radius: 8px;
  color: #5c7d70;
  background: #f4faf7;
  font-size: 10.5px;
  line-height: 1.6;
}

.supply-form :deep(.el-form-item) {
  margin-bottom: 12px;
}

.supply-form :deep(.el-form-item__label) {
  height: auto;
  margin-bottom: 4px;
  color: #5c7167;
  font-size: 10.5px;
  line-height: 1.4;
}

.supply-form :deep(.el-select),
.supply-form :deep(.el-input-number),
.supply-form :deep(.el-date-editor) {
  width: 100%;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 14px;
}

.form-span-2 {
  grid-column: 1 / -1;
}

.full-width {
  width: 100%;
}

.field-hint {
  margin-left: 9px;
  color: #9ba9a2;
  font-size: 9px;
}

.urgency-group :deep(.el-radio-button__inner) {
  padding: 6px 13px;
  font-size: 11px;
}

.allocate-summary {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 11px;
  padding: 10px 12px;
  border: 1px solid #e4eee9;
  border-radius: 9px;
  background: #f8fcf9;
}

.allocate-summary > div {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.allocate-summary span {
  color: #8b9c94;
  font-size: 9px;
}

.allocate-summary b {
  color: #1f4034;
  font-size: 14px;
  font-weight: 700;
}

.allocate-summary small {
  color: #7c9188;
  font-size: 9.5px;
}

.dialog-alert {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-bottom: 11px;
  padding: 9px 11px;
  border: 1px solid #f2e1c1;
  border-radius: 8px;
  color: #8c681f;
  background: #fdf9ef;
  font-size: 10px;
  line-height: 1.6;
}

.dialog-alert .el-icon {
  flex: 0 0 auto;
  margin-top: 2px;
  color: #d39a3d;
}

.dialog-alert b {
  color: #7b5718;
}

/* 详情抽屉 */
:global(.supply-drawer .el-drawer__body) {
  padding: 0;
}

.detail-panel {
  display: flex;
  flex-direction: column;
  min-height: 100%;
  padding: 20px 22px;
  color: #203a30;
  background: #fcfefd;
}

.detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.detail-head h3 {
  margin: 4px 0 1px;
  color: #122d24;
  font-size: 24px;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.detail-head p {
  margin: 0;
  color: #8c9d95;
  font-size: 10px;
}

.drawer-close {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border: 1px solid #e1ebe6;
  border-radius: 8px;
  color: #789087;
  background: #ffffff;
  cursor: pointer;
}

.drawer-close:hover {
  color: #0f7b6c;
  border-color: #b9d8cd;
}

.detail-status-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
}

.detail-store {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 13px;
  padding: 10px 11px;
  border: 1px solid #e3eee8;
  border-radius: 9px;
  background: #f7fcf9;
}

.detail-store-icon {
  display: grid;
  place-items: center;
  width: 29px;
  height: 29px;
  border-radius: 8px;
  color: #2b7b5d;
  background: #e7f5ed;
  font-size: 14px;
}

.detail-store > div {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.detail-store b {
  font-size: 11px;
  font-weight: 600;
}

.detail-store span {
  color: #8c9f96;
  font-size: 8.5px;
}

.detail-store-qty {
  color: #1d4f3d !important;
  font-size: 13px !important;
  font-weight: 700;
  white-space: nowrap;
}

.detail-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 12px;
  margin-top: 12px;
  border-top: 1px solid #edf3ef;
}

.detail-grid > div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 0;
  border-bottom: 1px solid #f1f5f3;
}

.detail-grid .span-2 {
  grid-column: 1 / -1;
}

.detail-grid span {
  color: #98a69f;
  font-size: 8.5px;
}

.detail-grid b {
  color: #3c544a;
  font-size: 10.5px;
  font-weight: 600;
}

.danger-text {
  color: #b84b3e !important;
}

.detail-alert {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 11px;
  padding: 9px 10px;
  border: 1px solid #f2e1c1;
  border-radius: 8px;
  color: #8b6822;
  background: #fdf9ef;
  font-size: 9.5px;
  line-height: 1.6;
}

.detail-alert .el-icon {
  flex: 0 0 auto;
  margin-top: 2px;
  color: #d39a3d;
}

.detail-alert b {
  display: block;
  color: #7b5718;
  font-size: 10px;
}

.detail-alert p {
  margin: 2px 0 0;
}

.detail-alert span {
  display: block;
  margin-top: 3px;
  color: #9a742d;
  font-weight: 600;
}

.trace-card,
.timeline-card {
  margin-top: 11px;
  padding: 11px 12px;
  border: 1px solid #e7efeb;
  border-radius: 9px;
  background: #ffffff;
}

.trace-card header h4,
.timeline-card header h4 {
  margin: 3px 0 0;
  color: #2b463b;
  font-size: 11px;
  font-weight: 600;
}

.trace-fields {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 8px;
}

.trace-fields > div {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 4px;
  border-bottom: 1px dashed #edf3ef;
}

.trace-fields > div:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.trace-fields span {
  color: #98a79f;
  font-size: 8.5px;
}

.trace-fields b {
  overflow: hidden;
  color: #405b4e;
  font-size: 9.5px;
  font-weight: 600;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trace-empty {
  margin-top: 7px;
  color: #9ba9a2;
  font-size: 9px;
}

.timeline {
  margin-top: 9px;
}

.timeline-item {
  display: flex;
  gap: 8px;
  min-height: 46px;
}

.timeline-dot {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  border: 1px solid #dce8e2;
  color: #a9b8b1;
  background: #f8fbf9;
  font-size: 8px;
  font-weight: 600;
}

.timeline-dot .el-icon {
  font-size: 9px;
}

.timeline-item.done .timeline-dot.tone-green { color: #2b8760; background: #e7f5ed; border-color: #cbe8da; }
.timeline-item.done .timeline-dot.tone-blue { color: #2e6fa5; background: #eaf2fa; border-color: #d5e6f5; }
.timeline-item.done .timeline-dot.tone-indigo { color: #5d64a7; background: #eef0fb; border-color: #dce0f5; }
.timeline-item.done .timeline-dot.tone-amber { color: #a66d10; background: #fdf3df; border-color: #f0dfba; }

.timeline-copy {
  position: relative;
  flex: 1;
  padding: 0 0 9px;
  border-left: 1px dashed #e4ede8;
  margin-left: -18px;
  padding-left: 24px;
}

.timeline-item:last-child .timeline-copy {
  border-left-color: transparent;
}

.timeline-copy b {
  display: block;
  color: #49655a;
  font-size: 9.5px;
  font-weight: 600;
}

.timeline-copy p {
  margin: 1px 0 0;
  color: #96a59e;
  font-size: 8.5px;
  line-height: 1.5;
}

.timeline-copy small {
  color: #b1bdb7;
  font-size: 7.5px;
}

.timeline-item.done .timeline-copy b {
  color: #244d3d;
}

.detail-note {
  margin-top: 11px;
  padding: 9px 11px;
  border-radius: 8px;
  background: #f6faf8;
}

.detail-note span {
  color: #97a69e;
  font-size: 8.5px;
}

.detail-note p {
  margin: 2px 0 0;
  color: #577268;
  font-size: 9.5px;
  line-height: 1.6;
}

.detail-role-jump {
  margin-top: 14px;
  padding: 14px;
  border: 1px solid #cfeade;
  border-radius: 13px;
  background: linear-gradient(135deg, #f3fbf7, #eaf7f1);
}

.detail-role-jump header h4 {
  margin: 2px 0 0;
  color: #143f34;
  font-size: 14px;
}

.jump-grid {
  display: grid;
  gap: 7px;
  margin-top: 9px;
}

.jump-grid button {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 9px 10px;
  border: 1px solid #d7ece2;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.82);
  color: #155445;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, transform 0.18s ease;
}

.jump-grid button:hover:not(:disabled) {
  border-color: #77c9ad;
  transform: translateY(-1px);
}

.jump-grid button:disabled {
  cursor: wait;
  opacity: 0.7;
}

.jump-grid button .el-icon {
  flex: 0 0 auto;
  color: #0f7b6c;
  font-size: 17px;
}

.jump-grid button span {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.jump-grid button b {
  color: #143f34;
  font-size: 12px;
  font-weight: 700;
}

.jump-grid button small {
  overflow: hidden;
  color: #668077;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-role-jump > p {
  margin: 8px 0 0;
  color: #6b8379;
  font-size: 10px;
  line-height: 1.55;
}

.detail-actions {
  display: flex;
  justify-content: flex-end;
  gap: 7px;
  margin-top: auto;
  padding-top: 15px;
  border-top: 1px solid #edf3ef;
}

@media (max-width: 1360px) {
  .supply-page {
    padding: 18px 20px 24px;
  }

  .workspace {
    grid-template-columns: minmax(0, 1fr) 300px;
  }

  .board-head {
    padding: 16px 16px 12px;
  }

  .board-toolbar {
    padding: 0 16px 9px;
  }

  .table-head,
  .request-row {
    grid-template-columns: minmax(145px, 1.35fr) 82px 102px minmax(104px, 1fr) 78px 68px;
    gap: 9px;
    padding-left: 16px;
    padding-right: 16px;
  }

  .search-input {
    width: 170px;
  }
}

@media (max-width: 1180px) {
  .hero-grid {
    grid-template-columns: minmax(0, 1.2fr) minmax(330px, 0.9fr);
    gap: 18px;
  }

  .kpi-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .workspace {
    grid-template-columns: minmax(0, 1fr);
  }

  .side-stack {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    align-items: start;
  }
}

@media (max-width: 860px) {
  .supply-page {
    padding: 14px 12px 20px;
  }

  .supply-hero {
    padding: 20px 18px 15px;
    border-radius: 17px;
  }

  .hero-grid {
    grid-template-columns: 1fr;
    gap: 15px;
  }

  .hero-copy h1 {
    font-size: 27px;
  }

  .hero-facts {
    gap: 6px 0;
    margin-top: 12px;
  }

  .hero-facts > span {
    padding: 0 9px;
    font-size: 10.5px;
  }

  .hero-facts b {
    font-size: 14px;
  }

  .hero-facts .hero-updated {
    display: none;
  }

  .hero-flow {
    flex-wrap: wrap;
    gap: 8px 14px;
    margin-top: 16px;
    padding-top: 12px;
  }

  .flow-tip {
    width: 100%;
    margin-left: 0;
    text-align: left;
  }

  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }

  .kpi-card {
    min-height: 84px;
    padding: 12px;
  }

  .kpi-copy strong {
    font-size: 21px;
  }

  .kpi-copy small {
    font-size: 8.5px;
  }

  .workspace {
    margin-top: 12px;
  }

  .board-head {
    flex-direction: column;
    gap: 10px;
    padding: 14px 13px 10px;
  }

  .board-tools {
    width: 100%;
    flex-wrap: wrap;
  }

  .search-input {
    flex: 1;
    min-width: 150px;
    width: auto;
  }

  .store-select {
    width: 105px;
  }

  .board-toolbar {
    align-items: flex-start;
    flex-direction: column;
    gap: 7px;
    padding: 0 13px 9px;
  }

  .toolbar-right {
    width: 100%;
    justify-content: flex-end;
  }

  .table-head {
    display: none;
  }

  .request-row {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 8px 10px;
    padding: 13px;
  }

  .request-main {
    grid-column: 1 / -1;
  }

  .cell-demand,
  .cell-arrival,
  .cell-supply,
  .cell-status {
    gap: 1px;
  }

  .cell-demand b,
  .cell-arrival b,
  .cell-supply b {
    font-size: 10.5px;
  }

  .cell-demand {
    grid-column: 1;
  }

  .cell-arrival {
    grid-column: 2;
    text-align: right;
  }

  .cell-supply {
    grid-column: 1;
  }

  .cell-status {
    grid-column: 2;
    align-items: flex-end;
  }

  .cell-action {
    grid-column: 2;
    grid-row: 4;
  }

  .row-shortage {
    grid-column: 1 / -1;
    margin: 2px 0 0;
  }

  .board-footer {
    align-items: flex-start;
    flex-direction: column;
    gap: 5px;
    padding: 9px 13px;
    font-size: 8.5px;
  }

  .footer-legend {
    flex-wrap: wrap;
  }

  .side-stack {
    display: flex;
  }

  .supply-footnote {
    align-items: flex-start;
    flex-direction: column;
    gap: 4px;
    font-size: 9.5px;
  }

  :global(.supply-dialog) {
    width: calc(100vw - 24px) !important;
    margin-top: 5vh;
  }

  .form-grid {
    grid-template-columns: 1fr;
  }

  .form-span-2 {
    grid-column: auto;
  }

  .field-hint {
    display: block;
    margin: 5px 0 0;
  }

  .detail-panel {
    padding: 16px 14px;
  }

  .detail-head h3 {
    font-size: 21px;
  }

  :global(.supply-drawer) {
    width: 94% !important;
  }
}

@media (max-width: 430px) {
  .hero-copy h1 {
    font-size: 24px;
  }

  .hero-copy h1 span {
    display: block;
    margin: 2px 0 0;
  }

  .role-option {
    padding: 8px;
  }

  .role-option small {
    display: none;
  }

  .kpi-copy small {
    display: none;
  }

  .cell-supply .batch-line {
    display: none;
  }
}
</style>

