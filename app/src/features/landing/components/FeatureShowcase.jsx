import { lazy, Suspense, useEffect, useState } from 'react'
import pondAfter from '@/assets/pond-a-after.jpg'
import { REFERENCE_PHOTOS } from '@/data/referencePhotos'
import { waterBodies } from '@/data/waterBodies'
import { cn } from '@/shared/utils/cn'
import { Reveal } from './Reveal'

const SpaceScene = lazy(() =>
  import('./SpaceScene').then((module) => ({ default: module.SpaceScene })),
)

const AUTO_ADVANCE_MS = 3500

// The lakes TerraLink watches, one card each: a real photo, the lake's name, where it is and its size
// (photo credits in data/referencePhotos.js).
const LAKES = ['hatirjheel', 'gulshan-baridhara-lake', 'dhanmondi-lake', 'ramna-lake', 'gol-talab'].map((id) => {
  const { name, location, areaHa } = waterBodies[id]
  return { id, name, line: `${location} · ${areaHa < 1 ? areaHa.toFixed(2) : Math.round(areaHa)} ha`, photo: REFERENCE_PHOTOS[id] }
})

function OrbitFeatureVisual() {
  return (
    <div className="feature-orbit-visual relative min-h-[440px] overflow-hidden lg:min-h-[590px]">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_58%_40%,rgba(70,178,178,0.28),transparent_46%)]" />
      <div className="feature-orbit-grid pointer-events-none absolute inset-0 opacity-50" />
      <Suspense fallback={<div className="absolute inset-0 bg-[radial-gradient(circle_at_60%_42%,rgba(70,178,178,0.2),transparent_42%)]" />}>
        <SpaceScene variant="feature" />
      </Suspense>

      <div className="absolute bottom-8 left-6 z-10 size-32 sm:size-40">
        <span aria-hidden="true" className="feature-radar-ring absolute -inset-5 rounded-full border border-cyan-100/20" />
        <span aria-hidden="true" className="absolute -inset-2 animate-[spin-slow_36s_linear_infinite] rounded-full border border-dashed border-white/30" />
        <span aria-hidden="true" className="absolute -left-3 -top-3 size-7 rounded-tl-lg border-l border-t border-cyan-100/70" />
        <span aria-hidden="true" className="absolute -bottom-3 -right-3 size-7 rounded-br-lg border-b border-r border-cyan-100/70" />
        <img src={pondAfter} loading="lazy" decoding="async" alt="Satellite view of a monitored wetland" className="size-full rounded-full border-4 border-white/15 object-cover shadow-2xl shadow-black/35" />
        <div aria-hidden="true" className="absolute inset-1 overflow-hidden rounded-full">
          <div className="absolute inset-0 animate-[spin-slow_8s_linear_infinite] bg-[conic-gradient(from_0deg,transparent_0deg,rgba(165,243,252,0.4)_55deg,transparent_105deg)]" />
        </div>
      </div>
    </div>
  )
}

