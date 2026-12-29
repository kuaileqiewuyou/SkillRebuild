import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Archive,
  BarChart3,
  BookOpen,
  Compass,
  FolderOpen,
  PanelLeftClose,
  PanelLeftOpen,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { api } from './api'
import type {
  AssistantAction,
  BatchRecord,
  BatchSummary,
  BootstrapData,
  RunParams,
  SkillKey,
  ViewId,
} from './types'
import { OverviewView } from './views/OverviewView'
import { WorkbenchView, type LiveSessionState } from './views/WorkbenchView'
import { AnalysisView } from './views/AnalysisView'
import { ResearchView } from './views/ResearchView'
import { ArchiveView } from './views/ArchiveView'
import { CommandAssistant } from './components/CommandAssistant'

const NAV_ITEMS: { id: ViewId; label: string; section: '研究' | '实验'; icon: typeof Compass }[] = [
  { id: 'overview', label: '实验室总览', section: '研究', icon: Compass },
  { id: 'research', label: '论文与题库', section: '研究', icon: BookOpen },
  { id: 'workbench', label: '演算工坊', section: '实验', icon: Play },
  { id: 'analysis', label: '留出分析', section: '实验', icon: BarChart3 },
  { id: 'archive', label: '批次归档', section: '实验', icon: Archive },
]

const VIEW_TITLES: Record<ViewId, { title: string; subtitle: string }> = {
  overview: { title: '实验室总览', subtitle: 'Daydreaming §5 黑盒技能重建本地复现环境' },
  research: { title: '论文方法与内置题库', subtitle: '原论文对照 · 12 道开发题分布 · 表 4 独立指标核算' },
  workbench: { title: '演算与回放工坊', subtitle: '实时观察假设空间收敛、方案对决与逐文件验证' },
  analysis: { title: '留出评测与诊断', subtitle: '24 道独立留出题成绩 · 相对恢复率曲线 · 错题归因' },
  archive: { title: '批次归档与独立复核', subtitle: '本地归档账本 · 字节级一致性验证 (--verify)' },
}

function BrandMark() {
  return (
    <svg viewBox="0 0 64 64" className="h-8 w-8 shrink-0" aria-hidden="true">
      <defs>
        <linearGradient id="srBrandGrad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1B56D8" />
          <stop offset="100%" stopColor="#0D7C66" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill="url(#srBrandGrad)" />
      <path d="M12 40 36 12 30 34Q22 32 12 40Z" fill="#FFFFFF" />
      <path d="M40 17 52 40Q42 38 35 35Z" fill="#A7F3D0" />
      <path d="M10 46Q24 39 36 44T55 45Q46 54 31 50T10 49Z" fill="#FFFFFF" opacity="0.92" />
    </svg>
  )
}

