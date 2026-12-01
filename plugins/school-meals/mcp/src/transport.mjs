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
