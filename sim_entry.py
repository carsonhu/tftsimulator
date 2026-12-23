import copy
import datetime
import json
import math
import re
import set19buffs
import set19champs
import set19items
import sim_core
import stacking
from buildstore import BuildDataError, list_builds, load_build
from layout import MAX_TARGETS, TARGETS, Layout
from helpers import buff_display_map, buff_display_names, item_display_map
from simulator import Simulator
DPS_WINDOWS = [(10, 20), (20, 30)]
CAST_REPORT_SECONDS = 60
HEADLINE = '20-30'

def _window_key(window):
    return f'{window[0]}-{window[1]}'
_PROBE_STATS = ('atk', 'bonus_ad', 'ap', 'aspd', 'crit', 'critDmg', 'dmgMultiplier', 'manaRegen', 'manaPerAttack', 'fullMana')
_TEAM_LEVEL_MATTERS = {}

def _team_level_matters(cls):
    if cls.__name__ not in _TEAM_LEVEL_MATTERS:
        _TEAM_LEVEL_MATTERS[cls.__name__] = _probe_team_level(cls)
    return _TEAM_LEVEL_MATTERS[cls.__name__]

def _probe_team_level(cls):
    if not set19champs.champ_list:
        return True
    reference = getattr(set19champs, sorted(set19champs.champ_list)[0])
    signatures = set()
    for level in cls.levels:
        if level == 0:
            continue
        try:
            champ = reference(1)
            results = Simulator().simulate([], [cls(level, 0)], champ, [set19champs.TrainingDummy(1) for _ in range(8)], 10, frameRate=30)
        except Exception:
            return True
        signatures.add((tuple((round(getattr(champ, s).stat, 9) for s in _PROBE_STATS)), tuple(((round(r[0], 9), round(r[1][0], 9), r[1][1]) for r in results))))
        if len(signatures) > 1:
            return True
    return False
EMBLEM_SLICE_SKIP = ('Spatula', 'FryingPan')
TACTICIAN_ITEMS = ('TacticiansCrown', 'TacticiansCape', 'TacticiansShield')

def _reads_tactician_items(cfg):
    return any((getattr(getattr(set19buffs, name, None), 'READS_TACTICIAN_ITEMS', False) for name, level, params in cfg.get('buffs', [])))
_ITEM_SLICES = {'Craftable': lambda: set19items.offensive_craftables, 'Artifact': lambda: set19items.artifacts, 'Radiant': lambda: set19items.radiants, 'Emblem': lambda: [c for c in set19items.emblems if c not in EMBLEM_SLICE_SKIP]}

def _emblem_trait(item, cfg, typed, champ=None):
    cls = getattr(set19buffs, getattr(item, 'trait', None) or '', None)
    if cls is None:
        return None
    options = _trait_level_options(cls)
    if not options:
        return None
    bar = next(((lvl, prm) for name, lvl, prm in cfg.get('buffs', []) if name == cls.__name__), None)
    extra = cls.extraParameters() if hasattr(cls, 'extraParameters') else None
    extra = extra if isinstance(extra, dict) else {}
    level = typed.get(type(item).__name__)
    if level not in options:
        level = bar[0] if bar and bar[0] in options else options[0]
    params = bar[1] if bar else _emblem_param_default(cls, extra, champ)
    if not extra.get('Options') and extra.get('Min') == 0 and (extra.get('Max') == 1):
        params = 1
    elif extra and (not extra.get('Flags')):
        own = (cfg.get('rowParams') or {}).get(type(item).__name__)
        if isinstance(own, (int, float)) and extra.get('Min', 0) <= own <= extra.get('Max', own):
            params = int(own)
    if extra.get('Flags') and hasattr(cls, 'BIAS'):
        params = int(params or 0) | 1 << cls.BIAS
    trait = cls(int(level), params)
    if extra.get('FromTier') and _build(cfg).trait(cls.KEY).tier_of(int(level)) < extra['FromTier']:
        trait.param_hidden = True
    return trait

def _emblem_param_default(cls, extra, champ):
    if cls.__name__ == 'Illbeats' and champ is not None:
        import single_hit
        return cls.MIXES.index('All AP' if single_hit.uses_ap(champ) else 'All AD')
    return extra.get('Default', 0)

def _emblem_param_input(trait):
    extra = trait.extraParameters() if hasattr(trait, 'extraParameters') else None
    if not isinstance(extra, dict) or extra.get('Flags') or getattr(trait, 'param_hidden', False):
        return None
    if not extra.get('Options') and extra.get('Min') == 0 and (extra.get('Max') == 1):
        return None
    if extra.get('Options'):
        return {'value': int(trait.params or 0), 'options': list(extra['Options']), 'title': extra.get('Title', '')}
    return {'value': int(trait.params or 0), 'min': extra.get('Min', 0), 'max': extra.get('Max', 99), 'title': extra.get('Title', '')}

