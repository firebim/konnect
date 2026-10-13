"""학교 사이트로 가는 모든 요청이 지나는 곳(collect 명세 4-2절).

GET만 보내고 쿠키·로그인·폼 제출은 하지 않는다. 호스트마다 robots.txt를 먼저 확인하고,
같은 호스트 3초·전체 1초 간격을 요청 시작 시각 기준으로 지키고, 요청 수 상한을 둔다.
"""

import math
import time
from urllib.robotparser import RobotFileParser

import httpx

UA_TOKEN = "konnect-crawler"
HOST_GAP = 3.0  # 같은 호스트 간격(초)
ANY_GAP = 1.0  # 전체 간격(초)


class StopCrawl(Exception):
    """실행을 멈춰야 하는 일. 이유를 메시지에 담는다."""


class Fetcher:
    def __init__(self, contact, limit=500, transport=None, clock=time.monotonic, sleep=time.sleep):
        """contact: `.env`의 CRAWLER_CONTACT. limit: 이 실행의 요청 수 상한(robots.txt 포함)."""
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
        """url을 받는다. robots.txt로 막혔거나 계정 정보가 든 주소면 요청하지 않고 None을 돌려준다."""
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
        # 상태 코드 처리는 urllib.robotparser의 read()와 같다. 5xx처럼 모르는 응답은 막힌 것으로 본다.
        if r.status_code == 200:
            lines = r.text.splitlines()
        elif 400 <= r.status_code < 500 and r.status_code not in (401, 403):
            lines = []  # robots.txt가 없으면 모두 허용
        else:
            lines = ["User-agent: *", "Disallow: /"]
        robots = RobotFileParser()
        robots.parse(lines)
        return robots

    def _send(self, url):
        if self.count >= self.limit:
            raise StopCrawl(f"요청 수 상한 {self.limit}건에 닿음")
        host = httpx.URL(url).host
        wait = max(self.last_host.get(host, -math.inf) + HOST_GAP, self.last_any + ANY_GAP) - self.clock()
        if wait > 0:
            self.sleep(wait)
        self.last_any = self.last_host[host] = self.clock()
        self.count += 1
        self.client.cookies.clear()  # httpx는 받은 쿠키를 저장해 다음 요청에 보내므로 매번 비운다.
        return self.client.get(url)
