# Regulatory map: electronic stethoscope (ESP32-S3, Wi-Fi, Li-ion) for the EU and Germany

Device: a battery-powered electronic stethoscope (Li-ion, USB-C charging, ESP32-S3, Wi-Fi). It amplifies and filters chest sounds for headphones on a 3.5 mm jack, computes the heart rate from the sound and sends it over HTTPS as a FHIR Observation. It has no ML and makes no diagnosis claim. Firmware is updated over USB only, and the diaphragm touches intact skin.
All sources accessed 2026-11-30. "Applies" means yes, no or likely. "Project assumption" marks a judgement that is not backed by a source.

## Short answer

- **MDR class IIa, Rule 10 third indent.** MDCG lists "electronic stethoscopes" as an example for that indent. A notified body is needed. The usual route is **Annex IX (QMS + technical documentation)**, the same route Eko took for the CORE 500.
- Of the listed standards, **EN ISO 13485, EN ISO 14971, EN 60601-1 (+A13:2024), EN ISO 10993-1:2025, -5, -10, -23 and EN ISO 15223-1** are harmonised under the MDR. IEC 62304, IEC 62366-1, IEC 60601-1-2, IEC 60601-1-11, ISO 20417 and IEC 81001-5-1 are not, but notified bodies expect them as state of the art.
- **RED applies** to the radio. The RED cybersecurity delegated act 2022/30 (and with it EN 18031) and the **CRA do not apply** to MDR devices; the MDR covers cybersecurity instead. **Battery Regulation Art. 11:** the battery must be removable by the end user from **18 Feb 2027**, and no medical exemption fits this device.
- **Germany:** registration runs through EUDAMED (mandatory since 28 May 2026). IFU and labels must be in German (MPDG § 8). There are no messtechnische Kontrollen (periodic metrological checks); stethoscopes are not in MPBetreibV Anlage 2. The device needs ElektroG and BattDG registrations with stiftung ear and a LUCID packaging registration. The MPDG has no "Sicherheitsbeauftragter"; the PRRC (Art. 15 MDR) takes that role.

---

## 1. MDR (EU) 2017/745

