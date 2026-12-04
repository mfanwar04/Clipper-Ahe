// Panel antrian: satu pekerjaan berjalan, sisanya menunggu. Progres standar: persen | berjalan | sisa | selesai.
import { useEffect, useState } from "react";
import { api, Job } from "../api";
import { dec, jobText, t } from "../i18n";
import { isActive, useApp } from "../state";
import { openReport } from "./Report";
import { clsx, fmt, useLoad } from "../util";

const HIDE_DONE_AFTER = 60; // detik: pekerjaan selesai tetap tampil sebentar
const NARROW = "(max-width: 760px)"; // sama dengan batas layar sempit di styles.css
const LONG_ERROR = 140; // huruf: pesan error lebih panjang dipotong ("selengkapnya")

const pct = (p: number | null) => `${dec((p ?? 0) * 100)}%`;

export function line(j: Job): string {
  if (j.status === "running") {
    const parts = [j.progress == null ? "" : `${j.approx ? "~" : ""}${pct(j.progress)}`, `${t("berjalan", "elapsed")} ${fmt(j.elapsed)}`];
    if (j.remaining != null) parts.push(`${t("sisa", "left")} ~${fmt(j.remaining)}`, `${t("selesai", "done at")} ~${j.finish_at}`);
    else parts.push(t("menghitung sisa waktu...", "working out time left..."));
    return parts.filter(Boolean).join(" | ");
  }
  if (j.status === "queued") return t("menunggu giliran", "waiting in line");
  if (j.status === "done") return j.elapsed != null ? `${t("selesai dalam", "finished in")} ${fmt(j.elapsed)}` : t("selesai", "done");
  if (j.status === "cancelled") return t("dibatalkan", "cancelled");
  if (j.status === "interrupted") return t("terputus (app ditutup atau laptop mati)", "interrupted (app closed or laptop shut down)");
  return `${t("berhenti di", "stopped at")} ${pct(j.progress)}`;
}

export function Queue() {
  const { jobs, go, refreshJobs, toast } = useApp();
  const [open, setOpen] = useState(!window.matchMedia(NARROW).matches);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [fullError, setFullError] = useState<Set<string>>(new Set());
  const appWindow = useLoad(() => api.health().then((h) => h.window).catch(() => false), []).data;
  useEffect(() => {
    // jendela dikecilkan: panel diciutkan agar tidak menutupi halaman (issue #80); dilebarkan: dibuka lagi
    const mq = window.matchMedia(NARROW);
    const onChange = () => setOpen(!mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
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
  const sum = [run && t("1 jalan", "1 running"), wait && `${wait} ${t("menunggu", "waiting")}`, fail && `${fail} ${t("gagal", "failed")}`].filter(Boolean).join(", ") ||
    (shown.every((j) => j.status === "cancelled") ? t("dibatalkan", "cancelled") : t("selesai", "done"));
  const act = (p: Promise<unknown>, msg: string) => p.then(() => { toast(msg); refreshJobs(); }).catch((e) => toast(e.message));
  const first = run ?? shown.find((j) => j.status === "failed" || j.status === "interrupted");

  return (
    <div className="queue" aria-live="polite">
      <div className="card">
        <button className="head" onClick={() => setOpen(!open)}>
          <b>{t("Antrian", "Queue")} <span className={clsx("pill", fail ? "warn" : "info")}>{sum}</span></b>
          <span className="muted small">{open ? t("ciutkan", "collapse") : t("buka", "expand")}</span>
        </button>
        {open ? (
          <>
            {shown.map((j) => {
              const bad = j.status === "failed" || j.status === "interrupted";
              const title = jobText(j.title);
              return (
                <div className="qitem" key={j.id}>
                  <div className="lbl">
                    <span>{title}</span>
                    {isActive(j) ? (
                      <button className="x" title={t("Batalkan", "Cancel")} onClick={() => act(api.cancelJob(j.id), `${t("Membatalkan", "Cancelling")}: ${title}`)}>&times;</button>
                    ) : j.status === "done" ? <span className="pill ok">ok</span> : bad ? <span className="pill warn">{t("gagal", "failed")}</span> : null}
                  </div>
                  <div className={clsx("prog", bad && "fail")}><i style={{ width: `${Math.min(100, (j.progress ?? 0) * 100)}%` }} /></div>
                  {j.status === "running" && j.step ? <div className="eta">{jobText(j.step)}</div> : null}
                  <div className="eta">{line(j)}</div>
                  {j.status === "cancelled" ? (
                    <button className="btn sm" style={{ marginTop: 6 }} onClick={() => act(api.retryJob(j.id), t("Dijalankan lagi", "Started again"))}>{t("Jalankan lagi", "Run again")}</button>
                  ) : null}
                  {bad ? (
                    <>
                      <ErrorText text={jobText(j.error)} full={fullError.has(j.id)}
                        toggle={() => { const s = new Set(fullError); if (!s.delete(j.id)) s.add(j.id); setFullError(s); }} />
                      <div className="row" style={{ marginTop: 6, gap: 6 }}>
                        <button className="btn sm" onClick={() => act(api.retryJob(j.id), t("Dicoba lagi", "Retrying"))}>{t("Coba lagi", "Try again")}</button>
                        <button className="btn sm ghost" onClick={() => openReport({ jobId: j.id })}>{t("Laporkan", "Report")}</button>
                        <button className="btn sm ghost" onClick={() => setHidden(new Set(hidden).add(j.id))}>{t("Tutup", "Close")}</button>
                      </div>
                    </>
                  ) : null}
                  {j.status === "done" && j.project_id && (j.kind === "import" || j.kind === "transcribe") ? (
                    <button className="btn sm" style={{ marginTop: 6 }} onClick={() => go(`/proyek/${j.project_id}/pilih`)}>{t("Buka proyek", "Open project")}</button>
                  ) : null}
                </div>
              );
            })}
            <div className="hint">{appWindow ? t(
              "Satu per satu. Menutup jendela saat masih bekerja: Anda ditanya apakah dilanjutkan di latar. Bila laptop mati, pekerjaan yang terputus bisa dicoba lagi.",
              "One at a time. Closing the window while work is running asks whether to carry on in the background. If the laptop shuts down, interrupted jobs can be tried again.") : t(
              "Satu per satu. Jendela app boleh ditutup selama jendela server tetap terbuka. Bila laptop mati, pekerjaan yang terputus bisa dicoba lagi.",
              "One at a time. You can close the app window as long as the server window stays open. If the laptop shuts down, interrupted jobs can be tried again.")}</div>
          </>
        ) : first ? (
          <div className="eta">{jobText(first.title)}: {first.status === "running" ? line(first) : t("gagal - buka untuk detail", "failed - expand for details")}</div>
        ) : null}
      </div>
    </div>
  );
}

function ErrorText({ text, full, toggle }: { text: string; full: boolean; toggle: () => void }) {
  if (text.length <= LONG_ERROR) return <div className="qerr">{text}</div>;
  return (
    <div className="qerr">
      <div className={clsx(!full && "cut")}>{text}</div>
      <button className="qmore" onClick={toggle}>{full ? t("lebih sedikit", "show less") : t("selengkapnya", "show more")}</button>
    </div>
  );
}
