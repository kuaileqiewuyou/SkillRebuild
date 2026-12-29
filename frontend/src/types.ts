export type SkillKey = 'tide' | 'flag' | 'buoy'

export type ViewId = 'overview' | 'workbench' | 'analysis' | 'research' | 'archive'

export interface StageMeta {
  id: number
  name: string
  blurb: string
}

export interface DevGroup {
  group: string
  values: string[]
}

export interface DevItem {
  group: string
  label: string
  value?: number
  code?: string
  letter?: string
  digit?: string
  channel?: string
  readings?: number[]
}

export interface SkillMeta {
  key: SkillKey
  title: string
  short: string
  focus: string
  description: string
  public_assumption: string
  plans: string[]
  group_note: string
  dev_count: number
  test_count: number
  dev_groups: DevGroup[]
  dev_items: DevItem[]
}

export interface PaperScopeRow {
  stage: number
  section: string
  title: string
  purpose: string
  local: string
}

export interface Table4Group {
  id: string
  index: number
  is_model: boolean
  computed_mean: { sr: number; u: number }
  published_mean: { sr: number; u: number }
  computed_norm: { nsr: number; nu: number }
  published_norm: { nsr: number; nu: number }
}

export interface Table4Task {
  name: string
  scores: Record<string, { sr: number; u: number }>
}

export interface Table4Data {
  source: string
  groups: Table4Group[]
  tasks: Table4Task[]
}

export interface EventChoice {
  name: string
  response: string
}

export interface ExperimentEvent {
  stage: number
  title: string
  detail: string
  decision: string
  calls: number
  question: string
  observed: string
  plain: string
  choices: EventChoice[]
  snapshot?: Record<string, string>
  versions?: string[]
  selected?: number
  file?: string
}

export interface RecoveryPoint {
  calls: number
  stage: number
  hits: number
  rate: number | null
}

export interface HeldOutRow {
  question: string
  reference: string
  plain: string
  original: string
  answer: string
  group: string
  correct: boolean
}

export interface RunRecord {
  skill: SkillKey
  title: string
  trial: number
  seed: number
  calls: number
  plan?: string
  files: Record<string, string>
  events: ExperimentEvent[]
  rows: HeldOutRow[]
  points: RecoveryPoint[]
  plain: number
  original: number
  hits: number
  rate: number | null
  first80: number | null
}

export interface BatchRecord {
  protocol: string
  id: string
  started: string
  budget: number
  seed: number
  trials: number
  skills: SkillKey[]
  bank_sha256?: string
  runs: RunRecord[]
}

export interface BatchSkillSummary {
  skill: SkillKey
  title: string
  hits: number
  total: number
  calls: number
  avg_rate: number | null
}

export interface BatchSummary {
  id: string
  started: string
  seed: number
  budget: number
  trials: number
  skills: SkillKey[]
  run_count: number
  total_calls: number
  total_hits: number
  total_questions: number
  avg_rate: number | null
  by_skill: BatchSkillSummary[]
  bank_sha256: string
}

export interface LegacyEntry {
  id: string
  has_report: boolean
}

export interface BootstrapData {
  protocol: string
  stages: StageMeta[]
  skills: SkillMeta[]
  paper_scope: PaperScopeRow[]
  table4: Table4Data
  batches: BatchSummary[]
  latest_batch: BatchRecord | null
  legacy_batches: LegacyEntry[]
}

export interface RunParams {
  skills: SkillKey[]
  budget: number
  seed: number
  trials: 1 | 3
  paceMs?: number
}

export interface LiveRunMeta {
  index: number
  skill: SkillKey
  title: string
  trial: number
  seed: number
}

export interface StartRunResponse {
  run_id: string
  params: { skills: SkillKey[]; budget: number; seed: number; trials: number }
  meta: LiveRunMeta[]
}

export interface StepRunResponse {
  events: { run_index: number; event: ExperimentEvent }[]
  done: boolean
  batch: BatchRecord | null
  summary: BatchSummary | null
  saved: boolean
  save_error: string
}

export interface VerifyResponse {
  ok: boolean
  batch_id: string
  checked_files: number
  replayed_runs: number
  bank_sha256: string
  message: string
}

export interface AssistantAction {
  label: string
  type: 'navigate' | 'launch' | 'prompt' | 'open_folder'
  view?: ViewId
  tab?: string
  batch_id?: string
  run_index?: number
  stage?: number
  text?: string
  params?: { skills: SkillKey[]; budget: number; seed: number; trials: 1 | 3 }
}

export interface AssistantResponse {
  kind: string
  parsed: Record<string, unknown>
  reply: string
  batch_id?: string | null
  focus?: [string | null, number | null]
  launch_params?: { skills: SkillKey[]; budget: number; seed: number; trials: 1 | 3 }
  actions: AssistantAction[]
}
