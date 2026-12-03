import { ReactNode, useEffect } from "react";
import { t } from "../i18n";
import { Icon } from "./Icon";

export function Modal({ title, onClose, children, wide }: { title: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", on);
    return () => removeEventListener("keydown", on);
  }, [onClose]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={"modal" + (wide ? " wide" : "")} role="dialog" aria-modal="true">
        <div className="row between" style={{ marginBottom: 10, flexWrap: "nowrap" }}>
          <b style={{ minWidth: 0 }}>{title}</b>
          <button className="btn sm ghost" onClick={onClose} aria-label={t("Tutup", "Close")}><Icon name="x" size={15} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

/** Label ungu "nanti": fitur yang sudah direncanakan tetapi belum ada di app. */
export function Later({ what }: { what: string }) {
  return <span className="pill later" title={`${t("Belum ada di app. Rencana", "Not in the app yet. Planned")}: ${what}`}>{t("nanti", "later")}</span>;
}
