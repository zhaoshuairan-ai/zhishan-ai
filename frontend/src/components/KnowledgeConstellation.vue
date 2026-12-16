<script setup lang="ts">
import { computed } from 'vue'

type ConstellationItem = {
  key: string
  title: string
  category: string
  categoryLabel: string
  kind: 'knowledge' | 'dish'
  entryId?: number
}

const props = defineProps<{
  items: ConstellationItem[]
}>()

const emit = defineEmits<{
  (event: 'select', item: ConstellationItem): void
}>()

const CATEGORY_META: Record<string, { label: string; color: string }> = {
  dish: { label: '常见菜品', color: '#f1b36a' },
  additive: { label: '食品添加剂', color: '#7eb9f1' },
  ingredient: { label: '常见配料', color: '#5fc69b' },
  label_rule: { label: '标签规则', color: '#9a8de2' },
  nutrition: { label: '营养术语', color: '#e5c46f' },
  safety: { label: '食品安全', color: '#e88379' },
}

const ORDER = ['dish', 'additive', 'ingredient', 'label_rule', 'nutrition', 'safety']
const WIDTH = 900
const HEIGHT = 390
const CENTER = { x: 450, y: 190 }
const RADIUS = 122

function truncate(text: string, max = 8) {
  const value = String(text || '')
  return value.length > max ? `${value.slice(0, max)}…` : value
}

const layout = computed(() => {
  const groups = ORDER.map((category, index) => {
    const meta = CATEGORY_META[category] || { label: category, color: '#7bbfa5' }
    const angle = (-90 + index * 60) * (Math.PI / 180)
    const hub = {
      x: CENTER.x + Math.cos(angle) * RADIUS,
      y: CENTER.y + Math.sin(angle) * RADIUS,
      category,
      label: meta.label,
      color: meta.color,
    }
    const entries = props.items
      .filter((item) => item.category === category)
      .slice(0, 2)
      .map((item, entryIndex) => {
        const entryAngle = angle + (entryIndex === 0 ? -0.3 : 0.3)
        return {
          ...item,
          x: hub.x + Math.cos(entryAngle) * 52,
          y: hub.y + Math.sin(entryAngle) * 52,
          color: meta.color,
        }
      })
    return { ...hub, entries }
  })
  return { groups, root: { x: CENTER.x, y: 42 }, center: CENTER }
})

function selectEntry(item: { key: string; title: string; category: string; categoryLabel: string; kind: 'knowledge' | 'dish'; entryId?: number }) {
  emit('select', {
    key: item.key,
    title: item.title,
    category: item.category,
    categoryLabel: item.categoryLabel,
    kind: item.kind,
    entryId: item.entryId,
  })
}

function onKeydown(event: KeyboardEvent, item: any) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    selectEntry(item)
  }
}
</script>

