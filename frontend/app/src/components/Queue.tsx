// Panel antrian: satu pekerjaan berjalan, sisanya menunggu. Progres standar: persen | berjalan | sisa | selesai.
import { useEffect, useState } from "react";
import { api, Job } from "../api";
import { isActive, useApp } from "../state";
import { clsx, fmt } from "../util";

const HIDE_DONE_AFTER = 60; // detik: pekerjaan selesai tetap tampil sebentar

function line(j: Job): string {
  if (j.status === "running") {
    const pct = j.progress == null ? "" : `${j.approx ? "~" : ""}${(j.progress * 100).toFixed(1)}%`;
    const parts = [pct, `berjalan ${fmt(j.elapsed)}`];
    if (j.remaining != null) parts.push(`sisa ~${fmt(j.remaining)}`, `selesai ~${j.finish_at}`);
    else parts.push("menghitung sisa waktu...");
    return parts.filter(Boolean).join(" | ");
  }
  if (j.status === "queued") return "menunggu giliran";
  if (j.status === "done") return j.text || "selesai";
  if (j.status === "cancelled") return "dibatalkan";
  if (j.status === "interrupted") return "terputus (app ditutup atau laptop mati)";
  return `berhenti di ${((j.progress ?? 0) * 100).toFixed(1)}%`;
}

export function Queue() {
  const { jobs, go, refreshJobs, toast } = useApp();
  const [open, setOpen] = useState(window.innerWidth > 760);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const now = Date.now() / 1000;
  const shown = jobs.filter((j) => !hidden.has(j.id) &&
    (isActive(j) || ((j.status === "failed" || j.status === "interrupted") && now - (j.finished ?? now) < 86400) ||
      now - (j.finished ?? now) < HIDE_DONE_AFTER));
  useEffect(() => {
    document.body.classList.toggle("hasq", shown.length > 0); // di layar sempit panel ada di atas: beri ruang
  }, [shown.length]);
  if (!shown.length) return null;

  const run = shown.find((j) => j.status === "running");
  const wait = shown.filter((j) => j.status === "queued").length;
  const fail = shown.filter((j) => j.status === "failed" || j.status === "interrupted").length;
  const sum = [run && "1 jalan", wait && `${wait} menunggu`, fail && `${fail} gagal`].filter(Boolean).join(", ") ||
    (shown.every((j) => j.status === "cancelled") ? "dibatalkan" : "selesai");
  const act = (p: Promise<unknown>, msg: string) => p.then(() => { toast(msg); refreshJobs(); }).catch((e) => toast(e.message));
  const first = run ?? shown.find((j) => j.status === "failed" || j.status === "interrupted");

  return (
    <div className="queue" aria-live="polite">
      <div className="card">
        <button className="head" onClick={() => setOpen(!open)}>
          <b>Antrian <span className={clsx("pill", fail ? "warn" : "info")}>{sum}</span></b>
          <span className="muted small">{open ? "ciutkan" : "buka"}</span>
        </button>
        {open ? (
          <>
            {shown.map((j) => {
              const bad = j.status === "failed" || j.status === "interrupted";
              return (
                <div className="qitem" key={j.id}>
                  <div className="lbl">
                    <span>{j.title}</span>
                    {isActive(j) ? (
                      <button className="x" title="Batalkan" onClick={() => act(api.cancelJob(j.id), `Membatalkan: ${j.title}`)}>&times;</button>
                    ) : j.status === "done" ? <span className="pill ok">ok</span> : bad ? <span className="pill warn">gagal</span> : null}
                  </div>
                  <div className={clsx("prog", bad && "fail")}><i style={{ width: `${Math.min(100, (j.progress ?? 0) * 100)}%` }} /></div>
                  {j.status === "running" && j.step ? <div className="eta">{j.step}</div> : null}
                  <div className="eta">{line(j)}</div>
                  {j.status === "cancelled" ? (
                    <button className="btn sm" style={{ marginTop: 6 }} onClick={() => act(api.retryJob(j.id), "Dijalankan lagi")}>Jalankan lagi</button>
                  ) : null}
                  {bad ? (
                    <>
                      <div className="qerr">{j.error}</div>
                      <div className="row" style={{ marginTop: 6, gap: 6 }}>
                        <button className="btn sm" onClick={() => act(api.retryJob(j.id), "Dicoba lagi")}>Coba lagi</button>
                        <button className="btn sm ghost" onClick={() => setHidden(new Set(hidden).add(j.id))}>Tutup</button>
                      </div>
                    </>
                  ) : null}
                  {j.status === "done" && j.project_id && (j.kind === "import" || j.kind === "transcribe") ? (
                    <button className="btn sm" style={{ marginTop: 6 }} onClick={() => go(`/proyek/${j.project_id}/pilih`)}>Buka proyek</button>
                  ) : null}
                </div>
              );
            })}
            <div className="hint">Satu per satu. Jendela app boleh ditutup selama jendela server tetap terbuka. Bila laptop mati, pekerjaan yang terputus bisa dicoba lagi.</div>
          </>
        ) : first ? (
          <div className="eta">{first.title}: {first.status === "running" ? line(first) : "gagal - buka untuk detail"}</div>
        ) : null}
      </div>
    </div>
  );
}
