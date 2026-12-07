from buildstore import BuildDataError
from events import ONHIT_AFTER
from items.artifacts import item_damage, stage_value
from items.base import BuildItem, item_name
from registry import register
TACTICIANS = 'Item.Equippable.Item.Tacticians'
SPAT_OR_EMBLEM = ('Item.Equippable.Item.Component.SpatOrPan', 'Item.Equippable.Item.Emblem')

def _has(tags, tag):
    return any((t == tag or t.startswith(tag + '.') for t in tags))

def spatula_count(champion):
    n = 0
    for item in champion.items:
        if not isinstance(item, BuildItem) or item.KEY is None:
            continue
        tags = item.build_entry(champion).d.get('tags') or []
        n += 2 * _has(tags, TACTICIANS) + any((_has(tags, t) for t in SPAT_OR_EMBLEM))
    return n

class SpatulaItem(BuildItem):
    pass

@register('emblem')
class Spatula(SpatulaItem):
    KEY = 'DA_Component_Spatula'
    display_name = item_name(KEY)

@register('emblem')
class FryingPan(SpatulaItem):
    KEY = 'DA_Component_FryingPan'
    display_name = item_name(KEY)

@register('emblem')
class TacticiansCrown(SpatulaItem):
    KEY = 'DA_TacticiansCrown'
    STATS = ('GE_TacticiansCrown_Stats',)
    display_name = item_name(KEY)

@register('emblem')
class TacticiansCape(SpatulaItem):
    KEY = 'DA_TacticiansCape'
    STATS = ('GE_TacticiansCape_Stats',)
    display_name = item_name(KEY)

@register('emblem')
class TacticiansShield(SpatulaItem):
    KEY = 'DA_TacticiansShield'
    STATS = ('GE_TacticiansShield_Stats',)
    display_name = item_name(KEY)

class BuildEmblem(BuildItem):
    SKIP = (('AttackSpeed', 'MultiplyAdditive', 'AttackSpeedCalc1'),)
    TRAIT = None

    def __init__(self):
        super().__init__()
        self.trait = self.TRAIT

    def applyStats(self, champion):
        super().applyStats(champion)
        entry = self.build_entry(champion)
        as_ = self.row(champion, 'EmblemAS') if 'EmblemAS' in entry.rows() else 0
        calc = (entry.d.get('calcs') or {}).get('AttackSpeedCalc1')
        if calc is None and (not as_):
            return
        try:
            one, plus = (float(x) for x in calc.split(' + '))
        except (AttributeError, ValueError):
            raise BuildDataError(f"item {self.KEY}: AttackSpeedCalc1 {calc!r} is not '1 + EmblemAS'")
        if one != 1 or abs(plus - as_) > 1e-09:
            raise BuildDataError(f'item {self.KEY}: AttackSpeedCalc1 {calc!r} is not 1 + EmblemAS ({as_})')
        if as_:
            champion.aspd.modify('MultiplyAdditive', 1 + as_)

def _emblem(name, key, effect, trait):
    cls = type(name, (BuildEmblem,), {'KEY': key, 'STATS': (effect,), 'TRAIT': trait, 'display_name': item_name(key), '__module__': __name__, '__doc__': f'{item_name(key)}: stats {effect} only.'})
    globals()[name] = register('emblem')(cls)
for _row in [('KDAEmblem', 'DA_KDA19_Emblem', 'GE_KDA19_Emblem', 'KDA'), ('IllbeatsEmblem', 'DA_IllBeats19_Emblem', 'GE_IllBeats19_Emblem', 'Illbeats'), ('IonicSparkEmblem', 'DA_IonicSpark19_Emblem', 'GE_IonicSpark19_Emblem', 'IonicSpark'), ('RockEmblem', 'DA_DemonVision19_Emblem', 'GE_DemonVision19_Emblem', None), ('BeachPopEmblem', 'DA_Oceansong19_Emblem', 'GE_Oceansong19_Emblem', 'BeachPop'), ('PentakillEmblem', 'DA_Pentakill19_Emblem', 'GE_Pentakill19_Emblem', 'Pentakill'), ('JazzEmblem', 'DA_Jazz19_Emblem', 'GE_Jazz19_Emblem', 'Jazz'), ('TrueDamageEmblem', 'DA_TrueDamage19_Emblem', 'GE_TrueDamage19_Emblem', 'TrueDamage'), ('ClassicalEmblem', 'DA_Virtuosos19_Emblem', 'GE_Virtuosos19_Emblem', 'Classical'), ('HyperpopEmblem', 'DA_GlitterBomb19_Emblem', 'GE_GlitterBomb19_Emblem', 'Hyperpop'), ('ProdigyEmblem', 'DA_Prodigy19_Emblem', 'GE_Prodigy19_Emblem', 'Prodigy'), ('ArcanistEmblem', 'DA_Arcanist19_Emblem', 'GE_Arcanist19_Emblem', 'Arcanist'), ('HitmakerEmblem', 'DA_Hitmaker19_Emblem', 'GE_Hitmaker19_Emblem', 'Hitmaker'), ('HeartsteelEmblem', 'DA_Heartsteel19_Emblem', 'GE_Heartsteel19_Emblem', 'Heartsteel')]:
    _emblem(*_row)
del _row

@register('emblem')
class RenegadeEmblem(BuildEmblem):
    KEY = 'DA_Renegade19_Emblem'
    STATS = ('GE_Renegade_Emblem',)
    TRAIT = 'Renegade'
    display_name = item_name(KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        champion.empoweredCritDmg.modify('+', self.row(champion, 'EmpoweredCritDamageChance') * self.row(champion, 'EmpoweredAdditionalCritDamage'))

@register('emblem')
class ManagerEmblem(BuildEmblem):
    KEY = 'DA_Manager19_Emblem'
    STATS = ('GE_Manager19_Emblem',)
    TRAIT = 'Manager'
    display_name = item_name(KEY)

    def __init__(self):
        BuildItem.__init__(self, phases=['postPreCombat', 'preAbility'])
        self.trait = self.TRAIT
        self.mana = 0.0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'postPreCombat':
            self.mana = self.row(champion, 'EmblemMaxManaPercent') * champion.fullMana.stat
        elif phase == 'preAbility' and champion.trait_tier('DA_Manager19'):
            champion.addMana(self.mana)
        return input_

@register('emblem')
class SwiftstrikerEmblem(BuildEmblem):
    KEY = 'DA_Swiftstriker19_Emblem'
    STATS = ('GE_Swiftstriker19_Emblem_Stats',)
    TRAIT = 'Swiftstriker'
    display_name = item_name(KEY)
    LISTENS = {ONHIT_AFTER: frozenset()}

    def performAbility(self, phase, time, champion, input_=0):
        item_damage(champion, input_.target, stage_value(self, champion, 'OnHitTrueDamage') * input_.effectiveness, 'true')
        return input_

@register('emblem')
class ChoreographerEmblem(BuildEmblem):
    KEY = 'DA_Choreographer19_Emblem'
    STATS = ('GE_Choreographer19_Emblem', 'GE_Choreographer19_Emblem_Back')
    SKIP = BuildEmblem.SKIP + (('MovementSpeed', '+', None),)
    TRAIT = 'Choreographer'
    display_name = item_name(KEY)
