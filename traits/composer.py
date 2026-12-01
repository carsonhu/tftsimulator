from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Composer(BuildTrait):
    KEY = 'DA_Malzahar19_UniqueTrait'
    display_name = 'Composer'
    team_trait = True
    INSTRUMENTS = 5

    @staticmethod
    def extraParameters():
        return {'Title': 'Instruments', 'Min': 0, 'Max': Composer.INSTRUMENTS, 'Default': 0}

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        team = champion.trait_value(self.KEY, 'UniqueTrait_APPerInstrument') * int(self.params or 0)
        if champion.has_trait(self.KEY):
            team += champion.trait_value(self.KEY, 'UniqueTrait_MalzaharBonusAPPercent') * team
        if team:
            champion.ap.modify('+', team)

    @classmethod
    def team_card(cls, build):
        ap = build.trait(cls.KEY).row('UniqueTrait_APPerInstrument', col=1)
        return {'text': 'For each Mystical Instrument you hold, your team gains Ability Power.', 'rows': [{'stats': [[pct(ap), 'AP']], 'text': 'per instrument'}]}
Composer.levels = [0] + Composer.breakpoints()
