// The renderer's only bridge to the main process: the backend URL, read once per page.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('documeet', {
  backendUrl: ipcRenderer.sendSync('documeet:backend-url'),
});
