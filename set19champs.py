import math
import struct
import layout
import set19buffs
import stacking
from build_champion import BuildChampion
from buildstore import BuildDataError
from champion import Champion
from stats import Attack, AttributeBased, Stat
from items.debuffs import apply_shred
from traits.classical import captivate
from events import CRIT, IS_ATTACK, LAUNCH, ON_HIT, ON_SPELL, ONHIT_AFTER, ONHIT_PRE, TRAIT, UNIT, CombatEvent, damage_tags
from timing import HEX_UNITS, TPS, Timing, projectile_ticks, ticks, ticks_up

class Neeko(BuildChampion):
    KEY = 'DA_Neeko19'
    ASK_BONUS = {'ap': 'the AP her kill passive would have given her (+1% per kill)'}
    CAST = 'CD_Neeko19_CastAnimWithClone'
    THROWS = (('Throw1', 'CD_Neeko19_Projectile1', 'Popper', False), ('Throw2', 'CD_Neeko19_Projectile2', 'Popper', False), ('Throw3', 'CD_Neeko19_Projectile3_Encore', 'Encore', True), ('Throw4', 'CD_Neeko19_Projectile4', 'Popper', False), ('Throw5', 'CD_Neeko19_Projectile5_Encore', 'Encore', True), ('Throw6', 'CD_Neeko19_Projectile6_Encore', 'Encore', True))

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.throws = [(self.chrono_event(self.CAST, ev), self.chrono_projectile_speed(ch, name), encore) for ev, ch, name, encore in self.THROWS]
        self.notes = "Her kill passive's AP isn't added for you: put the AP she'd have gained in Stats (AP)."

    def missile_effectiveness(self, encore):
        if not encore:
            return 1
        return self.trait_value('DA_Encore19', 'RecastEffectiveness')

    def abilityScaling(self, level, AD, AP):
        return self.row('DamageAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        hexes = self.target_hexes()
        for t, speed, encore in self.throws:
            eff = self.missile_effectiveness(encore)
            if eff <= 0:
                continue

            def land(eff=eff):
                self.multiTargetSpell(opponents, items, self.tick / TPS, 1, lambda level, AD, AP: self.abilityScaling(level, AD, AP) * eff, 'magical')
            self.fly(self.tick + ticks_up(t), projectile_ticks(speed, hexes), opponents[0], land, name='missile')

class Varus(BuildChampion):
    KEY = 'DA_Varus19'
    AREA = True
    CAST = 'CD_Varus19_CastAnim'
    MISSILES = (('HailMain', False), ('EncoreHailMain', True))

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.aoe = int(self.row('AOEHexRange'))
        self.missiles = [(self.chrono_projectile_spawn(self.CAST, name), self.chrono_projectile_speed(self.CAST, name), encore) for name, encore in self.MISSILES]
        self.splash = self.row('AOEDamagePercent')

    def abilityScaling(self, level, AD, AP):
        return self.row('DamageAP', star=level) * AP + self.row('DamageAD', star=level) * AD

    def performAbility(self, opponents, items, time):
        hexes = self.target_hexes()
        for t, speed, encore in self.missiles:
            eff = 1 if not encore else self.trait_value('DA_Encore19', 'RecastEffectiveness')
            if eff <= 0:
                continue

            def land(eff=eff):
                now = self.tick / TPS
                self.multiTargetSpell(opponents[:1], items, now, 1, lambda level, AD, AP: self.abilityScaling(level, AD, AP) * eff, 'physical')
                splash = self.nearby(opponents[0], self.aoe)
                self.trace('area', at=opponents[0], hit=splash)
                self.multiTargetSpell(splash, items, now, len(splash), lambda level, AD, AP: self.abilityScaling(level, AD, AP) * eff * self.splash, 'physical')
            self.fly(self.tick + ticks_up(t), projectile_ticks(speed, hexes), opponents[0], land, name='missile')

class Draven(BuildChampion):
    KEY = 'DA_Draven19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CAST = 'CD_Draven19_Spell'
    BOUNCE = 'CD_Draven19_Spell_Trickshot'
    VORTEX_TICK = 0.5

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.throw_at = self.chrono_projectile_spawn(self.CAST, 'Blade')
        self.vortex_hits = int(self.row('Duration') / self.VORTEX_TICK)

    def record_damage(self, level, AD, AP):
        return self.row('BladeDamage', star=level) * AD

    def vortex_damage(self, level, AD, AP):
        return self.row('BladeRiftPerSecondAD', star=level) * AD + self.row('BladeRiftPerSecondAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        flight = self.chrono_projectile_ticks(self.CAST, 'Blade', self.target_hexes(target))
        self.fly(self.tick + ticks_up(self.throw_at), flight, target, lambda: self._record_lands(target, [target], 0), name='record')

    def _record_lands(self, target, hit, k):
        items = self.items
        eff = self.trait_value('DA_Trickshot19', 'RichochetDamage') ** k if k else 1
        self.multiTargetSpell([target], items, self.tick / TPS, 1, lambda level, AD, AP: self.record_damage(level, AD, AP) * eff, 'physical')
        self.trace('area', at=target, hit=[], name='vortex', seconds=self.vortex_hits * self.VORTEX_TICK)
        for j in range(self.vortex_hits):

            def vortex_hit():
                self.multiTargetSpell([target], items, self.tick / TPS, 1, lambda level, AD, AP: self.vortex_damage(level, AD, AP) * self.VORTEX_TICK * eff, 'physical')
            self.schedule_tick(self.tick + ticks_up(j * self.VORTEX_TICK), vortex_hit)
        if k < self.trait_value('DA_Trickshot19', 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            step = self.chrono_projectile_ticks(self.BOUNCE, 'Blade', hexes)
            self.fly(self.tick, step, nxt, lambda: self._record_lands(nxt, hit + [nxt], k + 1), source=target, name='ricochet')

def share_on_target(n, p, floor_rule):
    p = struct.unpack('f', struct.pack('f', p))[0]
    if floor_rule:
        return math.floor(n * p) != math.floor((n - 1) * p)
    return not math.fmod(n, 1 / p) > 0

class Kaisa(BuildChampion):
    KEY = 'DA_Kaisa19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    HIT_MODES = ('attack',)

    def hit_attack_cycle(self):
        return self.every
    MISSILE = 'CD_Kaisa19_SpellMissile'
    BOUNCE = 'CD_Kaisa19_SpellMissileTrickshot'
    SPLIT_FLOOR_FROM = 6086653

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.every = int(self.row('NumAttacksForMissiles'))
        self.num_missiles = int(self.row('NumMissiles'))
        self.missiles_fired = 0
        self.launch_count = 0

    def missile_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def onLaunch(self, opponents, items):
        self.launch_count += 1
        if self.launch_count % self.every:
            return
        near = self.nearby(opponents[0], int(self.row('HexSearchRangeAroundCurrentTarget')))
        secondaries = near[:int(self.row('MaxSecondaryTargets'))] or opponents[:1]
        p = self.row('PercentMissilesOnCurrentTarget')
        floor_rule = self.build.changelist >= self.SPLIT_FLOOR_FROM
        for _ in range(self.num_missiles):
            if share_on_target(self.missiles_fired, p, floor_rule):
                target = opponents[0]
            else:
                target = secondaries[self.missiles_fired // 2 % len(secondaries)]
            self.missiles_fired += 1
            flight = self.chrono_projectile_ticks(self.MISSILE, 'SpellMis', self.target_hexes(target))
            self.fly(self.tick, flight, target, lambda target=target: self._missile_lands(target, [target], 0), name='missile')

    def _missile_lands(self, target, hit, k):
        eff = self.trait_value('DA_Trickshot19', 'RichochetDamage') ** k if k else 1
        self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.missile_damage(level, AD, AP) * eff, 'physical')
        if k < self.trait_value('DA_Trickshot19', 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            step = self.chrono_projectile_ticks(self.BOUNCE, 'SpellMis', hexes)
            self.fly(self.tick, step, nxt, lambda: self._missile_lands(nxt, hit + [nxt], k + 1), source=target, name='ricochet')

    def performAbility(self, opponents, items, time):
        self.aspd.modify('MultiplyAdditive', 1 + self.row('ASOnCast'))

class Yunara(BuildChampion):
    KEY = 'DA_Yunara19'

    def hit_cast(self, opponents, items):
        self.performAbility(opponents, items, 0)
        self.onLaunch(opponents, items)
    HIT_UNIT = 'orb'

    def hit_per(self):
        return int(self.stacks)
    ORBS = 'CD_Yunara19_OrbMis'
    MAX_VISUAL_ORBS = 11
    PLAYRATE = 0.5

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.stacks = 0
        ch = self.chrono(self.ORBS)
        self.orb_times = sorted((t for p in ch.get('projectiles') or [] if p['name'] == 'Yunara19_OrbMis' for t in p.get('spawn_at') or []))
        self.orb_chrono_len = ch['length']

    def orb_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def onLaunch(self, opponents, items):
        stacks = int(self.stacks)
        if stacks < 1:
            return
        visual = min(stacks, self.MAX_VISUAL_ORBS)
        per_orb = 1 + max(0, stacks - self.MAX_VISUAL_ORBS) / self.MAX_VISUAL_ORBS
        duration = self.PLAYRATE / self.aspd.stat
        flight = self.chrono_projectile_ticks(self.ORBS, 'Yunara19_OrbMis', self.target_hexes())
        for t in self.orb_times[:visual]:
            spawn = t / self.orb_chrono_len * duration
            self.fly(self.tick + ticks_up(spawn), flight, opponents[0], lambda: self.multiTargetSpell(opponents[:1], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.orb_damage(level, AD, AP) * per_orb, 'physical'), name='orb')

    def performAbility(self, opponents, items, time):
        self.stacks += self.row('NumOrbsToAdd')

class Ziggs(BuildChampion):
    KEY = 'DA_Ziggs19'
    AREA = True
    CAST = 'CD_Ziggs19_CastAnim'
    BOMB = 'MainBomb'
    CAST_RATE_CLAMP = (1, 2)
    PROJECTILE_SPEED = 1500

    def __init__(self, level, build=None):
        super().__init__(level, build)
        if not self.timing.proj_speed:
            self.timing.proj_speed = self.PROJECTILE_SPEED
            self.timing.source['proj_speed'] = ''
        self.timing.lock_speed_clamp = self.CAST_RATE_CLAMP
        self.timing.source['lock_speed_clamp'] = ''
        self.bomb_spawn = self.chrono_projectile_spawn(self.CAST, self.BOMB)

    def bomb_damage(self, level, AD, AP):
        return self.row('InitialDamage', star=level) * AP

    def splash_damage(self, level, AD, AP):
        return self.row('SecondaryDamageAP', star=level) * AP

    def passive_damage(self, level, AD, AP):
        return self.row('AADamageAP', star=level) * AP

    def performAttack(self, opponents, items, time, multiplier=None, generateMana=True):
        super().performAttack(opponents, items, time, multiplier, generateMana)
        self.multiTargetSpell(opponents[:1], items, time, 1, self.passive_damage, 'magical')

    def performAbility(self, opponents, items, time):
        rate = self.timing.cast_rate(self.base_aspd, self.aspd.stat)
        flight = self.chrono_projectile_ticks(self.CAST, self.BOMB, self.target_hexes())

        def land():
            now = self.tick / TPS
            self.multiTargetSpell(opponents[:1], items, now, 1, self.bomb_damage, 'magical')
            splash = self.nearby(opponents[0], 1)
            self.trace('area', at=opponents[0], hit=splash)
            self.multiTargetSpell(splash, items, now, len(splash), self.splash_damage, 'magical')
        spawn = self.tick + ticks_up(self.bomb_spawn / rate)
        self.schedule_tick(spawn, lambda: self.simulateLaunch(items))
        self.fly(spawn, flight, opponents[0], land, name='bomb')

class Senna(BuildChampion):
    KEY = 'DA_Senna19'
    BLAST = 'CD_Senna19_CastAnim1'
    RIP = 'CD_Senna19_CastAnim2'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.marked = False
        self.blast_spawn = self.chrono_projectile_spawn(self.BLAST, 'SennaMis')
        self.rip_damage = self.chrono_event(self.RIP, 'Damage')
        self.locks = {name: self._locks(name) for name in (self.BLAST, self.RIP)}
        if abs(self.locks[self.BLAST][0] - self.timing.cast_lock) > 0.001:
            raise ValueError(f'Senna: CastAnim1 lock {self.locks[self.BLAST]} differs from the build timeline {self.timing.cast_lock}')

    def _locks(self, chrono):
        unlock = ticks_up(self.chrono_event(chrono, 'Unlock')) / TPS
        return (unlock + 1 / TPS, unlock)

    def blast_damage(self, level, AD, AP):
        return self.row('SpellAD', star=level) * AD + self.row('SpellAP', star=level) * AP

    def rip_damage_value(self, level, AD, AP):
        return self.row('MarkerPercentOfSpellAD', star=level) * self.blast_damage(level, AD, AP)

    def performAbility(self, opponents, items, time):
        chrono = self.RIP if self.marked else self.BLAST
        self.timing.cast_lock, self.timing.mana_lock = self.locks[chrono]
        if not self.marked:

            def land():
                self.multiTargetSpell(opponents[:1], items, self.tick / TPS, 1, self.blast_damage, 'physical')
                self.marked = True
            flight = self.chrono_projectile_ticks(self.BLAST, 'SennaMis', self.target_hexes())
            self.fly(self.tick + ticks_up(self.blast_spawn), flight, opponents[0], land, name='blast')
            self.simulateLaunch(items)
        else:

            def detonate():
                self.multiTargetSpell(opponents[:1], items, self.tick / TPS, 1, self.rip_damage_value, 'physical')
                self.marked = False
                self.dmgMultiplier.modify('+', self.row('BonusDA'))
            self.schedule_tick(self.tick + ticks_up(self.rip_damage), detonate)

class Ezreal(BuildChampion):
    KEY = 'DA_Ezreal19'
    AREA = True
    MARK = 'CD_Ezreal19_CastAnim'
    SHOT = 'CD_Ezreal19_CastAnim2'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.second_stage = self.chrono_event(self.MARK, 'Unlock')
        spawns = sorted((t for p in self.chrono(self.SHOT).get('projectiles') or [] if p['name'] == 'SpellMis' for t in p.get('spawn_at') or []))
        if len(spawns) != 2:
            raise ValueError(f'Ezreal: expected the root and Encore SpellMis in {self.SHOT}, got {spawns}')
        self.shot_spawn, self.encore_spawn = spawns
        self.spell_stack = 0

    def detonation(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        flight = self.chrono_projectile_ticks(self.SHOT, 'SpellMis', self.target_hexes())
        stage2 = self.tick + ticks_up(self.second_stage)
        shots = [(self.shot_spawn, 1)]
        if self.trait_tier('DA_Encore19') > 0:
            shots.append((self.encore_spawn, self.trait_value('DA_Encore19', 'RecastEffectiveness')))
        splash = self.row('AoEPercentDamage')
        self.spell_stack += 1
        bias = getattr(self, 'heartsteel_bias', False)
        boost = 1 + self.row('HeartsteelStan_PercentIncreasedAbilityDamage') if bias else 1
        splash_targets = self.nearby(opponents[0], 2 if bias and self.spell_stack % 3 == 0 else 1)
        self.simulateLaunch(items)
        self.schedule_tick(stage2, lambda: self.simulateLaunch(items))
        for spawn, eff in shots:

            def land(eff=eff * boost, splash_targets=splash_targets):
                now = self.tick / TPS
                self.multiTargetSpell(opponents[:1], items, now, 1, lambda level, AD, AP: self.detonation(level, AD, AP) * eff, 'physical')
                if splash_targets:
                    self.trace('area', at=opponents[0], hit=splash_targets)
                    self.multiTargetSpell(splash_targets, items, now, len(splash_targets), lambda level, AD, AP: self.detonation(level, AD, AP) * splash * eff, 'physical')
            self.fly(stage2 + ticks_up(spawn), flight, opponents[0], land, name='shot')

class Lux(BuildChampion):
    KEY = 'DA_Lux19'
    CAST = 'CD_Lux19_Spell_new'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.beam_at = self.chrono_event(self.CAST, 'DamageAndBeam')
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock')) / TPS
        self.timing.cast_lock, self.timing.mana_lock = (unlock + 1 / TPS, unlock)
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''
        self.num_secondaries = int(self.row('NumSecondaryTargets'))

    def primary_damage(self, level, AD, AP):
        return self.row('PrimaryDamageAP', star=level) * AP

    def secondary_damage(self, level, AD, AP):
        return self.row('SecondaryDamageAP', star=level) * AP

    def performAbility(self, opponents, items, time):

        def beam():
            target = opponents[0]
            others = self.nearest(self.num_secondaries, exclude=[target]) or [target]
            secondaries = [others[i % len(others)] for i in range(self.num_secondaries)]
            now = self.tick / TPS
            self.trace('beam', at=target, hit=secondaries)
            self.multiTargetSpell([target], items, now, 1, self.primary_damage, 'magical')
            self.multiTargetSpell(secondaries, items, now, len(secondaries), self.secondary_damage, 'magical')
        self.schedule_tick(self.tick + ticks_up(self.beam_at), beam)

class Gnar(BuildChampion):
    KEY = 'DA_Gnar19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    HIT_MODES = ('attack', 'rock')

    def hit_rock(self):
        self.launches = self.EVERY - 1
    ATTACK = 'CD_Gnar19__Attack'
    ROCK = 'CD_Gnar19_Projectile'
    BOUNCE = 'CD_Gnar19_Projectile_TrickshotBounce'
    EVERY = 3

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t = self.timing
        special = {'selector': self.EVERY, 'min_as': None, 'launch': self.chrono_event(self.ATTACK, 'CustomLaunchAttack1'), 'length': self.chrono(self.ATTACK)['length']}
        t.variants = [{'selector': s, 'min_as': None, 'launch': t.launch, 'length': t.attack_len} for s in range(1, self.EVERY)] + [special]
        t.animations = self.EVERY
        t.source['variants'] = ''
        self.rock_speed = self.chrono_projectile_speed(self.ROCK, 'SpellProjectile')
        self.notes = 'Items that give mana (Blue Buff, Shojin) add no Ammo.'

    def canCast(self, time=None):
        return False

    def rock_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD

    def _empowered(self):
        return (self.launches - 1) % self.EVERY == self.EVERY - 1

    def onLaunch(self, opponents, items):
        if self._empowered():
            self.aspd.modify('MultiplyAdditive', self.row('AttackSpeedAP') * self.ap.stat + 1)

    def fire_attack(self, opponents, items, moment, paid):
        if not self._empowered():
            return super().fire_attack(opponents, items, moment, paid)
        target = opponents[0]
        flight = self.chrono_projectile_ticks(self.ROCK, 'SpellProjectile', self.target_hexes(target))
        self.fly(self.tick, flight, target, lambda: self._rock_lands(target, [target], 0), name='rock')

    def _rock_lands(self, target, hit, k):
        items, now = (self.items, self.tick / TPS)
        eff = self.trait_value('DA_Trickshot19', 'RichochetDamage') ** k if k else 1
        dmg = self.rock_damage(self.level, self.bonus_ad.stat, self.ap.stat) * eff
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('physical', UNIT, ON_HIT, ON_SPELL, *((IS_ATTACK,) if k == 0 else ()))
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now, effectiveness=eff), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), items)
        if self.trait_tier('DA_Trickshot19') > 0 and k < self.trait_value('DA_Trickshot19', 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            step = self.chrono_projectile_ticks(self.BOUNCE, 'SpellProjectile', hexes)
            self.fly(self.tick, step, nxt, lambda: self._rock_lands(nxt, hit + [nxt], k + 1), source=target, name='ricochet')

class Malzahar(BuildChampion):
    KEY = 'DA_Malzahar19'
    AREA = True
    CAST = 'CD_Malzahar19_CastAnim_new'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        events = self.chrono(self.CAST).get('events') or []
        self.begin = self.chrono_event(self.CAST, 'BeginBeam')
        self.bursts = [self.begin] + sorted((t for name, t in events if name == 'Burst'))
        self.tick_rate = self.row('PrimaryTickRate')
        self.beam_ticks = round(self.row('DamageOverSecondsDONTCHANGE') / self.tick_rate + 1)
        self.aoe = int(self.row('AOEHexRange'))
        self.shred_level, self.shred_duration = (self.row('ShredPercent'), self.row('ShredDuration'))

    def beam_damage(self, level, AD, AP):
        return self.row('DamageAP', star=level) * AP / self.beam_ticks

    def burst_damage(self, level, AD, AP):
        return self.row('SecondaryDamageAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def burst():
            hit = [target] + self.nearby(target, self.aoe)
            self.trace('area', at=target, hit=hit)
            for t in hit:
                apply_shred(self, t, self.shred_level, self.shred_duration)
            self.multiTargetSpell(hit, self.items, self.tick / TPS, len(hit), self.burst_damage, 'magical')

        def beam_tick():
            self.trace('beam', at=target, hit=[])
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.beam_damage, 'magical')
        for t in self.bursts:
            self.schedule_tick(self.tick + ticks_up(t), burst)
        for j in range(self.beam_ticks):
            self.schedule_tick(self.tick + ticks_up(self.begin + j * self.tick_rate), beam_tick)

class Samira(BuildChampion):
    KEY = 'DA_Samira19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CAST = 'CD_Samira19_CastAnim'
    BULLETS = ('CD_Samira19_Mis1', 'CD_Samira19_Mis2')
    BOUNCE = 'CD_Samira19_MisBounce'
    TIME_TO_SHOOT = 0.374933

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.begin_fire = self.chrono_event(self.CAST, 'BeginFire')
        self.num_bullets = int(self.row('NumBullets'))
        self.bullet_gap = self.TIME_TO_SHOOT / self.num_bullets
        self.captivate_duration = self.row('CaptivateDuration')

    def bullet_damage(self, level, AD, AP):
        return self.row('DamageAP', star=level) * AP + self.row('DamageAD', star=level) * AD

    def emit(self, moment, event, items):
        super().emit(moment, event, items)
        if moment == CRIT and event.target is not None:
            captivate(self, event.target, self.captivate_duration)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        for k in range(self.num_bullets):

            def fire(k=k):
                if k == 0:
                    self.simulateLaunch(self.items)
                flight = self.chrono_projectile_ticks(self.BULLETS[k % 2], 'Bullet', self.target_hexes(target))
                self.fly(self.tick, flight, target, lambda: self._bullet_lands(target, [target], 0), name='bullet')
            self.schedule_tick(self.tick + ticks_up(self.begin_fire + k * self.bullet_gap), fire)

    def _bullet_lands(self, target, hit, k):
        eff = self.trait_value('DA_Trickshot19', 'RichochetDamage') ** k if k else 1
        self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.bullet_damage(level, AD, AP) * eff, 'physical')
        if self.trait_tier('DA_Trickshot19') > 0 and k < self.trait_value('DA_Trickshot19', 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            step = self.chrono_projectile_ticks(self.BOUNCE, 'Bounce', hexes)
            self.fly(self.tick, step, nxt, lambda: self._bullet_lands(nxt, hit + [nxt], k + 1), source=target, name='ricochet')

class Karthus(BuildChampion):
    KEY = 'DA_Karthus19'
    CAST = 'CD_Karthus19_CastAnim'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.damage_at = self.chrono_event(self.CAST, 'Damage')
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock')) / TPS
        self.timing.cast_lock, self.timing.mana_lock = (unlock + 1 / TPS, unlock)
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''

    def requiem(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        self.trace('area', tick=self.tick + ticks_up(self.damage_at), at=target, hit=[], name='requiem')
        self.schedule_tick(self.tick + ticks_up(self.damage_at), lambda: self.multiTargetSpell([target], items, self.tick / TPS, 1, self.requiem, 'magical'))

class OlafHeroAugment(BuildChampion):
    BASE_KEY = 'DA_Olaf19'
    KEY = 'DA_Olaf19_HeroAugment_Override'
    HIT_EMPOWERED = 'empowered_left'
    ATTACK = 'CD_Olaf19_Attack'
    AXE = 'CD_Olaf19_Spell_HeroAugment'
    EMPOWERED = 3
    display_name = 'Olaf (Hero)'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.name = self.display_name
        t, ch = (self.timing, self.chrono(self.ATTACK))
        thresholds = ch.get('launch_thresholds') or {}
        normal = [{'selector': s, 'min_as': None, 'launch': self.chrono_event(self.ATTACK, f'LaunchAttackVariant{s}'), 'length': ch['length'], 'rate_threshold': thresholds.get(f'LaunchAttackVariant{s}')} for s in (1, 2)]
        empowered = {'selector': self.EMPOWERED, 'min_as': None, 'launch': self.chrono_event(self.ATTACK, 'CustomLaunchAttack1'), 'length': ch['anim_end'], 'rate_threshold': thresholds.get('CustomLaunchAttack1')}
        t.variants, t.animations = (normal + [empowered], 2)
        t.launch, t.attack_len = (normal[0]['launch'], normal[0]['length'])
        t.source['variants'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        self.empowered_left = 0
        self.axe_stacks = 0
        self._planned = 1
        self._this_empowered = False

    def axe_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def _next_animation(self):
        self._planned = self.EMPOWERED if self.empowered_left > 0 else self.launches % 2 + 1
        return (self._planned, self.aspd.stat)

    def performAbility(self, opponents, items, time):
        self.empowered_left = int(self.row('NumAttacks') + self.axe_stacks)

    def onLaunch(self, opponents, items):
        self._this_empowered = self._planned == self.EMPOWERED
        if self._this_empowered:
            self.empowered_left -= 1
            if self.empowered_left == 0:
                self.axe_stacks += self.row('ExtraAttacksPerCast')
                self.mana_locked_until = self.tick + 1

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_empowered:
            return super().fire_attack(opponents, items, moment, paid)
        target = opponents[0]
        flight = self.chrono_projectile_ticks(self.AXE, 'BigAxe', self.target_hexes(target))
        self.fly(self.tick, flight, target, lambda: self._axe_lands(target), name='axe')

    def _axe_lands(self, target):
        items, now = (self.items, self.tick / TPS)
        dmg = self.axe_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=damage_tags('physical', UNIT))

class Ashe(BuildChampion):
    KEY = 'DA_Ashe19'
    HIT_EMPOWERED = 'empowered_left'
    ATTACK = 'CD_Ashe19_Attack_new'
    FLURRY = 'CD_Ashe19_EmpoweredMis'
    CAST_TIME = ('CT_Ashe19_ASToCastSpeed', 'ASToCastTime')
    EMPOWERED = 3

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, length = (self.timing, self.chrono(self.ATTACK)['length'])
        normal = [{'selector': s, 'min_as': None, 'launch': self.chrono_event(self.ATTACK, 'LaunchAttack'), 'length': length} for s in (1, 2)]
        empowered = {'selector': self.EMPOWERED, 'min_as': None, 'launch': self.chrono_event(self.ATTACK, 'CustomLaunchAttack1'), 'length': length}
        t.variants, t.animations = (normal + [empowered], 2)
        t.source['variants'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        t.source['cast_lock'] = ''
        t.lock_scales_with_as = False
        t.source['lock_scales_with_as'] = ''
        self.arrows = [('OnHitArrow', self.chrono_projectile_spawn(self.FLURRY, 'OnHitArrow'))] + [('NoOnHitArrow', s) for s in sorted((p for q in self.chrono(self.FLURRY)['projectiles'] if q['name'] == 'NoOnHitArrow' for p in q['spawn_at']))]
        if len(self.arrows) != self.row('ArrowsPerFlurry'):
            raise BuildDataError(f'{self.KEY}: {self.FLURRY} spawns {len(self.arrows)} arrows, ArrowsPerFlurry is {self.row('ArrowsPerFlurry')}')
        self.empowered_left = 0
        self._planned = 1
        self._this_empowered = False

    def arrow_damage(self, level, AD, AP):
        return self.row('ArrowDamageAD', star=level) * AD

    def _next_animation(self):
        self._planned = self.EMPOWERED if self.empowered_left > 0 else self.launches % 2 + 1
        return (self._planned, self.aspd.stat)

    def performAbility(self, opponents, items, time):
        cast_end = self.table_value(*self.CAST_TIME, self.aspd.stat)
        self.timing.cast_lock = (ticks_up(cast_end) + 1) / TPS
        self.aspd.modify('MultiplyAdditive', 1 + self.row('SpellASBase') + self.row('SpellASAP') * self.ap.stat, key='ashe_empowered')
        self.empowered_left = int(self.row('NumFlurryAttacks'))

    def onLaunch(self, opponents, items):
        self._this_empowered = self._planned == self.EMPOWERED
        if self._this_empowered:
            self.empowered_left -= 1
            if self.empowered_left == 0:
                self.mana_locked_until = self.tick + 1
                self.schedule_tick(self.tick + 1, lambda: self.aspd.remove('ashe_empowered'))

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_empowered:
            return super().fire_attack(opponents, items, moment, paid)
        target = opponents[0]
        hexes = self.target_hexes(target)
        for i, (name, spawn) in enumerate(self.arrows):
            self.fly(self.tick + ticks_up(spawn), self.chrono_projectile_ticks(self.FLURRY, name, hexes), target, lambda first=i == 0: self._arrow_lands(target, first), name='arrow')

    def _arrow_lands(self, target, first):
        items, now = (self.items, self.tick / TPS)
        dmg = self.arrow_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        eff = self.row('OnHitEffectivenessPerFlurryArrow')
        tags = damage_tags('physical', UNIT, ON_HIT, ON_SPELL, *((IS_ATTACK,) if first else ()))
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now, effectiveness=eff), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), items)

class Viego(BuildChampion):
    KEY = 'DA_Viego19'
    CAST = 'CD_Viego19_SpellCast'
    COLLAPSE = 'CD_Viego19_SwordCollapse_Mis'
    TAKEDOWNS = True

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.fire_at = self.chrono_event(self.CAST, 'FireSwords')
        self.collapse = self.chrono(self.COLLAPSE)['length']
        self.num_swords = int(self.row('NumBaseSwords'))
        self.notes = 'Set Takedowns in the top bar: +1 sword per 8.'

    def bonus_swords(self):
        stacks = int(self.takedowns) // int(self.row('KillsToGainSword'))
        return int(self.row('SwordPerStack')) * stacks

    def total_swords(self):
        return self.num_swords + self.bonus_swords()
    HIT_UNIT = 'sword'

    def hit_per(self):
        return self.total_swords()

    def sword_damage(self, level, AD, AP):
        return self.row('DamagePerSwordAD', star=level) * AD + self.row('DamagePerSwordAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        fire = self.tick + ticks_up(self.fire_at)
        swords = self.total_swords()
        self.schedule_tick(fire, lambda: self.simulateLaunch(self.items))

        def land():
            for _ in range(swords):
                self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.sword_damage, 'physical')
        if self.tracer is not None:
            tx, ty = layout.world(target.hex)
            for k in range(swords):
                a = 2 * math.pi * k / swords
                self.trace_projectile(fire, fire + ticks_up(self.collapse), (tx + 170 * math.cos(a), ty + 170 * math.sin(a)), target, 'sword')
        self.schedule_tick(fire + ticks_up(self.collapse), land)

class Kayle(BuildChampion):
    KEY = 'DA_Kayle19'
    AREA = True
    BEGIN = 'CD_Kayle19_BeginCast'
    FINALE = 'CD_Kayle19_LaunchAllSwords'
    PROJECTILE_SPEED = 2250
    FINALE_CLAMP = 1.5
    START_CLAMP = 2
    DURATION_SHARE = 0.75
    DROP_EVERY = 0.1

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t = self.timing
        t.proj_speed = self.PROJECTILE_SPEED
        t.source['proj_speed'] = ''
        t.lock_scales_with_as = False
        t.source['lock_scales_with_as'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        self.buff_at = self.chrono_event(self.BEGIN, 'Buff')
        self.begin_unlock = self.chrono_event(self.BEGIN, 'Unlock')
        self.begin_len = self.chrono(self.BEGIN)['length']
        self.big_hit = self.chrono_event(self.FINALE, 'BigHit')
        self.finale_unlock = self.chrono_event(self.FINALE, 'Unlock')
        self.aoe = int(self.row('AOEHexRange'))
        self.counting = False
        self.swords = 0

    def passive_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def aoe_damage(self, level, AD, AP):
        return self.row('AOEDamageAP', star=level) * AP

    def sword_damage(self, level, AD, AP):
        return self.row('SwordAPDamage', star=level) * AP

    def performAttack(self, opponents, items, time, multiplier=None, generateMana=True):
        super().performAttack(opponents, items, time, multiplier, generateMana)
        self.multiTargetSpell(opponents[:1], items, time, 1, self.passive_damage, 'magical')

    def _speed(self, clamp, root):
        r = self.aspd.stat / (self.base_aspd * (1 + self.row('BonusAttackSpeed')))
        return min(max(r ** 0.5 if root else r, 1), clamp)

    def buff_seconds(self, s):
        return self.row('Duration') + self.DURATION_SHARE * self.begin_len * s

    def hit_cast(self, opponents, items):
        duration = self.buff_seconds(self._speed(self.START_CLAMP, root=False))
        self.curMana = self.fullMana.stat
        self._cast(opponents, items, 0)
        while self.events and (not self.counting):
            self.tick = self.events[0][0]
            self._run_events()
        self.swords = int(duration * self.aspd.stat)

    def onLaunch(self, opponents, items):
        if self.counting:
            self.swords += 1

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        s = self._speed(self.START_CLAMP, root=False)
        self.timing.cast_lock = (ticks_up(self.begin_unlock / s) + 1) / TPS
        start = self.tick + ticks_up(self.buff_at / s)
        duration = self.buff_seconds(s)

        def buff():
            self.aspd.modify('MultiplyAdditive', 1 + self.row('BonusAttackSpeed'), key='kayle_buff')
            self.swords, self.counting = (0, True)
            self.schedule_tick(self.tick + ticks_up(duration), finale)

        def finale():
            self.aspd.remove('kayle_buff')
            self.counting = False
            f = self._speed(self.FINALE_CLAMP, root=True)
            now, swords = (self.tick, self.swords)
            self.attacking = False
            self.busy_until = now + ticks_up(self.finale_unlock / f)
            hit = now + ticks_up(self.big_hit / f)
            area = [target] + self.nearby(target, self.aoe)
            self.trace('area', tick=hit, at=target, hit=area)
            self.schedule_tick(hit, lambda: self.multiTargetSpell(area, self.items, self.tick / TPS, len(area), self.aoe_damage, 'magical'))
            for k in range(1, swords + 1):
                self.schedule_tick(hit + ticks_up(k * self.DROP_EVERY), lambda: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.sword_damage, 'magical'))
            self.schedule_tick(self.busy_until, lift)

        def lift():
            self.mana_locked_until = self.tick
        self.schedule_tick(start, buff)

class Lucian(BuildChampion):
    KEY = 'DA_Lucian19'
    DASH = 'CD_Lucian19_Dash'
    CAST, ENCORE_CAST = ('CD_Lucian19_CastAnim', 'CD_Lucian19_CastAnim_Encore')
    DASH_SPEED = 2000

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.dash_hexes = self.row('MinDashDistance')
        self.dash = projectile_ticks(self.DASH_SPEED, self.dash_hexes)
        self.set_locks(self.CAST)

    def shot_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def encore(self):
        return self.trait_tier('DA_Encore19') > 0 and self.has_trait('DA_Encore19')

    def set_locks(self, chrono):
        unlock = self.dash + ticks_up(self.chrono_event(chrono, 'Unlock'))
        self.timing.mana_lock = unlock / TPS
        self.timing.cast_lock = (unlock + 1) / TPS
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        chrono = self.ENCORE_CAST if self.encore() else self.CAST
        self.set_locks(chrono)
        mult = self.trait_value('DA_Encore19', 'RecastEffectiveness') if self.encore() else 1
        fire = self.tick + self.dash
        self.trace('dash', ticks=self.dash, hexes=self.dash_hexes)
        hexes = self.target_hexes(target)
        for name, eff in (('SpellMis', 1), ('EncoreMis', mult)):
            spawns = [t for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == name for t in p['spawn_at']]
            for spawn in spawns:
                at = fire + ticks_up(spawn)
                self.schedule_tick(at, lambda: self.simulateLaunch(self.items))
                land = at + self.chrono_projectile_ticks(chrono, name, hexes)
                self.trace_projectile(at, land, self, target, 'shot')
                self.schedule_tick(land, lambda eff=eff: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.shot_damage(level, AD, AP) * eff, 'physical'))

class Bard(BuildChampion):
    KEY = 'DA_Bard19'
    AREA = True
    CAST, WAVE = ('CD_Bard19_CastAnimMeeps', 'CD_Bard19_MeepProjectile')
    LENGTH, WIDTH = (2000, 600)
    BEHIND = 0.5
    HIT_MODES = ('cast',)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.fire = self.chrono_event(self.CAST, 'FireMeeps')
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock'))
        self.timing.mana_lock = unlock / TPS
        self.timing.cast_lock = (unlock + 1) / TPS
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''
        speeds = {p['speed'] for p in self.chrono(self.WAVE).get('projectiles') or [] if p['name'] == 'MeepHitbox'}
        if len(speeds) != 1:
            raise BuildDataError(f'{self.KEY}: {self.WAVE} has no single MeepHitbox speed in build {self.build.version}')
        self.wave_speed = speeds.pop()
        self.halves = round(0.2 / 0.1)
        self.notes = "The Horn of the Traveler isn't simulated."

    def wave_damage(self, level, AD, AP):
        return self.row('Meeps Damage', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        fire = self.tick + ticks_up(self.fire)
        falloff, step, floor = (1.0, self.row('FalloffPerUnit'), self.row('MinimumDamagePercent'))
        if self.tracer is not None:
            (ux, uy), _ = layout.line_hits(self, target, self.opponents, self.LENGTH, self.WIDTH)
            bx, by = layout.world(self.hex)
            back = self.BEHIND * HEX_UNITS
            self.trace_projectile(fire, fire + ticks_up(self.LENGTH / self.wave_speed), (bx - ux * back, by - uy * back), (bx + ux * (self.LENGTH - back), by + uy * (self.LENGTH - back)), 'wave')
        for d, along in self.line(target, self.LENGTH, self.WIDTH):
            hit = fire + ticks_up((self.BEHIND * HEX_UNITS + along) / self.wave_speed)
            for k in range(self.halves):
                self.schedule_tick(hit + ticks_up(k * 0.1), lambda d=d, f=falloff: self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.wave_damage(level, AD, AP) * f / self.halves, 'magical'))
            falloff = max(falloff * (1 - step), floor)

class Syndra(BuildChampion):
    KEY = 'DA_Syndra19'
    CAST, BOUNCE, IN_PLACE = ('CD_Syndra19_CastAnim', 'CD_Syndra19_Bounce', 'CD_Syndra19_BounceInPlace')
    CONE_LENGTH = 1800

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.launch = self.chrono_projectile_spawn(self.CAST, 'Volleyball')
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock'))
        self.timing.mana_lock = unlock / TPS
        self.timing.cast_lock = (unlock + 1) / TPS
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''
        self.in_place = self.chrono(self.IN_PLACE)['length']

    def primary_damage(self, level, AD, AP):
        return self.row('PrimaryDamageAP', star=level) * AP

    def secondary_damage(self, level, AD, AP):
        return self.row('SecondaryDamageAP', star=level) * AP

    def bounce_target(self, target):
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        ux, uy = ((tx - sx) / n, (ty - sy) / n)
        others = []
        for d in layout.in_play(self.opponents):
            if d is target:
                continue
            x, y = layout.world(d.hex)
            dx, dy = (x - tx, y - ty)
            dist = math.hypot(dx, dy)
            if dist <= self.CONE_LENGTH:
                angle = math.degrees(math.acos(max(-1.0, min(1.0, (dx * ux + dy * uy) / (dist or 1)))))
                others.append((d, dist, angle, dx * ux + dy * uy))
        width = self.row('StartingBounceAngle')
        while width <= 360 + 1e-09 or not others:
            found = [o for o in others if o[2] <= width / 2 + 1e-06]
            if found or width > 360:
                break
            width += self.row('SearchAngleIncreasePerCheck')
        if not found:
            return None
        return max(found, key=lambda o: (round(o[3], 6), -o[1]))[0]

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        launch = self.tick + ticks_up(self.launch)
        flight = self.chrono_projectile_ticks(self.CAST, 'Volleyball', self.target_hexes(target))

        def lands():
            now = self.tick / TPS
            self.multiTargetSpell([target], self.items, now, 1, self.primary_damage, 'magical')
            other = self.bounce_target(target)
            if other is None:
                at, victim = (self.tick + ticks_up(self.in_place), target)
            else:
                at = self.tick + self.chrono_projectile_ticks(self.BOUNCE, 'Bounce', layout.distance(target, other))
                victim = other
            self.fly(self.tick, at - self.tick, victim, lambda: self.multiTargetSpell([victim], self.items, self.tick / TPS, 1, self.secondary_damage, 'magical'), source=target, name='bounce')
        self.fly(launch, flight, target, lands, name='volleyball')

class Briar(BuildChampion):
    KEY = 'DA_Briar19'
    HIT_EMPOWERED, HIT_EMPOWERED_ONLY = ('frenzy_left', True)
    HIT_UNIT = 'slash'

    def hit_per(self):
        return int(self.row('NumFrenzyAttacks'))
    AREA = True
    ATTACK, WINDUP = ('CD_Briar19_Attack', 'CD_Briar19_Windup')
    SHORT, LONG = ('CD_Briar19_CastAnim_Short', 'CD_Briar19_CastAnim_Long')
    FRENZY = 3

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, ch = (self.timing, self.chrono(self.ATTACK))
        launch = self.chrono_event(self.ATTACK, 'LaunchAttack')
        normal_len = next((v['length'] for v in self.data.timing.get('attack_variants') or [] if v.get('group') == 'SequentialAttack'))
        normal = [{'selector': s, 'min_as': None, 'launch': launch, 'length': normal_len} for s in (1, 2)]
        customs = sorted((tm for n, tm in ch['events'] if n == 'CustomLaunchAttack1'))
        if len(customs) != 2:
            raise BuildDataError(f'{self.KEY}: {self.ATTACK} has {len(customs)} CustomLaunchAttack1 times')
        frenzy = [(customs[0], ch['length']), (customs[0], ch['length']), (customs[1], ch['anim_end'])]
        t.variants = normal + [{'selector': self.FRENZY + i, 'min_as': None, 'launch': ln, 'length': lg} for i, (ln, lg) in enumerate(frenzy)]
        t.animations = 2
        t.source['variants'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        self.kick = ticks_up(self.chrono_event(self.WINDUP, 'Kick'))
        self.dash = {c: {e: ticks_up(self.chrono_event(c, e)) for e in ('Boom', 'Land', 'Unlock')} for c in (self.SHORT, self.LONG)}
        self._set_cast_lock(self.SHORT)
        self.frenzy_left = 0
        self.frenzy_done = 0
        self._planned = 1
        self._this_frenzy = False
        self.notes = 'Assumes she is at full Health.'

    def _set_cast_lock(self, dash):
        self.timing.cast_lock = (self.kick + self.dash[dash]['Unlock'] + 1) / TPS
        self.timing.source['cast_lock'] = ''

    def aoe_damage(self, level, AD, AP):
        return self.row('DamageAOE_AD', star=level) * AD

    def slash_damage(self, level, AD, AP):
        return self.row('DamageFrenzyAD', star=level) * AD

    def snack_target(self, target):
        near = [d for d in layout.in_play(self.opponents) if layout.distance(self, d) <= self.row('HexRangeSnack')]
        return max(near, key=lambda d: layout.distance(self, d)) if near else target

    def _next_animation(self):
        self._planned = self.FRENZY + self.frenzy_done if self.frenzy_left > 0 else self.launches % 2 + 1
        return (self._planned, self.aspd.stat)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        snack = self.snack_target(target)
        sx, sy = layout.world(self.hex)
        x, y = layout.world(snack.hex)
        dash = self.SHORT if math.hypot(x - sx, y - sy) / 214.5 < 2.5 else self.LONG
        self._set_cast_lock(dash)
        start, ev = (self.tick + self.kick, self.dash[dash])
        self.trace('dash', tick=start, ticks=ev['Land'], to=snack, name=dash.rsplit('_', 1)[1].lower())

        def boom():
            self.aspd.modify('MultiplyAdditive', 1 + self.row('FrenzyAS'), key='briar_frenzy')
            self.frenzy_left, self.frenzy_done = (int(self.row('NumFrenzyAttacks')), 0)

        def land():
            hit = [target] + self.nearby(target, self.row('HexRangeAOE'))
            self.trace('area', at=target, hit=hit)
            self.multiTargetSpell(hit, self.items, self.tick / TPS, len(hit), self.aoe_damage, 'physical')
        self.schedule_tick(start + ev['Boom'], boom)
        self.schedule_tick(start + ev['Land'], land)

    def onLaunch(self, opponents, items):
        self._this_frenzy = self.frenzy_left > 0 and self._planned >= self.FRENZY
        if self._this_frenzy:
            self.frenzy_left -= 1
            self.frenzy_done += 1
            if self.frenzy_left == 0:
                self.aspd.remove('briar_frenzy')
                self.mana_locked_until = self.tick + 1

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_frenzy:
            return super().fire_attack(opponents, items, moment, paid)
        target, now = (opponents[0], self.tick / TPS)
        dmg = self.slash_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('physical', UNIT, ON_HIT, IS_ATTACK, ON_SPELL)
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now), items)

