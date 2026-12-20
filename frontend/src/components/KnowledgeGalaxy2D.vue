<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

type GalaxyItem = {
  key: string
  title: string
  category: string
  categoryLabel: string
  kind: 'knowledge' | 'dish'
  entryId?: number
  summary?: string
  sourceName?: string
}

const props = withDefaults(
  defineProps<{
    items: GalaxyItem[]
    query?: string
    profileText?: string
  }>(),
  {
    query: '',
    profileText: '',
  },
)

const emit = defineEmits<{
  (event: 'open', item: GalaxyItem): void
  (event: 'ask', item: GalaxyItem): void
}>()

const CATEGORY_META: Record<string, { label: string; color: string; x: number; y: number }> = {
  dish: { label: '常见菜品', color: '#2fd6b2', x: 292, y: 52 },
  additive: { label: '食品添加剂', color: '#ffa97f', x: 430, y: 190 },
  ingredient: { label: '常见配料', color: '#4c9de0', x: 292, y: 330 },
  label_rule: { label: '标签与核查规则', color: '#a99bff', x: 90, y: 330 },
  nutrition: { label: '营养术语', color: '#f0c96d', x: 36, y: 190 },
  safety: { label: '食安科普', color: '#86d8c2', x: 90, y: 52 },
}
const ORDER = ['dish', 'additive', 'ingredient', 'label_rule', 'nutrition', 'safety']
const SOURCES = ['GB 2760', 'GB 28050', 'GB 7718', '食物成分表', 'WHO']

const shell = ref<HTMLElement | null>(null)
const isFullscreen = ref(false)
const fallbackFullscreen = ref(false)
const fullscreenActive = computed(() => isFullscreen.value || fallbackFullscreen.value)

const filtered = computed(() => {
  const keyword = props.query.trim().toLowerCase()
  if (!keyword) return props.items
  return props.items.filter((item) =>
    `${item.title} ${item.categoryLabel} ${item.summary || ''} ${item.sourceName || ''}`
      .toLowerCase()
      .includes(keyword),
  )
})

const grouped = computed(() =>
  ORDER.map((key) => ({
    key,
    label: CATEGORY_META[key]?.label || key,
    color: CATEGORY_META[key]?.color || '#2de2b5',
    items: filtered.value.filter((item) => item.category === key).slice(0, 10),
    total: filtered.value.filter((item) => item.category === key).length,
  })).filter((group) => group.items.length),
)

const activeKeys = computed(() => new Set(grouped.value.map((group) => group.key)))

const leafDots = computed(() =>
  grouped.value.flatMap((group) => {
    const meta = CATEGORY_META[group.key]
    const baseAngle = Math.atan2(meta.y - 195, meta.x - 260)
    return group.items.slice(0, 10).map((item, index) => {
      const count = group.items.length
      const angle = baseAngle + (count > 1 ? (index / (count - 1) - 0.5) * 1.22 : 0)
      const radius = 31 + (index % 2) * 8
      return {
        item,
        x: Number((meta.x + Math.cos(angle) * radius).toFixed(1)),
        y: Number((meta.y + Math.sin(angle) * radius * 0.72).toFixed(1)),
        color: group.color,
      }
    })
  }),
)

async function toggleFullscreen() {
  const el = shell.value
  if (!el) return
  if (document.fullscreenElement) {
    try {
      await document.exitFullscreen()
    } catch {
      // ignore
    }
    return
  }
  if (fallbackFullscreen.value) {
    fallbackFullscreen.value = false
    return
  }
  if (isFullscreen.value) {
    try {
      await document.exitFullscreen()
    } catch {
      isFullscreen.value = false
    }
    return
  }
  if (document.fullscreenEnabled) {
    try {
      await el.requestFullscreen()
      return
    } catch {
      // 移动端/内嵌 WebView 权限受限时降级为 Teleport 全屏。
    }
  }
  fallbackFullscreen.value = true
}

function syncFullscreen() {
  isFullscreen.value = Boolean(shell.value && document.fullscreenElement === shell.value)
}

function onFullscreenKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && fallbackFullscreen.value) {
    fallbackFullscreen.value = false
  }
}

