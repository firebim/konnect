# 요청 규칙(collect 명세 4-2절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 가짜 시계를 쓴다.
import ssl
from datetime import date
from pathlib import Path

import httpx
import pytest

from konnect.crawler.fetch import Fetcher, SkipHost, StopCrawl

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


def make_fetcher(handler, clock=None, limit=500, **kw):
    clock = clock or FakeClock()
    return Fetcher(
        CONTACT, "state", limit=limit, transport=httpx.MockTransport(handler), clock=clock.now, sleep=clock.sleep, **kw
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
    [(404, True), (401, False), (500, False)],  # 403은 아래 멈춤 시험에서 본다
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

    day = lambda: date(2026, 10, 14)
    with pytest.raises(StopCrawl):
        make_fetcher(handler, today=day).get("https://a.example/notice")  # robots.txt 요청이 429
    with pytest.raises(StopCrawl):
        make_fetcher(handler, today=day).get("https://b.example/notice")  # 같은 날 다음 실행, 다른 호스트
    assert sent == ["a.example/robots.txt"]

    make_fetcher(handler, today=lambda: date(2026, 10, 15)).get("https://b.example/notice")
    assert sent[1:] == ["b.example/robots.txt", "b.example/notice"]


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
    assert sent == ["kist.example/robots.txt"]

    Path("state/stop-warning.txt").unlink()
    assert make_fetcher(handler).get("https://b.example/notice") is not None


def test_notice_titled_with_block_word_does_not_stop():
    # 차단 안내는 주소로만 판단한다. 제목에 "차단"이 든 공지는 그냥 받는다(collect 4-2절).
    f = make_fetcher(lambda request: httpx.Response(200, text="<title>스팸 메일 차단 안내</title>"))

    assert "차단" in f.get("https://a.example/notice").text
    assert not Path("state").exists()


def test_tls_failure_skips_host_for_this_run_only():
    sent = []

    def handler(request):
        sent.append(request.url.host)
        if request.url.host == "a.example":
            raise httpx.ConnectError("certificate verify failed") from ssl.SSLCertVerificationError()
        if request.url.host == "c.example":
            raise httpx.ConnectError("connection refused")  # 인증서 오류가 아닌 연결 오류
        return httpx.Response(200, text="")

    f = make_fetcher(handler)
    for _ in range(2):
        with pytest.raises(SkipHost):
            f.get("https://a.example/notice")
    assert f.get("https://b.example/notice") is not None
    with pytest.raises(httpx.ConnectError):
        f.get("https://c.example/notice")
    assert sent.count("a.example") == 1  # 같은 실행에서는 다시 요청하지 않는다
    assert not Path("state").exists()  # 다음 실행은 다시 시도한다
