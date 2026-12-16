<script setup lang="ts">
import { computed, ref } from 'vue'

type RegionKey = 'cardiovascular' | 'metabolic' | 'joints' | 'stomach' | 'immune'

const props = withDefaults(
  defineProps<{
    conditions?: string[]
    goals?: string[]
    allergies?: string[]
  }>(),
  {
    conditions: () => [],
    goals: () => [],
    allergies: () => [],
  },
)

const emit = defineEmits<{
  (event: 'select', payload: { key: RegionKey; label: string; advice: string }): void
}>()

const REGIONS: Record<RegionKey, { label: string; icon: string; advice: string; color: string }> = {
  cardiovascular: {
    label: '心血管区域',
    icon: '♥',
    advice: '高血压 / 高血脂：优先控盐、减少油炸与饱和脂肪，增加蔬菜、全谷物和优质蛋白。',
    color: '#ef7d70',
  },
  metabolic: {
    label: '代谢核心',
    icon: '◉',
    advice: '糖尿病 / 控糖：控制添加糖与精制碳水，主食粗细搭配，关注餐后血糖与总能量。',
    color: '#e6b95d',
  },
  joints: {
    label: '关节粒子',
    icon: '✦',
    advice: '痛风 / 高尿酸：减少高嘌呤海鲜、动物内脏和浓肉汤，保证饮水，避免酒精。',
    color: '#7eb9f1',
  },
  stomach: {
    label: '胃部区域',
    icon: '◌',
    advice: '胃炎 / 胃病：少食多餐，避免过辣、过冷、浓茶咖啡与空腹刺激，晚餐不宜过饱。',
    color: '#9a8de2',
  },
  immune: {
    label: '免疫护盾',
    icon: '⬡',
    advice: '过敏原拦截：配料或餐盘命中海鲜、虾、花生等过敏原时，先查看完整配料表并避免误食。',
    color: '#e88379',
  },
}

const selected = ref<RegionKey>('cardiovascular')

const active = computed(() => ({
  cardiovascular: props.conditions.some((item) => ['hypertension', 'hyperlipidemia', '高血脂', '高血压'].includes(item)),
  metabolic: props.conditions.some((item) => ['diabetes', '糖尿病', '控糖'].includes(item)) || props.goals.includes('low_sugar'),
  joints: props.conditions.some((item) => ['gout', '痛风', '高尿酸'].includes(item)),
  stomach: props.conditions.some((item) => ['gastritis', '胃炎', '胃病'].includes(item)),
  immune: props.allergies.length > 0,
}))

const ratios = computed(() => {
  const goals = props.goals
  if (goals.includes('high_protein')) return { carbs: 30, protein: 40, fat: 15, veggie: 15 }
  if (goals.includes('low_sugar')) return { carbs: 25, protein: 30, fat: 20, veggie: 25 }
  if (goals.includes('weight_loss')) return { carbs: 28, protein: 34, fat: 18, veggie: 20 }
  return { carbs: 42, protein: 24, fat: 14, veggie: 20 }
})

const radarPoints = computed(() => {
  const values = [ratios.value.carbs, ratios.value.protein, ratios.value.fat, ratios.value.veggie]
  const center = 60
  return values
    .map((value, index) => {
      const angle = -Math.PI / 2 + (index * Math.PI * 2) / 4
      const radius = 22 + (value / 50) * 33
      return `${center + Math.cos(angle) * radius},${center + Math.sin(angle) * radius}`
    })
    .join(' ')
})

const regionList = computed(() =>
  (Object.keys(REGIONS) as RegionKey[]).map((key) => ({ key, ...REGIONS[key] })),
)

const selectedRegion = computed(() => REGIONS[selected.value])
const allergyLabels: Record<string, string> = {
  peanut: '花生', peanuts: '花生', seafood: '海鲜', fish: '鱼', shrimp: '虾',
  crab: '蟹', shellfish: '贝类', milk: '牛奶', dairy: '乳制品', egg: '鸡蛋',
  eggs: '鸡蛋', soy: '大豆', gluten: '麸质',
}
const allergyNames = computed(() => props.allergies.map((item) => allergyLabels[item] || item))
const riskLabels = computed(() => {
  const labels: string[] = []
  if (active.value.cardiovascular) labels.push('心血管风险')
  if (active.value.metabolic) labels.push('代谢风险')
  if (active.value.joints) labels.push('关节风险')
  if (active.value.stomach) labels.push('胃部风险')
  if (active.value.immune) labels.push(`免疫 · ${allergyNames.value.join('/')}`)
  return labels
})

function choose(key: RegionKey) {
  selected.value = key
  emit('select', { key, label: REGIONS[key].label, advice: REGIONS[key].advice })
}
</script>

