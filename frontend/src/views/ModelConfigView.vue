<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useModelConfigsStore } from '@/stores/modelConfigs'
import { ApiError } from '@/api/client'
import { MODEL_REGION_LABELS, type ModelRegion } from '@/types/enums'
import type { ModelConfigItem } from '@/types/models'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const store = useModelConfigsStore()
const form = ref({
  provider: '',
  region: 'domestic' as ModelRegion,
  base_url: '',
  model_name: '',
  api_key: '',
  timeout_s: 30,
})
const editingId = ref<string | null>(null)
const error = ref('')
const creating = ref(false)

function resetForm() {
  editingId.value = null
  form.value = {
    provider: '',
    region: 'domestic',
    base_url: '',
    model_name: '',
    api_key: '',
    timeout_s: 30,
  }
}

function editConfig(cfg: ModelConfigItem) {
  editingId.value = cfg.id
  form.value = {
    provider: cfg.provider,
    region: cfg.region,
    base_url: cfg.base_url,
    model_name: cfg.model_name,
    api_key: '',
    timeout_s: cfg.timeout_s,
  }
  error.value = ''
}

async function load() {
  try {
    await store.load()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function create() {
  error.value = ''
  const isEdit = Boolean(editingId.value)
  if (
    !form.value.provider ||
    !form.value.base_url ||
    !form.value.model_name ||
    (!isEdit && !form.value.api_key)
  ) {
    error.value = '请完整填写供应商、Base URL、模型名与 API Key'
    return
  }
  if (isEdit && !window.confirm('修改模型配置只影响之后的新 AI 调用，确定更新？')) return
  creating.value = true
  try {
    if (isEdit && editingId.value) {
      const payload: Record<string, unknown> = {
        provider: form.value.provider,
        region: form.value.region,
        base_url: form.value.base_url,
        model_name: form.value.model_name,
        timeout_s: form.value.timeout_s,
      }
      if (form.value.api_key) payload.api_key = form.value.api_key
      await store.update(editingId.value, payload)
      toast.success('模型配置已更新')
    } else {
      await store.create({ ...form.value })
      toast.success('模型配置已保存')
    }
    resetForm()
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  } finally {
    creating.value = false
  }
}

async function test(id: string) {
  try {
    const res = await store.test(id)
    if (res.ok) toast.success('连通性测试通过')
    else toast.error(`连通性测试失败：${res.error_code || '未知错误'}`)
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function activate(id: string) {
  if (!window.confirm('切换生效模型只影响之后的新 AI 调用，确定激活？')) return
  try {
    await store.activate(id)
    toast.success('模型已激活')
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function deactivate(id: string) {
  try {
    await store.deactivate(id)
    toast.success('模型已停用')
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="card">
      <h2>模型配置</h2>
      <p class="muted">API Key 加密存储且不会回显；境外模型在合规确认前禁止启用；激活前需通过连通性测试。</p>
      <div class="row">
        <label for="mc-provider">供应商</label>
        <input id="mc-provider" v-model="form.provider" class="input" placeholder="例如 openai-compatible" />
        <label for="mc-region">区域</label>
        <select id="mc-region" v-model="form.region" class="select">
          <option value="local">本地</option>
          <option value="domestic">境内</option>
          <option value="overseas">境外</option>
        </select>
        <label for="mc-url">Base URL</label>
        <input id="mc-url" v-model="form.base_url" class="input" placeholder="https://.../v1" />
        <label for="mc-model">模型名</label>
        <input id="mc-model" v-model="form.model_name" class="input" />
        <label for="mc-key">API Key</label>
        <input id="mc-key" v-model="form.api_key" class="input" type="password" autocomplete="off" />
        <label for="mc-timeout">超时(s)</label>
        <input id="mc-timeout" v-model.number="form.timeout_s" class="input" type="number" min="1" style="width: 80px" />
        <button type="button" class="btn primary" :disabled="creating" data-testid="create-model" @click="create">
          {{ editingId ? '更新配置' : '保存配置' }}
        </button>
        <button v-if="editingId" type="button" class="btn" data-testid="cancel-edit" @click="resetForm">
          取消编辑
        </button>
      </div>
      <p v-if="error" class="flash" role="alert">{{ error }}</p>
    </div>

    <div class="card">
      <h3>已配置模型</h3>
      <p v-if="!store.items.length" class="muted">暂无模型配置</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>供应商</th>
            <th>区域</th>
            <th>模型</th>
            <th>超时</th>
            <th>连通性</th>
            <th>生效</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="cfg in store.items" :key="cfg.id" :data-model-id="cfg.id">
            <td>{{ cfg.provider }}</td>
            <td>{{ MODEL_REGION_LABELS[cfg.region] }}</td>
            <td>{{ cfg.model_name }}</td>
            <td>{{ cfg.timeout_s }}s</td>
            <td>{{ cfg.connectivity_status }}</td>
            <td>{{ cfg.is_active ? '生效中' : '未激活' }}</td>
            <td class="row">
              <button type="button" class="btn" data-testid="edit-model" @click="editConfig(cfg)">
                编辑
              </button>
              <button type="button" class="btn" :disabled="store.testingId === cfg.id" @click="test(cfg.id)">
                测试连通性
              </button>
              <button
                type="button"
                class="btn primary"
                data-testid="activate-model"
                :disabled="cfg.is_active"
                @click="activate(cfg.id)"
              >
                激活
              </button>
              <button type="button" class="btn" :disabled="!cfg.is_active" @click="deactivate(cfg.id)">
                停用
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
