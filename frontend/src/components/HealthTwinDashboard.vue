<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  HEALTH_REGION_KEYS,
  HEALTH_REGIONS,
  buildHealthTwinModel,
  getActiveRegions,
  type HealthRegionKey,
  type HealthTwinInput,
} from '@/utils/healthTwin'

interface WeatherInput {
  city?: string
  temperature?: number | string | null
  description?: string
  condition?: string
  severe?: boolean
  emoji?: string
}

interface InventoryInput {
  total?: number
  expiring?: number
  expired?: number
  urgent?: string[]
}

const props = withDefaults(
  defineProps<{
    conditions?: string[]
    goals?: string[]
    allergies?: string[]
    notes?: string
    weather?: WeatherInput | null
    inventory?: InventoryInput | null
    todayCalories?: number
    calorieTarget?: number
    scanTick?: number
    aiTip?: string
    aiTipLoading?: boolean
  }>(),
  {
    conditions: () => [],
    goals: () => [],
    allergies: () => [],
    notes: '',
    weather: null,
    inventory: null,
    todayCalories: 0,
    calorieTarget: 1700,
    scanTick: 0,
    aiTip: '',
    aiTipLoading: false,
  },
)

const emit = defineEmits<{
  select: [payload: { key: HealthRegionKey; label: string; advice: string }]
  'ask-chef': [prompt: string]
  'go-plan': []
}>()

const instanceId = Math.random().toString(36).slice(2, 8)
const selectedKey = ref<HealthRegionKey>('cardiovascular')
const hoverKey = ref<HealthRegionKey | null>(null)
const expanded = ref(false)
const hudVisible = ref(true)
const scanning = ref(false)
const paused = ref(false)
const clockText = ref('')
let clockTimer: number | undefined
let scanTimer: number | undefined
let previousBodyOverflow = ''
let previousHtmlOverflow = ''

const input = computed<HealthTwinInput>(() => ({
  conditions: props.conditions,
  goals: props.goals,
  allergies: props.allergies,
  notes: props.notes,
  weather: props.weather,
  inventory: props.inventory,
  todayCalories: props.todayCalories,
}))

const model = computed(() => buildHealthTwinModel(input.value))
function regionInfo(key: HealthRegionKey) {
  const base = HEALTH_REGIONS[key]
  if (key === 'metabolic') {
    const conditions = props.conditions || []
    const goals = props.goals || []
    const sugarFocused = conditions.includes('diabetes') || goals.includes('low_sugar')
    const fatLoss = goals.includes('weight_loss')
    return {
      ...base,
      // 显示文字只跟随已选约束，未选控糖时不再出现“控糖”字样。
      riskLabel: sugarFocused ? '控糖 · 高纤维' : fatLoss ? '减脂 · 高纤维' : '均衡 · 高纤维',
      advice: sugarFocused
        ? base.advice
        : fatLoss
          ? '减脂期：控制总热量与烹调油，优先高纤维蔬菜和优质蛋白，主食一拳。'
          : '代谢健康：保持全谷物、豆类和绿叶蔬菜，规律进餐，少含糖饮料。',
    }
  }
  if (key !== 'immune') return base
  return {
    ...base,
    riskLabel: model.value.allergyNames.length ? model.value.allergyNames.join(' / ') : '未设置过敏原',
  }
}
const selectedInfo = computed(() => regionInfo(selectedKey.value))
const hoverInfo = computed(() => (hoverKey.value ? regionInfo(hoverKey.value) : null))
const selectedRisk = computed(() =>
  model.value.risks.find((risk) => risk.region === selectedKey.value),
)
const selectedStatus = computed(() => {
  if (!model.value.active[selectedKey.value]) {
    return goalFocus.value.has(selectedKey.value)
      ? '当前饮食目标已关注该区域 · 继续保持均衡'
      : '当前未勾选相关约束 · 保持均衡饮食即可'
  }
  const risk = selectedRisk.value
  return risk ? `${risk.label} · ${risk.level}` : '已纳入膳食管理'
})
const active = computed(() => getActiveRegions(input.value))
const goalFocus = computed<Set<HealthRegionKey>>(() => {
  const focus = new Set<HealthRegionKey>()
  const goals = (props.goals || []).map((goal) => String(goal || '').trim().toLowerCase())
  const hasGoal = (code: string, label: string) =>
    goals.some((goal) => goal === code || goal === label.toLowerCase())
  if (hasGoal('low_sodium', '控盐')) focus.add('cardiovascular')
  if (hasGoal('low_sugar', '控糖') || hasGoal('weight_loss', '减脂') || hasGoal('high_protein', '高蛋白')) {
    focus.add('metabolic')
  }
  if (hasGoal('balanced', '均衡饮食')) focus.add('stomach')
  return focus
})
const regionList = computed(() =>
  HEALTH_REGION_KEYS.map((key) => ({
    ...regionInfo(key),
    active: active.value[key],
    goal: goalFocus.value.has(key),
  })),
)
const weatherSummary = computed(() => {
  const weather = props.weather || {}
  const cityRaw = String(weather.city || '本地').trim()
  // 全站统一写“唐山”，不再补“市”字，避免出现“唐山市 -7℃”。
  const city = cityRaw.replace(/市$/, '') || '本地'
  const rawTemp = weather.temperature
  const hasTemp = rawTemp !== undefined && rawTemp !== null && rawTemp !== ''
  const tempText = hasTemp ? `${rawTemp}℃ ` : ''
  const description = String(weather.description || '天气平稳').trim()
  return `${city} ${tempText}${description}`.replace(/\s+/g, ' ').trim()
})

const HEALTH_TIP_PREFIX = '严格围绕您的健康画像约束（少盐、少油、少加工肉）：'

const aiTipText = computed(() => {
  let text = String(props.aiTip || '').replace(/\s+/g, ' ').trim()
  if (!text) return ''
  if (text.startsWith(HEALTH_TIP_PREFIX)) return text
  // 兼容旧版后端/模型输出，统一成画像约束优先的句式，避免首句变成泛泛的“已同步”。
  for (const legacy of ['AI 助理已同步您的健康画像：', 'AI 助理已同步您的健康画像:', '未来食谱规划将']) {
    if (text.startsWith(legacy)) {
      text = text.slice(legacy.length).replace(/^[，,：:\s]+/, '')
      break
    }
  }
  return `${HEALTH_TIP_PREFIX}${text}`
})
const compactInsights = computed(() => model.value.insights.slice(0, 3))

const scoreColor = computed(() => {
  if (model.value.scoreTone === 'good') return '#ffb27a'
  if (model.value.scoreTone === 'info') return '#ff9a6a'
  if (model.value.scoreTone === 'warning') return '#ffc857'
  return '#ff6b72'
})

const scoreRingStyle = computed(() => ({
  background: `conic-gradient(${scoreColor.value} 0 ${model.value.score}%, rgba(125, 211, 252, 0.1) ${model.value.score}% 100%)`,
}))

const hasNoConstraints = computed(
  () =>
    !model.value.conditionLabels.length &&
    !model.value.goalLabels.length &&
    !model.value.allergyNames.length,
)

const todayCalories = computed(() => Math.max(0, Math.round(Number(props.todayCalories || 0))))
const calorieTarget = computed(() => Math.max(1, Math.round(Number(props.calorieTarget || 1700))))
const remainingCalories = computed(() => Math.max(0, calorieTarget.value - todayCalories.value))

/**
 * 风险卡片标题不能只写“3 项”，要直接说明命中的是哪几类约束。
 * 演示画像固定得到：高血压 / 痛风高尿酸 / 花生。
 */
const riskCategoryText = computed(() => {
  const parts: string[] = []
  const push = (value: string) => {
    const text = String(value || '').trim()
    if (text && !parts.includes(text)) parts.push(text)
  }
  for (const label of model.value.conditionLabels) {
    if (/高血压/.test(label)) push('高血压')
    else if (/痛风|高尿酸/.test(label)) push('痛风高尿酸')
    else push(label)
  }
  for (const name of model.value.allergyNames) push(name)
  return parts.length ? parts.join('/') : '未命中'
})

const scoreBadge = computed(() => {
  if (hasNoConstraints.value) return '均衡状态'
  if (model.value.score >= 85) return '优秀'
  if (model.value.score >= 75) return '良好'
  if (model.value.score >= 60) return '中等'
  return '关注'
})

const ringSegments = computed(() => [
  { key: 'carbs', label: '碳水', value: model.value.ratios.carbs, color: '#ffc857' },
  { key: 'protein', label: '蛋白质', value: model.value.ratios.protein, color: '#38bdf8' },
  { key: 'fat', label: '脂肪', value: model.value.ratios.fat, color: '#ff7c7c' },
  { key: 'veggie', label: '蔬果', value: model.value.ratios.veggie, color: '#2de2b5' },
  { key: 'fiber', label: '膳食纤维', value: model.value.ratios.fiber, color: '#b794ff' },
])

const ringStyle = computed(() => {
  let cursor = 0
  const stops = ringSegments.value.map((segment) => {
    const start = cursor
    cursor += segment.value
    return `${segment.color} ${start}% ${cursor}%`
  })
  return { background: `conic-gradient(${stops.join(', ')})` }
})

