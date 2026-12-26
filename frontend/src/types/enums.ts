export type Role = 'guest' | 'admin'
export type DocumentStatus = 'parsing' | 'completed' | 'failed'
export type PaperStatus =
  | 'generating'
  | 'generated'
  | 'generation_failed'
  | 'in_progress'
  | 'grading'
  | 'completed'
export type AttemptStatus = 'in_progress' | 'grading' | 'grading_failed' | 'completed'
export type QuestionType = 'single_choice' | 'true_false' | 'short_answer'
export type Difficulty = 'easy' | 'medium' | 'hard'
export type ReportStatus = 'generating' | 'generated' | 'generation_failed'
export type KnowledgeLevel = 'not_started' | 'beginner' | 'familiar' | 'mastered'
export type NoteSaveStatus = 'saving' | 'saved' | 'failed'
export type ModelRegion = 'local' | 'domestic' | 'overseas'

export const DOCUMENT_STATUS_LABELS: Record<DocumentStatus, string> = {
  parsing: '解析中',
  completed: '完成',
  failed: '失败',
}

export const PAPER_STATUS_LABELS: Record<PaperStatus, string> = {
  generating: '生成中',
  generated: '已生成',
  generation_failed: '生成失败',
  in_progress: '答题中',
  grading: '判卷中',
  completed: '答题完成',
}

export const QUESTION_TYPE_LABELS: Record<QuestionType, string> = {
  single_choice: '选择',
  true_false: '判断',
  short_answer: '简答',
}

export const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
}

export const REPORT_STATUS_LABELS: Record<ReportStatus, string> = {
  generating: '生成中',
  generated: '已生成',
  generation_failed: '生成失败',
}

export const LEVEL_LABELS: Record<KnowledgeLevel, string> = {
  not_started: '待学习',
  beginner: '入门',
  familiar: '熟悉',
  mastered: '掌握',
}

export const MODEL_REGION_LABELS: Record<ModelRegion, string> = {
  local: '本地',
  domestic: '境内',
  overseas: '境外',
}
