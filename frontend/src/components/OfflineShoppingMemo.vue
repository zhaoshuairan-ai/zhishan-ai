<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

type MemoCategory = 'fresh' | 'grain' | 'staple'
type TravelMode = 'walk' | 'bike' | 'drive'
type MapView = 'memo' | 'map' | 'route'
type NotifyType = 'success' | 'warning' | 'error' | 'info'

interface MemoItem {
  id: string
  name: string
  detail: string
  category?: MemoCategory
}

interface Store {
  id: string
  name: string
  address: string
  distance: string
  walk: string
  bike: string
  drive: string
  hours: string
  status: string
  tag: string
  sx: number
  sy: number
}

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    items: MemoItem[]
    city?: string
    weatherSummary?: string
  }>(),
  {
    city: '当前位置',
    weatherSummary: '',
  },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: boolean): void
}>()

const open = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const view = ref<MapView>('memo')
const checkedIds = ref<string[]>([])
const selectedStoreId = ref('')
const travelMode = ref<TravelMode>('walk')
const externalNotice = ref('')
const toast = ref<{ message: string; type: NotifyType } | null>(null)
let toastTimer: ReturnType<typeof setTimeout> | undefined

const cityLabel = computed(() => (props.city || '').trim() || '当前位置')

const stores = computed<Store[]>(() => {
  const city = cityLabel.value
  return [
    {
      id: 'fresh-neighbor',
      name: '鲜邻生活超市',
      address: `${city} · 幸福里社区商业街 1F`,
      distance: '350m',
      walk: '5 分钟',
      bike: '2 分钟',
      drive: '3 分钟',
      hours: '07:30-22:00',
      status: '营业中',
      tag: '社区店 · 生鲜齐全',
      sx: 188,
      sy: 152,
    },
    {
      id: 'yonghui',
      name: '永辉超市',
      address: `${city} · 阳光生活广场 B1`,
      distance: '820m',
      walk: '12 分钟',
      bike: '4 分钟',
      drive: '5 分钟',
      hours: '08:00-22:30',
      status: '营业中',
      tag: '生活广场 · 品类全',
      sx: 365,
      sy: 82,
    },
    {
      id: 'hema',
      name: '盒马鲜生',
      address: `${city} · 万象汇购物中心 2F`,
      distance: '1.4km',
      walk: '20 分钟',
      bike: '6 分钟',
      drive: '8 分钟',
      hours: '09:00-22:00',
      status: '营业中',
      tag: '商圈店 · 可配送',
      sx: 502,
      sy: 170,
    },
  ]
})

const selectedStore = computed(
  () => stores.value.find((store) => store.id === selectedStoreId.value) || stores.value[0],
)

const travelOptions: Array<{ key: TravelMode; label: string; icon: string }> = [
  { key: 'walk', label: '步行', icon: '🚶' },
  { key: 'bike', label: '骑行', icon: '🚲' },
  { key: 'drive', label: '驾车', icon: '🚗' },
]

watch(
  () => props.modelValue,
  (visible) => {
    if (!visible) return
    checkedIds.value = []
    view.value = 'memo'
    selectedStoreId.value = ''
    travelMode.value = 'walk'
    externalNotice.value = ''
  },
)

const doneCount = computed(() => props.items.filter((item) => checkedIds.value.includes(item.id)).length)
const progress = computed(() => {
  if (!props.items.length) return 0
  return Math.round((doneCount.value / props.items.length) * 100)
})

const categoryCounts = computed(() => {
  const counts: Record<MemoCategory, number> = { fresh: 0, grain: 0, staple: 0 }
  props.items.forEach((item) => {
    counts[item.category || 'fresh'] += 1
  })
  return counts
})

const scopeChips = computed(() => [
  {
    key: 'fresh' as const,
    icon: '🥬',
    label: categoryCounts.value.fresh ? `生鲜缺${categoryCounts.value.fresh}项` : '生鲜已备齐',
  },
  {
    key: 'grain' as const,
    icon: '🍚',
    label: categoryCounts.value.grain
      ? `主食杂粮缺${categoryCounts.value.grain}项`
      : '主食杂粮已备齐',
  },
  {
    key: 'staple' as const,
    icon: '🧂',
    label: categoryCounts.value.staple
      ? `常备调料缺${categoryCounts.value.staple}项`
      : '常备调料已备齐',
  },
])

const scopeNote = computed(() => {
  if (categoryCounts.value.fresh === 0 && props.items.length > 0) {
    return '口径说明：线上「生鲜补购」只统计生鲜；主食杂粮和常备调料单独计算，因此会出现“生鲜已备齐”但线下仍有待买项。'
  }
  return `口径说明：生鲜、主食杂粮、常备调料分开统计；线下备忘录共${props.items.length}项。`
})

