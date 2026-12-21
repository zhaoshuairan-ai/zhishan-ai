<script setup lang="ts">
import { computed } from 'vue'
import { avatarPreset, isUploadedAvatar } from '@/utils/profileAvatar'

const props = withDefaults(
  defineProps<{
    avatar?: string | null
    name?: string
    size?: number
    ring?: boolean
  }>(),
  { avatar: '', name: '智膳用户', size: 38, ring: false },
)

const preset = computed(() => avatarPreset(props.avatar))
const image = computed(() => (isUploadedAvatar(props.avatar) ? props.avatar : ''))
const initial = computed(() => (props.name || '膳').trim().slice(0, 1).toUpperCase())
</script>

<template>
  <span
    class="user-avatar"
    :class="{ 'has-ring': ring, 'is-preset': Boolean(preset), 'is-image': Boolean(image) }"
    :style="{
      width: `${size}px`,
      height: `${size}px`,
      background: preset?.gradient || 'linear-gradient(145deg, #e9fbf2, #bfe8d6)',
    }"
    :aria-label="`${name}的头像`"
  >
    <img v-if="image" :src="image" alt="" />
    <span v-else-if="preset" class="avatar-emoji">{{ preset.emoji }}</span>
    <span v-else class="avatar-initial">{{ initial }}</span>
  </span>
</template>

<style scoped>
.user-avatar {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border-radius: 50%;
  color: #1f6b52;
  font-weight: 800;
  line-height: 1;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.65);
  user-select: none;
}
.user-avatar.has-ring {
  box-shadow:
    0 0 0 3px rgba(255, 255, 255, 0.78),
    0 8px 20px rgba(45, 112, 88, 0.16);
}
.user-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.avatar-emoji {
  font-size: 55%;
  transform: translateY(1px);
}
.avatar-initial {
  font-size: 42%;
  letter-spacing: 0.02em;
}
</style>
