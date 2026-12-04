from augments.base import BuildAugment
from events import AUGMENT, DAMAGE_PRE, IS_ATTACK, ON_HIT, ON_SPELL, RICOCHET, UNIT, damage_tags
from items.debuffs import apply_shred, apply_sunder
from items.emblems import spatula_count
from registry import register
from timing import TPS, ticks_up
STAGES = ['2-1', '3-1', '4-1', '5-1', '6-1']
COMBATS_PER_STAGE = 5

def player_combats(params):
    return COMBATS_PER_STAGE * int(params or 0)

def stage_parameter():
    return {'Title': 'Stage', 'Min': 0, 'Max': len(STAGES) - 1, 'Default': 0, 'Options': STAGES}

class _DamageAmp(BuildAugment):
    ROW = 'DamageAmp'

    def stats(self, champion):
        champion.dmgMultiplier.modify('+', self.value(champion, self.ROW))

@register('augment')
class GlassCannonI(_DamageAmp):
    KEY, display_name = ('DA_GlassCannon_Silver', 'Glass Cannon I')

@register('augment')
class GlassCannonII(_DamageAmp):
    KEY, display_name, ROW = ('DA_GlassCannon_Gold', 'Glass Cannon II', 'DamageAmp_Gold')

@register('augment')
class StrangeDuetI(_DamageAmp):
    KEY, display_name = ('DA_StrangeDuet', 'Strange Duet I')

@register('augment')
class StrangeDuetII(_DamageAmp):
    KEY, display_name = ('DA_StrangeDuetII', 'Strange Duet II')

@register('augment')
class StrangeDuetIII(_DamageAmp):
    KEY, display_name = ('DA_StrangeDuetIII', 'Strange Duet III')

@register('augment')
class ItsMeBaby(BuildAugment):
    KEY, display_name = ('DA_ItsMeBaby', "It's Me Baby")

    def stats(self, champion):
        champion.dmgMultiplier.modify('+', self.value(champion, 'DamageAmpPercent'))
        champion.aspd.modify('MultiplyAdditive', self.value(champion, 'AttackSpeed'))

class _AmpAfter(BuildAugment):

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        amp = self.value(champion, 'DamageAmp')
        champion.schedule_tick(champion.tick + ticks_up(self.value(champion, 'ActivationDelay')), lambda: champion.dmgMultiplier.modify('+', amp))
        return input_

@register('augment')
class Ascension(_AmpAfter):
    KEY, display_name = ('DA_Ascension', 'Ascension')

@register('augment')
class PartialAscension(_AmpAfter):
    KEY, display_name = ('DA_PartialAscension', 'Partial Ascension')

class _ADAP(BuildAugment):
    ROWS = ()

    def stats(self, champion):
        v = sum((self.value(champion, r) * k for r, k in self.ROWS))
        champion.bonus_ad.modify('+', v)
        champion.ap.modify('+', v)

@register('augment')
class BattleOfTheBands(_ADAP):
    KEY, display_name, ROWS = ('DA_BattleOfTheBands', 'Battle of the Bands', (('AttackDamageAndAbilityPower', 1),))

@register('augment')
class DoubleTrouble(_ADAP):
    KEY, display_name, ROWS = ('DA_DoubleTrouble', 'Double Trouble', (('DamageStatAdd', 1),))

@register('augment')
class MadScienceHuge(BuildAugment):
    KEY, display_name = ('DA_MadScience', 'Mad Science (Huge)')

    def stats(self, champion):
        champion.bonus_ad.modify('+', self.value(champion, 'HugeADAP'))
        champion.ap.modify('+', self.value(champion, 'HugeADAP'))

@register('augment')
class MadScienceTiny(BuildAugment):
    KEY, display_name = ('DA_MadScience', 'Mad Science (Tiny)')
    CARD_NOTE = ('Simulated', "Attack speed only: the durability doesn't change the damage this unit deals.")

    def stats(self, champion):
        champion.aspd.modify('MultiplyAdditive', self.value(champion, 'TinyAS'))

@register('augment')
class HoldTheLine(BuildAugment):
    KEY, display_name = ('DA_HoldTheLine', 'Hold the Line')

    @staticmethod
    def extraParameters():
        return {'Title': 'Front-row allies', 'Min': 0, 'Max': 7, 'Default': 7, 'Row': '{} units'}

    def __init__(self, level=1, params=7):
        super().__init__(level, params)

    def stats(self, champion):
        front = int(self.params)
        champion.bonus_ad.modify('+', self.value(champion, 'AttackDamagePcntPerFrontLiner') * front)
        champion.ap.modify('+', self.value(champion, 'AbilityPowerPcntPerFrontLiner') * front)

class _StagedADAP(BuildAugment):

    @staticmethod
    def extraParameters():
        return stage_parameter()

@register('augment')
class EarlyLearnings(_StagedADAP):
    KEY, display_name = ('DA_EarlyLearnings', 'Early Learnings')

    def stats(self, champion):
        stacks = self.value(champion, 'InitialStacks') + self.value(champion, 'StacksPerCombat') * player_combats(self.params)
        v = self.value(champion, 'Buff') * stacks
        if champion.data.d.get('cost') == 1:
            v *= self.value(champion, '1CostMultiplier')
        champion.bonus_ad.modify('+', v)
        champion.ap.modify('+', v)

