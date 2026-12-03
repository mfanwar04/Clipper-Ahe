import { api, Clip } from "../api";
import { Icon } from "../components/Icon";
import { useApp } from "../state";
import { copyText, fmt, fmtSize } from "../util";
import type { StepProps } from "./Project";

const postText = (c: Clip) => [c.caption, c.hashtags.join(" ")].filter(Boolean).join("\n\n");

export function Results({ p, jobs }: StepProps) {
  const { go, toast } = useApp();
  const done = p.candidates.filter((c) => c.render);
  const rendering = jobs.find((j) => j.kind === "render");
  const copy = (text: string, what: string) => copyText(text).then((ok) => toast(ok ? `${what} disalin` : "Gagal menyalin"));
  const openFolder = () => api.openFolder(p.id).then(() => toast("Folder klip dibuka di Explorer")).catch((e) => toast(e.message));

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <p className="muted small" style={{ margin: 0 }}>
          {done.length} klip jadi.{rendering ? ` Sedang dirender: ${rendering.title} (lihat antrian).` : ""} File ada di folder proyek, subfolder clips.
        </p>
        <div className="row">
          <button className="btn" onClick={openFolder}><Icon name="folder" size={15} />Buka folder</button>
          {done.length ? (
            <button className="btn" onClick={() => copy(done.map((c) => `${c.id} - ${c.title}\n${postText(c)}`).join("\n\n---\n\n"), "Semua caption")}>
              <Icon name="copy" size={15} />Salin semua caption
            </button>
          ) : null}
        </div>
      </div>
      {done.length ? null : (
        <div className="card">
          <h2>Belum ada klip yang dirender</h2>
          <p className="muted">{rendering ? "Render sedang berjalan; klip muncul di sini satu per satu." : "Pilih klip di langkah Review, lalu tekan Render."}</p>
          {rendering ? null : <button className="btn pri" onClick={() => go(`/proyek/${p.id}/review`)}>Ke review klip</button>}
        </div>
      )}
      <div className="results">
        {done.map((c) => {
          const r = c.render!;
          const src = `${r.url}?v=${Math.round(r.updated)}`;
          return (
            <div key={c.id} className="card res">
              <video controls preload="metadata" playsInline src={`${src}#t=${((r.teaser_seconds ?? 0) + 2).toFixed(1)}`} />
              <div className="body">
                <div className="row between">
                  <b>{c.id}</b>
                  <span className="small muted">{fmt(r.duration)} | {r.width}x{r.height} | {fmtSize(r.size)}</span>
                </div>
                <div className="tt">{c.title}</div>
                <div className="copybox">
                  <div>{postText(c) || <span className="muted">Tanpa caption</span>}</div>
                  <button className="btn sm" onClick={() => copy(postText(c), "Caption + hashtag")} aria-label="Salin caption"><Icon name="copy" size={15} /></button>
                </div>
                <div className="copybox">
                  <div>{c.title}</div>
                  <button className="btn sm" onClick={() => copy(c.title, "Judul")} aria-label="Salin judul"><Icon name="copy" size={15} /></button>
                </div>
                <div className="row">
                  <a className="btn sm" href={src} download={`${c.id}.mp4`}><Icon name="dl" size={15} />Unduh</a>
                  {r.encoder ? <span className="small muted">encoder {r.encoder}</span> : null}
                </div>
                {r.warnings?.length ? <div className="note warn">{r.warnings.join(" ")}</div> : null}
              </div>
            </div>
          );
        })}
      </div>
    </>
  );
}
