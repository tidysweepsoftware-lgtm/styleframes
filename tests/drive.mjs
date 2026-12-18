// Runs JavaScript in the test window (started by run_test_window.py) and can take a picture of the page.
//   node tests/drive.mjs <picture.png or -> "<js>" ["<js>" ...]     each js may use await and return a value
//   node tests/drive.mjs - "await call('get_scripts','https://...'); return S.said.scripts"
import fs from 'node:fs';
const t=(await (await fetch('http://127.0.0.1:9333/json')).json()).find(x=>x.type==='page'); const ws=new WebSocket(t.webSocketDebuggerUrl); await new Promise(r=>ws.onopen=r);
let n=0; const wait={}; const ev=[]; ws.onmessage=m=>{const d=JSON.parse(m.data); if(d.id) wait[d.id](d); else if(d.method==='Runtime.exceptionThrown') ev.push(d.params.exceptionDetails.exception?.description||d.params.exceptionDetails.text)};
const c=(method,params={})=>new Promise(r=>{wait[++n]=r; ws.send(JSON.stringify({id:n,method,params}))}); await c('Runtime.enable');
const [shot,...js]=process.argv.slice(2);
for(const j of js){const r=await c('Runtime.evaluate',{expression:`(async()=>{${j}})()`,awaitPromise:true,returnByValue:true,userGesture:true}); console.log(r.result.exceptionDetails?'JS ERROR '+(r.result.exceptionDetails.exception?.description):JSON.stringify(r.result.result.value));}
if(shot!=='-'){const r=await c('Page.captureScreenshot',{format:'png'}); fs.writeFileSync(shot,Buffer.from(r.result.data,'base64'));}
if(ev.length) console.log('PAGE ERRORS',ev); ws.close();
