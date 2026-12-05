import { forwardRef } from 'react'
import { cn } from '../../utils/cn'

const styles = {
  primary: 'bg-brand-600 text-white hover:bg-brand-700 active:bg-brand-800',
  secondary: 'border border-slate-300 bg-transparent text-slate-800 hover:border-slate-900 hover:bg-white',
  ghost: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
}

export const Button = forwardRef(function Button(
  { as: Component = 'button', variant = 'primary', className, children, ...props },
  ref,
) {
  return (
    <Component
      ref={ref}
      className={cn(
        'inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 text-[14px] font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50',
        styles[variant],
        className,
      )}
      {...props}
    >
      {children}
    </Component>
  )
})
