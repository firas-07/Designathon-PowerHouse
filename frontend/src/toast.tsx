import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { CheckCircle2, AlertTriangle, X } from 'lucide-react'

interface T { id: number; text: string; kind: 'ok' | 'error' }
const Ctx = createContext<(text: string, kind?: 'ok' | 'error') => void>(() => undefined)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<T[]>([])
  const push = useCallback((text: string, kind: 'ok' | 'error' = 'ok') => {
    const id = Date.now() + Math.random()
    setItems((x) => [...x, { id, text, kind }])
    window.setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), kind === 'error' ? 9000 : 6000)
  }, [])
  return (
    <Ctx.Provider value={push}>
      {children}
      <div aria-live="polite" style={{ position: 'fixed', right: 24, bottom: 24, zIndex: 40, display: 'flex', flexDirection: 'column', gap: 10 }}>
        {items.map((t) => (
          <div key={t.id} className="toast" style={{ position: 'static', background: t.kind === 'error' ? '#DA2D2C' : '#07125E' }}>
            {t.kind === 'ok' ? <CheckCircle2 className="i" /> : <AlertTriangle className="i" />}
            <span>{t.text}</span>
            <button className="btn btn-sm" style={{ color: '#fff', width: 28, padding: 0, height: 28 }} aria-label="Dismiss" onClick={() => setItems((x) => x.filter((y) => y.id !== t.id))}>
              <X className="i" />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}
// eslint-disable-next-line react-refresh/only-export-components
export const useToast = () => useContext(Ctx)
