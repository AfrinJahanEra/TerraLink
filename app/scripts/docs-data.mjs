#!/usr/bin/env node
/**
 * Saves what the /docs page can show when no TerraLink server answers (the Vercel build): facts read from this repository,
 * written to src/features/docs/docsSnapshot.json with the date and commit they were read at.
 *
 *   npm run docs:data
 *
 * - models: the ONNX models in ml/models.json (role, measured results, licence). The weights are not in git, so this says
 *   what the server runs, not what is installed somewhere.
 * - features: which parts of the product work in the demo build and which need the server. This is a judgement written
 *   below, next to the reason for each one; change it when a feature moves.
 *
 * Run it after changing ml/models.json or the list below. The page labels everything from this file as saved, with its date.
 */
import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const APP = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const ROOT = resolve(APP, '..')
const TARGET = resolve(APP, 'src/features/docs/docsSnapshot.json')

// status: demo = works in the demo build, saved = the demo shows results the server saved, server = needs the server.
// Names match the server's own feature list (server/app/services/docs.py) so the two read the same.
const FEATURES = [
  // The demo has no accounts: a visitor picks a role and the records live in their browser.
  { name: 'Database and sign-in', status: 'server', detail: 'PostgreSQL with PostGIS and Supabase Auth on the server. The demo keeps sample records in your browser.' },
  // Reports, review, tasks, budgets and meetings all run in the browser with the sample data.
  { name: 'Reports, tasks and budgets', status: 'demo', detail: 'The whole workflow, with sample data, in your browser.' },
  // features/community/services/wasteDetection.js: a simpler check than the trained model.
  { name: 'Waste detection on phone photos', status: 'demo', detail: 'A simpler check runs in the browser here. The server runs RF-DETR Nano.' },
  // public/atlas/lakes/*.json hold the segmenter's monthly output for four lakes.
  { name: 'Satellite waste segmentation', status: 'saved', detail: 'Monthly results for four lakes are saved in the atlas. New runs need the server.' },
  // features/compare/services/sentinel.js reads Sentinel-2 from Earth Search straight from the browser.
  { name: 'Satellite water measurement', status: 'demo', detail: 'Sentinel-2 NDWI, read from Earth Search by your browser.' },
  { name: 'Dynamic World cross-check', status: 'server', detail: 'Google Earth Engine, a second opinion on water area.' },
  // features/assistant/engine/assistantEngine.js answers from the sample records.
  { name: 'Copilot answers from the database', status: 'demo', detail: 'Rule-based answers in the browser here. The server uses Gemini text-to-SQL.' },
  { name: 'Document search', status: 'server', detail: 'Public PDFs, cited by page.' },
  { name: 'Vision check second opinion', status: 'server', detail: 'OpenRouter, only when the detector finds nothing.' },
  { name: 'Email and calendar invitations', status: 'server', detail: 'SMTP from the server\'s worker.' },
  // public/atlas holds the district and Dhaka files the atlas draws.
  { name: 'Public water atlas', status: 'demo', detail: 'Water in 64 districts, 1985 to 2025, from files that ship with the app.' },
]

/** "Test: mAP50 0.699; image-level F1 0.960, …" stays as written; the licence is cut to its first clause. */
function models() {
  const manifest = JSON.parse(readFileSync(resolve(ROOT, 'ml/models.json'), 'utf8'))
  return Object.entries(manifest.models).map(([key, model]) => {
    const [folder, name] = key.split('/')
    const file = Object.keys(model.files).find((f) => f.endsWith('.onnx'))
    return { name, folder, file, role: model.role, metrics: model.metrics, licence: model.licence.split(/[:;]/)[0].trim() }
  })
}

function commit() {
  try {
    return execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: ROOT, encoding: 'utf8' }).trim()
  } catch {
    return null
  }
}

const snapshot = {
  about: 'Written by app/scripts/docs-data.mjs from this repository. Do not edit; run npm run docs:data.',
  generated_at: new Date().toISOString(),
  commit: commit(),
  features: FEATURES,
  models: models(),
}

writeFileSync(TARGET, `${JSON.stringify(snapshot, null, 2)}\n`)
console.log(`Wrote ${snapshot.features.length} features and ${snapshot.models.length} models to ${TARGET}`)
