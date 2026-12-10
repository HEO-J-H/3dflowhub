import agents
import manager


def _setup(tmp_path, monkeypatch, props):
    todo = tmp_path / "TODO.md"
    todo.write_text("# TODO\n- [ ] (agent) 기존 과제\n", encoding="utf-8")
    monkeypatch.setattr(agents, "TODO", todo)
    monkeypatch.setattr(manager, "manual_todo", lambda site=None: props)
    return todo


def test_accepted_proposal_queued_once_and_first(tmp_path, monkeypatch):
    p = {"id": "p-0123456789", "title": "가이드 목차 추가", "proposal": "가이드 페이지에\n목차", "category": "사이트·UX"}
    todo = _setup(tmp_path, monkeypatch, [p])
    assert len(agents.queue_manager_tasks()) == 1
    assert agents.queue_manager_tasks() == []  # 중복 등록 없음
    task = agents.next_task()
    assert task.startswith("[p-0123456789|사이트·UX]") and "\n" not in todo.read_text(encoding="utf-8").splitlines()[-1]
    assert agents.files_for(task) == {"build_site.py", "tests/test_agent_tasks.py"}


def test_manager_config_keys_buttondown_user():
    assert "buttondown_user" in manager.CONFIG_KEYS


def test_plain_task_keeps_default_files():
    assert agents.files_for("collect(): 무언가") == agents.EDITABLE


def test_report_marks_done(monkeypatch):
    calls = []
    monkeypatch.setattr(manager, "decide", lambda pid, v, note="": calls.append((pid, v)))
    agents.report_to_manager("[p-0123456789|수집] x", True, "PR #9 머지 완료")
    assert calls == [("p-0123456789", "done")]


def test_target_risk_split_and_files(monkeypatch):
    cfg = agents.TARGETS["pix2poly"]
    monkeypatch.setattr(agents, "TARGET", cfg)
    monkeypatch.setattr(agents, "AUTO_MERGE", cfg["auto_merge"])
    monkeypatch.setattr(agents, "EDITABLE", {"backend/app/main.py", "backend/app/services/pbr_generator.py",
                                             "backend/tests/test_core.py", "docs/system-design.md"})
    assert not agents.needs_approval(["backend/tests/test_core.py", "docs/system-design.md"])  # 자동 머지
    assert agents.needs_approval(["backend/app/services/pbr_generator.py", "backend/tests/test_core.py"])  # 승인 필요
    assert agents.files_for("pbr_generator: 맵 크기 검증") == {"backend/app/services/pbr_generator.py",
                                                            "backend/tests/test_core.py"}
    assert agents.files_for("입력 검증 강화") == {"backend/app/main.py", "backend/tests/test_core.py"}


def test_home_repo_never_needs_approval(monkeypatch):
    monkeypatch.setattr(agents, "AUTO_MERGE", None)
    assert not agents.needs_approval(["core.py"])


def test_pr_decision_recorded_and_skipped_without_token(tmp_path, monkeypatch):
    monkeypatch.setattr(agents, "decisions_path", lambda site: tmp_path / "pr_decisions.json")
    monkeypatch.delenv("PIX2POLY_TOKEN", raising=False)
    agents.record_decision("pix2poly", 1, "revise", "실제 엔진 호출까지 구현")
    import core
    items = core._load_json(tmp_path / "pr_decisions.json", [])
    assert items[-1]["pr"] == 1 and items[-1]["v"] == "revise" and items[-1]["done"] is None
    assert agents.apply_pr_decisions("pix2poly") == []  # 토큰 없으면 아무것도 안 함 (기록은 남음)
    import pytest
    with pytest.raises(AssertionError):
        agents.record_decision("pix2poly", 1, "merge-now")


def test_guide_read_new_files_and_lesson_appended(tmp_path, monkeypatch):
    cfg = agents.TARGETS["pix2poly"]
    (tmp_path / "docs" / "agent-guides").mkdir(parents=True)
    g = tmp_path / "docs" / "agent-guides" / "img2threejs.md"
    g.write_text("# 가이드\n\n## 진행 기록·배운 점\n- 처음\n", encoding="utf-8")
    monkeypatch.setattr(agents, "TARGET", cfg)
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    monkeypatch.setattr(agents, "EDITABLE", {"backend/app/main.py", "backend/tests/test_core.py"})
    task = "[guide:img2threejs] 1단계: backend/app/services/engines.py 엔진 목록과 GET /v1/engines"
    rel, text = agents.guide_for(task)
    assert rel == "docs/agent-guides/img2threejs.md" and "가이드" in text
    files = agents.files_for(task)
    assert "backend/app/services/engines.py" in files and "backend/tests/test_core.py" in files  # 새 파일도 열림
    assert "../secret.py" not in agents.files_for(task + " backend/app/../secret.py")
    agents.append_guide_lesson(task, "완료", "available()는 (bool, 이유) 튜플로")
    lines = g.read_text(encoding="utf-8").splitlines()
    assert lines[-1].startswith("- ") and "[완료]" in lines[-1] and "튜플" in lines[-1]
    assert agents.guide_for("guide 태그 없는 과제") == ("", "")


