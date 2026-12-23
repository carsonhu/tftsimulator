from registry import register
from timing import TPS, ticks_up
from events import ITEM, LAUNCH, ONHIT_AFTER, ONHIT_PRE, damage_tags
from items.base import BuildItem, item_name
from layout import in_play

@register('artifact')
class InfinityForce(BuildItem):
    KEY = 'DA_Artifact_InfinityForce'
    STATS = ('GE_Artifact_InfinityForce',)
    display_name = item_name(KEY)

@register('artifact')
class GoldCollector(BuildItem):
    KEY = 'DA_Artifact_GoldCollector'
    STATS = ('GE_Artifact_GoldCollector',)
    display_name = item_name(KEY)

@register('artifact')
class LudensTempest(BuildItem):
    KEY = 'DA_Artifact_LudensTempest'
    STATS = ('GE_Artifact_LudensTempest_Stats',)
    display_name = item_name(KEY)

@register('artifact')
class HorizonFocus(BuildItem):
    KEY = 'DA_Artifact_HorizonFocus'
    STATS = ('GE_Artifact_HorizonFocus_Stats',)
    display_name = item_name(KEY)

@register('artifact')
class SeekersArmguard(BuildItem):
    KEY = 'DA_Artifact_SeekersArmguard'
    STATS = ('GE_Artifact_SeekersArmguard_Stats',)
    display_name = item_name(KEY)

@register('artifact')
class Fishbones(BuildItem):
    KEY = 'DA_Artifact_Fishbones'
    STATS = ('GE_Artifact_Fishbones_Stats',)
    display_name = item_name(KEY)

@register('artifact')
class RapidFireCannon(BuildItem):
    KEY = 'DA_Artifact_RapidFireCannon'
    STATS = ('GE_Artifact_RapidFireCannon_Stats',)
    display_name = item_name(KEY)

@register('artifact')
class SilvermereDawn(BuildItem):
    KEY = 'DA_Artifact_SilvermereDawn'
    STATS = ('GE_Artifact_SilvermereDawn_Stats',)
    display_name = item_name(KEY)

def item_damage(champion, target, amount, dtype):
    if amount > 0 and target is not None:
        champion.doDamage(target, champion.items, 0, amount, amount, dtype, champion.tick / TPS, tags=damage_tags(dtype, ITEM))

def stage_value(item, champion, row):
    from build_champion import curve_at
    return curve_at(item.build_entry(champion).row(row), champion.stage, 'Constant')