export function FeatureShowcase() {
  const [activeIndex, setActiveIndex] = useState(0)
  const [direction, setDirection] = useState(1)
  // No pause button: the lakes stop moving while the pointer or keyboard focus is on them, and never move
  // by themselves for someone who has asked their device for less motion.
  const [focusPaused, setFocusPaused] = useState(false)
  const [hoverPaused, setHoverPaused] = useState(false)
  const [reducedMotion] = useState(() => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false)
  const paused = focusPaused || hoverPaused || reducedMotion
  const lake = LAKES[activeIndex]

  useEffect(() => {
    if (paused) return undefined
    const timer = window.setTimeout(() => {
      setDirection(1)
      setActiveIndex((current) => (current + 1) % LAKES.length)
    }, AUTO_ADVANCE_MS)
    return () => window.clearTimeout(timer)
  }, [activeIndex, paused])

  const showFeature = (nextIndex, nextDirection) => {
    setDirection(nextDirection)
    setActiveIndex((nextIndex + LAKES.length) % LAKES.length)
  }

  const resumeAfterFocus = (event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setFocusPaused(false)
  }

  return (
    <section id="features" className="feature-showcase-shell relative scroll-mt-10 overflow-hidden bg-brand-950 py-16 text-white sm:py-20">
      <div className="feature-showcase-grid pointer-events-none absolute inset-0" />
      <div className="feature-aurora pointer-events-none absolute -right-40 top-1/4 size-[620px] rounded-full bg-brand-500/10 blur-[110px]" />
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-brand-300/30 to-transparent" />

      <div className="relative mx-auto w-full max-w-[1640px] px-10 sm:px-16 lg:px-20">
        <div
          className="grid items-center gap-8 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,0.85fr)] lg:gap-6"
          onFocusCapture={() => setFocusPaused(true)}
          onBlurCapture={resumeAfterFocus}
          onMouseEnter={() => setHoverPaused(true)}
          onMouseLeave={() => setHoverPaused(false)}
          onKeyDown={(event) => {
            if (event.key === 'ArrowLeft') showFeature(activeIndex - 1, -1)
            if (event.key === 'ArrowRight') showFeature(activeIndex + 1, 1)
          }}
        >
          <div className="relative z-10 min-w-0 lg:py-4">
            <Reveal className="max-w-2xl">
              <h2 className="max-w-xl text-3xl font-bold leading-[1.08] tracking-[-0.035em] text-white sm:text-4xl lg:text-[2.75rem]">One workspace for wetland action</h2>
            </Reveal>

            <div className="feature-card-stage mt-8 max-w-2xl">
              <div
                key={lake.id}
                className={cn(
                  'feature-card-enter feature-landscape-card relative isolate flex min-h-[240px] flex-col justify-end overflow-hidden rounded-3xl border border-white/15 bg-brand-950 p-5 shadow-2xl shadow-black/20 sm:min-h-[290px] sm:p-8',
                  direction < 0 && 'feature-card-enter-reverse',
                )}
              >
                <img src={lake.photo.url} alt={`${lake.name}, ${lake.line}`} className="absolute inset-0 -z-10 size-full object-cover" />
                <div className="absolute inset-0 -z-10 bg-[linear-gradient(180deg,transparent_35%,rgba(4,25,27,0.78)_100%)]" />
                <span className={cn('feature-card-progress absolute inset-x-0 top-0 h-0.5 origin-left bg-gradient-to-r from-brand-300 via-cyan-100 to-brand-300', paused && 'feature-card-progress-paused')} />

                <h3 className="relative text-2xl font-semibold tracking-[-0.02em] text-white [text-shadow:0_1px_10px_rgba(0,0,0,0.45)] sm:text-[2rem]">{lake.name}</h3>
                <p className="relative mt-1.5 text-[15px] text-white/75 [text-shadow:0_1px_6px_rgba(0,0,0,0.6)] sm:text-base">{lake.line}</p>
                <p className="absolute right-4 top-4 max-w-[80%] rounded-full bg-black/35 px-2 py-0.5 text-right text-[10px] leading-4 text-white/80 backdrop-blur-sm">
                  Photo:{' '}
                  <a href={lake.photo.source} target="_blank" rel="noreferrer" className="underline decoration-white/30 underline-offset-2 hover:text-white">
                    {lake.photo.credit}
                  </a>
                  , <span className="whitespace-nowrap">{lake.photo.license}</span>
                </p>
              </div>
            </div>

            {/* The dots are the only control; each has a finger-sized target around the small bar. */}
            <div className="-ml-2 mt-4 flex items-center" role="tablist" aria-label="Choose a lake">
              {LAKES.map((item, index) => (
                <button key={item.id} type="button" role="tab" aria-selected={index === activeIndex} aria-label={`Show ${item.name}`} onClick={() => showFeature(index, index >= activeIndex ? 1 : -1)} className="group grid h-8 place-items-center px-2 focus-visible:outline-none">
                  <span className={cn('block h-1.5 rounded-full transition-all duration-300 group-focus-visible:ring-2 group-focus-visible:ring-cyan-100/70', index === activeIndex ? 'w-8 bg-cyan-100 shadow-[0_0_12px_rgba(165,243,252,0.45)]' : 'w-2 bg-white/20 group-hover:bg-white/45')} />
                </button>
              ))}
            </div>
          </div>

          <Reveal delay={120} className="min-w-0 lg:-mr-8">
            <OrbitFeatureVisual />
          </Reveal>
        </div>
      </div>
    </section>
  )
}
