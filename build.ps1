# Builds dist\MP3-MP4-Downloader-Windows.zip. Needs uv, and ffmpeg.exe + node.exe in bin\.
# Run it again when YouTube changes and downloads start failing: it takes the newest yt-dlp.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($f in 'bin\ffmpeg.exe', 'bin\node.exe') { if (-not (Test-Path $f)) { throw "Missing $f" } }
function Invoke-Step { $exe = $args[0]; $rest = @($args | Select-Object -Skip 1); & $exe @rest; if ($LASTEXITCODE) { throw "$exe failed" } }
if (-not (Test-Path .venv)) { Invoke-Step uv venv --python 3.12 .venv }
Invoke-Step uv pip install -q --python .venv\Scripts\python.exe -U -r requirements.txt
Invoke-Step .venv\Scripts\python.exe test_app.py
Invoke-Step .venv\Scripts\pyinstaller.exe --noconfirm --clean --log-level WARN --windowed --name 'MP3 MP4 Downloader' --icon icon.ico `
    --add-data 'ui.html;.' --add-data 'bin;bin' --collect-all yt_dlp_ejs app.py
$app = 'dist\MP3 MP4 Downloader'
Copy-Item THIRD-PARTY.txt, licenses $app -Recurse -Force
Invoke-Step "$env:SystemRoot\System32\tar.exe" -a -c -f dist\MP3-MP4-Downloader-Windows.zip -C dist 'MP3 MP4 Downloader'
