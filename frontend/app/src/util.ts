import { useCallback, useEffect, useState } from "react";
import { dec, locale } from "./i18n";

/** 754.2 -> "12:34"; di atas satu jam "1:02:03". */
export function fmt(s: number | null | undefined): string {
  const v = Math.max(0, Math.floor(s ?? 0));
  const h = Math.floor(v / 3600), m = Math.floor((v % 3600) / 60), sec = v % 60;
  const mm = String(m).padStart(2, "0"), ss = String(sec).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** Format template permintaan tim: 00:00:00. */
export function fmtHms(s: number): string {
  const v = Math.max(0, Math.floor(s));
  return [Math.floor(v / 3600), Math.floor((v % 3600) / 60), v % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

export function fmtDate(epoch: number): string {
  return new Date(epoch * 1000).toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function fmtSize(bytes: number): string {
  if (bytes > 1e9) return dec(bytes / 1e9) + " GB";
  return Math.max(1, Math.round(bytes / 1e6)) + " MB";
}

/** Nama proyek tanpa ekor "[idYouTube]". */
export const cleanName = (n: string) => n.replace(/\s*\[[^\]]+\]\s*$/, "");

export const clsx = (...xs: (string | false | null | undefined)[]) => xs.filter(Boolean).join(" ");

/** Ambil data dari server; `reload` mengambil ulang. `deps` memicu ambil ulang otomatis. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const reload = useCallback(() => {
    setLoading(true);
    return fn()
      .then((d) => { setData(d); setError(""); })
      .catch((e) => setError(e.message || String(e)))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}
