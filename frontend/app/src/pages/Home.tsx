import { useState } from "react";
import { api, ProjectSummary } from "../api";
import { Icon } from "../components/Icon";
import { RemoveProject } from "../components/RemoveProject";
import { t } from "../i18n";
import { useApp } from "../state";
import { cleanName, fmt, fmtDate, useLoad } from "../util";

export function projectStatus(p: ProjectSummary) {
  if (p.rendered) return <span className="pill ok">{p.rendered} {t("klip jadi", p.rendered === 1 ? "clip ready" : "clips ready")}</span>;
  if (p.clips) return <span className="pill warn">{p.clips} {t("kandidat, perlu dicek", p.clips === 1 ? "candidate to review" : "candidates to review")}</span>;
  if (p.has_transcript) return <span className="pill info">{t("Siap pilih klip", "Ready to find clips")}</span>;
  return <span className="pill">{t("Belum ditranskrip", "Not transcribed yet")}</span>;
}

export function ProjectRow({ p, onRemove }: { p: ProjectSummary; onRemove?: () => void }) {
  const { go } = useApp();
  const step = p.clips ? "review" : p.has_transcript ? "pilih" : "transkrip";
  const row = (
    <button className="p" onClick={() => go(`/proyek/${p.id}/${step}`)}>
      {p.source_exists ? (
        <video muted preload="metadata" src={`${api.sourceUrl(p)}#t=30`} />
      ) : <div className="noth" />}
      <div style={{ minWidth: 0 }}>
        <div className="t">{cleanName(p.name)}</div>
        <div className="muted small">{fmt(p.duration)} | {fmtDate(p.created)} | {p.clips} {t("klip", p.clips === 1 ? "clip" : "clips")}</div>
        <div className="row" style={{ marginTop: 4, gap: 6 }}>
          {projectStatus(p)}
          {p.source_exists ? null : <span className="pill">{t("video sumber dihapus", "source video deleted")}</span>}
        </div>
      </div>
    </button>
  );
  if (!onRemove) return row;
  return (
    <div className="prow">
      {row}
      <button className="btn sm ghost" onClick={onRemove} title={t("Hapus proyek", "Delete project")} aria-label={t("Hapus proyek", "Delete project")}>
        <Icon name="trash" size={16} />
      </button>
    </div>
  );
}

export function NewVideo() {
  const { addJob, toast } = useApp();
  const [path, setPath] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  const start = async (source: string) => {
    setErr("");
    setBusy("kirim");
    try {
      const job = await api.newProject(source);
      addJob(job);
      toast(t("Video masuk antrian: disalin lalu ditranskripsi", "Video added to the queue: it will be copied, then transcribed"));
      setPath("");
      setLink("");
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy("");
    }
  };

  const pick = async () => {
    setErr("");
    setBusy("pilih");
    try {
      const { path: p } = await api.pickFile();
      if (p) setPath(p);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="card">
      <h2>{t("Video baru", "New video")}</h2>
      <button className="drop" onClick={pick} disabled={!!busy}>
        <Icon name="folder" size={38} />
        <div style={{ fontWeight: 600, marginTop: 6 }}>
          {busy === "pilih" ? t("Jendela pilih file terbuka...", "File picker is open...") : t("Pilih video dari laptop", "Choose a video on this laptop")}
        </div>
        <div className="muted small">{t(
          "MP4, MOV, MKV. Pakai video tanpa subtitle bawaan. Video tidak disalin lewat browser, jadi file besar tetap cepat.",
          "MP4, MOV, MKV. Use a video without burnt-in subtitles. The video is not copied through the browser, so large files stay quick.")}</div>
      </button>
      <div className="field" style={{ marginTop: 12 }}>
        <label className="f" htmlFor="vpath">{t("Jalur file video", "Video file path")}</label>
        <div className="row">
          <input id="vpath" type="text" value={path} onChange={(e) => setPath(e.target.value)}
            placeholder={t('Tempel dari "Copy as path", mis. D:\\Video\\podcast.mp4', 'Paste from "Copy as path", e.g. D:\\Video\\podcast.mp4')} style={{ flex: 1, minWidth: 0 }} />
          <button className="btn pri" disabled={!path.trim() || !!busy} onClick={() => start(path)}>{t("Proses", "Start")}</button>
        </div>
      </div>
      <div className="or">{t("atau tempel link YouTube", "or paste a YouTube link")}</div>
      <div className="row">
        <input type="text" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://youtube.com/watch?v=..." style={{ flex: 1, minWidth: 0 }}
          aria-label={t("Link YouTube", "YouTube link")} />
        <button className="btn" disabled={!/^https?:\/\//.test(link.trim()) || !!busy} onClick={() => start(link.trim())}>
          <Icon name="link" size={15} />{t("Ambil", "Fetch")}
        </button>
      </div>
      {err ? <div className="note warn" style={{ marginTop: 12 }}>{err}</div> : null}
      <div className="hint">{t(
        "Hanya video milik sendiri. Transkripsi di GPU: video 50 menit sekitar 6 menit (terukur di laptop pemilik).",
        "Only videos you own. Transcription on a graphics card: a 50-minute video takes about 6 minutes (measured on the owner's laptop).")}</div>
    </div>
  );
}

export function Home() {
  const { go, version } = useApp();
  const { data, error } = useLoad(api.projects, [version()]);
  return (
    <>
      <h1>Clipper Hebat</h1>
      <p className="sub">{t("Video panjang masuk, AI mengusulkan klip, Anda memilih, app merender.",
        "A long video goes in, AI suggests clips, you choose, the app renders.")}</p>
      <div className="grid2">
        <NewVideo />
        <div className="card">
          <div className="row between" style={{ marginBottom: 6 }}>
            <h2 style={{ margin: 0 }}>{t("Proyek terakhir", "Recent projects")}</h2>
            <button className="btn sm ghost" onClick={() => go("/proyek")}>{t("Lihat semua", "See all")}</button>
          </div>
          {error ? <div className="note warn">{error}</div> : null}
          <div className="plist">
            {(data ?? []).slice(0, 4).map((p) => <ProjectRow key={p.id} p={p} />)}
            {data && !data.length ? <p className="muted">{t("Belum ada proyek. Mulai dengan memilih video.", "No projects yet. Start by choosing a video.")}</p> : null}
          </div>
        </div>
      </div>
    </>
  );
}

export function Projects() {
  const { go, version } = useApp();
  const { data, error, loading, reload } = useLoad(api.projects, [version()]);
  const [removing, setRemoving] = useState<ProjectSummary | null>(null);
  return (
    <>
      <div className="row between">
        <div>
          <h1>{t("Proyek", "Projects")}</h1>
          <p className="sub">{t("Satu proyek = satu video sumber. Klip hasil ada di folder proyek masing-masing.",
            "One project = one source video. Finished clips are in each project's folder.")}</p>
        </div>
        <button className="btn pri" onClick={() => go("/")}>+ {t("Video baru", "New video")}</button>
      </div>
      <div className="card">
        {error ? <div className="note warn">{error}</div> : null}
        {loading && !data ? <p className="muted">{t("Memuat...", "Loading...")}</p> : null}
        <div className="plist">{(data ?? []).map((p) => <ProjectRow key={p.id} p={p} onRemove={() => setRemoving(p)} />)}</div>
        {removing ? <RemoveProject p={removing} onClose={() => setRemoving(null)} onDone={() => { setRemoving(null); reload(); }} /> : null}
        {data && !data.length ? <p className="muted">{t("Belum ada proyek.", "No projects yet.")}</p> : null}
      </div>
    </>
  );
}
