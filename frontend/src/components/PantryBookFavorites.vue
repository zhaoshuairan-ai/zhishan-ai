<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { favoriteApi } from '@/api'
import { ApiError } from '@/api/client'
import type { FavoriteRecipe, RecipePlan } from '@/api/types'

type RecipeData = Record<string, unknown> & {
  ingredients?: Array<{ name?: string; amount?: string } | string>
  main_ingredients?: Array<{ name?: string; amount?: string } | string>
  nutrition?: { energy_kcal?: number; [key: string]: unknown }
  steps?: string[]
  tips?: string
  versions?: Record<string, { steps?: string[]; tips?: string }>
}

const props = withDefaults(
  defineProps<{
    plan?: RecipePlan | null
    count?: number
  }>(),
  {
    plan: null,
    count: 0,
  },
)

const emit = defineEmits<{
  scheduled: [payload: { plan: RecipePlan; favorite: FavoriteRecipe; message: string }]
  purchase: [payload: { id: number; name: string }]
  removed: [payload: { id: number; name: string }]
  changed: []
}>()

const items = ref<FavoriteRecipe[]>([])
const loading = ref(true)
const errorMessage = ref('')
const keyword = ref('')
const scheduling = ref<number | null>(null)
const confirmingId = ref<number | null>(null)
const removing = ref<number | null>(null)
const expandedId = ref<number | null>(null)
const scheduledNote = ref<{ name: string; missing: number; id: number } | null>(null)
const lastRemoved = ref<FavoriteRecipe | null>(null)
const undoing = ref(false)

function dataOf(item: FavoriteRecipe): RecipeData {
  return (item.recipe_data || {}) as RecipeData
}

function energyOf(item: FavoriteRecipe): number {
  const direct = Number(item.energy_kcal || 0)
  if (Number.isFinite(direct) && direct > 0) return Math.round(direct)
  const data = dataOf(item)
  const value = Number(data.nutrition?.energy_kcal || 0)
  return Number.isFinite(value) && value > 0 ? Math.round(value) : 0
}

function calorieLabel(item: FavoriteRecipe): { main: string; sub: string } {
  const energy = energyOf(item)
  if (!energy) return { main: '热量待估算', sub: '按食材明细核算' }
  if (energy >= 900) {
    const portions = Math.max(2, Math.round(energy / 550))
    const perPortion = Math.round(energy / portions)
    return {
      main: `整锅约 ${energy} kcal`,
      sub: `约 ${portions} 份 · 每份约 ${perPortion} kcal`,
    }
  }
  return { main: `每份 ${energy} kcal`, sub: '按 1 人份估算' }
}

function mainIngredients(item: FavoriteRecipe): Array<{ name: string; amount: string }> {
  if (item.main_ingredients?.length) return item.main_ingredients
  const data = dataOf(item)
  const raw = data.main_ingredients || data.ingredients || []
  return raw
    .map((entry) => {
      if (typeof entry === 'string') {
        const [name, ...rest] = entry.split(/\s+/)
        return { name: name || entry, amount: rest.join(' ') }
      }
      return { name: String(entry.name || ''), amount: String(entry.amount || '') }
    })
    .filter((entry) => entry.name)
}

function stepList(item: FavoriteRecipe): string[] {
  const data = dataOf(item)
  const direct = Array.isArray(data.steps) ? data.steps : []
  if (direct.length) return direct.map(String)
  const versions = data.versions || {}
  return (versions.novice?.steps || versions.chef?.steps || []).map(String)
}

function tipsOf(item: FavoriteRecipe): string {
  const data = dataOf(item)
  return String(data.tips || data.versions?.novice?.tips || '')
}

function searchText(item: FavoriteRecipe): string {
  return [
    item.recipe_name,
    ...mainIngredients(item).map((entry) => entry.name),
  ]
    .join(' ')
    .toLowerCase()
}

const filteredItems = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  if (!needle) return items.value
  return items.value.filter((item) => searchText(item).includes(needle))
})

