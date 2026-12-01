from registry import register
from traits.base import BuildTrait

@register('trait')
class Slayer(BuildTrait):
    KEY = 'DA_Mosher19'
    display_name = 'Slayer'

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        champion.aspd.modify('MultiplyAdditive', 1 + champion.trait_value(self.KEY, 'AttackSpeed'))
Slayer.levels = [0] + Slayer.breakpoints()
