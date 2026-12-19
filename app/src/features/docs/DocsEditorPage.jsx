import { ArrowDown, ArrowUp, Eye, EyeOff, ExternalLink, LoaderCircle, Plus, Trash2, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge } from '@/shared/components/Badge'
import { Button } from '@/shared/components/Button'
import { api, API_URL } from '@/shared/services/api'
import { cn } from '@/shared/utils/cn'
import { useAction, useLoad } from '@/features/volunteer/useLoad'
import { describeState, fromDateTimeLocal, groupSections, initialsOf, photoUrl, toDateTimeLocal, windowProblem } from './docsModel'
import { Markdown } from './Markdown'

const card = 'rounded-2xl border border-slate-200 bg-white shadow-card'
const field = 'h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-base text-slate-800 outline-none placeholder:text-slate-400 focus:border-brand-400 sm:text-sm'
const label = 'mb-1 block text-xs font-semibold text-slate-600'
const STATE_TONE = { open: 'brandDeep', off: 'rose', not_yet: 'amber', ended: 'slate' }
const STATE_LABEL = { open: 'Open', off: 'Off', not_yet: 'Scheduled', ended: 'Closed' }

function Problem({ error }) {
  return error ? <p role="alert" className="text-xs font-medium text-rose-600">{error.message}</p> : null
}

// --- on or off, and when ------------------------------------------------------------------------------------------

function Visibility({ settings, onSaved }) {
  const [enabled, setEnabled] = useState(settings.enabled)
  const [from, setFrom] = useState(toDateTimeLocal(settings.visible_from))
  const [until, setUntil] = useState(toDateTimeLocal(settings.visible_until))
  const [saved, setSaved] = useState(false)
  const action = useAction()
  const problem = windowProblem(from, until)
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone

  async function save() {
    setSaved(false)
    const result = await action.run(() => api.put('/admin/docs/settings', { enabled, visible_from: fromDateTimeLocal(from), visible_until: fromDateTimeLocal(until) }))
    if (result && result !== true) { onSaved(result); setSaved(true) }
  }

  return (
    <section className={cn(card, 'p-5')} aria-labelledby="visibility-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="visibility-title" className="text-base font-bold text-slate-900">Who can see the page</h2>
          <p className="mt-1 text-sm text-slate-500">{describeState(settings)}</p>
        </div>
        <Badge tone={STATE_TONE[settings.state]}>{STATE_LABEL[settings.state]}</Badge>
      </div>

      <div className="mt-4 flex items-center gap-3">
        <button type="button" role="switch" aria-checked={enabled} aria-label="The documentation page is on" onClick={() => setEnabled((value) => !value)} className={cn('relative h-6 w-11 shrink-0 rounded-full transition', enabled ? 'bg-brand-700' : 'bg-slate-300')}>
          <span aria-hidden="true" className={cn('absolute left-0.5 top-0.5 size-5 rounded-full bg-white shadow transition-transform', enabled && 'translate-x-5')} />
        </button>
        <span className="text-sm font-semibold text-slate-800">{enabled ? 'On' : 'Off'}</span>
        <span className="text-xs text-slate-500">{enabled ? 'Anyone with the link can read it, inside the dates below.' : 'Nobody can open it, not even signed-in staff.'}</span>
      </div>

      <fieldset className="mt-4 grid gap-3 sm:grid-cols-2" disabled={!enabled}>
        <legend className="sr-only">Visible between</legend>
        <div>
          <label htmlFor="docs-from" className={label}>Visible from <span className="font-normal text-slate-400">(optional)</span></label>
          <div className="flex gap-2"><input id="docs-from" type="datetime-local" value={from} onChange={(event) => setFrom(event.target.value)} className={field} />{from && <Button type="button" variant="ghost" className="min-h-10 px-3" onClick={() => setFrom('')}>Clear</Button>}</div>
        </div>
        <div>
          <label htmlFor="docs-until" className={label}>Visible until <span className="font-normal text-slate-400">(optional)</span></label>
          <div className="flex gap-2"><input id="docs-until" type="datetime-local" value={until} onChange={(event) => setUntil(event.target.value)} className={field} />{until && <Button type="button" variant="ghost" className="min-h-10 px-3" onClick={() => setUntil('')}>Clear</Button>}</div>
        </div>
      </fieldset>
      <p className="mt-2 text-xs text-slate-500">Dates use this device's time zone ({zone}). Leave both empty to keep it open until you switch it off.</p>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button type="button" onClick={save} disabled={action.busy || Boolean(problem)}>{action.busy && <LoaderCircle size={15} className="animate-spin" aria-hidden="true" />}Save</Button>
        <Button as={Link} to="/docs" target="_blank" rel="noopener noreferrer" variant="secondary">Open the public page<ExternalLink size={14} aria-hidden="true" /></Button>
        {saved && !action.error && <span role="status" className="text-sm font-medium text-brand-700">Saved. It is in effect now.</span>}
      </div>
      {problem && <p role="alert" className="mt-2 text-xs font-medium text-rose-600">{problem}</p>}
      <Problem error={action.error} />
    </section>
  )
}

