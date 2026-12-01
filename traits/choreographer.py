from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Choreographer(BuildTrait):
    KEY = 'DA_Choreographer19'
    display_name = 'Choreographer'
    team_trait = True

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        amp = champion.trait_value(self.KEY, 'DamageAmp')
        if champion.has_trait(self.KEY):
            amp *= champion.trait_value(self.KEY, 'ChoreographerPercentMult')
        champion.dmgMultiplier.modify('+', amp)

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)
        return {'text': 'Allies who start in the back 2 rows gain Damage Amp (front-row allies a Shield instead).', 'rows': cls.team_tiers(build, lambda i: [[pct(t.row('DamageAmp', col=i)), 'DamageAmp']])}
Choreographer.levels = [0] + Choreographer.breakpoints()
