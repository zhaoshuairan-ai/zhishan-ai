import type { HealthProfile } from '@/api/types'
import { normalizeAllergyList } from '@/utils/allergen'
import { allergyLabel, conditionLabel, goalLabel } from '@/utils/healthTwin'

export type HealthConstraintTone = 'condition' | 'goal' | 'allergy'

export interface HealthConstraintChip {
  key: string
  label: string
  tone: HealthConstraintTone
}

/**
 * 全站唯一的“健康约束”展示口径。
 *
 * 图片/仪表盘/3D 厨房/AI 厨师/检测页都从这里取标签，顺序固定为
 * 慢病 → 饮食目标 → 过敏原，演示画像恰好是：
 * 高血压、痛风/高尿酸、减脂、控盐、花生过敏。
 */
export function healthConstraintChips(
  profile:
    | (Partial<Pick<HealthProfile, 'conditions' | 'goals' | 'allergies'>> & {
        condition_labels?: string[]
        goal_labels?: string[]
      })
    | null
    | undefined,
): HealthConstraintChip[] {
  if (!profile) return []
  const chips: HealthConstraintChip[] = []
  const seen = new Set<string>()
  const push = (key: string, rawLabel: unknown, tone: HealthConstraintTone) => {
    const label = String(rawLabel || '').trim()
    if (!label || seen.has(label)) return
    seen.add(label)
    chips.push({ key, label, tone })
  }

  const conditionLabels = (profile.condition_labels || []).filter(Boolean)
  const conditionKeys = profile.conditions || []
  conditionKeys.forEach((key, index) => {
    push(`condition-${key}`, conditionLabels[index] || conditionLabel(key), 'condition')
  })
  // 某些接口只带 labels 不带 keys（或顺序不同），补齐后再按标签去重。
  conditionLabels.forEach((label, index) => {
    push(`condition-label-${index}-${label}`, label, 'condition')
  })

  const goalLabels = (profile.goal_labels || []).filter(Boolean)
  const goalKeys = profile.goals || []
  goalKeys.forEach((key, index) => {
    push(`goal-${key}`, goalLabels[index] || goalLabel(key), 'goal')
  })
  goalLabels.forEach((label, index) => {
    push(`goal-label-${index}-${label}`, label, 'goal')
  })

  normalizeAllergyList(profile.allergies).forEach((name) => {
    const base = allergyLabel(name).replace(/过敏$/, '')
    push(`allergy-${base}`, `${base}过敏`, 'allergy')
  })

  return chips
}

export function healthConstraintLabels(
  profile:
    | (Partial<Pick<HealthProfile, 'conditions' | 'goals' | 'allergies'>> & {
        condition_labels?: string[]
        goal_labels?: string[]
      })
    | null
    | undefined,
): string[] {
  return healthConstraintChips(profile).map((chip) => chip.label)
}