// --- the written sections -----------------------------------------------------------------------------------------

function FormatHelp() {
  const code = 'rounded bg-slate-100 px-1 py-0.5 font-mono text-[12px]'
  return (
    <details className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-600">
      <summary className="cursor-pointer font-semibold text-slate-700">How to write a section</summary>
      <div className="mt-3 space-y-2 leading-6">
        <p>Sections are written in Markdown: <code className={code}>## Heading</code>, <code className={code}>**bold**</code>, <code className={code}>*italic*</code>, <code className={code}>[link](https://…)</code>, <code className={code}>- bullet</code>, <code className={code}>1. step</code>, <code className={code}>&gt; quote</code> and tables with <code className={code}>| a | b |</code>.</p>
        <p><strong>Diagram.</strong> One line is one row of boxes. <code className={code}>-&gt;</code> draws an arrow, a line with only <code className={code}>|</code> draws an arrow down, and text in brackets is a smaller second line:</p>
        <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-[12px] leading-5 text-slate-100">{'```diagram\nBrowser (React) -> API (FastAPI) -> Database (Postgres)\n|\nAPI (FastAPI) -> Models (ONNX)\n```'}</pre>
        <p><strong>Flow.</strong> A process in lanes (who) and numbered steps (when). <code className={code}>step id[Title (detail)]</code> places a box: <code className={code}>[..]</code> a step, <code className={code}>{'{..}'}</code> a decision, <code className={code}>[[..]]</code> done by TerraLink, <code className={code}>([..])</code> a side path. <code className={code}>a --&gt; b</code> is an arrow, <code className={code}>a -.-&gt; b</code> a dashed one, and <code className={code}>|Yes|</code> labels it:</p>
        <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-[12px] leading-5 text-slate-100">{'```flow\ncolumns Report | Review | Decide\nlane Resident\n  1 report[Report a problem (photo + pin)]\nlane Manager\n  2 review[Review evidence]\n  3 ok{Confirmed?}\nreport --> review\nreview --> ok\n```'}</pre>
        <p><strong>Big numbers and bar charts.</strong> In a <code className={code}>```figures</code> block each line is <code className={code}>value | what it is</code>. In a <code className={code}>```bars</code> block each line is <code className={code}>label | value</code>, and a first line starting with <code className={code}>#</code> is the chart&apos;s title:</p>
        <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-[12px] leading-5 text-slate-100">{'```figures\n11,316 km² | of water lost since 1984\n```\n```bars\n# Water lost since 1984 (km²)\nSunamganj | 892 km²\nDhaka | 402 km²\n```'}</pre>
        <p>A list where every item starts with <code className={code}>**bold**</code> is drawn as cards, and a quote that starts with <code className={code}>**Label:**</code> as a highlighted box.</p>
        <p><strong>Screenshots.</strong> In a <code className={code}>```gallery</code> block each line is <code className={code}>image | caption</code>; the image is a path on this site (the screens are in <code className={code}>/docs/screens/</code>) or an https address.</p>
        <p><strong>Architecture map.</strong> In an <code className={code}>```architecture</code> block, <code className={code}>layer Name</code> starts a column and each part is <code className={code}>id | name | what it does</code>, then optionally a section link, <code className={code}>status=api</code> (a live check: web, atlas, sat, imagery, api) and <code className={code}>endpoints=all</code>. <code className={code}>link a -&gt; b | what passes</code> connects two parts:</p>
        <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-[12px] leading-5 text-slate-100">{'```architecture\nlayer Browser\n  web | Web app | React on Vercel | #tech-stack | status=web\nlayer Server\n  api | API | FastAPI, the only writer | #api | status=api | endpoints=all\nlink web -> api | calls it with the token\n```'}</pre>
        <p><strong>Saved blocks</strong> draw facts saved from the code, with their date: <code className={code}>```changelog</code> (every merged pull request), <code className={code}>```pipeline:waste</code> (the photo check on sample photos) and <code className={code}>```pipeline:satellite</code> (the satellite results on two lakes). Each is an empty block: the opening line, then <code className={code}>```</code>.</p>
        <p><strong>Live blocks</strong> are filled from the running system each time the page opens. Put one on its own lines: <code className={code}>```live:stats</code>, <code className={code}>```live:activity</code> (weekly charts), <code className={code}>```live:features</code>, <code className={code}>```live:models</code>, <code className={code}>```live:api</code>, <code className={code}>```live:team</code> or <code className={code}>```live:status</code> (services checked from the reader&apos;s browser), then a closing <code className={code}>```</code>. With no server, the counts and charts come from the demo workspace and the rest from the saved snapshot.</p>
        <p>A change is saved as a <strong>draft</strong> first. The public page only changes when you press <strong>Publish</strong>.</p>
      </div>
    </details>
  )
}

