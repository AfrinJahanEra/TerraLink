import { memo, useMemo } from 'react'
import { Link } from 'react-router-dom'
import { Diagram } from './Diagram'
import { LiveBlock } from './LiveBlocks'
import { isInternal, parseMarkdown } from './parseMarkdown'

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

function Block({ block, context }) {
  switch (block.type) {
    case 'heading': {
      const Tag = block.level === 3 ? 'h3' : 'h4'
      return <Tag className="mt-7 text-base font-bold text-slate-900 first:mt-0"><Inline pieces={block.children} /></Tag>
    }
    case 'paragraph':
      return <p className="text-[15px] leading-7 text-slate-700"><Inline pieces={block.children} /></p>
    case 'ul':
      return <ul className="list-disc space-y-1.5 pl-5 text-[15px] leading-7 text-slate-700 marker:text-brand-500">{block.items.map((item, i) => <li key={i}><Inline pieces={item} /></li>)}</ul>
    case 'ol':
      return <ol className="list-decimal space-y-1.5 pl-5 text-[15px] leading-7 text-slate-700 marker:font-semibold marker:text-brand-600">{block.items.map((item, i) => <li key={i}><Inline pieces={item} /></li>)}</ol>
    case 'quote':
      return <blockquote className="rounded-r-xl border-l-4 border-brand-400 bg-brand-50 px-4 py-3 text-[15px] leading-7 text-slate-700"><Inline pieces={block.children} /></blockquote>
    case 'rule':
      return <hr className="border-slate-200" />
    case 'code':
      return <pre className="overflow-x-auto rounded-xl bg-slate-900 p-4 text-[13px] leading-6 text-slate-100"><code>{block.text}</code></pre>
    case 'table':
      return (
        <div className="overflow-x-auto rounded-xl border border-slate-200 print:overflow-visible">
          <table className="w-full min-w-[28rem] border-collapse text-left text-sm">
            <thead className="bg-slate-50">
              <tr>{block.header.map((cell, i) => <th key={i} scope="col" className="px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-500"><Inline pieces={cell} /></th>)}</tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                <tr key={r} className="border-t border-slate-100">
                  {row.map((cell, c) => <td key={c} className="px-3 py-2.5 align-top leading-6 text-slate-700"><Inline pieces={cell} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    case 'diagram':
      return <Diagram rows={block.rows} />
    case 'live':
      return <LiveBlock kind={block.kind} {...context} />
    default:
      return null
  }
}

/** Draws a section's Markdown. `context` carries the live numbers and the team for the special blocks. */
export const Markdown = memo(function Markdown({ text, live, team, apiUrl }) {
  const blocks = useMemo(() => parseMarkdown(text), [text])
  const context = { live, team, apiUrl }
  return (
    <div className="space-y-4">
      {blocks.map((block, index) => <Block key={index} block={block} context={context} />)}
    </div>
  )
})
