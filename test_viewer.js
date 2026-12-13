// 对实际导出的公开报告逐段复核，无需运行实验体或访问密封存储。
"use strict";
const fs=require("node:fs"), path=require("node:path"), zlib=require("node:zlib");
const assert=require("node:assert/strict");
const {ingest,decode,tracks,stats,memoryStats,memoryPanel,memoryCompare}=require("./viewer.js");
const series=Number(process.argv[2]||1);
assert(Number.isSafeInteger(series)&&series>0);
const memory=process.argv.includes("--memory");
const dir=path.join(__dirname,"runs",(memory?"经验-":"")+String(series));
const html=fs.readFileSync(path.join(dir,"观测报告.html"),"utf8");
const payload=html.match(/const archive="([A-Za-z0-9+/=]+)"/);
assert(payload);
const [size,parts]=JSON.parse(zlib.gunzipSync(Buffer.from(payload[1],"base64")));
const log=fs.readFileSync(path.join(dir,"外部事件.jsonl"));
assert.equal(log.length,size);
assert.deepEqual(parts,log.toString("utf8").trim().split("\n").map(line=>JSON.parse(line)));
ingest(parts);
let ticks=0,events=0;
for(const tr of tracks.values()){
  const frames=decode(tr);
  assert.equal(frames.length,tr.end+1);
  assert.deepEqual(frames.at(-1).life,tr.final[1]);
  assert.equal(stats(tr).complete,true);
  if(memory){
    assert(tr.memory);
    const info=memoryStats(tr);
    assert(info.complete);
    assert.equal(info.paused,tr.reset?tr.n*(tr.experience?3:2):0);
    assert.equal(info.group,tr.events.length);
  }
  for(let t=1;t<=tr.end;t++) {
    assert.equal(frames[t].tick,t);
    assert(frames[t].fuel<frames[t-1].fuel);
    assert(frames[t].pool<=frames[t-1].pool);
    for(let id=0;id<tr.n;id++)if(!frames[t-1].life[id])assert.equal(frames[t].life[id],0);
    if(tr.reset)assert.equal(frames[t].generation,1+Math.min(tr.experience?3:2,Math.floor((t-1)/tr.span)));
  }
  ticks+=tr.end;events+=tr.events.length;
  tr.frames=tr.events=null;
}
if(memory){
  const sample=[...tracks.values()].find(t=>t.a===1);
  decode(sample);
  for(const show of [memoryPanel,memoryCompare]){
    const output=show(sample);
    assert(output.includes("自选旧页"));
    assert(!/NaN|undefined|Infinity/.test(output));
  }
}
console.log("已核验",tracks.size,"条轨迹，",ticks,"个世界周期，",events,"个时间片");