def _emblem_param_text(param):
    if param.get('options'):
        return f'{param['title']}: {param['options'][param['value']]}'
    return f'{param['value']} {param['title'].lower()}'

def _trait_level_options(cls):
    levels = [lvl for lvl in getattr(cls, 'levels', []) if lvl > 0]
    bar = getattr(cls, 'BAR_LEVELS', None)
    return [lvl for lvl in levels if lvl in bar] if bar else levels
TAKEDOWN_ROWS = (0, 24, 48, 96)

class TakedownCount(set19buffs.Buff):
    levels = [1]

    def __init__(self, level=1, params=0):
        super().__init__(f'{params} takedowns', level, params, phases=None)

    def applyStats(self, champion):
        champion.takedowns = int(self.params)

    def performAbility(self, phase, time, champion, input_=0):
        return input_

def _cost(cls, build):
    cost = build.champion(cls.KEY).d.get('cost') or 0
    if not cost and getattr(cls, 'BASE_KEY', None):
        cost = build.champion(cls.BASE_KEY).d.get('cost') or 0
    return cost
FIVE_COST = 5

def get_catalog():
    champions = []
    build = load_build()
    for name in sorted(set19champs.champ_list):
        cls = getattr(set19champs, name)
        cost = _cost(cls, build)
        levels = [1, 2] if cost >= FIVE_COST else [1, 2, 3]
        if getattr(cls, 'canFourStar', False):
            levels.append(4)
        parent = next((b.__name__ for b in cls.__mro__[1:] if b.__name__ in set19champs.champ_list), None)
        champions.append({'name': name, 'key': cls.KEY, 'label': getattr(cls, 'display_name', name), 'levels': levels, 'area': bool(getattr(cls, 'AREA', False)), 'cost': cost, 'takedowns': bool(getattr(cls, 'TAKEDOWNS', False)), 'stacking': getattr(cls, 'STACKING', None) or None, 'askBonus': dict(getattr(cls, 'ASK_BONUS', {})), 'targetsMax': getattr(cls, 'TARGETS_MAX', MAX_TARGETS), 'targetsDefault': getattr(cls, 'TARGETS_DEFAULT', TARGETS), 'targetsMin': getattr(cls, 'TARGETS_MIN', 1), 'targetsShape': getattr(cls, 'TARGETS_SHAPE', 'cluster'), 'castReport': getattr(cls, 'CAST_REPORT', 0), 'variantOf': parent, 'mode': getattr(cls, 'MODE', None)})
    default_champion = champions[0]['name'] if champions else None
    champions.sort(key=lambda c: (c['cost'], c['label'].lower()))
    planned = []
    for name, key in set19champs.planned_champs.items():
        if name in set19champs.champ_list:
            continue
        try:
            row = build.champion(key)
        except BuildDataError:
            continue
        cost = row.d.get('cost') or 0
        if cost:
            planned.append({'name': name, 'key': key, 'cost': cost, 'label': set19champs.planned_labels.get(name) or row.d.get('name') or name})
    planned.sort(key=lambda c: (c['cost'], c['label'].lower()))

    def item_group(class_names):
        return [{'cls': cls, 'name': disp, 'trait': emblem_traits.get(cls), 'kind': item_kinds.get(cls)} for disp, cls in item_display_map(class_names).items()]
    item_kinds = {}
    for kind, class_names in (('Craftable', set19items.offensive_craftables), ('Artifact', set19items.artifacts), ('Radiant', set19items.radiants), ('Emblem', set19items.emblems)):
        for cls in class_names:
            item_kinds.setdefault(cls, kind)
    emblem_traits = {}
    for cls in set19items.emblems:
        trait = getattr(getattr(set19items, cls)(), 'trait', None)
        if trait in set19buffs.class_buffs:
            emblem_traits[cls] = trait
    all_items = set19items.no_item + sorted(set19items.offensive_craftables) + sorted(set19items.artifacts) + sorted(set19items.radiants) + sorted(set19items.emblems)
    all_buffs = sorted(set19buffs.class_buffs + set19buffs.augments + set19buffs.no_buff)
    buffs = []
    for disp, cls_name in buff_display_map(all_buffs).items():
        cls = getattr(set19buffs, cls_name)
        try:
            extra = cls.extraParameters()
        except Exception:
            extra = 0
        buffs.append({'cls': cls_name, 'name': disp, 'levels': list(cls.levels), 'barLevels': list(getattr(cls, 'BAR_LEVELS', ())) or None, 'extra': extra if extra else None, 'kind': 'Trait' if cls_name in set19buffs.class_buffs else 'Augment' if cls_name in set19buffs.augments else None, 'keyed': bool(getattr(cls, 'KEY', None)), 'unique': cls_name in set19buffs.class_buffs and (build.data['traits'].get(getattr(cls, 'KEY', None)) or {}).get('kind') == 'Unique'})
    team_buffs = []
    for cls_name in set19buffs.class_buffs:
        cls = getattr(set19buffs, cls_name)
        declared = getattr(cls, 'team_trait', None)
        if declared is False:
            continue
        try:
            extra = cls.extraParameters() or {}
        except Exception:
            continue
        if not extra and declared is not True:
            continue
        options = extra.get('Options')
        flags = extra.get('Flags')
        is_flag = (extra.get('Min'), extra.get('Max')) == (0, 1)
        if declared is not True and (not options) and (not flags) and (not is_flag):
            continue
        number = {'min': extra.get('Min', 0), 'max': extra.get('Max'), 'default': extra.get('Default', 0)} if extra and (not options) and (not flags) and (not is_flag) else None
        levels = list(cls.levels)
        scales = True if options else _team_level_matters(cls)
        team_buffs.append({'cls': cls_name, 'name': getattr(cls, 'display_name', cls_name), 'levels': levels, 'paramTitle': extra.get('Title'), 'options': list(options) if options else None, 'flags': list(flags[:extra.get('TeamFlags', len(flags))]) if flags else None, 'number': number, 'paramDefault': extra.get('Default', 0), 'scales': scales, 'onLevel': next((l for l in levels if l > 0), 0)})
    return {'champions': champions, 'plannedChampions': planned, 'defaultChampion': default_champion, 'sidebarItems': item_group(all_items), 'buffs': buffs, 'teamBuffs': team_buffs, 'slices': ['Craftable', 'Artifact', 'Radiant', 'Emblem', 'Trait', 'Team Traits', 'Augment/Buff', 'Takedowns'], 'builds': _build_options(list_builds()), 'defaults': {'enemy': {'hp': 1800, 'armor': 100, 'mr': 100}, 'stacking': {'modes': list(stacking.MODES), 'default': stacking.NONE}, 'stages': ['2-1', '3-1', '4-1', '5-1', '6-1'], 'stageDefault': '4-1', 'frameRates': [30], 'duration': 30, 'numItems': 3, 'numBuffs': {'min': 1, 'max': 10, 'default': 2}, 'layout': {'targets': TARGETS, 'max': MAX_TARGETS}, 'traceSeconds': list(TRACE_SECONDS)}, 'dpsWindows': [{'key': _window_key(w), 'label': f'{w[0]}–{w[1]} s'} for w in DPS_WINDOWS], 'headline': HEADLINE}

