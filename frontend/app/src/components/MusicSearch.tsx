// Cari musik di internet (issue #116): Openverse, hanya CC0 dan CC BY (boleh untuk video komersial).
import { FormEvent, useEffect, useRef, useState } from "react";
import { api, MusicLibrary, MusicTrack, OnlineMusic } from "../api";
import { t } from "../i18n";
import { useApp } from "../state";
import { fmt } from "../util";
import { Modal } from "./Modal";

export function MusicSearch({ project = "", onClose, onAdded }: {
  project?: string; onClose: () => void; onAdded: (lib: MusicLibrary, track: MusicTrack) => void;
}) {
  const { toast } = useApp();
  const [q, setQ] = useState("");
  const [full, setFull] = useState(true);
  const [res, setRes] = useState<{ q: string; page: number; pages: number; total: number; results: OnlineMusic[] } | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState("");
  useEffect(() => () => { audio.current?.pause(); }, []);

  const search = (page: number, query = q) => {
    if (!query.trim()) return;
    setBusy("search"); setError("");
    api.searchMusic(query, page, full)
      .then((r) => setRes({ ...r, q: query }))
      .catch((e) => setError(e.message))
      .finally(() => setBusy(""));
  };
  const submit = (e: FormEvent) => { e.preventDefault(); search(1); };
  const listen = (m: OnlineMusic) => {
    audio.current?.pause();
    if (playing === m.id) { setPlaying(""); return; }
    const a = new Audio(m.preview);
    a.volume = 0.6;
    a.onended = () => setPlaying("");
    a.play().catch(() => { setPlaying(""); toast(t("Contoh lagu tidak bisa diputar", "The preview could not be played")); });
    audio.current = a;
    setPlaying(m.id);
  };
  const use = (m: OnlineMusic) => {
    audio.current?.pause(); setPlaying("");
    setBusy(m.id);
    api.addOnlineMusic(m.id, project)
      .then((r) => {
        if (r.track) onAdded(r, r.track);
        toast(t(`"${r.track?.name ?? m.title}" ditambahkan ke pustaka musik`, `"${r.track?.name ?? m.title}" added to the music library`));
      })
      .catch((e) => toast(e.message))
      .finally(() => setBusy(""));
  };

  return (
    <Modal title={t("Cari musik di internet", "Find music online")} onClose={onClose} wide>
      <p className="muted small" style={{ marginTop: 0 }}>
        {t("Dari Openverse: hanya lagu berlisensi CC0 (bebas) dan CC BY (boleh dipakai, wajib menyebut pembuatnya). Untuk lagu CC BY, nama lagu dan pembuatnya otomatis ditambahkan ke caption klip yang memakainya. Kata kunci bahasa Inggris memberi hasil terbanyak.",
          "From Openverse: only CC0 (free) and CC BY (allowed, credit the creator) tracks. For CC BY tracks, the title and creator are added to the caption of the clips that use them. English keywords give the most results.")}
      </p>
      <form className="row" style={{ gap: 8, flexWrap: "wrap" }} onSubmit={submit}>
        <input type="text" value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: "1 1 200px", minWidth: 0 }}
          placeholder={t("mis. lofi, upbeat, piano, corporate", "e.g. lofi, upbeat, piano, corporate")} aria-label={t("Kata kunci musik", "Music keywords")} autoFocus />
        <button className="btn primary" type="submit" disabled={!q.trim() || busy === "search"}>{busy === "search" ? t("Mencari...", "Searching...") : t("Cari", "Search")}</button>
      </form>
      <label className="small" style={{ display: "flex", gap: 6, alignItems: "center", margin: "8px 0 12px" }}>
        <input type="checkbox" checked={full} onChange={(e) => setFull(e.target.checked)} />
        {t("Hanya lagu penuh (2 menit ke atas). Matikan untuk melihat juga loop pendek, yang diulang otomatis di video.",
          "Full tracks only (2 minutes or longer). Turn off to also see short loops, which repeat automatically in the video.")}
      </label>
      {error ? <div className="note warn">{error}</div> : null}
      {res ? (
        <>
          <p className="muted small" style={{ margin: "0 0 8px" }}>
            {res.results.length
              ? t(`Hasil untuk "${res.q}" (halaman ${res.page} dari ${Math.max(res.pages, 1)})`, `Results for "${res.q}" (page ${res.page} of ${Math.max(res.pages, 1)})`)
              : t(`Tidak ada hasil untuk "${res.q}". Coba kata lain, atau matikan "Hanya lagu penuh".`, `No results for "${res.q}". Try another word, or turn off "Full tracks only".`)}
          </p>
          <div style={{ display: "grid", gap: 6, maxHeight: "50vh", overflowY: "auto" }}>
            {res.results.map((m) => (
              <div key={m.id} className="card" style={{ padding: "8px 10px", display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                <div style={{ flex: "1 1 220px", minWidth: 0, overflowWrap: "anywhere" }}>
                  <b>{m.title}</b>
                  <div className="muted small">
                    {m.creator || t("pembuat tidak diketahui", "unknown creator")} · {fmt(m.duration)} · <span className="pill">{m.license}</span>{" "}
                    {m.page ? <a href={m.page} target="_blank" rel="noreferrer">{t("sumber", "source")}</a> : null}
                  </div>
                  {m.isrc ? <div className="small" style={{ color: "var(--warn, #b45309)" }}>{t("Rekaman terdaftar (ISRC): kadang tetap diklaim otomatis oleh platform.", "Registered recording (ISRC): platforms sometimes still claim it automatically.")}</div> : null}
                </div>
                <button className="btn sm ghost" onClick={() => listen(m)}>{playing === m.id ? t("Berhenti", "Stop") : t("Dengar", "Listen")}</button>
                <button className="btn sm" disabled={!!busy} onClick={() => use(m)}>{busy === m.id ? t("Mengunduh...", "Downloading...") : t("Pakai", "Use")}</button>
              </div>
            ))}
          </div>
          {res.pages > 1 ? (
            <div className="row" style={{ gap: 8, marginTop: 10 }}>
              <button className="btn sm" disabled={res.page <= 1 || !!busy} onClick={() => search(res.page - 1, res.q)}>{t("Sebelumnya", "Previous")}</button>
              <button className="btn sm" disabled={res.page >= res.pages || !!busy} onClick={() => search(res.page + 1, res.q)}>{t("Berikutnya", "Next")}</button>
            </div>
          ) : null}
        </>
      ) : null}
    </Modal>
  );
}
