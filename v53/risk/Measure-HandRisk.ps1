param(
    [Parameter(Mandatory=$true, Position=0)][string]$Chart,
    [string]$Output
)
$ErrorActionPreference = "Stop"
$source = (Get-Item -LiteralPath $Chart).FullName
if (-not $Output) { $Output = [IO.Path]::ChangeExtension($source, ".hand-risk.tsv") }
$target = [IO.Path]::GetFullPath($Output)
if ([StringComparer]::OrdinalIgnoreCase.Equals($source, $target)) { throw "Output must be different from the BMS input." }
$md5 = (Get-FileHash -LiteralPath $source -Algorithm MD5).Hash.ToLowerInvariant()
$temp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString("N"))
[void][IO.Directory]::CreateDirectory($temp)
try {
    $copy = Join-Path $temp ($md5 + ".bms")
    Copy-Item -LiteralPath $source -Destination $copy
    $exe = Join-Path $PSScriptRoot "OpenLR2HandRisk.exe"
    $rows = & $exe $copy
    if ($LASTEXITCODE -ne 0 -or $rows.Count -ne 9) { throw "7-key hand replay failed." }
    [IO.File]::WriteAllLines($target, [string[]]$rows, (New-Object Text.UTF8Encoding($false)))
    Write-Output $target
}
finally { Remove-Item -LiteralPath $temp -Force -Recurse }
