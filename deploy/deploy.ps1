# 교수님 서버에 배포한다: 코드 받기 → 화면 빌드 → 서비스 멈춤 → 라이브러리·DB 구조 → 화면 복사 → 서비스 켜기(base 명세 3-4절).
# install-services.ps1의 -User 계정으로, 관리자 창 없이 저장소 최상위에서
#   powershell -ExecutionPolicy Bypass -File .\deploy\deploy.ps1
# 화면 빌드는 서비스를 멈추기 전에 한다. 서비스를 멈춘 뒤 실패하면 서비스는 멈춘 채로 둔다.
# 새 코드를 옛 DB 구조나 반쯤 바뀐 라이브러리로 켜지 않으려는 것이다. 고친 뒤 다시 실행한다.

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)

$service = 'konnect-api'
$site = 'C:\inetpub\wwwroot\konnect'

function Write-Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }

function Assert-Success($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what 실패 (exit code $LASTEXITCODE)" }
}

Write-Step '코드 받기'
git pull --ff-only
Assert-Success 'git pull'

Write-Step '화면 빌드'
Push-Location frontend
try {
    npm ci
    Assert-Success 'npm ci'
    $env:VITE_BASE = '/konnect/'   # frontend/public/web.config의 /konnect/와 같아야 한다
    npm run build
    Assert-Success 'npm run build'
} finally {
    Pop-Location
}
# /konnect/api를 FastAPI로 넘기는 규칙을 빌드 결과의 api 폴더에 넣어 함께 복사한다(3-4절 'web.config 두 자리')
New-Item -ItemType Directory -Force frontend\dist\api | Out-Null
Copy-Item deploy\iis\web.config frontend\dist\api\web.config

Write-Step '서비스 멈춤'
# 도는 서비스가 쥔 .venv 파일은 uv sync가 바꾸지 못한다
Stop-Service $service

Write-Step '라이브러리와 DB 구조'
Push-Location backend
try {
    uv sync --locked
    Assert-Success 'uv sync'
    uv run --env-file ..\.env alembic upgrade head
    Assert-Success 'alembic upgrade'
} finally {
    Pop-Location
}

Write-Step '화면 복사'
# /MIR은 $site에서 빌드 결과에 없는 파일을 지운다. robocopy는 8 미만이 성공이다
robocopy frontend\dist $site /MIR /NFL /NDL /NJH /NP
if ($LASTEXITCODE -ge 8) { throw "robocopy 실패 (exit code $LASTEXITCODE)" }

Write-Step '서비스 켜기'
Start-Service $service
foreach ($i in 1..30) {
    try {
        Invoke-WebRequest 'http://127.0.0.1:8000/api/health' -UseBasicParsing | Out-Null
        Write-Host '배포가 끝났다.' -ForegroundColor Green
        exit 0
    } catch {
        Start-Sleep 1
    }
}
throw '30초 안에 /api/health가 200이 아니다. C:\konnect-logs\api의 오늘 기록을 본다.'
