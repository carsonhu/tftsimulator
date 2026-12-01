from registry import register
from events import DAMAGE_POST, TRAIT, UNIT, damage_tags
from traits.base import BuildTrait

@register('trait')
class TrueDamage(BuildTrait):
    KEY = 'DA_TrueDamage19'
    display_name = 'True Damage'
    levels = [0, 3, 5]
    LISTENS = {DAMAGE_POST: frozenset((UNIT,))}

    def applyStats(self, champion):
        if getattr(champion, 'trait_tiers', None) is None:
            champion.trait_tiers = {}
        champion.trait_tiers[self.KEY] = 2 if self.level >= 5 else 1 if self.level >= 3 else 0

    def performAbility(self, phase, time, champion, input_=0):
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY) or (not input_.amount):
            return input_
        bonus = champion.trait_value(self.KEY, 'SideB_BonusTDPercent') * input_.amount
        champion.doDamage(input_.target, champion.items, 0, bonus, bonus, 'true', time, tags=damage_tags('true', TRAIT))
        return input_
