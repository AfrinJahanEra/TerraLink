import { Link } from 'react-router-dom'
import landscape from '@/assets/landing/footer-landscape.svg'
import { Logo } from '@/shared/components/Logo'

// `to` is a page of the app; `href` is a place on this page, an email or another site.
const COLUMNS = [
  {
    title: 'Quick links',
    links: [
      { label: 'Home', to: '/' },
      { label: 'Our approach', href: '#approach' },
      { label: 'Satellite view', href: '#satellite' },
      { label: 'Features', href: '#features' },
      { label: 'Contact', href: 'mailto:afrinera@iut-dhaka.edu' },
    ],
  },
  {
    title: 'Explore',
    links: [
      { label: 'Report a problem', to: '/report' },
      { label: 'Explore reports', to: '/explore' },
      { label: 'Water atlas', to: '/atlas' },
      { label: 'Volunteer with us', to: '/volunteer/signup' },
    ],
  },
  {
    title: 'Project',
    links: [
      { label: 'Documentation', to: '/docs' },
      { label: 'GitHub', href: 'https://github.com/AfrinJahanEra/TerraLink', external: true },
      { label: 'Staff log in', to: '/login' },
      { label: 'Volunteer log in', to: '/volunteer/login' },
    ],
  },
]

const LINK = 'text-[15px] text-white transition hover:text-brand-100 hover:underline underline-offset-4'

/** The landing-page footer: teal, with links above a drawn lake shore. */
export function LandingFooter() {
  return (
    <footer className="relative overflow-hidden bg-brand-600 text-white">
      <div className="relative z-10 mx-auto grid w-full max-w-[1640px] grid-cols-2 gap-x-6 gap-y-10 px-10 pt-16 sm:grid-cols-3 sm:gap-10 sm:px-16 lg:grid-cols-[1.5fr_1fr_1fr_1fr] lg:px-20">
        <div className="col-span-2 sm:col-span-3 lg:col-span-1">
          <Link to="/" aria-label="TerraLink home" className="inline-block">
            <Logo inverse className="h-10" />
          </Link>
          <p className="mt-6 text-sm leading-6 text-white/80">
            © {new Date().getFullYear()} TerraLink. All rights reserved. Powered by MagoByte.
          </p>
        </div>
        {COLUMNS.map(({ title, links }) => (
          <nav key={title} aria-label={title}>
            <p className="text-sm text-white/70">{title}</p>
            <ul className="mt-5 space-y-4">
              {links.map(({ label, to, href, external }) => (
                <li key={label}>
                  {to ? (
                    <Link to={to} className={LINK}>{label}</Link>
                  ) : (
                    <a href={href} className={LINK} {...(external ? { target: '_blank', rel: 'noreferrer' } : {})}>{label}</a>
                  )}
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <img
        src={landscape}
        alt=""
        loading="lazy"
        className="pointer-events-none -mt-4 block h-[140px] w-full object-cover object-right-bottom sm:h-[180px] lg:-mt-20 lg:h-[240px]"
      />
    </footer>
  )
}
