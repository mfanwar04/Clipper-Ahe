// Langkah 1: baca transkrip sambil memutar video, lalu betulkan kata yang salah dengar.
// Waktu tiap kata tidak pernah berubah, jadi subtitle, teaser, dan judul ikut memakai kata yang benar.
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, Job, Segment, Suggestion, Transcript, WordEdit } from "../api";
import { Later } from "../components/Modal";
import { jobText, t } from "../i18n";
import { useApp } from "../state";
import { clsx, fmt, useLoad } from "../util";
import type { StepProps } from "./Project";

const PUNCT = /^[.,?!;:…"'()]+|[.,?!;:…"'()]+$/g;
const norm = (s: string) => s.replace(PUNCT, "").toLowerCase();

/** Indeks kata pertama tiap kemunculan frasa (sama dengan find_phrase di server: tanpa tanda baca, huruf besar/kecil diabaikan). */
function findPhrase(words: string[], phrase: string): number[] {
  const toks = phrase.split(/\s+/).map(norm).filter(Boolean);
  const out: number[] = [];
  if (!toks.length) return out;
  for (let i = 0; i + toks.length <= words.length; ) {
    if (toks.every((tr, k) => norm(words[i + k]) === tr)) { out.push(i); i += toks.length; } else i++;
  }
  return out;
}

interface RowProps {
  s: Segment; si: number; first: number; cur: boolean; doubt: number;
  marks: Map<number, string> | null; editing: number | null;
  onSeek: (tr: number) => void; onWord: (i: number) => void; onSave: (i: number, text: string | null) => void;
}

// satu kalimat; memo agar 10 ribu kata tidak digambar ulang setiap video bergerak
const Row = memo(function Row({ s, si, first, cur, doubt, marks, editing, onSeek, onWord, onSave }: RowProps) {
  return (
    <div data-i={si} className={clsx("seg", cur && "cur")}>
      <button className="tm" onClick={() => onSeek(s.start)}>{fmt(s.start)}</button>
      <div>
        {s.words.map((w, k) => {
          const i = first + k;
          if (i === editing) return <WordInput key={i} initial={w.text} onDone={(tr) => onSave(i, tr)} />;
          const doubtful = w.prob != null && w.prob < doubt;
          const title = `${fmt(w.start)}${w.orig != null ? ` | ${t("asli", "original")}: ${w.orig}` : ""}${doubtful ? ` | ${t("Whisper ragu", "Whisper unsure")} (${Math.round((w.prob ?? 0) * 100)}%)` : ""}`;
          return (
            <span key={i}>
              <span data-w={i} className={clsx("w", w.orig != null && "fixed", doubtful && "doubt", marks?.get(i))}
                title={title} onClick={() => onWord(i)}>{w.text}</span>{" "}
            </span>
          );
        })}
      </div>
    </div>
  );
});

function WordInput({ initial, onDone }: { initial: string; onDone: (text: string | null) => void }) {
  const [v, setV] = useState(initial);
  const done = useRef(false);
  const finish = (text: string | null) => { if (!done.current) { done.current = true; onDone(text); } };
  return (
    <>
      <input className="w-edit" autoFocus value={v} size={Math.max(v.length, 3)} aria-label={t("Betulkan kata", "Correct word")}
        onFocus={(e) => e.target.select()} onChange={(e) => setV(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") { e.preventDefault(); finish(v); }
          if (e.key === "Escape") { e.preventDefault(); finish(null); }
        }}
        onBlur={() => finish(v)} />{" "}
    </>
  );
}

export function TranscriptStep({ p, jobs }: StepProps) {
  const { go, addJob, toast, jobs: allJobs, version } = useApp();
  const { data: tr, error, setData } = useLoad(
    () => (p.has_transcript ? api.transcript(p.id) : Promise.resolve(null)), [p.id, p.has_transcript, version(p.id)]);
  const video = useRef<HTMLVideoElement>(null);
  const stopAt = useRef<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const [cur, setCur] = useState(-1);
  const [editing, setEditing] = useState<number | null>(null);
  const [find, setFind] = useState("");
  const [repl, setRepl] = useState("");
  const [onlyHits, setOnlyHits] = useState(false);
  const [toDict, setToDict] = useState(false);
  const [hitPos, setHitPos] = useState(-1);
  const [busy, setBusy] = useState(false);
  const running = jobs.find((j) => j.kind === "transcribe" || j.kind === "import");

  const segs = tr?.segments ?? [];
  const firsts = useMemo(() => { let n = 0; return segs.map((s) => { const f = n; n += s.words.length; return f; }); }, [segs]);
  const flat = useMemo(() => segs.flatMap((s) => s.words), [segs]);
  const texts = useMemo(() => flat.map((w) => w.text), [flat]);
  const segOf = useCallback((i: number) => { let lo = 0, hi = firsts.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (firsts[m] <= i) lo = m; else hi = m - 1; } return lo; }, [firsts]);
  const doubt = tr?.doubt_below ?? 0.5;
  const fixedCount = useMemo(() => flat.filter((w) => w.orig != null).length, [flat]);
  const doubtIdx = useMemo(() => flat.flatMap((w, i) => (w.prob != null && w.prob < doubt ? [i] : [])), [flat, doubt]);
  const hasProb = useMemo(() => flat.some((w) => w.prob != null), [flat]);

  // cari: kata yang cocok diberi tanda, kalimatnya bisa disaring
  const findN = find.trim().split(/\s+/).filter(Boolean).length;
  const hits = useMemo(() => (find.trim() ? findPhrase(texts, find) : []), [texts, find]);
  const { marks, hitSegs } = useMemo(() => {
    if (!hits.length) return { marks: null as Map<number, Map<number, string>> | null, hitSegs: null as Set<number> | null };
    const m = new Map<number, Map<number, string>>(), hs = new Set<number>();
    hits.forEach((at, h) => {
      for (let k = 0; k < findN; k++) {
        const si = segOf(at + k);
        hs.add(si);
        if (!m.has(si)) m.set(si, new Map());
        m.get(si)!.set(at + k, h === hitPos ? "hit on" : "hit");
      }
    });
    return { marks: m, hitSegs: hs };
  }, [hits, findN, segOf, hitPos]);
  useEffect(() => setHitPos(-1), [find]);

  // sorot kalimat yang sedang diputar; berhenti di akhir potongan bila diputar dari kata
  useEffect(() => {
    const v = video.current;
    if (!v || !segs.length) return;
    const on = () => {
      const now = v.currentTime;
      if (stopAt.current != null && now >= stopAt.current) { v.pause(); stopAt.current = null; }
      let lo = 0, hi = segs.length - 1;
      while (lo < hi) { const m = (lo + hi + 1) >> 1; if (segs[m].start <= now) lo = m; else hi = m - 1; }
      const i = segs[lo] && now < segs[lo].end + 0.3 && now >= segs[lo].start ? lo : -1;
      setCur((prev) => {
        if (i !== prev && i >= 0 && !v.paused && editing == null) {
          const el = box.current?.querySelector<HTMLElement>(`[data-i="${i}"]`);
          if (el && box.current) box.current.scrollTo({ top: el.offsetTop - box.current.offsetTop - 120, behavior: "smooth" });
        }
        return i;
      });
    };
    v.addEventListener("timeupdate", on);
    return () => v.removeEventListener("timeupdate", on);
  }, [segs, editing]);

  const play = useCallback((from: number, until: number | null = null) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = Math.max(0, from);
    stopAt.current = until;
    v.play().catch(() => {});
  }, []);
  const seek = useCallback((s: number) => play(s), [play]);

  const showWord = (i: number) => {
    const el = box.current?.querySelector<HTMLElement>(`[data-w="${i}"]`);
    if (el && box.current) box.current.scrollTo({ top: el.offsetTop - box.current.offsetTop - 140, behavior: "smooth" });
  };

  const fail = (e: Error) => toast(e.message);

  // klik kata: ubah di tempat, dan putar potongan di sekitarnya untuk didengar
  const onWord = useCallback((i: number) => {
    setEditing(i);
    const w = flat[i];
    if (w) play(w.start - 1.5, w.end + 1.0);
  }, [flat, play]);

  const onSave = useCallback((i: number, text: string | null) => {
    setEditing(null);
    if (!tr || text == null) return;
    const nv = text.trim().split(/\s+/).filter(Boolean).join(" ");
    const old = tr.segments.flatMap((s) => s.words)[i];
    if (!old || nv === old.text) return;
    api.editWords(p.id, tr.rev, [[i, nv] as WordEdit])
      .then((nt) => { setData(nt); toast(nv ? t(`"${old.text}" diganti "${nv}"`, `"${old.text}" changed to "${nv}"`) : t(`"${old.text}" dihapus`, `"${old.text}" removed`)); })
      .catch(fail);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tr, p.id]);

  const saveDict = async (pairs: [string, string][]) => {
    const s = await api.settings();
    const cur = { ...(s.transcription?.replacements ?? {}) } as Record<string, string>;
    for (const [a, b] of pairs) if (a && b && a !== b) cur[a] = b;
    await api.saveSettings({ transcription: { replacements: cur } });
  };

  const nextHit = () => {
    if (!hits.length) return toast(t("Tidak ditemukan", "Not found"));
    const n = (hitPos + 1) % hits.length;
    setHitPos(n);
    const w = flat[hits[n]], last = flat[hits[n] + findN - 1] ?? w;
    showWord(hits[n]);
    play(w.start - 1, last.end + 1.5);
  };

  const replaceAll = async () => {
    if (!tr || !find.trim()) return;
    setBusy(true);
    try {
      const r = await api.replaceAll(p.id, tr.rev, find.trim(), repl.trim());
      setData(r);
      if (r.replaced && toDict) await saveDict([[find.trim(), repl.trim()]]);
      toast(r.replaced ? t(`${r.replaced} tempat diganti${toDict ? " dan disimpan ke kamus" : ""}`, `${r.replaced} ${r.replaced === 1 ? "place" : "places"} replaced${toDict ? " and saved to the dictionary" : ""}`) : t("Tidak ditemukan", "Not found"));
    } catch (e) { fail(e as Error); }
    setBusy(false);
  };

  const lastDoubt = useRef(-1);
  const nextDoubt = () => {
    if (!doubtIdx.length) return;
    const after = doubtIdx.find((i) => i > (editing ?? lastDoubt.current)) ?? doubtIdx[0];
    lastDoubt.current = after;
    showWord(after);
    onWord(after);
  };

  const transcribe = () => api.transcribe(p.id).then((j) => { addJob(j); toast(t("Transkripsi masuk antrian", "Transcription added to the queue")); }).catch(fail);

  // usulan AI: pekerjaan antrian terakhir untuk proyek ini
  const aiJob = [...allJobs].reverse().find((j) => j.project_id === p.id && j.kind === "fix_transcript");

  if (!p.has_transcript)
    return (
      <div className="card">
        <h2>{t("Belum ada transkrip", "No transcript yet")}</h2>
        {running ? (
          <p className="muted">{t("Sedang diproses di antrian", "Being processed in the queue")}: {jobText(running.title)}. {t("Halaman ini terisi sendiri setelah selesai.", "This page fills in by itself when it finishes.")}</p>
        ) : p.source_exists ? (
          <>
            <p className="muted">{t("Transkrip dibuat di laptop ini (Whisper). Video 50 menit sekitar 6 menit dengan GPU.", "The transcript is made on this laptop (Whisper). A 50-minute video takes about 6 minutes on a graphics card.")}</p>
            <button className="btn pri" onClick={transcribe}>{t("Transkripsi sekarang", "Transcribe now")}</button>
          </>
        ) : <p className="muted">{t("Video sumber proyek ini sudah dihapus, jadi transkrip tidak bisa dibuat.", "This project's source video has been deleted, so a transcript cannot be made.")}</p>}
      </div>
    );

  return (
    <>
      <div className="grid2">
        <div>
          {p.source_exists ? <video ref={video} className="player" controls preload="metadata" src={api.sourceUrl(p)} /> :
            <div className="note">{t("Video sumber sudah dihapus; transkrip tetap bisa dibaca dan dibetulkan.", "The source video has been deleted; the transcript can still be read and corrected.")}</div>}

          {tr ? <AiCard p={p} tr={tr} job={aiJob} onApplied={setData} onSeek={(s) => play(s - 1, s + 4)} saveDict={saveDict} /> : null}

          <div className="card" style={{ marginTop: 16 }}>
            <h3 style={{ marginTop: 0 }}>{t("Cari & ganti", "Find & replace")}</h3>
            <div className="grid2" style={{ gap: 8 }}>
              <input type="text" value={find} onChange={(e) => setFind(e.target.value)} placeholder={t("Kata salah, mis. buka akhir", "Wrong words, e.g. buka akhir")} aria-label={t("Kata yang dicari", "Words to find")} />
              <input type="text" value={repl} onChange={(e) => setRepl(e.target.value)} placeholder={t("Kata benar, mis. buka Ahe", "Right words, e.g. buka Ahe")} aria-label={t("Kata pengganti", "Replacement")}
                onKeyDown={(e) => e.key === "Enter" && replaceAll()} />
            </div>
            <p className="small muted" style={{ margin: "6px 0" }}>
              {find.trim() ? `${hits.length} ${t("ditemukan", "found")}. ` : ""}{t("Huruf besar/kecil dan tanda baca diabaikan saat mencari. Pengganti kosong = kata dihapus.", "Capitals and punctuation are ignored when searching. An empty replacement removes the words.")}
            </p>
            <label className="row small chk" style={{ margin: "4px 0" }}><input type="checkbox" checked={toDict} onChange={(e) => setToDict(e.target.checked)} /> {t("Simpan juga ke kamus koreksi (dipakai otomatis di video berikutnya)", "Also save to the correction dictionary (applied automatically to future videos)")}</label>
            {toDict && find.trim() && repl.trim() ? <p className="small muted" style={{ margin: "0 0 4px 24px" }}>{t("Kamus", "Dictionary")}: {find.trim()} &rarr; {repl.trim()} ({t("huruf besar/kecil harus persis). Jangan simpan kata umum.", "capitals must match exactly). Do not save common words.")}</p> : null}
            <label className="row small chk" style={{ margin: "4px 0 10px" }}><input type="checkbox" checked={onlyHits} onChange={(e) => setOnlyHits(e.target.checked)} /> {t("Tampilkan hanya kalimat yang cocok", "Show only matching sentences")}</label>
            <div className="row">
              <button className="btn" disabled={!hits.length || busy} onClick={replaceAll}>{t("Ganti semua", "Replace all")} ({hits.length})</button>
              <button className="btn ghost" disabled={!hits.length} onClick={nextHit}>{t("Lompat ke berikutnya", "Jump to next")}</button>
            </div>
          </div>

          <div className="card" style={{ marginTop: 16 }}>
            <div className="row between"><h3 style={{ margin: 0 }}>{t("Kata yang Whisper ragukan", "Words Whisper was unsure of")}</h3>
              {hasProb ? <span className={clsx("pill", doubtIdx.length ? "warn" : "ok")}>{doubtIdx.length} {t("kata", doubtIdx.length === 1 ? "word" : "words")}</span> : null}</div>
            {hasProb ? (
              <>
                <p className="small muted" style={{ margin: "6px 0 10px" }}>{t("Bergaris kuning di transkrip. Biasanya nama, istilah, atau kata yang terdengar kurang jelas.", "Underlined in yellow in the transcript. Usually names, terms or words that were hard to hear.")}</p>
                <button className="btn" disabled={!doubtIdx.length} onClick={nextDoubt}>{t("Periksa kata ragu berikutnya", "Check the next unsure word")}</button>
              </>
            ) : <p className="small muted" style={{ margin: "6px 0 0" }}>{t("Transkrip ini dibuat sebelum app menyimpan tingkat keyakinan Whisper, jadi tandanya tidak ada. Transkrip baru (transkripsi lokal) akan bertanda.", "This transcript was made before the app stored Whisper's confidence, so there are no marks. New transcripts (made on this laptop) will have them.")}</p>}
            <div className="row small muted" style={{ marginTop: 10 }}>{t("Dengarkan ulang satu bagian dengan model terbaik", "Listen again to one part with the best model")} <Later what={t("transkripsi ulang potongan pendek dengan model terbaik + kamus (lokal, gratis)", "re-transcribe a short piece with the best model + dictionary (on this laptop, free)")} /></div>
          </div>
        </div>

        <div className="card">
          <div className="row between" style={{ marginBottom: 8 }}>
            <h2 style={{ margin: 0 }}>{t("Transkrip", "Transcript")}</h2>
            <span className="row" style={{ gap: 6 }}>
              <span className={clsx("pill", fixedCount > 0 && "ok")}>{fixedCount} {t("kata dibetulkan", fixedCount === 1 ? "word corrected" : "words corrected")}</span>
              <span className="pill">{segs.length} {t("kalimat", "sentences")}, {flat.length} {t("kata", "words")}</span>
            </span>
          </div>
          <p className="muted small" style={{ marginTop: 0 }}>
            {t("Klik kata untuk membetulkan (potongannya ikut diputar), Enter simpan, Esc batal; kosongkan untuk menghapus kata. Klik waktu untuk memutar.",
              "Click a word to correct it (that bit plays too), Enter saves, Esc cancels; leave it empty to remove the word. Click a time to play from there.")}
          </p>
          {error ? <div className="note warn">{error}</div> : null}
          <div className="tx" ref={box}>
            {segs.map((s, si) => (onlyHits && hitSegs && !hitSegs.has(si) ? null : (
              <Row key={`${si}:${firsts[si]}`} s={s} si={si} first={firsts[si]} cur={si === cur} doubt={doubt}
                marks={marks?.get(si) ?? null} editing={editing != null && editing >= firsts[si] && editing < firsts[si] + s.words.length ? editing : null}
                onSeek={seek} onWord={onWord} onSave={onSave} />
            )))}
          </div>
        </div>
      </div>
      <div className="sticky">
        <div className="card">
          <span className="small"><b>{t("Waktu tiap kata tetap", "Word timings stay the same")}</b> <span className="muted">- {t("subtitle, teaser, dan judul ikut memakai kata yang dibetulkan", "subtitles, teasers and titles use the corrected words")}</span></span>
          <button className="btn pri" onClick={() => go(`/proyek/${p.id}/pilih`)}>{t("Lanjut pilih klip", "Next: find clips")} &rarr;</button>
        </div>
      </div>
    </>
  );
}

