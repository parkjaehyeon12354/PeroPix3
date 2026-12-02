# PeroPix APK 빌드 — 화면(dist) → APK. 결과: android\app\build\outputs\apk\release\app-release.apk
# 도구 자리는 E:\android-dev 가 기본이다 (이미 환경변수가 있으면 그것을 쓴다).
$ErrorActionPreference = "Stop"
$tools = "E:\android-dev"
if (-not $env:JAVA_HOME) { $env:JAVA_HOME = "$tools\jdk17" }
if (-not $env:ANDROID_HOME) { $env:ANDROID_HOME = "$tools\sdk" }
if (-not $env:GRADLE_USER_HOME) { $env:GRADLE_USER_HOME = "$tools\gradle-home" }

Push-Location (Join-Path $PSScriptRoot "..")
try {
    if (-not (Test-Path node_modules)) { npm ci; if ($LASTEXITCODE) { throw "npm ci 실패" } }
    npm run build; if ($LASTEXITCODE) { throw "npm run build 실패" }
    Set-Location android
    .\gradlew.bat assembleRelease; if ($LASTEXITCODE) { throw "gradle 실패" }
    Get-Item app\build\outputs\apk\release\*.apk
} finally { Pop-Location }
