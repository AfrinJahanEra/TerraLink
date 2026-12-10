// Resolves what Vite resolves for the frontend: the `@/` alias and imports without a file extension. The icon library
// is replaced by empty stand-ins, since the domain code only names icons and never draws them.
import { existsSync, statSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../app/src')
const ICONS = 'export const Ban = null, Biohazard = null, Fence = null, Ruler = null, Trash2 = null'

const isFile = (candidate) => existsSync(candidate) && statSync(candidate).isFile()

export async function resolve(specifier, context, next) {
  if (specifier === 'lucide-react') return { url: `data:text/javascript,${encodeURIComponent(ICONS)}`, shortCircuit: true }
  let target = null
  if (specifier.startsWith('@/')) target = path.join(SRC, specifier.slice(2))
  else if (specifier.startsWith('.') && context.parentURL?.startsWith('file:')) {
    target = path.resolve(path.dirname(fileURLToPath(context.parentURL)), specifier)
  }
  if (target) {
    for (const candidate of [target, `${target}.js`, path.join(target, 'index.js')]) {
      if (isFile(candidate)) return { url: pathToFileURL(candidate).href, shortCircuit: true }
    }
  }
  return next(specifier, context)
}
