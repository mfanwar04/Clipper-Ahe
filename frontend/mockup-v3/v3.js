/* Clipper Hebat v1.0: mockup klik. Data contoh buatan (bukan data pemilik); tidak ada video asli. */
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const ic = {
  home: "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10", film: "M4 4h16v16H4zM4 9h16M4 15h16M9 4v16M15 4v16", sliders: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z",
  activity: "M22 12h-4l-3 9L9 3l-3 9H2", play: "M7 4l13 8-13 8z", pause: "M7 4h4v16H7zM13 4h4v16h-4z", check: "M5 12l5 5 9-10", x: "M6 6l12 12M18 6L6 18", plus: "M12 5v14M5 12h14", minus: "M5 12h14", more: "M5 12h0M12 12h0M19 12h0",
  undo: "M9 14L4 9l5-5M4 9h11a5 5 0 010 10h-3", redo: "M15 14l5-5-5-5M20 9H9a5 5 0 000 10h3", save: "M5 4h11l3 3v13H5zM8 4v6h8V4M8 20v-6h8v6", back: "M15 6l-6 6 6 6", chev: "M6 9l6 6 6-6", right: "M9 6l6 6-6 6",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16", link: "M10 14a5 5 0 007 0l3-3a5 5 0 00-7-7l-1 1M14 10a5 5 0 00-7 0l-3 3a5 5 0 007 7l1-1", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", copy: "M9 9h11v11H9zM5 15V4h11", dl: "M12 4v12M7 11l5 5 5-5M4 20h16",
  folder: "M3 6h6l2 2h10v11H3z", edit: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4", warn: "M12 3l10 18H2zM12 10v5M12 18h0", ok: "M12 21a9 9 0 100-18 9 9 0 000 18zM8 12l3 3 5-6", info: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v6M12 8h0",
  sparkle: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2zM19 15l1 3 3 1-3 1-1 3-1-3-3-1 3-1z", music: "M9 18V5l12-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM21 16a3 3 0 11-6 0 3 3 0 016 0z", type: "M5 6V4h14v2M12 4v16M9 20h6", cam: "M3 7h12v10H3zM15 11l6-3v8l-6-3",
  user: "M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0", bulb: "M9 18h6M10 21h4M12 3a6 6 0 00-4 10c1 1 1 2 1 3h6c0-1 0-2 1-3a6 6 0 00-4-10z", search: "M11 18a7 7 0 100-14 7 7 0 000 14zM21 21l-5-5", moon: "M20 14A8 8 0 019 3a8 8 0 1011 11z", star: "M12 3l2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2 6.4 20.3l1.2-6.3L3 9.6l6.3-.8z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", list: "M8 6h13M8 12h13M8 18h13M3 6h0M3 12h0M3 18h0", mic: "M12 3a3 3 0 00-3 3v6a3 3 0 006 0V6a3 3 0 00-3-3zM5 11a7 7 0 0014 0M12 18v3", key: "M15 7a4 4 0 11-3 6.6L4 21v-3H2v-3h3l5-5A4 4 0 0115 7z", pal: "M12 3a9 9 0 100 18c1.5 0 2-1 1.5-2s-.5-2 1-2H17a4 4 0 004-4 9 9 0 00-9-10z", dollar: "M12 3v18M16 7H10a3 3 0 000 6h4a3 3 0 010 6H8", laptop: "M5 5h14v10H5zM2 19h20", refresh: "M20 11A8 8 0 006 6L4 8M4 4v4h4M4 13a8 8 0 0014 5l2-2M20 20v-4h-4",
};
const I = (n, c = "") => `<svg class="i ${c}" viewBox="0 0 24 24" aria-hidden="true"><path d="${ic[n] || ""}"/></svg>`;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/* ---------- data contoh ---------- */
const CLIPS = [
  { id: "clip01", h: 285, score: 92, title: "Kenapa Atlet Bisa Kena Serangan Jantung?", hook: "Atlet kok bisa serangan jantung saat olahraga?", teaser: "strong", tnote: "Pertanyaan yang langsung dijawab klip ini.", s: 382, e: 437, state: "ok", v: 2 },
  { id: "clip02", h: 265, score: 88, title: "Usia 40-an: Jangan Ikut Dosis Olahraga Anak 20-an", hook: "Umur 40-an jangan ikut dosis anak 20-an", teaser: "weak", tnote: "Teaser lemah: kalimatnya bergantung pada kata 'dia'. Disarankan cari teaser lain.", s: 550, e: 608, state: "ok", v: 1 },
  { id: "clip03", h: 305, score: 86, title: "Rajin Naik Gunung tapi Pembuluh Jantung Tersumbat", hook: "Rajin naik gunung, tiga pembuluh tersumbat", teaser: "strong", tnote: "Teaser kuat dan jelas.", s: 810, e: 897, state: "dirty", v: 1 },
  { id: "clip04", h: 245, score: 85, title: "Bukan Genetik: Ini yang Menurunkan Penyakit Jantung", hook: "Bukan genetik, ini penyebab utamanya", teaser: "none", tnote: "Tanpa teaser: tidak ada potongan yang cukup kuat.", s: 82, e: 157, state: "none" },
  { id: "clip05", h: 325, score: 81, title: "Cek Jantung Apa yang Wajib Sebelum Lari Maraton", hook: "Mau lari maraton? Cek ini dulu", teaser: "strong", tnote: "Teaser kuat.", s: 1210, e: 1275, state: "none" },
  { id: "clip06", h: 205, score: 78, title: "Makan Telur Tiap Hari: Aman atau Berbahaya?", hook: "Telur tiap hari, aman atau bahaya?", teaser: "weak", tnote: "Teaser lemah (5/10).", s: 1500, e: 1560, state: "none" },
  { id: "clip07", h: 345, score: 74, title: "Sakit Dada Kiri Pasti Jantung? Belum Tentu", hook: "Sakit dada kiri pasti jantung?", teaser: "strong", tnote: "Teaser kuat.", s: 1730, e: 1792, state: "none" },
  { id: "clip08", h: 225, score: 70, title: "Berapa Kali Seminggu Olahraga yang Ideal", hook: "Seminggu berapa kali ideal?", teaser: "none", tnote: "Tanpa teaser.", s: 2010, e: 2075, state: "none" },
];
const PROJECTS = [
  { id: "p1", name: "Bikin Podcast Sekalian Konsultasi", h: 285, dur: 3030, clips: 10, rendered: 10, date: "3 Des", status: "ok", label: "10 klip siap", next: "hasil" },
  { id: "p2", name: "Uji rilis v0.5.0 (10 menit)", h: 205, dur: 600, clips: 7, rendered: 3, date: "4 Des", status: "warn", label: "Menunggu review (4 belum dirender)", next: "review" },
  { id: "p3", name: "Mahluk Halus Part 2: Jin, Iblis & Bisnis Ketakutan", h: 330, dur: 1861, clips: 0, rendered: 0, date: "6 Des", status: "info", label: "Siap pilih klip", next: "pilih" },
];
const SAMPLE_WORDS = "kalau dia punya pelak mas radit gak ketahuan timbul serangan jantung salah satu akar dia penyakit jantung hipertensi dan diabetes mas radit. karena sekali kita bikin informasi untuk masyarakat jantung ini masih menjadi banyak penyebab kematian terutama pada usia produktif dan olahragawan yang merasa sehat padahal ada kelainan tersembunyi".split(" ");
const FONTS = ["Anton", "Bebas Neue", "Poppins Black", "Passion One", "Lilita One", "Titan One"];

/* ---------- state ---------- */
const S = {
  route: "/", theme: localStorage.getItem("v3theme") || "auto", sel: new Set(["clip01", "clip03"]), cur: "clip01", filter: "all", view: "grid",
  jobs: [
    { id: "j1", title: "Transkripsi: Mahluk Halus Part 2", p: 0.46, run: true, start: Date.now() - 154000 },
    { id: "j2", title: "Render clip05 (Bikin Podcast)", p: 0, run: false, wait: true },
    { id: "j3", title: "Pilih klip: Uji rilis v0.5.0", fail: true, err: "AI tidak menjawab: Anthropic mengembalikan kesalahan 529 (server sibuk). Coba lagi beberapa menit lagi atau ganti model di Pengaturan > AI." },
  ],
  drawer: false, undo: [], redo: [], ed: null, style: { ttl: "headline", font: "Anton", tin: "pop", sub: "pill", pos: "center", up: true, size: 70, c1: "#ffffff", c2: "#851a87", hl: "#ffd400", logo: true, dim: false },
  results: { up: new Set(["clip02"]) }, setTab: "umum", note: true, preset: "Klasik", presetDirty: false, speech: false, saved: 0,
};
const applyTheme = () => {
  const dark = S.theme === "dark" || (S.theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
};
applyTheme();

/* ---------- util UI ---------- */
function toast(msg, kind = "ok", act, ms = 4500) {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `${I(kind === "bad" ? "warn" : kind === "info" ? "info" : "ok", "k")}<div class="grow sm">${msg}</div>${act ? `<button class="t-act">${act.label}</button>` : ""}<button class="t-x" aria-label="Tutup">${I("x", "sm")}</button>`;
  $("#toasts").append(el);
  const close = () => { el.classList.add("out"); setTimeout(() => el.remove(), 220); };
  $(".t-x", el).onclick = close;
  if (act) $(".t-act", el).onclick = () => { act.fn(); close(); };
  if (kind !== "bad") setTimeout(close, ms);
}
function dialog(html, wide) {
  const o = $("#overlay");
  o.innerHTML = `<div class="scrim" id="scrim"><div class="dialog ${wide ? "wide" : ""}" role="dialog" aria-modal="true">${html}</div></div>`;
  const close = () => { o.innerHTML = ""; removeEventListener("keydown", esc2); };
  const esc2 = (e) => e.key === "Escape" && close();
  addEventListener("keydown", esc2);
  $("#scrim").onmousedown = (e) => e.target.id === "scrim" && close();
  $$("[data-close]", o).forEach((b) => (b.onclick = close));
  return { close, root: o };
}
function confirmDlg({ title, body, ok, danger, fn }) {
  const d = dialog(`<h3>${title}</h3><p class="muted sm" style="margin:0 0 20px">${body}</p><div class="row" style="justify-content:flex-end"><button class="btn" data-close>Batal</button><button class="btn ${danger ? "bad" : "pri"}" id="cok">${ok}</button></div>`);
  $("#cok").onclick = () => { d.close(); fn(); };
  $("#cok").focus();
}
function menu(anchor, items) {
  $$(".menu").forEach((m) => m.remove());
  const m = document.createElement("div");
  m.className = "menu";
  m.innerHTML = items.map((it) => it === "-" ? "<hr>" : `<button class="${it.danger ? "danger" : ""}">${it.icon ? I(it.icon, "sm") : ""}${it.label}</button>`).join("");
  document.body.append(m);
  const r = anchor.getBoundingClientRect();
  m.style.top = Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8) + "px";
  m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 8) + "px";
  let k = 0;
  $$("button", m).forEach((b) => { const it = items.filter((x) => x !== "-")[k++]; b.onclick = () => { m.remove(); it.fn(); }; });
  setTimeout(() => addEventListener("click", () => m.remove(), { once: true }), 0);
}
const thumb = (c, cls = "", extra = "") => `<div class="thumb ${cls}" style="--h:${c.h}"><div class="person"></div>${cls.includes("wide") ? "" : `<div class="tt">${esc(c.hook)}</div>`}${extra}</div>`;
const go = (r) => { location.hash = r; };
const savedFlash = () => { const e = $(".saved"); if (e) { e.classList.add("on"); clearTimeout(S.saved); S.saved = setTimeout(() => e.classList.remove("on"), 1500); } };

