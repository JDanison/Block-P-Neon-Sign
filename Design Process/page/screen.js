// The Screen page: the sign's real touchscreen app (screen.html, from build_screen.py) set into a drawing of
// the sign, whose lights follow the app. Sizes are in mm, from the sign's top left corner, y down.
const screenPage=(()=>{
  const el=id=>document.getElementById(id), W=1280, H=800, MM=315, EDGE=10, PICTURE=172.2, PICTURE_H=107.6;
  const stage=el('sc-stage'), body=el('sc-body'), glow=el('sc-glow'), mini=el('sc-mini'), root=el('screen'), note=el('sc-note');
  let frame=null, layout=null, cols=12, rows=8, leds=null, grid=null, info=null, on=false, view='near', cam=null, sound=false, late=0, ready=false, tour=null, fresh=true;
  const tell=m=>{if(frame&&frame.contentWindow) frame.contentWindow.postMessage(m,'*');};

  function load(){
    layout=leds=grid=info=null; ready=false; say('Starting the sign…');
    const f=document.createElement('iframe');
    f.title='The sign’s touchscreen'; f.setAttribute('sandbox','allow-scripts'); f.src='screen.html'; f.width=W; f.height=H;
    if(frame) frame.remove(); el('sc-hold').prepend(f); frame=f; setTour(null);
    clearTimeout(late); late=setTimeout(()=>{if(!ready) say('The screen did not load here.','Try again');},15000);
  }
  // A line over the screen, with a button if there is something to do
  function say(text,button){note.hidden=!text; note.replaceChildren(); if(!text) return;
    const p=document.createElement('p'); p.textContent=text; note.append(p);
    if(button){const b=document.createElement('button'); b.className='gold'; b.textContent=button; b.onclick=()=>button==='Try again'?load():tell({plugIn:true}); note.append(b);}
  }
  addEventListener('message',e=>{
    if(!frame||e.source!==frame.contentWindow||!e.data) return;
    const m=e.data;
    if(m.blockP==='hello'){layout=shape(m.layout);cols=m.cols;rows=m.rows;tell({show:on&&!document.hidden});}
    else if(m.blockP==='ready'){ready=true;clearTimeout(late);say('');}
    else if(m.blockP==='lights'){leds=m.frame;if(m.grid)grid=m.grid;fresh=true;}
    else if(m.blockP==='info'){const was=info;info=m.info;if(ready||info.power==='off')say(info.power==='off'?'The sign is off.':'',info.power==='off'?'Plug it back in':'');if(!was||was.rotation!==info.rotation)cam=null;}
    else if(m.blockP==='drums') m.hits.forEach(h=>drum(...h));
    else if(m.blockP==='tour') setTour(m.name);
  });
  function setTour(name){tour=name; for(const b of root.querySelectorAll('[data-tour]')) b.setAttribute('aria-pressed',String(b.dataset.tour===name));}

  // ---------- the drawing ----------
  function shape(l){
    const tall=MM/l.aspect, at=([x,y])=>[x*MM,y*tall], out=l.outline.map(at), n=out.length;
    const turn=out.reduce((a,[x,y],i)=>{const [u,v]=out[(i+1)%n];return a+x*v-u*y;},0)>0?1:-1;
    const normal=(a,b)=>{const d=Math.hypot(b[0]-a[0],b[1]-a[1]);return [-(b[1]-a[1])/d*turn,(b[0]-a[0])/d*turn];};
    const inner=out.map((p,i)=>{const a=normal(out[(i+n-1)%n],p),b=normal(p,out[(i+1)%n]);return [p[0]+EDGE*(a[0]+b[0]),p[1]+EDGE*(a[1]+b[1])];});
    const s=[l.screen[0]*MM,l.screen[1]*tall,l.screen[2]*MM,l.screen[3]*tall];
    // The tube runs down the middle of the white edge: each LED sits at the nearest point of that line
    const mid=out.map(([x,y],i)=>[(x+inner[i][0])/2,(y+inner[i][1])/2]), far=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
    const onto=p=>mid.map((a,i)=>{const b=mid[(i+1)%n],u=b[0]-a[0],v=b[1]-a[1],t=Math.max(0,Math.min(1,((p[0]-a[0])*u+(p[1]-a[1])*v)/(u*u+v*v)));return [a[0]+u*t,a[1]+v*t];}).reduce((a,b)=>far(b,p)<far(a,p)?b:a);
    const spots=l.positions.map(at);
    return {tall,out,inner,mid,spots,tube:spots.map(onto),hole:s,pic:[s[0]+(s[2]-PICTURE)/2,s[1]+(s[3]-PICTURE_H)/2]};
  }
  // An LED's numbers are how long each colour is lit, which eyes don't see evenly: 255, 85, 0 looks gold, not orange
  const SEEN=Array.from({length:256},(_,i)=>(i/255)**(1/2.2));
  const seen=(f,i)=>{const r=f[i],g=f[i+1],b=f[i+2],top=Math.max(r,g,b);return top?[r,g,b].map(v=>top*SEEN[Math.round(v*255/top)]):[0,0,0];};
  const trace=(g,p)=>{g.beginPath();p.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();};
  function strip(g,wide,colour){
    const p=layout.tube,n=p.length; g.lineWidth=wide; g.lineCap='round'; g.lineJoin='miter';
    for(let i=0;i<n;i++){
      const b=p[i]; g.strokeStyle=colour(i); g.beginPath();
      [...half(p[(i+n-1)%n],b),b,...half(p[(i+1)%n],b).reverse()].forEach(([x,y],k)=>k?g.lineTo(x,y):g.moveTo(x,y)); g.stroke();
    }
  }
  // From halfway to the next LED. Round a corner it starts just past the corner, so the corner comes out square
  function half(a,b){
    const m=[(a[0]+b[0])/2,(a[1]+b[1])/2]; if(Math.abs(a[0]-b[0])<.5||Math.abs(a[1]-b[1])<.5) return [m];
    const far=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]), c=layout.mid.reduce((q,o)=>far(o,m)<far(q,m)?o:q), d=far(a,c)||1;
    return [[c[0]+(a[0]-c[0])/d,c[1]+(a[1]-c[1])/d],c];
  }
  function drawSign(g,c,withPicture){
    const n=layout.spots.length, raw=layout.spots.map((_,i)=>leds?seen(leds,3*i):[0,0,0]);
    const css=raw.map((c,i)=>c.map((v,k)=>.5*v+.25*raw[(i+n-1)%n][k]+.25*raw[(i+1)%n][k]));   // the white cover spreads each LED into its neighbours
    g.setTransform(c.s,0,0,c.s,c.x,c.y);
    g.save(); trace(g,layout.out); g.clip();
    g.fillStyle='#39352f'; g.fill();
    const lit=(c,white)=>{const top=Math.max(...c)/255;return `rgb(${c.map((v,k)=>{const x=v+(1-top)*[57,53,47][k];return x+(255-x)*white*top|0;})})`;};
    strip(g,EDGE+2,i=>lit(css[i],.06)); strip(g,EDGE*.45,i=>lit(css[i],.3));
    g.restore();
    trace(g,layout.inner); const f=g.createLinearGradient(0,0,MM*.6,layout.tall); f.addColorStop(0,'#1b1917'); f.addColorStop(1,'#0e0d0c'); g.fillStyle=f; g.fill();
    const [x,y,w,h]=layout.hole; g.fillStyle='#030303'; g.fillRect(x,y,w,h); g.strokeStyle='#2c2925'; g.lineWidth=.7; g.strokeRect(x,y,w,h);
    if(withPicture&&grid){
      const t=drawSign.tiny??=document.createElement('canvas'),q=t.getContext('2d'); t.width=cols;t.height=rows;
      const d=q.createImageData(cols,rows); for(let i=0;i<cols*rows;i++){d.data.set(grid.subarray(3*i,3*i+3),4*i);d.data[4*i+3]=255;} q.putImageData(d,0,0);
      g.imageSmoothingEnabled=true; g.drawImage(t,...layout.pic,PICTURE,PICTURE_H);
    }
    return css;
  }
  const fit=(c,w,h,dpr)=>{const a=Math.round(w*dpr),b=Math.round(h*dpr);if(c.width!==a||c.height!==b){c.width=a;c.height=b;}};
  const full=()=>root.classList.contains('full');
  const sideways=()=>full()&&stage.clientHeight>stage.clientWidth;
  // Where the sign goes: s is pixels per mm, x and y its top left corner
  function aim(w,h){
    if(sideways()){root.classList.remove('beside');return null;}
    const near=view==='near'||full(), [px,py]=layout.pic;
    if(near){
      // In full screen the Exit button gets a strip of its own, beside the screen or below it, whichever leaves more
      const m=full()?0:Math.min(w,h)*.035, room=(a,b)=>Math.min((w-2*m-a)/PICTURE,(h-2*m-b)/PICTURE_H), beside=full()?room(128,0):0, below=full()?room(0,104):0;
      const s=full()?Math.max(beside,below):room(0,0); root.classList.toggle('beside',beside>below);
      return {s,x:w/2-(px+PICTURE/2)*s,y:h/2-(py+PICTURE_H/2)*s};}
    const s=Math.min(w*.86/MM,h*.88/layout.tall); return {s,x:(w-MM*s)/2,y:(h-layout.tall*s)/2};
  }
  const still=matchMedia('(prefers-reduced-motion:reduce)');
  function paint(){
    if(!on) return;
    requestAnimationFrame(paint);
    if(!layout||!frame) return;
    const w=stage.clientWidth,h=stage.clientHeight; if(!w||!h) return;
    if(!fresh&&cam&&cam.still&&cam.w===w&&cam.h===h) return;   // nothing has moved: the lights change 30 times a second at most
    fresh=false;
    const to=aim(w,h), flip=info&&info.rotation===0;
    if(to){
      cam=cam&&cam.w===w&&cam.h===h&&!still.matches?{s:cam.s+(to.s-cam.s)*.16,x:cam.x+(to.x-cam.x)*.16,y:cam.y+(to.y-cam.y)*.16,w,h}:{...to,w,h};
      if(Math.abs(cam.s-to.s)<.002&&Math.abs(cam.x-to.x)+Math.abs(cam.y-to.y)<.5) cam={...to,w,h,still:true};
      const k=PICTURE*cam.s/W, x=cam.x+layout.pic[0]*cam.s, y=cam.y+layout.pic[1]*cam.s;
      place(flip?`translate(${x+W*k}px,${y+H*k}px) rotate(180deg) scale(${k})`:`translate(${x}px,${y}px) scale(${k})`);
      const dpr=Math.min(2,devicePixelRatio||1); fit(body,w,h,dpr);
      const g=body.getContext('2d'); g.setTransform(1,0,0,1,0,0); g.clearRect(0,0,body.width,body.height);
      const css=drawSign(g,{s:cam.s*dpr,x:cam.x*dpr,y:cam.y*dpr});
      fit(glow,w,h,.2); const q=glow.getContext('2d'); q.setTransform(1,0,0,1,0,0); q.clearRect(0,0,glow.width,glow.height);
      q.setTransform(cam.s*.2,0,0,cam.s*.2,cam.x*.2,cam.y*.2); strip(q,20,i=>`rgb(${css[i].map(v=>v|0)})`);
      body.hidden=glow.hidden=false;
    }else{
      const k=Math.min((h-104)/W,w/H), x=(w+H*k)/2, y=(h-W*k)/2; cam=null; body.hidden=glow.hidden=true;
      place(flip?`translate(${x-H*k}px,${y+W*k}px) rotate(-90deg) scale(${k})`:`translate(${x}px,${y}px) rotate(90deg) scale(${k})`);
    }
    frame.style.filter=info&&info.brightness<100?`brightness(${(.25+.75*info.brightness/100).toFixed(3)})`:'';
    if(mini.clientWidth){
      const d=Math.min(2,devicePixelRatio||1),mw=mini.clientWidth,mh=mini.clientHeight,s=Math.min((mw-28)/MM,(mh-28)/layout.tall)*d; fit(mini,mw,mh,d);
      const g=mini.getContext('2d'); g.setTransform(1,0,0,1,0,0); g.clearRect(0,0,mini.width,mini.height); drawSign(g,{s,x:(mini.width-MM*s)/2,y:(mini.height-layout.tall*s)/2},true);
    }
  }
  let placed='';
  function place(t){if(t!==placed||frame.style.transform===''){placed=t;frame.style.transform=t;}}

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
    el('sc-sound').setAttribute('aria-pressed',String(sound)); el('sc-sound').textContent=sound?'Sound on':'Sound off';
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
  function setView(v){view=v; fresh=true; if(cam) cam.still=false; for(const b of root.querySelectorAll('[data-sc-view]')) b.setAttribute('aria-pressed',String(b.dataset.scView===v)); root.dataset.view=v;}
  function setFull(want){if(want===full())return;root.classList.toggle('full',want); cam=null; (want?el('sc-exit'):el('sc-full')).focus({preventScroll:true});}
  root.addEventListener('click',e=>{
    const b=e.target.closest('button'); if(!b) return;
    if(b.dataset.scView) setView(b.dataset.scView);
    else if(b.dataset.tour&&ready){const again=b.dataset.tour===tour;if(!again){setTour(b.dataset.tour);tell({tour:b.dataset.tour});if(STACKED.matches)root.scrollTo({top:0,behavior:still.matches?'auto':'smooth'});}}
    else if(b.id==='sc-sound') setSound(!sound);
    else if(b.id==='sc-full') setFull(true);
    else if(b.id==='sc-exit') setFull(false);
    else if(b.id==='sc-again') load();
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&full())setFull(false);});
  document.addEventListener('visibilitychange',()=>{if(frame)tell({show:on&&!document.hidden});});
  setView('near');

  return show=>{
    if(show===on) return;
    on=show;
    if(!on){setFull(false);tell({show:false});return;}
    if(!frame) load(); else tell({show:true});
    requestAnimationFrame(paint);
  };
})();
