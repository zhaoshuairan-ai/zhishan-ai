<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { formatDate } from '@/utils/format'
import type { KnowledgeEntry } from '@/api/types'

const props = withDefaults(
  defineProps<{
    visible: boolean
    entry: KnowledgeEntry | null
    related: KnowledgeEntry[]
    loading?: boolean
    profileText?: string
  }>(),
  {
    loading: false,
    profileText: '尚未同步健康画像',
  },
)

const emit = defineEmits<{
  (event: 'update:visible', value: boolean): void
  (event: 'closed'): void
  (event: 'ask', entry: KnowledgeEntry): void
  (event: 'add-avoid', label: string): void
  (event: 'detect'): void
  (event: 'open-related', id: number): void
}>()

type RiskTone = 'amber' | 'coral' | 'blue' | 'mint'

interface RiskInfo {
  tone: RiskTone
  label: string
  text: string
  avoid: string
}

interface DetailSection {
  key: string
  label: string
  text: string
  open: boolean
}

const bodyRef = ref<HTMLElement | null>(null)

const visibleModel = computed({
  get: () => props.visible,
  set: (value: boolean) => emit('update:visible', value),
})

const entry = computed(() => props.entry)

const normalizedText = (value: unknown) =>
  String(value || '')
    .replace(/\s+/g, '')
    .replace(/[，。；：、,.;:！？!?]/g, '')

const entryText = computed(() => {
  if (!entry.value) return ''
  return [
    entry.value.title,
    entry.value.summary,
    entry.value.content,
    ...(entry.value.keywords || []),
    ...(entry.value.aliases || []),
  ]
    .filter(Boolean)
    .join(' ')
})

const hasGluten = computed(() =>
  /小麦|麸质|面筋|面粉/.test(entryText.value) &&
  ['ingredient', 'dish', 'safety'].includes(entry.value?.category || ''),
)

const hasDairy = computed(() =>
  /乳粉|牛奶|乳制品|乳清|奶酪|黄油/.test(
    [entry.value?.title, ...(entry.value?.aliases || []), ...(entry.value?.keywords || [])].join(
      ' ',
    ),
  ),
)

const hasEgg = computed(() =>
  /鸡蛋|蛋类|蛋清|蛋黄/.test(
    [entry.value?.title, ...(entry.value?.aliases || []), ...(entry.value?.keywords || [])].join(
      ' ',
    ),
  ),
)

const hasPeanut = computed(() =>
  /花生|坚果|杏仁|腰果|核桃/.test(
    [entry.value?.title, ...(entry.value?.aliases || []), ...(entry.value?.keywords || [])].join(
      ' ',
    ),
  ),
)

const risk = computed<RiskInfo | null>(() => {
  if (!entry.value) return null

  if (hasGluten.value) {
    return {
      tone: 'amber',
      label: '致敏原提示',
      text: '含麸质蛋白：乳糜泻或小麦过敏人群需严格规避，普通人群正常食用。',
      avoid: '小麦',
    }
  }

  if (hasDairy.value) {
    return {
      tone: 'amber',
      label: '乳制品提示',
      text: '含乳制品：乳糖不耐受人群可能出现腹胀，牛奶蛋白过敏人群需严格规避。',
      avoid: '牛奶',
    }
  }

  if (hasEgg.value) {
    return {
      tone: 'amber',
      label: '蛋类提示',
      text: '含蛋类蛋白：鸡蛋过敏人群需核对配料表并规避相关制品。',
      avoid: '鸡蛋',
    }
  }

  if (hasPeanut.value) {
    return {
      tone: 'coral',
      label: '坚果 / 花生提示',
      text: '可能含花生或坚果成分：过敏人群需严格规避，并注意共用生产线提示。',
      avoid: '花生',
    }
  }

  if (entry.value.category === 'additive') {
    return {
      tone: 'coral',
      label: '合规使用提示',
      text: '作为食品添加剂，应按 GB 2760 规定的食品类别与最大使用量使用；超范围、超限量使用不属于合规情形。',
      avoid: entry.value.title,
    }
  }

  if (entry.value.category === 'label_rule') {
    return {
      tone: 'blue',
      label: '规则适用提示',
      text: '本条为标签与核查规则说明，实际判定需结合产品类别、配料表与官方标准原文。',
      avoid: entry.value.title,
    }
  }

  if (entry.value.category === 'safety') {
    return {
      tone: 'blue',
      label: '科普边界',
      text: '本条为食品安全科普，不构成监管结论；遇到具体产品问题请以官方抽检与标准文本为准。',
      avoid: entry.value.title,
    }
  }

  return {
    tone: 'mint',
    label: '食用提示',
    text: '本条为常见配料资料，不能替代个体过敏诊断；如已知过敏，请以包装配料表与致敏物质提示为准。',
    avoid: entry.value.title,
  }
})

