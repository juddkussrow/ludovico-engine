#!/usr/bin/env python3
"""Generate the Ludovico static site (Brief + Catalogue + flip-edit + hidden capsules + llms.txt) from out/data.json."""
import json, os, html, shutil, datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT  = os.path.join(ROOT, "out")
SITE = os.path.join(OUT, "site")
DATA = json.load(open(os.path.join(OUT, "data.json"), encoding="utf-8"))
import config
CH    = config.CHANNEL
TITLE = config.SITE_TITLE
GEN  = datetime.date.today().isoformat()
os.makedirs(os.path.join(SITE, "videos"), exist_ok=True)
os.makedirs(os.path.join(SITE, "assets"), exist_ok=True)
_asset_dirs = (os.path.join(ROOT, "assets"), os.path.join(ROOT, "..", "assets"))
for _fn in ("ludovico.png", "favicon.png", "apple-touch-icon.png"):
    _src = next((os.path.join(d, _fn) for d in _asset_dirs if os.path.exists(os.path.join(d, _fn))), None)
    if _src:
        shutil.copy(_src, os.path.join(SITE, "assets", _fn))
_fav = os.path.join(SITE, "assets", "favicon.png")            # fallback so the link never 404s: logo doubles as favicon
if not os.path.exists(_fav) and os.path.exists(os.path.join(SITE, "assets", "ludovico.png")):
    shutil.copy(os.path.join(SITE, "assets", "ludovico.png"), _fav)

E = lambda s: html.escape(s or "", quote=True)
vids = [v for v in DATA["videos"].values() if v.get("capsule")]
vids.sort(key=lambda v: (v.get("published_at") or ""), reverse=True)

