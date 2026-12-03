import { useState } from "react";
import { api, RequestCheck } from "../api";
import { useApp } from "../state";
import { cleanName, clsx, copyText, fmt, fmtHms } from "../util";
import type { StepProps } from "./Project";

type Mode = "auto" | "guided" | "manual" | "requests";
const MODES: [Mode, string, string][] = [
  ["auto", "Otomatis", "AI mencari momen terbaik"],
  ["guided", "Arahan", "Beri petunjuk ke AI"],
  ["manual", "Manual", "Ketik menit sendiri"],
  ["requests", "Daftar permintaan", "Tempel daftar dari tim"],
];
const EXAMPLES = ["Cari bagian yang pembicaraannya banyak berbalas antara host dan narasumber", "Bagian yang membahas biaya dan keuntungan", "Cerita perjuangan dari awal"];
const TIME_RE = /(\d{1,2}(?:[.:]\d{2}){1,2})\s*(?:-|–|—|s\/d|sampai)\s*(\d{1,2}(?:[.:]\d{2}){1,2})/;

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
        <h2>Transkrip dulu</h2>
        <p className="muted">Klip dipilih dari transkrip. Buat transkrip di langkah 1.</p>
        <button className="btn pri" onClick={() => go(`/proyek/${p.id}/transkrip`)}>Ke transkrip</button>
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
        if (!manualLines.length) throw new Error("Tulis rentang waktu, satu per baris. Contoh: 06:52 - 07:55");
        for (const m of manualLines) addJob(await api.manual(p.id, m[1].replaceAll(".", ":"), m[2].replaceAll(".", ":")));
      }
      if (mode === "requests") addJob(await api.requests(p.id, req));
      toast(mode === "auto" || mode === "guided" ? "AI mulai memilih klip. Lihat antrian untuk sisa waktunya." : "Klip masuk antrian");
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
        <label className="f" htmlFor="from">Mulai dari menit (opsional)</label>
        <input id="from" type="text" value={from} onChange={(e) => setFrom(e.target.value)} placeholder="mis. 05:00" />
      </div>
      <div className="field" style={{ flex: 1, minWidth: 120 }}>
        <label className="f" htmlFor="to">Sampai menit (opsional)</label>
        <input id="to" type="text" value={to} onChange={(e) => setTo(e.target.value)} placeholder={`mis. ${fmt(p.duration)}`} />
      </div>
    </div>
  );

  return (
    <>
      <div className="modes">
        {MODES.map(([k, l, d]) => (
          <button key={k} className={clsx("mode", k === mode && "on")} onClick={() => { setMode(k); setErr(""); }} aria-pressed={k === mode}>
            <b>{l}</b><span>{d}</span>
          </button>
        ))}
      </div>
      <div className="card">
        {mode === "auto" ? (
          <>
            {rangeFields}
            <div className="hint">Jumlah klip maksimal dan durasi (30-90 dtk) diatur di Pengaturan &gt; Pilih klip. AI boleh memberi lebih sedikit bila momen bagus tidak cukup.</div>
          </>
        ) : null}
        {mode === "guided" ? (
          <>
            <div className="field">
              <label className="f" htmlFor="hint">Petunjuk untuk AI</label>
              <textarea id="hint" className="plain" value={hint} onChange={(e) => setHint(e.target.value)} style={{ minHeight: 90 }}
                placeholder="mis. cari bagian yang membahas biaya buka unit" />
            </div>
            <div className="row small muted" style={{ marginBottom: 14 }}>Contoh: {EXAMPLES.map((x) => <button key={x} className="btn sm" onClick={() => setHint(x)}>{x}</button>)}</div>
            {rangeFields}
          </>
        ) : null}
        {mode === "manual" ? (
          <>
            <div className="field">
              <label className="f" htmlFor="man">Rentang waktu (satu klip per baris)</label>
              <textarea id="man" value={manual} onChange={(e) => setManual(e.target.value)} style={{ minHeight: 90 }} placeholder={"06:52 - 07:55\n03:19 - 03:56"} />
            </div>
            <div className="hint">{manualLines.length} klip terbaca. Batas klip digeser ke awal/akhir kalimat terdekat. AI hanya menulis judul, caption, dan teaser.</div>
          </>
        ) : null}
        {mode === "requests" ? (
          <>
            <div className="row between" style={{ marginBottom: 6 }}>
              <label className="f" htmlFor="req" style={{ margin: 0 }}>Tempel daftar dari tim</label>
              <button className="btn sm" onClick={() => copyText(template(p.name, p.duration)).then(() => toast("Template disalin. Kirim ke tim lewat WhatsApp."))}>
                Salin template untuk tim
              </button>
            </div>
            <textarea id="req" value={req} onChange={(e) => { setReq(e.target.value); setCheck(null); }} style={{ minHeight: 170 }}
              placeholder={template(p.name, p.duration, 2)} />
            <div className="hint">Format 00:00:00 dari template, atau teks lama (mis. "11.55-13.26" lalu judul di baris berikutnya). Judul tim dipakai apa adanya.</div>
            <button className="btn" style={{ marginTop: 10 }} disabled={!req.trim()} onClick={doCheck}>Periksa daftar</button>
            {check ? (
              <div style={{ marginTop: 14 }}>
                <div className="tablewrap">
                  <table>
                    <thead><tr><th>#</th><th>Rentang</th><th>Judul (dipakai apa adanya)</th><th>Catatan</th></tr></thead>
                    <tbody>
                      {check.requests.map((r, i) => (
                        <tr key={i}>
                          <td>{i + 1}</td><td>{fmt(r.start)} - {fmt(r.end)}</td><td>{r.title || <span className="muted">(dibuat AI)</span>}</td>
                          <td>{r.notes.length ? r.notes.map((n) => <span key={n} className="pill warn" style={{ marginRight: 4 }}>{n}</span>) : <span className="pill ok">OK</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {check.warnings.map((w) => <div key={w} className="note warn" style={{ marginTop: 6 }}>{w}</div>)}
                <p className="hint">{check.requests.length} klip akan dibuat; rentang disesuaikan ke batas kalimat terdekat.</p>
              </div>
            ) : null}
          </>
        ) : null}
        {err ? <div className="note warn" style={{ marginTop: 12 }}>{err}</div> : null}
      </div>
      <div className="sticky">
        <div className="card">
          <span className="small muted">
            {aiBusy ? `Sedang berjalan: ${aiBusy.title}. Permintaan baru akan menunggu giliran.` :
              mode === "auto" || mode === "guided" ? "Hasil AI menggantikan kandidat AI sebelumnya; klip manual tetap disimpan." :
                "Klip baru ditambahkan ke kandidat yang sudah ada."}
          </span>
          <button className="btn pri" disabled={busy || (mode === "guided" && !hint.trim()) || (mode === "requests" && !req.trim()) || (mode === "manual" && !manualLines.length)} onClick={run}>
            {mode === "requests" ? "Buat klip dari daftar" : mode === "manual" ? `Buat ${manualLines.length || ""} klip` : "Cari klip"} &rarr;
          </button>
        </div>
      </div>
    </>
  );
}
