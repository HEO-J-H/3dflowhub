from datetime import datetime, timedelta, timezone

import core

ITEM = {"title": "Src", "url": "https://example.com/a", "domain": "VFX", "summary": "요약",
        "title_ko": "제목", "tags": ["a"],
        "sections": [{"heading": f"H{i}", "body": f"B{i}"} for i in range(4)]}


def test_short_post_warning_and_error(monkeypatch):
    short_item = {
        "title": "Short",
        "title_ko": "짧은 글",
        "url": "https://example.com/short",
        "domain": "VFX",
        "sections": [{"heading": "Short", "body": "Too short body"}]
    }
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    core.build_post_html(short_item)
    assert "short post" in core.RUN_ERRORS


def test_validate_practical_3d_keywords(monkeypatch):
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    no_tool_data = {
        "title_ko": "일반 그래픽 뉴스",
        "summary": "툴 언급이 전혀 없는 일반 뉴스입니다.",
        "sections": [{"heading": "개요", "body": "일반적인 이야기만 포함되어 있습니다."}]
    }
    assert core.validate_practical_3d_keywords(no_tool_data) is False
    assert "low 3d depth" in core.RUN_ERRORS

    monkeypatch.setattr(core, "RUN_ERRORS", [])
    valid_tool_data = {
        "title_ko": "Maya 및 Blender 실무 활용",
        "summary": "Autodesk Maya와 Blender를 활용한 워크플로우.",
        "sections": [{"heading": "소개", "body": "ZBrush와 3ds Max를 연동하는 방법."}]
    }
    assert core.validate_practical_3d_keywords(valid_tool_data) is True
    assert "low 3d depth" not in core.RUN_ERRORS


def test_validate_practical_3d_density_low_and_high(monkeypatch):
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    low_density_data = {
        "title_ko": "일반 디자인 소식",
        "summary": "디자인에 대한 가벼운 이야기입니다.",
        "sections": [{"heading": "소개", "body": "툴 언급이 거의 없는 일반적인 디자인 소식으로 블렌더가 아주 가끔 언급됩니다."}]
    }
    assert core.validate_practical_3d_density(low_density_data) is False
    assert "low 3d density" in core.RUN_ERRORS

    monkeypatch.setattr(core, "RUN_ERRORS", [])
    high_density_data = {
        "title_ko": "Blender 및 3ds Max 렌더링 스크립트 워크플로우",
        "summary": "Blender와 3ds Max를 연동하여 자산 관리 스크립트 작성하기.",
        "sections": [
            {"heading": "Blender 설정", "body": "Blender 지오메트리 노드와 3ds Max maxscript 활용."},
            {"heading": "Maya 연동", "body": "Maya와 ZBrush 및 Houdini 파이프라인 통합."}
        ]
    }
    assert core.validate_practical_3d_density(high_density_data) is True
    assert "low 3d density" not in core.RUN_ERRORS


def test_ensure_minimum_content_depth_low_and_high(monkeypatch):
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    low_data = {
        "title_ko": "일반 소식",
        "summary": "일반적인 이야기입니다.",
        "sections": [{"heading": "개요", "body": "아무런 전문 용어가 없는 일반적인 내용입니다."}]
    }
    assert core.is_low_depth(low_data) is True
    assert core.ensure_minimum_content_depth(low_data) is False
    assert "low depth" in core.RUN_ERRORS

    monkeypatch.setattr(core, "RUN_ERRORS", [])
    long_and_rich_body = "Blender and ZBrush 3D modeling workflow with Houdini simulation. " * 150
    high_data = {
        "title_ko": "Blender 3D Modeling",
        "summary": "Blender and ZBrush 3D modeling workflow.",
        "sections": [{"heading": "Houdini Simulation", "body": long_and_rich_body}]
    }
    assert core.is_low_depth(high_data) is False
    assert core.ensure_minimum_content_depth(high_data) is True
    assert "low depth" not in core.RUN_ERRORS

def test_ads_inserted_top_middle_bottom(monkeypatch):
    monkeypatch.setattr(core, "AD_HTML", "<b>AD</b>")
    out = core.build_post_html(ITEM)
    assert out.count("<b>AD</b>") == 3
    assert out.index("flowhub-ad-top") < out.index("H0") < out.index("flowhub-ad-middle") < out.index("H2")
    assert out.rindex("flowhub-ad-bottom") > out.index("원문")


def test_single_section_ad_placement(monkeypatch):
    monkeypatch.setattr(core, "AD_HTML", "<b>AD</b>")
    single_item = {**ITEM, "sections": [{"heading": "Only", "body": "Body"}]}
    out = core.build_post_html(single_item)
    # 섹션이 1개뿐일 때, 중간 광고(middle)가 본문(part_2 / source 앞) 뒤에 한 번만 들어가므로 <b>AD</b>는 총 3번(top, middle, bottom) 포함됨
    assert out.count("<b>AD</b>") == 3
    # top은 본문 앞에, middle은 유일한 섹션 뒤(또는 본문 뒤), bottom은 맨 아래
    assert out.index("flowhub-ad-top") < out.index("Only") < out.index("flowhub-ad-middle") < out.index("원문")


def test_no_ads_when_unconfigured(monkeypatch):
    monkeypatch.setattr(core, "AD_HTML", "")
    monkeypatch.setattr(core, "ADSENSE_CLIENT", "")
    assert "flowhub-ad" not in core.build_post_html(ITEM)


def test_html_escaped():
    out = core.build_post_html({**ITEM, "sections": [{"heading": "<script>", "body": "x"}]})
    assert "<script>" not in out.split("원문")[0].replace("adsbygoogle", "")


def test_should_run():
    now = datetime.now(timezone.utc)
    assert core.should_run({"interval": "1시간 단위"}, {"last_run": None})
    assert not core.should_run({"interval": "1시간 단위"}, {"last_run": (now - timedelta(minutes=10)).isoformat()})
    assert core.should_run({"interval": "10분 단위"}, {"last_run": (now - timedelta(minutes=10)).isoformat()})


def test_duplicate_publish_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "PUBLISHED_LOG", tmp_path / "p.json")
    monkeypatch.setattr(core, "DRAFT_DIR", tmp_path / "d")
    monkeypatch.setattr(core, "TISTORY_ACCESS_TOKEN", "")
    assert core.publish_to_tistory(ITEM)["status"] == "draft_file"
    assert core.publish_to_tistory(ITEM)["status"] == "duplicate"


def test_collect_empty_feed(monkeypatch):
    class DummyFeed:
        entries = []

    monkeypatch.setattr(core, "generate_keywords", lambda doms, **kw: {d: ["test"] for d in doms})
    monkeypatch.setattr(core.feedparser, "parse", lambda src, **kw: DummyFeed())
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    
    res = core.collect(["VFX"], 5, set())
    assert res == []
    assert any("empty feed:" in err for err in core.RUN_ERRORS)


def test_extract_media_og_and_youtube():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup('<meta property="og:image" content="/img/a.jpg">'
                         '<iframe src="https://www.youtube.com/embed/abcdefghijk"></iframe>', "html.parser")
    m = core.extract_media(soup, "https://ex.com/post")
    assert m == {"image": "https://ex.com/img/a.jpg", "video": "https://www.youtube.com/watch?v=abcdefghijk"}


def test_extract_media_youtube_thumbnail_fallback():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup('<a href="https://youtu.be/abcdefghijk">v</a>', "html.parser")
    assert core.extract_media(soup, "https://ex.com")["image"].endswith("/abcdefghijk/hqdefault.jpg")


def test_register_category_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    assert core.register_category("VFX", "시뮬레이션") == "시뮬레이션"
    assert core.register_category("VFX", "새분류") == "새분류"
    assert "새분류" in core.load_categories()["VFX"]
    monkeypatch.setattr(core, "MAX_CATEGORIES_PER_DOMAIN", 1)
    assert core.register_category("VFX", "또다른") == core.load_categories()["VFX"][0]


def test_post_html_has_media_and_category(monkeypatch):
    item = {**ITEM, "category": "제작 사례", "insight": "실무 코멘트",
            "media": {"image": "https://ex.com/a.jpg", "video": "https://www.youtube.com/watch?v=abcdefghijk"}}
    monkeypatch.setattr(core, "TISTORY_EMBED_IMAGES", True)
    out = core.build_post_html(item)
    assert '<img src="https://ex.com/a.jpg"' in out and "이미지 출처" in out and "example.com" in out
    assert "youtube.com/embed/abcdefghijk" in out and "VFX › 제작 사례" in out
    assert "에디터 코멘트" in out and "실무 코멘트" in out
    monkeypatch.setattr(core, "TISTORY_EMBED_IMAGES", False)
    assert "<img" not in core.build_post_html(item)


def test_summarize_tags_string_normalization(monkeypatch):
    monkeypatch.setattr(core, "fetch_article", lambda url: ("본문 텍스트 충분히 길게 작성하여 통과하도록 함 " * 10, {"image": "", "video": ""}))
    monkeypatch.setattr(core, "llm", lambda *args, **kwargs: '{"title_ko": "제목", "domain": "VFX", "category": "시뮬레이션", "tags": "tag1, tag2 , tag3", "summary": "요약", "insight": "코멘트", "sections": [{"heading": "H1", "body": "B1"}]}')
    res = core.summarize({"title": "T", "url": "https://example.com/t", "hint_domain": "VFX", "rss_summary": ""})
    assert res["tags"] == ["tag1", "tag2", "tag3"]


def test_draft_header_roundtrip(tmp_path, monkeypatch):
    import tistory_publisher as tp
    monkeypatch.setattr(core, "DRAFT_DIR", tmp_path)
    item = {**ITEM, "category": "제작 사례", "notion_id": "abc123"}
    path = core._save_draft_file(item, "<p>x</p>")
    post = tp.parse_draft(__import__("pathlib").Path(path))
    assert post["title"] == "제목" and post["tags"] == ["a"]
    assert post["category"] == ("VFX", "제작 사례") and post["notion_id"] == "abc123"
    assert post["html"] == "<p>x</p>"


