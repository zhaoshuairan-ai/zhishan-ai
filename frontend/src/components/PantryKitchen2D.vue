<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { PantryItem } from '@/api/types'

const props = withDefaults(
  defineProps<{
    items?: PantryItem[]
    selectedId?: number | null
    cabinetOpen?: boolean
    cooking?: boolean
    planning?: boolean
    cookTick?: number
    theme?: 'clay' | 'tech'
  }>(),
  {
    items: () => [],
    selectedId: null,
    cabinetOpen: false,
    cooking: false,
    planning: false,
    cookTick: 0,
    theme: 'clay',
  },
)

const emit = defineEmits<{
  select: [item: PantryItem]
  chef: []
  toggleCabinet: []
  book: []
}>()

// 3D 场景在开始烹饪时只递增 cookTick；2D 降级厨房也要跟着开火，
// 否则手机端从菜谱库点“开始烹饪”只会合上书、看不到任何动作。
const cookActive = ref(false)
let cookTimer: number | null = null

function activateCook() {
  cookActive.value = true
  if (cookTimer) window.clearTimeout(cookTimer)
  cookTimer = window.setTimeout(() => {
    cookActive.value = false
    cookTimer = null
  }, 5600)
}

watch(
  () => props.cookTick,
  (next, previous) => {
    if (!next || next === previous) return
    activateCook()
  },
)

// 烹饪步骤抽屉会一直开着，但 2D 厨师只做一轮动作就回到待机，不能永久开火。
watch(
  () => props.cooking,
  (cooking) => {
    if (cooking) activateCook()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  if (cookTimer) window.clearTimeout(cookTimer)
})

const STATUS_ORDER: Record<string, number> = { expired: 0, expiring: 1, fresh: 2, no_expiry: 3 }

const visibleItems = computed(() =>
  [...props.items]
    .sort((a, b) => {
      const statusDiff = (STATUS_ORDER[a.status] ?? 9) - (STATUS_ORDER[b.status] ?? 9)
      if (statusDiff !== 0) return statusDiff
      return Number(a.days_left ?? 999) - Number(b.days_left ?? 999)
    })
    .slice(0, 9),
)

const slots = computed(() => {
  const columns = [78, 154, 230]
  const rows = [94, 170, 246]
  // 与 3D 冰箱一致：柜门关着先展示最紧急的 4 项，打开后再展开全部柜格。
  const shown = props.cabinetOpen ? visibleItems.value : visibleItems.value.slice(0, 4)
  return shown.map((item, index) => ({
    item,
    x: columns[index % 3],
    y: rows[Math.floor(index / 3)],
    tone: item.status === 'expired' ? 'expired' : item.status === 'expiring' ? 'expiring' : 'fresh',
  }))
})

const hiddenCabinetCount = computed(() => Math.max(0, props.items.length - slots.value.length))

function shortName(name: string): string {
  const text = String(name || '').trim()
  return text.length > 5 ? `${text.slice(0, 5)}…` : text
}

function foodEmoji(item: PantryItem): string {
  const text = `${item.name || ''} ${item.category || ''}`
  if (/鸡胸|鸡柳|鸡肉|鸡/.test(text)) return '🍗'
  if (/西兰花|花菜|菜花/.test(text)) return '🥦'
  if (/番茄|西红柿/.test(text)) return '🍅'
  if (/五花|猪肉|肉/.test(text)) return '🥓'
  if (/牛奶|酸奶|奶/.test(text)) return '🥛'
  if (/蛋/.test(text)) return '🥚'
  if (/鱼|虾|蟹|海鲜/.test(text)) return '🐟'
  if (/豆腐|豆/.test(text)) return '🥡'
  if (/水果|苹果|香蕉|橙|梨|葡萄|莓/.test(text)) return '🍎'
  if (/菜|蔬|瓜|菇|菌/.test(text)) return '🥬'
  if (/米|面|粮|面包/.test(text)) return '🍚'
  return '🥣'
}

function statusColor(tone: string): string {
  if (tone === 'expired') return '#ff6f61'
  if (tone === 'expiring') return '#ffb347'
  return '#6fe3c2'
}

