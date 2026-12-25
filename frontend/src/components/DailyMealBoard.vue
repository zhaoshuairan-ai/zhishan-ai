<script setup lang="ts">
import { computed, nextTick, onActivated, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { HealthProfile } from '@/api/types'
import type { DietLogEntry } from '@/composables/useDietLog'
import { echarts, type EChartsOption } from '@/utils/echarts'
import { macroTargetsFor } from '@/utils/nutritionTarget'

const props = withDefaults(
  defineProps<{
    entries?: DietLogEntry[]
    totals?: { calories: number; protein_g: number; fat_g: number; carbs_g: number }
    profile?: HealthProfile | null
    target?: number
    planning?: boolean
  }>(),
  {
    entries: () => [],
    totals: () => ({ calories: 0, protein_g: 0, fat_g: 0, carbs_g: 0 }),
    profile: null,
    target: 1700,
    planning: false,
  },
)

const emit = defineEmits<{
  (event: 'apply'): void
  (event: 'openPlan', mealKey: string): void
  (event: 'openKitchen', mealKey: string): void
  (event: 'openProfile'): void
}>()

const chartEl = ref<HTMLDivElement | null>(null)
const chart = shallowRef<echarts.ECharts | null>(null)
const hoverIndex = ref<number | null>(null)
let observer: ResizeObserver | null = null

const safeTarget = computed(() => Math.max(1, Math.round(Number(props.target) || 1700)))
const calories = computed(() => Math.round(Number(props.totals?.calories || 0)))
const caloriePercent = computed(() => Math.round((calories.value / safeTarget.value) * 100))
const hasData = computed(() => props.entries.length > 0 && calories.value > 0)

const structure = computed(() => {
  const totals = props.totals || { calories: 0, protein_g: 0, fat_g: 0, carbs_g: 0 }
  const produce = Math.round(produceGrams(props.entries) * 10) / 10
  const rows = [
    { key: 'carbs', label: '碳水', value: Number(totals.carbs_g || 0), color: '#f6c46a' },
    { key: 'protein', label: '蛋白质', value: Number(totals.protein_g || 0), color: '#6366f1' },
    { key: 'fat', label: '脂肪', value: Number(totals.fat_g || 0), color: '#d9774a' },
    { key: 'produce', label: '蔬果', value: produce, color: '#22c55e' },
  ]
  const total = rows.reduce((sum, row) => sum + row.value, 0)
  return rows.map((row) => ({
    ...row,
    percent: total > 0 ? Math.round((row.value / total) * 100) : 0,
  }))
})

const macroBars = computed(() =>
  macroTargetsFor(props.profile, safeTarget.value).map((macro) => {
    const actual =
      macro.key === 'carbs'
        ? Number(props.totals?.carbs_g || 0)
        : macro.key === 'protein'
          ? Number(props.totals?.protein_g || 0)
          : Number(props.totals?.fat_g || 0)
    const percent = macro.target > 0 ? Math.round((actual / macro.target) * 100) : 0
    return {
      ...macro,
      actual: Math.round(actual * 10) / 10,
      percent,
      width: Math.min(100, Math.max(0, percent)),
      over: percent > 100,
    }
  }),
)

interface MealDefinition {
  key: string
  label: string
  icon: string
  time: string
  match: string
  priority: string[]
}

const MEALS: MealDefinition[] = [
  {
    key: 'breakfast',
    label: '早餐',
    icon: '🌤️',
    time: '07:00 - 09:00',
    match: '早',
    priority: ['控糖', '低盐', '减脂'],
  },
  {
    key: 'lunch',
    label: '午餐',
    icon: '☀️',
    time: '11:30 - 13:00',
    match: '午',
    priority: ['低盐', '减脂', '低嘌呤'],
  },
  {
    key: 'dinner',
    label: '晚餐',
    icon: '🌙',
    time: '17:30 - 19:30',
    match: '晚',
    priority: ['低嘌呤', '低盐', '控糖'],
  },
]

const profileTags = computed(() => {
  const profile = props.profile
  const goals = profile?.goals || []
  const conditions = profile?.conditions || []
  const tags: string[] = []
  if (conditions.includes('gout')) tags.push('低嘌呤')
  if (conditions.includes('hypertension') || goals.includes('low_sodium')) tags.push('低盐')
  if (conditions.includes('diabetes') || goals.includes('low_sugar')) tags.push('控糖')
  if (goals.includes('weight_loss')) tags.push('减脂')
  if (goals.includes('high_protein')) tags.push('高蛋白')
  return tags
})

const mealCards = computed(() =>
  MEALS.map((meal) => {
    const list = props.entries.filter((entry) => String(entry.category || '').includes(meal.match))
    const calorieTotal = list.reduce((sum, entry) => sum + Number(entry.calories || 0), 0)
    const protein = list.reduce((sum, entry) => sum + Number(entry.protein_g || 0), 0)
    const fat = list.reduce((sum, entry) => sum + Number(entry.fat_g || 0), 0)
    const carbs = list.reduce((sum, entry) => sum + Number(entry.carbs_g || 0), 0)
    const ingredients = [...new Set(list.flatMap((entry) => mainIngredientsOf(entry)))].slice(0, 3)
    return {
      ...meal,
      list,
      calories: Math.round(calorieTotal),
      protein,
      fat,
      carbs,
      dishes: list.map((entry) => entry.dish_name).filter(Boolean),
      ingredients,
      tags: tagsFor(meal, list),
      isEmpty: list.length === 0,
    }
  }),
)

const snackEntries = computed(() => {
  const mealCategories = MEALS.map((meal) => meal.match)
  return props.entries.filter(
    (entry) => !mealCategories.some((key) => String(entry.category || '').includes(key)),
  )
})

const snackCalories = computed(() =>
  Math.round(snackEntries.value.reduce((sum, entry) => sum + Number(entry.calories || 0), 0)),
)

const snackDishes = computed(() =>
  [...new Set(snackEntries.value.map((entry) => String(entry.dish_name || '').trim()).filter(Boolean))],
)

const snackExamples = computed(() => {
  const names = [...new Set(snackEntries.value.flatMap((entry) => mainIngredientsOf(entry)))]
  if (!names.length) return '蓝莓 / 酸奶 / 坚果'
  const produce = names.find((name) => PRODUCE_PATTERN.test(name))
  const ordered = [produce, ...names.filter((name) => name !== produce)].filter(
    (name): name is string => Boolean(name),
  )
  if (!ordered.some((name) => /坚果|核桃|杏仁|腰果/.test(name))) ordered.push('坚果')
  return ordered.slice(0, 3).join(' / ')
})

const mealsCalories = computed(() =>
  mealCards.value.reduce((sum, meal) => sum + Number(meal.calories || 0), 0),
)

const progressWord = computed(() => {
  if (caloriePercent.value > 110) return '已超目标'
  if (caloriePercent.value >= 80) return '达标'
  return '进行中'
})

const balanceLabel = computed(() => {
  if (!hasData.value) return '等待今日记录'
  const onTarget = macroBars.value.filter((macro) => macro.percent >= 70 && macro.percent <= 115).length
  const producePercent = structure.value.find((segment) => segment.key === 'produce')?.percent || 0
  return onTarget >= 2 && producePercent >= 25 ? '结构均衡良好' : '结构可再优化'
})

const ringOption = computed<EChartsOption>(() => {
  const target = safeTarget.value
  const consumed = Math.min(calories.value, target)
  const over = Math.max(0, calories.value - target)
  return {
    animationDuration: 650,
    animationEasing: 'cubicOut',
    tooltip: {
      trigger: 'item',
      confine: true,
      backgroundColor: 'rgba(255, 253, 249, 0.97)',
      borderColor: 'rgba(255, 138, 91, 0.24)',
      borderWidth: 1,
      padding: [9, 12],
      textStyle: { color: '#3e2a20', fontSize: 12 },
      extraCssText: 'border-radius:12px;box-shadow:0 12px 28px rgba(150,70,35,.14);backdrop-filter:blur(12px);',
      formatter: (params: unknown) => {
        const item = params as { name?: string; value?: number; percent?: number }
        return `<b>${item.name || '营养素'}</b><br/>${formatGrams(Number(item.value || 0))}g · 质量占比 ${Math.round(Number(item.percent || 0))}%`
      },
    },
    series: [
      {
        type: 'pie',
        radius: ['85%', '92%'],
        center: ['50%', '50%'],
        silent: true,
        animation: false,
        label: { show: false },
        data: [
          {
            value: consumed,
            name: '已摄入',
            itemStyle: {
              color: {
                type: 'linear',
                x: 0,
                y: 0,
                x2: 1,
                y2: 1,
                colorStops: [
                  { offset: 0, color: '#ff9a66' },
                  { offset: 1, color: '#f2542d' },
                ],
              },
            },
          },
          { value: Math.max(0, target - consumed), name: '剩余目标', itemStyle: { color: 'rgba(255, 138, 91, 0.12)' } },
          { value: over, name: '超出目标', itemStyle: { color: '#f59e0b' } },
        ],
      },
      {
        type: 'pie',
        radius: ['58%', '78%'],
        center: ['50%', '50%'],
        startAngle: 108,
        clockwise: true,
        minAngle: 2,
        avoidLabelOverlap: false,
        label: { show: false },
        labelLine: { show: false },
        itemStyle: {
          borderColor: 'rgba(255, 255, 255, 0.94)',
          borderWidth: 3,
          borderRadius: 9,
        },
        emphasis: {
          scale: true,
          scaleSize: 5,
          itemStyle: {
            shadowBlur: 18,
            shadowColor: 'rgba(255, 122, 69, 0.22)',
          },
        },
        data: structure.value.map((segment) => ({
          name: segment.label,
          value: segment.value,
          itemStyle: { color: segment.color },
        })),
      },
    ],
  }
})

function renderChart(): void {
  if (!chartEl.value) return
  if (!chart.value) {
    chart.value = echarts.init(chartEl.value, undefined, { renderer: 'canvas' })
    chart.value.on('mouseover', { seriesIndex: 1 }, (params: unknown) => {
      const index = (params as { dataIndex?: number }).dataIndex
      if (typeof index === 'number') activate(index)
    })
    chart.value.on('mouseout', { seriesIndex: 1 }, deactivate)
  }
  chart.value.setOption(ringOption.value, true)
}

function activate(index: number): void {
  hoverIndex.value = index
  chart.value?.dispatchAction({ type: 'downplay', seriesIndex: 1 })
  chart.value?.dispatchAction({ type: 'highlight', seriesIndex: 1, dataIndex: index })
}

function deactivate(): void {
  hoverIndex.value = null
  chart.value?.dispatchAction({ type: 'downplay', seriesIndex: 1 })
}

function onMealClick(meal: { isEmpty: boolean; key: string }): void {
  if (meal.isEmpty) emit('apply')
  else emit('openPlan', meal.key)
}

function onMealKeydown(event: KeyboardEvent, meal: { isEmpty: boolean; key: string }): void {
  if (event.key !== 'Enter' && event.key !== ' ') return
  event.preventDefault()
  onMealClick(meal)
}

function tagTone(tag: string): string {
  if (tag === '低盐') return 'salt'
  if (tag === '控糖') return 'sugar'
  if (tag === '低嘌呤') return 'purine'
  if (tag === '减脂') return 'fat'
  if (tag === '高蛋白') return 'protein'
  return 'balanced'
}

function formatGrams(value: number): string {
  const rounded = Math.round(value * 10) / 10
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1)
}