class RenataGlasc(BuildChampion):
    KEY = 'DA_RenataGlasc19'
    AREA = True
    CAST, END = ('CD_RenataGlasc19_Spell', 'CD_RenataGlasc19_SpellEnd')
    CHAIN, MISSILE = ('CD_RenataGlasc19_Projectile', 'CD_RenataGlasc19_Projectile2')
    STRICT_CAPTIVATE_FROM = 5986094

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.launch = self.chrono_event(self.CAST, 'LaunchChains')
        self.end_unlock = self.chrono_event(self.END, 'Unlock')
        self.period = self.row('TickRate')
        self.toxin_ticks = round(self.row('ToxinDuration') / self.period)
        self.toxin_until = {}

    def toxin_tick(self, level, AD, AP):
        return self.row('ToxinDamageAP', star=level) * AP / self.toxin_ticks

    def _toxin(self, target, stacks):
        strict = self.build.changelist >= self.STRICT_CAPTIVATE_FROM or 'CaptivateLongIfStarBelow' in (self.data.d.get('patch_rules') or [])
        long = target.level < self.level if strict else target.level <= self.level
        captivate(self, target, self.row('CaptivateDurationLong' if long else 'CaptivateDurationShort'))
        start = self.tick
        end = start + round(self.row('ToxinDuration') * TPS)
        self.toxin_until[id(target)] = max(self.toxin_until.get(id(target), 0), end)
        for k in range(self.toxin_ticks):
            self.schedule_tick(start + round(k * self.period * TPS), lambda: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.toxin_tick(level, AD, AP) * stacks, 'magical'))

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        launch = self.tick + ticks_up(self.launch)
        hit = launch + self.chrono_projectile_ticks(self.CHAIN, 'Chain', self.target_hexes(target))
        unlock = hit - self.tick + ticks_up(self.end_unlock)
        self.timing.mana_lock = unlock / TPS
        self.timing.cast_lock = (unlock + 1) / TPS
        self.fly(launch, hit - launch, target, lambda: self._toxin(target, int(self.row('PrimaryTargetStacks'))), name='chain')
        n = int(self.row('NumSecondaryTargets'))
        others = self.nearby(target, 99)
        others.sort(key=lambda d: self.toxin_until.get(id(d), 0) > self.tick)
        for d in others[:n]:
            land = launch + self.chrono_projectile_ticks(self.MISSILE, 'Missile', self.target_hexes(d))
            self.fly(launch, land - launch, d, lambda d=d: self._toxin(d, int(self.row('SecondaryTargetStacks'))), name='missile')

