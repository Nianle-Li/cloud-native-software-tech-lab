#!/usr/bin/env node
// Capture the local Lab 3 Grafana dashboard with its visible absolute time range.
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../frontend/node_modules/playwright');

function option(name) {
  const index = process.argv.indexOf(name);
  if (index < 0 || !process.argv[index + 1]) throw Error(`missing ${name}`);
  return process.argv[index + 1];
}

async function main() {
  const from = option('--from');
  const to = option('--to');
  const output = path.resolve(option('--output'));
  const context = process.env.LAB3_KUBE_CONTEXT || 'kind-venue-lab2-a';
  const grafana = process.env.LAB3_GRAFANA_URL || 'http://127.0.0.1:13000';
  if (!Number.isFinite(Date.parse(from)) || !Number.isFinite(Date.parse(to)) || Date.parse(from) >= Date.parse(to)) {
    throw Error('--from and --to must be ordered ISO 8601 timestamps');
  }
  if (fs.existsSync(output)) throw Error(`output already exists: ${output}`);
  const encoded = execFileSync('kubectl', ['--context', context, '-n', 'monitoring',
    'get', 'secret', 'lab3-grafana-admin', '-o', 'jsonpath={.data.admin-password}'],
    { encoding: 'utf8' }).trim();
  const password = Buffer.from(encoded, 'base64').toString('utf8');
  const authorization = `Basic ${Buffer.from(`admin:${password}`).toString('base64')}`;
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 2800 },
      deviceScaleFactor: 1, extraHTTPHeaders: { Authorization: authorization } });
    const url = new URL('/d/venue-booking-lab3/venue-booking-lab3', grafana);
    url.searchParams.set('orgId', '1');
    url.searchParams.set('from', String(Date.parse(from)));
    url.searchParams.set('to', String(Date.parse(to)));
    url.searchParams.set('timezone', 'Asia/Shanghai');
    url.searchParams.set('var-namespace', 'venue-booking');
    await page.goto(url.toString(), { waitUntil: 'domcontentloaded', timeout: 30000 });
    await page.locator('text=API 请求速率').first().waitFor({ timeout: 30000 });
    await page.waitForTimeout(8000);
    const body = await page.locator('body').innerText();
    if (/Sign in to Grafana|Unauthorized/.test(body)) throw Error('Grafana authentication failed');
    fs.mkdirSync(path.dirname(output), { recursive: true });
    await page.screenshot({ path: output, fullPage: true, animations: 'disabled' });
    console.log(`Saved dashboard screenshot to ${output}`);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
