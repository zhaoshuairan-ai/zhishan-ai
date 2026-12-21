<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Camera, Check, EditPen, Lock, Message, Phone, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import type { UserProfilePayload } from '@/api/types'
import { ApiError } from '@/api/client'
import { AVATAR_PRESETS } from '@/utils/profileAvatar'
import UserAvatar from '@/components/UserAvatar.vue'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean]; saved: [] }>()

const auth = useAuthStore()
const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const saving = ref(false)
const uploadInput = ref<HTMLInputElement | null>(null)
const form = reactive({
  display_name: '',
  real_name: '',
  avatar: '',
  phone: '',
  email: '',
  default_city: '',
  family_name: '',
  note: '',
})

const username = computed(() => auth.user?.username || '')
const roleLabel = computed(() => (auth.user?.role === 'admin' ? '管理员' : '普通用户'))
const hasUploadedAvatar = computed(() => form.avatar.startsWith('data:image/'))

function fillForm() {
  const user = auth.user
  form.display_name = user?.display_name || ''
  form.real_name = user?.real_name || user?.display_name || ''
  form.avatar = user?.avatar || ''
  form.phone = user?.phone || ''
  form.email = user?.email || ''
  form.default_city = user?.default_city || ''
  form.family_name = user?.family_name || ''
  form.note = user?.note || ''
}

watch(visible, (open) => {
  if (open) fillForm()
})

function choosePreset(id: string) {
  form.avatar = id
}

function openUpload() {
  uploadInput.value?.click()
}

function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('头像读取失败'))
    reader.readAsDataURL(file)
  })
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => resolve(image)
    image.onerror = () => reject(new Error('头像图片无法识别'))
    image.src = src
  })
}

async function onUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) {
    ElMessage.warning('请上传 JPG / PNG / WEBP 图片')
    return
  }
  if (file.size > 3 * 1024 * 1024) {
    ElMessage.warning('头像图片不能超过 3MB')
    return
  }
  try {
    const raw = await readFile(file)
    const image = await loadImage(raw)
    const edge = 256
    const canvas = document.createElement('canvas')
    canvas.width = edge
    canvas.height = edge
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('浏览器不支持头像裁切')
    const sourceEdge = Math.min(image.width, image.height)
    const sx = (image.width - sourceEdge) / 2
    const sy = (image.height - sourceEdge) / 2
    ctx.drawImage(image, sx, sy, sourceEdge, sourceEdge, 0, 0, edge, edge)
    form.avatar = canvas.toDataURL('image/jpeg', 0.86)
    ElMessage.success('头像已就绪，保存后生效')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '头像处理失败')
  }
}

function validate(): string {
  if (!form.display_name.trim()) return '昵称不能为空'
  if (!form.real_name.trim()) return '真实称呼不能为空'
  if (form.phone.trim() && !/^\+?[0-9][0-9\-\s*()]{5,29}$/.test(form.phone.trim())) {
    return '手机号格式不正确'
  }
  if (form.email.trim() && !/^[^@\s]{1,64}@[^@\s]{1,120}\.[A-Za-z]{2,8}$/.test(form.email.trim())) {
    return '邮箱格式不正确'
  }
  return ''
}

