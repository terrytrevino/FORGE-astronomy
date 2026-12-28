"""Public self-service transit-photometry alpha; separate from archive explorer."""
from pathlib import Path
import sys

# Streamlit multipage entry point and direct local/Fornax invocation.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import streamlit as st
from matplotlib.figure import Figure
import numpy as np
from transit_engine import Config, analyze, read_image, validate_uploads, MAX_TOTAL, MAX_FILE

st.set_page_config(page_title="FORGE | Transit photometry",layout="wide")
st.title("Transit photometry")
st.caption("FORGE public alpha · calibrated terrestrial FITS image sequences")
st.info("This is a self-service analysis, not a planet discovery service. Supply your own "
        "target ephemeris, observing site, detector calibration parameters and isolated "
        "comparison stars. Raw bias/dark/flat calibration, saturated cores, cubes, "
        "multi-extension files and arbitrary FITS formats are not supported. "
        "Use locally or in your own Fornax session for private observations.")
files=st.file_uploader("Calibrated FITS images (20–300, ≤16 MiB each, ≤256 MiB total)",
                       type=["fits","fit","fts"],accept_multiple_files=True,
                       max_upload_size=16, key="transit_files")
if st.button("Clear previous analysis"):
    st.session_state.pop("transit_results",None)
if not files:
    st.session_state.pop("transit_results",None)
    st.stop()
if sum(f.size for f in files)>MAX_TOTAL or any(f.size>MAX_FILE for f in files):
    st.error("Upload exceeds the dataset or per-file limit.");st.stop()
try:
    uploads=[(f.name,f.getvalue()) for f in files]
    records=validate_uploads(uploads)
    selection_id=tuple(r[3] for r in records)
    preview=read_image(records[0][2])
except (ValueError,OSError) as e:
    st.session_state.pop("transit_results",None)
    st.error(str(e));st.stop()
st.success(f"Validated {len(records)} distinct exposures. First: {records[0][1]}")
fig=Figure(figsize=(8,5)); ax=fig.subplots()
lo,hi=np.percentile(preview,[5,99.8]); ax.imshow(preview,origin="lower",cmap="gray",vmin=lo,vmax=max(hi,lo+1))
ax.set_xlabel("x (zero-based pixels)");ax.set_ylabel("y (zero-based pixels)")
st.pyplot(fig)
st.caption("Use the axes to locate the target and at least two comparison stars in the first chronological frame. Supply x,y coordinates in zero-based pixels, one star per line. Start with isolated, unsaturated stars of comparable brightness.")
with st.form("transit_setup"):
    target=st.text_input("Target name")
    col1,col2=st.columns(2)
    ra=col1.text_input("Target RA (ICRS degrees)")
    dec=col2.text_input("Target Dec (ICRS degrees)")
    lon=col1.text_input("Observatory longitude (degrees east)")
    lat=col2.text_input("Observatory latitude (degrees north)")
    elev=col1.text_input("Observatory elevation (m)")
    positions=st.text_area("Target x,y on first line, followed by comparison x,y")
    period=col1.text_input("Orbital period (days)")
    tc=col2.text_input("Expected mid-transit (BJD TDB)")
    window=col1.number_input("Allowed midpoint shift (minutes)",min_value=.5,max_value=180.,value=20.)
    ar=col1.text_input("Fixed scaled semimajor axis (a/R*)")
    inc=col2.text_input("Fixed inclination (degrees)")
    u1=col1.text_input("Quadratic limb-darkening coefficient u1")
    u2=col2.text_input("Quadratic limb-darkening coefficient u2")
    rp=col1.number_input("Initial radius ratio",min_value=.005,max_value=.3,value=.10,format="%.4f")
    gain=col1.text_input("Detector gain (electrons/ADU)")
    noise=col2.text_input("Read noise (electrons)")
    limit=col1.text_input("Detector linearity limit (ADU)")
    ap=col1.number_input("Aperture radius (pixels)",value=5.,min_value=2.,max_value=30.)
    inner=col2.number_input("Sky annulus inner radius (pixels)",value=8.,min_value=3.,max_value=45.)
    outer=col2.number_input("Sky annulus outer radius (pixels)",value=12.,min_value=4.,max_value=50.)
    calibrated=st.checkbox("Images are calibrated and from the same site/field/filter; DATE-OBS is UTC exposure start. I have permission to process these observations.")
    go=st.form_submit_button("Run scientific analysis",type="primary")
if go:
    st.session_state.pop("transit_results",None)
    try:
        if not calibrated: raise ValueError("Confirm the input and timing assumptions before running.")
        c=Config(target,float(ra),float(dec),float(lon),float(lat),float(elev),
             tuple(tuple(map(float,s.split(","))) for s in positions.splitlines() if s.strip()),
             float(period),float(tc),window,float(ar),float(inc),float(u1),float(u2),
             float(gain),float(noise),float(limit),ap,inner,outer,initial_rp=rp)
        progress=st.progress(0.,text="Validating and extracting differential photometry")
        summary,products,bundle=analyze(uploads,c,progress=lambda f:progress.progress(f))
        progress.empty()
        st.session_state["transit_results"]=(selection_id,summary,products,bundle)
    except (ValueError,TypeError,RuntimeError,Warning,OSError) as e:
        st.error(f"Analysis did not complete: {e}")
saved=st.session_state.get("transit_results")
if saved and saved[0]==selection_id:
    _,summary,products,bundle=saved
    st.subheader("Last completed analysis")
    st.caption("Results refer to the configuration saved in the bundle, not unsaved form edits.")
    a,b,c=st.columns(3)
    a.metric("Geometric area ratio",f"{100*summary['area_ratio_fraction']:.3f}%")
    b.metric("Residual RMS",f"{summary['rms_ppt']:.3f} ppt")
    c.metric("ΔBIC (transit − baseline)",f"{summary['delta_bic_transit_minus_baseline']:.2f}")
    st.write(summary["interpretation"])
    st.image(products["lightcurve.png"])
    st.json(summary)
    st.download_button("Download reproducible analysis ZIP",bundle,"forge_transit_analysis.zip","application/zip")
elif saved:
    st.session_state.pop("transit_results",None)
