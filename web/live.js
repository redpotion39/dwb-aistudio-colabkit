'use strict';
const liveDialog = $('liveDialog');
let liveShot = '', liveBusy = false, liveSignature = '', liveSequence = 0, liveState = null, liveBoard = '';
const takeLabels = {queued:'รอคิว',sending:'กำลังส่งไป Colab',running:'กำลังเรนเดอร์',done:'พร้อมดู',failed:'ไม่สำเร็จ',cancelled:'ยกเลิกแล้ว'};
const inQueue=j=>['queued','sending','running'].includes(j.status);
const submissionKey=(board,session,shot,version)=>JSON.stringify(['enqueue',board,session,shot,version]);
let seenSession='',lastActivity=null;
let thenUpscale=false;
const jobMode=j=>j.source?' · 2×':'';
const takeClock=new Intl.DateTimeFormat('th-TH',{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
const gpuLabel = worker => worker?.gpu === 't4' ? 'T4' : 'L4';
function duration(seconds){
  const s=Math.max(0,Math.floor(seconds));
  return (s>=3600?Math.floor(s/3600)+':':'')+String(Math.floor(s/60)%60).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
}
function timeDetails(j){
  const at=t=>takeClock.format(t*1000);
  const items=['เข้าคิว '+at(j.created)];
  if(j.published_at)items.push('ส่ง '+at(j.published_at));
  if(j.started_at)items.push('เริ่ม '+gpuLabel(j)+' '+at(j.started_at));
  else if(j.claim_file_at)items.push(gpuLabel(j)+' รับงานประมาณ '+at(j.claim_file_at));
  if(j.prepare_seconds!=null)items.push('เตรียมโมเดล '+duration(j.prepare_seconds));
  if(j.process_seconds!=null)items.push((j.source?'อัปสเกล ':'สร้างคลิป ')+duration(j.process_seconds));
  else if(j.render_seconds!=null)items.push('เรนเดอร์ '+duration(j.render_seconds));
  if(j.ended_at)items.push((j.status==='done'?'รับคลิป':'สิ้นสุด')+(j.time_source==='file'?'ประมาณ ':' ')+at(j.ended_at));
  return items.join(' · ');
}
const takeIcons={
  play:'<path d="m8 4 12 8-12 8z"/>',
  snapshot:shotIcons.raw,
  compare:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 3v18"/>',
  upscale:'<path d="M9 3H3v6m12 12h6v-6M3 3l6 6m12 12-6-6"/>',
  select:'<path d="m4 12 5 5L20 6"/>',
  cancel:'<path d="m6 6 12 12M6 18 18 6"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  notebook:'<rect x="4" y="3" width="16" height="17" rx="2"/><path d="M8 3v17m3-12h6m-6 4h5"/>'
};
function takeIcon(key){
  return '<svg class="take-glyph" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'+takeIcons[key]+'</svg>';
}
function takeAction(op,id,label,disabled=false){
  return '<button class="take-action" type="button" data-op="'+op+'" data-job="'+esc(id)+'" title="'+esc(label)+'"'+(disabled?' disabled':'')+'>'+
    takeIcon(op)+'<span class="take-sr">'+esc(label)+'</span></button>';
}
function timing(j){
  return '<details class="take-timing" data-disclosure="'+esc(j.id)+'"><summary title="รายละเอียดเวลา">'+takeIcon('clock')+
    '<span class="take-sr">รายละเอียดเวลา</span>'+ (j.ended_at?duration(j.ended_at-j.created):'')+'</summary><div>'+
    timeDetails(j).split(' · ').map(t=>'<span>'+esc(t)+'</span>').join('')+'</div></details>';
}
function tickTakeClocks(){
  for(const timer of document.querySelectorAll('.take-signal [data-since]')){
    const value=duration(Date.now()/1000-Number(timer.dataset.since));
    if(timer.textContent!==value)timer.textContent=value;
  }
}
function takeSignal(el,j,state,previousClip){
  if(!j){el.hidden=true;el.dataset.key='';return;}
  const waiting=inQueue(j)&&(j.session!==state.session?.id||!state.pulse||state.pulse.phase==='stopped');
  const phase=waiting?'waiting':j.status;
  const label=waiting?'รอยืนยันสถานะจาก Colab':j.status==='done'?'เสร็จแล้ว · คลิปพร้อมดู':
    j.status==='running'?'Colab รับแล้ว · กำลังเรนเดอร์':j.status==='sending'&&j.published_at?'ส่งแล้ว · รอ Colab รับ':takeLabels[j.status];
  const clip=j.status==='done'?j:previousClip;
  const detail=state.pulse?.job===j.id && inQueue(j)?state.pulse.detail:'';
  const edition=el.id==='dialogTake'?queueEdition(j.version):null;
  const signature=JSON.stringify([phase,j,clip?.id,detail,edition?.number]);
  if(!el.hidden && el.dataset.key===signature)return;
  el.hidden=false;el.dataset.key=signature;el.dataset.phase=phase;
  const clock=j.ended_at?duration(j.ended_at-j.created):inQueue(j)?duration(Date.now()/1000-j.created):'—';
  const icon={done:'✓',failed:'!',cancelled:'×',waiting:'…',queued:'…',sending:'↑',running:'▶'}[phase];
  if(el.id==='dialogTake'){
    const ready=j.status==='done', raw=edition?.raw[j.shot];
    const pic=raw&&shotPicture(raw);
    const image=pic?'<img alt="ภาพอ้างอิงของช็อต" src="'+esc(thumbUrl(pic))+'">':'';
    const shotLabel=(liveShot?'':j.shot+' · ')+'เทค '+j.take;
    const play=ready?'<button class="take-cover" data-open-clip="'+esc(j.id)+'" data-shot="'+esc(j.shot)+'" title="เปิดคลิป" aria-label="เปิดคลิป '+esc(shotLabel)+'">'+image+'<i>'+takeIcon('play')+'</i></button>':
      '<div class="take-cover">'+image+'</div>';
    el.innerHTML=play+'<div class="take-feature"><small class="feature-phase" role="status">'+esc(ready?'พร้อมดู':detail||label)+'</small><strong>'+esc(shotLabel)+' <em>'+(j.source?'2×':'ต้นฉบับ')+'</em></strong>'+
      '<small>เวลารวม <b '+(inQueue(j)?'data-since="'+j.created+'"':'')+'>'+clock+'</b></small></div>';
    return;
  }
  const timesOpen=el.dataset.timesJob===j.id && el.querySelector('[data-toggle-times]')?.getAttribute('aria-expanded')==='true';
  el.dataset.timesJob=j.id;
  const shotLabel=j.shot+' / เทค '+j.take+jobMode(j);
  const clipLabel=clip?'เปิดคลิป '+clip.shot+' · เทค '+clip.take+jobMode(clip):'';
  const phaseText=j.status==='done'?'พร้อมดู':detail||label;
  el.innerHTML='<span class="take-symbol" aria-hidden="true">'+icon+'</span><div class="board-take-label" role="status"><strong>'+esc(phaseText)+'</strong><span>'+esc(shotLabel)+'</span></div>'+
    '<button class="board-clock" data-toggle-times aria-expanded="'+timesOpen+'" aria-controls="boardTimes" title="เวลารวมและรายละเอียดเวลา" aria-label="เวลารวมและรายละเอียดเวลา">'+takeIcon('clock')+
    '<b '+(inQueue(j)?'data-since="'+j.created+'"':'')+'>'+clock+'</b></button>'+
    (clip?'<button class="finished-clip" data-open-clip="'+esc(clip.id)+'" data-shot="'+esc(clip.shot)+'" title="'+esc(clipLabel)+'" aria-label="'+esc(clipLabel)+'">'+takeIcon('play')+
      '<span>'+esc(clip.id===j.id?'เปิดคลิป':clipLabel)+'</span></button>':'')+
    '<div id="boardTimes" '+(timesOpen?'':'hidden')+'>'+esc(timeDetails(j))+'</div>';
}
function updateSignals(state){
  function pick(jobs){
    const current=jobs.filter(j=>j.session===state.session?.id);
    return current.find(j=>['sending','running'].includes(j.status))||current.find(inQueue)||
      jobs.reduce((last,j)=>!last||(j.ended_at||j.created)>=(last.ended_at||last.created)?j:last,null);
  }
  const finished=state.jobs.filter(j=>j.status==='done').sort((a,b)=>(b.ended_at||b.created)-(a.ended_at||a.created))[0];
  takeSignal($('boardTake'),past?null:pick(state.jobs),state,finished);
  boardQueue(state);
  if(liveDialog.open)takeSignal($('dialogTake'),pick(state.jobs.filter(j=>!liveShot||j.shot===liveShot)),state,finished);
}
function sessionQueue(state){
  return state.jobs.filter(j=>j.session===state.session?.id && inQueue(j));
}
const queueEditions=new Map();
let queueMarkup='';
function queueEdition(version){
  if(event?.number===version)return event;
  const key=id+'/'+version;
  if(queueEditions.has(key))return queueEditions.get(key);
  const board=id;
  queueEditions.set(key,null);
  api(url()+'/history/'+version).then(edition=>{
    if(id!==board)return;
    queueEditions.set(key,edition);
    if(lastActivity?.board===id)boardQueue(lastActivity);
    if(liveDialog.open&&liveState&&liveBoard===id){liveSignature='';livePanel(liveState);}
  }).catch(()=>queueEditions.delete(key));
  return null;
}
function queueItems(state,detail=false){
  let waiting=0;
  return sessionQueue(state).map(job=>{
    const edition=queueEdition(job.version),raw=edition?.raw[job.shot];
    const pic=raw&&shotPicture(raw),title=edition?.plan.shots.find(s=>s.id===job.shot)?.title||job.shot;
    const active=job.status!=='queued';
    const phase=active&&(!state.pulse||state.pulse.phase==='stopped')?'waiting':job.status;
    const status=active?(phase==='waiting'?'รอยืนยันจาก Colab':job.status==='running'?'Colab รับแล้ว':job.published_at?'รอ Colab รับ':'กำลังส่ง'):'รอคิว '+(++waiting);
    const photo='<span class="queue-frame">'+(pic?'<img alt="" src="'+esc(thumbUrl(pic))+'">':'')+'</span>';
    const info='<span class="queue-info"><span class="queue-meta"><b>'+esc(job.shot)+'</b> · เทค '+job.take+jobMode(job)+'</span><strong>'+esc(title)+'</strong><span class="queue-phase">'+esc(state.pulse?.job===job.id?state.pulse.detail:status)+'</span></span>';
    const card=detail?'<div class="queue-card">'+photo+'<div class="queue-detail">'+info+timing(job)+'</div></div>':'<button class="queue-card" data-queue-shot="'+esc(job.shot)+'">'+photo+info+'</button>';
    const actions=detail?'<div class="queue-tools">'+takeAction('snapshot',job.id,'อินพุตของเทค')+''+
      (!active?takeAction('cancel',job.id,'นำออกจากคิว'):'')+'</div>':'';
    return '<li data-phase="'+phase+'" data-queue-id="'+esc(job.id)+'">'+card+actions+'</li>';
  }).join('');
}
function boardQueue(state){
  const el=$('boardQueue'),track=$('queueTrack'),jobs=sessionQueue(state);
  el.hidden=past||!jobs.length;
  if(el.hidden){track.replaceChildren();queueMarkup='';return;}
  const markup=queueItems(state);
  if(queueMarkup!==markup){
    const focus=track.contains(document.activeElement)?document.activeElement.closest('li')?.dataset.queueId:null;
    const scroll=track.scrollLeft;
    track.innerHTML=markup;queueMarkup=markup;
    if(focus)Array.from(track.children).find(item=>item.dataset.queueId===focus)?.querySelector('button')?.focus({preventScroll:true});
    track.scrollLeft=scroll;
  }
  $('queueCount').textContent='รอ '+jobs.filter(j=>j.status==='queued').length+' เทค';
}
$('queueTrack').onclick=e=>{
  const shot=e.target.closest('[data-queue-shot]')?.dataset.queueShot;
  if(shot)showLive(shot);
};
setInterval(tickTakeClocks,1000);
function paintConnection(state,label,detail=''){
  for(const el of [$('boardConnection'),$('dialogConnection')]){
    el.dataset.state=state;
    if(el.textContent!==label)el.textContent=label;
    el.title=detail||label;
  }
  $('openLive').title=detail||label;
}
function updateConnection({session,pulse,jobs}){
  lastActivity={board:id,session,pulse,jobs};
  updateSignals({session,pulse,jobs});
  if(!session){paintConnection('idle','Connect','เปิด Live Colab เพื่อเชื่อมต่อ Notebook');return;}
  if(pulse)seenSession=session.id;
  if(!pulse){
    if(session.worker||seenSession===session.id)paintConnection('disconnected','Disconnected','ขาดการติดต่อกับ Notebook');
    else paintConnection('connecting','Connecting · รอ Notebook');
    return;
  }
  if(pulse.phase==='stopped'){paintConnection('disconnected','Disconnected',pulse.detail);return;}
  if(pulse.phase==='setup'){paintConnection('connecting','Connecting · เตรียม '+gpuLabel(pulse),pulse.detail);return;}
  if(pulse.phase==='ready'||pulse.phase==='rendering'){
    const active=jobs.find(j=>j.session===session.id&&['running','sending'].includes(j.status));
    const activity=active?(active.status==='sending'?'กำลังส่ง ':'กำลังรัน ')+active.shot:
      pulse.phase==='rendering'?'กำลังรันเทค':'พร้อมรับเทค';
    paintConnection('connected','Connected · '+activity,pulse.detail);
    return;
  }
  paintConnection('unknown','ตรวจสถานะไม่ได้');
}
function applyTakeLabels(state){
  for(const button of $('world').querySelectorAll('[data-live-shot]')){
    const shot=button.dataset.liveShot, jobs=state.jobs.filter(j=>j.shot===shot);
    const latest=jobs.at(-1);
    const card=button.closest('.shot-node'), status=card.querySelector('.shot-state');
    status.hidden=!latest;
    card.dataset.takePhase=latest?.status||'';
    if(!latest)continue;
    const chosen=jobs.find(j=>j.id===state.selected[shot]);
    const label=chosen&&latest.status==='done'&&!latest.source?'ใช้เทค '+chosen.take:'เทค '+latest.take+jobMode(latest)+' · '+takeLabels[latest.status];
    status.textContent=label;
  }
}
function livePanel(state) {
  liveState = state;
  const pulse = state.pulse, session = state.session;
  const ready = ['rendering','ready'].includes(pulse?.phase);
  const shot = event.plan.shots.find(s=>s.id===liveShot);
  const mode = state.mode || 'drive';
  const signature = JSON.stringify([state.jobs,state.selected,session,mode,state.tunnel,state.drive,state.settings,state.configured,state.sessionRoute,pulse?.phase,pulse?.detail,pulse?.gpu,pulse?.upscale,pulse?.h3_supported,liveShot,live,past]);
  if(signature===liveSignature)return;
  liveSignature=signature;
  const preview=pulse?.gpu==='t4';
  const dual=ready && !preview && pulse.upscale===true;
  const status = ready?(pulse.job?pulse.detail:'เชื่อมต่อ Notebook บน '+gpuLabel(pulse)+' แล้ว'):pulse?.detail || (mode==='tunnel'?(state.tunnel?.error||'กรุณาใส่ Tunnel URL และ API_TOKEN'):(session ? (session.worker?'ขาดการติดต่อ · รอ Notebook เดิมซิงก์ผล':'รอเปิด Notebook') : 'ยังไม่ได้เชื่อมต่อ'));
  const changed=mode==='drive' && session && (state.sessionRoute.local!==state.settings.local || state.sessionRoute.relative!==state.settings.relative);
  const settingLabel=state.configured?'ตั้งค่า Drive':'เลือกโฟลเดอร์ Drive';
  const needsSetup=!session || (!ready&&!session.worker&&!pulse);
  const openBefore=new Map(Array.from($('liveBody').querySelectorAll('details[data-disclosure]'),d=>[d.dataset.disclosure,d.open]));
  const summaryMeta = mode==='tunnel'
    ? ('Tunnel (API_TOKEN): '+(state.tunnel?.server_url||'ยังไม่ตั้งค่า'))
    : (state.configured?'My Drive / '+state.settings.relative:'เลือก My Drive เพื่อเชื่อม Colab');
  const notebook='<details class="live-session" data-disclosure="notebook"'+((openBefore.get('notebook')??needsSetup)?' open':'')+'>'+
    '<summary>'+takeIcon('notebook')+(mode==='tunnel'?' Notebook &amp; API_TOKEN':' Notebook &amp; Drive')+'</summary><div class="session-content">'+
    '<div class="drive-summary"><small>'+esc(summaryMeta)+'</small><div class="tunnel-actions" style="margin-top:0"><button data-op="tunnel">'+(mode==='tunnel'?'ตั้งค่า API_TOKEN':'เชื่อม API_TOKEN')+'</button><button data-op="settings">'+settingLabel+'</button></div></div>'+
    (changed?'<p>เซสชันเดิม · My Drive / '+esc(state.sessionRoute.relative)+'</p>':'')+
    '<p>'+esc(status)+'</p>'+
    '<p><a download href="'+url()+'/live/unified-notebook.ipynb">ดาวน์โหลด Notebook รวม (H3 + bdub Tunnel)</a>'+
    (mode==='drive' && session?'<a download href="'+url()+'/live/notebook.ipynb">ดาวน์โหลด Notebook (Drive)</a>':'')+'</p>'+
    (session?(
      (ready&&!dual?'<p>'+(preview?'T4 · พรีวิวทดลอง 4–5 วินาที · ใช้ L4 สำหรับ RelayVSR 2×':'เริ่มเซสชันใหม่เพื่อใช้ 2×')+'</p>':'')+
      ((mode==='tunnel' || state.drive) && (!ready||changed||(!dual&&!sessionQueue(state).length))?'<button data-op="replace">เริ่มเซสชันใหม่</button>':'')):
      ((mode==='tunnel' || state.drive)?'<button data-op="connect">เตรียมเซสชัน</button>':state.configured?'<p>เปิด Drive for desktop หรือตรวจโฟลเดอร์อีกครั้ง</p>':''))+'</div></details>';
  let html=needsSetup?notebook:'';
  if(shot){
    const takes=state.jobs.filter(j=>!j.source && j.shot===shot.id && j.session===session?.id);
    const key=submissionKey(id,session?.id,shot.id,live);
    const pendingId=sessionStorage.getItem(key);
    if(pendingId&&takes.some(j=>j.id===pendingId))sessionStorage.removeItem(key);
    const active=takes.find(inQueue),latest=takes.at(-1);
    const activity=active && (!ready && active.status!=='queued'?'รอยืนยันผลจาก Colab':takeLabels[active.status]);
    const longPreview=preview && Number(shot.seconds)>5;
    const reason=active?'เทค '+active.take+' · '+activity:past?'กลับฉบับปัจจุบันก่อน':event.review.status!=='approved'?'รับแผนฉบับนี้ก่อนรัน':!ready?'รอ Notebook พร้อมรับเทค':longPreview?'T4 รองรับช็อต 4–5 วินาที':'';
    const caption=activity || (latest?'รันเทคใหม่':'รัน 1 เทค');
    html += '<section class="live-run"><div><label class="upscale-option"><input type="checkbox" id="thenUpscale" '+(dual&&thenUpscale?'checked ':'')+(dual&&!reason?'':'disabled')+'>อัปสเกล 2× หลังรัน</label>'+
      (reason?'<small>'+esc(reason)+'</small>':'')+'</div><button class="primary" data-op="enqueue" data-phase="'+esc(active?.status||'')+'" '+(reason?'disabled':'')+'>'+esc(caption)+'</button></section>';
  }
  const pending = sessionQueue(state);
  if(pending.length)html+='<h3>คิวของกระดาน <small>'+pending.length+'</small></h3><ol class="queue-list" aria-label="ลำดับคิวเรนเดอร์">'+queueItems(state,true)+'</ol>';
  function row(j) {
    const chosen = state.selected[j.shot]===j.id;
    let label = takeLabels[j.status];
    if(['running','sending'].includes(j.status) && (j.session!==session?.id || !pulse || pulse.phase==='stopped'))label='รอผลจากเซสชันเดิม';
    const child=state.jobs.find(x=>x.source===j.id&&(x.status==='done'||(x.session===session?.id&&inQueue(x))));
    let actions=takeAction('snapshot',j.id,'อินพุตของเทค');
    if(j.status==='done'){
      actions+=takeAction('play',j.id,'ดูคลิป');
      if(j.source||child?.status==='done')actions+=takeAction('compare',j.source?j.id:child.id,'เทียบต้นฉบับ / 2×');
      else actions+=takeAction('upscale',j.id,child?'2× · '+takeLabels[child.status]:'อัปสเกล 2×',!dual||Boolean(child));
      if(!j.source&&!chosen)actions+=takeAction('select',j.id,'เลือกใช้');
    }
    const name=(shot?'':j.shot+' · ')+'เทค '+j.take;
    return '<article class="take-row"><div class="take-version"><strong>'+esc(name)+'</strong><em>'+(j.source?'2×':j.gpu==='t4'?'พรีวิว T4':'ต้นฉบับ')+'</em></div>'+
      '<small class="take-meta">'+esc('ฉบับ '+j.version+' · '+label+(chosen?' · เลือกใช้แล้ว':''))+'</small>'+
      '<div class="take-actions">'+actions+'</div>'+timing(j)+(j.error?'<p class="take-error">'+esc(j.error)+'</p>':'')+'</article>';
  }
  const takes=state.jobs.filter(j=>(!shot||j.shot===shot.id)&&!pending.includes(j)).reverse();
  if(takes.length)html+='<h3>ประวัติเทค <small>'+takes.length+'</small></h3>'+takes.map(row).join('');
  if(!takes.length&&!pending.length)html+='<p class="no-takes">ยังไม่มีเทค</p>';
  $('liveBody').innerHTML=html+(needsSetup?'':notebook);
  for(const d of $('liveBody').querySelectorAll('.take-timing'))d.open=openBefore.get(d.dataset.disclosure)??false;

}
async function refreshLive(){
  const current=id,sequence=++liveSequence;
  if(!current)return;
  try{
    const data=await api(url()+'/live');
    if(current!==id||sequence!==liveSequence)return;
    updateConnection(data);
    if(liveDialog.open && liveBoard===current)livePanel(data);
    if(!past)applyTakeLabels(data);
  }catch(err){
    if(current!==id||sequence!==liveSequence)return;
    paintConnection('unknown','ตรวจสถานะไม่ได้','เชื่อมต่อเว็บกระดานในเครื่องไม่ได้');
    if(lastActivity?.board===current)updateSignals({...lastActivity,pulse:null});
    throw err;
  }
}
async function showLive(shot=''){
  if(!event || past)return;
  thenUpscale=false;liveShot=shot;liveBoard=id;liveSignature='';liveState=null;$('dialogTake').hidden=true;
  $('liveTitle').textContent=shot?'เทคของ '+shot:'Live Colab';
  $('liveSubtitle').textContent=shot?event.plan.shots.find(s=>s.id===shot)?.title||'':'Colab L4 / T4';
  $('liveBody').textContent='กำลังอ่านคิว…';$('takePlayer').replaceChildren();$('liveError').textContent='';
  liveDialog.showModal();
  try{await refreshLive();}catch(err){$('liveError').textContent=err.message;}
}
$('openLive').onclick=()=>showLive();
$('world').addEventListener('click',e=>{const b=e.target.closest('[data-live-shot]');if(b)showLive(b.dataset.liveShot);});
$('closeLive').onclick=()=>liveDialog.close();
liveDialog.addEventListener('close',()=>{$('takePlayer').replaceChildren();});
function playTake(job){
  const video=document.createElement('video');video.controls=true;video.src=url()+'/takes/'+job;
  $('takePlayer').replaceChildren(video);video.scrollIntoView({block:'nearest'});
}
$('liveBody').addEventListener('change',e=>{if(e.target.id==='thenUpscale')thenUpscale=e.target.checked;});
function compareTake(job){
  const holder=$('takePlayer'), video=document.createElement('video'), toggle=document.createElement('button');
  let original=false;
  video.controls=true;
  video.src=url()+'/takes/'+job.id;
  toggle.textContent='กำลังดู 2× · ดูต้นฉบับ';
  toggle.onclick=()=>{
    const time=video.currentTime,playing=!video.paused;
    original=!original;
    toggle.disabled=true;
    video.onloadedmetadata=()=>{
      video.currentTime=Math.min(time,video.duration);
      if(playing)video.play().catch(()=>{});
      toggle.disabled=false;
    };
    video.onerror=()=>{toggle.disabled=false;};
    video.src=url()+'/takes/'+(original?job.source:job.id);
    toggle.textContent=original?'กำลังดูต้นฉบับ · ดู 2×':'กำลังดู 2× · ดูต้นฉบับ';
  };
  holder.replaceChildren(toggle,video);video.scrollIntoView({block:'nearest'});
}
for(const el of [$('boardTake'),$('dialogTake')])el.onclick=async e=>{
  const toggle=e.target.closest('[data-toggle-times]');
  if(toggle){
    const open=toggle.getAttribute('aria-expanded')==='true';
    toggle.setAttribute('aria-expanded',String(!open));
    $('boardTimes').hidden=open;
    return;
  }
  const button=e.target.closest('[data-open-clip]');if(!button)return;
  const board=id;
  if(!liveDialog.open)await showLive(button.dataset.shot);
  if(board===id&&liveDialog.open)playTake(button.dataset.openClip);
};
window.addEventListener('hashchange',()=>{if(liveDialog.open)liveDialog.close();});
$('liveBody').addEventListener('click',async e=>{
  const b=e.target.closest('[data-op]');if(!b||liveBusy||id!==liveBoard)return;
  const op=b.dataset.op, job=b.dataset.job;
  if(op==='settings'){openDriveSettings();return;}
  if(op==='tunnel'){openTunnelSettings();return;}
  if(op==='compare'){compareTake(liveState.jobs.find(j=>j.id===job));return;}
  if(op==='play'){
    playTake(job);return;
  }
  if(op==='snapshot'){
    const board=id;
    try{
      const info=await api(url()+'/live/snapshot/'+job);
      if(id!==board||!liveDialog.open)return;
      const pre=document.createElement('pre');
      pre.textContent=JSON.stringify(info,null,2);
      $('takePlayer').replaceChildren(pre);pre.scrollIntoView({block:'nearest'});
    }catch(err){$('liveError').textContent=err.message;}
    return;
  }
  if(op==='replace' && !window.confirm('เริ่มเซสชันใหม่และยกเลิกเทคที่ยังรอคิว? เทคที่ส่งไปแล้วจะรอผลจาก Notebook เดิม'))return;
  const body={op,id:job};
  if(op==='replace')Object.assign(body,{op:'connect',replace:true,session:liveState.session.id});
  const board=id;
  const retryKey=submissionKey(id,liveState?.session?.id,op==='upscale'?'2x/'+job:liveShot,live);
  if(op==='enqueue'||op==='upscale'){
    const request=sessionStorage.getItem(retryKey)||crypto.randomUUID().replaceAll('-','');
    sessionStorage.setItem(retryKey,request);
    Object.assign(body,{session:liveState.session.id,shot:liveShot,version:live,request,
      then_upscale:op==='enqueue'&&thenUpscale&&liveState.pulse?.gpu!=='t4'&&liveState.pulse?.upscale===true});
    b.textContent='กำลังเข้าคิว…';b.dataset.phase='queued';
  }
  liveBusy=true;++liveSequence;b.disabled=true;$('liveError').textContent='';
  try{
    const data=await api(url()+'/live',body);
    if(op==='enqueue'||op==='upscale')sessionStorage.removeItem(retryKey);
    if(board===id){
      liveSignature='';updateConnection(data);applyTakeLabels(data);
      if(liveDialog.open&&liveBoard===board)livePanel(data);
    }
  }
  catch(err){
    if(board===id){
      $('liveError').textContent=err.message;
      if(op==='enqueue')b.textContent='ตรวจการส่งอีกครั้ง';
      b.disabled=false;
    }
  }
  finally{liveBusy=false;}
});
function pollConnection(){
  if(!id||!event||liveBusy||document.hidden)return;
  refreshLive().catch(err=>{if(liveDialog.open)$('liveError').textContent=err.message;});
}
window.addEventListener('boardopened',()=>{$('boardTake').hidden=true;$('boardQueue').hidden=true;queueEditions.clear();paintConnection('unknown','ตรวจสถานะ…');pollConnection();});
document.addEventListener('visibilitychange',pollConnection);
setInterval(pollConnection,4000);
pollConnection();

const driveDialog=$('driveDialog'), driveForm=$('driveForm');
let settingsBoard='';
function previewDrive(){
  const local=$('driveLocal').value.trim(),relative=$('driveRelative').value.trim().replaceAll('\\','/');
  const sep=local.includes('\\')?'\\':'/';
  $('driveLocalPreview').textContent=local && relative?local.replace(/[\\/]+$/,'')+sep+(relative+'/live').replaceAll('/',sep):'—';
  $('driveRemotePreview').textContent=relative?'/content/drive/MyDrive/'+relative+'/live':'—';
}
function openDriveSettings(){
  settingsBoard=id;
  $('driveProject').textContent=event.plan.title;
  $('driveLocal').value=liveState.settings.local;
  $('driveRelative').value=liveState.settings.relative;
  $('driveError').textContent='';
  $('driveNote').textContent=liveState.session?'การเปลี่ยนปลายทางใช้กับเซสชันใหม่ เทคที่ส่งแล้วรับผลจากปลายทางเดิม':'บันทึกสำหรับโปรเจกต์นี้บนเครื่องนี้';
  previewDrive();driveDialog.showModal();
}
$('closeDrive').onclick=()=>driveDialog.close();
driveForm.oninput=previewDrive;
window.addEventListener('hashchange',()=>{if(driveDialog.open)driveDialog.close();});
const folderDialog=$('folderDialog');
let folderKind='', folderPage=null, folderRequest=null;
async function browseFolder(path){
  folderRequest?.abort();
  const request=new AbortController();
  folderRequest=request;
  const timeout=setTimeout(()=>request.abort(),12000);
  folderPage=null;
  $('folderPath').value=path;
  $('folderList').replaceChildren();
  $('folderUp').disabled=true;
  $('useFolder').disabled=true;
  $('folderStatus').textContent='กำลังอ่านโฟลเดอร์…';
  try{
    const result=await fetch(url()+'/live/folders',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({kind:folderKind,local:$('driveLocal').value.trim(),path}),signal:request.signal});
    const data=await result.json();
    if(!result.ok)throw Error(data.error||'เปิดโฟลเดอร์ไม่ได้');
    if(request!==folderRequest||!folderDialog.open)return;
    folderPage=data;
    $('folderPath').value=data.path;
    $('folderUp').disabled=data.parent===null;
    $('useFolder').disabled=!data.value;
    for(const item of data.folders){
      const button=document.createElement('button');
      button.type='button';button.textContent=item.name;button.dataset.path=item.path;
      $('folderList').append(button);
    }
    $('folderStatus').textContent=data.folders.length?'':'ไม่มีโฟลเดอร์ย่อย';
  }catch(err){
    if(request===folderRequest && folderDialog.open)$('folderStatus').textContent=
      err.name==='AbortError'?'โฟลเดอร์ไม่ตอบสนอง เลือกตำแหน่งอื่นหรือลองอีกครั้ง':err.message;
  }finally{clearTimeout(timeout);}
}
driveForm.onclick=e=>{
  const picker=e.target.closest('[data-pick]');
  if(!picker)return;
  folderKind=picker.dataset.pick;
  const local=$('driveLocal').value.trim();
  if(folderKind==='project'&&!local){$('driveError').textContent='เลือก My Drive บนเครื่องก่อน';return;}
  $('driveError').textContent='';
  $('folderTitle').textContent=folderKind==='root'?'เลือก My Drive บนเครื่อง':'เลือกโฟลเดอร์งาน';
  folderDialog.showModal();
  browseFolder(folderKind==='root'?local:'');
};
$('folderPathForm').onsubmit=e=>{e.preventDefault();browseFolder($('folderPath').value.trim());};
$('folderHome').onclick=()=>browseFolder('');
$('folderUp').onclick=()=>{if(folderPage?.parent!=null)browseFolder(folderPage.parent);};
$('folderList').onclick=e=>{const item=e.target.closest('[data-path]');if(item)browseFolder(item.dataset.path);};
$('cancelFolder').onclick=()=>folderDialog.close();
$('folderPath').oninput=()=>{$('useFolder').disabled=true;};
$('useFolder').onclick=()=>{
  if(!folderPage?.value || id!==settingsBoard)return;
  $(folderKind==='root'?'driveLocal':'driveRelative').value=folderPage.value;
  previewDrive();folderDialog.close();
};
folderDialog.onclose=()=>{folderRequest?.abort();folderRequest=null;};
driveDialog.addEventListener('close',()=>{if(folderDialog.open)folderDialog.close();});
driveForm.onsubmit=async e=>{
  e.preventDefault();
  if(id!==settingsBoard)return;
  const button=driveForm.querySelector('[type=submit]');
  button.disabled=true;
  try{
    await api(url()+'/live',{op:'configure',local:$('driveLocal').value.trim(),relative:$('driveRelative').value.trim()});
    await api(url()+'/live',{op:'configure_tunnel',mode:'drive'});
    driveDialog.close();await refreshLive();
  }catch(err){$('driveError').textContent=err.message;}
  finally{button.disabled=false;}
};
const tunnelDialog=$('tunnelDialog'), tunnelForm=$('tunnelForm');
function openTunnelSettings(){
  settingsBoard=id;
  const t=liveState?.tunnel||{};
  $('tunnelServerUrl').value=t.server_url||'';
  $('tunnelApiToken').value=t.api_token||'';
  $('tunnelError').textContent='';
  tunnelDialog.showModal();
}
$('closeTunnel').onclick=()=>tunnelDialog.close();
window.addEventListener('hashchange',()=>{if(tunnelDialog.open)tunnelDialog.close();});
tunnelForm.onsubmit=async e=>{
  e.preventDefault();
  const button=tunnelForm.querySelector('[type=submit]');
  button.disabled=true;$('tunnelError').textContent='';
  try{
    await api(url()+'/live',{op:'configure_tunnel',mode:'tunnel',
      server_url:$('tunnelServerUrl').value.trim(),api_token:$('tunnelApiToken').value.trim()});
    tunnelDialog.close();await refreshLive();
  }catch(err){$('tunnelError').textContent=err.message;}
  finally{button.disabled=false;}
};
$('useDriveModeBtn').onclick=async ()=>{
  $('tunnelError').textContent='';
  try{
    await api(url()+'/live',{op:'configure_tunnel',mode:'drive'});
    tunnelDialog.close();await refreshLive();
  }catch(err){$('tunnelError').textContent=err.message;}
};

const h3Esc=(s)=>String(s??'').replace(/[&<>"]/g,(c)=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function refreshH3SystemHealth(){
  try{
    const res=await fetch('/api/system-health').then((r)=>r.json());
    const html=(res.items||[]).map((x)=>{
      const isLocal=x.url&&x.url.startsWith('http://127.0.0.1');
      const tag=isLocal?'a':'span';
      const href=isLocal?` href="${h3Esc(x.url)}" target="_blank"`:'';
      return `<${tag}${href} class="sys-pill" data-state="${h3Esc(x.state)}" title="${h3Esc(x.detail)}"><i class="dot"></i><strong>${h3Esc(x.label)}</strong><small>${h3Esc(x.detail)}</small></${tag}>`;
    }).join('');
    document.querySelectorAll('.sys-bar .sys-dots').forEach((el)=>{el.innerHTML=html;});
  }catch{}
}
document.querySelectorAll('[data-h3-health]').forEach((b)=>{b.onclick=refreshH3SystemHealth;});
refreshH3SystemHealth();
setInterval(refreshH3SystemHealth,12000);

