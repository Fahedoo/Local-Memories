/* Écran d'import, affiché dans la pop-up « Importer » (library.js).
   A : objet `app` de main.py, B : objet `bridge` de window.qml. Renvoie la fonction qui affiche un état. */
document.head.insertAdjacentHTML('beforeend',`<style>.imp{
h1{font-size:30px;margin:0 0 6px}h1 b{color:var(--acc)}p{margin:0 0 14px}.mut{color:var(--mut)}
button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:8px 18px;cursor:pointer}button:hover{border-color:#555}
button.go{background:var(--acc);border-color:var(--acc);color:#111;font-weight:700}button:disabled{opacity:.4;cursor:default}
button.link{background:none;border:0;padding:0;color:var(--acc);text-decoration:underline}

.dropzone{display:block;width:100%;border:2px dashed #444;border-radius:18px;padding:38px 20px;margin:20px 0;text-align:center;background:var(--card)}.dropzone:hover{border-color:var(--acc)}
.dropzone strong{display:block;font-size:20px}
.row{display:flex;gap:12px;align-items:center;padding:10px 14px;background:var(--card);border-radius:10px;margin-bottom:6px}.row .n{flex:1;min-width:0;overflow-wrap:anywhere}
.row small{display:block;color:var(--mut)}.row small.bad,.bad{color:#ff8a80}.row button{padding:2px 10px}
.foot{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:18px}.box{background:var(--card);border-radius:12px;padding:14px 16px;margin:14px 0;overflow-wrap:anywhere}
.track{height:12px;background:var(--line);border-radius:9px;overflow:hidden;margin:18px 0 10px}.track i{display:block;height:100%;background:var(--acc);transition:width .2s}
ul{margin:8px 0 0;padding-left:20px;max-height:180px;overflow:auto}
}</style>`);
function mountImport(M,A,B){
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const size=b=>b>=1e9?(b/1e9).toFixed(1).replace('.',',')+' Go':Math.max(b?1:0,Math.round(b/1e6))+' Mo';
const pl=(n,w)=>`${n.toLocaleString('fr')} ${w}${n>1?'s':''}`;
const eta=s=>s==null?'':s<60?'moins d’une minute':`environ ${Math.round(s/60)} min`;
const q=s=>M.querySelector(s);let shown='';
function html(s){
  if(s.phase==='opening')return `<h1>Ouverture de tes souvenirs…</h1><p class="mut">Un instant.</p>`;
  if(s.phase==='import'){const p=s.progress,k=p.total?p.done/p.total*100:0;
    return `<h1>Import en cours</h1><p class="mut z">${esc(p.name)}</p><div class="track"><i style="width:${k}%"></i></div>
    <p class="pct"></p><p class="mut">Tes ZIP ne sont pas modifiés. Tu peux arrêter et reprendre plus tard.</p><button data-a="cancel">Arrêter</button>`;}
  if(s.phase==='done'){const r=s.result;
    return `<h1>${r.errors.length?'Import terminé, avec des erreurs':'C’est prêt !'}</h1><div class="box">${pl(r.added,'souvenir')} importé${r.added>1?'s':''}${r.skipped?`<br>${r.skipped.toLocaleString('fr')} déjà dans ta bibliothèque`:''}<br><span class="mut">${esc(s.dest)}</span></div>
    ${r.errors.length?`<div class="box bad">${pl(r.errors.length,'fichier')} illisible${r.errors.length>1?'s':''} dans les ZIP. Retélécharge le ZIP concerné puis réimporte-le.<ul>${r.errors.slice(0,50).map(e=>`<li>${esc(e)}</li>`).join('')}</ul></div>`:''}
    <button class="go" data-a="openLibrary">Voir mes souvenirs</button>`;}
  const n=s.zips.reduce((a,z)=>a+z.count,0),short=s.need>0&&s.free<s.need,busy=s.phase==='analyse';
  return `<h1>Importer</h1><p class="mut">${s.hasLib?'Ajoute des ZIP à ta bibliothèque, ou ouvre un autre dossier.':'Tes souvenirs Snapchat, chez toi, sans abonnement. Tes souvenirs ne quittent jamais ton PC.'}</p>
  ${s.message?`<div class="box bad">${esc(s.message)}</div>`:''}
  <button class="dropzone" data-b="pickZips"><strong>Dépose ici les ZIP de ton export</strong><span class="mut">ou clique pour les choisir (tous en même temps si tu en as plusieurs)</span></button>
  ${s.zips.map((z,i)=>`<div class="row"><div class="n">${esc(z.name)}<small class="${z.error?'bad':''}">${z.error?esc(z.error):`${pl(z.count,'souvenir')} · ${size(z.size)}`}</small></div><button data-a="removeZip" data-i="${i}" title="Retirer de la liste">✕</button></div>`).join('')}
  ${busy?'<p class="mut">Lecture des ZIP…</p>':''}
  ${s.zips.length&&!busy&&!n&&s.zips.some(z=>z.links)?'<div class="box bad">Cet export ne contient que des liens, pas les photos et vidéos. Refais une demande sur Snapchat en cochant l’option qui inclut les fichiers médias.</div>'
    :s.zips.some(z=>!z.error)&&!busy&&!n?'<div class="box bad">Aucun souvenir dans ces ZIP. Si ton export est en plusieurs parties, ajoute-les toutes.</div>':''}
  ${n?`<div class="box">Rangés dans <b>${esc(s.dest)}</b>${s.hasLib?'':' · <button class="link" data-b="pickDestination">changer</button>'}<br><span class="${short?'bad':'mut'}">${s.need?`${size(s.need)} nécessaires, ${size(s.free)} libres`:'Tout est déjà dans ta bibliothèque.'}${short?' : pas assez de place':''}</span></div>`:''}
  <div class="foot">${n?`<button class="go" data-a="startImport" ${short||busy?'disabled':''}>Importer ${pl(n,'souvenir')}</button>`:''}
  <button data-b="pickLibrary">Ouvrir un dossier déjà extrait</button></div>`;
}
M.onclick=e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.b)B[b.dataset.b]();else if(b.dataset.i)A[b.dataset.a](+b.dataset.i);else A[b.dataset.a]();};
return function render(json){
  const s=JSON.parse(json);
  if(s.phase==='open'){location.href='/';return s;}
  const h=s.phase==='import'?'import':html(s);
  if(h!==shown){shown=h;M.innerHTML=html(s);}  // pendant l'import, seule la barre bouge : le bouton reste cliquable
  if(s.phase==='import'){const p=s.progress;q('.track i').style.width=(p.total?p.done/p.total*100:0)+'%';
    q('.z').textContent=p.name||'Préparation…';
    q('.pct').textContent=`${size(p.done)} sur ${size(p.total)}${p.eta==null?'':' · '+eta(p.eta)+(p.eta<60?' restante':' restantes')}`;}
  return s;
};
}
