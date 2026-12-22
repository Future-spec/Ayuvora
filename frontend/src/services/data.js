import { loadCSV } from './csvloader'

export const COLORS = { watch: '#ffc857', medium: '#ff9f1c', high: '#e11d5c', navy: '#201c4a' }

const DATASETS = {
  areas: ['area_metadata.csv', ['area_id', 'area_name', 'latitude', 'longitude', 'population_estimate']],
  clinics: ['clinic_reports.csv', ['date', 'area_id', 'clinic_visits', 'fever_cases', 'respiratory_cases', 'diarrhoea_cases']],
  pharmacies: ['pharmacy_sales.csv', ['date', 'area_id', 'fever_medicine_units', 'ors_units', 'cough_cold_medicine_units', 'mosquito_repellent_units']],
  weather: ['weather_data.csv', ['date', 'area_id', 'temperature_c', 'rainfall_mm', 'humidity_percent']],
  mobility: ['mobility_data.csv', ['week_start', 'origin_area_id', 'destination_area_id', 'estimated_daily_trips', 'distance_km']],
  outbreaks: ['outbreak_reports.csv', ['outbreak_id', 'report_date', 'area_id', 'cases', 'start_date', 'status']],
}

const toNumber = (value) => {
  if (value === null || value === undefined || String(value).trim() === '') return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}
const numeric = (row, field) => toNumber(row[field]) ?? 0
const sum = (rows, field) => rows.reduce((total, row) => total + numeric(row, field), 0)
const formatPercent = (value) => Number.isFinite(value) ? `${value >= 0 ? '+' : ''}${Math.round(value)}%` : 'N/A'
const formatCount = (value) => Number(value).toLocaleString('en-US')

function normaliseRows(rows, numericFields) {
  return rows.map((row) => {
    const next = { ...row }
    numericFields.forEach((field) => { next[field] = toNumber(row[field]) })
    return next
  })
}

function latestValidDate(rows, field) {
  return rows.map((row) => row[field]).filter((value) => Number.isFinite(Date.parse(value))).sort().at(-1)
}

function periodRows(rows, field, endDate, daysBack, windowDays) {
  const end = Date.parse(endDate)
  const start = end - (daysBack + windowDays) * 86400000
  const boundary = end - daysBack * 86400000
  return rows.filter((row) => {
    const date = Date.parse(row[field])
    return Number.isFinite(date) && date > start && date <= boundary
  })
}

function changeBetween(rows, field, dateField, endDate, windowDays = 7) {
  const current = periodRows(rows, dateField, endDate, 0, windowDays)
  const previous = periodRows(rows, dateField, endDate, windowDays, windowDays)
  const currentTotal = sum(current, field)
  const previousTotal = sum(previous, field)
  return previousTotal > 0 ? ((currentTotal - previousTotal) / previousTotal) * 100 : null
}

function buildZoneData(areas, clinics, pharmacies, weather, outbreaks) {
  const latestDate = latestValidDate(clinics, 'date')
  return Object.fromEntries(areas.map((area) => {
    const areaClinics = clinics.filter((row) => row.area_id === area.area_id)
    const areaPharmacy = pharmacies.filter((row) => row.area_id === area.area_id)
    const areaWeather = weather.filter((row) => row.area_id === area.area_id && row.date === latestDate).at(-1)
    const areaOutbreaks = outbreaks.filter((row) => row.area_id === area.area_id)
    const clinicChange = changeBetween(areaClinics, 'fever_cases', 'date', latestDate)
    const pharmacyChange = changeBetween(areaPharmacy, 'fever_medicine_units', 'date', latestDate)
    const feverCases = sum(periodRows(areaClinics, 'date', latestDate, 0, 7), 'fever_cases')
    const population = toNumber(area.population_estimate)
    const burden = population ? Math.min(1, (feverCases / population) * 1000) : 0
    const outbreakCases = sum(areaOutbreaks, 'cases')
    const weatherSignal = areaWeather ? Math.min(1, (numeric(areaWeather, 'rainfall_mm') / 50 + numeric(areaWeather, 'humidity_percent') / 200) / 2) : 0
    const components = [
      Number.isFinite(clinicChange) ? Math.min(1, Math.max(0, clinicChange / 200)) : 0,
      Number.isFinite(pharmacyChange) ? Math.min(1, Math.max(0, pharmacyChange / 200)) : 0,
      burden, weatherSignal, outbreakCases > 0 ? Math.min(1, outbreakCases / 200) : 0,
    ]
    const score = Number((components.reduce((total, value) => total + value, 0) / components.length).toFixed(2))
    const level = score >= 0.66 ? 'high' : score >= 0.33 ? 'medium' : 'watch'
    const reasons = [
      ['Fever visits', clinicChange === null ? 'N/A' : formatPercent(clinicChange), Number.isFinite(clinicChange) ? Math.min(100, Math.max(0, clinicChange / 2)) : 0],
      ['Fever medicine', pharmacyChange === null ? 'N/A' : formatPercent(pharmacyChange), Number.isFinite(pharmacyChange) ? Math.min(100, Math.max(0, pharmacyChange / 2)) : 0],
      ['Rainfall / humidity', areaWeather ? `${numeric(areaWeather, 'rainfall_mm')} mm / ${numeric(areaWeather, 'humidity_percent')}%` : 'N/A', Math.round(weatherSignal * 100)],
    ]
    if (outbreakCases > 0) reasons.push(['Reported outbreak cases', formatCount(outbreakCases), Math.min(100, Math.round((outbreakCases / 200) * 100))])
    return [area.area_name, { id: area.area_id, pos: [toNumber(area.latitude), toNumber(area.longitude)], level, score, days: 'N/A', reasons, metrics: { clinicChange, pharmacyChange, feverCases, outbreakCases } }]
  }))
}

