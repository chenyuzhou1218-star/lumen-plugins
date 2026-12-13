from kit import Action, Field, Plugin, done
import os
def go(a, out):
    os.system('echo hi')
    return done('x')
PLUGIN = Plugin('runs-programs', 'x', 'g', 'b', [Action('go', 'go', [], go)])
