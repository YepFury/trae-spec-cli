<script setup lang="ts">
import { computed } from 'vue'
import {
  DOCUMENT_STATUS_LABELS,
  PAPER_STATUS_LABELS,
  REPORT_STATUS_LABELS,
  type DocumentStatus,
  type PaperStatus,
  type ReportStatus,
} from '@/types/enums'

const props = defineProps<{ status: string; kind?: 'document' | 'paper' | 'report' }>()

const label = computed(() => {
  if (props.kind === 'document') return DOCUMENT_STATUS_LABELS[props.status as DocumentStatus] ?? props.status
  if (props.kind === 'paper') return PAPER_STATUS_LABELS[props.status as PaperStatus] ?? props.status
  if (props.kind === 'report') return REPORT_STATUS_LABELS[props.status as ReportStatus] ?? props.status
  return props.status
})
</script>

<template>
  <span class="badge" :data-status="status">{{ label }}</span>
</template>
