import { useState } from 'react'
import { ArrowLeftRight } from 'lucide-react'

/**
 * Two photos in one frame with a divider to drag: `before` on the left of the line, `after` on the right. The slider is a
 * real range input laid over the frame, so mouse, touch and the arrow keys all move it.
 */
export function BeforeAfter({ before, after, caption, start = 50 }) {
  const [position, setPosition] = useState(start)
  return (
    <figure className="relative aspect-[3/2] w-full select-none overflow-hidden rounded-3xl bg-slate-200 shadow-[0_24px_60px_-30px_rgba(15,23,42,0.45)]">
      <img src={after.src} alt={after.alt} className="absolute inset-0 size-full object-cover" draggable={false} loading="lazy" />
      <img
        src={before.src}
        alt={before.alt}
        className="absolute inset-0 size-full object-cover"
        style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}
        draggable={false}
        loading="lazy"
      />

      <span className="pointer-events-none absolute left-4 top-4 rounded-full bg-slate-950/75 px-3 py-1 text-xs font-semibold text-white backdrop-blur-sm">{before.label}</span>
      <span className="pointer-events-none absolute right-4 top-4 rounded-full bg-slate-950/75 px-3 py-1 text-xs font-semibold text-white backdrop-blur-sm">{after.label}</span>

      <div aria-hidden="true" className="pointer-events-none absolute inset-y-0 z-10 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgba(15,23,42,0.25)]" style={{ left: `${position}%` }}>
        <span className="absolute left-1/2 top-1/2 grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-2 border-white bg-slate-950/70 text-white shadow-lg backdrop-blur-sm">
          <ArrowLeftRight size={18} />
        </span>
      </div>

      <input
        type="range"
        min="0"
        max="100"
        value={position}
        onChange={(event) => setPosition(Number(event.target.value))}
        aria-label={`Move the divider between ${before.label.toLowerCase()} and ${after.label.toLowerCase()}`}
        className="peer absolute inset-0 z-20 size-full cursor-ew-resize touch-pan-y appearance-none opacity-0"
      />
      <span aria-hidden="true" className="pointer-events-none absolute inset-0 z-20 rounded-3xl ring-inset ring-brand-500 peer-focus-visible:ring-4" />

      {caption && (
        <figcaption className="pointer-events-none absolute bottom-4 right-4 z-10 rounded-full bg-slate-950/75 px-3 py-1 text-[11px] text-white/90 backdrop-blur-sm sm:text-xs">{caption}</figcaption>
      )}
    </figure>
  )
}
