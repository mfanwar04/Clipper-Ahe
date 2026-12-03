import { useEffect, useRef, useState } from "react";
import { api, Clip, ClipVersion, ProjectDetail, VersionChange } from "../api";
import { Icon } from "../components/Icon";
import { Later, Modal } from "../components/Modal";
import { dec, jobText, t } from "../i18n";
import { useApp } from "../state";
import { clsx, fmt, fmtDate, fmtSize } from "../util";
import type { StepProps } from "./Project";

type Filter = "all" | "picked" | "check";

const needsCheck = (c: Clip) => /dipaksa/.test(c.hook_note) || (c.teaser.length > 0 && c.hook_score > 0 && c.hook_score < 5);
const twoPeople = (c: Clip) => /switch|stack/.test(String(c.render?.reframe ?? ""));

function SourcePlayer({ p, clip }: { p: ProjectDetail; clip: Clip }) {
  const v = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = v.current;
    if (!el) return;
    const stop = () => { if (el.currentTime >= clip.end) el.pause(); };
    el.addEventListener("timeupdate", stop);
    return () => el.removeEventListener("timeupdate", stop);
  }, [clip.end]);
  return <video ref={v} controls autoPlay playsInline src={`${api.sourceUrl(p)}#t=${clip.start}`} />;
}

function changeText(ch: VersionChange[]): string {
  const name: Record<VersionChange, string> = {
    first: t("render pertama", "first render"),
    same: t("klip sama, dirender ulang (mis. setelah pengaturan diubah)", "same clip, rendered again (e.g. after a settings change)"),
    range: t("rentang", "range"),
    title: t("judul", "title"),
    teaser: t("teaser", "teaser"),
    camera: t("kamera", "camera"),
    look: t("ukuran/encoder/transisi", "size/encoder/transition"),
  };
  if (!ch.length) return "";
  if (ch.includes("first") || ch.includes("same")) return name[ch[0]];
  return `${t("berubah", "changed")}: ${ch.map((c) => name[c]).join(", ")}`;
}

/** Versi render satu klip (issue #35): putar, pakai, atau pakai sambil menghapus versi lain. */
function Versions({ p, clip, playing, setPlaying, onChanged }: {
  p: ProjectDetail; clip: Clip; playing: number; setPlaying: (n: number) => void; onChanged: (c: Clip) => void;
}) {
  const { toast } = useApp();
  const [busy, setBusy] = useState(false);
  const use = async (v: ClipVersion, deleteOthers: boolean) => {
    if (deleteOthers && !confirm(t(`Pakai v${v.version} dan hapus ${clip.versions.length - 1} versi lain dari ${clip.id}? Video versi lain dihapus permanen.`,
      `Use v${v.version} and delete the other ${clip.versions.length - 1} versions of ${clip.id}? The other videos are deleted permanently.`))) return;
    setBusy(true);
    try {
      const r = await api.useVersion(p.id, clip.id, v.version, deleteOthers);
      toast(deleteOthers ? t(`${clip.id}: v${v.version} dipakai, ${r.removed.length} versi lain dihapus`, `${clip.id}: using v${v.version}, ${r.removed.length} other versions deleted`)
        : t(`${clip.id}: sekarang memakai v${v.version}`, `${clip.id}: now using v${v.version}`));
      onChanged(r.clip);
    } catch (e: any) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="versions">
      <div className="small muted" style={{ marginBottom: 6 }}>
        {t("Setiap render ulang disimpan sebagai versi baru. Versi yang dipakai muncul di Hasil dan folder klip.",
          "Each re-render is kept as a new version. The version in use appears in Results and the clips folder.")}
      </div>
      {clip.versions.map((v) => (
        <div key={v.version} className={clsx("vrow", v.version === playing && "on")}>
          <button className="vname" onClick={() => setPlaying(v.version)} aria-pressed={v.version === playing} title={t("Putar versi ini", "Play this version")}>
            <b>v{v.version}</b>
            {v.active ? <span className="pill ok">{t("dipakai", "in use")}</span> : null}
            <span className="small muted">{fmtDate(v.rendered)} | {v.duration ? fmt(v.duration) : "-"} | {fmtSize(v.size)}</span>
            <span className="small">{changeText(v.changes)}</span>
          </button>
          {v.active ? null : (
            <div className="row" style={{ gap: 6 }}>
              <button className="btn sm" disabled={busy} onClick={() => use(v, false)}>{t("Pakai versi ini", "Use this version")}</button>
              <button className="btn sm" disabled={busy} onClick={() => use(v, true)}>{t("Pakai ini, hapus versi lain", "Use this, delete the others")}</button>
            </div>
          )}
          {v.active && clip.versions.length > 1 ? (
            <button className="btn sm" disabled={busy} onClick={() => use(v, true)}>{t("Hapus versi lain", "Delete the others")}</button>
          ) : null}
        </div>
      ))}
    </div>
  );
}