const badges = computed(() => {
  if (!entry.value) return []
  const items: string[] = []
  if (entry.value.category_label) items.push(entry.value.category_label)
  if (hasGluten.value) items.push('含麸质/致敏原')
  else if (hasDairy.value) items.push('含乳制品')
  else if (hasEgg.value) items.push('含蛋类')
  else if (hasPeanut.value) items.push('含坚果 / 花生')
  else if (entry.value.category === 'additive') items.push('合规限量')
  else if (entry.value.category === 'label_rule') items.push('标签规则')
  if (entry.value.version) items.push(`版本 v${entry.value.version}`)
  return items
})

const sourceFields = computed(() => {
  if (!entry.value) return []
  return [
    { label: '来源类型', value: entry.value.source_type_label || '平台核验资料' },
    { label: '核验状态', value: entry.value.verification_label || '已核验' },
    { label: '更新时间', value: formatDate(entry.value.updated_at, true) },
    { label: '版本', value: entry.value.version ? `v${entry.value.version}` : '—' },
  ]
})

function splitSentences(value: unknown): string[] {
  return String(value || '')
    .replace(/\s+/g, ' ')
    .split(/(?<=[。！？!?；;])/)
    .map((sentence) => sentence.trim())
    .filter(Boolean)
}

function splitParagraphs(value: unknown): string[] {
  return String(value || '')
    .split(/\n+/)
    .map((paragraph) => paragraph.trim())
    .filter(Boolean)
}

const contentSentences = computed(() => splitSentences(entry.value?.content))

const definitionText = computed(() => {
  if (!entry.value) return ''
  const summaryKey = normalizedText(entry.value.summary)

  for (const sentence of contentSentences.value) {
    const key = normalizedText(sentence)
    if (key && key !== summaryKey && !summaryKey.includes(key)) return sentence
  }

  for (const paragraph of splitParagraphs(entry.value.content)) {
    const key = normalizedText(paragraph)
    if (key && key !== summaryKey && !summaryKey.includes(key)) return paragraph
  }

  if (entry.value.scope) {
    return `本条属于${entry.value.category_label || '知识库'}资料，适用于${entry.value.scope}场景。`
  }
  return `本条为${entry.value.category_label || '知识库'}条目，用于解释「${entry.value.title}」的基础概念与使用边界。`
})

const differenceText = computed(() => {
  if (!entry.value) return ''
  if (hasGluten.value) {
    return '乳糜泻是摄入麸质后触发的自身免疫反应，需要终身严格无麸质；小麦过敏是免疫球蛋白 E 介导的过敏反应，可能在进食后较快出现皮肤、呼吸道或消化道症状。两者机制不同，诊断与规避方式也不同。'
  }
  if (hasDairy.value) {
    return '乳糖不耐受是缺少乳糖酶导致的消化不适，通常不涉及免疫系统；牛奶蛋白过敏是免疫反应，可能累及皮肤、呼吸道或消化道。二者需要区分，处理方式不同。'
  }
  if (hasEgg.value) {
    return '鸡蛋过敏主要针对蛋类蛋白，属于免疫反应；对蛋黄胆固醇的担心不属于过敏。过敏人群应核对配料表与致敏物质提示，而不是只减少食用量。'
  }
  if (hasPeanut.value) {
    return '花生 / 坚果过敏通常需要严格规避，并留意共用生产线带来的交叉接触风险；这与单纯不喜欢坚果口感不是同一件事。'
  }
  return ''
})