const trendChart = computed(() => {
  const points = model.value.trend.points
  const calories = points.map((point) => point.calories)
  const minCalories = Math.min(...calories)
  const maxCalories = Math.max(...calories)
  const bars = points.map((point, index) => ({
    ...point,
    x: 18 + index * 38,
    y: 78 - point.score * 0.68,
    height: point.score * 0.68,
  }))
  const line = points
    .map((point, index) => {
      const ratio = maxCalories === minCalories ? 0.5 : (point.calories - minCalories) / (maxCalories - minCalories)
      return `${24 + index * 38},${78 - ratio * 46 - 8}`
    })
    .join(' ')
  return { bars, line }
})

const radarCenter = 90
const radarRadius = 54
const radarLevels = [0.25, 0.5, 0.75, 1]
const radarGrid = computed(() =>
  radarLevels.map((level) =>
    model.value.radar
      .map((_, index) => {
        const angle = -Math.PI / 2 + (index * Math.PI * 2) / 6
        return `${(radarCenter + Math.cos(angle) * radarRadius * level).toFixed(1)},${(
          radarCenter +
          Math.sin(angle) * radarRadius * level
        ).toFixed(1)}`
      })
      .join(' '),
  ),
)
const radarArea = computed(() =>
  model.value.radar
    .map((axis, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / 6
      const radius = (axis.value / 100) * radarRadius
      return `${(radarCenter + Math.cos(angle) * radius).toFixed(1)},${(radarCenter + Math.sin(angle) * radius).toFixed(1)}`
    })
    .join(' '),
)
const RADAR_LABELS: Record<string, string> = {
  膳食均衡: '膳食均衡',
  代谢控制: '代谢控制',
  心血管友好: '心血管',
  营养状况: '营养状况',
  风险拦截: '风险拦截',
  依从性: '依从性',
}

function radarLabel(label: string) {
  return RADAR_LABELS[label] || label
}

const radarAxes = computed(() =>
  model.value.radar.map((axis, index) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / 6
    const cos = Math.cos(angle)
    const sin = Math.sin(angle)
    const x1 = radarCenter + cos * 10
    const y1 = radarCenter + sin * 10
    const x2 = radarCenter + cos * radarRadius
    const y2 = radarCenter + sin * radarRadius
    const labelX = cos > 0.25 ? 142 : cos < -0.25 ? 48 : radarCenter
    const labelY = Math.min(170, Math.max(12, radarCenter + sin * (radarRadius + 17)))
    const anchor = Math.abs(cos) < 0.25 ? 'middle' : cos > 0 ? 'start' : 'end'
    return { ...axis, x1, y1, x2, y2, labelX, labelY, anchor }
  }),
)

