from registry import register
from timing import ticks_up
from traits.base import BuildTrait

@register('trait')
class IonicSpark(BuildTrait):
    KEY = 'DA_IonicSpark19'
    display_name = 'Ionic Spark'
    team_trait = False
    GIFTS = ['1st (0 s)', '2nd (4 s)', '3rd (8 s)', 'None']
    ACTIONS = 99

    def __init__(self, level=0, params=0):
        super().__init__(level, params, phases=['preCombat'])

    @staticmethod
    def extraParameters():
        return {'Title': 'Gift', 'Min': 0, 'Max': len(IonicSpark.GIFTS) - 1, 'Default': 0, 'Options': IonicSpark.GIFTS, 'FromTier': 2}

    def performAbility(self, phase, time, champion, input_=0):
        tier = champion.trait_tier(self.KEY)
        if tier == 0 or not champion.has_trait(self.KEY):
            return input_
        period = champion.trait_value(self.KEY, 'LetterFrequency')
        letter = 1 + champion.trait_value(self.KEY, 'LetterASGain')
        for k in range(1, self.ACTIONS):
            champion.schedule_tick(champion.tick + ticks_up(k * period), lambda: champion.aspd.modify('MultiplyAdditive', letter))
        if tier >= 2 and self.GIFTS[self.params] != 'None':
            attack = champion.role.key.startswith('Attack')
            stat = champion.bonus_ad if attack else champion.ap
            gift = champion.trait_value(self.KEY, 'PersonalGiftAD' if attack else 'PersonalGiftAP')
            champion.schedule_tick(champion.tick + ticks_up(self.params * period), lambda: stat.modify('+', gift))
        return input_
IonicSpark.levels = [0] + IonicSpark.breakpoints()
