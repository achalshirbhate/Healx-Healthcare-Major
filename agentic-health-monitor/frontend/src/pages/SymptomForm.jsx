import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import PageShell from '../components/PageShell.jsx'
import { analyzeSymptoms } from '../services/api.js'

const API_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const initialForm = {
  name: '', age: '', gender: 'female', symptoms: '',
  duration: '', severity: 'mild', history: '', bp: '', sugar: '', temperature: '',
  heart_rate: '', spo2: '',
}

const cardStyle = { background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '1rem' }
const stepBadge = { background: 'rgba(6,148,162,0.2)', border: '1px solid rgba(22,189,202,0.3)', borderRadius: '0.375rem' }

function Field({ label, required, children }) {
  return (
    <label className="block">
      <span className="label-text mb-2 block">
        {label} {required && <span className="text-brand-400">*</span>}
      </span>
      {children}
    </label>
  )
}

export default function SymptomForm() {
  const { t } = useTranslation()
  const location = useLocation()
  const prefill = location.state?.prefillVitals || null

  const [form, setForm] = useState(() => {
    if (prefill) {
      return {
        ...initialForm,
        temperature: prefill.temperature != null ? String(prefill.temperature) : '',
        heart_rate:  prefill.heartRate   != null ? String(prefill.heartRate)   : '',
        spo2:        prefill.spo2        != null ? String(prefill.spo2)        : '',
      }
    }
    return initialForm
  })
  const [isLoading, setLoading]       = useState(false)
  const [error, setError]             = useState('')
  const [esp32Status, setEsp32Status] = useState(prefill ? 'success' : '')
  const [esp32Meta, setEsp32Meta]     = useState(null)   // { timestamp, stale, secondsOld, deviceId }
  const [refreshing, setRefreshing]   = useState(false)
  const navigate = useNavigate()

  const handleChange = (e) => {
    const { name, value } = e.target
    setForm((c) => ({ ...c, [name]: value }))
  }

  // Shared fetch logic — called by both Auto-fill and Refresh
  const fetchAndFill = async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true)
    else setEsp32Status('loading')

    try {
      const res  = await fetch(`${API_URL}/esp32/vitals/latest`)
      const json = await res.json()
      const data = json?.data || {}

      const anyData = data.temperature != null || data.heartRate != null || data.spo2 != null

      if (!anyData) {
        setEsp32Status('error')
        setEsp32Meta(null)
        return
      }

      setForm((c) => ({
        ...c,
        temperature: data.temperature != null ? String(data.temperature) : c.temperature,
        heart_rate:  data.heartRate   != null ? String(data.heartRate)   : c.heart_rate,
        spo2:        data.spo2        != null ? String(data.spo2)        : c.spo2,
      }))

      setEsp32Meta({
        timestamp:  data.timestamp  || null,
        stale:      json.stale      ?? false,
        secondsOld: json.secondsOld ?? null,
        deviceId:   data.deviceId   || null,
      })
      setEsp32Status(json.stale ? 'stale' : 'success')
    } catch {
      setEsp32Status('error')
      setEsp32Meta(null)
    } finally {
      if (isRefresh) setRefreshing(false)
    }
  }

  const handleEsp32Fill = () => fetchAndFill(false)
  const handleRefresh   = () => { if (!refreshing) fetchAndFill(true) }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const payload = {
        ...form,
        age: Number(form.age),
        heart_rate: form.heart_rate ? Number(form.heart_rate) : null,
        spo2: form.spo2 ? Number(form.spo2) : null,
      }
      const response = await analyzeSymptoms(payload)
      navigate('/follow-up', { state: { form: payload, analysis: response } })
    } catch (err) {
      setError(err.message || t('common.analyzeError'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <PageShell title={t('symptomForm.title')} description={t('symptomForm.description')}>
      <form onSubmit={handleSubmit} className="space-y-6">

        {/* Personal Info */}
        <div className="p-6" style={cardStyle}>
          <h2 className="section-title mb-5 flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center text-brand-400 text-xs font-bold" style={stepBadge}>1</span>
            {t('symptomForm.step1')}
          </h2>
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            <Field label={t('symptomForm.fullName')} required>
              <input name="name" value={form.name} onChange={handleChange} required placeholder={t('symptomForm.namePlaceholder')} className="input-field" />
            </Field>
            <Field label={t('symptomForm.age')} required>
              <input type="number" name="age" value={form.age} onChange={handleChange} required min="1" placeholder={t('symptomForm.agePlaceholder')} className="input-field" />
            </Field>
            <Field label={t('symptomForm.gender')}>
              <select name="gender" value={form.gender} onChange={handleChange} className="input-field">
                <option value="female">{t('symptomForm.female')}</option>
                <option value="male">{t('symptomForm.male')}</option>
                <option value="other">{t('symptomForm.other')}</option>
              </select>
            </Field>
          </div>
        </div>

        {/* Symptoms */}
        <div className="p-6" style={cardStyle}>
          <h2 className="section-title mb-5 flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center text-brand-400 text-xs font-bold" style={stepBadge}>2</span>
            {t('symptomForm.step2')}
          </h2>
          <div className="space-y-5">
            <Field label={t('symptomForm.symptoms')} required>
              <textarea name="symptoms" value={form.symptoms} onChange={handleChange} required rows={4}
                placeholder={t('symptomForm.symptomsPlaceholder')} className="input-field resize-none" />
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label={t('symptomForm.duration')} required>
                <input name="duration" value={form.duration} onChange={handleChange} required placeholder={t('symptomForm.durationPlaceholder')} className="input-field" />
              </Field>
              <Field label={t('symptomForm.severity')}>
                <select name="severity" value={form.severity} onChange={handleChange} className="input-field">
                  <option value="mild">{t('symptomForm.mild')}</option>
                  <option value="moderate">{t('symptomForm.moderate')}</option>
                  <option value="severe">{t('symptomForm.severe')}</option>
                </select>
              </Field>
            </div>
            <Field label={t('symptomForm.history')}>
              <input name="history" value={form.history} onChange={handleChange} placeholder={t('symptomForm.historyPlaceholder')} className="input-field" />
            </Field>
          </div>
        </div>

        {/* Vitals */}
        <div className="p-6" style={cardStyle}>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-1">
            <h2 className="section-title flex items-center gap-2">
              <span className="flex h-6 w-6 items-center justify-center text-brand-400 text-xs font-bold" style={stepBadge}>3</span>
              {t('symptomForm.step3')}
              <span className="text-xs font-normal text-slate-500 ml-1">{t('symptomForm.vitalsOptional')}</span>
            </h2>

            {/* Button group: Auto-fill + Refresh */}
            <div className="flex items-center gap-2">

              {/* Auto-fill from ESP32 */}
              <button
                type="button"
                onClick={handleEsp32Fill}
                disabled={esp32Status === 'loading' || refreshing}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all"
                style={{ background: 'rgba(6,148,162,0.15)', border: '1px solid rgba(22,189,202,0.3)', color: '#16bdca' }}
              >
                {esp32Status === 'loading' ? (
                  <svg className="h-3.5 w-3.5 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                ) : (
                  <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                )}
                {esp32Status === 'loading' ? t('symptomForm.esp32Filling') : t('symptomForm.esp32Btn')}
              </button>

              {/* Refresh button */}
              <button
                type="button"
                onClick={handleRefresh}
                disabled={refreshing || esp32Status === 'loading'}
                title="Fetch the latest ESP32 reading"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all"
                style={{ background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.15)', color: '#94a3b8' }}
              >
                <svg
                  className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`}
                  fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
                >
                  <path strokeLinecap="round" strokeLinejoin="round"
                    d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
                {refreshing ? 'Refreshing…' : '↻ Refresh'}
              </button>
            </div>
          </div>

          <p className="text-xs text-slate-500 mb-2">{t('symptomForm.vitalsHint')}</p>

          {/* Status feedback */}
          {esp32Status === 'success' && esp32Meta && (
            <div className="mb-3 flex items-center gap-2 text-xs text-emerald-400">
              <span>✓ Filled from {esp32Meta.deviceId || 'ESP32'}</span>
              {esp32Meta.timestamp && (
                <span className="text-slate-500">
                  · {new Date(esp32Meta.timestamp).toLocaleTimeString()}
                </span>
              )}
            </div>
          )}
          {esp32Status === 'stale' && esp32Meta && (
            <div className="mb-3 flex items-center gap-2 text-xs text-amber-400">
              <span>⚠️ Using last known reading</span>
              {esp32Meta.secondsOld != null && (
                <span>({Math.round(esp32Meta.secondsOld)}s ago — ESP32 may be disconnected)</span>
              )}
            </div>
          )}
          {esp32Status === 'error' && (
            <p className="mb-3 text-xs text-red-400">
              ✗ ESP32 not connected — no readings available
            </p>
          )}
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            <Field label={t('symptomForm.bp')}>
              <input name="bp" value={form.bp} onChange={handleChange} placeholder={t('symptomForm.bpPlaceholder')} className="input-field" />
            </Field>
            <Field label={t('symptomForm.sugar')}>
              <input name="sugar" value={form.sugar} onChange={handleChange} placeholder={t('symptomForm.sugarPlaceholder')} className="input-field" />
            </Field>
            <Field label={t('symptomForm.temperature')}>
              <input name="temperature" value={form.temperature} onChange={handleChange} placeholder={t('symptomForm.tempPlaceholder')} className="input-field" />
            </Field>
            <Field label={t('symptomForm.heartRate')}>
              <input
                type="number"
                name="heart_rate"
                value={form.heart_rate}
                onChange={handleChange}
                min="30" max="250"
                placeholder={t('symptomForm.heartRatePlaceholder')}
                className="input-field"
              />
            </Field>
            <Field label={t('symptomForm.spo2')}>
              <input
                type="number"
                name="spo2"
                value={form.spo2}
                onChange={handleChange}
                min="50" max="100"
                placeholder={t('symptomForm.spo2Placeholder')}
                className="input-field"
              />
            </Field>
          </div>
        </div>

        {error && (
          <div className="flex items-center gap-3 rounded-xl px-4 py-3 text-sm text-red-400"
            style={{ background: 'rgba(239,68,68,0.1)', border: '1px solid rgba(239,68,68,0.3)' }}>
            <svg className="h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            {error}
          </div>
        )}

        <div className="flex items-center gap-4">
          <button type="submit" disabled={isLoading} className="btn-primary px-8 py-3.5">
            {isLoading ? (
              <>
                <svg className="h-4 w-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                {t('symptomForm.submitting')}
              </>
            ) : (
              <>
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                </svg>
                {t('symptomForm.submit')}
              </>
            )}
          </button>
          <p className="text-xs text-slate-500">{t('symptomForm.hint')}</p>
        </div>
      </form>
    </PageShell>
  )
}