class Zoe(BuildChampion):
    KEY = 'DA_Zoe19'
    CAST = 'CD_Zoe19_CastAnim'
    REDIRECT = 'CD_Zoe19_RedirectProjectile'
    BEHIND = 300

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.redirect_at = self.chrono_event(self.CAST, 'RedirectProjectile')
        self.ball_spawn = self.chrono_projectile_spawn(self.REDIRECT, 'Ball')

    def ball_damage(self, level, AD, AP):
        return self.row('SpellDamageAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        hexes = self.target_hexes(target) + self.BEHIND / HEX_UNITS
        land = self.tick + ticks_up(self.redirect_at + self.ball_spawn) + self.chrono_projectile_ticks(self.REDIRECT, 'Ball', hexes)
        if self.tracer is not None:
            (zx, zy), (tx, ty) = (layout.world(self.hex), layout.world(target.hex))
            n = math.hypot(tx - zx, ty - zy) or 1
            behind = (zx - (tx - zx) / n * self.BEHIND, zy - (ty - zy) / n * self.BEHIND)
            redirect = self.tick + ticks_up(self.redirect_at)
            self.trace_projectile(self.tick + ticks_up(self.chrono_event(self.CAST, 'LaunchProjectile')), redirect, self, behind, 'ball')
            self.trace_projectile(redirect + ticks_up(self.ball_spawn), land, behind, target, 'ball')
        self.schedule_tick(land, lambda: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.ball_damage, 'magical'))

class Xayah(BuildChampion):
    KEY = 'DA_Xayah19'
    STACKING = 'Flat Armor Reduction'
    ARMOR_REDUCTION = 'Xayah.ArmorReduction'
    CAST, MISSILE = ('CD_Xayah19_CastAnim', 'CD_Xayah19_SpellMis')
    SPAWN_SPREAD = 0.8
    FAN_START, FAN_WIDTH = (90, 200)
    WAVE_RADIUS = (100, 250)
    WAVE_TAGS = ((), ('ChronoTags.Dynamic.Generic.MissileSelector.1',))

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.wave_events = (self.chrono_event(self.CAST, 'StartFeathers'), self.chrono_event(self.CAST, 'MoreFeathers'))
        self.feather_speed = self.chrono_projectile_speed_fixed(self.MISSILE, 'FeatherMis')
        self.wave_delay = tuple((self.chrono_projectile_delay(self.MISSILE, 'FeatherMis', tags) for tags in self.WAVE_TAGS))
        self.notes = 'Set Flat Armor Reduction: off by default.'

    def chrono_projectile_speed_fixed(self, chrono, projectile):
        speeds = {p['speed'] for p in self.chrono(chrono).get('projectiles') or [] if p['name'] == projectile and p['movement'] == 'TFTFixedSpeedMovement'}
        if len(speeds) != 1:
            raise BuildDataError(f'{self.KEY}: chrono {chrono} has no single fixed speed for {projectile!r} in build {self.build.version} ({sorted(speeds)})')
        return speeds.pop()

    def feather_damage(self, level, AD, AP):
        return self.row('FeatherDamage', star=level) * AD + self.row('FeatherDamageAP', star=level) * AP

    def feathers(self, hexes):
        n = int(self.row('NumFeathers'))
        half = int(n / 2)
        spacing = self.SPAWN_SPREAD / n
        reach = hexes * HEX_UNITS
        out = []
        for wave in (0, 1):
            for k in range(half):
                number = k + 1 if wave == 0 else half - k
                angle = math.radians(self.FAN_START + (number - 1) * self.FAN_WIDTH / half)
                r = self.WAVE_RADIUS[wave]
                dx, dy = (r * math.cos(angle), r * math.sin(angle))
                fly = math.hypot(reach - dx, dy) / self.feather_speed
                out.append((self.wave_events[wave] + k * spacing + self.wave_delay[wave] + fly, (dx, dy), self.wave_events[wave] + k * spacing + self.wave_delay[wave]))
        return out

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        self.schedule_tick(cast + ticks_up(self.wave_events[0]), lambda: self.simulateLaunch(self.items))

        def hit():
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.feather_damage, 'physical')
            stacking.add_flat(target, self.ARMOR_REDUCTION, 'armor', -self.row('ArmorReduction'))
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        fx, fy = ((tx - sx) / n, (ty - sy) / n)
        for land, (dx, dy), launch in self.feathers(self.target_hexes(target)):
            t0, t1 = (cast + ticks_up(launch), cast + ticks_up(land))
            self.fly(t0, t1 - t0, target, hit, source=(sx + dx * fx - dy * fy, sy + dx * fy + dy * fx), name='feather')

class Katarina(BuildChampion):
    KEY = 'DA_Katarina19'
    AREA = True
    CAST = 'CD_Katarina19_CastAnimCombined'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.spin_at = self.chrono_event(self.CAST, 'Spin')
        self.eviscerate_at = self.chrono_event(self.CAST, 'Eviscerate')
        self.captivate_duration = self.row('CaptivateDuration')
        self.notes = 'Assumes her target is in range: no dash.'

    def spin_damage(self, level, AD, AP):
        return self.row('AoEDamageAp', star=level) * AP

    def eviscerate_damage(self, level, AD, AP):
        return self.row('TargetDamageAP', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def spin():
            hit = [target] + self.nearby(target, self.row('AoERadius'))
            self.trace('area', at=self, hit=hit)
            for enemy in hit:
                captivate(self, enemy, self.captivate_duration)
            self.multiTargetSpell(hit, self.items, self.tick / TPS, len(hit), self.spin_damage, 'magical')

        def eviscerate():
            captivate(self, target, self.captivate_duration)
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.eviscerate_damage, 'magical')
        if ticks_up(self.spin_at) == 0:
            spin()
        else:
            self.schedule_tick(self.tick + ticks_up(self.spin_at), spin)
        self.schedule_tick(self.tick + ticks_up(self.eviscerate_at), eviscerate)

class Kayn(BuildChampion):
    KEY = 'DA_Kayn19'
    AREA = True
    TARGETS_SHAPE, TARGETS_MAX, TARGETS_DEFAULT = ('line', 2, 1)
    CAST = 'CD_Kayn19_Spell'
    SHADOW_ASSASSIN_AT = 5.0

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.deal_damage_at = self.chrono_event(self.CAST, 'DealDamage')
        self.notes = 'As the Heartsteel Bias, he becomes the Shadow Assassin 5 s into combat (in game: at 70% Health).'

    def spell_damage(self, level, AD, AP):
        return self.row('SpellPhysicalDamage', star=level) * AD + self.row('SpellMagicDamage', star=level) * AP

    def shadow_assassin(self):
        return bool(getattr(self, 'heartsteel_bias', False)) and self.tick >= round(self.SHADOW_ASSASSIN_AT * TPS)

    def swipe_targets(self, target):
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        ux, uy = ((tx - sx) / n, (ty - sy) / n)
        length = max(self.row('SpellLength'), self.row('SpellHexLength') * HEX_UNITS)
        width = self.row('SpellWidth')
        hit = []
        for d in layout.in_play(self.opponents):
            x, y = layout.world(d.hex)
            a, off = ((x - sx) * ux + (y - sy) * uy, abs((x - sx) * uy - (y - sy) * ux))
            if -1e-09 <= a <= length + 1e-09 and off <= width / 2 + 1e-09:
                hit.append((a, d))
        return [d for _, d in sorted(hit, key=lambda h: h[0])] or [target]

    def doDamage(self, opponent, items, critChance, damageIfCrit, damage, dtype, time, tags=frozenset(), ability_armor_pierce=0, ability_mr_pierce=0):
        super().doDamage(opponent, items, critChance, damageIfCrit, damage, dtype, time, tags, ability_armor_pierce, ability_mr_pierce)
        if UNIT in tags and self.shadow_assassin():
            pre = self.premitigation(critChance, damageIfCrit, damage, tags)
            bonus = pre * self.row('HeartsteelStan_MagicDamagePostTransform')
            super().doDamage(opponent, items, 0, bonus, bonus, 'magical', time, tags=damage_tags('magical', TRAIT))

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def swipe():
            hit = self.swipe_targets(target)
            self.trace('area', at=target, hit=[d for d in hit if d is not target])
            self.multiTargetSpell(hit, self.items, self.tick / TPS, len(hit), self.spell_damage, 'physical')
        self.schedule_tick(self.tick + ticks_up(self.deal_damage_at), swipe)