export default function App() {
  const [bootstrap, setBootstrap] = useState<BootstrapData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [view, setView] = useState<ViewId>('overview')
  const [railCollapsed, setRailCollapsed] = useState(false)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const [researchTab, setResearchTab] = useState<'method' | 'bank' | 'table4'>('method')

  const [batches, setBatches] = useState<BatchSummary[]>([])
  const [latestBatch, setLatestBatch] = useState<BatchRecord | null>(null)
  const [activeBatch, setActiveBatch] = useState<BatchRecord | null>(null)
  const [analysisRunIndex, setAnalysisRunIndex] = useState(0)

  const [configOpen, setConfigOpen] = useState(false)
  const [configDraft, setConfigDraft] = useState<RunParams>({
    skills: ['tide'],
    budget: 12,
    seed: 42,
    trials: 1,
    paceMs: 550,
  })
  const [replayRunIndex, setReplayRunIndex] = useState(0)
  const [replayCursor, setReplayCursor] = useState(0)
  const [replayPlaying, setReplayPlaying] = useState(false)
  const [workbenchArtifactTab, setWorkbenchArtifactTab] = useState<'log' | 'rules' | 'skill'>('log')

  const [live, setLive] = useState<LiveSessionState | null>(null)
  const stepInFlight = useRef(false)
  const mainRef = useRef<HTMLElement>(null)
  const [toast, setToast] = useState<{ kind: 'info' | 'error'; text: string } | null>(null)

  useEffect(() => {
    mainRef.current?.scrollTo({ top: 0 })
  }, [view])

  const showToast = useCallback((text: string, kind: 'info' | 'error' = 'info') => {
    setToast({ text, kind })
  }, [])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(null), 4200)
    return () => window.clearTimeout(timer)
  }, [toast])

  const loadInitial = useCallback(async () => {
    try {
      const data = await api.bootstrap()
      setBootstrap(data)
      setBatches(data.batches)
      if (data.latest_batch) {
        setLatestBatch(data.latest_batch)
        setActiveBatch(data.latest_batch)
        const firstRun = data.latest_batch.runs[0]
        setReplayRunIndex(0)
        setReplayCursor(firstRun ? firstRun.events.length - 1 : 0)
      }
      setLoadError(null)
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : '无法连接本地实验后端。')
    }
  }, [])

  useEffect(() => {
    void loadInitial()
  }, [loadInitial])

  const refreshBatches = useCallback(async () => {
    const res = await api.listBatches()
    setBatches(res.batches)
  }, [])

  const loadBatchById = useCallback(
    async (batchId: string): Promise<BatchRecord | null> => {
      try {
        const res = await api.getBatch(batchId)
        setActiveBatch(res.batch)
        return res.batch
      } catch (err) {
        showToast(err instanceof Error ? err.message : '读取批次失败。', 'error')
        return null
      }
    },
    [showToast]
  )

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setAssistantOpen((o) => !o)
      } else if (e.key === 'Escape' && assistantOpen) {
        setAssistantOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [assistantOpen])

  const completeLiveRun = useCallback(
    async (batch: BatchRecord, saved: boolean, saveError: string) => {
      setLive(null)
      setLatestBatch(batch)
      setActiveBatch(batch)
      setReplayRunIndex(0)
      const firstRun = batch.runs[0]
      setReplayCursor(firstRun ? firstRun.events.length - 1 : 0)
      setAnalysisRunIndex(0)
      setReplayPlaying(false)
      if (saved) {
        await refreshBatches()
        showToast(`演算完成并归档：批次 ${batch.id}`)
      } else {
        showToast(`演算完成，但写入归档失败：${saveError}`, 'error')
      }
    },
    [refreshBatches, showToast]
  )

  const performLiveStep = useCallback(
    async (runId: string, fastForward = false) => {
      if (stepInFlight.current) return
      stepInFlight.current = true
      try {
        const res = await api.stepRun(runId, fastForward ? { fast_forward: true } : { count: 1 })
        if (res.done && res.batch) {
          await completeLiveRun(res.batch, res.saved, res.save_error)
          return
        }
        if (res.events.length > 0) {
          setLive((prev) => {
            if (!prev || prev.runId !== runId) return prev
            const appended = res.events.map((item) => ({ runIndex: item.run_index, event: item.event }))
            return { ...prev, frames: [...prev.frames, ...appended] }
          })
        }
      } catch (err) {
        setLive(null)
        showToast(err instanceof Error ? err.message : '演算中断。', 'error')
      } finally {
        stepInFlight.current = false
      }
    },
    [completeLiveRun, showToast]
  )

  useEffect(() => {
    if (!live || !live.playing) return
    const timer = window.setInterval(() => {
      void performLiveStep(live.runId, false)
    }, Math.max(80, live.paceMs))
    return () => window.clearInterval(timer)
  }, [live, performLiveStep])

  useEffect(() => {
    if (!replayPlaying || live || !activeBatch || view !== 'workbench') return
    const run = activeBatch.runs[replayRunIndex]
    if (!run) {
      setReplayPlaying(false)
      return
    }
    const timer = window.setInterval(() => {
      setReplayCursor((c) => {
        if (c >= run.events.length - 1) {
          setReplayPlaying(false)
          return c
        }
        return c + 1
      })
    }, 950)
    return () => window.clearInterval(timer)
  }, [replayPlaying, live, activeBatch, replayRunIndex, view])

  const startExperiment = useCallback(
    async (params: RunParams) => {
      if (live) {
        setView('workbench')
        showToast('已有实验正在运行，请先完成或停止当前演算。', 'error')
        return
      }
      setConfigDraft(params)
      setConfigOpen(false)
      setReplayPlaying(false)
      setWorkbenchArtifactTab('log')
      setView('workbench')
      try {
        const started = await api.startRun({
          skills: params.skills,
          budget: params.budget,
          seed: params.seed,
          trials: params.trials,
        })
        const paceMs = params.paceMs ?? 550
        if (paceMs === 0) {
          setLive({
            runId: started.run_id,
            params: started.params,
            meta: started.meta,
            frames: [],
            playing: false,
            paceMs: 0,
          })
          await performLiveStep(started.run_id, true)
        } else {
          setLive({
            runId: started.run_id,
            params: started.params,
            meta: started.meta,
            frames: [],
            playing: true,
            paceMs,
          })
          await performLiveStep(started.run_id, false)
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : '启动实验失败。', 'error')
      }
    },
    [live, performLiveStep, showToast]
  )

  const handleCancelLive = useCallback(async () => {
    if (!live) return
    const id = live.runId
    setLive(null)
    try {
      await api.cancelRun(id)
    } catch {
      // ignore if already ended
    }
    showToast('已停止演算。未完成的批次不会写入本地归档。')
  }, [live, showToast])

  const openReplay = useCallback(
    async (batchId: string, runIndex = 0, jumpStage?: number) => {
      if (live) {
        setView('workbench')
        showToast('实验正在运行，请完成或停止后再打开历史回放。', 'error')
        return
      }
      const batch = activeBatch?.id === batchId ? activeBatch : await loadBatchById(batchId)
      if (!batch) return
      const idx = Math.max(0, Math.min(batch.runs.length - 1, runIndex))
      const run = batch.runs[idx]
      let cursor = 0
      if (jumpStage !== undefined) {
        const found = run.events.findIndex((e) => e.stage === jumpStage)
        cursor = found >= 0 ? found : run.events.length - 1
      }
      setReplayRunIndex(idx)
      setReplayCursor(cursor)
      setReplayPlaying(false)
      setConfigOpen(false)
      setWorkbenchArtifactTab(jumpStage === 4 ? 'skill' : 'log')
      setView('workbench')
    },
    [live, activeBatch, loadBatchById, showToast]
  )

  const openAnalysis = useCallback(
    async (batchId: string, runIndex = 0) => {
      const batch = activeBatch?.id === batchId ? activeBatch : await loadBatchById(batchId)
      if (!batch) return
      setAnalysisRunIndex(Math.max(0, Math.min(batch.runs.length - 1, runIndex)))
      setView('analysis')
    },
    [activeBatch, loadBatchById]
  )

  const openFolder = useCallback(
    async (target: 'root' | 'legacy' | 'batch', batchId?: string) => {
      try {
        const res = await api.openFolder(target, batchId)
        if (!res.ok) {
          showToast(`目录不可访问：${res.path}`, 'error')
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : '打开本地目录失败。', 'error')
      }
    },
    [showToast]
  )

  const openConfigForSkill = useCallback((skill?: SkillKey | 'all') => {
    setConfigDraft((prev) => ({
      ...prev,
      skills: !skill || skill === 'all' ? ['tide', 'flag', 'buoy'] : [skill],
    }))
    setConfigOpen(true)
    setView('workbench')
  }, [])

  const handleAssistantNavigate = useCallback(
    (act: AssistantAction) => {
      if (act.type === 'open_folder' && act.batch_id) {
        void openFolder('batch', act.batch_id)
        return
      }
      if (act.view === 'research') {
        if (act.tab === 'table4' || act.tab === 'bank' || act.tab === 'method') {
          setResearchTab(act.tab)
        }
        setView('research')
      } else if (act.view === 'archive') {
        setView('archive')
      } else if (act.view === 'analysis' && act.batch_id) {
        void openAnalysis(act.batch_id, act.run_index ?? 0)
      } else if (act.view === 'workbench' && act.batch_id) {
        void openReplay(act.batch_id, act.run_index ?? 0, act.stage)
      }
    },
    [openAnalysis, openFolder, openReplay]
  )

  if (loadError) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        <div className="card-surface max-w-md p-6 text-center space-y-3">
          <h1 className="text-base font-bold text-[#141A24]">无法连接 SkillRebuild 本地服务</h1>
          <p className="text-xs text-[#768091]">{loadError}</p>
          <button
            type="button"
            onClick={() => void loadInitial()}
            className="rounded-xl bg-[#1B56D8] px-4 py-2 text-xs font-semibold text-white cursor-pointer"
          >
            重试连接
          </button>
        </div>
      </div>
    )
  }

  if (!bootstrap) {
    return (
      <div className="flex h-full items-center justify-center text-xs text-[#768091]">
        正在加载 SkillRebuild Studio…
      </div>
    )
  }

  const pageMeta = VIEW_TITLES[view]

  return (
    <div className="flex h-full overflow-hidden bg-[#F7F6F2] text-[#141A24]">
      <aside
        className={`flex shrink-0 flex-col border-r border-[#E4E0D6] bg-[#F1EFE9] transition-all duration-200 ${
          railCollapsed ? 'w-[68px]' : 'w-[228px]'
        }`}
      >
        <div className="flex items-center justify-between px-3.5 pt-4 pb-3">
          <button
            type="button"
            onClick={() => setView('overview')}
            className="flex items-center gap-2.5 min-w-0 cursor-pointer text-left"
          >
            <BrandMark />
            {!railCollapsed && (
              <div className="min-w-0">
                <div className="text-[15px] font-bold tracking-tight text-[#141A24] leading-tight">
                  SkillRebuild
                </div>
                <div className="font-mono text-[10px] text-[#768091]">Daydreaming Studio</div>
              </div>
            )}
          </button>
          {!railCollapsed && (
            <button
              type="button"
              onClick={() => setRailCollapsed(true)}
              className="rounded-lg p-1.5 text-[#768091] hover:bg-[#E6E3DA] hover:text-[#141A24] cursor-pointer"
              title="收起侧栏"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {railCollapsed && (
          <div className="px-3 pb-2 flex justify-center">
            <button
              type="button"
              onClick={() => setRailCollapsed(false)}
              className="rounded-lg p-1.5 text-[#768091] hover:bg-[#E6E3DA] hover:text-[#141A24] cursor-pointer"
              title="展开侧栏"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          </div>
        )}

        <nav className="flex-1 overflow-y-auto px-2.5 py-2 space-y-4">
          {(['研究', '实验'] as const).map((sec) => (
            <div key={sec} className="space-y-1">
              {!railCollapsed && (
                <div className="px-2.5 pb-1 text-[10.5px] font-semibold tracking-wider text-[#768091] uppercase">
                  {sec}
                </div>
              )}
              {NAV_ITEMS.filter((item) => item.section === sec).map((item) => {
                const Icon = item.icon
                const active = view === item.id
                const showLiveDot = item.id === 'workbench' && live !== null
                return (
                  <button
                    type="button"
                    key={item.id}
                    onClick={() => {
                      if (item.id !== 'workbench') setReplayPlaying(false)
                      setView(item.id)
                    }}
                    title={railCollapsed ? item.label : undefined}
                    className={`w-full flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium transition-all cursor-pointer ${
                      active
                        ? 'bg-white text-[#141A24] shadow-xs border border-[#E4E0D6] font-semibold'
                        : 'text-[#485366] hover:bg-[#E8E5DD]/70 hover:text-[#141A24] border border-transparent'
                    } ${railCollapsed ? 'justify-center' : ''}`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${active ? 'text-[#1B56D8]' : 'text-[#64748B]'}`}
                    />
                    {!railCollapsed && <span className="truncate flex-1 text-left">{item.label}</span>}
                    {showLiveDot && (
                      <span className="h-2 w-2 rounded-full bg-[#1B56D8] animate-pulse shrink-0" />
                    )}
                  </button>
                )
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-[#E4E0D6] p-2.5 space-y-2">
          <button
            type="button"
            onClick={() => void openFolder('root')}
            title="打开项目根目录"
            className={`w-full flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs text-[#485366] hover:bg-[#E8E5DD]/70 hover:text-[#141A24] cursor-pointer ${
              railCollapsed ? 'justify-center' : ''
            }`}
          >
            <FolderOpen className="h-4 w-4 shrink-0 text-[#64748B]" />
            {!railCollapsed && <span>项目目录</span>}
          </button>

          {!railCollapsed && (
            <div className="rounded-xl bg-[#EAE7DF]/75 px-3 py-2.5 space-y-0.5">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[#0D7C66]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#0D7C66]" />
                离线确定性环境
              </div>
              <div className="font-mono text-[10.5px] text-[#768091]">{bootstrap.protocol}</div>
            </div>
          )}
        </div>
      </aside>

      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        <header className="flex shrink-0 items-center justify-between gap-4 border-b border-[#E4E0D6] bg-white/85 backdrop-blur-sm px-6 py-3">
          <div className="min-w-0">
            <h1 className="text-base font-bold tracking-tight text-[#141A24] truncate">{pageMeta.title}</h1>
            <p className="text-[11.5px] text-[#768091] truncate">{pageMeta.subtitle}</p>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => setAssistantOpen(true)}
              className="hidden md:flex items-center gap-2 rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] px-3 py-1.5 text-xs text-[#768091] hover:border-[#1B56D8]/40 hover:bg-white hover:text-[#141A24] transition-colors cursor-pointer"
            >
              <Search className="h-3.5 w-3.5 text-[#1B56D8]" />
              <span>输入实验口令或追问错题…</span>
              <kbd className="ml-2 rounded border border-[#D3CEC2] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#768091]">
                Ctrl K
              </kbd>
            </button>

            <button
              type="button"
              onClick={() => setAssistantOpen(true)}
              className="md:hidden inline-flex items-center gap-1 rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] px-2.5 py-1.5 text-xs text-[#485366] cursor-pointer"
              aria-label="打开指令助手"
            >
              <Sparkles className="h-3.5 w-3.5 text-[#1B56D8]" />
              口令
            </button>

            {live && view !== 'workbench' && (
              <button
                type="button"
                onClick={() => setView('workbench')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#EBF1FE] px-3 py-1.5 text-xs font-semibold text-[#1B56D8] hover:bg-[#DBEAFE] cursor-pointer"
              >
                <span className="h-2 w-2 rounded-full bg-[#1B56D8] animate-pulse" />
                查看运行进度
              </button>
            )}

            {!live && (
              <button
                type="button"
                onClick={() => openConfigForSkill()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#1B56D8] px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs hover:bg-[#1442AE] transition-colors cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" />
                新建实验
              </button>
            )}
          </div>
        </header>

        <main ref={mainRef} className="flex-1 overflow-y-auto px-6 py-5">
          <div className="mx-auto max-w-[1260px]">
            {view === 'overview' && (
              <OverviewView
                data={bootstrap}
                latestBatch={latestBatch}
                batches={batches}
                onQuickLaunch={(p) => void startExperiment(p)}
                onOpenConfig={(s) => openConfigForSkill(s)}
                onOpenReplay={(id, idx) => void openReplay(id, idx)}
                onOpenAnalysis={(id, idx) => void openAnalysis(id, idx)}
                onOpenResearch={(t) => {
                  if (t) setResearchTab(t)
                  setView('research')
                }}
                onOpenArchive={() => setView('archive')}
              />
            )}

            {view === 'workbench' && (
              <WorkbenchView
                skills={bootstrap.skills}
                stages={bootstrap.stages}
                configOpen={configOpen}
                onToggleConfig={setConfigOpen}
                configDraft={configDraft}
                onUpdateDraft={setConfigDraft}
                onStartRun={(p) => void startExperiment(p)}
                live={live}
                onToggleLivePlay={() =>
                  setLive((prev) => (prev ? { ...prev, playing: !prev.playing } : null))
                }
                onLiveStepOnce={() => {
                  if (!live) return
                  setLive((prev) => (prev ? { ...prev, playing: false } : null))
                  void performLiveStep(live.runId, false)
                }}
                onLiveFastForward={() => {
                  if (!live) return
                  setLive((prev) => (prev ? { ...prev, playing: false } : null))
                  void performLiveStep(live.runId, true)
                }}
                onLiveCancel={() => void handleCancelLive()}
                onChangeLivePace={(ms) =>
                  setLive((prev) => (prev ? { ...prev, paceMs: ms } : null))
                }
                replayBatch={activeBatch}
                replayRunIndex={replayRunIndex}
                replayCursor={replayCursor}
                replayPlaying={replayPlaying}
                initialArtifactTab={workbenchArtifactTab}
                onSelectReplayRun={(idx) => {
                  setReplayPlaying(false)
                  setReplayRunIndex(idx)
                  setReplayCursor(0)
                }}
                onSeekReplay={(c) => {
                  setReplayPlaying(false)
                  setReplayCursor(c)
                }}
                onStepReplay={(delta) => {
                  setReplayPlaying(false)
                  const maxIdx = Math.max(0, (activeBatch?.runs[replayRunIndex]?.events.length ?? 1) - 1)
                  setReplayCursor((prev) => Math.max(0, Math.min(maxIdx, prev + delta)))
                }}
                onToggleReplayPlay={() => {
                  if (!activeBatch) return
                  const run = activeBatch.runs[replayRunIndex]
                  if (run && replayCursor >= run.events.length - 1) {
                    setReplayCursor(0)
                  }
                  setReplayPlaying((p) => !p)
                }}
                onOpenAnalysis={(id, idx) => void openAnalysis(id, idx)}
              />
            )}

            {view === 'analysis' && (
              <AnalysisView
                batches={batches}
                batch={activeBatch}
                runIndex={analysisRunIndex}
                onSelectBatch={(id) => void openAnalysis(id, 0)}
                onSelectRunIndex={setAnalysisRunIndex}
                onReplay={(id, idx) => void openReplay(id, idx)}
                onOpenFolder={(id) => void openFolder('batch', id)}
                onOpenNewConfig={() => openConfigForSkill()}
              />
            )}

            {view === 'research' && (
              <ResearchView
                data={bootstrap}
                initialTab={researchTab}
                onConfigureSkill={(s) => openConfigForSkill(s)}
              />
            )}

            {view === 'archive' && (
              <ArchiveView
                batches={batches}
                legacyBatches={bootstrap.legacy_batches}
                onRefresh={refreshBatches}
                onOpenAnalysis={(id) => void openAnalysis(id, 0)}
                onOpenReplay={(id) => void openReplay(id, 0)}
                onReuseParams={(p) => {
                  setConfigDraft(p)
                  setConfigOpen(true)
                  setView('workbench')
                }}
                onOpenFolder={(target, id) => void openFolder(target, id)}
              />
            )}
          </div>
        </main>
      </div>

      <CommandAssistant
        open={assistantOpen}
        onClose={() => setAssistantOpen(false)}
        currentBatchId={activeBatch?.id ?? null}
        defaults={{ budget: configDraft.budget, trials: configDraft.trials, seed: configDraft.seed }}
        onLaunch={(p) => void startExperiment({ ...p, paceMs: 360 })}
        onNavigate={handleAssistantNavigate}
      />

      {toast && (
        <div className="fixed bottom-5 right-5 z-50 animate-fade-in">
          <div
            className={`flex items-center gap-2.5 rounded-xl border px-4 py-3 text-xs font-medium shadow-lg ${
              toast.kind === 'error'
                ? 'border-[#C2410C]/30 bg-[#FCECE6] text-[#C2410C]'
                : 'border-[#E4E0D6] bg-[#141A24] text-white'
            }`}
          >
            <span>{toast.text}</span>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="opacity-70 hover:opacity-100 cursor-pointer"
              aria-label="关闭提示"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
