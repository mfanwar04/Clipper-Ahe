// Pemilih font dengan pratinjau (issue #126): tiap pilihan ditampilkan dengan huruf aslinya.
import { useEffect, useRef, useState } from "react";
import { api, FontInfo } from "../api";
import { t } from "../i18n";
import { useLoad } from "../util";

const loaded = new Set<string>();

/** Daftarkan font app ke halaman (satu kali per font) supaya contoh teks tampil dengan huruf aslinya. */
function ensureFonts(fonts: FontInfo[]) {
  for (const f of fonts) {
    if (loaded.has(f.file)) continue;
    loaded.add(f.file);
    new FontFace(faceName(f), `url(/api/fonts/file/${f.file})`).load()
      .then((x) => document.fonts.add(x))
      .catch(() => loaded.delete(f.file));
  }
}

const faceName = (f: FontInfo) => `clipper-${f.file.replace(/\W/g, "-")}`;
const kindLabel = (k: string) => ({
  sans: t("Biasa", "Sans"), condensed: t("Sempit", "Condensed"),
  display: t("Judul seru", "Display"), rounded: t("Membulat", "Rounded"),
} as Record<string, string>)[k] ?? k;

export function FontPicker({ value, set, label, sample }: { value: string; set: (v: string) => void; label: string; sample: string }) {
  const { data } = useLoad(api.fonts, []);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const fonts = data?.fonts ?? [];
  useEffect(() => { ensureFonts(fonts); }, [fonts.length]);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);
  const cur = fonts.find((f) => f.name.toLowerCase() === value.toLowerCase());
  return (
    <div className="fontpick" ref={box}>
      <button type="button" className="fp-btn" aria-label={label} aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span style={cur ? { fontFamily: `${faceName(cur)}, sans-serif` } : undefined}>{cur?.name ?? value}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open ? (
        <div className="fp-list" role="listbox" aria-label={label}>
          {fonts.map((f) => (
            <button type="button" role="option" aria-selected={f === cur} key={f.name} className={f === cur ? "fp-opt on" : "fp-opt"}
              onClick={() => { set(f.name); setOpen(false); }}>
              <span className="fp-sample" style={{ fontFamily: `${faceName(f)}, sans-serif` }}>{sample}</span>
              <span className="fp-meta">{f.name} · {kindLabel(f.kind)}{f.license !== "OFL" ? ` · ${f.license}` : ""}</span>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
