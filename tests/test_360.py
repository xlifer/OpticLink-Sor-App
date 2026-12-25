"""3.6.0: «Αντιστοίχιση SOR» με το Connectivity Report και ένδειξη MODIFIED / SIMULATED."""
import os
from pathlib import Path

import openpyxl
import pdfplumber
import pytest

from otdr_report import connectivity, fiber_info
from otdr_report.matching import Project, find_sor_files
from otdr_report.pdf_report import fiber_verdict, generate_reports
from otdr_report.settings import ReportSettings
from otdr_report.sor import parse_sor_bytes
from otdr_report.synthetic import build_sor

CAB = "TEST1.R01_SCP7"
SIM = "MODIFIED / SIMULATED - NOT AN ORIGINAL MEASUREMENT | SIMULATED | SOR Editor"


@pytest.fixture(autouse=True)
def fresh_store():
    old = fiber_info.STORE
    fiber_info.use_store(fiber_info.InfoStore())
    yield
    fiber_info.use_store(old)


def _cabinet(folder: Path, n: int, simulated=frozenset()) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(1, n + 1):
        for wl in (1310, 1550):
            data = build_sor(wl, 0.3, [(0.1, 0.1, 0)], seed=i * 10 + wl, loc_a="", loc_b="",
                             comment=SIM if (i, wl) in simulated else "")
            (folder / f"{CAB}_DIS_{wl}_{i:04d}.sor").write_bytes(data)
    return folder


