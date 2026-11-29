const C="chimba-v5",A=["/","/app.js","/field-workflows.js","/capacitor-bridge.js","/style.css","/manifest.json","/icon.svg","/icon-192.png","/icon-512.png"];
/* Network-first with a short timeout: on a weak signal (common at a pit or drill site) the app opens from the
   cached copy after 3 s instead of hanging. Only the app shell is cached; API calls and data are never cached here. */
const withTimeout=(p,ms)=>new Promise((ok,no)=>{const t=setTimeout(()=>no(new Error("timeout")),ms);p.then(v=>{clearTimeout(t);ok(v)},e=>{clearTimeout(t);no(e)})});
self.addEventListener("install",e=>e.waitUntil(caches.open(C).then(c=>c.addAll(A)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  const r=e.request;
  if(r.method!=="GET")return;
  const u=new URL(r.url);
  if(u.origin!==location.origin)return;
  const nav=r.mode==="navigate",shell=A.includes(u.pathname);
  if(!nav&&!shell)return;
  const key=nav?"/":r;
  e.respondWith((async()=>{
    try{
      const res=await withTimeout(fetch(r),3000);
      if(res.ok){const copy=res.clone();caches.open(C).then(c=>c.put(key,copy))}
      return res;
    }catch(error){
      const hit=await caches.match(key);
      if(hit)return hit;
      throw error;
    }
  })());
});
