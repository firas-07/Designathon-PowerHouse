import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, Loader2, Pencil, Trash2, UserPlus, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { api } from '../api/client'
import type { Control, PolicyGroup, Role, Settings, User } from '../api/types'
import { useAuth } from '../auth'
import { Drawer, ErrorBox, Loading, PageHeader, Spin } from '../components/ui'
import { fmtDate } from '../lib'
import { useToast } from '../toast'

const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', compliance_officer: 'Compliance Officer', employee: 'Employee' }

function UploadButton({ path, accept, label, onDone }: { path: string; accept: string; label: string; onDone: () => void }) {
  const toast = useToast()
  const ref = useRef<HTMLInputElement>(null)
  const up = useMutation({
    mutationFn: (f: File) => api.upload<{ added: number; updated: number }>(path, f),
    onSuccess: (r) => { toast(`Imported: ${r.added} new, ${r.updated} updated.`); onDone() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  return (
    <>
      <input ref={ref} type="file" accept={accept} hidden aria-label={label} onChange={(e) => { const f = e.target.files?.[0]; if (f) up.mutate(f); e.target.value = '' }} />
      <button className="btn btn-p" disabled={up.isPending} onClick={() => ref.current?.click()}>{up.isPending && <Spin />}{up.isPending ? 'Importing…' : label}</button>
    </>
  )
}

interface EmailCheck { state: string; valid: boolean; verified: boolean; message: string; name?: string }
const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

/** Debounced check of a work email against Azure AD (via the backend). */
function useEmailCheck(email: string) {
  const [debounced, setDebounced] = useState('')
  useEffect(() => {
    const t = window.setTimeout(() => setDebounced(email.trim().toLowerCase()), 500)
    return () => window.clearTimeout(t)
  }, [email])
  const shaped = EMAIL_SHAPE.test(email.trim())
  const settled = debounced === email.trim().toLowerCase()
  const q = useQuery({
    queryKey: ['email-check', debounced],
    queryFn: () => api.get<EmailCheck>(`/api/admin/users/validate?email=${encodeURIComponent(debounced)}`),
    enabled: shaped && settled,
    staleTime: 30000,
    retry: false,
  })
  return { shaped, checking: shaped && (!settled || q.isFetching), result: shaped && settled ? q.data : undefined }
}

/** Tick / cross / warning shown in the right corner of the email input. Always paired with a text message below it. */
function EmailStatus({ kind }: { kind: 'checking' | 'ok' | 'bad' | 'warn' }) {
  if (kind === 'checking') return <span className="in-ic" aria-hidden><Loader2 className="i spin" style={{ color: '#8088A7' }} /></span>
  const spec = { ok: ['#1E7B3A', '#FFFFFF', Check], bad: ['#DA2D2C', '#FFFFFF', X], warn: ['#EA9D00', '#040D43', AlertTriangle] }[kind] as [string, string, typeof Check]
  const Icon = spec[2]
  return <span className="in-ic" aria-hidden><span className="in-badge pop" style={{ background: spec[0], color: spec[1] }}><Icon className="i" style={{ width: 13, height: 13, strokeWidth: 2.5 }} /></span></span>
}

function InviteForm({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const [touched, setTouched] = useState(false)
  const chk = useEmailCheck(email)
  const typed = email.trim().length > 0
  const kind: 'checking' | 'ok' | 'bad' | 'warn' | null = !typed ? null
    : chk.checking ? 'checking'
    : !chk.shaped ? (touched ? 'bad' : null)
    : chk.result ? (!chk.result.valid ? 'bad' : chk.result.verified ? 'ok' : 'warn') : null
  const message = !typed ? '' : chk.checking ? 'Checking with Azure AD…' : !chk.shaped ? (touched ? 'Enter a valid work email address.' : '') : (chk.result?.message ?? '')
  // verified in Azure AD -> its display name is used (read-only); otherwise the admin types it
  const adName = chk.result?.verified && chk.result.name ? chk.result.name : ''
  const shownName = adName || name
  const invite = useMutation({
    mutationFn: () => api.post('/api/admin/users', { email: email.trim(), name: shownName.trim(), role }),
    onSuccess: () => { toast('User added. They can now sign in.'); onDone(); onClose() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const canSend = !!chk.result?.valid && !chk.checking && !!shownName.trim() && !!role && !invite.isPending
  return (
    <section className="card card-b invite" aria-label="Invite user">
      <div className="field" style={{ flex: '2 1 280px' }}>
        <label htmlFor="ie">Work email <span className="req" aria-hidden>*</span></label>
        <div className="in-wrap">
          <input
            id="ie" className={`in ${kind === 'bad' ? 'in-bad' : kind === 'ok' ? 'in-ok' : ''}`} type="email" autoComplete="off" autoFocus required placeholder="name@company.com"
            value={email} onChange={(e) => setEmail(e.target.value)} onBlur={() => setTouched(true)}
            aria-invalid={kind === 'bad'} aria-describedby="ie-msg" style={{ paddingRight: 42 }}
          />
          {kind && <EmailStatus kind={kind} />}
        </div>
        <span id="ie-msg" className="in-msg" data-k={kind ?? ''} role="status" aria-live="polite">{message || '\u00A0'}</span>
      </div>
      <div className="field" style={{ flex: '1.5 1 220px' }}>
        <label htmlFor="in">Name <span className="req" aria-hidden>*</span></label>
        <input id="in" className="in" required readOnly={!!adName} placeholder={adName ? '' : 'Full name'} value={shownName} onChange={(e) => setName(e.target.value)} />
        <span className="in-msg">{adName ? 'Display name from Azure AD' : '\u00A0'}</span>
      </div>
      <div className="field" style={{ flex: '1 1 200px' }}>
        <label htmlFor="ir">Role <span className="req" aria-hidden>*</span></label>
        <select id="ir" className="in" required value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="" disabled>Select a role</option>
          {(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
        </select>
        <span className="in-msg">&nbsp;</span>
      </div>
      <div className="row" style={{ paddingTop: 22 }}>
        <button className="btn btn-g" onClick={onClose}>Cancel</button>
        <button className="btn btn-p" disabled={!canSend} onClick={() => invite.mutate()}>{invite.isPending && <Spin />}Add user</button>
      </div>
    </section>
  )
}

function EditUser({ u, isMe, onClose, onDone }: { u: User; isMe: boolean; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const [f, setF] = useState({ name: u.name, title: u.title, department: u.department, role: u.role })
  const dirty = f.name !== u.name || f.title !== u.title || f.department !== u.department || f.role !== u.role
  const save = useMutation({
    mutationFn: () => api.patch(`/api/admin/users/${encodeURIComponent(u.id)}`, f),
    onSuccess: () => { toast('User updated.'); onDone(); onClose() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  return (
    <Drawer title="Edit user" sub={u.id} onClose={onClose}>
      <div className="field"><label htmlFor="eu-e">Work email</label><input id="eu-e" className="in" value={u.id} readOnly disabled /><span className="muted small">The email is the sign-in identity and can't be changed. Delete and re-add the user to use a different email.</span></div>
      <div className="field"><label htmlFor="eu-n">Name</label><input id="eu-n" className="in" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
      <div className="field"><label htmlFor="eu-r">Role</label>
        <select id="eu-r" className="in" value={f.role} disabled={isMe} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>{(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</select>
        {isMe && <span className="muted small">You can't change your own role.</span>}
      </div>
      <div className="field"><label htmlFor="eu-t">Title</label><input id="eu-t" className="in" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></div>
      <div className="field"><label htmlFor="eu-d">Department</label><input id="eu-d" className="in" value={f.department} onChange={(e) => setF({ ...f, department: e.target.value })} /></div>
      <div className="row"><button className="btn btn-g" onClick={onClose}>Cancel</button><button className="btn btn-p" disabled={!dirty || !f.name.trim() || save.isPending} onClick={() => save.mutate()}>{save.isPending && <Spin />}Save changes</button></div>
    </Drawer>
  )
}

function ConfirmDialog({ title, body, confirmLabel, pending, onConfirm, onClose }: { title: string; body: ReactNode; confirmLabel: string; pending: boolean; onConfirm: () => void; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !pending) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, pending])
  return createPortal(
    <>
      <div className="scrim" onClick={pending ? undefined : onClose} aria-hidden />
      <div className="modal card" role="alertdialog" aria-modal="true" aria-labelledby="cd-t" aria-describedby="cd-d">
        <div className="card-b col" style={{ gap: 12 }}>
          <div className="row"><Trash2 className="i" style={{ color: '#DA2D2C' }} aria-hidden /><h2 id="cd-t" className="ct">{title}</h2></div>
          <div id="cd-d" className="muted">{body}</div>
          <div className="row" style={{ justifyContent: 'flex-end', marginTop: 8 }}>
            <button className="btn btn-g" onClick={onClose} disabled={pending} autoFocus>Cancel</button>
            <button className="btn btn-r" disabled={pending} onClick={onConfirm}>{pending && <Spin />}{confirmLabel}</button>
          </div>
        </div>
      </div>
    </>,
    document.body,
  )
}

function ConfirmDelete({ u, onClose, onDone }: { u: User; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const del = useMutation({
    mutationFn: () => api.del(`/api/admin/users/${encodeURIComponent(u.id)}`),
    onSuccess: () => { toast('User deleted.'); onDone(); onClose() },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  return (
    <ConfirmDialog
      title={`Delete ${u.name}?`} confirmLabel="Delete user" pending={del.isPending} onConfirm={() => del.mutate()} onClose={onClose}
      body={<p style={{ margin: 0 }}><strong style={{ fontWeight: 500 }}>{u.id}</strong> will no longer be able to sign in to Hexa Guard. Work already assigned to them is kept as it is. This is recorded in the audit trail.</p>}
    />
  )
}

/** "Delete all" with a confirmation step. `count` is what will be removed; the button is disabled when there is nothing to delete. */
function DeleteAll({ path, count, noun, consequence, onDone }: { path: string; count: number; noun: string; consequence: string; onDone: () => void }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const del = useMutation({
    mutationFn: () => api.del<{ deleted: number }>(path),
    onSuccess: (r) => { toast(`Deleted ${r.deleted} ${noun}.`); onDone(); setOpen(false) },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  return (
    <>
      <button className="btn btn-r" disabled={count === 0} onClick={() => setOpen(true)} title={count === 0 ? `There are no ${noun} to delete` : undefined}><Trash2 className="i" aria-hidden />Delete all</button>
      {open && (
        <ConfirmDialog
          title={`Delete all ${count} ${noun}?`} confirmLabel="Delete all" pending={del.isPending} onConfirm={() => del.mutate()} onClose={() => setOpen(false)}
          body={<p style={{ margin: 0 }}>{consequence} This can't be undone from the screen, but you can upload the document again. The deletion is recorded in the audit trail.</p>}
        />
      )}
    </>
  )
}

export function AdminUsers() {
  const qc = useQueryClient()
  const { user: me } = useAuth()
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)
  const [deleting, setDeleting] = useState<User | null>(null)
  const q = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<User[]>('/api/admin/users') })
  const done = () => { void qc.invalidateQueries({ queryKey: ['admin-users'] }); void qc.invalidateQueries({ queryKey: ['personas'] }) }
  return (
    <>
      <PageHeader title="Users & Roles">
        {!open && <button className="btn btn-p" onClick={() => setOpen(true)}><UserPlus className="i" aria-hidden />Invite user</button>}
      </PageHeader>
      {open && <InviteForm onClose={() => setOpen(false)} onDone={done} />}
      {q.isPending ? <Loading /> : q.isError ? <ErrorBox error={q.error} /> : (
        <section className="card"><div className="tbox"><table className="t"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th style={{ width: 96 }}><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>{q.data.map((u) => (
            <tr key={u.id}><td><span className="row"><span className="av">{u.name.split(' ').map((w) => w[0]).slice(0, 2).join('')}</span>{u.name}</span></td><td>{u.id}</td>
              <td>{ROLE_LABEL[u.role]}</td>
              <td><span className={`chip ${u.status === 'Active' ? 'st-ok' : 'st-p'}`}>{u.status}</span></td>
              <td><span className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                <button className="btn btn-g btn-sm" style={{ width: 32, padding: 0 }} onClick={() => setEditing(u)} aria-label={`Edit ${u.name}`} title="Edit"><Pencil className="i" aria-hidden /></button>
                <button className="btn btn-r btn-sm" style={{ width: 32, padding: 0 }} disabled={u.id === me?.id} onClick={() => setDeleting(u)} aria-label={`Delete ${u.name}`} title={u.id === me?.id ? "You can't delete your own account" : 'Delete'}><Trash2 className="i" aria-hidden /></button>
              </span></td></tr>))}</tbody></table></div></section>)}
      {editing && <EditUser key={editing.id} u={editing} isMe={editing.id === me?.id} onClose={() => setEditing(null)} onDone={done} />}
      {deleting && <ConfirmDelete u={deleting} onClose={() => setDeleting(null)} onDone={done} />}
    </>
  )
}

export function AdminPolicies() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['admin-policies'], queryFn: () => api.get<PolicyGroup[]>('/api/admin/policies') })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['admin-policies'] }); void qc.invalidateQueries({ queryKey: ['personas'] }) }
  return (
    <>
      <PageHeader title="Policy Library" sub="The company handbook Hexa Guard compares every circular against. Approved policy changes publish new versions here."><UploadButton path="/api/admin/policies/upload" accept=".pdf,.docx" label="Upload Policy (.pdf, .docx)" onDone={refresh} />
        <DeleteAll path="/api/admin/policies" count={q.data.reduce((n, p) => n + (p.section_count ?? p.sections?.length ?? 0), 0)} noun="policy sections" consequence="Every policy and section is removed from the library. Findings that already cite them keep their text, but their links to these policies stop working, and Ask Hexa Guard has nothing to answer from." onDone={refresh} />
      </PageHeader>
      <section className="card"><div className="tbox"><table className="t"><thead><tr><th>ID</th><th>Policy</th><th>Owner</th><th>Version</th><th>Last approved</th><th>Sections</th><th>Status</th></tr></thead>
        <tbody>{q.data.map((p) => (
          <tr key={p.id}><td><span className="id">{p.id}</span></td><td style={{ fontWeight: 500 }}>{p.name}</td><td>{p.owner}</td><td>v{p.version}</td><td>{fmtDate(p.approved)}</td><td>{p.section_count}</td>
            <td><span className="chip st-ok">Published</span>{p.pending_drafts?.length ? <span className="chip st-p" style={{ marginLeft: 6 }}>{p.pending_drafts.length} change(s) in review</span> : null}</td></tr>))}</tbody></table></div></section>
    </>
  )
}

export function AdminControls() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['admin-controls'], queryFn: () => api.get<Control[]>('/api/admin/controls') })
  const [term, setTerm] = useState('')
  const [f, setF] = useState<'All' | 'Passed' | 'Failed'>('All')
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox error={q.error} />
  const t = term.trim().toLowerCase()
  const rows = q.data.filter((c) => (f === 'All' || c.result.toLowerCase().startsWith(f.toLowerCase().slice(0, 4))) && (!t || `${c.control_id} ${c.name} ${c.owner} ${c.system}`.toLowerCase().includes(t)))
  const fails = q.data.filter((c) => c.result.toLowerCase().startsWith('fail')).length
  return (
    <>
      <PageHeader title="Control Register" sub={`${q.data.length} controls · ${fails} failing their last test`}><UploadButton path="/api/admin/controls/upload" accept=".csv" label="Upload register (.csv)" onDone={() => { void qc.invalidateQueries({ queryKey: ['admin-controls'] }); void qc.invalidateQueries({ queryKey: ['personas'] }) }} />
        <DeleteAll path="/api/admin/controls" count={q.data.length} noun="controls" consequence="Every control is removed from the register. Findings that already cite them keep their text, but their links to these controls stop working, and new gaps will no longer be raised in severity by failed controls." onDone={() => { void qc.invalidateQueries({ queryKey: ['admin-controls'] }) }} />
      </PageHeader>
      <div className="row"><input className="in" style={{ maxWidth: 320 }} placeholder="Filter by ID, name, owner, system" aria-label="Filter" value={term} onChange={(e) => setTerm(e.target.value)} />
        {(['All', 'Passed', 'Failed'] as const).map((x) => <button key={x} className={`btn btn-sm ${f === x ? 'btn-p' : 'btn-g'}`} onClick={() => setF(x)}>{x}</button>)}</div>
      <section className="card"><div className="tbox"><table className="t"><thead><tr><th>Control ID</th><th>Name</th><th>Owner</th><th>System</th><th>Frequency</th><th>Last tested</th><th>Result</th><th style={{ width: 110 }}>Policy</th></tr></thead>
        <tbody>{rows.map((c) => (
          <tr key={c.control_id} className={c.mapped_to_gap ? 'hl' : ''}><td><span className="id">{c.control_id}</span></td><td>{c.name}</td><td className="small">{c.owner}</td><td>{c.system}</td><td>{c.frequency}</td><td>{fmtDate(c.last_tested)}</td>
            <td><span className={`chip ${c.result.toLowerCase().startsWith('fail') ? 'st-r' : 'st-ok'}`}>{c.result}</span></td><td style={{ whiteSpace: 'nowrap' }}><span className="id">{c.linked_policy}</span></td></tr>))}</tbody></table></div></section>
    </>
  )
}

export function AdminSources() {
  const qc = useQueryClient()
  const toast = useToast()
  const src = useQuery({ queryKey: ['admin-sources'], queryFn: () => api.get<{ code: string; name: string; scope: string; monitoring: boolean; last_checked: string }[]>('/api/admin/sources') })
  const set = useQuery({ queryKey: ['admin-settings'], queryFn: () => api.get<Settings>('/api/admin/settings') })
  const [draft, setDraft] = useState<{ th?: string; sla?: string; block?: boolean; profile?: string }>({})
  const toggle = useMutation({
    mutationFn: (v: { code: string; on: boolean }) => api.patch(`/api/admin/sources/${v.code}`, { monitoring: v.on }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin-sources'] }),
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const save = useMutation({
    mutationFn: () => api.put('/api/admin/settings', { confidence_threshold: draft.th !== undefined ? Number(draft.th) : undefined, review_sla_days: draft.sla !== undefined ? Number(draft.sla) : undefined, block_unverified: draft.block, entity_profile: draft.profile }),
    onSuccess: () => { toast('Saved · logged to audit trail'); setDraft({}); void qc.invalidateQueries({ queryKey: ['admin-settings'] }) }, onError: (e) => toast((e as Error).message, 'error'),
  })
  if (src.isPending || set.isPending) return <Loading />
  if (src.isError || set.isError) return <ErrorBox error={src.error ?? set.error} />
  const s = set.data
  return (
    <>
      <PageHeader title="Sources & Settings" sub="Manage regulator sources and configure how findings are reviewed." />
      <section className="card" aria-labelledby="sources-heading">
        <div className="card-h"><div><h2 className="ct" id="sources-heading">Regulator sources</h2><p className="settings-description">Choose the regulators relevant to your organization.</p></div></div>
        <p className="settings-notice" id="sources-notice">Automatic monitoring is not available yet. Circulars must be uploaded manually; these switches currently save your preferences only.</p>
        {src.data.map((r) => (
          <div key={r.code} className="settings-source">
            <div className="col" style={{ gap: 2 }}><span style={{ fontWeight: 500 }}>{r.code} · {r.name}</span><span className="muted">{r.scope}</span></div>
            <label className="row" style={{ flexWrap: 'nowrap' }}><span className="muted">{r.monitoring ? 'On' : 'Off'}</span><input type="checkbox" className="switch" aria-label={`Select ${r.name}`} aria-describedby="sources-notice" checked={r.monitoring} disabled={toggle.isPending} onChange={(e) => toggle.mutate({ code: r.code, on: e.target.checked })} /></label>
          </div>))}</section>
      <section className="card" aria-labelledby="ai-settings-heading">
        <div className="card-h"><div><h2 className="ct" id="ai-settings-heading">AI settings</h2><p className="settings-description">Review model information and manage analysis settings.</p></div></div>
        <div className="card-b col" style={{ gap: 24 }}>
          <div>
            <h3 className="settings-subheading">Model configuration</h3>
            <dl className="settings-model">
              <div><dt>Primary model</dt><dd>{s.model}</dd></div>
              <div><dt>Fallback models</dt><dd>{s.fallback_models.join(', ') || 'None'}</dd></div>
              <div><dt>API keys configured</dt><dd>{s.keys_configured}</dd></div>
              <div><dt>Mode</dt><dd>{s.llm_mode}</dd></div>
            </dl>
          </div>
          <div className="field">
            <label htmlFor="prof">Company profile</label>
            <span className="muted" id="profile-help">Used by AI to assess whether a circular applies to your organization. Include your business activities and regulatory status.</span>
            <textarea id="prof" className="in" rows={5} maxLength={4000} disabled={save.isPending} aria-describedby="profile-help" placeholder="e.g. Acme Finance Ltd. is an RBI-regulated NBFC offering retail loans, and a Data Fiduciary under the DPDP Act." value={draft.profile ?? s.entity_profile} onChange={(e) => setDraft({ ...draft, profile: e.target.value })} />
          </div>
          <div>
            <h3 className="settings-subheading">Review preferences</h3>
            <p className="settings-notice" id="review-settings-notice">These preferences are saved but are not yet applied to confidence labels or review deadlines. The review queue is ordered by lowest confidence first.</p>
            <div className="settings-review">
              <div className="field">
                <label htmlFor="th">Confidence threshold · {draft.th ?? s.confidence_threshold}</label>
                <input id="th" type="range" min="0.1" max="0.95" step="0.05" disabled={save.isPending} aria-describedby="review-settings-notice" value={draft.th ?? s.confidence_threshold} onChange={(e) => setDraft({ ...draft, th: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="sla">Review SLA (days)</label>
                <input id="sla" type="number" min={1} max={30} className="in" disabled={save.isPending} aria-describedby="review-settings-notice" value={draft.sla ?? s.review_sla_days} onChange={(e) => setDraft({ ...draft, sla: e.target.value })} />
              </div>
            </div>
          </div>
          <div>
            <h3 className="settings-subheading">Guardrails</h3>
            <div className="settings-guardrail">
              <div><div style={{ fontWeight: 500 }}>Human review</div><div className="muted">AI findings are sent for human review.</div></div>
              <span className="chip st-a">Always on</span>
            </div>
            <div className="settings-guardrail">
              <div><label htmlFor="block-citations" style={{ fontWeight: 500 }}>Block unverified citations</label><div className="muted" id="block-citations-help">Prevent direct approval of obligations whose source quote could not be verified.</div></div>
              <input id="block-citations" type="checkbox" className="switch" disabled={save.isPending} aria-describedby="block-citations-help" checked={draft.block ?? s.block_unverified} onChange={(e) => setDraft({ ...draft, block: e.target.checked })} />
            </div>
          </div>
          <div className="row"><button className="btn btn-p" disabled={Object.keys(draft).length === 0 || save.isPending} onClick={() => save.mutate()}>{save.isPending && <Spin />}Save settings</button><span className="muted">Settings changes are recorded in the audit trail.</span></div>
        </div>
      </section>
    </>
  )
}
