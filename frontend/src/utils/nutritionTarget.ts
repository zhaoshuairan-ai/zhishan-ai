import type { HealthProfile } from '@/api/types'

/** 演示/默认目标。健康画像不会把默认用户的目标突然改成不可解释的数值。 */
export const DEFAULT_CALORIE_TARGET = 1700

export interface MacroTarget {
  key: 'carbs' | 'protein' | 'fat'
  label: string
  unit: 'g'
  ratio: number
  target: number
  color: string
}

/**
 * 从健康画像推导每日热量目标：
 * - 孕期/哺乳期：2000 kcal
 * - 糖尿病：1600 kcal
 * - 高蛋白增肌：1800 kcal
 * - 减脂/均衡：保持 1700 kcal 的温和缺口
 * 目标只用于仪表盘展示与三餐联动，不替代医生或营养师建议。
 */
export function calorieTargetForProfile(profile: HealthProfile | null | undefined): number {
  const goals = profile?.goals || []
  const conditions = profile?.conditions || []
  if (conditions.includes('pregnancy') || conditions.includes('lactation')) return 2000
  if (conditions.includes('diabetes')) return 1600
  if (goals.includes('high_protein')) return 1800
  return DEFAULT_CALORIE_TARGET
}

/** 按画像目标分配碳水/蛋白质/脂肪的克数目标（碳水、蛋白质 4 kcal/g，脂肪 9 kcal/g）。 */
export function macroTargetsFor(
  profile: HealthProfile | null | undefined,
  calorieTarget: number,
): MacroTarget[] {
  const goals = profile?.goals || []
  const conditions = profile?.conditions || []
  let ratios = { carbs: 0.5, protein: 0.2, fat: 0.3 }
  if (goals.includes('high_protein')) {
    ratios = { carbs: 0.45, protein: 0.25, fat: 0.3 }
  } else if (conditions.includes('diabetes')) {
    ratios = { carbs: 0.42, protein: 0.22, fat: 0.36 }
  } else if (goals.includes('weight_loss')) {
    ratios = { carbs: 0.45, protein: 0.25, fat: 0.3 }
  }
  return [
    {
      key: 'carbs',
      label: '碳水',
      unit: 'g',
      ratio: ratios.carbs,
      target: Math.round(((calorieTarget * ratios.carbs) / 4) * 10) / 10,
      color: '#e7b95f',
    },
    {
      key: 'protein',
      label: '蛋白质',
      unit: 'g',
      ratio: ratios.protein,
      target: Math.round(((calorieTarget * ratios.protein) / 4) * 10) / 10,
      color: '#5aa9c9',
    },
    {
      key: 'fat',
      label: '脂肪',
      unit: 'g',
      ratio: ratios.fat,
      target: Math.round(((calorieTarget * ratios.fat) / 9) * 10) / 10,
      color: '#df8d7e',
    },
  ]
}