// --- koreksi dibantu AI: usulan yang harus disetujui ------------------------------------------------------
function AiCard({ p, tr, job, onApplied, onSeek, saveDict }: {
  p: StepProps["p"]; tr: Transcript; job?: Job; onApplied: (tr: Transcript) => void;
  onSeek: (s: number) => void; saveDict: (pairs: [string, string][]) => Promise<void>;
}) {
  const { addJob, toast } = useApp();
  const result = job?.status === "done" ? (job.result as { rev?: string; suggestions?: Suggestion[] }) : null;
  // usulan tetap berlaku selama kata di tempat itu belum diubah (koreksi lain tidak membatalkan semuanya)
  const words = useMemo(() => tr.segments.flatMap((s) => s.words.map((w) => w.text)), [tr]);
  const all = result?.suggestions ?? [];
  const list = all.filter((s) => words.slice(s.i, s.i + s.n).join(" ") === s.wrong);
  const stale = all.length - list.length;
  const fresh = !!result;
  const dismissKey = `clipper.fix.dismissed.${p.id}`;
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(dismissKey) ?? "");
  const [off, setOff] = useState<Set<number>>(new Set());
  const [toDict, setToDict] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => setOff(new Set()), [job?.id]);

  const active = job && (job.status === "queued" || job.status === "running");
  const show = fresh && list.length > 0 && dismissed !== job!.id;
  const chosen = list.filter((s) => !off.has(s.id));
  const pairs = [...new Map(chosen.map((s) => [s.wrong.replace(PUNCT, ""), s.right.replace(PUNCT, "")] as [string, string])
    .filter(([a, b]) => a && b && a !== b).map((pr) => [pr.join("\u0000"), pr])).values()];

  const start = () => api.suggestFixes(p.id).then((j) => { addJob(j); toast(t("Pemeriksaan AI masuk antrian", "AI check added to the queue")); }).catch((e) => toast(e.message));
  const dismiss = () => { localStorage.setItem(dismissKey, job!.id); setDismissed(job!.id); };
  const toggle = (id: number) => setOff((o) => { const n = new Set(o); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  const apply = async () => {
    if (!chosen.length) return;
    setBusy(true);
    try {
      const r = await api.editWords(p.id, tr.rev, chosen.flatMap((s) => s.edits));
      if (toDict) await saveDict(pairs);
      onApplied(r);
      dismiss();
      toast(t(`${chosen.length} usulan diterapkan${toDict ? " dan disimpan ke kamus" : ""}`, `${chosen.length} ${chosen.length === 1 ? "suggestion" : "suggestions"} applied${toDict ? " and saved to the dictionary" : ""}`));
    } catch (e) { toast((e as Error).message); }
    setBusy(false);
  };

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="row between">
        <h3 style={{ margin: 0 }}>{t("Koreksi dibantu AI", "AI-assisted correction")}</h3>
        {show ? <span className="pill info">{list.length} {t("usulan", list.length === 1 ? "suggestion" : "suggestions")}</span> : null}
      </div>
      {active ? (
        <p className="small muted" style={{ margin: "6px 0 0" }}>{t("AI sedang memeriksa transkrip", "The AI is checking the transcript")} ({jobText(job!.step)}). {t("Lihat panel Antrian untuk sisa waktu.", "See the Queue panel for the time left.")}</p>
      ) : show ? (
        <>
          <p className="small muted" style={{ margin: "6px 0 8px" }}>{t("Tidak ada yang berubah sebelum disetujui. Hapus centang usulan yang salah, lalu terapkan.", "Nothing changes until you approve it. Untick any wrong suggestions, then apply.")}
            {stale ? ` ${t(`${stale} usulan lain tidak ditampilkan karena katanya sudah Anda ubah.`, `${stale} other ${stale === 1 ? "suggestion is" : "suggestions are"} hidden because you have already changed those words.`)}` : ""}</p>
          <div className="sugs">
            {list.map((s) => (
              <label key={s.id} className={clsx("sug", off.has(s.id) && "off")}>
                <input type="checkbox" checked={!off.has(s.id)} onChange={() => toggle(s.id)} />
                <div>
                  <div><s>{s.wrong}</s> &rarr; <b>{s.right}</b> <button className="tm-link" onClick={(e) => { e.preventDefault(); onSeek(s.start); }}>{fmt(s.start)}</button></div>
                  <div className="small muted">{s.reason}</div>
                  <div className="small ctx">{s.context}</div>
                </div>
              </label>
            ))}
          </div>
          <label className="row small chk" style={{ margin: "10px 0 4px" }}><input type="checkbox" checked={toDict} onChange={(e) => setToDict(e.target.checked)} /> {t("Simpan juga ke kamus koreksi (berlaku untuk semua video berikutnya)", "Also save to the correction dictionary (applies to all future videos)")}</label>
          {toDict && pairs.length ? (
            <p className="small muted" style={{ margin: "0 0 10px" }}>
              {t("Akan ditambahkan", "Will be added")}: {pairs.map(([a, b]) => `${a} → ${b}`).join(", ")}. {t('Jangan simpan kata umum (mis. "akhir"): kamus mengganti kata itu di mana saja.', 'Do not save common words (e.g. "akhir"): the dictionary replaces that word everywhere.')}
            </p>) : <div style={{ height: 6 }} />}
          <div className="row">
            <button className="btn pri" disabled={!chosen.length || busy} onClick={apply}>{t(`Terapkan ${chosen.length} usulan`, `Apply ${chosen.length} ${chosen.length === 1 ? "suggestion" : "suggestions"}`)}</button>
            <button className="btn ghost" onClick={dismiss}>{t("Tolak semua", "Reject all")}</button>
          </div>
        </>
      ) : (
        <>
          <p className="small muted" style={{ margin: "6px 0 10px" }}>
            {fresh && !all.length ? t("Pemeriksaan terakhir tidak menemukan kata yang salah dengar. ", "The last check found no misheard words. ") :
              fresh && !list.length && dismissed !== job!.id ? t("Semua usulan pemeriksaan terakhir sudah tidak cocok (katanya sudah diubah). ", "None of the last check's suggestions fit any more (the words have changed). ") :
              job?.status === "failed" ? `${t("Pemeriksaan terakhir gagal", "The last check failed")}: ${jobText(job.error)} ` : ""}
            {t("AI mencari kata yang salah dengar, memakai kamus koreksi dulu lalu pengetahuannya sendiri (nama, istilah, angka). Hasilnya usulan yang Anda setujui satu per satu. Memakai kunci API (biaya kecil).",
              "The AI looks for misheard words, using the correction dictionary first and then its own knowledge (names, terms, numbers). You get suggestions to approve one by one. Uses your API key (small cost).")}
          </p>
          <button className="btn" onClick={start}>{t("Periksa dengan AI", "Check with AI")}</button>
        </>
      )}
    </div>
  );
}
