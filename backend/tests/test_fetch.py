# 요청 규칙(collect 명세 4-2절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 가짜 시계를 쓴다.
import gzip
import ssl
import tracemalloc
from datetime import date
from pathlib import Path

import httpx
import pytest

from konnect.crawler.fetch import Fetcher, SkipHost, StopCrawl, TooLarge

CONTACT = "team@example.com"


class FakeClock:
    """sleep하면 시각만 앞으로 간다."""

    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


@pytest.fixture(autouse=True)
def in_tmp_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # 멈춤 상태 파일을 임시 폴더의 state/에 쓴다.


def make_fetcher(handler, clock=None, limit=500, domain="example", **kw):
    clock = clock or FakeClock()
    return Fetcher(
        CONTACT,
        "state",
        limit=limit,
        transport=httpx.MockTransport(handler),
        clock=clock.now,
        sleep=clock.sleep,
        domain=domain,
        **kw,
    )


def test_gaps_are_3s_per_host_and_1s_overall_from_request_start():
    clock = FakeClock()
    sent = []

    def handler(request):
        sent.append((clock.now(), request.url.host, request.url.path))
        clock.t += 2  # 응답이 2초 걸린다. 간격은 응답 끝이 아니라 요청 시작부터 잰다.
        return httpx.Response(200, text="")

    f = make_fetcher(handler, clock)
    f.get("https://a.example/1")
    f.get("https://a.example/2")
    f.get("https://b.example/1")

    assert sent == [
        (1000, "a.example", "/robots.txt"),
        (1003, "a.example", "/1"),
        (1006, "a.example", "/2"),
        (1008, "b.example", "/robots.txt"),  # 다른 호스트: 앞 요청 시작 1006에서 응답 2초가 이미 지남
        (1011, "b.example", "/1"),
    ]


def test_other_host_waits_1s_after_last_request_start():
    clock = FakeClock()
    sent = []

    def handler(request):
        sent.append(clock.now())
        return httpx.Response(200, text="")

    f = make_fetcher(handler, clock)
    f.get("https://a.example/1")
    f.get("https://b.example/1")

    assert sent == [1000, 1003, 1004, 1007]  # a robots, a/1, b robots(1초 뒤), b/1(3초 뒤)


def test_path_blocked_by_robots_is_not_requested():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, text="ok")

    f = make_fetcher(handler)

    assert f.get("https://a.example/private/1") is None
    assert f.get("https://a.example/notice").text == "ok"
    assert sent == ["/robots.txt", "/notice"]  # robots.txt는 호스트마다 한 번만 받는다


def test_robots_check_uses_the_same_url_that_is_requested():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")

    f = make_fetcher(handler)

    # httpx는 `..`를 정리해 /private/1로 요청하므로 robots 검사도 정리한 주소로 해야 한다.
    assert f.get("https://a.example/public/../private/1") is None
    assert sent == ["/robots.txt"]


