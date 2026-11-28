"""3.5.4: live PDF – στις ρυθμίσεις μόνο ρυθμίσεις, μήκος/απώλεια/ORL στη «Σύνοψη» (Overview)."""
import pytest

from otdr_report import overrides
from otdr_report.matching import Project, find_sor_files
from otdr_report.pdf_report import generate_reports
from otdr_report.settings import ReportSettings
from otdr_report.synthetic import build_sor


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = overrides.OverrideStore(tmp_path / "ov.json")
    monkeypatch.setattr(overrides, "STORE", s)
    return s


def _pdf_text(tmp_path, wl, events):
    pypdf = pytest.importorskip("pypdf")
    d = tmp_path / "in"
    d.mkdir()
    for w in ((wl,) if wl > 1600 else (1310, 1550)):           # 1310 μαζί με 1550 (πλήρης μέτρηση)
        (d / f"PON1_{w}_0001.sor").write_bytes(build_sor(w, 2.0, events, seed=1, cable="PON1", fiber="0001"))
    p = Project(live=wl > 1600)
    p.load(find_sor_files(d))
    c = p.sorted_cables()[0]
    f = c.sorted_fibers()[0]
    if wl > 1600:
        sor = next(iter(f.measurements.values())).sor
        ev = [e for e in sor.events if e.role == "event"]
        overrides.toggle_event([sor], ev[0].distance_km, "splitter:16")
        overrides.toggle_event([sor], ev[1].distance_km, "splitter:4")
    out = generate_reports([(c, [f])], tmp_path / "out", ReportSettings(summary_page=False))
    return " ".join(pg.extract_text() for pg in pypdf.PdfReader(out[0]).pages)


def test_live_config_and_overview(store, tmp_path):
    txt = _pdf_text(tmp_path, 1625, [(0.5, 13.0, 0), (1.2, 7.0, 0)])
    for needle in ("Configuration of Test", "Refraction", "Scattering Coefficient (dB)", "First splitter", "1:16",
                   "Second splitter", "1:4", "Overview", "Total Length (m)", "Cumulation Loss (dB)", "2000.0"):
        assert needle in txt, needle
    assert "PW (ns)" not in txt and "Distance (km)" not in txt                 # όχι στις live ρυθμίσεις
    assert txt.index("Measurement") < txt.index("Overview") < txt.index("Link map")


def test_normal_config_unchanged(store, tmp_path):
    txt = _pdf_text(tmp_path, 1310, [(0.5, 0.1, 0)])
    assert "PW (ns)" in txt and "Distance (km)" in txt and "Overview" not in txt
