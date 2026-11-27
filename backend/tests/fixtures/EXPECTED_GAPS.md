# EXPECTED_GAPS — answer key (PRIVATE: never send to the LLM)

This file lists the gaps planted on purpose in `policies/handbook.md` (fictional "Hexa FinServ Ltd.") and `controls/control_register.csv`. Use it to score the Map/Gap agents and to script the demo.

Type key: **missing** = the topic is absent · **partial** = covered but weaker than required · **outdated** = cites a superseded instrument · **full** = should map as covered (a negative control, so it should *not* be flagged).

Clause refs are given as ingest prints them (`ref_style` in each `.meta.json`). Page = PDF page.

## RBI — Master Direction on IT Governance, Risk, Controls and Assurance Practices (2023) · `RBI_IT_Governance_MD_2023.pdf`, pp. 1–26

| # | Type | Regulation says | Handbook / control | Severity (suggested) |
|---|---|---|---|---|
| R1 | partial | Para 6(c), p.8: ITSC shall meet **at least quarterly** | POL-03§1: ITSC meets twice a year · CTL-007 Half-yearly | high |
| R2 | partial | Para 24(c), p.17: CISO **shall not have any direct reporting relationship with the Head of IT Function**; 24(d)(vi), p.18: reports to the ED overseeing risk management | POL-01§3: CISO reports to the CIO / Head of IT | critical |
| R3 | missing | Para 24(d)(vii), p.18: CISO places a cyber risk review before the Board/RMCB/ITSC **at least quarterly** | POL-01§5: annual report only · CTL-003 Annual | high |
| R4 | missing | Para 24(a), p.17: REs shall put in place a **Cyber Crisis Management Plan (CCMP)** | No CCMP anywhere (POL-02, POL-04§3 mention neither) | high |
| R5 | partial | Para 29(a), p.21: DR drills for critical systems **at least half-yearly**; 29(c): run from the DR site for **at least a full working day** | POL-04§2: annual, two-hour window · CTL-012 Annual, **Failed** | critical |
| R6 | outdated | Annex, p.24: DBS.CO.ITC.BC.No.6/31.02.008/2010-11 dated April 29, 2011 is **consolidated** into this MD | POL-01§6 still cites the 2011 circular | medium |
| R7 | full | Para 19(c), p.15: MFA for privileged users of critical systems | POL-05§2 · CTL-015 | — |

## SEBI — CSCRF for SEBI REs (2024) · `SEBI_CSCRF_Circular_2024.pdf`, pp. 44–52

Hexa Securities is a **Qualified RE** (stated in the handbook preamble).

| # | Type | Regulation says | Handbook / control | Severity |
|---|---|---|---|---|
| S1 | missing | Para 3.3, p.44: the IT Committee shall **mandatorily include at least one external independent cybersecurity expert** | POL-03§3: MD, CIO and Head Broking Ops only | high |
| S2 | partial | Table 15 #3, p.46: cybersecurity and cyber resilience policy review **annually** | POL-01§2: every two years · CTL-001 Biennial | medium |
| S3 | partial | Table 15 #7–8, pp.46–47: user access review and privileged-activity review **quarterly** for Qualified REs | POL-05§3: six-monthly · CTL-016 (**Failed**), CTL-017 | high |
| S4 | partial | Table 19, p.49: VAPT report **within 1 month**; findings closed **within 3 months**; revalidation within 5 months | POL-07§1: 2 months · POL-07§2: 6/12 months · CTL-023 **Failed** | high |
| S5 | partial | Table 21, p.51: cyber audit **at least twice a year** for Qualified REs; Table 22: closure within 3 months | POL-07§3: once a year, 6-month closure · CTL-024 | high |
| S6 | partial | Table 15 #14, p.47: scenario-based cyber drill **half-yearly** for Qualified REs | POL-11§3: once a year | medium |
| S7 | outdated | The CSCRF supersedes SEBI/HO/MIRSD/CIR/PB/2018/147 (Dec 03, 2018): Table 1, p.34 | POL-11§2 cites the 2018 framework | medium |
| S8 | full | Para 4.2.1, p.47: ISO 27001 for MIIs and Qualified REs | POL-07§4 | — |

⚠ S7: the supersession list is on p.34, **outside** the ingested excerpt (pp. 44–52). The agent can flag S7 only by noticing that POL-11§2 relies on a 2018 framework, not the 2024 CSCRF. To make it detectable from a citation, widen the excerpt to cover pp. 33–34.

