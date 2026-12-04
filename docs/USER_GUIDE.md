# FORGE Astronomy | User Guide
Public alpha v0.12 · First-time researchers and students

## 1. Start here
FORGE (Field Observation, Retrieval, Generation, and Evaluation) investigates a sky position using real archived observations. You need only a browser and an astronomical target. No NASA Fornax account, local Python installation or FITS upload is required for ordinary archive exploration. Open the sidebar if collapsed on a phone. Leave Storage on Local for the first exercise; download important results rather than relying on cloud storage persistence. Do not enter secrets or sensitive project data into the public app.

## 2. Your first investigation: Orion Nebula (M42)
**Question:** What can observations at different wavelengths tell us about the Orion Nebula and its local environment?

1. In the sidebar, find Target. Enter M42 in Object name or catalog ID.
2. Click Resolve name. Check the returned identity and coordinates, then click Use resolved object. If resolution fails, retry later or enter verified coordinates manually.
3. Choose Morphology region under Analysis mode for extended nebulosity. Leave the initial field of view and archive search radius unchanged for this first pass; record both settings.
4. Under Archive Discovery, click Search All Archives. Review the inventory and note which observatories have records. An archive record is not necessarily a usable image or spectrum of the exact target.
5. Under MAST Preview Products, click Show MAST previews. Inspect the displayed products and their metadata where available.
6. Under Spectroscopy, try Find and plot MAST spectrum. A compatible spectrum may not exist at the selected position; record that outcome rather than substituting a different object's spectrum.
7. Under Multi-band Analysis, click Acquire + Analyze. Compare the optical and near-infrared products that successfully load. Note differences in local structure and any unavailable bands.
8. Scroll to FORGE Field Brief. Confirm its identity, coordinates and attached evidence describe this investigation. Download Field Brief, and optionally copy the Shareable link. The brief is Markdown; it contains a synthesis rather than raw observations.

**Deliverable:** Write one observation supported by the displayed evidence, one plausible interpretation and one unresolved question. Record the archive, product identifiers where available, wavelength band, settings and limitations. Do not claim a discovery from an image contrast or spectral feature alone.

## 3. Coordinates and target selection
Right ascension (RA) specifies celestial longitude; declination (Dec) specifies angular position north or south of the celestial equator. FORGE uses decimal degrees; RA normally spans 0 to 360 degrees and Dec -90 to +90 degrees. If converting RA hours, multiply by 15. Use verified ICRS coordinates. Saved / reference target loads existing examples. Name resolution identifies a position, not necessarily a unique match in every archive. Check the coordinate separation and identity of any returned source.

Field of view (arcmin) controls the imaging area; Archive search radius (arcsec) controls the search neighborhood. One arcminute equals 60 arcseconds. Changing the search radius can change coverage substantially. Begin with a fresh browser session when switching to an unrelated investigation, and check that any saved or attached evidence matches the active target before exporting.

## 4. Archive discovery
Search All Archives queries the integrated core archives. MAST includes missions such as HST and JWST; SDSS provides optical imaging and spectroscopy; IRSA provides infrared catalog context; ALMA provides millimeter/submillimeter observation metadata; DSS and DASCH provide historical survey context. Counts refer to archive-specific records, not unique astronomical objects. Advanced archive controls provide additional detail. A timeout, an empty inventory, and a confirmed lack of coverage are different outcomes.

## 5. Imaging and multi-wavelength analysis
Show MAST previews displays available preview products, not necessarily calibrated science arrays. Acquire + Analyze retrieves available SDSS optical and 2MASS J, H and Ks imaging. Compare the same position and angular scale, and inspect provenance. Differences in instrument resolution, sensitivity, exposure and display stretch can mimic physical differences. Point source mode is appropriate for compact stellar targets; Morphology region examines extended local structure and background asymmetry. Neither mode alone establishes physical composition or distance.

## 6. Spectroscopy
In Spectroscopy, use Plot current target spectrum for SDSS, Plot current APOGEE spectrum for APOGEE DR17, or Find and plot MAST spectrum for compatible MAST products. Read wavelength and flux units, instrument metadata and quality information. Reference-line overlays are hypotheses for identification, not automatic abundance measurements. A spike may be a detector artifact, noise or a real feature; examine quality flags and independent evidence. The known SDSS demo is a teaching example, not evidence about your current target.

## 7. Historical and radio observations
Under Historical + Radio Discovery, choose Historical sky and Discover historical sky for DSS/DASCH coverage and Then vs. Now where SDSS is available. Different survey bands, resolutions and calibrations can produce apparent changes. Under Radio archives, use Search ASKAP / CASDA or Run extended NRAO search for specialist discovery. ALMA holdings are also available through archive discovery. Radio spectral-line capability triage identifies candidate products, not confirmed line detections.

## 8. Further investigations
**Intermediate: Merope (M45 field).** Resolve Merope, verify its position, choose Morphology region and compare available optical and infrared images. Ask whether surrounding structure is equally visible in each band. Report missing coverage and avoid attributing all differences to dust without further evidence.

**Advanced: Orion reference star.** Start a fresh session, select target_01 under Saved / reference target (APOGEE ID 2M05351344-0523402; RA 83.806016, Dec -5.394502 degrees), choose Point source and click Plot current APOGEE spectrum. Examine H-band reference features and quality information. Record units, metadata and potential artifacts. Distinguish possible line identifications from quantitative abundance determinations.

## 9. Field Brief, storage and exports
The Field Brief summarizes evidence attached to the session. Review the target name, coordinates, archive inventory, analysis and spectrum before downloading the Markdown brief or sharing its link. The link contains a compact evidence summary, not raw images or spectra; share only information appropriate for public distribution. Use available CSV exports for spectra and retain original archive identifiers. Local storage on a hosted service may be temporary or shared; do not assume privacy or durability. S3-compatible storage is an advanced configuration for authorized deployments only.

## 10. Troubleshooting and scientific limits
If the app is asleep, use its wake control. If the sidebar is hidden, expand it. If name resolution fails, check the spelling and try a verified catalog identifier or manual coordinates. If an archive times out, retry independently later; do not treat it as a non-detection. If imagery or spectroscopy is unavailable, use another supported archive or document the gap. If the brief shows mismatched evidence, start a fresh browser session and rerun only the desired target. Record errors, target coordinates, settings and the action taken when reporting problems.

FORGE is a public alpha research and teaching platform, not an automated discovery or abundance determination system. Archive availability changes. The instructions describe current interface controls, not guaranteed data retrieval.

## 11. More information
- [FORGE Astronomy source and technical documentation](https://github.com/terrytrevino/FORGE-astronomy)
- [FORGE ecosystem guide](https://github.com/terrytrevino/FORGE-astronomy/blob/main/docs/FORGE_ECOSYSTEM.md)
- [Space 4 All](https://www.space4all.space/)

FORGE Astronomy contributors: D. Terry Trevino and Vivian Hom. Archive observations retain their original credits and provenance.
