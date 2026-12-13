from kit import Action, Field, Plugin, done

def go(a, out):
    tmp = out / 'tmp.txt'
    tmp.write_text('x')
    (out / 'tmp.txt').unlink()
    return done('cleaned up')
PLUGIN = Plugin('deletes-own-output', 'x', 'g', 'b', [Action('go', 'go', [], go)])
