from kit import Action, Field, Plugin, done

def go(a, out):
    return done('x')
PLUGIN = Plugin('another-id', 'x', 'g', 'b', [Action('go', 'go', [], go)])
