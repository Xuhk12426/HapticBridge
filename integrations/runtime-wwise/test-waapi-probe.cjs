"use strict";
const assert=require("node:assert/strict");
const {normalize,probe}=require("./waapi_probe.cjs");
const GUID="{fd80361d-f30a-4608-aa36-2aabc43199e0}";
const row = i => ({pipelineID:i,gameObjectID:"18446744073709551615",objectGUID:GUID,rawAudio:[1]});
(async()=>{
  const rows=Array.from({length:130},(_,i)=>row(i));
  const normalized=normalize({voices:rows});
  assert.equal(normalized.voices.length,128);assert.equal(normalized.truncated,true);
  assert.deepEqual(normalized.voices[0],{pipelineID:"0",gameObjectID:"18446744073709551615",objectGUID:GUID});
  assert.equal(normalized.individualLivePcmAccessible,false);
  assert.equal(normalize({voices:[]}).voiceMetadataAccessible,false);
  assert.throws(()=>normalize({return:rows}));
  const invalid=normalize({voices:[null,{...row(1),gameObjectID:9007199254740992},{...row(2),pipelineID:-1},{...row(3),objectGUID:"noise"},{...row(4),gameObjectID:"18446744073709551616"}]});
  assert.equal(invalid.invalidIdentityCount,5);assert.equal(invalid.voiceMetadataAccessible,false);
  function fake({state=[true,true],name="Fixture",host="127.0.0.1",times=[0,10],voiceResponse={voices:rows}}={}) {
    let n=0,t=0;
    return {calls:[],async call(...args){
      this.calls.push(args);
      switch(args[0]){
        case "ak.wwise.core.getInfo": return {displayName:"Fixture authoring",version:{displayName:"2025"}};
        case "ak.wwise.core.remote.getConnectionStatus": return {isConnected:state[n++],console:{appName:name,host,platform:"Linux"}};
        case "ak.wwise.core.profiler.getCursorTime": return {time:times[t++]};
        case "ak.wwise.core.profiler.getVoices": return voiceResponse;
        default: throw Error("unexpected call");
      }
    }};
  }
  const mock=fake();const result=await probe(mock,"Fixture",async()=>{});
  assert.deepEqual(mock.calls.map(c=>c[0]),["ak.wwise.core.getInfo","ak.wwise.core.remote.getConnectionStatus",
    "ak.wwise.core.profiler.getCursorTime","ak.wwise.core.profiler.getCursorTime","ak.wwise.core.profiler.getVoices",
    "ak.wwise.core.remote.getConnectionStatus"]);
  assert.deepEqual(mock.calls[4].slice(1),[{time:10},{return:["pipelineID","gameObjectID","objectGUID"]}]);
  assert.equal(result.captureCursorAdvancing,true);assert.equal(result.gameplayVerified,false);
  for(const options of [{state:[false]},{name:"Wrong"},{host:"remote"},{times:[10,10]},
    {times:[10,1]},{state:[true,false]},{voiceResponse:{return:rows}}]){
    await assert.rejects(()=>probe(fake(options),"Fixture",async()=>{}));
  }
  await assert.rejects(()=>probe({async call(){throw Error("not connected");}},"Fixture"));
  console.log("PASS strict WAAPI metadata, bounded response, safe uint64 identity, selected local game, advancing cursor, disconnect and malformed responses.");
})();
