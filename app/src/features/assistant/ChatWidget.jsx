import { ArrowUp, Globe, Lock, MessageCircle, RotateCcw, ShieldX, Sparkles, UserRound, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useApp } from '@/store/useApp'
import { ACCESS, answerQuestion } from '@/features/assistant/engine/assistantEngine'
import { answerMemberQuestion } from '@/features/assistant/engine/memberAnswers'
import { buildSiteBudgetRows } from '@/domain/budget'
import { cn } from '@/shared/utils/cn'
import { Lightbox } from '@/shared/components/Lightbox'
import { PhotoImage } from '@/shared/components/PhotoImage'

const ACCESS_ICON = { confidential: Lock, members: UserRound, personal: UserRound, public: Globe, denied: ShieldX }

/** Questions offered before the first message, so nobody faces an empty box. */
const STARTERS = {
  admin: ['Who can sign in?', 'Who are the field coordinators?', 'Who is deactivated?'],
  manager: ["Give me today's summary", 'What is waiting for approval?', 'Which tasks are overdue?'],
  coordinator: ['What are my tasks?', 'Which tasks are overdue?', 'How much budget do I have left?'],
}

let nextId = 0
const messageId = () => `m-${Date.now()}-${(nextId += 1)}`

function AnswerPhoto({ photo, onOpen }) {
  return (
    <figure className="min-w-0">
      <div className="aspect-[4/3] overflow-hidden rounded-lg border border-slate-200 bg-slate-100">
        {photo.url
          ? <button type="button" onClick={() => onOpen(photo.url)} className="block size-full" aria-label={`Open ${photo.caption}`}><img src={photo.url} alt={photo.caption} className="size-full object-cover" /></button>
          : <PhotoImage photoId={photo.photoId} alt={photo.caption} onClick={onOpen} />}
      </div>
      <figcaption className="mt-1 truncate text-[10.5px] text-slate-500">{photo.caption}</figcaption>
    </figure>
  )
}

