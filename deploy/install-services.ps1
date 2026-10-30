# FastAPI를 Windows 서비스 konnect-api로 등록한다(최초 1회, base 명세 3-4절, 결정 기록 2026-10-12-fastapi-winsw-service.md).
# 먼저 저장소를 가진 계정으로 setup.ps1을 돌려 backend\.venv와 .env를 만든다. 그 뒤 관리자 PowerShell에서 저장소 최상위에서
#   powershell -ExecutionPolicy Bypass -File .\deploy\install-services.ps1 -User alumni
# 계정을 물으면 .\alumni 와 그 비밀번호를 넣고, 서비스로 로그온 권한을 물으면 y를 누른다.
# 다시 등록하려면 deploy\konnect-api.exe uninstall 뒤 다시 실행한다.
#Requires -RunAsAdministrator
param([Parameter(Mandatory)][string]$User)   # 저장소를 가진 계정. 서비스가 이 계정으로 돌고, 이 계정이 deploy.ps1을 돌린다

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Windows PowerShell 5.1에서 다운로드가 느려지는 것을 막는다
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$name = 'konnect-api'
$exe = Join-Path $PSScriptRoot "$name.exe"   # konnect-api.xml과 같은 폴더, 같은 이름이어야 한다
$logDir = 'C:\konnect-logs\api'               # konnect-api.xml의 logpath와 같아야 한다

function Assert-Success($what) {
    if ($LASTEXITCODE -ne 0) { throw "$what 실패 (exit code $LASTEXITCODE)" }
}

# 없는 계정이면 여기서 멈춘다
$sid = (New-Object Security.Principal.NTAccount $User).Translate([Security.Principal.SecurityIdentifier]).Value

# 1. WinSW. 릴리스에 체크섬이 없어서 2026-10-29에 받은 파일의 SHA256으로 고정한다
if (-not (Test-Path $exe)) {
    Invoke-WebRequest 'https://github.com/winsw/winsw/releases/download/v2.12.0/WinSW.NET461.exe' -OutFile $exe -UseBasicParsing
}
if ((Get-FileHash $exe -Algorithm SHA256).Hash -ne 'b5066b7bbdfba1293e5d15cda3caaea88fbeab35bd5b38c41c913d492aadfc4f') {
    Remove-Item $exe
    throw 'WinSW의 체크섬이 맞지 않는다.'
}

# 2. 서비스 등록
& $exe install /p
Assert-Success '서비스 등록'
# 계정을 비워 두면 LocalSystem으로 등록된다. 그러면 $User가 고칠 수 있는 코드가 SYSTEM 권한으로 돌므로 지운다
# 이름 끝만 보면 같은 이름의 도메인 계정도 통과하므로 SID로 비교한다. LookupAccountName은 .\를 몰라 컴퓨터 이름으로 바꾼다
$account = (Get-CimInstance Win32_Service -Filter "Name='$name'").StartName
$same = try {
    (New-Object Security.Principal.NTAccount ($account -replace '^\.\\', "$env:COMPUTERNAME\")).Translate([Security.Principal.SecurityIdentifier]).Value -eq $sid
} catch { $false }
if (-not $same) {
    & $exe uninstall
    throw "서비스 계정이 $account(으)로 등록돼서 지웠다. 계정을 .\$User 로 넣어 다시 실행한다."
}

# 3. $User가 관리자 창 없이 이 서비스 하나만 켜고 끌 수 있게 한다(deploy.ps1의 재시작).
#    CC LC SW LO RC는 상태·설정 보기, RP WP는 켜기·끄기다. 설정 바꾸기·지우기·권한 바꾸기는 주지 않는다
$sd = (sc.exe sdshow $name | Where-Object { $_ }) -join ''
Assert-Success 'sc sdshow'
if ($sd -notlike "*;$sid)*") {
    $ace = "(A;;CCLCSWRPWPLORC;;;$sid)"
    $i = $sd.IndexOf('S:')   # 감사 목록(S:) 앞, 허용 목록(D:)의 끝에 넣는다
    $sd = if ($i -ge 0) { $sd.Insert($i, $ace) } else { $sd + $ace }
    sc.exe sdset $name $sd
    Assert-Success 'sc sdset'
}

# 4. 기록 폴더. 접속 기록의 주소에 한 번 쓰는 링크 토큰 등이 남으므로 C:\에서 물려받는 Users 읽기를 끊고
#    서비스 계정(쓰기)과 Administrators·SYSTEM만 둔다. 이름이 언어마다 달라 SID로 쓴다.
#    다른 계정이 미리 만든 폴더면 그 계정이 권한을 다시 바꿀 수 있으므로 멈춘다
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
foreach ($d in (Split-Path $logDir), $logDir) {
    New-Item -ItemType Directory -Force $d | Out-Null
    if ((Get-Acl $d).GetOwner([Security.Principal.SecurityIdentifier]).Value -notin 'S-1-5-32-544', 'S-1-5-18', $me, $sid) {
        throw "$d 의 소유자가 다른 계정이다. 폴더를 확인해 지운 뒤 다시 실행한다."
    }
}
icacls $logDir /reset /T /Q | Out-Null   # 따로 넣어 둔 권한을 지운다
Assert-Success 'icacls reset'
icacls $logDir /inheritance:r /grant:r "${User}:(OI)(CI)M" '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' | Out-Null
Assert-Success 'icacls'

# 비밀번호가 틀렸으면 여기서 로그온 실패로 멈춘다
Start-Service $name
Write-Host "등록이 끝났다. 이제 $User 계정으로 deploy\deploy.ps1을 돌린다." -ForegroundColor Green
