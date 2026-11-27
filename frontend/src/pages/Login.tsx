import { ClipboardCheck, FileSearch, GitCompareArrows, ShieldCheck, UserX } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'

import { useAuth } from '../auth'
import HexawareLogo from '../components/HexawareLogo'
import ParticleField from '../components/ParticleField'
import SignInLoader from '../components/SignInLoader'

const FEATURES: { icon: ReactNode; title: string; text: string }[] = [
  {
    icon: <FileSearch className="i" aria-hidden />,
    title: 'Reads regulator circulars',
    text: 'Pulls out each obligation, with a plain-English summary next to the exact clause it came from.',
  },
  {
    icon: <GitCompareArrows className="i" aria-hidden />,
    title: 'Maps them to your policies and controls',
    text: 'Finds where the policy handbook and control register already cover a rule, and where there are gaps.',
  },
  {
    icon: <ClipboardCheck className="i" aria-hidden />,
    title: 'Drafts actions and policy updates',
    text: 'Suggests the action items and policy wording needed to close each gap.',
  },
  {
    icon: <ShieldCheck className="i" aria-hidden />,
    title: 'You stay in control',
    text: 'Every finding carries a clause citation and a confidence score. Nothing is final until a compliance officer approves it, and every step is recorded in the audit trail.',
  },
]

function MicrosoftLogo() {
  return (
    <svg className="login-microsoft" viewBox="0 0 23 23" role="img" aria-label="Microsoft">
      <rect width="10" height="10" fill="#F25022" />
      <rect x="13" width="10" height="10" fill="#7FBA00" />
      <rect y="13" width="10" height="10" fill="#00A4EF" />
      <rect x="13" y="13" width="10" height="10" fill="#FFB900" />
    </svg>
  )
}

export default function Login() {
  const { signIn, loading, user, sso } = useAuth()
  const ready = sso ? !loading : !loading && !!user
  const qs = new URLSearchParams(window.location.search)
  const err = qs.get('error')
  const [leaving, setLeaving] = useState(false)
  // show the loader first, then hand over to the identity provider / app
  const go = () => {
    if (leaving) return
    setLeaving(true)
    window.setTimeout(signIn, 1200)
  }
  // coming back with the browser's Back button must not leave the loader stuck
  useEffect(() => {
    const onShow = (e: PageTransitionEvent) => { if (e.persisted) setLeaving(false) }
    window.addEventListener('pageshow', onShow)
    return () => window.removeEventListener('pageshow', onShow)
  }, [])

  return (
    <div className={`login${leaving ? ' leaving' : ''}`}>
      <section className="login-l" aria-label="About Hexa Guard">
        {/* decorative particles, Hexaware colours only */}
        <div className="login-particles" aria-hidden>
          <ParticleField />
        </div>
        <div className="login-brand rise" style={{ animationDelay: '0ms' }} aria-label="Hexaware | Hexa Guard">
          <HexawareLogo height={16} color="#FFFFFF" />
          <span className="sep" aria-hidden />
          <span className="pn">Hexa Guard</span>
        </div>

        <div className="login-copy">
          <span className="login-eyebrow rise" style={{ animationDelay: '120ms' }}>AI Regulatory Change &amp; Compliance Copilot</span>
          <h1 className="rise" style={{ animationDelay: '200ms' }}>Turn new regulation into reviewed, cited compliance work.</h1>
          <ul className="login-feats">
            {FEATURES.map((f, i) => (
              <li key={f.title} className="rise" style={{ animationDelay: `${320 + i * 90}ms` }}>
                <span className="login-ic">{f.icon}</span>
                <div>
                  <strong>{f.title}</strong>
                  <p>{f.text}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <span className="login-foot rise" style={{ animationDelay: '760ms' }}>© Hexaware Technologies. All rights reserved.</span>
      </section>

      <section className="login-r" aria-label="Sign in">
        <div className="login-card rise" style={{ animationDelay: '260ms' }}>
          {leaving ? (
            <SignInLoader
              steps={sso ? ['Contacting Microsoft…', 'Verifying your identity…', 'Preparing your workspace…'] : ['Starting your demo session…', 'Preparing your workspace…']}
            />
          ) : (
            <>
              <h2>Sign in</h2>
              <p className="muted">Use your organisation account to continue to Hexa Guard.</p>
              <button type="button" className="btn btn-p login-sso" onClick={go} disabled={!ready}>
                <MicrosoftLogo />
                {ready ? (sso ? 'Sign in with Microsoft' : 'Sign in with SSO') : 'Loading…'}
              </button>
              {err === 'not_added' ? (
                <div className="login-deny" role="alert">
                  <UserX className="i" aria-hidden />
                  <div>
                    <strong>Access not granted</strong>
                    <p>You are not added as a user of this application. Please contact the Admin!</p>
                  </div>
                </div>
              ) : err ? <p className="login-note" role="alert" style={{ color: '#DA2D2C' }}>{err}</p> : null}
              {!sso && (
                <p className="login-note">
                  Single sign-on is not configured. For this demo, the button signs you in as a sample Compliance Officer.
                  You can switch role from the top bar.
                </p>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  )
}
