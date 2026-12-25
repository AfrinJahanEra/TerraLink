import { ChevronLeft, ChevronRight, ExternalLink, GitBranch, Maximize, Minimize, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Logo } from '@/shared/components/Logo'
import { cn } from '@/shared/utils/cn'
import { Markdown } from './Markdown'

const DEMO = 'https://terralink-probah.vercel.app'
const REPO = 'https://github.com/AfrinJahanEra/TerraLink'

function TitleSlide({ count }) {
  return (
    <div className="flex flex-1 flex-col justify-center pb-10">
      <p className="text-sm font-semibold uppercase tracking-[0.2em] text-brand-700">Climate resilience and environmental sustainability</p>
      <h2 className="mt-4 text-6xl font-bold tracking-tight text-slate-950 sm:text-7xl">TerraLink</h2>
      <p className="mt-6 max-w-3xl text-2xl leading-snug text-slate-600">Smarter wetland monitoring and project management: from a satellite signal to a recorded field response, all in one place.</p>
      <p className="mt-10 text-base text-slate-500">Team MagoByte · Islamic University of Technology (IUT), Bangladesh</p>
      <p className="mt-2 text-sm text-slate-400">{count} slides · use the arrow keys, or the buttons below</p>
    </div>
  )
}

function ClosingSlide() {
  return (
    <div className="flex flex-1 flex-col justify-center pb-10">
      <h2 className="text-5xl font-bold tracking-tight text-slate-950 sm:text-6xl">Thank you</h2>
      <p className="mt-5 max-w-2xl text-xl leading-snug text-slate-600">Try the product yourself: the first steps need no account.</p>
      <ul className="mt-10 space-y-4 text-lg">
        <li><a href={DEMO} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 font-semibold text-brand-700 hover:text-brand-900">terralink-probah.vercel.app<ExternalLink size={18} aria-hidden="true" /></a></li>
        <li><a href={REPO} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 font-semibold text-brand-700 hover:text-brand-900"><GitBranch size={18} aria-hidden="true" />github.com/AfrinJahanEra/TerraLink</a></li>
      </ul>
    </div>
  )
}

