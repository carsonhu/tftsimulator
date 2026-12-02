import math
TPS = 30
TICK_SLACK = 0.06
HEX_UNITS = 215.0

def ticks_up(seconds):
    return max(0, math.ceil(seconds * TPS - TICK_SLACK))

def ticks(seconds):
    return max(0, round(seconds * TPS))

def projectile_ticks(speed, hexes, delay=0.0):
    if not speed or speed <= 0:
        return 0
    return ticks_up(delay + hexes * HEX_UNITS / speed)

def accelerating_projectile_ticks(initial_speed, acceleration, max_speed, hexes, delay=0.0):
    d = hexes * HEX_UNITS
    if d <= 0:
        return ticks_up(delay)
    v0, a, vmax = (initial_speed, acceleration, max_speed)
    t_max = (vmax - v0) / a if a > 0 and vmax > v0 else 0.0
    d_max = v0 * t_max + a * t_max ** 2 / 2
    if d <= d_max and a > 0:
        t = (-v0 + (v0 ** 2 + 2 * a * d) ** 0.5) / a
    else:
        t = t_max + (d - d_max) / max(vmax, v0)
    return ticks_up(delay + t)

class Timing:

    def __init__(self, launch=0.0, attack_len=0.0, proj_speed=0.0, mana_at=None, cast_lock=0.0, mana_lock=None, lock_scales_with_as=False, cast_cancels_attack=False, release_scales_with_period=False, variants=None, animations=0, cast_keeps_rhythm=False, lock_speed_clamp=None, crit_animation=None, rate_threshold=None, source=None):
        self.launch = launch
        self.attack_len = attack_len
        self.release_scales_with_period = release_scales_with_period
        self.rate_threshold = rate_threshold
        self.proj_speed = proj_speed
        self.mana_at = mana_at
        self.cast_lock = cast_lock
        self.mana_lock = mana_lock
        self.lock_scales_with_as = lock_scales_with_as
        self.cast_cancels_attack = cast_cancels_attack
        self.variants = list(variants or [])
        self.animations = animations
        self.cast_keeps_rhythm = cast_keeps_rhythm
        self.lock_speed_clamp = lock_speed_clamp
        self.crit_animation = crit_animation
        self.source = dict(source or {})

    @classmethod
    def from_build(cls, champion_entry, spell=None):
        t = champion_entry.timing
        where = f'build {champion_entry.build.version}'
        src = {}
        kw = {}
        for field, key in (('launch', 'attack_launch'), ('attack_len', 'attack_len'), ('proj_speed', 'proj_speed')):
            if t.get(key) is not None:
                kw[field] = t[key]
                src[field] = where
        flags = t.get('attack_rate_scaling_threshold') or []
        if flags == [False]:
            kw['release_scales_with_period'] = True
            src['release_scales_with_period'] = f'{where} (attack modules without bUseRateScalingThreshold, G19)'
        ts = t.get('attack_play_rate_threshold') or []
        if len(ts) == 1 and ts[0] is not None:
            kw['rate_threshold'] = ts[0]
            src['rate_threshold'] = f'{where} (attack modules PlayRateScalingThreshold, G20)'
        elif flags and all(flags) and (not any((x is not None for x in ts))) and t.get('attack_len'):
            chrono = t.get('attack_chrono')
            unlocks = [s for e, s in ((champion_entry.d.get('chronos') or {}).get(chrono) or {}).get('events') or [] if e == 'Unlock']
            if unlocks:
                kw['rate_threshold'] = min(unlocks) / t['attack_len']
                src['rate_threshold'] = f'{where} ({chrono} first Unlock {min(unlocks)} s / length {t['attack_len']} s: no stored PlayRateScalingThreshold, G24)'
        v = t.get('attack_variants') or []
        if t.get('attack_animations') and v and all((x.get('selector') and (not x.get('other_conditions')) for x in v)):
            kw['variants'] = v
            kw['animations'] = t['attack_animations']
            src['variants'] = f'{where} (attack chrono groups, GA_ForceSequentialAttack x{t['attack_animations']})'
        crit = [x for x in v if str(x.get('group', '')).startswith('Crit') and x.get('other_conditions') == ['TFTChronoTagCondition']]
        if len(crit) == 1 and (not kw.get('variants')):
            kw['crit_animation'] = (crit[0]['launch'], crit[0]['length'])
            src['crit_animation'] = f'{where} (attack chrono group {crit[0]['group']})'
        spells = t.get('spells') or []
        sp = next((s for s in spells if s['ga'] == spell), None) if spell else spells[0] if spells else None
        if spell and sp is None:
            raise KeyError(f'{champion_entry.key}: no spell timeline {spell!r} in {where}')
        if sp is not None:
            if sp.get('lockout') is not None:
                kw['cast_lock'] = sp['lockout']
                src['cast_lock'] = f'{where} {sp['ga']}'
            if sp.get('manalock_removed') is not None:
                kw['mana_lock'] = sp['manalock_removed']
                src['mana_lock'] = f'{where} {sp['ga']}'
            kw['lock_scales_with_as'] = bool(sp.get('reads_attack_speed'))
            src['lock_scales_with_as'] = f'{where} {sp['ga']}'
            if sp.get('cast_end') == 0 and sp.get('cancels_attack') is False:
                kw['cast_keeps_rhythm'] = True
                src['cast_keeps_rhythm'] = f'{where} {sp['ga']}'
            if sp.get('cancels_attack') is not None:
                kw['cast_cancels_attack'] = bool(sp['cancels_attack'])
                src['cast_cancels_attack'] = f'{where} {sp['ga']}'
        for f in ('launch', 'attack_len', 'proj_speed', 'cast_lock', 'mana_lock', 'cast_cancels_attack', 'release_scales_with_period', 'variants', 'cast_keeps_rhythm', 'crit_animation', 'rate_threshold'):
            src.setdefault(f, 'default')
        return cls(source=src, **kw)

    def variant(self, selector, aspd):
        return self._variant(selector, aspd)[:2]

    def _variant(self, selector, aspd):
        for x in self.variants:
            if x['selector'] == selector and (x.get('min_as') is None or aspd >= x['min_as'] - 1e-09):
                return (x['launch'], x['length'], x.get('rate_threshold') or self.rate_threshold)
        raise ValueError(f'no attack animation for selector {selector} at AS {aspd}')

    def windup_seconds(self, period_ticks, selector=None, aspd=None, crit=0.0):
        launch, length, threshold = self._variant(selector, aspd) if self.variants and selector else (self.launch, self.attack_len, self.rate_threshold)
        normal = self._stretched(launch, length, period_ticks, threshold)
        if self.crit_animation is None:
            return normal
        p = min(max(crit, 0.0), 1.0)
        return (1 - p) * normal + p * self._stretched(*self.crit_animation, period_ticks, self.rate_threshold)

    def _stretched(self, launch, length, period_ticks, threshold=None):
        if length <= 0:
            return launch
        period = period_ticks / TPS
        if self.release_scales_with_period or period >= length:
            return launch * period / length
        if threshold:
            return launch * min(1.0, period / (threshold * length))
        return launch

    def release_ticks(self, period_ticks, selector=None, aspd=None, crit=0.0):
        return max(1, ticks_up(self.windup_seconds(period_ticks, selector, aspd, crit)))

    def flight_ticks(self, hexes):
        return projectile_ticks(self.proj_speed, hexes)

    def mana_moment(self, ranged):
        return self.mana_at or ('release' if ranged else 'hit')

    def cast_rate(self, base_as, current_as):
        if not (self.lock_scales_with_as and current_as > 0 and (base_as > 0)):
            return 1.0
        rate = current_as / base_as
        if self.lock_speed_clamp:
            lo, hi = self.lock_speed_clamp
            rate = min(max(rate, lo), hi)
        return rate

    def scaled_locks(self, base_as, current_as):
        mana_lock = self.cast_lock if self.mana_lock is None else self.mana_lock
        rate = self.cast_rate(base_as, current_as)
        if rate == 1:
            return (self.cast_lock, mana_lock)
        tick = 1 / TPS
        return (max(self.cast_lock - tick, 0) / rate + tick, mana_lock / rate)
