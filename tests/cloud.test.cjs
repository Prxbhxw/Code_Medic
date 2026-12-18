const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

test('API starts off, requires opt-in, and switches off without another request', async () => {
  const source = fs.readFileSync('static/app.js', 'utf8');
  const button = {setAttribute(name,value){this[name] = value;}};
  let requests = 0;
  let allow = false;
  const ctx = vm.createContext({
    document:{getElementById:()=>button},
    fetch:async () => {
      requests++;
      return {ok:true,json:async()=>({cloud_provider:'Groq'})};
    },
    confirm:()=>allow
  });
  vm.runInContext(source.slice(source.indexOf('const cloudMode ='),source.indexOf('(async function init()')),ctx);
  ctx.setCloud(false);
  assert.equal(button['aria-checked'],'false');
  await button.onclick();
  assert.equal(button['aria-checked'],'false');
  allow = true;
  await button.onclick();
  assert.equal(button.textContent,'Groq · API on');
  await button.onclick();
  assert.equal(button.textContent,'Local · API off');
  assert.equal(requests,2);
});
