"use strict";
const $ = id => document.getElementById(id);
const state = {meta:null, available:[], candidates:[], result:null, version:0, timer:null, controller:null};
const esc = s => String(s ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct = p => `${(p*100).toFixed(1)}%`;
const money = v => new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(v);
const time = s => s ? new Intl.DateTimeFormat("en-US",{timeZone:"America/Los_Angeles",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date(s)).replace(/^24:/,"00:") : "n/a";
const localDate = s => s ? new Intl.DateTimeFormat("en-CA",{timeZone:"America/Los_Angeles",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(s)) : "";
const dateLabel = s => new Intl.DateTimeFormat("en-US",{timeZone:"UTC",month:"short",day:"numeric",year:"numeric"}).format(new Date(`${s}T12:00:00Z`));
const threshold = () => Number($("threshold").value)/100;

async function api(url, options={}) {
  const response=await fetch(url, options);
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || "Unable to load this comparison.");
  return data;
}
function error(message) {$("error").textContent=message;$("error").hidden=!message;}
function empty(title, text) {
  state.result=null;$("export").disabled=true;$("results").hidden=true;
  $("unavailable-title").textContent=title;$("unavailable-text").textContent=text;$("unavailable").hidden=false;
}
function destination() {return state.meta.destinations.find(x=>x.destination_id===$("destination").value);}
function tripHeading() {
  const d=destination();
  $("trip-origin").textContent=$("origin").value;$("trip-city").textContent=d.city;
  $("trip-date").textContent=`${dateLabel($("service-date").value)} · service night`;
  $("station-name").textContent=`${d.destination_station} · ${d.destination_agency==="CT"?"Caltrain":"BART"}`;
}
function scenarios() {
  const dest=$("destination").value, airport=Number($("airport").value);
  const buffers=[...new Set(state.meta.scenarios.filter(s=>s[0]===dest && s[2]===airport).map(s=>s[1]))];
  const previous=Number($("transfer").value);
  $("transfer").innerHTML=buffers.map(v=>`<option value="${v}">${v} minutes</option>`).join("");
  if(buffers.includes(previous)) $("transfer").value=String(previous);
  tripHeading();
}
function payload() {
  return {service_date:$("service-date").value,origin:$("origin").value,destination_id:$("destination").value,
    minimum_transfer_minutes:Number($("transfer").value),gate_to_platform_minutes:Number($("airport").value),
    minimum_probability:threshold(),transit_fare_usd:Number($("transit-fare").value),
    rideshare_cost_usd:Number($("rideshare").value),candidates:state.candidates};
}
function cancelPending() {
  state.version++; clearTimeout(state.timer); if(state.controller) state.controller.abort();
  state.result=null;$("export").disabled=true;
}
async function loadFlights(useDemo=false) {
  cancelPending();const version=state.version;
  state.available=[];state.candidates=[];
  error("");$("loading").hidden=false;$("results").hidden=true;$("unavailable").hidden=true;
  $("main").classList.remove("busy");tripHeading();
  try {
    const data=await api(`/api/flights?${new URLSearchParams({service_date:$("service-date").value,origin:$("origin").value})}`);
    if(version!==state.version) return;
    state.available=data.flights;
    if(!data.flights.length) {
      empty(data.date_in_coverage?"No flights for this trip":"Outside the supplied schedule coverage",
        data.date_in_coverage?"No verified scheduled arrivals match this origin and service night. Try another origin or date.":"This demonstration uses 2025 and January–August 2026 schedule snapshots. No probability is generated without a matching flight schedule.");
      return;
    }
    let flights=useDemo?data.flights.filter(r=>state.meta.default_flight_ids.includes(r.flight_id)):[];
    if(!flights.length) {
      const latest=data.flights.slice(-5);
      flights=latest.length>=3?[latest[0],latest[Math.floor(latest.length/2)],latest.at(-1)]:latest;
    }
    const fares=[260,220,165];
    state.candidates=flights.map((r,i)=>({flight_id:r.flight_id,ticket_price_usd:fares[i]??200}));
    await evaluate();
  } catch(e) {if(version===state.version) error(e.message);}
  finally {if(version===state.version || state.result) $("loading").hidden=true;}
}
function scheduleEvaluate() {
  cancelPending();if(!state.candidates.length)return;$("main").classList.add("busy");
  state.timer=setTimeout(evaluate,180);
}
async function evaluate() {
  if(!state.candidates.length) return;
  const priceInputs=[$("transit-fare"),$("rideshare")];
  if(priceInputs.some(input=>!input.value || !input.checkValidity()) ||
     state.candidates.some(c=>!Number.isFinite(c.ticket_price_usd) || c.ticket_price_usd<0)) {
    error("Enter a nonnegative price in every price field before comparing.");
    state.result=null;$("export").disabled=true;$("main").classList.remove("busy");return;
  }
  const version=++state.version;
  if(state.controller) state.controller.abort();state.controller=new AbortController();
  $("main").classList.add("busy");$("export").disabled=true;error("");
  try {
    const data=await api("/api/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload()),signal:state.controller.signal});
    if(version!==state.version) return;
    if(data.status!=="available") {
      const status=data.itinerary.status;
      empty(status==="insufficient_caltrain_source_coverage"?"Caltrain schedule coverage is missing":"No feasible train journey",
        status==="insufficient_caltrain_source_coverage"?"The supplied Caltrain source has a documented gap on this date. We cannot score this connection; a missing schedule is not a missed flight.":status==="missing_schedule_coverage"?"There is no matching transit timetable for this service night. Predictions are unavailable.":"No journey meets the routing and transfer rules for this date and station. Try another night or destination.");
      return;
    }
    state.result=data;render(data);$("export").disabled=false;
  } catch(e) {
    if(e.name!=="AbortError" && version===state.version) {error(e.message);$("results").hidden=true;state.result=null;}
  } finally {
    if(version===state.version) {$("main").classList.remove("busy");$("loading").hidden=true;}
  }
}
function signed(m) {const r=Math.round(m);return r<0?"\u2212"+Math.abs(r):"+"+r;}
function render(data) {
  $("loading").hidden=true;$("unavailable").hidden=true;$("results").hidden=false;
  const pick=data.flights.find(r=>r.flight_id===data.decision.selected_flight_id), ok=data.decision.threshold_met;
  const q=`${(data.minimum_probability*100).toFixed(1).replace(/\.0$/,"")}%`;
  $("recommendation").classList.toggle("fallback",!ok);
  const departure = data.itinerary.sfo_departure_utc;
  const nextDay = localDate(departure) !== data.service_date;
  const margin = pick.allowable_delay_minutes, short = margin < 0;
  const above = data.decision.premium_over_cheapest_usd;
  $("recommendation").innerHTML = `
    <div class="slide-tab">Verdict</div>
    <div class="v-kicker"><span class="v-pill"><span aria-hidden="true">${ok ? "✓" : "!"}</span> ${ok ? "Recommended flight" : "No qualifying option"}</span><span class="eyebrow">01 · ${esc(pick.flight_label)} · ${esc(pick.airline)}</span></div>
    <h2 class="v-title">${ok ? `<span class="accent">Yes,</span><br>you’ll make it.` : `<span class="accent">No.</span><br>Not at ${q}.`}</h2>
    <p class="v-sub">${ok ? `Take ${esc(pick.flight_label)}. <span class="dim">${above>0 ? `It is the lowest fare meeting your ${q} threshold, ${money(above).replace(/\.00$/,"")} above the cheapest ticket.` : `It is the lowest fare meeting your ${q} threshold, and the cheapest ticket you are comparing.`}</span>` : `No flight meets your ${q} threshold. <span class="dim">${esc(pick.flight_label)} has the highest estimate and still falls below it.</span>`}</p>
    <dl class="v-stats">
      <div><dt>Time margin</dt><dd class="num ${short ? "bad" : ok ? "good" : ""}">${signed(margin)}<small>min</small></dd><dd class="note">${short ? "short of the last train, on schedule" : "to spare on schedule, after airport time"}</dd></div>
      <div><dt>Catch estimate</dt><dd class="num">${pct(pick.catch_probability)}</dd><dd class="note">${q} minimum</dd></div>
      <div><dt>${ok ? "Ticket price" : "Alternative fare"}</dt><dd class="num">${money(pick.ticket_price_usd).replace(/\.00$/, "")}</dd><dd class="note">illustrative</dd></div>
      <div><dt>Last train at SFO</dt><dd class="num">${time(departure)}</dd><dd class="note">${nextDay ? "Next day · " : ""}${dateLabel(localDate(departure))}</dd></div>
    </dl>
    <div class="v-meter" role="img" aria-label="Catch estimate ${pct(pick.catch_probability)} against a ${q} minimum">
      <div class="v-meter-bar"><div class="v-meter-fill" style="width:${pick.catch_probability*100}%"></div><div class="v-meter-mark" style="left:calc(${data.minimum_probability*100}% - 1px)"></div></div>
      <div class="v-meter-legend"><span>0%</span><span>Your ${q} bar</span><span>100%</span></div>
    </div>
    <p class="v-caveat">A model estimate for completed flights and scheduled trains, with ${data.gate_to_platform_minutes} minutes assumed at the airport. It is not a guarantee.</p>`;
  $("flight-count").textContent=data.flights.length;
  $("flight-rows").innerHTML=data.flights.map(r=>`<tr class="${r.flight_id===pick.flight_id?"selected":""}" data-flight="${esc(r.flight_id)}"><td><div class="flight-main"><span class="airline-icon">${esc(r.flight_label.split(" ")[0])}</span><div><div class="flight-label">${esc(r.flight_label)}${r.flight_id===pick.flight_id?` <span class="now-label">${ok?"Best fit":"Alternative"}</span>`:""}</div><div class="flight-sub">${esc(r.airline)} · ${time(r.scheduled_gate_arrival_utc)} arrival${localDate(r.scheduled_gate_arrival_utc)!==data.service_date?" (+1 day)":""}</div>${r.unseen_carrier||r.unseen_origin?'<div class="unseen-note">Category unseen in training</div>':""}</div></div></td><td><label class="price-input"><span class="sr-only">Ticket price for ${esc(r.flight_label)}</span>$<input aria-label="Ticket price for ${esc(r.flight_label)}" data-price="${esc(r.flight_id)}" type="number" min="0" step="0.01" value="${r.ticket_price_usd}"></label></td><td><span class="probability ${r.meets_threshold?"":"low"}">${pct(r.catch_probability)}</span><div class="prob-track ${r.meets_threshold?"":"low"}"><span style="width:${r.catch_probability*100}%"></span></div></td><td><span class="status-badge ${r.meets_threshold?"":"below"}">${r.meets_threshold?"Meets target":"Below target"}</span></td></tr>`).join("");
  renderTimeline(data);
  renderItinerary(data.itinerary,data);
  renderSensitivity(data);
  $("policies").innerHTML=data.policies.map(p=>`<tr class="${p.policy==="Probability rule"?"highlight":""}"><td>${esc(p.policy)}${p.policy==="Probability rule"&&!p.threshold_met?' <span class="small">(fallback)</span>':""}</td><td>${esc(p.flight_label)}</td><td class="${p.threshold_met?"policy-catch":"below"}">${pct(p.catch_probability)}</td><td>${money(p.expected_total_cost_usd)}</td></tr>`).join("");
}
function renderTimeline(data) {
  const MIN=60000, train=new Date(data.itinerary.sfo_departure_utc).getTime(), air=data.gate_to_platform_minutes*MIN;
  const rows=data.flights.map(r=>({r,a:new Date(r.scheduled_gate_arrival_utc).getTime()}));
  const lo0=Math.min(...rows.map(x=>x.a),train)-10*MIN, hi0=Math.max(train,...rows.map(x=>x.a+air))+10*MIN;
  const span=hi0-lo0, steps=[15,30,60,120,180,240], step=steps.find(s=>span/(s*MIN)<=6)||240, sm=step*MIN;
  const lo=Math.floor(lo0/sm)*sm, hi=Math.ceil(hi0/sm)*sm, total=hi-lo, x=t=>((t-lo)/total*100);
  const ticks=[];for(let t=lo;t<=hi;t+=sm)ticks.push(t);
  const axis=`<div class="chart-axis"><span></span><div class="ticks">${ticks.map(t=>`<span class="tick" style="left:${x(t)}%">${time(new Date(t).toISOString())}</span>`).join("")}<span class="train-flag" style="left:${x(train)}%">Last train ${time(data.itinerary.sfo_departure_utc)}</span></div></div>`;
  const body=rows.map(({r,a})=>{
    const pickRow=r.flight_id===data.decision.selected_flight_id, end=a+air, m=r.allowable_delay_minutes;
    let segs=`<span class="seg allow" style="left:${x(a)}%;width:${Math.max(x(end)-x(a),.6)}%"></span>`;
    if(end<=train) segs+=`<span class="seg slack" style="left:${x(end)}%;width:${Math.max(x(train)-x(end),.6)}%"></span>`;
    else segs+=`<span class="seg over" style="left:${x(train)}%;width:${Math.max(x(end)-x(train),.6)}%"></span>`;
    return `<div class="chart-row ${pickRow?"pick":""}"><div class="chart-label"><strong>${esc(r.flight_label)}</strong><span>Lands ${time(r.scheduled_gate_arrival_utc)} · <b class="chart-margin" style="color:${m<0?"var(--no-dark)":"var(--yes-dark)"}">${signed(m)} min</b></span></div><div class="chart-track" role="img" aria-label="${esc(r.flight_label)} lands ${time(r.scheduled_gate_arrival_utc)}, time margin ${signed(m)} minutes"><span class="train-line" style="left:calc(${x(train)}% - 1px)"></span>${segs}<span class="arr-dot" style="left:${x(a)}%"></span></div></div>`;
  }).join("");
  $("timeline-chart").innerHTML=axis+body+`<div class="chart-legend"><span><i style="background:#2a2823;border-radius:50%"></i>Scheduled arrival</span><span><i style="background:repeating-linear-gradient(135deg,#8e8880 0 3px,#b9b3aa 3px 6px)"></i>${data.gate_to_platform_minutes} min airport allowance</span><span><i style="background:var(--yes-mid)"></i>Time to spare</span><span><i style="background:#e5603a"></i>Past the last train</span></div>`;
}
function renderItinerary(route,data) {
  const afterMidnight=localDate(route.sfo_departure_utc)!==data.service_date;
  function lineTag(routeId) {
    const name=String(routeId||"");
    return `<span class="line-tag ${name.toLowerCase().includes("orange")?"orange":name.startsWith("CT")?"caltrain":""}">${esc(name)}</span>`;
  }
  const steps=[`<div class="timeline-step"><strong>SFO Airport</strong><p>Depart ${time(route.sfo_departure_utc)} · ${dateLabel(localDate(route.sfo_departure_utc))}</p>${lineTag(route.first_route)}</div>`];
  if(route.transfer_count>0) {
    steps.push(`<div class="timeline-step"><strong>${esc(route.transfer_station)}</strong><p>Arrive ${time(route.first_arrival_utc)} → depart ${time(route.second_departure_utc)}</p>${lineTag(route.second_route)}<div class="transfer-box">${route.transfer_wait_minutes} min transfer wait<br>${route.minimum_transfer_minutes} min required · ${route.transfer_slack_minutes} min spare</div></div>`);
  }
  steps.push(`<div class="timeline-step"><strong>${esc(route.destination_station)}</strong><p>Arrive ${time(route.destination_arrival_utc)} · ${dateLabel(localDate(route.destination_arrival_utc))}</p></div>`);
  $("itinerary-heading").textContent=route.destination_station;
  $("itinerary").innerHTML=`<div class="departure-card"><div class="small">Last feasible departure from SFO</div><div class="departure-time">${time(route.sfo_departure_utc)} <span class="small">${afterMidnight?"next day":"local"}</span></div><p>${dateLabel(localDate(route.sfo_departure_utc))} · Bay Area local time</p></div><div class="timeline">${steps.join("")}</div><div class="itinerary-foot">${route.transfer_count===0?"Direct journey":"One transfer"} · ${data.gate_to_platform_minutes} min gate-to-train allowance<br>Endpoint is this station; onward travel is excluded.</div>`;
}
function renderSensitivity(data) {
  // Show all candidates by horizontal scrolling instead of hiding their columns.
  const count=data.flights.length;
  const tableWidth=Math.max(0,125+count*72);
  $("sensitivity").style.overflowX="auto";
  let html=`<div style="min-width:${tableWidth}px;--flight-count:${count}"><div class="sensitivity-head"><span>Airport / transfer</span>${data.flights.map(r=>`<span>${esc(r.flight_label)}</span>`).join("")}</div>`;
  for(const s of data.sensitivity) {
    const current=s.gate_to_platform_minutes===data.gate_to_platform_minutes && s.minimum_transfer_minutes===data.minimum_transfer_minutes;
    html+=`<div class="sensitivity-row ${current?"scenario-current":""}"><div class="scenario-label"><strong>${s.gate_to_platform_minutes} min / ${s.minimum_transfer_minutes} min${current?' <span class="now-label">●</span>':""}</strong><span>SFO ${time(s.sfo_departure_local)}</span></div>`;
    for(const row of data.flights) {
      const item=s.flights?.find(f=>f.flight_id===row.flight_id);
      html+=item?`<div class="sens-value"><strong class="${item.catch_probability>=data.minimum_probability?"pass":""}">${pct(item.catch_probability)}</strong><div class="sens-mini"><span class="${item.catch_probability>=data.minimum_probability?"pass":""}" style="width:${item.catch_probability*100}%"></span></div></div>`:'<span class="small muted">Unavailable</span>';
    }
    html+="</div>";
  }
  $("sensitivity").innerHTML=html+"</div>";
}
function openPicker() {
  $("picker-error").textContent="";
  $("flight-picker").innerHTML=state.available.map(r=>`<label class="picker-row"><input type="checkbox" value="${esc(r.flight_id)}" ${state.candidates.some(c=>c.flight_id===r.flight_id)?"checked":""}><span class="picker-info"><strong>${esc(r.flight_label)}</strong> · ${esc(r.airline)}</span><span class="picker-time">${time(r.scheduled_gate_arrival_utc)}${localDate(r.scheduled_gate_arrival_utc)!==$("service-date").value?" (+1 day)":""} arrival</span></label>`).join("");
  $("flights-dialog").showModal();
}
function download(name, content, type="text/csv;charset=utf-8") {
  const a=document.createElement("a"),url=URL.createObjectURL(new Blob([content],{type}));
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function csvLine(values) {return values.map(v=>`"${String(v??"").replaceAll('"','""')}"`).join(",");}
function exportComparison() {
  const d=state.result;if(!d)return;
  const fields=["flight_id","flight_label","ticket_price_usd","catch_probability","miss_probability","allowable_delay_minutes","meets_threshold","expected_total_cost_usd","transit_fare_usd","rideshare_cost_usd","scheduled_gate_arrival_utc","scheduled_gate_arrival_local","unseen_carrier","unseen_origin"];
  const extra=["service_date","destination_id","gate_to_platform_minutes","minimum_transfer_minutes","minimum_probability","sfo_departure_utc","selected_by_probability_rule","qualifying_recommendation","price_scope","probability_scope","model_sha256"];
  const rows=d.flights.map(r=>[...fields.map(k=>r[k]),d.service_date,d.destination_id,d.gate_to_platform_minutes,d.minimum_transfer_minutes,d.minimum_probability,d.itinerary.sfo_departure_utc,r.flight_id===d.decision.selected_flight_id,d.decision.threshold_met,"Editable scenario prices; not live quotes",d.scope,d.model_sha256]);
  download(`sfo-comparison-${d.service_date}.csv`,[csvLine([...fields,...extra]),...rows.map(csvLine)].join("\r\n"));
}
function parseCSV(text) {
  const rows=[];let row=[],cell="",quoted=false;
  text=text.replace(/^\uFEFF/,"");
  for(let i=0;i<text.length;i++) {
    const c=text[i];
    if(c==='"') {if(quoted&&text[i+1]==='"'){cell+='"';i++;}else quoted=!quoted;}
    else if(!quoted&&(c===","||c==="\n"||c==="\r")) {
      row.push(cell.trim());cell="";
      if(c!==","){if(row.some(Boolean))rows.push(row);row=[];if(c==="\r"&&text[i+1]==="\n")i++;}
    } else cell+=c;
  }
  if(quoted)throw new Error("Unclosed CSV quote.");
  row.push(cell.trim());if(row.some(Boolean))rows.push(row);
  return rows;
}
async function importCSV(event) {
  const file=event.target.files[0];if(!file)return;
  try {
    if(file.size>65536)throw new Error("Use a price CSV smaller than 64 KiB.");
    const rows=parseCSV(await file.text()),headers=rows.shift()||[];
    const id=headers.indexOf("flight_id"),price=headers.indexOf("ticket_price_usd");
    if(id<0||price<0)throw new Error("CSV needs flight_id and ticket_price_usd columns.");
    if(!rows.length||rows.length>40)throw new Error("Include between 1 and 40 candidate flights.");
    const seen=new Set();const candidates=rows.map(r=>{
      if(!state.available.some(f=>f.flight_id===r[id]))throw new Error(`Flight ${r[id]} is not in this origin / service night.`);
      if(seen.has(r[id]))throw new Error("Duplicate flight ID in CSV.");seen.add(r[id]);
      const p=Number(r[price]);if(!r[price]||!Number.isFinite(p)||p<0)throw new Error("Ticket prices must be finite and nonnegative.");
      return {flight_id:r[id],ticket_price_usd:p};
    });
    state.candidates=candidates;$("flights-dialog").close();scheduleEvaluate();
  }catch(e){$("picker-error").textContent=e.message;}
  finally{event.target.value="";}
}
async function resetDemo() {
  $("service-date").value=state.meta.default_date;$("origin").value=state.meta.default_origin;
  $("destination").value="BA:downtownberkeley";$("airport").value="30";scenarios();$("transfer").value="3";
  $("threshold").value="90";$("threshold-value").textContent="90%";
  $("transit-fare").value="12.50";$("rideshare").value="95";await loadFlights(true);
}
async function init() {
  try {
    state.meta=await api("/api/meta");
    $("service-date").min=state.meta.date_min;$("service-date").max=state.meta.date_max;
    $("origin").innerHTML=state.meta.origins.map(o=>`<option>${esc(o)}</option>`).join("");
    $("destination").innerHTML=state.meta.destinations.map(d=>`<option value="${esc(d.destination_id)}">${esc(d.city)}</option>`).join("");
    $("model-fingerprint").textContent=`Frozen model SHA-256: ${state.meta.model_sha256}`;
    await resetDemo();
  }catch(e){error(e.message);$("loading").hidden=true;}
}
$("trip-form").addEventListener("submit",e=>e.preventDefault());
$("service-date").addEventListener("change",()=>{if($("service-date").value)loadFlights();});
$("origin").addEventListener("change",()=>loadFlights());
$("destination").addEventListener("change",()=>{scenarios();scheduleEvaluate();});
$("airport").addEventListener("change",()=>{scenarios();scheduleEvaluate();});
$("transfer").addEventListener("change",scheduleEvaluate);
$("threshold").addEventListener("input",()=>{ $("threshold-value").textContent=`${Number($("threshold").value)}%`;scheduleEvaluate();});
$("flight-rows").addEventListener("change",e=>{
  const id=e.target.dataset.price;if(!id)return;
  if(!e.target.value || !e.target.checkValidity()){state.candidates.find(r=>r.flight_id===id).ticket_price_usd=NaN;error("Enter a nonnegative ticket price for every flight.");cancelPending();return;}
  state.candidates.find(r=>r.flight_id===id).ticket_price_usd=Number(e.target.value);scheduleEvaluate();
});
for(const id of ["transit-fare","rideshare"])$(id).addEventListener("change",()=>{
  if(!$(id).value||!$(id).checkValidity()){error("Transport prices must be nonnegative numbers.");cancelPending();return;}
  scheduleEvaluate();
});
$("reset-demo").addEventListener("click",resetDemo);$("edit-flights").addEventListener("click",openPicker);
$("export").addEventListener("click",exportComparison);
$("apply-flights").addEventListener("click",()=>{
  const ids=[...$("flight-picker").querySelectorAll("input:checked")].map(n=>n.value);
  if(!ids.length||ids.length>40){$("picker-error").textContent="Choose between 1 and 40 flights.";return;}
  state.candidates=ids.map((id,i)=>state.candidates.find(r=>r.flight_id===id)||{flight_id:id,ticket_price_usd:Math.max(100,260-i*20)});
  $("flights-dialog").close();scheduleEvaluate();
});
$("late-flights").addEventListener("click",()=>{
  for(const input of $("flight-picker").querySelectorAll("input")){
    const f=state.available.find(f=>f.flight_id===input.value);
    input.checked=Number(time(f.scheduled_gate_arrival_utc).slice(0,2))>=20 || localDate(f.scheduled_gate_arrival_utc)!==$("service-date").value;
  }
});
$("template").addEventListener("click",()=>download("candidate-prices.csv",["flight_id,ticket_price_usd",...state.candidates.map(r=>`${r.flight_id},${r.ticket_price_usd}`)].join("\r\n")));
$("import-csv").addEventListener("change",importCSV);
for(const id of ["about","reliability"])$(id).addEventListener("click",()=>$("about-dialog").showModal());
document.querySelectorAll(".open-about").forEach(b=>b.addEventListener("click",()=>$("about-dialog").showModal()));
document.querySelectorAll(".close-dialog").forEach(button=>button.addEventListener("click",()=>button.closest("dialog").close()));
const settings = $("trip-settings");
const compactLayout = window.matchMedia("(max-width: 760px)");
function fitSettings() { settings.open = !compactLayout.matches; }
function markSection() {
  const section = location.hash || "#overview";
  for (const link of document.querySelectorAll(".topbar nav a")) {
    if (link.hash === section) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
window.addEventListener("hashchange", markSection);
markSection();
fitSettings();
compactLayout.addEventListener("change", fitSettings);
init();
