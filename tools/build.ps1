# Run from a Windows build environment with PyInstaller installed.
$ErrorActionPreference = "Stop"
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python -m unittest discover -s tests -t .
    if ($LASTEXITCODE) { throw "Tests failed" }
    if (-not (Test-Path build)) { New-Item -ItemType Directory -Path build | Out-Null }
    python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx `
        --name DebloatKit --paths . --collect-data debloat --specpath build tools/launcher.py
    if ($LASTEXITCODE) { throw "Packaging failed" }
    $exe = (Resolve-Path "dist/DebloatKit.exe").Path
    $check = Start-Process -FilePath $exe -ArgumentList "--self-test" -PassThru `
        -WindowStyle Hidden -WorkingDirectory $env:TEMP
    if (-not $check.WaitForExit(60000) -or $check.ExitCode -ne 0) {
        throw "Frozen application self-test failed"
    }
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash.ToLowerInvariant()
    "$digest  DebloatKit.exe" | Set-Content -LiteralPath "$exe.sha256" -Encoding ascii
    Write-Output "$exe verified ($digest)"
} finally {
    Pop-Location
}
