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
    label: '国标 / 食物成分表',
    title: props.source || 'GB 2760 / 食物成分表',
    desc: props.sourceType || '权威来源与标准依据',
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
    desc: props.aiText || '基于来源与条目的结构化解释，不替代官方原文',
  },
  {
    key: 'profile',
    label: '画像约束',
    title: '个性化饮食约束',
    desc: props.profileText || '尚未建立健康画像，按通用膳食建议展示',
  },
])
</script>

<template>
  <div class="trace-chain" aria-label="知识溯源链">
    <div class="trace-chain-head">
      <span>TRACEABILITY CHAIN</span>
      <strong>知识溯源链</strong>
    </div>
    <div class="trace-chain-flow">
      <template v-for="(step, index) in steps" :key="step.key">
        <div class="trace-step" :class="`trace-step--${step.key}`">
          <span class="trace-step-no">{{ index + 1 }}</span>
          <div class="trace-step-copy">
            <em>{{ step.label }}</em>
            <strong>{{ step.title }}</strong>
            <p>{{ step.desc }}</p>
          </div>
        </div>
        <span v-if="index < steps.length - 1" class="trace-arrow" aria-hidden="true">→</span>
      </template>
    </div>
  </div>
</template>

<style scoped>
.trace-chain {
  padding: 13px;
  border-radius: 16px;
  border: 1px solid rgba(15, 169, 122, 0.13);
  background: linear-gradient(145deg, #fbfffd, #f0fdf7);
}

.trace-chain-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 9px;
}

.trace-chain-head span {
  color: #8aa69a;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.trace-chain-head strong {
  color: #2a5947;
  font-size: 12.5px;
}

.trace-chain-flow {
  display: flex;
  align-items: stretch;
  gap: 6px;
}

.trace-step {
  min-width: 0;
  flex: 1;
  display: flex;
  gap: 6px;
  padding: 8px;
  border-radius: 10px;
  border: 1px solid rgba(15, 169, 122, 0.10);
  background: rgba(255, 255, 255, 0.74);
}

.trace-step-no {
  flex: 0 0 18px;
  width: 18px;
  height: 18px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #e5f7ee;
  color: #4e997c;
  font-size: 9px;
  font-weight: 800;
}

.trace-step-copy {
  min-width: 0;
  display: grid;
  gap: 2px;
}

.trace-step-copy em {
  color: #7c9b8d;
  font-size: 8.5px;
  font-style: normal;
  white-space: nowrap;
}

.trace-step-copy strong {
  overflow: hidden;
  color: #315e4b;
  font-size: 10px;
  font-weight: 750;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.trace-step-copy p {
  color: #90a79b;
  font-size: 8.5px;
  line-height: 1.35;
}

.trace-arrow {
  align-self: center;
  color: #9ec8b6;
  font-size: 12px;
}

@media (max-width: 650px) {
  .trace-chain-flow {
    display: grid;
  }

  .trace-arrow {
    transform: rotate(90deg);
    justify-self: center;
  }
}
</style>
