<script setup lang="ts">
import { computed, ref } from 'vue'
import { useWeatherStore } from '@/stores/weather'

/**
 * 定位城市的唯一确认入口。
 *
 * 自动定位 / 手动“定位当前城市”都只生成一条建议，用户必须在这里明确选择：
 * - 继续使用全局城市：关闭建议，全局城市、天气、今日方案都不变；
 * - 同步为定位城市：只切换全站天气城市，今日方案、库存、购物清单保持不变。
 */
const store = useWeatherStore()
const switching = ref(false)

const suggestion = computed(() => store.locationSuggestion)
const visible = computed({
  get: () => Boolean(suggestion.value),
  set: (value: boolean) => {
    if (!value) store.dismissLocationSuggestion()
  },
})

const cityName = computed(() => suggestion.value?.city.name || '')
const currentCity = computed(() => suggestion.value?.currentCity || '唐山')
const isAuto = computed(() => suggestion.value?.mode === 'auto')

async function useLocatedCity() {
  if (switching.value) return
  switching.value = true
  try {
    await store.confirmLocationSuggestion()
  } finally {
    switching.value = false
  }
}

function keepGlobalCity() {
  store.dismissLocationSuggestion()
}
</script>

<template>
  <el-dialog
    v-model="visible"
    class="weather-city-confirm"
    width="420px"
    :show-close="true"
    :close-on-click-modal="false"
    :close-on-press-escape="false"
    append-to-body
    align-center
    :title="isAuto ? '发现新的定位城市' : '定位到新的城市'"
  >
    <div class="city-confirm-body">
      <p class="city-confirm-question">
        定位到<strong>{{ cityName }}市</strong>，当前全局城市为<strong>{{ currentCity }}</strong>，是否切换？
      </p>
      <p class="city-confirm-tip">
        切换只更新全站天气与膳食建议，不会修改今日方案、热量、库存或购物清单。
      </p>
    </div>
    <template #footer>
      <div class="city-confirm-actions">
        <el-button @click="keepGlobalCity">继续使用全局城市</el-button>
        <el-button type="primary" :loading="switching" @click="useLocatedCity">
          同步为定位城市
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.city-confirm-body {
  display: grid;
  gap: 10px;
}

.city-confirm-question {
  margin: 0;
  color: #284d3f;
  font-size: 14px;
  line-height: 1.7;
}

.city-confirm-question strong {
  color: #1f7a5f;
  font-weight: 700;
}

.city-confirm-tip {
  margin: 0;
  padding: 9px 11px;
  border-radius: 9px;
  background: #f4faf7;
  color: #6f8b7e;
  font-size: 12px;
  line-height: 1.6;
}

.city-confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
