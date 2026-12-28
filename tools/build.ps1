# Run from a Windows build environment with PyInstaller installed.
param(
    [string]$Version = ""
)
$ErrorActionPreference = "Stop"
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python -m unittest discover -s tests -t .
    if ($LASTEXITCODE) { throw "Tests failed" }
    if (-not $Version) {
        $Version = "v" + (python -c "import debloat; print(debloat.__version__)").Trim()
        if ($LASTEXITCODE -or -not $Version) { throw "Could not determine version" }
    }
    if (-not $Version.StartsWith("v")) { $Version = "v$Version" }
    $appName = "DebloatKit-$Version"
    if (-not (Test-Path build)) { New-Item -ItemType Directory -Path build | Out-Null }
    # Absolute path: with --specpath, PyInstaller reads a relative icon path from the build folder.
    $icon = (Resolve-Path "assets/debloat-kit.ico").Path
    python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx `
        --name $appName --icon $icon --paths . --collect-data debloat --specpath build tools/launcher.py
    if ($LASTEXITCODE) { throw "Packaging failed" }
    $exe = (Resolve-Path "dist/$appName.exe").Path
    $check = Start-Process -FilePath $exe -ArgumentList "--self-test" -PassThru `
        -WindowStyle Hidden -WorkingDirectory $env:TEMP
    if (-not $check.WaitForExit(60000) -or $check.ExitCode -ne 0) {
        throw "Frozen application self-test failed"
    }
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash.ToLowerInvariant()
    "$digest  $appName.exe" | Set-Content -LiteralPath "$exe.sha256" -Encoding ascii
    Write-Output "$exe verified ($digest)"
} finally {
    Pop-Location
}
