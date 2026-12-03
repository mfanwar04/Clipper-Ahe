// Pengaturan > Pemakaian AI: biaya AI per bulan/proyek/panggilan, kurs USD->Rp, dan daftar harga (clipper/usage.py).
import { useState } from "react";
import { api, PriceRow, UsageCall, UsageReport, UsageTotal } from "../api";
import { dec, getLang, locale, t } from "../i18n";
import { useApp } from "../state";
import { cleanName, useLoad } from "../util";

const kindName = (k: string): string => ({
  select: t("Pilih klip", "Finding clips"),
  teaser: t("Teaser & judul", "Teaser & title"),
  judge: t("Juri teaser", "Teaser judge"),
  meta: t("Judul & caption klip manual", "Manual clip title & caption"),
  fix: t("Periksa transkrip", "Transcript check"),
  transcribe: t("Transkripsi lewat internet", "Transcription over the internet"),
  other: t("Lainnya", "Other"),
}[k] ?? k);

const thisMonth = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

const monthName = (m: string) => {
  if (!m) return t("Semua bulan", "All months");
  const [y, mo] = m.split("-").map(Number);
  return new Date(y, mo - 1, 1).toLocaleDateString(locale(), { month: "long", year: "numeric" });
};

const day = (iso: string | null | undefined) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" }) : "";

const rp = (v: number | null | undefined) =>
  v == null ? "-" : "Rp" + Math.round(v).toLocaleString(locale());

const usd = (v: number | null | undefined) => {
  if (v == null) return "-";
  const digits = v === 0 ? 2 : v < 0.01 ? 4 : v < 1 ? 3 : 2;
  return "$" + v.toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });
};

const num = (v: number) => Math.round(v).toLocaleString(locale());

function tokens(c: { input_tokens: number; output_tokens: number; audio_seconds: number }) {
  if (c.audio_seconds && !c.input_tokens) return `${dec(c.audio_seconds / 60)} ${t("menit audio", "audio min")}`;
  return `${num(c.input_tokens)} / ${num(c.output_tokens)}`;
}

function Totals({ rows, label, name }: { rows: (UsageTotal & Record<string, any>)[]; label: string; name: (r: any) => string }) {
  if (!rows.length) return null;
  return (
    <div className="tablewrap"><table>
      <thead><tr><th>{label}</th><th>{t("Panggilan", "Calls")}</th><th>{t("Token masuk / keluar", "Tokens in / out")}</th><th style={{ textAlign: "right" }}>USD</th><th style={{ textAlign: "right" }}>Rupiah</th></tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i}>
          <td>{name(r)}</td><td>{r.calls}</td><td>{tokens(r)}</td>
          <td style={{ textAlign: "right" }}>{usd(r.usd)}{r.unpriced ? " *" : ""}</td>
          <td style={{ textAlign: "right" }}><b>{rp(r.idr)}</b></td>
        </tr>
      ))}</tbody>
    </table></div>
  );
}

