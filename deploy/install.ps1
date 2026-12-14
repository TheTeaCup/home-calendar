param(
    [string]$Pi = "calendar.local",
    [ipaddress]$Weather,
    [ipaddress]$Aircraft
)
$ErrorActionPreference = "Stop"
if ($Pi -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]*$') { throw "Invalid Pi host" }
$remote = "root@$Pi"
$id = [guid]::NewGuid().ToString("N")
$archive = Join-Path ([IO.Path]::GetTempPath()) "calendar-$id.tar.gz"
$folder = "/root/.home-calendar-install"
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $files = @("app.py","board.py","ecowitt.py","flights.py","requirements.txt",
        "templates/home.html","static/style.css","static/dashboard.js",
        "deploy/install.sh","deploy/home-calendar.service","deploy/gunicorn.conf.py")
    tar.exe -czf $archive @files
    if ($LASTEXITCODE) { throw "Could not package calendar" }
    scp.exe $archive "${remote}:$folder.tar.gz"
    if ($LASTEXITCODE) { throw "Upload failed" }
    $cmd = "set -e; mkdir -p -m 700 $folder; tar -xzf $folder.tar.gz -C $folder; cd $folder; sed -i 's/\r$//' deploy/install.sh; ECOWITT_IP='$Weather' ADSB_IP='$Aircraft' bash deploy/install.sh"
    ssh.exe -t $remote $cmd
    if ($LASTEXITCODE) { throw "Installation failed. Files retained at $folder on the Pi." }
} finally {
    Pop-Location
    if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
}