const dialogTitle = computed(() => {
  if (view.value === 'map') return '附近商超地图'
  if (view.value === 'route') return '导航详情'
  return '线下采购备忘录'
})

const dialogWidth = computed(() => (view.value === 'memo' ? 'min(94vw, 540px)' : 'min(96vw, 660px)'))

const searchKeyword = computed(() => `${cityLabel.value} ${selectedStore.value?.name || '超市'}`)

const routeSteps = computed(() => {
  if (!selectedStoreId.value) return []
  const store = selectedStore.value
  const city = cityLabel.value
  if (travelMode.value === 'bike') {
    return [
      `从家骑出社区南门，沿幸福路向东骑行约 400m。`,
      `在阳光生活广场路口右转，继续沿辅路骑行约 150m。`,
      `将车停放在「${store.name}」门口非机动车区。`,
      `到达 ${store.name}（${store.address}），全程约 ${store.distance}，骑行约 ${store.bike}。`,
    ]
  }
  if (travelMode.value === 'drive') {
    return [
      `从家驶出地库，沿${city}幸福路向东行驶约 600m。`,
      `在生活广场路口右转，进入商场辅路。`,
      `驶入「${store.name}」地下停车场 B1，按指示停放。`,
      `从停车场电梯上到门店楼层，到达 ${store.name}（${store.address}），驾车约 ${store.drive}。`,
    ]
  }
  return [
    `从家出发，沿社区步道向东步行约 180m，到幸福路路口。`,
    `左转进入${city}幸福里商业街，沿街直行约 120m。`,
    `看到「${store.name}」招牌后右转，步行约 50m。`,
    `到达 ${store.name}（${store.address}），全程约 ${store.distance}，步行约 ${store.walk}。`,
  ]
})

const activeTravelLabel = computed(
  () => travelOptions.find((option) => option.key === travelMode.value)?.label || '步行',
)

const backLabel = computed(() =>
  view.value === 'route' ? '← 关闭导航，返回线下采购备忘录' : '← 关闭地图，返回线下采购备忘录',
)

function storeTime(store: Store, mode: TravelMode): string {
  if (mode === 'bike') return store.bike
  if (mode === 'drive') return store.drive
  return store.walk
}

function pinStyle(store: Store) {
  return {
    left: `${(store.sx / 600) * 100}%`,
    top: `${(store.sy / 260) * 100}%`,
  }
}

function categoryLabel(category?: MemoCategory): string {
  if (category === 'grain') return '主食杂粮'
  if (category === 'staple') return '常备调料'
  return '生鲜'
}

function toggle(id: string) {
  if (checkedIds.value.includes(id)) {
    checkedIds.value = checkedIds.value.filter((value) => value !== id)
  } else {
    checkedIds.value = [...checkedIds.value, id]
  }
}

function markAllPurchased() {
  checkedIds.value = props.items.map((item) => item.id)
  notify('已标记为已到店/已购买，仅更新备忘录', 'success')
}

function memoText(): string {
  const lines = [
    '【智膳AI · 线下采购备忘录】',
    `城市：${cityLabel.value}`,
    `分类口径：${scopeChips.value.map((chip) => chip.label).join(' / ')}`,
    `采购进度：${doneCount.value}/${props.items.length}`,
    '',
    ...props.items.map(
      (item) =>
        `${checkedIds.value.includes(item.id) ? '☑' : '☐'} [${categoryLabel(item.category)}] ${item.name} ${item.detail}`,
    ),
    '',
    '说明：这是线下采购备忘录，勾选不会扣库存，也不会触发线上结算。',
  ]
  return lines.join('\n')
}

/** 地图/备忘录内的反馈统一走单条轻量 Toast，任何操作都只保留一条。 */
function notify(message: string, type: NotifyType = 'success') {
  toast.value = { message, type }
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value = null
    toastTimer = undefined
  }, 2200)
}

function toastIcon(type: NotifyType): string {
  if (type === 'warning') return '⚠️'
  if (type === 'error') return '⚠️'
  if (type === 'info') return 'ℹ️'
  return '✅'
}

onBeforeUnmount(() => {
  if (toastTimer) clearTimeout(toastTimer)
})

async function copyValue(text: string): Promise<boolean> {
  if (!text) return false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 浏览器拒绝剪贴板权限时走 textarea 兜底。
  }
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', 'readonly')
  textarea.style.position = 'fixed'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  textarea.select()
  let copied = false
  try {
    copied = document.execCommand('copy')
  } catch {
    copied = false
  }
  document.body.removeChild(textarea)
  return copied
}

