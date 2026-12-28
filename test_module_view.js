// 仅核对离线公开投影与汇总，既不执行实验也不访问个体存储。
"use strict";
const fs=require("node:fs"),path=require("node:path"),zlib=require("node:zlib");
const assert=require("node:assert/strict"),vm=require("node:vm");
const root=path.join(__dirname,"runs","模块汇总");
const page=fs.readFileSync(path.join(root,"匿名模块观察台.html"),"utf8");
assert(!page.includes("http://")&&!page.includes("https://")&&!page.includes("fetch("));
const script=page.split("<script>")[1].split("</script>")[0];
new vm.Script(script);
const names=JSON.parse(script.match(/const names=(.+);/)[1]);
function summary(file,stage){
 const rows=fs.readFileSync(path.join(root,file+"汇总.csv"),"utf8").trim().split(/\r?\n/);
 const header=rows.shift().split(",");
 return rows.map(row=>Object.fromEntries(row.split(",").map((v,i)=>[header[i],v])))
            .filter(r=>r["批次"]==="合并"&&(!stage||r["世代"]===stage));
}
function tally(mode){
 const group=mode===1;
 const tag=["localData","socialData","reviewData"][mode];
 const data=Buffer.from(page.split('id="'+tag+'" type="application/octet-stream">')[1].split("</script>")[0],"base64");
 assert.deepEqual(data,fs.readFileSync(path.join(root,["个体","群落","复核"][mode]+"观测.gz")));
 const bytes=zlib.gunzipSync(data);
 const n=bytes.readUInt32LE(0),size=bytes.readUInt32LE(4),labels=names[mode];
 assert.equal(size,[13,360,10][mode]);
 let p=8;
 const stats=labels.map(()=>[0,0,0,0,0,0,0]);
 let tracks=0;
 for(let unit=0;unit<n;unit++){
   for(let gen=0;gen<(group?8:1);gen++){
     for(let lane=0;lane<(group?4:1);lane++){
       for(let a=0;a<(group&&!gen?6:labels.length);a++){
         const life=bytes[p++],orig=bytes[p++],moved=bytes[p++];
         assert(life>=48&&life<=96&&orig<=12&&moved<=12);
         const calls=[0,0];
         for(let t=0;t<life;t++){
           const v=bytes[p++],k=v&15;
           assert(k<=8&&v<=24);
           if(t>=24&&t<48)calls[Number(t>=36)]+=k;
           for(let j=0;j<k;j++){
             const id=bytes[p++];assert(id>=1&&id<=8);
           }
         }
         tracks++;
         if(!group||gen){
           const score=[1,life,orig,moved,...calls,Number(calls[0]+calls[1]>0)];
           score.forEach((v,i)=>stats[a][i]+=v);
         }
       }
     }
   }
 }
 assert.equal(p,bytes.length);assert.equal(tracks,n*size);
 const records=summary(["个体","方法","复核"][mode],["个体","后七代",""][mode]);
 const keys=["个体","存活","原址有效","换址有效","独立调用","换址调用"];
 assert.equal(records.length,labels.length);
 for(const [a,label] of labels.entries()){
   const r=records.find(s=>s["条件"]===label);assert(r);
   assert.deepEqual(stats[a].slice(0,6),keys.map(k=>Number(r[k])));
 }
 console.log(["个体","群落","复核"][mode],n,"独立单位，已复核",tracks,"条观察记录");
}
tally(0);tally(1);tally(2);
