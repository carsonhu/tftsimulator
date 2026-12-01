from buildstore import BuildDataError, load_build
from effects import ActiveEffect, apply_effect, last_tick
from events import DAMAGE_POST, UNIT
from items.base import BuildItem

def debuff_value(champion, row, level):
    from build_champion import curve_at
    g = ((getattr(champion, 'build', None) or load_build()).data.get('globals') or {}).get('debuff_level_to_value')
    if not g or row not in g:
        raise BuildDataError(f'the build has no globals.debuff_level_to_value.{row} (re-snapshot)')
    return curve_at(g[row]['points'], level, g[row]['interp'] or 'Linear')

class DebuffItem(BuildItem):
    GA = None
    LEVEL_PARAM = DURATION_PARAM = None
    LISTENS = {DAMAGE_POST: frozenset((UNIT,))}

    def __init__(self, phases=()):
        super().__init__(phases=phases)

    def param_row(self, champion, param):
        return self.row(champion, self.ga_param(champion, self.GA, param))

    def performAbility(self, phase, time, champion, input_=0):
        if phase == DAMAGE_POST and input_.amount:
            self.debuff(champion, input_.target, time, self.param_row(champion, self.LEVEL_PARAM), self.param_row(champion, self.DURATION_PARAM))
        return input_

    def debuff(self, champion, target, time, level, duration):
        raise NotImplementedError

def shared_rule(champion, effect, attribute):
    build = getattr(champion, 'build', None) or load_build()
    for entry in (build.data.get('items') or {}).values():
        ge = (entry.get('script_effects') or {}).get(effect)
        if ge:
            ms = [m for m in ge.get('modifiers') or [] if m['attribute'] == attribute]
            if len(ms) != 1:
                raise BuildDataError(f'{effect} has no single {attribute} modifier in build {build.version}')
            return (ms[0]['op'], ms[0].get('channel', 1))
    raise BuildDataError(f'no item script in build {build.version} lists {effect}')

def apply_shred(champion, target, level, duration):
    op, channel = shared_rule(champion, 'GE_MRShred', 'MagicResist')
    shred = ActiveEffect('Shred', [('mr', op, debuff_value(champion, 'ShredSunderChill', level), channel)])
    apply_effect(target, shred, champion.tick, last_tick(champion.tick, duration))

def apply_sunder(champion, target, level, duration):
    op, channel = shared_rule(champion, 'GE_ArmorSunder', 'Armor')
    sunder = ActiveEffect('Sunder', [('armor', op, debuff_value(champion, 'ShredSunderChill', level), channel)])
    apply_effect(target, sunder, champion.tick, last_tick(champion.tick, duration))
