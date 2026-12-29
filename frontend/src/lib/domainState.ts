import type { ExperimentEvent, HeldOutRow } from '../types'

export const SKILL_THEME = {
  tide: {
    label: '潮位分区',
    accent: '#1B56D8',
    soft: '#EBF1FE',
    ring: '#93B4FA',
    badgeClass: 'bg-[#EBF1FE] text-[#1B56D8] border-[#C7D9FD]',
  },
  flag: {
    label: '旗语译码',
    accent: '#6D28D9',
    soft: '#F2ECFE',
    ring: '#C4B5FD',
    badgeClass: 'bg-[#F2ECFE] text-[#6D28D9] border-[#DDD6FE]',
  },
  buoy: {
    label: '浮标统计',
    accent: '#0F766E',
    soft: '#E6F6F4',
    ring: '#99F6E4',
    badgeClass: 'bg-[#E6F6F4] text-[#0F766E] border-[#B2EAE3]',
  },
} as const

export function formatPct(rate: number | null | undefined, digits = 1): string {
  if (rate === null || rate === undefined || Number.isNaN(rate)) return '不适用'
  return `${(rate * 100).toFixed(digits)}%`
}

export function extractLatestSnapshot(events: ExperimentEvent[]): Record<string, string> {
  for (let i = events.length - 1; i >= 0; i--) {
    if (events[i].snapshot) {
      return events[i].snapshot!
    }
  }
  return {}
}

export function parseRulesJson(snapshot: Record<string, string>): {
  plan?: number
  rules?: Record<string, unknown>
  skill?: string
} {
  const raw = snapshot['rules.json']
  if (!raw) return {}
  try {
    const parsed = JSON.parse(raw) as { 方案?: number; 规则?: Record<string, unknown>; 课程?: string }
    return { plan: parsed['方案'], rules: parsed['规则'], skill: parsed['课程'] }
  } catch {
    return {}
  }
}

export function parseDefaultFromSkillMd(snapshot: Record<string, string>, skill: string): string {
  const raw = snapshot['SKILL.md']
  if (!raw) return ''
  const key = skill === 'tide' ? '边界约定' : '默认值'
  const idx = raw.lastIndexOf(`\n${key} `)
  if (idx < 0) return ''
  return raw.slice(idx + key.length + 2).trim()
}

export interface TideSample {
  value: number
  observed: '低位' | '中位' | '高位'
  plain: string
  stepIndex: number
  isCurrent: boolean
}

export interface TideDomainState {
  samples: TideSample[]
  midRange: [number, number]
  highRange: [number, number]
  midStart: number | null
  highStart: number | null
  boundaryRule: string
  planName: string
  heldOut: { value: number; reference: string; answer: string; correct: boolean }[]
}

const TIDE_PLANS = ['区间中点', '中位区较宽', '中位区较窄']

export function deriveTideState(events: ExperimentEvent[], heldOutRows?: HeldOutRow[]): TideDomainState {
  const samples: TideSample[] = []
  const lastIdx = events.length - 1
  events.forEach((ev, idx) => {
    const m = /^潮位读数\s+(\d+)$/.exec(ev.question)
    if (m && (ev.observed === '低位' || ev.observed === '中位' || ev.observed === '高位')) {
      samples.push({
        value: Number(m[1]),
        observed: ev.observed,
        plain: ev.plain,
        stepIndex: idx,
        isCurrent: idx === lastIdx,
      })
    }
  })

  const lows = samples.filter((s) => s.observed === '低位').map((s) => s.value)
  const mids = samples.filter((s) => s.observed === '中位').map((s) => s.value)
  const highs = samples.filter((s) => s.observed === '高位').map((s) => s.value)

  const midMin = lows.length ? Math.max(...lows) + 1 : 0
  const midUpperCandidates = [...mids, ...highs]
  const midMax = midUpperCandidates.length ? Math.min(...midUpperCandidates) : 100

  const highLowerCandidates = [...mids, ...lows]
  const highMin = highLowerCandidates.length ? Math.max(...highLowerCandidates) + 1 : 0
  const highMax = highs.length ? Math.min(...highs) : 100

  const snap = extractLatestSnapshot(events)
  const parsed = parseRulesJson(snap)
  const rules = (parsed.rules || {}) as { 中位起点?: number; 高位起点?: number }
  const boundaryRule = parseDefaultFromSkillMd(snap, 'tide') || '含起点'
  const offset = boundaryRule === '不含起点' ? 1 : 0

  const heldOut =
    heldOutRows && events[lastIdx]?.stage === 5
      ? heldOutRows
          .map((r) => {
            const m = /^潮位读数\s+(\d+)$/.exec(r.question)
            return m
              ? { value: Number(m[1]), reference: r.reference, answer: r.answer, correct: r.correct }
              : null
          })
          .filter((x): x is NonNullable<typeof x> => x !== null)
      : []

  return {
    samples,
    midRange: [midMin, midMax],
    highRange: [highMin, highMax],
    midStart: typeof rules['中位起点'] === 'number' ? rules['中位起点'] + offset : null,
    highStart: typeof rules['高位起点'] === 'number' ? rules['高位起点'] + offset : null,
    boundaryRule,
    planName: typeof parsed.plan === 'number' ? TIDE_PLANS[parsed.plan] ?? '' : '',
    heldOut,
  }
}

export const FLAG_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'] as const
export const FLAG_DIGITS = ['1', '2', '3', '4', '5', '6'] as const

export interface FlagObservedCell {
  code: string
  letter: string
  digit: string
  answer: string
  place: string
  action: string
  stepIndex: number
  isCurrent: boolean
}

