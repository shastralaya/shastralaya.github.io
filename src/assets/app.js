(()=>{
  'use strict';
  const root=document.documentElement;
  const storage={get(key){try{return localStorage.getItem(key)}catch{return null}},set(key,val){try{localStorage.setItem(key,val)}catch{}}};
  // Respect a saved choice, otherwise follow the operating system.
  // The corresponding inline script in <head> sets the theme before first paint.
  const systemTheme=window.matchMedia?window.matchMedia('(prefers-color-scheme: dark)'):null;
  const toggle=document.querySelector('[data-theme-toggle]');
  const applyTheme=(theme,persist=false)=>{
    const dark=theme==='dark';
    root.dataset.theme=dark?'dark':'light';
    if(persist)storage.set('shastralaya-theme',root.dataset.theme);
    const color=document.querySelector('meta[name="theme-color"]');
    if(color)color.setAttribute('content',dark?'#14120f':'#f6f1e7');
    if(toggle){
      const label=dark?'Switch to light mode':'Switch to dark mode';
      toggle.setAttribute('aria-label',label);
      toggle.setAttribute('title',label);
      toggle.setAttribute('aria-pressed',String(dark));
    }
  };
  const storedTheme=storage.get('shastralaya-theme');
  applyTheme(storedTheme==='dark'||storedTheme==='light'?storedTheme:
    (systemTheme?.matches?'dark':'light'));
  toggle?.addEventListener('click',()=>applyTheme(root.dataset.theme==='dark'?'light':'dark',true));
  systemTheme?.addEventListener?.('change',event=>{
    const choice=storage.get('shastralaya-theme');
    if(choice!=='light'&&choice!=='dark')applyTheme(event.matches?'dark':'light');
  });
  const normalized=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/ṣ/g,'s').replace(/ṭ/g,'t').replace(/ḍ/g,'d').replace(/ṇ/g,'n').replace(/ṃ/g,'m').replace(/ḥ/g,'h');
  for(const form of document.querySelectorAll('[data-page-jump-form]'))form.addEventListener('submit',event=>{
    event.preventDefault();
    const number=Number(form.elements.namedItem('page')?.value);
    const total=Number(form.dataset.pageTotal);
    const base=form.dataset.pageBase||'';
    if(!Number.isSafeInteger(number)||number<1||number>total||!/^\/(?:texts|works)\/[a-z0-9-]+\/$/.test(base)){
      form.elements.namedItem('page')?.setCustomValidity('Enter a valid reading page number');
      form.reportValidity();return;
    }
    location.assign(`${base}${number}/`);
  });
  for(const input of document.querySelectorAll('[data-page-jump-form] input'))input.addEventListener('input',()=>input.setCustomValidity(''));
  // Shared reading preferences: explicit settings survive page navigation.
  const readingPage=document.querySelector('[data-reading-page]');
  if(readingPage){
    const book=readingPage.dataset.bookId;
    const part=Number(readingPage.dataset.part);
    const total=Number(readingPage.dataset.partTotal);
    const fontHost=readingPage;
    let size=Number(storage.get('shastralaya-font'))||0;
    size=Math.max(-3,Math.min(6,size));
    const applyFont=()=>fontHost.style.setProperty('--reading-size',`${(1.25+size*.1).toFixed(3)}rem`);
    applyFont();
    for(const b of document.querySelectorAll('[data-font-step]'))b.addEventListener('click',()=>{
      size=Math.max(-3,Math.min(6,size+Number(b.dataset.fontStep||0)));
      applyFont();storage.set('shastralaya-font',String(size));
    });
    const linesButton=document.querySelector('[data-lines-toggle]');
    const savedLines=storage.get(`shastralaya-lines:${book}`);
    let originalLines=savedLines==='true'||(savedLines===null&&readingPage.dataset.defaultLines==='true');
    const setLines=()=>{
      readingPage.classList.toggle('reader-original-lines',originalLines);
      linesButton?.setAttribute('aria-pressed',String(originalLines));
    };
    setLines();
    linesButton?.addEventListener('click',()=>{
      originalLines=!originalLines;
      storage.set(`shastralaya-lines:${book}`,String(originalLines));setLines();
    });
    // Machine IAST under each Gītā verse: shown unless the reader hides it.
    const iastButton=document.querySelector('[data-iast-toggle]');
    if(iastButton){
      let iast=storage.get('shastralaya-iast')!=='false';
      const setIast=()=>{readingPage.classList.toggle('hide-iast',!iast);iastButton.setAttribute('aria-pressed',String(iast));};
      setIast();
      iastButton.addEventListener('click',()=>{iast=!iast;storage.set('shastralaya-iast',String(iast));setIast();});
    }
    // One leaf: read a single Gītā verse at a time, like turning a pothi.
    // Arrow keys, Space and swipes turn the leaf; the URL keeps the verse.
    const leafBook=readingPage.querySelector('[data-leaf-book]');
    const leafButton=document.querySelector('[data-leaf-toggle]');
    const leafBar=readingPage.querySelector('[data-leaf-bar]');
    if(leafBook&&leafButton&&leafBar){
      const leaves=[...leafBook.querySelectorAll('.verse')];
      const counter=leafBar.querySelector('[data-leaf-count]');
      const prevChapter=readingPage.querySelector('[data-reader-prev]');
      const nextChapter=readingPage.querySelector('[data-reader-next]');
      const fromHash=()=>location.hash==='#leaf-last'?leaves.length-1:leaves.findIndex(v=>'#'+v.id===location.hash);
      let index=Math.max(0,fromHash());
      let leafOn=false;
      const show=()=>{
        leaves.forEach((v,i)=>v.classList.toggle('leaf-current',i===index));
        const label=leaves[index]?.querySelector('.verse-number')?.textContent||'';
        if(counter)counter.textContent=label;
        if(leafOn&&leaves[index])history.replaceState(null,'','#'+leaves[index].id);
      };
      const setLeaf=(on,persist=false)=>{
        leafOn=on;
        readingPage.classList.toggle('leaf-mode',on);
        document.body.classList.toggle('leaf-reading',on);
        leafBar.hidden=!on;
        leafButton.setAttribute('aria-pressed',String(on));
        if(persist)storage.set('shastralaya-leaf',String(on));
        show();
        if(on)leafBook.scrollIntoView({block:'start'});
        else leaves[index]?.scrollIntoView({block:'start'});
      };
      const step=delta=>{
        const target=index+delta;
        if(target<0){if(prevChapter)location.assign(prevChapter.getAttribute('href')+'#leaf-last');return;}
        if(target>=leaves.length){if(nextChapter&&nextChapter.hasAttribute('data-reader-next'))location.assign(nextChapter.getAttribute('href')+'#v1');return;}
        index=target;show();
      };
      leafButton.addEventListener('click',()=>{setLeaf(!leafOn,true);leafButton.closest('details')?.removeAttribute('open');});
      for(const b of leafBar.querySelectorAll('[data-leaf-step]'))b.addEventListener('click',()=>step(Number(b.dataset.leafStep)));
      leafBar.querySelector('[data-leaf-exit]')?.addEventListener('click',()=>setLeaf(false,true));
      // Capture phase, so chapter-turning arrows yield to leaf-turning ones.
      window.addEventListener('keydown',event=>{
        if(!leafOn||event.defaultPrevented||event.isComposing||event.ctrlKey||event.altKey||event.metaKey)return;
        const t=event.target;
        if(t instanceof Element&&t.closest('a,button,input,textarea,select,summary,[contenteditable]'))return;
        let delta=0;
        if(event.key==='ArrowRight'||event.key==='PageDown'||(event.key===' '&&!event.shiftKey))delta=1;
        else if(event.key==='ArrowLeft'||event.key==='PageUp'||(event.key===' '&&event.shiftKey))delta=-1;
        else if(event.key==='Escape'){setLeaf(false,true);return;}
        if(!delta||(event.shiftKey&&event.key!==' '))return;
        event.preventDefault();step(delta);
      },true);
      let touch=null;
      leafBook.addEventListener('touchstart',e=>{if(leafOn&&e.touches.length===1)touch={x:e.touches[0].clientX,y:e.touches[0].clientY};},{passive:true});
      leafBook.addEventListener('touchend',e=>{
        if(!leafOn||!touch)return;
        const dx=e.changedTouches[0].clientX-touch.x,dy=e.changedTouches[0].clientY-touch.y;touch=null;
        if(Math.abs(dx)>60&&Math.abs(dx)>Math.abs(dy)*1.5)step(dx<0?1:-1);
      },{passive:true});
      window.addEventListener('hashchange',()=>{const i=fromHash();if(i>=0&&i!==index){index=i;show();}});
      if(storage.get('shastralaya-leaf')==='true')setLeaf(true);else show();
    }
    // The bookmark records the last opened page, never a guessed chapter.
    if(book&&Number.isInteger(part)&&part>=1&&part<=total){
      storage.set(`shastralaya-last:${book}`,String(part));
      storage.set(`shastralaya-last-at:${book}`,String(Date.now()));
    }
  }
  for(const node of document.querySelectorAll('[data-continue-book]')){
    const book=node.dataset.continueBook;
    const number=Number(storage.get(`shastralaya-last:${book}`));
    if(!Number.isInteger(number)||number<1)continue;
    const prefix=book==='gita'?'/gita/':location.pathname;
    const link=document.createElement('a');link.href=`${prefix}${number}/`;
    link.textContent=`or continue from ${book==='gita'?'chapter':'page'} ${number}`;
    node.append(link);node.hidden=false;
  }
  // Home: the frontispiece becomes the way back into the last book opened.
  const front=document.querySelector('[data-frontispiece]');
  if(front){
    let best=null;
    for(const item of document.querySelectorAll('.shelf-item[data-book-id]')){
      const id=item.dataset.bookId,href=item.getAttribute('href')||'';
      const number=Number(storage.get(`shastralaya-last:${id}`));
      const at=Number(storage.get(`shastralaya-last-at:${id}`))||0;
      if(!id||!Number.isSafeInteger(number)||number<1||!/^\/(?:gita|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/.test(href))continue;
      if(!best||at>best.at)best={href,number,at,id,title:item.dataset.bookTitle||id};
    }
    if(best){
      front.href=`${best.href}${best.number}/`;
      const caption=front.querySelector('[data-frontispiece-caption]');
      if(caption)caption.textContent=`Continue ${best.title}, ${best.id==='gita'?'chapter':'page'} ${best.number}`;
      if(best.id!=='gita')front.querySelector('.frontispiece-verse')?.remove();
    }
  }
  // Devanagari -> IAST, mirroring scripts/translit.py, so Devanagari queries
  // also find IAST works. Used for matching only; results show the source.
  const DV={vowels:{'अ':'a','आ':'ā','इ':'i','ई':'ī','उ':'u','ऊ':'ū','ऋ':'ṛ','ॠ':'ṝ','ऌ':'ḷ','ॡ':'ḹ','ए':'e','ऐ':'ai','ओ':'o','औ':'au'},
    matras:{'ा':'ā','ि':'i','ी':'ī','ु':'u','ू':'ū','ृ':'ṛ','ॄ':'ṝ','ॢ':'ḷ','ॣ':'ḹ','े':'e','ै':'ai','ो':'o','ौ':'au'},
    cons:{'क':'k','ख':'kh','ग':'g','घ':'gh','ङ':'ṅ','च':'c','छ':'ch','ज':'j','झ':'jh','ञ':'ñ','ट':'ṭ','ठ':'ṭh','ड':'ḍ','ढ':'ḍh','ण':'ṇ','त':'t','थ':'th','द':'d','ध':'dh','न':'n','प':'p','फ':'ph','ब':'b','भ':'bh','म':'m','य':'y','र':'r','ल':'l','ळ':'ḷ','व':'v','श':'ś','ष':'ṣ','स':'s','ह':'h'},
    other:{'ं':'ṃ','ः':'ḥ','ँ':'m','ऽ':"'",'।':'|','॥':'||','ॐ':'oṃ','०':'0','१':'1','२':'2','३':'3','४':'4','५':'5','६':'6','७':'7','८':'8','९':'9'}};
  const toIast=text=>{
    let out='';const chars=[...String(text)];
    for(let i=0;i<chars.length;i++){
      const ch=chars[i];
      if(DV.cons[ch]){
        out+=DV.cons[ch];let j=i+1;while(chars[j]==='़'||chars[j]==='‌'||chars[j]==='‍')j++;
        if(DV.matras[chars[j]]){out+=DV.matras[chars[j]];i=j;}
        else if(chars[j]==='्'){i=j;}
        else{out+='a';i=j-1;}
      }else if(DV.vowels[ch])out+=DV.vowels[ch];
      else if(DV.other[ch])out+=DV.other[ch];
      else if(!DV.matras[ch]&&ch!=='्'&&ch!=='़')out+=ch;
    }
    return out;
  };
  // Folding for search: no diacritics, no spaces or punctuation, and common
  // ASCII spellings (sh, ri, aa...) treated as their IAST letters.
  const fold=s=>normalized(s).replace(/[^a-z0-9]+/g,'')
    .replace(/aa/g,'a').replace(/ii|ee/g,'i').replace(/uu|oo/g,'u').replace(/sh/g,'s').replace(/ch/g,'c').replace(/ri/g,'r');
  const verseSearch=document.querySelector('[data-verse-search]');
  if(verseSearch){
    const status=document.querySelector('[data-verse-status]');
    const target=document.querySelector('[data-verse-results]');
    const scope=document.querySelector('[data-search-scope]');
    const form=document.querySelector('[data-search-form]');
    const hint=document.querySelector('[data-search-hint]');
    const LIMIT=60;
    let books=[];const loaded=new Map();const pending=new Map();let generation=0;
    const loadBook=book=>{
      if(loaded.has(book.id))return Promise.resolve(loaded.get(book.id));
      if(pending.has(book.id))return pending.get(book.id);
      const job=fetch(book.file).then(r=>{if(!r.ok)throw Error('Index unavailable');return r.json();}).then(rows=>{
        if(!Array.isArray(rows))throw Error('Index malformed');
        // Pre-fold each row once; later keystrokes only compare strings.
        const prepared=rows.map(row=>book.kind==='gita'
          ?{ref:`${row[0]}.${row[1]}`,text:row[2],url:`/gita/${row[0]}/#v${row[1]}`,hay:fold(row[3])+'\n'+row[2]}
          :{ref:`Line ${row[0]}`,text:row[2],url:`${book.base}${row[1]}/#l${row[0]}`,hay:fold(row[2])});
        loaded.set(book.id,prepared);pending.delete(book.id);return prepared;
      });
      pending.set(book.id,job);return job;
    };
    const syncUrl=()=>{
      const params=new URLSearchParams();
      if(verseSearch.value.trim())params.set('q',verseSearch.value.trim());
      if(scope?.value)params.set('book',scope.value);
      const query=params.toString();
      history.replaceState(null,'',query?`?${query}`:location.pathname);
    };
    const render=async()=>{
      const run=++generation;
      const raw=verseSearch.value.trim();
      target.replaceChildren();
      if(raw.length<2){status.textContent='';if(hint)hint.hidden=false;return;}
      const isRef=/^\d{1,2}\.\d{1,2}$/.test(raw);
      const folded=fold(/[ऀ-ॿ]/.test(raw)?toIast(raw):raw);
      const devanagari=/[ऀ-ॿ]/.test(raw)?raw.replace(/\s+/g,' '):'';
      if(!isRef&&folded.length<2&&!devanagari){status.textContent='Enter at least two letters.';return;}
      const chosen=scope?.value?books.filter(b=>b.id===scope.value):books;
      let found=0,done=0,missed=0;
      if(hint)hint.hidden=true;
      const show=(book,rows)=>{
        for(const row of rows){
          const hit=book.kind==='gita'&&isRef?row.ref===raw:
            (folded.length>=2&&row.hay.includes(folded))||(devanagari&&row.text.includes(devanagari));
          if(!hit)continue;
          found++;if(found>LIMIT)continue;
          const link=document.createElement('a');link.className='search-result';link.href=row.url;
          const excerpt=document.createElement('p');
          excerpt.lang=book.kind==='gita'?'sa':'sa-Latn';excerpt.textContent=row.text;
          const ref=document.createElement('small');ref.textContent=`${book.book} · ${row.ref}`;
          link.append(excerpt,ref);target.append(link);
        }
      };
      const report=()=>{
        const more=done<chosen.length?' · still searching…':'';
        const away=missed&&done>=chosen.length?(navigator.onLine===false?' · Offline, so only the books you have opened were searched.':` · ${missed} ${missed===1?'text':'texts'} could not be reached.`):'';
        status.textContent=`${found} ${found===1?'passage':'passages'}${found>LIMIT?`, showing the first ${LIMIT}`:''}${more}${away}`;
      };
      report();
      // Gītā first (small, most searched), then the rest as each index arrives.
      for(const book of chosen){
        if(isRef&&book.kind!=='gita'){done++;report();continue;}
        try{
          const rows=await loadBook(book);
          if(run!==generation)return;
          show(book,rows);
        }catch{
          if(run!==generation)return;
          missed++;
        }
        done++;report();
      }
    };
    let timer;
    const schedule=()=>{clearTimeout(timer);timer=setTimeout(()=>{syncUrl();render();},160);};

    fetch('/search/index.json').then(r=>{if(!r.ok)throw Error('Search list unavailable');return r.json();}).then(list=>{
      books=list.filter(b=>b&&typeof b.id==='string'&&/^[a-z0-9-]+$/.test(b.id)&&/^\/search\/index\/[a-z0-9-]+\.[0-9a-f]{12}\.json$/.test(b.file)&&/^\/(?:gita|works\/[a-z0-9-]+)\/$/.test(b.base));
      if(!books.some(b=>b.kind==='gita'))throw Error('Search list incomplete');
      for(const book of books){const option=document.createElement('option');option.value=book.id;option.textContent=book.book;scope?.append(option);}
      const params=new URLSearchParams(location.search);
      if(params.get('q'))verseSearch.value=params.get('q');
      if(scope&&params.get('book')&&books.some(b=>b.id===params.get('book')))scope.value=params.get('book');
      verseSearch.addEventListener('input',schedule);
      scope?.addEventListener('change',()=>{syncUrl();render();});
      form?.addEventListener('submit',event=>{event.preventDefault();syncUrl();render();});

      if(verseSearch.value.trim())render();
    }).catch(()=>status.textContent=navigator.onLine===false?'Offline, and search has not been opened here before.':'Search could not be loaded. Try again later.');
  }


  // Turn real reading pages/chapters with the arrow keys. Never capture arrows
  // from typing, selection, native controls, or modified shortcuts.
  const activeReader=document.querySelector('[data-reading-page]');
  if(activeReader){
    const part=Number(activeReader.dataset.part);
    const total=Number(activeReader.dataset.partTotal);
    const base=activeReader.dataset.readingBase;
    if(base&&Number.isSafeInteger(part)&&Number.isSafeInteger(total)&&
       part>=1&&part<=total){
      document.addEventListener('keydown',event=>{
        if(event.defaultPrevented||event.isComposing||event.repeat||
           event.ctrlKey||event.altKey||event.metaKey||event.shiftKey||
           (event.key!=='ArrowLeft'&&event.key!=='ArrowRight'))return;
        const target=event.target;
        if(target instanceof Element&&target.closest(
          'a,button,input,textarea,select,summary,[contenteditable],' +
          '[role="textbox"],[role="combobox"],[role="slider"],[role="spinbutton"],[role="listbox"]'
        ))return;
        if(window.getSelection()?.toString())return;
        const next=event.key==='ArrowRight';
        const destination=part+(next?1:-1);
        if(destination<1||destination>total)return;
        const link=activeReader.querySelector(next?'[data-reader-next]':'[data-reader-prev]');
        const expected=`${base}${destination}/`;
        if(!link||link.getAttribute('href')!==expected)return;
        event.preventDefault();
        location.assign(expected);
      });
    }
  }

  for(const options of document.querySelectorAll('[data-reader-options]')){
    document.addEventListener('click',event=>{if(options.open&&!options.contains(event.target))options.open=false;});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&options.open){options.open=false;options.querySelector('summary')?.focus();}});
  }
  // Offline reading: opening a book quietly keeps the whole book, unless the
  // reader has asked the browser to save data. Pages already kept are skipped.
  if('serviceWorker' in navigator&&location.protocol==='https:'){
    addEventListener('load',()=>{
      navigator.serviceWorker.register('/sw.js').catch(()=>{});
      const base=document.body.dataset.offlineBase||'';
      const total=Number(document.body.dataset.offlineTotal);
      if(!/^\/(?:gita|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/.test(base)||!Number.isSafeInteger(total)||total<1)return;
      if(navigator.connection?.saveData||storage.get(`shastralaya-saved:${base}`)===String(total))return;
      navigator.serviceWorker.addEventListener('message',event=>{
        if(event.data?.type==='book-saved'&&event.data.base===base)storage.set(`shastralaya-saved:${base}`,String(total));
      });
      navigator.serviceWorker.ready.then(reg=>reg.active?.postMessage({type:'save-book',base,total})).catch(()=>{});
    });
  }
})();