async function copyText() {
  const copied = await copyValue(memoText())
  if (copied) {
    notify('线下采购清单已复制，可发给家人', 'success')
  } else {
    notify('复制失败，请手动选择清单文本', 'error')
  }
}

async function copyAddress() {
  const copied = await copyValue(selectedStore.value?.address || '')
  if (copied) {
    notify('门店地址已复制', 'success')
  } else {
    notify('地址复制失败，请稍后重试', 'error')
  }
}

async function copySearchKeyword() {
  const copied = await copyValue(searchKeyword.value)
  if (copied) {
    notify('搜索关键词已复制，可粘贴到地图 App', 'success')
  } else {
    notify('关键词复制失败，请稍后重试', 'error')
  }
}

function openMap() {
  view.value = 'map'
  selectedStoreId.value = ''
  externalNotice.value = ''
}

function openRoute(store: Store) {
  selectedStoreId.value = store.id
  travelMode.value = 'walk'
  externalNotice.value = ''
  view.value = 'route'
}

function backToMemo() {
  view.value = 'memo'
  externalNotice.value = ''
}

function backToMap() {
  view.value = 'map'
  externalNotice.value = ''
}

function openExternalMap(provider: 'amap' | 'baidu') {
  const keyword = searchKeyword.value
  const providerLabel = provider === 'amap' ? '高德' : '百度'
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    externalNotice.value = '当前为演示导航模式，可复制地址或搜索关键词到地图 App 打开。'
    notify('当前网络离线，已保留演示导航', 'warning')
    return
  }
  const url =
    provider === 'amap'
      ? `https://uri.amap.com/search?keyword=${encodeURIComponent(keyword)}&view=map&callnative=1`
      : `https://map.baidu.com/search/${encodeURIComponent(keyword)}`
  let win: Window | null = null
  try {
    win = window.open(url, '_blank')
  } catch {
    win = null
  }
  if (!win) {
    externalNotice.value = '当前为演示导航模式，可复制地址或搜索关键词到地图 App 打开。'
    notify('外部地图未打开，已保留演示导航', 'warning')
    return
  }
  try {
    win.opener = null
  } catch {
    // 某些浏览器禁止修改新窗口的 opener，不影响演示面板。
  }
  externalNotice.value = `已尝试打开${providerLabel}地图；若设备未安装地图 App 或无法联网，可复制地址或搜索关键词。`
  notify(`已尝试打开${providerLabel}地图`, 'success')
}
</script>

