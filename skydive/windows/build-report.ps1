$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$core = Join-Path $PSScriptRoot 'Revenue.cs'
$refs = '/reference:System.IO.Compression.dll,System.Xml.Linq.dll,Microsoft.VisualBasic.dll'
$cli = Join-Path $PSScriptRoot 'Skydive-Analyze.exe'
& $compiler /nologo /platform:x64 /target:exe /optimize+ /codepage:65001 "/out:$cli" $refs $core
if ($LASTEXITCODE -ne 0) { throw 'Offline CLI build failed' }
if ($args -contains '-CliOnly') { return }
$gui = Join-Path $PSScriptRoot 'Skydive-Report.exe'
& $compiler /nologo /platform:x64 /target:winexe /define:DESKTOP /optimize+ /codepage:65001 "/out:$gui" $refs /reference:System.Drawing.dll,System.Windows.Forms.dll $core (Join-Path $PSScriptRoot 'Report.cs')
if ($LASTEXITCODE -ne 0) { throw 'Report build failed' }