const inPlanNames = computed(() => new Set((props.plan?.meals || []).map((meal) => String(meal.name || '').trim())))

function inPlan(item: FavoriteRecipe): boolean {
  return inPlanNames.value.has(item.recipe_name)
}

function toggleDetail(item: FavoriteRecipe) {
  expandedId.value = expandedId.value === item.id ? null : item.id
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await favoriteApi.list()
    items.value = result.items
    emit('changed')
  } catch (error) {
    errorMessage.value = (error as ApiError).message || '收藏加载失败'
  } finally {
    loading.value = false
  }
}

async function schedule(item: FavoriteRecipe) {
  if (scheduling.value) return
  if (inPlan(item)) {
    ElMessage.info(`「${item.recipe_name}」已在今日方案中，不会重复加入`)
    return
  }
  scheduling.value = item.id
  try {
    const result = await favoriteApi.schedule(item.id)
    scheduledNote.value = {
      id: item.id,
      name: item.recipe_name,
      missing: item.missing.length,
    }
    emit('scheduled', {
      plan: result.plan,
      favorite: result.favorite || item,
      message: result.message || `「${item.recipe_name}」已加入今日排期`,
    })
    ElMessage.success(result.message || `「${item.recipe_name}」已加入今日排期`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '加入今日排期失败')
  } finally {
    scheduling.value = null
  }
}

function requestRemove(item: FavoriteRecipe) {
  confirmingId.value = item.id
}

async function remove(item: FavoriteRecipe) {
  removing.value = item.id
  try {
    await favoriteApi.remove(item.id)
    lastRemoved.value = item
    items.value = items.value.filter((entry) => entry.id !== item.id)
    if (expandedId.value === item.id) expandedId.value = null
    if (scheduledNote.value?.id === item.id) scheduledNote.value = null
    confirmingId.value = null
    emit('removed', { id: item.id, name: item.recipe_name })
    emit('changed')
    ElMessage.success('已取消收藏')
  } catch (error) {
    ElMessage.error((error as ApiError).message || '取消收藏失败')
  } finally {
    removing.value = null
  }
}

async function undoRemove() {
  const item = lastRemoved.value
  if (!item || undoing.value) return
  undoing.value = true
  try {
    await favoriteApi.add(item.recipe_name, item.recipe_data || {})
    lastRemoved.value = null
    await load()
    ElMessage.success(`已恢复收藏「${item.recipe_name}」`)
  } catch (error) {
    ElMessage.error((error as ApiError).message || '恢复收藏失败')
  } finally {
    undoing.value = false
  }
}

function purchase(item: FavoriteRecipe) {
  emit('purchase', { id: item.id, name: item.recipe_name })
}

function purchaseScheduled() {
  const note = scheduledNote.value
  if (!note) return
  emit('purchase', { id: note.id, name: note.name })
}

onMounted(load)
</script>

