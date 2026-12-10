// 在 EDA 里点一个按钮，并把弹出的文件选择器替换成指定文件路径。
// 用法：node tools/import_ext.js <x,y> <绝对路径> [截图输出]
// 依赖：EDA 启动时带 --remote-debugging-port=9222
const fs = require('fs');
const path = require('path');

const PORT = process.env.CDP_PORT || 9222;

async function pageTarget() {
  const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
  const list = await res.json();
  const pages = list.filter(t => t.type === 'page' && t.webSocketDebuggerUrl);
  const hit = pages.find(t => (t.url || '').indexOf('editor') >= 0) || pages[0];
  if (!hit) throw new Error('no page target');
  return hit;
}

function connect(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    let seq = 0;
    const waiting = new Map();
    const listeners = [];
    ws.addEventListener('open', () => {
      const api = {
        send(method, params) {
          const id = ++seq;
          ws.send(JSON.stringify({ id, method, params: params || {} }));
          return new Promise((res, rej) => {
            waiting.set(id, { res, rej });
            setTimeout(() => { if (waiting.has(id)) { waiting.delete(id); rej(new Error('timeout ' + method)); } }, 60000);
          });
        },
        on(fn) { listeners.push(fn); },
        close() { ws.close(); }
      };
      ws.addEventListener('message', ev => {
        const msg = JSON.parse(typeof ev.data === 'string' ? ev.data : ev.data.toString());
        if (msg.id && waiting.has(msg.id)) {
          const w = waiting.get(msg.id);
          waiting.delete(msg.id);
          if (msg.error) w.rej(new Error(JSON.stringify(msg.error)));
          else w.res(msg.result);
        } else if (msg.method) {
          listeners.forEach(f => f(msg));
        }
      });
      resolve(api);
    });
    ws.addEventListener('error', () => reject(new Error('ws error')));
  });
}

function waitEvent(api, method, timeoutMs) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('等不到事件 ' + method)), timeoutMs);
    api.on(msg => {
      if (msg.method === method) {
        clearTimeout(timer);
        resolve(msg.params);
      }
    });
  });
}

async function main() {
  const [xy, filePath, shotOut] = process.argv.slice(2);
  if (!xy || !filePath) throw new Error('用法：node tools/import_ext.js <x,y> <绝对路径> [截图输出]');
  const [x, y] = xy.split(',').map(Number);
  const target = await pageTarget();
  const api = await connect(target.webSocketDebuggerUrl);

  await api.send('Page.enable');
  await api.send('DOM.enable');
  await api.send('Runtime.enable');
  await api.send('Page.setInterceptFileChooserDialog', { enabled: true });

  const chooser = waitEvent(api, 'Page.fileChooserOpened', 20000);

  for (const type of ['mousePressed', 'mouseReleased']) {
    await api.send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, buttons: type === 'mousePressed' ? 1 : 0 });
  }
  console.log('CLICKED ' + x + ',' + y);

  const params = await chooser;
  console.log('FILE_CHOOSER_OPENED mode=' + params.mode + ' backendNodeId=' + params.backendNodeId);
  await api.send('DOM.setFileInputFiles', { files: [path.resolve(filePath)], backendNodeId: params.backendNodeId });
  console.log('FILES_SET ' + path.resolve(filePath));

  await new Promise(r => setTimeout(r, 6000));

  if (shotOut) {
    const out = path.resolve(shotOut);
    const r = await api.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    fs.mkdirSync(path.dirname(out), { recursive: true });
    fs.writeFileSync(out, Buffer.from(r.data, 'base64'));
    console.log('SHOT ' + out);
  }
  api.close();
  process.exit(0);
}

main().catch(e => { console.error('FAIL ' + e.message); process.exit(1); });
