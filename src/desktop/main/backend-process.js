// The Python backend as a child process: find Python, start uvicorn on a free port, wait until
// it answers, and stop it gracefully (SIGTERM lets an unfinished recording be saved).
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');

const HEALTH_TIMEOUT_MS = 30_000;
const STOP_TIMEOUT_MS = 10_000;
const LOG_LINES = 40;

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

class BackendProcess {
  constructor(repoRoot) {
    this.repoRoot = repoRoot;
    this.child = null;
    this.exit = null; // { code, signal } once the process ended
    this.log = [];
    this.url = null;
  }

  findPython() {
    const candidates = [
      process.env.MIA_PYTHON,
      path.join(this.repoRoot, '.venv', 'bin', 'python'),
      path.join(this.repoRoot, '.venv', 'Scripts', 'python.exe'),
    ].filter(Boolean);
    return candidates.find((file) => fs.existsSync(file)) ?? 'python3';
  }

  keepLog(chunk) {
    this.log.push(...chunk.toString().split('\n').filter(Boolean));
    this.log = this.log.slice(-LOG_LINES);
  }

  get isRunning() {
    return this.child !== null && this.exit === null;
  }

  // Resolves with the backend URL once /api/v1/health answers.
  async start() {
    const port = await freePort();
    this.child = spawn(
      this.findPython(),
      ['-m', 'uvicorn', 'src.backend.main:app', '--host', '127.0.0.1', '--port', String(port)],
      { cwd: this.repoRoot, env: process.env, stdio: ['ignore', 'pipe', 'pipe'] },
    );
    this.child.stdout.on('data', (chunk) => this.keepLog(chunk));
    this.child.stderr.on('data', (chunk) => this.keepLog(chunk));
    this.child.once('error', (err) => {
      this.exit = { code: null, signal: null };
      this.keepLog(`Could not start Python: ${err.message}`);
    });
    this.child.once('exit', (code, signal) => {
      this.exit = { code, signal };
    });
    this.url = `http://127.0.0.1:${port}`;
    await this.waitHealthy();
    return this.url;
  }

  async waitHealthy() {
    const deadline = Date.now() + HEALTH_TIMEOUT_MS;
    while (Date.now() < deadline) {
      if (this.exit) throw new Error('The backend stopped while starting.');
      try {
        const res = await fetch(`${this.url}/api/v1/health`);
        if (res.ok) return;
      } catch {
        // not listening yet
      }
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    throw new Error('The backend did not answer in time.');
  }

  stop() {
    if (!this.isRunning) return Promise.resolve();
    return new Promise((resolve) => {
      const kill = setTimeout(() => this.child.kill('SIGKILL'), STOP_TIMEOUT_MS);
      this.child.once('exit', () => {
        clearTimeout(kill);
        resolve();
      });
      this.child.kill('SIGTERM');
    });
  }
}

module.exports = { BackendProcess };
