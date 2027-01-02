// The page around the 3D model: pages, part list, build steps and tick lists.
// The same limits as in style.css. Small: compact controls on the model. Stacked: the model above the panel, not beside it.
const SMALL=matchMedia('(max-width:820px),(max-height:500px)'), STACKED=matchMedia('(max-width:480px),(max-width:820px) and (min-height:501px)'), TOUCH=matchMedia('(hover:none)');
const $=id=>document.getElementById(id), qa=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s).replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
const cap=s=>s[0].toUpperCase()+s.slice(1);
const PAGES=['sign','explore','build','print','buy','wiring','screen'];
const OLD={render:'sign',cad:'explore',install:'wiring',steps:'build'};   // names used by links to earlier versions
let V=null, page='', picked=[], several=false, step=0, left=false;   // several: a plain click adds, for touch screens

// Ticks are kept in this browser, and in the page's own database when it is there (see syncTicks), so every device shows the same.
const KEY='block-p-ticks', UNSENT='block-p-unsent';
let ticks={};
try{const t=JSON.parse(localStorage.getItem(KEY));if(t&&typeof t==='object'&&!Array.isArray(t))ticks=t;}catch{}
const ticked=(id,start=false)=>typeof ticks[id]==='boolean'?ticks[id]:start;
const unsent=new Set();   // changed here, not in the database yet. Kept too, so closing the page early loses nothing
try{const u=JSON.parse(localStorage.getItem(UNSENT));if(Array.isArray(u))u.forEach(id=>typeof ticks[id]==='boolean'&&unsent.add(id));}catch{}
function keep(){try{localStorage.setItem(KEY,JSON.stringify(ticks));localStorage.setItem(UNSENT,JSON.stringify([...unsent]));}catch{}}
function setTick(id,v){ticks[id]=v;unsent.add(id);keep();send(id);}
const press=(els,fn)=>els.forEach(b=>b.setAttribute('aria-pressed',String(!!fn(b))));
const box=(id,start,label)=>`<input type="checkbox" data-tick="${id}" data-start="${start?1:''}" ${ticked(id,start)?'checked':''} aria-label="${esc(label)}">`;

// Parts and wires, under one kind of id: a part's name, or "wire:" and its route.
const ROUTES=[...new Set(DATA.wires.map(routeOf))];
const describe=id=>{
  if(!id.startsWith('wire:')){
    const [code,name,job]=INFO[id];
    return {code,name,job,kind:code[0]==='P'?'':'buy',print:FILES.find(p=>p.codes.includes(code)),buy:BUY.flatMap(g=>g.items).find(i=>i.show&&INFO[i.show]&&INFO[i.show][0]===code)};
  }
  const route=id.slice(5), corners=route==='LED corners', w=DATA.wires.find(x=>routeOf(x)===route);
  return {code:'Wire',name:corners?'LED corner jumpers':route,kind:'wire',job:corners?`${w.kind}. Soldered across each of the 11 corners of the strip.`:`${w.kind}, about ${w.length} mm long in the model. Bend it no tighter than a ${w.required.toFixed(1)} mm radius.`};
};
const LIST=[
  ['Printed parts',Object.keys(INFO).filter(n=>INFO[n][0][0]==='P')],
  ['Bought parts',Object.keys(INFO).filter(n=>INFO[n][0][0]==='E'&&n!=='LED chips')],
  ['Wires',ROUTES.map(r=>'wire:'+r)],
];
const same=(a,b)=>a&&b&&(a===b||INFO[a]&&INFO[b]&&INFO[a][0]===INFO[b][0]);
const chip=d=>`<span class="code ${d.kind}">${d.code}</span>`;

