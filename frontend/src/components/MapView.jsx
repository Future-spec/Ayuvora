
import {
  MapContainer,
  TileLayer,
  Polygon,
  Tooltip,
  useMap
} from 'react-leaflet'
import { useEffect } from 'react'

import {
  latLngToCell,
  cellToBoundary,
  isValidCell
} from 'h3-js'

import 'leaflet/dist/leaflet.css'

const DEFAULT_H3_RESOLUTION = 7

function getHexagon(zone) {
  // Prefer the H3 cell supplied by the analytics pipeline.
  if (zone.h3_cell && isValidCell(zone.h3_cell)) {
    return cellToBoundary(zone.h3_cell)
  }

  // Otherwise, generate a cell using the zone's coordinates.
  const [lat, lng] = zone.pos

  const resolution = Number(
    zone.h3_resolution ?? DEFAULT_H3_RESOLUTION
  )

  const validResolution =
    Number.isInteger(resolution) &&
    resolution >= 0 &&
    resolution <= 15

  const cell = latLngToCell(
    lat,
    lng,
    validResolution ? resolution : DEFAULT_H3_RESOLUTION
  )

  return cellToBoundary(cell)
}

function FitZones({ zones }) {
  const map = useMap()
  useEffect(() => {
    const points = Object.values(zones).flatMap((zone) => {
      try { return getHexagon(zone) } catch { return [] }
    })
    if (points.length) map.fitBounds(points, { padding: [20, 20], maxZoom: 14 })
  }, [map, zones])
  return null
}

export default function MapView({
  selected,
  onSelect,
  zones = {},
  colors
}) {
  const center = Object.values(zones)[0]?.pos || [0, 0]

  return (
    <MapContainer
      center={center}
      zoom={12}
      className="h-full w-full"
    >
      <TileLayer
        attribution="&copy; OpenStreetMap contributors"
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitZones zones={zones} />

      {/* H3 hexagonal risk zones */}
      {Object.entries(zones).map(([name, zone]) => (
        <Polygon
          key={name}
          positions={getHexagon(zone)}
          pathOptions={{
            color: colors.navy,
            weight: selected === name ? 4 : 1.5,
            fillColor: colors[zone.level] ?? '#94a3b8',
            fillOpacity: selected === name ? 0.85 : 0.55
          }}
          eventHandlers={{
            click: () => onSelect(name)
          }}
        >
          <Tooltip direction="top">
            <b>{name}</b> · {zone.level}
            <br />
            Score: {
              zone.score != null
                ? (zone.score * 100).toFixed(1)
                : 'N/A'
            }
          </Tooltip>
        </Polygon>
      ))}

    </MapContainer>
  )
}