def test_merge_removes_seed_and_moves_counts(tmp_path, monkeypatch):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    core.register_category("VFX", "시뮬레이션")
    core.register_category("VFX", "Houdini 시뮬레이션")
    evolve.apply_merge("VFX", "시뮬레이션", "Houdini 시뮬레이션")
    cats = core.load_categories()["VFX"]
    assert "시뮬레이션" not in cats and "Houdini 시뮬레이션" in cats
    assert core.load_memory()["category_counts"]["VFX/Houdini 시뮬레이션"] == 2


def test_strategy_blocks_dead_feed_and_rejects_bad_suggestion(tmp_path, monkeypatch):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    core._save_json(core.MEMORY_PATH, {"runs": [], "feed_health": {"https://dead/feed": 3}})
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"lesson": "x", "prompt_notes": ["n1"], '
                        '"keyword_hints": {"VFX": ["houdini"]}, "feed_suggestions": [{"domain": "VFX", "url": "https://fake"}]}')
    monkeypatch.setattr(evolve, "feed_ok", lambda url, **k: False)
    st = evolve.update_strategy({"prompt_notes": [], "keyword_hints": {}, "extra_feeds": {}, "blocked_feeds": [], "history": []})
    assert "https://dead/feed" in st["blocked_feeds"] and st["prompt_notes"] == ["n1"]
    assert st["keyword_hints"]["VFX"] == ["houdini"] and not st["extra_feeds"]


def test_post_html_faq_and_related():
    item = {**ITEM, "faq": [{"q": "무료인가요?", "a": "네."}],
            "related": [{"url": "https://hjh1014.tistory.com/3", "title": "관련글"}]}
    out = core.build_post_html(item)
    assert "자주 묻는 질문" in out and "Q. 무료인가요?" in out
    assert "함께 보면 좋은 글" in out and 'href="https://hjh1014.tistory.com/3"' in out


def test_is_target_category():
    # 고수익 키워드(Maxscript, 애드온, 튜토리얼 등) 포함 여부 테스트 (대소문자 무시 및 안전한 처리)
    assert core.is_target_category("Maxscript automation guide for 3ds Max") is True
    assert core.is_target_category("Blender Geometry Nodes addon tutorial") is True
    assert core.is_target_category("Unreal Engine 5 workflow guide") is True
    assert core.is_target_category("블렌더 애드온 및 스크립트 작성 법") is True
    assert core.is_target_category("일반적인 일상 뉴스 소식") is False
    assert core.is_target_category("") is False
    assert core.is_target_category(None) is False


def test_normalize_category():
    assert core.normalize_category("ue5") == "Unreal Engine"
    assert core.normalize_category("3dsmax") == "3ds Max"
    assert core.normalize_category("blender3d") == "Blender"
    assert core.normalize_category("  custom tool  ") == "custom tool"
    assert core.normalize_category("") == ""


def test_short_post_warning_and_error(monkeypatch):
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    short_item = {**ITEM, "sections": [{"heading": "Short", "body": "Too short"}]}
    core.build_post_html(short_item)
    assert "short post" in core.RUN_ERRORS

def test_validate_post_length_strict(monkeypatch):
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    data_short = {"title_ko": "테스트", "sections": [{"heading": "H", "body": "짧은 내용"}]}
    assert core.validate_post_length(data_short) is False
    assert "short post" in core.RUN_ERRORS

    monkeypatch.setattr(core, "RUN_ERRORS", [])
    long_body = "긴 내용 " * 300
    data_long = {"title_ko": "테스트", "sections": [{"heading": "H", "body": long_body}]}
    assert core.validate_post_length(data_long) is True
    assert "short post" not in core.RUN_ERRORS


def test_pick_by_weights_prefers_heavy_domain():
    cands = [{"hint_domain": d, "url": f"{d}{i}"} for d in ("VFX", "AI 3D") for i in range(10)]
    picked = core.pick_by_weights(cands, ["VFX", "AI 3D"], 10, {"VFX": 0.8, "AI 3D": 0.2})
    assert sum(c["hint_domain"] == "VFX" for c in picked) == 8 and len(picked) == 10


def test_domain_weights_need_samples_and_keep_floor():
    import evolve
    few = {"by_group": {"VFX": {"posts": 2, "avg": 50}}}
    assert set(evolve.learn_domain_weights(few, {}).values()) == {0.25}
    many = {"by_group": {"VFX": {"posts": 6, "avg": 90}, "AI 3D": {"posts": 4, "avg": 10},
                         "3D DCC": {"posts": 1, "avg": 0}, "Game Engine": {"posts": 1, "avg": 0}}}
    w = evolve.learn_domain_weights(many, {})
    assert w["VFX"] > w["AI 3D"] > 0 and min(w.values()) >= 0.1 and abs(sum(w.values()) - 1) < 0.01


def test_is_target_category():
    assert core.is_target_category("Advanced Maxscript Tutorial for 3ds Max") is True
    assert core.is_target_category("Blender Geometry Nodes Addon Release") is True
    assert core.is_target_category("맥스스크립트 자동화 플러그인 가이드") is True
    assert core.is_target_category("General weather update in the city") is False
    assert core.is_target_category("Stock market crashes today") is False


def test_validate_url_scheme():
    assert core.validate_url_scheme("https://example.com/path") is True
    assert core.validate_url_scheme("http://example.com") is True
    assert core.validate_url_scheme("ftp://example.com") is False
    assert core.validate_url_scheme("javascript:alert(1)") is False
    assert core.validate_url_scheme("file:///etc/passwd") is False
    assert core.validate_url_scheme("invalid-url") is False
    assert core.validate_url_scheme("") is False


def test_simhash_detects_same_story_different_outlet():
    a = core.title_simhash("Epic Games releases Unreal Engine 5.8 with new PCG tools - 80 Level")
    b = core.title_simhash("Epic Games releases Unreal Engine 5.8 with new PCG tools")
    c = core.title_simhash("Blender 5.3 beta adds built-in Loop Tools")
    assert core.is_near_duplicate(a, [b]) and not core.is_near_duplicate(c, [a])


def test_strategy_survives_malformed_llm_json(tmp_path, monkeypatch):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    monkeypatch.setattr(evolve, "performance_table", lambda: {})
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"prompt_notes": null, "keyword_hints": {"VFX": "houdini"}, '
                        '"feed_suggestions": ["x"], "lesson": null}')
    st = evolve.update_strategy({"prompt_notes": [], "keyword_hints": {}, "extra_feeds": {}, "blocked_feeds": [],
                                 "history": []})
    assert st["keyword_hints"] == {} and "strategy_updated_at" in st


def test_merge_cycle_does_not_hide_both(tmp_path, monkeypatch):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    core.register_category("VFX", "A분류")
    core.register_category("VFX", "B분류")
    evolve.apply_merge("VFX", "A분류", "B분류")
    evolve.apply_merge("VFX", "B분류", "A분류")
    cats = core.load_categories()["VFX"]
    assert "A분류" in cats and "B분류" not in cats


def test_normalize_summary_coerces_shapes():
    d = core.normalize_summary({"sections": ["본문만"], "category": ["X"], "domain": "?"}, {**ITEM, "hint_domain": "VFX"})
    assert d["sections"] == [{"heading": "내용", "body": "본문만"}] and d["category"] == "X"
    assert d["title_ko"] == "Src" and d["domain"] == "VFX"


def test_category_index_stays_within_domain():
    import tistory_publisher as tp
    labels = ["카테고리 없음", "3D DCC", "- 튜토리얼", "Game Engine", "- 엔진 업데이트", "- 튜토리얼"]
    assert tp.pick_category_index(labels, "Game Engine", "튜토리얼") == 5
    assert tp.pick_category_index(labels, "3D DCC", "튜토리얼") == 2
    assert tp.pick_category_index(labels, "Game Engine", "없는분류") == 3
    assert tp.pick_category_index(labels, "VFX", "x") == -1


def test_merge_json_unions_lists_and_keeps_max():
    a = {"runs": [{"at": 1}], "cnt": {"x": 2}, "lessons": ["a"]}
    b = {"runs": [{"at": 1}, {"at": 2}], "cnt": {"x": 5, "y": 1}, "lessons": ["a", "b"]}
    m = core.merge_json(a, b)
    assert m["runs"] == [{"at": 1}, {"at": 2}] and m["cnt"] == {"x": 5, "y": 1} and m["lessons"] == ["a", "b"]


def test_filter_cg_context_strict():
    # 1. 5중 이상 다중 CG/3D 맥락 검증: 일반 명사 도구명(Maya, Unity, Nuke, Blender 등) 등장 시 무관 맥락 차단
    assert core.filter_cg_context_strict("Discovery of ancient Maya civilization in the jungle") is False
    assert core.filter_cg_context_strict("Best kitchen blender for smoothie recipes with food processor") is False
    assert core.filter_cg_context_strict("Unity stock shares drop in market economy dividend") is False
    assert core.filter_cg_context_strict("Nuclear nuke missile test in international politics") is False
    assert core.filter_cg_context_strict("Harry Houdini magic escape illusionist show") is False

    # 2. CG/3D 전문 문맥 및 포맷 토큰이 충분히 공존하는 경우 정상 통과
    assert core.filter_cg_context_strict("Blender 3D modeling and geometry nodes tutorial workflow with Python and USD", tool_name="blender") is True
    assert core.filter_cg_context_strict("Autodesk Maya character rigging and animation rendering pipeline", tool_name="maya") is True
    assert core.filter_cg_context_strict("Foundry Nuke VFX compositing pipeline update") is True
    assert core.filter_cg_context_strict("General tech news without any homonyms") is True


def test_filter_strict_offtopic():
    assert core.filter_strict_offtopic("Discovery of ancient Maya civilization in the jungle") is False
    assert core.filter_strict_offtopic("Blender 3D modeling workflow", tool_name="blender") is True


def test_filter_offtpic_homonyms():
    assert core.filter_offtpic_homonyms("Discovery of ancient Maya civilization in the jungle") is False
    assert core.filter_offtpic_homonyms("Blender 3D modeling workflow", tool_name="blender") is True


