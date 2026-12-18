const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const script = fs.readFileSync('static/github.js','utf8');

function setup(raw, stale=false) {
  const calls = [];
  const nodes = {};
  const el = id => nodes[id] ??= {value:'',addEventListener(){},querySelector(){return {};},append(){}};
  const values = {ghRepo:'me/demo',ghBase:'main',ghFile:'src/a.py',ghToken:'test',
    qualityCodeInput:'x = 1',ghReplacement:'x = 2'};
  for (const [id,value] of Object.entries(values)) el(id).value = value;
  const context = {window:el('window'),document:{getElementById:el,createElement:el},
    crypto,atob,btoa,TextDecoder,TextEncoder,AbortSignal,
    fetch:async (url,opts) => {
      assert.equal(url,'/api/check-python');
      assert.equal(opts.body.includes('test'),false);
      return Response.json({valid:true});
    },
    nativeFetch:async (url,opts) => {
      calls.push([opts.method,url,opts.body && JSON.parse(opts.body)]);
      if (url.includes('/contents/') && opts.method === 'GET')
        return Response.json({type:'file',encoding:'base64',content:Buffer.from(raw).toString('base64'),sha:'blob'});
      return Response.json({object:{sha:stale && calls.length > 2 ? 'changed':'head'}});
    }};
  vm.runInNewContext(script,context);
  return {el,calls};
}
test('review precedes branch creation and only matched lines change',async () => {
  const {el,calls} = setup('# café\r\nx = 1\r\n');
  await el('ghPreview').onclick();
  assert.deepEqual(calls.map(c=>c[0]),['GET','GET']);
  assert.equal(el('ghReview').hidden,false);
  await el('ghCommit').onclick();
  assert.deepEqual(calls.map(c=>c[0]),['GET','GET','GET','POST','PUT']);
  const put = calls[4][2];
  assert.equal(put.sha,'blob');
  assert.equal('refs/heads/'+put.branch,calls[3][2].ref);
  assert.match(put.branch,/^codemedic\/fix-/);
  assert.equal(Buffer.from(put.content,'base64').toString(),'# café\r\nx = 2\r\n');
  assert.equal(el('ghToken').value,'');
});
for (const raw of ['x = 10','x = 1\nx = 1','x = 1']) {
  test('no write on missing, ambiguous or stale match: '+JSON.stringify(raw),async () => {
    const {el,calls} = setup(raw,true);
    await el('ghPreview').onclick();
    if (!el('ghReview').hidden) await el('ghCommit').onclick();
    assert.ok(calls.every(c=>c[0]==='GET'));
    assert.match(el('ghStatus').textContent,/exact match|branch changed/);
  });
}
