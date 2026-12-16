// DOM contract test with real WASM, not a browser E2E test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const [, , htmlPath, wasmPath] = process.argv;
const html = readFileSync(htmlPath, "utf8");
const bytes = readFileSync(wasmPath);
class Element {
  constructor() { this.value=""; this.textContent=""; this.disabled=false; this.children=[]; this.handlers={}; }
  addEventListener(name, fn) { this.handlers[name]=fn; }
  click() { if (!this.disabled) this.handlers.click?.(); }
  append(el) { this.children.push(el); }
  replaceChildren() { this.children=[]; }
  scrollIntoView() {}
}
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
const elements = Object.fromEntries(ids.map(id=>[id,new Element()]));
const $ = id=>{assert.ok(elements[id],id);return elements[id];};
for(const id of ["domain","seed","budget","value"]) $(id).value={domain:"0",seed:"42",budget:"8",value:"0"}[id];
globalThis.document={getElementById:$,createElement:()=>new Element()};
globalThis.fetch=async url=>{assert.equal(url,"./ogib_web.wasm");return {ok:true,arrayBuffer:async()=>bytes};};
const code=html.split('<script type="module">')[1].split("</script>")[0];
await import("data:text/javascript;base64,"+Buffer.from(code).toString("base64"));
function start(d,b,seed="42") {
 $("domain").value=String(d);$("domain").handlers.change();
 $("budget").value=String(b);$("seed").value=seed;$("start").click();
}
function submit(n){$("value").value=String(n);$("submit").click();}
function probe(n){$("probe-value").value=String(n);$("probe").click();}
for(const [d,min] of [[0,1],[1,3],[2,5],[3,1]]){
 start(d,min-1);assert.equal($("minimum").textContent,String(min));
 assert.match($("feedback").textContent,/最低/);
 start(d,min);assert.equal($("status").textContent,"進行中");assert.equal($("remaining").textContent,min);
}
start(2,5);
assert.equal($("submit").disabled,true);
for(let i=0;i<4;i++){assert.equal($("advance").disabled,false);$("advance").click();}
assert.equal($("advance").disabled,true);assert.equal($("submit").disabled,false);
submit(0);assert.equal($("status").textContent,"成功");
// Owner's reported seed and trace: input 5 is not the answer 30.
start(1,8);
const goal=$("goal").textContent;
assert.match(goal,/入力値： 5 → 出力は？/);
assert.match($("answer-label").textContent,/出力値/);
assert.equal($("value").value,"");assert.equal($("probe-value").value,"");
assert.equal($("submit").disabled,true);
submit(30);assert.equal($("used").textContent,0);
probe(17);assert.match($("feedback").textContent,/0〜16/);assert.equal($("used").textContent,0);
probe(5);assert.match($("feedback").textContent,/実験できません/);assert.equal($("used").textContent,0);
assert.equal($("goal").textContent,goal);
probe(1);assert.equal($("observation").textContent,"実験結果： 6");assert.equal($("submit").disabled,true);
probe(1);assert.match($("feedback").textContent,/実験済み/);assert.equal($("used").textContent,1);
probe(7);assert.equal($("observation").textContent,"実験結果： 42");assert.equal($("submit").disabled,false);
probe(3);assert.equal($("observation").textContent,"実験結果： 18");
probe(2);assert.equal($("observation").textContent,"実験結果： 12");
assert.equal($("value").value,"30"); // Earlier attempted submit input is independent of probe input.
submit(5);assert.equal($("status").textContent,"失敗");assert.match($("feedback").textContent,/出力値/);
start(1,3);
assert.equal($("value").value,"");assert.equal($("probe-value").value,"");
assert.equal($("submit").disabled,true);
probe(0);assert.equal($("submit").disabled,true);assert.equal($("observation").textContent,"実験結果： 0");
probe(1);assert.equal($("goal").textContent,goal);assert.equal($("remaining").textContent,1);
assert.equal($("probe").disabled,true);assert.equal($("probe-value").disabled,true);
probe(2);assert.equal($("remaining").textContent,1);
start(2,4);assert.equal($("mission").textContent,"D2 · 未知の機械");assert.equal($("remaining").textContent,1);
assert.equal($("goal").textContent,goal);assert.equal($("submit").disabled,false);
submit(30);assert.equal($("status").textContent,"成功");
start(3,2);const engineeringGoal=$("goal").textContent;
probe(6);assert.equal($("goal").textContent,engineeringGoal);assert.equal($("value").value,"");
submit(6);assert.equal($("status").textContent,"成功");
// Run observable constructive strategies at each admitted minimum across
// a deterministic seed sample, including the complete u64 boundary.
const seeds=[...Array.from({length:256},(_,i)=>String(i)),"4294967296","18446744073709551615"];
for(const seed of seeds){
 start(0,1,seed);
 assert.match($("description").textContent,/一定の整数/);
 let nums=$("observation").textContent.match(/\d+/g).map(Number);
 submit((nums[3]-nums[1])*nums[4]+nums[1]);assert.equal($("status").textContent,"成功");
 start(1,3,seed);
 const target=Number($("goal").textContent.match(/\d+/)[0]);
 probe(target);assert.equal($("used").textContent,0);
 probe(0);const b=Number($("observation").textContent.match(/\d+/)[0]);
 assert.equal($("submit").disabled,true);
 probe(1);const y=Number($("observation").textContent.match(/\d+/)[0]);
 assert.equal($("probe").disabled,true);
 submit(b+(y-b)*target);assert.equal($("status").textContent,"成功");
 start(2,5,seed);
 let latest;
 const key=$("goal").textContent.match(/\d+/)[0];
 for(let i=0;i<4;i++){
   const obs=$("observation").textContent.match(/キー (\d+) → (\d+)/);
   if(obs&&obs[1]===key)latest=Number(obs[2]);
   $("advance").click();
 }
 assert.notEqual(latest,undefined);submit(latest);assert.equal($("status").textContent,"成功");
 start(3,1,seed);
 const demand=Number($("goal").textContent.match(/\d+/)[0]);
 submit(demand+1);assert.equal($("status").textContent,"成功");
}
console.log("Public practice UI/real WASM: "+(seeds.length*4)+" constructive successes plus boundary checks");
