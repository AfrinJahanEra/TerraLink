import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useApp } from '@/store/useApp'
import { cn } from '@/shared/utils/cn'
import { ReportPanel } from '@/features/progress-report/ReportPanel'
import { capsule, capsuleRow } from '@/shared/components/capsule'
import { AccountSettings } from '@/features/settings/components/AccountSettings'

/**
 * Report & settings, as one floating page over the workspace, opened from the account menu.
 * The manager gets two tabs, the progress report and settings; a coordinator gets settings only.
 */
export function SettingsSheet({ tab, onTab, onClose }) {
  const { can } = useApp()
  const closeRef = useRef(null)
  const tabs = [can('reports.view') && { id: 'report', label: 'Progress report' }, { id: 'settings', label: 'Settings' }].filter(Boolean)
  const open = tabs.some((item) => item.id === tab) ? tab : tabs[0].id

  useEffect(() => {
    closeRef.current?.focus()
    // Escape closes the page only when nothing is open on top of it.
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && document.querySelectorAll('[role="dialog"][aria-modal="true"]').length === 1) onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKeyDown); document.body.style.overflow = overflow }
  }, [onClose])

  return (
    <div className="fixed inset-0 z-[1150] flex items-center justify-center bg-slate-950/50 sm:p-5" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section role="dialog" aria-modal="true" aria-labelledby="settings-sheet-title" className="flex h-full w-full max-w-5xl animate-fade-in flex-col overflow-hidden bg-slate-50 shadow-pop sm:rounded-2xl">
        <header className="flex shrink-0 items-center gap-2 border-b border-slate-200 bg-white px-3 py-2.5 sm:px-4">
          <h2 id="settings-sheet-title" className={cn(tabs.length > 1 ? 'sr-only' : 'px-2 text-sm font-semibold text-slate-900')}>{tabs.length > 1 ? 'Report and settings' : 'Settings'}</h2>
          {tabs.length > 1 && (
            <div role="tablist" aria-label="Report and settings" className={cn(capsuleRow, 'gap-1')}>
              {tabs.map((item) => (
                <button key={item.id} type="button" role="tab" aria-selected={item.id === open} onClick={() => onTab(item.id)} className={capsule(item.id === open)}>{item.label}</button>
              ))}
            </div>
          )}
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Close" className="ml-auto grid size-9 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-900"><X size={18} /></button>
        </header>

        {open === 'report' ? <ReportPanel /> : <AccountSettings onClose={onClose} />}
      </section>
    </div>
  )
}