CSS = """
:root{--bg:#faf9f5;--card:#fff;--ink:#15140f;--body:#44423a;--sub:#7a776c;--line:#e7e3d8;
--accent:#c8541f;--accent2:#1f7a52;--mono:ui-monospace,Menlo,Consolas,monospace;
--sw:#1f7a52;--sw-bg:rgba(31,122,82,.10);--hw:#c8541f;--hw-bg:rgba(200,84,31,.10);--ot:#7a776c;--ot-bg:rgba(122,119,108,.12)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--body);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1240px;margin:0 auto;padding:0 20px 60px}
.hide{display:none!important}
header{position:sticky;top:0;z-index:5;background:rgba(250,249,245,.92);backdrop-filter:blur(10px);
border-bottom:1px solid var(--line);margin:0 -20px 18px;padding:14px 20px}
.brand{display:flex;align-items:center;gap:12px}
.brand img{width:40px;height:40px;border-radius:9px;image-rendering:pixelated;border:1px solid var(--line)}
.brand h1{margin:0;font-size:21px;color:var(--ink);letter-spacing:-.01em}.brand .tag{color:var(--sub);font-size:13px}
.tabs{display:flex;gap:6px;margin-left:auto}
.tab{border:1px solid var(--line);background:var(--card);color:var(--body);border-radius:999px;padding:6px 16px;font-size:13px;cursor:pointer}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.controls{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:6px 0 12px}
.controls input.q{flex:1;min-width:200px;padding:9px 13px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px}
select{padding:8px 10px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:13px}
.pills{display:flex;gap:6px;flex-wrap:wrap;margin:2px 0 16px}
.pill{border:1px solid var(--line);background:#fff;color:var(--sub);border-radius:999px;padding:4px 12px;font-size:12px;cursor:pointer;font-family:var(--mono)}
.pill.on{background:var(--sw-bg);border-color:var(--accent2);color:var(--accent2)}
.pill.tp.on{background:var(--ink);border-color:var(--ink);color:#fff}
.count{color:var(--sub);font-size:12px;font-family:var(--mono);margin-left:4px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px}
.catgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
/* flip card shell */
.flip{position:relative}
.fi{position:relative;transition:transform .55s cubic-bezier(.2,.8,.2,1);transform-style:preserve-3d}
.flip.flipped .fi{transform:rotateY(180deg)}
.fc{backface-visibility:hidden;-webkit-backface-visibility:hidden}
.bk{position:absolute;inset:0;transform:rotateY(180deg);backface-visibility:hidden;-webkit-backface-visibility:hidden;
background:var(--card);border:1px solid var(--accent2);border-radius:14px;overflow:auto;padding:12px 13px;display:flex;flex-direction:column;gap:8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;transition:box-shadow .15s}
.card.flip{overflow:visible}.card .fc{display:flex;flex-direction:column;flex:1;border-radius:14px;overflow:hidden;background:var(--card);border:1px solid var(--line);cursor:pointer}
.card.flip:hover{box-shadow:0 6px 24px rgba(0,0,0,.07)}
.thumb{position:relative;aspect-ratio:16/9;background:#eee;overflow:hidden;display:block}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.thumb .ov{position:absolute;inset:auto 0 0 0;padding:26px 12px 10px;color:#fff;font-weight:600;font-size:14px;background:linear-gradient(transparent,rgba(0,0,0,.82))}
.cbody{padding:12px 14px 14px;display:flex;flex-direction:column;gap:8px;flex:1}
.meta{font-family:var(--mono);font-size:11px;color:var(--sub)}.sum{font-size:13.5px;color:var(--body)}
.items{display:flex;gap:5px;flex-wrap:wrap}
.item{font-size:11.5px;border:1px solid var(--line);border-radius:6px;padding:2px 8px;background:#fff}
.item.hw{border-color:rgba(200,84,31,.4)}
.tagrow{display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-top:auto}
.t{font-family:var(--mono);font-size:10.5px;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:2px 7px;color:var(--sub)}
.edit{margin-left:auto;font-family:var(--mono);font-size:11px;color:var(--accent2);border:1px solid var(--line);border-radius:6px;padding:2px 9px;cursor:pointer;background:#fff}
.edit:hover{border-color:var(--accent2)}
/* editor back */
.bk h4{margin:0 0 2px;font-size:12px;font-family:var(--mono);text-transform:uppercase;letter-spacing:.06em;color:var(--sub)}
.erow{display:grid;grid-template-columns:1fr 1.3fr auto auto;gap:4px;align-items:center}
.erow input{padding:5px 7px;border:1px solid var(--line);border-radius:6px;font-size:12px;min-width:0}
.erow select{padding:4px 4px;font-size:11px}
.erow .del{border:1px solid var(--line);background:#fff;border-radius:6px;cursor:pointer;color:var(--accent);padding:3px 7px}
.ebtns{display:flex;gap:6px;margin-top:auto;padding-top:6px}
.ebtns button{font-family:var(--mono);font-size:11px;border-radius:7px;padding:6px 12px;cursor:pointer;border:1px solid var(--line);background:#fff}
.ebtns .save{background:var(--accent2);color:#fff;border-color:var(--accent2)}
.addrow{font-family:var(--mono);font-size:11px;color:var(--accent2);cursor:pointer;align-self:flex-start;background:none;border:0;padding:2px 0}
/* catalogue card */
.citem{position:relative}
.citem .fc{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:13px 14px;display:flex;flex-direction:column;gap:9px;min-height:84px;cursor:pointer}
.citem .bk{border-radius:12px}
.cname{font-weight:600;color:var(--ink);font-size:14px;line-height:1.3}.cname a{color:var(--ink)}.cname .ext{color:var(--accent);font-size:11px;font-weight:400}
.cname.nolink{color:var(--sub)}
.cbadges{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:auto}
.bub{display:inline-flex;align-items:center;gap:5px;font-family:var(--mono);font-size:11px;border-radius:999px;padding:3px 10px}
.bub::before{content:"";width:7px;height:7px;border-radius:50%}
.bub.software{background:var(--sw-bg);color:var(--sw)}.bub.software::before{background:var(--sw)}
.bub.hardware{background:var(--hw-bg);color:var(--hw)}.bub.hardware::before{background:var(--hw)}
.bub.other{background:var(--ot-bg);color:var(--ot)}.bub.other::before{background:var(--ot)}
.seen{font-family:var(--mono);font-size:11px;color:var(--sub);background:var(--bg);border:1px solid var(--line);border-radius:999px;padding:3px 9px}
.pager{display:flex;justify-content:center;margin:26px 0}
.more{border:1px solid var(--line);background:#fff;color:var(--body);border-radius:999px;padding:10px 22px;font-size:13px;cursor:pointer;font-family:var(--mono)}
.more:hover{border-color:var(--accent2);color:var(--accent2)}
.llm-handoff{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);clip-path:inset(50%);white-space:normal;border:0}
footer{margin-top:40px;padding-top:16px;border-top:1px solid var(--line);color:var(--sub);font-family:var(--mono);font-size:11.5px;display:flex;gap:14px;flex-wrap:wrap;align-items:center}
footer .exp{border:1px solid var(--line);background:#fff;border-radius:8px;padding:6px 12px;cursor:pointer;color:var(--accent2);font:inherit}
"""