/* ---------- kerangka ---------- */
function shell(content, { crumbs, actions = "", flush = false }) {
  const run = S.jobs.find((j) => j.run), nrun = S.jobs.filter((j) => j.run || j.wait).length, nfail = S.jobs.filter((j) => j.fail).length;
  const on = (p) => (p === "/" ? S.route === "/" : S.route.startsWith(p));
  $("#app").innerHTML = `<div class="shell">
  <aside class="side">
    <div class="brand"><div class="logo">${I("play")}</div>Clipper Hebat</div>
    <button class="nav ${on("/") && S.route === "/" ? "on" : ""}" data-go="/">${I("home")}Beranda</button>
    <button class="nav ${on("/proyek") ? "on" : ""}" data-go="/proyek">${I("film")}Proyek</button>
    <button class="nav ${on("/gaya") ? "on" : ""}" data-go="/gaya">${I("sliders")}Gaya video</button>
    <button class="nav ${on("/pengaturan") ? "on" : ""}" data-go="/pengaturan">${I("gear")}Pengaturan</button>
    <div class="spacer"></div>
    ${run ? `<button class="act-mini" id="openact"><div class="row between xs"><b>${esc(run.title.split(":")[0])}</b><span class="muted">${Math.round(run.p * 100)}%</span></div><div class="bar run"><i style="width:${run.p * 100}%"></i></div><div class="xs muted" style="margin-top:4px">sisa ~3:20 | selesai ~16:42</div></button>` : ""}
    <div class="foot">
      <button class="nav" id="openact2">${I("activity")}Aktivitas ${nfail ? `<span class="badge-n" style="background:var(--bad)">${nfail}</span>` : nrun ? `<span class="badge-n">${nrun}</span>` : ""}</button>
      <button class="nav" id="helpbtn">${I("bulb")}Bantuan & laporan</button>
      <div class="xs muted" style="padding:4px 12px">Versi 1.0.0 <span class="badge info" style="margin-left:4px">tersedia 1.0.1</span></div>
    </div>
  </aside>
  <div class="pane">
    <header class="topbar"><nav class="crumbs" aria-label="Lokasi">${crumbs}</nav><div class="grow"></div>${actions}</header>
    <main class="content ${flush ? "flush" : ""}" id="content"><div class="page-in" style="height:${flush ? "100%" : "auto"}">${content}</div></main>
  </div></div>
  ${S.note ? `<div class="mk-note"><button id="hidenote" aria-label="Tutup">${I("x", "sm")}</button><b>Mockup klik v1.0.</b> Semua data contoh. Coba: seret video ke Beranda, pilih klip di Review, seret garis ungu di timeline editor, ubah gaya di Gaya video, tekan Ctrl+Z di editor.</div>` : ""}`;
  $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $("#openact") && ($("#openact").onclick = openDrawer); $("#openact2").onclick = openDrawer;
  $("#helpbtn").onclick = () => toast("Bantuan & laporan: membuat laporan untuk pemilik, tanpa video dan kunci API.", "info");
  $("#hidenote") && ($("#hidenote").onclick = () => { S.note = false; $(".mk-note").remove(); });
}
const crumb = (...parts) => parts.map((p, i) => (i < parts.length - 1 ? `<a data-go="${p[1]}">${p[0]}</a><span class="sep">/</span>` : `<b>${p[0]}</b>`)).join("");

/* ---------- laci aktivitas ---------- */
function openDrawer() {
  if ($(".drawer")) return;
  const d = document.createElement("div");
  d.innerHTML = `<div class="scrim" style="place-items:stretch end;padding:0;background:rgba(20,8,24,.25)" id="dscrim"><aside class="drawer" role="dialog" aria-label="Aktivitas"></aside></div>`;
  document.body.append(d);
  const paint = () => {
    const ae = $(".drawer", d); if (!ae) return;
    ae.innerHTML = `<header><b style="font-size:var(--t-lg)">Aktivitas</b><button class="btn ghost ico sm" id="dx" aria-label="Tutup">${I("x")}</button></header><div class="body">${S.jobs.map((j) => `<div class="job ${j.fail ? "fail" : ""}">
      <div class="row between"><b class="sm">${esc(j.title)}</b>${j.fail ? '<span class="badge bad">gagal</span>' : j.run ? '<button class="btn ghost ico sm" data-cancel="' + j.id + '" aria-label="Batalkan">' + I("x", "sm") + "</button>" : '<span class="badge">menunggu</span>'}</div>
      ${j.fail ? `<p class="xs" style="margin:var(--s2) 0">${esc(j.err)}</p><div class="row"><button class="btn sm" data-retry="${j.id}">Coba lagi</button><button class="btn sm ghost" data-rep="1">Laporkan</button></div>` :
        `<div class="bar ${j.run ? "run" : ""}"><i style="width:${(j.p || 0) * 100}%"></i></div><div class="xs muted" style="margin-top:4px;font-family:ui-monospace,Consolas,monospace">${j.run ? `${Math.round(j.p * 100)}% | berjalan ${fmt((Date.now() - j.start) / 1000)} | sisa ~3:20 | selesai ~16:42` : "menunggu giliran"}</div>`}
    </div>`).join("")}<h3 class="sm muted" style="margin:var(--s3) 0 0">Selesai hari ini</h3><div class="job"><div class="row between"><b class="sm">Render 3 klip (Uji rilis v0.5.0)</b><span class="badge ok">${I("check", "sm")}selesai 1:38</span></div></div></div>`;
    $("#dx", d).onclick = close;
    $$("[data-retry]", d).forEach((b) => (b.onclick = () => { const j = S.jobs.find((x) => x.id === b.dataset.retry); j.fail = false; j.wait = true; j.p = 0; paint(); toast("Pekerjaan dijalankan lagi", "info"); }));
    $$("[data-cancel]", d).forEach((b) => (b.onclick = () => confirmDlg({ title: "Batalkan pekerjaan?", body: "Transkripsi dihentikan dan hasil sementara dibuang. Anda bisa menjalankannya lagi.", ok: "Batalkan pekerjaan", danger: true, fn: () => { S.jobs = S.jobs.filter((x) => x.id !== b.dataset.cancel); paint(); route(); } })));
    $$("[data-rep]", d).forEach((b) => (b.onclick = () => toast("Laporan dibuat: laporan-20261206.zip (tanpa video dan kunci API)", "ok")));
  };
  const close = () => { clearInterval(iv); removeEventListener("keydown", k); d.remove(); };
  const k = (e) => e.key === "Escape" && close();
  addEventListener("keydown", k);
  $("#dscrim", d).onmousedown = (e) => e.target.id === "dscrim" && close();
  paint(); const iv = setInterval(paint, 1000);
}
setInterval(() => { const j = S.jobs.find((x) => x.run); if (j) { j.p = Math.min(0.99, j.p + 0.004); const b = $(".act-mini .bar i"); if (b) b.style.width = j.p * 100 + "%"; const t = $(".act-mini .muted"); if (t) t.textContent = Math.round(j.p * 100) + "%"; const pb = $("#pbar"); if (pb) { pb.style.width = j.p * 100 + "%"; $("#ptxt").textContent = Math.round(j.p * 100) + "%"; } } }, 1000);