function Answer({ answer, last, busy, onAsk, onOpenPhoto }) {
  const Icon = ACCESS_ICON[answer.access] ?? Globe
  return (
    <div className="flex gap-2.5">
      <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-brand-700 text-white"><Sparkles size={11} /></span>
      <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm bg-slate-50 px-3.5 py-2.5">
        <p className="text-[13px] font-semibold leading-5 text-slate-900">{answer.title}</p>
        {answer.lines.map((line) => <p key={line} className="mt-1 text-[13px] leading-5 text-slate-700">{line}</p>)}
        {answer.bullets?.length > 0 && (
          <ul className="mt-1.5 list-disc space-y-0.5 pl-4 marker:text-slate-400">
            {answer.bullets.map((bullet) => <li key={bullet} className="text-[13px] leading-5 text-slate-700">{bullet}</li>)}
          </ul>
        )}
        {answer.table?.columns?.length > 0 && answer.table?.rows?.length > 0 && (
          <div className="mt-2 overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-[11.5px]">
              <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                <tr>
                  {answer.table.columns.map((col) => (
                    <th key={col} scope="col" className="px-2 py-1.5 font-semibold">{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {answer.table.rows.map((row, idx) => (
                  <tr key={idx}>
                    {row.map((cell, cIdx) => (
                      <td key={cIdx} className="px-2 py-1.5">{cell}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {answer.photos?.length > 0 && (
          <div className="mt-2 grid grid-cols-2 gap-2">
            {answer.photos.map((photo) => <AnswerPhoto key={photo.photoId ?? photo.url} photo={photo} onOpen={onOpenPhoto} />)}
          </div>
        )}
        <p className="mt-2 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[10.5px] text-slate-400">
          <span className="inline-flex items-center gap-1 font-medium"><Icon size={11} />{ACCESS[answer.access]?.label}</span>
          {answer.sources.length > 0 && <><span aria-hidden="true">·</span><span>{answer.sources.join(', ')}</span></>}
        </p>
        {last && answer.followUps.length > 0 && (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {answer.followUps.map((question) => <button key={question} type="button" disabled={busy} onClick={() => onAsk(question)} className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11.5px] text-slate-700 transition hover:border-slate-300 disabled:opacity-50">{question}</button>)}
          </div>
        )}
      </div>
    </div>
  )
}

/**
 * "Ask AI" in the bottom-right corner of every workspace page. Answers come from live data within the
 * role's access. The conversation stays while moving between pages.
 */
export function ChatWidget() {
  const { role, can, scope, sites, decisions, siteBudgets, teamMembers, communityReports, expenses } = useApp()
  const isManager = can('budget.view')
  const isAdmin = role.id === 'admin'
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [memory, setMemory] = useState({})
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [lightbox, setLightbox] = useState('')
  const timer = useRef(null)
  const endRef = useRef(null)
  const inputRef = useRef(null)

  // What the engine may read. A coordinator never receives budgets, team data or other people's tasks and expenses.
  const context = useMemo(() => ({
    isManager,
    sites,
    reports: communityReports,
    decisions,
    tasks: scope.tasks,
    expenses: isManager ? expenses : scope.expenses,
    meetings: scope.meetings,
    teamMembers: isManager ? teamMembers : [],
    budgetRows: isManager ? buildSiteBudgetRows(sites, scope.tasks, siteBudgets, expenses) : [],
  }), [communityReports, decisions, expenses, isManager, scope, siteBudgets, sites, teamMembers])

  useEffect(() => () => window.clearTimeout(timer.current), [])
  useEffect(() => { if (open) endRef.current?.scrollIntoView({ block: 'end' }) }, [messages, busy, open])
  useEffect(() => {
    if (!open) return undefined
    inputRef.current?.focus()
    const onKeyDown = (event) => { if (event.key === 'Escape' && !lightbox) setOpen(false) }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, lightbox])

  function ask(question) {
    const text = question.trim()
    if (!text || busy) return
    setMessages((current) => [...current, { id: messageId(), role: 'user', text }])
    setInput('')
    setBusy(true)
    timer.current = window.setTimeout(() => {
      const { answer, memory: next } = isAdmin
        ? { answer: answerMemberQuestion(text, teamMembers), memory }
        : answerQuestion(text, context, memory)
      setMemory(next)
      setMessages((current) => [...current, { id: messageId(), role: 'assistant', answer }])
      setBusy(false)
      inputRef.current?.focus()
    }, 550)
  }

  function reset() {
    window.clearTimeout(timer.current)
    setBusy(false)
    setMessages([])
    setMemory({})
    inputRef.current?.focus()
  }

  const lastAnswer = [...messages].reverse().find((message) => message.role === 'assistant')?.id

  return (
    <>
      {open && (
        <section role="dialog" aria-label="Ask AI" className="fixed inset-0 z-[1100] flex animate-fade-in flex-col bg-white md:inset-auto md:bottom-24 md:right-5 md:h-[min(600px,calc(100svh-8rem))] md:w-[390px] md:overflow-hidden md:rounded-2xl md:border md:border-slate-200 md:shadow-pop">
          <header className="flex items-center gap-3 border-b border-slate-100 px-4 py-3">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-700 text-white"><Sparkles size={15} /></span>
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-semibold text-slate-900">Ask AI</h2>
              <p className="truncate text-[11px] text-slate-500">{isAdmin ? 'Answers about team members' : isManager ? 'Answers from your TerraLink data' : 'Answers about your assigned work'}</p>
            </div>
            {messages.length > 0 && <button type="button" onClick={reset} title="New chat" aria-label="New chat" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"><RotateCcw size={15} /></button>}
            <button type="button" onClick={() => setOpen(false)} aria-label="Close chat" className="grid size-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800"><X size={17} /></button>
          </header>

          <div className="thin-scroll flex-1 space-y-4 overflow-y-auto px-4 py-4" aria-live="polite">
            {messages.length === 0 ? (
              <div className="pt-2">
                <p className="text-[15px] font-semibold text-slate-900">Hi {role.user.name.split(' ')[0]}, what would you like to know?</p>
                <p className="mt-1 text-xs text-slate-500">Ask in English or Bangla. Try one of these:</p>
                <div className="mt-4 flex flex-col items-start gap-2">
                  {(STARTERS[role.id] ?? STARTERS.manager).map((question) => <button key={question} type="button" onClick={() => ask(question)} className="rounded-full border border-slate-200 px-3.5 py-1.5 text-[13px] text-slate-700 transition hover:border-slate-300 hover:bg-slate-50">{question}</button>)}
                </div>
              </div>
            ) : messages.map((message) => (message.role === 'user' ? (
              <div key={message.id} className="flex justify-end"><p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-brand-700 px-3.5 py-2 text-[13px] leading-5 text-white">{message.text}</p></div>
            ) : (
              <Answer key={message.id} answer={message.answer} last={message.id === lastAnswer} busy={busy} onAsk={ask} onOpenPhoto={setLightbox} />
            )))}
            {busy && (
              <div className="flex items-center gap-2.5">
                <span className="grid size-6 place-items-center rounded-full bg-brand-700 text-white"><Sparkles size={11} /></span>
                <div className="flex h-6 items-center gap-1" aria-label="Answering"><span className="assistant-dot size-1.5 rounded-full bg-slate-400" /><span className="assistant-dot size-1.5 rounded-full bg-slate-400" /><span className="assistant-dot size-1.5 rounded-full bg-slate-400" /></div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          <form onSubmit={(event) => { event.preventDefault(); ask(input) }} className="border-t border-slate-100 p-3">
            <div className="flex items-center gap-2 rounded-full border border-slate-200 bg-white py-1 pl-4 pr-1 focus-within:border-slate-400">
              <input ref={inputRef} value={input} onChange={(event) => setInput(event.target.value)} placeholder="Type your question" aria-label="Your question" className="h-9 min-w-0 flex-1 bg-transparent text-[13px] text-slate-800 outline-none placeholder:text-slate-400" />
              <button type="submit" disabled={busy || !input.trim()} aria-label="Send" className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-700 text-white transition hover:bg-brand-800 disabled:bg-slate-200 disabled:text-slate-400"><ArrowUp size={16} /></button>
            </div>
            <p className="mt-1.5 text-center text-[10.5px] text-slate-400">Questions are processed by Google. Check important figures before acting on them.</p>
          </form>
        </section>
      )}

      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-label={open ? 'Close chat' : 'Ask AI'}
        className={cn('fixed bottom-[calc(5rem+env(safe-area-inset-bottom))] right-5 z-[1100] items-center gap-2 rounded-full bg-brand-700 text-sm font-semibold text-white shadow-pop transition hover:bg-brand-800 md:bottom-5', open ? 'hidden size-12 justify-center md:inline-flex' : 'inline-flex h-12 pl-4 pr-5')}
      >
        {open ? <X size={19} /> : <><MessageCircle size={18} />Ask AI</>}
      </button>

      {lightbox && <Lightbox url={lightbox} onClose={() => setLightbox('')} />}
    </>
  )
}
