# Research: Public incident triage protocols for didactic multi-agent benchmark

- **Slug:** `2026-11-22-incident-triage-protocols`
- **Date:** 2026-11-22
- **Status:** complete
- **Triggered by:** Domain and protocol selection for the AI coursework project (`ia-quatro-paradigmas`).
- **Informed:** `protocols/incident_triage_protocol_v1.json`, `docs/decisions/ADR-001-domain-and-protocol.md`, `docs/report/relatorio.md`.

## Question

Which verifiable public incident-triage references can anchor a synthetic, didactic IT incident triage protocol without personal data, without real decisions on people, and without falsely attributing invented decision thresholds to a real standard?

## Sources

### [NIST Special Publication 800-61 Revision 3: Incident Response Recommendations and Considerations for Cybersecurity Risk Management](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
- **Authors / Org:** Alexander Nelson, Sanjay Rekhi, Karen Scarfone, Murugiah Souppaya (NIST)
- **Type:** spec
- **Published:** 2025-04-03
- **Accessed:** 2026-11-22
- **Relevance:** high
- **What this contributed:** Provides the authoritative framing for cybersecurity incident response aligned with NIST CSF 2.0 (Govern, Identify, Protect, Detect, Respond, Recover) and replaces SP 800-61 Rev. 2. Grounded our separation between confirmed exfiltration/critical security containment and unconfirmed security suspicion requiring investigation.
- **Quoted:**
  > "Incident Response Recommendations and Considerations for Cybersecurity Risk Management: A CSF 2.0 Community Profile" (DOI: 10.6028/NIST.SP.800-61r3)

### [Site Reliability Engineering: Chapter 14, Managing Incidents](https://sre.google/sre-book/managing-incidents/)
- **Authors / Org:** Andrew Stribblehill, edited by Betsy Beyer, Chris Jones, Jennifer Petoff, Niall Richard Murphy (Google / O'Reilly)
- **Type:** vendor doc
- **Published:** 2016
- **Accessed:** 2026-11-22
- **Relevance:** high
- **What this contributed:** Grounded two core principles in our synthetic protocol and conflict resolution policy: severity should reflect user and business impact rather than technical complexity, and responders should favor early declaration when critical impact is uncertain ("when in doubt, declare") because downgrading later is cheaper than delaying containment.

## Synthesis

IT incident triage is a clean, reproducible didactic domain for comparing four AI paradigms because it combines deterministic policy thresholds (security containment, core outage criteria), uncertain partial telemetry (missing monitoring signals suitable for Bayesian marginalization), unstructured free-text incident reports (suitable for LLM reading), and cross-checking between text reports and structured telemetry (suitable for neuro-symbolic extraction plus symbolic validation/veto).

Because real organizations customize numerical thresholds to their own SLOs, we define a local, versioned, explicitly **synthetic** protocol (`PROTO-IT-TRIAGE v1.0.0`) in `protocols/incident_triage_protocol_v1.json`. Every section declares its inspiration (NIST SP 800-61 Rev. 3 or Google SRE Ch. 14) while explicitly stating that the exact severity thresholds and rule mappings are didactic inventions for this coursework.

## Downstream uses

- [ADR-001: Domain and synthetic protocol](../decisions/ADR-001-domain-and-protocol.md)
- [Protocol v1.0.0](../../protocols/incident_triage_protocol_v1.json)
- [Relatorio tecnico](../report/relatorio.md)
