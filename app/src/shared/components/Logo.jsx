import { cn } from '@/shared/utils/cn'

// The logo files live in public/brand (SVG and transparent PNG), so emails and other sites can use them too.
const SOURCES = {
  full: ['/brand/terralink-logo.svg', '/brand/terralink-logo-white.svg'],
  compact: ['/brand/terralink-mark.svg', '/brand/terralink-mark-white.svg'],
}

/**
 * The TerraLink logo: a map pin holding a lake, and the name in IBM Plex Sans. `inverse` is the version for dark
 * backgrounds; the colour version is for white ones. `compact` is the pin alone. Set the height with `className`.
 */
export function Logo({ inverse = false, compact = false, className = 'h-9' }) {
  const src = SOURCES[compact ? 'compact' : 'full'][inverse ? 1 : 0]
  return <img src={src} alt="TerraLink" draggable="false" className={cn('w-auto max-w-none select-none', className)} />
}
