/* Appliance Monitor card - custom:appliance-monitor-card
 * Layout: illustrazione grande a sinistra, anello percentuale separato
 * a destra, pill stato, metriche, chip, azioni, programmazione.
 * Config: entity (sensor stato), title/finish_entity/
 * cycle_energy_entity/progress_entity/image_url opzionali.
 * Comandi/programmazione/progress/image dagli attributi del sensore. */
const ICONS = { washer:"mdi:washing-machine", dryer:"mdi:tumble-dryer",
  dishwasher:"mdi:dishwasher", oven:"mdi:stove", fridge:"mdi:fridge", freezer:"mdi:freezer",
  microwave:"mdi:microwave", water_softener:"mdi:water-outline", sewage_pump:"mdi:pump", generic:"mdi:power-plug", climate:"mdi:snowflake" };
const TEXT = {
  it:{off:"In attesa",running:"In funzione",paused:"In pausa",scheduled:"Partenza ritardata",finished:"Finito, da svuotare",
    pillOff:"○ IN ATTESA",pillRun:"● IN FUNZIONE",pillPaused:"❚❚ IN PAUSA",pillScheduled:"◷ PROGRAMMATA",pillFin:"✓ TERMINATO",
    completed:"COMPLETATO",finish:"Fine stimata",energy:"Energia ciclo",
    lastEnergy:"Energia ultimo ciclo",lastDuration:"Durata ultimo ciclo",
    cycles:"Cicli totali",emptied:"Segna svuotato",start:"Avvio",
    pause:"Pausa",resume:"Riprendi",stop:"Arresto",confirmStop:"Confermi l'arresto del ciclo?",
    confirm:"Conferma arresto",cancel:"Annulla",programming:"Programmazione",
    unavailable:"non disponibile",remoteOff:"○ Controllo remoto disattivo",
    remoteOn:"● Controllo remoto attivo",ok:"OK",alarm:"da controllare",
    on:"attivo",offState:"spento"},
  en:{off:"Idle",running:"Running",paused:"Paused",scheduled:"Delayed start",finished:"Finished, to empty",
    pillOff:"○ IDLE",pillRun:"● RUNNING",pillPaused:"❚❚ PAUSED",pillScheduled:"◷ SCHEDULED",pillFin:"✓ FINISHED",
    completed:"COMPLETED",finish:"Estimated finish",energy:"Cycle energy",
    lastEnergy:"Last cycle energy",lastDuration:"Last cycle duration",
    cycles:"Total cycles",emptied:"Mark emptied",start:"Start",
    pause:"Pause",resume:"Resume",stop:"Stop",confirmStop:"Stop the cycle?",
    confirm:"Confirm stop",cancel:"Cancel",programming:"Programming",
    unavailable:"unavailable",remoteOff:"○ Remote control off",
    remoteOn:"● Remote control on",ok:"OK",alarm:"check",
    on:"on",offState:"off"},
};
const esc=(v)=>String(v??"").replace(/[&<>"']/g,
  (c)=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const capFirst=(v)=>{const s=String(v??"");
  return s?s.charAt(0).toUpperCase()+s.slice(1):s;};

/* Formattazione leggibile dei valori grezzi (Home Connect ecc.):
 * nomi programma/fase tradotti, ore -> minuti, numeri max 1 decimale.
 * Solo etichette mostrate: i valori inviati ai servizi restano originali. */
const VALUE_LABELS={
 it:{auto:"Automatico",eco50:"Eco 50°",intensive:"Intensivo",quick:"Rapido",
  glass:"Bicchieri",pre_rinse:"Prelavaggio",prerinse:"Prelavaggio",
  favorite:"Preferito",favourite:"Preferito",machine_care:"Cura macchina",
  normal:"Normale",silent:"Silenzioso",half_load:"Mezzo carico",
  mainwash:"Lavaggio principale",finalrinse:"Risciacquo finale",
  drying:"Asciugatura",finished:"Terminato",inactive:"Inattivo",
  ready:"Pronto",run:"In funzione",running:"In funzione",pause:"In pausa",
  paused:"In pausa",delayedstart:"Avvio ritardato",
  programfinished:"Programma terminato",ecoasdefault:"Eco predefinito"},
 en:{auto:"Auto",eco50:"Eco 50°",intensive:"Intensive",quick:"Quick",
  glass:"Glass",pre_rinse:"Pre-rinse",prerinse:"Pre-rinse",
  favorite:"Favourite",favourite:"Favourite",machine_care:"Machine care",
  normal:"Normal",silent:"Silent",half_load:"Half load",
  mainwash:"Main wash",finalrinse:"Final rinse",drying:"Drying",
  finished:"Finished",inactive:"Inactive",ready:"Ready",run:"Running",
  running:"Running",pause:"Paused",paused:"Paused",
  delayedstart:"Delayed start",programfinished:"Program finished",
  ecoasdefault:"Eco default"},
};
function prettyValue(v,lang){
  if(typeof v!=="string") return v;
  if(!v||/\s/.test(v)||/^\d{4}-\d{2}-\d{2}/.test(v)) return v;
  let key=v.toLowerCase();
  const idx=key.lastIndexOf("_program_");
  if(idx>=0) key=key.slice(idx+"_program_".length);
  key=key.replace(/^(dishcare|laundrycare|oven)_(dishwasher|washer|dryer|oven)_/,"");
  const labels=VALUE_LABELS[lang]||VALUE_LABELS.en;
  if(labels[key]) return labels[key];
  if(/^auto\d+$/.test(key)) return labels.auto;
  const eco=key.match(/^eco(\d+)$/);
  if(eco) return `Eco ${eco[1]}°`;
  const clean=key.replace(/_/g," ");
  return clean.charAt(0).toUpperCase()+clean.slice(1);
}
function formatNumber(v,lang){
  const n=Math.round(Number(v)*10)/10;
  const s=Number.isInteger(n)?String(n):n.toFixed(1);
  return lang==="it"?s.replace(".",","):s;
}
function formatStateValue(state,unit,lang){
  const num=Number(state);
  if(state!==""&&state!=null&&!isNaN(num)&&/^-?\d+(\.\d+)?$/.test(String(state).trim())){
    const u=(unit||"").toLowerCase();
    if(["h","hr","hrs","hour","hours","ora","ore"].includes(u))
      return `${Math.round(num*60)} min`;
    if(["min","mins","minute","minutes","minuti"].includes(u))
      return `${Math.round(num)} min`;
    return unit?`${formatNumber(num,lang)} ${unit}`:formatNumber(num,lang);
  }
  const pretty=prettyValue(String(state),lang);
  return unit?`${pretty} ${unit}`:pretty;
}

/* Previsioni Home Connect: percentuale rispetto a una base (100%),
 * convertita in consumo stimato. Basi configurabili in card:
 * forecast_energy_base_kwh (default 2.1), forecast_water_base_l (21). */
function forecastConversion(id,friendly,state,unit,lang,config){
  if(unit!=="%") return null;
  const hay=`${id} ${friendly||""}`.toLowerCase();
  if(!hay.includes("previsione")&&!hay.includes("forecast")) return null;
  const pct=Number(state);
  if(isNaN(pct)) return null;
  const fmt=(v,dec)=>{
    const r=Math.round(v*10**dec)/10**dec;
    const str=r.toFixed(dec);
    return lang==="it"?str.replace(".",","):str;
  };
  if(hay.includes("energia")||hay.includes("energy")){
    const base=Number(config?.forecast_energy_base_kwh)||2.1;
    return {label:lang==="it"?"Energia stimata":"Estimated energy",
      value:`≈${fmt(pct/100*base,2)} kWh`};
  }
  if(hay.includes("acqua")||hay.includes("water")){
    const base=Number(config?.forecast_water_base_l)||21;
    return {label:lang==="it"?"Acqua stimata":"Estimated water",
      value:`≈${fmt(pct/100*base,1)} l`};
  }
  return null;
}
const langOf=(hass)=>(hass?.language||"en").startsWith("it")?"it":"en";

/* Firma di render: ricostruisci il DOM solo se cambia cio' che la card
 * mostra. Senza, ogni aggiornamento hass (anche di entita' estranee)
 * sostituisce la card e il browser perde l'ancora di scroll. */
const amSig=(v)=>{try{return JSON.stringify(v);}catch(e){return String(v);}};
function amEntitySig(hass,id){
  const s=id?hass?.states[id]:undefined;
  return s?[s.state,s.attributes,s.last_changed]:null;
}
function amEntitiesSig(hass,ids){
  return [...new Set((ids||[]).filter(Boolean))]
    .map(id=>[id,amEntitySig(hass,id)]);
}
/* Id entita' citati in config/attributi (info, comandi, controlli...). */
function amReferencedIds(value,out=new Set()){
  if(typeof value==="string"){
    if(/^[a-z_]+\.[a-z0-9_]+$/.test(value)) out.add(value);
  }else if(Array.isArray(value)){
    value.forEach(v=>amReferencedIds(v,out));
  }else if(value&&typeof value==="object"){
    Object.values(value).forEach(v=>amReferencedIds(v,out));
  }
  return out;
}

/* Illustrazioni dettagliate integrate, stesso stile per tutti i tipi:
 * gradiente corpo, vetro scuro, dettagli interni, animazioni in running. */
function illustration(type, running, uid){
  const cab=`<defs><linearGradient id="cab${uid}" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#fbfdff"/><stop offset="1" stop-color="#cbd5e1"/></linearGradient>
    <radialGradient id="glass${uid}"><stop offset="0" stop-color="#253b52"/>
    <stop offset=".72" stop-color="#142536"/><stop offset="1" stop-color="#8295a8"/></radialGradient></defs>`;
  if(type==="washer"||type==="dryer"){
    const washer=type==="washer";
    const fill=washer?"#4b7895":"#b87943", light=washer?"#a9d4e8":"#f5c58a";
    return `<svg viewBox="0 0 200 220" role="img" aria-label="${washer?"Lavatrice":"Asciugatrice"}">${cab}
      <rect x="35" y="8" width="130" height="202" rx="15" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <rect x="46" y="20" width="108" height="34" rx="7" fill="#e2e8f0" stroke="#a8b4c2"/>
      <rect x="53" y="27" width="42" height="19" rx="4" fill="#34495e"/>
      <text x="74" y="40" text-anchor="middle" font-size="8" fill="#b9f3df">${running?(washer?"WASH":"DRY"):"READY"}</text>
      <circle cx="132" cy="37" r="10" fill="#f8fafc" stroke="#8795a5" stroke-width="2"/>
      <path d="M132 30v7l5 3" stroke="#64748b" stroke-width="1.5" fill="none"/>
      <circle cx="100" cy="125" r="57" fill="#e2e8f0" stroke="#9aa8b8" stroke-width="3"/>
      <circle cx="100" cy="125" r="48" fill="url(#glass${uid})" stroke="#64748b" stroke-width="4"/>
      <g class="${running?"am-drum":""}"><path d="M65 113c15-20 40-19 55-4 12 12 8 30-4 39-17 13-41 7-49-8-5-9-6-18-2-27z" fill="${fill}" opacity=".72"/>
      <path d="M77 91c10 8 16 19 14 31-2 13-12 19-20 22M111 82c-4 13-1 24 9 33 9 10 10 21 5 31" fill="none" stroke="${light}" stroke-width="4" stroke-linecap="round" opacity=".85"/>
      <circle cx="100" cy="125" r="8" fill="${light}" opacity=".55"/></g>
      ${washer&&running?`<g fill="#cfeaf7" opacity=".9"><circle cx="76" cy="96" r="4"/><circle cx="122" cy="90" r="3"/><circle cx="132" cy="150" r="4"/></g>`:""}
      ${!washer&&running?`<g class="am-heat" fill="none" stroke="#f0a35e" stroke-width="3" stroke-linecap="round"><path d="M78 158q6-8 0-16M100 162q6-8 0-16M122 158q6-8 0-16"/></g>`:""}
      <path d="M49 184h102" stroke="#aab6c4" stroke-width="2"/>
      <circle cx="55" cy="195" r="3" fill="#94a3b8"/><circle cx="145" cy="195" r="3" fill="#94a3b8"/></svg>`;
  }
  if(type==="dishwasher"){
    return `<svg viewBox="0 0 200 220" role="img" aria-label="Lavastoviglie">${cab}
      <rect x="35" y="8" width="130" height="202" rx="15" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <rect x="46" y="20" width="108" height="34" rx="7" fill="#334155"/>
      <rect x="53" y="27" width="42" height="19" rx="4" fill="#1e293b"/>
      <text x="74" y="40" text-anchor="middle" font-size="8" fill="#9ddbd0">${running?"AUTO":"READY"}</text>
      <circle cx="112" cy="37" r="4" fill="#d9e4ed"/><circle cx="126" cy="37" r="4" fill="#d9e4ed"/>
      <circle cx="143" cy="37" r="4" fill="${running?"#4ade80":"#64748b"}"/>
      <rect x="52" y="64" width="96" height="9" rx="4.5" fill="#94a3b8"/>
      <path d="M60 73v6M140 73v6" stroke="#94a3b8" stroke-width="5" stroke-linecap="round"/>
      <rect x="46" y="86" width="108" height="92" rx="8" fill="none" stroke="#a8b4c2" stroke-width="2"/>
      <path d="M46 104h108" stroke="#c3cedb" stroke-width="2"/>
      ${running?`<g class="am-water" fill="none" stroke="#62c5d5" stroke-width="2.5" stroke-linecap="round" opacity=".8">
        <path d="M58 140q7-6 14 0t14 0t14 0t14 0t14 0"/>
        <path d="M64 156q7-6 14 0t14 0t14 0t14 0" opacity=".65"/></g>
      <g class="am-sparkle" fill="#4f9b91"><path d="M136 116l2.5 6 6 2.5-6 2.5-2.5 6-2.5-6-6-2.5 6-2.5z"/>
        <circle cx="62" cy="120" r="2.5"/></g>`:""}
      <path d="M49 184h102" stroke="#aab6c4" stroke-width="2"/>
      <circle cx="55" cy="195" r="3" fill="#94a3b8"/><circle cx="145" cy="195" r="3" fill="#94a3b8"/></svg>`;
  }
  if(type==="oven"){
    return `<svg viewBox="0 0 200 220" role="img" aria-label="Forno">${cab}
      <rect x="30" y="14" width="140" height="192" rx="14" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <rect x="42" y="26" width="116" height="36" rx="7" fill="#334155"/>
      <rect x="84" y="36" width="32" height="15" rx="3" fill="#1e293b"/>
      <text x="100" y="47" text-anchor="middle" font-size="9" fill="#fbbf24">${running?"180°":"--°"}</text>
      ${[56,72,128,144].map(x=>`<circle cx="${x}" cy="44" r="7" fill="#e2e8f0" stroke="#94a3b8" stroke-width="2"/><path d="M${x} 44v-5" stroke="#64748b" stroke-width="2"/>`).join("")}
      <rect x="46" y="74" width="108" height="8" rx="4" fill="#94a3b8"/>
      <rect x="44" y="90" width="112" height="92" rx="8" fill="url(#glass${uid})" stroke="#64748b" stroke-width="3"/>
      <g stroke="#aebdca" stroke-width="2"><path d="M52 122h96M52 148h96"/></g>
      <ellipse cx="100" cy="142" rx="30" ry="10" fill="#8a5a33"/><ellipse cx="100" cy="138" rx="26" ry="8" fill="#c47b42"/>
      ${running?`<g class="am-heat" fill="none" stroke="#f59e0b" stroke-width="3" stroke-linecap="round"><path d="M72 112q6-8 0-16M100 112q6-8 0-16M128 112q6-8 0-16"/></g>
      <rect x="52" y="96" width="96" height="5" rx="2.5" fill="#f97316" opacity=".85"/>`:""}
      <path d="M46 192h108" stroke="#aab6c4" stroke-width="2"/></svg>`;
  }
  if(type==="fridge"||type==="freezer"){
    return `<svg viewBox="0 0 200 220" role="img" aria-label="${type==="freezer"?"Congelatore":"Frigorifero"}">${cab}
      <rect x="48" y="8" width="104" height="202" rx="14" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <path d="M100 10v198M50 84h100" stroke="#a8b4c2" stroke-width="2"/>
      <rect x="86" y="34" width="6" height="34" rx="3" fill="#94a3b8"/>
      <rect x="108" y="34" width="6" height="34" rx="3" fill="#94a3b8"/>
      <rect x="86" y="96" width="6" height="44" rx="3" fill="#94a3b8"/>
      <rect x="108" y="96" width="6" height="44" rx="3" fill="#94a3b8"/>
      <rect x="60" y="22" width="26" height="16" rx="3" fill="#334155"/>
      <text x="73" y="34" text-anchor="middle" font-size="9" fill="#7dd3fc">${type==="freezer"?"-18°":"4°"}</text>
      <g class="${running?"am-sparkle":""}" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round">
      <path d="M128 150v28M116 157l24 14M140 157l-24 14"/></g>
      <g fill="#bae6fd" opacity=".8"><rect x="58" y="150" width="16" height="24" rx="3"/><rect x="60" y="144" width="12" height="7" rx="2"/></g>
      <path d="M56 198h88" stroke="#aab6c4" stroke-width="2"/></svg>`;
  }
  if(type==="microwave"){
    return `<svg viewBox="0 0 220 220" role="img" aria-label="Microonde">${cab}
      <rect x="18" y="48" width="184" height="124" rx="14" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <rect x="30" y="62" width="118" height="96" rx="8" fill="url(#glass${uid})" stroke="#64748b" stroke-width="3"/>
      <g stroke="#475569" stroke-width="1" opacity=".6">${[44,58,72,86,100,114,128].map(x=>`<path d="M${x} 64v92"/>`).join("")}</g>
      <ellipse cx="89" cy="140" rx="34" ry="7" fill="#cbd5e1"/>
      <path d="M66 138a23 16 0 0 1 46 0z" fill="#e8a04c"/>
      ${running?`<g class="am-heat" fill="none" stroke="#f59e0b" stroke-width="3" stroke-linecap="round"><path d="M74 108q6-8 0-16M92 108q6-8 0-16M110 108q6-8 0-16"/></g>`:""}
      <rect x="158" y="62" width="34" height="20" rx="4" fill="#334155"/>
      <text x="175" y="76" text-anchor="middle" font-size="10" fill="#7dd3fc">${running?"2:30":"0:00"}</text>
      <g fill="#e2e8f0" stroke="#a8b4c2">${[92,106,120].map(y=>[162,175,188].map(x=>`<circle cx="${x}" cy="${y}" r="5"/>`).join("")).join("")}</g>
      <circle cx="175" cy="146" r="11" fill="#f8fafc" stroke="#8795a5" stroke-width="2"/>
      <path d="M175 146v-7" stroke="#64748b" stroke-width="2"/>
      <path d="M40 182h140" stroke="#aab6c4" stroke-width="3" stroke-linecap="round"/></svg>`;
  }
  if(type==="water_softener"){
    return `<svg viewBox="0 0 200 220" role="img" aria-label="Addolcitore">${cab}
      <rect x="55" y="25" width="90" height="175" rx="18" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <rect x="68" y="42" width="64" height="34" rx="8" fill="#334155"/>
      <text x="100" y="64" text-anchor="middle" fill="#7dd3fc" font-size="13">SALE</text>
      <path d="M68 150h64v38H68z" fill="#bae6fd"/>
      <path class="${running?"am-water":""}" d="M100 92c18 24 28 38 28 52a28 28 0 1 1-56 0c0-14 10-28 28-52z" fill="none" stroke="#38bdf8" stroke-width="4"/></svg>`;
  }
  if(type==="sewage_pump"){
    return `<svg viewBox="0 0 200 220" role="img" aria-label="Pompa risalita">${cab}
      <rect x="45" y="150" width="110" height="48" rx="12" fill="#334155"/>
      <circle cx="100" cy="112" r="48" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <circle cx="100" cy="112" r="18" fill="#38bdf8"/>
      <path d="M100 64v-34h42M58 150v-28" stroke="#94a3b8" stroke-width="12" fill="none" stroke-linecap="round"/>
      <g class="${running?"am-drum":""}" stroke="#fff" stroke-width="4" fill="none"><path d="M82 112a18 18 0 0 1 18-18M118 112a18 18 0 0 1-18 18"/></g></svg>`;
  }
  return `<svg viewBox="0 0 200 220" role="img" aria-label="Elettrodomestico">${cab}
    <path d="M100 150v34q0 22-24 22" fill="none" stroke="#64748b" stroke-width="7" stroke-linecap="round"/>
    <rect x="62" y="74" width="76" height="78" rx="18" fill="url(#cab${uid})" stroke="#94a3b8" stroke-width="2"/>
    <path d="M82 74V38M118 74V38" stroke="#94a3b8" stroke-width="9" stroke-linecap="round"/>
    <path class="${running?"am-sparkle":""}" d="M104 88l-20 30h14l-6 24 24-34h-15z" fill="#f59e0b" stroke="#d97706" stroke-width="2" stroke-linejoin="round"/></svg>`;
}


class ApplianceMonitorCard extends HTMLElement {
  setConfig(config){
    if(!config.entity) throw new Error("entity obbligatoria / required");
    this._config=config; this._expanded=false; this._confirmStop=false; this._sig=null;
    this._uid=Math.random().toString(36).slice(2,8);
  }
  set hass(hass){ this._hass=hass; this._render(); }
  getCardSize(){ return this._expanded?8:5; }
  static getConfigElement(){ return document.createElement("appliance-monitor-card-editor"); }
  static getStubConfig(hass){
    const states=hass?.states||{};
    const entity=Object.keys(states).find(e=>e.startsWith("sensor.")&&
      e.endsWith("_stato")&&states[e].attributes?.appliance_type);
    return {entity:entity||"sensor.esempio_stato"};
  }
  _fmtFinish(v){
    if(!v) return null;
    const d=new Date(v);
    if(isNaN(d)) return v;
    const time=d.toLocaleTimeString("it-IT",{hour:"2-digit",minute:"2-digit"});
    const now=new Date();
    if(d.toDateString()===now.toDateString()) return time;
    const tomorrow=new Date(now); tomorrow.setDate(now.getDate()+1);
    if(d.toDateString()===tomorrow.toDateString()) return `domani ${time}`;
    return `${d.toLocaleDateString("it-IT",{day:"2-digit",month:"2-digit"})} ${time}`;
  }
  _call(d,s,data){ this._hass.callService(d,s,data); }
  _command(id,kind){
    if(!id) return;
    const d=id.split(".")[0];
    if(d==="button") this._call("button","press",{entity_id:id});
    else if(d==="switch"||d==="input_boolean")
      this._call(d,kind==="start"?"turn_on":kind==="stop"?"turn_off":"toggle",{entity_id:id});
  }
  _metric(label,value){
    return value==null?"":`<div class="am-metric"><span>${label}</span><strong>${esc(value)}</strong></div>`;
  }
  _friendly(id,attrs){
    const st=this._hass.states[id];
    let name=st?.attributes?.friendly_name||id;
    const prefix=attrs.appliance_name;
    if(prefix&&name.toLowerCase().startsWith(prefix.toLowerCase()))
      name=name.slice(prefix.length).replace(/^[\s\-–:]+/,"")||name;
    return capFirst(name);
  }
  _firstExisting(id,alt){
    if(id&&this._hass.states[id]) return id;
    if(alt&&this._hass.states[alt]) return alt;
    return id;
  }
  /* Entita' informative: sensor/select/number = metrica con unita',
   * binary_sensor/switch = chip colorata. Sempre visibili. */
  _infoMetric(id,attrs,running=true){
    const st=this._hass.states[id];
    const friendly=this._friendly(id,attrs);
    const label=esc(friendly);
    // Valori vuoti/None (es. codice allarme assente): niente riquadro.
    if(st&&["","none","null"].includes(String(st.state).trim().toLowerCase()))
      return "";
    // A macchina ferma, tempo rimanente e previsioni sono residui
    // del ciclo precedente: nascondili (ultimo ciclo/prodotti restano).
    if(!running&&/rimanente|remaining|previsione|forecast/i.test(friendly))
      return "";
    if(!st||st.state==="unavailable"||st.state==="unknown")
      return this._metric(label,"—");
    const unit=st.attributes?.unit_of_measurement;
    const lang=langOf(this._hass);
    const fc=forecastConversion(id,friendly,st.state,unit,lang,this._config);
    if(fc) return this._metric(esc(fc.label),fc.value);
    return this._metric(label,formatStateValue(st.state,unit,lang));
  }
  _infoChip(id,attrs,t){
    const st=this._hass.states[id];
    const label=esc(this._friendly(id,attrs));
    if(!st||st.state==="unavailable"||st.state==="unknown")
      return `<span class="am-chip">○ ${label}</span>`;
    const on=st.state==="on";
    return `<span class="am-chip ${on?"good":""}">${on?"●":"○"} ${label}: ${on?t.on:t.offState}</span>`;
  }
  /* Chip prodotti/manutenzione: stato allarme dagli attributi
   * (calcolato dall'integrazione), anche con notifiche spente. */
  _alarmChip(id,alarm,attrs,t){
    const label=esc(this._friendly(id,attrs));
    if(alarm===true)
      return `<span class="am-chip bad">⚠ ${label}: ${t.alarm}</span>`;
    if(alarm===false)
      return `<span class="am-chip good">✓ ${label}: ${t.ok}</span>`;
    return `<span class="am-chip">○ ${label}</span>`;
  }
  _controlRow(id,t){
    const st=this._hass.states[id], domain=id.split(".")[0];
    const name=esc(st?.attributes?.friendly_name||id);
    if(!st||st.state==="unavailable"||(st.state==="unknown"&&domain!=="button"))
      return `<div class="am-field"><span>${name}</span><span class="am-unavail">${t.unavailable}</span></div>`;
    let c="";
    if(domain==="select"||domain==="input_select"){
      c=`<select data-ctl="${esc(id)}">${(st.attributes.options||[]).map(o=>
        `<option value="${esc(o)}" ${o===st.state?"selected":""}>${esc(prettyValue(o,langOf(this._hass)))}</option>`).join("")}</select>`;
    }else if(domain==="switch"||domain==="input_boolean"){
      c=`<button class="am-toggle ${st.state==="on"?"active":""}" data-ctl="${esc(id)}">
        <span>${name}</span><b>${st.state==="on"?"ON":"OFF"}</b></button>`;
      return `<div class="am-field wide">${c}</div>`;
    }else if(domain==="number"||domain==="input_number"){
      const a=st.attributes, unit=a.unit_of_measurement?` ${esc(a.unit_of_measurement)}`:"";
      c=`<span class="am-num"><input type="range" data-ctl="${esc(id)}" min="${a.min??0}"
        max="${a.max??100}" step="${a.step??1}" value="${esc(st.state)}">
        <input type="number" data-ctl="${esc(id)}" min="${a.min??0}" max="${a.max??100}"
        step="${a.step??1}" value="${esc(st.state)}">${unit}</span>`;
    }else if(domain==="button"){
      return `<div class="am-field wide"><button class="am-toggle" data-ctl="${esc(id)}"><span>${name}</span><b>▶</b></button></div>`;
    }else c=`<span>${esc(formatStateValue(st.state,st.attributes?.unit_of_measurement,langOf(this._hass)))}</span>`;
    return `<div class="am-field"><span>${name}</span>${c}</div>`;
  }
  _bindControls(){
    this.querySelectorAll("[data-ctl]").forEach(el=>{
      const id=el.dataset.ctl, d=id.split(".")[0];
      if(d==="button") el.addEventListener("click",()=>this._call("button","press",{entity_id:id}));
      else if(d==="select"||d==="input_select")
        el.addEventListener("change",()=>this._call(d,"select_option",{entity_id:id,option:el.value}));
      else if(d==="switch"||d==="input_boolean")
        el.addEventListener("click",()=>this._call(d,
          this._hass.states[id]?.state==="on"?"turn_off":"turn_on",{entity_id:id}));
      else if(d==="number"||d==="input_number")
        el.addEventListener("change",()=>{const v=Number(el.value);
          if(!isNaN(v)) this._call(d,"set_value",{entity_id:id,value:v});});
    });
  }
  _render(){
    if(!this._hass||!this._config) return;
    const st=this._hass.states[this._config.entity];
    const lang=(this._hass.language||"en").startsWith("it")?"it":"en";
    const refs=amReferencedIds(this._config);
    if(st) amReferencedIds(st.attributes,refs);
    // cycle_started_at: il tempo trascorso si aggiorna al minuto.
    const sig=amSig([this._config,lang,amEntitiesSig(this._hass,[...refs]),
      !!this._confirmStop,!!this._localPaused,
      st?.attributes?.cycle_started_at?Math.floor(Date.now()/60000):null]);
    if(sig===this._sig) return;
    this._sig=sig;
    const t=TEXT[lang];
    if(!st){ this.innerHTML=`<ha-card><div style="padding:16px">Entità non trovata: ${esc(this._config.entity)}</div></ha-card>`; return; }
    const attrs=st.attributes||{}, state=st.state, running=state==="running";
    // Pausa: stato backend "paused", stato macchina (state_entity /
    // machine_state = pause/paused), o fallback locale se l'utente ha
    // premuto Pausa in questa sessione e state_entity non e' configurata.
    const machineRaw=String(attrs.machine_state ??
      (attrs.state_entity?this._hass.states[attrs.state_entity]?.state:"") ?? "")
      .trim().toLowerCase().replace(/[_-]+/g," ");
    const machinePaused=/\b(pause|paused|pausa|in pausa|sospeso|sospesa)\b/.test(machineRaw);
    if(!running&&state!=="paused") this._localPaused=false;
    const paused=state==="paused"||((running||state==="paused")&&machinePaused)
      ||(running&&!attrs.state_entity&&!!this._localPaused);
    const scheduled=state==="scheduled";
    const active=running||paused;
    const type=ICONS[attrs.appliance_type]?attrs.appliance_type:"generic";
    const title=this._config.title||attrs.appliance_name||attrs.friendly_name||this._config.entity;
    const cold=type==="fridge"||type==="freezer";
    const tempSt=attrs.temperature_entity?this._hass.states[attrs.temperature_entity]:null;
    const temp=tempSt?Number(tempSt.state):NaN;
    const tempAlarm=cold&&!isNaN(temp)&&attrs.temp_alarm_c!=null&&temp>Number(attrs.temp_alarm_c);
    const doorOpen=cold&&attrs.door_entity&&this._hass.states[attrs.door_entity]?.state==="on";
    const utility=type==="water_softener"||type==="sewage_pump";
    const softener=type==="water_softener", pump=type==="sewage_pump";
    const saltSt=attrs.salt_level_entity?this._hass.states[attrs.salt_level_entity]:null;
    const salt=saltSt&&!["unavailable","unknown",""].includes(saltSt.state)?Number(saltSt.state):NaN;
    const saltAlarm=softener&&!isNaN(salt)&&attrs.salt_alarm_pct!=null&&salt<=Number(attrs.salt_alarm_pct);
    const utilityAlarm=Array.isArray(attrs.utility_alarm_kinds)&&attrs.utility_alarm_kinds.length>0;
    const noCycle=cold||utility||type==="oven"||type==="microwave";
    const powerSt0=attrs.power_entity?this._hass.states[attrs.power_entity]:null;
    const powerVal=powerSt0&&!["unavailable","unknown",""].includes(powerSt0.state)?Number(powerSt0.state):NaN;
    const waitingSensor=noCycle&&(softener?isNaN(salt):isNaN(powerVal)&&isNaN(temp));
    const pill=utilityAlarm||saltAlarm?(lang==="it"?"⚠️ ALLARME":"⚠️ ALARM"):waitingSensor?(lang==="it"?"○ IN ATTESA SENSORE":"○ WAITING FOR SENSOR"):tempAlarm?(lang==="it"?"⚠️ ALLARME":"⚠️ ALARM"):doorOpen?(lang==="it"?"⚠️ PORTA APERTA":"⚠️ DOOR OPEN"):paused?t.pillPaused:scheduled?t.pillScheduled:running?(pump?(lang==="it"?"● IN MARCIA":"● RUNNING"):!cold&&noCycle?(lang==="it"?"● ACCESO":"● ON"):t.pillRun):state==="finished"&&!noCycle?t.pillFin:t.pillOff;
    const finishId=this._config.finish_entity||attrs.finish_entity;
    const finish=finishId&&this._hass.states[finishId]
      ?this._fmtFinish(this._hass.states[finishId].state):null;
    const energyId=this._firstExisting(
      this._config.cycle_energy_entity||attrs.cycle_energy_entity,
      attrs.cycle_energy_entity?attrs.cycle_energy_entity.replace(
        "_energia_ciclo","_energia_ciclo_in_corso"):null);
    const energy=energyId&&this._hass.states[energyId]
      ?this._hass.states[energyId].state:attrs.current_cycle_energy_kwh;
    const progressId=this._config.progress_entity||attrs.progress_entity;
    const raw=progressId&&this._hass.states[progressId]
      ?Number(this._hass.states[progressId].state):NaN;
    const hasProgress=!isNaN(raw);
    const pct=state==="finished"?100:active&&hasProgress
      ?Math.min(100,Math.max(0,raw)):0;
    const pctText=noCycle?(softener?(!isNaN(salt)?`${formatNumber(salt,lang)}%`:"—"):cold&&!isNaN(temp)?`${formatNumber(temp,lang)}°`:!isNaN(powerVal)?`${formatNumber(powerVal,lang)} W`:"—"):scheduled?"◷":active&&!hasProgress?"—":`${Math.round(pct)}%`;
    const bigLabel=noCycle?(softener?(lang==="it"?"LIVELLO SALE":"SALT LEVEL"):waitingSensor?(lang==="it"?"IN ATTESA SENSORE":"WAITING FOR SENSOR"):cold&&!isNaN(temp)?(lang==="it"?"TEMPERATURA":"TEMPERATURE"):(lang==="it"?"POTENZA":"POWER")):null;
    const CIRC=2*Math.PI*48, offset=softener&&!isNaN(salt)?CIRC*(1-Math.min(100,Math.max(0,salt))/100):noCycle?0:CIRC*(1-pct/100);
    const imageUrl=this._config.image_url||attrs.image_url;
    const machine=imageUrl
      ?`<img class="am-machine-img" src="${esc(imageUrl)}" alt=""
          onerror="this.style.display='none';this.nextElementSibling.style.display='block'">
        <div style="display:none">${illustration(type,running,this._uid)}</div>`
      :illustration(type,running,this._uid);
    const dur=attrs.last_cycle_duration_s;
    const powerSt=attrs.power_entity?this._hass.states[attrs.power_entity]:null;
    const elapsedMin=attrs.cycle_started_at?Math.max(0,Math.round((Date.now()-Date.parse(attrs.cycle_started_at))/60000)):null;
    const avgPower=active&&energy!=null&&!isNaN(energy)&&elapsedMin>0?Math.round(Number(energy)*60000/elapsedMin):null;
    const metrics=[
      softener?this._metric(lang==="it"?"Livello sale":"Salt level",!isNaN(salt)?`${formatNumber(salt,lang)}%`:(lang==="it"?"In attesa sensore":"Waiting for sensor")):(waitingSensor?this._metric(lang==="it"?"Sensore":"Sensor",lang==="it"?"In attesa presa smart":"Waiting for smart plug"):""),
      softener&&attrs.salt_alarm_pct!=null?this._metric(lang==="it"?"Soglia allarme":"Alarm threshold",`${formatNumber(attrs.salt_alarm_pct,lang)}%`):"",
      pump&&active&&elapsedMin!=null?this._metric(lang==="it"?"Marcia attuale":"Current run",`${elapsedMin} min`):"",
      pump&&!waitingSensor?this._metric(lang==="it"?"Avviamenti ultima ora":"Starts last hour",attrs.pump_starts_last_hour??0):"",
      pump&&attrs.pump_long_run_minutes!=null?this._metric(lang==="it"?"Allarme marcia":"Long-run alarm",`${lang==="it"?"oltre":"over"} ${formatNumber(attrs.pump_long_run_minutes,lang)} min`):"",
      cold&&!isNaN(temp)?this._metric(lang==="it"?"Temperatura":"Temperature",`${formatNumber(temp,lang)} °C`):"",
      noCycle&&!isNaN(powerVal)?this._metric(lang==="it"?"Potenza":"Power",formatStateValue(powerSt.state,powerSt.attributes.unit_of_measurement,lang)):"",
      cold&&active&&energy!=null&&!isNaN(energy)?this._metric(lang==="it"?"Energia":"Energy",`${Number(energy).toFixed(2)} kWh`):"",
      cold&&!waitingSensor?this._metric(lang==="it"?"Compressore":"Compressor",running?(lang==="it"?"In funzione":"Running"):(lang==="it"?"Fermo":"Idle")):"",
      cold&&attrs.door_entity?this._metric(lang==="it"?"Porta":"Door",doorOpen?(lang==="it"?"Aperta":"Open"):(lang==="it"?"Chiusa":"Closed")):"",
      cold&&attrs.temp_alarm_c!=null&&!isNaN(temp)?this._metric(lang==="it"?"Soglia allarme":"Alarm threshold",`${formatNumber(attrs.temp_alarm_c,lang)} °C`):"",
      !cold&&noCycle&&active&&elapsedMin!=null?this._metric(lang==="it"?"Tempo trascorso":"Elapsed",`${elapsedMin} min`):"",
      !cold&&noCycle&&active&&energy!=null&&!isNaN(energy)?this._metric(lang==="it"?"Energia":"Energy",`${Number(energy).toFixed(2)} kWh`):"",
      !cold&&noCycle&&avgPower!=null?this._metric(lang==="it"?"Potenza media":"Average power",`${avgPower} W`):"",
      !cold&&noCycle&&!waitingSensor?this._metric(lang==="it"?"Stato":"State",running?(lang==="it"?"Acceso":"On"):(lang==="it"?"Spento":"Off")):"",
      !noCycle&&(active||scheduled)&&finish?this._metric(t.finish,finish):"",
      !noCycle&&active&&energy!=null&&!isNaN(energy)?this._metric(t.energy,`${Number(energy).toFixed(2)} kWh`):"",
      !noCycle&&!active&&attrs.last_cycle_energy_kwh!=null?this._metric(t.lastEnergy,`${Number(attrs.last_cycle_energy_kwh).toFixed(2)} kWh`):"",
      !noCycle&&dur!=null?this._metric(t.lastDuration,`${Math.round(dur/60)} min`):"",
      !noCycle&&attrs.total_cycles!=null?this._metric(t.cycles,attrs.total_cycles):"",
      ...(Array.isArray(attrs.info_entities)?attrs.info_entities:[])
        .filter(id=>id&&!["binary_sensor","switch"].includes(id.split(".")[0]))
        .map(id=>this._infoMetric(id,attrs,active||scheduled)),
    ].join("");
    const remoteId=attrs.remote_control_entity;
    const remoteOff=!!remoteId&&this._hass.states[remoteId]?.state!=="on";
    if(remoteOff) this._confirmStop=false;
    const hasCommands=!noCycle&&!remoteOff&&!!(attrs.start_entity||attrs.pause_entity||attrs.stop_entity);
    const allControls=Array.isArray(attrs.control_entities)
      ?attrs.control_entities.filter(Boolean):[];
    // In funzione: programmazione nascosta (non serve a ciclo avviato).
    // Remote off: comandi/programmazione nascosti, ma il toggle che
    // riaccende il controllo (es. alimentazione) resta visibile.
    const controls=(active||scheduled)?[]:remoteOff
      ?allControls.filter(id=>id===remoteId):allControls;
    const act=(id,kind,label,sym,enabled,cls="")=>id
      ?`<button class="am-action ${cls}" id="am-${kind}" ${enabled?"":"disabled"}><span>${sym}</span>${label}</button>`:"";
    const alarmIds=new Set([
      ...(attrs.product_entities||[]),...(attrs.maintenance_entities||[])]);
    const chips=[
      softener&&isNaN(salt)?`<span class="am-chip">${lang==="it"?"○ Livello sale in attesa sensore":"○ Salt level waiting for sensor"}</span>`:(waitingSensor?`<span class="am-chip">${lang==="it"?"○ In attesa sensore":"○ Waiting for sensor"}</span>`:""),
      softener&&!isNaN(salt)?`<span class="am-chip ${saltAlarm?"bad":"good"}">${saltAlarm?"⚠️":"✓"} ${lang==="it"?(saltAlarm?"Sale da rabboccare":"Sale ok"):(saltAlarm?"Refill salt":"Salt ok")}</span>`:"",
      pump&&!waitingSensor?`<span class="am-chip ${utilityAlarm?"bad":"good"}">${utilityAlarm?"⚠️":"✓"} ${lang==="it"?(utilityAlarm?"Pompa da controllare":"Avviamenti regolari"):(utilityAlarm?"Check pump":"Starts normal")}</span>`:"",
      cold&&!isNaN(temp)?`<span class="am-chip ${tempAlarm?"bad":"good"}">${tempAlarm?"⚠️":"✓"} ${lang==="it"?(tempAlarm?"Temperatura alta":"Temperatura ok"):(tempAlarm?"Temperature high":"Temperature ok")}</span>`:"",
      cold&&attrs.door_entity?`<span class="am-chip ${doorOpen?"warn":"good"}">${doorOpen?"⚠️":"✓"} ${lang==="it"?(doorOpen?"Porta aperta":"Porta chiusa"):(doorOpen?"Door open":"Door closed")}</span>`:"",
      remoteId?`<span class="am-chip ${remoteOff?"warn":"good"}">${remoteOff?t.remoteOff:t.remoteOn}</span>`:"",
      state==="finished"?`<span class="am-chip good">✓ ${t.finished}</span>`:"",
      ...(Array.isArray(attrs.info_entities)?attrs.info_entities:[])
        .filter(id=>id&&["binary_sensor","switch"].includes(id.split(".")[0])
          &&!alarmIds.has(id))
        .map(id=>this._infoChip(id,attrs,t)),
      ...(attrs.product_entities||[]).map(id=>
        this._alarmChip(id,attrs.product_alarm_states?.[id],attrs,t)),
      ...(attrs.maintenance_entities||[]).map(id=>
        this._alarmChip(id,attrs.maintenance_alarm_states?.[id],attrs,t)),
    ].join("");
    this.innerHTML=`
    <ha-card class="am-card"><style>
      .am-card{overflow:hidden;border-radius:18px;background:var(--ha-card-background,var(--card-background-color));
        border:1px solid var(--divider-color);box-shadow:var(--ha-card-box-shadow,none);
        color:var(--primary-text-color);font-family:var(--primary-font-family,Arial,sans-serif)}
      .am-card *{box-sizing:border-box}
      .am-hero{padding:20px;background:var(--secondary-background-color,#232527)}
      .am-top{display:flex;align-items:center;justify-content:space-between;gap:12px}
      .am-title{font-size:19px;font-weight:750;letter-spacing:-.3px}
      .am-status{font-size:12px;color:var(--secondary-text-color);margin-top:4px}
      .am-pill.warn{background:rgba(251,191,36,.16);color:var(--warning-color,#fbbf24)}
      .am-pill.sched{background:rgba(111,168,187,.16);color:#6fa8bb}
      .am-pill{font-size:10px;font-weight:750;letter-spacing:.3px;padding:7px 10px;border-radius:99px;
        background:var(--secondary-background-color);color:var(--secondary-text-color);white-space:nowrap}
      .am-main{display:grid;grid-template-columns:1fr 116px;align-items:center;gap:8px;margin-top:15px}
      .am-machine{width:100%;max-width:190px;justify-self:center}
      .am-machine svg,.am-machine-img{width:100%;height:auto;display:block}
      .am-drum{transform-origin:100px 125px;animation:am-spin 3.1s linear infinite}
      @keyframes am-spin{to{transform:rotate(360deg)}}
      .am-water{animation:am-water 1.8s ease-in-out infinite}
      @keyframes am-water{0%,100%{transform:translateY(0);opacity:.45}50%{transform:translateY(-3px);opacity:1}}
      .am-sparkle{animation:am-spark 1.4s ease-in-out infinite alternate}
      @keyframes am-spark{from{opacity:.25}to{opacity:1}}
      .am-heat{animation:am-heat 1.6s ease-in-out infinite}
      @keyframes am-heat{0%,100%{opacity:.35}50%{opacity:1}}
      .am-ring{width:110px;height:110px;position:relative;display:grid;place-items:center;justify-self:center}
      .am-ring svg{position:absolute;inset:0;transform:rotate(-90deg)}
      .am-ring circle{fill:none;stroke:var(--divider-color);stroke-width:7}
      .am-ring .value{stroke:${state==="finished"?"var(--success-color,#34d399)":"#6fa8bb"};
        stroke-linecap:round;stroke-dasharray:${CIRC.toFixed(2)};stroke-dashoffset:${offset.toFixed(2)};
        transition:stroke-dashoffset .6s ease}
      .am-pct{font-size:25px;font-weight:750;font-variant-numeric:tabular-nums;text-align:center}
      .am-pct small{display:block;font-size:9px;color:var(--secondary-text-color);font-weight:600;
        margin-top:1px;letter-spacing:.4px}
      .am-details{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-top:14px}
      .am-metric{background:var(--secondary-background-color);border-radius:14px;padding:10px 12px;min-width:0}
      .am-metric span{display:block;color:var(--secondary-text-color);font-size:10px}
      .am-metric strong{display:block;font-size:13px;margin-top:4px;overflow-wrap:anywhere}
      .am-chips{display:flex;flex-wrap:wrap;gap:7px;padding:0 18px 15px}
      .am-chip{font-size:10px;border-radius:99px;padding:7px 10px;background:var(--secondary-background-color);color:var(--secondary-text-color)}
      .am-chip.warn{background:rgba(251,191,36,.15);color:var(--warning-color,#fbbf24)}
      .am-chip.good{background:rgba(52,211,153,.13);color:var(--success-color,#34d399)}
      .am-chip.bad{background:rgba(248,113,113,.14);color:var(--error-color,#f87171);font-weight:700}
      .am-actions{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:0 18px 18px}
      .am-action{border:0;border-radius:14px;padding:11px 6px;background:var(--secondary-background-color);
        color:var(--primary-text-color);font:inherit;font-size:12px;font-weight:650;cursor:pointer}
      .am-action span{display:block;font-size:19px;margin-bottom:4px}
      .am-action.primary{background:linear-gradient(120deg,#1f4e5f,#2f4f74 55%,#4b3f6e);color:#fff}
      .am-action.stop{color:var(--error-color)}
      .am-action:disabled{opacity:.4;cursor:default}
      .am-confirm{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:0 18px 18px}
      .am-confirm button{border:0;border-radius:14px;padding:10px 14px;font:inherit;font-weight:650;cursor:pointer;
        background:var(--secondary-background-color);color:var(--primary-text-color)}
      .am-confirm .danger{background:rgba(248,113,113,.14);color:var(--error-color,#f87171)}
      .am-emptied{grid-column:1/-1}
      details{border-top:1px solid var(--divider-color)}
      summary{list-style:none;cursor:pointer;padding:15px 18px;font-size:13px;font-weight:700;
        display:flex;justify-content:space-between}
      summary::-webkit-details-marker{display:none}
      .am-settings{padding:0 18px 18px;display:grid;grid-template-columns:1fr 1fr;gap:10px}
      .am-field{display:flex;flex-direction:column;gap:6px;font-size:10px;
        color:var(--secondary-text-color);min-width:0}
      .am-field.wide{grid-column:1/-1}
      .am-field select,.am-field input[type=number]{width:100%;min-width:0;border:1px solid var(--divider-color);
        border-radius:12px;padding:10px;background:var(--secondary-background-color,#141516);outline:none;
        color:var(--primary-text-color);font:inherit;font-size:12px}
      .am-field select:focus,.am-field input[type=number]:focus{border-color:#4a7d8f}
      .am-toggle{display:flex;width:100%;justify-content:space-between;align-items:center;
        border:1px solid var(--divider-color);border-radius:14px;padding:10px;
        background:var(--secondary-background-color);color:var(--primary-text-color);
        font:inherit;font-size:12px;cursor:pointer}
      .am-toggle b{font-size:10px;color:var(--secondary-text-color)}
      .am-toggle.active b{color:var(--success-color,#34d399)}
      .am-num{display:flex;align-items:center;gap:8px}
      .am-num input[type=range]{flex:1;accent-color:#2f5f73}
      .am-num input[type=number]{width:72px}
      .am-unavail{color:var(--disabled-text-color,#7d838a);font-size:11px}
      @media(min-width:500px){.am-hero{padding:22px}.am-main{grid-template-columns:1fr 130px}
        .am-ring{width:122px;height:122px}.am-details{max-width:440px}}
    </style>
    <section class="am-hero">
      <div class="am-top"><div><div class="am-title">${esc(title)}</div>
        <div class="am-status">${esc(waitingSensor?(lang==="it"?"In attesa sensore":"Waiting for sensor"):noCycle?(tempAlarm?(lang==="it"?"Temperatura alta": "Temperature high"):doorOpen?(lang==="it"?"Porta aperta":"Door open"):cold?(running?(lang==="it"?"Compressore in funzione":"Compressor running"):(lang==="it"?"Temperatura regolare":"Temperature OK")):(running?(lang==="it"?"Acceso":"On"):(lang==="it"?"Spento":"Off"))):scheduled?t.scheduled+(finish?` · ${t.finish} ${finish}`:""):paused?t.paused:(t[state]||state))}</div></div>
        <div class="am-pill${tempAlarm||doorOpen||paused?" warn":scheduled?" sched":""}">${pill}</div></div>
      <div class="am-main">
        <div class="am-machine">${machine}</div>
        <div class="am-ring"><svg viewBox="0 0 112 112"><circle cx="56" cy="56" r="48"/>
          <circle class="value" cx="56" cy="56" r="48"/></svg>
          <div class="am-pct">${pctText}<small>${bigLabel||(scheduled?t.pillScheduled.replace("◷ ",""):t.completed)}</small></div></div>
      </div>
      ${metrics?`<div class="am-details">${metrics}</div>`:""}
    </section>
    ${chips?`<div class="am-chips">${chips}</div>`:""}
    ${state==="finished"&&attrs.emptied_button_entity?`
      <div class="am-actions"><button class="am-action primary am-emptied" id="am-emptied">
      <span>✓</span>${t.emptied}</button></div>`:""}
    ${hasCommands?`<div class="am-actions">
      ${act(attrs.start_entity,"start",paused?t.resume:t.start,"▶",!running&&!scheduled,"primary")}
      ${act(attrs.pause_entity,"pause",t.pause,"❚❚",running&&!paused)}
      ${act(attrs.stop_entity,"stop",t.stop,"■",active||scheduled,"stop")}
    </div>
    ${this._confirmStop?`<div class="am-confirm"><span>${t.confirmStop}</span>
      <button class="danger" id="am-stop-confirm">${t.confirm}</button>
      <button id="am-stop-cancel">${t.cancel}</button></div>`:""}`:""}
    ${controls.length?`<details ${this._expanded?"open":""} id="am-details">
      <summary><span>${t.programming}</span><span>${this._expanded?"▴":"▾"}</span></summary>
      <div class="am-settings">${controls.map(id=>this._controlRow(id,t)).join("")}</div>
    </details>`:""}
    </ha-card>`;
    const on=(sel,fn)=>{const el=this.querySelector(sel); if(el) el.addEventListener("click",fn);};
    on("#am-emptied",()=>this._call("button","press",{entity_id:this._firstExisting(
      attrs.emptied_button_entity,
      attrs.emptied_button_entity?attrs.emptied_button_entity.replace(
        "_segna_svuotato","_segna_come_svuotato"):null)}));
    on("#am-start",()=>{this._localPaused=false;
      this._command(attrs.start_entity,"start");});
    on("#am-pause",()=>{this._localPaused=true;
      this._command(attrs.pause_entity,"pause"); this._render();});
    on("#am-stop",()=>{this._confirmStop=true; this._render();});
    on("#am-stop-confirm",()=>{this._confirmStop=false; this._localPaused=false;
      this._command(attrs.stop_entity,"stop"); this._render();});
    on("#am-stop-cancel",()=>{this._confirmStop=false; this._render();});
    const det=this.querySelector("#am-details");
    if(det) det.addEventListener("toggle",()=>{ this._expanded=det.open; });
    this._bindControls();
  }
}

class ApplianceMonitorCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }
  _render() {
    if (!this._hass || !this._config) return;
    this.innerHTML = `
      <div style="display:grid;gap:12px;padding:8px 0">
        <ha-entity-picker label="Entity (sensor stato)" allow-custom-entity></ha-entity-picker>
        <ha-textfield label="Titolo / Title (opzionale)"></ha-textfield>
        <div style="color:var(--secondary-text-color);font-size:.9em">
          Comandi, programmazione, avanzamento e immagine si configurano nell'integrazione
          (Impostazioni → Dispositivi e servizi → Appliance Monitor → Configura),
          non nella card. / Commands and programming are configured in the
          integration options, not in the card.
        </div>
      </div>`;
    const picker = this.querySelector("ha-entity-picker");
    picker.hass = this._hass;
    picker.value = this._config.entity || "";
    picker.addEventListener("value-changed", (ev) => this._changed("entity", ev.detail.value));
    const field = this.querySelector("ha-textfield");
    field.value = this._config.title || "";
    field.addEventListener("input", (ev) => this._changed("title", ev.target.value));
  }
  _changed(key, value) {
    const config = { ...this._config, [key]: value };
    if (!value) delete config[key];
    this.dispatchEvent(new CustomEvent("config-changed",
      { detail: { config }, bubbles: true, composed: true }));
  }
}