function produceGrams(entries: DietLogEntry[]): number {
  return entries.reduce((sum, entry) => {
    const name = String(entry.dish_name || '')
    if (!PRODUCE_PATTERN.test(name)) return sum
    const ratio = /沙拉/.test(name) ? 0.55 : /汤|羹/.test(name) ? 0.32 : /杯|酸奶/.test(name) ? 0.25 : 0.3
    return sum + Math.max(0, Number(entry.weight_g || 0)) * ratio
  }, 0)
}

function mainIngredientsOf(entry: DietLogEntry): string[] {
  const explicit = (entry.main_ingredients || []).map((item) => String(item).trim()).filter(Boolean)
  if (explicit.length) return explicit.slice(0, 4)
  const name = String(entry.dish_name || '')
  const hits: string[] = []
  for (const ingredient of INGREDIENT_LEXICON) {
    if (name.includes(ingredient) && !hits.includes(ingredient)) hits.push(ingredient)
  }
  return hits.slice(0, 4)
}

function tagsFor(meal: MealDefinition, list: DietLogEntry[]): string[] {
  const base = [...profileTags.value]
  if (!base.length) {
    const protein = list.reduce((sum, entry) => sum + Number(entry.protein_g || 0), 0)
    const fat = list.reduce((sum, entry) => sum + Number(entry.fat_g || 0), 0)
    if (protein >= 25) base.push('高蛋白')
    if (fat <= 15 || list.reduce((sum, entry) => sum + Number(entry.calories || 0), 0) <= 420) base.push('轻负担')
  }
  if (!base.length) base.push('均衡')
  const ordered = base.sort((a, b) => {
    const aIndex = meal.priority.indexOf(a)
    const bIndex = meal.priority.indexOf(b)
    return (aIndex === -1 ? 99 : aIndex) - (bIndex === -1 ? 99 : bIndex)
  })
  return ordered.slice(0, 3)
}