def test_filter_homonym_3d_content():
    # 1. 마야 문명 / 주방용 블렌더 / 핵무기 nuke 등 동음이의어 무관 뉴스는 차단되어야 함
    item_maya_civilization = {"title": "New discoveries in Maya civilization and ancient pyramids", "rss_summary": "Historical research on indigenous people."}
    item_kitchen_blender = {"title": "Best kitchen blenders for making smoothies in 2026", "rss_summary": "Home appliance review for cooking."}
    item_nuclear_nuke = {"title": "Nuclear nuke tensions rise in international politics", "rss_summary": "Military missile defense updates."}
    item_unity_stock = {"title": "Unity stock plummets amid market economy downturn", "rss_summary": "Financial dividends and shares."}
    item_houdini_magician = {"title": "Harry Houdini escape trick anniversary", "rss_summary": "Famous magician illusionist history."}

    assert core.filter_homonym_3d_content(item_maya_civilization) is False
    assert core.filter_homonym_3d_content(item_kitchen_blender) is False
    assert core.filter_homonym_3d_content(item_nuclear_nuke) is False
    assert core.filter_homonym_3d_content(item_unity_stock) is False
    assert core.filter_homonym_3d_content(item_houdini_magician) is False

    # 2. 동음이의어 단어가 포함되어 있더라도 3D/CG 전문 맥락(Blender 3D, Maya 3D rendering 등)이 함께 있으면 정상 통과되어야 함
    item_valid_blender = {"title": "Blender 5.0 release with new geometry nodes workflow", "rss_summary": "3D modeling and rendering software update."}
    item_valid_maya = {"title": "Autodesk Maya rigging tutorial for 3D character animation", "rss_summary": "CGI digital production guide."}
    item_valid_nuke = {"title": "Foundry Nuke compositing workflow for VFX pipeline", "rss_summary": "Visual effects video production."}

    assert core.filter_homonym_3d_content(item_valid_blender) is True
    assert core.filter_homonym_3d_content(item_valid_maya) is True
    assert core.filter_homonym_3d_content(item_valid_nuke) is True


def test_offtopic_article_is_skipped(monkeypatch):
    monkeypatch.setattr(core, "fetch_article", lambda url: ("x" * 300, {"image": "", "video": ""}))
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"title_ko": "날씨", "relevance": 1, '
                        '"sections": [{"heading": "h", "body": "b"}]}')
    assert core.summarize({"title": "Weather", "url": "https://ex.com/w", "hint_domain": "VFX", "rss_summary": ""}) is None

def test_filter_off_topic():
    # 3D 무관한 개발자 피드, 로보틱스/자율주행, 비-3D 인프라 뉴스는 철저히 필터링되는지 검증
    assert core.filter_off_topic("Nvidia Autonomous Vehicle Robotics Platform Update") is True
    assert core.filter_off_topic("Data center cloud computing infrastructure expansion") is True
    assert core.filter_off_topic("Latest smartphone hardware review and specs") is True
    
    # 실무 3D, Blender, Maya, 3ds Max 등 핵심 3D 콘텐츠는 필터링되지 않아야 함 (False 반환)
    assert core.filter_off_topic("Blender 5.0 Geometry Nodes and Python Scripting Tutorial") is False
    assert core.filter_off_topic("Autodesk Maya character rigging and V-Ray rendering workflow") is False


def test_filter_offtopic_news():
    cands = [
        {"title": "Blender 5.0 Release Notes", "rss_summary": "New features", "url": "https://example.com/1"},
        {"title": "프로배구 V리그 개막전 하이라이트", "rss_summary": "배구 경기 소식", "url": "https://example.com/volleyball"},
        {"title": "오페라 공연 할인 이벤트 및 특가 쿠폰", "rss_summary": "할인 안내", "url": "https://example.com/sale"},
        {"title": "Unreal Engine 5 Nanite update", "rss_summary": "3D engine updates", "url": "https://example.com/2"}
    ]
    filtered = core.filter_offtopic_news(cands)
    assert len(filtered) == 2
    titles = [c["title"] for c in filtered]
    assert "Blender 5.0 Release Notes" in titles
    assert "Unreal Engine 5 Nanite update" in titles


def test_filter_off_topic_feeds():
    cands = [
        {"title": "Blender 5.0 Release Notes", "rss_summary": "New features", "url": "https://example.com/1"},
        {"title": "New iPhone 17 Pro Hardware Review", "rss_summary": "Smartphone specs", "url": "https://example.com/2"},
        {"title": "PS5 Console Gaming News", "rss_summary": "Console details", "url": "https://example.com/3"}
    ]
    filtered = core.filter_off_topic_feeds(cands)
    assert len(filtered) == 1
    assert "Blender" in filtered[0]["title"]


def test_filter_content_quality_strict(monkeypatch):
    # 실무 3D 툴 및 스크립트 관련 키워드가 없는 일반 IT 뉴스는 엄격하게 off-topic으로 필터링되어야 함
    monkeypatch.setattr(core, "fetch_article", lambda url: ("General smartphone hardware review without tool or script info.", {"image": "", "video": ""}))
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"title_ko": "일반 하드웨어 리뷰", "relevance": 8, "summary": "리뷰", "sections": [{"heading": "h", "body": "b"}]}')
    assert core.summarize({"title": "Hardware Review", "url": "https://ex.com/hw", "hint_domain": "VFX", "rss_summary": ""}) is None
    assert "off-topic" in core.RUN_ERRORS


def test_llm_budget_blocks_after_limit(monkeypatch):
    core._save_json(core.CONFIG_PATH, {"llm_daily_budget": 2})
    monkeypatch.setattr(core, "LLM_API_KEY", "k")

    class R:
        ok, status_code, headers = True, 200, {}
        def json(self): return {"choices": [{"message": {"content": "hi"}}]}
    monkeypatch.setattr(core.requests, "post", lambda *a, **k: R())
    assert core.llm("a") == "hi" and core.llm("b") == "hi"
    import pytest
    with pytest.raises(core.LLMBudgetExceeded):
        core.llm("c")
    assert core.llm_usage_today() == 2


def test_merge_json_remote_wins_and_no_resurrection():
    remote = {"runs": [2, 3, 4], "state": {"last_run": "2026-10-16T05:00:00"}, "blocked": ["b"], "name": "remote"}
    local = {"runs": [1, 2, 3, 9], "state": {"last_run": "2026-10-16T04:00:00"}, "blocked": ["a", "b"], "name": "local"}
    m = core.merge_json(remote, local)
    assert m["runs"] == [2, 3, 4, 9]          # 원격이 잘라낸 1 은 되살아나지 않고, 로컬 새 항목 9 만 추가
    assert m["state"]["last_run"] == "2026-10-16T05:00:00" and m["name"] == "remote"
    assert m["blocked"] == ["b"]              # 원격에서 제거된 a 는 복구 안 됨


def test_llm_usage_sums_sources():
    day = core.llm_day()  # Gemini 리셋 기준(태평양 자정) 날짜
    core._save_json(core.LLM_USAGE_PATH, {day: {"ci": 30, "local": 5}})
    assert core.llm_usage_today() == 35
    merged = core.merge_json({day: {"ci": 40}}, {day: {"ci": 30, "local": 7}})
    assert merged[day] == {"ci": 40, "local": 7}


def test_ci_commit_merges_concurrent_memory(tmp_path, monkeypatch):
    import subprocess

    def git(cwd, *a):
        return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout

    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(remote), str(seed))
    for c in (seed,):
        git(c, "config", "user.email", "t@t"); git(c, "config", "user.name", "t")
    (seed / "memory").mkdir()
    core._save_json(seed / "memory" / "m.json", {"runs": [1], "n": 1})
    (seed / "TODO.md").write_text("- [x] done\n")
    git(seed, "add", "-A"); git(seed, "commit", "-qm", "init"); git(seed, "push", "-q", "origin", "main")

    ci = tmp_path / "ci"
    git(tmp_path, "clone", "-q", str(remote), str(ci))
    git(ci, "config", "user.email", "t@t"); git(ci, "config", "user.name", "t")
    # 다른 실행이 먼저 push
    core._save_json(seed / "memory" / "m.json", {"runs": [1, 2], "n": 5})
    git(seed, "commit", "-qam", "other"); git(seed, "push", "-q", "origin", "main")
    # 이번 실행: 오래된 checkout 에서 memory 변경 + 새 글
    core._save_json(ci / "memory" / "m.json", {"runs": [1, 3], "n": 2})
    (ci / "content").mkdir(); (ci / "content" / "p.json").write_text("{}")
    monkeypatch.setattr(core, "ROOT", ci)
    assert core.ci_commit(["memory/", "content/", "TODO.md"], "run") is True
    final = tmp_path / "final"
    git(tmp_path, "clone", "-q", str(remote), str(final))
    m = core._load_json(final / "memory" / "m.json", {})
    assert m == {"runs": [1, 2, 3], "n": 5} and (final / "content" / "p.json").exists()
    assert (final / "TODO.md").read_text() == "- [x] done\n"


def test_site_head_scripts_only_with_valid_ids():
    import build_site
    core._save_json(core.CONFIG_PATH, {"goatcounter_code": "3dflowhub", "adsense_client": "ca-pub-1234567890123456"})
    h = build_site.head_scripts()
    assert "3dflowhub.goatcounter.com/count" in h and "client=ca-pub-1234567890123456" in h
    core._save_json(core.CONFIG_PATH, {"goatcounter_code": "x\"><script>", "adsense_client": "bad"})
    assert build_site.head_scripts() == ""  # 잘못된 값은 삽입하지 않음 (스크립트 주입 방지)


def test_custom_domain_is_applied_and_used_in_prompt(monkeypatch):
    monkeypatch.setattr(core, "DOMAINS", dict(core.DOMAINS))
    monkeypatch.setattr(core, "DOMAIN_META", dict(core.DOMAIN_META))
    monkeypatch.setattr(core, "SEED_CATEGORIES", dict(core.SEED_CATEGORIES))
    added = core.apply_custom_domains({"custom_domains": {
        "3D 프린팅": {"seeds": ["Bambu Lab"], "feeds": ["https://ex.com/feed", "bad"], "icon": "🖨️", "about": "3D printing"},
        "VFX": {"seeds": ["x"]}}})  # 기본 분야 덮어쓰기는 무시
    assert added == ["3D 프린팅"] and core.DOMAINS["3D 프린팅"]["feeds"] == ["https://ex.com/feed"]
    assert core.DOMAIN_META["3D 프린팅"]["slug"].startswith("x-") and "3D printing" in core.domain_topics()
    assert core.DOMAINS["VFX"]["seeds"] != ["x"]


