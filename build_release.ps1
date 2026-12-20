$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

python tools\make_icon.py | Out-Null
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyi xiahei.spec

Copy-Item -Path "packaging\*.txt" -Destination "dist\XiaoHei\" -Force

$zip = "dist\XiaoHei-Windows-x64.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -LiteralPath "dist\XiaoHei" -DestinationPath $zip -CompressionLevel Optimal

Write-Host "BUILD_OK $zip"
