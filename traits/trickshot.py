from registry import register
from stats import Attack
from timing import TPS, projectile_ticks
from events import IS_ATTACK, ON_HIT, ON_SPELL, ONHIT_AFTER, ONHIT_PRE, RICOCHET, UNIT, CombatEvent, damage_tags
from traits.base import BuildTrait

@register('trait')
class Trickshot(BuildTrait):
    KEY = 'DA_Trickshot19'
    display_name = 'Trickshot'
    LISTENS = {ONHIT_PRE: frozenset((IS_ATTACK,))}

    def performAbility(self, phase, time, champion, input_=0):
        if not champion.has_trait(self.KEY) or champion.trait_tier(self.KEY) == 0:
            return input_
        if ON_SPELL in input_.tags:
            return input_
        n = int(champion.trait_value(self.KEY, 'NumRichochets'))
        r = champion.trait_value(self.KEY, 'RichochetDamage')
        target, hit, at = (input_.target, [input_.target], champion.tick)
        for k in range(1, n + 1):
            previous, departs = (target, at)
            target, hexes = champion.ricochet(target, hit)
            hit.append(target)
            at += projectile_ticks(champion.timing.proj_speed, hexes)

            def ricochet(k=k, target=target):
                eff = r ** k
                attack = Attack(opponents=[target], scaling=lambda level, baseAD, AD, AP: baseAD * AD * eff, canCrit=True, canOnHit=True, attackType='physical', numTargets=1, regularAuto=False, effectiveness=eff)
                now = champion.tick / TPS
                champion.doAttack(attack, champion.items, now)
                champion.emit(ONHIT_AFTER, CombatEvent(champion, target, tags=damage_tags('physical', UNIT, RICOCHET, ON_HIT), time=now, effectiveness=eff), champion.items)
            champion.fly(departs, at - departs, target, ricochet, source=previous, name='ricochet')
        return input_
Trickshot.levels = [0] + Trickshot.breakpoints()
