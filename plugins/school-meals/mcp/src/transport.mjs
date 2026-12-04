// Byte-bounded newline transport: never feed an unbounded line to readline/JSON.parse.
export async function* boundedLines(stream,maxBytes=65536){
  let pieces=[],size=0;
  const decoder=new TextDecoder('utf-8',{fatal:true});
  for await(const raw of stream){
    const chunk=Buffer.isBuffer(raw)?raw:Buffer.from(raw);
    let offset=0;
    while(offset<chunk.length){
      const nl=chunk.indexOf(10,offset),end=nl<0?chunk.length:nl;
      const part=chunk.subarray(offset,end);
      size+=part.length;
      if(size>maxBytes)throw Error('MCP_FRAME_TOO_LARGE');
      if(part.length)pieces.push(part);
      if(nl<0)break;
      yield decoder.decode(Buffer.concat(pieces,size));pieces=[];size=0;offset=end+1;
    }
  }
  // Unterminated messages are not valid stdio frames; never dispatch a partial write.
  if(size)throw Error('MCP_TRUNCATED_FRAME');
}

const rpcError=(id,code,message)=>({jsonrpc:'2.0',id,error:{code,message}});
// Keep business dispatch serialized. The input reader remains available
// during asynchronous work, so queued requests can be cancelled before they
// start. Never abort a running transaction or external write: its durable
// receipt/recovery contract must settle even if the client disconnects.
export async function serveBoundedRequests(stream,dispatch,send,{maxPending=32}={}){
  const pending=new Map(),tasks=new Set();let tail=Promise.resolve(),failure=null;
  const enqueue=message=>{
    const tracked=message&&typeof message==='object'&&!Array.isArray(message)&&Object.hasOwn(message,'id');
    const id=tracked?message.id:null;
    const task={started:false,cancelled:false,method:message?.method};
    if(tracked)pending.set(id,task);
    tasks.add(task);
    tail=tail.then(async()=>{
      if(task.cancelled||failure)return;
      task.started=true;
      const result=await dispatch(message);
      if(result!==null)await send(result);
    }).catch(e=>{failure??=e;}).finally(()=>{tasks.delete(task);if(tracked&&pending.get(id)===task)pending.delete(id);});
  };
  try{
    for await(const line of boundedLines(stream)){
      if(failure)throw failure;
      let message;
      try{message=JSON.parse(line);}catch{await send(rpcError(null,-32700,'Parse error'));continue;}
      if(message&&message.jsonrpc==='2.0'&&typeof message.method==='string'&&!Object.hasOwn(message,'id')){
        if(message.method==='notifications/cancelled'){
          const id=message.params?.requestId,task=pending.get(id);
          if(task&&!task.started&&task.method!=='initialize')task.cancelled=true;
          continue;
        }
        if(message.method!=='notifications/initialized')continue;
      }
      const tracked=message&&typeof message==='object'&&!Array.isArray(message)&&Object.hasOwn(message,'id');
      if(tracked&&pending.has(message.id)){await send(rpcError(message.id,-32600,'Duplicate pending request id'));continue;}
      if(tasks.size>=maxPending){if(tracked)await send(rpcError(message.id,-32000,'Request queue full; retry after reading operation status'));continue;}
      enqueue(message);
    }
  }catch(e){
    failure??=e;for(const t of tasks)if(!t.started)t.cancelled=true;
  }
  await tail;
  if(failure)throw failure;
}
