function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function renderEvidence(report) {
  const panel = document.getElementById('repairEvidence');
  const repair = report.repair;
  panel.hidden = !repair;
  if (!repair) return;
  const list = items => items.map(item => `<p>${escapeHtml(item)}</p>`).join('');
  panel.innerHTML = `
    <div class="trace-heading"><strong>Local repair</strong><span>Recheck · ${repair.after_score}/100 · ${repair.remaining.length} remaining</span></div>
    ${repair.syntax_changes.length ? '<p>Initial metrics use the first compilable version after syntax repair.</p>' : ''}
    ${list(repair.improvements_made)}
    <p>${escapeHtml(repair.explanation)}</p>
    <details ${repair.improvements_made.length ? 'open' : ''}><summary>Proposed Python</summary>
      <pre>${escapeHtml(repair.improved_code)}</pre>
      <button type="button">Copy code</button></details>
    <h3>Proof by contradiction</h3>${list(repair.proofs)}
    <section class="reason-map" aria-label="Reasoning trees">
      <div class="map-bar">
        <div class="map-tabs">
          <button type="button" data-mode="forward">Forward tree</button>
          <button type="button" data-mode="backward">Backward tree</button>
        </div>
        <div class="map-pages">
          <button type="button" data-step="-1" aria-label="Previous branches">‹</button>
          <output></output>
          <button type="button" data-step="1" aria-label="Next branches">›</button>
          <button type="button" data-expand title="Expand graph" aria-label="Expand graph">⛶</button>
        </div>
      </div>
      <div class="map-scroll"><div class="map-plot"></div></div>
      <div class="map-info" aria-live="polite"></div>
    </section>
    ${report.total_issues > 100 ? '<p>Trees show the first 100 findings.</p>' : ''}
    <details><summary>Remaining findings (${repair.remaining.length})</summary>
      ${list(repair.remaining.map(i => `L${i.line} · ${i.title} — ${i.suggested_improvement}`))}</details>
    <details class="stored-tree"><summary>How the trees are stored · JSON</summary>
      <p>Each saved report stores both roots in SQLite under code_quality_reports.analysis_json → repair. Each node has a label and an ordered list of children. Empty lists mark leaves.</p>
      <pre></pre></details>`;
  mountReasonMap(panel.querySelector('.reason-map'), repair);
  const button = panel.querySelector('details button');
  button.onclick = async () => {
    try { await navigator.clipboard.writeText(repair.improved_code); button.textContent = 'Copied'; }
    catch { button.textContent = 'Select the code above to copy'; }
  };
  const stored = panel.querySelector('.stored-tree');
  stored.ontoggle = () => {
    if (stored.open) stored.querySelector('pre').textContent = JSON.stringify({
      forward:repair.forward, backward:repair.backward
    }, null, 2);
  };
}

// Page by root-to-leaf paths. Shared nodes keep their identity across paths.
function layoutReasonTree(root, start, count) {
  const paths = [];
  function walk(node, trail) {
    const path = [...trail, node];
    if (!node.children.length) paths.push(path);
    else node.children.forEach(child => walk(child, path));
  }
  walk(root, []);
  const visible = paths.slice(start, start + count);
  const positions = new Map();
  visible.forEach((path, column) => path.forEach((node, depth) => {
    const x = (column + 0.5) * 1000 / visible.length;
    if (!positions.has(node)) {
      positions.set(node, {node, depth, first:x, parent:positions.get(path[depth-1]), id:positions.size});
    }
    positions.get(node).x = (positions.get(node).first + x) / 2;
  }));
  return {nodes:[...positions.values()], total:paths.length, columns:visible.length};
}

