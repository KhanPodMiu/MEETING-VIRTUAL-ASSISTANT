// Serves the built renderer at app://documeet/ instead of file://, so pages have a real origin
// (the backend allows it through CORS) and absolute links like /during.html keep working.
const { net, protocol } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

const SCHEME = 'app';
const HOST = 'documeet';
const APP_ORIGIN = `${SCHEME}://${HOST}`;

// Must run before the app is ready.
function registerScheme() {
  protocol.registerSchemesAsPrivileged([
    { scheme: SCHEME, privileges: { standard: true, secure: true, supportFetchAPI: true } },
  ]);
}

function serveDirectory(rootDir) {
  const root = path.resolve(rootDir);
  protocol.handle(SCHEME, (request) => {
    const { host, pathname } = new URL(request.url);
    if (host !== HOST) return new Response('Not found', { status: 404 });
    const relative = decodeURIComponent(pathname.endsWith('/') ? `${pathname}index.html` : pathname);
    const file = path.join(root, relative);
    // A crafted URL must never read outside the renderer folder.
    if (!file.startsWith(root + path.sep)) return new Response('Forbidden', { status: 403 });
    if (!fs.existsSync(file)) return new Response('Not found', { status: 404 });
    return net.fetch(pathToFileURL(file).toString());
  });
}

module.exports = { APP_ORIGIN, registerScheme, serveDirectory };
