// headless Chrome 启动参数。浏览器可执行文件优先用系统 Chrome（版本稳、启动快），
// 找不到才交给 playwright 自带的 chromium。PLAYWRIGHT_CHROME 可显式覆盖。
import fs from 'fs';
import os from 'os';
import path from 'path';

const CANDIDATES = [
  process.env.PLAYWRIGHT_CHROME || '',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  path.join(os.homedir(), 'AppData/Local/Google/Chrome/Application/chrome.exe'),
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/usr/bin/google-chrome',
  '/usr/bin/chromium',
];

export const EXE = CANDIDATES.find(p => p && fs.existsSync(p)) || undefined;

export const ARGS = [
  '--enable-gpu', '--ignore-gpu-blocklist', '--font-render-hinting=none',
  '--force-color-profile=srgb', '--hide-scrollbars', '--no-sandbox',
];
