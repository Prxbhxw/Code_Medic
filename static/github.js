const el = id => document.getElementById(id);
const panel = el('githubFix');
const source = el('qualityCodeInput');
const replacement = el('ghReplacement');
const status = el('ghStatus');
const token = el('ghToken');
const fields = panel.querySelector('fieldset');
const inputs = () => [el('ghRepo').value.trim(), el('ghBase').value.trim(),
  el('ghFile').value.trim(), source.value, replacement.value];
let pending;

function reset() {
  pending = null;
  el('ghReview').hidden = true;
  status.textContent = '';
}
panel.addEventListener('input', reset);
source.addEventListener('input', reset);
window.addEventListener('pagehide', () => { reset(); token.value = ''; });

el('ghUse').onclick = () => {
  reset();
  panel.open = true;
  panel.scrollIntoView({block:'start'});
  if (source.value.trim() !== el('diffOriginalCode').textContent.trim()) {
    status.textContent = 'The editor changed. Generate a fresh suggestion first.';
    return;
  }
  replacement.value = el('diffImprovedCode').textContent;
  replacement.focus({preventScroll:true});
};

async function github(repo, path, method = 'GET', body) {
  // Bypass the local API wrapper, which redirects to login on any 401.
  const response = await nativeFetch('https://api.github.com/repos/' + repo + path, {
    method, redirect:'error', credentials:'omit', cache:'no-store',
    headers:{Authorization:'Bearer ' + token.value.trim(), 'Content-Type':'application/json'},
    body:JSON.stringify(body), signal:AbortSignal.timeout(30000)
  });
  if (!response.ok) throw Error('GitHub ' + response.status + ' — ' +
    ({401:'Check your token.',403:'Check repository permissions or rate limits.',
      404:'Check the repository, branch, file and token access.',
      409:'File conflict. Preview again.',422:'GitHub rejected the change. Check branch rules.'}[response.status] || 'Request failed.'));
  return response.json();
}

function encode(text) {
  let binary = '';
  for (const byte of new TextEncoder().encode(text)) binary += String.fromCharCode(byte);
  return btoa(binary);
}

async function preview() {
  reset();
  const snapshot = inputs();
  const [repo, base, file, before, after] = snapshot;
  const parts = file.split('/');
  if (!/^[\w-]+\/[\w.-]+$/.test(repo) || /^\.{1,2}$/.test(repo.split('/')[1]) ||
      !base || !file.endsWith('.py') || parts.some(p => !p || p === '.' || p === '..' || p.includes('\\')))
    throw Error('Enter owner/repository, a branch and a relative .py path.');
  if (!token.value.trim() || !before.trim() || !after.trim()) throw Error('Provide a token, faulty code and replacement.');
  const head = '/git/ref/heads/' + base.split('/').map(encodeURIComponent).join('/');
  if (base.split('/').some(p => !p || p === '.' || p === '..')) throw Error('Invalid branch.');
  const ref = await github(repo, head);
  const sha = ref.object.sha;
  const path = '/contents/' + parts.map(encodeURIComponent).join('/');
  const blob = await github(repo, path + '?ref=' + sha);
  if (blob.type !== 'file' || blob.encoding !== 'base64' || blob.size > 200000)
    throw Error('Select a regular UTF-8 Python file under 200 KB.');
  const raw = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(
    Uint8Array.from(atob(blob.content), c => c.charCodeAt(0)));
  const edit = makeEdit(raw, before, after);
  if (edit.content.length > 50000) throw Error('Syntax checks support up to 50,000 characters.');
  const check = await fetch('/api/check-python', {method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({code:edit.content.replace(/^\uFEFF/,'')})});
  if (!check.ok) throw Error('Could not check Python syntax.');
  const result = await check.json();
  if (!result.valid) throw Error('Python line ' + result.line + ' — ' + result.message);
  if (JSON.stringify(inputs()) !== JSON.stringify(snapshot)) throw Error('Inputs changed. Preview again.');
  const branch = 'codemedic/fix-' + crypto.randomUUID().slice(0,12);
  pending = {snapshot,repo,base,branch,head,sha,path,blobSha:blob.sha,content:edit.content};
  el('ghTarget').textContent = repo + ' / ' + file + ' · line ' + edit.line + ' · ' + base + ' → ' + branch;
  el('ghChanges').textContent = edit.diff;
  el('ghReview').hidden = false;
  status.textContent = 'Syntax passed. Review the changes before committing. No tests have run.';
}

async function commit() {
  const job = pending;
  reset();
  if (!job || JSON.stringify(inputs()) !== JSON.stringify(job.snapshot)) throw Error('Preview the current code first.');
  const {repo,base,head,sha,branch,path,blobSha,content} = job;
  if ((await github(repo,head)).object.sha !== sha) throw Error('Base branch changed. Preview again.');
  await github(repo,'/git/refs','POST',{ref:'refs/heads/' + branch,sha});
  try {
    await github(repo,path,'PUT',{branch,sha:blobSha,content:encode(content),message:'Fix ' + job.snapshot[2] + ' with Code Medic'});
  } catch (error) {
    throw Error('Created ' + branch + '. Check it on GitHub before retrying. ' + error.message);
  }
  status.textContent = 'Committed to ' + branch + '. ';
  const link = document.createElement('a');
  link.href = 'https://github.com/' + repo + '/compare/' + encodeURIComponent(base) + '...' + branch + '?expand=1';
  link.textContent = 'Review and open a pull request';
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  status.append(link);
}

for (const [id, action] of [['ghPreview',preview],['ghCommit',commit]]) {
  el(id).onclick = async () => {
    fields.disabled = true;
    source.readOnly = true;
    try { await action(); }
    catch (error) { status.textContent = error.message; }
    finally {
      fields.disabled = false;
      source.readOnly = false;
      if (action === commit) token.value = '';
    }
  };
}

function makeEdit(raw, before, after) {
  // Match complete lines and retain the file's original line separators outside the edit.
  const lines = raw.split('\n').map(s => s.replace(/\r$/, ''));
  const old = before.replace(/\n$/, '').split('\n');
  const next = after.replace(/\n$/, '').split('\n');
  const matches = [];
  for (let i = 0; i <= lines.length - old.length; i++) {
    if (old.every((s,j) => s === lines[i+j])) matches.push(i);
    if (matches.length > 1) break;
  }
  if (matches.length !== 1) throw Error('Expected one exact match. Include unique surrounding lines and original indentation.');
  const i = matches[0];
  const pieces = raw.split('\n');
  const cr = pieces[i+old.length-1].endsWith('\r') ? '\r' : '';
  pieces.splice(i, old.length, next.join(raw.includes('\r\n') ? '\r\n' : '\n') + cr);
  const content = pieces.join('\n');
  if (content === raw) throw Error('No changes to commit.');
  return {content,line:i+1,diff:[...old.map(s => '- ' + s),...next.map(s => '+ ' + s)].join('\n')};
}