function Prices({ prices, onSave, toast }: { prices: PriceRow[]; onSave: (changed: Record<string, Record<string, number>>) => Promise<void>; toast: (m: string) => void }) {
  const [adding, setAdding] = useState({ model: "", input: "", output: "" });
  const priceOf = (p: PriceRow): Record<string, number> =>
    p.minute != null ? { minute: p.minute } : { input: p.input ?? 0, output: p.output ?? 0 };
  const changed = (): Record<string, Record<string, number>> =>
    Object.fromEntries(prices.filter((p) => p.changed).map((p) => [p.model, priceOf(p)]));
  const parse = (s: string) => Number(s.trim().replace(",", "."));

  const edit = (p: PriceRow, field: "input" | "output" | "minute") => (e: React.FocusEvent<HTMLInputElement>) => {
    const v = parse(e.target.value);
    if (!Number.isFinite(v) || v < 0) { e.target.value = String(p[field] ?? 0); toast(t("Isi angka 0 atau lebih", "Enter a number of 0 or more")); return; }
    if (v === p[field]) return;
    onSave({ ...changed(), [p.model]: { ...priceOf(p), [field]: v } });
  };
  const reset = (model: string) => {
    const c = changed();
    delete c[model];
    onSave(c);
  };
  const add = () => {
    const model = adding.model.trim(), i = parse(adding.input), o = parse(adding.output);
    if (!model || !Number.isFinite(i) || !Number.isFinite(o) || i < 0 || o < 0) return;
    onSave({ ...changed(), [model]: { input: i, output: o } }).then(() => setAdding({ model: "", input: "", output: "" }));
  };
  const cell = (p: PriceRow, field: "input" | "output" | "minute") => (
    <input key={`${p.model}-${field}-${p[field]}`} type="text" inputMode="decimal" style={{ width: 90 }}
      defaultValue={String(p[field] ?? 0).replace(".", getLang() === "id" ? "," : ".")} onBlur={edit(p, field)} aria-label={`${p.model} ${field}`} />
  );

  return (
    <>
      <div className="tablewrap"><table>
        <thead><tr><th>Model</th><th>{t("Harga (USD)", "Price (USD)")}</th><th /></tr></thead>
        <tbody>{prices.map((p) => (
          <tr key={p.model}>
            <td>{p.model}{p.changed ? <span className="pill" style={{ marginLeft: 6 }}>{p.builtin ? t("diubah", "changed") : t("ditambahkan", "added")}</span> : null}</td>
            <td>{p.minute != null
              ? <>{cell(p, "minute")} {t("per menit audio", "per audio minute")}</>
              : <>{t("masuk", "in")} {cell(p, "input")} &nbsp; {t("keluar", "out")} {cell(p, "output")} <span className="muted">{t("per 1 juta token", "per 1 million tokens")}</span></>}</td>
            <td>{p.changed ? <button className="btn sm" onClick={() => reset(p.model)}>{p.builtin ? t("Kembalikan", "Reset") : t("Hapus", "Remove")}</button> : null}</td>
          </tr>
        ))}
          <tr>
            <td><input type="text" placeholder={t("nama model baru", "new model name")} value={adding.model} onChange={(e) => setAdding({ ...adding, model: e.target.value })} /></td>
            <td>{t("masuk", "in")} <input type="text" inputMode="decimal" style={{ width: 90 }} value={adding.input} onChange={(e) => setAdding({ ...adding, input: e.target.value })} aria-label="input" />
              &nbsp; {t("keluar", "out")} <input type="text" inputMode="decimal" style={{ width: 90 }} value={adding.output} onChange={(e) => setAdding({ ...adding, output: e.target.value })} aria-label="output" /></td>
            <td><button className="btn sm" onClick={add} disabled={!adding.model.trim()}>{t("Tambah", "Add")}</button></td>
          </tr>
        </tbody>
      </table></div>
      <div className="hint" style={{ marginTop: 6 }}>{t(
        "Harga bawaan diambil dari halaman harga resmi tiap penyedia dan ikut diperbarui saat app di-update. Mengubah harga hanya berlaku untuk panggilan berikutnya; catatan lama tetap.",
        "Built-in prices come from each provider's official pricing page and are refreshed when the app is updated. A changed price only applies to later calls; earlier records stay as they are.")}</div>
    </>
  );
}