def test_notion_off_uses_github_data(monkeypatch):
    core._save_json(core.CONFIG_PATH, {"save_notion": False})
    monkeypatch.setattr(core, "NOTION_TOKEN", "x")
    assert core._notion() is None
    core._save_json(core.POSTS_DIR / "2026-10-16-a.json", {"title_ko": "가", "url": "https://ex.com/a", "domain": "VFX",
                                                           "category": "컴포지팅", "collected_at": "2026-10-16"})
    rows = core.fetch_dashboard_rows()
    assert rows[0]["제목"] == "가" and rows[0]["사이트"].endswith("/p/2026-10-16-a.html")
    rel = core.related_posts(None, {"url": "https://ex.com/b", "domain": "VFX", "category": "컴포지팅"})
    assert rel and rel[0]["url"].startswith(core.SITE_URL)


def test_save_config_keeps_other_keys():
    core.save_config({"goatcounter_code": "3dflowhub", "custom_domains": {"X": {}}})
    core.save_config({"interval": "계속"})
    c = core._load_json(core.CONFIG_PATH, {})
    assert c["goatcounter_code"] == "3dflowhub" and "X" in c["custom_domains"] and c["interval"] == "계속"


def test_domain_weights_stay_positive_with_many_domains(monkeypatch):
    import evolve
    doms = {f"D{i}": {} for i in range(9)}
    monkeypatch.setattr(core, "DOMAINS", doms)
    perf = {"by_group": {d: {"posts": 2, "avg": (i + 1) * 10} for i, d in enumerate(doms)}}
    w = evolve.learn_domain_weights(perf, {})
    assert min(w.values()) > 0 and w["D8"] > w["D0"] and abs(sum(w.values()) - 1) < 0.01


def test_empty_domain_selection_collects_nothing():
    stats = core.run_pipeline(3, [], publish=False)
    assert stats["collected"] == 0 and "no domains selected" in stats["errors"]


def test_opro_trajectory_scores_and_keeps_notes_until_evaluated(monkeypatch):
    import evolve
    runs = [{"strategy_ver": "a", "collected": 10, "saved": 9}, {"strategy_ver": "b", "collected": 10, "saved": 4,
                                                                  "offtopic": 4}]
    t = evolve.score_trajectory(runs, {"a": ["n1"], "b": ["n2"]})
    assert [x["ver"] for x in t] == ["b", "a"] and t[-1]["score"] == 0.9
    monkeypatch.setattr(evolve, "performance_table", lambda: {})
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"prompt_notes": ["new"], "lesson": "x"}')
    st = {"prompt_notes": ["old"], "keyword_hints": {}, "extra_feeds": {}, "blocked_feeds": [], "history": []}
    st = evolve.update_strategy(st)
    assert st["prompt_notes"] == ["old"]  # 현재 가이드 실행 기록 0회 → 교체 보류
    ver = core.strategy_version(["old"])
    core._save_json(core.MEMORY_PATH, {"runs": [{"strategy_ver": ver, "collected": 3, "saved": 1}] * 3})
    st = evolve.update_strategy(st)
    assert st["prompt_notes"] == ["new"]


def test_strategy_due_is_adaptive():
    import evolve
    from datetime import datetime, timedelta, timezone
    ago = lambda h: (datetime.now(timezone.utc) - timedelta(hours=h)).isoformat(timespec="seconds")  # noqa: E731
    st = {"prompt_notes": ["n"], "strategy_updated_at": ago(2)}
    ver = core.strategy_version(["n"])
    core._save_json(core.MEMORY_PATH, {"runs": [{"strategy_ver": ver, "collected": 3}] * 3})
    assert evolve.strategy_due(st) is False          # 2시간, 표본 9건 < 15
    core._save_json(core.MEMORY_PATH, {"runs": [{"strategy_ver": ver, "collected": 5}] * 3})
    assert evolve.strategy_due(st) is True           # 표본 15건 충족 → 6시간 안 기다림
    assert evolve.strategy_due({**st, "strategy_updated_at": ago(0.5)}) is False  # 최소 1시간 간격
    assert evolve.strategy_due({**st, "strategy_updated_at": ago(7)}) is True


def test_interleave_by_source_breaks_single_site_dominance():
    c = [{"hint_domain": "3D DCC", "source": "blendernation.com", "t": i} for i in range(3)] + \
        [{"hint_domain": "3D DCC", "source": "reddit.com", "t": 9}]
    out = core.interleave_by_source(c)
    assert [x["source"] for x in out[:2]] == ["blendernation.com", "reddit.com"]


def test_topic_is_normalized_to_fixed_types():
    d = core.normalize_summary({"sections": ["x"], "category": "Blender", "topic": "튜토리얼·팁"}, {**ITEM, "hint_domain": "3D DCC"})
    assert d["topic"] == "튜토리얼·팁" and d["category"] == "Blender"
    d = core.normalize_summary({"sections": ["x"], "topic": "아무거나"}, {**ITEM, "hint_domain": "3D DCC"})
    assert d["topic"] == core.DEFAULT_TOPIC


def test_tool_names_follow_merges_and_reject_topics():
    core.register_category("Game Engine", "Unreal Engine")
    m = core.load_memory(); m["category_merges"] = {"Game Engine/UE5": "Unreal Engine"}; core._save_json(core.MEMORY_PATH, m)
    assert core.register_category("Game Engine", "UE5") == "Unreal Engine"
    assert core.register_category("Game Engine", "튜토리얼·팁") == "기타 엔진"   # 유형 이름은 도구 불가 → 기타
    assert core.register_category("3D DCC", "Substance 3D/Painter") == "Substance 3D·Painter"


def test_topic_chips_use_root_relative_links(tmp_path, monkeypatch):
    import build_site
    monkeypatch.setattr(build_site, "OUT", tmp_path / "site")
    for i in range(35):  # 페이지네이션(30개) 발생
        core._save_json(core.POSTS_DIR / f"2026-10-16-{i:03d}.json", {"title_ko": f"t{i}", "url": f"https://e/{i}",
                        "domain": "3D DCC", "category": "Blender", "topic": "튜토리얼·팁", "collected_at": f"2026-10-16T00:{i:02d}"})
    build_site.build()
    html2 = (tmp_path / "site" / "c" / "3d-dcc" / "blender" / "page" / "2" / "index.html").read_text(encoding="utf-8")
    assert 'href="../../../../../c/3d-dcc/blender/tutorial/"' in html2


def test_glossary_fixes_transliterated_tool_names():
    assert core.fix_terms("맥로스크립트로 3DS 맥스 자동화") == "MacroScript로 3ds Max 자동화"
    assert core.fix_terms("블렌더(Blender) 지오메트리 노드") == "Blender Geometry Nodes"
    assert core.fix_terms("맥스 스크립트") == "MAXScript"
    d = core.apply_glossary({"title_ko": "블렌더 튜토리얼", "summary": "", "tags": ["블렌더"], "sections": [], "faq": []})
    assert d["title_ko"] == "Blender 튜토리얼" and "블렌더" in d["tags"] and "Blender" in d["tags"]


def test_normalize_category():
    assert core.normalize_category("  blender  ") == "blender"
    assert core.normalize_category("3ds   Max") == "3ds Max"
    assert core.normalize_category("   ") == ""
    assert core.normalize_category(None) == ""


def test_user_glossary_from_config():
    core._save_json(core.CONFIG_PATH, {"glossary": {"RailClone": "레일클론|레일 클론"}})
    assert core.fix_terms("레일 클론 플러그인") == "RailClone 플러그인"


def test_learned_glossary_matches_whole_words_only():
    core._save_json(core.MEMORY_PATH, {"glossary_learned": {"메타휴먼": "MetaHuman", "스타": "Star"}})
    assert core.fix_terms("메타휴먼을 활용") == "MetaHuman을 활용"
    assert core.fix_terms("스타일라이즈드 셰이딩") == "스타일라이즈드 셰이딩"   # 다른 단어 훼손 없음
    assert core.fix_terms("스타 개발자") == "Star 개발자"


def test_audit_terms_filters_fragments_and_brands(monkeypatch):
    import evolve
    core._save_json(core.POSTS_DIR / "2026-10-16-x.json", {"title_ko": "스피드트리 구글 스타", "summary": "", "sections": []})
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"terms": {"스피드트리": "SpeedTree", "구글": "Google", "스타": "Star"}}')
    assert evolve.audit_terms() == {"스피드트리": "SpeedTree"}


def test_http_error_feed_is_not_counted_as_empty(monkeypatch):
    class R:
        status_code = 429
        content = b""
        def raise_for_status(self):
            raise core.requests.HTTPError("429 Too Many Requests")
    monkeypatch.setattr(core.requests, "get", lambda *a, **k: R())
    import pytest
    with pytest.raises(core.requests.HTTPError):
        core.fetch_feed("https://www.reddit.com/r/Maxscript/.rss")


def test_generate_keywords_removes_duplicates_across_domains(monkeypatch):
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"keywords": ["Blender 4.2", "Houdini 20"]}')
    kws = core._generate_keywords_llm(["3D DCC", "VFX"], per_domain=2)
    all_kws = [k.lower() for domain_list in kws.values() for k in domain_list]
    assert len(all_kws) == len(set(all_kws))


def test_generate_keywords_unique_normalization():
    # 중복 항목이 포함된 풀/전략 키워드가 주어졌을 때 generate_keywords가 고유 키워드만 반환하는지 테스트
    core._save_json(core.STRATEGY_PATH, {"tool_interest": {"3D DCC": ["Blender", "Blender", "Maya"]}})
    kws = core.generate_keywords(["3D DCC"], per_domain=5)
    for domain, kw_list in kws.items():
        assert kw_list == list(dict.fromkeys(kw_list))
        assert len(kw_list) == len(set(k.lower() for k in kw_list))


def test_generate_keywords_removes_duplicates_between_domains_retry(monkeypatch):
    monkeypatch.setattr(core, "DOMAINS", {
        "3D DCC": {"seeds": ["SharedKey", "UniqueA"], "feeds": []},
        "VFX": {"seeds": ["SharedKey", "UniqueB"], "feeds": []}
    })
    kws = core.generate_keywords(["3D DCC", "VFX"], per_domain=2)
    all_flat = [kw for lst in kws.values() for kw in lst]
    # SharedKey가 도메인 간 중복되므로 제거되어야 함
    assert len(all_flat) == len(set(all_flat))
    assert "SharedKey" not in kws["VFX"] or "SharedKey" not in kws["3D DCC"]


