import { useEffect, useState, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer,
} from 'recharts'
import PageShell from '../components/PageShell.jsx'
import { getLatestVitals, getVitalsHistory, getVitalsStatus } from '../services/api.js'

const POLL_INTERVAL = 3000  // ms — matches ESP32 send interval

const cardStyle  = { background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '1rem' }
const alertStyle = { background: 'rgba(239,68,68,0.12)',   border: '1px solid rgba(239,68,68,0.35)',  borderRadius: '0.75rem' }
const warnStyle  = { background: 'rgba(245,158,11,0.10)',  border: '1px solid rgba(245,158,11,0.3)',  borderRadius: '0.75rem' }
const simStyle   = { background: 'rgba(139,92,246,0.12)',  border: '1px solid rgba(139,92,246,0.35)', borderRadius: '0.75rem' }

// ── Source badge ──────────────────────────────────────────────
function SourceBadge({ source }) {
  if (!source) return null
  if (source === 'simulated') {
    return (
      <span className="text-xs font-bold px-2 py-0.5 rounded-full"
        style={{ background: 'rgba(139,92,246,0.2)', color: '#c4b5fd' }}>
        SIM
      </span>
    )
  }
  if (source === 'real') {
    return (
      <span className="text-xs font-bold px-2 py-0.5 rounded-full"
        style={{ background: 'rgba(52,211,153,0.2)', color: '#34d399' }}>
        REAL
      </span>
    )
  }
  return null
}

// ── Vital card ────────────────────────────────────────────────
function VitalCard({ icon, label, value, unit, normal, color, alert, warning, warningMsg, source, isHrOrSpo2 }) {
  const hasAlert   = !!alert
  const hasWarn    = !hasAlert && !!warning
  const isSimulated = source === 'simulated' && isHrOrSpo2

  return (
    <div className="p-5 flex flex-col gap-3 transition-all duration-300"
      style={{
        ...cardStyle,
        borderColor: hasAlert
          ? 'rgba(239,68,68,0.5)'
          : isSimulated
            ? 'rgba(139,92,246,0.4)'
            : hasWarn
              ? 'rgba(245,158,11,0.4)'
              : color + '33',
        boxShadow: hasAlert
          ? '0 0 18px rgba(239,68,68,0.15)'
          : `0 0 12px ${color}18`,
      }}>
      <div className="flex items-center justify-between">
        <span className="text-2xl">{icon}</span>
        {hasAlert
          ? <span className="text-xs font-bold px-2 py-0.5 rounded-full animate-pulse"
              style={{ background: 'rgba(239,68,68,0.2)', color: '#f87171' }}>ALERT</span>
          : isSimulated
            ? <span className="text-xs font-bold px-2 py-0.5 rounded-full"
                style={{ background: 'rgba(139,92,246,0.2)', color: '#c4b5fd' }}>SIMULATED</span>
            : hasWarn
              ? <span className="text-xs font-bold px-2 py-0.5 rounded-full"
                  style={{ background: 'rgba(245,158,11,0.2)', color: '#fbbf24' }}>UNVALIDATED</span>
              : value != null
                ? <span className="text-xs font-semibold px-2 py-0.5 rounded-full"
                    style={{ background: color + '22', color }}>LIVE</span>
                : <span className="text-xs text-slate-500">—</span>
        }
      </div>
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">{label}</p>
        <div className="flex items-end gap-1.5">
          <span className="text-3xl font-black"
            style={{ color: hasAlert ? '#f87171' : value != null ? color : '#475569' }}>
            {value != null ? value : '—'}
          </span>
          {value != null && <span className="text-sm text-slate-400 mb-1">{unit}</span>}
        </div>
        <p className="text-xs text-slate-500 mt-1">{normal}</p>
        {isSimulated && (
          <p className="text-xs mt-1" style={{ color: '#c4b5fd' }}>
            Random value — software test only. Not from sensor.
          </p>
        )}
        {hasWarn && warningMsg && !isSimulated && (
          <p className="text-xs mt-1" style={{ color: '#fbbf24' }}>{warningMsg}</p>
        )}
      </div>
    </div>
  )
}

