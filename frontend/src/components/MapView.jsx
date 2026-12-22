import { useMemo } from 'react'
import { MapContainer, TileLayer, Polygon, Polyline, CircleMarker, Tooltip } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'

const R = 0.0085
const STRETCH = 1.058 // keeps hexagons regular at Mumbai's latitude

function buildHexes(zones) {
  const points = Object.values(zones).map((zone) => zone.pos)
  const center = points.reduce((total, [lat, lng]) => [total[0] + lat, total[1] + lng], [0, 0]).map((value) => value / points.length)
  const hexes = []
  for (let row = -8; row <= 8; row++) {
    for (let col = -7; col <= 7; col++) {
      const lat = center[0] + row * 1.5 * R
      const lng = center[1] + (col + Math.abs(row % 2) / 2) * Math.sqrt(3) * R * STRETCH
      const nearest = points.reduce((closest, [zoneLat, zoneLng], index) => {
        const distance = Math.hypot(lat - zoneLat, (lng - zoneLng) / STRETCH)
        return distance < closest.distance ? { distance, index } : closest
      }, { distance: Infinity, index: 0 })
      const level = nearest.distance < 0.022 ? Object.values(zones)[nearest.index].level : nearest.distance < 0.046 ? 'watch' : null
      if (!level) continue
      const hexPoints = [0, 1, 2, 3, 4, 5].map((i) => {
        const angle = (Math.PI / 180) * (60 * i + 30)
        return [lat + R * Math.sin(angle), lng + R * Math.cos(angle) * STRETCH]
      })
      hexes.push({ id: `${row},${col}`, level, points: hexPoints })
    }
  }
  return hexes
}

export default function MapView({ selected, onSelect, zones, spread, colors }) {
  const hexes = useMemo(() => buildHexes(zones), [zones])
  const center = Object.values(zones)[0]?.pos || [0, 0]
  return (
    <MapContainer center={center} zoom={12} className="h-full w-full">
      <TileLayer
        attribution="&copy; OpenStreetMap contributors"
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {hexes.map((h) => (
        <Polygon key={h.id} positions={h.points}
          pathOptions={{ color: '#fff', weight: 2, fillColor: colors[h.level], fillOpacity: h.level === 'high' ? 0.75 : 0.55 }} />
      ))}
      {spread.map(([from, to]) => (
        <Polyline key={from + to} positions={[zones[from].pos, zones[to].pos]}
          pathOptions={{ color: colors.navy, weight: 3, dashArray: '8 6' }} />
      ))}
      {Object.entries(zones).map(([name, z]) => (
        <CircleMarker key={name} center={z.pos} radius={selected === name ? 11 : 8}
          pathOptions={{ color: colors.navy, weight: 3, fillColor: '#fff', fillOpacity: 1 }}
          eventHandlers={{ click: () => onSelect(name) }}>
          <Tooltip permanent interactive direction="top" offset={[0, -10]}>
            <b>{name}</b> · {z.level}
          </Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
