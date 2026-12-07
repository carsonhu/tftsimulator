import heapq
import math
import layout
import stacking
from effects import expire_effects
from events import CRIT, DAMAGE_POST, DAMAGE_PRE, IS_ATTACK, LAUNCH, ON_HIT, ON_SPELL, ONHIT_AFTER, ONHIT_PRE, RICOCHET, SIMULATED, UNIT, CombatEvent, damage_tags
from stats import ArmorPierce, Attack, Attribute, FastDeepCopy, Stat
from timing import TPS, Timing, ticks, ticks_up

def _round_half_up(x):
    return math.floor(x + 0.5)

class Champion(FastDeepCopy):
    canFourStar = False
    default_traits = []

    def __init__(self, name, hp, atk, curMana, fullMana, aspd, armor, mr, level):
        self.name = name
        self.hp = Attribute(hp)
        self.bonus_ad = Attribute(1.0)
        self.atk = Attribute(atk)
        self.curMana = curMana
        self.fullMana = Attribute(fullMana)
        self.startingMana = 0
        self.aspd = Attribute(aspd)
        self.aspd.modify('at most', 5, channel=2, key='cap')
        self.ap = Attribute(1.0)
        self.armor = Attribute(armor)
        self.mr = Attribute(mr)
        for resist in (self.armor, self.mr):
            resist.modify('at least', 0, channel=2, key='floor')
        self.manaPerAttack = Attribute(0)
        self.manaRegen = Attribute(0)
        self.manaGainMultiplier = Attribute(1)
        self.level = level
        self.dmgMultiplier = Attribute(1)
        self.extraDmgMultiplier = Attribute(1)
        self.crit = Attribute(0.25)
        self.critDmg = Attribute(1.4)
        self.empoweredCritDmg = Attribute(0)
        self.omnivamp = Attribute(0)
        self.bonus_range = Attribute(0)
        self.excess_crit_ratio = 0.5
        self.role = None
        self.next_regen = 1
        self.armorPierce = ArmorPierce(0, 1, 0)
        self.mrPierce = ArmorPierce(0, 1, 0)
        self.canCrit = True
        self.canSpellCrit = False
        self.base_aspd = aspd
        self.attack_range = 1
        self.timing = None
        self.tick = 0
        self.busy_until = 0
        self.mana_locked_until = 0
        self.attacking = False
        self.attack_start_tick = -1
        self.release_tick = -1
        self.release_exact = 0.0
        self.attacks_started = 0
        self.launches = 0
        self.start_exact = 0.0
        self.last_start_exact = 0.0
        self._paid = False
        self.full_since = None
        self.events = []
        self._event_seq = 0
        self.items = []
        self.effects = {}
        self.opponents = []
        self.hex = None
        self.dmgVector = []
        self.tracer = None
        self.dmgDealt = 0
        self.alive = True
        self.notes = ''
        self.takedowns = 0
        self.tactician_level = 4
        self.first_takedown = 5
        self.stage = 2
        self.item_count = 0
        self.critCounter = 0
        self.numAttacks = 0
        self.numCasts = 0
        self.onUpdateItems = None

    def hashFunction(self):
        items_tuple = tuple((item.hashFunction() for item in self.items))
        stat_tuple = (self.name, self.hp.stat, self.atk.stat, self.aspd.stat, self.ap.stat, self.armor.stat, self.curMana, self.fullMana.stat, self.mr.stat, self.bonus_ad.stat, self.manaPerAttack.stat, self.manaRegen.stat, self.manaGainMultiplier.stat, self.level, self.dmgMultiplier.stat, self.crit.stat, self.critDmg.stat, self.omnivamp.stat, self.canCrit, self.canSpellCrit, self.tactician_level, self.first_takedown, self.takedowns, self.stage, self.item_count)
        return items_tuple + stat_tuple

    def __hash__(self):
        return hash(self.hashFunction())

    def addPrecision(self):
        if self.canSpellCrit:
            self.critDmg.modify('+', 0.1)
        self.canSpellCrit = True
    ATTRIBUTES = {'AbilityPower': 'ap', 'AttackDamage': 'bonus_ad', 'AttackSpeed': 'aspd', 'AttackRange': 'bonus_range', 'Armor': 'armor', 'CritChance': 'crit', 'CritDamage': 'critDmg', 'HealthMax': 'hp', 'IncomingManaMultiplier': 'manaGainMultiplier', 'MagicResist': 'mr', 'ManaMax': 'fullMana', 'ManaPerAttack': 'manaPerAttack', 'ManaPerSecond': 'manaRegen', 'Omnivamp': 'omnivamp', 'OutgoingDamageMultiplier': 'dmgMultiplier'}

    def attribute(self, name):
        return getattr(self, self.ATTRIBUTES[name])

    @property
    def ranged(self):
        return self.attack_range > 1

    def target_hexes(self, target=None):
        return layout.distance(self, self.opponents[0] if target is None else target)

    def nearby(self, target, hexes):
        return layout.around(target, hexes, self.opponents)

    def nearest(self, n, exclude=()):
        return layout.nearest(self, n, self.opponents, exclude)

    def line(self, target, length, width, pool=None):
        return layout.line_hits(self, target, self.opponents, length, width, pool)[1]

    def neighbour(self, target):
        return layout.neighbour(target, self.opponents)

    def ricochet(self, previous, hit):
        return layout.ricochet(previous, hit, self.opponents)

    def canCast(self, time=None):
        return self.curMana >= self.fullMana.stat and self.fullMana.stat > -1 and (self.tick >= self.busy_until) and (self.full_since is not None) and (self.tick > self.full_since)

    def canAttack(self, time=None):
        return self.tick >= self.busy_until

    def addMana(self, amount, time=None) -> None:
        if self.tick >= self.mana_locked_until:
            self.curMana += amount * self.manaGainMultiplier.stat

    def abilityScaling(self, level):
        return 0

    def __str__(self):
        return ','.join((str(p) for p in (self.hp.stat, self.atk.stat, self.aspd.stat, self.ap.stat)))

    def attackTime(self):
        return 1 / self.aspd.stat

    def period_exact(self):
        return TPS / max(self.aspd.stat, 0.05)

    def period_ticks(self):
        return max(1, _round_half_up(self.period_exact()))

    def schedule(self, delay_seconds, fn):
        self.schedule_tick(self.tick + ticks_up(delay_seconds), fn)

    def schedule_tick(self, tick, fn):
        self._event_seq += 1
        heapq.heappush(self.events, (tick, self._event_seq, fn))

    def fly(self, launch_tick, flight, target, fn, source=None, name='spell'):
        self.trace_projectile(launch_tick, launch_tick + flight, source or self, target, name)
        self.schedule_tick(launch_tick + flight, fn)

    def trace_projectile(self, t0, t1, source, target, name='spell'):
        if self.tracer is not None:
            self.tracer.projectile(t0, t1, source, target, name)

    def trace(self, kind, tick=None, **data):
        if self.tracer is not None:
            self.tracer.mark(self.tick if tick is None else tick, kind, **data)

    def _run_events(self):
        while self.events and self.events[0][0] <= self.tick:
            _, _, fn = heapq.heappop(self.events)
            fn()

    def performAttack(self, opponents, items, time, multiplier=None, generateMana=True, effectiveness=1.0):
        newAttack = Attack(opponents=opponents, multiplier=multiplier if multiplier is not None else Stat(0, 1, 0), canCrit=True, canOnHit=True, attackType='physical', numTargets=1, effectiveness=effectiveness)
        self.doAttack(newAttack, items, time)
        if generateMana:
            self.addMana(self.manaPerAttack.stat)
        if opponents:
            self.emit(ONHIT_AFTER, CombatEvent(self, opponents[0], tags=damage_tags('physical', UNIT, IS_ATTACK, ON_HIT), time=time, effectiveness=effectiveness), items)

    def performAbility(self, opponents, items, time):
        return 0

    def _mana_moment(self):
        return self.timing.mana_moment(self.ranged)

    def _begin_attack(self, items, time):
        self.attacks_started += 1
        if self._mana_moment() == 'start':
            self.addMana(self.manaPerAttack.stat)
            return True
        return False

    def _fills_bar(self):
        gain = self.manaPerAttack.stat * self.manaGainMultiplier.stat
        return self.curMana + gain >= self.fullMana.stat > -1

    def _start_fresh_attack(self, items, time):
        self.attacking = True
        self.attack_start_tick = self.tick
        self.start_exact = float(self.tick)
        self.release_tick = self.tick + self.timing.release_ticks(self.period_ticks(), *self._next_animation(), crit=self._animation_crit())
        self.release_exact = float(self.release_tick)
        self._paid = self._begin_attack(items, time)

    def _next_animation(self):
        if not self.timing.variants:
            return (None, None)
        return (self.launches % self.timing.animations + 1, self.aspd.stat)

    def _animation_crit(self):
        return self.crit.stat if self.timing.crit_animation else 0.0

    def _time_next_attack(self):
        tick = self.tick
        self.start_exact = self.last_start_exact + self.period_exact()
        self.release_exact = self.start_exact + self.timing.windup_seconds(self.period_ticks(), *self._next_animation(), crit=self._animation_crit()) * TPS
        self.release_tick = max(_round_half_up(self.release_exact), tick + 1)
        self.attack_start_tick = max(tick + 1, min(_round_half_up(self.start_exact), self.release_tick - 1))

    def emit(self, moment, event, items):
        for item in items:
            if item.LISTENS and item.hears(moment, event):
                item.on_event(moment, event, self)

    def onLaunch(self, opponents, items):
        pass

    def simulateLaunch(self, items):
        self.emit(LAUNCH, CombatEvent(self, tags=frozenset((SIMULATED,)), time=self.tick / TPS), items)

    def _release(self, opponents, items, rhythm=True, paid=None):
        paid = self._paid if paid is None else paid
        moment = self._mana_moment()
        if not paid and (moment == 'release' or (moment == 'hit' and self.ranged and self._fills_bar())):
            self.addMana(self.manaPerAttack.stat)
            paid = True
        self.launches += 1
        if self.tracer is not None:
            self.tracer.mark(self.tick, 'launch', to=opponents[0] if opponents else None)
        self.onLaunch(opponents, items)
        self.emit(LAUNCH, CombatEvent(self, time=self.tick / TPS), items)
        if rhythm and self.timing.variants:
            self.last_start_exact = self.start_exact
            self._time_next_attack()
            self._paid = False
        elif rhythm:
            tick = self.tick
            base = self.release_exact if tick == self.release_tick else float(tick)
            self.release_exact = base + self.period_exact()
            self.release_tick = max(_round_half_up(self.release_exact), tick + 1)
            self.attack_start_tick = max(tick + 1, self.release_tick - self.timing.release_ticks(self.period_ticks(), crit=self._animation_crit()))
            self._paid = False
        self.fire_attack(opponents, items, moment, paid)

    def fire_attack(self, opponents, items, moment, paid):
        flight = self.timing.flight_ticks(self.target_hexes())

        def land():
            self.numAttacks += 1
            self.performAttack(opponents, items, self.tick / TPS, Stat(0, 1, 0), generateMana=moment == 'hit' and (not paid))
        if flight == 0:
            land()
        else:
            self.fly(self.tick, flight, opponents[0], land, name='attack')

    def _attack_phase(self, opponents, items, time):
        if self.tick < self.busy_until:
            return
        if not self.attacking:
            self._start_fresh_attack(items, time)
        elif self.tick == self.attack_start_tick:
            self._paid = self._begin_attack(items, time)
        if self.tick == self.release_tick:
            self._release(opponents, items)

    def _cast(self, opponents, items, time):
        self.numCasts += 1
        for item in items:
            item.ability('preAbility', time, self)
        self.performAbility(opponents, items, time)
        cast_lock, mana_lock = self.timing.scaled_locks(self.base_aspd, self.aspd.stat)
        tick = self.tick
        if self.timing.cast_keeps_rhythm:
            self.mana_locked_until = tick + ticks(mana_lock)
            self.curMana = self.curMana - self.fullMana.stat + self.startingMana
            self.full_since = None
            if self.tracer is not None:
                self.tracer.mark(tick, 'cast', lock=0, manaLock=self.mana_locked_until - tick)
            for item in items:
                item.ability('postAbility', time, self)
            return
        self.busy_until = tick + max(1, ticks(cast_lock))
        self.mana_locked_until = tick + ticks(mana_lock)
        if self.tracer is not None:
            self.tracer.mark(tick, 'cast', lock=self.busy_until - tick, manaLock=self.mana_locked_until - tick)
        self.curMana = self.curMana - self.fullMana.stat + self.startingMana
        self.full_since = None
        if self.attacking:
            under_way = self.attack_start_tick <= tick < self.release_tick
            if under_way and self.ranged and (not self.timing.cast_cancels_attack):
                kept_paid = self._paid
                self.schedule_tick(self.release_tick, lambda: self._release(opponents, items, rhythm=False, paid=kept_paid))
            self.attacking = False
        for item in items:
            item.ability('postAbility', time, self)

    def prepare_timing(self):
        if self.timing is None:
            raise ValueError(f'{self.name} has no timing (BuildChampion sets it from the build)')

    def update(self, opponents, items, time):
        self.tick = _round_half_up(time * TPS)
        self.opponents = opponents
        if self.effects:
            expire_effects(self, self.tick)
        while self.tick >= math.ceil(self.next_regen * 0.25 * TPS - 1e-09):
            self.next_regen += 1
            self.addMana(self.manaRegen.stat / 4)
        for item in self.onUpdateItems if self.onUpdateItems is not None else items:
            item.ability('onUpdate', time, self)
        self._run_events()
        if self.full_since is None and self.curMana >= self.fullMana.stat > -1:
            self.full_since = self.tick
        if opponents and self.canCast(time):
            self._cast(opponents, items, time)
        if opponents:
            self._attack_phase(opponents, items, time)
        if self.full_since is None and self.curMana >= self.fullMana.stat > -1:
            self.full_since = self.tick

    def baseAtkDamage(self, attack, multiplier):
        return (attack + multiplier.add) * multiplier.mult

    def doAttack(self, attack, items, time):
        tags = damage_tags(attack.attackType, UNIT, IS_ATTACK if attack.regularAuto else RICOCHET, *((ON_HIT,) if attack.canOnHit else ()))
        if attack.canOnHit:
            self.emit(ONHIT_PRE, CombatEvent(self, attack.opponents[0], dtype=attack.attackType, tags=tags, time=time, effectiveness=attack.effectiveness), items)
        baseDmg = self.baseAtkDamage(attack.scaling(self.level, self.atk.stat, self.bonus_ad.stat, self.ap.stat), attack.multiplier)
        baseCritDmg = baseDmg
        if attack.canCrit:
            baseCritDmg *= self.critDamage()
        baseDmg *= self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        baseCritDmg *= self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
        crit_chance = self.crit.stat if attack.canCrit else 0
        for target in range(attack.numTargets):
            self.doDamage(attack.opponents[target], items, crit_chance, baseCritDmg, baseDmg, attack.attackType, time, tags=tags)

    def critDamage(self):
        return self.critDmg.stat + max(0, (self.crit.stat - 1) * self.excess_crit_ratio)

    def premitigation(self, critChance, damageIfCrit, damage, tags):
        critChance = min(1, critChance)
        if critChance > 0 and UNIT in tags:
            damageIfCrit += damage * self.empoweredCritDmg.stat
        return damage * (1 - critChance) + damageIfCrit * critChance

    def doDamage(self, opponent, items, critChance, damageIfCrit, damage, dtype, time, tags=frozenset(), ability_armor_pierce=0, ability_mr_pierce=0):
        critChance = min(1, critChance)
        self.critCounter += critChance
        if self.critCounter >= 1:
            self.emit(CRIT, CombatEvent(self, opponent, dtype=dtype, tags=tags, time=time), items)
            self.critCounter -= 1
        avgDmg = self.premitigation(critChance, damageIfCrit, damage, tags)
        self.emit(DAMAGE_PRE, CombatEvent(self, opponent, avgDmg, dtype, tags, time), items)
        avgDmg = self.damage(avgDmg, dtype, opponent, ability_armor_pierce, ability_mr_pierce)
        self.dmgDealt += avgDmg[0]
        stacking.took_damage(opponent, avgDmg[0], self.tick)
        if self.tracer is not None:
            self.tracer.damage(self.tick, opponent, avgDmg[0], dtype, tags, critChance)
        self.emit(DAMAGE_POST, CombatEvent(self, opponent, avgDmg[0], dtype, tags, time), items)
        if avgDmg:
            self.dmgVector.append((time, avgDmg, self.aspd.stat, self.curMana, self.fullMana.stat))

    def multiTargetSpell(self, opponents, items, time, targets, scaling, type='magical', ability_armor_pierce=0, ability_mr_pierce=0):
        baseDmg = scaling(self.level, self.bonus_ad.stat, self.ap.stat)
        baseCritDmg = baseDmg
        tags = damage_tags(type, UNIT, ON_SPELL)
        if self.canSpellCrit:
            baseCritDmg *= self.critDamage()
        for opponent in opponents[0:targets]:
            multipliedDmg = baseDmg * self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
            multipliedCritDmg = baseCritDmg * self.dmgMultiplier.stat * self.extraDmgMultiplier.stat
            critChance = self.crit.stat if self.canSpellCrit else 0
            self.doDamage(opponent, items, critChance, multipliedCritDmg, multipliedDmg, type, time, tags=tags, ability_armor_pierce=ability_armor_pierce, ability_mr_pierce=ability_mr_pierce)

    def damage(self, dmg, dtype, defender, ability_armor_pierce=0, ability_mr_pierce=0):
        if dtype == 'physical':
            total_pierce = self.armorPierce.stat + ability_armor_pierce - self.armorPierce.stat * ability_armor_pierce
            defense = max(0, defender.armor.stat) * (1 - min(total_pierce, 1))
        elif dtype == 'magical':
            total_pierce = self.mrPierce.stat + ability_mr_pierce - self.mrPierce.stat * ability_mr_pierce
            defense = max(0, defender.mr.stat) * (1 - min(total_pierce, 1))
        elif dtype == 'true':
            defense = 0
        dModifier = 100 / (100 + defense)
        return (dmg * dModifier, dtype)
