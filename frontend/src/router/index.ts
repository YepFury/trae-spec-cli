import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

export const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/learning' },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { requiresAdmin: false, title: '登录' },
  },
  {
    path: '/learning',
    name: 'learning',
    component: () => import('@/views/LearningView.vue'),
    meta: { requiresAdmin: false, title: '学习' },
  },
  {
    path: '/documents',
    name: 'documents',
    component: () => import('@/views/DocumentsView.vue'),
    meta: { requiresAdmin: true, title: '资料库' },
  },
  {
    path: '/papers',
    name: 'papers',
    component: () => import('@/views/PapersView.vue'),
    meta: { requiresAdmin: true, title: '测评' },
  },
  {
    path: '/papers/:paperId/exam',
    name: 'exam',
    component: () => import('@/views/ExamView.vue'),
    meta: { requiresAdmin: true, title: '考试' },
  },
  {
    path: '/papers/:paperId/result',
    name: 'result',
    component: () => import('@/views/ResultView.vue'),
    meta: { requiresAdmin: true, title: '考试结果' },
  },
  {
    path: '/progress',
    name: 'progress',
    component: () => import('@/views/ProgressView.vue'),
    meta: { requiresAdmin: true, title: '进度' },
  },
  {
    path: '/reports',
    name: 'reports',
    component: () => import('@/views/ReportsView.vue'),
    meta: { requiresAdmin: true, title: '报告' },
  },
  {
    path: '/access-logs',
    name: 'access-logs',
    component: () => import('@/views/AccessLogsView.vue'),
    meta: { requiresAdmin: true, title: '访问信息' },
  },
  {
    path: '/settings/model',
    name: 'model-config',
    component: () => import('@/views/ModelConfigView.vue'),
    meta: { requiresAdmin: true, title: '模型配置' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/learning' },
]

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (to.path === '/login') {
    if (auth.isAdmin) return '/learning'
    return true
  }
  if (to.meta.requiresAdmin) {
    if (!auth.isAdmin) {
      return { path: '/login', query: { redirect: to.fullPath } }
    }
    await auth.ensureLoaded()
    if (!auth.isAdmin) {
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }
  return true
})

export default router
