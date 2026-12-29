import { useMemo, useState } from 'react'
import {
  CheckCircle2,
  CopyPlus,
  ExternalLink,
  FolderOpen,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import type { BatchSummary, LegacyEntry, RunParams, SkillKey, VerifyResponse } from '../types'
import { formatPct, SKILL_THEME } from '../lib/domainState'
import { api } from '../api'

interface Props {
  batches: BatchSummary[]
  legacyBatches: LegacyEntry[]
  onRefresh: () => Promise<void>
  onOpenAnalysis: (batchId: string) => void
  onOpenReplay: (batchId: string) => void
  onReuseParams: (params: RunParams) => void
  onOpenFolder: (target: 'batch' | 'legacy', batchId?: string) => void
}

export function ArchiveView({
  batches,
  legacyBatches,
  onRefresh,
  onOpenAnalysis,
  onOpenReplay,
  onReuseParams,
  onOpenFolder,
}: Props) {
  const [skillFilter, setSkillFilter] = useState<'all' | SkillKey>('all')
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [verifyResults, setVerifyResults] = useState<Record<string, { ok: boolean; message: string }>>({})
  const [refreshing, setRefreshing] = useState(false)

  const visible = useMemo(
    () => batches.filter((b) => skillFilter === 'all' || b.skills.includes(skillFilter)),
    [batches, skillFilter]
  )

  const handleVerify = async (batchId: string) => {
    setVerifyingId(batchId)
    try {
      const res: VerifyResponse = await api.verifyBatch(batchId)
      setVerifyResults((prev) => ({ ...prev, [batchId]: { ok: res.ok, message: res.message } }))
    } catch (err) {
      setVerifyResults((prev) => ({
        ...prev,
        [batchId]: { ok: false, message: err instanceof Error ? err.message : '复核失败。' },
      }))
    } finally {
      setVerifyingId(null)
    }
  }

  const handleRefresh = async () => {
    setRefreshing(true)
    try {
      await onRefresh()
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['all', '全部批次'],
              ['tide', '潮位分区'],
              ['flag', '旗语译码'],
              ['buoy', '浮标统计'],
            ] as const
          ).map(([key, label]) => (
            <button
              type="button"
              key={key}
              onClick={() => setSkillFilter(key)}
              className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                skillFilter === key
                  ? 'border-[#141A24] bg-[#141A24] text-white'
                  : 'border-[#E4E0D6] bg-white text-[#485366] hover:border-[#B8C4D8]'
              }`}
            >
              {label}
            </button>
          ))}
          <span className="ml-2 text-xs text-[#768091] tabular-nums">共 {visible.length} 批</span>
        </div>

        <button
          type="button"
          onClick={() => void handleRefresh()}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#141A24] cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          刷新归档
        </button>
      </div>

      {visible.length === 0 ? (
        <div className="card-surface p-10 text-center text-xs text-[#768091]">
          没有匹配的归档批次。在工坊完成本地演算后，批次 JSON、四份 CSV、HTML 报告及封存技能文件会自动归档于此。
        </div>
      ) : (
        <div className="space-y-3">
          {visible.map((b) => {
            const vRes = verifyResults[b.id]
            const isVerifying = verifyingId === b.id
            return (
              <article key={b.id} className="card-surface p-5 space-y-3.5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-bold text-[#141A24] tabular-nums">{b.started}</span>
                      <span className="font-mono text-[11px] text-[#768091] bg-[#FAF9F6] border border-[#E4E0D6] rounded px-1.5 py-0.5">
                        {b.id}
                      </span>
                      <div className="flex items-center gap-1">
                        {b.skills.map((k) => (
                          <span
                            key={k}
                            className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${SKILL_THEME[k].badgeClass}`}
                          >
                            {SKILL_THEME[k].label}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-xs text-[#768091] tabular-nums">
                      <span>题序 {b.trials} 次</span>
                      <span>·</span>
                      <span>预算上限 {b.budget}</span>
                      <span>·</span>
                      <span>起始种子 {b.seed}</span>
                      <span>·</span>
                      <span>累计开发调用 {b.total_calls} 次</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-4 tabular-nums">
                    <div className="text-right">
                      <div className="text-[11px] text-[#768091]">留出总命中</div>
                      <div className="font-mono text-sm font-bold text-[#141A24]">
                        {b.total_hits} / {b.total_questions}
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-[11px] text-[#768091]">平均恢复率</div>
                      <div className="font-mono text-sm font-bold text-[#1B56D8]">
                        {formatPct(b.avg_rate, 2)}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-2.5 border-t border-[#F1EFE9]">
                  <button
                    type="button"
                    onClick={() => onOpenAnalysis(b.id)}
                    className="rounded-lg bg-[#1B56D8] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#1442AE] cursor-pointer"
                  >
                    结果分析
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenReplay(b.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#141A24] hover:border-[#1B56D8]/40 cursor-pointer"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    回放过程
                  </button>
                  <button
                    type="button"
                    disabled={isVerifying}
                    onClick={() => void handleVerify(b.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#0D7C66]/30 bg-[#E6F5F1] px-3 py-1.5 text-xs font-semibold text-[#0D7C66] hover:bg-[#D5EFE8] disabled:opacity-50 cursor-pointer"
                  >
                    <ShieldCheck className={`h-3.5 w-3.5 ${isVerifying ? 'animate-pulse' : ''}`} />
                    {isVerifying ? '独立复核中…' : '一键复核 (--verify)'}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      onReuseParams({
                        skills: b.skills,
                        budget: b.budget,
                        seed: b.seed,
                        trials: b.trials === 3 ? 3 : 1,
                        paceMs: 550,
                      })
                    }
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#141A24] cursor-pointer"
                  >
                    <CopyPlus className="h-3.5 w-3.5" />
                    按此配置
                  </button>
                  <a
                    href={api.reportUrl(b.id)}
                    target="_blank"
                    rel="noreferrer"
                    className="ml-auto inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#1B56D8]"
                  >
                    HTML 报告 <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                  <button
                    type="button"
                    onClick={() => onOpenFolder('batch', b.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E4E0D6] bg-white px-3 py-1.5 text-xs font-medium text-[#485366] hover:text-[#141A24] cursor-pointer"
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                    打开目录
                  </button>
                </div>

                {vRes && (
                  <div
                    className={`flex items-start gap-2 rounded-xl border px-3.5 py-2.5 text-xs ${
                      vRes.ok
                        ? 'border-[#0D7C66]/30 bg-[#E6F5F1] text-[#0D7C66]'
                        : 'border-[#C2410C]/30 bg-[#FCECE6] text-[#C2410C]'
                    }`}
                  >
                    {vRes.ok ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                    ) : (
                      <XCircle className="h-4 w-4 shrink-0 mt-0.5" />
                    )}
                    <span>{vRes.message}</span>
                  </div>
                )}
              </article>
            )
          })}
        </div>
      )}

      <section className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-xs text-[#768091]">
        <div>
          早期课堂模型 / RSI 对照记录保留在 <span className="font-mono">实验结果/</span> 目录（共 {legacyBatches.length} 批），与本版 <span className="font-mono">ocean-method-v1</span> 统计完全隔离。
        </div>
        <button
          type="button"
          onClick={() => onOpenFolder('legacy')}
          className="inline-flex items-center gap-1 font-medium text-[#1B56D8] hover:underline cursor-pointer"
        >
          打开旧版目录 <ExternalLink className="h-3.5 w-3.5" />
        </button>
      </section>
    </div>
  )
}
