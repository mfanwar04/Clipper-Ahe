// Dua bahasa tampilan: Bahasa Indonesia dan English (UK). Pilihan disimpan di pengaturan (`ui.language`):
// "auto" mengikuti bahasa Windows (Edge memberi bahasa tampilan Windows lewat navigator.language).
//
// Cara pakai: t("teks Indonesia", "English (UK) text"). Kedua bahasa ditulis berdampingan di kode agar
// tidak ada teks yang lupa diterjemahkan. Ejaan Inggris memakai gaya UK (colour, cancelled, analyse).
export type Lang = "id" | "en";
export type LangPref = "auto" | Lang;

const CACHE = "clipper.lang"; // salinan pilihan terakhir agar halaman langsung tampil dalam bahasa yang benar

export function resolveLang(pref: string | null | undefined): Lang {
  if (pref === "id" || pref === "en") return pref;
  const langs = navigator.languages?.length ? navigator.languages : [navigator.language];
  return /^(id|ms)\b/i.test(langs[0] ?? "") ? "id" : "en";
}

function cached(): LangPref {
  try {
    const v = localStorage.getItem(CACHE);
    return v === "id" || v === "en" ? v : "auto";
  } catch {
    return "auto";
  }
}

let lang: Lang = resolveLang(cached());
document.documentElement.lang = lang === "en" ? "en-GB" : "id";

export const getLang = () => lang;

/** Ganti bahasa (pemanggil bertanggung jawab menggambar ulang tampilan). */
export function applyLang(pref: LangPref): Lang {
  lang = resolveLang(pref);
  document.documentElement.lang = lang === "en" ? "en-GB" : "id";
  try {
    if (pref === "auto") localStorage.removeItem(CACHE);
    else localStorage.setItem(CACHE, pref);
  } catch { /* penyimpanan browser tidak tersedia: tidak apa-apa */ }
  return lang;
}

export const t = (id: string, en: string) => (lang === "en" ? en : id);

/** Untuk tanggal/angka (Intl). */
export const locale = () => (lang === "en" ? "en-GB" : "id-ID");

/** Desimal: koma untuk Indonesia, titik untuk Inggris. */
export const dec = (n: number, digits = 1) => {
  const s = n.toFixed(digits);
  return lang === "id" ? s.replace(".", ",") : s;
};

