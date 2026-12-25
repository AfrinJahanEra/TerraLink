import { ArrowRight, Camera, ChevronDown, Earth, HeartHandshake, Waves } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import bangladeshWetlandHero from '@/assets/bangladesh-wetland-hero.jpg'
import lakeClean from '@/assets/landing/gulshan-lake-clean.jpg'
import lakeWaste from '@/assets/landing/gulshan-lake-waste.jpg'
import pondAfter from '@/assets/pond-a-after.jpg'
import { ErrorBoundary } from '@/shared/components/ErrorBoundary'
import { Logo } from '@/shared/components/Logo'
import { useMediaQuery } from '@/shared/hooks/useMediaQuery'
import { BeforeAfter } from '@/features/landing/components/BeforeAfter'
import { Evidence } from '@/features/landing/components/Evidence'
import { Eyebrow } from '@/features/landing/components/Eyebrow'
import { FeatureShowcase } from '@/features/landing/components/FeatureShowcase'
import { LandingFooter } from '@/features/landing/components/LandingFooter'
import { ProtectBanner } from '@/features/landing/components/ProtectBanner'
import { Reveal } from '@/features/landing/components/Reveal'
import { Roles } from '@/features/landing/components/Roles'
import { dashboardSites } from '@/data/pilotSites'

const OrbitScene = lazy(() =>
  import('@/features/landing/components/OrbitScene').then((module) => ({ default: module.OrbitScene })),
)

const HERO_SATELLITE = dashboardSites.find((site) => site.id === 'hatirjheel')?.image ?? pondAfter
// Gulshan Lake as photographed, and the same photo with waste added for illustration (assets/landing/CREDITS.md)
const LAKE_PHOTO = 'https://commons.wikimedia.org/wiki/File:Gulshan_Lake_Dhaka.jpg'
const WASTE_PHOTO = 'https://commons.wikimedia.org/wiki/File:Plastic_waste_floating_waste_and_dead_animal_floating_in_Buriganga_River.jpg'

