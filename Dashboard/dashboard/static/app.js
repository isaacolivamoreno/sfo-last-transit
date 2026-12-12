"use strict";
const $ = id => document.getElementById(id);
const state = {meta:null, available:[], candidates:[], result:null, focus:null, version:0, timer:null, controller:null};
const esc = s => String(s ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct = p => `${(p*100).toFixed(1)}%`;
const money = v => new Intl.NumberFormat("en-US",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(v);
const time = s => s ? new Intl.DateTimeFormat("en-US",{timeZone:"America/Los_Angeles",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date(s)).replace(/^24:/,"00:") : "n/a";
const localDate = s => s ? new Intl.DateTimeFormat("en-CA",{timeZone:"America/Los_Angeles",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(s)) : "";
const dateLabel = s => new Intl.DateTimeFormat("en-US",{timeZone:"UTC",month:"short",day:"numeric",year:"numeric"}).format(new Date(`${s}T12:00:00Z`));
const threshold = () => Number($("threshold").value)/100;
const setBusy = on => {$("main").classList.toggle("busy",on);document.body.classList.toggle("busy",on);};
const hm = mins => {const m=Math.round(Math.abs(mins)),h=Math.floor(m/60),r=m%60;return h?`${h}h${r?` ${r}m`:""}`:`${r}m`;};
const addMin = (s,m) => new Date(new Date(s).getTime()+m*60000).toISOString();

async function api(url, options={}) {
  const response=await fetch(url, options);
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || "Unable to load this comparison.");
  return data;
}
function error(message) {$("error-text").textContent=message;$("error").hidden=!message;}
function empty(title, text) {
  state.result=null;$("export").disabled=true;$("results").hidden=true;
  $("unavailable-title").textContent=title;$("unavailable-text").textContent=text;$("unavailable").hidden=false;
}
function destination() {return state.meta.destinations.find(x=>x.destination_id===$("destination").value);}
function updateSummary() {
  $("trip-summary").textContent=Number($("threshold").value)+"% target · "+$("airport").value+" min allowance";
}
function tripHeading() {
  const d=destination();
  $("trip-origin").textContent=$("origin").value;$("trip-city").textContent=d.city;
  $("trip-date").textContent=`${dateLabel($("service-date").value)} · service night`;
  updateSummary();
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
  setBusy(false);tripHeading();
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
  cancelPending();if(!state.candidates.length)return;setBusy(true);
  state.timer=setTimeout(evaluate,180);
}
async function evaluate() {
  if(!state.candidates.length) return;
  const priceInputs=[$("transit-fare"),$("rideshare")];
  if(priceInputs.some(input=>!input.value || !input.checkValidity()) ||
     state.candidates.some(c=>!Number.isFinite(c.ticket_price_usd) || c.ticket_price_usd<0)) {
    error("Enter a nonnegative price in every price field before comparing.");
    state.result=null;$("export").disabled=true;setBusy(false);return;
  }
  const version=++state.version;
  if(state.controller) state.controller.abort();state.controller=new AbortController();
  setBusy(true);$("export").disabled=true;error("");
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
    if(version===state.version) {setBusy(false);$("loading").hidden=true;}
  }
}
const AIRLINE_CODE = label => String(label||"").split(" ")[0];
function ring(p, thr, ok) {
  const r=44, c=2*Math.PI*r, a=Math.max(0,Math.min(1,p)), t=Math.max(0,Math.min(1,thr));
  const ang=t*2*Math.PI-Math.PI/2, x1=60+(r-8)*Math.cos(ang), y1=60+(r-8)*Math.sin(ang), x2=60+(r+8)*Math.cos(ang), y2=60+(r+8)*Math.sin(ang);
  return `<svg class="ring ${ok?"ok":"low"}" viewBox="0 0 120 120" role="img" aria-label="Catch estimate ${pct(p)}, minimum ${pct(thr)}"><circle class="ring-bg" cx="60" cy="60" r="${r}"/><circle class="ring-fg" cx="60" cy="60" r="${r}" stroke-dasharray="${(c*a).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)"/><line class="ring-tick" x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/><text class="ring-num" x="60" y="62" text-anchor="middle">${(a*100).toFixed(1)}<tspan class="ring-unit" dy="-8" dx="1">%</tspan></text><text class="ring-cap" x="60" y="80" text-anchor="middle">catch estimate</text></svg>`;
}
function render(data) {
  $("loading").hidden=true;$("unavailable").hidden=true;$("results").hidden=false;
  const pick=data.flights.find(r=>r.flight_id===data.decision.selected_flight_id), ok=data.decision.threshold_met;
  if(!data.flights.some(r=>r.flight_id===state.focus)) state.focus=pick.flight_id;
  const q=`${(data.minimum_probability*100).toFixed(1).replace(/\.0$/,"")}%`;
  $("recommendation").classList.toggle("fallback",!ok);
  const departure = data.itinerary.sfo_departure_utc;
  const nextDay = localDate(departure) !== data.service_date;
  const spare = pick.allowable_delay_minutes;
  $("recommendation").innerHTML = `
    <div class="hero-main">
      <div class="ticket-kicker"><span class="kicker-dot" aria-hidden="true"></span> ${ok ? "Recommended flight" : "No qualifying option"}</div>
      <h2 class="ticket-flight">${ok ? `Take ${esc(pick.flight_label)}` : `No flight meets your ${q} threshold`}</h2>
      <p class="ticket-detail">${ok
        ? `Lowest fare meeting your ${q} threshold · ${money(data.decision.premium_over_cheapest_usd)} above the cheapest ticket`
        : `${esc(pick.flight_label)} has the highest estimate and still falls below your threshold.`}</p>
      <div class="hero-chips"><span class="chip ${ok?"chip-ok":"chip-warn"}">${ok?"Meets target":"Below target"}</span><span class="chip chip-ghost">${esc(pick.airline)}</span><span class="chip chip-ghost">Lands ${time(pick.scheduled_gate_arrival_utc)}</span></div>
    </div>
    <div class="hero-gauge">${ring(pick.catch_probability,data.minimum_probability,ok)}<div class="gauge-legend"><span>${q} minimum</span></div></div>
    <dl class="metrics">
      <div><dt>${ok ? "Ticket price" : "Alternative fare"}</dt><dd>${money(pick.ticket_price_usd).replace(/\.00$/, "")}</dd><dd class="metric-note">${esc(pick.flight_label)} · illustrative</dd></div>
      <div><dt>Spare time</dt><dd>${spare>=0?hm(spare):"None"}</dd><dd class="metric-note">${spare>=0?"before the last train":`Short by ${hm(spare)}`}</dd></div>
      <div><dt>Last train at SFO</dt><dd>${time(departure)}</dd><dd class="metric-note">${nextDay ? "Next day · " : ""}${dateLabel(localDate(departure))}</dd></div>
    </dl>`;
  $("flight-count").textContent=data.flights.length;
  $("flight-rows").innerHTML=data.flights.map(r=>{
    const isPick=r.flight_id===pick.flight_id, isFocus=r.flight_id===state.focus, lowc=r.meets_threshold?"":"low";
    const tick=Math.max(0,Math.min(100,data.minimum_probability*100));
    return `<article class="flight-card ${isPick?"selected":""} ${isFocus?"focused":""}" data-flight="${esc(r.flight_id)}">
      <div class="fc-id"><span class="airline-icon">${esc(AIRLINE_CODE(r.flight_label))}</span><div><div class="flight-label">${esc(r.flight_label)}${isPick?` <span class="now-label">${ok?"Best fit":"Alternative"}</span>`:""}</div><div class="flight-sub">${esc(r.airline)} · ${time(r.scheduled_gate_arrival_utc)} arrival${localDate(r.scheduled_gate_arrival_utc)!==data.service_date?" (+1 day)":""}</div>${r.unseen_carrier||r.unseen_origin?'<div class="unseen-note">Category unseen in training</div>':""}</div></div>
      <label class="price-input"><span class="price-cap">Ticket price</span><span class="price-field"><span class="sr-only">Ticket price for ${esc(r.flight_label)}</span>$<input aria-label="Ticket price for ${esc(r.flight_label)}" data-price="${esc(r.flight_id)}" type="number" inputmode="decimal" min="0" step="0.01" value="${r.ticket_price_usd}"></span></label>
      <div class="fc-prob"><div class="fc-prob-top"><span class="probability ${lowc}">${pct(r.catch_probability)}</span><span class="status-badge ${r.meets_threshold?"":"below"}">${r.meets_threshold?"Meets target":"Below target"}</span></div><div class="prob-track ${lowc}"><span style="width:${r.catch_probability*100}%"></span><i class="thr" style="left:${tick}%"></i></div><div class="fc-spare">${r.allowable_delay_minutes>=0?`${hm(r.allowable_delay_minutes)} spare`:`Short by ${hm(r.allowable_delay_minutes)}`}</div></div>
      <button type="button" class="view-btn" data-focus="${esc(r.flight_id)}" aria-pressed="${isFocus}">${isFocus?"Showing":"Journey"}</button>
    </article>`;}).join("");
  renderItinerary(data.itinerary,data);
  renderSensitivity(data);
  $("policies").innerHTML=data.policies.map(p=>`<div class="policy-row ${p.policy==="Probability rule"?"highlight":""}"><div class="pr-main"><strong>${esc(p.policy)}${p.policy==="Probability rule"&&!p.threshold_met?' <span class="small">(fallback)</span>':""}</strong><span>${esc(p.flight_label)}</span></div><div class="pr-num"><span class="${p.threshold_met?"policy-catch":"below"}">${pct(p.catch_probability)}</span><small>catch</small></div><div class="pr-num total"><strong>${money(p.expected_total_cost_usd)}</strong><small>expected total</small></div></div>`).join("");
}
function lineChip(routeId, agency) {
  const name=String(routeId||"");
  if(agency==="CT") return `<span class="line-chip caltrain"><i></i>Caltrain<b>${esc(name)}</b></span>`;
  const color=(name.split("-")[0]||"").toLowerCase();
  return `<span class="line-chip bart ${esc(color)}"><i></i>BART<b>${esc(name)}</b></span>`;
}
const ICONS={
  plane:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 13l18-8-6 15-3-6z"/></svg>',
  walk:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="13" cy="4.5" r="1.8"/><path d="M12 8l-2.5 4.5L12 15l1 5M12 8l3 3h2.5M10 12.5l-2 1.5"/></svg>',
  timer:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="13" r="7"/><path d="M12 9v4l2.5 1.5M9.5 3h5"/></svg>',
  train:'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="3.5" width="12" height="13" rx="3"/><path d="M6 11h12M9 20l1.5-3.5M15 20l-1.5-3.5"/><circle cx="9.5" cy="14" r=".6"/><circle cx="14.5" cy="14" r=".6"/></svg>',
  swap:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4L3.5 7.5 7 11M3.5 7.5H16M17 13l3.5 3.5L17 20M20.5 16.5H8"/></svg>',
  pin:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s6-5.5 6-11a6 6 0 0 0-12 0c0 5.5 6 11 6 11z"/><circle cx="12" cy="10" r="2.2"/></svg>'
};
function renderItinerary(route,data) {
  const fl=data.flights.find(r=>r.flight_id===state.focus)||data.flights[0];
  const pickFlight=data.flights.find(r=>r.flight_id===data.decision.selected_flight_id);
  const isPick=fl.flight_id===pickFlight.flight_id;
  const ok=fl.meets_threshold, agency2=route.destination_agency;
  const afterMidnight=localDate(route.sfo_departure_utc)!==data.service_date;
  const allow=Number(data.gate_to_platform_minutes);
  const landUtc=fl.scheduled_gate_arrival_utc, readyUtc=addMin(landUtc,allow);
  const spare=fl.allowable_delay_minutes, spareShown=Math.max(0,spare);
  const total=(new Date(route.sfo_departure_utc)-new Date(landUtc))/60000;
  const totalBar=Math.max(1,allow+spareShown);
  const allowPct=(allow/totalBar*100).toFixed(1), sparePct=(spareShown/totalBar*100).toFixed(1);
  const landNext=localDate(landUtc)!==data.service_date;
  const node=(kind,icon)=>`<span class="tl-node ${kind}">${ICONS[icon]}</span>`;
  const steps=[];
  steps.push(`<li class="tl-step"><span class="tl-time">${time(landUtc)}</span>${node("plane","plane")}<div class="tl-body"><strong>Land at SFO</strong><p>${esc(fl.flight_label)} · ${esc(fl.airline)} · scheduled gate arrival${landNext?" (+1 day)":""}</p><div class="tl-chips"><span class="chip chip-neutral">Scheduled</span>${isPick?`<span class="chip ${ok?"chip-ok":"chip-warn"}">${ok?"Recommended":"Best available"}</span>`:""}</div></div></li>`);
  steps.push(`<li class="tl-step"><span class="tl-time">${time(readyUtc)}</span>${node("soft","walk")}<div class="tl-body"><strong>Gate to train platform</strong><p>${allow} min allowance for walking and baggage</p><div class="tl-chips"><span class="chip chip-neutral">Assumed, not measured</span></div></div></li>`);
  steps.push(`<li class="tl-step tl-gauge"><span class="tl-time">${spare>=0?"+"+Math.round(spare)+"m":"0m"}</span>${node(spare>=0&&ok?"ok":"warn","timer")}<div class="tl-body"><strong>${spare>=0?"Time to spare":"Not enough time"}</strong><p>${spare>=0?"Delay this flight can absorb and still make the train":`The train leaves ${hm(spare)} before you could reach the platform`}</p>
    <div class="budget" role="img" aria-label="${allow} minutes airport allowance, ${spareShown} minutes spare"><span class="b-allow" style="width:${allowPct}%"></span><span class="b-spare ${ok?"":"low"}" style="width:${sparePct}%"></span></div>
    <div class="budget-key"><span><i class="k-allow"></i>${allow} min allowance</span><span><i class="k-spare ${ok?"":"low"}"></i>${spareShown} min spare</span></div>
    <div class="tl-chips"><span class="chip ${ok?"chip-ok":"chip-warn"}">${ok?"Meets target":"Below target"} · ${pct(fl.catch_probability)}</span></div></div></li>`);
  steps.push(`<li class="tl-step"><span class="tl-time">${time(route.sfo_departure_utc)}</span>${node("train","train")}<div class="tl-body"><strong>Last train leaves SFO</strong><p>Depart ${time(route.sfo_departure_utc)} · ${dateLabel(localDate(route.sfo_departure_utc))}</p><div class="tl-chips">${lineChip(route.first_route,"BA")}${afterMidnight?'<span class="chip chip-neutral">Next day</span>':""}<span class="chip chip-neutral">${route.transfer_count>0?"One transfer":"Direct"}</span></div></div></li>`);
  if(route.transfer_count>0) {
    steps.push(`<li class="tl-step"><span class="tl-time">${time(route.first_arrival_utc)}</span>${node("soft","swap")}<div class="tl-body"><strong>${esc(route.transfer_station)}</strong><p>Arrive ${time(route.first_arrival_utc)} → depart ${time(route.second_departure_utc)}</p><div class="tl-chips">${lineChip(route.second_route,agency2)}</div><div class="transfer-box"><b>${route.transfer_wait_minutes} min</b> transfer wait<span>${route.minimum_transfer_minutes} min required · ${route.transfer_slack_minutes} min spare</span></div></div></li>`);
  }
  steps.push(`<li class="tl-step tl-last"><span class="tl-time">${time(route.destination_arrival_utc)}</span>${node("dest","pin")}<div class="tl-body"><strong>${esc(route.destination_station)}</strong><p>Arrive ${time(route.destination_arrival_utc)} · ${dateLabel(localDate(route.destination_arrival_utc))}</p></div></li>`);
  $("itinerary-heading").textContent=route.destination_station;
  $("itinerary").innerHTML=`<div class="departure-card"><div class="small">Last feasible departure from SFO</div><div class="dep-row"><div class="departure-time">${time(route.sfo_departure_utc)}</div><div class="countdown"><b>${hm(total)}</b><span>from landing to last train</span></div></div><p>${afterMidnight?"Next day · ":""}${dateLabel(localDate(route.sfo_departure_utc))} · Bay Area local time</p></div>${isPick?"":`<div class="focus-note">Showing ${esc(fl.flight_label)}. The recommendation is ${esc(pickFlight.flight_label)}.</div>`}<ol class="timeline">${steps.join("")}</ol><div class="itinerary-foot">${route.transfer_count===0?"Direct journey":"One transfer"} · ${data.gate_to_platform_minutes} min gate-to-train allowance<br>Endpoint is this station; onward travel is excluded.</div>`;
}
function renderSensitivity(data) {
  const count=data.flights.length;
  const tableWidth=Math.max(0,150+count*84);
  let html=`<div class="sens-table" style="min-width:${tableWidth}px;--flight-count:${count}"><div class="sensitivity-head"><span>Airport / transfer</span>${data.flights.map(r=>`<span>${esc(r.flight_label)}</span>`).join("")}</div>`;
  for(const s of data.sensitivity) {
    const current=s.gate_to_platform_minutes===data.gate_to_platform_minutes && s.minimum_transfer_minutes===data.minimum_transfer_minutes;
    html+=`<div class="sensitivity-row ${current?"scenario-current":""}"><div class="scenario-label"><strong>${s.gate_to_platform_minutes} min / ${s.minimum_transfer_minutes} min${current?' <span class="now-label">Current</span>':""}</strong><span>SFO ${time(s.sfo_departure_local)}</span></div>`;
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
  $("threshold").value="90";$("threshold-value").textContent="90%";paintRange();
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
function paintRange(){updateSummary();const el=$("threshold");el.style.setProperty("--fill",((el.value-el.min)/(el.max-el.min)*100)+"%");}
$("threshold").addEventListener("input",paintRange);paintRange();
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
$("reset-demo").addEventListener("click",resetDemo);
$("done-settings").addEventListener("click",()=>{settings.open=false;window.scrollTo({top:$("trip-panel").offsetTop-70,behavior:"smooth"});});
$("retry").addEventListener("click",()=>{error("");if(state.meta)loadFlights();else init();});
$("flight-rows").addEventListener("click",e=>{
  if(e.target.closest("input,label"))return;
  const card=e.target.closest(".flight-card");if(!card||!state.result)return;
  state.focus=card.dataset.flight;render(state.result);
});$("edit-flights").addEventListener("click",openPicker);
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
document.querySelectorAll(".close-dialog").forEach(button=>button.addEventListener("click",()=>button.closest("dialog").close()));
const settings = $("trip-settings");
const compactLayout = window.matchMedia("(max-width: 760px)");
function fitSettings() { settings.open = !compactLayout.matches; }
settings.querySelector("summary").addEventListener("click",e=>{if(!compactLayout.matches)e.preventDefault();});
function markTab(id) {
  for (const link of document.querySelectorAll("[data-tab]")) {
    if (link.dataset.tab === id) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
function watchSections() {
  const ids=["trip-panel","rail-route","flight-options","cost-comparison"];
  const onScroll=()=>{
    if($("results").hidden){markTab("trip-panel");return;}
    let current=ids[0];
    for(const id of ids){const el=$(id);if(el&&el.getBoundingClientRect().top<window.innerHeight*0.4)current=id;}
    if(window.innerHeight+window.scrollY>=document.documentElement.scrollHeight-4)current=ids[ids.length-1];
    markTab(current);
  };
  window.addEventListener("scroll",onScroll,{passive:true});window.addEventListener("resize",onScroll);onScroll();
}
watchSections();
fitSettings();
compactLayout.addEventListener("change", fitSettings);
init();
