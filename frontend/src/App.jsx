import { useCallback, useEffect, useMemo, useState } from 'react'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

const initialForm = {
  soil_moisture: '24',
  temperature_c: '27',
  humidity: '62',
  crop_type: 'Rice',
}

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  })

  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const body = await response.json()
      detail = body.detail || detail
    } catch {
      // Keep the status message when the server does not return JSON.
    }
    throw new Error(typeof detail === 'string' ? detail : 'Please check the sensor values and try again.')
  }
  return response.json()
}

function Icon({ name, size = 20, ...props }) {
  const paths = {
    leaf: <><path d="M20 4c-7 0-13 2-15 8a6 6 0 0 0 6 8c6-2 8-8 9-16Z"/><path d="M4 20c4-5 7-7 12-10"/></>,
    water: <><path d="M12 3s-6.5 7.4-6.5 12a6.5 6.5 0 0 0 13 0C18.5 10.4 12 3 12 3Z"/><path d="M9 16a3 3 0 0 0 3 3"/></>,
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></>,
    humidity: <><path d="M12 3s-7 7.8-7 12a7 7 0 0 0 14 0c0-4.2-7-12-7-12Z"/><path d="M9 16a3 3 0 0 0 3 3"/></>,
    sprout: <><path d="M12 21v-9"/><path d="M12 12c0-5-3-8-8-8 0 5 3 8 8 8Zm0 3c0-4 3-7 8-7 0 4-3 7-8 7Z"/><path d="M5 21h14"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.6 9a7 7 0 0 1 11.6-2L20 12M4 12l2.8 5a7 7 0 0 0 11.6-2"/></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10"/></>,
    check: <><path d="m5 12 4 4L19 6"/></>,
    cloud: <><path d="M20 16.2A4.5 4.5 0 0 0 18 7.5a6 6 0 0 0-11.5 1.7A4 4 0 0 0 7 17h12"/><path d="m9 20 1-2m4 2 1-2"/></>,
    mail: <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/></>,
    github: <><path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 6v-3.9a3.4 3.4 0 0 0-.9-2.7c3-.3 6.1-1.5 6.1-6.7a5.2 5.2 0 0 0-1.4-3.6 4.8 4.8 0 0 0-.1-3.6S17.5 1.2 15 3a13.3 13.3 0 0 0-7 0C5.5 1.2 4.3 1.5 4.3 1.5a4.8 4.8 0 0 0-.1 3.6A5.2 5.2 0 0 0 2.8 8.7c0 5.2 3.1 6.4 6.1 6.7A3.4 3.4 0 0 0 8 18.1V22"/></>,
    linkedin: <><path d="M4 9v11M4 5v.01M10 20v-6a3 3 0 0 1 6 0v6m0-6a3 3 0 0 1 6 0v6"/><rect x="2" y="2" width="20" height="20" rx="3"/></>,
  }
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" {...props}>
      {paths[name] || paths.leaf}
    </svg>
  )
}

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function MetricCard({ icon, label, value, unit, note, tone }) {
  return (
    <article className="metric-card">
      <div className={`metric-icon ${tone}`}><Icon name={icon} size={19} /></div>
      <p className="metric-label">{label}</p>
      <p className="metric-value">{value}<span>{unit}</span></p>
      <p className="metric-note">{note}</p>
    </article>
  )
}

