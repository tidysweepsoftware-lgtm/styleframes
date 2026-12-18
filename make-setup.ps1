# Builds the Desktop version: the one-file EXE, the app folder and the setup file (with FFmpeg inside).
#   powershell -ExecutionPolicy Bypass -File make-setup.ps1
# The version comes from styleframes.py.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$version = [regex]::Match((Get-Content styleframes.py -Raw), 'VERSION = "([\d.]+)"').Groups[1].Value
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not (Test-Path "vendor\ffmpeg.exe") -or -not (Test-Path "vendor\FFMPEG-LICENSE.txt")) {
  throw "Put ffmpeg.exe and its licence (as FFMPEG-LICENSE.txt) in the vendor folder first: https://www.gyan.dev/ffmpeg/builds/ (full build)."
}
if (-not $iscc) { throw "Inno Setup 6 was not found." }
function Invoke-Build($folder, $dist, $work) {
  $env:SF_FOLDER = $folder
  # PyInstaller writes its progress to the error stream, which is not an error.
  cmd /c ".venv\Scripts\pyinstaller.exe --noconfirm --distpath $dist --workpath $work StyleFrames.spec > build.log 2>&1"
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed, see build.log" }
}
Invoke-Build "0" "dist-onefile" "build\onefile"
Invoke-Build "1" "dist-setup" "build\setup"
$env:SF_FOLDER = $null
& $iscc /Q "/DVersion=$version" setup\StyleFrames.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed ($LASTEXITCODE)" }
Get-Item "dist-onefile\StyleFrames.exe", "dist-setup\StyleFrames Setup $version.exe" | ForEach-Object { "{0,8:N0} KB  {1}" -f ($_.Length / 1KB), $_.FullName }
