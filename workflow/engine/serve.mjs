// 自带静态服务器：ES module 不能走 file://，页面必须从 http 起。
// 只监听 127.0.0.1；根目录外的影片目录挂在 /@film/ 下（片子在工程外时也能渲）。
import http from 'http';
import fs from 'fs';
import path from 'path';

const T = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.png': 'image/png', '.gif': 'image/gif', '.webp': 'image/webp', '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf', '.otf': 'font/otf', '.woff': 'font/woff', '.woff2': 'font/woff2',
  '.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.mp4': 'video/mp4',
  '.txt': 'text/plain; charset=utf-8',
};

const MOUNT = '/@film/';
let filmDir = null;

export function pageURL(root, port, dir) {
  const abs = path.resolve(dir);
  const rel = path.relative(root, abs);
  if (rel.startsWith('..') || path.isAbsolute(rel)) {
    filmDir = abs;
    return `http://127.0.0.1:${port}${MOUNT}index.html`;
  }
  return `http://127.0.0.1:${port}/${rel.split(path.sep).map(encodeURIComponent).join('/')}/index.html`;
}

export function serve(root, port = 0) {
  return new Promise(res => {
    const s = http.createServer((q, r) => {
      const send = (code, body) => { r.writeHead(code, { 'Content-Type': 'text/plain' }); r.end(body); };
      try {
        if (!/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(q.headers.host || '')) return send(403, 'bad host');
        let u; try { u = decodeURIComponent(q.url.split('?')[0].split('#')[0]); } catch { return send(400, 'bad'); }
        if (u.includes('\0')) return send(400, 'bad');
        const [base, rest] = filmDir && u.startsWith(MOUNT) ? [filmDir, u.slice(MOUNT.length)] : [root, u];
        const p = path.resolve(base, '.' + path.sep + rest.replace(/^\/+/, ''));
        if (p !== base && !p.startsWith(base + path.sep)) return send(403, 'outside root');
        fs.readFile(p, (e, d) => {
          if (e) return send(404, 'not found');
          r.writeHead(200, { 'Content-Type': T[path.extname(p).toLowerCase()] || 'application/octet-stream' });
          r.end(d);
        });
      } catch { send(400, 'bad request'); }
    });
    s.listen(port, '127.0.0.1', () => res({ server: s, port: s.address().port }));
  });
}
