# duckdb 안드로이드 휠을 짓는다 → app/wheels/  (PyPI 에 안드로이드 판이 없다. 태그 굴리기 플러그인이 쓴다)
# 필요: NDK 27, Python 3.13(`py -3.13`), 한 번 빌드해 둔 Chaquopy(gradle 캐시의 대상 zip — 헤더·libpython).
# C++ 라 오래 걸린다 (16스레드 PC 에서 수십 분). 확장은 core_functions·parquet 만 넣는다 (icu·json 은 안 쓴다).
param([string]$Version = "2.0.1", [string]$Work = "E:\android-dev\duckdb-build")
(Get-Process -Id $PID).PriorityClass = "Idle"   # ★컴파일러가 CPU 를 다 먹는다 — 자식(ninja·clang)이 물려받아 PC 가 안 굳는다
$ndkRoot = "E:\android-dev\sdk\ndk\27.2.12479018"
$bin = "$ndkRoot\toolchains\llvm\prebuilt\windows-x86_64\bin"
New-Item -ItemType Directory -Force $Work | Out-Null
Set-Location $Work
function fwd($p) { $p.Replace('\', '/') }

# 호스트 도구 (cmake·ninja·nanobind) — 파이썬은 호스트 것, 헤더·라이브러리는 안드로이드 것
if (-not (Test-Path "venv\Scripts\python.exe")) { py -3.13 -m venv venv }
& venv\Scripts\python.exe -m pip install -q --disable-pip-version-check "cmake>=3.29" ninja "nanobind>=3.0"
$env:PATH = "$Work\venv\Scripts;$env:PATH"

# 안드로이드 파이썬 헤더·libpython3.13.so (Chaquopy 대상 zip) + numpy 헤더 (★aarch64 리눅스 휠의 것 — 윈도우 numpy 헤더는 long 이 4바이트라 틀린다)
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = Get-ChildItem -Recurse "E:\android-dev\gradle-home\caches\modules-2\files-2.1\com.chaquo.python\target" -Filter "target-3.13*-arm64-v8a.zip" | Select-Object -First 1
$z = [IO.Compression.ZipFile]::OpenRead($zip.FullName)
foreach ($e in $z.Entries) {
    if ($e.FullName -like "include/python3.13/*" -and $e.Name) { $d = Join-Path "$Work\pyinc" $e.FullName.Substring(8); New-Item -ItemType Directory -Force (Split-Path $d) | Out-Null; [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $d, $true) }
    if ($e.FullName -eq "jniLibs/arm64-v8a/libpython3.13.so") { New-Item -ItemType Directory -Force "$Work\pylib" | Out-Null; [IO.Compression.ZipFileExtensions]::ExtractToFile($e, "$Work\pylib\libpython3.13.so", $true) }
}
$z.Dispose()
if (-not (Test-Path "npinc\numpy\arrayobject.h")) {
    & venv\Scripts\python.exe -m pip download -q --disable-pip-version-check --only-binary=:all: --platform manylinux_2_28_aarch64 --python-version 3.13 --implementation cp --no-deps -d npwheel "numpy>=2.0,<3"
    $n = [IO.Compression.ZipFile]::OpenRead((Get-ChildItem "npwheel\numpy-*aarch64*.whl" | Select-Object -First 1).FullName)
    foreach ($e in $n.Entries) { if ($e.FullName -like "numpy/_core/include/*" -and $e.Name) { $d = Join-Path "$Work\npinc" $e.FullName.Substring(20); New-Item -ItemType Directory -Force (Split-Path $d) | Out-Null; [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $d, $true) } }
    $n.Dispose()
}

if (-not (Test-Path "duckdb-$Version")) {
    curl.exe -sSfL -o "duckdb-$Version.tar.gz" "https://files.pythonhosted.org/packages/source/d/duckdb/duckdb-$Version.tar.gz"
    tar xzf "duckdb-$Version.tar.gz"
}

# ★scikit-build-core 를 거치지 않고 CMake 를 바로 부른다 — 크로스 빌드에서는 호스트(윈도우) 파이썬의 헤더·확장 이름을 집는다.
#   ★nanobind_DIR 를 직접 준다: NDK 툴체인이 패키지 찾기를 sysroot 안으로 묶어 venv 의 nanobind 를 못 찾는다.
#   ★libpython 을 직접 링크한다 — 안드로이드는 확장 모듈이 libpython 에 링크돼 있어야 기호를 찾는다.
$nb = (& python -m nanobind --cmake_dir).Trim()
& cmake -S "duckdb-$Version" -B build-android -G Ninja -Wno-dev -Wno-deprecated `
    "-DCMAKE_TOOLCHAIN_FILE=$(fwd "$ndkRoot\build\cmake\android.toolchain.cmake")" `
    -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-24 -DCMAKE_BUILD_TYPE=Release `
    "-DPython_EXECUTABLE=$(fwd "$Work\venv\Scripts\python.exe")" `
    "-DPython_INCLUDE_DIR=$(fwd "$Work\pyinc\python3.13")" `
    "-DPython_LIBRARY=$(fwd "$Work\pylib\libpython3.13.so")" `
    "-DPython_NumPy_INCLUDE_DIR=$(fwd "$Work\npinc")" `
    -DPython_SOABI=cpython-313-aarch64-linux-android "-Dnanobind_DIR=$(fwd $nb)" `
    "-DCMAKE_MODULE_LINKER_FLAGS=$(fwd "-L$Work\pylib") -lpython3.13" `
    "-DBUILD_EXTENSIONS=core_functions;parquet" -DLINK_EXTENSIONS= -DDUCKDB_PY_LTO= "-DOVERRIDE_GIT_DESCRIBE=v$Version"
if ($LASTEXITCODE -ne 0) { throw "cmake 설정 실패" }
& cmake --build build-android --target _duckdb
if ($LASTEXITCODE -ne 0) { throw "빌드 실패" }

# 휠로 싼다: duckdb/ (파이썬) + _duckdb.cpython-313-aarch64-linux-android.so (벗긴 것) + dist-info
# ★nanobind 는 확장 이름을 호스트 것(`_duckdb.cp313-win_amd64.pyd`)으로 짓는다 — 안에 든 것은 안드로이드 ELF 다. 휠에서 이름을 바로잡는다
$so = Get-ChildItem build-android -File -Filter "_duckdb.c*" | Select-Object -First 1
& "$bin\llvm-strip.exe" --strip-unneeded -o "$Work\_duckdb.so" $so.FullName
$whl = "$Work\dist\duckdb-$Version-cp313-cp313-android_24_arm64_v8a.whl"
New-Item -ItemType Directory -Force "$Work\dist" | Out-Null
@'
import base64, hashlib, pathlib, sys, zipfile
src, so, whl, ver = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
di = f"duckdb-{ver}.dist-info"
files = [(p.relative_to(src).as_posix(), p.read_bytes()) for p in sorted((src / "duckdb").rglob("*"))
         if p.is_file() and "__pycache__" not in p.parts]
files.append(("_duckdb.cpython-313-aarch64-linux-android.so", pathlib.Path(so).read_bytes()))
files.append((f"{di}/METADATA", f"Metadata-Version: 2.1\nName: duckdb\nVersion: {ver}\nRequires-Python: >=3.11.0\nLicense: MIT\n".encode()))
files.append((f"{di}/WHEEL", b"Wheel-Version: 1.0\nGenerator: peropix build-duckdb.ps1\nRoot-Is-Purelib: false\nTag: cp313-cp313-android_24_arm64_v8a\n"))
rec = "".join(f"{n},sha256={base64.urlsafe_b64encode(hashlib.sha256(d).digest()).rstrip(b'=').decode()},{len(d)}\n" for n, d in files)
with zipfile.ZipFile(whl, "w", zipfile.ZIP_DEFLATED) as z:
    for n, d in files:
        z.writestr(n, d)
    z.writestr(f"{di}/RECORD", rec + f"{di}/RECORD,,\n")
print("ok", whl, len(files), "files")
'@ | python -I - "$Work\duckdb-$Version" "$Work\_duckdb.so" $whl $Version
Copy-Item $whl "$PSScriptRoot\app\wheels\"
