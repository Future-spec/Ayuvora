import { useState } from 'react'
import MapView from './components/MapView'
import { Signals, Upload, Sandbox, Alert, Forecast, Priority } from './components/Panels'
import { STATS, COLORS } from './services/data'

export default function App() {
  const [selected, setSelected] = useState('Andheri')
  return (
    <main className="flex flex-col gap-3 bg-[#ece9f7] p-3 text-slate-800 lg:grid lg:h-screen lg:grid-cols-[280px_1fr_300px]">
      <div className="flex flex-col gap-3 lg:overflow-y-auto">
        <header className="rounded-xl bg-white p-3 shadow-md">
          <h1 className="text-3xl font-black text-[#201c4a]">Ayuvora</h1>
          <p className="text-sm font-semibold">Detect early. Explain why. Test the response.</p>
          <p className="text-xs text-slate-500">Simulated, anonymized data, Mumbai</p>
        </header>
        <Signals />
        <Upload />
        <Sandbox />
      </div>

      <div className="order-first flex min-w-0 flex-col gap-3 lg:order-none">
        <div className="flex flex-wrap justify-around gap-2 rounded-xl bg-white p-2 shadow-md">
          {STATS.map(([value, label]) => (
            <div key={label} className="text-center">
              <b className="block text-lg text-[#201c4a]">{value}</b>
              <span className="text-xs text-slate-500">{label}</span>
            </div>
          ))}
        </div>
        <div className="isolate h-[60vh] overflow-hidden rounded-xl lg:h-auto lg:min-h-0 lg:flex-1">
          <MapView selected={selected} onSelect={setSelected} />
        </div>
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-white p-2 text-xs">
          {['watch', 'medium', 'high'].map((level) => (
            <span key={level} className="flex items-center gap-1 capitalize">
              <i className="h-3 w-3 rounded-full" style={{ background: COLORS[level] }} />{level}
            </span>
          ))}
          <span className="ml-auto">Assists doctors and authorities, never replaces them</span>
        </div>
      </div>

      <div className="flex flex-col gap-3 lg:overflow-y-auto lg:*:grow">
        <Alert name={selected} />
        <Forecast />
        <Priority />
      </div>
    </main>
  )
}
