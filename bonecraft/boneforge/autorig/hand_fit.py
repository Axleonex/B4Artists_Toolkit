"""Trace separated digits on a read-only, seam-welded view of a hand mesh."""
from collections import defaultdict
from itertools import combinations
from mathutils import Vector


def _components(indices, links):
    remaining = set(indices)
    while remaining:
        stack = [remaining.pop()]
        group = set(stack)
        while stack:
            for other in links[stack.pop()].intersection(remaining):
                remaining.remove(other)
                stack.append(other)
                group.add(other)
        yield group


def _mean(points, indices):
    return sum((points[i] for i in indices), Vector()) / len(indices)


def _branches(hand, links, depth, length):
    # Sweep out from the palm. A finger is a connected branch that stays
    # separate over several cuts. The thumb often ends before the others split.
    layers = []
    duration = defaultdict(int)
    for step in range(12, 45):
        cut = length * step / 50
        for segment in _components((i for i in hand if depth[i] > cut), links):
            if len(segment) < 5:
                continue
            peak = max(segment, key=lambda i: (depth[i], i))
            if depth[peak] - cut < .035 * length:
                continue
            layers.append((peak, segment))
            duration[peak] += 1
    peaks = {i for i, count in duration.items() if count >= 3}
    if len(peaks) != 5:
        return {}
    branches = {}
    for peak, segment in layers:
        if peak in peaks and peak not in branches and len(segment & peaks) == 1:
            branches[peak] = segment
    return branches


def trace(points, edges, wrist, elbow, side):
    """Return a full marker map when five fingers separate, otherwise use the caller's fallback."""
    if elbow is None:
        return {}
    wrist = Vector(wrist)
    axis = wrist - Vector(elbow)
    forearm = axis.length
    if forearm < 1e-6:
        return {}
    axis.normalize()
    # The wrist estimate can be inside a cuff. Allow a long hand, but only
    # follow edges of the surface that reaches the wrist.
    coords, depth, ids, seams = {}, {}, {}, {}
    scale = 1e5 / forearm
    for i, point in enumerate(points):
        p = Vector(point)
        v = p - wrist
        t = v.dot(axis)
        if not -.18 * forearm < t < 1.7 * forearm or (v - axis*t).length > .85 * forearm:
            continue
        key = tuple(round(x * scale) for x in v)
        ids[i] = seams.setdefault(key, i)
        if ids[i] == i:
            coords[i], depth[i] = p, t
    if len(coords) < 30:
        return {}
    links = defaultdict(set)
    for edge in edges:
        a, b = edge.vertices
        if a in ids and b in ids:
            a, b = ids[a], ids[b]
            links[a].add(b)
            links[b].add(a)
    candidates = [c for c in _components(coords, links) if len(c) >= 30]
    if not candidates:
        return {}
    hand = min(candidates, key=lambda c: min((coords[i]-wrist).length_squared for i in c))
    length = max(depth[i] for i in hand)
    if not .23 * forearm < length < 1.68 * forearm:
        return {}
    branches = _branches(hand, links, depth, length)
    if len(branches) != 5:
        return {}

    bases, tips = {}, {}
    for peak, segment in branches.items():
        # The proximal edge loop lies on the palm side of the split.
        ring = {j for i in segment for j in links[i] if j not in segment}
        if len(ring) < 2:
            return {}
        base = _mean(coords, ring)
        tangent = (coords[peak] - base).normalized()
        along = {i: (coords[i] - base).dot(tangent) for i in segment}
        extent = max(along.values())
        if not .09 * length < extent < .75 * length:
            return {}
        cap = [i for i in segment if along[i] >= extent - .035*length]
        bases[peak], tips[peak] = base, _mean(coords, cap)

    # Order the four knuckles across the palm in its own plane, independent
    # of arm angle and world up. The thumb joins the palm closest to the wrist.
    thumb = min(bases, key=lambda i: (bases[i]-wrist).length)
    four = [i for i in bases if i != thumb]
    a, b = max(combinations(four, 2), key=lambda pair: (bases[pair[0]]-bases[pair[1]]).length)
    span = bases[b] - bases[a]
    if span.length < .10 * length or min((tips[i]-tips[j]).length for i,j in combinations(tips,2)) < .035 * length:
        return {}
    span.normalize()
    if (bases[thumb] - (bases[a]+bases[b])*.5).dot(span) > 0:
        span.negate()
    four.sort(key=lambda i: bases[i].dot(span))
    if any((bases[j]-bases[i]).dot(span) < .018 * length for i,j in zip(four,four[1:])):
        return {}
    markers = {}
    for digit, peak in zip(('THUMB','INDEX','MIDDLE','RING','PINKY'), [thumb]+four):
        markers[f'FINGER_{digit}_BASE_{side}'] = tuple(bases[peak])
        markers[f'FINGER_{digit}_TIP_{side}'] = tuple(tips[peak])
    palm = wrist.lerp(_mean(bases, four), .55)
    markers['FINGER_PALM_'+side] = tuple(palm)
    markers['FINGER_TIP_'+side] = markers['FINGER_MIDDLE_TIP_'+side]
    return markers