const tipsText = computed(() => {
  if (!entry.value) return ''
  const usage = String(entry.value.usage_note || '').trim()
  const scope = String(entry.value.scope || '').trim()

  if (hasGluten.value) {
    return `${usage || '麸质敏感人群应把小麦粉视为关键信息。'} 选购预包装食品时，先看配料表与致敏物质提示，并留意共用生产线可能带来的交叉污染。`
  }
  if (usage && scope) return `${usage} 适用范围：${scope}。`
  if (usage) return usage
  if (scope) return `使用时请结合${scope}核对名称、用量与适用边界，不要脱离具体产品判断。`
  return '建议结合具体产品配料表、用量与自身健康状况判断，必要时咨询专业人士。'
})

const supplementText = computed(() => {
  if (!entry.value || hasGluten.value) return ''
  const summaryKey = normalizedText(entry.value.summary)
  const definitionKey = normalizedText(definitionText.value)
  const used = new Set([summaryKey, definitionKey])
  const rest = contentSentences.value.filter((sentence) => {
    const key = normalizedText(sentence)
    return key && !used.has(key) && !summaryKey.includes(key)
  })
  return rest.slice(0, 3).join(' ')
})

const detailSections = computed<DetailSection[]>(() => {
  if (!entry.value) return []
  const sections: DetailSection[] = [
    { key: 'definition', label: '定义 / 用途', text: definitionText.value, open: true },
  ]
  if (differenceText.value) {
    sections.push({
      key: 'difference',
      label: hasGluten.value ? '麸质敏感与小麦过敏区别' : '过敏与不耐受区别',
      text: differenceText.value,
      open: true,
    })
  }
  sections.push({
    key: 'tips',
    label: '选购 / 食用提示',
    text: tipsText.value,
    open: true,
  })
  if (supplementText.value) {
    sections.push({
      key: 'supplement',
      label: '补充说明',
      text: supplementText.value,
      open: false,
    })
  }
  return sections.filter((section) => section.text.trim())
})

const traceSteps = computed(() => {
  if (!entry.value) return []
  return [
    {
      key: 'source',
      no: '①',
      label: '权威来源',
      title: entry.value.source_name || '平台已核验资料',
      desc: [entry.value.source_type_label, entry.value.verification_label]
        .filter(Boolean)
        .join(' · '),
    },
    {
      key: 'entry',
      no: '②',
      label: '知识条目',
      title: entry.value.title,
      desc: [entry.value.category_label, entry.value.scope, entry.value.version ? `版本 v${entry.value.version}` : '']
        .filter(Boolean)
        .join(' · '),
    },
    {
      key: 'ai',
      no: '③',
      label: 'AI 解读',
      title: '证据约束式解释',
      desc: '只引用本条来源、分类与版本生成解释，并保留可回溯锚点；不替代教材或标准原文。',
    },
    {
      key: 'profile',
      no: '④',
      label: '健康画像约束',
      title: props.profileText || '尚未同步健康画像',
      desc: '回答会优先避开已登记过敏原，并结合慢病与饮食目标调整建议。',
    },
  ]
})

const relatedItems = computed(() =>
  props.related.filter((item) => item && item.id && item.id !== entry.value?.id).slice(0, 6),
)

watch(
  [() => props.entry?.id, () => props.visible],
  async ([, visible]) => {
    if (!visible) return
    await nextTick()
    if (bodyRef.value) bodyRef.value.scrollTop = 0
  },
)

function close() {
  visibleModel.value = false
}

function ask() {
  if (entry.value) emit('ask', entry.value)
}

