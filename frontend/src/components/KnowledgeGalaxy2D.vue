<script setup lang="ts">
import { computed } from 'vue'

type GalaxyItem = {
  key: string
  title: string
  category: string
  categoryLabel: string
  kind: 'knowledge' | 'dish'
  summary?: string
  sourceName?: string
}

const props = withDefaults(defineProps<{ items: GalaxyItem[]; query?: string }>(), {
  query: '',
})

const emit = defineEmits<{
  (event: 'open', item: GalaxyItem): void
  (event: 'ask', item: GalaxyItem): void
}>()

const CATEGORY_META: Record<string, { label: string; color: string; x: number; y: number }> = {
  dish: { label: '常见菜品', color: '#2de2b5', x: 292, y: 52 },
  additive: { label: '食品添加剂', color: '#ff8e82', x: 430, y: 190 },
  ingredient: { label: '常见配料', color: '#38bdf8', x: 292, y: 330 },
  label_rule: { label: '标签与核查规则', color: '#9fd6ff', x: 90, y: 330 },
  nutrition: { label: '营养术语', color: '#ffc857', x: 36, y: 190 },
  safety: { label: '食品安全常识', color: '#8bdfc7', x: 90, y: 52 },
}
const ORDER = ['dish', 'additive', 'ingredient', 'label_rule', 'nutrition', 'safety']

const filtered = computed(() => {
  const keyword = props.query.trim().toLowerCase()
  if (!keyword) return props.items
  return props.items.filter((item) =>
    `${item.title} ${item.categoryLabel} ${item.summary || ''}`.toLowerCase().includes(keyword),
  )
})

const grouped = computed(() =>
  ORDER.map((key) => ({
    key,
    label: CATEGORY_META[key]?.label || key,
    color: CATEGORY_META[key]?.color || '#2de2b5',
    items: filtered.value.filter((item) => item.category === key).slice(0, 8),
  })).filter((group) => group.items.length),
)
</script>

<template>
  <div class="kg2d-shell">
    <div class="kg2d-head">
      <div>
        <span class="kg2d-kicker">ZHI SHAN · KNOWLEDGE MAP</span>
        <h3>知识关系图 · 2D 降级</h3>
      </div>
      <span class="kg2d-chip">移动端 / WebGL 安全模式</span>
    </div>

    <div class="kg2d-stage">
      <svg viewBox="0 0 520 390" class="kg2d-svg" role="img" aria-label="智膳智库分类关系图">
        <defs>
          <radialGradient id="kg2d-bg" cx="50%" cy="50%" r="58%">
            <stop offset="0%" stop-color="#0f4b4d" stop-opacity="0.75" />
            <stop offset="100%" stop-color="#06181a" stop-opacity="0.1" />
          </radialGradient>
        </defs>
        <rect width="520" height="390" rx="22" fill="url(#kg2d-bg)" />
        <circle cx="260" cy="195" r="132" class="orbit" />
        <circle cx="260" cy="195" r="88" class="orbit orbit--dash" />

        <line
          v-for="(meta, key) in CATEGORY_META"
          :key="`line-${key}`"
          x1="260"
          y1="195"
          :x2="meta.x"
          :y2="meta.y"
          class="link"
        />

        <g class="core">
          <circle cx="260" cy="195" r="45" />
          <text x="260" y="191" text-anchor="middle">智膳智库</text>
          <text x="260" y="207" text-anchor="middle" class="core-sub">KNOWLEDGE</text>
        </g>

        <g v-for="key in ORDER" :key="`hub-${key}`">
          <circle
            :cx="CATEGORY_META[key].x"
            :cy="CATEGORY_META[key].y"
            r="22"
            :fill="CATEGORY_META[key].color"
            class="hub"
          />
          <text
            :x="CATEGORY_META[key].x"
            :y="CATEGORY_META[key].y + 4"
            text-anchor="middle"
            class="hub-text"
          >
            {{ CATEGORY_META[key].label.slice(0, 2) }}
          </text>
          <text
            :x="CATEGORY_META[key].x"
            :y="CATEGORY_META[key].y + 36"
            text-anchor="middle"
            class="hub-name"
          >
            {{ CATEGORY_META[key].label }}
          </text>
        </g>
      </svg>
    </div>

    <div class="kg2d-list">
      <section v-for="group in grouped" :key="group.key" class="kg2d-group">
        <div class="kg2d-group-title" :style="{ color: group.color }">
          {{ group.label }} <small>{{ group.items.length }} 条</small>
        </div>
        <button
          v-for="item in group.items"
          :key="item.key"
          type="button"
          class="kg2d-item"
          @click="emit('open', item)"
        >
          <span>
            <strong>{{ item.title }}</strong>
            <small>{{ item.sourceName || item.categoryLabel }}</small>
          </span>
          <em @click.stop="emit('ask', item)">问 AI</em>
        </button>
      </section>
      <div v-if="!grouped.length" class="kg2d-empty">当前关键词没有匹配的知识节点</div>
    </div>
  </div>
