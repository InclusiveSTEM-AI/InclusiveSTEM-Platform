// API client. The access token lives in sessionStorage (or localStorage when the user ticks "keep me signed in").
export const API = import.meta.env.VITE_API || 'https://inclusivestem-ai.onrender.com'
const KEY = 'inclusivestem.token'
let onUnauthorized = () => {}
export const setUnauthorizedHandler = fn => { onUnauthorized = fn }

export const getToken = () => sessionStorage.getItem(KEY) || localStorage.getItem(KEY) || ''
export const setToken = (token, remember = false) => {
  clearToken()
  if (token) (remember ? localStorage : sessionStorage).setItem(KEY, token)
}
export const clearToken = () => { sessionStorage.removeItem(KEY); localStorage.removeItem(KEY) }

// Turn any FastAPI error shape into one readable sentence.
const message = (body, status) => {
  const d = body?.detail
  if (typeof d === 'string') return d
  if (d?.message) return d.message
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg
  if (status === 0) return 'The server could not be reached. Check that the backend is running.'
  return 'Request failed (HTTP ' + status + ').'
}

export class ApiError extends Error {
  constructor(msg, status, body) { super(msg); this.status = status; this.body = body }
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  const token = getToken()
  if (token) headers.Authorization = 'Bearer ' + token
  let response
  try {
    response = await fetch(API + path, { ...options, headers })
  } catch {
    throw new ApiError(message(null, 0), 0, null)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    if (response.status === 401 && token && !path.startsWith('/api/auth/login')) onUnauthorized()
    throw new ApiError(message(body, response.status), response.status, body)
  }
  return response
}

export const api = (path, options) => request(path, options).then(r => r.json())
export const post = (path, body, method = 'POST') => api(path, {
  method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}),
})
export const upload = (path, form) => api(path, { method: 'POST', body: form })

// Authenticated binary fetch (images, audio, downloads) without putting the token in a URL.
export async function blobUrl(path) {
  const r = await request(path)
  return URL.createObjectURL(await r.blob())
}
export async function download(path, filename) {
  const url = await blobUrl(path)
  const a = document.createElement('a')
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}
export async function text(path) { return (await request(path)).text() }
