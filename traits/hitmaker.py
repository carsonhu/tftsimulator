from registry import register
from traits.base import BuildTrait

@register('trait')
class Hitmaker(BuildTrait):
    KEY = 'DA_Hitmaker19'
    display_name = 'Hitmaker'
    team_trait = False

    @staticmethod
    def extraParameters():
        return {'Title': 'Is Big Shot', 'Min': 0, 'Max': 1, 'Default': 1}

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        champion.bonus_ad.modify('+', champion.trait_value(self.KEY, 'BaseAD'))
        if self.params:
            champion.bonus_ad.modify('+', champion.trait_value(self.KEY, 'BonusAD'))
Hitmaker.levels = [0] + Hitmaker.breakpoints()