def _build_champion(cfg):
    champ = _champion_class(cfg)(int(cfg['level']), build=_build(cfg))
    champ.takedowns = int(cfg.get('takedowns', 0))
    bonus = cfg.get('bonus', {})
    for attr, key, per in (('bonus_ad', 'ad', 100), ('ap', 'ap', 100), ('manaRegen', 'manaregen', 1), ('manaPerAttack', 'mpa', 1), ('dmgMultiplier', 'dmgamp', 100), ('crit', 'crit', 100), ('critDmg', 'critdmg', 100), ('hp', 'hp', 1)):
        v = float(bonus.get(key, 0))
        if v:
            getattr(champ, attr).modify('+', v / per)
    if float(bonus.get('as', 0)):
        champ.aspd.modify('MultiplyAdditive', 1 + float(bonus['as']) / 100)
    stage = cfg.get('stage', '4-1')
    champ.stage = int(str(stage).split('-')[0])
    for item_cls in cfg.get('items', []):
        if item_cls and item_cls != 'NoItem':
            champ.items.append(getattr(set19items, item_cls)())
            champ.item_count += 1
    for name, level, params in cfg.get('buffs', []):
        if name != 'NoBuff':
            champ.items.append(getattr(set19buffs, name)(level, params))
    return champ

def _build(cfg):
    return load_build(cfg.get('build') or None)

def _build_options(builds):
    named = [{'version': b['version'], 'label': b['patch']} for b in builds if b.get('patch')]
    return named or [_build_option(b) for b in builds]

def _build_option(b):
    v = b['version']
    m = re.match('rls-(\\d+\\.\\d+)\\.\\d+\\.(\\d+)', v)
    name = f'{m.group(1)} #{m.group(2)}' if m else v
    when = ''
    if b.get('pak_mtime'):
        d = datetime.datetime.fromisoformat(b['pak_mtime'])
        when = f' ({d.strftime('%b')} {d.day} {d.strftime('%H:%M')})'
    elif b.get('label'):
        d = datetime.date.fromisoformat(b['date']) if b.get('date') else None
        when = f' ({b['label']}{(', ' + d.strftime('%b') + ' ' + str(d.day) if d else '')})'
    return {'version': v, 'label': f'{b.get('install') or ''} {name}{when}'.strip()}

