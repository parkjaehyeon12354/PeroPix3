# Claude Code CLI(linux-arm64-musl)와 musl 로더를 받아 둔다 — 있으면 APK 에 실린다 (app/build.gradle 의 peropixJni).
# 받은 뒤 android\local.properties 에 한 줄:  claude.dir=E:/android-dev/claude-code
param([string]$Dir = "E:\android-dev\claude-code", [string]$Version = "latest")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Dir | Out-Null

$meta = Invoke-RestMethod "https://registry.npmjs.org/@anthropic-ai/claude-code-linux-arm64-musl/$Version"
Invoke-WebRequest $meta.dist.tarball -OutFile "$Dir\claude.tgz"
tar -xzf "$Dir\claude.tgz" -C $Dir                      # → package\claude

$alpine = "https://dl-cdn.alpinelinux.org/alpine/latest-stable/main/aarch64"
$musl = [regex]::Match((Invoke-WebRequest "$alpine/" -UseBasicParsing).Content, 'musl-[0-9][^"]*\.apk').Value
Invoke-WebRequest "$alpine/$musl" -OutFile "$Dir\musl.apk"
tar -xzf "$Dir\musl.apk" -C $Dir lib/ld-musl-aarch64.so.1   # → lib\ld-musl-aarch64.so.1

Write-Output "Claude Code $($meta.version) + $musl → $Dir"
Write-Output "android\local.properties 에:  claude.dir=$($Dir -replace '\\','/')"