<template>
  <div class="health-twin-2d">
    <div class="twin2d-head">
      <div>
        <span class="twin2d-kicker">HEALTH TWIN · 2D SAFE MODE</span>
        <h3>全息健康沙盘</h3>
      </div>
      <span class="twin2d-chip">2D 降级模式</span>
    </div>

    <div class="twin2d-grid">
      <svg class="body-svg" viewBox="0 0 220 310" role="img" aria-label="健康风险人体图">
        <defs>
          <linearGradient id="body-fill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#ffffff" />
            <stop offset="100%" stop-color="#e5fbf2" />
          </linearGradient>
          <radialGradient id="risk-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stop-color="#ff8b80" stop-opacity="0.5" />
            <stop offset="100%" stop-color="#ff8b80" stop-opacity="0" />
          </radialGradient>
        </defs>

        <circle cx="110" cy="43" r="28" class="body-fill" />
        <path d="M73 91 Q110 69 147 91 L157 163 Q153 190 130 192 L126 228 Q124 266 124 286 L99 286 L101 228 L95 192 Q68 188 65 163 Z" class="body-fill" />
        <path d="M73 98 Q47 113 40 164 L31 224" class="body-limb" />
        <path d="M147 98 Q173 113 180 164 L189 224" class="body-limb" />
        <path d="M101 286 Q92 293 85 297 M124 286 Q133 293 141 297" class="body-limb" />

        <g class="region" :class="{ active: active.cardiovascular }" @click="choose('cardiovascular')">
          <ellipse cx="110" cy="122" rx="30" ry="20" fill="url(#risk-glow)" />
          <path d="M96 109 Q107 98 118 109 Q130 121 110 139 Q90 121 96 109Z" class="organ" />
          <text x="110" y="163" text-anchor="middle" class="region-label">心血管</text>
        </g>

        <g class="region" :class="{ active: active.metabolic }" @click="choose('metabolic')">
          <circle cx="110" cy="181" r="23" fill="url(#risk-glow)" />
          <circle cx="110" cy="181" r="13" class="organ organ--amber" />
          <text x="110" y="212" text-anchor="middle" class="region-label">代谢</text>
        </g>

        <g class="region" :class="{ active: active.stomach }" @click="choose('stomach')">
          <ellipse cx="89" cy="170" rx="15" ry="11" class="organ organ--purple" />
          <text x="89" y="151" text-anchor="middle" class="region-label">胃部</text>
        </g>

        <g class="region" :class="{ active: active.joints }" @click="choose('joints')">
          <circle cx="77" cy="176" r="7" class="organ organ--blue" />
          <circle cx="143" cy="176" r="7" class="organ organ--blue" />
          <circle cx="107" cy="252" r="7" class="organ organ--blue" />
          <circle cx="131" cy="252" r="7" class="organ organ--blue" />
          <text x="110" y="96" text-anchor="middle" class="region-label">关节</text>
        </g>

        <g v-if="active.immune" class="region shield" @click="choose('immune')">
          <ellipse cx="110" cy="168" rx="65" ry="110" class="shield-ring" />
          <text x="110" y="302" text-anchor="middle" class="shield-label">过敏原拦截护盾</text>
        </g>
      </svg>

      <div class="twin2d-side">
        <div class="risk-tags">
          <button
            v-for="item in regionList"
            :key="item.key"
            type="button"
            class="risk-tag"
            :class="{ active: active[item.key], selected: selected === item.key }"
            @click="choose(item.key)"
          >
            <span :style="{ color: item.color }">{{ item.icon }}</span>
            {{ item.label }}
          </button>
        </div>

        <div class="radar-wrap">
          <div class="radar-title">营养餐盘比例</div>
          <svg viewBox="0 0 120 120" class="radar-svg" role="img" aria-label="营养雷达图">
            <circle cx="60" cy="60" r="48" class="radar-grid" />
            <circle cx="60" cy="60" r="32" class="radar-grid" />
            <circle cx="60" cy="60" r="16" class="radar-grid" />
            <line x1="60" y1="12" x2="60" y2="108" class="radar-axis" />
            <line x1="12" y1="60" x2="108" y2="60" class="radar-axis" />
            <polygon :points="radarPoints" class="radar-area" />
            <text x="60" y="9" text-anchor="middle" class="radar-label">碳水</text>
            <text x="110" y="64" text-anchor="end" class="radar-label">蛋白</text>
            <text x="60" y="118" text-anchor="middle" class="radar-label">脂肪</text>
            <text x="10" y="64" class="radar-label">蔬果</text>
          </svg>
        </div>
      </div>
    </div>

    <div class="twin2d-advice">
      <strong>{{ selectedRegion.label }}</strong>
      <p>{{ selectedRegion.advice }}</p>
    </div>

    <div class="twin2d-foot">
      <span v-for="label in riskLabels" :key="label" class="risk-pill">{{ label }}</span>
      <span v-if="!riskLabels.length" class="risk-pill is-ok">当前未命中风险区域</span>
    </div>
  </div>
