<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { supplyApi } from '@/api'
import type { SupplyDashboard, SupplyInvite, SupplyStoreApplication } from '@/api/types'

const props = defineProps<{
  dashboard: SupplyDashboard | null
  loading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()

const scope = { role: 'supplier' as const }
const applications = ref<SupplyStoreApplication[]>([])
const invites = ref<SupplyInvite[]>([])
const loadingApplications = ref(false)
const loadingInvites = ref(false)
const actionId = ref<number | null>(null)
const createOpen = ref(false)
const creating = ref(false)

const createForm = reactive({
  label: '门店协同码 · 乡镇直连',
  expires_days: 7,
  single_use: false,
  max_uses: 10,
})

const network = computed(() => props.dashboard?.collaboration?.supplier || null)
const networkName = computed(
  () => network.value?.name || props.dashboard?.scope?.supplier_name || '我的供货网络',
)
const boundStores = computed(() => props.dashboard?.stores || [])
const pendingApplications = computed(() =>
  applications.value.filter((item) => item.status === 'pending'),
)
const handledApplications = computed(() =>
  applications.value.filter((item) => item.status !== 'pending').slice(0, 6),
)
const activeInvites = computed(() => invites.value.filter((item) => item.code_type === 'store'))
const networkSupCode = computed(() => network.value?.invite_code || '未配置')
const pendingCount = computed(() => pendingApplications.value.length)

function storeOpenRequests(storeId: number): number {
  return (props.dashboard?.requests || []).filter(
    (item) => item.store_id === storeId && item.status !== 'received',
  ).length
}

async function loadApplications() {
  loadingApplications.value = true
  try {
    const result = await supplyApi.storeApplications({ status: 'all' }, scope)
    applications.value = result.items
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '门店申请加载失败')
  } finally {
    loadingApplications.value = false
  }
}

async function loadInvites() {
  loadingInvites.value = true
  try {
    const result = await supplyApi.invites({}, scope)
    invites.value = result.items
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '邀请码加载失败')
  } finally {
    loadingInvites.value = false
  }
}

async function loadAll() {
  await Promise.all([loadApplications(), loadInvites()])
}

function openCreate() {
  createForm.label = '门店协同码 · 乡镇直连'
  createForm.expires_days = 7
  createForm.single_use = false
  createForm.max_uses = 10
  createOpen.value = true
}

async function submitCreate() {
  if (!createForm.single_use && (!createForm.max_uses || createForm.max_uses < 1)) {
    ElMessage.warning('使用上限至少为 1')
    return
  }
  creating.value = true
  try {
    await supplyApi.createInvite(
      {
        code_type: 'store',
        label: createForm.label.trim(),
        expires_days: createForm.expires_days,
        single_use: createForm.single_use,
        max_uses: createForm.single_use ? 1 : createForm.max_uses,
      },
      scope,
    )
    ElMessage.success('门店邀请码已生成，可直接发给乡镇门店')
    createOpen.value = false
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '生成门店邀请码失败')
  } finally {
    creating.value = false
  }
}

async function copyCode(code: string) {
  try {
    await navigator.clipboard.writeText(code)
    ElMessage.success(`已复制 ${code}`)
  } catch {
    ElMessage.info(`请手动复制：${code}`)
  }
}

async function refreshInvite(invite: SupplyInvite) {
  actionId.value = invite.id
  try {
    await supplyApi.refreshInvite(invite.id, scope)
    ElMessage.success('门店邀请码已刷新')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '刷新失败')
  } finally {
    actionId.value = null
  }
}

