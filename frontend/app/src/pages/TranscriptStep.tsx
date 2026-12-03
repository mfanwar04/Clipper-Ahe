import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { Later } from "../components/Modal";
import { useApp } from "../state";
import { clsx, fmt, useLoad } from "../util";
import type { StepProps } from "./Project";

export function TranscriptStep({ p, jobs }: StepProps) {
  const { go, addJob, toast } = useApp();
  const { data: t, error } = useLoad(() => (p.has_transcript ? api.transcript(p.id) : Promise.resolve(null)), [p.id, p.has_transcript]);
  const video = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [cur, setCur] = useState(-1);
  const [q, setQ] = useState("");
  const running = jobs.find((j) => j.kind === "transcribe" || j.kind === "import");

  const segs = t?.segments ?? [];
  const words = useMemo(() => segs.reduce((n, s) => n + s.words.length, 0), [segs]);
  const hits = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return needle ? new Set(segs.flatMap((s, i) => (s.text.toLowerCase().includes(needle) ? [i] : []))) : null;
  }, [q, segs]);

  // sorot kalimat yang sedang diputar
  useEffect(() => {
    const v = video.current;
    if (!v || !segs.length) return;
    const on = () => {
      const now = v.currentTime;
      let lo = 0, hi = segs.length - 1;
      while (lo < hi) { const m = (lo + hi + 1) >> 1; if (segs[m].start <= now) lo = m; else hi = m - 1; }
      const i = segs[lo] && now < segs[lo].end + 0.3 && now >= segs[lo].start ? lo : -1;
      setCur((prev) => {
        if (i !== prev && i >= 0 && !v.paused) {
          const el = box.current?.querySelector<HTMLElement>(`[data-i="${i}"]`);
          if (el && box.current) box.current.scrollTo({ top: el.offsetTop - box.current.offsetTop - 120, behavior: "smooth" });
        }
        return i;
      });
    };
    v.addEventListener("timeupdate", on);
    return () => v.removeEventListener("timeupdate", on);
  }, [segs]);

  const seek = (s: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = s;
    v.play().catch(() => {});
  };

  const transcribe = () => api.transcribe(p.id).then((j) => { addJob(j); toast("Transkripsi masuk antrian"); }).catch((e) => toast(e.message));

  if (!p.has_transcript)
    return (
      <div className="card">
        <h2>Belum ada transkrip</h2>
        {running ? (
          <p className="muted">Sedang diproses di antrian: {running.title}. Halaman ini terisi sendiri setelah selesai.</p>
        ) : p.source_exists ? (
          <>
            <p className="muted">Transkrip dibuat di laptop ini (Whisper). Video 50 menit sekitar 6 menit dengan GPU.</p>
            <button className="btn pri" onClick={transcribe}>Transkripsi sekarang</button>
          </>
        ) : <p className="muted">Video sumber proyek ini sudah dihapus, jadi transkrip tidak bisa dibuat.</p>}
      </div>
    );

  return (
    <>
      <div className="grid2">
        <div>
          {p.source_exists ? <video ref={video} className="player" controls preload="metadata" src={api.sourceUrl(p)} /> :
            <div className="note">Video sumber sudah dihapus; transkrip tetap bisa dibaca.</div>}
          <div className="card" style={{ marginTop: 16 }}>
            <div className="row between"><h3 style={{ margin: 0 }}>Koreksi transkrip</h3><Later what="Kiriman A langkah d: klik kata untuk membetulkan, cari & ganti, koreksi dibantu AI dengan persetujuan" /></div>
            <p className="small muted" style={{ margin: "6px 0 0" }}>
              Membetulkan kata (mis. salah dengar nama) menyusul. Saat ini kamus koreksi di Pengaturan sudah otomatis dipakai
              untuk subtitle dan judul.
            </p>
          </div>
        </div>
        <div className="card">
          <div className="row between" style={{ marginBottom: 8 }}>
            <h2 style={{ margin: 0 }}>Transkrip</h2>
            <span className="pill">{segs.length} kalimat, {words} kata</span>
          </div>
          <input type="text" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Cari kata di transkrip" aria-label="Cari kata" />
          <p className="muted small">{hits ? `${hits.size} kalimat cocok. ` : ""}Klik waktu untuk memutar. Kalimat yang sedang diputar disorot.</p>
          {error ? <div className="note warn">{error}</div> : null}
          <div className="tx" ref={box}>
            {segs.map((s, i) => (hits && !hits.has(i) ? null : (
              <div key={i} data-i={i} className={clsx("seg", i === cur && "cur")}>
                <button className="tm" onClick={() => seek(s.start)}>{fmt(s.start)}</button>
                <div>{s.text}</div>
              </div>
            )))}
          </div>
        </div>
      </div>
      <div className="sticky">
        <div className="card">
          <span className="small muted">Transkrip menjadi dasar pemilihan klip, subtitle, dan teaser.</span>
          <button className="btn pri" onClick={() => go(`/proyek/${p.id}/pilih`)}>Lanjut pilih klip &rarr;</button>
        </div>
      </div>
    </>
  );
}