<template>
  <div class="book-favorites-shell">
    <header class="favorites-head">
      <div>
        <span class="favorites-kicker">MY RECIPE COLLECTION</span>
        <h2>我的收藏</h2>
        <p>把喜欢的味道收进家庭菜谱，随时加入今日排期；收藏不会自动扣库存。</p>
      </div>
      <div class="favorites-head-side">
        <span class="favorites-total">{{ count || items.length }} 道</span>
        <button type="button" class="favorites-refresh" :disabled="loading" @click="load">
          {{ loading ? '同步中…' : '刷新' }}
        </button>
      </div>
    </header>

    <div class="favorites-toolbar">
      <label class="favorites-search">
        <span aria-hidden="true">🔍</span>
        <input
          v-model="keyword"
          type="search"
          autocomplete="off"
          placeholder="搜收藏菜名或食材，如红烧肉、五花肉"
          aria-label="搜索收藏菜名或食材"
        />
        <button v-if="keyword" type="button" aria-label="清空收藏搜索" @click="keyword = ''">×</button>
      </label>
      <span class="favorites-search-count">{{ filteredItems.length }} 道匹配</span>
    </div>

    <div v-if="errorMessage" class="favorites-error">{{ errorMessage }}</div>

    <div v-if="scheduledNote" class="favorites-scheduled-note" role="status">
      <span>
        ✅ 「{{ scheduledNote.name }}」已加入今日排期，今日方案、总热量与营养采购已更新。
        <template v-if="scheduledNote.missing">
          还缺 {{ scheduledNote.missing }} 种食材，可去采购补充。
        </template>
      </span>
      <button type="button" @click="purchaseScheduled">
        {{ scheduledNote.missing ? '去采购' : '查看购物清单' }}
      </button>
      <button type="button" class="is-quiet" aria-label="关闭排期提示" @click="scheduledNote = null">×</button>
    </div>

    <div v-if="lastRemoved" class="favorites-scheduled-note is-removed" role="status">
      <span>已取消收藏「{{ lastRemoved.recipe_name }}」。</span>
      <button type="button" :disabled="undoing" @click="undoRemove">
        {{ undoing ? '恢复中…' : '撤销' }}
      </button>
      <button type="button" class="is-quiet" aria-label="关闭取消提示" @click="lastRemoved = null">×</button>
    </div>

    <div v-if="loading" class="favorites-loading">
      <div v-for="index in 3" :key="index" class="favorites-skeleton" />
    </div>

    <div v-else-if="!filteredItems.length" class="favorites-empty">
      <span aria-hidden="true">{{ items.length ? '🔍' : '🍽️' }}</span>
      <h3>{{ items.length ? '没有匹配的收藏' : '还没有收藏任何菜谱' }}</h3>
      <p v-if="items.length">换个菜名或食材关键词试试。</p>
      <p v-else>在今日菜谱或菜谱库里点「☆ 收藏」，喜欢的味道就会出现在这里。</p>
      <button v-if="keyword" type="button" @click="keyword = ''">清空搜索</button>
    </div>

    <div v-else class="favorites-grid">
      <article
        v-for="item in filteredItems"
        :key="item.id"
        class="favorite-card"
        :class="{ 'is-expanded': expandedId === item.id }"
      >
        <div class="favorite-card-head">
          <span class="favorite-dish-icon" aria-hidden="true">🍲</span>
          <div class="favorite-card-title">
            <div class="favorite-title-row">
              <h3>{{ item.recipe_name }}</h3>
              <span class="favorite-saved">⭐ 已收藏</span>
            </div>
            <div class="favorite-energy">
              <strong>🔥 {{ calorieLabel(item).main }}</strong>
              <span>{{ calorieLabel(item).sub }}</span>
            </div>
          </div>
        </div>

        <div class="favorite-ingredients">
          <span class="favorite-label">主要食材</span>
          <div class="favorite-ingredient-tags">
            <span
              v-for="ingredient in mainIngredients(item).slice(0, 6)"
              :key="`${ingredient.name}-${ingredient.amount}`"
            >
              {{ ingredient.name }}<small v-if="ingredient.amount"> {{ ingredient.amount }}</small>
            </span>
            <span v-if="!mainIngredients(item).length" class="is-muted">主料信息待补充</span>
          </div>
        </div>

        <div class="favorite-gap" :class="{ 'is-ready': !item.missing.length }">
          <template v-if="item.missing.length">
            <strong>⚠️ 缺少 {{ item.missing.length }} 种食材</strong>
            <button type="button" @click="purchase(item)">去采购</button>
          </template>
          <template v-else>
            <strong>✅ 家庭库存主料已齐</strong>
            <span>加入排期时不会直接扣库存</span>
          </template>
        </div>

        <div v-if="expandedId === item.id" class="favorite-detail">
          <section>
            <h4>主要食材</h4>
            <div class="favorite-detail-ingredients">
              <span v-for="ingredient in mainIngredients(item)" :key="`detail-${ingredient.name}`">
                {{ ingredient.name }} <strong>{{ ingredient.amount || '适量' }}</strong>
              </span>
            </div>
          </section>
          <section>
            <h4>详细步骤</h4>
            <ol v-if="stepList(item).length">
              <li v-for="(step, index) in stepList(item)" :key="`step-${index}`">{{ step }}</li>
            </ol>
            <p v-else class="is-muted">这条收藏暂时没有步骤，重新让 AI 生成一份即可查看。</p>
          </section>
          <section v-if="tipsOf(item)">
            <h4>小贴士</h4>
            <p class="favorite-tips">{{ tipsOf(item) }}</p>
          </section>
        </div>

        <div class="favorite-actions">
          <button
            type="button"
            class="favorite-btn primary"
            :disabled="scheduling === item.id || inPlan(item)"
            @click="schedule(item)"
          >
            <template v-if="inPlan(item)">✅ 已在今日方案</template>
            <template v-else-if="scheduling === item.id">正在加入…</template>
            <template v-else>📅 加入今日排期</template>
          </button>
          <button type="button" class="favorite-btn" @click="toggleDetail(item)">
            {{ expandedId === item.id ? '收起步骤' : '查看详细步骤' }}
          </button>
          <button type="button" class="favorite-btn" @click="purchase(item)">去采购 / 选规格</button>

          <div v-if="confirmingId === item.id" class="favorite-remove-confirm">
            <span>确认取消收藏？</span>
            <button type="button" class="is-danger" :disabled="removing === item.id" @click="remove(item)">
              {{ removing === item.id ? '取消中…' : '确认取消' }}
            </button>
            <button type="button" @click="confirmingId = null">保留</button>
          </div>
          <button v-else type="button" class="favorite-remove" @click="requestRemove(item)">
            🗑️ 取消收藏
          </button>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.book-favorites-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  gap: 10px;
  padding: 12px 16px 0;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.favorites-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  flex: 0 0 auto;
}

