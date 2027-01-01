// node tools/settings_test.js web/settings.js : the Automatic graphics mode (govern) on slow and fast machines

// runs settings.js with a made-up page; the picture rate comes from a model of the machine
const fs=require('fs'),assert=require('assert'),src=fs.readFileSync(process.argv[2],'utf8');
function start(saved,model,env={}){
  const els={}; const el=id=>els[id]||(els[id]={id,dataset:{},style:{},hidden:false,listeners:{},setAttribute(){},appendChild(){},insertBefore(){},focus(){},addEventListener(t,f){(this.listeners[t]=this.listeners[t]||[]).push(f)},querySelectorAll:()=>[],querySelector:()=>null});
  let tick=null,now=0; const store={}; if(saved)store['pt-settings']=JSON.stringify(saved);
  const M={ptFrames:600,print(){},printErr(){}};
  const win={Module:M,devicePixelRatio:env.dpr||1,innerWidth:env.w||1920,innerHeight:env.h||1080,addEventListener(){}};
  const doc={hidden:false,createElement:()=>el('new'+Math.random()),getElementById:el,querySelector:()=>null,querySelectorAll:()=>[],addEventListener(){},head:el('head'),body:el('body')};
  new Function('window','document','Module','localStorage','navigator','screen','performance','setInterval','setTimeout','clearTimeout','FS',src)
   (win,doc,M,{getItem:k=>store[k]||null,setItem:(k,v)=>store[k]=v},{platform:env.mac?'MacIntel':'Win32'},{width:env.w||1920,height:env.h||1080},{now:()=>now},f=>{tick=f;return 1},()=>0,()=>0,{});
  const o={M,store,els,log:[],rows:()=>M.ptMenu.rows(),
   state(){const d=M.ptDisplayReq;return {aa:M.ptMsaa,sh:M.ptOpts.shadows,view:M.ptOpts.view||38,px:d?d.pw*d.ph:(env.w||1920)*(env.h||1080)}},
   run(n){for(let i=0;i<n;i++){const f=model(this.state());now+=1000;M.ptFrames+=Math.round(f);tick();const k=JSON.stringify(this.state());if(this.log[this.log.length-1]!==k)this.log.push(k)}return this.state()},
   click(id,v){for(const f of els[id].listeners.click)f({target:{dataset:{v}}})}, saved(){return JSON.parse(store['pt-settings'])}};
  return o;
}
const FULL=1920*1080, fast=()=>60, gpu=s=>Math.min(60,1000/(4+(s.aa?6:0)+(s.sh?4:0)+24*s.px/FULL)), cpu=s=>Math.min(60,1000/(6+20*(s.view/38)**2));
let g=start(null,fast); let a=g.run(300); assert.deepEqual(a,{aa:4,sh:true,view:38,px:FULL}); assert(/Graficos\tAutomatico/.test(g.rows())); assert(g.rows().split('\n').length<=16,g.rows());
g=start(null,gpu); a=g.run(120); console.log('weak GPU',g.log.join(' ')); assert(a.aa==0&&a.px<FULL&&a.view==38&&gpu(a)>=48);
g=start(null,cpu); a=g.run(120); console.log('weak CPU',g.log.join(' ')); assert(a.view<38&&a.aa==4&&a.sh&&a.px==FULL,'only the view may stay cut');
let slow=true; g=start(null,s=>slow?gpu(s):60); g.run(120); slow=false; a=g.run(900); assert.deepEqual(a,{aa:4,sh:true,view:38,px:FULL},'all comes back'); 
g=start(null,()=>25); g.run(120); a=g.run(60); assert.deepEqual(a,{aa:4,sh:true,view:38,px:FULL},'nothing helps: nothing is cut');
// by hand
g=start(null,gpu); a=g.run(120); g.click('setFps','60'); let b=g.saved(); assert(!b.auto&&b.fpsLimit==60&&b.msaa==0,'keeps what was seen'); assert(/Graficos\tManual/.test(g.rows()));
g.click('setAuto','1'); b=g.saved(); assert(b.auto&&b.msaa==4&&b.fpsLimit==0&&b.resolution=='auto');
g=start({resolution:'1280x720',msaa:0,lang:7,langSet:true,music:20},fast); assert(!('auto' in g.saved())||!g.saved().auto); assert(/Resolucao\t1280x720/.test(g.rows())&&/Manual/.test(g.rows()),'own choices stay');
g=start({resolution:'3840x2160',autoRes:false},gpu); assert(/3840x2160 \(acima\)/.test(g.rows())); a=g.run(60); assert(a.aa==4,'manual with automatic resolution off: untouched');
g=start({music:20,shadowDark:.3},fast); assert(/Automatico/.test(g.rows())); g.click('setAuto','0'); assert(g.saved().music==20&&g.saved().shadowDark==.3);
const M=g.M; let i=g.rows().split('\n').findIndex(x=>/^Graficos/.test(x)); M.ptMenu.step(i,1); assert(/Graficos\tAutomatico/.test(g.rows())); i=g.rows().split('\n').findIndex(x=>/^Sombras/.test(x)); M.ptMenu.step(i,1); assert(/Graficos\tManual/.test(g.rows()),'changed in the game window');
g=start(null,fast,{mac:true,dpr:2,w:1440,h:900}); g.run(5); assert(g.M.ptMsaa==2&&g.M.ptOpts.fps==60);
console.log('ALL OK');
