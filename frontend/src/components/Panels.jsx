import React from 'react'
import { runSandbox } from '../services/data'
import { riskMetrics, clinicMetrics } from '../services/forecastMetrics'

export function Card({ title, note, children }) { return <section className="flex flex-col rounded-xl bg-white/95 p-3 shadow-md"><h2 className="font-bold text-[#201c4a]">{title}</h2>{note && <p className="mb-2 text-xs text-slate-500">{note}</p>}<div className="flex flex-1 flex-col justify-around">{children}</div></section> }

export function Signals({ signals }) { return <Card title="Early signal engine" note="Signals from the uploaded analysis">{signals.map(([label, value]) => <div key={label} className="flex justify-between py-1 text-sm"><span>{label}</span><b className="text-[#e11d5c]">{value}</b></div>)}</Card> }

export function Upload({ files, setFiles, status, onAnalyse }) { const add = (event) => { const incoming = [...event.target.files].filter((file) => file.name.toLowerCase().endsWith('.csv')); setFiles([...files, ...incoming.filter((file) => !files.some((existing) => existing.file.name === file.name))].map((item) => item.file ? item : ({ file: item, status: 'Uploaded' }))) }; return <Card title="Data input" note="Six CSV roles are identified from their headers"><label className="block cursor-pointer rounded-lg border-2 border-dashed border-indigo-200 p-3 text-center text-sm">Select multiple CSV files<input multiple type="file" accept=".csv" className="sr-only" onChange={add} /></label>{files.map(({ file, status: fileStatus }, index) => <div key={file.name} className="mt-1 flex justify-between gap-1 text-xs"><span className="truncate">{file.name} ({Math.ceil(file.size / 1024)} KB)</span><span>{fileStatus}</span><button className="text-red-600" onClick={() => setFiles(files.filter((_, itemIndex) => itemIndex !== index))}>Remove</button></div>)}<button disabled={files.length !== 6 || status === 'Processing'} onClick={onAnalyse} className="mt-2 rounded-lg bg-[#201c4a] p-2 text-sm font-bold text-white disabled:opacity-40">{status === 'Processing' ? 'Processing…' : 'Analyse datasets'}</button><p className="mt-1 text-xs text-slate-500">{status}</p></Card> }

const INITIAL_SANDBOX = { isolation_zones: [], isolation_intensity: 0, vaccination_zones: [], vaccination_coverage: 0, protection_factor: 0.5, activity_reduction: 0 }

