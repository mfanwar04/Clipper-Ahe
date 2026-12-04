// Editor klip (issue #36): rentang klip di timeline gelombang suara, teks di sekitar klip, teaser, judul.
// Tampilan mengikuti mockup frontend/mockup (fungsi sEditor). Aturan rentang/teaser diperiksa lagi di server
// (clipper/editor.py); menempel ke batas kata juga dihitung server (POST /snap) agar sama dengan AI.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, CameraChoice, CameraMode, Clip, Job, ProjectDetail, RenderPart } from "../api";
import { Icon } from "../components/Icon";
import { getLang, t } from "../i18n";
import { useApp } from "../state";
import { clsx, fmt, useLoad } from "../util";
import { useMusicPlayer } from "./MusicTab";
import { MusicSearch } from "../components/MusicSearch";

const PAD = 15;        // detik di kiri/kanan klip yang tampil di timeline
const MIN_CLIP = 3;    // sama dengan clipper/editor.py MIN_CLIP
const GRAB = 12;       // px: jarak sentuh garis awal/akhir

interface W { i: number; start: number; end: number; text: string }
interface Draft { start: number; end: number; hook: string; title: string; caption: string; hashtags: string; teaser: [number, number][]; teaserOn: boolean; cams: CameraChoice[]; music: string }

const fmt1 = (s: number) => `${fmt(s)}${getLang() === "en" ? "." : ","}${Math.floor((Math.max(s, 0) * 10) % 10)}`;
const secs = (s: number) => `${s.toFixed(1).replace(".", getLang() === "en" ? "." : ",")} ${t("dtk", "s")}`;
const r2 = (x: number) => Math.round(x * 100) / 100;

// kamera per bagian (issue #37): bagian = potongan teaser dan shot klip utama dari render terakhir;
// pilihan tersimpan dicocokkan ke bagian menurut waktu (bagian yang paling banyak bertumpuk)
const CAM_MODES: CameraMode[] = ["auto", "track", "switch", "stack", "fit"];
const camLabel = (m: string) =>
  ({
    auto: t("Otomatis", "Automatic"), track: t("Ikuti satu wajah", "Follow one face"),
    switch: t("Gantian pembicara", "Switch between speakers"), stack: t("Atas-bawah", "Top and bottom"),
    fit: t("Tampil penuh", "Show the full frame"), center: t("Tengah (tanpa wajah)", "Centre (no face)"),
  } as Record<string, string>)[m] ?? m;

function camOf(c: Clip, pt: RenderPart): CameraMode {
  let best = 0, mode: CameraMode = "auto";
  for (const x of c.camera ?? []) {
    const overlap = Math.min(x.end, pt.end) - Math.max(x.start, pt.start);
    if (x.kind === pt.kind && overlap > best) { best = overlap; mode = x.mode; }
  }
  return mode;
}

function draftOf(c: Clip): Draft {
  return {
    start: c.start, end: c.end, hook: c.hook || c.title, title: c.title, caption: c.caption,
    hashtags: c.hashtags.join(" "), teaser: c.teaser.map(([a, b]) => [a, b] as [number, number]), teaserOn: c.teaser.length > 0,
    cams: (c.render?.parts ?? []).map((pt) => ({ kind: pt.kind, start: pt.start, end: pt.end, mode: camOf(c, pt) })),
    music: c.music ?? "",
  };
}

const tags = (s: string) => s.split(/[\s,]+/).filter(Boolean).map((x) => (x.startsWith("#") ? x : `#${x}`));

function patchOf(d: Draft): Partial<Clip> {
  return {
    start: r2(d.start), end: r2(d.end), hook: d.hook.trim(), title: d.title.trim(), caption: d.caption.trim(),
    hashtags: tags(d.hashtags), teaser: d.teaserOn ? d.teaser : [], music: d.music,
    // tanpa bagian dari render (belum dirender): pilihan kamera yang tersimpan tidak disentuh
    ...(d.cams.length ? { camera: d.cams.some((x) => x.mode !== "auto") ? d.cams : [] } : {}),
  };
}

