"""학교 사이트로 가는 모든 요청이 지나는 곳(collect 명세 4-2절).

GET만 보내고 쿠키·로그인·폼 제출은 하지 않는다. 호스트마다 robots.txt를 먼저 확인하고,
같은 호스트 3초·전체 1초 간격을 요청 시작 시각 기준으로 지키고, 요청 수 상한을 둔다.
429·403·차단 안내에서 멈추고 그 상태를 state 폴더에 파일로 남겨 다음 실행도 지킨다.
"""

import math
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


class StopCrawl(Exception):
    """실행을 멈춰야 하는 일. 이유를 메시지에 담는다."""


class SkipHost(Exception):
    """이 호스트만 건너뛰고 다른 호스트는 계속 요청한다(403, TLS 인증서 검증 실패)."""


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
    ):
        """contact: `.env`의 CRAWLER_CONTACT. state_dir: `<KONNECT_DATA_DIR>/state`.
        limit: 이 실행의 요청 수 상한(robots.txt 포함)."""
        if not contact:
            raise ValueError("CRAWLER_CONTACT가 비어 있다. User-Agent에 팀 연락 메일을 넣어야 한다.")
        self.state = Path(state_dir)
        self.today = today
        self.tls_failed = set()  # 이 실행에서만 건너뛰는 호스트. 파일로 남기지 않는다.
        self.client = httpx.Client(
            headers={"User-Agent": f"{UA_TOKEN} (Kookmin University student project; contact: {contact})"},
            transport=transport,
        )
        self.limit = limit
        self.count = 0
        self.clock, self.sleep = clock, sleep
        self.last_any = -math.inf
        self.last_host = {}
        self.robots = {}

    def get(self, url):
        """url을 받는다. robots.txt로 막혔거나 계정 정보가 든 주소면 요청하지 않고 None을 돌려준다.

        전체를 멈출 일(429, 차단 안내, 요청 수 상한)이면 StopCrawl, 이 호스트만 멈출 일(403, TLS
        인증서 검증 실패)이면 SkipHost를 낸다. 연결 오류 같은 httpx 예외는 그대로 밖으로 나간다.
        """
        # httpx가 실제로 서버에 보낼 모양(`..` 정리, `#` 뒤 빼기)으로 robots.txt도 검사한다.
        url = httpx.URL(url).copy_with(fragment=None)
        if url.userinfo:
            return None  # 주소에 계정 정보가 있으면 httpx가 로그인 헤더를 보낸다.
        origin = f"{url.scheme}://{url.netloc.decode()}"
        if origin not in self.robots:
            self.robots[origin] = self._read_robots(origin)
        if not self.robots[origin].can_fetch(UA_TOKEN, str(url)):
            return None
        return self._send(url)

    def _read_robots(self, origin):
        r = self._send(origin + "/robots.txt")
        # 상태 코드 처리는 urllib.robotparser의 read()와 같다(403·429는 _send에서 멈춘다).
        # 5xx처럼 모르는 응답은 막힌 것으로 본다.
        if r.status_code == 200:
            lines = r.text.lstrip("\ufeff").splitlines()  # BOM이 남으면 첫 줄 User-agent를 못 읽는다.
        elif 400 <= r.status_code < 500 and r.status_code != 401:
            lines = []  # robots.txt가 없으면 모두 허용
        else:
            lines = ["User-agent: *", "Disallow: /"]
        robots = RobotFileParser()
        robots.parse(lines)
        return robots

    def _send(self, url):
        host = httpx.URL(url).host
        # 상태 파일은 요청마다 다시 본다. 사람이 파일을 지우면 그때부터 풀린다.
        for name in ("stop-warning.txt", f"stop-429-{self.today()}.txt"):
            if (self.state / name).exists():
                raise StopCrawl(f"멈춤 상태: {self.state / name}")
        host_stop = self.state / f"stop-403-{host}.txt"
        if host_stop.exists():
            raise SkipHost(f"멈춤 상태: {host_stop}")
        if host in self.tls_failed:
            raise SkipHost(f"{host}: 이 실행에서 TLS 인증서 검증 실패")
        if WARNING_PATH in str(url):
            raise StopCrawl(self._save_stop("stop-warning.txt", f"차단 안내 주소: {url}"))
        if self.count >= self.limit:
            raise StopCrawl(f"요청 수 상한 {self.limit}건에 닿음")
        wait = max(self.last_host.get(host, -math.inf) + HOST_GAP, self.last_any + ANY_GAP) - self.clock()
        if wait > 0:
            self.sleep(wait)
        self.last_any = self.last_host[host] = self.clock()
        self.count += 1
        self.client.cookies.clear()  # httpx는 받은 쿠키를 저장해 다음 요청에 보내므로 매번 비운다.
        try:
            r = self.client.get(url)
        except httpx.ConnectError as e:
            # 인증서 오류는 httpx.ConnectError ← httpcore.ConnectError ← ssl 오류 순으로 감싸져 온다.
            cause = e.__cause__
            while cause and not isinstance(cause, ssl.SSLCertVerificationError):
                cause = cause.__cause__
            if cause:
                self.tls_failed.add(host)  # 검증을 끄지 않고 건너뛴다.
                raise SkipHost(f"{host}: TLS 인증서 검증 실패") from e
            raise
        if r.status_code == 429:
            raise StopCrawl(self._save_stop(f"stop-429-{self.today()}.txt", f"429: {url}"))
        if r.status_code == 403:
            raise SkipHost(self._save_stop(host_stop.name, f"403: {url}"))
        return r

    def _save_stop(self, name, reason):
        """멈춤 상태 파일을 남기고 알릴 문장을 돌려준다."""
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / name).write_text(reason + "\n", encoding="utf-8")
        return f"{reason} (상태 파일 {self.state / name})"
