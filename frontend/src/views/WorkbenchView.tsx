import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  Check,
  FastForward,
  Pause,
  Play,
  SlidersHorizontal,
  SkipBack,
  SkipForward,
  Square,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-react'
import type {
  BatchRecord,
  ExperimentEvent,
  LiveRunMeta,
  RunParams,
  SkillKey,
  SkillMeta,
  StageMeta,
} from '../types'
import {
  deriveBuoyState,
  deriveFlagState,
  deriveTideState,
  SKILL_THEME,
} from '../lib/domainState'
import { TideSpectrumViz } from '../components/visualizers/TideSpectrumViz'
import { FlagMatrixViz } from '../components/visualizers/FlagMatrixViz'
import { BuoyTelemetryViz } from '../components/visualizers/BuoyTelemetryViz'
import { ArtifactViewer } from '../components/ArtifactViewer'

export interface LiveSessionState {
  runId: string
  params: { skills: SkillKey[]; budget: number; seed: number; trials: number }
  meta: LiveRunMeta[]
  frames: { runIndex: number; event: ExperimentEvent }[]
  playing: boolean
  paceMs: number
}

interface Props {
  skills: SkillMeta[]
  stages: StageMeta[]
  configOpen: boolean
  onToggleConfig: (open: boolean) => void
  configDraft: RunParams
  onUpdateDraft: (next: RunParams) => void
  onStartRun: (params: RunParams) => void
  live: LiveSessionState | null
  onToggleLivePlay: () => void
  onLiveStepOnce: () => void
  onLiveFastForward: () => void
  onLiveCancel: () => void
  onChangeLivePace: (ms: number) => void
  replayBatch: BatchRecord | null
  replayRunIndex: number
  replayCursor: number
  replayPlaying: boolean
  initialArtifactTab?: 'log' | 'rules' | 'skill'
  onSelectReplayRun: (idx: number) => void
  onSeekReplay: (cursor: number) => void
  onStepReplay: (delta: number) => void
  onToggleReplayPlay: () => void
  onOpenAnalysis: (batchId: string, runIndex: number) => void
}

const SKILL_OPTIONS: { key: SkillKey | 'all'; title: string; sub: string }[] = [
  { key: 'tide', title: '潮位分区', sub: '0–99 区间阈值' },
  { key: 'flag', title: '旗语译码', sub: '6×6 地点与作业' },
  { key: 'buoy', title: '浮标统计', sub: '4 通道统计量' },
  { key: 'all', title: '全部三项', sub: '完整对比基准' },
]

