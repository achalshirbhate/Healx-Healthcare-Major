const API_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const handleResponse = async (response) => {
  const json = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(json.message || response.statusText || 'API request failed')
  }
  return json
}

export const analyzeSymptoms = async (payload) => {
  const response = await fetch(`${API_URL}/analyze-symptoms`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleResponse(response)
}

export const finalAssessment = async (payload) => {
  const response = await fetch(`${API_URL}/final-assessment`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleResponse(response)
}

export const saveReport = async (payload) => {
  const response = await fetch(`${API_URL}/save-report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return handleResponse(response)
}

export const getHistory = async () => {
  const response = await fetch(`${API_URL}/history`)
  return handleResponse(response)
}

export const shareReport = async (report, form) => {
  const response = await fetch(`${API_URL}/share-report`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ report, form }),
  })
  return handleResponse(response)
}

export const getSharedReport = async (token) => {
  const response = await fetch(`${API_URL}/shared/${token}`)
  return handleResponse(response)
}

// ── ESP32 IoT ─────────────────────────────────────────────────────────────────
export const getLatestVitals = async () => {
  const response = await fetch(`${API_URL}/esp32/vitals/latest`)
  return handleResponse(response)
}

export const getVitalsHistory = async (limit = 20) => {
  const response = await fetch(`${API_URL}/esp32/vitals/history?limit=${limit}`)
  return handleResponse(response)
}

export const getVitalsStatus = async () => {
  const response = await fetch(`${API_URL}/esp32/vitals/status`)
  return handleResponse(response)
}

export const getVitalsDevice = async (deviceId, limit = 20) => {
  const response = await fetch(`${API_URL}/esp32/vitals/device/${encodeURIComponent(deviceId)}?limit=${limit}`)
  return handleResponse(response)
}