async function revokeInvite(invite: SupplyInvite) {
  try {
    await ElMessageBox.confirm(`作废后 ${invite.code} 立即失效，是否继续？`, '作废门店邀请码', {
      confirmButtonText: '确认作废',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  actionId.value = invite.id
  try {
    await supplyApi.revokeInvite(invite.id, scope)
    ElMessage.success('邀请码已作废')
    await loadInvites()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '作废失败')
  } finally {
    actionId.value = null
  }
}

async function approve(application: SupplyStoreApplication) {
  actionId.value = application.id
  try {
    await supplyApi.approveStoreApplication(application.id, '', scope)
    ElMessage.success(`已同意「${application.store_name}」加入网络`)
    await loadApplications()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审批失败')
  } finally {
    actionId.value = null
  }
}

async function reject(application: SupplyStoreApplication) {
  let note = ''
  try {
    const result = await ElMessageBox.prompt('可填写拒绝原因，门店端会看到该备注。', '拒绝门店申请', {
      confirmButtonText: '确认拒绝',
      cancelButtonText: '取消',
      inputPlaceholder: '如：配送范围暂不覆盖该乡镇',
      inputValue: '',
    })
    note = result.value || ''
  } catch {
    return
  }
  actionId.value = application.id
  try {
    await supplyApi.rejectStoreApplication(application.id, note, scope)
    ElMessage.success('已拒绝该门店申请')
    await loadApplications()
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '拒绝失败')
  } finally {
    actionId.value = null
  }
}

async function unbind(storeId: number, storeName: string) {
  try {
    await ElMessageBox.confirm(
      `解除「${storeName}」与「${networkName.value}」的绑定？解除后该门店需重新使用 ST 码或提交申请。`,
      '移除绑定门店',
      { confirmButtonText: '确认移除', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  actionId.value = storeId
  try {
    await supplyApi.unbindStore(storeId, scope)
    ElMessage.success('门店绑定已移除')
    emit('refresh')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '移除失败')
  } finally {
    actionId.value = null
  }
}

onMounted(loadAll)
</script>

<template>
  <section class="supplier-network">
    <header class="panel-head">
      <div>
        <span class="kicker">DIRECT B2B · 供货商 Owner 工作台</span>
        <h2>我的供货网络</h2>
        <p>
          你是「{{ networkName }}」的 Owner。可生成 ST 码、审批门店申请、移除绑定门店，
          普通单店直连不需要指挥台。
        </p>
      </div>
      <div class="head-actions">
        <span class="scope-chip">{{ boundStores.length }} 家绑定门店 · {{ pendingCount }} 条待审批</span>
        <el-button :loading="props.loading" @click="emit('refresh')">
          <el-icon><Refresh /></el-icon>刷新网络
        </el-button>
        <el-button type="primary" @click="openCreate">
          <el-icon><Ticket /></el-icon>生成 ST 门店码
        </el-button>
      </div>
    </header>

    <div class="network-summary">
      <article class="summary-card hero">
        <span>网络 Owner</span>
        <strong>{{ networkName }}</strong>
        <small>账号即 Owner · 无需管理员审批</small>
      </article>
      <article class="summary-card">
        <span>绑定门店</span>
        <strong>{{ boundStores.length }}</strong>
        <small>只可查看本网络门店</small>
      </article>
      <article class="summary-card amber">
        <span>待审批申请</span>
        <strong>{{ pendingCount }}</strong>
        <small>门店用 SUP 码或搜索提交</small>
      </article>
      <article class="summary-card">
        <span>有效 ST 码</span>
        <strong>{{ activeInvites.filter((item) => item.is_valid).length }}</strong>
        <small>有效期 / 次数 / 作废可控</small>
      </article>
    </div>

    <div class="network-grid">
      <div class="left-column">
        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">STORE REQUESTS · 待审批</span>
              <h3>门店绑定申请</h3>
              <p>SUP 码与搜索申请需你确认；ST 码由你生成后可直接绑定，不进入这里。</p>
            </div>
            <el-button size="small" :loading="loadingApplications" @click="loadApplications">刷新申请</el-button>
          </header>

          <div v-if="pendingApplications.length" class="application-list">
            <article v-for="application in pendingApplications" :key="application.id" class="application-card">
              <div class="application-main">
                <span class="store-avatar">{{ application.store_name.slice(0, 1) }}</span>
                <div>
                  <strong>{{ application.store_name }}</strong>
                  <p>
                    {{ application.store_manager || '负责人待补充' }} ·
                    {{ application.store_phone || '电话待补充' }} · {{ application.store_code }}
                  </p>
                  <small>
                    {{ application.store_address || '地址待补充' }}
                    <template v-if="application.invite_code"> · 通过 {{ application.invite_code }}</template>
                    <template v-else> · 通过搜索供货商提交</template>
                  </small>
                  <p v-if="application.message" class="apply-message">“{{ application.message }}”</p>
                </div>
              </div>
              <div class="application-actions">
                <el-button
                  type="primary"
                  size="small"
                  :loading="actionId === application.id"
                  @click="approve(application)"
                >
                  同意加入
                </el-button>
                <el-button size="small" :disabled="actionId === application.id" @click="reject(application)">
                  拒绝
                </el-button>
              </div>
            </article>
          </div>
          <p v-else class="empty-line">暂无待审批门店申请。把 SUP 码或网络名称发给附近门店即可。</p>

          <div v-if="handledApplications.length" class="handled-list">
            <span>最近处理</span>
            <div v-for="application in handledApplications" :key="application.id" class="handled-row">
              <b>{{ application.store_name }}</b>
              <em :class="application.status">{{ application.status_label }}</em>
              <small v-if="application.review_note">{{ application.review_note }}</small>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">BOUND STORES · 网络隔离</span>
              <h3>已绑定门店</h3>
              <p>供货商只读取本网络门店；门店只读取本店，不展示其他网络数据。</p>
            </div>
          </header>
          <div class="store-table">
            <div class="store-table-head">
              <span>门店</span><span>负责人</span><span>未完成</span><span>状态</span><span>操作</span>
            </div>
            <div v-for="store in boundStores" :key="store.id" class="store-table-row">
              <span class="store-name"><b>{{ store.name }}</b><small>{{ store.code }}</small></span>
              <span>{{ store.manager }}</span>
              <span>{{ storeOpenRequests(store.id) }} 单</span>
              <span class="bound-chip">已绑定</span>
              <button
                type="button"
                class="unbind-btn"
                :disabled="actionId === store.id"
                @click="unbind(store.id, store.name)"
              >
                移除
              </button>
            </div>
            <p v-if="!boundStores.length" class="empty-line">
              暂无绑定门店。生成 ST 码发给门店，或等待门店提交申请。
            </p>
          </div>
        </section>
      </div>

      <aside class="right-column">
        <section class="panel-card invite-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">ST INVITES · 自建门店码</span>
              <h3>门店邀请码</h3>
              <p>ST-XXXX 由你直接生成、刷新、作废，绑定后立即生效。</p>
            </div>
          </header>

          <div v-if="activeInvites.length" class="invite-list">
            <article v-for="invite in activeInvites" :key="invite.id" class="invite-row">
              <div class="invite-code">
                <strong>{{ invite.code }}</strong>
                <small>{{ invite.label || '门店协同码' }}</small>
              </div>
              <div class="invite-meta">
                <span>{{ invite.status_label }}</span>
                <span>{{ invite.remaining_time_label }}</span>
                <span>{{ invite.usage_label }}</span>
              </div>
              <div class="invite-actions">
                <button type="button" @click="copyCode(invite.code)">复制</button>
                <button type="button" :disabled="actionId === invite.id" @click="refreshInvite(invite)">刷新</button>
                <button
                  type="button"
                  class="danger"
                  :disabled="!invite.is_valid || actionId === invite.id"
                  @click="revokeInvite(invite)"
                >
                  作废
                </button>
              </div>
            </article>
          </div>
          <p v-else class="empty-line">暂无门店邀请码，点击右上角「生成 ST 门店码」。</p>
        </section>

        <section class="panel-card">
          <header class="card-head">
            <div>
              <span class="card-kicker">SUP CODE · 门店申请入口</span>
              <h3>网络接入码</h3>
              <p>门店输入该 SUP 码或搜索网络名称，向你提交绑定申请。</p>
            </div>
          </header>
          <div class="sup-box">
            <span>SUP</span>
            <strong>{{ networkSupCode }}</strong>
            <button type="button" @click="copyCode(networkSupCode)">复制</button>
          </div>
          <p class="sup-note">SUP 码不会直接绑定门店，必须由你同意；ST 码则由你主动发给门店并即时绑定。</p>
        </section>

        <section class="panel-card guide-card">
          <h3>乡镇直连流程</h3>
          <ol>
            <li><b>你生成 ST 码</b><span>发给附近门店，门店输入后立即绑定。</span></li>
            <li><b>或门店提交申请</b><span>门店用 SUP 码 / 搜索找到你，你在这里同意或拒绝。</span></li>
            <li><b>门店要货</b><span>门店只对本店提交需求，你只看到本网络门店。</span></li>
            <li><b>你接单发货</b><span>接单 → 备货 → 填物流公司与单号 → 门店签收。</span></li>
            <li><b>批次溯源</b><span>批次号、物流与签收全链路留痕并写审计。</span></li>
          </ol>
          <p class="guide-note">
            <el-icon><Lock /></el-icon>
            指挥台仅作为可选总部/连锁模式保留；单乡镇供货商与门店一对一协同不需要它。
          </p>
        </section>
      </aside>
    </div>

    <el-dialog v-model="createOpen" title="生成 ST 门店邀请码" width="420px" align-center>
      <el-form label-position="top">
        <el-form-item label="用途备注">
          <el-input v-model="createForm.label" maxlength="100" placeholder="如：青石镇门店协同码" />
        </el-form-item>
        <div class="dialog-row">
          <el-form-item label="有效期（天）">
            <el-input-number v-model="createForm.expires_days" :min="1" :max="90" controls-position="right" />
          </el-form-item>
          <el-form-item label="使用上限">
            <el-input-number
              v-model="createForm.max_uses"
              :min="1"
              :max="999"
              :disabled="createForm.single_use"
              controls-position="right"
            />
          </el-form-item>
        </div>
        <el-form-item>
          <el-checkbox v-model="createForm.single_use">一次性使用（使用后自动失效）</el-checkbox>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createOpen = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submitCreate">生成邀请码</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped>
.supplier-network { display: flex; flex-direction: column; gap: 13px; }
.panel-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 2px; }
.kicker { color: #7da48e; font-size: 9px; font-weight: 750; letter-spacing: 0.15em; }
.panel-head h2 { margin: 5px 0 4px; color: #173f2f; font-size: clamp(23px, 2vw, 31px); font-weight: 760; }
.panel-head p { max-width: 780px; margin: 0; color: #7e9387; font-size: 11px; line-height: 1.6; }
.head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.scope-chip { padding: 5px 9px; border-radius: 999px; color: #416d58; background: #eff8f3; font-size: 9px; }
.network-summary { display: grid; grid-template-columns: 1.4fr repeat(3, 1fr); gap: 8px; }
.summary-card { padding: 12px 13px; border: 1px solid #dceae0; border-radius: 12px; background: #fff; }
.summary-card.hero { color: #f2fff8; background: linear-gradient(135deg, #0f3e2f, #1f7b59); }
.summary-card span { display: block; color: #88a294; font-size: 8px; }
.summary-card.hero span { color: #b9ebd3; }
.summary-card strong { display: block; margin-top: 3px; color: #1c4b36; font-size: 20px; font-weight: 760; }
.summary-card.hero strong { color: #fff; font-size: 16px; }
.summary-card small { display: block; margin-top: 3px; color: #9aada1; font-size: 8px; }
.summary-card.hero small { color: #b5dcc8; }
.summary-card.amber { border-color: #ecd8bd; background: #fffdf7; }
.network-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(300px, 0.75fr); gap: 12px; }
.left-column, .right-column { display: flex; flex-direction: column; gap: 12px; }
.panel-card { padding: 16px; border: 1px solid #dceae0; border-radius: 15px; background: #fff; box-shadow: 0 9px 20px rgba(22, 77, 57, 0.045); }
.card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 11px; }
.card-kicker { color: #7da48e; font-size: 8px; font-weight: 750; letter-spacing: 0.12em; }
.card-head h3 { margin: 3px 0; color: #1d4734; font-size: 14px; font-weight: 720; }
.card-head p { margin: 0; color: #91a598; font-size: 9px; line-height: 1.5; }
.application-list { display: flex; flex-direction: column; gap: 7px; }
.application-card { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 11px; border: 1px solid #eee1c9; border-radius: 10px; background: #fffdf8; }
.application-main { display: flex; gap: 9px; min-width: 0; }
.store-avatar { display: grid; width: 31px; height: 31px; flex: 0 0 31px; place-items: center; border-radius: 9px; color: #8a641c; background: #fff0ce; font-size: 11px; font-weight: 750; }
.application-main strong { display: block; color: #4d3b22; font-size: 10px; }
.application-main p, .application-main small { display: block; margin: 2px 0 0; color: #9a876d; font-size: 8px; line-height: 1.5; }
.apply-message { padding: 4px 6px; border-radius: 5px; color: #87683a !important; background: #fff6e7; }
.application-actions { display: flex; flex: none; gap: 5px; }
.handled-list { margin-top: 10px; padding-top: 8px; border-top: 1px dashed #edf3ef; }
.handled-list > span { display: block; margin-bottom: 4px; color: #9aada1; font-size: 8px; }
.handled-row { display: flex; align-items: center; gap: 7px; padding: 3px 0; color: #7d9186; font-size: 8px; }
.handled-row b { color: #356a52; }
.handled-row em { padding: 1px 5px; border-radius: 999px; font-style: normal; }
.handled-row em.approved { color: #1f7b59; background: #e2f6ec; }
.handled-row em.rejected { color: #a44b34; background: #fff0ea; }
.handled-row em.cancelled { color: #8a7a62; background: #f3f1eb; }
.handled-row small { margin-left: auto; color: #a79378; }
.store-table { border: 1px solid #edf3ef; border-radius: 9px; overflow: hidden; }
.store-table-head, .store-table-row { display: grid; grid-template-columns: 1.3fr 0.8fr 0.6fr 0.7fr 0.6fr; gap: 8px; align-items: center; padding: 7px 10px; font-size: 9px; }
.store-table-head { color: #8da095; background: #fafdfb; font-size: 8px; }
.store-table-row { border-top: 1px solid #f0f5f2; color: #6d8476; }
.store-name { display: flex; flex-direction: column; gap: 1px; }
.store-name b { color: #2d533f; font-size: 9px; }
.store-name small { color: #9bada2; font-size: 7px; }
.bound-chip { color: #1f7b59; font-size: 8px; }
.unbind-btn { justify-self: start; padding: 3px 7px; border: 1px solid #efd4ca; border-radius: 5px; color: #b0543d; background: #fff; font-size: 8px; cursor: pointer; }
.unbind-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.invite-list { display: flex; flex-direction: column; gap: 7px; }
.invite-row { padding: 9px 10px; border: 1px solid #e4eee8; border-radius: 9px; background: #fbfdfb; }
.invite-code { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.invite-code strong { color: #1b6f53; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 16px; letter-spacing: 0.1em; }
.invite-code small { color: #9bada2; font-size: 8px; }
.invite-meta { display: flex; gap: 8px; margin-top: 3px; color: #889d90; font-size: 8px; }
.invite-actions { display: flex; gap: 8px; margin-top: 7px; }
.invite-actions button { padding: 0; border: 0; color: #1b7356; background: transparent; font-size: 8px; font-weight: 650; cursor: pointer; }
.invite-actions button.danger { color: #b0543d; }
.invite-actions button:disabled { opacity: 0.45; cursor: not-allowed; }
.sup-box { display: flex; align-items: center; gap: 8px; padding: 12px; border: 1px dashed #cde7d9; border-radius: 10px; background: #f4fcf7; }
.sup-box span { padding: 2px 6px; border-radius: 5px; color: #1d5b7c; background: #e3f2fa; font-size: 8px; font-weight: 800; }
.sup-box strong { color: #1a6e51; font-family: 'SFMono-Regular', Consolas, monospace; font-size: 18px; letter-spacing: 0.12em; }
.sup-box button { margin-left: auto; padding: 4px 8px; border: 1px solid #bfe3cf; border-radius: 6px; color: #1b7356; background: #fff; font-size: 8px; cursor: pointer; }
.sup-note { margin: 8px 0 0; color: #91a598; font-size: 8px; line-height: 1.6; }
.guide-card h3 { margin: 0 0 10px; color: #1d4734; font-size: 14px; }
.guide-card ol { display: flex; flex-direction: column; gap: 9px; margin: 0; padding: 0; list-style: none; counter-reset: step; }
.guide-card li { position: relative; padding-left: 24px; counter-increment: step; }
.guide-card li::before { position: absolute; left: 0; top: 0; display: grid; width: 17px; height: 17px; place-items: center; border-radius: 5px; color: #1b6f53; background: #e6f6ed; content: counter(step); font-size: 8px; font-weight: 750; }
.guide-card li b { display: block; color: #345943; font-size: 9px; }
.guide-card li span { color: #91a598; font-size: 8px; line-height: 1.5; }
.guide-note { display: flex; gap: 6px; margin: 12px 0 0; padding: 8px; border-radius: 8px; color: #8a6b2a; background: #fffaf0; font-size: 8px; line-height: 1.5; }
.empty-line { padding: 12px; color: #9bada2; font-size: 9px; line-height: 1.6; text-align: center; }
.dialog-row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
@media (max-width: 980px) {
  .network-grid { grid-template-columns: 1fr; }
  .network-summary { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 620px) {
  .panel-head, .application-card { flex-direction: column; align-items: flex-start; }
  .network-summary { grid-template-columns: 1fr; }
  .store-table-head { display: none; }
  .store-table-row { grid-template-columns: 1fr 1fr; }
  .dialog-row { grid-template-columns: 1fr; gap: 0; }
}
</style>
