// Optional jsdom smoke: npm install --no-save --package-lock=false jsdom@26
// Run against the loopback-only fixture server. Real React and FastAPI; map and connector mocked.
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
const require=createRequire(import.meta.url);
const { JSDOM }=require('jsdom');
const esbuild=require('esbuild');
const root=fileURLToPath(new URL('../',import.meta.url));
const origin=`http://127.0.0.1:${process.env.TRANSGIS_SMOKE_PORT || '18100'}/`;
const result=await esbuild.build({
  stdin:{contents:`import React from 'react'; import {createRoot} from 'react-dom/client'; import App from './src/App'; createRoot(document.getElementById('root')).render(<App/>);`,resolveDir:root,loader:'tsx'},
  bundle:true,write:false,format:'iife',jsx:'automatic',platform:'browser',
  define:{'import.meta.env.VITE_API_BASE_URL':JSON.stringify(''),'process.env.NODE_ENV':JSON.stringify('production')},
  plugins:[{name:'mock-map',setup(build){
    build.onResolve({filter:/^\.\/components\/MapView$/},()=>({path:'mock-map',namespace:'test'}));
    build.onLoad({filter:/.*/,namespace:'test'},()=>({contents:'export default function MapView(){return null}',loader:'js'}));
  }}],
});
const dom=new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>',{
  url:origin,runScripts:'outside-only',pretendToBeVisual:true,
});
const w=dom.window;
const posts=[];
w.fetch=async (input,init)=>{
  const url=new URL(input,w.location.href);
  assert.equal(url.origin,w.location.origin,'No external requests from DOM smoke');
  if(url.pathname==='/api/chat' && init.method==='POST') posts.push({body:JSON.parse(init.body),auth:!!init.headers.Authorization});
  return fetch(url,init);
};
w.matchMedia=()=>({matches:false,addListener(){},removeListener(){}});
w.HTMLElement.prototype.scrollIntoView=function(){};
w.eval(result.outputFiles[0].text);
const wait=async f=>{
  const deadline=Date.now()+5000;
  while(Date.now()<deadline){const result=f();if(result)return result;await new Promise(r=>setTimeout(r,25));}
  throw new Error('DOM wait failed: '+w.document.body.textContent);
};
const click=el=>{el.click()};
const textButton=text=>Array.from(w.document.querySelectorAll('button')).find(b=>b.textContent.includes(text));
const nativeSet=(el,value)=>Object.getOwnPropertyDescriptor(el.tagName==='SELECT'?w.HTMLSelectElement.prototype:w.HTMLInputElement.prototype,'value').set.call(el,value);
try {
  click(await wait(()=>w.document.querySelector('[aria-label="Open Ask TransGIS"]')));
  let select=await wait(()=>w.document.querySelector('.provider-controls select'));assert.equal(select.value,'legacy');
  nativeSet(select,'snowflake_snapshot');select.dispatchEvent(new w.Event('change',{bubbles:true}));
  const token=await wait(()=>w.document.querySelector('input[type=password]'));
  const prompt=await wait(()=>textButton('Named Gainesville block'));
  assert.equal(prompt.disabled,true);
  nativeSet(token,'local-fixture-token-DO-NOT-USE-IN-PRODUCTION');token.dispatchEvent(new w.Event('input',{bubbles:true}));
  await wait(()=>!textButton('Named Gainesville block').disabled);
  click(textButton('Named Gainesville block'));
  const view=await wait(()=>textButton('View answer & sources'));
  click(view);
  let evidence=await wait(()=>w.document.querySelector('[aria-label="Snowflake snapshot evidence"]'));
  assert.ok(evidence.textContent.includes('16,070'));
  assert.ok(evidence.textContent.includes('gainesville:1000'));
  assert.ok(evidence.textContent.includes('e386b69be5a68d3be110'));
  assert.ok(evidence.textContent.includes('a'.repeat(64)));
  assert.equal(evidence.querySelector('a').href,'https://data.cityofgainesville.org/resource/v2qq-gus2.json');
  assert.equal(posts[0].body.provider,'snowflake_snapshot');assert.ok(posts[0].auth);
  assert.ok(!posts[0].body.location&&!posts[0].body.selected_intersection_id);
  click(await wait(()=>w.document.querySelector('[aria-label="Open Ask TransGIS"]')));
  select=await wait(()=>w.document.querySelector('.provider-controls select'));
  nativeSet(select,'legacy');select.dispatchEvent(new w.Event('change',{bubbles:true}));
  click(await wait(()=>textButton('Daily traffic volume')));
  await wait(()=>w.document.body.textContent.includes('Legacy provider fixture'));
  assert.equal(posts[1].body.provider,'legacy');assert.equal(posts[1].auth,false);
  assert.equal(w.document.querySelector('input[type=password]'),null);
  console.log('PASS: React DOM smoke + real FastAPI HTTP route; map/SQL/model/search mocked, snapshot evidence rendered, no map ID/token leakage, legacy switch successful.');
} finally { w.close(); }
