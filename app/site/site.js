{// ---------- Dates, choix rapides, chambres ----------
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const du=$('#du'),au=$('#au'),ad=$('#ad');
const f=x=>x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');
const plus=(s,n)=>{const[y,m,j]=s.split('-').map(Number);return f(new Date(y,m-1,j+n))};
if(du){
 const auj=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Paris'}).format(new Date()),t=auj(),js=(()=>{const[y,m,j]=t.split('-').map(Number);return new Date(y,m-1,j).getDay()})();
 const rapide={soir:[0,1],demain:[1,2],weekend:js===6?[0,1]:js===0?[5,7]:[5-js,7-js]};
 const marque=()=>{let pris=false;$$('.vite button').forEach(b=>{const r=rapide[b.dataset.v],o=!pris&&du.value===plus(t,r[0])&&au.value===plus(t,r[1]);pris=pris||o;b.setAttribute('aria-pressed',o)})};
 const ok=()=>{if(!du.value)return;au.min=plus(du.value,1);if(!au.value||au.value<=du.value)au.value=au.min;marque()};
 du.min=t;if(!du.value)du.value=t;du.addEventListener('change',ok);au.addEventListener('change',marque);ok();
 $$('.vite button').forEach(b=>b.addEventListener('click',()=>{const r=rapide[b.dataset.v];du.value=plus(t,r[0]);au.min=plus(du.value,1);au.value=plus(t,r[1]);marque()}));
 const pans=$$('.pan'),ouvre=p=>pans.forEach(x=>{const o=x===p;x.classList.toggle('ouvert',o);x.querySelector('h3 button').setAttribute('aria-expanded',o);x.querySelector('.det').inert=!o});
 pans.forEach(p=>p.querySelector('h3 button').addEventListener('click',()=>ouvre(p)));ouvre(pans[0]);
 const nb=n=>{ad.value=n;$$('.nb button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.n==n));const c=$('.cinq');c.hidden=n<5};
 $$('.nb button').forEach(b=>b.addEventListener('click',()=>{const n=+b.dataset.n;nb(n);ouvre(pans.find(p=>+p.dataset.p>=n)||pans.at(-1))}));
 const bas=$('.bas');new IntersectionObserver(x=>bas.classList.toggle('cache',x[0].isIntersecting),{threshold:.6}).observe($('#resa'));
 ad.addEventListener('change',()=>nb(+ad.value));nb(+ad.value);
 // Entre minuit et 7 h : « tout de suite » (la nuit en cours) ou « ce soir » (la nuit suivante). ?nuit=1.5 sur le site d'essai = voir la page comme a 1 h 30.
 const zn=$('#nuit'),fo=$('#resa'),hm=()=>new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date()).split(':').map(Number);
 const es=$('.essai')?parseFloat(new URLSearchParams(location.search).get('nuit')):NaN /* vente ouverte : pas de bandeau, toujours la vraie heure (null >= 0 est vrai !) */,hN=()=>es>=0&&es<24?[Math.floor(es),Math.round(es%1*60)]:hm();
 const montre=o=>{zn.hidden=!o;fo.classList.toggle('choix',o)};
 const nuit=()=>{const[H,M]=hN();if(H>=7)return montre(false);const lg=document.documentElement.lang,jour=n=>{const[y,m,j]=plus(auj(),n).split('-').map(Number);return new Intl.DateTimeFormat(lg,{weekday:'long'}).format(new Date(y,m-1,j))};
  const mm=String(M).padStart(2,'0'),v={h:lg==='fr'?(H?H+' h ':'minuit ')+(M?mm:''):lg==='en'?(H||12)+'.'+mm+' am':H+':'+mm,a:jour(0),b:jour(1)};
  zn.querySelectorAll('[data-t]').forEach(x=>x.textContent=x.dataset.t.replace(/\{(\w)\}/g,(_,k)=>v[k].trim()));montre(true)};
 const etape=o=>{zn.querySelector('.tel').hidden=!o;zn.querySelectorAll('.q,.deux,.deux+.lien').forEach(x=>x.hidden=o)};
 zn.addEventListener('click',x=>{const b=x.target.closest('[data-q]');if(!b)return;const q=b.dataset.q;
  if(q==='oui'){etape(true);zn.querySelector('.tel p').focus()}else if(q==='retour')etape(false);else{montre(false);if(q==='soir'){du.value=t;au.value=plus(t,1);ok()}du.focus({preventScroll:true})}});
 nuit();
 // page restee ouverte apres minuit : les dates et le choix sont refaits avant de reserver
 const change=()=>auj()!==t&&(location.reload(),true);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)change()});setInterval(change,60000);fo.addEventListener('submit',x=>{if(auj()!==t){x.preventDefault();location.reload()}});
}
// ---------- Promotions a duree limitee (reglees par Ivo) : l'heure de fin vient du serveur, jamais de l'horloge du client ----------
const of=$('#offres');
if(of){
 const t=JSON.parse(of.dataset.t),lg=document.documentElement.lang,mis=(s,o)=>s.replace(/\{(\w)\}/g,(_,k)=>o[k]);let L=[],fin=0,lu=0;
 const heure=x=>{const[a,b]=x.split(':').map(Number);return lg==='en'?((a%12)||12)+(b?'.'+String(b).padStart(2,'0'):'')+(a<12?' am':' pm'):lg==='es'?a+':'+String(b).padStart(2,'0'):a+' h'+(b?' '+String(b).padStart(2,'0'):'')};
 const jour=x=>new Intl.DateTimeFormat(lg,{day:'numeric',month:'long',timeZone:'UTC'}).format(new Date(x+'T00:00Z')),z=n=>String(n).padStart(2,'0');
 const reste=s=>s>=86400?Math.floor(s/86400)+' '+t.j+' '+Math.floor(s%86400/3600)+' '+t.h:s>=3600?Math.floor(s/3600)+' '+t.h+' '+z(Math.floor(s%3600/60)):s>=600?Math.floor(s/60)+' '+t.min:Math.floor(s/60)+' '+t.min+' '+z(s%60)+' '+t.s;
 const el=(b,c,x)=>{const y=document.createElement(b);if(c)y.className=c;if(x)y.textContent=x;return y},prixNormal=new Map($$('.prix[data-ch]').map(x=>[x,x.textContent]));
 const temps=()=>{const now=performance.now()/1000;if(L.some(x=>x.fin<=now)&&now-lu>1)return lire();L.forEach(x=>{const r=mis(t.reste,{r:reste(Math.max(0,Math.floor(x.fin-now)))});x.v.forEach(y=>{if(y.textContent!==r)y.textContent=r})})};
 const pose=d=>{const now=performance.now()/1000;prixNormal.forEach((v,k)=>k.textContent=v);$$('.mini').forEach(x=>{x.dataset.n=x.dataset.n||x.textContent;x.textContent=x.dataset.n});
  L=d.promos.map(p=>{const x={fin:now+p.reste,v:[]},o=el('div','offre'),g=el('p'),c=el('strong','cpt');g.append(el('b','',p.titre));if(p.prix)g.append(' '+mis(t.prix,{p:p.prix,a:p.avant}));x.v.push(c);o.append(g,c);
   const q=[];if(p.revient)q.push(mis(t.tous,{x:heure(p.h1),y:heure(p.h2),d:jour(p.au)}));if($('.essai'))q.push(t.essai);if(q.length)o.append(el('small','',q.join('. ')));
   const k=p.prix&&$('.prix[data-ch="'+p.chambre+'"]');const mn=p.prix&&$('.mini[data-ch="'+p.chambre+'"]');if(mn)mn.textContent=lg==='en'?'€'+p.prix:p.prix+' €';if(k){const y=el('span','cpt');k.replaceChildren(el('s','',p.avant+' €'),' ',el('b','',p.prix+' €'),y);x.v.push(y)}
   x.o=o;return x});of.replaceChildren(...L.map(x=>x.o));of.hidden=!L.length;temps()};
 const lire=()=>{lu=performance.now()/1000;fetch('/offres/'+lg,{cache:'no-store'}).then(r=>r.ok?r.json():Promise.reject()).then(pose).catch(()=>{L=L.filter(x=>x.fin>performance.now()/1000);if(!L.length)of.hidden=true})};
 lire();setInterval(()=>{if(!document.hidden){if(performance.now()/1000-lu>60)lire();else temps()}},1000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)lire()});
}
// ---------- Ciel vivant au-dessus de l'hotel : vraie heure et vraie saison de Pamiers ----------
const cv=$('#ciel'),r=$('#h');
if(cv&&r){
 const out=$('#hs'),msg=$('#hm'),M=JSON.parse(r.dataset.m),en=document.documentElement.lang==='en',calme=matchMedia('(prefers-reduced-motion:reduce)');
 const now=new Date(),p=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Paris',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(now).split(':').map(Number);
 const vue=$('.essai')?parseFloat(new URLSearchParams(location.search).get('nuit')):NaN;if(vue>=0&&vue<24){p[0]=Math.floor(vue);p[1]=vue%1*60}
 const jan=new Date(now.getFullYear(),0,1),N=Math.floor((now-jan)/864e5)+1,dec=-.4093*Math.cos(2*Math.PI*(N+10)/365),lat=.7525;
 const dec0=((p[0]-now.getUTCHours()+36)%24)-12,midi=12-1.61/15+dec0;
 const haut=h=>{const H=(h-midi)*Math.PI/12;return Math.asin(Math.sin(lat)*Math.sin(dec)+Math.cos(lat)*Math.cos(dec)*Math.cos(H))};
 let h=0,al=0,cible=0;
 const texte=v=>{const H=Math.floor(v)%24,m=Math.round((v%1)*60);return en?((H%12)||12)+(m?'.'+String(m).padStart(2,'0'):'')+(H<12?' am':' pm'):H+' h'+(m?' '+String(m).padStart(2,'0'):'')};
 const sm=(a,b,x)=>{x=Math.min(1,Math.max(0,(x-a)/(b-a)));return x*x*(3-2*x)};
 const pose=()=>{al=haut(h);document.documentElement.style.setProperty('--n',(1-sm(-.13,.06,al)).toFixed(3))};
 const lit=()=>{cible=+r.value;out.textContent=texte(cible);r.setAttribute('aria-valuetext',texte(cible));msg.textContent=(M.find(x=>cible%24<x[0])||M.at(-1))[1]};
 r.value=Math.min(23.5,Math.round((p[0]+p[1]/60)*2)/2);lit();h=cible;pose();
 const gl=cv.getContext('webgl',{antialias:false,alpha:false,powerPreference:'low-power'});
 let dessine=()=>{};
 if(gl){
  const fs=`precision highp float;uniform vec2 R;uniform float T,A,X;uniform vec2 L,B;
float H(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float V(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(H(i),H(i+vec2(1,0)),f.x),mix(H(i+vec2(0,1)),H(i+vec2(1,1)),f.x),f.y);}
float F(vec2 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*V(p);p=p*2.03+vec2(17.1,9.2);a*=.5;}return s;}
void main(){vec2 u=gl_FragCoord.xy/R;float y=u.y,q=R.x/R.y;vec2 g=vec2(u.x*q,y);
float d=smoothstep(-.10,.22,A),n=1.-smoothstep(-.22,-.02,A),s=exp(-pow((A-.01)/.13,2.));
vec3 c=mix(vec3(.035,.055,.20),vec3(.05,.33,.74),d);vec3 b=mix(vec3(.10,.13,.36),vec3(.55,.79,.98),d);
float k=pow(1.-clamp((y-.22)/.78,0.,1.),1.5);vec3 o=mix(c,b,k);
o=mix(o,mix(vec3(.30,.20,.55),vec3(.99,.55,.32),smoothstep(.95,.35,y)),s*(.30+.62*smoothstep(1.02,.3,y)));
vec2 S=vec2(X*q,B.x+A*B.y);float K=B.y<.1?.6:1.;float e=distance(g,S)/K;
o+=vec3(1.,.86,.62)*(exp(-e*e*900.)*1.2+exp(-e*5.)*.38)*smoothstep(-.12,.06,A);
vec2 m=vec2(L.x*q,L.y);float w=distance(g,m)/K;float D=smoothstep(.032,.0295,w)*(.66+.34*smoothstep(.25,.75,F((g-m)/K*38.+4.)));
vec2 G=floor(g*150.);float z=H(G);vec2 j=fract(g*150.)-.5;
float st=step(.9925,z)*smoothstep(.42,.0,length(j))*(.55+.45*sin(T*1.4+z*900.))*smoothstep(.3,.7,y);
o+=n*(vec3(.85,.92,1.)*st*(1.-smoothstep(.05,.03,w))+vec3(.95,.96,1.)*D+vec3(.45,.55,.95)*exp(-w*7.)*.32);
float t=mod(T,19.);vec2 a=vec2(q*(.22+.5*H(vec2(floor(T/19.),3.))),.97),v=normalize(vec2(1.,-.38));vec2 l=g-a-v*t*.9;float al=dot(l,v);
o+=n*step(t,1.1)*smoothstep(.004,.0,abs(l.x*v.y-l.y*v.x))*smoothstep(-.22,0.,al)*step(al,0.)*(1.-t/1.1);
vec2 P=vec2(g.x*1.15+T*.008,y*3.1);float f=smoothstep(.50,.86,F(P+F(P*1.7)*.55));
vec3 C=mix(vec3(.13,.16,.36),vec3(1.),d);C=mix(C,vec3(1.,.63,.50),s*.8);
o=mix(o,C,f*(.16+.5*smoothstep(.85,.45,y))*mix(.42,1.,d+s*.5));
o+=(H(gl_FragCoord.xy)-.5)/255.;gl_FragColor=vec4(o,1.);}`;
  const sh=(t,s)=>{const x=gl.createShader(t);gl.shaderSource(x,s);gl.compileShader(x);return x},pr=gl.createProgram();
  gl.attachShader(pr,sh(gl.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}'));gl.attachShader(pr,sh(gl.FRAGMENT_SHADER,fs));gl.linkProgram(pr);
  if(gl.getProgramParameter(pr,gl.LINK_STATUS)){
   gl.useProgram(pr);gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.bindAttribLocation(pr,0,'a');gl.vertexAttribPointer(gl.getAttribLocation(pr,'a'),2,gl.FLOAT,false,0,0);
   const U=x=>gl.getUniformLocation(pr,x),uR=U('R'),uT=U('T'),uA=U('A'),uX=U('X'),uL=U('L'),uB=U('B');
   const taille=()=>{const k=Math.min(1,1300/cv.clientWidth)*Math.min(devicePixelRatio,1.5);cv.width=cv.clientWidth*k;cv.height=cv.clientHeight*k;gl.viewport(0,0,cv.width,cv.height)};
   new ResizeObserver(()=>{taille();dessine(performance.now())}).observe(cv);
   dessine=t=>{gl.uniform2f(uR,cv.width,cv.height);gl.uniform1f(uT,calme.matches?5:t/1000+5);gl.uniform1f(uA,al);const tel=cv.clientWidth<761,k=Math.min(1,Math.max(0,((h-midi+24)%24-4)/16));gl.uniform1f(uX,tel?.5+(h-midi)/15:.7+(h-midi)/28);tel?gl.uniform2f(uB,.555,.02):gl.uniform2f(uB,.42,.42);tel?gl.uniform2f(uL,.88-.08*k,.585):gl.uniform2f(uL,.53+.12*k,.84);gl.drawArrays(gl.TRIANGLES,0,3)};
   taille();
  }else cv.remove();
 }else cv.remove();
 let vu=true,actif=0,avant=0;
 const tour=t=>{actif=0;if(t-avant>30||h!==cible){const dt=Math.min(1200,t-avant);avant=t;if(Math.abs(cible-h)>.01){h=calme.matches?cible:h+(cible-h)*(1-Math.exp(-dt/210));pose()}else if(h!==cible){h=cible;pose()}dessine(t)}if(vu&&!document.hidden&&(!calme.matches||h!==cible))lance()};
 const lance=()=>{if(!actif)actif=requestAnimationFrame(tour)};
 new IntersectionObserver(e=>{vu=e[0].isIntersecting;if(vu)lance()}).observe(cv.parentElement);
 document.addEventListener('visibilitychange',lance);r.addEventListener('input',()=>{lit();lance()});lance();
}}

// ---------- Carte du restaurant : l'onglet de la rubrique affichee ----------
{const o=[...document.querySelectorAll('.onglets a')];
if(o.length){const b=o[0].parentElement;let t=0;const suit=()=>{t=0;let a=null;o.forEach(x=>{if(document.querySelector(x.hash).getBoundingClientRect().top<160)a=x});
 if(a&&a.getAttribute('aria-current'))return;o.forEach(x=>x.removeAttribute('aria-current'));if(a){a.setAttribute('aria-current','true');b.scrollTo({left:a.offsetLeft-b.clientWidth/2+a.clientWidth/2})}};
 addEventListener('scroll',()=>{t||(t=requestAnimationFrame(suit))},{passive:true});suit()}}
