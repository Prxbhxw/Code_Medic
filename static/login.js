let registering = false;
const form = document.getElementById('authForm');
const errorBox = document.getElementById('authError');
const password = document.getElementById('password');
const confirmPassword = document.getElementById('confirmPassword');
function setMode(register) {
  registering = register;
  document.getElementById('loginTab').classList.toggle('active', !register);
  document.getElementById('registerTab').classList.toggle('active', register);
  document.getElementById('loginTab').setAttribute('aria-pressed', String(!register));
  document.getElementById('registerTab').setAttribute('aria-pressed', String(register));
  document.getElementById('authTitle').textContent = register ? 'Your workspace starts here' : 'Welcome back';
  document.getElementById('authDescription').textContent = register ? 'Create an account to save your chats and reports.' : 'Log in to continue to your workspace.';
  document.getElementById('confirmGroup').hidden = !register;
  document.getElementById('usernameHint').hidden = !register;
  document.getElementById('passwordHint').hidden = !register;
  confirmPassword.required = register;
  password.minLength = register ? 8 : 1;
  password.autocomplete = register ? 'new-password' : 'current-password';
  password.value = '';
  confirmPassword.value = '';
  password.type = 'password';
  document.getElementById('showPassword').textContent = 'Show';
  document.getElementById('showPassword').setAttribute('aria-pressed', 'false');
  document.getElementById('showPassword').setAttribute('aria-label', 'Show password');
  document.getElementById('authSubmit').textContent = register ? 'Create account →' : 'Log in →';
  document.getElementById('authFooter').innerHTML = register ? 'Already have an account? <button type="button" id="switchMode">Log in</button>' : 'New here? <button type="button" id="switchMode">Create an account</button>';
  errorBox.hidden = true;
}
document.getElementById('loginTab').addEventListener('click', () => setMode(false));
document.getElementById('registerTab').addEventListener('click', () => setMode(true));
document.getElementById('authFooter').addEventListener('click', e => { if(e.target.closest('button')) setMode(!registering); });
document.getElementById('showPassword').addEventListener('click', e => {
  const show = password.type === 'password';
  password.type = show ? 'text' : 'password';
  e.target.textContent = show ? 'Hide' : 'Show';
  e.target.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  e.target.setAttribute('aria-pressed', String(show));
});
form.addEventListener('submit', async e => {
  e.preventDefault();
  errorBox.hidden = true;
  if(registering && password.value !== confirmPassword.value) {
    errorBox.textContent = 'Your passwords do not match.';
    errorBox.hidden = false;
    confirmPassword.focus();
    return;
  }
  const buttons = document.querySelectorAll('button');
  buttons.forEach(b => b.disabled = true);
  const submit = document.getElementById('authSubmit');
  submit.textContent = registering ? 'Creating your account…' : 'Logging in…';
  try {
    const response = await fetch('/api/auth/' + (registering ? 'register' : 'login'), {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({username:document.getElementById('username').value.trim(),password:password.value})
    });
    const data = await response.json();
    if(!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check your username and password.');
    window.location.replace('/');
  } catch(error) {
    errorBox.textContent = error.message === 'Failed to fetch' ? 'Could not reach CodeMedic. Please try again.' : error.message;
    errorBox.hidden = false;
    buttons.forEach(b => b.disabled = false);
    submit.textContent = registering ? 'Create account →' : 'Log in →';
  }
});