export function WorkbenchView({
  stages,
  configOpen,
  onToggleConfig,
  configDraft,
  onUpdateDraft,
  onStartRun,
  live,
  onToggleLivePlay,
  onLiveStepOnce,
  onLiveFastForward,
  onLiveCancel,
  onChangeLivePace,
  replayBatch,
  replayRunIndex,
  replayCursor,
  replayPlaying,
  initialArtifactTab = 'log',
  onSelectReplayRun,
  onSeekReplay,
  onStepReplay,
  onToggleReplayPlay,
  onOpenAnalysis,
}: Props) {
  const [artifactTab, setArtifactTab] = useState<'log' | 'rules' | 'skill'>(initialArtifactTab)

  useEffect(() => {
    setArtifactTab(initialArtifactTab)
  }, [initialArtifactTab])

  const isLive = live !== null
  const activeRun = !isLive && replayBatch ? replayBatch.runs[replayRunIndex] ?? replayBatch.runs[0] : null

  const { currentSkill, currentTitle, currentTrial, currentSeed, currentBudget, currentEvents, currentEvent, totalFrames, cursorPos, totalRuns, runPosition } =
    useMemo(() => {
      if (live && live.frames.length > 0) {
        const last = live.frames[live.frames.length - 1]
        const meta = live.meta[last.runIndex] ?? live.meta[0]
        const sameTrialEvents = live.frames.filter((f) => f.runIndex === last.runIndex).map((f) => f.event)
        return {
          currentSkill: meta.skill,
          currentTitle: meta.title,
          currentTrial: meta.trial,
          currentSeed: meta.seed,
          currentBudget: live.params.budget,
          currentEvents: sameTrialEvents,
          currentEvent: last.event,
          totalFrames: sameTrialEvents.length,
          cursorPos: sameTrialEvents.length - 1,
          totalRuns: live.meta.length,
          runPosition: last.runIndex + 1,
        }
      }
      if (activeRun && replayBatch) {
        const clamped = Math.max(0, Math.min(activeRun.events.length - 1, replayCursor))
        return {
          currentSkill: activeRun.skill,
          currentTitle: activeRun.title,
          currentTrial: activeRun.trial,
          currentSeed: activeRun.seed,
          currentBudget: replayBatch.budget,
          currentEvents: activeRun.events.slice(0, clamped + 1),
          currentEvent: activeRun.events[clamped],
          totalFrames: activeRun.events.length,
          cursorPos: clamped,
          totalRuns: replayBatch.runs.length,
          runPosition: replayRunIndex + 1,
        }
      }
      return {
        currentSkill: null,
        currentTitle: '',
        currentTrial: 1,
        currentSeed: 42,
        currentBudget: 12,
        currentEvents: [] as ExperimentEvent[],
        currentEvent: null as ExperimentEvent | null,
        totalFrames: 0,
        cursorPos: 0,
        totalRuns: 0,
        runPosition: 0,
      }
    }, [live, activeRun, replayBatch, replayCursor, replayRunIndex])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return
      if (e.code === 'Space') {
        if (isLive) {
          e.preventDefault()
          onToggleLivePlay()
        } else if (activeRun) {
          e.preventDefault()
          onToggleReplayPlay()
        }
      } else if (e.key === 'ArrowRight') {
        if (isLive) {
          e.preventDefault()
          onLiveStepOnce()
        } else if (activeRun && cursorPos < totalFrames - 1) {
          e.preventDefault()
          onStepReplay(1)
        }
      } else if (e.key === 'ArrowLeft' && !isLive && activeRun && cursorPos > 0) {
        e.preventDefault()
        onStepReplay(-1)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isLive, activeRun, cursorPos, totalFrames, onToggleLivePlay, onToggleReplayPlay, onLiveStepOnce, onStepReplay])

  const domainViz = useMemo(() => {
    if (!currentSkill || !currentEvent) return null
    if (currentSkill === 'tide') {
      return <TideSpectrumViz state={deriveTideState(currentEvents, activeRun?.rows)} stage={currentEvent.stage} />
    }
    if (currentSkill === 'flag') {
      return <FlagMatrixViz state={deriveFlagState(currentEvents, activeRun?.rows)} stage={currentEvent.stage} />
    }
    return <BuoyTelemetryViz state={deriveBuoyState(currentEvents, activeRun?.rows)} stage={currentEvent.stage} />
  }, [currentSkill, currentEvent, currentEvents, activeRun])

  const selectedSkillChoice: SkillKey | 'all' =
    configDraft.skills.length === 3 ? 'all' : configDraft.skills[0] ?? 'tide'

  const maxTotalCalls = configDraft.skills.length * configDraft.trials * configDraft.budget
  const hasContent = Boolean(currentEvent)
  const isUnresolved = Boolean(
    currentEvent && /未决|不判胜|证据不足/.test(currentEvent.decision)
  )

  const jumpToStage = (stageId: number) => {
    if (isLive || !activeRun) return
    const idx = activeRun.events.findIndex((ev) => ev.stage === stageId)
    if (idx >= 0) onSeekReplay(idx)
  }

  return (
    <div className="space-y-4 animate-fade-in">
      {(configOpen || !hasContent) && (
        <section className="card-surface p-5 border-[#C7D9FD] bg-gradient-to-br from-white to-[#F7F9FE]">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-[#1B56D8]" />
              <h3 className="text-sm font-bold text-[#141A24]">新建本地演算配置</h3>
              <span className="rounded-md bg-[#EBF1FE] px-2 py-0.5 text-[11px] font-medium text-[#1B56D8]">
                Output · 仅最终答复
              </span>
            </div>
            {hasContent && (
              <button
                type="button"
                onClick={() => onToggleConfig(false)}
                className="text-xs text-[#768091] hover:text-[#141A24] cursor-pointer"
              >
                收起配置
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8 space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {SKILL_OPTIONS.map((opt) => {
                  const active = selectedSkillChoice === opt.key
                  return (
                    <button
                      type="button"
                      key={opt.key}
                      disabled={isLive}
                      onClick={() =>
                        onUpdateDraft({
                          ...configDraft,
                          skills: opt.key === 'all' ? ['tide', 'flag', 'buoy'] : [opt.key],
                        })
                      }
                      className={`rounded-xl border p-3 text-left transition-all cursor-pointer disabled:opacity-50 ${
                        active
                          ? 'border-[#1B56D8] bg-[#EBF1FE] ring-1 ring-[#1B56D8]'
                          : 'border-[#E4E0D6] bg-white hover:border-[#B8C4D8]'
                      }`}
                    >
                      <div className={`text-sm font-semibold ${active ? 'text-[#1B56D8]' : 'text-[#141A24]'}`}>
                        {opt.title}
                      </div>
                      <div className="text-[11px] text-[#768091] mt-0.5">{opt.sub}</div>
                    </button>
                  )
                })}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <label className="block">
                  <span className="block text-[11px] font-medium text-[#768091] mb-1">
                    每次开发预算 (1–12)
                  </span>
                  <input
                    type="number"
                    min={1}
                    max={12}
                    disabled={isLive}
                    value={configDraft.budget}
                    onChange={(e) => {
                      const val = Math.max(1, Math.min(12, Number(e.target.value) || 1))
                      onUpdateDraft({ ...configDraft, budget: val })
                    }}
                    className="w-full rounded-lg border border-[#D3CEC2] bg-white px-3 py-1.5 text-sm font-mono tabular-nums focus:border-[#1B56D8] focus:outline-none"
                  />
                </label>

                <label className="block">
                  <span className="block text-[11px] font-medium text-[#768091] mb-1">题序重复次数</span>
                  <select
                    disabled={isLive}
                    value={configDraft.trials}
                    onChange={(e) =>
                      onUpdateDraft({ ...configDraft, trials: Number(e.target.value) === 3 ? 3 : 1 })
                    }
                    className="w-full rounded-lg border border-[#D3CEC2] bg-white px-3 py-1.5 text-sm focus:border-[#1B56D8] focus:outline-none"
                  >
                    <option value={1}>1 次题序</option>
                    <option value={3}>3 次题序（对照）</option>
                  </select>
                </label>

                <label className="block">
                  <span className="block text-[11px] font-medium text-[#768091] mb-1">起始题序种子</span>
                  <input
                    type="number"
                    min={0}
                    max={999999}
                    disabled={isLive}
                    value={configDraft.seed}
                    onChange={(e) => {
                      const val = Math.max(0, Math.min(999999, Number(e.target.value) || 0))
                      onUpdateDraft({ ...configDraft, seed: val })
                    }}
                    className="w-full rounded-lg border border-[#D3CEC2] bg-white px-3 py-1.5 text-sm font-mono tabular-nums focus:border-[#1B56D8] focus:outline-none"
                  />
                </label>

                <label className="block">
                  <span className="block text-[11px] font-medium text-[#768091] mb-1">演算节奏</span>
                  <select
                    disabled={isLive}
                    value={configDraft.paceMs ?? 550}
                    onChange={(e) => onUpdateDraft({ ...configDraft, paceMs: Number(e.target.value) })}
                    className="w-full rounded-lg border border-[#D3CEC2] bg-white px-3 py-1.5 text-sm focus:border-[#1B56D8] focus:outline-none"
                  >
                    <option value={650}>逐步展示 (650ms)</option>
                    <option value={180}>快速展示 (180ms)</option>
                    <option value={0}>直接完成</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="lg:col-span-4 rounded-xl border border-[#E4E0D6] bg-white p-4 flex flex-col justify-between gap-3">
              <div className="space-y-1.5">
                <div className="text-lg font-bold text-[#1B56D8] font-mono tabular-nums">
                  {configDraft.skills.length} 项技能 × {configDraft.trials} 次题序
                </div>
                <div className="flex justify-between text-xs text-[#485366] tabular-nums">
                  <span>开发调用总上限</span>
                  <strong className="font-mono text-[#141A24]">{maxTotalCalls} 次</strong>
                </div>
                <div className="flex justify-between text-xs text-[#485366] tabular-nums">
                  <span>每试次独立留出题</span>
                  <strong className="font-mono text-[#141A24]">24 题</strong>
                </div>
                <div className="flex justify-between text-xs text-[#485366] tabular-nums">
                  <span>外部大模型请求</span>
                  <strong className="font-mono text-[#0D7C66]">0 次</strong>
                </div>
              </div>

              <button
                type="button"
                disabled={isLive}
                onClick={() => onStartRun(configDraft)}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#1B56D8] px-4 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-[#1442AE] disabled:bg-[#94A3B8] transition-colors cursor-pointer"
              >
                <Play className="h-4 w-4 fill-current" />
                {isLive ? '当前已有实验在运行' : '开始本地演算'}
              </button>
            </div>
          </div>
        </section>
      )}

      {hasContent && currentEvent && currentSkill && (
        <>
          <section className="card-surface px-4 py-3 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                {isLive ? (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${
                      live.playing
                        ? 'bg-[#EBF1FE] text-[#1B56D8]'
                        : 'bg-[#FEF4E4] text-[#B45309]'
                    }`}
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${
                        live.playing ? 'bg-[#1B56D8] animate-pulse' : 'bg-[#B45309]'
                      }`}
                    />
                    {live.playing ? '实时演算中' : '已暂停'}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#E6F5F1] px-2.5 py-1 text-xs font-semibold text-[#0D7C66]">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    归档回放
                  </span>
                )}

                {isLive ? (
                  <span className="text-sm font-bold text-[#141A24] tabular-nums">
                    {currentTitle} · 第 {currentTrial} 次{' '}
                    <span className="font-mono text-xs text-[#768091]">
                      ({runPosition}/{totalRuns})
                    </span>
                  </span>
                ) : (
                  replayBatch && (
                    <select
                      aria-label="选择回放技能与试次"
                      value={replayRunIndex}
                      onChange={(e) => onSelectReplayRun(Number(e.target.value))}
                      className="rounded-lg border border-[#D3CEC2] bg-[#FAF9F6] px-2.5 py-1 text-xs font-semibold text-[#141A24] focus:border-[#1B56D8] focus:outline-none"
                    >
                      {replayBatch.runs.map((r, idx) => (
                        <option key={`${r.skill}-${r.trial}`} value={idx}>
                          {r.title} · 第 {r.trial} 次（答对 {r.hits}/{r.rows.length}）
                        </option>
                      ))}
                    </select>
                  )
                )}

                <span className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${SKILL_THEME[currentSkill].badgeClass}`}>
                  {SKILL_THEME[currentSkill].label}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                {!isLive && (
                  <button
                    type="button"
                    disabled={cursorPos <= 0}
                    onClick={() => onStepReplay(-1)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-2.5 py-1.5 text-xs text-[#485366] hover:text-[#141A24] disabled:opacity-40 cursor-pointer"
                    title="上一步 (←)"
                  >
                    <SkipBack className="h-3.5 w-3.5" />
                    上一步
                  </button>
                )}

                <button
                  type="button"
                  onClick={isLive ? onToggleLivePlay : onToggleReplayPlay}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-semibold text-[#141A24] hover:border-[#1B56D8]/50 hover:text-[#1B56D8] cursor-pointer"
                  title="播放/暂停 (Space)"
                >
                  {(isLive ? live.playing : replayPlaying) ? (
                    <>
                      <Pause className="h-3.5 w-3.5" /> 暂停
                    </>
                  ) : (
                    <>
                      <Play className="h-3.5 w-3.5 fill-current" /> {isLive ? '继续' : '播放'}
                    </>
                  )}
                </button>

                <button
                  type="button"
                  disabled={!isLive && cursorPos >= totalFrames - 1}
                  onClick={isLive ? onLiveStepOnce : () => onStepReplay(1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-2.5 py-1.5 text-xs text-[#485366] hover:text-[#141A24] disabled:opacity-40 cursor-pointer"
                  title="下一步 (→)"
                >
                  下一步
                  <SkipForward className="h-3.5 w-3.5" />
                </button>

                {isLive && (
                  <>
                    <select
                      aria-label="切换速度"
                      value={live.paceMs}
                      onChange={(e) => onChangeLivePace(Number(e.target.value))}
                      className="rounded-lg border border-[#E4E0D6] bg-[#FAF9F6] px-2 py-1.5 text-xs text-[#485366]"
                    >
                      <option value={650}>常速</option>
                      <option value={180}>快速</option>
                    </select>
                    <button
                      type="button"
                      onClick={onLiveFastForward}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#141A24] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#273142] cursor-pointer"
                    >
                      <FastForward className="h-3.5 w-3.5" />
                      直接完成
                    </button>
                    <button
                      type="button"
                      onClick={onLiveCancel}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#FDBA74] bg-[#FCECE6] px-2.5 py-1.5 text-xs font-medium text-[#C2410C] hover:bg-[#FBDCD0] cursor-pointer"
                    >
                      <Square className="h-3 w-3 fill-current" />
                      停止
                    </button>
                  </>
                )}

                {!isLive && replayBatch && (
                  <>
                    <button
                      type="button"
                      onClick={() => onToggleConfig(!configOpen)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-2.5 py-1.5 text-xs text-[#485366] hover:text-[#141A24] cursor-pointer"
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      新配置
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenAnalysis(replayBatch.id, replayRunIndex)}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#1B56D8] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1442AE] cursor-pointer"
                    >
                      留出分析 <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </>
                )}
              </div>
            </div>

            {!isLive && activeRun && (
              <div className="flex items-center gap-3 pt-1">
                <input
                  type="range"
                  aria-label="拖动回放步骤"
                  min={0}
                  max={Math.max(0, totalFrames - 1)}
                  value={cursorPos}
                  onChange={(e) => onSeekReplay(Number(e.target.value))}
                  className="flex-1 accent-[#1B56D8] cursor-pointer h-1.5"
                />
                <span className="font-mono text-xs text-[#485366] tabular-nums shrink-0">
                  步骤 {cursorPos + 1} / {totalFrames}
                </span>
              </div>
            )}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
            <aside className="lg:col-span-2 card-surface p-3 space-y-1">
              <div className="px-2 py-1 text-[11px] font-semibold text-[#768091] uppercase tracking-wider">
                实验阶段
              </div>
              {stages.map((st) => {
                const done = st.id < currentEvent.stage
                const active = st.id === currentEvent.stage
                return (
                  <button
                    type="button"
                    key={st.id}
                    disabled={isLive}
                    onClick={() => jumpToStage(st.id)}
                    className={`w-full flex items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                      active
                        ? 'bg-[#EBF1FE] text-[#1B56D8] font-semibold'
                        : done
                          ? 'text-[#141A24] hover:bg-[#FAF9F6]'
                          : 'text-[#768091] hover:bg-[#FAF9F6]'
                    } ${isLive ? 'cursor-default' : 'cursor-pointer'}`}
                  >
                    <span
                      className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-mono font-bold ${
                        active
                          ? 'bg-[#1B56D8] text-white'
                          : done
                            ? 'bg-[#E6F5F1] text-[#0D7C66]'
                            : 'bg-[#EFECE5] text-[#768091]'
                      }`}
                    >
                      {done ? <Check className="h-3 w-3" /> : `0${st.id}`}
                    </span>
                    <span className="truncate">{st.name}</span>
                  </button>
                )
              })}
            </aside>

            <div className="lg:col-span-8 space-y-4">
              {domainViz}

              <div className="card-surface p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold text-[#141A24]">{currentEvent.title}</h3>
                    <p className="text-xs text-[#768091] mt-0.5 leading-relaxed">{currentEvent.detail}</p>
                  </div>
                  {currentEvent.question && (
                    <span className="rounded-lg border border-[#D3CEC2] bg-[#FAF9F6] px-3 py-1 font-mono text-xs font-semibold text-[#141A24]">
                      {currentEvent.question}
                    </span>
                  )}
                </div>

                {currentEvent.observed && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="rounded-xl border border-[#C7D9FD] bg-[#EBF1FE]/60 px-4 py-3">
                      <div className="text-[11px] font-medium text-[#485366]">原始规则输出（仅见最终答案）</div>
                      <div className="mt-1 text-base font-bold text-[#1B56D8] font-mono">
                        {currentEvent.observed}
                      </div>
                    </div>
                    <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] px-4 py-3">
                      <div className="text-[11px] font-medium text-[#768091]">无技能参照输出</div>
                      <div className="mt-1 text-base font-bold text-[#334155] font-mono">
                        {currentEvent.plain}
                      </div>
                    </div>
                  </div>
                )}

                {currentEvent.choices.length > 0 && (
                  <div className="pt-1 border-t border-[#F1EFE9]">
                    {currentEvent.stage === 2 ? (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                        {currentEvent.choices.map((alt, idx) => {
                          const hit = Boolean(currentEvent.observed && currentEvent.observed === alt.response)
                          return (
                            <div
                              key={idx}
                              className={`rounded-xl border px-4 py-3 transition-colors ${
                                hit
                                  ? 'border-[#0D7C66] bg-[#E6F5F1]/80'
                                  : 'border-[#E4E0D6] bg-[#FAF9F6]'
                              }`}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className={`text-xs font-semibold ${hit ? 'text-[#0D7C66]' : 'text-[#485366]'}`}>
                                  {alt.name}
                                </span>
                                {hit && (
                                  <span className="rounded-full bg-[#0D7C66] px-2 py-0.5 text-[10px] font-semibold text-white">
                                    与目标一致
                                  </span>
                                )}
                              </div>
                              <div className="mt-1 text-sm font-bold text-[#141A24]">{alt.response}</div>
                            </div>
                          )
                        })}
                      </div>
                    ) : (
                      <div className="divide-y divide-[#F1EFE9] pt-1">
                        {currentEvent.choices.map((alt, idx) => (
                          <div key={idx} className="flex flex-wrap items-baseline justify-between gap-2 py-2 text-xs">
                            <span className="font-medium text-[#768091]">{alt.name}</span>
                            <span className="font-semibold text-[#141A24] text-right">{alt.response}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div
                  className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs font-medium leading-relaxed ${
                    isUnresolved
                      ? 'border-[#F59E0B]/40 bg-[#FEF4E4] text-[#92400E]'
                      : 'border-[#0D7C66]/25 bg-[#E6F5F1] text-[#0D7C66]'
                  }`}
                >
                  {isUnresolved ? (
                    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                  )}
                  <span>{currentEvent.decision}</span>
                </div>
              </div>
            </div>

            <aside className="lg:col-span-2 card-surface p-4 space-y-4">
              <div>
                <div className="text-[11px] font-medium text-[#768091]">本次开发调用</div>
                <div className="mt-1 flex items-baseline gap-1 font-mono tabular-nums">
                  <span className="text-2xl font-bold text-[#141A24]">{currentEvent.calls}</span>
                  <span className="text-sm text-[#768091]">/ {currentBudget}</span>
                </div>
                <div className="mt-2 h-2 w-full rounded-full bg-[#EFECE5] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#1B56D8] transition-all duration-300"
                    style={{ width: `${Math.min(100, (currentEvent.calls / Math.max(1, currentBudget)) * 100)}%` }}
                  />
                </div>
                <div className="mt-1 text-[11px] text-[#768091]">仅统计本地开发答卷</div>
              </div>

              <div className="border-t border-[#EFECE5] pt-3 space-y-3 text-xs">
                <div>
                  <div className="text-[11px] text-[#768091]">当前题序种子</div>
                  <div className="font-mono font-bold text-[#141A24] mt-0.5 tabular-nums">{currentSeed}</div>
                </div>
                <div>
                  <div className="text-[11px] text-[#768091]">外部模型请求</div>
                  <div className="font-mono font-bold text-[#0D7C66] mt-0.5">0 次</div>
                </div>
                <div>
                  <div className="text-[11px] text-[#768091]">留出集隔离状态</div>
                  <div
                    className={`mt-1 inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                      currentEvent.stage === 5
                        ? 'bg-[#E6F5F1] text-[#0D7C66]'
                        : 'bg-[#EFECE5] text-[#485366]'
                    }`}
                  >
                    {currentEvent.stage === 5 ? '已封存并评分' : '封存前严格锁定'}
                  </div>
                </div>
              </div>
            </aside>
          </div>

          <ArtifactViewer
            eventsUpToCursor={currentEvents}
            activeTab={artifactTab}
            onTabChange={setArtifactTab}
          />
        </>
      )}
    </div>
  )
}
