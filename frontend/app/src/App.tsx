import { Icon } from "./components/Icon";
import { Queue } from "./components/Queue";
import { openReport, ReportHost } from "./components/Report";
import { t } from "./i18n";
import { Home, Projects } from "./pages/Home";
import { ProjectPage } from "./pages/Project";
import { SettingsPage } from "./pages/Settings";
import { AppProvider, useApp } from "./state";
import { api } from "./api";
import { clsx, useLoad } from "./util";

const nav = (): [string, string, string][] => [
  ["/", t("Beranda", "Home"), "home"],
  ["/proyek", t("Proyek", "Projects"), "film"],
  ["/pengaturan", t("Pengaturan", "Settings"), "gear"],
];

/** Versi app di kaki sidebar + tanda bila ada versi baru (daftar rilis diperiksa server sekali sehari). */
function VersionInfo() {
  const { go } = useApp();
  const { data } = useLoad(() => api.updateStatus(false).catch(() => null), []);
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
  return (
    <>
      <div className="app">
        <aside className="side">
          <div className="brand"><div className="logo"><Icon name="play" size={16} /></div>Clipper Hebat</div>
          <Nav />
          <div className="foot">
            {t("Berjalan di laptop ini saja.", "Runs on this laptop only.")}<br />
            {t("Tutup jendela server untuk berhenti.", "Close the server window to stop.")}
            <VersionInfo />
            <button className="linkbtn" onClick={() => openReport()}><Icon name="warn" size={13} />{t("Laporkan masalah", "Report a problem")}</button>
          </div>
        </aside>
        <main className="main"><Page /></main>
      </div>
      <nav className="bnav" aria-label={t("Navigasi", "Navigation")}><Nav bottom /></nav>
      <Queue />
      <ReportHost />
    </>
  );
}