function mountReasonMap(map, repair) {
  const dialog = document.createElement('dialog');
  dialog.className = 'map-dialog';
  dialog.setAttribute('aria-label', 'Expanded reasoning tree');
  map.after(dialog);
  const expand = map.querySelector('[data-expand]');
  dialog.onclose = () => {
    dialog.before(map);
    expand.textContent = '⛶';
    expand.setAttribute('aria-label', expand.title = 'Expand graph');
    expand.focus({preventScroll:true});
  };
  const plot = map.querySelector('.map-plot');
  const info = map.querySelector('.map-info');
  const scroller = map.querySelector('.map-scroll');
  let mode = 'forward', start = 0, nodes, columns;
  function select(id) {
    const node = nodes[id];
    const path = new Set();
    for (let n = node; n; n = n.parent) path.add(n.id);
    plot.querySelectorAll('[data-node]').forEach(el => {
      const index = Number(el.dataset.node);
      el.classList.toggle('on-path', path.has(index));
      if (el.tagName === 'BUTTON') el.setAttribute('aria-pressed', String(index === id));
    });
    info.innerHTML = `<b>${escapeHtml(node.kind)}</b><div>${escapeHtml(node.node.label)}</div>`;
  }
  const pageSize = () => Math.max(2, Math.min(4, Math.floor(scroller.clientWidth / 190)));
  function draw() {
    const capacity = pageSize();
    const layout = layoutReasonTree(repair[mode], start, capacity);
    nodes = layout.nodes;
    columns = layout.columns;
    const forward = mode === 'forward';
    const levels = forward ? ['Source','Finding','Evidence','Action'] : ['Goal','Check','Reason','Evidence'];
    const height = 110 + Math.max(...nodes.map(n => n.depth)) * 126;
    const edges = [], cards = [];
    nodes.forEach(n => {
      const label = n.node.label;
      const summary = label.startsWith('Recheck ·');
      n.kind = summary ? 'Recheck' : label.startsWith('SyntaxError') ? 'Syntax' : levels[n.depth] || 'Detail';
      const kind = n.kind.toLowerCase();
      const top = 17 + n.depth * 126;
      if (n.parent) {
        const from = top - 48, mid = top - 24;
        edges.push(`<path data-node="${n.id}" vector-effect="non-scaling-stroke"
          d="M${n.parent.x} ${from} C${n.parent.x} ${mid + 9} ${n.x} ${mid - 9} ${n.x} ${top - 6}"/>`);
      }
      const title = n.depth ? label : forward ? 'Python source' : 'Verify the repair';
      cards.push(`<button type="button" class="map-node kind-${kind} ${n.depth ? 'child-node' : 'root-node'} ${nodes.some(c => c.parent === n) ? 'has-output' : ''}"
        data-node="${n.id}" title="${escapeHtml(label)}" style="left:${n.x/10}%;top:${top}px">
        <small>${n.kind}</small><span>${escapeHtml(title)}</span></button>`);
    });
    map.dataset.direction = mode;
    map.querySelectorAll('[data-mode]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    map.querySelector('output').textContent = `${start + 1}–${start + columns} of ${layout.total}`;
    map.querySelector('[data-step="-1"]').disabled = !start;
    map.querySelector('[data-step="1"]').disabled = start + columns >= layout.total;
    plot.style.cssText = `--cols:${columns};height:${height}px;min-width:${columns * 171}px`;
    plot.innerHTML = `<svg aria-hidden="true" viewBox="0 0 1000 ${height}" preserveAspectRatio="none">${edges.join('')}</svg>${cards.join('')}`;
    scroller.scrollLeft = 0;
    select(nodes.find(n => !nodes.some(c => c.parent === n)).id);
  }
  map.onclick = event => {
    const button = event.target.closest('button');
    if (!button) return;
    if (button === expand) {
      if (dialog.open) return dialog.close();
      dialog.append(map);
      expand.textContent = '×';
      expand.setAttribute('aria-label', expand.title = 'Close graph');
      dialog.showModal();
      expand.focus();
      return;
    }
    if (button.dataset.node !== undefined) return select(Number(button.dataset.node));
    if (button.dataset.mode) {
      mode = button.dataset.mode;
      start = 0;
    } else {
      start = Math.max(0, start + Number(button.dataset.step) * pageSize());
    }
    draw();
  };
  draw();
  const observer = new ResizeObserver(() => {
    if (!map.isConnected) return observer.disconnect();
    if (!scroller.clientWidth) return;
    const next = pageSize();
    if (next !== map.capacity) {
      map.capacity = next;
      start = Math.floor(start / next) * next;
      draw();
    }
  });
  observer.observe(scroller);
}
