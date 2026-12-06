const form = document.getElementById('loginForm');
const email = document.getElementById('email');
const password = document.getElementById('password');
const toggle = document.getElementById('toggle');
const error = document.getElementById('error');
const submitBtn = document.getElementById('submit');

// Show / hide password
toggle.addEventListener('click', () => {
  const hidden = password.type === 'password';
  password.type = hidden ? 'text' : 'password';
  toggle.textContent = hidden ? 'Hide' : 'Show';
  toggle.setAttribute('aria-label', hidden ? 'Hide password' : 'Show password');
});

// Validate and submit
form.addEventListener('submit', (e) => {
  e.preventDefault();
  email.classList.remove('invalid');
  password.classList.remove('invalid');
  error.textContent = '';

  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value)) {
    email.classList.add('invalid');
    error.textContent = 'Enter your institutional email, like you@college.edu.';
    email.focus();
    return;
  }

  if (!password.value) {
    password.classList.add('invalid');
    error.textContent = 'Enter your password.';
    password.focus();
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = 'Signing in…';

  // TODO: send email + password to your authentication API here
});