function SectionEditor({ section, live, team, onChanged }) {
  const [title, setTitle] = useState(section.title)
  const [text, setText] = useState(section.draft_body ?? section.body)
  const [preview, setPreview] = useState(false)
  const [sure, setSure] = useState(false)
  const [done, setDone] = useState('')
  const action = useAction()
  const dirty = title.trim() !== section.title || text !== (section.draft_body ?? section.body)
  const unpublished = dirty || section.has_draft || !section.published_at

  const save = () => api.patch(`/admin/docs/sections/${section.id}`, { title: title.trim(), draft_body: text })
  async function run(message, work, after) {
    setDone('')
    const result = await action.run(work)
    if (result) {
      if (after && result !== true) after(result)
      setDone(message)
      await onChanged()
    }
  }

  return (
    <div className="space-y-3 border-t border-slate-100 bg-slate-50/60 px-4 py-4">
      <div>
        <label htmlFor={`title-${section.id}`} className={label}>Title</label>
        <input id={`title-${section.id}`} value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} className={field} />
      </div>
      <div>
        <div className="mb-1 flex items-center justify-between">
          <label htmlFor={`body-${section.id}`} className="text-xs font-semibold text-slate-600">Text <span className="font-normal text-slate-400">(Markdown)</span></label>
          <button type="button" onClick={() => setPreview((value) => !value)} className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:text-brand-900">{preview ? <EyeOff size={13} aria-hidden="true" /> : <Eye size={13} aria-hidden="true" />}{preview ? 'Back to editing' : 'Preview'}</button>
        </div>
        {preview ? (
          <div className="max-h-[32rem] overflow-y-auto rounded-xl border border-slate-200 bg-white p-4"><Markdown text={text} live={live} team={team} apiUrl={API_URL} /></div>
        ) : (
          <textarea id={`body-${section.id}`} value={text} onChange={(event) => setText(event.target.value)} rows={14} spellCheck className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 font-mono text-[13px] leading-5 text-slate-800 outline-none focus:border-brand-400" />
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="secondary" disabled={action.busy || !dirty || !title.trim()} onClick={() => run('Draft saved. The public page has not changed.', save)}>Save draft</Button>
        <Button type="button" disabled={action.busy || !unpublished || !title.trim()} onClick={() => run('Published. The public page shows it now.', async () => { if (dirty) await save(); return api.post(`/admin/docs/sections/${section.id}/publish`) })}>{action.busy && <LoaderCircle size={15} className="animate-spin" aria-hidden="true" />}Publish</Button>
        {section.has_draft && !dirty && <Button type="button" variant="ghost" disabled={action.busy} onClick={() => run('Draft thrown away.', () => api.post(`/admin/docs/sections/${section.id}/discard`), (kept) => { setTitle(kept.title); setText(kept.body) })}>Discard draft</Button>}
        <span className="flex-1" />
        {sure ? (
          <span className="flex items-center gap-2 text-xs">
            <span className="font-medium text-rose-700">Delete for good?</span>
            <Button type="button" variant="secondary" className="min-h-9 text-rose-700" disabled={action.busy} onClick={() => run('', () => api.request('DELETE', `/admin/docs/sections/${section.id}`))}>Yes, delete</Button>
            <Button type="button" variant="ghost" className="min-h-9" onClick={() => setSure(false)}>Keep it</Button>
          </span>
        ) : (
          <Button type="button" variant="ghost" className="text-slate-500 hover:text-rose-700" onClick={() => setSure(true)}><Trash2 size={15} aria-hidden="true" />Delete</Button>
        )}
      </div>
      {done && !action.error && <p role="status" className="text-xs font-medium text-brand-700">{done}</p>}
      <Problem error={action.error} />
    </div>
  )
}

function SectionRow({ section, number, first, last, open, onOpen, onMove, onToggle, busy, live, team, onChanged }) {
  return (
    <li className="bg-white">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
        <span className="flex shrink-0 flex-col">
          <button type="button" aria-label={`Move “${section.title}” up`} disabled={first || busy} onClick={() => onMove('up')} className="grid size-6 place-items-center rounded text-slate-400 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-30"><ArrowUp size={14} /></button>
          <button type="button" aria-label={`Move “${section.title}” down`} disabled={last || busy} onClick={() => onMove('down')} className="grid size-6 place-items-center rounded text-slate-400 hover:bg-slate-100 hover:text-slate-800 disabled:opacity-30"><ArrowDown size={14} /></button>
        </span>
        <span className="w-6 shrink-0 text-right text-xs tabular-nums text-slate-400">{number}</span>
        <button type="button" onClick={onOpen} aria-expanded={open} className="min-w-0 flex-1 text-left">
          <span className="block truncate text-sm font-semibold text-slate-900">{section.title}</span>
          <span className="block truncate font-mono text-[11px] text-slate-400">/docs#{section.id}</span>
        </button>
        <span className="flex flex-wrap items-center gap-1.5">
          {!section.published_at && <Badge tone="amber">Not published</Badge>}
          {section.has_draft && <Badge tone="sky">Draft saved</Badge>}
          {!section.visible && <Badge tone="slate">Hidden</Badge>}
          <Button type="button" variant="ghost" className="min-h-8 px-2.5" disabled={busy} aria-pressed={section.visible} onClick={onToggle}>{section.visible ? <Eye size={15} aria-hidden="true" /> : <EyeOff size={15} aria-hidden="true" />}<span className="sr-only">{section.visible ? 'Hide from the page' : 'Show on the page'}</span></Button>
          <Button type="button" variant="secondary" className="min-h-8 px-3" onClick={onOpen}>{open ? 'Close' : 'Edit'}</Button>
        </span>
      </div>
      {open && <SectionEditor key={section.id} section={section} live={live} team={team} onChanged={onChanged} />}
    </li>
  )
}

function AddSection({ onAdded }) {
  const [title, setTitle] = useState('')
  const [group, setGroup] = useState('pitch')
  const action = useAction()
  async function submit(event) {
    event.preventDefault()
    const made = await action.run(() => api.post('/admin/docs/sections', { title: title.trim(), group }))
    if (made && made !== true) { setTitle(''); onAdded(made) }
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-slate-100 px-4 py-4">
      <div className="min-w-[12rem] flex-1">
        <label htmlFor="new-section" className={label}>New section</label>
        <input id="new-section" value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} placeholder="For example: Partners" className={field} />
      </div>
      <div>
        <label htmlFor="new-group" className={label}>Goes in</label>
        <select id="new-group" value={group} onChange={(event) => setGroup(event.target.value)} className={cn(field, 'w-44')}>
          <option value="pitch">Pitch deck</option>
          <option value="technical">Technical documentation</option>
        </select>
      </div>
      <Button type="submit" disabled={action.busy || !title.trim()}><Plus size={15} aria-hidden="true" />Add section</Button>
      <Problem error={action.error} />
    </form>
  )
}

