$ErrorActionPreference = 'Stop'
$simRoot = Join-Path $PSScriptRoot '../tools/rideguard-simulator'
$simPython = Join-Path $simRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $simPython)) {
    throw 'Chưa có venv simulator. Làm bước cài đặt trong tools/rideguard-simulator/README.md.'
}
Push-Location $simRoot
try {
    & $simPython -X utf8 -m rideguard_sim
    if ($LASTEXITCODE -ne 0) { throw "Simulator kết thúc với exit code $LASTEXITCODE." }
} finally { Pop-Location }
