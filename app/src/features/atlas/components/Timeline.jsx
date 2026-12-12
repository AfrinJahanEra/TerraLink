import { Pause, Play, StepBack, StepForward } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/shared/utils/cn'

const iconButton = 'grid size-9 shrink-0 place-items-center rounded-full text-slate-600 transition hover:bg-slate-100 disabled:opacity-40 disabled:hover:bg-transparent'

/**
 * A slider through `steps` ({ id, label }) with play, pause and single steps. Playing stops at the end; pressing play
 * at the end starts again from the beginning. `marks` are a few labels shown under the track.
 */
export function Timeline({ steps, value, onChange, label, speed = 700, className }) {
  const [playing, setPlaying] = useState(false)
  const index = Math.max(0, steps.findIndex((step) => step.id === value))
  const latest = useRef({ index, steps, onChange })
  useEffect(() => { latest.current = { index, steps, onChange } })

  useEffect(() => {
    if (!playing) return undefined
    const timer = window.setInterval(() => {
      const { index: at, steps: list, onChange: change } = latest.current
      if (at >= list.length - 1) {
        setPlaying(false)
        return
      }
      change(list[at + 1].id)
    }, speed)
    return () => window.clearInterval(timer)
  }, [playing, speed])

  function togglePlay() {
    if (!playing && index >= steps.length - 1) onChange(steps[0].id)
    setPlaying((current) => !current)
  }

  const go = (to) => {
    setPlaying(false)
    onChange(steps[Math.min(steps.length - 1, Math.max(0, to))].id)
  }
  const marks = steps.length > 1 ? [0, Math.round((steps.length - 1) / 2), steps.length - 1] : [0]

  return (
    <div className={cn('rounded-2xl border border-slate-200 bg-white px-3 py-2.5 shadow-card sm:px-4', className)}>
      <div className="flex items-center gap-1 sm:gap-2">
        <button type="button" onClick={() => go(index - 1)} disabled={index === 0} aria-label="Step back" className={cn(iconButton, 'hidden sm:grid')}><StepBack size={16} /></button>
        <button type="button" onClick={togglePlay} aria-label={playing ? 'Pause' : 'Play through time'} aria-pressed={playing} className="grid size-10 shrink-0 place-items-center rounded-full bg-brand-700 text-white shadow-sm transition hover:bg-brand-800">
          {playing ? <Pause size={17} /> : <Play size={17} className="translate-x-px" />}
        </button>
        <button type="button" onClick={() => go(index + 1)} disabled={index === steps.length - 1} aria-label="Step forward" className={cn(iconButton, 'hidden sm:grid')}><StepForward size={16} /></button>
        <div className="min-w-0 flex-1 px-1 sm:px-2">
          <input
            type="range"
            min={0}
            max={Math.max(0, steps.length - 1)}
            value={index}
            onChange={(event) => go(Number(event.target.value))}
            aria-label={label}
            aria-valuetext={steps[index]?.label}
            className="h-6 w-full cursor-pointer accent-brand-700"
          />
          <div className="relative mt-0.5 h-4 text-[10px] font-medium text-slate-400">
            {marks.map((mark, position) => (
              <span key={mark} className={cn('absolute top-0', position === 0 ? 'left-0' : position === marks.length - 1 ? 'right-0' : 'left-1/2 -translate-x-1/2')}>{steps[mark]?.label}</span>
            ))}
          </div>
        </div>
        <output aria-live="polite" className="min-w-[4.5rem] shrink-0 text-right text-lg font-bold tabular-nums tracking-tight text-slate-950 sm:min-w-[6.5rem] sm:text-2xl">{steps[index]?.label}</output>
      </div>
    </div>
  )
}
