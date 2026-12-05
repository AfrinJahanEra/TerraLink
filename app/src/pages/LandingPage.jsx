import { Camera, User } from 'lucide-react'
import { Link } from 'react-router-dom'
import bangladeshWetlandHero from '../assets/bangladesh-wetland-hero.png'
import pondAfter from '../assets/pond-a-after.png'
import { Logo } from '../components/brand/Logo'
import { LANDING_FEATURES } from '../data/landingFeatures'

const FOOTER_MODULES = ['Wetland map and community photo reports', 'Satellite comparison and sites register', 'Tasks, schedule and budget', 'Reports and TerraLink Copilot']

export function LandingPage() {
  return (
    <main className="min-h-screen bg-white">
      {/* Hero: real wetland imagery with production-style content overlay */}
      <section className="grid min-h-svh bg-slate-50 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="flex flex-col px-6 py-6 sm:px-12 lg:px-16">
          <div className="flex items-center justify-between">
            <Link to="/" aria-label="TerraLink home"><Logo /></Link>
            <Link to="/login" className="inline-flex h-10 items-center px-2 text-[14px] font-semibold text-slate-700 underline-offset-4 hover:text-slate-900 hover:underline">Staff log in</Link>
          </div>

          <div className="flex flex-1 flex-col justify-center py-12">
            <p className="font-mono text-[12.5px] text-slate-500">Dhaka · 5 water bodies · Sentinel-2 every 5 days</p>
            <h1 className="mt-3 max-w-xl font-serif text-[44px] font-medium leading-[1.05] tracking-tight text-slate-900 sm:text-[56px]">
              Turn wetland observations into accountable action.
            </h1>
            <p className="mt-5 max-w-lg text-[17px] leading-7 text-slate-600">
              Residents send a photo. Reviewers check the satellite record. Field teams fix it and log the cost, all in one place.
            </p>

            <div className="mt-9 max-w-lg">
              <Link to="/report" className="flex h-14 items-center justify-between bg-brand-600 px-5 text-[16px] font-semibold text-white transition hover:bg-brand-700">
                <span className="flex items-center gap-3"><Camera size={18} aria-hidden="true" />I saw a problem</span>
                <span className="text-[13px] font-normal text-white/85">Takes about a minute</span>
              </Link>
              <Link to="/explore" className="mt-3 flex h-14 items-center justify-between border border-slate-300 px-5 text-[16px] font-semibold text-slate-900 transition hover:border-slate-900">
                <span>I want to look</span>
                <span className="text-[13px] font-normal text-slate-600">Open the map, no account</span>
              </Link>
              <Link to="/login" className="mt-3 flex h-12 items-center justify-between border-t border-slate-300 px-1 text-[15px] font-semibold text-slate-800 transition hover:text-brand-700">
                <span>I run field work</span>
                <span className="text-[13px] font-normal text-slate-600">Log in</span>
              </Link>
            </div>
          </div>
        </div>

        <div className="relative hidden min-h-[480px] overflow-hidden bg-slate-200 lg:block">
          <img
            src={bangladeshWetlandHero}
            alt="Aerial view of a Bangladesh wetland, rice fields and rural settlements"
            className="absolute inset-0 size-full object-cover object-center"
            fetchPriority="high"
            onError={(event) => {
              event.currentTarget.src = pondAfter
            }}
          />
        </div>
      </section>

      {/* How it works: one calm section, no motion */}
      <section id="how" className="border-t border-slate-200 bg-slate-50">
        <div className="mx-auto grid w-full max-w-6xl gap-12 px-6 py-20 sm:px-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:px-16">
          <div>
            <h2 className="font-serif text-[34px] font-medium leading-tight tracking-tight text-slate-900">The satellite flags it. A person decides.</h2>
            <p className="mt-4 max-w-md text-[16px] leading-7 text-slate-600">
              A satellite comparison or a photo from a resident becomes a reviewed decision, an assigned field visit and a documented cost.
            </p>
            <p className="mt-5 font-mono text-[12.5px] leading-6 text-slate-500">Sentinel-2 · 10 m pixels · dated scenes<br />A signal to investigate, not proof</p>
          </div>
          <ol className="border-t border-slate-900">
            {['A resident sends a photo, or the satellite shows a change', 'A reviewer checks the evidence and records a decision', 'A field coordinator gets a task, does the work and sends proof', 'The manager approves it and the cost lands in the ledger'].map((step, index) => (
              <li key={step} className="flex gap-4 border-b border-slate-200 py-4">
                <span className="w-5 font-mono text-[12.5px] text-slate-500">{index + 1}</span>
                <span className="text-[16px] font-semibold text-slate-900">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* What is inside: a plain list */}
      <section id="features" className="border-t border-slate-200 bg-white">
        <div className="mx-auto w-full max-w-6xl px-6 py-20 sm:px-12 lg:px-16">
          <h2 className="font-serif text-[34px] font-medium leading-tight tracking-tight text-slate-900">What is inside</h2>
          <dl className="mt-8 grid border-t border-slate-900 md:grid-cols-2 md:gap-x-12">
            {LANDING_FEATURES.map((feature) => (
              <div key={feature.id} className="border-b border-slate-200 py-5">
                <dt className="font-mono text-[12px] text-slate-500">{feature.eyebrow}</dt>
                <dd className="mt-1 text-[17px] font-semibold text-slate-900">{feature.title}</dd>
                <dd className="mt-1 text-[14px] leading-6 text-slate-600">{feature.description}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-white text-slate-800">
        <div className="mx-auto grid w-full max-w-[1640px] gap-10 px-10 py-14 sm:px-16 md:grid-cols-[1.2fr_1fr_1fr] lg:px-20">
          <div>
            <Logo />
            <p className="mt-4 max-w-xs text-sm leading-6 text-slate-500">
              A wetland monitoring and response workspace for NGO project teams and communities in Bangladesh.
            </p>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-500">Workspace</p>
            <ul className="mt-4 space-y-2 text-sm text-slate-600">
              {FOOTER_MODULES.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-slate-500">Developer</p>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-600">
              <li className="flex items-center gap-2.5"><User size={15} className="shrink-0 text-slate-400" /> Afrin Jahan Era</li>
            </ul>
          </div>
        </div>
        <div className="border-t border-slate-200">
          <div className="mx-auto flex w-full max-w-[1640px] flex-col gap-1 px-10 py-5 text-xs text-slate-500 sm:flex-row sm:items-center sm:justify-between sm:px-16 lg:px-20">
            <span>TerraLink · Interactive prototype with sample data</span>
            <span>Islamic University of Technology, Dhaka</span>
          </div>
        </div>
      </footer>
    </main>
  )
}