function updateClock() {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  clockText.value = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`
}

function selectRegion(key: HealthRegionKey) {
  selectedKey.value = key
  emit('select', {
    key,
    label: HEALTH_REGIONS[key].label,
    advice: HEALTH_REGIONS[key].advice,
  })
}

function setHover(key: HealthRegionKey | null) {
  hoverKey.value = key
}

function toggleExpanded() {
  expanded.value = !expanded.value
}

function lockBody(locked: boolean) {
  if (typeof document === 'undefined') return
  if (locked) {
    previousBodyOverflow = document.body.style.overflow
    previousHtmlOverflow = document.documentElement.style.overflow
    document.body.style.overflow = 'hidden'
    document.documentElement.style.overflow = 'hidden'
  } else {
    document.body.style.overflow = previousBodyOverflow
    document.documentElement.style.overflow = previousHtmlOverflow
  }
}

watch(expanded, (value) => {
  lockBody(value)
  if (value) {
    selectedKey.value = selectedKey.value || 'cardiovascular'
  }
})

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && expanded.value) {
    event.preventDefault()
    expanded.value = false
  }
}

function askChef() {
  const info = selectedInfo.value
  const conditions = model.value.conditionLabels.join('、') || '未设置'
  const goals = model.value.goalLabels.join('、') || '未设置'
  const allergies = model.value.allergyNames.length ? model.value.allergyNames.join('、') : '无'
  emit(
    'ask-chef',
    `请以 AI 厨师身份，结合我的健康画像（健康约束：${conditions}；饮食目标：${goals}；过敏原：${allergies}），针对【${info.label} · ${info.riskLabel}】给出今天三餐的具体膳食安排，说明需要避开的食材、推荐食材和替换方案。`,
  )
}

function goPlan() {
  emit('go-plan')
}

watch(
  () => props.scanTick || 0,
  (tick) => {
    if (!tick) return
    scanning.value = true
    window.clearTimeout(scanTimer)
    scanTimer = window.setTimeout(() => {
      scanning.value = false
    }, 2400)
  },
)

onMounted(() => {
  updateClock()
  clockTimer = window.setInterval(updateClock, 1000)
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.clearInterval(clockTimer)
  window.clearTimeout(scanTimer)
  window.removeEventListener('keydown', onKeydown)
  if (expanded.value) lockBody(false)
})

defineExpose({
  selectRegion,
  setHover,
})
</script>

<template>
  <div
    class="health-dashboard"
    :class="{ 'is-expanded': expanded, 'is-hud-off': !hudVisible }"
    role="region"
    aria-label="智膳 AI 360 度膳食健康数字孪生舱"
  >
    <div class="hd-bg-grid hud-decor" aria-hidden="true" />
    <div class="hd-bg-glow hud-decor" aria-hidden="true" />
    <div class="hd-scanline hud-decor" aria-hidden="true" />

    <header class="hd-top">
      <div class="hd-brand">
        <div class="hd-logo" aria-hidden="true">
          <span>AI</span>
          <b>360</b>
        </div>
        <div class="hd-brand-copy">
          <span class="hd-kicker">ZHISHAN AI · DIGITAL TWIN COCKPIT</span>
          <h3>智膳 AI · 360° 膳食健康数字孪生舱</h3>
          <p class="hd-weather">{{ weatherSummary }}</p>
        </div>
      </div>
      <div class="hd-actions">
        <span class="hd-clock">{{ clockText }}</span>
        <span class="hd-live"><i /> LIVE</span>
        <div class="hd-energy" aria-label="今日热量与目标">
          <span><small>今日热量</small><b>{{ todayCalories }}</b><em>kcal</em></span>
          <span><small>目标</small><b>{{ calorieTarget }}</b><em>kcal</em></span>
          <span class="is-remaining"><small>剩余</small><b>{{ remainingCalories }}</b><em>kcal</em></span>
        </div>
        <slot name="top-actions" />
        <button type="button" class="hd-btn ghost" @click="askChef">问 AI 厨师</button>
        <button type="button" class="hd-btn outline" @click="toggleExpanded">
          {{ expanded ? '退出大屏' : '展开360大屏/全屏' }}
        </button>
      </div>
    </header>

    <div class="hd-grid">
      <aside class="hd-left">
        <slot name="controls" />
      </aside>

      <div class="hd-center">
        <div class="hologram-stage">
          <div class="hologram-visual">
            <slot
              name="visual"
              :active="active"
              :selected="selectedKey"
              :hovered="hoverKey"
              :scanning="scanning"
              :paused="paused"
            />
          </div>
          <div class="hologram-grid hud-decor" aria-hidden="true" />
          <div
            class="hologram-goal-ring"
            :class="{ 'has-goal': model.goalLabels.length > 0 }"
            :style="{ '--goal-ratio': Math.min(1, model.goalLabels.length / 5) }"
            aria-hidden="true"
          />
          <div class="hologram-scanline hud-decor" aria-hidden="true" />
          <i class="hologram-corner tl hud-decor" aria-hidden="true" />
          <i class="hologram-corner tr hud-decor" aria-hidden="true" />
          <i class="hologram-corner bl hud-decor" aria-hidden="true" />
          <i class="hologram-corner br hud-decor" aria-hidden="true" />
          <div class="hologram-readout readout-tl hud-decor">
            HOLO / HEALTH TWIN
          </div>
          <div class="hologram-readout readout-tr hud-decor">
            BIO-SCAN · LIVE
          </div>
          <div class="hologram-readout readout-bl hud-decor">
            <span>SCAN</span>
            <i><b /></i>
          </div>
          <div class="hologram-readout readout-br hud-decor">
            RISK NODES {{ model.risks.length }} · GOALS {{ model.goalLabels.length }}
          </div>

          <button
            v-for="region in regionList"
            :key="region.key"
            type="button"
            class="orbit-label"
            :class="[`orbit-${region.key}`, { active: region.active, goal: region.goal, selected: selectedKey === region.key }]"
            :style="{ '--region-color': region.color }"
            :title="`${region.label} · ${region.riskLabel}`"
            @mouseenter="hoverKey = region.key"
            @mouseleave="hoverKey = null"
            @click="selectRegion(region.key)"
          >
            <i class="orbit-dot" />
            <span class="orbit-text">
              <strong>{{ region.icon }} {{ region.label }}</strong>
              <small>{{ region.riskLabel }}</small>
            </span>
          </button>

          <div v-if="hoverInfo" class="hologram-hover">
            <strong>{{ hoverInfo.icon }} {{ hoverInfo.label }}</strong>
            <span>{{ hoverInfo.riskLabel }}</span>
            <p>{{ hoverInfo.advice }}</p>
          </div>
        </div>

        <div class="hd-advice">
          <div class="hd-advice-copy">
            <span class="hd-advice-kicker">{{ selectedInfo.icon }} {{ selectedInfo.label }} · 膳食建议</span>
            <strong>{{ selectedStatus }}</strong>
            <p>{{ selectedInfo.advice }}</p>
          </div>
          <div class="hd-advice-actions">
            <button type="button" class="hd-btn ghost" @click="askChef">问 AI 厨师</button>
            <button type="button" class="hd-btn primary" @click="goPlan">去配餐</button>
          </div>
        </div>
      </div>

      <aside class="hd-right">
        <section class="hd-card score-card">
          <div class="hd-card-head">
            <strong>综合评分</strong>
            <span>{{ model.scoreLabel }}</span>
          </div>
          <div class="score-main">
            <div class="score-ring" :style="scoreRingStyle">
              <div class="score-ring-inner">
                <strong>{{ model.score }}</strong>
                <small>分</small>
              </div>
            </div>
            <div class="score-copy">
              <span class="score-badge" :class="`tone-${model.scoreTone}`">{{ scoreBadge }}</span>
              <p v-if="hasNoConstraints">均衡膳食基线 · 尚未建立健康约束</p>
              <p v-else>{{ model.conditionLabels.length }} 项健康约束 · {{ model.goalLabels.length }} 项饮食目标</p>
              <small>动态膳食评分 · 非临床诊断</small>
            </div>
          </div>
          <div class="dimension-list">
            <div v-for="dimension in model.dimensions" :key="dimension.label" class="dimension-row">
              <span>{{ dimension.label }}</span>
              <i><b :class="`tone-${dimension.tone}`" :style="{ width: `${dimension.value}%` }" /></i>
              <em>{{ dimension.value }}</em>
            </div>
          </div>
        </section>

        <div class="hd-right-pair">
          <section class="hd-card radar-card">
            <div class="hd-card-head">
              <strong>健康维度雷达</strong>
              <span>6 维</span>
            </div>
            <svg class="radar-svg" viewBox="0 0 190 180" role="img" aria-label="健康维度雷达图">
              <polygon
                v-for="(points, index) in radarGrid"
                :key="`grid-${index}`"
                :points="points"
                fill="none"
                stroke="rgba(255, 188, 146, 0.2)"
                stroke-width="1"
              />
              <line
                v-for="axis in radarAxes"
                :key="`axis-${axis.label}`"
                :x1="axis.x1"
                :y1="axis.y1"
                :x2="axis.x2"
                :y2="axis.y2"
                stroke="rgba(255, 175, 130, 0.24)"
                stroke-width="1"
              />
              <polygon :points="radarArea" fill="rgba(255, 138, 92, 0.28)" stroke="#ffb27a" stroke-width="1.6" />
              <circle
                v-for="axis in radarAxes"
                :key="`dot-${axis.label}`"
                :cx="radarCenter + Math.cos(-Math.PI / 2 + (radarAxes.indexOf(axis) * Math.PI * 2) / 6) * (axis.value / 100) * radarRadius"
                :cy="radarCenter + Math.sin(-Math.PI / 2 + (radarAxes.indexOf(axis) * Math.PI * 2) / 6) * (axis.value / 100) * radarRadius"
                r="2.2"
                fill="#ffd6a8"
              />
              <text
                v-for="axis in radarAxes"
                :key="`label-${axis.label}`"
                :x="axis.labelX"
                :y="axis.labelY"
                :text-anchor="axis.anchor"
                class="radar-label"
              >
                {{ radarLabel(axis.label) }}
              </text>
            </svg>
          </section>

          <section class="hd-card nutrition-card">
            <div class="hd-card-head">
              <strong>膳食营养结构</strong>
              <span>今日建议</span>
            </div>
            <div class="nutrition-main">
              <div class="nutrition-ring" :style="ringStyle">
                <div class="nutrition-ring-inner" :aria-label="`蛋白 ${model.ratios.protein}%`">
                  <span>蛋白</span>
                  <strong>{{ model.ratios.protein }}%</strong>
                </div>
              </div>
              <div class="nutrition-legend">
                <span v-for="segment in ringSegments" :key="segment.key">
                  <i :style="{ background: segment.color }" />{{ segment.label }} {{ segment.value }}%
                </span>
              </div>
            </div>
            <p class="hd-portion-tip">一拳头主食 · 一掌心优质蛋白 · 两拳蔬菜</p>
          </section>
        </div>

        <section class="hd-card risk-card">
          <div class="hd-card-head risk-card-head">
            <strong>当前命中风险类别</strong>
            <span :title="`拦截${model.risks.length}项 · ${riskCategoryText}`">
              拦截{{ model.risks.length }}项 · {{ riskCategoryText }}
            </span>
          </div>
          <div v-if="model.risks.length" class="risk-list">
            <button
              v-for="risk in model.risks"
              :key="risk.key"
              type="button"
              class="risk-row"
              :class="[`tone-${risk.tone}`, { selected: selectedKey === risk.region }]"
              :title="`${risk.label} · ${risk.detail}`"
              @click="selectRegion(risk.region)"
            >
              <span class="risk-row-head">
                <strong :title="risk.label">{{ risk.label }}</strong>
                <em>{{ risk.level }}</em>
              </span>
              <i class="risk-bar"><b :style="{ width: `${risk.bar}%` }" /></i>
              <small :title="risk.detail">{{ risk.detail }}</small>
            </button>
          </div>
          <p v-else class="hd-empty">当前未勾选慢病或过敏约束，保持均衡饮食即可。</p>
        </section>
      </aside>
    </div>

    <section class="hd-bottom">
      <div class="hd-bottom-card trend-card">
        <div class="hd-card-head">
          <strong>近 7 日膳食趋势</strong>
          <span>{{ model.trend.todayHasRecord ? '今日' : '模拟' }}</span>
        </div>
        <svg class="trend-svg" viewBox="0 0 280 104" role="img" aria-label="近七日膳食评分与热量趋势">
          <defs>
            <linearGradient :id="`${instanceId}-bar`" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#ffb27a" stop-opacity="0.95" />
              <stop offset="100%" stop-color="#ff7a59" stop-opacity="0.14" />
            </linearGradient>
          </defs>
          <line x1="10" y1="80" x2="274" y2="80" stroke="rgba(255, 188, 146, 0.28)" stroke-width="1" />
          <rect
            v-for="bar in trendChart.bars"
            :key="bar.label"
            :x="bar.x"
            :y="bar.y"
            width="18"
            :height="bar.height"
            rx="4"
            :fill="bar.today ? '#ffc857' : `url(#${instanceId}-bar)`"
            :opacity="bar.today ? 1 : 0.86"
          />
          <polyline
            :points="trendChart.line"
            fill="none"
            stroke="#ffd6a8"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            opacity="0.9"
          />
          <text
            v-for="bar in trendChart.bars"
            :key="`${bar.label}-label`"
            :x="bar.x + 9"
            y="96"
            text-anchor="middle"
            class="trend-label"
            :class="{ today: bar.today }"
          >
            {{ bar.label }}
          </text>
        </svg>
        <div class="trend-foot">
          <span>柱：膳食评分 · 线：热量</span>
          <strong>今日 {{ Math.round(model.trend.todayCalories) }} kcal</strong>
          <span class="trend-average">近7日均分 {{ model.trend.avgScore }}</span>
        </div>
      </div>

      <div class="hd-bottom-card tags-card">
        <div class="hd-card-head">
          <strong>膳食人群与禁忌标签</strong>
          <span>{{ model.tags.length + model.derivedTags.length }} 项</span>
        </div>
        <div class="hd-tags">
          <span v-for="tag in model.tags" :key="tag" class="hd-tag">{{ tag }}</span>
          <span v-for="tag in model.derivedTags" :key="`derived-${tag}`" class="hd-tag is-derived">
            {{ tag }}<em>AI推导</em>
          </span>
          <span v-if="!model.tags.length && !model.derivedTags.length" class="hd-tag is-empty">均衡饮食</span>
        </div>
        <p class="hd-bottom-note">仅用于膳食与健康管理参考，不构成医学诊断</p>
      </div>

      <div class="hd-bottom-card hd-insights">
        <div class="hd-card-head">
          <strong>AI 膳食洞察</strong>
          <span class="hd-weather hd-weather--bottom">{{ weatherSummary }}</span>
        </div>
        <div v-if="aiTipText || aiTipLoading" class="hd-rag-line" :class="{ 'is-loading': aiTipLoading }">
          <i>RAG</i>
          <span>{{ aiTipLoading ? 'AI 档案助理正在同步膳食建议…' : aiTipText }}</span>
        </div>
        <ul class="hd-insight-list">
          <li v-for="(insight, index) in compactInsights" :key="`${index}-${insight}`">
            <i aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</i>
            <span>{{ insight }}</span>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>

<style scoped>
.health-dashboard {
  --hd-cyan: #38bdf8;
  --hd-neon: #00e5ff;
  --hd-mint: #2de2b5;
  --hd-amber: #ffc857;
  --hd-coral: #ff6b72;
  --hd-violet: #c084fc;
  --hd-gold: #e7c477;
  position: relative;
  isolation: isolate;
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  padding: 10px 12px 12px;
  overflow: hidden;
  color: #dff8ff;
  border: 0;
  border-radius: 0;
  background:
    radial-gradient(ellipse at 50% 8%, rgba(45, 92, 112, 0.2), transparent 38%),
    radial-gradient(circle at 88% 84%, rgba(32, 83, 108, 0.12), transparent 44%),
    radial-gradient(circle at 12% 72%, rgba(28, 61, 86, 0.12), transparent 42%),
    linear-gradient(158deg, #020812 0%, #03101d 42%, #04182a 100%);
  box-shadow:
    inset 0 1px 0 rgba(137, 174, 179, 0.12),
    inset 0 0 110px rgba(1, 8, 18, 0.72);
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans SC", sans-serif;
}

.health-dashboard.is-expanded {
  position: fixed;
  inset: 0;
  z-index: 3000;
  width: 100vw;
  height: 100vh;
  height: 100dvh;
  min-height: 0;
  max-height: none;
  border-radius: 0;
  border: 0;
  padding: 16px clamp(14px, 2vw, 30px) 12px;
  overflow: auto;
  overscroll-behavior: contain;
}

.hd-bg-grid {
  position: absolute;
  inset: 0;
  z-index: -3;
  opacity: 0.22;
  background-image:
    linear-gradient(rgba(96, 152, 164, 0.08) 1px, transparent 1px),
    linear-gradient(90deg, rgba(96, 152, 164, 0.08) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: radial-gradient(circle at 50% 42%, #000 0%, transparent 74%);
  pointer-events: none;
}

.hd-bg-glow {
  position: absolute;
  left: 50%;
  top: 32%;
  z-index: -2;
  width: min(620px, 78%);
  aspect-ratio: 1;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  background:
    radial-gradient(circle, rgba(104, 158, 164, 0.11), rgba(17, 62, 78, 0.08) 34%, transparent 70%),
    radial-gradient(circle at 56% 58%, rgba(154, 116, 53, 0.055), transparent 46%);
  filter: blur(14px);
  pointer-events: none;
}

.hd-scanline {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  z-index: -1;
  height: 140px;
  opacity: 0.22;
  background: linear-gradient(180deg, transparent, rgba(102, 172, 178, 0.08) 45%, rgba(136, 190, 185, 0.14) 50%, transparent);
  animation: hd-scan 7.5s linear infinite;
  pointer-events: none;
}

@keyframes hd-scan {
  0% {
    transform: translateY(-170px);
  }
  100% {
    transform: translateY(1000px);
  }
}

.hd-top {
  position: relative;
  z-index: 4;
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  min-height: 46px;
}

.hd-brand {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  min-width: 0;
}

.hd-logo {
  position: relative;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 48px;
  height: 48px;
  border: 1px solid rgba(0, 229, 255, 0.55);
  border-radius: 14px;
  color: #dffcff;
  background: linear-gradient(145deg, rgba(12, 73, 118, 0.88), rgba(7, 39, 76, 0.88));
  box-shadow: 0 0 22px rgba(0, 229, 255, 0.22), inset 0 0 16px rgba(0, 229, 255, 0.14);
  transform: rotate(45deg);
}

.hd-logo span,
.hd-logo b {
  position: absolute;
  transform: rotate(-45deg);
  line-height: 1;
}

.hd-logo span {
  top: 9px;
  left: 7px;
  color: #7fe8ff;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.05em;
}

.hd-logo b {
  right: 5px;
  bottom: 7px;
  color: #e8feff;
  font-size: 16px;
  font-weight: 900;
}

.hd-brand-copy {
  min-width: 0;
}

.hd-kicker {
  display: block;
  overflow: hidden;
  color: #6ea9c7;
  font-size: 8.5px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hd-brand-copy h3 {
  margin: 4px 0 2px;
  color: #f0feff;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.02em;
  text-shadow: 0 0 22px rgba(0, 229, 255, 0.24);
}

.hd-brand-copy p {
  margin: 0;
  color: #7ea8bc;
  font-size: 10px;
  line-height: 1.55;
}

.hd-weather {
  color: #9cecff !important;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 10px !important;
  font-weight: 650;
  letter-spacing: 0.03em;
}

.hd-weather--bottom {
  color: #9cecff !important;
  font-size: 9.2px !important;
  font-weight: 650;
}

.hd-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  flex: 0 0 auto;
}

.hd-clock {
  color: #82b6ce;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 10px;
  letter-spacing: 0.05em;
  font-variant-numeric: tabular-nums;
}

.hd-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #57e4c4;
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.08em;
}

.hd-live i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2de2b5;
  box-shadow: 0 0 10px rgba(45, 226, 181, 0.9);
  animation: hd-live-pulse 1.6s ease-in-out infinite;
}

@keyframes hd-live-pulse {
  0%,
  100% {
    opacity: 0.45;
    transform: scale(0.9);
  }
  50% {
    opacity: 1;
    transform: scale(1.15);
  }
}

.hd-btn {
  padding: 6px 10px;
  border: 1px solid rgba(56, 189, 248, 0.34);
  border-radius: 999px;
  color: #9ad7f2;
  font: inherit;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
  background: rgba(7, 36, 70, 0.7);
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
}

.hd-btn:hover {
  transform: translateY(-1px);
  border-color: rgba(0, 229, 255, 0.7);
  background: rgba(10, 51, 94, 0.86);
}

.hd-btn.primary {
  color: #042536;
  border-color: transparent;
  background: linear-gradient(135deg, #7fe8ff, #2de2b5);
  box-shadow: 0 7px 18px rgba(0, 229, 255, 0.18);
}

.hd-btn.outline {
  color: #8ef5df;
  border-color: rgba(45, 226, 181, 0.5);
  background: rgba(45, 226, 181, 0.07);
  box-shadow: inset 0 0 13px rgba(45, 226, 181, 0.06);
}

.hd-btn.outline:hover {
  color: #d7fff6;
  border-color: rgba(94, 255, 219, 0.78);
  background: rgba(45, 226, 181, 0.13);
}

.hd-btn.ghost {
  color: #8fbccf;
  border-color: rgba(125, 211, 252, 0.16);
  background: rgba(5, 28, 55, 0.42);
}

.hd-btn.ghost:hover {
  color: #d3f7ff;
  border-color: rgba(125, 211, 252, 0.4);
  background: rgba(9, 45, 80, 0.6);
}

.hd-grid {
  position: relative;
  z-index: 3;
  flex: 1 1 auto;
  min-height: 0;
  display: grid;
  /* 左右两列等宽，人体/全息舱落在内容区正中，不被左侧约束台挤偏。 */
  grid-template-columns: minmax(220px, 0.98fr) minmax(300px, 1.35fr) minmax(300px, 0.98fr);
  grid-template-areas: "left center right";
  gap: 9px;
  align-items: stretch;
}

.hd-left {
  grid-area: left;
  display: flex;
  flex-direction: column;
  gap: 9px;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.hd-center {
  grid-area: center;
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.hd-right {
  grid-area: right;
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  min-height: 0;
  overflow-x: hidden;
  overflow-y: auto;
  padding-right: 2px;
  scrollbar-width: thin;
  scrollbar-color: rgba(56, 189, 248, 0.34) transparent;
}

.hd-right-pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 8px;
  min-width: 0;
}

.hd-card {
  position: relative;
  min-width: 0;
  padding: 10px 11px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 14px;
  background:
    linear-gradient(180deg, rgba(8, 38, 73, 0.76), rgba(4, 21, 44, 0.76));
  box-shadow:
    inset 0 1px 0 rgba(125, 230, 255, 0.08),
    inset 0 0 26px rgba(0, 150, 230, 0.05),
    0 9px 24px rgba(1, 10, 28, 0.2);
  backdrop-filter: blur(8px);
}

.hd-card::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  width: 34px;
  height: 1px;
  background: linear-gradient(90deg, var(--hd-neon), transparent);
  opacity: 0.8;
}

.hd-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 7px;
}

.hd-card-head strong {
  color: #e9fdff;
  font-size: 11.8px;
  font-weight: 800;
  letter-spacing: 0.01em;
}

.hd-card-head span {
  overflow: hidden;
  color: #a4cddd;
  font-size: 9.4px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 评分 */
.score-main {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score-ring {
  position: relative;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  filter: drop-shadow(0 0 12px rgba(0, 229, 255, 0.16));
}

.score-ring::before {
  content: '';
  position: absolute;
  inset: 5px;
  border-radius: 50%;
  background: #061b39;
  box-shadow: inset 0 0 16px rgba(0, 229, 255, 0.14);
}

.score-ring-inner {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: baseline;
  gap: 2px;
}

.score-ring-inner strong {
  color: #f2feff;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 24px;
  font-weight: 900;
  line-height: 1;
  text-shadow: 0 0 14px rgba(0, 229, 255, 0.38);
}

.score-ring-inner small {
  color: #7fb6cb;
  font-size: 9px;
}

.score-copy {
  min-width: 0;
}

.score-badge {
  display: inline-flex;
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 8.5px;
  font-weight: 800;
  background: rgba(45, 226, 181, 0.12);
  color: #6ff2d1;
}

.score-badge.tone-info {
  color: #7fe8ff;
  background: rgba(56, 189, 248, 0.12);
}

.score-badge.tone-warning {
  color: #ffd77e;
  background: rgba(255, 200, 87, 0.12);
}

.score-badge.tone-danger {
  color: #ff9ca2;
  background: rgba(255, 107, 114, 0.14);
}

.score-copy p {
  margin: 6px 0 2px;
  color: #9ccadb;
  font-size: 9.6px;
  line-height: 1.5;
}

.score-copy small {
  color: #76a3b8;
  font-size: 8.5px;
}

.dimension-list {
  display: grid;
  gap: 5px;
  margin-top: 9px;
}

.dimension-row {
  display: grid;
  grid-template-columns: 62px minmax(0, 1fr) 22px;
  align-items: center;
  gap: 5px;
  color: #9dc8d9;
  font-size: 9.2px;
}

.dimension-row > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dimension-row > i {
  height: 4px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(125, 211, 252, 0.1);
}

.dimension-row b {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2de2b5, #38bdf8);
}

.dimension-row b.tone-warning {
  background: linear-gradient(90deg, #ffc857, #ff9a4d);
}

.dimension-row b.tone-danger {
  background: linear-gradient(90deg, #ff6b72, #ff9a4d);
}

.dimension-row em {
  color: #c9edf8;
  font-size: 9.2px;
  font-style: normal;
  font-variant-numeric: tabular-nums;
  text-align: right;
}

/* 趋势 */
.trend-svg {
  display: block;
  width: 100%;
  height: 94px;
}

.trend-label {
  fill: #5f8ba4;
  font-size: 7px;
}

.trend-label.today {
  fill: #ffc857;
  font-weight: 800;
}

.trend-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  color: #6f9eb7;
  font-size: 8px;
}

.trend-foot strong {
  color: #ffd77e;
  font-weight: 700;
}

/* 标签 */
.hd-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.hd-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  border: 1px solid rgba(109, 215, 246, 0.34);
  border-radius: 999px;
  color: #dcf8ff;
  font-size: 10.5px;
  font-weight: 650;
  line-height: 1.45;
  background: rgba(20, 76, 116, 0.62);
}

.hd-tag.is-derived {
  border-color: rgba(45, 226, 181, 0.38);
  color: #c9fff0;
  background: rgba(9, 85, 70, 0.5);
}

.hd-tag.is-derived em {
  padding: 0 4px;
  border-radius: 4px;
  color: #04372b;
  font-size: 8px;
  font-style: normal;
  font-weight: 850;
  line-height: 1.5;
  background: #56e5bd;
}

.hd-tag.is-empty {
  color: #7fa7ba;
  border-color: rgba(125, 211, 252, 0.12);
  background: rgba(8, 38, 70, 0.5);
}

/* 中央全息舱 */
.hologram-stage {
  position: relative;
  flex: 1 1 auto;
  min-height: 0;
  height: auto;
  overflow: hidden;
  border: 1px solid rgba(110, 150, 151, 0.22);
  border-radius: 16px;
  background:
    radial-gradient(ellipse at 50% 45%, rgba(66, 111, 119, 0.2), transparent 43%),
    radial-gradient(ellipse at 50% 92%, rgba(38, 92, 122, 0.2), transparent 38%),
    radial-gradient(circle at 50% 52%, rgba(137, 105, 49, 0.045), transparent 32%),
    linear-gradient(180deg, rgba(1, 7, 17, 0.74), rgba(2, 12, 24, 0.92));
  box-shadow:
    inset 0 0 80px rgba(0, 6, 15, 0.78),
    inset 0 0 30px rgba(80, 138, 148, 0.07);
}

.hologram-stage::before {
  content: "";
  position: absolute;
  inset: -8%;
  z-index: 0;
  pointer-events: none;
  background-image:
    radial-gradient(circle at 18% 24%, rgba(196, 214, 207, 0.5) 0 0.8px, transparent 1.3px),
    radial-gradient(circle at 72% 18%, rgba(164, 193, 191, 0.4) 0 0.7px, transparent 1.2px),
    radial-gradient(circle at 31% 68%, rgba(218, 199, 156, 0.36) 0 0.75px, transparent 1.25px),
    radial-gradient(circle at 83% 57%, rgba(169, 198, 195, 0.32) 0 0.65px, transparent 1.15px),
    radial-gradient(circle at 56% 86%, rgba(205, 220, 211, 0.3) 0 0.7px, transparent 1.2px);
  background-size: 173px 173px, 251px 251px, 307px 307px, 389px 389px, 443px 443px;
  background-position: 7% 13%, 61% 29%, 34% 71%, 79% 57%, 52% 87%;
  opacity: 0.46;
  mask-image: radial-gradient(ellipse at 50% 46%, #000 12%, rgba(0, 0, 0, 0.6) 56%, transparent 84%);
  animation: hd-star-drift 42s linear infinite;
}

@keyframes hd-star-drift {
  0% {
    transform: translate3d(0, 0, 0);
  }
  50% {
    transform: translate3d(-10px, 7px, 0);
  }
  100% {
    transform: translate3d(0, 0, 0);
  }
}

.hologram-visual {
  position: absolute;
  inset: 0;
  z-index: 1;
}

.hologram-grid {
  position: absolute;
  inset: 0;
  z-index: 2;
  opacity: 0.18;
  background-image:
    linear-gradient(rgba(93, 152, 158, 0.1) 1px, transparent 1px),
    linear-gradient(90deg, rgba(93, 152, 158, 0.1) 1px, transparent 1px);
  background-size: 32px 32px;
  mask-image: radial-gradient(circle at 50% 55%, #000, transparent 76%);
  pointer-events: none;
}

.hologram-goal-ring {
  position: absolute;
  left: 50%;
  top: 47%;
  z-index: 2;
  width: min(68%, 430px);
  aspect-ratio: 1;
  border-radius: 50%;
  background: conic-gradient(
    from -90deg,
    rgba(45, 226, 181, 0.62) calc(var(--goal-ratio, 0) * 1turn),
    rgba(45, 226, 181, 0.06) 0
  );
  mask: radial-gradient(farthest-side, transparent calc(100% - 2.5px), #000 calc(100% - 2px));
  opacity: 0;
  pointer-events: none;
  transform: translate(-50%, -50%);
  transition: opacity 0.3s ease;
}

.hologram-goal-ring.has-goal {
  opacity: 0.82;
}

.hologram-scanline {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  z-index: 3;
  height: 90px;
  opacity: 0.26;
  background: linear-gradient(180deg, transparent, rgba(103, 166, 168, 0.11) 48%, rgba(144, 190, 181, 0.17) 50%, transparent);
  animation: hologram-scan 5.4s linear infinite;
  pointer-events: none;
}

@keyframes hologram-scan {
  0% {
    transform: translateY(-120px);
  }
  100% {
    transform: translateY(560px);
  }
}

.hologram-corner {
  position: absolute;
  z-index: 4;
  width: 17px;
  height: 17px;
  border-color: rgba(0, 229, 255, 0.62);
  border-style: solid;
  pointer-events: none;
}

.hologram-corner.tl {
  left: 9px;
  top: 9px;
  border-width: 1px 0 0 1px;
}

.hologram-corner.tr {
  right: 9px;
  top: 9px;
  border-width: 1px 1px 0 0;
}

.hologram-corner.bl {
  left: 9px;
  bottom: 9px;
  border-width: 0 0 1px 1px;
}

.hologram-corner.br {
  right: 9px;
  bottom: 9px;
  border-width: 0 1px 1px 0;
}

.hologram-readout {
  position: absolute;
  z-index: 4;
  display: flex;
  align-items: center;
  gap: 6px;
  color: #5da5c5;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 7.5px;
  letter-spacing: 0.12em;
  pointer-events: none;
}

.readout-tl {
  left: 16px;
  top: 14px;
}

.readout-tr {
  right: 16px;
  top: 14px;
  color: #49bde8;
}

.readout-bl {
  left: 16px;
  bottom: 14px;
}

.readout-br {
  right: 16px;
  bottom: 14px;
  color: #ffc857;
}

.readout-bl i {
  display: block;
  width: 50px;
  height: 3px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(56, 189, 248, 0.15);
}

.readout-bl b {
  display: block;
  width: 72%;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2de2b5, #38bdf8);
  animation: hd-scan-progress 2.8s ease-in-out infinite alternate;
}

@keyframes hd-scan-progress {
  from {
    width: 38%;
  }
  to {
    width: 88%;
  }
}

.orbit-label {
  --region-color: #38bdf8;
  position: absolute;
  z-index: 6;
  display: flex;
  align-items: center;
  gap: 6px;
  max-width: 124px;
  padding: 6px 8px;
  border: 1px solid rgba(125, 211, 252, 0.24);
  border-radius: 9px;
  color: #a9d3e2;
  text-align: left;
  cursor: pointer;
  background: rgba(4, 24, 50, 0.84);
  box-shadow: 0 6px 16px rgba(0, 8, 24, 0.3), inset 0 0 12px rgba(56, 189, 248, 0.04);
  backdrop-filter: blur(7px);
  transition: transform 0.16s ease, border-color 0.16s ease, background 0.16s ease;
}

.orbit-label::after {
  content: '';
  position: absolute;
  top: 50%;
  width: 62px;
  height: 1.4px;
  opacity: 0.62;
  pointer-events: none;
}

.orbit-label.orbit-cardiovascular::after,
.orbit-label.orbit-stomach::after {
  left: 100%;
  background: linear-gradient(90deg, var(--region-color), transparent);
}

.orbit-label.orbit-metabolic::after,
.orbit-label.orbit-joints::after,
.orbit-label.orbit-immune::after {
  right: 100%;
  background: linear-gradient(270deg, var(--region-color), transparent);
}

.orbit-label:hover,
.orbit-label.selected {
  transform: translateY(-1px);
  border-color: color-mix(in srgb, var(--region-color) 68%, transparent);
  background: rgba(8, 43, 76, 0.9);
}

.orbit-label.active {
  color: #dffbff;
  border-color: color-mix(in srgb, var(--region-color) 48%, transparent);
  box-shadow: 0 0 18px color-mix(in srgb, var(--region-color) 18%, transparent);
}

.orbit-label.goal:not(.active) {
  border-color: rgba(111, 242, 255, 0.24);
}

.orbit-label.goal:not(.active) .orbit-text strong {
  color: #9cf7e8;
}

.orbit-label.goal .orbit-dot {
  box-shadow: 0 0 10px var(--region-color), 0 0 0 3px rgba(45, 226, 181, 0.12);
}

.orbit-dot {
  flex: 0 0 auto;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--region-color);
  box-shadow: 0 0 10px var(--region-color);
  opacity: 0.5;
}

.orbit-label.active .orbit-dot {
  opacity: 1;
  animation: orbit-pulse 1.6s ease-in-out infinite;
}

@keyframes orbit-pulse {
  0%,
  100% {
    transform: scale(0.84);
  }
  50% {
    transform: scale(1.28);
  }
}

.orbit-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.orbit-text strong {
  overflow: hidden;
  font-size: 10.4px;
  font-weight: 850;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.orbit-text small {
  overflow: hidden;
  margin-top: 1px;
  color: #94c3d5;
  font-size: 8.6px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.orbit-label.orbit-cardiovascular {
  left: 1%;
  top: 31%;
}

.orbit-label.orbit-stomach {
  left: 2%;
  top: 51%;
}

.orbit-label.orbit-metabolic {
  right: 1%;
  top: 37%;
}

.orbit-label.orbit-joints {
  right: 2%;
  top: 60%;
}

.orbit-label.orbit-immune {
  right: 4%;
  top: 15%;
}

.hologram-hover {
  position: absolute;
  left: 50%;
  bottom: 15px;
  z-index: 8;
  display: grid;
  gap: 3px;
  width: min(270px, 76%);
  padding: 9px 11px;
  transform: translateX(-50%);
  border: 1px solid rgba(0, 229, 255, 0.34);
  border-radius: 11px;
  color: #e6fdff;
  background: rgba(3, 25, 50, 0.94);
  box-shadow: 0 12px 30px rgba(0, 8, 22, 0.36);
  backdrop-filter: blur(10px);
  pointer-events: none;
}

.hologram-hover strong {
  font-size: 10px;
}

.hologram-hover span {
  color: #61d8f0;
  font-size: 8.5px;
}

.hologram-hover p {
  margin: 2px 0 0;
  color: #a9d8e7;
  font-size: 8.5px;
  line-height: 1.55;
}

.hd-advice {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 11px;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(8, 46, 80, 0.74), rgba(4, 24, 50, 0.74));
}

.hd-advice-copy {
  min-width: 0;
}

.hd-advice-kicker {
  display: block;
  color: #68d9ee;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.04em;
}

.hd-advice-copy strong {
  display: block;
  margin-top: 3px;
  color: #f1feff;
  font-size: 11px;
  line-height: 1.45;
}

.hd-advice-copy p {
  margin: 4px 0 0;
  color: #8fbaca;
  font-size: 9px;
  line-height: 1.55;
}

.hd-advice-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  flex: 0 0 auto;
}

/* 雷达 */
.radar-svg {
  display: block;
  width: 100%;
  height: auto;
  max-height: 175px;
}

.radar-label {
  fill: #f2ffff;
  font-size: 11.6px;
  font-weight: 850;
  letter-spacing: 0.01em;
  paint-order: stroke;
  stroke: rgba(1, 16, 34, 0.9);
  stroke-width: 2.2px;
}

/* 营养环 */
.nutrition-main {
  display: flex;
  align-items: center;
  gap: 8px;
}

.nutrition-ring {
  position: relative;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 70px;
  height: 70px;
  border-radius: 50%;
  filter: drop-shadow(0 0 12px rgba(0, 229, 255, 0.18));
}

.nutrition-ring::before {
  content: '';
  position: absolute;
  inset: 5px;
  border-radius: 50%;
  background: #061b39;
  box-shadow: inset 0 0 16px rgba(0, 229, 255, 0.12);
}

.nutrition-ring-inner {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
}

.nutrition-ring-inner span {
  color: #c6edf8;
  font-size: 9.4px;
  font-weight: 800;
  letter-spacing: 0.03em;
  white-space: nowrap;
}

.nutrition-ring-inner strong {
  color: #f7ffff;
  font-size: 18.5px;
  font-weight: 900;
  line-height: 1.05;
  text-shadow: 0 0 10px rgba(56, 189, 248, 0.32);
  font-family: Consolas, "SFMono-Regular", monospace;
}

.nutrition-legend {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.nutrition-legend span {
  display: flex;
  align-items: center;
  gap: 5px;
  color: #b8dfec;
  font-size: 9.2px;
  font-weight: 650;
  white-space: nowrap;
}

.nutrition-legend i {
  width: 6.5px;
  height: 6.5px;
  flex: 0 0 auto;
  border-radius: 50%;
}

.hd-portion-tip {
  margin: 8px 0 0;
  padding: 6px 8px;
  color: #ffe6ae;
  font-size: 10px;
  line-height: 1.55;
  border: 1px dashed rgba(255, 200, 87, 0.24);
  border-radius: 8px;
  background: rgba(255, 200, 87, 0.07);
}

/* 风险列表 */
.risk-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 232px;
  overflow-y: auto;
  padding-right: 2px;
  scrollbar-width: thin;
  scrollbar-color: rgba(56, 189, 248, 0.34) transparent;
}

.risk-row {
  display: grid;
  gap: 5px;
  width: 100%;
  padding: 8px 9px;
  border: 1px solid rgba(125, 211, 252, 0.16);
  border-radius: 9px;
  color: #a6d2e2;
  text-align: left;
  cursor: pointer;
  background: rgba(5, 30, 58, 0.62);
  transition: border-color 0.16s ease, background 0.16s ease;
}

.risk-row:hover,
.risk-row.selected {
  border-color: rgba(0, 229, 255, 0.42);
  background: rgba(9, 48, 84, 0.72);
}

.risk-row-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.risk-row-head strong {
  overflow: hidden;
  color: #e8fcff;
  font-size: 10.2px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.risk-row-head em {
  flex: 0 0 auto;
  min-width: 24px;
  padding: 1.5px 5.5px;
  border-radius: 999px;
  color: #9af3e2;
  font-size: 9.2px;
  font-style: normal;
  font-weight: 850;
  text-align: center;
  background: rgba(45, 226, 181, 0.14);
}

.risk-row.tone-warning .risk-row-head em {
  color: #ffe09a;
  background: rgba(255, 200, 87, 0.18);
}

.risk-row.tone-danger .risk-row-head em {
  color: #ffb4b8;
  background: rgba(255, 107, 114, 0.2);
}

.risk-bar {
  display: block;
  height: 4px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(125, 211, 252, 0.12);
}

.risk-bar b {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2de2b5, #38bdf8);
}

.risk-row.tone-warning .risk-bar b {
  background: linear-gradient(90deg, #ffc857, #ff9a4d);
}

.risk-row.tone-danger .risk-bar b {
  background: linear-gradient(90deg, #ff6b72, #ff9a4d);
}

.risk-row small {
  overflow: hidden;
  color: #b8ddea;
  font-size: 9.5px;
  line-height: 1.5;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.hd-empty {
  margin: 0;
  color: #7da7b9;
  font-size: 9px;
  line-height: 1.6;
}

/* 底部横向 HUD */
.hd-bottom {
  flex: 0 0 auto;
  display: grid;
  grid-template-columns: minmax(200px, 0.92fr) minmax(160px, 0.68fr) minmax(300px, 1.3fr);
  gap: 8px;
  min-width: 0;
  height: 138px;
}

.hd-bottom-card {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  padding: 9px 11px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.2);
  border-radius: 14px;
  background: linear-gradient(180deg, rgba(8, 38, 73, 0.76), rgba(4, 21, 44, 0.76));
  box-shadow:
    inset 0 1px 0 rgba(125, 230, 255, 0.08),
    inset 0 0 26px rgba(0, 150, 230, 0.05),
    0 9px 24px rgba(1, 10, 28, 0.2);
  backdrop-filter: blur(8px);
}

.hd-bottom-card::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  width: 34px;
  height: 1px;
  background: linear-gradient(90deg, var(--hd-neon), transparent);
  opacity: 0.8;
}

.hd-bottom .hd-card-head {
  margin-bottom: 4px;
}

.hd-bottom .trend-svg {
  flex: 1 1 auto;
  min-height: 0;
  height: 76px;
}

.hd-bottom .trend-foot {
  flex: 0 0 auto;
  font-size: 8.8px;
}

.hd-bottom .hd-tags {
  align-content: flex-start;
  overflow: hidden;
}

.hd-bottom-note {
  margin: auto 0 0;
  color: #c3e6f1;
  font-size: 10.6px;
  font-weight: 550;
  line-height: 1.45;
  letter-spacing: 0.01em;
}

.hd-insights {
  min-height: 0;
}

.hd-insight-list {
  display: grid;
  gap: 3px;
  margin: 0;
  padding: 0;
  list-style: none;
  overflow: hidden;
}

.hd-insight-list li {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  color: #d0eef7;
  font-size: 9.8px;
  line-height: 1.42;
}

.hd-insight-list li > i {
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  width: 17px;
  height: 17px;
  border-radius: 5px;
  color: #78dcf2;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 7px;
  font-style: normal;
  font-weight: 800;
  background: rgba(56, 189, 248, 0.1);
}

.hd-rag-line {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  flex: 0 0 auto;
  margin-bottom: 4px;
  padding: 4px 7px;
  border: 1px solid rgba(45, 226, 181, 0.26);
  border-radius: 6px;
  background: rgba(45, 226, 181, 0.08);
}

.hd-rag-line > i {
  flex: 0 0 auto;
  padding: 1px 4px;
  border-radius: 4px;
  color: #052b24;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 6.8px;
  font-style: normal;
  font-weight: 900;
  background: #2de2b5;
}

.hd-rag-line > span {
  display: -webkit-box;
  overflow: hidden;
  color: #d3f5eb;
  font-size: 9.2px;
  font-weight: 600;
  line-height: 1.42;
  text-overflow: ellipsis;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.hd-rag-line.is-loading > span {
  color: #6f9eb7;
}

/* 窄容器：中央全息舱置顶，左右模块在下方上下排列；中间区域自己滚动。 */
@container (max-width: 880px) {
  .hd-grid {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      "center"
      "left"
      "right";
    overflow-y: auto;
    overscroll-behavior: contain;
    padding-right: 2px;
    scrollbar-width: thin;
    scrollbar-color: rgba(56, 189, 248, 0.34) transparent;
  }

  .hd-left {
    min-height: 560px;
    overflow: visible;
    padding-right: 0;
  }

  .hd-right {
    min-height: 560px;
    overflow-x: hidden;
    overflow-y: auto;
    padding-right: 0;
  }

  .hd-center {
    min-height: 430px;
  }

  .hologram-stage {
    flex: 0 0 auto;
    height: 430px;
    min-height: 430px;
  }

  .hd-bottom {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    height: auto;
  }

  .hd-bottom .hd-insights {
    grid-column: 1 / -1;
    min-height: 106px;
  }
}

@container (max-width: 620px) {
  .hd-bottom {
    grid-template-columns: minmax(0, 1fr);
  }

  .hd-bottom .hd-insights {
    grid-column: auto;
  }

  .hd-center {
    min-height: 390px;
  }

  .hologram-stage {
    height: 390px;
    min-height: 390px;
  }
}

@media (max-width: 760px) {
  .health-dashboard {
    height: auto;
    min-height: 100%;
    padding: 10px;
    overflow: visible;
    border-radius: 0;
  }

  .hd-grid {
    flex: none;
    overflow: visible;
    padding-right: 0;
  }

  .hd-left,
  .hd-right {
    min-height: 0;
  }

  .hd-right {
    overflow: visible;
  }

  .hd-top {
    flex-direction: column;
    align-items: flex-start;
    gap: 9px;
  }

  .hd-actions {
    justify-content: flex-start;
  }

  .hd-brand-copy h3 {
    font-size: 16px;
  }

  .hd-advice {
    align-items: flex-start;
    flex-direction: column;
  }

  .hd-advice-actions {
    justify-content: flex-start;
  }

  .orbit-label {
    max-width: 112px;
    padding: 4px 6px;
  }

  .orbit-label.orbit-cardiovascular {
    left: 1%;
    top: 30%;
  }

  .orbit-label.orbit-stomach {
    left: 2%;
    top: 57%;
  }

  .orbit-label.orbit-metabolic {
    right: 1%;
    top: 38%;
  }

  .orbit-label.orbit-joints {
    right: 2%;
    top: 66%;
  }

  .orbit-label.orbit-immune {
    right: 2%;
    top: 16%;
  }
}

@container (max-width: 1120px) {
  .hd-clock {
    display: none;
  }
}

@container (max-width: 980px) {
  .hd-live {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hd-scanline,
  .hologram-scanline,
  .hd-live i,
  .orbit-label.active .orbit-dot,
  .readout-bl b {
    animation: none;
  }
}

/* =========================================================
   暖杏 / 珊瑚微光：保留靛蓝 HUD，但不再是一整片冷蓝
   ========================================================= */
.health-dashboard {
  --hd-neon: #ffb27a;
  --hd-mint: #ffd6a8;
  color: #f4edff;
  background:
    radial-gradient(ellipse at 50% 6%, rgba(255, 167, 116, 0.14), transparent 38%),
    radial-gradient(circle at 91% 82%, rgba(255, 122, 89, 0.1), transparent 42%),
    radial-gradient(circle at 8% 70%, rgba(149, 128, 255, 0.12), transparent 44%),
    linear-gradient(158deg, #141127 0%, #191532 44%, #211a3f 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 220, 195, 0.16),
    inset 0 0 100px rgba(5, 3, 20, 0.5);
}

.hd-card,
.hd-bottom-card {
  border-color: rgba(255, 183, 142, 0.26);
  background:
    linear-gradient(180deg, rgba(37, 30, 68, 0.82), rgba(23, 19, 45, 0.86));
  box-shadow:
    inset 0 1px 0 rgba(255, 224, 201, 0.1),
    inset 0 0 30px rgba(255, 145, 98, 0.045),
    0 10px 26px rgba(5, 3, 20, 0.24);
}

.hd-card::before,
.hd-bottom-card::before {
  background: linear-gradient(90deg, #ffb27a, rgba(255, 122, 89, 0.2), transparent);
}

.hd-card-head strong {
  color: #fff4ea;
}

.hd-card-head span {
  color: #d7b9ad;
}

.hd-energy {
  display: inline-flex;
  align-items: stretch;
  gap: 5px;
  flex: 0 0 auto;
  padding: 3px 5px;
  border: 1px solid rgba(255, 179, 136, 0.32);
  border-radius: 11px;
  background: linear-gradient(135deg, rgba(90, 48, 50, 0.68), rgba(48, 32, 68, 0.76));
  box-shadow: inset 0 0 14px rgba(255, 135, 86, 0.08);
}

.hd-energy > span {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  min-width: 48px;
  padding: 1px 4px;
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.045);
  white-space: nowrap;
}

.hd-energy small {
  display: block;
  margin-right: 2px;
  color: #d8b9a9;
  font-size: 7.4px;
  font-weight: 700;
}

.hd-energy b {
  color: #ffe1c4;
  font-family: Consolas, "SFMono-Regular", monospace;
  font-size: 12px;
  font-weight: 900;
  font-variant-numeric: tabular-nums;
}

.hd-energy em {
  color: #c7a797;
  font-size: 7.2px;
  font-style: normal;
}

.hd-energy .is-remaining b {
  color: #ffbc8c;
}

.hd-btn {
  border-color: rgba(255, 189, 150, 0.28);
  color: #ffe6d2;
  background: rgba(255, 161, 111, 0.08);
}

.hd-btn:hover {
  border-color: rgba(255, 195, 158, 0.58);
  color: #fff6ee;
  background: rgba(255, 145, 92, 0.16);
}

.hd-btn.primary {
  border-color: rgba(255, 172, 126, 0.72);
  color: #32150e;
  background: linear-gradient(135deg, #ffc08d, #ff8058);
  box-shadow: 0 0 18px rgba(255, 122, 89, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.4);
}

.hd-btn.primary:hover {
  color: #2a1009;
  background: linear-gradient(135deg, #ffd0a4, #ff8d63);
}

.hd-btn.outline {
  border-color: rgba(255, 188, 145, 0.5);
  color: #ffe1c9;
  background: rgba(255, 142, 89, 0.1);
}

.hd-btn.ghost {
  border-color: rgba(255, 207, 172, 0.18);
  color: #e6cbb9;
  background: rgba(255, 255, 255, 0.035);
}

.hd-live {
  color: #ffc59c;
  border-color: rgba(255, 174, 124, 0.28);
  background: rgba(255, 137, 87, 0.1);
}

.hd-live i {
  background: #ff8d63;
  box-shadow: 0 0 8px rgba(255, 122, 89, 0.8);
}

.hd-logo {
  border-color: rgba(255, 185, 142, 0.62);
  color: #fff3e7;
  background: linear-gradient(145deg, rgba(93, 58, 117, 0.9), rgba(53, 35, 79, 0.9));
  box-shadow: 0 0 24px rgba(255, 151, 98, 0.24), inset 0 0 16px rgba(255, 186, 140, 0.16);
}

.hd-brand-copy h3 {
  color: #fff5eb;
  text-shadow: 0 0 22px rgba(255, 160, 112, 0.26);
}

.hd-kicker {
  color: #d9a68b;
}

.hd-brand-copy p,
.hd-weather,
.hd-weather--bottom {
  color: #f2c9ae !important;
}

.hd-bg-grid {
  opacity: 0.26;
  background-image:
    linear-gradient(rgba(255, 190, 151, 0.08) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 190, 151, 0.08) 1px, transparent 1px);
}

.hd-bg-glow {
  background:
    radial-gradient(circle, rgba(255, 162, 111, 0.16), rgba(112, 84, 166, 0.12) 35%, transparent 70%),
    radial-gradient(circle at 56% 58%, rgba(255, 122, 89, 0.09), transparent 46%);
}

.hd-scanline,
.hologram-scanline {
  background: linear-gradient(180deg, transparent, rgba(255, 175, 128, 0.1) 45%, rgba(255, 139, 91, 0.17) 50%, transparent);
}

.score-ring {
  filter: drop-shadow(0 0 14px rgba(255, 145, 94, 0.3));
}

.score-ring::before {
  background: #1a1532;
  box-shadow: inset 0 0 18px rgba(255, 161, 111, 0.18);
}

.score-ring-inner strong {
  color: #fff4e8;
  text-shadow: 0 0 16px rgba(255, 158, 104, 0.46);
}

.score-ring-inner small,
.score-copy small,
.score-copy p {
  color: #cfae9f;
}

.score-badge {
  color: #ffd6ad;
  background: rgba(255, 173, 118, 0.15);
}

.dimension-row {
  color: #cfb8d7;
}

.dimension-row > i {
  background: rgba(255, 184, 143, 0.12);
}

.dimension-row b {
  background: linear-gradient(90deg, #ffb27a, #ff7a59);
}

.dimension-row b.tone-warning {
  background: linear-gradient(90deg, #ffcb7a, #ff9a4d);
}

.dimension-row b.tone-danger {
  background: linear-gradient(90deg, #ff8a72, #ff5d67);
}

.dimension-row em {
  color: #f6dfce;
}

.hologram-stage {
  border-color: rgba(255, 169, 126, 0.3);
  background:
    radial-gradient(ellipse at 50% 46%, rgba(255, 156, 105, 0.12), transparent 43%),
    radial-gradient(ellipse at 50% 94%, rgba(135, 113, 205, 0.16), transparent 40%),
    linear-gradient(180deg, rgba(13, 10, 30, 0.82), rgba(21, 16, 42, 0.94));
  box-shadow:
    inset 0 0 90px rgba(4, 3, 17, 0.7),
    inset 0 0 34px rgba(255, 145, 96, 0.07);
}

.hologram-goal-ring {
  background: conic-gradient(
    from -90deg,
    rgba(255, 178, 122, 0.78) calc(var(--goal-ratio, 0) * 1turn),
    rgba(255, 160, 112, 0.07) 0
  );
}

.hologram-corner {
  border-color: rgba(255, 183, 139, 0.72);
}

.hologram-readout {
  color: #c99a80;
}

.readout-tr {
  color: #ffc19b;
}

.readout-br {
  color: #ffd08f;
}

.readout-bl i {
  background: rgba(255, 178, 124, 0.16);
}

.readout-bl b {
  background: linear-gradient(90deg, #ffc08d, #ff7a59);
}

.orbit-label {
  border-color: rgba(255, 180, 137, 0.28);
  color: #ebd4e2;
  background: rgba(30, 24, 58, 0.9);
  box-shadow: 0 6px 16px rgba(5, 3, 20, 0.32), inset 0 0 12px rgba(255, 153, 98, 0.05);
}

.orbit-label:hover,
.orbit-label.selected {
  background: rgba(57, 39, 78, 0.94);
}

.orbit-label.active {
  color: #fff5ec;
}

.orbit-text strong {
  color: #fff2e6;
}

.orbit-text small {
  color: #e2c1b0;
  /* 不再用省略号截断「高血压 · 少盐 · 中...」；完整换行展示。 */
  display: -webkit-box;
  overflow: visible;
  white-space: normal;
  text-overflow: clip;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  line-height: 1.35;
}

.hologram-hover {
  border-color: rgba(255, 179, 134, 0.42);
  background: rgba(28, 20, 49, 0.96);
}

.hologram-hover span {
  color: #ffc39d;
}

.hologram-hover p {
  color: #e6cfc2;
}

.hd-advice {
  border-color: rgba(255, 177, 132, 0.32);
  background: linear-gradient(135deg, rgba(55, 37, 70, 0.8), rgba(27, 21, 51, 0.82));
}

.hd-advice-kicker {
  color: #ffc29a;
}

.hd-advice-copy strong {
  color: #fff5eb;
}

.hd-advice-copy p {
  color: #ddc2b2;
}

.radar-label {
  fill: #fff8ee;
  stroke: rgba(22, 15, 40, 0.95);
}

.nutrition-ring {
  filter: drop-shadow(0 0 12px rgba(255, 161, 111, 0.2));
}

.nutrition-ring::before {
  background: #1a1532;
  box-shadow: inset 0 0 16px rgba(255, 161, 111, 0.16);
}

.nutrition-ring-inner span,
.nutrition-legend span {
  color: #f0d8c7;
}

.nutrition-ring-inner strong {
  color: #fff7ee;
  text-shadow: 0 0 10px rgba(255, 170, 116, 0.36);
}

.risk-card-head {
  align-items: flex-start;
}

.risk-card-head strong {
  flex: 0 0 auto;
}

.risk-card-head span {
  max-width: 68%;
  overflow: visible;
  color: #ffd5b6;
  line-height: 1.45;
  text-align: right;
  text-overflow: clip;
  white-space: normal;
}

.risk-list {
  scrollbar-color: rgba(255, 168, 120, 0.36) transparent;
}

.risk-row {
  border-color: rgba(255, 179, 136, 0.2);
  color: #e8d0c0;
  background: rgba(33, 25, 57, 0.66);
}

.risk-row:hover,
.risk-row.selected {
  border-color: rgba(255, 180, 134, 0.58);
  background: rgba(63, 42, 78, 0.78);
}

.risk-row-head strong {
  color: #fff3e8;
}

.risk-row-head em {
  color: #ffd6ac;
  background: rgba(255, 170, 112, 0.16);
}

.risk-row.tone-warning .risk-row-head em {
  color: #ffe09a;
  background: rgba(255, 200, 87, 0.18);
}

.risk-row.tone-danger .risk-row-head em {
  color: #ffc1b6;
  background: rgba(255, 107, 114, 0.22);
}

.risk-bar {
  background: rgba(255, 184, 143, 0.14);
}

.risk-bar b {
  background: linear-gradient(90deg, #ffc08d, #ff7a59);
}

.risk-row.tone-warning .risk-bar b {
  background: linear-gradient(90deg, #ffd079, #ff9a4d);
}

.risk-row.tone-danger .risk-bar b {
  background: linear-gradient(90deg, #ff8a72, #ff5d67);
}

.risk-row small {
  color: #dcbfae;
}

.hd-empty {
  color: #d2b4a4;
}

.hd-tag {
  border-color: rgba(255, 185, 142, 0.36);
  color: #fff1e4;
  background: rgba(83, 55, 76, 0.64);
}

.hd-tag.is-derived {
  border-color: rgba(255, 196, 130, 0.38);
  color: #fff0cf;
  background: rgba(96, 67, 65, 0.48);
}

.hd-tag.is-derived em {
  color: #3a1c0c;
  background: #ffc68f;
}

.trend-label {
  fill: #c9a995;
}

.trend-label.today {
  fill: #ffd18f;
}

.trend-foot {
  color: #d6b7a6;
}

.trend-foot strong {
  color: #ffd7a3;
}

.trend-average {
  color: #ffd2b2;
  font-weight: 800;
}

.hd-bottom-note {
  color: #e3cabb;
}

.hd-insight-list li {
  color: #efdbcf;
}

.hd-insight-list li > i {
  color: #ffd1ae;
  background: rgba(255, 168, 112, 0.12);
}

.hd-rag-line {
  border-color: rgba(255, 190, 143, 0.32);
  background: rgba(255, 160, 102, 0.08);
}

.hd-rag-line > i {
  color: #34170c;
  background: #ffc08d;
}

.hd-rag-line > span {
  color: #ffe8d7;
}

.hd-rag-line.is-loading > span {
  color: #d4b4a1;
}

@media (max-width: 760px) {
  .hd-energy {
    order: 2;
    width: 100%;
    justify-content: space-between;
    margin-top: 2px;
  }

  .hd-energy > span {
    flex: 1 1 0;
    justify-content: center;
    min-width: 0;
  }

  .hd-top {
    gap: 7px;
  }

  .hd-actions {
    width: 100%;
    align-items: center;
  }

  .risk-card-head span {
    max-width: 62%;
  }
}
</style>
