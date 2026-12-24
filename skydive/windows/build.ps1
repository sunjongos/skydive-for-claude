$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$exe = Join-Path $PSScriptRoot 'Skydive-Panel.exe'
$source = Join-Path $PSScriptRoot 'Skydive.cs'
& "$framework\csc.exe" /nologo /platform:x64 /target:winexe /optimize+ /codepage:65001 "/out:$exe" "/lib:$framework\WPF,$env:WINDIR\System32\WinMetadata" /reference:WindowsBase.dll,UIAutomationClient.dll,UIAutomationTypes.dll,System.Drawing.dll,System.Windows.Forms.dll,System.Runtime.WindowsRuntime.dll,System.Runtime.InteropServices.WindowsRuntime.dll,Windows.Foundation.winmd,Windows.Graphics.winmd,Windows.Media.winmd,Windows.Globalization.winmd,Windows.Storage.winmd,System.Runtime.dll,System.Runtime.InteropServices.dll,System.ObjectModel.dll,System.Runtime.Serialization.dll,System.Runtime.WindowsRuntime.UI.Xaml.dll $source (Join-Path $PSScriptRoot 'Panel.cs') (Join-Path $PSScriptRoot 'ReadText.cs') (Join-Path $PSScriptRoot 'Voice.cs') (Join-Path $PSScriptRoot 'Microphone.cs')
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$test = Start-Process -FilePath $exe -ArgumentList '--test' -WindowStyle Hidden -Wait -PassThru
if ($test.ExitCode -ne 0) { throw "Self-test failed $($test.ExitCode)" }
Write-Output 'Windows self-test passed'

