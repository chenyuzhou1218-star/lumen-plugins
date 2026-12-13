from kit import Action, Field, Plugin, done

def setup(out):
    return {}
def go(a, out):
    return done('x')
PLUGIN = Plugin('changes-undeclared', 'x', 'g', 'b', [Action('go', 'go', [], go, sample={'_setup': setup}, changes=True)])
