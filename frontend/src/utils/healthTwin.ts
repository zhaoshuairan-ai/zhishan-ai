export type HealthRegionKey = 'cardiovascular' | 'metabolic' | 'joints' | 'stomach' | 'immune'
export type HealthTone = 'good' | 'warning' | 'danger' | 'info'

export interface HealthRegionInfo {
  key: HealthRegionKey
  label: string
  icon: string
  color: string
  advice: string
  riskLabel: string
}

export interface HealthWeatherInput {
  city?: string
  temperature?: number | string | null
  description?: string
  condition?: string
  severe?: boolean
}

export interface HealthInventoryInput {
  total?: number
  expiring?: number
  expired?: number
  urgent?: string[]
}

export interface HealthTwinInput {
  conditions?: string[]
  goals?: string[]
  allergies?: string[]
  notes?: string
  weather?: HealthWeatherInput | null
  inventory?: HealthInventoryInput | null
  todayCalories?: number
}

export interface HealthDimension {
  label: string
  value: number
  tone: HealthTone
}

export interface HealthRadarAxis {
  label: string
  value: number
}

export interface HealthRatios {
  carbs: number
  protein: number
  fat: number
  veggie: number
  fiber: number
}

export interface HealthRiskItem {
  key: string
  region: HealthRegionKey
  label: string
  detail: string
  level: '高' | '中' | '低' | '拦截'
  tone: HealthTone
  bar: number
}

export interface HealthTrendPoint {
  label: string
  score: number
  calories: number
  sodium: number
  sugar: number
  today: boolean
}

export interface HealthTrend {
  points: HealthTrendPoint[]
  avgScore: number
  todayCalories: number
  todayHasRecord: boolean
}

export interface HealthTwinModel {
  active: Record<HealthRegionKey, boolean>
  allergyNames: string[]
  conditionLabels: string[]
  goalLabels: string[]
  riskLabels: string[]
  score: number
  scoreLabel: string
  scoreTone: HealthTone
  dimensions: HealthDimension[]
  radar: HealthRadarAxis[]
  ratios: HealthRatios
  risks: HealthRiskItem[]
  insights: string[]
  tags: string[]
  /** 由病症/目标推导出的膳食标签，界面上单独标注「AI推导」。 */
  derivedTags: string[]
  trend: HealthTrend
}

export const HEALTH_REGIONS: Record<HealthRegionKey, HealthRegionInfo> = {
  cardiovascular: {
    key: 'cardiovascular',
    label: '心血管',
    icon: '♥',
    color: '#ffad5e',
    advice: '高血压 / 高血脂：少盐、控饱和脂肪，优先清蒸、炖煮，少油炸、腌制和肥肉。',
    riskLabel: '少盐 · 少饱和脂肪',
  },
  metabolic: {
    key: 'metabolic',
    label: '代谢核心',
    icon: '◉',
    color: '#ffc857',
    advice: '糖尿病 / 控糖：控制添加糖与精制主食，增加全谷物、豆类和绿叶蔬菜，规律进餐。',
    riskLabel: '控糖 · 高纤维',
  },
  joints: {
    key: 'joints',
    label: '关节',
    icon: '✦',
    color: '#f0a24a',
    advice: '痛风 / 高尿酸：低嘌呤，少浓汤、海鲜、动物内脏和酒精，保证日常饮水。',
    riskLabel: '低嘌呤 · 少浓汤',
  },
  stomach: {
    key: 'stomach',
    label: '胃部',
    icon: '◌',
    color: '#ff9a4d',
    advice: '胃炎 / 胃病：温和易消化，少辛辣、过冷、浓茶咖啡，少量多餐，晚餐不宜过饱。',
    riskLabel: '温和易消化 · 少辛辣',
  },
  immune: {
    key: 'immune',
    label: '免疫护盾',
    icon: '⬡',
    color: '#ff7d7d',
    advice: '过敏原拦截：勾选过敏原后，核对配料表并生熟厨具分开，防止交叉污染。',
    riskLabel: '未设置过敏原',
  },
}

export const HEALTH_REGION_KEYS: HealthRegionKey[] = [
  'cardiovascular',
  'metabolic',
  'joints',
  'stomach',
  'immune',
]

