"""3.5.3: «Τέλος ίνας (End)» στο τελευταίο συμβάν, όταν το όργανο το έγραψε σαν κόλληση."""
import pytest

from otdr_report import overrides
from otdr_report.linkmap import node_kind
from otdr_report.settings import ReportSettings, Thresholds, evaluate, event_ok, prepare
from otdr_report.sor import parse_sor_bytes
from otdr_report.synthetic import build_sor


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = overrides.OverrideStore(tmp_path / "ov.json")
    monkeypatch.setattr(overrides, "STORE", s)
    return s


def _no_end(wl=1310, loss=0.9, seed=1):
    """Μέτρηση χωρίς συμβάν τέλους: το τελευταίο συμβάν (0.4 km) φαίνεται σαν κόλληση με μεγάλη απώλεια."""
    s = parse_sor_bytes(build_sor(wl, 0.5, [(0.2, 0.1, 0), (0.4, loss, 0)], seed=seed))
    assert s.events[-1].is_end
    s.events.pop()
    return prepare(s, ReportSettings())


def test_last_event_as_end(store):
    s = _no_end()
    last = s.events[-1]
    th = Thresholds()
    assert last.role == "event" and event_ok(last, th) is False and evaluate(s, th) is False
    before = last.cumulative_loss
    assert overrides.toggle_event([s], last.distance_km, "end") == 1
    prepare(s, ReportSettings())
    assert last.override == "end" and last.role == "end" and last.type_name == "Τέλος"
    assert node_kind(last) == "end"
    assert last.cumulative_loss == pytest.approx(before - last.splice_loss)     # το (E) δεν μετράει απώλεια
    assert event_ok(last, th) is None and evaluate(s, th) is True
    # επαναφορά όπως το όργανο
    overrides.toggle_event([s], last.distance_km, None)
    prepare(s, ReportSettings())
    assert last.override is None and last.role == "event"
    assert last.cumulative_loss == pytest.approx(before) and evaluate(s, th) is False


def test_end_only_on_last_event_and_both_wavelengths(store):
    a, b = _no_end(1310, seed=1), _no_end(1550, seed=2)
    mid = a.events[-2]
    assert overrides.toggle_event([a, b], mid.distance_km, "end") == 0           # όχι σε ενδιάμεσο συμβάν
    assert overrides.toggle_event([a, b], a.events[-1].distance_km, "end") == 2  # και στο 1310 και στο 1550
    for s in (a, b):
        prepare(s, ReportSettings())
        assert s.events[-1].role == "end" and s.events[-2].role == "event"
    # αποθηκευμένο «end» για ενδιάμεσο συμβάν (π.χ. παλιό αρχείο) αγνοείται
    store.set(a.digest, mid.distance_km, "end")
    prepare(a, ReportSettings())
    assert mid.override is None and mid.role == "event"
    # από τέλος σε connector: ξαναγίνεται συμβάν
    overrides.toggle_event([a], a.events[-1].distance_km, "connector")
    prepare(a, ReportSettings())
    assert a.events[-1].role == "event" and a.events[-1].override == "connector"


def test_end_in_menu_and_pdf(store, qapp_or_skip, tmp_path):
    from otdr_report.linkmap_widget import LinkMapWidget
    s = _no_end()
    w = LinkMapWidget()
    w.set_measurement(s, Thresholds())
    labels = lambda e: [a.text() for a in w.build_menu(e).actions()]      # noqa: E731
    assert "Τέλος ίνας (End)" in labels(s.events[-1])
    assert "Τέλος ίνας (End)" not in labels(s.events[-2])
    overrides.toggle_event([s], s.events[-1].distance_km, "end")
    prepare(s, ReportSettings())
    acts = {a.text(): a for a in w.build_menu(s.events[-1]).actions()}
    assert acts["Τέλος ίνας (End)"].isChecked() and not acts["Κόλληση (μη ανακλαστικό)"].isChecked()
    assert any(t.startswith("Επαναφορά") for t in acts)
    w.deleteLater()
