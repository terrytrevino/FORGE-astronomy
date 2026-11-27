# FORNAX / FORGE — Exoplanet archival candidate validation (2026-11-27)

## Purpose and scope
Extend the existing observational astronomy research program with a **separate exploratory archival transit-signal validation track**. Keep the HAT-P-32b / XO-2b cross-pipeline benchmark as the near-term publication target. FORGE remains the coordinate-driven, multi-archive investigation interface, and the private `terrytrevino/exoplanet-photometry-benchmark` repository holds the methodological analyses. NASA FORNAX/Fornax-compatible storage is an integration target; do not imply new data were deposited there yet.

## External report — provenance and claim boundaries
Primary reporting: OpenAI (2026-11-24), [Searching for distant planets with Astra](https://openai.com/index/searching-for-distant-planets-with-astra/).
- Kevin Bond searched public Kepler observations of about 100,000 stars; >200 signals, including 10 previously confirmed planets.
- **KIC 5689121:** possible transit recurrence ~13.77 d; inferred candidate radius ~2.4 R_Earth *if planetary*.
- **KIC 6691030:** possible recurrence ~4.8 d; candidate described as sub-Neptune-sized *if planetary*.
- An astronomer at the SETI Institute independently **recovered the two transit-like signals**, not the planets' physical identities.
- Ethan Byrd's separate Astra-assisted work screened ~19 million stars and flagged 49 initial candidates, one sent to TESS researchers.
- These claims are from a public research account, not a peer-reviewed catalog. Do not call the two Kepler objects confirmed planets, and do not claim SETI independently confirmed planets. Use published catalog identifiers and independently downloaded light curves in subsequent work.

## Existing validated benchmark
See the README and reports of `terrytrevino/exoplanet-photometry-benchmark`.
1. HAT-P-32b: 142-frame AIJ/EXOTIC/Python positive control, with independent Python FITS extraction.
2. XO-2b: original 198-image observing sequence, 197-frame PSF-wing reduction; conditional recovery 1.150% under pre-specified linear baseline, versus expected ~1.11%. Signal decreases markedly under alternative detrending and should remain labeled conditional.
3. Manuscript claim should emphasize **reproducibility, extraction bias, correlated noise, clock/location provenance and model choice**, not novel planet discovery.

## Candidate validation protocol — new track, not benchmark results
1. Resolve KIC identifiers and celestial coordinates via SIMBAD/MAST; confirm Kepler quarter availability.
2. Download original Kepler light curves and provenance from MAST, preserving checksums and data-release versions.
3. Search for known KOI/TCE/EB or contamination flags in NASA Exoplanet Archive, Kepler EB catalog and Gaia neighbors.
4. Run independent BLS and/or TLS searches with explicit detrending windows, transit masking, and pre-registered thresholds; injection/recovery experiments for sensitivity and false alarms.
5. Compare odd/even depths, secondary eclipses, centroid motion, dilution/blending, transit shape and ephemeris across quarters.
6. Estimate stellar parameters and fit candidate transit models with uncertainty and time-correlated noise; do not infer planet mass from brightness dips.
7. Assess follow-up feasibility from target brightness, ephemeris uncertainty and ground-based transit depth; flag potential telescope limitations.
8. Preserve result status as **signal recovered / candidate vetted / false positive / unresolved**, with paper-ready data provenance.

## Immediate deliverables
- Candidate target manifests for KIC 5689121 and KIC 6691030 (not yet retrieved).
- A one-page manuscript outline for the existing benchmark, separating completed results from missing manuscript elements.
- A short FORGE Field Brief for each candidate once archival coordinates and independent tests have been run.
- A data-product policy for MAST/Kepler archival files and derived FITS/CSV/plots.

## Publication sequence
**Manuscript A first:** Cross-pipeline reproducibility of HAT-P-32b and conditional XO-2b PSF-wing recovery.
**Manuscript B, contingent on validation:** AI-assisted archival candidate recovery/false-positive discrimination across independent algorithms. No discovery claims without appropriate vetting and follow-up.

## Follow-up references
- https://openai.com/index/searching-for-distant-planets-with-astra/
- https://archive.stsci.edu/missions-and-data/kepler
- https://exoplanetarchive.ipac.caltech.edu/
- https://github.com/terrytrevino/exoplanet-photometry-benchmark (private)
