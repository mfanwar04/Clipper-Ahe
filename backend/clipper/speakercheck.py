"""Alat cek akurasi deteksi pembicara (2 orang).

Alur untuk pengguna:
  1. label-pembicara.bat  -> membuka halaman web; pengguna menonton klip dan menekan tombol saat
                              pembicara berganti; hasilnya berupa teks pendek yang ditempel ke chat.
  2. periksa-pembicara.bat -> membandingkan label itu dengan hasil deteksi, mencetak akurasi per klip.

Format label (teks biasa, satu baris per klip, waktu = detik pada video SUMBER):
    clip01: kiri 631.2-640.5; kanan 640.5-650.0; diam 650.0-652.0
'kiri'/'kanan' = orang di sisi kiri/kanan layar (track 0/1, urut dari kiri), 'diam' = tidak ada yang bicara
atau tumpang tindih (tidak dihitung).
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .reframe import _assign, pick_speakers  # noqa: PLC2701

SIDES = {"kiri": 0, "kanan": 1}


# ---------------------------------------------------------------------------
# label
# ---------------------------------------------------------------------------

def parse_labels(text: str) -> dict[str, list[tuple[str, float, float]]]:
    """'clip01: kiri 1.0-2.5; kanan 2.5-4' (banyak baris) -> {'clip01': [('kiri', 1.0, 2.5), ...]}"""
    out: dict[str, list[tuple[str, float, float]]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        clip, rest = line.split(":", 1)
        segs = []
        for m in re.finditer(r"(kiri|kanan|diam)\s+([\d.]+)\s*-\s*([\d.]+)", rest.lower()):
            a, b = float(m.group(2)), float(m.group(3))
            if b > a:
                segs.append((m.group(1), a, b))
        if segs:
            out.setdefault(clip.strip().lower(), []).extend(segs)
    return out


def label_at(segs: list[tuple[str, float, float]], t: float) -> str | None:
    for state, a, b in segs:
        if a <= t < b:
            return state
    return None


# ---------------------------------------------------------------------------
# data deteksi dari *.reframe.json
# ---------------------------------------------------------------------------

@dataclass
class PartData:
    clip: str
    start: float
    times: list[float]            # waktu absolut pada video sumber
    mouth: np.ndarray             # (n, 2)
    motion: np.ndarray            # (n, 2)
    seen: np.ndarray              # (n, 2) bool
    saved: list[int]              # pilihan yang dipakai saat render (kosong bila tidak ada)


def load_parts(reframe_json: Path) -> list[PartData]:
    j = json.loads(reframe_json.read_text(encoding="utf-8"))
    parts = []
    for p in j.get("parts", []):
        tracks = p.get("tracks")
        if not tracks or len(tracks) != 2:
            continue
        frames = p["frames"]
        n = len(frames)
        mouth, motion = np.zeros((n, 2)), np.zeros((n, 2))
        seen = np.zeros((n, 2), dtype=bool)
        for i, fr in enumerate(frames):
            for f in fr["faces"]:
                k = _assign(_Face(f["x"]), tracks)
                mouth[i, k] = max(mouth[i, k], f.get("mouth", 0.0))
                motion[i, k] = max(motion[i, k], f.get("motion", 0.0))
                seen[i, k] = True
        parts.append(PartData(j["clip"], p["start"], [p["start"] + fr["t"] for fr in frames],
                              mouth, motion, seen, list(p.get("speaker", []))))
    return parts


@dataclass
class _Face:  # hanya untuk _assign (butuh .cx)
    cx: float


def replay(part: PartData, min_shot: float = 1.5) -> list[int]:
    """Jalankan ulang pemilih pembicara versi kode saat ini pada data tersimpan."""
    rel = [t - part.start for t in part.times]
    return pick_speakers(part.mouth, part.seen, rel, min_shot, part.motion)


# ---------------------------------------------------------------------------
# evaluasi
# ---------------------------------------------------------------------------

@dataclass
class Score:
    clip: str
    n: int = 0
    correct: int = 0
    confusion: dict[tuple[str, str], int] = None  # (label, dipilih) -> jumlah
    wrong_spans: list[tuple[float, float, str, str]] = None  # (mulai, selesai, seharusnya, dipilih)

    @property
    def accuracy(self) -> float:
        return self.correct / self.n if self.n else float("nan")


def evaluate(parts: list[PartData], labels: dict[str, list[tuple[str, float, float]]],
             use_saved: bool = False, min_shot: float = 1.5, chooser=None) -> list[Score]:
    scores: dict[str, Score] = {}
    for part in parts:
        segs = labels.get(part.clip.lower())
        if not segs:
            continue
        choice = chooser(part) if chooser else part.saved if use_saved and part.saved else replay(part, min_shot)
        sc = scores.setdefault(part.clip, Score(part.clip, confusion={}, wrong_spans=[]))
        open_span = None
        for t, c in zip(part.times, choice):
            lab = label_at(segs, t)
            if lab not in SIDES:
                continue
            picked = "kiri" if c == 0 else "kanan"
            sc.n += 1
            sc.confusion[(lab, picked)] = sc.confusion.get((lab, picked), 0) + 1
            if lab == picked:
                sc.correct += 1
                if open_span:
                    sc.wrong_spans.append(open_span)
                    open_span = None
            elif open_span and open_span[2:] == (lab, picked):
                open_span = (open_span[0], t, lab, picked)
            else:
                if open_span:
                    sc.wrong_spans.append(open_span)
                open_span = (t, t, lab, picked)
        if open_span:
            sc.wrong_spans.append(open_span)
    return list(scores.values())


def format_report(scores: list[Score], title: str) -> str:
    lines = [f"== {title} =="]
    tn = tc = 0
    for s in scores:
        tn += s.n
        tc += s.correct
        lines.append(f"{s.clip}: akurasi {s.accuracy * 100:.0f}%  ({s.correct}/{s.n} sampel berlabel)")
        for (lab, pick), n in sorted(s.confusion.items()):
            if lab != pick:
                lines.append(f"    seharusnya {lab}, sorotan ke {pick}: {n} sampel")
        for a, b, lab, pick in s.wrong_spans:
            if b - a >= 0.8:
                lines.append(f"    salah {a:.1f}-{b + 0.2:.1f} dtk: seharusnya {lab}, sorotan {pick}")
    if tn:
        lines.append(f"TOTAL: {tc / tn * 100:.0f}%  ({tc}/{tn})")
    else:
        lines.append("Tidak ada sampel berlabel yang cocok dengan data deteksi (cek id klip dan rentang waktu).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# halaman pelabelan
# ---------------------------------------------------------------------------

def clip_ranges(clips_dir: Path) -> list[dict]:
    """Rentang tiap klip (waktu sumber) dari *.reframe.json: hanya bagian utama."""
    out = []
    for f in sorted(clips_dir.glob("*.reframe.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        mains = [p for p in j.get("parts", []) if p.get("kind") == "main"]
        if not any(p.get("tracks") for p in mains):
            continue  # bukan klip 2 orang
        out.append({"id": j["clip"], "start": round(min(p["start"] for p in mains), 2),
                    "end": round(max(p["end"] for p in mains), 2)})
    return out


def write_label_page(clips_dir: Path, source: Path) -> Path | None:
    clips = clip_ranges(clips_dir)
    if not clips:
        return None
    rel = Path("..") / source.name
    page = _PAGE.replace("__CLIPS__", json.dumps(clips)).replace(
        "__SRC__", html.escape(rel.as_posix(), quote=True))
    out = clips_dir / "label-pembicara.html"
    out.write_text(page, encoding="utf-8")
    return out


_PAGE = r"""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><title>Label pembicara</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
 body{font-family:system-ui,sans-serif;margin:0;background:#111;color:#eee}
 main{max-width:900px;margin:0 auto;padding:16px}
 video{width:100%;max-height:50vh;background:#000;border-radius:8px}
 .row{display:flex;gap:10px;margin:10px 0;flex-wrap:wrap;align-items:center}
 button,select{font-size:1.1rem;padding:12px 18px;border-radius:8px;border:0;cursor:pointer}
 .big{flex:1;font-size:1.5rem;padding:22px 10px;color:#fff}
 #kiri{background:#2563eb}#kanan{background:#dc2626}#diam{background:#555}
 .on{outline:5px solid #facc15}
 #bar{height:26px;background:#222;border-radius:6px;position:relative;overflow:hidden}
 #bar i{position:absolute;top:0;bottom:0}
 #cur{position:absolute;top:0;bottom:0;width:2px;background:#fff}
 textarea{width:100%;height:120px;background:#000;color:#9f9;border:1px solid #444;border-radius:6px;padding:8px}
 small{color:#aaa}
</style></head><body><main>
<h2>Label pembicara</h2>
<p><small>Tonton klipnya. Tekan <b>A / ←</b> saat orang di <b>kiri</b> mulai bicara, <b>L / →</b> untuk orang di <b>kanan</b>,
<b>S / ↓</b> saat tidak ada yang bicara atau bicara bersamaan. Cukup tekan saat berganti. Spasi = putar/jeda.
Salah tekan? Tekan <b>Backspace</b> (hapus yang terakhir).</small></p>
<div class="row"><select id="clip"></select>
 <select id="rate"><option value="1">Kecepatan 1x</option><option value="0.75">0.75x</option><option value="0.5">0.5x</option></select>
 <button id="restart">Ulangi klip ini</button></div>
<video id="v" controls src="__SRC__"></video>
<div id="bar" style="cursor:pointer" title="Klik untuk loncat ke posisi ini"><div id="cur"></div></div>
<div class="row"><small>Geser manual:</small>
 <button data-step="-5">−5 dtk</button><button data-step="-1">−1 dtk</button><button data-step="-0.2">−0,2</button>
 <button data-step="0.2">+0,2</button><button data-step="1">+1 dtk</button><button data-step="5">+5 dtk</button>
 <small>Atau klik bar warna di atas. Saat video dijeda, A/L/S mencatat tepat di posisi itu. Tombol , dan . = ∓1 dtk.</small></div>
<div class="row">
 <button class="big" id="kiri">◀ KIRI (A)</button>
 <button class="big" id="diam">tidak ada (S)</button>
 <button class="big" id="kanan">KANAN (L) ▶</button></div>
<div class="row"><button id="copy">Salin semua hasil</button><small id="msg"></small></div>
<textarea id="out" readonly></textarea>
<script>
const CLIPS=__CLIPS__, LAG=0.3;  // jeda reaksi manusia (detik) dikurangkan dari waktu tekan
const v=document.getElementById('v'), sel=document.getElementById('clip'), out=document.getElementById('out');
const store=JSON.parse(localStorage.getItem('labels')||'{}');   // id -> [[t,state],...]
let cur=CLIPS[0];
CLIPS.forEach((c,i)=>{const o=document.createElement('option');o.value=i;o.textContent=c.id+' ('+c.start+'–'+c.end+' dtk)';sel.appendChild(o)});
function load(){cur=CLIPS[sel.value];v.currentTime=cur.start;draw()}
sel.onchange=load; v.addEventListener('loadedmetadata',load);
document.getElementById('rate').onchange=e=>v.playbackRate=+e.target.value;
document.getElementById('restart').onclick=()=>{store[cur.id]=[];save();load();v.play()};
function mark(state){
  // saat diputar: kurangi jeda reaksi; saat dijeda (setelah geser manual): pakai posisi tepat
  const t=+Math.min(cur.end,Math.max(cur.start,v.currentTime-(v.paused?0:LAG))).toFixed(2);
  const ev=store[cur.id]=(store[cur.id]||[]).filter(e=>Math.abs(e[0]-t)>0.05);
  ev.push([t,state]);ev.sort((a,b)=>a[0]-b[0]);save();draw();flash(state)}
function seekTo(t){v.currentTime=Math.min(cur.end,Math.max(cur.start,t));draw()}
document.getElementById('bar').onclick=e=>{const r=e.currentTarget.getBoundingClientRect();
  seekTo(cur.start+(e.clientX-r.left)/r.width*(cur.end-cur.start))};
document.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>seekTo(v.currentTime+(+b.dataset.step)));
function flash(s){['kiri','kanan','diam'].forEach(k=>document.getElementById(k).classList.toggle('on',k===s))}
function segs(id){const ev=store[id]||[],c=CLIPS.find(x=>x.id===id),r=[];
  for(let i=0;i<ev.length;i++){const b=i+1<ev.length?ev[i+1][0]:c.end;
    if(b>ev[i][0])r.push(ev[i][1]+' '+ev[i][0].toFixed(2)+'-'+b.toFixed(2))}return r}
function save(){localStorage.setItem('labels',JSON.stringify(store));
  out.value=Object.keys(store).filter(k=>(store[k]||[]).length).map(k=>k+': '+segs(k).join('; ')).join('\n')}
function draw(){const bar=document.getElementById('bar');[...bar.querySelectorAll('i')].forEach(e=>e.remove());
  const len=cur.end-cur.start,col={kiri:'#2563eb',kanan:'#dc2626',diam:'#666'},ev=store[cur.id]||[];
  ev.forEach((e,i)=>{const b=i+1<ev.length?ev[i+1][0]:cur.end,x=document.createElement('i');
    x.style.left=((e[0]-cur.start)/len*100)+'%';x.style.width=((b-e[0])/len*100)+'%';x.style.background=col[e[1]];bar.insertBefore(x,bar.firstChild)})}
setInterval(()=>{if(cur){document.getElementById('cur').style.left=Math.min(100,Math.max(0,(v.currentTime-cur.start)/(cur.end-cur.start)*100))+'%';
  if(v.currentTime>=cur.end&&!v.paused){v.pause();document.getElementById('msg').textContent='Klip selesai. Pilih klip berikutnya atau salin hasil.'}draw()}},200);
document.getElementById('kiri').onclick=()=>mark('kiri');
document.getElementById('kanan').onclick=()=>mark('kanan');
document.getElementById('diam').onclick=()=>mark('diam');
document.addEventListener('keydown',e=>{const k=e.key.toLowerCase();
  if(k==='a'||k==='arrowleft')mark('kiri');else if(k==='l'||k==='arrowright')mark('kanan');
  else if(k==='s'||k==='arrowdown')mark('diam');
  else if(k===','){seekTo(v.currentTime-1)}else if(k==='.'){seekTo(v.currentTime+1)}
  else if(k==='backspace'){(store[cur.id]||[]).pop();save();draw()}
  else if(k===' '){e.preventDefault();v.paused?v.play():v.pause()}});
document.getElementById('copy').onclick=()=>{out.select();navigator.clipboard.writeText(out.value).then(()=>
  document.getElementById('msg').textContent='Tersalin! Tempel ke chat Claude.',()=>{document.execCommand('copy');
  document.getElementById('msg').textContent='Tersalin (atau salin manual dari kotak).'})};
save();
</script></main></body></html>
"""