function drawList(){
  const words=$('find').value.toLowerCase().split(/\s+/).filter(Boolean);
  const html=LIST.map(([title,ids])=>{
    const rows=ids.filter(id=>{const d=describe(id),t=`${d.code} ${d.name} ${d.job} ${d.print?d.print.file:''}`.toLowerCase();return words.every(w=>t.includes(w));});
    return rows.length?`<h3>${title}</h3>`+rows.map(id=>{const d=describe(id);return `<button data-pick="${esc(id)}" aria-pressed="${picked.some(p=>same(p,id))}">${chip(d)}<span>${esc(d.name)}</span></button>`;}).join(''):'';
  }).join('');
  $('list').innerHTML=html||'<p class="note" style="padding:8px">Nothing matches. Try a shorter word, such as "clip" or "HDMI".</p>';
}
function drawCard(){
  const out=V&&(V.state.hidden.size||V.state.solo), back=out?'<button data-act="unhide">Show everything</button>':'';
  if(!picked.length){
    $('card').innerHTML=`<h2>What is that part?</h2>${TOUCH.matches?`<p>Tap anything on the model, or pick it from the list.</p><p class="note">Drag to turn, pinch to zoom, two fingers to move.</p>`:`<p>Click anything on the model, or pick it from the list. Hold Ctrl to pick several.</p><p class="note">Drag to turn, scroll to zoom, right-drag to move.</p>`}<div class="row">${back}</div>`;
    return;
  }
  const many=picked.length>1, it=many?'them':'it', d=describe(picked[0]), p=d.print;
  const seen=V?picked.filter(V.visible).length:0, lost=V?picked.length-seen:0;
  $('card').innerHTML=(many
    ?`<h2>${picked.length} selected</h2><div class="chips" role="group" aria-label="Selected parts">${picked.map(id=>{const d=describe(id);return `<button data-drop="${esc(id)}" aria-label="Remove ${esc(d.name)}">${chip(d)}<span>${esc(d.name)}</span><span aria-hidden="true">×</span></button>`;}).join('')}</div>`
    :`<div class="head">${chip(d)}<h2>${esc(d.name)}</h2></div><p>${esc(d.job)}</p>`+(p?`<p class="note">${p.size.includes('×')?p.size+' mm':p.size}. File: <code>${p.file}</code></p>`:''))
    +(lost?`<p class="note">${many?lost+' hidden in this view.':'It is hidden in this view.'}</p>`:'')
    +`<div class="row">${seen?`<button data-act="focus">Zoom to ${it}</button>`:''}${lost?`<button data-act="reveal">Show ${it}</button>`:''}${seen?`<button data-act="solo">Show alone</button><button data-act="hide">Hide</button>`:''}`
    +`${many?'':p?'<button data-act="print">See print file</button>':d.buy?'<button data-act="buy">Buy it</button>':''}<button data-act="several" aria-pressed="${several}">Pick several</button>${back}<button data-act="clear">Clear</button></div>`;
}
// One label on the model for each picked part.
let tags=[];
function label(ids){
  $('tags').replaceChildren(); tags=ids.map(id=>{
    const el=document.createElement('div'), d=id==='person'?null:describe(id);
    el.className='tag'; el.textContent=!d?`5'10" person`:d.kind==='wire'?d.name:`${d.code}  ${d.name}`;
    $('tags').append(el); return {id,el,w:el.offsetWidth,h:el.offsetHeight};
  });
}
function placeTags(spots){
  const [l,r,top,bottom]=edges(), W=$('stage').clientWidth-r, H=$('stage').clientHeight-bottom, used=[];   // clear of the controls
  for(const t of tags){
    const s=spots.find(s=>s.id===t.id); let show=!!s&&s.seen, x, y;
    if(show){
      x=Math.max(l+6,Math.min(W-t.w-6,s.x+14)); y=Math.max(top+6,Math.min(H-t.h-6,s.y-t.h-10));
      // Slide past labels already placed: down first, then up. With no room left, the blue highlight has to do.
      const free=y=>y>=top+6&&y+t.h<=H-6&&!used.some(u=>x<u.x+u.w+4&&u.x<x+t.w+4&&y<u.y+u.h+4&&u.y<y+t.h+4);
      const near=[0,1,-1,2,-2,3,-3,4,-4].map(n=>y+n*(t.h+4)).find(free);
      show=near!==undefined; y=near;
    }
    t.el.style.visibility=show?'visible':'hidden';
    if(show){t.el.style.transform=`translate(${x}px,${y}px)`;used.push({x,y,w:t.w,h:t.h});}
  }
}
function figure(){const on=V.state.scene==='person';label(on?['person']:[]);V.pinPerson(on);}
// more: add this one to the others, or take it out again.
function pick(id,{point,reveal,more}={}){
  if(id&&!id.startsWith('wire:')&&!INFO[id]) id=null;
  if(!id&&more) return;   // a near miss should not lose the selection
  const had=id&&picked.some(p=>same(p,id));
  picked=!id?[]:!more?[id]:had?picked.filter(p=>!same(p,id)):[...picked,id];
  if(!id) several=false;
  const added=id&&!(more&&had);
  if(V&&added&&reveal) V.reveal(id,more);
  showPicked(added?point:null);
  if(added&&point) $('panel').scrollTop=0;   // a click on the model brings its card into view
}
function showPicked(point){
  label(picked); if(V){V.mark(picked,point);syncLayers();}
  qa('[data-pick]',$('list')).forEach(b=>b.setAttribute('aria-pressed',String(picked.some(p=>same(p,b.dataset.pick)))));
  drawCard();
}
function syncLayers(){
  if(!V) return;
  for(const [g] of GROUPS) $('g-'+g).checked=V.state.shown[g];
  $('explode').value=V.state.explode*100; $('cut').value=100-V.state.cut*100;
}
function showView(id){
  press(qa('[data-view]'),b=>b.dataset.view===id);
  $('closeups').value=[...$('closeups').options].some(o=>o.value===id)?id:'';
}
function setView(id){
  if(!V) return;
  V.view(id); syncLayers();
  showView(id);
  drawCard();
}

