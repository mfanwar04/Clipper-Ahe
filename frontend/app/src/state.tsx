// Keadaan bersama: alamat halaman (router kecil), antrian pekerjaan dari server, dan pesan singkat (toast).
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api, Job } from "./api";

// --- router ------------------------------------------------------------------------------------------
export function usePath(): [string, (to: string) => void] {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const on = () => setPath(location.pathname);
    addEventListener("popstate", on);
    return () => removeEventListener("popstate", on);
  }, []);
  const go = useCallback((to: string) => {
    if (to !== location.pathname) history.pushState(null, "", to);
    setPath(to);
    scrollTo(0, 0);
  }, []);
  return [path, go];
}

// --- konteks app -------------------------------------------------------------------------------------
const ACTIVE = new Set(["queued", "running"]);

interface AppCtx {
  go: (to: string) => void;
  path: string;
  jobs: Job[];
  /** naik setiap kali pekerjaan untuk proyek itu selesai (dipakai halaman untuk mengambil data lagi) */
  version: (projectId?: string) => number;
  addJob: (j: Job) => void;
  refreshJobs: () => void;
  toast: (msg: string) => void;
}

const Ctx = createContext<AppCtx>(null as unknown as AppCtx);
export const useApp = () => useContext(Ctx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [path, go] = usePath();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [versions, setVersions] = useState<Record<string, number>>({});
  const [toastMsg, setToastMsg] = useState("");
  const toastTimer = useRef<number>();
  const prev = useRef<Map<string, string> | null>(null);

  const toast = useCallback((msg: string) => {
    setToastMsg(msg);
    clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToastMsg(""), 3200);
  }, []);

  const applyJobs = useCallback((list: Job[]) => {
    const before = prev.current;
    if (before) {
      const bumped: string[] = [];
      for (const j of list) {
        const was = before.get(j.id);
        if (was && ACTIVE.has(was) && !ACTIVE.has(j.status)) {
          bumped.push(j.project_id || "");
          if (j.status === "done") toast(`Selesai: ${j.title}`);
          else if (j.status === "failed") toast(`Gagal: ${j.title}`);
        }
      }
      if (bumped.length)
        setVersions((v) => {
          const n: Record<string, number> = { ...v, "*": (v["*"] ?? 0) + 1 };
          for (const p of bumped) n[p] = (n[p] ?? 0) + 1;
          return n;
        });
    }
    prev.current = new Map(list.map((j) => [j.id, j.status]));
    setJobs(list);
  }, [toast]);

  const refreshJobs = useCallback(() => {
    api.jobs().then(applyJobs).catch(() => {});
  }, [applyJobs]);

  // tanya server tiap detik selama ada pekerjaan jalan, tiap 4 detik bila diam
  const anyActive = jobs.some((j) => ACTIVE.has(j.status));
  useEffect(() => {
    refreshJobs();
    const h = setInterval(refreshJobs, anyActive ? 1000 : 4000);
    return () => clearInterval(h);
  }, [refreshJobs, anyActive]);

  const addJob = useCallback((j: Job) => {
    setJobs((list) => [...list.filter((x) => x.id !== j.id), j]);
    prev.current?.set(j.id, j.status);
  }, []);

  const version = useCallback((pid?: string) => versions[pid ?? "*"] ?? 0, [versions]);

  return (
    <Ctx.Provider value={{ go, path, jobs, version, addJob, refreshJobs, toast }}>
      {children}
      <div className={"toast" + (toastMsg ? " on" : "")} role="status">{toastMsg}</div>
    </Ctx.Provider>
  );
}

export const isActive = (j: Job) => ACTIVE.has(j.status);
