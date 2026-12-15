const tab='6989069574a28474@90cd93fd22eb4eec8737e57b1e9c960c';
const shot=await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
if(!shot)throw new Error('No rendered image');
const bytes=new Uint8Array(await shot.arrayBuffer());let binary='';
for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.subarray(i,i+16384));
return {base64:btoa(binary)};