// Build guide.
let shownParts=[];
function drawStep(){
  const s=STEPS[step], seen=new Set(), parts=s.add.filter(n=>INFO[n]&&!seen.has(INFO[n][0])&&seen.add(INFO[n][0]));
  $('step').innerHTML=`<p class="note">Step ${step+1} of ${STEPS.length}</p><h2>${esc(s.title)}</h2><p>${esc(s.text)}</p>`
    +(parts.length?`<div class="chips" role="group" aria-label="Parts added in this step">${parts.map(n=>`<button data-show="${esc(n)}" aria-pressed="false">${chip(describe(n))}<span>${esc(INFO[n][1])}</span></button>`).join('')}</div>`:'')
    +(s.tips?`<ul>${s.tips.map(t=>`<li>${esc(t.replace(/^\d\. /,''))}</li>`).join('')}</ul>`:'')
    +(s.from?'<p><button data-act="replay">Play this step again</button></p>':'');
  $('rail').innerHTML=STEPS.map((x,i)=>`<button data-step="${i}" class="${ticked('step-'+i)?'done':''}" ${i===step?'aria-current="step"':''} aria-label="Step ${i+1}: ${esc(x.title)}${ticked('step-'+i)?', done':''}" title="${esc(x.title)}">${i+1}</button>`).join('');
  $('step-done').checked=ticked('step-'+step);
  $('prev').disabled=step===0; $('next').disabled=step===STEPS.length-1;
}
function goStep(i,quiet){
  const back=document.activeElement&&document.activeElement.closest('#rail');
  step=Math.max(0,Math.min(STEPS.length-1,i|0)); shownParts=[]; drawStep(); $('panel').scrollTop=0;
  if(back) $('rail').children[step].focus();
  if(V&&page==='build'){V.mark([]);label([]);V.step(step);}
  if(!quiet) setHash('build-'+(step+1));
}
function showPart(id){
  shownParts=shownParts[0]===id?[]:[id];
  if(V) V.mark(shownParts); label(shownParts);
  press(qa('[data-show]'),b=>b.dataset.show===shownParts[0]);
}

