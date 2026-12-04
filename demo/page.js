const live=document.querySelector('meta[name="junior-app-url"]').content;
const intro=document.getElementById('intro'),experience=document.getElementById('experience'),host=document.getElementById('frame-host');
function openCase(sample){
  const url=new URL(sample==='studio-chair'?'/editor?sample=studio-chair':'/?sample=cafe-chair',live);
  const frame=document.createElement('iframe');frame.title='Junior · 可编辑木作工作台';frame.src=url.href;frame.allow='clipboard-write';
  host.replaceChildren(frame);document.getElementById('standalone').href=url.href;intro.hidden=true;experience.hidden=false;
  history.replaceState({},'','#'+sample);
}
document.querySelectorAll('[data-try]').forEach(button=>button.addEventListener('click',()=>openCase(button.dataset.try)));
document.getElementById('back').addEventListener('click',()=>{host.replaceChildren();experience.hidden=true;intro.hidden=false;history.replaceState({},'',location.pathname);});
if(['#cafe-chair','#studio-chair'].includes(location.hash))openCase(location.hash.slice(1));
