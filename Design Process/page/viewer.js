// The one 3D scene behind Sign, Explore and Build. It draws only when something changes.
const VIEWS={
  front:{dir:[.28,.12,1],zoom:2.5}, back:{dir:[.35,.1,-1],zoom:2.5},
  inside:{dir:[.12,.1,-1],zoom:2.3,off:['cover'],on:['wires']},
  below:{dir:[.25,-1,.55],zoom:2.3}, exploded:{dir:[1,.3,.72],zoom:3,explode:1},
  speakers:{dir:[.1,.75,-1],dist:300,focus:[196,191,0],off:['cover','hardware'],on:['wires']},
  dongle:{dir:[.2,.1,1],dist:260,focus:[277,285,0],off:['shell','diffuser'],on:['wires']},
  pi:{dir:[.3,-.4,1],dist:330,focus:[193,267,-10],off:['shell','diffuser','screen'],on:['wires']},
  converter:{dir:[-.45,-.75,1],dist:185,focus:[75,268,-15],off:['shell','diffuser','screen'],hide:['LED strip']},
  leds:{dir:[.7,.5,1],dist:300,focus:[244,344,27.5],off:['diffuser'],on:['wires']},
  ledpower:{dir:[.1,-.15,-1],dist:210,focus:[83,168,14],off:['diffuser','screen','cover'],on:['wires']},
  seam:{dir:[.35,.3,-1],dist:230,focus:[62,158,30],off:['cover','inside','screen','ties']},
  screenback:{dir:[-.15,-.1,-1],dist:470,focus:[166,270,0],off:['cover','diffuser'],on:['wires']},
};
const GROUPS=[
  ['shell','Shell',n=>n.startsWith('shell')],['diffuser','Diffuser',n=>n.startsWith('diffuser')],
  ['cover','Back covers',n=>n.startsWith('cover')],
  ['hardware','Clamps',n=>/^(screen_clip|stem_splice|audio_strap|jack_strap|pi_bracket|speaker_)/.test(n)],
  ['screen','Screen',n=>n.startsWith('Screen')],['ties','Zip ties',n=>/zip tie/.test(n)],['inside','Electronics',()=>true],['wires','Wires',()=>false],
];
const LIGHTS={gold:[1.9,1.15,.28],white:[1.5,1.45,1.35],red:[2,.16,.1],green:[.2,1.5,.35],blue:[.2,.5,2.2]};
const PERSON_X=-600, FOOT_HEIGHT=1300;   // mm: where the 5'10" figure stands, and how high the sign hangs

const routeOf=w=>w.name.startsWith('LED corner')?'LED corners':w.name;
const bytes=b64=>Uint8Array.from(atob(b64),c=>c.charCodeAt(0)).buffer;

