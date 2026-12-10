// CDP 小工具：直接操作嘉立创EDA专业版的渲染进程（Electron/Chromium）。
// 用法：
//   node tools/cdp.js eval  "1+1"
//   node tools/cdp.js evalf script.js
//   node tools/cdp.js shot  out/x.png
//   node tools/cdp.js text            # 列出可点击元素的文字，便于按名字点击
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
    ws.addEventListener('open', () => {
      const api = {
        send(method, params) {
          const id = ++seq;
          ws.send(JSON.stringify({ id, method, params: params || {} }));
          return new Promise((res, rej) => {
            waiting.set(id, { res, rej });
            setTimeout(() => { if (waiting.has(id)) { waiting.delete(id); rej(new Error('timeout ' + method)); } }, 120000);
          });
        },
        close() { ws.close(); }
      };
      ws.addEventListener('message', ev => {
        const msg = JSON.parse(typeof ev.data === 'string' ? ev.data : ev.data.toString());
        if (msg.id && waiting.has(msg.id)) {
          const w = waiting.get(msg.id);
          waiting.delete(msg.id);
          if (msg.error) w.rej(new Error(JSON.stringify(msg.error)));
          else w.res(msg.result);
        }
      });
      resolve(api);
    });
    ws.addEventListener('error', e => reject(new Error('ws error')));
  });
}

async function evaluate(api, expr, awaitPromise) {
  const r = await api.send('Runtime.evaluate', {
    expression: expr,
    returnByValue: true,
    awaitPromise: !!awaitPromise,
    userGesture: true
  });
  if (r.exceptionDetails) {
    throw new Error('JS 异常：' + (r.exceptionDetails.exception && r.exceptionDetails.exception.description || r.exceptionDetails.text));
  }
  return r.result.value;
}

const HELPERS = `
window.__cb = {
  byText: function (txt, sel) {
    sel = sel || 'button,a,div,span,li,label';
    var all = Array.prototype.slice.call(document.querySelectorAll(sel));
    return all.filter(function (e) {
      var t = (e.innerText || e.textContent || '').trim();
      return t === txt && e.offsetParent !== null;
    });
  },
  clickText: function (txt, sel) {
    var f = window.__cb.byText(txt, sel);
    if (!f.length) return 'NOT_FOUND:' + txt;
    var e = f[f.length - 1];
    var r = e.getBoundingClientRect();
    var opts = { bubbles: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    e.dispatchEvent(new MouseEvent('mousedown', opts));
    e.dispatchEvent(new MouseEvent('mouseup', opts));
    e.dispatchEvent(new MouseEvent('click', opts));
    return 'CLICKED:' + txt + '@' + Math.round(r.left) + ',' + Math.round(r.top);
  }
};
true;
`;

async function main() {
  const [cmd, arg] = process.argv.slice(2);
  const tgt = await pageTarget();
  const api = await connect(tgt.webSocketDebuggerUrl);
  await api.send('Runtime.enable');
  await api.send('Page.enable');
  await evaluate(api, HELPERS, false);

  if (cmd === 'eval' || cmd === 'evalf') {
    const expr = cmd === 'eval' ? arg : fs.readFileSync(arg, 'utf8');
    const out = await evaluate(api, `(async () => { ${expr} })()`, true);
    console.log(typeof out === 'string' ? out : JSON.stringify(out, null, 2));
  } else if (cmd === 'shot') {
    const out = path.resolve(arg);
    const r = await api.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    fs.mkdirSync(path.dirname(out), { recursive: true });
    fs.writeFileSync(out, Buffer.from(r.data, 'base64'));
    console.log('SHOT ' + out);
  } else if (cmd === 'text') {
    const out = await evaluate(api, `
      (function () {
        var out = [];
        var all = document.querySelectorAll('button,a,li,span,div');
        for (var i = 0; i < all.length; i++) {
          var e = all[i];
          if (e.offsetParent === null) continue;
          var t = (e.innerText || '').trim();
          if (!t || t.length > 24) continue;
          if (e.children.length > 2) continue;
          var r = e.getBoundingClientRect();
          if (r.width < 6 || r.height < 6) continue;
          out.push(t + ' @' + Math.round(r.left) + ',' + Math.round(r.top) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
        }
        return out.join('\\n');
      })()
    `, false);
    console.log(out);
  } else if (cmd === 'clk' || cmd === 'dbl') {
    // 真实鼠标事件：clk x,y 单击；dbl x,y 双击
    const [x, y] = String(arg).split(',').map(Number);
    const count = cmd === 'dbl' ? 2 : 1;
    for (let i = 1; i <= count; i++) {
      for (const type of ['mousePressed', 'mouseReleased']) {
        await api.send('Input.dispatchMouseEvent', {
          type, x, y, button: 'left', clickCount: i, buttons: type === 'mousePressed' ? 1 : 0
        });
      }
      await new Promise(r => setTimeout(r, 60));
    }
    console.log(cmd.toUpperCase() + ' ' + x + ',' + y);
  } else if (cmd === 'wheel') {
    // wheel x,y,deltaY[,deltaX]
    const p = String(arg).split(',').map(Number);
    await api.send('Input.dispatchMouseEvent', {
      type: 'mouseWheel', x: p[0], y: p[1], deltaY: p[2] || -120, deltaX: p[3] || 0,
      button: 'none', modifiers: 0
    });
    console.log('WHEEL ' + arg);
  } else if (cmd === 'type') {
    // 往当前聚焦的输入框里插文字（中文、路径都行，走 insertText 不走按键模拟）
    await api.send('Input.insertText', { text: arg });
    console.log('TYPED ' + arg);
  } else if (cmd === 'dismiss') {
    const out = await evaluate(api, `
      (function () {
        var btns = Array.prototype.slice.call(document.querySelectorAll('button'));
        var hit = btns.filter(function (b) { return (b.innerText || '').trim() === '取消'; });
        if (!hit.length) return 'NO_DIALOG';
        hit[hit.length - 1].click();
        return 'DISMISSED';
      })()
    `, false);
    console.log(out);
  }
  api.close();
  process.exit(0);
}

main().catch(e => { console.error('CDP_FAIL ' + e.message); process.exit(1); });
