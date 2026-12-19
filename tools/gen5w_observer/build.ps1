param([string]$Sdk = "$env:LOCALAPPDATA/Android/Sdk", [string]$Version = '35.0.0')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$dest = Join-Path $PSScriptRoot 'out'
$classes = Join-Path $dest 'classes'
$usb = Join-Path $dest 'usb'
New-Item -ItemType Directory -Force -Path $classes,$usb | Out-Null
javac --release 8 -encoding UTF-8 -d $classes NavProbe.java
if ($LASTEXITCODE) {throw 'javac'}
$files = (Get-ChildItem -Path $classes -Filter 'NavProbe*.class').FullName
& "$Sdk/build-tools/$Version/d8.bat" --min-api 17 --lib "$Sdk/platforms/android-35/android.jar" --output "$usb/NavProbe.jar" $files
if ($LASTEXITCODE) {throw 'd8'}
Copy-Item NEMESIS.data,NEMESIS.sh -Destination $usb
Copy-Item observe.py -Destination $dest
python -m unittest -v test_observe test_baseline test_replay
if ($LASTEXITCODE) {throw 'tests'}
Compress-Archive -Path "$usb/*" -DestinationPath "$dest/Gen5W-USB.zip" -Force
