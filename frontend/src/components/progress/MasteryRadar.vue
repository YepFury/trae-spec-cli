<script setup lang="ts">
import { computed } from 'vue'
import type { KnowledgePointView } from '@/types/models'

const props = defineProps<{ points: KnowledgePointView[] }>()

const MAX_DIMENSIONS = 12
const sorted = computed(() => [...props.points].sort((a, b) => a.mastery - b.mastery || a.name.localeCompare(b.name)))
const displayPoints = computed(() => sorted.value.slice(0, MAX_DIMENSIONS))
const truncated = computed(() => props.points.length > MAX_DIMENSIONS)

const SIZE = 240
const CENTER = SIZE / 2
const RADIUS = 90

const vertices = computed(() => {
  const n = displayPoints.value.length
  if (!n) return ''
  return displayPoints.value
    .map((p, i) => {
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2
      const r = (Math.max(0, Math.min(100, p.mastery)) / 100) * RADIUS
      return `${(CENTER + r * Math.cos(angle)).toFixed(1)},${(CENTER + r * Math.sin(angle)).toFixed(1)}`
    })
    .join(' ')
})

const axes = computed(() => {
  const n = displayPoints.value.length
  if (!n) return []
  return displayPoints.value.map((p, i) => {
    const angle = (Math.PI * 2 * i) / n - Math.PI / 2
    return {
      x2: CENTER + RADIUS * Math.cos(angle),
      y2: CENTER + RADIUS * Math.sin(angle),
      lx: CENTER + (RADIUS + 16) * Math.cos(angle),
      ly: CENTER + (RADIUS + 16) * Math.sin(angle),
      name: p.name,
    }
  })
})
</script>

<template>
  <div class="card">
    <h3>知识点掌握度</h3>
    <p v-if="!displayPoints.length" class="muted">暂无知识点数据</p>
    <template v-else>
      <svg
        :width="SIZE"
        :height="SIZE"
        role="img"
        :aria-label="`知识点掌握度雷达图，共 ${displayPoints.length} 个维度`"
      >
        <circle :cx="CENTER" :cy="CENTER" :r="RADIUS" fill="none" stroke="#d9dee7" />
        <line
          v-for="(a, idx) in axes"
          :key="idx"
          :x1="CENTER"
          :y1="CENTER"
          :x2="a.x2"
          :y2="a.y2"
          stroke="#e5e7eb"
        />
        <polygon :points="vertices" fill="rgba(31,94,255,0.25)" stroke="#1f5eff" stroke-width="2" />
        <text v-for="(a, idx) in axes" :key="`t-${idx}`" :x="a.lx" :y="a.ly" font-size="10" text-anchor="middle">
          {{ a.name.slice(0, 6) }}
        </text>
      </svg>
      <p v-if="truncated" class="muted">仅展示掌握度最低的 12 个知识点</p>
      <table class="sr-only">
        <caption>知识点掌握度数据</caption>
        <tbody>
          <tr v-for="p in displayPoints" :key="p.normalized_name">
            <td>{{ p.name }}</td>
            <td>{{ p.mastery }}</td>
          </tr>
        </tbody>
      </table>
    </template>
  </div>
</template>