def test_generate_keywords_uses_cache(monkeypatch, tmp_path):
    core._save_json(core.CONFIG_PATH, {"llm_keywords": True})
    monkeypatch.setattr(core, "KEYWORD_CACHE_PATH", tmp_path / "kc.json")
    calls = []
    monkeypatch.setattr(core, "_generate_keywords_llm", lambda d, p=2: calls.append(1) or {x: ["k"] for x in d})
    monkeypatch.setattr(core, "llm_usage_today", lambda: 0)
    core.generate_keywords(["VFX"])
    core.generate_keywords(["VFX"])
    assert len(calls) == 1  # 두 번째는 캐시


def test_curation_last_event_wins(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "CURATION_PATH", tmp_path / "cur.json")
    core.set_curation({"a": "pick", "b": "hide"})
    core.set_curation({"a": "", "b": "pick"})
    assert core.curation_state() == {"b": "pick"}


def test_roundup_skips_when_budget_low(monkeypatch):
    import evolve
    monkeypatch.setattr(core, "llm_budget_left", lambda: 0)
    assert evolve.write_roundups() == []


def test_prefilter_only_filters_generic_search():
    gn = "https://news.google.com/rss/search?q=x"
    cands = [{"source": gn, "title": "Stock market falls on Fed news - Reuters", "rss_summary": "", "url": ""},
             {"source": gn, "title": "Blender 5.1 adds new Geometry Nodes - CG Channel", "rss_summary": "", "url": ""},
             {"source": "https://www.reddit.com/r/3dsmax/.rss", "title": "assign material with same name",
              "rss_summary": "", "url": ""}]
    kept = core.prefilter(cands)
    assert [c["title"][:5] for c in kept] == ["Blend", "assig"]


def test_collect_prefilters_empty_or_irrelevant_titles(monkeypatch):
    class DummyEntry:
        def __init__(self, title, link="https://example.com/item"):
            self._dict = {"title": title, "link": link}
        def get(self, key, default=None):
            return self._dict.get(key, default)

    class DummyFeed:
        entries = [
            DummyEntry(""),
            DummyEntry("New 2026 Smartphone Review and Hardware specs"),
            DummyEntry("Blender 5.0 Release Notes")
        ]

    monkeypatch.setattr(core, "generate_keywords", lambda doms, **kw: {d: ["test"] for d in doms})
    monkeypatch.setattr(core.feedparser, "parse", lambda src, **kw: DummyFeed())
    monkeypatch.setattr(core, "RUN_ERRORS", [])
    
    res = core.collect(["3D DCC"], 5, set())
    assert len(res) == 1
    assert "Blender" in res[0]["title"]
    assert core.RUN_ERRORS.count("prefiltered") >= 2


def test_tool_interest_needs_enough_views(monkeypatch):
    import evolve
    monkeypatch.setattr(core, "_load_json", lambda path, default=None: {} if "performance" in str(path) else default)
    assert evolve.learn_tool_interest() == {}


def test_llm_falls_back_when_primary_quota_exhausted(monkeypatch, tmp_path):
    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.headers = code, body, {}
            self.ok, self.text = code == 200, __import__("json").dumps(body)

        def json(self):
            return self._b

    def fake_post(url, **kw):
        if "groq" in url:
            return R(200, {"choices": [{"message": {"content": "from groq"}}]})
        return R(429, {"error": "You exceeded your current quota", "quotaId": MSG[0]})

    MSG = ["GenerateRequestsPerDayPerProjectPerModel-FreeTier"]
    monkeypatch.setattr(core, "LLM_API_KEY", "x")
    monkeypatch.setattr(core, "LLM_QUOTA_PATH", tmp_path / "q.json")
    monkeypatch.setattr(core, "LLM_FALLBACK_PATH", tmp_path / "fb.json")
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setattr(core.requests, "post", fake_post)
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    assert core.llm("hi") == "from groq"
    assert core.llm_quota_status()["exhausted"]          # 주 공급자는 오늘 소진으로 기록
    assert core.llm_fallback_usage() == {"groq": 1}
    # 분당 제한(문구에 quota 포함)은 오늘 끄지 않음 — 10/25 3회 만에 하루 소진으로 오인
    core._save_json(core.LLM_QUOTA_PATH, {})
    MSG[0] = "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
    assert core.llm("hi") == "from groq"
    assert not core.llm_quota_status()["exhausted"]


def test_gsc_opportunities(monkeypatch, tmp_path):
    import gsc
    monkeypatch.setattr(gsc, "GSC_PATH", tmp_path / "g.json")
    core._save_json(gsc.GSC_PATH, {"queries": [
        {"key": "maxscript material", "clicks": 1, "impressions": 50, "ctr": 0.02, "position": 11.0},
        {"key": "blender 5", "clicks": 9, "impressions": 30, "ctr": 0.3, "position": 3.0}]})
    assert gsc.top_queries() == ["maxscript material", "blender 5"]
    assert [r["key"] for r in gsc.opportunities()] == ["maxscript material"]
    monkeypatch.delenv("GSC_SERVICE_ACCOUNT", raising=False)
    assert gsc.collect() is None


def test_scheduled_run_uses_fallback_when_primary_spent(monkeypatch):
    core._save_json(core.CONFIG_PATH, {"llm_daily_budget": 1})
    core._save_json(core.LLM_USAGE_PATH, {core.llm_day(): {"ci": 5}})
    monkeypatch.setenv("GROQ_API_KEY", "g")
    called = []
    monkeypatch.setattr(core, "run_pipeline", lambda *a, **k: called.append(1) or {"saved": 0, "published": 0})
    monkeypatch.setattr(core, "load_config", lambda: {"interval": "1시간 단위", "max_items": 3, "burst_items": 3,
                                                      "domains": [], "publish": False})
    core.run_from_config(force=True)
    assert called  # 예비 AI 가 있으면 Gemini 소진이어도 수집 진행


def test_keywords_without_ai_rotate_and_use_interest(monkeypatch):
    monkeypatch.setattr(core, "llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("AI 호출 금지")))
    core._save_json(core.STRATEGY_PATH, {"tool_interest": {"3D DCC": ["3ds Max"]}})
    a = core.generate_keywords(["3D DCC", "VFX"])
    b = core.generate_keywords(["3D DCC", "VFX"])
    assert a["3D DCC"][0] == "3ds Max" and len(a["VFX"]) == 2
    assert a != b  # 실행마다 순환


def test_manager_review_decide_apply(monkeypatch, tmp_path):
    import manager
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    monkeypatch.setattr(core, "llm_budget_left", lambda: 100)
    manager.send_message("3ds Max 글이 더 많았으면 해")
    mid = manager.board()["messages"][0]["id"]
    fake = {"summary": "오늘 7일 저장 10건.",
            "proposals": [{"title": "3ds Max 키워드 강화", "category": "수집", "evidence": "3ds Max 조회 1위",
                           "proposal": "키워드 추가", "expected": "+20%", "effort": "낮음",
                           "action": {"type": "keyword_hints", "domain": "3D DCC", "keywords": ["MAXScript plugin"]}},
                          {"title": "주기 변경", "category": "운영·비용", "evidence": "-", "proposal": "-", "effort": "낮음",
                           "action": {"type": "set_config", "key": "rm_rf", "value": 1}}],  # 허용 안 된 키 → 행동 제거
            "replies": [{"id": mid, "text": "네, 키워드를 늘리겠습니다."}]}
    monkeypatch.setattr(core, "llm", lambda *a, **k: __import__("json").dumps(fake, ensure_ascii=False))
    manager.review(force=True)
    b = manager.board()
    assert b["report"]["text"] and b["messages"][0]["reply"].startswith("네")
    p1, p2 = sorted(b["proposals"], key=lambda p: p["title"])
    assert p2["action"] is None and p1["action"]["type"] == "keyword_hints"
    manager.decide(p1["id"], "accepted", "좋아요")
    assert manager.apply_accepted() and "MAXScript plugin" in core.load_strategy()["keyword_hints"]["3D DCC"]
    assert manager.apply_accepted() == []          # 두 번 반영하지 않음
    manager.decide(p2["id"], "rejected", "필요 없음")
    assert manager.acceptance_rate() == 0.5


def test_guides_generate_and_render(monkeypatch, tmp_path):
    import guides, build_site
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path / "guides")
    monkeypatch.setattr(guides, "find_videos", lambda *q, n=2: [{"id": "MP0iUACTy6s", "title": "Bend", "author": "K"}])
    monkeypatch.setattr(core, "llm_budget_left", lambda: 999)
    fake = {"summary": "휘게 함", "when": ["파이프"], "steps": ["Modifier List 에서 Bend", "Angle 조절", "Direction 조절", "Limit 설정"],
            "params": [{"name": "Angle", "desc": "각도"}, {"name": "Direction", "desc": "방향"}], "examples": [{"title": "파이프", "steps": ["a"]}],
            "mistakes": [{"mistake": "세그먼트 부족", "fix": "늘리기"}], "related": ["Twist"]}
    monkeypatch.setattr(core, "llm", lambda *a, **k: __import__("json").dumps(fake, ensure_ascii=False))
    monkeypatch.setattr(guides, "CATALOG", guides.CATALOG[2:3])
    assert guides.write_guides(1) and guides.pending() == []
    g = guides.load_all()[0]
    assert g["mistakes"] == ["세그먼트 부족 → 늘리기"] and g["videos"][0]["id"] == "MP0iUACTy6s"
    monkeypatch.setattr(build_site, "OUT", tmp_path / "site")
    (tmp_path / "site").mkdir()
    build_site.build_learn([g])
    html = (tmp_path / "site" / "learn" / g["id"] / "index.html").read_text(encoding="utf-8")
    assert 'data-id="MP0iUACTy6s"' in html and '"@type": "HowTo"' in html and "세그먼트 부족" in html


