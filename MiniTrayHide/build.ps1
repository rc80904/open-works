$ErrorActionPreference = 'Stop'

$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    throw "csc.exe not found at $csc"
}

$src = Join-Path $PSScriptRoot 'MiniTrayHide.cs'
$out = Join-Path $PSScriptRoot 'MiniTrayHide.exe'

& $csc /nologo /target:winexe /platform:x64 /optimize+ /warn:4 /out:$out $src
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$item = Get-Item $out
Write-Host ("Built {0} ({1:N1} KB)" -f $item.FullName, ($item.Length / 1KB))