</template>

<style scoped>
.health-twin-2d {
  padding: 18px;
  border-radius: 20px;
  border: 1px solid rgba(15, 169, 122, 0.14);
  background:
    radial-gradient(circle at 90% 0%, rgba(122, 235, 196, 0.2), transparent 34%),
    linear-gradient(155deg, #fcfffe, #eefdf6);
  box-shadow: 0 10px 28px rgba(10, 108, 78, 0.07);
}

.twin2d-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.twin2d-kicker {
  color: #8ba79b;
  font-size: 9px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.twin2d-head h3 {
  margin: 3px 0 0;
  color: #214b3a;
  font-size: 16px;
}

.twin2d-chip {
  padding: 4px 8px;
  border-radius: 999px;
  background: #e4f8ee;
  color: #4d8d72;
  font-size: 9.5px;
  white-space: nowrap;
}

.twin2d-grid {
  display: grid;
  grid-template-columns: minmax(150px, 190px) minmax(0, 1fr);
  gap: 10px;
  align-items: center;
}

.body-svg {
  width: 100%;
  height: auto;
  max-height: 300px;
}

.body-fill {
  fill: url(#body-fill);
  stroke: rgba(15, 169, 122, 0.28);
  stroke-width: 1.3;
}

.body-limb {
  fill: none;
  stroke: rgba(15, 169, 122, 0.32);
  stroke-width: 7;
  stroke-linecap: round;
}

.region {
  cursor: pointer;
  outline: none;
}

.region.active .organ {
  filter: drop-shadow(0 0 7px rgba(239, 109, 100, 0.75));
  animation: risk-pulse 1.6s ease-in-out infinite;
}

.organ {
  fill: rgba(15, 169, 122, 0.32);
  stroke: rgba(15, 169, 122, 0.5);
  stroke-width: 1;
}

.organ--amber {
  fill: rgba(230, 185, 93, 0.66);
  stroke: #d3a744;
}

.organ--purple {
  fill: rgba(154, 141, 226, 0.58);
  stroke: #8579d4;
}

.organ--blue {
  fill: rgba(126, 185, 241, 0.72);
  stroke: #619bd2;
}

.region-label {
  fill: #577b6c;
  font-size: 8px;
  pointer-events: none;
}

.shield-ring {
  fill: none;
  stroke: rgba(232, 111, 100, 0.6);
  stroke-width: 2;
  stroke-dasharray: 5 4;
}

.shield-label {
  fill: #c75e54;
  font-size: 8px;
  font-weight: 700;
}

.twin2d-side {
  display: grid;
  gap: 8px;
}

.risk-tags {
  display: grid;
  gap: 5px;
}

.risk-tag {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 8px;
  border: 1px solid rgba(15, 169, 122, 0.12);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.7);
  color: #5d7f70;
  font-size: 9.5px;
  text-align: left;
  cursor: pointer;
}

.risk-tag.active {
  border-color: rgba(239, 109, 100, 0.35);
  background: #fff9f7;
}

.risk-tag.selected {
  box-shadow: 0 0 0 2px rgba(15, 169, 122, 0.12);
}

.radar-wrap {
  padding: 8px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.64);
  border: 1px solid rgba(15, 169, 122, 0.1);
}

.radar-title {
  margin-bottom: 3px;
  color: #547b6a;
  font-size: 9.5px;
  font-weight: 700;
}

.radar-svg {
  display: block;
  width: 100%;
  max-height: 150px;
}

.radar-grid {
  fill: none;
  stroke: rgba(15, 169, 122, 0.12);
}

.radar-axis {
  stroke: rgba(15, 169, 122, 0.12);
}

.radar-area {
  fill: rgba(33, 181, 133, 0.26);
  stroke: #1fae82;
  stroke-width: 1.4;
}

.radar-label {
  fill: #8aa69a;
  font-size: 6px;
}

.twin2d-advice {
  margin-top: 10px;
  padding: 9px 11px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.74);
  border: 1px solid rgba(15, 169, 122, 0.1);
}

.twin2d-advice strong {
  color: #2d5b49;
  font-size: 11px;
}

.twin2d-advice p {
  margin: 3px 0 0;
  color: #769486;
  font-size: 10px;
  line-height: 1.55;
}

.twin2d-foot {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
}

.risk-pill {
  padding: 3px 7px;
  border-radius: 999px;
  background: #fff0ed;
  color: #bd6258;
  font-size: 9px;
}

.risk-pill.is-ok {
  background: #e8f8ef;
  color: #4d8f72;
}

@keyframes risk-pulse {
  0%,
  100% {
    opacity: 0.82;
    transform: scale(1);
  }
  50% {
    opacity: 1;
    transform: scale(1.08);
  }
}

@media (prefers-reduced-motion: reduce) {
  .region.active .organ {
    animation: none;
  }
}
</style>
