import { BUOY_OPS, evalBuoyOp, type BuoyDomainState } from '../../lib/domainState'

interface Props {
  state: BuoyDomainState
  stage: number
}

export function BuoyTelemetryViz({ state, stage }: Props) {
  const obs = state.currentObs
  const sortedReadings = obs ? [...obs.readings].sort((a, b) => a - b) : []

  return (
    <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-4 bg-lab-grid space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2 w-2 rounded-full bg-[#0F766E]" />
          <span className="text-xs font-semibold tracking-wide text-[#141A24] uppercase">
            浮标四通道算子筛选矩阵 · A–D × 4 统计量
          </span>
          {state.planName && (
            <span className="rounded-md bg-[#E6F6F4] px-2 py-0.5 text-[11px] font-medium text-[#0F766E]">
              {state.planName}
            </span>
          )}
        </div>
        <span className="text-[11px] text-[#485366]">
          默认算子：<strong className="text-[#0F766E]">{state.defaultOp}</strong>
        </span>
      </div>

      {obs && (
        <div className="rounded-lg border border-[#D8E7E5] bg-white px-3.5 py-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span className="text-xs font-semibold text-[#141A24]">
              当前观测 · 通道 <span className="font-mono text-[#0F766E]">{obs.channel}</span>（5 次读数）
            </span>
            <span className="text-xs tabular-nums text-[#485366]">
              原始目标输出：<strong className="font-mono text-sm text-[#0F766E]">{obs.observed}</strong>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 mb-2.5">
            {sortedReadings.map((val, i) => {
              const isMin = i === 0
              const isMed = i === 2
              const isMax = i === sortedReadings.length - 1
              const hit = val === obs.observed
              return (
                <div
                  key={`${val}-${i}`}
                  className={`flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-mono tabular-nums ${
                    hit
                      ? 'border-[#0F766E] bg-[#E6F6F4] text-[#0F766E] font-bold'
                      : 'border-[#E4E0D6] bg-[#FAF9F6] text-[#485366]'
                  }`}
                >
                  <span>{val}</span>
                  {(isMin || isMed || isMax) && (
                    <span className="text-[10px] font-sans text-[#768091]">
                      {isMin ? '最小' : isMed ? '中位' : '最大'}
                    </span>
                  )}
                </div>
              )
            })}
            <div className="ml-auto flex flex-wrap gap-1.5">
              {BUOY_OPS.map((op) => {
                const v = evalBuoyOp(op, obs.readings)
                const match = v === obs.observed
                return (
                  <span
                    key={op}
                    className={`rounded-md px-2 py-0.5 text-[11px] font-mono tabular-nums border ${
                      match
                        ? 'bg-[#0D7C66] text-white border-[#0D7C66] font-semibold'
                        : 'bg-[#F3F2EE] text-[#768091] border-transparent line-through opacity-75'
                    }`}
                  >
                    {op}={v}
                  </span>
                )
              })}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {state.channels.map((ch) => {
          const active = obs?.channel === ch.channel
          return (
            <div
              key={ch.channel}
              className={`rounded-lg border p-2.5 bg-white transition-all ${
                active ? 'border-[#0F766E] ring-2 ring-[#99F6E4]/60' : 'border-[#E4E0D6]'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-1.5">
                  <span className="inline-flex h-5 w-5 items-center justify-center rounded-md bg-[#E6F6F4] font-mono text-xs font-bold text-[#0F766E]">
                    {ch.channel}
                  </span>
                  <span className="text-xs font-semibold text-[#141A24]">通道 {ch.channel}</span>
                  <span className="text-[11px] text-[#768091] tabular-nums">({ch.observations.length} 观测)</span>
                </div>
                {stage === 5 && ch.heldOutTotal > 0 ? (
                  <span
                    className={`text-[11px] font-mono font-semibold tabular-nums ${
                      ch.heldOutHits === ch.heldOutTotal ? 'text-[#0D7C66]' : 'text-[#C2410C]'
                    }`}
                  >
                    留出 {ch.heldOutHits}/{ch.heldOutTotal}
                  </span>
                ) : (
                  <span className="text-[11px] font-medium text-[#0F766E]">
                    {ch.selectedOp ? `当前：${ch.selectedOp}` : '暂用默认'}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-4 gap-1">
                {BUOY_OPS.map((op) => {
                  const hasObs = ch.observations.length > 0
                  const consistent = ch.consistentOps.includes(op)
                  const selected = ch.selectedOp === op
                  return (
                    <div
                      key={op}
                      className={`rounded-md px-1.5 py-1 text-center text-[11px] border transition-colors ${
                        selected
                          ? 'bg-[#0F766E] text-white border-[#0F766E] font-semibold'
                          : !hasObs
                            ? 'bg-[#FAF9F6] text-[#768091] border-[#E4E0D6]'
                            : consistent
                              ? 'bg-[#E6F6F4] text-[#0F766E] border-[#99F6E4] font-medium'
                              : 'bg-[#F5F4F0] text-[#9CA3AF] border-transparent line-through opacity-60'
                      }`}
                    >
                      {op}
                    </div>
                  )
                })}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
