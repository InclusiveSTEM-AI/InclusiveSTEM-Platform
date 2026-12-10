import { useRef, useState, useCallback } from 'react'

// Thin wrapper around the browser SpeechRecognition API (Chrome/Edge: webkitSpeechRecognition).
// Single-shot: each start() listens for one utterance and calls onResult with the transcript.
// Kept deliberately small so Learn.jsx owns the interaction logic.
export function speechInputSupported() {
  return typeof window !== 'undefined' && !!(window.SpeechRecognition || window.webkitSpeechRecognition)
}

export default function useSpeechInput() {
  const [listening, setListening] = useState(false)
  const recRef = useRef(null)

  const stop = useCallback(() => {
    const r = recRef.current
    recRef.current = null
    if (r) { try { r.stop() } catch { /* already stopped */ } }
    setListening(false)
  }, [])

  const start = useCallback((onResult, onError) => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SR) { onError && onError('unsupported'); return false }
    if (recRef.current) return false // already listening
    const r = new SR()
    r.lang = 'en-US'; r.interimResults = false; r.maxAlternatives = 1; r.continuous = false
    r.onresult = e => {
      const t = (e.results[0][0].transcript || '').trim()
      recRef.current = null; setListening(false)
      onResult && onResult(t)
    }
    r.onerror = e => { recRef.current = null; setListening(false); onError && onError(e.error || 'error') }
    r.onend = () => { if (recRef.current === r) { recRef.current = null; setListening(false) } }
    recRef.current = r
    try { r.start(); setListening(true); return true }
    catch { recRef.current = null; setListening(false); onError && onError('start-failed'); return false }
  }, [])

  return { supported: speechInputSupported(), listening, start, stop }
}