| Item | Applies | Reason | Deliverables | Sources |
|---|---|---|---|---|
| Qualification as a medical device (Art. 2(1)) | **Yes** | Its purpose is to diagnose and monitor: auscultation and heart rate. The firmware that calculates the heart rate is MDSW that is part of the device. | Intended purpose statement (users, patients, environment, indications, contraindications, claims) | [MDR], [MDCG 2019-11] |
| Classification Rule 10 | **Yes → IIa** | Active device "intended to allow direct diagnosis or monitoring of vital physiological processes" (third indent). MDCG 2021-24 rev.1 p. 44 lists "Electronic stethoscopes" as a Rule 10 example. Note 3 counts heart rate as a vital parameter. Class IIb applies only for monitoring where variations could put the patient in immediate danger. Avoid that claim, e.g. no continuous monitoring or alarms (project assumption). | Classification rationale in the technical documentation | [MDR Annex VIII], [MDCG 2021-24] p. 44 |
| Rule 11 (heart-rate software) | Likely does not raise the class | MDCG 2019-11 rev.1 p. 35 says: "Active devices, such as electronic thermometers and stethoscopes, which include MDSW intended for direct diagnosis may be classified as class IIa per Rule 10, third indent since … heart rate [is] considered decisive information for diagnosis (implementing rule 3.7)". Firmware that drives the device takes the device's class (Annex VIII, implementing rule 3.3). Even standalone, Rule 11(a)/(b) would give IIa. | Same rationale; firmware is in IEC 62304 scope | [MDCG 2019-11] p. 35, [MDR Annex VIII 3.3] |
| Rule 1 / Rule 5 (chestpiece) | Not decisive | MDCG 2021-24 p. 28 lists "Stethoscopes" (acoustic) as Rule 1 class I. Rule 5 covers invasion of the *patient's* orifices and does not apply: the diaphragm touches intact skin and the earphones are worn by the user. Implementing rule 3.5 applies the highest class (IIa). | — | [MDCG 2021-24] p. 28, [MDR Annex VIII 3.5] |
| Pending MDR reform | Watch | COM(2025) 1023 (16 Dec 2025) proposes Rule 11 changes. It is still in trilogue and not law (status per secondary sources). It does not affect Rule 10. | Re-check after it is published in the OJ | [COM(2025) 1023]; status: secondary, unverified |
| Conformity route (Art. 52(6)) | **Yes** | Class IIa: Annex IX Ch. I + III with technical documentation assessment per Annex IX 4 (sampling per MDCG 2019-13), **or** Annex XI. | ISO 13485 QMS certificate + NB certificate; Annex II/III technical documentation | [MDR Art. 52], [MDCG 2019-13] |
| Technical documentation, Annex II/III | **Yes** | — | Device description, intended purpose, design/manufacturing, **GSPR checklist (Annex I)**, benefit-risk + risk management, V&V (electrical safety, EMC, software, usability, biocompatibility, cybersecurity, battery, heart-rate accuracy), labelling/IFU, PMS plan (Annex III) | [MDR Annex I–III] |
| Clinical evaluation (Art. 61, Annex XIV) | **Yes** | IIa: literature, equivalence or own data. Equivalence to a competitor needs access to their data (Art. 61(5) is strict for IIb/III; for IIa, MDCG 2020-5 and MDCG 2023-7 apply). Realistic plan: performance data on your own device (heart-rate accuracy against an ECG reference, acoustic band) plus literature on auscultation. | CEP, CER; MDSW clinical evaluation per MDCG 2020-1 | [MDR Art. 61], [MDCG 2020-1], [MDCG 2020-5], [MDCG 2023-7], [MDCG 2020-13] |
| PMS / PMCF / PSUR | **Yes** | Art. 83–86. Class IIa: PSUR at least every 2 years (Art. 86). | PMS plan, PMCF plan/report (MDCG 2020-7/-8), PSUR (MDCG 2022-21) | [MDR], [MDCG 2025-10], [MDCG 2020-7], [MDCG 2020-8], [MDCG 2022-21] |
| Vigilance (Art. 87–92) | **Yes** | — | Vigilance procedure, FSCA process | [MDR], [MDCG 2023-3 rev.2] |
| PRRC (Art. 15) | **Yes** | Micro and small enterprises may contract the PRRC externally if the person is "permanently and continuously at their disposal" (Art. 15(2)). Qualification: degree + 1 year RA/QM experience, or 4 years of experience. | Named PRRC (qualification record) | [MDR Art. 15], [MDCG 2019-7 rev.1] |
| UDI / EUDAMED (Art. 27–31) | **Yes** | Actor and device/UDI modules declared functional by Decision (EU) 2025/2371 (OJ 27 Nov 2025). Mandatory use started six months later, on 28 May 2026 (Art. 123(3)(d) as amended by Reg. 2024/1860; date per secondary sources). | SRN; issuing entity account (GS1 etc.); Basic UDI-DI + UDI-DI; device registration before placing on market | [Decision 2025/2371], [MDCG 2018-1 rev.4] |
| EU DoC (Art. 19, Annex IV), CE (Art. 20) | **Yes** | CE with the NB number | DoC; CE label | [MDR] |
| Labelling/IFU (Annex I Ch. III 23) | **Yes** | — | Label, IFU (eIFU possible only per Reg. (EU) 2021/2226, mainly for professional users; check), symbols per ISO 15223-1 | [MDR], [Reg. 2021/2226] |
| Cybersecurity (Annex I 17.2, 17.4, 18.8) | **Yes** | Wi-Fi + HTTPS + patient data | Security risk management, threat model, SBOM, vulnerability handling, IT-environment requirements in IFU | [MDCG 2019-16 rev.1] |

