// Detail proyek: 4 langkah (Transkrip -> Pilih klip -> Review klip -> Hasil).
import { useEffect, useState } from "react";
import { Icon } from "../components/Icon";
import { RemoveProject } from "../components/RemoveProject";
import { api, Job, ProjectDetail } from "../api";
import { t } from "../i18n";
import { useApp, isActive } from "../state";
import { cleanName, clsx, fmt, useLoad } from "../util";
import { ClipEditor } from "./ClipEditor";
import { Review } from "./Review";
import { Results } from "./Results";
import { SelectStep } from "./SelectStep";
import { TranscriptStep } from "./TranscriptStep";

const steps = (): [string, string][] => [
  ["transkrip", t("Transkrip", "Transcript")],
  ["pilih", t("Pilih klip", "Find clips")],
  ["review", t("Review klip", "Review clips")],
  ["hasil", t("Hasil", "Results")],
];

export interface StepProps {
  p: ProjectDetail;
  reload: () => void;
  jobs: Job[]; // pekerjaan proyek ini yang menunggu/berjalan
}

export function ProjectPage({ pid, step, clip, from }: { pid: string; step?: string; clip?: string; from?: string }) {
  const { go, version, jobs } = useApp();
  const { data: p, error, reload } = useLoad(() => api.project(pid), [pid, version(pid)]);
  const [removing, setRemoving] = useState(false);
  const rendering = jobs.some((j) => j.project_id === pid && j.kind === "render" && j.status === "running");

  // selama render berjalan, ambil data tiap 5 detik agar klip yang sudah jadi langsung muncul
  useEffect(() => {
    if (!rendering) return;
    const h = setInterval(reload, 5000);
    return () => clearInterval(h);
  }, [rendering, reload]);

  const back = <button className="btn sm ghost back" onClick={() => go("/proyek")}>&larr; {t("Semua proyek", "All projects")}</button>;
  if (error) return (
    <>
      {back}
      <div className="note warn" style={{ marginTop: 12 }}>{error}</div>
    </>
  );
  if (!p) return <p className="muted">{t("Memuat proyek...", "Loading project...")}</p>;

  const STEPS = steps();
  const editing = step === "ubah" && clip;  // editor klip: /proyek/<id>/ubah/<klip>[/hasil]
  const cur = editing ? (from === "hasil" ? "hasil" : "review") : step && STEPS.some(([k]) => k === step) ? step : p.candidates.length ? "review" : p.has_transcript ? "pilih" : "transkrip";
  const finished: Record<string, boolean> = { transkrip: p.has_transcript, pilih: p.clips > 0, review: p.rendered > 0, hasil: false };
  const mine = jobs.filter((j) => j.project_id === pid && isActive(j));
  const props: StepProps = { p, reload, jobs: mine };

  return (
    <>
      {back}
      <div className="row between" style={{ flexWrap: "nowrap", alignItems: "flex-start" }}>
        <h1 style={{ marginTop: 6, minWidth: 0 }}>{cleanName(p.name)}</h1>
        <button className="btn sm ghost" style={{ marginTop: 6 }} onClick={() => setRemoving(true)}><Icon name="trash" size={15} />{t("Hapus proyek", "Delete project")}</button>
      </div>
      {removing ? <RemoveProject p={p} onClose={() => setRemoving(false)} onDone={() => go("/proyek")} /> : null}
      <p className="sub">
        {fmt(p.duration)} | {p.width}x{p.height}, {Math.round(p.fps)} fps | {p.clips} {t("klip", p.clips === 1 ? "clip" : "clips")}, {p.rendered} {t("sudah dirender", "rendered")}
        {p.source_exists ? "" : ` | ${t("video sumber sudah dihapus", "source video has been deleted")}`}
      </p>
      <nav className="steps" aria-label={t("Langkah", "Steps")}>
        {STEPS.map(([k, l], i) => (
          <button key={k} className={clsx("step", k === cur && "on", finished[k] && "done")} onClick={() => go(`/proyek/${pid}/${k}`)}
            aria-current={k === cur ? "step" : undefined}>
            <span className="n">{finished[k] ? "✓" : i + 1}</span>{l}
          </button>
        ))}
      </nav>
      {editing ? <ClipEditor p={p} cid={clip} from={from ?? ""} jobs={mine} reload={reload} /> : <>
        {cur === "transkrip" ? <TranscriptStep {...props} /> : null}
        {cur === "pilih" ? <SelectStep {...props} /> : null}
        {cur === "review" ? <Review {...props} /> : null}
        {cur === "hasil" ? <Results {...props} /> : null}
      </>}
    </>
  );
}
