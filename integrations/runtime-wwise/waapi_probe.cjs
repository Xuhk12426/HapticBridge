// Read-only metadata probe for an already user-authorized Wwise authoring
// application connected to a communication-enabled local running game. This
// never creates a remote connection, starts capture, changes banks, or
// produces haptic packets. No authoring application is bundled.
"use strict";
const CAP = 128;
function clean(value) {
  if (typeof value === "string") return value.slice(0, 128).replace(/[\u0000-\u001f\u007f]/g, "");
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "boolean") return value;
  return null;
}
function normalize(result) {
  const rows = Array.isArray(result?.return) ? result.return : Array.isArray(result?.voices) ? result.voices : null;
  if (!rows) throw new Error("Unrecognized voice response; do not infer runtime support.");
  return {
    voiceCount: rows.length, truncated: rows.length > CAP,
    voices: rows.slice(0, CAP).filter(row => row && typeof row === "object").map(row => {
      const out = {};
      for (const key of ["pipelineID", "gameObjectID", "objectGUID", "objectName", "gameObjectName", "playingID", "volume", "baseVolume", "envelope", "isVirtual", "isStarted", "soundID"]) {
        if (Object.hasOwn(row, key)) out[key] = clean(row[key]);
      }
      return out;
    }),
    individualLivePcmAccessible: false, gameplayVerified: false,
    automaticIntegrationVerified: false, authoringConnectionVerified: true,
    note: "Voice metadata only. Capture time belongs to the existing authoring profiler; no per-source PCM, independent lifecycle, semantic category or haptic ownership proven."
  };
}
async function probe(session) {
  const info = await session.call("ak.wwise.core.getInfo", {});
  const result = await session.call("ak.wwise.core.profiler.getVoices", { time: "capture" },
      { return: ["pipelineID", "gameObjectID", "objectGUID"] });
  return { authoring: clean(info?.displayName), version: clean(info?.version?.displayName), ...normalize(result) };
}
module.exports={normalize,probe};
if (require.main===module) {
  if(process.argv.length!==3||process.argv[2]!=="--authorized-existing-local-capture"){
    console.error("Use only with a user-authorized, already connected, active Wwise capture.");process.exit(2);
  }
  (async()=>{
    let session;
    const deadline=setTimeout(()=>{console.error("Local WAAPI probe timed out; no runtime capability established.");process.exit(3);},12000);
    try {
      const waapi=require("waapi-client");
      session=await waapi.connect("ws://127.0.0.1:8080/waapi");
      console.log(JSON.stringify(await probe(session),null,2));
    }catch(e){console.error("Local voice metadata unavailable; no runtime support asserted: "+String(e?.message||e).slice(0,240));process.exitCode=4;}
    finally{
      if(session&&typeof session.disconnect==="function"){try{await session.disconnect();}catch{}}
      clearTimeout(deadline);
    }
  })();
}