const CONDITION_LABELS: Record<string, string> = {
  hypertension: '高血压',
  diabetes: '糖尿病',
  hyperlipidemia: '高血脂',
  gout: '痛风/高尿酸',
  kidney: '肾功能不全',
  pregnancy: '孕期',
  lactation: '哺乳期',
  vegetarian: '素食',
  gastritis: '胃炎/胃病',
}

const GOAL_LABELS: Record<string, string> = {
  weight_loss: '减脂',
  low_sodium: '控盐',
  low_sugar: '控糖',
  high_protein: '高蛋白',
  balanced: '均衡饮食',
}

const ALLERGY_LABELS: Record<string, string> = {
  peanut: '花生',
  peanuts: '花生',
  'tree nut': '坚果',
  'tree nuts': '坚果',
  nut: '坚果',
  nuts: '坚果',
  almond: '坚果',
  almonds: '坚果',
  cashew: '坚果',
  cashews: '坚果',
  walnut: '坚果',
  walnuts: '坚果',
  seafood: '海鲜',
  fish: '鱼',
  // 虾、蟹、贝类在画像页统一归入“海鲜”拦截，避免护盾上出现与左侧不一致的细项。
  shrimp: '海鲜',
  prawn: '海鲜',
  crab: '海鲜',
  shellfish: '海鲜',
  oyster: '海鲜',
  squid: '海鲜',
  octopus: '海鲜',
  milk: '牛奶',
  dairy: '乳制品',
  lactose: '乳糖',
  egg: '鸡蛋',
  eggs: '鸡蛋',
  soy: '大豆',
  soya: '大豆',
  soybean: '大豆',
  gluten: '麸质',
  wheat: '小麦',
}

function textOf(value: unknown): string {
  return String(value ?? '').trim()
}

export function conditionLabel(item: string): string {
  const raw = textOf(item)
  return CONDITION_LABELS[raw] || raw
}

export function goalLabel(item: string): string {
  const raw = textOf(item)
  return GOAL_LABELS[raw] || raw
}

export function allergyLabel(item: string): string {
  const raw = textOf(item)
  return ALLERGY_LABELS[raw] || ALLERGY_LABELS[raw.toLowerCase()] || raw
}

function listOf(value: string[] | undefined | null): string[] {
  return (value || []).map(textOf).filter(Boolean)
}

function hasCondition(conditions: string[], code: string, label: string): boolean {
  const normalizedCode = code.toLowerCase()
  return conditions.some((item) => {
    const raw = textOf(item)
    return raw.toLowerCase() === normalizedCode || raw === label || conditionLabel(raw) === label
  })
}

