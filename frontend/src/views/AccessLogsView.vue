<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useAccessLogsStore } from '@/stores/accessLogs'
import { ApiError } from '@/api/client'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const store = useAccessLogsStore()
const error = ref('')

async function load() {
  try {
    await store.load(1)
    error.value = ''
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  }
}

function applyFilters() {
  void load().catch(() => toast.error(COPY.msg_network_error))
}

onMounted(load)
</script>

<template>
  <div>
    <div class="card">
      <h2>访问信息</h2>
      <div class="row">
        <label for="al-from">开始日期</label>
        <input id="al-from" v-model="store.filters.date_from" class="input" type="date" />
        <label for="al-to">结束日期</label>
        <input id="al-to" v-model="store.filters.date_to" class="input" type="date" />
        <label for="al-mode">访问模式</label>
        <select id="al-mode" v-model="store.filters.mode" class="select">
          <option value="">全部</option>
          <option value="guest">访客</option>
          <option value="admin">管理员</option>
        </select>
        <button type="button" class="btn primary" @click="applyFilters">筛选</button>
      </div>
      <p class="muted">仅展示脱敏 IP 与脱敏会话标识；原始 IP 加密存储，不通过接口返回。</p>
      <p v-if="error" class="flash" role="alert">{{ error }}</p>
    </div>
    <div class="card">
      <p v-if="!store.items.length" class="muted">暂无访问记录</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>访问时间</th>
            <th>脱敏 IP</th>
            <th>路径</th>
            <th>模式</th>
            <th>UA 哈希</th>
            <th>会话标识</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in store.items" :key="item.id">
            <td>{{ item.access_time }}</td>
            <td>{{ item.ip_masked }}</td>
            <td>{{ item.path }}</td>
            <td>{{ item.mode === 'admin' ? '管理员' : '访客' }}</td>
            <td>{{ item.user_agent_hash || '--' }}</td>
            <td>{{ item.session_tag || '--' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
