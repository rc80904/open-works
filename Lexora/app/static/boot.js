try {
  const saved = JSON.parse(localStorage.getItem('lexora.appearance') || '{}');
  document.documentElement.dataset.theme = saved.theme || 'system';
  if (/^#[0-9a-f]{6}$/i.test(saved.accent)) document.documentElement.style.setProperty('--accent', saved.accent);
} catch { document.documentElement.dataset.theme = 'system'; }
