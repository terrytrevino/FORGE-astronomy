"use strict";
const $=id=>document.getElementById(id);
let session=null, busy=false;
const schema=[
 ["target","Target name","text"],["ra_deg","Right ascension (deg)"],["dec_deg","Declination (deg)"],["longitude_deg","Observatory longitude (deg, east +)"],["latitude_deg","Observatory latitude (deg)"],["elevation_m","Elevation (m)"],["period_days","Orbital period (days)"],["expected_tc_bjd_tdb","Expected mid-transit (BJD TDB)"],["tc_window_minutes","Midpoint search window (min)", "number",20],["a_over_rstar","a / R★"],["inclination_deg","Inclination (deg)"],["limb_u1","Quadratic limb coefficient u1"],["limb_u2","Quadratic limb coefficient u2"],["gain_e_per_adu","Gain (e−/ADU)"],["read_noise_e","Read noise (e−)"],["linearity_limit_adu","Detector linearity limit (ADU)"],["aperture_px","Aperture radius (px)","number",5],["sky_inner_px","Inner sky radius (px)","number",8],["sky_outer_px","Outer sky radius (px)","number",12],["centroid_search_px","Centroid search (px)","number",5],["initial_rp","Initial Rp/R★","number",0.1]
];
for(const [key,label,type="number",value] of schema){
 const div=document.createElement("div"), l=document.createElement("label"),i=document.createElement("input");
 l.textContent=label;l.htmlFor=key;i.id=key;i.type=type;i.required=true;
 if(type==="number")i.step=key==="centroid_search_px"?"1":"any";
 if(value!==undefined)i.value=value;div.append(l,i);$("fields").append(div);
}
function say(s){$("status").textContent=s;}
function path(s){return "api/jobs/"+session.id+"/"+s;}
async function api(url,options={}){
 const headers=new Headers(options.headers||{});
 if(session) headers.set("X-Forge-Token",session.token);
 const r=await fetch(url,{...options,headers,cache:"no-store"});
 if(!r.ok){let s=r.statusText;try{s=(await r.json()).detail||s;}catch{}throw new Error(typeof s==="string"?s:JSON.stringify(s));}
 return r;
}
async function image(id,url){const el=$(id);if(el.src.startsWith("blob:"))URL.revokeObjectURL(el.src);el.src=URL.createObjectURL(await (await api(url)).blob());el.hidden=false;}
function controls(){ $("upload").disabled=busy||!!session;$("discard").disabled=busy||!session;}
$("upload").onclick=async()=>{
 const files=[...$("files").files];
 if(files.length<20||files.length>300||files.some(f=>f.size>16*1024**2)||files.reduce((a,f)=>a+f.size,0)>256*1024**2){say("Select 20–300 FITS files within the stated limits.");return;}
 busy=true;controls();$("run").disabled=true;
 try{session=await (await api("api/jobs",{method:"POST"})).json();
 for(let i=0;i<files.length;i++){say("Uploading "+(i+1)+" of "+files.length);await api(path("frames"),{method:"PUT",headers:{"X-FITS-Filename":files[i].name,"Content-Type":"application/octet-stream"},body:files[i]});$("upload-progress").value=(i+1)/files.length;}
 say("Validating timestamps and image headers…");await api(path("preview"),{method:"POST"});await image("preview",path("preview.png"));say("Images validated. Supply scientific parameters, then run.");$("run").disabled=false;
 }catch(e){say("Upload or validation failed: "+e.message+" Delete the session before retrying.");}
 finally{busy=false;controls();}
};
$("config").onsubmit=async e=>{
 e.preventDefault();if(!session||busy)return;
 const config={};for(const [key,,type="number"] of schema)config[key]=type==="text"?$(key).value:Number($(key).value);
 config.positions=$("positions").value.trim().split(/\n/).map(s=>s.split(",").map(x=>x.trim()===""?NaN:Number(x.trim())));
 if(config.positions.length<3||config.positions.some(p=>p.length!==2||p.some(x=>!Number.isFinite(x)))){say("Enter at least three finite x,y positions.");return;}
 busy=true;controls();$("run").disabled=true;say("Running photometry and transit fit…");
 const timer=setInterval(async()=>{try{const s=await(await api(path("status"))).json();$("analysis-progress").value=s.progress;say("Analysis: "+s.state+" ("+Math.round(s.progress*100)+"%)");}catch{}},1500);
 try{const {summary:s}=await(await api(path("run"),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(config)})).json();
 clearInterval(timer);$("analysis-progress").value=1;$("metrics").replaceChildren();
 for(const [label,value] of [["Area ratio (%)",(s.area_ratio_fraction*100).toFixed(4)],["Midpoint BJD TDB",s.tc_bjd_tdb.toFixed(8)],["RMS (ppt)",s.rms_ppt.toFixed(3)],["ΔBIC (transit − baseline)",s.delta_bic_transit_minus_baseline.toFixed(2)],["Frames",s.frames],["Bootstrap successes",s.bootstrap_successes+"/"+s.bootstrap_requested]]){const d=document.createElement("div"),v=document.createElement("strong");v.textContent=value;d.append(label,v);$("metrics").append(d);}
 $("interpretation").textContent=s.interpretation;$("limits").textContent=s.limitations.join(" ");await image("curve",path("lightcurve.png"));$("results").hidden=false;say("Analysis complete. Download your reproducibility package.");
 }catch(e){say("Analysis did not complete: "+e.message);try{const s=await(await api(path("status"))).json();$("run").disabled=s.state!=="ready";}catch{}}
 finally{clearInterval(timer);busy=false;controls();}
};
$("download").onclick=async()=>{try{const blob=await(await api(path("result.zip"))).blob();const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="forge-results.zip";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);}catch(e){say(e.message);}};
$("discard").onclick=async()=>{try{await api("api/jobs/"+session.id,{method:"DELETE"});session=null;$("preview").hidden=true;$("results").hidden=true;$("run").disabled=true;$("upload-progress").value=0;$("analysis-progress").value=0;say("Session deleted.");controls();}catch(e){say(e.message);}};
