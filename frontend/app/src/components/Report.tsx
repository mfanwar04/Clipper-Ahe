// Laporkan masalah (issue #31): satu file zip kecil (log + info klip, tanpa video dan kunci API) untuk
// dikirim ke pemilik app (WhatsApp) atau dilampirkan ke laporan bug di GitHub.
import { useEffect, useState } from "react";
import { api, ProjectSummary, ReportInfo } from "../api";
import { jobText, t } from "../i18n";
import { useApp } from "../state";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

interface Opts { jobId?: string; projectId?: string; text?: string }

const EVENT = "clipper-report";

/** Buka jendela laporan dari mana saja (kaki sidebar, pekerjaan antrian yang gagal). */
export function openReport(opts: Opts = {}) {
  dispatchEvent(new CustomEvent<Opts>(EVENT, { detail: opts }));
}

const kb = (n: number) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

/** Dipasang sekali di Shell; mendengarkan openReport(). */
export function ReportHost() {
  const [opts, setOpts] = useState<Opts | null>(null);
  useEffect(() => {
    const on = (e: Event) => setOpts((e as CustomEvent<Opts>).detail);
    addEventListener(EVENT, on);
    return () => removeEventListener(EVENT, on);
  }, []);
  return opts ? <ReportDialog opts={opts} onClose={() => setOpts(null)} /> : null;
}

function ReportDialog({ opts, onClose }: { opts: Opts; onClose: () => void }) {
  const { path, jobs, toast } = useApp();
  const here = path.match(/^\/proyek\/([^/]+)/)?.[1];
  const job = opts.jobId ? jobs.find((j) => j.id === opts.jobId) : undefined;
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [pid, setPid] = useState(opts.projectId ?? job?.project_id ?? (here ? decodeURIComponent(here) : ""));
  const [text, setText] = useState(opts.text ?? "");
  const [withTranscript, setWithTranscript] = useState(false);
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<ReportInfo | null>(null);

  useEffect(() => { api.projects().then(setProjects).catch(() => setProjects([])); }, []);

  const make = () => {
    setBusy(true);
    api.makeReport({ description: text, project_id: pid, job_id: opts.jobId ?? "", include_transcript: !!pid && withTranscript })
      .then((r) => { setMade(r); api.revealReport(r.name).catch(() => null); })
      .catch((e) => toast(e.message))
      .finally(() => setBusy(false));
  };

  if (made) {
    return (
      <Modal title={t("File laporan sudah dibuat", "Report file created")} onClose={onClose}>
        <p style={{ marginTop: 0 }}>
          <Icon name="check" size={15} /> <b>{made.name}</b> <span className="muted">({kb(made.size)}, {made.files.length} {t("file", "files")})</span>
        </p>
        <p className="small">{t(
          "Folder laporan sudah dibuka dengan file ini terpilih. Kirim file zip itu ke pemilik app (mis. lewat WhatsApp), atau lampirkan ke laporan bug di GitHub dengan menyeretnya ke kotak teks.",
          "The report folder is open with this file selected. Send the zip file to the app owner (e.g. on WhatsApp), or attach it to a bug report on GitHub by dragging it into the text box.")}</p>
        <div className="note warn" style={{ marginBottom: 12 }}>{t(
          "Laporan di GitHub bisa dilihat siapa saja. Zip ini tanpa video dan tanpa kunci API" + (withTranscript && pid ? ", tetapi berisi transkrip video." : "."),
          "Reports on GitHub are public. This zip has no videos and no API keys" + (withTranscript && pid ? ", but it does contain the video transcript." : "."))}</div>
        <details className="small" style={{ marginBottom: 12 }}>
          <summary>{t("Isi zip", "What's in the zip")}</summary>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{made.files.map((f) => <li key={f}><code>{f}</code></li>)}</ul>
        </details>
        <div className="row" style={{ gap: 8 }}>
          <button className="btn pri" onClick={() => api.revealReport(made.name).catch((e) => toast(e.message))}><Icon name="folder" size={15} />{t("Buka folder", "Open folder")}</button>
          <a className="btn" href={api.reportUrl(made.name)} download={made.name}><Icon name="dl" size={15} />{t("Unduh", "Download")}</a>
          <button className="btn" onClick={() => api.openGithubReport().catch((e) => toast(e.message))}><Icon name="link" size={15} />{t("Lapor di GitHub", "Report on GitHub")}</button>
          <button className="btn ghost" onClick={onClose}>{t("Selesai", "Done")}</button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal title={t("Laporkan masalah", "Report a problem")} onClose={onClose}>
      {job ? (
        <div className="note warn" style={{ marginBottom: 12 }}>
          <b>{jobText(job.title)}</b>: {jobText(job.error) || t("gagal", "failed")}
        </div>
      ) : null}
      <div className="field">
        <label htmlFor="rp-text"><b>{t("Apa yang terjadi?", "What happened?")}</b></label>
        <textarea id="rp-text" className="plain" rows={4} value={text} onChange={(e) => setText(e.target.value)} autoFocus
          placeholder={t("Mis. saya menekan Render di clip03, lalu muncul pesan merah...", "E.g. I pressed Render on clip03, then a red message appeared...")} />
      </div>
      <div className="field">
        <label htmlFor="rp-proj"><b>{t("Proyek yang bermasalah", "Project with the problem")}</b></label>
        <select id="rp-proj" value={pid} onChange={(e) => setPid(e.target.value)}>
          <option value="">{t("(tidak ada / masalah umum app)", "(none / general app problem)")}</option>
          {pid && !projects.some((p) => p.id === pid) ? <option value={pid}>{pid}</option> : null}
          {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        {pid ? (
          <label className="row small chk" style={{ marginTop: 8 }}>
            <input type="checkbox" checked={withTranscript} onChange={(e) => setWithTranscript(e.target.checked)} />
            {t("Sertakan transkrip dan subtitle (isi ucapan video)", "Include the transcript and subtitles (what is said in the video)")}
          </label>
        ) : null}
      </div>
      <p className="hint" style={{ marginTop: 0 }}>{t(
        "Ikut: versi app, info laptop, pengaturan, riwayat antrian, log 3 hari terakhir" + (pid ? ", dan data klip proyek ini" : "") + ". Tidak pernah ikut: video, audio, kunci API (diganti ***), nama folder pengguna Windows.",
        "Included: app version, laptop info, settings, queue history, logs from the last 3 days" + (pid ? ", and this project's clip data" : "") + ". Never included: videos, audio, API keys (replaced with ***), your Windows user folder name.")}</p>
      <div className="row" style={{ gap: 8, marginTop: 12 }}>
        <button className="btn pri" disabled={busy} onClick={make}><Icon name="dl" size={15} />{busy ? t("Membuat...", "Creating...") : t("Buat file laporan", "Create report file")}</button>
        <button className="btn ghost" onClick={onClose}>{t("Batal", "Cancel")}</button>
      </div>
    </Modal>
  );
}