def test_guide_tasks_first(tmp_path, monkeypatch):
    todo = tmp_path / "TODO.md"
    todo.write_text("- [ ] (agent) 스스로 만든 과제\n- [ ] (agent) [p-0123456789|수집] 수락된 제안\n"
                    "- [ ] (agent) [guide:img2threejs] 1단계\n", encoding="utf-8")
    monkeypatch.setattr(agents, "TODO", todo)
    assert agents.next_task().startswith("[guide:img2threejs]")


def test_failure_summary_keeps_only_failures():
    out = ("....F.\nfastapi/testclient.py:1: StarletteDeprecationWarning: Using httpx is deprecated\n"
           "E       AssertionError: assert 200 == 503\n"
           "FAILED backend/tests/test_core.py::test_engine_unavailable - AssertionError: assert 200 == 503\n"
           "1 failed, 5 passed\n")
    s = agents.failure_summary({"test_output": out, "security": []})
    assert "test_engine_unavailable" in s and "200 == 503" in s and "Deprecation" not in s
    assert agents.failure_summary({"test_output": "", "security": ["위험 함수 사용: eval"]}).endswith("eval']")


def test_retry_held_once(tmp_path, monkeypatch):
    todo = tmp_path / "TODO.md"
    todo.write_text("- [ ] (agent:보류) 큰 과제 — 테스트 실패\n", encoding="utf-8")
    monkeypatch.setattr(agents, "TODO", todo)
    assert agents.retry_held() and agents.next_task() == "큰 과제 (재시도)"
    agents.mark_task("큰 과제 (재시도)", False, "또 실패")
    assert not agents.retry_held()  # 두 번째 보류는 다시 열지 않음 → 사람이 봄


