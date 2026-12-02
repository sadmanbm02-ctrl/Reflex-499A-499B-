# Builds the CSE499A demo PDFs from their HTML sources with Microsoft Edge
# (headless Chromium, so the colours, tables and diagrams print as on screen):
#
#   guide.html     -> CSE499A_Final_Demo_Guide.pdf   (13 pages, everything explained)
#   commands.html  -> CSE499A_Demo_Commands.pdf      (the demo commands, in order)
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File docs\final-demo\build_pdf.ps1
#
# Add -CopyToDownloads to also put copies in your Downloads folder.
param([switch]$CopyToDownloads)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
          "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw 'Microsoft Edge was not found.' }
$profileDir = Join-Path $env:TEMP 'reflex-guide-edge'
$downloads = $null
if ($CopyToDownloads) {
    $downloads = (New-Object -ComObject Shell.Application).Namespace('shell:Downloads').Self.Path
}

$docs = [ordered]@{ 'guide.html' = 'CSE499A_Final_Demo_Guide.pdf';
                    'commands.html' = 'CSE499A_Demo_Commands.pdf' }
foreach ($source in $docs.Keys) {
    $html = Join-Path $here $source
    $pdf  = Join-Path $here $docs[$source]
    $url  = ([Uri]$html).AbsoluteUri
    & $edge --headless=new --disable-gpu --no-first-run --no-pdf-header-footer `
            "--user-data-dir=$profileDir" "--print-to-pdf=$pdf" $url | Out-Null
    Start-Sleep -Seconds 1
    if (-not (Test-Path $pdf)) { throw "Edge did not write $pdf" }
    Write-Host "Wrote $pdf ($([math]::Round((Get-Item $pdf).Length / 1KB)) KB)"
    if ($downloads) {
        Copy-Item $pdf (Join-Path $downloads $docs[$source]) -Force
        Write-Host "  copied to $downloads"
    }
}