**Comparable devices (public evidence):**
- **Eko CORE 500**, EU MDR DoC DOC020 v3.0 (effective 18 Jun 2025): "Class IIa … Rule 10 of annex VIII", route "Annex IX (Technical Documentation and QMS)", certificate CR-03-1189-865-25, Eurofins Electric & Electronics Finland Oy, NB 0537. Its intended purpose also covers ECG, so it is not identical to this device. [Eko DoC]
- **3M Littmann CORE**: 3M Art. 22 system statement REG-MDR-ART22-US-05-683369 rev. 4 (16 Aug 2022). It lists the Cardiology IV acoustic stethoscope as **class I**, and the Eko CORE E6 attachment as **IIa, Rule 10**, CE under the MDD (93/42/EEC). [3M Art. 22]
- **Littmann 3200**: IIa in the Estonian register, per the research report. This is **unverified**: the primary register was not opened.
- **Thinklabs One**: CE marked (brochure: "obtaining CE Mark in 2017"). The **EU class was not found** in public sources; IIa is an inference, not verified. [Thinklabs brochure], [Thinklabs support]
- No EUDAMED public-search lookup was done (unverified).

## 2. Standards and state of the art

Harmonised status is taken from the Commission's Summary List of harmonised standards for 2017/745, downloaded 2026-11-30 (includes amendments up to 2026/2479), and from Decision 2021/1182 as amended. [HS list], [CID 2021/1182]

| Standard | Applies | Harmonised under MDR? | Deliverables |
|---|---|---|---|
| EN ISO 13485:2016 (+AC:2018, A11:2021) | Yes | **Yes** (2022/6) | QMS manual, procedures, records; NB audit |
| EN ISO 14971:2019 (+A11:2021) | Yes | **Yes** (2022/757) | Risk management plan/file/report; ISO/TR 24971 as guidance |
| IEC 62304:2006+A1:2015 | Yes | **No** (state of the art) | SW development plan, safety class (likely B; project assumption), SOUP list (Zephyr, ESP-IDF/HAL, mbedTLS, …), architecture, unit/integration/system tests, maintenance and problem-resolution processes |
| IEC 62366-1:2015+A1:2020 | Yes | **No** | Usability engineering file, use specification, hazard-related use scenarios, formative/summative evaluation |
| EN 60601-1:2006 (+A13:2024) | Yes (internally powered ME equipment; type BF applied part, project assumption) | **Yes** (listed with effect from 17 Jun 2026) | Test report from a test house (CB/IECEE scheme), essential performance definition, risk-management integration |
| IEC 60601-1-2 (EMC) | Yes | **No** | EMC test report; immunity incl. RF from the device's own radio |
| IEC 60601-1-6 (usability collateral) | Yes | No (not checked in detail) | Points to IEC 62366-1 |
| IEC 60601-1-11 | Only if home use is part of the intended purpose | **No** | Avoid by limiting the intended purpose to professional users (project assumption) |
| IEC 62133-2 / UN 38.3 | Yes (cell/pack) | Not MDR-harmonised; EN 62133-2 supports the battery safety part of 60601-1, and UN 38.3 is needed for transport (ADR/IATA) | Buy cells/packs with reports; keep them in the technical documentation |
| EN ISO 10993-1:2025, -5:2009(+A11:2025), -10:2023, -23:2021(+A1:2025) | Yes (intact skin, limited exposure) | **Yes** (all four listed) | Biological evaluation plan/report; cytotoxicity, sensitisation, irritation, or justification by material data |
| EN ISO 15223-1:2021 (+A1:2025) | Yes | **Yes** | Symbols on label/IFU |
| ISO 20417:2021 | Yes | **No** | Information-supplied-by-manufacturer checklist |
| IEC 81001-5-1:2021 | Yes (connected) | **No** | Secure development lifecycle, SBOM, vulnerability management; supports MDCG 2019-16 |
| IEC 82304-1 | **No** | — | Only for standalone health software; the firmware runs on its own hardware. Relevant only for a separate server or app (project assumption) |
| ETSI EN 300 328, EN 301 489-1/-17, EN 62311/62479 | Yes (RED Art. 3) | RED-harmonised | Radio, EMC and RF-exposure test reports (Eko lists EN 300 328 V2.2.2, EN 301 489-1 V2.2.3 and -17 V3.2.4) |

## 3. Other EU law

