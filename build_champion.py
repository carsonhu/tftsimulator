import set19buffs
from buildstore import BuildDataError, load_build
from champion import Champion
from item import Item
from timing import Timing, accelerating_projectile_ticks, projectile_ticks
BASE_CRIT_CHANCE = 0.25
BASE_CRIT_DAMAGE = 1.4

def curve_at(points, t, interp='Constant'):
    if not points:
        return None
    if t <= points[0][0]:
        return points[0][1]
    if t >= points[-1][0]:
        return points[-1][1]
    for (k0, v0), (k1, v1) in zip(points, points[1:]):
        if k0 <= t < k1:
            if interp == 'Constant':
                return v0
            return v0 + (v1 - v0) * (t - k0) / (k1 - k0)
    return points[-1][1]

class BuildRole:

    def __init__(self, key, name=None):
        self.key = key
        self.value = key
        self.name = name or key
        core = key
        for prefix in ('Attack', 'Magic', 'Hybrid'):
            if core.startswith(prefix):
                core = core[len(prefix):]
                break
        self.archetype = core.split('_')[0]
        self.variant = core.split('_')[1] if '_' in core else None

    def __repr__(self):
        return f'BuildRole({self.key})'

class RoleEffects(Item):

    def __init__(self, role_entry):
        super().__init__(name='Role', phases=None)
        self.role_key = role_entry.key
        self.mods = [m for e in role_entry.d.get('effects') or [] if e for m in e.get('modifiers') or []]
        self.ignored = []

    @staticmethod
    def _single(m):
        vals = m.get('values') or []
        if len(set(vals)) != 1:
            raise BuildDataError(f'role modifier {m['attribute']} is not a single value: {m['text']}')
        return vals[0]

    def applyStats(self, champion):
        self.ignored = []
        for m in self.mods:
            a, op = (m['attribute'], m['op'])
            if a == 'ManaPerAttack' and op == '+':
                champion.manaPerAttack.modify(op, self._single(m))
            elif a == 'ManaPerSecond' and op == '+':
                champion.manaRegen.modify(op, self._single(m))
            elif a == 'ManaMax' and op == 'at least':
                floor = self._single(m)
                if champion.fullMana.base > -1 and champion.fullMana.base < floor:
                    champion.fullMana.base = floor
            elif a == 'AttackSpeed' and m.get('lookup'):
                lk = m['lookup']
                v = curve_at(lk['points'], champion.stage, lk.get('interp') or 'Constant')
                champion.aspd.modify('MultiplyAdditive', v)
            else:
                self.ignored.append(f'{a} {op} {m['text']}')

class ThreeStarBonus(Item):
    MODIFIERS = {4: (('HealthMax', 'FourCostHealth'),), 5: (('HealthMax', 'FiveCostHealth'), ('ManaPerSecond', 'FiveCostManaRegen'))}

    def __init__(self, build, cost):
        super().__init__(name='Three-star bonus', phases=None)
        rows = (build.data.get('globals') or {}).get('three_star_bonuses')
        if not rows:
            raise BuildDataError(f'build {build.version} has no CT_ThreeStarSpecialBonuses (globals.three_star_bonuses)')
        self.mods = []
        for attribute, row in self.MODIFIERS.get(cost, ()):
            value = curve_at((rows.get(row) or {}).get('points'), 1)
            if value is None:
                raise BuildDataError(f'build {build.version}: CT_ThreeStarSpecialBonuses has no {row}')
            self.mods.append((attribute, value))

    def applyStats(self, champion):
        for attribute, value in self.mods:
            champion.attribute(attribute).modify('+', value)