@register('artifact')
class LichBane(BuildItem):
    KEY = 'DA_Artifact_LichBane'
    STATS = ('GE_Artifact_LichBane_Stats',)
    display_name = item_name(KEY)
    LISTENS = {LAUNCH: frozenset(), ONHIT_AFTER: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat', 'preAbility'])
        self.armed = self.launched = False

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.armed = self.launched = False
        elif phase == 'preAbility':
            if not self.armed:
                self.armed, self.launched = (True, False)
        elif phase == LAUNCH and self.armed:
            self.launched = True
        elif phase == ONHIT_AFTER and self.armed and (not champion.ranged or self.launched):
            self.armed = False
            item_damage(champion, input_.target, stage_value(self, champion, 'ProcDamage') * input_.effectiveness, 'magical')
        return input_

@register('artifact')
class WitsEnd(BuildItem):
    KEY = 'DA_Artifact_WitsEnd'
    STATS = ('GE_Artifact_WitsEnd_Stats',)
    display_name = item_name(KEY)
    LISTENS = {ONHIT_AFTER: frozenset()}

    def performAbility(self, phase, time, champion, input_=0):
        item_damage(champion, input_.target, stage_value(self, champion, 'OnHitDamage') * input_.effectiveness, 'magical')
        return input_

@register('artifact')
class StatikkShiv(BuildItem):
    KEY = 'DA_Artifact_StatikkShiv'
    STATS = ('GE_Artifact_StatikkShiv_Artifact_Stats',)
    display_name = item_name(KEY)
    EVERY = 3
    LISTENS = {LAUNCH: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat'])
        self.count = 0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.count = 0
        elif phase == LAUNCH:
            self.count += 1
            if self.count % self.EVERY == 0 and champion.opponents:
                n = int(self.row(champion, 'NumTargets'))
                enemies = in_play(champion.opponents)
                per = self.row(champion, 'BaseDamage') + (champion.ap.stat - 1) * 100 * self.row(champion, 'APScalar')
                for k in range(n):
                    item_damage(champion, enemies[k % len(enemies)], per, 'magical')
        return input_

@register('artifact')
class TitanicHydra(BuildItem):
    KEY = 'DA_Artifact_TitanicHydra'
    STATS = ('GE_Artifact_TitanicHydra_Stats',)
    display_name = item_name(KEY) + ' (1 adjacent)'
    LISTENS = {ONHIT_PRE: frozenset()}

    def performAbility(self, phase, time, champion, input_=0):
        amount = champion.hp.stat * self.row(champion, 'PercentHealthBonusDamage') + champion.bonus_ad.stat * self.row(champion, 'PercentADBonusDamage')
        amount *= champion.dmgMultiplier.stat * champion.extraDmgMultiplier.stat
        for target in (input_.target, champion.neighbour(input_.target)):
            item_damage(champion, target, amount * input_.effectiveness, 'physical')
        return input_

@register('artifact')
class HellfireHatchet(BuildItem):
    KEY = 'DA_Artifact_HellfireHatchet'
    STATS = ('GE_HellfireHatchet_Stats',)
    SKIP = (('AttackSpeed', 'MultiplyAdditive', 'custom'),)
    display_name = item_name(KEY)
    LISTENS = {ONHIT_AFTER: frozenset()}

    def performAbility(self, phase, time, champion, input_=0):
        item_damage(champion, input_.target, champion.hp.stat * self.row(champion, 'PercentHPDamage') * input_.effectiveness, 'physical')
        return input_

@register('artifact')
class Flickerblades(BuildItem):
    KEY = 'DA_Artifact_NavoriFlickerblade'
    STATS = ('GE_Artifact_NavoriFlickerblade_Stats',)
    display_name = item_name(KEY)
    LISTENS = {LAUNCH: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat'])
        self.count = 0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.count = 0
        elif phase == LAUNCH:
            champion.aspd.modify('MultiplyAdditive', self.row(champion, 'StackingAttackSpeed'))
            self.count += 1
            every = self.row(champion, self.ga_param(champion, 'GA_Artifact_NavoriFlickerblade', 'AttacksPerADAPBuff_CT'))
            if self.count >= every:
                self.count = 0
                champion.bonus_ad.modify('+', self.row(champion, 'StackingAttackDamage'))
                champion.ap.modify('+', self.row(champion, 'StackingAbilityPower'))
        return input_

@register('artifact')
class Dawncore(BuildItem):
    KEY = 'DA_Artifact_Dawncore'
    STATS = ('GE_Artifact_Dawncore_Stats',)
    display_name = item_name(KEY)

    def __init__(self):
        super().__init__(phases=['postAbility'])

    def applyStats(self, champion):
        super().applyStats(champion)
        floor = self.row(champion, 'MinimumMana')
        champion.fullMana.modify('+', -min(self.row(champion, 'FlatMaxManaReduction'), max(0, champion.fullMana.stat - floor)))

    def performAbility(self, phase, time, champion, input_=0):
        floor = self.row(champion, 'MinimumMana')
        cut = min(self.row(champion, 'ReductionOnSpellcastPercent') / 100 * champion.fullMana.stat, champion.fullMana.stat - floor)
        if cut > 0:
            champion.fullMana.modify('+', -cut)
        return input_

@register('artifact')
class Manazane(BuildItem):
    KEY = 'DA_Artifact_Manazane'
    STATS = ('GE_Artifact_Manazane_Stats',)
    display_name = item_name(KEY)

    def __init__(self):
        super().__init__(phases=['preCombat', 'preAbility', 'onUpdate'])
        self.next_tick = self.given = None

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.next_tick, self.given = (None, 0)
        elif phase == 'preAbility' and self.next_tick is None and (self.given == 0):
            self.next_tick = champion.tick + ticks_up(self.row(champion, 'ManaGainPeriod'))
        elif phase == 'onUpdate' and self.next_tick is not None and (champion.tick >= self.next_tick):
            total = self.row(champion, 'CastManaGain')
            per = total / self.row(champion, 'CastManaGainDuration') * self.row(champion, 'ManaGainPeriod')
            self.next_tick += ticks_up(self.row(champion, 'ManaGainPeriod'))
            if champion.tick >= champion.mana_locked_until:
                champion.addMana(per)
                self.given += per
                if self.given >= total - 1e-09:
                    self.next_tick = None
        return input_

@register('artifact')
class Hullcrusher(BuildItem):
    KEY = 'DA_Artifact_Hullcrusher'
    STATS = ('GE_Artifact_Hullcrusher_Stats',)
    display_name = item_name(KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        champion.bonus_ad.modify('+', self.row(champion, 'ADBonus'))
        champion.ap.modify('+', self.row(champion, 'APBonus'))

@register('artifact')
class TalismanOfAscension(BuildItem):
    KEY = 'DA_Item_Artifact_TalismanOfAscension'
    STATS = ('GE_Item_Artifact_TalismanOfAscension_Stats',)
    display_name = item_name(KEY)

    def __init__(self):
        super().__init__(phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        amp, regen = (self.row(champion, 'DamageAmpBuff'), self.row(champion, 'ManaGen'))

        def buff():
            champion.dmgMultiplier.modify('+', amp)
            champion.manaRegen.modify('+', regen)
        champion.schedule_tick(champion.tick + ticks_up(self.row(champion, 'DelayBeforeBuff')), buff)
        return input_

@register('artifact')
class GamblersBlade(BuildItem):
    KEY = 'DA_Artifact_GamblersBlade'
    STATS = ('GE_Artifact_GamblersBlade_Stats',)
    SKIP = (('AttackSpeed', 'MultiplyAdditive', 'AttackSpeedCalc1'),)
    display_name = item_name(KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        champion.aspd.modify('MultiplyAdditive', 1 + self.row(champion, 'ScalingAttackSpeed') * self.row(champion, 'MaxCoinScaling'))

@register('artifact')
class CappaJuice(BuildItem):
    KEY = 'DA_Artifact_CappaJuice'
    STATS = ('GE_Artifact_CappaJuice_Stats',)
    SKIP = (('AttackDamage', '+', 'Stack'), ('AbilityPower', '+', 'Stack'))
    display_name = item_name(KEY)
    ROW_INPUT = {'Title': 'Takedowns', 'Min': 0, 'Max': 999, 'Row': '{} takedowns'}
    row_value = None

    def applyStats(self, champion):
        super().applyStats(champion)
        hats = getattr(champion, 'takedowns', 0) if self.row_value is None else self.row_value
        champion.bonus_ad.modify('+', self.row(champion, 'ADPerStack') * hats)
        champion.ap.modify('+', self.row(champion, 'APPerStack') * hats)
