const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

test('frame track bias excludes obstacle races and requires consistent race metadata', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /if\(\/障害\/\.test\(raceText\)\)\{excludedRaceCount\+\+;return;\}/);
  assert.match(html, /metadataFields=\['track','surface','distance','going'\]/);
  assert.match(html, /平地競走のみ。記述統計であり、枠順の因果効果/);
});

test('frame track bias compares recent 90 days with earlier history using matched sample thresholds', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const parseRaceDate=value=>/);
  assert.match(html, /cutoffTimestamp=latestTimestamp-89.*dayMs/);
  assert.match(html, /dateTimestamp>=cutoffTimestamp\?'直近90日':'それ以前'/);
  assert.match(html, /\['直近90日','それ以前'\]\.every\(period=>/);
  assert.match(html, /item\.starts>=30&&item\.races\.size>=10/);
  assert.match(html, /同じ条件について「直近90日」と「それ以前」の両方/);
  assert.match(html, /障害/);
  assert.match(html, /データ内の最新開催日を基準/);
});

test('daily track position bias uses validated flat races and paired group thresholds', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /dailyGroups=new Map\(\)/);
  assert.match(html, /frame>=7\)add\('outside'/);
  assert.match(html, /position<=Math\.ceil\(fieldSize\/4\)/);
  assert.match(html, /day\[key\]\.starts>=20&&day\[key\]\.races\.size>=3/);
  assert.match(html, /最初に記録された通過地点/);
  assert.match(html, /dailyTrackPositionBiasResults/);
  assert.match(html, /平地競走のみの記述統計/);
});

test('JRA HTML sidecar rows enter analysis only from complete, warning-free flat races', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const validFlatTracks=new Set\(\['札幌','函館','福島','新潟','東京','中山','中京','京都','阪神','小倉'\]\)/);
  assert.match(html, /const validatedHtmlRaceKeys=new Set\(\)/);
  assert.match(html, /row\.source_type==='jra_official_result_html'/);
  assert.match(html, /row\.surface!=='障害'&&!String\(row\.race_class\|\|''\)\.includes\('障害'\)/);
  assert.match(html, /new Set\(numbers\)\.size===size&&numbers\.sort/);
  assert.match(html, /row\.race_validation_warnings\.length===0/);
  assert.match(html, /if\(!validatedHtmlRaceKeys\.has\(htmlRaceKey\(htmlRow\)\)\)return/);
  assert.match(html, /exactMatches\.length===1/);
});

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
  assert.match(html, /id="externalAuditFile" type="file" accept="\.json(?:,\.csv)?,application\/json(?:,text\/csv)?"/);
  assert.match(html, /file\.text\(\)/);
  assert.match(html, /const lapRows=/);
  assert.match(html, /license_status/);
  assert.match(html, /本番データへの反映は行いません/);
});

test('class-gap audit displays unknown race metadata without inferring it', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="classGapAuditResults"/);
  assert.match(html, /function renderClassGapAudit\(audit\)/);
  assert.match(html, /公式クラス情報の未確認/);
  assert.match(html, /クラスは推測していません/);
  assert.match(html, /jra_html_class_gap_audit\.json/);
  assert.ok(html.includes('https:\\/\\/www\\.jra\\.go\\.jp\\/JRADB\\/accessS\\.html\\?CNAME='), 'expected escaped validated official JRA result URL');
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

test('horse result grouping prefers verified JRA profile IDs over horse names', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /function horseIdentityKey\(row\)/);
  assert.match(html, /if\(registration\)return '登録番号:'/);
  assert.match(html, /return 'JRAプロフィールID:'\+profileId/);
  assert.match(html, /const key=horseIdentityKey\(r\)/);
  assert.match(html, /horseProfileId:profileId\|\|null/);
  assert.match(html, /identity_basis==='official_horse_profile_id'/);
  assert.doesNotMatch(html, /return \(reg\?'登録番号:'\+reg:'馬名:'\+String\(r\.horse_name/);
});


test('individual last-3F trend view is limited to verified flat-race identities', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="relativeLast3fSummaryResults"/);
  assert.match(html, /function renderRelativeLast3fSummary\(\)/);
  assert.match(html, /relativeLast3fSummaries\.filter\(item=>item\.identity_verified\)/);
  assert.match(html, /障害競走と馬名のみの仮識別は除外/);
  assert.match(html, /renderRelativeLast3fSummary\(\);/);
});


