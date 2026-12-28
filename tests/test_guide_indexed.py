import build_site as b


def test_only_unique_or_checked_guides_indexed():
    assert b.guide_indexed({"id": "x", "tool": "AI 3D"})
    assert b.guide_indexed({"id": "x", "tool": "Maya", "checked_at": "2026-12-13"})
    assert not b.guide_indexed({"id": "x", "tool": "Maya"})


def test_doc_url_reads_plain_string():
    import guides
    assert guides._doc_url({"doc": "https://docs.blender.org/x"}) == "https://docs.blender.org/x"
    assert guides._doc_url({"doc": {"url": "https://a.b"}}) == "https://a.b"
    assert guides._doc_url({"doc": ""}) is None


def test_fix_indexed_only_verified_or_searched():
    import build_site as b
    url = f"{b.BASE_URL}/fix/a/"
    assert b.fix_indexed({"id": "a", "verified": True}, set())
    assert b.fix_indexed({"id": "a", "checked_at": "2026-12-01"}, set())
    assert b.fix_indexed({"id": "a"}, {url})
    assert not b.fix_indexed({"id": "a"}, set())


def test_queries_for_page(monkeypatch, tmp_path):
    import core, gsc
    monkeypatch.setattr(gsc, "GSC_PATH", tmp_path / "g.json")
    core._save_json(gsc.GSC_PATH, {"page_queries": [
        {"key": "https://3dflowhub.kr/learn/a/", "query": "블렌더 커브 메쉬 변환", "impressions": 20},
        {"key": "https://3dflowhub.kr/learn/a/", "query": "curve to mesh", "impressions": 3},
        {"key": "https://3dflowhub.kr/learn/b/", "query": "x", "impressions": 50}]})
    assert gsc.queries_for("/learn/a/") == ["블렌더 커브 메쉬 변환", "curve to mesh"]
    assert gsc.queries_for("/learn/c/") == []


def test_collect_survives_page_query_failure(monkeypatch, tmp_path):
    import gsc
    monkeypatch.setattr(gsc, "GSC_PATH", tmp_path / "g.json")
    monkeypatch.setattr(gsc, "enabled", lambda: True)
    monkeypatch.setattr(gsc, "_session", lambda: None)

    def fake(sess, site, dim, days, limit):
        if "," in dim:
            raise RuntimeError("403")
        return [{"key": "k", "clicks": 0, "impressions": 1, "ctr": 0, "position": 1}]
    monkeypatch.setattr(gsc, "_query_site", fake)
    d = gsc.collect()
    assert d["queries"] and d["pages"] and "page_queries_error" in d


def test_guide_indexed_when_searched(monkeypatch):
    import build_site as b
    monkeypatch.setattr(b, "_SEARCHED", {f"{b.BASE_URL}/learn/x/"})
    assert b.guide_indexed({"id": "x", "tool": "Blender"})
    assert not b.guide_indexed({"id": "y", "tool": "Blender"})


def test_error_seen_matches_real_text_only():
    import refs, build_site as b
    assert refs.error_phrase("# Error: RuntimeError: No object matches name") == "RuntimeError: No object matches name"
    real = [("https://x/1", "<p>I got <b>RuntimeError: No object matches name</b>: pCube1</p>")]
    assert refs.error_seen("# Error: RuntimeError: No object matches name", "Maya", real) == "https://x/1"
    assert refs.error_seen("Stage Error: Failed to compose USD layers due to conflicting root opinions", "NVIDIA Omniverse",
                           [("https://x/2", "USD layers composition basics")]) == ""
    assert refs.error_seen("Normals are flipped", "Blender", real) == ""  # 증상 설명은 판단 안 함
    assert b.fix_indexed({"id": "a", "error_source": "https://x/1"}, set())


