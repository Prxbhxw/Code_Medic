const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('evidence viewer escapes input, shows nested branches and exposes saved JSON', () => {
  const script = fs.readFileSync('static/app.js', 'utf8');
  const escape = script.slice(script.indexOf('function escapeHtml'), script.indexOf('function renderMarkdown'));
  const json = {}, button = {};
  const stored = {open:true, querySelector: () => json};
  const panel = {querySelector: selector => selector === 'details button' ? button : stored};
  const context = {document:{getElementById: () => panel}};
  vm.runInNewContext(escape + script.slice(script.indexOf('function renderEvidence')), context);
  let graph;
  context.mountReasonMap = (map, repair) => { graph = context.layoutReasonTree(repair.forward, 0, 2); };
  const root = {label:'root', children:[{label:'<example>', children:[]}]};
  context.renderEvidence({total_issues:1, repair:{
    forward:root, backward:root, proofs:['evidence'], improvements_made:[],
    syntax_changes:[], remaining:[], improved_code:'<script>', after_score:90
  }});
  assert.match(panel.innerHTML, /Forward tree/);
  assert.match(panel.innerHTML, /Backward tree/);
  assert.equal(graph.nodes[1].node.label, '<example>');
  assert.match(panel.innerHTML, /&lt;script&gt;/);
  assert.doesNotMatch(panel.innerHTML, /<script>/);
  stored.ontoggle();
  assert.deepEqual(JSON.parse(json.textContent), {forward:root,backward:root});
  context.renderEvidence({});
  assert.equal(panel.hidden, true);
});

test('tree layout shares parents, centers branches and pages every leaf', () => {
  const source = fs.readFileSync('static/app.js', 'utf8');
  const context = {};
  vm.runInNewContext(source.slice(source.indexOf('function layoutReasonTree')), context);
  const leaf = label => ({label, children:[]});
  const root = {label:'root', children:[{label:'shared', children:[leaf('a'),leaf('b')]},leaf('c')]};
  const page = context.layoutReasonTree(root, 0, 2);
  assert.equal(page.total, 3);
  assert.equal(page.nodes.length, 4);
  assert.equal(page.nodes[2].parent, page.nodes[3].parent);
  assert.equal(page.nodes[1].x, 500);
  assert.ok(page.nodes[2].x < page.nodes[3].x);
  const last = context.layoutReasonTree(root, 2, 2);
  assert.equal(last.nodes[1].node.label, 'c');
  assert.equal(last.nodes[1].x, 500);
});
