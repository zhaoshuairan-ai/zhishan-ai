<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminApi, type FeedbackItem } from '@/api/admin'
import { ApiError } from '@/api/client'
import { formatShanghaiDate, formatShanghaiDateTime } from '@/utils/datetime'

const loading = ref(false)
const errorMessage = ref('')
const items = ref<FeedbackItem[]>([])
const stats = ref({ open: 0, resolved: 0, total: 0 })
const filter = reactive({ status: '' })

const dialogOpen = ref(false)
const active = ref<FeedbackItem | null>(null)
const reply = ref('')
const saving = ref(false)

const filteredItems = computed(() =>
  items.value.map((item, index) => ({
    ...item,
    displayIndex: index + 1,
    feedbackCode: feedbackCode(item, index),
  })),
)
const openCount = computed(() => stats.value.open || 0)
const resolvedCount = computed(() => stats.value.resolved || 0)
const totalCount = computed(
  () => stats.value.total || openCount.value + resolvedCount.value,
)
const replyError = ref('')

// 顶部状态按钮：全部 -> 已处理 -> 待处理
const statusTabs = computed(() => [
  { value: '', label: '全部', count: totalCount.value },
  { value: 'resolved', label: '已处理', count: resolvedCount.value },
  { value: 'open', label: '待处理', count: openCount.value },
])

function selectStatus(value: string) {
  if (filter.status === value) return
  filter.status = value
  void load()
}

function feedbackCode(item: FeedbackItem, index: number) {
  const date = formatShanghaiDate(item.created_at).replace(/-/g, '')
  return `FB-${date === '—' ? '00000000' : date}-${String(index + 1).padStart(3, '0')}`
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await adminApi.feedback({
      status: filter.status,
      page: 1,
      per_page: 100,
    })
    items.value = data.items
    stats.value = {
      open: data.stats.open,
      resolved: data.stats.resolved,
      total: data.stats.total || data.stats.open + data.stats.resolved,
    }
  } catch (error) {
    errorMessage.value = (error as ApiError).message || '反馈加载失败'
  } finally {
    loading.value = false
  }
}

function openResolve(item: FeedbackItem) {
  active.value = item
  reply.value = item.reply || ''
  replyError.value = ''
  dialogOpen.value = true
}

