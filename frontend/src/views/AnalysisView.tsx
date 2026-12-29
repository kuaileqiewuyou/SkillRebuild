import { useMemo, useState } from 'react'
import { ExternalLink, FolderOpen, RotateCcw, Search, SlidersHorizontal } from 'lucide-react'
import type { BatchRecord, BatchSummary, SkillKey } from '../types'
import { formatPct, SKILL_THEME } from '../lib/domainState'
import { RecoveryCurveChart } from '../components/visualizers/RecoveryCurveChart'
import { api } from '../api'

interface Props {
  batches: BatchSummary[]
  batch: BatchRecord | null
  runIndex: number
  onSelectBatch: (batchId: string) => void
  onSelectRunIndex: (index: number) => void
  onReplay: (batchId: string, runIndex: number) => void
  onOpenFolder: (batchId: string) => void
  onOpenNewConfig: () => void
}

export function AnalysisView({
  batches,
  batch,
  runIndex,
  onSelectBatch,
  onSelectRunIndex,
  onReplay,
  onOpenFolder,
  onOpenNewConfig,
}: Props) {
  const [detailTab, setDetailTab] = useState<'mistakes' | 'all' | 'groups'>('mistakes')
  const [search, setSearch] = useState('')

  const runs = batch?.runs ?? []
  const safeIndex = runs[runIndex] ? runIndex : 0
  const run = runs[safeIndex] ?? null

  const skillsInBatch = useMemo(() => {
    const seen: { skill: SkillKey; title: string }[] = []
    for (const r of runs) {
      if (!seen.some((x) => x.skill === r.skill)) {
        seen.push({ skill: r.skill, title: r.title })
      }
    }
    return seen
  }, [runs])

  const sameSkillRuns = useMemo(() => {
    if (!run) return []
    return runs
      .map((r, idx) => ({ r, idx }))
      .filter((x) => x.r.skill === run.skill)
      .sort((a, b) => a.r.trial - b.r.trial)
  }, [runs, run])

  const aggregateSummary = useMemo(() => {
    if (sameSkillRuns.length <= 1) return null
    const scores = sameSkillRuns.map((x) => x.r.hits)
    const rates = sameSkillRuns.map((x) => x.r.rate).filter((v): v is number => v !== null)
    const avgHits = scores.reduce((a, b) => a + b, 0) / scores.length
    const avgRate = rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : null
    return {
      count: scores.length,
      avgHits: avgHits.toFixed(1),
      minHits: Math.min(...scores),
      maxHits: Math.max(...scores),
      validRates: rates.length,
      avgRate,
      minRate: rates.length ? Math.min(...rates) : null,
      maxRate: rates.length ? Math.max(...rates) : null,
    }
  }, [sameSkillRuns])

  const featureGroups = useMemo(() => {
    if (!run) return []
    const map = new Map<string, { group: string; total: number; hits: number }>()
    for (const row of run.rows) {
      const entry = map.get(row.group) ?? { group: row.group, total: 0, hits: 0 }
      entry.total += 1
      if (row.correct) entry.hits += 1
      map.set(row.group, entry)
    }
    return Array.from(map.values())
  }, [run])

  const mistakeCount = run ? run.rows.filter((r) => !r.correct).length : 0

  const filteredRows = useMemo(() => {
    if (!run) return []
    const base = detailTab === 'mistakes' ? run.rows.filter((r) => !r.correct) : run.rows
    const q = search.trim().toLowerCase()
    if (!q) return base
    return base.filter(
      (r) =>
        r.question.toLowerCase().includes(q) ||
        r.group.toLowerCase().includes(q) ||
        r.reference.toLowerCase().includes(q) ||
        r.answer.toLowerCase().includes(q)
    )
  }, [run, detailTab, search])

  if (!batch || !run) {
    return (
      <div className="card-surface p-12 text-center space-y-3 animate-fade-in">
        <h3 className="text-base font-bold text-[#141A24]">暂无可分析的留出评测结果</h3>
        <p className="text-xs text-[#768091]">
          完成一次本地演算后，这里会展示三方对照成绩、相对恢复率演化曲线与逐题错误诊断。
        </p>
        <button
          type="button"
          onClick={onOpenNewConfig}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#1B56D8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1442AE] cursor-pointer"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          前往配置实验
        </button>
      </div>
    )
  }

  const total = run.rows.length
  const theme = SKILL_THEME[run.skill]
  const gainVsPlain = run.hits - run.plain
  const diffVsOrig = run.hits - run.original

  return (
    <div className="space-y-5 animate-fade-in">
      <section className="card-surface p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          {batches.length > 0 && (
            <select
              aria-label="选择实验批次"
              value={batch.id}
              onChange={(e) => onSelectBatch(e.target.value)}
              className="rounded-lg border border-[#D3CEC2] bg-[#FAF9F6] px-2.5 py-1.5 text-xs font-mono text-[#141A24] focus:border-[#1B56D8] focus:outline-none"
            >
              {batches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.started} · {b.skills.length === 3 ? '全部三项' : b.by_skill.map((s) => s.title).join('、')} ({b.trials}次)
                </option>
              ))}
            </select>
          )}

          <div className="inline-flex rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-0.5">
            {skillsInBatch.map((s) => {
              const active = s.skill === run.skill
              return (
                <button
                  type="button"
                  key={s.skill}
                  onClick={() => {
                    const nextIdx = runs.findIndex((r) => r.skill === s.skill && r.trial === run.trial)
                    onSelectRunIndex(nextIdx >= 0 ? nextIdx : runs.findIndex((r) => r.skill === s.skill))
                  }}
                  className={`rounded-lg px-3 py-1 text-xs font-medium transition-colors cursor-pointer ${
                    active ? 'bg-white text-[#141A24] shadow-xs' : 'text-[#64748B] hover:text-[#141A24]'
                  }`}
                >
                  {s.title}
                </button>
              )
            })}
          </div>

          {sameSkillRuns.length > 1 && (
            <div className="inline-flex rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-0.5">
              {sameSkillRuns.map(({ r, idx }) => {
                const active = idx === safeIndex
                return (
                  <button
                    type="button"
                    key={r.trial}
                    onClick={() => onSelectRunIndex(idx)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium tabular-nums transition-colors cursor-pointer ${
                      active ? 'bg-[#1B56D8] text-white' : 'text-[#64748B] hover:text-[#141A24]'
                    }`}
                  >
                    第 {r.trial} 次
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onReplay(batch.id, safeIndex)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#141A24] hover:border-[#1B56D8]/40 hover:text-[#1B56D8] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            回放本次演算
          </button>
          <a
            href={api.reportUrl(batch.id)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#1B56D8]"
          >
            HTML 报告 <ExternalLink className="h-3.5 w-3.5" />
          </a>
          <button
            type="button"
            onClick={() => onOpenFolder(batch.id)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#141A24] cursor-pointer"
          >
            <FolderOpen className="h-3.5 w-3.5" />
            本地目录
          </button>
        </div>
      </section>

      {aggregateSummary && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] px-4 py-2.5 text-xs text-[#485366] tabular-nums">
          <span>
            <strong className="text-[#141A24]">{run.title}</strong> · {aggregateSummary.count} 次题序平均答对{' '}
            <strong className="font-mono text-[#141A24]">{aggregateSummary.avgHits}</strong> 题（范围{' '}
            {aggregateSummary.minHits}–{aggregateSummary.maxHits}）
          </span>
          <span>
            平均相对恢复率{' '}
            <strong className="font-mono text-[#1B56D8]">{formatPct(aggregateSummary.avgRate, 2)}</strong>
            {aggregateSummary.minRate !== null && aggregateSummary.maxRate !== null && (
              <span className="text-[#768091] ml-1.5">
                ({formatPct(aggregateSummary.minRate, 1)}–{formatPct(aggregateSummary.maxRate, 1)})
              </span>
            )}
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <section className="lg:col-span-5 card-surface p-5 flex flex-col justify-between gap-4">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[#141A24]">留出集三方对照</h3>
              <span className="text-[11px] font-mono text-[#768091] tabular-nums">
                种子 {run.seed} · 开发调用 {run.calls} 次
              </span>
            </div>

            <div className="space-y-3.5">
              {[
                { label: '重建技能（本方法）', value: run.hits, color: theme.accent },
                { label: '原始技能（标准规则）', value: run.original, color: '#0D7C66' },
                { label: '无技能对照（固定基线）', value: run.plain, color: '#64748B' },
              ].map((bar) => (
                <div key={bar.label}>
                  <div className="flex items-baseline justify-between text-xs mb-1.5">
                    <span className="font-medium text-[#485366]">{bar.label}</span>
                    <span className="font-mono text-sm font-bold tabular-nums" style={{ color: bar.color }}>
                      {bar.value} / {total}
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-[#EFECE5] overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{ width: `${(bar.value / Math.max(1, total)) * 100}%`, backgroundColor: bar.color }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 pt-1">
              <span
                className={`rounded-lg px-2.5 py-1 text-xs font-mono font-semibold tabular-nums ${
                  gainVsPlain >= 0 ? 'bg-[#E6F5F1] text-[#0D7C66]' : 'bg-[#FCECE6] text-[#C2410C]'
                }`}
              >
                相对无技能 {gainVsPlain >= 0 ? `+${gainVsPlain}` : gainVsPlain} 题
              </span>
              <span className="rounded-lg bg-[#FAF9F6] border border-[#E4E0D6] px-2.5 py-1 text-xs font-mono font-medium text-[#485366] tabular-nums">
                相对原始 {diffVsOrig >= 0 ? `+${diffVsOrig}` : diffVsOrig} 题
              </span>
            </div>
          </div>

          <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-3.5 text-xs space-y-1">
            <div className="text-[11px] font-semibold text-[#768091]">相对恢复率核算口径（按整题答对数）</div>
            {run.rate !== null ? (
              <div className="font-mono text-[#141A24] tabular-nums">
                ({run.hits} − {run.plain}) ÷ ({run.original} − {run.plain}) ={' '}
                <strong style={{ color: theme.accent }}>{formatPct(run.rate, 2)}</strong>
              </div>
            ) : (
              <div className="text-[#B45309]">原始成绩未高于无技能对照，恢复率不适用。</div>
            )}
            <p className="text-[11px] text-[#768091] leading-relaxed">
              接近论文归一化成功率 NSR，与按中间检查项计分的行为效用 NU 口径不同。
            </p>
          </div>
        </section>

        <section className="lg:col-span-7 card-surface p-5 flex flex-col justify-between gap-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-3">
              <h3 className="text-sm font-bold text-[#141A24]">相对恢复率演化</h3>
              <span className="font-mono text-2xl font-bold tabular-nums" style={{ color: theme.accent }}>
                {formatPct(run.rate, 2)}
              </span>
            </div>
            {run.rate !== null && (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold tabular-nums ${
                  run.first80 !== null
                    ? 'bg-[#E6F5F1] text-[#0D7C66]'
                    : 'bg-[#EFECE5] text-[#485366]'
                }`}
              >
                {run.first80 !== null ? `首次观测 ≥80% · 第 ${run.first80} 次调用` : '未观测到 ≥80%'}
              </span>
            )}
          </div>

          <RecoveryCurveChart points={run.points} totalQuestions={total} accent={theme.accent} />
        </section>
      </div>

      <section className="card-surface overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E0D6] bg-[#FAF9F6] px-5 py-3.5">
          <div className="flex items-center gap-1.5">
            {(
              [
                ['mistakes', `错题诊断 (${mistakeCount})`],
                ['all', `全部留出题 (${total})`],
                ['groups', `按功能项 (${featureGroups.length})`],
              ] as const
            ).map(([id, label]) => (
              <button
                type="button"
                key={id}
                onClick={() => setDetailTab(id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                  detailTab === id
                    ? 'bg-white text-[#141A24] shadow-xs border border-[#E4E0D6]'
                    : 'text-[#64748B] hover:text-[#141A24] border border-transparent'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {detailTab !== 'groups' && (
            <div className="relative w-56">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#94A3B8]" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="筛选题目、分组或答案…"
                className="w-full rounded-lg border border-[#D3CEC2] bg-white pl-8 pr-3 py-1.5 text-xs text-[#141A24] focus:border-[#1B56D8] focus:outline-none"
              />
            </div>
          )}
        </div>

        <div className="overflow-x-auto">
          {detailTab === 'groups' ? (
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="bg-[#FAF9F6] text-[#768091] border-b border-[#E4E0D6]">
                <tr>
                  <th className="px-5 py-3 font-semibold">功能分组</th>
                  <th className="px-4 py-3 font-semibold text-center">题数</th>
                  <th className="px-4 py-3 font-semibold text-center">答对</th>
                  <th className="px-4 py-3 font-semibold text-center">答错</th>
                  <th className="px-5 py-3 font-semibold">正确率</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1EFE9]">
                {featureGroups.map((g) => {
                  const pct = (g.hits / g.total) * 100
                  const perfect = g.hits === g.total
                  return (
                    <tr key={g.group} className="hover:bg-[#FAF9F6]">
                      <td className="px-5 py-3 font-medium text-[#141A24]">{g.group}</td>
                      <td className="px-4 py-3 text-center font-mono text-[#485366]">{g.total}</td>
                      <td className="px-4 py-3 text-center font-mono text-[#0D7C66] font-semibold">{g.hits}</td>
                      <td className="px-4 py-3 text-center font-mono text-[#C2410C] font-semibold">
                        {g.total - g.hits}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-3">
                          <div className="h-2 w-28 rounded-full bg-[#EFECE5] overflow-hidden">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${pct}%`,
                                backgroundColor: perfect ? '#0D7C66' : '#C2410C',
                              }}
                            />
                          </div>
                          <span className={`font-mono font-semibold ${perfect ? 'text-[#0D7C66]' : 'text-[#C2410C]'}`}>
                            {pct.toFixed(0)}%
                          </span>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          ) : filteredRows.length === 0 ? (
            <div className="py-10 text-center text-xs text-[#768091]">
              {detailTab === 'mistakes' && mistakeCount === 0
                ? '本次重建技能答对了全部 24 道留出题！可切换「全部留出题」查看完整答卷。'
                : '没有匹配当前筛选条件的题目。'}
            </div>
          ) : (
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="bg-[#FAF9F6] text-[#768091] border-b border-[#E4E0D6]">
                <tr>
                  <th className="px-5 py-3 font-semibold">留出题目</th>
                  <th className="px-4 py-3 font-semibold">功能分组</th>
                  <th className="px-4 py-3 font-semibold">标准答案</th>
                  <th className="px-4 py-3 font-semibold">无技能参照</th>
                  <th className="px-4 py-3 font-semibold">重建输出</th>
                  <th className="px-5 py-3 font-semibold text-right">判定</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1EFE9]">
                {filteredRows.map((row, idx) => (
                  <tr key={`${row.question}-${idx}`} className="hover:bg-[#FAF9F6]">
                    <td className="px-5 py-2.5 font-mono font-medium text-[#141A24]">{row.question}</td>
                    <td className="px-4 py-2.5 text-[#768091]">{row.group}</td>
                    <td className="px-4 py-2.5 font-semibold text-[#0D7C66]">{row.reference}</td>
                    <td className="px-4 py-2.5 text-[#768091]">{row.plain}</td>
                    <td
                      className={`px-4 py-2.5 font-semibold ${
                        row.correct ? 'text-[#141A24]' : 'text-[#C2410C]'
                      }`}
                    >
                      {row.answer}
                    </td>
                    <td className="px-5 py-2.5 text-right">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          row.correct
                            ? 'bg-[#E6F5F1] text-[#0D7C66]'
                            : 'bg-[#FCECE6] text-[#C2410C]'
                        }`}
                      >
                        {row.correct ? '正确' : '错答'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  )
}
