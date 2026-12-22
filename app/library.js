/* <native-video> : se comporte comme <video> pour l'interface, mais la lecture est faite par Qt (ffmpeg). */
const BRIDGE=new Promise(ok=>new QWebChannel(qt.webChannelTransport,c=>{
  setupImport(c.objects.app,c.objects.bridge);setupUpdate(c.objects.app);windowChrome(c.objects.bridge);
  const b=c.objects.bridge,to=(sig,fn)=>b[sig].connect((s,...a)=>{if(NV&&NV.seq===s)NV[fn](...a);});
  to('position','_pos');to('playing','_play');to('ended','_end');to('failed','_fail');to('size','_size');ok(b);}));
let NV=null,NVSEQ=0,NVVOL=1;
const mmss=ms=>{const s=Math.floor(ms/1000);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');};
document.head.insertAdjacentHTML('beforeend',`<style>
html.natif .ov{display:none} /* l'overlay est dessiné par Qt */
native-video{display:block}native-video .pic{width:40vw;height:60vh;background:#000 center/cover;cursor:pointer}#ss native-video .pic{cursor:default}
.tile native-video,.tile native-video .pic{width:100%!important;height:100%!important;aspect-ratio:auto!important}
native-video .ctl{display:flex;gap:10px;align-items:center;padding:8px 4px 0;font-size:13px}
header{padding-right:150px;user-select:none}.x{top:50px} /* place des boutons de la fenêtre */
@media(max-width:860px){#count{visibility:hidden;width:0}}
#impdlg{width:min(600px,92vw);max-height:86vh;overflow:auto;padding:26px 28px;color:var(--txt);background:#121215;border:1px solid var(--line);border-radius:18px}
#impdlg::backdrop{background:rgba(0,0,0,.65)}#impdlg h1{font-size:24px}#impdlg .dropzone{margin:14px 0}
#impdlg .shut{position:absolute;top:14px;right:16px;background:none;border:0;color:var(--mut);font-size:18px;cursor:pointer}#impdlg .shut:hover{color:#fff}
#empty-imp{display:block}
#maj{display:none;align-items:center;justify-content:center;gap:14px;min-height:46px;padding:6px 18px;background:#24240a;border-bottom:1px solid #55530c;font-size:14px}#maj.on{display:flex}
#maj .btn{padding:4px 14px;font-size:13px}.maj-x{background:none;border:0;color:var(--mut);font-size:15px;cursor:pointer}.maj-x:hover{color:#fff}
.maj-opt{display:block;margin-top:20px;font-size:12px;color:var(--mut);cursor:pointer}.maj-opt input{accent-color:var(--acc);vertical-align:-2px}
#imp{white-space:nowrap;background:var(--card);color:inherit;border:1px solid var(--line);border-radius:999px;padding:7px 14px;font:inherit;font-size:13px;cursor:pointer}#imp:hover{border-color:var(--acc)}
native-video .conv{height:100%;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.7);color:#fff}
native-video button{background:none;border:0;color:#fff;font-size:18px;cursor:pointer;width:26px}
native-video input{accent-color:var(--acc);min-width:0}native-video .sk{flex:1}native-video .vol{width:60px}</style>`);
function setupImport(A,B){
  const btn=document.createElement('button'),dlg=document.createElement('dialog');
  btn.id='imp';btn.textContent='＋ Importer';btn.title='Ajouter des ZIP ou changer de dossier';
  dlg.id='impdlg';dlg.innerHTML='<button class="shut" title="Fermer">✕</button><div class="imp"></div><label class="maj-opt"><input type="checkbox"> <span></span></label>';
  $('header').append(btn);document.body.append(dlg);
  const render=mountImport(dlg.querySelector('.imp'),A,B);let phase='',message='';
  const open=()=>{stopPreview();closeLB();closeSS();if(!dlg.open)dlg.showModal();};  // la vidéo est dessinée au-dessus de la page : on la ferme
  window.openImport=open;window.savePrefs=p=>A.setPrefs(JSON.stringify(p));
  const update=json=>{
    const s=render(json),p=s.progress;
    if(s.hasLib&&!window.HASLIB&&s.phase==='accueil'){location.href='/';return;}  // bibliothèque ouverte pendant le chargement
    if(window.OPENING&&s.phase!=='opening'){window.OPENING=false;if(!ITEMS.length)viewLib();}
    btn.textContent=s.phase==='import'?`Import ${p.total?Math.floor(p.done/p.total*100):0} %`:'＋ Importer';
    if((phase&&phase!==s.phase&&s.phase==='done')||(s.message&&s.message!==message))open();  // fin ou souci pendant que la pop-up était fermée
    phase=s.phase;message=s.message;
  };
  btn.onclick=open;dlg.querySelector('.shut').onclick=()=>dlg.close();
  dlg.onmousedown=e=>{if(e.target===dlg)dlg.close();};  // clic à côté
  dlg.onclose=()=>{if(phase==='done')A.openLibrary();};  // recharge la bibliothèque avec les nouveaux souvenirs
  A.changed.connect(update);A.getState(update);B.dropped.connect(open);
}
/* Bandeau de mise à jour, sous l'en-tête. Fermé avec la croix, il revient au prochain lancement. */
function setupUpdate(A){
  const bar=document.createElement('div'),opt=$('#impdlg .maj-opt'),box=$('input',opt);let hidden=!!sessionStorage.majFermee;
  bar.id='maj';bar.setAttribute('role','status');$('header').after(bar);
  const render=json=>{
    const u=JSON.parse(json),busy=u.status==='downloading'||u.status==='installing';
    box.checked=u.enabled;$('span',opt).textContent=`Vérifier les mises à jour au démarrage (version ${u.current})`;
    bar.className=u.status==='none'||hidden||!u.enabled?'':'on';
    const text={available:`Une mise à jour est disponible (version ${u.version})`,downloading:`Téléchargement de la mise à jour… ${u.percent} %`,
      installing:'Installation… l’application va se rouvrir.',error:u.error}[u.status]||'';
    bar.innerHTML='<span></span>'+(busy?'':'<button class="btn"></button><button class="maj-x" title="Plus tard" aria-label="Plus tard">✕</button>');
    $('span',bar).textContent=text;
    if(!busy){$('.btn',bar).textContent=u.status==='error'?'Réessayer':'Mettre à jour';$('.btn',bar).onclick=()=>A.installUpdate();
      $('.maj-x',bar).onclick=()=>{hidden=true;sessionStorage.majFermee=1;bar.className='';};}
  };
  box.onchange=()=>A.enableUpdates(box.checked);
  A.updateChanged.connect(render);A.getUpdate(render);
}
customElements.define('native-video',class extends HTMLElement{
  get src(){return this.getAttribute('src');}
  set src(v){this.setAttribute('src',v);if(this.isConnected)this._load();}
  connectedCallback(){
    NV=this;document.documentElement.classList.add('natif');
    this.innerHTML='<div class="pic"></div>';
    if(this.hasAttribute('controls')){
      this.innerHTML+='<div class="ctl"><button class="pp">⏸</button><input class="sk" type="range" min="0" value="0"><span class="tm"></span><input class="vol" type="range" min="0" max="1" step=".05" title="Volume"></div>';
      const q=s=>this.querySelector(s);q('.vol').value=NVVOL;
      q('.pp').onclick=()=>this.toggle();
      q('.sk').oninput=async e=>(await BRIDGE).seek(+e.target.value);
      q('.vol').oninput=async e=>{NVVOL=+e.target.value;(await BRIDGE).setVolume(NVVOL);};
    }
    this.pic=this.firstChild;if(this.hasAttribute('controls'))this.pic.onclick=()=>this.toggle();
    this.pic.style.backgroundImage=`url(${this.src.replace('media','thumb').split('?')[0]})`;  // en attendant la 1re image
    this._load();this._track();
  }
  disconnectedCallback(){
    const s=this.seq;BRIDGE.then(b=>b.unload(s));
    if(NV===this){NV=null;document.documentElement.classList.remove('natif');}
  }
  async _load(){
    this.seq=++NVSEQ;const s=this.seq,b=await BRIDGE,conv=!this.src.includes('hevc=1');
    if(conv){  // lecture directe impossible : le serveur prépare une copie H.264 (gardée ensuite)
      b.unload(s-1);this.pic.innerHTML='<div class="conv">Format rare, conversion en cours…</div>';
      await fetch(this.src,{method:'HEAD'}).catch(()=>{});this.pic.innerHTML='';
    }
    if(NV===this&&s===this.seq)b.load(s,this.src.match(/media\/(\w+)/)[1],this.hasAttribute('muted'),conv,this.hasAttribute('loop'));
  }
  _track(){  // la vidéo Qt suit l'emplacement de l'élément dans la page
    if(NV!==this)return;
    const r=this.pic.getBoundingClientRect(),cut=this.closest('.tile')?$('header').getBoundingClientRect().bottom:0,k=[r.x,r.y,r.width,r.height,cut].join();
    if(k!==this._k){this._k=k;BRIDGE.then(b=>{if(NV===this)b.place(r.x,r.y,r.width,r.height,cut);});}
    requestAnimationFrame(()=>this._track());
  }
  async toggle(){(await BRIDGE).toggle();}
  _size(w,h){this.videoWidth=w;this.videoHeight=h;
    const st=this.pic.style;st.width=`min(92vw, ${w}px, ${80*w/h}vh)`;st.height='auto';st.aspectRatio=`${w}/${h}`;
    if(this.onloadedmetadata)this.onloadedmetadata();}
  _pos(ms,total){this.currentTime=ms/1000;this.duration=total/1000;const k=this.querySelector('.sk');
    if(k){k.max=total;k.value=ms;this.querySelector('.tm').textContent=mmss(ms)+' / '+mmss(total);}}
  _play(on){this.paused=!on;this.classList.toggle('paused',!on);const p=this.querySelector('.pp');if(p)p.textContent=on?'⏸':'▶';}
  _end(){this.ended=true;if(this.onended)this.onended();}
  _fail(m){this.error=m;if(this.onerror)this.onerror();}
});
document.addEventListener('keydown',e=>{if(e.key===' '&&NV&&$('#lb').classList.contains('open')){e.preventDefault();NV.toggle();}});
