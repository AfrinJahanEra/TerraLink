import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const appDir = path.dirname(fileURLToPath(import.meta.url))
const serverDir = path.resolve(appDir, '../server')

/**
 * The local backend in server/node (shared workspace, photo uploads, email, Discord bot) runs inside `vite` and
 * `vite preview`, never in a production build. Its settings come from server/.env; app/.env is still read so older
 * setups keep working. Without its packages (`npm install` in server/node) the app falls back to this browser's storage.
 */
async function localBackendPlugins(mode) {
  // The empty prefix loads SMTP_* and DISCORD_* too; only the local backend sees them, never the browser bundle.
  const env = { ...loadEnv(mode, appDir, ''), ...loadEnv(mode, serverDir, '') }
  try {
    const { localBackend } = await import(pathToFileURL(path.join(serverDir, 'node', 'index.js')).href)
    return localBackend(env)
  } catch (error) {
    console.warn(`[terralink] Local backend not started: ${error.message}. Run \`npm install\` in server/node.`)
    return []
  }
}

export default defineConfig(async ({ command, mode }) => ({
  plugins: [react(), tailwindcss(), ...(command === 'serve' ? await localBackendPlugins(mode) : [])],
  // `@/...` points at src/, so imports read the same from any folder.
  resolve: { alias: { '@': path.join(appDir, 'src') } },
  // Uploaded photos and the shared workspace are written at runtime; they must not trigger a reload.
  server: { watch: { ignored: ['**/local-data/**'] } },
}))
