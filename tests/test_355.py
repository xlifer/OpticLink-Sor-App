"""3.5.5: ένα PDF ανά μέτρηση."""
from otdr_report.matching import Project, find_sor_files
from otdr_report.pdf_report import default_pdf_name, existing_pdf_conflicts, generate_reports
from otdr_report.settings import ReportSettings
from otdr_report.synthetic import make_cable


def _proj(tmp_path):
    make_cable(tmp_path / "in", "A_SCP1", 3)
    make_cable(tmp_path / "in", "B_SCP2", 2)
    p = Project()
    p.load(find_sor_files(tmp_path / "in"))
    return p


def test_one_pdf_per_measurement(tmp_path):
    p = _proj(tmp_path)
    parts = [(c, c.sorted_fibers()) for c in p.sorted_cables()]
    s = ReportSettings(one_pdf_per_fiber=True, summary_page=True)
    out = generate_reports(parts, tmp_path / "out", s)
    names = sorted(x.name for x in out)
    assert len(out) == 5 and names == sorted(f"{f.name}.pdf" for _, fs in parts for f in fs)
    assert s.summary_page                                   # οι ρυθμίσεις του χρήστη δεν αλλάζουν
    # ξανά στον ίδιο φάκελο: 5 συγκρούσεις, ποτέ σιωπηλή αντικατάσταση
    assert len(existing_pdf_conflicts(parts, tmp_path / "out", s)) == 5
    again = generate_reports(parts, tmp_path / "out", s)
    assert all(x.name.endswith(" (2).pdf") for x in again)


def test_default_name_per_measurement(tmp_path):
    p = _proj(tmp_path)
    c = p.sorted_cables()[0]
    f = c.sorted_fibers()[0]
    assert default_pdf_name([(c, [f])], True, True) == f.name               # μία μέτρηση: όνομα της μέτρησης
    assert default_pdf_name([(c, c.sorted_fibers())], True, True) is None   # πολλές: αυτόματα ονόματα
    assert ReportSettings.from_json(ReportSettings(one_pdf_per_fiber=True).to_json()).one_pdf_per_fiber


def test_export_dialog_per_measurement(qapp_or_skip, tmp_path):
    from otdr_report import app as appmod
    p = _proj(tmp_path)
    dlg = appmod.ExportDialog(p, ReportSettings(), str(tmp_path), [])
    assert dlg.per_cable.isChecked() and dlg.summary.isEnabled()
    dlg.per_fiber.setChecked(True)
    assert not dlg.per_cable.isChecked() and not dlg.summary.isEnabled() and not dlg.name.isEnabled()
    dlg.all_in_one.setChecked(True)
    assert dlg.single.isChecked() and not dlg.per_fiber.isEnabled() and dlg.name.isEnabled()
    import shiboken6
    shiboken6.delete(dlg)
