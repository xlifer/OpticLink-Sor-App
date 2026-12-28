<#
.SYNOPSIS
  Τοπικό build του Portable (ένα GrandwayBatchReport.exe) σε Windows, χωρίς GitHub Actions.

.DESCRIPTION
  * Μόνιμο περιβάλλον Python στο .venv-build (δημιουργείται μία φορά).
  * Τα dependencies εγκαθίστανται ξανά ΜΟΝΟ όταν αλλάξουν τα requirements*.txt ή η έκδοση της Python
    (αποτύπωμα SHA-256 στο .venv-build\requirements.sha256).
  * Incremental: το PyInstaller κρατά το cache του στο build\portable· δεν γίνεται --clean, εκτός αν
    ζητηθεί (-Clean) ή αλλάξουν τα dependencies (τότε είναι τεχνικά απαραίτητο).
  * Έλεγχοι ποιότητας: pytest (όπως στο CI) και --selftest του exe που βγήκε.
  * Αποτέλεσμα: dist-local\GrandwayBatchReport-<έκδοση>.zip (η διαδρομή τυπώνεται στο τέλος).

  Το GitHub μένει για version control και τα επίσημα releases (Setup.exe, έλεγχος αναβάθμισης).

.EXAMPLE
  .\build.ps1              # tests + incremental build + selftest + zip
  .\build.ps1 -SkipTests   # γρηγορότερα, χωρίς pytest (ο selftest του exe τρέχει πάντα)
  .\build.ps1 -Clean       # καθαρό build (σβήνει το cache του PyInstaller)
#>
[CmdletBinding()]
param(
    [switch]$SkipTests,
    [switch]$Clean,
    [string]$Python = ""
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$sw = [Diagnostics.Stopwatch]::StartNew()

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Run([string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "Απέτυχε ($LASTEXITCODE): $exe $($arguments -join ' ')" }
}

# ---------- 1. Python (3.12 όπως στο CI· αλλιώς ό,τι 3.x υπάρχει)
$venv = Join-Path $PSScriptRoot ".venv-build"
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    Step "Δημιουργία μόνιμου περιβάλλοντος $venv"
    if (-not $Python) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            & py -3.12 -c "import sys" 2>$null
            $Python = if ($LASTEXITCODE -eq 0) { "py -3.12" } else { "py -3" }
        } elseif (Get-Command python -ErrorAction SilentlyContinue) {
            $Python = "python"
        } else {
            throw "Δεν βρέθηκε Python. Εγκατάστησε Python 3.12 από python.org (με το «py launcher»)."
        }
    }
    $parts = $Python -split " "
    Run $parts[0] (@($parts | Select-Object -Skip 1) + @("-m", "venv", $venv))
}

# ---------- 2. Dependencies: μόνο όταν αλλάξουν
$reqFiles = @("requirements.txt", "requirements-dev.txt")
$pyVer = (& $py -c "import sys; print(sys.version)").Trim()
$text = $pyVer + "`n" + (($reqFiles | ForEach-Object { Get-Content -Raw -LiteralPath $_ }) -join "`n")
$sha = [Security.Cryptography.SHA256]::Create()
$hash = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text))) -replace "-", ""
$stamp = Join-Path $venv "requirements.sha256"
$old = if (Test-Path $stamp) { (Get-Content -Raw $stamp).Trim() } else { "" }
if ($old -ne $hash) {
    Step "Εγκατάσταση dependencies (άλλαξαν τα requirements ή πρώτη φορά)"
    Run $py @("-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip")
    Run $py @("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", "requirements-dev.txt")
    Set-Content -LiteralPath $stamp -Value $hash -Encoding ascii
    if ($old) { $Clean = $true }        # νέες βιβλιοθήκες: το παλιό cache του PyInstaller δεν ισχύει
} else {
    Write-Host "Dependencies: χωρίς αλλαγή (δεν ξαναεγκαθίστανται)." -ForegroundColor DarkGray
}

$version = (& $py -c "import otdr_report; print(otdr_report.__version__)").Trim()
Write-Host "Έκδοση: $version"

# ---------- 3. Έλεγχοι ποιότητας (ίδιοι με το CI)
if (-not $SkipTests) {
    Step "Tests (pytest)"
    $env:QT_QPA_PLATFORM = "offscreen"
    Run $py @("-m", "pytest", "-q", "-o", "faulthandler_timeout=120")
    Remove-Item Env:QT_QPA_PLATFORM
}

# ---------- 4. PyInstaller (incremental)
$work = "build\portable"
$dist = "dist-portable"
if ($Clean -and (Test-Path $work)) {
    Step "Καθαρό build: διαγραφή cache $work"
    Remove-Item -Recurse -Force $work
}
Step "PyInstaller (portable, ένα exe)"
$pyiArgs = @("-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
             "--distpath", $dist, "--workpath", $work, "GrandwayBatchReport-portable.spec")
if ($Clean) { $pyiArgs += "--clean" }
Run $py $pyiArgs
$exe = Join-Path $PSScriptRoot "$dist\GrandwayBatchReport.exe"

# ---------- 5. Selftest του exe (parse + PDF με τις «παγωμένες» βιβλιοθήκες)
Step "Selftest του portable exe"
Run $py @("tools\run_selftest.py", $exe, "build\selftest-portable")

# ---------- 6. Versioned ZIP
$outDir = Join-Path $PSScriptRoot "dist-local"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$zip = Join-Path $outDir "GrandwayBatchReport-$version.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -LiteralPath $exe -DestinationPath $zip -CompressionLevel Optimal

$sw.Stop()
Write-Host ("`nΈτοιμο σε {0:mm\:ss}." -f $sw.Elapsed) -ForegroundColor Green
Write-Host "Portable ZIP: $zip" -ForegroundColor Green
