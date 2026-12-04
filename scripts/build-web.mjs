import {build} from 'esbuild';
import {readFile,writeFile,mkdir,readdir,copyFile,rm} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const source=path.join(root,'web'),out=path.join(root,'public');
await rm(out,{recursive:true,force:true});
await mkdir(path.join(out,'static'),{recursive:true});
const entries=['studio.js','editor.js','studio.css','editor.css','header.css','settings-panel.css'];
const result=await build({
  absWorkingDir:root,entryPoints:entries.map(name=>path.join(source,name)),
  outdir:path.join(out,'static'),bundle:true,splitting:true,format:'esm',platform:'browser',
  target:['es2022'],minify:true,entryNames:'[name]-[hash]',chunkNames:'shared-[hash]',
  metafile:true,legalComments:'eof',
  alias:{'three/addons':path.join(source,'vendor/three/addons'),'three':path.join(source,'vendor/three/three.module.js')},
  plugins:[{name:'local-assets',setup(build){
    build.onResolve({filter:/^\.\/[^?]+\.js\?/},args=>({path:path.resolve(args.resolveDir,args.path.split('?')[0])}));
    build.onLoad({filter:/\/studio\.js$/},async args=>({contents:(await readFile(args.path,'utf8')).replaceAll('/static/modulor-sketch-v2.png','/static/modulor-sketch-v2.webp'),loader:'js'}));
  }}],
});
const mapping=new Map();
for(const [file,meta]of Object.entries(result.metafile.outputs))if(meta.entryPoint)mapping.set(path.basename(meta.entryPoint),'/static/'+path.basename(file));
for(const name of ['index.html','editor.html']){
  let html=await readFile(path.join(source,name),'utf8');
  html=html.replace('<html ','<html data-public-demo="true" ')
    .replace(/<script type="importmap">[\s\S]*?<\/script>/g,'');
  for(const [entry,url]of mapping)html=html.replaceAll(new RegExp('/static/'+entry.replaceAll('.','\\.')+'(?:\\?[^"\\s]*)?','g'),url);
  await writeFile(path.join(out,name),html);
}
execFileSync(process.env.JUNIOR_PYTHON||path.join(root,'.venv/bin/python'),[path.join(root,'scripts/optimize_assets.py'),out],{stdio:'inherit'});
await copyFile(path.join(source,'vendor/three/LICENSE'),path.join(out,'static/THREE-LICENSE.txt'));
await writeFile(path.join(out,'build-manifest.json'),JSON.stringify({entries:Object.fromEntries(mapping)},null,2));
const js=Object.entries(result.metafile.outputs).filter(([name])=>name.endsWith('.js'));
console.log('Web bundle: '+js.reduce((sum,[,meta])=>sum+meta.bytes,0)+' bytes across '+js.length+' JavaScript files');