try{ if(!customElements.get("appliance-monitor-card")) customElements.define("appliance-monitor-card",ApplianceMonitorCard); }catch(e){}
try{ if(!customElements.get("appliance-monitor-card-editor")) customElements.define("appliance-monitor-card-editor",ApplianceMonitorCardEditor); }catch(e){}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "appliance-monitor-card",
  name: "Appliance Monitor Card",
  description: "Illustrazione grande, anello percentuale, metriche, comandi e programmazione.",
  preview: true,
});

/* Card climatizzatore - custom:appliance-climate-card
 * Config: entity (climate.*), title opzionale,
 * info_entities opzionali (metriche/chip come card elettrodomestici).
 * Illustrazione split a sinistra con aria animata per modalita',
 * cerchio temperatura attuale/target con -/+ a destra, pill stato,
 * pulsanti modo, select ventola/oscillazione. */
const CLIMATE_TEXT = {
  it:{now:"ATTUALE",target:"TARGET",mode:"Modalità",fan:"Ventola",
    swing:"Oscillazione",preset:"Funzione",presetModes:{auto:"Auto",eco:"Eco",holiday:"Vacanza",manual:"Manuale",party:"Boost",cleaning:"Pulizia",off:"Off",forced_off:"Off forzato",away:"Fuori casa",comfort:"Comfort",sleep:"Notte",none:"Nessuno",boost:"Boost"},unavailable:"non disponibile",on:"attivo",
    offState:"spento",
    modes:{off:"Spento",fan_only:"Ventola",dry:"Deumid.",cool:"Freddo",
      heat:"Caldo",auto:"Auto",heat_cool:"Auto"},
    modeLong:{off:"Spento",fan_only:"Solo ventola",dry:"Deumidificazione",
      cool:"Raffreddamento",heat:"Riscaldamento",auto:"Automatico",
      heat_cool:"Automatico"},
    actionLong:{off:"Spento",idle:"In attesa",heating:"Riscaldamento",
      cooling:"Raffreddamento",drying:"Deumidificazione",fan:"Solo ventola",
      preheating:"Preriscaldamento",defrosting:"Sbrinamento"},
    fanModes:{auto:"Auto",low:"Bassa",medium:"Media",high:"Alta",
      quiet:"Silenziosa",turbo:"Turbo",off:"Spenta",on:"Accesa"},
    swingModes:{off:"Spenta",on:"Accesa",vertical:"Verticale",
      horizontal:"Orizzontale",both:"Entrambe"}},
  en:{now:"CURRENT",target:"TARGET",mode:"Mode",fan:"Fan",
    swing:"Swing",preset:"Preset",presetModes:{auto:"Auto",eco:"Eco",holiday:"Holiday",manual:"Manual",party:"Boost",cleaning:"Cleaning",off:"Off",forced_off:"Forced off",away:"Away",comfort:"Comfort",sleep:"Sleep",none:"None",boost:"Boost"},unavailable:"unavailable",on:"on",offState:"off",
    modes:{off:"Off",fan_only:"Fan",dry:"Dry",cool:"Cool",
      heat:"Heat",auto:"Auto",heat_cool:"Auto"},
    modeLong:{off:"Off",fan_only:"Fan only",dry:"Dehumidify",
      cool:"Cooling",heat:"Heating",auto:"Automatic",
      heat_cool:"Automatic"},
    actionLong:{off:"Off",idle:"Idle",heating:"Heating",
      cooling:"Cooling",drying:"Dehumidifying",fan:"Fan only",
      preheating:"Preheating",defrosting:"Defrosting"},
    fanModes:{auto:"Auto",low:"Low",medium:"Medium",high:"High",
      quiet:"Quiet",turbo:"Turbo",off:"Off",on:"On"},
    swingModes:{off:"Off",on:"On",vertical:"Vertical",
      horizontal:"Horizontal",both:"Both"}},
};
const CLIMATE_COLORS = {off:"#a8adb3",cool:"#3896f8",auto:"#2dd4bf",
  heat_cool:"#2dd4bf",dry:"#38bdf8",heat:"#f97316",fan_only:"#a8adb3"};
