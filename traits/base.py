from buildstore import load_build
from item import Item

class Buff(Item):
    levels = [0]

    def __init__(self, name, level, params, phases):
        super().__init__(name, phases=phases)
        self.level = level
        self.params = params

    def performAbility(self, phase, time, champion, input_=0):
        raise NotImplementedError('Please Implement this method')

    def hears(self, moment, event):
        return self.level != 0 and super().hears(moment, event)

    def ability(self, phase, time, champion, input_=0):
        if self.level == 0:
            return input_
        if self.phases and phase in self.phases:
            return self.performAbility(phase, time, champion, input_)
        return input_

    @staticmethod
    def extraParameters():
        return 0

    def hashFunction(self):
        init_tuple = (self.name, str(self.level))
        param_tuple = (self.params,) if isinstance(self.params, int) else tuple(self.params)
        return init_tuple + param_tuple

    def __hash__(self):
        return hash(self.hashFunction())

class NoBuff(Buff):
    levels = [0]
    display_name = 'NoItem'

    def __init__(self, level=0, params=0):
        super().__init__(self.display_name, level, params, phases=None)

    def performAbility(self, phase, time, champion, input_=0):
        return 0

class BuildTrait(Buff):
    KEY = None
    levels = [0]

    def __init__(self, level=0, params=0, phases=None):
        super().__init__(self.display_name, level, params, phases=phases)

    @classmethod
    def breakpoints(cls, build=None):
        return (build or load_build()).trait(cls.KEY).thresholds

    def applyStats(self, champion):
        build = getattr(champion, 'build', None) or load_build()
        tiers = getattr(champion, 'trait_tiers', None)
        if tiers is None:
            tiers = champion.trait_tiers = {}
        tiers[self.KEY] = build.trait(self.KEY).tier_of(self.level)

    def performAbility(self, phase, time, champion, input_=0):
        return input_

    @classmethod
    def possible_member(cls, champion_key):
        return False

    @classmethod
    def team_tiers(cls, build, stats_at, text=''):
        out = []
        for tier, threshold in enumerate(sorted(set(build.trait(cls.KEY).thresholds)), start=1):
            stats = stats_at(tier)
            if stats is not None:
                out.append({'threshold': threshold, 'label': f'({threshold})', 'stats': stats, 'text': text})
        return out

def pct(v):
    return f'{round(v * 100, 1):g}%'
