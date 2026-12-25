/**
 * Request examples for one endpoint, in curl, JavaScript and Python, written from the endpoint list and the shape of each
 * request (query parameters and body fields) that server/scripts/export_api_list.py saves from the API's own OpenAPI
 * description. Plain functions, no React, so the Node tests run them.
 */
import API_LIST from './apiList.json' with { type: 'json' }

export const PLACEHOLDER_ORIGIN = 'https://YOUR-TERRALINK-SERVER'
const SAMPLE = { string: 'text', integer: 1, number: 1.5, boolean: true, array: [], object: {} }

/** The server's address without /api/v1 (the paths carry it), or a placeholder when the page has no server. */
export function apiOrigin(apiUrl) {
  return apiUrl ? apiUrl.replace(/\/+$/, '').replace(/\/api\/v\d+$/, '') : PLACEHOLDER_ORIGIN
}

export function requestShape(endpoint, requests = API_LIST.requests) {
  return requests?.[`${endpoint.method} ${endpoint.path}`] ?? { query: [], body: null }
}

export function pathParams(path) {
  return [...String(path).matchAll(/\{(\w+)\}/g)].map((match) => match[1])
}

/** What a request body would hold: the required fields (all of them when none is required), files left to the upload. */
function sampleBody(fields) {
  const used = fields.some((field) => field.required) ? fields.filter((field) => field.required) : fields
  return used.map((field) => [field.name, field.type, SAMPLE[field.type] ?? 'text'])
}

const json = (value) => JSON.stringify(value)
function python(value) {
  if (value === true) return 'True'
  if (value === false) return 'False'
  if (value === null) return 'None'
  if (Array.isArray(value)) return `[${value.map(python).join(', ')}]`
  if (typeof value === 'object') return `{${Object.entries(value).map(([k, v]) => `${json(k)}: ${python(v)}`).join(', ')}}`
  return json(value)
}

/**
 * The three examples for one endpoint. A path parameter becomes a capital placeholder ({report_id} → REPORT_ID), a
 * required query parameter is added the same way, a signed-in endpoint sends the token, a JSON body carries its required
 * fields and a form sends its files.
 */
export function requestExamples(endpoint, { apiUrl = '' } = {}) {
  const shape = requestShape(endpoint)
  const query = shape.query.filter((param) => param.required)
  const url = `${apiOrigin(apiUrl)}${endpoint.path.replace(/\{(\w+)\}/g, (_, name) => name.toUpperCase())}${query.length ? `?${query.map((param) => `${param.name}=${param.name.toUpperCase()}`).join('&')}` : ''}`
  const method = endpoint.method
  const auth = endpoint.access !== 'public'
  const body = shape.body
  const fields = body ? sampleBody(body.fields) : []
  const files = body?.kind === 'form' ? body.fields.filter((field) => field.type === 'file') : []
  const plain = body?.kind === 'form' ? fields.filter(([, type]) => type !== 'file') : []
  const data = body?.kind === 'json' ? Object.fromEntries(fields.map(([name, , value]) => [name, value])) : null
  const answers = method !== 'DELETE'

  const curl = [`curl${method === 'GET' ? '' : ` -X ${method}`} '${url}'`]
  if (auth) curl.push(`  -H "Authorization: Bearer $TERRALINK_TOKEN"`)
  if (data) curl.push(`  -H 'Content-Type: application/json'`, `  -d '${json(data)}'`)
  for (const file of files) curl.push(`  -F '${file.name}=@photo.jpg'`)
  for (const [name, , value] of plain) curl.push(`  -F '${name}=${value}'`)

  const js = []
  if (body?.kind === 'form') {
    js.push('const form = new FormData()')
    for (const file of files) js.push(`form.append('${file.name}', fileInput.files[0])`)
    for (const [name, , value] of plain) js.push(`form.append('${name}', ${json(String(value))})`)
    js.push('')
  }
  const options = []
  if (method !== 'GET') options.push(`  method: '${method}',`)
  const headers = [auth && 'Authorization: `Bearer ${token}`', data && "'Content-Type': 'application/json'"].filter(Boolean)
  if (headers.length) options.push(`  headers: { ${headers.join(', ')} },`)
  if (data) options.push(`  body: JSON.stringify(${json(data)}),`)
  if (body?.kind === 'form') options.push('  body: form,')
  js.push(options.length ? `const response = await fetch('${url}', {\n${options.join('\n')}\n})` : `const response = await fetch('${url}')`)
  js.push('if (!response.ok) throw new Error(`TerraLink answered ${response.status}`)')
  if (answers) js.push('const data = await response.json()')

  const py = ['import httpx', '']
  const args = [`    "${url}",`]
  if (auth) args.push('    headers={"Authorization": f"Bearer {token}"},')
  if (data) args.push(`    json=${python(data)},`)
  if (files.length) args.push(`    files={${files.map((file) => `"${file.name}": open("photo.jpg", "rb")`).join(', ')}},`)
  if (plain.length) args.push(`    data=${python(Object.fromEntries(plain.map(([name, , value]) => [name, String(value)])))},`)
  py.push(`response = httpx.${method.toLowerCase()}(\n${args.join('\n')}\n)`, 'response.raise_for_status()')
  if (answers) py.push('print(response.json())')

  return { url, curl: curl.join(' \\\n'), javascript: js.join('\n'), python: py.join('\n'), shape, params: pathParams(endpoint.path) }
}

/** Can the reader send this request from the page? Only a public GET with nothing to fill in, and only with a server. */
export function canTry(endpoint, apiUrl) {
  return Boolean(apiUrl) && endpoint.method === 'GET' && endpoint.access === 'public' && !pathParams(endpoint.path).length && !requestShape(endpoint).query.some((param) => param.required)
}