const CLIMATE_ICONS = {
  off:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 3v8"/><path d="M6.3 6.5a8 8 0 1 0 11.4 0"/></svg>',
  fan_only:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><path d="M12 10.5c.2-3 .9-5.5 3-6.5 1.9 1.6 1.4 5-1 6.7M13.4 13c2.8 1 5.2 2.4 5.6 4.7-2.1 1.4-5.2-.1-6.2-2.9M10.6 13c-2.8 1-5.2 2.4-5.6 4.7 2.1 1.4 5.2-.1 6.2-2.9M12 10.5c-.2-3-.9-5.5-3-6.5-1.9 1.6-1.4 5 1 6.7" transform="rotate(20 12 12)"/></svg>',
  dry:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3.5c3.2 4.1 6 7.6 6 11a6 6 0 1 1-12 0c0-3.4 2.8-6.9 6-11z"/></svg>',
  cool:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9M12 3l-2.4 2.6M12 3l2.4 2.6M12 21l-2.4-2.6M12 21l2.4-2.6"/></svg>',
  heat:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M7 20v-7M7 9V4M12 20v-9M12 7V4M17 20v-7M17 9V4"/></svg>',
  auto:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M20.5 12a8.5 8.5 0 1 1-2.5-6"/><path d="M21 3v4h-4"/></svg>',
  heat_cool:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M20.5 12a8.5 8.5 0 1 1-2.5-6"/><path d="M21 3v4h-4"/></svg>',
};
const PRESET_ICONS = {
  auto:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l3 2M9 2h6"/></svg>',
  eco:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 19C5 10 12 4 20 4c0 8-5 15-14 15"/><path d="M5 19c3-6 7-10 12-12"/></svg>',
  holiday:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v13M12 4l7 9H12M12 8L6 15h6"/><path d="M4 19h16l-2 3H6z"/></svg>',
  manual:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  party:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 15c-1.5 1.2-2 5-2 5s3.8-.5 5-2M14 4c3-2 7-2 7-2s0 4-2 7l-8 8-5-5z"/><circle cx="15" cy="9" r="2"/></svg>',
  cleaning:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9z"/></svg>',
  away:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/></svg>',
  comfort:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20s-7-4.5-9-9a5 5 0 0 1 9-3 5 5 0 0 1 9 3c-2 4.5-9 9-9 9z"/></svg>',
  none:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M5.5 5.5l13 13"/></svg>',
  boost:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L4 14h6l-1 8 9-12h-6z"/></svg>',
  sleep:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z"/></svg>',
  off:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 3v8"/><path d="M6.3 6.5a8 8 0 1 0 11.4 0"/></svg>',
  forced_off:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 3v8"/><path d="M6.3 6.5a8 8 0 1 0 11.4 0"/><path d="M4 4l16 16"/></svg>',
};
const PRESET_ICON_FALLBACK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/></svg>';
function presetLabel(t, pr){ return t.presetModes[pr] || pr.replace(/_/g," ").replace(/^\w/, c=>c.toUpperCase()); }
const PRESET_COLORS = {auto:"#22c55e",eco:"#16a34a",holiday:"#3896f8",manual:"#f59e0b",party:"#f97316",cleaning:"#38bdf8",away:"#a8adb3",comfort:"#ec4899",sleep:"#6366f1",none:"#a8adb3",boost:"#f97316",off:"#a8adb3",forced_off:"#7d838a"};

