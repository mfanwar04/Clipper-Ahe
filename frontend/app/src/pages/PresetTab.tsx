// Pengaturan > Preset (issue #72): preset gaya video bawaan + buatan sendiri, terapkan ke pengaturan umum.
import { useState } from "react";
import { api, Preset, PresetList, Settings as S } from "../api";
import { t } from "../i18n";
import { useApp } from "../state";
import { clsx, useLoad } from "../util";

const titleStyle = (): Record<string, string> => ({
  headline: t("Headline", "Headline"), box: t("Kotak warna", "Colour box"), dim: t("Layar digelapkan", "Darkened screen"),
  accent: t("Dua warna", "Two colours"), clean: t("Bersih", "Clean"),
});
const transition = (): Record<string, string> => ({
  flash: t("kilatan putih", "white flash"), dip: t("memudar lewat putih", "fade through white"), black: t("gelap sesaat", "dip to black"),
  zoom: t("zoom", "zoom"), slide: t("geser", "slide"), circle: t("lingkaran", "circle"), blur: t("kabur", "blur"), cut: t("potong langsung", "straight cut"),
});
const sfxSet = (): Record<string, string> => ({
  classic: t("Klasik", "Classic"), soft: t("Lembut", "Soft"), punchy: t("Tegas", "Punchy"), digital: t("Digital", "Digital"), cinematic: t("Sinematik", "Cinematic"),
});
const subTemplate = (): Record<string, string> => ({
  pop: "Pop", karaoke: "Karaoke", highlight: t("Sorot kata", "Word highlight"), minimal: "Minimal", slide: t("Geser", "Slide"),
  bounce: t("Muncul per kata", "Word by word"), box: t("Kotak", "Box"), word: t("Satu kata", "One word"),
});

/** Ringkasan satu baris: gaya judul, font, transisi, efek suara, subtitle. */
export function presetSummary(p: Preset): string {
  const h = p.hook, sub = p.subtitle, bits: string[] = [];
  if (h.style) bits.push(`${t("Judul", "Title")}: ${titleStyle()[h.style] ?? h.style}${h.font ? ` (${h.font})` : ""}`);
  if (h.transition) bits.push(`${t("transisi", "transition")} ${transition()[h.transition] ?? h.transition}`);
  if (h.sfx === false) bits.push(t("tanpa efek suara", "no sound effects"));
  else if (h.sfx_set) bits.push(`${t("efek suara", "sounds")} ${sfxSet()[h.sfx_set] ?? h.sfx_set}`);
  if (sub.template) bits.push(`subtitle ${subTemplate()[sub.template] ?? sub.template}`);
  return bits.join(" · ");
}

export function PresetTab({ onApplied }: { onApplied: (s: S) => void }) {
  const { toast, go } = useApp();
  const { data, error, setData } = useLoad(api.presets, []);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<PresetList>, msg: string) => {
    setBusy(true);
    try {
      setData(await fn());
      toast(msg);
    } catch (e: any) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };
  const apply = (p: Preset) => run(async () => {
    const r = await api.applyPreset(p.id);
    onApplied(r.settings);
    return r;
  }, t(`Preset "${p.name}" dipakai`, `Preset "${p.name}" applied`));

  if (error) return <div className="note warn">{error}</div>;
  if (!data) return <p className="muted">{t("Memuat preset...", "Loading presets...")}</p>;
  return (
    <>
      <p className="hint" style={{ marginTop: 0 }}>
        {t("Preset = gaya judul, animasi, transisi, efek suara dan subtitle sekaligus. \"Pakai\" menyalinnya ke pengaturan umum; tiap proyek juga bisa memilih preset sendiri di halaman proyeknya. Preset bawaan tidak mengubah warna brand.",
          "A preset = title style, animation, transition, sound effects and subtitles in one go. \"Use\" copies it into the general settings; each project can also pick its own preset on its project page. Built-in presets keep your brand colours.")}
      </p>
      <div className="preset-list">
        {data.presets.map((p) => (
          <div key={p.id} className={clsx("preset", p.id === data.active && "on")}>
            <div style={{ minWidth: 0 }}>
              <b>{p.name}</b>
              {p.id === data.active ? <span className="pill" style={{ marginLeft: 8 }}>{t("dipakai sekarang", "in use")}</span> : null}
              {p.builtin ? null : <span className="pill" style={{ marginLeft: 8 }}>{t("buatan sendiri", "your own")}</span>}
              {p.description ? <div className="hint">{p.description}</div> : null}
              <div className="hint">{presetSummary(p)}</div>
            </div>
            <div className="row" style={{ flexWrap: "nowrap", gap: 6 }}>
              <button className="btn sm" disabled={busy || p.id === data.active} onClick={() => apply(p)}>{t("Pakai", "Use")}</button>
              {p.builtin ? null : (
                <button className="btn sm ghost" disabled={busy} onClick={() => confirm(t(`Hapus preset "${p.name}"?`, `Delete the preset "${p.name}"?`)) && run(() => api.deletePreset(p.id), t("Preset dihapus", "Preset deleted"))}>
                  {t("Hapus", "Delete")}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
      <div className="setrow">
        <div>
          <b>{t("Simpan pengaturan sekarang sebagai preset", "Save the current settings as a preset")}</b>
          <div className="hint">{t("Gaya judul, animasi, transisi, efek suara dan subtitle yang sedang diatur. Nama yang sama ditimpa.", "The title style, animation, transition, sound effects and subtitles set right now. The same name is overwritten.")}</div>
        </div>
        <div className="ctl">
          <div className="row" style={{ flexWrap: "nowrap" }}>
            <input type="text" value={name} maxLength={40} placeholder={t("mis. Podcast Ahe", "e.g. Ahe podcast")} aria-label={t("Nama preset", "Preset name")} onChange={(e) => setName(e.target.value)} />
            <button className="btn sm" disabled={busy || !name.trim()} onClick={() => run(() => api.savePreset(name.trim()), t("Preset disimpan", "Preset saved")).then(() => setName(""))}>{t("Simpan", "Save")}</button>
          </div>
        </div>
      </div>
      <p className="hint">
        {t("Lihat hasilnya di ", "See how it looks under ")}
        <button className="btn sm ghost" onClick={() => go("/pengaturan/judul")}>{t("Judul & teaser > Contoh bergerak", "Title & teaser > Moving sample")}</button>
      </p>
    </>
  );
}
