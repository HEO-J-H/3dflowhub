import json

import core


def test_license_table_values_are_known():
    d = json.loads((core.ROOT / "content" / "ai3d_licenses.json").read_text(encoding="utf-8"))
    for x in d["items"]:
        assert x["commercial"] in ("yes", "limited", "no", "check") and x["korea"] in ("yes", "no", "check"), x["name"]
        assert x["url"].startswith("https://")
    assert next(x for x in d["items"] if x["name"] == "Hunyuan3D 2.1")["korea"] == "no"  # 원문: EU·UK·South Korea 제외
