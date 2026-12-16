import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {spawnSync} from "node:child_process";
const [, , wasmPath, nativePath] = process.argv;
if(!wasmPath||!nativePath)throw new Error("usage: node test-parity.mjs WASM NATIVE_PILOT_SESSION");
const {instance}=await WebAssembly.instantiate(readFileSync(wasmPath),{});
const w=instance.exports;
assert.equal(w.ogib_abi(),1);
const domains=["abstract","causal","memory","engineering"];
const statuses=[null,"running","passed","failed","exhausted"];
const errors=[null,"invalid_action","terminal","budget"];
function read(i){return w.ogib_read(i)>>>0}
function snapshot(id){
 const p=[5,6,7,8,9].map(read);let observation=null;
 switch(read(3)){
 case 0:break;
 case 1:observation={kind:"abstract",examples:[[p[0],p[1]],[p[2],p[3]]],target:p[4]};break;
 case 2:observation={kind:"causal",target:p[0]};break;
 case 3:observation={kind:"memory",index:p[0],target_key:p[1],event:p[2]?[p[3],p[4]]:null};break;
 case 4:observation={kind:"engineering",demand:p[0],max_capacity:p[1]};break;
 case 5:observation={kind:"value",value:p[0]};break;
 case 6:observation={kind:"terminal"};break;
 default:throw new Error("unknown observation");
 }
 return {protocol:1,id,status:statuses[read(1)],used:read(2),observation,error:errors[read(4)]};
}
const cases=[
 [0,42n,1,["submit 30"]],[0,0n,1,["submit 0"]],
 [0,18446744073709551615n,1,["submit 21"]],
 [1,42n,3,["probe 0","probe 1","submit 30"]],
 [1,42n,2,["probe 0","probe 1"]],
 [1,0n,1,["probe 4294967295"]],
 [1,0n,0,[]],
 [2,42n,5,["advance","advance","advance","advance","submit 0"]],
 [2,0n,1,["advance"]],
 [2,0n,1,["submit 5"]],
 [3,42n,2,["probe 6","submit 6"]],
 [3,42n,1,["submit 5"]],
 [3,42n,1,["submit 16"]],
 [3,42n,1,["advance"]],
 [0,0n,1,["observe","submit 77"]]
];
for(const [d,seed,budget,commands] of cases){
 const stdin=commands.map((c,i)=>(i+1)+" "+c+"\n").join("");
 const native=spawnSync(nativePath,["1",domains[d],String(seed),String(budget)],{input:stdin,encoding:"utf8",timeout:5000,maxBuffer:65536});
 assert.equal(native.status,0,native.stderr||String(native.error));
 const expected=native.stdout.trim().split("\n").map(s=>JSON.parse(s));
 assert.equal(expected.length,commands.length+1);
 assert.equal(w.ogib_start(d,Number(seed&0xffffffffn),Number(seed>>32n),budget),1);
 const actual=[snapshot(0)];
 for(const [i,c] of commands.entries()){
  const [op,n]=c.split(" ");const kind=["observe","probe","advance","submit"].indexOf(op);
  assert.equal(w.ogib_act(kind,n===undefined?0:Number(n)),1);
  actual.push(snapshot(i+1));
 }
 assert.deepEqual(actual,expected,domains[d]+" seed "+seed+" budget "+budget);
 assert.notEqual(actual.at(-1).status,"running");
 const before=snapshot(0);
 assert.equal(w.ogib_start(4,0,0,1),0);
 assert.equal(w.ogib_start(0,0,0,257),0);
 assert.equal(w.ogib_act(2,1),0);
 assert.deepEqual(snapshot(0),before);
 assert.equal(w.ogib_act(3,0),1);
 assert.equal(read(2),before.used);assert.equal(read(1),statuses.indexOf(before.status));
}
console.log("Native/WASM parity: "+cases.length+" cases passed");
