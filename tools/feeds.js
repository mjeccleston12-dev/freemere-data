// Usage: TZ=Europe/London node tools/feeds.js <dir with bw.json live.json ev.json pages.js [outlook.json farm.json]>
// Writes an Atom feed per bathing water (feeds/<page slug>.xml) and feeds/red.xml (all newly red bathing waters),
// adding an entry when a bathing water's check changes (No sewage expected / Take care / Don't swim), when an overflow
// upstream is newly flagged by the dry-weather check, or when farm runoff becomes likely. Keeps state, about
// bathing waters only, in tools/feed_state.json. Holds no information about readers.
const fs=require('fs'),path=require('path');const D=process.argv[2]||'.';
const J=f=>{try{return JSON.parse(fs.readFileSync(path.join(D,f)))}catch(e){return null}};
const bw=J('bw.json'),lv=J('live.json'),EV=J('ev.json'),slv=J('scot_live.json'),sev=J('scot_ev.json'),OUT=J('outlook.json'),FARM=J('farm.json');
if(lv&&slv)Object.assign(lv.live,slv.live);if(EV&&sev&&sev.base===EV.base)Object.assign(EV.ev,sev.ev);
const DATA=bw.bw;
if(lv)DATA.forEach(d=>d.ov.forEach(o=>{const x=lv.live[o.id];if(x){o.live={s:x[0],since:x[1],last:x[2]}}}));
const pd=s=>{if(!s)return null;const m=/(\d+)-(\d+)-(\d+)[ T](\d+):(\d+)/.exec(s);return m?new Date(+m[1],+m[2]-1,+m[3],+m[4],+m[5]):null};
function spills(o,now){const out=[];
  if(EV&&EV.ev[o.id]){const b=pd(EV.base.replace('T',' ')).getTime();EV.ev[o.id].forEach(([a,e])=>{const s=new Date(b+a*6e4);let en=e<0?null:new Date(b+e*6e4);if(!en&&!(o.live&&o.live.s===1))en=new Date(s.getTime()+2*36e5);out.push([s,en])})}
  if(o.live&&o.live.s===1){const s=pd(o.live.since);if(s&&!out.some(x=>!x[1]&&Math.abs(x[0]-s)<6*36e5))out.push([s,null])}
  return out.filter(x=>x[0]<=now)}
const now=new Date(),today=now.getFullYear()+'-'+String(now.getMonth()+1).padStart(2,'0')+'-'+String(now.getDate()).padStart(2,'0');
const farmToday=!!(FARM&&FARM.meta&&FARM.meta.days&&FARM.meta.days[1]===today);
function farmLv(d){const f=d.fm;if(!f||!farmToday||!FARM.r[d.id])return null;const sh=f.p+f.a,mx=Math.max(...FARM.r[d.id]);return sh>=50&&mx>=10?'Likely':sh>=30&&mx>=5?'Possible':'Unlikely'}
// Rain over yesterday and today; 5 mm or more means Take care (same rule as app.js rainTwo).
function rainTwo(d){const r=farmToday&&FARM.r[d.id];return r?r[0]+r[1]:null}
function check(d){let act=0,rec=0,way=0,off=0;
  d.ov.forEach(o=>{if(o.live&&o.live.s===-1)off++;if(!o.live&&!(EV&&EV.ev[o.id]))return;let hit=null,soon=null;
    spills(o,now).forEach(([s,e])=>{const end=e||now,a=new Date(s.getTime()+o.tf*36e5),c=new Date(end.getTime()+(o.ts+48)*36e5);
      if(a<=now&&c>=now){if(!hit||c>hit.c)hit={c,e}}else if(a>now){if(!soon||a<soon)soon=a}});
    if(hit)(hit.e?rec++:act++);else if(soon)way++});
  let level=act||rec?'red':way||off?'amber':'green';const fl=farmLv(d),rn=rainTwo(d);
  if(level==='green'&&(d.cls==='Poor'||fl==='Likely'||rn>=5))level='amber';
  const why=[];if(act)why.push(`${act} overflow${act>1?'s':''} spilling now`);if(rec)why.push(`sewage from ${rec} recent spill${rec>1?'s':''} likely still in the water`);
  if(way)why.push(`sewage from ${way} spill${way>1?'s':''} on its way`);if(off)why.push(`${off} monitor${off>1?'s':''} offline`);
  if(rn>=5)why.push(`about ${Math.round(rn)} mm of rain over yesterday and today`);if(fl==='Likely')why.push('farm runoff likely after heavy rain');if(d.cls==='Poor')why.push('official rating Poor');
  return{level,why,fl}}
