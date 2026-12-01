from registry import register
from timing import ticks_up
from traits.base import BuildTrait, pct

@register('trait')
class Manager(BuildTrait):
    KEY = 'DA_Manager19'
    display_name = 'Manager'
    team_trait = True
    REPEATS = 99

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        if champion.trait_tier(self.KEY) == 0:
            return input_
        mult = champion.trait_value(self.KEY, 'HexStatMultiplier')
        adap = champion.trait_value(self.KEY, 'ADAP') * mult
        mana = champion.trait_value(self.KEY, 'Mana') * mult
        every = champion.trait_value(self.KEY, 'Interval')

        def pulse():
            champion.bonus_ad.modify('+', adap)
            champion.ap.modify('+', adap)
            if mana:
                champion.addMana(mana)
        pulse()
        for k in range(1, self.REPEATS):
            champion.schedule_tick(champion.tick + ticks_up(k * every), pulse)
        return input_

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)

        def at(i):
            stats = [[pct(t.row('ADAP', col=i)), 'AD'], [pct(t.row('ADAP', col=i)), 'AP']]
            if t.row('Mana', col=i):
                stats.append([f'{t.row('Mana', col=i):g}', 'Mana'])
            return stats
        return {'text': f'The ally who starts combat in the Spotlight Hex gains, at combat start and every {t.row('Interval', col=1):g} seconds:', 'rows': cls.team_tiers(build, at)}
Manager.levels = [0] + Manager.breakpoints()
