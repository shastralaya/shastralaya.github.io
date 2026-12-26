(()=>{
  'use strict';
  const root=document.documentElement;
  const storage={get(key){try{return localStorage.getItem(key)}catch{return null}},set(key,val){try{localStorage.setItem(key,val);return true}catch{return false}}};
  // Respect a saved choice, otherwise follow the operating system.
  // The corresponding inline script in <head> sets the theme before first paint.
  const systemTheme=window.matchMedia?window.matchMedia('(prefers-color-scheme: dark)'):null;
  const toggle=document.querySelector('[data-theme-toggle]');
  const applyTheme=(theme,persist=false)=>{
    const dark=theme==='dark';
    root.dataset.theme=dark?'dark':'light';
    if(persist)storage.set('shastralaya-theme',root.dataset.theme);
    // Both colour metas follow the chosen theme, so the phone's status and
    // navigation bars match the page, not only the system setting.
    for(const color of document.querySelectorAll('meta[name="theme-color"]'))color.setAttribute('content',dark?'#17130e':'#eee1c8');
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
  // A page restored by Back/Forward comes from the browser's page cache with
  // the theme it had when left; reread the saved choice. Other open tabs
  // follow a change at once through the storage event.
  const syncTheme=()=>{
    const choice=storage.get('shastralaya-theme');
    applyTheme(choice==='dark'||choice==='light'?choice:(systemTheme?.matches?'dark':'light'));
  };
  window.addEventListener('pageshow',event=>{if(event.persisted)syncTheme()});
  window.addEventListener('storage',event=>{if(event.key==='shastralaya-theme'||event.key===null)syncTheme()});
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
  // The words of one passage, as the page shows them: [language, text], cut
  // short with an ellipsis. `from` (a Range) starts part-way into the passage.
  const PASSAGES='p:not(.vu-num,.vnum,.vcap,.verse-hint)';
  const wordsOf=(p,from=null)=>{
    const copy=document.createElement('div');
    copy.append(from?from.cloneContents():p.cloneNode(true));
    for(const mark of copy.querySelectorAll('.g,.ref,.pg,.mk,.fn'))mark.remove();
    const lang=p.closest('[lang]')?.getAttribute('lang')||'en';
    let words=copy.textContent.split('\n').map(line=>line.replace(/\s+/g,' ').trim())
      .filter(line=>/\p{L}/u.test(line)&&!/^\[page [^\]]*\]$/i.test(line)).join(lang==='en'?' ':'\n');
    if(!words)return null;
    if(words.length>400)words=words.slice(0,400).replace(/\s+\S*$/,'')+'…';
    return [lang,from?`… ${words}`:words];
  };
  // The opening words of a reading page: its first verse, or first passage.
  const openingOf=doc=>{
    const text=doc.querySelector('[data-reader-text]');
    if(!text)return null;
    const verse=[...text.querySelectorAll('.verse-devanagari,.gv>p:not(.vu-num)')];
    for(const p of verse.length?verse:text.querySelectorAll(PASSAGES)){const words=wordsOf(p);if(words)return words;}
    return null;
  };
  // The place last read in a book: [page, language, words, id, offset, base].
  // `id` is the verse or source line at the top of the screen ('' for the top
  // of the page) and `offset` counts characters from it, so the place survives
  // another text size or screen. `base` is the Gītā commentary being read.
  const placeOf=(book,number)=>{
    let saved=null;
    try{saved=JSON.parse(storage.get(`shastralaya-opening:${book}`))}catch{}
    if(!Array.isArray(saved)||saved[0]!==number)return null;
    const [,lang,words,id,offset,base]=saved;
    return {words:typeof lang==='string'&&typeof words==='string'?[lang,words]:null,
      id:typeof id==='string'?id:'',offset:Number.isSafeInteger(offset)&&offset>0?offset:0,
      base:book==='gita'&&/^\/gita\/[a-z-]+\/$/.test(base)?base:''};
  };
  // Bookmarks: places the reader chose to keep, newest first, in this browser
  // only. Each holds what Continue holds (page, verse or line, words) and
  // `check`, the letters found there, so a place that moved is noticed.
  const MARKS='shastralaya-bookmarks';
  const goodMark=m=>m&&typeof m.key==='string'&&/^[a-z0-9]+$/.test(m.key)&&
      Number.isSafeInteger(m.page)&&m.page>0&&/^\/(?:gita(?:\/[a-z-]+)?|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/.test(m.base);
  const sameSpot=(a,b)=>a.base===b.base&&a.page===b.page&&a.id===b.id&&a.offset===b.offset;
  const loadMarks=()=>{
    let saved=null;
    try{saved=JSON.parse(storage.get(MARKS))}catch{}
    return (Array.isArray(saved?.marks)?saved.marks:[]).filter(goodMark);
  };
  // True only when the browser really holds the new list.
  const saveMarks=marks=>storage.set(MARKS,JSON.stringify({v:1,marks}));
  // Collections the reader named: [{key,name,marks:[bookmark keys]}]. They are
  // stored apart from the bookmarks, so deleting one never touches a bookmark,
  // and a bookmark whose removal is undone is back where it was.
  const SETS='shastralaya-collections';
  const goodSet=c=>c&&typeof c.key==='string'&&/^[a-z0-9]+$/.test(c.key)&&typeof c.name==='string'&&c.name&&Array.isArray(c.marks);
  const loadSets=()=>{
    let saved=null;
    try{saved=JSON.parse(storage.get(SETS))}catch{}
    return (Array.isArray(saved)?saved:[]).filter(goodSet);
  };
  const saveSets=sets=>storage.set(SETS,JSON.stringify(sets));
  const newKey=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,6);
  const NOT_SAVED='Not saved: storage is full or turned off.';
  // Shared reading preferences: explicit settings survive page navigation.
  const readingPage=document.querySelector('[data-reading-page]');
  if(readingPage){
    const book=readingPage.dataset.bookId;
    const part=Number(readingPage.dataset.part);
    const total=Number(readingPage.dataset.partTotal);
    // The way to the neighbouring pages, at the top as well as the foot. Made
    // here, not in the page, so kept pages stay as they are; the stylesheet
    // holds its room, so nothing moves.
    const pager=readingPage.querySelector('.pager');
    if(pager&&readingPage.dataset.readingBase){
      const top=document.createElement('nav');top.className='pager-top';
      const ends=['prev','next'].map(way=>{
        const link=pager.querySelector(`[data-reader-${way}]`);
        if(!link)return document.createElement('span');
        const copy=link.cloneNode(true);copy.removeAttribute(`data-reader-${way}`);return copy;
      });
      const chapters=/^Chapter/.test(pager.getAttribute('aria-label')||'');
      const all=document.createElement('a');all.href=readingPage.dataset.readingBase;all.textContent=chapters?'All chapters':'Contents';
      top.setAttribute('aria-label',chapters?'Chapters, top of page':'Pages, top of page');
      top.append(ends[0],all,ends[1]);readingPage.prepend(top);
    }
    // "Continue" links end in #continue: open at the place last read. For a
    // verse the address names it first, so one-verse mode opens on it too.
    // Links from the bookmarks page end in #bookmark=<key> and do the same.
    const markKey=/^#bookmark=([a-z0-9]+)$/.exec(location.hash)?.[1];
    const mark=markKey?loadMarks().find(m=>m.key===markKey&&m.page===part&&m.base===readingPage.dataset.readingBase):null;
    const resume=location.hash==='#continue'?placeOf(book,part):mark;
    if(location.hash==='#continue'||markKey)history.replaceState(null,'',location.pathname+(/^v\d+$/.test(resume?.id)?`#${resume.id}`:''));
    let placeChanged=()=>{};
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
        placeChanged();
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
    // The bookmark records the last opened page, never a guessed chapter, and
    // the verse or passage at the top of the screen there.
    const text=readingPage.querySelector('[data-reader-text]');
    if(text&&book&&Number.isInteger(part)&&part>=1&&part<=total){
      const leafMode=()=>readingPage.classList.contains('leaf-mode');
      const topLine=()=>(document.querySelector('.site-header')?.getBoundingClientRect().bottom||0)+16;
      const passages=[...text.querySelectorAll(PASSAGES)];
      const shown=p=>p.offsetParent&&!p.closest('details:not([open])');
      const textNodes=from=>{
        const walk=document.createTreeWalker(text,NodeFilter.SHOW_TEXT);
        const nodes=[];
        for(let n=walk.nextNode();n;n=walk.nextNode())if(from.contains(n)||from.compareDocumentPosition(n)&Node.DOCUMENT_POSITION_FOLLOWING)nodes.push(n);
        return nodes;
      };
      const rowOf=(node,at)=>{
        const range=document.createRange();range.setStart(node,at);range.setEnd(node,at+1);
        return range.getBoundingClientRect();
      };
      const middle=(node,at)=>{const box=rowOf(node,at);return (box.top+box.bottom)/2;};
      // Where a passage taller than half the screen meets the line: a word start.
      const wordAt=(p,line)=>{
        for(const node of textNodes(p)){
          if(!p.contains(node))break;
          const range=document.createRange();range.selectNodeContents(node);
          const box=range.getBoundingClientRect();
          if(!box.height||!node.data.trim()||box.bottom<=line)continue;
          let low=0,high=node.length-1;
          while(low<high){const mid=(low+high)>>1;if(middle(node,mid)>line)high=mid;else low=mid+1;}
          if(middle(node,low)<=line)continue;
          while(low>0&&!/\s/.test(node.data[low-1]))low--;
          return [node,low];
        }
        return null;
      };
      const findPlace=()=>{
        const line=topLine();
        let index=passages.findIndex(p=>shown(p)&&p.getBoundingClientRect().bottom>line+4);
        if(index<0)index=passages.findLastIndex?.(shown)??-1;
        const first=passages.findIndex(shown);
        let p=passages[index];
        if(!p)return null;
        const box=p.getBoundingClientRect();
        let word=box.top<line-4&&box.height>innerHeight/2?wordAt(p,line):null;
        if(word){
          // Only its last few words are left: the place is the next passage.
          const tail=document.createRange();tail.selectNodeContents(p);tail.setStart(...word);
          const next=passages.findIndex((q,i)=>i>index&&shown(q));
          if(next>0&&tail.toString().trim().length<60){index=next;p=passages[next];word=null;}
        }
        // A Gītā verse is one place, whichever of its lines is at the top.
        const verse=p.closest('.verse');
        if(verse&&!p.closest('.commentary')){
          if(verse.id==='v1'&&!text.querySelector('.chapter-lead'))return null;
          return {id:verse.id,offset:0,words:wordsOf(verse.querySelector('.verse-devanagari'))};
        }
        if(!word&&index===first&&!leafMode())return null;
        const anchor=verse||p.querySelector('[id]')||p.closest('[id]');
        if(!anchor||!text.contains(anchor))return null;
        const before=document.createRange();before.setStart(anchor,0);
        const rest=document.createRange();rest.selectNodeContents(p);
        if(word){before.setEnd(...word);rest.setStart(...word);}
        else if(anchor.contains(p))before.setEndBefore(p);
        else before.setEnd(anchor,0);
        const begun=word&&rest.toString().length<p.textContent.length;
        let words=wordsOf(p,begun?rest:null);
        // A bare number or mark at the top: show the words that follow it.
        for(let i=index+1;!words&&i<passages.length&&i<index+6;i++)if(shown(passages[i]))words=wordsOf(passages[i]);
        return {id:anchor.id,offset:before.toString().length,words};
      };
      const savePlace=()=>{
        const place=findPlace();
        const words=place?place.words:openingOf(document);
        storage.set(`shastralaya-last:${book}`,String(part));
        storage.set(`shastralaya-last-at:${book}`,String(Date.now()));
        storage.set(`shastralaya-opening:${book}`,JSON.stringify([part,words?.[0]??null,words?.[1]??null,place?.id||'',place?.offset||0,readingPage.dataset.readingBase||'']));
      };
      // Where a character stands: the top of its passage if it opens one.
      const topAt=(node,at)=>{
        const p=node.parentElement.closest('p');
        const start=document.createRange();
        if(p){start.setStart(p,0);start.setEnd(node,at);}
        return p&&!start.toString().trim()?p.getBoundingClientRect().top:rowOf(node,at).top;
      };
      const goTo=place=>{
        const anchor=document.getElementById(place.id);
        if(!place.node&&(!anchor||!text.contains(anchor)))return;
        let top=null;
        if(place.node)top=topAt(place.node,place.at);
        else if(place.offset){
          let left=place.offset;
          for(const node of textNodes(anchor)){
            if(left<node.length){top=topAt(node,left);break;}
            left-=node.length;
          }
        }
        // A verse opens with its number, which stands above its first line.
        if(top===null){
          const p=anchor.closest('p'),verse=anchor.closest('.verse,.gv,.vu');
          const opens=verse&&(!p||verse.querySelector(PASSAGES)===p);
          top=(opens?verse:p||anchor).getBoundingClientRect().top;
        }
        window.scrollTo({top:Math.max(0,scrollY+top-topLine()),behavior:'instant'});
      };
      // The next letters from a place, without spaces, signs or line breaks,
      // each with where it stands. No limit reads to the end of the page.
      const lettersFrom=(from,offset,limit=Infinity)=>{
        const letters=[],spots=[];
        for(const node of textNodes(from)){
          if(offset>=node.length){offset-=node.length;continue;}
          for(const found of node.data.slice(offset).matchAll(/[\p{L}\p{M}]/gu)){
            letters.push(found[0]);spots.push([node,offset+found.index]);
            if(letters.length>=limit)return {letters,spots};
          }
          offset=0;
        }
        return {letters,spots};
      };
      const CHECK=60;
      const lettersOf=place=>{
        const anchor=place.id?document.getElementById(place.id):text;
        if(!anchor||!text.contains(anchor))return null;
        // A Gītā verse is known by its Sanskrit, not by the note above it.
        const from=!place.offset&&anchor.querySelector(':scope>.verse-devanagari')||anchor;
        return lettersFrom(from,place.offset||0,CHECK).letters.join('');
      };
      // A bookmark may be opened long after it was made. If its letters are no
      // longer where they were, look for them on this page before giving up.
      const locate=m=>{
        const here=lettersOf(m);
        if(!m.check||here===m.check)return m;
        const {letters,spots}=lettersFrom(text,0);
        const at=letters.join('').indexOf(m.check);
        if(at<0)return {...m,changed:true,gone:here===null};
        let count=0;
        for(let i=0;i<spots.length;i++){if(count>=at)return {...m,node:spots[i][0],at:spots[i][1]};count+=letters[i].length;}
        return m;
      };
      const target=mark?locate(mark):resume;
      if((target?.id||target?.node)&&!target.gone&&!leafMode()){
        history.replaceState(null,'',location.pathname);
        goTo(target);
        // Fonts that arrive late move the lines; settle again unless the
        // reader has already begun to move.
        let moved=false;
        for(const type of ['wheel','touchstart','pointerdown','keydown'])window.addEventListener(type,()=>{moved=true;},{once:true,passive:true});
        document.fonts?.ready.then(()=>{if(!moved)goTo(target);});
      }
      if(markKey&&(!mark||target.changed))setTimeout(()=>pill.say(!mark?'That bookmark is no longer here.':
        target.gone?'This page changed; your spot was not found.':'The words here changed since you bookmarked.'));
      let waiting=0;
      placeChanged=()=>{clearTimeout(waiting);waiting=setTimeout(()=>{waiting=0;savePlace();},250);};
      const flush=()=>{if(waiting){clearTimeout(waiting);waiting=0;savePlace();}};
      window.addEventListener('scroll',placeChanged,{passive:true});
      window.addEventListener('pagehide',flush);
      document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')flush();});
      savePlace();
      // Bookmark: the same place Continue would save, kept until removed. The
      // row is added here, not in the page, so kept pages stay as they are.
      const panel=document.querySelector('[data-reader-options] .options-panel');
      if(panel){
        const row=document.createElement('div');row.className='options-row';
        row.innerHTML='<span></span><button type="button" aria-pressed="false">Bookmark</button>';
        panel.prepend(row);
        const button=row.querySelector('button');
        const head=readingPage.querySelector('header');
        const spot=()=>{
          const place=findPlace();
          const id=place?.id||(book==='gita'?'v1':''),offset=place?.offset||0;
          const heading=head.querySelector('.smallcaps')?.textContent.trim()||'';
          const unit=/^(?:reading )?(page|chapter) \d+ of \d+$/i.exec(heading)?.[1].toLowerCase();
          const title=head.querySelector('h1');
          return {base:readingPage.dataset.readingBase,page:part,id,offset,words:place?.words||openingOf(document),
            title:book==='gita'?'Bhagavad Gītā':title.textContent.trim(),
            where:book==='gita'?`${part}.${id.slice(1)}`:unit||!heading?`${unit||'page'} ${part}`:heading,
            by:head.querySelector('p.quiet')?.textContent.trim()||''};
        };
        const refresh=()=>{
          const now=spot();
          row.querySelector('span').textContent=book==='gita'?`This verse, ${now.where}`:'This spot';
          button.setAttribute('aria-pressed',String(loadMarks().some(m=>sameSpot(m,now))));
        };
        panel.parentElement.addEventListener('toggle',()=>{if(panel.parentElement.open)refresh();});
        button.addEventListener('click',()=>{
          const now=spot(),marks=loadMarks(),old=marks.find(m=>sameSpot(m,now));
          if(old){removeMark(old.key,refresh);refresh();return;}
          now.check=lettersOf(now);now.at=Date.now();now.key=newKey();
          const saved=saveMarks([now,...marks]);
          refresh();
          if(saved)pill.say(book==='gita'?`Bookmarked ${now.where}`:'Bookmarked this spot',{action:'See all',onAction:()=>location.assign('/bookmarks/')});
          else pill.say(NOT_SAVED);
        });
      }
    }
  }
  for(const node of document.querySelectorAll('[data-continue-book]')){
    const book=node.dataset.continueBook;
    const number=Number(storage.get(`shastralaya-last:${book}`));
    if(!Number.isInteger(number)||number<1)continue;
    const place=placeOf(book,number);
    const prefix=place?.base||(book==='gita'?'/gita/':location.pathname);
    const link=document.createElement('a');link.href=`${prefix}${number}/${place?.id?'#continue':''}`;
    link.textContent=`or continue from ${prefix.startsWith('/gita/')?'chapter':'page'} ${number}`;
    node.append(link);node.hidden=false;
  }
  // Home: the frontispiece becomes the way back into the last book opened.
  const front=document.querySelector('[data-frontispiece]');
  const showFront=()=>{
    let best=null;
    // Each version of a work keeps its own place ("id=base", separated by
    // spaces), so a page number is never opened in another version.
    for(const item of document.querySelectorAll('.shelf-item[data-books]')){
      for(const book of item.dataset.books.split(' ')){
        const [id,href='']=book.split('=');
        const number=Number(storage.get(`shastralaya-last:${id}`));
        const at=Number(storage.get(`shastralaya-last-at:${id}`))||0;
        if(!id||!Number.isSafeInteger(number)||number<1||!/^\/(?:gita(?:\/[a-z-]+)?|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/.test(href))continue;
        if(!best||at>best.at)best={id,href,number,at,title:item.dataset.bookTitle||id};
      }
    }
    if(!best)return;
    const place=placeOf(best.id,best.number);
    front.href=`${place?.base||best.href}${best.number}/${place?.id?'#continue':''}`;
    const caption=front.querySelector('[data-frontispiece-caption]');
    const verseNumber=best.href.startsWith('/gita/')?/^v(\d+)$/.exec(place?.id)?.[1]:'';
    const where=verseNumber?`${best.number}.${verseNumber}`:`${best.href.startsWith('/gita/')?'chapter':'page'} ${best.number}`;
    if(caption)caption.textContent=`Continue ${best.title}, ${where}`;
    // The words above the link are the ones it leads to.
    const verse=front.querySelector('.frontispiece-verse');
    if(!verse)return;
    const show=words=>{
      verse.style.display=words?'':'none';verse.style.visibility='';
      if(words){verse.lang=words[0];verse.textContent=words[1];}
    };
    if(place){show(place.words);return;}
    // A place saved before its words were kept: read them from the page once.
    verse.style.visibility='hidden';
    fetch(front.href).then(r=>r.ok?r.text():Promise.reject()).then(html=>{
      const words=openingOf(new DOMParser().parseFromString(html,'text/html'));
      storage.set(`shastralaya-opening:${best.id}`,JSON.stringify([best.number,...(words||[])]));show(words);
    }).catch(()=>show(null));
  };
  if(front){
    showFront();
    // Back to a home page the browser kept as it was: show the new place.
    window.addEventListener('pageshow',event=>{if(event.persisted)showFront()});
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
    const LIMIT=60,ENGLISH_FIRST=10,BOOKS_FIRST=6;
    let books=[];const loaded=new Map();const pending=new Map();let generation=0;
    // English words as readers compare them, exactly as build.py `search_words`:
    // lower case, no diacritics, singular; a word written with diacritics also
    // counts under its folded spelling, so "krishna" finds Kṛṣṇa.
    const DEVA=/[ऀ-ॿ]/;
    const stem=w=>w.length>4&&w.endsWith('ies')?w.slice(0,-3)+'y':w.length>3&&w.endsWith('s')&&!'sui'.includes(w[w.length-2])?w.slice(0,-1):w;
    const bare=w=>w.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
    const WORD=/\p{L}+|\p{Nd}+/gu;
    const words=text=>{
      const out=new Set();
      for(const w of text.normalize('NFC').match(WORD)||[]){out.add(stem(bare(w)));if(/[^\x00-\x7f]/.test(w))out.add('~'+fold(w));}
      return out;
    };
    // A query word matches as itself or, for Sanskrit names, by its spelling.
    const queryWords=raw=>(raw.normalize('NFC').match(WORD)||[]).map(w=>[stem(bare(w)),'~'+fold(w)]);
    const loadBook=book=>{
      if(loaded.has(book.id))return Promise.resolve(loaded.get(book.id));
      if(pending.has(book.id))return pending.get(book.id);
      const job=fetch(book.file).then(r=>{if(!r.ok)throw Error('Index unavailable');return r.json();}).then(data=>{
        const rows=book.kind==='english'?data?.rows:data;
        if(!Array.isArray(rows))throw Error('Index malformed');
        // Prepare each row once; later keystrokes only compare.
        const prepared=rows.map(row=>book.kind==='gita'
          ?{ref:`${row[0]}.${row[1]}`,text:row[2],url:`/gita/${row[0]}/#v${row[1]}`,hay:fold(row[3])+'\n'+row[2]}
          :book.kind==='english'
          ?{ref:data.pages?.[row[1]-1]||`Page ${row[1]}`,text:row[2],url:`${book.base}${row[1]}/#l${row[0]}`}
          :{ref:`Line ${row[0]}`,text:row[2],url:`${book.base}${row[1]}/#l${row[0]}`,hay:fold(row[2])});
        loaded.set(book.id,prepared);pending.delete(book.id);return prepared;
      }).catch(err=>{pending.delete(book.id);throw err;});
      pending.set(book.id,job);return job;
    };
    // Which texts can hold a query at all: one bit per text for every run of
    // two or three folded letters in it. A text is skipped only when a run of
    // the query's letters appears nowhere in it, so no match is ever missed.
    let overviewJob=null;
    const overview=()=>overviewJob||(overviewJob=fetch('/search/overview.json').then(r=>{if(!r.ok)throw Error('No overview');return r.json();}).then(data=>{
      if(data?.v!==1||!Array.isArray(data.ids))throw Error('Overview malformed');
      const pos=new Map(data.ids.map((id,i)=>[id,i]));const deva=new Set(data.deva||[]);const cache=new Map();
      const bits=g=>{if(!cache.has(g)){const b=data.g[g];cache.set(g,b?Uint8Array.from(atob(b),c=>c.charCodeAt(0)):null);}return cache.get(g);};
      return {may(id,folded,devanagari){
        const i=pos.get(id);if(i===undefined)return true;
        if(devanagari&&deva.has(id))return true;
        if(folded.length<2)return false;
        const n=Math.min(3,folded.length);
        for(let k=0;k+n<=folded.length;k++){const b=bits(folded.slice(k,k+n));if(!b||!(b[i>>3]&(1<<(i&7))))return false;}
        return true;
      }};
    }).catch(err=>{overviewJob=null;throw err;}));
    // The same for the translations, by whole word: one bit per translation.
    let englishJob=null;
    const english=()=>englishJob||(englishJob=fetch('/search/english.json').then(r=>{if(!r.ok)throw Error('No word list');return r.json();}).then(data=>{
      if(data?.v!==1||!Array.isArray(data.ids)||!data.w)throw Error('Word list malformed');
      const pos=new Map(data.ids.map((id,i)=>[id,i]));
      const mask=w=>Object.hasOwn(data.w,w)?data.w[w]:0;
      return {may(id,query){
        const i=pos.get(id);
        return i===undefined||query.every(([w,f])=>Math.floor(mask(w)/2**i)%2===1||Math.floor(mask(f)/2**i)%2===1);
      }};
    }).catch(err=>{englishJob=null;throw err;}));
    // Books by name: the everyday name, its other names, the title in IAST or
    // the author. Spaces do not matter, nor a final a, m or s (Shiv Puran,
    // Yoga Sutra), nor sankhya for samkhya.
    const nasal=t=>t.replace(/m(?=[kgcjtdsn])/g,'n');
    const root=w=>w.length>4?w.replace(/s$/,'').replace(/(?:am|a)$/,''):w;
    const nameParts=t=>(t.match(/[\p{L}\p{M}\p{Nd}]+/gu)||[]).map(w=>nasal(fold(w))).filter(Boolean);
    const nameOf=b=>b.name||b.title||b.book;
    const findBooks=(raw,list)=>{
      const query=nameParts(DEVA.test(raw)?toIast(raw):raw);const joined=query.join('');
      if(joined.length<3)return [];
      const best=new Map();
      for(const b of list){
        let score=0;
        for(const [i,t] of [b.name,...(b.also||[]),b.title,b.book,b.by].entries()){
          if(!t)continue;
          const parts=nameParts(t),whole=parts.join('');
          const s=whole===joined?4:whole.startsWith(joined)?3:joined.length>3&&whole.includes(joined)?2
            :query.every(q=>parts.some(w=>w.startsWith(root(q))))?1:0;
          if(s)score=Math.max(score,s*10-(b.by===t?5:0)-(i?1:0));
        }
        if(!score)continue;
        // One row per work, opening where the work opens; a version (a
        // commentary, say) stands alone only when just its own name matches.
        const lead=books.find(x=>x.work===b.work&&x.home)||b;
        const own=best.get(b.work);
        if(!own||score>own.score)best.set(b.work,{score,book:b===lead||score===own?.score?lead:b,lead});
      }
      return [...best.values()].sort((x,y)=>y.score-x.score);
    };
    const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n;};
    const showBooks=hits=>{
      const box=el('section','search-group');box.append(el('h2','search-heading smallcaps',hits.length===1?'Book':'Books'));
      const row=({book,lead})=>{
        const link=el('a','search-result search-book');
        link.href=book===lead&&book.home?book.home:book.base;
        const name=el('p','',book===lead?nameOf(book):book.book);
        const title=book===lead&&book.title&&fold(book.title)!==fold(nameOf(book))?book.title:'';
        const note=book.kind==='english'&&!(book===lead&&book.home)?`In English, ${book.by}`:lead.english?'In English and Sanskrit':'Sanskrit only';
        const small=el('small');
        if(title){const t=el('span','',title);t.lang='sa-Latn';small.append(t,' · ');}
        small.append(note);link.append(name,small);return link;
      };
      box.append(...hits.slice(0,BOOKS_FIRST).map(row));
      if(hits.length>BOOKS_FIRST){
        const more=el('button','link-button search-more',`Show all ${hits.length} books`);more.type='button';
        more.onclick=()=>{more.remove();box.append(...hits.slice(BOOKS_FIRST).map(row));};box.append(more);
      }
      target.append(box);
    };
    // The part of a long paragraph around the first match, match marked.
    const excerptOf=(text,query)=>{
      const hits=[];
      for(const m of text.matchAll(/[\p{L}\p{M}]+|\p{Nd}+/gu)){const own=words(m[0]);if(query.some(([w,f])=>own.has(w)||own.has(f)))hits.push([m.index,m.index+m[0].length]);}
      const p=el('p');p.lang='en';
      let from=0,to=text.length;
      if(text.length>260){
        from=Math.max(0,(hits[0]?.[0]||0)-90);if(from)from=text.indexOf(' ',from)+1||from;
        to=Math.min(text.length,from+240);if(to<text.length){const cut=text.lastIndexOf(' ',to);if(cut>(hits[0]?.[1]||0))to=cut;}
      }
      if(from)p.append('… ');
      let at=from;
      for(const [x,y] of hits){if(x<from||y>to)continue;p.append(text.slice(at,x),el('mark','',text.slice(x,y)));at=y;}
      p.append(text.slice(at,to));if(to<text.length)p.append('\u00a0…');
      return p;
    };
    const syncUrl=()=>{
      const params=new URLSearchParams();
      if(verseSearch.value.trim())params.set('q',verseSearch.value.trim());
      if(scope?.value)params.set('book',scope.value);
      const query=params.toString();
      history.replaceState(null,'',query?`?${query}`:location.pathname);
    };
    // One group of passages (the translations, or the Sanskrit), with its own
    // count and Show more. Books are opened in order, one after another,
    // until the page holds `limit` results; Show more carries on.
    const passages=({run,heading,chosen,hit,make,first,step})=>{
      const box=el('section','search-group');const count=el('p','search-count');count.setAttribute('role','status');
      if(heading)box.append(el('h2','search-heading smallcaps',heading));
      const list=el('div');box.append(count,list);target.append(box);
      let found=0,shown=0,done=0,missed=0,limit=first,at=0,busy=false;const held=[];
      const more=el('button','link-button search-more','Show more');more.type='button';
      const report=()=>{
        const left=chosen.length-done;
        const waiting=left>0&&!busy;
        const away=missed&&!left?(navigator.onLine===false?' · Offline, so only the texts kept on this device were searched.':` · ${missed} ${missed===1?'text':'texts'} could not be reached.`):'';
        count.textContent=`${found} ${found===1?'passage':'passages'}${found>shown?`, showing ${shown}`:''}`+
          (busy&&left?' · still searching…':waiting?` · ${left} more ${left===1?'text':'texts'} may contain it`:'')+away;
        if(found>shown||waiting){if(!more.isConnected)list.after(more);}else more.remove();
      };
      const go=async()=>{
        busy=true;report();
        while(at<chosen.length&&shown<limit){
          const book=chosen[at++];
          try{
            const rows=await loadBook(book);if(run!==generation)return null;
            for(const row of rows){
              if(!hit(book,row))continue;
              found++;
              // Past the limit, results wait behind Show more, in order.
              if(shown<limit){list.append(make(book,row));shown++;}else held.push([book,row]);
            }
          }catch{if(run!==generation)return null;missed++;}
          done++;report();
        }
        busy=false;report();return {box,found,missed};
      };
      more.onclick=()=>{
        if(run!==generation||busy)return;
        limit+=step;
        while(held.length&&shown<limit){list.append(make(...held.shift()));shown++;}
        go();
      };
      return go();
    };
    const result=(book,row,excerpt,ref)=>{
      const link=el('a','search-result');link.href=row.url;
      link.append(excerpt,el('small','',ref));return link;
    };
    const render=async()=>{
      const run=++generation;
      const raw=verseSearch.value.trim();
      target.replaceChildren();status.textContent='';
      if(raw.length<2){if(hint)hint.hidden=false;return;}
      const isRef=/^\d{1,2}\.\d{1,2}$/.test(raw);
      const isDeva=DEVA.test(raw);
      const folded=fold(isDeva?toIast(raw):raw);
      const devanagari=isDeva?raw.replace(/\s+/g,' '):'';
      if(!isRef&&folded.length<2&&!devanagari){status.textContent='Enter at least two letters.';return;}
      const pick=scope?.value||'';
      const chosen=pick==='english'?books.filter(b=>b.kind==='english'):pick.startsWith('shelf:')?books.filter(b=>`shelf:${b.shelf}`===pick):pick?books.filter(b=>b.id===pick):books;
      if(hint)hint.hidden=true;
      const named=isRef||(pick&&!pick.startsWith('shelf:'))?[]:findBooks(raw,chosen);
      if(named.length)showBooks(named);
      const query=isDeva||isRef?[]:queryWords(raw);
      let inEnglish=query.length?chosen.filter(b=>b.kind==='english'):[];
      let inSanskrit=chosen.filter(b=>b.kind==='gita'||(b.kind==='gretil'&&!isRef));
      // Open only the texts that can contain the query.
      if(inEnglish.length){
        const view=await english().catch(()=>null);
        if(run!==generation)return;
        if(view)inEnglish=inEnglish.filter(b=>view.may(b.id,query));
      }
      if(!isRef&&inSanskrit.length>1){
        const view=await overview().catch(()=>null);
        if(run!==generation)return;
        if(view)inSanskrit=inSanskrit.filter(b=>b.kind==='gita'||view.may(b.id,folded,devanagari));
      }
      const groups=[];
      // An English word can sit inside a Sanskrit one (duty in dūtyam), so
      // the two never mix. Sanskrit leads when the query is typed as Sanskrit.
      if(inEnglish.length)groups.push(()=>passages({run,heading:'In the English translations',chosen:inEnglish,first:ENGLISH_FIRST,step:30,
        hit:(book,row)=>{
          // Most lines fail a plain look for the letters; only the rest are
          // split into words, once.
          if(row.plain===undefined)row.plain=/[^\x00-\x7f’‘“”—–]/.test(row.text)?null:row.text.toLowerCase();
          if(row.plain!==null&&!query.every(([w])=>row.plain.includes(w.replace(/y$/,''))))return false;
          row.words=row.words||words(row.text);return query.every(([w,f])=>row.words.has(w)||row.words.has(f));},
        make:(book,row)=>result(book,row,excerptOf(row.text,query),`${book.book} · ${row.ref} · ${book.by}`)}));
      const sanskrit=()=>passages({run,heading:isRef?'':isDeva?'In the Sanskrit':'In the Sanskrit, by letters',chosen:inSanskrit,first:LIMIT,step:LIMIT,
        hit:(book,row)=>book.kind==='gita'&&isRef?row.ref===raw:(folded.length>=2&&row.hay.includes(folded))||(devanagari&&row.text.includes(devanagari)),
        make:(book,row)=>{const p=el('p','',row.text);p.lang=book.kind==='gita'?'sa':'sa-Latn';return result(book,row,p,`${book.book} · ${row.ref}`);}});
      // Someone who typed a book's name wants the book. Looking for the same
      // letters everywhere may open most of the library, so that waits.
      const exact=!isDeva&&!pick&&named.some(h=>h.score>=39||/\s/.test(raw));
      if(inSanskrit.length&&!exact)groups.push(sanskrit);
      if(/(?=\p{L})[^\x00-\x7f]/u.test(raw))groups.reverse();
      const kept=[];
      for(const group of groups){
        const out=await group();
        if(!out||run!==generation)return;
        if(!out.found&&!out.missed)out.box.remove();else kept.push(out);
      }
      if(exact&&inSanskrit.length){
        const ask=el('button','link-button search-more','Look for these letters in the Sanskrit too');ask.type='button';
        ask.onclick=()=>{ask.remove();sanskrit();};target.append(ask);
      }
      if(!kept.length&&!named.length)status.textContent='Nothing found. Try another spelling, or fewer words.';
    };
    let timer;
    const schedule=()=>{clearTimeout(timer);timer=setTimeout(()=>{syncUrl();render();},160);};

    fetch('/search/index.json').then(r=>{if(!r.ok)throw Error('Search list unavailable');return r.json();}).then(list=>{
      books=list.filter(b=>b&&typeof b.id==='string'&&/^[a-z0-9-]+$/.test(b.id)&&/^\/search\/index\/[a-z0-9-]+\.[0-9a-f]{12}\.json$/.test(b.file)&&/^\/(?:gita(?:\/[a-z-]+)?|(?:works|texts)\/[a-z0-9-]+)\/$/.test(b.base));
      if(!books.some(b=>b.kind==='gita'))throw Error('Search list incomplete');
      // One group per shelf: the whole shelf first, then each text on it.
      const shelves=new Map();
      for(const book of books){if(book.kind==='english')continue;const key=typeof book.shelf==='string'?book.shelf:'';if(!shelves.has(key))shelves.set(key,[]);shelves.get(key).push(book);}
      for(const [key,list] of shelves){
        const group=document.createElement('optgroup');group.label=list[0].shelf_name||'Texts';
        if(list.length>1){const all=document.createElement('option');all.value=`shelf:${key}`;all.textContent=`All of ${list[0].shelf_name||'this shelf'} (${list.length})`;group.append(all);}
        for(const book of list){const option=document.createElement('option');option.value=book.id;option.textContent=book.book;group.append(option);}
        scope?.append(group);
      }
      const translated=books.filter(b=>b.kind==='english');
      if(translated.length){
        const group=document.createElement('optgroup');group.label='English translations';
        for(const [value,text] of [['english',`All translations (${translated.length})`],...translated.map(b=>[b.id,`${b.book} · ${b.by}`])]){const option=document.createElement('option');option.value=value;option.textContent=text;group.append(option);}
        scope?.querySelector('option')?.after(group);
      }
      const params=new URLSearchParams(location.search);
      if(params.get('q'))verseSearch.value=params.get('q');
      if(scope&&params.get('book')&&[...scope.options].some(o=>o.value===params.get('book')))scope.value=params.get('book');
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
  // A quiet pill at the foot of the screen: shows a long job (keeping a book
  // offline) as it runs, or a short message with one action.
  const pill=(()=>{
    let node=null,timer=0;
    const make=()=>{
      if(node)return node;
      node=document.createElement('div');node.className='keep-progress';node.hidden=true;
      node.setAttribute('role','status');node.setAttribute('aria-live','polite');
      node.innerHTML='<span class="keep-text"></span><span class="keep-bar" aria-hidden="true"><span></span></span><button type="button" class="keep-action" hidden></button>';
      document.body.append(node);return node;
    };
    return {
      progress(text,done,of,{action,onAction}={}){
        const n=make();clearTimeout(timer);n.hidden=false;n.classList.add('is-running');
        n.querySelector('.keep-text').textContent=of?`${text} · ${Math.min(100,Math.round(done/of*100))}%`:text;
        n.querySelector('.keep-bar>span').style.width=of?`${Math.min(100,Math.max(3,done/of*100))}%`:'0';
        const b=n.querySelector('.keep-action');b.hidden=!action;
        if(action){b.textContent=action;b.onclick=()=>onAction?.();}
      },
      say(text,{action,onAction,stay}={}){
        const n=make();clearTimeout(timer);n.hidden=false;n.classList.remove('is-running');
        n.querySelector('.keep-text').textContent=text;n.querySelector('.keep-bar>span').style.width='0';
        const b=n.querySelector('.keep-action');b.hidden=!action;
        if(action){b.textContent=action;b.onclick=()=>{n.hidden=true;onAction?.();};}
        if(!stay)timer=setTimeout(()=>{n.hidden=true;},action?12000:3500);
      },
      hide(){if(node)node.hidden=true;}
    };
  })();
  // Taking a bookmark away can be undone while the message shows.
  const removeMark=(key,changed)=>{
    const marks=loadMarks(),at=marks.findIndex(m=>m.key===key);
    if(at<0)return;
    const [gone]=marks.splice(at,1);
    if(!saveMarks(marks)){pill.say('Not removed: storage is turned off.');return;}
    pill.say('Bookmark removed.',{action:'Undo',onAction:()=>{
      const now=loadMarks();
      if(!now.some(m=>m.key===key)){now.splice(Math.min(at,now.length),0,gone);if(!saveMarks(now))pill.say(NOT_SAVED);}
      changed();
    }});
  };
  // The way to the bookmarks, on every page: first of the header's icons.
  const actions=document.querySelector('.header-actions');
  if(actions){
    const link=document.createElement('a');link.className='icon-button';link.href='/bookmarks/';link.title='Bookmarks';
    link.setAttribute('aria-label','Bookmarks');if(location.pathname==='/bookmarks/')link.setAttribute('aria-current','page');
    link.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M7 4h10v16l-5-4-5 4z"/></svg>';
    actions.prepend(link);
    // The arrow leads to the Offline page, where installing is too. It takes
    // the place of the install button that the pages carry.
    const offline=link.cloneNode(false);offline.href='/offline/';offline.title='Read offline';offline.setAttribute('aria-label','Read offline');
    offline.removeAttribute('aria-current');if(location.pathname==='/offline/')offline.setAttribute('aria-current','page');
    offline.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 4v11m-4.5-4.5L12 15l4.5-4.5"/><path d="M5 19h14"/></svg>';
    const place=actions.querySelector('[data-install-header]');
    if(place)place.replaceWith(offline);else link.after(offline);
  }
  const marksPage=document.querySelector('[data-bookmarks-page]');
  if(marksPage){
    const list=marksPage.querySelector('[data-bookmark-list]');
    const empty=marksPage.querySelector('[data-bookmarks-empty]');
    const NAME_LIMIT=60;
    const bar=document.createElement('div');bar.className='bookmark-bar';list.before(bar);
    const none=document.createElement('p');none.className='note';none.textContent='Nothing in this collection yet. Under All, press Collections beside a bookmark to put it here.';list.before(none);
    // The collection being shown stays in the address, so Back returns to it.
    let shown=/^#in=([a-z0-9]+)$/.exec(location.hash)?.[1]||'';
    let sorting='';  // The bookmark whose collections are open.
    let naming='';   // 'new' or 'rename' while a name is being typed.
    const make=(tag,props={},...children)=>{const n=Object.assign(document.createElement(tag),props);n.append(...children);return n;};
    // `id` lets the same control keep the focus when the list is drawn again.
    const button=(text,id,onclick,props={})=>{const b=make('button',{type:'button',textContent:text,onclick,...props});b.dataset.control=id;return b;};
    const pick=key=>{shown=key;sorting='';naming='';history.replaceState(null,'',location.pathname+(key?`#in=${key}`:''));showMarks();};
    // Change the stored collections; false (and a message) if not stored.
    const change=edit=>{const sets=loadSets();edit(sets);if(saveSets(sets))return true;pill.say(NOT_SAVED);return false;};
    const named=name=>loadSets().find(c=>c.name.toLowerCase()===name.toLowerCase());
    const nameForm=(id,label,value,submit,done)=>{
      const input=make('input',{type:'text',maxLength:NAME_LIMIT,value,placeholder:value?'':'New collection name',autocomplete:'off'});
      input.setAttribute('aria-label','Collection name');input.dataset.control=id;
      const form=make('form',{className:'collection-form'},input,make('button',{type:'submit',textContent:label}));
      form.addEventListener('submit',event=>{event.preventDefault();const name=input.value.replace(/\s+/g,' ').trim();if(name)submit(name);});
      if(done){form.append(button('Cancel',`${id}-cancel`,done));input.addEventListener('keydown',event=>{if(event.key==='Escape')done();});}
      return form;
    };
    const showBar=(marks,sets,current)=>{
      const has=new Set(marks.map(m=>m.key));
      const chips=make('div',{className:'collection-chips'});chips.setAttribute('role','group');chips.setAttribute('aria-label','Collections');
      const chip=(key,name,count)=>{const b=button(`${name} · ${count}`,`pick-${key}`,()=>pick(key));b.setAttribute('aria-pressed',String(key===shown));return b;};
      chips.append(chip('','All',marks.length),...sets.map(c=>chip(c.key,c.name,c.marks.filter(k=>has.has(k)).length)),
        button('+ New','new',()=>{naming='new';showMarks('name');}));
      bar.replaceChildren(chips);
      const stop=back=>()=>{naming='';showMarks(back);};
      if(naming==='new')bar.append(nameForm('name','Create','',name=>{
        const old=named(name);
        if(old){pick(old.key);pill.say('You already have that collection.');return;}
        const key=newKey();
        if(change(all=>all.push({key,name,marks:[]})))pick(key);
      },stop('new')));
      else if(naming==='rename'&&current)bar.append(nameForm('name','Rename',current.name,name=>{
        const old=named(name);
        if(old&&old.key!==current.key){pill.say('Another collection has that name.');return;}
        if(change(all=>{const c=all.find(x=>x.key===current.key);if(c)c.name=name;}))stop('rename')();
      },stop('rename')));
      else if(current)bar.append(make('div',{className:'collection-tools'},
        button('Rename','rename',()=>{naming='rename';showMarks('name');},{className:'link-button'}),
        button('Delete collection','delete',()=>{
          const at=loadSets().findIndex(c=>c.key===current.key);let gone=null;
          if(at<0){pick('');return;}
          if(!change(all=>{[gone]=all.splice(at,1);}))return;
          pick('');
          pill.say('Deleted. Its bookmarks stay.',{action:'Undo',onAction:()=>{
            if(change(all=>{if(!all.some(c=>c.key===gone.key))all.splice(Math.min(at,all.length),0,gone);}))pick(gone.key);
          }});
        },{className:'link-button'})));
    };
    const put=(mark,set,on)=>change(all=>{
      const c=all.find(x=>x.key===set);if(!c)return;
      c.marks=c.marks.filter(k=>k!==mark);if(on)c.marks.push(mark);
    });
    const sorter=(m,sets)=>{
      const chips=make('div',{className:'collection-chips'});chips.setAttribute('role','group');chips.setAttribute('aria-label','Put in collections');
      for(const c of sets){
        const on=c.marks.includes(m.key);
        const b=button(c.name,`put-${c.key}`,()=>{put(m.key,c.key,!on);showMarks();});
        b.setAttribute('aria-pressed',String(on));chips.append(b);
      }
      return make('div',{className:'bookmark-sorter'},...(sets.length?[chips]:[]),nameForm('put-new','Add','',name=>{
        // A name already in use puts the bookmark in that collection.
        const old=named(name),key=old?.key||newKey();
        if(old?put(m.key,key,true):change(all=>all.push({key,name,marks:[m.key]})))showMarks('put-new');
      }));
    };
    // Backup: everything in one file the reader keeps. Restoring only adds to
    // what is here; it never deletes or replaces a bookmark.
    const plural=(n,what)=>`${n} ${what}${n===1?'':'s'}`;
    const saveBackup=()=>{
      const day=new Date(),two=n=>String(n).padStart(2,'0');
      const data={app:'shastralaya-bookmarks',v:1,saved:day.toISOString(),marks:loadMarks(),collections:loadSets()};
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,1)],{type:'application/json'}));
      make('a',{href:url,download:`shastralaya-bookmarks-${day.getFullYear()}-${two(day.getMonth()+1)}-${two(day.getDate())}.json`}).click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
      pill.say(`Backup of ${plural(data.marks.length,'bookmark')} sent to downloads.`);
    };
    const restoreBackup=text=>{
      let data=null;
      try{data=JSON.parse(text)}catch{}
      if(data?.app!=='shastralaya-bookmarks'||!Array.isArray(data.marks)||!Array.isArray(data.collections)){pill.say('That is not a bookmarks backup.');return;}
      if(data.v!==1){pill.say('This backup needs a newer version. Reload.');return;}
      const str=(v,max)=>typeof v==='string'?v.slice(0,max):'';
      const oldMarks=storage.get(MARKS);
      const marks=loadMarks(),sets=loadSets(),keyOf=new Map();
      let added=0;
      for(const m of data.marks.filter(goodMark)){
        const mark={base:m.base,page:m.page,id:str(m.id,80),offset:Number.isSafeInteger(m.offset)&&m.offset>0?m.offset:0,
          words:Array.isArray(m.words)&&m.words.length===2?[str(m.words[0],20),str(m.words[1],500)]:null,
          title:str(m.title,300),where:str(m.where,300),by:str(m.by,300),check:str(m.check,200),at:Number.isFinite(m.at)?m.at:0,key:m.key};
        // The same spot, bookmarked again since, is still one bookmark.
        const here=marks.find(x=>x.key===mark.key)||marks.find(x=>sameSpot(x,mark));
        keyOf.set(m.key,here?.key||mark.key);
        if(!here){marks.push(mark);added++;}
      }
      let grouped=0;
      for(const c of data.collections.filter(goodSet)){
        const name=c.name.replace(/\s+/g,' ').trim().slice(0,NAME_LIMIT);if(!name)continue;
        let set=sets.find(x=>x.name.toLowerCase()===name.toLowerCase())||sets.find(x=>x.key===c.key);
        if(!set){set={key:c.key,name,marks:[]};sets.push(set);grouped++;}
        for(const key of c.marks)if(keyOf.has(key)&&!set.marks.includes(keyOf.get(key))){set.marks.push(keyOf.get(key));grouped++;}
      }
      if(!added&&!grouped){pill.say('Everything in that file is already here.');return;}
      marks.sort((a,b)=>(b.at||0)-(a.at||0));
      // Both lists or neither: put the first back if the second does not fit.
      if(!saveMarks(marks)||!saveSets(sets)){storage.set(MARKS,oldMarks||'');showMarks();pill.say('Not restored: storage is full or turned off.');return;}
      pick('');
      pill.say(added?`Restored ${plural(added,'bookmark')}.`:'Collections restored.');
    };
    const file=make('input',{type:'file',accept:'.json,application/json',hidden:true});
    file.addEventListener('change',()=>{
      const chosen=file.files[0];file.value='';if(!chosen)return;
      if(chosen.size>2e7){pill.say('That is not a bookmarks backup.');return;}
      chosen.text().then(restoreBackup,()=>pill.say('That file could not be read.'));
    });
    const saveButton=button('Save a backup','backup',saveBackup,{className:'link-button'});
    list.after(make('div',{className:'bookmark-backup'},
      make('p',{className:'note',textContent:'Clearing this browser’s data erases bookmarks. A backup file brings them back, here or on another device.'}),
      make('div',{className:'collection-tools'},saveButton,button('Restore a backup','restore',()=>file.click(),{className:'link-button'})),file));
    const showMarks=focus=>{
      const held=typeof focus==='string'?focus:document.activeElement?.dataset?.control;
      const marks=loadMarks(),sets=loadSets(),current=sets.find(c=>c.key===shown);
      if(shown&&!current){shown='';history.replaceState(null,'',location.pathname);}
      const inside=current?marks.filter(m=>current.marks.includes(m.key)):marks;
      empty.hidden=marks.length>0;
      none.hidden=!current||inside.length>0||!marks.length;
      bar.hidden=!marks.length&&!sets.length;
      saveButton.hidden=bar.hidden;
      showBar(marks,sets,current);
      list.replaceChildren(...inside.map(m=>{
        const item=document.createElement('li');item.className='bookmark';
        const link=document.createElement('a');link.href=`${m.base}${m.page}/#bookmark=${m.key}`;
        if(Array.isArray(m.words)){
          const words=document.createElement('span');words.className='bookmark-words';
          words.lang=String(m.words[0]);words.textContent=String(m.words[1]);link.append(words);
        }
        const place=document.createElement('span');place.className='bookmark-place';
        place.textContent=`${m.title}, ${m.where}`;link.append(place);
        if(m.by){const by=document.createElement('small');by.textContent=m.by;link.append(by);}
        const where=`${m.title}, ${m.where}`,open=sorting===m.key;
        const names=sets.filter(c=>c.marks.includes(m.key)).map(c=>c.name);
        const sort=button('Collections',`sort-${m.key}`,()=>{sorting=open?'':m.key;showMarks();},{className:'link-button'});
        sort.setAttribute('aria-expanded',String(open));sort.setAttribute('aria-label',`Collections of ${where}`);
        const tools=make('div',{className:'bookmark-tools'},sort);
        if(current){
          // Here a bookmark only leaves this collection; All removes it.
          const out=button('Take out',`out-${m.key}`,()=>{
            if(!put(m.key,current.key,false))return;
            showMarks();
            pill.say('Taken out of this collection.',{action:'Undo',onAction:()=>{put(m.key,current.key,true);showMarks();}});
          },{className:'link-button'});
          out.setAttribute('aria-label',`Take ${where} out of ${current.name}`);tools.append(out);
        }else{
          const remove=button('Remove',`remove-${m.key}`,()=>{removeMark(m.key,showMarks);showMarks();},{className:'link-button'});
          remove.setAttribute('aria-label',`Remove bookmark ${where}`);tools.append(remove);
        }
        item.append(link);
        if(names.length)item.append(make('p',{className:'bookmark-in',textContent:`In ${names.join(', ')}`}));
        item.append(tools);
        if(open)item.append(sorter(m,sets));
        return item;
      }));
      if(held)marksPage.querySelector(`[data-control="${held}"]`)?.focus({preventScroll:true});
    };
    showMarks();
    window.addEventListener('pageshow',event=>{if(event.persisted)showMarks()});
    window.addEventListener('storage',event=>{if(event.key===MARKS||event.key===SETS||event.key===null)showMarks()});
  }
  // Ways to read a work: one quiet picker. Choosing a way of reading the Gītā
  // is remembered, so every chapter opens that way until the reader changes it.
  const GITA_WAY=/^(\/gita\/(?:[a-z-]+\/)?)(?:\d+\/)?$/;
  for(const picker of document.querySelectorAll('[data-versions]')){
    document.addEventListener('click',event=>{if(picker.open&&!picker.contains(event.target))picker.open=false;});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&picker.open){picker.open=false;picker.querySelector('summary')?.focus();}});
  }
  document.addEventListener('click',event=>{
    const link=event.target.closest?.('a[data-version-choice]');if(!link)return;
    const m=new URL(link.href,location.href).pathname.match(GITA_WAY);
    if(m)storage.set('shastralaya-gita-way',m[1]);
  });
  const gitaWay=storage.get('shastralaya-gita-way');
  // On the Gītā's own page the choice stands under the title and leads to the
  // full list of ways to read, further down.
  let wayName=null;
  const gitaCover=location.pathname==='/gita/'&&document.getElementById('ways')&&document.querySelector('.cover');
  if(gitaCover){
    const line=document.createElement('p');line.className='center cover-way';
    line.innerHTML='<a class="versions-pill" href="#ways"><span class="versions-label">Reading: <span>Sanskrit verses only</span></span><span class="versions-change">Change</span></a>';
    wayName=line.querySelector('.versions-label>span');gitaCover.after(line);
  }
  if(gitaWay&&gitaWay!=='/gita/'&&GITA_WAY.test(gitaWay)&&location.pathname==='/gita/'){
    const way=document.querySelector(`.versions-list a[href="${CSS.escape(gitaWay)}"] .version-name`);
    if(way){
      for(const a of document.querySelectorAll('[data-gita-chapter]'))a.href=`${gitaWay}${a.dataset.gitaChapter}/`;
      const begin=document.querySelector('.begin');if(begin&&begin.getAttribute('href')==='/gita/1/')begin.href=`${gitaWay}1/`;
      if(wayName)wayName.textContent=way.textContent;
    }
  }
  // Compare: tap a verse's number to read what each commentary says on it.
  // Each comment is read from that commentary's own chapter page, so nothing
  // is copied or re-aligned, and a kept (offline) commentary works offline.
  const compareHost=document.querySelector('[data-compare]');
  if(compareHost){
    let list=[];try{list=JSON.parse(compareHost.dataset.compare||'[]');}catch{}
    const chapter=compareHost.dataset.chapter;
    const english=compareHost.dataset.compareEnglish||'';
    const pages=new Map();
    const loadPage=key=>{
      if(!pages.has(key))pages.set(key,fetch(`/gita/${key}/${chapter}/`,{credentials:'same-origin'}).then(r=>r.ok?r.text():Promise.reject(new Error(String(r.status))))
        .then(t=>new DOMParser().parseFromString(t,'text/html')).catch(err=>{pages.delete(key);throw err;}));
      return pages.get(key);
    };
    const openKeys=()=>{try{return new Set(JSON.parse(storage.get('shastralaya-compare')||'[]'));}catch{return new Set();}};
    const saveKeys=set=>storage.set('shastralaya-compare',JSON.stringify([...set]));
    // One-time hint: shown on the first verse until a number has been tapped once.
    const hint=compareHost.querySelector('[data-verse-hint]');
    if(hint&&!storage.get('shastralaya-compare-seen'))hint.hidden=false;
    const seen=()=>{storage.set('shastralaya-compare-seen','1');if(hint)hint.hidden=true;};
    const sheet=document.createElement('div');sheet.className='compare-sheet';sheet.hidden=true;
    sheet.setAttribute('role','dialog');sheet.setAttribute('aria-modal','false');sheet.setAttribute('aria-labelledby','compare-title');
    document.body.append(sheet);
    const close=()=>{sheet.hidden=true;document.body.classList.remove('comparing');};
    const show=async(key,section)=>{
      const body=section.querySelector('.compare-body');
      body.textContent='Opening…';
      try{
        const doc=await loadPage(key);
        const found=doc.querySelector(`#v${CSS.escape(sheet.dataset.verse)} .commentary`);
        const copy=found&&document.importNode(found,true);
        // Addresses belong to the page the comment comes from.
        for(const node of copy?[copy,...copy.querySelectorAll('[id]')]:[])node.removeAttribute('id');
        for(const a of copy?copy.querySelectorAll('.fn a'):[])a.replaceWith(...a.childNodes);
        body.replaceChildren(copy||Object.assign(document.createElement('p'),{className:'note',textContent:'No comment on this verse in the source.'}));
      }catch(_){body.textContent=navigator.onLine===false?'Not kept on this device yet. Keep this commentary on the Offline page to read it with no connection.':'Could not open this commentary just now.';}
    };
    const open=verse=>{
      const keys=openKeys();
      sheet.dataset.verse=verse;
      const ref=`${chapter}.${verse}`;
      sheet.innerHTML='';
      const head=document.createElement('div');head.className='compare-head';
      head.innerHTML='<h2 id="compare-title"></h2><a class="compare-link"></a><button type="button" class="compare-close" aria-label="Close">×</button>';
      head.querySelector('h2').textContent=`Verse ${ref} in each commentary`;
      const link=head.querySelector('.compare-link');link.href=`#v${verse}`;link.textContent='Link to this verse';
      head.querySelector('.compare-close').addEventListener('click',close);
      sheet.append(head);
      const scroll=document.createElement('div');scroll.className='compare-scroll';sheet.append(scroll);
      if(english){
        const p=document.createElement('p');p.className='note compare-english';
        const a=document.createElement('a');a.href=english;a.textContent='Swami Swarupananda’s English for this chapter';
        p.append(a,' (follows the chapter, not each verse)');scroll.append(p);
      }
      for(const [key,name,work] of list){
        const section=document.createElement('details');section.className='compare-item';
        section.innerHTML='<summary><span class="version-name"></span><small></small></summary><div class="compare-body"></div>';
        section.querySelector('.version-name').textContent=name;section.querySelector('small').textContent=work;
        section.addEventListener('toggle',()=>{
          const now=openKeys();
          if(section.open){now.add(key);show(key,section);}else now.delete(key);
          saveKeys(now);
        });
        scroll.append(section);
        if(keys.has(key))section.open=true;
      }
      sheet.hidden=false;document.body.classList.add('comparing');
      head.querySelector('.compare-close').focus({preventScroll:true});
    };
    compareHost.addEventListener('click',event=>{
      const number=event.target.closest('.verse-number');if(!number)return;
      event.preventDefault();
      const verse=number.closest('.verse')?.id.replace(/^v/,'');
      if(verse){seen();history.replaceState(null,'',`#v${verse}`);open(verse);}
    });
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!sheet.hidden)close();});
  }
  // Install as an app, from the Offline page: a button in browsers that offer
  // an install prompt, a one-line hint for the browser's own menu in others.
  const installNote=document.querySelector('[data-install-note]');
  if(installNote){
    const row=document.querySelector('[data-install-row]');
    const standalone=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
    const ios=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
    if(standalone)installNote.textContent='Installed: you are reading in the Śāstrālaya app.';
    else if(ios)installNote.textContent='To install: tap Share, then “Add to Home Screen”. It opens in its own window and works offline.';
    row?.querySelector('[data-install]')?.addEventListener('click',()=>install());
  }
  let installPrompt=null;
  const install=async()=>{
    if(!installPrompt)return;installPrompt.prompt();
    const choice=await installPrompt.userChoice.catch(()=>null);installPrompt=null;
    const row=document.querySelector('[data-install-row]');if(row)row.hidden=true;
    if(choice?.outcome==='accepted'&&installNote)installNote.textContent='Installed. Open Śāstrālaya from your apps or home screen.';
  };
  addEventListener('beforeinstallprompt',event=>{
    event.preventDefault();installPrompt=event;
    const row=document.querySelector('[data-install-row]');if(row)row.hidden=false;
  });
  addEventListener('appinstalled',()=>{
    const row=document.querySelector('[data-install-row]');if(row)row.hidden=true;
    if(installNote)installNote.textContent='Installed. Open Śāstrālaya from your apps or home screen.';
    pill.say('Installed. Śāstrālaya now opens as its own app and works offline.');
  });
  // Offline. The worker does the keeping; the page asks for one book, chapter
  // or source file at a time and waits, so long runs stop and resume cleanly.
  const BOOK_RE=/^\/(?:gita(?:\/[a-z-]+)?|texts\/[a-z0-9-]+|works\/[a-z0-9-]+)\/$/;
  const canKeep='serviceWorker' in navigator&&'caches' in window&&(location.protocol==='https:'||location.hostname==='localhost');
  const worker=canKeep?new Promise(resolve=>addEventListener('load',()=>{
    navigator.serviceWorker.register('/sw.js').catch(()=>{});
    navigator.serviceWorker.ready.then(resolve);
    // A new release took over: offer the newest pages without interrupting.
    if(navigator.serviceWorker.controller){
      navigator.serviceWorker.addEventListener('controllerchange',()=>
        pill.say('Śāstrālaya has been updated.',{action:'Reload',onAction:()=>location.reload(),stay:true}),{once:true});
    }
  })):null;
  // A kept page opened from this device turned out to have a newer published
  // text: the kept copy is already replaced, so a reload shows it.
  if(canKeep)navigator.serviceWorker.addEventListener('message',event=>{
    if(event.data?.type==='page-updated')
      pill.say('This page has been updated.',{action:'Reload',onAction:()=>location.reload(),stay:true});
  });
  const ask=(message,onProgress)=>worker.then(reg=>new Promise((resolve,reject)=>{
    const channel=new MessageChannel();
    channel.port1.onmessage=event=>{
      const d=event.data||{};
      if(d.type==='progress')onProgress?.(d.done,d.of,d.bytes);
      else if(d.type==='done'){channel.port1.close();d.ok?resolve(d):reject(new Error(d.error||'failed'));}
    };
    reg.active.postMessage(message,[channel.port2]);
  }));
  // Remembered per book: its page count once kept whole, or 'removed' once
  // the reader removed it, so opening it again does not silently re-keep it.
  const keptKey=base=>`shastralaya-saved:${base}`;
  const autoKeep=()=>storage.get('shastralaya-autokeep')!=='false';
  const isWhole=(have,total)=>have.length===total+1;
  const why=err=>/quota/i.test(String(err&&(err.name||'')+err.message))?'This device has no more room for offline copies. What was kept so far stays.':
    navigator.onLine===false?'The connection dropped. What was kept so far stays; press again to carry on.':'Something interrupted the download. What was kept so far stays; press again to carry on.';
  const fmt=n=>n>=1e7?`${Math.round(n/1e6)} MB`:n>=1e6?`${(n/1e6).toFixed(1)} MB`:`${Math.max(1,Math.round(n/1e3))} KB`;
  // Downloads that can be paused and resumed at any moment, even after the
  // browser is closed: the books still to keep are listed on this device,
  // every page already kept stays, and none is fetched twice. Several books
  // come at once whatever the connection reports, so mobile data is not held back.
  const DL='shastralaya-downloads';
  // The queue counts bytes, since pages differ a great deal in size: `size` is
  // the whole download, `got` the books finished, `seen` the most shown so far.
  // One left by an earlier release counted pages; about 9,400 bytes each.
  const loadQ=()=>{try{
    const q=JSON.parse(storage.get(DL)||'null');if(!q||!Array.isArray(q.jobs)||!q.jobs.length)return null;
    if(!Number.isFinite(q.size)){
      for(const j of q.jobs)j.bytes=j.pages*9400;
      q.size=(q.pages||0)*9400;q.got=(q.done||0)*9400;q.seen=q.got;
    }
    return q;
  }catch{return null;}};
  const saveQ=q=>storage.set(DL,q&&q.jobs.length?JSON.stringify(q):'');
  // Never slowed on purpose: the connection's own speed is the only limit.
  // Twelve books at once: many are tiny, and fewer would mostly be waiting for
  // replies. The worker opens at most twelve files at a time over all of them.
  const lanesNow=()=>12;
  const isPause=err=>/Paused/.test(String(err&&err.message));
  const isQuota=err=>/quota/i.test(String(err&&(err.name||'')+err.message));
  const dl={running:false,done:0,run:0,last:0,stop:null,waiting:false,watchers:new Set()};
  // "62 of 141 MB".
  const amount=(done,of)=>{const y=fmt(of),u=y.slice(-3),x=done?fmt(done):`0${u}`;return `${x.endsWith(u)?x.slice(0,-3):x} of ${y}`;};
  const shown=q=>Math.min(q.size,Math.max(q.seen,q.got,dl.running?dl.done:0));
  const tell=()=>{for(const f of dl.watchers)f();};
  const pauseDownloads=()=>{
    const q=loadQ();if(q){q.seen=shown(q);q.state='paused';saveQ(q);}
    worker?.then(()=>ask({type:'pause'})).catch(()=>{});
    pill.say('Paused. Everything kept so far stays.',{action:'Resume',onAction:resumeDownloads});tell();
  };
  const resumeDownloads=()=>{const q=loadQ();if(!q)return;q.state='running';q.retries=0;saveQ(q);runDownloads();tell();};
  const cancelDownloads=()=>{saveQ(null);worker?.then(()=>ask({type:'pause'})).catch(()=>{});pill.hide();tell();};
  // `kept` counts what is already on this device, so a fresh download of the
  // whole library shows all of it (what is kept plus what is left), never
  // only the part still to come.
  const enqueue=(jobs,label,kept=0)=>{
    const q=loadQ()||{state:'running',jobs:[],label,size:kept,got:kept,seen:kept};
    if(q.jobs.length)q.label='your downloads';
    for(const j of jobs)if(!q.jobs.some(x=>x.key===j.key)){q.jobs.push(j);q.size+=j.bytes;}
    q.state='running';q.retries=0;saveQ(q);runDownloads();tell();
  };
  async function runDownloads(){
    if(dl.running||!worker)return;
    if(!loadQ()||loadQ().state!=='running')return;
    if(navigator.onLine===false){
      addEventListener('online',()=>runDownloads(),{once:true});
      pill.say('Waiting for a connection. The download carries on by itself.');return;
    }
    const go=async()=>{
      await worker;
      const q=loadQ();if(!q||q.state!=='running'||dl.running)return;
      const mine=++dl.run;const live=()=>mine===dl.run;
      dl.running=true;dl.last=Date.now();dl.done=0;navigator.storage?.persist?.().catch(()=>{});
      const partial=new Map(),taken=new Set();let painted=false,failure=null;
      const paint=()=>{
        if(painted)return;painted=true;
        requestAnimationFrame(()=>{
          painted=false;const now=loadQ();if(!live()||!now||now.state!=='running')return;
          dl.done=Math.min(now.size,Math.max(now.seen,now.got+[...partial.values()].reduce((a,b)=>a+b,0)));
          pill.progress(`Keeping ${now.label}`,dl.done,now.size,{action:'Pause',onAction:pauseDownloads});tell();
        });
      };
      paint();
      const lane=async()=>{
        for(;;){
          const cur=loadQ();if(!live()||!cur||cur.state!=='running'||failure)return;
          const job=cur.jobs.find(j=>!taken.has(j.key));if(!job)return;taken.add(job.key);
          const onPage=(d,of,bytes=job.bytes*d/job.pages)=>{if(!live())return;dl.last=Date.now();partial.set(job.key,Math.min(job.bytes,bytes));paint();};
          try{
            if(job.work){
              try{await ask({type:'save-work',work:job.work,books:job.books},onPage);}
              catch(err){if(isPause(err)||isQuota(err))throw err;let at=0;for(const b of job.books){await ask({type:'save-book',base:b.base,total:b.total,lanes:lanesNow()},d=>onPage(at+d));at+=b.total+1;}}
            }else await ask({type:'save-book',base:job.base,total:job.total,lanes:lanesNow()},onPage);
            for(const b of job.books||[job])storage.set(keptKey(b.base),String(b.total));
            if(!live())return;
            const after=loadQ();
            if(after){after.jobs=after.jobs.filter(j=>j.key!==job.key);after.got=Math.min(after.size,after.got+job.bytes);after.seen=Math.max(after.seen,Math.min(after.size,dl.done));after.retries=0;saveQ(after);}
          }catch(err){failure=failure||err;}
          finally{partial.delete(job.key);paint();}
        }
      };
      await Promise.all(Array.from({length:lanesNow()},lane));
      if(!live())return;
      dl.running=false;
      const q2=loadQ();
      if(!failure&&!q2){pill.say(`Kept: ${q.label==='your downloads'?'your downloads':q.label} can be read offline.`);}
      else if(failure&&!isPause(failure)&&q2){
        if(isQuota(failure)){q2.state='paused';q2.why='This device has no more room for offline copies. What was kept so far stays.';saveQ(q2);pill.say(q2.why);}
        else if(navigator.onLine===false){addEventListener('online',()=>runDownloads(),{once:true});pill.say('The connection dropped. The download carries on by itself when you are back online.');}
        else{
          q2.retries=(q2.retries||0)+1;
          if(q2.retries<=3){saveQ(q2);setTimeout(runDownloads,4000*q2.retries);}
          else{q2.state='paused';q2.why='Something kept interrupting the download. What was kept so far stays; press Resume to carry on.';saveQ(q2);pill.say(q2.why,{action:'Resume',onAction:resumeDownloads});}
        }
      }else if(q2&&q2.state==='running')setTimeout(runDownloads,0);  // more was added meanwhile, or it was paused and resumed at once
      tell();
    };
    // One tab downloads at a time; the others just show it.
    // A run the phone froze in the background can be dropped (see below);
    // dropping it also lets go of the lock so a fresh run can start.
    const guarded=()=>Promise.race([go(),new Promise(resolve=>{dl.stop=resolve;})]);
    // Waiting for the lock, rather than giving up when it is taken, lets a run
    // that is just ending hand over, and another tab carry on if this one closes.
    if(!navigator.locks?.request){guarded();return;}
    if(dl.waiting)return;
    dl.waiting=true;
    navigator.locks.request('shastralaya-downloads',()=>{dl.waiting=false;return guarded();}).catch(()=>{dl.waiting=false;});
  }
  const restartDownloads=()=>{dl.run++;dl.running=false;dl.stop?.();dl.stop=null;runDownloads();};
  // The browser may stop the worker in the middle of a download, and then no
  // answer ever comes: after a silent minute the run starts afresh.
  setInterval(()=>{if(dl.running&&loadQ()?.state==='running'&&navigator.onLine!==false&&Date.now()-dl.last>60000)restartDownloads();},10000);
  // Phones freeze a page and may stop its worker while the browser is in the
  // background. Coming back, a run that has gone quiet is started afresh: it
  // carries on from what is kept and the count stays on the whole download.
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState!=='visible')return;
    if(dl.running&&Date.now()-dl.last>8000)restartDownloads();
    else if(!dl.running&&loadQ()?.state==='running')runDownloads();
    tell();
  });
  addEventListener('storage',event=>{if(event.key===DL){tell();if(loadQ()?.state==='running')runDownloads();}});
  if(worker&&loadQ()?.state==='running')worker.then(()=>runDownloads());
  // A book's own page: keep it, or search inside it, right under Begin
  // reading. The Gītā's Sanskrit commentaries have no search of their own.
  // Its English versions have one.
  const GITA_EN=['swarupananda','mahadeva-sastri'];
  const bookTools=(()=>{
    const base=document.body.dataset.offlineBase||'';
    const after=document.querySelector('[data-continue-book]');
    if(!after||!BOOK_RE.test(base))return null;
    const [,shelf,slug]=base.split('/');
    const id=shelf==='texts'?`en-${slug}`:shelf==='works'?slug:!slug?'gita':GITA_EN.includes(slug)?`en-gita-${slug}`:'';
    const row=document.createElement('div');row.className='book-tools';
    if(worker)row.innerHTML='<button type="button" data-offline-this-book aria-pressed="false" title="Keep every page on this device" class="is-checking">Keep offline</button>';
    if(id){const a=document.createElement('a');a.href=`/search/?book=${id}`;a.textContent='Search this book';row.append(a);}
    if(row.children.length)after.after(row);
    return row;
  })();
  if(worker){
    const base=document.body.dataset.offlineBase||'';
    const total=Number(document.body.dataset.offlineTotal);
    const chapter=Number(document.body.dataset.offlineChapter)||0;
    const onBook=BOOK_RE.test(base)&&Number.isSafeInteger(total)&&total>=1;
    const row=document.querySelector('[data-offline-row]')||bookTools;
    const bookButton=row?.querySelector('[data-offline-this-book]');
    const chapterButton=row?.querySelector('[data-offline-this-chapter]');
    const note=document.querySelector('[data-offline-note]');
    const showBook=have=>{
      const whole=isWhole(have,total);
      bookButton?.setAttribute('aria-pressed',String(whole));
      if(bookTools&&!bookButton.disabled){bookButton.textContent=whole?'Kept offline':'Keep offline';bookButton.classList.remove('is-checking');}
      chapterButton?.setAttribute('aria-pressed',String(have.includes(chapter)));
      if(note){
        const chapters=have.filter(n=>n>0).length;
        note.replaceChildren();
        if(whole)note.append('Kept on this device for reading offline. ');
        else if(base==='/gita/'&&chapters)note.append(`${chapters} of ${total} chapters kept on this device. `);
        if(whole||(base==='/gita/'&&chapters)){const a=document.createElement('a');a.href='/offline/';a.textContent='Offline';note.append(a);note.hidden=false;}
        else note.hidden=true;
      }
    };
    const refreshBook=()=>ask({type:'status',books:[{base,total}],sources:[]}).then(r=>showBook(r.books[base]||[])).catch(()=>bookButton?.classList.remove('is-checking'));
    if(onBook){
      if(row)row.hidden=false;
      const label=row?.querySelector('span');
      const run=async(button,message,removing)=>{
        for(const b of row.querySelectorAll('button'))b.disabled=true;
        if(bookTools)bookButton.textContent=removing?'Removing…':'Keeping…';
        try{
          const what=message.pages?'this chapter':'this book';
          await ask(message,(done,of)=>{if(label)label.textContent=`Keeping ${done}/${of}`;if(!removing)pill.progress(`Keeping ${what} offline`,done,of);});
          pill.say(removing?'Removed from this device.':`Kept: ${what} can now be read offline.`);
          if(message.pages===undefined)storage.set(keptKey(base),removing?'removed':String(total));
          else if(removing)storage.set(keptKey(base),'removed');
        }catch(err){if(label)label.textContent='Not kept';pill.say(why(err));}
        for(const b of row.querySelectorAll('button'))b.disabled=false;
        if(label&&/^Keeping/.test(label.textContent))label.textContent='Offline';
        refreshBook();
      };
      bookButton?.addEventListener('click',()=>{
        const removing=bookButton.getAttribute('aria-pressed')==='true';
        run(bookButton,{type:removing?'remove-book':'save-book',base,total},removing);
      });
      chapterButton?.addEventListener('click',()=>{
        const removing=chapterButton.getAttribute('aria-pressed')==='true';
        run(chapterButton,{type:removing?'remove-book':'save-book',base,total,pages:[chapter]},removing);
      });
      // Opening a book keeps all of it, unless the reader turned that off,
      // removed this book, or asked the browser to save data.
      const flag=storage.get(keptKey(base));
      worker.then(()=>{
        if(autoKeep()&&!navigator.connection?.saveData&&flag!==String(total)&&flag!=='removed'){
          // The button waits for this, so that one press never means two things.
          if(bookTools){bookButton.disabled=true;bookButton.textContent='Keeping…';bookButton.classList.remove('is-checking');}
          const ended=()=>{if(bookTools)bookButton.disabled=false;refreshBook();};
          ask({type:'save-book',base,total},(done,of)=>{if(done<of)pill.progress('Keeping this book for offline reading',done,of);})
            .then(()=>{storage.set(keptKey(base),String(total));ended();pill.say('Kept on this device. You can read it offline.');})
            .catch(err=>{ended();pill.say(why(err));});
        }
        refreshBook();
      });
    }
    const page=document.querySelector('[data-offline-page]');
    if(page)setupOfflinePage(page);
  }else{
    document.querySelector('[data-offline-unsupported]')?.removeAttribute('hidden');
  }
  function setupOfflinePage(page){
    for(const s of page.querySelectorAll('[data-offline-controls]'))s.hidden=false;
    const items=[...page.querySelectorAll('[data-offline-item]')].map(node=>({node,base:node.dataset.base,total:Number(node.dataset.total),bytes:Number(node.dataset.bytes)||0,title:node.querySelector('.offline-title')?.textContent||'',have:[]}))
      .filter(x=>BOOK_RE.test(x.base)&&Number.isSafeInteger(x.total));
    const sources=[...page.querySelectorAll('[data-source-item]')].map(node=>({node,urls:(node.dataset.urls||'').split(' ').filter(u=>/^\/downloads\/[a-z0-9-]+\.(?:txt|json)$/.test(u)),title:node.querySelector('.offline-title')?.textContent||'',kept:false}));
    const allButton=page.querySelector('[data-offline-all]');
    const sourceAll=page.querySelector('[data-source-all]');
    const status=page.querySelector('[data-offline-status]');
    const sourceStatus=page.querySelector('[data-source-status]');
    const storageNote=page.querySelector('[data-offline-storage]');
    const auto=page.querySelector('[data-offline-auto]');
    const readToggle=page.querySelector('[data-offline-read]');
    const clearRow=page.querySelector('[data-offline-clear-row]');
    const clearButton=page.querySelector('[data-offline-clear]');
    const sourceClearRow=page.querySelector('[data-source-clear-row]');
    const sourceClear=page.querySelector('[data-source-clear]');
    const pauseRow=page.querySelector('[data-offline-pause-row]');
    page.querySelector('[data-offline-cancel]')?.addEventListener('click',()=>{cancelDownloads();status.textContent='Download cancelled. What was kept so far stays.';refresh();});
    const jobOf=it=>({key:it.base,base:it.base,total:it.total,title:it.title,pages:it.total+1,bytes:it.bytes});
    // Room on this device for a download, as the browser reports it.
    const roomFor=async need=>{
      try{const est=await navigator.storage?.estimate?.();if(!est||!est.quota)return {ok:true};
        const free=Math.max(0,est.quota-(est.usage||0));return {ok:need<=free*0.9,free};}
      catch{return {ok:true};}
    };
    const setRead=on=>{readToggle.setAttribute('aria-pressed',String(on));readToggle.textContent=on?'On':'Off';};
    ask({type:'get-prefs'}).then(r=>setRead(r.keepRead!==false)).catch(()=>{});
    readToggle.addEventListener('click',async()=>{
      const on=readToggle.getAttribute('aria-pressed')!=='true';
      try{await ask({type:'set-prefs',keepRead:on});setRead(on);
        pill.say(on?'Pages you read will be kept for offline reading.':'Pages you read are no longer kept, and those kept that way were removed.');
      }catch(err){pill.say(why(err));}
      refresh();
    });
    clearButton.addEventListener('click',async()=>{
      if(busy)return;lock(true);
      try{
        await ask({type:'clear-reading'});
        for(const it of items)storage.set(keptKey(it.base),'');
        status.textContent='Everything kept for reading was removed from this device.';pill.say(status.textContent);
      }catch(err){status.textContent=why(err);}
      lock(false);refresh();
    });
    let busy=false;
    const setAuto=()=>{auto.setAttribute('aria-pressed',String(autoKeep()));auto.textContent=autoKeep()?'On':'Off';};
    setAuto();
    auto.addEventListener('click',()=>{storage.set('shastralaya-autokeep',autoKeep()?'false':'true');setAuto();});
    // Until this device has been checked, nothing claims to be kept or not:
    // the buttons say so and wait, so no wrong count is ever shown.
    let checked=false;
    const showChecking=()=>{
      for(const t of page.querySelectorAll('[data-offline-toggle],[data-source-toggle],[data-offline-chapter]'))t.disabled=true;
      for(const t of page.querySelectorAll('[data-offline-toggle],[data-source-toggle]'))t.textContent='…';
      allButton.disabled=true;allButton.textContent='Checking what is on this device…';
      sourceAll.disabled=true;sourceAll.textContent='Checking…';
      if(!loadQ())status.textContent='Checking what is kept on this device. This takes a moment when a lot is kept.';
    };
    showChecking();
    const paint=()=>{
      if(!checked)return;
      for(const it of items){
        const whole=isWhole(it.have,it.total);
        const t=it.node.querySelector('[data-offline-toggle]');
        t.setAttribute('aria-pressed',String(whole));
        t.toggleAttribute('data-partial',!whole&&it.have.length>0);
        t.textContent=whole?'Kept':it.have.length?'Keep rest':'Keep';
        t.setAttribute('aria-label',`${whole?'Remove':'Keep'} ${it.title}`);
        for(const c of it.node.querySelectorAll('[data-offline-chapter]'))c.setAttribute('aria-pressed',String(it.have.includes(Number(c.dataset.offlineChapter))));
      }
      for(const src of sources){
        const t=src.node.querySelector('[data-source-toggle]');
        t.setAttribute('aria-pressed',String(src.kept));t.textContent=src.kept?'Kept':'Keep';
        t.setAttribute('aria-label',`${src.kept?'Remove':'Keep'} the source files of ${src.title}`);
      }
      const all=items.every(it=>isWhole(it.have,it.total));
      if(clearRow)clearRow.hidden=!items.some(it=>it.have.length);
      if(sourceClearRow)sourceClearRow.hidden=!sources.some(s=>s.kept);
      if(!busy&&!loadQ()){
        allButton.textContent=all?'The whole library is kept':'Keep the whole library';
        allButton.disabled=all;
        // A finished or cancelled download leaves no count behind.
        if(/^(Keeping|Paused)/.test(status.textContent))status.textContent=all?'Every page of the library is on this device.':'';
        const allSrc=sources.every(s=>s.kept);
        sourceAll.textContent=allSrc?'All source files are kept':'Keep all source files';
        sourceAll.disabled=allSrc;
      }
      navigator.storage?.estimate?.().then(est=>{
        if(!storageNote||!est||!est.usage)return;
        storageNote.textContent=`This browser is using ${fmt(est.usage)} for Śāstrālaya on this device.`;
      }).catch(()=>{});
    };
    // Asked 100 books at a time: the worker answers for at most that many
    // per request, and the library holds over 300.
    // The batches go together: the worker lists what is kept once and
    // answers each from that list.
    const refresh=async()=>{
      try{
        const books={},files={},urls=sources.flatMap(s=>s.urls),asks=[];
        for(let i=0;i<Math.max(items.length,urls.length);i+=100)
          asks.push(ask({type:'status',books:items.slice(i,i+100).map(({base,total})=>({base,total})),sources:urls.slice(i,i+100)}));
        for(const r of await Promise.all(asks)){Object.assign(books,r.books);Object.assign(files,r.sources);}
        for(const it of items)it.have=books[it.base]||[];
        for(const s of sources)s.kept=s.urls.length>0&&s.urls.every(u=>files[u]);
        if(!checked){
          checked=true;
          if(/^Checking/.test(status.textContent))status.textContent='';
          if(!busy)lock(false);
          sourceAll.disabled=false;
        }
        paint();
      }catch{
        if(!checked&&/^Checking/.test(status.textContent))status.textContent='Could not check what is kept on this device. Reload the page to try again.';
      }
    };
    const lock=on=>{busy=on;for(const b of page.querySelectorAll('.offline-list button,[data-offline-chapter]'))b.disabled=on;};
    // The whole library: queued book by book, so it can be paused and
    // resumed at any time. If none of the Gītā's versions are kept yet, they
    // all come together in one download.
    allButton.addEventListener('click',async()=>{
      const q=loadQ();
      if(q&&q.state==='running'){pauseDownloads();return;}
      if(q){resumeDownloads();return;}
      const todo=items.filter(it=>!isWhole(it.have,it.total));
      if(!todo.length)return;
      const need=todo.reduce((n,it)=>n+it.bytes*(1-it.have.length/(it.total+1)),0);
      const room=await roomFor(need);
      if(!room.ok){status.textContent=`This needs about ${fmt(need)}, but this browser allows only ${fmt(room.free)} more for Śāstrālaya on this device. Keep single books instead, or free some space.`;return;}
      const jobs=[];
      const gita=todo.filter(it=>it.base.startsWith('/gita/'));
      if(gita.length>1&&gita.every(it=>!it.have.length)&&gita.length===items.filter(it=>it.base.startsWith('/gita/')).length)
        jobs.push({key:'work:gita',work:'gita',title:'Bhagavad Gītā',books:gita.map(it=>({base:it.base,total:it.total})),pages:gita.reduce((n,it)=>n+it.total+1,0),bytes:gita.reduce((n,it)=>n+it.bytes,0)});
      for(const it of todo)if(!jobs[0]?.books?.some(b=>b.base===it.base))jobs.push(jobOf(it));
      status.textContent=`About ${fmt(need)} to download${room.free?`; ${fmt(room.free)} free for Śāstrālaya on this device`:''}.`;
      const kept=items.filter(it=>isWhole(it.have,it.total)).reduce((n,it)=>n+it.bytes,0);
      enqueue(jobs,'the library',kept);
    });
    dl.watchers.add(()=>{
      if(!checked){if(!dl.running)refresh();return;}
      const q=loadQ();
      if(pauseRow)pauseRow.hidden=!q;
      if(q?.state==='running'){allButton.disabled=false;allButton.textContent='Pause';status.textContent=`Keeping ${q.label} · ${amount(shown(q),q.size)}`;lock(true);}
      else if(q){allButton.disabled=false;allButton.textContent='Resume';status.textContent=q.why||`Paused at ${amount(shown(q),q.size)}. Resume whenever you like; nothing kept is lost.`;lock(false);}
      if(!dl.running){lock(Boolean(q&&q.state==='running'));refresh();}
    });
    page.addEventListener('click',async event=>{
      const button=event.target.closest('button');
      if(!button||busy)return;
      const item=items.find(it=>it.node.contains(button));
      if(button.matches('[data-offline-toggle]')&&item){
        const whole=isWhole(item.have,item.total);
        lock(true);
        try{
          if(whole){await ask({type:'remove-book',base:item.base,total:item.total});storage.set(keptKey(item.base),'removed');status.textContent=`${item.title} removed from this device.`;}
          else{lock(false);enqueue([jobOf(item)],item.title);return;}
        }catch(err){status.textContent=why(err);}
        lock(false);refresh();
      }else if(button.matches('[data-offline-chapter]')&&item){
        const n=Number(button.dataset.offlineChapter);
        const has=item.have.includes(n);
        lock(true);
        try{
          await ask({type:has?'remove-book':'save-book',base:item.base,total:item.total,pages:[n]});
          if(has)storage.set(keptKey(item.base),'removed');
          status.textContent=`Chapter ${n} ${has?'removed':'kept'}.`;
        }catch(err){status.textContent=why(err);}
        lock(false);refresh();
      }else if(button.matches('[data-source-toggle]')){
        const src=sources.find(s=>s.node.contains(button));if(!src)return;
        lock(true);
        try{
          for(const url of src.urls)await ask({type:src.kept?'remove-source':'save-source',url});
          sourceStatus.textContent=`Source files of ${src.title} ${src.kept?'removed':'kept'}.`;
        }catch(err){sourceStatus.textContent=why(err);}
        lock(false);refresh();
      }
    });
    sourceAll.addEventListener('click',async()=>{
      if(busy)return;
      navigator.storage?.persist?.().catch(()=>{});
      const todo=sources.filter(s=>!s.kept);
      lock(true);sourceAll.disabled=true;
      try{
        let n=0;
        for(const src of todo){
          sourceStatus.textContent=`Keeping source files · ${++n} of ${todo.length}`;pill.progress('Keeping source files',n,todo.length);
          for(const url of src.urls)await ask({type:'save-source',url});
        }
        sourceStatus.textContent='Every source file is on this device.';pill.say(sourceStatus.textContent);
      }catch(err){sourceStatus.textContent=why(err);}
      lock(false);refresh();
    });
    sourceClear?.addEventListener('click',async()=>{
      if(busy)return;lock(true);
      try{await ask({type:'clear-sources'});sourceStatus.textContent='All source files were removed from this device.';pill.say(sourceStatus.textContent);}
      catch(err){sourceStatus.textContent=why(err);}
      lock(false);refresh();
    });
    worker.then(refresh).then(tell);
  }
})();