function addAvoid() {
  if (entry.value) emit('add-avoid', risk.value?.avoid || entry.value.title)
}
</script>

<template>
  <el-drawer
    v-model="visibleModel"
    :with-header="false"
    :size="'min(620px, 94vw)'"
    direction="rtl"
    class="knowledge-detail-drawer"
    modal-class="knowledge-detail-overlay"
    @closed="emit('closed')"
  >
    <div v-if="entry" class="kd-shell">
      <header class="kd-head">
        <div class="kd-head-glow" aria-hidden="true"></div>
        <div class="kd-head-main">
          <div class="kd-head-copy">
            <span class="kd-kicker">ZHI SHAN · KNOWLEDGE DETAIL</span>
            <h2 class="kd-title">{{ entry.title }}</h2>
            <div class="kd-badges">
              <span v-for="badge in badges" :key="badge" class="kd-badge">
                {{ badge }}
              </span>
            </div>
          </div>
          <button type="button" class="kd-close" aria-label="关闭详情" @click="close">
            ×
          </button>
        </div>
        <p class="kd-summary">{{ entry.summary }}</p>
      </header>

      <div ref="bodyRef" class="kd-body">
        <section v-if="risk" class="kd-risk" :class="`kd-risk--${risk.tone}`">
          <div class="kd-risk-icon" aria-hidden="true">!</div>
          <div class="kd-risk-copy">
            <strong>{{ risk.label }}</strong>
            <p>{{ risk.text }}</p>
          </div>
        </section>

        <section class="kd-block">
          <header class="kd-block-head">
            <div>
              <span class="kd-block-kicker">TRACEABILITY</span>
              <h3>知识溯源链</h3>
            </div>
            <span class="kd-block-note">四步可回溯</span>
          </header>
          <ol class="kd-trace">
            <li v-for="step in traceSteps" :key="step.key" class="kd-trace-step">
              <span class="kd-trace-no">{{ step.no }}</span>
              <div class="kd-trace-copy">
                <em>{{ step.label }}</em>
                <strong>{{ step.title }}</strong>
                <p>{{ step.desc }}</p>
              </div>
            </li>
          </ol>
        </section>

        <section class="kd-block">
          <header class="kd-block-head">
            <div>
              <span class="kd-block-kicker">EXPLAINER</span>
              <h3>详细说明</h3>
            </div>
            <span class="kd-block-note">点击标题可折叠</span>
          </header>
          <div class="kd-sections">
            <details
              v-for="section in detailSections"
              :key="section.key"
              class="kd-fold"
              :open="section.open"
            >
              <summary>
                <span>{{ section.label }}</span>
                <i aria-hidden="true">⌄</i>
              </summary>
              <p>{{ section.text }}</p>
            </details>
          </div>
        </section>

        <section class="kd-ai-note">
          <span class="kd-ai-dot" aria-hidden="true"></span>
          <div>
            <strong>AI 解读边界</strong>
            <p>
              问 AI 厨师时，回答会引用本条来源、分类与版本，并优先避开你的过敏原；
              不会用同一段摘要反复扩写，也不替代教材或标准原文。
            </p>
          </div>
        </section>

        <section class="kd-block">
          <header class="kd-block-head">
            <div>
              <span class="kd-block-kicker">PROVENANCE</span>
              <h3>来源信息</h3>
            </div>
            <span class="kd-block-note">{{ entry.verification_label }}</span>
          </header>
          <div class="kd-source-card">
            <div class="kd-source-name">
              <span>来源名称</span>
              <strong>{{ entry.source_name }}</strong>
            </div>
            <div class="kd-source-grid">
              <div v-for="field in sourceFields" :key="field.label">
                <span>{{ field.label }}</span>
                <strong>{{ field.value }}</strong>
              </div>
            </div>
            <a
              v-if="entry.source_url"
              :href="entry.source_url"
              target="_blank"
              rel="noopener"
              class="kd-source-link"
            >
              打开官方查询入口 <span aria-hidden="true">→</span>
            </a>
          </div>
        </section>

        <section v-if="relatedItems.length" class="kd-block">
          <header class="kd-block-head">
            <div>
              <span class="kd-block-kicker">RELATED</span>
              <h3>相关条目</h3>
            </div>
            <span class="kd-block-note">点击直接切换</span>
          </header>
          <div class="kd-related">
            <button
              v-for="item in relatedItems"
              :key="item.id"
              type="button"
              class="kd-related-card"
              @click="emit('open-related', item.id)"
            >
              <span>{{ item.title }}</span>
              <small>{{ item.category_label || '知识条目' }}</small>
              <em aria-hidden="true">→</em>
            </button>
          </div>
        </section>
      </div>

      <footer class="kd-foot">
        <button type="button" class="kd-primary" @click="ask">
          问 AI 厨师 <span aria-hidden="true">→</span>
        </button>
        <div class="kd-secondary">
          <button type="button" @click="addAvoid">加入我的忌口</button>
          <button type="button" @click="emit('detect')">去检测配料</button>
        </div>
        <p>内容用于饮食参考，不构成医学诊断或法规判定；法规问题请以官方标准原文为准。</p>
      </footer>
    </div>

    <div v-else class="kd-loading" aria-live="polite" :aria-busy="loading">
      <div class="kd-loading-head"></div>
      <div class="kd-loading-risk"></div>
      <div class="kd-loading-line is-wide"></div>
      <div class="kd-loading-line"></div>
      <div class="kd-loading-line is-short"></div>
    </div>
  </el-drawer>
