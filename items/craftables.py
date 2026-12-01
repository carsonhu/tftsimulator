from buildstore import BuildDataError
from registry import register
from items.base import BuildItem, StackingItem, apply_modifier, item_name, item_stats
from effects import ActiveEffect, apply_effect, last_tick
from events import CRIT, IS_ATTACK, LAUNCH
from items.debuffs import DebuffItem, apply_shred, debuff_value

@register('craftable')
class Deathblade(BuildItem):
    KEY = 'DA_Deathblade'
    STATS = ('GE_Deathblade',)
    display_name = item_name(KEY)

@register('craftable')
class RabadonsDeathcap(BuildItem):
    KEY = 'DA_RabadonsDeathcap'
    STATS = ('GE_RabadonsDeathcap_Stats',)
    display_name = item_name(KEY)

@register('craftable')
class InfinityEdge(BuildItem):
    KEY = 'DA_InfinityEdge'
    STATS = ('GE_InfinityEdge',)
    display_name = item_name(KEY)

@register('craftable')
class JeweledGauntlet(BuildItem):
    KEY = 'DA_JeweledGauntlet'
    STATS = ('GE_JeweledGauntlet',)
    display_name = item_name(KEY)

@register('craftable')
class SpearOfShojin(BuildItem):
    KEY = 'DA_SpearOfShojin'
    STATS = ('GE_SpearOfShojin',)
    display_name = item_name(KEY)

@register('craftable')
class GuinsoosRageblade(StackingItem):
    KEY = 'DA_GuinsoosRageblade'
    STATS = ('GE_GuinsoosRageblade_Base',)
    PERIOD_SECONDS = 1.0
    display_name = item_name(KEY)

    def per_stack(self, champion):
        stack, _ = self.script_modifier(champion, self.ga_param(champion, 'GA_GuinsoosRageblade', 'ItemStackGE'), 'Stack', '+')
        coef, scale = self.script_modifier(champion, 'GE_GuinsoosRageblade_StackingAS', 'AttackSpeed', 'MultiplyAdditive')
        if scale != 'Stack':
            raise BuildDataError(f'{self.KEY}: StackingAS no longer scales with Stack ({scale})')
        self.stack_modifier(champion, 'AttackSpeed', 'MultiplyAdditive', 1 + coef * stack * self.next_k)

@register('craftable')
class Quicksilver(StackingItem):
    KEY = 'DA_Quicksilver'
    STATS = ('GE_Quicksilver_Stats',)
    MAX_ACTIONS = 99
    display_name = item_name(KEY)

    def period_seconds(self, champion):
        return self.row(champion, self.ga_param(champion, 'GA_Quicksilver', 'FrequencyCurveTable'))

    def per_stack(self, champion):
        if self.next_k > self.MAX_ACTIONS:
            return
        v, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_Quicksilver', 'QuicksilverStackingEffect'), 'AttackSpeed', 'MultiplyAdditive')
        if scale is not None:
            raise BuildDataError(f'{self.KEY}: StacksToAttackSpeed is no longer a plain number ({scale})')
        champion.aspd.modify('MultiplyAdditive', v)

