"""Τρέχει το GrandwayBatchReport.exe που έφτιαξε το PyInstaller με --selftest (για το CI).

    python tools/run_selftest.py [exe] [φάκελος αποτελεσμάτων]
"""
import subprocess
import sys
from pathlib import Path

exe = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/GrandwayBatchReport/GrandwayBatchReport.exe")
out = Path(sys.argv[2] if len(sys.argv) > 2 else "build/selftest").resolve()
rc = subprocess.run([str(exe), "--selftest", str(out)], timeout=300).returncode
log = out / "selftest.log"
print(log.read_text(encoding="utf-8") if log.exists() else "χωρίς log")
pdfs = list(out.glob("*.pdf"))
print("PDF:", [p.name for p in pdfs])
sys.exit(rc or (0 if pdfs else 1))
