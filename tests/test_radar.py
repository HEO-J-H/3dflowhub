

def test_check_terms_marks_korea_exclusion():
    import radar
    xs = [{"id": "a", "license": "other", "commercial": "확인 필요"}, {"id": "b", "license": "mit", "commercial": "가능"}]
    radar.check_terms(xs, {}, text=lambda x: "does not apply in the European Union, United Kingdom and South Korea")
    assert xs[0]["commercial"] == "한국 제외" and xs[1]["commercial"] == "가능"