def test_fix_hidden_only_checked_without_source():
    import refs
    base = {"id": "a", "error_checked_at": "2026-12-20"}
    assert refs.fix_hidden(base)
    assert not refs.fix_hidden({**base, "error_source": "https://x"})
    assert not refs.fix_hidden({**base, "verified": True})
    assert not refs.fix_hidden({"id": "a"})  # 아직 확인 전이면 숨기지 않음
    assert not refs.fix_hidden(base, {"https://3dflowhub.kr/fix/a/"})  # 검색 노출 있으면 유지


def test_near_queries_only_page_two(tmp_path, monkeypatch):
    import gsc, json
    f = tmp_path / "sc.json"
    f.write_text(json.dumps({"page_queries": [
        {"key": "https://3dflowhub.kr/learn/a/", "query": "top", "impressions": 9, "position": 3},
        {"key": "https://3dflowhub.kr/learn/a/", "query": "near", "impressions": 5, "position": 12},
        {"key": "https://3dflowhub.kr/learn/a/", "query": "far", "impressions": 5, "position": 40}]}), encoding="utf-8")
    monkeypatch.setattr(gsc, "GSC_PATH", f)
    assert gsc.near_queries("/learn/a/") == ["near"]


def test_compare_verified_needs_grounded_menu_names():
    import compare
    idx = compare.grounded_index([
        {"tool": "Blender", "checked_at": "x", "name": "Decimate Modifier", "title": "", "menu_path": []},
        {"tool": "Maya", "checked_at": "x", "name": "Reduce", "title": "Mesh Reduce", "menu_path": []},
        {"tool": "Houdini", "grounded": True, "name": "PolyReduce SOP", "title": "", "menu_path": []}])
    ok = {"rows": [{"tool": "Blender", "where": "Modifiers > Decimate Modifier"},
                   {"tool": "Maya", "where": "Mesh > Mesh Reduce"},
                   {"tool": "Houdini", "where": "PolyReduce SOP"}]}
    bad = {"rows": [{"tool": "Blender", "where": "Made Up Panel"}, {"tool": "Maya", "where": "Fake Menu Thing"},
                    {"tool": "Houdini", "where": "PolyReduce SOP"}]}
    assert compare.verified(ok, idx)
    assert not compare.verified(bad, idx)


def test_docmap_autodesk_and_omniverse_parse(monkeypatch):
    import docmap, json
    ad = {"books": [{"ln": "", "children": [{"ln": "\\/cloudhelp\\/2026\\/ENU\\/3DSMax\\/files\\/G1.htm", "ttl": "Array"}]}]}
    om = 'const searchData = ' + json.dumps({"data": [{"display_name": "Extensions Manager", "filename": "ext/mgr.html", "type": "page"},
                                                      {"display_name": "x", "filename": "ext/mgr.html", "anchor": "a", "type": "section"}]}) + ';'
    monkeypatch.setattr(docmap, "_get", lambda u, timeout=60: json.dumps(ad).replace("\\\\", "\\") if "toctree" in u else om)
    assert docmap._autodesk("3DSMAX")[0][0] == "Array"
    assert docmap._autodesk("3DSMAX")[0][1].startswith("https://help.autodesk.com/cloudhelp/")
    docmap.omniverse.cache_clear()
    assert ("Extensions Manager", "https://docs.omniverse.nvidia.com/ext/mgr.html") in docmap.omniverse()


def test_showcase_spam_repo():
    import showcase
    spam = {"topics": ["3d", "otoy-octanerender-2025-setup", "otoy-octanerender-2025-windows", "otoy-windows"]}
    assert showcase._spam_repo(spam)
    assert not showcase._spam_repo({"topics": ["threejs", "webgl", "3d"]})
    many = {"topics": ["agent-skills", "claude-code", "threejs", "webgl", "remotion", "manim", "cursor", "codex",
                       "mcp-server", "motion-graphics", "explainer-video", "data-visualization", "video-generation",
                       "youtube-automation", "product-launch", "code-animation", "faceless-youtube"]}
    assert not showcase._spam_repo(many)  # 주제가 많아도 정상 작품은 통과


