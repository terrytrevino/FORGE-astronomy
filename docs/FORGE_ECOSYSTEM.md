# FORGE research ecosystem

FORGE (Field Observation, Retrieval, Generation, and Evaluation) is an independent astronomy research and teaching platform. Space 4 All is the public institutional gateway; NASA Fornax and independent computers are execution environments, not interchangeable names for the software.

## Applications and access

| Application | Purpose | Access |
|---|---|---|
| [FORGE Astronomy](https://forge-astronomy-rpjevm5zy6an8falnxcyvx.streamlit.app/) | Coordinate-driven archive discovery, imaging, spectroscopy and Field Briefs | Public alpha |
| [FORGE Exoplanets research portal](https://headless-atnjlabtfpg-terrytrevino1964-1410.wix-site-host.com/) | Transit photometry research, methods, results and replication resources | Public research preview |
| [Exoplanet workbench source](https://github.com/terrytrevino/exoplanet-photometry-benchmark) | Local or Fornax execution of transit benchmarks and personal FITS library | Authorized repository users; application requires an independently running server |
| [Space 4 All](https://www.space4all.space/) | Public outreach, education and research gateway | Public |

The Exoplanets workbench is not yet a public hosted service. Authorized researchers launch it locally or within their own authenticated Fornax session; do not share a personal Jupyter proxy URL as a public application link.

## Research portfolio

- Astronomy: Orion A, M42, OMC-2/3, M45/Merope, multi-band imagery and spectroscopy. SPHEREx and PAH/dust investigations are research directions, not claims of a completed dedicated adapter.
- Exoplanets: HAT-P-32b positive control (142 FITS exposures), XO-2b conditional PSF-wing recovery (198 original exposures), WASP-39b atmospheric context and exploratory Kepler vetting. The XO-2b interface is newly implemented and awaiting runtime validation.
- Galactic dynamics: galaxy rotation-curve research is a proposed separate module; it is not an operational FORGE application.
- Learning: use the existing research portal and application guides for teaching; a dedicated learning application is a future possibility.

## Architecture and scientific discipline

Keep the two applications independently deployable. Share conventions for target identity, observing dataset identity (archive identifiers and input hashes), computational run identity, provenance, software versions and scientific products. Consolidate reusable science functions only after regression testing. The current repositories do not yet implement a single shared package or remote job scheduler.

Fornax and standalone Windows/Linux operation are design requirements. A run must preserve its input identity, configuration, output products and limitations; repeated reductions of the same observations are not independent observations. Keep proprietary observations and credentials outside public repositories.

## Release gates

1. Verify both navigation and documentation links.
2. Test new Exoplanets pages on Fornax and Windows; compare input manifests and scientific outputs.
3. Run the XO-2b interface against authorized original data and verify its baseline-sensitive outputs.
4. Implement safe configurable targets and archive/S3 retrieval; test before exposing publicly.
5. Resolve licensing and redistribution rights, isolate user data and worker execution, and establish public deployment security before inviting unrestricted use.

Preserve the original FORGE Astronomy contributor credits (D. Terry Trevino and Vivian Hom) and the separate exoplanet research acknowledgments. No NASA or university endorsement is implied.