const PRODUCE_PATTERN =
  /蓝莓|草莓|番茄|西红柿|蔬菜|青菜|上海青|西兰花|菠菜|生菜|黄瓜|胡萝卜|南瓜|蘑菇|香菇|菌|菇|水果|苹果|香蕉|橙|柚|莓|沙拉|海带|紫菜|木耳/

const INGREDIENT_LEXICON = [
  '鸡胸肉',
  '鸡胸',
  '糙米',
  '杂粮饭',
  '杂粮',
  '北豆腐',
  '豆腐',
  '番茄',
  '西红柿',
  '蓝莓',
  '燕麦',
  '酸奶',
  '牛奶',
  '西兰花',
  '虾仁',
  '牛肉',
  '鸡蛋',
  '菠菜',
  '生菜',
  '蘑菇',
  '香菇',
  '三文鱼',
  '龙利鱼',
  '米饭',
  '面条',
  '红薯',
  '玉米',
  '土豆',
  '南瓜',
  '黄瓜',
  '胡萝卜',
  '藜麦',
]

onMounted(() => {
  renderChart()
  if (chartEl.value && 'ResizeObserver' in window) {
    observer = new ResizeObserver(() => chart.value?.resize())
    observer.observe(chartEl.value)
  }
  window.addEventListener('resize', onResize)
})

onActivated(() => {
  void nextTick(() => {
    chart.value?.resize()
    renderChart()
  })
})

watch(
  ringOption,
  () => {
    if (!chart.value) renderChart()
    else chart.value.setOption(ringOption.value, true)
  },
  { deep: true },
)

function onResize(): void {
  chart.value?.resize()
}

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  window.removeEventListener('resize', onResize)
  chart.value?.dispose()
  chart.value = null
})
</script>

