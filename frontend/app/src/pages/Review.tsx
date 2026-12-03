import { useEffect, useRef, useState } from "react";
import { api, Clip, ProjectDetail } from "../api";
import { Icon } from "../components/Icon";
import { Later, Modal } from "../components/Modal";
import { useApp } from "../state";
import { clsx, fmt } from "../util";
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

function EditClip({ p, clip, onClose, onSaved }: { p: ProjectDetail; clip: Clip; onClose: () => void; onSaved: (c: Clip) => void }) {
  const { toast } = useApp();
  const [f, setF] = useState({ hook: clip.hook || clip.title, title: clip.title, caption: clip.caption, hashtags: clip.hashtags.join(" ") });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const tags = f.hashtags.split(/[\s,]+/).filter(Boolean).map((t) => (t.startsWith("#") ? t : `#${t}`));
      onSaved(await api.editClip(p.id, clip.id, { hook: f.hook.trim(), title: f.title.trim(), caption: f.caption.trim(), hashtags: tags }));
      toast(`${clip.id} disimpan`);
      onClose();
    } catch (e: any) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title={`Ubah ${clip.id}`} onClose={onClose}>
      <div className="field">
        <label className="f" htmlFor="eh">Teks judul di video</label>
        <input id="eh" type="text" value={f.hook} onChange={(e) => setF({ ...f, hook: e.target.value })} />
        <div className="hint">Tulisan besar setelah teaser. Perlu render ulang agar terlihat di video.</div>
      </div>
      <div className="field">
        <label className="f" htmlFor="et">Judul postingan</label>
        <input id="et" type="text" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      </div>
      <div className="field">
        <label className="f" htmlFor="ec">Caption</label>
        <textarea id="ec" className="plain" value={f.caption} onChange={(e) => setF({ ...f, caption: e.target.value })} style={{ minHeight: 90 }} />
      </div>
      <div className="field">
        <label className="f" htmlFor="eg">Hashtag</label>
        <input id="eg" type="text" value={f.hashtags} onChange={(e) => setF({ ...f, hashtags: e.target.value })} />
      </div>
      <div className="note" style={{ marginBottom: 12 }}>
        Rentang klip, potongan teaser, dan kamera per bagian diubah di editor klip <Later what="Kiriman B: editor klip dengan timeline gelombang suara" />
      </div>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button className="btn ghost" onClick={onClose}>Batal</button>
        <button className="btn pri" disabled={busy} onClick={save}>Simpan</button>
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
      toast(`${ids.length} klip masuk antrian render`);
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
      toast(`${c.id}: teaser dimatikan, klip langsung mulai dari judul`);
      reload();
    } catch (e: any) {
      toast(e.message);
    }
  };

  const remove = async (c: Clip) => {
    if (!confirm(`Buang ${c.id} "${c.title}" dari daftar kandidat?\nFile video yang sudah dirender tidak dihapus.`)) return;
    try {
      await api.removeClip(p.id, c.id);
      setPicked((s) => { const n = new Set(s); n.delete(c.id); return n; });
      toast(`${c.id} dibuang dari daftar`);
      reload();
    } catch (e: any) {
      toast(e.message);
    }
  };

  if (!clips.length)
    return (
      <div className="card">
        <h2>Belum ada kandidat klip</h2>
        <p className="muted">{aiBusy ? `Sedang berjalan: ${aiBusy.title}. Kandidat muncul di sini setelah selesai.` : "Pilih klip dulu dengan AI, menit manual, atau daftar permintaan tim."}</p>
        {aiBusy ? null : <button className="btn pri" onClick={() => go(`/proyek/${p.id}/pilih`)}>Pilih klip</button>}
      </div>
    );

  const list = clips.filter((c) => filter === "all" || (filter === "picked" && picked.has(c.id)) ||
    (filter === "check" && (needsCheck(c) || ["dirty", "none"].includes(renderState(c)))));
  const pickedList = clips.filter((c) => picked.has(c.id));

  const stPill = (c: Clip) => ({
    ok: null,
    none: <span className="pill">belum dirender</span>,
    dirty: <span className="pill st-dirty">perlu render ulang</span>,
    wait: <span className="pill st-run">di antrian</span>,
    run: <span className="pill st-run">dirender...</span>,
  } as Record<string, JSX.Element | null>)[renderState(c)];

  return (
    <>
      <div className="row between" style={{ marginBottom: 14 }}>
        <p className="muted small" style={{ margin: 0 }}>
          {clips.length} kandidat ({clips.filter((c) => c.source === "request").length} dari daftar permintaan tim). Klik video untuk memutar.
          {aiBusy ? ` Sedang berjalan: ${aiBusy.title}.` : ""}
        </p>
        <div className="seg-ctl" role="tablist">
          {([["all", "Semua"], ["picked", "Dipilih"], ["check", "Perlu dicek"]] as [Filter, string][]).map(([k, l]) => (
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
              <button className="vwrap" onClick={() => setPreview(c)} aria-label={`Putar ${c.id}`}>
                {c.render ? <video muted preload="metadata" src={`${c.render.url}?v=${Math.round(c.render.updated)}#t=${at.toFixed(1)}`} /> :
                  <div className="vempty"><b>{c.hook || c.title}</b><span>{fmt(c.start)} - {fmt(c.end)}</span><span className="small">putar dari video sumber</span></div>}
                <span className="play"><span><Icon name="play" /></span></span>
                <span className="vbadge">
                  <span className="pill">{fmt(dur)}</span>
                  <span className="row" style={{ gap: 4 }}>{stPill(c)}{twoPeople(c) ? <span className="pill">2 orang</span> : null}</span>
                </span>
              </button>
              <div className="body">
                <div className="row between">
                  <span className={clsx("pill", c.score >= 80 ? "ok" : c.score >= 65 ? "info" : "")} title="Skor dari AI: seberapa kuat momen ini berdiri sendiri (1-100)">
                    {c.source === "request" ? "Permintaan tim" : c.source === "manual" ? "Manual" : `Skor ${c.score}`}
                  </span>
                  <span className="small muted">{c.id} | {fmt(c.start)} - {fmt(c.end)}</span>
                </div>
                <div className="tt">{c.title}</div>
                {c.hook && c.hook.toLowerCase() !== c.title.toLowerCase() ? <div className="small muted">Di video: "{c.hook}"</div> : null}
                {c.hook_note || c.teaser.length ? (
                  <div className={clsx("note", needsCheck(c) && "warn")}>
                    {c.teaser.length && c.hook_text ? <><b>Teaser:</b> "{c.hook_text}"<br /></> : null}
                    {c.teaser.length ? null : <><b>Tanpa teaser.</b> </>}
                    {c.hook_note.replace(/^tanpa teaser\s*[:.-]?\s*/i, "").replace(/^./, (x) => x.toUpperCase())}
                  </div>
                ) : null}
                <div className="acts">
                  <button className={clsx("btn sm", picked.has(c.id) && "pri")} onClick={() => toggle(c.id)} aria-pressed={picked.has(c.id)}>
                    <Icon name="check" size={15} />{picked.has(c.id) ? "Dipilih" : "Pilih"}
                  </button>
                  <button className="btn sm" onClick={() => setEditing(c)}><Icon name="edit" size={15} />Ubah</button>
                  <div className="menu">
                    <button className="btn sm" title="Lainnya" aria-label="Lainnya" onClick={(e) => { e.stopPropagation(); setMenu(menu === c.id ? null : c.id); }}>
                      <Icon name="more" size={15} />
                    </button>
                    {menu === c.id ? (
                      <div className="dd" onClick={(e) => e.stopPropagation()}>
                        <button onClick={() => { setMenu(null); renderClips([c.id]); }}>Render {c.render ? "ulang " : ""}klip ini<small>Hanya {c.id}</small></button>
                        {c.teaser.length ? (
                          <button onClick={() => { setMenu(null); noTeaser(c); }}>Tanpa teaser<small>Klip langsung mulai dari judul</small></button>
                        ) : null}
                        <button disabled title="Belum ada di app">Buat ulang judul &amp; teaser dengan AI <Later what="Kiriman A: AI menulis ulang judul dan teaser satu klip saja" /><small>Hanya klip ini</small></button>
                        <button onClick={() => { setMenu(null); remove(c); }}>Buang dari daftar<small>File video hasil tidak dihapus</small></button>
                      </div>
                    ) : null}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
        {list.length ? null : <p className="muted">Tidak ada klip di filter ini.</p>}
      </div>
      <div className="sticky">
        <div className="card">
          <span><b>{pickedList.length} klip dipilih</b> <span className="muted small">- render sekitar 30 dtk per klip dengan GPU</span></span>
          <div className="row">
            <button className="btn" onClick={() => setPicked(new Set(clips.filter((c) => c.score >= 75 || c.source !== "auto").map((c) => c.id)))}>Pilih skor &ge; 75</button>
            <button className="btn pri" disabled={!pickedList.length} onClick={async () => { if (await renderClips(pickedList.map((c) => c.id))) go(`/proyek/${p.id}/hasil`); }}>
              Render {pickedList.length} klip &rarr;
            </button>
          </div>
        </div>
      </div>
      {preview ? (
        <Modal title={`${preview.id} - ${preview.title}`} onClose={() => setPreview(null)}>
          {preview.render ? <video controls autoPlay playsInline src={`${preview.render.url}?v=${Math.round(preview.render.updated)}`} /> :
            p.source_exists ? <SourcePlayer p={p} clip={preview} /> : <div className="note">Belum dirender dan video sumber sudah dihapus.</div>}
          <div className="small" style={{ marginTop: 10 }}>
            <b>Urutan:</b> {preview.teaser.length ? `teaser ${preview.teaser.reduce((s, [a, b]) => s + b - a, 0).toFixed(1)} dtk → kilatan → ` : ""}
            judul &rarr; klip {fmt(preview.start)}-{fmt(preview.end)}
            {preview.render ? "" : " (pratinjau ini memutar video sumber tanpa teaser, judul, dan subtitle)"}
          </div>
          {preview.render?.warnings?.length ? <div className="note warn" style={{ marginTop: 8 }}>{preview.render.warnings.join(" ")}</div> : null}
          <div className="row" style={{ marginTop: 12 }}>
            <button className="btn sm" onClick={() => { setEditing(preview); setPreview(null); }}><Icon name="edit" size={15} />Ubah klip ini</button>
          </div>
        </Modal>
      ) : null}
      {editing ? <EditClip p={p} clip={editing} onClose={() => setEditing(null)} onSaved={(c) => { if (c.hook !== editing.hook) markDirty(editing); reload(); }} /> : null}
    </>
  );
}