class Qiyana(BuildChampion):
    KEY = 'DA_Qiyana19'
    AREA = True
    CAST = 'CD_Qiyana19_CastAnimNoMove'
    HEX = 214.5
    WAVE_HALF_LENGTH, WAVE_HALF_WIDTH = (50, 220)
    RING = ('Red', 'Green', 'Blue')

    def __init__(self, level, build=None):
        super().__init__(level, build)
        ch = self.CAST
        wave = next((p for p in self.chrono(ch).get('projectiles') or [] if p['name'] == 'Wave'))
        self.wave_spawn = wave['spawn_at'][0]
        self.wave_speed = self.chrono_projectile_speed(ch, 'Wave')
        mana_unlock, unlock = (self.chrono_event(ch, 'ManaUnlock'), self.chrono_event(ch, 'Unlock'))
        self.mana_unlock_ticks = ticks_up(mana_unlock)
        t = self.timing
        t.mana_lock = self.mana_unlock_ticks / TPS
        t.cast_lock = (ticks_up(unlock) + 1) / TPS
        t.source['mana_lock'] = ''
        t.source['cast_lock'] = ''
        self.ring_ticks = round(self.row('TimeRingChange') * TPS)
        self.notes = 'Her ring starts Red and changes every 1.5 s (in game: random); she casts without dashing.'

    def ring_colour(self, tick):
        return self.RING[tick // self.ring_ticks % len(self.RING)]

    def wave_damage(self, level, AD, AP, colour='Green'):
        red = 1 + (self.row('RedBonusDamagePercent', star=level) if colour == 'Red' else 0)
        return (self.row('DamageAP', star=level) * AP + self.row('DamageAD', star=level) * AD) * red

    def wave_hits(self, target):
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        ux, uy = ((tx - sx) / n, (ty - sy) / n)
        end = n + self.row('WaveNumHexesBehindTarget') * self.HEX
        hit = []
        for d in layout.in_play(self.opponents):
            x, y = layout.world(d.hex)
            a, off = ((x - sx) * ux + (y - sy) * uy, abs((x - sx) * uy - (y - sy) * ux))
            if -1e-09 <= a <= end + 1e-09 and off <= self.WAVE_HALF_WIDTH + 1e-09:
                hit.append((d, a))
        return sorted(hit, key=lambda h: h[1])

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        colour = self.ring_colour(cast)
        self.schedule_tick(cast + ticks_up(self.chrono_event(self.CAST, 'Fire')), lambda: self.simulateLaunch(self.items))
        spawn = cast + ticks_up(self.wave_spawn)
        hits = self.wave_hits(target)
        secondary = self.row('SecondaryDamagePercent')
        if hits:
            last = spawn + ticks_up(max(0, hits[-1][1] - self.WAVE_HALF_LENGTH) / self.wave_speed)
            self.trace('dash', tick=spawn, ticks=last - spawn, to=hits[-1][0], name='wave')
        for d, along in hits:
            eff = 1 if d is target else secondary

            def land(d=d, eff=eff):
                self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.wave_damage(level, AD, AP, colour) * eff, 'physical')
            self.schedule_tick(spawn + ticks_up(max(0, along - self.WAVE_HALF_LENGTH) / self.wave_speed), land)

        def refund():
            self.curMana += self.row('BlueManaRefund') * self.manaGainMultiplier.stat
        if colour == 'Blue':
            self.schedule_tick(cast + self.mana_unlock_ticks, refund)

class Seraphine(BuildChampion):
    KEY = 'DA_SeraphineIndie19'
    FORM = 1
    MODE = 'Indie'
    CAST = 'CD_Seraphine19_CastAnim'
    NOTE, BONUS, HIGH = ('CD_Seraphine19_Splines', 'CD_Seraphine19_SplinesBonus', 'CD_Seraphine19_HighNoteMis')
    SPELL_DURATION, SPELL_TICK_RATE = (2.1, 0.15)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.cast_events = {e: self.chrono_event(self.CAST, e) for e in ('HighNote', 'BeginFire', 'SecondFire', 'ThirdFire')}
        self.num_fires = round(self.SPELL_DURATION / self.SPELL_TICK_RATE + 1)
        self.note_divisor = self.num_fires * 2
        extra = round(self.row('RisingStarExtraNotes'))
        self.bonus_volleys = (extra - round(extra / 2), round(extra / 2))

    def note_damage(self, level, AD, AP):
        return self.row('DamageAP', star=level) * AP / self.note_divisor

    def bonus_damage(self, level, AD, AP):
        return self.row('ExtraNoteDamageAP', star=level) * AP

    def high_damage(self, level, AD, AP):
        return self.row('HighNoteDamageAP', star=level) * AP

    def _note(self, at, chrono, projectile, target, damage, name):

        def land():
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, damage, 'magical')
        flight = self.chrono_projectile_ticks(chrono, projectile, self.target_hexes(target))
        self.fly(at, flight, target, land, name=name)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick

        def at(seconds, fn):
            if ticks_up(seconds) == 0:
                fn()
            else:
                self.schedule_tick(cast + ticks_up(seconds), fn)
        if self.FORM >= 3:

            def high_notes():
                for d in layout.in_play(self.opponents):
                    self._note(self.tick, self.HIGH, 'HighNote', d, self.high_damage, 'high note')
            at(self.cast_events['HighNote'], high_notes)
        for k in range(self.num_fires):
            for side in (0, 1):
                t = self.cast_events['BeginFire'] + k * self.SPELL_TICK_RATE + side * self.SPELL_TICK_RATE / 2
                at(t, lambda: self._note(self.tick, self.NOTE, 'SpellMis', target, self.note_damage, 'note'))
        if self.FORM >= 2:
            for event, n in zip(('SecondFire', 'ThirdFire'), self.bonus_volleys):

                def volley(n=n):
                    near = self.nearest(n) or [target]
                    for j in range(n):
                        self._note(self.tick, self.BONUS, 'SpellMis', near[j % len(near)], self.bonus_damage, 'bonus note')
                at(self.cast_events[event], volley)

class Yuumi(BuildChampion):
    KEY = 'DA_Yuumi19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 5
    STACKING = 'Flat MR Shred'
    MR_SHRED = 'Yuumi.MRShred'
    CAST = 'CD_Yuumi19_CastAnimRight'
    SELF_BOUNCE, TOPPLE = ('CD_Yuumi19_ToppleNormalDiscSelfBounce', 'CD_Yuumi19_ToppleNormalDisc')

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.disk_at, self.encore_at = (self.chrono_event(self.CAST, 'Disk'), self.chrono_event(self.CAST, 'EncoreDisk'))
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock'))
        t = self.timing
        t.mana_lock, t.cast_lock = (unlock / TPS, (unlock + 1) / TPS)
        t.source['mana_lock'] = t.source['cast_lock'] = ''
        self.self_bounce = ticks_up(self.chrono(self.SELF_BOUNCE)['length'])
        self.stacks = {}
        self.topples = {}
        self.notes = 'Set Flat MR Shred: off by default.'

    def disc_damage(self, level, AD, AP):
        return self.row('DoTDamageAP', star=level) * AP

    def encore_effectiveness(self):
        return self.trait_value('DA_Encore19', 'RecastEffectiveness') if self.trait_tier('DA_Encore19') else 0

    def _disc_lands(self, target, prop, encore=False):
        self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.disc_damage(level, AD, AP) * prop, 'magical')
        if encore:
            stacking.add_flat(target, self.MR_SHRED, 'mr', self.shred_per_action())
        discs = self.stacks.setdefault(id(target), [])
        discs.append(prop)
        if len(discs) >= self.row('NumDiscsToPop') + 1:
            total = sum(discs)
            discs.clear()
            self.topples[id(target)] = self.topples.get(id(target), 0) + 1
            self._topple(target, total)
        else:
            self._shred_while_on(target)

    def shred_per_action(self):
        return -self.row('MRShredPerSecond') * self.row('TickRate')

    def _shred_while_on(self, target):
        if not stacking.active(target):
            return
        start, rate, topples = (self.tick, self.row('TickRate'), self.topples.get(id(target), 0))

        def action(k):
            if self.topples.get(id(target), 0) != topples:
                return
            stacking.add_flat(target, self.MR_SHRED, 'mr', self.shred_per_action())
            self.schedule_tick(start + ticks_up((k + 1) * rate), lambda: action(k + 1))
        action(0)

    def _topple(self, target, total):
        main = self.row('PoppedDotPercentToMainTarget') * total
        share = self.row('PoppedDotPercentToOtherTargets') / self.row('NumTargetsToDistributeDiscs') * total

        def hit(d, prop):
            return lambda: self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.disc_damage(level, AD, AP) * prop, 'magical')
        self.fly(self.tick, self.self_bounce, target, hit(target, main), source=target, name='topple')
        others = layout.around(target, 99, self.opponents)[:int(self.row('NumTargetsToDistributeDiscs'))]
        for d in others:
            flight = self.chrono_projectile_ticks(self.TOPPLE, 'ToppleDisc', layout.distance(target, d))
            self.fly(self.tick, flight, d, hit(d, share), source=target, name='topple')

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        throws = [(self.disk_at, 'Disc', 1)]
        if self.trait_tier('DA_Encore19'):
            throws.append((self.encore_at, 'EncoreDisc', self.encore_effectiveness()))
        for at, name, prop in throws:

            def throw(name=name, prop=prop):
                flight = self.chrono_projectile_ticks(self.CAST, name, self.target_hexes(target))
                self.fly(self.tick, flight, target, lambda: self._disc_lands(target, prop, name == 'EncoreDisc'), name='disc')
            self.schedule_tick(cast + ticks_up(at), throw)

class Yone(BuildChampion):
    KEY = 'DA_Yone19'
    HIT_ITEMS = 'both'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CAST, PART2, MISSILE = ('CD_Yone19_CastAnim', 'CD_Yone19_CastAnim_Part2', 'CD_Yone19_SpellMissile')
    TIME_BETWEEN_SLASHES, SPEED_UP_WITH_AS, MAX_SPEED_UP = (0.085, 0.5, 2.0)
    SLASHES_PER_LAUNCH = 3
    SLICE_FLOOR_FROM = 6086653

    @staticmethod
    def strike_on_target(k, p, floor_rule):
        return share_on_target(k, p, floor_rule)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.start_strikes = self.chrono_event(self.CAST, 'StartStrikes')
        self.deal, self.unlock = (self.chrono_event(self.PART2, 'DealDamage'), self.chrono_event(self.PART2, 'Unlock'))
        self.damage_times = sorted((t for n, t in self.chrono(self.MISSILE)['events'] if n == 'Damage'))
        self.timing.lock_scales_with_as = False
        self.timing.source['lock_scales_with_as'] = ''
        self._set_locks()

    def ap_form(self):
        return self.ap.stat > self.bonus_ad.stat

    def bias(self):
        return bool(getattr(self, 'heartsteel_bias', False))

    def strikes(self):
        n = int(self.row('NumSpirits'))
        return (n + (int(self.row('HeartsteelStan_ExtraClones')) if self.bias() else 0), n)

    def slash_interval(self):
        n, base = self.strikes()
        speed = min((max(self.aspd.stat / self.base_aspd, 1) - 1) * self.SPEED_UP_WITH_AS, self.MAX_SPEED_UP)
        return self.TIME_BETWEEN_SLASHES * (base / n) / (1 + speed)

    def _set_locks(self):
        n, _ = self.strikes()
        end = ticks_up(self.start_strikes + (n - 1) * self.slash_interval() + self.unlock)
        self.timing.mana_lock, self.timing.cast_lock = (end / TPS, (end + 1) / TPS)
        self.timing.source['mana_lock'] = self.timing.source['cast_lock'] = ''

    def _scale(self, row):
        ap = self.ap_form()
        return lambda level, AD, AP: self.row(row, star=level) * (AP if ap else AD)

    def _dtype(self):
        return 'magical' if self.ap_form() else 'physical'

    def performAttack(self, opponents, items, time, multiplier=None, generateMana=True):
        if not self.ap_form():
            return super().performAttack(opponents, items, time, multiplier, generateMana)
        attack = Attack(opponents=opponents, multiplier=multiplier if multiplier is not None else Stat(0, 1, 0), scaling=lambda level, baseAD, AD, AP: self.row('AutoAttackDamage', star=level) * AP, attackType='magical')
        self.doAttack(attack, items, time)
        if generateMana:
            self.addMana(self.manaPerAttack.stat)
        if opponents:
            self.emit(ONHIT_AFTER, CombatEvent(self, opponents[0], tags=damage_tags('magical', UNIT, IS_ATTACK, ON_HIT), time=time), items)

    def _hit(self, targets, row):
        ignore = self.row('HeartsteelStan_ArmorIgnore') if self.bias() else 0
        ap = self.ap_form()
        self.multiTargetSpell(targets, self.items, self.tick / TPS, len(targets), self._scale(row), self._dtype(), ability_armor_pierce=0 if ap else ignore, ability_mr_pierce=ignore if ap else 0)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        self._set_locks()
        n, _ = self.strikes()
        interval = self.slash_interval()
        bonus = []
        p = self.row('PercentStrikesOnTarget')

        def slice_target(k):
            if self.strike_on_target(k, p, self.build.changelist >= self.SLICE_FLOOR_FROM):
                return target
            if not bonus:
                near = [d for d in layout.around(target, self.row('AOERangeAroundCurrentTarget'), self.opponents)]
                bonus.extend(near[:int(self.row('NumBonusEnemies'))] or [target])
            return bonus.pop(0)
        for k in range(n):
            at = self.start_strikes + k * interval

            def strike(k=k):
                d = slice_target(k)
                hit_at = self.tick + ticks_up(self.damage_times[k % len(self.damage_times)])
                self.trace_projectile(self.tick, hit_at, self, d, 'strike')
                self.schedule_tick(hit_at, lambda: self._hit([d], 'PrimaryDamage'))
                if (k + 1) % self.SLASHES_PER_LAUNCH == 0:
                    self.simulateLaunch(self.items)
            self.schedule_tick(cast + ticks_up(at), strike)
        final = self.start_strikes + (n - 1) * interval
        self.schedule_tick(cast + ticks_up(final + self.deal), lambda: self._hit([target], 'SecondaryDamage'))

class Tristana(BuildChampion):
    KEY = 'DA_Tristana19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    PART1, SHOT = ('CD_Tristana19_CastAnim_Part1', 'CD_Tristana19_CastAnim_FinalShot')
    SHOT_RATES = (1.25, 1.25, 1.0)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.part1_unlock = ticks_up(self.chrono_event(self.PART1, 'Unlock'))
        self.shot_unlock = self.chrono_event(self.SHOT, 'Unlock')
        self.shot_spawn = next((p['spawn_at'][0] for p in self.chrono(self.SHOT)['projectiles'] if p['name'] == 'MainBomb'))
        self.shot_starts = [self.part1_unlock]
        for rate in self.SHOT_RATES[:-1]:
            self.shot_starts.append(self.shot_starts[-1] + ticks_up(self.shot_unlock / rate))
        end = self.shot_starts[-1] + ticks_up(self.shot_unlock / self.SHOT_RATES[-1])
        t = self.timing
        t.mana_lock, t.cast_lock = (end / TPS, (end + 1) / TPS)
        t.source['mana_lock'] = t.source['cast_lock'] = ''

    def bomb_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        others = [d for d in self.nearest(3) if d is not target][:2]
        order = [others[0] if others else target, others[1] if len(others) > 1 else target, target]
        big = self.row('FinalShotPercentOfNormalShot')
        for k, (d, start, rate) in enumerate(zip(order, self.shot_starts, self.SHOT_RATES)):
            last = k == len(order) - 1

            def shoot(d=d, last=last):
                flight = self.chrono_projectile_ticks(self.SHOT, 'MainBomb', self.target_hexes(d))

                def detonate():
                    if last:
                        self.simulateLaunch(self.items)
                    self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.bomb_damage(level, AD, AP) * (big if last else 1), 'physical')
                self.fly(self.tick, flight, d, detonate, name='bomb')
            self.schedule_tick(cast + start + ticks_up(self.shot_spawn / rate), shoot)

class Mel(BuildChampion):
    KEY = 'DA_Mel19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    STACKING = 'Blues stacks'
    BLUES = 'Mel.Blues'
    CAST, OUT, MISSILE = ('CD_Mel19_CastAnim', 'CD_Mel19_CastAnimOut', 'CD_Mel19_SpellMissile')
    TIME_BETWEEN_MISSILES = 0.04

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.fire_at = self.chrono_event(self.CAST, 'Fire')
        self.num_missiles = int(self.row('NumMissiles'))
        finished = ticks_up(self.fire_at + self.num_missiles * self.TIME_BETWEEN_MISSILES)
        end = finished + ticks_up(self.chrono_event(self.OUT, 'Unlock'))
        t = self.timing
        t.mana_lock, t.cast_lock = (end / TPS, (end + 1) / TPS)
        t.source['mana_lock'] = t.source['cast_lock'] = ''
        speeds = {p['speed'] for p in self.chrono(self.MISSILE).get('projectiles') or [] if p['name'] == 'SpellMis' and p['movement'] == 'TFTFixedSpeedSplineMovement'}
        if len(speeds) != 1:
            raise BuildDataError(f'{self.KEY}: {self.MISSILE} fixed-speed SpellMis speeds {speeds}')
        self.missile_speed = speeds.pop()
        self.per_stack = self.row('NegativeDRForRadianceBundle') / self.row('RadianceStacksForNegativeDR')
        self.notes = 'Set Blues stacks: off by default.'

    def missile_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def _missile_lands(self, d):
        amp = 1 + self.per_stack * stacking.count(d, self.BLUES)
        self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.missile_damage(level, AD, AP) * amp, 'magical')
        stacking.add(d, self.BLUES)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        period = 1 / (1 - self.row('PercentDamageOnCurrentTarget'))
        others = []

        def pick(n):
            if n % period <= 1 + 1e-09:
                return target
            if not others:
                others.extend([d for d in self.nearest(int(self.row('NumEnemies'))) if d is not target] or [target])
            return others.pop(0)
        for n in range(1, self.num_missiles + 1):

            def fire(n=n):
                d = pick(n)
                flight = projectile_ticks(self.missile_speed, self.target_hexes(d))
                self.fly(self.tick, flight, d, lambda: self._missile_lands(d), name='missile')
            self.schedule_tick(cast + ticks_up(self.fire_at + (n - 1) * self.TIME_BETWEEN_MISSILES), fire)

