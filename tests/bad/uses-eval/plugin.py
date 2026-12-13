from kit import Action, Field, Plugin, done

def go(a, out):
    return done(str(eval('1+1')))
PLUGIN = Plugin('uses-eval', 'x', 'g', 'b', [Action('go', 'go', [], go)])
