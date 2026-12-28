/* GoalZone Plus: تنقل سريع، بحث متقدم، مراكز، لقطة حديثة، سرعة. */
(function(){'use strict';if(window.__gzPlus)return;window.__gzPlus=true;
var base=(document.currentScript&&document.currentScript.src||'').replace(/assets\/gz-plus\.js.*$/,'')||'/';
function u(p){return new URL(p,base).href} function esc(s){return String(s||'').replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function norm(s){return String(s||'').toLowerCase().replace(/[إأآ]/g,'ا').replace(/ة/g,'ه').replace(/ى/g,'ي').replace(/[\u064b-\u0652]/g,'')}
var css=document.createElement('style');css.textContent=
'.gz-quick{display:flex;gap:.45rem;overflow-x:auto;padding:.55rem .8rem;background:rgba(10,18,32,.96);border-bottom:1px solid rgba(148,175,220,.18);position:sticky;top:0;z-index:65;scrollbar-width:none}'+
'.gz-quick a,.gz-quick button{flex:none;border:1px solid rgba(46,230,107,.35);background:#12233d;color:#eef3ff;border-radius:999px;padding:.38rem .8rem;font:800 .82rem Cairo,system-ui;text-decoration:none;cursor:pointer}'+
'@media(max-width:760px){.gz-quick{display:none!important}}'+
'html[data-theme="light"] .gz-quick{background:#fff}html[data-theme="light"] .gz-quick a,html[data-theme="light"] .gz-quick button{background:#e9f7ee;color:#102018}'+
'html[data-theme="light"] body{background:#f4f7f5!important;color:#142019!important}'+
'.gz-modal{position:fixed;inset:0;background:rgba(0,0,0,.65);z-index:120;display:none;padding:4vh 1rem}.gz-modal.open{display:block}'+
'.gz-box{max-width:760px;margin:auto;background:#0d1626;color:#eef3ff;border:1px solid rgba(148,175,220,.3);border-radius:18px;padding:1rem;max-height:88vh;overflow:auto;font-family:Cairo,system-ui}'+
'.gz-box input,.gz-box select{width:100%;box-sizing:border-box;margin:.35rem 0;padding:.7rem;border-radius:12px;border:1px solid rgba(148,175,220,.35);background:#12233d;color:#fff;font:700 1rem Cairo,system-ui}'+
'.gz-res{display:block;padding:.65rem;border-bottom:1px solid rgba(148,175,220,.15);color:inherit;text-decoration:none}.gz-tag{color:#2ee66b;font-size:.75rem;font-weight:900}';
document.head.appendChild(css);
function nav(){if(document.querySelector('.gz-quick'))return;var n=document.createElement('nav');n.className='gz-quick';n.setAttribute('aria-label','تنقل سريع');
n.innerHTML='<button type="button" id="gzSearchBtn">🔎 بحث متقدم</button>'+[['الرئيسية',''],['المباريات','matches/'],['الترتيب','standings/'],['الانتقالات','transfers/'],['اللاعبون','players/'],['كل الفرق','teams-all/'],['الأخبار','news/'],['الفيديو','videos.html'],['شاهد مجانًا','live.html'],['الإعلان والرعاية','advertise/']].map(function(x){return '<a href="'+u(x[1])+'">'+x[0]+'</a>'}).join('');
document.body.insertBefore(n,document.body.firstChild);document.getElementById('gzSearchBtn').onclick=openSearch;}
var cache=null;
function load(){if(cache)return cache;cache=Promise.all([fetch(u('data/news.json')).then(function(r){return r.json()}),fetch(u('news/videos.json')).then(function(r){return r.json()}),fetch(u('data/matches.json')).then(function(r){return r.json()})]).then(function(a){
var out=[];(a[0].items||[]).forEach(function(i){out.push({t:i.title,d:i.excerpt||'',c:/(انتقال|صفقة|تعاقد|إعارة|ميركاتو|يوقع|ضم)/.test(i.title+' '+(i.excerpt||''))?'transfers':'news',href:u('news/'+(i.slug||i.id)+'/')})});
(a[1].items||[]).forEach(function(i){out.push({t:i.title,d:i.channel||'',c:'videos',href:u('videos.html')})});
var seen={};(a[2].matches||[]).forEach(function(m){[m.homeTeam,m.awayTeam].forEach(function(t){if(t&&t.name&&!seen[t.name]){seen[t.name]=1;out.push({t:(window.GZTeam?GZTeam(t.name):t.name),d:(m.competition&&m.competition.name||'')+' '+t.name,c:'teams',href:u('teams-all/?team='+encodeURIComponent(t.name))})}})});
return out});return cache}
function openSearch(){var m=document.querySelector('.gz-modal');if(!m){m=document.createElement('div');m.className='gz-modal';m.innerHTML='<div class="gz-box" role="dialog" aria-modal="true"><button style="float:left" onclick="this.closest(\'.gz-modal\').classList.remove(\'open\')">✕</button><h2>بحث GoalZone المتقدم</h2><input id="gzQ" placeholder="ابحث عن خبر، فريق، فيديو أو انتقال..."><select id="gzCat"><option value="">الكل</option><option value="news">أخبار</option><option value="teams">فرق</option><option value="videos">فيديو</option><option value="transfers">انتقالات</option></select><div id="gzResults">اكتب كلمتين على الأقل</div></div>';document.body.appendChild(m);
m.addEventListener('click',function(e){if(e.target===m)m.classList.remove('open')});
var run=function(){var q=norm(document.getElementById('gzQ').value),cat=document.getElementById('gzCat').value,box=document.getElementById('gzResults');if(q.length<2){box.textContent='اكتب كلمتين على الأقل';return}box.textContent='جاري البحث...';load().then(function(items){var r=items.filter(function(i){return(!cat||i.c===cat)&&norm(i.t+' '+i.d).indexOf(q)>-1}).slice(0,30);box.innerHTML=r.length?r.map(function(i){return '<a class="gz-res" href="'+esc(i.href)+'"><span class="gz-tag">'+esc(i.c)+'</span><br>'+esc(i.t)+'</a>'}).join(''):'لا نتائج مطابقة'}).catch(function(){box.textContent='تعذر تحميل فهرس البحث الآن'})};
m.querySelector('#gzQ').addEventListener('input',run);m.querySelector('#gzCat').addEventListener('change',run);}
m.classList.add('open');setTimeout(function(){m.querySelector('#gzQ').focus()},50)}
function lazy(){document.querySelectorAll('img').forEach(function(im,i){if(i>1){im.loading='lazy';im.decoding='async'}})}
function snapshot(){ /* تجديد اللقطة الثابتة القديمة من JSON الحي */
fetch(u('data/news.json')).then(function(r){return r.json()}).then(function(d){var items=(d.items||[]).slice(0,10);document.querySelectorAll('a[href*="2026-12-22"]').forEach(function(a,idx){var it=items[idx%items.length];if(it){a.href=u('news/'+(it.slug||it.id)+'/');a.textContent=it.title}})}).catch(function(){});
fetch(u('news/videos.json')).then(function(r){return r.json()}).then(function(d){var items=(d.items||[]).slice(0,12);if(/videos\.html/.test(location.pathname)){var box=document.querySelector('[data-gz-videos]');if(box)box.innerHTML=items.map(function(v){return '<p><a href="https://www.youtube-nocookie.com/embed/'+esc(v.id)+'" target="_blank" rel="noopener">'+esc(v.title)+'</a></p>'}).join('')}}).catch(function(){})}
function footer(){var f=document.querySelector('footer');if(f&&!f.querySelector('[data-gz-links]')){var p=document.createElement('p');p.dataset.gzLinks='1';p.innerHTML=[['المباريات','matches/'],['الترتيب','standings/'],['الانتقالات','transfers/'],['اللاعبون','players/'],['كل الفرق','teams-all/'],['الإعلان والرعاية','advertise/'],['RSS','feed.xml']].map(function(x){return '<a href="'+u(x[1])+'">'+x[0]+'</a>'}).join(' · ');f.appendChild(p)}}
function init(){try{if(!window.GZTeam){var ts=document.createElement('script');ts.src=u('assets/gz-teams.js');document.head.appendChild(ts)}}catch(e){}try{nav()}catch(e){}try{lazy()}catch(e){}try{snapshot()}catch(e){}try{footer()}catch(e){}}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
document.addEventListener('keydown',function(e){if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openSearch()}if(e.key==='Escape'){var m=document.querySelector('.gz-modal.open');if(m)m.classList.remove('open')}});
})();
