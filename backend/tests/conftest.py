"""Bersama untuk semua tes."""
import pytest

from clipper import desktop, notify, updater, usage


@pytest.fixture(autouse=True)
def no_real_notifications(monkeypatch):
    """Tes tidak pernah memunculkan pop-up Windows atau membunyikan apa pun (juga di laptop pengguna).
    Panggilan dicatat di daftar ini supaya tes notifikasi bisa memeriksanya."""
    calls: list[tuple] = []
    monkeypatch.setattr(notify, "show_toast", lambda title, body: calls.append(("popup", title, body)))
    monkeypatch.setattr(notify, "play_sound", lambda ok: calls.append(("sound", ok)))
    return calls


@pytest.fixture(autouse=True)
def no_forced_exit(monkeypatch):
    """`WindowControl.request_exit` menghentikan proses paksa sesudah `EXIT_DEADLINE` (#119): tes tidak
    boleh mematikan pytest. Tes yang memeriksanya memperpendek batas dan mengganti `hard_exit`."""
    monkeypatch.setattr(desktop, "EXIT_DEADLINE", 3600.0)


@pytest.fixture(autouse=True)
def no_network_rate(monkeypatch):
    """Tes tidak pernah mengambil kurs dari internet; kurs palsu bisa diatur lewat fixture ini."""
    answer = {"value": None}
    monkeypatch.setattr(usage, "_fetch_rate", lambda: answer["value"])
    return answer


@pytest.fixture(autouse=True)
def no_network_releases(monkeypatch):
    """Tes tidak pernah memeriksa rilis di GitHub atau mengunduh zip rilis. Isi `["releases"]` dengan daftar
    rilis gaya API GitHub, dan `["zips"]` dengan {tag: jalur zip} untuk tes update."""
    fake = {"releases": None, "zips": {}}

    def fetch(url):
        if fake["releases"] is None:
            raise OSError("tidak ada internet di tes")
        return fake["releases"]

    def download(url, dest, progress=None):
        tag = url.rsplit("/", 1)[-1]
        if tag not in fake["zips"]:
            raise OSError(f"zip {tag} tidak ada di tes")
        dest.write_bytes(fake["zips"][tag].read_bytes())

    monkeypatch.setattr(updater, "_fetch_json", fetch)
    monkeypatch.setattr(updater, "_download", download)
    return fake


@pytest.fixture(autouse=True)
def fake_hardware(monkeypatch):
    """Tes tidak membaca hardware laptop (nvidia-smi, registry). Ubah isi dict ini untuk meniru hardware lain."""
    from clipper import sysbench

    hw = {"cpu": "CPU tes", "gpus": [], "ram_gb": 16}
    monkeypatch.setattr(sysbench, "current_fingerprint", lambda: dict(hw))
    return hw


@pytest.fixture(autouse=True)
def no_real_recycle_bin(monkeypatch):
    """Tes tidak pernah mengisi Recycle Bin pengguna: folder yang "dibuang" dihapus biasa dan dicatat."""
    import shutil

    from clipper import project_remove

    recycled: list = []

    def fake(path):
        recycled.append(path)
        shutil.rmtree(path)

    monkeypatch.setattr(project_remove, "recycle", fake)
    return recycled