// --- teks dari server: judul dan langkah pekerjaan antrian ---------------------------------------------
// Server (dan CLI) menulis teks ini dalam bahasa Indonesia, juga yang sudah tersimpan di jobs.json.
// Pola dicocokkan dari awal; "$1" = bagian yang ditangkap (nama proyek, id klip, angka).
const JOB_TEXT: [RegExp, string][] = [
  [/^Video baru: (.*)$/, "New video: $1"],
  [/^Transkripsi: (.*)$/, "Transcription: $1"],
  [/^Pilih klip \(Arahan\): (.*)$/, "Find clips (guided): $1"],
  [/^Pilih klip \(Otomatis\): (.*)$/, "Find clips (automatic): $1"],
  [/^Klip manual: judul \+ teaser \(AI\)$/, "Manual clip: title + teaser (AI)"],
  [/^Klip manual: (.*)$/, "Manual clip: $1"],
  [/^Daftar permintaan \((\d+) klip\): (.*)$/, "Request list ($1 clips): $2"],
  [/^Render semua \((\d+) klip\): (.*)$/, "Render all ($1 clips): $2"], // "Render clip01, clip02: ..." sudah netral
  [/^Koreksi transkrip \(AI\): (.*)$/, "Transcript check (AI): $1"],
  [/^Judul & teaser baru \(AI\) (\S+): (.*)$/, "New title & teaser (AI) $1: $2"],
  [/^Teaser lain \(AI\) (\S+): (.*)$/, "Another teaser (AI) $1: $2"],
  [/^Mencari judul & teaser baru \(AI\)$/, "Finding a new title & teaser (AI)"],
  [/^Mencari teaser lain \(AI\)$/, "Finding another teaser (AI)"],
  [/^Teaser dimatikan di Pengaturan > Judul & teaser\.$/, "Teasers are turned off in Settings > Title & teaser."],
  [/^AI gagal mencari teaser: (.*)$/, "AI could not find a teaser: $1"],
  [/^Menyalin video ke folder proyek$/, "Copying the video into the project folder"],
  [/^Mengunduh video$/, "Downloading the video"],
  [/^Unduhan selesai, menggabungkan$/, "Download finished, merging"],
  [/^Video siap$/, "Video ready"],
  [/^Memuat model Whisper$/, "Loading the Whisper model"],
  [/^Transkripsi \((\w+)\)$/, "Transcription ($1)"],
  [/^Transkripsi lewat API$/, "Transcription via the internet"],
  [/^Transkripsi selesai$/, "Transcription finished"],
  [/^Memilih klip \+ teaser \(AI\)$/, "Choosing clips + teasers (AI)"],
  [/^Menyiapkan klip permintaan \(AI\)$/, "Preparing requested clips (AI)"],
  [/^AI memeriksa transkrip \((\d+\/\d+)\)$/, "AI checking the transcript ($1)"],
  [/^AI memeriksa transkrip$/, "AI checking the transcript"],
  [/^(\d+) usulan$/, "$1 suggestions"],
  [/^Analisis suara$/, "Voice analysis"],
  [/^(\S+) - analisis wajah$/, "$1 - face analysis"],
  [/^(\S+) - render video$/, "$1 - rendering video"],
  [/^(\S+) - selesai$/, "$1 - done"],
  [/^Membatalkan\.\.\.$/, "Cancelling..."],
  // pasang Remotion (clipper/remotion_setup.py) + render dengan Remotion
  [/^Pasang Remotion$/, "Set up Remotion"],
  [/^Contoh gaya Remotion$/, "Remotion style samples"],
  [/^Contoh gaya (\S+)$/, "Style sample: $1"],
  [/^Mengunduh Node\.js$/, "Downloading Node.js"],
  [/^Memasang paket Remotion$/, "Installing Remotion packages"],
  [/^Mengunduh browser Remotion$/, "Downloading the Remotion browser"],
  [/^Menyiapkan subtitle Remotion$/, "Preparing Remotion subtitles"],
  [/^(\S+) - subtitle Remotion$/, "$1 - Remotion subtitles"],
  // update yt-dlp (clipper/ytdlp.py)
  [/^Update yt-dlp$/, "Update yt-dlp"],
  [/^Memperbarui yt-dlp$/, "Updating yt-dlp"],
  // scan sistem + benchmark (clipper/sysbench.py)
  [/^Scan sistem \+ benchmark$/, "System scan + benchmark"],
  [/^Scan sistem$/, "Scanning the system"],
  [/^Menyiapkan audio uji$/, "Preparing the test audio"],
  [/^Tes transkripsi: (\S+) di (GPU|CPU) \((\w+)\)$/, "Transcription test: $1 on $2 ($3)"],
  [/^Tes render (\d+) dtk: (GPU|CPU)$/, "Render test, $1 s: $2"],
  [/^Memilih pengaturan$/, "Choosing settings"],
  [/^Terputus: app ditutup atau laptop mati saat pekerjaan berjalan\.$/, "Interrupted: the app was closed or the laptop shut down while this was running."],
  [/^Tidak ada klip untuk dirender\.$/, "There are no clips to render."],
  [/^Tidak ada rentang waktu yang terbaca\. Contoh baris rentang: (.*)$/, "No time range could be read. Example range line: $1"],
  // pemeriksaan daftar permintaan (clipper/requests.py)
  [/^waktu '(.*)' dibaca (.*)$/, "time '$1' read as $2"],
  [/^dipotong sampai akhir video (.*)$/, "cut at the end of the video $1"],
  [/^pendek \((\d+) dtk\)$/, "short ($1 s)"],
  [/^panjang \((\d+) dtk\)$/, "long ($1 s)"],
  [/^tanpa judul: judul dibuat AI$/, "no title: the AI will write one"],
  [/^baris (\d+) \((.*)\): waktu selesai tidak setelah waktu mulai, dilewati\.$/, "line $1 ($2): the end time is not after the start time, skipped."],
  [/^baris (\d+) \((.*)\): mulai setelah video berakhir \((.*)\), dilewati\.$/, "line $1 ($2): starts after the video ends ($3), skipped."],
  [/^baris (\d+) \((.*)\): sama dengan permintaan sebelumnya, dilewati\.$/, "line $1 ($2): same as an earlier request, skipped."],
];

/** Terjemahkan teks pekerjaan dari server; teks yang tidak dikenal dibiarkan apa adanya. */
export function jobText(s: string): string {
  if (lang === "id" || !s) return s;
  for (const [re, en] of JOB_TEXT) if (re.test(s)) return s.replace(re, en);
  return s;
}
