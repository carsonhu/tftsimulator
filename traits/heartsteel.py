from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Heartsteel(BuildTrait):
    KEY = 'DA_Heartsteel19'
    display_name = 'Heartsteel'
    MEMBERS = [('Kayn', 'DA_Kayn19', 'KaynAD', 'AttackDamage', '+'), ('Alune', 'DA_Alune19', 'AluneAP', 'AbilityPower', '+'), ('Aphelios', 'DA_Aphelios19', 'ApheliosAS', 'AttackSpeed', 'MultiplyAdditive'), ('Ezreal', 'DA_Ezreal19', 'EzrealCritChance', 'CritChance', '+')]
    BIAS = len(MEMBERS)
    STAN_PLAIN = ('EzrealCritChance',)

    @staticmethod
    def extraParameters():
        names = [m[0] for m in Heartsteel.MEMBERS] + ['Bias']
        return {'Title': 'Fielded', 'Min': 0, 'Max': 2 ** len(names) - 1, 'Default': 0, 'Flags': names, 'TeamFlags': len(Heartsteel.MEMBERS), 'FlagKeys': [m[1] for m in Heartsteel.MEMBERS] + [None]}

    def active_for(self, champion):
        if not self.level:
            return False
        member = champion.has_trait(self.KEY)
        return member or bool(int(self.params or 0) & (1 << len(self.MEMBERS)) - 1)

    def applyStats(self, champion):
        if getattr(champion, 'trait_tiers', None) is None:
            champion.trait_tiers = {}
        champion.trait_tiers[self.KEY] = sum((1 for t in self.levels[1:] if self.level >= t))
        tier = champion.trait_tier(self.KEY)
        champion.heartsteel_bias = False
        if tier == 0:
            return
        member = champion.has_trait(self.KEY)
        stan = champion.trait_value(self.KEY, 'StanPercentIncrease') if member else 0
        fielded = [m for bit, m in enumerate(self.MEMBERS) if self.params >> bit & 1 or getattr(champion, 'KEY', None) == m[1]]
        bias = member and tier >= 2 and bool(self.params >> self.BIAS & 1)
        extra = sum((i.heartsteel_extra(champion, bias, len(fielded)) for i in getattr(champion, 'items', None) or [] if getattr(i, 'level', 0) and hasattr(i, 'heartsteel_extra')))
        for name, key, row, attr, op in fielded:
            base = champion.trait_value(self.KEY, row)
            stan_part = (1 if stan else 0) if row in self.STAN_PLAIN else stan
            v = base * (1 + stan_part + extra)
            champion.attribute(attr).modify(op, 1 + v if op == 'MultiplyAdditive' else v)
        champion.heartsteel_bias = member and tier >= 2 and bool(self.params >> self.BIAS & 1)
        emblem = next((i for i in getattr(champion, 'items', ()) if getattr(i, 'KEY', None) == 'DA_Heartsteel19_Emblem'), None)
        if emblem is not None and champion.heartsteel_bias:
            share = emblem.row(champion, 'BiasStatPercentage')
            for name, key, row, attr, op in self.MEMBERS:
                v = champion.trait_value(self.KEY, row) * share
                champion.attribute(attr).modify(op, 1 + v if op == 'MultiplyAdditive' else v)
    SWEEP_LEVELS = (0, 3, 7)
    BIAS_LEVEL = 3
    BAR_LEVELS = (3, 7)

    @classmethod
    def sweep_rows(cls, level, params, member, champ_key=None):
        params = int(params or 0)
        name = cls.display_name
        rows = []
        if member:
            rows += [(lvl, params, f'{name} {lvl}') for lvl in cls.SWEEP_LEVELS if lvl != level]
            bias_at = level if level >= cls.BIAS_LEVEL else cls.BIAS_LEVEL
            flipped = params ^ 1 << cls.BIAS
            rows.append((bias_at, flipped, f'{name} {bias_at} ({('Bias' if flipped >> cls.BIAS & 1 else 'No Bias')})'))
        member_level = level or next((lvl for lvl in cls.levels if lvl))
        for bit, (unit, key, *_rest) in enumerate(cls.MEMBERS):
            if key == champ_key:
                continue
            flipped = params ^ 1 << bit
            sign = '+' if flipped >> bit & 1 else '-'
            label = f'{name} {member_level} ({sign}{unit})' if member else f'{name} ({sign}{unit})'
            rows.append((member_level if member else level or member_level, flipped, label))
        return rows

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)
        tags = {'AttackDamage': 'AD', 'AbilityPower': 'AP', 'AttackSpeed': 'AS', 'CritChance': 'CritChance'}
        return {'text': 'Each Heartsteel member you field grants your team a bonus (once, however many copies):', 'rows': [{'label': f'{name}:', 'stats': [[pct(t.row(row, col=1)), tags[attr]]]} for name, key, row, attr, op in cls.MEMBERS]}
Heartsteel.levels = [0] + sorted(set(Heartsteel.breakpoints()))
