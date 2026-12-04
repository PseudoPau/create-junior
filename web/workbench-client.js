// The local app talks to its API. The public app keeps its own state in this browser
// and sends bounded actions to the same domain code through the stateless demo API.
export const publicDemo = document.documentElement.dataset.publicDemo === 'true';
let queued = [], scheduled = false, chain = Promise.resolve(), database;
const readCache = new Map();

async function openDatabase() {
  if(!database)database=new Promise((resolve,reject)=>{
    const request=indexedDB.open('junior-public-demo',1);
    request.onupgradeneeded=()=>request.result.createObjectStore('workspace');
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(new Error('浏览器未允许保存项目，请允许此站点使用本地存储后重试。'));
  });
  return database;
}
async function savedSnapshot(value) {
  const db=await openDatabase();
  return new Promise((resolve,reject)=>{
    const transaction=db.transaction('workspace',value===undefined?'readonly':'readwrite');
    const store=transaction.objectStore('workspace');
    const request=value===undefined?store.get('snapshot'):store.put(value,'snapshot');
    transaction.oncomplete=()=>resolve(value===undefined?(request.result||{}):value);
    transaction.onerror=()=>reject(new Error('项目保存失败，请下载当前模型并检查浏览器存储空间。'));
    transaction.onabort=()=>reject(new Error('项目保存中断，请重试。'));
  });
}
function responseFor(result) {
  const bytes=result.binary?Uint8Array.from(atob(result.binary),c=>c.charCodeAt(0)):JSON.stringify(result.data);
  return new Response(bytes,{status:result.status,headers:{'Content-Type':result.media||'application/json'}});
}
async function flush(batch) {
  const run=async()=>{
    try {
      const snapshot=await savedSnapshot();
      const actions=batch.map(item=>item.action);
      const serialized=JSON.stringify({snapshot,actions});
      if(new TextEncoder().encode(serialized).length>3*1024*1024)throw new Error('在线项目资料较多，请导出模型后在本地继续。');
      let body=serialized,headers={'Content-Type':'application/json'};
      if(typeof CompressionStream!=='undefined'){
        body=await new Response(new Blob([serialized]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer();
        headers['Content-Encoding']='gzip';
      }
      const response=await fetch('/api/demo',{method:'POST',headers,body});
      const result=await response.json();
      if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:'在线体验暂时未能完成，请重试。');
      if(result.snapshot!==undefined){await savedSnapshot(result.snapshot);readCache.clear();}
      for(let i=0;i<batch.length;i++){
        const item=batch[i],resultItem=result.responses[i];
        if(!resultItem)throw new Error('在线体验返回了不完整的结果。');
        if(item.action.method==='GET'&&resultItem.status===200&&!resultItem.binary)readCache.set(item.action.path,resultItem);
        item.resolve(responseFor(resultItem));
      }
    }catch(error){for(const item of batch)item.reject(error);}
  };
  // Serialize changes across both tabs and workspaces to prevent a late write
  // replacing a newer browser snapshot. The lock never leaves this browser.
  if(navigator.locks)await navigator.locks.request('junior-public-snapshot',run);
  else await run();
}

export function workbenchFetch(url, options={}) {
  if(!publicDemo)return fetch(url,options);
  const target=new URL(url,location.origin);
  if(target.origin!==location.origin||!target.pathname.startsWith('/api/workbench/'))return fetch(url,options);
  const path=target.pathname.slice('/api/workbench'.length)+target.search;
  const method=(options.method||'GET').toUpperCase();
  const cached=method==='GET'?readCache.get(path):null;
  if(cached)return Promise.resolve(responseFor(cached));
  let body;
  try { body=options.body?JSON.parse(options.body):undefined; }
  catch { return Promise.reject(new Error('公开案例支持模型 JSON；自己的图片和 PDF 可在本地版中使用。')); }
  return new Promise((resolve,reject)=>{
    queued.push({action:{path,method,...(body!==undefined?{body}:{})},resolve,reject});
    if(!scheduled){scheduled=true;queueMicrotask(()=>{
      scheduled=false;const batch=queued;queued=[];
      for(let i=0;i<batch.length;i+=12){const group=batch.slice(i,i+12);chain=chain.then(()=>flush(group),()=>flush(group));}
    });}
  });
}

if(publicDemo){
  window.addEventListener('storage',()=>readCache.clear());
  window.addEventListener('focus',()=>readCache.clear());
  document.addEventListener('click',async event=>{
    const link=event.target.closest('a[href]');if(!link)return;
    const url=new URL(link.href,location.origin);
    if(url.origin!==location.origin||!/^\/api\/workbench\/projects\/[^/]+\/exports\/\d+\/(download|pdf)$/.test(url.pathname))return;
    event.preventDefault();
    const label=link.textContent;link.setAttribute('aria-busy','true');
    try{
      const response=await workbenchFetch(url.href);if(!response.ok)throw new Error((await response.json()).detail||'下载失败，请重试。');
      const blob=await response.blob(),objectURL=URL.createObjectURL(blob),download=document.createElement('a');
      download.href=objectURL;download.download='junior-'+url.pathname.split('/')[4]+'-v'+url.pathname.split('/')[6]+(url.pathname.endsWith('/pdf')?'.pdf':'.zip');download.click();setTimeout(()=>URL.revokeObjectURL(objectURL),10000);
    }catch(error){link.textContent=error.message;setTimeout(()=>link.textContent=label,4000);}
    finally{link.removeAttribute('aria-busy');}
  });
}