def _champion_class(cfg):
    if cfg['champ'] not in set19champs.champ_list:
        raise KeyError(f'{cfg['champ']} is not a Set 19 champion in set19champs.champ_list')
    return getattr(set19champs, cfg['champ'])

def _layout(cfg):
    cls = _champion_class(cfg)
    if not getattr(cls, 'AREA', False):
        return Layout()
    asked = (cfg.get('layout') or {}).get('targets', getattr(cls, 'TARGETS_DEFAULT', TARGETS))
    targets = max(min(int(asked), getattr(cls, 'TARGETS_MAX', MAX_TARGETS)), getattr(cls, 'TARGETS_MIN', 1))
    return Layout(targets, getattr(cls, 'TARGETS_SHAPE', 'cluster'), getattr(cls, 'TARGETS_RINGS', None))

def _build_enemy(cfg):
    enemy_cfg = cfg.get('enemy', {})
    enemy = set19champs.TrainingDummy(1)
    enemy.hp.base = float(enemy_cfg.get('hp', 1800))
    enemy.armor.base = float(enemy_cfg.get('armor', 100))
    enemy.mr.base = float(enemy_cfg.get('mr', 100))
    mode = cfg.get('stacking') or stacking.NONE
    if mode not in stacking.MODES:
        raise ValueError(f'stacking {mode!r} is not one of {stacking.MODES}')
    enemy.stacking = mode
    return enemy

def _dps_window(results, a, b):
    total = 0.0
    for inst in results:
        t = float(inst[0])
        if t <= b + 1e-09:
            total += inst[1][0] * math.log(b / max(t, a))
    res = total / (b - a)
    if res > 10:
        res = int(res)
    return res

def _champion_specific_flag(cls):
    if getattr(cls, 'team_trait', True):
        return False
    try:
        extra = cls.extraParameters()
    except Exception:
        return False
    if not extra or extra.get('Options'):
        return False
    return (extra.get('Min'), extra.get('Max')) == (0, 1)

def _labelled(cls, rows):
    out = []
    for lvl, params, label in rows:
        buff = cls(lvl, params)
        buff.row_label = label
        out.append(buff)
    return out

def _own_unique(cls, champ_key):
    if not champ_key:
        return False
    build = load_build()
    trait = build.data['traits'].get(getattr(cls, 'KEY', None)) or {}
    champ = build.data['champions'].get(champ_key) or {}
    return trait.get('kind') == 'Unique' and cls.KEY in (champ.get('trait_keys') or [])

def trait_sweep_buffs(buff_specs, champ_key=None):
    extra = []
    for name, level, params in buff_specs:
        cls = getattr(set19buffs, name)
        if hasattr(cls, 'sweep_rows'):
            extra += _labelled(cls, cls.sweep_rows(level, params, member=True, champ_key=champ_key))
            continue
        always_on = _own_unique(cls, champ_key)
        for lvl in cls.levels:
            if lvl != level and (not (always_on and lvl == 0)):
                extra.append(cls(lvl, params))
        if _champion_specific_flag(cls):
            flipped = 0 if params else 1
            for lvl in cls.levels:
                if lvl != 0:
                    extra.append(cls(lvl, flipped))
    return extra

def team_sweep_buffs(team_specs):
    rows = []
    for name, level, params in team_specs:
        cls = getattr(set19buffs, name)
        extra = cls.extraParameters() or {}
        on_level = next((lvl for lvl in cls.levels if lvl), 0)
        title = getattr(cls, 'display_name', name)
        flags = extra.get('Flags')
        if hasattr(cls, 'sweep_rows'):
            rows += _labelled(cls, cls.sweep_rows(level, params, member=False))
        elif flags:
            for bit, flag in enumerate(flags[:extra.get('TeamFlags', len(flags))]):
                flipped = int(params or 0) ^ 1 << bit
                row = cls(level or on_level, flipped)
                row.row_label = f'{title} ({('+' if flipped >> bit & 1 else '-')}{flag})'
                rows.append(row)
        elif extra.get('Options') or _team_level_matters(cls):
            rows += [cls(lvl, params) for lvl in cls.levels if lvl != level]
        elif level:
            row = cls(0, params)
            row.row_label = f'{title} 0'
            rows.append(row)
        else:
            row = cls(on_level, params)
            row.row_label = title
            rows.append(row)
    return rows

