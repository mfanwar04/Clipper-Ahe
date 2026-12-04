import { useEffect, useState } from "react";
import { Icon } from "./components/Icon";
import { Modal } from "./components/Modal";
import { Queue } from "./components/Queue";
import { openReport, ReportHost } from "./components/Report";
import { t } from "./i18n";
import { Home, Projects } from "./pages/Home";
import { ProjectPage } from "./pages/Project";
import { SettingsPage } from "./pages/Settings";
import { AppProvider, useApp } from "./state";
import { api, UpdateStatus } from "./api";
import { clsx, useLoad } from "./util";

const nav = (): [string, string, string][] => [
  ["/", t("Beranda", "Home"), "home"],
  ["/proyek", t("Proyek", "Projects"), "film"],
  ["/pengaturan", t("Pengaturan", "Settings"), "gear"],
];

/** Versi app di kaki sidebar + tanda bila ada versi baru. */
function VersionInfo({ data }: { data: UpdateStatus | null }) {
  const { go } = useApp();
  if (!data) return null;
  return (
    <div style={{ marginTop: 8 }}>
      {t("Versi", "Version")} {data.current.version ?? "?"}
      {data.update ? (
        <> <button className="pill info" style={{ border: 0, cursor: "pointer" }} onClick={() => go("/pengaturan/update")}>
          {t(`Versi baru: ${data.update.tag}`, `New version: ${data.update.tag}`)}
        </button></>
      ) : null}
    </div>
  );
}

/** Pemberitahuan versi baru, sekali per versi (#42). Di luar sidebar: sidebar disembunyikan di layar sempit. */
function UpdateNotice({ data }: { data: UpdateStatus | null }) {
  const { go } = useApp();
  const [shown, setShown] = useState(false);
  const fresh = data?.update && data.notify && !shown ? data.update : null;
  if (!data || !fresh) return null;
  const close = (open: boolean) => {
    setShown(true);
    api.updateNotified(fresh.tag).catch(() => {});
    if (open) go("/pengaturan/update");
  };
  return (
    <Modal title={t(`Versi baru tersedia: ${fresh.tag}`, `New version available: ${fresh.tag}`)} onClose={() => close(false)}>
      <p className="muted small" style={{ marginTop: 0 }}>
        {t(`Anda memakai versi ${data.current.version ?? "?"}. Update memakan 1-2 menit; proyek, pengaturan dan kunci API tidak disentuh.`,
          `You are on version ${data.current.version ?? "?"}. Updating takes 1-2 minutes; projects, settings and API keys are not touched.`)}
      </p>
      {fresh.notes ? <pre className="small" style={{ maxHeight: 220, overflow: "auto", whiteSpace: "pre-wrap", overflowWrap: "anywhere", background: "var(--panel2)", borderRadius: 8, padding: "10px 12px", fontFamily: "inherit" }}>{fresh.notes}</pre> : null}
      <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 10 }}>
        <button className="btn" onClick={() => close(false)}>{t("Nanti", "Later")}</button>
        <button className="btn pri" onClick={() => close(true)}>{t("Lihat update", "See the update")}</button>
      </div>
    </Modal>
  );
}

/** Jendela app ditutup saat antrian masih bekerja (#86): lanjut di latar, hentikan & tutup, atau batal.
 * Pertanyaan ini dipicu oleh jendela app (clipper/desktop.py) lewat event `clipper-close-request`. */
