// Pengaturan > Musik (issue #111): musik latar bergiliran per klip, volume, ducking, pustaka lagu.
import { useEffect, useRef, useState } from "react";
import { MusicSearch } from "../components/MusicSearch";
import { api, MusicLibrary, MusicTrack, Settings as S } from "../api";
import { t } from "../i18n";
import { useApp } from "../state";
import { useLoad } from "../util";
import { Choice, Row, Switch } from "./Settings";

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

/** Tombol dengar/berhenti untuk satu lagu; satu lagu saja yang berbunyi sekaligus. */
export function useMusicPlayer() {
  const audio = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState("");
  useEffect(() => () => { audio.current?.pause(); }, []);
  const toggle = (id: string) => {
    audio.current?.pause();
    if (playing === id) { setPlaying(""); return; }
    const a = new Audio(api.musicUrl(id));
    a.volume = 0.6;
    a.onended = () => setPlaying("");
    a.play().catch(() => setPlaying(""));
    audio.current = a;
    setPlaying(id);
  };
  return { playing, toggle };
}

export function MusicTab({ s, save }: { s: S; save: (patch: S, msg?: string) => Promise<void> }) {
  const { toast } = useApp();
  const m = s.music as MusicLibrary["settings"];
  const { data, error, setData } = useLoad(() => api.music(), [JSON.stringify(m.tracks)]);
  const [busy, setBusy] = useState(false);
  const [searching, setSearching] = useState(false);
  const [volume, setVolume] = useState<number>(m.volume);
  const player = useMusicPlayer();
  useEffect(() => setVolume(m.volume), [m.volume]);
  const set = (key: string) => (value: unknown) => save({ music: { [key]: value } });

  const rotate = (track: MusicTrack, on: boolean) => {
    if (!data) return;
    const ids = data.tracks.filter((x) => (x.id === track.id ? on : x.in_rotation)).map((x) => x.id);
    if (!ids.length) { toast(t("Minimal satu lagu harus ikut bergiliran.", "At least one track must stay in the rotation.")); return; }
    // semua lagu dipilih = kirim daftar kosong, supaya lagu yang diimpor nanti otomatis ikut
    save({ music: { tracks: ids.length === data.tracks.length ? [] : ids } });
  };
  const pick = async () => {
    setBusy(true);
    try {
      const r = await api.pickMusic();
      setData(r);
      if (r.picked && r.track) toast(t(`"${r.track.name}" ditambahkan`, `"${r.track.name}" added`));
    } catch (e: any) { toast(e.message); } finally { setBusy(false); }
  };
  const remove = async (track: MusicTrack) => {
    if (!confirm(t(`Hapus "${track.name}" dari pustaka musik? File salinannya di folder data ikut dihapus.`,
      `Remove "${track.name}" from the music library? Its copy in the data folder is deleted too.`))) return;
    try {
      setData(await api.deleteMusic(track.id));
      toast(t("Musik dihapus", "Music removed"));
    } catch (e: any) { toast(e.message); }
  };

  return (
    <>
      <Row label={t("Musik latar", "Background music")} hint={t(
        "Musik pelan di bawah suara klip. Tiap klip memakai lagu berikutnya dari pustaka (bergiliran); di editor klip bisa diganti atau dimatikan untuk klip itu.",
        "Quiet music under the clip's sound. Each clip uses the next track from the library (in rotation); in the clip editor you can change it or turn it off for that clip.")}>
        <Switch label={t("Musik latar", "Background music")} on={m.enabled} set={set("enabled")} />
      </Row>
      <Row label={t("Volume musik", "Music volume")} hint={t("Dibanding suara orang. Bawaan 60.", "Compared with the speech. Default 60.")}>
        <div className="row" style={{ flexWrap: "nowrap", gap: 8 }}>
          <input type="range" min={0} max={100} step={5} value={volume} aria-label={t("Volume musik", "Music volume")}
            onChange={(e) => setVolume(Number(e.target.value))}
            onPointerUp={() => volume !== m.volume && set("volume")(volume)}
            onKeyUp={() => volume !== m.volume && set("volume")(volume)} />
          <b style={{ minWidth: 28, textAlign: "right" }}>{volume}</b>
        </div>
      </Row>
      <Row label={t("Mengecil saat orang bicara", "Quieter while people talk")} hint={t("Musik turun otomatis saat ada suara bicara dan naik lagi di jeda.", "The music drops automatically under speech and comes back up in the pauses.")}>
        <Switch label={t("Mengecil otomatis", "Automatic ducking")} on={m.ducking} set={set("ducking")} />
      </Row>
      <Row label={t("Musik mulai", "Music starts")}>
        <Choice label={t("Musik mulai", "Music starts")} value={m.start} set={set("start")}
          options={[["all", t("Sejak teaser (seluruh klip)", "From the teaser (whole clip)")], ["main", t("Saat judul muncul (klip utama)", "When the title appears (main clip)")]]} />
      </Row>
      <div className="setrow">
        <div>
          <b>{t("Pustaka musik", "Music library")}</b>
          <div className="hint">{t(
            "Centang = ikut bergiliran. Musik bawaan berlisensi CC0 (bebas dipakai, juga untuk usaha). Musik yang Anda tambahkan sendiri tidak diperiksa hak ciptanya: pakai hanya lagu yang bebas lisensi atau sudah ada izinnya, karena TikTok/Instagram/YouTube bisa membisukan atau menurunkan video.",
            "Ticked = in the rotation. Built-in music is CC0 (free to use, also commercially). Music you add yourself is not checked for copyright: only use tracks that are royalty-free or that you have permission for, because TikTok/Instagram/YouTube can mute or remove the video.")}</div>
        </div>
        <div className="ctl">
          <button className="btn sm" disabled={busy} onClick={pick}>{busy ? t("Membuka...", "Opening...") : t("Tambah musik...", "Add music...")}</button>
          <button className="btn sm" onClick={() => setSearching(true)}>{t("Cari di internet...", "Find online...")}</button>
        </div>
        {searching ? <MusicSearch onClose={() => setSearching(false)} onAdded={(r) => setData(r)} /> : null}
      </div>
      {error ? <div className="note warn">{error}</div> : null}
      {data && !data.tracks.length ? <p className="muted">{t("Pustaka musik masih kosong.", "The music library is empty.")}</p> : null}
      {data?.tracks.length ? (
        <div className="preset-list">
          {data.tracks.map((x) => (
            <div key={x.id} className="preset">
              <label className="row" style={{ flexWrap: "nowrap", gap: 10, minWidth: 0, alignItems: "flex-start" }}>
                <input type="checkbox" checked={x.in_rotation} onChange={(e) => rotate(x, e.target.checked)} aria-label={t(`${x.name} ikut bergiliran`, `${x.name} in the rotation`)} />
                <div style={{ minWidth: 0 }}>
                  <b>{x.name}</b>
                  <span className="pill" style={{ marginLeft: 8 }}>{x.builtin ? t("bawaan", "built-in") : t("tambahan sendiri", "added by you")}</span>
                  <div className="hint">
                    {[x.duration ? mmss(x.duration) : "", x.mood, x.author, x.license].filter(Boolean).join(" · ")}
                    {x.source ? <> · <a href={x.source} target="_blank" rel="noreferrer">{t("sumber", "source")}</a></> : null}
                  </div>
                </div>
              </label>
              <div className="row" style={{ flexWrap: "nowrap", gap: 6 }}>
                <button className="btn sm ghost" onClick={() => player.toggle(x.id)}>{player.playing === x.id ? t("Berhenti", "Stop") : t("Dengar", "Listen")}</button>
                {x.builtin ? null : <button className="btn sm ghost" onClick={() => remove(x)}>{t("Hapus", "Delete")}</button>}
              </div>
            </div>
          ))}
        </div>
      ) : null}
      {data ? null : <p className="muted">{t("Memuat musik...", "Loading music...")}</p>}
    </>
  );
}