def _slice_inputs(slice_name, cfg):
    no_item = [set19items.NoItem()]
    typed = cfg.get('rowInputs') or {}
    if slice_name in _ITEM_SLICES:
        items = []
        champ_cls = getattr(set19champs, cfg.get('champ') or '', None)
        champ = _build_champion(cfg) if champ_cls else None
        own_traits = set(champ.data.d.get('trait_keys') or []) if champ is not None else None
        for c in _ITEM_SLICES[slice_name]():
            item = getattr(set19items, c)()
            if _row_input_spec(item):
                item.row_value = int(typed.get(c, cfg.get('takedowns', 0)))
            if slice_name == 'Emblem' and c in TACTICIAN_ITEMS and (not _reads_tactician_items(cfg)):
                continue
            if slice_name == 'Emblem':
                item.row_trait = _emblem_trait(item, cfg, typed, champ)
                if item.row_trait is not None and own_traits is not None and (item.row_trait.KEY in own_traits):
                    continue
            items.append(item)
        return (items + no_item, [])
    team = set(cfg.get('team') or [])
    if slice_name == 'Trait':
        champ_cls = getattr(set19champs, cfg.get('champ') or '', None)
        return (no_item, trait_sweep_buffs([b for b in cfg.get('buffs', []) if b[0] not in team], champ_key=getattr(champ_cls, 'KEY', None)))
    if slice_name == 'Team Traits':
        return (no_item, team_sweep_buffs([b for b in cfg.get('buffs', []) if b[0] in team]))
    if slice_name == 'Augment/Buff':
        buffs = []
        held = _build(cfg).data['augments']
        for c in sorted(set19buffs.augments):
            cls = getattr(set19buffs, c)
            if cls.KEY and cls.KEY not in held:
                continue
            spec = _row_input_spec(cls)
            buffs.append(cls(1, int(typed.get(c, spec['Default']))) if spec else cls())
        return (no_item, buffs)
    if slice_name == 'Takedowns':
        own = int(cfg.get('takedowns', 0))
        return (no_item, [TakedownCount(1, n) for n in TAKEDOWN_ROWS if n != own])
    return (no_item, [])

def _row_input_spec(extra):
    cls = extra if isinstance(extra, type) else type(extra)
    spec = getattr(cls, 'ROW_INPUT', None)
    if spec:
        return spec
    try:
        extra_params = cls.extraParameters() if issubclass(cls, set19buffs.Buff) else None
    except Exception:
        return None
    return extra_params if isinstance(extra_params, dict) and extra_params.get('Row') else None

def _row_input(extra):
    trait = getattr(extra, 'row_trait', None)
    if trait is not None:
        out = {'value': int(trait.level), 'options': _trait_level_options(type(trait)), 'template': '{}', 'title': f'{trait.name} level', 'name': extra.name}
        param = _emblem_param_input(trait)
        if param:
            out['param'] = param
        return out
    spec = _row_input_spec(extra)
    if not spec:
        return None
    value = extra.params if isinstance(extra, set19buffs.Buff) else extra.row_value
    return {'value': int(value or 0), 'min': spec.get('Min', 0), 'max': spec.get('Max', 999), 'template': spec['Row'], 'title': spec.get('Title', '')}
BASE_LABEL = 'Base'

def _row_label(extra):
    if isinstance(extra, set19items.NoItem):
        return BASE_LABEL
    if getattr(extra, 'row_label', None):
        return extra.row_label
    typed = _row_input(extra)
    if typed:
        inside = typed['template'].format(typed['value'])
        if typed.get('param'):
            inside += ', ' + _emblem_param_text(typed['param'])
        return f'{extra.name} ({inside})'
    cls = type(extra)
    levels = [lvl for lvl in getattr(cls, 'levels', []) if lvl]
    if isinstance(extra, set19buffs.Buff) and len(levels) == 1 and (0 in getattr(cls, 'levels', [])) and (not extra.level):
        return f'{extra.name} 0'
    if not isinstance(extra, set19buffs.Buff) or len(levels) < 2:
        return extra.name
    label = f'{extra.name} {extra.level}'
    if _champion_specific_flag(cls):
        label += f' ({cls.extraParameters().get('Title', 'Flag')}: {('yes' if extra.params else 'no')})'
    return label

def _row_params(extra):
    p = getattr(extra, 'params', None)
    return p if isinstance(p, (int, float)) and (not isinstance(p, bool)) else None

def _table_entries(sim_list):
    entries = []
    for idx, sim in enumerate(sim_list):
        entry = {'idx': idx, 'name': sim['Champ'].name, 'level': sim['Champ'].level, 'extra': _row_label(sim['Extra']), 'extraCls': type(sim['Extra']).__name__, 'extraLevel': getattr(sim['Extra'], 'level', None), 'extraParams': _row_params(sim['Extra']), 'input': _row_input(sim['Extra'])}
        entry['dps'] = {_window_key(w): _dps_window(sim['Results'], *w) for w in DPS_WINDOWS}
        if sim.get('Casts') is not None:
            entry['casts'] = [{'t': round(c['t'], 2), 'dmg': int(round(c['dmg']))} for c in sim['Casts']]
        entries.append(entry)
    for entry in entries:
        base = next((e['dps'] for e in entries if (e['name'], e['level'], e['extraCls']) == (entry['name'], entry['level'], 'NoItem')), None)
        own = entry['dps']
        entry['ratio'] = {}
        for t in entry['dps']:
            if base is not None:
                entry['ratio'][t] = round(own[t] / base[t] if base[t] != 0 else 0, 2)
            else:
                entry['ratio'][t] = 0
    entries.sort(key=lambda e: e['ratio'][HEADLINE], reverse=True)
    return entries

