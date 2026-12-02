import math
DIRECTIONS = ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1))
HEX_UNITS = 215.0
TARGETS = 2
MAX_TARGETS = 7
LIMIT_TARGETS = 9

def hex_distance(a, b):
    dq, dr = (a[0] - b[0], a[1] - b[1])
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2

def ring(center, radius):
    q, r = (center[0] + radius, center[1])
    out = []
    for i in range(6):
        dq, dr = DIRECTIONS[(i + 2) % 6]
        for _ in range(radius):
            out.append((q, r))
            q, r = (q + dq, r + dr)
    return out
SHAPES = ('cluster', 'line', 'rings', 'spokes', 'star')
SPOKES = 2

class Layout:

    def __init__(self, targets=TARGETS, shape='cluster', rings=None):
        if not 1 <= targets <= LIMIT_TARGETS:
            raise ValueError(f'layout: {targets} targets (1-{LIMIT_TARGETS})')
        if shape not in SHAPES:
            raise ValueError(f'layout: shape {shape!r} (one of {SHAPES})')
        if shape == 'rings' and (not rings):
            raise ValueError('layout: shape "rings" needs its rings')
        self.targets = targets
        self.shape = shape
        self.rings = tuple(rings) if rings else None

    @property
    def count(self):
        return self.targets + (self.targets == 1)

    def place(self, champion, dummies):
        target = (max(1, champion.attack_range or 1), 0)
        if self.shape == 'line':
            free = [(target[0] + k, 0) for k in range(1, self.targets)]
        elif self.shape == 'rings':
            free = self._ring_spots(target)
        elif self.shape == 'spokes':
            free = self._spoke_spots(target)
        elif self.shape == 'star':
            free = self._star_spots(target)
        else:
            free = [h for h in ring(target, 1) + ring(target, 2) if h != (0, 0)]
        spots = [target] + free[:self.targets - 1]
        champion.hex = (0, 0)
        for i, dummy in enumerate(dummies):
            dummy.in_play = i < len(spots)
            dummy.hex = spots[i] if dummy.in_play else (target[0] + 10 + i, 0)
    ARMS = ((1, 0), (1, -1))

    def _spoke_spots(self, target):
        firsts = [h for h in ring(target, 1) if h != (0, 0)][:SPOKES]
        spots = []
        for i in range(self.targets - 1):
            k, n = (i % SPOKES, i // SPOKES + 1)
            dq, dr = (firsts[k][0] - target[0], firsts[k][1] - target[1])
            spots.append((target[0] + n * dq, target[1] + n * dr))
        return spots

    def _star_spots(self, target):
        axes = [(h[0] - target[0], h[1] - target[1]) for h in ring(target, 1)]
        spots, n = ([], 2)
        while len(spots) < self.targets - 1:
            spots += [h for h in ((target[0] + n * dq, target[1] + n * dr) for dq, dr in axes) if h != (0, 0)]
            n += 1
        return spots[:self.targets - 1]

    def _ring_spots(self, target):
        used, spots = (set(), [])
        for i in range(1, self.targets):
            r = self.rings[i] if i < len(self.rings) else self.rings[-1]
            arm = [(target[0] + r * dq, target[1] + r * dr) for dq, dr in self.ARMS]
            pick = next((h for h in arm + ring(target, r) if h not in used and h != (0, 0)), None)
            used.add(pick)
            spots.append(pick)
        return spots

    def __repr__(self):
        rings = f', rings={self.rings}' if self.rings else ''
        return f'Layout(targets={self.targets}, shape={self.shape!r}{rings})'

def in_play(dummies):
    return [d for d in dummies if getattr(d, 'in_play', True)]

def distance(a, b):
    return hex_distance(a.hex, b.hex)

def around(target, hexes, dummies):
    near = [d for d in in_play(dummies) if d is not target and distance(d, target) <= hexes]
    return sorted(near, key=lambda d: distance(d, target))

def nearest(unit, n, dummies, exclude=()):
    near = [d for d in in_play(dummies) if d is not unit and all((d is not x for x in exclude))]
    return sorted(near, key=lambda d: distance(d, unit))[:n]

def neighbour(target, dummies):
    near = around(target, 1, dummies)
    if near:
        return near[0]
    spare = [d for d in dummies if d is not target and (not getattr(d, 'in_play', True))]
    return spare[0] if spare else next((d for d in dummies if d is not target))

def world(h):
    q, r = h
    return (HEX_UNITS * (q + r / 2), HEX_UNITS * math.sqrt(3) / 2 * r)

def line_hits(source, target, dummies, length, width, pool=None):
    dummies = in_play(dummies)
    sx, sy = world(source.hex)
    pts = {id(d): world(d.hex) for d in dummies}

    def along(d, ux, uy):
        x, y = (pts[id(d)][0] - sx, pts[id(d)][1] - sy)
        return (x * ux + y * uy, abs(x * uy - y * ux))

    def inside(d, ux, uy, limit):
        a, off = along(d, ux, uy)
        return -1e-09 <= a <= limit and off <= width / 2 + 1e-09
    tx, ty = (pts[id(target)][0] - sx, pts[id(target)][1] - sy)
    aim = math.atan2(ty, tx)
    angles = [math.radians(a) for a in range(360)] + [math.atan2(pts[id(d)][1] - sy, pts[id(d)][0] - sx) for d in dummies if d.hex != source.hex]
    best = None
    for ang in angles:
        ux, uy = (math.cos(ang), math.sin(ang))
        if not inside(target, ux, uy, length):
            continue
        n = sum((inside(d, ux, uy, length) for d in dummies))
        dev = abs(math.remainder(ang - aim, 2 * math.pi))
        if best is None or (n, -dev) > (best[0], -best[1]):
            best = (n, dev, ux, uy)
    if best is None:
        ux, uy = (math.cos(aim), math.sin(aim))
    else:
        ux, uy = (best[2], best[3])
    hits = [(d, along(d, ux, uy)[0]) for d in (dummies if pool is None else in_play(pool)) if along(d, ux, uy)[0] >= -1e-09 and along(d, ux, uy)[1] <= width / 2 + 1e-09]
    return ((ux, uy), sorted(hits, key=lambda h: h[1]))

def ricochet(previous, hit, dummies):
    dummies = in_play(dummies)
    n = len(dummies)
    start = dummies.index(previous)

    def order(d):
        return (distance(d, previous), (dummies.index(d) - start) % n)
    fresh = [d for d in dummies if d is not previous and d not in hit]
    others = fresh or [d for d in dummies if d is not previous]
    if not others:
        return (previous, 0)
    nxt = min(others, key=order)
    return (nxt, distance(nxt, previous))