def test_auto_plan_and_auto_accept(monkeypatch, tmp_path):
    import manager, guides
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    monkeypatch.setattr(manager, "PLAN_PATH", tmp_path / "plan.json")
    monkeypatch.setattr(core, "llm_capacity_left", lambda: 246)
    monkeypatch.setattr(core, "llm_budget_left", lambda: 246)
    monkeypatch.setattr(manager, "_roundup_candidates", lambda: 0)          # 정리할 거리 없음 → 뉴스로
    monkeypatch.setattr(guides, "pending", lambda: [("3ds Max", "모디파이어", "Bend modifier", "Bend", None)])
    p = manager.plan_today()
    assert p["alloc"]["roundups"] == 0 and p["roundups_now"] == 0
    assert p["news_per_run"] >= 1 and p["guides_now"] <= 1
    monkeypatch.setattr(core, "llm_capacity_left", lambda: 3)                 # 여력 없음 → 아무것도 안 함
    p = manager.plan_today()
    assert p["news_per_run"] == 0 and p["guides_now"] == 0

    core._save_json(core.CONFIG_PATH, {"auto_mode": True})
    fake = {"summary": "s", "allocation": {"news": 2, "guides": 1, "roundups": 1}, "allocation_reason": "가이드 조회 증가",
            "proposals": [{"title": "키워드", "category": "수집", "evidence": "e", "proposal": "p", "effort": "낮음",
                           "action": {"type": "keyword_hints", "domain": "3D DCC", "keywords": ["RailClone"]}},
                          {"title": "예산", "category": "운영·비용", "evidence": "e", "proposal": "p", "effort": "낮음",
                           "action": {"type": "set_config", "key": "max_items", "value": 20}}]}
    monkeypatch.setattr(core, "llm", lambda *a, **k: __import__("json").dumps(fake, ensure_ascii=False))
    manager.review(force=True)
    b = manager.board()
    st = {x["title"]: x["status"] for x in b["proposals"]}
    assert st == {"키워드": "accepted", "예산": "new"}                     # 설정 변경은 사람 몫
    assert "RailClone" in core.load_strategy()["keyword_hints"]["3D DCC"]
    assert b["report"]["allocation"] == {"news": 0.5, "guides": 0.25, "roundups": 0.25}


def test_cloud_push_uses_token_and_hides_it(monkeypatch):
    monkeypatch.setattr(core, "CLOUD", True)
    monkeypatch.setenv("GH_PAT", "ghp_SECRET123")
    assert core._push_remote() == "https://x-access-token:ghp_SECRET123@github.com/HEO-J-H/3dflowhub.git"
    assert "ghp_SECRET123" not in core._hide_token("fatal: could not push to https://x-access-token:ghp_SECRET123@github")
    monkeypatch.setattr(core, "CLOUD", False)
    assert core._push_remote() == "origin"            # 이 PC 는 기존 로그인 사용


def test_alerts_dday_and_order(monkeypatch):
    import alerts
    from datetime import date, timedelta
    monkeypatch.setattr(core, "llm_capacity_left", lambda: 100)
    today = date.today()
    cfg = {"interval": "1시간 단위", "reminders": [
        {"title": "도메인 갱신", "date": str(today + timedelta(days=2))},
        {"title": "애드센스", "date": str(today + timedelta(days=40))}]}
    items = alerts.collect(cfg, runs=[{"name": "3dflowhub auto curation", "conclusion": "failure"}],
                           last_run=None, token_exp=today + timedelta(days=10))
    titles = [a["title"] for a in items]
    assert titles[0] in ("자동 수집 실패", "도메인 갱신 D-2")           # 빨강이 먼저
    assert "GitHub 토큰(GH_PAT) 만료 D-10" in titles and "애드센스 D-40" in titles
    assert next(a for a in items if a["title"] == "도메인 갱신 D-2")["level"] == "error"
    assert alerts.dday(-1) == "만료됨" and alerts.dday(0) == "D-DAY"


def test_validate_dday_alert_logic():
    # 도메인 갱신 D-day 알림 순서 및 상태 메시지 문자열 일치 여부를 검증하는 함수 테스트
    assert core.validate_dday_alert_logic() is True


def test_curation_reasons_and_prune_drafts(monkeypatch, tmp_path):
    monkeypatch.setattr(core, "CURATION_PATH", tmp_path / "cur.json")
    core.set_curation({"a": "hide"}, {"a": "주제와 무관"})
    assert core.curation_state() == {"a": "hide"} and core.curation_reasons() == {"a": "주제와 무관"}
    core.DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    (core.DRAFT_DIR / "20200101_000000_old.html").write_text("x")
    (core.DRAFT_DIR / f"{__import__('time').strftime('%Y%m%d')}_000000_new.html").write_text("x")
    assert core.prune_drafts(14) == 1 and len(list(core.DRAFT_DIR.glob("*.html"))) == 1


def test_snapshot_files_not_number_merged():
    a = {"at": "2026-10-18T05:00:00", "alloc": {"news": 0.6, "guides": 0.2}}
    b = {"at": "2026-10-18T06:00:00", "alloc": {"news": 0.4, "guides": 0.4}}
    assert core.merge_memory("memory/plan.json", a, b) == b      # 최신본 그대로
    assert core.merge_memory("memory/plan.json", b, a) == b


def test_search_console_new_rows_survive_merge():
    # 2026-12-19: 공통 행이 없으면 목록 병합이 원격(옛 1줄)을 유지 → 새 검색 데이터가 11/01부터 버려졌음
    old = {"at": "2026-11-01T00:00:00", "queries": [{"key": "maxscript", "impressions": 1}]}
    new = {"at": "2026-12-19T00:00:00", "queries": [{"key": "게임잼", "impressions": 7}, {"key": "마야 mcp", "impressions": 11}]}
    assert core.merge_memory("memory/search_console.json", old, new) == new


def test_performance_pages_take_newest():
    old = {"snapshots": [{"at": "1"}], "pages": {"at": "2026-10-16T00:00:00", "refs": [["(직접)", 1]]}}
    new = {"snapshots": [{"at": "2"}], "pages": {"at": "2026-12-19T00:00:00", "refs": [["google", 30], ["(직접)", 80]]}}
    m = core.merge_memory("memory/performance.json", old, new)
    assert m["pages"] == new["pages"]


def test_staff_marketer_outbox_and_hiring(monkeypatch, tmp_path):
    import json as _j, manager, staff
    monkeypatch.setattr(staff, "ROLES_PATH", tmp_path / "roles.json")
    monkeypatch.setattr(staff, "OUTBOX_PATH", tmp_path / "outbox.json")
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    monkeypatch.setattr(core, "llm_capacity_left", lambda: 200)
    monkeypatch.setattr(core, "llm_budget_left", lambda: 200)
    monkeypatch.setattr(staff, "_context", lambda role: {})
    fake = {"promo": [{"channel": "X (트위터)", "title": "Bend", "body": "3ds Max Bend 정리",
                       "url": "https://3dflowhub.kr/learn/x/"},
                      {"channel": "디스코드", "body": "외부 링크", "url": "https://evil.example/"}],
            "proposal": [{"title": "검색 기회: Bend", "category": "검색(SEO)", "evidence": "노출 50", "proposal": "제목 개선",
                          "effort": "낮음", "action": None}], "note": "홍보 2건"}
    monkeypatch.setattr(core, "llm", lambda *a, **k: _j.dumps(fake, ensure_ascii=False))
    assert [r["role"] for r in staff.run_due()] == ["📣 마케터"]
    box = staff.outbox()
    by_ch = {x["channel"]: x for x in box}
    assert len(box) == 2 and "utm_source=x" in by_ch["X (트위터)"]["url"]
    assert by_ch["디스코드"]["url"].startswith(staff.SITE)                 # 외부 링크는 사이트 주소로 대체
    assert staff.run_due() == []                                       # 주기 전엔 다시 안 함
    p = manager.board()["proposals"][0]
    assert p["by"] == "📣 마케터"
    staff.set_outbox(box[0]["id"], "posted")
    assert staff.outbox()[0]["status"] in ("posted", "new")

    act = manager._valid_action({"type": "hire_role", "role": {"name": "🎬 영상 큐레이터", "mission": "주간 영상 모음",
                                                               "deliverables": ["promo"], "every_hours": 2, "daily_calls": 9}})
    assert act["role"]["every_hours"] == 6 and act["role"]["daily_calls"] == 6   # 주기·사용량 제한
    assert "채용" in manager._apply(act)
    assert any(r["name"] == "🎬 영상 큐레이터" for r in staff.roles().values())
    assert "hire_role" not in manager.SAFE_AUTO                               # 채용은 사람 승인 필요


def test_playbooks_exist_and_load():
    for n in ("common", "manager", "marketer", "editor", "guide_writer", "dev_team", "new_staff"):
        assert (core.KNOWLEDGE_DIR / f"{n}.md").exists(), n
    t = core.playbook("common", "manager")
    assert "PLAYBOOK" in t and "북극성" in t and len(t) <= 6100
    assert core.playbook("없는교본") == ""


def test_designer_image_deliverable(monkeypatch, tmp_path):
    import json as _j, staff, design
    monkeypatch.setattr(staff, "ROLES_PATH", tmp_path / "roles.json")
    monkeypatch.setattr(staff, "OUTBOX_PATH", tmp_path / "outbox.json")
    monkeypatch.setattr(design, "PROMO_DIR", tmp_path / "promo")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(staff, "_context", lambda role: {})
    fake = {"image": [{"format": "square", "kicker": "3ds Max", "headline": "Bend 로 파이프 휘기", "sub": "영상과 따라 하기",
                       "points": ["Angle", "Limits"], "theme": "3d-dcc", "channel": "인스타그램", "caption": "#3dsMax",
                       "url": "https://3dflowhub.kr/learn/x/"}], "note": "이미지 1장"}
    monkeypatch.setattr(core, "llm", lambda *a, **k: _j.dumps(fake, ensure_ascii=False))
    role = {"id": "r-design", "name": "🎨 디자이너", "mission": "홍보 이미지", "deliverables": ["image"],
            "every_hours": 24, "daily_calls": 1}
    res = staff.run_role(role)
    item = staff.outbox()[0]
    assert res["image"] == 1 and item["image"].endswith(".png") and (tmp_path / item["image"]).exists()
    from PIL import Image
    assert Image.open(tmp_path / item["image"]).size == (1080, 1080)