function App() {
  const [telemetry, setTelemetry] = useState({ latest: null, readings: [] })
  const [advisory, setAdvisory] = useState(null)
  const [form, setForm] = useState(initialForm)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [lastUpdated, setLastUpdated] = useState(null)

  const refresh = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true)
    try {
      const [nextTelemetry, nextAdvisory] = await Promise.all([
        apiRequest('/api/telemetry/latest'),
        apiRequest('/api/advisory'),
      ])
      setTelemetry(nextTelemetry)
      setAdvisory(nextAdvisory)
      setLastUpdated(new Date())
      setError('')
    } catch (err) {
      setError(err.message || 'Could not connect to the AgroSentinel API.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
    const timer = window.setInterval(() => refresh({ quiet: true }), 60_000)
    return () => window.clearInterval(timer)
  }, [refresh])

  const confidence = useMemo(() => {
    if (telemetry.latest && advisory?.forecast_available) return 'High'
    if (telemetry.latest || advisory?.forecast_available) return 'Moderate'
    return 'Limited'
  }, [advisory, telemetry.latest])

  async function runAction(key, path, body, message) {
    setBusy(key)
    setError('')
    setNotice('')
    try {
      await apiRequest(path, body ? { method: 'POST', body: JSON.stringify(body) } : { method: 'POST' })
      await refresh({ quiet: true })
      setNotice(message)
    } catch (err) {
      setError(err.message || 'Could not save this reading.')
    } finally {
      setBusy('')
    }
  }

  function submitManual(event) {
    event.preventDefault()
    runAction('manual', '/api/telemetry', {
      soil_moisture: Number(form.soil_moisture),
      temperature_c: Number(form.temperature_c),
      humidity: Number(form.humidity),
      crop_type: form.crop_type,
    }, 'Reading saved. Advice and field metrics are up to date.')
  }

  function sendPreset(soilMoisture) {
    runAction(
      soilMoisture < 30 ? 'dry' : 'wet',
      '/api/telemetry',
      {
        soil_moisture: soilMoisture,
        temperature_c: 27,
        humidity: 62,
        crop_type: form.crop_type,
      },
      `${soilMoisture < 30 ? 'Dry' : 'Wet'} field reading sent. The irrigation decision has refreshed.`,
    )
  }

  const latest = telemetry.latest
  const readings = (telemetry.readings || []).slice(0, 10)
  const advice = advisory?.advice || 'Waiting for field data'
  const shouldDelay = advice === 'Delay Irrigation'

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#top" aria-label="AgroSentinel home">
          <span className="brand-mark"><Icon name="leaf" size={20} /></span>
          <span>Agro<span className="brand-light">Sentinel</span></span>
        </a>
        <div className="topbar-right">
          <span className={`connection ${error ? 'connection-offline' : ''}`}><i /> {error ? 'API unavailable' : loading ? 'Connecting…' : 'API connected'}</span>
          <button className="icon-button refresh-button" onClick={() => refresh()} aria-label="Refresh dashboard" title="Refresh dashboard">
            <Icon name="refresh" size={18} />
          </button>
        </div>
      </header>

      <main id="top" className="main-content">
        <section className="welcome-row">
          <div>
            <p className="eyebrow">YOUR FIELD, AT A GLANCE</p>
            <h1>Good morning, farmer<span className="period">.</span></h1>
            <p className="welcome-subtitle">Clear conditions. Confident decisions. Healthier crops.</p>
          </div>
          <div className="today-chip"><span className="today-dot" /> Field overview <span className="chip-divider" /> {new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric' }).format(new Date())}</div>
        </section>

        {error && <div className="alert alert-error" role="alert"><span>{error}</span><button onClick={() => refresh()}>Retry</button></div>}
        {notice && <div className="alert alert-success" role="status"><Icon name="check" size={17} />{notice}</div>}

        <section className={`decision-card ${shouldDelay ? 'decision-delay' : 'decision-irrigate'}`} aria-live="polite">
          <div className="decision-copy">
            <div className="decision-kicker"><span className="decision-icon"><Icon name={shouldDelay ? 'cloud' : 'water'} size={18} /></span> TODAY’S IRRIGATION DECISION</div>
            <h2>{loading && !advisory ? 'Checking your field…' : advice}</h2>
            <p className="decision-reason">{advisory?.reasoning?.join(' ') || 'Connect to your field readings to get a rainfall-aware recommendation.'}</p>
            <div className="decision-foot">
              <span className={`confidence confidence-${confidence.toLowerCase()}`}><i /> {confidence} confidence</span>
              <span className="decision-updated"><Icon name="clock" size={15} /> Updated {lastUpdated ? formatDate(lastUpdated) : 'just now'}</span>
            </div>
          </div>
          <div className="rain-card">
            <span className="rain-icon"><Icon name="cloud" size={21} /></span>
            <p className="rain-label">RAIN IN NEXT 48 HOURS</p>
            <p className="rain-value">{advisory?.precipitation_48h_mm == null ? '—' : Number(advisory.precipitation_48h_mm).toFixed(1)}<span>mm</span></p>
            <p className="rain-source">{advisory?.forecast_available ? `${advisory.forecast_source === 'openweathermap' ? 'OpenWeatherMap' : 'Open-Meteo'} forecast` : 'Forecast unavailable'}</p>
          </div>
          <div className="decision-orb orb-one" /><div className="decision-orb orb-two" />
        </section>

        <section className="section-block">
          <div className="section-heading">
            <div><p className="eyebrow">LIVE CONDITIONS</p><h2>Field telemetry</h2></div>
            <span className="sensor-status"><i /> Latest sensor reading</span>
          </div>
          <div className="metrics-grid">
            <MetricCard icon="water" label="Soil moisture" value={latest?.soil_moisture ?? '—'} unit={latest ? '%' : ''} note={latest ? (latest.soil_moisture < 30 ? 'Below target · field is dry' : 'Moisture level looks good') : 'Waiting for a reading'} tone="mint" />
            <MetricCard icon="sun" label="Temperature" value={latest?.temperature_c ?? '—'} unit={latest ? '°C' : ''} note={latest ? 'Ambient field temperature' : 'Waiting for a reading'} tone="amber" />
            <MetricCard icon="humidity" label="Humidity" value={latest?.humidity ?? '—'} unit={latest ? '%' : ''} note={latest ? 'Relative air humidity' : 'Waiting for a reading'} tone="blue" />
            <MetricCard icon="sprout" label="Crop type" value={latest?.crop_type || '—'} unit="" note={latest ? 'Current field crop' : 'Waiting for a reading'} tone="violet" />
          </div>
        </section>

        <section className="section-block controls-section">
          <div className="section-heading">
            <div><p className="eyebrow">FIELD TOOLS</p><h2>Update your field</h2></div>
            <span className="section-caption">Try a sample or enter a sensor reading</span>
          </div>
          <div className="tools-grid">
            <article className="tool-card simulator-card">
              <div className="tool-heading"><span className="tool-icon simulator-icon"><Icon name="refresh" /></span><div><h3>Field simulator</h3><p>Seed a realistic set of sample readings.</p></div></div>
              <button className="button button-primary simulate-button" onClick={() => runAction('simulate', '/api/telemetry/simulate', null, 'Sample field readings added. Dashboard refreshed.')} disabled={Boolean(busy)}>
                {busy === 'simulate' ? <span className="spinner" /> : <Icon name="refresh" size={17} />}
                {busy === 'simulate' ? 'Adding readings…' : 'Simulate Field Reading'}
              </button>
              <div className="preset-area"><p className="preset-label">ONE-TAP SCENARIOS</p><div className="preset-buttons">
                <button className="button button-soft dry-button" onClick={() => sendPreset(18)} disabled={Boolean(busy)}><span className="scenario-dot dry-dot" /> Send dry reading <span>18%</span></button>
                <button className="button button-soft wet-button" onClick={() => sendPreset(58)} disabled={Boolean(busy)}><span className="scenario-dot wet-dot" /> Send wet reading <span>58%</span></button>
              </div></div>
            </article>

            <article className="tool-card manual-card">
              <div className="tool-heading"><span className="tool-icon manual-icon"><Icon name="sprout" /></span><div><h3>Manual sensor reading</h3><p>Send your own field measurements.</p></div></div>
              <form onSubmit={submitManual} className="manual-form">
                <label>Soil moisture <span>(%)</span><input type="number" min="0" max="100" step="0.1" value={form.soil_moisture} onChange={(event) => setForm({ ...form, soil_moisture: event.target.value })} required /></label>
                <label>Temperature <span>(°C)</span><input type="number" min="-50" max="80" step="0.1" value={form.temperature_c} onChange={(event) => setForm({ ...form, temperature_c: event.target.value })} required /></label>
                <label>Humidity <span>(%)</span><input type="number" min="0" max="100" step="0.1" value={form.humidity} onChange={(event) => setForm({ ...form, humidity: event.target.value })} required /></label>
                <label>Crop type<select value={form.crop_type} onChange={(event) => setForm({ ...form, crop_type: event.target.value })}><option>Rice</option><option>Tea</option><option>Maize</option><option>Vegetables</option><option>Wheat</option><option>Other</option></select></label>
                <button className="button button-primary manual-submit" type="submit" disabled={Boolean(busy)}>{busy === 'manual' ? <span className="spinner" /> : <Icon name="arrow" size={16} />}{busy === 'manual' ? 'Sending…' : 'Send reading'}</button>
              </form>
            </article>
          </div>
        </section>

        <section className="section-block history-section">
          <div className="section-heading">
            <div><p className="eyebrow">FIELD ACTIVITY</p><h2>Recent readings</h2></div>
            <span className="section-caption">Latest {Math.min(readings.length, 10)} entries</span>
          </div>
          <div className="history-card">
            <div className="history-table-wrap">
              <table>
                <thead><tr><th>TIME</th><th>SOIL MOISTURE</th><th>TEMPERATURE</th><th>HUMIDITY</th><th>CROP</th></tr></thead>
                <tbody>
                  {readings.map((reading) => <tr key={reading.id}>
                    <td className="reading-time">{formatDate(reading.timestamp)}</td>
                    <td><span className={`soil-pill ${reading.soil_moisture < 30 ? 'soil-dry' : 'soil-good'}`}><i />{Number(reading.soil_moisture).toFixed(1)}%</span></td>
                    <td>{Number(reading.temperature_c).toFixed(1)} °C</td>
                    <td>{Number(reading.humidity).toFixed(1)}%</td>
                    <td><span className="crop-cell"><Icon name="sprout" size={15} />{reading.crop_type}</span></td>
                  </tr>)}
                  {!readings.length && <tr><td className="empty-history" colSpan="5">{loading ? 'Loading field history…' : 'No readings yet. Simulate a sample or send your first reading.'}</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <aside className="creator-card" aria-label="Creator credits">
          <div className="creator-byline"><span>Built by</span><p>Rajiivv Ekka</p></div>
          <nav className="creator-links" aria-label="Creator links">
            <a className="creator-link" href="mailto:rajibekka84@gmail.com" aria-label="Email creator" title="Email"><Icon name="mail" size={16} /></a>
            <a className="creator-link" href="https://github.com/Rajivv7637" target="_blank" rel="noopener noreferrer" aria-label="Creator on GitHub" title="GitHub"><Icon name="github" size={16} /></a>
            <a className="creator-link" href="https://www.linkedin.com/in/rajib-ekka-3344a6419" target="_blank" rel="noopener noreferrer" aria-label="Creator on LinkedIn" title="LinkedIn"><Icon name="linkedin" size={16} /></a>
          </nav>
        </aside>
        <footer className="footer"><span className="footer-brand"><Icon name="leaf" size={15} /> AgroSentinel</span><span>Smarter water decisions start in the field.</span><span className="api-label">API · {API_BASE_URL.replace(/^https?:\/\//, '')}</span></footer>
      </main>
    </div>
  )
}

export default App
