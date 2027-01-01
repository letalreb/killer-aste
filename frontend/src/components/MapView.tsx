import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { MapContainer, TileLayer, useMap } from 'react-leaflet'
import MarkerClusterGroup from 'react-leaflet-cluster'
import L from 'leaflet'
import type { Auction } from '../types/api'
import { getROI, resolveRiskGrade, formatCurrency, getOverallScore } from '../utils/formatters'
import { escapeHtml } from '../utils/escapeHtml'

// Fix Leaflet's broken default icon paths when bundled with Vite
import iconUrl from 'leaflet/dist/images/marker-icon.png'
import iconRetinaUrl from 'leaflet/dist/images/marker-icon-2x.png'
import shadowUrl from 'leaflet/dist/images/marker-shadow.png'
delete (L.Icon.Default.prototype as unknown as Record<string, unknown>)._getIconUrl
L.Icon.Default.mergeOptions({ iconUrl, iconRetinaUrl, shadowUrl })

interface Props {
  readonly auctions: Auction[]
}

// ── Marker colours by deadline urgency ───────────────────────────────────────
// Red = closes within 5 days, amber = within 30, green = later,
// slate = no date. ROI stays readable in the popup.
export function deadlineColor(auction: Auction, now = Date.now()): string {
  const iso = auction.auction_deadline ?? auction.auction_date
  if (!iso) return '#64748b'
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return '#64748b'
  const days = (t - now) / 86_400_000
  if (days < 0) return '#64748b'
  if (days <= 5) return '#dc2626'
  if (days <= 30) return '#f59e0b'
  return '#10b981'
}

function roiColor(roi: number | null): string {
  if (roi == null) return '#64748b'
  if (roi >= 20) return '#059669'
  if (roi >= 10) return '#d97706'
  return '#64748b'
}

export function isApproximate(auction: Auction): boolean {
  const precision = auction.property?.coordinate_precision
  return precision === 'municipality' || precision === 'province'
}

