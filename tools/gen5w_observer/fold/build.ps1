param([string]$Sdk="$env:LOCALAPPDATA/Android/Sdk")
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$bt="$Sdk/build-tools/35.0.0"
$jar="$Sdk/platforms/android-35/android.jar"
$out=Join-Path $PSScriptRoot '../out/fold'
$usb="$out/usb"
$store="$HOME/.android/fold-nav-guide.p12"
$secret="$store.xml"
New-Item -Type Directory -Force -Path "$out/classes","$out/dex",$usb | Out-Null
function Confirm-ExitCode {if($LASTEXITCODE){throw "Tool failure $LASTEXITCODE"}}

javac --release 8 -encoding UTF-8 -classpath $jar -d "$out/classes" Main.java Guide.java MapListener.java
Confirm-ExitCode
$classes=(Get-ChildItem "$out/classes" -Filter '*.class' -Recurse).FullName
& "$bt/d8.bat" --min-api 26 --lib $jar --output "$out/dex" $classes
Confirm-ExitCode
& "$bt/aapt.exe" package -f -M AndroidManifest.xml -I $jar -F "$out/raw.apk" "$out/dex"
Confirm-ExitCode
& "$bt/zipalign.exe" -f 4 "$out/raw.apk" "$out/aligned.apk"
Confirm-ExitCode
try {
  if(!(Test-Path $store) -and !(Test-Path $secret)){
    $bytes=New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $env:C2NAV_SIGN=[Convert]::ToBase64String($bytes)
    ConvertTo-SecureString $env:C2NAV_SIGN -AsPlainText -Force | Export-Clixml -LiteralPath $secret -NoClobber
    keytool -genkeypair -keystore $store -storepass:env C2NAV_SIGN -keyalg RSA -keysize 3072 -alias observer -validity 7300 -dname 'CN=Fold Guide'
    Confirm-ExitCode
  }
  $env:C2NAV_SIGN=[Net.NetworkCredential]::new('',(Import-Clixml $secret)).Password
  & "$bt/apksigner.bat" sign --ks $store --ks-pass env:C2NAV_SIGN --out "$out/FoldGuide.apk" "$out/aligned.apk"
  Confirm-ExitCode
} finally {Remove-Item Env:C2NAV_SIGN -ErrorAction SilentlyContinue}
& "$bt/apksigner.bat" verify --verbose --min-sdk-version 26 "$out/FoldGuide.apk"
Confirm-ExitCode
