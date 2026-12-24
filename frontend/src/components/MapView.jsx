
import {
  MapContainer,
  TileLayer,
  Polyline,
  Polygon,
  Tooltip
} from 'react-leaflet'

import {
  latLngToCell,
  cellToBoundary,
  isValidCell
} from 'h3-js'

import 'leaflet/dist/leaflet.css'

const DEFAULT_H3_RESOLUTION = 8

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

export default function MapView({
  selected,
  onSelect,
  zones = {},
  spread = [],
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

      {/* Mobility connections */}
      {spread.map(([from, to]) =>
        zones[from] && zones[to] ? (
          <Polyline
            key={`${from}-${to}`}
            positions={[
              zones[from].pos,
              zones[to].pos
            ]}
            pathOptions={{
              color: colors.navy,
              weight: 3,
              dashArray: '8 6'
            }}
          />
        ) : null
      )}
    </MapContainer>
  )
}
