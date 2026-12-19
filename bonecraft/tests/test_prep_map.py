"""Pure name-resolution contracts. Run with Python or pytest."""
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from boneforge.autorig import prep_map as pm


def test_aliases():
    result = pm.suggest(["mixamorig:LeftArm", "RightForeArm", "thigh_stretch.l"],
                        ["upperarm.def-L", "DEF-forearm.R", "LeftUpLeg"])
    assert result == {"upperarm.def-L": ("mixamorig:LeftArm", 1),
                      "DEF-forearm.R": ("RightForeArm", 1),
                      "LeftUpLeg": ("thigh_stretch.l", 1)}
    assert pm.family(["root.x", "arm_stretch.l"]) == "Auto-Rig Pro"
    assert pm.family(["DEF-spine", "ORG-hand.L"]) == "Rigify"
    assert pm.suggest(["root.x", "head.x"], ["DEF-spine", "DEF-spine.006"]) == {
        "DEF-spine": ("root.x", 1), "DEF-spine.006": ("head.x", 1)}


def test_ties_and_missing():
    names = ["a:Hips", "b|Hips"]
    for ordered in (names, names[::-1]):
        assert pm.suggest(ordered, ["hips", "a:Hips", "head"]) == {
            "hips": ("", 2), "a:Hips": ("a:Hips", 1), "head": ("", 0)}
    rows = [SimpleNamespace(source=s, target=t, skip=False, candidates=n)
            for t, s, n in (("x", "", 2), ("y", "gone", 1), ("z", "a", 1), ("w", "a", 1))]
    assert pm.problems(rows, {"a"}) == {
        "x": "Ambiguous", "y": "Missing", "z": "Duplicate", "w": "Duplicate"}
    rows[-1].skip = True
    assert pm.problems(rows, {"a"}) == {"x": "Ambiguous", "y": "Missing"}


def test_locales():
    from boneforge.i18n import rig_prep, _load_lang
    import string
    fmt = string.Formatter()
    for lang in rig_prep._LANGS:
        active = _load_lang(lang)
        for key, text in rig_prep.strings(lang).items():
            assert text and active.get(key), (lang, key)
            fields = lambda s: sorted(k for _, k, _, _ in fmt.parse(s) if k)
            assert fields(key) == fields(text), (lang, key)


if __name__ == "__main__":
    test_aliases()
    test_ties_and_missing()
    test_locales()
    print("PASS prep map")
