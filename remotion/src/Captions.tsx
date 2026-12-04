// Subtitle motion graphics: lapisan transparan yang ditumpuk FFmpeg di atas video (clipper/render.py).
// Data (frasa, waktu kata, posisi bebas wajah) dihitung Python, sama dengan mesin ASS; di sini hanya gambarnya.
//
// Gaya (template):
//   pill      : kata muncul satu per satu dengan pegas; kata aktif disorot pil bersudut bulat bergradasi.
//   spring    : kata muncul satu per satu dengan pegas; kata aktif berganti warna dan sedikit membesar.
//   sweep     : seluruh frasa tampil; warna sorot mengisi tiap kata dari kiri ke kanan mengikuti ucapan.
//   bigword   : satu kata besar per layar, masuk dengan zoom + putar, warna bergantian.
//   underline : seluruh frasa tampil; garis bawah bercahaya meluncur dari kata ke kata.
//   card      : frasa di atas kartu gradasi warna brand yang memantul masuk; kata aktif menyala.
import React from "react";
import { AbsoluteFill, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export type Word = { text: string; start: number; end: number };
export type Phrase = { start: number; end: number; y: number; words: Word[] };
export type Template = "pill" | "spring" | "sweep" | "bigword" | "underline" | "card";
export type CaptionProps = {
  width: number;
  height: number;
  fps: number;
  duration: number;
  template: Template;
  font: string;          // nama file font di folder assets/fonts app
  fontSize: number;      // piksel pada video keluaran
  color: string;
  highlight: string;
  outline: string;
  cardFrom: string;      // gradasi kartu (warna brand)
  cardTo: string;
  uppercase: boolean;
  phrases: Phrase[];
};

export const defaultProps: CaptionProps = {
  width: 1080, height: 1920, fps: 30, duration: 3, template: "pill", font: "Poppins-ExtraBold.ttf",
  fontSize: 92, color: "#FFFFFF", highlight: "#FFD400", outline: "#000000", cardFrom: "#851A87", cardTo: "#EF851A",
  uppercase: true,
  phrases: [{ start: 0, end: 3, y: 1280, words: [
    { text: "Contoh", start: 0, end: 0.5 }, { text: "subtitle", start: 0.6, end: 1.2 }, { text: "Remotion", start: 1.3, end: 2.4 }] }],
};

const loaded = new Set<string>();
function useFont(file: string): string {
  const family = "Clip_" + file.replace(/\W/g, "_");
  if (!loaded.has(family)) {
    loaded.add(family);
    const f = new FontFace(family, `url(${staticFile(file)})`);
    f.load().then((x) => document.fonts.add(x));
  }
  return family;
}

function rgb(hex: string): [number, number, number] | null {
  const h = hex.replace("#", "");
  if (h.length !== 6) return null;
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
}

/** Warna hex sedikit lebih terang (ujung atas gradasi). */
function lighter(hex: string, amt = 0.35): string {
  const c = rgb(hex);
  return c ? `rgb(${c.map((v) => Math.round(v + (255 - v) * amt)).join(",")})` : hex;
}

/** Warna teks yang terbaca di atas latar ini (gelap untuk latar terang). */
function onColor(hex: string): string {
  const c = rgb(hex);
  return c && 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] > 150 ? "#111111" : "#FFFFFF";
}

function alpha(hex: string, a: number): string {
  const c = rgb(hex);
  return c ? `rgba(${c.join(",")},${a})` : hex;
}

const SPRING = { damping: 9, stiffness: 180, mass: 0.6 };

type WP = { w: Word; i: number; activeEnd: number; p: CaptionProps; text: string };

