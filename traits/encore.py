from registry import register
from traits.base import BuildTrait

@register('trait')
class Encore(BuildTrait):
    KEY = 'DA_Encore19'
    display_name = 'Encore'
Encore.levels = [0] + Encore.breakpoints()
