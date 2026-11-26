$ErrorActionPreference = "Stop"
$url = "https://github.com/GingerBrains/object-detection/raw/refs/heads/main/best.pt"
$out = Join-Path $PSScriptRoot "best.pt"
Write-Host "Downloading third-party YOLOv8 weapon-detection checkpoint..."
Invoke-WebRequest -Uri $url -OutFile $out
Write-Host "Saved model to: $out"
Write-Host "Review the upstream repository license and test the model before relying on its detections."