function SectionsPanel({ editor }) {
  const { sections, live, team } = editor.data
  const [open, setOpen] = useState('')
  const move = useAction()
  const toggle = useAction()
  const groups = groupSections(sections)

  async function reorder(section, direction) {
    const moved = await move.run(() => api.post(`/admin/docs/sections/${section.id}/move`, { direction }))
    if (moved && moved !== true) editor.setData({ ...editor.data, sections: moved })
  }
  async function flip(section) {
    const changed = await toggle.run(() => api.patch(`/admin/docs/sections/${section.id}`, { visible: !section.visible }))
    if (changed) await editor.reload()
  }

  return (
    <section className={card} aria-labelledby="sections-title">
      <div className="px-5 pt-5">
        <h2 id="sections-title" className="text-base font-bold text-slate-900">Sections</h2>
        <p className="mt-1 text-sm text-slate-500">Edit the text, change the order, or hide a section. Edits are drafts until you publish them.</p>
        <div className="mt-3"><FormatHelp /></div>
      </div>
      {groups.map((group) => (
        <div key={group.id} className="mt-4">
          <h3 className="px-5 pb-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">{group.label}</h3>
          <ul className="divide-y divide-slate-100 border-y border-slate-100">
            {group.sections.map((section, index) => (
              <SectionRow
                key={section.id}
                section={section}
                number={String(index + 1).padStart(2, '0')}
                first={index === 0}
                last={index === group.sections.length - 1}
                open={open === section.id}
                onOpen={() => setOpen(open === section.id ? '' : section.id)}
                onMove={(direction) => reorder(section, direction)}
                onToggle={() => flip(section)}
                busy={move.busy || toggle.busy}
                live={live}
                team={team}
                onChanged={async () => { await editor.reload() }}
              />
            ))}
          </ul>
        </div>
      ))}
      <AddSection onAdded={async (made) => { await editor.reload(); setOpen(made.id) }} />
      <div className="px-5 pb-4"><Problem error={move.error ?? toggle.error} /></div>
    </section>
  )
}