// host: the element to draw in. on: callbacks {pick(id|null, point, more), tags([{id,x,y,seen}])}.
async function createViewer(host,on){
  const THREE=await import('three');
  const add='three/addons/';
  const [{OrbitControls},{mergeGeometries},{EffectComposer},{RenderPass},{UnrealBloomPass},{OutputPass}]=await Promise.all([
    'controls/OrbitControls.js','utils/BufferGeometryUtils.js','postprocessing/EffectComposer.js','postprocessing/RenderPass.js','postprocessing/UnrealBloomPass.js','postprocessing/OutputPass.js'].map(f=>import(add+f)));
  const V3=THREE.Vector3, [W,H,D]=DATA.size, FAR=D+400;
  const still=matchMedia('(prefers-reduced-motion: reduce)').matches;
  // Draw at the screen's own sharpness, up to a number of pixels: fewer while turning, so it stays smooth.
  const REST=4.5e6, TURN=1.6e6;
  let turning=false, slow=false;
  const sharpness=(w,h)=>{const own=Math.min(devicePixelRatio||1,3);return Math.min(own,turning?slow?1:Math.max(1,Math.sqrt(TURN/(w*h))):Math.max(1.5,Math.sqrt(REST/(w*h))));};

  const renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});
  renderer.shadowMap.enabled=true; renderer.shadowMap.type=THREE.PCFShadowMap; renderer.shadowMap.autoUpdate=false;
  renderer.localClippingEnabled=true;
  renderer.toneMapping=THREE.ACESFilmicToneMapping; renderer.toneMappingExposure=1.15;
  const canvas=renderer.domElement; host.prepend(canvas);

  let dirty=true;
  const redraw=()=>{dirty=true;}, need=()=>{dirty=true;renderer.shadowMap.needsUpdate=true;};
  const scene=new THREE.Scene(), night=new THREE.Color(0x0b0a09), evening=new THREE.Color(0x1b1917);
  const camera=new THREE.PerspectiveCamera(30,1,10,8000);
  const controls=new OrbitControls(camera,canvas);
  Object.assign(controls,{enableDamping:true,zoomSpeed:.22}); controls.addEventListener('change',redraw);

  // Two sets of lights: a bright bench for the CAD, and a dim room for the finished sign.
  const light=(L,color,power,at,to)=>{const l=new L(color,power);if(at)l.position.set(...at);to.add(l);return l;};
  const bench=new THREE.Group(), room=new THREE.Group(); scene.add(bench,room);
  bench.add(new THREE.HemisphereLight(0xffffff,0x56504a,1.5));
  const key=light(THREE.DirectionalLight,0xfff4e6,2.2,[250,650,700],bench);
  key.castShadow=true; key.shadow.mapSize.set(1024,1024); key.shadow.bias=-.0006;
  Object.assign(key.shadow.camera,{left:-320,right:320,top:320,bottom:-320,near:100,far:1800});
  light(THREE.DirectionalLight,0xdfe8ff,1.6,[-300,300,-700],bench);
  light(THREE.DirectionalLight,0xffffff,1.1,[100,-700,300],bench);
  const ambient=light(THREE.AmbientLight,0xfff1dd,.14,null,room), lamp=light(THREE.DirectionalLight,0xfff4e6,.35,[-800,2600,2600],room);

  const clip=new THREE.Plane(new V3(0,0,-1),FAR), clips=[clip];
  const std=o=>new THREE.MeshStandardMaterial({side:THREE.DoubleSide,clippingPlanes:clips,flatShading:true,roughness:.6,...o});
  const mat={
    body:std({color:0x34343a,roughness:.9}),
    diffuser:std({color:0xb8862f,emissive:0xff9a18,emissiveIntensity:.8,roughness:.5}),
    part:std({color:0x4d7f76}), led:std({color:0xfff0c8,emissive:0xffa030,emissiveIntensity:1.2}),
  };
  const neon=new THREE.MeshBasicMaterial({color:0xffffff});
  const photo=new THREE.TextureLoader().load(PHOTO,redraw); photo.colorSpace=THREE.SRGBColorSpace; photo.anisotropy=8;

  // Parts arrive as whole-number corner points and triangles, already in the model's coordinates.
  const model=new THREE.Group(); model.position.set(-W/2,-H/2,-D/2); scene.add(model);
  const items=[];
  for(const p of DATA.parts){
    const m=MESHES[p.name], geo=new THREE.BufferGeometry(), raw=new Uint16Array(bytes(m.v)), pos=new Float32Array(raw.length);
    for(let i=0;i<raw.length;i++) pos[i]=m.min[i%3]+raw[i]*m.step;
    geo.setAttribute('position',new THREE.BufferAttribute(pos,3));
    geo.setIndex(new THREE.BufferAttribute(m.wide?new Uint32Array(bytes(m.f)):new Uint16Array(bytes(m.f)),1));
    let use=mat[p.kind]||mat.part;
    if(COLORS[p.name]!==undefined) use=std({color:COLORS[p.name]});
    const mesh=new THREE.Mesh(geo,use); mesh.castShadow=mesh.receiveShadow=p.kind!=='diffuser'; model.add(mesh);
    const group=GROUPS.find(g=>g[2](p.name))[0], off=explodeOffset(p);
    items.push({name:p.name,mesh,group,off,base:[0,0,0],kind:p.kind});
    if(p.name==='Screen'){
      const [x,y,z,w,h]=DATA.picture, pic=new THREE.Mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map:photo,clippingPlanes:clips}));
      model.add(pic); items.push({name:'Screen',picture:true,mesh:pic,group:'screen',off,base:[x,y,z]});
    }
  }
  const tubes={};
  for(const w of DATA.wires) for(const path of w.paths){
    const curve=new THREE.CatmullRomCurve3(path.points.map(q=>new V3(...q)),false,'centripetal');
    const k=routeOf(w)+'|'+path.color;
    (tubes[k]=tubes[k]||[]).push(new THREE.TubeGeometry(curve,Math.min(220,Math.max(10,path.points.length*2)),w.r,w.r>1.5?10:6,false));
  }
  const wires={};
  for(const [k,list] of Object.entries(tubes)){
    const [route,color]=k.split('|'), mesh=new THREE.Mesh(mergeGeometries(list),new THREE.MeshStandardMaterial({color,roughness:.45,clippingPlanes:clips}));
    model.add(mesh); (wires[route]=wires[route]||[]).push(mesh); list.forEach(g=>g.dispose());
  }

  // The room: wall, floor, glow on the wall, and a 5'10" figure for scale.
  const set=new THREE.Group(); scene.add(set);
  const wallZ=-D/2-8, floorY=-H/2-FOOT_HEIGHT;
  const plane=(w,h,m,x,y,z)=>{const q=new THREE.Mesh(new THREE.PlaneGeometry(w,h),m);q.position.set(x,y,z);set.add(q);return q;};
  plane(40000,3600,new THREE.MeshStandardMaterial({color:0x5a5650,roughness:.95}),0,floorY+1800,wallZ);
  plane(40000,8000,new THREE.MeshStandardMaterial({color:0x33291f,roughness:.8}),0,floorY,wallZ+4000).rotation.x=-Math.PI/2;
  const outline=[[0,0],[117.56,0],[117.56,61.81],[89.69,61.81],[89.69,159.9],[315,159.9],[315,376.52],[0,376.52],[0,314.71],[27.88,314.71],[27.88,61.81],[0,61.81]];
  const pad=200, gw=W+pad*2, gh=H+pad*2, c=document.createElement('canvas'); c.width=gw/2; c.height=gh/2;
  const g=c.getContext('2d'); g.scale(.5,.5); g.translate(pad,gh-pad); g.scale(1,-1);
  g.shadowColor='rgba(255,255,255,.3)'; g.shadowBlur=43; g.shadowOffsetX=gw; g.lineWidth=3;   // only the blur lands on the canvas
  g.beginPath(); outline.forEach(([x,y],i)=>i?g.lineTo(x-gw*2,y):g.moveTo(x-gw*2,y)); g.closePath(); g.stroke(); g.stroke();
  const halo=plane(gw,gh,new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(c),transparent:true,blending:THREE.AdditiveBlending,depthWrite:false}),0,0,wallZ+1.5);
  const person=new THREE.Group(); person.position.set(PERSON_X,floorY,wallZ+2.5); set.add(person);
  {
    const skin=new THREE.MeshBasicMaterial({color:0x4a4238}), s=new THREE.Shape(), head=new THREE.Mesh(new THREE.CircleGeometry(1,40),skin);
    head.scale.set(78,112,1); head.position.y=1666; person.add(head);
    const half=[[34,1570],[40,1500],[150,1470],[215,1430],[238,1330],[262,1080],[268,820],[250,770],[222,780],[212,1000],[182,1240],[170,1060],[182,900],[172,560],[140,120],[150,0],[62,0],[58,120],[40,520],[8,840]];
    half.forEach(([x,y],i)=>i?s.lineTo(x,y):s.moveTo(x,y)); [...half].reverse().forEach(([x,y])=>s.lineTo(-x,y));
    person.add(new THREE.Mesh(new THREE.ShapeGeometry(s),skin));
  }

  const composer=new EffectComposer(renderer,new THREE.WebGLRenderTarget(4,4,{type:THREE.HalfFloatType,samples:4}));
  const bloom=new UnrealBloomPass(new THREE.Vector2(4,4),.5,.55,1);
  composer.addPass(new RenderPass(scene,camera)); composer.addPass(bloom); composer.addPass(new OutputPass());

  // What is on screen now. Everything below reads this and nothing else.
  const S={mode:'',view:'front',scene:'sign',angle:'front',shown:{},hidden:new Set(),solo:null,explode:0,cut:1,led:'gold',ledOn:true,dim:true,step:0,t:1,glow:1};
  const place=(m,b,x=0,y=0,z=0)=>m.position.set(b[0]+x,b[1]+y,b[2]+z);
  const codeOf=n=>INFO[n]?INFO[n][0]:n;

  function apply(){
    const sign=S.mode==='sign', build=S.mode==='build', all=Object.entries(wires);
    bench.visible=!sign; room.visible=set.visible=sign; person.visible=S.scene==='person';
    const done=STEPS.slice(0,S.step+1), step=STEPS[S.step], k=S.t*S.t*(3-2*S.t), placed=new Set(done.flatMap(s=>s.add));
    for(const it of items){
      const n=it.name, m=it.mesh;
      if(sign){m.visible=/shell|diffuser|cover|screen/.test(it.group)||n.startsWith('Speaker ');place(m,it.base);}
      else if(build){
        m.visible=placed.has(n)&&(!step.only||hold.includes(n));
        const from=step.from&&step.from[n]||[0,0,0], left=1-k;
        place(m,it.base,from[0]*left,from[1]*left,from[2]*left+(step.hold&&hold.includes(n)?-170:0));
      }else{
        m.visible=S.shown[it.group]&&!S.hidden.has(codeOf(n))&&(!S.solo||S.solo.has(codeOf(n)));
        place(m,it.base,...it.off.map(v=>v*S.explode));
      }
    }
    const open=new Set(STEPS.slice(0,S.t<1?S.step:S.step+1).flatMap(s=>s.wires||[]));
    for(const [route,list] of all) for(const m of list){
      const onCover=inner.includes(route);
      m.visible=build?(open.has('*')||open.has(route))&&(!step.only||onCover)
        :!sign&&S.explode<.02&&!S.hidden.has(route)&&(S.solo?S.solo.has(route):S.shown.wires);
      m.position.z=build&&step.hold&&onCover?-170:0;
    }
    need();
  }
  function paint(){
    const sign=S.mode==='sign', rgb=LIGHTS[S.led], top=Math.max(...rgb), lit=S.ledOn;
    neon.color.setRGB(...rgb.map(v=>v*(.12+.88*S.glow)));
    halo.material.color.setRGB(...rgb.map(v=>v/top)); halo.material.opacity=.5*S.glow; halo.visible=lit;
    const gold=S.led==='gold';
    mat.diffuser.color.set(!lit?0xf4efe4:gold?0xb8862f:0x9a9a9a); mat.diffuser.emissiveIntensity=lit?.8:0;
    mat.led.emissiveIntensity=lit?1.2:0;
    if(gold){mat.diffuser.emissive.set(0xff9a18);mat.led.emissive.set(0xffa030);}
    else for(const m of [mat.diffuser,mat.led]) m.emissive.setRGB(...rgb.map(v=>v/top));
    for(const it of items) if(it.kind==='diffuser') it.mesh.material=sign&&lit?neon:mat.diffuser;
    mat.body.color.set(sign?0x1b1a1a:0x34343a);
    ambient.intensity=S.dim?.14:1.1; lamp.intensity=S.dim?.35:1.6; bloom.strength=S.dim?.5:.25;
    scene.background=sign?(S.dim?night:evening):null;
    redraw();
  }

  // Camera. margin: how much of each edge (left, right, top, bottom) controls cover, so the sign sits in the free part.
  const goal={pos:new V3(),tgt:new V3(),on:false};
  let margin=[0,0,0,0], zoomTo=null, free=1, tall=1;
  function fly(dir,dist,focus,instant){
    goal.tgt.set(...focus); goal.pos.set(...dir).normalize().multiplyScalar(dist).add(goal.tgt); zoomTo=null;
    if(instant||still){camera.position.copy(goal.pos);controls.target.copy(goal.tgt);goal.on=false;controls.update();redraw();}else goal.on=true;
  }
  const at=f=>f?[f[0]-W/2,f[1]-H/2,f[2]]:[0,0,0];
  const fit=(w,h)=>Math.max(h,w/free)/tall/(2*Math.tan(Math.PI/12));   // how far back a w by h view fits
  function frame(instant){
    if(S.mode==='sign'){
      const wide=S.scene==='person', w=wide?1500:W+90, h=wide?2050:H+110, d=fit(w,h)*1.04;
      const dir={front:[0,0,1],side:[.82,.04,.56],below:[.12,-.62,.78]}[S.angle];
      fly(dir,d*Math.hypot(...dir),wide?[-300,floorY+1000,0]:[0,0,0],instant); return;
    }
    const v=S.mode==='build'?STEPS[S.step]:VIEWS[S.view];
    const near=S.mode==='explore'&&!v.explode&&host.clientHeight<500?.87:1;   // fill more of a small screen
    const whole=near*H*(v.zoom||2.5*(v.dist||1)), squeeze=Math.max(1,.86/free)/tall;
    fly(v.dir,(S.mode==='explore'&&v.dist?v.dist:whole)*squeeze,at(v.focus),instant);
  }
  function resize(){
    const w=host.clientWidth, h=host.clientHeight; if(!w||!h) return;
    const sharp=sharpness(w,h), soft=Math.min(sharp,1.5);
    renderer.setPixelRatio(sharp); renderer.setSize(w,h,false); composer.setPixelRatio(sharp); composer.setSize(w,h);
    bloom.setSize(w*soft,h*soft);   // the glow is a blur, so it needs no more than this, and it keeps its width
    const [l,r,t,b]=margin; camera.aspect=w/h; tall=(h-t-b)/h; free=(w-l-r)/(h-t-b);
    camera.setViewOffset(w,h,(r-l)/2,(b-t)/2,w,h);
    camera.updateProjectionMatrix(); need();
  }
  let moved=false;
  new ResizeObserver(()=>{resize();if(!moved&&S.mode)frame(true);}).observe(host);

  const zoomBy=f=>{const now=zoomTo??camera.position.distanceTo(controls.target);goal.on=false;moved=true;zoomTo=Math.min(controls.maxDistance,Math.max(controls.minDistance,now*f));};
  // One wheel notch moves about 4%, however the mouse or browser reports it.
  host.addEventListener('wheel',e=>{
    if(e.target!==canvas) return;
    e.preventDefault(); e.stopPropagation();
    const unit=e.deltaMode===1?40:e.deltaMode===2?400:1;
    zoomBy(Math.exp(Math.max(-120,Math.min(120,e.deltaY*unit))*.00033));
  },{passive:false,capture:true});
  function stepZoom(){
    if(zoomTo===null) return;
    const dir=camera.position.clone().sub(controls.target), now=dir.length();
    camera.position.copy(controls.target).add(dir.setLength(now+(zoomTo-now)*.25));
    if(Math.abs(zoomTo-now)<.5) zoomTo=null;
    dirty=true;
  }
  let idle, last=0, late=0;
  const turn=on=>{   // resize only when the sharpness really changes
    const w=host.clientWidth, h=host.clientHeight; turning=on; last=late=0;
    if(w&&h&&Math.abs(sharpness(w,h)-renderer.getPixelRatio())>.01) resize();
  };
  controls.addEventListener('start',()=>{goal.on=false;zoomTo=null;moved=true;clearTimeout(idle);if(!turning)turn(true);});
  controls.addEventListener('end',()=>{clearTimeout(idle);idle=setTimeout(()=>turn(false),250);});
  // A device that can't keep up while turning, at under about 20 frames a second, turns at plain sharpness from then on.
  function pace(now){
    if(!turning||slow) return;
    if(last&&now-last<500) late=now-last>50?late+1:Math.max(0,late-1);
    last=now; if(late>=8){slow=true;turn(true);}
  }

  // Picking. The blue overlay shows through whatever is in front of it.
  const glow=new THREE.MeshBasicMaterial({color:0x2fc4ff,transparent:true,opacity:.6,depthTest:false,depthWrite:false,side:THREE.DoubleSide,clippingPlanes:clips});
  let marks=[], pins=[];
  const keyOf=id=>id.startsWith('wire:')?id.slice(5):codeOf(id);
  const meshesOf=id=>id.startsWith('wire:')?wires[id.slice(5)]:items.filter(i=>!i.picture&&codeOf(i.name)===codeOf(id)).map(i=>i.mesh);
  // point: where the last of the ids was clicked. Its label sits there.
  function mark(ids,point){
    const old=pins; marks.forEach(m=>m.removeFromParent()); marks=[];
    pins=ids.map((id,i)=>{
      const meshes=meshesOf(id), mesh=meshes[0];
      for(const part of meshes){const m=new THREE.Mesh(part.geometry,glow);m.renderOrder=10;part.add(m);marks.push(m);}
      if(point&&i===ids.length-1) return {id,mesh,at:mesh.worldToLocal(point.clone())};
      return old.find(p=>p.id===id)||{id,mesh,at:middle(mesh)};
    });
    redraw();
  }
  function middle(mesh){   // the corner nearest the part's middle, so the label always touches the part
    mesh.geometry.computeBoundingBox();
    const mid=mesh.geometry.boundingBox.getCenter(new V3()), pos=mesh.geometry.attributes.position, v=new V3(), best=new V3(); let near=1/0;
    for(let i=0;i<pos.count;i++){const d=v.fromBufferAttribute(pos,i).distanceToSquared(mid);if(d<near){near=d;best.copy(v);}}
    return best;
  }
  function zoomTo3d(ids){
    const box=new THREE.Box3(); ids.flatMap(meshesOf).filter(m=>m.visible).forEach(m=>box.expandByObject(m));
    const mid=box.getCenter(new V3()), r=box.getSize(new V3()).length()/2;
    moved=true;
    fly(camera.position.clone().sub(controls.target).toArray(),Math.max(110,r*4.2*Math.max(1,.86/free)/tall),mid.toArray());
  }
  const ray=new THREE.Raycaster(), down={};
  canvas.addEventListener('pointerdown',e=>{if(e.isPrimary)Object.assign(down,{x:e.clientX,y:e.clientY,ok:e.button===0});else down.ok=false;});
  canvas.addEventListener('pointercancel',()=>{down.ok=false;});
  canvas.addEventListener('pointerup',e=>{
    if(S.mode==='sign'||!e.isPrimary||!down.ok||Math.hypot(e.clientX-down.x,e.clientY-down.y)>6) return;   // a drag turns the model
    const box=canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2((e.clientX-box.left)/box.width*2-1,1-(e.clientY-box.top)/box.height*2),camera);
    const targets=[...items.map(i=>i.mesh),...Object.values(wires).flat()].filter(m=>m.visible);
    const hit=ray.intersectObjects(targets,false).find(h=>clip.distanceToPoint(h.point)>=0);   // skip what the cut hides
    const more=e.ctrlKey||e.metaKey||e.shiftKey;
    if(!hit){on.pick(null,null,more);return;}
    const it=items.find(i=>i.mesh===hit.object);
    on.pick(it?it.name:'wire:'+Object.keys(wires).find(k=>wires[k].includes(hit.object)),hit.point,more);
  });

  const spot=new V3();
  function tick(now){
    if(goal.on){
      camera.position.lerp(goal.pos,.09); controls.target.lerp(goal.tgt,.09); dirty=true;
      if(camera.position.distanceTo(goal.pos)<3) goal.on=false;
    }
    stepZoom();
    if(S.mode==='build'&&S.t<1){S.t=Math.min(1,S.t+.025);apply();}
    if(S.glow<1){S.glow=Math.min(1,S.glow+.02);paint();}
    controls.update();
    if(!dirty) return;
    dirty=false; pace(now);
    if(S.mode==='sign') composer.render(); else renderer.render(scene,camera);
    on.tags(pins.map(({id,mesh,at})=>{
      mesh.localToWorld(spot.copy(at)).project(camera);
      return {id,x:(spot.x+1)/2*host.clientWidth,y:(1-spot.y)/2*host.clientHeight,seen:mesh.visible&&spot.z<1};
    }));
  }
  canvas.addEventListener('webglcontextrestored',need);

  const api={
    // Show a mode, or stop drawing with mode null.
    enter(mode,edges=[0,0,0,0]){
      if(!mode){renderer.setAnimationLoop(null);return;}
      const first=!S.mode, changed=S.mode!==mode; S.mode=mode; margin=edges;
      Object.assign(camera,mode==='sign'?{near:50,far:30000}:{near:10,far:8000});
      Object.assign(controls,mode==='sign'?{minDistance:150,maxDistance:12000,maxPolarAngle:Math.PI*.85}:{minDistance:60,maxDistance:3000,maxPolarAngle:Math.PI});
      if(mode==='build'){clip.constant=FAR;S.cut=1;}
      if(first&&mode==='sign'&&!still) S.glow=0;
      resize(); if(changed){moved=false;apply();paint();}
      if(!moved) frame(true);
      renderer.setAnimationLoop(tick);
    },
    sign(o){const move='scene'in o||'angle'in o;Object.assign(S,o);apply();paint();if(move){moved=false;frame();}},
    view(id,instant){
      const v=VIEWS[id]; moved=false;
      Object.assign(S,{view:id,explode:v.explode||0,cut:1,solo:null}); S.hidden=new Set((v.hide||[]).map(keyOf)); clip.constant=FAR;
      for(const [g] of GROUPS) S.shown[g]=g==='wires'?!!v.on:!(v.off||[]).includes(g);
      apply(); frame(instant);
    },
    group(id,show){S.shown[id]=show;apply();},
    explode(v){S.explode=v;apply();},
    cut(t){S.cut=t;clip.constant=t>=.999?FAR:t*(D+2)-D/2;need();},
    hide(ids){ids.forEach(id=>S.hidden.add(keyOf(id)));apply();},
    solo(ids){S.solo=new Set(ids.map(keyOf));apply();},
    unhide(){S.hidden.clear();S.solo=null;apply();},
    reveal(id,more){   // make sure a part picked from a list can be seen, beside the others if more
      const wire=id.startsWith('wire:'), k=keyOf(id);
      S.hidden.delete(k); if(S.solo&&!S.solo.has(k)){if(more)S.solo.add(k);else S.solo=null;}
      if(wire){S.shown.wires=true;S.explode=0;}else S.shown[items.find(i=>i.name===id).group]=true;
      apply();
    },
    step(i,instant){S.step=i;S.t=instant||still?1:0;moved=false;apply();frame(instant);},
    visible:id=>meshesOf(id).some(m=>m.visible),
    mark, pinPerson(on){pins=on?[{id:'person',mesh:person,at:new V3(60,1770,0)}]:[];redraw();}, focus:zoomTo3d, zoomBy, home(){moved=false;frame();},
    state:S, camera, settled:()=>!goal.on&&zoomTo===null&&!dirty&&S.t>=1&&S.glow>=1,
    // Small pictures of printed parts, drawn once by a renderer that is then thrown away.
    pictures(list){
      const r=new THREE.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:true}), sc=new THREE.Scene(), cam=new THREE.PerspectiveCamera(24,4/3,1,5000);
      r.setSize(320,240,false); r.toneMapping=THREE.ACESFilmicToneMapping;
      sc.add(new THREE.HemisphereLight(0xffffff,0x6b6258,2.2));
      const sun=new THREE.DirectionalLight(0xfff4e6,3); sun.position.set(-1,1.6,1.4); sc.add(sun);
      for(const {parts,canvas:to,white} of list){
        const g=new THREE.Group(), m=new THREE.MeshStandardMaterial({color:white?0xf3e6c4:0x77747c,roughness:.6,flatShading:true,side:THREE.DoubleSide});
        for(const n of parts) g.add(new THREE.Mesh(items.find(i=>i.name===n).mesh.geometry,m));
        sc.add(g);
        const box=new THREE.Box3().setFromObject(g);
        if(parts[0]==='speaker_feet') box.max.x=box.min.x+14;   // the file holds 4 of each, so show one
        const ball=box.getBoundingSphere(new THREE.Sphere()), back=/cover|strap|clip|bracket|mounts|speaker/.test(parts[0]);
        cam.position.set(.55,.4,back?-1:1).normalize().multiplyScalar(ball.radius/Math.sin(Math.PI/15)*.92).add(ball.center); cam.lookAt(ball.center);
        r.render(sc,cam); to.getContext('2d').drawImage(r.domElement,0,0,to.width,to.height);
        sc.remove(g); m.dispose();
      }
      r.dispose(); r.forceContextLoss();
    },
  };
  api.view('front',true); paint();
  return api;
}
