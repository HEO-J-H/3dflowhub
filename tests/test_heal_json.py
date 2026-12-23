import json
import subprocess

import core


def test_heal_json_conflicts(tmp_path):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp_path, capture_output=True)
    f = tmp_path / "content" / "g.json"
    f.parent.mkdir()
    w = lambda **k: f.write_text(json.dumps(k, indent=2), encoding="utf-8")
    git("init", "-q")
    w(a=1, doc="old", v="x")
    git("add", "."), git("commit", "-qm", "1")
    w(a=1, doc="new")          # 내 변경: doc 바꿈, v 지움
    git("stash")
    w(a=1, doc="old", v="x", s=2)  # 서버: s 추가
    git("commit", "-qam", "2")
    git("stash", "pop")
    assert "<<<<<<<" in f.read_text(encoding="utf-8")
    assert core.heal_json_conflicts(tmp_path) == ["content/g.json"]
    assert json.loads(f.read_text(encoding="utf-8")) == {"a": 1, "doc": "new", "s": 2}
