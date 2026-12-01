# Builds CSE499A_Final_Demo_Guide.pdf from guide.html with Microsoft Edge
# (headless Chromium, so the colours, tables and diagrams print as on screen).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File docs\final-demo\build_pdf.ps1
#
# Add -CopyToDownloads to also put a copy in your Downloads folder.
param([switch]$CopyToDownloads)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$html = Join-Path $here 'guide.html'
$pdf  = Join-Path $here 'CSE499A_Final_Demo_Guide.pdf'
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw 'Microsoft Edge was not found.' }

$profileDir = Join-Path $env:TEMP 'reflex-guide-edge'
$url = ([Uri]$html).AbsoluteUri
& $edge --headless=new --disable-gpu --no-first-run --no-pdf-header-footer `
        "--user-data-dir=$profileDir" "--print-to-pdf=$pdf" $url | Out-Null
Start-Sleep -Seconds 1
if (-not (Test-Path $pdf)) { throw 'Edge did not write the PDF.' }
Write-Host "Wrote $pdf ($([math]::Round((Get-Item $pdf).Length / 1KB)) KB)"

if ($CopyToDownloads) {
    $downloads = (New-Object -ComObject Shell.Application).Namespace('shell:Downloads').Self.Path
    Copy-Item $pdf (Join-Path $downloads 'CSE499A_Final_Demo_Guide.pdf') -Force
    Write-Host "Copied to $downloads"
}
