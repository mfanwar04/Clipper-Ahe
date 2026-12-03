// Detail proyek: 4 langkah (Transkrip -> Pilih klip -> Review klip -> Hasil).
import { useEffect } from "react";
import { api, Job, ProjectDetail } from "../api";
import { useApp, isActive } from "../state";
import { cleanName, clsx, fmt, useLoad } from "../util";
import { Review } from "./Review";
import { Results } from "./Results";
import { SelectStep } from "./SelectStep";
import { TranscriptStep } from "./TranscriptStep";

const STEPS: [string, string][] = [["transkrip", "Transkrip"], ["pilih", "Pilih klip"], ["review", "Review klip"], ["hasil", "Hasil"]];

export interface StepProps {
  p: ProjectDetail;
  reload: () => void;
  jobs: Job[]; // pekerjaan proyek ini yang menunggu/berjalan
}

export function ProjectPage({ pid, step }: { pid: string; step?: string }) {
  const { go, version, jobs } = useApp();
  const { data: p, error, reload } = useLoad(() => api.project(pid), [pid, version(pid)]);
  const rendering = jobs.some((j) => j.project_id === pid && j.kind === "render" && j.status === "running");

  // selama render berjalan, ambil data tiap 5 detik agar klip yang sudah jadi langsung muncul
  useEffect(() => {
    if (!rendering) return;
    const h = setInterval(reload, 5000);
    return () => clearInterval(h);
  }, [rendering, reload]);

  if (error) return (
    <>
      <button className="btn sm ghost back" onClick={() => go("/proyek")}>&larr; Semua proyek</button>
      <div className="note warn" style={{ marginTop: 12 }}>{error}</div>
    </>
  );
  if (!p) return <p className="muted">Memuat proyek...</p>;

  const cur = step && STEPS.some(([k]) => k === step) ? step : p.candidates.length ? "review" : p.has_transcript ? "pilih" : "transkrip";
  const finished: Record<string, boolean> = { transkrip: p.has_transcript, pilih: p.clips > 0, review: p.rendered > 0, hasil: false };
  const mine = jobs.filter((j) => j.project_id === pid && isActive(j));
  const props: StepProps = { p, reload, jobs: mine };

  return (
    <>
      <button className="btn sm ghost back" onClick={() => go("/proyek")}>&larr; Semua proyek</button>
      <h1 style={{ marginTop: 6 }}>{cleanName(p.name)}</h1>
      <p className="sub">
        {fmt(p.duration)} | {p.width}x{p.height}, {Math.round(p.fps)} fps | {p.clips} klip, {p.rendered} sudah dirender
        {p.source_exists ? "" : " | video sumber sudah dihapus"}
      </p>
      <nav className="steps" aria-label="Langkah">
        {STEPS.map(([k, l], i) => (
          <button key={k} className={clsx("step", k === cur && "on", finished[k] && "done")} onClick={() => go(`/proyek/${pid}/${k}`)}
            aria-current={k === cur ? "step" : undefined}>
            <span className="n">{finished[k] ? "✓" : i + 1}</span>{l}
          </button>
        ))}
      </nav>
      {cur === "transkrip" ? <TranscriptStep {...props} /> : null}
      {cur === "pilih" ? <SelectStep {...props} /> : null}
      {cur === "review" ? <Review {...props} /> : null}
      {cur === "hasil" ? <Results {...props} /> : null}
    </>
  );
}