def _xlsx(path: Path, cabinet: str = CAB) -> Path:
    """Σαν το Connectivity Report: η θύρα 3 πάει στην ίνα #157, η θύρα 6 δεν έχει μέτρηση."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Connectivity Report"])
    ws.append([f"Cabinet: {cabinet}"])
    ws.append(["Construction: TEST"])
    ws.append([])
    ws.append(["From", None, None, None, "To", None, None, None, "To", None, "To"])
    fibers = [(1, "A", 1), (2, "A", 2), (3, "A", 157), (4, "A", 3), (5, "B", 1), (6, "B", 2)]
    colors = ["[BL] [BL]", "[BL] [OR]", "[OR/BK] [BL]", "[BL] [GN]", "[BL] [BL]", "[BL] [OR]"]
    for (port, c, fib), col in zip(fibers, colors):
        ws.append([f"{cabinet}_PP", f"[back:{port}]", None, "->", f"[front:{port}]", f"Tr{1 + port // 4}-b{1 + port // 4}",
                   f"[back:{port}]", "->", col, f"#{fib}", f"{cabinet}<->SDP_{c}.1" if c == "A" else f"\n{cabinet}<->SDP_{c}.1"])
    # feeder / splitter: δεν αφορούν τις μετρήσεις DIS
    ws.append([f"X<->{cabinet}", "#1", "[BL] [BL]", "->", "[front:1]", "Tr23-g1", "[back:1]", "->", None,
               "[front:1]", f"{cabinet}_SP01", "[back:1]"])
    ws.append([None] * 11 + ["[back:2]"])
    wb.save(path)
    return path


def _load(folder):
    p = Project()
    p.load(find_sor_files(folder))
    return p.sorted_cables()[0]


# ---------- MODIFIED / SIMULATED
def test_not_original_detected_from_file_text():
    s = parse_sor_bytes(build_sor(1310, 0.3, [(0.1, 0.1, 0)], comment=SIM))
    assert s.not_original and "NOT AN ORIGINAL" in s.not_original
    for ok in ("", "route via manhole 3", "UNMODIFIED cable"):
        assert parse_sor_bytes(build_sor(1310, 0.3, [(0.1, 0.1, 0)], comment=ok)).not_original is None


def test_not_original_never_pass_and_left_out_of_pdf(tmp_path):
    cable = _load(_cabinet(tmp_path / "d", 2, simulated={(1, 1550)}))
    th = ReportSettings().thresholds
    f1, f2 = cable.sorted_fibers()
    assert fiber_verdict(f1, cable.required_for(f1), th) == "modified"
    assert fiber_verdict(f2, cable.required_for(f2), th) is True
    out = generate_reports([(cable, cable.sorted_fibers())], tmp_path / "o",
                           ReportSettings(summary_page=True), overwrite=True)
    assert [n for _c, n in out.not_original] == [f1.display]
    with pdfplumber.open(out[0]) as d:
        text = "\n".join(p.extract_text() for p in d.pages)
    assert "_0001" not in text and "_0002" in text


# ---------- Connectivity Report
def test_parse_connectivity(tmp_path):
    conn = connectivity.read_xlsx(_xlsx(tmp_path / "c.xlsx"))
    assert conn.cabinet == CAB and conn.patch_panel == f"{CAB}_PP"
    assert sorted(conn.ports) == [1, 2, 3, 4, 5, 6]               # feeder / splitter αγνοούνται
    p3 = conn.ports[3]
    assert (p3.fiber, p3.color, p3.cable, p3.far_end) == (157, "[OR/BK] [BL]", f"{CAB}<->SDP_A.1", "SDP_A.1")
    assert conn.ports[5].cable == f"{CAB}<->SDP_B.1"               # χωρίς το \n του Excel
    assert conn.cables() == [f"{CAB}<->SDP_A.1", f"{CAB}<->SDP_B.1"]
    v = connectivity.values_for(conn, p3)
    assert v == {"start_location": "PP: 03", "end_location": "SDP_A.1", "cable_id": "SDP_A.1",
                 "fiber_id": "#157", "group": f"{CAB}<->SDP_A.1"}


def test_bad_excel_is_rejected(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.append(["κάτι άλλο"])
    wb.save(tmp_path / "x.xlsx")
    with pytest.raises(connectivity.ConnectivityError):
        connectivity.read_xlsx(tmp_path / "x.xlsx")
    assert connectivity.same_cabinet(CAB, CAB)
    assert not connectivity.same_cabinet("OTHER1.R01_SCP9", CAB)


def test_match_apply_and_pdf_per_excel_cable(tmp_path):
    cable = _load(_cabinet(tmp_path / "d", 5))         # θύρα 6 χωρίς μέτρηση
    conn = connectivity.read_xlsx(_xlsx(tmp_path / "c.xlsx"))
    r = connectivity.match(conn, cable)
    assert [f.number for f, _ in r.matched] == [1, 2, 3, 4, 5]
    assert [p.port for p in r.no_sor] == [6] and not r.no_port and not r.ambiguous
    for f, port in r.matched:
        fiber_info.set_info([m.sor for m in f.measurements.values()], connectivity.values_for(conn, port))
    f3 = cable.sorted_fibers()[2]
    assert fiber_info.info_of([m.sor for m in f3.measurements.values()])["fiber_id"] == "#157"
    out = generate_reports([(cable, cable.sorted_fibers())], tmp_path / "o",
                           ReportSettings(one_pdf_per_cable=True, summary_page=True), overwrite=True)
    names = sorted(p.name for p in out)
    assert len(names) == 2 and "SDP_A.1" in names[0] and "SDP_B.1" in names[1]
    with pdfplumber.open(next(p for p in out if "SDP_A.1" in p.name)) as d:
        text = "\n".join(p.extract_text() for p in d.pages)
    assert "#157" in text and "PP: 03" in text and "Color" not in text and "[OR/BK]" not in text
    assert "_0005" not in text                         # η 5 είναι στο SDP_B.1


def test_without_matching_layout_has_no_color_row(tmp_path):
    cable = _load(_cabinet(tmp_path / "d", 1))
    out = generate_reports([(cable, cable.sorted_fibers())], tmp_path / "o", ReportSettings(), overwrite=True)
    with pdfplumber.open(out[0]) as d:
        assert "Color" not in d.pages[0].extract_text()


# ---------- εφαρμογή
def test_gui_matching(qapp_or_skip, tmp_path, monkeypatch):
    from otdr_report import app as appmod
    monkeypatch.setattr(appmod.QSettings, "value", lambda self, key, default=None, type=None: default)
    monkeypatch.setattr(appmod.QSettings, "setValue", lambda self, key, value: None)
    shown = []
    monkeypatch.setattr(appmod.ConnectivityDialog, "exec", lambda self: shown.append(self) or 1)
    warnings = []
    monkeypatch.setattr(appmod.QMessageBox, "warning", lambda *a, **k: warnings.append(a[2]))
    monkeypatch.setattr(appmod.QMessageBox, "information", lambda *a, **k: warnings.append(a[2]))
    _cabinet(tmp_path / "d", 5, simulated={(2, 1310)})
    w = appmod.MainWindow()
    w.show()
    w.load_paths([tmp_path / "d"])
    import time
    t = time.time()
    while (w.project.file_count < 10 or w.current_cable is None) and time.time() - t < 20:
        qapp_or_skip.processEvents()
    assert w.current_cable is not None
    w.match_connectivity(str(_xlsx(tmp_path / "other.xlsx", cabinet="OTHER1.R01_SCP9")))
    assert warnings and "OTHER1.R01_SCP9" in warnings[0] and not shown          # λάθος καμπίνα: καμία αλλαγή
    w.match_connectivity(str(_xlsx(tmp_path / "c.xlsx")))
    assert len(shown) == 1
    f3 = w.current_cable.sorted_fibers()[2]
    assert fiber_info.info_of([m.sor for m in f3.measurements.values()])["fiber_id"] == "#157"
    col = 2 + 4 * len(w.current_cable.wavelengths)               # στήλη Start Location
    assert w.table.horizontalHeaderItem(col).text() == "Start Location"
    assert w.table.item(2, col).text() == "PP: 03"
    assert "Color" not in [w.table.horizontalHeaderItem(i).text() for i in range(w.table.columnCount())]
    assert w.table.item(1, 1).text() == "NOT ORIGINAL"
    w.close()
