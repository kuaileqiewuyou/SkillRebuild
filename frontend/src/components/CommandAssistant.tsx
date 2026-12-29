import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CornerDownLeft, Sparkles, Terminal, X } from 'lucide-react'
import { api } from '../api'
import type { AssistantAction, SkillKey } from '../types'

interface Message {
  id: number
  role: 'user' | 'assistant'
  text: string
  actions?: AssistantAction[]
}

interface Props {
  open: boolean
  onClose: () => void
  currentBatchId: string | null
  defaults: { budget: number; trials: 1 | 3; seed: number }
  onLaunch: (params: { skills: SkillKey[]; budget: number; seed: number; trials: 1 | 3 }) => void
  onNavigate: (action: AssistantAction) => void
}

const SUGGESTIONS = [
  '跑一次潮位分区',
  '跑浮标统计，预算 6，种子 43',
  '三项都跑 3 次',
  '这次错在哪？',
  '恢复率怎么算？',
  '查看最近的实验',
]

export function CommandAssistant({ open, onClose, currentBatchId, defaults, onLaunch, onNavigate }: Props) {
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [focus, setFocus] = useState<[string | null, number | null]>([null, null])
  const [busy, setBusy] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 60)
    }
  }, [open])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages])

  const send = async (raw?: string) => {
    const text = (raw ?? input).trim()
    if (!text || busy) return
    setInput('')
    const id = Date.now()
    setMessages((prev) => [...prev, { id, role: 'user', text }])
    setBusy(true)
    try {
      const res = await api.askAssistant({
        text,
        batch_id: currentBatchId,
        focus,
        defaults,
      })
      if (res.focus) setFocus(res.focus)
      setMessages((prev) => [
        ...prev,
        { id: id + 1, role: 'assistant', text: res.reply, actions: res.actions },
      ])
      if (res.kind === 'run' && res.launch_params) {
        onLaunch(res.launch_params)
        onClose()
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { id: id + 1, role: 'assistant', text: err instanceof Error ? err.message : '请求失败。' },
      ])
    } finally {
      setBusy(false)
    }
  }

  const handleAction = (act: AssistantAction) => {
    if (act.type === 'prompt' && act.text) {
      void send(act.text)
    } else if (act.type === 'launch' && act.params) {
      onLaunch(act.params)
      onClose()
    } else {
      onNavigate(act)
      onClose()
    }
  }

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-[#141A24]/30 backdrop-blur-[2px] animate-fade-in">
      <div className="flex h-full w-full max-w-md flex-col border-l border-[#E4E0D6] bg-[#FAF9F6] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#E4E0D6] bg-white px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#EBF1FE] text-[#1B56D8]">
              <Terminal className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-[#141A24]">实验指令与答卷查询</h2>
              <p className="text-[11px] text-[#768091]">本地规则解析 · 不调用外部模型</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#768091] hover:bg-[#EFECE5] hover:text-[#141A24] cursor-pointer"
            aria-label="关闭指令抽屉"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          {messages.length === 0 && (
            <div className="space-y-4 pt-4">
              <div className="rounded-xl border border-[#E4E0D6] bg-white p-4">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#141A24] mb-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-[#1B56D8]" />
                  用自然中文直接调度实验或追问已有答卷
                </div>
                <p className="text-xs leading-relaxed text-[#485366]">
                  所有指令均通过本地确定性规则（chat_intent / chat_answers）解析。查询仅读取已封存批次，不会重跑实验。
                </p>
              </div>

              <div>
                <div className="text-[11px] font-semibold text-[#768091] mb-2">快捷口令</div>
                <div className="flex flex-wrap gap-1.5">
                  {SUGGESTIONS.map((s) => (
                    <button
                      type="button"
                      key={s}
                      onClick={() => void send(s)}
                      className="rounded-lg border border-[#E4E0D6] bg-white px-2.5 py-1.5 text-xs text-[#485366] hover:border-[#1B56D8]/50 hover:text-[#1B56D8] transition-colors cursor-pointer"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'space-y-2'}>
              {m.role === 'user' ? (
                <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-[#1B56D8] px-3.5 py-2 text-xs leading-relaxed text-white">
                  {m.text}
                </div>
              ) : (
                <div className="rounded-xl border border-[#E4E0D6] bg-white p-3.5 space-y-2.5">
                  <p className="text-xs leading-relaxed text-[#141A24] whitespace-pre-line">{m.text}</p>
                  {m.actions && m.actions.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1 border-t border-[#F1EFE9]">
                      {m.actions.map((act, i) => (
                        <button
                          type="button"
                          key={i}
                          onClick={() => handleAction(act)}
                          className="inline-flex items-center gap-1 rounded-md bg-[#EBF1FE] px-2.5 py-1 text-[11px] font-medium text-[#1B56D8] hover:bg-[#DBEAFE] transition-colors cursor-pointer"
                        >
                          {act.label}
                          <ArrowRight className="h-3 w-3" />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            void send()
          }}
          className="border-t border-[#E4E0D6] bg-white p-3.5"
        >
          <div className="flex items-center gap-2 rounded-xl border border-[#D3CEC2] bg-[#FAF9F6] px-3 py-2 focus-within:border-[#1B56D8] focus-within:bg-white transition-colors">
            <input
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="输入指令，例如「第 2 次旗语错在哪」…"
              className="flex-1 bg-transparent text-xs text-[#141A24] placeholder:text-[#94A3B8] focus:outline-none"
              disabled={busy}
            />
            <button
              type="submit"
              disabled={!input.trim() || busy}
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-[#1B56D8] text-white disabled:bg-[#CBD5E1] cursor-pointer transition-colors"
              aria-label="发送指令"
            >
              <CornerDownLeft className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[10.5px] text-[#768091]">
            <span>Enter 发送 · Esc 关闭</span>
            <span className="font-mono">Ctrl+K</span>
          </div>
        </form>
      </div>
    </div>
  )
}
