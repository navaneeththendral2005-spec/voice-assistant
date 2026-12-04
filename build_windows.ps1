$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$PythonCommand = Get-Command python -ErrorAction SilentlyContinue

if (Test-Path -LiteralPath $VenvPython) {
    $Python = $VenvPython
} elseif ($PythonCommand) {
    $Python = $PythonCommand.Source
} else {
    throw "Python was not found. Install Python 3.13 and create the project .venv first."
}

$WakeModel = Join-Path $ProjectRoot "models\wake_words\vosk-model-small-en-us-0.15"
if (-not (Test-Path -LiteralPath $WakeModel -PathType Container)) {
    throw "The Vosk wake-word model is missing: $WakeModel"
}

Write-Host "Installing the Windows packaging tool into the selected Python environment..."
& $Python -m pip install -r (Join-Path $ProjectRoot "requirements-build.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Could not install PyInstaller."
}

Write-Host "Building Cleo as a Windows tray application..."
$PyInstallerWork = Join-Path $env:TEMP "cleo-pyinstaller-build"
$PyInstallerDist = Join-Path $env:TEMP "cleo-pyinstaller-dist"
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --workpath $PyInstallerWork `
    --distpath $PyInstallerDist `
    (Join-Path $ProjectRoot "cleo.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller could not build Cleo."
}

$Compiler = Join-Path $ProjectRoot "dist\tools\InnoSetup\ISCC.exe"
if (-not (Test-Path -LiteralPath $Compiler -PathType Leaf)) {
    $Compiler = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
}
if (-not $Compiler) {
    $CommonCompilerPaths = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 7\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 7\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    $Compiler = $CommonCompilerPaths |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
}

if (-not $Compiler) {
    Write-Warning "Cleo's standalone app is ready in dist\Cleo. To create CleoSetup.exe, install the free Inno Setup compiler and run this script again."
    exit 0
}

Write-Host "Creating the user-level Cleo installer..."
Push-Location $ProjectRoot
try {
    $env:CLEO_BUILD_DIR = Join-Path $PyInstallerDist "Cleo"
    & $Compiler "packaging\Cleo.iss"
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup could not create the installer."
    }
} finally {
    Remove-Item Env:CLEO_BUILD_DIR -ErrorAction SilentlyContinue
    Pop-Location
}

Write-Host "Build finished. Find the installer in dist\installer\CleoSetup-1.0.0.exe."