class Jinx(BuildChampion):
    KEY = 'DA_Jinx19'
    HIT_UNIT = 'rocket'

    def hit_per(self):
        return self.num_missiles()
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CAST, MISSILE = ('CD_Jinx19_Spell_FixedTime', 'CD_Jinx19_Missile_new')
    FIRE_OVER_TIME = 1.2

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.begin_firing = self.chrono_event(self.CAST, 'BeginFiring')
        speeds = {p['speed'] for p in self.chrono(self.MISSILE).get('projectiles') or [] if p['name'] == 'Rocket'}
        if len(speeds) != 1:
            raise BuildDataError(f'{self.KEY}: {self.MISSILE} Rocket speeds {speeds}')
        self.rocket_speed = speeds.pop()

    def num_missiles(self):
        bonus = max(0.0, self.aspd.stat / self.base_aspd - 1)
        return int(math.floor(self.row('BaseMissiles') + bonus / self.row('BonusASPerBonusMissile') + 0.5))

    def missile_damage(self, level, AD, AP):
        return self.row('DamagePerMissileAD', star=level) * AD + self.row('DamagePerMissileAP', star=level) * AP

    def plan(self, n):
        shares = [('AATarget', self.row('PercentMissilesOnCurrentTarget')), ('NHexRange', self.row('PercentMissilesOnNHexWithinTarget')), ('Other', self.row('PercentMissilesEveryoneElse'))]
        total = sum((s for _, s in shares))
        logic = []
        for name, s in shares:
            logic += [name] * int(math.floor(n * s / total + 0.5))
        logic += ['AATarget'] * max(0, n - len(logic))
        logic = logic[:n]
        counts = {k: logic.count(k) for k in ('AATarget', 'NHexRange', 'Other')}
        slots = sorted((((i + 0.5) / c, k) for k, c in counts.items() for i in range(c)))
        return [k for _, k in slots]

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        n = self.num_missiles()
        near = layout.around(target, self.row('NHex'), self.opponents)
        rest = [d for d in layout.in_play(self.opponents) if d is not target and d not in near]
        pools = {'AATarget': [target], 'NHexRange': near or [target], 'Other': rest or near or [target]}
        used = {k: 0 for k in pools}
        interval = self.FIRE_OVER_TIME / (n - 1) if n > 1 else 0
        per_launch = int(self.row('NumMissilesPerSimulatedAuto'))
        for k, kind in enumerate(self.plan(n)):
            pool = pools[kind]
            d = pool[used[kind] % len(pool)]
            used[kind] += 1

            def fire(d=d, k=k):
                if (k + 1) % per_launch == 0:
                    self.simulateLaunch(self.items)
                flight = projectile_ticks(self.rocket_speed, self.target_hexes(d))
                self.fly(self.tick, flight, d, lambda: self.multiTargetSpell([d], self.items, self.tick / TPS, 1, self.missile_damage, 'physical'), name='rocket')
            self.schedule_tick(cast + ticks_up(self.begin_firing + k * interval), fire)

class Ahri(BuildChampion):
    KEY = 'DA_Ahri19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 2
    BASIC, POSE, EMPOWERED = ('CD_19_Ahri_CastAnim_Basic', 'CD_19_Ahri_SpiritRushActivationPose', 'CD_19_Ahri_CastAnim_Empowered')
    FOX = 'CD_Ahri19_FoxFireAtTarget'
    SPREAD = 'CD_Ahri19_EmpowedSpell_SpreadMissile'
    BASIC_SPREAD = 0.5
    SPLIT_EVERY = 2
    SPLIT_AT = 0.5

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.start_missiles = self.chrono_event(self.BASIC, 'StartMissiles')
        self.basic_unlock = ticks_up(self.chrono_event(self.BASIC, 'Unlock'))
        self.pose_unlock = ticks_up(self.chrono_event(self.POSE, 'Unlock'))
        self.empowered_unlock = ticks_up(self.chrono_event(self.EMPOWERED, 'Unlock'))
        emp = self.chrono(self.EMPOWERED).get('projectiles') or []
        self.heart_launch = self.chrono_projectile_spawn(self.EMPOWERED, 'HeartMis') + self.chrono_projectile_delay(self.EMPOWERED, 'HeartMis')
        self.heart_speed = self.chrono_projectile_speed(self.EMPOWERED, 'HeartMis')
        self.split_launches = sorted((t + (p.get('delay') or 0) for p in emp if p['name'] == 'SpellMis' for t in p['spawn_at']))
        self.split_speed = self.chrono_projectile_speed(self.EMPOWERED, 'SpellMis')
        spread = [p for p in self.chrono(self.SPREAD).get('projectiles') or [] if p['name'] == 'SpellMis']
        waits = {t + (p.get('delay') or 0) for p in spread for t in p['spawn_at']}
        if len(waits) != 1:
            raise BuildDataError(f'{self.KEY}: {self.SPREAD} spread missiles wait {sorted(waits)}')
        self.split_wait = waits.pop()
        self.spread_speed = self.chrono_projectile_speed(self.SPREAD, 'SpellMis')
        self.fox = int(self.row('BaseFoxFires'))

    def fox_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def heart_damage(self, level, AD, AP):
        return self.row('APDamage_Secondary', star=level) * AP

    def _locks(self, end):
        self.timing.mana_lock, self.timing.cast_lock = (end / TPS, (end + 1) / TPS)

    def _hit(self, d, damage):
        self.multiTargetSpell([d], self.items, self.tick / TPS, 1, damage, 'magical')

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick
        top = int(self.row('MaxFoxFires'))
        n = self.fox
        if n >= top:
            self._locks(self.empowered_unlock)
            self.schedule_tick(cast + ticks_up(self.heart_launch), lambda: self.fly(self.tick, projectile_ticks(self.heart_speed, self.target_hexes(target)), target, lambda: self._hit(target, self.heart_damage), name='heart'))
            near = layout.around(target, self.row('HexRangeAroundTarget'), self.opponents) or [target]
            (sx, sy), (tx, ty) = (layout.world(self.hex), layout.world(target.hex))
            mid = ((sx + tx) / 2, (sy + ty) / 2)
            first = math.hypot(tx - sx, ty - sy) * self.SPLIT_AT / self.split_speed
            for k in range(n):
                d = target if k % self.SPLIT_EVERY == 0 else near[k // self.SPLIT_EVERY % len(near)]
                dx, dy = layout.world(d.hex)
                second = math.hypot(dx - mid[0], dy - mid[1]) / self.spread_speed

                def fire(d=d, second=second):
                    self.fly(self.tick, ticks_up(first + self.split_wait + second), d, lambda: self._hit(d, self.fox_damage), name='fox-fire')
                self.schedule_tick(cast + ticks_up(self.split_launches[k % len(self.split_launches)]), fire)
            return
        after = min(top, n + int(self.row('FoxFiresPerCast')))
        self._locks(self.basic_unlock + (self.pose_unlock if after >= top else 0))
        for k in range(n):

            def fire():
                self.fly(self.tick, self.chrono_projectile_ticks(self.FOX, 'SpellMis', self.target_hexes(target)), target, lambda: self._hit(target, self.fox_damage), name='fox-fire')
            self.schedule_tick(cast + ticks_up(self.start_missiles + k * self.BASIC_SPREAD / n), fire)

        def add():
            self.fox = after
        self.schedule_tick(cast + self.basic_unlock, add)

class Jhin(BuildChampion):
    KEY = 'DA_Jhin19'
    HIT_MODES = ('attack',)

    def hit_attack_cycle(self):
        return 4
    AREA = True
    TARGETS_SHAPE, TARGETS_MAX = ('line', 3)
    ATTACK = 'CD_Jhin19_Attack_new'
    VIOLIN = 'CD_Jhin19_ViolinAttack'
    VIOLIN_PIERCE = 'CD_Jhin19_ViolinAttack_Piercing'
    SHOT, PIERCE_SHOT, PIERCE = ('CD_Jhin19_4thShotMis', 'CD_Jhin19_4thPiercingMis', 'CD_Jhin19_PiercingMis')
    ULT = 'CD_Jhin19_CastAnim'
    ENCORE_DELAY, ULT_DELAY, ATTACK_LOCKOUT = (0.1, 0.6, 0.6)
    VIOLIN_SPEED, FOURTH_VIOLIN_SPEED, PIERCE_LENGTH, AS_SCALAR, HALF_WIDTH = (3000, 4200, 3000, 0.8, 150)
    AMMO = 4

    def __init__(self, level, build=None):
        super().__init__(level, build)
        base_as = self.row('BaseAttackSpeed', star=level)
        ratio = self.row('ASToADRatio')
        self.aspd.modify('=', 1.0, channel=0)
        self.aspd.modify('at most', base_as, channel=2)
        self.aspd.modify('at least', base_as, channel=2)
        self.bonus_ad.modify('+', AttributeBased(self.aspd, ratio, post=-ratio, up_to=1), channel=2)
        self.seq, self.fourth_shots, self.ascended = (1, 0, False)
        self.ammo = self.AMMO
        self.ascend_at = self.row('Num4thShotsToAscend', star=level)
        self.pierce_launch = self.chrono_event(self.ATTACK, 'CustomLaunchAttack2')
        self.violin_encore_at = self.chrono_event(self.VIOLIN, 'Encore')

    def canCast(self, time=None):
        return False

    def violin_damage(self, level, AD, AP):
        return self.row('ViolinDamageAD', star=level) * AD

    def shot_damage(self, level, AD, AP):
        return self.row('4thShotDamageAD', star=level) * AD + self.row('4thShotDamageAP', star=level) * AP

    def scalar(self):
        return self.aspd.stat / self.AS_SCALAR

    def encore(self):
        return self.trait_value('DA_Encore19', 'RecastEffectiveness') if self.trait_tier('DA_Encore19') else 0

    def pierce_hits(self, target):
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        ux, uy = ((tx - sx) / n, (ty - sy) / n)
        hit = []
        for d in layout.in_play(self.opponents):
            x, y = layout.world(d.hex)
            a, off = ((x - sx) * ux + (y - sy) * uy, abs((x - sx) * uy - (y - sy) * ux))
            if 0 < a <= self.PIERCE_LENGTH and off <= self.HALF_WIDTH + 1e-09:
                hit.append((d, a))
        return sorted(hit, key=lambda h: h[1]) or [(target, n)]

    def onLaunch(self, opponents, items):
        self._shot = (self.seq, self.ascended)
        self.ammo -= 1
        self.curMana = self.ammo

        def reload():
            if self.ammo == 0:
                self.ammo = self.curMana = self.AMMO
        self.schedule_tick(self.tick + ticks_up(self.ATTACK_LOCKOUT / self.scalar()), reload)
        if self.seq == 4 and (not self.ascended):
            self.fourth_shots += 1
            if self.fourth_shots >= self.ascend_at:
                self.schedule_tick(self.tick + ticks_up(self.ULT_DELAY / self.scalar()), self._ascend)
        self.seq = self.seq % 4 + 1

    def _ascend(self):
        unlock = ticks_up(self.chrono_event(self.ULT, 'Unlock'))
        self.busy_until = self.tick + unlock + 1
        self.attacking = False
        self.ascend_tick = self.tick

        def ulti_form():
            self.ascended = True
            self.timing.launch = self.pierce_launch
        self.schedule_tick(self.tick + unlock, ulti_form)

    def fire_attack(self, opponents, items, moment, paid):
        seq, ascended = self._shot
        target = opponents[0]
        r = self.encore()
        encore_tick = self.tick + ticks_up(self.ENCORE_DELAY / self.scalar())
        if not ascended:
            if seq < 4:
                super().fire_attack(opponents, items, moment, paid)
            else:
                self._fourth_shot(target, 1, IS_ATTACK)
                if r:
                    self.schedule_tick(encore_tick, lambda: self._fourth_shot(target, r))
            self._violins(target, seq, self.FOURTH_VIOLIN_SPEED if seq == 4 else self.VIOLIN_SPEED, r)
            return
        if seq < 4:
            self._pierce(target, self.PIERCE, 'PiercingMis', self._pierced_attack)
        else:
            self._pierce(target, self.PIERCE_SHOT, '4thPiercingMis', lambda d, m: self._shot_lands(d, m, IS_ATTACK, eff=m))
            if r:
                self.schedule_tick(encore_tick, lambda: self._pierce(target, self.PIERCE_SHOT, '4thPiercingMis', lambda d, m: self._shot_lands(d, m * r, eff=m * r)))
        for _ in range(self.AMMO):
            self._pierce(target, self.VIOLIN_PIERCE, 'ViolinMisPierce', self._violin_pierces, name='violin')
        if r:

            def encore_violins():
                for _ in range(self.AMMO):
                    self._pierce(target, self.VIOLIN_PIERCE, 'ViolinMisPierce', lambda d, m: self._violin_pierces(d, m * r), name='violin')
            self.schedule_tick(self.tick + ticks_up(self.violin_encore_at / self.scalar()), encore_violins)

    def _violins(self, target, n, speed, r):
        flight = projectile_ticks(speed, self.target_hexes(target))

        def lands(mult):
            captivate(self, target, self.row('CaptivateDuration'))
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.violin_damage(level, AD, AP) * mult, 'physical')
        self.fly(self.tick, flight, target, lambda: lands(n), name='violin')
        if r:
            at = self.tick + ticks_up(self.violin_encore_at / self.scalar())
            self.fly(at, flight, target, lambda: lands(r * n), name='violin')

    def _fourth_shot(self, target, mult, *extra):
        flight = self.chrono_projectile_ticks(self.SHOT, '4thShot', self.target_hexes(target))
        self.fly(self.tick, flight, target, lambda: self._shot_lands(target, mult, *extra, eff=mult), name='4th shot')

    def _shot_lands(self, target, mult, *tags, eff=1.0):
        items, now = (self.items, self.tick / TPS)
        captivate(self, target, self.row('CaptivateDuration'))
        dmg = self.shot_damage(self.level, self.bonus_ad.stat, self.ap.stat) * mult
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('physical', UNIT, ON_SPELL, ON_HIT, *tags)
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now, effectiveness=eff), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), items)

    def _pierce(self, target, chrono, projectile, land, name='pierce'):
        speed = self.chrono_projectile_speed(chrono, projectile)
        reduction, floor = (self.row('DamageReductionPerHit'), self.row('MinDamagePercent'))
        mult = 1.0
        hits = self.pierce_hits(target)
        self.trace_projectile(self.tick, self.tick + ticks_up(hits[-1][1] / speed), self, hits[-1][0], name)
        for d, along in hits:
            self.schedule_tick(self.tick + ticks_up(max(0, along - 50) / speed), lambda d=d, m=mult: land(d, m))
            mult = max(mult * (1 - reduction), floor)

    def _violin_pierces(self, d, mult):
        captivate(self, d, self.row('CaptivateDuration'))
        self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.violin_damage(level, AD, AP) * mult, 'physical')

    def _pierced_attack(self, d, mult):
        self.numAttacks += 1
        self.performAttack([d], self.items, self.tick / TPS, Stat(0, mult, 0), generateMana=False, effectiveness=mult)

class SeraphineRisingStar(Seraphine):
    KEY = 'DA_SeraphineRisingStar19'
    FORM = 2
    MODE = 'Rising Star'
    display_name = 'Seraphine (Rising Star)'

class SeraphineSuperstar(Seraphine):
    KEY = 'DA_SeraphineSuperstar19'
    FORM = 3
    AREA = True
    TARGETS_DEFAULT, TARGETS_MAX = (8, 9)
    MODE = 'Superstar'
    display_name = 'Seraphine (Superstar)'

class Vladimir(BuildChampion):
    KEY = 'DA_Vladimir19'
    AREA = True
    TARGETS_DEFAULT, TARGETS_MIN, TARGETS_MAX = (7, 3, 9)
    TARGETS_SHAPE, TARGETS_RINGS = ('rings', (0, 1, 1, 2, 2, 3, 3, 4, 4))
    NORMAL, SPECIAL, CHANDELIER = ('CD_Vladimir19_CastNormal', 'CD_Vladimir19_CastSpecial', 'CD_Vladimir19_Chandelier')

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.casts = 0
        self.notes = "His passive's Captivate on debuffed enemies isn't simulated."
        self.cast_at = self.chrono_event(self.NORMAL, 'Cast')
        self.drop_at = self.chrono_event(self.CHANDELIER, 'Damage')
        self.locks = {name: self._locks(name) for name in (self.NORMAL, self.SPECIAL)}

    def _locks(self, chrono):
        unlock = ticks_up(self.chrono_event(chrono, 'Unlock')) / TPS
        return (unlock + 1 / TPS, unlock)

    def big_cast(self):
        return (self.casts + 1) % int(self.row('NumCastsForChandelier')) == 0

    def normal_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def chandelier_damage(self, level, AD, AP, ring=0):
        share = max(self.row('DamageMinimumPercent'), 1 - self.row('DamageReductionPerHexFromCenter') * ring)
        return self.row('ChandelierDamage', star=level) * AP * share

    def main_targets(self, target):
        n = int(self.row('NumEnemiesMainCast'))
        picked = ([target] + self.nearest(n, exclude=(target,)))[:n]
        return [picked[i % len(picked)] for i in range(n)]

    def performAbility(self, opponents, items, time):
        big = self.big_cast()
        self.casts += 1
        self.timing.cast_lock, self.timing.mana_lock = self.locks[self.SPECIAL if big else self.NORMAL]
        target = opponents[0]
        if big:

            def drop():
                hit = layout.in_play(self.opponents)
                self.trace('area', at=target, hit=hit)
                for d in hit:
                    ring = layout.distance(target, d)
                    self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP, ring=ring: self.chandelier_damage(level, AD, AP, ring), 'magical')
            self.schedule_tick(self.tick + ticks_up(self.drop_at), drop)
        else:

            def strike():
                for d in self.main_targets(target):
                    self.multiTargetSpell([d], self.items, self.tick / TPS, 1, self.normal_damage, 'magical')
                    captivate(self, d, self.row('CaptivateSpellDuration'))
            self.schedule_tick(self.tick + ticks_up(self.cast_at), strike)

class Alune(BuildChampion):
    KEY = 'DA_Alune19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CAST, MISSILE = ('CD_Alune19_CastAnim', 'CD_Alune19_Heartsteel_SpellMissile')
    TIME_BETWEEN_MISSILES = 0.04

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.damage_at = self.chrono_event(self.CAST, 'Damage')
        self.missiles_at = self.chrono_event(self.CAST, 'FireHeartsteelMissiles')
        speeds = {p['speed'] for p in self.chrono(self.MISSILE).get('projectiles') or [] if p['name'] == 'SpellMis'}
        if len(speeds) != 1:
            raise BuildDataError(f'{self.KEY}: {self.MISSILE} SpellMis speeds {speeds}')
        self.missile_speed = speeds.pop()

    def split_damage(self, level, AD, AP):
        return self.row('AOESplitDamage', star=level) * AP

    def target_damage(self, level, AD, AP):
        return self.row('Damage', star=level) * AP

    def missile_damage(self, level, AD, AP):
        return self.row('HeartsteelStan_APDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        cast = self.tick

        def spotlight():
            others = self.nearby(target, self.row('HexRadius'))
            split = 1 / (len(others) + 1)
            self.trace('area', at=target, hit=[target] + others)
            for d in others:
                self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.split_damage(level, AD, AP) * split, 'magical')
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda level, AD, AP: self.split_damage(level, AD, AP) * split + self.target_damage(level, AD, AP), 'magical')
        self.schedule_tick(cast + ticks_up(self.damage_at), spotlight)
        if getattr(self, 'heartsteel_bias', False):
            for n in range(int(self.row('HeartsteelStan_NumMissiles'))):

                def fire():
                    flight = projectile_ticks(self.missile_speed, self.target_hexes(target))
                    self.fly(self.tick, flight, target, lambda: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.missile_damage, 'magical'), name='blast')
                self.schedule_tick(cast + ticks_up(self.missiles_at + n * self.TIME_BETWEEN_MISSILES), fire)