| Act | Applies | Reason | Deliverables | Sources |
|---|---|---|---|---|
| RED 2014/53/EU | **Yes** | Wi-Fi radio equipment. Art. 3(1)(a) safety, 3(1)(b) EMC, 3(2) spectrum. | Radio/EMC/RF-exposure tests; DoC can be combined with the MDR DoC (Eko does this) | [RED], [Eko DoC] |
| Delegated Reg. (EU) 2022/30 / EN 18031 | **No** | Art. 2(1): Art. 3(3)(d),(e),(f) "shall not apply to radio equipment to which … Regulation (EU) 2017/745" also applies. Applies from 1 Aug 2025; Delegated Regulation (EU) 2023/2444 moved the date from 1 Aug 2024. | None under RED; cybersecurity is covered under the MDR | [Reg. 2022/30] |
| CRA (EU) 2024/2847 | **No** for the device | Art. 2(2)(a) excludes products to which the MDR applies. A separately sold non-medical server or app would need its own check. | — | [CRA] |
| RoHS 2011/65/EU | **Yes** (cat. 8 medical devices) | — | RoHS compliance (supplier declarations, technical file), statement in DoC | [RoHS] |
| REACH 1907/2006 | **Yes** | Art. 33 SVHC information duty for articles; MDR Annex I 10.4 also covers CMR/ED substances above 0.1 % w/w | SVHC/CMR/ED material declarations | [REACH], [MDR Annex I 10.4] |
| WEEE 2012/19/EU | **Yes** | Not under the "infective prior to end of life" exclusion | Crossed-out wheelie-bin symbol, national registration (see ElektroG) | [WEEE] |
| Battery Regulation (EU) 2023/1542 | **Yes** | Art. 11: end-user removable and replaceable from **18 Feb 2027**. Art. 11(2)(b) (as replaced by Del. Reg. 2026/1770) only covers *professional medical imaging and radiotherapy devices* and IVDs. Art. 11(3) (continuity of power) is read narrowly in the Commission Notice C(2026) 5032; its examples are implants, hearing aids and certain IVDs. A stethoscope does not fit. Also: labelling (Art. 13), CE on the battery is the battery maker's duty, EPR (Art. 54 ff.). | Design: user-replaceable cell (no special tools, or tools supplied), spare availability ≥ 5 years, replacement instructions; labelling | [Batt Reg], [Del. Reg. 2026/1770], [C(2026) 5032] |
| GPSR (EU) 2023/988 | Residual only | Art. 2(1): applies only to risks not covered by Union law with the same objective. The MDR covers this device's safety. | None beyond the MDR (project assumption) | [GPSR] |
| AI Act (EU) 2024/1689 | **No** | No "AI system" (Art. 3(1)): heart-rate detection is a fixed DSP algorithm that does not infer from learned data. Art. 6(1) high-risk would need an AI system. Re-check if ML is ever added. | Short justification in the technical documentation | [AI Act], [MDCG 2025-6] |
| GDPR (EU) 2016/679 | **Yes** (for the operator/server; for the manufacturer if it processes data) | Heart rate linked to a patient is health data (Art. 9). Art. 25 privacy by design, Art. 32 security (TLS, authentication). | Data-flow description, DPIA input for operators, privacy section in IFU | [GDPR] |
| Product Liability Directive (EU) 2024/2853 | **Yes** | Applies to products placed on the market from 9 Dec 2026; software is a product. Germany: new ProdHaftG enters into force 9 Dec 2026 (per secondary sources; BGBl. citation not verified). | Product-liability insurance; keep cybersecurity updates available (failure to update can count as a defect) | [PLD]; DE status: secondary, unverified |

## 4. Germany