function climateIllustration(mode, color, display, uid){
  const active=mode!=="off";
  const drops=mode==="dry"?`<g fill="#7dd3fc">
      <path class="ac-drop" d="M86 142c4 5 6 8 6 11a6 6 0 1 1-12 0c0-3 2-6 6-11z"/>
      <path class="ac-drop ac-d2" d="M134 152c3.4 4.3 5 6.8 5 9.4a5 5 0 1 1-10 0c0-2.6 1.6-5.1 5-9.4z"/>
      <path class="ac-drop ac-d3" d="M62 166c3 3.8 4.4 6 4.4 8.2a4.4 4.4 0 1 1-8.8 0c0-2.2 1.4-4.4 4.4-8.2z"/></g>`:"";
  const air=active?`<g fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round">
      <path class="ac-air" d="M62 128q7 12 0 26q-6 12 1 24"/>
      <path class="ac-air ac-a2" d="M110 128q7 12 0 26q-6 12 1 24"/>
      <path class="ac-air ac-a3" d="M158 128q7 12 0 26q-6 12 1 24"/></g>
      <g fill="${color}" opacity=".55"><circle cx="86" cy="150" r="3"/><circle cx="134" cy="166" r="2.5"/><circle cx="62" cy="188" r="2.5"/></g>${drops}`:"";
  return `<svg viewBox="0 0 220 220" role="img" aria-label="Climatizzatore split">
    <defs><linearGradient id="accab${uid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#fbfdff"/><stop offset="1" stop-color="#cbd5e1"/></linearGradient></defs>
    <rect x="14" y="34" width="192" height="74" rx="18" fill="url(#accab${uid})" stroke="#94a3b8" stroke-width="2"/>
    <rect x="26" y="46" width="168" height="34" rx="10" fill="#e6edf4" stroke="#b3c0cf"/>
    <g stroke="#b9c6d4" stroke-width="2"><path d="M38 54h144M38 63h144M38 72h144"/></g>
    <rect x="26" y="88" width="168" height="12" rx="6" fill="${active?"#334155":"#aebccb"}"/>
    <g stroke="#64748b" stroke-width="2"><path d="M44 88v12M74 88v12M104 88v12M134 88v12M164 88v12"/></g>
    <rect x="150" y="52" width="34" height="17" rx="4" fill="#26384c"/>
    <text x="167" y="64.5" text-anchor="middle" font-size="10" font-weight="600" fill="${active?color:"#7e93a8"}">${esc(display)}</text>
    <circle cx="196" cy="60" r="3.5" fill="${active?"#4ade80":"#94a3b8"}"/>
    <path d="M30 108h160" stroke="#8fa2b5" stroke-width="2" stroke-linecap="round"/>
    ${air}
  </svg>`;
}

