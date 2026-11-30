# Retrieve the two ONNX models and embedded CPU runtime without replacing application code.
param([string]$Archive)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$expected = '2dcb8370c2e0155f02d62a3394153887cdf1fb36839e97259efe516ddece54bc'
$remote = 'https://github.com/0000000042/Fornax/releases/download/v1.0.0/Fornax-win64.zip'
if (!$Archive) {
    $cache = Join-Path $env:LOCALAPPDATA 'Fornax'
    New-Item -ItemType Directory -Force $cache | Out-Null
    $Archive = Join-Path $cache 'Fornax-v1.0.0.zip'
    if (!(Test-Path -LiteralPath $Archive) -or (Get-FileHash -LiteralPath $Archive).Hash -ne $expected) {
        $part = "$Archive.$([Guid]::NewGuid()).part"
        try {
            Invoke-WebRequest -UseBasicParsing -Uri $remote -OutFile $part
            if ((Get-FileHash -LiteralPath $part).Hash -ne $expected) { throw 'Downloaded archive failed SHA-256 verification.' }
            Move-Item -Force -LiteralPath $part -Destination $Archive
        } finally {
            if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part }
        }
    }
}
if ((Get-FileHash -LiteralPath $Archive).Hash -ne $expected) { throw 'Archive SHA-256 mismatch.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$bundle = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $Archive))
try {
    New-Item -ItemType Directory -Force (Join-Path $root 'models') | Out-Null
    foreach ($name in @('models/yolo11n.onnx','models/clip_vitb32_visual_int8.onnx','runtime.zip')) {
        $file = $bundle.GetEntry($name)
        $dest = Join-Path $root $name
        [IO.Compression.ZipFileExtensions]::ExtractToFile($file, $dest, $true)
    }
} finally { $bundle.Dispose() }
Expand-Archive -LiteralPath (Join-Path $root 'runtime.zip') -DestinationPath (Join-Path $root 'runtime') -Force
