import { useEffect, useState } from 'react'

// Same required columns as ROLE_COLUMNS in backend/main.py
const COMMON = 'data_origin is_simulated'
const ROLES = [
  ['Areas', 'area_id area_name latitude longitude population_estimate h3_resolution h3_cell area_type'],
  ['Clinic reports', 'date area_id clinic_visits fever_cases respiratory_cases diarrhoea_cases dengue_suspected malaria_suspected'],
  ['Pharmacy sales', 'date area_id fever_medicine_units ors_units cough_cold_medicine_units mosquito_repellent_units'],
  ['Weather', 'date area_id temperature_c rainfall_mm humidity_percent'],
  ['Mobility', 'week_start origin_area_id destination_area_id estimated_daily_trips distance_km'],
  ['Outbreak reports', 'outbreak_id report_date area_id area_name disease cases deaths start_date status'],
].map(([name, columns]) => ({ name, columns: `${columns} ${COMMON}`.split(' ') }))

async function detectRole(file) {
  const bytes = new Uint8Array(await file.slice(0, 4096).arrayBuffer())
  const encoding = bytes[0] === 0xff && bytes[1] === 0xfe ? 'utf-16le' : bytes[0] === 0xfe && bytes[1] === 0xff ? 'utf-16be' : 'utf-8'
  const header = new TextDecoder(encoding).decode(bytes).split(/\r?\n/)[0]
  const found = new Set(header.split(',').map((cell) => cell.replace(/"/g, '').trim()))
  return ROLES.find((role) => role.columns.every((column) => found.has(column)))?.name ?? null
}

function AnalysingBar() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <div className="mt-4" role="status">
      <div className="h-3 overflow-hidden rounded-full bg-[#ece9f7]">
        <div className="h-full w-1/3 rounded-full bg-gradient-to-r from-[#ffc857] via-[#ff9f1c] to-[#e11d5c] motion-safe:animate-[slide_1.4s_ease-in-out_infinite]" />
      </div>
      <p className="mt-2 text-sm font-semibold">Analysing your datasets… {seconds}s</p>
      <style>{'@keyframes slide{from{transform:translateX(-100%)}to{transform:translateX(300%)}}'}</style>
    </div>
  )
}

export default function UploadHero({ files, setFiles, status, error, onAnalyse }) {
  const [dragging, setDragging] = useState(false)
  const [roles, setRoles] = useState({})
  const busy = status === 'Processing'
  const count = files.length

  const addFiles = (list) => {
    const incoming = [...list].filter((file) => file.name.toLowerCase().endsWith('.csv'))
    incoming.forEach(async (file) => {
      const role = await detectRole(file)
      setRoles((current) => ({ ...current, [file.name]: role }))
    })
    setFiles((current) => [
      ...current,
      ...incoming
        .filter((file) => !current.some((item) => item.file.name === file.name))
        .map((file) => ({ file, status: 'Uploaded' })),
    ])
  }

  return (
    <section className="overflow-hidden rounded-xl bg-white shadow-md">
      <div className="h-1.5 bg-gradient-to-r from-[#ffc857] via-[#ff9f1c] to-[#e11d5c]" />
      <div className="p-6">
        <h2 className="text-xl font-black">Upload six datasets</h2>
        <p className="text-sm text-slate-500">CSV files are identified from their column headers</p>

        <label
          onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
          onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false) }}
          onDrop={(event) => { event.preventDefault(); setDragging(false); if (!busy) addFiles(event.dataTransfer.files) }}
          className={`mt-4 block cursor-pointer rounded-lg border-2 border-dashed px-4 py-10 text-center transition-colors focus-within:ring-2 focus-within:ring-[#201c4a] ${dragging ? 'border-[#e11d5c] bg-pink-50' : 'border-indigo-300 hover:border-[#e11d5c] hover:bg-pink-50/40'}`}
        >
          <span className="mx-auto mb-3 inline-block rounded-lg bg-[#201c4a] px-5 py-2 text-sm font-bold text-white">Select CSV files</span>
          <span className="block text-sm text-slate-500">or drag and drop them here</span>
          <input type="file" multiple accept=".csv" disabled={busy} className="sr-only"
            onChange={(event) => { addFiles(event.target.files); event.target.value = '' }} />
        </label>

        <div className="mt-4 flex items-center gap-3">
          <div className="h-3 flex-1 overflow-hidden rounded-full bg-[#ece9f7]">
            <div className="h-full rounded-full bg-gradient-to-r from-[#ffc857] via-[#ff9f1c] to-[#e11d5c] transition-all duration-500" style={{ width: `${Math.min(count / 6, 1) * 100}%` }} />
          </div>
          <span className="text-sm font-bold">{count} of 6</span>
        </div>

        {count > 0 && (
          <ul className="mt-3 divide-y divide-slate-100 text-sm">
            {files.map(({ file }) => (
              <li key={file.name} className="flex items-center gap-3 py-2">
                <span className="min-w-0 flex-1 truncate">{file.name}</span>
                <span className="text-xs text-slate-500">{roles[file.name] === null ? 'Header not recognised' : roles[file.name]}</span>
                <button type="button" disabled={busy} className="text-xs font-bold text-[#e11d5c] hover:underline disabled:opacity-40"
                  onClick={() => setFiles((current) => current.filter((item) => item.file.name !== file.name))}>Remove</button>
              </li>
            ))}
          </ul>
        )}

        {busy ? <AnalysingBar /> : (
          <button type="button" onClick={onAnalyse} disabled={count !== 6}
            className="mt-4 w-full rounded-lg bg-[#201c4a] p-3 font-bold text-white transition-colors hover:bg-[#e11d5c] disabled:cursor-not-allowed disabled:opacity-40">
            Analyse datasets
          </button>
        )}
        {count > 6 && <p className="mt-2 text-sm text-amber-700">Remove {count - 6} to continue. Exactly six files are needed.</p>}
        {error && <p role="alert" className="mt-2 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <p className="mt-3 text-xs text-slate-500">Upload aggregated datasets only. No patient identifiers should be included.</p>
      </div>
    </section>
  )
}
