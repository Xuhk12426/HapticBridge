// Read-only metadata probe for an existing authorized local Wwise capture.
// Never connects the game, starts capture, edits banks or produces haptics.
"use strict";
const CAP = 128;
const FIELDS = ["pipelineID", "gameObjectID", "objectGUID"];
function clean(value) {
  if (typeof value === "string") return value.slice(0, 128).replace(/[\u0000-\u001f\u007f]/g, "");
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "boolean") return value;
  return null;
}
function safeId(value) {
  // Wwise game-object identities are uint64. The JSON client cannot preserve
  // arbitrary uint64 numbers, so never manufacture a rounded identity.
  if (typeof value === "number") return Number.isSafeInteger(value) && value >= 0 ? String(value) : null;
  return typeof value === "string" && /^\d{1,20}$/.test(value) &&
      BigInt(value) <= 18446744073709551615n ? BigInt(value).toString() : null;
}
function normalize(result) {
  if (!Array.isArray(result?.voices)) throw new Error("Unrecognized voice response; expected voices array.");
  const rows = result.voices;
  let invalidIdentityCount = 0;
  const voices = [];
  for (const row of rows.slice(0, CAP)) {
    if (!row || typeof row !== "object" || Array.isArray(row)) { invalidIdentityCount++; continue; }
    const pipelineID = safeId(row.pipelineID);
    const gameObjectID = safeId(row.gameObjectID);
    if (pipelineID === null || Number(pipelineID) > 4294967295 || gameObjectID === null ||
        typeof row.objectGUID !== "string" || !/^(?:\{[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i.test(row.objectGUID)) {
      invalidIdentityCount++; continue;
    }
    voices.push({ pipelineID, gameObjectID, objectGUID: row.objectGUID });
  }
  return {
    voiceCount: rows.length, truncated: rows.length > CAP, invalidIdentityCount, voices,
    voiceMetadataAccessible: voices.length > 0, individualLivePcmAccessible: false,
    gameplayVerified: false, automaticIntegrationVerified: false,
    note: "Bounded profiler snapshots only. No per-source PCM, complete lifecycle, semantic category or haptic ownership proven."
  };
}
function sameLocalGame(status, expectedName) {
  // Explicit identity prevents treating an unrelated profiler session as evidence.
  const c = status?.console;
  if (status?.isConnected !== true || !c ||
      !["127.0.0.1", "::1", "localhost"].includes(c.host) ||
      typeof c.appName !== "string" || c.appName !== expectedName) {
    throw new Error("Expected local game is not confirmed connected; no metadata requested.");
  }
  return { appName: clean(c.appName), platform: clean(c.platform), name: clean(c.name) };
}
function cursorTime(reply) {
  if (!Number.isSafeInteger(reply?.time) || reply.time < 0) throw new Error("Invalid capture cursor.");
  return reply.time;
}
async function probe(session, expectedName, wait = ms => new Promise(resolve => setTimeout(resolve, ms))) {
  if (typeof expectedName !== "string" || !expectedName.trim() || expectedName.length > 128)
    throw new Error("Specify the exact approved game application name.");
  const info = await session.call("ak.wwise.core.getInfo", {});
  const target = sameLocalGame(await session.call("ak.wwise.core.remote.getConnectionStatus", {}), expectedName);
  const startTime = cursorTime(await session.call("ak.wwise.core.profiler.getCursorTime", {cursor: "capture"}));
  await wait(300);
  const time = cursorTime(await session.call("ak.wwise.core.profiler.getCursorTime", {cursor: "capture"}));
  if (time <= startTime) throw new Error("Capture cursor not advancing; live voice evidence unavailable.");
  const result = await session.call("ak.wwise.core.profiler.getVoices", { time }, { return: FIELDS });
  // Refuse stale/raced snapshots if the remote is no longer the selected game.
  const endTarget = sameLocalGame(await session.call("ak.wwise.core.remote.getConnectionStatus", {}), expectedName);
  if (JSON.stringify(target) !== JSON.stringify(endTarget))
    throw new Error("Capture target changed while querying.");
  return { authoring: clean(info?.displayName), authoringVersion: clean(info?.version?.displayName),
    authoringConnectionVerified: true, captureCursorAdvancing: true, captureTimeMs: time,
    target, ...normalize(result) };
}
module.exports={normalize,probe};
if (require.main===module) {
  if(process.argv.length!==4||process.argv[2]!=="--authorized-existing-local-capture"){
    console.error("Use only with a user-authorized, already connected, active local Wwise capture; supply exact appName.");process.exit(2);
  }
  (async()=>{
    let session;
    const deadline=setTimeout(()=>{console.error("Local WAAPI probe timed out; no runtime capability established.");process.exit(3);},12000);
    try {
      const waapi=require("waapi-client");
      session=await waapi.connect("ws://127.0.0.1:8080/waapi");
      console.log(JSON.stringify(await probe(session,process.argv[3]),null,2));
    }catch(e){console.error("Local voice metadata unavailable; no runtime support asserted: "+String(e?.message||e).slice(0,240));process.exitCode=4;}
    finally{
      if(session&&typeof session.disconnect==="function"){try{await session.disconnect();}catch{}}
      clearTimeout(deadline);
    }
  })();
}
