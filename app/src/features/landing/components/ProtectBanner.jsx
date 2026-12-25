import { Link } from 'react-router-dom'
import mistyLake from '@/assets/landing/misty-lake.jpg'
import { Eyebrow } from './Eyebrow'
import { Reveal } from './Reveal'

/** The closing call to action, over a photo of a misty lake at sunrise. */
export function ProtectBanner() {
  return (
    <section aria-labelledby="protect-title" className="relative isolate overflow-hidden bg-brand-950 text-white">
      <img src={mistyLake} alt="" loading="lazy" className="absolute inset-0 -z-20 size-full object-cover" />
      <div className="absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgba(4,25,27,0.82)_0%,rgba(4,25,27,0.55)_38%,rgba(4,25,27,0.05)_72%,rgba(4,25,27,0.15)_100%)]" />

      <Reveal className="mx-auto w-full max-w-[1640px] px-10 py-24 sm:px-16 lg:px-20 lg:py-32">
        <Eyebrow dark>Every drop matters</Eyebrow>
        <h2 id="protect-title" className="mt-5 max-w-lg text-4xl font-bold leading-[1.08] tracking-[-0.03em] sm:text-5xl">
          Which water body do you want to protect?
        </h2>
        <p className="mt-5 max-w-sm text-[15px] leading-7 text-white/80">
          Start with one place, one observation and one responsible next step.
        </p>
        <div className="mt-9 flex flex-wrap items-center gap-4">
          <Link
            to="/report"
            className="inline-flex h-12 items-center rounded-lg border border-white/70 px-7 text-[15px] font-semibold text-white transition hover:bg-white/10"
          >
            Report a problem
          </Link>
          <Link
            to="/explore"
            className="inline-flex h-12 items-center rounded-lg bg-brand-600 px-7 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-500"
          >
            Explore reports
          </Link>
        </div>
      </Reveal>
    </section>
  )
}