def test_showcase_install_lure(monkeypatch):
    import requests
    import showcase
    page = {"t": '<meta property="og:title" content="Install Blender 4 3 for Windows 10/11">'}
    monkeypatch.setattr(requests, "get", lambda *a, **k: type("R", (), {"text": page["t"]})())
    assert showcase._install_lure("https://x.github.io/blender-4-3/")
    page["t"] = "<title>Foliage</title><p>npm install three</p><p>Works on Windows and Mac</p>"
    assert not showcase._install_lure("https://x.github.io/foliage/")
    assert showcase._spam_repo({"topics": ["blender", "how-to-install-marvelous-designer", "how-to-setup-marvelous-designer"]})


def test_offtopic_news_words():
    import core
    assert core.off_topic_reason("Adobe Creative Cloud Pro 57% 블랙프라이데이 세일")
    assert core.off_topic_reason("NVIDIA Mission Control 2.5 — 쿠버네티스 자동 복구")
    assert not core.off_topic_reason("Blender 4.5와 Unreal Engine 연동 — 블랙프라이데이 애드온")  # 3D 어휘 2개면 통과


def test_drop_dead_videos():
    import visuals
    p = {"media": {"video": "https://www.youtube.com/watch?v=AAAAAAAAAAA"},
         "videos": [{"id": "AAAAAAAAAAA"}, {"id": "BBBBBBBBBBB"}]}
    assert visuals.drop_dead_videos(p, lambda v: v == "AAAAAAAAAAA") == 2
    assert p["media"]["video"] == "" and p["videos"] == [{"id": "BBBBBBBBBBB"}]


def test_title_ok_repeat_and_failure(monkeypatch):
    import guides, core
    assert guides.title_ok("a", "Blender Poke Faces Poke 사용법", []) is False  # 반복은 AI 없이 거름
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"ok": true}')
    assert guides.title_ok("a", "Blender Solidify로 두께 주기", []) is True
    def boom(*a, **k): raise RuntimeError
    monkeypatch.setattr(core, "llm", boom)
    assert guides.title_ok("a", "Blender Solidify로 두께 주기", []) is False  # 실패하면 안 바꿈


def test_tool_ko():
    import build_site
    assert build_site.tool_ko("Pixyz Studio") == "픽시즈"
    assert build_site.tool_ko("Blender") == "블렌더"
    assert build_site.tool_ko("가우시안 스플래팅") == ""


def test_bad_case():
    import guides
    assert guides.bad_case("Mirror — 대칭", "Blender Mirror modifier로 대칭")
    assert guides.bad_case("Poke Faces", "blender poke faces 사용법")
    assert not guides.bad_case("Mirror — 대칭", "Blender Mirror Modifier로 대칭")
    assert not guides.bad_case("FBX·glTF Export", "Blender FBX·glTF 내보내기(Export) 방법")


def test_improve_skips_unreadable_doc(tmp_path, monkeypatch):
    import guides, core, json
    g = {"id": "x", "tool": "Maya", "group": "a", "name": "n", "title": "t", "doc": "https://help.autodesk.com/x", "steps": ["a"] * 4}
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "improve_order", lambda: [g])
    monkeypatch.setattr(guides, "_doc_text", lambda u, *a: " ")
    monkeypatch.setattr(guides.gsc, "queries_for", lambda u: [])
    monkeypatch.setattr(guides.gsc, "near_queries", lambda u: [])
    monkeypatch.setattr(core, "background_ok", lambda n=1: True)
    def no_llm(*a, **k): raise AssertionError("AI 호출됨")
    monkeypatch.setattr(core, "llm", no_llm)
    assert guides.improve(5) == []
    assert json.loads((tmp_path / "x.json").read_text(encoding="utf-8"))["doc_verdict"] == "no_doc"