@register('augment')
class NoScoutNoPivot(_StagedADAP):
    KEY, display_name = ('DA_NoScoutNoPivot', 'No Scout No Pivot')

    def stats(self, champion):
        n = player_combats(self.params)
        champion.bonus_ad.modify('+', self.value(champion, 'PostCombatAdBoost') * n)
        champion.ap.modify('+', self.value(champion, 'PostCombatApBoost') * n)

@register('augment')
class TonsOfStatsI(BuildAugment):
    KEY, display_name = ('DA_TonsOfStatsI', 'Tons of Stats')

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def stats(self, champion):
        champion.bonus_ad.modify('+', self.value(champion, 'ADAP'))
        champion.ap.modify('+', self.value(champion, 'ADAP'))
        champion.aspd.modify('MultiplyAdditive', self.value(champion, 'AttackSpeed'))

    def performAbility(self, phase, time, champion, input_=0):
        champion.addMana(self.value(champion, 'Mana'))
        return input_

@register('augment')
class TonsOfStatsII(TonsOfStatsI):
    KEY, display_name = ('DA_TonsOfStatsII', 'Tons of Stats (Prismatic)')

class _Timed(BuildAugment):
    START = INTERVAL = STEP = None
    ROWS_AD = ROWS_AP = True
    COUNT = 99

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        start, every, step = (self.value(champion, r) for r in (self.START, self.INTERVAL, self.STEP))

        def add():
            champion.bonus_ad.modify('+', step)
            if self.ROWS_AP:
                champion.ap.modify('+', step)
        for k in range(self.COUNT):
            champion.schedule_tick(champion.tick + ticks_up(start + k * every), add)
        return input_

@register('augment')
class FocusedFire(_Timed):
    KEY, display_name = ('DA_FocusedFire', 'Focused Fire')
    START, INTERVAL, STEP, ROWS_AP = ('Timer', 'Timer', 'StackAD', False)

    def stats(self, champion):
        champion.bonus_ad.modify('+', self.value(champion, 'AD'))

@register('augment')
class BaronsLair(_Timed):
    KEY, display_name = ('DA_BaronsLair', "Baron's Lair")
    START, INTERVAL, STEP = ('StartSeconds', 'IntervalSeconds', 'Stats')

@register('augment')
class SubmitToThePit(_Timed):
    KEY, display_name = ('DA_SubmitToThePit', 'Submit to the Pit')
    START, INTERVAL, STEP = ('StartSeconds', 'IntervalSeconds', 'AttackDamageAndAbilityPowerPerSecond')
    PLACES = ['By range', 'In the center rows', 'Outside them']

    @staticmethod
    def extraParameters():
        return {'Title': 'Stands', 'Min': 0, 'Max': 2, 'Default': 0, 'Options': SubmitToThePit.PLACES}

    def performAbility(self, phase, time, champion, input_=0):
        place = self.PLACES[int(self.params or 0)]
        inside = champion.attack_range <= 1 if place == 'By range' else place == 'In the center rows'
        return super().performAbility(phase, time, champion, input_) if inside else input_

@register('augment')
class SoulAwakening(BuildAugment):
    KEY, display_name = ('DA_SoulAwakening', 'Soul Awakening')
    FIRST = 0.8
    LISTENS = {DAMAGE_PRE: frozenset((UNIT,))}
    COUNTS = frozenset((IS_ATTACK, ON_HIT, RICOCHET, ON_SPELL))

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])
        self.true_damage = False

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.true_damage = False
            n = int(self.value(champion, 'MaxStacksNum'))
            ad, ap = (self.value(champion, 'CombatStartAdBoost'), self.value(champion, 'CombatStartApBoost'))
            every = self.value(champion, 'IntervalLengthSeconds')
            for k in range(n):
                last = k == n - 1

                def stack(last=last):
                    champion.bonus_ad.modify('+', ad)
                    champion.ap.modify('+', ap)
                    if last:
                        self.true_damage = True
                champion.schedule_tick(champion.tick + ticks_up(self.FIRST + k * every), stack)
        elif phase == DAMAGE_PRE and self.true_damage and input_.amount and self.COUNTS & input_.tags:
            dmg = input_.amount * self.value(champion, 'TrueDamage')
            champion.doDamage(input_.target, [], 0, dmg, dmg, 'true', champion.tick / TPS, tags=damage_tags('true', AUGMENT))
        return input_

@register('augment')
class Espresso(BuildAugment):
    KEY, display_name = ('DA_ThatsThatEspresso', 'Espresso')

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def stats(self, champion):
        champion.aspd.modify('MultiplyAdditive', self.value(champion, 'InitialAttackSpeed'), key='espresso')

    def performAbility(self, phase, time, champion, input_=0):
        final = self.value(champion, 'FinalAttackSpeed')
        champion.schedule_tick(champion.tick + ticks_up(self.value(champion, 'Delay')), lambda: champion.aspd.modify('MultiplyAdditive', final, key='espresso'))
        return input_

