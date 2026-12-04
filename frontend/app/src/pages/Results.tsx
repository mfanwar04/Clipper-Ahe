import { api, Clip } from "../api";
import { Icon } from "../components/Icon";
import { jobText, t } from "../i18n";
import { useApp } from "../state";
import { copyText, fmt, fmtSize } from "../util";
import type { StepProps } from "./Project";

// lagu CC BY wajib menyebut pembuatnya: barisnya ikut caption (#116)
const postText = (c: Clip) => [c.caption, c.render?.music_credit, c.hashtags.join(" ")].filter(Boolean).join("\n\n");

export function Results({ p, jobs }: StepProps) {
  const { go, toast } = useApp();
  const done = p.candidates.filter((c) => c.render);
  const rendering = jobs.find((j) => j.kind === "render");
  const copy = (text: string, what: string) =>
    copyText(text).then((ok) => toast(ok ? `${what} ${t("disalin", "copied")}` : t("Gagal menyalin", "Could not copy")));
  const openFolder = () => api.openFolder(p.id).then(() => toast(t("Folder klip dibuka di Explorer", "Clips folder opened in File Explorer"))).catch((e) => toast(e.message));

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <p className="muted small" style={{ margin: 0 }}>
          {done.length} {t("klip jadi.", done.length === 1 ? "clip ready." : "clips ready.")}
          {rendering ? ` ${t("Sedang dirender", "Rendering now")}: ${jobText(rendering.title)} (${t("lihat antrian", "see the queue")}).` : ""}{" "}
          {t("File ada di folder proyek, subfolder clips.", "Files are in the project folder, in the clips subfolder.")}
        </p>
        <div className="row">
          <button className="btn" onClick={openFolder}><Icon name="folder" size={15} />{t("Buka folder", "Open folder")}</button>
          {done.length ? (
            <button className="btn" onClick={() => copy(done.map((c) => `${c.id} - ${c.title}\n${postText(c)}`).join("\n\n---\n\n"), t("Semua caption", "All captions"))}>
              <Icon name="copy" size={15} />{t("Salin semua caption", "Copy all captions")}
            </button>
          ) : null}
        </div>
      </div>
      {done.length ? null : (
        <div className="card">
          <h2>{t("Belum ada klip yang dirender", "No clips rendered yet")}</h2>
          <p className="muted">{rendering
            ? t("Render sedang berjalan; klip muncul di sini satu per satu.", "Rendering is running; clips appear here one by one.")
            : t("Pilih klip di langkah Review, lalu tekan Render.", "Pick clips in the Review step, then press Render.")}</p>
          {rendering ? null : <button className="btn pri" onClick={() => go(`/proyek/${p.id}/review`)}>{t("Ke review klip", "Go to review")}</button>}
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
                  <div>{postText(c) || <span className="muted">{t("Tanpa caption", "No caption")}</span>}</div>
                  <button className="btn sm" onClick={() => copy(postText(c), t("Caption + hashtag", "Caption + hashtags"))} aria-label={t("Salin caption", "Copy caption")}><Icon name="copy" size={15} /></button>
                </div>
                <div className="copybox">
                  <div>{c.title}</div>
                  <button className="btn sm" onClick={() => copy(c.title, t("Judul", "Title"))} aria-label={t("Salin judul", "Copy title")}><Icon name="copy" size={15} /></button>
                </div>
                <div className="row">
                  <a className="btn sm" href={src} download={`${c.id}.mp4`}><Icon name="dl" size={15} />{t("Unduh", "Download")}</a>
                  <button className="btn sm" onClick={() => go(`/proyek/${p.id}/ubah/${c.id}/hasil`)}><Icon name="edit" size={15} />{t("Ubah", "Edit")}</button>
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
