// Phase 2B: extracted from the shared lettering editor; @napi-rs/canvas now resolves from the product's own node_modules.
// Existing bundled Skia PathOps, vector paths only. No images, font/OS access or network.
const fs=require('fs');
const {Path2D,PathOp}=require('@napi-rs/canvas');
const text=fs.readFileSync(0,'utf8');if(text.length>2000000)throw Error('PATH_INPUT_LIMIT');
const input=JSON.parse(text);
if(input.operation==='contains'){
 const probes=input.probes;if(!Array.isArray(probes)||probes.length>1000)throw Error('PROBE_COUNT_LIMIT');
 const inside=probes.map(q=>{if(typeof q.d!=='string'||q.d.length>200000||!Array.isArray(q.point)||q.point.length!==2||!q.point.every(Number.isFinite))throw Error('INVALID_PROBE');return new Path2D(q.d).isPointInPath(q.point[0],q.point[1]);});
 process.stdout.write(JSON.stringify({inside}));process.exit(0);
}
const paths=input;if(!Array.isArray(paths)||paths.length<2||paths.length>100)throw Error('PATH_COUNT_LIMIT');
let result=null;
for(const q of paths){if(typeof q.d!=='string'||q.d.length>200000||!q.xy.every(Number.isFinite))throw Error('INVALID_PATH');let p=new Path2D(q.d);p=p.transform({a:1,b:0,c:0,d:1,e:q.xy[0],f:q.xy[1]});result=result?result.op(p,PathOp.Union):p;}
const d=result.simplify().toSVGString();if(!d||/NaN|Infinity/.test(d))throw Error('INVALID_UNION');process.stdout.write(JSON.stringify({d,engine:'@napi-rs/canvas 0.1.100 / bundled Skia PathOps Union'}));