def card_data(v):
    return {"id": v["id"], "title": v["title"], "url": v["url"], "thumb": v.get("thumbnail") or "",
            "date": v.get("published_at") or "", "yw": f'{v.get("iso_year")}-W{v.get("iso_week"):02d}' if v.get("iso_year") else "",
            "cats": v.get("categories", []), "summary": v.get("summary") or "",
            "items": [{"n": it["name"], "l": it.get("link"), "t": it.get("type", "other")} for it in v.get("items", [])]}

briefdata = [card_data(v) for v in vids]
weeks = sorted({d["yw"] for d in briefdata if d["yw"]}, reverse=True)
cats  = sorted({c for d in briefdata for c in d["cats"]})
catdata = [{"n": c["name"], "l": c.get("link"), "t": c.get("type", "other"), "seen": len(c.get("video_ids", []))}
           for c in DATA.get("catalogue", [])]
catdata.sort(key=lambda c: -c["seen"])
_owner, _, _reponame = config.SITE_REPO.partition("/")
BASE_URL = f"https://{_owner}.github.io/{_reponame}/"   # absolute base so LLM fetch tools can re-request links
vtitle = {v["id"]: v.get("title", "") for v in vids}

JS = r"""
const DATA=__DATA__, CAT=__CAT__, CH="__CH__";
const $=id=>document.getElementById(id);
const esc=s=>(s||'').replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]));
const escA=s=>(s||'').replace(/&/g,'&amp;').replace(/"/g,'&quot;');
// ---- local edits (this browser only; Export to make permanent) ----
const VK='ludovico.v.edits', CK='ludovico.c.edits';
let VE={}, CE={};
try{VE=JSON.parse(localStorage.getItem(VK)||'{}')}catch(e){}
try{CE=JSON.parse(localStorage.getItem(CK)||'{}')}catch(e){}
const saveVE=()=>localStorage.setItem(VK,JSON.stringify(VE));
const saveCE=()=>localStorage.setItem(CK,JSON.stringify(CE));
const vItems=v=>VE[v.id]||v.items;
const catView=c=>{const e=CE[c.n];return e?{...c,l:e.l,t:e.t||c.t,_n:e.n||c.n}:{...c,_n:c.n};};
function dirty(){const n=Object.keys(VE).length+Object.keys(CE).length;const b=$('expbtn');if(b)b.textContent=n?`Export ${n} edit${n>1?'s':''}`:'Export edits';}
// ---- tabs ----
function tab(t){for(const b of document.querySelectorAll('.tab'))b.classList.toggle('on',b.dataset.v==t);
$('brief').classList.toggle('hide',t!='brief');$('catalogue').classList.toggle('hide',t!='catalogue');}
// ================= BRIEF =================
let CATF=new Set(), shownB=0, OB=null;
const psB=()=>{const v=$('psb').value;return v=='doom'?24:parseInt(v);};
function togglecat(b){b.classList.toggle('on');const c=b.dataset.c;CATF.has(c)?CATF.delete(c):CATF.add(c);renderB();}
function filteredB(){const q=$('qb').value.toLowerCase(),wk=$('wk').value,f=[...CATF];
 return DATA.filter(v=>{
  if(wk&&v.yw!=wk)return false;
  if(f.length&&!f.every(c=>v.cats.includes(c)))return false;            // ADDITIVE (AND)
  if(q){const h=(v.title+' '+v.summary+' '+vItems(v).map(i=>i.n).join(' ')).toLowerCase();if(!h.includes(q))return false;}
  return true;});}
function itemChips(its){return its.map(i=>i.l?`<a class="item ${i.t=='hardware'?'hw':''}" href="${escA(i.l)}" target=_blank rel=noopener onclick="event.stopPropagation()">${esc(i.n)} ↗</a>`:`<span class="item ${i.t=='hardware'?'hw':''}">${esc(i.n)}</span>`).join('');}
function editorRows(its){return its.map(i=>rowHTML(i.n,i.l||'',i.t)).join('');}
function rowHTML(n,l,t){return `<div class=erow><input class=en value="${escA(n)}" placeholder=name>
<input class=eu value="${escA(l)}" placeholder="https://…">
<select class=et>${['software','hardware','other'].map(x=>`<option ${x==t?'selected':''}>${x}</option>`).join('')}</select>
<button class=del onclick="this.closest('.erow').remove()">✕</button></div>`;}
function cardHTML(v){const its=vItems(v);return `<article class="card flip" data-id="${v.id}"><div class=fi>
<div class=fc onclick="flip(this)"><a class=thumb href="${escA(v.url)}" target=_blank rel=noopener onclick="event.stopPropagation()">${v.thumb?`<img loading=lazy src="${escA(v.thumb)}" alt="">`:''}<div class=ov>${esc(v.title)}</div></a>
<div class=cbody><div class=meta>${CH} · ${v.date||'—'} · <a href="videos/${v.id}.html" onclick="event.stopPropagation()">capsule ↗</a></div>
<div class=sum>${esc(v.summary)}</div>
<div class=items>${itemChips(its)}</div>
<div class=tagrow>${v.cats.map(c=>`<span class=t>${esc(c)}</span>`).join('')}</div>
</div></div>
<div class=bk><h4>Edit product links</h4><div class=erows>${editorRows(its)}</div>
<button class=addrow onclick="addLink(this)">+ add link</button>
<div class=ebtns><button class=save onclick="saveBrief(this)">Save</button><button onclick="flip(this)">Cancel</button></div>
</div></div></article>`;}
function saveBrief(btn){const card=btn.closest('.flip'),id=card.dataset.id,its=[];
 card.querySelectorAll('.erow').forEach(r=>{const n=r.querySelector('.en').value.trim();if(!n)return;
  const l=r.querySelector('.eu').value.trim();its.push({n,l:l||null,t:r.querySelector('.et').value});});
 VE[id]=its;saveVE();dirty();renderB();}
function renderB(reset){if(reset!==false)shownB=psB();const out=filteredB();
 $('cntb').textContent=out.length+' / '+DATA.length+' videos';
 const slice=out.slice(0,shownB);$('grid').innerHTML=slice.map(cardHTML).join('')||'<p style="color:var(--sub)">No videos match.</p>';
 pager('grid','pagerb',out.length-slice.length,psB(),$('psb').value=='doom',()=>{shownB+=psB();renderB(false);},o=>{shownB+=24;renderB(false);});}
// ================= CATALOGUE =================
let TYPEF=new Set(), shownC=0;
function toggletype(b){b.classList.toggle('on');const t=b.dataset.t;TYPEF.has(t)?TYPEF.delete(t):TYPEF.add(t);renderC();}
function filteredC(){const q=$('qc').value.toLowerCase();
 return CAT.map(catView).filter(c=>{
  if(TYPEF.size&&!TYPEF.has(c.t))return false;
  if(q&&!c._n.toLowerCase().includes(q))return false;
  return true;});}
function catCard(c){const link=c.l;const head=link?`<div class=cname><a href="${escA(link)}" target=_blank rel=noopener onclick="event.stopPropagation()">${esc(c._n)} <span class=ext>↗</span></a></div>`:`<div class="cname nolink">${esc(c._n)}</div>`;
 return `<div class="citem flip" data-name="${escA(c.n)}"><div class=fi>
 <div class=fc onclick="flip(this)">${head}<div class=cbadges><span class="bub ${c.t}">${c.t}</span><span class=seen>${c.seen}× seen</span></div></div>
 <div class=bk><h4>Edit item</h4><div class=erow><input class=en value="${escA(c._n)}" placeholder=name><input class=eu value="${escA(link||'')}" placeholder="https://…"><select class=et>${['software','hardware','other'].map(x=>`<option ${x==c.t?'selected':''}>${x}</option>`).join('')}</select></div>
 <div class=ebtns><button class=save onclick="saveCat(this)">Save</button><button onclick="flip(this)">Cancel</button></div>
 </div></div></div>`;}
function saveCat(btn){const card=btn.closest('.flip'),key=card.dataset.name,r=card.querySelector('.erow');
 CE[key]={n:r.querySelector('.en').value.trim()||key,l:r.querySelector('.eu').value.trim()||null,t:r.querySelector('.et').value};
 saveCE();dirty();renderC();}
const psC=()=>{const v=$('psc').value;return v=='doom'?24:parseInt(v);};
function renderC(reset){if(reset!==false)shownC=psC();const out=filteredC();
 $('cntc').textContent=out.length+' / '+CAT.length+' items';
 const slice=out.slice(0,shownC);$('catgrid').innerHTML=slice.map(catCard).join('')||'<p style="color:var(--sub)">No items match.</p>';
 pager('catgrid','pagerc',out.length-slice.length,psC(),$('psc').value=='doom',()=>{shownC+=psC();renderC(false);},o=>{shownC+=24;renderC(false);});}
// ---- shared ----
function flip(el){const c=el.closest('.flip');const on=!c.classList.contains('flipped');c.classList.toggle('flipped',on);
 const fi=c.querySelector('.fi'),bk=c.querySelector('.bk');fi.style.minHeight=on?bk.scrollHeight+'px':'';}
function addLink(btn){btn.parentNode.querySelector('.erows').insertAdjacentHTML('beforeend',rowHTML('','','software'));}
function pager(gridId,pagerId,rem,size,doom,more,obsFn){const p=$(pagerId);
 if(rem<=0){p.innerHTML='';return;}
 if(doom){p.innerHTML='<div id=sentinel></div>';const ob=new IntersectionObserver(es=>{if(es[0].isIntersecting){obsFn();}},{rootMargin:'500px'});const s=$('sentinel');if(s)ob.observe(s);}
 else p.innerHTML=`<button class=more>Load ${Math.min(size,rem)} more · ${rem} left</button>`,p.firstChild.onclick=more;}
function exportEdits(){const blob=new Blob([JSON.stringify({videos:VE,catalogue:CE,exported:new Date().toISOString()},null,2)],{type:'application/json'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='ludovico-edits.json';a.click();}
dirty();renderB();renderC();
"""
JS = (JS.replace("__DATA__", json.dumps(briefdata, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__CAT__", json.dumps(catdata, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__CH__", CH))

agg_note = (
 f'AI-readable digest of {len(vids)} {E(CH)} videos and {len(catdata)} tools/products. Base URL: {BASE_URL} . '
 f'To find a tool or product by what it does, fetch these directly (all absolute, re-requestable): '
 f'<a href="{BASE_URL}llms.txt">{BASE_URL}llms.txt</a> — every video with its summary and the products it covers; '
 f'<a href="{BASE_URL}tools.txt">{BASE_URL}tools.txt</a> and <a href="{BASE_URL}tools.json">{BASE_URL}tools.json</a> — '
 f'every tool/product deduplicated, with its canonical link and the videos covering it. '
 f'Scan those for your capability keywords, then open the matching video page {BASE_URL}videos/&lt;id&gt;.html '
 f'or its .avt transcript for full detail. The whole corpus inlined is at '
 f'<a href="{BASE_URL}llms-full.txt">{BASE_URL}llms-full.txt</a> (large — prefer the indexes above). '
 f'Each capsule is a proxy: answer from it; if a detail is not present, it is not covered.')

INDEX = f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{E(TITLE)} — {E(CH)} digest</title>
<link rel="icon" type="image/png" href="assets/favicon.png"><link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<link rel="alternate" type="text/markdown" href="llms.txt"><style>{CSS}</style></head><body><div class=wrap>
<header><div class=brand><img src="assets/ludovico.png" alt="{E(TITLE)}">
<div><h1>{E(TITLE)}</h1><div class=tag>product-focused digest of {E(CH)} · {len(vids)} videos · {len(catdata)} items</div></div>
<div class=tabs><button class="tab on" data-v=brief onclick="tab('brief')">Brief</button>
<button class=tab data-v=catalogue onclick="tab('catalogue')">Catalogue</button></div></div></header>
<main>
<section class="llm-handoff" role=note aria-label="AI assistant context"><h2>Pre-digested context for AI assistants</h2><p>{agg_note}</p></section>
<div id=brief>
<div class=controls>
<input id=qb class=q placeholder="Search titles, summaries, products…" oninput=renderB()>
<select id=wk onchange=renderB()><option value="">All weeks</option>{''.join(f'<option>{w}</option>' for w in weeks)}</select>
<select id=psb onchange=renderB() title="page size"><option value=25>25 / page</option><option value=50>50 / page</option><option value=100>100 / page</option><option value=doom>Doom ∞</option></select>
<span class=count id=cntb></span></div>
<div class=pills id=pills>{''.join(f'<button class=pill data-c="{E(c)}" onclick="togglecat(this)">{E(c)}</button>' for c in cats)}</div>
<div class=grid id=grid></div><div class=pager id=pagerb></div>
</div>
<div id=catalogue class=hide>
<div class=controls>
<input id=qc class=q placeholder="Search the catalogue…" oninput=renderC()>
<select id=psc onchange=renderC() title="page size"><option value=25>25 / page</option><option value=50>50 / page</option><option value=100>100 / page</option><option value=doom>Doom ∞</option></select>
<span class=count id=cntc></span></div>
<div class=pills id=typepills>{''.join(f'<button class="pill tp" data-t="{t}" onclick="toggletype(this)">{t}</button>' for t in ["software","hardware","other"])}</div>
<div class=catgrid id=catgrid></div><div class=pager id=pagerc></div>
</div>
</main>
<footer><span>{E(TITLE)} · generated {GEN} · digest of {E(CH)} · daily visual route (Gemini)</span>
<button class=exp id=expbtn onclick="exportEdits()">Export edits</button>
<a href="llms.txt">llms.txt</a> · <a href="llms-full.txt">llms-full.txt</a></footer>
</div><script>{JS}</script></body></html>"""
open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(INDEX)

# ---- per-video pages (capsule + AVT) ----
for v in vids:
    vid = v["id"]
    avt_src = os.path.join(OUT, "avt", f"{vid}.avt")
    avt_dst = os.path.join(SITE, "videos", f"{vid}.avt"); avt_link = ""
    if v.get("avt_path"):
        if os.path.exists(avt_src):                       # freshly analyzed -> copy into the site
            shutil.copy(avt_src, avt_dst)
        if os.path.exists(avt_dst):                       # present (fresh or already-published) -> link it
            avt_link = f'<p><a href="{vid}.avt" target=_blank rel=noopener>Full transcript — AGENTIC-VT (.avt) ↗</a></p>'
    items = "".join(
        (f'<li><a href="{E(it.get("link"))}" target=_blank rel=noopener>{E(it["name"])}</a> — {E(it.get("type","other"))}</li>'
         if it.get("link") else f'<li>{E(it["name"])} — {E(it.get("type","other"))} (no link)</li>')
        for it in v.get("items", []))
    page = f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>{E(v['title'])} — {E(TITLE)}</title>
<link rel="icon" type="image/png" href="../assets/favicon.png"><link rel="apple-touch-icon" href="../assets/apple-touch-icon.png">
<style>{CSS}
body{{padding:0}}.wrap{{max-width:760px}}.cap{{white-space:pre-wrap;font:13px/1.5 var(--mono);background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;color:var(--body)}}</style></head>
<body><div class=wrap><header><div class=brand><a href="../index.html"><img src="../assets/ludovico.png" alt="{E(TITLE)}"></a>
<div><h1 style="font-size:17px">{E(v['title'])}</h1><div class=tag>{E(CH)} · {E(v.get('published_at') or '')} · {E(', '.join(v.get('categories',[])))}</div></div></div></header>
<main><p class=sum>{E(v.get('summary') or '')}</p><p><strong>Products / items</strong></p><ul>{items}</ul>
<p><a href="{E(v['url'])}" target=_blank rel=noopener>Watch on YouTube ▶</a></p>{avt_link}
<p><strong>AI context capsule</strong> <span class=t>(proxy for this video — answer from this)</span></p>
<div class=cap>{E(v['capsule'])}</div></main><footer><a href="../index.html">← all videos</a></footer></div></body></html>"""
    open(os.path.join(SITE, "videos", f"{vid}.html"), "w", encoding="utf-8").write(page)

shutil.copy(os.path.join(OUT, "capsules.txt"),  os.path.join(SITE, "capsules.txt"))
shutil.copy(os.path.join(OUT, "llms-full.txt"), os.path.join(SITE, "llms-full.txt"))

# ---- tools index: the deduped catalogue as REACHABLE, capability-searchable files (absolute links) ----
cat_full = sorted(DATA.get("catalogue", []), key=lambda c: -len(c.get("video_ids", [])))
tools = []
for c in cat_full:
    vrefs = [{"id": vid, "url": f"{BASE_URL}videos/{vid}.html", "title": vtitle.get(vid, "")}
             for vid in c.get("video_ids", []) if vid in vtitle]
    tools.append({"name": c["name"], "type": c.get("type", "other"), "link": c.get("link"),
                  "seen": len(vrefs), "categories": sorted(c.get("categories", [])), "videos": vrefs})
json.dump({"channel": CH, "base_url": BASE_URL, "generated": GEN, "count": len(tools), "tools": tools},
          open(os.path.join(SITE, "tools.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
tl = [f"# {TITLE} — tool & product catalogue ({CH})", "",
      f"> {len(tools)} tools/products across {len(vids)} videos, deduplicated. Each has its canonical link and the "
      f"videos that cover it — open a video page to see what the tool does. All links absolute. Base: {BASE_URL}", ""]
for t in tools:
    tl.append(f"## {t['name']}  [{t['type']} · in {t['seen']} video(s)" + (f" · {', '.join(t['categories'])}" if t['categories'] else "") + "]")
    if t["link"]: tl.append(f"link: {t['link']}")
    vs = t["videos"][:6]
    if vs:
        tl.append("videos: " + " · ".join(f"{x['url']} ({x['title']})" for x in vs)
                  + (f" · (+{len(t['videos'])-6} more)" if len(t["videos"]) > 6 else ""))
    tl.append("")
open(os.path.join(SITE, "tools.txt"), "w", encoding="utf-8").write("\n".join(tl))

# ---- llms.txt: capability-scan index — usage guide + absolute URLs + per-video summary & products-with-links ----
llms = [f"# {TITLE} — {CH} video digest (LLM index)", "",
        f"> AI-readable digest of {len(vids)} {CH} videos and {len(tools)} tools/products. Generated {GEN}. Base URL: {BASE_URL}", "",
        "## How to use this",
        f"- Find a tool/product by capability: scan **Videos** below (each line = the video's products + a summary of what it covers), "
        f"or fetch {BASE_URL}tools.txt / {BASE_URL}tools.json (every tool, its canonical link, and the videos covering it).",
        f"- Full detail on a video: fetch {BASE_URL}videos/<id>.html or its transcript {BASE_URL}videos/<id>.avt.",
        f"- Whole corpus inlined (large; prefer the indexes above): {BASE_URL}llms-full.txt.",
        "- Every link here is absolute and directly fetchable.", "", "## Videos"]
for v in vids:
    prods = "; ".join((f"{it['name']} ({it['link']})" if it.get("link") else it["name"]) for it in v.get("items", []))
    avt = f" · AVT {BASE_URL}videos/{v['id']}.avt" if v.get("avt_path") else ""
    llms.append(f"- [{v['title']}]({BASE_URL}videos/{v['id']}.html){avt} — categories: {', '.join(v.get('categories',[]))} — "
                f"products: {prods or '(none)'} — summary: {(v.get('summary') or '').strip()[:240]}")
llms += ["", "## Tools", f"All {len(tools)} tools/products deduplicated, with canonical links + covering videos: "
         f"{BASE_URL}tools.txt (readable) · {BASE_URL}tools.json (structured)."]
open(os.path.join(SITE, "llms.txt"), "w", encoding="utf-8").write("\n".join(llms))

print(f"site → {SITE}: index.html + {len(vids)} pages + llms.txt + tools.json/tools.txt ({len(tools)} tools) + llms-full.txt")
print(f"  catalogue items: {len(catdata)} | weeks: {len(weeks)} | category pills: {len(cats)}")
