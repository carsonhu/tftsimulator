import copy
from typing import Any, Dict, List
from set19buffs import class_buffs
from layout import Layout
from simulator import Simulator

class ChampLabel:
    __slots__ = ('name', 'level')

    def __init__(self, name, level):
        self.name = name
        self.level = level

    def __repr__(self):
        return f'ChampLabel({self.name!r}, {self.level!r})'

def _drop_same_buff(champ, extra):
    equal_buffs = [champ_buff for champ_buff in champ.items if (champ_buff.name.rsplit(' ', 1)[0] == extra.name.rsplit(' ', 1)[0] or type(champ_buff) == type(extra)) and (champ_buff.name.rsplit(' ', 1)[0].replace(' ', '') in class_buffs or type(champ_buff).__name__ in class_buffs or champ_buff.name == extra.name)]
    for equal_buff in equal_buffs:
        champ.items.remove(equal_buff)

def run_one(champion, opponent, extra, is_buff, duration, frame_rate=30, layout=None, setup=None):
    simulator = Simulator()
    layout = layout or Layout()
    champ = copy.deepcopy(champion)
    trait = None if is_buff else getattr(extra, 'row_trait', None)
    if is_buff or trait is not None:
        _drop_same_buff(champ, extra if is_buff else trait)
    dummies = [copy.deepcopy(opponent) for _ in range(layout.count)]
    if setup is not None:
        setup(champ, dummies)
    results = simulator.simulate([] if is_buff else [copy.deepcopy(extra)], [copy.deepcopy(extra)] if is_buff else [copy.deepcopy(trait)] if trait is not None else [], champ, dummies, duration, frameRate=frame_rate, layout=layout)
    return (champ, results)

def do_experiment_one_extra(champion, opponent, item_list, buff_list, duration: float, frame_rate: int=30, layout: Layout=None) -> List[Dict[str, Any]]:
    sim_list: List[Dict[str, Any]] = []
    for extras, is_buff in ((item_list, False), (buff_list, True)):
        for extra in extras:
            champ, results = run_one(champion, opponent, extra, is_buff, duration, frame_rate, layout)
            sim_list.append({'Champ': ChampLabel(champ.name, champ.level), 'Extra': extra, 'Results': results, 'Casts': getattr(champ, 'cast_report', None)})
    return sim_list
