// Pengaturan dasar. Hanya nilai yang diubah yang dikirim ke server (server menyimpan perubahan saja).
import { useState } from "react";
import { api, RemotionStatus, Settings as S, YtdlpStatus } from "../api";
import { FontPicker } from "../components/FontPicker";
import { Later } from "../components/Modal";
import { line } from "../components/Queue";
import { openReport } from "../components/Report";
import { jobText, LangPref, locale, t } from "../i18n";
import { isActive, useApp } from "../state";
import { clsx, useLoad } from "../util";
import { MusicTab } from "./MusicTab";
import { PresetTab } from "./PresetTab";
import { SystemTab } from "./SystemTab";
import { UpdateTab } from "./UpdateTab";
import { UsageTab } from "./UsageTab";

type Tab = "ai" | "brand" | "pilih" | "judul" | "subtitle" | "preset" | "musik" | "export" | "transkripsi" | "pemakaian" | "sistem" | "update";
const tabs = (): [Tab, string][] => [
  ["ai", t("AI & kunci API", "AI & API keys")], ["brand", t("Profil brand", "Brand profile")], ["pilih", t("Pilih klip", "Finding clips")], ["judul", t("Judul & teaser", "Title & teaser")],
  ["subtitle", t("Subtitle", "Subtitles")], ["preset", t("Preset gaya", "Style presets")], ["musik", t("Musik", "Music")], ["export", t("Export", "Export")], ["transkripsi", t("Transkripsi & kamus", "Transcription & dictionary")],
  ["pemakaian", t("Pemakaian AI", "AI usage")], ["sistem", t("Laptop ini", "This laptop")], ["update", t("Update app", "App updates")],
];

const keyList = (): [string, string, string][] => [
  ["anthropic", "Anthropic (Claude)", "console.anthropic.com"],
  ["openai", "OpenAI", "platform.openai.com"],
  ["gemini", "Google Gemini", "aistudio.google.com"],
  ["groq", t("Groq (transkripsi lewat internet)", "Groq (transcription over the internet)"), "console.groq.com"],
];

export function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="setrow">
      <div><b>{label}</b>{hint ? <div className="hint">{hint}</div> : null}</div>
      <div className="ctl">{children}</div>
    </div>
  );
}

// Pengaturan > Update yt-dlp: versi terpasang, tombol perbarui (pekerjaan antrian "ytdlp"), hasil terakhir.
function YtdlpRow() {
  const { jobs, addJob, toast, version } = useApp();
  const { data, reload } = useLoad<YtdlpStatus>(api.ytdlp, [version("")]);
  const running = jobs.find((j) => j.kind === "ytdlp" && isActive(j)) ?? (data?.job && isActive(data.job) ? data.job : null);
  const last = data?.last;
  const res = (last?.result ?? {}) as { before?: string | null; after?: string | null; updated?: boolean };
  const start = async () => {
    try {
      addJob(await api.updateYtdlp());
      toast(t("Update yt-dlp masuk antrian", "yt-dlp update added to the queue"));
      reload();
    } catch (e: any) { toast(e.message); }
  };
  const hint = t("Pengunduh link YouTube. YouTube sering berubah: perbarui bila unduhan link gagal.", "The YouTube link downloader. YouTube changes often: update it when a link download fails.");
  return (
    <div className="setrow">
      <div>
        <b>{t("Update yt-dlp", "Update yt-dlp")}</b>
        <div className="hint">
          {hint}{" "}
          {data ? (data.version ? <>{t("Versi sekarang", "Current version")}: <b>{data.version}</b>.</> : t("yt-dlp belum terpasang.", "yt-dlp is not installed.")) : null}
          {!running && last?.status === "done" && res.after ? <> {res.updated
            ? t(`Terakhir diperbarui dari ${res.before ?? "?"} ke ${res.after}`, `Last updated from ${res.before ?? "?"} to ${res.after}`)
            : t(`Terakhir dicek: sudah versi terbaru`, `Last check: already the latest version`)} ({new Date((last.finished ?? 0) * 1000).toLocaleString(locale())}).</> : null}
        </div>
        {!running && last?.status === "failed" ? <div className="note warn" style={{ marginTop: 8 }}>{last.error}</div> : null}
      </div>
      <div className="ctl">
        {running
          ? <span className="muted">{jobText(running.step) || jobText(running.title)}<br />{line(running)}</span>
          : <button className="btn sm" onClick={start}>{t("Perbarui sekarang", "Update now")}</button>}
      </div>
    </div>
  );
}

// Pengaturan > Subtitle > Mesin: ASS (cepat) atau Remotion (motion graphics, perlu dipasang sekali).
type MotionTemplate = "pill" | "spring" | "sweep" | "bigword" | "underline" | "card";