function EditClip({ p, clip, onClose, onSaved }: { p: ProjectDetail; clip: Clip; onClose: () => void; onSaved: (c: Clip) => void }) {
  const { toast } = useApp();
  const [f, setF] = useState({ hook: clip.hook || clip.title, title: clip.title, caption: clip.caption, hashtags: clip.hashtags.join(" ") });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const tags = f.hashtags.split(/[\s,]+/).filter(Boolean).map((t) => (t.startsWith("#") ? t : `#${t}`));
      onSaved(await api.editClip(p.id, clip.id, { hook: f.hook.trim(), title: f.title.trim(), caption: f.caption.trim(), hashtags: tags }));
      toast(`${clip.id} ${t("disimpan", "saved")}`);
      onClose();
    } catch (e: any) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title={`${t("Ubah", "Edit")} ${clip.id}`} onClose={onClose}>
      <div className="field">
        <label className="f" htmlFor="eh">{t("Teks judul di video", "On-screen title")}</label>
        <input id="eh" type="text" value={f.hook} onChange={(e) => setF({ ...f, hook: e.target.value })} />
        <div className="hint">{t("Tulisan besar setelah teaser. Perlu render ulang agar terlihat di video.", "The big text after the teaser. Needs a re-render to show in the video.")}</div>
      </div>
      <div className="field">
        <label className="f" htmlFor="et">{t("Judul postingan", "Post title")}</label>
        <input id="et" type="text" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      </div>
      <div className="field">
        <label className="f" htmlFor="ec">{t("Caption", "Caption")}</label>
        <textarea id="ec" className="plain" value={f.caption} onChange={(e) => setF({ ...f, caption: e.target.value })} style={{ minHeight: 90 }} />
      </div>
      <div className="field">
        <label className="f" htmlFor="eg">{t("Hashtag", "Hashtags")}</label>
        <input id="eg" type="text" value={f.hashtags} onChange={(e) => setF({ ...f, hashtags: e.target.value })} />
      </div>
      <div className="note" style={{ marginBottom: 12 }}>
        {t("Rentang klip, potongan teaser, dan kamera per bagian diubah di editor klip", "The clip range, teaser pieces and camera per section are changed in the clip editor")}{" "}
        <Later what={t("Kiriman B: editor klip dengan timeline gelombang suara", "Release B: clip editor with a waveform timeline")} />
      </div>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button className="btn ghost" onClick={onClose}>{t("Batal", "Cancel")}</button>
        <button className="btn pri" disabled={busy} onClick={save}>{t("Simpan", "Save")}</button>
      </div>
    </Modal>
  );
}

