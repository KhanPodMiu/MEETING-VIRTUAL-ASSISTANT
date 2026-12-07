const { BrowserWindow, shell } = require('electron');
const path = require('node:path');

// Space for the macOS window buttons; the UI reads it as CSS variables and is unchanged elsewhere.
// !important: the page declares 0px defaults in its own stylesheet, which would otherwise win by order.
const TITLEBAR_CSS = ':root { --titlebar-h: 38px !important; --traffic-w: 84px !important; }';

// Only the app itself may load in the window; any other web page opens in the user's browser.
function guardNavigation(window, rendererOrigin) {
  const openOutside = (url) => {
    if (/^https?:/.test(url)) shell.openExternal(url);
  };
  window.webContents.setWindowOpenHandler(({ url }) => {
    openOutside(url);
    return { action: 'deny' };
  });
  window.webContents.on('will-navigate', (event, url) => {
    if (new URL(url).origin !== rendererOrigin) {
      event.preventDefault();
      openOutside(url);
    }
  });
}

function createMainWindow(rendererOrigin) {
  const mac = process.platform === 'darwin';
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    backgroundColor: '#161618',
    icon: path.join(__dirname, '..', 'assets', 'icon.png'),
    titleBarStyle: mac ? 'hiddenInset' : 'default',
    trafficLightPosition: { x: 16, y: 14 },
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  guardNavigation(window, rendererOrigin);
  // dom-ready runs again for every page, and inserted CSS does not survive a navigation.
  if (mac) window.webContents.on('dom-ready', () => window.webContents.insertCSS(TITLEBAR_CSS));
  return window;
}

module.exports = { createMainWindow };
