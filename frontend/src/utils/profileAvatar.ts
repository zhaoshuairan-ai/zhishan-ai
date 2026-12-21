export interface AvatarPreset {
  id: string
  emoji: string
  label: string
  gradient: string
}

export const AVATAR_PRESETS: AvatarPreset[] = [
  { id: 'chef', emoji: '👨‍🍳', label: 'AI 厨师', gradient: 'linear-gradient(145deg, #fff1ce, #ffd9a0)' },
  { id: 'mint', emoji: '🌿', label: '薄荷', gradient: 'linear-gradient(145deg, #e8fbf1, #bfe9d6)' },
  { id: 'tomato', emoji: '🍅', label: '番茄', gradient: 'linear-gradient(145deg, #ffe7de, #ffc2ad)' },
  { id: 'leaf', emoji: '🥬', label: '青菜', gradient: 'linear-gradient(145deg, #edf9d9, #cce9a8)' },
  { id: 'grain', emoji: '🌾', label: '谷物', gradient: 'linear-gradient(145deg, #fff4d8, #f0d9a6)' },
  { id: 'sun', emoji: '☀️', label: '暖阳', gradient: 'linear-gradient(145deg, #fff7d6, #ffdd8f)' },
]

export function avatarPreset(id?: string | null): AvatarPreset | null {
  if (!id) return null
  return AVATAR_PRESETS.find((item) => item.id === id) || null
}

export function isUploadedAvatar(value?: string | null): boolean {
  return Boolean(value && value.startsWith('data:image/'))
}