@register('craftable')
class TitansResolve(BuildItem):
    KEY = 'DA_TitansResolve'
    STATS = ('GE_TitansResolve_Stats',)
    display_name = item_name(KEY)
    LISTENS = {LAUNCH: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat'])
        self.stacks = 0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.stacks = 0
        elif phase == LAUNCH and self.stacks < self.row(champion, 'MaxStacks'):
            self.stacks += 1
            for attr in ('AttackDamage', 'AbilityPower'):
                coef, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_TitansResolve', 'StackingStatsGE'), attr, '+')
                if scale != 'Stack':
                    raise BuildDataError(f'{self.KEY}: StackingStats {attr} no longer scales with Stack ({scale})')
                self.stack_modifier(champion, attr, '+', coef * self.stacks)
        return input_

@register('craftable')
class ArchangelsStaff(StackingItem):
    KEY = 'DA_ArchangelsStaff'
    STATS = ('GE_ArchangelsStaff_Stats',)
    display_name = item_name(KEY)

    def period_seconds(self, champion):
        return self.row(champion, self.ga_param(champion, 'GA_ArchangelsStaff_RampingStats', 'FrequencyCurveRow'))

    def per_stack(self, champion):
        stack, _ = self.script_modifier(champion, self.ga_param(champion, 'GA_ArchangelsStaff_RampingStats', 'RampingStatGE'), 'Stack', '+')
        coef, scale = self.script_modifier(champion, 'GE_ArchangelsStaff_StackToAP', 'AbilityPower', '+')
        if scale != 'Stack':
            raise BuildDataError(f'{self.KEY}: StackToAP no longer scales with Stack ({scale})')
        self.stack_modifier(champion, 'AbilityPower', '+', coef * stack * self.next_k)

@register('craftable')
class BlueBuff(BuildItem):
    KEY = 'DA_BlueBuff'
    STATS = ('GE_BlueBuff_Stats',)
    display_name = item_name(KEY)

    def __init__(self):
        super().__init__(phases=['preCombat'])

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            champion.addMana(self.script_mana(champion, self.ga_param(champion, 'GA_BlueBuff', 'CombatStartManaGain')))
        return input_

@register('craftable')
class Bloodthirster(BuildItem):
    KEY = 'DA_Bloodthirster'
    STATS = ('GE_Bloodthirster_Stats',)
    display_name = item_name(KEY)

@register('craftable')
class EdgeOfNight(BuildItem):
    KEY = 'DA_EdgeOfNight'
    STATS = ('GE_EdgeOfNight_Stats',)
    display_name = item_name(KEY)

@register('craftable')
class SteraksGage(BuildItem):
    KEY = 'DA_SteraksGage'
    STATS = ('GE_SteraksGage_Stats',)
    display_name = item_name(KEY)

@register('craftable')
class HextechGunblade(BuildItem):
    KEY = 'DA_HextechGunblade'
    STATS = ('GE_HextechGunblade_Stats',)
    display_name = item_name(KEY)

@register('craftable')
class HandOfJustice(BuildItem):
    KEY = 'DA_HandOfJustice'
    STATS = ('GE_HandOfJustice_Stats',)
    display_name = item_name(KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        for attr in ('AttackDamage', 'AbilityPower'):
            v, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_HandOfJustice', 'AboveThresholdGE'), attr, '+')
            if scale is not None:
                raise BuildDataError(f'{self.KEY}: HighHealthEffect {attr} is not a plain number ({scale})')
            champion.attribute(attr).modify('+', v)

@register('craftable')
class AdaptiveHelm(BuildItem):
    KEY = 'DA_AdaptiveHelm'
    STATS = ('GE_AdaptiveHelm_Stats',)
    display_name = item_name(KEY)

    def applyStats(self, champion):
        super().applyStats(champion)
        if champion.role.archetype in ('Tank', 'Fighter'):
            return
        entry = self.build_entry(champion)
        if any((r['ga'] == 'GA_AdaptiveHelm' for r in entry.d.get('ability_refs') or [])):
            for attr in ('AttackDamage', 'AbilityPower'):
                v, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_AdaptiveHelm', 'OtherRolesGE'), attr, '+')
                if scale is not None:
                    raise BuildDataError(f'{self.KEY}: OtherRoles {attr} is not a plain number ({scale})')
                champion.attribute(attr).modify('+', v)
            return
        others = [e['effect'] for e in entry.d.get('effects') or [] if '_OtherRoles' in e['effect']]
        if len(others) != 1:
            raise BuildDataError(f'{self.KEY}: neither GA_AdaptiveHelm nor one OtherRoles effect in build {entry.build.version}')
        mods, _ = item_stats(entry, others)
        if sorted((m[0] for m in mods)) != ['AbilityPower', 'AttackDamage'] or any((m[1] != '+' for m in mods)):
            raise BuildDataError(f'{self.KEY}: {others[0]} is not AD + AP as before: {mods}')
        for attr, op, value, _, channel in mods:
            apply_modifier(champion, attr, op, value, channel)

@register('craftable')
class GiantSlayer(BuildItem):
    KEY = 'DA_GiantSlayer'
    STATS = ('GE_GiantSlayer_Stats',)
    display_name = item_name(KEY) + ' (vs Tank)'
    VS_TANK = True

    def applyStats(self, champion):
        super().applyStats(champion)
        if self.VS_TANK:
            v, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_GiantSlayer', 'OutgoingDamageMultHolder'), 'OutgoingDamageMultiplier', '+')
            if scale is not None:
                raise BuildDataError(f'{self.KEY}: ConditionalAmp is not a plain number ({scale})')
            champion.dmgMultiplier.modify('+', v)

@register('craftable')
class GiantSlayerNoTank(GiantSlayer):
    display_name = item_name(GiantSlayer.KEY) + ' (vs non-Tank)'
    VS_TANK = False

@register('craftable')
class KrakensFury(BuildItem):
    KEY = 'DA_KrakensFury'
    STATS = ('GE_KrakensFury_Stats',)
    display_name = item_name(KEY)
    LISTENS = {LAUNCH: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat'])
        self.stacks = 0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.stacks = 0
        elif phase == LAUNCH and self.stacks < self.row(champion, 'MaxStacks'):
            self.stacks += 1
            stack2, _ = self.script_modifier(champion, self.ga_param(champion, 'GA_KrakensFury', 'ItemStackGE'), 'Stack2', '+')
            coef, scale = self.script_modifier(champion, 'GE_KrakensFury_StackingAD', 'AttackDamage', '+')
            if scale != 'Stack2':
                raise BuildDataError(f'{self.KEY}: StackingAD no longer scales with Stack2 ({scale})')
            self.stack_modifier(champion, 'AttackDamage', '+', coef * stack2 * self.stacks)
            if self.stacks == self.row(champion, 'MaxStacks'):
                champion.aspd.modify('MultiplyAdditive', 1 + self.row(champion, 'Bonus_AS'))
        return input_

@register('craftable')
class NashorsTooth(BuildItem):
    KEY = 'DA_NashorsTooth'
    STATS = ('GE_NashorsTooth_Stats',)
    display_name = item_name(KEY)
    LISTENS = {CRIT: frozenset((IS_ATTACK,))}

    def performAbility(self, phase, time, champion, input_=0):
        if phase == CRIT:
            champion.addMana(self.script_mana(champion, self.ga_param(champion, 'GA_NashorsTooth', 'UpgradeHandler')))
        return input_

@register('craftable')
class StrikersFlail(BuildItem):
    KEY = 'DA_StrikersFlail'
    STATS = ('GE_StrikersFlail_Stats',)
    display_name = item_name(KEY)
    LISTENS = {CRIT: frozenset()}

    def __init__(self):
        super().__init__(phases=['preCombat'])
        self.slot = 0

    def performAbility(self, phase, time, champion, input_=0):
        if phase == 'preCombat':
            self.slot = 0
        elif phase == CRIT:
            amp, scale = self.script_modifier(champion, self.ga_param(champion, 'GA_StrikersFlail', 'BuffGE'), 'OutgoingDamageMultiplier', '+')
            if scale is not None:
                raise BuildDataError(f'{self.KEY}: the buff is not a plain number ({scale})')
            buff = ActiveEffect(f'StrikersFlail {id(self)} {self.slot}', [('dmgMultiplier', '+', amp, 1)])
            apply_effect(champion, buff, champion.tick, last_tick(champion.tick, self.row(champion, 'BuffDuration')))
            self.slot = (self.slot + 1) % int(self.row(champion, 'MaxStacks'))
        return input_

@register('craftable')
class LastWhisper(DebuffItem):
    KEY = 'DA_LastWhisper'
    STATS = ('GE_LastWhisper_Stats',)
    GA = 'GA_LastWhisper'
    LEVEL_PARAM, DURATION_PARAM = ('SunderPercentCurve', 'DurationCurve')
    display_name = item_name(KEY)

    def debuff(self, champion, target, time, level, duration):
        op, channel = self.script_rule(champion, 'GE_ArmorSunder', 'Armor')
        sunder = ActiveEffect('Sunder', [('armor', op, debuff_value(champion, 'ShredSunderChill', level), channel)])
        apply_effect(target, sunder, champion.tick, last_tick(champion.tick, duration))

@register('craftable')
class VoidStaff(DebuffItem):
    KEY = 'DA_VoidStaff'
    STATS = ('GE_VoidStaff_Stats',)
    GA = 'GA_VoidStaff'
    LEVEL_PARAM, DURATION_PARAM = ('ShredPercentCurve', 'ShredDurationCurve')
    display_name = item_name(KEY)

    def debuff(self, champion, target, time, level, duration):
        apply_shred(champion, target, level, duration)
NO_BURN = ' (no burn)'

@register('craftable')
class Morellonomicon(BuildItem):
    KEY = 'DA_Morellonomicon'
    STATS = ('GE_Morellonomicon',)
    display_name = item_name(KEY) + NO_BURN

@register('craftable')
class RedBuff(BuildItem):
    KEY = 'DA_RedBuff'
    STATS = ('GE_RedBuff',)
    display_name = item_name(KEY) + NO_BURN