function RemotionRow({ engine, setEngine, template, setTemplate }: {
  engine: "ass" | "remotion"; setEngine: (v: "ass" | "remotion") => void;
  template: MotionTemplate; setTemplate: (v: MotionTemplate) => void;
}) {
  const { jobs, addJob, toast, version } = useApp();
  const { data, reload } = useLoad<RemotionStatus>(api.remotion, [version("")]);
  const running = jobs.find((j) => j.kind === "remotion" && isActive(j)) ?? (data?.job && isActive(data.job) ? data.job : null);
  const start = async () => {
    try {
      addJob(await api.setupRemotion());
      toast(t("Pemasangan Remotion masuk antrian (2-5 menit)", "Remotion setup added to the queue (2-5 minutes)"));
      reload();
    } catch (e: any) { toast(e.message); }
  };
  const failed = !running && data?.last?.status === "failed" ? data.last : null;
  return (
    <>
      <Row label={t("Mesin subtitle", "Subtitle engine")} hint={t(
        "Biasa = cepat. Motion graphics (Remotion) = kata memantul seperti pegas dan sorotan kotak bersudut bulat, tetapi render subtitle sekitar 6x lebih lama (klip 35 detik: +40 detik). Judul tetap sama.",
        "Standard = fast. Motion graphics (Remotion) = words bounce like a spring and a rounded highlight box, but subtitle rendering takes about 6x longer (35-second clip: +40 seconds). The title stays the same.")}>
        <Choice label={t("Mesin subtitle", "Subtitle engine")} value={engine} set={setEngine}
          options={[["ass", t("Biasa (cepat)", "Standard (fast)")], ["remotion", t("Motion graphics (Remotion)", "Motion graphics (Remotion)")]]} />
      </Row>
      {engine === "remotion" ? (
        <Row label={t("Gaya Remotion", "Remotion style")} hint={t(
          "Pil = kotak sorot di kata yang diucapkan. Pegas = kata memantul. Sapuan karaoke = warna mengisi kata. Kata besar = satu kata besar bergantian warna. Garis bawah neon = garis menyala. Kartu gradasi = kartu ungu-oranye.",
          "Pill = highlight box on the spoken word. Spring = words bounce. Karaoke sweep = colour fills the word. Big word = one large word in alternating colours. Neon underline = glowing line. Gradient card = purple-orange card.")}>
          <Choice label={t("Gaya Remotion", "Remotion style")} value={template} set={setTemplate}
            options={[["pill", t("Pil", "Pill")], ["spring", t("Pegas", "Spring")], ["sweep", t("Sapuan karaoke", "Karaoke sweep")],
              ["bigword", t("Kata besar", "Big word")], ["underline", t("Garis bawah neon", "Neon underline")],
              ["card", t("Kartu gradasi", "Gradient card")]]} />
        </Row>
      ) : null}
      {engine === "remotion" ? (
        <div className="setrow">
          <div>
            <b>Remotion</b>
            <div className="hint">
              {data?.installed
                ? (data.needs_update
                  ? t("Terpasang, tetapi versi app baru membawa perubahan subtitle. Perbarui agar dipakai.", "Installed, but the new app version changed the subtitles. Update to use them.")
                  : t(`Terpasang (Node.js ${data.node_version ?? "?"}).`, `Installed (Node.js ${data.node_version ?? "?"}).`))
                : t("Belum terpasang. Dipasang sekali di laptop ini (unduh sekitar 250 MB). Sebelum terpasang, klip dirender dengan subtitle biasa.",
                  "Not installed yet. Set up once on this laptop (about 250 MB download). Until then, clips are rendered with standard subtitles.")}
              {" "}{t("Lisensi Remotion gratis hanya untuk individu dan perusahaan sampai 3 orang; selebihnya perlu lisensi perusahaan dari remotion.dev.",
                "Remotion's licence is free only for individuals and companies of up to 3 people; larger ones need a company licence from remotion.dev.")}
            </div>
            {failed ? <div className="note warn" style={{ marginTop: 8 }}>{failed.error}</div> : null}
          </div>
          <div className="ctl">
            {running
              ? <span className="muted">{jobText(running.step) || jobText(running.title)}<br />{line(running)}</span>
              : !data?.installed || data.needs_update
                ? <button className="btn sm" onClick={start}>{data?.installed ? t("Perbarui", "Update") : t("Pasang Remotion", "Set up Remotion")}</button>
                : null}
          </div>
        </div>
      ) : null}
    </>
  );
}

// Pratinjau gaya (issue #66): satu gambar dari server, dibuat ulang setiap pengaturan tampilan berubah.
function LookPreview({ s, part }: { s: S; part: "title" | "subtitle" }) {
  const stamp = JSON.stringify([s.hook, s.subtitle, s.export.aspect]);
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [shown, setShown] = useState(stamp);
  if (shown !== stamp) { setShown(stamp); setState("loading"); }
  const src = `/api/preview/look.jpg?part=${part}&v=${hash(stamp)}`;
  return (
    <div className="look-preview">
      <img src={src} alt={part === "title" ? t("Pratinjau judul", "Title preview") : t("Pratinjau subtitle", "Subtitle preview")}
        onLoad={() => setState("ok")} onError={() => setState("error")} style={{ opacity: state === "loading" ? 0.5 : 1 }} />
      <div className="hint">
        {state === "error" ? t("Pratinjau gagal dibuat.", "The preview could not be made.")
          : t("Contoh dari proyek terakhir. Saat render, posisi menyesuaikan wajah.", "A sample from your latest project. When rendering, the position moves away from faces.")}
      </div>
    </div>
  );
}

// Set efek suara (issue #70): pilihan + tombol dengarkan contoh (swish, swish, whoosh, hit).
const sfxSets = (): [string, string][] => [
  ["classic", t("Klasik", "Classic")], ["soft", t("Lembut", "Soft")], ["punchy", t("Tegas", "Punchy")],
  ["digital", t("Digital", "Digital")], ["cinematic", t("Sinematik", "Cinematic")],
];

function SfxChoice({ value, set }: { value: string; set: (v: string) => void }) {
  const [playing, setPlaying] = useState<string | null>(null);
  const play = (k: string) => {
    const a = new Audio(`/api/preview/sfx.wav?set=${k}&v=${Date.now()}`);
    setPlaying(k);
    a.onended = a.onerror = () => setPlaying(null);
    a.play().catch(() => setPlaying(null));
  };
  return (
    <div className="sfx-sets">
      {sfxSets().map(([k, label]) => (
        <div key={k} className={clsx("sfx-set", k === value && "on")}>
          <label>
            <input type="radio" name="sfx_set" checked={k === value} onChange={() => set(k)} /> {label}
          </label>
          <button className="btn sm ghost" onClick={() => play(k)} disabled={playing !== null} aria-label={t(`Dengarkan ${label}`, `Listen to ${label}`)}>
            {playing === k ? t("Diputar...", "Playing...") : t("Dengarkan", "Listen")}
          </button>
        </div>
      ))}
    </div>
  );
}

// Pratinjau video (issue #68): dibuat saat tombol ditekan, memakai pengaturan tersimpan.
function VideoPreview() {
  const { toast } = useApp();
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const make = async () => {
    setBusy(true);
    try {
      setUrl((await api.previewVideo()).url);
    } catch (e: any) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="look-preview">
      {url ? <video key={url} src={url} controls autoPlay playsInline /> : null}
      <button className="btn sm" disabled={busy} onClick={make}>
        {busy ? t("Membuat contoh...", "Making the sample...") : url ? t("Buat ulang dengan pengaturan sekarang", "Remake with current settings") : t("Putar contoh", "Play a sample")}
      </button>
    </div>
  );
}

function hash(text: string): number {
  let h = 0;
  for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) | 0;
  return h >>> 0;
}

