export const COLORS = { watch: '#ffc857', medium: '#ff9f1c', high: '#e11d5c', navy: '#201c4a' }
const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
export async function analyseFiles(files) { const body = new FormData(); files.forEach(({ file }) => body.append('files', file)); const response = await fetch(`${API}/api/analysis`, { method: 'POST', body }); const payload = await response.json(); if (!response.ok) throw new Error(payload.detail || 'Analysis failed'); return transform(payload) }
export async function runSandbox(analysisId, values) { const response = await fetch(`${API}/api/analysis/${analysisId}/sandbox`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values) }); const payload = await response.json(); if (!response.ok) throw new Error(payload.detail || 'Simulation failed'); return payload }
function transform(payload) {
  const zones = Object.fromEntries(Object.entries(payload.zones).map(([name, zone]) => [name, {
    ...zone,
    riskLevel: zone.risk_level || zone.level,
    level: zone.level === 'LOW' ? 'watch' : zone.level === 'MODERATE' ? 'medium' : 'high',
    score: zone.score === null ? null : zone.score / 100,
  }]))
  return {
    ...payload,
    COLORS,
    ZONES: zones,
    SPREAD: payload.edges.map((edge) => [edge.from, edge.to]),
    STATS: [[Object.keys(zones).length, 'Areas analysed'], [Object.values(zones).filter((zone) => zone.riskLevel === 'HIGH' || zone.riskLevel === 'CRITICAL').length, 'High / critical alerts'], [payload.latest_date, 'Latest observation'], ['N/A', 'Forecast'], ['Heuristic', 'Scoring method']],
    SIGNALS: ['clinic', 'pharmacy', 'mobility', 'weather'].map((key) => [key[0].toUpperCase() + key.slice(1), 'Connected']),
    datasets: {},
    FORECAST: payload.forecast,
  }
}