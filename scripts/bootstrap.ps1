# Used by install.cmd when no compatible Python is available.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$local = Join-Path $root '.submint'
$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue
if ($uv) {
    $uv = $uv.Source
} else {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required.' }
    $dir = Join-Path $local 'bootstrap'
    [IO.Directory]::CreateDirectory($dir) | Out-Null
    $uv = Join-Path $dir 'uv.exe'
    $url = 'https://github.com/astral-sh/uv/releases/download/0.13.7/uv-x86_64-pc-windows-msvc.zip'
    $sha = '0cdc5b38fe5a8168ed6a25814f5ba43c21d313dd3187314fccb37b7cec46e021'
    $zip = Join-Path $dir 'uv.zip'
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $sha) {
        throw 'uv SHA-256 mismatch.'
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $exe = $archive.Entries | Where-Object Name -eq 'uv.exe'
        [IO.Compression.ZipFileExtensions]::ExtractToFile($exe, $uv, $true)
    } finally {
        $archive.Dispose()
    }
}
$env:UV_PYTHON_INSTALL_DIR = Join-Path $local 'managed'
$env:UV_PYTHON_BIN_DIR = Join-Path $local 'bootstrap'
& $uv run --no-project --no-config --managed-python --python 3.11 python (Join-Path $root 'install.py') @args
exit $LASTEXITCODE
