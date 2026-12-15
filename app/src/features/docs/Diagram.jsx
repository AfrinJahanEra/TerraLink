import { ArrowDown, ArrowRight } from 'lucide-react'
import { diagramToText } from './parseDiagram'

function Box({ box }) {
  return (
    <div className="min-w-0 flex-1 rounded-xl border border-brand-200 bg-white px-3 py-2.5 text-center shadow-card">
      <p className="text-[13px] font-semibold leading-5 text-slate-900">{box.label}</p>
      {box.detail && <p className="mt-0.5 text-[11.5px] leading-4 text-slate-500">{box.detail}</p>}
    </div>
  )
}

/** Boxes and arrows from a ```diagram block. On a phone each row stacks and its arrows point down. */
export function Diagram({ rows }) {
  return (
    <figure className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-3 sm:p-4 print:break-inside-avoid">
      <figcaption className="sr-only">Diagram: {diagramToText(rows).replace(/\n/g, ' ')}</figcaption>
      <div aria-hidden="true" className="space-y-2">
        {rows.map((row, index) =>
          row.type === 'down' ? (
            <div key={index} className="flex justify-center text-brand-600"><ArrowDown size={18} /></div>
          ) : (
            <div key={index} className="flex flex-col items-stretch gap-1.5 md:flex-row md:items-center md:gap-2 print:flex-row print:items-center">
              {row.boxes.map((box, i) => (
                <div key={i} className="flex min-w-0 flex-1 flex-col items-stretch gap-1.5 md:flex-row md:items-center md:gap-2 print:flex-row print:items-center">
                  {i > 0 && (
                    <>
                      <ArrowRight size={18} className="hidden shrink-0 text-brand-600 md:block print:block" />
                      <ArrowDown size={18} className="mx-auto shrink-0 text-brand-600 md:hidden print:hidden" />
                    </>
                  )}
                  <Box box={box} />
                </div>
              ))}
            </div>
          ),
        )}
      </div>
    </figure>
  )
}
