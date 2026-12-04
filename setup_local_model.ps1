$ErrorActionPreference = "Stop"
$Model = "qwen3.5:4b"

$Ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $Ollama) {
    Write-Host "Ollama is required for Cleo's local conversation feature. It is free and runs models on this computer."
    Write-Host "Opening the official Windows download page. Install Ollama, then run this script again."
    Start-Process "https://ollama.com/download/windows"
    exit 1
}

Write-Host "Downloading $Model for Cleo. The model is about 2.5 GB. This may take a while."
& $Ollama.Source pull $Model
if ($LASTEXITCODE -ne 0) {
    throw "Ollama could not download $Model. Check your connection and try again."
}

Write-Host "Cleo's local conversation model is ready. Cleo sends chat requests only to Ollama on this computer."
