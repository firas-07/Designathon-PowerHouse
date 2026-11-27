// Shapes returned by the backend (backend/app/api/serializers.py).
export type Role = 'admin' | 'compliance_officer' | 'employee'
export type Sev = 'critical' | 'high' | 'medium' | 'low'
export type ReviewStatus = 'pending_review' | 'approved' | 'edited' | 'rejected'
export type Coverage = 'full' | 'partial' | 'none'
export type Band = 'High' | 'Medium' | 'Low'

export interface User { id: string; name: string; role: Role; title: string; department: string; status: string; last_active: string }
export interface Conf { value: number; band: Band }
export interface Cite {
  circular_id: string; doc: string; regulator: string; clause_ref: string; page: number; label: string; verified: boolean; match_score: number
}
export interface CircularRow {
  id: string; regulator: string; reference_no: string; title: string; short_name: string; issue_date: string; effective_date: string | null
  source_url: string; file_name: string; page_start: number; page_end: number; note: string; status: string; status_label: string
  applies: boolean | null; applicability_reason: string; applicability_confidence: number | null; obligations: number; approved: number
  pending_review: number; gaps: Record<Sev, number>; error: string; progress_step: number; ingested_at: string
  pages_total?: number; file_size?: number; suggested?: { ai: boolean; confidence: number }
}
export interface Obligation {
  id: string; circular_id: string; circular: string; regulator: string; clause_id: string; cite: Cite; source_quote: string; plain_summary: string
  action_required: string; applies_to: string; deadline: string | null; deadline_text: string; deadline_rel: string; obligation_type: string
  confidence: Conf; confidence_rationale: string; review_status: ReviewStatus; review_comment: string; model: string; prompt_version: string
  clause_text?: string; mappings?: Mapping[]; gap?: Gap | null
}
export interface Mapping {
  id: string; obligation_id: string; target_type: 'policy' | 'control' | 'none'; target_id: string; coverage: Coverage; outdated: boolean
  rationale: string; confidence: Conf; name?: string; text?: string; meta?: string
}
export interface Evidence { id: string; filename: string; size: number; uploaded_by: string; uploaded_at: string }
export interface Action {
  id: string; gap_id: string; obligation_id: string; circular_id: string; title: string; description: string; owner: string; owner_email: string
  due_date: string | null; due_rel: string; overdue: boolean; status: string; owner_note: string; verified_by: string; severity: Sev | ''
  gap_type: string; gap_review_status: string; cite: Cite | null; why: string; evidence: Evidence[]
  approved_policy_changes: { id: string; policy_section_id: string; proposed_text: string; review_status: string }[]
}
export interface PolicyDraft {
  id: string; gap_id: string; obligation_id: string; policy_section_id: string; policy_name: string; heading: string; owner: string; version: string
  current_text: string; proposed_text: string; change_summary: string; cite: Cite | null; confidence: Conf; review_status: ReviewStatus; review_comment: string
}
export interface Gap {
  id: string; obligation_id: string; circular_id: string; obligation_summary: string; cite: Cite | null; gap_type: string; severity: Sev
  severity_rationale: string; reason: string; policy_ref: string; owner: string; owner_email: string; due_date: string | null; due_rel: string
  overdue: boolean; confidence: Conf; confidence_rationale: string; review_status: ReviewStatus; review_comment: string; model: string
  prompt_version: string; action_ids: string[]; status: string; actions?: Action[]; policy_drafts?: PolicyDraft[]; obligation?: Obligation | null
}
export type QueueItem =
  | { kind: 'obligation'; id: string; title: string; source: string; confidence: Conf; unverified: boolean; data: Obligation }
  | { kind: 'gap'; id: string; title: string; source: string; confidence: Conf; unverified: boolean; data: Gap }
  | { kind: 'policy_draft'; id: string; title: string; source: string; confidence: Conf; unverified: boolean; data: PolicyDraft }
export interface CircularDetail extends CircularRow {
  plain_summary: string; summary_obligation_ids: string[]; progress_log: { t: string; text: string }[]; running: boolean
  obligation_list: Obligation[]; clause_count: number
}
export interface Progress { id: string; status: string; step: number; log: { t: string; text: string }[]; error: string; applies: boolean | null; running: boolean }
export interface Dashboard {
  as_of: string; open_obligations: number; total_obligations: number; pending_review: number; low_confidence_pending: number
  critical_open: number; overdue_actions: number; overdue_first: string | null; gaps_by_severity: Record<Sev, number>; open_gaps: number
  circulars: CircularRow[]; due_soon: { id: string; title: string; owner: string; severity: Sev | ''; due_date: string; rel: string; overdue: boolean }[]
}
export interface AuditRow {
  id: number; ts: string; actor: string; actor_name: string; actor_type: 'person' | 'agent'; action: string; entity_type: string; entity_id: string
  circular_id: string; before: Record<string, unknown>; after: Record<string, unknown>; comment: string; model: string; prompt_version: string
  extra: Record<string, unknown>; hash: string; prev_hash: string
}
export interface PolicyGroup {
  id: string; name: string; owner: string; version: string; approved: string; section_count?: number; pending_drafts?: string[]
  sections: { id: string; heading: string; text: string; owner: string; version: string; approved: string }[]
}
export interface Control {
  control_id: string; name: string; description: string; owner: string; owner_email: string; system: string; frequency: string
  last_tested: string; result: string; linked_policy: string; mapped_to_gap: boolean
}
export interface Settings {
  model: string; fallback_models: string[]; llm_mode: string; keys_configured: number; confidence_threshold: number; review_sla_days: number
  block_unverified: boolean; entity_profile: string; human_approval_always_on: boolean
}
export interface AskSuggestion { question: string; section_id: string; policy: string }
export interface AskAnswer { answerable: boolean; answer: string; sources: { id: string; name: string; heading: string; approved: string; excerpt?: string }[]; error?: boolean; related?: AskSuggestion[] }
export interface SampleCircular { file_name: string; regulator: string; title: string; reference_no: string; registered_as: string | null }

export interface Assignee { id: string; name: string; title: string; role: string; status: string; label: string }
