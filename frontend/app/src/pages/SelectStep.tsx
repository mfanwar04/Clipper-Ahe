import { useState } from "react";
import { api, RequestCheck } from "../api";
import { jobText, t } from "../i18n";
import { useApp } from "../state";
import { cleanName, clsx, copyText, fmt, fmtHms } from "../util";
import type { StepProps } from "./Project";

type Mode = "auto" | "guided" | "manual" | "requests";
const modes = (): [Mode, string, string][] => [
  ["auto", t("Otomatis", "Automatic"), t("AI mencari momen terbaik", "AI finds the best moments")],
  ["guided", t("Arahan", "Guided"), t("Beri petunjuk ke AI", "Give the AI a brief")],
  ["manual", t("Manual", "Manual"), t("Ketik menit sendiri", "Type the times yourself")],
  ["requests", t("Daftar permintaan", "Request list"), t("Tempel daftar dari tim", "Paste the team's list")],
];
const examples = () => [
  t("Cari bagian yang pembicaraannya banyak berbalas antara host dan narasumber", "Find parts with lots of back-and-forth between the host and the guest"),
  t("Bagian yang membahas biaya dan keuntungan", "Parts about costs and profits"),
  t("Cerita perjuangan dari awal", "The story of the early struggle"),
];
const TIME_RE = /(\d{1,2}(?:[.:]\d{2}){1,2})\s*(?:-|–|—|s\/d|sampai|to)\s*(\d{1,2}(?:[.:]\d{2}){1,2})/;

/** Template untuk tim. Labelnya (VIDEO/MENIT/JUDUL) tetap bahasa Indonesia: dibaca oleh clipper/requests.py. */
export function template(name: string, duration: number, blocks = 5) {
  const block = "MENIT: 00:00:00 - 00:00:00\nJUDUL:\n";
  return `VIDEO: ${cleanName(name)} (durasi ${fmtHms(duration)})\n\n` + Array(blocks).fill(block).join("\n");
}

