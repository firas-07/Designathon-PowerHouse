# Hexa FinServ Ltd. — Internal Policy Handbook

> **Mock handbook for Designathon demo — fictional organisation 'Hexa FinServ Ltd.'**
> Every name, email, system and policy statement in this file is invented for testing.
> It is not legal advice and does not describe any real company.

Hexa FinServ Ltd. is a fictional financial group with three regulated businesses:
- **Hexa FinServ Bank**: a commercial bank (regulated by RBI)
- **Hexa Securities**: a stock broker and depository participant, categorised internally as a Qualified RE under SEBI CSCRF (regulated by SEBI)
- **Hexa General Insurance**: a general insurer (regulated by IRDAI)

As a Data Fiduciary, the group also processes customers' personal data under the DPDP Act, 2023.

Handbook version 4.2 · Approved by the Board on 15 January 2025 · Next scheduled review: January 2027

---

## POL-01 Information Security Policy

### POL-01§1 Purpose and Scope
Owner: Ananya Iyer (CISO)

This policy sets the minimum information security requirements for all Hexa FinServ group entities, employees, contractors and third parties who access group information assets. It covers information in any form, including data held in Core Banking, CRM, the Trading Platform, the Policy Admin System and the Data Warehouse.

### POL-01§2 Governance and Policy Review
Owner: Ananya Iyer (CISO)

This policy is owned by the CISO and approved by the Board. It is reviewed once every two years, or earlier if a major incident occurs. Changes are communicated to employees by email and intranet notice.

### POL-01§3 Chief Information Security Officer
Owner: Deepa Krishnan (CIO / Head of IT)

The CISO is a senior executive of the rank of General Manager and reports to the CIO / Head of IT. The CISO is responsible for the information security programme, security standards, security awareness and coordination with external agencies. In the absence of the CISO, the Head of IT Operations takes interim decisions.

### POL-01§4 Information Security Risk Management Committee
Owner: Vikram Rao (CRO)

The Information Security Risk Management Committee (ISRMC) consists of the CRO, CISO, CIO, Head of IT Operations and Head Compliance. It approves security exceptions and policy changes. The ISRMC meets once a year.

### POL-01§5 Board Reporting
Owner: Ananya Iyer (CISO)

The CISO presents an annual information security report to the Board covering incidents, audit findings and key projects.

### POL-01§6 Regulatory Basis
Owner: Suresh Pillai (Head Compliance)

For Hexa General Insurance, this policy implements the IRDAI Guidelines on Information and Cyber Security for Insurers (IRDA/IT/GDL/MISC/082/04/2017 dated 7 April 2017). For Hexa FinServ Bank, it implements the RBI circular DBS.CO.ITC.BC.No.6/31.02.008/2010-11 dated April 29, 2011 (Working Group on Information Security, Electronic Banking, Technology Risk Management and Cyber Frauds).

---

## POL-02 Cyber Security and Incident Response Policy

### POL-02§1 Cyber Security Policy
Owner: Ananya Iyer (CISO)

The group maintains a Board-approved cyber security policy that is separate from the Information Security Policy. It defines the cyber threat landscape relevant to banking, broking and insurance operations and the controls used to manage it.

### POL-02§2 Incident Classification
Owner: Farhan Qureshi (Head SOC)

Security incidents are classified as Critical, High, Medium or Low based on their impact on customers, financial loss and regulatory exposure. Critical and High incidents are escalated to the CISO within 2 hours of detection.

### POL-02§3 Incident Reporting to Authorities
Owner: Ananya Iyer (CISO)

Cyber incidents are reported to CERT-In in line with CERT-In directions. The CISO decides whether any incident must also be reported to a sector regulator. Root-cause analysis is completed within 30 days of incident closure.

### POL-02§4 Incident Review
Owner: Ananya Iyer (CISO)

All Critical incidents are reviewed by the ISRMC, together with lessons learned and corrective actions.

---

## POL-03 IT Governance Policy

### POL-03§1 IT Strategy Committee
Owner: Deepa Krishnan (CIO / Head of IT)