/** The fullscreen API where it exists (not on iPhone Safari): the slides still work without it, inside the window. */
function useFullscreen() {
  const [on, setOn] = useState(false)
  useEffect(() => {
    const sync = () => setOn(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', sync)
    return () => document.removeEventListener('fullscreenchange', sync)
  }, [])
  const toggle = useCallback(() => {
    if (document.fullscreenElement) document.exitFullscreen?.()
    else document.documentElement.requestFullscreen?.().catch(() => {})
  }, [])
  return { supported: typeof document !== 'undefined' && Boolean(document.documentElement.requestFullscreen), on, toggle }
}

/**
 * The pitch as slides: a title, one slide per pitch section (the same text the page shows and the admin edits), and a last
 * slide with the links. Right arrow, Page Down or Space go on; left arrow or Page Up go back; Home and End jump; F is full
 * screen; Esc closes. A slide taller than the screen scrolls on its own.
 */
export function PresentMode({ sections, startId, context, onMove, onClose }) {
  const slides = useMemo(() => [{ id: 'title' }, ...sections, { id: 'thanks' }], [sections])
  const total = slides.length
  const first = Math.max(0, slides.findIndex((slide) => slide.id === startId))
  const [at, setAt] = useState(first)
  const box = useRef(null)
  const stage = useRef(null)
  const full = useFullscreen()
  const slide = slides[at]

  // Moving also tells the page which slide is showing, so the address can point at it.
  const go = useCallback((index) => {
    const next = Math.min(total - 1, Math.max(0, index))
    setAt(next)
    onMove?.(slides[next].id)
  }, [total, slides, onMove])

  useEffect(() => { stage.current?.scrollTo({ top: 0 }) }, [at])

  useEffect(() => {
    const before = document.activeElement
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    box.current?.focus()
    return () => {
      document.body.style.overflow = overflow
      if (document.fullscreenElement) document.exitFullscreen?.()
      if (before instanceof HTMLElement) before.focus()
    }
  }, [])

  useEffect(() => {
    const onKey = (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return
      const key = event.key
      if (key === 'ArrowRight' || key === 'PageDown' || (key === ' ' && !(event.target instanceof HTMLButtonElement))) { event.preventDefault(); go(at + 1) }
      else if (key === 'ArrowLeft' || key === 'PageUp') { event.preventDefault(); go(at - 1) }
      else if (key === 'Home') { event.preventDefault(); go(0) }
      else if (key === 'End') { event.preventDefault(); go(total - 1) }
      else if (key === 'f' || key === 'F') full.toggle()
      else if (key === 'Escape' && !document.fullscreenElement) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [at, go, total, full, onClose])

  const label = slide.id === 'title' ? 'Title' : slide.id === 'thanks' ? 'Thank you' : slide.title
  const control = 'grid size-10 place-items-center rounded-full text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 disabled:opacity-30 disabled:hover:bg-transparent'

  return (
    <div ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-roledescription="slide show" aria-label="TerraLink pitch, presented as slides" className="fixed inset-0 z-[1000] flex flex-col bg-white outline-none print:hidden">
      <header className="flex items-center gap-3 border-b border-slate-200 px-4 py-2.5 sm:px-8">
        <Logo className="h-7" />
        <span className="hidden text-sm font-medium text-slate-500 sm:inline">Pitch deck</span>
        <span className="ml-auto text-sm tabular-nums text-slate-500" aria-live="polite">{at + 1} / {total}<span className="sr-only">: {label}</span></span>
        {full.supported && <button type="button" onClick={full.toggle} aria-label={full.on ? 'Leave full screen' : 'Full screen'} title="Full screen (F)" className={control}>{full.on ? <Minimize size={18} /> : <Maximize size={18} />}</button>}
        <button type="button" onClick={onClose} aria-label="Stop presenting" title="Stop presenting (Esc)" className={control}><X size={20} /></button>
      </header>

      <div ref={stage} className="min-h-0 flex-1 overflow-y-auto">
        <div key={slide.id} className="mx-auto flex min-h-full w-full max-w-6xl flex-col px-6 py-10 sm:px-12 lg:py-14 motion-safe:animate-fade-in">
          {slide.id === 'title' && <TitleSlide count={total} />}
          {slide.id === 'thanks' && <ClosingSlide />}
          {slide.body !== undefined && (
            <>
              <p className="text-sm font-semibold tabular-nums text-brand-700">{String(at).padStart(2, '0')} / {String(sections.length).padStart(2, '0')}</p>
              <h2 className="mt-2 text-4xl font-bold tracking-tight text-slate-950 sm:text-5xl">{slide.title}</h2>
              <div className="mt-8 lg:[zoom:1.12]"><Markdown text={slide.body} {...context} /></div>
            </>
          )}
        </div>
      </div>

      <footer className="flex items-center gap-3 border-t border-slate-200 px-4 py-2.5 sm:px-8">
        <button type="button" onClick={() => go(at - 1)} disabled={at === 0} aria-label="Previous slide" className={control}><ChevronLeft size={22} /></button>
        <ol className="flex min-w-0 flex-1 items-center gap-1" aria-label="Slides">
          {slides.map((item, index) => (
            <li key={item.id} className="min-w-0 flex-1">
              <button
                type="button"
                onClick={() => go(index)}
                aria-label={`Go to slide ${index + 1}: ${item.id === 'title' ? 'Title' : item.id === 'thanks' ? 'Thank you' : item.title}`}
                aria-current={index === at ? 'step' : undefined}
                className="group block w-full py-2"
              >
                <span className={cn('block h-1.5 rounded-full transition', index <= at ? 'bg-brand-600' : 'bg-slate-200 group-hover:bg-slate-300')} />
              </button>
            </li>
          ))}
        </ol>
        <button type="button" onClick={() => go(at + 1)} disabled={at === total - 1} aria-label="Next slide" className={control}><ChevronRight size={22} /></button>
      </footer>
    </div>
  )
}
