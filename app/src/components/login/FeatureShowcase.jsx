import {
  ClipboardCheck,
  ListChecks,
  Mail,
  MessagesSquare,
  Satellite,
  ScanSearch,
  Sparkles,
  Video,
  Wallet,
} from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import pondAfter from '../../assets/pond-a-after.png'
import { cn } from '../../utils/cn'
import { Reveal } from '../ui/Reveal'

const SpaceScene = lazy(() =>
  import('./SpaceScene').then((module) => ({ default: module.SpaceScene })),
)

const AUTO_ADVANCE_MS = 2000

// One short line per feature: the title says what it is, the line says what you get.
const FEATURES = [
  { id: 'detection', icon: Satellite, eyebrow: 'Map and satellite', title: 'See every lake on one map', line: 'Compare satellite images from two dates.' },
  { id: 'ai-waste', icon: ScanSearch, eyebrow: 'AI photo check', title: 'AI checks every photo for waste', line: 'Waste is marked before and after a cleanup.' },
  { id: 'review', icon: ClipboardCheck, eyebrow: 'Site decisions', title: 'Every decision has a reason', line: 'Who decided, when and why.' },
  { id: 'tasks', icon: ListChecks, eyebrow: 'Field tasks', title: 'Turn decisions into field work', line: 'Assign it, get photo proof, approve it.' },
  { id: 'budget', icon: Wallet, eyebrow: 'Budget', title: 'Know where every taka goes', line: 'Going over budget needs approval.' },
  { id: 'assistant', icon: Sparkles, eyebrow: 'Ask AI', title: 'Ask a question, get an answer', line: 'In English, Bangla or Banglish.' },
  { id: 'reports', icon: Mail, eyebrow: 'Reports', title: 'Send a report in one click', line: 'A PDF for any lake and dates, by email.' },
  { id: 'meetings', icon: Video, eyebrow: 'Google Meet', title: 'Plan a meeting for any project', line: 'Every guest gets a Meet link and an invite.' },
  { id: 'discord', icon: MessagesSquare, eyebrow: 'Discord', title: 'Lake news in your Discord', line: 'One thread per lake, updated on every change.' },
]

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
        <img src={pondAfter} alt="Satellite view of a monitored wetland" className="size-full rounded-full border-4 border-white/15 object-cover shadow-2xl shadow-black/35" />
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
  // No pause button: the features stop moving while the pointer or keyboard focus is on them, and never move
  // by themselves for someone who has asked their device for less motion.
  const [focusPaused, setFocusPaused] = useState(false)
  const [hoverPaused, setHoverPaused] = useState(false)
  const [reducedMotion] = useState(() => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false)
  const paused = focusPaused || hoverPaused || reducedMotion
  const activeFeature = FEATURES[activeIndex]
  const ActiveIcon = activeFeature.icon

  useEffect(() => {
    if (paused) return undefined
    const timer = window.setTimeout(() => {
      setDirection(1)
      setActiveIndex((current) => (current + 1) % FEATURES.length)
    }, AUTO_ADVANCE_MS)
    return () => window.clearTimeout(timer)
  }, [activeIndex, paused])

  const showFeature = (nextIndex, nextDirection) => {
    setDirection(nextDirection)
    setActiveIndex((nextIndex + FEATURES.length) % FEATURES.length)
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
          className="grid items-center gap-8 lg:grid-cols-[minmax(0,0.96fr)_minmax(0,1.04fr)] lg:gap-8"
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

            <div className="feature-card-stage mt-8 max-w-[30rem]">
              <div
                key={activeFeature.id}
                className={cn(
                  'feature-card-enter feature-landscape-card relative overflow-hidden rounded-3xl border border-white/15 bg-[linear-gradient(135deg,rgba(255,255,255,0.105),rgba(255,255,255,0.035))] p-5 shadow-2xl shadow-black/20 backdrop-blur-xl sm:p-7',
                  direction < 0 && 'feature-card-enter-reverse',
                )}
              >
                <span className={cn('feature-card-progress absolute inset-x-0 top-0 h-0.5 origin-left bg-gradient-to-r from-brand-300 via-cyan-100 to-brand-300', paused && 'feature-card-progress-paused')} />
                <div className="absolute inset-y-10 left-0 w-px bg-gradient-to-b from-transparent via-brand-300/90 to-transparent" />

                <div className="relative flex items-center gap-3">
                  <span className="feature-icon-glow grid size-11 shrink-0 place-items-center rounded-2xl border border-white/15 bg-white text-brand-950 shadow-lg shadow-cyan-950/30">
                    <ActiveIcon size={19} />
                  </span>
                  <p className="text-xs font-semibold text-white/70">{activeFeature.eyebrow}</p>
                </div>

                <h3 className="relative mt-6 max-w-md text-xl font-bold leading-tight tracking-[-0.025em] text-white sm:text-[1.65rem]">{activeFeature.title}</h3>
                <p className="relative mt-2 max-w-lg text-sm leading-6 text-brand-100/65">{activeFeature.line}</p>
              </div>
            </div>

            {/* The dots are the only control; each has a finger-sized target around the small bar. */}
            <div className="-ml-2 mt-4 flex items-center" role="tablist" aria-label="Choose a TerraLink feature">
              {FEATURES.map((feature, index) => (
                <button key={feature.id} type="button" role="tab" aria-selected={index === activeIndex} aria-label={`Show feature ${index + 1}: ${feature.title}`} onClick={() => showFeature(index, index >= activeIndex ? 1 : -1)} className="group grid h-8 place-items-center px-2 focus-visible:outline-none">
                  <span className={cn('block h-1.5 rounded-full transition-all duration-300 group-focus-visible:ring-2 group-focus-visible:ring-cyan-100/70', index === activeIndex ? 'w-8 bg-cyan-100 shadow-[0_0_12px_rgba(165,243,252,0.45)]' : 'w-2 bg-white/20 group-hover:bg-white/45')} />
                </button>
              ))}
            </div>
          </div>

          <Reveal delay={120} className="min-w-0">
            <OrbitFeatureVisual />
          </Reveal>
        </div>
      </div>
    </section>
  )
}