The Board has constituted an IT Strategy Committee (ITSC) of three directors. The Chairperson is an independent director with more than ten years of experience leading technology programmes. The ITSC meets at least twice a year to review IT strategy, IT risk and major technology investments.

### POL-03§2 IT Steering Committee
Owner: Deepa Krishnan (CIO / Head of IT)

An IT Steering Committee of senior management, chaired by the CIO, meets every quarter to monitor IT projects, IT performance and resource allocation.

### POL-03§3 Hexa Securities IT Committee
Owner: Nisha Bhatt (Compliance Officer, Hexa Securities)

Hexa Securities has an IT Committee made up of the Managing Director, the CIO and the Head of Broking Operations. The committee meets every quarter to review technology issues, cyber security compliance and audit observations for the securities business.

### POL-03§4 Technology Refresh
Owner: Rahul Mehta (Head IT Ops)

IT Operations keeps an inventory of hardware and software with end-of-support (EOS) dates and refreshes assets before they reach EOS.

---

## POL-04 Business Continuity and Disaster Recovery Policy

### POL-04§1 Business Continuity Plan
Owner: Rahul Mehta (Head IT Ops)

Each business unit maintains a Business Continuity Plan, including a Business Impact Analysis that sets the Recovery Time Objective (RTO) and Recovery Point Objective (RPO) for its critical processes.

### POL-04§2 Disaster Recovery Drills
Owner: Rahul Mehta (Head IT Ops)

DR drills for critical systems (Core Banking, Trading Platform and Policy Admin System) are conducted once a year. A drill involves restoring the systems at the DR site and verifying data consistency for a two-hour window. Issues found during a drill are logged and fixed before the next annual drill.

### POL-04§3 Crisis Communication
Owner: Suresh Pillai (Head Compliance)

During a declared crisis, communication to customers, regulators and the media is approved by the MD & CEO and coordinated by Corporate Communications.

---

## POL-05 Access Control Policy

### POL-05§1 User Access Provisioning
Owner: Ananya Iyer (CISO)

Access is granted on a need-to-know and least-privilege basis using a role-based access control matrix approved by business owners. Access requests outside the matrix need written approval from the CISO.

### POL-05§2 Privileged Access
Owner: Ananya Iyer (CISO)

Privileged users of critical information systems must use multi-factor authentication. Privileged sessions go through the PAM vault and are recorded.

### POL-05§3 Access Reviews
Owner: Ananya Iyer (CISO)

Business owners re-certify user access rights every six months. Activity logs of privileged users are reviewed every six months. Unused accounts are disabled after 90 days of inactivity.

### POL-05§4 Remote Access
Owner: Rahul Mehta (Head IT Ops)

Remote access to group systems is allowed only from managed devices over the corporate VPN with multi-factor authentication.

---

## POL-06 Logging and Security Monitoring Policy

### POL-06§1 Audit Trails
Owner: Farhan Qureshi (Head SOC)

Every application that processes customer or financial data must generate audit trails of user activity, administrative changes and failed logins. These audit trails are forwarded to the SIEM.

### POL-06§2 Security Operations Centre
Owner: Farhan Qureshi (Head SOC)

The Security Operations Centre (SOC) monitors SIEM alerts from 08:00 to 20:00 IST, Monday to Saturday. Outside these hours, critical alerts are sent by email to the on-call engineer.

### POL-06§3 Log Retention
Owner: Farhan Qureshi (Head SOC)

Application, access and security logs are retained in the SIEM for 90 days and then deleted to manage storage costs.

---

## POL-07 Vulnerability Management and Security Testing Policy

### POL-07§1 Vulnerability Assessment and Penetration Testing
Owner: Ananya Iyer (CISO)

All internet-facing applications and critical systems undergo Vulnerability Assessment and Penetration Testing (VAPT) once a year by a CERT-In empanelled auditor. The VAPT report is submitted to the IT Committee within two months of completing the VAPT.

### POL-07§2 Closure of VAPT Findings
Owner: Rahul Mehta (Head IT Ops)