function openCabinet() {
  emit('toggleCabinet')
}
</script>

<template>
  <div class="kitchen-2d" :class="[`theme-${theme}`, { 'is-cooking': cookActive, 'is-planning': planning }]">
    <svg viewBox="0 0 600 400" role="img" aria-label="2D 卡通厨房与智能食材柜">
      <defs>
        <linearGradient id="k2d-wall" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" :stop-color="theme === 'tech' ? '#0b1d2c' : '#173d47'" />
          <stop offset="100%" :stop-color="theme === 'tech' ? '#0b131c' : '#1d4a4d'" />
        </linearGradient>
        <linearGradient id="k2d-floor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" :stop-color="theme === 'tech' ? '#13232c' : '#b97852'" />
          <stop offset="100%" :stop-color="theme === 'tech' ? '#08121a' : '#8e573c'" />
        </linearGradient>
        <linearGradient id="k2d-window" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#ffe3a3" />
          <stop offset="55%" stop-color="#ffb86c" />
          <stop offset="100%" stop-color="#ff8e6e" />
        </linearGradient>
        <radialGradient id="k2d-glow" cx="50%" cy="45%" r="60%">
          <stop offset="0%" :stop-color="theme === 'tech' ? '#38e8ff' : '#ffd89a'" stop-opacity="0.55" />
          <stop offset="100%" stop-color="#000000" stop-opacity="0" />
        </radialGradient>
        <linearGradient id="k2d-cabinet" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" :stop-color="theme === 'tech' ? '#1f4658' : '#b5ddd0'" />
          <stop offset="100%" :stop-color="theme === 'tech' ? '#102c39' : '#83b8a8'" />
        </linearGradient>
        <filter id="k2d-shadow" x="-30%" y="-30%" width="160%" height="160%">
          <feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#000000" flood-opacity="0.32" />
        </filter>
        <filter id="k2d-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
      </defs>

      <rect width="600" height="400" fill="url(#k2d-wall)" />
      <rect x="0" y="292" width="600" height="108" fill="url(#k2d-floor)" />
      <g opacity="0.18" stroke="#ffffff" stroke-width="1">
        <path d="M0 318h600M0 346h600M0 374h600" />
        <path d="M80 292v108M200 292v108M320 292v108M440 292v108M560 292v108" />
      </g>

      <!-- 窗与暖光 -->
      <rect x="438" y="26" width="132" height="106" rx="12" fill="#0d2028" opacity="0.8" />
      <rect x="448" y="36" width="112" height="86" rx="8" fill="url(#k2d-window)" />
      <path d="M504 36v86M448 78h112" stroke="#743d2a" stroke-width="5" opacity="0.65" />
      <circle cx="536" cy="58" r="15" fill="#fff4c2" opacity="0.9" />
      <path d="M448 122h112l38 98H410Z" fill="url(#k2d-glow)" opacity="0.55" filter="url(#k2d-soft)" />

      <!-- 地面暖光与地毯 -->
      <ellipse cx="330" cy="352" rx="170" ry="28" fill="#000000" opacity="0.22" filter="url(#k2d-soft)" />
      <ellipse cx="330" cy="350" rx="128" ry="18" fill="#e78c78" opacity="0.5" />
      <ellipse cx="330" cy="350" rx="128" ry="18" fill="none" stroke="#ffd0a8" stroke-width="3" opacity="0.45" />

      <!-- 智能食材柜 -->
      <g filter="url(#k2d-shadow)">
        <rect x="34" y="46" width="236" height="254" rx="18" fill="url(#k2d-cabinet)" stroke="rgba(255,255,255,0.32)" stroke-width="2" />
        <rect x="48" y="60" width="208" height="212" rx="12" fill="#0c262c" opacity="0.94" />
        <rect x="48" y="60" width="208" height="212" rx="12" fill="none" :stroke="theme === 'tech' ? 'rgba(56,232,255,0.45)' : 'rgba(255,225,170,0.28)'" stroke-width="1.5" />
        <path d="M48 130h208M48 206h208M48 272h208" :stroke="theme === 'tech' ? 'rgba(56,232,255,0.28)' : 'rgba(255,231,186,0.32)'" stroke-width="2" />
        <path d="M117 60v212M186 60v212" :stroke="theme === 'tech' ? 'rgba(56,232,255,0.16)' : 'rgba(255,231,186,0.18)'" stroke-width="1.5" />
        <rect x="52" y="54" width="200" height="5" rx="2.5" :fill="theme === 'tech' ? '#38e8ff' : '#fff0c9'" opacity="0.38" />
      </g>

      <!-- 食材卡片 -->
      <g
        v-for="slot in slots"
        :key="slot.item.id"
        class="k2d-food"
        :class="[slot.tone, { selected: selectedId === slot.item.id }]"
        @click.stop="emit('select', slot.item)"
      >
        <title>{{ slot.item.name }} · {{ slot.item.quantity }}{{ slot.item.unit }} · {{ slot.item.status_text }}</title>
        <circle :cx="slot.x" :cy="slot.y - 2" r="24" fill="#ffffff" opacity="0.07" />
        <circle
          :cx="slot.x"
          :cy="slot.y - 2"
          r="22"
          fill="none"
          :stroke="statusColor(slot.tone)"
          stroke-width="2"
          :class="['k2d-ring', slot.tone]"
          opacity="0.85"
          filter="url(#k2d-soft)"
        />
        <text :x="slot.x" :y="slot.y + 7" text-anchor="middle" font-size="24">{{ foodEmoji(slot.item) }}</text>
        <text :x="slot.x" :y="slot.y + 31" text-anchor="middle" font-size="11" font-weight="700" fill="#f4fff9">
          {{ shortName(slot.item.name) }}
        </text>
        <text :x="slot.x" :y="slot.y + 44" text-anchor="middle" font-size="9.5" fill="#b9d8cf">
          {{ slot.item.quantity }}{{ slot.item.unit }}
        </text>
      </g>
      <text v-if="!slots.length" x="152" y="172" text-anchor="middle" font-size="13" fill="#9fc2b9">
        库存为空，快去录入食材
      </text>

      <!-- 柜门（玻璃） -->
      <g :class="['k2d-door', { open: cabinetOpen }]" aria-hidden="true">
        <g class="k2d-door-left">
          <rect x="38" y="52" width="112" height="240" rx="10" fill="#d6f6ec" opacity="0.12" stroke="rgba(255,255,255,0.42)" stroke-width="2" />
          <rect x="140" y="132" width="6" height="62" rx="3" fill="#ffe2a8" opacity="0.9" />
        </g>
        <g class="k2d-door-right">
          <rect x="154" y="52" width="112" height="240" rx="10" fill="#d6f6ec" opacity="0.12" stroke="rgba(255,255,255,0.42)" stroke-width="2" />
          <rect x="158" y="132" width="6" height="62" rx="3" fill="#ffe2a8" opacity="0.9" />
        </g>
      </g>
      <rect
        x="36"
        y="300"
        width="232"
        height="30"
        rx="15"
        fill="rgba(8,20,26,0.55)"
        stroke="rgba(255,255,255,0.2)"
        class="k2d-cabinet-toggle"
        @click.stop="openCabinet"
      />
      <text x="152" y="320" text-anchor="middle" font-size="11" fill="#e4fff5" pointer-events="none">
        {{
          cabinetOpen
            ? hiddenCabinetCount
              ? `点击关上柜门 · 其余 ${hiddenCabinetCount} 项见库存表`
              : '点击关上柜门'
            : hiddenCabinetCount
              ? `点击打开食材柜（还有 ${hiddenCabinetCount} 项）`
              : '点击打开食材柜'
        }}
      </text>

      <!-- 厨师 -->
      <g
        class="k2d-chef"
        :class="{ 'is-cooking': cookActive, 'is-planning': planning }"
        @click.stop="emit('chef')"
        filter="url(#k2d-shadow)"
      >
        <!-- 身体 -->
        <ellipse cx="330" cy="352" rx="58" ry="12" fill="#000000" opacity="0.28" />
        <rect x="309" y="314" width="18" height="28" rx="9" fill="#304b5d" />
        <rect x="335" y="314" width="18" height="28" rx="9" fill="#304b5d" />
        <ellipse cx="317" cy="344" rx="15" ry="8" fill="#263847" />
        <ellipse cx="346" cy="344" rx="15" ry="8" fill="#263847" />
        <path d="M286 242c0-28 18-46 44-46s44 18 44 46l-7 74c-3 15-18 24-37 24s-34-9-37-24Z" fill="#f7f2e5" />
        <path d="M303 238c5-14 16-22 27-22s22 8 27 22l-5 44h-44Z" fill="#79cfb8" />
        <path d="M309 283h42v28c-4 8-12 12-21 12s-17-4-21-12Z" fill="#5cb9a3" />
        <path d="M315 296h30" stroke="#3e8f7c" stroke-width="2.5" stroke-linecap="round" opacity="0.6" />
        <!-- 手臂 / 锅铲 -->
        <g class="k2d-arm k2d-arm-left">
          <path d="M294 232c-17 12-24 30-22 48" stroke="#f7f2e5" stroke-width="17" stroke-linecap="round" fill="none" />
          <circle cx="272" cy="282" r="10" fill="#f3c7a5" />
          <path d="M268 284l-18 44" stroke="#b57b4b" stroke-width="5" stroke-linecap="round" />
          <rect x="238" y="320" width="22" height="20" rx="6" fill="#d79b62" transform="rotate(-22 249 330)" />
        </g>
        <g class="k2d-arm k2d-arm-right">
          <path d="M366 232c17 10 26 26 26 44" stroke="#f7f2e5" stroke-width="17" stroke-linecap="round" fill="none" />
          <circle cx="393" cy="280" r="10" fill="#f3c7a5" />
        </g>
        <!-- 头 -->
        <g class="k2d-head">
          <circle cx="330" cy="178" r="45" fill="#f6c9a8" />
          <circle cx="296" cy="196" r="8" fill="#f19d9d" opacity="0.55" />
          <circle cx="364" cy="196" r="8" fill="#f19d9d" opacity="0.55" />
          <g class="k2d-eye"><ellipse cx="314" cy="176" rx="4.5" ry="6" fill="#2d2430" /></g>
          <g class="k2d-eye"><ellipse cx="346" cy="176" rx="4.5" ry="6" fill="#2d2430" /></g>
          <circle cx="315" cy="174" r="1.5" fill="#ffffff" />
          <circle cx="347" cy="174" r="1.5" fill="#ffffff" />
          <path d="M322 195c4 5 12 5 16 0" stroke="#7b3e38" stroke-width="3" stroke-linecap="round" fill="none" />
          <!-- 厨师帽 -->
          <rect x="296" y="126" width="68" height="18" rx="9" fill="#fffaf0" />
          <path d="M293 132c-15-2-23-14-18-26 4-10 15-14 24-10 3-14 16-23 31-23s28 9 31 23c9-4 20 0 24 10 5 12-3 24-18 26Z" fill="#fffdf7" />
          <path d="M310 108c4-8 12-13 20-13s16 5 20 13" stroke="#e8dfce" stroke-width="2" fill="none" opacity="0.7" />
        </g>
      </g>

      <!-- 操作台 / 灶台 -->
      <g filter="url(#k2d-shadow)">
        <rect x="420" y="300" width="164" height="80" rx="12" fill="#7b4d37" />
        <rect x="414" y="288" width="178" height="18" rx="9" fill="#f6e8cf" />
        <rect x="456" y="300" width="124" height="10" rx="5" fill="#26333c" />
        <rect x="470" y="313" width="82" height="46" rx="8" fill="#5f3a2b" />
        <circle cx="511" cy="336" r="7" fill="#e8b56f" />
        <circle cx="452" cy="359" r="6" fill="#d8a35f" />
      </g>
      <!-- 锅与蒸汽 -->
      <g class="k2d-pot">
        <ellipse cx="512" cy="286" rx="43" ry="10" fill="#1b262c" />
        <path d="M472 262c0-10 18-18 40-18s40 8 40 18v16c0 9-18 16-40 16s-40-7-40-16Z" fill="#d8a85c" />
        <path d="M470 258c14-9 70-9 84 0" stroke="#ffe1a8" stroke-width="4" fill="none" />
        <ellipse cx="512" cy="262" rx="35" ry="8" fill="#f3c781" />
        <rect x="466" y="252" width="8" height="22" rx="4" fill="#b98244" />
        <rect x="550" y="252" width="8" height="22" rx="4" fill="#b98244" />
        <g class="k2d-steam" fill="none" stroke="#fff6e6" stroke-width="4" stroke-linecap="round" opacity="0.65">
          <path d="M494 242c-10-12 6-20-4-34" />
          <path d="M512 236c-10-14 8-22-2-38" />
          <path d="M530 242c-9-12 6-20-3-32" />
        </g>
      </g>

      <!-- 2D 降级菜谱书：和 3D 台面书对应，点击可打开翻页菜谱卡 -->
      <g transform="translate(408 252)">
        <g
          class="k2d-recipe-book"
          role="button"
          aria-label="打开智膳家庭菜谱"
          @click.stop="emit('book')"
        >
          <rect x="1" y="5" width="58" height="31" rx="5" fill="#ffe6bd" opacity="0.55" transform="translate(2 4)" />
          <rect x="0" y="3" width="58" height="30" rx="5" fill="#fff6e1" stroke="#e9b170" stroke-width="2" />
          <rect x="4" y="0" width="50" height="7" rx="3" fill="#8fd7bf" />
          <path d="M29 5v27" stroke="#dd9c58" stroke-width="2" opacity="0.75" />
          <text x="29" y="23" text-anchor="middle" font-size="9.5" font-weight="800" fill="#3f5d49">家庭菜谱</text>
          <rect x="45" y="6" width="5" height="18" rx="2" fill="#f0a257" />
        </g>
      </g>

      <!-- 小盆栽 -->
      <g>
        <rect x="34" y="322" width="34" height="34" rx="8" fill="#d9a06d" />
        <path d="M51 324c-18-14-18-34 0-44 18 10 18 30 0 44Z" fill="#65b78c" />
        <path d="M51 324c-3-16 0-30 8-40" stroke="#3d8767" stroke-width="2.5" fill="none" />
      </g>

      <text x="308" y="388" text-anchor="middle" font-size="10" fill="#e8fff7" opacity="0.55">
        2D 降级模式 · 点击厨师 / 食材 / 柜门 / 菜谱
      </text>
    </svg>
  </div>
