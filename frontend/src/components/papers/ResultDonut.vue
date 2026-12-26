<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ score: number }>()

const radius = 48
const circumference = 2 * Math.PI * radius
const progress = computed(() => Math.max(0, Math.min(100, props.score)))
const dashOffset = computed(() => circumference * (1 - progress.value / 100))
</script>

<template>
  <div class="donut" role="img" :aria-label="`本次得分 ${progress} 分（满分 100）`">
    <svg width="140" height="140" viewBox="0 0 120 120">
      <circle cx="60" cy="60" :r="radius" fill="none" stroke="#e5e7eb" stroke-width="10" />
      <circle
        cx="60"
        cy="60"
        :r="radius"
        fill="none"
        stroke="#1f5eff"
        stroke-width="10"
        stroke-linecap="round"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="dashOffset"
        transform="rotate(-90 60 60)"
        style="transition: stroke-dashoffset 0.8s ease"
      />
      <text x="60" y="66" text-anchor="middle" font-size="22" font-weight="700">{{ progress }}</text>
    </svg>
    <p class="sr-only">得分 {{ progress }} 分</p>
  </div>
</template>
