<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'
import PrivacyConsentDialog from '@/components/common/PrivacyConsentDialog.vue'
import ExportDialog from '@/components/common/ExportDialog.vue'
import ToastHost from '@/components/common/ToastHost.vue'

const appStore = useAppStore()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const showExport = ref(false)
const lastReportedPath = ref('')

const navItems = computed(() => {
  const items = [{ to: '/learning', label: '学习' }]
  if (auth.isAdmin) {
    items.push(
      { to: '/documents', label: '资料库' },
      { to: '/papers', label: '测评' },
      { to: '/progress', label: '进度' },
      { to: '/reports', label: '报告' },
      { to: '/access-logs', label: '访问信息' },
      { to: '/settings/model', label: '模型配置' },
    )
  }
  return items
})

async function ensureApp() {
  try {
    await appStore.bootstrap()
    await auth.ensureLoaded()
  } catch {
    /* ignore bootstrap failure; views show errors */
  }
}

async function handleLogout() {
  await auth.logout()
  await router.push('/learning')
}

function maybeReportVisit() {
  if (!appStore.initialized || appStore.consentRequired) return
  const path = route.fullPath.split('?')[0]
  if (!path || path === lastReportedPath.value) return
  lastReportedPath.value = path
  void appStore.reportVisit(path)
}

watch(
  () => [route.fullPath, appStore.consentRequired, appStore.initialized] as const,
  () => {
    maybeReportVisit()
  },
)

onMounted(ensureApp)
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <div class="brand">学习助手</div>
      <nav class="nav" aria-label="主导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          active-class="active"
        >
          {{ item.label }}
        </RouterLink>
      </nav>
      <div class="header-actions">
        <button v-if="auth.isAdmin" type="button" class="btn" @click="showExport = true">
          导出我的数据
        </button>
        <button v-if="auth.isAdmin" type="button" class="btn" @click="handleLogout">退出登录</button>
        <RouterLink v-else to="/login" class="btn">管理员登录</RouterLink>
      </div>
    </header>
    <main class="app-main">
      <RouterView />
    </main>
    <PrivacyConsentDialog />
    <ExportDialog v-if="showExport" @close="showExport = false" />
    <ToastHost />
  </div>
</template>