class Yasuo(BuildChampion):
    KEY = 'DA_Yasuo19'
    AREA = True
    BASE, ULT = ('CD_Yasuo19_BaseSpell_NoDash', 'CD_Yasuo19_UltKnockup')

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.stab_at = self.chrono_event(self.BASE, 'Damage')
        self.knockup_hits = [self.chrono_event(self.ULT, e) for e in ('Damage1', 'Damage2')]
        self.slam_at = self.chrono_event(self.ULT, 'Slam')
        self.locks = {name: self._locks(name) for name in (self.BASE, self.ULT)}
        self.timing.cast_lock, self.timing.mana_lock = self.locks[self.BASE]
        self.timing.source['cast_lock'] = ''
        self.casts_to_ult = int(self.row('NumCastsToUlt'))
        self.stacks = 0
        self.notes = 'Assumes his target stands next to him: no dash, no whirlwind.'

    def _locks(self, chrono):
        unlock = ticks_up(self.chrono_event(chrono, 'Unlock')) / TPS
        return (unlock + 1 / TPS, unlock)

    def stab_damage(self, level, AD, AP):
        return self.row('SlashDamageAD', star=level) * AD

    def knockup_damage(self, level, AD, AP):
        return 0.5 * self.row('UltDamageAD', star=level) * AD

    def slam_damage(self, level, AD, AP):
        return self.row('UltDamageAOEAD', star=level) * AD + self.row('UltDamageAOEAP', star=level) * AP

    def stab_line(self, target):
        dq, dr = (target.hex[0] - self.hex[0], target.hex[1] - self.hex[1])
        spots = [(self.hex[0] + k * dq, self.hex[1] + k * dr) for k in range(1, int(self.row('SlashHexLength')) + 1)]
        return [d for h in spots for d in layout.in_play(self.opponents) if d.hex == h]

    def _on_hit_spell(self, enemies, scaling):
        items, now = (self.items, self.tick / TPS)
        dmg = scaling(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('physical', UNIT, ON_HIT, IS_ATTACK, ON_SPELL)
        for enemy in enemies:
            self.emit(ONHIT_PRE, CombatEvent(self, enemy, dtype='physical', tags=tags, time=now), items)
            self.doDamage(enemy, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
            self.emit(ONHIT_AFTER, CombatEvent(self, enemy, tags=tags, time=now), items)

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        self.stacks += 1
        ult = self.stacks % self.casts_to_ult == 0
        self.timing.cast_lock, self.timing.mana_lock = self.locks[self.ULT if ult else self.BASE]
        if not ult:

            def stab():
                hit = self.stab_line(target)
                self.trace('area', at=target, hit=hit)
                self._on_hit_spell(hit, self.stab_damage)
            self.schedule_tick(self.tick + ticks_up(self.stab_at), stab)
            return
        self.stacks = 0

        def knockup():
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.knockup_damage, 'physical')

        def slam():
            self.simulateLaunch(self.items)
            hit = [target] + self.nearby(target, self.row('AOEHexRadius'))
            self.trace('area', at=target, hit=hit)
            self._on_hit_spell(hit, self.slam_damage)
        for at in self.knockup_hits:
            self.schedule_tick(self.tick + ticks_up(at), knockup)
        self.schedule_tick(self.tick + ticks_up(self.slam_at), slam)

class Vayne(BuildChampion):
    KEY = 'DA_Vayne19'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    HIT_EMPOWERED = 'empowered_left'
    ATTACK = 'CD_Vayne19_Attack'
    BOLT, BOUNCE = ('CD_Vayne19_EmpoweredMis', 'CD_Vayne19_EmpoweredMisTrickshot')
    MOVE, UNLOCK = ('CD_Vayne19_TumbleMove', 'CD_Vayne19_TumbleUnlock')
    NORMAL, ULT_TUMBLE, ULT = (1, 2, 3)
    ULT_RATE_THRESHOLD = 0.72

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, ch = (self.timing, self.chrono(self.ATTACK))
        seq = next((v for v in self.data.timing['attack_variants'] if v['group'] == 'SequentialAttack'))
        tumble_launch, ult_launch = sorted((s for e, s in ch['events'] if e == 'CustomLaunchAttack1'))
        t.variants = [{'selector': self.NORMAL, 'min_as': None, 'launch': seq['launch'], 'length': seq['length'], 'rate_threshold': None}, {'selector': self.ULT_TUMBLE, 'min_as': None, 'launch': tumble_launch, 'length': ch['length'], 'rate_threshold': None}, {'selector': self.ULT, 'min_as': None, 'launch': ult_launch, 'length': ch['anim_end'], 'rate_threshold': self.ULT_RATE_THRESHOLD}]
        t.animations = 1
        t.launch, t.attack_len = (seq['launch'], seq['length'])
        t.source['variants'] = ''
        t.lock_scales_with_as = False
        t.source['lock_scales_with_as'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        t.source['cast_lock'] = ''
        self.move_at = self.chrono_event(self.MOVE, 'MovementComplete')
        self.unlock_at = self.chrono_event(self.UNLOCK, 'Unlock')
        self.empowered_left = 0
        self._planned = self.NORMAL
        self._this_empowered = False

    def bolt_damage(self, level, AD, AP):
        return self.row('DamageAD', star=level) * AD

    def cast_speed(self):
        return min(max(self.aspd.stat / self.base_aspd, 1.0), 2.0)

    def _next_animation(self):
        if self.empowered_left <= 0:
            self._planned = self.NORMAL
        elif self.empowered_left == self.row('NumAttacks'):
            self._planned = self.ULT_TUMBLE
        else:
            self._planned = self.ULT
        return (self._planned, self.aspd.stat)

    def performAbility(self, opponents, items, time):
        lock = ticks_up(self.move_at) + ticks_up(self.unlock_at / self.cast_speed()) + 1
        self.timing.cast_lock = lock / TPS
        self.empowered_left = int(self.row('NumAttacks'))

    def onLaunch(self, opponents, items):
        self._this_empowered = self._planned != self.NORMAL
        if self._this_empowered:
            self.empowered_left -= 1
            if self.empowered_left == 0:
                self.mana_locked_until = self.tick + 1

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_empowered:
            return super().fire_attack(opponents, items, moment, paid)
        target = opponents[0]
        self.fly(self.tick, self.chrono_projectile_ticks(self.BOLT, 'Bolt', self.target_hexes(target)), target, lambda: self._bolt_lands(target, [target], 0), name='bolt')

    def _bolt_lands(self, target, hit, k):
        items, now = (self.items, self.tick / TPS)
        eff = self.trait_value('DA_Trickshot19', 'RichochetDamage') ** k if k else 1.0
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        crit = self.crit.stat if self.canSpellCrit else 0
        crit_mult = self.critDamage() if self.canSpellCrit else 1
        tags = damage_tags('physical', UNIT, ON_HIT, ON_SPELL, *((IS_ATTACK,) if k == 0 else ()))
        phys = self.bolt_damage(self.level, self.bonus_ad.stat, self.ap.stat) * eff
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now, effectiveness=eff), items)
        self.doDamage(target, items, crit, phys * crit_mult * amp, phys * amp, 'physical', now, tags=tags)
        true = target.hp.stat * self.row('PercentMaxHealthDamage') * eff
        self.doDamage(target, items, crit, true * crit_mult * amp, true * amp, 'true', now, tags=damage_tags('true', UNIT, ON_SPELL))
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), items)
        if self.trait_tier('DA_Trickshot19') and k < self.trait_value('DA_Trickshot19', 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            self.fly(self.tick, self.chrono_projectile_ticks(self.BOUNCE, 'Bolt', hexes), nxt, lambda: self._bolt_lands(nxt, hit + [nxt], k + 1), source=target, name='ricochet')

class Aphelios(BuildChampion):
    KEY = 'DA_Aphelios19'
    AREA = True
    TARGETS_DEFAULT, TARGETS_MIN = (3, 3)
    CAST, COUCH = ('CD_Aphelios19_CastAnim', 'CD_Aphelios19_CastSustained')
    MAIN, BOLT = ('CD_Aphelios19_CastMainProjectile', 'CD_Aphelios19_CastAOEProjectile')
    CHAKRAM_RING_FRACTION = 0.65
    CHAKRAM_LEG = (0.03, 0.4)
    CHAKRAM_TIMES = (0.05, 0.085, 0.1, 0.13, 0.16, 0.2, 0.25, 0.3, 0.375, 0.45, 0.5)
    BOLT_TRAVEL = 540.0
    REFIRE = 0.2
    BOARD_HEXES = 56

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t = self.timing
        ch = self.chrono(self.data.timing['attack_chrono'])
        t.launch = max((s for e, s in ch['events'] if e == 'LaunchAttack'))
        t.source['launch'] = ''
        self.blasts_at = self.chrono_event(self.CAST, 'FireBlasts')
        self.unlock_at = self.chrono_event(self.CAST, 'Unlock')
        self.couch_at = self.chrono_event(self.COUCH, 'LaunchAttack')
        t.cast_lock = (ticks_up(self.unlock_at) + 1) / TPS
        t.mana_lock = 10 ** 6
        t.source['cast_lock'] = ''
        t.source['mana_lock'] = ''
        if self.row('PostCaseASPerEnemyHit'):
            raise BuildDataError(f'{self.KEY}: PostCaseASPerEnemyHit is not 0 in build {self.build.version}: its per-enemy AS stacks are not simulated')
        self.chakrams = None
        self.attacks_since = 0
        self.max_buff = False

    def chakram_damage(self, level, AD, AP):
        return self.row('HeartsteelStan_ADDamage', star=level) * AD

    def primary_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def secondary_damage(self, level, AD, AP):
        return self.row('PercentSecondaryDamage', star=level) * self.primary_damage(level, AD, AP)

    def chakram_flight(self):
        lo, hi = self.CHAKRAM_LEG
        leg = min(max(1 / self.aspd.stat * (1 - self.CHAKRAM_RING_FRACTION) / 2, lo), hi)
        tier = max([i for i, s in enumerate(self.CHAKRAM_TIMES) if s <= leg], default=0)
        return ticks_up(self.CHAKRAM_TIMES[tier])

    def onLaunch(self, opponents, items):
        if self.chakrams is None:
            bias = bool(getattr(self, 'heartsteel_bias', False))
            self.chakrams = int(self.row('HeartsteelStan_CombatStartChakrams')) if bias else 0
        self.attacks_since += 1
        if self.attacks_since >= self.row('HeartsteelStan_NumAttacksForChakram'):
            self.attacks_since = 0
            self.chakrams = min(self.chakrams + 1, int(self.row('HeartsteelStan_MaxChakrams')))
        if not opponents or not self.chakrams:
            return
        target, flight = (opponents[0], self.chakram_flight())
        for _ in range(self.chakrams):
            self.fly(self.tick, flight, target, lambda: self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.chakram_damage, 'physical'), name='chakram')

    def performAttack(self, opponents, items, time, multiplier=None, generateMana=True):
        super().performAttack(opponents, items, time, multiplier, generateMana)
        if not self.max_buff and self.chakrams is not None and (self.chakrams >= self.row('HeartsteelStan_MaxChakrams')):
            self.max_buff = True
            self.attribute('AttackDamage').modify('+', self.row('MaxChakramsExtraAD'), key='aphelios_max_chakrams')

    def spell_targets(self):
        n = int(self.row('NumEnemies'))
        near = self.nearest(n)
        return [near[i % len(near)] for i in range(n)] if near else []

    def bolt_victims(self, primary):
        px, py = layout.world(primary.hex)
        return [d for d in layout.in_play(self.opponents) if d is not primary and math.hypot(layout.world(d.hex)[0] - px, layout.world(d.hex)[1] - py) <= self.BOLT_TRAVEL + 1e-06]

    def _explode(self, primary):
        self.multiTargetSpell([primary], self.items, self.tick / TPS, 1, self.primary_damage, 'physical')
        for enemy in self.bolt_victims(primary):
            self.fly(self.tick, self.chrono_projectile_ticks(self.BOLT, 'AOEMis', layout.distance(primary, enemy)), enemy, lambda e=enemy: self.multiTargetSpell([e], self.items, self.tick / TPS, 1, self.secondary_damage, 'physical'), source=primary, name='bolt')

    def _blasts(self, targets):
        for p in targets:
            self.fly(self.tick, self.chrono_projectile_ticks(self.MAIN, 'SpellMis', self.target_hexes(p)), p, lambda p=p: self._explode(p), name='bolt')

    def _unlock(self):
        last = self.tick + ticks_up(self.row('PostCaseASDuration'))
        self.aspd.modify('MultiplyAdditive', 1 + self.row('PostCaseAS'), key='aphelios_cast_as')
        self.mana_locked_until = last + 1
        self.schedule_tick(last + 1, lambda: self.aspd.remove('aphelios_cast_as'))

    def performAbility(self, opponents, items, time):
        if self.level >= 3:
            self.timing.cast_lock = self.timing.mana_lock = 10 ** 6
            self.schedule_tick(self.tick + ticks_up(self.couch_at), self._couch_shot)
            return
        targets = self.spell_targets()
        self.schedule_tick(self.tick + ticks_up(self.blasts_at), lambda: self._blasts(targets))
        self.schedule_tick(self.tick + ticks_up(self.unlock_at), self._unlock)

    def _couch_shot(self):
        enemies = layout.in_play(self.opponents)
        choices = self.BOARD_HEXES - 1
        now = self.tick / TPS
        reach = [h for h in ((q, r) for q in range(-3, 4) for r in range(-3, 4)) if h != (0, 0) and math.hypot(*layout.world(h)) <= self.BOLT_TRAVEL + 1e-06]
        for e in enemies:
            near = sum((1 for dq, dr in reach if (e.hex[0] + dq, e.hex[1] + dr) != self.hex))
            self.multiTargetSpell([e], self.items, now, 1, lambda lv, AD, AP: self.primary_damage(lv, AD, AP) / choices, 'physical')
            self.multiTargetSpell([e], self.items, now, 1, lambda lv, AD, AP, n=near: self.secondary_damage(lv, AD, AP) * n / choices, 'physical')
        self.schedule_tick(self.tick + ticks_up(self.REFIRE), self._couch_shot)

class Aurora(BuildChampion):
    KEY = 'DA_Aurora19'
    AREA = True
    TARGETS_DEFAULT = 4
    CAST = 'CD_Aurora19_CastAnim'
    LENGTH, WIDTH = (2600, 440)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.mark_at = self.chrono_event(self.CAST, 'Mark')
        self.damage_at = self.chrono_event(self.CAST, 'Damage')
        unlock = ticks_up(self.chrono_event(self.CAST, 'Unlock')) / TPS
        self.timing.cast_lock, self.timing.mana_lock = (unlock + 1 / TPS, unlock)
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''
        self.marks = None

    def primary_damage(self, level, AD, AP):
        return self.row('PrimaryDamageAP', star=level) * AP

    def aoe_damage(self, level, AD, AP):
        return self.row('AOEDamageAP', star=level) * AP

    def blast_targets(self, target):
        in_line = [d for d, _ in self.line(target, self.LENGTH, self.WIDTH)] or [target]
        order = sorted(in_line, key=self.opponents.index)
        return (order[:2], order[2:])

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def mark():
            self.marks = self.blast_targets(target)

        def blast():
            primaries, rest = self.marks
            now = self.tick / TPS
            self.trace('beam', at=primaries[0], hit=primaries + rest)
            self.multiTargetSpell(primaries, items, now, len(primaries), self.primary_damage, 'magical')
            self.multiTargetSpell(rest, items, now, len(rest), self.aoe_damage, 'magical')
        self.schedule_tick(self.tick + ticks_up(self.mark_at), mark)
        self.schedule_tick(self.tick + ticks_up(self.damage_at), blast)

class Graves(BuildChampion):
    KEY = 'DA_Graves19'
    AREA = True
    HIT_EMPOWERED = 'empowered_left'
    ATTACK, CONE, DASH = ('CD_Graves19_Attack', 'CD_Graves19_ConeProjectile', 'CD_Graves19_Dash')
    NORMAL, EMPOWERED = (1, 2)
    RANGE_UNITS, RANGE_EXTRA, RANGE_MAX = (214.5, 200.0, 2300.0)
    PROJECTILE_WIDTH = 250.0
    DASH_SPEED = 1800.0

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, ch = (self.timing, self.chrono(self.ATTACK))
        launch = self.chrono_event(self.ATTACK, 'LaunchAttack')
        custom = self.chrono_event(self.ATTACK, 'CustomLaunchAttack1')
        t.variants = [{'selector': self.NORMAL, 'min_as': None, 'launch': launch, 'length': ch['anim_end']}, {'selector': self.EMPOWERED, 'min_as': None, 'launch': custom, 'length': ch['anim_end']}]
        t.animations = 1
        t.source['variants'] = ''
        self.on_attack_at = self.chrono_event(self.ATTACK, 'CustomEventOnAttack1')
        self.instant_lock = t.cast_lock
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        t.source['cast_lock'] = ''
        if self.row('NumMissiles') < 2:
            raise BuildDataError(f'{self.KEY}: NumMissiles {self.row('NumMissiles')} in build {self.build.version}: the cone needs 2 or more bullets')
        self.empowered_left = 0
        self._planned = self.NORMAL
        self._this_empowered = False

    def bullet_damage(self, level, AD, AP):
        return self.row('ADDamage', star=level) * AD + self.row('APDamage', star=level) * AP

    def _total_range(self):
        return min(self.attack_range * self.RANGE_UNITS + self.RANGE_EXTRA, self.RANGE_MAX)

    def _bullet_paths(self, origin, target_pt):
        dx, dy = (target_pt[0] - origin[0], target_pt[1] - origin[1])
        norm = math.hypot(dx, dy) or 1.0
        ux, uy = (dx / norm, dy / norm)
        px, py = (uy, -ux)
        n, width, reach = (int(self.row('NumMissiles')), self.row('ConeWidth'), self._total_range())
        paths = []
        for i in range(n):
            off = (i / (n - 1) - 0.5) * width
            ex, ey = (ux * reach + px * off, uy * reach + py * off)
            length = math.hypot(ex, ey)
            paths.append(((ex / length, ey / length), length))
        return paths

    def _in_path(self, origin, path, dummies):
        (ux, uy), length = path
        out = []
        for d in dummies:
            x, y = layout.world(d.hex)
            x, y = (x - origin[0], y - origin[1])
            along, off = (x * ux + y * uy, abs(x * uy - y * ux))
            if -1e-09 <= along <= length + 1e-09 and off <= self.PROJECTILE_WIDTH / 2 + 1e-09:
                out.append((d, along))
        return sorted(out, key=lambda h: h[1])

    def _first_hit(self, origin, path, dummies):
        hits = self._in_path(origin, path, dummies)
        return hits[0] if hits else None

    def _bullets_hitting(self, hex_, target, dummies):
        origin = layout.world(hex_)
        rects = [self._in_path(origin, p, dummies) for p in self._bullet_paths(origin, layout.world(target.hex))]
        if not any((d is target for r in rects for d, _ in r)):
            return 0
        return sum((1 for r in rects if r))

    def dash_hex(self, target, dummies):
        reach = int(self.attack_range)
        taken = {d.hex for d in dummies}
        tq, tr = target.hex
        cands = [(tq + dq, tr + dr) for dq in range(-reach, reach + 1) for dr in range(-reach, reach + 1) if layout.hex_distance((tq + dq, tr + dr), target.hex) <= reach]
        cands = [h for h in cands if h not in taken]
        me = layout.world(self.hex)

        def dist(h):
            x, y = layout.world(h)
            return math.hypot(x - me[0], y - me[1])
        cands.sort(key=dist)
        cands.sort(key=lambda h: -self._bullets_hitting(h, target, dummies))
        return cands[0] if cands else self.hex

    def dash_ticks(self, frm, to):
        (x0, y0), (x1, y1) = (layout.world(frm), layout.world(to))
        return ticks_up(math.hypot(x1 - x0, y1 - y0) / self.DASH_SPEED)

    def _next_animation(self):
        self._planned = self.EMPOWERED if self.empowered_left > 0 else self.NORMAL
        return (self._planned, self.aspd.stat)

    def performAbility(self, opponents, items, time):
        dummies = layout.in_play(opponents)
        lock = self.instant_lock
        if opponents and self.hex is not None and (opponents[0].hex is not None):
            to = self.dash_hex(opponents[0], dummies)
            if to != self.hex:
                moved = layout.hex_distance(self.hex, to)
                arrive = self.dash_ticks(self.hex, to)
                self.hex = to
                lock = (arrive + 1) / TPS
                self.trace('dash', ticks=arrive, hexes=moved)
        self.timing.cast_lock = lock
        self.aspd.modify('MultiplyAdditive', 1 + self.row('AttackSpeed'), key='graves_empowered')
        self.empowered_left = int(self.row('NumAttacks'))

    def onLaunch(self, opponents, items):
        self._this_empowered = self._planned == self.EMPOWERED
        if self._this_empowered:
            self.empowered_left -= 1
            if self.empowered_left == 0:
                ev = self.timing._stretched(self.on_attack_at, self.timing.attack_len, self.period_ticks(), self.timing.rate_threshold)
                self.schedule_tick(self.attack_start_tick + ticks_up(ev), self._empower_ends)

    def _empower_ends(self):
        self.aspd.remove('graves_empowered')
        self.mana_locked_until = self.tick

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_empowered:
            return super().fire_attack(opponents, items, moment, paid)
        dummies = layout.in_play(opponents)
        origin = layout.world(self.hex)
        hits = [self._first_hit(origin, p, dummies) for p in self._bullet_paths(origin, layout.world(opponents[0].hex))]
        landed = [(self.chrono_projectile_ticks(self.CONE, 'SpellMis', h[1] / HEX_UNITS), i, h[0]) for i, h in enumerate(hits) if h]
        first = min(landed)[1] if landed else None
        for flight, i, d in landed:
            self.fly(self.tick, flight, d, lambda d=d, f=i == first: self._bullet_lands(d, f), name='bullet')

    def _bullet_lands(self, target, first):
        items, now = (self.items, self.tick / TPS)
        dmg = self.bullet_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        eff = self.row('OnHitEffectivenessPerBullet')
        tags = damage_tags('physical', UNIT, ON_HIT, ON_SPELL, *((IS_ATTACK,) if first else ()))
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='physical', tags=tags, time=now, effectiveness=eff), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'physical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), items)