## IRDAI — Information and Cyber Security Guidelines, 2023 · `IRDAI_InfoCyberSecurity_Guidelines_2023.pdf`, pp. 9–15

| # | Type | Regulation says | Handbook / control | Severity |
|---|---|---|---|---|
| I1 | partial | p.9 (II): ISRMC members meet **at least twice a year**; quorum is the CISO + 2 members; membership includes CSO, CHRO, CTO and the Legal, Finance and Ops heads | POL-01§4: once a year, smaller membership · CTL-002 Annual | high |
| I2 | partial | p.9 (IV): policy reviewed **annually** | POL-01§2: every two years | medium |
| I3 | missing | p.10 (1): Board **receives quarterly inputs** on information security | POL-01§5: annual only | high |
| I4 | partial | p.11 (3): CISO reports to the top executive overseeing risk management, or to the CEO | POL-01§3: reports to the CIO / Head of IT | critical |
| I5 | missing | p.9 (III): **CRO assumes the CISO's responsibilities** in the CISO's absence | POL-01§3: the Head IT Ops deputises (wrong person) | medium |
| I6 | partial | p.14 (6.1): logs collected and analysed by a **24x7 SOC** | POL-06§2: 08:00–20:00 Mon–Sat · CTL-020 | high |
| I7 | outdated | The 2023 guidelines replace the 2017 Guidelines (IRDA/IT/GDL/MISC/082/04/2017) | POL-01§6 still cites the 2017 guidelines | medium |

⚠ I7: the 2017 reference number comes from secondary sources (law-firm and news write-ups), not from pp. 9–15. Detection relies on the agent comparing the cited 2017 guideline with the 2023 one.

## DPDP Act, 2023 · `DPDP_Act_2023.pdf`, pp. 1–21

| # | Type | Regulation says | Handbook / control | Severity |
|---|---|---|---|---|
| D1 | missing | Section 8(6): on a personal data breach, intimate **the Board and each affected Data Principal** | POL-08§4: internal handling + DPO only · POL-02§3: CERT-In only | critical |
| D2 | missing | Section 9: **verifiable consent of the parent** before processing a child's data | POL-08§2: no mention of children | high |
| D3 | outdated | Section 44(2)(a), p.20: **Section 43A of the IT Act is omitted** | POL-08§6 cites Section 43A and the 2011 SPDI Rules | high |

⚠ D3: the current ingest labels this clause **"Section 43(2) [2]"**. Section 44 begins on p.19 after the margin note "24 of 1997.", which `_SECTION_START` does not match. The printed ref is Section 44(2)(a).

## DPDP Rules, 2025 · `DPDP_Rules_2025.pdf`, pp. 24–41 (ingest labels these "Section N"; the Gazette prints "Rule N")

| # | Type | Regulation says | Handbook / control | Severity |
|---|---|---|---|---|
| P1 | missing | Rule 7(2)(b), p.26: detailed breach report to the Board **within 72 hours** | No timeline anywhere | critical |
| P2 | partial | Rule 6(1)(e), p.26 and Rule 8(3), p.27: keep logs and personal data **for one year** | POL-06§3: 90 days · CTL-021 | high |
| P3 | missing | Rule 8(2), p.27: inform the Data Principal **at least 48 hours before erasure** | POL-09§2: silent erasure | medium |
| P4 | partial | Rule 14(3), p.30: grievance response **within a period not exceeding 90 days** | POL-08§5: 120 days · CTL-028 **Failed** | high |
| P5 | missing | Rule 9, p.27: **publish the business contact information** of the person who answers processing questions, on the website/app and in every rights response | POL-08§5: shared mailbox only, nothing published | medium |
| P6 | full | Rule 6(1)(a): encryption, masking etc. | POL-08§3 · CTL-025 | — |

## Control-register signals (for the dashboard)
- **Failed**: CTL-005, CTL-012, CTL-016, CTL-023, CTL-028
- **Stale** (>12 months before 2026-11-27): CTL-001, CTL-002, CTL-003, CTL-010, CTL-011, CTL-022, CTL-027, CTL-029, CTL-030

## Cross-circular overlaps (good demo moment)
- POL-01§3 (CISO reports to the Head of IT) is flagged by **both** RBI R2 and IRDAI I4.
- POL-01§2 (two-year review) is flagged by **both** SEBI S2 and IRDAI I2.
- POL-06§3 (90-day logs) is flagged by DPDP Rules P2.