def test_hq_site_roles_and_check(monkeypatch, tmp_path):
    import manager, sites, staff
    monkeypatch.setattr(staff, "ROLES_PATH", tmp_path / "roles.json")
    monkeypatch.setattr(staff, "OUTBOX_PATH", tmp_path / "outbox.json")
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    monkeypatch.setattr(sites, "health_check", lambda site: {"problems": ["참고 링크 1개 깨짐 (404 등)"],
                                                             "broken_links": [{"url": "https://x.example/a", "status": 404, "sure": True}]})
    r = staff.valid_role({"name": "🔗 상태 점검", "site": "life-after-60", "deliverables": ["check"],
                          "mission": "점검", "every_hours": 24, "daily_calls": 1})
    assert r["site"] == "life-after-60" and r["id"] != staff.valid_role({**r, "site": "3dflowhub"})["id"]
    staff.hire(r)
    monkeypatch.setattr(core, "llm", lambda *a, **k: (_ for _ in ()).throw(AssertionError("점검은 AI 안 씀")))
    res = staff.run_role(staff.roles()[r["id"]])
    p = manager.board()["proposals"][0]
    assert res["proposal"] == 1 and p["site"] == "life-after-60" and "x.example" in p["evidence"]
    staff.run_role(staff.roles()[r["id"]])
    assert len(manager.board()["proposals"]) == 1          # 같은 문제 제안 중복 안 함


def test_regulatory_digest_and_stamp():
    import sites
    js = "var REVIEW_STAMP = '2026-10-16'; var A = '연금저축 연 600만·IRP 합산 900만 한도'; var B = 'no korean 123';"
    assert sites.review_stamp(js) == "2026-10-16"
    d = sites.regulatory_digest(js)
    assert "600만" in d and "no korean" not in d


def test_manual_todo_done_and_dedupe(monkeypatch, tmp_path):
    import manager
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    manager._append({"at": "2026-10-18T00:00:00", "kind": "proposal", "id": "p1", "title": "깨진 참고 링크 2개 수정",
                     "site": "life-after-60", "action": None, "proposal": "링크 교체"})
    manager.decide("p1", "accepted")
    assert [p["id"] for p in manager.manual_todo("life-after-60")] == ["p1"] and manager.manual_todo("3dflowhub") == []
    assert manager.similar_open("깨진 링크 2개 수정", "life-after-60")          # 비슷한 제안 중복 방지
    assert not manager.similar_open("결과표 글자 크기 키우기", "life-after-60")
    assert "HEO-J-H/life-after-60" in manager.claude_request(manager.manual_todo()[0])
    manager.decide("p1", "done")
    assert manager.manual_todo() == []


def test_operator_tips_and_trust_labels(monkeypatch, tmp_path):
    import build_site
    monkeypatch.setattr(core, "TIPS_PATH", tmp_path / "tips.json")
    core.set_tip("learn:g1", "Segments 를 넉넉히")
    core.set_tip("p:x1", "직접 써 보니 좋아요")
    core.set_tip("p:x1", "")                                   # 빈 값 = 삭제
    assert core.tips() == {"learn:g1": "Segments 를 넉넉히"}
    core.set_tip("p:x2", "팁")
    html = build_site.post_html({"id": "x2", "title_ko": "제목", "domain": "3D DCC", "category": "Blender",
                                 "url": "https://e.x/", "summary": "요약", "insight": "해설"}, "../", [])
    assert "운영자 한마디" in html and "3dflowhub 해설" in html and "에디터 코멘트" not in html and "오류 제보" in html


def test_performance_table_title_stats(monkeypatch):
    import evolve
    monkeypatch.setattr(core, "_notion", lambda: None)
    monkeypatch.setattr(evolve, "site_performance_table", lambda: {
        "by_group": {},
        "top_posts": [(100, "Short"), (50, "A Much Longer Title Here")]
    })
    res = evolve.performance_table()
    assert "title_stats" in res
    assert res["title_stats"]["count"] == 2
    # len("Short") = 5, len("A Much Longer Title Here") = 24 -> avg = (5 + 24) / 2 = 14.5
    assert res["title_stats"]["avg_length"] == 14.5