def test_docmap_zbrush_slug(monkeypatch):
    import docmap
    monkeypatch.setitem(docmap.INDEXES, "ZBrush", lambda: [("dynamesh", "https://x/dynamesh.html"), ("zremesher", "https://x/zremesher.html")])
    assert docmap.best("ZBrush", "DynaMesh")[2] == "https://x/dynamesh.html"
    assert docmap.best("ZBrush", "ZBrush ZRemesher")[2] == "https://x/zremesher.html"


def test_content_json_all_parse():
    """12/22: 깨진 병합 표시(<<<<<<<)가 든 가이드가 커밋됐는데 load_all 이 조용히 건너뛰어 아무도 몰랐음."""
    import glob, json
    bad = []
    for f in glob.glob("content/**/*.json", recursive=True):
        try:
            json.load(open(f, encoding="utf-8"))
        except Exception:
            bad.append(f)
    assert bad == []


def test_unity_package_stub_not_evidence(monkeypatch):
    import guides, docmap, json
    stub = "https://docs.unity3d.com/Manual/com.unity.modules.cloth.html"
    def no_net(*a, **k): raise AssertionError("소개 쪽을 읽음")
    monkeypatch.setattr(guides.requests, "get", no_net)
    assert guides._doc_text(stub) == ""
    assert not guides.STUB_DOC.search("https://docs.unity3d.com/Packages/com.unity.timeline@6.7/manual/wf-create-instance.html")
    monkeypatch.setattr(docmap, "_get", lambda u, **k: json.dumps({"children": [
        {"title": "Cloth", "link": "com.unity.modules.cloth"}, {"title": "Cloth", "link": "class-Cloth"}]}))
    docmap.unity.cache_clear()
    try:
        assert [u for _, u in docmap.unity()] == ["https://docs.unity3d.com/Manual/class-Cloth.html"]
    finally:
        docmap.unity.cache_clear()


def test_projects_drop_hidden_guides(monkeypatch, tmp_path):
    import core, projects, json
    monkeypatch.setattr(projects, "DIR", tmp_path)
    for n, k in (("a", 5), ("b", 4)):
        (tmp_path / f"{n}.json").write_text(json.dumps({"id": n, "steps": [{"guide_id": f"g{i}", "do": ""} for i in range(k)]}), encoding="utf-8")
    monkeypatch.setattr(core, "curation_state", lambda: {"learn:g0": "hide"})
    assert [(x["id"], len(x["steps"])) for x in projects.load_all()] == [("a", 4)]


def test_review_videos(monkeypatch, tmp_path):
    import core, guides, visuals, json
    d = tmp_path / "content" / "guides"
    d.mkdir(parents=True)
    vid = lambda *t: [{"id": x, "title": x} for x in t]
    for n, v in (("a", vid("good", "bad")), ("b", vid("bad")), ("c", vid("unknown")), ("h", vid("bad"))):
        (d / f"{n}.json").write_text(json.dumps({"id": n, "name": n, "videos": v, "visuals_at": "x"}), encoding="utf-8")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(core, "curation_state", lambda: {"learn:h": "hide"})
    monkeypatch.setattr(core, "background_ok", lambda n=1: True)
    monkeypatch.setattr(guides, "videos_fit", lambda items: {i["key"]: i["video"] == "good" for i in items if i["video"] != "unknown"})
    assert visuals.review_videos(5) == 2
    g = {n: json.loads((d / f"{n}.json").read_text(encoding="utf-8")) for n in "abch"}
    assert [v["id"] for v in g["a"]["videos"]] == ["good"] and "visuals_at" in g["a"]
    assert g["b"]["videos"] == [] and "visuals_at" not in g["b"]   # 다시 찾게
    assert g["c"]["videos"] and "vid_fit" not in g["c"]            # 판정 빠지면 그대로
    assert g["h"]["videos"]                                        # 숨긴 가이드는 안 봄


