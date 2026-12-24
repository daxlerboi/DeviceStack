import type {Profile} from './profiles';

const MAX_OFFLINE_SECONDS=360;

export async function renderProfileOffline(source:AudioBuffer,profile:Profile):Promise<AudioBuffer>{
 if(source.numberOfChannels>2)throw new Error('Level matching currently supports mono or stereo audio.');
 if(source.duration>MAX_OFFLINE_SECONDS)throw new Error('Level matching is limited to six-minute tracks to protect browser memory.');
 const channels=profile.mono?1:source.numberOfChannels;
 const offline=new OfflineAudioContext(channels,source.length,source.sampleRate);
 const player=offline.createBufferSource();player.buffer=source;
 const input=offline.createGain();
 if(profile.mono){input.channelCount=1;input.channelCountMode='explicit';}
 player.connect(input);
 let tail:AudioNode=input;
 for(const spec of profile.filters){
  const filter=offline.createBiquadFilter();filter.type=spec.type;filter.frequency.value=spec.frequency;
  if(spec.gain!==undefined)filter.gain.value=spec.gain;
  if(spec.q!==undefined)filter.Q.value=spec.q;
  tail.connect(filter);tail=filter;
 }
 if(profile.impulseResponse){
  const convolver=offline.createConvolver();convolver.normalize=false;convolver.buffer=profile.impulseResponse;
  tail.connect(convolver);tail=convolver;
 }
 if(profile.drive){
  const shaper=offline.createWaveShaper();const curve=new Float32Array(2048);
  for(let i=0;i<curve.length;i++){const x=i*2/(curve.length-1)-1;curve[i]=Math.tanh(x*(1+profile.drive*12))/Math.tanh(1+profile.drive*12);}
  shaper.curve=curve;tail.connect(shaper);tail=shaper;
 }
 tail.connect(offline.destination);player.start(0);
 return offline.startRendering();
}
