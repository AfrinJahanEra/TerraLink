import { CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ReportForm } from '@/features/community/components/ReportForm'
import { Button } from '@/shared/components/Button'
import { useApp } from '@/store/useApp'

function Confirmation({ report, siteName, onAnother }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 text-center shadow-card" aria-live="polite">
      <span className="mx-auto grid size-12 place-items-center rounded-full bg-brand-50 text-brand-700"><CircleCheck size={26} /></span>
      {report.joined ? (
        <>
          <h2 className="mt-4 text-lg font-bold tracking-tight text-slate-950">Thank you, your photo was added</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-600">
            It is now part of report <strong className="font-semibold text-slate-800">{report.id}</strong> for <strong className="font-semibold text-slate-800">{siteName ?? 'this place'}</strong>. You will see its progress under Explore.
          </p>
        </>
      ) : (
        <>
          <h2 className="mt-4 text-lg font-bold tracking-tight text-slate-950">Thank you, your report was sent</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-600">
            Your report for <strong className="font-semibold text-slate-800">{siteName ?? 'this place'}</strong> is number <strong className="font-semibold text-slate-800">{report.id}</strong>. The team will check it soon. You can follow it under Explore.
          </p>
        </>
      )}
      <div className="mt-5 flex flex-col justify-center gap-2 sm:flex-row">
        <Button as={Link} to={`/explore?show=mine&report=${report.id}`}>Follow my report</Button>
        <Button type="button" variant="secondary" onClick={onAnother}>Report another problem</Button>
      </div>
    </section>
  )
}

export function ReportIssuePage() {
  const { sites } = useApp()
  const [searchParams] = useSearchParams()
  const [submitted, setSubmitted] = useState(null)
  const [formKey, setFormKey] = useState(0)

  return (
    <div className="flex flex-1 animate-fade-in flex-col gap-3">
      <h1 className="text-xl font-bold tracking-tight text-slate-950">Report a problem</h1>

      {submitted ? (
        <Confirmation report={submitted} siteName={sites.find((site) => site.id === submitted.siteId)?.name} onAnother={() => { setSubmitted(null); setFormKey((key) => key + 1) }} />
      ) : (
        <ReportForm key={formKey} initialSiteId={searchParams.get('site') ?? ''} onSubmitted={setSubmitted} />
      )}
    </div>
  )
}
