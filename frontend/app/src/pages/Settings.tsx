// Pengaturan dasar. Hanya nilai yang diubah yang dikirim ke server (server menyimpan perubahan saja).
import { useState } from "react";
import { api, Settings as S } from "../api";
import { Later } from "../components/Modal";
import { useApp } from "../state";
import { clsx, useLoad } from "../util";

type Tab = "ai" | "pilih" | "judul" | "subtitle" | "export" | "transkripsi";
const TABS: [Tab, string][] = [["ai", "AI & kunci API"], ["pilih", "Pilih klip"], ["judul", "Judul & teaser"], ["subtitle", "Subtitle"], ["export", "Export"], ["transkripsi", "Transkripsi & kamus"]];

const KEYS: [string, string, string][] = [
  ["anthropic", "Anthropic (Claude)", "console.anthropic.com"],
  ["openai", "OpenAI", "platform.openai.com"],
  ["gemini", "Google Gemini", "aistudio.google.com"],
  ["groq", "Groq (transkripsi lewat internet)", "console.groq.com"],
];

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="setrow">
      <div><b>{label}</b>{hint ? <div className="hint">{hint}</div> : null}</div>
      <div className="ctl">{children}</div>
    </div>
  );
}

function Switch({ on, set, label }: { on: boolean; set: (v: boolean) => void; label: string }) {
  return (
    <label className="sw" title={label}>
      <input type="checkbox" checked={on} onChange={(e) => set(e.target.checked)} aria-label={label} /><i />
    </label>
  );
}

function Choice<T extends string>({ value, set, options, label }: { value: T; set: (v: T) => void; options: [T, string][]; label: string }) {
  return (
    <select value={value} onChange={(e) => set(e.target.value as T)} aria-label={label}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );
}

