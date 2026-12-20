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