onMounted(() => {
  document.addEventListener('fullscreenchange', syncFullscreen)
  document.addEventListener('keydown', onFullscreenKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', syncFullscreen)
  document.removeEventListener('keydown', onFullscreenKeydown)
})
</script>

<template>
  <Teleport to="body" :disabled="!fallbackFullscreen">
    <div ref="shell" class="kg2d-shell" :class="{ 'is-fullscreen': fullscreenActive }">
    <div class="kg2d-head">
      <div>
        <span class="kg2d-kicker">ZHI SHAN · KNOWLEDGE GALAXY 2D</span>
        <h3>智膳知识星系 · 2D 安全模式</h3>
      </div>
      <div class="kg2d-head-meta">
        <span v-if="profileText" class="kg2d-chip kg2d-chip--profile" :title="profileText">画像已接入</span>
        <span class="kg2d-chip">移动端 / WebGL 降级</span>
        <button type="button" class="kg2d-fullscreen" :aria-pressed="fullscreenActive" @click="toggleFullscreen">
          {{ fullscreenActive ? '退出全景' : '展开全景' }}
        </button>
      </div>
    </div>

    <div class="kg2d-stage">
      <svg viewBox="0 0 520 390" class="kg2d-svg" role="img" aria-label="智膳智库六分类知识星系图">
        <defs>
          <radialGradient id="kg2d-bg" cx="50%" cy="50%" r="58%">
            <stop offset="0%" stop-color="#0f4b4d" stop-opacity="0.78" />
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
          :class="{ 'is-dim': query && !activeKeys.has(key) }"
        />

        <g class="core">
          <circle cx="260" cy="195" r="45" />
          <text x="260" y="191" text-anchor="middle">智膳智库</text>
          <text x="260" y="207" text-anchor="middle" class="core-sub">KNOWLEDGE</text>
        </g>

        <g v-for="key in ORDER" :key="`hub-${key}`" :class="{ 'is-dim': query && !activeKeys.has(key) }">
          <line
            :x1="CATEGORY_META[key].x"
            :y1="CATEGORY_META[key].y"
            :x2="CATEGORY_META[key].x"
            :y2="CATEGORY_META[key].y"
            class="hub-link"
          />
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

        <g v-for="dot in leafDots" :key="`leaf-${dot.item.key}`">
          <circle
            :cx="dot.x"
            :cy="dot.y"
            r="3.4"
            :fill="dot.color"
            class="leaf"
            :class="{ 'is-match': query }"
            @click="emit('open', dot.item)"
          >
            <title>{{ dot.item.title }}</title>
          </circle>
        </g>
      </svg>
    </div>

    <div class="kg2d-source-row">
      <span class="kg2d-source-label">固定外层来源</span>
      <span v-for="source in SOURCES" :key="source" class="kg2d-source-chip">{{ source }}</span>
    </div>

    <div class="kg2d-list">
      <section v-for="group in grouped" :key="group.key" class="kg2d-group">
        <div class="kg2d-group-title" :style="{ color: group.color }">
          {{ group.label }} <small>{{ group.total }} 条</small>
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
  </Teleport>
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

.kg2d-head-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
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

.kg2d-chip--profile {
  border-color: rgba(255, 200, 87, 0.22);
  background: rgba(255, 200, 87, 0.08);
  color: #ffd68a;
}

.kg2d-fullscreen {
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.28);
  background: rgba(8, 38, 40, 0.7);
  color: #9fe9ff;
  font-size: 9px;
  cursor: pointer;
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

.link.is-dim,
.is-dim {
  opacity: 0.22;
}

.hub-link {
  display: none;
}

.core circle {
  fill: #18bb94;
  stroke: rgba(255, 255, 255, 0.18);
  stroke-width: 4;
  filter: drop-shadow(0 0 10px rgba(45, 226, 181, 0.45));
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
  pointer-events: none;
}

.hub-name {
  fill: #9bd6ca;
  font-size: 8px;
  pointer-events: none;
}

.leaf {
  cursor: pointer;
  opacity: 0.78;
  filter: drop-shadow(0 0 3px currentColor);
  transition: r 0.2s ease, opacity 0.2s ease;
}

.leaf:hover {
  opacity: 1;
  r: 5px;
}

.leaf.is-match {
  opacity: 1;
}

.kg2d-source-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
  color: #7db5a9;
  font-size: 9px;
}

.kg2d-source-label {
  color: #ffd68a;
  font-weight: 700;
}

.kg2d-source-chip {
  padding: 3px 7px;
  border-radius: 999px;
  border: 1px solid rgba(56, 189, 248, 0.16);
  background: rgba(8, 38, 40, 0.62);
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
  align-items: flex-start;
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
  min-width: 0;
  font-size: 10px;
  line-height: 1.45;
  white-space: normal;
  overflow-wrap: anywhere;
  text-overflow: clip;
  overflow: visible;
}

.kg2d-item small {
  min-width: 0;
  overflow: hidden;
  color: #77a69c;
  font-size: 8px;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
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

.kg2d-shell:fullscreen,
.kg2d-shell.is-fullscreen {
  position: fixed;
  inset: 0;
  z-index: 1000;
  box-sizing: border-box;
  width: 100vw;
  height: 100vh;
  overflow: auto;
  border-radius: 0;
  padding: 18px 22px;
  background:
    radial-gradient(circle at 78% 14%, rgba(56, 189, 248, 0.16), transparent 32%),
    linear-gradient(155deg, #031213 0%, #061f22 55%, #082831 100%);
}

.kg2d-shell:fullscreen .kg2d-list,
.kg2d-shell.is-fullscreen .kg2d-list {
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
}

@media (max-width: 600px) {
  .kg2d-head {
    flex-wrap: wrap;
  }

  .kg2d-head-meta {
    justify-content: flex-start;
  }
}
</style>
