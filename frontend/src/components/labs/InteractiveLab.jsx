import { useEffect, useRef, useState } from 'react'

// Three interactive STEM models. Every control is also a labelled native input
// with a numeric field, every graphic has a text description and a full text
// readout, and no animation starts automatically. If the user has enabled
// reduced motion (or the operating system asks for it), continuous playback is
// unavailable and a single-step control is offered instead.

function RangeControl({ id, label, min, max, step, value, onChange, unit = '' }) {
  const update = raw => {
    if (raw === '') return
    const parsed = Number(raw)
    if (!Number.isFinite(parsed)) return
    onChange(Math.min(max, Math.max(min, parsed)))
  }
  return (
    <div className="range-field">
      <label htmlFor={id}>{label}</label>
      <div className="range-row">
        <input id={id} type="range" min={min} max={max} step={step} value={value} onChange={event => update(event.target.value)} />
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={event => update(event.target.value)}
          aria-label={label + ' numeric value'}
        />
        {unit && <span className="range-unit">{unit}</span>}
      </div>
    </div>
  )
}

function Playback({ playing, setPlaying, onStep, onReset, reduced }) {
  return (
    <div className="lab-actions">
      {reduced ? (
        <button className="cta" onClick={onStep}>Step forward one frame</button>
      ) : (
        <button className="cta" aria-pressed={playing} onClick={() => setPlaying(!playing)}>
          {playing ? '⏸ Pause animation' : '▶ Play animation'}
        </button>
      )}
      <button className="ghost" onClick={onReset}>↺ Reset</button>
      {reduced && <span className="muted">Reduced motion is on, so continuous animation is paused.</span>}
    </div>
  )
}