</template>

<style scoped>
.kitchen-2d {
  position: absolute;
  inset: 0;
  overflow: hidden;
  /*
   * SVG 是 600×400 的横向构图，手机竖屏用 meet 会上下留黑。
   * 用与插画墙/地一致的渐变把画布外的区域接起来，让竖屏也像一间完整厨房，
   * 而不是一条悬在中间的图片。
   */
  background:
    radial-gradient(circle at 50% 48%, rgba(255, 216, 154, 0.2), transparent 58%),
    linear-gradient(180deg, #173d47 0%, #1d4a4d 54%, #b97852 66%, #8e573c 100%);
}

.kitchen-2d.theme-tech {
  background:
    radial-gradient(circle at 50% 48%, rgba(56, 232, 255, 0.16), transparent 58%),
    linear-gradient(180deg, #0b1d2c 0%, #0b131c 54%, #13232c 66%, #08121a 100%);
}

.kitchen-2d svg {
  width: 100%;
  height: 100%;
  display: block;
}

.k2d-food,
.k2d-chef,
.k2d-cabinet-toggle,
.k2d-door,
.k2d-recipe-book {
  cursor: pointer;
}

.k2d-recipe-book {
  transform-box: fill-box;
  transform-origin: center;
  transition: transform 0.18s ease, filter 0.18s ease;
}

.k2d-recipe-book:hover {
  transform: translateY(-2px);
  filter: drop-shadow(0 0 7px rgba(255, 218, 150, 0.7));
}

.k2d-food {
  transition: transform 0.2s ease, filter 0.2s ease;
  transform-box: fill-box;
  transform-origin: center;
}

.k2d-food:hover {
  transform: translateY(-2px) scale(1.06);
}

.k2d-food.selected {
  filter: drop-shadow(0 0 8px rgba(255, 255, 255, 0.85));
}

.k2d-ring.expiring {
  animation: k2dPulse 1.4s ease-in-out infinite;
}

.k2d-ring.expired {
  animation: k2dPulse 0.8s ease-in-out infinite;
}

.k2d-ring.fresh {
  animation: k2dPulse 3.2s ease-in-out infinite;
}

.k2d-chef {
  transform-box: fill-box;
  transform-origin: 50% 100%;
  animation: k2dFloat 3.4s ease-in-out infinite;
}

.k2d-eye {
  transform-box: fill-box;
  transform-origin: center;
  animation: k2dBlink 4.6s infinite;
}

.k2d-arm-left,
.k2d-arm-right {
  transform-box: fill-box;
  transform-origin: 50% 8%;
}

.k2d-arm-right {
  animation: k2dWave 6.5s ease-in-out infinite;
}

.k2d-chef.is-cooking {
  animation: k2dCook 1.2s ease-in-out infinite;
}

.k2d-chef.is-cooking .k2d-arm-left {
  animation: k2dStir 0.55s ease-in-out infinite;
}

.k2d-chef.is-planning .k2d-head {
  animation: k2dThink 1.8s ease-in-out infinite;
}

.k2d-steam path {
  animation: k2dSteam 2.4s ease-in-out infinite;
}

.k2d-pot {
  transform-box: fill-box;
  transform-origin: 50% 100%;
}

.kitchen-2d.is-cooking .k2d-pot {
  animation: k2dPotShake 0.35s ease-in-out infinite;
}

.k2d-door {
  pointer-events: none;
}

.k2d-door-left,
.k2d-door-right {
  transform-box: fill-box;
  transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}

.k2d-door-left {
  transform-origin: 0% 50%;
}

.k2d-door-right {
  transform-origin: 100% 50%;
}

.k2d-door.open .k2d-door-left {
  transform: perspective(500px) rotateY(48deg) translateX(-8px);
}

.k2d-door.open .k2d-door-right {
  transform: perspective(500px) rotateY(-48deg) translateX(8px);
}

@keyframes k2dPulse {
  0%,
  100% {
    opacity: 0.55;
  }
  50% {
    opacity: 1;
  }
}

@keyframes k2dFloat {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-5px);
  }
}