</template>

<style scoped>
.kg2d-shell {
  padding: 16px;
  border-radius: 22px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: linear-gradient(155deg, #06181a, #0b2b33);
  color: #d9fff4;
  box-shadow: 0 18px 42px rgba(5, 36, 38, 0.2);
}

.kg2d-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.kg2d-kicker {
  color: #77b8ae;
  font-size: 8.5px;
  font-weight: 750;
  letter-spacing: 0.1em;
}

.kg2d-head h3 {
  margin: 3px 0 0;
  color: #e5fff8;
  font-size: 17px;
}

.kg2d-chip {
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid rgba(45, 226, 181, 0.22);
  background: rgba(8, 38, 40, 0.7);
  color: #86d8ca;
  font-size: 9px;
  white-space: nowrap;
}

.kg2d-stage {
  margin-top: 12px;
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid rgba(56, 189, 248, 0.14);
}

.kg2d-svg {
  display: block;
  width: 100%;
  height: auto;
}

.orbit {
  fill: none;
  stroke: rgba(45, 226, 181, 0.16);
  stroke-width: 1;
}

.orbit--dash {
  stroke-dasharray: 3 7;
}

.link {
  stroke: rgba(56, 189, 248, 0.22);
  stroke-width: 1;
}

.core circle {
  fill: #18bb94;
  stroke: rgba(255, 255, 255, 0.18);
  stroke-width: 4;
}

.core text {
  fill: #ffffff;
  font-size: 12px;
  font-weight: 800;
}

.core .core-sub {
  fill: rgba(235, 255, 250, 0.7);
  font-size: 5px;
  letter-spacing: 1px;
}

.hub {
  opacity: 0.9;
}

.hub-text {
  fill: #06181a;
  font-size: 8px;
  font-weight: 800;
}

.hub-name {
  fill: #9bd6ca;
  font-size: 8px;
}

.kg2d-list {
  display: grid;
  gap: 9px;
  margin-top: 12px;
}

.kg2d-group {
  display: grid;
  gap: 5px;
}

.kg2d-group-title {
  font-size: 10px;
  font-weight: 750;
}

.kg2d-group-title small {
  margin-left: 4px;
  color: #6e9d94;
  font-size: 8px;
  font-weight: 500;
}

.kg2d-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 9px;
  border-radius: 9px;
  border: 1px solid rgba(56, 189, 248, 0.13);
  background: rgba(7, 38, 41, 0.62);
  color: #d4f5ed;
  text-align: left;
}

.kg2d-item span {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.kg2d-item strong {
  overflow: hidden;
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kg2d-item small {
  color: #77a69c;
  font-size: 8px;
}

.kg2d-item em {
  flex: 0 0 auto;
  padding: 3px 6px;
  border-radius: 999px;
  background: rgba(45, 226, 181, 0.12);
  color: #6fe8d0;
  font-size: 8px;
  font-style: normal;
  cursor: pointer;
}

.kg2d-empty {
  padding: 14px;
  border-radius: 12px;
  border: 1px dashed rgba(45, 226, 181, 0.2);
  color: #7fa99f;
  font-size: 10px;
  text-align: center;
}
</style>