async function reopenFeedback(item: FeedbackItem) {
  try {
    await ElMessageBox.confirm(
      '重新打开后，该反馈会回到「待处理」，并同步到用户 C 端「我的反馈」。',
      '重新打开反馈',
      { confirmButtonText: '确认重新打开', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await adminApi.resolveFeedback(item.id, 'open', item.reply || '')
    ElMessage.success('反馈已重新打开，C 端状态同步为待处理')
    await load()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '操作失败')
  }
}

async function saveResolve(status: 'resolved' | 'open') {
  if (!active.value) return
  if (status === 'resolved' && !reply.value.trim()) {
    replyError.value = '请填写回复内容后再标记已处理'
    return
  }
  replyError.value = ''
  saving.value = true
  try {
    if (status === 'resolved') {
      await adminApi.replyFeedback(
        active.value.id,
        reply.value.trim(),
      )
    } else {
      await adminApi.resolveFeedback(
        active.value.id,
        status,
        reply.value.trim(),
      )
    }
    ElMessage.success(status === 'resolved' ? '反馈已处理' : '已重新打开')
    dialogOpen.value = false
    await load()
  } catch (error) {
    ElMessage.error((error as ApiError).message || '处理失败')
  } finally {
    saving.value = false
  }
}

function formatTime(value: string) {
  return formatShanghaiDateTime(value)
}

onMounted(load)
</script>

<template>
  <div class="admin-page">
    <header class="page-head">
      <div>
        <h1 class="page-title">用户反馈</h1>
        <p class="page-sub">
          平台运营反馈工作台：查看联系方式、关联分析记录与处理闭环；回复会同步到 C 端「我的反馈」。
          本页只处理个人/家庭用户反馈，不涉及 B 端企业订单或供应链工单。
        </p>
      </div>
      <div class="head-actions">
        <el-button :loading="loading" @click="load">刷新</el-button>
      </div>
    </header>

    <div class="feedback-status-tabs" role="tablist" aria-label="反馈状态筛选">
      <button
        v-for="tab in statusTabs"
        :key="tab.value || 'all'"
        type="button"
        role="tab"
        class="feedback-status-tab"
        :class="{ active: filter.status === tab.value }"
        :aria-selected="filter.status === tab.value"
        @click="selectStatus(tab.value)"
      >
        {{ tab.label }}
        <span>{{ tab.count }}</span>
      </button>
    </div>

    <p class="scope-hint">
      全部 {{ totalCount }} 条 = 已处理 {{ resolvedCount }} + 待处理 {{ openCount }}；
      概览「待处理反馈 {{ openCount }} 条」与本页同源，处理结果会同步 C 端「我的反馈 / 新回复」。
    </p>

    <el-alert
      v-if="errorMessage"
      :title="errorMessage"
      type="error"
      show-icon
      :closable="false"
      class="mb"
    />

    <div v-loading="loading" class="card table-card">
      <div v-if="!filteredItems.length" class="empty-text">暂无用户反馈</div>

      <el-table v-else :data="filteredItems" row-key="id" size="small" stripe>
        <el-table-column label="反馈编号" width="144">
          <template #default="{ row }">
            <span class="record-code">{{ row.feedbackCode }}</span>
          </template>
        </el-table-column>
        <el-table-column label="用户" width="96">
          <template #default="{ row }">
            <strong>{{ row.username || `用户 #${row.user_id}` }}</strong>
          </template>
        </el-table-column>
        <el-table-column prop="content" label="反馈内容" min-width="220">
          <template #default="{ row }">
            <span class="feedback-content">{{ row.content }}</span>
          </template>
        </el-table-column>
        <el-table-column label="关联记录" width="112">
          <template #default="{ row }">
            <span v-if="row.record_id" class="record-link">
              {{ row.record_food_name || '分析记录' }} #{{ row.record_id }}
            </span>
            <span v-else class="muted-cell">未关联</span>
          </template>
        </el-table-column>
        <el-table-column prop="contact" label="联系方式" width="150">
          <template #default="{ row }">
            <span class="contact-cell">{{ row.contact || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'resolved' ? 'success' : 'warning'">
              {{ row.status_label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" width="158">
          <template #default="{ row }">
            <span class="datetime-cell">{{ formatTime(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <template v-if="row.status === 'resolved'">
              <el-button size="small" text type="primary" @click="openResolve(row)">查看</el-button>
              <el-button size="small" text type="warning" @click="reopenFeedback(row)">重新打开</el-button>
            </template>
            <el-button v-else size="small" text type="primary" @click="openResolve(row)">处理</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialogOpen" title="处理用户反馈" width="min(94vw, 560px)">
      <div v-if="active" class="feedback-detail">
        <p class="feedback-user">
          {{ active.username || `用户 #${active.user_id}` }} · {{ formatTime(active.created_at) }}
        </p>
        <p class="feedback-body">{{ active.content }}</p>
        <p v-if="active.contact" class="feedback-contact">联系方式：{{ active.contact }}</p>
        <p v-if="active.record_id" class="feedback-contact">
          关联分析记录：{{ active.record_food_name || '分析记录' }} #{{ active.record_id }}
          <span v-if="active.record_status_label">· {{ active.record_status_label }}</span>
        </p>
        <div v-if="active.status === 'resolved' && active.reply" class="reply-history">
          <div class="reply-history-head">
            <strong>已回复 · 处理闭环</strong>
            <span>{{ active.handled_by || '平台管理员' }} · {{ formatTime(active.updated_at) }}</span>
          </div>
          <p>{{ active.reply }}</p>
          <small>回复已同步至 C 端「我的反馈 / 新回复」，重新打开后会回到待处理。</small>
        </div>
        <div class="reply-field">
          <label class="reply-label">回复内容 <span>*</span></label>
          <el-input
            v-model="reply"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="必填：回复会同步到用户的「我的反馈」"
            @input="replyError = ''"
          />
          <p v-if="replyError" class="reply-error">{{ replyError }}</p>
        </div>
      </div>

      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button v-if="active?.status === 'resolved'" :loading="saving" @click="saveResolve('open')">
          重新打开
        </el-button>
        <el-button type="primary" :loading="saving" @click="saveResolve('resolved')">
          标记已处理
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}

.page-title {
  margin: 0;
  color: #173e32;
  font-size: 22px;
  font-weight: 800;
}

.page-sub {
  margin: 5px 0 0;
  color: #7b8f86;
  font-size: 12.5px;
  line-height: 1.6;
}

.feedback-status-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.scope-hint {
  margin: 0 0 12px;
  padding: 9px 12px;
  border: 1px solid rgba(255, 138, 91, 0.2);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.62);
  color: #8a6d5e;
  font-size: 11.5px;
  line-height: 1.7;
}

.datetime-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  color: #6b4f42;
}

.contact-cell {
  color: #6b4f42;
  font-size: 11.5px;
  word-break: break-all;
}

.record-link {
  color: #4f46e5;
  font-size: 11px;
  line-height: 1.5;
}

.muted-cell {
  color: #9a8175;
}

.reply-history {
  margin: 10px 0 12px;
  padding: 11px 12px;
  border: 1px solid rgba(34, 197, 94, 0.22);
  border-radius: 11px;
  background: #f2fcf6;
}

.reply-history-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}

.reply-history-head strong {
  color: #166534;
  font-size: 12px;
}

.reply-history-head span {
  color: #6b8f7a;
  font-size: 10.5px;
}

.reply-history p {
  margin: 6px 0 4px;
  color: #24513b;
  font-size: 12.5px;
  line-height: 1.7;
}

.reply-history small {
  color: #6b8f7a;
  font-size: 10.5px;
  line-height: 1.55;
}

.feedback-status-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 34px;
  padding: 0 14px;
  border: 1px solid #e1ece6;
  border-radius: 999px;
  background: #ffffff;
  color: #607b70;
  font-family: inherit;
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease, color 0.15s ease;
}

.feedback-status-tab > span {
  display: inline-grid;
  place-items: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: #f0f6f3;
  color: #71877c;
  font-size: 10px;
}

.feedback-status-tab:hover {
  border-color: #9bcdb7;
  color: #246b53;
}

.feedback-status-tab.active {
  border-color: #14796b;
  background: #14796b;
  color: #ffffff;
}

.feedback-status-tab.active > span {
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
}

.table-card {
  padding: 10px;
}

.feedback-content {
  display: -webkit-box;
  overflow: hidden;
  color: #4b3429;
  font-size: 12.5px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.empty-text {
  padding: 24px;
  color: #8a9e94;
  text-align: center;
  font-size: 13px;
}

.feedback-detail {
  display: grid;
  gap: 10px;
}

.feedback-user {
  margin: 0;
  color: #7b8f86;
  font-size: 11.5px;
}

.feedback-body {
  margin: 0;
  padding: 12px;
  border-radius: 9px;
  background: #f6faf8;
  color: #294d3e;
  font-size: 13px;
  line-height: 1.8;
}

.feedback-contact {
  margin: 0;
  color: #647a70;
  font-size: 12px;
}

.record-code {
  color: #527064;
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  white-space: nowrap;
}

.reply-field {
  display: grid;
  gap: 6px;
}

.reply-label {
  color: #3a5b4e;
  font-size: 12.5px;
  font-weight: 700;
}

.reply-label span {
  color: #c0392b;
}

.reply-error {
  margin: 0;
  color: #c0392b;
  font-size: 11.5px;
}

</style>