export function UsageTab() {
  const { toast, version } = useApp();
  const [month, setMonth] = useState(thisMonth());
  const [showAll, setShowAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const { data, error, reload, setData } = useLoad<UsageReport>(() => api.usage(month), [month, version("")]);

  const refreshRate = async () => {
    setBusy(true);
    try {
      const r = await api.refreshRate();
      if (data) setData({ ...data, rate: r });
      toast(r.error ? t("Kurs tidak bisa diambil (tidak ada internet?). Kurs terakhir tetap dipakai.", "Could not get the exchange rate (no internet?). The last rate is still used.")
        : t("Kurs diperbarui", "Exchange rate updated"));
    } catch (e: any) { toast(e.message); }
    setBusy(false);
  };
  const savePrices = async (prices: Record<string, Record<string, number>>) => {
    try {
      await api.saveSettings({ usage: { prices } });
      toast(t("Harga disimpan", "Prices saved"));
      reload();
    } catch (e: any) { toast(e.message); }
  };

  if (error) return <div className="note warn">{error}</div>;
  if (!data) return <p className="muted">{t("Memuat...", "Loading...")}</p>;
  const { rate, total } = data;
  const months = Array.from(new Set([thisMonth(), ...data.months.map((m) => m.month), month].filter(Boolean))).sort().reverse();
  const calls: UsageCall[] = showAll ? data.calls : data.calls.slice(0, 50);
  const projName = (p: string) => (p ? cleanName(data.project_names[p] ?? p) : t("(tanpa proyek)", "(no project)"));

  return (
    <>
      <div className="setrow">
        <div>
          <b>{t("Kurs dolar", "Dollar exchange rate")}: {rp(rate.rate)} {t("per", "per")} USD</b>
          <div className="hint">
            {rate.source === "default"
              ? t("Kurs perkiraan bawaan app: kurs asli belum pernah berhasil diambil (butuh internet).", "The app's built-in estimate: the real rate has not been fetched yet (needs internet).")
              : t(`Kurs tanggal ${day(rate.date)} dari ${rate.source}. Diperbarui otomatis sekali sehari; tanpa internet memakai kurs terakhir.`,
                  `Rate of ${day(rate.date)} from ${rate.source}. Updated automatically once a day; without internet the last rate is used.`)}
            {" "}{t("Hanya kurs yang diminta; tidak ada data Anda yang dikirim.", "Only the rate is requested; none of your data is sent.")}
          </div>
        </div>
        <div className="ctl"><button className="btn" onClick={refreshRate} disabled={busy}>{busy ? t("Mengambil...", "Fetching...") : t("Perbarui kurs", "Update rate")}</button></div>
      </div>

      <div className="row" style={{ gap: 10, alignItems: "center", margin: "16px 0 8px", flexWrap: "wrap" }}>
        <select style={{ width: "auto" }} value={month} onChange={(e) => { setMonth(e.target.value); setShowAll(false); }} aria-label={t("Bulan", "Month")}>
          {months.map((m) => <option key={m} value={m}>{monthName(m)}</option>)}
          <option value="">{monthName("")}</option>
        </select>
        <a className="btn" href={api.usageCsvUrl(month)} download>{t("Unduh CSV", "Download CSV")}</a>
      </div>

      <div className="card" style={{ margin: "8px 0 16px" }}>
        <div className="muted small">{t("Perkiraan biaya AI", "Estimated AI cost")}: {monthName(month)}</div>
        <div style={{ fontSize: 28, fontWeight: 700 }}>{rp(total.idr)}</div>
        <div className="muted">{usd(total.usd)} | {total.calls} {t("panggilan", total.calls === 1 ? "call" : "calls")}</div>
        {total.unpriced ? <div className="hint">* {t(`${total.unpriced} panggilan memakai model yang harganya belum diketahui (tidak dihitung). Tambahkan harganya di bawah.`, `${total.unpriced} ${total.unpriced === 1 ? "call" : "calls"} used a model with no known price (not counted). Add its price below.`)}</div> : null}
        <div className="hint" style={{ marginTop: 6 }}>{t(
          "Perkiraan dari jumlah token dan harga resmi; tagihan asli bisa sedikit berbeda. Rupiah memakai kurs pada hari panggilan.",
          "Estimated from token counts and official prices; the actual bill may differ slightly. Rupiah uses the rate on the day of each call.")}</div>
      </div>

      {data.calls.length === 0 ? (
        <p className="muted">{t("Belum ada pemakaian AI di bulan ini.", "No AI usage this month yet.")}</p>
      ) : (
        <>
          <h3>{t("Per proyek", "By project")}</h3>
          <Totals rows={data.projects} label={t("Proyek", "Project")} name={(r) => projName(r.project)} />
          <h3 style={{ marginTop: 16 }}>{t("Per jenis", "By kind")}</h3>
          <Totals rows={data.kinds} label={t("Jenis", "Kind")} name={(r) => kindName(r.kind)} />
          <h3 style={{ marginTop: 16 }}>{t("Setiap panggilan", "Every call")}</h3>
          <div className="tablewrap"><table>
            <thead><tr>
              <th>{t("Waktu", "Time")}</th><th>{t("Proyek", "Project")}</th><th>{t("Jenis", "Kind")}</th><th>Model</th>
              <th>{t("Token masuk / keluar", "Tokens in / out")}</th><th>{t("Lama", "Took")}</th>
              <th style={{ textAlign: "right" }}>USD</th><th style={{ textAlign: "right" }}>Rupiah</th>
            </tr></thead>
            <tbody>{calls.map((c, i) => (
              <tr key={i} style={c.ok === false ? { opacity: 0.7 } : undefined}>
                <td>{new Date(c.time).toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</td>
                <td>{projName(c.project)}</td>
                <td>{kindName(c.kind)}{c.ok === false ? <span className="muted"> ({t("gagal, tetap ditagih", "failed, still billed")})</span> : null}</td>
                <td>{c.model}</td><td>{tokens(c)}</td><td>{dec(c.seconds ?? 0)} {t("dtk", "s")}</td>
                <td style={{ textAlign: "right" }}>{usd(c.usd)}</td><td style={{ textAlign: "right" }}>{rp(c.idr)}</td>
              </tr>
            ))}</tbody>
          </table></div>
          {data.calls.length > calls.length ? (
            <button className="btn sm" style={{ marginTop: 8 }} onClick={() => setShowAll(true)}>{t(`Tampilkan semua (${data.calls.length})`, `Show all (${data.calls.length})`)}</button>
          ) : null}
        </>
      )}

      <h3 style={{ marginTop: 20 }}>{t("Daftar harga", "Price list")}</h3>
      <div className="hint" style={{ marginBottom: 8 }}>{t(
        `AI yang dipakai sekarang: ${data.models.provider} ${data.models.llm}.`,
        `AI in use now: ${data.models.provider} ${data.models.llm}.`)}</div>
      <Prices prices={data.prices} onSave={savePrices} toast={toast} />
    </>
  );
}
