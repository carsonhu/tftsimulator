from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Illbeats(BuildTrait):
    KEY = 'DA_Illbeats19'
    display_name = 'Illbeats'
    TABLE = 'CT_Illbeats19_PercentAtEachTick'
    MIXES = ['All AD', 'All AP', 'Split AD/AP', 'No AD/AP', 'Half AD/half HP', 'Half AP/half HP']

    @staticmethod
    def extraParameters():
        return {'Title': 'Mix', 'Min': 0, 'Max': len(Illbeats.MIXES) - 1, 'Default': 0, 'Options': Illbeats.MIXES}

    def ticks(self, champion):
        total = int(champion.trait_value(self.KEY, 'Remix'))
        cap = int(champion.trait_value(self.KEY, 'MaxRemixPerChannel'))
        mix = self.MIXES[self.params]
        half = min(cap, (total + 1) // 2)
        other = min(cap, total - half)
        if mix == 'All AD':
            return (min(cap, total), 0, 0)
        if mix == 'All AP':
            return (0, min(cap, total), 0)
        if mix == 'Split AD/AP':
            return (half, other, 0)
        if mix == 'Half AD/half HP':
            return (half, 0, other)
        if mix == 'Half AP/half HP':
            return (0, half, other)
        return (0, 0, 0)

    def channel_value(self, champion, row, n):
        from build_champion import curve_at
        pts = champion.build.trait(self.KEY).table_row(self.TABLE, row)
        total = sum((curve_at(pts, i, 'Linear') for i in range(1, n + 1)))
        return total * champion.trait_value(self.KEY, 'StatMult')

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        member = champion.has_trait(self.KEY)
        share = 1 if member else champion.trait_value(self.KEY, 'SelflessStatMult')
        ad, ap, hp = self.ticks(champion)
        champion.bonus_ad.modify('+', self.channel_value(champion, 'PercentAD', ad) * share)
        champion.ap.modify('+', self.channel_value(champion, 'PercentAP', ap) * share)
        if hp:
            champion.hp.modify('MultiplyAdditive', 1 + self.channel_value(champion, 'PercentHealth', hp) * share)

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)

        def at(i):
            return [[f'{t.row('Remix', col=i):g}', None]]
        rows = cls.team_tiers(build, at, 'Decibels')
        for i, row in enumerate(rows, start=1):
            if t.row('StatMult', col=i) != 1:
                row['text'] += f', the mix x{t.row('StatMult', col=i):g}'
        return {'text': f"Your team gains {pct(t.row('SelflessStatMult', col=1))} of the mix's AD, AP and HP.", 'rows': rows}
Illbeats.levels = [0] + Illbeats.breakpoints()