const cap=t=>t.charAt(0).toUpperCase()+t.slice(1);
const H={red:'Don’t swim',amber:'Take care',green:'No sewage expected'};
let PG={};try{PG=JSON.parse(fs.readFileSync(path.join(D,'pages.js'),'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,''))}catch(e){}
const url=id=>PG[id]?'https://freemere.co.uk/'+PG[id]:'https://freemere.co.uk/#bw-'+id;
const SP=path.join(D,'tools','feed_state.json');let S={};try{S=JSON.parse(fs.readFileSync(SP))}catch(e){}
const first=!Object.keys(S).length,DRY=(OUT&&OUT.dry)||{},iso=now.toISOString(),RED=S.__red||[];
const DRYLOG=S.__drylog||[],NEWRED=[];
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let added=0,newlyRed=0;
DATA.forEach(d=>{if(d.spot&&!PG[d.id])return;const st=S[d.id]||{items:[]},it=[];let c=null;
  if(!d.nolive){c=check(d);
    if(st.lv&&st.lv!==c.level)it.push([`${d.name}: ${H[c.level]} (was ${H[st.lv]})`,c.why.length?cap(c.why.join('; '))+'.':'No spills upstream are expected to reach it.']);
    else if(!st.lv)it.push([`${d.name}: ${H[c.level]}`,(first?'Freemere started this feed. ':'')+(c.why.length?cap(c.why.join('; '))+'.':'No spills upstream are expected to reach it.')]);
    if(c.level==='red'&&st.lv&&st.lv!=='red'){RED.unshift([iso,d.id,d.name,c.why.join('; ')]);newlyRed++;NEWRED.push(d)}
    st.lv=c.level;
    const dry=d.ov.filter(o=>DRY[o.id]).map(o=>o.id),nd=d.ov.filter(o=>DRY[o.id]&&!(st.dry||[]).includes(o.id));
    nd.forEach(o=>DRYLOG.unshift([iso,o.n,d.id,d.name,o.km]));
    if(nd.length)it.push([`${d.name}: dry-weather check`,nd.map(o=>`${o.n} (${o.km>=0.5?o.km+' km upstream':'close by'}) spilled after less than 1 mm of rain in the three days before`).join('; ')+'. Storm overflows are only meant to spill in heavy rain, so this is flagged for investigation. The rain figures are modelled and can miss a local shower.']);
    st.dry=dry}
  else if(d.nomon){if(!st.nm)it.push([`${d.name}: no live check`,'No monitored storm overflow is close enough to reach this water, and smaller sewage systems may have no monitor, so Freemere no longer gives it a red, amber or green check.']);st.nm=1;delete st.lv}
  else{const fl=farmLv(d);
    if(fl==='Likely'&&st.fl!=='Likely')it.push([`${d.name}: farm runoff likely`,'Heavy rain is forecast over farmland upstream, which can raise bacteria levels for a day or two. Live sewage spill checks for Wales are coming soon.']);
    else if(!st.started)it.push([`${d.name}: following started`,'Freemere started this feed. Live sewage spill checks for Wales are coming soon; until then the feed reports farm runoff after heavy rain.']);
    if(fl)st.fl=fl;st.started=1}
  it.forEach(([t,s])=>{st.items.unshift([iso,t,s]);added++});st.items=st.items.slice(0,20);S[d.id]=st});
S.__red=RED.slice(0,50);
S.__drylog=DRYLOG.filter(x=>new Date(x[0])>new Date(now-8*864e5)).slice(0,200);
fs.writeFileSync(SP,JSON.stringify(S));
const FD=path.join(D,'feeds');fs.mkdirSync(FD,{recursive:true});
const atom=(id,title,link,self,entries)=>`<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><title>${esc(title)}</title><id>${esc(self)}</id><link rel="alternate" href="${esc(link)}"/><link rel="self" href="${esc(self)}"/><updated>${entries.length?entries[0][0]:iso}</updated><author><name>Freemere</name></author><rights>Estimates from public data, not a water test. See https://freemere.co.uk/how-we-know</rights>\n${entries.map(([t,ti,s,lk],i)=>`<entry><title>${esc(ti)}</title><id>${esc(self)}#${t}-${i}</id><updated>${t}</updated><link href="${esc(lk||link)}"/><summary>${esc(s)}</summary></entry>`).join('\n')}\n</feed>\n`;
const BASE='https://mjeccleston12-dev.github.io/freemere-data/feeds/';
DATA.forEach(d=>{const sl=PG[d.id];if(!sl||!S[d.id])return;fs.writeFileSync(path.join(FD,sl+'.xml'),atom(d.id,`Freemere: ${d.name}`,url(d.id),BASE+sl+'.xml',S[d.id].items))});
fs.writeFileSync(path.join(FD,'red.xml'),atom('red','Freemere: bathing waters newly showing Don’t swim','https://freemere.co.uk/',BASE+'red.xml',S.__red.map(([t,id,n,w])=>[t,`${n}: Don’t swim`,w?w+'.':'',url(id)])));
console.log(`feeds: ${Object.keys(PG).length} bathing waters, ${added} new entries, ${newlyRed} newly red${first?', first run':''}`);
// Draft today's Bluesky posts (posted from Michael's Mac by bsky_post.py). Safety: nothing on the first run,
// nothing if the overflow data is over 6 hours old. A busy day (many newly red) gets one summary post naming the
// best-known waters first; only an implausible number at once (over 150, about a fifth of all waters) is held.
(function(){const P=[];let held=null;const MO={January:0,February:1,March:2,April:3,May:4,June:5,July:6,August:7,September:8,October:9,November:10,December:11};
  const m=lv&&/(\d+):(\d+) on (\d+) (\w+) (\d+)/.exec(lv.meta.snapshot||'');const snap=m?new Date(+m[5],MO[m[4]],+m[3],+m[1],+m[2]):null;
  const nm=a=>a.length<=1?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1];const short=u=>u.replace('https://','');
  if(first)held='first run of the feeds';else if(!snap||now-snap>6*36e5)held='overflow data is more than 6 hours old ('+(lv&&lv.meta.snapshot)+')';
  else{
    if(NEWRED.length>150)held=NEWRED.length+' bathing waters turned red at once, which is implausibly many; check the data before posting';
    else if(NEWRED.length){let W=[];try{W=JSON.parse(fs.readFileSync(path.join(D,'tools','watch.json'),'utf8'))}catch(e){}
      const ord=[...NEWRED].sort((a,b)=>(W.includes(a.id)?0:1)-(W.includes(b.id)?0:1)),names=ord.map(d=>d.name);
      const link=NEWRED.length===1?url(NEWRED[0].id):'https://freemere.co.uk/';
      let k=Math.min(4,names.length),text;do{const sh=names.slice(0,k),mo=names.length-k;
        text=names.length>5?`${names.length} bathing waters are newly showing Don't swim this morning, including ${nm(sh)}. Sewage from overflows upstream is likely in the water. Check before you go: ${short(link)}`
          :`Newly showing Don't swim this morning: ${nm(mo?[...sh,mo+' more']:sh)}. Sewage from overflows upstream is likely in the water. Check before you go: ${short(link)}`;k--}while([...text].length>300&&k>0);
      P.push({text,link})}
    if(now.getDay()===1){const wk=DRYLOG.filter(x=>new Date(x[0])>new Date(now-7*864e5));
      if(wk.length){const ov=[...new Set(wk.map(x=>x[1]))],ex=wk[0],link=url(ex[2]);
        const mk=inc=>`Dry-weather check, past week: ${ov.length} storm overflow${ov.length>1?'s':''} near bathing waters spilled after under 1 mm of rain in three days${inc?`, including ${ex[1]} near ${ex[3]}`:''}. They are only meant to spill in heavy rain, so these are flagged for investigation. ${short(link)}`;
        let text=mk(true);if([...text].length>300)text=mk(false);
        P.push({text,link})}}}
  P.splice(0,P.length,...P.filter(x=>[...x.text].length<=300));
  fs.writeFileSync(path.join(D,'tools','posts.json'),JSON.stringify({made:iso,held,posts:P},null,1));
  console.log(`posts: ${P.length} drafted${held?', held: '+held:''}`)})();