| Item | Applies | Reason | Deliverables | Sources |
|---|---|---|---|---|
| MPDG | **Yes** | Implements the MDR in Germany | — | [MPDG] |
| Registration | **Yes**, through EUDAMED | DMIDS (§ 86 MPDG) is the national portal; § 96 MPDG transition (old MPG § 25 notifications) only lasts until the EUDAMED date. For a new device: SRN + UDI registration in EUDAMED. | EUDAMED actor/device registration | [MPDG § 86, § 96], [Decision 2025/2371] |
| Language (§ 8 MPDG) | **Yes** | DoC in German or English. User/patient information in **German**; English is allowed only in justified cases for professional users, with safety information in German. FSNs in German (§ 73). | German label + IFU | [MPDG § 8, § 73] |
| Sicherheitsbeauftragter | **No (term no longer used)** | The MPDG has no "Sicherheitsbeauftragter" (MPG § 30 is repealed); the PRRC under Art. 15 MDR fills that role. Penalties: § 94 MPDG. | PRRC | [MPDG] (full-text search: 0 hits) |
| MPAMIV (2021) | Indirect | Reporting duties for **users/operators** (§ 3) and handling by authorities; manufacturer vigilance follows Art. 87 MDR + § 73 MPDG | Vigilance SOP linking to BfArM forms | [MPAMIV] |
| MPBetreibV (2025) | Operator duties only | Anlage 2 (BGBl. 2025 I Nr. 263) lists audiometers, thermometers, NIBP, tonometers and dosimeters; **no stethoscopes, no heart-rate meters** → no messtechnische Kontrolle. Operators still need instruction (Einweisung) and the manufacturer's STK if it specifies one. | IFU: maintenance/safety-check instructions; say whether an STK (sicherheitstechnische Kontrolle, periodic safety inspection) is needed | [MPBetreibV Anlage 2] |
| ElektroG | **Yes** | § 2(1): all EEE. § 2(2) Nr. 10 excludes only devices expected to be infective before end of life and AIMDs. A device that private households could also use counts as B2C (§ 3 Nr. 5). Registration with stiftung ear by brand and device type before placing on market (§ 6). | stiftung ear registration (category 5 small devices, b2b or b2c), take-back guarantee if b2c | [ElektroG § 2, § 3] |
| BattDG (since Oct 2025) | **Yes** | § 5: the producer registers brand and battery category with stiftung ear before first supply; a manufacturer who imports or builds in the battery counts as the "Hersteller" of the battery. OfH membership or own take-back. | stiftung ear battery registration, OfH contract | [BattDG § 5] |
| VerpackG | **Yes** | Packaging supplied to end users, including commercial end users of service packaging, depending on the type | LUCID registration; system participation for consumer packaging, otherwise take-back documentation | [VerpackG] (not fetched; general knowledge, unverified details) |
| ProdHaftG | **Yes** | See PLD | Insurance | — |
| Gewerbe | Yes (formality) | Trade registration for commercial placing on the market | Gewerbeanmeldung | not researched |

## 5. Practical path for one developer

**Can be started in the repository now** (doc control under ISO 13485 4.2.4, e.g. Git with reviewed PRs):

1. Intended purpose and use specification: professional users only, spot-check heart rate, no alarms, no continuous monitoring. This keeps the device in IIa and outside IEC 60601-1-11.
2. Classification rationale: Rule 10 third indent, MDCG 2021-24 p. 44, MDCG 2019-11 p. 35, implementing rules 3.3 and 3.5.
3. Risk management plan and file (ISO 14971) with a security risk annex (MDCG 2019-16, IEC 81001-5-1).
4. Software development plan, software safety classification, SOUP list with versions and anomaly review, SBOM (IEC 62304).
5. Usability engineering file (IEC 62366-1): use specification, user interface, hazard-related use scenarios.
6. GSPR checklist (Annex I) mapped to standards and evidence.
7. Technical documentation index (Annex II/III skeleton), labelling/IFU draft (German + English), ISO 15223-1 symbols.
8. Clinical evaluation plan; a heart-rate verification protocol against an ECG reference.
9. Design inputs for the battery: end-user replaceable cell (Art. 11, from 18 Feb 2027).
10. QMS skeleton (ISO 13485 procedures); PMS plan.