def _chart_timeline(results):
    t, cum, total = ([], [], 0.0)
    for inst in results:
        total += inst[1][0]
        t.append(round(inst[0], 4))
        cum.append(round(total, 1))
    return {'t': t, 'cum': cum}

def _timeline(results):
    t, dmg, typ, aspd, mana_cur, mana_full, cum = ([], [], [], [], [], [], [])
    total = 0.0
    for inst in results:
        total += inst[1][0]
        t.append(inst[0])
        dmg.append(inst[1][0])
        typ.append(inst[1][1])
        aspd.append(inst[2])
        mana_cur.append(inst[3])
        mana_full.append(inst[4])
        cum.append(total)
    return {'t': t, 'dmg': dmg, 'type': typ, 'as': aspd, 'manaCur': mana_cur, 'manaFull': mana_full, 'cum': cum}

def run_slice(cfg, full=False):
    champ = _build_champion(cfg)
    enemy = _build_enemy(cfg)
    slice_name = cfg.get('slice', 'Craftable')
    duration = max(float(cfg.get('t', 30)), DPS_WINDOWS[-1][1])
    frame_rate = int(cfg.get('frame_rate', 30))
    fight = max(duration, CAST_REPORT_SECONDS) if getattr(_champion_class(cfg), 'CAST_REPORT', 0) else duration
    items, buffs = _slice_inputs(slice_name, cfg)
    sim_list = sim_core.do_experiment_one_extra(champ, enemy, items, buffs, fight, frame_rate, layout=_layout(cfg))
    rows = _table_entries(sim_list)

    def shown(results):
        return results if fight == duration else [r for r in results if r[0] <= duration + 1e-09]
    timelines = {str(e['idx']): (_timeline if full else _chart_timeline)(shown(sim_list[e['idx']]['Results'])) for e in rows}
    return {'slice': slice_name, 'rows': rows, 'timelines': timelines}
HIT_ITEMS_AD = [(None, ['Deathblade']), (None, ['InfinityEdge']), (None, ['LastWhisper']), (None, ['GiantSlayer']), (None, ['GiantSlayerNoTank']), (None, ['SteraksGage']), (None, ['HandOfJustice']), (None, ['JeweledGauntlet']), (None, ['StrikersFlail'])]
HIT_ITEMS_AP = [(None, ['ArchangelsStaff']), (None, ['RabadonsDeathcap']), (None, ['InfinityEdge']), (None, ['JeweledGauntlet']), (None, ['StrikersFlail']), (None, ['GiantSlayer']), (None, ['GiantSlayerNoTank']), (None, ['HandOfJustice']), (None, ['VoidStaff']), (None, ['NashorsTooth']), ('Spear of Shojin / Blue Buff', ['SpearOfShojin', 'BlueBuff'])]
HIT_SECONDS = 10
HIT_SECONDS_STEP = 5

