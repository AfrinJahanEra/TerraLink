import { Award, Camera, Compass, Earth, FileText, HeartHandshake, Inbox, ListChecks, MapIcon, PenLine, Users, Wallet, Waves } from 'lucide-react'
import { Link } from 'react-router-dom'
import { cn } from '@/shared/utils/cn'

const ICONS = { '/community': Inbox, '/sites': Waves, '/tasks': ListChecks, '/map': MapIcon, '/budget': Wallet, '/team': Users, '/report': Camera, '/explore': Compass, '/atlas': Earth, '/volunteers': HeartHandshake, '/volunteer': HeartHandshake, '/volunteer/assignments': ListChecks, '/volunteer/certificates': Award, '/documents': FileText, '/docs/edit': PenLine }

/**
 * The main tabs on phones: a bar along the bottom of the screen, within reach of a thumb.
 * Each tab is an icon with a short label; the open one gets the same pale capsule as the desktop tabs.
 */
export function MobileTabBar({ items }) {
  return (
    <nav aria-label="Primary navigation" className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden">
      <div className="mx-auto flex max-w-md">
        {items.map(({ tab, active }) => {
          const Icon = ICONS[tab.path]
          return (
            <Link
              key={tab.path}
              to={tab.path}
              aria-current={active ? 'page' : undefined}
              className={cn('group relative flex min-w-0 flex-1 flex-col items-center gap-1 pb-2 pt-2 text-[11px] font-semibold transition-colors focus-visible:outline-none', active ? 'text-slate-950' : 'text-slate-500')}
            >
              <span className={cn('grid h-7 w-12 place-items-center rounded-lg transition-colors group-focus-visible:ring-2 group-focus-visible:ring-brand-400', active ? 'bg-slate-900/[0.07]' : 'group-hover:bg-slate-900/[0.04]')}>
                {Icon && <Icon size={19} strokeWidth={active ? 2.2 : 1.8} aria-hidden="true" />}
              </span>
              <span className="max-w-full truncate leading-4">{tab.label}</span>
            </Link>
          )
        })}
      </div>
    </nav>
  )
}