export function Review({ p, reload, jobs }: StepProps) {
  const { go, addJob, toast } = useApp();
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState<Filter>("all");
  const [menu, setMenu] = useState<string | null>(null);
  const [preview, setPreview] = useState<Clip | null>(null);
  const [playing, setPlaying] = useState(0); // versi yang diputar di pratinjau (0 = yang dipakai)
  const [editing, setEditing] = useState<Clip | null>(null);
  const clips = p.candidates;
  const aiBusy = jobs.find((j) => ["select", "manual", "requests"].includes(j.kind));

  useEffect(() => {
    if (!menu) return;
    const close = () => setMenu(null);
    addEventListener("click", close);
    return () => removeEventListener("click", close);
  }, [menu]);

  const renderState = (c: Clip) => {
    for (const j of jobs) {
      if (j.kind !== "render") continue;
      const ids = (j.params.clips as string[]) ?? [];
      if (ids.length && !ids.includes(c.id)) continue;
      return j.status === "running" && j.step.startsWith(c.id) ? "run" : "wait";
    }
    if (dirty.has(c.id)) return "dirty";
    return c.render ? "ok" : "none";
  };

  const toggle = (id: string) => {
    const n = new Set(picked);
    if (n.has(id)) n.delete(id); else n.add(id);
    setPicked(n);
  };
  const markDirty = (c: Clip) => c.render && setDirty((d) => new Set(d).add(c.id));

  const renderClips = async (ids: string[]) => {
    try {
      addJob(await api.render(p.id, ids));
      setDirty((d) => { const n = new Set(d); ids.forEach((i) => n.delete(i)); return n; });
      toast(t(`${ids.length} klip masuk antrian render`, `${ids.length} ${ids.length === 1 ? "clip" : "clips"} added to the render queue`));
      return true;
    } catch (e: any) {
      toast(e.message);
      return false;
    }
  };

  const noTeaser = async (c: Clip) => {
    try {
      await api.editClip(p.id, c.id, { teaser: [] });
      markDirty(c);
      toast(`${c.id}: ${t("teaser dimatikan, klip langsung mulai dari judul", "teaser turned off, the clip now starts with the title")}`);
      reload();
    } catch (e: any) {
      toast(e.message);
    }
  };

  const remove = async (c: Clip) => {
    if (!confirm(t(`Buang ${c.id} "${c.title}" dari daftar kandidat?\nFile video yang sudah dirender tidak dihapus.`,
      `Remove ${c.id} "${c.title}" from the candidates?\nA video that has already been rendered is not deleted.`))) return;
    try {
      await api.removeClip(p.id, c.id);
      setPicked((s) => { const n = new Set(s); n.delete(c.id); return n; });
      toast(`${c.id} ${t("dibuang dari daftar", "removed from the list")}`);
      reload();
    } catch (e: any) {
      toast(e.message);
    }
  };

  if (!clips.length)
    return (
      <div className="card">
        <h2>{t("Belum ada kandidat klip", "No clip candidates yet")}</h2>
        <p className="muted">{aiBusy ? `${t("Sedang berjalan", "Running now")}: ${jobText(aiBusy.title)}. ${t("Kandidat muncul di sini setelah selesai.", "Candidates appear here when it finishes.")}`
          : t("Pilih klip dulu dengan AI, menit manual, atau daftar permintaan tim.", "Find clips first with AI, manual times or the team's request list.")}</p>
        {aiBusy ? null : <button className="btn pri" onClick={() => go(`/proyek/${p.id}/pilih`)}>{t("Pilih klip", "Find clips")}</button>}
      </div>
    );

  const list = clips.filter((c) => filter === "all" || (filter === "picked" && picked.has(c.id)) ||
    (filter === "check" && (needsCheck(c) || ["dirty", "none"].includes(renderState(c)))));
  const pickedList = clips.filter((c) => picked.has(c.id));

  const stPill = (c: Clip) => ({
    ok: null,
    none: <span className="pill">{t("belum dirender", "not rendered")}</span>,
    dirty: <span className="pill st-dirty">{t("perlu render ulang", "needs re-render")}</span>,
    wait: <span className="pill st-run">{t("di antrian", "queued")}</span>,
    run: <span className="pill st-run">{t("dirender...", "rendering...")}</span>,
  } as Record<string, JSX.Element | null>)[renderState(c)];

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <p className="muted small" style={{ margin: 0 }}>
          {clips.length} {t("kandidat", clips.length === 1 ? "candidate" : "candidates")} ({clips.filter((c) => c.source === "request").length} {t("dari daftar permintaan tim", "from the team's request list")}). {t("Klik video untuk memutar.", "Click a video to play it.")}
          {aiBusy ? ` ${t("Sedang berjalan", "Running now")}: ${jobText(aiBusy.title)}.` : ""}
        </p>
        <div className="seg-ctl" role="tablist">
          {([["all", t("Semua", "All")], ["picked", t("Dipilih", "Picked")], ["check", t("Perlu dicek", "To check")]] as [Filter, string][]).map(([k, l]) => (
            <button key={k} className={filter === k ? "on" : ""} onClick={() => setFilter(k)} role="tab" aria-selected={filter === k}>{l}</button>
          ))}
        </div>
      </div>
      <div className="cands">
        {list.map((c) => {
          const at = (c.render?.teaser_seconds ?? 0) + 2;
          const dur = c.render?.duration ?? c.end - c.start + c.teaser.reduce((s, [a, b]) => s + b - a, 0);
          return (
            <div key={c.id} className={clsx("cand", picked.has(c.id) && "sel")}>
              <button className="vwrap" onClick={() => { setPlaying(0); setPreview(c); }} aria-label={`${t("Putar", "Play")} ${c.id}`}>
                {c.render ? <video muted preload="metadata" src={`${c.render.url}?v=${Math.round(c.render.updated)}#t=${at.toFixed(1)}`} /> :
                  <div className="vempty"><b>{c.hook || c.title}</b><span>{fmt(c.start)} - {fmt(c.end)}</span><span className="small">{t("putar dari video sumber", "plays from the source video")}</span></div>}
                <span className="play"><span><Icon name="play" /></span></span>
                <span className="vbadge">
                  <span className="pill">{fmt(dur)}</span>
                  <span className="row" style={{ gap: 4 }}>{stPill(c)}{c.versions.length > 1 ? <span className="pill" title={t(`${c.versions.length} versi render`, `${c.versions.length} render versions`)}>v{c.render?.version ?? c.versions[0].version}</span> : null}{twoPeople(c) ? <span className="pill">{t("2 orang", "2 people")}</span> : null}</span>
                </span>
              </button>
              <div className="body">
                <div className="row between">
                  <span className={clsx("pill", c.score >= 80 ? "ok" : c.score >= 65 ? "info" : "")} title={t("Skor dari AI: seberapa kuat momen ini berdiri sendiri (1-100)", "AI score: how well this moment stands on its own (1-100)")}>
                    {c.source === "request" ? t("Permintaan tim", "Team request") : c.source === "manual" ? t("Manual", "Manual") : `${t("Skor", "Score")} ${c.score}`}
                  </span>
                  <span className="small muted">{c.id} | {fmt(c.start)} - {fmt(c.end)}</span>
                </div>
                <div className="tt">{c.title}</div>
                {c.hook && c.hook.toLowerCase() !== c.title.toLowerCase() ? <div className="small muted">{t("Di video", "On screen")}: "{c.hook}"</div> : null}
                {c.hook_note || c.teaser.length ? (
                  <div className={clsx("note", needsCheck(c) && "warn")}>
                    {c.teaser.length && c.hook_text ? <><b>{t("Teaser", "Teaser")}:</b> "{c.hook_text}"<br /></> : null}
                    {c.teaser.length ? null : <><b>{t("Tanpa teaser.", "No teaser.")}</b> </>}
                    {c.hook_note.replace(/^tanpa teaser\s*[:.-]?\s*/i, "").replace(/^./, (x) => x.toUpperCase())}
                  </div>
                ) : null}
                <div className="acts">
                  <button className={clsx("btn sm", picked.has(c.id) && "pri")} onClick={() => toggle(c.id)} aria-pressed={picked.has(c.id)}>
                    <Icon name="check" size={15} />{picked.has(c.id) ? t("Dipilih", "Picked") : t("Pilih", "Pick")}
                  </button>
                  <button className="btn sm" onClick={() => setEditing(c)}><Icon name="edit" size={15} />{t("Ubah", "Edit")}</button>
                  <div className="menu">
                    <button className="btn sm" title={t("Lainnya", "More")} aria-label={t("Lainnya", "More")} onClick={(e) => { e.stopPropagation(); setMenu(menu === c.id ? null : c.id); }}>
                      <Icon name="more" size={15} />
                    </button>
                    {menu === c.id ? (
                      <div className="dd" onClick={(e) => e.stopPropagation()}>
                        <button onClick={() => { setMenu(null); renderClips([c.id]); }}>{c.render ? t("Render ulang klip ini", "Re-render this clip") : t("Render klip ini", "Render this clip")}<small>{c.render ? t("Jadi versi baru, yang lama tetap ada", "Becomes a new version, the old one is kept") : `${t("Hanya", "Only")} ${c.id}`}</small></button>
                        {c.versions.length > 1 ? (
                          <button onClick={() => { setMenu(null); setPlaying(0); setPreview(c); }}>{t(`Versi render (${c.versions.length})`, `Render versions (${c.versions.length})`)}<small>{t("Bandingkan, pakai, atau hapus", "Compare, use or delete")}</small></button>
                        ) : null}
                        {c.teaser.length ? (
                          <button onClick={() => { setMenu(null); noTeaser(c); }}>{t("Tanpa teaser", "No teaser")}<small>{t("Klip langsung mulai dari judul", "The clip starts straight with the title")}</small></button>
                        ) : null}
                        <button disabled title={t("Belum ada di app", "Not in the app yet")}>{t("Buat ulang judul & teaser dengan AI", "Rewrite title & teaser with AI")}{" "}
                          <Later what={t("Kiriman A: AI menulis ulang judul dan teaser satu klip saja", "Release A: AI rewrites the title and teaser of one clip only")} /><small>{t("Hanya klip ini", "This clip only")}</small></button>
                        <button onClick={() => { setMenu(null); remove(c); }}>{t("Buang dari daftar", "Remove from list")}<small>{t("File video hasil tidak dihapus", "The rendered video file is kept")}</small></button>
                      </div>
                    ) : null}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
        {list.length ? null : <p className="muted">{t("Tidak ada klip di filter ini.", "No clips in this filter.")}</p>}
      </div>
      <div className="sticky">
        <div className="card">
          <span><b>{pickedList.length} {t("klip dipilih", pickedList.length === 1 ? "clip picked" : "clips picked")}</b> <span className="muted small">- {t("render sekitar 30 dtk per klip dengan GPU", "rendering takes about 30 s per clip on a graphics card")}</span></span>
          <div className="row">
            <button className="btn" onClick={() => setPicked(new Set(clips.filter((c) => c.score >= 75 || c.source !== "auto").map((c) => c.id)))}>{t("Pilih skor", "Pick score")} &ge; 75</button>
            <button className="btn pri" disabled={!pickedList.length} onClick={async () => { if (await renderClips(pickedList.map((c) => c.id))) go(`/proyek/${p.id}/hasil`); }}>
              {t(`Render ${pickedList.length} klip`, `Render ${pickedList.length} ${pickedList.length === 1 ? "clip" : "clips"}`)} &rarr;
            </button>
          </div>
        </div>
      </div>
      {preview ? (
        <Modal title={`${preview.id} - ${preview.title}`} onClose={() => setPreview(null)}>
          {preview.render ? (() => {
            const v = preview.versions.find((x) => x.version === playing) ?? preview.versions.find((x) => x.active);
            const src = v ? `${v.url}?v=${Math.round(v.rendered)}` : `${preview.render.url}?v=${Math.round(preview.render.updated)}`;
            return <video key={src} controls autoPlay playsInline src={src} />;
          })() :
            p.source_exists ? <SourcePlayer p={p} clip={preview} /> : <div className="note">{t("Belum dirender dan video sumber sudah dihapus.", "Not rendered yet, and the source video has been deleted.")}</div>}
          <div className="small" style={{ marginTop: 10 }}>
            <b>{t("Urutan", "Order")}:</b> {preview.teaser.length ? `teaser ${dec(preview.teaser.reduce((s, [a, b]) => s + b - a, 0))} ${t("dtk → kilatan", "s → flash")} → ` : ""}
            {t("judul", "title")} &rarr; {t("klip", "clip")} {fmt(preview.start)}-{fmt(preview.end)}
            {preview.render ? "" : ` (${t("pratinjau ini memutar video sumber tanpa teaser, judul, dan subtitle", "this preview plays the source video without the teaser, title and subtitles")})`}
          </div>
          {preview.render?.warnings?.length ? <div className="note warn" style={{ marginTop: 8 }}>{preview.render.warnings.join(" ")}</div> : null}
          {preview.versions.length > 1 ? (
            <Versions p={p} clip={preview} playing={playing || (preview.versions.find((x) => x.active)?.version ?? 0)} setPlaying={setPlaying}
              onChanged={(c) => { setPreview(c); setPlaying(0); reload(); }} />
          ) : null}
          <div className="row" style={{ marginTop: 12 }}>
            <button className="btn sm" onClick={() => { setEditing(preview); setPreview(null); }}><Icon name="edit" size={15} />{t("Ubah klip ini", "Edit this clip")}</button>
          </div>
        </Modal>
      ) : null}
      {editing ? <EditClip p={p} clip={editing} onClose={() => setEditing(null)} onSaved={(c) => { if (c.hook !== editing.hook) markDirty(editing); reload(); }} /> : null}
    </>
  );
}