<template>
  <el-dialog
    v-model="open"
    :title="dialogTitle"
    :width="dialogWidth"
    append-to-body
    class="offline-memo-dialog"
  >
    <template v-if="view === 'memo'">
      <div class="memo-hero">
        <div class="memo-emoji">🏪</div>
        <div>
          <span class="memo-kicker">OFFLINE SHOPPING</span>
          <h3>附近超市 · 边走边买</h3>
          <p>看到一样勾一样，买完再回来线上补。</p>
        </div>
      </div>

      <div class="memo-scope">
        <span
          v-for="chip in scopeChips"
          :key="chip.key"
          class="memo-scope-chip"
          :class="chip.key"
        >
          <span aria-hidden="true">{{ chip.icon }}</span>{{ chip.label }}
        </span>
        <span class="memo-scope-total">线下备忘录共{{ items.length }}项</span>
      </div>
      <p class="memo-scope-note">{{ scopeNote }}</p>

      <div class="memo-progress">
        <div class="memo-progress-head">
          <span>采购进度</span>
          <strong>{{ doneCount }}/{{ items.length }}</strong>
        </div>
        <el-progress :percentage="progress" :show-text="false" :stroke-width="7" color="#2f9b78" />
      </div>

      <div v-if="items.length" class="memo-list">
        <div v-for="item in items" :key="item.id" class="memo-row" :class="{ done: checkedIds.includes(item.id) }">
          <el-checkbox
            :model-value="checkedIds.includes(item.id)"
            @update:model-value="toggle(item.id)"
          />
          <div class="memo-main">
            <span class="memo-category" :class="item.category || 'fresh'">{{ categoryLabel(item.category) }}</span>
            <strong>{{ item.name }}</strong>
            <span>{{ item.detail }}</span>
          </div>
          <span class="memo-state">{{ checkedIds.includes(item.id) ? '已买' : '待买' }}</span>
        </div>
      </div>
      <p v-else class="memo-empty">当前没有需要线下采购的食材。</p>

      <p class="memo-note">这是线下采购备忘录，勾选不会扣库存，也不会触发线上结算。</p>
    </template>

    <template v-else-if="view === 'map'">
      <div class="map-hero">
        <div>
          <span class="map-kicker">NEARBY STORES · 演示数据</span>
          <h3>{{ cityLabel }} · 附近商超</h3>
          <p v-if="weatherSummary">{{ weatherSummary }} · 定位跟随全局城市</p>
          <p v-else>定位跟随全局城市设置</p>
        </div>
        <span class="map-demo-badge">演示导航</span>
      </div>

      <div class="map-canvas" aria-label="附近商超示意地图">
        <svg viewBox="0 0 600 260" preserveAspectRatio="none" aria-hidden="true">
          <rect width="600" height="260" fill="#eaf5ec" />
          <path d="M-20 205 C110 175, 210 220, 330 185 S520 140, 650 170" fill="none" stroke="#d6e9dc" stroke-width="42" />
          <path d="M-20 205 C110 175, 210 220, 330 185 S520 140, 650 170" fill="none" stroke="#ffffff" stroke-width="24" />
          <path d="M120 -20 C150 55, 205 90, 300 120 S420 210, 440 290" fill="none" stroke="#d6e9dc" stroke-width="30" />
          <path d="M120 -20 C150 55, 205 90, 300 120 S420 210, 440 290" fill="none" stroke="#ffffff" stroke-width="16" />
          <path d="M-20 80 C100 95, 180 55, 290 72 S470 110, 630 70" fill="none" stroke="#dcece0" stroke-width="22" />
          <line
            v-for="store in stores"
            :key="`line-${store.id}`"
            x1="110"
            y1="195"
            :x2="store.sx"
            :y2="store.sy"
            class="map-route-line"
            :class="{ active: selectedStoreId === store.id }"
          />
          <circle cx="110" cy="195" r="24" fill="#2f9b78" opacity="0.14" />
        </svg>

        <span class="map-home-pin" aria-label="当前位置，家">
          <b>🏠</b>
          <em>当前位置（家）</em>
        </span>

        <button
          v-for="store in stores"
          :key="store.id"
          type="button"
          class="map-store-pin"
          :class="{ active: selectedStoreId === store.id }"
          :style="pinStyle(store)"
          :aria-label="`查看 ${store.name} 路线`"
          @click="openRoute(store)"
        >
          <b>🏪</b>
          <em>{{ store.name }}</em>
        </button>
        <span class="map-scale">示意图 · 非真实比例</span>
      </div>

      <p class="map-demo-note">
        <span>演示导航</span>当前为演示导航模式，可复制地址或搜索关键词到地图 App 打开。
      </p>

      <div class="store-list">
        <button
          v-for="store in stores"
          :key="store.id"
          type="button"
          class="store-card"
          @click="openRoute(store)"
        >
          <span class="store-card-top">
            <strong>🏪 {{ store.name }}</strong>
            <i>{{ store.status }}</i>
          </span>
          <span class="store-address">{{ store.address }}</span>
          <span class="store-meta">
            <b>📍 {{ store.distance }}</b>
            <b>🚶 {{ store.walk }}</b>
            <b>🚲 {{ store.bike }}</b>
          </span>
          <span class="store-card-foot">
            <em>{{ store.tag }} · {{ store.hours }}</em>
            <strong>查看路线 →</strong>
          </span>
        </button>
      </div>
    </template>

    <template v-else>
      <div class="route-head">
        <button type="button" class="route-back" @click="backToMap">← 商超列表</button>
        <h3>{{ selectedStore.name }}</h3>
        <p>{{ selectedStore.address }}</p>
        <div class="store-meta">
          <b>● {{ selectedStore.status }}</b>
          <b>📍 {{ selectedStore.distance }}</b>
          <b>🕒 {{ selectedStore.hours }}</b>
        </div>
      </div>

      <div class="mode-tabs" role="tablist" aria-label="出行方式">
        <button
          v-for="option in travelOptions"
          :key="option.key"
          type="button"
          class="mode-tab"
          :class="{ active: travelMode === option.key }"
          role="tab"
          :aria-selected="travelMode === option.key"
          @click="travelMode = option.key"
        >
          <span aria-hidden="true">{{ option.icon }}</span>
          {{ option.label }}
          <small>{{ storeTime(selectedStore, option.key) }}</small>
        </button>
      </div>

      <ol class="route-steps">
        <li v-for="(step, index) in routeSteps" :key="step">
          <span>{{ index + 1 }}</span>
          <p>{{ step }}</p>
        </li>
      </ol>
      <p class="route-arrival">预计{{ activeTravelLabel }} {{ storeTime(selectedStore, travelMode) }} · 全程约 {{ selectedStore.distance }}</p>

      <div class="map-actions">
        <el-button type="primary" @click="openExternalMap('amap')">🗺️ 在高德地图打开</el-button>
        <el-button @click="openExternalMap('baidu')">百度地图</el-button>
        <el-button @click="copyAddress">复制地址</el-button>
        <el-button @click="copySearchKeyword">复制搜索关键词</el-button>
      </div>

      <p class="map-demo-note">
        <span>演示导航</span>当前为演示导航模式，可复制地址或搜索关键词到地图 App 打开。
      </p>
      <p v-if="externalNotice" class="map-fallback">{{ externalNotice }}</p>
    </template>

    <section v-if="view !== 'memo'" class="map-pick-panel">
      <div class="map-pick-head">
        <strong>到店勾选</strong>
        <span>{{ doneCount }}/{{ items.length }}</span>
      </div>
      <p>勾选只更新备忘录，不扣库存、不触发线上结算。</p>
      <div class="map-pick-list">
        <label v-for="item in items" :key="item.id" class="map-pick-item" :class="{ done: checkedIds.includes(item.id) }">
          <input
            type="checkbox"
            :checked="checkedIds.includes(item.id)"
            @change="toggle(item.id)"
          />
          <span>{{ item.name }}</span>
          <em>{{ item.detail }}</em>
        </label>
      </div>
    </section>

    <template #footer>
      <template v-if="view === 'memo'">
        <el-button type="primary" class="memo-map-button" @click="openMap">🗺️ 唤起地图导航（演示）</el-button>
        <el-button type="success" class="memo-copy-button" @click="copyText">📋 复制清单文本</el-button>
        <el-button text @click="open = false">关闭</el-button>
      </template>
      <template v-else>
        <el-button
          type="success"
          plain
          class="memo-mark-button"
          :disabled="!items.length || doneCount === items.length"
          @click="markAllPurchased"
        >
          ✅ 标记已到店 / 已购买
        </el-button>
        <el-button type="primary" class="memo-map-button" @click="backToMemo">{{ backLabel }}</el-button>
      </template>
    </template>
  </el-dialog>

  <Teleport to="body">
    <Transition name="offline-toast">
      <div
        v-if="toast"
        class="offline-inline-toast"
        :class="toast.type"
        role="status"
        aria-live="polite"
      >
        <span class="offline-toast-icon" aria-hidden="true">{{ toastIcon(toast.type) }}</span>
        <span>{{ toast.message }}</span>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
