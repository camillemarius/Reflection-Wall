"""Vorschau fuer TANZ 3D zur Musik: erzeugt eine HTML-Seite, die die Wand im Browser nachbildet.

Die Bilder stammen aus demselben Code wie auf dem Pi (app/applications/dance_routines.py); die
Seite spielt sie nur ab. So laesst sich ein Tanz ohne Musik und ohne Wand anschauen und
beurteilen. Aufruf im Ordner rpi:

    python tools/tanz_vorschau.py vorschau.html

Auf der Seite: Stil waehlen (RUHIG, POP, CLUB, ROCK), Tempo einstellen, Musik an und aus
(aus = Pause: der Taenzer bleibt stehen, und die Frage TANZT DU ETWA OHNE MUSIK erscheint wie
an der Wand), von vorn beginnen.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.applications import dance_routines as r  # noqa: E402
from app.applications.dance_app import HINT, SUB, put_fig  # noqa: E402
from app.applications.dance_scenes import SCENE_LEN, SCENES, Stage  # noqa: E402
from app.driver.display.segments import new_buffer  # noqa: E402
from app.driver.display.cells import lines_to_cells  # noqa: E402

NUMBERS = 24            # so viele Nummern je Stil (je acht Schlaege)
SEED = 1
TEMPO = {"RUHIG": 90, "POP": 112, "CLUB": 128, "ROCK": 140}


def style_data(style: str, frames: list, index: dict) -> dict:
    show = r.MusicShow(seed=SEED)
    show.set_style(style)
    ticks = []
    show.entries(NUMBERS)
    total = show.entries(NUMBERS)[-1][0] + show.entries(NUMBERS)[-1][5]
    for h in range(r.GREET + total):
        for q in range(SUB):
            key = ",".join("%04x" % m for m in show.frame(h, q))
            if key not in index:
                index[key] = len(frames)
                frames.append(key)
            ticks.append(index[key])
    numbers = []
    for start, move, variant, before, place, length in show.entries(NUMBERS):
        numbers.append({"start": start, "laenge": length, "bewegung": move, "variante": variant,
                        "platz": {6: "links", 12: "Mitte", 18: "rechts"}.get(place, "neben der Buehne"),
                        "geht": before != place})
    return {"ticks": ticks, "nummern": numbers, "bpm": TEMPO[style]}


def _add(cells, frames, index) -> int:
    key = ",".join("%04x" % m for m in cells)
    if key not in index:
        index[key] = len(frames)
        frames.append(key)
    return index[key]


def move_data(frames, index) -> dict:
    """Jede Bewegung einzeln: acht Bilder (ein Schlag je Bild) und alle acht Posen nebeneinander."""
    out = {}
    for name, poses in r.MOVES.items():
        loop = []
        for p in poses:
            b = new_buffer()
            put_fig(b, r.HOME, p)
            loop.append(_add(b, frames, index))
        sheet = new_buffer()
        for i, p in enumerate(poses):
            put_fig(sheet, 1 + 3 * i, p)
        styles = [s for s, moves in r.STYLES.items() if name in moves]
        out[name] = {"loop": loop, "sheet": _add(sheet, frames, index), "stile": styles}
    for name, scene in SCENES.items():  # Zwischenspiele: eine ganze Szene, in Vierteln
        ticks = []
        for k in range(SCENE_LEN):
            for q in range(SUB):
                b = new_buffer()

                def dance(buf, col, beat=k >> 1):
                    put_fig(buf, col, r.MOVES["grund"][beat % 8])
                scene(b, k, q, Stage(place=r.HOME, dance=dance))
                ticks.append(_add(b, frames, index))
        out["Zwischenspiel: " + name] = {"loop": ticks[::8], "ticks": ticks,
                                         "sheet": ticks[16 * SUB], "stile": ["alle"]}
    return out


def build() -> dict:
    frames, index = [], {}
    data = {"styles": {s: style_data(s, frames, index) for s in r.STYLES}}
    data["moves"] = move_data(frames, index)
    for name, cells in (("warten", r.waiting_frame()), ("frage", lines_to_cells(HINT))):
        key = ",".join("%04x" % m for m in cells)
        if key not in index:
            index[key] = len(frames)
            frames.append(key)
        data[name] = index[key]
    data["frames"] = frames
    data["greet"] = r.GREET
    data["phrase"] = r.PHRASE
    data["sub"] = SUB
    return data


PAGE = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TANZ 3D: Vorschau</title>
<style>
 body{margin:0;background:#111315;color:#d8dde2;font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}
 main{max-width:1000px;margin:0 auto;padding:18px}
 h1{font-size:20px;margin:0 0 4px} p{margin:4px 0 12px;color:#9aa3ab}
 canvas{width:100%;display:block;border-radius:8px;background:#1a1d20}
 .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:14px 0}
 button{background:#22262b;color:#d8dde2;border:1px solid #3a4047;border-radius:6px;padding:8px 14px;font:inherit;cursor:pointer}
 button.on{background:#ff2b1c;border-color:#ff2b1c;color:#fff}
 label{display:flex;gap:8px;align-items:center}
 input[type=range]{width:180px}
 select{background:#22262b;color:#d8dde2;border:1px solid #3a4047;border-radius:6px;padding:8px;font:inherit}
 #info{font-variant-numeric:tabular-nums;color:#c4cbd2}
</style></head><body><main>
<h1>TANZ 3D zur Musik: Vorschau</h1>
<p>Dieselben Bilder wie an der Wand, erzeugt aus dem Programm des Pi. Musik aus ist wie eine Pause: der Tänzer bleibt stehen, und die Frage erscheint.</p>
<canvas id="wall"></canvas>
<div class="bar" id="styles"></div>
<div class="bar">
 <button id="music" class="on">Musik läuft</button>
 <button id="restart">Von vorn (BT5)</button>
 <button id="zoom">Ausschnitt</button>
 <label>Tempo <input id="bpm" type="range" min="80" max="160" step="1"><span id="bpmv"></span> BPM</label>
</div>
<div class="bar">
 <label>Bewegung einzeln <select id="move"><option value="">(aus: ganze Show)</option></select></label>
 <button id="sheet">Alle 8 Posen nebeneinander</button>
</div>
<div id="info"></div>
</main>
<script>
const DATA = __DATA__;
const A=1<<5,B=1<<1,C=1<<15,D1=1<<10,D2=1<<13,E=1<<9,F=1<<7,G1=1<<8,G2=1<<0,H=1<<6,I=1<<4,J=1<<3,K=1<<11,L=1<<12,M=1<<14,DPB=1<<2;
const COLS=24, ROWS=4, N=96, BW=1.8, BH=2.4, GW=1.0, GH=1.5, SL=0.18, GAPX=0.072, GAPY=0.576, PAD=0.7;
const GX0=(BW-(GW+SL*GH))/2-0.05, GY0=(BH-GH)/2, PX=BW+GAPX, PY=BH+GAPY;
let C0=0, CN=COLS;  // gezeigte Spalten: ganze Wand oder Ausschnitt um den Taenzer
const WH=ROWS*BH+(ROWS-1)*GAPY; const ww=()=>CN*BW+(CN-1)*GAPX;
const sl=(x,y)=>[x+SL*(GH-y),y];
const SEGDEF=[[A,0,0,.5,0,0],[A,.5,0,1,0,0],[B,1,0,1,.75,0],[C,1,.75,1,1.5,0],[D1,0,1.5,.5,1.5,0],[D2,.5,1.5,1,1.5,0],
 [E,0,.75,0,1.5,0],[F,0,0,0,.75,0],[G1,0,.75,.5,.75,0],[G2,.5,.75,1,.75,0],[I,.5,0,.5,.75,0],[L,.5,.75,.5,1.5,0],
 [H,0,0,.5,.75,1],[J,1,0,.5,.75,1],[K,0,1.5,.5,.75,1],[M,1,1.5,.5,.75,1]];
const T=0.12;
const SHAPES=SEGDEF.map(([bit,x1,y1,x2,y2,diag])=>{
 const dx=x2-x1,dy=y2-y1,len=Math.hypot(dx,dy),ux=dx/len,uy=dy/len,nx=-uy,ny=ux,h=T/2; let poly;
 if(!diag){const g=0.03,p1x=x1+ux*g,p1y=y1+uy*g,p2x=x2-ux*g,p2y=y2-uy*g;
  poly=[[p1x,p1y],[p1x+ux*h+nx*h,p1y+uy*h+ny*h],[p2x-ux*h+nx*h,p2y-uy*h+ny*h],[p2x,p2y],[p2x-ux*h-nx*h,p2y-uy*h-ny*h],[p1x+ux*h-nx*h,p1y+uy*h-ny*h]];}
 else{const gs=0.14,ge=0.08,w=h*0.85,p1x=x1+ux*gs,p1y=y1+uy*gs,p2x=x2-ux*ge,p2y=y2-uy*ge;
  poly=[[p1x+nx*w,p1y+ny*w],[p2x+nx*w,p2y+ny*w],[p2x-nx*w,p2y-ny*w],[p1x-nx*w,p1y-ny*w]];}
 return {bit, poly: poly.map(([x,y])=>sl(x,y))};
});
const FR=DATA.frames.map(s=>s.split(',').map(x=>parseInt(x,16)));
const cv=document.getElementById('wall'), ctx=cv.getContext('2d'); let S=1, pts=[];
function layout(){
 const w=cv.clientWidth, h=w*(WH+2*PAD)/(ww()+2*PAD), dpr=Math.min(window.devicePixelRatio||1,2);
 if(w<50) return;  // noch keine Breite: die Schleife versucht es beim naechsten Bild wieder
 const hh=Math.round(h)+'px'; if(cv.style.height!==hh) cv.style.height=hh; cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr); S=cv.width/(ww()+2*PAD);
 pts=[]; for(let i=0;i<N;i++){const c=i%COLS-C0,r=Math.floor(i/COLS),ox=PAD+c*PX+GX0,oy=PAD+r*PY+GY0;
  pts.push(SHAPES.map(s=>s.poly.map(([x,y])=>[(ox+x)*S,(oy+y)*S])));}
 draw(current);
}
function path(c,i,m){ for(let k=0;k<16;k++){ if(m===null||(m&SHAPES[k].bit)){const p=pts[i][k]; c.moveTo(p[0][0],p[0][1]); for(let j=1;j<p.length;j++) c.lineTo(p[j][0],p[j][1]); c.closePath();}}}
let current=FR[DATA.warten];
function draw(cells){
 current=cells; if(!pts.length) return; ctx.fillStyle='#1a1d20'; ctx.fillRect(0,0,cv.width,cv.height);
 const vis=i=>{const c=i%COLS; return c>=C0&&c<C0+CN;};
 for(let r=0;r<ROWS;r++) for(let c=0;c<CN;c++){ctx.fillStyle='#08090a'; ctx.fillRect((PAD+c*PX)*S,(PAD+r*PY)*S,BW*S,BH*S);}
 ctx.beginPath(); for(let i=0;i<N;i++) if(vis(i)) path(ctx,i,null); ctx.fillStyle='rgba(205,210,214,0.08)'; ctx.fill();
 ctx.beginPath(); for(let i=0;i<N;i++) if(cells[i]&&vis(i)) path(ctx,i,cells[i]);
 ctx.save(); ctx.fillStyle='#ff2b1c'; ctx.shadowColor='#ff2b1c'; ctx.shadowBlur=S*0.5; ctx.fill(); ctx.restore();
}
let style='POP', pos=0, music=true, hintUntil=0, last=performance.now();
const stylesBar=document.getElementById('styles'), bpm=document.getElementById('bpm'), bpmv=document.getElementById('bpmv');
for(const s of Object.keys(DATA.styles)){ const b=document.createElement('button'); b.textContent=s; b.dataset.s=s;
 b.onclick=()=>{style=s; bpm.value=DATA.styles[s].bpm; pos=0; sync();}; stylesBar.appendChild(b);}
function sync(){ for(const b of stylesBar.children) b.classList.toggle('on', b.dataset.s===style);
 bpmv.textContent=bpm.value; const m=document.getElementById('music'); m.classList.toggle('on',music); m.textContent=music?'Musik läuft':'Musik aus (Pause)'; }
bpm.oninput=sync;
document.getElementById('music').onclick=()=>{ music=!music; if(!music) hintUntil=performance.now()+3000; sync(); };
document.getElementById('restart').onclick=()=>{ pos=0; };
document.getElementById('zoom').onclick=e=>{ const z=CN===COLS; C0=z?4:0; CN=z?16:COLS;
 e.target.classList.toggle('on',z); e.target.textContent=z?'Ganze Wand':'Ausschnitt'; laidOut=-1; };
if((window.innerWidth||1000)<700){ C0=4; CN=16; const z=document.getElementById('zoom'); z.classList.add('on'); z.textContent='Ganze Wand'; }
bpm.value=DATA.styles[style].bpm; sync();
let single='', sheet=false; const moveSel=document.getElementById('move');
for(const [name,m] of Object.entries(DATA.moves)){ const o=document.createElement('option'); o.value=name;
 o.textContent=name+' ('+m.stile.join(', ')+')'; moveSel.appendChild(o); }
moveSel.onchange=()=>{ single=moveSel.value; pos=0; if(!single){ sheet=false; } syncSheet(); };
document.getElementById('sheet').onclick=()=>{ if(!single){ single=Object.keys(DATA.moves)[0]; moveSel.value=single; }
 sheet=!sheet; if(sheet){ C0=0; CN=COLS; laidOut=-1; } syncSheet(); };
function syncSheet(){ const b=document.getElementById('sheet'); b.classList.toggle('on',sheet); }
function frame(now){
 // Manche Handys melden im ersten Bild eine Zeit vor dem Start: nie rueckwaerts, nie grosse Spruenge
 const dt=Math.min(0.25, Math.max(0, (now-last)/1000)); last=now; const st=DATA.styles[style], sub=DATA.sub;
 if(music) pos+=dt*bpm.value/30;
 const total=st.ticks.length/sub, loopStart=DATA.greet;
 if(!(pos>=0)) pos=0;
 if(pos>=total) pos=loopStart+(pos-loopStart)%(total-loopStart);
 if(single){ const m=DATA.moves[single], beat=Math.floor(pos/2)%8;
  draw(FR[sheet? m.sheet : m.ticks ? m.ticks[Math.floor(pos*sub)%m.ticks.length] : m.loop[beat]]);
  document.getElementById('info').textContent = sheet ? `${single}: alle 8 Posen von links nach rechts (Schlag 1 bis 8)`
   : `${single}: Schlag ${beat+1} von 8 · Stile: ${m.stile.join(', ')}`;
  requestAnimationFrame(loop); return; }
 if(!music && now<hintUntil){ draw(FR[DATA.frage]); }
 else draw(FR[st.ticks[Math.min(st.ticks.length-1, Math.floor(pos*sub))]] || FR[DATA.warten]);
 const h=Math.floor(pos), info=document.getElementById('info');
 if(h<DATA.greet) info.textContent='Begrüssung: er winkt';
 else { const t=h-DATA.greet; let n=0; while(n+1<st.nummern.length && st.nummern[n+1].start<=t) n++;
  const x=st.nummern[n], beat=Math.floor((t-x.start)/2)+1, of=x.laenge/2;
  info.textContent = x.bewegung.startsWith('szene:') ? `Nummer ${n+1}: Zwischenspiel ${x.bewegung.slice(6)} · Schlag ${beat} von ${of}`
   : `Nummer ${n+1}: ${x.bewegung}, ${x.variante}, Platz ${x.platz}${x.geht?' (geht hin)':''} · Schlag ${beat} von ${of}`; }
 requestAnimationFrame(loop);
}
function fail(e){ const i=document.getElementById('info'); i.style.color='#ff6b5e'; i.textContent='Fehler in der Vorschau: '+(e&&e.message||e); }
addEventListener('error', ev=>fail(ev.error||ev.message));
let laidOut=-1;
function loop(now){ try{
 const w=cv.clientWidth; if(w>=50 && w!==laidOut){ laidOut=w; layout(); }  // Breite neu? dann neu aufbauen
 frame(now); }catch(e){ fail(e); } }
requestAnimationFrame(loop);
</script></body></html>
"""


def main(argv=None) -> None:
    args = sys.argv[1:] if argv is None else argv
    out = Path(args[0] if args else "tanz-vorschau.html")
    out.write_text(PAGE.replace("__DATA__", json.dumps(build(), separators=(",", ":"))),
                   encoding="utf-8")
    print(f"geschrieben: {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
