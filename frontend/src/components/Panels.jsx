import { useState } from 'react'
import { ZONES, SIGNALS } from '../services/data'

export function Card({ title, note, children }) {
  return (
    <section className="flex flex-col rounded-xl bg-white/95 p-3 shadow-md">
      <h2 className="font-bold text-[#201c4a]">{title}</h2>
      {note && <p className="mb-2 text-xs text-slate-500">{note}</p>}
      <div className="flex flex-1 flex-col justify-around">{children}</div>
    </section>
  )
}

const Bar = ({ value, color = '#e11d5c' }) => (
  <div className="h-2 flex-1 rounded bg-slate-200">
    <div className="h-2 rounded" style={{ width: `${value}%`, background: color }} />
  </div>
)

export function Signals() {
  return (
    <Card title="Early signal engine" note="Clinics and pharmacies spike before labs confirm">
      {SIGNALS.map(([label, change]) => (
        <div key={label} className="flex justify-between py-1 text-sm">
          <span>{label}</span><b className="text-[#e11d5c]">{change}</b>
        </div>
      ))}
    </Card>
  )
}

export function Upload() {
  const [file, setFile] = useState('')
  return (
    <Card title="Data input" note="zone, date, source, symptom, count">
      <label className="block cursor-pointer rounded-lg border-2 border-dashed border-indigo-200 p-3 text-center text-sm">
        {file || 'Choose a CSV file'}
        <input type="file" accept=".csv" className="sr-only"
          onChange={(e) => setFile(e.target.files[0]?.name || '')} />
      </label>
    </Card>
  )
}

export function Sandbox() {
  const [vans, setVans] = useState(3)
  const [beds, setBeds] = useState(40)
  const [staff, setStaff] = useState(12)
  const [campaign, setCampaign] = useState(true)
  // Placeholder formula for the demo, not a real model.
  const cut = Math.round(vans * 4 + beds * 0.2 + staff * 0.5 + (campaign ? 8 : 0))
  const sliders = [['Mobile testing vans', vans, setVans, 6], ['Beds shifted to Kurla', beds, setBeds, 60], ['Surge staff', staff, setStaff, 30]]
  return (
    <Card title="What-if response sandbox" note="Test actions before deploying them">
      {sliders.map(([label, value, set, max]) => (
        <label key={label} className="block text-sm">
          <span className="flex justify-between">{label}<b>{value}</b></span>
          <input type="range" min="0" max={max} value={value} className="w-full accent-[#201c4a]"
            onChange={(e) => set(Number(e.target.value))} />
        </label>
      ))}
      <label className="flex justify-between text-sm">
        Awareness campaign
        <input type="checkbox" checked={campaign} onChange={(e) => setCampaign(e.target.checked)} />
      </label>
      <p className="mt-2 rounded-lg bg-teal-50 p-2 text-sm text-teal-700">
        Cases in 14 days <b>-{cut}%</b><br />Bed shortage moves to <b>day {9 + Math.round(cut / 5)}</b>
      </p>
    </Card>
  )
}

export function Alert({ name }) {
  const z = ZONES[name]
  return (
    <Card title="Explainable alert" note="Why this alert fired">
      <p className="text-lg font-bold text-[#e11d5c]">{name}: {z.level} risk, {z.score}</p>
      {z.reasons.map(([label, value]) => (
        <div key={label} className="mt-1 flex items-center gap-2 text-xs">
          <span className="w-40">{label}</span><Bar value={value} />
        </div>
      ))}
      <p className="mt-2 rounded-lg bg-[#201c4a] p-2 text-xs text-white">Suggested: send a testing van and check the water source</p>
    </Card>
  )
}

export function Forecast() {
  return (
    <Card title="14-day case forecast" note="Andheri and Kurla zones against bed capacity">
      <svg viewBox="0 0 200 90" className="w-full" role="img" aria-label="Forecast crosses bed capacity on day 9">
        <line x1="0" y1="35" x2="200" y2="35" stroke="#201c4a" strokeDasharray="3 3" />
        <path d="M0 80 Q70 76 100 50" fill="none" stroke="#201c4a" strokeWidth="2.5" />
        <path d="M100 50 Q150 34 200 15" fill="none" stroke="#e11d5c" strokeWidth="2.5" strokeDasharray="5 4" />
        <circle cx="150" cy="33" r="5" fill="#fff" stroke="#e11d5c" strokeWidth="2.5" />
        <text x="0" y="30" fontSize="8">Bed capacity</text>
        <text x="142" y="48" fontSize="8">Shortage, day 9</text>
      </svg>
    </Card>
  )
}

export function Priority() {
  const rows = [['Andheri', 90, '#e11d5c'], ['Kurla', 70, '#ff9f1c'], ['Powai', 100, '#14b8a6']]
  return (
    <Card title="Hospital priority" note="Days until beds run short">
      {rows.map(([name, value, color]) => (
        <div key={name} className="flex items-center gap-2 py-1 text-sm">
          <span className="w-16">{name}</span><Bar value={name === 'Powai' ? value : value * 0.7} color={color} />
          <b className="w-16 text-right">{ZONES[name].days}</b>
        </div>
      ))}
    </Card>
  )
}
