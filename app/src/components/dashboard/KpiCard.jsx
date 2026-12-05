import { Link } from 'react-router-dom'

/** A figure in a ledger strip: label, number, one line of context. Rules, not boxes. */
export function KpiCard({ label, value, detail, to }) {
  const content = (
    <>
      <p className="text-[13px] font-medium text-slate-500">{label}</p>
      <p className="mt-1 font-mono text-[28px] font-medium leading-none tracking-tight text-slate-900">{value}</p>
      <p className="mt-2 text-[13px] text-slate-500">{detail}</p>
    </>
  )

  return to ? (
    <Link to={to} className="block border-t border-slate-300 pt-3 transition hover:border-brand-600">
      {content}
    </Link>
  ) : (
    <article className="border-t border-slate-300 pt-3">{content}</article>
  )
}
