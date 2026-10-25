"""학교 사이트로 가는 모든 요청이 지나는 곳. 규칙은 바꾸지 않는다(AGENTS.md 크롤링, collect 명세 4-2절).

GET만 보내고 쿠키를 쓰지 않는다. 학교 도메인만 요청하고, 출처마다 robots.txt를 먼저 본다. 같은 호스트 3초·전체 1초
간격, 요청 수·실행 시간 상한을 둔다. 429·403·차단 안내에서 멈추고 state/에 파일로 남겨 다음 실행도 지킨다(사람이 지우면
풀린다). 응답 코드가 403이 아니어도 내용이 '403 Forbidden' 안내 화면이면 403으로 본다. 리다이렉트는 한 단계씩 같은 검사를
하며 따라가고, 연결 끊김·5xx만 한 번 다시 보낸다. 압축하지 않은 응답만 받아 크기 상한을 그대로 잰다.
"""

import math
import re
import ssl
import time
import zlib
from datetime import datetime
from pathlib import Path
from urllib.robotparser import RobotFileParser

import httpx

from konnect.pipeline.common import KST

UA = "konnect-crawler"
HOST_GAP, ANY_GAP = 3.0, 1.0  # 같은 호스트·전체 간격(초)
DOMAIN = "kookmin.ac.kr"
# 요청하지 않는 학교 호스트: 로그인 시스템(학교 SSO는 범위 밖)과 이 서비스를 돌리는 서버
BLOCKED = {f"{h}.{DOMAIN}" for h in ("portal", "ecampus", "ktis", "sugang", "sess", "intern", "kitri")}
WARNING = "security/warning.do"  # 학교의 '웹서비스 차단 안내' 페이지
FORBIDDEN = re.compile(rb"<title>\s*403 Forbidden", re.I)  # 응답 코드는 다른데 내용이 403 안내인 화면(10/24 LINC)
MAX_403 = 3  # 한 실행에서 403 호스트가 이만큼이면 학교가 IP를 막았을 수 있어 전체를 멈춘다
MAX_REDIRECTS = 5
MAX_BYTES = 20 * 1024 * 1024  # 응답 하나의 크기 상한
REQUEST_SECONDS = 60.0  # 요청 하나의 전체 시간 상한
RETRY = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)


class StopCrawl(Exception):
    """이 실행을 멈춰야 한다(429, 차단 안내, 403 호스트 여럿, 상한)."""


class SkipHost(Exception):
    """이 호스트만 건너뛴다(403, TLS 인증서 검증 실패)."""