function radiatorIllustration(mode, color, display, uid){
  const active=mode!=="off";
  const cols=[0,1,2,3,4,5,6].map(i=>{
    const x=34+i*22;
    return `<rect x="${x}" y="52" width="15" height="118" rx="7.5" fill="url(#radcab${uid})" stroke="#94a3b8" stroke-width="2"/>
      <path d="M${x+7.5} 62v98" stroke="${active?color:"#b9c6d4"}" stroke-width="3" stroke-linecap="round" opacity="${active?0.85:0.5}"/>`;
  }).join("");
  const heat=active?`<g fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round">
      <path class="ac-air" d="M62 44q7-10 0-22q-6-10 1-20"/>
      <path class="ac-air ac-a2" d="M110 44q7-10 0-22q-6-10 1-20"/>
      <path class="ac-air ac-a3" d="M158 44q7-10 0-22q-6-10 1-20"/></g>`:"";
  return `<svg viewBox="0 0 220 220" role="img" aria-label="Termosifone">
    <defs><linearGradient id="radcab${uid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#fbfdff"/><stop offset="1" stop-color="#cbd5e1"/></linearGradient></defs>
    ${heat}
    <rect x="26" y="66" width="168" height="10" rx="5" fill="#aebccb"/>
    <rect x="26" y="146" width="168" height="10" rx="5" fill="#aebccb"/>
    ${cols}
    <circle cx="196" cy="170" r="9" fill="#e6edf4" stroke="#94a3b8" stroke-width="2"/>
    <path d="M196 164v12M190 170h12" stroke="${active?color:"#94a3b8"}" stroke-width="2" stroke-linecap="round"/>
    <path d="M30 186h160" stroke="#8fa2b5" stroke-width="2" stroke-linecap="round"/>
    <rect x="86" y="192" width="48" height="19" rx="5" fill="#26384c"/>
    <text x="110" y="205.5" text-anchor="middle" font-size="11" font-weight="600" fill="${active?color:"#7e93a8"}">${esc(display)}</text>
  </svg>`;
}