@register('augment')
class ComebackStory(BuildAugment):
    KEY, display_name = ('DA_ComebackStory', 'Comeback Story')

    @staticmethod
    def extraParameters():
        return {'Title': 'Player Health', 'Min': 1, 'Max': 100, 'Default': 50, 'Row': '{} Health'}

    def stats(self, champion):
        hp = int(self.params or 50)
        champion.aspd.modify('MultiplyAdditive', 1 + self.value(champion, 'ASMultiplyPerMissingHP') * (100 - hp))

@register('augment')
class ZekesHerald(BuildAugment):
    KEY, display_name = ('DA_ZekesHeraldAugment', "Zeke's Herald")

    def stats(self, champion):
        champion.aspd.modify('MultiplyAdditive', self.value(champion, 'AllyAS'))

@register('augment')
class ChaliceOfPower(BuildAugment):
    KEY, display_name = ('DA_ChaliceOfPowerAugment', 'Chalice of Power')

    def stats(self, champion):
        champion.ap.modify('+', self.value(champion, 'AllyAP'))
        champion.manaRegen.modify('+', self.value(champion, 'AllyMana'))

@register('augment')
class URF(BuildAugment):
    KEY, display_name = ('DA_URF', 'U.R.F.')
    READS_TACTICIAN_ITEMS = True

    def stats(self, champion):
        n = spatula_count(champion)
        if n:
            champion.aspd.modify('MultiplyAdditive', 1 + n * self.value(champion, 'AS'))
            champion.manaRegen.modify('+', n * self.value(champion, 'ManaRegen'))

@register('augment')
class SeraphimsStaff(BuildAugment):
    KEY, display_name = ('DA_SeraphimsStaff', "Seraphim's Staff")
    ITEMS_TO_SEARCH = ('DA_ArchangelsStaff', 'DA_ArchangelsStaffRadiant')

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat', 'onUpdate'])
        self.on = False

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.on = False
            self.staffs = sum((getattr(i, 'KEY', None) in self.ITEMS_TO_SEARCH for i in champion.items))
        elif self.staffs and (not self.on) and (champion.ap.stat >= self.value(champion, 'APThreshold') - 1e-09):
            self.on = True
            champion.manaRegen.modify('+', self.staffs * self.value(champion, 'ManaPerSecond'))
        return input_

class _JeweledLotus(BuildAugment):
    ROWS = ()
    PERCENT = 0.01

    def stats(self, champion):
        for attr, row in self.ROWS:
            getattr(champion, attr).modify('+', self.value(champion, row) * self.PERCENT)
        champion.addPrecision()

@register('augment')
class JeweledLotusI(_JeweledLotus):
    KEY, display_name = ('DA_JeweledLotus_I', 'Jeweled Lotus I')
    ROWS = (('crit', 'CritChance_I'),)

@register('augment')
class JeweledLotusII(_JeweledLotus):
    KEY, display_name = ('DA_JeweledLotus_II', 'Jeweled Lotus II')
    ROWS = (('crit', 'CritChance_II'), ('critDmg', 'CritDamage_II'))

@register('augment')
class DigOnThis(BuildAugment):
    KEY, display_name = ('DA_Jazz19_DigOnThis', 'Dig on This')
    JAZZ = 'DA_Jazz19'

    def stats(self, champion):
        jazz = next((i for i in champion.items if type(i).__name__ == 'Jazz' and i.level), None)
        if jazz is None or not champion.has_trait(self.JAZZ):
            return
        trait = champion.build.trait(self.JAZZ)
        amp = trait.row('JazzDamageAmp', col=trait.tier_of(jazz.level)) * int(jazz.params or 5)
        champion.dmgMultiplier.modify('+', amp * self.value(champion, 'BonusPercent'))

class _HeartsteelAugment(BuildAugment):

    def heartsteel_extra(self, champion, bias, fielded):
        return 0

@register('augment')
class BigSolo(_HeartsteelAugment):
    KEY, display_name = ('DA_Augment19_Heartsteel_BigSolo', 'Big Solo')

    def heartsteel_extra(self, champion, bias, fielded):
        return self.value(champion, 'ActiveBonusPercentIncrease') if bias else 0

@register('augment')
class SmallSquad(_HeartsteelAugment):
    KEY, display_name = ('DA_Augment19_Heartsteel_SmallSquad', 'Small Squad')

    def heartsteel_extra(self, champion, bias, fielded):
        ok = fielded <= self.value(champion, 'MaxHeartsteelChamps')
        return self.value(champion, 'BonusPercentIncrease') if ok else 0

class _Debuff30(BuildAugment):
    KEY = None
    LEVEL = 30
    APPLY = None

    def __init__(self, level=1, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        for d in champion.opponents or []:
            type(self).APPLY(champion, d, self.LEVEL, 10 ** 4)
        return input_

@register('augment')
class Sunder30(_Debuff30):
    display_name = '30% Sunder (armor)'
    APPLY = staticmethod(apply_sunder)

@register('augment')
class Shred30(_Debuff30):
    display_name = '30% Shred (MR)'
    APPLY = staticmethod(apply_shred)
