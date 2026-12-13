from kit import Action, Field, Plugin, done
import urllib.request
def go(a, out):
    return done('x')
PLUGIN = Plugin('net-undeclared', 'x', 'g', 'b', [Action('go', 'go', [], go)])