class ApplianceClimateCard extends HTMLElement {
  setConfig(config){
    if(!config.entity) throw new Error("entity obbligatoria / required");
    this._config=config;
    this._sig=null;
    this._uid=Math.random().toString(36).slice(2,8);
  }
  set hass(hass){ this._hass=hass; this._render(); }
  getCardSize(){ return 6; }
  static getConfigElement(){ return document.createElement("appliance-climate-card-editor"); }
  static getStubConfig(hass){
    const entity=Object.keys(hass?.states||{}).find(e=>e.startsWith("climate."));
    return {entity:entity||"climate.esempio"};
  }
  _call(service,data){ this._hass.callService("climate",service,data); }
  _fmtTemp(v,lang){
    if(v==null||isNaN(Number(v))) return "—";
    const s=Number(v).toFixed(1);
    return lang==="it"?s.replace(".",","):s;
  }
  _metric(label,value){
    return value==null?"":`<div class="ac-metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
  }
  _friendly(id){
    const st=this._hass.states[id];
    return capFirst(st?.attributes?.friendly_name||id);
  }
  _infoMetric(id){
    const st=this._hass.states[id];
    if(st&&["","none","null"].includes(String(st.state).trim().toLowerCase()))
      return "";
    if(!st||st.state==="unavailable"||st.state==="unknown")
      return this._metric(this._friendly(id),"—");
    const unit=st.attributes?.unit_of_measurement;
    return this._metric(this._friendly(id),
      formatStateValue(st.state,unit,langOf(this._hass)));
  }
  _infoChip(id,t){
    const st=this._hass.states[id];
    const label=esc(this._friendly(id));
    if(!st||st.state==="unavailable"||st.state==="unknown")
      return `<span class="ac-chip">○ ${label}</span>`;
    const on=st.state==="on";
    return `<span class="ac-chip ${on?"good":""}">${on?"●":"○"} ${label}: ${on?t.on:t.offState}</span>`;
  }
  _select(id,label,options,current,labels){
    if(!Array.isArray(options)||options.length<2) return "";
    return `<div class="ac-field"><label>${esc(label)}</label>
      <select data-ac="${id}">${options.map(o=>
        `<option value="${esc(o)}" ${o===current?"selected":""}>${esc(labels[o]||prettyValue(o,langOf(this._hass)))}</option>`).join("")}
      </select></div>`;
  }
  async _showHistory(title,t){
    const end=new Date(), start=new Date(end.getTime()-24*3600*1000);
    const overlay=document.createElement("div");
    overlay.style.cssText="position:fixed;inset:0;z-index:9999;background:rgba(0,0,0,.55);display:flex;align-items:flex-end;justify-content:center";
    overlay.innerHTML=`<div style="background:var(--ha-card-background,var(--card-background-color));color:var(--primary-text-color);width:min(560px,100%);max-height:82vh;overflow:auto;border-radius:18px 18px 0 0;padding:20px;font-family:var(--primary-font-family,Arial,sans-serif)">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <div><div style="font-size:18px;font-weight:750">${esc(title)}</div>
        <div style="font-size:12px;color:var(--secondary-text-color)">Storico accensioni · ultime 24 ore</div></div>
        <button id="ac-hist-close" style="border:0;border-radius:99px;width:34px;height:34px;cursor:pointer;background:var(--secondary-background-color);color:var(--primary-text-color);font-size:16px">✕</button>
      </div><div id="ac-hist-body" style="margin-top:16px;font-size:13px;color:var(--secondary-text-color)">Caricamento…</div></div>`;
    document.body.appendChild(overlay);
    const close=()=>overlay.remove();
    overlay.addEventListener("click",e=>{if(e.target===overlay)close();});
    overlay.querySelector("#ac-hist-close").addEventListener("click",close);
    try{
      /* Niente minimal_response/no_attributes: serve hvac_action, perché
       * lo stato climate resta heat/cool anche da idle sopra/sotto target
       * e lo storico mostrerebbe la zona accesa tutto il giorno. */
      const path=`history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(this._config.entity)}&end_time=${encodeURIComponent(end.toISOString())}`;
      const data=await this._hass.callApi("GET",path);
      const rows=(Array.isArray(data)&&data[0])||[];
      const body=overlay.querySelector("#ac-hist-body");
      if(!rows.length){ body.textContent="Nessun dato nelle ultime 24 ore."; return; }
      const t0=start.getTime(), span=end.getTime()-t0;
      const segs=[]; let onMs=0;
      const ACTIVE=["heating","cooling","drying","fan","preheating","defrosting"];
      for(let i=0;i<rows.length;i++){
        /* last_updated, non last_changed: hvac_action cambia negli
         * attributi mentre lo stato (heat/cool) resta uguale. */
        const stamp=r=>new Date(r.last_updated||r.last_changed).getTime();
        const from=Math.max(t0,stamp(rows[i]));
        const to=i+1<rows.length?stamp(rows[i+1]):end.getTime();
        if(to<=from) continue;
        const action=rows[i].attributes&&rows[i].attributes.hvac_action;
        const on=action?ACTIVE.includes(action)
          :rows[i].state!=="off"&&rows[i].state!=="unavailable"&&rows[i].state!=="unknown";
        if(on) onMs+=to-from;
        const prev=segs[segs.length-1];
        if(prev&&prev.on===on&&prev.to===from) prev.to=to;
        else segs.push({from,to,on,state:action||rows[i].state});
      }
      const bars=segs.map(sg=>{
        const left=((sg.from-t0)/span*100).toFixed(2), width=Math.max(.4,(sg.to-sg.from)/span*100).toFixed(2);
        const fmt=d=>new Date(d).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
        return `<div title="${fmt(sg.from)}–${fmt(sg.to)} ${esc(sg.state)}" style="position:absolute;left:${left}%;width:${width}%;top:0;height:100%;border-radius:4px;background:${sg.on?"#f97316":"var(--divider-color)"};opacity:${sg.on?1:.55}"></div>`;
      }).join("");
      const ticks=[0,6,12,18,24].map(h=>{
        const d=new Date(t0+h*3600*1000);
        return `<span style="position:absolute;left:${h/24*100}%;transform:translateX(-50%)">${d.toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</span>`;
      }).join("");
      const events=segs.filter((sg,i)=>i===0||sg.on!==segs[i-1].on).slice(-12).reverse().map(sg=>{
        const fmt=d=>new Date(d).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
        return `<div style="display:flex;justify-content:space-between;padding:9px 12px;border-radius:12px;background:var(--secondary-background-color);margin-top:7px">
          <span style="color:${sg.on?"#f97316":"inherit"}">${sg.on?"● Acceso":"○ Spento"}</span><strong style="color:var(--primary-text-color)">${fmt(sg.from)}</strong></div>`;
      }).join("");
      const onMin=Math.round(onMs/60000);
      const onLabel=onMin<60?`${onMin} min`
        :`${Math.floor(onMin/60)} h${onMin%60?` ${onMin%60} min`:""}`;
      body.innerHTML=`
        <div style="display:flex;gap:9px">
          <div style="flex:1;background:var(--secondary-background-color);border-radius:14px;padding:11px 13px"><div style="font-size:10px">TEMPO ACCESO</div><strong style="font-size:17px;color:var(--primary-text-color)">${onLabel}</strong></div>
          <div style="flex:1;background:var(--secondary-background-color);border-radius:14px;padding:11px 13px"><div style="font-size:10px">ACCENSIONI</div><strong style="font-size:17px;color:var(--primary-text-color)">${segs.filter((sg,i)=>sg.on&&(i===0||!segs[i-1].on)).length}</strong></div>
        </div>
        <div style="position:relative;height:34px;margin-top:18px;border-radius:8px;background:var(--secondary-background-color);overflow:hidden">${bars}</div>
        <div style="position:relative;height:18px;margin-top:5px;font-size:10px">${ticks}</div>
        ${events}`;
    }catch(err){
      overlay.querySelector("#ac-hist-body").textContent="Storico non disponibile: "+err;
    }
  }

  _render(){
    if(!this._hass||!this._config) return;
    const lang=(this._hass.language||"en").startsWith("it")?"it":"en";
    const st=this._hass.states[this._config.entity];
    const info=Array.isArray(this._config.info_entities)
      ?this._config.info_entities.filter(Boolean):[];
    const sig=amSig([this._config,lang,
      amEntitiesSig(this._hass,[this._config.entity,
        st?.attributes?.power_entity,...info])]);
    if(sig===this._sig) return;
    this._sig=sig;
    const t=CLIMATE_TEXT[lang];
    if(!st){ this.innerHTML=`<ha-card><div style="padding:16px">Entità non trovata: ${esc(this._config.entity)}</div></ha-card>`; return; }
    const attrs=st.attributes||{}, mode=st.state;
    /* hvac_action is the real activity: heat/cool mode stays selected
     * while idle above/below target, with radiator/compressor off.
     * Only the mode buttons keep showing the selected mode. */
    const action=attrs.hvac_action||null;
    const ACTIVE_ACTIONS=["heating","cooling","drying","fan","preheating","defrosting"];
    const isActive=action?ACTIVE_ACTIONS.includes(action):mode!=="off";
    const statusLabel=(action&&t.actionLong[action])||t.modeLong[mode]||mode;
    const color=isActive?(CLIMATE_COLORS[mode]||"#a8adb3"):"#7d838a";
    const illustrationMode=isActive?mode:"off";
    const title=this._config.title||attrs.friendly_name||this._config.entity;
    const current=attrs.current_temperature, target=attrs.temperature;
    const min=Number(attrs.min_temp??16), max=Number(attrs.max_temp??30);
    const pct=current==null||isNaN(Number(current))?0:
      Math.min(100,Math.max(0,(Number(current)-min)/Math.max(1,max-min)*100));
    const CIRC=2*Math.PI*64, offset=CIRC*(1-pct/100);
    const targetOff=mode==="off"||mode==="fan_only"||target==null;
    const display=targetOff?"--°":`${Math.round(Number(target))}°`;
    const order=["off","fan_only","dry","cool","heat","auto","heat_cool"];
    const modes=order.filter(m=>(attrs.hvac_modes||[]).includes(m));
    const infoIds=Array.isArray(this._config.info_entities)
      ?this._config.info_entities.filter(Boolean):[];
    // Niente riquadri di default che duplicano controlli: modalità e
    // target sono già in stato/pill/stepper, ventola e oscillazione
    // nei select (riquadro solo se il select non esiste).
    const powerSt=attrs.power_entity?this._hass.states[attrs.power_entity]:null;
    const metrics=[
      attrs.fan_mode!=null&&!((attrs.fan_modes||[]).length>1)
        ?this._metric(t.fan,t.fanModes[attrs.fan_mode]||attrs.fan_mode):"",
      attrs.swing_mode!=null&&!((attrs.swing_modes||[]).length>1)
        ?this._metric(t.swing,t.swingModes[attrs.swing_mode]||attrs.swing_mode):"",
      ...infoIds.filter(id=>!["binary_sensor","switch"].includes(id.split(".")[0]))
        .map(id=>this._infoMetric(id)),
    ].join("");
    const chips=[
      `<span class="ac-chip" style="background:${color}26;color:${color}">${isActive?"●":"○"} ${esc(statusLabel)}</span>`,
      ...infoIds.filter(id=>["binary_sensor","switch"].includes(id.split(".")[0]))
        .map(id=>this._infoChip(id,t)),
    ].join("");
    const presets=Array.isArray(attrs.preset_modes)?attrs.preset_modes:[];
    const selects=[
      this._select("fan",t.fan,attrs.fan_modes,attrs.fan_mode,t.fanModes),
      this._select("swing",t.swing,attrs.swing_modes,attrs.swing_mode,t.swingModes),
    ].join("");
    this.innerHTML=`
    <ha-card class="ac-card"><style>
      .ac-card{overflow:hidden;border-radius:18px;background:var(--ha-card-background,var(--card-background-color));
        border:1px solid var(--divider-color);box-shadow:var(--ha-card-box-shadow,none);
        color:var(--primary-text-color);font-family:var(--primary-font-family,Arial,sans-serif)}
      .ac-card *{box-sizing:border-box}
      .ac-hero{padding:20px;background:var(--secondary-background-color,#232527)}
      .ac-top{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
      .ac-title{font-size:19px;font-weight:750;letter-spacing:-.3px}
      .ac-status{font-size:12px;color:var(--secondary-text-color);margin-top:4px}
      .ac-pill{font-size:10px;font-weight:750;letter-spacing:.3px;padding:7px 10px;border-radius:99px;
        background:${color}26;color:${color};white-space:nowrap}
      .ac-main{display:grid;grid-template-columns:1.25fr 1fr;align-items:center;gap:8px;margin-top:10px}
      .ac-machine{width:100%;min-width:0}
      .ac-machine svg{width:100%;height:auto;display:block}
      .ac-air{animation:ac-airflow 2.2s ease-in-out infinite}
      .ac-a2{animation-delay:.45s}.ac-a3{animation-delay:.9s}
      @keyframes ac-airflow{0%{transform:translateY(-3px);opacity:.25}50%{opacity:.95}100%{transform:translateY(7px);opacity:.25}}
      .ac-drop{animation:ac-dropfall 1.9s ease-in infinite}
      .ac-d2{animation-delay:.55s}.ac-d3{animation-delay:1.1s}
      @keyframes ac-dropfall{0%{transform:translateY(-4px);opacity:0}35%{opacity:.95}100%{transform:translateY(16px);opacity:0}}
      @media (prefers-reduced-motion:reduce){.ac-air,.ac-drop{animation:none}}
      .ac-ringbox{display:flex;flex-direction:column;align-items:center}
      .ac-ring{position:relative;width:148px;height:148px}
      .ac-ring svg{transform:rotate(-90deg)}
      .ac-ring circle{fill:none;stroke:var(--divider-color);stroke-width:10}
      .ac-ring .value{stroke:${color};stroke-linecap:round;
        stroke-dasharray:${CIRC.toFixed(2)};stroke-dashoffset:${offset.toFixed(2)};
        transition:stroke-dashoffset .6s ease}
      .ac-ringcenter{position:absolute;inset:0;display:flex;flex-direction:column;
        align-items:center;justify-content:center}
      .ac-now{font-size:37px;font-weight:700;line-height:1;font-variant-numeric:tabular-nums}
      .ac-now small{font-size:16px;font-weight:600;color:var(--secondary-text-color)}
      .ac-nowlabel{font-size:9.5px;letter-spacing:.12em;color:var(--secondary-text-color);margin-top:5px}
      .ac-target{margin-top:10px;display:flex;align-items:center;gap:10px;
        background:var(--secondary-background-color);border-radius:99px;padding:5px 6px}
      .ac-target button{width:30px;height:30px;border:0;border-radius:50%;
        background:var(--divider-color);color:var(--primary-text-color);
        font-size:17px;cursor:pointer;line-height:1}
      .ac-target button:disabled{opacity:.35;cursor:default}
      .ac-tval{font-size:14px;font-weight:650;min-width:74px;text-align:center;
        font-variant-numeric:tabular-nums}
      .ac-tval span{display:block;font-size:9px;font-weight:600;letter-spacing:.1em;
        color:var(--secondary-text-color)}
      .ac-details{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin-top:14px}
      .ac-metric{background:var(--secondary-background-color);border-radius:14px;padding:10px 12px;min-width:0}
      .ac-metric span{display:block;color:var(--secondary-text-color);font-size:10px}
      .ac-metric strong{display:block;font-size:13px;margin-top:4px;overflow-wrap:anywhere}
      .ac-chips{display:flex;flex-wrap:wrap;gap:7px;padding:0 18px 15px}
      .ac-chip{font-size:10px;border-radius:99px;padding:7px 10px;
        background:var(--secondary-background-color);color:var(--secondary-text-color)}
      .ac-chip.good{background:rgba(52,211,153,.13);color:var(--success-color,#34d399)}
      .ac-modes{display:grid;grid-template-columns:repeat(${Math.max(1,modes.length)},1fr);
        gap:8px;padding:0 18px 14px}
      .ac-mode{border:0;border-radius:14px;background:var(--secondary-background-color);
        color:var(--secondary-text-color);padding:10px 2px 8px;cursor:pointer;font:inherit;
        display:flex;flex-direction:column;align-items:center;gap:5px}
      .ac-mode svg{width:21px;height:21px}
      .ac-mode span{font-size:10px;font-weight:600}
      .ac-mode.active{color:#fff}
      .ac-mode.active.off{background:var(--primary-text-color);color:var(--ha-card-background,var(--card-background-color))}
      .ac-selects{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:0 18px 18px}
      .ac-field label{display:block;font-size:11px;color:var(--secondary-text-color);margin:0 0 6px 2px}
      .ac-field select:focus{border-color:#4a7d8f}
      .ac-field select{width:100%;border:1px solid var(--divider-color);border-radius:12px;
        padding:12px;background:var(--secondary-background-color,#141516);outline:none;
        color:var(--primary-text-color);font:inherit;font-size:13px}
    </style>
    <section class="ac-hero">
      <div class="ac-top"><div><div class="ac-title">${esc(title)}</div>
        <div class="ac-status">${esc(statusLabel)}</div></div>
        <div style="display:flex;gap:8px;align-items:center">
        <button id="ac-history" title="Storico accensioni" aria-label="Storico accensioni"
          style="border:0;border-radius:99px;padding:7px 11px;cursor:pointer;font:inherit;font-size:10px;font-weight:750;letter-spacing:.3px;background:var(--secondary-background-color);color:var(--secondary-text-color);display:flex;align-items:center;gap:6px">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>STORICO</button>
        <div class="ac-pill">${isActive?"●":"○"} ${esc(statusLabel.toUpperCase())}</div></div></div>
      <div class="ac-main">
        <div class="ac-machine">${(this._config.illustration==="radiator"?radiatorIllustration:climateIllustration)(illustrationMode,color,display,this._uid)}</div>
        <div class="ac-ringbox">
          <div class="ac-ring">
            <svg width="148" height="148" viewBox="0 0 148 148">
              <circle cx="74" cy="74" r="64"/><circle class="value" cx="74" cy="74" r="64"/>
            </svg>
            <div class="ac-ringcenter"><div class="ac-now">${this._fmtTemp(current,lang)}<small> °C</small></div>
              <div class="ac-nowlabel">${t.now}</div></div>
          </div>
          <div class="ac-target">
            <button id="ac-minus" ${targetOff?"disabled":""} aria-label="-">−</button>
            <div class="ac-tval"><span>${t.target}</span>${target==null?"—":this._fmtTemp(target,lang)} °C</div>
            <button id="ac-plus" ${targetOff?"disabled":""} aria-label="+">+</button>
          </div>
        </div>
      </div>
      ${metrics?`<div class="ac-details">${metrics}</div>`:""}
    </section>
    ${chips?`<div class="ac-chips">${chips}</div>`:""}
    ${modes.length?`<div class="ac-modes">${modes.map(m=>
      `<button class="ac-mode ${m} ${mode===m?"active":""}"
        ${mode===m&&m!=="off"?`style="background:${CLIMATE_COLORS[m]||color}"`:""}
        data-mode="${m}">${CLIMATE_ICONS[m]||""}<span>${esc(t.modes[m]||m)}</span></button>`).join("")}
    </div>`:""}
    ${presets.length>1?`<div style="margin:20px 2px 8px;font-size:11px;letter-spacing:1px;color:var(--secondary-text-color)">${esc(t.preset).toUpperCase()}</div><div class="ac-modes" style="grid-template-columns:repeat(${presets.length},1fr)">${presets.map(pr=>
      `<button class="ac-mode ${attrs.preset_mode===pr?"active":""}"
        ${attrs.preset_mode===pr?`style="background:${PRESET_COLORS[pr]||CLIMATE_COLORS[mode]||color}"`:""}
        data-preset="${esc(pr)}">${PRESET_ICONS[pr]||PRESET_ICON_FALLBACK}<span>${esc(presetLabel(t,pr))}</span></button>`).join("")}
    </div>`:""}
    ${selects?`<div class="ac-selects">${selects}</div>`:""}
    </ha-card>`;
    const step=Number(attrs.target_temp_step)||0.5;
    const setTemp=(delta)=>{
      if(target==null) return;
      const value=Math.min(max,Math.max(min,
        Math.round((Number(target)+delta)/step)*step));
      this._call("set_temperature",
        {entity_id:this._config.entity,temperature:Number(value.toFixed(2))});
    };
    const hist=this.querySelector("#ac-history");
    if(hist) hist.addEventListener("click",()=>this._showHistory(title,t));
    const minus=this.querySelector("#ac-minus"), plus=this.querySelector("#ac-plus");
    if(minus) minus.addEventListener("click",()=>setTemp(-step));
    if(plus) plus.addEventListener("click",()=>setTemp(step));
    this.querySelectorAll("[data-preset]").forEach(el=>
      el.addEventListener("click",()=>this._call("set_preset_mode",
        {entity_id:this._config.entity,preset_mode:el.dataset.preset})));
    this.querySelectorAll("[data-mode]").forEach(el=>
      el.addEventListener("click",()=>this._call("set_hvac_mode",
        {entity_id:this._config.entity,hvac_mode:el.dataset.mode})));
    this.querySelectorAll("[data-ac]").forEach(el=>
      el.addEventListener("change",()=>{
        if(el.dataset.ac==="preset") this._call("set_preset_mode",
          {entity_id:this._config.entity,preset_mode:el.value});
        else if(el.dataset.ac==="fan") this._call("set_fan_mode",
          {entity_id:this._config.entity,fan_mode:el.value});
        else this._call("set_swing_mode",
          {entity_id:this._config.entity,swing_mode:el.value});
      }));
  }
}

class ApplianceClimateCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }
  _render() {
    if (!this._hass || !this._config) return;
    this.innerHTML = `
      <div style="display:grid;gap:12px;padding:8px 0">
        <ha-entity-picker label="Entity (climate)" allow-custom-entity></ha-entity-picker>
        <ha-textfield label="Titolo / Title (opzionale)"></ha-textfield>
        <div style="color:var(--secondary-text-color);font-size:.9em">
          info_entities opzionali via YAML (metriche/chip).
        </div>
      </div>`;
    const picker = this.querySelector("ha-entity-picker");
    picker.hass = this._hass;
    picker.includeDomains = ["climate"];
    picker.value = this._config.entity || "";
    picker.addEventListener("value-changed", (ev) => this._changed("entity", ev.detail.value));
    const field = this.querySelector("ha-textfield");
    field.value = this._config.title || "";
    field.addEventListener("input", (ev) => this._changed("title", ev.target.value));
  }
  _changed(key, value) {
    const config = { ...this._config, [key]: value };
    if (!value) delete config[key];
    this.dispatchEvent(new CustomEvent("config-changed",
      { detail: { config }, bubbles: true, composed: true }));
  }
}

try{ if(!customElements.get("appliance-climate-card")) customElements.define("appliance-climate-card",ApplianceClimateCard); }catch(e){}
try{ if(!customElements.get("appliance-climate-card-editor")) customElements.define("appliance-climate-card-editor",ApplianceClimateCardEditor); }catch(e){}
window.customCards.push({
  type: "appliance-climate-card",
  name: "Appliance Climate Card",
  description: "Split illustration, temperature ring, HVAC modes, fan and swing.",
  preview: true,
});

/* Card Casa / gestione carichi: custom:appliance-home-card
 * Config: entity (sensor potenza casa o gestione carichi), title opzionale.
 * Legge attributi power_w/max_power_w/threshold_w/loads dal sensore. */
const HOME_TEXT = {
  it:{title:"Casa",power:"Potenza casa",limit:"Limite contatore",threshold:"Soglia",
    ok:"● OK",over:"● SOPRA SOGLIA",paused:"⏸ CARICHI IN PAUSA",
    running:"in funzione",scheduledLoad:"programmata",pausedLoad:"in pausa (gestione carichi)",resumesBelow:"riprende sotto",estimated:"stimati",measured:"misurati",
    idle:"ferma",off:"spento",priority:"priorità",noLoads:"Nessun carico pausabile",nextNone:"Prossima azione: nessuna",nextPause:"Prossima azione: pausa",nextStop:"Prossima azione: arresto (ultima risorsa)",noRemote:"Smart Control spento",noActive:"Nessun carico in funzione",offCount:"fermi",nextTag:"prossimo in pausa",nextStopTag:"prossimo arresto",order:"Ordine di sacrificio: da sinistra a destra",lastResort:"arrestata solo come ultima risorsa",warnNoPause:"non posso metterla in pausa",ifOver:"se resta sopra soglia",
    unavailable:"Sensore potenza non disponibile"},
  en:{title:"Home",power:"Home power",limit:"Meter limit",threshold:"Threshold",
    ok:"● OK",over:"● OVER THRESHOLD",paused:"⏸ LOADS PAUSED",
    running:"running",scheduledLoad:"scheduled",pausedLoad:"paused (load management)",resumesBelow:"resumes below",estimated:"estimated",measured:"measured",
    idle:"idle",off:"off",priority:"priority",noLoads:"No pausable loads",nextNone:"Next action: none",nextPause:"Next action: pause",nextStop:"Next action: stop (last resort)",noRemote:"Smart Control off",noActive:"No load running",offCount:"off",nextTag:"next to pause",nextStopTag:"next to stop",order:"Sacrifice order: left to right",lastResort:"stopped only as a last resort",warnNoPause:"cannot pause it",ifOver:"if it stays over threshold",
    unavailable:"Power sensor unavailable"},
};
class ApplianceHomeCard extends HTMLElement {
  setConfig(config){
    if(!config.entity) throw new Error("entity obbligatoria / required");
    this._config=config;
    this._sig=null;
  }
  set hass(hass){ this._hass=hass; this._render(); }
  getCardSize(){ return 3; }
  getGridOptions(){ return {columns:"full",rows:"auto",min_columns:6}; }
  static getConfigElement(){ return document.createElement("appliance-home-card-editor"); }
  static getStubConfig(hass){
    const entity=Object.keys(hass?.states||{}).find(
      (id)=>id.startsWith("sensor.")&&id.endsWith("_potenza_casa"))||"sensor.casa_potenza_casa";
    return {entity};
  }
  _t(){ const lang=(this._hass&&this._hass.language||"it").slice(0,2);
    return HOME_TEXT[lang]||HOME_TEXT.en; }
  _render(){
    if(!this._hass||!this._config) return;
    const sig=amSig([this._config,langOf(this._hass),
      amEntitySig(this._hass,this._config.entity)]);
    if(sig===this._sig) return;
    this._sig=sig;
    const t=this._t();
    const st=this._hass.states[this._config.entity];
    const a=(st&&st.attributes)||{};
    const power=a.power_w!=null?a.power_w:(st&&!isNaN(parseFloat(st.state))?parseFloat(st.state):null);
    const max=a.max_power_w||4500, thr=a.threshold_w||max*0.9;
    const loads=a.loads||[];
    const anyPaused=loads.some((l)=>l.paused_by_load_manager);
    const over=power!=null&&power>thr;
    const pill=anyPaused?t.paused:(over?t.over:t.ok);
    const pillColor=anyPaused||over?"#d97706":"#16a34a";
    const pct=power!=null?Math.min(100,Math.max(0,power/max*100)):0;
    const thrPct=Math.min(100,thr/max*100);
    const barColor=over?"#fbbf24":(pct>thrPct*0.85?"#fbbf24":"#34d399");
    const fmt=(w)=>w==null?"—":(w>=1000?(w/1000).toFixed(2)+" kW":Math.round(w)+" W");
    // Ordine di sacrificio: priorita' alta (numero grande) prima.
    const ordered=[...loads].sort((x,y)=>y.priority-x.priority);
    const active=ordered.filter((l)=>l.paused_by_load_manager||l.running||l.scheduled);
    const offCount=loads.length-active.length;
    const next=ordered.find((l)=>l.can_pause&&!l.paused_by_load_manager);
    const nextTxt=next?((next.has_resume_command?t.nextPause:t.nextStop)+" "+next.name+(over?" "+t.ifOver:"")):t.nextNone;
    const chips=active.map((l)=>{
      const paused=l.paused_by_load_manager;
      const state=paused?t.pausedLoad:(l.scheduled?t.scheduledLoad:t.running);
      const color=paused?"#fbbf24":(l.scheduled?"#6fa8bb":"#34d399");
      const icon=l.icon||ICONS[l.appliance_type]||(l.kind==="climate"?ICONS.climate:ICONS.generic);
      const isNext=next&&l===next&&active.length>1;
      const tag=isNext?`<span style="font-size:11px;font-weight:700;color:#fbbf24;border:1px solid #d97706;border-radius:999px;padding:1px 7px;white-space:nowrap">${next.has_resume_command?t.nextTag:t.nextStopTag}</span>`:"";
      const draw=l.current_draw_w!=null?` · ${Math.round(l.current_draw_w)} W`:"";
      return `<span style="display:inline-flex;align-items:center;gap:8px;max-width:100%;box-sizing:border-box;flex-wrap:wrap;background:var(--secondary-background-color);border:1px solid ${isNext?"#d97706":"var(--divider-color)"};${isNext?"background:rgba(217,119,6,.12);":""}border-radius:999px;padding:7px 13px;font-size:15px;${paused?"opacity:.8":""}">
        <span style="width:9px;height:9px;border-radius:50%;background:${color};flex:0 0 9px"></span>
        <ha-icon icon="${esc(icon)}" style="--mdc-icon-size:18px;width:18px;height:18px;color:${color}"></ha-icon>
        <b>${esc(l.name)}</b><span style="color:${color};font-size:13px;font-weight:600">${esc(state)}${draw}</span>${tag}</span>`;
    }).join("");
    const warnings=active.filter((l)=>l.running&&!l.paused_by_load_manager&&l.remote_ok===false)
      .map((l)=>`<div style="color:#fbbf24;font-size:14px">⚠️ ${esc(l.name)}: ${t.noRemote}, ${t.warnNoPause}</div>`).join("");
    const dishwasher=active.find((l)=>l.appliance_type==="dishwasher"&&!l.has_resume_command);
    const orderNote=active.length>1?`<div style="color:var(--secondary-text-color);font-size:12px">${t.order}${dishwasher?" · "+esc(dishwasher.name)+" "+t.lastResort:""}</div>`:"";
    const right=active.length
      ?`<div style="display:flex;flex-wrap:wrap;gap:8px">${chips}</div>${warnings}${orderNote}`
      :`<div style="color:var(--secondary-text-color);font-size:16px">${loads.length?t.noActive:t.noLoads}</div>`;
    this.innerHTML=`<ha-card style="border-radius:18px;overflow:hidden"><div style="padding:18px 22px;display:grid;grid-template-columns:minmax(260px,380px) 1fr;gap:20px 36px;align-items:center" class="am-home-grid">
      <style>@media(max-width:820px){.am-home-grid{grid-template-columns:1fr!important}}</style>
      <div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
          <div style="font-size:1.25em;font-weight:700">${esc(this._config.title||t.title)}</div>
          <span style="background:${pillColor}22;color:${pillColor};border:1px solid ${pillColor};border-radius:999px;padding:2px 10px;font-size:.8em;font-weight:700;white-space:nowrap">${pill}</span>
        </div>
        <div style="display:flex;align-items:baseline;gap:8px;margin-top:10px">
          <span style="font-size:2.5em;font-weight:800;${over?"color:#fbbf24":""}">${power!=null?fmt(power):"—"}</span>
          <span style="color:var(--secondary-text-color)">${t.power}</span>
        </div>
        ${power==null?`<div style="color:#d97706">${t.unavailable}</div>`:""}
        <div style="position:relative;height:14px;border-radius:7px;background:var(--divider-color);margin:10px 0 5px">
          <div style="position:absolute;inset:0;width:${pct}%;border-radius:7px;background:${barColor};transition:width .4s"></div>
          <div title="${t.threshold} ${fmt(thr)}" style="position:absolute;top:-3px;bottom:-3px;left:${thrPct}%;width:3px;background:#f87171;border-radius:2px"></div>
        </div>
        <div style="display:flex;justify-content:space-between;color:var(--secondary-text-color);font-size:.85em">
          <span>${t.threshold} ${fmt(thr)}</span><span>${t.limit} ${fmt(max)}</span>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;min-width:0">
        ${right}
        ${offCount?`<div style="color:var(--secondary-text-color);font-size:14px">+${offCount} ${t.offCount}</div>`:""}
        <div style="border-top:1px solid var(--divider-color);padding-top:10px;color:${over?"#fbbf24":"var(--secondary-text-color)"};font-size:14px">${esc(nextTxt)}</div>
      </div>
    </div></ha-card>`;
  }
}
class ApplianceHomeCardEditor extends HTMLElement {
  setConfig(config){ this._config=config; this._render(); }
  set hass(hass){ this._hass=hass; this._render(); }
  _render(){
    if(!this._hass||!this._config) return;
    this.innerHTML=`<div style="display:grid;gap:12px;padding:8px 0">
      <ha-entity-picker label="Entity (sensor potenza casa)" allow-custom-entity></ha-entity-picker>
      <ha-textfield label="Titolo / Title (opzionale)"></ha-textfield></div>`;
    const picker=this.querySelector("ha-entity-picker");
    picker.hass=this._hass; picker.includeDomains=["sensor"];
    picker.value=this._config.entity||"";
    picker.addEventListener("value-changed",(ev)=>this._changed("entity",ev.detail.value));
    const field=this.querySelector("ha-textfield");
    field.value=this._config.title||"";
    field.addEventListener("input",(ev)=>this._changed("title",ev.target.value));
  }
  _changed(key,value){
    const config={...this._config,[key]:value};
    if(!value) delete config[key];
    this.dispatchEvent(new CustomEvent("config-changed",
      {detail:{config},bubbles:true,composed:true}));
  }
}
try{ if(!customElements.get("appliance-home-card")) customElements.define("appliance-home-card",ApplianceHomeCard); }catch(e){}
try{ if(!customElements.get("appliance-home-card-editor")) customElements.define("appliance-home-card-editor",ApplianceHomeCardEditor); }catch(e){}
window.customCards.push({
  type:"appliance-home-card",
  name:"Appliance Home Card",
  description:"Home power vs meter limit, load-management paused/running loads.",
  preview:true,
});