def test_find_videos_judged(monkeypatch):
    import guides, core
    class R:
        ok = True
        def __init__(s, t="", j=None): s.text, s._j = t, j
        def json(s): return s._j
    def get(url, params=None, **k):
        if "results" in url:
            return R('"videoId":"aaaaaaaaaaa" "videoId":"bbbbbbbbbbb"')
        return R(j={"title": "RealityScan command line" if "bbb" in params["url"] else "RealityScan tutorial reality scan"})
    monkeypatch.setattr(guides.requests, "get", get)
    monkeypatch.setattr(guides, "videos_fit", lambda items: {i["key"]: "command" in i["video"] for i in items})
    assert [v["id"] for v in guides.find_videos("RealityScan command line tutorial")] == ["bbbbbbbbbbb"]
    def boom(items): raise core.LLMBudgetExceeded("x")
    monkeypatch.setattr(guides, "videos_fit", boom)
    assert guides.find_videos("RealityScan command line tutorial") == []


def test_videos_fit_needs_two_rejections(monkeypatch):
    import guides, core, json
    ans = iter([{"a": True, "b": False, "c": False, "d": False}, {"b": True, "c": False}])
    monkeypatch.setattr(core, "llm", lambda *a, **k: json.dumps({"r": next(ans)}))
    items = [{"key": k, "page": "p", "video": "v"} for k in "abcd"]
    assert guides.videos_fit(items) == {"a": True, "b": True, "c": False}  # d: 재심 답 없음 → 판정 없음


def test_error_source_must_be_about_the_tool():
    import refs
    t = "Mesh has open edges in the panel"
    assert refs.error_seen(t, "ZBrush", [("https://github.com/a/gnomeshell/pull/35", t)]) == ""
    assert refs.error_seen(t, "ZBrush", [("https://github.com/a/b/issues/1", "ZBrush: " + t)])
    assert refs.error_seen(t, "Blender", [("https://blender.stackexchange.com/q/1", t)])


def test_pick_docs(monkeypatch, tmp_path):
    import core, docmap, guides, json
    gs = [{"id": i, "tool": "Maya", "name": n, "doc": "https://x/?query=a", "doc_verdict": "no_doc"}
          for i, n in (("a", "Extrude and Bevel"), ("b", "Bridge"), ("c", "Zzz"))]
    monkeypatch.setitem(docmap.INDEXES, "Maya", lambda: [("Bevel options", "https://d/x/bevel.htm"), ("Bridge edges", "https://d/x/bridge.htm")])
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "load_all", lambda: gs)
    monkeypatch.setattr(guides, "_doc_text", lambda u, *a: "x" * 500)
    monkeypatch.setattr(core, "curation_state", lambda: {})
    monkeypatch.setattr(core, "background_ok", lambda n=1: True)
    monkeypatch.setattr(core, "llm", lambda *a, **k: '{"r": {"0": 0, "1": -1, "2": 0}}')
    r = docmap.pick_docs()
    assert len(r["changed"]) == 1 and len(r["missed"]) == 2
    a, b = (json.loads((tmp_path / f"{i}.json").read_text(encoding="utf-8")) for i in "ab")
    assert a["doc"].endswith("bevel.htm") and "doc_verdict" not in a and a["doc_old"]
    assert b["doc_verdict"] == "no_doc" and b["doc_pick_at"]


def test_chaos_docs_moved(monkeypatch):
    import docmap, guides
    seen = []

    class R:
        text = "---\ntitle: x\n---\n<span style=\"a\">Radius</span> – **edge** width ![](https://a/b.png)"
        encoding = None
        def raise_for_status(self): pass
    monkeypatch.setattr(guides.requests, "get", lambda u, **k: seen.append(u) or R())
    assert guides._doc_text("https://documentation.chaos.com/space/VMAX/1/VRayDirt") == "Radius – edge width"
    assert seen == ["https://documentation.chaos.com/space/VMAX/1/VRayDirt.md"]
    assert docmap._unlinked("https://docs.chaos.com/display/VMAX/VRayDirt") and not docmap._unlinked("https://documentation.chaos.com/space/VMAX/1/VRayDirt")
