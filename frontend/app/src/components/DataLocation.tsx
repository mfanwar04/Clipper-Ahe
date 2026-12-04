// Pengaturan > Laptop ini: lokasi folder data dan pindah ke drive lain (issue #88, clipper/datamove.py).
import { useState } from "react";
import { api, DataCheck } from "../api";
import { t } from "../i18n";
import { useApp } from "../state";
import { fmtSize, useLoad } from "../util";
import { Modal } from "./Modal";

const COPY_MB_S = 80; // perkiraan kasar kecepatan salin antar-drive untuk ETA di konfirmasi

function eta(bytes: number, sameDrive: boolean): string {
  if (sameDrive) return t("beberapa detik", "a few seconds");
  const min = Math.max(1, Math.round(bytes / (COPY_MB_S * 1024 * 1024) / 60));
  return t(`sekitar ${min} menit`, `about ${min} minute${min === 1 ? "" : "s"}`);
}

export function DataLocation() {
  const { toast } = useApp();
  const { data, reload } = useLoad(api.dataLocation, []);
  const [choice, setChoice] = useState<DataCheck | null>(null);
  const [busy, setBusy] = useState(false);

  const check = async (body: { path?: string; reset?: boolean }) => {
    setBusy(true);
    try { setChoice({ ...(await api.dataCheck(body)), reset: !!body.reset, path: body.path ?? "" }); }
    catch (e: any) { toast(e.message); }
    finally { setBusy(false); }
  };
  const pick = async () => {
    setBusy(true);
    try {
      const r = await api.dataPick();
      setBusy(false);
      if (r.path) await check({ path: r.path });
    } catch (e: any) { setBusy(false); toast(e.message); }
  };
  const move = async () => {
    if (!choice) return;
    setBusy(true);
    try {
      await api.dataMove({ path: choice.path, reset: choice.reset });
      toast(t("App ditutup sebentar; jendela pemindah menampilkan progresnya.", "The app closes for a moment; the mover window shows the progress."));
      setChoice(null);
    } catch (e: any) { setBusy(false); toast(e.message); reload(); }
  };

  if (!data) return null;
  const blocked = data.source === "env"
    ? t("Lokasi data diatur lewat CLIPPER_DATA_DIR.", "The data location is set by CLIPPER_DATA_DIR.")
    : !data.can_restart ? t("Buka app lewat buka-clipper.bat untuk memindahkan data.", "Open the app with buka-clipper.bat to move the data.")
    : data.busy ? t("Tunggu antrian selesai dulu.", "Wait for the queue to finish first.") : "";

  return (
    <>
      <h3 style={{ marginTop: 16 }}>{t("Lokasi data", "Data location")}</h3>
      <div className="setrow">
        <div>
          <b style={{ overflowWrap: "anywhere" }}>{data.path}</b>
          <div className="hint">
            {t("Proyek, video, klip, pengaturan, kunci API, model Whisper dan log.", "Projects, videos, clips, settings, API keys, Whisper models and logs.")}{" "}
            {fmtSize(data.bytes)} ({data.files} {t("file", "files")})
            {data.free != null ? <>; {t("drive ini masih kosong", "free on this drive")} {fmtSize(data.free)}</> : null}.
            {data.is_builtin ? null : <> {t("Lokasi bawaan", "Default location")}: {data.builtin}</>}
          </div>
          {blocked ? <div className="hint">{blocked}</div> : null}
        </div>
        <div className="ctl" style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "flex-end" }}>
          <button className="btn" disabled={busy || !!blocked} onClick={pick}>{t("Pindahkan ke...", "Move to...")}</button>
          {data.is_builtin ? null : (
            <button className="btn ghost" disabled={busy || !!blocked} onClick={() => check({ reset: true })}>{t("Kembalikan ke bawaan", "Back to default")}</button>
          )}
        </div>
      </div>

      {choice ? (
        <Modal title={t("Pindahkan data", "Move the data")} onClose={() => !busy && setChoice(null)}>
          <p className="small" style={{ marginTop: 0, overflowWrap: "anywhere" }}>
            {t("Dari", "From")}: <b>{data.path}</b><br />
            {t("Ke", "To")}: <b>{choice.dest}</b>
          </p>
          {choice.problems.length ? (
            <div style={{ display: "grid", gap: 6 }}>
              {choice.messages.map((m) => <div key={m} className="note warn">{m}</div>)}
              {choice.free != null && choice.problems.includes("no_space") ? (
                <div className="hint">{t("Perlu", "Needs")} {fmtSize(choice.bytes)} + 1 GB, {t("kosong", "free")} {fmtSize(choice.free)}.</div>
              ) : null}
            </div>
          ) : (
            <p className="muted small">
              {t(`${fmtSize(choice.bytes)} dipindah, ${eta(choice.bytes, choice.same_drive)}. Clipper Hebat ditutup, jendela pemindah menampilkan progres (persen, sisa waktu, jam selesai), lalu app terbuka lagi dengan data di tempat baru.`,
                `${fmtSize(choice.bytes)} to move, ${eta(choice.bytes, choice.same_drive)}. Clipper Hebat closes, the mover window shows the progress (percent, time left, finish time), then the app opens again with the data in its new place.`)}
              {choice.same_drive ? null : " " + t("Semua file disalin dan dicek ukurannya dulu; folder lama baru dihapus setelah salinan lengkap. Bila gagal, data tetap di tempat lama.",
                "Every file is copied and its size checked first; the old folder is deleted only once the copy is complete. If anything fails, the data stays where it was.")}
            </p>
          )}
          <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 10 }}>
            <button className="btn" disabled={busy} onClick={() => setChoice(null)}>{t("Batal", "Cancel")}</button>
            <button className="btn pri" disabled={busy || choice.problems.length > 0} onClick={move}>{t("Pindahkan sekarang", "Move now")}</button>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