<template>
  <div v-if="items.length" class="constellation-wrap">
    <svg
      class="constellation-svg"
      :viewBox="`0 0 ${WIDTH} ${HEIGHT}`"
      role="img"
      aria-label="智膳智库关系星座"
    >
      <defs>
        <radialGradient id="constellation-bg" cx="50%" cy="50%" r="65%">
          <stop offset="0%" stop-color="#e9fff5" stop-opacity="0.95" />
          <stop offset="100%" stop-color="#f8fffc" stop-opacity="0.35" />
        </radialGradient>
        <filter id="node-glow" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="5" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <rect :width="WIDTH" :height="HEIGHT" rx="24" fill="url(#constellation-bg)" />
      <circle :cx="CENTER.x" :cy="CENTER.y" r="178" class="orbit-line" />
      <circle :cx="CENTER.x" :cy="CENTER.y" r="132" class="orbit-line orbit-line--dash" />

      <line
        :x1="layout.root.x"
        :y1="layout.root.y"
        :x2="layout.center.x"
        :y2="layout.center.y"
        class="constellation-link constellation-link--root"
      />
      <line
        v-for="group in layout.groups"
        :key="`link-center-${group.category}`"
        :x1="layout.center.x"
        :y1="layout.center.y"
        :x2="group.x"
        :y2="group.y"
        class="constellation-link"
      />
      <line
        v-for="group in layout.groups"
        :key="`link-entries-${group.category}`"
        :x1="group.x"
        :y1="group.y"
        :x2="group.entries[0]?.x ?? group.x"
        :y2="group.entries[0]?.y ?? group.y"
        class="constellation-link constellation-link--thin"
      />

      <g class="constellation-root">
        <rect x="330" y="16" width="240" height="34" rx="17" />
        <text x="450" y="37" text-anchor="middle">GB2760 / 食物成分表 / 标签通则</text>
      </g>

      <g class="constellation-center" filter="url(#node-glow)">
        <circle :cx="CENTER.x" :cy="CENTER.y" r="42" />
        <text :x="CENTER.x" :y="CENTER.y - 5" text-anchor="middle" class="center-title">智膳智库</text>
        <text :x="CENTER.x" :y="CENTER.y + 14" text-anchor="middle" class="center-sub">KNOWLEDGE</text>
      </g>

      <g
        v-for="group in layout.groups"
        :key="group.category"
        class="constellation-hub"
      >
        <circle :cx="group.x" :cy="group.y" r="25" :fill="group.color" />
        <text :x="group.x" :y="group.y + 4" text-anchor="middle" class="hub-label">
          {{ group.label.slice(0, 3) }}
        </text>
      </g>

      <g
        v-for="group in layout.groups"
        :key="`entries-${group.category}`"
      >
        <g
          v-for="entry in group.entries"
          :key="entry.key"
          class="constellation-entry"
          role="button"
          tabindex="0"
          :aria-label="`查看 ${entry.title}`"
          @click="selectEntry(entry)"
          @keydown="onKeydown($event, entry)"
        >
          <line :x1="group.x" :y1="group.y" :x2="entry.x" :y2="entry.y" class="constellation-link constellation-link--thin" />
          <circle :cx="entry.x" :cy="entry.y" r="8" :fill="entry.color" />
          <text :x="entry.x" :y="entry.y + 20" text-anchor="middle" class="entry-label">
            {{ truncate(entry.title, 7) }}
          </text>
        </g>
      </g>
    </svg>

    <div class="constellation-legend">
      <span><i style="background:#f1b36a" />菜品</span>
      <span><i style="background:#7eb9f1" />添加剂</span>
      <span><i style="background:#5fc69b" />配料</span>
      <span><i style="background:#9a8de2" />标签规则</span>
      <span><i style="background:#e5c46f" />营养术语</span>
      <span><i style="background:#e88379" />食安常识</span>
    </div>
  </div>
  <div v-else class="constellation-empty">当前分类暂无可展示的关系节点</div>
</template>

<style scoped>
.constellation-wrap {
  position: relative;
  overflow: hidden;
  border-radius: 20px;
  border: 1px solid rgba(15, 169, 122, 0.13);
  background: radial-gradient(circle at 50% 42%, #e9fff5, #f9fffc 64%);
}

.constellation-svg {
  display: block;
  width: 100%;
  height: auto;
  min-height: 260px;
}

.orbit-line {
  fill: none;
  stroke: rgba(15, 169, 122, 0.12);
  stroke-width: 1;
}

.orbit-line--dash {
  stroke-dasharray: 4 7;
}

.constellation-link {
  stroke: rgba(53, 163, 124, 0.18);
  stroke-width: 1.2;
}

.constellation-link--root {
  stroke: rgba(15, 169, 122, 0.34);
  stroke-dasharray: 5 6;
}

.constellation-link--thin {
  stroke: rgba(53, 163, 124, 0.14);
  stroke-width: 1;
}

.constellation-root rect {
  fill: rgba(255, 255, 255, 0.84);
  stroke: rgba(15, 169, 122, 0.22);
}

.constellation-root text {
  fill: #3e7862;
  font-size: 11px;
  font-weight: 650;
}

.constellation-center circle {
  fill: #11a47a;
  stroke: rgba(255, 255, 255, 0.9);
  stroke-width: 5;
}

.center-title {
  fill: #ffffff;
  font-size: 14px;
  font-weight: 800;
}

.center-sub {
  fill: rgba(232, 255, 246, 0.76);
  font-size: 6px;
  letter-spacing: 1px;
  font-weight: 600;
}

.hub-label {
  fill: #ffffff;
  font-size: 9px;
  font-weight: 750;
}

.constellation-entry {
  cursor: pointer;
  outline: none;
  transition: opacity 0.18s ease;
}

.constellation-entry:hover circle,
.constellation-entry:focus circle {
  filter: drop-shadow(0 0 5px rgba(15, 169, 122, 0.55));
}

.entry-label {
  fill: #4d7364;
  font-size: 8px;
  pointer-events: none;
}

.constellation-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  padding: 0 16px 14px;
  color: #78978a;
  font-size: 10px;
}

.constellation-legend span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.constellation-legend i {
  width: 6px;
  height: 6px;
  display: inline-block;
  border-radius: 50%;
}

.constellation-empty {
  min-height: 160px;
  display: grid;
  place-items: center;
  border-radius: 20px;
  border: 1px dashed rgba(15, 169, 122, 0.2);
  color: #89a297;
  font-size: 12px;
}

@media (max-width: 767px) {
  .constellation-svg {
    min-height: 220px;
  }

  .constellation-legend {
    padding: 0 12px 12px;
  }
}
</style>
