<script setup lang="ts">
import { computed, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    calories?: number
    protein?: number
    fat?: number
    carbs?: number
    sample?: boolean
  }>(),
  {
    calories: 368,
    protein: 22,
    fat: 12,
    carbs: 45,
    sample: false,
  },
)

type MacroKey = 'energy' | 'protein' | 'fat' | 'carbs'
const active = ref<MacroKey>('energy')

const macros = computed(() => [
  { key: 'energy' as MacroKey, label: '热量', value: `${Math.round(props.calories)}`, unit: 'kcal', color: '#f3a63a' },
  { key: 'protein' as MacroKey, label: '蛋白质', value: `${Number(props.protein).toFixed(0)}`, unit: 'g', color: '#35b98b' },
  { key: 'fat' as MacroKey, label: '脂肪', value: `${Number(props.fat).toFixed(0)}`, unit: 'g', color: '#ef8177' },
  { key: 'carbs' as MacroKey, label: '碳水', value: `${Number(props.carbs).toFixed(0)}`, unit: 'g', color: '#e6c16c' },
])

const activeMacro = computed(() => macros.value.find((item) => item.key === active.value) || macros.value[0])
</script>

<template>
  <div class="nutrition-orbit" :class="`is-${active}`">
    <div class="orbit-stage">
      <div class="orbit-ring" role="img" :aria-label="`本份约 ${calories} 大卡`">
        <div class="orbit-face">
          <div class="orbit-center">
            <strong>{{ activeMacro.value }}</strong>
            <span>{{ activeMacro.unit }}</span>
            <small>{{ activeMacro.label }} {{ sample ? '· 演示份量' : '· 本份估算' }}</small>
          </div>
        </div>
        <span class="orbit-glow" aria-hidden="true" />
      </div>
    </div>

    <div class="orbit-macros">
      <button
        v-for="macro in macros"
        :key="macro.key"
        type="button"
        class="orbit-macro"
        :class="{ active: active === macro.key }"
        @click="active = macro.key"
      >
        <i :style="{ background: macro.color }" />
        <span>{{ macro.label }}</span>
        <strong>{{ macro.value }}<small>{{ macro.unit }}</small></strong>
      </button>
    </div>
  </div>
</template>

<style scoped>
.nutrition-orbit {
  display: grid;
  grid-template-columns: minmax(180px, 230px) minmax(0, 1fr);
  gap: 18px;
  align-items: center;
}

.orbit-stage {
  perspective: 700px;
  display: grid;
  place-items: center;
  padding: 12px 0;
}

.orbit-ring {
  position: relative;
  width: 190px;
  height: 190px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: conic-gradient(
    #35b98b 0 30%,
    #ef8177 30% 55%,
    #e6c16c 55% 82%,
    #f3a63a 82% 100%
  );
  transform: rotateX(14deg) rotateY(-9deg);
  box-shadow:
    0 24px 34px rgba(12, 108, 78, 0.14),
    inset 0 0 0 1px rgba(255, 255, 255, 0.5);
  transition: transform 0.4s ease;
}

.orbit-ring:hover {
  transform: rotateX(7deg) rotateY(4deg) scale(1.02);
}

.orbit-face {
  width: 142px;
  height: 142px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: radial-gradient(circle at 35% 22%, #ffffff, #f0fdf7 72%);
  box-shadow:
    0 0 0 7px rgba(255, 255, 255, 0.55),
    0 9px 22px rgba(10, 108, 78, 0.12);
}

.orbit-center {
  display: grid;
  place-items: center;
  text-align: center;
}

.orbit-center strong {
  color: #123d2d;
  font-size: 38px;
  line-height: 1;
  font-weight: 850;
  letter-spacing: -0.05em;
}

.orbit-center > span {
  margin-top: -1px;
  color: #4d8d74;
  font-size: 11px;
  font-weight: 750;
}

.orbit-center small {
  margin-top: 4px;
  color: #8aa69a;
  font-size: 9.5px;
}

.orbit-glow {
  position: absolute;
  inset: -17px;
  z-index: -1;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(106, 235, 194, 0.28), transparent 67%);
  filter: blur(9px);
}

.orbit-macros {
  display: grid;
  gap: 8px;
}

.orbit-macro {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  padding: 8px 10px;
  border-radius: 12px;
  border: 1px solid rgba(15, 169, 122, 0.12);
  background: rgba(255, 255, 255, 0.72);
  color: #557569;
  text-align: left;
  cursor: pointer;
  transition: transform 0.2s ease, border-color 0.2s ease, background 0.2s ease;
}

.orbit-macro:hover,
.orbit-macro.active {
  transform: translateX(3px);
  border-color: rgba(15, 169, 122, 0.36);
  background: #ffffff;
}

.orbit-macro i {
  flex: 0 0 8px;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.orbit-macro span {
  font-size: 11px;
  white-space: nowrap;
}

.orbit-macro strong {
  margin-left: auto;
  color: #214b3a;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
}

.orbit-macro small {
  margin-left: 2px;
  color: #8aa69a;
  font-size: 9px;
  font-weight: 500;
}

@media (max-width: 560px), (prefers-reduced-motion: reduce) {
  .orbit-stage {
    perspective: none;
  }

  .orbit-ring,
  .orbit-ring:hover {
    transform: none;
  }
}

@media (max-width: 560px) {
  .nutrition-orbit {
    grid-template-columns: minmax(0, 1fr);
  }

  .orbit-ring {
    width: 168px;
    height: 168px;
  }

  .orbit-face {
    width: 125px;
    height: 125px;
  }

  .orbit-center strong {
    font-size: 33px;
  }
}
</style>
