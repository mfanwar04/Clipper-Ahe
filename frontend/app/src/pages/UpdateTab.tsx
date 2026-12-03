// Pengaturan > Update app: rilis GitHub, saluran stabil/beta, update satu klik, kembali ke versi lama
// (clipper/updater.py). Saat update berjalan server berhenti sebentar; halaman ini menunggu lalu memuat ulang.
import { useEffect, useState } from "react";
import { api, Release, Settings as S, UpdateStatus } from "../api";
import { Modal } from "../components/Modal";
import { locale, t } from "../i18n";
import { useApp } from "../state";
import { useLoad } from "../util";

const blockedText = (code: string): string => ({
  dirty: t("Ada file app yang diubah tetapi belum di-commit (folder pengembang). Simpan atau buang perubahan itu dulu.", "Some app files have uncommitted changes (developer folder). Commit or discard them first."),
  no_uv: t("uv belum terpasang. Jalankan setup.bat sekali.", "uv is not installed. Run setup.bat once."),
}[code] ?? code);

const day = (iso: string | null | undefined) => {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return isNaN(+d) ? iso : d.toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
};
const clock = (iso: string | null | undefined) => {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(+d) ? iso : d.toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
};
const mmss = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="setrow">
      <div><b>{label}</b>{hint ? <div className="hint">{hint}</div> : null}</div>
      <div className="ctl">{children}</div>
    </div>
  );
}

/** Versi sekarang dalam kata-kata. */
export function versionLabel(st: UpdateStatus): string {
  const c = st.current;
  if (!c.version) return t("tidak diketahui", "unknown");
  return c.exact ? c.version : t(`${c.version} + perubahan (${c.commit})`, `${c.version} + changes (${c.commit})`);
}

function Notes({ text }: { text: string }) {
  if (!text) return null;
  return <div className="note" style={{ whiteSpace: "pre-wrap", marginTop: 8, maxHeight: 220, overflow: "auto" }}>{text}</div>;
}

/** Jendela "Memperbarui...": server berhenti, pembaru bekerja, app kembali -> muat ulang halaman. */
function Updating({ tag, onClose }: { tag: string; onClose: () => void }) {
  const [secs, setSecs] = useState(0);
  const [phase, setPhase] = useState<"stopping" | "installing" | "back" | "slow">("stopping");
  useEffect(() => {
    const t0 = Date.now();
    let wentDown = false;
    let stop = false;
    const tick = setInterval(() => setSecs(Math.round((Date.now() - t0) / 1000)), 1000);
    const poll = async () => {
      while (!stop) {
        await new Promise((r) => setTimeout(r, 2000));
        try {
          await api.health();
          if (wentDown || Date.now() - t0 > 20000) { // kembali (atau tidak pernah berhenti): muat ulang
            setPhase("back");
            location.reload();
            return;
          }
        } catch {
          wentDown = true;
          setPhase(Date.now() - t0 > 15 * 60000 ? "slow" : "installing");
        }
      }
    };
    poll();
    return () => { stop = true; clearInterval(tick); };
  }, []);
  return (
    <Modal title={t(`Memperbarui ke ${tag}`, `Updating to ${tag}`)} onClose={onClose}>
      <p style={{ marginTop: 0 }}>
        {phase === "stopping" ? t("Menutup app...", "Closing the app...")
          : phase === "back" ? t("Selesai. Memuat ulang...", "Done. Reloading...")
          : phase === "slow" ? t("Belum kembali. Lihat jendela hitam \"Clipper Hebat - memperbarui\". Bila sudah tertutup, buka lagi lewat buka-clipper.bat.", "Not back yet. Check the black \"Clipper Hebat - memperbarui\" window. If it has closed, open the app again with buka-clipper.bat.")
          : t("Memasang versi baru. Jendela hitam \"Clipper Hebat - memperbarui\" menampilkan langkahnya.", "Installing the new version. The black \"Clipper Hebat - memperbarui\" window shows each step.")}
      </p>
      <p className="muted small">
        {t(`Berjalan ${mmss(secs)}. Biasanya kurang dari 1 menit; bila library baru perlu dipasang bisa beberapa menit. Halaman ini memuat ulang sendiri saat app kembali.`,
          `Running for ${mmss(secs)}. Usually under a minute; if new libraries are needed it can take a few minutes. This page reloads by itself when the app is back.`)}
      </p>
    </Modal>
  );
}