/* ---------- Beranda ---------- */
function Home() {
  shell(`<div class="wrap-w"><h1>Selamat datang kembali</h1><p class="lead">Seret video panjang ke sini. AI mengusulkan klip, Anda memilih, app merender.</p>
  <div style="display:grid;grid-template-columns:1.15fr 1fr;gap:var(--s5);align-items:start">
    <div class="col" style="gap:var(--s3)">
      <button class="drop" id="drop"><div class="big">${I("upload", "lg")}</div><b style="font-size:var(--t-lg)">Tarik video ke sini</b><div class="muted sm" style="margin-top:4px">atau klik untuk memilih dari laptop (MP4, MOV, MKV)</div></button>
      <div class="row"><input type="text" id="src" placeholder="atau tempel jalur file / link YouTube" aria-label="Jalur file atau link YouTube"><button class="btn pri" id="go" disabled>Mulai</button></div>
      <div class="xs muted" id="det">Gunakan video milik sendiri, tanpa subtitle bawaan.</div>
    </div>
    <div><div class="row between" style="margin-bottom:var(--s3)"><h2 style="margin:0">Lanjutkan pekerjaan</h2><button class="btn ghost sm" data-go="/proyek">Lihat semua</button></div>
    <div class="col" style="gap:var(--s3)">${PROJECTS.map((p) => `<button class="pcard" style="flex-direction:row" data-open="${p.id}"><div style="width:96px;flex:none">${thumb({ h: p.h, hook: "" }, "wide")}</div><div class="meta grow" style="padding:var(--s3)"><b class="sm" style="line-height:1.3">${esc(p.name)}</b><div class="row wrap"><span class="badge ${p.status}">${p.label}</span></div><span class="btn sm ${p.next === "review" ? "pri" : ""}" style="align-self:flex-start">${{ hasil: "Lihat hasil", review: "Lanjut review", pilih: "Pilih klip" }[p.next]} ${I("right", "sm")}</span></div></button>`).join("")}</div></div>
  </div></div>`, { crumbs: crumb(["Beranda", "/"]) });
  $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go)));
  $$("[data-open]").forEach((b) => (b.onclick = () => go(`/proyek/${b.dataset.open}/${PROJECTS.find((p) => p.id === b.dataset.open).next}`)));
  const drop = $("#drop"), src = $("#src"), btn = $("#go");
  ["dragenter", "dragover"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", () => start("podcast-baru.mp4")); drop.onclick = () => start("podcast-baru.mp4");
  src.oninput = () => { const v = src.value.trim(), yt = /^https?:\/\//.test(v); btn.disabled = !v; $("#det").innerHTML = !v ? "Gunakan video milik sendiri, tanpa subtitle bawaan." : yt ? `${I("link", "sm")} Link YouTube terdeteksi. Video akan diunduh lalu ditranskripsi.` : `${I("film", "sm")} Jalur file terdeteksi.`; };
  btn.onclick = () => start(src.value.trim());
  function start(n) { S.jobs.unshift({ id: "j" + Date.now(), title: "Transkripsi: " + n, p: 0.02, run: true, start: Date.now() }); S.jobs.forEach((j, i) => i && (j.run = false, j.wait = !j.fail && j.wait !== undefined ? true : j.wait)); toast("Video masuk. Anda dibawa ke proyek barunya.", "ok"); go("/proyek/p3/transkrip"); }
}

/* ---------- Proyek ---------- */
function Projects() {
  shell(`<div class="wrap-w"><div class="row between wrap" style="margin-bottom:var(--s4)"><div><h1>Proyek</h1><p class="lead" style="margin:0">Satu proyek = satu video sumber.</p></div>
  <div class="row"><div style="position:relative"><input type="text" id="q" placeholder="Cari proyek" style="width:220px;padding-left:34px" aria-label="Cari proyek"><span style="position:absolute;left:10px;top:9px;color:var(--faint)">${I("search", "sm")}</span></div>
  <div class="seg"><button class="${S.view === "grid" ? "on" : ""}" data-v="grid" aria-label="Kisi">${I("grid", "sm")}</button><button class="${S.view === "list" ? "on" : ""}" data-v="list" aria-label="Daftar">${I("list", "sm")}</button></div>
  <button class="btn pri" data-go="/">${I("plus", "sm")}Video baru</button></div></div>
  <div class="${S.view === "grid" ? "pgrid" : "col"}" id="plist"></div></div>`, { crumbs: crumb(["Proyek", "/proyek"]) });
  const paint = () => {
    const q = $("#q").value.toLowerCase();
    const list = PROJECTS.filter((p) => p.name.toLowerCase().includes(q));
    $("#plist").innerHTML = list.length ? list.map((p) => S.view === "grid" ? `<div style="position:relative"><button class="pcard" data-open="${p.id}">${thumb({ h: p.h, hook: "" }, "wide", `<div class="dur">${fmt(p.dur)}</div>`)}<div class="meta"><b class="sm" style="line-height:1.3">${esc(p.name)}</b><div class="xs muted">${p.date} | ${p.clips} klip</div><div><span class="badge ${p.status}">${p.label}</span></div></div></button><button class="btn ghost ico sm" style="position:absolute;right:6px;top:6px;background:rgba(0,0,0,.45);color:#fff" data-more="${p.id}" aria-label="Menu proyek">${I("more", "sm")}</button></div>` :
      `<div class="card row" style="padding:var(--s3)"><div style="width:120px">${thumb({ h: p.h, hook: "" }, "wide")}</div><button class="grow" style="border:0;background:none;text-align:left" data-open="${p.id}"><b>${esc(p.name)}</b><div class="xs muted">${p.date} | ${fmt(p.dur)} | ${p.clips} klip</div></button><span class="badge ${p.status}">${p.label}</span><button class="btn ghost ico sm" data-more="${p.id}" aria-label="Menu proyek">${I("more", "sm")}</button></div>`).join("") : `<div class="empty">${I("search", "lg")}<b>Tidak ada proyek bernama itu</b><span class="sm">Coba kata lain, atau mulai dari video baru.</span></div>`;
    $$("[data-open]").forEach((b) => (b.onclick = () => go(`/proyek/${b.dataset.open}/${PROJECTS.find((p) => p.id === b.dataset.open).next}`)));
    $$("[data-more]").forEach((b) => (b.onclick = (e) => { e.stopPropagation(); menu(b, [{ icon: "folder", label: "Buka folder", fn: () => toast("Folder dibuka di Explorer", "info") }, { icon: "sliders", label: "Ganti gaya video proyek ini", fn: () => go("/gaya") }, "-", { icon: "trash", label: "Hapus proyek...", danger: true, fn: () => confirmDlg({ title: "Hapus proyek?", body: "Folder proyek dipindah ke arsip. Video dan klip tidak dihapus dari disk, dan bisa dikembalikan.", ok: "Pindahkan ke arsip", danger: true, fn: () => toast("Proyek dipindah ke arsip", "ok", { label: "Urungkan", fn: () => toast("Proyek dikembalikan", "info") }) }) }]); }));
  };
  $("#q").oninput = paint; $$("[data-v]").forEach((b) => (b.onclick = () => { S.view = b.dataset.v; Projects(); })); $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go))); paint();
}

/* ---------- ruang kerja ---------- */
function flow(pid, cur) {
  const p = PROJECTS.find((x) => x.id === pid);
  const steps = [["transkrip", "Transkrip", null, p.id !== "p3" || cur !== "transkrip"], ["pilih", "Pilih klip", null, p.clips > 0], ["review", "Review", p.clips || null, p.rendered > 0], ["hasil", "Hasil", p.rendered || null, false]];
  return `<div class="flow" role="navigation" aria-label="Langkah">${steps.map(([k, l, n, done], i) => `${i ? `<span class="ln ${steps[i - 1][3] ? "done" : ""}"></span>` : ""}<button class="st ${k === cur ? "on" : ""} ${done && k !== cur ? "done" : ""}" data-step="${k}" ${k === cur ? 'aria-current="step"' : ""}><span class="n">${done && k !== cur ? I("check", "sm") : i + 1}</span>${l}${n ? `<span class="badge">${n}</span>` : ""}</button>`).join("")}</div>`;
}
function stylePop(p) {
  return `<div style="position:relative"><button class="btn sm" id="stylebtn">${I("sliders", "sm")}Gaya: ${S.preset}${S.presetDirty ? "*" : ""}${I("chev", "sm")}</button></div>`;
}
function Workspace(pid, step) {
  const p = PROJECTS.find((x) => x.id === pid) || PROJECTS[0];
  const actions = `${stylePop(p)}<button class="btn ghost ico sm" id="pmore" aria-label="Menu proyek">${I("more")}</button>`;
  const body = { transkrip: Transcript, pilih: Pick, review: Review, hasil: Results }[step](p);
  shell(`<div class="wrap-w" ${step === "review" ? 'style="max-width:1400px"' : ""}><div class="row between wrap" style="margin-bottom:var(--s3)"><div><h1>${esc(p.name)}</h1><div class="sm muted">${fmt(p.dur)} | 1920x1080 | ${p.clips} klip, ${p.rendered} dirender</div></div></div>${flow(pid, step)}${body.html}</div>${body.bar || ""}`, { crumbs: crumb(["Proyek", "/proyek"], [p.name, "/proyek/" + pid + "/" + step]), actions });
  $$("[data-step]").forEach((b) => (b.onclick = () => go(`/proyek/${pid}/${b.dataset.step}`)));
  $("#stylebtn").onclick = (e) => { e.stopPropagation(); menu(e.currentTarget, ["Klasik", "Tenang", "Energik", "Sinematik", "Digital"].map((n) => ({ icon: S.preset === n ? "check" : "", label: n, fn: () => { S.preset = n; S.presetDirty = false; toast(`Gaya proyek: ${n}. Berlaku untuk render berikutnya.`, "ok"); Workspace(pid, step); } })).concat(["-", { icon: "sliders", label: "Atur gaya video...", fn: () => go("/gaya") }])); };
  $("#pmore").onclick = (e) => { e.stopPropagation(); menu(e.currentTarget, [{ icon: "folder", label: "Buka folder proyek", fn: () => toast("Folder dibuka", "info") }, { icon: "trash", label: "Hapus proyek...", danger: true, fn: () => toast("(contoh) dialog hapus proyek", "info") }]); };
  body.init && body.init(p);
}
function Transcript(p) {
  const running = p.id === "p3" && S.jobs.find((j) => j.run);
  if (running) return { html: `<div class="card" style="max-width:640px"><h2>Transkripsi berjalan</h2><div class="bar run" style="height:8px"><i id="pbar" style="width:${running.p * 100}%"></i></div><div class="row between sm" style="margin-top:var(--s2)"><span id="ptxt">${Math.round(running.p * 100)}%</span><span class="muted" style="font-family:ui-monospace,Consolas,monospace">berjalan 2:34 | sisa ~3:20 | selesai ~16:42</span></div><p class="muted sm">Sambil menunggu, Anda bisa menutup jendela ini ke latar atau mengerjakan proyek lain. Anda diberi tahu saat selesai.</p><div class="row"><button class="btn" data-go="/proyek">Buka proyek lain</button></div></div>`, init: () => $$("[data-go]").forEach((b) => (b.onclick = () => go(b.dataset.go))) };
  return { html: `<div class="card"><div class="row between"><h2 style="margin:0">Transkrip</h2><span class="badge ok">${I("check", "sm")}1.588 kata, 3 diperbaiki</span></div><p class="muted sm">Klik kata untuk membetulkan. Waktu tiap kata tidak berubah, jadi subtitle dan teaser ikut benar.</p><div class="words" style="max-height:420px;overflow:auto">${SAMPLE_WORDS.map((w, i) => `<span class="${i === 4 ? "sel" : ""}">${w}</span>`).join(" ")}</div></div>`, bar: `<div class="nextbar" style="position:static;margin:var(--s5) 0 0;border:1px solid var(--line);border-radius:var(--r-lg)"><span class="muted sm">Transkrip siap.</span><button class="btn pri" data-step="pilih">Lanjut: pilih klip ${I("right", "sm")}</button></div>` };
}
function Pick(p) {
  return { html: `<div class="seg" style="margin-bottom:var(--s4)">${["Otomatis", "Arahan", "Manual", "Daftar permintaan"].map((m, i) => `<button class="${i ? "" : "on"}">${m}</button>`).join("")}</div><div class="card"><div class="row"><div class="grow"><label class="f">Dari menit</label><input type="text" placeholder="00:00"></div><div class="grow"><label class="f">Sampai menit</label><input type="text" placeholder="${fmt(p.dur)}"></div></div><p class="help">AI mencari momen terbaik. Jumlah dan durasi klip diatur di Pengaturan > AI.</p></div>`, bar: `<div class="nextbar" style="position:static;margin:var(--s5) 0 0;border:1px solid var(--line);border-radius:var(--r-lg)"><span class="muted sm">Hasil AI menggantikan usulan AI sebelumnya; klip manual tetap.</span><button class="btn pri" id="findclips">${I("sparkle", "sm")}Cari klip</button></div>`, init: () => ($("#findclips").onclick = () => { toast("AI mulai memilih klip. Lihat Aktivitas untuk sisa waktu.", "info"); go("/proyek/p1/review"); }) };
}