</template>

<style scoped>
:global(.knowledge-detail-overlay) {
  background: rgba(7, 24, 18, 0.4) !important;
  backdrop-filter: blur(3px);
}

:global(.knowledge-detail-drawer.el-drawer) {
  overflow: hidden;
  border-left: 1px solid rgba(204, 230, 218, 0.9);
  border-radius: 26px 0 0 26px;
  background: #f4faf7;
  box-shadow:
    -30px 0 80px rgba(5, 35, 24, 0.26),
    -2px 0 0 rgba(255, 255, 255, 0.72) inset;
}

:global(.knowledge-detail-drawer .el-drawer__body) {
  display: flex;
  min-height: 0;
  padding: 0;
  overflow: hidden;
}

.kd-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  background:
    radial-gradient(circle at 100% 0%, rgba(157, 220, 194, 0.2), transparent 35%),
    linear-gradient(180deg, #f8fdfa 0%, #f2f9f5 100%);
}

.kd-head {
  position: relative;
  flex: 0 0 auto;
  padding: 22px 26px 18px;
  overflow: hidden;
  border-bottom: 1px solid rgba(203, 231, 218, 0.82);
  background:
    radial-gradient(circle at 90% -10%, rgba(104, 202, 164, 0.28), transparent 40%),
    linear-gradient(135deg, #e8f8f0 0%, #f5fcf8 52%, #edf7fb 100%);
}

.kd-head-glow {
  position: absolute;
  right: -52px;
  bottom: -76px;
  width: 210px;
  height: 210px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(47, 174, 133, 0.2), transparent 66%);
  pointer-events: none;
}

.kd-head-main {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.kd-head-copy {
  min-width: 0;
}

.kd-kicker {
  color: #4d9078;
  font-size: 9px;
  font-weight: 820;
  letter-spacing: 0.15em;
}

.kd-title {
  margin: 7px 0 10px;
  color: #103c2e;
  font-size: 33px;
  font-weight: 880;
  line-height: 1.12;
  letter-spacing: -0.9px;
  overflow-wrap: anywhere;
}

.kd-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.kd-badge {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 8px;
  border: 1px solid rgba(183, 221, 205, 0.9);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.62);
  color: #39715d;
  font-size: 9px;
  font-weight: 720;
  line-height: 1;
}

.kd-badge:nth-child(2) {
  border-color: rgba(233, 198, 137, 0.85);
  background: rgba(255, 248, 232, 0.78);
  color: #8a6027;
}

