// One bilingual search dialog for the whole archive, including nested pages.
(function(){
  'use strict';
  // Match the two scripts without changing the spelling used for display.
  const latin={а:'a',б:'b',в:'v',г:'g',д:'d',е:'e',ё:'e',ж:'zh',з:'z',и:'i',й:'y',к:'k',л:'l',
    м:'m',н:'n',о:'o',п:'p',р:'r',с:'s',т:'t',у:'u',ф:'f',х:'kh',ц:'ts',ч:'ch',ш:'sh',щ:'shch',
    ъ:'',ы:'y',ь:'',э:'e',ю:'yu',я:'ya'};
  const word=/[\p{L}\p{N}][\p{L}\p{N}\p{M}]*/gu;
  const tokens=text=>text.replace(/\bno\.?(?=\s*\d)/gi,' ').match(word)||[];
  // Reader shorthand, not an equivalence for every occurrence of English “fill”.
  const aliases=new Map([['fill','filippov']]);
  function key(value){
    return value.toLowerCase().replace(/[а-яё]/g,c=>latin[c]).normalize('NFD').replace(/\p{M}/gu,'')
      .replace(/^dzho$/,'joe').replace(/dzh/g,'j').replace(/ph/g,'f').replace(/y$/,'i')
      .replace(/([a-z])\1+/g,'$1');
  }
  // Expand a complete term at query time, keeping original prefixes searchable.
  const vocabulary=new Map();
  for(const pair of [['концерт','concerto'],['школа','school'],['тромбон','trombone'],['этюд','etude']]){
    const forms=pair.map(key);
    for(const form of forms)vocabulary.set(form,forms);
  }
  function terms(query){
    const groups=new Map();
    for(const token of tokens(query)){
      const term=key(aliases.get(token.toLowerCase())||token);
      if(!term)continue;
      const forms=vocabulary.get(term)||[term];
      groups.set(forms[0],forms);
    }
    return [...groups.values()];
  }
  function relevance(item,term){
    const start=' '+term, exact=start+' ', prefix=/^\d+$/.test(term)?exact:start;
    let score=0;
    if(item.title.includes(exact))score=40;
    else if(item.body.includes(exact))score=24;
    else if(item.title.includes(prefix))score=16;
    else if(item.body.includes(prefix))score=4;
    // Prefer a named profile to an incidental mention in a long article.
    if(item.anchor.startsWith(term)&&!item.anchor.includes('-')&&item.title.includes(prefix))score+=30;
    return score;
  }
  function createSearch(rows){
    // Normalize each distinct word only once, not on every keystroke.
    const keys=new Map();
    function indexed(text){
      const words=tokens(text).map(token=>{
        if(!keys.has(token))keys.set(token,key(token));
        return keys.get(token);
      });
      return ' '+words.join(' ')+' ';
    }
    const entries=rows.map(([url,page,heading,text])=>({url,page,heading,text,
      lang:url.startsWith('en/')?'en':'ru',title:indexed(heading),body:indexed(text),
      anchor:key(url.split('#')[1].replace(/^[a-z]-/,''))}));
    return function search(query,lang){
      const wanted=terms(query);
      if(!wanted.length)return [];
      const phrases=[0,1].map(i=>' '+wanted.map(forms=>forms[i]||forms[0]).join(' ')+' ');
      const hits={ru:[],en:[]};
      for(const item of entries){
        let score=0;
        for(const forms of wanted){
          let best=0;
          for(const form of forms)best=Math.max(best,relevance(item,form));
          if(!best){score=0;break;}
          score+=best;
        }
        if(!score)continue;
        const phrase=phrases[item.lang==='ru'?0:1];
        if(item.title===phrase)score+=25;
        else if(item.title.includes(phrase))score+=5;
        if(item.url.endsWith('#biography')&&item.title.includes(' '+wanted[0][0]+' '))score+=35;
        hits[item.lang].push({item,score});
      }
      // Both languages stay visible even when one edition has many more mentions.
      const first=hits[lang],second=hits[lang==='ru'?'en':'ru'];
      for(const group of [first,second])group.sort((a,b)=>b.score-a.score);
      const result=[];
      for(let i=0;i<Math.max(first.length,second.length);i++){
        if(first[i])result.push(first[i].item);
        if(second[i])result.push(second[i].item);
      }
      return result;
    };
  }
  if(typeof module!=='undefined'&&module.exports){module.exports=createSearch;return;}

  const opener=document.querySelector('.search-open');
  if(!opener||typeof HTMLDialogElement==='undefined'||!HTMLDialogElement.prototype.showModal)return;
  const lang=document.documentElement.lang,en=lang==='en';
  const script=document.currentScript, root=new URL('../',script.src);
  const indexURL=new URL(script.dataset.index,script.src);
  function el(tag,cls,text){
    const node=document.createElement(tag);
    node.className=cls;
    if(text)node.textContent=text;
    return node;
  }
  const dialog=el('dialog','site-search'), bar=el('div','search-bar');
  const label=opener.getAttribute('aria-label');
  dialog.setAttribute('aria-label',label);
  const field=el('input','search-field');
  field.type='search';field.autocomplete='off';field.spellcheck=false;field.maxLength=160;
  field.setAttribute('aria-label',label);
  field.placeholder=en?'Name, work or keyword':'Имя, произведение или слово';
  const close=el('button','search-close','×');
  close.type='button';close.setAttribute('aria-label',en?'Close search':'Закрыть поиск');
  const prompt=en?'Search in Russian and English':'Поиск на русском и английском';
  const hint=el('p','search-hint',prompt);
  hint.setAttribute('role','status');
  const list=el('div','search-list'), examples=el('div','search-examples');
  list.id='search-results';field.setAttribute('aria-controls',list.id);
  for(const name of (en?['Blazhevich','Филиппов','Joe']:['Блажевич','Filippov','Джо'])){
    const button=el('button','',name);
    button.type='button';
    button.addEventListener('click',()=>{field.value=name;field.focus();update();});
    examples.append(button);
  }
  bar.append(field,close);
  dialog.append(bar,hint,examples,list);
  document.body.append(dialog);
  const pageText='fragmentDirective' in document?new Map():null;
  const fold=text=>text.toLowerCase().replace(/\s+/g,' ');
  let search,loading=false,failed=false;
  function load(){
    if(search||loading)return;
    failed=false;loading=true;
    const data=document.createElement('script');
    data.src=indexURL;
    data.onload=data.onerror=()=>{
      try{
        if(Array.isArray(data.rows)){
          search=createSearch(data.rows);
          // Text directives search the whole document, not just the #id section.
          if(pageText)for(const [url,page,heading,text] of data.rows){
            const path=url.split('#')[0];
            pageText.set(path,(pageText.get(path)||fold(page))+'\n'+fold(heading)+'\n'+fold(text));
          }
        }
      }finally{
        data.remove();loading=false;failed=!search;update();
      }
    };
    document.head.append(data);
  }
  function matches(text,wanted){
    const spans=[];
    for(const match of text.matchAll(word)){
      const normalized=key(match[0]);
      if(wanted.some(t=>/^\d+$/.test(t)?normalized===t:normalized.startsWith(t)))
        spans.push({start:match.index,end:match.index+match[0].length,exact:wanted.includes(normalized)});
    }
    return spans;
  }
  function highlight(node,text,spans,from=0,to=text.length){
    let offset=from;
    if(from)node.append('…');
    for(const {start,end} of spans){
      if(start<from||end>to)continue;
      node.append(text.slice(offset,start),el('mark','',text.slice(start,end)));
      offset=end;
    }
    node.append(text.slice(offset,to));
    if(to<text.length)node.append('…');
  }
  function result(item,wanted){
    const {heading,page,text}=item;
    const link=el('a','search-hit');
    link.href=new URL(item.url,root);link.lang=link.hreflang=item.lang;
    const source=el('span','search-source');
    source.append(el('b','',item.lang.toUpperCase()),heading&&heading!==page?page:'');
    const title=el('strong','search-title');
    const titleHits=matches(heading||page,wanted);
    highlight(title,heading||page,titleHits);
    link.append(source,title);
    if(text){
      const spans=matches(text,wanted), hit=spans.find(s=>s.exact)||spans[0];
      const pos=hit?hit.start:0;
      // Keep the normal #id fallback. In long sections jump directly to the
      // matching words, using only public page text, never the typed query.
      if(pos>240&&!titleHits.length&&pageText){
        const phrase=text.slice(pos).match(/^[\p{L}\p{N}\p{M}]+(?:\s+[\p{L}\p{N}\p{M}]+)?/u)[0];
        const body=pageText.get(item.url.split('#')[0]),needle=fold(phrase);
        const first=body.indexOf(needle);
        if(first>=0&&!body.includes(needle,first+1))link.hash+=':~:text='+encodeURIComponent(phrase);
      }
      const from=pos>60?text.lastIndexOf(' ',pos-45)+1:0;
      const end=text.indexOf(' ',from+134);
      const snippet=el('span','search-snippet');
      highlight(snippet,text,spans,from,end<0?text.length:end);
      link.append(snippet);
    }
    return link;
  }
  function update(){
    const query=field.value.trim(), wanted=terms(query).flat();
    list.replaceChildren();list.scrollTop=0;examples.hidden=!!query;
    if(failed){
      hint.textContent=en?'Search could not load.':'Не удалось загрузить поиск.';
      const retry=el('button','search-more',en?'Try again':'Попробовать снова');
      retry.addEventListener('click',()=>{field.focus();load();update();});list.append(retry);return;
    }
    if(!query){hint.textContent=prompt;return;}
    if(!search){hint.textContent=en?'Loading the index…':'Загружаем указатель…';return;}
    const hits=search(query,lang);
    if(!hits.length){
      hint.textContent=en?'No matches. Try a shorter name.':'Ничего не найдено. Попробуйте начало слова.';
      return;
    }
    const ru=hits.filter(hit=>hit.lang==='ru').length;
    hint.textContent=(en?'Matches':'Найдено')+` · RU ${ru} · EN ${hits.length-ru}`;
    let shown=0;
    const more=el('button','search-more',en?'Show more':'Показать ещё');
    function next(){
      const batch=hits.slice(shown,shown+12).map(item=>result(item,wanted));
      list.append(...batch);
      if(shown)batch[0].focus();
      shown+=batch.length;
      if(shown<hits.length)list.append(more);else more.remove();
    }
    more.addEventListener('click',next);next();
  }
  field.addEventListener('input',update);
  dialog.addEventListener('keydown',event=>{
    if(event.isComposing||event.ctrlKey||event.metaKey||event.altKey)return;
    const links=[...list.querySelectorAll('a')];
    if(event.key==='Escape'){event.preventDefault();dialog.close();return;}
    if(!links.length)return;
    if(event.target===field&&event.key==='Enter'){event.preventDefault();links[0].click();return;}
    const i=links.indexOf(event.target);
    if(i<0&&event.target!==field)return;
    if(event.key==='ArrowDown'||event.key==='ArrowUp'){
      event.preventDefault();
      if(event.key==='ArrowDown')links[Math.min(i+1,links.length-1)].focus();
      else (links[i-1]||field).focus();
    }
  });
  function openSearch(){
    if(!dialog.open)dialog.showModal();
    field.focus();field.select();load();update();
  }
  opener.addEventListener('click',openSearch);
  opener.hidden=false;
  close.addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',event=>{
    if(event.target.closest('a'))dialog.close();
    if(event.target!==dialog)return;
    const r=dialog.getBoundingClientRect();
    if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();
  });
  document.addEventListener('keydown',event=>{
    if(!(event.ctrlKey||event.metaKey)||event.altKey||event.shiftKey||event.code!=='KeyK')return;
    if(document.querySelector('dialog[open]:not(.site-search)'))return;
    event.preventDefault();openSearch();
  });
})();
