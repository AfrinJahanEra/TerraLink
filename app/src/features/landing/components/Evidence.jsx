import { CalendarDays, ClipboardCheck, Columns2, UserCheck } from 'lucide-react'
import { cn } from '@/shared/utils/cn'
import { Eyebrow } from './Eyebrow'
import { Reveal } from './Reveal'

const CHECKS = [
  { icon: CalendarDays, title: 'Dated imagery', text: 'The capture date, source and resolution stay visible on every record.' },
  { icon: Columns2, title: 'Comparable scenes', text: 'Check cloud cover, season and coverage before comparing two images.' },
  { icon: UserCheck, title: 'Human verification', text: 'Back a signal with field checks and measurements when needed.' },
  { icon: ClipboardCheck, title: 'Traceable outcomes', text: 'Keep completed work apart from outcomes someone has independently checked.' },
]

/** Why a satellite change is only a reason to look, and what TerraLink does before calling it a problem. */
export function Evidence() {
  return (
    <section aria-labelledby="evidence-title" className="border-t border-slate-200 bg-white">
      <div className="mx-auto grid w-full max-w-[1640px] gap-12 px-10 py-20 sm:px-16 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-16 lg:px-20 lg:py-24">
        <Reveal>
          <Eyebrow>Evidence before conclusions</Eyebrow>
          <h2 id="evidence-title" className="mt-5 text-4xl font-bold leading-[1.05] tracking-[-0.03em] text-brand-700 sm:text-5xl">
            A signal is not proof.
          </h2>
          <p className="mt-6 max-w-md text-[15px] leading-7 text-slate-600">
            Satellite images show changes worth checking. They do not prove pollution, or that the water is safe.
          </p>
        </Reveal>

        <Reveal delay={120}>
          <ul className="grid sm:grid-cols-2 sm:gap-x-10">
            {CHECKS.map(({ icon: Icon, title, text }, index) => (
              <li
                key={title}
                className={cn(
                  'py-6',
                  index === 0 && 'pt-0',
                  index > 0 && 'border-t border-slate-200',
                  index === 1 && 'sm:border-t-0 sm:pt-0',
                )}
              >
                <h3 className="flex items-center gap-3 text-xl font-semibold tracking-tight text-slate-900">
                  <Icon size={22} strokeWidth={1.75} className="shrink-0 text-brand-700" /> {title}
                </h3>
                <p className="mt-3 text-[15px] leading-7 text-slate-600">{text}</p>
              </li>
            ))}
          </ul>
        </Reveal>
      </div>
    </section>
  )
}
