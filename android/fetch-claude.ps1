# Claude Code CLI(linux-arm64-musl)를 받아 둔다 — **개인용 빌드**에만 쓴다 (app/build.gradle 의 peropixJni).
# ★Anthropic 독점이라 이렇게 지은 APK 는 남에게 주지 않는다. 공개 배포판은 앱이 쓰는 사람의 요청으로 받는다.
# ★musl 로더는 저장소에 있다 (android/musl/, 모든 빌드에 실린다).
# 받은 뒤 android\local.properties 에 한 줄:  claude.dir=E:/android-dev/claude-code
param([string]$Dir = "E:\android-dev\claude-code", [string]$Version = "latest")
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Dir | Out-Null

$meta = Invoke-RestMethod "https://registry.npmjs.org/@anthropic-ai/claude-code-linux-arm64-musl/$Version"
Invoke-WebRequest $meta.dist.tarball -OutFile "$Dir\claude.tgz"
tar -xzf "$Dir\claude.tgz" -C $Dir                      # → package\claude


Write-Output "Claude Code $($meta.version) → $Dir"
Write-Output "android\local.properties 에:  claude.dir=$($Dir -replace '\\','/')"
