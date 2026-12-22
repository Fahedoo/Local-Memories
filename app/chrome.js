/* La fenêtre n'a pas de barre Windows : on la déplace par le haut de la page, double-clic pour agrandir. */
document.head.insertAdjacentHTML('beforeend',`<style>:root{color-scheme:dark}
::-webkit-scrollbar{width:12px;height:12px}::-webkit-scrollbar-thumb{background:#3a3a42;border-radius:9px;border:3px solid transparent;background-clip:content-box}
::-webkit-scrollbar-thumb:hover{background-color:#5a5a64}::-webkit-scrollbar-track{margin:12px 0}</style>`);
function windowChrome(B){
  const grip=e=>e.button===0&&e.clientY<58&&!e.target.closest('button,a,input,dialog,.tile,.pic,#ss-l,#ss-r');
  let from=null;
  addEventListener('mousedown',e=>{from=grip(e)?e:null;});
  addEventListener('mouseup',()=>{from=null;});
  addEventListener('mousemove',e=>{
    if(!from||!(e.buttons&1))return;
    if(Math.hypot(e.clientX-from.clientX,e.clientY-from.clientY)>4){B.startMove(from.clientX,from.clientY);from=null;}
  });
  addEventListener('dblclick',e=>{if(grip(e))B.toggleMax();});
}
