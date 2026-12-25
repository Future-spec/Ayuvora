export const COLORS = { watch: '#ffc857', medium: '#ff9f1c', high: '#e11d5c', insufficient: '#94a3b8', navy: '#201c4a' }
const configured = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const API = configured || (['localhost', '127.0.0.1'].includes(window.location.hostname) ? 'http://localhost:8000' : window.location.origin)
const TIMEOUT_MS = 180000
async function request(url, options) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS)
  try {
    const response = await fetch(url, { ...options, signal: controller.signal })
    const text = await response.text()
    let payload
    try { payload = JSON.parse(text) } catch { payload = { detail: text.slice(0, 300) || `Server returned ${response.status}` } }
    if (!response.ok) throw new Error(payload.detail || `Request failed (${response.status})`)
    return payload
  } catch (reason) {
    if (reason.name === 'AbortError') throw new Error('The server did not answer in time. Check the API service and try again.', { cause: reason })
    throw new Error(reason.message || 'Network request failed', { cause: reason })
  } finally { clearTimeout(timer) }
}
export async function analyseFiles(files) { const body = new FormData(); files.forEach(({ file }) => body.append('files', file)); return transform(await request(`${API}/api/analysis`, { method: 'POST', body })) }
export async function runSandbox(analysisId, values) { return request(`${API}/api/analysis/${analysisId}/sandbox`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values) }) }
function transform(payload) {
  const zones = Object.fromEntries(Object.entries(payload.zones).map(([name, zone]) => [name, {
    ...zone,
    riskLevel: zone.risk_level || zone.level,
    level: zone.level === 'LOW' ? 'watch' : zone.level === 'MODERATE' ? 'medium' : zone.level === 'INSUFFICIENT_BASELINE' ? 'insufficient' : 'high',
    score: zone.score === null ? null : zone.score / 100,
  }]))
  return {
    ...payload,
    COLORS,
    ZONES: zones,
    SPREAD: payload.edges.map((edge) => [edge.from, edge.to]),
    STATS: [[Object.keys(zones).length, 'Areas analysed'], [Object.values(zones).filter((zone) => zone.riskLevel === 'HIGH' || zone.riskLevel === 'CRITICAL').length, 'High / critical alerts'], [payload.latest_date, 'Latest observation'], [payload.forecast?.available ? `${payload.forecast.horizon_days || '?'}-day` : 'Unavailable', 'Forecast'], ['Heuristic', 'Scoring method']],
    SIGNALS: ['clinic', 'pharmacy', 'mobility', 'weather'].map((key) => [key[0].toUpperCase() + key.slice(1), 'Connected']),
    datasets: {},
    FORECAST: payload.forecast,
  }
}
