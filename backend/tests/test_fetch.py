# 요청 규칙(collect 명세 4-2절) 시험. 학교 사이트에 요청하지 않고 가짜 응답과 가짜 시계를 쓴다.
import httpx
import pytest

from konnect.crawler.fetch import Fetcher, StopCrawl

CONTACT = "team@example.com"


class FakeClock:
    """sleep하면 시각만 앞으로 간다."""

    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def make_fetcher(handler, clock=None, limit=500):
    clock = clock or FakeClock()
    return Fetcher(CONTACT, limit=limit, transport=httpx.MockTransport(handler), clock=clock.now, sleep=clock.sleep)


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
    [(404, True), (401, False), (403, False), (500, False)],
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