:global(.offline-memo-dialog) {
  display: flex;
  flex-direction: column;
  max-height: calc(100vh - var(--kitchen-hud-bottom, 62px) - 20px);
  margin-top: 8px !important;
  overflow: hidden;
  border: 1px solid rgba(151, 190, 168, 0.38) !important;
  border-radius: 22px !important;
  background:
    radial-gradient(circle at 96% 0%, rgba(255, 244, 214, 0.66), transparent 34%),
    linear-gradient(155deg, #fffdf7, #f2faf4 62%, #eef7ef) !important;
  box-shadow: 0 28px 80px rgba(31, 70, 51, 0.24) !important;
}

:global(.offline-memo-dialog .el-dialog__header) {
  flex: 0 0 auto;
  padding: 18px 20px 8px;
  margin: 0;
}

:global(.offline-memo-dialog .el-dialog__title) {
  color: #173e32;
  font-size: 17px;
  font-weight: 800;
}

:global(.offline-memo-dialog .el-dialog__body) {
  flex: 1 1 auto;
  min-height: 0;
  max-height: none;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 8px 20px 14px;
}

:global(.offline-memo-dialog .el-dialog__footer) {
  flex: 0 0 auto;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
  padding: 10px 20px 16px;
  border-top: 1px solid rgba(151, 190, 168, 0.22);
  background: rgba(250, 255, 250, 0.8);
}

.offline-inline-toast {
  position: fixed;
  top: 18px;
  left: 50%;
  z-index: 3000;
  display: flex;
  align-items: center;
  gap: 7px;
  max-width: min(90vw, 420px);
  padding: 9px 13px;
  border: 1px solid #cfe3d8;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.98);
  box-shadow: 0 8px 24px rgba(31, 70, 51, 0.16);
  color: #27513f;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.45;
  pointer-events: none;
  transform: translateX(-50%);
}

.offline-inline-toast.warning {
  border-color: #ead9ac;
  background: #fffdf4;
  color: #725a20;
}

.offline-inline-toast.error {
  border-color: #edc8c3;
  background: #fff9f8;
  color: #82443b;
}

.offline-inline-toast.info {
  border-color: #cbdde9;
  background: #f8fcff;
  color: #365d70;
}

.offline-toast-icon {
  flex: none;
  font-size: 12px;
}

.offline-toast-enter-active,
.offline-toast-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.offline-toast-enter-from,
.offline-toast-leave-to {
  opacity: 0;
  transform: translate(-50%, -5px);
}

:global(.offline-memo-dialog .el-dialog__footer .el-button) {
  margin-left: 0;
}

.memo-hero {
  display: flex;
  gap: 12px;
  align-items: center;
  padding: 13px 14px;
  border-radius: 14px;
  background: linear-gradient(135deg, #eef8f1, #fbf7ec);
  border: 1px solid #dcece2;
}

.memo-emoji {
  flex: none;
  width: 48px;
  height: 48px;
  display: grid;
  place-items: center;
  border-radius: 13px;
  background: #fff;
  font-size: 27px;
  box-shadow: 0 4px 12px rgba(37, 91, 67, 0.08);
}

.memo-kicker,
.map-kicker {
  font-size: 9.5px;
  letter-spacing: 0.12em;
  color: #6d9483;
  font-weight: 700;
}

.memo-hero h3 {
  margin: 2px 0 3px;
  font-size: 17px;
  color: #1f3e31;
}

.memo-hero p {
  margin: 0;
  font-size: 11.5px;
  color: #6d887b;
}

.memo-scope {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 12px 0 5px;
}

.memo-scope-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 4px 8px;
  border-radius: 999px;
  border: 1px solid #d5e8dc;
  background: #f4fbf6;
  color: #2c6d53;
  font-size: 10.5px;
  font-weight: 700;
  line-height: 1.35;
}

.memo-scope-chip.grain {
  border-color: #eadfbe;
  background: #fff9e8;
  color: #7a6025;
}

.memo-scope-chip.staple {
  border-color: #ecdcc5;
  background: #fff8ed;
  color: #7e5c2d;
}

.memo-scope-total {
  display: inline-flex;
  align-items: center;
  padding: 4px 8px;
  border-radius: 999px;
  background: #e7f3ea;
  color: #2f6b51;
  font-size: 10.5px;
  font-weight: 800;
}

.memo-scope-note {
  margin: 0 0 10px;
  color: #778b7f;
  font-size: 10.5px;
  line-height: 1.55;
}

.memo-progress {
  margin: 10px 2px 10px;
}

.memo-progress-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 6px;
  color: #61796c;
  font-size: 11.5px;
}