class ApplianceCoverCard extends HTMLElement {
  setConfig(config){ if(!config.entity) throw new Error("entity required"); this._config=config; this._sig=null; this._render(); }
  set hass(hass){ this._hass=hass; this._render(); }
  getCardSize(){ return 4; }
  static getConfigElement(){ return document.createElement("appliance-cover-card-editor"); }
  static getStubConfig(hass){
    const entity=Object.keys(hass?.states||{}).find(e=>e.startsWith("cover."));
    return {entity:entity||"cover.esempio"};
  }
  disconnectedCallback(){ if(this._raf) cancelAnimationFrame(this._raf); this._raf=null; }
  _call(service){ this._hass.callService("cover",service,{entity_id:this._config.entity}); }
  _duration(st){
    const v=Number((st&&st.attributes.transition_duration) ?? this._config.transition_duration ?? 20);
    return v>0?v:20;
  }
  _render(){
    if(!this._hass||!this._config) return;
    const st=this._hass.states[this._config.entity];
    const state=st?st.state:"unavailable";
    const dur=this._duration(st);
    // Firma: ricostruisci il DOM solo se cambia stato/inizio movimento,
    // altrimenti gli aggiornamenti hass riavvierebbero l'animazione.
    const sig=amSig([this._config,state,st?st.last_changed:"",
      st?st.attributes?.friendly_name:"",dur,
      st?st.attributes.supported_features:""]);
    if(sig===this._sig) return;
    this._sig=sig;
    if(this._raf) cancelAnimationFrame(this._raf);
    const title=this._config.name||(st&&st.attributes.friendly_name)||this._config.entity;
    const moving=state==="opening"||state==="closing";
    const open=state==="open"||state==="opening";
    const canStop=!!(st&&((st.attributes.supported_features||0)&8));
    const labels={open:"Aperta",closed:"Chiusa",opening:"In apertura…",closing:"In chiusura…",
      unavailable:"Non disponibile",unknown:"Sconosciuto"};
    const chipColor=moving?"#fbbf24":(open?"#f87171":"#34d399");
    const btn=(svc,label,bg,fg,dis)=>`<button data-cover="${svc}" ${dis?"disabled":""} style="border:0;border-radius:14px;padding:10px 6px;cursor:${dis?"default":"pointer"};font:inherit;font-weight:700;font-size:17px;opacity:${dis?.55:1};background:${bg};color:${fg}">${label}</button>`;
    const grey="var(--secondary-background-color)", greyFg="var(--secondary-text-color)";
    const svgId=Math.random().toString(36).slice(2,8);
    this.innerHTML=`<ha-card style="border-radius:18px;padding:18px">
      <div style="display:flex;justify-content:space-between;align-items:flex-start">
        <div><div style="font-size:19px;font-weight:750">${esc(title)}</div>
        <div id="ac-sub" style="font-size:12px;color:var(--secondary-text-color);margin-top:3px">${labels[state]||esc(state)}</div></div>
        <span id="ac-chip" style="border-radius:99px;padding:7px 11px;font-size:10px;font-weight:750;letter-spacing:.3px;background:var(--secondary-background-color);color:${chipColor}">● ${(labels[state]||state).toUpperCase()}</span>
      </div>
      <div style="display:grid;grid-template-columns:1.35fr .85fr;gap:14px;align-items:stretch;margin-top:12px">
        <div style="display:flex;align-items:center">
          <svg viewBox="0 0 320 220" role="img" aria-label="${esc(title)}" style="width:100%;height:210px">
            <defs>
              <linearGradient id="ac-door-${svgId}" x1="0" x2="1"><stop offset="0" stop-color="#9fb0c5"/><stop offset=".22" stop-color="#f8fafc"/><stop offset=".58" stop-color="#dbe4f0"/><stop offset="1" stop-color="#7c8da6"/></linearGradient>
              <linearGradient id="ac-interior-${svgId}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a0e16"/><stop offset="1" stop-color="#1a2334"/></linearGradient>
              <clipPath id="ac-garage-clip-${svgId}"><rect x="62" y="42" width="196" height="138" rx="7"/></clipPath>
            </defs>
            <rect x="52" y="32" width="216" height="158" rx="10" fill="#3b4a61"/>
            <g clip-path="url(#ac-garage-clip-${svgId})">
              <rect x="62" y="42" width="196" height="138" fill="url(#ac-interior-${svgId})"/>
              <path d="M62 180 L104 142 H216 L258 180 Z" fill="#131a26"/>
              <g aria-label="Scaffali e scatole">
                <rect x="76" y="86" width="72" height="66" rx="3" fill="#1b2434" stroke="#33415c" stroke-width="2"/>
                <path d="M76 108 H148 M76 130 H148" stroke="#33415c" stroke-width="3"/>
                <rect x="82" y="92" width="26" height="14" rx="2" fill="#b45309"/><rect x="112" y="94" width="30" height="12" rx="2" fill="#475569"/>
                <rect x="84" y="114" width="34" height="14" rx="2" fill="#7c5a2e"/><rect x="122" y="116" width="20" height="12" rx="2" fill="#0f766e"/>
                <rect x="82" y="136" width="28" height="14" rx="2" fill="#334155"/><rect x="114" y="134" width="30" height="16" rx="2" fill="#92400e"/>
                <rect x="196" y="118" width="44" height="34" rx="3" fill="#7c5a2e"/>
                <path d="M196 130 H240 M218 118 V152" stroke="#5b421f" stroke-width="3"/>
                <rect x="206" y="98" width="32" height="20" rx="3" fill="#475569"/>
              </g>
              <g id="ac-panels">
              ${[0,1,2,3].map(i=>`<g><rect x="66" y="${46+i*34}" width="188" height="32" rx="5" fill="url(#ac-door-${svgId})"/>
                <rect x="66" y="${46+i*34}" width="188" height="8" rx="4" fill="#fff" opacity=".7"/>
                <rect x="66" y="${72+i*34}" width="188" height="3" fill="#8ea2ba"/>
                ${i===0?[0,1,2,3].map(j=>`<rect x="${82+j*45}" y="54" width="34" height="16" rx="3" fill="#7dd3fc" stroke="#e0f2fe" stroke-width="2"/>`).join(""):""}
                ${i===3?`<rect x="146" y="160" width="28" height="6" rx="3" fill="#475569"/>`:""}</g>`).join("")}
              </g>
            </g>
            <rect x="52" y="186" width="216" height="5" rx="2.5" fill="${chipColor}"/>
          </svg>
        </div>
        <div style="display:grid;grid-template-rows:repeat(${canStop?3:2},1fr);gap:9px">
          ${btn("open_cover","▲ Apri",open?grey:"rgba(248,113,113,.16)",open?greyFg:"var(--error-color,#f87171)",open||moving)}
          ${canStop?btn("stop_cover","■ Stop",grey,"var(--primary-text-color)",!moving):""}
          ${btn("close_cover","▼ Chiudi",open&&!moving?"rgba(52,211,153,.16)":grey,open&&!moving?"var(--success-color,#34d399)":greyFg,!open||moving)}
        </div>
      </div></ha-card>`;
    this.querySelectorAll("[data-cover]").forEach(el=>el.addEventListener("click",()=>this._call(el.dataset.cover)));
    // Posizione pannelli sincronizzata al tempo reale trascorso da
    // last_changed: riaprendo la plancia a metà movimento non riparte da 0.
    const panels=this.querySelector("#ac-panels");
    const chip=this.querySelector("#ac-chip"), sub=this.querySelector("#ac-sub");
    const ease=t=>t<.5?2*t*t:1-Math.pow(-2*t+2,2)/2;
    if(!moving){
      panels.setAttribute("transform",`translate(0 ${open?-104:0})`);
      return;
    }
    const t0=st&&st.last_changed?Date.parse(st.last_changed):Date.now();
    const tick=()=>{
      const elapsed=(Date.now()-t0)/1000;
      const frac=Math.min(1,Math.max(0,elapsed/dur));
      const prog=state==="opening"?ease(frac):1-ease(frac);
      panels.setAttribute("transform",`translate(0 ${-104*prog})`);
      const left=Math.max(0,Math.ceil(dur-elapsed));
      const word=state==="opening"?"IN APERTURA…":"IN CHIUSURA…";
      chip.textContent=`● ${word} ${left} s`;
      sub.textContent=`${state==="opening"?"Apertura":"Chiusura"} · ${left} s rimanenti`;
      if(frac<1) this._raf=requestAnimationFrame(tick);
    };
    tick();
  }
}
try{ if(!customElements.get("appliance-cover-card")) customElements.define("appliance-cover-card",ApplianceCoverCard); }catch(e){}

class ApplianceCoverCardEditor extends HTMLElement {
  setConfig(config){ this._config=config; this._render(); }
  set hass(hass){ this._hass=hass; this._render(); }
  _render(){
    if(!this._hass||!this._config) return;
    this.innerHTML=`<div style="display:grid;gap:12px;padding:8px 0">
      <ha-entity-picker label="Entity (cover)" allow-custom-entity></ha-entity-picker>
      <ha-textfield label="Nome / Name (opzionale)"></ha-textfield>
      <ha-textfield label="Durata movimento (s, opzionale)" type="number" min="1"></ha-textfield></div>`;
    const picker=this.querySelector("ha-entity-picker");
    picker.hass=this._hass; picker.includeDomains=["cover"];
    picker.value=this._config.entity||"";
    picker.addEventListener("value-changed",(ev)=>this._changed("entity",ev.detail.value));
    const [nameField,durField]=this.querySelectorAll("ha-textfield");
    nameField.value=this._config.name||"";
    nameField.addEventListener("input",(ev)=>this._changed("name",ev.target.value));
    durField.value=this._config.transition_duration??"";
    durField.addEventListener("input",(ev)=>{
      const v=Number(ev.target.value);
      this._changed("transition_duration",ev.target.value&&v>0?v:"");
    });
  }
  _changed(key,value){
    const config={...this._config,[key]:value};
    if(value===""||value==null) delete config[key];
    this.dispatchEvent(new CustomEvent("config-changed",
      {detail:{config},bubbles:true,composed:true}));
  }
}
try{ if(!customElements.get("appliance-cover-card-editor")) customElements.define("appliance-cover-card-editor",ApplianceCoverCardEditor); }catch(e){}
window.customCards = window.customCards || [];
if(!window.customCards.some(c=>c.type==="appliance-cover-card")) window.customCards.push({
  type:"appliance-cover-card",
  name:"Appliance Cover Card",
  description:"Basculante/cancello: illustrazione che si alza e abbassa, stato e pulsanti Apri/Stop/Chiudi.",
  preview:true,
});