def test_repo_map_lists_functions(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("def f():\n    pass\nclass K:\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    monkeypatch.setattr(agents, "EDITABLE", {"a.py", "missing.py"})
    assert agents.repo_map() == "a.py: f, K"


def test_llm_temperature_passed(monkeypatch):
    import core
    seen = {}
    monkeypatch.setattr(core, "LLM_API_KEY", "x")
    monkeypatch.setattr(core, "_consume_llm_budget", lambda: None)
    monkeypatch.setattr(core, "_llm_call", lambda *a, **k: seen.update(k) or "ok")
    assert core.llm("p", temperature=0.15) == "ok" and seen["temperature"] == 0.15


def test_reset_removes_new_file_after_intent_to_add(tmp_path, monkeypatch):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "config", k, v], cwd=tmp_path)
    (tmp_path / "old.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "old.py"], cwd=tmp_path)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp_path)
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    (tmp_path / "new.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "old.py").write_text("x = 99\n", encoding="utf-8")
    agents.sh("git", "add", "-N", "new.py")  # diff 에 보이게 했던 상태
    agents.reset_files({"old.py", "new.py"})
    assert not (tmp_path / "new.py").exists()  # 다음 시도가 새로 만들 수 있게 지워짐
    assert (tmp_path / "old.py").read_text(encoding="utf-8") == "x = 1\n"


def test_ai_errors_leave_task_open(tmp_path, monkeypatch):
    todo = tmp_path / "TODO.md"
    todo.write_text("- [ ] (agent) 과제 A\n", encoding="utf-8")
    monkeypatch.setattr(agents, "TODO", todo)
    monkeypatch.setattr(agents, "queue_manager_tasks", lambda: [])
    monkeypatch.setattr(agents, "reset_files", lambda f: None)
    monkeypatch.setattr(agents, "files_for", lambda t: {"core.py"})
    rec = []
    monkeypatch.setattr(agents, "record_target_run", lambda t, r, m: rec.append(r))

    def boom(task, feedback):
        raise RuntimeError("groq: 413 Request too large")
    monkeypatch.setattr(agents, "coder", boom)
    agents.main()
    assert rec == ["ai_error"]
    assert "- [ ] (agent) 과제 A" in todo.read_text(encoding="utf-8")  # 보류로 바뀌지 않음


def test_new_file_created_even_with_search_text(tmp_path, monkeypatch):
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    edits = [{"file": "backend/app/services/engines.py", "search": "# placeholder", "replace": "X = 1\n"}]
    assert agents.apply_edits(edits, {"backend/app/services/engines.py"}) == []
    assert (tmp_path / "backend/app/services/engines.py").read_text(encoding="utf-8") == "X = 1\n"


def test_dashboard_mobile_layout():
    """모바일: 44px 버튼·지표 2열 (예전 하단 고정 버튼은 실제로 이동하지 않아 제거함)."""
    from pathlib import Path
    content = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    assert "min-height:44px" in content
    assert "@media (max-width: 640px)" in content
    assert "mobile-quick-nav" not in content


def test_korean_3d_sources_boosted():
    import core
    dcc_seeds = core.DOMAINS["3D DCC"]["seeds"]
    assert "블렌더" in dcc_seeds
    assert any("arxiv.org" in f or "rss" in f for f in core.DOMAINS["3D DCC"]["feeds"])


def test_block_marker_leak_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    (tmp_path / "t.py").write_text("a = 1\n", encoding="utf-8")
    bad = [{"file": "t.py", "search": "a = 1", "replace": "a = 2\n===\nb = 3"}]
    probs = agents.apply_edits(bad, {"t.py"})
    assert probs and "형식 오류" in probs[0]
    assert (tmp_path / "t.py").read_text(encoding="utf-8") == "a = 1\n"  # 파일은 그대로


def test_conflict_markers_block_merge(tmp_path, monkeypatch):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "a.py").write_text("x = 1\n<<<<<<< Updated upstream\ny = 2\n=======\ny = 3\n>>>>>>> Stashed changes\n",
                                   encoding="utf-8")
    subprocess.run(["git", "add", "a.py"], cwd=tmp_path)
    monkeypatch.setattr(agents, "ROOT", tmp_path)
    assert agents.conflict_files() == ["a.py"]


def test_ai_allocation_weights_for_guides(monkeypatch, tmp_path):
    """남은 가이드 주제가 있으면 가이드 몫이 최소 비율(GUIDES_MIN_SHARE) 이상 — 오늘 실제 AI 여력과 무관하게 고정 조건으로."""
    import core
    import guides
    import manager
    monkeypatch.setattr(core, "llm_capacity_left", lambda: 300)
    monkeypatch.setattr(manager, "board", lambda: {"report": {}, "proposals": []})
    monkeypatch.setattr(guides, "pending", lambda: [("Blender", "g", "n", "t", None)] * 50)
    monkeypatch.setattr(manager, "_roundup_candidates", lambda: 3)
    monkeypatch.setattr(manager, "done_today", lambda kst=False: {"news": 0, "guides": 0, "roundups": 0})
    monkeypatch.setattr(manager, "PLAN_PATH", tmp_path / "plan.json")
    plan = manager.plan_today()
    assert plan["alloc"]["guides"] >= manager.GUIDES_MIN_SHARE
    assert plan["news_per_run"] >= 1


def test_ai_3d_gaussian_splatting_catalog_included():
    import guides
    titles = [t[3] for t in guides.CATALOG]
    assert any("가우시안 스플래팅" in t for t in titles)
    assert any("AI 이미지" in t for t in titles)


def test_manager_blocks_kitchen_feed_action():
    import manager
    act = {"type": "add_feed", "domain": "3D DCC", "url": "https://example.com/kitchen/rss"}
    assert manager._valid_action(act) is None


def test_guide_card_compact_view_badge():
    import build_site
    g = {
        "id": "blender-bevel",
        "title": "Blender Bevel 튜토리얼",
        "tool": "Blender",
        "group": "Modeling",
        "summary": "베벨 모디파이어 사용법",
        "params": [{"name": "Width", "desc": "폭"}]
    }
    html = build_site.guide_card(g, "../")
    assert "⚙️ Width" in html or "badge" in html


def test_gaussian_splatting_home_module_rendered():
    import build_site
    guides = [
        {"id": "gs-1", "title": "Gaussian Splatting 기초 1", "tool": "가우시안 스플래팅", "group": "Render", "summary": "설명 1"},
        {"id": "gs-2", "title": "Gaussian Splatting 기초 2", "tool": "가우시안 스플래팅", "group": "Render", "summary": "설명 2"},
        {"id": "gs-3", "title": "Gaussian Splatting 기초 3", "tool": "가우시안 스플래팅", "group": "Render", "summary": "설명 3"},
    ]
    html = build_site.gaussian_splatting_home_module(guides, "../")
    assert "Gaussian Splatting 핵심 기초 가이드 3선" in html
    assert "Gaussian Splatting 기초 1" in html