/** pill / spring: kata muncul saat diucapkan dengan pegas. */
const PopWord: React.FC<WP> = ({ w, activeEnd, p, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const since = frame - Math.round(w.start * fps);
  const pad = `${Math.round(p.fontSize * 0.04)}px ${Math.round(p.fontSize * 0.2)}px`;
  if (since < 0) return <span style={{ display: "inline-block", padding: pad, opacity: 0 }}>{text}</span>;
  const outFrame = Math.round(activeEnd * fps);
  const active = frame < outFrame;
  const pop = spring({ frame: since, fps, config: SPRING });
  const isPill = p.template === "pill";
  const scale = interpolate(pop, [0, 1], [0.4, 1]) * (!isPill && active ? 1.1 : 1);
  const lift = interpolate(pop, [0, 1], [p.fontSize * 0.45, 0]);
  const tilt = active && isPill ? interpolate(pop, [0, 1], [-8, -2]) : 0;
  const pill = !isPill ? 0 : active ? 1 : interpolate(frame, [outFrame, outFrame + 4], [1, 0], { extrapolateRight: "clamp" });
  const color = isPill ? (pill > 0.5 ? onColor(p.highlight) : p.color) : active ? p.highlight : p.color;
  return (
    <span style={{ display: "inline-block", position: "relative", padding: pad, color,
      transform: `translateY(${lift}px) scale(${scale}) rotate(${tilt}deg)` }}>
      {pill > 0 ? (
        <span style={{ position: "absolute", inset: 0, borderRadius: p.fontSize * 0.24,
          background: `linear-gradient(180deg, ${lighter(p.highlight)}, ${p.highlight})`,
          boxShadow: "0 10px 30px rgba(0,0,0,.35)", opacity: pill, transform: `scale(${0.85 + 0.15 * pill})`, zIndex: -1 }} />
      ) : null}
      {text}
    </span>
  );
};

/** sweep: warna sorot mengisi kata dari kiri ke kanan selama kata diucapkan. */
const SweepWord: React.FC<WP> = ({ w, p, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const fill = interpolate(t, [w.start, Math.max(w.end, w.start + 0.08)], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const pad = `0 ${Math.round(p.fontSize * 0.14)}px`;
  return (
    <span style={{ display: "inline-block", position: "relative", padding: pad }}>
      <span>{text}</span>
      <span aria-hidden style={{ position: "absolute", left: 0, top: 0, padding: pad, color: p.highlight,
        clipPath: `inset(0 ${100 - fill}% 0 0)`, WebkitTextStroke: "inherit" }}>{text}</span>
    </span>
  );
};

/** underline: frasa utuh, garis bawah bercahaya meluncur ke kata aktif (diletakkan per kata). */
const UnderWord: React.FC<WP> = ({ w, activeEnd, p, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  // kata < 0,12 dtk: rentang interpolate wajib naik terus, jadi akhir aktif diberi batas bawah (issue #77)
  const end = Math.max(activeEnd, w.start + 0.13);
  const on = interpolate(t, [w.start, w.start + 0.12, end, end + 0.12], [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const pad = `0 ${Math.round(p.fontSize * 0.14)}px`;
  return (
    <span style={{ display: "inline-block", position: "relative", padding: pad, color: on > 0.5 ? p.highlight : p.color,
      transform: `translateY(${-on * p.fontSize * 0.06}px)` }}>
      {text}
      <span style={{ position: "absolute", left: "12%", right: "12%", bottom: -p.fontSize * 0.08, height: p.fontSize * 0.11,
        borderRadius: p.fontSize, background: p.highlight, boxShadow: `0 0 ${p.fontSize * 0.3}px ${alpha(p.highlight, 0.9)}`,
        transform: `scaleX(${on})`, opacity: on, WebkitTextStroke: "0" }} />
    </span>
  );
};

/** card: kata aktif menyala di atas kartu gradasi. */
const CardWord: React.FC<WP> = ({ w, activeEnd, p, text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const active = t >= w.start && t < activeEnd;
  const seen = t >= w.start;
  return (
    <span style={{ display: "inline-block", padding: `0 ${Math.round(p.fontSize * 0.12)}px`,
      color: active ? p.highlight : p.color, opacity: seen ? 1 : 0.45,
      textShadow: active ? `0 0 ${p.fontSize * 0.35}px ${alpha(p.highlight, 0.8)}` : "none",
      transform: `scale(${active ? 1.08 : 1})` }}>
      {text}
    </span>
  );
};

const WORD_VIEW: Record<string, React.FC<WP>> = {
  pill: PopWord, spring: PopWord, sweep: SweepWord, underline: UnderWord, card: CardWord,
};

const BIG_COLORS = (p: CaptionProps) => [p.color, p.highlight, p.cardTo];

export const Captions: React.FC<CaptionProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const family = useFont(p.font);
  const t = frame / fps;
  const idx = p.phrases.findIndex((x) => t >= x.start && t < x.end);
  if (idx < 0) return <AbsoluteFill />;
  const ph = p.phrases[idx];
  const since = frame - Math.round(ph.start * fps);
  const stroke = `${Math.max(2, p.fontSize * 0.035)}px ${p.outline}`;
  const base: React.CSSProperties = {
    position: "absolute", top: ph.y, width: "86%", textAlign: "center", fontFamily: family, fontSize: p.fontSize,
    lineHeight: 1.25, color: p.color, isolation: "isolate", WebkitTextStroke: stroke, paintOrder: "stroke fill",
    textShadow: "0 6px 18px rgba(0,0,0,.55)",
  };
  const show = (s: string) => (p.uppercase ? s.toUpperCase() : s);

  if (p.template === "bigword") {
    // satu kata per frasa: zoom masuk dengan putaran kecil, warna bergantian
    const pop = spring({ frame: since, fps, config: { damping: 8, stiffness: 200, mass: 0.5 } });
    const turn = idx % 2 ? 1 : -1;
    const colors = BIG_COLORS(p);
    return (
      <AbsoluteFill style={{ alignItems: "center" }}>
        <div style={{ ...base, fontSize: p.fontSize * 1.55, color: colors[idx % colors.length],
          transform: `translateY(-50%) scale(${interpolate(pop, [0, 1], [1.8, 1])}) rotate(${interpolate(pop, [0, 1], [10 * turn, 0])}deg)`,
          opacity: interpolate(since, [0, 3], [0, 1], { extrapolateRight: "clamp" }) }}>
          {ph.words.map((w) => show(w.text)).join(" ")}
        </div>
      </AbsoluteFill>
    );
  }

  const View = WORD_VIEW[p.template] ?? PopWord;
  const words = ph.words.map((w, i) => (
    <View key={i} w={w} i={i} p={p} text={show(w.text)} activeEnd={ph.words[i + 1]?.start ?? ph.end} />
  ));
  if (p.template === "card") {
    const pop = spring({ frame: since, fps, config: { damping: 11, stiffness: 160, mass: 0.7 } });
    return (
      <AbsoluteFill style={{ alignItems: "center" }}>
        <div style={{ ...base, width: "auto", maxWidth: "88%", WebkitTextStroke: "0", textShadow: "none",
          padding: `${p.fontSize * 0.22}px ${p.fontSize * 0.34}px`, borderRadius: p.fontSize * 0.32,
          background: `linear-gradient(120deg, ${p.cardFrom}, ${p.cardTo})`,
          boxShadow: `0 ${p.fontSize * 0.18}px ${p.fontSize * 0.5}px rgba(0,0,0,.45)`,
          transform: `translateY(-50%) scale(${interpolate(pop, [0, 1], [0.6, 1])}) rotate(${interpolate(pop, [0, 1], [-4, 0])}deg)`,
          opacity: interpolate(since, [0, 4], [0, 1], { extrapolateRight: "clamp" }) }}>
          {words}
        </div>
      </AbsoluteFill>
    );
  }
  // sweep / underline: frasa utuh masuk halus dari bawah
  const enter = p.template === "sweep" || p.template === "underline"
    ? spring({ frame: since, fps, config: { damping: 14, stiffness: 160 } }) : 1;
  return (
    <AbsoluteFill style={{ alignItems: "center" }}>
      <div style={{ ...base, opacity: enter,
        transform: `translateY(calc(-50% + ${interpolate(enter, [0, 1], [p.fontSize * 0.4, 0])}px))` }}>
        {words}
      </div>
    </AbsoluteFill>
  );
};
