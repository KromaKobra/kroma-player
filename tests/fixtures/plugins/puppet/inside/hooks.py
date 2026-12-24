puppet = None
window = None


def advance(original, self, *args, **kwargs):
    result = original(self, *args, **kwargs)
    if puppet is not None:
        puppet.jump()
    return result
