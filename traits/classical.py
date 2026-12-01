from effects import ActiveEffect, apply_effect, last_tick
from registry import register
from timing import TPS, ticks_up
from traits.base import BuildTrait
CAPTIVATED = 'Captivated'

def captivate(champion, target, duration):
    if champion.trait_tier(Classical.KEY) == 0:
        return
    apply_effect(target, ActiveEffect(CAPTIVATED, []), champion.tick, last_tick(champion.tick, duration))

@register('trait')
class Classical(BuildTrait):
    KEY = 'DA_Virtuosos19'
    display_name = 'Classical'

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat', 'onUpdate'])
        self.timers = {}

    def member(self, champion):
        return champion.has_trait(self.KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) and self.member(champion):
            champion.dmgMultiplier.modify('+', champion.trait_value(self.KEY, 'VirtuosoDA'))

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.timers = {}
            return input_
        if not self.member(champion) or champion.trait_tier(self.KEY) == 0:
            return input_
        rate = champion.trait_value(self.KEY, 'DATickCheckRate')
        per_tick = rate * champion.trait_value(self.KEY, 'DAFromCaptivating') / champion.trait_value(self.KEY, 'SecondsPerDA')
        now = champion.tick / TPS
        for enemy in champion.opponents:
            if CAPTIVATED not in enemy.effects:
                self.timers.pop(id(enemy), None)
                continue
            due = self.timers.setdefault(id(enemy), now)
            while ticks_up(due) <= champion.tick:
                champion.dmgMultiplier.modify('+', per_tick)
                due += rate
            self.timers[id(enemy)] = due
        return input_
Classical.levels = [0] + Classical.breakpoints()