<template>
  <article class="meal-board card" aria-label="今日膳食结构与三餐联动看板">
    <header class="meal-board-head">
      <div class="meal-board-title">
        <span class="board-kicker">DAILY PLATE · 2.5D</span>
        <h3>今日膳食结构与三餐联动看板</h3>
        <p>环形结构、营养素进度与三餐卡片同源联动，随晨报和健康画像实时更新。</p>
      </div>
      <div class="board-actions">
        <button type="button" class="board-ghost" @click="emit('openProfile')">
          <span>画像目标</span>
          <b>{{ safeTarget }} kcal</b>
        </button>
        <button type="button" class="board-cta" :disabled="planning" @click="emit('apply')">
          <span class="cta-spark" aria-hidden="true">✦</span>
          {{ planning ? '正在按晨报配餐…' : hasData ? '一键按晨报配餐' : '生成今日食谱' }}
        </button>
      </div>
    </header>

    <div class="meal-board-body">
      <section class="ring-panel">
        <div class="ring-shell">
          <div class="ring-figure">
            <div ref="chartEl" class="ring-chart" role="img" aria-label="今日碳水、蛋白质、脂肪、蔬果占比环形图" />
            <div class="ring-center" :class="{ 'is-empty': !hasData }">
              <template v-if="hasData">
                <span class="ring-center-label">目标完成率</span>
                <strong>{{ caloriePercent }}<em>%</em></strong>
                <p><b>{{ progressWord }}</b> · {{ balanceLabel }}</p>
                <small>外圈热量进度 · 内圈质量占比</small>
              </template>
              <template v-else>
                <span class="ring-center-label">今日还没有饮食记录</span>
                <strong class="ring-empty-number">0<em>%</em></strong>
                <p>等待生成今日食谱</p>
              </template>
            </div>
          </div>
        </div>

        <div class="metric-head">
          <span>膳食结构</span>
          <em>质量占比</em>
        </div>

        <div class="structure-legend" role="list" aria-label="膳食结构质量占比图例">
          <button
            v-for="(segment, index) in structure"
            :key="segment.key"
            type="button"
            class="legend-item"
            :class="{ active: hoverIndex === index }"
            role="listitem"
            @mouseenter="activate(index)"
            @mouseleave="deactivate"
            @focus="activate(index)"
            @blur="deactivate"
          >
            <i :style="{ background: segment.color }" />
            <span>{{ segment.label }}</span>
            <b>{{ formatGrams(segment.value) }}g</b>
            <em>{{ segment.percent }}%</em>
          </button>
        </div>

        <div class="metric-head metric-head--progress">
          <span>营养素进度</span>
          <em>今日目标完成率</em>
        </div>

        <div class="macro-progress" aria-label="营养素今日目标完成率">
          <div v-for="macro in macroBars" :key="macro.key" class="macro-row">
            <div class="macro-row-head">
              <span class="macro-name"><i :style="{ background: macro.color }" />{{ macro.label }}</span>
              <b>{{ formatGrams(macro.actual) }}<small>/{{ formatGrams(macro.target) }}g</small></b>
              <em :class="{ over: macro.over }">{{ macro.percent }}%</em>
            </div>
            <div class="macro-track">
              <span :style="{ width: `${macro.width}%`, background: macro.color }" />
            </div>
          </div>
        </div>

        <div v-if="!hasData" class="empty-banner">
          <div>
            <strong>今天还没有生成三餐</strong>
            <span>先生成一份食谱，环形图和三餐卡片会同步出现。</span>
          </div>
          <button type="button" @click="emit('apply')">生成今日食谱</button>
        </div>

        <p class="board-footnote">质量占比按可食部克数估算，蔬果含水果、蔬菜与菌菇 · 完成率随健康画像目标联动</p>
      </section>

      <section class="meal-panel" aria-label="今日三餐与加餐">
        <div class="meal-panel-head">
          <span>今日三餐</span>
          <small v-if="snackCalories > 0">
            合计 {{ mealsCalories }} + 加餐 {{ snackCalories }} = <b>{{ calories }}</b> kcal
          </small>
          <small v-else-if="hasData">三餐合计 {{ mealsCalories }} kcal · 点击卡片查看规划</small>
          <small v-else>点击卡片查看食谱规划</small>
        </div>

        <article
          v-for="meal in mealCards"
          :key="meal.key"
          class="meal-card"
          :class="{ 'is-empty': meal.isEmpty }"
          role="button"
          tabindex="0"
          :aria-label="`${meal.label}${meal.isEmpty ? '待安排' : `，${meal.calories} 千卡`}`"
          @click="onMealClick(meal)"
          @keydown="onMealKeydown($event, meal)"
        >
          <div class="meal-card-top">
            <span class="meal-icon">{{ meal.icon }}</span>
            <div class="meal-name">
              <strong>{{ meal.label }}</strong>
              <small>{{ meal.time }}</small>
            </div>
            <div class="meal-calories">
              <b>{{ meal.isEmpty ? '—' : meal.calories }}</b>
              <span>{{ meal.isEmpty ? '待安排' : 'kcal' }}</span>
            </div>
          </div>

          <p class="meal-dish">{{ meal.isEmpty ? '还没有安排这一餐' : meal.dishes.join(' · ') }}</p>
          <p class="meal-ingredients">
            <span>主食材</span>
            {{ meal.isEmpty ? '生成食谱后自动同步' : meal.ingredients.length ? meal.ingredients.join(' / ') : '随食谱同步' }}
          </p>

          <div class="meal-card-bottom">
            <div class="meal-tags">
              <span
                v-for="tag in meal.tags"
                :key="tag"
                class="meal-tag"
                :class="`is-${tagTone(tag)}`"
              >{{ tag }}</span>
              <span v-if="meal.isEmpty" class="meal-tag is-muted">待生成</span>
            </div>
            <button
              type="button"
              class="meal-kitchen"
              :title="`去 3D 厨房查看${meal.label}`"
              @click.stop="emit('openKitchen', meal.key)"
            >
              3D 厨房
            </button>
          </div>
        </article>

        <aside v-if="snackCalories > 0" class="snack-card" aria-label="今日加餐">
          <span class="snack-icon" aria-hidden="true">🍓</span>
          <div class="snack-copy">
            <strong>加餐 · {{ snackCalories }} kcal</strong>
            <small :title="snackDishes.length ? snackDishes.join(' / ') : snackExamples">
              示例：{{ snackExamples }}<template v-if="snackDishes.length"> · {{ snackDishes.join(' / ') }}</template>
            </small>
          </div>
          <span class="snack-counted">已计入 {{ calories }} kcal</span>
        </aside>
      </section>
    </div>
  </article>
