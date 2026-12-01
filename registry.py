REGISTRIES = {kind: [] for kind in ('craftable', 'radiant', 'artifact', 'emblem', 'trait', 'augment')}

def register(kind):
    names = REGISTRIES[kind]

    def add(cls):
        assert cls.__name__ not in names, f'{cls.__name__} registered twice as {kind}'
        names.append(cls.__name__)
        return cls
    return add