def run_hits(cfg):
    import single_hit
    champ = _build_champion(cfg)
    enemy = _build_enemy(cfg)
    held = [c for c in cfg.get('items', []) if c and c != 'NoItem']
    replace = None
    if len(held) == 3:
        k = min(2, max(0, int(cfg.get('hitReplace', 2))))
        replace = {'index': k, 'slots': [{'cls': c, 'label': getattr(set19items, c).display_name} for c in held]}
        replaced = held[k]
        champ = copy.deepcopy(champ)
        slots = [i for i, item in enumerate(champ.items) if type(item).__name__ in held]
        champ.items.pop(slots[k])
    layout = _layout(cfg)
    modes = single_hit.modes(champ)
    mode = cfg.get('hitMode') if cfg.get('hitMode') in modes else single_hit.default_mode(champ)
    which = single_hit.item_lists(champ)
    ap = which in ('ap', 'both')
    step = getattr(champ, 'HIT_SECONDS_STEP', HIT_SECONDS_STEP)
    seconds = round(float(cfg.get('hitSeconds', HIT_SECONDS)) / step) * step if ap else 0.0
    extra = [(None, [c]) for c in getattr(champ, 'HIT_ITEMS_EXTRA', ())]

    def hit(item, who=None):
        return single_hit.damage(who or champ, enemy, item, False, mode, layout, seconds, explain=True)
    radiant = bool(cfg.get('hitRadiant'))
    if replace is None:
        base, base_math = hit(set19items.NoItem())
    else:
        base, base_math = hit(getattr(set19items, replaced)())
        emptied = copy.deepcopy(champ)
        emptied.item_count -= 1
        empty, empty_math = hit(set19items.NoItem(), emptied)

    def row(label, classes, result):
        dmg, math = result
        item = getattr(set19items, classes[0])
        return {'cls': classes[0], 'label': label or getattr(item, 'display_name', classes[0]), 'icons': classes, 'damage': round(dmg, 1), 'ratio': round(dmg / base, 2) if base else 0, 'math': math}
    if replace is None:
        rows = [{'cls': 'NoItem', 'label': BASE_LABEL, 'icons': [], 'damage': round(base, 1), 'ratio': 1.0, 'math': base_math}]
    else:
        rows = [dict(row(None, [replaced], (base, base_math)), ratio=1.0, current=True), dict(row('Empty slot', ['NoItem'], (empty, empty_math)), icons=[])]
    for label, classes in list(_hit_items(which)) + extra:
        if replace is not None and any((c + 'Radiant' * radiant == replaced for c in classes)):
            continue
        if not radiant:
            rows.append(row(label, classes, hit(getattr(set19items, classes[0])())))
            continue
        shared = [(c + 'Radiant', hit(getattr(set19items, c + 'Radiant')())) for c in classes]
        if len({round(r[0], 6) for _, r in shared}) == 1:
            names = [getattr(set19items, c).display_name for c, _ in shared]
            rows.append(row(' / '.join(names) if len(names) > 1 else None, [c for c, _ in shared], shared[0][1]))
        else:
            rows += [row(None, [c], r) for c, r in shared]
    rows.sort(key=lambda r: r['damage'], reverse=True)
    return {'modes': list(modes), 'mode': mode, 'ap': ap, 'both': which == 'both', 'seconds': seconds if ap else None, 'secondsStep': step, 'secondsLabel': "Archangel's / Guinsoo's at" if 'GuinsoosRageblade' in getattr(champ, 'HIT_ITEMS_EXTRA', ()) else "Archangel's at", 'radiant': radiant, 'per': _hit_unit(champ, mode), 'rows': rows, 'replace': replace, 'reference': replaced if replace else 'NoItem'}

def _hit_items(which):
    if which != 'both':
        return HIT_ITEMS_AP if which == 'ap' else HIT_ITEMS_AD
    seen = {classes[0] for _, classes in HIT_ITEMS_AD}
    return HIT_ITEMS_AD + [row for row in HIT_ITEMS_AP if row[1][0] not in seen]

def _hit_unit(champ, mode):
    return getattr(champ, 'HIT_UNIT', None) if mode == 'cast' else None
TRACE_SECONDS = (30, 60, 90)

def run_trace(cfg):
    from fight_trace import Tracer
    champ = _build_champion(cfg)
    enemy = _build_enemy(cfg)
    items, buffs = _slice_inputs(cfg.get('slice', 'Craftable'), cfg)
    idx = int(cfg.get('row', len(items) - 1))
    extras = [(x, False) for x in items] + [(x, True) for x in buffs]
    extra, is_buff = extras[idx]
    seconds = float(cfg.get('seconds', TRACE_SECONDS[0]))
    holder = {}

    def attach(c, dummies):
        c.tracer = holder['tracer'] = Tracer(c, dummies)
    c, results = sim_core.run_one(champ, enemy, extra, is_buff, seconds, int(cfg.get('frame_rate', 30)), _layout(cfg), setup=attach)
    out = holder['tracer'].to_dict(math.ceil(seconds * 30 - 1e-09))
    out['extra'] = _row_label(extra)
    out['champion'] = {'cls': cfg['champ'], 'label': getattr(type(c), 'display_name', c.name), 'level': c.level, 'range': c.attack_range}
    out['enemy'] = {'hp': enemy.hp.stat, 'armor': enemy.armor.stat, 'mr': enemy.mr.stat}
    return out

def _panel(attr, kind='flat'):
    ma = attr.total('MultiplyAdditive')
    view = {'stat': attr.stat, 'mult': attr.total('MultiplyCompound', 2), 'addMultiplier': 1}
    if kind == 'multiplier':
        view.update(base=100, add=attr.total('+') * 100, addMultiplier=1 + ma)
    elif kind == 'aspd':
        view.update(base=attr.base, add=ma * 100)
    elif kind == 'health':
        view.update(base=attr.base, add=attr.total('+'), addMultiplier=1 + ma)
    else:
        view.update(base=attr.base, add=attr.total('+'))
    return view