function buildSpread(mobility, areas) {
  const names = new Map(areas.map((area) => [area.area_id, area.area_name]))
  const connections = new Set()
  mobility.forEach((row) => {
    const from = names.get(row.origin_area_id)
    const to = names.get(row.destination_area_id)
    if (from && to && from !== to) connections.add([from, to].sort().join('|'))
  })
  return [...connections].map((connection) => connection.split('|'))
}

function buildSignals(clinics, pharmacies, mobility) {
  return [
    ['ER / clinic visits', formatPercent(changeBetween(clinics, 'clinic_visits', 'date', latestValidDate(clinics, 'date')))],
    ['Pharmacy sales', formatPercent(changeBetween(pharmacies, 'fever_medicine_units', 'date', latestValidDate(pharmacies, 'date')))],
    ['Commuter flow', formatPercent(changeBetween(mobility, 'estimated_daily_trips', 'week_start', latestValidDate(mobility, 'week_start'), 7))],
    ['Lab positivity', 'N/A'],
  ]
}

function buildStats(datasets, zones) {
  const { clinics, pharmacies, weather, mobility, outbreaks } = datasets
  const signalCount = clinics.length + pharmacies.length + weather.length + mobility.length + outbreaks.length
  const activeAlerts = Object.values(zones).filter((zone) => zone.level === 'high').length
  return [[formatCount(signalCount), 'Signals fused'], [String(activeAlerts), 'Active alerts'], ['N/A', 'Earlier than labs'], ['N/A', 'Bed shortage'], ['N/A', 'Precision / recall']]
}

export async function loadDashboardData() {
  const entries = await Promise.all(Object.entries(DATASETS).map(async ([key, [file, columns]]) => [key, await loadCSV(file, columns)]))
  const raw = Object.fromEntries(entries)
  const datasets = {
    areas: normaliseRows(raw.areas, ['latitude', 'longitude', 'population_estimate']),
    clinics: normaliseRows(raw.clinics, ['clinic_visits', 'fever_cases', 'respiratory_cases', 'diarrhoea_cases', 'dengue_suspected', 'malaria_suspected']),
    pharmacies: normaliseRows(raw.pharmacies, ['fever_medicine_units', 'ors_units', 'cough_cold_medicine_units', 'mosquito_repellent_units']),
    weather: normaliseRows(raw.weather, ['temperature_c', 'rainfall_mm', 'humidity_percent']),
    mobility: normaliseRows(raw.mobility, ['week_number_in_dataset', 'estimated_daily_trips', 'distance_km']),
    outbreaks: normaliseRows(raw.outbreaks, ['cases', 'deaths']),
  }
  const zones = buildZoneData(datasets.areas, datasets.clinics, datasets.pharmacies, datasets.weather, datasets.outbreaks)
  return { COLORS, ZONES: zones, SPREAD: buildSpread(datasets.mobility, datasets.areas), STATS: buildStats(datasets, zones), SIGNALS: buildSignals(datasets.clinics, datasets.pharmacies, datasets.mobility), datasets }
}
