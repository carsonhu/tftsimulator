from registry import register
from timing import ticks_up
from traits.base import BuildTrait

@register('trait')
class BeachPop(BuildTrait):
    KEY = 'DA_OceanSong19'
    display_name = 'Beach Pop'
    team_trait = False
    BREAKPOINTS = [3, 5, 7]
    levels = [0, 3, 5, 7]
    REPEATS = 99

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat'])
    INSTRUMENTS = {3: '1 Instrument', 5: '2 Instruments'}

    @classmethod
    def card_tiers(cls, build):
        t = build.trait(cls.KEY)
        tiers = []
        for col, threshold in enumerate(cls.BREAKPOINTS, start=1):
            if t.row('OceanBreezeMana', col=col):
                text = f'({threshold}) AND every {t.row('OceanBreezeAfterXSeconds', col=col):g} seconds, an ocean breeze gives Beach Pop champions {t.row('OceanBreezeMana', col=col):g} Mana and heals them'
            else:
                text = f'({threshold}) {cls.INSTRUMENTS[threshold]}; {t.row('AttackSpeed', col=col) * 100:g}%AS, {t.row('ManaRegen', col=col):g} Mana'
            tiers.append({'threshold': threshold, 'text': text})
        return tiers

    def applyStats(self, champion):
        tiers = getattr(champion, 'trait_tiers', None)
        if tiers is None:
            tiers = champion.trait_tiers = {}
        tiers[self.KEY] = sum((int(self.level) >= b for b in self.BREAKPOINTS))
        if self.level and self._empowered_member(champion):
            champion.aspd.modify('MultiplyAdditive', 1 + champion.trait_value(self.KEY, 'AttackSpeed'))

    def _empowered_member(self, champion):
        return champion.has_trait(self.KEY)

    def performAbility(self, phase, time, champion, input_=0):
        if not self.level or not champion.has_trait(self.KEY):
            return input_
        if self._empowered_member(champion):
            every, mana = (champion.trait_value(self.KEY, 'RegenEveryXSeconds'), champion.trait_value(self.KEY, 'ManaRegen'))
            for k in range(1, self.REPEATS):
                champion.schedule_tick(champion.tick + ticks_up(k * every), lambda: champion.addMana(mana))
        breeze = champion.trait_value(self.KEY, 'OceanBreezeMana')
        if breeze:
            every = champion.trait_value(self.KEY, 'OceanBreezeAfterXSeconds')
            for k in range(1, self.REPEATS):
                champion.schedule_tick(champion.tick + ticks_up(k * every), lambda: champion.addMana(breeze))
        return input_