def test_analyze_run_errors(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    core._save_json(core.MEMORY_PATH, {
        "runs": [
            {"collected": 10, "short": 2, "offtopic": 1},
            {"collected": 10, "short": 0, "offtopic": 3}
        ]
    })
    stats = evolve.analyze_run_errors()
    assert stats["total_runs"] == 2
    assert stats["short_post_rate"] == 0.1  # 2 / 20
    assert stats["off_topic_rate"] == 0.2  # 4 / 20


def test_analyze_3d_content_distribution(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)
    
    core._save_json(tmp_path / "posts" / "p1.json", {"domain": "3D DCC"})
    core._save_json(tmp_path / "posts" / "p2.json", {"domain": "3D DCC"})
    core._save_json(tmp_path / "posts" / "p3.json", {"domain": "VFX"})
    core._save_json(tmp_path / "posts" / "p4.json", {"domain": "AI 3D"})
    
    report = evolve.analyze_3d_content_distribution()
    assert report["total"] == 4
    assert report["counts"]["3D DCC"] == 2
    assert report["counts"]["VFX"] == 1
    assert report["counts"]["AI 3D"] == 1
    assert report["counts"]["Game Engine"] == 0
    assert report["percentages"]["3D DCC"] == 50.0
    assert report["percentages"]["VFX"] == 25.0


def test_calculate_cpc_score_distribution(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    monkeypatch.setattr(core, "STRATEGY_PATH", tmp_path / "strategy.json")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)

    core._save_json(tmp_path / "posts" / "p1.json", {
        "domain": "3D DCC",
        "title_ko": "Blender와 V-Ray 렌더러를 활용한 RTX GPU 튜토리얼",
        "summary": "V-Ray plugin workflow.",
        "tags": ["blender", "v-ray", "gpu"],
        "sections": [{"heading": "Intro", "body": "Using 3ds Max script and V-Ray."}]
    })
    core._save_json(tmp_path / "posts" / "p2.json", {
        "domain": "Game Engine",
        "title_ko": "Unreal Engine 5 Nanite optimization guide",
        "summary": "UE5 guide.",
        "tags": ["unreal engine"],
        "sections": [{"heading": "Guide", "body": "Tutorial for blueprint."}]
    })

    dist = evolve.calculate_cpc_score_distribution()
    assert dist["total_analyzed"] == 2
    assert "3D DCC" in dist["by_domain"]
    assert "Game Engine" in dist["by_domain"]
    assert dist["by_domain"]["3D DCC"]["avg_cpc_score"] > 0
    assert len(dist["high_cpc_keywords"]) > 0
    
    # 전략 리포트에 반영되었는지 확인
    strat = core._load_json(tmp_path / "strategy.json", {})
    assert "cpc_score_distribution" in strat


def test_summarize_cpc_optimization_metrics(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    monkeypatch.setattr(core, "STRATEGY_PATH", tmp_path / "strategy.json")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)

    core._save_json(tmp_path / "posts" / "p1.json", {
        "domain": "3D DCC",
        "category": "Blender",
        "topic": "튜토리얼·팁",
        "tags": ["tutorial", "script"],
        "title_ko": "Blender Python 스크립트 튜토리얼"
    })
    core._save_json(tmp_path / "posts" / "p2.json", {
        "domain": "VFX",
        "category": "업계 소식",
        "topic": "업계 소식",
        "tags": ["news"],
        "title_ko": "일반 영화 시각효과 소식"
    })

    metrics = evolve.summarize_cpc_optimization_metrics()
    assert metrics["total_practical_posts"] == 1
    assert "3D DCC" in metrics["cpc_domain_breakdown"]
    assert metrics["cpc_domain_breakdown"]["3D DCC"] == 1

    strat = core._load_json(tmp_path / "strategy.json", {})
    assert "cpc_optimization_metrics" in strat


def test_summarize_error_trends(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "MEMORY_PATH", tmp_path / "m.json")
    core._save_json(core.MEMORY_PATH, {
        "runs": [
            {"domain": "VFX", "short": 1, "errors": ["429 rate limit error"]},
            {"domain": "3D DCC", "offtopic": 2, "errors": ["short body"]}
        ]
    })
    trends = evolve.summarize_error_trends()
    assert "VFX" in trends
    assert "3D DCC" in trends
    assert trends["VFX"].get("AI 한도 소진 (429)", 0) >= 1
    assert trends["3D DCC"].get("본문 길이 미달", 0) >= 1
    assert trends["3D DCC"].get("주제 무관/필터링됨", 0) >= 1


def test_summarize_high_cpc_niche(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    monkeypatch.setattr(core, "STRATEGY_PATH", tmp_path / "strategy.json")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)

    core._save_json(tmp_path / "posts" / "p1.json", {
        "domain": "3D DCC",
        "category": "3ds Max",
        "title_ko": "3ds Max Maxscript automation and V-Ray shader plugin addon",
        "summary": "Maxscript guide.",
        "tags": ["maxscript", "plugin"],
        "sections": [{"heading": "Script", "body": "Advanced Maxscript workflow."}]
    })
    core._save_json(tmp_path / "posts" / "p2.json", {
        "domain": "VFX",
        "category": "Houdini",
        "title_ko": "Houdini FX simulation tutorial",
        "summary": "Houdini guide.",
        "tags": ["houdini"],
        "sections": [{"heading": "Sim", "body": "Python and procedural setup."}]
    })

    report = evolve.summarize_high_cpc_niche()
    assert report["total_practical_posts"] == 2
    assert "3D DCC" in report["domains_breakdown"]
    assert "VFX" in report["domains_breakdown"]
    assert report["cpc_score_avg"] > 0.0
    assert len(report["top_practical_posts"]) == 2

    strat = core._load_json(tmp_path / "strategy.json", {})
    assert "high_cpc_niche_metrics" in strat


def test_summarize_cg_metrics(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)

    core._save_json(tmp_path / "posts" / "p1.json", {
        "domain": "3D DCC",
        "category": "Blender",
        "title_ko": "Blender 3D Modeling and Maxscript Tutorial",
        "summary": "Blender script workflow.",
        "tags": ["blender", "script"],
        "sections": [{"heading": "Guide", "body": "Blender modeling and maxscript automation."}]
    })

    metrics = evolve.summarize_cg_metrics()
    assert "cpc_metrics" in metrics
    assert "distribution" in metrics
    assert metrics["cpc_metrics"]["total_practical_posts"] == 1
    assert metrics["distribution"]["total"] == 1


def test_summarize_cpc_optimization_metrics(monkeypatch, tmp_path):
    import evolve
    monkeypatch.setattr(core, "POSTS_DIR", tmp_path / "posts")
    monkeypatch.setattr(core, "STRATEGY_PATH", tmp_path / "strategy.json")
    (tmp_path / "posts").mkdir(parents=True, exist_ok=True)

    core._save_json(tmp_path / "posts" / "p1.json", {
        "domain": "3D DCC",
        "category": "Blender",
        "title_ko": "Blender Geometry Nodes 튜토리얼 및 파이썬 스크립트 활용",
        "summary": "Tutorial on script.",
        "tags": ["blender", "script"],
        "sections": [{"heading": "Guide", "body": "Rigging and animation workflow."}]
    })
    core._save_json(tmp_path / "posts" / "p2.json", {
        "domain": "Game Engine",
        "category": "Unreal Engine",
        "title_ko": "일반 소식",
        "summary": "뉴스.",
        "tags": [],
        "sections": [{"heading": "News", "body": "일반적인 소식입니다."}]
    })

    metrics = evolve.summarize_cpc_optimization_metrics()
    assert metrics["total_practical_posts"] == 1
    assert "3D DCC" in metrics["domains_breakdown"]
    assert metrics["cpc_score_avg"] > 0.0
    assert len(metrics["top_practical_posts"]) == 1

    strat = core._load_json(tmp_path / "strategy.json", {})
    assert "high_cpc_niche_metrics" in strat


def test_render_practical_content_metrics(monkeypatch):
    import app
    monkeypatch.setattr(app, "load_runs", lambda: [{"name": "3dflowhub auto curation", "conclusion": "success"}])
    monkeypatch.setattr(app, "load_remote_memory", lambda: {"runs": [{"collected": 10, "saved": 8, "published": 5}]})
    monkeypatch.setattr("evolve.summarize_cpc_optimization_metrics", lambda: {"total_practical_posts": 5, "cpc_score_avg": 4.2, "domains_breakdown": {"3D DCC": 3}})
    
    # st.container와 st.metric 등의 호출을 모의 처리하여 예외 없이 렌더링 함수가 동작하는지 검증
    class DummyContainer:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass

    metrics_called = []
    monkeypatch.setattr(app.st, "container", lambda border=True: DummyContainer())
    monkeypatch.setattr(app.st, "markdown", lambda text, **kwargs: None)
    monkeypatch.setattr(app.st, "caption", lambda text: None)
    monkeypatch.setattr(app.st, "columns", lambda n: [type("Col", (), {"metric": lambda self, k, v: metrics_called.append((k, v))})() for _ in range(n)])

    app.render_practical_content_metrics()
    assert len(metrics_called) == 6  # 성과 요약(4개) + CPC 최적화 상태(2개)
    assert metrics_called[0] == ("누적 수집", "10건")
    assert metrics_called[1] == ("저장 완료", "8건")
    assert metrics_called[2] == ("발행 성공률", "80.0%")
    assert metrics_called[3] == ("티스토리 발행", "5건")
    assert metrics_called[4] == ("실무 고CPC 콘텐츠", "5건")
    assert metrics_called[5] == ("평균 CPC 점수", "4.20점")


def test_render_niche_performance_dashboard(monkeypatch):
    import app
    monkeypatch.setattr("evolve.summarize_cpc_optimization_metrics", lambda: {"total_practical_posts": 4, "cpc_score_avg": 4.0, "domains_breakdown": {"3D DCC": 4}})
    monkeypatch.setattr("evolve.analyze_3d_content_distribution", lambda: {"percentages": {"3D DCC": 80.0}, "total": 5})
    monkeypatch.setattr("evolve.summarize_error_trends", lambda: {"전체": {"주제 무관/필터링됨": 1}})
    monkeypatch.setattr("evolve.calculate_cpc_score_distribution", lambda: {"high_cpc_keywords": [{"keyword": "maya", "score": 2.5}]})

    class DummyContainer:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass

    metrics_called = []
    monkeypatch.setattr(app.st, "container", lambda border=True: DummyContainer())
    monkeypatch.setattr(app.st, "markdown", lambda text, **kwargs: None)
    monkeypatch.setattr(app.st, "caption", lambda text: None)
    monkeypatch.setattr(app.st, "tabs", lambda names: [DummyContainer() for _ in names])
    monkeypatch.setattr(app.st, "dataframe", lambda *args, **kwargs: None)
    monkeypatch.setattr(app.st, "info", lambda *args, **kwargs: None)
    monkeypatch.setattr(app, "hbars", lambda *args, **kwargs: None)
    monkeypatch.setattr(app.st, "columns", lambda n: [type("Col", (), {"metric": lambda self, k, v: metrics_called.append((k, v))})() for _ in range(n)])

    app.render_niche_performance_dashboard()
    assert len(metrics_called) == 4
    assert metrics_called[0] == ("실무 고단가 콘텐츠 수", "4건")
    assert metrics_called[1] == ("평균 CPC 최적화 점수", "4.00점")
    assert metrics_called[2] == ("전체 분석 콘텐츠", "5건")
    assert metrics_called[3] == ("오프토픽 차단 건수", "1건")


def test_render_cpc_optimization_status(monkeypatch):
    import app
    monkeypatch.setattr("evolve.summarize_cpc_optimization_metrics", lambda: {"total_practical_posts": 3, "cpc_score_avg": 3.5, "domains_breakdown": {"VFX": 3}})

    class DummyContainer:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass

    metrics_called = []
    monkeypatch.setattr(app.st, "container", lambda border=True: DummyContainer())
    monkeypatch.setattr(app.st, "markdown", lambda text, **kwargs: None)
    monkeypatch.setattr(app.st, "caption", lambda text: None)
    monkeypatch.setattr(app.st, "columns", lambda n: [type("Col", (), {"metric": lambda self, k, v: metrics_called.append((k, v))})() for _ in range(n)])

    app.render_cpc_optimization_status()
    assert len(metrics_called) == 2
    assert metrics_called[0] == ("실무 고CPC 콘텐츠", "3건")
    assert metrics_called[1] == ("평균 CPC 점수", "3.50점")


def test_summarize_cg_metrics(monkeypatch):
    import evolve
    monkeypatch.setattr("evolve.summarize_cpc_optimization_metrics", lambda: {"total_practical_posts": 5, "cpc_score_avg": 4.5, "domains_breakdown": {"3D DCC": 5}})
    monkeypatch.setattr("evolve.analyze_3d_content_distribution", lambda: {"percentages": {"3D DCC": 100.0}, "total": 5})
    monkeypatch.setattr("evolve.summarize_error_trends", lambda: {"전체": {"주제 무관/필터링됨": 2}})
    monkeypatch.setattr("evolve.calculate_cpc_score_distribution", lambda: {"high_cpc_keywords": [{"keyword": "blender", "score": 3.0}]})

    metrics = evolve.summarize_cg_metrics()
    assert metrics["total_practical_posts"] == 5
    assert metrics["cpc_score_avg"] == 4.5
    assert metrics["total_analyzed"] == 5
    assert metrics["offtopic_blocked_count"] == 2
    assert "3D DCC" in metrics["domains_breakdown"]
    assert len(metrics["high_cpc_keywords"]) == 1


def test_render_niche_performance_dashboard(monkeypatch):
    import app
    monkeypatch.setattr("evolve.summarize_cpc_optimization_metrics", lambda: {"total_practical_posts": 4, "cpc_score_avg": 4.0, "domains_breakdown": {"3D DCC": 4}})
    monkeypatch.setattr("evolve.analyze_3d_content_distribution", lambda: {"percentages": {"3D DCC": 80.0}, "total": 5})
    monkeypatch.setattr("evolve.summarize_error_trends", lambda: {"전체": {"주제 무관/필터링됨": 1}})
    monkeypatch.setattr("evolve.calculate_cpc_score_distribution", lambda: {"high_cpc_keywords": [{"keyword": "maya", "score": 2.5}]})

    class DummyContainer:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb): pass

    metrics_called = []
    monkeypatch.setattr(app.st, "container", lambda border=True: DummyContainer())
    monkeypatch.setattr(app.st, "markdown", lambda text, **kwargs: None)
    monkeypatch.setattr(app.st, "caption", lambda text: None)
    monkeypatch.setattr(app.st, "tabs", lambda names: [DummyContainer() for _ in names])
    monkeypatch.setattr(app.st, "dataframe", lambda *args, **kwargs: None)
    monkeypatch.setattr(app.st, "info", lambda *args, **kwargs: None)
    monkeypatch.setattr(app, "hbars", lambda *args, **kwargs: None)
    monkeypatch.setattr(app.st, "columns", lambda n: [type("Col", (), {"metric": lambda self, k, v: metrics_called.append((k, v))})() for _ in range(n)])

    # 대시보드 함수 테스트 (app.render_niche_performance_dashboard 또는 render_cpc_optimization_dashboard)
    if hasattr(app, "render_niche_performance_dashboard"):
        app.render_niche_performance_dashboard()
    else:
        app.render_cpc_optimization_dashboard()
    assert len(metrics_called) == 4


def test_claude_todo_separate_from_owner_todo(monkeypatch, tmp_path):
    import manager
    monkeypatch.setattr(manager, "PROPOSALS_PATH", tmp_path / "p.json")
    pid = manager.add_claude_todo("제목 확인", "근거", "진행해줘", "2026-12-21")
    assert manager.add_claude_todo("제목 확인", "x", "y") == ""  # 같은 제목 중복 안 됨
    assert [p["id"] for p in manager.claude_todo()] == [pid] and pid not in [p["id"] for p in manager.manual_todo()]
    manager.decide(pid, "done")
    assert manager.claude_todo() == []


def test_life_after_60_promo_closed():
    import manager
    assert manager.similar_open("5060 네이버 카페 연금 홍보 확산", "life-after-60")
