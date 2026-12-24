<script setup lang="ts">
import { computed } from 'vue'
import type { SupplyDashboard } from '@/api/types'
import SupplyInviteCard from './SupplyInviteCard.vue'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const collaboration = computed(() => props.dashboard?.collaboration?.supplier || null)
const supplierId = computed(() => props.dashboard?.scope?.supplier_id || collaboration.value?.id || null)
const boundCount = computed(() => collaboration.value?.bound_store_count || 0)
</script>

<template>
  <section id="supply-binding-workspace" class="binding-panel" aria-label="门店绑定管理">
    <header class="panel-intro">
      <div>
        <span class="section-kicker">COLLABORATION · 04</span>
        <h2>门店绑定管理</h2>
        <p>用企业协同邀请码把门店加入本供货商网络；只有绑定门店才能要货，也只能看到自己的数据。</p>
      </div>
      <div class="binding-count">
        <span>当前协同范围</span>
        <strong>{{ boundCount }} 家门店</strong>
        <small>供货商端仅可见这些门店</small>
      </div>
    </header>

    <div v-if="!props.dashboard" class="panel-skeleton">
      <el-skeleton :rows="7" animated />
    </div>

    <template v-else>
      <SupplyInviteCard
        :collaboration="collaboration"
        :supplier-id="supplierId"
        :loading="props.loading"
        mode="manage"
        @refresh="emit('refresh')"
      />

      <section class="rule-grid" aria-label="企业协同权限规则">
        <article class="rule-card">
          <span class="rule-step">01</span>
          <h3>供货商发码</h3>
          <p>供货商生成邀请码并设置有效期。重置只恢复有效期或余量、不更换邀请码，已绑定门店不受影响。</p>
        </article>
        <article class="rule-card">
          <span class="rule-step">02</span>
          <h3>门店加入</h3>
          <p>门店管理员在门店端输入邀请码完成绑定。未绑定时看不到库存、要货入口或配货进度。</p>
        </article>
        <article class="rule-card">
          <span class="rule-step">03</span>
          <h3>双向隔离</h3>
          <p>供货商只看绑定门店汇总需求与批次；门店只看本店 KPI、要货、签收与溯源，互不越权。</p>
        </article>
      </section>

      <section class="security-note">
        <span class="security-icon"><el-icon><Lock /></el-icon></span>
        <div>
          <strong>邀请码只补充绑定，不扩张账号角色</strong>
          <p>
            ST / SUP 邀请码只会补充本店或本供货网络的绑定关系，不会把账号变成其他端口角色。后端始终按
            Token 中的 `supply_role`、`store_id`、`supplier_id` 收窄数据，跨端、跨店、跨网络读写返回
            403 并写入审计；演示入口只在小浮窗或指挥台顶部重新签发对应角色会话。
          </p>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.binding-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-top: 16px;
}

.panel-intro {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
}

.section-kicker {
  color: #2d8464;
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0.12em;
}

.panel-intro h2 {
  margin: 5px 0 4px;
  color: #173b2d;
  font-size: 23px;
}

.panel-intro p {
  max-width: 720px;
  margin: 0;
  color: #7d9286;
  font-size: 10px;
  line-height: 1.7;
}

.binding-count {
  display: flex;
  flex: none;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  padding: 9px 13px;
  border: 1px solid #d3e5d9;
  border-radius: 12px;
  background: #fff;
}

.binding-count span {
  color: #8ca095;
  font-size: 8px;
}

.binding-count strong {
  color: #1e5d43;
  font-size: 15px;
}

.binding-count small {
  color: #9aada2;
  font-size: 8px;
}

.rule-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.rule-card {
  padding: 14px 15px;
  border: 1px solid #e1ece5;
  border-radius: 14px;
  background: #fff;
}

.rule-step {
  color: #b5c7bb;
  font-family: 'SFMono-Regular', Consolas, monospace;
  font-size: 18px;
  font-weight: 700;
}

.rule-card h3 {
  margin: 5px 0 4px;
  color: #2c5543;
  font-size: 12px;
}

.rule-card p {
  margin: 0;
  color: #81968a;
  font-size: 9px;
  line-height: 1.65;
}

.security-note {
  display: flex;
  gap: 11px;
  padding: 14px 16px;
  border: 1px solid #d6e5dc;
  border-radius: 14px;
  background: linear-gradient(140deg, #f7fbf8, #eef8f2);
}

.security-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  border-radius: 9px;
  background: #dff2e6;
  color: #277b59;
}

.security-note strong {
  color: #24523e;
  font-size: 11px;
}

.security-note p {
  margin: 3px 0 0;
  color: #7c9285;
  font-size: 9px;
  line-height: 1.7;
}

@media (max-width: 900px) {
  .rule-grid {
    grid-template-columns: 1fr;
  }

  .panel-intro {
    align-items: flex-start;
    flex-direction: column;
  }

  .binding-count {
    align-items: flex-start;
  }
}
</style>
