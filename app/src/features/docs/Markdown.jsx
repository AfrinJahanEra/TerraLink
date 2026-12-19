import { memo, useMemo } from 'react'
import { Link } from 'react-router-dom'
import { cn } from '@/shared/utils/cn'
import { ArchitectureMap } from './ArchitectureMap'
import { Changelog } from './Changelog'
import { Diagram } from './Diagram'
import { Flow } from './Flow'
import { Gallery } from './Gallery'
import { LiveBlock } from './LiveBlocks'
import { Pipeline } from './Pipelines'
import { isInternal, parseInline, parseMarkdown } from './parseMarkdown'

function Inline({ pieces }) {
  return pieces.map((piece, index) => {
    if (piece.type === 'text') return piece.text
    if (piece.type === 'bold') return <strong key={index} className="font-semibold text-slate-900"><Inline pieces={piece.children} /></strong>
    if (piece.type === 'italic') return <em key={index}><Inline pieces={piece.children} /></em>
    if (piece.type === 'code') return <code key={index} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[0.85em] text-slate-800">{piece.text}</code>
    const className = 'font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 hover:text-brand-900'
    if (piece.href.startsWith('/')) return <Link key={index} to={piece.href} className={className}><Inline pieces={piece.children} /></Link>
    return (
      <a key={index} href={piece.href} className={className} {...(isInternal(piece.href) ? {} : { target: '_blank', rel: 'noopener noreferrer' })}>
        <Inline pieces={piece.children} />
      </a>
    )
  })
}

/** Drops a full stop or colon at the very end of a bold lead-in ("**Free satellite data.**" reads as a title without it). */
function withoutEndMark(pieces) {
  const last = pieces[pieces.length - 1]
  if (last?.type !== 'text') return pieces
  const text = last.text.replace(/\s*[.:]\s*$/, '')
  return text ? [...pieces.slice(0, -1), { ...last, text }] : pieces.slice(0, -1)
}

/** "uploads are checked" → "Uploads are checked"; a word with capitals of its own ("iPhone") is left alone. */
function capitalised(text) {
  return /^[a-z]+\b/.test(text) ? text.charAt(0).toUpperCase() + text.slice(1) : text
}

/**
 * A list item that starts with bold text, read as a title and the words after it. Only when the bold part ends a sentence
 * ("**Bangla first.** The app...") is it a title of its own; "**Spreadsheets** are free..." stays one sentence.
 */
function leadIn(item) {
  const [first, ...rest] = item
  if (first?.type !== 'bold') return null
  const boldText = first.children.map((piece) => piece.text ?? '').join('')
  const next = rest[0]?.type === 'text' ? rest[0].text : ''
  if (/[.:]\s*$/.test(boldText) || /^\s*[.:]\s/.test(next) || !rest.length) {
    const body = next ? [{ type: 'text', text: capitalised(next.replace(/^\s*[.:]?\s*/, '')) }, ...rest.slice(1)].filter((piece) => piece.type !== 'text' || piece.text) : rest
    return { title: withoutEndMark(first.children), body }
  }
  return { title: null, body: item }
}

/**
 * A list where every item starts with bold text: two columns, a thin line over each item, the bold part as its title and the
 * words after it underneath. A numbered list shows its step numbers. When any item is written as one sentence, every item
 * stays one sentence, so the list reads the same all the way down.
 */
function LeadList({ items, ordered }) {
  const parsed = items.map(leadIn)
  const leads = parsed.every((lead) => lead?.title) ? parsed : items.map((item) => ({ title: null, body: item }))
  const Tag = ordered ? 'ol' : 'ul'
  return (
    <Tag className={cn('grid gap-x-10 gap-y-5 sm:grid-cols-2', items.length === 3 && !ordered && 'xl:grid-cols-3')}>
      {leads.map((lead, i) => {
        const marker = ordered
          ? <span className="w-6 shrink-0 text-sm font-semibold tabular-nums text-brand-700">{String(i + 1).padStart(2, '0')}</span>
          : <span aria-hidden="true" className="mt-[9px] size-1.5 shrink-0 rounded-full bg-brand-600" />
        return (
          <li key={i} className="flex gap-2.5 border-t border-slate-200 pt-3 print:break-inside-avoid">
            {marker}
            <div className="min-w-0">
              {lead.title && <p className="text-[15px] font-semibold leading-6 text-slate-900"><Inline pieces={lead.title} /></p>}
              {lead.body.length > 0 && <p className={cn('text-sm leading-6 text-slate-600', lead.title && 'mt-0.5')}><Inline pieces={lead.body} /></p>}
            </div>
          </li>
        )
      })}
    </Tag>
  )
}

/** Big numbers from a ```figures block. */
function Figures({ items }) {
  return (
    <dl className={cn('grid gap-x-10 gap-y-5 sm:grid-cols-2', items.length === 3 && 'lg:grid-cols-3', items.length >= 4 && 'xl:grid-cols-4')}>
      {items.map((figure, i) => (
        <div key={i} className="flex flex-col-reverse justify-end print:break-inside-avoid">
          <dt className="mt-1.5 text-[13px] leading-5 text-slate-600"><Inline pieces={parseInline(figure.label)} /></dt>
          <dd className="text-[28px] font-bold leading-9 tracking-tight tabular-nums text-slate-900"><Inline pieces={parseInline(figure.value)} /></dd>
        </div>
      ))}
    </dl>
  )
}

