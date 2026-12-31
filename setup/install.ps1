# Sets Trackov up in its own folder. Needs no administrator rights, and running it again only repairs or updates.
# All it adds outside this folder is a shortcut on the desktop.
param([switch]$NoDesktop, [switch]$NoStart, [string]$UvUrl)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar of Windows PowerShell makes downloads crawl
$root = Split-Path -Parent $PSScriptRoot
$uvVersion = '0.13.1'
$uvHash = '3b2661a463a5baea7f5076ea2b25ab71d77f36a6c0d809e5350651792f80a672'  # of the zip that Astral publishes

function Test-Uv([string]$file) {  # whether it runs, and is no older than the one this was tried with
    try { return ((& $file --version) -match '^uv (\d+\.\d+\.\d+)') -and ([version]$Matches[1] -ge [version]$uvVersion) } catch { return $false }
}

function Find-Uv {
    $ours = Join-Path $root '.uv\uv.exe'
    if ((Test-Path -LiteralPath $ours) -and (Test-Uv $ours)) { return $ours }
    $theirs = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($theirs -and -not $UvUrl -and (Test-Uv $theirs.Source)) { return $theirs.Source }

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
    $link.Arguments = '-E -m trackov'  # -E: other programs leave settings for their own Python on some PCs
    $link.WorkingDirectory = $root
    $link.IconLocation = (Join-Path $root 'trackov\ui\trackov.ico') + ',0'
    $link.Description = 'Trackov'
    $link.Save()
}

function Install-Libraries([string[]]$more) {
    & $uv sync --frozen --no-dev --group maps @more | Out-Host
    return $LASTEXITCODE -eq 0
}

function Test-Trackov {  # whether everything it needs is there: an antivirus may have taken a file away
    & $python -E -m trackov --check | Out-Host
    return $LASTEXITCODE -eq 0
}

try {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Trackov needs a 64-bit Windows.' }
    $uv = Find-Uv
    Write-Host 'Preparing Python and the libraries. The first time takes a few minutes...'
    Get-ChildItem env:UV_*, env:PYTHON* | Remove-Item  # only for this window: what is set for other projects has no say here
    $env:UV_NO_CONFIG = '1'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $root '.uv\python'  # everything in here, whatever this PC already has
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_CACHE_DIR = Join-Path $root '.uv\cache'
    $env:UV_LINK_MODE = 'copy'  # OneDrive refuses hard links
    $env:VIRTUAL_ENV = $null
    $python = Join-Path $root '.venv\Scripts\python.exe'
    Push-Location -LiteralPath $root
    try {
        if (-not (Install-Libraries)) {
            $env:UV_SYSTEM_CERTS = 'true'  # some antivirus programs look into every connection, and only Windows knows their certificate
            Write-Host 'Trying once more, with the certificates of Windows...'
            if (-not (Install-Libraries)) { throw 'The libraries could not be installed. Close Trackov if it is open, check the connection and the free space, and run Install again.' }
        }
        if (-not (Test-Trackov)) {
            Write-Host 'Something is missing. Installing the libraries again...'
            if (-not (Install-Libraries '--reinstall') -or -not (Test-Trackov)) { throw 'Trackov is installed, but it does not run. An antivirus may be removing its files: allow this folder there, and run Install again.' }
        }
    } finally { Pop-Location }
    Remove-Item -LiteralPath $env:UV_CACHE_DIR -Recurse -Force -ErrorAction SilentlyContinue
    try { New-Shortcut $root } catch { throw 'Trackov is installed, but its shortcut could not be made here. Move this folder to a simple place, such as C:\Trackov, and run Install again.' }
    if (-not $NoDesktop) {
        try { New-Shortcut ([Environment]::GetFolderPath('Desktop')) } catch { Write-Host 'There is no shortcut on the desktop: Windows did not let me. Use the one in this folder.' }
    }
    Write-Host ''
    Write-Host 'Done. Open Trackov from its shortcut, here or on your desktop.' -ForegroundColor Green
    if (-not $NoStart) {
        $start = New-Object Diagnostics.ProcessStartInfo (Join-Path $root '.venv\Scripts\pythonw.exe'), '-E -m trackov'
        $start.WorkingDirectory = $root
        $start.UseShellExecute = $false
        [void][Diagnostics.Process]::Start($start)
    }
} catch {
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