export function UpdateTab({ s, save }: { s: S; save: (patch: S, msg?: string) => Promise<void> }) {
  const { toast } = useApp();
  const [checking, setChecking] = useState(false);
  const [applying, setApplying] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const { data: st, error, reload, setData } = useLoad(() => api.updateStatus(false), [s.update?.channel]);

  const check = async () => {
    setChecking(true);
    try { setData(await api.updateStatus(true)); } catch (e: any) { toast(e.message); } finally { setChecking(false); }
  };
  const install = async (r: Release, older: boolean) => {
    const q = older
      ? t(`Kembali ke ${r.tag}? App ditutup sebentar, versi itu dipasang, lalu app dibuka lagi. Proyek, pengaturan, dan kunci API tidak disentuh.`,
        `Go back to ${r.tag}? The app closes briefly, that version is installed, then the app opens again. Projects, settings and API keys are not touched.`)
      : t(`Update ke ${r.tag}? App ditutup sebentar, versi baru dipasang, lalu app dibuka lagi. Proyek, pengaturan, dan kunci API tidak disentuh.`,
        `Update to ${r.tag}? The app closes briefly, the new version is installed, then the app opens again. Projects, settings and API keys are not touched.`);
    if (!confirm(q)) return;
    try {
      await api.updateApply(r.tag);
      setApplying(r.tag);
    } catch (e: any) {
      toast(e.message);
      reload();
    }
  };

  if (error) return <div className="note warn">{error}</div>;
  if (!st) return <p className="muted">{t("Memuat...", "Loading...")}</p>;
  const cannot = st.blocked.length > 0 || st.busy > 0 || !st.can_restart;
  const last = st.last;
  const others = st.releases.filter((r) => !r.installed && r.tag !== st.update?.tag && r.tag !== st.previous?.tag);

  return (
    <>
      {applying ? <Updating tag={applying} onClose={() => setApplying(null)} /> : null}
      <Row label={t("Versi sekarang", "Current version")}
        hint={st.current.mode === "git"
          ? t(`Folder git${st.current.branch ? `, cabang ${st.current.branch}` : ""}: update memasang tag rilis.`, `Git folder${st.current.branch ? `, branch ${st.current.branch}` : ""}: updates check out the release tag.`)
          : t("Folder hasil unduhan zip: update menimpa file app saja.", "Folder from a zip download: updates replace app files only.")}>
        <b>{versionLabel(st)}</b>
      </Row>
      <Row label={t("Saluran update", "Update channel")} hint={t("Stabil = sudah dipakai beberapa hari tanpa masalah (untuk tim). Beta = versi terbaru lebih dulu (untuk pemilik).", "Stable = used for a few days without problems (for the team). Beta = newest versions first (for the owner).")}>
        <select value={s.update?.channel ?? "stable"} aria-label={t("Saluran update", "Update channel")}
          onChange={(e) => save({ update: { channel: e.target.value } })}>
          <option value="stable">{t("Stabil", "Stable")}</option>
          <option value="beta">Beta</option>
        </select>
      </Row>
      <Row label={t("Periksa otomatis", "Check automatically")} hint={t("Setiap kali app dibuka (di belakang layar; tanpa internet memakai daftar terakhir). Versi baru diberitahukan sekali. Hanya membaca daftar rilis di GitHub; tidak ada data yang dikirim.", "Every time the app opens (in the background; without internet the last list is used). A new version is announced once. It only reads the release list on GitHub; no data is sent.")}>
        <label className="sw" title={t("Periksa otomatis", "Check automatically")}>
          <input type="checkbox" checked={s.update?.auto_check ?? true} onChange={(e) => save({ update: { auto_check: e.target.checked } })}
            aria-label={t("Periksa otomatis", "Check automatically")} /><i />
        </label>
      </Row>
      <Row label={t("Terakhir diperiksa", "Last checked")} hint={st.check_error ? t("Tidak bisa menghubungi GitHub (internet?). Daftar di bawah dari pemeriksaan terakhir.", "Could not reach GitHub (internet?). The list below is from the last check.") : undefined}>
        <span className="row" style={{ gap: 8 }}>
          <span className="muted">{st.checked ? clock(st.checked) : t("belum pernah", "never")}</span>
          <button className="btn sm" disabled={checking} onClick={check}>{checking ? t("Memeriksa...", "Checking...") : t("Periksa sekarang", "Check now")}</button>
        </span>
      </Row>

      {last && !last.ok ? (
        <div className="note warn" style={{ marginTop: 12 }}>
          {t(`Update ke ${last.to} gagal (${clock(last.time)}); app tetap di versi sebelumnya. Pesan: ${last.error}`,
            `The update to ${last.to} failed (${clock(last.time)}); the app stayed on the previous version. Message: ${last.error}`)}
        </div>
      ) : last && last.ok && last.to === st.current.version ? (
        <div className="note" style={{ marginTop: 12 }}>
          {t(`Diperbarui dari ${last.from ?? "versi tidak diketahui"} ke ${last.to} (${clock(last.time)}).`, `Updated from ${last.from ?? "an unknown version"} to ${last.to} (${clock(last.time)}).`)}
        </div>
      ) : null}
      {st.blocked.map((b) => <div key={b} className="note warn" style={{ marginTop: 12 }}>{blockedText(b)}</div>)}
      {st.busy > 0 ? <div className="note warn" style={{ marginTop: 12 }}>{t("Antrian masih berjalan. Update bisa dimulai setelah semua pekerjaan selesai atau dibatalkan.", "The queue is still working. You can update once every job has finished or been cancelled.")}</div> : null}
      {!st.can_restart ? <div className="note warn" style={{ marginTop: 12 }}>{t("App ini tidak dibuka lewat buka-clipper.bat, jadi tidak bisa menutup dirinya sendiri. Pakai update-app.bat.", "This app was not opened with buka-clipper.bat, so it cannot close itself. Use update-app.bat instead.")}</div> : null}

      <div className="card" style={{ marginTop: 14 }}>
        {st.update ? (
          <>
            <div className="row between">
              <div>
                <b>{t(`Versi baru: ${st.update.tag}`, `New version: ${st.update.tag}`)}</b>{" "}
                {st.update.beta ? <span className="pill info">beta</span> : null}
                <div className="muted small">{day(st.update.date)}</div>
              </div>
              <button className="btn pri" disabled={cannot} onClick={() => install(st.update!, false)}>{t("Update sekarang", "Update now")}</button>
            </div>
            <Notes text={st.update.notes} />
          </>
        ) : (
          <div className="muted">
            {st.releases.length === 0
              ? (st.checked ? t("Belum ada rilis di saluran ini.", "There are no releases on this channel yet.") : t("Belum diperiksa. Tekan \"Periksa sekarang\".", "Not checked yet. Press \"Check now\"."))
              : t("Sudah versi terbaru di saluran ini.", "You have the latest version on this channel.")}
          </div>
        )}
        {st.previous ? (
          <div className="row between" style={{ marginTop: 14 }}>
            <div className="muted small">{t("Ada masalah setelah update? Kembali ke versi sebelumnya.", "Problems after an update? Go back to the previous version.")}</div>
            <button className="btn sm" disabled={cannot} onClick={() => install(st.previous!, true)}>{t(`Kembali ke ${st.previous.tag}`, `Go back to ${st.previous.tag}`)}</button>
          </div>
        ) : null}
      </div>

      {others.length > 0 ? (
        <div style={{ marginTop: 12 }}>
          <button className="btn sm ghost" onClick={() => setShowAll(!showAll)}>
            {showAll ? t("Sembunyikan versi lain", "Hide other versions") : t(`Versi lain (${others.length})`, `Other versions (${others.length})`)}
          </button>
          {showAll ? others.map((r) => (
            <div key={r.tag} className="setrow">
              <div>
                <b>{r.tag}</b> {r.beta ? <span className="pill info">beta</span> : null}
                <div className="hint">{day(r.date)}{r.notes ? ` - ${r.notes.split("\n")[0].slice(0, 120)}` : ""}</div>
              </div>
              <div className="ctl"><button className="btn sm" disabled={cannot} onClick={() => install(r, !r.newer)}>{t("Pasang", "Install")}</button></div>
            </div>
          )) : null}
        </div>
      ) : null}
      <p className="muted small" style={{ marginTop: 14 }}>
        {t("Bila app tidak mau terbuka setelah update: klik dua kali update-app.bat lalu pilih \"Kembali ke versi sebelumnya\".",
          "If the app will not open after an update: double-click update-app.bat and choose \"Kembali ke versi sebelumnya\" (go back to the previous version).")}
      </p>
    </>
  );
}