class Jax(BuildChampion):
    KEY = 'DA_Jax19'
    AREA = True
    TARGETS_SHAPE, TARGETS_DEFAULT, TARGETS_MAX = ('spokes', 3, 5)
    CAST = 'CD_Jax19_SlamOnTarget'
    EDM = 'DA_EDM19'
    LASER_DISTANCE, LASER_WIDTH = (2200.0, 220.0)
    BACKUP_DISTANCE = 400.0

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.deal_damage_at = self.chrono_event(self.CAST, 'DealDamage')
        self.unlock_at = self.chrono_event(self.CAST, 'Unlock')

    def slam_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def beam_damage(self, level, AD, AP):
        return self.row('EDM_APDamage', star=level) * AP

    def edm_upgrade(self):
        return self.has_trait(self.EDM) and self.trait_tier(self.EDM) > 0

    def beam_hits(self, target):
        dummies = layout.in_play(self.opponents)
        sx, sy = layout.world(target.hex)
        n = int(self.row('EDM_NumBeams'))

        def dist(d):
            x, y = layout.world(d.hex)
            return math.hypot(x - sx, y - sy)
        others = sorted((d for d in dummies if d is not target), key=dist)[:n]
        if others:
            aims = [layout.world(others[i % len(others)].hex) for i in range(n)]
        else:
            jx, jy = layout.world(self.hex)
            face = math.atan2(sy - jy, sx - jx)
            aims = [(jx + self.BACKUP_DISTANCE * math.cos(face + math.radians(30 * i - 60)), jy + self.BACKUP_DISTANCE * math.sin(face + math.radians(30 * i - 60))) for i in range(1, n + 1)]
        hits = []
        for ax, ay in aims:
            length = math.hypot(ax - sx, ay - sy) or 1
            ux, uy = ((ax - sx) / length, (ay - sy) / length)
            inside = []
            for d in dummies:
                x, y = layout.world(d.hex)
                a, off = ((x - sx) * ux + (y - sy) * uy, abs((x - sx) * uy - (y - sy) * ux))
                if -1e-09 <= a <= self.LASER_DISTANCE + 1e-09 and off <= self.LASER_WIDTH / 2 + 1e-09:
                    inside.append(d)
            hits.append([(d, i) for i, d in enumerate(sorted(inside, key=dist))])
        return hits

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def beam(hits, now):
            falloff = 1 - self.row('EDM_DamageReductionPerEnemyHit')
            self.trace('beam', at=target, hit=[d for d, _ in hits if d is not target])
            for d, i in hits:
                self.multiTargetSpell([d], self.items, now, 1, lambda level, AD, AP, f=falloff ** i: self.beam_damage(level, AD, AP) * f, 'magical')

        def slam():
            now = self.tick / TPS
            self.multiTargetSpell([target], self.items, now, 1, self.slam_damage, 'magical')
            self.simulateLaunch(self.items)
            if self.edm_upgrade():
                for hits in self.beam_hits(target):
                    beam(hits, now)

        def buff():
            self.aspd.modify('MultiplyAdditive', 1 + self.row('ASonCast'))
        self.schedule_tick(self.tick + ticks_up(self.deal_damage_at), slam)
        self.schedule_tick(self.tick + ticks_up(self.unlock_at), buff)

class Vi(BuildChampion):
    KEY = 'DA_Vi19'
    AREA = True
    TARGETS_DEFAULT = 4
    INTRO, OUTRO = ('CD_Vi19_SpellIntro', 'CD_Vi19_SpellOutro')
    STRIKES = ('CD_Vi19_Spell_LeftGroundStrike', 'CD_Vi19_Spell_RightGroundStrike')
    SLAM_SPEED_MULT = 1.5
    AOE_HEXES = 2
    EDM = 'DA_EDM19'
    ATTACKS = (('LaunchAttack', 2), ('LaunchAttack', 1), ('LaunchAttack', 0))

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, ch = (self.timing, self.chrono(self.data.timing['attack_chrono']))
        launches = sorted((s for e, s in ch['events'] if e == 'LaunchAttack'))
        t.variants = [{'selector': i + 1, 'min_as': None, 'launch': launches[k], 'length': t.attack_len, 'rate_threshold': None} for i, (_, k) in enumerate(self.ATTACKS)]
        t.animations = len(self.ATTACKS)
        t.source['variants'] = ''
        self.start_slamming = ticks_up(self.chrono_event(self.INTRO, 'StartSlamming'))
        steps = {ticks_up(self.chrono(c)['length'] / self.SLAM_SPEED_MULT) for c in self.STRIKES}
        if len(steps) != 1:
            raise BuildDataError(f'{self.KEY}: the ground strikes differ in length ({sorted(steps)}) in build {self.build.version}')
        self.strike_ticks = steps.pop()
        self.outro_ticks = ticks_up(self.chrono(self.OUTRO)['length'])
        self.sequence_start = 0
        self._set_locks()

    def _next_animation(self):
        return ((self.launches - self.sequence_start) % self.timing.animations + 1, self.aspd.stat)

    def slam_damage(self, level, AD, AP):
        return self.row('ADDamageOnTarget', star=level) * AD

    def splash_damage(self, level, AD, AP):
        return self.row('ADDamageOnOtherUnits', star=level) * AD

    def slams(self):
        extra = self.row('EDMExtraSlams') if self.trait_tier(self.EDM) > 0 else 0
        return int(self.row('BoardSlamsTotal') + extra)

    def _set_locks(self):
        lock = self.start_slamming + self.slams() * self.strike_ticks + self.outro_ticks
        self.timing.cast_lock, self.timing.mana_lock = ((lock + 1) / TPS, lock / TPS)
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''

    def cast_time(self):
        self._set_locks()
        return self.timing.cast_lock

    def performAbility(self, opponents, items, time):
        target, n = (opponents[0], self.slams())
        self._set_locks()
        self.sequence_start = self.launches

        def slam(k):
            now = self.tick / TPS
            self.multiTargetSpell([target], self.items, now, 1, self.slam_damage, 'physical')
            others = self.nearby(target, self.AOE_HEXES)
            if others:
                self.trace('area', at=target, hit=others)
                self.multiTargetSpell(others, self.items, now, len(others), self.splash_damage, 'physical')
            if k % int(self.row('NumStrikesForSimulatedAuto')) == 0:
                self.simulateLaunch(self.items)
        for k in range(1, n + 1):
            self.schedule_tick(self.tick + self.start_slamming + k * self.strike_ticks, lambda k=k: slam(k))

class TwistedFate(BuildChampion):
    KEY = 'DA_TwistedFate19'
    SPELL = 'GA_TwistedFate19_Spell'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 3
    CARD = 'CD_TwistedFate19_CardProjectile'
    THROWS = 5
    CARDS = 3
    TRICKSHOT = 'DA_Trickshot19'
    HIT_EMPOWERED = 'throws_left'

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.timing.mana_lock = 10 ** 6
        self.timing.source['mana_lock'] = ''
        self.throws_left = 0
        self._this_card = False

    def primary_damage(self, level, AD, AP):
        return self.row('PrimaryTargetDamage', star=level) * AP

    def secondary_damage(self, level, AD, AP):
        return self.row('APDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        self.aspd.modify('MultiplyAdditive', 1 + self.row('AttackSpeed'), key='tf_cards')
        self.throws_left = self.THROWS

    def onLaunch(self, opponents, items):
        self._this_card = self.throws_left > 0
        if self._this_card:
            self.throws_left -= 1
            if self.throws_left == 0:
                self.schedule_tick(self.tick + 1, self._cards_done)

    def _cards_done(self):
        self.aspd.remove('tf_cards')
        self.mana_locked_until = self.tick

    def card_targets(self, target):
        others = self.nearest(self.CARDS - 1, exclude=(target,))
        picks = [target] + others
        return [picks[i % len(picks)] for i in range(self.CARDS)]

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_card:
            return super().fire_attack(opponents, items, moment, paid)
        for i, d in enumerate(self.card_targets(opponents[0])):
            flight = self.chrono_projectile_ticks(self.CARD, 'Card', self.target_hexes(d))
            self.fly(self.tick, flight, d, lambda d=d, p=i == 0: self._card_lands(d, p, [d], 0), name='card')

    def _card_lands(self, target, primary, hit, k):
        r = self.trait_value(self.TRICKSHOT, 'RichochetDamage') ** k if k else 1
        eff = r * (1 if primary else self.row('SecondaryOnHitEffectiveness'))
        dmg = (self.primary_damage if primary else self.secondary_damage)(self.level, self.bonus_ad.stat, self.ap.stat) * r
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        now = self.tick / TPS
        tags = damage_tags('magical', UNIT, ON_HIT, ON_SPELL, *((IS_ATTACK,) if primary and (not k) else ()))
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='magical', tags=tags, time=now, effectiveness=eff), self.items)
        self.doDamage(target, self.items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'magical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now, effectiveness=eff), self.items)
        if k < self.trait_value(self.TRICKSHOT, 'NumRichochets'):
            nxt, hexes = self.ricochet(target, hit)
            step = self.chrono_projectile_ticks(self.CARD, 'Card', hexes)
            self.fly(self.tick, step, nxt, lambda: self._card_lands(nxt, primary, hit + [nxt], k + 1), source=target, name='ricochet')

class MissFortune(BuildChampion):
    KEY = 'DA_MissFortune19'
    SPELL = 'GA_MissFortune19_Spell'
    AREA = True
    CAST = 'CD_MissFortune19_CastAnim'
    PINBALL = 'CD_MissFortune19_PinballProjectile'
    HIT_SPACING = 26

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.launch_at = self.chrono_event(self.CAST, 'LaunchProjectile')

    def pinball_damage(self, level, AD, AP):
        return self.row('DamageAmountPhysical', star=level) * AD + self.row('DamageAmountMagic', star=level) * AP

    def multipliers(self):
        out, m = ([], 1.0)
        for _ in range(int(self.row('ProjectileHitNumBeforeExpire'))):
            out.append(m)
            m = max(m * (1 - self.row('DamageReductionPerHit')), self.row('MinimumDamagePercent'))
        return out

    def pinball_path(self, target):
        dummies = [target] + [d for d in layout.in_play(self.opponents) if d is not target]
        first = self.chrono_projectile_ticks(self.PINBALL, 'Pinball', self.target_hexes(target))
        return [(dummies[i % len(dummies)], first + i * self.HIT_SPACING, m) for i, m in enumerate(self.multipliers())]

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def pinball():
            self.simulateLaunch(self.items)
            for d, at, m in self.pinball_path(target):
                self.schedule_tick(self.tick + at, lambda d=d, m=m: self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP, m=m: self.pinball_damage(level, AD, AP) * m, 'physical'))
        self.schedule_tick(self.tick + ticks_up(self.launch_at), pinball)

class Zeri(BuildChampion):
    KEY = 'DA_Zeri19'
    AREA = True
    TARGETS_SHAPE, TARGETS_DEFAULT, TARGETS_MIN, TARGETS_MAX = ('star', 8, 7, 9)
    CAST = 'CD_Zeri19_CastAnim_new'
    BAT = 'CD_Zeri19_UniqueTrait_Bat'
    POINTS_PER_LASER, LINE_WIDTH, START_OFFSET = (7, 250.0, 2)
    LASER_INTERVAL = 0.05

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.boom_at = self.chrono_event(self.CAST, 'Boom')
        self.goth_hit = set()

    def laser_damage(self, level, AD, AP):
        return self.row('LaserDamageAD', star=level) * AD + self.row('LaserDamageAP', star=level) * AP

    def laser_lines(self, target):
        dummies = layout.in_play(self.opponents)
        n = int(self.row('NumLasers'))
        points = n * self.POINTS_PER_LASER
        tx, ty = layout.world(target.hex)
        zx, zy = layout.world(self.hex)
        start = math.atan2(zy - ty, zx - tx)
        step = 2 * math.pi / points
        lines = []
        for k in range(n):
            best = None
            for j in range(self.POINTS_PER_LASER):
                a = start + (self.START_OFFSET + k * self.POINTS_PER_LASER + j) * step
                ux, uy = (math.cos(a), math.sin(a))
                hit = []
                for d in dummies:
                    x, y = layout.world(d.hex)
                    if abs((x - tx) * uy - (y - ty) * ux) <= self.LINE_WIDTH / 2 + 1e-09:
                        hit.append(d)
                if best is None or len(hit) > len(best):
                    best = hit
            lines.append(best)
        return lines

    def performAbility(self, opponents, items, time):
        target = opponents[0]
        every = int(self.row('SimulateAutoEveryXLasers'))

        def laser(k, hit):
            pierce = self.row('ArmorPen')
            for d in hit:
                self.multiTargetSpell([d], self.items, self.tick / TPS, 1, self.laser_damage, 'physical', ability_armor_pierce=pierce)
            if k % every == 0:
                self.simulateLaunch(self.items)
        lines = self.laser_lines(target)
        for k, hit in enumerate(lines, 1):
            at = ticks_up(self.boom_at + (k - 1) * self.LASER_INTERVAL)
            self.schedule_tick(self.tick + at, lambda k=k, hit=hit: laser(k, hit))

    def doDamage(self, opponent, items, critChance, damageIfCrit, damage, dtype, time, tags=frozenset(), ability_armor_pierce=0, ability_mr_pierce=0):
        super().doDamage(opponent, items, critChance, damageIfCrit, damage, dtype, time, tags, ability_armor_pierce, ability_mr_pierce)
        if id(opponent) not in self.goth_hit:
            self.goth_hit.add(id(opponent))
            flight = self.chrono_projectile_ticks(self.BAT, 'Bat', layout.distance(self, opponent))
            self.schedule_tick(self.tick + flight, self._bat_arrives)

    def _bat_arrives(self):
        self.bonus_ad.modify('+', self.row('UniqueTraitADSteal'))

