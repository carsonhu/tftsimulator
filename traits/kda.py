from registry import register
from timing import ticks_up
from traits.base import BuildTrait

@register('trait')
class KDA(BuildTrait):
    KEY = 'DA_KDA19'
    display_name = 'K/DA'
    DECAY_PERIOD = 0.25

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat'])

    def row(self, champion, name):
        return champion.trait_value(self.KEY, name, tier=1)

    def _member(self, champion):
        return champion.has_trait(self.KEY) and champion.trait_tier(self.KEY) > 0

    def _boost(self, champion):
        return self.row(champion, 'PreviousTraitBoost') if champion.trait_tier(self.KEY) >= 4 else 1

    def applyStats(self, champion):
        super().applyStats(champion)
        if not self._member(champion):
            return
        m = self._boost(champion)
        champion.fullMana.modify('MultiplyCompound', 1 - self.row(champion, 'ManaReduction') * m, channel=2)

    def performAbility(self, phase, time, champion, input_=0):
        if not self._member(champion):
            return input_
        m = self._boost(champion)
        cut = 1 - self.row(champion, 'ManaReduction') * m
        champion.schedule_tick(champion.tick + ticks_up(self.row(champion, 'MidCombatTrigger')), lambda: champion.fullMana.modify('MultiplyCompound', cut, channel=2))
        if champion.trait_tier(self.KEY) < 3:
            return input_
        bonus = self.row(champion, 'DecayingAS') * m
        duration = self.row(champion, 'ASDuration')
        steps = int(round(duration / self.DECAY_PERIOD))
        triggers = [0.0]
        if self.row(champion, 'TriggerOnCombatStart') != 1:
            triggers = []
        triggers.append(self.row(champion, 'MidCombatTrigger'))
        for n, t0 in enumerate(triggers):
            key = f'KDA decaying AS {id(self)} {n}'
            for j in range(steps + 1):
                held = bonus * (1 - j / steps) if j < steps else 0.0
                champion.schedule_tick(champion.tick + ticks_up(t0 + j * self.DECAY_PERIOD), lambda v=held, k=key: champion.aspd.modify('MultiplyAdditive', 1 + v, key=k) if v else champion.aspd.remove(k))
        return input_
KDA.levels = [0] + KDA.breakpoints()
