import { useState } from 'react'
import type { TideDomainState } from '../../lib/domainState'

interface Props {
  state: TideDomainState
  stage: number
}

const GRADE_STYLE = {
  低位: { fill: '#475569', bg: '#F1F5F9', text: '#334155' },
  中位: { fill: '#1B56D8', bg: '#EBF1FE', text: '#1B56D8' },
  高位: { fill: '#0D7C66', bg: '#E6F5F1', text: '#0D7C66' },
} as const

export function TideSpectrumViz({ state, stage }: Props) {
  const [hoveredHeldOut, setHoveredHeldOut] = useState<{
    value: number
    reference: string
    answer: string
    correct: boolean
  } | null>(null)

  const padL = 34
  const padR = 26
  const width = 640
  const plotW = width - padL - padR
  const hasHeldOut = stage === 5 && state.heldOut.length > 0
  const trackY = 66
  const trackH = 34
  const heldY = 156
  const height = hasHeldOut ? 212 : 162

  const toX = (v: number) => padL + (Math.max(0, Math.min(100, v)) / 100) * plotW

  const midStart = state.midStart ?? 33
  const highStart = state.highStart ?? 67
  const [midMin, midMax] = state.midRange
  const [highMin, highMax] = state.highRange
  const midWidth = Math.max(0, midMax - midMin)
  const highWidth = Math.max(0, highMax - highMin)

  const missPoints = state.heldOut.filter((p) => !p.correct)

  return (
    <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-4 bg-lab-grid">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2 w-2 rounded-full bg-[#1B56D8]" />
          <span className="text-xs font-semibold tracking-wide text-[#141A24] uppercase">
            潮位边界假设空间 · 0–99 标尺
          </span>
          {state.planName && (
            <span className="rounded-md bg-[#EBF1FE] px-2 py-0.5 text-[11px] font-medium text-[#1B56D8]">
              {state.planName} · {state.boundaryRule}
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 text-[11px] text-[#485366] tabular-nums">
          <span>
            中位可行域{' '}
            <strong className="font-mono text-[#1B56D8]">
              [{midMin}, {midMax}]
            </strong>{' '}
            <span className="text-[#768091]">(宽 {midWidth})</span>
          </span>
          <span className="text-[#D3CEC2]">|</span>
          <span>
            高位可行域{' '}
            <strong className="font-mono text-[#0D7C66]">
              [{highMin}, {highMax}]
            </strong>{' '}
            <span className="text-[#768091]">(宽 {highWidth})</span>
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto select-none overflow-visible">
        <defs>
          <pattern id="hatchBlue" width="6" height="6" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
            <line x1="0" y1="0" x2="0" y2="6" stroke="#1B56D8" strokeWidth="1.4" strokeOpacity="0.28" />
          </pattern>
          <pattern id="hatchGreen" width="6" height="6" patternTransform="rotate(-45 0 0)" patternUnits="userSpaceOnUse">
            <line x1="0" y1="0" x2="0" y2="6" stroke="#0D7C66" strokeWidth="1.4" strokeOpacity="0.3" />
          </pattern>
        </defs>

        <rect x={toX(0)} y={trackY} width={Math.max(0, toX(midStart) - toX(0))} height={trackH} rx={4} fill="#E2E8F0" fillOpacity={0.7} />
        <rect
          x={toX(midStart)}
          y={trackY}
          width={Math.max(0, toX(highStart) - toX(midStart))}
          height={trackH}
          fill="#DBEAFE"
          fillOpacity={0.85}
        />
        <rect
          x={toX(highStart)}
          y={trackY}
          width={Math.max(0, toX(100) - toX(highStart))}
          height={trackH}
          rx={4}
          fill="#D1FAE5"
          fillOpacity={0.8}
        />

        {toX(midStart) - toX(0) > 34 && (
          <text x={(toX(0) + toX(midStart)) / 2} y={trackY + trackH - 6} textAnchor="middle" fontSize="10" fontWeight="600" fill="#475569" fillOpacity={0.85}>
            低位
          </text>
        )}
        {toX(highStart) - toX(midStart) > 34 && (
          <text x={(toX(midStart) + toX(highStart)) / 2} y={trackY + trackH - 6} textAnchor="middle" fontSize="10" fontWeight="600" fill="#1B56D8" fillOpacity={0.85}>
            中位
          </text>
        )}
        {toX(100) - toX(highStart) > 34 && (
          <text x={(toX(highStart) + toX(100)) / 2} y={trackY + trackH - 6} textAnchor="middle" fontSize="10" fontWeight="600" fill="#0D7C66" fillOpacity={0.85}>
            高位
          </text>
        )}

        {midMax >= midMin && (
          <g>
            <rect
              x={toX(midMin)}
              y={trackY - 12}
              width={Math.max(3, toX(midMax) - toX(midMin))}
              height={10}
              rx={3}
              fill="url(#hatchBlue)"
              stroke="#1B56D8"
              strokeWidth="1"
              strokeOpacity="0.55"
            />
          </g>
        )}
        {highMax >= highMin && (
          <g>
            <rect
              x={toX(highMin)}
              y={trackY - 12}
              width={Math.max(3, toX(highMax) - toX(highMin))}
              height={10}
              rx={3}
              fill="url(#hatchGreen)"
              stroke="#0D7C66"
              strokeWidth="1"
              strokeOpacity="0.55"
            />
          </g>
        )}

        {state.midStart !== null && (
          <g>
            <line x1={toX(midStart)} y1={trackY - 22} x2={toX(midStart)} y2={trackY + trackH + 14} stroke="#1B56D8" strokeWidth="2" strokeDasharray="3 2" />
            <rect x={toX(midStart) - 24} y={trackY - 40} width={48} height={18} rx={5} fill="#1B56D8" />
            <text x={toX(midStart)} y={trackY - 27} textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#fff" className="font-mono">
              中≥{midStart}
            </text>
          </g>
        )}
        {state.highStart !== null && (
          <g>
            <line x1={toX(highStart)} y1={trackY - 22} x2={toX(highStart)} y2={trackY + trackH + 14} stroke="#0D7C66" strokeWidth="2" strokeDasharray="3 2" />
            <rect x={toX(highStart) - 24} y={trackY - 40} width={48} height={18} rx={5} fill="#0D7C66" />
            <text x={toX(highStart)} y={trackY - 27} textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#fff" className="font-mono">
              高≥{highStart}
            </text>
          </g>
        )}

        <line x1={padL} y1={trackY + trackH + 14} x2={width - padR} y2={trackY + trackH + 14} stroke="#CBD5E1" strokeWidth="1" />
        {[0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map((tick) => (
          <g key={tick}>
            <line x1={toX(tick)} y1={trackY + trackH + 14} x2={toX(tick)} y2={trackY + trackH + 20} stroke="#94A3B8" strokeWidth="1" />
            <text x={toX(tick)} y={trackY + trackH + 32} textAnchor="middle" fontSize="10" fill="#64748B" className="font-mono">
              {tick}
            </text>
          </g>
        ))}

        {state.samples.map((s) => {
          const cx = toX(s.value)
          const cy = trackY + 11
          const col = GRADE_STYLE[s.observed].fill
          return (
            <g key={`${s.stepIndex}-${s.value}`}>
              {s.isCurrent && (
                <circle cx={cx} cy={cy} r={10} fill={col} fillOpacity={0.22} className="pulse-ring" />
              )}
              <circle
                cx={cx}
                cy={cy}
                r={s.isCurrent ? 6.5 : 4.5}
                fill={col}
                stroke="#ffffff"
                strokeWidth={s.isCurrent ? 2.2 : 1.5}
              >
                <title>{`开发样本：读数 ${s.value} → ${s.observed}`}</title>
              </circle>
              {s.isCurrent && (
                <g>
                  <rect x={cx - 28} y={trackY + trackH + 3} width={56} height={17} rx={4} fill="#141A24" />
                  <text x={cx} y={trackY + trackH + 15} textAnchor="middle" fontSize="10" fontWeight="600" fill="#fff" className="font-mono">
                    {s.value}·{s.observed}
                  </text>
                </g>
              )}
            </g>
          )
        })}

        {hasHeldOut && (
          <g>
            <line x1={padL} y1={heldY} x2={width - padR} y2={heldY} stroke="#E4E0D6" strokeWidth="1.5" />
            <text x={padL} y={heldY - 12} fontSize="10.5" fontWeight="600" fill="#485366">
              留出集 24 题落点（悬停查看 · 错题以菱形标出）
            </text>
            {state.heldOut.map((p) => {
              const cx = toX(p.value)
              return p.correct ? (
                <circle
                  key={`ho-${p.value}`}
                  cx={cx}
                  cy={heldY}
                  r={4.2}
                  fill="#0D7C66"
                  fillOpacity={0.85}
                  stroke="#fff"
                  strokeWidth="1.2"
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredHeldOut(p)}
                  onMouseLeave={() => setHoveredHeldOut(null)}
                />
              ) : (
                <g
                  key={`ho-${p.value}`}
                  className="cursor-pointer"
                  onMouseEnter={() => setHoveredHeldOut(p)}
                  onMouseLeave={() => setHoveredHeldOut(null)}
                >
                  <rect
                    x={cx - 5}
                    y={heldY - 5}
                    width={10}
                    height={10}
                    rx={1.5}
                    transform={`rotate(45 ${cx} ${heldY})`}
                    fill="#C2410C"
                    stroke="#fff"
                    strokeWidth="1.4"
                  />
                  <text x={cx} y={heldY + 21} textAnchor="middle" fontSize="10" fontWeight="700" fill="#C2410C" className="font-mono">
                    {p.value}
                  </text>
                </g>
              )
            })}
          </g>
        )}
      </svg>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#768091]">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#475569]" /> 低位样本
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#1B56D8]" /> 中位样本
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#0D7C66]" /> 高位样本
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-4 rounded-xs border border-[#1B56D8]/50 bg-[#1B56D8]/15" /> 斜纹：可行分界区间
          </span>
        </div>
        {hoveredHeldOut ? (
          <span className="font-medium text-[#141A24] tabular-nums">
            留出题 读数 {hoveredHeldOut.value} · 标准「{hoveredHeldOut.reference}」 / 重建「{hoveredHeldOut.answer}」
          </span>
        ) : (
          hasHeldOut && (
            <span className="tabular-nums text-[#C2410C] font-medium">
              {missPoints.length > 0
                ? `边界失分 ${missPoints.length} 题：读数 ${missPoints.map((m) => m.value).join('、')}`
                : '全部 24 道留出题完全命中'}
            </span>
          )
        )}
      </div>
    </div>
  )
}