Critical and High VAPT findings are closed within six months of the report. Medium and Low findings are closed within twelve months. Open findings are tracked in the vulnerability register.

### POL-07§3 Hexa Securities Cyber Audit
Owner: Nisha Bhatt (Compliance Officer, Hexa Securities)

Hexa Securities has a cyber audit once a year by a CERT-In empanelled auditor. The audit report is submitted to the stock exchanges and depositories, and observations are closed within six months.

### POL-07§4 ISO 27001 Certification
Owner: Ananya Iyer (CISO)

Hexa Securities and Hexa FinServ Bank maintain ISO 27001 certification for their data centres and core operations. The certificate and surveillance audit reports are kept by the CISO's office.

---

## POL-08 Data Protection and Privacy Policy

### POL-08§1 Scope and Role
Owner: Kavitha Nair (DPO)

Hexa FinServ is a Data Fiduciary for customer, employee and prospect personal data. This policy applies to all processing of digital personal data by the group and by its Data Processors.

### POL-08§2 Notice and Consent
Owner: Kavitha Nair (DPO)

Before collecting personal data, customers receive a privacy notice that sets out the purpose of processing. Consent is captured on the Mobile App and web onboarding journeys and stored in CRM. Customers can withdraw consent through the Mobile App.

### POL-08§3 Security Safeguards
Owner: Ananya Iyer (CISO)

Personal data at rest in Core Banking, CRM and the Data Warehouse is encrypted with AES-256. Personal data in non-production environments is masked. Contracts with Data Processors require them to take reasonable security safeguards.

### POL-08§4 Personal Data Breach
Owner: Kavitha Nair (DPO)

A suspected personal data breach is handled as a security incident under POL-02. The DPO is informed of any incident that involves customer data.

### POL-08§5 Grievance Redressal and Contact
Owner: Meera Joshi (Customer Service Head)

Customers can raise privacy complaints through the branch network, the call centre or privacy@example.com. Complaints are resolved within 120 days.

### POL-08§6 Legal Basis
Owner: Kavitha Nair (DPO)

This policy implements Section 43A of the Information Technology Act, 2000 and the Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011.

---

## POL-09 Data Retention and Disposal Policy

### POL-09§1 Retention Schedule
Owner: Kavitha Nair (DPO)

Customer records are retained for the periods set out in the group retention schedule, which follows statutory requirements for banking, securities and insurance records.

### POL-09§2 Disposal
Owner: Rahul Mehta (Head IT Ops)

At the end of the retention period, data is securely erased from production systems and backups within the next quarterly disposal cycle. Physical media is shredded or degaussed by an approved vendor.

---

## POL-10 Third-Party and Vendor Risk Policy

### POL-10§1 Vendor Due Diligence
Owner: Arjun Sethi (Head Procurement)

Before onboarding, every vendor that accesses group information assets undergoes a security risk assessment. Vendors are classified as Critical, High or Standard.

### POL-10§2 Periodic Vendor Review
Owner: Arjun Sethi (Head Procurement)

Critical vendors are reassessed every year and other vendors every two years. Systems managed by third-party service providers are reviewed during the vendor reassessment.

---

## POL-11 Hexa Securities Cyber Resilience Addendum

### POL-11§1 Applicability
Owner: Nisha Bhatt (Compliance Officer, Hexa Securities)

This addendum applies to the broking and depository participant business of Hexa Securities, in addition to POL-01 to POL-10.

### POL-11§2 Regulatory Basis
Owner: Nisha Bhatt (Compliance Officer, Hexa Securities)

This addendum implements the SEBI Cyber Security & Cyber Resilience framework for Stock Brokers / Depository Participants (SEBI/HO/MIRSD/CIR/PB/2018/147 dated December 03, 2018).

### POL-11§3 Cyber Resilience Drills
Owner: Nisha Bhatt (Compliance Officer, Hexa Securities)

Hexa Securities conducts a cyber security scenario-based drill once a year to test its recovery plan. The results are reported to the IT Committee.
