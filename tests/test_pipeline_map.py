import json

import aisetup
import core


def test_pipeline_map_stages_and_area():
    d = json.loads((core.ROOT / "content" / "pipeline_map.json").read_text(encoding="utf-8"))
    assert len(d["stages"]) == 7 and all(t["url"].startswith("https://") for s in d["stages"] for t in s["tools"])
    assert any(a.startswith("3D 자동화") for a in aisetup.AREAS)  # 정찰 분야가 공정 지도와 이어짐