.memo-progress-head strong {
  color: #267456;
  font-size: 12.5px;
}

.memo-list {
  display: grid;
  gap: 7px;
  max-height: 38vh;
  overflow: auto;
  padding-right: 2px;
}

.memo-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border: 1px solid #dcebe1;
  border-radius: 10px;
  background: #fff;
  transition: background 0.15s, border-color 0.15s;
}

.memo-row.done {
  background: #f3faf5;
  border-color: #cbe6d6;
}

.memo-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.memo-category {
  align-self: flex-start;
  padding: 1px 5px;
  border-radius: 5px;
  background: #eef7f1;
  color: #34785b;
  font-size: 9px;
  font-weight: 800;
  line-height: 1.5;
}

.memo-category.grain {
  background: #fff5dc;
  color: #785c1f;
}

.memo-category.staple {
  background: #fff0df;
  color: #7e5523;
}

.memo-main strong {
  font-size: 13px;
  color: #263f33;
}

.memo-row.done .memo-main strong {
  color: #83998d;
  text-decoration: line-through;
}

.memo-main span:not(.memo-category) {
  font-size: 10.5px;
  color: #71877b;
  line-height: 1.5;
}

.memo-state {
  margin-left: auto;
  flex: none;
  font-size: 10px;
  color: #7b9185;
  background: #f3f7f4;
  border-radius: 999px;
  padding: 2px 7px;
}

.memo-row.done .memo-state {
  color: #2f7a60;
  background: #e4f3e9;
}

.memo-empty {
  margin: 20px 0;
  color: #7d9185;
  text-align: center;
}

.memo-note {
  margin: 12px 0 0;
  color: #7f9488;
  font-size: 11px;
  line-height: 1.6;
}

.map-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.map-hero h3 {
  margin: 2px 0 3px;
  color: #1d3f31;
  font-size: 19px;
}

.map-hero p {
  margin: 0;
  color: #648174;
  font-size: 11px;
}

.map-demo-badge {
  flex: none;
  padding: 4px 8px;
  border-radius: 999px;
  background: #e5f3e9;
  color: #2d7054;
  font-size: 10px;
  font-weight: 800;
}

