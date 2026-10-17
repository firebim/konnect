"""학교 사이트로 가는 모든 요청이 지나는 곳(collect 명세 4-2절).

GET만 보내고 쿠키·로그인·폼 제출은 하지 않는다. 호스트마다 robots.txt를 먼저 확인하고,
같은 호스트 3초·전체 1초 간격을 요청 시작 시각 기준으로 지키고, 요청 수 상한을 둔다.
429·403·차단 안내에서 멈추고 그 상태를 state 폴더에 파일로 남겨 다음 실행도 지킨다.
리다이렉트는 한 단계씩 같은 검사를 하며 따라가고, 연결 끊김과 5xx만 한 번 다시 보낸다(9절).
"""

import math
import re
import ssl
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser

import httpx

UA_TOKEN = "konnect-crawler"
HOST_GAP = 3.0  # 같은 호스트 간격(초)
ANY_GAP = 1.0  # 전체 간격(초)
KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 +9시간이다.
WARNING_PATH = "security/warning.do"  # 학교의 "웹서비스 차단 안내" 페이지(docs/recon/categories.md)
MAX_403_HOSTS = 3  # 한 실행에서 403 호스트가 이만큼 생기면 전체를 멈춘다(정찰 규칙, docs/recon/REPORT.md 90줄).
MAX_REDIRECTS = 5  # robots.txt 표준(RFC 9309 2.3.1.2)이 따라가라고 하는 횟수. 일반 주소도 같게 둔다.
TIMEOUT = 20.0  # 응답 대기(초). 연결·읽기 단계마다 따로 잰다. httpx 기본값은 5초다.
RETRY_ERRORS = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)  # 연결 끊김
SCHOOL_DOMAIN = "kookmin.ac.kr"
# 요청하지 않는 학교 호스트: 정찰 때 요청하지 않은 로그인 시스템(docs/recon/REPORT.md 33·61줄, 학교 SSO 로그인은
# 범위 밖)과 이 서비스를 돌리는 서버 kitri(크롤러가 서버 자신을 요청하지 않게).
BLOCKED_HOSTS = {
    f"{name}.{SCHOOL_DOMAIN}" for name in ("portal", "ecampus", "ktis", "sugang", "sess", "intern", "kitri")
}


class StopCrawl(Exception):
    """실행을 멈춰야 하는 일. 이유를 메시지에 담는다."""


class SkipHost(Exception):
    """이 호스트만 건너뛰고 다른 호스트는 계속 요청한다(403, TLS 인증서 검증 실패).
    리다이렉트 중이면 처음 주소가 아니라 이동한 곳의 호스트 이야기다. 부르는 쪽은 그 게시판만 건너뛴다."""