</template>

<style scoped>
.meal-board {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: auto;
  padding: 20px;
  border-radius: 20px;
  scroll-margin-top: 92px;
  background:
    radial-gradient(circle at 8% 0%, rgba(112, 220, 176, 0.14), transparent 34%),
    radial-gradient(circle at 100% 100%, rgba(241, 188, 101, 0.1), transparent 38%),
    linear-gradient(145deg, rgba(255, 255, 255, 0.95), rgba(240, 253, 247, 0.88));
}

.meal-board-head {
  position: relative;
  z-index: 1;
  display: flex;
  flex: 0 0 auto;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 10px;
}

.meal-board-title {
  min-width: 0;
}

.board-kicker {
  display: inline-flex;
  align-items: center;
  padding: 4px 9px;
  border: 1px solid rgba(15, 169, 122, 0.14);
  border-radius: 999px;
  color: #3b8a69;
  background: rgba(238, 252, 245, 0.9);
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.14em;
}

.meal-board-title h3 {
  margin: 7px 0 4px;
  color: #173f2f;
  font-size: clamp(18px, 1.7vw, 22px);
  font-weight: 800;
  letter-spacing: -0.03em;
}

.meal-board-title p {
  margin: 0;
  color: #789185;
  font-size: 11px;
  line-height: 1.6;
}

.board-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 7px;
  flex: 0 0 auto;
}

.board-ghost {
  display: grid;
  gap: 0;
  padding: 8px 11px;
  border: 1px solid rgba(15, 169, 122, 0.16);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.72);
  color: #6b877b;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s ease, background 0.2s ease, transform 0.2s ease;
}

.board-ghost:hover {
  border-color: rgba(15, 169, 122, 0.34);
  background: #fff;
  transform: translateY(-1px);
}

.board-ghost span {
  font-size: 9px;
  letter-spacing: 0.04em;
}

.board-ghost b {
  color: #1d6046;
  font-size: 12px;
}

.board-cta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 10px 14px;
  border: 0;
  border-radius: 12px;
  color: #fff;
  background: linear-gradient(135deg, #32bd8d, #0c956e);
  box-shadow: 0 8px 18px rgba(12, 149, 110, 0.22);
  font-size: 11.5px;
  font-weight: 750;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease, opacity 0.2s ease;
}

.board-cta:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 12px 24px rgba(12, 149, 110, 0.28);
}

.board-cta:disabled {
  opacity: 0.68;
  cursor: wait;
}

.cta-spark {
  font-size: 12px;
}

.meal-board-body {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(218px, 0.92fr) minmax(252px, 1.08fr);
  gap: 16px;
  align-items: stretch;
  min-width: 0;
}

.ring-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 2px 1px 0;
}

.ring-shell {
  position: relative;
  perspective: 900px;
}

.ring-figure {
  position: relative;
  width: min(100%, 276px);
  margin: 0 auto;
  aspect-ratio: 1;
  transform: rotateX(4deg);
  transform-style: preserve-3d;
  filter: drop-shadow(0 16px 22px rgba(10, 108, 78, 0.11));
}

.ring-chart {
  position: absolute;
  inset: 0;
}

.ring-center {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 58%;
  transform: translate(-50%, -50%);
  display: grid;
  justify-items: center;
  gap: 2px;
  text-align: center;
  pointer-events: none;
}

.ring-center-label {
  color: #6f8c7e;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.ring-center strong {
  color: #133f2d;
  font-size: clamp(27px, 3vw, 37px);
  font-weight: 850;
  line-height: 1.05;
  letter-spacing: -0.055em;
  font-variant-numeric: tabular-nums;
}

.ring-center strong em {
  margin-left: 2px;
  color: #4c8c72;
  font-size: 10px;
  font-style: normal;
  font-weight: 700;
  letter-spacing: 0;
}

.ring-center p {
  margin: 1px 0 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 3px 8px;
  border: 1px solid rgba(15, 169, 122, 0.13);
  border-radius: 999px;
  background: rgba(238, 252, 245, 0.82);
  color: #52796a;
  font-size: 9.5px;
  font-weight: 650;
  line-height: 1.3;
  white-space: nowrap;
}