const sameDraft = (a: Draft, b: Draft) => JSON.stringify(patchOf(a)) === JSON.stringify(patchOf(b));
const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function ClipEditor({ p, cid, from, jobs, reload }: { p: ProjectDetail; cid: string; from: string; jobs: Job[]; reload: () => void }) {
  const { go, addJob, toast } = useApp();
  const clip = p.candidates.find((c) => c.id === cid);
  const back = `/proyek/${p.id}/${from === "hasil" ? "hasil" : "review"}`;
  if (!clip)
    return (
      <div className="card">
        <p>{t(`Klip ${cid} tidak ada (mungkin sudah dibuang).`, `Clip ${cid} does not exist (it may have been removed).`)}</p>
        <button className="btn" onClick={() => go(back)}>&larr; {t("Kembali", "Back")}</button>
      </div>
    );
  return <Editor key={cid} p={p} clip={clip} back={back} from={from} jobs={jobs} go={go} addJob={addJob} toast={toast} reload={reload} />;
}

function Editor({ p, clip, back, from, jobs, go, addJob, toast, reload }: {
  p: ProjectDetail; clip: Clip; back: string; from: string; jobs: Job[];
  go: (to: string) => void; addJob: (j: Job) => void; toast: (m: string) => void; reload: () => void;
}) {
  const [d, setD] = useState<Draft>(() => draftOf(clip));
  const [saved, setSaved] = useState<Draft>(() => draftOf(clip));
  const [busy, setBusy] = useState(false);
  const [win, setWin] = useState<[number, number]>(() => [Math.max(0, clip.start - PAD), Math.min(p.duration || clip.end + PAD, clip.end + PAD)]);
  const [sel, setSel] = useState<[number, number] | null>(null);
  const [now, setNow] = useState(clip.start);
  const src = useRef<HTMLVideoElement>(null);
  const stopAt = useRef<number | null>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drag = useRef<"s" | "e" | null>(null);
  const awaitingAi = useRef(false);

  const { data: tr } = useLoad(() => api.transcript(p.id), [p.id]);
  const { data: lib, setData: setLib } = useLoad(() => api.music(p.id), [p.id]);
  const player = useMusicPlayer();
  const [addingMusic, setAddingMusic] = useState(false);
  const [searchingMusic, setSearchingMusic] = useState(false);
  const addMusic = async () => {  // #117: tambah lagu dari laptop langsung di editor, lalu pilih untuk klip ini
    setAddingMusic(true);
    try {
      const r = await api.pickMusic();
      if (r.picked && r.track) {
        setLib(await api.music(p.id));
        setD((x) => ({ ...x, music: r.track!.id }));
        toast(t(`"${r.track.name}" ditambahkan dan dipilih untuk klip ini`, `"${r.track.name}" added and chosen for this clip`));
      }
    } catch (e: any) { toast(e.message); } finally { setAddingMusic(false); }
  };
  const words: W[] = useMemo(() => {
    let i = 0;
    return (tr?.segments ?? []).flatMap((s) => s.words.map((w) => ({ i: i++, start: w.start, end: w.end, text: w.text })));
  }, [tr]);
  const { data: wave } = useLoad(
    () => (p.source_exists ? api.waveform(p.id, win[0], win[1]) : Promise.resolve(null)), [p.id, win[0], win[1], p.source_exists]);

  const aiJob = jobs.find((j) => j.kind === "rehook" && j.params.clip === clip.id);
  const renderJob = jobs.find((j) => j.kind === "render" && j.status === "running" && (!(j.params.clips as string[])?.length || (j.params.clips as string[]).includes(clip.id)));
  const dirty = !sameDraft(d, saved);
  const dur = d.end - d.start;

  // teaser dari AI selesai: ambil hasilnya (halaman proyek memuat ulang data saat pekerjaan selesai)
  useEffect(() => {
    if (aiJob) { awaitingAi.current = true; return; }
    if (!awaitingAi.current) return;
    awaitingAi.current = false;
    const fresh = draftOf(clip);
    setD((x) => ({ ...x, teaser: fresh.teaser, teaserOn: fresh.teaser.length > 0 || x.teaserOn, hook: fresh.hook }));
    setSaved((x) => ({ ...x, teaser: fresh.teaser, teaserOn: fresh.teaser.length > 0 || x.teaserOn, hook: fresh.hook }));
  }, [aiJob, clip]);

  // garis klip mendekati tepi timeline: lebarkan timeline
  useEffect(() => {
    if (d.start < win[0] + 2 || d.end > win[1] - 2)
      setWin([Math.max(0, Math.min(win[0], d.start - PAD)), Math.min(p.duration || d.end + PAD, Math.max(win[1], d.end + PAD))]);
  }, [d.start, d.end, win, p.duration]);

  const textOf = useCallback((a: number, b: number) =>
    words.filter((w) => (w.start + w.end) / 2 >= a && (w.start + w.end) / 2 <= b).map((w) => w.text).join(" "), [words]);

  // --- pemutar video sumber -------------------------------------------------------------------------
  useEffect(() => {
    const v = src.current;
    if (!v) return;
    const on = () => {
      if (stopAt.current !== null && v.currentTime >= stopAt.current) { v.pause(); stopAt.current = null; }
      setNow(v.currentTime);
    };
    v.addEventListener("timeupdate", on);
    v.addEventListener("seeked", on);
    return () => { v.removeEventListener("timeupdate", on); v.removeEventListener("seeked", on); };
  }, []);
  const seek = (s: number) => { const v = src.current; if (v) { v.currentTime = s; setNow(s); } };
  const play = (a: number, b: number) => {
    const v = src.current;
    if (!v) return;
    v.currentTime = a;
    stopAt.current = b;
    v.play().catch(() => {});
  };

  // --- timeline ---------------------------------------------------------------------------------------
  const draw = useCallback(() => {
    const cv = canvas.current;
    if (!cv) return;
    const dpr = window.devicePixelRatio || 1, Wd = cv.clientWidth, H = cv.clientHeight;
    cv.width = Wd * dpr; cv.height = H * dpr;
    const g = cv.getContext("2d")!;
    g.scale(dpr, dpr);
    const [w0, w1] = win;
    const x = (s: number) => ((s - w0) / (w1 - w0)) * Wd;
    const accent = cssVar("--accent"), muted = cssVar("--muted");
    g.fillStyle = cssVar("--accent-soft");
    g.fillRect(x(d.start), 0, x(d.end) - x(d.start), H);
    if (d.teaserOn) {
      g.fillStyle = cssVar("--info-soft");
      for (const [a, b] of d.teaser) if (b > w0 && a < w1) g.fillRect(x(a), 0, x(b) - x(a), H);
    }
    if (wave?.peaks.length) {
      const bw = Math.max(1, (wave.step / (w1 - w0)) * Wd - 0.6);
      wave.peaks.forEach((v, k) => {
        const s = wave.start + k * wave.step;
        const inside = s >= d.start && s <= d.end;
        const h = Math.max(1, (v / 100) * (H - 14));
        g.globalAlpha = inside ? 0.9 : 0.45;
        g.fillStyle = inside ? accent : muted;
        g.fillRect(x(s), (H - h) / 2, bw, h);
      });
      g.globalAlpha = 1;
    }
    // batas kata (garis kecil di bawah): ke sini garis awal/akhir menempel
    g.fillStyle = muted;
    for (const w of words) if (w.start > w0 && w.start < w1) g.fillRect(x(w.start) - 0.5, H - 4, 1, 4);
    for (const s of [d.start, d.end]) {
      g.fillStyle = accent;
      g.fillRect(x(s) - 1.5, 0, 3, H);
      g.beginPath();
      if (g.roundRect) g.roundRect(x(s) - 6, H / 2 - 14, 12, 28, 4); else g.rect(x(s) - 6, H / 2 - 14, 12, 28);
      g.fill();
    }
    g.fillStyle = cssVar("--info");
    g.fillRect(x(now) - 1, 0, 2, H);
  }, [win, d.start, d.end, d.teaser, d.teaserOn, wave, words, now]);
  useEffect(() => { draw(); }, [draw]);
  useEffect(() => { addEventListener("resize", draw); return () => removeEventListener("resize", draw); }, [draw]);

  const timeAt = (clientX: number) => {
    const r = canvas.current!.getBoundingClientRect();
    return win[0] + ((clientX - r.left) / r.width) * (win[1] - win[0]);
  };
  const pxOf = (s: number) => ((s - win[0]) / (win[1] - win[0])) * canvas.current!.getBoundingClientRect().width;

  const snapEdge = async (edge: "start" | "end", s: number, e: number) => {
    try {
      const r = await api.snap(p.id, s, e, "clip", edge);
      setD((x) => (edge === "start" ? { ...x, start: Math.min(r.start, x.end - MIN_CLIP) } : { ...x, end: Math.max(r.end, x.start + MIN_CLIP) }));
    } catch (err: any) {
      toast(err.message);
    }
  };

  const onDown = (ev: React.PointerEvent<HTMLCanvasElement>) => {
    const mx = ev.clientX - canvas.current!.getBoundingClientRect().left;
    const ds = Math.abs(mx - pxOf(d.start)), de = Math.abs(mx - pxOf(d.end));
    if (Math.min(ds, de) < GRAB) {
      drag.current = ds <= de ? "s" : "e";
      canvas.current!.setPointerCapture(ev.pointerId);
    } else seek(timeAt(ev.clientX));
  };
  const onMove = (ev: React.PointerEvent<HTMLCanvasElement>) => {
    const cv = canvas.current!;
    if (!drag.current) {
      const mx = ev.clientX - cv.getBoundingClientRect().left;
      cv.style.cursor = Math.abs(mx - pxOf(d.start)) < GRAB || Math.abs(mx - pxOf(d.end)) < GRAB ? "ew-resize" : "pointer";
      return;
    }
    const s = Math.min(win[1], Math.max(win[0], timeAt(ev.clientX)));
    setD((x) => (drag.current === "s" ? { ...x, start: Math.min(s, x.end - MIN_CLIP) } : { ...x, end: Math.max(s, x.start + MIN_CLIP) }));
    seek(s);
  };
  const onUp = () => {
    const which = drag.current;
    drag.current = null;
    if (which) snapEdge(which === "s" ? "start" : "end", d.start, d.end);
  };

  const nudge = (k: "start" | "end", by: number) => {
    setD((x) => {
      const v = Math.round((x[k] + by) * 10) / 10;
      if (k === "start" && (v < 0 || x.end - v < MIN_CLIP)) return x;
      if (k === "end" && (v > (p.duration || v) || v - x.start < MIN_CLIP)) return x;
      return { ...x, [k]: v };
    });
    seek(k === "start" ? Math.max(0, d.start + by) : Math.max(d.start, d.end + by - 2));
  };

  // --- teks di sekitar klip ---------------------------------------------------------------------------
  const near = words.filter((w) => w.end >= win[0] && w.start <= win[1]);
  const inTeaser = (w: W) => d.teaserOn && d.teaser.some(([a, b]) => (w.start + w.end) / 2 >= a && (w.start + w.end) / 2 <= b);
  const pickWord = (w: W) => {
    seek(w.start);
    setSel((s) => (!s || s[0] !== s[1] ? [w.i, w.i] : [Math.min(s[0], w.i), Math.max(s[0], w.i)]));
  };
  const selection = (): [number, number] | null => {
    const s = getSelection();
    if (s && !s.isCollapsed) {
      const ids = [...document.querySelectorAll<HTMLElement>(".edtx .w")].filter((el) => s.containsNode(el, true)).map((el) => Number(el.dataset.i));
      if (ids.length) return [Math.min(...ids), Math.max(...ids)];
    }
    return sel;
  };
  const toRange = async () => {
    const r = selection();
    if (!r) return toast(t('Blok atau klik kata awal lalu kata akhir di "Teks di sekitar klip"', 'Select text, or click the first then the last word in "Text around the clip"'));
    const a = words[r[0]].start, b = words[r[1]].end;
    if (b - a < MIN_CLIP) return toast(t(`Teks terlalu pendek untuk klip (minimal ${MIN_CLIP} dtk)`, `Too little text for a clip (at least ${MIN_CLIP} s)`));
    try {
      const x = await api.snap(p.id, a, b, "clip", "both");
      setD((v) => ({ ...v, start: x.start, end: x.end }));
      setSel(null);
      getSelection()?.removeAllRanges();
      toast(`${t("Rentang klip", "Clip range")}: ${fmt1(x.start)} - ${fmt1(x.end)}`);
    } catch (e: any) {
      toast(e.message);
    }
  };
  const toTeaser = async () => {
    const r = selection();
    if (!r) return toast(t("Blok atau klik dulu teks yang mau dijadikan teaser", "First select or click the text to use as a teaser"));
    try {
      const x = await api.snap(p.id, words[r[0]].start, words[r[1]].end, "teaser", "both");
      if (x.end > d.start + 0.05 && x.start < d.end - 0.05)
        return toast(t("Teaser tidak boleh dari dalam klip: kalimatnya akan terdengar dua kali", "A teaser cannot come from inside the clip: it would be heard twice"));
      if (d.teaser.some(([a, b]) => x.start < b - 0.05 && a < x.end - 0.05))
        return toast(t("Potongan ini bertumpuk dengan potongan teaser lain", "This piece overlaps another teaser piece"));
      setD((v) => ({ ...v, teaser: [...v.teaser, [x.start, x.end]], teaserOn: true }));
      setSel(null);
      getSelection()?.removeAllRanges();
      toast(t("Potongan teaser ditambahkan", "Teaser piece added"));
    } catch (e: any) {
      toast(e.message);
    }
  };

  // --- simpan -------------------------------------------------------------------------------------------
  const save = async (render: boolean) => {
    setBusy(true);
    try {
      await api.editClip(p.id, clip.id, patchOf(d));
      setSaved(d);
      reload();
      if (render) {
        addJob(await api.render(p.id, [clip.id]));
        toast(clip.render ? t(`${clip.id} disimpan, render ulang masuk antrian (jadi versi baru)`, `${clip.id} saved, re-render queued (becomes a new version)`)
          : t(`${clip.id} disimpan dan masuk antrian render`, `${clip.id} saved and queued for rendering`));
        go(back);
      } else toast(`${clip.id} ${t("disimpan", "saved")}`);
      return true;
    } catch (e: any) {
      toast(e.message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const askAi = async () => {
    if (dirty && !(await save(false))) return;
    try {
      addJob(await api.rehook(p.id, clip.id));
      awaitingAi.current = true;
      toast(t("AI mencari teaser lain; hasilnya muncul di sini", "AI is looking for another teaser; the result appears here"));
    } catch (e: any) {
      toast(e.message);
    }
  };
  const leave = () => {
    if (dirty && !confirm(t("Perubahan belum disimpan. Tinggalkan editor?", "Your changes are not saved. Leave the editor?"))) return;
    go(back);
  };

  const durPill = dur < 30 || dur > 90
    ? <span className="pill warn">{Math.round(dur)} {t("dtk, di luar 30-90", "s, outside 30-90")}</span>
    : <span className="pill ok">{Math.round(dur)} {t("dtk", "s")}</span>;
  const locked = Boolean(aiJob || renderJob);
  const r = clip.render;
  const parts = r?.parts ?? [];

  return (
    <>
      <div className="row between" style={{ marginBottom: 12 }}>
        <button className="btn sm ghost" onClick={leave} style={{ marginLeft: -10 }}>
          &larr; {from === "hasil" ? t("Kembali ke hasil", "Back to results") : t("Kembali ke review", "Back to review")}
        </button>
        <b>{t("Ubah", "Edit")} {clip.id}</b>
      </div>
      {renderJob ? <div className="note warn" style={{ marginBottom: 12 }}>{t("Klip ini sedang dirender. Tunggu selesai sebelum menyimpan perubahan.", "This clip is being rendered. Wait until it finishes before saving changes.")}</div> : null}
      <div className="ed">
        <div>
          <div className="vert">
            {r ? <video controls preload="metadata" playsInline src={`${r.url}?v=${Math.round(r.updated)}`} />
              : <span className="small" style={{ padding: 16 }}>{t("Belum dirender", "Not rendered yet")}</span>}
          </div>
          <div className="hint" style={{ textAlign: "center" }}>
            {r ? t(`Hasil render yang dipakai (${clip.id}.mp4${r.version ? `, v${r.version}` : ""})`, `Rendered clip in use (${clip.id}.mp4${r.version ? `, v${r.version}` : ""})`)
              : t("Pratinjau muncul setelah dirender", "A preview appears after rendering")}
          </div>
        </div>
        <div style={{ minWidth: 0 }}>
          <div className="card">
            <div className="grid2" style={{ gap: 10 }}>
              <div className="field">
                <label className="f" htmlFor="ed-hook">{t("Teks judul di video", "On-screen title")}</label>
                <input id="ed-hook" type="text" value={d.hook} onChange={(e) => setD({ ...d, hook: e.target.value })} />
                <div className="hint">{t("Tulisan besar setelah teaser.", "The big text after the teaser.")}</div>
              </div>
              <div className="field">
                <label className="f" htmlFor="ed-title">{t("Judul postingan", "Post title")}</label>
                <input id="ed-title" type="text" value={d.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
                <div className="hint">{t("Untuk TikTok/Reels/Shorts, tidak tampil di video.", "For TikTok/Reels/Shorts, not shown in the video.")}</div>
              </div>
            </div>
            {p.source_exists ? (
              <>
                <video ref={src} className="player" controls preload="metadata" playsInline src={`${api.sourceUrl(p)}#t=${clip.start}`} />
                <div className="row between" style={{ margin: "12px 0 6px" }}><b>{t("Rentang klip", "Clip range")}</b>{durPill}</div>
                <div className="tlwrap">
                  <canvas ref={canvas} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
                    aria-label={t("Timeline gelombang suara", "Waveform timeline")} />
                </div>
                <div className="tlx">
                  <span>{fmt(win[0])}</span>
                  <span className="small" style={{ textAlign: "center" }}>{t("tarik garis ungu untuk memotong (menempel ke batas kata), klik untuk melompat", "drag the purple lines to trim (they snap to word edges), click to jump")}</span>
                  <span>{fmt(win[1])}</span>
                </div>
                <div className="trimrow">
                  <div className="g">{t("Awal", "Start")}
                    <button className="btn sm" onClick={() => nudge("start", -0.5)} aria-label={t("Awal mundur 0,5 detik", "Start 0.5 s earlier")}>-0,5</button>
                    <b>{fmt1(d.start)}</b>
                    <button className="btn sm" onClick={() => nudge("start", 0.5)} aria-label={t("Awal maju 0,5 detik", "Start 0.5 s later")}>+0,5</button>
                  </div>
                  <div className="g">{t("Akhir", "End")}
                    <button className="btn sm" onClick={() => nudge("end", -0.5)} aria-label={t("Akhir mundur 0,5 detik", "End 0.5 s earlier")}>-0,5</button>
                    <b>{fmt1(d.end)}</b>
                    <button className="btn sm" onClick={() => nudge("end", 0.5)} aria-label={t("Akhir maju 0,5 detik", "End 0.5 s later")}>+0,5</button>
                  </div>
                  <button className="btn sm" onClick={() => play(d.start, d.end)}><Icon name="play" size={14} />{t("Putar rentang", "Play range")}</button>
                </div>
              </>
            ) : (
              <div className="note warn">{t("Video sumber proyek ini sudah dihapus: rentang dan teaser tidak bisa diubah, hanya teks.", "This project's source video has been deleted: the range and teaser cannot be changed, only the text.")}</div>
            )}
          </div>

          {p.source_exists ? (
            <div className="card">
              <div className="row between"><h3 style={{ margin: 0 }}>{t("Teks di sekitar klip", "Text around the clip")}</h3>
                <span className="small muted">{t("Blok teks (atau klik kata awal lalu kata akhir), lalu pilih:", "Select text (or click the first then the last word), then choose:")}</span></div>
              <div className="row" style={{ margin: "8px 0" }}>
                <button className="btn sm" onClick={toRange}>{t("Jadikan rentang klip", "Use as clip range")}</button>
                <button className="btn sm" onClick={toTeaser}>{t("Tambah sebagai potongan teaser", "Add as a teaser piece")}</button>
                {sel ? <button className="btn sm ghost" onClick={() => setSel(null)}>{t("Batal pilih", "Clear selection")}</button> : null}
              </div>
              <div className="edtx">
                {tr ? near.map((w) => (
                  <span key={w.i}>
                    <span data-i={w.i} onClick={() => pickWord(w)}
                      className={clsx("w", sel && w.i >= sel[0] && w.i <= sel[1] && "sel", inTeaser(w) ? "tz" : (w.end < d.start || w.start > d.end) && "out")}>{w.text}</span>{" "}
                  </span>
                )) : <span className="muted">{t("Memuat transkrip...", "Loading the transcript...")}</span>}
              </div>
              <div className="hint">{t("Abu-abu = di luar klip, biru = teaser. Kata yang dibetulkan di Transkrip ikut tampil di sini.", "Grey = outside the clip, blue = teaser. Words corrected in Transcript show here too.")}</div>
            </div>
          ) : null}

          <div className="card">
            <div className="row between">
              <h3 style={{ margin: 0 }}>{t("Teaser pembuka", "Opening teaser")}</h3>
              <label className="row small">
                <span className="sw"><input type="checkbox" checked={d.teaserOn} disabled={!p.source_exists} onChange={(e) => setD({ ...d, teaserOn: e.target.checked })} /><i /></span>
                {t("Pakai teaser", "Use a teaser")}
              </label>
            </div>
            <p className="small muted" style={{ margin: "6px 0 10px" }}>
              {t("Potongan diambil dari luar klip supaya tidak ada kalimat yang terdengar dua kali. Diputar berurutan, lalu kilatan putih dan judul.",
                "Pieces come from outside the clip so nothing is heard twice. They play in order, then a white flash and the title.")}
            </p>
            {!d.teaserOn ? <p className="small muted">{t("Klip langsung mulai dari judul.", "The clip starts straight with the title.")}</p>
              : d.teaser.length ? d.teaser.map(([a, b], k) => (
                <div className="piece" key={`${a}-${b}`}>
                  <button className="btn sm" onClick={() => play(a, b)} disabled={!p.source_exists} aria-label={t("Putar potongan", "Play piece")}><Icon name="play" size={14} /></button>
                  <div className="txt"><b>{fmt1(a)} - {fmt1(b)}</b> ({secs(b - a)})<br />"{textOf(a, b) || "..."}"</div>
                  <button className="btn sm ghost" onClick={() => setD({ ...d, teaser: d.teaser.filter((_, i) => i !== k) })} aria-label={t("Hapus potongan", "Remove piece")}><Icon name="x" size={14} /></button>
                </div>
              )) : <p className="small muted">{t("Belum ada potongan.", "No pieces yet.")}</p>}
            <div className="row" style={{ marginTop: 6 }}>
              <button className="btn sm" onClick={askAi} disabled={locked || busy || !p.source_exists}>
                {aiJob ? t("AI sedang mencari...", "AI is searching...") : t("Minta AI cari teaser lain", "Ask AI for another teaser")}
              </button>
            </div>
            {clip.hook_note ? <div className="hint">{clip.hook_note}</div> : null}
          </div>

          <div className="card">
            <h3 style={{ margin: 0 }}>{t("Kamera per bagian", "Camera per section")}</h3>
            <p className="small muted" style={{ margin: "6px 0 4px" }}>
              {t("Bagian dari render terakhir. Otomatis = app yang memilih (seperti sebelumnya). Pilihan dipakai saat render ulang.",
                "Sections from the last render. Automatic = the app chooses (as before). Your choice is used when you re-render.")}
            </p>
            {parts.length ? parts.map((pt, k) => (
              <div className="setrow" key={`${pt.kind}-${pt.start}`}>
                <div className="row" style={{ alignItems: "flex-start", flexWrap: "nowrap", minWidth: 0 }}>
                  <button className="btn sm" onClick={() => play(pt.start, pt.end)} disabled={!p.source_exists} aria-label={t("Putar bagian", "Play section")}><Icon name="play" size={14} /></button>
                  <div style={{ minWidth: 0 }}>
                    <b>{pt.kind === "teaser" ? t("Teaser", "Teaser") : t("Klip utama", "Main clip")} {fmt1(pt.start)} - {fmt1(pt.end)}</b>
                    <div className="hint" style={{ marginTop: 2 }}>
                      {t("Render terakhir", "Last render")}: {camLabel(pt.mode)}{pt.choice && pt.choice !== "auto" ? t(" (dipilih)", " (chosen)") : ""}
                      {getLang() === "id" && pt.note ? ` - ${pt.note}` : ""}
                    </div>
                  </div>
                </div>
                <div className="ctl">
                  <select value={d.cams[k]?.mode ?? "auto"} disabled={!p.source_exists}
                    aria-label={t(`Kamera bagian ${k + 1}`, `Camera for section ${k + 1}`)}
                    onChange={(e) => setD({ ...d, cams: d.cams.map((x, i) => (i === k ? { ...x, mode: e.target.value as CameraMode } : x)) })}>
                    {CAM_MODES.map((m) => <option key={m} value={m}>{camLabel(m)}{m === pt.mode ? t(" (dipakai sekarang)", " (in use now)") : ""}</option>)}
                  </select>
                </div>
              </div>
            )) : <p className="small muted">{t("Bagian kamera muncul setelah klip dirender.", "Camera sections appear once the clip is rendered.")}</p>}
            {parts.length > 0 && (d.start !== clip.start || d.end !== clip.end || JSON.stringify(d.teaserOn ? d.teaser : []) !== JSON.stringify(clip.teaser)) ? (
              <div className="hint">{t("Rentang atau teaser diubah: bagian di atas masih dari render terakhir. Pilihan dicocokkan menurut waktu; bagian baru memakai Otomatis.",
                "The range or teaser has changed: the sections above are still from the last render. Choices are matched by time; new sections use Automatic.")}</div>
            ) : null}
          </div>

          <div className="card">
            <h3 style={{ margin: 0 }}>{t("Musik latar", "Background music")}</h3>
            <p className="small muted" style={{ margin: "6px 0 8px" }}>
              {t("Otomatis = lagu berikutnya dari pustaka (bergiliran antar-klip). Tambah musik = pilih file musik (MP3, WAV, M4A, dll.) dari laptop; Cari di internet = lagu bebas pakai (CC0 / CC BY) dari Openverse. Lagunya masuk pustaka dan langsung dipilih untuk klip ini. Volume dan pengaturan lain ada di Pengaturan > Musik.",
                "Automatic = the next track from the library (rotating between clips). Add music = choose a music file (MP3, WAV, M4A, etc.) from this laptop; Find online = free-to-use tracks (CC0 / CC BY) from Openverse. The track joins the library and is chosen for this clip. Volume and other options are in Settings > Music.")}
            </p>
            <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
              <select style={{ flex: "1 1 220px", minWidth: 0 }} value={d.music} onChange={(e) => setD({ ...d, music: e.target.value })} aria-label={t("Musik latar klip ini", "Background music for this clip")}>
                <option value="">{lib?.auto?.[clip.id]
                  ? t(`Otomatis: ${lib.auto[clip.id]!.name}`, `Automatic: ${lib.auto[clip.id]!.name}`)
                  : t("Otomatis (musik latar mati di Pengaturan)", "Automatic (background music is off in Settings)")}</option>
                <option value="none">{t("Tanpa musik", "No music")}</option>
                {(lib?.tracks ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                {d.music && d.music !== "none" && lib && !lib.tracks.some((x) => x.id === d.music)
                  ? <option value={d.music}>{t("(lagu sudah dihapus)", "(track was deleted)")}</option> : null}
              </select>
              {(() => {
                const id = d.music === "none" ? "" : d.music || lib?.auto?.[clip.id]?.id || "";
                return id ? <button className="btn sm ghost" onClick={() => player.toggle(id)}>{player.playing === id ? t("Berhenti", "Stop") : t("Dengar", "Listen")}</button> : null;
              })()}
              <button className="btn sm" disabled={addingMusic} onClick={addMusic} style={{ whiteSpace: "nowrap" }}>
                {addingMusic ? t("Membuka...", "Opening...") : t("Tambah musik...", "Add music...")}</button>
              <button className="btn sm" onClick={() => setSearchingMusic(true)} style={{ whiteSpace: "nowrap" }}>{t("Cari di internet...", "Find online...")}</button>
            </div>
            {searchingMusic ? <MusicSearch project={p.id} onClose={() => setSearchingMusic(false)} onAdded={(r, track) => {
              setLib(r); setD((x) => ({ ...x, music: track.id })); setSearchingMusic(false);
            }} /> : null}
          </div>

          <div className="card">
            <div className="field">
              <label className="f" htmlFor="ed-cap">{t("Caption", "Caption")}</label>
              <textarea id="ed-cap" className="plain" value={d.caption} onChange={(e) => setD({ ...d, caption: e.target.value })} style={{ minHeight: 90 }} />
            </div>
            <div className="field" style={{ marginBottom: 0 }}>
              <label className="f" htmlFor="ed-tags">{t("Hashtag", "Hashtags")}</label>
              <input id="ed-tags" type="text" value={d.hashtags} onChange={(e) => setD({ ...d, hashtags: e.target.value })} />
            </div>
          </div>
        </div>
      </div>
      <div className="sticky">
        <div className="card">
          <span className="small muted">{dirty ? t("Perubahan belum disimpan.", "Changes not saved yet.") : t("Tidak ada perubahan.", "No changes.")}</span>
          <div className="row">
            <button className="btn" onClick={() => save(false)} disabled={busy || locked || !dirty}>{t("Simpan", "Save")}</button>
            <button className="btn pri" onClick={() => save(true)} disabled={busy || locked || !p.source_exists}>
              {r ? t("Simpan & render ulang", "Save & re-render") : t("Simpan & render", "Save & render")}
            </button>
          </div>
        </div>
      </div>
    </>
  );
}