.favorites-kicker {
  color: #9a8b6e;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.16em;
}

.favorites-head h2 {
  margin: 3px 0 3px;
  color: #2f4a3b;
  font-size: 21px;
  font-weight: 900;
}

.favorites-head p {
  margin: 0;
  max-width: 560px;
  color: #7c8c7d;
  font-size: 11px;
  line-height: 1.65;
}

.favorites-head-side {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
}

.favorites-total {
  padding: 5px 9px;
  border-radius: 999px;
  color: #4b705c;
  font-size: 10px;
  font-weight: 700;
  background: rgba(226, 243, 232, 0.86);
}

.favorites-refresh {
  padding: 5px 10px;
  border: 1px solid rgba(133, 166, 140, 0.3);
  border-radius: 999px;
  color: #5e7866;
  font: inherit;
  font-size: 10px;
  cursor: pointer;
  background: rgba(255, 253, 246, 0.86);
}

.favorites-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.favorites-search {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 0;
  padding: 7px 10px;
  border: 1px solid rgba(143, 172, 148, 0.28);
  border-radius: 12px;
  background: rgba(255, 253, 247, 0.9);
}

.favorites-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: 0;
  color: #3b5947;
  font: inherit;
  font-size: 11px;
  background: transparent;
}

.favorites-search button {
  border: 0;
  color: #8b9c8e;
  font-size: 16px;
  cursor: pointer;
  background: transparent;
}

.favorites-search-count {
  flex: 0 0 auto;
  color: #8d9d8e;
  font-size: 9.5px;
}

.favorites-error {
  padding: 7px 9px;
  border-radius: 10px;
  color: #b24837;
  font-size: 11px;
  background: #fff0ec;
}

.favorites-scheduled-note {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid #cde8d8;
  border-radius: 12px;
  color: #326a50;
  font-size: 10.5px;
  line-height: 1.55;
  background: #effaf3;
}

