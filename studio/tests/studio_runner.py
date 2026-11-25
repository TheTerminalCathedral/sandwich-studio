"""TEST ONLY: the real Studio, with the window on the desktop replaced by a file: the last line YES or NO is the answer,
and every question asked is appended to a log beside it. It works only on throw-away projects in the temporary folder and
marks every decision as TEST_ONLY."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sandwich_lettering import native
from sandwich_studio import decisions, server
where = Path(sys.argv[1])
if not Path(sys.argv[sys.argv.index('--project') + 1]).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()): sys.exit('TEST_ONLY: temporary projects only')
decisions.ATTESTATION = 'TEST_ONLY_SIMULATED_WINDOW'
def window(text):
    with open(where.with_suffix('.log'), 'a', encoding='utf-8') as f: f.write(text + '\n=====\n')
    return where.is_file() and where.read_text().strip() == 'YES'
native.MUTEX = f'Local\\SandwichStudioTest{__import__("os").getpid()}'; native.window = window; native.LAST_NO = type('Never', (), {'__getitem__': lambda s, i: 0.0, '__setitem__': lambda s, i, v: None})()
sys.argv = ['sandwich_studio', *sys.argv[2:]]
if __name__ == '__main__': sys.exit(server.main())