.ring-center p b {
  color: #0b8f68;
  font-size: 10px;
}

.ring-center small {
  margin-top: 2px;
  color: #879d92;
  font-size: 9px;
  line-height: 1.3;
}

.ring-center.is-empty p {
  padding: 0;
  border: 0;
  background: transparent;
  color: #7f998c;
  white-space: normal;
}

.ring-center.is-empty .ring-center-label {
  max-width: 120px;
  color: #54796a;
  font-size: 10px;
  line-height: 1.4;
}

.ring-empty-number {
  color: #9ab2a7 !important;
}

.metric-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 8px;
  padding: 0 2px;
}

.metric-head span {
  color: #3f6655;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.02em;
}

.metric-head em {
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(231, 245, 238, 0.9);
  color: #46745f;
  font-size: 9.5px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.3;
  white-space: nowrap;
}

.metric-head--progress {
  margin-top: 9px;
}

.structure-legend {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px;
  margin-top: 5px;
}

.legend-item {
  display: grid;
  grid-template-columns: 7px minmax(0, 1fr) auto;
  align-items: center;
  gap: 5px;
  padding: 6px 7px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.55);
  color: #627e72;
  text-align: left;
  cursor: pointer;
  transition: background 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.legend-item:hover,
.legend-item.active {
  border-color: rgba(15, 169, 122, 0.25);
  background: #fff;
  transform: translateY(-1px);
}

.legend-item i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  box-shadow: 0 0 0 3px rgba(15, 169, 122, 0.06);
}

.legend-item span {
  overflow: hidden;
  font-size: 10.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.legend-item b {
  color: #2d5746;
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
}

.legend-item em {
  grid-column: 2 / 4;
  margin-top: -3px;
  color: #7f998c;
  font-size: 9px;
  font-style: normal;
  text-align: right;
}

.macro-progress {
  display: grid;
  gap: 7px;
  margin-top: 5px;
  padding: 9px 11px;
  border: 1px solid rgba(15, 169, 122, 0.1);
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.58);
}

.macro-row {
  display: grid;
  gap: 4px;
}

.macro-row-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: baseline;
  gap: 7px;
}

.macro-name {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #5b786b;
  font-size: 10px;
  font-weight: 650;
}

.macro-name i {
  width: 6px;
  height: 6px;
  border-radius: 2px;
}

.macro-row-head b {
  color: #355b4b;
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
}

.macro-row-head b small {
  color: #96aa9f;
  font-size: 8.5px;
  font-weight: 500;
}

.macro-row-head em {
  min-width: 31px;
  color: #6c8d7d;
  font-size: 9px;
  font-style: normal;
  font-weight: 700;
  text-align: right;
}

.macro-row-head em.over {
  color: #c27b39;
}

.macro-track {
  height: 5px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(15, 169, 122, 0.08);
}

.macro-track span {
  display: block;
  height: 100%;
  border-radius: inherit;
  box-shadow: 0 1px 4px rgba(15, 169, 122, 0.16);
  transition: width 0.55s cubic-bezier(0.22, 0.8, 0.3, 1);
}

.empty-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
  padding: 9px 10px;
  border: 1px dashed rgba(15, 169, 122, 0.25);
  border-radius: 12px;
  background: rgba(240, 253, 247, 0.7);
}

.empty-banner div {
  display: grid;
  gap: 1px;
}

.empty-banner strong {
  color: #2f6b53;
  font-size: 10.5px;
}

.empty-banner span {
  color: #87a195;
  font-size: 9px;
}

.empty-banner button {
  padding: 6px 9px;
  border: 1px solid rgba(15, 169, 122, 0.2);
  border-radius: 9px;
  background: #fff;
  color: #0c8d66;
  font-size: 9.5px;
  font-weight: 700;
  cursor: pointer;
}

.board-footnote {
  margin: 7px 0 0;
  color: #9aaea3;
  font-size: 8.5px;
  line-height: 1.45;
  text-align: center;
}

.meal-panel {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
  min-height: 0;
}

.meal-panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  min-height: 16px;
  padding: 0 2px;
  flex: 0 0 auto;
}

.meal-panel-head span {
  color: #315d4a;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.meal-panel-head small {
  color: #748f82;
  font-size: 8.5px;
  line-height: 1.35;
  text-align: right;
}

.meal-panel-head small b {
  color: #0d8b67;
  font-size: 9.5px;
}

.meal-card {
  position: relative;
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  justify-content: space-between;
  gap: 5px;
  min-height: 104px;
  padding: 9px 11px 10px;
  border: 1px solid rgba(15, 169, 122, 0.12);
  border-radius: 14px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.92), rgba(246, 255, 250, 0.78));
  box-shadow: 0 5px 14px rgba(10, 108, 78, 0.04);
  cursor: pointer;
  transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}

.meal-card:hover,
.meal-card:focus-visible {
  outline: none;
  transform: translateY(-2px);
  border-color: rgba(15, 169, 122, 0.3);
  box-shadow: 0 10px 22px rgba(10, 108, 78, 0.09);
}

.meal-card.is-empty {
  border-style: dashed;
  background: rgba(250, 255, 252, 0.62);
}