def get_champ_info(cfg):
    fresh = _champion_class(cfg)(int(cfg['level']), build=_build(cfg))
    info = {'defaultTraits': {'classNames': list(fresh.default_traits), 'displayNames': buff_display_names(fresh.default_traits)}, 'optionalTraits': [name for name in set19buffs.class_buffs if name not in fresh.default_traits and getattr(set19buffs, name).possible_member(fresh.KEY)]}
    champ = _build_champion(cfg)
    Simulator().itemStats(champ.items, champ)
    info['stats'] = {'hp': _panel(champ.hp, 'health'), 'atk': _panel(champ.atk), 'bonusAd': _panel(champ.bonus_ad, 'multiplier'), 'ap': _panel(champ.ap, 'multiplier'), 'dmgAmp': _panel(champ.dmgMultiplier), 'curMana': champ.curMana, 'fullMana': champ.fullMana.stat, 'manaRegen': _panel(champ.manaRegen), 'castTime': 0.0 if champ.timing.cast_keeps_rhythm else champ.cast_time() if hasattr(champ, 'cast_time') else champ.timing.cast_lock, 'aspd': _panel(champ.aspd, 'aspd'), 'crit': _panel(champ.crit), 'critDmg': _panel(champ.critDmg), 'excessCritRatio': champ.excess_crit_ratio, 'manaPerAttack': _panel(champ.manaPerAttack), 'role': champ.role.name if champ.role else None, 'build': champ.build.version if getattr(champ, 'build', None) else None, 'canSpellCrit': bool(champ.canSpellCrit), 'notes': champ.notes}
    return info

def _stat_part(token):
    m = re.fullmatch('([-+]?[\\d.]+%?)([A-Za-z]\\w*)?', token)
    return [m.group(1), m.group(2)] if m else [token, None]

def _tag_tier(text, cls):
    tags = list(getattr(cls, 'TIER_TAGS', ()) or ())
    if not tags:
        return text
    return re.sub('(?<=\\d%)(?![A-Za-z])', lambda m: tags.pop(0) if tags else '', text, count=len(tags))
_PLACEHOLDER = '(?:⟨[^⟩]*⟩|\\{[^}]*\\}|<[^>]*>|\\[[^\\]]*\\?\\])'
_PLACEHOLDER_LINE = re.compile('^[^\\n:]*:[ \\t]*' + _PLACEHOLDER + '\\w*[ \\t]*$', re.M)
_PLACEHOLDER_PAREN = re.compile('\\s*\\([^()]*' + _PLACEHOLDER + '[^()]*\\)')

def _clean_card_text(text):
    text = _PLACEHOLDER_LINE.sub('', text)
    text = _PLACEHOLDER_PAREN.sub('', text)
    text = re.sub(_PLACEHOLDER, '', text)
    text = re.sub('[ \\t]+\\n', '\n', re.sub('[ \\t]{2,}', ' ', text))
    return re.sub('\\n{3,}', '\n\n', text).strip()

def get_cards(cfg):
    build = _build(cfg)
    cards = {}
    for module, group in ((set19items, 'items'), (set19buffs, 'augments'), (set19buffs, 'traits')):
        for name, cls in vars(module).items():
            key = getattr(cls, 'KEY', None) if isinstance(cls, type) else None
            entry = build.data[group].get(key) if isinstance(key, str) else None
            if entry is None or name in cards:
                continue
            cards[name] = {'key': key, 'name': entry.get('name') or key, 'kind': entry.get('kind') or entry.get('tier') or '', 'stats': [_stat_part(s) for s in (entry.get('stat_text') or '').split()], 'text': _clean_card_text(entry.get('text') or ''), 'tiers': [{'threshold': t.get('threshold'), 'text': _tag_tier(_clean_card_text(t.get('text') or ''), cls)} for t in entry.get('tiers') or []]}
            if group == 'traits' and hasattr(cls, 'card_tiers'):
                cards[name]['tiers'] = cls.card_tiers(build)
            note = getattr(cls, 'CARD_NOTE', None)
            if note:
                cards[name]['note'] = {'tag': note[0], 'text': note[1]}
            if group == 'traits' and hasattr(cls, 'team_card'):
                try:
                    cards[name]['team'] = cls.team_card(build)
                except Exception:
                    pass
    return cards

def catalog_json():
    return json.dumps(get_catalog())

def champ_info_json(config_json):
    return json.dumps(get_champ_info(json.loads(config_json)))

def run_json(config_json):
    return json.dumps(run_slice(json.loads(config_json)))

def hits_json(config_json):
    return json.dumps(run_hits(json.loads(config_json)))

def cards_json(config_json):
    return json.dumps(get_cards(json.loads(config_json)))

def trace_json(config_json):
    return json.dumps(run_trace(json.loads(config_json)), separators=(',', ':'))
