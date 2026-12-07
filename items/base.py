from buildstore import BuildDataError, load_build
from champion import Champion
from item import Item
from stats import OPS
from timing import ticks_up

class NoItem(Item):
    display_name = 'NoItem'

    def __init__(self):
        super().__init__(self.display_name, phases=None)
NO_EFFECT_ON_DUMMIES = {'IncomingDamageMultiplier', 'IncomingHealMultiplier', 'IncomingShieldMultiplier', 'MaxTeamSizeBonus'}
ADDITIVE_AMP = ('OutgoingDamageMultiplier', 'MultiplyAdditive')
TAG_MAP = {'Damage.Status.CanSpellCrit': lambda c: c.addPrecision(), 'ItemTags.Hullcrusher.Equipped': lambda c: None, 'Set19.Trait.Heartsteel.HasEmblem': lambda c: None}

def item_stats(entry, effects, skip=()):
    by_name = {e['effect']: e for e in entry.d.get('effects') or []}
    mods, tags = ([], [])
    for name in effects:
        e = by_name.get(name)
        if e is None:
            raise BuildDataError(f'item {entry.key} has no effect {name!r} in build {entry.build.version}')
        if e['duration'] != 'Infinite':
            raise BuildDataError(f'item {entry.key}: effect {name} is {e['duration']}, not a permanent stat')
        for m in e['modifiers']:
            attr, op = (m['attribute'], m['op'])
            if attr in NO_EFFECT_ON_DUMMIES:
                continue
            if (attr, op, m.get('scale')) in skip:
                continue
            if m.get('scale') is not None or len(set(m['values'])) != 1:
                raise BuildDataError(f'item {entry.key}: {attr} {op} {m['text']} is not a plain value')
            if attr not in Champion.ATTRIBUTES:
                raise BuildDataError(f'item {entry.key}: the engine has no attribute {attr} (ledger I1)')
            if op not in OPS:
                raise BuildDataError(f'item {entry.key}: {attr} has an unknown op {op!r}')
            mods.append((attr, op, m['values'][0], m.get('row'), m.get('channel', 1)))
        for t in e.get('granted_tags') or []:
            if t not in TAG_MAP:
                raise BuildDataError(f"item {entry.key}: effect {name} grants {t}, which the engine doesn't model")
            tags.append(t)
    return (mods, tags)

def apply_modifier(champion, attr, op, value, channel=1):
    if (attr, op) == ADDITIVE_AMP:
        champion.dmgMultiplier.modify('+', value - 1, channel)
    else:
        champion.attribute(attr).modify(op, value, channel)

class BuildItem(Item):
    KEY = None
    STATS = ()
    SKIP = ()

    def __init__(self, phases=()):
        super().__init__(self.display_name, phases=list(phases) or None)

    def performAbility(self, phase, time, champion, input_=0):
        return input_

    def build_entry(self, champion):
        return (getattr(champion, 'build', None) or load_build()).item(self.KEY)

    def applyStats(self, champion):
        mods, tags = item_stats(self.build_entry(champion), self.STATS, self.SKIP)
        for attr, op, value, _, channel in mods:
            apply_modifier(champion, attr, op, value, channel)
        for t in tags:
            TAG_MAP[t](champion)

    def stack_modifier(self, champion, attr, op, value):
        champion.attribute(attr).modify(op, value, key=f'{self.KEY} {id(self)} {attr}')

    def script_modifier(self, champion, effect, attribute, op):
        entry = self.build_entry(champion)
        ge = (entry.d.get('script_effects') or {}).get(effect)
        if ge is None:
            raise BuildDataError(f'item {self.KEY}: no script effect {effect!r} in build {entry.build.version}')
        ms = [m for m in ge['modifiers'] if m['attribute'] == attribute and m['op'] == op]
        if len(ms) != 1 or len(set(ms[0]['values'])) != 1:
            raise BuildDataError(f'item {self.KEY}: {effect} has no single {attribute} {op} modifier')
        return (ms[0]['values'][0], ms[0].get('scale'))

    def script_rule(self, champion, effect, attribute):
        ge = (self.build_entry(champion).d.get('script_effects') or {}).get(effect)
        ms = [m for m in (ge or {}).get('modifiers') or [] if m['attribute'] == attribute]
        if len(ms) != 1:
            raise BuildDataError(f'item {self.KEY}: {effect} has no single {attribute} modifier')
        return (ms[0]['op'], ms[0].get('channel', 1))

    def script_mana(self, champion, effect):
        entry = self.build_entry(champion)
        ge = (entry.d.get('script_effects') or {}).get(effect)
        terms = (ge or {}).get('mana') or []
        if len(terms) != 1 or terms[0].get('scale') is not None or len(set(terms[0]['values'])) != 1:
            raise BuildDataError(f'item {self.KEY}: {effect} has no single plain mana term in build {entry.build.version}')
        return terms[0]['values'][0]

    def ga_param(self, champion, ga, param):
        ref = next((r for r in self.build_entry(champion).d.get('ability_refs') or [] if r['ga'] == ga), None)
        if ref is None or param not in (ref.get('params') or {}):
            raise BuildDataError(f'item {self.KEY}: no {ga} parameter {param!r}')
        v = ref['params'][param]
        return v['RowName'] if isinstance(v, dict) and 'RowName' in v else v

    def row(self, champion, name):
        pts = self.build_entry(champion).row(name)
        if len({v for _, v in pts}) != 1:
            raise BuildDataError(f'item {self.KEY}: row {name} differs per point')
        return pts[0][1]

class StackingItem(BuildItem):
    PERIOD_SECONDS = None

    def __init__(self):
        super().__init__(phases=['preCombat', 'onUpdate'])
        self.next_k = 1

    def period_seconds(self, champion):
        return self.PERIOD_SECONDS

    def per_stack(self, champion):
        raise NotImplementedError

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.next_k = 1
        elif phase == 'onUpdate':
            while champion.tick >= ticks_up(self.next_k * self.period_seconds(champion)):
                self.per_stack(champion)
                self.next_k += 1
        return input_

def item_name(key):
    return load_build().item(key).name