.map-canvas {
  position: relative;
  height: 228px;
  overflow: hidden;
  border: 1px solid #c9e2d1;
  border-radius: 16px;
  background: #eaf5ec;
}

.map-canvas svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.map-route-line {
  stroke: rgba(66, 130, 99, 0.3);
  stroke-width: 2;
  stroke-dasharray: 5 5;
}

.map-route-line.active {
  stroke: #2f9b78;
  stroke-width: 4;
  stroke-dasharray: none;
}

.map-home-pin {
  position: absolute;
  left: 18.3%;
  top: 75%;
  transform: translate(-50%, -100%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  pointer-events: none;
}

.map-home-pin b {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 3px solid #fff;
  background: #2f9b78;
  box-shadow: 0 5px 14px rgba(28, 91, 65, 0.3);
  font-size: 15px;
}

.map-home-pin em,
.map-store-pin em {
  padding: 2px 6px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.94);
  color: #285b45;
  font-size: 9.5px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.4;
  white-space: nowrap;
  box-shadow: 0 2px 7px rgba(33, 79, 57, 0.12);
}

.map-store-pin {
  position: absolute;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 0;
  border: 0;
  background: transparent;
  transform: translate(-50%, -100%);
  cursor: pointer;
  font: inherit;
}

.map-store-pin b {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 10px 10px 10px 2px;
  border: 2px solid #fff;
  background: #fff3d8;
  box-shadow: 0 4px 12px rgba(88, 67, 25, 0.2);
  font-size: 14px;
  transition: transform 0.15s, background 0.15s;
}

.map-store-pin:hover b,
.map-store-pin.active b {
  background: #dff3e6;
  transform: translateY(-2px);
}

.map-store-pin:focus-visible {
  outline: 3px solid rgba(47, 155, 120, 0.42);
  outline-offset: 3px;
  border-radius: 8px;
}

.map-scale {
  position: absolute;
  right: 8px;
  bottom: 7px;
  padding: 2px 5px;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.8);
  color: #6a8577;
  font-size: 9px;
}

.map-demo-note {
  display: flex;
  align-items: flex-start;
  gap: 5px;
  margin: 8px 0 10px;
  padding: 7px 9px;
  border: 1px dashed #c6dfd0;
  border-radius: 9px;
  background: #f6fcf7;
  color: #577263;
  font-size: 10.5px;
  line-height: 1.55;
}

.map-demo-note span {
  flex: none;
  padding: 1px 5px;
  border-radius: 4px;
  background: #e0f1e5;
  color: #2e7053;
  font-size: 9px;
  font-weight: 800;
}

.store-list {
  display: grid;
  gap: 7px;
}

.store-card {
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: 100%;
  padding: 10px 11px;
  border: 1px solid #d8e9de;
  border-radius: 11px;
  background: #fff;
  color: #324f3f;
  text-align: left;
  font: inherit;
  cursor: pointer;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}

.store-card:hover {
  border-color: #76b294;
  box-shadow: 0 6px 16px rgba(47, 108, 78, 0.1);
  transform: translateY(-1px);
}

.store-card:focus-visible {
  outline: 3px solid rgba(47, 155, 120, 0.34);
  outline-offset: 2px;
}

.store-card-top,
.store-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.store-card-top strong {
  color: #1f4634;
  font-size: 13px;
}

.store-card-top i {
  flex: none;
  padding: 2px 6px;
  border-radius: 999px;
  background: #e5f5e9;
  color: #2d7a57;
  font-size: 9.5px;
  font-style: normal;
  font-weight: 800;
}

.store-address {
  color: #60796b;
  font-size: 10.5px;
  line-height: 1.45;
}

.store-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
}

.store-meta b {
  color: #3e7058;
  font-size: 10px;
  font-weight: 650;
}

.store-card-foot em {
  color: #829589;
  font-size: 9.5px;
  font-style: normal;
}

.store-card-foot strong {
  flex: none;
  color: #2b7456;
  font-size: 10.5px;
}

.route-head {
  padding: 12px 13px;
  border: 1px solid #d7e9dd;
  border-radius: 13px;
  background: #f8fdf9;
}

.route-back {
  padding: 0;
  border: 0;
  background: transparent;
  color: #2d7558;
  font: inherit;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}

.route-head h3 {
  margin: 5px 0 3px;
  color: #1d4231;
  font-size: 18px;
}

.route-head p {
  margin: 0 0 7px;
  color: #5f7b6d;
  font-size: 11px;
  line-height: 1.5;
}

.mode-tabs {
  display: flex;
  gap: 6px;
  margin: 11px 0;
}

