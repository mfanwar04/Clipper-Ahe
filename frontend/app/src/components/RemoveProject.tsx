// Hapus proyek (issue #38): dari daftar saja (file tetap di disk) atau sekalian file-nya (ke Recycle Bin).
import { useState } from "react";
import { api, ProjectSummary } from "../api";
import { t } from "../i18n";
import { useApp } from "../state";
import { cleanName, fmtSize, useLoad } from "../util";
import { Modal } from "./Modal";

export function RemoveProject({ p, onClose, onDone }: { p: ProjectSummary; onClose: () => void; onDone: () => void }) {
  const { toast } = useApp();
  const { data: info, error } = useLoad(() => api.removeInfo(p.id), [p.id]);
  const [files, setFiles] = useState(false);
  const [busy, setBusy] = useState(false);

  const remove = () => {
    setBusy(true);
    api.removeProject(p.id, files)
      .then((r) => {
        toast(r.mode === "files"
          ? t(`Proyek dihapus, ${fmtSize(r.bytes)} dipindah ke Recycle Bin`, `Project deleted, ${fmtSize(r.bytes)} moved to the Recycle Bin`)
          : t("Proyek dihapus dari daftar. File-nya tetap ada di folder arsip.", "Project removed from the list. Its files are kept in the archive folder."));
        onDone();
      })
      .catch((e) => { toast(e.message); setBusy(false); });
  };

  const opt = (value: boolean, title: string, desc: string) => (
    <label className="card" style={{ display: "flex", gap: 10, padding: 12, marginBottom: 8, cursor: "pointer", outline: files === value ? "2px solid var(--accent)" : undefined }}>
      <input type="radio" name="remove-mode" checked={files === value} onChange={() => setFiles(value)} style={{ marginTop: 3 }} />
      <span style={{ minWidth: 0, overflowWrap: "anywhere" }}><b>{title}</b><br /><span className="muted small">{desc}</span></span>
    </label>
  );

  return (
    <Modal title={t(`Hapus proyek "${cleanName(p.name)}"?`, `Delete project "${cleanName(p.name)}"?`)} onClose={onClose}>
      {error ? <div className="note warn">{error}</div> : null}
      {info ? (
        <p className="muted small" style={{ marginTop: 0 }}>
          {t(`Folder proyek: ${fmtSize(info.bytes)}, ${info.rendered} klip sudah dirender.`,
            `Project folder: ${fmtSize(info.bytes)}, ${info.rendered} rendered ${info.rendered === 1 ? "clip" : "clips"}.`)}
        </p>
      ) : !error ? <p className="muted small">{t("Menghitung ukuran...", "Measuring size...")}</p> : null}
      {opt(false, t("Hapus dari daftar saja", "Remove from the list only"),
        t(`Proyek hilang dari app. Video sumber, transkrip dan klip hasil tetap ada di ${info?.archive ?? "folder arsip"}.`,
          `The project disappears from the app. The source video, transcript and finished clips stay in ${info?.archive ?? "the archive folder"}.`))}
      {opt(true, t("Hapus sekalian file-nya", "Delete its files too"),
        t(`Seluruh folder proyek (${info ? fmtSize(info.bytes) : "..."}) dipindah ke Recycle Bin, masih bisa dikembalikan dari sana.`,
          `The whole project folder (${info ? fmtSize(info.bytes) : "..."}) goes to the Recycle Bin, so you can still restore it from there.`))}
      <p className="muted small">{t("Video asli yang dulu Anda pilih dari disk tidak disentuh: app memakai salinannya.",
        "The original video you picked from your disk is never touched: the app works on its own copy.")}</p>
      {info?.busy ? <div className="note warn" style={{ marginBottom: 8 }}>{t("Proyek ini masih punya pekerjaan di antrian. Tunggu selesai atau batalkan dulu.",
        "This project still has work in the queue. Wait for it to finish or cancel it first.")}</div> : null}
      <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
        <button className="btn" onClick={onClose}>{t("Batal", "Cancel")}</button>
        <button className="btn pri" disabled={busy || !info || info.busy} onClick={remove}>
          {busy ? t("Menghapus...", "Deleting...") : files ? t("Hapus proyek + file", "Delete project + files") : t("Hapus dari daftar", "Remove from list")}
        </button>
      </div>
    </Modal>
  );
}
