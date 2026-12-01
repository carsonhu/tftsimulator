from registry import register
from traits.base import BuildTrait

@register('trait')
class GuFeng(BuildTrait):
    KEY = 'DA_Heavenscale19'
    display_name = 'Gu Feng'
    DEFAULT_LEVEL = 8

    @staticmethod
    def extraParameters():
        return {'Title': 'Player level', 'Min': 1, 'Max': 10, 'Default': GuFeng.DEFAULT_LEVEL}

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        level = int(self.params or self.DEFAULT_LEVEL)
        per_level = champion.trait_value(self.KEY, 'HeavenscaleStats') * level
        champion.bonus_ad.modify('+', 0.01 * per_level)
        champion.ap.modify('+', 0.01 * per_level)
        champion.armor.modify('+', per_level)
        champion.mr.modify('+', per_level)
        hp_pct = champion.trait_value(self.KEY, 'HeavenscaleHPPercent')
        if hp_pct:
            champion.hp.modify('MultiplyAdditive', 1 + hp_pct * level)
GuFeng.levels = [0] + GuFeng.breakpoints()
