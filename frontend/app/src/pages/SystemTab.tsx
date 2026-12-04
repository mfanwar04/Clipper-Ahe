// Pengaturan > Laptop ini: hasil scan sistem + benchmark (clipper/sysbench.py) dan pengaturan pilihannya.
import { api, SettingChange, SystemStatus } from "../api";
import { DataLocation } from "../components/DataLocation";
import { Icon } from "../components/Icon";
import { line } from "../components/Queue";
import { dec, jobText, locale, t } from "../i18n";
import { isActive, useApp } from "../state";
import { useLoad } from "../util";

// kode masalah dari server -> teks dua bahasa (versi CLI: sysbench.ISSUE_TEXT)
const issueText = (code: string): string => ({
  os_old: t("Windows bukan 10/11 64-bit: app mungkin tidak berjalan baik.", "Windows is not 10/11 64-bit: the app may not run well."),
  ram_low: t("RAM kurang dari 8 GB: proses bisa sangat lambat atau gagal.", "Less than 8 GB of RAM: jobs may be very slow or fail."),
  disk_low: t("Ruang kosong kurang dari 15 GB: video dan model butuh ruang. Hapus file yang tidak dipakai.", "Less than 15 GB of free space: videos and models need room. Delete files you no longer need."),
  no_ffmpeg: t("FFmpeg tidak ditemukan: jalankan setup.bat.", "FFmpeg was not found: run setup.bat."),
  no_gpu: t("Tidak ada kartu grafis NVIDIA yang bisa dipakai: transkripsi di laptop ini lambat. Saran: transkripsi lewat internet (Groq, berbayar kecil) di tab Transkripsi.", "No usable NVIDIA graphics card: transcription on this laptop is slow. Tip: transcribe over the internet (Groq, small cost) in the Transcription tab."),
  gpu_failed: t("Kartu grafis ada tetapi gagal atau macet saat tes transkripsi: transkripsi memakai prosesor.", "The graphics card failed or froze during the transcription test: transcription uses the processor."),
  slow_transcribe: t("Transkripsi di laptop ini lambat. Saran: transkripsi lewat internet (Groq, berbayar kecil) di tab Transkripsi.", "Transcription on this laptop is slow. Tip: transcribe over the internet (Groq, small cost) in the Transcription tab."),
  no_llm_key: t("Kunci API untuk AI pemilih klip belum diisi (tab AI & kunci API).", "The API key for the clip-finding AI is not set yet (AI & API keys tab)."),
  no_sample: t("Tidak ada audio uji untuk tes transkripsi: pengaturan transkripsi tidak diubah.", "No test audio for the transcription test: transcription settings were not changed."),
}[code] ?? code);

const settingName = (c: SettingChange): string => ({
  local_model: t("Model Whisper", "Whisper model"),
  device: t("Transkripsi memakai", "Transcribe with"),
  compute_type: t("Mode hitung Whisper", "Whisper compute mode"),
  encoder: t("Pemroses render", "Render with"),
}[c.key] ?? `${c.section}.${c.key}`);

const settingValue = (key: string, v: unknown): string => {
  const s = String(v);
  if (key === "device") return ({ auto: t("Otomatis (kartu grafis dulu)", "Automatic (graphics card first)"), cuda: t("Kartu grafis", "Graphics card"), cpu: t("Prosesor", "Processor") } as Record<string, string>)[s] ?? s;
  if (key === "encoder") return ({ auto: t("Otomatis (kartu grafis bila ada)", "Automatic (graphics card if any)"), gpu: t("Kartu grafis", "Graphics card"), cpu: t("Prosesor", "Processor") } as Record<string, string>)[s] ?? s;
  if (key === "compute_type" && s === "auto") return t("Otomatis", "Automatic");
  return s;
};

const where = (d: string) => (d === "cuda" ? t("kartu grafis", "graphics card") : t("prosesor", "processor"));
const gb = (v: number | null | undefined) => (v == null ? "?" : `${dec(v)} GB`);

function Spec({ label, children }: { label: string; children: React.ReactNode }) {
  return <tr><td className="muted" style={{ width: "34%" }}>{label}</td><td>{children}</td></tr>;
}