/** A one-colour bar chart from a ```bars block. Every bar carries its value as text, so the bars themselves are decoration. */
function Bars({ caption, bars }) {
  const max = Math.max(...bars.map((bar) => bar.value)) || 1
  return (
    <figure className="print:break-inside-avoid">
      {caption && <figcaption className="mb-4 text-sm font-semibold text-slate-900">{caption}</figcaption>}
      <ul className="space-y-2.5">
        {bars.map((bar, i) => (
          <li key={i} title={`${bar.label}: ${bar.text}`} className="grid gap-x-4 gap-y-1 text-[13px] leading-5 sm:grid-cols-[10rem_minmax(0,1fr)] sm:items-center">
            <span className="font-medium text-slate-700">{bar.label}</span>
            <span className="flex min-w-0 items-center gap-2.5">
              <span aria-hidden="true" className="h-3 shrink-0 rounded-r-[4px] bg-brand-600" style={{ width: `max(4px, calc((100% - 8rem) * ${bar.value / max}))` }} />
              <span className="tabular-nums text-slate-700">{bar.text}</span>
            </span>
          </li>
        ))}
      </ul>
    </figure>
  )
}

/** A quote: "> **The gap:** ..." becomes a callout with its own label. */
function Callout({ pieces }) {
  const lead = leadIn(pieces)
  const label = lead?.title
  const body = label ? lead.body : pieces
  return (
    <blockquote className="border-l-2 border-slate-300 pl-4">
      {label && <p className="text-xs font-semibold uppercase tracking-wider text-slate-500"><Inline pieces={label} /></p>}
      <p className={cn('text-base font-medium leading-7 text-slate-900', label && 'mt-1')}><Inline pieces={body} /></p>
    </blockquote>
  )
}

function Table({ block }) {
  return (
    <div className="overflow-x-auto print:overflow-visible">
      <table className="w-full min-w-[28rem] border-collapse border border-slate-300 text-left text-sm">
        <thead className="bg-slate-50">
          <tr>{block.header.map((cell, i) => <th key={i} scope="col" className="border border-slate-300 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-600"><Inline pieces={cell} /></th>)}</tr>
        </thead>
        <tbody>
          {block.rows.map((row, r) => (
            <tr key={r}>
              {row.map((cell, c) => <td key={c} className={cn('border border-slate-300 px-3 py-2.5 align-top leading-6', c === 0 ? 'font-medium text-slate-900' : 'text-slate-700')}><Inline pieces={cell} /></td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Block({ block, context }) {
  switch (block.type) {
    case 'heading': {
      const Tag = block.level === 3 ? 'h3' : 'h4'
      return <Tag className={cn('font-bold text-slate-900 first:mt-0', block.level === 3 ? 'mt-9 text-lg' : 'mt-6 text-base')}><Inline pieces={block.children} /></Tag>
    }
    case 'paragraph':
      return <p className="text-[15px] leading-7 text-slate-700"><Inline pieces={block.children} /></p>
    case 'ul':
    case 'ol':
      if (block.items.length >= 2 && block.items.every((item) => item[0]?.type === 'bold')) return <LeadList items={block.items} ordered={block.type === 'ol'} />
      return block.type === 'ul'
        ? <ul className="list-disc space-y-1.5 pl-5 text-[15px] leading-7 text-slate-700 marker:text-slate-400">{block.items.map((item, i) => <li key={i}><Inline pieces={item} /></li>)}</ul>
        : <ol className="list-decimal space-y-1.5 pl-5 text-[15px] leading-7 text-slate-700 marker:font-semibold marker:text-slate-500">{block.items.map((item, i) => <li key={i}><Inline pieces={item} /></li>)}</ol>
    case 'quote':
      return <Callout pieces={block.children} />
    case 'rule':
      return <hr className="border-slate-200" />
    case 'code':
      return <pre className="overflow-x-auto rounded-xl bg-slate-900 p-4 text-[13px] leading-6 text-slate-100"><code>{block.text}</code></pre>
    case 'table':
      return <Table block={block} />
    case 'figures':
      return <Figures items={block.items} />
    case 'bars':
      return <Bars caption={block.caption} bars={block.bars} />
    case 'gallery':
      return <Gallery items={block.items} />
    case 'architecture':
      return <ArchitectureMap map={block.map} status={context.status} live={context.live} />
    case 'flow':
      return <Flow flow={block.flow} />
    case 'diagram':
      return <Diagram rows={block.rows} />
    case 'live':
      return <LiveBlock kind={block.kind} {...context} />
    case 'pipeline':
      return <Pipeline kind={block.kind} />
    case 'changelog':
      return <Changelog />
    default:
      return null
  }
}

/** Draws a section's Markdown. `context` carries the live numbers and the team for the special blocks. */
export const Markdown = memo(function Markdown({ text, live, team, apiUrl, status }) {
  const blocks = useMemo(() => parseMarkdown(text), [text])
  const context = { live, team, apiUrl, status }
  return (
    <div className="space-y-5">
      {blocks.map((block, index) => <Block key={index} block={block} context={context} />)}
    </div>
  )
})
