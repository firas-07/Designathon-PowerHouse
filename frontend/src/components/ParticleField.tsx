// Decorative drifting-particle background (canvas 2D, no dependencies).
// Brand: Hexaware blues/white only. Respects prefers-reduced-motion (one still frame).
import { useEffect, useRef } from 'react'

interface Props {
  colors?: string[]
  density?: number // particles per 10,000 px²
  linkDistance?: number
  linkRgb?: string // r,g,b of the connecting lines
  opacity?: number // overall strength 0–1
  interactive?: boolean
  paused?: boolean
  className?: string
}

interface P { x: number; y: number; vx: number; vy: number; r: number; c: string; ph: number }

export default function ParticleField({
  colors = ['#FFFFFF', '#14CBDE', '#1D86FF'],
  density = 1.1,
  linkDistance = 110,
  linkRgb = '20,203,222',
  opacity = 1,
  interactive = true,
  paused = false,
  className,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null)
  const pausedRef = useRef(paused)
  useEffect(() => { pausedRef.current = paused }, [paused])

  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    let w = 0, h = 0, parts: P[] = [], raf = 0, last = performance.now()
    const mouse = { x: -9999, y: -9999 }

    const seed = () => {
      const n = Math.min(260, Math.round((w * h) / 10000 * density))
      parts = Array.from({ length: n }, () => ({
        x: Math.random() * w, y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.25, vy: -0.1 - Math.random() * 0.3, // gentle upward drift
        r: 0.8 + Math.random() * 1.8,
        c: colors[Math.floor(Math.random() * colors.length)],
        ph: Math.random() * Math.PI * 2,
      }))
    }
    const resize = () => {
      const r = canvas.getBoundingClientRect()
      w = r.width; h = r.height
      canvas.width = Math.max(1, Math.round(w * dpr)); canvas.height = Math.max(1, Math.round(h * dpr))
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      seed()
      draw(0)
    }

    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h)
      const ld2 = linkDistance * linkDistance
      ctx.lineWidth = 1
      for (let i = 0; i < parts.length; i++) {
        const a = parts[i]
        for (let j = i + 1; j < parts.length; j++) {
          const b = parts[j], dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy
          if (d2 < ld2) {
            ctx.strokeStyle = `rgba(${linkRgb},${(1 - d2 / ld2) * 0.28 * opacity})`
            ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke()
          }
        }
      }
      for (const p of parts) {
        ctx.globalAlpha = (0.45 + 0.45 * Math.sin(t * 0.0015 + p.ph)) * opacity
        ctx.fillStyle = p.c
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill()
      }
      ctx.globalAlpha = 1
    }

    const step = (now: number) => {
      const dt = Math.min(2.5, (now - last) / 16.67)
      last = now
      if (!pausedRef.current) {
        for (const p of parts) {
          if (interactive) {
            const dx = p.x - mouse.x, dy = p.y - mouse.y, d2 = dx * dx + dy * dy
            if (d2 < 140 * 140 && d2 > 1) { // push away from the pointer, eased
              const d = Math.sqrt(d2), f = (1 - d / 140) * 0.9
              p.x += (dx / d) * f * dt * 2; p.y += (dy / d) * f * dt * 2
            }
          }
          p.x += p.vx * dt; p.y += p.vy * dt
          if (p.y < -10) { p.y = h + 10; p.x = Math.random() * w }
          if (p.x < -10) p.x = w + 10
          else if (p.x > w + 10) p.x = -10
        }
      }
      draw(now)
      raf = requestAnimationFrame(step)
    }

    const onMove = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect()
      mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top
    }
    const onLeave = () => { mouse.x = mouse.y = -9999 }

    resize()
    const ro = new ResizeObserver(resize)
    ro.observe(canvas)
    if (!reduced) {
      raf = requestAnimationFrame(step)
      window.addEventListener('pointermove', onMove)
      document.addEventListener('pointerleave', onLeave)
    }
    return () => {
      cancelAnimationFrame(raf); ro.disconnect()
      window.removeEventListener('pointermove', onMove)
      document.removeEventListener('pointerleave', onLeave)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [colors.join(), density, linkDistance, linkRgb, opacity, interactive])

  return <canvas ref={ref} className={className} aria-hidden style={{ width: '100%', height: '100%', display: 'block' }} />
}
