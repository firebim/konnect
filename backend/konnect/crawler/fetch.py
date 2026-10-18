"""학교 사이트로 가는 모든 요청이 지나는 곳(collect 명세 4-2절).

GET만 보내고 쿠키·로그인·폼 제출은 하지 않는다. 호스트마다 robots.txt를 먼저 확인하고,
같은 호스트 3초·전체 1초 간격을 요청 시작 시각 기준으로 지키고, 요청 수 상한을 둔다.
429·403·차단 안내에서 멈추고 그 상태를 state 폴더에 파일로 남겨 다음 실행도 지킨다.
리다이렉트는 한 단계씩 같은 검사를 하며 따라가고, 연결 끊김과 5xx만 한 번 다시 보낸다(9절).
응답은 나눠 받으며 크기(gzip을 푼 크기)와 요청 하나의 전체 시간에 상한을 둔다.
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
# 응답 하나의 크기 상한(gzip을 푼 크기). 첨부 상한 20MB(4-3절)와 같게 둔다. 첫 수집 상세 1,040건 중 가장 큰 것이 3.4MB다.
MAX_BYTES = 20 * 1024 * 1024
# 요청 하나의 전체 시간 상한(초). TIMEOUT은 읽기 한 번마다 재서, 조금씩 흘리는 응답은 끝나지 않을 수 있다.
REQUEST_SECONDS = 60.0
RETRY_ERRORS = (httpx.NetworkError, httpx.TimeoutException, httpx.RemoteProtocolError)  # 연결 끊김
ROBOTS_BLOCKED = "robots.txt로 막힘"  # refused에 남기는 이유. 이미지 받기는 잠깐일 수 있어 meta.json에 굳히지 않는다.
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


class TooLarge(ValueError):
    """응답이 크기 상한(MAX_BYTES)을 넘었다. 다시 보내도 같으므로 다시 보내지 않는다.
    ValueError라서 collect는 4xx처럼 그 주소만의 일로 본다(상세는 그 글만, 목록 1쪽·RSS는 그 게시판만 실패)."""

    def __init__(self, message, response):
        super().__init__(message)
        self.response = response  # robots.txt였으면 5xx처럼 HTTPStatusError를 낼 때 쓴다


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
        self.robots_down = {}  # robots.txt가 5xx였거나 크기 상한을 넘은 출처와 (이유, 응답)
        self.hosts_403 = 0
        # 글자를 제한해 호스트 이름을 상태 파일 이름(stop-403-<호스트>.txt)에 그대로 써도 안전하게 한다.
        self.school_host = re.compile(rf"([a-z0-9-]+[.])*{re.escape(domain)}")
        self.client = httpx.Client(
            headers={
                "User-Agent": f"{UA_TOKEN} (Kookmin University student project; contact: {contact})",
                # httpx는 설치된 라이브러리로 정한다. brotli 등이 따라 들어와 br·zstd를 받겠다고 알리면, 그렇게 답한
                # 응답이 _read의 '모르는 압축' 검사에 모두 막혀 수집이 실패한다.
                "Accept-Encoding": "gzip, deflate",
            },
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

    def get(self, url, same_origin=False):
        """url을 받는다. 리다이렉트는 이동할 주소마다 처음부터 같은 검사를 하며 따라가고 마지막 응답을 돌려준다.
        same_origin이면 첫 주소와 출처(http(s)·호스트·포트)가 다른 곳으로는 따라가지 않는다(None). 포스터·첨부는 첫 주소만
        출처별 모양 검사(files.py)를 거치기 때문이다. 차단 안내로 이동하면 그래도 전체를 멈춘다(차단 안내 검사가 먼저다).
        학교 밖·IP 주소·로그인 시스템 호스트, robots.txt로 막힌 주소, 계정 정보가 든 주소면 (리다이렉트 중이어도)
        요청하지 않고 None을 돌려주고, 주소와 이유를 self.refused에 남긴다.

        전체를 멈출 일(429, 차단 안내, 403 호스트 3개, 요청 수 상한, 실행 시간 상한)이면 StopCrawl, 이 호스트만
        멈출 일(403, TLS 인증서 검증 실패)이면 SkipHost를 낸다. 다시 보내도 안 된 연결 오류, 5번 넘는 리다이렉트
        (httpx.TooManyRedirects) 같은 httpx 예외는 그대로 밖으로 나간다. robots.txt가 5xx였거나 크기 상한을 넘은 출처의 주소도
        None이 아니라 httpx.HTTPStatusError다. 잠깐의 실패라서 부르는 쪽이 다음 실행에서 다시 보게 한다.
        응답이 크기 상한을 넘으면 TooLarge(다시 보내지 않음), 요청 하나의 시간 상한을 넘으면 httpx.ReadTimeout이다.
        시간 초과는 연결 끊김처럼 한 번 다시 보낸다.
        """
        return self._follow(url, same_origin=same_origin)

    def _follow(self, url, robots_for=None, same_origin=False):
        """robots_for: robots.txt를 읽는 중이면 그 출처. 그때는 robots 검사 대신 이동할 곳을 제한한다."""
        first = None  # 첫 주소의 출처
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
            first = first or origin
            if same_origin and origin != first:
                return self._refuse(url, "첫 주소와 다른 출처(http·호스트·포트)로 이동")
            if robots_for is None:
                if origin not in self.robots:
                    self.robots[origin] = self._read_robots(origin)
                if not _allowed(self.robots[origin], url):
                    if down := self.robots_down.get(origin):
                        # None이면 부르는 쪽이 영구 금지로 보고 그 글을 다시 받지 않는다. 5xx처럼 다음 실행에서 다시 본다.
                        why, resp = down
                        raise httpx.HTTPStatusError(f"{why}: {origin}", request=resp.request, response=resp)
                    return self._refuse(url, ROBOTS_BLOCKED)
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
        except TooLarge as e:
            self.robots_down[origin] = ("robots.txt가 크기 상한을 넘음", e.response)  # 5xx처럼 이 실행에서만 막는다
            r = None
        status = 0 if r is None else r.status_code  # 0: 따라가지 않는 곳으로 이동했거나 이동이 너무 많거나 너무 큼
        # 상태 코드 처리는 urllib.robotparser의 read()와 같다(403·429는 _send에서 멈춘다).
        # 5xx처럼 모르는 응답은 막힌 것으로 본다.
        if status == 200:
            lines = r.text.lstrip("\ufeff").splitlines()  # BOM이 남으면 첫 줄 User-agent를 못 읽는다.
        elif 400 <= status < 500 and status != 401:
            lines = []  # robots.txt가 없으면 모두 허용
        else:
            if status >= 500:
                # 이 실행에서는 다시 받지 않고 그 출처를 막힌 것으로 본다(RFC 9309 2.3.1.4).
                self.robots_down[origin] = (f"robots.txt 응답 {status}", r)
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
        # 간격을 기다린 뒤에 본다. 상한이 지나면 새 요청을 시작하지 않는다. 이미 보낸 요청 하나는 _read가 끊는다.
        if self.clock() >= self.deadline:
            raise StopCrawl("실행 시간 상한에 닿음")
        self.last_any = self.last_host[host] = self.clock()
        self.count += 1
        self.client.cookies.clear()  # httpx는 받은 쿠키를 저장해 다음 요청에 보내므로 매번 비운다.
        try:
            r = self.client.send(self.client.build_request("GET", url), stream=True)  # 본문은 아래 _read가 받는다.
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
        try:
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
            # 429·403은 본문을 받지 않는다. 받다가 시간 상한에 걸리면 다시 보내는 오류가 되어 멈추지 않고 또 요청한다.
            self._read(r, self.last_any + REQUEST_SECONDS)
        finally:
            r.close()  # 연결을 돌려준다. 다 받지 않고 끊었으면 그 연결은 닫힌다.
        return r

    def _read(self, r, until):
        """본문을 나눠 받아 r.content에 넣는다. 크기 상한을 넘으면 TooLarge, until(요청 시작 + REQUEST_SECONDS)이
        지나면 httpx.ReadTimeout을 낸다. 시간과 받은 바이트는 풀기 전 덩어리마다 보고, 크기는 gzip을 푼 크기로도
        잰다. 작은 압축 응답이 풀리며 메모리·디스크를 채우지 않게 한다(압축 폭탄).
        """
        if int(r.headers.get("content-length", 0)) > MAX_BYTES:  # 받기 전에 알 수 있으면 받지 않는다(4-3절).
            raise TooLarge(f"응답 크기 {r.headers['content-length']}바이트가 상한 {MAX_BYTES}바이트를 넘음: {r.url}", r)
        codings = r.headers.get_list("content-encoding", split_commas=True)
        codings = [c for c in codings if c.lower() not in ("", "identity")]
        if len(codings) > 1:
            # 겹마다 약 1,000배로 풀려, httpx가 덩어리 하나를 푸는 동안 상한을 보기 전에 메모리가 수백 MB 찬다.
            raise TooLarge(f"압축이 여러 겹이다({', '.join(codings)}): {r.url}", r)
        if codings and codings[0].lower() not in ("gzip", "deflate"):
            # br·zstd는 라이브러리가 따라 들어오거나 httpx를 올리면 코드 변경 없이 풀리기 시작한다(zstd는 1KB가 32MB
            # 남짓으로 풀린다). 1KB씩 푸는 아래 한도는 gzip·deflate(최대 약 1,030배)에 맞춘 것이다.
            raise TooLarge(f"모르는 압축 방식이다({codings[0]}): {r.url}", r)
        decoder = r._get_content_decoder()  # httpx 내부 함수. Content-Encoding에 맞는 풀개로 iter_bytes도 이것을 쓴다.
        body, got = bytearray(), 0

        def add(chunk):  # 붙이기 전에 잰다
            if len(body) + len(chunk) > MAX_BYTES:
                raise TooLarge(f"응답이 상한 {MAX_BYTES}바이트를 넘음: {r.url}", r)
            body.extend(chunk)

        # 풀기 전 덩어리를 돈다. 풀린 것만 보면 0바이트로 풀리는 조각(빈 deflate 블록)을 계속 보낼 때 아무 검사도 돌지
        # 않는다. iter_raw가 아니라 r.stream을 도는 것은, 만들 때 본문을 미리 읽은 응답(가짜 응답)을 iter_raw가 다시
        # 돌지 못해서다. 압축된 가짜 응답은 content=iter([...])로 만든다. content=<bytes>면 httpx가 만들 때 이미 풀개를
        # 다 써서 DecodingError(inconsistent stream state)가 난다(실제 네트워크 응답과는 관계없다).
        for raw in r.stream:
            got += len(raw)
            # 덩어리가 올 때만 보므로 TIMEOUT(20초)만큼 넘칠 수 있다. 응답 머리(헤더), chunked 응답의 덩어리 크기 줄
            # (확장 칸 포함, 최대 100KB로 본문 한가운데에 온다), chunked 끝부분(trailer)을 받는 동안은 보지 못한다.
            # 받침으로 둘 작업 스케줄러의 '다음 시간 이상 실행되면 중지'(deploy/)는 아직 없고, 손으로 돌리는
            # --first·--test-data에는 그런 받침이 없다.
            if self.clock() > until:
                raise httpx.ReadTimeout(f"요청 하나의 시간 상한 {REQUEST_SECONDS:g}초를 넘음: {r.url}", request=r.request)
            if got > MAX_BYTES:
                raise TooLarge(f"받은 바이트가 상한 {MAX_BYTES}바이트를 넘음: {r.url}", r)
            # 1KB씩 푼다. 덩어리(최대 64KB)를 한 번에 풀면 gzip은 약 1,030배라 상한을 보기 전에 67MB(zlib 버퍼까지
            # 약 150MB)가 메모리에 잡힌다. 1KB씩이면 한 번에 1MB 남짓이다.
            for i in range(0, len(raw), 1024):
                add(decoder.decode(raw[i : i + 1024]))
        add(decoder.flush())
        # 나눠 받은 본문을 응답에 넣는 공개 방법이 없다. httpx의 r.read()도 이 칸에 넣는다. bytes로 한 번 더 복사하므로
        # 끝 순간의 메모리는 본문의 두 배(20MB 응답이면 약 40MB)다.
        r._content = bytes(body)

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


def _allowed(robots, url):
    """robots.txt가 url(httpx.URL)을 허용하는가. Python 3.14 robotparser는 '?'가 없는 규칙(`/*attachNo=`)의 '='를
    %3D로 바꿔 쿼리와 맞추지 못한다. 그래서 쿼리가 있으면 '?'를 %3F로 바꾼 주소로 한 번 더 묻고 둘 중 하나라도 막으면
    막는다. 더 막기만 하고 허용을 넓히지 않는다(17번 리뷰, 10/18 사용자 정함)."""
    s = str(url)
    return robots.can_fetch(UA_TOKEN, s) and (not url.query or robots.can_fetch(UA_TOKEN, s.replace("?", "%3F", 1)))
