// Without dialog support, a thumbnail is still a direct link to the scan.
const viewer = document.querySelector('.scores dialog');
if (viewer && viewer.showModal) {
  const pages = viewer.querySelector('.scan-pages');
  const zoom = viewer.querySelector('.scan-view button');
  const image = zoom.querySelector('img');
  const title = viewer.querySelector('strong');
  function setZoom(value) {
    zoom.setAttribute('aria-pressed', String(value));
    zoom.parentElement.scrollTo(0, 0);
  }
  zoom.onclick = () => setZoom(zoom.getAttribute('aria-pressed') !== 'true');
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close();
  });
  for (const scan of document.querySelectorAll('.scores .scan')) {
    scan.setAttribute('aria-haspopup', 'dialog');
    scan.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const item = scan.closest('article');
      title.textContent = item.querySelector('h3').textContent;
      pages.replaceChildren();
      for (const link of item.querySelectorAll('[hidden] a')) {
        const button = document.createElement('button');
        button.textContent = link.textContent;
        button.onclick = () => {
          for (const other of pages.children) other.setAttribute('aria-pressed', String(other === button));
          image.src = link.href;
          image.alt = title.textContent + ': ' + link.textContent;
          setZoom(false);
        };
        pages.append(button);
      }
      pages.firstElementChild.click();
      viewer.showModal();
    });
  }
}

// Fragment links and :target also work without this enhancement.
const duets = document.querySelector('.duet-index');
if (duets) {
  const numbers = [...duets.querySelectorAll('.duet-numbers a')];
  const copy = duets.querySelector('button');
  const languageLinks = document.querySelectorAll('a.lang');
  const ru = document.documentElement.lang === 'ru';
  const label = copy.textContent;
  let selected;
  function updateDuet() {
    const target = numbers.find(a => a.hash === location.hash);
    const next = target || numbers[0];
    if (next !== selected) copy.textContent = label;
    selected = next;
    if (!CSS.supports('selector(:has(*))')) {
      duets.querySelector('#duet-1').classList.toggle('duet-default', !target);
    }
    for (const a of numbers) {
      if (a === selected) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    }
    for (const a of languageLinks) a.hash = target ? target.hash : '';
  }
  updateDuet();
  window.addEventListener('hashchange', updateDuet);
  if (navigator.clipboard?.writeText) {
    copy.hidden = false;
    copy.addEventListener('click', async () => {
      const from = location.hash;
      const url = new URL(selected.href);
      url.search = '';
      try {
        await navigator.clipboard.writeText(url.href);
        if (location.hash === from) copy.textContent = ru ? 'Ссылка скопирована' : 'Link copied';
      } catch {
        if (location.hash !== from) return;
        location.hash = url.hash;
        copy.textContent = ru ? 'Скопируйте адрес страницы' : 'Copy the page address';
      }
    });
  }
}
