# pydantic-core 안드로이드 휠을 짓는다 → app/wheels/  (PyPI·Chaquopy 어디에도 안드로이드 판이 없다)
# 필요: rustup(E:\android-dev\rust) + 대상 aarch64-linux-android, NDK 27, 한 번 빌드해 둔 Chaquopy(gradle 캐시의 libpython).
# ★호스트는 windows-gnu 툴체인 — msvc 는 윈도우 SDK 가 없으면 빌드 스크립트를 못 링크한다.
# ★판은 build.gradle 의 pydantic 과 짝이어야 한다 (pydantic 2.14.4 → pydantic-core 2.50.5).
param([string]$Version = "2.50.5", [string]$Work = "E:\android-dev\pydantic-build")
$env:RUSTUP_HOME = "E:\android-dev\rust\rustup"; $env:CARGO_HOME = "E:\android-dev\rust\cargo"
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-gnu"; $env:PATH = "$env:CARGO_HOME\bin;$env:PATH"
$ndk = "E:\android-dev\sdk\ndk\27.2.12479018\toolchains\llvm\prebuilt\windows-x86_64\bin"
New-Item -ItemType Directory -Force "$Work\pylib", "$Work\dist" | Out-Null
Set-Location $Work

# libpython3.13.so — 확장 모듈이 링크한다 (안드로이드는 libpython 에 직접 링크해야 한다)
$zip = Get-ChildItem -Recurse "E:\android-dev\gradle-home\caches\modules-2\files-2.1\com.chaquo.python\target" -Filter "target-3.13*-arm64-v8a.zip" | Select-Object -First 1
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z = [IO.Compression.ZipFile]::OpenRead($zip.FullName)
[IO.Compression.ZipFileExtensions]::ExtractToFile(($z.Entries | Where-Object FullName -eq "jniLibs/arm64-v8a/libpython3.13.so"), "$Work\pylib\libpython3.13.so", $true)
$z.Dispose()
@"
implementation=CPython
version=3.13
shared=true
abi3=false
lib_name=python3.13
lib_dir=$($Work -replace '\\','/')/pylib
pointer_width=64
build_flags=
suppress_build_script_link_lines=false
"@ | Set-Content -Encoding ascii "$Work\pyo3-android.txt"
$env:PYO3_CONFIG_FILE = "$Work\pyo3-android.txt"
$env:CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER = "$ndk\aarch64-linux-android24-clang.cmd"
$env:CC_aarch64_linux_android = "$ndk\aarch64-linux-android24-clang.cmd"
$env:AR_aarch64_linux_android = "$ndk\llvm-ar.exe"

if (-not (Test-Path "venv\Scripts\maturin.exe")) { python -m venv venv; & venv\Scripts\python.exe -m pip install -q maturin }
if (-not (Test-Path "pydantic_core-$Version")) {
    curl.exe -sSfL -o "pydantic_core-$Version.tar.gz" "https://files.pythonhosted.org/packages/source/p/pydantic-core/pydantic_core-$Version.tar.gz"
    tar xzf "pydantic_core-$Version.tar.gz"
}
Push-Location "pydantic_core-$Version"
& ..\venv\Scripts\maturin.exe build --release --target aarch64-linux-android --out ..\dist
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { throw "maturin 실패 ($code)" }

# ★maturin 이 확장 이름을 `...-aarch64-android-android.so` 로 짓는데 파이썬은 `-aarch64-linux-android.so` 만 읽는다
$whl = "$Work\dist\pydantic_core-$Version-cp313-cp313-android_24_arm64_v8a.whl"
@'
import os, sys, zipfile
src, bad, good = sys.argv[1], "aarch64-android-android.so", "aarch64-linux-android.so"
with zipfile.ZipFile(src) as z:
    items = [(i, z.read(i.filename)) for i in z.infolist()]
with zipfile.ZipFile(src + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
    for info, data in items:
        if info.filename.endswith(".dist-info/RECORD"):
            data = data.replace(bad.encode(), good.encode())
        z.writestr(zipfile.ZipInfo(info.filename.replace(bad, good), info.date_time), data, zipfile.ZIP_DEFLATED)
os.replace(src + ".tmp", src)
names = zipfile.ZipFile(src).namelist()
assert not any(bad in n for n in names) and any(n.endswith(good) for n in names), names
print("ok", [n for n in names if n.endswith(".so")])
'@ | python -I - $whl
Copy-Item $whl "$PSScriptRoot\app\wheels\"