.meal-card-top {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.meal-icon {
  display: grid;
  place-items: center;
  flex: 0 0 29px;
  width: 29px;
  height: 29px;
  border-radius: 10px;
  background: linear-gradient(145deg, #f0fdf7, #ddf7eb);
  font-size: 15px;
}

.meal-name {
  display: grid;
  min-width: 0;
}

.meal-name strong {
  color: #254f3d;
  font-size: 11.5px;
  font-weight: 800;
}

.meal-name small {
  color: #93a89d;
  font-size: 8px;
}

.meal-calories {
  display: grid;
  justify-items: end;
  margin-left: auto;
  line-height: 1.05;
}

.meal-calories b {
  color: #17684e;
  font-size: 17px;
  font-weight: 850;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.03em;
}

.meal-calories span {
  color: #8ca399;
  font-size: 7.5px;
}

.meal-dish {
  margin: 0;
  overflow: hidden;
  color: #365b4b;
  font-size: 10.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meal-ingredients {
  margin: 0;
  overflow: hidden;
  color: #8aa096;
  font-size: 8.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meal-ingredients span {
  margin-right: 3px;
  color: #6f8d7f;
  font-weight: 700;
}

.meal-card-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-width: 0;
  margin-top: auto;
  padding-top: 2px;
}

.meal-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 3px;
  min-width: 0;
}

.meal-tag {
  padding: 2px 5px;
  border-radius: 999px;
  font-size: 7.5px;
  font-weight: 650;
  line-height: 1.25;
  white-space: nowrap;
}

.meal-tag.is-salt {
  color: #2b7a5d;
  background: #e8f8f0;
}

.meal-tag.is-sugar {
  color: #a26e27;
  background: #fbf1dd;
}

.meal-tag.is-purine {
  color: #4b7394;
  background: #eaf3fa;
}

.meal-tag.is-fat {
  color: #a95e50;
  background: #fceee9;
}

.meal-tag.is-protein {
  color: #55733a;
  background: #eef7e6;
}

.meal-tag.is-balanced,
.meal-tag.is-muted {
  color: #758d81;
  background: #f0f6f3;
}

.meal-kitchen {
  flex: 0 0 auto;
  padding: 3px 6px;
  border: 1px solid rgba(15, 169, 122, 0.16);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.8);
  color: #47836a;
  font-size: 7.5px;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.2s ease, border-color 0.2s ease;
}

.meal-kitchen:hover {
  border-color: rgba(15, 169, 122, 0.35);
  background: #fff;
}

.snack-card {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  min-width: 0;
  padding: 8px 10px;
  border: 1px dashed rgba(196, 143, 58, 0.32);
  border-radius: 12px;
  background: linear-gradient(135deg, rgba(255, 250, 238, 0.92), rgba(255, 255, 255, 0.8));
}

.snack-icon {
  display: grid;
  place-items: center;
  flex: 0 0 25px;
  width: 25px;
  height: 25px;
  border-radius: 8px;
  background: #fff4de;
  font-size: 13px;
}

.snack-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.snack-copy strong {
  color: #6f5427;
  font-size: 10.5px;
  font-weight: 800;
  white-space: nowrap;
}

.snack-copy small {
  overflow: hidden;
  color: #8d7b5f;
  font-size: 8.5px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.snack-counted {
  margin-left: auto;
  color: #a07c43;
  font-size: 8px;
  font-weight: 650;
  line-height: 1.3;
  text-align: right;
  white-space: nowrap;
}

@media (max-width: 1180px) {
  .meal-board-head {
    flex-direction: column;
  }

  .board-actions {
    width: 100%;
    justify-content: flex-start;
  }
}

@media (max-width: 900px) {
  .meal-board-body {
    grid-template-columns: minmax(210px, 0.9fr) minmax(240px, 1.1fr);
    gap: 12px;
  }

  .ring-figure {
    width: min(100%, 246px);
  }
}

@media (max-width: 760px) {
  .meal-board {
    padding: 16px;
  }

  .meal-board-head {
    gap: 10px;
  }

  .board-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 6px;
  }

  .board-ghost,
  .board-cta {
    width: 100%;
    justify-content: center;
  }

  .board-ghost {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 11px;
  }

  .meal-board-body {
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
  }

  .ring-figure {
    width: min(100%, 270px);
    transform: none;
  }

  .macro-progress {
    margin-top: 9px;
  }

  .meal-panel {
    gap: 7px;
  }

  .meal-card {
    min-height: 112px;
    padding: 10px 12px;
  }

  .meal-dish {
    font-size: 11px;
  }

  .meal-tag {
    font-size: 8px;
  }

  .meal-kitchen {
    font-size: 8px;
  }
}

@media (max-width: 380px) {
  .structure-legend {
    grid-template-columns: minmax(0, 1fr);
  }

  .ring-center strong {
    font-size: 28px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ring-figure {
    transform: none;
  }

  .meal-card,
  .board-cta,
  .board-ghost {
    transition: none;
  }
}

/* C 端暖杏主题：今日餐盘改为奶油白玻璃 + 杏橙/靛蓝 */
.meal-board {
  background:
    radial-gradient(circle at 8% 0%, rgba(255, 196, 160, 0.16), transparent 34%),
    radial-gradient(circle at 100% 100%, rgba(246, 196, 106, 0.12), transparent 38%),
    linear-gradient(145deg, rgba(255, 255, 255, 0.95), rgba(255, 247, 239, 0.9));
}

.board-kicker {
  border-color: rgba(255, 138, 91, 0.18);
  color: #b8451f;
  background: #fff0e6;
}

.meal-board-title h3 {
  color: #2b1d16;
}

.meal-board-title p {
  color: #8a7062;
}

.board-ghost {
  border-color: rgba(255, 138, 91, 0.2);
  color: #8a7062;
  background: rgba(255, 255, 255, 0.76);
}

.board-ghost:hover {
  border-color: rgba(255, 122, 69, 0.4);
}

.board-ghost b {
  color: #b8451f;
}

.board-cta {
  color: #ffffff;
  background: linear-gradient(135deg, #ff7a45, #f2542d);
  box-shadow: 0 8px 18px rgba(242, 84, 45, 0.24);
}

.board-cta:hover:not(:disabled) {
  box-shadow: 0 12px 24px rgba(242, 84, 45, 0.3);
}

.ring-figure {
  filter: drop-shadow(0 16px 22px rgba(150, 70, 35, 0.12));
}

.ring-center-label {
  color: #9a8175;
}

.ring-center strong {
  color: #3e2a20;
}

.ring-center strong em {
  color: #b8451f;
}

.ring-center p {
  border-color: rgba(255, 138, 91, 0.16);
  color: #7a5a49;
  background: #fff4ec;
}

.ring-center p b {
  color: #b8451f;
}

.ring-center small,
.ring-center.is-empty p,
.ring-center.is-empty .ring-center-label {
  color: #9a8175;
}

.ring-empty-number {
  color: #c0a89b !important;
}

.metric-head span {
  color: #5c4337;
}

.metric-head em {
  color: #b8451f;
  background: #fff0e6;
}

.legend-item {
  color: #8a7062;
  background: rgba(255, 255, 255, 0.6);
}

.legend-item:hover,
.legend-item.active {
  border-color: rgba(255, 122, 69, 0.28);
}

.legend-item i {
  box-shadow: 0 0 0 3px rgba(255, 138, 91, 0.08);
}

.legend-item b {
  color: #5c4337;
}

.legend-item em {
  color: #9a8175;
}

.macro-progress {
  border-color: rgba(255, 138, 91, 0.14);
  background: rgba(255, 255, 255, 0.62);
}

.macro-name {
  color: #7a5a49;
}

.macro-row-head b {
  color: #5c4337;
}

.macro-row-head b small,
.macro-row-head em {
  color: #9a8175;
}

.macro-track {
  background: rgba(255, 138, 91, 0.1);
}

.macro-track span {
  box-shadow: 0 1px 4px rgba(255, 122, 69, 0.16);
}

.empty-banner {
  border-color: rgba(255, 138, 91, 0.3);
  background: rgba(255, 248, 242, 0.8);
}

.empty-banner strong {
  color: #7a5a49;
}

.empty-banner span {
  color: #9a8175;
}

.empty-banner button {
  border-color: rgba(255, 122, 69, 0.28);
  color: #b8451f;
}

.board-footnote {
  color: #b09a8d;
}

.meal-panel-head span {
  color: #5c4337;
}

.meal-panel-head small {
  color: #9a8175;
}

.meal-panel-head small b {
  color: #b8451f;
}

.meal-card {
  border-color: rgba(255, 138, 91, 0.16);
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.94), rgba(255, 247, 240, 0.82));
  box-shadow: 0 5px 14px rgba(150, 70, 35, 0.05);
}

.meal-card:hover,
.meal-card:focus-visible {
  border-color: rgba(255, 122, 69, 0.34);
  box-shadow: 0 10px 22px rgba(150, 70, 35, 0.1);
}

.meal-card.is-empty {
  background: rgba(255, 250, 246, 0.7);
}

.meal-icon {
  background: linear-gradient(145deg, #fff2e7, #ffe3d2);
}

.meal-name strong {
  color: #3e2a20;
}

.meal-name small,
.meal-calories span {
  color: #9a8175;
}

.meal-calories b {
  color: #b8451f;
}

.meal-dish {
  color: #5c4337;
}

.meal-ingredients,
.meal-ingredients span {
  color: #9a8175;
}

.meal-tag.is-salt {
  color: #a16207;
  background: #fff7e6;
}

.meal-tag.is-sugar {
  color: #a16207;
  background: #fff7e6;
}

.meal-tag.is-purine {
  color: #4338ca;
  background: #eef0ff;
}

.meal-tag.is-fat {
  color: #b91c1c;
  background: #fff0ee;
}

.meal-tag.is-protein {
  color: #b8451f;
  background: #fff0e6;
}

.meal-tag.is-balanced,
.meal-tag.is-muted {
  color: #8a7062;
  background: #f7f0ea;
}

.meal-kitchen {
  border-color: rgba(255, 138, 91, 0.2);
  color: #b8451f;
  background: rgba(255, 255, 255, 0.84);
}

.meal-kitchen:hover {
  border-color: rgba(255, 122, 69, 0.4);
  background: #fff4ec;
}
</style>
