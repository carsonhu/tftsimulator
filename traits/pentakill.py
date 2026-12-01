from registry import register
from traits.base import BuildTrait

@register('trait')
class Pentakill(BuildTrait):
    KEY = 'DA_Pentakill19'
    display_name = 'Pentakill'

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        v = champion.trait_value(self.KEY, 'ADAP')
        champion.bonus_ad.modify('+', v)
        champion.ap.modify('+', v)
Pentakill.levels = [0] + sorted(set(Pentakill.breakpoints()))
