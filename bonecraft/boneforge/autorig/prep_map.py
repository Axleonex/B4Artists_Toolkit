"""Match the deformation layers of two rigs. Never infer a tie by list order."""
from collections import Counter, defaultdict
from functools import lru_cache

from . import maps
from .retarget_core import strip_namespace


def key(name):
    return "".join(c for c in strip_namespace(name).casefold() if c.isalnum()) or name


@lru_cache(maxsize=1)
def aliases():
    table = {}
    for preset in maps.available_maps():
        for name, role in maps.load_map(preset)["bones"].items():
            table[key(name)] = role
    for role in maps.TARGET_BONES:
        table[key(role)] = role
        table[key(role.replace(".fk", ".def"))] = role
        table[key(role.replace(".fk", ""))] = role
    table.update({"pelvis": "hips", "rootx": "hips", "spine01x": "spine.01",
                  "spine02x": "spine.02", "spine03x": "chest",
                  "neckx": "neck", "headx": "head"})
    for side in "LR":
        for stem, role in (("arm_stretch", "upperarm"), ("forearm_stretch", "forearm"),
                           ("thigh_stretch", "thigh"), ("leg_stretch", "shin"),
                           ("shoulder", "clavicle"), ("leg", "shin"), ("arm", "upperarm")):
            table[key(stem + "." + side)] = role + ".fk-" + side
    table.update({"crootbendx": "hips", "cspine01bendx": "spine.01",
                  "cspine02bendx": "spine.02", "cspine03bendx": "chest"})
    for side in "lr":
        for stem, role in (("arm", "upperarm"), ("forearm", "forearm"),
                           ("thigh", "thigh"), ("leg", "shin")):
            table[f"c{stem}stretch{side}"] = role + ".fk-" + side.upper()
    return table


def family(names):
    bare = {strip_namespace(n).lower() for n in names}
    if any(n.startswith("def-") for n in bare) and (
            "def-spine" in bare or any(n.startswith(("org-", "mch-")) for n in bare)):
        return "Rigify"
    if ({"root.x", "c_root_master.x", "c_root_bend.x"} & bare) and any(
            n.startswith(("arm_stretch.", "thigh_stretch.", "spine_01.x", "c_spine_01_bend.x")) for n in bare):
        return "Auto-Rig Pro"
    return ""


def roles(names):
    # Generated Rigify humans split the spine into additional DEF segments.
    modern = any(strip_namespace(n) == "DEF-spine.006" for n in names)
    spine = {"DEF-spine": "hips", "DEF-spine.001": "spine.01",
             "DEF-spine.002": "spine.02", "DEF-spine.003": "chest",
             "DEF-spine.004": "neck", "DEF-spine.006": "head"} if modern else {}
    # ARP bends can be split into several weighted segments. Drive the
    # proximal segment. Unmatched segments inherit from it on the copy.
    present = {key(n) for n in names}
    result = {}
    for n in names:
        k = key(n)
        role = spine.get(strip_namespace(n), aliases().get(k))
        for stem in ("carm", "cthigh"):
            if k in {stem + "twistl", stem + "twistr"}:
                role = aliases()[stem + "stretch" + k[-1]]
            elif k in {stem + "stretchl", stem + "stretchr"} and stem + "twist" + k[-1] in present:
                role = None
        result[n] = role
    return result


def suggest(sources, targets):
    index = defaultdict(list)
    for src, role in roles(sources).items():
        index["name", key(src)].append(src)
        if role:
            index["role", role].append(src)
    result = {}
    for name, role in roles(targets).items():
        candidates = ([name] if name in sources else
                      index["name", key(name)] or index["role", role])
        result[name] = (candidates[0] if len(candidates) == 1 else "", len(candidates))
    return result


def problems(rows, sources):
    counts = Counter(r.source for r in rows if not r.skip and r.source)
    return {r.target: ("Ambiguous" if not r.source and r.candidates > 1 else
                       "Missing" if r.source not in sources else "Duplicate")
            for r in rows if not r.skip and
            (r.source not in sources or counts[r.source] > 1)}
