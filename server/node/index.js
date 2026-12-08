import { discordBot } from './src/discordBot.js'
import { localDataServer } from './src/localDataServer.js'

/**
 * The local backend as Vite plugins. app/vite.config.js loads them for `vite` and `vite preview` only, never for a
 * production build: the shared workspace and photo API, email over SMTP, and the Discord bot.
 * `env` holds the server-only settings (SMTP_*, DISCORD_*, APP_URL).
 */
export function localBackend(env = {}) {
  return [localDataServer(env), discordBot(env)]
}
