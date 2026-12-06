// Galeri gaya subtitle (issue #127): contoh render asli tiap gaya; arahkan kursor = klip pendek, klik = pilih.
import { useState } from "react";
import { api, Gallery, GalleryItem } from "../api";
import { jobText, t } from "../i18n";
import { line } from "./Queue";
import { isActive, useApp } from "../state";
import { useLoad } from "../util";

const NAMES = (): Record<string, [string, string]> => ({
  "ass:pop": [t("Pop", "Pop"), t("Kata aktif membesar sebentar", "The active word grows briefly")],
  "ass:karaoke": [t("Karaoke", "Karaoke"), t("Kata yang diucapkan berubah warna", "The spoken word changes colour")],
  "ass:highlight": [t("Sorot kata", "Word highlight"), t("Kata aktif disorot kotak warna", "The active word gets a colour box")],
  "ass:minimal": [t("Minimal", "Minimal"), t("Teks polos yang memudar", "Plain text that fades")],
  "ass:slide": [t("Geser", "Slide"), t("Frasa naik dari bawah", "The phrase slides up")],
  "ass:bounce": [t("Muncul per kata", "Word by word"), t("Kata muncul satu per satu, barisnya tetap", "Words appear one at a time, the line stays put")],
  "ass:box": [t("Kotak", "Box"), t("Tiap baris di atas kotak gelap", "Each line on a dark box")],
  "ass:word": [t("Satu kata", "One word"), t("Satu kata besar per layar", "One big word at a time")],
  "remotion:pill": [t("Pil", "Pill"), t("Kotak sorot di kata yang diucapkan", "A highlight box on the spoken word")],
  "remotion:spring": [t("Pegas", "Spring"), t("Kata memantul masuk", "Words bounce in")],
  "remotion:sweep": [t("Sapuan karaoke", "Karaoke sweep"), t("Warna mengisi kata", "Colour fills the word")],
  "remotion:bigword": [t("Kata besar", "Big word"), t("Satu kata besar, warna bergantian", "One big word, alternating colours")],
  "remotion:underline": [t("Garis bawah neon", "Neon underline"), t("Garis menyala di bawah kata aktif", "A glowing line under the active word")],
  "remotion:card": [t("Kartu gradasi", "Gradient card"), t("Kartu ungu-oranye di belakang teks", "A purple-orange card behind the text")],
});

export function GalleryCard({ name, desc, image, video, show, on, locked, lockedText, pick }: {
  name: string; desc: string; image: string; video: string; show: boolean; on: boolean; locked?: boolean;
  lockedText?: string; pick: () => void;
}) {
  const [hover, setHover] = useState(false);
  return (
    <button type="button" className={`gal-card${on ? " on" : ""}`} disabled={locked} aria-pressed={on} onClick={pick}
      onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)} onFocus={() => setHover(true)} onBlur={() => setHover(false)}>
      <span className="gal-frame">
        {show ? <img src={image} alt={name} loading="lazy" /> : <span className="gal-empty">{locked ? (lockedText ?? t("Belum terpasang", "Not set up")) : t("Contoh belum dibuat", "Sample not made yet")}</span>}
        {show && hover ? <video src={video} autoPlay muted loop playsInline /> : null}
      </span>
      <span className="gal-name">{name}{on ? <span className="pill ok">{t("dipakai", "in use")}</span> : null}</span>
      <span className="gal-desc">{desc}</span>
    </button>
  );
}

function Card({ item, on, locked, pick }: { item: GalleryItem; on: boolean; locked: boolean; pick: () => void }) {
  const [name, desc] = NAMES()[`${item.engine}:${item.template}`] ?? [item.template, ""];
  return <GalleryCard name={name} desc={desc} image={item.image} video={item.video} show={item.ready || item.engine === "ass"}
    on={on} locked={locked} pick={pick} />;
}

export function SubtitleGallery({ engine, template, motionTemplate, onPick }: {
  engine: "ass" | "remotion"; template: string; motionTemplate: string;
  onPick: (engine: "ass" | "remotion", template: string) => void;
}) {
  const { jobs, addJob, toast, version } = useApp();
  const { data, reload } = useLoad<Gallery>(api.gallery, [version(""), engine, template, motionTemplate]);
  const running = jobs.find((j) => j.kind === "galeri" && isActive(j)) ?? (data?.job && isActive(data.job) ? data.job : null);
  if (!data) return <p className="muted">{t("Memuat contoh gaya...", "Loading style samples...")}</p>;
  const missing = data.items.some((i) => i.engine === "remotion" && !i.ready);
  const make = async () => {
    try { addJob(await api.makeRemotionGallery()); reload(); } catch (e: any) { toast(e.message); }
  };
  const group = (e: "ass" | "remotion", title: string) => (
    <>
      <div className="gal-title">{title}</div>
      <div className="gal-grid">
        {data.items.filter((i) => i.engine === e).map((i) => (
          <Card key={`${i.engine}:${i.template}`} item={i} locked={e === "remotion" && !data.remotion_available}
            on={i.engine === engine && i.template === (e === "ass" ? template : motionTemplate)} pick={() => onPick(e, i.template)} />
        ))}
      </div>
    </>
  );
  return (
    <div className="gal">
      <p className="muted small" style={{ margin: "0 0 8px" }}>
        {data.has_project
          ? t("Contoh memakai satu frame dari proyek terbaru Anda dan pengaturan subtitle sekarang (font, warna, ukuran). Arahkan kursor ke kartu untuk melihat gerakannya, klik untuk memakai.",
              "Samples use a frame from your latest project and your current subtitle settings (font, colours, size). Hover a card to see it move, click to use it.")
          : t("Contoh memakai latar polos karena belum ada proyek. Arahkan kursor ke kartu untuk melihat gerakannya, klik untuk memakai.",
              "Samples use a plain background because there is no project yet. Hover a card to see it move, click to use it.")}
      </p>
      {group("ass", t("Mesin biasa (cepat)", "Standard engine (fast)"))}
      {group("remotion", t("Motion graphics (Remotion)", "Motion graphics (Remotion)"))}
      {data.remotion_available ? (
        <div className="row" style={{ marginTop: 8, gap: 10, alignItems: "center" }}>
          {running
            ? <span className="muted small">{jobText(running.step) || jobText(running.title)} {line(running)}</span>
            : missing
              ? <button className="btn sm" onClick={make}>{t("Buat contoh Remotion (sekitar 30 detik)", "Make the Remotion samples (about 30 seconds)")}</button>
              : <button className="btn sm ghost" onClick={make}>{t("Buat ulang contoh Remotion", "Remake the Remotion samples")}</button>}
        </div>
      ) : <p className="muted small" style={{ marginTop: 8 }}>{t("Pasang Remotion di bawah untuk memakai dan melihat gaya motion graphics.", "Set up Remotion below to use and preview the motion graphics styles.")}</p>}
    </div>
  );
}
