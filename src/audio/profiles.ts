export type ProfileId = string;
export type FilterSpec = {type:BiquadFilterType;frequency:number;gain?:number;q?:number};
export type Profile = {id:ProfileId;name:string;kind:string;description:string;icon:string;color:string;filters:FilterSpec[];mono?:boolean;drive?:number;impulseResponse?:AudioBuffer;};
export const profiles:Profile[]=[
 {id:'studio',name:'Neutral reference',kind:'BASELINE',description:'Unprocessed source. This is your comparison anchor, not a claim of perfectly flat speakers.',icon:'headphones',color:'#b9c8d9',filters:[]},
 {id:'car',name:'Car system · generic',kind:'ILLUSTRATIVE MODEL',description:'Mild cabin-style low-frequency lift and softened top end. Real cars require measured cabin response / seat position.',icon:'car',color:'#e7a65e',filters:[{type:'lowshelf',frequency:85,gain:2.5},{type:'highshelf',frequency:9000,gain:-1.5}]},
 {id:'earbuds',name:'Open-fit earbuds · generic',kind:'ILLUSTRATIVE MODEL',description:'Reduced deep-bass capability with a modest upper-mid emphasis. Actual open-fit products vary widely.',icon:'ear',color:'#8bc8bb',filters:[{type:'highpass',frequency:100,q:.707},{type:'peaking',frequency:3000,gain:1.5,q:.8}]},
 {id:'iems',name:'Bass-tilted IEM · generic',kind:'ILLUSTRATIVE MODEL',description:'A mild low-shelf tilt only; sealed in-ear products do not share one standard response.',icon:'audio',color:'#b9a3e8',filters:[{type:'lowshelf',frequency:120,gain:2,q:.707}]},
 {id:'phone',name:'Small phone speaker · generic',kind:'ILLUSTRATIVE MODEL',description:'Band-limited mono check with conservative low/high roll-off and gentle peak control.',icon:'smartphone',color:'#df8790',filters:[{type:'highpass',frequency:180,q:.707},{type:'lowpass',frequency:12500,q:.707},{type:'peaking',frequency:900,gain:1.5,q:.8}],mono:true,drive:.025},
 {id:'laptop',name:'Laptop speaker · generic',kind:'ILLUSTRATIVE MODEL',description:'Limited low-frequency extension and a small broad low-mid emphasis. Not a model of a particular laptop.',icon:'monitor',color:'#9eb6d9',filters:[{type:'highpass',frequency:100,q:.707},{type:'peaking',frequency:450,gain:1.2,q:.8},{type:'highshelf',frequency:10000,gain:-1}]}
];
