from stats import FastDeepCopy
from timing import ticks_up

class ActiveEffect(FastDeepCopy):

    def __init__(self, name, modifiers=(), level=None, period=None, period_on_application=False):
        self.name = name
        self.modifiers = list(modifiers)
        self.level = level
        self.period = period
        self.period_on_application = period_on_application
        self.last_tick = None
        self.next_period = None

    def due(self, tick):
        n = 0
        while self.period and self.next_period <= tick and (self.next_period <= self.last_tick):
            n += 1
            self.next_period += self.period
        return n

def apply_effect(unit, effect, tick, last_tick):
    current = unit.effects.get(effect.name)
    if current is not None:
        current.last_tick = max(current.last_tick, last_tick)
        if effect.level is not None:
            current.level = effect.level if current.level is None else max(current.level, effect.level)
        return current
    effect.last_tick = last_tick
    if effect.period:
        effect.next_period = tick if effect.period_on_application else tick + effect.period
    for field, op, value, channel in effect.modifiers:
        getattr(unit, field).modify(op, value, channel, key=effect.name)
    unit.effects[effect.name] = effect
    return effect

def expire_effects(unit, tick):
    for name, effect in list(unit.effects.items()):
        if tick > effect.last_tick:
            for field, _, _, _ in effect.modifiers:
                getattr(unit, field).remove(name)
            del unit.effects[name]

def last_tick(tick, seconds):
    return tick + ticks_up(seconds)