class Sona(BuildChampion):
    KEY = 'DA_Sona19'
    SPELL = 'GA_Sona19_Spell'
    MODE = 'No band'
    AREA = True
    TARGETS_DEFAULT = TARGETS_MIN = TARGETS_MAX = 8
    HP_NOT_IN_BUILD = True
    HIT_ITEMS_EXTRA = ('GuinsoosRageblade',)
    HIT_SECONDS_STEP = 1
    CAST_REPORT = 2
    PORTRAIT = 'Sona'
    PULSE, CAST = ('CD_Sona19_PassivePulse', 'CD_Sona19_Spell')
    MISSILE_FLIGHT = 0.7495
    WAVE_SPAWN, WAVE_SPEED = (1.3026, 2000.0)

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.damage_pulse_at = self.chrono_event(self.PULSE, 'DamagePulse')
        self.split_at = self.chrono_event(self.CAST, 'CalculateWaveSplit')
        self.unlock_at = self.chrono_event(self.CAST, 'Unlock')
        self.cadence = ticks(self.row('PassiveCadence'))
        k = self.row('StatConversionMult')
        self.ap.modify('+', AttributeBased(self.bonus_ad, k, pre=-1.0), channel=1, key='sona_ad')
        self.ap.modify('+', AttributeBased(self.aspd, k, pre=-self.base_aspd), channel=2, key='sona_as')
        self.pulse_run = 0
        self.pulses = 0
        self.cast_report = []

    def _form_stats(self):
        pass

    def _attack_phase(self, opponents, items, time):
        return

    def prepare_timing(self):
        super().prepare_timing()
        self._form_stats()
        self._start_pulses(self.tick)

    def _start_pulses(self, at):
        self.pulse_run += 1
        run = self.pulse_run
        self.schedule_tick(at + 1, lambda: self._pulse(run))

        def timer(t):
            if self.pulse_run == run:
                self._pulse(run)
                self.schedule_tick(t + self.cadence, lambda: timer(t + self.cadence))
        self.schedule_tick(at + self.cadence, lambda: timer(at + self.cadence))

    def _pulse(self, run):
        if self.pulse_run != run:
            return
        self.pulses += 1
        self.emit(LAUNCH, CombatEvent(self, time=self.tick / TPS), self.items)
        self.schedule_tick(self.tick + ticks_up(self.damage_pulse_at), self._damage_pulse)

    def pulse_mana(self):
        return self.row('ManaPerPassiveTick') + self.manaPerAttack.stat

    def _damage_pulse(self):
        self.addMana(self.pulse_mana())
        self.fire_attack(self.opponents, self.items, 'release', True)

    def pulse_targets(self):
        n = int(self.row('PassiveNumEnemies'))
        near = self.nearest(n)
        return [near[i % len(near)] for i in range(n)] if near else []

    def pulse_damage(self, level, AD, AP):
        return self.row('PassiveDamage', star=level) * AP

    def fire_attack(self, opponents, items, moment, paid):
        flight = ticks_up(self.MISSILE_FLIGHT)
        for d in self.pulse_targets():
            self.fly(self.tick, flight, d, lambda d=d: self._missile_lands(d), name='pulse')

    def _missile_lands(self, target):
        now = self.tick / TPS
        dmg = self.pulse_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('magical', UNIT, ON_HIT, ON_SPELL)
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='magical', tags=tags, time=now), self.items)
        self.doDamage(target, self.items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'magical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now), self.items)

    def wave_damage(self, level, AD, AP):
        return self.row('ActiveDamage', star=level) * AP

    def performAbility(self, opponents, items, time):
        self.pulse_run += 1
        self.simulateLaunch(items)
        start = self.tick
        sx, sy = layout.world(self.hex)
        report = {'t': start / TPS, 'dmg': 0.0}
        self.cast_report.append(report)

        def hit(d, share):
            dealt = self.dmgDealt
            self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda level, AD, AP: share, 'magical')
            report['dmg'] += self.dmgDealt - dealt

        def wave():
            enemies = layout.in_play(self.opponents)
            if not enemies:
                return
            share = self.wave_damage(self.level, self.bonus_ad.stat, self.ap.stat) / len(enemies)
            for d in enemies:
                x, y = layout.world(d.hex)
                at = ticks_up(self.WAVE_SPAWN + math.hypot(x - sx, y - sy) / self.WAVE_SPEED)
                self.schedule_tick(start + at, lambda d=d: hit(d, share))
        self.schedule_tick(start + ticks_up(self.split_at), wave)
        self.schedule_tick(start + ticks_up(self.unlock_at), lambda: self._start_pulses(self.tick))

class SonaKDA(Sona):
    KEY = 'DA_Sona19_KDA'
    MODE = 'K/DA'
    display_name = 'Sona (K/DA)'
    MANA_CUT = 'GE_Sona19_KDAManaGainReduction'

    def pulse_mana(self):
        if self.MANA_CUT in (self.data.d.get('effects') or []):
            return super().pulse_mana() - self.row('KDA_ManaPerPassiveTickReduction')
        return super().pulse_mana()

class SonaHeartsteel(Sona):
    KEY = 'DA_Sona19_Heartsteel'
    MODE = 'Heartsteel'
    display_name = 'Sona (Heartsteel)'

    def _form_stats(self):
        if getattr(self, 'heartsteel_bias', False):
            self.manaRegen.modify('+', self.row('HeartsteelManaRegen'))

class SonaPentakill(Sona):
    KEY = 'DA_Sona19_Pentakill'
    MODE = 'Pentakill'
    display_name = 'Sona (Pentakill)'

class SonaTrueDamage(Sona):
    KEY = 'DA_Sona19_TrueDamage'
    MODE = 'True Damage'
    display_name = 'Sona (True Damage)'

class SonaIonicSpark(Sona):
    KEY = 'DA_Sona19_IonicSpark'
    MODE = 'Ionic Spark'
    display_name = 'Sona (Ionic Spark)'

class Evelynn(BuildChampion):
    KEY = 'DA_Evelynn19'
    AREA = True
    TARGETS_MAX = 6
    CAST, DASH = ('CD_Evelynn19_Spell', 'CD_Evelynn19_CombatStartDash')
    CONE_ANGLE = 200
    CONE_BACKSET = 100
    FIRST_ATTACK_AFTER_ARRIVE = 2

    def __init__(self, level, build=None):
        super().__init__(level, build)
        self.damage_at = self.chrono_event(self.CAST, 'Damage')
        self.arrive = self.chrono_event(self.DASH, 'Arrive')
        self.mr_ignore = self.row('MRPercentIgnore')
        self.cone_length = self.row('SemiCircleHex') * HEX_UNITS

    def prepare_timing(self):
        super().prepare_timing()
        if self.attack_range <= 1:
            self.busy_until = ticks_up(self.arrive) + self.FIRST_ATTACK_AFTER_ARRIVE

    def primary_damage(self, level, AD, AP):
        return self.row('DamageTarget', star=level) * AP

    def secondary_damage(self, level, AD, AP):
        return self.row('DamageNonTarget', star=level) * AP

    def cone_hits(self, target):
        sx, sy = layout.world(self.hex)
        tx, ty = layout.world(target.hex)
        n = math.hypot(tx - sx, ty - sy) or 1
        ux, uy = ((tx - sx) / n, (ty - sy) / n)
        ax, ay = (tx - ux * self.CONE_BACKSET, ty - uy * self.CONE_BACKSET)
        half = math.radians(self.CONE_ANGLE / 2)
        hit = []
        for d in layout.in_play(self.opponents):
            if d is target:
                continue
            x, y = layout.world(d.hex)
            dx, dy = (x - ax, y - ay)
            dist = math.hypot(dx, dy)
            if dist <= self.cone_length + 1e-09 and (dist == 0 or math.acos(max(-1.0, min(1.0, (dx * ux + dy * uy) / dist))) <= half + 1e-09):
                hit.append(d)
        return hit

    def performAbility(self, opponents, items, time):
        target = opponents[0]

        def strike():
            others = self.cone_hits(target)
            self.trace('area', at=target, hit=[target] + others)
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.primary_damage, 'magical', ability_mr_pierce=self.mr_ignore)
            if others:
                self.multiTargetSpell(others, self.items, self.tick / TPS, len(others), self.secondary_damage, 'magical', ability_mr_pierce=self.mr_ignore)
        self.schedule_tick(self.tick + ticks_up(self.damage_at), strike)

class Mordekaiser(BuildChampion):
    KEY = 'DA_Mordekaiser19'
    AREA = True
    TARGETS_MAX = 4
    HIT_MODES = ('cast', 'slam')
    ATTACK, CAST, CLAW = ('CD_Mordekaiser19_Attack', 'CD_Mordekaiser19_Cast', 'CD_Mordekaiser19_Claw')
    STAR3, KNOCKUP = ('CD_Mordekaiser19_3StarSpell', 'CD_Mordekaiser19_3StarKnockup')
    NORMAL, EMPOWERED = (1, 2)
    CLAW_LENGTH, CLAW_WIDTH = (1600.0, 680.0)
    SLAM_HEXES = 2

    def __init__(self, level, build=None):
        super().__init__(level, build)
        t, ch = (self.timing, self.chrono(self.ATTACK))
        threshold = (ch.get('launch_thresholds') or {}).get('CustomLaunchAttack1')
        if threshold is None:
            raise BuildDataError(f'{self.KEY}: {self.ATTACK} has no CustomLaunchAttack1 threshold in build {self.build.version}')
        t.variants = [{'selector': self.NORMAL, 'min_as': None, 'launch': t.launch, 'length': t.attack_len}, {'selector': self.EMPOWERED, 'min_as': None, 'rate_threshold': threshold, 'launch': self.chrono_event(self.ATTACK, 'CustomLaunchAttack1'), 'length': ch['length']}]
        t.animations = 1
        t.source['variants'] = ''
        t.mana_lock = 10 ** 6
        t.source['mana_lock'] = ''
        self.yeet_at = self.chrono_event(self.CLAW, 'Yeet')
        self.empowered_at = self.chrono_event(self.CAST, 'Empowered')
        self.empowered = False
        self._planned = self.NORMAL
        self._this_slam = False
        self.notes = "The claw's pull isn't simulated: the page's targets already stand next to the target. 3 stars: the 4th slam's execute isn't counted."

    def claw_damage(self, level, AD, AP):
        return self.row('YeetDamage', star=level) * AP

    def slam_damage(self, level, AD, AP):
        return self.row('SlamDamage', star=level) * AP

    def slam_area_damage(self, level, AD, AP):
        return self.row('SlamAOE', star=level) * AP

    def hit_slam(self):
        self.empowered = True

    def claw_targets(self, target):
        hit = [d for d, along in self.line(target, self.CLAW_LENGTH, self.CLAW_WIDTH) if along <= self.CLAW_LENGTH + 1e-09] or [target]
        hit.sort(key=lambda d: math.dist(layout.world(self.hex), layout.world(d.hex)))
        n = int(self.row('NumToYeet'))
        return [(d, i < n) for i, d in enumerate(hit)]

    def _empower(self):
        self.empowered = True

    def performAbility(self, opponents, items, time):
        target, cast = (opponents[0], self.tick)
        if self.level >= 3:
            self.empowered = True
            unlock = ticks_up(self.chrono_event(self.STAR3, 'Unlock'))
            self.timing.cast_lock = (unlock + 1) / TPS
            self.timing.source['cast_lock'] = ''
            slams = [t for n, t in self.chrono(self.STAR3)['events'] if n == 'Slam']
            for k, at in enumerate(slams, 1):
                self.schedule_tick(cast + ticks_up(at), lambda k=k: self._star3_slam(k))
            return

        def yeet():
            hit = self.claw_targets(target)
            self.trace('area', at=target, hit=[d for d, _ in hit])
            amp = self.row('ClawBonusDamageAmp')
            for d, pulled in hit:
                self.multiTargetSpell([d], self.items, self.tick / TPS, 1, lambda lv, AD, AP, m=1 + (amp if pulled else 0): m * self.claw_damage(lv, AD, AP), 'magical')
        self.schedule_tick(cast + ticks_up(self.yeet_at), yeet)
        self.schedule_tick(cast + ticks_up(self.empowered_at), self._empower)

    def _star3_slam(self, k):
        enemies = layout.in_play(self.opponents)
        self.trace('area', at=self.opponents[0], hit=enemies)
        land = ticks_up(self.chrono_event(self.KNOCKUP, 'Damage'))
        self.schedule_tick(self.tick + land, lambda: [self._slam_hit(d) for d in enemies])

    def _next_animation(self):
        self._planned = self.EMPOWERED if self.empowered else self.NORMAL
        return (self._planned, self.aspd.stat)

    def onLaunch(self, opponents, items):
        self._this_slam = self._planned == self.EMPOWERED

    def fire_attack(self, opponents, items, moment, paid):
        if not self._this_slam:
            return super().fire_attack(opponents, items, moment, paid)
        target = opponents[0]
        area = self.nearby(target, self.SLAM_HEXES)
        self.trace('area', at=target, hit=[target] + area)
        self._slam_hit(target)
        if area:
            self.multiTargetSpell(area, self.items, self.tick / TPS, len(area), self.slam_area_damage, 'magical')

    def _slam_hit(self, target):
        items, now = (self.items, self.tick / TPS)
        dmg = self.slam_damage(self.level, self.bonus_ad.stat, self.ap.stat)
        crit_dmg = dmg * self.critDamage() if self.canSpellCrit else dmg
        amp = self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        tags = damage_tags('magical', UNIT, ON_HIT, ON_SPELL, IS_ATTACK)
        self.emit(ONHIT_PRE, CombatEvent(self, target, dtype='magical', tags=tags, time=now), items)
        self.doDamage(target, items, self.crit.stat if self.canSpellCrit else 0, crit_dmg * amp, dmg * amp, 'magical', now, tags=tags)
        self.emit(ONHIT_AFTER, CombatEvent(self, target, tags=tags, time=now), items)

class Smeech(BuildChampion):
    KEY = 'DA_Smeech19'
    AREA = True
    TARGETS_DEFAULT = 4
    SPIN, STRIKE = ('CD_Smeech19_SpellJazzSpin', 'CD_Smeech19_Spell')
    STRIKE_TIME = ('CT_Smeech19_ASToTotalStrikeTime', 'ASToStrikeTime')
    AOE_HEXES = 2
    SINGLE_AOE_FROM = 6086653
    RESOURCE_PERIOD = 1

    def __init__(self, level, build=None):
        if level >= 3:
            raise BuildDataError(f'{self.KEY}: the 3-star cast is not simulated (5-costs: 1 and 2 stars, owner)')
        super().__init__(level, build)
        t = self.timing
        t.lock_scales_with_as = False
        t.source['lock_scales_with_as'] = ''
        self.aoe_at = self.chrono_event(self.SPIN, 'AoE')
        self.spin_unlock = self.chrono_event(self.SPIN, 'Unlock')
        ch = self.chrono(self.STRIKE)
        self.strike_frac = max((s for n, s in ch['events'] if n == 'Strike')) / ch['length']
        self.unlock_frac = max((s for n, s in ch['events'] if n == 'Unlock')) / ch['length']
        self.strikes = int(self.row('MaxStrikes', star=1))
        self.beat_range = (int(self.row('BeatGainMin', star=1)), int(self.row('BeatGainMax', star=1)))
        self.resource = self.row('ResourcePerSecond')
        self.beat_attacks = 0
        self.next_resource = self.RESOURCE_PERIOD * TPS
        self.beats_per_strike = 0.0
        self.set_locks(self.aspd.stat)

    def strike_ticks(self, attack_speed):
        duration = self.table_value(*self.STRIKE_TIME, attack_speed) / max(self.strikes, 1)
        start = ticks_up(self.spin_unlock)
        out = []
        for _ in range(self.strikes):
            out.append((start + ticks_up(self.strike_frac * duration), start + ticks_up(self.unlock_frac * duration)))
            start = out[-1][1]
        return (out, start)

    def set_locks(self, attack_speed):
        _, end = self.strike_ticks(attack_speed)
        self.timing.mana_lock = end / TPS
        self.timing.cast_lock = (end + 1) / TPS
        self.timing.source['cast_lock'] = self.timing.source['mana_lock'] = ''

    def expected_beats_per_strike(self, attacks):
        lo, hi = self.beat_range
        dist = {0: 1.0}
        for _ in range(attacks):
            nxt = {}
            for b, p in dist.items():
                for roll in range(lo, hi + 1):
                    nxt[b + roll] = nxt.get(b + roll, 0) + p / (hi - lo + 1)
            dist = nxt
        s = self.strikes
        return sum((p * (b / s + math.fmod(b, s) / s) for b, p in dist.items()))

    def update(self, opponents, items, time):
        tick = round(time * TPS)
        while tick >= self.next_resource:
            self.next_resource += self.RESOURCE_PERIOD * TPS
            self.tick = tick
            self.addMana(self.resource, own=True)
        super().update(opponents, items, time)

    def addMana(self, amount, time=None, own=False):
        if own:
            super().addMana(amount, time)

    def onLaunch(self, opponents, items):
        if self.tick >= self.mana_locked_until:
            self.beat_attacks += 1

    def aoe_damage(self, level, AD, AP):
        return self.row('AoEDamageAD', star=level) * AD

    def strike_base_damage(self, level, AD, AP):
        return self.row('BaseDamagePerStrike', star=level) * AD

    def beat_damage(self, level, AD, AP, per=None):
        return self.row('DamagePerBeat', star=level) * AD * (self.beats_per_strike if per is None else per)

    def performAbility(self, opponents, items, time):
        target, cast = (opponents[0], self.tick)
        self.beats_per_strike = per = self.expected_beats_per_strike(self.beat_attacks)
        self.beat_attacks = 0
        strikes, _ = self.strike_ticks(self.aspd.stat)
        self.set_locks(self.aspd.stat)

        def spin():
            hit = self.nearby(self, self.AOE_HEXES)
            self.trace('area', at=self, hit=hit)
            single = self.build.changelist >= self.SINGLE_AOE_FROM
            for scaling in (self.aoe_damage,) if single else (self.aoe_damage, self.strike_base_damage):
                self.multiTargetSpell(hit, self.items, self.tick / TPS, len(hit), scaling, 'physical')

        def strike():
            self.simulateLaunch(self.items)
            self.trace('area', at=target, hit=[target])
            if per > 0:
                self.multiTargetSpell([target], self.items, self.tick / TPS, 1, lambda lv, AD, AP: self.beat_damage(lv, AD, AP, per), 'physical')
            self.multiTargetSpell([target], self.items, self.tick / TPS, 1, self.strike_base_damage, 'physical')
        self.schedule_tick(cast + ticks_up(self.aoe_at), spin)
        for hit_at, _ in strikes:
            self.schedule_tick(cast + hit_at, strike)

    def hit_cast(self, opponents, items):
        window = self.row('PassiveDuration') - self.timing.launch
        self.beat_attacks = int(window * self.aspd.stat) + 1 if window >= 0 else 0
        self.curMana = self.fullMana.stat
        self._cast(opponents, items, 0)
champ_list = ['Neeko', 'Varus', 'Draven', 'Kaisa', 'Yunara', 'Ziggs', 'Senna', 'Ezreal', 'Lux', 'Gnar', 'Malzahar', 'Samira', 'Karthus', 'OlafHeroAugment', 'Ashe', 'Viego', 'Kayle', 'Lucian', 'RenataGlasc', 'Zoe', 'Bard', 'Syndra', 'Briar', 'Xayah', 'Katarina', 'Kayn', 'Qiyana', 'Seraphine', 'SeraphineRisingStar', 'SeraphineSuperstar', 'Yuumi', 'Yone', 'Tristana', 'Mel', 'Jinx', 'Ahri', 'Jhin', 'Vladimir', 'Alune', 'Yasuo', 'Vayne', 'Aphelios', 'Aurora', 'Jax', 'Vi', 'TwistedFate', 'MissFortune', 'Zeri', 'Sona', 'SonaKDA', 'SonaHeartsteel', 'SonaPentakill', 'SonaTrueDamage', 'SonaIonicSpark', 'Evelynn', 'Mordekaiser', 'Smeech']
planned_champs = {'AnnieHeroAugment': 'DA_Annie19_HeroAugment_Override', 'AkaliKDA': 'DA_AkaliKDA19', 'AkaliTrueDamage': 'DA_Akali_TrueDamage19', 'Gwen': 'DA_Gwen19', 'Taliyah': 'DA_Taliyah19', 'Teemo': 'DA_Teemo19', 'Graves': 'DA_Graves19', 'BaronNashor': 'DA_BaronNashor19'}
planned_labels = {'AnnieHeroAugment': 'Annie (Hero)', 'AkaliKDA': 'Akali (K/DA)', 'AkaliTrueDamage': 'Akali (True Damage)'}

class TrainingDummy(Champion):

    def __init__(self, level=1):
        super().__init__('Training Dummy', 1800, 0, 0, -1, 0.01, 100, 100, 1)
        self.timing = Timing(source={'all': 'dummy: never attacks'})
