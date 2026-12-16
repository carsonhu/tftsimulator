from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Jazz(BuildTrait):
    KEY = 'DA_Jazz19'
    display_name = 'Jazz'
    TIER_TAGS = ('Health', 'DamageAmp')
    team_trait = True
    CHAMPION_BONUS_TIER = 3

    @staticmethod
    def extraParameters():
        return {'Title': 'Active traits', 'Min': 1, 'Max': 15, 'Default': 5}

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        n = int(self.params or 5)
        amp = champion.trait_value(self.KEY, 'JazzDamageAmp') * n
        champion.dmgMultiplier.modify('+', amp)
        rows = champion.build.trait(self.KEY).d.get('rows') or {}
        if champion.trait_tier(self.KEY) >= self.CHAMPION_BONUS_TIER and 'JazzChampionBonus' in rows and champion.has_trait(self.KEY):
            champion.dmgMultiplier.modify('+', champion.trait_value(self.KEY, 'JazzChampionBonus') * amp)

    @classmethod
    def team_card(cls, build):
        t = build.trait(cls.KEY)
        return {'text': 'For each active trait (except uniques), your team gains Damage Amp and Health.', 'rows': cls.team_tiers(build, lambda i: [[pct(t.row('JazzDamageAmp', col=i)), 'DamageAmp'], [pct(t.row('JazzHealthPercent', col=i)), 'Health']], 'per trait')}
Jazz.levels = [0] + Jazz.breakpoints()
