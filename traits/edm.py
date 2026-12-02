from registry import register
from traits.base import BuildTrait

@register('trait')
class EDM(BuildTrait):
    KEY = 'DA_EDM19'
    display_name = 'EDM'
EDM.levels = [0] + EDM.breakpoints()
