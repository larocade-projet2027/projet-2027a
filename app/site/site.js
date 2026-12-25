{const a=document.getElementById('du'),d=document.getElementById('au');
const f=x=>x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');
const plus=(s,n)=>{const[y,m,j]=s.split('-').map(Number);return f(new Date(y,m-1,j+n))};
if(a&&d){const t=f(new Date());a.min=t;if(!a.value)a.value=t;const ok=()=>{if(!a.value)return;d.min=plus(a.value,1);if(!d.value||d.value<=a.value)d.value=d.min};a.addEventListener('change',ok);ok()}}
