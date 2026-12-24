# FORGE Molecular Cloud Laboratory (MCL) - pilot v0.1

Research branch inside FORGE Astronomy, independent of the exoplanet transit workbench. Primary execution target: authenticated **NASA Fornax Science Console** (JupyterLab). Also portable to Python 3.11+ on a standalone machine. No NASA endorsement implied.

## Start in Fornax

1. Open https://fornax.sciencecloud.nasa.gov/ and launch the Science Console. See https://docs.fornax.sciencecloud.nasa.gov/compute-environments/ and https://docs.fornax.sciencecloud.nasa.gov/data-access/.
2. In a Fornax terminal, clone the public branch into a new directory (avoid overwriting an existing checkout):

   ```bash
   git clone --branch research/molecular-clouds https://github.com/terrytrevino/FORGE-astronomy.git forge-mcl
   cd forge-mcl/research/molecular_clouds
   ```

3. Open `01_fornax_archive_pilot.ipynb` in JupyterLab. Select a Python kernel, install missing packages into that kernel using the optional first cell, restart it if needed, and execute cells in order. Run `python -m unittest -v test_moments` from this directory for the numerical unit tests (requires NumPy).
4. The notebook retrieves the public small IRAM spectrum and queries CADC and Dataverse metadata. Large downloads are opt-in by design. Never share an authenticated Jupyter proxy URL or credentials.
5. Re-run on the same data using the saved manifests and hashes; keep inputs/outputs on Fornax storage or authorized S3 rather than Git. Record Python/package versions and site-specific configurations in each run.

## Scope and evidence

The pilot looks for molecular and infrared agreement in NGC 7129. Use FIRS 2's published ICRS position (21h43m01.8s +66d03m27s, SIMBAD) for a provisional 10 arcmin search radius, **not** as the exact infrared-asymmetry position. Replace this search center and radius or add a region polygon from the original infrared FITS/WCS before testing spatial overlap.

- NGC 7129: IRAM 1-D spectroscopy is catalogued and small enough for the first real-data exercise. Herschel pointed spectroscopy is supported by published observation identifiers. Legacy JCMT molecular mapping was published; individual public spatial-cube products have not yet been confirmed. A pointed FIRS 2 spectrum is not evidence of spatial coverage of the infrared feature. Prior maps describe a cavity and molecular ridges; do not treat this as a new discovery without comparison to that literature.
- NGC 1333: priority comparison, GBT GAS DR2 ammonia and FCRAO COMPLETE Perseus 13CO cubes; retrieve public datasets by archive identifiers, not guessed file URLs.
- Orion A: CARMA-NRO 12CO/13CO/C18O PPV cubes for matched-beam comparison.
- TMC-1: GOTHAM calibrated spectra for cold chemistry (not automatically maps).
- L1544: GLUCOSE projects GBT22A-435 and GBT24B-077; public calibrated-product status unresolved. Ask the archive/PI for access separately if required.

See `catalog.json` for source links, access status, product type, and limitations. Archival release/metadata evidence is distinct from downloaded, checksummed, and scientifically validated data. Do not assume public availability permits redistribution. Cite original papers and the archives; no third-party data are included here.

## Scientific workflow

1. Archive inventory (target identifiers, observation IDs, footprints, rest frequencies, beams, velocity frames, sizes/rights).
2. Save original data in per-run storage; hash bytes and record source query, versions, product level, units, date/time and calibration provenance.
3. Inspect FITS HDUs, celestial/spectral WCS, units, rest frequency, velocity convention/frame, beam (including per-plane beams), masks, channel spacing, RMS and baseline. Confirm the data are a PPV cube, not a 2-D image or 1-D table.
4. Choose emission and line-free velocity windows before comparing regions; measure noise and construct a coherent emission mask. Use optically thin tracers or hyperfine fits where appropriate. NH3 temperature needs a joint line model, not a moment ratio. A line detection or brighter emission is not automatically greater gas density or molecular abundance.
5. Match angular resolution and reproject onto a common grid using valid footprints. Check projected coverage and primary-beam/missing-short-spacing effects. Compare the same transitions, physical scales, velocity frames, and intensity calibration (T_A* vs T_MB etc.).
6. Compare source region to multiple matched control regions; propagate uncertainty with beam-correlated samples. Separate illumination/dust-temperature effects, optical depth, excitation, abundance, and kinematics.

The notebook includes a FITS inspection step and a guarded diagnostic moment routine, not a validated abundance inference or production FORGE Web integration. No large cube retrieval or spatial overlap has been executed in Fornax yet. The local numerical test uses synthetic data only.
