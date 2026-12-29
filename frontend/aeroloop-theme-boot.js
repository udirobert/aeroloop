(function () {
  try {
    const q = new URLSearchParams(location.search).get('theme');
    const legacy = localStorage.getItem('aeroloop-dash-theme') || localStorage.getItem('aeroloop-east-africa-theme');
    const stored = localStorage.getItem('aeroloop-theme') || legacy;
    const preferred = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    const theme = q || stored || preferred;
    document.body.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  } catch (e) {
    document.body.dataset.theme = 'light';
    document.documentElement.style.colorScheme = 'light';
  }
})();