@keyframes k2dBlink {
  0%,
  44%,
  50%,
  100% {
    transform: scaleY(1);
  }
  46%,
  48% {
    transform: scaleY(0.12);
  }
}

@keyframes k2dWave {
  0%,
  62%,
  100% {
    transform: rotate(0deg);
  }
  68%,
  80% {
    transform: rotate(-38deg);
  }
  74%,
  86% {
    transform: rotate(-12deg);
  }
}

@keyframes k2dCook {
  0%,
  100% {
    transform: translateY(0) rotate(-1.5deg);
  }
  50% {
    transform: translateY(-4px) rotate(1.5deg);
  }
}

@keyframes k2dStir {
  0%,
  100% {
    transform: rotate(-10deg);
  }
  50% {
    transform: rotate(16deg);
  }
}

@keyframes k2dThink {
  0%,
  100% {
    transform: rotate(0deg);
  }
  50% {
    transform: rotate(-6deg);
  }
}

@keyframes k2dSteam {
  0% {
    opacity: 0;
    transform: translateY(6px);
  }
  30% {
    opacity: 0.75;
  }
  100% {
    opacity: 0;
    transform: translateY(-18px);
  }
}

@keyframes k2dPotShake {
  0%,
  100% {
    transform: translateX(0) rotate(0deg);
  }
  50% {
    transform: translateX(2px) rotate(1deg);
  }
}
</style>
