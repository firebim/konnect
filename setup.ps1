# konnect 개발 환경 준비 (Windows)
# 저장소 최상위 폴더에서 실행한다:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
# 여러 번 실행해도 된다. 이미 끝난 단계는 건너뛴다.
# Git과 Docker Desktop은 직접 설치해야 한다. 이 스크립트는 Docker가 있는지 확인만 한다.

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Windows PowerShell 5.1에서 다운로드가 느려지는 것을 막는다
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Set-Location $PSScriptRoot

$todo = @()   # 스크립트가 못 해서 사람이 직접 해야 할 일

function Write-Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }

function Assert-Success($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what 실패 (exit code $LASTEXITCODE)" }
}

# 설치 프로그램이 바꾼 PATH를 지금 창에도 반영한다
function Update-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
}

# nodejs.org에서 해당 메이저 버전의 최신 설치 파일을 받아 체크섬을 확인하고 설치한다
function Install-Node($major) {
    # 변수에 먼저 담는다. Windows PowerShell 5.1은 JSON 배열을 파이프에 통째로 하나로 넘긴다
    $releases = Invoke-RestMethod 'https://nodejs.org/dist/index.json'
    $release = $releases | Where-Object { $_.version -like "v$major.*" } | Select-Object -First 1
    if (-not $release) { throw "nodejs.org에서 Node $major 버전을 찾지 못했다" }

    $ver = $release.version
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
    $file = "node-$ver-$arch.msi"
    $msi = Join-Path $env:TEMP $file

    Write-Host "Node $ver 설치 파일을 받는다."
    Invoke-WebRequest "https://nodejs.org/dist/$ver/$file" -OutFile $msi -UseBasicParsing
    $sums = Invoke-RestMethod "https://nodejs.org/dist/$ver/SHASUMS256.txt"
    $line = $sums -split "`n" | Where-Object { $_.Trim().EndsWith(" $file") } | Select-Object -First 1
    if (-not $line) { throw "체크섬 목록에 $file 이(가) 없다" }
    $expected = ($line.Trim() -split '\s+')[0]
    if ((Get-FileHash $msi -Algorithm SHA256).Hash -ne $expected) {
        Remove-Item $msi
        throw "Node 설치 파일의 체크섬이 맞지 않는다. 다시 실행한다."
    }

    Write-Host '설치 창과 관리자 권한 확인 창이 뜨면 허용한다.'
    $p = Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /passive" -Wait -PassThru
    Remove-Item $msi
    if ($p.ExitCode -notin 0, 3010) { throw "Node 설치 실패 (msiexec exit code $($p.ExitCode))" }
    Update-Path
}

# 1. uv: Python 버전과 백엔드 라이브러리를 관리한다
Write-Step 'uv'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host 'uv가 없어서 설치한다.'
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    Assert-Success 'uv 설치'
    Update-Path
    $env:Path += ";$env:USERPROFILE\.local\bin"
}
uv --version
Assert-Success 'uv 실행'

# 2. Python과 백엔드 라이브러리: backend/.python-version, pyproject.toml, uv.lock 기준
Write-Step 'Python과 백엔드 라이브러리 (uv sync)'
Push-Location backend
try {
    uv sync --locked
    Assert-Success 'uv sync'
} finally {
    Pop-Location
}

# 3. Node.js: frontend/.nvmrc의 메이저 버전
Write-Step 'Node.js'
$nodeWant = (Get-Content frontend\.nvmrc -TotalCount 1).Trim()
$nodeHave = $null
if (Get-Command node -ErrorAction SilentlyContinue) {
    $nodeHave = (node --version).TrimStart('v').Split('.')[0]
}
if (-not $nodeHave) {
    Install-Node $nodeWant
    node --version
    Assert-Success 'Node 실행'
} elseif ($nodeHave -ne $nodeWant) {
    # 다른 프로젝트가 지금 버전을 쓰고 있을 수 있어서 자동으로 바꾸지 않는다
    $todo += "Node $nodeHave 이(가) 설치돼 있다. https://nodejs.org 에서 Node $nodeWant 을(를) 설치한 뒤 다시 실행한다."
} else {
    node --version
}

# 4. 프론트 라이브러리: frontend/package-lock.json 기준
Write-Step '프론트 라이브러리 (npm ci)'
if (Test-Path frontend\package-lock.json) {
    Push-Location frontend
    try {
        npm ci
        Assert-Success 'npm ci'
    } finally {
        Pop-Location
    }
} else {
    Write-Host '아직 package-lock.json이 없어서 건너뛴다.'
}

# 5. 설정 파일
Write-Step '.env'
if (Test-Path .env) {
    Write-Host '.env가 이미 있어서 그대로 둔다.'
} else {
    Copy-Item .env.example .env
    Write-Host '.env.example을 복사해서 .env를 만들었다.'
}

# 6. 개발용 DB: docker-compose.yml의 PostgreSQL
Write-Step '개발용 DB (Docker)'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    $todo += 'Docker Desktop을 설치하고 재부팅한다: https://docs.docker.com/desktop/setup/install/windows-install/'
} else {
    cmd /c 'docker info >nul 2>&1'
    if ($LASTEXITCODE -ne 0) {
        $todo += 'Docker Desktop을 켜고 엔진이 뜰 때까지 기다린 뒤 다시 실행한다.'
    } else {
        docker compose up -d
        Assert-Success 'docker compose up'
    }
}

Write-Step '결과'
if ($todo.Count -eq 0) {
    Write-Host '준비가 끝났다.' -ForegroundColor Green
} else {
    Write-Host '직접 해야 할 일:' -ForegroundColor Yellow
    $todo | ForEach-Object { Write-Host "- $_" }
}
