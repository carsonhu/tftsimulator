from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Arcanist(BuildTrait):
    KEY = 'DA_Arcanist19'
    display_name = 'Arcanist'
    team_trait = True

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        member = champion.has_trait(self.KEY)
        champion.ap.modify('+', champion.trait_value(self.KEY, 'ArcanistAP' if member else 'NonArcanistAP'))

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)
        return {'text': 'Your team gains Ability Power.', 'rows': cls.team_tiers(build, lambda i: [[pct(t.row('NonArcanistAP', col=i)), 'AP']])}
Arcanist.levels = [0] + Arcanist.breakpoints()
