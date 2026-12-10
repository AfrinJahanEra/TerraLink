/**
 * The Discord bot on its own, for when no Vite dev server is running (the app is served from Vercel and the backend from
 * Docker on this machine): `npm run discord` in server/node. Settings come from server/.env, as for the dev server.
 * It borrows Vite from the app only to load the app's own status and budget rules, so the bot and the pages cannot differ.
 *
 *   npm run discord              run the bot
 *   npm run discord -- --check   read the workspace once and print each lake's state, without signing in to Discord
 */
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { WORKSPACE_FILE } from './paths.js'
import { apiSource, fileSource, usesApi } from './workspaceSource.js'

const serverDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const appDir = path.resolve(serverDir, '..', 'app')

const vitePath = createRequire(path.join(appDir, 'package.json')).resolve('vite')
const { createServer, loadEnv } = await import(pathToFileURL(vitePath).href)
const env = { ...loadEnv('development', serverDir, ''), ...process.env }

const loader = await createServer({
  root: appDir,
  configFile: false, // only the `@/` alias is needed, not the app's plugins
  resolve: { alias: { '@': path.join(appDir, 'src') } },
  server: { middlewareMode: true, hmr: false, watch: null },
  appType: 'custom',
  optimizeDeps: { noDiscovery: true },
})
const loadModule = (id) => loader.ssrLoadModule(id)

if (process.argv.includes('--check')) {
  const source = usesApi(env) ? apiSource({ apiUrl: env.TERRALINK_API_URL, token: env.WORKSPACE_SERVICE_TOKEN }) : fileSource(WORKSPACE_FILE)
  const state = await loadModule('/src/domain/siteState.js')
  const saved = await source.read()
  if (!saved) console.log('There is no workspace to read yet.')
  else {
    const { sites, tasks, communityReports } = state.deriveWorkspace(saved.data)
    console.log(`Read from ${usesApi(env) ? 'the TerraLink API' : 'the local file'}: ${sites.length} lakes, ${tasks.length} tasks, ${communityReports.length} reports.`)
    for (const site of sites) console.log(`  ${site.name}: ${site.status}`)
  }
  await loader.close()
} else {
  const missing = ['DISCORD_TOKEN', 'DISCORD_APP_ID', 'DISCORD_GUILD_ID', 'DISCORD_FORUM_CHANNEL_ID'].filter((key) => !env[key])
  if (missing.length) {
    console.error(`[discord] not started; add ${missing.join(', ')} to server/.env`)
    await loader.close()
    process.exit(1)
  }
  // Loaded here, so `--check` works before `npm install` has fetched discord.js.
  const { start } = await import('./discordBot.js')
  await start(env, loadModule)
}