**Needs outside parties:**
- **Company/legal entity**: manufacturer of record, PRRC (Art. 15; can be external for micro/small enterprises), product-liability insurance, stiftung ear / LUCID / EUDAMED accounts, GS1 company prefix for UDI.
- **Notified body** (class IIa): ISO 13485 QMS audit and Annex IX technical documentation assessment. Expect a long lead time. Find candidates in NANDO under MDR codes such as MDA 0306/0311/0315 (codes not verified).
- **Test house**: IEC 60601-1 (+ CB report), IEC 60601-1-2 EMC, RED radio/EMC/SAR-exposure (EN 300 328, EN 301 489-1/-17, EN 62479), ISO 10993 biocompatibility lab (or material data), battery (IEC 62133-2/UN 38.3 from the cell supplier).
- **Component makers**: TDK's T5848 datasheet states that its sensors "should not be used or sold [...] in any other life critical applications such as medical equipment" [TDK T5848]. A series device with this microphone needs TDK's written approval of the medical use, or a microphone whose maker permits it; the purchasing controls of EN ISO 13485 §7.4 cover that evidence.
- **Clinical**: a clinical investigation is probably not needed if bench and literature data are enough (MDCG 2023-7 discussion; project assumption). Any study on patients in Germany goes through BfArM via DMIDS (MPDG Kapitel 4).

---

## Sources (accessed 2026-11-30)

