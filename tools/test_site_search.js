'use strict';
// node tools/test_site_search.js after build.py — query the same archive the browser loads.
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const assets=path.join(__dirname,'../site/assets');
const file=fs.readdirSync(assets).find(name=>/^search-data\.[a-f0-9]+\.js$/.test(name));
const data=fs.readFileSync(path.join(assets,file),'utf8');
const rows=JSON.parse(data.slice(data.indexOf('=')+1,data.lastIndexOf(';')));
const createSearch=require('../src/search.js');
const search=createSearch(rows);
for(const [slug,ru,en] of [
  ['rochut','Жоаннес Рошю','Joannes Rochut'],
  ['gibson','Уильям Гибсон','William Gibson'],
  ['bollinger','Блэр Боллинджер','Blair Bollinger']
]){
  for(const [lang,name] of [['ru',ru],['en',en]]){
    const card=(lang==='en'?'en/':'')+`people/${slug}.html#main`;
    assert.equal(search(name,lang)[0]?.url,card,name);
    assert.ok(search(name.split(' ')[1],lang).slice(0,5).some(hit=>hit.url===card),name);
  }
}
for(const [queries,destination] of [
  [['Блажевич','blazhevich','BlazheviCH'],'index.html#biography'],
  [['Филиппов','Fill','Filippov','филИП','Nikolai Филиппов'],'moscow.html#filippov'],
  [['Пигузов','Piguzov'],'leningrad.html#l-piguzov'],
  ...Array.from({length:13},(_,i)=>{
    const n=i+1;
    return [[`концерт ${n}`,`Концерт № ${n}`,`Concerto No. ${n}`],`concertos/${n}.html#main`];
  })
]){
  for(const query of queries){
    for(const lang of ['ru','en']){
      const links=search(query,lang).slice(0,2).map(hit=>hit.url);
      const pair=[destination,'en/'+destination];
      assert.deepEqual(links,lang==='en'?pair.reverse():pair,`${lang} ${query}: ${links}`);
    }
  }
}
// Keep the score entries reachable alongside the new bilingual articles.
for(const n of [2,5]){
  for(const [lang,query] of [['ru',`Концерт № ${n}`],['en',`Concerto No. ${n}`]]){
    const score=(lang==='en'?'en/':'')+`works.html#score-concerto-${n}`;
    assert.ok(search(query,lang).slice(0,6).some(hit=>hit.url===score),score);
  }
}
for(const q of ['Джо','Joe','joe','JOE']){
  const hits=search(q,'ru');
  assert.ok(hits[0].url.startsWith('news/') && /\bJoe\b|Джо /.test(hits[0].text),q);
  assert.equal(hits[1].url,'en/us-schools.html#us37');
  assert.match(hits[1].text,/Joe Alessi/);
  assert.deepEqual(search(q,'en').slice(0,2),[hits[1],hits[0]],'en '+q);
}
// Exercise the dialog's actual links with a local index and no network.
function joeLinks(index){
  let field,data;
  const links=[];
  class Element extends URL{
    constructor(tag){super('file:///');if(tag==='a')links.push(this);if(tag==='input')field=this;}
    addEventListener(type,fn){this[type]=fn;}
    setAttribute(){} getAttribute(){} showModal(){} focus(){} select(){} append(){} remove(){} replaceChildren(){}
  }
  const opener=new Element(),document={fragmentDirective:{},documentElement:{lang:'ru'},body:new Element(),
    querySelector:()=>opener,createElement:tag=>new Element(tag),addEventListener(){},
    currentScript:{src:'file:///assets/search.js',dataset:{index:'data.js'}},head:{append(script){data=script;}}};
  require('node:vm').runInNewContext(fs.readFileSync(require.resolve('../src/search.js'),'utf8'),
    {document,URL,HTMLDialogElement:Element});
  field.value='Joe';opener.click();data.rows=index;data.onload();
  return links.map(link=>link.pathname+link.hash);
}
const deep='word '.repeat(50)+'Joe Alessi';
assert.deepEqual(joeLinks([
  ['a.html#one','A','First','Joe Alessi'],['a.html#two','A','Second',deep],
  ['b.html#one','B','JOE ALESSI',''],['b.html#two','B','Second',deep],
  ['c.html#one','C','First',deep]
]).sort(),['/a.html#one','/a.html#two','/b.html#one','/b.html#two','/c.html#one:~:text=Joe%20Alessi']);
assert.ok(joeLinks(rows).some(url=>url.endsWith(':~:text='+encodeURIComponent('Джо Кэсуэлл'))));
assert.deepEqual(search('    ','ru'),[]);
assert.deepEqual(search('Fill','ru'),search('Филиппов','ru'));
assert.ok(search('Fill','ru').every(hit=>/филиппов|filippov/i.test(hit.heading+' '+hit.text)));
for(const [ru,en] of [['школа','school'],['концерт','concerto'],['тромбон','trombone'],['этюд','étude']]){
  const hits=search(ru,'ru');
  assert.deepEqual(hits.slice(0,2).map(h=>h.lang),['ru','en'],ru);
  assert.deepEqual(search(en,'ru').map(h=>h.url),hits.map(h=>h.url),en);
}
assert.ok(search('конц','ru').some(hit=>hit.url==='works.html#score-concerto-2'));
assert.ok(search('conc','en').some(hit=>hit.url==='en/works.html#score-concerto-2'));
assert.deepEqual(search('блажевич Blazhevich','en'),search('Блажевич','en'));
assert.deepEqual(search('пигузов несуществующееслово','ru'),[]);
console.log('Bilingual results, ranking, names, prefixes and mixed queries: OK');