async function save() {
  const message = validate()
  if (message) {
    ElMessage.warning(message)
    return
  }
  saving.value = true
  try {
    const payload: UserProfilePayload = {
      display_name: form.display_name.trim(),
      real_name: form.real_name.trim(),
      avatar: form.avatar,
      phone: form.phone.trim(),
      email: form.email.trim(),
      default_city: form.default_city.trim(),
      family_name: form.family_name.trim(),
      note: form.note.trim(),
    }
    await auth.updateFullProfile(payload)
    ElMessage.success('个人资料已更新')
    emit('saved')
    visible.value = false
  } catch (error) {
    ElMessage.error(error instanceof ApiError ? error.message : '个人资料保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    class="profile-dialog"
    width="min(94vw, 590px)"
    :close-on-click-modal="false"
    append-to-body
  >
    <template #header>
      <div class="profile-dialog-head">
        <span class="head-mark"><el-icon><EditPen /></el-icon></span>
        <div>
          <strong>编辑个人资料</strong>
          <small>修改后会立即同步到账号卡片、顶部 HUD 与 AI 厨师称呼</small>
        </div>
      </div>
    </template>

    <div class="profile-body">
      <section class="avatar-section">
        <div class="avatar-preview">
          <UserAvatar :avatar="form.avatar" :name="form.display_name || username" :size="82" ring />
          <span class="avatar-glow" aria-hidden="true" />
        </div>
        <div class="avatar-copy">
          <strong>头像</strong>
          <p>选择预设头像，或上传一张方形照片。</p>
          <div class="avatar-actions">
            <button type="button" class="upload-btn" @click="openUpload">
              <el-icon><Camera /></el-icon>
              上传头像
            </button>
            <button v-if="hasUploadedAvatar" type="button" class="reset-avatar" @click="form.avatar = ''">
              恢复默认
            </button>
          </div>
          <input
            ref="uploadInput"
            class="hidden-file"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            @change="onUpload"
          />
        </div>
      </section>

      <div class="preset-row" aria-label="预设头像">
        <button
          v-for="preset in AVATAR_PRESETS"
          :key="preset.id"
          type="button"
          class="preset-avatar"
          :class="{ active: form.avatar === preset.id }"
          :style="{ background: preset.gradient }"
          :title="preset.label"
          :aria-label="preset.label"
          @click="choosePreset(preset.id)"
        >
          <span>{{ preset.emoji }}</span>
          <el-icon v-if="form.avatar === preset.id" class="preset-check"><Check /></el-icon>
        </button>
      </div>

      <section class="form-card">
        <div class="field-grid">
          <label class="field-item">
            <span><el-icon><User /></el-icon> 昵称 <em>*</em></span>
            <el-input v-model="form.display_name" maxlength="20" show-word-limit placeholder="账号卡片展示昵称" />
          </label>
          <label class="field-item">
            <span>真实称呼 <em>*</em></span>
            <el-input v-model="form.real_name" maxlength="20" placeholder="AI 厨师如何称呼你" />
          </label>
          <label class="field-item">
            <span><el-icon><Phone /></el-icon> 手机号</span>
            <el-input v-model="form.phone" maxlength="30" placeholder="选填，用于联系与提醒" />
          </label>
          <label class="field-item">
            <span><el-icon><Message /></el-icon> 邮箱</span>
            <el-input v-model="form.email" maxlength="120" placeholder="选填，用于通知" />
          </label>
          <label class="field-item">
            <span>默认城市</span>
            <el-input v-model="form.default_city" maxlength="80" placeholder="例如：上海" />
          </label>
          <label class="field-item">
            <span>家庭名称</span>
            <el-input v-model="form.family_name" maxlength="80" placeholder="例如：赵家小厨房" />
          </label>
        </div>
        <label class="field-item field-full">
          <span>备注</span>
          <el-input
            v-model="form.note"
            type="textarea"
            :rows="3"
            maxlength="500"
            show-word-limit
            placeholder="口味偏好、配送提示等（选填）"
          />
        </label>
      </section>

      <section class="readonly-card">
        <div>
          <span>用户名</span>
          <strong>{{ username || '—' }}</strong>
          <el-icon><Lock /></el-icon>
        </div>
        <div>
          <span>账号角色</span>
          <strong>{{ roleLabel }}</strong>
        </div>
        <p>用户名、角色、健康画像和企业绑定关系不可在此修改。</p>
      </section>
    </div>

    <template #footer>
      <div class="profile-footer">
        <span class="footer-hint">资料仅用于本账号，不会改变企业绑定关系。</span>
        <div>
          <el-button @click="visible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存资料</el-button>
        </div>
      </div>
    </template>
  </el-dialog>
</template>

<script lang="ts">
export default { name: 'PersonalProfileDialog' }
</script>

<style scoped>
.profile-dialog-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.head-mark {
  display: inline-flex;
  width: 42px;
  height: 42px;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  color: #1f6b52;
  background: linear-gradient(145deg, #ecfbf3, #c9ecd9);
  box-shadow: 0 8px 18px rgba(45, 112, 88, 0.12);
}
.profile-dialog-head strong {
  display: block;
  color: #173f35;
  font-size: 17px;
}
.profile-dialog-head small {
  display: block;
  margin-top: 3px;
  color: #7a8f87;
  font-size: 11.5px;
}
.profile-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.avatar-section {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 15px;
  border: 1px solid rgba(195, 227, 213, 0.8);
  border-radius: 18px;
  background:
    radial-gradient(circle at 100% 0%, rgba(255, 240, 207, 0.65), transparent 52%),
    linear-gradient(140deg, rgba(255, 253, 246, 0.95), rgba(238, 251, 244, 0.9));
}
.avatar-preview {
  position: relative;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
}
.avatar-glow {
  position: absolute;
  inset: -7px;
  z-index: -1;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(144, 222, 186, 0.32), transparent 68%);
}
.avatar-copy {
  min-width: 0;
}
.avatar-copy strong {
  color: #234b3e;
  font-size: 13.5px;
}
.avatar-copy p {
  margin: 4px 0 8px;
  color: #7b8e87;
  font-size: 11.5px;
}
.avatar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.upload-btn,
.reset-avatar {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 11px;
  border: 1px solid rgba(173, 215, 196, 0.9);
  border-radius: 999px;
  color: #276951;
  background: rgba(255, 255, 255, 0.8);
  font-size: 11.5px;
  font-weight: 700;
  cursor: pointer;
}
.upload-btn:hover,
.reset-avatar:hover {
  border-color: #78c7a4;
  background: #f3fcf7;
}
.hidden-file {
  display: none;
}
.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}
.preset-avatar {
  position: relative;
  display: inline-flex;
  width: 44px;
  height: 44px;
  align-items: center;
  justify-content: center;
  border: 2px solid transparent;
  border-radius: 50%;
  font-size: 20px;
  cursor: pointer;
  transition:
    transform 0.16s ease,
    border-color 0.16s ease;
}
.preset-avatar:hover {
  transform: translateY(-2px);
}
.preset-avatar.active {
  border-color: #e8a14e;
  box-shadow: 0 0 0 3px rgba(255, 225, 176, 0.7);
}
.preset-check {
  position: absolute;
  right: -4px;
  bottom: -3px;
  width: 17px;
  height: 17px;
  padding: 3px;
  border-radius: 50%;
  color: #fff;
  background: #e59a45;
}
.form-card {
  padding: 14px;
  border: 1px solid rgba(205, 229, 218, 0.8);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.65);
}
.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.field-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.field-item > span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #5f786e;
  font-size: 11.5px;
  font-weight: 700;
}
.field-item > span em {
  color: #e28a3f;
  font-style: normal;
}
.field-full {
  margin-top: 12px;
}
.readonly-card {
  padding: 12px 14px;
  border: 1px dashed rgba(187, 218, 202, 0.9);
  border-radius: 16px;
  background: rgba(244, 252, 247, 0.75);
}
.readonly-card > div {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-right: 22px;
  color: #6d857b;
  font-size: 11.5px;
}
.readonly-card strong {
  color: #2c5144;
}
.readonly-card p {
  margin: 7px 0 0;
  color: #95a69f;
  font-size: 11px;
  line-height: 1.6;
}
.profile-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.footer-hint {
  color: #8ba098;
  font-size: 11px;
}
:global(.profile-dialog) {
  border-radius: 22px;
  background:
    radial-gradient(circle at 100% 0%, rgba(207, 239, 222, 0.55), transparent 35%),
    linear-gradient(145deg, #fffdf7, #f3fbf6 62%, #edf8f2);
  box-shadow: 0 26px 70px rgba(28, 75, 58, 0.2);
}
:global(.profile-dialog .el-dialog__header) {
  margin-right: 0;
  padding: 20px 22px 0;
}
:global(.profile-dialog .el-dialog__body) {
  max-height: min(66vh, 640px);
  padding: 16px 22px 6px;
  overflow-y: auto;
  overscroll-behavior: contain;
}
:global(.profile-dialog .el-dialog__footer) {
  padding: 10px 22px 20px;
}
@media (max-width: 640px) {
  .avatar-section {
    align-items: flex-start;
  }
  .field-grid {
    grid-template-columns: 1fr;
  }
  .profile-footer {
    align-items: flex-end;
    flex-direction: column;
  }
  .footer-hint {
    display: none;
  }
}
</style>
