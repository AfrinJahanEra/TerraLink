import { Component } from 'react'

/**
 * Catches a crash in what is below it, so one bad record or a graphics failure shows a way out instead of a blank page.
 * `fallback` is what to show instead (null to show nothing); without one, a plain "reload" screen is shown.
 */
export class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { failed: false }
  }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error) {
    console.warn('TerraLink caught a crash and kept the rest of the page:', error)
  }

  render() {
    if (!this.state.failed) return this.props.children
    if ('fallback' in this.props) return this.props.fallback
    return (
      <div role="alert" className="grid min-h-svh place-items-center bg-slate-50 px-6 text-center">
        <div className="max-w-sm">
          <h1 className="text-lg font-semibold text-slate-900">Something went wrong</h1>
          <p className="mt-2 text-sm text-slate-600">Your work is safe. Reload the page to carry on.</p>
          <button type="button" onClick={() => window.location.reload()} className="mt-5 inline-flex h-10 items-center rounded-lg bg-brand-700 px-5 text-sm font-semibold text-white transition hover:bg-brand-800">
            Reload
          </button>
        </div>
      </div>
    )
  }
}
