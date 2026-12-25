import { Check, Copy, LoaderCircle, Play } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/shared/utils/cn'
import { PLACEHOLDER_ORIGIN, canTry, requestExamples } from './apiExamples'

const LANGUAGES = [
  { id: 'curl', label: 'curl' },
  { id: 'javascript', label: 'JavaScript' },
  { id: 'python', label: 'Python' },
]
const WHO = { public: 'Open to anyone, no sign-in.', 'signed in': 'Needs a signed-in staff token.', admin: 'The admin only.' }

function Fields({ title, rows }) {
  if (!rows.length) return null
  return (
    <div>
      <p className="text-xs font-semibold text-slate-500">{title}</p>
      <ul className="mt-1.5 divide-y divide-slate-100 rounded-lg border border-slate-200">
        {rows.map((row) => (
          <li key={row.name} className="flex items-center justify-between gap-3 px-3 py-1.5 text-[13px]">
            <code className="font-mono text-slate-800">{row.name}</code>
            <span className="flex items-center gap-2 text-xs text-slate-500">
              {row.type}
              {row.required ? <span className="rounded bg-amber-50 px-1.5 py-px font-semibold text-amber-800">required</span> : <span className="text-slate-400">optional</span>}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Sends a public GET to the real server and shows what came back. Only offered when the page has a server. */
function TryIt({ url }) {
  const [state, setState] = useState({ status: 'idle' })
  async function send() {
    setState({ status: 'busy' })
    const started = performance.now()
    try {
      const response = await fetch(url, { credentials: 'omit' })
      const text = await response.text()
      let shown = text
      try { shown = JSON.stringify(JSON.parse(text), null, 2) } catch { /* not JSON: show it as it came */ }
      setState({ status: 'done', code: response.status, ms: Math.round(performance.now() - started), text: shown.length > 4000 ? `${shown.slice(0, 4000)}\n…` : shown })
    } catch (error) {
      setState({ status: 'done', code: null, text: error instanceof Error ? error.message : 'The request failed.' })
    }
  }
  return (
    <div className="space-y-2">
      <button type="button" onClick={send} disabled={state.status === 'busy'} className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-brand-700 px-3 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-60">
        {state.status === 'busy' ? <LoaderCircle size={14} className="animate-spin" aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}Send this request
      </button>
      {state.status === 'done' && (
        <div aria-live="polite">
          <p className={cn('text-xs font-semibold', state.code && state.code < 400 ? 'text-emerald-700' : 'text-rose-700')}>{state.code ? `${state.code} in ${state.ms} ms` : 'No answer'}</p>
          <pre className="mt-1 max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 text-[12px] leading-5 text-slate-100"><code>{state.text}</code></pre>
        </div>
      )}
    </div>
  )
}

/**
 * One endpoint opened up: who may call it, what it takes, and how to call it in three languages, copied in one click. With
 * a server behind the page, a public GET can be sent from here.
 */
export function EndpointDetail({ endpoint, apiUrl }) {
  const [language, setLanguage] = useState('curl')
  const [copied, setCopied] = useState(false)
  const examples = requestExamples(endpoint, { apiUrl })
  const code = examples[language]
  const { query, body } = examples.shape

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch { /* the browser refused: nothing to show */ }
  }

  return (
    <div className="mt-2.5 grid gap-4 rounded-xl border border-slate-200 bg-slate-50/60 p-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)] print:hidden">
      <div className="min-w-0 space-y-3">
        <p className="text-[13px] text-slate-700">{WHO[endpoint.access] ?? endpoint.access}{endpoint.access !== 'public' && <> Send it as <code className="rounded bg-slate-100 px-1 font-mono text-[12px]">Authorization: Bearer …</code>.</>}</p>
        <Fields title="In the path" rows={examples.params.map((name) => ({ name, type: 'string', required: true }))} />
        <Fields title="In the query" rows={query} />
        <Fields title={body?.kind === 'form' ? 'Form fields (multipart)' : 'JSON body'} rows={body?.fields ?? []} />
        {!examples.params.length && !query.length && !body?.fields?.length && <p className="text-[13px] text-slate-500">Nothing to send: just call it.</p>}
        {canTry(endpoint, apiUrl) ? <TryIt url={examples.url} /> : endpoint.method === 'GET' && endpoint.access === 'public' && !apiUrl && (
          <p className="text-xs text-slate-500">This build has no TerraLink server, so the request cannot be sent from here.</p>
        )}
      </div>
      <div className="min-w-0 overflow-hidden rounded-lg bg-slate-900">
        <div className="flex items-center justify-between border-b border-white/10 px-2">
          <div role="tablist" aria-label="Language" className="flex">
            {LANGUAGES.map((item) => (
              <button key={item.id} type="button" role="tab" aria-selected={language === item.id} onClick={() => setLanguage(item.id)} className={cn('px-3 py-2 text-xs font-semibold transition', language === item.id ? 'text-white shadow-[inset_0_-2px_0_#5eead4]' : 'text-slate-400 hover:text-slate-200')}>
                {item.label}
              </button>
            ))}
          </div>
          <button type="button" onClick={copy} aria-label="Copy the example" className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-slate-300 hover:bg-white/10 hover:text-white">
            {copied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}{copied ? 'Copied' : 'Copy'}
          </button>
        </div>
        <pre role="tabpanel" className="overflow-x-auto p-3.5 text-[12px] leading-5 text-slate-100"><code>{code}</code></pre>
        {examples.url.startsWith(PLACEHOLDER_ORIGIN) && <p className="border-t border-white/10 px-3.5 py-2 text-[11px] text-slate-400">Put your server&rsquo;s address in place of {PLACEHOLDER_ORIGIN}.</p>}
      </div>
    </div>
  )
}
