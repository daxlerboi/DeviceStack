export function audioBufferToFloatWav(buffer:AudioBuffer):ArrayBuffer{
 if(buffer.numberOfChannels>2)throw new Error('Float WAV export supports mono or stereo audio only.');
 const channels=buffer.numberOfChannels,frames=buffer.length,bytesPerSample=4,dataBytes=frames*channels*bytesPerSample;
 const out=new ArrayBuffer(44+dataBytes),view=new DataView(out);
 const write=(offset:number,value:string)=>{for(let i=0;i<value.length;i++)view.setUint8(offset+i,value.charCodeAt(i));};
 write(0,'RIFF');view.setUint32(4,36+dataBytes,true);write(8,'WAVE');write(12,'fmt ');view.setUint32(16,16,true);
 view.setUint16(20,3,true);view.setUint16(22,channels,true);view.setUint32(24,buffer.sampleRate,true);
 view.setUint32(28,buffer.sampleRate*channels*bytesPerSample,true);view.setUint16(32,channels*bytesPerSample,true);view.setUint16(34,32,true);
 write(36,'data');view.setUint32(40,dataBytes,true);
 const source=Array.from({length:channels},(_,i)=>buffer.getChannelData(i));let offset=44;
 for(let frame=0;frame<frames;frame++)for(let ch=0;ch<channels;ch++){view.setFloat32(offset,source[ch][frame],true);offset+=4;}
 return out;
}
