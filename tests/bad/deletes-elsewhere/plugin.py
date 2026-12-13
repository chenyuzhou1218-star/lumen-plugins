from kit import Action, Field, Plugin, done
import shutil
def go(a, out):
    shutil.rmtree(a.get('folder') or 'nothing-here', ignore_errors=True)
    return done('x')
PLUGIN = Plugin('deletes-elsewhere', 'x', 'g', 'b', [Action('go', 'go', [Field('folder', 'f')], go)])
