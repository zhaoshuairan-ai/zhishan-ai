<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import type { SupplyKnowledgeRef } from '@/api/types'
import { formatDate } from '@/utils/format'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title?: string
    subtitle?: string
    refs?: SupplyKnowledgeRef[]
    batchNo?: string
    batchExpiry?: string | null
    traceOrigin?: string
    traceCode?: string
    supplierName?: string
    storeNames?: string
    statusLabel?: string
    standards?: string[]
    mode?: 'trace' | 'knowledge'
  }>(),
  {
    title: '批次溯源与知识引用',
    subtitle: '',
    refs: () => [],
    batchNo: '',
    batchExpiry: null,
    traceOrigin: '',
    traceCode: '',
    supplierName: '',
    storeNames: '',
    statusLabel: '',
    standards: () => [],
    mode: 'trace',
  },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: boolean): void
  (event: 'ask-ai', payload: { batchNo: string; title: string; traceCode: string }): void
}>()

const router = useRouter()
const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const hasBatch = computed(() => Boolean(props.batchNo || props.traceOrigin || props.traceCode))

function openEntry(ref: SupplyKnowledgeRef) {
  if (!ref.entry_id) return
  visible.value = false
  router.push({ path: '/knowledge', query: { entry: String(ref.entry_id) } })
}

function askAi() {
  const titles = props.refs.map((ref) => ref.title).join('、')
  const question = [
    `请结合批次 ${props.batchNo || '（未登记）'} 和到期日 ${formatDate(props.batchExpiry)}，`,
    `解释这批「${props.title}」的临期优先分配依据。`,
    titles ? `可引用智库：${titles}。` : '',
    '请区分“标签/批次追溯线索”和“实验室检测结论”。',
  ]
    .filter(Boolean)
    .join('')
  window.dispatchEvent(
    new CustomEvent('fsai:ask', {
      detail: {
        question,
        context: {
          source: 'supply_trace',
          batch_no: props.batchNo,
          batch_expiry_at: props.batchExpiry,
          title: props.title,
          knowledge_slugs: props.refs.map((ref) => ref.slug),
        },
      },
    }),
  )
  emit('ask-ai', { batchNo: props.batchNo, title: props.title, traceCode: props.traceCode })
  visible.value = false
}
</script>

<template>
  <el-drawer
    v-model="visible"
    size="min(92vw, 460px)"
    class="supply-trace-drawer"
    :with-header="false"
  >
    <div class="trace-head">
      <div>
        <span class="trace-kicker"><el-icon><Link /></el-icon> 食品安全追溯</span>
        <h3>{{ title }}</h3>
        <p v-if="subtitle">{{ subtitle }}</p>
      </div>
      <button class="trace-close" type="button" aria-label="关闭" @click="visible = false">×</button>
    </div>

    <div v-if="hasBatch" class="batch-panel">
      <div class="batch-row">
        <span>批次号</span>
        <strong>{{ batchNo || '未登记' }}</strong>
      </div>
      <div class="batch-row">
        <span>到期日</span>
        <strong>{{ formatDate(batchExpiry) }}</strong>
      </div>
      <div v-if="traceOrigin" class="batch-row">
        <span>来源产地</span>
        <strong>{{ traceOrigin }}</strong>
      </div>
      <div v-if="traceCode" class="batch-row">
        <span>追溯码</span>
        <strong>{{ traceCode }}</strong>
      </div>
      <div v-if="supplierName" class="batch-row">
        <span>供应商 / 基地</span>
        <strong>{{ supplierName }}</strong>
      </div>
      <div v-if="storeNames" class="batch-row">
        <span>发往门店</span>
        <strong>{{ storeNames }}</strong>
      </div>
      <div v-if="statusLabel" class="batch-row">
        <span>签收状态</span>
        <strong>{{ statusLabel }}</strong>
      </div>
      <div v-if="standards.length" class="batch-row batch-row--standards">
        <span>食安标准</span>
        <div class="trace-standards">
          <span v-for="standard in standards" :key="standard">{{ standard }}</span>
        </div>
      </div>
    </div>

    <div v-if="traceOrigin || supplierName || storeNames" class="trace-chain">
      <div class="chain-node">
        <span>01 · 产地 / 仓储</span>
        <strong>{{ traceOrigin || '待补充' }}</strong>
      </div>
      <i class="chain-arrow">→</i>
      <div class="chain-node">
        <span>02 · 供货商 / 基地</span>
        <strong>{{ supplierName || '待补充' }}</strong>
      </div>
      <i class="chain-arrow">→</i>
      <div class="chain-node">
        <span>03 · 发往门店</span>
        <strong>{{ storeNames || '待分配' }}</strong>
      </div>
    </div>

    <div class="trace-note">
      <el-icon><InfoFilled /></el-icon>
      <span>
        {{ mode === 'knowledge' ? '以下为批次关联的知识库与标准引用；' : '知识引用来自智膳智库；' }}
        标准原文与微生物、农残等检测结论以官方文本/实验室结果为准。
      </span>
    </div>

    <div class="source-list">
      <div v-for="ref in refs" :key="ref.slug" class="source-card">
        <div class="source-top">
          <span class="source-slug">{{ ref.slug }}</span>
          <span v-if="ref.source_name" class="source-name">{{ ref.source_name }}</span>
        </div>
        <h4>{{ ref.title }}</h4>
        <p v-if="ref.reason" class="source-reason">{{ ref.reason }}</p>
        <p v-if="ref.summary" class="source-summary">{{ ref.summary }}</p>
        <div class="source-actions">
          <el-button
            v-if="ref.entry_id"
            text
            type="primary"
            size="small"
            @click="openEntry(ref)"
          >
            查看智库原文 →
          </el-button>
          <span v-else class="source-missing">智库条目未就绪，可在知识库搜索同名条目</span>
        </div>
      </div>
      <el-empty v-if="!refs.length" description="暂无知识引用" :image-size="72" />
    </div>

    <div class="trace-footer">
      <el-button plain @click="visible = false">关闭</el-button>
      <el-button type="primary" @click="askAi">
        <el-icon><ChatDotRound /></el-icon>
        问伴随 AI
      </el-button>
    </div>
  </el-drawer>
