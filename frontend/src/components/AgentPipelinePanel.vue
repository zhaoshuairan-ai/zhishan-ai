<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    mode?: 'package' | 'dish'
    activeStage?: number
    running?: boolean
    elapsed?: number
    citations?: string[]
    interception?: string
    profileText?: string
  }>(),
  {
    mode: 'package',
    activeStage: 0,
    running: false,
    elapsed: 0,
    citations: () => [],
    interception: '',
    profileText: '',
  },
)

type StageStatus = 'idle' | 'running' | 'done' | 'blocked'

const stages = computed(() => {
  const isDish = props.mode === 'dish'
  const citation = props.citations || []
  return [
    {
      key: 'vision',
      name: '视觉 Agent',
      subtitle: isDish ? '菜品识别与份量估算' : '包装文字与配料抽取',
      icon: '◉',
      citation: citation[0] || (isDish ? '菜品视觉识别' : '包装视觉识别'),
      reason: '',
    },
    {
      key: 'health',
      name: '健康约束 Agent',
      subtitle: '读取慢病、目标与过敏原',
      icon: '♡',
      citation: props.profileText || '健康画像待同步',
      reason: '',
    },
    {
      key: 'rag',
      name: 'RAG 国标 Agent',
      subtitle: isDish ? '菜品库营养检索' : 'GB 2760 / GB 7718 证据检索',
      icon: '▤',
      citation: citation[1] || (isDish ? '菜品营养库' : 'GB 标准知识库'),
      reason: '',
    },
    {
      key: 'risk',
      name: isDish ? '风险拦截 / 营养配餐 Agent' : '风险拦截 / 配餐 Agent',
      subtitle: isDish ? '拦截冲突并生成搭配建议' : '命中红线则拦截，否则给出食用建议',
      icon: '✓',
      citation: citation[2] || '规则集 + 人工复核',
      reason: props.interception || '暂无拦截项',
    },
  ]
})

function statusFor(index: number): StageStatus {
  if (props.activeStage >= 4) return 'done'
  if (index < props.activeStage) return 'done'
  if (index === props.activeStage) return props.running ? 'running' : 'idle'
  return 'idle'
}

function statusLabel(index: number) {
  const status = statusFor(index)
  if (status === 'done') return '完成'
  if (status === 'running') return '运行中'
  if (status === 'blocked') return '拦截'
  return props.activeStage === 0 ? '上传后开始执行' : '待命'
}

function stageTime(index: number) {
  const total = Math.max(0, Number(props.elapsed || 0))
  if (statusFor(index) === 'done') return `${Math.max(0.4, total / 4).toFixed(1)}s`
  if (statusFor(index) === 'running') return `${total.toFixed(1)}s`
  return '—'
}

const totalLabel = computed(() => `${Math.max(0, Number(props.elapsed || 0)).toFixed(1)}s`)
</script>

<template>
  <div class="agent-panel" aria-live="polite">
    <div class="agent-panel-head">
      <div>
        <span class="agent-panel-kicker">MULTI-AGENT PIPELINE</span>
        <h3>AI 协作流水线</h3>
      </div>
      <span class="agent-total-time">耗时 {{ totalLabel }}</span>
    </div>

    <ol class="agent-stage-list">
      <li
        v-for="(stage, index) in stages"
        :key="stage.key"
        class="agent-stage"
        :class="`is-${statusFor(index)}`"
      >
        <span class="agent-index">{{ index + 1 }}</span>
        <div class="agent-stage-body">
          <div class="agent-stage-title">
            <span class="agent-icon">{{ stage.icon }}</span>
            <strong>{{ stage.name }}</strong>
            <em>{{ statusLabel(index) }}</em>
            <small>{{ stageTime(index) }}</small>
          </div>
          <p>{{ stage.subtitle }}</p>
          <div class="agent-evidence">
            <span class="agent-evidence-label">{{ stage.key === 'risk' ? '拦截原因' : '引用' }}</span>
            <span :class="{ 'is-danger': stage.key === 'risk' && interception }">
              {{ stage.key === 'risk' ? stage.reason : stage.citation }}
            </span>
          </div>
        </div>
      </li>
    </ol>

    <p class="agent-panel-note">该流水线为可视化过程展示；最终结论以核查结果和人工复核为准。</p>
  </div>
</template>

<style scoped>
.agent-panel {
  position: relative;
  overflow: hidden;
  padding: 22px;
  border-radius: 20px;
  background:
    radial-gradient(circle at 100% 0%, rgba(111, 230, 192, 0.22), transparent 34%),
    linear-gradient(160deg, #fbfffd, #edfcf5);
  border: 1px solid rgba(15, 169, 122, 0.15);
  box-shadow: 0 12px 32px rgba(10, 108, 78, 0.08);
}

.agent-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 16px;
}

