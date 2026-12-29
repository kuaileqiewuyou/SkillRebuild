import { useEffect, useState } from 'react'
import { ArrowRight, BookOpen, Calculator, Database, Lock } from 'lucide-react'
import type { BootstrapData, SkillKey } from '../types'
import { FLAG_DIGITS, FLAG_LETTERS, SKILL_THEME } from '../lib/domainState'

interface Props {
  data: BootstrapData
  initialTab?: 'method' | 'bank' | 'table4'
  onConfigureSkill: (skill: SkillKey) => void
}

export function ResearchView({ data, initialTab = 'method', onConfigureSkill }: Props) {
  const [tab, setTab] = useState<'method' | 'bank' | 'table4'>(initialTab)
  const [bankSkill, setBankSkill] = useState<SkillKey>('tide')
  const [selectedModel, setSelectedModel] = useState('kimi-k3')

  useEffect(() => {
    setTab(initialTab)
  }, [initialTab])

  const activeSkill = data.skills.find((s) => s.key === bankSkill) ?? data.skills[0]
  const table4Models = data.table4.groups.filter((g) => g.is_model)
  const chosenGroup = data.table4.groups.find((g) => g.id === selectedModel) ?? table4Models[table4Models.length - 1]
  const plainGroup = data.table4.groups[0]
  const origGroup = data.table4.groups[data.table4.groups.length - 1]

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-[#E4E0D6] bg-white p-1 shadow-2xs">
          {(
            [
              ['method', '论文方法对照', BookOpen],
              ['bank', '内置海洋题库', Database],
              ['table4', '论文表 4 核算', Calculator],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              type="button"
              key={id}
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                tab === id
                  ? 'bg-[#141A24] text-white'
                  : 'text-[#485366] hover:text-[#141A24]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        <span className="font-mono text-xs text-[#768091]">
          {tab === 'table4' ? data.table4.source : `本地规则模拟 · ${data.protocol}`}
        </span>
      </div>

      {tab === 'method' && (
        <div className="space-y-5">
          <section className="card-surface overflow-hidden">
            <div className="border-b border-[#E4E0D6] bg-[#FAF9F6] px-6 py-4">
              <h3 className="text-base font-bold text-[#141A24]">Daydreaming 原论文第 5 节与本地复现边界</h3>
              <p className="text-xs text-[#485366] mt-1 leading-relaxed">
                依据本地论文 <span className="font-mono">Daydreaming_2608.26733v1.pdf</span> 第 5–6 节。本项目使用三项自建虚构海洋练习演示各阶段的证据收集与产物封存，仅观察本地规则给出的最终答案，不调用外部服务或语言模型。
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#FAF9F6]/60 text-[#768091] border-b border-[#E4E0D6]">
                  <tr>
                    <th className="px-6 py-3 font-semibold w-44">论文位置与阶段</th>
                    <th className="px-4 py-3 font-semibold">原文研究目的</th>
                    <th className="px-6 py-3 font-semibold">本地实现与方法边界</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1EFE9]">
                  {data.paper_scope.map((row) => (
                    <tr key={row.stage} className="hover:bg-[#FAF9F6]">
                      <td className="px-6 py-3.5 align-top">
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-[#EFECE5] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[#485366]">
                            {row.section}
                          </span>
                          <span className="font-bold text-[#141A24]">{row.title}</span>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-[#334155] leading-relaxed align-top">{row.purpose}</td>
                      <td className="px-6 py-3.5 text-[#485366] leading-relaxed align-top">{row.local}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card-surface p-6 space-y-2.5">
            <h3 className="text-sm font-bold text-[#141A24]">如何正确解读相对恢复率（NSR vs NU）</h3>
            <div className="rounded-xl border border-[#C7D9FD] bg-[#EBF1FE]/60 px-4 py-3 font-mono text-sm font-semibold text-[#1B56D8]">
              相对恢复率 =（重建答对数 − 无技能答对数）÷（原始答对数 − 无技能答对数）
            </div>
            <p className="text-xs text-[#485366] leading-relaxed">
              100% 表示重建技能与原始规则在留出题上同分，并不等价于还原原始源码。当原始得分不高于无技能参照时分母非正，恢复率记为不适用。本地模拟按整题答对数评分，口径接近原论文的归一化成功率（NSR），而原论文报告的 86.8% 是基于中间检查项计算的行为效用恢复率（NU），两者不可直接跨口径比较。
            </p>
          </section>
        </div>
      )}

      {tab === 'bank' && activeSkill && (
        <section className="card-surface p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {data.skills.map((s) => {
                const active = s.key === bankSkill
                const t = SKILL_THEME[s.key]
                return (
                  <button
                    type="button"
                    key={s.key}
                    onClick={() => setBankSkill(s.key)}
                    className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all cursor-pointer ${
                      active
                        ? 'text-white border-transparent shadow-xs'
                        : 'border-[#E4E0D6] bg-white text-[#485366] hover:border-[#B8C4D8]'
                    }`}
                    style={active ? { backgroundColor: t.accent } : undefined}
                  >
                    {s.title}
                  </button>
                )
              })}
              <span className="ml-2 text-xs text-[#768091] tabular-nums">
                开发题 {activeSkill.dev_count} 道 · 留出题 {activeSkill.test_count} 道
              </span>
            </div>

            <button
              type="button"
              onClick={() => onConfigureSkill(activeSkill.key)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#1B56D8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1442AE] cursor-pointer"
            >
              配置本项实验 <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="rounded-xl border border-[#E4E0D6] bg-[#FAF9F6] p-4 space-y-1.5">
            <div className="text-sm font-semibold text-[#141A24]">{activeSkill.description}</div>
            <div className="text-xs text-[#485366]">公开假设：{activeSkill.public_assumption}</div>
            <div className="text-xs text-[#768091]">{activeSkill.group_note}</div>
            <div className="pt-1 flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-[#768091]">预设竞争方案：</span>
              {activeSkill.plans.map((p) => (
                <span key={p} className="rounded-md bg-white border border-[#E4E0D6] px-2 py-0.5 text-[11px] font-medium text-[#141A24]">
                  {p}
                </span>
              ))}
            </div>
          </div>

          {activeSkill.key === 'tide' && (
            <div className="rounded-xl border border-[#E4E0D6] bg-white p-4">
              <div className="text-[11px] font-semibold text-[#768091] mb-2">12 道开发题读数分布（0–99）</div>
              <div className="relative h-9 rounded-lg bg-[#FAF9F6] border border-[#E4E0D6]">
                {[0, 25, 50, 75, 100].map((t) => (
                  <span
                    key={t}
                    className="absolute bottom-0.5 -translate-x-1/2 font-mono text-[10px] text-[#94A3B8]"
                    style={{ left: `${Math.min(97, Math.max(3, t))}%` }}
                  >
                    {t}
                  </span>
                ))}
                {activeSkill.dev_items.map((item) => (
                  <div
                    key={item.label}
                    title={`开发题：读数 ${item.value} (${item.group})`}
                    className="absolute top-2.5 -translate-x-1/2 h-3 w-3 rounded-full bg-[#1B56D8] border-2 border-white shadow-xs"
                    style={{ left: `${item.value ?? 0}%` }}
                  />
                ))}
              </div>
            </div>
          )}

          {activeSkill.key === 'flag' && (
            <div className="rounded-xl border border-[#E4E0D6] bg-white p-4">
              <div className="text-[11px] font-semibold text-[#768091] mb-2">12 道开发题在 6×6 旗语空间中的覆盖位置</div>
              <div className="inline-grid grid-cols-7 gap-1 font-mono text-[11px]">
                <div />
                {FLAG_DIGITS.map((d) => (
                  <div key={d} className="w-9 text-center text-[#768091]">{d}</div>
                ))}
                {FLAG_LETTERS.map((l) => (
                  <div key={l} className="contents">
                    <div className="w-6 text-right pr-1 text-[#768091] self-center">{l}</div>
                    {FLAG_DIGITS.map((d) => {
                      const code = l + d
                      const isDev = activeSkill.dev_items.some((it) => it.code === code)
                      return (
                        <div
                          key={code}
                          className={`h-7 w-9 rounded-md flex items-center justify-center border ${
                            isDev
                              ? 'bg-[#F2ECFE] border-[#C4B5FD] text-[#6D28D9] font-bold'
                              : 'bg-[#FAF9F6] border-[#EFECE5] text-[#CBD5E1]'
                          }`}
                        >
                          {code}
                        </div>
                      )
                    })}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="overflow-x-auto rounded-xl border border-[#E4E0D6]">
            <table className="w-full text-left text-xs tabular-nums">
              <thead className="bg-[#FAF9F6] text-[#768091] border-b border-[#E4E0D6]">
                <tr>
                  <th className="px-4 py-2.5 font-semibold w-40">功能分组</th>
                  <th className="px-4 py-2.5 font-semibold w-20 text-center">题数</th>
                  <th className="px-4 py-2.5 font-semibold">开发题输入样本</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1EFE9]">
                {activeSkill.dev_groups.map((g) => (
                  <tr key={g.group}>
                    <td className="px-4 py-3 font-medium text-[#141A24] align-top">{g.group}</td>
                    <td className="px-4 py-3 text-center font-mono text-[#485366] align-top">{g.values.length}</td>
                    <td className="px-4 py-3 font-mono text-[#141A24]">
                      {activeSkill.key === 'buoy' ? (
                        <div className="space-y-1">
                          {g.values.map((v, i) => (
                            <div key={i} className="rounded bg-[#FAF9F6] px-2 py-0.5 inline-block mr-2">
                              {v}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="flex flex-wrap gap-1.5">
                          {g.values.map((v) => (
                            <span key={v} className="rounded-md bg-[#FAF9F6] border border-[#E4E0D6] px-2 py-0.5">
                              {v}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center gap-2 text-xs text-[#768091]">
            <Lock className="h-3.5 w-3.5" />
            <span>留出题严格隔离，题库浏览器仅展示数量与开发集输入。重复实验沿用同一套 24 道留出题。</span>
          </div>
        </section>
      )}

      {tab === 'table4' && chosenGroup && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
            {table4Models.map((m) => {
              const active = m.id === chosenGroup.id
              return (
                <button
                  type="button"
                  key={m.id}
                  onClick={() => setSelectedModel(m.id)}
                  className={`card-surface p-4 text-left transition-all cursor-pointer ${
                    active ? 'border-[#1B56D8] ring-1 ring-[#1B56D8] bg-[#F8FAFF]' : 'hover:border-[#B8C4D8]'
                  }`}
                >
                  <div className="flex items-center justify-between mb-3">
                    <span className="font-mono text-sm font-bold text-[#141A24]">{m.id}</span>
                    {active && (
                      <span className="rounded-full bg-[#1B56D8] px-2 py-0.5 text-[10px] font-semibold text-white">
                        核算中
                      </span>
                    )}
                  </div>
                  <div className="space-y-2 tabular-nums">
                    <div>
                      <div className="flex justify-between text-[11px] mb-1">
                        <span className="text-[#768091]">NSR 复算 / 原表</span>
                        <span className="font-mono font-semibold text-[#1B56D8]">
                          {m.computed_norm.nsr.toFixed(4)} / {m.published_norm.nsr.toFixed(3)}
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full bg-[#EFECE5] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[#1B56D8]"
                          style={{ width: `${Math.max(0, Math.min(100, m.computed_norm.nsr * 100))}%` }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="flex justify-between text-[11px] mb-1">
                        <span className="text-[#768091]">NU 复算 / 原表</span>
                        <span className="font-mono font-semibold text-[#0D7C66]">
                          {m.computed_norm.nu.toFixed(4)} / {m.published_norm.nu.toFixed(3)}
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full bg-[#EFECE5] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[#0D7C66]"
                          style={{ width: `${Math.max(0, Math.min(100, m.computed_norm.nu * 100))}%` }}
                        />
                      </div>
                    </div>
                  </div>
                </button>
              )
            })}
          </div>

          <section className="card-surface overflow-hidden">
            <div className="border-b border-[#E4E0D6] bg-[#FAF9F6] px-6 py-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-[#141A24]">
                  表 4 · Output 条件下的 5 项留出任务核算（<span className="font-mono text-[#1B56D8]">{chosenGroup.id}</span>）
                </h3>
                <p className="text-xs text-[#768091] mt-0.5">
                  仅复算论文第 10 页公开分项数据，与本地海洋模拟完全独立。每格为 任务成功率 SR / 行为效用 U。
                </p>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="bg-[#FAF9F6]/60 text-[#768091] border-b border-[#E4E0D6]">
                  <tr>
                    <th className="px-6 py-3 font-semibold">留出任务</th>
                    <th className="px-4 py-3 font-semibold">无技能基线 (SR / U)</th>
                    <th className="px-4 py-3 font-semibold text-[#1B56D8]">{chosenGroup.id} (SR / U)</th>
                    <th className="px-6 py-3 font-semibold">原始技能 (SR / U)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1EFE9] font-mono">
                  {data.table4.tasks.map((task) => {
                    const p = task.scores[plainGroup.id]
                    const m = task.scores[chosenGroup.id]
                    const o = task.scores[origGroup.id]
                    return (
                      <tr key={task.name} className="hover:bg-[#FAF9F6]">
                        <td className="px-6 py-3 font-sans font-medium text-[#141A24]">{task.name}</td>
                        <td className="px-4 py-3 text-[#485366]">
                          {p.sr.toFixed(3)} / {p.u.toFixed(3)}
                        </td>
                        <td className="px-4 py-3 font-bold text-[#1B56D8]">
                          {m.sr.toFixed(3)} / {m.u.toFixed(3)}
                        </td>
                        <td className="px-6 py-3 text-[#0D7C66] font-medium">
                          {o.sr.toFixed(3)} / {o.u.toFixed(3)}
                        </td>
                      </tr>
                    )
                  })}
                  <tr className="bg-[#FAF9F6] font-semibold border-t-2 border-[#E4E0D6]">
                    <td className="px-6 py-3 font-sans text-[#141A24]">宏平均 · 独立复算 (4位)</td>
                    <td className="px-4 py-3 text-[#485366]">
                      {plainGroup.computed_mean.sr.toFixed(4)} / {plainGroup.computed_mean.u.toFixed(4)}
                    </td>
                    <td className="px-4 py-3 text-[#1B56D8]">
                      {chosenGroup.computed_mean.sr.toFixed(4)} / {chosenGroup.computed_mean.u.toFixed(4)}
                    </td>
                    <td className="px-6 py-3 text-[#0D7C66]">
                      {origGroup.computed_mean.sr.toFixed(4)} / {origGroup.computed_mean.u.toFixed(4)}
                    </td>
                  </tr>
                  <tr className="bg-white text-[#768091]">
                    <td className="px-6 py-3 font-sans">宏平均 · 论文原表 (3位)</td>
                    <td className="px-4 py-3">
                      {plainGroup.published_mean.sr.toFixed(3)} / {plainGroup.published_mean.u.toFixed(3)}
                    </td>
                    <td className="px-4 py-3 font-semibold text-[#1B56D8]">
                      {chosenGroup.published_mean.sr.toFixed(3)} / {chosenGroup.published_mean.u.toFixed(3)}
                    </td>
                    <td className="px-6 py-3">
                      {origGroup.published_mean.sr.toFixed(3)} / {origGroup.published_mean.u.toFixed(3)}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div className="border-t border-[#E4E0D6] bg-[#FAF9F6] px-6 py-3 text-[11.5px] text-[#768091]">
              原表分项仅保留三位小数；独立复算保留四位小数用于核对舍入误差（均与原表三位值吻合），不可据此反推未舍入原始分数。
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