function hasGoal(goals: string[], code: string, label: string): boolean {
  const normalizedCode = code.toLowerCase()
  return goals.some((item) => {
    const raw = textOf(item)
    return raw.toLowerCase() === normalizedCode || raw === label || goalLabel(raw) === label
  })
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function unique<T>(items: T[]): T[] {
  return [...new Set(items)]
}

export function getActiveRegions(input: HealthTwinInput): Record<HealthRegionKey, boolean> {
  const conditions = listOf(input.conditions)
  const goals = listOf(input.goals)
  const allergies = listOf(input.allergies)
  return {
    cardiovascular:
      hasCondition(conditions, 'hypertension', '高血压') ||
      hasCondition(conditions, 'hyperlipidemia', '高血脂'),
    metabolic:
      hasCondition(conditions, 'diabetes', '糖尿病') ||
      hasGoal(goals, 'low_sugar', '控糖'),
    joints: hasCondition(conditions, 'gout', '痛风/高尿酸'),
    stomach: hasCondition(conditions, 'gastritis', '胃炎/胃病'),
    immune: allergies.length > 0,
  }
}

function buildRatios(goals: string[], conditions: string[], allergies: string[]): HealthRatios {
  // 从均衡基线出发，把每个目标/病症/过敏原都作为可叠加的微调，
  // 这样任意一项勾选都会真实改变营养结构环，而不是只按优先级取一个目标。
  const values: HealthRatios = { carbs: 40, protein: 22, fat: 15, veggie: 17, fiber: 6 }
  const add = (delta: HealthRatios) => {
    values.carbs += delta.carbs
    values.protein += delta.protein
    values.fat += delta.fat
    values.veggie += delta.veggie
    values.fiber += delta.fiber
  }

  if (hasGoal(goals, 'high_protein', '高蛋白')) {
    add({ carbs: -4, protein: 8, fat: -1, veggie: -2, fiber: -1 })
  }
  if (hasGoal(goals, 'low_sugar', '控糖')) {
    add({ carbs: -6, protein: 3, fat: 1, veggie: 2, fiber: 0 })
  }
  if (hasGoal(goals, 'weight_loss', '减脂')) {
    add({ carbs: -5, protein: 4, fat: -1, veggie: 1, fiber: 1 })
  }
  if (hasGoal(goals, 'balanced', '均衡饮食')) {
    add({ carbs: -2, protein: -2, fat: 1, veggie: 2, fiber: 1 })
  }
  if (hasGoal(goals, 'low_sodium', '控盐')) {
    add({ carbs: -2, protein: 0, fat: 0, veggie: 1, fiber: 1 })
  }

  if (hasCondition(conditions, 'hypertension', '高血压')) {
    add({ carbs: -1, protein: 0, fat: 0, veggie: 1, fiber: 0 })
  }
  if (hasCondition(conditions, 'hyperlipidemia', '高血脂')) {
    add({ carbs: -1, protein: 0, fat: -1, veggie: 1, fiber: 1 })
  }
  if (hasCondition(conditions, 'diabetes', '糖尿病')) {
    add({ carbs: -4, protein: 1, fat: 0, veggie: 2, fiber: 1 })
  }
  if (hasCondition(conditions, 'gout', '痛风/高尿酸')) {
    add({ carbs: 1, protein: -1, fat: 0, veggie: 0, fiber: 0 })
  }
  if (hasCondition(conditions, 'kidney', '肾功能不全')) {
    add({ carbs: 1, protein: -1, fat: 0, veggie: 0, fiber: 0 })
  }
  if (
    hasCondition(conditions, 'pregnancy', '孕期') ||
    hasCondition(conditions, 'lactation', '哺乳期')
  ) {
    add({ carbs: -1, protein: 2, fat: 1, veggie: -1, fiber: -1 })
  }
  if (hasCondition(conditions, 'vegetarian', '素食')) {
    add({ carbs: 2, protein: -2, fat: 0, veggie: 1, fiber: -1 })
  }
  if (hasCondition(conditions, 'gastritis', '胃炎/胃病')) {
    add({ carbs: 1, protein: 0, fat: -1, veggie: 0, fiber: 0 })
  }
  if (allergies.length) {
    const excluded = Math.min(allergies.length, 3)
    add({ carbs: 0, protein: -excluded, fat: 0, veggie: excluded, fiber: 0 })
  }

  // 保持 5 项合计 100%，并给圆环留出可读的最小比例。
  const clamped: HealthRatios = {
    carbs: clamp(values.carbs, 8, 60),
    protein: clamp(values.protein, 8, 60),
    fat: clamp(values.fat, 8, 50),
    veggie: clamp(values.veggie, 8, 60),
    fiber: clamp(values.fiber, 4, 40),
  }
  const rounded: HealthRatios = {
    carbs: Math.round(clamped.carbs),
    protein: Math.round(clamped.protein),
    fat: Math.round(clamped.fat),
    veggie: Math.round(clamped.veggie),
    fiber: Math.round(clamped.fiber),
  }
  const remainder = 100 - (rounded.carbs + rounded.protein + rounded.fat + rounded.veggie + rounded.fiber)
  rounded.carbs = Math.max(8, rounded.carbs + remainder)
  return rounded
}

function buildTrend(score: number, input: HealthTwinInput): HealthTrend {
  const goals = listOf(input.goals)
  const conditions = listOf(input.conditions)
  const todayCaloriesRaw = Number(input.todayCalories || 0)
  const todayHasRecord = Number.isFinite(todayCaloriesRaw) && todayCaloriesRaw > 0
  const now = new Date()
  const scoreOffsets = [-8, -5, -3, -1, 1, 2, 0]
  const calorieOffsets = [80, -60, 110, -30, 70, 35, 0]
  const sodiumOffsets = [120, -80, 150, -30, 70, 20, 0]
  const sugarOffsets = [5, -3, 6, 1, 4, 2, 0]
  const sugarGoal = hasGoal(goals, 'low_sugar', '控糖')
  const saltGoal = hasGoal(goals, 'low_sodium', '控盐')
  const points: HealthTrendPoint[] = []

  for (let index = 0; index < 7; index += 1) {
    const date = new Date(now)
    date.setDate(now.getDate() - (6 - index))
    const simulatedScore = clamp(Math.round(score + scoreOffsets[index]), 40, 99)
    const simulatedCalories = Math.max(
      1200,
      Math.round(1780 + calorieOffsets[index] - (hasGoal(goals, 'weight_loss', '减脂') ? 120 : 0)),
    )
    const simulatedSodium = Math.max(
      900,
      Math.round(
        1560 +
          sodiumOffsets[index] +
          (hasCondition(conditions, 'hypertension', '高血压') ? 230 : 0) -
          (saltGoal ? 260 : 0),
      ),
    )
    const simulatedSugar = Math.max(
      12,
      Math.round(
        30 +
          sugarOffsets[index] +
          (hasCondition(conditions, 'diabetes', '糖尿病') ? 8 : 0) -
          (sugarGoal ? 8 : 0),
      ),
    )
    points.push({
      label: `${date.getMonth() + 1}/${date.getDate()}`,
      score: index === 6 ? score : simulatedScore,
      calories: index === 6 && todayHasRecord ? Math.round(todayCaloriesRaw) : simulatedCalories,
      sodium: simulatedSodium,
      sugar: simulatedSugar,
      today: index === 6,
    })
  }

  return {
    points,
    avgScore: Math.round(points.reduce((total, point) => total + point.score, 0) / points.length),
    todayCalories: points[6]?.calories || 0,
    todayHasRecord,
  }
}

export function buildHealthTwinModel(input: HealthTwinInput): HealthTwinModel {
  const conditions = listOf(input.conditions)
  const goals = listOf(input.goals)
  const allergies = listOf(input.allergies)
  const active = getActiveRegions(input)
  const allergyNames = unique(allergies.map(allergyLabel))
  const conditionLabels = unique(conditions.map(conditionLabel))
  const goalLabels = unique(goals.map(goalLabel))

  const hypertension = hasCondition(conditions, 'hypertension', '高血压')
  const diabetes = hasCondition(conditions, 'diabetes', '糖尿病')
  const hyperlipidemia = hasCondition(conditions, 'hyperlipidemia', '高血脂')
  const gout = hasCondition(conditions, 'gout', '痛风/高尿酸')
  const gastritis = hasCondition(conditions, 'gastritis', '胃炎/胃病')
  const kidney = hasCondition(conditions, 'kidney', '肾功能不全')
  const pregnancy = hasCondition(conditions, 'pregnancy', '孕期') || hasCondition(conditions, 'lactation', '哺乳期')
  const vegetarian = hasCondition(conditions, 'vegetarian', '素食')
  const lowSodium = hasGoal(goals, 'low_sodium', '控盐')
  const lowSugar = hasGoal(goals, 'low_sugar', '控糖')
  const weightLoss = hasGoal(goals, 'weight_loss', '减脂')
  const highProtein = hasGoal(goals, 'high_protein', '高蛋白')
  const balanced = hasGoal(goals, 'balanced', '均衡饮食')

  const riskLabels: string[] = []
  if (active.cardiovascular) riskLabels.push('心血管 · 少盐少脂')
  if (active.metabolic) riskLabels.push('代谢 · 控糖高纤维')
  if (active.joints) riskLabels.push('关节 · 低嘌呤')
  if (active.stomach) riskLabels.push('胃部 · 温和易消化')
  if (active.immune) riskLabels.push(`免疫 · ${allergyNames.join('/') || '过敏原拦截'}`)

  let score = 94
  for (const code of conditions) {
    const lower = textOf(code).toLowerCase()
    if (lower === 'hypertension' || lower === '高血压') score -= 4
    else if (lower === 'diabetes' || lower === '糖尿病') score -= 5
    else if (lower === 'hyperlipidemia' || lower === '高血脂') score -= 4
    else if (lower === 'gout' || lower === '痛风' || lower === '痛风/高尿酸') score -= 4
    else if (lower === 'gastritis' || lower === '胃炎' || lower === '胃炎/胃病') score -= 4
    else if (lower === 'kidney' || lower === '肾功能不全') score -= 6
    else if (lower === 'pregnancy' || lower === 'lactation' || lower === '孕期' || lower === '哺乳期') score -= 2
  }
  if (lowSodium) score += 2
  if (lowSugar) score += 2
  if (balanced) score += 2
  if (highProtein) score += 1
  if (weightLoss) score += 1
  score -= Math.min(3, allergies.length)
  score = clamp(Math.round(score), 42, 99)

  const scoreLabel =
    score >= 85 ? '膳食健康优秀' : score >= 75 ? '膳食健康良好' : score >= 60 ? '膳食健康中等' : '需要重点关注'
  const scoreTone: HealthTone = score >= 85 ? 'good' : score >= 75 ? 'info' : score >= 60 ? 'warning' : 'danger'

  const structure = clamp(
    72 + (balanced ? 10 : 0) + (highProtein ? 8 : 0) + (lowSugar ? 4 : 0) + (lowSodium ? 4 : 0) + (weightLoss ? 4 : 0) - (pregnancy ? 2 : 0),
    50,
    98,
  )
  const saltSugar = clamp(
    78 + (lowSodium ? 9 : 0) + (lowSugar ? 9 : 0) + (balanced ? 2 : 0) - (hypertension ? 8 : 0) - (diabetes ? 8 : 0) - (kidney ? 4 : 0),
    42,
    98,
  )
  const cardio = clamp(
    80 + (lowSodium ? 8 : 0) + (weightLoss ? 4 : 0) + (balanced ? 4 : 0) - (hypertension ? 10 : 0) - (hyperlipidemia ? 10 : 0) - (diabetes ? 3 : 0) - (gout ? 2 : 0),
    42,
    98,
  )
  const lifestyle = clamp(
    76 + (balanced ? 8 : 0) + (weightLoss ? 6 : 0) + (highProtein ? 3 : 0) + (lowSodium ? 2 : 0) + (lowSugar ? 2 : 0) - (gastritis ? 4 : 0) - (pregnancy ? 2 : 0) - (kidney ? 4 : 0),
    42,
    98,
  )

  const dimensions: HealthDimension[] = [
    { label: '膳食结构', value: structure, tone: structure >= 85 ? 'good' : structure >= 70 ? 'info' : 'warning' },
    { label: lowSugar || diabetes ? '控糖控盐' : '控盐控油', value: saltSugar, tone: saltSugar >= 85 ? 'good' : saltSugar >= 70 ? 'info' : 'warning' },
    { label: '心血管友好', value: cardio, tone: cardio >= 85 ? 'good' : cardio >= 70 ? 'info' : 'warning' },
    { label: '生活方式', value: lifestyle, tone: lifestyle >= 85 ? 'good' : lifestyle >= 70 ? 'info' : 'warning' },
  ]

  const nutrition = clamp(
    82 + (highProtein ? 7 : 0) + (balanced ? 4 : 0) - (vegetarian ? 2 : 0) - (kidney ? 4 : 0) - (allergies.length ? 2 : 0),
    50,
    98,
  )
  const interception = clamp(
    70 + (allergies.length ? 8 : 0) + (conditions.length ? 6 : 0) + (lowSodium || lowSugar ? 4 : 0) + (input.notes ? 2 : 0),
    60,
    98,
  )
  const adherence = clamp(
    66 + goals.length * 5 + (input.notes ? 5 : 0) + (conditions.length ? 4 : 0),
    58,
    98,
  )

  const radar: HealthRadarAxis[] = [
    { label: '膳食均衡', value: structure },
    { label: '代谢控制', value: saltSugar },
    { label: '心血管友好', value: cardio },
    { label: '营养状况', value: nutrition },
    { label: '风险拦截', value: interception },
    { label: '依从性', value: adherence },
  ]

  const risks: HealthRiskItem[] = []
  if (hypertension) {
    risks.push({
      key: 'hypertension',
      region: 'cardiovascular',
      label: '高血压 · 少盐',
      detail: lowSodium ? '已设置控盐目标，继续少盐少油、少喝菜汤。' : '建议增加控盐目标，少放酱油、蚝油和腌制品。',
      level: lowSodium ? '中' : '高',
      tone: lowSodium ? 'warning' : 'danger',
      bar: lowSodium ? 68 : 86,
    })
  }
  if (hyperlipidemia) {
    risks.push({
      key: 'hyperlipidemia',
      region: 'cardiovascular',
      label: '高血脂 · 控饱和脂肪',
      detail: weightLoss ? '减脂目标有助于控制总能量，继续少油炸肥肉。' : '建议减少肥肉、油炸和奶油点心，增加蔬菜和全谷物。',
      level: weightLoss ? '中' : '高',
      tone: weightLoss ? 'warning' : 'danger',
      bar: weightLoss ? 66 : 82,
    })
  }
  if (diabetes) {
    risks.push({
      key: 'diabetes',
      region: 'metabolic',
      label: '糖尿病 · 控糖',
      detail: lowSugar ? '已设置控糖目标，主食粗细搭配，先吃菜和蛋白质。' : '建议增加控糖目标，少含糖饮料和精制主食。',
      level: lowSugar ? '中' : '高',
      tone: lowSugar ? 'warning' : 'danger',
      bar: lowSugar ? 70 : 88,
    })
  }
  if (gout) {
    risks.push({
      key: 'gout',
      region: 'joints',
      label: '痛风/高尿酸 · 低嘌呤',
      detail: '少喝浓汤，肉类先焯水，避开海鲜、动物内脏和酒精，保证饮水。',
      level: '中',
      tone: 'warning',
      bar: 74,
    })
  }
  if (gastritis) {
    risks.push({
      key: 'gastritis',
      region: 'stomach',
      label: '胃炎/胃病 · 温和饮食',
      detail: '少辛辣、过冷、浓茶咖啡，少量多餐，晚餐不宜过饱。',
      level: '中',
      tone: 'warning',
      bar: 64,
    })
  }
  if (kidney) {
    risks.push({
      key: 'kidney',
      region: 'metabolic',
      label: '肾功能不全 · 遵医嘱',
      detail: '蛋白质、钾、磷摄入需遵医嘱，不要自行高蛋白或大量蔬果汁。',
      level: '高',
      tone: 'danger',
      bar: 90,
    })
  }
  if (pregnancy) {
    risks.push({
      key: 'pregnancy',
      region: 'immune',
      label: '孕期/哺乳期 · 食安优先',
      detail: '食物充分加热，避免酒精、生食和未巴氏杀菌乳制品。',
      level: '中',
      tone: 'warning',
      bar: 60,
    })
  }
  if (vegetarian) {
    risks.push({
      key: 'vegetarian',
      region: 'metabolic',
      label: '素食 · 优质蛋白',
      detail: '豆制品、蛋奶搭配，注意铁、钙和维生素 B12 的补充。',
      level: '低',
      tone: 'info',
      bar: 42,
    })
  }
  if (allergies.length) {
    risks.push({
      key: 'allergy',
      region: 'immune',
      label: `过敏原拦截 · ${allergyNames.join(' / ')}`,
      detail: '购买前核对配料表，生熟厨具分开，避免交叉污染。',
      level: '拦截',
      tone: 'danger',
      bar: 94,
    })
  }

  // 标签区只展示用户真正勾选的约束 + 明确的过敏忌口；低嘌呤/高纤维属于
  // AI 根据画像推导出的膳食策略，单独放进 derivedTags 并标注「AI推导」，
  // 不能把未勾选的“控糖”混进约束摘要。
  const tags = unique([
    ...conditionLabels,
    ...goalLabels,
    ...allergyNames.map((name) => (name.endsWith('过敏') ? name : `${name}过敏`)),
  ])
  const derivedTags = unique([
    ...(lowSugar || weightLoss || balanced ? ['高纤维'] : []),
    ...(gout ? ['低嘌呤'] : []),
  ]).filter((tag) => !tags.includes(tag))

  const insights: string[] = []
  const pushInsight = (text: string) => {
    const clean = textOf(text)
    if (clean && !insights.includes(clean)) insights.push(clean)
  }

  // 先给出与勾选画像直接相关的可执行建议，保证底部洞察不是只报天气/库存。
  if (hypertension) {
    pushInsight('高血压：每日盐不超过 5g，少酱油、蚝油和腌制食品，汤菜尽量少喝汤。')
  } else if (lowSodium) {
    pushInsight('控盐：用醋、柠檬、香草提味，出锅前再放盐，少吃腌制和加工食品。')
  }
  if (hyperlipidemia) {
    pushInsight('高血脂：少吃肥肉、油炸和动物内脏，优先清蒸、炖煮和深海鱼。')
  }
  if (diabetes) {
    pushInsight('糖尿病：主食粗细搭配，先吃蔬菜和蛋白质，少喝含糖饮料。')
  } else if (lowSugar) {
    pushInsight('控糖：主食粗细搭配，先吃蔬菜和蛋白质，少喝含糖饮料。')
  }
  if (gout) {
    pushInsight('痛风/高尿酸：少喝浓汤，肉类先焯水，避开海鲜、动物内脏和酒精。')
  }
  if (gastritis) {
    pushInsight('胃炎/胃病：少辛辣、过冷、浓茶咖啡，少量多餐，晚餐七分饱。')
  }
  if (kidney) {
    pushInsight('肾功能不全：蛋白质、钾、磷摄入先咨询医生，不要自行高蛋白。')
  }
  if (pregnancy) {
    pushInsight('孕期/哺乳期：食物充分加热，避免酒精、生食和未巴氏杀菌乳制品。')
  }
  if (vegetarian) {
    pushInsight('素食：豆制品、蛋奶搭配，注意铁、钙和维生素 B12 的补充。')
  }
  if (allergies.length) {
    pushInsight(`过敏原拦截：避开${allergyNames.join('、')}及相应制品，买酱料先看配料表。`)
  }
  if (weightLoss) {
    pushInsight('减脂：每餐一拳头主食、一掌心优质蛋白、两拳蔬菜，优先蒸煮，少油炸。')
  }
  if (highProtein) {
    pushInsight('高蛋白：鱼禽蛋奶豆分散到三餐，搭配蔬菜，避免集中一餐。')
  }
  if (balanced) {
    pushInsight('均衡饮食：主食、蛋白质和蔬菜比例稳定，少精制糖和油炸。')
  }

  // 再补充天气与库存，最多展示 3 条，确保底部始终是可执行建议。
  const weather = input.weather || {}
  const weatherText = `${textOf(weather.description)} ${textOf(weather.condition)}`
  const temperature = Number(weather.temperature)
  const weatherParts: string[] = []
  if (/(雨|雪|寒|冷|大风|降温)/.test(weatherText) || (Number.isFinite(temperature) && temperature <= 10)) {
    weatherParts.push('天气偏冷或有雨，优先温热易消化，少生冷')
  }
  if (weather.severe) {
    weatherParts.push('有天气预警，减少外出采购，优先用家里现有食材')
  }
  if (weatherParts.length) {
    pushInsight(`${weatherParts.join('；')}。`)
  }

  if (input.inventory?.urgent?.length) {
    pushInsight(`优先消耗临期食材：${input.inventory.urgent.slice(0, 4).join('、')}，今天安排清炒、炖煮或汤羹。`)
  } else if (input.inventory?.expiring) {
    pushInsight(`有 ${input.inventory.expiring} 项临期食材，今天优先安排食用，避免浪费。`)
  }
  if (input.inventory?.total === 0) {
    pushInsight('家庭库存为空，先录入现有食材或生成采购清单，再安排三餐。')
  }
  if (input.todayCalories && input.todayCalories > 0) {
    pushInsight(`今日已记录 ${Math.round(input.todayCalories)} kcal，下一餐按总量目标调整主食和油脂。`)
  }
  if (!insights.length) {
    pushInsight('膳食结构均衡，保持一拳头主食、一掌心优质蛋白、两拳蔬菜，少盐少糖。')
    pushInsight('优先选择新鲜食材，少加工、少油炸，规律进餐。')
  }
  if (insights.length === 1) {
    pushInsight('规律进餐，细嚼慢咽；如有慢性病或过敏，请结合医生/营养师建议。')
  }

  return {
    active,
    allergyNames,
    conditionLabels,
    goalLabels,
    riskLabels,
    score,
    scoreLabel,
    scoreTone,
    dimensions,
    radar,
    ratios: buildRatios(goals, conditions, allergies),
    risks: risks.slice(0, 6),
    insights: insights.slice(0, 3),
    tags,
    derivedTags,
    trend: buildTrend(score, input),
  }
}