class BuildChampion(Champion):
    KEY = None
    AREA = False
    SPELL = None
    HP_NOT_IN_BUILD = False

    def __init__(self, level, build=None):
        if not self.KEY:
            raise TypeError(f'{type(self).__name__} has no KEY')
        b = build or load_build()
        c = b.champion(self.KEY)
        if level not in (1, 2, 3):
            raise BuildDataError(f'{self.KEY}: star level {level} is not in the extracted data (1-3 only)')
        no_hp = c.d.get('hp') is None or 'HealthMax' not in c.d['stats']
        if no_hp and (not self.HP_NOT_IN_BUILD):
            raise BuildDataError(f'{self.KEY} has no HealthMax in build {b.version}')
        if c.d.get('ad') is None:
            raise BuildDataError(f'{self.KEY} has no AutoAttackDamage row in build {b.version}')
        s = c.d['stats']
        mana_max = s.get('ManaMax', -1)
        super().__init__(c.name, 0 if no_hp else c.hp[level - 1], c.ad[level - 1], c.mana_start, mana_max, c.attack_speed, s.get('Armor', 0), s.get('MagicResist', 0), 1)
        self.level = level
        self.build = b
        self.data = c
        self.attack_range = s.get('AttackRange', 1)
        self.role = BuildRole(c.role, b.role(c.role).d.get('name'))
        self.items = [RoleEffects(b.role(c.role))]
        if level == 3:
            cost = c.d.get('cost') or (b.champion(self.BASE_KEY).d.get('cost') if getattr(self, 'BASE_KEY', None) else 0)
            self.items.append(ThreeStarBonus(b, cost))
        g = b.data.get('globals') or {}
        cap = (g.get('attack_speed_cap') or {}).get('value')
        if cap:
            self.aspd.modify('at most', cap, channel=2, key='cap')
        ex = curve_at((g.get('excess_crit_to_crit_damage') or {}).get('points'), 1)
        if ex is not None:
            self.excess_crit_ratio = ex
        self.crit.base = s.get('CritChance', BASE_CRIT_CHANCE)
        self.critDmg.base = s.get('CritDamage', BASE_CRIT_DAMAGE)
        self.timing = Timing.from_build(c, spell=self.SPELL)
        self.trait_tiers = {}
        self.spell_crit_sources = 0
        self.default_traits = [name for name in set19buffs.class_buffs if getattr(set19buffs, name).KEY in (c.d.get('trait_keys') or [])]
        self.sources = {'build': b.version, 'hp': 'not in the build (HP_NOT_IN_BUILD)' if no_hp else f'HealthMax {s['HealthMax']} x star multiplier', 'ad': 'AutoAttackDamage row', 'mana': 'ManaStarting/Mana, ManaMax', 'attack_speed': 'AttackSpeed', 'armor/mr': 'Armor, MagicResist', 'attack_range': 'AttackRange' if 'AttackRange' in s else 'default 1 (no AttackRange: melee)', 'role': f'role {c.role} effects', 'attack_speed_cap': 'GE_AttackSpeedMax' if cap else 'default 5', 'excess_crit_ratio': 'CT_ExtraCritChanceToCritDamage' if ex is not None else 'default 0.5', 'crit_chance': 'CritChance' if 'CritChance' in s else f'{BASE_CRIT_CHANCE} (owner, 2026-11-17: unchanged in Set 19)', 'crit_damage': 'CritDamage' if 'CritDamage' in s else f'{BASE_CRIT_DAMAGE} (owner, 2026-11-17: unchanged in Set 19)', 'timing': self.timing.source}

    def fire_attack(self, opponents, items, moment, paid):
        if self.ranged and (not self.timing.proj_speed):
            raise BuildDataError(f'{self.KEY}: ranged attack with no projectile speed in build {self.build.version} (timing.proj_speed: {self.timing.source.get('proj_speed', 'default')})')
        return super().fire_attack(opponents, items, moment, paid)

    def addPrecision(self):
        curve = (self.build.data.get('globals') or {}).get('spell_crit_bonus_crit_damage')
        if not curve:
            raise BuildDataError(f'no spell_crit_bonus_crit_damage curve in build {self.build.version}')

        def bonus(n):
            return curve_at(curve['points'], n, curve.get('interp') or 'Constant')
        self.spell_crit_sources += 1
        self.canSpellCrit = True
        self.critDmg.modify('+', bonus(self.spell_crit_sources) - bonus(self.spell_crit_sources - 1))

    def row(self, name, star=None):
        return self.data.row(name, star=star or self.level)

    def table_value(self, table, name, x):
        c = self.data.table_curve(table, name)
        if (c.get('pre') or 'Constant') != 'Constant' or (c.get('post') or 'Constant') != 'Constant':
            raise BuildDataError(f'{self.KEY}: {table}.{name} extrapolates ({c.get('pre')}, {c.get('post')}); only Constant is read')
        return curve_at(c['points'], x, c.get('interp') or 'Constant')

    def chrono(self, name):
        ch = (self.data.d.get('chronos') or {}).get(name)
        if ch is None:
            raise BuildDataError(f'{self.KEY} has no chrono {name!r} in build {self.build.version}')
        return ch

    def chrono_event(self, chrono, event):
        for n, t in self.chrono(chrono)['events']:
            if n == event:
                return t
        raise BuildDataError(f'{self.KEY}: chrono {chrono} has no event {event!r} in build {self.build.version}')

    def chrono_projectile_speed(self, chrono, projectile):
        speeds = {p['speed'] for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == projectile}
        if len(speeds) != 1 or None in speeds:
            raise BuildDataError(f'{self.KEY}: chrono {chrono} has no single speed for projectile {projectile!r} in build {self.build.version} ({sorted(speeds, key=str)})')
        return speeds.pop()

    def chrono_projectile_ticks(self, chrono, projectile, hexes):
        ps = [p for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == projectile]
        delays = {p.get('delay') or 0 for p in ps}
        if len(delays) > 1:
            raise BuildDataError(f'{self.KEY}: chrono {chrono} has several delays for {projectile!r} in build {self.build.version} ({sorted(delays)}): pick one with chrono_projectile_delay')
        delay = delays.pop() if delays else 0
        accel = {(p['initial_speed'], p['acceleration'], p['max_speed']) for p in ps if 'acceleration' in p}
        if accel:
            if len(accel) != 1 or len(ps) != len([p for p in ps if 'acceleration' in p]):
                raise BuildDataError(f'{self.KEY}: chrono {chrono} has mixed movements for {projectile!r} in build {self.build.version}')
            return accelerating_projectile_ticks(*accel.pop(), hexes, delay=delay)
        return projectile_ticks(self.chrono_projectile_speed(chrono, projectile), hexes, delay=delay)

    def chrono_projectile_delay(self, chrono, projectile, requires=()):
        ps = [p for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == projectile and set(p.get('requires') or ()) == set(requires)]
        delays = {p.get('delay') or 0 for p in ps}
        if len(delays) != 1:
            raise BuildDataError(f'{self.KEY}: chrono {chrono} has no single delay for {projectile!r} requiring {list(requires)} in build {self.build.version} ({sorted(delays)})')
        return delays.pop()

    def chrono_projectile_spawn(self, chrono, projectile):
        spawns = {t for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == projectile for t in p.get('spawn_at') or []}
        if len(spawns) != 1:
            raise BuildDataError(f'{self.KEY}: chrono {chrono} has no single spawn time for {projectile!r} in build {self.build.version} ({sorted(spawns)})')
        return spawns.pop()

    def has_trait(self, trait_key):
        if trait_key in (self.data.d.get('trait_keys') or []):
            return True
        for item in self.items:
            trait = getattr(type(item), 'TRAIT', None)
            if trait and getattr(getattr(set19buffs, trait, None), 'KEY', None) == trait_key:
                return True
        return False

    def trait_tier(self, trait_key):
        return self.trait_tiers.get(trait_key, 0)

    def trait_value(self, trait_key, row, tier=None):
        return self.build.trait(trait_key).row(row, col=self.trait_tier(trait_key) if tier is None else tier)
