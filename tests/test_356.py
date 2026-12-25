"""3.5.6: η σελίδα έχει πάντα τη διάταξη του οργάνου (ρυθμίσεις και από κάτω αρχή / τέλος)."""
import pytest

from otdr_report import overrides
from otdr_report.matching import Project, find_sor_files
from otdr_report.pdf_report import ReportBuilder, event_count
from otdr_report.settings import ReportSettings, prepare
from otdr_report.sor import parse_sor
from otdr_report.synthetic import build_sor

NAME = "ΚΩΝΣΤΑΝΤΙΝΟΥ ΠΑΠΑΔΗΜΗΤΡΙΟΥ 13, ΜΑΡΚΟΠΟΥΛΟ"


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = overrides.OverrideStore(tmp_path / "ov.json")
    monkeypatch.setattr(overrides, "STORE", s)
    return s


@pytest.mark.parametrize("n_events", [3, 5, 6, 8])
@pytest.mark.parametrize("sig", [True, False])
def test_live_keeps_instrument_layout(store, tmp_path, n_events, sig):
    d = tmp_path / "in"
    d.mkdir()
    ev = [(0.03 + 0.05 * k, 9.8 if k in (1, 3) else 0.3, -48.0 if k % 2 == 0 else 0) for k in range(n_events - 2)]
    (d / f"{NAME}_1625.sor").write_bytes(build_sor(1625, 3.1, ev, seed=3, launch_m=100))
    p = Project(live=True)
    p.load(find_sor_files(d))
    c = p.sorted_cables()[0]
    f = c.sorted_fibers()[0]
    s = ReportSettings(signatures=sig, summary_page=False, company="Εταιρεία", company_info="Οδός 1\nΑθήνα")
    sors = {w: prepare(parse_sor(m.path), s) for w, m in f.measurements.items()}
    x = sors[1625]
    events = [e for e in x.events if e.role == "event"]
    for k in (1, 3):
        if k < len(events):
            overrides.toggle_event([x], events[k].distance_km, "splitter:8")
    sors = {w: prepare(parse_sor(m.path), s) for w, m in f.measurements.items()}
    assert event_count(sors[1625]) <= 8
    b = ReportBuilder(s)
    assert b.build(tmp_path / "x.pdf", [(c, [f], {f.key: sors})])
    assert b.last_level < 2                         # ρυθμίσεις και από κάτω αρχή / τέλος, όπως στο όργανο
