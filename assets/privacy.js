(() => {
  const foot = document.querySelector('footer .foot-fine') || document.querySelector('footer');
  if (!foot || !/^https?:$/.test(location.protocol)) return;
  const en = document.documentElement.lang === 'en';
  const t = (ru, english) => en ? english : ru;
  const read = key => document.cookie.split('; ').find(v => v.startsWith(key+'='))?.split('=')[1];
  function store(key, value) {
    const until = new Date();
    const day = until.getUTCDate();
    until.setUTCMonth(until.getUTCMonth()+6, 1);
    until.setUTCDate(Math.min(day,new Date(Date.UTC(until.getUTCFullYear(),until.getUTCMonth()+1,0)).getUTCDate()));
    document.cookie = `${key}=${value}; Path=/; SameSite=Lax; Expires=${until.toUTCString()}${location.protocol==='https:'?'; Secure':''}`;
  }
  // Never reuse a language preference for analytics consent.
  const key = 'blz_choice_v1';
  const saved = read(key);
  if (saved === 'all' && read('blz_lang') === 'en' && location.pathname === '/' && !location.hash && !location.search && !document.referrer) {
    location.replace('/en/index.html'); return;
  }
  document.addEventListener('click', e => {
    const a = e.target.closest('a[hreflang],a[lang]');
    const lang = a?.hreflang || a?.lang;
    if (read(key)==='all' && ['ru','en'].includes(lang) && a.origin===location.origin) store('blz_lang',lang);
  });
  const label = t('Конфиденциальность и cookie','Privacy and cookies');
  const edit = document.createElement('button');
  edit.textContent = label; edit.className='blz-edit'; foot.append(' · ', edit);
  const panel = document.createElement('section');
  panel.className='blz-cookie'; panel.setAttribute('aria-label',label);
  panel.innerHTML = `<div>${t('Мы запоминаем ваш выбор cookie. С вашего разрешения сохраним и язык сайта.','We remember your cookie choice. With your permission we’ll also remember your language.')}</div>
    <div class="blz-options" hidden>
    <label><input type="checkbox"> ${t('Запоминать язык','Remember language')}</label>
    <div>${t('Статистика Hostinger основана на запросах к серверу и не зависит от выбора cookie.','Hostinger statistics use server requests independently of your cookie choice.')}</div>
    <details><summary>${label}</summary>
    <p>${t('Для работы и защиты blazhevich.tech, поиска ошибок и оценки посещаемости хостинг Hostinger обрабатывает IP-адрес, страну, время запроса, адрес страницы или файла, код ответа и сведения о браузере и системе. По данным Hostinger, журналы доступа хранятся до 7 дней. Этот срок относится к журналам, а не к сводным отчётам.','To serve and protect blazhevich.tech, diagnose errors and measure traffic, Hostinger processes IP address, country, request time, page or file URL, response status and browser and operating system details. Hostinger reports retaining access logs for up to 7 days. This period applies to logs, not aggregate reports.')}
    <a href="https://www.hostinger.com/support/how-long-hostinger-keeps-website-access-logs/">Hostinger</a></p>
    <p>${t('Ноты. Адрес почты нужен для отправки одноразового кода, не для рассылок. Для ограничения частоты запросов сайт сверяет хеши адреса и IP за последний час. Необходимый cookie BLZscores сохраняет доступ к PDF в этом браузере до конца сеанса, но не дольше суток.','Sheet music. Your email is used to send a one-time code, not for newsletters. To limit requests, we compare hashes of email and IP addresses from the past hour. The necessary BLZscores cookie keeps PDFs available in this browser for the session, up to 24 hours.')}</p>
    <p>${t('Вопросы о данных и запросы на их исправление или удаление можно направить редакции. Для ответа редакция использует ваш адрес и содержание письма.','Contact the editors with privacy questions or requests to correct or delete data. The editors use your email address and message to reply.')} <a href="mailto:tbn@blazhevich.blazhevich.tech">tbn@blazhevich.blazhevich.tech</a></p>
    <p>${t('Cookie. blz_choice_v1 хранит выбор, blz_lang — язык при прямом входе на главную. Срок каждого — 6 месяцев с момента записи. Измените выбор внизу страницы или удалите cookie в браузере. Выбор касается только настроек языка.','Cookies. blz_choice_v1 stores your choice; blz_lang sets the language for direct visits to the homepage. Each lasts six months from the last update. Change settings in the footer or clear cookies in your browser. This choice concerns language preferences only.')}</p></details></div>
    <div class="blz-actions"><button id="blz-all">${t('Принять все','Accept all')}</button><button id="blz-min">${t('Только необходимые','Necessary only')}</button><button id="blz-more">${t('Настроить','Settings')}</button></div>`;
  panel.hidden = ['all','min'].includes(saved); document.body.append(panel);
  const box = panel.querySelector('input'), options = panel.querySelector('.blz-options'), more = panel.querySelector('#blz-more');
  let fromFoot = false;
  function open() {
    panel.hidden = options.hidden = false; box.checked = read(key)==='all';
    more.textContent=t('Сохранить','Save'); box.focus();
  }
  function save(all) {
    store(key,all?'all':'min');
    if (all) store('blz_lang',en?'en':'ru');
    else document.cookie='blz_lang=; Path=/; Max-Age=0; SameSite=Lax';
    panel.hidden=true; panel.querySelector('details').open=false;
    if (fromFoot) edit.focus();
  }
  edit.onclick=()=>{fromFoot=true;open()};
  more.onclick=()=>options.hidden?open():save(box.checked);
  panel.querySelector('#blz-all').onclick=()=>save(true);
  panel.querySelector('#blz-min').onclick=()=>save(false);
})();