def test_robots_wildcards_block():
    # 학교 사이트도 `*` 규칙을 쓴다(경영대 `/undergraduate/school/*`). Python 3.14의 robotparser가 지원한다.
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /private/*\nDisallow: /*.pdf$\n")

    f = make_fetcher(handler)

    assert f.get("https://a.example/private/1") is None
    assert f.get("https://a.example/files/a.pdf") is None
    # `#` 뒤는 서버로 가지 않으므로 robots 검사에서도 빼야 `$` 규칙을 피하지 못한다.
    assert f.get("https://a.example/files/a.pdf#section") is None
    assert sent == ["/robots.txt"]


DOWNLOAD_URL = "https://a.example/law/notice.do?mode=download&articleNo=1&attachNo=7"


@pytest.mark.parametrize(
    "rules, blocked",
    [
        # Python 3.14 robotparser는 '?' 없는 규칙의 '='를 %3D로 바꿔 쿼리와 맞추지 못한다(17번 리뷰, 10/18 사용자 정함).
        ("Disallow: /*attachNo=", True),
        ("Disallow: /*mode=download", True),
        ("Disallow: /*?mode=download", True),  # '?'가 든 규칙과 접두 규칙은 전처럼 막는다
        ("Disallow: /law/", True),
        ("Disallow: /*attachNo=8", False),  # 맞지 않는 규칙은 막지 않는다
        ("Disallow: /other/", False),
        # 더 막기만 하고 허용을 넓히지 않는다. 한 번이라도 막히면 막는다.
        ("Allow: /*attachNo=\nDisallow: /law/", True),
    ],
)
def test_robots_rules_on_query_without_question_mark_also_block(rules, blocked):
    sent = []

    def handler(request):
        sent.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=f"User-agent: *\n{rules}\n")
        return httpx.Response(200, content=b"%PDF")

    f = make_fetcher(handler)

    assert (f.get(DOWNLOAD_URL) is None) == blocked
    assert (DOWNLOAD_URL in sent) != blocked
    assert f.refused == ([f"robots.txt로 막힘: {DOWNLOAD_URL}"] if blocked else [])


def test_url_with_credentials_is_not_requested():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="")

    f = make_fetcher(handler)

    # 주소에 계정 정보가 있으면 httpx가 로그인 헤더(Authorization)를 만들어 보낸다.
    assert f.get("https://user:pw@a.example/notice") is None
    assert sent == []


@pytest.mark.parametrize(
    ("status", "allowed"),
    [(404, True), (401, False)],  # 403은 아래 멈춤 시험에서, 5xx는 바로 아래에서 본다
)
def test_robots_status_decides_access(status, allowed):
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(status)
        return httpx.Response(200)

    f = make_fetcher(handler)

    assert (f.get("https://a.example/notice") is not None) == allowed
    assert ("/notice" in sent) == allowed
    assert sent.count("/robots.txt") == 1


def test_robots_5xx_is_a_temporary_error_not_a_refusal():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(503 if request.url.path == "/robots.txt" else 200)

    f = make_fetcher(handler)

    # None(영구 금지)이면 부르는 쪽이 그 글을 다시 받지 않는다. 5xx처럼 오류를 내서 다음 실행에서 다시 보게 한다.
    for path in ("/1", "/2"):
        with pytest.raises(httpx.HTTPStatusError, match="robots.txt 응답 503"):
            f.get("https://a.example" + path)
    assert sent == ["/robots.txt", "/robots.txt"]  # 한 번만 다시 보내고 이 실행에서는 그 출처를 더 요청하지 않는다
    assert f.refused == []


def test_refused_urls_are_recorded_with_reason_but_not_credentials():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200)

    f = make_fetcher(handler)

    assert f.get("https://a.example/private/1") is None
    assert f.get("https://outside.com/x") is None
    assert f.get("https://user:pw@a.example/x") is None
    assert f.refused == [
        "robots.txt로 막힘: https://a.example/private/1",
        "학교 밖·로그인 호스트이거나 http(s) 기본 포트가 아님: https://outside.com/x",
        "주소에 계정 정보가 있음: https://a.example/x",
    ]


@pytest.mark.parametrize("location", ["mailto:someone@a.example", "https://xn--/"])  # 호스트 없음, 잘못된 국제 도메인
@pytest.mark.parametrize("path", ["/notice", "/robots.txt"])
def test_redirect_to_unparsable_url_is_refused_not_raised(path, location):
    def handler(request):
        if request.url.path == path:
            return httpx.Response(302, headers={"Location": location})
        return httpx.Response(200, text="")

    f = make_fetcher(handler)

    assert f.get("https://a.example/notice") is None  # robots.txt가 이렇게 이동하면 그 출처는 막힌 것으로 본다
    assert f.refused[0].startswith("풀 수 없는 주소로 이동")


def test_stops_at_run_time_limit():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="")

    f = make_fetcher(handler, max_seconds=5)  # 가짜 시계 1000초에서 시작해 1005초까지
    f.get("https://a.example/1")  # robots.txt 1000초, /1 1003초

    with pytest.raises(StopCrawl, match="실행 시간 상한"):
        f.get("https://a.example/2")  # 3초 간격을 기다리면 1006초라 보내지 않는다
    assert sent == ["/robots.txt", "/1"]


def test_cookies_are_never_sent_and_user_agent_has_contact():
    seen = []

    def handler(request):
        seen.append(request.headers)
        return httpx.Response(200, headers={"Set-Cookie": "sid=abc; Path=/"}, text="")

    f = make_fetcher(handler)
    f.get("https://a.example/1")
    f.get("https://a.example/2")

    assert all("cookie" not in h for h in seen)
    assert all(
        h["user-agent"] == f"konnect-crawler (Kookmin University student project; contact: {CONTACT})" for h in seen
    )


def test_stops_before_request_over_limit():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="")

    f = make_fetcher(handler, limit=3)
    f.get("https://a.example/1")  # robots.txt와 /1: 2건
    f.get("https://a.example/2")  # 3건

    with pytest.raises(StopCrawl):
        f.get("https://a.example/3")
    assert sent == ["/robots.txt", "/1", "/2"]


def test_robots_with_bom_still_blocks():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, content="\ufeffUser-agent: *\nDisallow: /private\n".encode())
        return httpx.Response(200, text="ok")

    assert make_fetcher(handler).get("https://a.example/private/x") is None


@pytest.mark.parametrize("contact", [None, ""])
def test_empty_contact_is_refused(contact):
    with pytest.raises(ValueError):
        Fetcher(contact, "state")


def test_429_stops_all_for_the_day_and_clears_next_day():
    sent = []

    def handler(request):
        sent.append(request.url.host + request.url.path)
        return httpx.Response(429 if request.url.host == "a.example" else 200, text="")

    day = [date(2026, 10, 14)]
    f = make_fetcher(handler, today=lambda: day[0])
    with pytest.raises(StopCrawl):
        f.get("https://a.example/notice")  # robots.txt 요청이 429
    with pytest.raises(StopCrawl):
        make_fetcher(handler, today=lambda: day[0]).get("https://b.example/notice")  # 같은 날 다음 실행
    assert sent == ["a.example/robots.txt"]

    day[0] = date(2026, 10, 15)
    with pytest.raises(StopCrawl):
        f.get("https://b.example/notice")  # 멈춘 실행은 자정이 지나도 다시 요청하지 않는다
    make_fetcher(handler, today=lambda: day[0]).get("https://b.example/notice")  # 다음 날 실행은 풀린다
    assert sent[1:] == ["b.example/robots.txt", "b.example/notice"]


def test_stops_even_if_state_file_cannot_be_written():
    Path("state").write_text("")  # state가 폴더가 아니라 파일이라 상태 파일을 쓸 수 없다.
    sent = []

    def handler(request):
        sent.append(request.url.host)
        return httpx.Response(429 if request.url.host == "a.example" else 200, text="")

    f = make_fetcher(handler)
    with pytest.raises(StopCrawl):
        f.get("https://a.example/notice")
    with pytest.raises(StopCrawl):
        f.get("https://b.example/notice")
    assert sent == ["a.example"]


def test_three_403_hosts_stop_all_until_state_file_is_removed():
    # 정찰 규칙: 403 호스트가 여럿이면 학교가 IP를 막았을 수 있어 전체를 멈춘다(docs/recon/REPORT.md 90줄).
    sent = []

    def handler(request):
        sent.append(request.url.host)
        return httpx.Response(403)

    f = make_fetcher(handler)
    for host in ("a", "b"):
        with pytest.raises(SkipHost):
            f.get(f"https://{host}.example/notice")
    for host in ("c", "d"):
        with pytest.raises(StopCrawl):
            f.get(f"https://{host}.example/notice")
    with pytest.raises(StopCrawl):
        make_fetcher(handler).get("https://e.example/notice")  # 다음 실행도 멈춘다
    assert sent == ["a.example", "b.example", "c.example"]

    Path("state/stop-many-403.txt").unlink()
    with pytest.raises(SkipHost):
        make_fetcher(handler).get("https://e.example/notice")
    assert sent[-1] == "e.example"


def test_403_stops_only_that_host_until_state_file_is_removed():
    sent = []
    status = {"a.example": 403, "b.example": 200}

    def handler(request):
        sent.append(request.url.host + request.url.path)
        return httpx.Response(status[request.url.host], text="")

    f = make_fetcher(handler)
    with pytest.raises(SkipHost):
        f.get("https://a.example/notice")  # robots.txt 요청이 403
    assert f.get("https://b.example/notice") is not None
    with pytest.raises(SkipHost):
        make_fetcher(handler).get("https://a.example/notice")  # 다음 실행도 요청하지 않는다
    assert sent == ["a.example/robots.txt", "b.example/robots.txt", "b.example/notice"]

    Path("state/stop-403-a.example.txt").unlink()
    status["a.example"] = 200
    assert make_fetcher(handler).get("https://a.example/notice") is not None


def test_warning_url_stops_all_until_state_file_is_removed():
    sent = []

    def handler(request):
        sent.append(request.url.host + request.url.path)
        return httpx.Response(200, text="")

    with pytest.raises(StopCrawl):
        make_fetcher(handler).get("https://kist.example/kist_new/security/warning.do")
    with pytest.raises(StopCrawl):
        make_fetcher(handler).get("https://b.example/notice")  # 다음 실행, 다른 호스트도 멈춘다
    assert sent == []  # 차단 안내 호스트의 robots.txt도 요청하지 않는다

    Path("state/stop-warning.txt").unlink()
    assert make_fetcher(handler).get("https://b.example/notice") is not None


@pytest.mark.parametrize("redirected", ["/robots.txt", "/notice"])
def test_redirect_to_warning_stops_all(redirected):
    # 정찰에서 본 실제 차단은 302로 다른 호스트의 차단 안내로 보내는 모양이다(docs/recon/categories.md 10줄).
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == redirected:
            return httpx.Response(302, headers={"Location": "https://kist.example/kist_new/security/warning.do"})
        return httpx.Response(200, text="")

    f = make_fetcher(handler)
    with pytest.raises(StopCrawl):
        f.get("https://a.example/notice")
    with pytest.raises(StopCrawl):
        f.get("https://b.example/notice")
    assert sent[-1] == redirected  # 차단 안내로 간 뒤에는 아무것도 요청하지 않는다
    assert Path("state/stop-warning.txt").exists()


def test_notice_titled_with_block_word_does_not_stop():
    # 차단 안내는 주소로만 판단한다. 제목에 "차단"이 든 공지는 그냥 받는다(collect 4-2절).
    f = make_fetcher(lambda request: httpx.Response(200, text="<title>스팸 메일 차단 안내</title>"))

    assert "차단" in f.get("https://a.example/notice").text
    assert not Path("state").exists()


def raise_connect_error(cause):
    """httpx가 실제로 던지는 모양: 진짜 원인을 httpcore가 `from None`으로, 그것을 httpx가 `from`으로 감싼다.
    실제로 던져야 except 블록 안에서 처리 중이던 오류가 __context__에 붙는 것까지 같아진다."""
    try:
        try:
            raise cause
        except OSError:
            raise httpx.ConnectError(str(cause)) from None  # httpcore.ConnectError 자리
    except httpx.ConnectError as inner:
        raise httpx.ConnectError(str(cause)) from inner


def test_tls_failure_skips_host_for_this_run_only():
    sent = []

    def handler(request):
        sent.append(request.url.host)
        if request.url.host == "a.example":
            raise_connect_error(ssl.SSLCertVerificationError())
        if request.url.host == "c.example":
            raise_connect_error(ConnectionRefusedError())  # 인증서 오류가 아닌 연결 오류
        return httpx.Response(200, text="")

    f = make_fetcher(handler)
    try:
        f.get("https://a.example/notice")
    except SkipHost:
        # a의 TLS 실패를 처리하는 중에 난 c의 연결 거부를 TLS 실패로 착각하지 않는다.
        with pytest.raises(httpx.ConnectError):
            f.get("https://c.example/notice")
    else:
        pytest.fail("TLS 실패면 SkipHost가 나야 한다")
    with pytest.raises(SkipHost):
        f.get("https://a.example/notice")
    assert f.get("https://b.example/notice") is not None
    assert sent.count("a.example") == 1  # 같은 실행에서는 다시 요청하지 않는다
    assert not Path("state").exists()  # 다음 실행은 다시 시도한다


def test_redirect_is_followed_with_same_checks_per_hop():
    # httpx가 리다이렉트를 자동으로 따라가면 b.example의 robots.txt를 보지 않고 /private/x를 요청한다.
    sent = []

    def handler(request):
        sent.append(request.url.host + request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        if request.url.host == "a.example":
            return httpx.Response(301, headers={"Location": "https://b.example" + request.url.path.replace("/old", "")})
        return httpx.Response(200, text="ok")

    f = make_fetcher(handler)

    assert f.get("https://a.example/old/private/x") is None  # 이동한 주소가 robots.txt로 막힘
    assert f.get("https://a.example/old/notice").text == "ok"
    assert sent == [
        "a.example/robots.txt",
        "a.example/old/private/x",
        "b.example/robots.txt",
        "a.example/old/notice",
        "b.example/notice",
    ]


@pytest.mark.parametrize(
    ("location", "allowed"),
    [
        ("/robots-new.txt", True),  # 같은 출처 안의 이동
        ("https://www.a.example/robots.txt", True),  # 다른 출처의 robots.txt
        ("https://b.example/private/x", False),  # 다른 출처의 다른 주소: b의 robots.txt 검사 없이는 받지 않는다
    ],
)
def test_robots_redirect_is_followed_only_to_robots_files(location, allowed):
    sent = []

    def handler(request):
        sent.append(request.url.host + request.url.path)
        if request.url.host == "a.example" and request.url.path == "/robots.txt":
            return httpx.Response(301, headers={"Location": location})
        return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")

    f = make_fetcher(handler)

    assert f.get("https://a.example/private/1") is None
    assert (f.get("https://a.example/notice") is not None) == allowed  # 전에는 3xx면 호스트 전체가 막혔다
    assert "b.example/private/x" not in sent


def test_redirect_loop_stops_after_5_hops():
    sent = []

    def loop(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt" and request.url.host == "a.example":
            return httpx.Response(200, text="")
        return httpx.Response(302, headers={"Location": request.url.path})

    f = make_fetcher(loop)
    with pytest.raises(httpx.TooManyRedirects):
        f.get("https://a.example/notice")
    assert sent.count("/notice") == 6  # 처음 1번과 이동 5번

    # robots.txt가 계속 이동하면 그 호스트는 막힌 것으로 본다.
    assert f.get("https://b.example/notice") is None
    assert sent[7:] == ["/robots.txt"] * 6


@pytest.mark.parametrize("first", [503, httpx.ReadError, httpx.RemoteProtocolError, httpx.ReadTimeout])
def test_5xx_and_dropped_connection_are_retried_once_with_gap(first):
    clock = FakeClock()
    sent = []

    def handler(request):
        sent.append((clock.now(), request.url.path))
        if request.url.path == "/notice" and len(sent) == 2:
            if first == 503:
                return httpx.Response(503)
            raise first("끊김")
        return httpx.Response(200, text="ok")

    assert make_fetcher(handler, clock).get("https://a.example/notice").text == "ok"
    assert sent == [(1000, "/robots.txt"), (1003, "/notice"), (1006, "/notice")]


def test_retry_is_only_once():
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        if request.url.path == "/down":
            raise httpx.ConnectError("연결 거부")
        return httpx.Response(500)

    f = make_fetcher(handler)

    assert f.get("https://a.example/error").status_code == 500
    with pytest.raises(httpx.ConnectError):
        f.get("https://a.example/down")
    assert sent == ["/robots.txt", "/error", "/error", "/down", "/down"]


@pytest.mark.parametrize(
    ("respond", "error"),
    [
        (lambda: httpx.Response(429), StopCrawl),
        (lambda: httpx.Response(403), SkipHost),
        (lambda: httpx.Response(302, headers={"Location": "https://kist.example/security/warning.do"}), StopCrawl),
        (lambda: raise_connect_error(ssl.SSLCertVerificationError()), SkipHost),
    ],
    ids=["429", "403", "warning", "tls"],
)
def test_stops_are_not_retried(respond, error):
    # 2번 테스트는 robots.txt 요청에서 냈다. 여기서는 robots.txt를 받은 뒤 본문 요청에서 낸다.
    sent = []

    def handler(request):
        sent.append(request.url.host + request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return respond()

    with pytest.raises(error):
        make_fetcher(handler).get("https://a.example/notice")
    assert sent == ["a.example/robots.txt", "a.example/notice"]


@pytest.mark.parametrize(
    "target",
    [
        "https://outside.example.org/x",  # 학교 밖
        "http://127.0.0.1:8080/admin",  # IP 주소(서버 자신이나 내부망)
        "https://portal.kookmin.ac.kr/login",  # 로그인 시스템
        "https://www.kookmin.ac.kr:8443/",  # 기본이 아닌 포트(서버의 다른 서비스)
        "https://kitri.kookmin.ac.kr/konnect/api/health",  # 이 서비스를 돌리는 서버 자신
        "ftp://www.kookmin.ac.kr/x",  # http·https가 아님
        r"https://a\stop-warning.kookmin.ac.kr/x",  # 호스트에 역슬래시: Windows에서 상태 파일 이름이 바뀐다
    ],
)
def test_only_school_hosts_are_requested(target):
    sent = []

    def handler(request):
        sent.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(302, headers={"Location": target})

    f = make_fetcher(handler, domain="kookmin.ac.kr")

    assert f.get("https://www.kookmin.ac.kr/notice") is None  # 이동할 곳이면 요청하지 않는다
    assert f.get(target) is None  # 목록의 링크처럼 처음 주소로 받아도 같다
    assert sent == ["https://www.kookmin.ac.kr/robots.txt", "https://www.kookmin.ac.kr/notice"]


def test_warning_in_broken_location_still_stops():
    # httpx는 풀 수 없는 Location(여기서는 포트가 글자)에서 오류를 낸다. 그 전에 차단 안내를 본다.
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(302, headers={"Location": "https://kist.example:abc/kist_new/security/warning.do"})

    with pytest.raises(StopCrawl):
        make_fetcher(handler).get("https://a.example/notice")
    assert sent == ["/robots.txt", "/notice"]  # 다시 보내지 않는다
    assert Path("state/stop-warning.txt").exists()


def stream(read, *chunks):
    """나눠 오는 본문. 받아 간 덩어리를 read에 남긴다."""
    for chunk in chunks:
        read.append(chunk)
        yield chunk


@pytest.mark.parametrize(
    ("respond", "chunks_read"),
    [
        (lambda read: httpx.Response(200, content=stream(read, b"x" * 60, b"x" * 60, b"x" * 60)), 2),
        # 압축 폭탄: 받은 바이트(30바이트 남짓)는 상한보다 작지만 풀면 1,000바이트다.
        (
            lambda read: httpx.Response(
                200, headers={"Content-Encoding": "gzip"}, content=stream(read, gzip.compress(b"x" * 1000))
            ),
            1,
        ),
        # 머리에 적힌 크기가 넘으면 본문을 받지 않는다.
        (lambda read: httpx.Response(200, headers={"Content-Length": "101"}, content=stream(read, b"x")), 0),
    ],
    ids=["chunks", "gzip", "content-length"],
)
def test_too_large_response_stops_reading_and_is_not_retried(monkeypatch, respond, chunks_read):
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 100)
    sent, read = [], []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return respond(read) if request.url.path == "/big" else httpx.Response(200, text="ok")

    f = make_fetcher(handler)
    with pytest.raises(TooLarge):  # ValueError라서 collect는 4xx처럼 그 주소만의 일로 본다
        f.get("https://a.example/big")
    assert len(read) == chunks_read  # 상한을 넘은 곳에서 받기를 끊는다
    assert f.get("https://a.example/next").text == "ok"  # 다음 요청은 그대로 한다
    assert sent == ["/robots.txt", "/big", "/next"]  # 다시 보내지 않는다


def empty_gzip(n):
    """풀어도 0바이트인 gzip 조각들: gzip 머리 뒤에 빈 deflate 블록(00 0000 ffff) n개."""
    return [gzip.compress(b"")[:10], *[b"\x00\x00\x00\xff\xff"] * n]


@pytest.mark.parametrize(
    ("headers", "chunks"),
    [({}, [b"x"] * 10), ({"Content-Encoding": "gzip"}, empty_gzip(9))],
    ids=["plain", "gzip-unpacks-to-nothing"],  # 풀린 글자가 없어도 받은 덩어리마다 시간을 본다
)
def test_slow_response_hits_request_time_limit_and_is_retried_once(headers, chunks):
    clock = FakeClock()
    sent = []

    def drip():
        for chunk in chunks:
            clock.t += 15  # 읽기 대기(20초) 안에 한 덩어리씩 흘려 TIMEOUT으로는 끊기지 않는다.
            yield chunk

    def handler(request):
        sent.append((clock.now(), request.url.path))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, headers=headers, content=drip())

    with pytest.raises(httpx.ReadTimeout, match="시간 상한 60초"):
        make_fetcher(handler, clock).get("https://a.example/slow")
    # 1003초에 보낸 요청은 다섯째 덩어리(1078초)에서 60초를 넘어 끊고, 시간 초과라서 한 번만 다시 보낸다(9절).
    assert sent == [(1000, "/robots.txt"), (1003, "/slow"), (1078, "/slow")]
    assert clock.now() == 1153


@pytest.mark.parametrize(("status", "error"), [(429, StopCrawl), (403, SkipHost)])
def test_stop_responses_body_is_not_read(status, error):
    # 본문을 받다 시간 상한에 걸리면 다시 보내는 오류(ReadTimeout)가 되어, 429·403에 또 요청하게 된다.
    read = []

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(status, content=stream(read, b"x"))

    with pytest.raises(error):
        make_fetcher(handler).get("https://a.example/notice")
    assert read == []


def test_raw_bytes_over_limit_stop_even_if_they_unpack_to_nothing(monkeypatch):
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 100)

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=iter(empty_gzip(30)))  # 160바이트

    with pytest.raises(TooLarge):
        make_fetcher(handler).get("https://a.example/big")


@pytest.mark.parametrize(
    ("encoding", "layers", "allowed"),
    [("gzip", 1, True), ("identity, gzip", 1, True), ("gzip, gzip", 2, False), ("gzip,deflate", 1, False)],
)
def test_layered_compression_is_not_unpacked(encoding, layers, allowed):
    # 여러 겹이면 httpx가 덩어리 하나를 끝없이 풀어 상한을 보기 전에 메모리가 찬다(작은 응답이 수백 MB).
    data = b"ok"
    for _ in range(layers):
        data = gzip.compress(data)

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, headers={"Content-Encoding": encoding}, content=iter([data]))

    f = make_fetcher(handler)
    if allowed:
        assert f.get("https://a.example/x").content == b"ok"
    else:
        with pytest.raises(TooLarge, match="겹"):
            f.get("https://a.example/x")


def test_accept_encoding_is_fixed_to_gzip_and_deflate(monkeypatch):
    # httpx는 import할 때 설치된 라이브러리로 Accept-Encoding을 정한다(httpx._client.ACCEPT_ENCODING). brotli가 따라
    # 들어오면 br도 받겠다고 알리고, br로 답한 응답은 아래 '모르는 압축' 검사에 모두 막힌다.
    monkeypatch.setattr("httpx._client.ACCEPT_ENCODING", "gzip, deflate, br, zstd")
    seen = []

    def handler(request):
        seen.append(request.headers["accept-encoding"])
        return httpx.Response(200, text="")

    make_fetcher(handler).get("https://a.example/1")
    assert seen == ["gzip, deflate", "gzip, deflate"]  # robots.txt와 본문


@pytest.mark.parametrize("encoding", ["br", "zstd", "compress"])
def test_unknown_compression_is_not_unpacked(encoding):
    # br·zstd는 라이브러리가 따라 들어오면 httpx가 풀기 시작한다. zstd는 1KB가 32MB 남짓으로 풀린다.
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, headers={"Content-Encoding": encoding}, content=iter([b"x" * 10]))

    with pytest.raises(TooLarge, match="모르는 압축"):
        make_fetcher(handler).get("https://a.example/x")


def test_gzip_chunk_is_unpacked_a_little_at_a_time(monkeypatch):
    # 64KB 덩어리 하나를 한 번에 풀면 67MB가 순간 메모리에 잡힌다(zlib 버퍼까지 약 150MB).
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 2**20)
    bomb = gzip.compress(b"\0" * (100 * 2**20))[:65536]

    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=iter([bomb]))

    f = make_fetcher(handler)
    tracemalloc.start()
    try:
        with pytest.raises(TooLarge):
            f.get("https://a.example/bomb")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 10 * 2**20


def test_too_large_robots_is_a_temporary_error_not_a_refusal(monkeypatch):
    monkeypatch.setattr("konnect.crawler.fetch.MAX_BYTES", 100)
    sent = []

    def handler(request):
        sent.append(request.url.path)
        return httpx.Response(200, text="x" * 101 if request.url.path == "/robots.txt" else "ok")

    f = make_fetcher(handler)

    # None(영구 금지)이면 collect가 그 글을 skipped로 남겨 다시 받지 않는다. robots.txt 5xx처럼 이 실행에서만 실패한다.
    for path in ("/1", "/2"):
        with pytest.raises(httpx.HTTPStatusError, match="robots.txt가 크기 상한을 넘음"):
            f.get("https://a.example" + path)
    assert sent == ["/robots.txt"]
    assert f.refused == []


@pytest.mark.parametrize(
    "location",
    [
        "https://b.example/img/1.png",  # 다른 호스트(학교 도메인이어도)
        "http://a.example/img/1.png",  # http
        "https://a.example:8443/img/1.png",  # 다른 포트
    ],
)
def test_same_origin_get_does_not_follow_to_other_origin(location):
    # 포스터·첨부는 첫 주소만 출처별 모양 검사(files.py)를 거친다. 옮겨 간 주소는 첫 주소와 같은 출처일 때만 따라간다(16번).
    sent = []

    def handler(request):
        sent.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        if request.url.path == "/poster":
            return httpx.Response(302, headers={"Location": location})
        return httpx.Response(200, content=b"img")

    f = make_fetcher(handler)

    assert f.get("https://a.example/poster", same_origin=True) is None
    assert sent == ["https://a.example/robots.txt", "https://a.example/poster"]
    assert len(f.refused) == 1 and f.refused[0].endswith(location)  # 실행 기록에서 출처별 이동 위치를 본다


def test_same_origin_get_follows_within_origin_and_plain_get_still_follows_other_hosts():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        if request.url.path == "/poster":
            return httpx.Response(302, headers={"Location": "/files/1.png"})
        if request.url.host == "a.example" and request.url.path == "/notice":
            return httpx.Response(302, headers={"Location": "https://b.example/notice"})
        return httpx.Response(200, content=b"img")

    f = make_fetcher(handler)

    assert f.get("https://a.example/poster", same_origin=True).url == "https://a.example/files/1.png"
    assert f.get("https://a.example/notice").url == "https://b.example/notice"  # 목록·상세는 지금처럼 따라간다
    assert f.refused == []


def test_same_origin_redirect_to_warning_still_stops_all():
    # 차단 안내로 옮겨 가면 다른 출처여도 따라가지 않는 것으로 끝내지 않고 전체를 멈춘다(4-2절, 15번 보안 재확인).
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="")
        return httpx.Response(302, headers={"Location": "https://www.kookmin.ac.kr/security/warning.do"})

    with pytest.raises(StopCrawl):
        make_fetcher(handler).get("https://a.example/poster", same_origin=True)
    assert sent == ["/robots.txt", "/poster"]
    assert Path("state/stop-warning.txt").exists()
