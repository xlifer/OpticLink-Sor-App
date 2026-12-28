"""3.6.2: ο φάκελος που ανοίγει γίνεται αυτόματα ο φάκελος των PDF (ρύθμιση, απενεργοποιείται)."""
import time

from otdr_report.settings import ReportSettings
from otdr_report.synthetic import build_sor


def _folder(path, n):
    path.mkdir(parents=True)
    for i in range(1, n + 1):
        for wl in (1310, 1550):
            (path / f"AB1.R01_SCP3_{wl}_{i:04d}.sor").write_bytes(build_sor(wl, 0.2, [], seed=i * 10 + wl))
    return path


def _open(qapp, monkeypatch, folder, settings):
    from otdr_report import app as appmod
    saved = {}
    monkeypatch.setattr(appmod.QSettings, "value", lambda self, key, default=None, type=None: default)
    monkeypatch.setattr(appmod.QSettings, "setValue", lambda self, key, value: saved.__setitem__(key, value))
    w = appmod.MainWindow()
    w.settings = settings
    w.load_paths([folder])
    t = time.time()
    while w.project.file_count < 2 * len(list(folder.glob("*_1310_*"))) and time.time() - t < 30:
        qapp.processEvents()
    for _ in range(20):
        qapp.processEvents()
    w.close()
    return saved.get("outDir")


def test_defaults():
    s = ReportSettings()
    assert s.auto_out_dir
    assert not ReportSettings.from_json(ReportSettings(auto_out_dir=False).to_json()).auto_out_dir


def test_opened_folder_becomes_pdf_folder(qapp_or_skip, tmp_path, monkeypatch):
    d = _folder(tmp_path / "SCP3", 3)                          # χωρίς όριο: όσες μετρήσεις κι αν έχει
    assert _open(qapp_or_skip, monkeypatch, d, ReportSettings()) == str(d)


def test_disabled_or_empty_keeps_pdf_folder(qapp_or_skip, tmp_path, monkeypatch):
    d = _folder(tmp_path / "d", 3)
    assert _open(qapp_or_skip, monkeypatch, d, ReportSettings(auto_out_dir=False)) is None
    (tmp_path / "empty").mkdir()
    assert _open(qapp_or_skip, monkeypatch, tmp_path / "empty", ReportSettings()) is None
