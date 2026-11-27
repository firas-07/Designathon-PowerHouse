# EXPECTED GAPS (answer key: ours only, never sent to the LLM)

Policies: `docs/Company Policies/` (fictional "Hexa FinServ Ltd."). Clauses below were checked in the PDFs in `backend/data/circulars/`.

| # | Type | Policy section | What our policy says | What the circular requires (page in the stored PDF) |
|---|------|----------------|----------------------|------------------------------------------------------|
| 1 | Partial | POL-03§2 Incident Reporting | Severity 1 cyber incidents reported to CERT-In and regulator within **24 hours** | IRDAI Info & Cyber Security Guidelines 2023, p.94: report to CERT-In within **6 hours**, copy to IRDAI. SEBI CSCRF 2024, p.123: notify SEBI and CERT-In within **6 hours** |
| 2 | Missing | POL-03 / POL-04 (nothing on notifying the Data Protection Board) | Only affected customers are told, within 7 days | DPDP Rules 2025, p.26: intimate the Board **without delay**, then a detailed report within **72 hours** |
| 3 | Partial | POL-05§1 Log Retention | Logs kept **90 days**, then deleted | IRDAI 2023, p.135: logs kept for a rolling **180 days**. DPDP Rules 2025, p.27: personal data, traffic data and processing logs kept at least **one year** |
| 4 | Partial | POL-05§2 Log Storage Location | SIEM archive in a **Singapore** cloud region | IRDAI 2023, p.135: logs maintained **within the Indian jurisdiction** |
| 5 | Missing | POL-10 / POL-04 (nothing on children's data) | No mention of children or minors | DPDP Act 2023: verifiable parental consent before processing a child's personal data (confirm clause/page before the demo) |
| 6 | Outdated | POL-08§1 Basis of This Policy | Cites RBI Master Direction on IT Governance, RBI/2023-24/107 (7 Nov 2023) | Newer RBI instrument (RBI/DoS/2026-27/410, 31 Jul 2026) repeals it for commercial banks: see the team's RBI 2026 note and verify before the demo |

Controls: none yet (`backend/data/controls/` is empty). When the register is added, include failed/stale tests for log retention and incident reporting.
