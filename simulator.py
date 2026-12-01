import math
import stacking
from effects import expire_effects
from layout import Layout
from timing import TPS

class Simulator(object):

    def __init__(self):
        self.current_time = 0
        self.frameTime = 1 / TPS

    def itemStats(self, items, champion):
        for item in items:
            item.applyStats(champion)
        for phase in ('prePreCombat', 'preCombat', 'postPreCombat'):
            for item in items:
                item.ability(phase, 0, champion)

    def simulate(self, items, buffs, champion, opponents, duration, frameRate=TPS, layout=None):
        champion.item_count += len([item for item in items if item.name != 'NoItem'])
        items = items + buffs + champion.items
        champion.items = items
        champion.opponents = opponents
        (layout or Layout()).place(champion, opponents)
        self.itemStats(items, champion)
        champion.prepare_timing()
        champion.onUpdateItems = [item for item in items if getattr(item, 'phases', None) and 'onUpdate' in item.phases]
        for opponent in opponents:
            opponent.opponents = champion
        n_ticks = math.ceil(duration * TPS - 1e-09)
        for tick in range(n_ticks):
            self.current_time = tick / TPS
            for opponent in opponents:
                if opponent.effects:
                    expire_effects(opponent, tick)
                if stacking.respawn_due(opponent, tick) and champion.tracer is not None:
                    champion.tracer.mark(tick, 'respawn', target=opponent)
            champion.update(opponents, items, self.current_time)
            if champion.tracer is not None:
                champion.tracer.snapshot(tick)
        self.current_time = n_ticks / TPS
        return champion.dmgVector

    def simulateUlt(self, items, buffs, champion, opponents):
        items = items + buffs + champion.items
        champion.items = items
        champion.opponents = opponents
        self.itemStats(items, champion)
        champion.performAbility(opponents, items, 0)
        return champion.dmgVector
