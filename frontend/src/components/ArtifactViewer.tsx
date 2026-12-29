import { useMemo, useState } from 'react'
import { Check, Copy, FileCode2, FileText, GitCompare, ScrollText } from 'lucide-react'
import type { ExperimentEvent } from '../types'
import { extractLatestSnapshot } from '../lib/domainState'

const STAGE_LABELS = ['准备', '属性推断', '方案选择', '逐文件验证', '离线组装', '留出评测']

interface Props {
  eventsUpToCursor: ExperimentEvent[]
  activeTab: 'log' | 'rules' | 'skill'
  onTabChange: (tab: 'log' | 'rules' | 'skill') => void
}

export function ArtifactViewer({ eventsUpToCursor, activeTab, onTabChange }: Props) {
  const [selectedVerIdx, setSelectedVerIdx] = useState<number | null>(null)
  const [showDiff, setShowDiff] = useState(false)
  const [copied, setCopied] = useState(false)

  const snapshot = useMemo(() => extractLatestSnapshot(eventsUpToCursor), [eventsUpToCursor])
  const lastEvent = eventsUpToCursor[eventsUpToCursor.length - 1]
  const sealed = (lastEvent?.stage ?? 0) >= 4

  const filename = activeTab === 'rules' ? 'rules.json' : activeTab === 'skill' ? 'SKILL.md' : null
  const auditEvent = useMemo(() => {
    if (!filename) return null
    for (let i = eventsUpToCursor.length - 1; i >= 0; i--) {
      if (eventsUpToCursor[i].file === filename) return eventsUpToCursor[i]
    }
    return null
  }, [eventsUpToCursor, filename])

  const versions = auditEvent?.versions && auditEvent.versions.length > 1 ? auditEvent.versions : null
  const retainedIdx = auditEvent?.selected ?? 0
  const effectiveVerIdx =
    versions && selectedVerIdx !== null && selectedVerIdx < versions.length ? selectedVerIdx : retainedIdx

  const fileContent = (() => {
    if (!filename) return ''
    if (versions) return versions[effectiveVerIdx] ?? snapshot[filename] ?? '此步暂无快照'
    return snapshot[filename] ?? '此步暂无快照'
  })()

  const diffLines = useMemo(() => {
    if (!versions || !showDiff || effectiveVerIdx === retainedIdx) return null
    const baseLines = (versions[retainedIdx] ?? '').split('\n')
    const curLines = (versions[effectiveVerIdx] ?? '').split('\n')
    const maxLen = Math.max(baseLines.length, curLines.length)
    return Array.from({ length: maxLen }, (_, i) => {
      const base = baseLines[i]
      const cur = curLines[i]
      const changed = base !== cur
      return { line: i + 1, base, cur, changed }
    })
  }, [versions, showDiff, effectiveVerIdx, retainedIdx])

  const handleCopy = async () => {
    const text =
      activeTab === 'log'
        ? eventsUpToCursor
            .map((e, i) => `${String(i + 1).padStart(2, '0')}  ${STAGE_LABELS[e.stage]}  ${e.title}  ${e.question}  ${e.decision}`)
            .join('\n')
        : fileContent
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      // Clipboard unavailable
    }
  }

  return (
    <div className="card-surface overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E4E0D6] bg-[#FAF9F6] px-4 py-2.5">
        <div className="flex items-center gap-1">
          {(
            [
              ['log', '过程日志', ScrollText],
              ['rules', 'rules.json', FileCode2],
              ['skill', 'SKILL.md', FileText],
            ] as const
          ).map(([id, label, Icon]) => {
            const active = activeTab === id
            return (
              <button
                type="button"
                key={id}
                onClick={() => {
                  onTabChange(id)
                  setSelectedVerIdx(null)
                  setShowDiff(false)
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                  active
                    ? 'bg-white text-[#141A24] shadow-xs border border-[#E4E0D6]'
                    : 'text-[#64748B] hover:text-[#141A24] hover:bg-white/60 border border-transparent'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            )
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {versions && (
            <div className="flex items-center gap-1">
              {versions.map((_, i) => {
                const isSelected = i === effectiveVerIdx
                const isRetained = i === retainedIdx
                return (
                  <button
                    type="button"
                    key={i}
                    onClick={() => setSelectedVerIdx(i)}
                    className={`rounded-md px-2 py-1 text-[11px] font-medium border transition-colors cursor-pointer ${
                      isSelected
                        ? 'bg-[#1B56D8] text-white border-[#1B56D8]'
                        : 'bg-white text-[#485366] border-[#E4E0D6] hover:border-[#1B56D8]/50'
                    }`}
                  >
                    版本 {i + 1}
                    {isRetained ? ' · 保留' : ''}
                  </button>
                )
              })}
              {effectiveVerIdx !== retainedIdx && (
                <button
                  type="button"
                  onClick={() => setShowDiff((d) => !d)}
                  className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium border cursor-pointer transition-colors ${
                    showDiff
                      ? 'bg-[#FEF4E4] text-[#B45309] border-[#F59E0B]/40'
                      : 'bg-white text-[#485366] border-[#E4E0D6] hover:text-[#141A24]'
                  }`}
                >
                  <GitCompare className="h-3 w-3" />
                  差异对比
                </button>
              )}
            </div>
          )}

          <span className="text-[11px] text-[#768091] tabular-nums">
            {sealed ? '已封存' : '开发快照'} · 第 {eventsUpToCursor.length} 步
          </span>

          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 rounded-md border border-[#E4E0D6] bg-white px-2 py-1 text-[11px] text-[#485366] hover:text-[#141A24] cursor-pointer"
          >
            {copied ? <Check className="h-3 w-3 text-[#0D7C66]" /> : <Copy className="h-3 w-3" />}
            {copied ? '已复制' : '复制'}
          </button>
        </div>
      </div>

      <div className="max-h-56 overflow-y-auto bg-white p-3.5">
        {activeTab === 'log' ? (
          <div className="space-y-1.5 font-mono text-xs">
            {eventsUpToCursor.map((ev, i) => {
              const isLast = i === eventsUpToCursor.length - 1
              return (
                <div
                  key={i}
                  className={`flex flex-wrap items-baseline gap-2 rounded-lg px-2.5 py-1.5 ${
                    isLast ? 'bg-[#EBF1FE]/75 text-[#141A24]' : 'text-[#485366] hover:bg-[#FAF9F6]'
                  }`}
                >
                  <span className="w-5 shrink-0 text-[11px] text-[#768091] tabular-nums">
                    {String(i + 1).padStart(2, '0')}
                  </span>
                  <span className="shrink-0 rounded bg-[#EFECE5] px-1.5 py-0.5 font-sans text-[10.5px] font-medium text-[#485366]">
                    {STAGE_LABELS[ev.stage]}
                  </span>
                  <span className="font-sans font-medium text-[#141A24]">{ev.title}</span>
                  {ev.question && <span className="font-sans text-[#1B56D8]">{ev.question}</span>}
                  <span className="font-sans text-[#485366]">{ev.decision}</span>
                </div>
              )
            })}
          </div>
        ) : diffLines ? (
          <div className="font-mono text-xs leading-relaxed">
            <div className="mb-2 text-[11px] font-sans text-[#B45309]">
              对比：版本 {effectiveVerIdx + 1}（高亮） vs 保留版（版本 {retainedIdx + 1}）
            </div>
            {diffLines.map((d) => (
              <div
                key={d.line}
                className={`flex gap-3 px-2 py-0.5 rounded-xs ${
                  d.changed ? 'bg-[#FEF4E4] text-[#92400E] font-medium' : 'text-[#485366]'
                }`}
              >
                <span className="w-6 shrink-0 text-right text-[#94A3B8] select-none tabular-nums">{d.line}</span>
                <span className="whitespace-pre-wrap break-all">{d.cur ?? ''}</span>
              </div>
            ))}
          </div>
        ) : (
          <pre className="font-mono text-xs leading-relaxed text-[#1E293B] whitespace-pre-wrap break-words">
            {fileContent}
          </pre>
        )}
      </div>
    </div>
  )
}
