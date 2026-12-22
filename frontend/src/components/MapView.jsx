import { MapContainer, TileLayer, Polygon, Polyline, CircleMarker, Tooltip } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { ZONES, SPREAD, COLORS } from '../services/data'

// Build a hexagon grid and colour each cell by distance to the hotspots.
const R = 0.0085
const STRETCH = 1.058 // keeps hexagons regular at Mumbai's latitude
const HOT = [[19.115, 72.852], [19.085, 72.886], [19.108, 72.898]]

const HEXES = []
for (let row = -8; row <= 8; row++) {
  for (let col = -7; col <= 7; col++) {
    const lat = 19.115 + row * 1.5 * R
    const lng = 72.875 + (col + Math.abs(row % 2) / 2) * Math.sqrt(3) * R * STRETCH
    const d = Math.min(...HOT.map(([a, b]) => Math.hypot(lat - a, (lng - b) / STRETCH)))
    const level = d < 0.022 ? 'high' : d < 0.034 ? 'medium' : d < 0.046 ? 'watch' : null
    if (!level) continue
    const points = [0, 1, 2, 3, 4, 5].map((i) => {
      const angle = (Math.PI / 180) * (60 * i + 30)
      return [lat + R * Math.sin(angle), lng + R * Math.cos(angle) * STRETCH]
    })
    HEXES.push({ id: `${row},${col}`, level, points })
  }
}

export default function MapView({ selected, onSelect }) {
  return (
    <MapContainer center={[19.117, 72.874]} zoom={12} className="h-full w-full">
      <TileLayer
        attribution="&copy; OpenStreetMap contributors"
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {HEXES.map((h) => (
        <Polygon key={h.id} positions={h.points}
          pathOptions={{ color: '#fff', weight: 2, fillColor: COLORS[h.level], fillOpacity: h.level === 'high' ? 0.75 : 0.55 }} />
      ))}
      {SPREAD.map(([from, to]) => (
        <Polyline key={from + to} positions={[ZONES[from].pos, ZONES[to].pos]}
          pathOptions={{ color: COLORS.navy, weight: 3, dashArray: '8 6' }} />
      ))}
      {Object.entries(ZONES).map(([name, z]) => (
        <CircleMarker key={name} center={z.pos} radius={selected === name ? 11 : 8}
          pathOptions={{ color: COLORS.navy, weight: 3, fillColor: '#fff', fillOpacity: 1 }}
          eventHandlers={{ click: () => onSelect(name) }}>
          <Tooltip permanent interactive direction="top" offset={[0, -10]}>
            <b>{name}</b> · {z.level}
          </Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
