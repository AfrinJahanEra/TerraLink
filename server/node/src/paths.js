import path from 'node:path'
import { fileURLToPath } from 'node:url'

/** Runtime data of the local backend: the shared workspace, uploaded photos and the Discord thread ids. Not in git. */
export const DATA_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'local-data')
export const UPLOAD_DIR = path.join(DATA_DIR, 'uploads')
export const WORKSPACE_FILE = path.join(DATA_DIR, 'workspace.json')
export const THREADS_FILE = path.join(DATA_DIR, 'discord-threads.json')
