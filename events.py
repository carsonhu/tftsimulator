LAUNCH = 'Combat.Event.LaunchAttack'
ONHIT_PRE = 'OnHit.PreApply'
CRIT = 'Crit'
DAMAGE_PRE = 'DealDamage.PreMitigation'
DAMAGE_POST = 'DealDamage.PostApply'
ONHIT_AFTER = 'OnHit.After'
UNIT = 'Damage.Source.Unit'
ITEM = 'Damage.Source.Item'
AUGMENT = 'Damage.Source.Augment'
TRAIT = 'Damage.Source.Trait'
IS_ATTACK = 'AppliesOnHit.IsAttack'
ON_HIT = 'OnHitDamage'
ON_SPELL = 'AppliesOnSpell'
RICOCHET = 'Trickshot.Ricochet'
SIMULATED = 'Combat.Event.LaunchAttack.SimulateTriggersOnly'
TYPES = {'physical': 'Damage.Type.Physical', 'magical': 'Damage.Type.Magic', 'true': 'Damage.Type.True'}

class CombatEvent(object):
    __slots__ = ('source', 'target', 'amount', 'dtype', 'tags', 'time', 'effectiveness')

    def __init__(self, source, target=None, amount=None, dtype=None, tags=frozenset(), time=0.0, effectiveness=1.0):
        self.source = source
        self.target = target
        self.amount = amount
        self.dtype = dtype
        self.tags = tags
        self.time = time
        self.effectiveness = effectiveness

def damage_tags(dtype, *tags):
    return frozenset((TYPES[dtype],) + tags)