function CloseAsk() {
  const { jobs } = useApp();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const ask = () => { setBusy(false); setOpen(true); };
    window.addEventListener("clipper-close-request", ask);
    return () => window.removeEventListener("clipper-close-request", ask);
  }, []);
  if (!open) return null;
  const running = jobs.filter((j) => j.status === "running").length;
  const waiting = jobs.filter((j) => j.status === "queued").length;
  const answer = (action: "background" | "quit") => {
    setBusy(true);
    api.windowClose(action).then(() => setOpen(false)).catch(() => setBusy(false));
  };
  return (
    <Modal title={t("Antrian masih bekerja", "The queue is still working")} onClose={() => setOpen(false)}>
      <p className="muted small" style={{ marginTop: 0 }}>
        {t(`${running} pekerjaan sedang berjalan dan ${waiting} menunggu. Mau dilanjutkan di latar? Jendela ini disembunyikan dan ikon Clipper Hebat muncul di pojok kanan bawah dekat jam (klik tanda ^ bila tidak terlihat); klik dua kali ikon itu, atau buka Clipper Hebat lagi, untuk memunculkan jendela. Anda tetap diberi tahu saat pekerjaan selesai.`,
          `${running} job(s) running and ${waiting} waiting. Carry on in the background? This window is hidden and the Clipper Hebat icon appears in the bottom-right corner near the clock (click the ^ arrow if you cannot see it); double-click it, or open Clipper Hebat again, to bring the window back. You are still told when a job finishes.`)}
      </p>
      <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
        <button className="btn" disabled={busy} onClick={() => setOpen(false)}>{t("Batal", "Cancel")}</button>
        <button className="btn" disabled={busy} onClick={() => answer("quit")}>{t("Hentikan & tutup", "Stop and close")}</button>
        <button className="btn pri" disabled={busy} onClick={() => answer("background")}>{t("Lanjut di latar", "Carry on in the background")}</button>
      </div>
    </Modal>
  );
}

function Nav({ bottom }: { bottom?: boolean }) {
  const { path, go } = useApp();
  const on = (to: string) => (to === "/" ? path === "/" : path.startsWith(to));
  return (
    <>
      {nav().map(([to, label, icon]) => (
        <button key={to} className={clsx("nav", on(to) && "on")} onClick={() => go(to)} aria-current={on(to) ? "page" : undefined}>
          <Icon name={icon} size={bottom ? 20 : 19} />{label}
        </button>
      ))}
    </>
  );
}

function Page() {
  const { path } = useApp();
  const parts = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "proyek" && parts[1]) return <ProjectPage key={parts[1]} pid={parts[1]} step={parts[2]} clip={parts[3]} from={parts[4]} />;
  if (parts[0] === "proyek") return <Projects />;
  if (parts[0] === "pengaturan") return <SettingsPage tab={parts[1]} />;
  return <Home />;
}

export function App() {
  return (
    <AppProvider>
      <Shell />
    </AppProvider>
  );
}

// komponen tersendiri (bukan JSX langsung di App) agar teksnya dibaca ulang saat bahasa berganti
function Shell() {
  // tiap app dibuka server memeriksa rilis di GitHub (#42; halaman tidak menunggu, offline = daftar terakhir)
  const { data: update } = useLoad(() => api.updateStatus(false, true).catch(() => null), []);
  const { data: health } = useLoad(() => api.health().catch(() => null), []);
  return (
    <>
      <div className="app">
        <aside className="side">
          <div className="brand"><div className="logo"><Icon name="play" size={16} /></div>Clipper Hebat</div>
          <Nav />
          <div className="foot">
            {t("Berjalan di laptop ini saja.", "Runs on this laptop only.")}<br />
            {health?.window
              ? t("Tutup jendela ini untuk berhenti.", "Close this window to stop.")
              : t("Tutup jendela server untuk berhenti.", "Close the server window to stop.")}
            <VersionInfo data={update} />
            <button className="linkbtn" onClick={() => openReport()}><Icon name="warn" size={13} />{t("Laporkan masalah", "Report a problem")}</button>
          </div>
        </aside>
        <main className="main"><Page /></main>
      </div>
      <nav className="bnav" aria-label={t("Navigasi", "Navigation")}><Nav bottom /></nav>
      <Queue />
      <ReportHost />
      <UpdateNotice data={update} />
      <CloseAsk />
    </>
  );
}