// --- the team -----------------------------------------------------------------------------------------------------

function Thumb({ person }) {
  const [failed, setFailed] = useState(false)
  const src = photoUrl(API_URL, person)
  return (
    <span className="grid size-16 shrink-0 place-items-center overflow-hidden rounded-xl bg-brand-100 text-lg font-bold text-brand-800">
      {src && !failed ? <img src={src} alt="" width={64} height={64} onError={() => setFailed(true)} className="size-full object-cover" /> : initialsOf(person.name)}
    </span>
  )
}

function PersonRow({ person, onChanged }) {
  const [form, setForm] = useState({ name: person.name, role: person.role, email: person.email })
  const [sure, setSure] = useState(false)
  const file = useRef(null)
  const action = useAction()
  const dirty = form.name !== person.name || form.role !== person.role || form.email !== person.email
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }))

  async function save() { if (await action.run(() => api.patch(`/admin/docs/team/${person.id}`, form))) await onChanged() }
  async function upload(event) {
    const chosen = event.target.files?.[0]
    event.target.value = ''
    if (chosen && (await action.run(() => api.upload(`/admin/docs/team/${person.id}/photo`, 'file', chosen)))) await onChanged()
  }
  async function remove() { if (await action.run(() => api.request('DELETE', `/admin/docs/team/${person.id}`))) await onChanged() }

  return (
    <li className="flex flex-wrap gap-4 px-4 py-4">
      <div className="flex flex-col items-center gap-2">
        <Thumb person={person} />
        <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={upload} aria-label={`Photo of ${person.name}`} />
        <Button type="button" variant="secondary" className="min-h-8 px-2.5 text-xs" disabled={action.busy} onClick={() => file.current?.click()}><Upload size={13} aria-hidden="true" />{person.photo_version ? 'Change' : 'Add photo'}</Button>
      </div>
      <div className="grid min-w-[16rem] flex-1 gap-2 sm:grid-cols-3">
        <div><label htmlFor={`n-${person.id}`} className={label}>Name</label><input id={`n-${person.id}`} value={form.name} onChange={set('name')} maxLength={80} className={field} /></div>
        <div><label htmlFor={`r-${person.id}`} className={label}>Role</label><input id={`r-${person.id}`} value={form.role} onChange={set('role')} maxLength={80} className={field} /></div>
        <div><label htmlFor={`e-${person.id}`} className={label}>Email (shown publicly)</label><input id={`e-${person.id}`} type="email" value={form.email} onChange={set('email')} maxLength={200} className={field} /></div>
        <div className="flex flex-wrap items-center gap-2 sm:col-span-3">
          <Button type="button" disabled={action.busy || !dirty} onClick={save}>Save</Button>
          {sure ? (
            <span className="flex items-center gap-2 text-xs"><span className="font-medium text-rose-700">Remove from the page?</span><Button type="button" variant="secondary" className="min-h-9 text-rose-700" disabled={action.busy} onClick={remove}>Yes, remove</Button><Button type="button" variant="ghost" className="min-h-9" onClick={() => setSure(false)}>Keep</Button></span>
          ) : (
            <Button type="button" variant="ghost" className="text-slate-500 hover:text-rose-700" onClick={() => setSure(true)}><Trash2 size={15} aria-hidden="true" />Remove</Button>
          )}
          <Problem error={action.error} />
        </div>
      </div>
    </li>
  )
}

