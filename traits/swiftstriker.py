from registry import register
from timing import ticks_up
from traits.base import BuildTrait, pct

@register('trait')
class Swiftstriker(BuildTrait):
    KEY = 'DA_Swiftstriker19'
    display_name = 'Swiftstriker'
    team_trait = True

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) > 0:
            champion.aspd.modify('MultiplyAdditive', 1 + champion.trait_value(self.KEY, 'TeamAS'))

    def performAbility(self, phase, time, champion, input_=0):
        if not champion.has_trait(self.KEY) or champion.trait_tier(self.KEY) == 0:
            return input_
        period = champion.trait_value(self.KEY, 'Period')
        bonus = 1 + champion.trait_value(self.KEY, 'SwiftieAS')
        for k in range(1, int(champion.trait_value(self.KEY, 'Stacks')) + 1):
            champion.schedule_tick(champion.tick + ticks_up(k * period), lambda: champion.aspd.modify('MultiplyAdditive', bonus))
        return input_

    @classmethod
    def team_card(cls, build):
        return {'text': 'Your team gains Attack Speed.', 'rows': [{'stats': [[pct(build.trait(cls.KEY).row('TeamAS', col=1)), 'AS']]}]}
Swiftstriker.levels = [0] + Swiftstriker.breakpoints()
