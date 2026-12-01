NONE, KEEP, RESET = ('none', 'keep', 'reset')
MODES = (NONE, KEEP, RESET)

def mode(target):
    return getattr(target, 'stacking', NONE)

def active(target):
    return mode(target) != NONE

def _state(target):
    d = target.__dict__
    d.setdefault('enemy_stacks', {})
    d.setdefault('stack_fields', {})
    d.setdefault('damage_taken', 0.0)
    d.setdefault('respawn_tick', None)
    d.setdefault('deaths', 0)
    return d

def count(target, name):
    return _state(target)['enemy_stacks'].get(name, 0)

def add(target, name, n=1):
    if not active(target):
        return 0
    stacks = _state(target)['enemy_stacks']
    stacks[name] = stacks.get(name, 0) + n
    return stacks[name]

def add_flat(target, name, field, amount):
    total = add(target, name, amount)
    if not active(target):
        return
    _state(target)['stack_fields'][name] = field
    getattr(target, field).modify('+', total, 1, key=_key(name))

def took_damage(target, amount, tick):
    if mode(target) != RESET:
        return
    s = _state(target)
    s['damage_taken'] += amount
    if s['respawn_tick'] is None and s['damage_taken'] >= target.hp.stat:
        s['respawn_tick'] = tick + 1

def respawn_due(target, tick):
    s = target.__dict__
    if s.get('respawn_tick') is None or tick < s['respawn_tick']:
        return False
    for name, field in s['stack_fields'].items():
        getattr(target, field).remove(_key(name))
    s['enemy_stacks'].clear()
    s['stack_fields'].clear()
    s['damage_taken'] = 0.0
    s['respawn_tick'] = None
    s['deaths'] += 1
    return True

def _key(name):
    return 'stack:' + name
