// Subtitle motion graphics: lapisan transparan yang ditumpuk FFmpeg di atas video (clipper/render.py).
// Data (frasa, waktu kata, posisi bebas wajah) dihitung Python, sama dengan mesin ASS; di sini hanya gambarnya.
import React from "react";
import { AbsoluteFill, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export type Word = { text: string; start: number };
export type Phrase = { start: number; end: number; y: number; words: Word[] };
export type CaptionProps = {
  width: number;
  height: number;
  fps: number;
  duration: number;
  template: "pill" | "spring";
  font: string;          // nama file font di folder assets/fonts app
  fontSize: number;      // piksel pada video keluaran
  color: string;
  highlight: string;
  outline: string;
  uppercase: boolean;
  phrases: Phrase[];
};

export const defaultProps: CaptionProps = {
  width: 1080, height: 1920, fps: 30, duration: 3, template: "pill", font: "Poppins-ExtraBold.ttf",
  fontSize: 92, color: "#FFFFFF", highlight: "#FFD400", outline: "#000000", uppercase: true,
  phrases: [{ start: 0, end: 3, y: 1280, words: [{ text: "Contoh", start: 0 }, { text: "subtitle", start: 0.6 }, { text: "Remotion", start: 1.3 }] }],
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

/** Warna hex sedikit lebih terang (ujung atas gradasi pil). */
function lighter(hex: string, amt = 0.35): string {
  const h = hex.replace("#", "");
  if (h.length !== 6) return hex;
  const c = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)).map((v) => Math.round(v + (255 - v) * amt));
  return `rgb(${c.join(",")})`;
}

/** Warna teks yang terbaca di atas pil (gelap untuk pil terang). */
function onColor(hex: string): string {
  const h = hex.replace("#", "");
  if (h.length !== 6) return "#111";
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return 0.299 * r + 0.587 * g + 0.114 * b > 150 ? "#111111" : "#FFFFFF";
}

const WordView: React.FC<{ w: Word; activeEnd: number; p: CaptionProps }> = ({ w, activeEnd, p }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const text = p.uppercase ? w.text.toUpperCase() : w.text;
  const since = frame - Math.round(w.start * fps);
  const pad = `${Math.round(p.fontSize * 0.04)}px ${Math.round(p.fontSize * 0.2)}px`;
  if (since < 0) return <span style={{ display: "inline-block", padding: pad, opacity: 0 }}>{text}</span>;
  const outFrame = Math.round(activeEnd * fps);
  const active = frame < outFrame;
  // pegas sungguhan: membesar melewati 100% lalu mengendap, sambil naik sedikit
  const pop = spring({ frame: since, fps, config: { damping: 9, stiffness: 180, mass: 0.6 } });
  const scale = interpolate(pop, [0, 1], [0.4, 1]);
  const lift = interpolate(pop, [0, 1], [p.fontSize * 0.45, 0]);
  const tilt = active && p.template === "pill" ? interpolate(pop, [0, 1], [-8, -2]) : 0;
  const pill = p.template !== "pill" ? 0 : active ? 1
    : interpolate(frame, [outFrame, outFrame + 4], [1, 0], { extrapolateRight: "clamp" });
  const color = p.template === "pill" ? (pill > 0.5 ? onColor(p.highlight) : p.color) : active ? p.highlight : p.color;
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

export const Captions: React.FC<CaptionProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const family = useFont(p.font);
  const t = frame / fps;
  const ph = p.phrases.find((x) => t >= x.start && t < x.end);
  if (!ph) return <AbsoluteFill />;
  return (
    <AbsoluteFill style={{ alignItems: "center" }}>
      <div style={{
        position: "absolute", top: ph.y, transform: "translateY(-50%)", width: "86%", textAlign: "center",
        fontFamily: family, fontSize: p.fontSize, lineHeight: 1.25, color: p.color, isolation: "isolate",
        WebkitTextStroke: `${Math.max(2, p.fontSize * 0.035)}px ${p.outline}`, paintOrder: "stroke fill",
        textShadow: "0 6px 18px rgba(0,0,0,.55)",
      }}>
        {ph.words.map((w, i) => <WordView key={i} w={w} p={p} activeEnd={ph.words[i + 1]?.start ?? ph.end} />)}
      </div>
    </AbsoluteFill>
  );
};
