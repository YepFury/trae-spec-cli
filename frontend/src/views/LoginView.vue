<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ApiError } from '@/api/client'
import { COPY } from '@/utils/copy'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const username = ref('admin')
const password = ref('')
const error = ref('')
const submitting = ref(false)

async function submit() {
  error.value = ''
  submitting.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/learning'
    await router.push(redirect)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_wrong_credentials
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="card" style="max-width: 420px; margin: 40px auto">
    <h2>管理员登录</h2>
    <form class="stack" @submit.prevent="submit">
      <label for="login-username">账号</label>
      <input id="login-username" v-model="username" class="input" autocomplete="username" required />
      <label for="login-password">密码</label>
      <input
        id="login-password"
        v-model="password"
        class="input"
        type="password"
        autocomplete="current-password"
        required
      />
      <p v-if="error" class="flash" role="alert">{{ error }}</p>
      <button type="submit" class="btn primary" :disabled="submitting">登录</button>
    </form>
    <p class="muted">
      访客无需登录，可直接前往 <RouterLink to="/learning">学习页</RouterLink>。
    </p>
  </div>
</template>