function Colour({ value, set, label }: { value: string; set: (v: string) => void; label: string }) {
  return (
    <label className="row" style={{ flexWrap: "nowrap", gap: 6 }}>
      <input type="color" value={value} onChange={(e) => set(e.target.value)} aria-label={label} />
      <span className="hint" style={{ margin: 0 }}>{label}</span>
    </label>
  );
}

export function Switch({ on, set, label }: { on: boolean; set: (v: boolean) => void; label: string }) {
  return (
    <label className="sw" title={label}>
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} aria-label={label} /><i />
    </label>
  );
}

export function Choice<T extends string>({ value, set, options, label }: { value: T; set: (v: T) => void; options: [T, string][]; label: string }) {
  return (
    <select value={value} onChange={(e) => set(e.target.value as T)} aria-label={label}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );
}

type ModelChoice = { id: string; label: string; input: number | null; output: number | null };

const usd = (v: number) => `$${v.toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** Pilihan model untuk penyedia AI yang dipilih + "Lainnya" untuk mengetik nama model sendiri. */
function ModelRow({ s, set }: { s: S; set: (v: string) => void }) {
  const provider: string = s.llm.provider;
  const current: string = s.llm[`${provider}_model`];
  const list: ModelChoice[] = s.models?.[provider] ?? [];
  const known = list.find((m) => m.id === current);
  const [other, setOther] = useState(false);
  const typing = other || !known;
  const p: { input?: number | null; output?: number | null } | null = known ?? s.model_prices?.[current] ?? null;
  const price = p != null && p.input != null && p.output != null
    ? t(`Tarif ${usd(p.input)} masuk / ${usd(p.output)} keluar per 1 juta token.`,
        `Price ${usd(p.input)} in / ${usd(p.output)} out per 1 million tokens.`)
    : t("Tarif model ini belum ada di app: biayanya tercatat \"belum ada tarif\" di Pemakaian AI.",
        "The app has no price for this model: its cost shows as \"unpriced\" in AI usage.");
  return (
    <Row label="Model" hint={typing
      ? t("Ketik nama model persis seperti di dokumentasi penyedia, lalu klik di luar kotak. ", "Type the model name exactly as in the provider's documentation, then click outside the box. ") + (known ? "" : price)
      : price}>
      <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
        <select value={typing ? "__other" : current} aria-label="Model" key={provider}
          onChange={(e) => {
            if (e.target.value === "__other") { setOther(true); return; }
            setOther(false);
            if (e.target.value !== current) set(e.target.value);
          }}>
          {list.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
          <option value="__other">{t("Lainnya (ketik nama model)...", "Other (type a model name)...")}</option>
        </select>
        {typing ? (
          <input type="text" key={`${provider}-${current}`} defaultValue={known ? "" : current} aria-label={t("Nama model", "Model name")}
            placeholder={t("nama model", "model name")}
            onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== current) { set(v); setOther(false); } }} />
        ) : null}
      </div>
    </Row>
  );
}

export function SettingsPage({ tab }: { tab?: string }) {
  const { go, toast, setLang } = useApp();
  const { data: s, error, setData, reload } = useLoad(api.settings, []);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [dict, setDict] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const [logoVer, setLogoVer] = useState(() => Date.now());
  const TABS = tabs();
  const cur: Tab = TABS.some(([k]) => k === tab) ? (tab as Tab) : "ai";

  const save = async (patch: S, msg = t("Disimpan", "Saved")) => {
    try {
      setData(await api.saveSettings(patch));
      toast(msg);
    } catch (e: any) {
      toast(e.message);
    }
  };
  const set = (section: string, key: string) => (value: unknown) => save({ [section]: { [key]: value } });
  const num = (section: string, key: string, min: number, max: number) => (e: React.FocusEvent<HTMLInputElement>) => {
    const v = Number(e.target.value.replace(",", "."));
    if (!Number.isFinite(v) || v < min || v > max) { toast(t(`Isi angka ${min} sampai ${max}`, `Enter a number from ${min} to ${max}`)); e.target.value = String(s?.[section]?.[key]); return; }
    if (v !== s?.[section]?.[key]) set(section, key)(v);
  };

  if (error) return <div className="note warn">{error}</div>;
  if (!s) return <p className="muted">{t("Memuat pengaturan...", "Loading settings...")}</p>;
  const dictText = dict ?? Object.entries(s.transcription.replacements as Record<string, string>).map(([a, b]) => `${a} = ${b}`).join("\n");

  return (
    <>
      <h1>{t("Pengaturan", "Settings")}</h1>
      <p className="sub">{t("Perubahan langsung disimpan dan dipakai untuk pekerjaan berikutnya. Yang tidak diubah tetap mengikuti bawaan app.", "Changes are saved straight away and used for the next job. Anything you have not changed follows the app defaults.")}</p>
      <div className="tabs" role="tablist">
        {TABS.map(([k, l]) => (
          <button key={k} className={clsx("tab", k === cur && "on")} role="tab" aria-selected={k === cur} onClick={() => go(`/pengaturan/${k}`)}>{l}</button>
        ))}
      </div>
      <div className="card">
        {cur === "ai" ? (
          <>
            <Row label={t("AI yang dipakai", "AI provider")} hint={t("Untuk memilih klip, menulis judul, caption, dan teaser.", "Used to choose clips and write titles, captions and teasers.")}>
              <Choice label="AI" value={s.llm.provider} set={set("llm", "provider")}
                options={[["anthropic", "Claude (Anthropic)"], ["openai", "OpenAI"], ["gemini", "Gemini"]]} />
            </Row>
            <ModelRow s={s} set={set("llm", `${s.llm.provider}_model`)} />
            {keyList().map(([k, label, where]) => {
              const st = s.api_keys[k] as { set: boolean; hint: string };
              return (
                <Row key={k} label={`${t("Kunci API", "API key:")} ${label}`} hint={st.set ? t(`Tersimpan (${st.hint}). Kunci tidak pernah ditampilkan utuh.`, `Saved (${st.hint}). The key is never shown in full.`) : t(`Belum diisi. Dapatkan di ${where}.`, `Not set. Get one at ${where}.`)}>
                  <div className="row" style={{ flexWrap: "nowrap" }}>
                    <input type="password" autoComplete="off" value={keys[k] ?? ""} placeholder={st.set ? t("ganti kunci...", "replace key...") : t("tempel kunci...", "paste key...")}
                      onChange={(e) => setKeys({ ...keys, [k]: e.target.value })} aria-label={`${t("Kunci API", "API key:")} ${label}`} />
                    <button className="btn sm" disabled={!keys[k]?.trim()} onClick={() => { save({ api_keys: { [k]: keys[k].trim() } }, t("Kunci API disimpan", "API key saved")); setKeys({ ...keys, [k]: "" }); }}>{t("Simpan", "Save")}</button>
                    {st.set ? <button className="btn sm ghost" onClick={() => confirm(t(`Hapus kunci API ${label}?`, `Delete the ${label} API key?`)) && save({ api_keys: { [k]: "" } }, t("Kunci API dihapus", "API key deleted"))}>{t("Hapus", "Delete")}</button> : null}
                  </div>
                </Row>
              );
            })}
            <Row label={t("Bahasa caption & hashtag", "Caption & hashtag language")} hint={t("Terpisah dari bahasa tampilan app.", "Separate from the app's display language.")}>
              <Choice label={t("Bahasa caption", "Caption language")} value={s.selection.metadata_language} set={set("selection", "metadata_language")}
                options={[["auto", t("Ikuti bahasa video", "Same as the video")], ["id", t("Indonesia", "Indonesian")], ["en", t("Inggris", "English")]]} />
            </Row>
            <Row label={t("Pemakaian & biaya AI", "AI usage & cost")}><Later what={t("Kiriman A: catat token dan biaya per panggilan AI, total per bulan dan per proyek", "Release A: tokens and cost per AI call, totals per month and per project")} /></Row>
          </>
        ) : null}
        {cur === "pilih" ? (
          <>
            <Row label={t("Jumlah klip maksimal", "Maximum number of clips")} hint={t("Mode Otomatis dan Arahan.", "Automatic and Guided modes.")}>
              <input type="number" min={1} max={30} defaultValue={s.selection.max_clips} onBlur={num("selection", "max_clips", 1, 30)} />
            </Row>
            <Row label={t("Durasi klip minimal (detik)", "Minimum clip length (seconds)")}>
              <input type="number" min={10} max={180} defaultValue={s.selection.min_duration} onBlur={num("selection", "min_duration", 10, 180)} />
            </Row>
            <Row label={t("Durasi klip maksimal (detik)", "Maximum clip length (seconds)")}>
              <input type="number" min={15} max={300} defaultValue={s.selection.max_duration} onBlur={num("selection", "max_duration", 15, 300)} />
            </Row>
            <Row label={t("Tata letak 2 orang", "Two-person layout")} hint={t("Otomatis = gantian pembicara untuk giliran panjang, atas-bawah saat saling sahut.", "Automatic = follow the speaker for long turns, top-and-bottom split for quick exchanges.")}>
              <Choice label={t("Tata letak", "Layout")} value={s.reframe.two_person_layout} set={set("reframe", "two_person_layout")}
                options={[["auto", t("Otomatis", "Automatic")], ["switch", t("Gantian pembicara", "Follow the speaker")], ["stack", t("Atas-bawah", "Top and bottom")]]} />
            </Row>
          </>
        ) : null}
        {cur === "judul" ? (
          <>
            <Row label={t("Teaser di awal klip", "Teaser at the start")} hint={t("Potongan pendek dari bagian lain video sebelum judul.", "Short pieces from elsewhere in the video, before the title.")}>
              <Switch label="Teaser" on={s.hook.spoken} set={set("hook", "spoken")} />
            </Row>
            <Row label={t("Selalu pakai teaser", "Always use a teaser")} hint={t("Bila juri AI menilai semua teaser kurang kuat, tetap pakai yang terbaik.", "If the AI judge rates every teaser as weak, use the best one anyway.")}>
              <Switch label={t("Selalu teaser", "Always teaser")} on={s.hook.always_teaser} set={set("hook", "always_teaser")} />
            </Row>
            <Row label={t("Transisi teaser ke judul", "Teaser-to-title transition")}>
              <Choice label={t("Transisi", "Transition")} value={s.hook.transition} set={set("hook", "transition")} options={[["flash", t("Kilatan putih", "White flash")], ["dip", t("Memudar lewat putih", "Fade through white")], ["black", t("Gelap sesaat", "Dip to black")], ["zoom", t("Zoom masuk", "Zoom in")], ["slide", t("Geser", "Slide")], ["circle", t("Lingkaran membuka", "Circle open")], ["blur", t("Kabur", "Blur")], ["cut", t("Potong langsung", "Straight cut")]]} />
            </Row>
            {s.hook.transition !== "cut" ? (
              <Row label={t("Lama transisi (detik)", "Transition length (seconds)")} hint={t("Bawaan 0,3.", "Default 0.3.")}>
                <input type="number" step={0.05} min={0.1} max={1} key={`fd${s.hook.flash_duration}`} defaultValue={s.hook.flash_duration} onBlur={num("hook", "flash_duration", 0.1, 1)} />
              </Row>
            ) : null}
            <Row label={t("Zoom pelan selama teaser", "Slow zoom during the teaser")} hint={t("1,12 = membesar sampai 112%. 1 = mati.", "1.12 = grows to 112%. 1 = off.")}>
              <input type="number" step={0.02} min={1} max={1.4} key={`pi${s.hook.punch_in}`} defaultValue={s.hook.punch_in} onBlur={num("hook", "punch_in", 1, 1.4)} />
            </Row>
            <Row label={t("Efek suara", "Sound effects")} hint={t("Whoosh di kilatan, hit saat judul muncul.", "A whoosh at the flash, a hit when the title appears.")}>
              <Switch label={t("Efek suara", "Sound effects")} on={s.hook.sfx} set={set("hook", "sfx")} />
            </Row>
            {s.hook.sfx ? (
              <>
                <Row label={t("Set efek suara", "Sound effect set")} hint={t("Semua dibuat oleh app sendiri, bebas lisensi.", "All made by the app itself, no licence needed.")}>
                  <SfxChoice value={s.hook.sfx_set ?? "classic"} set={set("hook", "sfx_set")} />
                </Row>
                <Row label={t("Volume efek suara", "Sound effect volume")} hint={t("1 = normal, 0,5 = pelan, 1,5 = lebih keras. Tetap menyesuaikan kerasnya suara bicara.", "1 = normal, 0.5 = quiet, 1.5 = louder. Still follows how loud the speech is.")}>
                  <input type="number" step={0.1} min={0.1} max={2} key={`sv${s.hook.sfx_volume}`} defaultValue={s.hook.sfx_volume} onBlur={num("hook", "sfx_volume", 0.1, 2)} />
                </Row>
              </>
            ) : null}
            <Row label={t("Judul besar di video", "Big on-screen title")}>
              <Switch label={t("Judul", "Title")} on={s.hook.enabled} set={set("hook", "enabled")} />
            </Row>
            <Row label={t("Lama judul tampil (detik)", "Title shown for (seconds)")}>
              <input type="number" step={0.1} min={1} max={6} defaultValue={s.hook.duration} onBlur={num("hook", "duration", 1, 6)} />
            </Row>
            {s.hook.enabled ? (
              <>
                <Row label={t("Pratinjau judul", "Title preview")}><LookPreview s={s} part="title" /></Row>
                <Row label={t("Animasi judul", "Title animation")}>
                  <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
                    <Choice label={t("Animasi masuk", "Entrance")} value={s.hook.title_in ?? "pop"} set={set("hook", "title_in")}
                      options={[["pop", t("Masuk: menghentak", "In: punch")], ["slide", t("Masuk: naik dari bawah", "In: rise from below")], ["zoom", t("Masuk: membesar", "In: zoom")], ["type", t("Masuk: per kata", "In: word by word")], ["drop", t("Masuk: jatuh", "In: drop")], ["fade", t("Masuk: memudar", "In: fade")]]} />
                    <Choice label={t("Animasi keluar", "Exit")} value={s.hook.title_out ?? "fade"} set={set("hook", "title_out")}
                      options={[["fade", t("Keluar: memudar", "Out: fade")], ["zoom", t("Keluar: membesar", "Out: zoom")], ["shrink", t("Keluar: mengecil", "Out: shrink")], ["none", t("Keluar: langsung hilang", "Out: cut")]]} />
                  </div>
                </Row>
                <Row label={t("Contoh bergerak", "Moving sample")} hint={t("Teaser, transisi, judul dan efek suara seperti hasil render (±2 detik untuk membuat).", "Teaser, transition, title and sound effects as rendered (about 2 seconds to make).")}>
                  <VideoPreview />
                </Row>
                <Row label={t("Gaya judul", "Title style")}>
                  <Choice label={t("Gaya judul", "Title style")} value={s.hook.style ?? "headline"} set={set("hook", "style")}
                    options={[["headline", t("Headline (garis tepi tebal)", "Headline (thick outline)")], ["box", t("Kotak warna", "Colour box")], ["dim", t("Layar digelapkan", "Darkened screen")], ["accent", t("Dua warna", "Two colours")], ["clean", t("Bersih (bayangan lembut)", "Clean (soft shadow)")]]} />
                </Row>
                <Row label={t("Huruf judul", "Title font")}>
                  <FontPicker label={t("Huruf judul", "Title font")} value={s.hook.font} set={set("hook", "font")} sample={t("Kenapa atlet kena jantung?", "Why do athletes get heart attacks?")} />
                </Row>
                <Row label={t("Posisi judul", "Title position")} hint={t("Judul tetap bergeser bila menutupi wajah.", "The title still moves if it would cover a face.")}>
                  <Choice label={t("Posisi judul", "Title position")} value={s.hook.position ?? "center"} set={set("hook", "position")}
                    options={[["center", t("Tengah", "Centre")], ["upper", t("Atas", "Upper")], ["lower", t("Bawah", "Lower")]]} />
                </Row>
                <Row label={t("Ukuran judul", "Title size")} hint={t("Bawaan 165 (pada lebar 1080).", "Default 165 (at 1080 wide).")}>
                  <input type="number" step={5} min={80} max={240} key={`fs${s.hook.font_size}`} defaultValue={s.hook.font_size} onBlur={num("hook", "font_size", 80, 240)} />
                </Row>
                <Row label={t("Huruf besar semua", "All capitals")}><Switch label={t("Kapital", "Capitals")} on={s.hook.uppercase ?? true} set={set("hook", "uppercase")} /></Row>
                <Row label={t("Warna judul", "Title colours")} hint={t("Garis tepi juga ada di Profil brand.", "The outline is also in Brand profile.")}>
                  <div className="row" style={{ flexWrap: "wrap", gap: 12 }}>
                    <Colour label={t("Teks", "Text")} value={s.hook.color} set={set("hook", "color")} />
                    {(s.hook.style ?? "headline") === "box" ? <Colour label={t("Kotak", "Box")} value={s.hook.box_color ?? "#851a87"} set={set("hook", "box_color")} />
                      : s.hook.style === "clean" ? null : <Colour label={t("Garis tepi", "Outline")} value={s.hook.outline_color} set={set("hook", "outline_color")} />}
                    {s.hook.style === "accent" ? <Colour label={t("Aksen", "Accent")} value={s.hook.accent_color ?? "#ef851a"} set={set("hook", "accent_color")} /> : null}
                  </div>
                </Row>
              </>
            ) : null}
          </>
        ) : null}
        {cur === "subtitle" ? (
          <>
            <Row label={t("Subtitle", "Subtitles")}><Switch label={t("Subtitle", "Subtitles")} on={s.subtitle.enabled} set={set("subtitle", "enabled")} /></Row>
            {s.subtitle.enabled ? (
              <Row label={t("Pratinjau subtitle", "Subtitle preview")} hint={s.subtitle.engine === "remotion" ? t("Pratinjau memakai mesin biasa; gaya Remotion hanya terlihat di hasil render.", "The preview uses the standard engine; Remotion styles only show in the rendered video.") : undefined}>
                <LookPreview s={s} part="subtitle" />
              </Row>
            ) : null}
            <RemotionRow engine={s.subtitle.engine ?? "ass"} setEngine={set("subtitle", "engine")}
              template={s.subtitle.motion_template ?? "pill"} setTemplate={set("subtitle", "motion_template")} />
            <Row label={t("Gaya", "Style")} hint={s.subtitle.engine === "remotion" ? t("Untuk mesin biasa (dan cadangan bila Remotion gagal).", "For the standard engine (and the fallback if Remotion fails).") : undefined}>
              <Choice label={t("Gaya subtitle", "Subtitle style")} value={s.subtitle.template} set={set("subtitle", "template")}
                options={[["pop", "Pop"], ["karaoke", "Karaoke"], ["highlight", t("Sorot kata", "Word highlight")], ["minimal", "Minimal"], ["slide", t("Geser", "Slide")], ["bounce", t("Muncul per kata", "Word by word")], ["box", t("Kotak", "Box")], ["word", t("Satu kata", "One word")]]} />
            </Row>
            <Row label={t("Huruf subtitle", "Subtitle font")}>
              <FontPicker label={t("Huruf subtitle", "Subtitle font")} value={s.subtitle.font} set={set("subtitle", "font")} sample={t("kita mulai dari sini", "let us start here")} />
            </Row>
            <Row label={t("Posisi", "Position")} hint={t("Subtitle otomatis menghindari wajah.", "Subtitles automatically avoid faces.")}>
              <Choice label={t("Posisi", "Position")} value={s.subtitle.position} set={set("subtitle", "position")}
                options={[["middle", t("Tengah bawah", "Lower middle")], ["bottom", t("Bawah", "Bottom")], ["center", t("Tengah", "Centre")], ["top", t("Atas", "Top")]]} />
            </Row>
            <Row label={t("Huruf besar semua", "All capitals")}><Switch label={t("Kapital", "Capitals")} on={s.subtitle.uppercase} set={set("subtitle", "uppercase")} /></Row>
            <Row label={t("Kata per baris", "Words per line")}>
              <input type="number" min={1} max={8} defaultValue={s.subtitle.words_per_line} onBlur={num("subtitle", "words_per_line", 1, 8)} />
            </Row>
            <Row label={t("Warna sorot", "Highlight colour")}>
              <input type="color" value={s.subtitle.highlight_color} onChange={(e) => set("subtitle", "highlight_color")(e.target.value)} aria-label={t("Warna sorot", "Highlight colour")} />
            </Row>
            <Row label={t("Sembunyikan subtitle saat judul tampil", "Hide subtitles while the title shows")}><Switch label={t("Sembunyikan", "Hide")} on={s.hook.hide_subtitles} set={set("hook", "hide_subtitles")} /></Row>
          </>
        ) : null}
        {cur === "export" ? (
          <>
            <Row label={t("Rasio", "Aspect ratio")}><Choice label={t("Rasio", "Aspect ratio")} value={s.export.aspect} set={set("export", "aspect")} options={[["9:16", "9:16 (TikTok, Reels, Shorts)"], ["4:5", "4:5"], ["1:1", "1:1"]]} /></Row>
            <Row label={t("Resolusi", "Resolution")}><Choice label={t("Resolusi", "Resolution")} value={s.export.resolution} set={set("export", "resolution")} options={[["720p", "720p"], ["1080p", "1080p"], ["2k", "2K"], ["4k", "4K"]]} /></Row>
            <Row label={t("Frame per detik", "Frames per second")}><Choice label="FPS" value={s.export.fps} set={set("export", "fps")} options={[["source", t("Ikuti video", "Same as the video")], ["24", "24"], ["25", "25"], ["30", "30"], ["50", "50"], ["60", "60"]]} /></Row>
            <Row label={t("Kualitas (bitrate)", "Quality (bitrate)")}><Choice label="Bitrate" value={s.export.bitrate} set={set("export", "bitrate")} options={[["low", t("Hemat", "Economy")], ["recommended", t("Disarankan", "Recommended")], ["high", t("Tinggi", "High")]]} /></Row>
            <Row label={t("Format video", "Video format")}><Choice label="Codec" value={s.export.codec} set={set("export", "codec")} options={[["h264", t("H.264 (paling cocok)", "H.264 (most compatible)")], ["hevc", t("HEVC (lebih kecil)", "HEVC (smaller)")]]} /></Row>
            <Row label={t("Pemroses render", "Render with")} hint={t("Otomatis memakai kartu grafis bila ada.", "Automatic uses the graphics card when there is one.")}>
              <Choice label="Encoder" value={s.export.encoder} set={set("export", "encoder")} options={[["auto", t("Otomatis", "Automatic")], ["gpu", t("Kartu grafis", "Graphics card")], ["cpu", t("Prosesor", "Processor")]]} />
            </Row>
            <Row label={t("Kerasnya suara (LUFS)", "Loudness (LUFS)")} hint={t("-14 = standar TikTok/Reels. 0 = tidak diubah.", "-14 = TikTok/Reels standard. 0 = unchanged.")}>
              <input type="number" step={1} min={-30} max={0} defaultValue={s.export.loudness_target} onBlur={num("export", "loudness_target", -30, 0)} />
            </Row>
            <Row label={t("Versi render per klip", "Render versions per clip")} hint={t("Render ulang = versi baru. Lebih dari ini, yang tertua dibuang (kecuali yang dipakai).", "A re-render becomes a new version. Beyond this, the oldest is deleted (never the one in use).")}>
              <input type="number" step={1} min={1} max={20} defaultValue={s.export.max_versions ?? 5} onBlur={num("export", "max_versions", 1, 20)} />
            </Row>
          </>
        ) : null}
        {cur === "preset" ? <PresetTab onApplied={setData} /> : null}
        {cur === "musik" ? <MusicTab s={s} save={save} /> : null}
        {cur === "sistem" ? <SystemTab onApplied={reload} /> : null}
        {cur === "pemakaian" ? <UsageTab /> : null}
        {cur === "update" ? <UpdateTab s={s} save={save} /> : null}
        {cur === "transkripsi" ? (
          <>
            <Row label={t("Cara transkripsi", "Transcription")} hint={t("Di laptop ini gratis (butuh kartu grafis agar cepat); lewat internet berbayar kecil.", "On this laptop it is free (a graphics card makes it fast); over the internet it costs a little.")}>
              <Choice label={t("Mesin transkripsi", "Transcription engine")} value={s.transcription.engine} set={set("transcription", "engine")}
                options={[["local", t("Di laptop ini (Whisper)", "On this laptop (Whisper)")], ["groq", t("Lewat internet: Groq", "Over the internet: Groq")], ["openai", t("Lewat internet: OpenAI", "Over the internet: OpenAI")]]} />
            </Row>
            <Row label={t("Transkripsi memakai", "Transcribe with")} hint={t("Dipilih oleh scan sistem (tab Laptop ini); bisa diubah.", "Chosen by the system scan (This laptop tab); you can change it.")}>
              <Choice label={t("Perangkat transkripsi", "Transcription device")} value={s.transcription.device} set={set("transcription", "device")}
                options={[["auto", t("Otomatis (kartu grafis dulu)", "Automatic (graphics card first)")], ["cuda", t("Kartu grafis", "Graphics card")], ["cpu", t("Prosesor", "Processor")]]} />
            </Row>
            <Row label={t("Model Whisper", "Whisper model")} hint={t("large-v3-turbo = cepat dan akurat.", "large-v3-turbo = fast and accurate.")}>
              <Choice label="Model" value={s.transcription.local_model} set={set("transcription", "local_model")}
                options={[["large-v3-turbo", "large-v3-turbo"], ["large-v3", t("large-v3 (lebih lambat)", "large-v3 (slower)")], ["medium", "medium"], ["small", t("small (cepat)", "small (fast)")]]} />
            </Row>
            <Row label={t("Kamus koreksi", "Correction dictionary")} hint={t("Diatur di Profil brand.", "Set in Brand profile.")}>
              <button className="btn sm" onClick={() => go("/pengaturan/brand")}>{t("Buka Profil brand", "Open Brand profile")}</button>
            </Row>
          </>
        ) : null}
        {cur === "brand" ? (
          <>
            <p className="hint" style={{ marginTop: 0 }}>{t("Semua hal khusus brand di satu tempat. Bawaan: Ahe.", "Everything specific to your brand in one place. Default: Ahe.")}</p>
            <Row label={t("Nama brand", "Brand name")} hint={t("Ejaan resmi. AI memakainya untuk menulis nama brand dengan benar, bukan untuk menyisipkan promosi. Kosong = tanpa brand.", "Official spelling. The AI uses it to spell the brand correctly, not to slip in promotion. Empty = no brand.")}>
              <input type="text" key={`n${s.brand.name}`} defaultValue={s.brand.name} aria-label={t("Nama brand", "Brand name")}
                onBlur={(e) => e.target.value.trim() !== s.brand.name && set("brand", "name")(e.target.value.trim())} />
            </Row>
            <Row label={t("Keterangan singkat", "Short description")} hint={t("Membantu AI mengenali istilah di video, mis. \"lembaga bimbingan belajar (bimbel)\".", "Helps the AI recognise terms in the video, e.g. \"tutoring centre\".")}>
              <input type="text" key={`d${s.brand.description}`} defaultValue={s.brand.description} aria-label={t("Keterangan brand", "Brand description")}
                onBlur={(e) => e.target.value.trim() !== s.brand.description && set("brand", "description")(e.target.value.trim())} />
            </Row>
            <Row label={t("Hashtag brand", "Brand hashtags")} hint={t("Selalu ditambahkan ke hashtag klip baru. Pisahkan dengan spasi.", "Always added to the hashtags of new clips. Separate with spaces.")}>
              <input type="text" key={`h${s.brand.hashtags.join(" ")}`} defaultValue={s.brand.hashtags.join(" ")} placeholder="#Ahe" aria-label={t("Hashtag brand", "Brand hashtags")}
                onBlur={(e) => {
                  const tags = e.target.value.split(/[\s,]+/).filter(Boolean).map((x) => (x.startsWith("#") ? x : `#${x}`));
                  if (tags.join(" ") !== s.brand.hashtags.join(" ")) set("brand", "hashtags")(tags);
                }} />
            </Row>
            <Row label={t("Warna garis tepi judul", "Title outline colour")} hint={t("Bawaan: Ungu Ahe #851a87.", "Default: Ahe Purple #851a87.")}>
              <div className="row" style={{ flexWrap: "nowrap" }}>
                <input type="color" value={s.hook.outline_color} onChange={(e) => set("hook", "outline_color")(e.target.value)} aria-label={t("Warna garis tepi", "Outline colour")} />
                <code>{s.hook.outline_color}</code>
                {s.hook.outline_color.toLowerCase() !== "#851a87" ? <button className="btn sm ghost" onClick={() => set("hook", "outline_color")("#851a87")}>{t("Ungu Ahe", "Ahe Purple")}</button> : null}
              </div>
            </Row>
            <Row label={t("Logo di video", "Logo on the video")} hint={s.watermark.image_path ? t("Logo disalin ke folder data app; file asli boleh dipindah.", "The logo is copied into the app's data folder; you can move the original file.") : t("PNG transparan paling bagus.", "A transparent PNG works best.")}>
              <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
                {s.watermark.image_path ? (
                  <img src={api.logoUrl(logoVer)} alt={t("Logo", "Logo")} style={{ height: 40, maxWidth: 120, objectFit: "contain", background: "repeating-conic-gradient(#8883 0 25%, transparent 0 50%) 0 0 / 12px 12px", borderRadius: 6 }} />
                ) : null}
                <button className="btn sm" disabled={picking} onClick={async () => {
                  setPicking(true);
                  try {
                    const r = await api.pickLogo();
                    if (r.picked) { setData(r.settings); setLogoVer(Date.now()); toast(t("Logo disimpan", "Logo saved")); }
                  } catch (e: any) { toast(e.message); } finally { setPicking(false); }
                }}>{picking ? t("Menunggu jendela pilih file...", "Waiting for the file picker...") : s.watermark.image_path ? t("Ganti logo", "Change logo") : t("Pilih logo", "Choose logo")}</button>
                {s.watermark.image_path ? <button className="btn sm ghost" onClick={async () => {
                  if (!confirm(t("Hapus logo dari app?", "Remove the logo from the app?"))) return;
                  try { setData(await api.deleteLogo()); toast(t("Logo dihapus", "Logo removed")); } catch (e: any) { toast(e.message); }
                }}>{t("Hapus", "Remove")}</button> : null}
              </div>
            </Row>
            {s.watermark.image_path ? (
              <>
                <Row label={t("Tampilkan logo", "Show logo")}><Switch label={t("Tampilkan logo", "Show logo")} on={s.watermark.enabled} set={set("watermark", "enabled")} /></Row>
                <Row label={t("Posisi logo", "Logo position")}>
                  <Choice label={t("Posisi logo", "Logo position")} value={s.watermark.position} set={set("watermark", "position")}
                    options={[["top-right", t("Kanan atas", "Top right")], ["top-left", t("Kiri atas", "Top left")], ["bottom-right", t("Kanan bawah", "Bottom right")], ["bottom-left", t("Kiri bawah", "Bottom left")]]} />
                </Row>
                <Row label={t("Lebar logo (% lebar video)", "Logo width (% of video width)")}>
                  <input type="number" min={5} max={50} key={`w${s.watermark.scale}`} defaultValue={Math.round(s.watermark.scale * 100)} aria-label={t("Lebar logo", "Logo width")}
                    onBlur={(e) => { const v = Number(e.target.value); if (v >= 5 && v <= 50 && v / 100 !== s.watermark.scale) set("watermark", "scale")(v / 100); else e.target.value = String(Math.round(s.watermark.scale * 100)); }} />
                </Row>
                <Row label={t("Kepekatan logo (%)", "Logo opacity (%)")} hint={t("100 = tidak tembus pandang.", "100 = fully opaque.")}>
                  <input type="number" min={10} max={100} key={`o${s.watermark.opacity}`} defaultValue={Math.round(s.watermark.opacity * 100)} aria-label={t("Kepekatan logo", "Logo opacity")}
                    onBlur={(e) => { const v = Number(e.target.value); if (v >= 10 && v <= 100 && v / 100 !== s.watermark.opacity) set("watermark", "opacity")(v / 100); else e.target.value = String(Math.round(s.watermark.opacity * 100)); }} />
                </Row>
              </>
            ) : null}
            <div className="field" style={{ marginTop: 14 }}>
              <label className="f" htmlFor="dict">{t("Kamus koreksi (satu per baris: salah = benar)", "Correction dictionary (one per line: wrong = right)")}</label>
              <textarea id="dict" value={dictText} onChange={(e) => setDict(e.target.value)} style={{ minHeight: 160 }} />
              <div className="hint">{t(`Kata yang sering salah dengar, mis. nama brand. Dipakai otomatis setelah transkripsi dan saat render (subtitle, judul).`, `Words that are often misheard, such as the brand name. Applied automatically after transcription and when rendering (subtitles, title).`)}</div>
              <button className="btn" style={{ marginTop: 8 }} disabled={dict == null} onClick={() => {
                const rep: Record<string, string> = {};
                for (const l of (dict ?? "").split("\n")) { const [a, b] = l.split("="); if (a?.trim() && b?.trim()) rep[a.trim()] = b.trim(); }
                save({ transcription: { replacements: rep } }, t("Kamus disimpan", "Dictionary saved")).then(() => setDict(null));
              }}>{t("Simpan kamus", "Save dictionary")}</button>
            </div>
            <div style={{ marginTop: 18 }}>
              <button className="btn sm ghost" onClick={() => confirm(t("Kembalikan nama, keterangan, hashtag, dan warna judul ke bawaan Ahe? Logo dan kamus tidak diubah.", "Reset the name, description, hashtags and title colour to the Ahe defaults? The logo and dictionary stay as they are.")) &&
                save({ brand: { name: "Ahe", description: "lembaga bimbingan belajar (bimbel)", hashtags: [] }, hook: { outline_color: "#851a87" } }, t("Dikembalikan ke bawaan Ahe", "Reset to the Ahe defaults"))}>
                {t("Kembalikan ke bawaan Ahe", "Reset to Ahe defaults")}
              </button>
            </div>
          </>
        ) : null}
      </div>
      <div className="card" style={{ marginTop: 16 }}>
        <Row label={t("Bahasa tampilan", "Display language")} hint={t("Bawaan mengikuti bahasa Windows.", "By default this follows the Windows language.")}>
          <Choice<LangPref> label={t("Bahasa tampilan", "Display language")} value={(s.ui?.language ?? "auto") as LangPref}
            set={(v) => save({ ui: { language: v } }, v === "en" ? "Saved" : v === "id" ? "Disimpan" : t("Disimpan", "Saved")).then(() => setLang(v))}
            options={[["auto", t("Ikuti Windows", "Same as Windows")], ["en", "English (UK)"], ["id", "Bahasa Indonesia"]]} />
        </Row>
        <Row label={t("Notifikasi Windows", "Windows notifications")} hint={t("Pop-up saat transkripsi, AI, atau render selesai atau gagal, walau jendela app diperkecil.", "A pop-up when transcription, AI or rendering finishes or fails, even with the app window minimised.")}>
          <Switch label={t("Notifikasi Windows", "Windows notifications")} on={s.notify?.popup ?? true} set={set("notify", "popup")} />
        </Row>
        <Row label={t("Bunyi", "Sound")} hint={t("Nada naik = selesai, nada turun = gagal.", "Rising tone = finished, falling tone = failed.")}>
          <Switch label={t("Bunyi notifikasi", "Notification sound")} on={s.notify?.sound ?? true} set={set("notify", "sound")} />
        </Row>
        <Row label={t("Coba notifikasi", "Try a notification")} hint={t("Kalau pop-up tidak muncul, periksa Pengaturan Windows > Sistem > Notifikasi (mode Jangan Ganggu).", "If no pop-up appears, check Windows Settings > System > Notifications (Do not disturb).")}>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {([[true, t("Selesai", "Finished")], [false, t("Gagal", "Failed")]] as [boolean, string][]).map(([ok, l]) => (
              <button key={l} className="btn sm" disabled={!(s.notify?.popup ?? true) && !(s.notify?.sound ?? true)}
                onClick={() => api.notifyTest(ok).catch((e) => toast(e.message))}>{l}</button>
            ))}
          </div>
        </Row>
        <Row label={t("Scan sistem & benchmark", "System scan & benchmark")} hint={t("Memilih pengaturan tercepat untuk laptop ini.", "Picks the fastest settings for this laptop.")}>
          <button className="btn sm" onClick={() => go("/pengaturan/sistem")}>{t("Buka", "Open")}</button>
        </Row>
        <Row label={t("Update app", "App updates")} hint={t("Versi baru, saluran stabil/beta, kembali ke versi sebelumnya.", "New versions, stable/beta channel, going back to the previous version.")}>
          <button className="btn sm" onClick={() => go("/pengaturan/update")}>{t("Buka", "Open")}</button>
        </Row>
        <Row label={t("Laporkan masalah", "Report a problem")} hint={t("Satu file zip kecil untuk pemilik app: log dan info klip, tanpa video dan kunci API.", "One small zip file for the app owner: logs and clip info, without videos or API keys.")}>
          <button className="btn sm" onClick={() => openReport()}>{t("Buat laporan", "Create report")}</button>
        </Row>
        <YtdlpRow />
      </div>
    </>
  );
}