.kd-close {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0 0 2px;
  border: 1px solid rgba(195, 224, 211, 0.9);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.68);
  color: #557a6a;
  font-size: 22px;
  font-weight: 400;
  line-height: 1;
  cursor: pointer;
  transition:
    background-color 0.18s ease,
    color 0.18s ease,
    transform 0.18s ease;
}

.kd-close:hover {
  background: #ffffff;
  color: #184d3a;
  transform: rotate(4deg);
}

.kd-summary {
  position: relative;
  z-index: 1;
  max-width: 96%;
  margin: 14px 0 0;
  padding-top: 12px;
  border-top: 1px dashed rgba(157, 200, 182, 0.65);
  color: #547568;
  font-size: 13px;
  line-height: 1.85;
}

.kd-body {
  flex: 1;
  min-height: 0;
  padding: 18px 24px 24px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #c9e4d8 transparent;
}

.kd-body::-webkit-scrollbar {
  width: 5px;
}

.kd-body::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: #c9e4d8;
}

.kd-risk {
  display: flex;
  gap: 11px;
  padding: 13px 14px;
  border: 1px solid #eed7ad;
  border-radius: 14px;
  background: linear-gradient(135deg, #fff9ec, #fdf3df);
  box-shadow: 0 12px 26px -24px rgba(126, 86, 24, 0.55);
}

.kd-risk--coral {
  border-color: #f0cfc2;
  background: linear-gradient(135deg, #fff7f3, #fdede6);
}

.kd-risk--blue {
  border-color: #cbdde9;
  background: linear-gradient(135deg, #f6fbff, #edf5fb);
}

.kd-risk--mint {
  border-color: #cfe6da;
  background: linear-gradient(135deg, #f6fcf9, #ecf8f2);
}

.kd-risk-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #e9b65a;
  color: #ffffff;
  font-size: 13px;
  font-weight: 850;
}

.kd-risk--coral .kd-risk-icon {
  background: #d8876b;
}

.kd-risk--blue .kd-risk-icon {
  background: #6d9cbb;
}

.kd-risk--mint .kd-risk-icon {
  background: #6aa98d;
}

.kd-risk-copy {
  min-width: 0;
}

.kd-risk-copy strong {
  display: block;
  margin-bottom: 3px;
  color: #76511e;
  font-size: 11.5px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.kd-risk--coral .kd-risk-copy strong {
  color: #824a35;
}

.kd-risk--blue .kd-risk-copy strong {
  color: #3c627d;
}

.kd-risk--mint .kd-risk-copy strong {
  color: #336b54;
}

.kd-risk-copy p {
  margin: 0;
  color: #735f3f;
  font-size: 12.5px;
  line-height: 1.9;
}

.kd-risk--coral .kd-risk-copy p {
  color: #7e594b;
}

.kd-risk--blue .kd-risk-copy p {
  color: #4c6578;
}

.kd-risk--mint .kd-risk-copy p {
  color: #4f6f61;
}

.kd-block {
  margin-top: 22px;
}

.kd-block-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 11px;
}

.kd-block-kicker {
  display: block;
  margin-bottom: 2px;
  color: #78a390;
  font-size: 8px;
  font-weight: 820;
  letter-spacing: 0.13em;
}

.kd-block-head h3 {
  margin: 0;
  color: #1c4f3c;
  font-size: 14px;
  font-weight: 820;
  letter-spacing: -0.2px;
}

.kd-block-note {
  flex: 0 0 auto;
  color: #8ba99b;
  font-size: 8.5px;
  font-weight: 600;
}

.kd-trace {
  position: relative;
  display: grid;
  gap: 0;
  margin: 0;
  padding: 4px 0 0;
  list-style: none;
}

.kd-trace-step {
  position: relative;
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: 11px;
  padding-bottom: 15px;
}

.kd-trace-step:last-child {
  padding-bottom: 0;
}

.kd-trace-step:not(:last-child)::before {
  position: absolute;
  top: 26px;
  bottom: 0;
  left: 13px;
  width: 1px;
  background: linear-gradient(180deg, #c6e4d7, rgba(198, 228, 215, 0.2));
  content: "";
}

.kd-trace-no {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 27px;
  height: 27px;
  border: 1px solid #cfe8dc;
  border-radius: 50%;
  background: #f8fdfa;
  color: #3f8b6f;
  font-size: 11px;
  font-weight: 850;
  box-shadow: 0 4px 10px -8px rgba(12, 87, 62, 0.7);
}

.kd-trace-copy {
  min-width: 0;
  padding: 2px 0 0;
}

.kd-trace-copy em {
  display: block;
  margin-bottom: 2px;
  color: #79a08e;
  font-size: 9.5px;
  font-style: normal;
  font-weight: 750;
  letter-spacing: 0.05em;
}

.kd-trace-copy strong {
  display: block;
  color: #245742;
  font-size: 13px;
  font-weight: 760;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.kd-trace-copy p {
  margin: 3px 0 0;
  color: #6d897b;
  font-size: 11.5px;
  line-height: 1.8;
  overflow-wrap: anywhere;
}

.kd-sections {
  display: grid;
  gap: 8px;
}

.kd-fold {
  overflow: hidden;
  border: 1px solid #dfefe7;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.7);
}

.kd-fold summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 13px;
  color: #2c604b;
  font-size: 12.5px;
  font-weight: 760;
  cursor: pointer;
  list-style: none;
}

.kd-fold summary::-webkit-details-marker {
  display: none;
}

.kd-fold summary i {
  color: #8aab9c;
  font-size: 12px;
  font-style: normal;
  transition: transform 0.18s ease;
}

.kd-fold[open] summary i {
  transform: rotate(180deg);
}

.kd-fold p {
  margin: 0;
  padding: 0 13px 13px;
  color: #5d7a6c;
  font-size: 13px;
  line-height: 2;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.kd-ai-note {
  display: flex;
  gap: 10px;
  margin-top: 12px;
  padding: 12px 13px;
  border: 1px dashed #cfe5da;
  border-radius: 12px;
  background: rgba(239, 249, 244, 0.72);
}

.kd-ai-dot {
  flex: 0 0 auto;
  width: 7px;
  height: 7px;
  margin-top: 5px;
  border-radius: 50%;
  background: #38a480;
  box-shadow: 0 0 0 4px rgba(56, 164, 128, 0.1);
}

.kd-ai-note strong {
  display: block;
  color: #2b6751;
  font-size: 11.5px;
  font-weight: 800;
}

.kd-ai-note p {
  margin: 3px 0 0;
  color: #658476;
  font-size: 11.5px;
  line-height: 1.8;
}

.kd-source-card {
  padding: 13px 14px;
  border: 1px solid #dcece4;
  border-radius: 14px;
  background: linear-gradient(145deg, #fbfefc, #f1faf5);
}

.kd-source-name {
  display: grid;
  gap: 3px;
  padding-bottom: 10px;
  border-bottom: 1px dashed #dfeee7;
}

.kd-source-name span,
.kd-source-grid span {
  color: #8aa497;
  font-size: 9.5px;
  font-weight: 650;
}

.kd-source-name strong {
  color: #2a5845;
  font-size: 13px;
  font-weight: 760;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.kd-source-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 12px;
  padding-top: 10px;
}

.kd-source-grid div {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.kd-source-grid strong {
  color: #487161;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.kd-source-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 11px;
  color: #2c7a5e;
  font-size: 9.5px;
  font-weight: 750;
  text-decoration: none;
}

.kd-source-link:hover {
  text-decoration: underline;
}

.kd-related {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 7px;
}

.kd-related-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 8px;
  align-items: center;
  min-height: 54px;
  padding: 10px 11px;
  border: 1px solid #dcece4;
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.72);
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.18s ease,
    background-color 0.18s ease,
    transform 0.18s ease;
}

.kd-related-card:hover {
  border-color: #b9dccb;
  background: #ffffff;
  transform: translateY(-1px);
}

.kd-related-card span {
  min-width: 0;
  color: #2a5c47;
  font-size: 12.5px;
  font-weight: 760;
  line-height: 1.5;
  overflow-wrap: anywhere;
  white-space: normal;
}

.kd-related-card small {
  grid-column: 1;
  color: #8aa497;
  font-size: 9.5px;
  line-height: 1.55;
  overflow-wrap: anywhere;
  white-space: normal;
}

.kd-related-card em {
  grid-column: 2;
  grid-row: 1 / span 2;
  color: #7eaa96;
  font-size: 12px;
  font-style: normal;
}

.kd-foot {
  flex: 0 0 auto;
  padding: 12px 24px 11px;
  border-top: 1px solid rgba(205, 231, 219, 0.9);
  background: rgba(249, 253, 251, 0.93);
  box-shadow: 0 -12px 28px -28px rgba(8, 54, 38, 0.5);
  backdrop-filter: blur(12px);
}

.kd-primary {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 100%;
  height: 38px;
  border: 0;
  border-radius: 10px;
  background: linear-gradient(135deg, #1d7358, #145d48);
  color: #ffffff;
  font-size: 12.5px;
  font-weight: 790;
  letter-spacing: 0.02em;
  cursor: pointer;
  box-shadow: 0 12px 24px -18px rgba(9, 82, 58, 0.85);
  transition:
    background 0.18s ease,
    transform 0.18s ease;
}

.kd-primary:hover {
  background: linear-gradient(135deg, #1a684f, #104e3c);
  transform: translateY(-1px);
}

.kd-primary span {
  font-size: 13px;
}

.kd-secondary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
  margin-top: 7px;
}

.kd-secondary button {
  height: 33px;
  border: 1px solid #d1e7dc;
  border-radius: 9px;
  background: #f7fcf9;
  color: #3f6d5a;
  font-size: 11px;
  font-weight: 720;
  cursor: pointer;
  transition:
    background-color 0.18s ease,
    border-color 0.18s ease;
}

.kd-secondary button:hover {
  border-color: #b3d8c6;
  background: #edf8f2;
}

.kd-foot > p {
  margin: 7px 0 0;
  color: #9aafa4;
  font-size: 8px;
  line-height: 1.5;
  text-align: center;
}

.kd-loading {
  flex: 1;
  padding: 24px;
}

.kd-loading-head,
.kd-loading-risk,
.kd-loading-line {
  border-radius: 12px;
  background: linear-gradient(100deg, #eaf5ef 20%, #f7fcf9 40%, #eaf5ef 60%);
  background-size: 220% 100%;
  animation: kd-shimmer 1.4s ease-in-out infinite;
}

.kd-loading-head {
  height: 150px;
  margin-bottom: 18px;
}

.kd-loading-risk {
  height: 64px;
  margin-bottom: 18px;
}

.kd-loading-line {
  height: 14px;
  margin-bottom: 10px;
}

.kd-loading-line.is-wide {
  width: 92%;
}

.kd-loading-line.is-short {
  width: 64%;
}

@keyframes kd-shimmer {
  0% {
    background-position: 130% 0;
  }
  100% {
    background-position: -30% 0;
  }
}

@media (max-width: 640px) {
  :global(.knowledge-detail-drawer.el-drawer) {
    width: 100% !important;
    max-width: 100%;
    border-radius: 0;
  }

  .kd-head {
    padding: 18px 17px 15px;
  }

  .kd-title {
    font-size: 25px;
  }

  .kd-body {
    padding: 15px 16px 19px;
  }

  .kd-source-grid,
  .kd-related {
    grid-template-columns: minmax(0, 1fr);
  }

  .kd-foot {
    padding: 10px 16px 9px;
  }

  .kd-primary {
    height: 36px;
  }
}
</style>