/* ---------- Review: daftar + panel detail ---------- */
function Review() {
  const list = CLIPS.filter((c) => S.filter === "all" || (S.filter === "sel" && S.sel.has(c.id)) || (S.filter === "check" && (c.teaser !== "strong" || c.state !== "ok")));
  const cur = CLIPS.find((c) => c.id === S.cur) || CLIPS[0];
  const stBadge = (c) => ({ ok: "", none: '<span class="badge">belum dirender</span>', dirty: '<span class="badge warn">perlu render ulang</span>' }[c.state]);
  const rate = (c) => ({ strong: ["good", "ok", "Teaser kuat"], weak: ["weak", "warn", "Teaser lemah, perlu dicek"], none: ["", "info", "Tanpa teaser"] }[c.teaser]);
  const nsel = S.sel.size;
  const html = `<div class="row between wrap" style="margin-bottom:var(--s3)"><div class="seg" role="tablist">${[["all", `Semua ${CLIPS.length}`], ["sel", `Dipilih ${nsel}`], ["check", `Perlu dicek ${CLIPS.filter((c) => c.teaser !== "strong" || c.state !== "ok").length}`]].map(([k, l]) => `<button class="${S.filter === k ? "on" : ""}" data-f="${k}" role="tab">${l}</button>`).join("")}</div><div class="row xs muted"><kbd>↑</kbd><kbd>↓</kbd> pindah <kbd>X</kbd> pilih <kbd>E</kbd> ubah <kbd>Spasi</kbd> putar</div></div>
  <div class="rev"><div class="rlist"><label class="row sm" style="padding:0 var(--s2) var(--s1)"><button class="chk ${nsel === CLIPS.length ? "on" : nsel ? "part" : ""}" id="all" aria-label="Pilih semua">${I(nsel === CLIPS.length || !nsel ? "check" : "minus", "sm")}</button><span class="muted">${nsel ? `${nsel} dipilih` : "Pilih semua"}</span></label>
  ${list.map((c) => `<div class="ritem ${c.id === cur.id ? "cur" : ""}" data-c="${c.id}" tabindex="0"><button class="chk ${S.sel.has(c.id) ? "on" : ""}" data-x="${c.id}" aria-label="Pilih ${c.id}" aria-pressed="${S.sel.has(c.id)}">${I("check", "sm")}</button>${thumb(c)}<div style="min-width:0"><div class="row between"><span class="badge ${c.score >= 85 ? "ok" : "info"}">Skor ${c.score}</span><span class="xs muted">${c.id} | ${fmt(c.e - c.s)}${c.v > 1 ? ` | v${c.v}` : ""}</span></div><div class="sm" style="font-weight:600;line-height:1.3;margin:3px 0">${esc(c.title)}</div><div class="row wrap" style="gap:4px">${c.teaser === "weak" ? `<span class="badge warn">${I("warn", "sm")}teaser lemah</span>` : ""}${stBadge(c)}</div></div></div>`).join("") || `<div class="empty">${I("check", "lg")}<b>Tidak ada klip di sini</b><span class="sm">Semua klip sudah beres.</span></div>`}</div>
  <div class="detail card" style="padding:var(--s4)"><div class="thumbwrap" style="position:relative">${thumb(cur, "", `<div class="dur">${fmt(cur.e - cur.s + 14)}</div><div class="play"><span>${I("play")}</span></div>`)}</div>
  <div class="col" style="gap:var(--s3)"><div><div class="row between"><span class="badge ${cur.score >= 85 ? "ok" : "info"}">Skor ${cur.score}</span><span class="xs muted">${fmt(cur.s)} - ${fmt(cur.e)}</span></div><h2 style="margin:var(--s2) 0 var(--s1)">${esc(cur.title)}</h2><div class="sm muted">Di video: "${esc(cur.hook)}"</div></div>
  <div class="rate ${rate(cur)[0]}">${I(rate(cur)[1], "")}<div><b class="sm">${rate(cur)[2]}</b><div class="xs muted" style="margin-top:2px">${esc(cur.tnote)} <a href="#" data-why style="color:var(--primary)">Lihat penilaian AI</a></div></div></div>
  <div class="row wrap"><button class="btn" data-edit>${I("edit", "sm")}Ubah <kbd>E</kbd></button><button class="btn" data-render>${cur.state === "none" ? "Render klip ini" : "Render ulang"}</button><button class="btn ghost ico" id="cmore" aria-label="Aksi lain">${I("more")}</button></div>
  <div class="xs muted">Klik gambar untuk memutar hasil ${cur.state === "none" ? "(belum dirender: memutar dari video sumber)" : "terbaru"}.</div></div></div></div>`;
  return { html, bar: nsel ? `<div class="bulk"><b>${nsel} klip dipilih</b><span class="muted sm">render sekitar 30 dtk per klip</span><div class="grow"></div><button class="btn" id="bt">Tanpa teaser</button><button class="btn" id="bd" style="color:var(--bad)">${I("trash", "sm")}Buang</button><button class="btn" id="bc">Batal pilih</button><button class="btn pri" id="br">Render ${nsel} klip ${I("right", "sm")}</button></div>` : "", init: (p) => {
    const re = () => Workspace(p.id, "review");
    $$("[data-f]").forEach((b) => (b.onclick = () => { S.filter = b.dataset.f; re(); }));
    $("#all").onclick = () => { if (S.sel.size === CLIPS.length) S.sel.clear(); else CLIPS.forEach((c) => S.sel.add(c.id)); re(); };
    $$(".ritem").forEach((r) => (r.onclick = (e) => { if (e.target.closest("[data-x]")) return; S.cur = r.dataset.c; re(); }));
    $$("[data-x]").forEach((b) => (b.onclick = () => { const id = b.dataset.x; S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id); re(); }));
    $("[data-edit]").onclick = () => go(`/proyek/${p.id}/ubah/${cur.id}`);
    $("[data-render]").onclick = () => { S.jobs.push({ id: "r" + Date.now(), title: `Render ${cur.id}`, p: 0, wait: true }); toast(`${cur.id} masuk antrian render`, "ok", { label: "Lihat", fn: openDrawer }); };
    $("[data-why]").onclick = (e) => { e.preventDefault(); dialog(`<h3>Penilaian AI untuk ${cur.id}</h3><p class="sm">Juri AI menonton teaser tanpa konteks, seperti penonton baru, lalu memberi skor 1-10.</p><div class="rate ${rate(cur)[0]}">${I(rate(cur)[1])}<div class="sm"><b>${rate(cur)[2]}</b><br>${esc(cur.tnote)}</div></div><div class="row" style="justify-content:flex-end;margin-top:var(--s4)"><button class="btn pri" data-close>Mengerti</button></div>`); };
    $(".thumbwrap").onclick = () => dialog(`<h3>${esc(cur.title)}</h3><div class="thumb" style="--h:${cur.h};max-width:280px;margin:0 auto var(--s4)"><div class="person"></div><div class="tt">${esc(cur.hook)}</div></div><div class="row" style="justify-content:space-between"><span class="muted sm">Pratinjau tiruan (mockup)</span><button class="btn" data-close>Tutup</button></div>`);
    $("#cmore").onclick = (e) => { e.stopPropagation(); menu(e.currentTarget, [{ icon: "sparkle", label: "Buat ulang judul & teaser dengan AI", fn: () => toast("AI membuat ulang judul & teaser", "info") }, { icon: "x", label: "Tanpa teaser", fn: () => toast("Teaser dimatikan untuk " + cur.id, "ok", { label: "Urungkan", fn: () => {} }) }, { icon: "film", label: "Versi render...", fn: () => toast("Daftar versi render", "info") }, "-", { icon: "trash", label: "Buang dari daftar", danger: true, fn: () => removeClips([cur.id]) }]); };
    if (nsel) { $("#bc").onclick = () => { S.sel.clear(); re(); }; $("#br").onclick = () => { toast(`${nsel} klip masuk antrian render`, "ok"); go(`/proyek/${p.id}/hasil`); }; $("#bt").onclick = () => toast(`Teaser dimatikan untuk ${nsel} klip`, "ok", { label: "Urungkan", fn: () => {} }); $("#bd").onclick = () => removeClips([...S.sel]); }
    const keys = (e) => { if (!$(".ritem") || ["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) return; const i = list.findIndex((c) => c.id === cur.id); if (e.key === "ArrowDown" && i < list.length - 1) { S.cur = list[i + 1].id; re(); e.preventDefault(); } if (e.key === "ArrowUp" && i > 0) { S.cur = list[i - 1].id; re(); e.preventDefault(); } if (e.key.toLowerCase() === "x") { S.sel.has(cur.id) ? S.sel.delete(cur.id) : S.sel.add(cur.id); re(); } if (e.key.toLowerCase() === "e") go(`/proyek/${p.id}/ubah/${cur.id}`); };
    cleanup.push(() => removeEventListener("keydown", keys)); addEventListener("keydown", keys);
    function removeClips(ids) { const gone = ids.map((id) => CLIPS.findIndex((c) => c.id === id)).sort((a, b) => b - a).map((i) => [i, CLIPS.splice(i, 1)[0]]); ids.forEach((id) => S.sel.delete(id)); if (!CLIPS.find((c) => c.id === S.cur)) S.cur = CLIPS[0]?.id; re(); toast(`${ids.length} klip dibuang dari daftar`, "ok", { label: "Urungkan", fn: () => { gone.reverse().forEach(([i, c]) => CLIPS.splice(i, 0, c)); re(); } }); }
  } };
}

/* ---------- Hasil ---------- */
function Results() {
  const done = CLIPS.filter((c) => c.state !== "none");
  return { html: `<div class="row between wrap" style="margin-bottom:var(--s4)"><span class="muted sm">${done.length} klip siap | ${S.results.up.size} sudah diunggah</span><div class="row"><button class="btn" id="dlall">${I("dl", "sm")}Unduh semua (zip)</button><button class="btn" id="cpall">${I("copy", "sm")}Salin semua caption</button><button class="btn" id="fold">${I("folder", "sm")}Buka folder</button></div></div>
  <div class="rgrid">${done.map((c, i) => `<div class="rcard ${S.results.up.has(c.id) ? "up" : ""}"><div class="thumbwrap" style="position:relative;cursor:pointer" data-play="${c.id}">${thumb(c, "", `<div class="dur">${fmt(c.e - c.s + 14)}</div><div class="play"><span>${I("play")}</span></div>${i === 0 ? '<span class="new-badge">baru</span>' : ""}`)}</div><div class="b"><div class="row between"><b class="sm">${c.id}</b>${S.results.up.has(c.id) ? `<span class="badge ok">${I("check", "sm")}diunggah</span>` : ""}</div><div class="sm" style="line-height:1.3">${esc(c.title)}</div>
  <div class="row"><button class="btn sm grow" data-cp="${c.id}">${I("copy", "sm")}Salin caption</button><button class="btn sm ico" data-dl="${c.id}" aria-label="Unduh">${I("dl", "sm")}</button><button class="btn sm ico" data-ed="${c.id}" aria-label="Ubah">${I("edit", "sm")}</button></div>
  <label class="row xs muted" style="cursor:pointer"><span class="sw" style="transform:scale(.8);transform-origin:left"><input type="checkbox" data-up="${c.id}" ${S.results.up.has(c.id) ? "checked" : ""}><i></i></span>Sudah diunggah</label></div></div>`).join("")}</div>`, init: (p) => {
    $("#dlall").onclick = () => toast(`Membuat zip ${done.length} klip (1,2 GB)...`, "info"); $("#cpall").onclick = () => toast("Semua caption disalin (termasuk hashtag dan kredit musik)", "ok"); $("#fold").onclick = () => toast("Folder klip dibuka", "info");
    $$("[data-cp]").forEach((b) => (b.onclick = () => toast("Caption + hashtag disalin", "ok"))); $$("[data-dl]").forEach((b) => (b.onclick = () => toast(b.dataset.dl + ".mp4 diunduh", "ok")));
    $$("[data-ed]").forEach((b) => (b.onclick = () => go(`/proyek/${p.id}/ubah/${b.dataset.ed}`)));
    $$("[data-up]").forEach((b) => (b.onchange = () => { b.checked ? S.results.up.add(b.dataset.up) : S.results.up.delete(b.dataset.up); Workspace(p.id, "hasil"); }));
    $$("[data-play]").forEach((b) => (b.onclick = () => { const c = CLIPS.find((x) => x.id === b.dataset.play); dialog(`<div class="row between" style="margin-bottom:var(--s3)"><h3 style="margin:0">${esc(c.title)}</h3><button class="btn ghost ico sm" data-close aria-label="Tutup">${I("x")}</button></div><div class="thumb" style="--h:${c.h};max-width:300px;margin:0 auto"><div class="person"></div><div class="tt">${esc(c.hook)}</div></div>`); }));
  } };
}

/* ---------- Editor ---------- */
const cleanup = [];
function Editor(pid, cid) {
  const c = CLIPS.find((x) => x.id === cid) || CLIPS[0];
  if (!S.ed || S.ed.id !== c.id) S.ed = { id: c.id, s: c.s, e: c.e, tz: [[c.s - 60, c.s - 52], [c.e + 20, c.e + 26]], tab: "teks", playing: false, t: c.s, music: "auto", teaserOn: true, cams: ["auto", "auto", "auto"], hook: c.hook, title: c.title, cap: "Kenapa atlet yang rutin olahraga bisa kena serangan jantung? Dokter spesialis jantung menjelaskan tanda yang sering terlewat.", dirty: false }, S.undo = [], S.redo = [];
  const E = S.ed, W0 = c.s - 75, W1 = c.e + 75, W = W1 - W0;
  const tab = E.tab, tabs = [["teks", "Teks", "type"], ["teaser", "Teaser", "bulb"], ["kamera", "Kamera", "cam"], ["musik", "Musik", "music"], ["caption", "Caption", "edit"]];
  const x = (t) => ((t - W0) / W) * 100 + "%";
  const snap = () => S.undo.push(JSON.stringify({ s: E.s, e: E.e, tz: E.tz, teaserOn: E.teaserOn, cams: E.cams, music: E.music, hook: E.hook, title: E.title, cap: E.cap }));
  const restore = (j) => { Object.assign(E, JSON.parse(j)); };
  const panel = () => ({
    teks: `<div class="field"><label class="f" for="hk">Teks judul di video</label><input type="text" id="hk" value="${esc(E.hook)}"><div class="help">Tulisan besar setelah teaser.</div></div><div class="field"><label class="f" for="tt">Judul postingan</label><input type="text" id="tt" value="${esc(E.title)}"><div class="help">Untuk TikTok/Reels/Shorts, tidak tampil di video.</div></div><div class="row"><span class="badge ok">${I("check", "sm")}${Math.round(E.e - E.s)} dtk</span><span class="xs muted">Ideal 30-90 dtk.</span></div>`,
    teaser: `<div class="row between" style="margin-bottom:var(--s3)"><b>Pakai teaser</b><label class="sw"><input type="checkbox" id="tson" ${E.teaserOn ? "checked" : ""}><i></i></label></div>${E.teaserOn ? E.tz.map(([a, b], i) => `<div class="piece"><button class="btn sm ico" aria-label="Putar potongan" data-pp="${i}">${I("play", "sm")}</button><div class="grow sm"><b>${fmt(a)} - ${fmt(b)}</b> <span class="muted">(${Math.round(b - a)} dtk)</span><br><span class="muted">"${SAMPLE_WORDS.slice(i * 6, i * 6 + 9).join(" ")}..."</span></div><button class="btn ghost ico sm" data-rm="${i}" aria-label="Hapus potongan">${I("x", "sm")}</button></div>`).join("") + `<button class="btn sm" id="aitz">${I("sparkle", "sm")}Minta AI cari teaser lain</button>` : `<p class="muted sm">Klip langsung mulai dari judul.</p>`}`,
    kamera: `<p class="help" style="margin-top:0">Otomatis = app yang memilih. Pilihan dipakai saat render ulang.</p>${["Teaser 1", "Teaser 2", "Klip utama"].map((n, i) => `<div class="srow"><div class="lbl"><b class="sm">${n}</b><div class="help">Render terakhir: ${i === 2 ? "gantian pembicara" : "ikuti wajah"}</div></div><div class="ctl"><select data-cam="${i}" aria-label="Kamera ${n}">${["auto|Otomatis", "track|Ikuti wajah", "switch|Gantian pembicara", "stack|Atas-bawah", "fit|Pas layar"].map((o) => { const [v, l] = o.split("|"); return `<option value="${v}" ${E.cams[i] === v ? "selected" : ""}>${l}</option>`; }).join("")}</select></div></div>`).join("")}`,
    musik: `<div class="field"><label class="f">Musik latar klip ini</label><select id="mus"><option value="auto" ${E.music === "auto" ? "selected" : ""}>Otomatis: Neon Drive</option><option value="none" ${E.music === "none" ? "selected" : ""}>Tanpa musik</option><option>Neon Drive</option><option>Calm Horizon</option></select></div><div class="row wrap"><button class="btn sm">${I("play", "sm")}Dengar</button><button class="btn sm">${I("plus", "sm")}Tambah musik...</button><button class="btn sm">${I("search", "sm")}Cari di internet...</button></div><p class="help">Volume dan pengaturan lain ada di Gaya video > Musik latar.</p>`,
    caption: `<div class="field"><label class="f" for="cap">Caption</label><textarea id="cap" rows="5">${esc(E.cap)}</textarea></div><div class="field"><label class="f">Hashtag</label><input type="text" value="#Ahe #jantung #olahraga"></div>`,
  }[tab]);
  const words = SAMPLE_WORDS.map((w, i) => { const t = W0 + (i / SAMPLE_WORDS.length) * W; const inz = E.teaserOn && E.tz.some(([a, b]) => t >= a && t <= b); return `<span class="${inz ? "tz" : t >= E.s && t <= E.e ? "in" : "out"}">${w}</span>`; }).join(" ");
  $("#app").innerHTML = `<div class="shell" style="grid-template-columns:1fr"><div class="editor">
  <div class="ed-top"><button class="btn ghost" id="eback">${I("back", "sm")}Review</button><div class="crumbs"><b>${c.id}</b><span class="sep">|</span><span class="muted" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(E.title)}</span></div><div class="grow"></div>
    <button class="btn ghost ico" id="undo" aria-label="Urungkan" title="Urungkan (Ctrl+Z)" ${S.undo.length ? "" : "disabled"}>${I("undo")}</button><button class="btn ghost ico" id="redo" aria-label="Ulangi" title="Ulangi (Ctrl+Y)" ${S.redo.length ? "" : "disabled"}>${I("redo")}</button>
    <button class="btn" id="esave" ${E.dirty ? "" : "disabled"}>${I("save", "sm")}Simpan${E.dirty ? ' <span style="width:7px;height:7px;border-radius:50%;background:var(--accent)"></span>' : ""}</button><button class="btn pri" id="erender">Simpan & render ulang</button></div>
  <div class="ed-main">
    <section class="ed-prev"><div class="seg"><button class="on">Pratinjau</button><button data-r>Hasil v${c.v || 1}</button></div><div class="thumb" style="--h:${c.h}"><div class="person"></div><div class="tt" style="opacity:${E.t < E.s ? 0 : 1}">${esc(E.hook)}</div><div class="dur" id="ptime">${fmt(E.t - c.s + 0 > 0 ? E.t - c.s : 0)}</div></div><div class="row"><button class="btn sm ico" id="pplay" aria-label="Putar">${I(E.playing ? "pause" : "play", "sm")}</button><button class="btn sm" id="prange">Putar rentang</button></div><div class="xs muted" style="text-align:center">Urutan: teaser → judul → klip</div></section>
    <section class="ed-text"><div class="row between" style="margin-bottom:var(--s2)"><b>Teks di sekitar klip</b><span class="xs muted">Blok teks lalu pilih:</span></div><div class="row wrap" style="margin-bottom:var(--s3)"><button class="btn sm" id="tor">Jadikan rentang klip</button><button class="btn sm" id="tot">Tambah sebagai teaser</button></div><div class="words">${words}</div><div class="help" style="margin-top:var(--s3)"><span class="badge pri">klip</span> <span class="badge info">teaser</span> <span class="badge">di luar</span></div></section>
    <section class="ed-panel"><div class="tabs" style="padding:0 var(--s3)" role="tablist">${tabs.map(([k, l]) => `<button class="${k === tab ? "on" : ""}" data-tab="${k}" role="tab" aria-selected="${k === tab}">${l}</button>`).join("")}</div><div class="pb" id="pb">${panel()}</div></section>
  </div>
  <div class="tl"><div class="tl-head"><span class="tl-time" id="tltime">${fmt(E.t)} / ${fmt(E.s)}-${fmt(E.e)}</span><span class="badge ${E.e - E.s >= 30 && E.e - E.s <= 90 ? "ok" : "warn"}">${Math.round(E.e - E.s)} dtk</span><div class="grow"></div><span class="xs muted">Tarik garis ungu untuk memotong (menempel ke batas kata). <kbd>Spasi</kbd> putar <kbd>I</kbd>/<kbd>O</kbd> awal/akhir <kbd>←</kbd><kbd>→</kbd> 0,1 dtk</span></div>
    <div class="lanes" id="lanes"><canvas class="wave" id="wave" style="top:0"></canvas>
      <div class="lane-l" style="top:62px">Teaser</div><div class="lane" style="top:62px">${E.teaserOn ? E.tz.map(([a, b]) => `<div class="seg2 tz" style="left:${x(a)};width:calc(${x(b)} - ${x(a)})">teaser</div>`).join("") : ""}</div>
      <div class="lane-l" style="top:92px">Klip</div><div class="lane" style="top:92px"><div class="seg2 tt" style="left:calc(${x(E.s)} - 7%);width:6.5%">judul</div><div class="seg2 main" id="mainseg" style="left:${x(E.s)};width:calc(${x(E.e)} - ${x(E.s)})">klip utama<div class="handle" id="hs" style="left:0"></div><div class="handle" id="he" style="left:100%"></div></div></div>
      <div class="lane-l" style="top:122px">Kamera</div><div class="lane" style="top:122px">${[0, 1, 2].map((i) => { const a = i === 2 ? E.s : E.tz[i]?.[0] ?? E.s, b = i === 2 ? E.e : E.tz[i]?.[1] ?? E.e; return `<div class="seg2 cam" style="left:${x(a)};width:calc(${x(b)} - ${x(a)})">${{ auto: "otomatis", track: "wajah", switch: "gantian", stack: "atas-bawah", fit: "pas" }[E.cams[i]]}</div>`; }).join("")}</div>
      <div class="playhead" id="ph" style="left:calc(62px + (100% - 62px) * ${(E.t - W0) / W})"></div></div></div></div></div>`;
  // gelombang
  const cv = $("#wave"); cv.width = cv.clientWidth * 2; cv.height = 112; const g = cv.getContext("2d"); let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const col = getComputedStyle(document.documentElement); const inC = col.getPropertyValue("--primary").trim(), outC = col.getPropertyValue("--faint").trim();
  for (let i = 0; i < 300; i++) { const t = W0 + (i / 300) * W, h = (0.25 + rnd() * 0.75) * (0.5 + 0.5 * Math.sin(i / 9)) * 100; g.fillStyle = t >= E.s && t <= E.e ? inC : outC; g.fillRect((i / 300) * cv.width, 56 - h * 0.5, 4, h); }
  const re = () => Editor(pid, cid);
  const edit = (fn) => { snap(); S.redo = []; fn(); E.dirty = true; re(); };
  $("#eback").onclick = () => E.dirty ? confirmDlg({ title: "Tinggalkan editor?", body: "Perubahan belum disimpan. Jika keluar, perubahan hilang.", ok: "Tinggalkan", danger: true, fn: () => { S.ed = null; go(`/proyek/${pid}/review`); } }) : (S.ed = null, go(`/proyek/${pid}/review`));
  $("#undo").onclick = () => { if (S.undo.length) { S.redo.push(JSON.stringify({ s: E.s, e: E.e, tz: E.tz, teaserOn: E.teaserOn, cams: E.cams, music: E.music, hook: E.hook, title: E.title, cap: E.cap })); restore(S.undo.pop()); E.dirty = S.undo.length > 0; re(); } };
  $("#redo").onclick = () => { if (S.redo.length) { snap(); restore(S.redo.pop()); E.dirty = true; re(); } };
  $("#esave").onclick = () => { E.dirty = false; re(); toast(`${c.id} disimpan`, "ok"); };
  $("#erender").onclick = () => { E.dirty = false; S.jobs.push({ id: "r" + Date.now(), title: `Render ${c.id}`, p: 0, wait: true }); toast(`${c.id} disimpan, render ulang masuk antrian (jadi versi baru)`, "ok"); S.ed = null; go(`/proyek/${pid}/review`); };
  $$("[data-tab]").forEach((b) => (b.onclick = () => { E.tab = b.dataset.tab; re(); }));
  $("[data-r]").onclick = () => toast("Memutar hasil render v" + (c.v || 1) + " (tiruan)", "info");
  const hk = $("#hk"); hk && (hk.onchange = () => edit(() => (E.hook = hk.value))); const tt = $("#tt"); tt && (tt.onchange = () => edit(() => (E.title = tt.value)));
  const ts = $("#tson"); ts && (ts.onchange = () => edit(() => (E.teaserOn = ts.checked)));
  $$("[data-rm]").forEach((b) => (b.onclick = () => edit(() => E.tz.splice(+b.dataset.rm, 1))));
  $$("[data-cam]").forEach((b) => (b.onchange = () => edit(() => (E.cams[+b.dataset.cam] = b.value)))); const mu = $("#mus"); mu && (mu.onchange = () => edit(() => (E.music = mu.value))); const cp = $("#cap"); cp && (cp.onchange = () => edit(() => (E.cap = cp.value)));
  $("#aitz") && ($("#aitz").onclick = () => toast("AI mencari teaser lain; hasilnya muncul di sini", "info"));
  $("#tor").onclick = () => toast("Pilih teks dulu (blok kata atau klik kata awal lalu akhir)", "info"); $("#tot").onclick = () => toast("Pilih teks dulu", "info");
  // seret garis awal/akhir
  const lanes = $("#lanes"), drag = (which) => (ev) => { ev.preventDefault(); const h = ev.currentTarget; h.classList.add("drag"); h.setPointerCapture(ev.pointerId); snap(); const r = lanes.getBoundingClientRect(), x0 = r.left + 62, w = r.width - 62;
    const mv = (e) => { const t = Math.round((W0 + ((e.clientX - x0) / w) * W) * 10) / 10; if (which === "s") E.s = Math.max(W0, Math.min(t, E.e - 3)); else E.e = Math.min(W1, Math.max(t, E.s + 3)); const ms = $("#mainseg"); ms.style.left = x(E.s); ms.style.width = `calc(${x(E.e)} - ${x(E.s)})`; $("#tltime").textContent = `${fmt(E.s)}-${fmt(E.e)}`; };
    const up = () => { h.removeEventListener("pointermove", mv); h.removeEventListener("pointerup", up); E.dirty = true; S.redo = []; re(); toast(`Batas ${which === "s" ? "awal" : "akhir"} menempel ke kata terdekat: ${fmt(which === "s" ? E.s : E.e)}`, "info", null, 1800); };
    h.addEventListener("pointermove", mv); h.addEventListener("pointerup", up); };
  $("#hs").onpointerdown = drag("s"); $("#he").onpointerdown = drag("e");
  // putar
  let raf; const tick = () => { if (!E.playing) return; E.t += 0.05; if (E.t > E.e) { E.t = E.s; E.playing = false; $("#pplay").innerHTML = I("play", "sm"); return; } $("#ph").style.left = `calc(62px + (100% - 62px) * ${(E.t - W0) / W})`; $("#ptime").textContent = fmt(Math.max(0, E.t - E.s)); raf = setTimeout(tick, 50); };
  const toggle = () => { E.playing = !E.playing; if (E.playing && (E.t < E.s || E.t >= E.e)) E.t = E.s; $("#pplay").innerHTML = I(E.playing ? "pause" : "play", "sm"); tick(); };
  $("#pplay").onclick = toggle; $("#prange").onclick = () => { E.t = E.s; E.playing = true; $("#pplay").innerHTML = I("pause", "sm"); tick(); };
  const keys = (e) => { if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return; const k = e.key.toLowerCase();
    if (e.ctrlKey && k === "z") { e.preventDefault(); $("#undo").click(); } else if (e.ctrlKey && k === "y") { e.preventDefault(); $("#redo").click(); }
    else if (k === " ") { e.preventDefault(); toggle(); } else if (k === "i") edit(() => (E.s = Math.min(E.t, E.e - 3))); else if (k === "o") edit(() => (E.e = Math.max(E.t, E.s + 3)));
    else if (k === "arrowleft") { E.t -= e.shiftKey ? 1 : 0.1; $("#ph").style.left = `calc(62px + (100% - 62px) * ${(E.t - W0) / W})`; } else if (k === "arrowright") { E.t += e.shiftKey ? 1 : 0.1; $("#ph").style.left = `calc(62px + (100% - 62px) * ${(E.t - W0) / W})`; } };
  cleanup.push(() => { removeEventListener("keydown", keys); E.playing = false; clearTimeout(raf); }); addEventListener("keydown", keys);
}

/* ---------- Gaya video ---------- */
function Style() {
  const st = S.style, sw = (id, on) => `<label class="sw"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><i></i></label>`;
  const gcard = (k, name, on, inner) => `<button class="gcard ${on ? "on" : ""}" data-g="${k}" aria-pressed="${on}"><div class="gf">${inner}</div><b>${name}</b></button>`;
  const ttlS = [["headline", "Judul besar"], ["box", "Kotak"], ["dim", "Layar gelap"], ["accent", "Aksen"], ["clean", "Bersih"]];
  const anims = [["pop", "Muncul"], ["slide", "Geser"], ["zoom", "Zoom"], ["type", "Ketik"], ["drop", "Jatuh"], ["fade", "Pudar"]];
  const subs = [["pill", "Kapsul"], ["karaoke", "Karaoke"], ["bounce", "Memantul"], ["box", "Kotak"], ["word", "Satu kata"], ["card", "Kartu"]];
  const mini = (sty) => `<span style="font:400 13px/1.1 ${st.font},Anton;color:#fff;text-transform:uppercase;text-align:center;padding:0 6px;${sty}">Judul contoh</span>`;
  const ttlHtml = `<span>${st.ttl === "accent" ? "Kenapa atlet <em>kena jantung?</em>" : "Kenapa atlet kena jantung?"}</span>`;
  shell(`<div class="wrap-w"><div class="row between wrap" style="margin-bottom:var(--s4)"><div><h1>Gaya video</h1><p class="lead" style="margin:0">Pilih tampilannya. Hasilnya langsung terlihat di kanan.</p></div><div class="row"><span class="saved" id="saved">${I("check", "sm")}Tersimpan</span><select id="preset" aria-label="Preset" style="width:170px">${["Klasik", "Tenang", "Energik", "Sinematik", "Digital"].map((n) => `<option ${S.preset === n ? "selected" : ""}>${n}</option>`).join("")}</select><button class="btn" id="psave">Simpan sebagai...</button></div></div>
  ${S.presetDirty ? `<div class="seq-note row between"><span>Preset <b>${S.preset}</b> diubah.</span><span class="row"><button class="btn sm" id="prevert">Kembalikan</button><button class="btn sm pri" id="pupd">Simpan perubahan</button></span></div>` : ""}
  <div class="style"><div>
  <details class="sect" open><summary>${I("type")}Judul<span class="badge">${ttlS.find((x) => x[0] === st.ttl)[1]}</span>${I("chev", "chev")}</summary><div class="sb"><div class="lk"><label class="f">Gaya</label><div class="gal">${ttlS.map(([k, n]) => gcard("ttl:" + k, n, st.ttl === k, `<span style="position:relative;display:block;width:100%;text-align:center">${k === "box" ? `<span style="background:#851a87;padding:2px 6px">${mini("")}</span>` : k === "dim" ? `<span style="background:rgba(0,0,0,.6);display:block;padding:14px 0">${mini("")}</span>` : mini(k === "headline" ? "-webkit-text-stroke:.8px #851a87;text-shadow:0 2px 0 #851a87" : k === "accent" ? "color:#ef851a" : "text-shadow:0 0 6px #000")}</span>`)).join("")}</div></div>
  <div class="lk"><label class="f">Animasi masuk <button class="btn sm" id="replay">${I("refresh", "sm")}Putar ulang</button></label><div class="gal">${anims.map(([k, n]) => gcard("tin:" + k, n, st.tin === k, `<span style="font:400 12px Anton;color:#fff;animation:a-${k} 1.2s var(--ease-out) infinite">${n.toUpperCase()}</span>`)).join("")}</div></div>
  <div class="srow"><div class="lbl"><b class="sm">Huruf judul</b></div><div class="ctl"><select id="font">${FONTS.map((f) => `<option ${st.font === f ? "selected" : ""} style="font-family:'${f}',Anton">${f}</option>`).join("")}</select></div></div>
  <details class="adv"><summary>Lanjutan</summary><div class="ab"><div class="srow"><div class="lbl"><b class="sm">Posisi</b></div><div class="ctl"><div class="seg" id="pos">${[["upper", "Atas"], ["center", "Tengah"], ["lower", "Bawah"]].map(([k, n]) => `<button class="${st.pos === k ? "on" : ""}" data-p="${k}">${n}</button>`).join("")}</div></div></div><div class="srow"><div class="lbl"><b class="sm">Ukuran judul</b></div><div class="ctl"><input type="range" min="40" max="100" value="${st.size}" id="size" style="--p:${((st.size - 40) / 60) * 100}%"><span class="xs muted" style="width:28px" id="sizev">${st.size}</span></div></div><div class="srow"><div class="lbl"><b class="sm">Huruf besar semua</b></div><div class="ctl">${sw("up", st.up)}</div></div><div class="srow"><div class="lbl"><b class="sm">Warna</b></div><div class="ctl"><input type="color" id="c1" value="${st.c1}" aria-label="Warna teks"><input type="color" id="c2" value="${st.c2}" aria-label="Warna garis tepi"></div></div></div></details></div></details>
  <details class="sect"><summary>${I("type")}Subtitle<span class="badge">${subs.find((x) => x[0] === st.sub)[1]}</span>${I("chev", "chev")}</summary><div class="sb"><div class="lk"><label class="f">Gaya</label><div class="gal">${subs.map(([k, n]) => gcard("sub:" + k, n, st.sub === k, `<span style="font:800 11px Poppins;color:#fff;text-transform:uppercase;${k === "box" ? "background:#000b;padding:3px 6px;border-radius:4px" : ""}">kita <b style="color:#ffd400">mulai</b></span>`)).join("")}</div></div><div class="srow"><div class="lbl"><b class="sm">Subtitle animasi</b><div class="help">Lebih bagus tetapi render subtitle ±6x lebih lama.</div></div><div class="ctl"><span class="badge ok">terpasang</span>${sw("anim", false)}</div></div></div></details>
  <details class="sect"><summary>${I("bulb")}Teaser & transisi${I("chev", "chev")}</summary><div class="sb"><div class="srow"><div class="lbl"><b class="sm">Teaser di awal klip</b></div><div class="ctl">${sw("tz", true)}</div></div><div class="srow"><div class="lbl"><b class="sm">Transisi</b></div><div class="ctl"><select><option>Kilatan putih</option><option>Memudar</option><option>Zoom masuk</option></select></div></div><div class="srow"><div class="lbl"><b class="sm">Zoom pelan selama teaser</b></div><div class="ctl"><input type="range" min="100" max="140" value="112" style="--p:30%"><span class="xs muted" style="width:36px">112%</span></div></div></div></details>
  <details class="sect"><summary>${I("mic")}Efek suara${I("chev", "chev")}</summary><div class="sb"><div class="gal">${["Klasik", "Lembut", "Tegas", "Digital", "Sinematik"].map((n, i) => `<button class="gcard ${i ? "" : "on"}" data-snd="${n}"><div class="gf" style="aspect-ratio:2/1">${I("play")}</div><b>${n}</b></button>`).join("")}</div></div></details>
  <details class="sect"><summary>${I("music")}Musik latar${I("chev", "chev")}</summary><div class="sb"><div class="srow"><div class="lbl"><b class="sm">Pakai musik latar</b></div><div class="ctl">${sw("mu", true)}</div></div><div class="srow"><div class="lbl"><b class="sm">Volume</b></div><div class="ctl"><input type="range" min="0" max="100" value="60" style="--p:60%"><span class="xs muted" style="width:32px">60</span></div></div><div class="row"><button class="btn sm">${I("plus", "sm")}Tambah musik...</button><button class="btn sm">${I("search", "sm")}Cari di internet...</button></div></div></details>
  <details class="sect"><summary>${I("star")}Logo${I("chev", "chev")}</summary><div class="sb"><div class="srow"><div class="lbl"><b class="sm">Tampilkan logo</b></div><div class="ctl">${sw("logo", st.logo)}</div></div></div></details>
  </div><aside class="stickyprev"><div class="phone" id="phone"><div class="person"></div><div class="pv-dim ${st.ttl === "dim" ? "on" : ""}"></div><div class="pv-title s-${st.ttl}" id="pvt" style="font-family:'${st.font}',Anton;font-size:${st.size * 0.4}px;--c1:${st.c1};--c2:${st.c2};${st.pos === "upper" ? "top:12%" : st.pos === "lower" ? "top:52%" : ""};${st.up ? "" : "text-transform:none"};animation:a-${st.tin} .6s var(--ease-out)">${ttlHtml}</div><div class="pv-sub ${st.sub === "box" ? "t-box" : ""}">kita <b>mulai</b> dari sini</div>${st.logo ? `<div class="pv-logo">${I("play", "sm")}</div>` : ""}</div>
  <div class="row"><button class="btn grow" id="sample">${I("play", "sm")}Putar contoh bergerak</button></div><div class="xs muted">Contoh memakai pengaturan sekarang. Posisi sebenarnya menyesuaikan wajah.</div></aside></div></div>`, { crumbs: crumb(["Gaya video", "/gaya"]) });
  const touch = () => { S.presetDirty = true; savedFlash(); };
  const upd = () => { Style(); setTimeout(savedFlash, 30); };
  $$("[data-g]").forEach((b) => (b.onclick = () => { const [k, v] = b.dataset.g.split(":"); st[k] = v; S.presetDirty = true; upd(); }));
  $("#font").onchange = (e) => { st.font = e.target.value; S.presetDirty = true; upd(); };
  $$("#pos [data-p]").forEach((b) => (b.onclick = () => { st.pos = b.dataset.p; S.presetDirty = true; upd(); }));
  const size = $("#size"); size.oninput = () => { st.size = +size.value; size.style.setProperty("--p", ((size.value - 40) / 60) * 100 + "%"); $("#sizev").textContent = size.value; $("#pvt").style.fontSize = st.size * 0.4 + "px"; touch(); };
  $("#c1").oninput = (e) => { st.c1 = e.target.value; $("#pvt").style.setProperty("--c1", st.c1); touch(); }; $("#c2").oninput = (e) => { st.c2 = e.target.value; $("#pvt").style.setProperty("--c2", st.c2); touch(); };
  $("#up").onchange = (e) => { st.up = e.target.checked; S.presetDirty = true; upd(); }; $("#logo").onchange = (e) => { st.logo = e.target.checked; S.presetDirty = true; upd(); };
  $$("input[type=range]").forEach((r) => r.addEventListener("input", () => r.style.setProperty("--p", ((r.value - r.min) / (r.max - r.min)) * 100 + "%")));
  $("#replay").onclick = $("#sample").onclick = () => { const t = $("#pvt"); t.style.animation = "none"; void t.offsetWidth; t.style.animation = `a-${st.tin} .6s var(--ease-out)`; if (event.currentTarget.id === "sample") toast("Contoh bergerak dibuat (±2 dtk): teaser, transisi, judul, efek suara", "ok"); };
  $$("[data-snd]").forEach((b) => (b.onclick = () => toast(`Contoh efek suara "${b.dataset.snd}" diputar`, "info", null, 1500)));
  $("#preset").onchange = (e) => { S.preset = e.target.value; S.presetDirty = false; toast(`Preset ${S.preset} dipakai. Semua bagian berubah.`, "ok"); Style(); };
  $("#psave").onclick = () => { const d = dialog(`<h3>Simpan sebagai preset</h3><div class="field"><label class="f" for="pn">Nama preset</label><input type="text" id="pn" placeholder="mis. Podcast Ahe"></div><div class="row" style="justify-content:flex-end"><button class="btn" data-close>Batal</button><button class="btn pri" id="pok">Simpan</button></div>`); $("#pn").focus(); $("#pok").onclick = () => { d.close(); toast("Preset disimpan", "ok"); }; };
  $("#prevert") && ($("#prevert").onclick = () => { S.presetDirty = false; Object.assign(S.style, { ttl: "headline", font: "Anton", tin: "pop", sub: "pill" }); Style(); toast("Dikembalikan ke preset", "info"); });
  $("#pupd") && ($("#pupd").onclick = () => { S.presetDirty = false; Style(); toast(`Preset ${S.preset} diperbarui`, "ok"); });
}

/* ---------- Pengaturan ---------- */
function Settings() {
  const secs = [["umum", "Umum", "gear"], ["ai", "AI", "sparkle"], ["brand", "Brand", "star"], ["transkripsi", "Transkripsi", "mic"], ["export", "Export", "film"], ["laptop", "Laptop ini", "laptop"], ["pakai", "Pemakaian AI", "dollar"], ["update", "Update & tentang", "refresh"]];
  const sw = (on) => `<label class="sw"><input type="checkbox" ${on ? "checked" : ""} data-auto><i></i></label>`;
  const row = (l, h, c) => `<div class="srow"><div class="lbl"><b class="sm">${l}</b>${h ? `<div class="help">${h}</div>` : ""}</div><div class="ctl">${c}</div></div>`;
  const sel = (...o) => `<select data-auto>${o.map((x) => `<option>${x}</option>`).join("")}</select>`;
  const body = {
    umum: `<h2>Umum</h2>${row("Bahasa tampilan", "Bawaan mengikuti Windows.", sel("Ikuti Windows", "English (UK)", "Bahasa Indonesia"))}${row("Tema", "Terang, gelap, atau mengikuti Windows.", `<div class="seg" id="theme">${[["light", "Terang"], ["dark", "Gelap"], ["auto", "Windows"]].map(([k, n]) => `<button class="${S.theme === k ? "on" : ""}" data-t="${k}">${n}</button>`).join("")}</div>`)}${row("Notifikasi Windows", "Pop-up saat pekerjaan selesai atau gagal.", sw(true))}${row("Bunyi", "Nada naik = selesai, nada turun = gagal.", sw(true))}${row("Coba notifikasi", "", `<button class="btn sm" id="tn1">Selesai</button><button class="btn sm" id="tn2">Gagal</button>`)}`,
    ai: `<h2>AI</h2>${row("AI yang dipakai", "Memilih klip, menulis judul, caption, dan teaser.", sel("Claude (Anthropic)", "OpenAI", "Gemini"))}${row("Model", "Tarif $3,00 masuk / $15,00 keluar per 1 juta token.", sel("Claude Sonnet 5.5", "Claude Opus 5.5", "Claude Haiku 5.5"))}${row("Kunci API Anthropic", "Tersimpan (…a91f). Kunci tidak pernah ditampilkan utuh.", `<input type="text" placeholder="ganti kunci..." style="max-width:170px"><button class="btn sm">Simpan</button>`)}${row("Jumlah klip maksimal", "", `<input type="range" min="1" max="30" value="10" style="--p:31%"><span class="xs muted" style="width:20px">10</span>`)}${row("Tata letak 2 orang", "Otomatis = gantian pembicara untuk giliran panjang, atas-bawah saat saling sahut.", sel("Otomatis", "Gantian pembicara", "Atas-bawah"))}<details class="adv"><summary>Lanjutan</summary><div class="ab">${row("Durasi klip minimal (detik)", "", `<input type="text" value="30" style="width:80px">`)}${row("Durasi klip maksimal (detik)", "", `<input type="text" value="90" style="width:80px">`)}${row("Bahasa caption & hashtag", "", sel("Ikuti bahasa video", "Indonesia", "Inggris"))}</div></details>`,
    brand: `<h2>Brand</h2>${row("Nama brand", "Ejaan resmi untuk AI dan subtitle.", `<input type="text" value="Ahe">`)}${row("Keterangan singkat", "", `<input type="text" value="lembaga bimbingan belajar (bimbel)">`)}${row("Hashtag brand", "Ditambahkan ke klip baru.", `<input type="text" value="#Ahe">`)}<div class="field" style="margin-top:var(--s4)"><label class="f">Kamus koreksi (salah = benar)</label><textarea rows="5">buka akhir = buka Ahe\nahe = Ahe</textarea><div class="help">Kata yang sering salah dengar. Dipakai setelah transkripsi dan saat render.</div></div>`,
    transkripsi: `<h2>Transkripsi</h2>${row("Cara transkripsi", "Di laptop ini gratis; lewat internet berbayar kecil.", sel("Di laptop ini (Whisper)", "Groq", "OpenAI"))}${row("Pemroses", "Dipilih oleh scan sistem.", sel("Otomatis (kartu grafis dulu)", "Kartu grafis", "Prosesor"))}<details class="adv"><summary>Lanjutan</summary><div class="ab">${row("Model Whisper", "", sel("large-v3-turbo", "large-v3", "medium", "small"))}</div></details>`,
    export: `<h2>Export</h2>${row("Rasio", "", sel("9:16 (TikTok, Reels, Shorts)", "4:5", "1:1"))}${row("Resolusi", "", sel("1080p", "720p", "2K", "4K"))}${row("Kualitas", "", sel("Disarankan", "Hemat", "Tinggi"))}${row("Pemroses render", "Otomatis memakai kartu grafis bila ada.", sel("Otomatis", "Kartu grafis", "Prosesor"))}<details class="adv"><summary>Lanjutan</summary><div class="ab">${row("Frame per detik", "", sel("Ikuti video", "30", "60"))}${row("Format video", "", sel("H.264 (paling cocok)", "HEVC (lebih kecil)"))}${row("Kerasnya suara", "-14 = standar TikTok/Reels. 0 = tidak diubah.", `<input type="range" min="-30" max="0" value="-14" style="--p:53%"><span class="xs muted" style="width:32px">-14</span>`)}${row("Versi render per klip", "Yang tertua dibuang bila lebih.", `<input type="text" value="5" style="width:80px">`)}</div></details>`,
    laptop: `<h2>Laptop ini</h2><div class="card" style="margin-bottom:var(--s4)"><b>Intel Core i7 | GTX 1650 4 GB | 16 GB RAM</b><div class="sm muted">Transkripsi 3,9x kecepatan nyata di kartu grafis; render NVENC.</div><div class="row" style="margin-top:var(--s3)"><button class="btn sm">${I("refresh", "sm")}Jalankan benchmark lagi</button></div></div>${row("Lokasi data", "D:\\Clipper Hebat data | 6,9 GB terpakai, 63 GB kosong", `<button class="btn sm">Pindah...</button>`)}`,
    pakai: `<h2>Pemakaian AI</h2><div class="card"><div class="row between"><div><div class="xs muted">Desember 2026</div><b style="font-size:var(--t-2xl)">Rp 18.400</b></div><div class="xs muted">kurs USD 18.386 (Google Finance, hari ini)</div></div><div class="sm muted" style="margin-top:var(--s2)">52 panggilan | 4 proyek</div></div>`,
    update: `<h2>Update & tentang</h2>${row("Versi sekarang", "Saluran stabil.", `<span class="badge info">1.0.0</span>`)}${row("Versi baru tersedia", "1.0.1: perbaikan kecil.", `<button class="btn sm pri">Update sekarang</button>`)}${row("Update yt-dlp", "Pengunduh link YouTube. Perbarui bila unduhan gagal.", `<button class="btn sm">Perbarui</button>`)}${row("Subtitle animasi (Remotion)", "Terpasang (Node.js 24).", `<span class="badge ok">terpasang</span>`)}${row("Laporkan masalah", "Satu file zip kecil: log dan info klip, tanpa video dan kunci API.", `<button class="btn sm" id="rep">Buat laporan</button>`)}`,
  };
  shell(`<div class="set"><nav class="sn" aria-label="Pengaturan">${secs.map(([k, n, i]) => `<button class="${S.setTab === k ? "on" : ""}" data-s="${k}">${I(i, "sm")}${n}</button>`).join("")}<div style="padding:var(--s3)"><span class="saved" id="saved">${I("check", "sm")}Tersimpan</span></div></nav><div class="card" style="min-height:420px">${body[S.setTab]}</div></div>`, { crumbs: crumb(["Pengaturan", "/pengaturan"], [secs.find((x) => x[0] === S.setTab)[1], "/pengaturan"]) });
  $$("[data-s]").forEach((b) => (b.onclick = () => { S.setTab = b.dataset.s; Settings(); }));
  $$("[data-auto]").forEach((b) => b.addEventListener("change", savedFlash));
  $$("input[type=range]").forEach((r) => r.addEventListener("input", () => { r.style.setProperty("--p", ((r.value - r.min) / (r.max - r.min)) * 100 + "%"); savedFlash(); if (r.nextElementSibling) r.nextElementSibling.textContent = r.value; }));
  $$("[data-t]").forEach((b) => (b.onclick = () => { S.theme = b.dataset.t; localStorage.setItem("v3theme", S.theme); applyTheme(); Settings(); }));
  $("#tn1") && ($("#tn1").onclick = () => toast("Contoh: Render selesai (3 klip)", "ok")); $("#tn2") && ($("#tn2").onclick = () => toast("Contoh: Pilih klip gagal. Buka Aktivitas untuk detail.", "bad"));
  $("#rep") && ($("#rep").onclick = () => toast("Laporan dibuat: laporan-20261206.zip", "ok"));
}

/* ---------- router ---------- */
function route() {
  cleanup.splice(0).forEach((f) => f()); $$(".menu").forEach((m) => m.remove());
  S.route = location.hash.slice(1) || "/"; const p = S.route.split("/").filter(Boolean);
  if (p[0] === "proyek" && p[2] === "ubah") return Editor(p[1], p[3]);
  if (p[0] === "proyek" && p[1]) return Workspace(p[1], p[2] || "review");
  if (p[0] === "proyek") return Projects();
  if (p[0] === "gaya") return Style();
  if (p[0] === "pengaturan") return Settings();
  Home();
}
addEventListener("hashchange", route);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { applyTheme(); route(); });
document.addEventListener("click", (e) => { const a = e.target.closest("a[data-go]"); if (a) go(a.dataset.go); });
route();
setTimeout(() => { if (S.note) { S.note = false; const n = $(".mk-note"); if (n) n.remove(); } }, 14000);
