// Options de la reservation : le total suit le choix du client. Le serveur recalcule toujours ; sans JavaScript, il redemande de verifier le total.
const f=document.querySelector('form[data-base]');
if(f){const $=i=>document.getElementById(i),d=f.dataset,l=document.documentElement.lang,eur=c=>l==='en'?'€'+(c/100).toFixed(2):(c/100).toFixed(2).replace('.',',')+' €';
const calc=()=>{let t=+d.base;[['pdj',+d.pdj],['animaux',+d.animal]].forEach(([k,p])=>{const s=$(k),n=s?+s.value:0,x=n*p;t+=x;const a=$('l-'+k),b=$('m-'+k);if(a){a.hidden=b.hidden=!n;a.textContent=a.dataset.t+' x '+n;b.textContent=eur(x)}});
 f.elements.total.value=(t/100).toFixed(2);$('tot').textContent=eur(t);const b=$('payer');if(b&&b.dataset.t)b.textContent=b.dataset.t.replace('{p}',eur(t))};
f.addEventListener('change',calc);addEventListener('pageshow',calc);calc()}
// Formule : la liste se met a jour des que le client choisit
document.querySelectorAll('.formule input').forEach(x=>x.addEventListener('change',()=>x.form.requestSubmit()));
