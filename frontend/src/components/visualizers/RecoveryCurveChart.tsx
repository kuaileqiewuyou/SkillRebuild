import { useMemo, useRef, useState } from 'react'
import type { RecoveryPoint } from '../../types'
import { formatPct } from '../../lib/domainState'

const STAGE_NAMES = ['起点', '属性推断', '方案选择', '逐文件验证', '离线组装', '留出评测']

interface Props {
  points: RecoveryPoint[]
  totalQuestions: number
  accent?: string
}

export function RecoveryCurveChart({ points, totalQuestions, accent = '#1B56D8' }: Props) {
  const deduped = useMemo(() => {
    const map = new Map<number, RecoveryPoint>()
    for (const p of points) {
      map.set(p.calls, p)
    }
    return Array.from(map.values()).sort((a, b) => a.calls - b.calls)
  }, [points])

  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const activePoint = hoveredIdx !== null ? deduped[hoveredIdx] : deduped[deduped.length - 1]

  const validRates = deduped.map((p) => p.rate).filter((r): r is number => r !== null)
  if (validRates.length === 0) {
    return (
      <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-[#D3CEC2] bg-[#FAF9F6] text-xs text-[#768091]">
        原始技能未超过无技能参照，当前试次暂无可绘制的相对恢复率曲线。
      </div>
    )
  }

  const width = 560
  const height = 216
  const padL = 48
  const padR = 20
  const padT = 18
  const padB = 34
  const plotW = width - padL - padR
  const plotH = height - padT - padB

  const rawMin = Math.min(0, ...validRates)
  const rawMax = Math.max(1, ...validRates)
  const step = [0.2, 0.25, 0.5, 1, 2].find((s) => (rawMax - rawMin) / s <= 6.2) ?? 0.5
  const yMin = Math.floor(rawMin / step) * step
  const yMax = Math.ceil(rawMax / step) * step
  const maxCalls = Math.max(1, deduped[deduped.length - 1]?.calls ?? 1)

  const xOf = (calls: number) => padL + (calls / maxCalls) * plotW
  const yOf = (rate: number) => padT + plotH - ((rate - yMin) / Math.max(0.001, yMax - yMin)) * plotH

  const yTicks: number[] = []
  for (let v = yMin; v <= yMax + 1e-6; v += step) {
    yTicks.push(Number(v.toFixed(4)))
  }

  const plotted = deduped
    .map((p, idx) => (p.rate !== null ? { ...p, idx, x: xOf(p.calls), y: yOf(p.rate) } : null))
    .filter((x): x is NonNullable<typeof x> => x !== null)

  const linePath = plotted.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ')
  const baselineY = yOf(Math.max(yMin, 0))
  const areaPath =
    plotted.length > 0
      ? `${linePath} L ${plotted[plotted.length - 1].x.toFixed(1)} ${baselineY.toFixed(1)} L ${plotted[0].x.toFixed(1)} ${baselineY.toFixed(1)} Z`
      : ''

  const y80 = yOf(0.8)
  const show80 = 0.8 >= yMin && 0.8 <= yMax

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const el = svgRef.current
    if (!el || plotted.length === 0) return
    const rect = el.getBoundingClientRect()
    if (rect.width <= 0) return
    const svgX = ((e.clientX - rect.left) / rect.width) * width
    let nearest = plotted[0]
    let minDist = Math.abs(svgX - nearest.x)
    for (const p of plotted) {
      const dist = Math.abs(svgX - p.x)
      if (dist < minDist) {
        minDist = dist
        nearest = p
      }
    }
    setHoveredIdx(nearest.idx)
  }

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        {activePoint ? (
          <div className="flex flex-wrap items-center gap-2 text-[#485366] tabular-nums">
            <span className="rounded bg-[#EFECE5] px-2 py-0.5 font-medium text-[#141A24]">
              {STAGE_NAMES[activePoint.stage] ?? `阶段 ${activePoint.stage}`}
            </span>
            <span>
              调用 <strong className="font-mono text-[#141A24]">{activePoint.calls}</strong> 次
            </span>
            <span className="text-[#D3CEC2]">·</span>
            <span>
              留出答对{' '}
              <strong className="font-mono text-[#141A24]">
                {activePoint.hits}/{totalQuestions}
              </strong>
            </span>
            <span className="text-[#D3CEC2]">·</span>
            <span className="font-mono font-bold" style={{ color: accent }}>
              {formatPct(activePoint.rate, 2)}
            </span>
          </div>
        ) : (
          <span className="text-[#768091]">悬停曲线查看各预算观测点</span>
        )}
        <span className="text-[11px] text-[#768091]">虚线为 80% 达标参考线</span>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto select-none overflow-visible cursor-crosshair"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoveredIdx(null)}
      >
        <defs>
          <linearGradient id="curveAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity="0.18" />
            <stop offset="100%" stopColor={accent} stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {yTicks.map((tick) => {
          const y = yOf(tick)
          const isZero = Math.abs(tick) < 1e-6
          return (
            <g key={tick}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke={isZero ? '#CBD5E1' : '#ECE9E2'}
                strokeWidth={isZero ? 1.2 : 1}
              />
              <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="10.5" fill="#768091" className="font-mono">
                {Math.round(tick * 100)}%
              </text>
            </g>
          )
        })}

        {show80 && (
          <g>
            <line
              x1={padL}
              y1={y80}
              x2={width - padR}
              y2={y80}
              stroke="#0D7C66"
              strokeWidth="1.2"
              strokeDasharray="4 4"
              strokeOpacity="0.7"
            />
            <rect x={width - padR - 42} y={y80 - 9} width={42} height={17} rx={4} fill="#E6F5F1" />
            <text x={width - padR - 21} y={y80 + 3} textAnchor="middle" fontSize="9.5" fontWeight="700" fill="#0D7C66" className="font-mono">
              ≥80%
            </text>
          </g>
        )}

        {activePoint && (
          <line
            x1={xOf(activePoint.calls)}
            y1={padT}
            x2={xOf(activePoint.calls)}
            y2={padT + plotH}
            stroke={accent}
            strokeWidth="1"
            strokeDasharray="3 3"
            strokeOpacity="0.45"
          />
        )}

        {areaPath && <path d={areaPath} fill="url(#curveAreaGrad)" />}
        {linePath && (
          <path d={linePath} fill="none" stroke={accent} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        )}

        {plotted.map((p) => {
          const isFocused = activePoint?.calls === p.calls
          return (
            <g
              key={p.calls}
              onMouseEnter={() => setHoveredIdx(p.idx)}
              onClick={() => setHoveredIdx(p.idx)}
              className="cursor-pointer"
            >
              <rect x={p.x - 16} y={padT} width={32} height={plotH + 24} fill="transparent" pointerEvents="all" />
              <text
                x={p.x}
                y={height - 10}
                textAnchor="middle"
                fontSize="10.5"
                fontWeight={isFocused ? '700' : '400'}
                fill={isFocused ? '#141A24' : '#768091'}
                className="font-mono"
              >
                {p.calls}
              </text>
              {isFocused && <circle cx={p.x} cy={p.y} r={8.5} fill={accent} fillOpacity={0.16} />}
              <circle
                cx={p.x}
                cy={p.y}
                r={isFocused ? 4.8 : 3.5}
                fill="#ffffff"
                stroke={accent}
                strokeWidth={isFocused ? 2.6 : 2}
              />
            </g>
          )
        })}
      </svg>
    </div>
  )
}