.mode-tab {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 0;
  min-height: 38px;
  padding: 5px 8px;
  border: 1px solid #d3e4d9;
  border-radius: 9px;
  background: #fff;
  color: #527263;
  font: inherit;
  font-size: 11px;
  font-weight: 700;
  cursor: pointer;
}

.mode-tab small {
  color: #7d9587;
  font-size: 9px;
  font-weight: 500;
}

.mode-tab.active {
  border-color: #2f8b6b;
  background: #e7f7ed;
  color: #1f684c;
  box-shadow: inset 0 0 0 1px rgba(47, 139, 107, 0.16);
}

.mode-tab:focus-visible {
  outline: 3px solid rgba(47, 155, 120, 0.34);
  outline-offset: 2px;
}

.route-steps {
  display: grid;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.route-steps li {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 7px 8px;
  border-bottom: 1px dashed #dfece4;
}

.route-steps li > span {
  display: grid;
  place-items: center;
  flex: none;
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #e1f2e7;
  color: #2b7154;
  font-size: 9.5px;
  font-weight: 800;
}

.route-steps p {
  margin: 0;
  color: #3d5849;
  font-size: 11px;
  line-height: 1.55;
}

.route-arrival {
  margin: 10px 0;
  color: #2f7055;
  font-size: 11px;
  font-weight: 700;
}

.map-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin: 10px 0;
}

.map-actions :deep(.el-button) {
  margin-left: 0;
}

.map-fallback {
  margin: 8px 0;
  padding: 7px 9px;
  border-radius: 8px;
  background: #fff8e8;
  color: #7c5d25;
  font-size: 10.5px;
  line-height: 1.5;
}

.map-pick-panel {
  margin-top: 12px;
  padding: 10px 11px;
  border: 1px solid #d6e8dc;
  border-radius: 12px;
  background: #fbfefb;
}

.map-pick-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 3px;
}

.map-pick-head strong {
  color: #2c5a43;
  font-size: 12px;
}

.map-pick-head span {
  color: #2f7a5b;
  font-size: 11px;
  font-weight: 800;
}

.map-pick-panel > p {
  margin: 0 0 7px;
  color: #7b9183;
  font-size: 9.5px;
}

.map-pick-list {
  display: grid;
  gap: 5px;
}

.map-pick-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 5px 6px;
  border-radius: 7px;
  background: #fff;
  border: 1px solid #e5efe8;
  color: #3b5949;
  font-size: 10.5px;
  cursor: pointer;
}

.map-pick-item.done {
  background: #f0f9f3;
  border-color: #c9e6d4;
}

.map-pick-item input {
  width: 14px;
  height: 14px;
  accent-color: #2f8b6b;
  cursor: pointer;
}

.map-pick-item em {
  margin-left: auto;
  color: #81968a;
  font-size: 9.5px;
  font-style: normal;
  text-align: right;
}

.memo-map-button {
  min-height: 38px;
  font-weight: 800;
}

.memo-copy-button {
  min-height: 38px;
}

@media (max-width: 820px) {
  :global(.offline-memo-dialog) {
    margin-top: 8px !important;
  }
}

@media (max-width: 768px) {
  /* 线下备忘录/演示地图手机端全屏，底部按钮避开 Home 指示条。 */
  :global(.offline-memo-dialog) {
    width: 100vw !important;
    max-width: 100vw !important;
    height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100vh - var(--kitchen-hud-bottom, 62px));
    max-height: calc(100dvh - var(--kitchen-hud-bottom, 62px));
    margin: 0 !important;
    border-right: 0 !important;
    border-left: 0 !important;
    border-radius: 0 !important;
  }

  :global(.offline-memo-dialog .el-dialog__header) {
    padding: 14px 14px 8px;
  }

  :global(.offline-memo-dialog .el-dialog__body) {
    padding: 6px 14px 12px;
  }

  :global(.offline-memo-dialog .el-dialog__footer) {
    padding: 9px 14px calc(12px + env(safe-area-inset-bottom));
  }
}

@media (max-width: 560px) {

  :global(.offline-memo-dialog .el-dialog__footer) {
    flex-direction: column;
  }

  :global(.offline-memo-dialog .el-dialog__footer .el-button) {
    width: 100%;
  }

  .map-canvas {
    height: 190px;
  }

  .map-hero h3 {
    font-size: 17px;
  }

  .store-card-foot {
    align-items: flex-start;
    flex-direction: column;
    gap: 3px;
  }

  .mode-tab {
    flex-direction: column;
    gap: 1px;
  }

  .mode-tab small {
    font-size: 8.5px;
  }

  .map-pick-item {
    flex-wrap: wrap;
  }

  .map-pick-item em {
    width: 100%;
    margin-left: 21px;
    text-align: left;
  }
}
</style>
