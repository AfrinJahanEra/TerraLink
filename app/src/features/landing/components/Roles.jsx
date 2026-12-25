import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import residentArt from '@/assets/landing/role-resident.svg'
import teamArt from '@/assets/landing/role-team.svg'
import { cn } from '@/shared/utils/cn'
import { Eyebrow } from './Eyebrow'
import { Reveal } from './Reveal'

const ROLES = [
  {
    title: 'For residents',
    text: 'Something doesn’t look right? Share a photo or describe what you see. The report stays linked to the place.',
    to: '/report',
    action: 'Report a concern',
    art: residentArt,
    primary: true,
  },
  {
    title: 'For project teams',
    text: 'Review evidence, assign field work, track budgets and record what was done and what still needs checking.',
    to: '/login',
    action: 'Explore the workspace',
    art: teamArt,
  },
]

/** Who TerraLink is for: residents who report, and the project team that acts on it. */
export function Roles() {
  return (
    <section aria-labelledby="roles-title" className="bg-slate-50">
      <div className="mx-auto w-full max-w-[1640px] px-10 py-20 sm:px-16 lg:px-20 lg:py-24">
        <Reveal>
          <Eyebrow>Everyone has a role</Eyebrow>
          <h2 id="roles-title" className="mt-5 text-4xl font-bold leading-[1.05] tracking-[-0.03em] text-brand-700 sm:text-5xl">
            Local knowledge. Coordinated work.
          </h2>
          <p className="mt-6 max-w-xl text-[15px] leading-7 text-slate-600">
            Together, residents and project teams turn what people see at the water into action that protects it.
          </p>
        </Reveal>

        <div className="mt-12 grid gap-6 lg:grid-cols-2">
          {ROLES.map(({ title, text, to, action, art, primary }, index) => (
            <Reveal key={title} delay={index * 120}>
              <article
                className={cn(
                  'relative flex h-full min-h-[320px] flex-col overflow-hidden rounded-3xl border border-slate-200',
                  primary ? 'bg-[#e9f1f1]' : 'bg-white',
                )}
              >
                <div className="relative z-10 flex flex-col items-start p-7 sm:max-w-[62%] sm:p-9">
                  <h3 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h3>
                  <p className="mt-3 text-[15px] leading-7 text-slate-600">{text}</p>
                  <Link
                    to={to}
                    className={cn(
                      'mt-7 inline-flex h-12 items-center gap-2 rounded-lg px-6 text-[15px] font-semibold transition',
                      primary
                        ? 'bg-brand-700 text-white shadow-sm hover:bg-brand-800'
                        : 'border border-slate-300 bg-white text-slate-800 hover:border-brand-600 hover:text-brand-700',
                    )}
                  >
                    {action} <ArrowUpRight size={16} />
                  </Link>
                </div>
                <img
                  src={art}
                  alt=""
                  loading="lazy"
                  className="pointer-events-none mt-auto h-48 w-auto max-w-none self-end sm:absolute sm:bottom-0 sm:right-0 sm:h-full"
                />
              </article>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}
