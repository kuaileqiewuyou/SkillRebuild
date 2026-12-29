import { useState } from 'react'
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Compass,
  ExternalLink,
  Flag,
  FolderArchive,
  Layers,
  Play,
  RotateCcw,
  Waves,
} from 'lucide-react'
import type { BatchRecord, BatchSummary, BootstrapData, RunParams, SkillKey } from '../types'
import { formatPct, SKILL_THEME } from '../lib/domainState'
import { api } from '../api'

interface Props {
  data: BootstrapData
  latestBatch: BatchRecord | null
  batches: BatchSummary[]
  onQuickLaunch: (params: RunParams) => void
  onOpenConfig: (skill?: SkillKey | 'all') => void
  onOpenReplay: (batchId: string, runIndex: number) => void
  onOpenAnalysis: (batchId: string, runIndex: number) => void
  onOpenResearch: (tab?: 'method' | 'bank' | 'table4') => void
  onOpenArchive: () => void
}

const SKILL_ICONS = {
  tide: Waves,
  flag: Flag,
  buoy: Activity,
} as const

export function OverviewView({
  data,
  latestBatch,
  batches,
  onQuickLaunch,
  onOpenConfig,
  onOpenReplay,
  onOpenAnalysis,
  onOpenResearch,
  onOpenArchive,
}: Props) {
  const [selectedStage, setSelectedStage] = useState(1)
  const latestSummary = batches[0] ?? null
  const activeStageMeta = data.stages.find((s) => s.id === selectedStage) ?? data.stages[0]

  return (
    <div className="space-y-6 animate-fade-in">
      <section className="card-surface overflow-hidden">
        <div className="border-b border-[#E4E0D6] bg-gradient-to-br from-white via-[#FAF9F6] to-[#F1EFE9]/60 px-6 py-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5 max-w-2xl">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#0D7C66]/25 bg-[#E6F5F1] px-2.5 py-0.5 text-[11px] font-semibold text-[#0D7C66]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#0D7C66]" />
                  本地确定性演算 · {data.protocol}
                </span>
                <span className="text-xs text-[#768091]">Output 条件 · 仅观察最终答复</span>
              </div>
              <h2 className="text-xl font-bold tracking-tight text-[#141A24]">
                Daydreaming 黑盒技能重建方法复现
              </h2>
              <p className="text-sm text-[#485366] leading-relaxed">
                在无法查看目标技能源码的前提下，仅通过有限预算的最终输出查询，依次完成属性推断、方案裁决、逐文件验证与离线组装，最后在独立留出题上量化功能恢复率。
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onOpenResearch('method')}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E4E0D6] bg-white px-3.5 py-2 text-xs font-medium text-[#485366] hover:border-[#1B56D8]/40 hover:text-[#1B56D8] transition-colors cursor-pointer"
              >
                <BookOpen className="h-3.5 w-3.5" />
                论文与实现对照
              </button>
              <button
                type="button"
                onClick={() => onOpenConfig('all')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#1B56D8] px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-[#1442AE] transition-colors cursor-pointer"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                配置新实验
              </button>
            </div>
          </div>
        </div>

        <div className="p-5">
          <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
            {data.stages.map((st) => {
              const active = st.id === selectedStage
              const scope = data.paper_scope.find((p) => p.stage === st.id)
              return (
                <button
                  type="button"
                  key={st.id}
                  onClick={() => setSelectedStage(st.id)}
                  className={`group relative rounded-xl border p-3.5 text-left transition-all cursor-pointer ${
                    active
                      ? 'border-[#1B56D8] bg-[#EBF1FE]/60 shadow-xs'
                      : 'border-[#E4E0D6] bg-[#FAF9F6] hover:border-[#C8C2B4] hover:bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span
                      className={`font-mono text-[11px] font-bold ${
                        active ? 'text-[#1B56D8]' : 'text-[#768091]'
                      }`}
                    >
                      0{st.id}
                    </span>
                    {scope && (
                      <span className="font-mono text-[10.5px] text-[#768091]">{scope.section}</span>
                    )}
                  </div>
                  <div
                    className={`text-sm font-semibold ${
                      active ? 'text-[#141A24]' : 'text-[#334155]'
                    }`}
                  >
                    {st.name}
                  </div>
                </button>
              )
            })}
          </div>

          {activeStageMeta && (
            <div className="mt-3.5 flex items-start gap-2.5 rounded-xl bg-[#FAF9F6] border border-[#E4E0D6] px-4 py-3 text-xs text-[#485366]">
              <Compass className="h-4 w-4 text-[#1B56D8] shrink-0 mt-0.5" />
              <div className="leading-relaxed">
                <strong className="text-[#141A24] mr-1.5">
                  阶段 0{activeStageMeta.id} · {activeStageMeta.name}：
                </strong>
                {activeStageMeta.blurb}
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        {[
          {
            label: '内置海洋技能',
            value: String(data.skills.length),
            sub: '每项 12 开发题 / 24 留出题',
            icon: Layers,
            accent: '#1B56D8',
          },
          {
            label: '已归档实验批次',
            value: String(batches.length),
            sub: batches.length ? `最新 ${batches[0].started.slice(5, 16)}` : '尚未运行归档',
            icon: FolderArchive,
            accent: '#6D28D9',
          },
          {
            label: '最近批次开发调用',
            value: latestSummary ? String(latestSummary.total_calls) : '—',
            sub: latestSummary ? `${latestSummary.run_count} 次独立重建 · 外部模型 0 次` : '等待首次演算',
            icon: Activity,
            accent: '#0F766E',
          },
          {
            label: '最近批次留出命中',
            value: latestSummary ? `${latestSummary.total_hits} / ${latestSummary.total_questions}` : '—',
            sub: latestSummary ? `平均恢复率 ${formatPct(latestSummary.avg_rate, 2)}` : '封存后统一评分',
            icon: CheckCircle2,
            accent: '#0D7C66',
          },
        ].map((kpi) => {
          const Icon = kpi.icon
          return (
            <div key={kpi.label} className="card-surface p-4 flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#768091]">{kpi.label}</span>
                <Icon className="h-4 w-4" style={{ color: kpi.accent }} />
              </div>
              <div className="text-2xl font-bold tracking-tight text-[#141A24] tabular-nums font-mono">
                {kpi.value}
              </div>
              <div className="text-[11.5px] text-[#768091] truncate">{kpi.sub}</div>
            </div>
          )
        })}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <section className="lg:col-span-7 card-surface p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-base font-bold text-[#141A24]">最近归档批次</h3>
                {latestSummary && (
                  <p className="text-xs text-[#768091] mt-0.5 tabular-nums">
                    {latestSummary.started} · 批次 <span className="font-mono">{latestSummary.id}</span> · 种子{' '}
                    {latestSummary.seed} · {latestSummary.trials} 次题序
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={onOpenArchive}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#1B56D8] hover:underline cursor-pointer"
              >
                全部归档 <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {!latestSummary || !latestBatch ? (
              <div className="rounded-xl border border-dashed border-[#D3CEC2] bg-[#FAF9F6] p-8 text-center space-y-3">
                <p className="text-sm font-semibold text-[#141A24]">还没有已完成的复现批次</p>
                <p className="text-xs text-[#768091] max-w-sm mx-auto leading-relaxed">
                  从右侧任选一项海洋练习启动逐步演算，或运行全部三项观察完整三阶段推演、封存与留出评分。
                </p>
                <button
                  type="button"
                  onClick={() => onQuickLaunch({ skills: ['tide'], budget: 12, seed: 42, trials: 1, paceMs: 550 })}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#1B56D8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1442AE] cursor-pointer"
                >
                  <Play className="h-3.5 w-3.5 fill-current" />
                  立即运行潮位分区
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                {latestSummary.by_skill.map((row) => {
                  const theme = SKILL_THEME[row.skill]
                  const pct = row.total > 0 ? (row.hits / row.total) * 100 : 0
                  const runIdx = Math.max(
                    0,
                    latestBatch.runs.findIndex((r) => r.skill === row.skill)
                  )
                  return (
                    <div
                      key={row.skill}
                      className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6]/70 p-3.5 hover:bg-white transition-colors"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2">
                          <span
                            className="h-2.5 w-2.5 rounded-full"
                            style={{ backgroundColor: theme.accent }}
                          />
                          <span className="text-sm font-semibold text-[#141A24]">{row.title}</span>
                          <span className="text-[11px] text-[#768091] tabular-nums">
                            调用 {row.calls} 次
                          </span>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="text-xs font-mono font-semibold text-[#141A24] tabular-nums">
                            {row.hits} / {row.total} 题
                          </span>
                          <span
                            className="rounded-md px-2 py-0.5 text-[11px] font-mono font-semibold tabular-nums"
                            style={{ backgroundColor: theme.soft, color: theme.accent }}
                          >
                            恢复率 {formatPct(row.avg_rate, 1)}
                          </span>
                          <button
                            type="button"
                            onClick={() => onOpenAnalysis(latestSummary.id, runIdx)}
                            className="text-xs font-medium text-[#1B56D8] hover:underline cursor-pointer"
                          >
                            诊断
                          </button>
                        </div>
                      </div>
                      <div className="h-2 w-full rounded-full bg-[#E8E5DD] overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all duration-500"
                          style={{ width: `${pct}%`, backgroundColor: theme.accent }}
                        />
                      </div>
                    </div>
                  )
                })}

                {batches.length > 1 && latestSummary.by_skill.length < 3 && (
                  <div className="pt-3 mt-2 border-t border-[#F1EFE9] space-y-2">
                    <div className="text-[11px] font-semibold text-[#768091]">较早归档批次</div>
                    {batches.slice(1, 3).map((older) => (
                      <div
                        key={older.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#EFECE5] bg-[#FAF9F6] px-3 py-2 text-xs tabular-nums"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-mono text-[#485366]">{older.started.slice(5, 16)}</span>
                          <span className="font-medium text-[#141A24] truncate">
                            {older.skills.length === 3 ? '全部三项' : older.by_skill.map((s) => s.title).join('、')}
                          </span>
                          <span className="text-[#768091]">({older.trials} 次)</span>
                        </div>
                        <div className="flex items-center gap-3 shrink-0">
                          <span className="font-mono text-[#1B56D8] font-semibold">
                            {older.total_hits}/{older.total_questions} · {formatPct(older.avg_rate, 1)}
                          </span>
                          <button
                            type="button"
                            onClick={() => onOpenReplay(older.id, 0)}
                            className="text-[#485366] hover:text-[#141A24] cursor-pointer"
                          >
                            回放
                          </button>
                          <button
                            type="button"
                            onClick={() => onOpenAnalysis(older.id, 0)}
                            className="font-medium text-[#1B56D8] hover:underline cursor-pointer"
                          >
                            分析
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {latestSummary && (
            <div className="mt-5 pt-4 border-t border-[#EFECE5] flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => onOpenReplay(latestSummary.id, 0)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#141A24] px-3.5 py-2 text-xs font-medium text-white hover:bg-[#242D3D] transition-colors cursor-pointer"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                逐步回放此批次
              </button>
              <button
                type="button"
                onClick={() => onOpenAnalysis(latestSummary.id, 0)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E4E0D6] bg-white px-3.5 py-2 text-xs font-medium text-[#141A24] hover:border-[#1B56D8]/40 hover:text-[#1B56D8] transition-colors cursor-pointer"
              >
                进入留出分析
              </button>
              <a
                href={api.reportUrl(latestSummary.id)}
                target="_blank"
                rel="noreferrer"
                className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-[#485366] hover:text-[#1B56D8]"
              >
                HTML 归档报告 <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          )}
        </section>

        <section className="lg:col-span-5 card-surface p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-base font-bold text-[#141A24]">快速启动内置练习</h3>
                <p className="text-xs text-[#768091] mt-0.5">一键逐步演算，实时观察假设空间收敛</p>
              </div>
            </div>

            <div className="space-y-2.5">
              {data.skills.map((skill) => {
                const Icon = SKILL_ICONS[skill.key]
                const theme = SKILL_THEME[skill.key]
                return (
                  <div
                    key={skill.key}
                    className="group rounded-xl border border-[#E4E0D6] bg-white p-3.5 card-interactive flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                        style={{ backgroundColor: theme.soft, color: theme.accent }}
                      >
                        <Icon className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-[#141A24]">{skill.title}</span>
                          <span className="rounded bg-[#F1EFE9] px-1.5 py-0.5 text-[10.5px] text-[#485366]">
                            {skill.short}
                          </span>
                        </div>
                        <p className="text-xs text-[#768091] truncate mt-0.5">{skill.focus}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => onOpenConfig(skill.key)}
                        className="rounded-lg border border-[#E4E0D6] px-2.5 py-1.5 text-xs text-[#485366] hover:border-[#141A24]/30 hover:text-[#141A24] cursor-pointer"
                      >
                        配置
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          onQuickLaunch({
                            skills: [skill.key],
                            budget: 12,
                            seed: 42,
                            trials: 1,
                            paceMs: 550,
                          })
                        }
                        className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-white cursor-pointer transition-opacity hover:opacity-90"
                        style={{ backgroundColor: theme.accent }}
                      >
                        <Play className="h-3 w-3 fill-current" />
                        运行
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          <button
            type="button"
            onClick={() =>
              onQuickLaunch({
                skills: ['tide', 'flag', 'buoy'],
                budget: 12,
                seed: 42,
                trials: 3,
                paceMs: 140,
              })
            }
            className="mt-4 w-full flex items-center justify-between rounded-xl border border-[#C7D9FD] bg-[#EBF1FE]/75 px-4 py-3 text-left hover:bg-[#EBF1FE] transition-colors cursor-pointer"
          >
            <div>
              <div className="text-xs font-bold text-[#1B56D8]">运行完整三项基准（3 次题序 · 共 9 轮）</div>
              <div className="text-[11px] text-[#485366] mt-0.5">
                预算 12 · 起始种子 42 · 自动归档 JSON / 4 CSV / HTML 报告
              </div>
            </div>
            <ArrowRight className="h-4 w-4 text-[#1B56D8] shrink-0" />
          </button>
        </section>
      </div>
    </div>
  )
}