.favorites-scheduled-note > span {
  flex: 1;
  min-width: 0;
}

.favorites-scheduled-note.is-removed {
  border-color: #eadfce;
  color: #776552;
  background: #fcf8ef;
}

.favorites-scheduled-note button {
  flex: 0 0 auto;
  padding: 4px 8px;
  border: 1px solid #a9d6bb;
  border-radius: 8px;
  color: #246347;
  font: inherit;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
  background: #fff;
}

.favorites-scheduled-note button.is-quiet {
  padding: 2px 4px;
  border: 0;
  color: #83a48f;
  font-size: 15px;
  background: transparent;
}

.favorites-loading,
.favorites-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  flex: 0 0 auto;
  padding-bottom: 12px;
}

.favorites-skeleton {
  height: 214px;
  border: 1px solid rgba(139, 168, 143, 0.16);
  border-radius: 16px;
  background: linear-gradient(100deg, #fbf7ed 30%, #f2faef 50%, #fbf7ed 70%);
  background-size: 220% 100%;
  animation: favorite-shimmer 1.2s linear infinite;
}

@keyframes favorite-shimmer {
  to {
    background-position: -220% 0;
  }
}

.favorites-empty {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 220px;
  padding: 24px;
  text-align: center;
}

.favorites-empty > span {
  font-size: 38px;
}

.favorites-empty h3 {
  margin: 0;
  color: #355643;
  font-size: 16px;
}

.favorites-empty p {
  margin: 0;
  max-width: 360px;
  color: #829383;
  font-size: 11px;
  line-height: 1.7;
}

.favorites-empty button {
  margin-top: 5px;
  padding: 7px 12px;
  border: 1px solid #d9e8dc;
  border-radius: 9px;
  color: #426b54;
  font: inherit;
  font-size: 10.5px;
  cursor: pointer;
  background: #fffdf7;
}

.favorite-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid rgba(142, 169, 143, 0.22);
  border-radius: 16px;
  background: linear-gradient(155deg, rgba(255, 252, 242, 0.98), rgba(246, 253, 246, 0.94));
  box-shadow: 0 8px 18px rgba(66, 92, 64, 0.07);
}

.favorite-card.is-expanded {
  border-color: rgba(108, 158, 122, 0.38);
}

