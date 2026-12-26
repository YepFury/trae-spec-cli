<script setup lang="ts">
import { useToastState } from '@/utils/toast'

const state = useToastState()
</script>

<template>
  <div class="toast-host" aria-live="polite">
    <div v-for="item in state.items" :key="item.id" class="toast" :class="item.type">
      {{ item.message }}
    </div>
  </div>
</template>
