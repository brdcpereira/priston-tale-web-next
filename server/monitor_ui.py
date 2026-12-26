MONITOR_HTML = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PT Monitor</title>
<style>
:root{--bg:#0a0d12;--panel:#11161f;--panel2:#151c27;--line:#243041;--fg:#e6edf5;--dim:#8da0b8;--ok:#54d18c;--warn:#f1b65b;--bad:#f26d6d;--blue:#6ea8fe;--mono:ui-monospace,SFMono-Regular,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(1200px 700px at 85% -10%,#162536 0,var(--bg) 55%);color:var(--fg);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;min-height:100vh}
.shell{width:min(1180px,100% - 32px);margin:0 auto;padding:28px 0 40px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:20px;flex-wrap:wrap}
.eyebrow{font:600 11px/1.2 var(--mono);letter-spacing:.16em;text-transform:uppercase;color:var(--dim)}
h1{margin:6px 0 4px;font-size:clamp(24px,4vw,38px);letter-spacing:-.03em}
h2{margin:0;font-size:16px}
.muted{color:var(--dim)}
.top-actions,.toolbar,.log-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.toolbar{margin:22px 0 18px}
.pill{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:4px 10px;font:600 11px/1.2 var(--mono);white-space:nowrap}
.pill:before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.pill-ok{color:var(--ok);border-color:#24523b;background:#10251b}
.pill-warn{color:var(--warn);border-color:#5a4520;background:#251d0f}
.pill-bad{color:var(--bad);border-color:#5d2b2b;background:#281414}
.pill-off{color:var(--dim);background:#141a22}
.btn{appearance:none;border:1px solid var(--line);background:var(--panel2);color:var(--fg);border-radius:8px;padding:8px 12px;font:600 12px/1.2 system-ui,sans-serif;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;transition:.15s border-color,.15s background}
.btn:hover{border-color:#3d5068;background:#1b2533}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn-primary{background:#173826;border-color:#2e7250;color:#b8f5d3}
.btn-danger:hover{border-color:#8f4141;background:#2c1717;color:#ffb3b3}
.btn-small{padding:6px 9px;font-size:11px}
.process-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:14px}
.process-card,.panel{background:linear-gradient(180deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:0 18px 50px #0005}
.process-card{position:relative;overflow:hidden}
.process-card:before{content:"";position:absolute;inset:0 auto 0 0;width:3px;background:var(--line)}
.process-card.is-running:before{background:var(--ok)}
.process-card.is-crashed:before,.process-card.is-error:before{background:var(--bad)}
.process-card.is-exited:before{background:var(--warn)}
.process-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.process-meta{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:14px 0}
.process-meta div,.metric{background:#0d1219;border:1px solid #1d2837;border-radius:9px;padding:8px}
.process-meta span,.metric-label{display:block;color:var(--dim);font-size:10px;text-transform:uppercase;letter-spacing:.08em;margin-bottom:3px}
.process-meta strong,.metric strong{font:600 13px/1.2 var(--mono)}
.port-list{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:13px}
.port{font:600 10px/1 var(--mono);border:1px solid var(--line);border-radius:6px;padding:5px 7px;color:var(--dim)}
.port-on{color:var(--ok);border-color:#24523b;background:#10251b}
.port-off{color:var(--bad);border-color:#5d2b2b;background:#281414}
.process-actions{display:flex;gap:6px;flex-wrap:wrap}
.process-actions .btn{flex:1;min-width:76px}
.metrics-panel,.logs-panel{margin-top:14px}
.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.metric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.metric-sub{display:block;color:var(--dim);font-size:11px;margin-top:3px}
.chart-wrap{position:relative;margin-top:12px;background:#0b1017;border:1px solid #1d2837;border-radius:10px;padding:10px 10px 4px}
.chart-wrap canvas{display:block;width:100%;height:120px}
.legend{display:flex;gap:16px;color:var(--dim);font-size:11px;justify-content:flex-end;padding:4px 2px 2px}
.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}
.log-tools input[type=search],.log-tools select{background:#0b1017;border:1px solid var(--line);color:var(--fg);border-radius:7px;padding:6px 8px;font:12px var(--mono);outline:none}
.log-tools input[type=search]{width:190px}
.check{display:inline-flex;align-items:center;gap:5px;color:var(--dim);font-size:12px}
.logs{background:#080c11;border:1px solid #1d2837;border-radius:10px;height:300px;overflow:auto;padding:8px 10px;font:11px/1.55 var(--mono)}
.log-line{display:flex;gap:8px;white-space:pre-wrap;word-break:break-word;padding:1px 0}
.log-time{color:#52657c;flex:none}
.log-source{color:#7f9cc0;flex:none;min-width:44px}
.log-line.level-error .log-text{color:#ff9b9b}
.log-line.level-warn .log-text{color:#ffd08a}
.log-line.level-debug .log-text{color:#77889d}
.log-line.level-info .log-text{color:#c9d6e5}
.log-empty{color:var(--dim);padding:10px}
#toast{position:fixed;right:20px;bottom:20px;background:#182131;border:1px solid #31445c;color:var(--fg);border-radius:10px;padding:10px 14px;box-shadow:0 12px 40px #0008;opacity:0;transform:translateY(8px);transition:.2s;pointer-events:none;max-width:min(380px,80vw)}
#toast.show{opacity:1;transform:none}
#toast.bad{border-color:#713636;color:#ffc1c1}
.world-panel{margin-top:14px}
.world-panel textarea{width:100%;min-height:240px;background:#080c11;color:var(--fg);border:1px solid #1d2837;border-radius:10px;padding:10px;font:11px/1.5 var(--mono);resize:vertical}
.world-actions{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
.world-hint{font-size:12px;margin:0 0 8px}
.audit-panel{margin-top:14px}
.audit-json{margin:0;max-height:300px;overflow:auto;background:#080c11;border:1px solid #1d2837;border-radius:10px;padding:10px;font:11px/1.55 var(--mono);color:#c9d6e5;white-space:pre-wrap;word-break:break-word}
footer{margin-top:18px;font-size:12px}
@media(max-width:560px){.process-meta{grid-template-columns:repeat(2,1fr)}.log-tools input[type=search]{width:130px}.shell{padding-top:18px}}
</style>
</head>
<body>
<div class="shell">
<header class="top">
<div><div class="eyebrow">Priston Tale</div><h1>Central de controle</h1><p class="muted" id="subtitle">Iniciando monitoramento...</p></div>
<div class="top-actions"><span id="overall" class="pill pill-off">Verificando</span><a id="open-api-ui" class="btn" href="/app/" target="_blank" rel="noopener" title="Abrir o cliente HTML simples que consome a API local">Abrir HTML</a><a id="open-game" class="btn btn-primary" href="#" target="_blank" rel="noopener">Abrir jogo</a></div>
</header>
<section class="toolbar">
<button class="btn" data-action="start_all" type="button">Iniciar tudo</button>
<button class="btn" data-action="restart_all" type="button">Reiniciar tudo</button>
<button class="btn btn-danger" data-action="stop_all" type="button">Parar tudo</button>
<span class="muted" id="host-info"></span>
</section>
<section id="processes" class="process-grid"></section>
<section class="panel world-panel">
<div class="panel-head"><h2>Mundo (NPCs e monstros)</h2><span class="muted" id="world-path"></span></div>
<p class="muted world-hint">Edite o catálogo em JSON, salve e reinicie o servidor para aplicar os spawns.</p>
<textarea id="world-json" spellcheck="false" aria-label="Catálogo do mundo em JSON"></textarea>
<div class="world-actions"><button class="btn btn-small" id="world-load" type="button">Recarregar</button><button class="btn btn-small btn-primary" id="world-save" type="button">Salvar</button><button class="btn btn-small" type="button" data-process="server" data-action="restart">Reiniciar servidor</button></div>
</section>
<section class="panel audit-panel">
<div class="panel-head"><h2>Auditoria</h2><span class="muted" id="audit-path"></span></div>
<div class="log-tools"><select id="audit-source"><option value="drops">Drops/loja/troca/armazém</option><option value="recovery">Recuperação</option><option value="movement">Movimento</option><option value="rates">Rates (ataque/pacotes)</option></select><button class="btn btn-small" id="audit-refresh" type="button">Atualizar</button></div>
<pre id="audit-json" class="audit-json">Carregando...</pre>
</section>
<section class="panel admin-panel">
  <div class="panel-head">
    <h2>Administração do Servidor</h2>
    <span class="muted" id="admin-status">Pronto</span>
  </div>
  <p class="muted world-hint">Executa um comando de chat como o personagem admin configurado (<code>admin_client.json</code> na pasta de dados do servidor, ou <code>PT_ADMIN_USER</code>/<code>PT_ADMIN_PASSWORD</code>/<code>PT_ADMIN_CHARACTER</code>). O <code>/</code> inicial &eacute; opcional; sem ele o comando &eacute; enviado como comando. O servidor precisa estar rodando.</p>
  <div class="log-tools">
    <input id="admin-command" type="text" placeholder="Ex: /time, /user, /pos, /MakeMeLevel 100, /GiveMeMoney! 50000" />
    <button class="btn btn-primary btn-small" id="admin-exec" type="button">Executar</button>
    <button class="btn btn-small" id="admin-clear" type="button">Limpar</button>
  </div>
  <pre id="admin-output" class="audit-json">Resultado aparecerá aqui...</pre>
</section>
<section class="panel metrics-panel">
<div class="panel-head"><h2>Recursos</h2><span class="muted" id="metric-note"></span></div>
<div class="metric-grid">
<div class="metric"><span class="metric-label">CPU do host</span><strong id="host-cpu">-</strong></div>
<div class="metric"><span class="metric-label">Memoria do host</span><strong id="host-mem">-</strong><span class="metric-sub" id="host-mem-sub"></span></div>
<div class="metric"><span class="metric-label">Carga</span><strong id="load-avg">-</strong></div>
<div class="metric"><span class="metric-label">Monitor</span><strong id="monitor-uptime">-</strong></div>
</div>
<div class="chart-wrap"><canvas id="chart" height="120"></canvas><div class="legend"><span><i style="background:#54d18c"></i>CPU %</span><span><i style="background:#6ea8fe"></i>Memoria %</span></div></div>
</section>
<section class="panel logs-panel">
<div class="panel-head"><h2>Logs ao vivo</h2>
<div class="log-tools"><select id="source-filter"><option value="">Todos</option><option value="server">Servidor</option><option value="site">Site</option></select><input id="log-search" type="search" placeholder="Filtrar texto"><label class="check"><input type="checkbox" id="pause-logs"> Pausar</label><button class="btn btn-small" id="clear-logs" type="button">Limpar tela</button></div>
</div>
<div id="logs" class="logs" aria-live="polite"></div>
</section>
<footer class="muted" id="footer">Painel local</footer>
</div>
<div id="toast"></div>
<script>
const $=id=>document.getElementById(id);
const state={lastSeq:0,logs:[],busy:false,history:[]};
const STATUS_LABEL={running:"Executando",stopped:"Parado",exited:"Encerrado",crashed:"Falhou",error:"Erro"};
const STATUS_CLASS={running:"pill-ok",stopped:"pill-off",exited:"pill-warn",crashed:"pill-bad",error:"pill-bad"};
let toastTimer=0;
function toast(message,bad){
  const el=$("toast");
  el.textContent=message;
  el.classList.toggle("bad",!!bad);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>el.classList.remove("show"),2800);
}
function esc(value){
  return String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
}
function fmtDuration(seconds){
  if(!Number.isFinite(seconds)||seconds<=0)return "-";
  const s=Math.floor(seconds),h=Math.floor(s/3600),m=Math.floor((s%3600)/60),r=s%60;
  if(h>0)return h+"h "+String(m).padStart(2,"0")+"m";
  if(m>0)return m+"m "+String(r).padStart(2,"0")+"s";
  return r+"s";
}
function fmtTime(epoch){
  return new Date(epoch*1000).toLocaleTimeString("pt-BR",{hour12:false});
}
function fmtNumber(value,suffix){
  if(value===null||value===undefined||!Number.isFinite(Number(value)))return "-";
  return Number(value).toFixed(1)+suffix;
}
function renderProcesses(processes){
  $("processes").innerHTML=processes.map(p=>{
    const status=p.status||"stopped";
    const label=STATUS_LABEL[status]||status;
    const ports=(p.ports||[]).map(port=>`<span class="port ${port.listening?"port-on":"port-off"}">${port.port} ${port.listening?"aberta":"fechada"}</span>`).join("");
    const running=status==="running";
    return `<article class="process-card is-${esc(status)}">
      <div class="process-head"><div><div class="eyebrow">${esc(p.id)}</div><h2>${esc(p.label)}</h2></div><span class="pill ${STATUS_CLASS[status]||"pill-off"}">${esc(label)}</span></div>
      <div class="process-meta"><div><span>PID</span><strong>${p.pid??"-"}</strong></div><div><span>Uptime</span><strong>${fmtDuration(p.uptimeSeconds)}</strong></div><div><span>CPU</span><strong>${fmtNumber(p.cpuPercent,"%")}</strong></div><div><span>RAM</span><strong>${fmtNumber(p.rssMb," MB")}</strong></div></div>
      <div class="port-list">${ports}</div>
      <div class="process-actions"><button class="btn btn-small" type="button" data-process="${esc(p.id)}" data-action="start" ${running?"disabled":""}>Iniciar</button><button class="btn btn-small" type="button" data-process="${esc(p.id)}" data-action="restart">Reiniciar</button><button class="btn btn-small btn-danger" type="button" data-process="${esc(p.id)}" data-action="stop" ${running?"":"disabled"}>Parar</button></div>
    </article>`;
  }).join("");
}
function drawChart(){
  const canvas=$("chart"),rect=canvas.getBoundingClientRect();
  if(rect.width<=0)return;
  const dpr=window.devicePixelRatio||1;
  const w=Math.max(1,Math.floor(rect.width*dpr)),h=Math.max(1,Math.floor(rect.height*dpr));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const ctx=canvas.getContext("2d");
  ctx.clearRect(0,0,w,h);
  const pad=8*dpr,plotW=w-pad*2,plotH=h-pad*2;
  ctx.strokeStyle="#1d2837";
  ctx.lineWidth=1*dpr;
  for(let i=0;i<=4;i++){
    const y=pad+plotH*i/4;
    ctx.beginPath();ctx.moveTo(pad,y);ctx.lineTo(w-pad,y);ctx.stroke();
  }
  const points=state.history;
  if(points.length<2)return;
  const drawLine=(key,color)=>{
    ctx.beginPath();
    points.forEach((point,index)=>{
      const x=pad+plotW*index/(points.length-1);
      const value=Math.max(0,Math.min(100,Number(point[key])||0));
      const y=pad+plotH*(1-value/100);
      if(index===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
    });
    ctx.strokeStyle=color;
    ctx.lineWidth=2*dpr;
    ctx.lineJoin="round";
    ctx.lineCap="round";
    ctx.stroke();
  };
  drawLine("mem", "#6ea8fe");
  drawLine("cpu", "#54d18c");
}
function updateStatus(data){
  const processes=data.processes||[];
  renderProcesses(processes);
  const running=processes.filter(p=>p.status==="running").length;
  const overall=$("overall");
  if(data.healthy){
    overall.className="pill pill-ok";
    overall.textContent="Operacional";
  }else if(running>0){
    overall.className="pill pill-warn";
    overall.textContent="Parcial";
  }else{
    overall.className="pill pill-bad";
    overall.textContent="Parado";
  }
  $("subtitle").textContent="Host "+data.host+" | monitor ativo ha "+fmtDuration(data.uptimeSeconds);
  $("host-info").textContent="Processos ativos: "+running+"/"+processes.length;
  $("footer").textContent="Atualizado em "+fmtTime(data.now)+" | "+location.origin;
  const siteUrl=data.links&&data.links.site;
  const link=$("open-game");
  if(siteUrl){link.href=siteUrl;link.removeAttribute("disabled");}
  else{link.href="#";link.setAttribute("disabled","disabled");}
  const system=data.system||{};
  $("host-cpu").textContent=fmtNumber(system.cpuPercent,"%");
  $("host-mem").textContent=fmtNumber(system.memoryPercent,"%");
  $("host-mem-sub").textContent=system.memoryTotalMb?fmtNumber(system.memoryUsedMb," MB")+" / "+fmtNumber(system.memoryTotalMb," MB"):"";
  $("load-avg").textContent=(system.loadAverage||[]).map(v=>Number(v).toFixed(2)).join(" ")||"-";
  $("monitor-uptime").textContent=fmtDuration(data.uptimeSeconds);
  $("metric-note").textContent=fmtTime(data.now);
  state.history.push({cpu:system.cpuPercent??0,mem:system.memoryPercent??0});
  if(state.history.length>90)state.history.shift();
  drawChart();
}
function renderLogs(){
  const container=$("logs");
  const source=$("source-filter").value;
  const search=$("log-search").value.trim().toLowerCase();
  const entries=state.logs.filter(entry=>(!source||entry.source===source)&&(!search||entry.text.toLowerCase().includes(search)));
  const nearBottom=container.scrollHeight-container.scrollTop-container.clientHeight<80;
  container.textContent="";
  if(!entries.length){
    const empty=document.createElement("div");
    empty.className="log-empty";
    empty.textContent="Nenhum log para exibir.";
    container.appendChild(empty);
    return;
  }
  const fragment=document.createDocumentFragment();
  entries.forEach(entry=>{
    const line=document.createElement("div");
    line.className="log-line level-"+(entry.level||"info");
    const time=document.createElement("span");
    time.className="log-time";
    time.textContent=fmtTime(entry.time);
    const sourceEl=document.createElement("span");
    sourceEl.className="log-source";
    sourceEl.textContent=entry.source;
    const text=document.createElement("span");
    text.className="log-text";
    text.textContent=entry.text;
    line.append(time,sourceEl,text);
    fragment.appendChild(line);
  });
  container.appendChild(fragment);
  if(nearBottom)container.scrollTop=container.scrollHeight;
}
async function refreshStatus(){
  try{
    const response=await fetch("/api/status",{cache:"no-store"});
    if(!response.ok)throw new Error("HTTP "+response.status);
    updateStatus(await response.json());
  }catch(error){
    const overall=$("overall");
    overall.className="pill pill-bad";
    overall.textContent="Sem conexao";
    $("subtitle").textContent="Falha ao consultar o painel: "+error.message;
  }
}
async function refreshLogs(){
  if($("pause-logs").checked)return;
  try{
    const response=await fetch("/api/logs?after="+state.lastSeq+"&limit=300",{cache:"no-store"});
    if(!response.ok)throw new Error("HTTP "+response.status);
    const data=await response.json();
    const entries=data.entries||[];
    if(entries.length){
      state.logs.push(...entries);
      if(state.logs.length>1200)state.logs=state.logs.slice(-1200);
      state.lastSeq=entries[entries.length-1].seq;
      renderLogs();
    }
    if(!state.logs.length)renderLogs();
  }catch(error){
    toast("Erro nos logs: "+error.message,true);
  }
}
async function runAction(action,target){
  if(state.busy)return;
  state.busy=true;
  document.querySelectorAll("[data-action]").forEach(button=>button.disabled=true);
  try{
    const body={action};
    if(target)body.target=target;
    const response=await fetch("/api/action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const data=await response.json();
    if(!response.ok||data.ok===false){
      const detail=data.error||Object.values(data.results||{}).map(item=>item.error).filter(Boolean).join("; ")||("HTTP "+response.status);
      toast("Falha: "+detail,true);
    }else{
      toast("Acao concluida: "+action);
    }
    await refreshStatus();
    await refreshLogs();
  }catch(error){
    toast("Falha na acao: "+error.message,true);
  }finally{
    state.busy=false;
    document.querySelectorAll(".toolbar [data-action]").forEach(button=>button.disabled=false);
    await refreshStatus();
  }
}
document.addEventListener("click",event=>{
  const button=event.target.closest("[data-action]");
  if(!button)return;
  runAction(button.dataset.action,button.dataset.process||null);
});
async function loadWorld(){
  try{
    const response=await fetch("/api/world",{cache:"no-store"});
    const data=await response.json();
    if(!response.ok||data.ok===false)throw new Error(data.error||("HTTP "+response.status));
    $("world-path").textContent=data.path||"catálogo padrão (sem arquivo)";
    $("world-json").value=JSON.stringify({version:1,npcs:data.catalog||[]},null,2);
  }catch(error){
    toast("Erro ao carregar mundo: "+error.message,true);
  }
}
async function saveWorld(){
  let parsed;
  try{
    parsed=JSON.parse($("world-json").value);
  }catch(error){
    toast("JSON inválido: "+error.message,true);
    return;
  }
  try{
    const response=await fetch("/api/world",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(parsed)});
    const data=await response.json();
    if(!response.ok||data.ok===false)throw new Error(data.error||("HTTP "+response.status));
    toast("Mundo salvo. Reinicie o servidor para aplicar.");
    await loadWorld();
  }catch(error){
    toast("Falha ao salvar mundo: "+error.message,true);
  }
}
$("world-load").addEventListener("click",loadWorld);
$("world-save").addEventListener("click",saveWorld);
loadWorld();
async function loadAudit(){
  const source=$("audit-source").value;
  try{
    const response=await fetch("/api/audit?name="+encodeURIComponent(source)+"&limit=100",{cache:"no-store"});
    const data=await response.json();
    if(!response.ok||data.ok===false)throw new Error(data.error||("HTTP "+response.status));
    $("audit-path").textContent=data.path||"";
    const entries=data.entries||[];
    $("audit-json").textContent=entries.length?entries.map(entry=>JSON.stringify(entry,null,1)).join(String.fromCharCode(10)):"Nenhum registro.";
  }catch(error){
    $("audit-json").textContent="Erro: "+error.message;
  }
}
$("audit-refresh").addEventListener("click",loadAudit);
$("audit-source").addEventListener("change",loadAudit);
loadAudit();
$("source-filter").addEventListener("change",renderLogs);
$("log-search").addEventListener("input",renderLogs);
$("clear-logs").addEventListener("click",()=>{state.logs=[];renderLogs();});

async function execAdminCommand() {
  const command = $("admin-command").value.trim();
  if (!command) return;
  const btn = $("admin-exec");
  const output = $("admin-output");
  const status = $("admin-status");
  btn.disabled = true;
  status.textContent = "Executando...";
  output.textContent = "Enviando comando...";
  try {
    const response = await fetch("/api/admin", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({command}),
    });
    const data = await response.json();
    if (data.ok) {
      const lines = Array.isArray(data.lines) ? data.lines.filter(Boolean) : [];
      output.textContent = lines.length ? lines.join("\\n") : (data.response || "Comando executado sem resposta.");
      status.textContent = "OK";
    } else {
      output.textContent = "ERRO: " + (data.error || "Falha desconhecida");
      status.textContent = "Erro";
    }
  } catch (error) {
    output.textContent = "Erro de conexão: " + error.message;
    status.textContent = "Erro";
  } finally {
    btn.disabled = false;
  }
}

$("admin-exec").addEventListener("click", execAdminCommand);
$("admin-command").addEventListener("keydown", (event) => {
  if (event.key === "Enter") execAdminCommand();
});
$("admin-clear").addEventListener("click", () => {
  $("admin-command").value = "";
  $("admin-output").textContent = "Resultado aparecerá aqui...";
  $("admin-status").textContent = "Pronto";
});
window.addEventListener("resize",drawChart);
refreshStatus();
refreshLogs();
setInterval(refreshStatus,2000);
setInterval(refreshLogs,1000);
</script>
</body>
</html>
"""
