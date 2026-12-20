<script setup lang="ts">
import { computed } from 'vue'
import type { RecipeSeed } from '@/data/recipeCatalog'

const props = withDefaults(
  defineProps<{
    recipe: RecipeSeed
    missing?: number
    available?: number
    compact?: boolean
  }>(),
  {
    missing: 0,
    available: 0,
    compact: false,
  },
)

defineEmits<{
  open: []
}>()

const healthTags = computed(() =>
  props.recipe.tags
    .filter((tag) => ['高蛋白', '减脂', '控糖', '低嘌呤', '养胃'].includes(tag))
    .slice(0, 2),
)
</script>

<template>
  <button
    type="button"
    class="recipe-book-card"
    :class="{ 'is-compact': compact, 'needs-shopping': missing > 0 }"
    :title="`查看「${recipe.name}」的做法与健康提示`"
    @click="$emit('open')"
  >
    <span class="recipe-card-thumb" aria-hidden="true">{{ recipe.icon }}</span>
    <span class="recipe-card-body">
      <span class="recipe-card-topline">
        <strong>{{ recipe.name }}</strong>
        <small>{{ Math.round(recipe.calories) }} kcal</small>
      </span>
      <span class="recipe-card-tags">
        <span v-for="tag in healthTags" :key="tag" class="recipe-card-tag">{{ tag }}</span>
        <span class="recipe-card-tag" :class="missing > 0 ? 'is-shopping' : 'is-ready'">
          采购 {{ Math.max(0, missing) }}
        </span>
      </span>
      <span v-if="!compact" class="recipe-card-meta">
        <span class="recipe-card-category">{{ recipe.category }}</span>
        <span class="recipe-card-stat">蛋白 {{ Math.round(recipe.protein_g) }}g</span>
        <span class="recipe-card-stat">碳水 {{ Math.round(recipe.carbs_g) }}g</span>
      </span>
    </span>
    <span class="recipe-card-arrow" aria-hidden="true">›</span>
  </button>
</template>

<style scoped>
.recipe-book-card {
  width: 100%;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 8px 8px 9px;
  border: 1px solid rgba(142, 173, 147, 0.2);
  border-radius: 14px;
  color: #30473a;
  font: inherit;
  text-align: left;
  cursor: pointer;
  background: linear-gradient(145deg, rgba(255, 252, 243, 0.92), rgba(238, 250, 243, 0.8));
  box-shadow: 0 4px 12px rgba(71, 100, 76, 0.06);
  transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.recipe-book-card:hover {
  transform: translateY(-1px);
  border-color: rgba(91, 143, 108, 0.45);
  box-shadow: 0 8px 18px rgba(71, 100, 76, 0.13);
}

.recipe-card-thumb {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 11px;
  font-size: 20px;
  background: linear-gradient(145deg, #fff0d5, #dff5e6);
}

.recipe-card-body {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.recipe-card-topline {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 5px;
}

.recipe-card-topline strong {
  overflow: hidden;
  color: #243f31;
  font-size: 12px;
  font-weight: 800;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recipe-card-topline small {
  flex: 0 0 auto;
  color: #b16a26;
  font-size: 9.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.recipe-card-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
}

.recipe-card-tag {
  padding: 2px 5px;
  border-radius: 999px;
  color: #587967;
  font-size: 8.5px;
  line-height: 1.25;
  background: rgba(187, 226, 204, 0.45);
}

.recipe-card-tag.is-shopping {
  color: #a15a1f;
  background: rgba(255, 224, 184, 0.72);
}

.recipe-card-tag.is-ready {
  color: #397458;
  background: rgba(184, 235, 199, 0.64);
}

.recipe-card-meta {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  overflow: hidden;
  color: #7d9284;
  font-size: 9px;
  white-space: nowrap;
}

.recipe-card-category {
  flex: 0 0 auto;
  padding: 1px 4px;
  border-radius: 4px;
  color: #4c6f5d;
  font-weight: 700;
  background: rgba(201, 229, 212, 0.52);
}

.recipe-card-stat {
  overflow: hidden;
  color: #7f9487;
  font-variant-numeric: tabular-nums;
  text-overflow: ellipsis;
}

.recipe-card-arrow {
  flex: 0 0 auto;
  color: #a7b7a9;
  font-size: 18px;
  line-height: 1;
}

.is-compact {
  padding: 7px;
}

.is-compact .recipe-card-thumb {
  width: 30px;
  height: 30px;
  font-size: 17px;
}

.is-compact .recipe-card-topline strong {
  font-size: 11px;
}

.is-compact .recipe-card-arrow {
  display: none;
}
</style>