class Fetcher:
    def __init__(self, contact, state_dir, limit=500, max_seconds=math.inf, transport=None,
                 clock=time.monotonic, sleep=time.sleep, domain=DOMAIN):
        if not contact:
            raise ValueError("CRAWLER_CONTACT가 비어 있다. User-Agent에 팀 연락 메일을 넣어야 한다.")
        self.state, self.limit, self.count = Path(state_dir), limit, 0
        self.clock, self.sleep, self.deadline = clock, sleep, clock() + max_seconds
        self.school = re.compile(rf"([a-z0-9-]+\.)*{re.escape(domain)}")
        self.client = httpx.Client(
            headers={"User-Agent": f"{UA} (Kookmin University student project; contact: {contact})",
                     "Accept-Encoding": "identity"},
            transport=transport, timeout=20.0,
        )
        self.last_any, self.last_host, self.robots = -math.inf, {}, {}
        self.skipped, self.refused, self.hosts_403 = {}, [], 0

    def get(self, url, same_origin=False):
        """마지막 응답, 요청하지 않는 주소면 None(이유는 self.refused). same_origin이면 다른 출처로 따라가지 않는다."""
        first = None
        for _ in range(MAX_REDIRECTS + 1):
            url = httpx.URL(url).copy_with(fragment=None)
            if WARNING in str(url):
                raise self._stop("stop-warning.txt", f"차단 안내 주소: {url}")
            if url.scheme not in ("http", "https") or url.port or url.userinfo or url.host in BLOCKED \
                    or not self.school.fullmatch(url.host):
                return self._refuse(url, "학교 밖·로그인 호스트·계정 정보·다른 포트")
            origin = f"{url.scheme}://{url.host}"
            first = first or origin
            if same_origin and origin != first:
                return self._refuse(url, "첫 주소와 다른 출처로 이동")
            if origin not in self.robots:
                self.robots[origin] = self._robots(origin)
            if not _allowed(self.robots[origin], url):
                return self._refuse(url, "robots.txt로 막힘")
            try:
                r = self._send(url)
            except (httpx.InvalidURL, UnicodeError) as e:  # mailto: 같은 곳으로 이동
                return self._refuse(url, f"풀 수 없는 주소({e})")
            if not r.has_redirect_location:
                return r
            if WARNING in r.headers.get("location", ""):
                raise self._stop("stop-warning.txt", f"차단 안내로 이동: {url}")
            url = r.next_request.url
        raise httpx.TooManyRedirects(f"리다이렉트가 {MAX_REDIRECTS}번을 넘음: {url}")

    def _robots(self, origin):
        """robots.txt가 없으면(4xx) 모두 허용, 받지 못하면(5xx·이동 실패) 모두 막음."""
        try:
            r = self._send(httpx.URL(origin + "/robots.txt"))
            status = r.status_code
        except (httpx.HTTPError, ValueError):
            status = 0
        robots = RobotFileParser()
        if status == 200:
            robots.parse(r.text.lstrip("﻿").splitlines())
        else:
            robots.parse([] if 400 <= status < 500 and status != 401 else ["User-agent: *", "Disallow: /"])
        return robots

    def _send(self, url):
        try:
            r = self._once(url)
            if r.status_code < 500:
                return r
        except RETRY:
            pass
        return self._once(url)

    def _once(self, url):
        host = url.host
        for name in ("stop-warning.txt", "stop-many-403.txt", f"stop-429-{datetime.now(KST).date()}.txt"):
            if (self.state / name).exists():
                raise StopCrawl(f"멈춤 상태: {self.state / name}")
        if host in self.skipped or (self.state / f"stop-403-{host}.txt").exists():
            raise SkipHost(self.skipped.get(host) or f"멈춤 상태: stop-403-{host}.txt")
        if self.count >= self.limit:
            raise StopCrawl(f"요청 수 상한 {self.limit}건에 닿음")
        wait = max(self.last_host.get(host, -math.inf) + HOST_GAP, self.last_any + ANY_GAP) - self.clock()
        if wait > 0:
            self.sleep(wait)
        if self.clock() >= self.deadline:
            raise StopCrawl("실행 시간 상한에 닿음")
        self.last_any = self.last_host[host] = self.clock()
        self.count += 1
        self.client.cookies.clear()
        try:
            r = self.client.send(self.client.build_request("GET", url), stream=True)
        except httpx.ConnectError as e:
            if isinstance(e.__context__, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(e):
                self.skipped[host] = f"{host}: TLS 인증서 검증 실패"  # 검증을 끄지 않는다
                raise SkipHost(self.skipped[host]) from e
            raise
        try:
            if r.status_code == 429:
                raise self._stop(f"stop-429-{datetime.now(KST).date()}.txt", f"429: {url}")
            if r.status_code != 403:
                body = bytearray()
                for chunk in r.iter_raw():
                    body += chunk
                    if len(body) > MAX_BYTES or self.clock() > self.last_any + REQUEST_SECONDS:
                        raise ValueError(f"응답이 크기·시간 상한을 넘음: {url}")
                if r.headers.get("content-encoding", "identity").lower() in ("gzip", "deflate"):
                    # 압축하지 말라고 했는데도 압축해 보낸 응답. 상한만큼만 푼다(압축 폭탄)
                    z = zlib.decompressobj(47)  # gzip·zlib 머리를 알아서 읽는다
                    body = z.decompress(bytes(body), MAX_BYTES + 1)
                    if len(body) > MAX_BYTES:
                        raise ValueError(f"푼 응답이 크기 상한을 넘음: {url}")
                r._content = bytes(body)
            if r.status_code == 403 or FORBIDDEN.search(r.content[:2000]):
                self.skipped[host] = self._save(f"stop-403-{host}.txt", f"403: {url}")
                self.hosts_403 += 1
                if self.hosts_403 >= MAX_403:
                    raise self._stop("stop-many-403.txt", f"403 호스트가 {self.hosts_403}개다. 학교가 IP를 막았을 수 있다")
                raise SkipHost(self.skipped[host])
        finally:
            r.close()
        return r

    def _refuse(self, url, why):
        self.refused.append(f"{why}: {url.copy_with(userinfo=b'')}")

    def _stop(self, name, reason):
        return StopCrawl(self._save(name, reason))

    def _save(self, name, reason):
        try:
            self.state.mkdir(parents=True, exist_ok=True)
            (self.state / name).write_text(reason + "\n", encoding="utf-8")
        except OSError:
            pass
        return f"{reason} (state/{name})"


def _allowed(robots, url):
    """쿼리가 있으면 '?'를 %3F로 바꾼 주소로도 묻고 둘 중 하나라도 막으면 막는다(Python robotparser의 쿼리 규칙 문제)."""
    s = str(url)
    return robots.can_fetch(UA, s) and (not url.query or robots.can_fetch(UA, s.replace("?", "%3F", 1)))
