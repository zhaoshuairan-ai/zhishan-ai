<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyRequest } from '@/api/types'
import {
  copyText,
  formatSupplyTime,
  logisticsSummary,
  shippedEtaLabel,
  supplyQuantityLabel,
  SUPPLY_STATUS_LABELS,
} from '@/utils/supply'

const props = defineProps<{
  modelValue: boolean
  item: SupplyRequest | null
  title?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const timeline = computed(() => {
  const item = props.item
  if (!item) return []
  return [
    { key: 'created', label: '门店提交', at: item.created_at, note: item.store_name },
    { key: 'accepted', label: '供货商接单', at: item.accepted_at, note: item.supplier_name },
    { key: 'packed', label: '锁定批次配货', at: item.packed_at, note: item.batch_no ? `批次 ${item.batch_no}` : '待生成批次' },
    { key: 'shipped', label: '冷链发货', at: item.shipped_at, note: logisticsSummary(item) },
    { key: 'received', label: '门店签收', at: item.received_at, note: item.received_at ? '验收完成，批次已入本店溯源' : '待门店确认签收' },
  ]
})

function copyTracking() {
  if (!props.item) return
  void copyText(props.item.tracking_no, '物流单号已复制')
}
</script>

<template>
  <el-dialog
    v-model="visible"
    class="supply-logistics-dialog"
    width="min(94vw, 560px)"
    :close-on-click-modal="false"
    append-to-body
  >
    <template #header>
      <div class="logistics-head">
        <span class="logistics-mark"><el-icon><Van /></el-icon></span>
        <div>
          <strong>{{ title || '物流与批次详情' }}</strong>
          <small v-if="item">
            {{ item.request_no }} · {{ item.ingredient_name }} ·
            {{ supplyQuantityLabel(item.quantity, item.unit, item.standard_quantity, item.standard_unit) }}
          </small>
        </div>
        <span v-if="item" class="logistics-status">{{ SUPPLY_STATUS_LABELS[item.status] }}</span>
      </div>
    </template>

    <template v-if="item">
      <section class="logistics-summary">
        <div>
          <span>物流公司</span>
          <strong>{{ item.carrier || '待填写' }}</strong>
        </div>
        <div>
          <span>运单号</span>
          <strong class="mono">{{ item.tracking_no || '待填写' }}</strong>
          <button v-if="item.tracking_no" type="button" class="copy-btn" @click="copyTracking">
            <el-icon><CopyDocument /></el-icon>
            复制单号
          </button>
        </div>
        <div>
          <span>发货时间</span>
          <strong>{{ formatSupplyTime(item.shipped_at) }}</strong>
        </div>
        <div>
          <span>预计到货</span>
          <strong>{{ shippedEtaLabel(item) }}</strong>
        </div>
        <div>
          <span>批次号</span>
          <strong class="mono">{{ item.batch_no || '待生成' }}</strong>
        </div>
        <div>
          <span>批次到期</span>
          <strong>{{ formatSupplyTime(item.batch_expiry_at) }}</strong>
        </div>
      </section>

      <p v-if="item.shipping_note" class="shipping-note">
        <el-icon><InfoFilled /></el-icon>
        {{ item.shipping_note }}
      </p>

      <section class="logistics-timeline" aria-label="物流节点">
        <div
          v-for="node in timeline"
          :key="node.key"
          class="timeline-node"
          :class="{ done: Boolean(node.at), current: node.key === item.status }"
        >
          <i />
          <div>
            <strong>{{ node.label }}</strong>
            <span>{{ node.at ? formatSupplyTime(node.at) : '待发生' }}</span>
            <small>{{ node.note }}</small>
          </div>
        </div>
      </section>

      <div class="receive-tip">
        <el-icon><CircleCheck /></el-icon>
        <span>
          到店后请先核对批次号、温度记录与效期，再在「配货签收」确认签收；
          签收后会同步本店 KPI、履约率与批次溯源状态。
        </span>
      </div>
    </template>

    <el-empty v-else description="暂无物流记录" :image-size="72" />

    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button v-if="item?.tracking_no" type="primary" plain @click="copyTracking">
        复制运单号
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.logistics-head {
  display: flex;
  align-items: center;
  gap: 11px;
}
.logistics-mark {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  border-radius: 12px;
  background: linear-gradient(145deg, #e7f8ef, #c4ead8);
  color: #1c7455;
  font-size: 19px;
}
.logistics-head strong {
  display: block;
  color: #1b4435;
  font-size: 17px;
}
.logistics-head small {
  display: block;
  margin-top: 3px;
  color: #80968a;
  font-size: 11px;
}
.logistics-status {
  margin-left: auto;
  padding: 4px 9px;
  border-radius: 999px;
  background: #e9f7ef;
  color: #257657;
  font-size: 11px;
  font-weight: 700;
}
.logistics-summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  padding: 12px;
  border: 1px solid #dcebe3;
  border-radius: 14px;
  background: #f8fcfa;
}
.logistics-summary > div {
  min-width: 0;
  padding: 6px 8px;
  border-radius: 9px;
  background: #fff;
}
.logistics-summary span {
  display: block;
  color: #8ba094;
  font-size: 10px;
}
.logistics-summary strong {
  display: block;
  margin-top: 3px;
  color: #2b5442;
  font-size: 12px;
  line-height: 1.5;
  word-break: break-all;
}
.copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-top: 4px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: #1d7c5c;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}
.shipping-note,
.receive-tip {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 10px 0 0;
  padding: 9px 11px;
  border-radius: 10px;
  background: #f2faf6;
  color: #547767;
  font-size: 11px;
  line-height: 1.65;
}
.logistics-timeline {
  display: flex;
  flex-direction: column;
  gap: 0;
  margin: 14px 4px 0;
}
.timeline-node {
  position: relative;
  display: flex;
  gap: 10px;
  padding-bottom: 13px;
  color: #9aaca1;
}
.timeline-node > i {
  position: relative;
  z-index: 1;
  width: 9px;
  height: 9px;
  flex: 0 0 9px;
  margin-top: 3px;
  border: 2px solid #d9e7df;
  border-radius: 50%;
  background: #fff;
}
.timeline-node:not(:last-child)::before {
  content: '';
  position: absolute;
  top: 8px;
  bottom: 0;
  left: 4px;
  width: 1px;
  background: #e2ede7;
}
.timeline-node.done > i {
  border-color: #39a47a;
  background: #39a47a;
}
.timeline-node.done > div strong {
  color: #306149;
}
.timeline-node > div {
  min-width: 0;
}
.timeline-node strong {
  display: block;
  font-size: 12px;
}
.timeline-node span {
  display: inline-block;
  margin-left: 7px;
  color: #8fa59a;
  font-size: 10px;
}
.timeline-node small {
  display: block;
  margin-top: 2px;
  color: #93a79c;
  font-size: 10px;
  line-height: 1.5;
  word-break: break-all;
}
.receive-tip {
  background: #fffaf0;
  color: #8e734d;
}
.mono {
  font-family: 'SFMono-Regular', Consolas, monospace;
}
@media (max-width: 560px) {
  .logistics-summary {
    grid-template-columns: 1fr;
  }
}
</style>
