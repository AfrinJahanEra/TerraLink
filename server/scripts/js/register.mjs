// Lets Node run the frontend's pure domain code (app/src/domain, app/src/data) outside Vite, so the backend's tests can
// ask the real JavaScript what it computes. Use: node --import ./server/scripts/js/register.mjs script.mjs
import { register } from 'node:module'

register('./loader.mjs', import.meta.url)
