// Electron entry: starts the Python backend (or uses MIA_BACKEND_URL), serves the renderer at
// app://documeet (or the Vite dev server with --dev) and opens the window.
const { app, ipcMain, systemPreferences } = require('electron');
const path = require('node:path');

const { BackendProcess } = require('./backend-process');
const { APP_ORIGIN, registerScheme, serveDirectory } = require('./protocol');
const { createMainWindow } = require('./window');

const REPO_ROOT = path.resolve(__dirname, '..', '..', '..');
const RENDERER_DIST = path.join(__dirname, '..', 'renderer', 'dist');
const DEV = process.argv.includes('--dev');

const backend = new BackendProcess(REPO_ROOT);
let backendUrl = process.env.MIA_BACKEND_URL ?? null; // an already running backend, e.g. Docker
let rendererOrigin = APP_ORIGIN;
let devServer = null;
let window = null;
let quitting = false;

registerScheme();
ipcMain.on('documeet:backend-url', (event) => {
  event.returnValue = backendUrl;
});

async function startRenderer() {
  if (!DEV) {
    serveDirectory(RENDERER_DIST);
    return;
  }
  // Vite runs inside this process in dev mode, so one command starts everything.
  const { createServer } = await import('vite');
  devServer = await createServer({ configFile: path.join(__dirname, '..', 'vite.config.mjs') });
  await devServer.listen();
  rendererOrigin = new URL(devServer.resolvedUrls.local[0]).origin;
}

async function askMicrophone() {
  // The Python child records, but macOS asks on behalf of the app that started it, so ask here once.
  if (process.platform !== 'darwin') return;
  if (systemPreferences.getMediaAccessStatus('microphone') === 'not-determined') {
    await systemPreferences.askForMediaAccess('microphone');
  }
}

function showError(message) {
  const query = new URLSearchParams({ message, log: backend.log.join('\n') });
  window?.loadURL(`${rendererOrigin}/error.html?${query}`);
}

async function boot() {
  await startRenderer();
  window = createMainWindow(rendererOrigin);
  window.on('closed', () => {
    window = null;
  });
  window.loadURL(`${rendererOrigin}/loading.html`);
  try {
    await askMicrophone();
    backendUrl ??= await backend.start();
    window?.loadURL(`${rendererOrigin}/index.html`);
  } catch (err) {
    showError(err.message);
  }
}

// Ctrl+C in the terminal or a kill must take the same graceful path as Cmd+Q.
for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(signal, () => app.quit());

// Two apps would fight over one microphone and one backend.
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!window) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.whenReady().then(boot);
  app.on('window-all-closed', () => app.quit());
  app.on('activate', () => {
    if (!window && backendUrl) {
      window = createMainWindow(rendererOrigin);
      window.loadURL(`${rendererOrigin}/index.html`);
    }
  });
  app.on('before-quit', (event) => {
    if (quitting) return;
    event.preventDefault();
    quitting = true;
    Promise.all([backend.stop(), devServer?.close()]).finally(() => app.quit());
  });
}
