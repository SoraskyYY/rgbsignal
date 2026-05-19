$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "[1/4] Clean build folders"
if (Test-Path build) { Remove-Item -Recurse -Force build }
if (Test-Path dist) { Remove-Item -Recurse -Force dist }

Write-Host "[2/4] Install dependencies"
py -m pip install -U pip
py -m pip install -r requirements.txt
py -m pip install -r requirements-build.txt

Write-Host "[3/4] Build with PyInstaller"
py -m PyInstaller --noconfirm --clean packaging/rgb_signal.spec

Write-Host "[4/4] Pack release files"
New-Item -ItemType Directory -Path dist\release -Force | Out-Null
Copy-Item -Recurse dist\RGBSignalViz dist\release\RGBSignalViz
Copy-Item README.md dist\release\README.md
Copy-Item config.json.example dist\release\config.json

Write-Host "Build completed: dist\\release"
