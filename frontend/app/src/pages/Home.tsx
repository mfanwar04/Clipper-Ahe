import { useState } from "react";
import { api, ProjectSummary } from "../api";
import { Icon } from "../components/Icon";
import { useApp } from "../state";
import { cleanName, fmt, fmtDate, useLoad } from "../util";

export function projectStatus(p: ProjectSummary) {
  if (p.rendered) return <span className="pill ok">{p.rendered} klip jadi</span>;
  if (p.clips) return <span className="pill warn">{p.clips} kandidat, perlu dicek</span>;
  if (p.has_transcript) return <span className="pill info">Siap pilih klip</span>;
  return <span className="pill">Belum ditranskrip</span>;
}

export function ProjectRow({ p }: { p: ProjectSummary }) {
  const { go } = useApp();
  const step = p.clips ? "review" : p.has_transcript ? "pilih" : "transkrip";
  return (
    <button className="p" onClick={() => go(`/proyek/${p.id}/${step}`)}>
      {p.source_exists ? (
        <video muted preload="metadata" src={`${api.sourceUrl(p)}#t=30`} />
      ) : <div className="noth" />}
      <div style={{ minWidth: 0 }}>
        <div className="t">{cleanName(p.name)}</div>
        <div className="muted small">{fmt(p.duration)} | {fmtDate(p.created)} | {p.clips} klip</div>
        <div className="row" style={{ marginTop: 4, gap: 6 }}>
          {projectStatus(p)}
          {p.source_exists ? null : <span className="pill">video sumber dihapus</span>}
        </div>
      </div>
    </button>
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
      toast("Video masuk antrian: disalin lalu ditranskripsi");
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
      <h2>Video baru</h2>
      <button className="drop" onClick={pick} disabled={!!busy}>
        <Icon name="folder" size={38} />
        <div style={{ fontWeight: 600, marginTop: 6 }}>{busy === "pilih" ? "Jendela pilih file terbuka..." : "Pilih video dari laptop"}</div>
        <div className="muted small">MP4, MOV, MKV. Pakai video tanpa subtitle bawaan. Video tidak disalin lewat browser, jadi file besar tetap cepat.</div>
      </button>
      <div className="field" style={{ marginTop: 12 }}>
        <label className="f" htmlFor="vpath">Jalur file video</label>
        <div className="row">
          <input id="vpath" type="text" value={path} onChange={(e) => setPath(e.target.value)}
            placeholder='Tempel dari "Copy as path", mis. D:\Video\podcast.mp4' style={{ flex: 1, minWidth: 0 }} />
          <button className="btn pri" disabled={!path.trim() || !!busy} onClick={() => start(path)}>Proses</button>
        </div>
      </div>
      <div className="or">atau tempel link YouTube</div>
      <div className="row">
        <input type="text" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://youtube.com/watch?v=..." style={{ flex: 1, minWidth: 0 }} />
        <button className="btn" disabled={!/^https?:\/\//.test(link.trim()) || !!busy} onClick={() => start(link.trim())}>
          <Icon name="link" size={15} />Ambil
        </button>
      </div>
      {err ? <div className="note warn" style={{ marginTop: 12 }}>{err}</div> : null}
      <div className="hint">Hanya video milik sendiri. Transkripsi di GPU: video 50 menit sekitar 6 menit (terukur di laptop pemilik).</div>
    </div>
  );
}

export function Home() {
  const { go, version } = useApp();
  const { data, error } = useLoad(api.projects, [version()]);
  return (
    <>
      <h1>Clipper Hebat</h1>
      <p className="sub">Video panjang masuk, AI mengusulkan klip, Anda memilih, app merender.</p>
      <div className="grid2">
        <NewVideo />
        <div className="card">
          <div className="row between" style={{ marginBottom: 6 }}>
            <h2 style={{ margin: 0 }}>Proyek terakhir</h2>
            <button className="btn sm ghost" onClick={() => go("/proyek")}>Lihat semua</button>
          </div>
          {error ? <div className="note warn">{error}</div> : null}
          <div className="plist">
            {(data ?? []).slice(0, 4).map((p) => <ProjectRow key={p.id} p={p} />)}
            {data && !data.length ? <p className="muted">Belum ada proyek. Mulai dengan memilih video.</p> : null}
          </div>
        </div>
      </div>
    </>
  );
}

export function Projects() {
  const { go, version } = useApp();
  const { data, error, loading } = useLoad(api.projects, [version()]);
  return (
    <>
      <div className="row between">
        <div>
          <h1>Proyek</h1>
          <p className="sub">Satu proyek = satu video sumber. Klip hasil ada di folder proyek masing-masing.</p>
        </div>
        <button className="btn pri" onClick={() => go("/")}>+ Video baru</button>
      </div>
      <div className="card">
        {error ? <div className="note warn">{error}</div> : null}
        {loading && !data ? <p className="muted">Memuat...</p> : null}
        <div className="plist">{(data ?? []).map((p) => <ProjectRow key={p.id} p={p} />)}</div>
        {data && !data.length ? <p className="muted">Belum ada proyek.</p> : null}
      </div>
    </>
  );
}
