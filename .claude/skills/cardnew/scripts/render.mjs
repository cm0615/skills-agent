// cards.json + factcheck.json → cards.html + 01.png ~ 08.png (1080×1350)
// 사용법: node render.mjs <작업 폴더>
// 추가 패키지 없이 설치된 Chrome/Edge를 DevTools 프로토콜로 조종한다. Node.js 22 이상.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const fail = (...lines) => { throw new Error(lines.join('\n')); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

function readJson(dir, name) {
  const file = join(dir, name);
  if (!existsSync(file)) fail(`${file} 파일이 없습니다.`);
  try { return JSON.parse(readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); }
  catch (e) { fail(`${name} 형식 오류: ${e.message}`); }
}

function validate(data, check) {
  const errs = [];
  const isText = v => typeof v === 'string' && v.trim() !== '';
  const need = { cover: ['title', 'body'], point: ['title', 'body'], number: ['value', 'title', 'body'], list: ['title'], closing: ['title', 'body'] };
  const sources = Array.isArray(data.sources) ? data.sources : [];
  const cards = Array.isArray(data.cards) ? data.cards : [];
  if (!['sea', 'forest', 'plum'].includes(data.palette)) errs.push('palette는 sea, forest, plum 중 하나여야 합니다.');
  if (!sources.length) errs.push('sources가 비어 있습니다.');
  sources.forEach((s, i) => { if (!isText(s?.name) || !/^https?:\/\//.test(s?.url)) errs.push(`출처 ${i + 1}: name과 http(s) url이 필요합니다.`); });
  if (cards.length !== 8) errs.push(`카드는 8장이어야 합니다. 현재 ${cards.length}장입니다.`);
  const claims = Array.isArray(check.claims) ? check.claims : [];
  if (!claims.length) errs.push('factcheck.json에 claims가 없습니다.');
  cards.forEach((c, i) => {
    const n = i + 1;
    if (!Object.hasOwn(need, c.type)) { errs.push(`${n}장: 알 수 없는 type "${c.type}"`); return; }
    if ((c.type === 'cover') !== (n === 1) || (c.type === 'closing') !== (n === 8)) errs.push(`${n}장: cover는 1장, closing은 8장에만 씁니다.`);
    for (const f of need[c.type]) if (!isText(c[f])) errs.push(`${n}장: ${f}이(가) 비어 있습니다.`);
    if (c.type === 'list' && !(Array.isArray(c.items) && c.items.length >= 2 && c.items.length <= 4 && c.items.every(isText))) errs.push(`${n}장: items는 2~4개의 문구여야 합니다.`);
    const refs = c.sources ?? [];
    if (!Array.isArray(refs) || refs.some(k => !Number.isInteger(k) || k < 1 || k > sources.length)) errs.push(`${n}장: sources 번호가 잘못되었습니다.`);
    else if (refs.length && !claims.some(x => x.card === n)) errs.push(`${n}장: 출처가 있는데 팩트체크 기록이 없습니다.`);
  });
  for (const x of claims) {
    const c = cards[x.card - 1];
    if (x.verdict !== '맞음') errs.push(`${x.card}장: 팩트체크 미통과(${x.verdict}) "${x.claim}"`);
    const fields = c ? [c.value, c.title, c.body, ...(Array.isArray(c.items) ? c.items : [])] : [];
    if (!isText(x.claim) || !fields.some(f => typeof f === 'string' && f.includes(x.claim))) errs.push(`${x.card}장: 검사한 문구가 현재 카드에 없습니다. 다시 검사하세요. "${x.claim}"`);
  }
  if (errs.length) fail(...errs);
}

function findBrowser() {
  const env = process.env;
  const list = [
    env.CHROME_PATH,
    ...[env.ProgramFiles, env['ProgramFiles(x86)'], env.LOCALAPPDATA].filter(Boolean).flatMap(p => [
      join(p, 'Google/Chrome/Application/chrome.exe'), join(p, 'Microsoft/Edge/Application/msedge.exe')]),
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ];
  return list.find(p => p && existsSync(p)) ?? fail('Chrome이나 Edge를 찾지 못했습니다. CHROME_PATH를 지정하세요.');
}

async function connect(profile) {
  const portFile = join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 150; i++, await sleep(100)) {
    try {
      const port = readFileSync(portFile, 'utf8').split('\n')[0].trim();
      const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(t => t.type === 'page');
      if (!page) continue;
      const ws = new WebSocket(page.webSocketDebuggerUrl);
      await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = () => no(new Error('브라우저 연결 실패')); });
      return ws;
    } catch { /* 아직 준비되지 않음 */ }
  }
  fail('브라우저가 15초 안에 준비되지 않았습니다.');
}

