import test from "node:test";
import assert from "node:assert/strict";
import {watchExtractions} from "../services/extraction-watch.ts";

const pending={id:"p1",me:"a",version:3,jobs:[{id:"j",source:"source.extract",status:"Queued"}]};
const complete={...pending,jobs:[{...pending.jobs[0],status:"Complete"}]};
test("watch waits for extraction completion and stops on idle projects",async()=>{
  let count=0;
  const updates=[];
  const load=async()=>++count===1?pending:complete;
  for(const p of [pending,complete])
    await watchExtractions(p,new AbortController().signal,load,x=>updates.push(x),0);
  assert.equal(count,2);
  assert.deepEqual(updates,[complete]);
});
test("watch drops expired requests, project switches and unrelated edits",async()=>{
  for(const delta of [{id:"p2"},{me:"b"},{version:4},{abort:true}]){
    const controller=new AbortController();
    await watchExtractions(pending,controller.signal,async()=>{
      if(delta.abort)controller.abort();
      return {...complete,...delta};
    },()=>assert.fail("stale response published"),0);
  }
});

test("slow local analysis stays visible past the old polling window", async () => {
  let calls = 0;
  let received;
  await watchExtractions(pending, new AbortController().signal,
    async () => ++calls < 23 ? pending : complete, value => { received = value; }, 0);
  assert.equal(received, complete);
  const watch = (result) => watchExtractions(pending, new AbortController().signal,
    async () => result, () => assert.fail("unexpected update"), 0);
  assert.equal(await watch(pending), "timeout");
  assert.equal(await watch({ ...complete, version: 4 }), "changed");
});