function AddPerson({ onAdded }) {
  const [form, setForm] = useState({ name: '', role: '', email: '' })
  const [photo, setPhoto] = useState(null)
  const input = useRef(null)
  const action = useAction()
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }))

  async function submit(event) {
    event.preventDefault()
    const blank = () => { setForm({ name: '', role: '', email: '' }); setPhoto(null) }
    const added = await action.run(async () => {
      const person = await api.post('/admin/docs/team', form)
      if (photo) {
        try {
          await api.upload(`/admin/docs/team/${person.id}/photo`, 'file', photo)
        } catch (error) {
          // The person exists now: show them, and clear the form so a second try does not add them twice.
          blank()
          await onAdded()
          throw new Error(`${person.name} was added, but the photo could not be saved (${error.message}) Add it from their row.`, { cause: error })
        }
      }
      return person
    })
    if (added) { blank(); await onAdded() }
  }

  return (
    <form onSubmit={submit} className="grid gap-2 border-t border-slate-100 px-4 py-4 sm:grid-cols-4">
      <div><label htmlFor="p-name" className={label}>Name</label><input id="p-name" value={form.name} onChange={set('name')} maxLength={80} required className={field} /></div>
      <div><label htmlFor="p-role" className={label}>Role</label><input id="p-role" value={form.role} onChange={set('role')} maxLength={80} required className={field} /></div>
      <div><label htmlFor="p-email" className={label}>Email (shown publicly)</label><input id="p-email" type="email" value={form.email} onChange={set('email')} maxLength={200} required className={field} /></div>
      <div>
        <span className={label}>Photo (optional)</span>
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Photo of the new team member" onChange={(event) => setPhoto(event.target.files?.[0] ?? null)} />
        <Button type="button" variant="secondary" className="w-full" onClick={() => input.current?.click()}><Upload size={14} aria-hidden="true" /><span className="truncate">{photo ? photo.name : 'Choose a photo'}</span></Button>
      </div>
      <div className="flex flex-wrap items-center gap-3 sm:col-span-4">
        <Button type="submit" disabled={action.busy}>{action.busy ? <LoaderCircle size={15} className="animate-spin" aria-hidden="true" /> : <Plus size={15} aria-hidden="true" />}Add to the team</Button>
        <Problem error={action.error} />
      </div>
    </form>
  )
}

function TeamPanel({ editor }) {
  const { team } = editor.data
  return (
    <section className={card} aria-labelledby="team-title">
      <div className="px-5 pt-5">
        <h2 id="team-title" className="text-base font-bold text-slate-900">Team</h2>
        <p className="mt-1 text-sm text-slate-500">The people shown in the Team section. Every photo is cut to the same square, so any picture works. Names, roles and emails are public. {team.length === 0 && 'Until you add someone, the page shows the built-in names without photos.'}</p>
      </div>
      {team.length > 0 && <ul className="mt-3 divide-y divide-slate-100 border-t border-slate-100">{team.map((person) => <PersonRow key={`${person.id}-${person.photo_version}`} person={person} onChanged={() => editor.reload()} />)}</ul>}
      <AddPerson onAdded={() => editor.reload()} />
    </section>
  )
}

/** The admin's editor for the public /docs page: on or off, a schedule, the sections, and the team. */
export function DocsEditorPage() {
  const editor = useLoad(() => api.get('/admin/docs'))
  return (
    <div className="animate-fade-in mx-auto w-full max-w-4xl space-y-4 pb-10">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-950 sm:text-2xl">Docs page</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">The public pitch deck and technical documentation at <Link to="/docs" className="font-semibold text-brand-700 hover:underline">/docs</Link>. Switch it on or off, schedule it, and edit what it says. The numbers on it are read from the running system and cannot be edited.</p>
        </div>
      </header>
      {editor.loading && !editor.data ? (
        <div className="h-48 animate-pulse rounded-2xl bg-slate-100" />
      ) : editor.error && !editor.data ? (
        <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{editor.error} <button type="button" onClick={editor.reload} className="font-semibold underline">Try again</button></p>
      ) : editor.data ? (
        <>
          <Visibility settings={editor.data.settings} onSaved={(settings) => editor.setData({ ...editor.data, settings })} />
          <SectionsPanel editor={editor} />
          <TeamPanel editor={editor} />
        </>
      ) : null}
    </div>
  )
}
