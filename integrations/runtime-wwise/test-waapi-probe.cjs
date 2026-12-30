"use strict";
const assert=require("node:assert/strict");
const {normalize,probe}=require("./waapi_probe.cjs");
(async()=>{
  let rows=Array.from({length:130},(_,i)=>({pipelineID:i,gameObjectID:"obj",objectGUID:"g",objectName:"a\n"+"x".repeat(300),rawAudio:[1],isVirtual:!!(i%2)}));
  const normalized=normalize({return:rows});
  assert.equal(normalized.voices.length,128);assert.equal(normalized.truncated,true);
  assert.equal(normalized.voices[0].objectName.length,127);assert.equal(normalized.voices[0].rawAudio,undefined);
  assert.equal(normalized.individualLivePcmAccessible,false);assert.equal(normalized.automaticIntegrationVerified,false);
  assert.throws(()=>normalize({unexpected:rows}));assert.equal(normalize({return:[]}).voiceCount,0);
  const calls=[];
  const result=await probe({async call(name,args,options){calls.push([name,args,options]);return name.endsWith("getInfo")?{displayName:"Wwise",version:{displayName:"fixture"}}:{return:rows.slice(0,2)};}});
  assert.deepEqual(calls.map(c=>c[0]),["ak.wwise.core.getInfo","ak.wwise.core.profiler.getVoices"]);
  assert.equal(result.voices.length,2);assert.equal(result.gameplayVerified,false);
  await assert.rejects(()=>probe({async call(){throw new Error("not connected");}}));
  console.log("PASS metadata probe bounded response, no fabricated PCM/support, read-only call allowlist, disconnected failure");
})();
