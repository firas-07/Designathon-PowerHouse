import { useEffect, useState } from 'react'

// Brand loader for the sign-in hand-off: spinning ring around the Hexaware H, status text that
// steps through `steps` (staying on the last one), and an indeterminate bar.
export default function SignInLoader({ steps, title = 'Signing you in' }: { steps: string[]; title?: string }) {
  const [i, setI] = useState(0)
  useEffect(() => {
    if (i >= steps.length - 1) return
    const t = window.setTimeout(() => setI((n) => n + 1), 1100)
    return () => window.clearTimeout(t)
  }, [i, steps.length])

  return (
    <div className="sl" role="status" aria-live="polite">
      <div className="sl-ring" aria-hidden>
        <span className="sl-spin" />
        <img src="/Hexaware_favicon.svg" alt="" className="sl-h" />
      </div>
      <div className="col" style={{ gap: 4, alignItems: 'center' }}>
        <h2 className="sl-title">{title}</h2>
        <p key={i} className="sl-msg">{steps[i]}</p>
      </div>
      <div className="sl-bar" aria-hidden><span /></div>
    </div>
  )
}