function makeIcon(auction: Auction): L.DivIcon {
  const color = deadlineColor(auction)
  const iso = auction.auction_deadline ?? auction.auction_date
  const days = iso ? (new Date(iso).getTime() - Date.now()) / 86_400_000 : null
  const size = days != null && days >= 0 && days <= 5 ? 15 : 11
  // Approximate (centroid) pins: dashed ring + translucent fill, so they
  // never look like an exact address position.
  const approximate = isApproximate(auction)
  return L.divIcon({
    className: '',
    html: `<div style="
      width:${size}px;height:${size}px;
      background:${escapeHtml(color)}${approximate ? '59' : ''};
      border:2px ${approximate ? 'dashed' : 'solid'} ${approximate ? escapeHtml(color) : 'rgba(255,255,255,0.5)'};
      border-radius:50%;
      box-shadow:0 0 6px ${escapeHtml(color)}88;
    "></div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    popupAnchor: [0, -(size / 2 + 4)],
  })
}

// ── Italy bounds auto-fit ─────────────────────────────────────────────────────
function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap()
  useEffect(() => {
    if (points.length === 0) return
    if (points.length === 1) {
      map.setView(points[0], 13)
      return
    }
    const bounds = L.latLngBounds(points)
    map.fitBounds(bounds, { padding: [40, 40] })
  }, [map, points])
  return null
}

// ── Popup content (plain HTML string — no JSX in Leaflet popups) ─────────────
// Every interpolated value goes through escapeHtml: city/address/province and
// the id come from external sources and must never be injected as raw HTML.
function popupHtml(auction: Auction, roi: number | null): string {
  const prop = auction.property
  const score = getOverallScore(auction)
  const riskGrade = resolveRiskGrade(auction)
  const riskLabel: Record<string, string> = {
    low: 'Basso', medium: 'Medio', high: 'Alto', critical: 'Critico',
  }
  const cityLine = `${prop?.city ?? ''}${prop?.province ? ` (${prop.province})` : ''}`
  const precisionNote =
    prop?.coordinate_precision === 'municipality'
      ? 'Posizione approssimativa (centro comune)'
      : prop?.coordinate_precision === 'province'
        ? 'Posizione approssimativa (centro provincia)'
        : null
  const title = prop?.address ?? prop?.city ?? '—'
  const detailHref = `/auctions/${encodeURIComponent(auction.id)}`
  return `
    <div style="font-family:system-ui,sans-serif;min-width:200px">
      <div style="font-size:11px;color:#64748b;margin-bottom:2px">
        ${escapeHtml(cityLine)}
      </div>
      <div style="font-size:14px;font-weight:600;color:#0f172a;margin-bottom:8px;line-height:1.3">
        ${escapeHtml(title)}
      </div>
      ${precisionNote ? `<div style="font-size:11px;color:#92400e;background:#fef3c7;border-radius:6px;padding:4px 8px;margin-bottom:8px">◎ ${escapeHtml(precisionNote)}</div>` : ''}
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:10px">
        <div style="background:#f1f5f9;border-radius:6px;padding:6px 8px;text-align:center">
          <div style="font-size:9px;color:#64748b;text-transform:uppercase;letter-spacing:.05em">ROI</div>
          <div style="font-size:16px;font-weight:700;color:${escapeHtml(roiColor(roi))}">${escapeHtml(roi != null ? roi.toFixed(1) + '%' : '—')}</div>
        </div>
        <div style="background:#f1f5f9;border-radius:6px;padding:6px 8px;text-align:center">
          <div style="font-size:9px;color:#64748b;text-transform:uppercase;letter-spacing:.05em">Score</div>
          <div style="font-size:16px;font-weight:700;color:#0f172a">${escapeHtml(score)}</div>
        </div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <span style="font-size:12px;color:#64748b">Base asta</span>
        <span style="font-size:13px;font-weight:600;color:#0f172a">${escapeHtml(formatCurrency(auction.base_price))}</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <span style="font-size:12px;color:#64748b">Rischio</span>
        <span style="font-size:11px;font-weight:600;color:#475569">${escapeHtml(riskLabel[riskGrade] ?? riskGrade)}</span>
      </div>
      <a href="${escapeHtml(detailHref)}" style="
        display:block;text-align:center;padding:6px;
        background:#059669;color:#ffffff;border-radius:6px;
        font-size:12px;font-weight:600;text-decoration:none;
      ">Vedi dettaglio →</a>
    </div>
  `
}

// ── Main component ────────────────────────────────────────────────────────────
export function MapView({ auctions }: Props) {
  const navigate = useNavigate()

  // Auctions with a position: exact source coordinates or the declared
  // comune/provincia centroid fallback from the API.  Overlapping
  // centroid pins are grouped by the marker cluster, no fake jitter.
  const mapped = auctions.filter(
    (a) => a.property?.latitude != null && a.property?.longitude != null
  )

  const points: [number, number][] = mapped.map((a) => [
    Number(a.property!.latitude),
    Number(a.property!.longitude),
  ])

  const approximateCount = mapped.filter(isApproximate).length
  const unmappedCount = auctions.length - mapped.length

  return (
    <div className="relative flex-1 min-h-0 rounded-xl overflow-hidden border border-surface-border">
      {(approximateCount > 0 || unmappedCount > 0) && (
        <div className="absolute top-3 right-3 z-[1000] bg-white backdrop-blur text-xs text-slate-600 px-3 py-1.5 rounded-lg border border-surface-border pointer-events-none">
          {mapped.length} su mappa
          {approximateCount > 0 && ` · ${approximateCount} approssimative`}
          {unmappedCount > 0 && ` · ${unmappedCount} senza posizione`}
        </div>
      )}

      {mapped.length === 0 ? (
        <div className="flex items-center justify-center h-full text-slate-500 text-sm">
          Nessuna asta con posizione disponibile
        </div>
      ) : (
        <MapContainer
          center={[41.9, 12.5]}
          zoom={6}
          style={{ height: '100%', width: '100%', background: '#e8eef2' }}
          zoomControl={true}
        >
          {/* Leaflet + OpenStreetMap standard tiles: light theme, no API
              key, no account. Attribution is required by the OSM tile
              usage policy and must stay visible. */}
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            maxZoom={19}
          />

          <FitBounds points={points} />

          <MarkerClusterGroup
            chunkedLoading
            showCoverageOnHover={false}
            maxClusterRadius={50}
            iconCreateFunction={(cluster: { getChildCount: () => number }) => {
              const count = cluster.getChildCount()
              const size = count > 50 ? 44 : count > 10 ? 36 : 28
              return L.divIcon({
                className: '',
                html: `<div style="
                  width:${size}px;height:${size}px;
                  background:rgba(16,185,129,0.85);
                  border:2px solid #ffffff;
                  border-radius:50%;
                  display:flex;align-items:center;justify-content:center;
                  font-size:${size < 36 ? 11 : 13}px;
                  font-weight:700;color:#ffffff;
                  backdrop-filter:blur(4px);
                ">${escapeHtml(count)}</div>`,
                iconSize: [size, size],
                iconAnchor: [size / 2, size / 2],
              })
            }}
          >
            {mapped.map((auction) => {
              const roi = getROI(auction)
              const icon = makeIcon(auction)
              const lat = Number(auction.property!.latitude)
              const lng = Number(auction.property!.longitude)
              // Use L.marker imperatively so we can wire the popup click
              const marker = L.marker([lat, lng], { icon })
              marker.bindPopup(popupHtml(auction, roi), {
                maxWidth: 260,
                className: 'ka-popup',
              })
              marker.on('popupopen', () => {
                // Wire the "Vedi dettaglio" link inside the popup to use React Router
                setTimeout(() => {
                  const link = document.querySelector<HTMLAnchorElement>('.ka-popup a')
                  if (link) {
                    link.addEventListener('click', (e) => {
                      e.preventDefault()
                      navigate(`/auctions/${auction.id}`)
                    })
                  }
                }, 0)
              })
              // Return a React component that wraps the imperative marker
              return (
                <ImperativeMarker
                  key={auction.id}
                  marker={marker}
                  lat={lat}
                  lng={lng}
                />
              )
            })}
          </MarkerClusterGroup>
        </MapContainer>
      )}

      {/* Legend */}
      <div className="absolute bottom-6 left-3 z-[1000] bg-white backdrop-blur rounded-lg border border-surface-border px-3 py-2 space-y-1 pointer-events-none">
        {[
          { color: '#dc2626', label: 'Scade entro 5 giorni' },
          { color: '#f59e0b', label: 'Scade entro 30 giorni' },
          { color: '#10b981', label: 'Scadenza oltre 30 giorni' },
          { color: '#64748b', label: 'Data non disponibile' },
        ].map(({ color, label }) => (
          <div key={label} className="flex items-center gap-2">
            <div className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: color }} />
            <span className="text-[10px] text-slate-600">{label}</span>
          </div>
        ))}
        <div className="flex items-center gap-2">
          <div
            className="w-2.5 h-2.5 rounded-full flex-shrink-0"
            style={{ background: 'rgba(16,185,129,0.35)', border: '2px dashed #10b981' }}
          />
          <span className="text-[10px] text-slate-600">Posizione approssimativa (centro comune/provincia)</span>
        </div>
      </div>
    </div>
  )
}

// ── Thin wrapper that adds an imperative Leaflet marker to the cluster ────────
function ImperativeMarker({
  marker,
}: {
  marker: L.Marker
  lat: number
  lng: number
}) {
  const map = useMap()
  useEffect(() => {
    marker.addTo(map)
    return () => { marker.removeFrom(map) }
  }, [map, marker])
  return null
}
