import copy
from effects import expire_effects
from events import CRIT, LAUNCH, CombatEvent
from layout import Layout
from simulator import Simulator
from stats import Stat
FOREVER = 10 ** 9
MAX_TICKS = 60 * 30

def _assume(champion, dummies, items, seconds):
    import set19items
    for item in items:
        if isinstance(item, (set19items.ArchangelsStaff, set19items.GuinsoosRageblade)):
            item.next_k = 1
            while seconds >= item.next_k * item.period_seconds(champion) - 1e-09:
                item.per_stack(champion)
                item.next_k += 1
        elif isinstance(item, set19items.StrikersFlail):
            for _ in range(int(item.row(champion, 'MaxStacks'))):
                item.performAbility(CRIT, 0, champion)
            for name, effect in champion.effects.items():
                if name.startswith('StrikersFlail'):
                    effect.last_tick = FOREVER
        elif isinstance(item, (set19items.LastWhisper, set19items.VoidStaff)):
            for d in dummies:
                item.debuff(champion, d, 0, item.param_row(champion, item.LEVEL_PARAM), FOREVER / 30)

def setup(champion, enemy, extra, is_buff, layout=None, seconds=0.0):
    layout = layout or Layout()
    champ = copy.deepcopy(champion)
    dummies = [copy.deepcopy(enemy) for _ in range(layout.count)]
    extra = copy.deepcopy(extra)
    items = ([] if is_buff else [extra]) + ([extra] if is_buff else []) + champ.items
    champ.items = items
    champ.opponents = dummies
    layout.place(champ, dummies)
    Simulator().itemStats(items, champ)
    champ.prepare_timing()
    champ.onUpdateItems = []
    for d in dummies:
        d.opponents = champ
    champ.tick = 0
    _assume(champ, dummies, items, seconds)
    return (champ, dummies)

def play_out(champ, dummies):
    tick = champ.tick
    while tick < MAX_TICKS and (champ.events or _pending_effects(champ)):
        tick += 1
        champ.tick = tick
        for d in dummies:
            if d.effects:
                expire_effects(d, tick)
        if champ.effects:
            expire_effects(champ, tick)
        champ._run_events()

def _pending_effects(champ):
    return any((e.last_tick < FOREVER for e in champ.effects.values()))

def launch(champ, dummies):
    if hasattr(champ, '_next_animation'):
        champ._next_animation()
    champ.launches += 1
    champ.onLaunch(dummies, champ.items)
    champ.emit(LAUNCH, CombatEvent(champ, time=champ.tick / 30), champ.items)
    champ.fire_attack(dummies, champ.items, 'release', True)
    play_out(champ, dummies)

def attack(champ, dummies):
    for _ in range(hit_attack_cycle(champ)):
        launch(champ, dummies)

def hit_attack_cycle(champ):
    cycle = getattr(champ, 'hit_attack_cycle', None)
    return int(cycle()) if cycle else 1

def cast(champ, dummies):
    start = len(champ.dmgVector)
    hook = getattr(champ, 'hit_cast', None)
    if hook is not None:
        hook(dummies, champ.items)
    else:
        champ.curMana = champ.fullMana.stat
        champ._cast(dummies, champ.items, 0)
    play_out(champ, dummies)
    counter = getattr(champ, 'HIT_EMPOWERED', None)
    if getattr(champ, 'HIT_EMPOWERED_ONLY', False):
        start = len(champ.dmgVector)
    while counter and getattr(champ, counter) > 0:
        launch(champ, dummies)
    return start

def special(champ, dummies, mode):
    getattr(champ, f'hit_{mode}')()
    launch(champ, dummies)
CAST_ONLY = ('Magic Caster', 'Magic Fighter')

def modes(champ):
    own = getattr(champ, 'HIT_MODES', None)
    if own:
        return tuple(own)
    return ('cast',) if champ.role and champ.role.name in CAST_ONLY else ('attack', 'cast')