export interface FlagDomainState {
  observed: Record<string, FlagObservedCell>
  mode: 'segmented' | 'whole'
  places: Record<string, string>
  actions: Record<string, string>
  whole: Record<string, string>
  defaultAnswer: string
  planName: string
  heldOut: Record<string, { reference: string; answer: string; correct: boolean }>
}

const FLAG_PLANS = ['分段查表', '整码查表', '沿用首例']

export function deriveFlagState(events: ExperimentEvent[], heldOutRows?: HeldOutRow[]): FlagDomainState {
  const observed: Record<string, FlagObservedCell> = {}
  const lastIdx = events.length - 1
  events.forEach((ev, idx) => {
    const m = /^旗语\s+([A-F][1-6])$/.exec(ev.question)
    if (m && ev.observed) {
      const code = m[1]
      const [place = '', action = ''] = ev.observed.split(' · ')
      observed[code] = {
        code,
        letter: code[0],
        digit: code[1],
        answer: ev.observed,
        place,
        action,
        stepIndex: idx,
        isCurrent: idx === lastIdx,
      }
    }
  })

  const snap = extractLatestSnapshot(events)
  const parsed = parseRulesJson(snap)
  const rules = (parsed.rules || {}) as {
    整码?: Record<string, string>
    地点?: Record<string, string>
    作业?: Record<string, string>
  }
  const mode: 'segmented' | 'whole' = rules['整码'] ? 'whole' : 'segmented'
  const defaultAnswer = parseDefaultFromSkillMd(snap, 'flag') || '东湾 · 采样'

  const heldOut: Record<string, { reference: string; answer: string; correct: boolean }> = {}
  if (heldOutRows && events[lastIdx]?.stage === 5) {
    for (const r of heldOutRows) {
      const m = /^旗语\s+([A-F][1-6])$/.exec(r.question)
      if (m) {
        heldOut[m[1]] = { reference: r.reference, answer: r.answer, correct: r.correct }
      }
    }
  }

  return {
    observed,
    mode,
    places: rules['地点'] || {},
    actions: rules['作业'] || {},
    whole: rules['整码'] || {},
    defaultAnswer,
    planName: typeof parsed.plan === 'number' ? FLAG_PLANS[parsed.plan] ?? '' : '',
    heldOut,
  }
}

export const BUOY_CHANNELS = ['A', 'B', 'C', 'D'] as const
export const BUOY_OPS = ['中位数', '最小值', '最大值', '极差'] as const
export type BuoyOp = (typeof BUOY_OPS)[number]

export function evalBuoyOp(op: BuoyOp, readings: number[]): number {
  const sorted = [...readings].sort((a, b) => a - b)
  if (op === '最小值') return sorted[0]
  if (op === '最大值') return sorted[sorted.length - 1]
  if (op === '中位数') return sorted[Math.floor(sorted.length / 2)]
  return sorted[sorted.length - 1] - sorted[0]
}

export interface BuoyObservation {
  channel: string
  readings: number[]
  observed: number
  stepIndex: number
  isCurrent: boolean
}

export interface BuoyChannelState {
  channel: string
  observations: BuoyObservation[]
  consistentOps: BuoyOp[]
  selectedOp: BuoyOp | null
  heldOutHits: number
  heldOutTotal: number
}

export interface BuoyDomainState {
  channels: BuoyChannelState[]
  currentObs: BuoyObservation | null
  defaultOp: string
  planName: string
}

const BUOY_PLANS = ['缺省中位数', '缺省最小值', '缺省最大值']

export function deriveBuoyState(events: ExperimentEvent[], heldOutRows?: HeldOutRow[]): BuoyDomainState {
  const allObs: BuoyObservation[] = []
  const lastIdx = events.length - 1
  events.forEach((ev, idx) => {
    const m = /^通道\s+([A-D])\s*[｜|]\s*(.+)$/.exec(ev.question)
    if (m && ev.observed) {
      const readings = m[2]
        .split(/[、,\s]+/)
        .map((n) => Number(n.trim()))
        .filter((n) => !Number.isNaN(n))
      const obsVal = Number(ev.observed)
      if (readings.length === 5 && !Number.isNaN(obsVal)) {
        allObs.push({
          channel: m[1],
          readings,
          observed: obsVal,
          stepIndex: idx,
          isCurrent: idx === lastIdx,
        })
      }
    }
  })

  const snap = extractLatestSnapshot(events)
  const parsed = parseRulesJson(snap)
  const rules = (parsed.rules || {}) as { 通道?: Record<string, BuoyOp> }
  const channelRules = rules['通道'] || {}
  const defaultOp = parseDefaultFromSkillMd(snap, 'buoy') || '中位数'

  const channels: BuoyChannelState[] = BUOY_CHANNELS.map((ch) => {
    const obs = allObs.filter((o) => o.channel === ch)
    const consistentOps = BUOY_OPS.filter((op) => obs.every((o) => evalBuoyOp(op, o.readings) === o.observed))
    let heldOutHits = 0
    let heldOutTotal = 0
    if (heldOutRows && events[lastIdx]?.stage === 5) {
      const matched = heldOutRows.filter((r) => r.question.startsWith(`通道 ${ch}`))
      heldOutTotal = matched.length
      heldOutHits = matched.filter((r) => r.correct).length
    }
    return {
      channel: ch,
      observations: obs,
      consistentOps,
      selectedOp: channelRules[ch] ?? null,
      heldOutHits,
      heldOutTotal,
    }
  })

  return {
    channels,
    currentObs: allObs.find((o) => o.isCurrent) ?? null,
    defaultOp,
    planName: typeof parsed.plan === 'number' ? BUOY_PLANS[parsed.plan] ?? '' : '',
  }
}
