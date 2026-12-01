from copy import deepcopy as _deepcopy
_IMMUTABLE_TYPES = frozenset((int, float, bool, str, bytes, complex, type(None), type(_deepcopy)))

class FastDeepCopy(object):
    __slots__ = ()

    def __deepcopy__(self, memo):
        cls = self.__class__
        new = cls.__new__(cls)
        memo[id(self)] = new
        new_dict = new.__dict__
        for key, value in self.__dict__.items():
            if type(value) in _IMMUTABLE_TYPES:
                new_dict[key] = value
            else:
                new_dict[key] = _deepcopy(value, memo)
        return new
OPS = ('+', 'MultiplyAdditive', 'DivideAdditive', 'MultiplyCompound', 'AddFinal', '=', 'at least', 'at most')

class AttributeBased(FastDeepCopy):

    def __init__(self, attribute, coefficient, post=0.0, pre=0.0, up_to=None):
        self.attribute = attribute
        self.coefficient, self.post, self.pre, self.up_to = (coefficient, post, pre, up_to)

    def value(self):
        return self.coefficient * (self.attribute.evaluate(self.up_to) + self.pre) + self.post

def _magnitude(x):
    return x.value() if isinstance(x, AttributeBased) else x

class Attribute(FastDeepCopy):

    def __init__(self, base):
        self._base = base
        self.mods = []
        self._value = base

    @property
    def base(self):
        return self._base

    @base.setter
    def base(self, value):
        self._base = value
        self._value = None

    def modify(self, op, value, channel=1, key=None):
        if op not in OPS:
            raise ValueError(f'unknown modifier op {op!r}')
        if key is not None:
            self.mods = [m for m in self.mods if m[3] != key]
        self.mods.append((channel, op, value, key))
        self._value = None
        if isinstance(value, AttributeBased):
            self.dynamic = True

    def remove(self, key):
        self.mods = [m for m in self.mods if m[3] != key]
        self._value = None

    def total(self, op, channel=1):
        t = 1.0 if op == 'MultiplyCompound' else 0.0
        for c, o, x, _ in self.mods:
            x = _magnitude(x)
            if c == channel and o == op:
                if op == 'MultiplyCompound':
                    t *= x
                elif op in ('MultiplyAdditive', 'DivideAdditive'):
                    t += x - 1
                else:
                    t += x
        return t
    dynamic = False

    @property
    def stat(self):
        if self.dynamic:
            return self._evaluate()
        if self._value is None:
            self._value = self._evaluate()
        return self._value

    def evaluate(self, up_to=None):
        return self._evaluate(up_to)

    def _evaluate(self, up_to=None):
        v = self._base
        for ch in sorted({m[0] for m in self.mods}):
            if up_to is not None and ch > up_to:
                break
            add = ma = da = af = 0.0
            mc = 1.0
            over = lo = hi = None
            for c, op, x, _ in self.mods:
                if c != ch:
                    continue
                x = _magnitude(x)
                if op == '+':
                    add += x
                elif op == 'MultiplyAdditive':
                    ma += x - 1
                elif op == 'DivideAdditive':
                    da += x - 1
                elif op == 'MultiplyCompound':
                    mc *= x
                elif op == 'AddFinal':
                    af += x
                elif op == '=':
                    over = x if over is None else over
                elif op == 'at least':
                    lo = x if lo is None else max(lo, x)
                else:
                    hi = x if hi is None else min(hi, x)
            if over is not None:
                v = over
                continue
            v = (v + add) * (1 + ma) / (1 + da) * mc + af
            if lo is not None:
                v = max(v, lo)
            if hi is not None:
                v = min(v, hi)
        return v

class Stat(FastDeepCopy):

    def __init__(self, base, multModifier, addModifier):
        self.base = base
        self.mult = multModifier
        self.add = addModifier

    @property
    def stat(self):
        return self.mult * (self.base + self.add)

    def addStat(self, add):
        self.add += add

class ArmorPierce(Stat):

    def __init__(self, base, multModifier, addModifier):
        super().__init__(base, multModifier, addModifier)

    def addStat(self, add):
        self.add = add + self.add - add * self.add

    @property
    def stat(self):
        return self.base + self.add

def default_scaling(level, baseAD, AD, AP=0):
    return baseAD * AD

class Attack(object):

    def __init__(self, opponents=None, scaling=None, canCrit=True, canOnHit=True, multiplier=Stat(0, 1, 0), attackType='physical', numTargets=1, regularAuto=True, effectiveness=1.0):
        self.opponents = opponents
        self.scaling = scaling if scaling is not None else default_scaling
        self.canCrit = canCrit
        self.canOnHit = canOnHit
        self.multiplier = multiplier
        self.attackType = attackType
        self.numTargets = numTargets
        self.regularAuto = regularAuto
        self.effectiveness = effectiveness