- [MDR] Regulation (EU) 2017/745 on medical devices, consolidated text. https://eur-lex.europa.eu/eli/reg/2017/745/oj (Annex VIII rules 1, 5, 10, 11; implementing rules 3.3, 3.5, 3.7; Art. 15, 19, 20, 52, 61, 83–92; Annex I–III, IX, XIV).
- [MDCG 2021-24] MDCG 2021-24 rev.1, Guidance on classification of medical devices, April 2026. https://health.ec.europa.eu/document/download/cbb19821-a517-4e13-bf87-fdc6ddd1782e_en?filename=mdcg_2021-24_en.pdf (p. 28 Rule 1 "Stethoscopes"; p. 44 Rule 10 "Electronic stethoscopes"; note 3 heart rate).
- [MDCG 2019-11] MDCG 2019-11 rev.1, Qualification and classification of software, June 2025. https://health.ec.europa.eu/document/download/b45335c5-1679-4c71-a91c-fc7a4d37f12b_en?filename=mdcg_2019_11_en.pdf (p. 35).
- [MDCG 2019-16] MDCG 2019-16 rev.1, Guidance on cybersecurity for medical devices, July 2020. https://health.ec.europa.eu/document/download/b23b362f-8a56-434c-922a-5b3ca4d0a7a1_en?filename=md_cybersecurity_en.pdf
- [MDCG 2019-7] rev.1 PRRC, Dec 2023. https://health.ec.europa.eu/document/download/463b4f08-44a2-4018-9957-488bf386fc3a_en?filename=md_mdcg_2019_7_guidance_art15_mdr_ivdr_en.pdf
- [MDCG 2018-1] rev.4 Basic UDI-DI, Apr 2021. https://health.ec.europa.eu/document/download/cb1bf6e5-3972-4b3a-82d9-c5946738b2a5_en?filename=md_mdcg_2018-1_guidance_udi-di_en.pdf
- [MDCG 2020-1] Clinical evaluation of MDSW, Mar 2020. https://health.ec.europa.eu/document/download/19d9e24f-2808-4e00-bfeb-75892047407d_en?filename=md_mdcg_2020_1_guidance_clinic_eva_md_software_en.pdf
- [MDCG 2020-5] Equivalence, Apr 2020. https://health.ec.europa.eu/document/download/575a0f79-e3a0-4a96-9ce0-930576c12aa2_en?filename=md_mdcg_2020_5_guidance_clinical_evaluation_equivalence_en.pdf
- [MDCG 2023-7] Exemptions from clinical investigations, Dec 2023. https://health.ec.europa.eu/document/download/1b5f9cc0-cea0-4459-921f-eaf4b4f80983_en?filename=mdcg_2023-7_en.pdf
- [MDCG 2020-13] CEAR template, Jul 2020. https://health.ec.europa.eu/document/download/02f50abc-91db-4ad9-b137-6ffedb690716_en?filename=md_2020-13-cea-report-template_en.pdf
- [MDCG 2020-7] / [MDCG 2020-8] PMCF plan / evaluation report templates, Apr 2020. https://health.ec.europa.eu/document/download/a5cdb303-c782-4010-8723-7d389af678f7_en?filename=md_mdcg_2020_7_guidance_pmcf_plan_template_en.pdf ; https://health.ec.europa.eu/document/download/11121036-696a-4589-a311-c5525bd84df3_en?filename=md_mdcg_2020_8_guidance_pmcf_evaluation_report_en.pdf
- [MDCG 2022-21] PSUR, Dec 2022. https://health.ec.europa.eu/document/download/a7df24c3-d4a3-4218-a8e0-726febfa01c2_en?filename=mdcg_2022-21_en.pdf
- [MDCG 2025-10] Post-market surveillance, Dec 2025. https://health.ec.europa.eu/document/download/a9ad86b7-1b8e-4bae-beb4-48b2b3ed2f05_en?filename=mdcg_2025-10_en.pdf
- [MDCG 2023-3] rev.2 Vigilance Q&A, Jan 2025. https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en.pdf
- [MDCG 2019-13] rev.1 Sampling of technical documentation, Dec 2024. https://health.ec.europa.eu/document/download/36268741-3591-4130-ad21-b09487ff2074_en?filename=md_mdcg_2019_13_sampling_mdr_ivdr_en.pdf
- [TDK T5848] TDK InvenSense, *T5848 Bottom Port I²S Digital Output Multi-Mode Microphone*, DS-000479 Rev 1.1, 15 September 2026, last page (notice on life-critical applications). https://d17t6iyxenbwp1.cloudfront.net/s3fs-public/2026-10/DS-000479%20T5848%20Datasheet%20v1.1.pdf, accessed 2026-12-03.
- [MDCG 2025-6] FAQ MDR/IVDR and AI Act, Jun 2025. https://health.ec.europa.eu/document/download/b78a17d7-e3cd-4943-851d-e02a2f22bbb4_en?filename=mdcg_2025-6_en.pdf
- MDCG guidance index: https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance_en
- [Decision 2025/2371] Commission Decision (EU) 2025/2371 of 26 Nov 2025, OJ L 27.11.2025, Eudamed functionality. https://eur-lex.europa.eu/eli/dec/2025/2371/oj
- [Reg. 2021/2226] Commission Implementing Regulation (EU) 2021/2226 on electronic IFU. https://eur-lex.europa.eu/eli/reg_impl/2021/2226/oj (not re-read)
- [COM(2025) 1023] Commission proposal for targeted revision of MDR/IVDR, 16 Dec 2025. https://health.ec.europa.eu/document/download/25e7ea7c-cab3-40cf-86d9-d11f5e7744d8_en?filename=md_com_2025-1023_act_en.pdf
- [CID 2021/1182] Commission Implementing Decision (EU) 2021/1182 and amendments (2022/6, 2022/757, 2023/1410, 2024/815, 2024/2631, 2025/681, 2025/2078, 2026/193, 2026/760, 2026/1231, 2026/2479). https://single-market-economy.ec.europa.eu/single-market/goods/european-standards/harmonised-standards/medical-devices_en ; consolidated text 17 Jun 2026: https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A02021D1182-20260617
- [HS list] European Commission, Summary list of harmonised standards, Regulation 2017/745 (xlsx, file name "SummaryListForLegislation_20.10.2025", content up to 2026/2479). https://single-market-economy.ec.europa.eu/document/download/2dc955f5-4d31-4099-b60a-48000153b29c_en?filename=SummaryListForLegislation_20.10.2025.xlsx
- [Eko DoC] Eko Health, EU Declaration of Conformity CORE 500, DOC020 v3.0, effective 18 Jun 2025 (distributor copy). https://media.praxisdienst.com/praxident-prod-public-files/media/ff/c8/eb/1752864990/150457-eko-core-500-ce-konformitaetserklaerung-pdf.pdf
- [3M Art. 22] 3M, EU MDR Article 22 Declaration for 3M Littmann CORE Stethoscope System, REG-MDR-ART22-US-05-683369 rev. 4, 16 Aug 2022 (distributor copy). https://media.praxisdienst.com/praxident-prod-public-files/media/60/3a/2a/1740922790/142120-8490-littmann-core-digital-stethoscope-declaration-of-conformity-pdf.pdf
- [Thinklabs brochure] Thinklabs One brochure (Eumaco). https://www.eumaco.it/content/uploads/2017/08/Thinklabs-One-Brochure-lite3.2.pdf ; [Thinklabs support] https://support.thinklabs.com/support/solutions/articles/48000949026-is-thinklabs-one-fda-cleared-
- [RED] Directive 2014/53/EU. https://eur-lex.europa.eu/eli/dir/2014/53/oj
- [Reg. 2022/30] Commission Delegated Regulation (EU) 2022/30, Art. 2(1), Art. 3. https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32022R0030
- [CRA] Regulation (EU) 2024/2847, Art. 2(2). https://eur-lex.europa.eu/eli/reg/2024/2847/oj (wording confirmed via search excerpt of EUR-Lex; page not loaded)
- [RoHS] Directive 2011/65/EU. https://eur-lex.europa.eu/eli/dir/2011/65/oj ; [REACH] Regulation (EC) 1907/2006. https://eur-lex.europa.eu/eli/reg/2006/1907/oj ; [WEEE] Directive 2012/19/EU. https://eur-lex.europa.eu/eli/dir/2012/19/oj (not re-read)
- [Batt Reg] Regulation (EU) 2023/1542. https://eur-lex.europa.eu/eli/reg/2023/1542/oj
- [Del. Reg. 2026/1770] Commission Delegated Regulation (EU) 2026/1770 of 14 Jul 2026 (OJ 22.10.2026), replacing Art. 11(2). https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32026R1770
- [C(2026) 5032] Commission Notice, guidelines on removability and replaceability of portable and LMT batteries, 14.7.2026, sec. 3.2.2, 4.1. https://environment.ec.europa.eu/document/download/17491562-50cc-443a-897f-b50848ab0a8a_en?filename=C_2026_5032_1_EN_ACT_part1_v13.pdf
- [GPSR] Regulation (EU) 2023/988, Art. 2. https://eur-lex.europa.eu/eli/reg/2023/988/oj
- [AI Act] Regulation (EU) 2024/1689, Art. 3(1), Art. 6. https://eur-lex.europa.eu/eli/reg/2024/1689/oj
- [GDPR] Regulation (EU) 2016/679. https://eur-lex.europa.eu/eli/reg/2016/679/oj
- [PLD] Directive (EU) 2024/2853. https://eur-lex.europa.eu/eli/dir/2024/2853/oj
- [MPDG] Medizinprodukterecht-Durchführungsgesetz, last amended by Art. 3 G v. 23.10.2024 I Nr. 324. https://www.gesetze-im-internet.de/mpdg/ (§ 8, § 73, § 86, § 94, § 96)
- [MPAMIV] Medizinprodukte-Anwendermelde- und Informationsverordnung of 21 Apr 2021 (BGBl. I S. 833). https://www.gesetze-im-internet.de/mpamiv/
- [MPBetreibV Anlage 2] MPBetreibV (BGBl. 2025 I Nr. 263), Anlage 2. https://www.gesetze-im-internet.de/mpbetreibv_2025/anlage_2.html
- [ElektroG] Elektro- und Elektronikgerätegesetz § 2, § 3. https://www.gesetze-im-internet.de/elektrog_2015/__2.html
- [BattDG] Batterierecht-Durchführungsgesetz § 5. https://www.gesetze-im-internet.de/battdg/__5.html
- [VerpackG] Verpackungsgesetz. https://www.gesetze-im-internet.de/verpackg/ ; LUCID: https://lucid.verpackungsregister.org (not fetched)
- Secondary research report (homelab, verification "low", USD 0.29): https://homelab-server.tail15fafc.ts.net:8088/research/2026-11-30_eu-and-german-regulatory-requirements-for-esp32-s3/report.html — used only for leads; claims above are from primary sources unless marked.

---

Written by Claude-Opus-5.5 on behalf of Nico Friedrich running in T3 Code through Claude Code.