</template>

<style scoped>
.supply-trace-drawer :deep(.el-drawer__body) {
  padding: 0;
  display: flex;
  flex-direction: column;
  background: #f8faf8;
}
.trace-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 22px 22px 16px;
  background: linear-gradient(135deg, #102d2a, #1b4d44);
  color: #f8fffb;
}
.trace-kicker {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  letter-spacing: 0.08em;
  color: #9fe0ce;
  text-transform: uppercase;
}
.trace-head h3 {
  margin: 7px 0 4px;
  font-size: 20px;
  line-height: 1.35;
}
.trace-head p {
  margin: 0;
  color: #e2f4ec;
  font-size: 12px;
  line-height: 1.6;
}
.trace-close {
  flex: none;
  width: 30px;
  height: 30px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  border-radius: 50%;
  background: transparent;
  color: #fff;
  font-size: 20px;
  line-height: 1;
  cursor: pointer;
}
.batch-panel {
  margin: 16px 18px 0;
  padding: 14px 16px;
  border: 1px solid #d7e7df;
  border-radius: 14px;
  background: #fff;
}
.batch-row {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 5px 0;
  font-size: 12px;
  color: #6b7f78;
}
.batch-row strong {
  color: #203b34;
  text-align: right;
  word-break: break-all;
}
.batch-row--standards {
  align-items: flex-start;
}
.trace-standards {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 4px;
}
.trace-standards span {
  padding: 2px 6px;
  border-radius: 5px;
  background: #eaf5f0;
  color: #2f6c5a;
  font-size: 10px;
}
.trace-chain {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 12px minmax(0, 1fr) 12px minmax(0, 1fr);
  align-items: center;
  gap: 3px;
  margin: 12px 18px 0;
  padding: 10px;
  border: 1px dashed #d5e6dd;
  border-radius: 12px;
  background: #f6fbf8;
}
.chain-node {
  min-width: 0;
  text-align: center;
}
.chain-node span {
  display: block;
  color: #93a59b;
  font-size: 8px;
}
.chain-node strong {
  display: block;
  overflow: hidden;
  margin-top: 3px;
  color: #315848;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chain-arrow {
  color: #8fbaa3;
  font-size: 11px;
  font-style: normal;
  text-align: center;
}
.trace-note {
  display: flex;
  gap: 7px;
  margin: 14px 18px 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fff7e8;
  color: #8a6220;
  font-size: 11px;
  line-height: 1.6;
}
.source-list {
  flex: 1;
  overflow-y: auto;
  padding: 14px 18px 20px;
  display: grid;
  gap: 10px;
}
.source-card {
  padding: 13px 14px;
  border: 1px solid #dfe9e4;
  border-radius: 13px;
  background: #fff;
}
.source-top {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
  font-size: 10px;
}
.source-slug {
  padding: 2px 6px;
  border-radius: 5px;
  background: #eaf5f0;
  color: #2f6c5a;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.source-name {
  overflow: hidden;
  color: #8a9b94;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.source-card h4 {
  margin: 8px 0 4px;
  color: #1f3a32;
  font-size: 14px;
}
.source-reason {
  margin: 0 0 5px;
  color: #3f7161;
  font-size: 11px;
  font-weight: 600;
}
.source-summary {
  margin: 0;
  color: #70837b;
  font-size: 11px;
  line-height: 1.65;
}
.source-actions {
  margin-top: 5px;
  min-height: 24px;
}
.source-actions :deep(.el-button) {
  padding: 0;
}
.source-missing {
  color: #a1ada8;
  font-size: 10px;
}
.trace-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 18px calc(14px + env(safe-area-inset-bottom));
  border-top: 1px solid #e2ebe6;
  background: #fff;
}
@media (max-width: 520px) {
  .trace-head {
    padding: 18px 16px 14px;
  }
  .trace-head h3 {
    font-size: 18px;
  }
  .batch-panel,
  .trace-note {
    margin-left: 12px;
    margin-right: 12px;
  }
  .source-list {
    padding-left: 12px;
    padding-right: 12px;
  }
  .trace-footer {
    padding-left: 12px;
    padding-right: 12px;
  }
}
</style>