// ── Sparkline ─────────────────────────────────────────────────
function Sparkline({ data, dataKey, color, label }) {
  if (!data?.length) return null
  const chartData = [...data].reverse()
    .map((d, i) => ({
      i,
      value: d[dataKey],
      time: d.timestamp
        ? new Date(d.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
        : '',
    }))
    .filter(d => d.value != null)

  if (!chartData.length) return null

  return (
    <div className="p-4" style={cardStyle}>
      <p className="text-xs font-semibold uppercase tracking-wider mb-3" style={{ color }}>
        {label} trend
      </p>
      <ResponsiveContainer width="100%" height={80}>
        <AreaChart data={chartData} margin={{ top: 4, right: 4, left: -28, bottom: 0 }}>
          <defs>
            <linearGradient id={`grad-${dataKey}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%"  stopColor={color} stopOpacity={0.25} />
              <stop offset="95%" stopColor={color} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
          <XAxis dataKey="time" tick={{ fill: '#475569', fontSize: 9 }} tickLine={false} axisLine={false} interval="preserveStartEnd" />
          <YAxis tick={{ fill: '#475569', fontSize: 9 }} tickLine={false} axisLine={false} />
          <Tooltip
            contentStyle={{ background: 'rgba(10,22,40,0.95)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, fontSize: 11 }}
            labelStyle={{ color: '#94a3b8' }}
            itemStyle={{ color }}
          />
          <Area type="monotone" dataKey="value" stroke={color} strokeWidth={2}
            fill={`url(#grad-${dataKey})`} dot={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────
export default function LiveMonitor() {
  const navigate = useNavigate()
  const [latest,       setLatest]       = useState(null)
  const [history,      setHistory]      = useState([])
  const [deviceStatus, setDeviceStatus] = useState(null)
  const [status,       setStatus]       = useState('connecting')
  const [lastSeen,     setLastSeen]     = useState(null)
  const timerRef = useRef(null)

  const fetchData = useCallback(async () => {
    try {
      const [latestRes, histRes, statusRes] = await Promise.all([
        getLatestVitals(),
        getVitalsHistory(30),
        getVitalsStatus(),
      ])
      const data = latestRes?.data
      if (data && Object.keys(data).length > 0) {
        setLatest(data)
        setStatus('live')
        setLastSeen(new Date())
      } else {
        setStatus('offline')
      }
      setHistory(histRes?.data || [])
      setDeviceStatus(statusRes?.status || null)
    } catch {
      setStatus('offline')
    }
  }, [])

  useEffect(() => {
    fetchData()
    timerRef.current = setInterval(fetchData, POLL_INTERVAL)
    return () => clearInterval(timerRef.current)
  }, [fetchData])

  const handleUseForAssessment = () => {
    navigate('/symptom-form', { state: { prefillVitals: latest } })
  }

  const sc = {
    connecting: { color: '#fbbf24', label: 'Connecting…',  dot: 'animate-pulse' },
    live:       { color: '#34d399', label: 'Live',          dot: 'animate-pulse' },
    offline:    { color: '#f87171', label: 'No Device',     dot: '' },
  }[status]

  const hr            = latest?.heartRate
  const sp            = latest?.spo2
  const temp          = latest?.temperature
  const source        = latest?.source || 'unknown'
  const isSimulated   = source === 'simulated'

  // Quality flags from firmware
  const fingerDetected = latest?.fingerDetected
  const spo2ValidFlag  = latest?.spo2Valid
  const tempValid      = latest?.tempValid

  const alerts     = latest?.alerts || []

  // Alerts only matter for real readings
  const hrAlert    = !isSimulated && hr   != null && (hr > 120 || hr < 40)
  const spo2Alert  = !isSimulated && sp   != null && sp < 92
  const tempAlert  = temp != null && (temp > 50 ? temp > 101 : temp > 38.5)

  // Warnings
  const spo2Warn = !isSimulated && sp != null && spo2ValidFlag === false
  const hrWarn   = !isSimulated && hr != null && fingerDetected === false

  return (
    <PageShell
      title="Live Patient Monitor"
      description="Real-time vitals from ESP32 — auto-refreshes every 3 seconds">
      <div className="space-y-6">

        {/* Status bar */}
        <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-2xl"
          style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
          <div className="flex items-center gap-3">
            <span className={`h-2.5 w-2.5 rounded-full ${sc.dot}`} style={{ background: sc.color }} />
            <span className="text-sm font-semibold" style={{ color: sc.color }}>{sc.label}</span>
            {latest?.deviceId && (
              <span className="text-xs text-slate-500 font-mono">· {latest.deviceId}</span>
            )}
            {lastSeen && (
              <span className="text-xs text-slate-500">· Updated {lastSeen.toLocaleTimeString()}</span>
            )}
            {/* Source badge in status bar */}
            {source !== 'unknown' && <SourceBadge source={source} />}
          </div>
          <div className="flex items-center gap-3">
            {/* Finger detection */}
            {latest != null && !isSimulated && (
              <span className="text-xs px-2 py-1 rounded-lg font-semibold"
                style={fingerDetected
                  ? { background: 'rgba(52,211,153,0.15)', color: '#34d399', border: '1px solid rgba(52,211,153,0.3)' }
                  : { background: 'rgba(248,113,113,0.15)', color: '#f87171', border: '1px solid rgba(248,113,113,0.3)' }
                }>
                {fingerDetected ? '👆 Finger detected' : '✋ No finger'}
              </span>
            )}
            <span className="text-xs text-slate-500">Auto-refresh every 3s</span>
            {status === 'live' && (
              <button onClick={handleUseForAssessment} className="btn-primary px-4 py-2 text-xs">
                <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                Use for Assessment
              </button>
            )}
          </div>
        </div>

        {/* Simulated data notice */}
        {isSimulated && (
          <div className="flex items-start gap-3 p-3 rounded-xl" style={simStyle}>
            <span className="text-sm shrink-0">🔬</span>
            <div>
              <p className="text-xs font-bold text-purple-300 mb-1">SOFTWARE TEST MODE — Simulated Data</p>
              <p className="text-xs text-purple-200 leading-relaxed">
                Heart Rate and SpO2 are <strong>randomly generated values</strong> from the ESP32 firmware
                for software testing. They are <strong>not real sensor readings</strong> and must not be
                used for clinical decisions. Temperature is real (DS18B20).
              </p>
            </div>
          </div>
        )}

        {/* SpO2 estimate disclaimer (real but unvalidated) */}
        {!isSimulated && sp != null && (
          <div className="flex items-start gap-3 p-3 rounded-xl" style={warnStyle}>
            <span className="text-sm">ℹ️</span>
            <p className="text-xs text-amber-300 leading-relaxed">
              <strong>SpO2 Disclaimer:</strong> The SpO2 reading is an <em>estimated value</em> using
              the R-ratio method and has <strong>not</strong> been clinically validated.
              Do not use for medical decisions.
            </p>
          </div>
        )}

        {/* Alerts (only shown for real data) */}
        {alerts.length > 0 && !isSimulated && (
          <div className="p-4 space-y-2" style={alertStyle}>
            <p className="text-xs font-bold uppercase tracking-wider text-red-400 mb-2">🚨 Active Alerts</p>
            {alerts.map((a, i) => <p key={i} className="text-sm text-red-300">{a}</p>)}
          </div>
        )}

        {/* Vital cards */}
        <div className="grid gap-4 sm:grid-cols-3">
          <VitalCard
            icon="❤️" label="Heart Rate"
            value={hr} unit="BPM" normal="Normal: 60–100 BPM"
            color="#f87171" alert={hrAlert}
            warning={hrWarn} warningMsg="No finger on sensor"
            source={source} isHrOrSpo2
          />
          <VitalCard
            icon="🫁" label="SpO2"
            value={sp} unit="%" normal="Normal: 95–100%"
            color="#60a5fa" alert={spo2Alert}
            warning={spo2Warn} warningMsg="Estimated — not medically validated"
            source={source} isHrOrSpo2
          />
          <VitalCard
            icon="🌡️" label="Temperature"
            value={temp}
            unit={temp != null && temp > 50 ? '°F' : '°C'}
            normal="Normal: 36.1–37.2°C"
            color="#34d399" alert={tempAlert}
            warning={tempValid === false} warningMsg="Sensor error — check DS18B20 wiring"
            source="real"    /* temperature is always real DS18B20 */
            isHrOrSpo2={false}
          />
        </div>

        {/* Sparklines */}
        {history.length > 1 && (
          <div className="grid gap-4 sm:grid-cols-3">
            <Sparkline data={history} dataKey="heartRate"   color="#f87171" label="Heart Rate" />
            <Sparkline data={history} dataKey="spo2"        color="#60a5fa" label="SpO2" />
            <Sparkline data={history} dataKey="temperature" color="#34d399" label="Temperature (Real)" />
          </div>
        )}

        {/* Offline state */}
        {status === 'offline' && (
          <div className="p-10 text-center" style={cardStyle}>
            <div className="text-5xl mb-4">📡</div>
            <p className="text-white font-semibold mb-2">No ESP32 device connected</p>
            <p className="text-sm text-slate-400 mb-1">
              Make sure your ESP32 is powered on and connected to <strong>AchalS</strong> or <strong>Tuljai</strong> WiFi.
            </p>
            <p className="text-sm text-slate-400 mb-1">
              The backend must be reachable at <code className="text-cyan-400">10.96.173.145:8000</code>.
              Run <code className="text-cyan-400">ipconfig</code> to get the current PC IP and update <code className="text-cyan-400">SERVER_URL</code> in the firmware if it changed.
            </p>
            <p className="text-xs text-slate-500 font-mono mt-3">
              ESP32 POSTs to: <span className="text-cyan-400">POST /esp32/vitals</span>
            </p>
            <div className="mt-4 p-3 rounded-xl text-left text-xs font-mono text-slate-400 mx-auto max-w-sm"
              style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
              {`{\n  "heartRate": 82,     // simulated\n  "spo2": 97,          // simulated\n  "temperature": 29.4, // real DS18B20\n  "deviceId": "ESP32_ROOM_1",\n  "source": "simulated",\n  "fingerDetected": false,\n  "spo2Valid": false,\n  "tempValid": true\n}`}
            </div>
          </div>
        )}

        {/* History table */}
        {history.length > 0 && (
          <div className="p-6" style={cardStyle}>
            <p className="text-white font-semibold mb-4">Recent Readings</p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-white/10">
                    <th className="text-left pb-2 font-semibold">Time</th>
                    <th className="text-center pb-2 font-semibold">HR (BPM)</th>
                    <th className="text-center pb-2 font-semibold">SpO2 (%)</th>
                    <th className="text-center pb-2 font-semibold">Temp (Real)</th>
                    <th className="text-center pb-2 font-semibold">Source</th>
                    <th className="text-left pb-2 font-semibold">Device</th>
                    <th className="text-left pb-2 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {history.slice(0, 15).map((r, i) => {
                    const hasAlert    = r.alerts?.length > 0
                    const rowSimulated = r.source === 'simulated'
                    return (
                      <tr key={i} className="transition-colors hover:bg-white/5"
                        style={hasAlert && !rowSimulated ? { background: 'rgba(239,68,68,0.06)' } : {}}>
                        <td className="py-2 text-slate-400">
                          {r.timestamp ? new Date(r.timestamp).toLocaleTimeString() : '—'}
                        </td>
                        <td className="py-2 text-center font-bold"
                          style={{ color: rowSimulated ? '#c4b5fd' : (r.heartRate > 120 || r.heartRate < 40) ? '#f87171' : '#f9a8d4' }}>
                          {r.heartRate ?? '—'}
                          {rowSimulated && <span className="text-purple-400 ml-1 font-normal">~</span>}
                        </td>
                        <td className="py-2 text-center font-bold"
                          style={{ color: rowSimulated ? '#c4b5fd' : r.spo2 < 92 ? '#f87171' : '#93c5fd' }}>
                          {r.spo2 != null ? `${r.spo2}` : '—'}
                          {rowSimulated && <span className="text-purple-400 ml-1 font-normal">~</span>}
                        </td>
                        <td className="py-2 text-center font-bold" style={{ color: '#6ee7b7' }}>
                          {r.temperature != null
                            ? `${r.temperature}${r.temperature > 50 ? '°F' : '°C'}`
                            : '—'}
                        </td>
                        <td className="py-2 text-center">
                          {rowSimulated
                            ? <span style={{ color: '#c4b5fd', fontWeight: 600 }}>SIM</span>
                            : <span style={{ color: '#34d399', fontWeight: 600 }}>REAL</span>}
                        </td>
                        <td className="py-2 text-slate-500 font-mono">{r.deviceId || '—'}</td>
                        <td className="py-2">
                          {hasAlert && !rowSimulated
                            ? <span className="text-red-400 font-semibold">⚠️ {r.alerts.length}</span>
                            : <span className="text-emerald-400">✓ OK</span>}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              <div className="text-xs text-slate-600 mt-3 space-y-1">
                <p>~ values marked with ~ are simulated (random). Not from physical sensors.</p>
                <p>Temperature column is always real DS18B20 data when tempValid = true.</p>
              </div>
            </div>
          </div>
        )}
      </div>
    </PageShell>
  )
}
