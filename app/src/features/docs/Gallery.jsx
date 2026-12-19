import { ChevronLeft, ChevronRight, Maximize2, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { assetUrl } from './docsModel'


/** The screens that ship in /docs/screens/ have a small copy in /docs/screens/thumbs/ for the grid; other images are used whole. */
function thumbUrl(src) {
  return assetUrl(src.startsWith('/docs/screens/') && !src.includes('/thumbs/') ? src.replace('/docs/screens/', '/docs/screens/thumbs/') : src)
}

/** One screenshot at full size over the page, with the caption, and arrows or the keyboard to move through the rest. */
function Viewer({ items, index, onMove, onClose }) {
  const close = useRef(null)
  const item = items[index]
  useEffect(() => {
    const before = document.activeElement
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    close.current?.focus()
    return () => {
      document.body.style.overflow = overflow
      if (before instanceof HTMLElement) before.focus()
    }
  }, [])
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose()
      else if (event.key === 'ArrowRight') onMove(1)
      else if (event.key === 'ArrowLeft') onMove(-1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, onMove])
  const arrow = 'grid size-11 shrink-0 place-items-center rounded-full bg-white/10 text-white transition hover:bg-white/20 disabled:opacity-30'
  return (
    <div role="dialog" aria-modal="true" aria-label={`Screenshot ${index + 1} of ${items.length}: ${item.caption}`} className="fixed inset-0 z-[1000] flex flex-col bg-slate-950/95 print:hidden" onClick={onClose}>
      <div className="flex items-center justify-between px-4 py-3 text-sm text-white/70" onClick={(event) => event.stopPropagation()}>
        <span className="tabular-nums">{index + 1} / {items.length}</span>
        <button ref={close} type="button" onClick={onClose} aria-label="Close" className="grid size-10 place-items-center rounded-full text-white hover:bg-white/10"><X size={20} /></button>
      </div>
      <div className="flex min-h-0 flex-1 items-center gap-3 px-3 sm:px-6">
        <button type="button" onClick={(event) => { event.stopPropagation(); onMove(-1) }} disabled={items.length < 2} aria-label="Previous screenshot" className={arrow}><ChevronLeft size={22} /></button>
        <figure className="flex min-h-0 min-w-0 flex-1 flex-col items-center" onClick={(event) => event.stopPropagation()}>
          <img src={assetUrl(item.src)} alt={item.caption} className="max-h-[calc(100svh-11rem)] w-auto max-w-full rounded-lg object-contain shadow-2xl" />
          <figcaption className="mt-4 max-w-2xl text-center text-sm leading-6 text-white/85">{item.caption}</figcaption>
        </figure>
        <button type="button" onClick={(event) => { event.stopPropagation(); onMove(1) }} disabled={items.length < 2} aria-label="Next screenshot" className={arrow}><ChevronRight size={22} /></button>
      </div>
      <div className="h-6" />
    </div>
  )
}

/** A ```gallery block: screenshots in a grid, each opening full size. Printed, the grid stays and the viewer does not exist. */
export function Gallery({ items }) {
  const [open, setOpen] = useState(null)
  const move = useCallback((step) => setOpen((at) => (at == null ? at : (at + step + items.length) % items.length)), [items.length])
  const close = useCallback(() => setOpen(null), [])
  return (
    <>
      <ul className="grid gap-x-5 gap-y-6 sm:grid-cols-2">
        {items.map((item, index) => (
          <li key={`${item.src}-${index}`} className="print:break-inside-avoid">
            <button type="button" onClick={() => setOpen(index)} aria-label={`Open screenshot: ${item.caption}`} className="group relative block w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-50 shadow-card transition hover:border-brand-300 hover:shadow-md focus-visible:outline-2 focus-visible:outline-brand-600">
              <img src={thumbUrl(item.src)} alt="" loading="lazy" className="aspect-[16/10] w-full object-cover object-top transition duration-300 group-hover:scale-[1.02]" />
              <span aria-hidden="true" className="absolute right-2.5 top-2.5 grid size-8 place-items-center rounded-lg bg-slate-900/70 text-white opacity-0 transition group-hover:opacity-100 print:hidden"><Maximize2 size={15} /></span>
            </button>
            <p className="mt-2 text-[13px] leading-5 text-slate-600">{item.caption}</p>
          </li>
        ))}
      </ul>
      {open != null && <Viewer items={items} index={open} onMove={move} onClose={close} />}
    </>
  )
}
