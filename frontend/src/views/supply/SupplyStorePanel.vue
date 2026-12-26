<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type {
  SupplyAiGroup,
  SupplyCreateRequestPayload,
  SupplyDashboard,
  SupplyKnowledgeRef,
  SupplyRequest,
  SupplyRequestStatus,
  SupplyUrgency,
} from '@/api/types'
import {
  buildSupplyIngredients,
  canonicalSupplyUnit,
  findSupplyIngredient,
  matchSupplyIngredient,
  SUPPLY_CATEGORY_META,
  SUPPLY_UNIT_OPTIONS,
  type SupplyIngredientCategory,
} from '@/data/supplyIngredients'
import {
  copyText,
  countSupplyStatuses,
  localDateTimeToIso,
  logisticsSummary,
  shippedEtaLabel,
  supplyQuantityLabel,
  supplyStandardLabels,
  SUPPLY_STATUS_LABELS,
  SUPPLY_STATUS_ORDER,
} from '@/utils/supply'
import SupplyLogisticsDialog from './SupplyLogisticsDialog.vue'
import SupplyStoreBindingCard from './SupplyStoreBindingCard.vue'
import SupplyTraceDrawer from './SupplyTraceDrawer.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
  storeId?: number | null
  prefillItems?: string[]
  /** 从本店配货进度点入时预设状态筛选（如 pending / allocating）。 */
  initialStatus?: 'all' | SupplyRequestStatus
}>()

const emit = defineEmits<{
  refresh: []
  navigate: [payload: { view: 'receipt' | 'trace'; requestId?: number; batchNo?: string }]
}>()

// 门店账号的门店由登录 Token 固定，组件内不再读取本地缓存或提供切换。
const currentStoreId = ref<number>(props.storeId || 0)
const statusFilter = ref<'all' | SupplyRequestStatus>(props.initialStatus || 'all')
watch(
  () => props.initialStatus,
  (status) => {
    if (status) statusFilter.value = status
  },
)
const query = ref('')
const submitting = ref(false)
const withdrawingId = ref<number | null>(null)
const editingId = ref<number | null>(null)
const traceOpen = ref(false)
const traceTitle = ref('')
const traceSubtitle = ref('')
const traceRefs = ref<SupplyKnowledgeRef[]>([])
const traceBatchNo = ref('')
const traceBatchExpiry = ref<string | null>(null)
const traceOrigin = ref('')
const traceCode = ref('')
const logisticsOpen = ref(false)
const logisticsItem = ref<SupplyRequest | null>(null)
const traceRecord = ref<SupplyRequest | null>(null)
const traceStandards = computed(() =>
  traceRecord.value ? supplyStandardLabels(traceRecord.value.category) : [],
)

