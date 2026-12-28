"""3.6.3: κάθε φάκελος σε δική του καρτέλα, με δικά του αρχεία και κατάσταση προβολής."""
import time

import pytest

from otdr_report.settings import ReportSettings
from otdr_report.synthetic import make_cable


@pytest.fixture
def win(qapp_or_skip, monkeypatch):
    from otdr_report import app as appmod
    saved = {}
    monkeypatch.setattr(appmod.QSettings, "value", lambda self, key, default=None, type=None: default)
    monkeypatch.setattr(appmod.QSettings, "setValue", lambda self, key, value: saved.__setitem__(key, value))
    w = appmod.MainWindow()
    w.settings = ReportSettings()
    w.resize(1400, 800)
    w.show()
    w.saved = saved
    yield w
    w.close()


def _load(w, qapp, folder, files):
    w.load_paths([folder])
    t = time.time()
    while w.project.file_count < files and time.time() - t < 30:
        qapp.processEvents()
    for _ in range(20):
        qapp.processEvents()


def _bar(w):
    return [w.folder_bar.tabText(i) for i in range(w.folder_bar.count())]


def test_two_folders_switch_reopen_close(win, qapp_or_skip, tmp_path):
    qa = qapp_or_skip
    a = tmp_path / "SCP11"
    b = tmp_path / "SCP12"
    make_cable(a, "AA1.R01_SCP11", 40)        # η 37 είναι FAIL
    make_cable(b, "BB1.R01_SCP12", 5)
    assert win.folder_bar.isHidden()

    _load(win, qa, a, 80)
    assert _bar(win) == ["SCP11"] and win.folder_bar.isVisible()
    assert win.folder_bar.tabToolTip(0) == str(a.resolve())
    assert win.saved["outDir"] == str(a)
    # κατάσταση προβολής στην πρώτη: φίλτρο FAIL και επιλεγμένη η μέτρηση 37
    win._set_filter("fail")
    win.table.selectRow(next(r for r in range(win.table.rowCount()) if not win.table.isRowHidden(r)))
    qa.processEvents()
    assert win._current_fiber().number == 37

    _load(win, qa, b, 10)                          # νέα καρτέλα, ενεργή, η πρώτη μένει
    assert _bar(win) == ["SCP11", "SCP12"] and win.folder_bar.currentIndex() == 1
    assert [c.name for c in win.project.sorted_cables()] == ["BB1.R01_SCP12"]
    assert win._filter == "all" and win.saved["outDir"] == str(b)

    win.folder_bar.setCurrentIndex(0)              # εναλλαγή: τα αρχεία και η προβολή της πρώτης
    qa.processEvents()
    assert [c.name for c in win.project.sorted_cables()] == ["AA1.R01_SCP11"]
    assert win._filter == "fail" and win.filter_buttons["fail"].isChecked()
    assert win._current_fiber().number == 37
    assert win.saved["outDir"] == str(a)          # το PDF πηγαίνει στον φάκελο της ενεργής

    win.folder_bar.setCurrentIndex(1)
    qa.processEvents()
    _load(win, qa, a, 80)                          # ξανά ο ίδιος φάκελος: όχι διπλή καρτέλα
    assert _bar(win) == ["SCP11", "SCP12"] and win.folder_bar.currentIndex() == 0
    assert win.project.file_count == 80

    win.close_folder_tab(0)                        # κλείνει η μία, η άλλη μένει
    qa.processEvents()
    assert _bar(win) == ["SCP12"] and win.folder_bar.currentIndex() == 0
    assert [c.name for c in win.project.sorted_cables()] == ["BB1.R01_SCP12"]

    win.close_folder_tab(0)
    assert win.folder_bar.isHidden() and not win.project.cables


def test_close_inactive_tab_keeps_active(win, qapp_or_skip, tmp_path):
    qa = qapp_or_skip
    make_cable(tmp_path / "A", "AA1.R01_SCP1", 3)
    make_cable(tmp_path / "B", "BB1.R01_SCP2", 3)
    _load(win, qa, tmp_path / "A", 6)
    _load(win, qa, tmp_path / "B", 6)
    win.close_folder_tab(0)
    assert _bar(win) == ["B"] and [c.name for c in win.project.sorted_cables()] == ["BB1.R01_SCP2"]
