from registry import register
from traits.base import BuildTrait

@register('trait')
class Renegade(BuildTrait):
    KEY = 'DA_Renegade19'
    display_name = 'Renegade'

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        champion.crit.modify('+', champion.trait_value(self.KEY, 'CritChance'))
        champion.critDmg.modify('+', champion.trait_value(self.KEY, 'CritDamage'))
        champion.addPrecision()
Renegade.levels = [0] + Renegade.breakpoints()
