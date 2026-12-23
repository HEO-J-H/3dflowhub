import alerts


def _titles(*concl):
    return [a["title"] for a in alerts.collect({}, runs=[{"name": "3dflowhub pages", "conclusion": c} for c in concl])]


def test_pages_failure_alert():
    assert "사이트 배포 실패" in _titles(None, "cancelled", "failure", "success")  # 진행 중·취소는 건너뜀
    assert "사이트 배포 실패" not in _titles("success", "failure")
