import type {Profile} from './profiles';
type Route={input:GainNode; output:GainNode; nodes:AudioNode[]};
export class PlaybackEngine {
 context:AudioContext; buffer:AudioBuffer|null=null; source:AudioBufferSourceNode|null=null; routes=new Map<string,Route>(); master:GainNode; activeId='studio'; startedAt=0; offset=0; playing=false; loopStart=0; loopEnd=0; repeat=false;
 constructor(){this.context=new AudioContext();this.master=this.context.createGain();this.master.gain.value=.82;this.master.connect(this.context.destination);}
 load(buffer:AudioBuffer){this.stop();this.buffer=buffer;this.offset=0;this.loopStart=0;this.loopEnd=buffer.duration;this.routes.clear();}
 private route(profile:Profile):Route {const existing=this.routes.get(profile.id);if(existing)return existing;const input=this.context.createGain();if(profile.mono){input.channelCount=1;input.channelCountMode='explicit';}const output=this.context.createGain();output.gain.value=0;let tail:AudioNode=input;const nodes:AudioNode[]=[input];
 for(const spec of profile.filters){const f=this.context.createBiquadFilter();f.type=spec.type;f.frequency.value=spec.frequency;if(spec.gain!==undefined)f.gain.value=spec.gain;if(spec.q!==undefined)f.Q.value=spec.q;tail.connect(f);tail=f;nodes.push(f);}
 if(profile.drive){const shaper=this.context.createWaveShaper();const curve=new Float32Array(2048);for(let i=0;i<curve.length;i++){const x=i*2/(curve.length-1)-1;curve[i]=Math.tanh(x*(1+profile.drive*12))/Math.tanh(1+profile.drive*12);}shaper.curve=curve;tail.connect(shaper);tail=shaper;nodes.push(shaper);}
 tail.connect(output);output.connect(this.master);const route={input,output,nodes};this.routes.set(profile.id,route);return route;}
 private createSource(){if(!this.buffer)return;const src=this.context.createBufferSource();src.buffer=this.buffer;src.loop=this.repeat;src.loopStart=this.loopStart;src.loopEnd=this.loopEnd||this.buffer.duration;for(const route of this.routes.values())src.connect(route.input);this.source=src;src.onended=()=>{if(this.source===src&&!this.repeat){this.playing=false;this.offset=this.buffer?.duration??0;this.source=null;}};src.start(0,this.offset);this.startedAt=this.context.currentTime;}
 async play(profile:Profile){if(!this.buffer)return;await this.context.resume();this.route(profile);if(!this.playing){this.createSource();this.playing=true;}this.switch(profile);}
 pause(){if(!this.playing)return;this.offset=this.position();this.source?.stop();this.source?.disconnect();this.source=null;this.playing=false;}
 stop(){if(this.source){try{this.source.stop();}catch{}this.source.disconnect();}this.source=null;this.playing=false;this.offset=0;for(const r of this.routes.values())r.output.gain.setTargetAtTime(0,this.context.currentTime,.015);}
 position(){if(!this.buffer)return 0;if(!this.playing)return this.offset;const len=this.loopEnd-this.loopStart||this.buffer.duration;const elapsed=this.offset+this.context.currentTime-this.startedAt;return this.repeat?this.loopStart+((elapsed-this.loopStart)%len+len)%len:Math.min(elapsed,this.buffer.duration);}
 switch(profile:Profile){const wasKnown=this.routes.has(profile.id);const next=this.route(profile);const now=this.context.currentTime;for(const [id,r] of this.routes){r.output.gain.cancelScheduledValues(now);r.output.gain.setTargetAtTime(id===profile.id?1:0,now,.018);}this.activeId=profile.id;if(this.source&&!wasKnown)this.source.connect(next.input);}
 setRepeat(enabled:boolean){this.repeat=enabled;if(this.source)this.source.loop=enabled;}
 setLoop(start:number,end:number){if(!this.buffer)return;this.loopStart=Math.max(0,Math.min(start,this.buffer.duration));this.loopEnd=Math.max(this.loopStart+.1,Math.min(end,this.buffer.duration));if(this.playing){this.offset=this.position();this.source?.stop();this.source?.disconnect();this.source=null;this.createSource();}}
 dispose(){this.stop();void this.context.close();}
}