.favorite-card-head {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.favorite-dish-icon {
  display: grid;
  place-items: center;
  width: 42px;
  height: 42px;
  flex: 0 0 auto;
  border-radius: 13px;
  font-size: 22px;
  background: linear-gradient(145deg, #fff1d5, #e7f6e9);
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.7);
}

.favorite-card-title {
  flex: 1;
  min-width: 0;
}

.favorite-title-row {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.favorite-title-row h3 {
  margin: 0;
  color: #2f4a3b;
  font-size: 14px;
  font-weight: 850;
  line-height: 1.35;
}

.favorite-saved {
  padding: 2px 6px;
  border-radius: 999px;
  color: #a87823;
  font-size: 8.5px;
  background: #fff7e3;
}

.favorite-energy {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
  margin-top: 3px;
}

.favorite-energy strong {
  color: #3e6c53;
  font-size: 10.5px;
}

.favorite-energy span {
  color: #8b9d8c;
  font-size: 8.5px;
}

.favorite-ingredients {
  min-width: 0;
}

.favorite-label {
  display: block;
  margin-bottom: 4px;
  color: #96a594;
  font-size: 8.5px;
}

.favorite-ingredient-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.favorite-ingredient-tags span {
  padding: 3px 6px;
  border-radius: 6px;
  color: #5f7b68;
  font-size: 9.5px;
  background: rgba(237, 247, 238, 0.86);
}

.favorite-ingredient-tags small {
  color: #8a9d8b;
  font-size: 8.5px;
}

.favorite-ingredient-tags .is-muted,
.is-muted {
  color: #98a698;
}

.favorite-gap {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding: 5px 7px;
  border: 1px solid #ffe0d8;
  border-radius: 8px;
  color: #b65342;
  font-size: 9.5px;
  background: #fff5f1;
}

.favorite-gap.is-ready {
  border-color: #d4ebdb;
  color: #397557;
  background: #f2fbf5;
}

.favorite-gap strong {
  font-weight: 750;
}

.favorite-gap button {
  padding: 1px 3px;
  border: 0;
  color: inherit;
  font: inherit;
  font-weight: 800;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
  background: transparent;
}

.favorite-gap span {
  color: #6d8d78;
  font-size: 8.5px;
}

.favorite-detail {
  display: grid;
  gap: 8px;
  padding: 8px;
  border: 1px dashed rgba(143, 169, 143, 0.34);
  border-radius: 10px;
  background: rgba(255, 252, 244, 0.72);
}

.favorite-detail section h4 {
  margin: 0 0 4px;
  color: #42614d;
  font-size: 10px;
}

.favorite-detail ol {
  margin: 0;
  padding-left: 15px;
  color: #607766;
  font-size: 9.5px;
  line-height: 1.65;
}

.favorite-detail ol li {
  margin-bottom: 2px;
}

.favorite-detail-ingredients {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.favorite-detail-ingredients span {
  color: #607a67;
  font-size: 9px;
}

.favorite-detail-ingredients strong {
  color: #345742;
  font-weight: 700;
}

.favorite-tips {
  margin: 0;
  padding: 6px 7px;
  border-radius: 7px;
  color: #7d673d;
  font-size: 9px;
  line-height: 1.65;
  background: #fff9eb;
}

.favorite-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  margin-top: auto;
  padding-top: 4px;
}

.favorite-btn {
  padding: 5px 7px;
  border: 1px solid rgba(138, 167, 143, 0.28);
  border-radius: 7px;
  color: #55715f;
  font: inherit;
  font-size: 9px;
  cursor: pointer;
  background: rgba(255, 254, 248, 0.88);
}

.favorite-btn.primary {
  border-color: #2e7a5b;
  color: #fff;
  font-weight: 750;
  background: #2e7a5b;
}

.favorite-btn:disabled {
  opacity: 0.62;
  cursor: not-allowed;
}

.favorite-remove-confirm {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  flex: 1 1 100%;
  padding: 4px 6px;
  border-radius: 7px;
  color: #a55242;
  font-size: 9px;
  background: #fff1ec;
}

.favorite-remove-confirm button {
  padding: 2px 5px;
  border: 1px solid #e9c3b8;
  border-radius: 5px;
  color: #8f4436;
  font: inherit;
  font-size: 8.5px;
  cursor: pointer;
  background: #fff;
}

.favorite-remove-confirm button.is-danger {
  border-color: #d5836f;
  color: #fff;
  background: #c96a55;
}

.favorite-remove {
  flex: 1 1 100%;
  padding: 3px 4px;
  border: 0;
  color: #a58e84;
  font: inherit;
  font-size: 8.5px;
  text-align: left;
  cursor: pointer;
  background: transparent;
}

.favorite-remove:hover {
  color: #bd5a46;
}

@media (max-width: 767px) {
  .book-favorites-shell {
    padding: 10px 12px 0;
  }

  .favorites-head {
    flex-direction: column;
    gap: 6px;
  }

  .favorites-head h2 {
    font-size: 19px;
  }

  .favorites-head-side {
    align-self: flex-end;
  }

  .favorites-grid,
  .favorites-loading {
    grid-template-columns: 1fr;
  }

  .favorites-scheduled-note {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .favorite-actions {
    gap: 6px;
  }

  .favorite-btn {
    flex: 1 1 calc(50% - 6px);
    min-height: 34px;
    font-size: 10px;
  }

  .favorite-btn.primary {
    flex-basis: 100%;
  }
}

@container (max-width: 620px) {
  .favorites-grid,
  .favorites-loading {
    grid-template-columns: 1fr;
  }
}
</style>