// Pages. The address ends in #print, #build-4 or #part-P7, so any of them can be bookmarked.
function setHash(h){if(location.hash.slice(1)!==h)try{history.replaceState(null,'','#'+h);}catch{}}
const scrolls={};
// The parts of the stage that floating controls cover: left, right, top, bottom.
function edges(){
  if(page==='sign') return !STACKED.matches?[$('panel').offsetWidth,0,0,$('dock').offsetHeight]:[0,0,0,0];
  if(page==='explore') return !SMALL.matches?[0,$('layers').hidden?0:$('layers').offsetWidth+16,50,56]:STACKED.matches?[0,0,44,58]:[0,0,8,58];
  return [0,0,0,0];
}
function show(name){
  const was=page, studio=PAGES.indexOf(name)<3;
  if(was) scrolls[was]=$('main').scrollTop;
  page=name;
  $('studio').hidden=!studio;
  if(studio) $('studio').dataset.mode=name;
  for(const p of PAGES.slice(3)) $(p).hidden=p!==name;
  qa('nav a').forEach(a=>a.hash==='#'+name?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
  $('main').scrollTop=scrolls[name]||0; if(was!==name) $('panel').scrollTop=0;
  if(name==='print') drawPictures();
  screenPage(name==='screen');
  if(!V) return;
  V.enter(studio?name:null,edges());
  if(was===name) return;
  if(name==='explore') showPicked();
  else if(name==='build'){V.mark(shownParts);label(shownParts);V.step(step,true);}
  else if(name==='sign'){V.mark([]);figure();}
}
function route(){
  const raw=location.hash.slice(1), [head,...rest]=raw.split('-'), n=parseInt(rest[0],10);
  if(head==='part'){
    const id=Object.keys(INFO).find(k=>INFO[k][0]===String(rest[0]).toUpperCase());
    show('explore'); if(id) pick(id,{reveal:true}); return;
  }
  const name=OLD[head]||head;
  if(name==='build'){if(n)goStep(n-1,true);show('build');return;}
  if(VIEWS[name]){show('explore');setView(name);return;}
  show(PAGES.includes(name)?name:page||'sign');
  if(name==='screen'&&rest[0]) screenPage.open(rest[0]);   // #screen-wifi opens the app on that page
}
function see(id){show('explore');setHash(INFO[id]?'part-'+INFO[id][0]:'explore');pick(id,{reveal:true});if(V)V.focus([id]);}
function jump(name,id){setHash(name);show(name);const el=$(id);if(el){el.scrollIntoView({block:'center'});const f=el.querySelector('input');if(f)f.focus({preventScroll:true});}}

// Print page.
const tickOf=p=>p.rev?p.file+'@'+p.rev:p.file;   // a changed part gets a fresh tick, and the old one stays
const printed=p=>ticked(tickOf(p)), again=p=>!!p.rev&&!printed(p)&&ticked(p.file);
const partName=p=>p.name||INFO[printParts(p)[0]][1];
const printParts=p=>p.parts||[Object.keys(INFO).find(n=>INFO[n][0]===p.codes[0])];
function drawPrints(){
  $('prints').innerHTML=PRINTS.map(({title,about,files})=>`<div class="group"><div class="head"><h2>${title}</h2><p>${about}</p></div><div class="grid">${files.map(p=>{
    const n=printParts(p)[0], name=partName(p);
    return `<article class="part ${printed(p)?'done':''}" id="p-${p.codes[0]}"><canvas width="320" height="240" data-pic="${p.file}" aria-hidden="true"></canvas><div>
      <div class="head"><h3>${esc(name)}</h3><span class="code">${p.codes.join(', ')}</span></div>
      <p>${p.size}${p.size.includes('×')?' mm':''}</p><p class="flag" data-flag="${p.file}"></p>${p.note?`<p class="note">${esc(p.note)}</p>`:''}<code>${p.file}</code></div>
      <footer><label class="tick">${box(tickOf(p),false,name+' printed')}<span>Printed</span></label><button data-see="${esc(n)}" aria-label="See ${esc(name)} in 3D">See in 3D</button></footer></article>`;}).join('')}</div></div>`).join('');
}
let drawn=false;
function drawPictures(){
  if(drawn||!V||page!=='print') return;
  drawn=true;
  setTimeout(()=>{try{V.pictures(FILES.map(p=>({parts:printParts(p),white:p.file.startsWith('WHITE'),canvas:document.querySelector(`[data-pic="${p.file}"]`)})));}catch(e){console.error(e);}},30);
}
const meter=(id,have,all,what)=>{$(id).innerHTML=`${have} of ${all} ${what}<span><i style="width:${have/all*100}%"></i></span>`;};
const needed=BUY.filter(g=>g.group!=='Optional').flatMap(g=>g.items);
// What is left to print, and why a part is asked for again.
function flags(){
  for(const p of FILES){
    const el=document.querySelector(`[data-flag="${p.file}"]`);
    el.textContent=printed(p)?'':p.wait?'Wait. '+p.wait:again(p)?'Print again. '+p.changed:p.rev?'Changed. '+p.changed:'';
    el.hidden=!el.textContent;
  }
  const open=FILES.filter(p=>!printed(p)), row=(title,list)=>list.length?`<div><h3>${title}</h3><p class="chips">${list.map(p=>`<button data-to="p-${p.codes[0]}">${chip({code:p.codes[0],kind:''})}<span>${esc(partName(p))}</span></button>`).join('')}</p></div>`:'';
  const html=row('Print now',open.filter(p=>!p.wait))+row('Wait',open.filter(p=>p.wait))||'<p>Everything is printed.</p>';
  if($('todo').dataset.now!==html){$('todo').innerHTML=html;$('todo').dataset.now=html;}
}
function meters(){
  flags();
  meter('print-meter',FILES.filter(printed).length,FILES.length,'files printed');
  meter('buy-meter',needed.filter(i=>ticked('buy-'+i.id,i.have)).length,needed.length,'in hand');
}
function drawBuys(){
  $('buys').innerHTML=BUY.map(({group,items})=>{
    const list=items.filter(i=>!left||!ticked('buy-'+i.id,i.have));
    return list.length?`<div class="group"><h2>${group}</h2><div>${list.map(i=>{
      const got=ticked('buy-'+i.id,i.have), link=(name,url)=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(name)}</a>`;
      return `<div class="item ${got?'done':''}" id="b-${i.id}">${box('buy-'+i.id,i.have,'Have '+i.name)}<div class="name">${i.url?link(i.name,i.url):esc(i.name)}<small>${esc(i.spec)}</small></div>
        <p>${esc(i.why)}${i.also?` Also: ${i.also.map(a=>link(...a)).join(', ')}.`:''}</p><div class="side"><b>${esc(i.qty)}</b>${i.show?`<button data-see="${esc(i.show)}" aria-label="See ${esc(i.name)} in 3D">3D</button>`:''}</div></div>`;}).join('')}</div></div>`:'';
  }).join('')||'<p>You have everything on the list.</p>';
  press(qa('[data-left]'),b=>b.dataset.left===String(left));
}

// Shared ticks: one document each, {key, on}. A change made here wins until it is sent. Otherwise the database wins.
let cloud=null, live=false;
const sending=new Set();
const noteSaved=t=>{if($('saved').textContent!==t)$('saved').textContent=t;};
async function send(id){
  if(!live||sending.has(id)||!unsent.has(id)) return;
  sending.add(id);
  let tries=0;
  while(unsent.has(id)){
    const on=ticks[id];
    try{
      await cloud.doc(id.replace(/[^\w.@-]/g,'_')).set({key:id,on});
      if(ticks[id]===on){unsent.delete(id);keep();}
      tries=0;
    }catch(e){
      if(++tries>2){console.error(e);noteSaved('Some checkmarks are saved only in this browser for now. They sync when you open the page again.');break;}
      await new Promise(r=>setTimeout(r,800*tries+Math.random()*400));
    }
  }
  sending.delete(id);
  if(!unsent.size) noteSaved('Checkmarks are saved with this page, on all your devices.');
}
function drawTicks(){
  for(const b of qa('[data-tick]')){
    const on=ticked(b.dataset.tick,!!b.dataset.start); if(b.checked===on) continue;
    b.checked=on; const row=b.closest('.part,.item,li'); if(row) row.classList.toggle('done',on);
  }
  if(left) drawBuys();
  qa('#rail button').forEach((b,i)=>{const on=ticked('step-'+i);b.classList.toggle('done',on);b.setAttribute('aria-label',`Step ${i+1}: ${STEPS[i].title}${on?', done':''}`);});
  $('step-done').checked=ticked('step-'+step);
  meters();
}
async function syncTicks(){
  const db=self.claude&&self.claude.use?await self.claude.use('db'):null;
  if(!db) return;
  cloud=db.collection('ticks');
  cloud.onSnapshot(snap=>{
    const stored=new Set();
    for(const d of snap.docs){
      const {key,on}=d.data()||{}; if(typeof key!=='string'||typeof on!=='boolean') continue;
      stored.add(key); if(!unsent.has(key)) ticks[key]=on;
    }
    if(!snap.metadata.fromCache&&!live){   // first full answer: send what only this browser knows
      live=true;
      for(const id in ticks) if(typeof ticks[id]==='boolean'&&!stored.has(id)) unsent.add(id);
      if(!unsent.size) noteSaved('Checkmarks are saved with this page, on all your devices.');
    }
    keep(); drawTicks();
    if(live) [...unsent].forEach(send);
  },e=>{console.error(e);live=false;noteSaved('Checkmarks are saved only in this browser for now. Reload the page to sync them.');});
}

// Fixed lists.
$('facts').innerHTML=FACTS.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('');
$('groups').innerHTML=GROUPS.map(([id,name])=>`<label><input type="checkbox" id="g-${id}" data-group="${id}" ${id==='wires'?'':'checked'}>${name}</label>`).join('');
const SWATCH={gold:'#ffc04a',white:'#fff6e4',red:'#ff4a35',green:'#4fe07a',blue:'#4a8cff'};
$('lights').innerHTML=Object.keys(LIGHTS).map(k=>`<button class="swatch" data-led="${k}" aria-label="${cap(k)} LEDs" title="${cap(k)}"><i style="--c:${SWATCH[k]}"></i></button>`).join('')+'<button data-led="off">LEDs off</button>';
const tickRow=(id,html,label)=>`<li class="${ticked(id)?'done':''}"><label>${box(id,false,label)}<span>${html}</span></label></li>`;
$('measure').innerHTML=MEASURE.map(([n,t,u])=>tickRow('measure-'+n,`<strong>${n}:</strong> ${esc(t)}${u.length?' Affects '+u.map(c=>`<span class="code">${c}</span>`).join(' ')+'.':''}`,n+' checked')).join('');
$('bringup').innerHTML=BRINGUP.map((t,i)=>tickRow('bringup-'+i,esc(t),`Bring-up step ${i+1} done`)).join('');
$('load').innerHTML=POWER.map(([n,a,why])=>`<div class="load"><span>${n}</span><span class="bar"><i style="width:${a/2*78}%"></i>${a.toFixed(1)} A</span><small>${why}</small></div>`).join('');
$('owned').textContent=OWNED;
$('bends').innerHTML=DATA.wires.filter(w=>routeOf(w)===w.name).map(w=>`<tr><td>${esc(w.name)}</td><td>${esc(w.kind)}</td><td class="n">${w.required.toFixed(1)} mm</td><td class="n">${w.actual===null?'Straight':w.actual.toFixed(1)+' mm'}</td><td class="n">${w.length} mm</td><td>${w.ok?'Pass':'Too tight'}</td></tr>`).join('');
{
  const j=DATA.wires.filter(w=>routeOf(w)!==w.name), tight=Math.min(...j.map(w=>w.actual??99));
  $('bend-note').textContent=`The ${j.length} LED corner jumpers use short, flexible wire with a ${j[0].required.toFixed(1)} mm minimum. The tightest reaches ${tight.toFixed(1)} mm. Minimums are planning rules: about 3 times the outer diameter for hookup wire and 4 times for USB cable. Check them against your actual cables.`;
  for(const t of qa('.stack')){const heads=qa('th',t).map(h=>h.textContent);qa('tbody tr',t).forEach(r=>[...r.cells].forEach((c,i)=>c.dataset.l=heads[i]));}
}

function syncSign(){
  const s=V?V.state:{scene:'sign',angle:'front',dim:true,led:'gold',ledOn:true};
  press(qa('[data-sign]'),b=>{const [k,v]=b.dataset.sign.split(':');return String(s[k])===v;});
  press(qa('[data-led]'),b=>b.dataset.led===(s.ledOn?s.led:'off'));
  $('leds').setAttribute('aria-pressed',String(s.ledOn)); $('leds').textContent=s.ledOn?'LEDs lit':'LEDs off';
}
const ACTS={
  focus:()=>V.focus(picked), reveal(){picked.forEach(id=>V.reveal(id,true));showPicked();}, several(){several=!several;drawCard();}, clear:()=>pick(null),
  hide(){V.hide(picked);pick(null);}, solo(){V.solo(picked);drawCard();}, unhide(){V.unhide();drawCard();},
  print:()=>jump('print','p-'+describe(picked[0]).print.codes[0]),
  buy(){left=false;drawBuys();jump('buy','b-'+describe(picked[0]).buy.id);},
  replay(){if(V)V.step(step);},
};
document.addEventListener('click',e=>{
  const b=e.target.closest('button,a[href^="#"]'); if(!b) return;
  const d=b.dataset;
  if(b.tagName==='A'){e.preventDefault();const h=b.hash.slice(1);setHash(h==='build'?'build-'+(step+1):h);show(h);}
  else if(d.pick!==undefined){
    const more=several||e.ctrlKey||e.metaKey||e.shiftKey, only=picked.length===1&&same(d.pick,picked[0]);
    pick(only&&!more?null:d.pick,{reveal:true,more});
  }
  else if(d.drop) pick(d.drop,{more:true});
  else if(d.act) ACTS[d.act]();
  else if(d.view) setView(d.view);
  else if(d.zoom&&V) d.zoom==='home'?V.home():V.zoomBy(d.zoom==='in'?.8:1.25);
  else if(d.sign&&V){const [k,v]=d.sign.split(':');V.sign({[k]:k==='dim'?v==='true':v});syncSign();figure();}
  else if(d.led&&V){V.sign(d.led==='off'?{ledOn:false}:{led:d.led,ledOn:true});syncSign();}
  else if(d.step) goStep(+d.step);
  else if(d.show) showPart(d.show);
  else if(d.left){left=d.left==='true';drawBuys();}
  else if(d.to) $(d.to).scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
  else if(d.see){if(VIEWS[d.see]){setHash('explore');show('explore');pick(null);setView(d.see);}else see(d.see);}
});
document.addEventListener('change',e=>{
  const t=e.target, d=t.dataset;
  if(d.tick){
    setTick(d.tick,t.checked);
    const row=t.closest('.part,.item,li'); if(row) row.classList.toggle('done',t.checked);
    meters();
  }else if(d.group&&V){V.group(d.group,t.checked);drawCard();}
  else if(t.id==='step-done'){setTick('step-'+step,t.checked);drawStep();}
  else if(t.id==='closeups'&&t.value) setView(t.value);
});
$('prev').onclick=()=>goStep(step-1);
$('next').onclick=()=>goStep(step+1);
$('leds').onclick=()=>{if(V){V.sign({ledOn:!V.state.ledOn});syncSign();}};
$('explode').oninput=e=>{if(V)V.explode(e.target.value/100);};
$('cut').oninput=e=>{if(V)V.cut(1-e.target.value/100);};
$('find').oninput=drawList;
$('find').onkeydown=e=>{if(e.key!=='Enter')return;
  const rows=qa('#list [data-pick]'), q=e.target.value.trim().toLowerCase(), first=rows.find(b=>b.textContent.toLowerCase().includes(q))||rows[0];   // a name beats a mention
  if(first)pick(first.dataset.pick,{reveal:true});};
function layers(open){$('layers').hidden=!open;$('layers-open').setAttribute('aria-expanded',String(open));}
$('layers-open').onclick=()=>{layers($('layers').hidden);if(V&&!SMALL.matches)V.enter('explore',edges());};
layers(innerWidth>1100&&!SMALL.matches);
// Full view: on a small screen the model can take the panel's room too.
function grow(on){$('studio').classList.toggle('grown',on);$('grow').setAttribute('aria-pressed',String(on));if(V&&page==='explore')V.enter(page,edges());}
$('grow').onclick=()=>grow(!$('studio').classList.contains('grown'));
// On a small screen the view buttons move into the close-ups dropdown, so the model keeps their room.
function fitViews(){
  const list=$('closeups'); qa('.view',list).forEach(o=>o.remove());
  if(SMALL.matches) list.options[0].after(...qa('[data-view]').map(b=>{const o=new Option(b.textContent,b.dataset.view);o.className='view';return o;}));
  else grow(false);
  list.setAttribute('aria-label',SMALL.matches?'View':'Close-up view');
  showView(V?V.state.view:'front');
}
SMALL.addEventListener('change',fitViews); fitViews();
document.addEventListener('keydown',e=>{
  const field=e.target.closest('input,select,textarea');
  if(e.key==='Escape'&&page==='explore'){if(e.target.id==='find'&&$('find').value)return;pick(null);}
  if(page==='build'&&!field&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&(e.key==='ArrowLeft'||e.key==='ArrowRight')) goStep(step+(e.key==='ArrowRight'?1:-1));
});
addEventListener('hashchange',route);
let sizing; addEventListener('resize',()=>{clearTimeout(sizing);sizing=setTimeout(()=>{if(V&&PAGES.indexOf(page)<3)V.enter(page,edges());},100);});

// If the page is updated while open, come back to the same place.
const hot=self.claude&&self.claude.hot;
if(hot&&hot.snapshot) hot.snapshot(()=>({page,step,picked,find:$('find').value}));
function start(was={}){
  if(typeof was.find==='string') $('find').value=was.find;
  if(Number.isInteger(was.step)&&was.step>=0&&was.step<STEPS.length) step=was.step;
  drawList(); drawCard(); drawStep(); drawPrints(); drawBuys(); meters(); syncSign();
  if(PAGES.includes(was.page)) show(was.page); else route();
  for(const id of [was.picked].flat()) if(typeof id==='string'&&(INFO[id]||id.startsWith('wire:')&&ROUTES.includes(id.slice(5)))&&!picked.some(p=>same(p,id))) pick(id,{more:true});
}
if(hot&&hot.ready) hot.ready(d=>start(d||{})); else start(hot&&hot.data||{});

syncTicks().catch(e=>console.error(e));

createViewer($('stage'),{
  pick:(id,point,more)=>{if(page==='build'){if(id&&INFO[id]){shownParts=[id];V.mark([id],point);label([id]);press(qa('[data-show]'),b=>same(b.dataset.show,id));}else if(!id){shownParts=[];V.mark([]);label([]);press(qa('[data-show]'),()=>false);}else{shownParts=[];V.mark([id],point);label([id]);}}else pick(id,{point,more:more||several});},
  tags:placeTags,
}).then(v=>{
  V=v; $('fail').remove();
  const go=page; page='';
  if(VIEWS[location.hash.slice(1)]) setView(location.hash.slice(1));
  show(go); picked.forEach(id=>V.reveal(id,true)); if(page==='explore') showPicked(); syncSign(); syncLayers();
  window.blockP=v;   // for checks from the browser console
}).catch(e=>{
  $('fail').textContent='The 3D view could not start in this browser. The part list, build steps and other pages still work.';
  console.error(e);
});
