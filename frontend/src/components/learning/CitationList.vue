<script setup lang="ts">
import { ref } from 'vue'
import type { Citation } from '@/types/api'

const props = defineProps<{ citations: Citation[] }>()
const expanded = ref<Record<string, boolean>>({})

function toggle(id: string) {
  expanded.value = { ...expanded.value, [id]: !expanded.value[id] }
}
</script>

<template>
  <div v-if="props.citations.length" class="citations">
    <div v-for="c in props.citations" :key="c.chunk_id" class="citation">
      <button type="button" class="btn" @click="toggle(c.chunk_id)">
        {{ c.document_name || '引用来源' }}
        <template v-if="c.page_or_section">（{{ c.page_or_section }}）</template>
      </button>
      <p v-if="expanded[c.chunk_id]" class="muted">{{ c.excerpt }}</p>
    </div>
  </div>
</template>
