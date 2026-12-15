// Replace only the owned 90-component protection page; backup exists.
const tab=await eda.dmt_EditorControl.openDocument('6989069574a28474');
await eda.dmt_EditorControl.activateDocument(tab);
const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
if(doc?.uuid!=='6989069574a28474'||doc.parentProjectUuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong document');
const old=await eda.sch_PrimitiveComponent.getAll('part');
const expected=[];for(let b=800;b<=1300;b+=100){expected.push('U'+(b+1),'Q'+(b+1),'Q'+(b+2),'J'+(b+1));for(let n=1;n<=7;n++)expected.push('R'+(b+n));for(let n=1;n<=4;n++)expected.push('C'+(b+n));}
if(old.length!==90||old.some(c=>!expected.includes(c.getState_Designator())))throw Error('Unexpected parts; do not overwrite');
const manifest=__MANIFEST__;
const map=__PIN_MAP__;
const wires=await eda.sch_PrimitiveWire.getAll();
if(wires.length&&!await eda.sch_PrimitiveWire.delete(wires))throw Error('Old wires not removed');
if(!await eda.sch_PrimitiveComponent.delete(old))throw Error('Old parts not removed');
const texts=await eda.sch_PrimitiveText.getAll();if(texts.length)await eda.sch_PrimitiveText.delete(texts);
const placed=[];
for(const m of manifest){
 const c=await eda.sch_PrimitiveComponent.create(m.device,m.x,m.y,undefined,m.rotation,false,true,true);
 if(!c)throw Error('Fuse placement failed '+m.designator);
 c.setState_Designator(m.designator);c.setState_Name(m.value);await c.done();
 const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
 if(pins.length!==2)throw Error('Unexpected fuse pins');
 const audit=[];
 for(const p of pins){const n=String(p.getState_PinNumber());if(!(n in map[m.designator]))throw Error('Unknown fuse pin');const x=p.getState_X(),y=p.getState_Y(),a=p.getState_Rotation();const dx=a===0?70:a===180?-70:0,dy=a===90?70:a===270?-70:0;if(!dx&&!dy)throw Error('Unknown pin orientation');if(!await eda.sch_PrimitiveWire.create([x,y,x+dx,y+dy],map[m.designator][n]))throw Error('Fuse wire failure');audit.push({number:n,name:p.getState_PinName(),net:map[m.designator][n]});}
 placed.push({des:m.designator,id:c.getState_PrimitiveId(),pins:audit});
 await eda.sch_PrimitiveText.create(m.x-170,m.y-90,m.port+' 独立输入熔断支路',0,'#333333',undefined,12,true,false,false,1);
}
for(const a of await eda.sch_PrimitiveAttribute.getAll())if(a.getState_Key()==='NET')await eda.sch_PrimitiveAttribute.modify(a,{valueVisible:true,keyVisible:false,fontSize:7});
const notes=[
 [60,40,'六路分支保险：各口独立转换、独立熔断器，共地；正常插拔无共享功率分配。'],
 [60,1020,'候选：0451008.MRL，8A，125VDC；400A分断仅有32VDC规格，不适用于超过32V的该项保证。'],
 [60,1080,'100%额定电流不立即熔断；200%最大5秒。8A不是USB输出电流设定。'],
 [60,1140,'取消TPS电子保护与防反灌；短路时其他口可能掉电。熔断配合、上电浪涌和温升待实测。']
];for(const [x,y,s]of notes)await eda.sch_PrimitiveText.create(x,y,s,0,'#555555',undefined,10,false,false,false,1);
await eda.sch_Document.save();
return {page:doc.uuid,removed:expected,placed,map};
