import { useEffect, useState } from 'react'
import { hasLocalServer } from '@/shared/services/localServer'

/**
 * In the browser-only demo, is the data shared between browsers (the local data server is running) or does each browser keep its
 * own? null while it is being checked. Meaningless with the TerraLink server, where everything is shared.
 */
export function useSharedDemo() {
  const [shared, setShared] = useState(null)
  useEffect(() => {
    let live = true
    hasLocalServer().then((value) => { if (live) setShared(Boolean(value)) })
    return () => { live = false }
  }, [])
  return shared
}
