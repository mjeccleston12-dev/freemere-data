// Usage: TZ=Europe/London node red_check.js <dir with bw.json live.json ev.json>
// Prints JSON: bathing waters the site currently shows as red (same rules as app.js check()).
// With tools/watch.json present, also lists well-known waters that are red, and those newly red since
// tools/red_state.json (the previous run), then rewrites red_state.json with today's watched reds.
const fs=require('fs'),path=require('path');const D=process.argv[2]||'.';
const J=f=>{try{return JSON.parse(fs.readFileSync(path.join(D,f)))}catch(e){return null}};
const bw=J('bw.json'),lv=J('live.json'),EV=J('ev.json'),slv=J('scot_live.json'),sev=J('scot_ev.json');
if(lv&&slv)Object.assign(lv.live,slv.live);if(EV&&sev&&sev.base===EV.base)Object.assign(EV.ev,sev.ev);
const DATA=bw.bw;
if(lv)DATA.forEach(d=>d.ov.forEach(o=>{const x=lv.live[o.id];if(x){o.live={s:x[0],since:x[1],last:x[2]}}}));
const pd=s=>{if(!s)return null;const m=/(\d+)-(\d+)-(\d+)[ T](\d+):(\d+)/.exec(s);return m?new Date(+m[1],+m[2]-1,+m[3],+m[4],+m[5]):null};
function spills(o,now){const out=[];
  if(EV&&EV.ev[o.id]){const b=pd(EV.base.replace('T',' ')).getTime();EV.ev[o.id].forEach(([a,e])=>{const s=new Date(b+a*6e4);let en=e<0?null:new Date(b+e*6e4);if(!en&&!(o.live&&o.live.s===1))en=new Date(s.getTime()+2*36e5);out.push([s,en])})}
  if(o.live&&o.live.s===1){const s=pd(o.live.since);if(s&&!out.some(x=>!x[1]&&Math.abs(x[0]-s)<6*36e5))out.push([s,null])}
  return out.filter(x=>x[0]<=now)}
function check(d,now){let act=0,rec=0,way=0,off=0;
  d.ov.forEach(o=>{if(o.live&&o.live.s===-1)off++;if(!o.live&&!(EV&&EV.ev[o.id]))return;let hit=null,soon=null;
    spills(o,now).forEach(([s,e])=>{const end=e||now,a=new Date(s.getTime()+o.tf*36e5),c=new Date(end.getTime()+(o.ts+48)*36e5);
      if(a<=now&&c>=now){if(!hit||c>hit.c)hit={c,e}}else if(a>now){if(!soon||a<soon)soon=a}});
    if(hit)(hit.e?rec++:act++);else if(soon)way++});
  return{level:act||rec?'red':way||off?'amber':'green',act,rec}}
const now=new Date(),red=[];let amber=0;
DATA.forEach(d=>{const c=check(d,now);if(c.level==='red')red.push({id:d.id,name:d.name||d.n,spilling_now:c.act,recent:c.rec});else if(c.level==='amber')amber++});
const T=f=>{try{return JSON.parse(fs.readFileSync(path.join(D,'tools',f)))}catch(e){return null}};
const watch=T('watch.json')||[],prev=T('red_state.json'),W=new Set(watch);
const wr=red.filter(r=>W.has(r.id)),prevSet=new Set(prev?prev.red:[]);
const newly=prev?wr.filter(r=>!prevSet.has(r.id)):[],cleared=prev?prev.red.filter(id=>!wr.some(r=>r.id===id)).map(id=>{const d=DATA.find(x=>x.id===id);return d?d.name:id}):[];
if(watch.length)fs.writeFileSync(path.join(D,'tools','red_state.json'),JSON.stringify({at:now.toISOString(),red:wr.map(r=>r.id)}));
let PG={};try{PG=JSON.parse(fs.readFileSync(path.join(D,'pages.js'),'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,''))}catch(e){}
const url=id=>PG[id]?'https://freemere.co.uk/'+PG[id]:'https://freemere.co.uk/#bw-'+id;
const OUT=J('outlook.json'),DRY=(OUT&&OUT.dry)||{};
const dry_now=DATA.filter(d=>!d.nolive).map(d=>({d,l:d.ov.filter(o=>DRY[o.id])})).filter(x=>x.l.length)
  .map(({d,l})=>({name:d.name,link:url(d.id),overflows:l.map(o=>({name:o.n,km:o.km,since:DRY[o.id][0],spilling_now:!!DRY[o.id][3],rain_3_days_mm:DRY[o.id][1],rain_measured_by_gauges:DRY[o.id][4]||0,nearest_gauge_km:DRY[o.id][5]??null}))}));
console.log(JSON.stringify({snapshot:lv&&lv.meta.snapshot,checked:DATA.length,red:red.length,amber,
 watched_red:wr.map(r=>({name:r.name,spilling_now:r.spilling_now,recent:r.recent,link:url(r.id)})),
 newly_red:newly.map(r=>({name:r.name,spilling_now:r.spilling_now,link:url(r.id)})),no_longer_red:cleared,first_run:!prev,dry_now},null,1));
