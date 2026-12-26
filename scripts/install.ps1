# Run once per device after source, runtime and config.json are in place.
[CmdletBinding()]
param([switch]$DesktopShortcut, [string]$InstallRoot = "$env:LOCALAPPDATA\Zhiji")
$ErrorActionPreference='Stop'
$source=Split-Path -Parent $PSScriptRoot
$root=Split-Path -Parent $source
$label=([char]0x77e5).ToString()+[char]0x5df1
$exe=Join-Path $root ($label+'.exe')
$previous=Join-Path $root 'app\python\pythonw.exe'
$icon=$exe
foreach($path in @($exe,(Join-Path $root 'config.json'),(Join-Path $root '_zhiji\ZhijiService.exe'),(Join-Path $root '_zhiji\web\index.html'))){
    if(!(Test-Path -LiteralPath $path -PathType Leaf)){throw "Missing $path"}
}
$settings=Get-Content -Encoding UTF8 -LiteralPath (Join-Path $root 'config.json') -Raw | ConvertFrom-Json
if($settings.machine -ne $env:COMPUTERNAME){throw 'Wrong machine configuration'}
if($root -ne $InstallRoot -or (Split-Path -Leaf $root) -notin @("Zhiji",$label)){
    throw 'Check the dedicated installation root before securing the directory'
}
# Secure only this application and its data against unrelated local accounts.
$account=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $root '/grant:r' "*$($account):(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' '/inheritance:r' '/Q' | Out-Null
if($LASTEXITCODE -ne 0){throw 'Could not restrict permissions on the application folder'}
$ws=New-Object -ComObject WScript.Shell
$folders=@('Startup')
if($DesktopShortcut){$folders+='DesktopDirectory'}
foreach($folder in $folders){
    $file=Join-Path ([Environment]::GetFolderPath($folder)) ($label+'.lnk')
    $link=$ws.CreateShortcut($file)
    if((Test-Path -LiteralPath $file) -and $link.TargetPath -notin @($exe,$previous)){throw "An unrelated shortcut exists: $file"}
    $link.TargetPath=$exe
    $link.Arguments=if($folder -eq 'Startup'){'--quiet'}else{''}
    $link.WorkingDirectory=$root
    $link.IconLocation=$icon+',0'
    $link.Description=$label
    $link.Save()
    Write-Output "$folder shortcut ready"
}