async function capture(dir, html) {
  const profile = mkdtempSync(join(tmpdir(), 'cardnew-'));
  const args = ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--hide-scrollbars', '--disable-gpu'];
  if (process.env.CI) args.push('--no-sandbox'); // CI 가상 머신에서는 샌드박스를 못 쓰는 경우가 있다
  const browser = spawn(findBrowser(), [...args, 'about:blank'], { stdio: 'ignore' });
  const exited = new Promise(r => { browser.once('exit', r); browser.once('error', r); });
  try {
    const ws = await connect(profile);
    let id = 0;
    const waiting = new Map();
    ws.onmessage = e => { const m = JSON.parse(e.data); waiting.get(m.id)?.(m); waiting.delete(m.id); };
    const send = (method, params = {}) => new Promise((ok, no) => {
      const n = ++id;
      const timer = setTimeout(() => no(new Error(`${method} 응답 시간 초과`)), 30000);
      waiting.set(n, m => { clearTimeout(timer); m.error ? no(new Error(m.error.message)) : ok(m.result); });
      ws.send(JSON.stringify({ id: n, method, params }));
    });
    const evaluate = async expression => {
      const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) fail(`페이지 오류: ${r.exceptionDetails.exception?.description ?? r.exceptionDetails.text}`);
      return r.result.value;
    };
    await send('Emulation.setDeviceMetricsOverride', { width: 8640, height: 1350, deviceScaleFactor: 1, mobile: false });
    await send('Page.navigate', { url: pathToFileURL(html).href });
    for (let i = 0; !(await evaluate("document.readyState === 'complete' && typeof window.problems === 'function'")); i++) {
      if (i > 100) fail('cards.html을 불러오지 못했습니다.');
      await sleep(100);
    }
    const problems = await evaluate('document.fonts.ready.then(() => window.problems())');
    if (problems.length) fail(...problems);
    for (let i = 0; i < 8; i++) {
      const { data } = await send('Page.captureScreenshot', { format: 'png', clip: { x: i * 1080, y: 0, width: 1080, height: 1350, scale: 1 } });
      writeFileSync(join(dir, `0${i + 1}.png`), Buffer.from(data, 'base64'));
    }
    await send('Browser.close').catch(() => {});
    ws.close();
  } finally {
    await Promise.race([exited, sleep(3000)]);
    browser.kill();
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { /* 임시 폴더라 남아도 된다 */ }
  }
}

try {
  if (typeof WebSocket === 'undefined') fail('Node.js 22 이상이 필요합니다.');
  if (!process.argv[2]) fail('사용법: node render.mjs <작업 폴더>');
  const dir = resolve(process.argv[2]);
  const data = readJson(dir, 'cards.json');
  validate(data, readJson(dir, 'factcheck.json'));
  // 이전 실행의 이미지가 새 결과로 오해되지 않게 지운다
  for (let i = 1; i <= 8; i++) rmSync(join(dir, `0${i}.png`), { force: true });
  const html = join(dir, 'cards.html');
  const template = readFileSync(new URL('../assets/template.html', import.meta.url), 'utf8');
  writeFileSync(html, template.replace('__DATA__', () => JSON.stringify(data).replace(/</g, '\\u003c')));
  await capture(dir, html);
  console.log(`OK: ${dir} 에 cards.html과 PNG 8장을 저장했습니다.`);
} catch (e) {
  console.error(`ERROR: ${e.message}`);
  process.exitCode = 1;
}