export function LandingPage() {
  const [scrollY, setScrollY] = useState(0)
  // The orbit scene is hidden below 768 px and is pure decoration, so it is not even loaded on a phone or for someone
  // who asked for less motion.
  const wideScreen = useMediaQuery('(min-width: 768px)')
  const reducedMotion = useMediaQuery('(prefers-reduced-motion: reduce)')
  const roomForScene = wideScreen && !reducedMotion

  useEffect(() => {
    let frame = 0
    const onScroll = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => setScrollY(window.scrollY))
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      cancelAnimationFrame(frame)
    }
  }, [])

  const photoShift = Math.min(scrollY * 0.12, 72)
  const heroOpacity = Math.max(1 - scrollY / 760, 0.35)

  return (
    <main className="min-h-screen bg-white">
      {/* Hero: real wetland imagery with production-style content overlay */}
      <section className="relative flex min-h-svh flex-col overflow-hidden bg-brand-950 text-white">
        <div
          className="absolute -inset-y-10 left-0 h-[calc(100%+5rem)] w-full overflow-hidden will-change-transform"
          style={{ transform: `translateY(${photoShift}px)` }}
        >
          <img
            src={bangladeshWetlandHero}
            alt="Aerial view of a Bangladesh wetland, rice fields and rural settlements"
            className="hero-wetland-image size-full object-cover object-center"
            fetchPriority="high"
            onError={(event) => {
              event.currentTarget.src = pondAfter
            }}
          />
        </div>
        <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(4,25,27,0.92)_0%,rgba(4,25,27,0.74)_43%,rgba(4,25,27,0.2)_74%,rgba(4,25,27,0.34)_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(4,25,27,0.56)_0%,transparent_28%,transparent_70%,rgba(4,25,27,0.48)_100%)]" />

        <Reveal className="relative z-10 flex items-center justify-between px-5 pt-6 sm:px-10 lg:px-16">
          <Link to="/" aria-label="TerraLink home"><Logo inverse className="h-9 sm:h-11" /></Link>
          <div className="flex items-center gap-3">
            <Link
              to="/volunteer/login"
              className="inline-flex h-10 items-center rounded-full px-3 text-sm font-semibold text-white/85 transition hover:bg-white/10 hover:text-white sm:px-4"
            >
              <span className="sm:hidden">Volunteer</span><span className="hidden sm:inline">Volunteer login</span>
            </Link>
            <Link
              to="/login"
              className="inline-flex h-10 items-center rounded-full border border-white/25 px-4 text-sm font-semibold text-white transition hover:bg-white/10"
            >
              Staff log in
            </Link>
          </div>
        </Reveal>

        <div
          className="relative z-10 mx-auto flex w-full max-w-[1640px] flex-1 flex-col justify-center px-10 py-20 sm:px-16 lg:px-20"
          style={{ opacity: heroOpacity }}
        >
          <Reveal>
            <h1 className="max-w-3xl text-4xl font-bold leading-[1.06] tracking-[-0.04em] text-white drop-shadow-sm sm:text-5xl lg:text-[3.75rem]">
              Turn wetland observations into accountable action.
            </h1>
          </Reveal>
          <Reveal delay={120}>
            <p className="mt-6 max-w-xl text-[15px] leading-7 text-white/78 sm:text-base">
              See a problem at a pond or lake? Send a photo.
            </p>
          </Reveal>
          <Reveal delay={240}>
            <div className="mt-9 flex flex-wrap items-center gap-4">
              <Link
                to="/report"
                className="inline-flex h-12 items-center gap-2 rounded-lg bg-white px-7 text-[15px] font-semibold text-brand-950 shadow-lg shadow-black/25 transition hover:bg-brand-50"
              >
                <Camera size={17} /> Report a problem
              </Link>
              <Link
                to="/explore"
                className="inline-flex h-12 items-center rounded-lg border border-white/25 px-7 text-[15px] font-semibold text-white transition hover:bg-white/10"
              >
                Explore reports
              </Link>
              <Link
                to="/atlas"
                className="inline-flex h-12 items-center gap-2 rounded-lg border border-white/25 px-7 text-[15px] font-semibold text-white transition hover:bg-white/10"
              >
                <Earth size={17} /> Water atlas
              </Link>
              <Link
                to="/volunteer/signup"
                className="inline-flex h-12 items-center gap-2 rounded-lg border border-white/25 px-7 text-[15px] font-semibold text-white transition hover:bg-white/10"
              >
                <HeartHandshake size={17} /> Volunteer with us
              </Link>
            </div>
          </Reveal>
        </div>

        <a
          href="#approach"
          aria-label="Scroll down to see how it works"
          className="absolute bottom-5 left-1/2 z-10 flex -translate-x-1/2 flex-col items-center text-xs text-white/60 transition hover:text-white"
        >
          How it works <ChevronDown size={18} />
        </a>
      </section>

      {/* Our approach: waste on the water before, a clean lake after, under one divider to drag */}
      <section id="approach" aria-labelledby="approach-title" className="scroll-mt-4 border-b border-slate-200 bg-slate-50">
        <div className="mx-auto grid w-full max-w-[1640px] items-center gap-12 px-10 py-20 sm:px-16 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16 lg:px-20 lg:py-24">
          <Reveal>
            <Eyebrow>Our approach</Eyebrow>
            <h2 id="approach-title" className="mt-5 text-4xl font-bold leading-[1.05] tracking-[-0.03em] text-brand-700 sm:text-5xl">
              See the change.<br />Protect the water.
            </h2>
            <p className="mt-6 max-w-md text-[15px] leading-7 text-slate-600">
              Residents report waste with a photo. The team checks it, assigns the clean-up and checks the after-photos, so every fix is proven.
            </p>
            <a
              href="#satellite"
              className="mt-9 inline-flex h-12 items-center gap-2 rounded-lg bg-brand-700 px-7 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-800"
            >
              Discover how it works <ArrowRight size={17} />
            </a>
          </Reveal>
          <Reveal delay={120}>
            <BeforeAfter
              before={{ src: lakeWaste, label: 'Before', alt: 'Gulshan Lake, Dhaka, with plastic bags, trays and other waste floating on the water (edited photo)' }}
              after={{ src: lakeClean, label: 'After', alt: 'Gulshan Lake, Dhaka, with clear water reflecting the trees and buildings' }}
              caption="Illustration · waste added to the photo"
            />
            <p className="mt-3 text-xs leading-5 text-slate-500">
              Gulshan Lake, Dhaka. Photo by{' '}
              <a href={LAKE_PHOTO} target="_blank" rel="noreferrer" className="underline decoration-slate-300 underline-offset-2 hover:text-brand-700">Jubair Bin Iqbal</a>; the waste in
              &ldquo;Before&rdquo; is cut from a Buriganga River photo by{' '}
              <a href={WASTE_PHOTO} target="_blank" rel="noreferrer" className="underline decoration-slate-300 underline-offset-2 hover:text-brand-700">A S M Jobaer</a>.
              Both CC BY-SA 4.0, Wikimedia Commons.
            </p>
          </Reveal>
        </div>
      </section>

      {/* Satellite monitoring story: the only white section between hero and workspace */}
      <section id="satellite" className="relative overflow-hidden bg-white md:min-h-[700px]">
        <div className="pointer-events-none absolute -left-28 top-1/2 hidden h-[640px] w-[640px] -translate-y-1/2 md:block">
          {roomForScene && (
            <ErrorBoundary fallback={null}>
              <Suspense fallback={null}>
                <OrbitScene />
              </Suspense>
            </ErrorBoundary>
          )}
        </div>

        <div className="relative mx-auto flex w-full max-w-6xl flex-col items-center gap-20 px-10 py-28 sm:px-16 md:min-h-[700px] md:flex-row md:gap-16 md:py-24 lg:px-20">
          <Reveal className="relative shrink-0">
            <div className="relative size-52 md:size-60">
              <span aria-hidden="true" className="absolute -left-3 -top-3 size-7 rounded-tl-xl border-l-2 border-t-2 border-brand-300" />
              <span aria-hidden="true" className="absolute -right-3 -top-3 size-7 rounded-tr-xl border-r-2 border-t-2 border-brand-300" />
              <span aria-hidden="true" className="absolute -bottom-3 -left-3 size-7 rounded-bl-xl border-b-2 border-l-2 border-brand-300" />
              <span aria-hidden="true" className="absolute -bottom-3 -right-3 size-7 rounded-br-xl border-b-2 border-r-2 border-brand-300" />
              <div aria-hidden="true" className="absolute -inset-5 animate-[spin-slow_44s_linear_infinite] rounded-full border border-dashed border-slate-200" />
              <div className="absolute inset-0 rounded-full border border-cyan-200/80" />
              <svg viewBox="0 0 100 100" className="absolute inset-0 h-full w-full animate-[spin-slow_28s_linear_infinite]">
                <circle cx="50" cy="50" r="48.5" fill="none" stroke="rgba(6,182,212,0.9)" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="230 775" />
              </svg>
              <div className="absolute inset-0 animate-[spin-slow_16s_linear_infinite_reverse]">
                <span className="absolute left-1/2 top-0 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-cyan-400 shadow-[0_0_10px_rgba(34,211,238,0.9)]" />
              </div>
              <div className="absolute inset-[7px] overflow-hidden rounded-full">
                <div aria-hidden="true" className="absolute inset-0 animate-[spin-slow_7s_linear_infinite] bg-[conic-gradient(from_0deg,transparent_0deg,rgba(34,211,238,0.30)_55deg,transparent_100deg)]" />
              </div>
              <img src={HERO_SATELLITE} alt="Satellite view of Hatirjheel Lake in Dhaka" className="absolute inset-[7px] size-[calc(100%-14px)] rounded-full object-cover" onError={(event) => { event.currentTarget.src = pondAfter }} />
              <div className="absolute -bottom-8 -right-4 z-10 w-48 rounded-xl border border-slate-200 bg-white p-3.5 shadow-pop md:-right-8">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-700">
                  <span className="size-1.5 animate-pulse rounded-full bg-amber-500" /> Flagged for human review
                </p>
                <p className="mt-1 text-[10px] text-slate-400">A signal to investigate, not proof</p>
              </div>
            </div>
          </Reveal>

          <Reveal delay={140} className="max-w-xl">
            <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><span className="size-1.5 rounded-full bg-cyan-500" /> Satellite view · Hatirjheel Lake, Dhaka</p>
            <h2 className="mt-3 text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">Orbit watches the water. The team acts on it.</h2>
            <p className="mt-3 text-[15px] leading-7 text-slate-500">
              A satellite comparison or a photo from a resident becomes a reviewed decision, an assigned field visit and a documented cost — in one workspace.
            </p>
            <p className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
              <span>23.8° N, 90.4° E · Dhaka</span>
              <span>Sentinel-2 · 10 m resolution</span>
              <span>Dated Sentinel-2 scenes</span>
            </p>
            <p className="mt-5 inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs font-medium text-slate-600">
              <Waves size={16} className="text-slate-400" /> <span>Report or signal → Review → Task → Cost → Report</span>
            </p>
          </Reveal>
        </div>
      </section>

      {/* The water atlas, open to everyone */}
      <section aria-labelledby="atlas-teaser" className="border-t border-slate-200 bg-slate-50">
        <Reveal className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-10 py-16 sm:px-16 md:flex-row md:items-center md:justify-between lg:px-20">
          <div className="max-w-xl">
            <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Earth size={16} className="text-brand-600" /> Water atlas</p>
            <h2 id="atlas-teaser" className="mt-3 text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">Bangladesh&apos;s water, year by year.</h2>
            <p className="mt-3 text-[15px] leading-7 text-slate-500">
              Every district since 1985 from Landsat and Sentinel-2, Dhaka&apos;s water mapped for each year, and the city&apos;s lakes measured every month, with floating plants and debris. Slide through time, or pick one lake.
            </p>
          </div>
          <Link to="/atlas" className="inline-flex h-12 shrink-0 items-center gap-2 self-start rounded-lg bg-brand-700 px-7 text-[15px] font-semibold text-white shadow-sm transition hover:bg-brand-800 md:self-center">
            Open the atlas <ArrowRight size={17} />
          </Link>
        </Reveal>
      </section>

      {/* Features, shown one by one */}
      <FeatureShowcase />

      {/* Who it is for, how evidence is treated, and where to start */}
      <Roles />
      <Evidence />
      <ProtectBanner />

      <LandingFooter />
    </main>
  )
}