export function SystemTab({ onApplied }: { onApplied: () => void }) {
  const { jobs, addJob, toast, version } = useApp();
  const { data, error, reload, setData } = useLoad<SystemStatus>(api.system, [version("")]);
  const running = jobs.find((j) => j.kind === "benchmark" && isActive(j)) ?? (data?.job && isActive(data.job) ? data.job : null);

  const start = async () => {
    try {
      addJob(await api.startBenchmark(false));
      toast(t("Scan sistem masuk antrian", "System scan added to the queue"));
    } catch (e: any) { toast(e.message); }
  };
  const apply = async () => {
    try {
      const r = await api.applyBenchmark();
      toast(r.applied.length ? t("Pengaturan saran dipakai", "Suggested settings applied") : t("Pengaturan sudah sesuai", "Settings already match"));
      if (data) setData({ ...data, changes: [] });
      onApplied();
      reload();
    } catch (e: any) { toast(e.message); }
  };

  if (error) return <div className="note warn">{error}</div>;
  if (!data) return <p className="muted">{t("Memuat...", "Loading...")}</p>;
  const r = data.result;
  const sc = r?.scan;

  return (
    <>
      <div className="setrow">
        <div>
          <b>{t("Scan sistem & benchmark", "System scan & benchmark")}</b>
          <div className="hint">
            {t("Mengenali laptop ini lalu menguji transkripsi 30 detik dan render 5 detik untuk memilih pengaturan tercepat dengan kualitas terbaik. 2-5 menit.", "Checks this laptop, then tests a 30-second transcription and a 5-second render to pick the fastest settings with the best quality. 2-5 minutes.")}
            {r ? <> {t("Terakhir", "Last run")}: {new Date(r.when * 1000).toLocaleString(locale())} ({t("selama", "took")} {Math.round(r.duration_s)} {t("dtk", "s")}).</> : null}
          </div>
        </div>
        <div className="ctl">
          {running
            ? <span className="muted">{jobText(running.step) || jobText(running.title)}<br />{line(running)}</span>
            : <button className="btn" onClick={start}>{r ? t("Jalankan lagi", "Run again") : t("Jalankan sekarang", "Run now")}</button>}
        </div>
      </div>

      {!r ? (
        <p className="muted" style={{ marginTop: 12 }}>{t("Belum pernah dijalankan di laptop ini.", "Not run on this laptop yet.")}</p>
      ) : (
        <>
          {r.issues.length ? (
            <div style={{ display: "grid", gap: 6, margin: "12px 0" }}>
              {r.issues.map((c) => <div key={c} className="note warn">{issueText(c)}</div>)}
            </div>
          ) : null}

          <h3 style={{ marginTop: 16 }}>{t("Pengaturan pilihan benchmark", "Settings chosen by the benchmark")}</h3>
          {data.changes.length ? (
            <>
              <div className="tablewrap"><table>
                <thead><tr><th>{t("Pengaturan", "Setting")}</th><th>{t("Sekarang", "Now")}</th><th>{t("Saran", "Suggested")}</th></tr></thead>
                <tbody>{data.changes.map((c) => (
                  <tr key={c.key}><td>{settingName(c)}</td><td>{settingValue(c.key, c.current)}</td><td><b>{settingValue(c.key, c.recommended)}</b></td></tr>
                ))}</tbody>
              </table></div>
              <button className="btn" style={{ marginTop: 10 }} onClick={apply}>{t("Pakai saran ini", "Use these suggestions")}</button>
              <div className="hint" style={{ marginTop: 6 }}>{t("Anda tetap bisa mengubahnya sendiri di tab lain.", "You can still change them yourself in the other tabs.")}</div>
            </>
          ) : (
            <p className="muted">
              {t("Pengaturan sekarang sudah sesuai saran benchmark.", "Current settings already match the benchmark's suggestions.")}
              {r.applied.length ? ` ${t("Diubah otomatis", "Changed automatically")}: ${r.applied.map((c) => `${settingName(c)} = ${settingValue(c.key, c.recommended)}`).join(", ")}.` : ""}
            </p>
          )}

          <h3 style={{ marginTop: 16 }}>{t("Hasil tes", "Test results")}</h3>
          <div className="tablewrap"><table>
            <tbody>
              {r.whisper.map((w, i) => (
                <tr key={`w${i}`}>
                  <td style={{ width: "34%" }}>{t("Transkripsi", "Transcription")}: {w.model}, {where(w.device)} ({w.compute})</td>
                  <td>{w.ok
                    ? t(`${dec(w.speed ?? 0)}x kecepatan putar audio${(w.speed ?? 0) < 1 ? " (lebih lambat dari durasinya)" : ""}`,
                        `${dec(w.speed ?? 0)}x real time${(w.speed ?? 0) < 1 ? " (slower than the audio itself)" : ""}`)
                    : <span className="muted">{w.error === "timeout" ? t("macet (tidak selesai dalam batas waktu)", "froze (did not finish in time)") : `${t("gagal", "failed")}: ${w.error}`}</span>}</td>
                </tr>
              ))}
              {r.render.map((x, i) => (
                <tr key={`r${i}`}>
                  <td>{t("Render 5 detik", "5-second render")}: {x.encoder.endsWith("_nvenc") ? t("kartu grafis", "graphics card") : t("prosesor", "processor")} ({x.encoder})</td>
                  <td>{x.ok ? `${dec(x.seconds ?? 0)} ${t("dtk", "s")}` : <span className="muted">{t("gagal", "failed")}: {x.error}</span>}</td>
                </tr>
              ))}
              {!r.whisper.length && !r.render.length ? <tr><td colSpan={2} className="muted">{t("Tidak ada tes yang berjalan.", "No tests ran.")}</td></tr> : null}
            </tbody>
          </table></div>
          <div className="hint" style={{ marginTop: 6 }}>
            {r.sample === "project" ? t("Audio uji: 30 detik dari video proyek terbaru.", "Test audio: 30 seconds from the latest project video.")
              : r.sample === "tts" ? t("Audio uji: suara buatan Windows (belum ada proyek).", "Test audio: a Windows synthetic voice (no projects yet).") : null}
          </div>

          {data.notes ? (
            <>
              <div className="row between" style={{ marginTop: 16 }}>
                <h3 style={{ margin: 0 }}>{t("Catatan benchmark", "Benchmark notes")}</h3>
                <button className="btn sm" onClick={() => navigator.clipboard.writeText(data.notes).then(() => toast(t("Catatan disalin", "Notes copied")))}>
                  <Icon name="copy" size={14} />{t("Salin", "Copy")}
                </button>
              </div>
              <p className="hint">{t("Benchmark cukup sekali. App tidak menjalankannya lagi sendiri; bila hardware laptop berganti, app bertanya dulu. Catatan ini ikut di zip Laporkan masalah.",
                "The benchmark only needs to run once. The app never reruns it by itself; if the laptop's hardware changes, it asks first. These notes are included in the Report a problem zip.")}</p>
              <pre className="notes">{data.notes}</pre>
            </>
          ) : null}

          {sc ? (
            <>
              <h3 style={{ marginTop: 16 }}>{t("Laptop ini", "This laptop")}</h3>
              <div className="tablewrap"><table><tbody>
                <Spec label="Windows">{sc.os.name} {sc.os.release} ({sc.os.bits64 ? "64-bit" : "32-bit"})</Spec>
                <Spec label={t("Prosesor", "Processor")}>{sc.cpu.name} ({sc.cpu.threads} thread)</Spec>
                <Spec label="RAM">{gb(sc.ram.total_gb)} ({t("kosong", "free")} {gb(sc.ram.free_gb)})</Spec>
                <Spec label={t("Kartu grafis", "Graphics card")}>
                  {sc.gpus.length ? sc.gpus.map((g: any) => `${g.name}${g.vram_gb ? ` (${gb(g.vram_gb)})` : ""}`).join(", ") : "-"}
                  {sc.cuda_devices ? "" : <span className="muted"> | {t("CUDA tidak tersedia", "CUDA not available")}</span>}
                </Spec>
                <Spec label={t("Ruang disk", "Disk space")}>
                  {t("kosong", "free")} {gb(sc.disk.free_gb)} {t("dari", "of")} {gb(sc.disk.total_gb)}
                  {sc.disk.write_mb_s ? `, ${t("tulis", "write")} ${sc.disk.write_mb_s} MB/${t("dtk", "s")}` : ""}
                </Spec>
                <Spec label="FFmpeg">
                  {sc.ffmpeg.version ?? t("tidak ditemukan", "not found")}
                  {sc.ffmpeg.path ? ` | NVENC ${sc.ffmpeg.nvenc_h264 ? t("ada", "available") : t("tidak ada", "not available")}` : ""}
                </Spec>
                <Spec label={t("Kunci API", "API keys")}>
                  {Object.entries(sc.api_keys as Record<string, boolean>).filter(([, on]) => on).map(([k]) => k).join(", ") || t("belum ada", "none yet")}
                </Spec>
              </tbody></table></div>
            </>
          ) : null}
        </>
      )}
      <DataLocation />
    </>
  );
}