export function SelectStep({ p, jobs }: StepProps) {
  const { go, addJob, toast } = useApp();
  const [mode, setMode] = useState<Mode>("auto");
  const [hint, setHint] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [manual, setManual] = useState("");
  const [req, setReq] = useState("");
  const [check, setCheck] = useState<RequestCheck | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const aiBusy = jobs.find((j) => ["select", "manual", "requests"].includes(j.kind));

  if (!p.has_transcript)
    return (
      <div className="card">
        <h2>{t("Transkrip dulu", "Transcript first")}</h2>
        <p className="muted">{t("Klip dipilih dari transkrip. Buat transkrip di langkah 1.", "Clips are chosen from the transcript. Create it in step 1.")}</p>
        <button className="btn pri" onClick={() => go(`/proyek/${p.id}/transkrip`)}>{t("Ke transkrip", "Go to transcript")}</button>
      </div>
    );

  const manualLines = manual.split("\n").map((l) => l.match(TIME_RE)).filter(Boolean) as RegExpMatchArray[];

  const run = async () => {
    setErr("");
    setBusy(true);
    try {
      const range = from.trim() || to.trim() ? { start: from.trim() || "0:00", end: to.trim() || fmt(p.duration) } : {};
      if (mode === "auto") addJob(await api.select(p.id, { mode: "auto", ...range }));
      if (mode === "guided") addJob(await api.select(p.id, { mode: "guided", hint, ...range }));
      if (mode === "manual") {
        if (!manualLines.length) throw new Error(t("Tulis rentang waktu, satu per baris. Contoh: 06:52 - 07:55", "Write time ranges, one per line. Example: 06:52 - 07:55"));
        for (const m of manualLines) addJob(await api.manual(p.id, m[1].replaceAll(".", ":"), m[2].replaceAll(".", ":")));
      }
      if (mode === "requests") addJob(await api.requests(p.id, req));
      toast(mode === "auto" || mode === "guided"
        ? t("AI mulai memilih klip. Lihat antrian untuk sisa waktunya.", "AI has started choosing clips. See the queue for the time left.")
        : t("Klip masuk antrian", "Clips added to the queue"));
      go(`/proyek/${p.id}/review`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const doCheck = () => api.checkRequests(req, p.duration).then(setCheck).catch((e) => setErr(e.message));

  const rangeFields = (
    <div className="row">
      <div className="field" style={{ flex: 1, minWidth: 120 }}>
        <label className="f" htmlFor="from">{t("Mulai dari menit (opsional)", "From (optional)")}</label>
        <input id="from" type="text" value={from} onChange={(e) => setFrom(e.target.value)} placeholder={t("mis. 05:00", "e.g. 05:00")} />
      </div>
      <div className="field" style={{ flex: 1, minWidth: 120 }}>
        <label className="f" htmlFor="to">{t("Sampai menit (opsional)", "To (optional)")}</label>
        <input id="to" type="text" value={to} onChange={(e) => setTo(e.target.value)} placeholder={`${t("mis.", "e.g.")} ${fmt(p.duration)}`} />
      </div>
    </div>
  );

  return (
    <>
      <div className="modes">
        {modes().map(([k, l, d]) => (
          <button key={k} className={clsx("mode", k === mode && "on")} onClick={() => { setMode(k); setErr(""); }} aria-pressed={k === mode}>
            <b>{l}</b><span>{d}</span>
          </button>
        ))}
      </div>
      <div className="card">
        {mode === "auto" ? (
          <>
            {rangeFields}
            <div className="hint">{t(
              "Jumlah klip maksimal dan durasi (30-90 dtk) diatur di Pengaturan > Pilih klip. AI boleh memberi lebih sedikit bila momen bagus tidak cukup.",
              "The maximum number of clips and their length (30-90 s) are set in Settings > Finding clips. The AI may return fewer if there are not enough good moments.")}</div>
          </>
        ) : null}
        {mode === "guided" ? (
          <>
            <div className="field">
              <label className="f" htmlFor="hint">{t("Petunjuk untuk AI", "Brief for the AI")}</label>
              <textarea id="hint" className="plain" value={hint} onChange={(e) => setHint(e.target.value)} style={{ minHeight: 90 }}
                placeholder={t("mis. cari bagian yang membahas biaya buka unit", "e.g. find the parts about the cost of opening a branch")} />
            </div>
            <div className="row small muted" style={{ marginBottom: 14 }}>{t("Contoh", "Examples")}: {examples().map((x) => <button key={x} className="btn sm" onClick={() => setHint(x)}>{x}</button>)}</div>
            {rangeFields}
          </>
        ) : null}
        {mode === "manual" ? (
          <>
            <div className="field">
              <label className="f" htmlFor="man">{t("Rentang waktu (satu klip per baris)", "Time ranges (one clip per line)")}</label>
              <textarea id="man" value={manual} onChange={(e) => setManual(e.target.value)} style={{ minHeight: 90 }} placeholder={"06:52 - 07:55\n03:19 - 03:56"} />
            </div>
            <div className="hint">{manualLines.length} {t(
              "klip terbaca. Batas klip digeser ke awal/akhir kalimat terdekat. AI hanya menulis judul, caption, dan teaser.",
              `${manualLines.length === 1 ? "clip" : "clips"} read. Clip edges move to the nearest sentence start/end. The AI only writes the title, caption and teaser.`)}</div>
          </>
        ) : null}
        {mode === "requests" ? (
          <>
            <div className="row between" style={{ marginBottom: 6 }}>
              <label className="f" htmlFor="req" style={{ margin: 0 }}>{t("Tempel daftar dari tim", "Paste the team's list")}</label>
              <button className="btn sm" onClick={() => copyText(template(p.name, p.duration)).then(() =>
                toast(t("Template disalin. Kirim ke tim lewat WhatsApp.", "Template copied. Send it to the team on WhatsApp.")))}>
                {t("Salin template untuk tim", "Copy template for the team")}
              </button>
            </div>
            <textarea id="req" value={req} onChange={(e) => { setReq(e.target.value); setCheck(null); }} style={{ minHeight: 170 }}
              placeholder={template(p.name, p.duration, 2)} />
            <div className="hint">{t(
              'Format 00:00:00 dari template, atau teks lama (mis. "11.55-13.26" lalu judul di baris berikutnya). Judul tim dipakai apa adanya.',
              'The 00:00:00 format from the template, or older free text (e.g. "11.55-13.26" with the title on the next line). The team\'s titles are used exactly as written. The template keeps its Indonesian labels (MENIT, JUDUL).')}</div>
            <button className="btn" style={{ marginTop: 10 }} disabled={!req.trim()} onClick={doCheck}>{t("Periksa daftar", "Check the list")}</button>
            {check ? (
              <div style={{ marginTop: 14 }}>
                <div className="tablewrap">
                  <table>
                    <thead><tr><th>#</th><th>{t("Rentang", "Range")}</th><th>{t("Judul (dipakai apa adanya)", "Title (used as written)")}</th><th>{t("Catatan", "Notes")}</th></tr></thead>
                    <tbody>
                      {check.requests.map((r, i) => (
                        <tr key={i}>
                          <td>{i + 1}</td><td>{fmt(r.start)} - {fmt(r.end)}</td><td>{r.title || <span className="muted">({t("dibuat AI", "written by AI")})</span>}</td>
                          <td>{r.notes.length ? r.notes.map((n) => <span key={n} className="pill warn" style={{ marginRight: 4 }}>{jobText(n)}</span>) : <span className="pill ok">OK</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {check.warnings.map((w) => <div key={w} className="note warn" style={{ marginTop: 6 }}>{jobText(w)}</div>)}
                <p className="hint">{check.requests.length} {t(
                  "klip akan dibuat; rentang disesuaikan ke batas kalimat terdekat.",
                  `${check.requests.length === 1 ? "clip" : "clips"} will be made; ranges are adjusted to the nearest sentence edges.`)}</p>
              </div>
            ) : null}
          </>
        ) : null}
        {err ? <div className="note warn" style={{ marginTop: 12 }}>{err}</div> : null}
      </div>
      <div className="sticky">
        <div className="card">
          <span className="small muted">
            {aiBusy ? `${t("Sedang berjalan", "Running now")}: ${jobText(aiBusy.title)}. ${t("Permintaan baru akan menunggu giliran.", "New requests will wait their turn.")}` :
              mode === "auto" || mode === "guided"
                ? t("Hasil AI menggantikan kandidat AI sebelumnya; klip manual tetap disimpan.", "AI results replace the previous AI candidates; manual clips are kept.")
                : t("Klip baru ditambahkan ke kandidat yang sudah ada.", "New clips are added to the existing candidates.")}
          </span>
          <button className="btn pri" disabled={busy || (mode === "guided" && !hint.trim()) || (mode === "requests" && !req.trim()) || (mode === "manual" && !manualLines.length)} onClick={run}>
            {mode === "requests" ? t("Buat klip dari daftar", "Make clips from the list")
              : mode === "manual" ? t(`Buat ${manualLines.length || ""} klip`, `Make ${manualLines.length || ""} ${manualLines.length === 1 ? "clip" : "clips"}`)
              : t("Cari klip", "Find clips")} &rarr;
          </button>
        </div>
      </div>
    </>
  );
}