class Fetcher:
    def __init__(
        self,
        contact,
        state_dir,
        limit=500,
        transport=None,
        clock=time.monotonic,
        sleep=time.sleep,
        today=lambda: datetime.now(KST).date(),
        domain=SCHOOL_DOMAIN,
        max_seconds=math.inf,
    ):
        """contact: `.env`의 CRAWLER_CONTACT. state_dir: `<KONNECT_DATA_DIR>/state`.
        limit: 이 실행의 요청 수 상한(robots.txt 포함). domain: 요청해도 되는 도메인(시험에서만 바꾼다).
        max_seconds: 이 실행의 시간 상한. 끝나지 않는 실행이 잠금 파일로 다음 실행을 막지 않게 한다."""
        if not contact:
            raise ValueError("CRAWLER_CONTACT가 비어 있다. User-Agent에 팀 연락 메일을 넣어야 한다.")
        self.state = Path(state_dir)
        self.today = today
        self.stopped = None  # 이 실행을 멈춘 이유. 상태 파일을 못 써도 이 실행은 멈춘다.
        self.skipped = {}  # 이 실행에서 건너뛰는 호스트와 이유(403, TLS 인증서 검증 실패)
        self.refused = []  # get이 None을 돌려준 주소와 이유. 실행 기록에 남겨 주소가 옮겨 간 게시판을 알아챈다.
        self.robots_down = {}  # robots.txt가 5xx였던 출처와 그 응답
        self.hosts_403 = 0
        # 글자를 제한해 호스트 이름을 상태 파일 이름(stop-403-<호스트>.txt)에 그대로 써도 안전하게 한다.
        self.school_host = re.compile(rf"([a-z0-9-]+[.])*{re.escape(domain)}")
        self.client = httpx.Client(
            headers={"User-Agent": f"{UA_TOKEN} (Kookmin University student project; contact: {contact})"},
            transport=transport,
            timeout=TIMEOUT,
            event_hooks={"response": [self._check_warning]},
        )
        self.limit = limit
        self.count = 0
        self.clock, self.sleep = clock, sleep
        self.deadline = clock() + max_seconds
        self.last_any = -math.inf
        self.last_host = {}
        self.robots = {}

    def get(self, url):
        """url을 받는다. 리다이렉트는 이동할 주소마다 처음부터 같은 검사를 하며 따라가고 마지막 응답을 돌려준다.
        학교 밖·IP 주소·로그인 시스템 호스트, robots.txt로 막힌 주소, 계정 정보가 든 주소면 (리다이렉트 중이어도)
        요청하지 않고 None을 돌려주고, 주소와 이유를 self.refused에 남긴다.

        전체를 멈출 일(429, 차단 안내, 403 호스트 3개, 요청 수 상한, 실행 시간 상한)이면 StopCrawl, 이 호스트만
        멈출 일(403, TLS 인증서 검증 실패)이면 SkipHost를 낸다. 다시 보내도 안 된 연결 오류, 5번 넘는 리다이렉트
        (httpx.TooManyRedirects) 같은 httpx 예외는 그대로 밖으로 나간다. robots.txt가 5xx였던 출처의 주소도
        None이 아니라 httpx.HTTPStatusError다. 잠깐의 실패라서 부르는 쪽이 다음 실행에서 다시 보게 한다.
        """
        return self._follow(url)

    def _follow(self, url, robots_for=None):
        """robots_for: robots.txt를 읽는 중이면 그 출처. 그때는 robots 검사 대신 이동할 곳을 제한한다."""
        # httpx는 리다이렉트를 자동으로 따라가지 않는다. 이동할 주소도 첫 주소와 같은 검사를 거친다(4-2절).
        for _ in range(MAX_REDIRECTS + 1):
            # httpx가 실제로 서버에 보낼 모양(`..` 정리, `#` 뒤 빼기)으로 robots.txt도 검사한다.
            url = httpx.URL(url).copy_with(fragment=None)
            if WARNING_PATH in str(url):  # robots.txt보다 먼저 본다. 차단한 호스트에는 아무것도 요청하지 않는다.
                raise self._stop_all("stop-warning.txt", f"차단 안내 주소: {url}")
            if (
                url.scheme not in ("http", "https")
                or url.port is not None  # httpx는 80·443을 None으로 둔다. 다른 포트는 서버의 다른 서비스다.
                or url.host in BLOCKED_HOSTS
                or not self.school_host.fullmatch(url.host)
            ):
                # 학교 서버가 보낸 이동이나 목록의 링크가 학교 밖·서버 내부·로그인 화면을 가리킬 수 있다.
                return self._refuse(url, "학교 밖·로그인 호스트이거나 http(s) 기본 포트가 아님")
            if url.userinfo:
                return self._refuse(url, "주소에 계정 정보가 있음")  # 있으면 httpx가 로그인 헤더를 보낸다.
            origin = f"{url.scheme}://{url.netloc.decode()}"
            if robots_for is None:
                if origin not in self.robots:
                    self.robots[origin] = self._read_robots(origin)
                if not self.robots[origin].can_fetch(UA_TOKEN, str(url)):
                    if down := self.robots_down.get(origin):
                        # None이면 부르는 쪽이 영구 금지로 보고 그 글을 다시 받지 않는다. 5xx처럼 다음 실행에서 다시 본다.
                        raise httpx.HTTPStatusError(
                            f"robots.txt 응답 {down.status_code}: {origin}", request=down.request, response=down
                        )
                    return self._refuse(url, "robots.txt로 막힘")
            elif origin != robots_for and url.path != "/robots.txt":
                # robots.txt는 언제나 받아도 되지만(RFC 9309 2.2.2) 다른 출처의 다른 주소는 그 출처의 검사가 필요하다.
                return self._refuse(url, "robots.txt가 다른 출처의 다른 주소로 이동")
            try:
                r = self._send(url)
            except (httpx.InvalidURL, UnicodeError) as e:
                # Location이 mailto:·javascript:처럼 호스트가 없는 주소(InvalidURL)거나 잘못된 국제 도메인(xn--,
                # idna.IDNAError는 UnicodeError)이면 httpx가 다음 주소를 만들다 낸다. InvalidURL은 HTTPError가 아니라서
                # 부르는 쪽이 잡지 못하고 실행 전체가 끝난다. 차단 안내 검사는 그 전에 _check_warning이 했다.
                # ValueError 전체를 잡지 않는다. 요청 중의 다른 오류가 "풀 수 없는 주소"로 바뀌면 그 글이 영구 건너뜀이 된다.
                return self._refuse(url, f"풀 수 없는 주소로 이동({e})")
            if not r.has_redirect_location:
                return r
            url = r.next_request.url  # httpx가 Location을 현재 주소 기준으로 풀어 둔 것
        raise httpx.TooManyRedirects(f"리다이렉트가 {MAX_REDIRECTS}번을 넘음: {url}")

    def _refuse(self, url, why):
        self.refused.append(f"{why}: {url.copy_with(userinfo=b'')}")  # 계정 정보는 기록에 남기지 않는다.

    def _read_robots(self, origin):
        # robots.txt의 이동은 같은 출처 안이거나 다른 출처의 /robots.txt일 때만 따라간다(RFC 9309 2.3.1.2).
        try:
            r = self._follow(origin + "/robots.txt", robots_for=origin)
        except httpx.TooManyRedirects:
            r = None
        status = 0 if r is None else r.status_code  # 0: 따라가지 않는 곳으로 이동했거나 이동이 너무 많음
        # 상태 코드 처리는 urllib.robotparser의 read()와 같다(403·429는 _send에서 멈춘다).
        # 5xx처럼 모르는 응답은 막힌 것으로 본다.
        if status == 200:
            lines = r.text.lstrip("\ufeff").splitlines()  # BOM이 남으면 첫 줄 User-agent를 못 읽는다.
        elif 400 <= status < 500 and status != 401:
            lines = []  # robots.txt가 없으면 모두 허용
        else:
            if status >= 500:
                self.robots_down[origin] = r  # 이 실행에서는 다시 받지 않고 그 출처를 막힌 것으로 본다(RFC 9309 2.3.1.4).
            lines = ["User-agent: *", "Disallow: /"]
        robots = RobotFileParser()
        robots.parse(lines)
        return robots

    def _send(self, url):
        """연결 끊김과 5xx만 한 번 더 보낸다(9절). 다시 보낼 때도 간격·상한·멈춤 검사를 그대로 거친다."""
        try:
            r = self._send_once(url)
            if r.status_code < 500:
                return r
        except RETRY_ERRORS:
            pass  # except 밖에서 다시 보내야 두 번째 오류에 첫 오류가 __context__로 붙지 않는다(TLS 판정).
        return self._send_once(url)

    def _send_once(self, url):
        host = httpx.URL(url).host
        if self.stopped:
            raise StopCrawl(self.stopped)
        if host in self.skipped:
            raise SkipHost(self.skipped[host])
        # 상태 파일은 요청마다 다시 본다. 사람이 파일을 지우면 그때부터 풀린다.
        for name in ("stop-warning.txt", "stop-many-403.txt", f"stop-429-{self.today()}.txt"):
            if (self.state / name).exists():
                raise StopCrawl(f"멈춤 상태: {self.state / name}")
        host_stop = self.state / f"stop-403-{host}.txt"
        if host_stop.exists():
            raise SkipHost(f"멈춤 상태: {host_stop}")
        if self.count >= self.limit:
            raise StopCrawl(f"요청 수 상한 {self.limit}건에 닿음")
        wait = max(self.last_host.get(host, -math.inf) + HOST_GAP, self.last_any + ANY_GAP) - self.clock()
        if wait > 0:
            self.sleep(wait)
        # 간격을 기다린 뒤에 본다. 상한이 지나면 새 요청을 시작하지 않지만, 이미 보낸 요청 하나가 늘어지는 것은 막지
        # 못한다(대기 20초는 읽기마다 잰다). 요청 하나의 상한은 포스터·첨부 받기 작업에서 넣는다.
        if self.clock() >= self.deadline:
            raise StopCrawl("실행 시간 상한에 닿음")
        self.last_any = self.last_host[host] = self.clock()
        self.count += 1
        self.client.cookies.clear()  # httpx는 받은 쿠키를 저장해 다음 요청에 보내므로 매번 비운다.
        try:
            r = self.client.get(url)
        except httpx.ConnectError as e:
            # httpcore가 `raise ... from None`을 해서 ssl 오류는 __cause__가 아니라 __context__에 남는다.
            # 처음 만나는 OSError가 진짜 원인이다. 더 따라가면 앞서 처리하던 다른 호스트의 오류까지 간다.
            cause = e
            while cause is not None and not isinstance(cause, OSError):
                cause = cause.__cause__ or cause.__context__
            if isinstance(cause, ssl.SSLCertVerificationError):
                self.skipped[host] = f"{host}: TLS 인증서 검증 실패"  # 검증을 끄지 않고 이 실행에서만 건너뛴다.
                raise SkipHost(self.skipped[host]) from e
            raise
        if r.status_code == 429:
            raise self._stop_all(f"stop-429-{self.today()}.txt", f"429: {url}")
        if r.status_code == 403:
            self.skipped[host] = self._save_stop(host_stop.name, f"403: {url}")
            self.hosts_403 += 1
            if self.hosts_403 >= MAX_403_HOSTS:
                raise self._stop_all(
                    "stop-many-403.txt", f"이 실행에서 403 호스트가 {self.hosts_403}개다. 학교가 IP를 막았을 수 있다."
                )
            raise SkipHost(self.skipped[host])
        return r

    def _check_warning(self, r):
        # httpx가 Location을 풀기 전에 불린다. 풀 수 없는 Location(httpx 오류)이어도 차단 안내면 멈춘다.
        if WARNING_PATH in r.headers.get("location", ""):
            raise self._stop_all("stop-warning.txt", f"차단 안내로 이동: {r.request.url} -> {r.headers['location']}")

    def _stop_all(self, name, reason):
        self.stopped = self._save_stop(name, reason)
        return StopCrawl(self.stopped)

    def _save_stop(self, name, reason):
        """멈춤 상태 파일을 남기고 알릴 문장을 돌려준다. 파일을 못 써도 멈춤은 self에 남는다."""
        try:
            self.state.mkdir(parents=True, exist_ok=True)
            (self.state / name).write_text(reason + "\n", encoding="utf-8")
        except OSError as e:
            return f"{reason} (상태 파일 {self.state / name}을 쓰지 못함: {e})"
        return f"{reason} (상태 파일 {self.state / name})"