.agent-panel-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #8aa398;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.agent-panel-kicker::before {
  content: '';
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #35b98b;
}

.agent-panel-head h3 {
  margin: 5px 0 0;
  color: #183f30;
  font-size: 18px;
  font-weight: 800;
}

.agent-total-time {
  flex: 0 0 auto;
  padding: 5px 9px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.78);
  color: #457764;
  font-size: 10.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.agent-stage-list {
  display: grid;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.agent-stage {
  display: flex;
  gap: 10px;
  padding: 10px 11px;
  border: 1px solid rgba(15, 169, 122, 0.10);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.58);
  transition: border-color 0.2s ease, background 0.2s ease, transform 0.2s ease;
}

.agent-stage.is-running {
  border-color: rgba(15, 169, 122, 0.36);
  background: rgba(255, 255, 255, 0.9);
  transform: translateX(2px);
}

.agent-stage.is-running .agent-index {
  color: #fff;
  background: #12a67a;
  box-shadow: 0 0 0 4px rgba(18, 166, 122, 0.13);
}

.agent-stage.is-done .agent-index {
  color: #fff;
  background: #74c6a8;
}

.agent-index {
  flex: 0 0 23px;
  width: 23px;
  height: 23px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #e9f5ef;
  color: #91aa9e;
  font-size: 10px;
  font-weight: 800;
}

.agent-stage-body {
  min-width: 0;
  flex: 1;
}

.agent-stage-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px;
}

.agent-icon {
  color: #0e9b70;
  font-size: 12px;
}

.agent-stage-title strong {
  color: #2a5142;
  font-size: 12px;
}

.agent-stage-title em {
  margin-left: auto;
  font-style: normal;
  font-size: 10px;
  color: #7b998c;
}

.agent-stage.is-running .agent-stage-title em {
  color: #0e9b70;
  font-weight: 700;
}

.agent-stage-title small {
  color: #a0b5aa;
  font-size: 9.5px;
  font-variant-numeric: tabular-nums;
}

.agent-stage-body p {
  margin: 3px 0 6px;
  color: #819a8e;
  font-size: 10.5px;
  line-height: 1.45;
}

.agent-evidence {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  color: #5d8071;
  font-size: 10px;
  line-height: 1.45;
}

.agent-evidence-label {
  flex: 0 0 auto;
  padding: 1px 5px;
  border-radius: 5px;
  background: #e8f8f0;
  color: #5d9b81;
  font-size: 9px;
}

.agent-evidence .is-danger {
  color: #bd5a50;
}

.agent-panel-note {
  margin: 13px 0 0;
  color: #95aa9f;
  font-size: 10px;
  line-height: 1.55;
}

@media (max-width: 560px) {
  .agent-panel {
    padding: 17px;
  }
}

/* C 端暖杏主题：AI 流水线用靛蓝标识 + 奶油白卡片 */
.agent-panel {
  border-color: rgba(99, 102, 241, 0.2);
  background:
    radial-gradient(circle at 100% 0%, rgba(129, 140, 248, 0.18), transparent 34%),
    linear-gradient(160deg, #fffdf9, #f4f3ff);
  box-shadow: 0 12px 32px rgba(79, 70, 229, 0.08);
}

.agent-panel-kicker {
  color: #8a8175;
}

.agent-panel-kicker::before {
  background: #6366f1;
}

.agent-panel-head h3 {
  color: #2b1d16;
}

.agent-total-time {
  color: #4338ca;
  background: rgba(255, 255, 255, 0.86);
}

.agent-stage {
  border-color: rgba(99, 102, 241, 0.12);
  background: rgba(255, 255, 255, 0.64);
}

.agent-stage.is-running {
  border-color: rgba(99, 102, 241, 0.36);
  background: rgba(255, 255, 255, 0.92);
}

.agent-stage.is-running .agent-index {
  color: #ffffff;
  background: #6366f1;
  box-shadow: 0 0 0 4px rgba(99, 102, 241, 0.13);
}

.agent-stage.is-done .agent-index {
  color: #ffffff;
  background: #22c55e;
}

.agent-index {
  color: #a89a92;
  background: #f7f0ea;
}

.agent-icon {
  color: #6366f1;
}

.agent-stage-title strong {
  color: #5c4337;
}

.agent-stage-title em {
  color: #9a8175;
}

.agent-stage.is-running .agent-stage-title em {
  color: #4f46e5;
}

.agent-stage-title small {
  color: #b09a8d;
}

.agent-stage-body p {
  color: #8a7062;
}

.agent-evidence {
  color: #7a5a49;
}

.agent-evidence-label {
  color: #4338ca;
  background: #eef0ff;
}

.agent-panel-note {
  color: #a89a92;
}
</style>
