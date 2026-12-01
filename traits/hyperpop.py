from buildstore import BuildDataError
from registry import register
from traits.base import BuildTrait

@register('trait')
class Hyperpop(BuildTrait):
    KEY = 'DA_GlitterBomb19'
    display_name = 'Hyperpop'

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0 or not champion.has_trait(self.KEY):
            return
        if champion.trait_value(self.KEY, 'PercentIncreasePerLevel') != 0:
            raise BuildDataError(f'{self.KEY}: PercentIncreasePerLevel is not 0 in build {champion.build.version}: Hype now scales the stats (needs a Hype-level parameter)')
        champion.aspd.modify('MultiplyAdditive', 1 + champion.trait_value(self.KEY, 'BaseAttackSpeed'))
Hyperpop.levels = [0] + Hyperpop.breakpoints()
