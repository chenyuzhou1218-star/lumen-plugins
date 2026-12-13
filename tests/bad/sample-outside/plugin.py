from kit import Action, Field, Plugin, done

def go(a, out):
    return done('x')
PLUGIN = Plugin('sample-outside', 'x', 'g', 'b', [Action('go', 'go', [Field('folder', 'f', 'folder')], go, sample={'folder': 'C:/'})])
