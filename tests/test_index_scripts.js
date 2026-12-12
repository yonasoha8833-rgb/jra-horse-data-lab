const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

test('index inline scripts parse without syntax errors', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  const scripts = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/gi)]
    .map(match => match[1].trim())
    .filter(Boolean);
  assert.ok(scripts.length > 0, 'expected at least one inline script');
  for (const [index, source] of scripts.entries()) {
    assert.doesNotThrow(() => new Function(source), `inline script ${index + 1} should parse`);
  }
});

test('external data audit UI accepts local JSON and reports lap coverage without uploading', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="externalAuditFile" type="file" accept="\.json,application\/json"/);
  assert.match(html, /file\.text\(\)/);
  assert.match(html, /valid_race_lap_array_record_count/);
  assert.match(html, /license_status/);
  assert.match(html, /本番データへの反映は行いません/);
});

test('official HTML table distinguishes blinkers true, false, and unknown', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /row\.blinkers===true\?'着用':row\.blinkers===false\?'非着用':'未取得'/);
});


test('lap condition comparisons keep exact distances separate', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /\[rows\[0\]\.track,meta\.raceClass,meta\.surface,meta\.distance,band,meta\.going\]\.join\('\|'\)/);
  assert.match(html, /g\.distance\+'m（'\+g\.distanceBand\+'） '/);
});
