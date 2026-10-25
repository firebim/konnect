# 정기 실행의 실패 알림·하루 요약 메일(collect 명세 9절, collect.md 다음 묶음 '실패 알림과 하루 요약') 시험.
# 메일은 보내지 않고 send_team을 바꿔 받은 제목·본문만 본다.
from datetime import date

import pytest

from konnect.account.mail import MailError
from konnect.crawler import alert, run

TODAY = date(2026, 10, 25)
OK = [
    {"step": "collect", "status": "ok", "reason": None, "boards": [{"key": "biz-notice", "new": 3, "error": None}],
     "requests": 120},
    {"step": "process", "status": "ok", "reason": None, "boards": [{"key": "biz-notice", "read": 3}]},
    {"step": "load", "status": "ok", "reason": None, "load": {"notices": 3}},
]


@pytest.fixture
def sent(monkeypatch):
    got = []
    monkeypatch.setattr(alert, "send_team", lambda subject, body: got.append((subject, body)))
    return got


def test_failure_is_mailed_with_board_keys_and_error_kinds_only(tmp_path, sent):
    logs = [
        {**OK[0], "status": "failed", "boards": [
            {"key": "biz-notice", "new": 0, "error": "2쪽 목록을 받지 못했다: https://biz.kookmin.ac.kr/x?mail=user@example.com"},
        ]},
        *OK[1:],
    ]

    alert.report(logs, tmp_path, TODAY)

    [(subject, body)] = sent
    assert subject == "[Konnect] 수집 실패 2026-10-25"
    assert "biz-notice: list" in body and "collect: failed" in body
    assert "https://" not in body and "user@example.com" not in body  # 서버 밖으로는 게시판 key와 오류 종류만(8번 리뷰)


def test_stop_reason_kind_is_mailed(tmp_path, sent):
    reason = r"429: https://www.kookmin.ac.kr/a (상태 파일 C:\konnect-data\state\stop-429-2026-10-25.txt)"  # fetch._save_stop 모양
    logs = [{"step": "collect", "status": "stopped", "reason": reason, "boards": []}]

    alert.report(logs, tmp_path, TODAY)

    assert "멈춘 이유: stop_429" in sent[0][1] and "https://" not in sent[0][1] and "konnect-data" not in sent[0][1]


def test_ok_run_mails_one_summary_a_day(tmp_path, sent):
    alert.report(OK, tmp_path, TODAY)
    alert.report(OK, tmp_path, TODAY)

    [(subject, body)] = sent
    assert subject == "[Konnect] 수집 요약 2026-10-25"
    assert "새 글 3건" in body and "적재 공지 3건" in body
    assert (tmp_path / "summary-2026-10-25.txt").exists()


def test_mail_failure_does_not_stop_the_run(tmp_path, monkeypatch, capsys):
    def fail(subject, body):
        raise MailError("SMTP_HOST가 비었다")

    monkeypatch.setattr(alert, "send_team", fail)

    alert.report(OK, tmp_path, TODAY)

    assert "알림 메일을 보내지 못했다: SMTP_HOST가 비었다" in capsys.readouterr().out
    assert not (tmp_path / "summary-2026-10-25.txt").exists()  # 다음 실행이 다시 보낸다


@pytest.mark.parametrize("argv, mailed", [([], True), (["--step", "process"], False), (["--boards", "biz-notice"], False)])
def test_only_the_scheduled_run_without_options_mails(tmp_path, monkeypatch, argv, mailed):
    monkeypatch.setenv("KONNECT_DATA_DIR", str(tmp_path))
    for name in ("CRAWLER_CONTACT", "DATABASE_URL"):
        monkeypatch.setenv(name, "x")
    reports = []
    monkeypatch.setattr(alert, "report", lambda logs, state, today: reports.append([log["step"] for log in logs]))

    def step(step, started, args, boards, chosen, data_dir, now, fetch_options, logs=None):
        logs.append({"step": step, "status": "ok", "reason": None})
        return 0

    monkeypatch.setattr(run, "_step", step)

    assert run.main(argv) == 0
    assert reports == ([["collect", "process", "load"]] if mailed else [])
