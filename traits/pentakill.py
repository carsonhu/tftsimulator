from registry import register
from traits.base import BuildTrait

@register('trait')
class Pentakill(BuildTrait):
    KEY = 'DA_Pentakill19'
    display_name = 'Pentakill'

    def applyStats(self, champion):
        if getattr(champion, 'trait_tiers', None) is None:
            champion.trait_tiers = {}
        champion.trait_tiers[self.KEY] = sum((1 for t in self.levels[1:] if self.level >= t))
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        v = champion.trait_value(self.KEY, 'ADAP')
        champion.bonus_ad.modify('+', v)
        champion.ap.modify('+', v)
Pentakill.levels = [0] + sorted(set(Pentakill.breakpoints()))