export function Sandbox({ analysisId, zoneNames }) {
  const [values, setValues] = React.useState(INITIAL_SANDBOX)
  const [result, setResult] = React.useState(null)
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState('')
  const update = (key, value) => setValues((current) => ({ ...current, [key]: value }))
  const simulate = async () => {
    setLoading(true); setError('')
    try { setResult(await runSandbox(analysisId, values)) }
    catch (reason) { setError(reason.message || 'Simulation failed') }
    finally { setLoading(false) }
  }
  const reset = () => { setValues(INITIAL_SANDBOX); setResult(null); setError('') }
  return <Card title="Response sandbox" note="Illustrative network-exposure simulation">
    <div className="grid grid-cols-1 gap-2 text-sm">
      <label>Isolation zones
        <select multiple className="mt-1 w-full rounded border p-1 text-xs" value={values.isolation_zones} onChange={(event) => update('isolation_zones', [...event.target.selectedOptions].map((option) => option.value))}>
          {zoneNames.map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
      <label>Isolation intensity
        <input type="range" min="0" max="1" step=".05" value={values.isolation_intensity} onChange={(event) => update('isolation_intensity', Number(event.target.value))} className="w-full" />
        <span className="text-xs">{values.isolation_intensity.toFixed(2)}</span>
      </label>
      <label>Vaccination zones
        <select multiple className="mt-1 w-full rounded border p-1 text-xs" value={values.vaccination_zones} onChange={(event) => update('vaccination_zones', [...event.target.selectedOptions].map((option) => option.value))}>
          {zoneNames.map((name) => <option key={name}>{name}</option>)}
        </select>
      </label>
      <label>Vaccination coverage
        <input type="range" min="0" max="1" step=".05" value={values.vaccination_coverage} onChange={(event) => update('vaccination_coverage', Number(event.target.value))} className="w-full" />
        <span className="text-xs">{values.vaccination_coverage.toFixed(2)}</span>
      </label>
      <label>Assumed protection factor
        <input type="range" min="0" max="1" step=".05" value={values.protection_factor} onChange={(event) => update('protection_factor', Number(event.target.value))} className="w-full" />
        <span className="text-xs">{values.protection_factor.toFixed(2)}</span>
      </label>
      <label>Global activity reduction
        <input type="range" min="0" max="1" step=".05" value={values.activity_reduction} onChange={(event) => update('activity_reduction', Number(event.target.value))} className="w-full" />
        <span className="text-xs">{values.activity_reduction.toFixed(2)}</span>
      </label>
    </div>
    <div className="mt-2 flex gap-2">
      <button onClick={simulate} disabled={loading} className="flex-1 rounded-lg bg-[#201c4a] p-2 text-sm text-white disabled:opacity-40">{loading ? 'Running…' : 'Run Simulation'}</button>
      <button onClick={reset} className="rounded-lg border border-slate-300 p-2 text-sm">Reset Scenario</button>
    </div>
    {error && <p className="mt-2 rounded bg-red-50 p-2 text-sm text-red-700">{error}</p>}
    {result && <div className="mt-3 space-y-2 text-xs">
      <p className="rounded bg-teal-50 p-2 text-teal-800">{result.disclaimer}</p>
      <p>Observation date: {result.observation_date} · Mobility week: {result.mobility_week_start}</p>
      <p>Usable links: {result.validation.usable_links} · Unavailable links: {result.validation.unavailable_links}</p>
      <p className={`rounded p-2 ${result.validation.mobility_status === 'available' ? 'bg-slate-50 text-slate-700' : 'bg-amber-50 text-amber-800'}`}>{result.validation.mobility_message}</p>
      <div className="grid grid-cols-2 gap-2">
        <div className="rounded bg-slate-50 p-2">Baseline exposure: <b>{result.summary.baseline_total_exposure ?? 'N/A'}</b></div>
        <div className="rounded bg-slate-50 p-2">Intervention exposure: <b>{result.summary.intervention_total_exposure ?? 'N/A'}</b></div>
        <div className="rounded bg-slate-50 p-2">Change: <b>{result.summary.absolute_change ?? 'N/A'} ({result.summary.percentage_change == null ? 'N/A' : `${result.summary.percentage_change}%`})</b></div>
        <div className="rounded bg-slate-50 p-2">Trips: <b>{result.summary.baseline_total_trips ?? 'N/A'} → {result.summary.adjusted_total_trips ?? 'N/A'}</b></div>
      </div>
      <details>
        <summary className="cursor-pointer font-bold">Per-zone comparison</summary>
        <div className="mt-1 max-h-48 overflow-auto">
          <table className="w-full text-xs">
            <thead><tr><th className="text-left">Area</th><th>Baseline</th><th>Intervention</th><th>Change %</th></tr></thead>
            <tbody>{result.changes.map((c) => <tr key={c.area_name}><td className="truncate">{c.area_name}</td><td>{c.baseline_exposure ?? 'N/A'}</td><td>{c.intervention_exposure ?? 'N/A'}</td><td>{c.relative_change_percent ?? 'N/A'}</td></tr>)}</tbody>
          </table>
        </div>
      </details>
      <details>
        <summary className="cursor-pointer font-bold">Largest exposure reductions</summary>
        <ul className="mt-1 list-disc pl-5">{result.largest_reductions.length ? result.largest_reductions.map((r) => <li key={r.area_name}>{r.area_name}: {r.reduction} ({r.reduction_percent == null ? 'N/A' : `${r.reduction_percent}%`})</li>) : <li>Exposure calculations unavailable.</li>}</ul>
      </details>
      <details>
        <summary className="cursor-pointer font-bold">Mathematical explanation</summary>
        <p className="mt-1">{result.methodology}</p>
        <p className="mt-1">Baseline contribution = estimated_daily_trips × origin_clinic_score / 100. Adjusted trips = baseline trips × (1 − activity reduction) × isolation multiplier. Susceptibility multiplier = 1 − vaccination coverage × protection factor. Intervention exposure uses adjusted trips, origin clinic scores and destination susceptibility.</p>
      </details>
    </div>}
  </Card>
}

export function Alert({ name, zones }) { const zone = zones[name]; if (!zone) return <Card title="Explainable alert"><p className="text-sm text-slate-500">Select an area on the map.</p></Card>; return <Card title="Explainable alert" note="Deterministic evidence from the rolling robust-anomaly score"><p className="text-lg font-bold text-[#e11d5c]">{name}: {zone.riskLevel}, {zone.score != null ? (zone.score * 100).toFixed(1) : 'N/A'}</p><p className="text-xs">Observation: {zone.date} · baseline days: {zone.baseline_days}</p><div className="mt-2 grid grid-cols-2 gap-1 text-xs">{Object.entries(zone.contributions).map(([key, value]) => <span key={key}>{key}: {value == null ? 'N/A' : `${value} points`}</span>)}</div><details className="mt-2 text-xs"><summary className="cursor-pointer font-bold">Inspect evidence</summary>{zone.reasons.map((reason) => <p key={reason.feature} className="mt-1">{reason.reason}</p>)}</details><p className="mt-2 rounded-lg bg-[#201c4a] p-2 text-xs text-white">{zone.explanation}</p></Card> }

function TimeSeriesChart({ observedDates, observedValues, forecastDates, forecastValues }) {
  const allDates = [...observedDates, ...forecastDates]
  const values = [...observedValues, ...forecastValues].filter((v) => v != null)
  if (!values.length) return null
  const minV = Math.min(...values); const maxV = Math.max(...values); const range = maxV - minV || 1
  const width = 320; const height = 160; const pad = 24
  const total = allDates.length
  const xFor = (i) => pad + (i / Math.max(total - 1, 1)) * (width - 2 * pad)
  const yFor = (v) => height - pad - ((v - minV) / range) * (height - 2 * pad)
  const observedPoints = observedValues.map((v, i) => v == null ? null : `${xFor(i)},${yFor(v)}`).filter(Boolean).join(' ')
  const offset = observedDates.length
  const forecastPoints = forecastValues.map((v, i) => v == null ? null : `${xFor(offset + i)},${yFor(v)}`).filter(Boolean).join(' ')
  return <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-40">
    <line x1={pad} y1={height - pad} x2={width - pad} y2={height - pad} stroke="#cbd5e1" />
    {observedPoints && <polyline points={observedPoints} fill="none" stroke="#201c4a" strokeWidth="2" />}
    {forecastPoints && <polyline points={forecastPoints} fill="none" stroke="#e11d5c" strokeWidth="2" strokeDasharray="4 3" />}
  </svg>
}

export function Forecast({ analysis, selected, zones }) {
  const [view, setView] = React.useState('risk')
  const forecast = analysis?.forecast || analysis?.FORECAST
  const zone = zones?.[selected]
  const areaId = zone?.id
  const riskArea = forecast?.risk?.areas?.[areaId]
  const clinicArea = forecast?.clinic_demand?.areas?.[areaId]
  const riskEvaluation = riskMetrics(riskArea)
  const clinicEvaluation = clinicMetrics(clinicArea)

  if (!analysis) return <Card title="Forecast"><p className="text-sm text-slate-500">Run an analysis to see forecasts.</p></Card>
  if (!forecast || forecast.available === false) {
    return <Card title="Forecast"><p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">{forecast?.error || 'Forecast unavailable.'}</p></Card>
  }

  return <Card title="Forecast" note="Historical and predicted time series">
    <div className="mb-2 flex gap-2 text-xs">
      <button onClick={() => setView('risk')} className={`rounded px-2 py-1 ${view === 'risk' ? 'bg-[#201c4a] text-white' : 'border'}`}>Risk forecast</button>
      <button onClick={() => setView('clinic')} className={`rounded px-2 py-1 ${view === 'clinic' ? 'bg-[#201c4a] text-white' : 'border'}`}>Clinic demand</button>
    </div>
    <p className="mb-2 text-xs text-slate-500">Selected area: {selected}</p>
    {view === 'risk' && (
      riskArea?.status === 'insufficient_history' ? <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">Insufficient history for risk forecast (need at least 28 consecutive daily scores).</p> :
      riskArea?.status !== 'available' ? <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">Risk forecast unavailable.</p> :
      <div className="space-y-2 text-xs">
        <p>Model: <b>{riskArea.model_name}</b></p>
        <p>Current risk: {riskArea.current_risk_score ?? 'N/A'} · Smoothed level: {riskArea.smoothed_level ?? 'N/A'} · Daily trend: {riskArea.daily_trend ?? 'N/A'}</p>
        <p>Highest forecast risk: {riskArea.highest_forecast_risk} ({riskArea.highest_forecast_category})</p>
        <p>Risk escalation: {riskArea.risk_escalation || 'N/A'}</p>
        <p>MAE: {riskEvaluation.mae ?? 'N/A'} · RMSE: {riskEvaluation.rmse ?? 'N/A'} · Windows: {riskEvaluation.windows ?? 'N/A'}</p>
        <TimeSeriesChart observedDates={riskArea.historical.dates} observedValues={riskArea.historical.scores} forecastDates={riskArea.forecast_dates} forecastValues={riskArea.forecast_scores} />
        <p className="text-slate-500">Observed (solid) vs forecast (dashed).</p>
        {riskArea.uncertainty?.available && <p className="text-slate-500">Empirical interval: {riskArea.uncertainty.lower[0]}–{riskArea.uncertainty.upper[0]} … (95%, backtesting residuals; not calibrated).</p>}
        <details>
          <summary className="cursor-pointer font-bold">Predicted classifications</summary>
          <ul className="mt-1 list-disc pl-5">{riskArea.forecast_dates.map((d, i) => <li key={d}>{d}: {riskArea.forecast_scores[i]} ({riskArea.forecast_categories[i]})</li>)}</ul>
        </details>
        <details>
          <summary className="cursor-pointer font-bold">Why this forecast?</summary>
          <p className="mt-1">{riskArea.explanation}</p>
        </details>
      </div>
    )}
    {view === 'clinic' && (
      clinicArea?.status === 'unavailable' ? <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">Clinic demand forecast unavailable.</p> :
      !clinicArea ? <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">No clinic forecast for this area.</p> :
      <div className="space-y-2 text-xs">
        <p className="font-semibold">{clinicArea.label}</p>
        <p>Model: <b>{clinicArea.model_name}</b></p>
        <p>Current visits: {clinicArea.current_visits ?? 'N/A'}</p>
        <p>MAE: {clinicEvaluation.mae ?? 'N/A'} · RMSE: {clinicEvaluation.rmse ?? 'N/A'} · Windows: {clinicEvaluation.windows ?? 'N/A'}</p>
        <TimeSeriesChart observedDates={clinicArea.historical.dates} observedValues={clinicArea.historical.visits} forecastDates={clinicArea.forecast_dates} forecastValues={clinicArea.forecast_visits} />
        <details>
          <summary className="cursor-pointer font-bold">14-day predicted visits</summary>
          <ul className="mt-1 list-disc pl-5">{clinicArea.forecast_dates.map((d, i) => <li key={d}>{d}: {clinicArea.forecast_visits[i]}</li>)}</ul>
        </details>
        <p className="rounded bg-amber-50 p-2 text-amber-800">{clinicArea.hospital_capacity.message}</p>
      </div>
    )}
  </Card>
}

export function Priority({ zones }) { return <Card title="Priority areas" note="Sorted by actual latest risk score">{Object.entries(zones).sort(([, a], [, b]) => (b.score || 0) - (a.score || 0)).map(([name, zone]) => <div key={name} className="flex justify-between py-1 text-sm"><span className="truncate">{name}</span><b>{zone.score != null ? `${(zone.score * 100).toFixed(1)} · ${zone.riskLevel}` : 'N/A'}</b></div>)}</Card> }
