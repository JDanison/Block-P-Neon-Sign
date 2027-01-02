// The Screen page: the sign's real touchscreen app (screen.html, from build_screen.py) shown up close or set into a
// drawing of the sign, whose lights follow the app. Sizes are in mm, from the sign's top left corner, y down.
// Nothing here runs on a timer: a light is drawn only when it changes, and every glide is one the graphics chip does.
const screenPage=(()=>{
  const el=id=>document.getElementById(id), W=1280, H=800, MM=315, EDGE=10, PICTURE=172.2, PICTURE_H=107.6, BEZEL=26;
  const stage=el('sc-stage'), slot=el('sc-slot'), world=el('sc-world'), hold=el('sc-hold'), dim=el('sc-dim'), body=el('sc-body'), glow=el('sc-glow'), halo=el('sc-halo'), mini=el('sc-mini'), root=el('screen'), note=el('sc-note');
  const still=matchMedia('(prefers-reduced-motion:reduce)');
  let frame=null, layout=null, cols=12, rows=8, leds=null, grid=null, info=null, on=false, view='near', sound=false, late=0, ready=false, tour=null, want=null, due=false, big=null, small=null;
  const tell=m=>{if(frame&&frame.contentWindow) frame.contentWindow.postMessage(m,'*');};

  function load(){
    leds=grid=info=null; ready=false; root.classList.remove('live'); say('Starting the sign…');
    const f=document.createElement('iframe');
    f.title='The sign’s touchscreen'; f.setAttribute('sandbox','allow-scripts'); f.src='screen.html'; f.width=W; f.height=H;
    if(frame) frame.remove(); hold.prepend(f); frame=f; setTour(null);
    clearTimeout(late); late=setTimeout(()=>{if(!ready) say('The screen did not load here.','Try again');},15000);
  }
  // A line over the screen, with a button if there is something to do
  function say(text,button){note.hidden=!text; note.replaceChildren(); if(!text) return;
    const p=document.createElement('p'); p.textContent=text; note.append(p);
    if(button){const b=document.createElement('button'); b.textContent=button; b.onclick=()=>button==='Try again'?load():tell({plugIn:true}); note.append(b);}
  }
  addEventListener('message',e=>{
    if(!frame||e.source!==frame.contentWindow||!e.data) return;
    const m=e.data;
    if(m.blockP==='hello'){if(!layout){layout=shape(m.layout);cols=m.cols;rows=m.rows;} arrange(); tell({show:on&&!document.hidden});}
    else if(m.blockP==='ready'){ready=true;clearTimeout(late);say('');root.classList.add('live');if(want)tell({open:want});want=null;}
    else if(m.blockP==='lights'){if(m.frame)leds=m.frame;if(m.grid)grid=m.grid;redraw();}
    else if(m.blockP==='info'){
      info=m.info; const off=info.power==='off'; if(ready||off) say(off?'The sign is off.':'',off?'Plug it back in':'');
      frame.style.transform=info.rotation===0?'rotate(180deg)':''; dim.style.opacity=(.75*(1-info.brightness/100)).toFixed(3);
    }
    else if(m.blockP==='drums') m.hits.forEach(h=>drum(...h));
    else if(m.blockP==='tour') setTour(m.name);
  });
  function setTour(name){tour=name; for(const b of root.querySelectorAll('[data-tour]')) b.setAttribute('aria-pressed',String(b.dataset.tour===name));}

  // ---------- the sign's shape ----------
  const far=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
  function shape(l){
    const tall=MM/l.aspect, at=([x,y])=>[x*MM,y*tall], out=l.outline.map(at), n=out.length;
    const turn=out.reduce((a,[x,y],i)=>{const [u,v]=out[(i+1)%n];return a+x*v-u*y;},0)>0?1:-1;
    const normal=(a,b)=>{const d=far(a,b);return [-(b[1]-a[1])/d*turn,(b[0]-a[0])/d*turn];};
    const inner=out.map((p,i)=>{const a=normal(out[(i+n-1)%n],p),b=normal(p,out[(i+1)%n]);return [p[0]+EDGE*(a[0]+b[0]),p[1]+EDGE*(a[1]+b[1])];});
    const s=[l.screen[0]*MM,l.screen[1]*tall,l.screen[2]*MM,l.screen[3]*tall];
    // The tube runs down the middle of the white edge: each LED sits at the nearest point of that line
    const mid=out.map(([x,y],i)=>[(x+inner[i][0])/2,(y+inner[i][1])/2]);
    const onto=p=>mid.map((a,i)=>{const b=mid[(i+1)%n],u=b[0]-a[0],v=b[1]-a[1],t=Math.max(0,Math.min(1,((p[0]-a[0])*u+(p[1]-a[1])*v)/(u*u+v*v)));return [a[0]+u*t,a[1]+v*t];}).reduce((a,b)=>far(b,p)<far(a,p)?b:a);
    const tube=l.positions.map(at).map(onto), m=tube.length;
    // Every stretch of the tube runs straight across or straight down, so each LED's part is two rectangles
    const nearest=mid.map(c=>tube.reduce((q,p,i)=>far(p,c)<far(tube[q],c)?i:q,0));
    const parts=w=>mid.map(([x,y],i)=>[nearest[i],x-w/2,y-w/2,w,w]).concat(tube.flatMap((b,i)=>[tube[(i+m-1)%m],tube[(i+1)%m]].map(a=>{
      const straight=Math.abs(a[0]-b[0])<.5||Math.abs(a[1]-b[1])<.5, h=[(a[0]+b[0])/2,(a[1]+b[1])/2], e=straight?h:mid.reduce((q,o)=>far(o,h)<far(q,h)?o:q);
      const end=straight?.3:w/2, across=Math.abs(e[0]-b[0])>=Math.abs(e[1]-b[1]), x=across?end:w/2, y=across?w/2:end;
      return [i,Math.min(e[0],b[0])-x,Math.min(e[1],b[1])-y,Math.abs(e[0]-b[0])+2*x,Math.abs(e[1]-b[1])+2*y];
    })));
    // Light on the wall, worked out from every third LED on a coarse grid that the browser then smooths out
    const some=[]; for(let i=0;i<m;i+=3) some.push(tube[Math.min(i+1,m-1)]);
    const box=[PICTURE+9,PICTURE_H+9], round=some.map(([x,y])=>{const u=x/MM-.5,v=y/tall-.5,k=.5/Math.max(Math.abs(u),Math.abs(v),.01);return [(u*k+.5)*box[0],(v*k+.5)*box[1]];});
    return {tall,out,inner,leds:m,parts:[parts(EDGE),parts(EDGE*.62),parts(EDGE*.3)],hole:s,pic:[s[0]+(s[2]-PICTURE)/2,s[1]+(s[3]-PICTURE_H)/2],wall:spread(some,MM,tall,100,9,24),around:spread(round,...box,75,8,30)};
  }
  function spread(from,w,h,margin,cell,reach){
    const c=Math.ceil((w+2*margin)/cell), r=Math.ceil((h+2*margin)/cell), n=from.length, by=new Float32Array(c*r*n); let top=0;
    for(let i=0;i<c*r;i++){
      const x=(i%c+.5)*cell-margin,y=(Math.floor(i/c)+.5)*cell-margin,e=Math.min(1,(Math.min(i%c,c-1-i%c)*cell)/(margin*.8),(Math.min(Math.floor(i/c),r-1-Math.floor(i/c))*cell)/(margin*.8)),soft=e*e*(3-2*e);
      let all=0; for(let k=0;k<n;k++) all+=by[i*n+k]=soft/(1+(far([x,y],from[k])/reach)**2)**1.7; top=Math.max(top,all);
    }
    for(let i=0;i<by.length;i++) by[i]/=top;
    return {c,r,n,by,x:-margin,y:-margin,w:c*cell,h:r*cell};
  }

  // ---------- the drawing ----------
  // An LED's numbers are how long each colour is lit, which eyes don't see evenly: 255, 85, 0 looks gold, not orange
  const SEEN=Array.from({length:256},(_,i)=>(i/255)**(1/2.2));
  function colours(){
    const n=layout.leds, raw=new Float32Array(3*n), css=new Float32Array(3*n);
    if(leds) for(let i=0;i<3*n;i+=3){const r=leds[i],g=leds[i+1],b=leds[i+2],top=Math.max(r,g,b); if(top) for(let k=0;k<3;k++) raw[i+k]=top*SEEN[Math.round(leds[i+k]*255/top)];}
    for(let i=0;i<3*n;i++) css[i]=.5*raw[i]+.25*raw[(i+3*n-3)%(3*n)]+.25*raw[(i+3)%(3*n)];     // the white cover spreads each LED into its neighbours
    return css;
  }
  function wall(c,f,css){
    if(c.width!==f.c||c.height!==f.r){c.width=f.c;c.height=f.r;}
    const g=c.getContext('2d'), d=g.createImageData(f.c,f.r), px=d.data, from=new Float32Array(3*f.n);
    for(let k=0;k<f.n;k++) for(let j=0;j<3;j++) for(let q=0;q<3;q++) from[3*k+q]+=css[3*((3*k+j)%(css.length/3))+q]/3;
    for(let i=0,w=0;i<f.c*f.r;i++){
      let R=0,G=0,B=0; for(let k=0;k<3*f.n;k+=3,w++){const v=f.by[w];R+=from[k]*v;G+=from[k+1]*v;B+=from[k+2]*v;}
      const top=Math.max(R,G,B); if(top<.5) continue; const u=255/top;
      px[4*i]=R*u;px[4*i+1]=G*u;px[4*i+2]=B*u;px[4*i+3]=Math.min(255,top);
    }
    g.putImageData(d,0,0);
  }
  const trace=(g,p)=>{g.beginPath();p.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();};
  // A canvas with the sign on it at s pixels a mm. What never changes is drawn once and kept
  function drawing(canvas,s,pad=0){
    canvas.width=Math.round((MM+2*pad)*s); canvas.height=Math.round((layout.tall+2*pad)*s);
    const face=document.createElement('canvas'), f=face.getContext('2d'); face.width=canvas.width; face.height=canvas.height; f.setTransform(s,0,0,s,pad*s,pad*s);
    trace(f,layout.inner); const sheen=f.createLinearGradient(0,0,MM*.7,layout.tall); sheen.addColorStop(0,'#201f20'); sheen.addColorStop(.5,'#131213'); sheen.addColorStop(1,'#0b0a0b'); f.fillStyle=sheen; f.fill();
    f.save(); f.clip(); f.lineWidth=5; f.strokeStyle='#0005'; f.stroke(); f.lineWidth=1; f.strokeStyle='#ffffff1c'; f.stroke(); f.restore();
    const [x,y,w,h]=layout.hole; f.fillStyle='#020202'; f.fillRect(x,y,w,h); f.lineWidth=.5; f.strokeStyle='#ffffff14'; f.strokeRect(x,y,w,h);
    return {s,pad,face,g:canvas.getContext('2d')};
  }
  const OFF=[57,54,50], DIM=[.8,1,1], WHITE=[0,.12,.42];
  function drawSign(d,css,withPicture){
    const g=d.g; g.setTransform(1,0,0,1,0,0); g.clearRect(0,0,g.canvas.width,g.canvas.height); g.setTransform(d.s,0,0,d.s,d.pad*d.s,d.pad*d.s);
    layout.parts.forEach((list,l)=>{ let was='';
      for(const [i,x,y,w,h] of list){
        const top=Math.max(css[3*i],css[3*i+1],css[3*i+2])/255, c=k=>{const v=css[3*i+k]*DIM[l]+(1-top)**2*OFF[k];return v+(255-v)*WHITE[l]*top|0;}, now=`rgb(${c(0)},${c(1)},${c(2)})`;
        if(now!==was) g.fillStyle=was=now; g.fillRect(x,y,w,h);
      }});
    g.setTransform(1,0,0,1,0,0); g.drawImage(d.face,0,0);
    if(withPicture&&grid){
      const t=drawSign.tiny??=document.createElement('canvas'),q=t.getContext('2d'); t.width=cols;t.height=rows;
      const m=q.createImageData(cols,rows); for(let i=0;i<cols*rows;i++){for(let k=0;k<3;k++)m.data[4*i+k]=grid[3*i+k];m.data[4*i+3]=255;} q.putImageData(m,0,0);
      g.setTransform(d.s,0,0,d.s,d.pad*d.s,d.pad*d.s); g.imageSmoothingEnabled=true; g.drawImage(t,...layout.pic,PICTURE,PICTURE_H);
    }
  }
  function redraw(){if(due||!on)return;due=true;requestAnimationFrame(()=>{due=false;if(on&&layout)draw();});}
  function draw(){
    const css=colours();
    if(small) drawSign(small,css,true);
    if(!big||full()) return;
    if(view==='far'){drawSign(big,css);wall(glow,layout.wall,css);} else wall(halo,layout.around,css);
  }

  // ---------- where everything goes ----------
  const full=()=>root.classList.contains('full');
  const put=(e,x,y,w,h)=>Object.assign(e.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px'});
  function arrange(glide){
    const w=stage.clientWidth,h=stage.clientHeight; if(!on||!layout||!w||!h) return;
    root.classList.toggle('glide',!!glide&&!still.matches);
    const sx=slot.offsetLeft,sy=slot.offsetTop,sw=slot.offsetWidth,sh=slot.offsetHeight, dpr=Math.min(2,devicePixelRatio||1);
    if(full()){
      root.classList.remove('beside');
      if(h>w){const k=Math.min((h-104)/W,w/H); hold.style.transform=`translate(${(w+H*k)/2}px,${(h-W*k)/2}px) rotate(90deg) scale(${k})`;}
      else{   // the Exit button gets a strip of its own, beside the screen or below it, whichever leaves more
        const beside=Math.min((w-128)/W,h/H), below=Math.min(w/W,(h-104)/H), k=Math.max(beside,below); root.classList.toggle('beside',beside>below);
        hold.style.transform=`translate(${(w-W*k)/2}px,${(h-H*k)/2}px) rotate(0deg) scale(${k})`;
      }
      return;
    }
    const far=Math.min(sw*.96/MM,sh*.98/layout.tall), fx=sx+(sw-MM*far)/2, fy=sy+(sh-layout.tall*far)/2, [px,py]=layout.pic;
    const k=Math.min(sw/(W+2*BEZEL),sh/(H+2*BEZEL)), x=sx+(sw-W*k)/2, y=sy+(sh-H*k)/2, near=W*k/PICTURE;
    if(!big||Math.abs(big.s-far*dpr)>.001){
      big=drawing(body,far*dpr); put(body,0,0,MM*far,layout.tall*far); const q=layout.wall; put(glow,q.x*far,q.y*far,q.w*far,q.h*far);
    }
    const q=layout.around; put(halo,x+(q.x-4.5)*near,y+(q.y-4.5)*near,q.w*near,q.h*near);
    hold.style.transform=view==='near'?`translate(${x}px,${y}px) rotate(0deg) scale(${k})`:`translate(${fx+px*far}px,${fy+py*far}px) rotate(0deg) scale(${PICTURE*far/W})`;
    world.style.transform=view==='near'?`translate(${x-px*near}px,${y-py*near}px) scale(${near/far})`:`translate(${fx}px,${fy}px) scale(1)`;
    const mw=mini.clientWidth, ms=mw/(MM+16)*dpr; if(!mw) small=null; else if(!small||Math.abs(small.s-ms)>.001) small=drawing(mini,ms,8);
    draw();
  }
  new ResizeObserver(()=>arrange()).observe(slot);

  // ---------- drums ----------
  let air=null, noise=null, loud=null;
  function setSound(want){
    sound=want;
    if(want&&!air){try{
      air=new (self.AudioContext||self.webkitAudioContext)(); loud=air.createGain(); loud.connect(air.destination);
      noise=air.createBuffer(1,air.sampleRate,air.sampleRate); const d=noise.getChannelData(0); for(let i=0;i<d.length;i++)d[i]=Math.random()*2-1;
    }catch{air=null;sound=false;}}
    if(air&&want) air.resume().catch(()=>{});
    if(loud&&!want) loud.gain.value=0;
    el('sc-sound').setAttribute('aria-pressed',String(sound)); el('sc-sound').lastElementChild.textContent=sound?'Sound on':'Sound off';
  }
  function drum(after,what,hard){
    if(!sound||!air||air.state!=='running'||!on||document.hidden||!info||!info.volume) return;
    loud.gain.value=(info.volume/100)**1.2*1.4;
    const t=air.currentTime+Math.max(0,Math.min(.5,after)), g=air.createGain(), long={bass:.34,snare:.13,cymbal:.9}[what]; if(!long) return;
    g.connect(loud); g.gain.setValueAtTime(hard*(what==='bass'?1:.5),t); g.gain.exponentialRampToValueAtTime(.001,t+long);
    let s;
    if(what==='bass'){s=air.createOscillator();s.frequency.setValueAtTime(115,t);s.frequency.exponentialRampToValueAtTime(46,t+.16);s.connect(g);}
    else{s=air.createBufferSource();s.buffer=noise;const f=air.createBiquadFilter();f.type='highpass';f.frequency.value=what==='snare'?1400:5200;s.connect(f);f.connect(g);}
    s.start(t); s.stop(t+long);
  }

  // ---------- controls ----------
  function setView(v){view=v; for(const b of root.querySelectorAll('.seg [data-sc-view]')) b.setAttribute('aria-pressed',String(b.dataset.scView===v)); root.dataset.view=v; arrange(true);}
  function setFull(want){if(want===full())return;root.classList.toggle('full',want); arrange(); (want?el('sc-exit'):el('sc-full')).focus({preventScroll:true});}
  root.addEventListener('click',e=>{
    const b=e.target.closest('button'); if(!b) return;
    if(b.dataset.scView) setView(b.dataset.scView);
    else if(b.dataset.tour&&ready){if(b.dataset.tour!==tour){setTour(b.dataset.tour);tell({tour:b.dataset.tour});}}
    else if(b.id==='sc-sound') setSound(!sound);
    else if(b.id==='sc-full') setFull(true);
    else if(b.id==='sc-exit') setFull(false);
    else if(b.id==='sc-again') load();
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&full())setFull(false);});
  document.addEventListener('visibilitychange',()=>{if(frame)tell({show:on&&!document.hidden});});
  setView('near');

  const page=show=>{
    if(show===on) return;
    on=show;
    if(!on){setFull(false);tell({show:false});return;}
    if(!frame) load(); else tell({show:true});
    arrange();
  };
  page.open=name=>{if(ready)tell({open:name});else want=name;};
  return page;
})();