export function SettingsPage({ tab }: { tab?: string }) {
  const { go, toast } = useApp();
  const { data: s, error, setData } = useLoad(api.settings, []);
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [dict, setDict] = useState<string | null>(null);
  const cur: Tab = TABS.some(([k]) => k === tab) ? (tab as Tab) : "ai";

  const save = async (patch: S, msg = "Disimpan") => {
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
    if (!Number.isFinite(v) || v < min || v > max) { toast(`Isi angka ${min} sampai ${max}`); e.target.value = String(s?.[section]?.[key]); return; }
    if (v !== s?.[section]?.[key]) set(section, key)(v);
  };

  if (error) return <div className="note warn">{error}</div>;
  if (!s) return <p className="muted">Memuat pengaturan...</p>;
  const dictText = dict ?? Object.entries(s.transcription.replacements as Record<string, string>).map(([a, b]) => `${a} = ${b}`).join("\n");

  return (
    <>
      <h1>Pengaturan</h1>
      <p className="sub">Perubahan langsung disimpan dan dipakai untuk pekerjaan berikutnya. Yang tidak diubah tetap mengikuti bawaan app.</p>
      <div className="tabs" role="tablist">
        {TABS.map(([k, l]) => (
          <button key={k} className={clsx("tab", k === cur && "on")} role="tab" aria-selected={k === cur} onClick={() => go(`/pengaturan/${k}`)}>{l}</button>
        ))}
      </div>
      <div className="card">
        {cur === "ai" ? (
          <>
            <Row label="AI yang dipakai" hint="Untuk memilih klip, menulis judul, caption, dan teaser.">
              <Choice label="AI" value={s.llm.provider} set={set("llm", "provider")}
                options={[["anthropic", "Claude (Anthropic)"], ["openai", "OpenAI"], ["gemini", "Gemini"]]} />
            </Row>
            <Row label="Model" hint="Nama model sesuai penyedia yang dipilih.">
              <input type="text" key={s.llm.provider} defaultValue={s.llm[`${s.llm.provider}_model`]}
                onBlur={(e) => e.target.value.trim() && e.target.value.trim() !== s.llm[`${s.llm.provider}_model`] && set("llm", `${s.llm.provider}_model`)(e.target.value.trim())} />
            </Row>
            {KEYS.map(([k, label, where]) => {
              const st = s.api_keys[k] as { set: boolean; hint: string };
              return (
                <Row key={k} label={`Kunci API ${label}`} hint={st.set ? `Tersimpan (${st.hint}). Kunci tidak pernah ditampilkan utuh.` : `Belum diisi. Dapatkan di ${where}.`}>
                  <div className="row" style={{ flexWrap: "nowrap" }}>
                    <input type="password" autoComplete="off" value={keys[k] ?? ""} placeholder={st.set ? "ganti kunci..." : "tempel kunci..."}
                      onChange={(e) => setKeys({ ...keys, [k]: e.target.value })} aria-label={`Kunci API ${label}`} />
                    <button className="btn sm" disabled={!keys[k]?.trim()} onClick={() => { save({ api_keys: { [k]: keys[k].trim() } }, "Kunci API disimpan"); setKeys({ ...keys, [k]: "" }); }}>Simpan</button>
                    {st.set ? <button className="btn sm ghost" onClick={() => confirm(`Hapus kunci API ${label}?`) && save({ api_keys: { [k]: "" } }, "Kunci API dihapus")}>Hapus</button> : null}
                  </div>
                </Row>
              );
            })}
            <Row label="Bahasa caption & hashtag" hint="Terpisah dari bahasa tampilan app.">
              <Choice label="Bahasa caption" value={s.selection.metadata_language} set={set("selection", "metadata_language")}
                options={[["auto", "Ikuti bahasa video"], ["id", "Indonesia"], ["en", "Inggris"]]} />
            </Row>
            <Row label="Pemakaian & biaya AI"><Later what="Kiriman A: catat token dan biaya per panggilan AI, total per bulan dan per proyek" /></Row>
          </>
        ) : null}
        {cur === "pilih" ? (
          <>
            <Row label="Jumlah klip maksimal" hint="Mode Otomatis dan Arahan.">
              <input type="number" min={1} max={30} defaultValue={s.selection.max_clips} onBlur={num("selection", "max_clips", 1, 30)} />
            </Row>
            <Row label="Durasi klip minimal (detik)">
              <input type="number" min={10} max={180} defaultValue={s.selection.min_duration} onBlur={num("selection", "min_duration", 10, 180)} />
            </Row>
            <Row label="Durasi klip maksimal (detik)">
              <input type="number" min={15} max={300} defaultValue={s.selection.max_duration} onBlur={num("selection", "max_duration", 15, 300)} />
            </Row>
            <Row label="Tata letak 2 orang" hint="Otomatis = gantian pembicara untuk giliran panjang, atas-bawah saat saling sahut.">
              <Choice label="Tata letak" value={s.reframe.two_person_layout} set={set("reframe", "two_person_layout")}
                options={[["auto", "Otomatis"], ["switch", "Gantian pembicara"], ["stack", "Atas-bawah"]]} />
            </Row>
          </>
        ) : null}
        {cur === "judul" ? (
          <>
            <Row label="Teaser di awal klip" hint="Potongan pendek dari bagian lain video sebelum judul.">
              <Switch label="Teaser" on={s.hook.spoken} set={set("hook", "spoken")} />
            </Row>
            <Row label="Selalu pakai teaser" hint="Bila juri AI menilai semua teaser kurang kuat, tetap pakai yang terbaik.">
              <Switch label="Selalu teaser" on={s.hook.always_teaser} set={set("hook", "always_teaser")} />
            </Row>
            <Row label="Transisi teaser ke judul">
              <Choice label="Transisi" value={s.hook.transition} set={set("hook", "transition")} options={[["flash", "Kilatan putih"], ["dip", "Gelap sesaat"], ["cut", "Potong langsung"]]} />
            </Row>
            <Row label="Efek suara" hint="Whoosh di kilatan, hit saat judul muncul.">
              <Switch label="Efek suara" on={s.hook.sfx} set={set("hook", "sfx")} />
            </Row>
            <Row label="Judul besar di video">
              <Switch label="Judul" on={s.hook.enabled} set={set("hook", "enabled")} />
            </Row>
            <Row label="Lama judul tampil (detik)">
              <input type="number" step={0.1} min={1} max={6} defaultValue={s.hook.duration} onBlur={num("hook", "duration", 1, 6)} />
            </Row>
            <Row label="Warna garis tepi judul" hint="Bawaan: Ungu Ahe #851a87.">
              <div className="row" style={{ flexWrap: "nowrap" }}>
                <input type="color" value={s.hook.outline_color} onChange={(e) => set("hook", "outline_color")(e.target.value)} aria-label="Warna garis tepi" />
                <code>{s.hook.outline_color}</code>
                {s.hook.outline_color.toLowerCase() !== "#851a87" ? <button className="btn sm ghost" onClick={() => set("hook", "outline_color")("#851a87")}>Ungu Ahe</button> : null}
              </div>
            </Row>
          </>
        ) : null}
        {cur === "subtitle" ? (
          <>
            <Row label="Subtitle"><Switch label="Subtitle" on={s.subtitle.enabled} set={set("subtitle", "enabled")} /></Row>
            <Row label="Gaya">
              <Choice label="Gaya subtitle" value={s.subtitle.template} set={set("subtitle", "template")}
                options={[["pop", "Pop"], ["karaoke", "Karaoke"], ["highlight", "Sorot kata"], ["minimal", "Minimal"], ["slide", "Geser"]]} />
            </Row>
            <Row label="Posisi" hint="Subtitle otomatis menghindari wajah.">
              <Choice label="Posisi" value={s.subtitle.position} set={set("subtitle", "position")}
                options={[["middle", "Tengah bawah"], ["bottom", "Bawah"], ["center", "Tengah"], ["top", "Atas"]]} />
            </Row>
            <Row label="Huruf besar semua"><Switch label="Kapital" on={s.subtitle.uppercase} set={set("subtitle", "uppercase")} /></Row>
            <Row label="Kata per baris">
              <input type="number" min={1} max={8} defaultValue={s.subtitle.words_per_line} onBlur={num("subtitle", "words_per_line", 1, 8)} />
            </Row>
            <Row label="Warna sorot">
              <input type="color" value={s.subtitle.highlight_color} onChange={(e) => set("subtitle", "highlight_color")(e.target.value)} aria-label="Warna sorot" />
            </Row>
            <Row label="Sembunyikan subtitle saat judul tampil"><Switch label="Sembunyikan" on={s.hook.hide_subtitles} set={set("hook", "hide_subtitles")} /></Row>
          </>
        ) : null}
        {cur === "export" ? (
          <>
            <Row label="Rasio"><Choice label="Rasio" value={s.export.aspect} set={set("export", "aspect")} options={[["9:16", "9:16 (TikTok, Reels, Shorts)"], ["4:5", "4:5"], ["1:1", "1:1"]]} /></Row>
            <Row label="Resolusi"><Choice label="Resolusi" value={s.export.resolution} set={set("export", "resolution")} options={[["720p", "720p"], ["1080p", "1080p"], ["2k", "2K"], ["4k", "4K"]]} /></Row>
            <Row label="Frame per detik"><Choice label="FPS" value={s.export.fps} set={set("export", "fps")} options={[["source", "Ikuti video"], ["24", "24"], ["25", "25"], ["30", "30"], ["50", "50"], ["60", "60"]]} /></Row>
            <Row label="Kualitas (bitrate)"><Choice label="Bitrate" value={s.export.bitrate} set={set("export", "bitrate")} options={[["low", "Hemat"], ["recommended", "Disarankan"], ["high", "Tinggi"]]} /></Row>
            <Row label="Format video"><Choice label="Codec" value={s.export.codec} set={set("export", "codec")} options={[["h264", "H.264 (paling cocok)"], ["hevc", "HEVC (lebih kecil)"]]} /></Row>
            <Row label="Pemroses render" hint="Otomatis memakai kartu grafis bila ada.">
              <Choice label="Encoder" value={s.export.encoder} set={set("export", "encoder")} options={[["auto", "Otomatis"], ["gpu", "Kartu grafis"], ["cpu", "Prosesor"]]} />
            </Row>
            <Row label="Kerasnya suara (LUFS)" hint="-14 = standar TikTok/Reels. 0 = tidak diubah.">
              <input type="number" step={1} min={-30} max={0} defaultValue={s.export.loudness_target} onBlur={num("export", "loudness_target", -30, 0)} />
            </Row>
          </>
        ) : null}
        {cur === "transkripsi" ? (
          <>
            <Row label="Cara transkripsi" hint="Di laptop ini gratis (butuh kartu grafis agar cepat); lewat internet berbayar kecil.">
              <Choice label="Mesin transkripsi" value={s.transcription.engine} set={set("transcription", "engine")}
                options={[["local", "Di laptop ini (Whisper)"], ["groq", "Lewat internet: Groq"], ["openai", "Lewat internet: OpenAI"]]} />
            </Row>
            <Row label="Model Whisper" hint="large-v3-turbo = cepat dan akurat.">
              <Choice label="Model" value={s.transcription.local_model} set={set("transcription", "local_model")}
                options={[["large-v3-turbo", "large-v3-turbo"], ["large-v3", "large-v3 (lebih lambat)"], ["medium", "medium"], ["small", "small (cepat)"]]} />
            </Row>
            <div className="field" style={{ marginTop: 14 }}>
              <label className="f" htmlFor="dict">Kamus koreksi (satu per baris: salah = benar)</label>
              <textarea id="dict" value={dictText} onChange={(e) => setDict(e.target.value)} style={{ minHeight: 160 }} />
              <div className="hint">Dipakai otomatis setelah transkripsi dan saat render (subtitle, judul). Penulisan merek: "Ahe".</div>
              <button className="btn" style={{ marginTop: 8 }} disabled={dict == null} onClick={() => {
                const rep: Record<string, string> = {};
                for (const l of (dict ?? "").split("\n")) { const [a, b] = l.split("="); if (a?.trim() && b?.trim()) rep[a.trim()] = b.trim(); }
                save({ transcription: { replacements: rep } }, "Kamus disimpan").then(() => setDict(null));
              }}>Simpan kamus</button>
            </div>
          </>
        ) : null}
      </div>
      <div className="card" style={{ marginTop: 16 }}>
        <Row label="Bahasa tampilan"><Later what="Kiriman A: English (UK) dan Bahasa Indonesia" /></Row>
        <Row label="Scan sistem & benchmark"><Later what="Kiriman A: memilih pengaturan tercepat untuk laptop ini" /></Row>
        <Row label="Update app & yt-dlp"><Later what="Kiriman A: update satu klik, saluran beta/stabil" /></Row>
      </div>
    </>
  );
}