def default_mode(champ):
    offered = modes(champ)
    return 'cast' if 'cast' in offered and champ.role and (champ.role.archetype == 'Caster') else offered[0]

def uses_ap(champ):
    return bool(champ.role and champ.role.name.startswith('Magic'))

def item_lists(champ):
    own = getattr(champ, 'HIT_ITEMS', None)
    return own if own else 'ap' if uses_ap(champ) else 'ad'

class _Recorder:

    def __init__(self, champ, dummies):
        self.hits = []
        self.champ, self.dummies = (champ, dummies)
        original = champ.doDamage

        def do_damage(opponent, items, critChance, damageIfCrit, damage, dtype, time, *args, **kwargs):
            at = len(champ.dmgVector)
            amp = champ.dmgMultiplier.stat * champ.extraDmgMultiplier.stat
            crit = min(1, critChance)
            tags = kwargs.get('tags', args[0] if args else frozenset())
            avg = champ.premitigation(critChance, damageIfCrit, damage, tags)
            original(opponent, items, critChance, damageIfCrit, damage, dtype, time, *args, **kwargs)
            done = sum((row[1][0] for row in champ.dmgVector[at:]))
            self.hits.append({'at': at, 'target': next((i for i, d in enumerate(dummies) if d is opponent), -1), 'dtype': dtype, 'amped': damage, 'raw': damage / amp if amp else damage, 'avg': avg, 'done': done})
        champ.doDamage = do_damage

    def explain(self, before, divisor):
        hits = [h for h in self.hits if h['at'] >= before]
        raw, amped, avg, done = (sum((h[k] for h in hits)) for k in ('raw', 'amped', 'avg', 'done'))
        resists = {}
        for dtype, stat in (('physical', 'armor'), ('magical', 'mr')):
            mine = [h for h in hits if h['dtype'] == dtype and h['avg'] > 0 and (h['done'] > 0)]
            if mine:
                mult = sum((h['done'] for h in mine)) / sum((h['avg'] for h in mine))
                resists[stat] = round(100 / mult - 100, 1)
        c = self.champ
        return {'stats': {'ad': round(c.atk.stat * c.bonus_ad.stat, 1), 'ap': round(c.ap.stat, 4), 'amp': round(c.dmgMultiplier.stat * c.extraDmgMultiplier.stat - 1, 4), 'crit': round(min(1, c.crit.stat), 4), 'critdmg': round(c.critDamage(), 4), 'spellcrit': bool(c.canSpellCrit)}, 'hits': len(hits), 'targets': len({h['target'] for h in hits}), 'types': sorted({h['dtype'] for h in hits}), 'raw': round(raw / divisor, 2), 'amp': round(amped / raw, 4) if raw else 1, 'crit': round(avg / amped, 4) if amped else 1, 'resist': round(done / avg, 4) if avg else 1, 'resists': resists}

def damage(champion, enemy, extra, is_buff, mode, layout=None, seconds=0.0, explain=False):
    champ, dummies = setup(champion, enemy, extra, is_buff, layout, seconds)
    recorder = _Recorder(champ, dummies) if explain else None
    stats = recorder and recorder.explain(len(champ.dmgVector), 1)['stats']
    before = len(champ.dmgVector)
    if mode == 'attack':
        attack(champ, dummies)
    elif mode == 'cast':
        before = cast(champ, dummies)
    else:
        special(champ, dummies, mode)
    total = sum((row[1][0] for row in champ.dmgVector[before:]))
    divisor = 1
    if mode == 'attack':
        divisor = hit_attack_cycle(champ)
    per = getattr(champ, 'hit_per', None)
    if mode == 'cast' and per is not None:
        divisor = max(1, per())
    total /= divisor
    if recorder is None:
        return total
    math = recorder.explain(before, divisor)
    math['stats'] = stats
    math['divisor'] = divisor
    return (total, math)
