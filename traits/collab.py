from registry import register
from events import DAMAGE_POST, UNIT
from traits.base import BuildTrait
from traits.collab_lineups import MEMBERS

@register('trait')
class Collab(BuildTrait):
    KEY = 'DA_Collab19'
    display_name = 'Collab'
    LISTENS = {DAMAGE_POST: frozenset((UNIT,))}

    @classmethod
    def possible_member(cls, champion_key):
        return champion_key in MEMBERS

    def _member(self, champion):
        return champion.trait_tier(self.KEY) > 0 and (champion.has_trait(self.KEY) or self.possible_member(champion.KEY))

    def performAbility(self, phase, time, champion, input_=0):
        if not self._member(champion) or getattr(champion, 'collab_inspired', False) or (not input_.amount):
            return input_
        champion.collab_instances = getattr(champion, 'collab_instances', 0) + 1
        if champion.collab_instances >= champion.trait_value(self.KEY, 'CollabDamageInstancesToTrigger'):
            champion.collab_inspired = True
            bonus = champion.trait_value(self.KEY, 'CollabInspiredADAP')
            champion.ap.modify('+', bonus)
            champion.bonus_ad.modify('+', bonus)
        return input_
Collab.levels = [0] + Collab.breakpoints()
