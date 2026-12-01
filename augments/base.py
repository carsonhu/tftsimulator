from buildstore import BuildDataError, load_build
from traits.base import Buff

class BuildAugment(Buff):
    KEY = None
    levels = [1]

    def __init__(self, level=1, params=0, phases=None):
        super().__init__(self.display_name, level, params, phases=phases)

    def value(self, champion, row):
        build = getattr(champion, 'build', None) or load_build()
        pts = build.augment(self.KEY).row(row)
        if not pts or len({v for t, v in pts}) != 1:
            raise BuildDataError(f'{self.KEY}: row {row!r} is not a single value in build {build.version}')
        return pts[0][1]

    def applyStats(self, champion):
        if self.level:
            self.stats(champion)

    def stats(self, champion):
        pass

    def performAbility(self, phase, time, champion, input_=0):
        return input_
