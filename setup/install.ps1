# Sets Trackov up in its own folder. Needs no administrator rights, and running it again only repairs or updates.
# All it adds outside this folder is a shortcut on the desktop.
param([switch]$NoDesktop, [switch]$NoStart, [string]$UvUrl)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar of Windows PowerShell makes downloads crawl
$root = Split-Path -Parent $PSScriptRoot
$uvVersion = '0.13.1'
$uvHash = '3b2661a463a5baea7f5076ea2b25ab71d77f36a6c0d809e5350651792f80a672'  # of the zip that Astral publishes

function Find-Uv {
    $ours = Join-Path $root '.uv\uv.exe'
    if (Test-Path -LiteralPath $ours) { return $ours }
    $theirs = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($theirs -and -not $UvUrl) { return $theirs.Source }

    Write-Host 'Downloading uv, which brings Python and the libraries (15 MB)...'
    $url = if ($UvUrl) { $UvUrl } else { "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip" }
    $folder = Split-Path -Parent $ours
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $zip = Join-Path $folder 'uv.zip'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $uvHash) {
        Remove-Item -LiteralPath $zip
        throw 'The download of uv did not arrive whole. Try again.'
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $folder -Force
    Remove-Item -LiteralPath $zip
    return $ours
}

function New-Shortcut([string]$place) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $place 'Trackov.lnk'))
    $link.TargetPath = Join-Path $root '.venv\Scripts\pythonw.exe'
    $link.Arguments = '-m trackov'
    $link.WorkingDirectory = $root
    $link.IconLocation = (Join-Path $root 'trackov\ui\trackov.ico') + ',0'
    $link.Description = 'Trackov'
    $link.Save()
}

try {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Trackov needs a 64-bit Windows.' }
    $uv = Find-Uv
    Write-Host 'Preparing Python and the libraries. The first time takes a few minutes...'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $root '.uv\python'  # everything in here, whatever this PC already has
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $root '.uv\cache'
    $env:VIRTUAL_ENV = $null
    Push-Location -LiteralPath $root
    try {
        & $uv sync --frozen --no-dev --group maps
        if ($LASTEXITCODE) { throw 'The libraries could not be installed. Close Trackov if it is open, check the connection and try again.' }
    } finally { Pop-Location }
    Remove-Item -LiteralPath $env:UV_CACHE_DIR -Recurse -Force -ErrorAction SilentlyContinue
    New-Shortcut $root
    if (-not $NoDesktop) { New-Shortcut ([Environment]::GetFolderPath('Desktop')) }
    Write-Host ''
    Write-Host 'Done. Open Trackov from its shortcut, here or on your desktop.' -ForegroundColor Green
    if (-not $NoStart) { Start-Process -FilePath (Join-Path $root 'Trackov.lnk') }
} catch {
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
