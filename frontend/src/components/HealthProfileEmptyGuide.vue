<script setup lang="ts">
withDefaults(
  defineProps<{
    busy?: 'profile' | 'inventory' | ''
    inventoryCount?: number
  }>(),
  { busy: '', inventoryCount: 0 },
)

const emit = defineEmits<{
  'fill-profile': []
  upload: []
  'fill-inventory': []
  dismiss: []
}>()
</script>

<template>
  <section class="hp-empty-guide" aria-labelledby="hp-empty-title">
    <button type="button" class="hp-empty-close" aria-label="暂时关闭健康画像引导" @click="emit('dismiss')">
      ×
    </button>

    <div class="hp-empty-head">
      <span class="hp-empty-orbit" aria-hidden="true"><i /></span>
      <div>
        <span class="hp-empty-kicker">HEALTH TWIN · EMPTY STATE</span>
        <h3 id="hp-empty-title">尚未建立健康约束</h3>
      </div>
    </div>

    <p class="hp-empty-copy">
      添加慢病、饮食目标或过敏原后，3D 热区、健康评分、雷达、营养环和风险提示会立即联动。
      现在 3D 孪生保持均衡状态，不会显示异常红色护盾。
    </p>

    <div class="hp-empty-actions">
      <button
        type="button"
        class="hp-empty-btn is-primary"
        :disabled="busy !== ''"
        @click="emit('fill-profile')"
      >
        <span aria-hidden="true">⚡</span>
        <span>
          {{ busy === 'profile' ? '正在写入演示画像…' : '快速填入演示画像' }}
          <small>高血压 / 痛风高尿酸 / 减脂 / 控盐 / 花生过敏</small>
        </span>
      </button>

      <button type="button" class="hp-empty-btn" :disabled="busy !== ''" @click="emit('upload')">
        <span aria-hidden="true">＋</span>
        <span>去上传体检单</span>
      </button>

      <button
        type="button"
        class="hp-empty-btn"
        :disabled="busy !== ''"
        @click="emit('fill-inventory')"
      >
        <span aria-hidden="true">▦</span>
        <span>
          {{ busy === 'inventory' ? '正在填充家庭演示库存…' : '一键填充家庭演示库存' }}
          <small>{{ inventoryCount > 0 ? `当前已有 ${inventoryCount} 项，只补齐缺失食材` : '鸡胸肉 / 西兰花 / 番茄 / 鸡蛋 / 牛奶 / 燕麦' }}</small>
        </span>
      </button>
    </div>

    <p class="hp-empty-foot">
      <span aria-hidden="true">◈</span>
      演示数据只写入当前普通账号，不修改其他家庭；企业版演示使用独立企业会话。
    </p>
  </section>
</template>

<style scoped>
.hp-empty-guide {
  position: relative;
  display: grid;
  gap: 8px;
  margin: 2px 0 7px;
  padding: 11px 10px 9px;
  overflow: hidden;
  border: 1px solid rgba(122, 241, 201, 0.34);
  border-radius: 12px;
  background:
    radial-gradient(circle at 100% 0%, rgba(85, 238, 184, 0.16), transparent 52%),
    linear-gradient(145deg, rgba(10, 52, 47, 0.94), rgba(6, 31, 47, 0.96));
  box-shadow:
    0 14px 32px rgba(0, 12, 22, 0.32),
    inset 0 1px 0 rgba(203, 255, 233, 0.08);
}

.hp-empty-guide::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: linear-gradient(180deg, #5df0bd, #4cc9e8);
}

.hp-empty-close {
  position: absolute;
  top: 6px;
  right: 6px;
  display: grid;
  place-items: center;
  width: 21px;
  height: 21px;
  border: 1px solid rgba(174, 246, 218, 0.14);
  border-radius: 7px;
  color: #9dd8c5;
  background: rgba(255, 255, 255, 0.04);
  font-size: 14px;
  line-height: 1;
  cursor: pointer;
}

.hp-empty-close:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.1);
}

.hp-empty-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-right: 22px;
}

.hp-empty-orbit {
  position: relative;
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 1px solid rgba(101, 241, 196, 0.45);
  border-radius: 50%;
  background: rgba(70, 226, 177, 0.1);
  box-shadow: 0 0 18px rgba(70, 226, 177, 0.12);
}

.hp-empty-orbit::before,
.hp-empty-orbit::after {
  content: '';
  position: absolute;
  border: 1px solid rgba(104, 231, 196, 0.3);
  border-radius: 50%;
}

.hp-empty-orbit::before {
  inset: 4px -4px;
  transform: rotate(34deg);
}

.hp-empty-orbit::after {
  inset: -4px 4px;
  transform: rotate(-34deg);
}

.hp-empty-orbit i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #72f3c7;
  box-shadow: 0 0 9px #72f3c7;
}

.hp-empty-kicker {
  display: block;
  color: #6edcc0;
  font-family: Consolas, 'SFMono-Regular', monospace;
  font-size: 7.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
}

.hp-empty-head h3 {
  margin: 1px 0 0;
  color: #effff9;
  font-size: 13px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.hp-empty-copy {
  margin: 0;
  color: #a8d6cb;
  font-size: 9.5px;
  line-height: 1.55;
}

.hp-empty-actions {
  display: grid;
  gap: 5px;
}

.hp-empty-btn {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 6px 8px;
  border: 1px solid rgba(131, 226, 197, 0.2);
  border-radius: 8px;
  color: #d8f8ee;
  background: rgba(118, 226, 193, 0.07);
  font-size: 10px;
  font-weight: 700;
  line-height: 1.35;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background 0.18s ease, transform 0.18s ease;
}

.hp-empty-btn > span:first-child {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 18px;
  height: 18px;
  border-radius: 6px;
  color: #8cf0cd;
  background: rgba(89, 230, 190, 0.12);
  font-size: 11px;
}

.hp-empty-btn small {
  display: block;
  margin-top: 1px;
  color: #82b8ac;
  font-size: 8px;
  font-weight: 500;
  line-height: 1.4;
}

.hp-empty-btn:hover:not(:disabled) {
  border-color: rgba(131, 242, 203, 0.46);
  background: rgba(118, 226, 193, 0.13);
  transform: translateY(-1px);
}

.hp-empty-btn:disabled {
  cursor: wait;
  opacity: 0.62;
}

.hp-empty-btn.is-primary {
  border-color: rgba(100, 245, 199, 0.55);
  color: #06291f;
  background: linear-gradient(135deg, #77f1c6, #4bd7b0);
  box-shadow: 0 7px 18px rgba(45, 221, 174, 0.18);
}

.hp-empty-btn.is-primary > span:first-child {
  color: #05392a;
  background: rgba(4, 58, 43, 0.12);
}

.hp-empty-btn.is-primary small {
  color: rgba(4, 50, 37, 0.7);
}

.hp-empty-foot {
  display: flex;
  gap: 4px;
  margin: 0;
  color: #729f96;
  font-size: 8px;
  line-height: 1.45;
}

.hp-empty-foot span {
  color: #66d9b8;
}

@media (max-width: 720px) {
  .hp-empty-guide {
    padding: 9px 8px 8px;
  }

  .hp-empty-copy {
    font-size: 9px;
  }
}
</style>
