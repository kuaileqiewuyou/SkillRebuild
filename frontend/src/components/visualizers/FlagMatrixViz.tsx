import { useState } from 'react'
import { FLAG_DIGITS, FLAG_LETTERS, type FlagDomainState } from '../../lib/domainState'

interface Props {
  state: FlagDomainState
  stage: number
}

export function FlagMatrixViz({ state, stage }: Props) {
  const [hoverCode, setHoverCode] = useState<string | null>(null)
  const hasHeldOut = stage === 5 && Object.keys(state.heldOut).length > 0

  const predictCell = (letter: string, digit: string) => {
    const code = letter + digit
    if (state.mode === 'whole') {
      return state.whole[code] ?? state.defaultAnswer
    }
    const [defPlace = '东湾', defAction = '采样'] = state.defaultAnswer.split(' · ')
    return `${state.places[letter] ?? defPlace} · ${state.actions[digit] ?? defAction}`
  }

  const knownPlaces = Object.keys(state.places).length
  const knownActions = Object.keys(state.actions).length

  const hoveredInfo = (() => {
    if (!hoverCode) return null
    const obs = state.observed[hoverCode]
    const ho = state.heldOut[hoverCode]
    const pred = predictCell(hoverCode[0], hoverCode[1])
    if (obs) return `开发已见 ${hoverCode}：目标输出「${obs.answer}」`
    if (ho)
      return `留出题 ${hoverCode}：重建「${ho.answer}」 / 标准「${ho.reference}」（${ho.correct ? '答对' : '错答'}）`
    return `未观察 ${hoverCode}：当前规则推演「${pred}」`
  })()

  return (
    <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-4 bg-lab-grid">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2 w-2 rounded-full bg-[#6D28D9]" />
          <span className="text-xs font-semibold tracking-wide text-[#141A24] uppercase">
            旗语 6×6 因子分解矩阵 · 地点 × 作业
          </span>
          {state.planName && (
            <span className="rounded-md bg-[#F2ECFE] px-2 py-0.5 text-[11px] font-medium text-[#6D28D9]">
              {state.planName}
            </span>
          )}
        </div>
        <div className="text-[11px] text-[#485366] tabular-nums">
          {state.mode === 'whole' ? (
            <span>已记忆整码 <strong className="font-mono text-[#6D28D9]">{Object.keys(state.whole).length}</strong> / 36</span>
          ) : (
            <span>
              地点 <strong className="font-mono text-[#6D28D9]">{knownPlaces}/6</strong> · 作业{' '}
              <strong className="font-mono text-[#6D28D9]">{knownActions}/6</strong>
            </span>
          )}
        </div>
      </div>

      <div className="overflow-x-auto">
        <div className="min-w-[480px] grid grid-cols-[84px_repeat(6,minmax(0,1fr))] gap-1.5 items-center">
          <div className="text-[10px] font-mono text-[#768091] text-right pr-2">地点 \ 作业</div>
          {FLAG_DIGITS.map((d) => {
            const action = state.actions[d]
            const missing = state.mode === 'segmented' && !action
            return (
              <div
                key={d}
                className={`rounded-lg px-1.5 py-1 text-center border text-[11px] transition-colors ${
                  action
                    ? 'bg-white border-[#DDD6FE] text-[#141A24]'
                    : missing
                      ? 'bg-[#FEF4E4]/70 border-dashed border-[#EAB308]/60 text-[#B45309]'
                      : 'bg-white/60 border-[#E4E0D6] text-[#768091]'
                }`}
              >
                <div className="font-mono font-bold text-[11px] leading-tight">{d}</div>
                <div className="text-[10px] truncate">{action ?? (state.mode === 'segmented' ? '未见' : '—')}</div>
              </div>
            )
          })}

          {FLAG_LETTERS.map((letter) => {
            const place = state.places[letter]
            const missingRow = state.mode === 'segmented' && !place
            return (
              <div key={letter} className="contents">
                <div
                  className={`rounded-lg px-2 py-1.5 border text-right text-[11px] flex items-center justify-between gap-1 ${
                    place
                      ? 'bg-white border-[#DDD6FE] text-[#141A24]'
                      : missingRow
                        ? 'bg-[#FEF4E4]/70 border-dashed border-[#EAB308]/60 text-[#B45309]'
                        : 'bg-white/60 border-[#E4E0D6] text-[#768091]'
                  }`}
                >
                  <span className="font-mono font-bold text-[#6D28D9]">{letter}</span>
                  <span className="text-[11px] truncate">{place ?? (state.mode === 'segmented' ? '未见' : '—')}</span>
                </div>

                {FLAG_DIGITS.map((digit) => {
                  const code = letter + digit
                  const obs = state.observed[code]
                  const ho = state.heldOut[code]
                  const generalized =
                    state.mode === 'segmented' && Boolean(state.places[letter] && state.actions[digit])

                  let cellClass =
                    'bg-white/60 border-[#E4E0D6] text-[#94A3B8] hover:border-[#C4B5FD]'
                  if (obs) {
                    cellClass = obs.isCurrent
                      ? 'bg-[#6D28D9] border-[#5B21B6] text-white shadow-sm ring-2 ring-[#C4B5FD]'
                      : 'bg-[#F2ECFE] border-[#C4B5FD] text-[#5B21B6] font-semibold'
                  } else if (hasHeldOut && ho) {
                    cellClass = ho.correct
                      ? 'bg-[#E6F5F1] border-[#86EFAC] text-[#0D7C66]'
                      : 'bg-[#FCECE6] border-[#FDBA74] text-[#C2410C] font-semibold'
                  } else if (generalized) {
                    cellClass = 'bg-[#F8F5FF] border-dashed border-[#C4B5FD]/80 text-[#6D28D9]/80'
                  }

                  return (
                    <button
                      type="button"
                      key={code}
                      onMouseEnter={() => setHoverCode(code)}
                      onMouseLeave={() => setHoverCode(null)}
                      className={`h-9 rounded-lg border text-[11px] font-mono flex items-center justify-center gap-1 transition-all cursor-default ${cellClass}`}
                    >
                      <span>{code}</span>
                      {obs && <span className={`h-1.5 w-1.5 rounded-full ${obs.isCurrent ? 'bg-white' : 'bg-[#6D28D9]'}`} />}
                      {!obs && hasHeldOut && ho && (
                        <span className="text-[10px] font-sans">{ho.correct ? '✓' : '✕'}</span>
                      )}
                    </button>
                  )
                })}
              </div>
            )
          })}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#768091]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-xs bg-[#6D28D9]" /> 已观察开发题
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-xs border border-dashed border-[#6D28D9] bg-[#F8F5FF]" /> 因子泛化覆盖
          </span>
          {hasHeldOut && (
            <>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#0D7C66]" /> 留出答对
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[#C2410C]" /> 留出错答
              </span>
            </>
          )}
        </div>
        <span className="text-[#141A24] font-medium truncate max-w-[360px]">
          {hoveredInfo || `缺省回退：${state.defaultAnswer}`}
        </span>
      </div>
    </div>
  )
}
