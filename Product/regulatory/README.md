# Regulatory

The digital stethoscope is a medical device under the EU Medical Device Regulation
(Regulation (EU) 2017/745, MDR) and is placed on the German market under the MPDG
(Medizinprodukterecht-Durchführungsgesetz). The MVP is a research prototype; the product needs
the evidence below before it carries a CE mark.

[regulatory-map.md](regulatory-map.md) lists every regulation and standard that applies, with
its reason, the deliverables it demands and its sources. In short:

| Topic | Position |
|---|---|
| Classification | MDR class IIa, Annex VIII Rule 10, third indent; MDCG 2021-24 names electronic stethoscopes as an example |
| Conformity assessment | Notified body, Annex IX: quality management system and technical documentation |
| Harmonised standards | EN ISO 13485, EN ISO 14971, EN 60601-1, EN ISO 10993-1/-5/-10/-23, EN ISO 15223-1 |
| State of the art | IEC 62304, IEC 62366-1, IEC 60601-1-2, ISO 20417, IEC 81001-5-1 |
| Radio | Radio Equipment Directive 2014/53/EU; its cybersecurity act and the Cyber Resilience Act exclude MDR devices, the MDR covers cybersecurity |
| Battery | Regulation (EU) 2023/1542: end-user replaceable cell from 18 February 2027, labelling, take-back |
| Environment | RoHS, REACH, WEEE; in Germany ElektroG and BattDG registration with stiftung ear, VerpackG registration in LUCID |
| Germany | EUDAMED registration, German labels and instructions for use (MPDG § 8), vigilance under MPAMIV; no periodic metrological checks under MPBetreibV |
| Data | GDPR for the heart-rate results; Product Liability Directive (EU) 2024/2853 |

## Technical documentation

Each document gets its own file here as it is written, in this order:

1. Intended purpose and use specification: professional users, spot-check of the heart rate,
   no alarms and no continuous monitoring, which keeps the device in class IIa.
2. Classification rationale.
3. Risk management plan and file (ISO 14971) with the security risk analysis.
4. Software development plan, software safety class, SOUP list and SBOM (IEC 62304).
5. Usability engineering file (IEC 62366-1).
6. General safety and performance requirements checklist (MDR Annex I).
7. Technical documentation index (MDR Annexes II and III), labels and instructions for use.
8. Clinical evaluation plan with the heart-rate verification against an ECG reference.
9. Quality management system procedures (ISO 13485) and the post-market surveillance plan.

A company as legal manufacturer, the person responsible for regulatory compliance (MDR
Article 15), a notified body, a test house and liability insurance are needed before the product
is placed on the market; the regulatory map lists what each of them covers.
