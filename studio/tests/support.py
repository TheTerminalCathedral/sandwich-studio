"""Shared test helpers: isolated project copies, a real service subprocess, HTTP client."""
import http.client, json, os, re, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path

PRODUCT = Path(__file__).resolve().parents[1]
EXAMPLE = PRODUCT / 'examples' / 'synthetic-project'
PY = sys.executable


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def project_copy(tmp):
    dest = Path(tmp) / 'demo project'
    shutil.copytree(EXAMPLE, dest)
    return dest


class Service:
    def __init__(self, project, port=None, env=None, product=PRODUCT):
        self.project = Path(project); self.port = port or free_port(); self.product = Path(product)
        self.env = dict(os.environ, **(env or {})); self.env.pop('SANDWICH_STUDIO_PROJECT', None); self.proc = None; self.token = None

    def start(self, timeout=120):
        self.proc = subprocess.Popen([PY, '-m', 'sandwich_lettering', '--project', str(self.project), '--port', str(self.port)],
                                     cwd=str(self.product), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError('service exited: ' + self.proc.stderr.read().decode('utf-8', 'replace'))
            try:
                status, body = self.get('/')
                if status == 200:
                    self.token = re.search(r"LOCAL_SESSION='([0-9a-f]+)'", body.decode()).group(1); return self
            except OSError:
                time.sleep(.3)
        raise RuntimeError('service did not start')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate(); self.proc.wait(30)
        for stream in (self.proc.stdout, self.proc.stderr):
            stream.close()

    def _conn(self):
        return http.client.HTTPConnection('127.0.0.1', self.port, timeout=120)

    def get(self, path, host=None):
        c = self._conn(); c.request('GET', path, headers={'Host': host or f'127.0.0.1:{self.port}'}); r = c.getresponse(); data = r.read(); c.close(); return r.status, data

    def state(self):
        status, body = self.get('/api/state'); assert status == 200, body; return json.loads(body)

    def command(self, q):
        """Agent channel. Tests never forge the browser-only HUMAN channel headers."""
        from sandwich_lettering.project import place
        c = self._conn(); data = json.dumps({'binding': place(self.project, json.loads((self.project / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id']), **q} if isinstance(q, dict) else q).encode()
        c.request('POST', '/api/command', body=data, headers={'Host': f'127.0.0.1:{self.port}', 'X-Session': self.token, 'Content-Type': 'application/json', 'Content-Length': str(len(data))})
        r = c.getresponse(); out = json.loads(r.read()); c.close(); return r.status, out


def run_start_failure(project, env=None, product=PRODUCT, args=None):
    e = dict(os.environ, **(env or {})); e.pop('SANDWICH_STUDIO_PROJECT', None)
    cmd = [PY, '-m', 'sandwich_lettering', '--port', str(free_port())] + (['--project', str(project)] if project else []) + (args or [])
    done = subprocess.run(cmd, cwd=str(product), env=e, capture_output=True, timeout=180)
    return done.returncode, done.stderr.decode('utf-8', 'replace')
