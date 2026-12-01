from registry import register
from traits.base import BuildTrait, pct

@register('trait')
class Prodigy(BuildTrait):
    KEY = 'DA_Prodigy19'
    display_name = 'Prodigy'
    team_trait = True

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.trait_tier(self.KEY) == 0:
            return
        regen = champion.trait_value(self.KEY, 'AllyBonusManaRegen')
        if champion.has_trait(self.KEY):
            regen += champion.trait_value(self.KEY, 'ProdigyBonusManaRegen')
        champion.manaRegen.modify('+', regen)

    @classmethod
    def team_card(cls, build):
        regen = build.trait(cls.KEY).row('AllyBonusManaRegen', col=1)
        return {'text': 'Your team gains Mana Regen.', 'rows': [{'stats': [[f'{regen:g}', 'ManaRegen']]}]}
Prodigy.levels = [0] + Prodigy.breakpoints()