test('combined individual last-3F and forward-position view joins only verified identities', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="combinedHorsePaceProfileResults"/);
  assert.match(html, /function renderCombinedHorsePaceProfile\(records\)/);
  assert.match(html, /identity_basis!=='horse_name_only'/);
  assert.match(html, /registration:'\+item\.horse_registration_number/);
  assert.match(html, /profile:'\+item\.horse_profile_id/);
  assert.match(html, /classRecords=\(records\|\|\[\]\)\.filter\(row=>String\(row\.race_class\|\|''\)\.trim\(\)===raceClass\)/);
  assert.match(html, /summarizeRelativeLast3f\(classRecords,\{minConditionStarts:2\}\)/);
  assert.match(html, /summarizeForwardPosition\(classRecords,\{minStarts:2\}\)/);
  assert.match(html, /item\.conditions\.race_class/);
  assert.match(html, /condition\.condition===raceClass&&condition\.sample_count>=2/);
  assert.match(html, /\['クラス','馬名','上がり3F相対指数'/);
  assert.match(html, /renderCombinedHorsePaceProfile\(horseRecords\);/);
  assert.match(html, /各2走以上ある馬を参考表示/);
  assert.match(html, /2走の数値は標本が少ない暫定値/);
  assert.match(html, /走数は指標ごとに別集計/);
  assert.match(html, /障害競走は除外します/);
});


test('pace-position outcome panel is rendered for flat 1-win and 2-win class summaries', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="pacePositionOutcomeResults"/);
  assert.match(html, /function renderPacePositionOutcomes\(records\)/);
  assert.match(html, /summarizePacePositionOutcomes\(records,\{minRaces:3\}\)/);
  assert.match(html, /renderPacePositionOutcomes\(verifiedHtmlAnalysisRows\);/);
  assert.match(html, /3レース以上の記述統計/);
});

test('quality panel distinguishes official profile IDs from registration numbers and explains merged official HTML coverage', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /quality\.records_with_horse_profile_id=horseRecords\.filter/);
  assert.match(html, /JRA公式プロフィールIDを取得できた記録（統合データ）/);
  assert.match(html, /競走馬登録番号は年度別全成績PDFから取得できていない/);
  assert.match(html, /馬名だけで同一馬とは判定しません/);
});

test('class data quality identifies exact unknown-class sources blocked by HTTP 403 without inferring class', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const refresh403Sources=new Set\(refreshFailures\.filter/);
  assert.match(html, /const unknown403Sources=\[\.\.\.unknownSources\]\.filter/);
  assert.match(html, /未確認クラスの公式ページ：'.+HTTP 403を確認/);
  assert.match(html, /データ未取得のためクラスは未確定/);
});

test('class data quality reports unknown class coverage by distinct race and official source', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const unknownRaceKeys=new Set\(\),unknownSources=new Set\(\)/);
  assert.match(html, /unknownRaceKeys\.add\(raceKey\)/);
  assert.match(html, /unknownSources\.add\(source\)/);
  assert.match(html, /公式ページ'\+unknownSources\.size\+'件/);
});


test('race-level pace and position panels use only complete validated JRA HTML race fields', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const verifiedHtmlAnalysisRows=htmlRecords\.filter\(row=>validatedHtmlRaceKeys\.has\(htmlRaceKey\(row\)\)\)/);
  assert.match(html, /renderLapPaceConditionSummaries\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /renderRacePacePositionSummary\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /renderClassPaceConditionSummary\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /renderIntegratedPaceLast3fOutcomes\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /renderPacePositionOutcomes\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /renderStylePacePerformance\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /partial PDF OCR rows from duplicating runners/);
});

test('lap pace condition summary reports fastest and slowest 200m splits from complete official lap vectors', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /fastest200m:Math\.min\(\.\.\.laps\)/);
  assert.match(html, /slowest200m:Math\.max\(\.\.\.laps\)/);
  assert.match(html, /最速200m平均/);
  assert.match(html, /最遅200m平均/);
  assert.match(html, /laps\.length!==meta\.distance\/200/);
});


test('horse pace-position history UI uses verified flat-race identities and three-start threshold', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="horsePacePositionHistoryResults"/);
  assert.match(html, /function renderHorsePacePositionHistory\(records\)/);
  assert.match(html, /summarizeHorsePacePositionHistory\(records,\{minStarts:3\}\)/);
  assert.match(html, /renderHorsePacePositionHistory\(verifiedHtmlAnalysisRows\)/);
  assert.match(html, /JRA公式プロフィールIDまたは登録番号/);
});


test('class data quality counts explicit unknown labels as unknown rather than a known class', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const classUnknown=!raceClass\|\|raceClass==='\(不明\)'\|\|raceClass==='不明'/);
  assert.match(html, /if\(!classUnknown&&\/\(\?:\^\|\\\\D\)1勝クラス\//);
  assert.match(html, /if\(!classUnknown&&\/\(\?:\^\|\\\\D\)2勝クラス\//);
});


test('local training analysis accepts only approved, provenance-backed records and exact verified identity joins', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /id="trainingAnalysisFile" type="file" accept="\.json,application\/json"/);
  assert.match(html, /row\.license_status!=='approved'/);
  assert.match(html, /trainingIdentityMatches\(workout,race\)/);
  assert.match(html, /trainingRaceRows=verifiedHtmlAnalysisRows/);
  assert.match(html, /trainingAnalysisFile\.addEventListener\('change',async\(\)=>/);
  assert.match(html, /GitHubへの送信は行いません/);
  assert.match(html, /馬名のみの一致や識別子の種類をまたぐ一致は使いません/);
});

test('lap condition summary compares final three splits with the preceding three', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  assert.match(html, /const preceding3=laps\.length>=6\?laps\.slice\(-6,-3\)/);
  assert.match(html, /const closingDifference=preceding3===null\?null:last3-preceding3/);
  assert.match(html, /const closingPhase=closingDifference===null\?null:closingDifference<=-\.3\?'加速':closingDifference>=\.3\?'減速':'ほぼ同水準'/);
  assert.match(html, /最終3F−直前3F平均/);
  assert.match(html, /6区間未満は終盤差を算出しません/);
});
