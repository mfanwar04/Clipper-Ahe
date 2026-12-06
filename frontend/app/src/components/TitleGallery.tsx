// Galeri gaya dan animasi judul (issue #128): contoh render asli, hover = klip, klik = pilih.
import { api, TitleGallery as Data } from "../api";
import { t } from "../i18n";
import { useLoad } from "../util";
import { GalleryCard } from "./SubtitleGallery";

type Kind = "style" | "in" | "out";

const NAMES = (): Record<string, [string, string]> => ({
  "style:headline": [t("Headline", "Headline"), t("Huruf besar bergaris tepi tebal", "Big capitals with a thick outline")],
  "style:box": [t("Kotak warna", "Colour box"), t("Tiap baris di atas kotak berwarna", "Each line on a coloured box")],
  "style:dim": [t("Layar digelapkan", "Darkened screen"), t("Layar menggelap selama judul tampil", "The screen dims while the title shows")],
  "style:accent": [t("Dua warna", "Two colours"), t("Separuh akhir kata berwarna aksen", "The last half of the words in the accent colour")],
  "style:clean": [t("Bersih", "Clean"), t("Tanpa garis tepi, bayangan lembut", "No outline, a soft shadow")],
  "in:pop": [t("Menghentak", "Punch"), t("Jatuh dari besar ke ukuran normal", "Drops from large to normal size")],
  "in:slide": [t("Naik dari bawah", "Rise from below"), t("Naik pelan ke posisinya", "Rises gently into place")],
  "in:zoom": [t("Membesar", "Zoom"), t("Membesar dari kecil", "Grows from small")],
  "in:type": [t("Per kata", "Word by word"), t("Kata muncul satu per satu", "Words appear one at a time")],
  "in:drop": [t("Jatuh", "Drop"), t("Jatuh dari atas lalu memantul", "Falls from above and bounces")],
  "in:fade": [t("Memudar", "Fade"), t("Muncul perlahan", "Appears slowly")],
  "out:fade": [t("Memudar", "Fade"), t("Menghilang perlahan", "Fades away")],
  "out:zoom": [t("Membesar", "Zoom"), t("Membesar lalu hilang", "Grows then disappears")],
  "out:shrink": [t("Mengecil", "Shrink"), t("Mengecil lalu hilang", "Shrinks then disappears")],
  "out:none": [t("Langsung hilang", "Cut"), t("Hilang seketika", "Vanishes at once")],
});

export function TitleGallery({ look, style, titleIn, titleOut, onPick }: {
  look: string; style: string; titleIn: string; titleOut: string; onPick: (field: "style" | "title_in" | "title_out", value: string) => void;
}) {
  const { data } = useLoad<Data>(api.titleGallery, [look]);
  if (!data) return <p className="muted">{t("Memuat contoh judul...", "Loading title samples...")}</p>;
  const group = (kind: Kind, title: string, field: "style" | "title_in" | "title_out", current: string) => (
    <>
      <div className="gal-title">{title}</div>
      <div className="gal-grid">
        {data[kind].map((c) => {
          const [name, desc] = NAMES()[`${kind}:${c.name}`] ?? [c.name, ""];
          return <GalleryCard key={c.name} name={name} desc={desc} image={c.image} video={c.video} show on={c.name === current}
            pick={() => onPick(field, c.name)} />;
        })}
      </div>
    </>
  );
  return (
    <div className="gal">
      <p className="muted small" style={{ margin: "0 0 8px" }}>
        {data.has_project
          ? t("Contoh memakai satu frame dari proyek terbaru Anda, font dan warna judul sekarang. Arahkan kursor ke kartu untuk melihat gerakannya, klik untuk memakai.",
              "Samples use a frame from your latest project and your current title font and colours. Hover a card to see it move, click to use it.")
          : t("Contoh memakai latar polos karena belum ada proyek. Arahkan kursor ke kartu untuk melihat gerakannya, klik untuk memakai.",
              "Samples use a plain background because there is no project yet. Hover a card to see it move, click to use it.")}
      </p>
      {group("style", t("Gaya judul", "Title style"), "style", style)}
      {group("in", t("Animasi masuk", "Entrance animation"), "title_in", titleIn)}
      {group("out", t("Animasi keluar", "Exit animation"), "title_out", titleOut)}
    </div>
  );
}
