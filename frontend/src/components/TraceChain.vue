<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    source?: string
    sourceType?: string
    title?: string
    categoryLabel?: string
    version?: string
    aiText?: string
    profileText?: string
  }>(),
  {
    source: '',
    sourceType: '',
    title: '',
    categoryLabel: '',
    version: '',
    aiText: '',
    profileText: '',
  },
)

const steps = computed(() => [
  {
    key: 'source',
    label: '权威来源',
    title: props.source || '国家食品安全标准 / 食物成分表',
    desc: props.sourceType || '平台核验资料',
  },
  {
    key: 'entry',
    label: '知识条目',
    title: props.title || '当前知识条目',
    desc: `${props.categoryLabel || '知识库'}${props.version ? ` · 版本 ${props.version}` : ''}`,
  },
  {
    key: 'ai',
    label: 'AI 解读',
    title: '证据约束式解释',
    desc: props.aiText || '基于来源与条目的结构化解释，不替代官方原文。',
  },
  {
    key: 'profile',
    label: '健康画像约束',
    title: '个性化饮食约束',
    desc: props.profileText || '尚未建立健康画像，按通用膳食建议展示。',
  },
])
</script>

<template>
  <section class="trace-chain" aria-label="知识溯源链">
    <header class="trace-chain-head">
      <div>
        <span>TRACEABILITY CHAIN</span>
        <strong>知识溯源链</strong>
      </div>
      <em>四步可回溯</em>
    </header>
    <ol class="trace-chain-flow">
      <li v-for="(step, index) in steps" :key="step.key" class="trace-step">
        <span class="trace-step-no">{{ index + 1 }}</span>
        <div class="trace-step-copy">
          <em>{{ step.label }}</em>
          <strong>{{ step.title }}</strong>
          <p>{{ step.desc }}</p>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.trace-chain {
  padding: 15px 16px 14px;
  border: 1px solid rgba(15, 169, 122, 0.14);
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0%, rgba(151, 217, 191, 0.16), transparent 38%),
    linear-gradient(145deg, #fbfffd, #f2fbf6);
}

.trace-chain-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.trace-chain-head > div {
  display: grid;
  gap: 2px;
}

.trace-chain-head span {
  color: #7c9e8d;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.trace-chain-head strong {
  color: #245741;
  font-size: 14px;
  font-weight: 800;
}

.trace-chain-head em {
  flex: 0 0 auto;
  padding: 3px 7px;
  border: 1px solid #d7ebe1;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  color: #56816e;
  font-size: 8.5px;
  font-style: normal;
  font-weight: 700;
  white-space: nowrap;
}

.trace-chain-flow {
  display: grid;
  gap: 0;
  margin: 0;
  padding: 2px 0 0;
  list-style: none;
}

.trace-step {
  position: relative;
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  gap: 11px;
  padding-bottom: 15px;
}

.trace-step:last-child {
  padding-bottom: 0;
}

.trace-step:not(:last-child)::before {
  position: absolute;
  top: 27px;
  bottom: 0;
  left: 13px;
  width: 1px;
  background: linear-gradient(180deg, #c6e4d7, rgba(198, 228, 215, 0.2));
  content: "";
}

.trace-step-no {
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
  font-size: 10px;
  font-weight: 850;
  line-height: 1;
}

.trace-step-copy {
  min-width: 0;
  padding-top: 2px;
}

.trace-step-copy em {
  display: block;
  margin-bottom: 2px;
  color: #79a08e;
  font-size: 9px;
  font-style: normal;
  font-weight: 750;
  letter-spacing: 0.05em;
}

.trace-step-copy strong {
  display: block;
  color: #245742;
  font-size: 12.5px;
  font-weight: 760;
  line-height: 1.55;
  overflow-wrap: anywhere;
  white-space: normal;
}

.trace-step-copy p {
  margin: 3px 0 0;
  color: #6d897b;
  font-size: 11px;
  line-height: 1.75;
  overflow-wrap: anywhere;
  white-space: normal;
}
</style>