const ingredientQuery = ref('')
const ingredientOpen = ref(false)
const ingredientBox = ref<HTMLElement | null>(null)
const customOpen = ref(false)
const customSubmitting = ref(false)
const customIngredient = ref(false)
const customForm = reactive({
  name: '',
  category: 'vegetable' as SupplyIngredientCategory,
  unit: 'kg',
  quantity: 1,
  note: '',
})

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function toInputValue(value?: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value.slice(0, 19)
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`
}

function defaultExpectedAt(): string {
  const date = new Date()
  date.setDate(date.getDate() + 1)
  date.setHours(9, 0, 0, 0)
  return toInputValue(date.toISOString())
}

function blankForm(): SupplyCreateRequestPayload {
  return {
    store_id: currentStoreId.value || 0,
    ingredient_name: '',
    category: 'vegetable',
    quantity: 1,
    unit: 'kg',
    unit_factor: 1,
    standard_unit: 'kg',
    standard_quantity: 1,
    expected_at: defaultExpectedAt(),
    urgency: 'normal',
    note: '',
  }
}

const form = reactive<SupplyCreateRequestPayload>(blankForm())
const stores = computed(() => props.dashboard?.stores || [])
const currentStore = computed(() => stores.value.find((store) => store.id === currentStoreId.value) || null)
const storeCollaboration = computed(
  () => props.dashboard?.collaboration?.store || null,
)
const canCreate = computed(() => {
  const collab = storeCollaboration.value
  if (collab) return collab.bound && collab.can_create_request
  return Boolean(props.dashboard?.scope?.can_create_request ?? true)
})
const scope = computed(() => {
  const storeId = currentStoreId.value || props.storeId || null
  return storeId ? { role: 'store' as const, store_id: storeId } : undefined
})
const storeRequests = computed(() =>
  (props.dashboard?.requests || []).filter((item) => item.store_id === currentStoreId.value),
)
const ingredientOptions = computed(() => buildSupplyIngredients(props.dashboard?.inventory || []))
const ingredientMatches = computed(() =>
  ingredientOptions.value
    .filter((item) => matchSupplyIngredient(item, ingredientQuery.value))
    .slice(0, 60),
)
const selectedIngredient = computed(() =>
  findSupplyIngredient(ingredientOptions.value, form.ingredient_name),
)
const selectedUnitOptions = computed(() => selectedIngredient.value?.unit_options || [])
const selectedUnitOption = computed(
  () => selectedUnitOptions.value.find((item) => item.unit === form.unit) || null,
)
const unitCanSwitch = computed(() => selectedUnitOptions.value.length > 1)
const selectedUnitFactor = computed(() => selectedUnitOption.value?.kg_per_unit || 1)
const standardQuantity = computed(() =>
  Number((Number(form.quantity || 0) * selectedUnitFactor.value).toFixed(3)),
)
const conversionHint = computed(() => {
  const option = selectedUnitOption.value
  const ingredient = selectedIngredient.value
  const quantity = Number(form.quantity || 0)
  if (!option || !ingredient || quantity <= 0) return ''
  if (option.unit !== 'kg') {
    return `约${standardQuantity.value}kg`
  }
  const minPiece = ingredient.piece_min_kg
  const maxPiece = ingredient.piece_max_kg
  if (!minPiece || !maxPiece) return ''
  const lower = Math.ceil(quantity / maxPiece)
  const upper = Math.floor(quantity / minPiece)
  if (lower <= 0 || upper < lower) return ''
  return lower === upper
    ? `${quantity}kg ≈ ${lower}条`
    : `${quantity}kg ≈ ${lower}-${upper}条`
})
const unitPolicyHint = computed(() => {
  if (!selectedIngredient.value) return '单位由标准食材库带出，不支持自由填写。'
  if (unitCanSwitch.value) {
    return '单位由标准食材库带出，可按实际规格切换；换算仅用于标准计量参考。'
  }
  return `单位由标准食材库带出，默认按${selectedIngredient.value.primary_unit}采购。`
})
const stockOption = computed(() => {
  if (!form.ingredient_name) return null
  return (
    selectedIngredient.value ||
    ingredientOptions.value.find((item) => item.name === form.ingredient_name) ||
    null
  )
})
const storeStock = computed(() => {
  if (!stockOption.value) return null
  return (
    (props.dashboard?.inventory || []).find(
      (row) =>
        row.store_id === currentStoreId.value &&
        findSupplyIngredient([stockOption.value!], row.ingredient_name)?.name === stockOption.value!.name,
    ) || null
  )
})
const referenceSupplier = computed(
  () =>
    storeStock.value?.supplier_name ||
    storeCollaboration.value?.supplier?.name ||
    currentStore.value?.supplier_name ||
    '待绑定供货商',
)
const aiInsights = computed(() => props.dashboard?.ai)
const aiFormGroup = computed<SupplyAiGroup | null>(() => {
  if (!form.ingredient_name) return null
  return (
    aiInsights.value?.groups.find(
      (group) => group.ingredient_name === form.ingredient_name && group.unit === form.unit,
    ) || null
  )
})
const aiFormHint = computed(() => {
  const group = aiFormGroup.value
  if (!group) return ''
  const context = aiInsights.value?.context
  const suggestion =
    group.recommended_order > 0
      ? `建议补货 ${formatQty(group.recommended_order, group.unit)}`
      : group.suggested_allocate > 0
        ? `现有库存可覆盖，建议配货 ${formatQty(group.suggested_allocate, group.unit)}，无需追加`
        : '库存可覆盖，暂不建议追加'
  return `${suggestion}；历史日均 ${formatQty(group.history_daily, group.unit)}，按 ${group.coverage_days} 天覆盖并结合${context?.weather || '天气'}、${context?.festival || '节日'}场景因子评估。`
})

const storeCounts = computed(() => countSupplyStatuses(storeRequests.value))

const statusTabs = computed(() => [
  { key: 'all' as const, label: '全部需求', count: storeRequests.value.length },
  ...SUPPLY_STATUS_ORDER.map((key) => ({
    key,
    label: SUPPLY_STATUS_LABELS[key],
    count: storeCounts.value[key],
  })),
])

const KPI_META: Record<SupplyRequestStatus, { hint: string; tone: string }> = {
  pending: { hint: '等待供货商接单', tone: 'amber' },
  accepted: { hint: '供货商已接单，待锁定批次', tone: 'teal' },
  allocating: { hint: '已锁定库存，等待发货', tone: 'blue' },
  shipped: { hint: '在途批次待签收', tone: 'indigo' },
  received: { hint: '本店累计完成', tone: 'green' },
}

const kpis = computed(() =>
  SUPPLY_STATUS_ORDER.map((key) => ({
    key,
    label: SUPPLY_STATUS_LABELS[key],
    value: storeCounts.value[key],
    hint: KPI_META[key].hint,
    tone: KPI_META[key].tone,
  })),
)

const filteredRequests = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return storeRequests.value.filter((item) => {
    if (statusFilter.value !== 'all' && item.status !== statusFilter.value) return false
    if (!keyword) return true
    return [item.request_no, item.ingredient_name, item.category_label, item.note]
      .join(' ')
      .toLowerCase()
      .includes(keyword)
  })
})

const syncLabel = computed(() => {
  const value = props.dashboard?.metrics.updated_at
  if (!value) return '等待同步'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '刚刚同步'
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
})

watch(
  stores,
  (list) => {
    if (!list.length) return
    if (!list.some((store) => store.id === currentStoreId.value)) {
      currentStoreId.value = props.storeId || list[0].id
    }
    if (!form.store_id) form.store_id = currentStoreId.value
  },
  { immediate: true },
)

watch(currentStoreId, (id) => {
  form.store_id = id
})

watch(
  () => props.storeId,
  (id) => {
    if (typeof id === 'number' && id > 0) currentStoreId.value = id
  },
  { immediate: true },
)

let appliedPrefillKey = ''
function applyPantryPrefill() {
  const items = props.prefillItems || []
  const key = items.join('|')
  if (!key || key === appliedPrefillKey || form.ingredient_name) return
  // 等库存/菜谱食材目录同步完成后再匹配，避免把名称写进一个尚未加载的下拉框。
  if (!ingredientOptions.value.length) return
  const normalized = (name: string) => name.replace(/[（(].*?[）)]/g, '').replace(/\s+/g, '').trim()
  const option =
    items
      .map((name) => {
        const exact = findSupplyIngredient(ingredientOptions.value, name)
        if (exact) return exact
        const base = normalized(name)
        return ingredientOptions.value.find(
          (item) => item.name.includes(base) || base.includes(item.name),
        )
      })
      .find(Boolean) || null
  if (!option) return
  appliedPrefillKey = key
  form.ingredient_name = option.name
  form.category = option.category
  applyStandardUnit(option)
  ingredientQuery.value = option.name
  customIngredient.value = false
}

function applyStandardUnit(option: (typeof ingredientOptions.value)[number], preferred?: string) {
  const chosen =
    (preferred && option.unit_options.some((item) => item.unit === preferred) ? preferred : '') ||
    option.primary_unit ||
    option.unit ||
    'kg'
  form.unit = chosen
  form.unit_factor = option.unit_factors[chosen] || 1
  form.standard_unit = 'kg'
  form.standard_quantity = Number(((Number(form.quantity) || 0) * form.unit_factor).toFixed(3))
}

watch(
  () => [props.prefillItems, ingredientOptions.value],
  () => applyPantryPrefill(),
  { immediate: true },
)

function selectIngredient(option: (typeof ingredientOptions.value)[number]) {
  form.ingredient_name = option.name
  form.category = option.category
  applyStandardUnit(option)
  ingredientQuery.value = option.name
  ingredientOpen.value = false
  customIngredient.value = false
}

function onIngredientInput(event: Event) {
  const value = (event.target as HTMLInputElement).value
  ingredientQuery.value = value
  ingredientOpen.value = true
  if (form.ingredient_name && value !== form.ingredient_name) {
    form.ingredient_name = ''
    customIngredient.value = false
  }
}

function clearIngredient() {
  form.ingredient_name = ''
  ingredientQuery.value = ''
  customIngredient.value = false
  ingredientOpen.value = true
}

function openCustomDialog() {
  customForm.name = ingredientQuery.value.trim() || form.ingredient_name
  customForm.category = (form.category as SupplyIngredientCategory) || 'vegetable'
  customForm.unit = form.unit || canonicalSupplyUnit(customForm.name, customForm.category)
  customForm.quantity = Number(form.quantity) || 1
  customForm.note = ''
  customOpen.value = true
  ingredientOpen.value = false
}

function onCustomCategoryChange() {
  customForm.unit = canonicalSupplyUnit(customForm.name, customForm.category, customForm.unit)
}

function handleDocumentClick(event: MouseEvent) {
  if (!ingredientBox.value) return
  if (!ingredientBox.value.contains(event.target as Node)) ingredientOpen.value = false
}

onMounted(() => document.addEventListener('click', handleDocumentClick))
onUnmounted(() => document.removeEventListener('click', handleDocumentClick))

function formatDateTime(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function formatQty(value: number, unit: string): string {
  return `${Number(value.toFixed(1))}${unit}`
}

function stockHint(): string {
  if (!form.ingredient_name) return '选择食材后，系统会带出可供库存与参考供货商。'
  if (!storeStock.value) return `暂无「${form.ingredient_name}」的可供库存记录，提交后由 ${referenceSupplier.value} 确认配货或安排替代。`
  if (storeStock.value.available_quantity <= 0) {
    return `可供库存 0${storeStock.value.unit}，${referenceSupplier.value} 将优先安排替代或调拨。`
  }
  return `可供库存 ${formatQty(storeStock.value.available_quantity, storeStock.value.unit)} · 参考供货商 ${referenceSupplier.value} · 批次 ${storeStock.value.batch_no || '待生成'}。`
}

function disabledPastDate(date: Date): boolean {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return date.getTime() < today.getTime()
}

function openLogistics(item: SupplyRequest): void {
  logisticsItem.value = item
  logisticsOpen.value = true
}

function copyTracking(item: SupplyRequest): void {
  void copyText(item.tracking_no, '物流单号已复制')
}

function resetForm() {
  editingId.value = null
  customIngredient.value = false
  ingredientQuery.value = ''
  ingredientOpen.value = false
  Object.assign(form, blankForm(), { store_id: currentStoreId.value })
}

function cancelEdit() {
  resetForm()
}

function startEdit(item: SupplyRequest) {
  editingId.value = item.id
  if (item.store_id !== currentStoreId.value) currentStoreId.value = item.store_id
  const option = findSupplyIngredient(ingredientOptions.value, item.ingredient_name)
  customIngredient.value = item.ingredient_source === 'custom'
  ingredientQuery.value = item.ingredient_name
  Object.assign(form, {
    store_id: item.store_id,
    ingredient_name: item.ingredient_name,
    category: item.category,
    quantity: item.quantity,
    unit: option?.unit || item.unit,
    unit_factor: item.unit_factor || 1,
    standard_unit: item.standard_unit || 'kg',
    standard_quantity: item.standard_quantity || item.quantity,
    expected_at: toInputValue(item.expected_at),
    urgency: item.urgency,
    note: item.note || '',
  })
  if (option) applyStandardUnit(option, item.unit)
  document.getElementById('request-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function normalizeExpectedAt(): string {
  return localDateTimeToIso(form.expected_at)
}

async function submitForm() {
  if (!canCreate.value) {
    ElMessage.warning('本店尚未绑定供货商，请输入企业协同邀请码后再提交要货')
    return
  }
  if (!currentStoreId.value) {
    ElMessage.warning('请先选择要货门店')
    return
  }
  if (!form.ingredient_name.trim()) {
    ElMessage.warning('请选择要货食材')
    return
  }
  if (!form.quantity || form.quantity <= 0) {
    ElMessage.warning('请填写正确的要货数量')
    return
  }
  if (!form.expected_at) {
    ElMessage.warning('请选择期望到货时间')
    return
  }
  const expected = new Date(form.expected_at)
  if (Number.isNaN(expected.getTime())) {
    ElMessage.warning('期望到货时间格式不正确，请重新选择')
    return
  }
  if (expected.getTime() <= Date.now()) {
    ElMessage.warning('期望到货时间必须晚于当前时间')
    return
  }
  if (!customIngredient.value && !selectedIngredient.value) {
    ElMessage.warning('请从标准食材库中选择食材，未找到时可申请新增')
    ingredientOpen.value = true
    return
  }
  if (selectedIngredient.value) {
    if (form.ingredient_name !== selectedIngredient.value.name) {
      form.ingredient_name = selectedIngredient.value.name
    }
    // 单位只能从标准库配置中选择；若历史草稿单位已不在配置内，回退主单位。
    const allowedUnits = selectedIngredient.value.unit_options.map((item) => item.unit)
    if (!allowedUnits.includes(form.unit)) {
      form.unit = selectedIngredient.value.primary_unit || selectedIngredient.value.unit
    }
    form.unit_factor = selectedIngredient.value.unit_factors[form.unit] || 1
    form.standard_unit = 'kg'
    form.standard_quantity = Number((Number(form.quantity) * form.unit_factor).toFixed(3))
  }

  submitting.value = true
  try {
    const payload: SupplyCreateRequestPayload = {
      store_id: currentStoreId.value,
      ingredient_name: form.ingredient_name.trim(),
      category: form.category || selectedIngredient.value?.category || 'other',
      quantity: Number(form.quantity),
      unit: form.unit,
      unit_factor: form.unit_factor,
      standard_unit: form.standard_unit,
      standard_quantity: form.standard_quantity,
      expected_at: normalizeExpectedAt(),
      urgency: form.urgency as SupplyUrgency,
      note: form.note.trim(),
      custom_ingredient: customIngredient.value || undefined,
    }
    if (editingId.value) {
      await supplyApi.updateRequest(editingId.value, payload, scope.value)
      ElMessage.success('要货需求已更新')
    } else {
      const result = await supplyApi.createRequest(payload, scope.value)
      ElMessage.success(
        result.request.stock_status === 'shortage'
          ? '要货需求已提交，供货商将优先确认替代方案'
          : '要货需求已提交，等待供货商接单',
      )
    }
    resetForm()
    statusFilter.value = 'all'
    query.value = ''
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '提交要货失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

async function submitCustomIngredient() {
  if (!canCreate.value) {
    ElMessage.warning('本店尚未绑定供货商，请先完成企业协同绑定')
    return
  }
  if (!currentStoreId.value) {
    ElMessage.warning('请先选择要货门店')
    return
  }
  const name = customForm.name.trim()
  if (!name) {
    ElMessage.warning('请填写食材名称')
    return
  }
  if (name.length > 30) {
    ElMessage.warning('食材名称不能超过 30 个字符')
    return
  }
  if (!customForm.quantity || customForm.quantity <= 0) {
    ElMessage.warning('请填写正确的要货数量')
    return
  }
  if (!form.expected_at || new Date(form.expected_at).getTime() <= Date.now()) {
    ElMessage.warning('请先在要货表单选择未来的期望到货时间')
    return
  }
  customSubmitting.value = true
  try {
    const payload: SupplyCreateRequestPayload = {
      store_id: currentStoreId.value,
      ingredient_name: name,
      category: customForm.category,
      quantity: Number(customForm.quantity),
      unit: customForm.unit,
      expected_at: normalizeExpectedAt(),
      urgency: form.urgency as SupplyUrgency,
      note: customForm.note.trim(),
      custom_ingredient: true,
    }
    await supplyApi.createRequest(payload, scope.value)
    ElMessage.success('自定义食材已提交，标记「待总部审核」，同时进入本店要货单')
    customOpen.value = false
    customForm.name = ''
    customForm.note = ''
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '自定义食材提交失败')
  } finally {
    customSubmitting.value = false
  }
}

/** 本店要货只做需求管理，签收动作统一收敛到配货签收页。 */
function goReceipt(item: SupplyRequest) {
  emit('navigate', {
    view: 'receipt',
    requestId: item.id,
    batchNo: item.batch_no || undefined,
  })
}

/** 已签收需求跳本店溯源档案；没有批次号时进入批次台账，不在本页展开操作。 */
function goTrace(item: SupplyRequest) {
  emit('navigate', {
    view: 'trace',
    requestId: item.id,
    batchNo: item.batch_no || undefined,
  })
}

async function withdraw(item: SupplyRequest) {
  try {
    await ElMessageBox.confirm(
      `撤回后「${item.ingredient_name} · ${item.request_no}」将从需求列表移除，是否继续？`,
      '撤回要货需求',
      { confirmButtonText: '确认撤回', cancelButtonText: '保留需求', type: 'warning' },
    )
  } catch {
    return
  }
  withdrawingId.value = item.id
  try {
    await supplyApi.withdrawRequest(item.id, scope.value)
    if (editingId.value === item.id) resetForm()
    ElMessage.success('要货需求已撤回')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '撤回失败，请稍后重试')
  } finally {
    withdrawingId.value = null
  }
}

function toneClass(status: SupplyRequestStatus): string {
  return `tone-${status}`
}

function expiryText(days?: number | null): string {
  if (days === null || days === undefined) return '效期未登记'
  if (days < 0) return '已过期'
  if (days === 0) return '今日到期'
  return `${days} 天到期`
}

function openSuggestionTrace() {
  const group = aiFormGroup.value
  if (!group) return
  traceRecord.value = null
  traceRefs.value = group.knowledge_refs
  traceTitle.value = `${group.ingredient_name} · AI 补货依据`
  traceSubtitle.value = group.explanation
  traceBatchNo.value = ''
  traceBatchExpiry.value = null
  traceOrigin.value = ''
  traceCode.value = ''
  traceOpen.value = true
}

function openTrace(item: SupplyRequest) {
  traceRecord.value = item
  traceRefs.value = item.knowledge_refs || []
  traceTitle.value = `${item.ingredient_name} · 批次溯源`
  traceSubtitle.value = `${item.store_name} · ${item.request_no}${item.substitute_name ? ` · 替代 ${item.substitute_name}` : ''}`
  traceBatchNo.value = item.batch_no
  traceBatchExpiry.value = item.batch_expiry_at || null
  traceOrigin.value = item.trace_origin
  traceCode.value = item.trace_code
  traceOpen.value = true
}
</script>

<template>
  <div class="store-panel">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">STORE WORKSPACE · 01</span>
        <h2>门店要货协同</h2>
        <p>选择食材并核对可供库存，提交后查看供货商接单、配货与预计发货时间。</p>
      </div>
      <div class="sync-line">
        <span class="scope-badge">本店口径 · {{ currentStore?.name || '门店工作台' }}</span>
        <span class="sync-dot" />
        <span>自动同步 · {{ syncLabel }}</span>
        <button type="button" class="sync-btn" :disabled="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>
          刷新
        </button>
      </div>
    </header>

    <div v-if="!props.dashboard" class="panel-skeleton">
      <el-skeleton :rows="6" animated />
    </div>

    <template v-else>
      <SupplyStoreBindingCard
        :collaboration="storeCollaboration"
        :store-id="currentStoreId || null"
        :store-name="currentStore?.name"
        :loading="props.loading"
        @joined="emit('refresh')"
      />

      <section class="store-kpis" aria-label="本店要货指标">
        <article class="store-kpi current-store">
          <span class="kpi-label">当前门店</span>
          <div class="store-current-row">
            <strong>{{ currentStore?.name || '未选择门店' }}</strong>
            <span v-if="currentStore" class="store-code">{{ currentStore.code }}</span>
          </div>
          <small v-if="currentStore">
            {{ currentStore.manager }} · 今日已签收 {{ currentStore.received_today }} 单
          </small>
          <span class="store-switch-hint">门店由登录账号固定，不可切换或跨店要货</span>
        </article>

        <button
          v-for="kpi in kpis"
          :key="kpi.key"
          type="button"
          class="store-kpi status-kpi"
          :class="[`tone-${kpi.tone}`, { active: statusFilter === kpi.key }]"
          @click="statusFilter = kpi.key"
        >
          <span class="kpi-label">{{ kpi.label }}</span>
          <strong>{{ kpi.value }}</strong>
          <small>{{ kpi.hint }}</small>
          <span class="kpi-arrow"><el-icon><ArrowRight /></el-icon></span>
        </button>
      </section>

      <section v-if="!canCreate" class="request-locked-card">
        <span class="locked-icon"><el-icon><Lock /></el-icon></span>
        <div>
          <strong>要货入口已锁定</strong>
          <p>本店尚未绑定供货商企业协同。请在上方输入供货商邀请码完成绑定，绑定成功后才能提交要货。</p>
        </div>
      </section>

      <section v-if="canCreate" id="request-form" class="request-form-card">
        <header class="form-head">
          <div>
            <span class="section-kicker">{{ editingId ? 'EDIT REQUEST' : 'NEW REQUEST' }}</span>
            <h2>{{ editingId ? '修改要货需求' : '新增要货' }}</h2>
            <p>
              {{
                editingId
                  ? '仅待接单需求可修改；保存后重新进入需求列表并同步供货商端。'
                  : '选择食材后可核对可供库存与参考供货商；提交后进入本店需求列表，供货商端同步可见并接单配货。'
              }}
            </p>
          </div>
          <span class="form-store-chip">
            <el-icon><OfficeBuilding /></el-icon>
            {{ currentStore?.name || '选择门店' }}
          </span>
        </header>

        <el-form label-position="top" class="store-form" @submit.prevent="submitForm">
          <div class="store-form-grid">
            <el-form-item label="食材（标准食材库）" class="field-ingredient">
              <div ref="ingredientBox" class="ingredient-combobox" :class="{ open: ingredientOpen }">
                <div class="ingredient-input" @click="ingredientOpen = true">
                  <el-icon class="input-search"><Search /></el-icon>
                  <input
                    :value="ingredientQuery"
                    type="text"
                    autocomplete="off"
                    placeholder="搜索名称/别名/分类，如西红柿、番茄、鲜鸡蛋"
                    aria-label="搜索标准食材"
                    @input="onIngredientInput"
                    @focus="ingredientOpen = true"
                    @keydown.esc="ingredientOpen = false"
                  />
                  <button
                    v-if="ingredientQuery"
                    type="button"
                    class="input-clear"
                    aria-label="清空食材搜索"
                    @click.stop="clearIngredient"
                  >×</button>
                  <el-icon class="input-arrow" :class="{ rotated: ingredientOpen }"><ArrowDown /></el-icon>
                </div>

                <div v-if="ingredientOpen" class="ingredient-dropdown">
                  <header>
                    <span>标准食材库 <em>{{ ingredientMatches.length }} 项匹配</em></span>
                    <button type="button" @mousedown.prevent @click="openCustomDialog">
                      + 申请新增食材
                    </button>
                  </header>
                  <div class="ingredient-list">
                    <button
                      v-for="item in ingredientMatches"
                      :key="`${item.category}-${item.name}`"
                      type="button"
                      class="ingredient-option"
                      :class="{ selected: form.ingredient_name === item.name }"
                      @mousedown.prevent
                      @click="selectIngredient(item)"
                    >
                      <span class="option-main">
                        <b>{{ item.name }}</b>
                        <em v-if="item.aliases.length" class="alias-line">
                          别名：{{ item.aliases.slice(0, 3).join(' / ') }}
                        </em>
                      </span>
                      <span class="option-meta">
                        <i>{{ item.categoryLabel }}</i>
                        <i class="option-unit">
                          {{ item.primary_unit }}
                          <template v-if="item.alternate_units.length">
                            / {{ item.alternate_units.join(' / ') }}
                          </template>
                        </i>
                        <i v-if="item.stock_quantity !== undefined" class="option-stock">
                          库存 {{ formatQty(item.stock_quantity, item.stock_unit || item.primary_unit) }}
                        </i>
                        <i v-if="item.supplier_name" class="option-supplier">{{ item.supplier_name }}</i>
                      </span>
                    </button>
                    <div v-if="!ingredientMatches.length" class="ingredient-empty">
                      <el-icon><Search /></el-icon>
                      <b>未找到标准食材</b>
                      <p>可申请新增/自定义录入，提交后标记「待总部审核」并进入本店要货单。</p>
                      <button type="button" @click="openCustomDialog">申请新增食材</button>
                    </div>
                  </div>
                  <footer>支持名称、别名、分类、单位搜索 · 单位与换算规格均来自标准食材库</footer>
                </div>
              </div>
              <span class="field-hint ingredient-hint">
                <template v-if="selectedIngredient">
                  已命中标准食材 · {{ selectedIngredient.categoryLabel }} · 主单位
                  {{ selectedIngredient.primary_unit }}
                  <template v-if="selectedIngredient.alternate_units.length">
                    · 可选 {{ selectedIngredient.primary_unit }} / {{ selectedIngredient.alternate_units.join(' / ') }}
                  </template>
                  <template v-if="selectedIngredient.spec_note">
                    · 规格 {{ selectedIngredient.spec_note }}
                  </template>
                </template>
                <template v-else-if="form.ingredient_name">自定义录入 · 待总部审核</template>
                <template v-else>未命中标准库时可申请新增，不允许自由文本绕过 SKU 口径</template>
              </span>
              <div v-if="form.ingredient_name" class="stock-reference">
                <span>
                  <i>可供库存</i>
                  <b>
                    {{ storeStock ? formatQty(storeStock.available_quantity, storeStock.unit) : '暂无记录' }}
                    <template v-if="storeStock && storeStock.unit !== form.unit"> · 库存口径</template>
                  </b>
                </span>
                <span>
                  <i>参考供货商</i>
                  <b>{{ referenceSupplier }}</b>
                </span>
                <span>
                  <i>参考批次</i>
                  <b>{{ storeStock?.batch_no || '待配货生成' }}</b>
                </span>
              </div>
            </el-form-item>

            <el-form-item label="数量" class="field-quantity">
              <el-input-number
                v-model="form.quantity"
                :min="0.5"
                :step="0.5"
                :precision="1"
                controls-position="right"
                class="full-width"
              />
            </el-form-item>

            <el-form-item label="采购单位" class="field-unit">
              <el-select
                v-if="unitCanSwitch"
                v-model="form.unit"
                class="full-width unit-select"
                placeholder="按标准库规格选择"
              >
                <el-option
                  v-for="unit in selectedUnitOptions"
                  :key="unit.unit"
                  :label="unit.unit"
                  :value="unit.unit"
                >
                  <span class="unit-option-row">
                    <b>{{ unit.unit }}</b>
                    <em>1{{ unit.unit }} ≈ {{ unit.kg_per_unit }}kg</em>
                  </span>
                </el-option>
              </el-select>
              <div v-else class="unit-locked">
                <b>{{ form.unit }}</b>
                <span><el-icon><Unlock /></el-icon> 标准库带出</span>
              </div>
              <span class="field-hint unit-hint">
                {{ customIngredient ? '自定义食材单位仍从标准单位白名单选择，待总部审核。' : unitPolicyHint }}
              </span>
              <div
                v-if="selectedIngredient && (selectedIngredient.spec_note || conversionHint)"
                class="unit-conversion"
              >
                <p v-if="selectedIngredient.spec_note">
                  <i>规格参考</i>
                  <span>{{ selectedIngredient.spec_note }}</span>
                </p>
                <p v-if="conversionHint">
                  <i>计量换算</i>
                  <b>{{ conversionHint }}</b>
                </p>
                <small>换算值仅用于库存与溯源标准计量，采购仍按所选单位报货。</small>
              </div>
            </el-form-item>

            <el-form-item label="期望到货时间" class="field-expected">
              <el-date-picker
                v-model="form.expected_at"
                type="datetime"
                format="YYYY-MM-DD HH:mm"
                value-format="YYYY-MM-DDTHH:mm:ss"
                placeholder="选择未来日期与时间"
                :disabled-date="disabledPastDate"
                class="full-width"
              />
            </el-form-item>

            <el-form-item label="紧急程度" class="field-urgency">
              <el-radio-group v-model="form.urgency">
                <el-radio-button value="normal">普通</el-radio-button>
                <el-radio-button value="urgent">加急</el-radio-button>
              </el-radio-group>
              <span class="field-hint">加急需求会在看板置顶并提醒供货商优先处理。</span>
            </el-form-item>

            <el-form-item label="备注" class="field-note">
              <el-input
                v-model="form.note"
                type="textarea"
                :rows="2"
                maxlength="500"
                show-word-limit
                placeholder="如：晚市高峰前到店，优先安排冷链车"
              />
            </el-form-item>
          </div>

          <div v-if="form.ingredient_name" class="order-preview" aria-label="要货摘要">
            <span class="preview-label"><el-icon><Document /></el-icon> 本次要货摘要</span>
            <span><i>食材</i><b>{{ form.ingredient_name }}</b><em v-if="customIngredient">自定义 · 待审核</em></span>
            <span>
              <i>数量</i>
              <b>{{ formatQty(Number(form.quantity), form.unit) }}</b>
              <em v-if="form.unit !== 'kg' && standardQuantity > 0">≈ {{ standardQuantity }}kg</em>
            </span>
            <span><i>到货</i><b>{{ formatDateTime(form.expected_at) }}</b></span>
            <span><i>紧急</i><b>{{ form.urgency === 'urgent' ? '加急' : '普通' }}</b></span>
            <span><i>门店</i><b>{{ currentStore?.name || '本店' }}</b></span>
          </div>

          <footer class="form-footer">
            <div class="form-hints">
              <span class="stock-hint" :class="{ warning: storeStock && storeStock.available_quantity <= 0 }">
                <el-icon><InfoFilled /></el-icon>
                {{ stockHint() }}
              </span>
              <span v-if="aiFormHint" class="ai-stock-hint">
                <el-icon><MagicStick /></el-icon>
                AI 补货建议：{{ aiFormHint }}
                <button
                  v-if="aiFormGroup?.knowledge_refs.length"
                  type="button"
                  class="inline-link"
                  @click="openSuggestionTrace"
                >
                  查看引用
                </button>
              </span>
            </div>
            <div class="form-actions">
              <el-button v-if="editingId" @click="cancelEdit">取消修改</el-button>
              <el-button type="primary" native-type="submit" :loading="submitting">
                {{ editingId ? '保存修改' : '提交要货' }}
              </el-button>
            </div>
          </footer>
        </el-form>
      </section>

      <section class="request-board">
        <header class="board-head">
          <div>
            <span class="section-kicker">PURCHASE REQUESTS</span>
            <h2>本店需求列表</h2>
            <p>仅「待接单」需求可修改或撤回；已发货需求只提供“去签收”跳转，签收动作统一在本店配货签收页完成。</p>
          </div>
          <div class="board-tools">
            <el-input v-model="query" class="search-input" placeholder="搜索单号 / 食材" clearable>
              <template #prefix><el-icon><Search /></el-icon></template>
            </el-input>
          </div>
        </header>

        <div class="status-tabs" role="tablist" aria-label="按状态筛选需求">
          <button
            v-for="tab in statusTabs"
            :key="tab.key"
            type="button"
            role="tab"
            class="status-tab"
            :class="{ active: statusFilter === tab.key }"
            :aria-selected="statusFilter === tab.key"
            @click="statusFilter = tab.key"
          >
            {{ tab.label }}
            <em>{{ tab.count }}</em>
          </button>
        </div>

        <div class="request-table-wrap">
          <div class="request-table">
            <div class="request-thead">
              <span>编号</span>
              <span>食材</span>
              <span>数量</span>
              <span>期望到货</span>
              <span>紧急程度</span>
              <span>状态</span>
              <span>配货 / 物流批次</span>
              <span>操作</span>
            </div>

            <article
              v-for="item in filteredRequests"
              :key="item.id"
              class="request-row"
              :class="{ urgent: item.urgency === 'urgent', editing: editingId === item.id }"
            >
              <div class="cell cell-no" data-label="编号">
                <b class="mono">{{ item.request_no }}</b>
                <small>{{ item.store_name }}</small>
              </div>
              <div class="cell cell-ingredient" data-label="食材">
                <div class="ingredient-name">
                  <b>{{ item.ingredient_name }}</b>
                  <span v-if="item.substitute_name" class="substitute-dot">替代</span>
                  <span
                    v-if="item.ingredient_source === 'custom'"
                    class="custom-sku-dot"
                    :class="`review-${item.ingredient_review_status || 'pending'}`"
                  >自定义 · {{ item.ingredient_review_status_label || '待总部审核' }}</span>
                </div>
                <small>{{ item.category_label }}<template v-if="item.note"> · {{ item.note }}</template></small>
              </div>
              <div class="cell cell-qty" data-label="数量">
                <b>{{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}</b>
              </div>
              <div class="cell cell-expected" data-label="期望到货">
                <b>{{ formatDateTime(item.expected_at) }}</b>
                <small>期望送达</small>
              </div>
              <div class="cell cell-urgency" data-label="紧急程度">
                <span class="urgency-pill" :class="item.urgency">
                  {{ item.urgency === 'urgent' ? '加急' : '普通' }}
                </span>
              </div>
              <div class="cell cell-status" data-label="状态">
                <span class="supply-status-pill" :class="toneClass(item.status)">
                  <i />{{ item.status_label }}
                </span>
              </div>
              <div class="cell cell-supplier" data-label="配货 / 物流批次">
                <template v-if="item.status === 'pending'">
                  <span class="supplier-wait">待供货商接单</span>
                </template>
                <template v-else-if="item.supplier_quantity !== null">
                  <b>{{
                    supplyQuantityLabel(
                      item.supplier_quantity,
                      item.unit,
                      item.allocated_standard_quantity || item.standard_quantity,
                      item.standard_unit,
                    )
                  }}</b>
                  <small v-if="item.status === 'accepted'">已接单 · 预计发货 {{ formatDateTime(item.expected_ship_at) }}</small>
                  <small v-else-if="item.status === 'allocating'">配货中 · 预计发货 {{ formatDateTime(item.expected_ship_at) }}</small>
                  <small v-else>发货 {{ formatDateTime(item.shipped_at) }} · 预计 {{ shippedEtaLabel(item) }}</small>

                  <span v-if="item.carrier || item.tracking_no" class="logistics-line">
                    <el-icon><Van /></el-icon>
                    {{ logisticsSummary(item) }}
                  </span>
                  <div v-if="item.status === 'shipped' || item.status === 'received'" class="row-logistics-actions">
                    <button type="button" @click="openLogistics(item)">查看物流</button>
                    <button v-if="item.tracking_no" type="button" @click="copyTracking(item)">
                      复制单号
                    </button>
                  </div>
                  <span v-if="item.days_to_expiry !== null" class="row-expiry-badge">
                    {{ expiryText(item.days_to_expiry) }}<template v-if="item.near_expiry"> · 临期优先</template>
                  </span>
                  <button
                    v-if="item.batch_no"
                    type="button"
                    class="trace-link"
                    @click="openTrace(item)"
                  >
                    批次 {{ item.batch_no }} · 溯源引用
                  </button>
                </template>
                <span v-else class="supplier-wait">已接单，等待锁定批次</span>
              </div>
              <div class="cell cell-actions" data-label="操作">
                <template v-if="item.status === 'pending'">
                  <button type="button" class="row-btn edit" @click="startEdit(item)">修改</button>
                  <button
                    type="button"
                    class="row-btn withdraw"
                    :disabled="withdrawingId === item.id"
                    @click="withdraw(item)"
                  >
                    撤回
                  </button>
                </template>
                <button
                  v-else-if="item.status === 'shipped'"
                  type="button"
                  class="row-btn go-receipt"
                  @click="goReceipt(item)"
                >
                  去签收
                </button>
                <template v-else-if="item.status === 'received'">
                  <button
                    v-if="item.batch_no"
                    type="button"
                    class="row-btn batch"
                    @click="openTrace(item)"
                  >
                    查看批次
                  </button>
                  <button
                    v-if="item.batch_no"
                    type="button"
                    class="row-btn trace"
                    @click="goTrace(item)"
                  >
                    去溯源
                  </button>
                  <span v-else class="readonly-label">
                    <el-icon><Lock /></el-icon>
                    只读
                  </span>
                </template>
                <span v-else class="readonly-label">
                  <el-icon><Lock /></el-icon>
                  只读
                </span>
              </div>
            </article>
          </div>

          <div v-if="!filteredRequests.length" class="request-empty">
            <el-icon><DocumentRemove /></el-icon>
            <b>没有匹配的要货需求</b>
            <span>{{ query ? '换个关键词试试，或清空搜索条件。' : '当前筛选状态下暂无需求，可直接在上方提交新要货。' }}</span>
          </div>
        </div>

        <footer class="board-footer">
          <span>共 {{ filteredRequests.length }} 条 · 当前门店 {{ currentStore?.name || '—' }}</span>
          <span>
            <i class="live-dot" />
            每 12 秒自动刷新，也可手动同步
          </span>
        </footer>
      </section>
    </template>

    <SupplyLogisticsDialog
      v-model="logisticsOpen"
      :item="logisticsItem"
      title="本店物流与批次"
    />

    <SupplyTraceDrawer
      v-model="traceOpen"
      :title="traceTitle"
      :subtitle="traceSubtitle"
      :refs="traceRefs"
      :batch-no="traceBatchNo"
      :batch-expiry="traceBatchExpiry"
      :trace-origin="traceOrigin"
      :trace-code="traceCode"
      :supplier-name="traceRecord?.supplier_name || ''"
      :store-names="traceRecord?.store_name || ''"
      :status-label="traceRecord?.status_label || ''"
      :standards="traceStandards"
    />

    <el-dialog
      v-model="customOpen"
      title="申请新增 / 自定义食材"
      width="min(94vw, 560px)"
      append-to-body
      class="custom-ingredient-dialog"
    >
      <div class="custom-dialog-note">
        <el-icon><Warning /></el-icon>
        <p>
          标准食材库未命中时可走此入口。提交后会标记「自定义 · 待总部审核」，同步进入本店要货单；
          审核只处理食材口径，不改变接单/配货/签收状态机与库存锁定。
        </p>
      </div>
      <div class="custom-dialog-grid">
        <label>
          <span>食材名称 <em>*</em></span>
          <el-input v-model="customForm.name" maxlength="30" placeholder="如：本地鲜紫苏" />
        </label>
        <label>
          <span>分类 <em>*</em></span>
          <el-select v-model="customForm.category" class="full-width" @change="onCustomCategoryChange">
            <el-option v-for="item in SUPPLY_CATEGORY_META" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
        </label>
        <label>
          <span>采购单位 <em>*</em></span>
          <el-select v-model="customForm.unit" class="full-width">
            <el-option v-for="unit in SUPPLY_UNIT_OPTIONS" :key="unit" :label="unit" :value="unit" />
          </el-select>
        </label>
        <label>
          <span>数量 <em>*</em></span>
          <el-input-number v-model="customForm.quantity" :min="0.5" :step="0.5" :precision="1" controls-position="right" class="full-width" />
        </label>
        <label class="wide">
          <span>备注</span>
          <el-input v-model="customForm.note" type="textarea" :rows="2" maxlength="300" placeholder="如：本地农户直供，仅在周末供应" />
        </label>
      </div>
      <p class="custom-dialog-inherit">
        将沿用当前要货单的期望到货时间 <b>{{ formatDateTime(form.expected_at) }}</b> 与紧急程度
        <b>{{ form.urgency === 'urgent' ? '加急' : '普通' }}</b>；如不合适请先关闭并在表单调整。
      </p>
      <template #footer>
        <div class="custom-dialog-footer">
          <el-button @click="customOpen = false">取消</el-button>
          <el-button type="primary" :loading="customSubmitting" @click="submitCustomIngredient">
            提交待审核要货
          </el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.store-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 16px;
  color: var(--supply-ink, #142b25);
}

.panel-intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 2px 2px 0;
}

.panel-intro h2,
.form-head h2,
.request-board h2 {
  margin: 4px 0 5px;
  color: var(--supply-ink, #142b25);
  font-size: 23px;
  font-weight: 750;
  letter-spacing: -0.02em;
}

.panel-intro p,
.form-head p,
.request-board p {
  margin: 0;
  color: var(--supply-muted, #71827b);
  font-size: 13px;
  line-height: 1.65;
}

.sync-line {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  color: var(--supply-muted, #71827b);
  font-size: 12px;
  white-space: nowrap;
}

.scope-badge {
  padding: 3px 8px;
  border: 1px solid #d9e9df;
  border-radius: 999px;
  background: #f3faf6;
  color: #4f7d68;
  font-size: 9px;
  font-weight: 650;
}

.sync-dot,
.live-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #19a974;
  box-shadow: 0 0 0 4px rgba(25, 169, 116, 0.12);
}

.sync-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: 2px;
  padding: 5px 9px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 8px;
  background: #fff;
  color: var(--supply-mint, #0f7b6c);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.sync-btn:disabled {
  opacity: 0.55;
  cursor: wait;
}

.store-kpis {
  display: grid;
  grid-template-columns: minmax(210px, 1.25fr) repeat(5, minmax(112px, 1fr));
  gap: 12px;
}

.store-kpi {
  position: relative;
  min-height: 124px;
  padding: 17px 18px;
  overflow: hidden;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 10px 28px rgba(20, 43, 37, 0.04);
}

.store-kpi.current-store {
  background: linear-gradient(140deg, #123d32 0%, #0e5b4c 100%);
  color: #f3fbf7;
  border-color: transparent;
}

.store-kpi.current-store::after {
  position: absolute;
  right: -30px;
  bottom: -48px;
  width: 145px;
  height: 145px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 50%;
  box-shadow: 0 0 0 22px rgba(255, 255, 255, 0.04);
  content: '';
  pointer-events: none;
}

.kpi-label {
  display: block;
  color: inherit;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  opacity: 0.72;
}

.store-current-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 7px 0 4px;
}

.store-current-row strong {
  color: #f7fffb;
  font-size: 24px;
  line-height: 1.15;
}

.store-code {
  padding: 2px 7px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 5px;
  color: rgba(245, 255, 251, 0.8);
  font-size: 10px;
  letter-spacing: 0.08em;
}

.current-store small {
  display: block;
  min-height: 17px;
  color: rgba(235, 255, 247, 0.68);
  font-size: 11px;
}

.store-switch-hint {
  display: block;
  margin-top: 9px;
  padding-top: 8px;
  border-top: 1px solid rgba(255, 255, 255, 0.13);
  color: rgba(214, 248, 232, 0.56);
  font-size: 9px;
  line-height: 1.5;
}

.status-kpi {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.status-kpi:hover,
.status-kpi.active {
  border-color: rgba(15, 123, 108, 0.42);
  transform: translateY(-1px);
  box-shadow: 0 14px 30px rgba(20, 43, 37, 0.08);
}

.status-kpi strong {
  margin: 9px 0 3px;
  color: var(--supply-ink, #142b25);
  font-size: 28px;
  line-height: 1;
  letter-spacing: -0.04em;
}

.status-kpi small {
  color: var(--supply-muted, #71827b);
  font-size: 11px;
  line-height: 1.35;
}

.kpi-arrow {
  position: absolute;
  top: 14px;
  right: 14px;
  display: grid;
  width: 22px;
  height: 22px;
  place-items: center;
  border-radius: 50%;
  background: var(--supply-canvas, #f6faf8);
  color: var(--supply-muted, #71827b);
  font-size: 11px;
}

.status-kpi.tone-amber::before,
.status-kpi.tone-teal::before,
.status-kpi.tone-blue::before,
.status-kpi.tone-indigo::before,
.status-kpi.tone-green::before {
  position: absolute;
  top: 0;
  left: 18px;
  width: 34px;
  height: 3px;
  border-radius: 0 0 3px 3px;
  content: '';
}

.status-kpi.tone-amber::before { background: #d49318; }
.status-kpi.tone-teal::before { background: #239978; }
.status-kpi.tone-blue::before { background: #3d7fc4; }
.status-kpi.tone-indigo::before { background: #5b6fc9; }
.status-kpi.tone-green::before { background: #1c9b6d; }

.request-form-card,
.request-board {
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 12px 32px rgba(20, 43, 37, 0.045);
}

.request-form-card {
  padding: 20px 22px 16px;
  border-top: 3px solid var(--supply-mint, #0f7b6c);
}

.request-locked-card {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 14px 16px;
  border: 1px dashed #e4cda9;
  border-radius: 14px;
  background: #fffaf1;
}

.locked-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: 9px;
  background: #f5e9d5;
  color: #a67532;
}

.request-locked-card strong {
  color: #6b4d25;
  font-size: 11px;
}

.request-locked-card p {
  margin: 3px 0 0;
  color: #967d57;
  font-size: 9px;
  line-height: 1.6;
}

.form-head,
.board-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}

.form-head {
  margin-bottom: 16px;
}

.form-store-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  padding: 6px 10px;
  border: 1px solid #d7ece3;
  border-radius: 999px;
  background: #f3fbf7;
  color: #0f7b6c;
  font-size: 12px;
  font-weight: 700;
}

.store-form :deep(.el-form-item) {
  margin-bottom: 13px;
}

.store-form :deep(.el-form-item__label) {
  padding-bottom: 4px;
  color: #586a63;
  font-size: 12px;
  font-weight: 700;
}

.store-form-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 0 14px;
}

.field-ingredient { grid-column: span 2; }
.field-quantity { grid-column: span 1; }
.field-unit { grid-column: span 1; }
.field-expected { grid-column: span 2; }
.field-urgency { grid-column: span 2; }
.field-note { grid-column: span 4; }

.field-hint {
  display: block;
  margin-top: 3px;
  color: #899891;
  font-size: 10.5px;
  line-height: 1.45;
}

.ingredient-hint {
  min-height: 15px;
}

.ingredient-combobox {
  position: relative;
  width: 100%;
  z-index: 12;
}

.ingredient-input {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  padding: 0 10px;
  border: 1px solid #d7e2dc;
  border-radius: 8px;
  background: #fff;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.ingredient-input:focus-within,
.ingredient-combobox.open .ingredient-input {
  border-color: #0f7b6c;
  box-shadow: 0 0 0 3px rgba(15, 123, 108, 0.09);
}

.ingredient-input input {
  min-width: 0;
  flex: 1;
  border: 0;
  outline: 0;
  background: transparent;
  color: #203a30;
  font-size: 12px;
}

.ingredient-input input::placeholder { color: #a6b1ac; }
.input-search, .input-arrow { color: #8a9b93; font-size: 13px; flex: none; }
.input-arrow { transition: transform 0.18s ease; }
.input-arrow.rotated { transform: rotate(180deg); }
.input-clear {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  flex: none;
  border: 0;
  border-radius: 50%;
  background: #eef3f0;
  color: #77877f;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
}

.ingredient-dropdown {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  z-index: 80;
  width: 100%;
  min-width: min(350px, calc(100vw - 32px));
  overflow: hidden;
  border: 1px solid rgba(36, 92, 70, 0.18);
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 22px 50px rgba(17, 54, 39, 0.18);
}

.ingredient-dropdown > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px 8px;
  border-bottom: 1px solid #edf2ef;
  color: #62786c;
  font-size: 10px;
  font-weight: 700;
}
.ingredient-dropdown > header em { margin-left: 4px; color: #9aaba1; font-style: normal; font-weight: 500; }
.ingredient-dropdown > header button {
  border: 0;
  background: transparent;
  color: #0f7b6c;
  font-size: 10px;
  font-weight: 750;
  cursor: pointer;
  white-space: nowrap;
}

.ingredient-list { max-height: 310px; overflow-y: auto; overscroll-behavior: contain; padding: 5px; }
.ingredient-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  width: 100%;
  padding: 8px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  text-align: left;
  cursor: pointer;
}
.ingredient-option:hover,
.ingredient-option.selected { background: #eff9f4; }
.option-main { display: flex; flex-direction: column; min-width: 0; gap: 2px; }
.option-main b { color: #244f3b; font-size: 12px; }
.alias-line { color: #97a79e; font-size: 9px; font-style: normal; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.option-meta { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 4px; flex: none; max-width: 62%; }
.option-meta i { padding: 2px 5px; border-radius: 4px; background: #f2f6f3; color: #74877c; font-size: 8.5px; font-style: normal; white-space: nowrap; }
.option-meta .option-unit { background: #e7f5ed; color: #237a59; font-weight: 700; }
.option-meta .option-stock { background: #fff4dd; color: #98621a; }
.option-meta .option-supplier { max-width: 120px; overflow: hidden; text-overflow: ellipsis; }
.ingredient-empty { display: flex; flex-direction: column; align-items: center; gap: 5px; padding: 24px 14px; text-align: center; }
.ingredient-empty .el-icon { color: #93a49a; font-size: 22px; }
.ingredient-empty b { color: #4e6a5b; font-size: 12px; }
.ingredient-empty p { max-width: 280px; margin: 0; color: #96a49c; font-size: 9.5px; line-height: 1.55; }
.ingredient-empty button { margin-top: 4px; padding: 6px 10px; border: 1px solid #b9d9c8; border-radius: 7px; background: #f1faf5; color: #217559; font-size: 10px; font-weight: 700; cursor: pointer; }
.ingredient-dropdown > footer { padding: 7px 12px; border-top: 1px solid #edf2ef; background: #fbfdfc; color: #9aa9a1; font-size: 8.5px; line-height: 1.4; }

.unit-locked {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  width: 100%;
  height: 34px;
  padding: 0 10px;
  border: 1px solid #dfe8e3;
  border-radius: 8px;
  background: #f6faf8;
}
.unit-locked b { color: #1d6048; font-size: 13px; }
.unit-locked span { display: inline-flex; align-items: center; gap: 3px; color: #8b9b93; font-size: 8.5px; white-space: nowrap; }
.unit-hint { min-height: 15px; }
.unit-select :deep(.el-select__wrapper) { min-height: 34px; }
.unit-option-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.unit-option-row b { font-size: 12px; }
.unit-option-row em { color: #8b9b93; font-size: 9px; font-style: normal; }
.unit-conversion {
  width: 100%;
  margin-top: 6px;
  padding: 7px 9px;
  border: 1px dashed #cfe4d8;
  border-radius: 8px;
  background: #f8fcfa;
  line-height: 1.55;
}
.unit-conversion p { display: flex; align-items: baseline; gap: 7px; margin: 0; }
.unit-conversion i {
  flex: none;
  padding: 1px 5px;
  border-radius: 4px;
  background: #e8f5ee;
  color: #2a7357;
  font-size: 8px;
  font-style: normal;
  font-weight: 700;
}
.unit-conversion span { color: #5d7668; font-size: 9px; }
.unit-conversion b { color: #166144; font-size: 10px; }
.unit-conversion small { display: block; margin-top: 3px; color: #9aaba2; font-size: 8px; line-height: 1.45; }
.order-preview em { color: #237a59; font-size: 9px; font-style: normal; font-weight: 700; }

.order-preview {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 2px 0 12px;
  padding: 9px 12px;
  border: 1px solid #dcebe4;
  border-radius: 9px;
  background: #f8fcfa;
}
.order-preview .preview-label { display: inline-flex; align-items: center; gap: 4px; color: #2b6d52; font-size: 10px; font-weight: 800; }
.order-preview > span:not(.preview-label) { display: inline-flex; align-items: baseline; gap: 4px; }
.order-preview i { color: #93a29a; font-size: 8.5px; font-style: normal; }
.order-preview b { color: #355b49; font-size: 10px; }
.order-preview em { padding: 2px 5px; border-radius: 4px; background: #fff1d5; color: #946018; font-size: 8px; font-style: normal; font-weight: 700; }
.custom-sku-dot { padding: 2px 5px; border-radius: 999px; background: #fff2d8; color: #936019; font-size: 8px; font-weight: 700; white-space: nowrap; }
.custom-sku-dot.review-approved { background: #e6f7ee; color: #247b58; }
.custom-sku-dot.review-rejected { background: #fdece8; color: #aa503b; }

.form-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding-top: 10px;
  border-top: 1px dashed #e7eeea;
}

.stock-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #73827b;
  font-size: 11.5px;
  line-height: 1.5;
}

.stock-hint.warning {
  color: #b0643d;
}

.form-hints {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}
.ai-stock-hint {
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  color: #48796a;
  font-size: 10.5px;
  line-height: 1.5;
}
.ai-stock-hint .el-icon { color: #0f7b6c; }
.inline-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: #0f7b6c;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}
.inline-link:hover { text-decoration: underline; }

.form-actions {
  display: flex;
  flex-shrink: 0;
  gap: 8px;
}

.request-board {
  overflow: hidden;
}

.board-head {
  padding: 18px 22px 12px;
}

.board-tools {
  display: flex;
  align-items: center;
  gap: 8px;
}

.search-input {
  width: 220px;
}

.status-tabs {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 0 20px 12px;
  overflow-x: auto;
  scrollbar-width: none;
}

.status-tabs::-webkit-scrollbar { display: none; }

.status-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
  padding: 7px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #72817a;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.status-tab:hover { background: #f2f8f5; color: #0f7b6c; }
.status-tab.active { background: #e7f5f0; color: #0f7b6c; font-weight: 700; }
.status-tab em {
  padding: 1px 5px;
  border-radius: 999px;
  background: rgba(15, 123, 108, 0.08);
  font-size: 10px;
  font-style: normal;
}

.request-table-wrap {
  max-height: min(58vh, 560px);
  overflow: auto;
  border-top: 1px solid #edf2ef;
  overscroll-behavior: contain;
}

.request-table {
  min-width: 980px;
}

.request-thead,
.request-row {
  display: grid;
  grid-template-columns: 128px minmax(150px, 1.35fr) 72px 112px 82px 96px minmax(170px, 1.15fr) 106px;
  align-items: center;
  gap: 10px;
  padding: 0 20px;
}

.request-thead {
  position: sticky;
  top: 0;
  z-index: 2;
  min-height: 36px;
  background: #f8fbf9;
  color: #899790;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.05em;
}

.request-row {
  min-height: 68px;
  border-top: 1px solid #eff4f1;
  transition: background 0.16s ease;
}

.request-row:hover { background: #fbfdfc; }
.request-row.urgent { background: #fffdf8; }
.request-row.urgent:hover { background: #fffaf0; }
.request-row.editing { background: #f4fbf7; box-shadow: inset 3px 0 0 #0f7b6c; }

.cell {
  min-width: 0;
  font-size: 12px;
}

.cell b {
  display: block;
  overflow: hidden;
  color: #243b33;
  font-size: 12.5px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell small {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  color: #8b9992;
  font-size: 10.5px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mono {
  color: #0f7b6c !important;
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 11px !important;
  letter-spacing: -0.02em;
}

.ingredient-name {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.ingredient-name b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.substitute-dot {
  flex-shrink: 0;
  padding: 1px 4px;
  border-radius: 3px;
  background: #fff1df;
  color: #b46a1f;
  font-size: 9px;
  font-weight: 700;
}

.urgency-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 40px;
  padding: 3px 7px;
  border-radius: 5px;
  background: #f2f6f3;
  color: #6e7e76;
  font-size: 10.5px;
  font-weight: 700;
}

.urgency-pill.urgent {
  background: #fff0e0;
  color: #b45f1f;
}

.supply-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.supply-status-pill i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
}

.supply-status-pill.tone-pending { background: #fff6e6; color: #a56c18; }
.supply-status-pill.tone-accepted { background: #e8f7f1; color: #1d7657; }
.supply-status-pill.tone-allocating { background: #edf5ff; color: #2f6ca8; }
.supply-status-pill.tone-shipped { background: #eef1ff; color: #4b5caf; }
.supply-status-pill.tone-received { background: #eaf8f0; color: #19845c; }

.supplier-wait { color: #a2aea8; font-size: 11.5px; }

.logistics-line {
  display: flex;
  align-items: center;
  gap: 4px;
  overflow: hidden;
  margin-top: 3px;
  color: #39715a;
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-logistics-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 3px;
}

.row-logistics-actions button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #1b7658;
  font: inherit;
  font-size: 9.5px;
  font-weight: 700;
  cursor: pointer;
}

.row-logistics-actions button:hover {
  text-decoration: underline;
}

.stock-reference {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin-top: 7px;
  padding: 7px 9px;
  border: 1px solid #dcece3;
  border-radius: 9px;
  background: #f7fcf9;
}

.stock-reference span {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  min-width: 0;
  font-size: 10px;
}

.stock-reference i {
  color: #879d90;
  font-style: normal;
}

.stock-reference b {
  overflow: hidden;
  max-width: 190px;
  color: #286149;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-expiry-badge {
  display: inline-block;
  margin-top: 3px;
  padding: 1px 5px;
  border-radius: 3px;
  background: #e8f7f3;
  color: #157963;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}
.trace-link {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  padding: 0;
  border: 0;
  background: transparent;
  color: #0f7b6c;
  font: inherit;
  font-size: 9.5px;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.trace-link:hover { text-decoration: underline; }

.row-btn {
  padding: 0;
  border: 0;
  background: transparent;
  font: inherit;
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
}

.row-btn + .row-btn { margin-left: 8px; }
.row-btn.edit { color: #0f7b6c; }
.row-btn.withdraw { color: #af5d3e; }
.row-btn.go-receipt { color: #2f6ca8; }
.row-btn.batch { color: #2f6ca8; }
.row-btn.trace { color: #25705a; }
.row-btn:hover { text-decoration: underline; }
.row-btn:disabled { opacity: 0.5; cursor: wait; }

.readonly-label {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: #9ba8a2;
  font-size: 10.5px;
}

.request-empty {
  display: flex;
  min-height: 190px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #94a19b;
  text-align: center;
}

.request-empty .el-icon { color: #b4c2bb; font-size: 25px; }
.request-empty b { color: #53645c; font-size: 13px; }
.request-empty span { font-size: 11.5px; }

.board-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 22px;
  border-top: 1px solid #eff4f1;
  color: #8a9891;
  font-size: 10.5px;
}

.board-footer span:last-child { display: inline-flex; align-items: center; gap: 6px; }

.panel-skeleton {
  padding: 24px;
  border: 1px solid var(--supply-line, #e4ebe7);
  border-radius: 18px;
  background: #fff;
}

@media (max-width: 1180px) {
  .store-kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .store-kpi.current-store { grid-column: span 2; }
  .request-thead,
  .request-row { grid-template-columns: 118px minmax(130px, 1.2fr) 64px 102px 74px 88px minmax(145px, 1fr) 100px; }
}

@media (max-width: 900px) {
  .panel-intro { align-items: flex-start; flex-direction: column; gap: 8px; }
  .store-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .store-kpi.current-store { grid-column: span 2; }
  .store-form-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .field-ingredient { grid-column: span 2; }
  .field-quantity { grid-column: span 1; }
  .field-unit { grid-column: span 1; }
  .field-expected { grid-column: span 2; }
  .field-urgency { grid-column: span 2; }
  .field-note { grid-column: span 4; }
  .form-footer { align-items: flex-start; flex-direction: column; }
  .form-actions { width: 100%; justify-content: flex-end; }
  .board-head { align-items: stretch; flex-direction: column; gap: 10px; }
  .search-input { width: 100%; }
}

@media (max-width: 640px) {
  .store-panel { gap: 12px; }
  .panel-intro h2,
  .form-head h2,
  .request-board h2 { font-size: 20px; }
  .sync-line { white-space: normal; }
  .store-kpis { gap: 9px; }
  .store-kpi { min-height: 112px; padding: 14px; }
  .store-kpi.current-store { min-height: 132px; }
  .store-current-row strong { font-size: 21px; }
  .request-form-card { padding: 16px 14px 14px; }
  .store-form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .field-ingredient,
  .field-expected,
  .field-urgency,
  .field-note { grid-column: span 2; }
  .field-quantity,
  .field-unit { grid-column: span 1; }
  .form-head { flex-direction: column; gap: 8px; }
  .board-head { padding: 16px 14px 10px; }
  .status-tabs {
    flex-wrap: wrap;
    padding: 0 12px 10px;
    overflow-x: visible;
  }
  .status-tab { flex-shrink: 0; }
  .request-table { min-width: 0; }
  .request-thead { display: none; }
  .request-row {
    display: grid;
    min-height: 0;
    grid-template-columns: 1fr 1fr;
    gap: 11px 12px;
    margin: 0 12px;
    padding: 14px 2px;
  }
  .request-row.urgent { background: transparent; }
  .cell { position: relative; padding-top: 13px; }
  .cell::before {
    position: absolute;
    top: 0;
    left: 0;
    color: #a0ada7;
    content: attr(data-label);
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 0.04em;
  }
  .cell-ingredient,
  .cell-actions { grid-column: span 2; }
  .cell-no b { font-size: 10.5px; }
  .cell-actions { padding-top: 11px; border-top: 1px dashed #edf2ef; }
  .request-empty { min-height: 160px; padding: 16px; }
  .board-footer { align-items: flex-start; flex-direction: column; gap: 5px; padding: 11px 14px; }
}

.custom-dialog-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 14px;
  padding: 10px 12px;
  border: 1px solid #f0dfc0;
  border-radius: 9px;
  background: #fffaf0;
  color: #8a6b36;
}
.custom-dialog-note .el-icon { margin-top: 2px; flex: none; color: #b7842f; }
.custom-dialog-note p { margin: 0; font-size: 10.5px; line-height: 1.65; }
.custom-dialog-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 14px; }
.custom-dialog-grid label { display: flex; flex-direction: column; gap: 5px; min-width: 0; }
.custom-dialog-grid label.wide { grid-column: 1 / -1; }
.custom-dialog-grid label > span { color: #596b62; font-size: 11px; font-weight: 700; }
.custom-dialog-grid label > span em { color: #c0664c; font-style: normal; }
.custom-dialog-inherit { margin: 13px 0 0; padding: 8px 10px; border-radius: 7px; background: #f4f9f6; color: #7c8f85; font-size: 9.5px; line-height: 1.6; }
.custom-dialog-inherit b { color: #3f6652; }
.custom-dialog-footer { display: flex; justify-content: flex-end; gap: 7px; }
.custom-dialog-footer :deep(.el-button) { margin-left: 0; }

@media (max-width: 560px) {
  .custom-dialog-grid { grid-template-columns: 1fr; }
  .ingredient-dropdown { min-width: 0; width: min(100%, calc(100vw - 48px)); max-width: calc(100vw - 48px); }
  .option-meta { max-width: 55%; }
}
</style>