function Readouts({ rows }) {
  return (
    <dl className="readouts">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

// ---------------------------------------------------------------- Ohm's law
function pointOnLoop(fraction, width, height, left, top) {
  const perimeter = 2 * (width + height)
  let distance = (((fraction % 1) + 1) % 1) * perimeter
  if (distance <= width) return [left + distance, top]
  distance -= width
  if (distance <= height) return [left + width, top + distance]
  distance -= height
  if (distance <= width) return [left + width - distance, top + height]
  distance -= width
  return [left, top + height - distance]
}

function OhmLab({ profile, speech }) {
  const [voltage, setVoltage] = useState(12)
  const [resistance, setResistance] = useState(6)
  const [phase, setPhase] = useState(0)
  const [playing, setPlaying] = useState(false)
  const reduced = !!profile.reducedMotion
  const current = resistance > 0 ? voltage / resistance : 0
  const power = voltage * current

  useEffect(() => {
    if (!playing || reduced) return
    let frame
    let last = performance.now()
    const tick = now => {
      const delta = Math.min(0.1, (now - last) / 1000)
      last = now
      setPhase(value => (value + delta * Math.min(0.9, 0.18 + current * 0.08)) % 1)
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, reduced, current])

  useEffect(() => { setPlaying(false) }, [voltage, resistance])
  useEffect(() => { if (reduced) setPlaying(false) }, [reduced])

  const description = `A rectangular circuit with a battery on the left and a resistor on the right. `
    + `The voltage is ${voltage.toFixed(1)} volts and the resistance is ${resistance.toFixed(1)} ohms. `
    + `Using Ohm's law, current equals voltage divided by resistance, so the current is ${current.toFixed(2)} amperes. `
    + `Power is voltage times current, about ${power.toFixed(2)} watts.`
  const dots = Array.from({ length: 10 }, (_, index) => {
    const [x, y] = pointOnLoop(index / 10 + phase, 300, 160, 60, 60)
    return <circle key={index} cx={x} cy={y} r="5" fill="var(--a)" />
  })

  return (
    <section className="card lab" aria-labelledby="ohm-heading">
      <h3 id="ohm-heading">Ohm's law circuit</h3>
      <p>Change voltage and resistance, then start the current to see how many charges pass per second. The equation is I = V ÷ R.</p>

      <div className="lab-grid">
        <div>
          <RangeControl id="ohm-voltage" label="Voltage (V)" min={1} max={24} step={0.5} value={voltage} onChange={setVoltage} unit="V" />
          <RangeControl id="ohm-resistance" label="Resistance (R)" min={1} max={24} step={0.5} value={resistance} onChange={setResistance} unit="Ω" />
          <Playback
            playing={playing}
            setPlaying={setPlaying}
            reduced={reduced}
            onStep={() => setPhase(value => (value + 0.06) % 1)}
            onReset={() => { setPlaying(false); setPhase(0); setVoltage(12); setResistance(6) }}
          />
          <Readouts rows={[
            ['Current (I = V ÷ R)', current.toFixed(2) + ' A'],
            ['Power (P = V × I)', power.toFixed(2) + ' W'],
            ['Electron flow', playing ? 'moving clockwise' : 'paused'],
          ]} />
          <button className="ghost" onClick={() => speech.say(description, 'Ohm’s law circuit')}>🔊 Read description</button>
        </div>

        <figure className="viz">
          <svg viewBox="0 0 420 290" className="lab-svg" role="img" aria-labelledby="ohm-svg-title ohm-svg-desc">
            <title id="ohm-svg-title">Circuit diagram: voltage {voltage}, resistance {resistance}, current {current.toFixed(2)} amperes</title>
            <desc id="ohm-svg-desc">{description} The yellow dots represent moving charges; their motion is paused unless you press play.</desc>
            <rect x="60" y="60" width="300" height="160" rx="12" fill="none" stroke="var(--p)" strokeWidth="4" />
            <rect x="182" y="49" width="56" height="22" fill="var(--surface)" />
            <path d="M182 60 l8 -12 l9 24 l9 -24 l9 24 l9 -24 l8 12" fill="none" stroke="var(--p)" strokeWidth="4" />
            <rect x="49" y="126" width="22" height="30" fill="var(--surface)" />
            <line x1="42" y1="132" x2="78" y2="132" stroke="var(--p)" strokeWidth="4" />
            <line x1="50" y1="150" x2="70" y2="150" stroke="var(--p)" strokeWidth="4" />
            <text x="210" y="32" textAnchor="middle" fill="currentColor" fontSize="15">Resistor R = {resistance.toFixed(1)} Ω</text>
            <text x="28" y="120" textAnchor="middle" fill="currentColor" fontSize="15">Battery</text>
            <text x="28" y="176" textAnchor="middle" fill="currentColor" fontSize="15">{voltage.toFixed(1)} V</text>
            <text x="210" y="255" textAnchor="middle" fill="currentColor" fontSize="16">Current I = {current.toFixed(2)} A</text>
            {dots}
            <polygon points="312,236 332,230 322,248" fill="var(--p)" aria-hidden="true" />
          </svg>
          <figcaption>Clockwise current. Dot spacing and speed are illustrative, not a physical scale.</figcaption>
        </figure>
      </div>
    </section>
  )
}

// ---------------------------------------------------------------- Projectile motion
function ProjectileLab({ profile, speech }) {
  const [speed, setSpeed] = useState(25)
  const [angle, setAngle] = useState(45)
  const [gravity, setGravity] = useState(9.81)
  const [progress, setProgress] = useState(0)
  const [playing, setPlaying] = useState(false)
  const reduced = !!profile.reducedMotion

  const radians = angle * Math.PI / 180
  const vx = speed * Math.cos(radians)
  const vy = speed * Math.sin(radians)
  const flight = gravity > 0 ? 2 * vy / gravity : 0
  const range = vx * flight
  const maxHeight = gravity > 0 ? (vy * vy) / (2 * gravity) : 0

  useEffect(() => {
    if (!playing || reduced) return
    let frame
    let last = performance.now()
    const tick = now => {
      const delta = Math.min(0.1, (now - last) / 1000)
      last = now
      setProgress(value => {
        const next = Math.min(1, value + delta / 2.4)
        if (next >= 1) setPlaying(false)
        return next
      })
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, reduced])

  useEffect(() => { setProgress(0); setPlaying(false) }, [speed, angle, gravity])
  useEffect(() => { if (reduced) setPlaying(false) }, [reduced])

  const width = 360
  const height = 170
  const left = 40
  const ground = 235
  const xScale = range > 0 ? width / range : 0
  const yScale = maxHeight > 0 ? height / maxHeight : 0
  const sample = fraction => {
    const t = fraction * flight
    const x = left + vx * t * xScale
    const y = ground - Math.max(0, vy * t - 0.5 * gravity * t * t) * yScale
    return [x, y]
  }
  const points = Array.from({ length: 61 }, (_, index) => sample(index / 60))
  const path = points.map(([x, y], index) => (index ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)).join(' ')
  const [ballX, ballY] = sample(progress)

  const description = `A projectile launched at ${speed.toFixed(1)} metres per second at ${angle.toFixed(0)} degrees `
    + `with gravity ${gravity.toFixed(2)} metres per second squared. Ignoring air resistance, `
    + `it is in the air for ${flight.toFixed(2)} seconds, travels ${range.toFixed(1)} metres horizontally, `
    + `and reaches a maximum height of ${maxHeight.toFixed(1)} metres.`

  return (
    <section className="card lab" aria-labelledby="projectile-heading">
      <h3 id="projectile-heading">Projectile motion</h3>
      <p>Change launch speed, angle and gravity. The dotted line is the complete path; the ball moves along it when you press play. Air resistance is ignored.</p>

      <div className="lab-grid">
        <div>
          <RangeControl id="projectile-speed" label="Launch speed" min={5} max={50} step={1} value={speed} onChange={setSpeed} unit="m/s" />
          <RangeControl id="projectile-angle" label="Launch angle" min={5} max={85} step={1} value={angle} onChange={setAngle} unit="°" />
          <RangeControl id="projectile-gravity" label="Gravity" min={1.6} max={20} step={0.01} value={gravity} onChange={setGravity} unit="m/s²" />
          <Playback
            playing={playing}
            setPlaying={value => {
              if (value && progress >= 1) setProgress(0)
              setPlaying(value)
            }}
            reduced={reduced}
            onStep={() => setProgress(value => Math.min(1, value + 0.1))}
            onReset={() => { setPlaying(false); setProgress(0); setSpeed(25); setAngle(45); setGravity(9.81) }}
          />
          <Readouts rows={[
            ['Time in the air', flight.toFixed(2) + ' s'],
            ['Horizontal range', range.toFixed(1) + ' m'],
            ['Maximum height', maxHeight.toFixed(1) + ' m'],
            ['Horizontal velocity', vx.toFixed(1) + ' m/s'],
            ['Vertical velocity at launch', vy.toFixed(1) + ' m/s'],
          ]} />
          <button className="ghost" onClick={() => speech.say(description, 'Projectile motion')}>🔊 Read description</button>
        </div>

        <figure className="viz">
          <svg viewBox="0 0 420 290" className="lab-svg" role="img" aria-labelledby="projectile-svg-title projectile-svg-desc">
            <title id="projectile-svg-title">Projectile path for speed {speed}, angle {angle}, gravity {gravity}</title>
            <desc id="projectile-svg-desc">{description} The horizontal axis shows distance and the vertical axis shows height.</desc>
            <line x1="40" y1="235" x2="400" y2="235" stroke="var(--t2)" strokeWidth="2" />
            <line x1="40" y1="235" x2="40" y2="45" stroke="var(--t2)" strokeWidth="2" />
            <text x="220" y="270" textAnchor="middle" fill="currentColor" fontSize="14">Horizontal distance (m)</text>
            <text x="16" y="145" textAnchor="middle" fill="currentColor" fontSize="14" transform="rotate(-90 16 145)">Height (m)</text>
            <path d={path} fill="none" stroke="var(--p)" strokeWidth="2.5" strokeDasharray="6 5" />
            <circle cx={ballX} cy={ballY} r="8" fill="var(--a)" stroke="var(--pd)" strokeWidth="2" />
            <text x={ballX} y={Math.max(34, ballY - 14)} textAnchor="middle" fill="currentColor" fontSize="13">
              {progress < 1 ? `${(progress * flight).toFixed(1)} s` : 'landed'}
            </text>
            <text x={left + width / 2} y={92} textAnchor="middle" fill="currentColor" fontSize="14">
              Range {range.toFixed(1)} m · peak {maxHeight.toFixed(1)} m
            </text>
          </svg>
          <figcaption>The path is calculated from the displayed values. No air resistance or Earth curvature is modelled.</figcaption>
        </figure>
      </div>
    </section>
  )
}

// ---------------------------------------------------------------- Waves
function WaveLab({ profile, speech }) {
  const [amplitude, setAmplitude] = useState(1)
  const [wavelength, setWavelength] = useState(2)
  const [frequency, setFrequency] = useState(1)
  const [phase, setPhase] = useState(0)
  const [playing, setPlaying] = useState(false)
  const reduced = !!profile.reducedMotion
  const period = frequency > 0 ? 1 / frequency : 0
  const waveSpeed = frequency * wavelength

  useEffect(() => {
    if (!playing || reduced) return
    let frame
    let last = performance.now()
    const tick = now => {
      const delta = Math.min(0.1, (now - last) / 1000)
      last = now
      setPhase(value => (value + delta * 2 * Math.PI * Math.min(2, frequency) * 0.5) % (2 * Math.PI))
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [playing, reduced, frequency])

  useEffect(() => { setPlaying(false) }, [amplitude, wavelength, frequency])
  useEffect(() => { if (reduced) setPlaying(false) }, [reduced])

  const center = 135
  const pixelsPerMetre = 36
  const amplitudePixels = amplitude * 45
  const wavePoints = Array.from({ length: 161 }, (_, index) => {
    const metres = index / 16
    const x = 30 + metres * pixelsPerMetre
    const y = center - Math.sin(2 * Math.PI * metres / wavelength - phase) * amplitudePixels
    return [x, y]
  })
  const wavePath = wavePoints.map(([x, y], index) => (index ? 'L' : 'M') + x.toFixed(1) + ' ' + y.toFixed(1)).join(' ')

  const description = `A transverse wave with amplitude ${amplitude.toFixed(1)} metres, wavelength ${wavelength.toFixed(1)} metres `
    + `and frequency ${frequency.toFixed(1)} hertz. Its period is ${period.toFixed(2)} seconds and its speed is `
    + `${waveSpeed.toFixed(1)} metres per second, because speed equals frequency times wavelength.`

  return (
    <section className="card lab" aria-labelledby="wave-heading">
      <h3 id="wave-heading">Wave explorer</h3>
      <p>Change amplitude, wavelength and frequency. Press play to see the wave move to the right. The readouts connect the shape of the wave to its period and speed.</p>

      <div className="lab-grid">
        <div>
          <RangeControl id="wave-amplitude" label="Amplitude" min={0.2} max={2} step={0.1} value={amplitude} onChange={setAmplitude} unit="m" />
          <RangeControl id="wave-wavelength" label="Wavelength" min={0.5} max={6} step={0.1} value={wavelength} onChange={setWavelength} unit="m" />
          <RangeControl id="wave-frequency" label="Frequency" min={0.2} max={3} step={0.1} value={frequency} onChange={setFrequency} unit="Hz" />
          <Playback
            playing={playing}
            setPlaying={setPlaying}
            reduced={reduced}
            onStep={() => setPhase(value => (value + 0.25) % (2 * Math.PI))}
            onReset={() => { setPlaying(false); setPhase(0); setAmplitude(1); setWavelength(2); setFrequency(1) }}
          />
          <Readouts rows={[
            ['Period (T = 1 ÷ f)', period.toFixed(2) + ' s'],
            ['Wave speed (v = f × λ)', waveSpeed.toFixed(1) + ' m/s'],
            ['Crest-to-trough height', (2 * amplitude).toFixed(1) + ' m'],
            ['Direction', 'right (positive x)'],
          ]} />
          <button className="ghost" onClick={() => speech.say(description, 'Wave explorer')}>🔊 Read description</button>
        </div>

        <figure className="viz">
          <svg viewBox="0 0 420 280" className="lab-svg" role="img" aria-labelledby="wave-svg-title wave-svg-desc">
            <title id="wave-svg-title">Wave with amplitude {amplitude}, wavelength {wavelength}, frequency {frequency}</title>
            <desc id="wave-svg-desc">{description} The horizontal axis is distance in metres and the vertical axis is displacement.</desc>
            <line x1="30" y1={center} x2="405" y2={center} stroke="var(--t2)" strokeWidth="1.5" strokeDasharray="4 4" />
            <line x1="30" y1="35" x2="30" y2="235" stroke="var(--t2)" strokeWidth="1.5" />
            <path d={wavePath} fill="none" stroke="var(--p)" strokeWidth="3" />
            <text x="220" y="262" textAnchor="middle" fill="currentColor" fontSize="14">Distance (m)</text>
            <text x="12" y="135" textAnchor="middle" fill="currentColor" fontSize="14" transform="rotate(-90 12 135)">Displacement</text>
            <text x="360" y="48" textAnchor="middle" fill="currentColor" fontSize="14">v = {waveSpeed.toFixed(1)} m/s →</text>
            <line x1="30" y1={center} x2={30 + wavelength * 36} y2={center} stroke="var(--a)" strokeWidth="2" />
            <text x={30 + wavelength * 9} y={center - 8} textAnchor="middle" fill="currentColor" fontSize="12">λ</text>
          </svg>
          <figcaption>Distance scale: about 10 metres across. The animation speed is slowed for visibility; the readouts give the physical values.</figcaption>
        </figure>
      </div>
    </section>
  )
}

export default function InteractiveLab({ profile, speech }) {
  const [lab, setLab] = useState('ohm')
  const headingRef = useRef(null)
  const labs = [
    ['ohm', "Ohm's law circuit", 'Physics · electricity'],
    ['projectile', 'Projectile motion', 'Physics · mechanics'],
    ['wave', 'Wave explorer', 'Physics · waves'],
  ]

  return (
    <div className="labs">
      <h2 ref={headingRef} tabIndex={-1}>Interactive STEM Labs</h2>
      <p>
        Three explorable models that work without a mouse, without sound and without seeing the
        animation. Each lab has labelled number inputs, a text description of the current state
        and a read-aloud button. Animation never starts automatically.
      </p>

      <div className="lab-tabs" role="group" aria-label="Choose an interactive lab">
        {labs.map(([id, title, subject]) => (
          <button
            key={id}
            type="button"
            className={lab === id ? 'on' : ''}
            aria-pressed={lab === id}
            onClick={() => setLab(id)}
          >
            <b>{title}</b>
            <span>{subject}</span>
          </button>
        ))}
      </div>

      {lab === 'ohm' && <OhmLab profile={profile} speech={speech} />}
      {lab === 'projectile' && <ProjectileLab profile={profile} speech={speech} />}
      {lab === 'wave' && <WaveLab profile={profile} speech={speech} />}

      <section className="card">
        <h3>About these labs</h3>
        <p>
          The labs are standalone learning tools, not analyses of your uploaded PDF. Values are
          calculated from the displayed formulas. They are simplified models: the circuit ignores
          internal resistance, the projectile ignores air resistance, and the wave is an ideal
          sine wave. No animation or sound is required to use any feature.
        </p>
      </section>
    </div>
  )
}
