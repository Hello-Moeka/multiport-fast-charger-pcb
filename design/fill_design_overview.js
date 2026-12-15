const p=await eda.dmt_Project.getCurrentProjectInfo();if(p?.uuid!=='90cd93fd22eb4eec8737e57b1e9c960c')throw Error('Wrong project');
const tab=await eda.dmt_EditorControl.openDocument('82a8e1e205742c45');await eda.dmt_EditorControl.activateDocument(tab);
if((await eda.sch_PrimitiveComponent.getAll('part')).length||(await eda.sch_PrimitiveText.getAll()).length)throw Error('Overview not empty; inspect before rerun');
const frames=await eda.sch_PrimitiveComponent.getAll('sheet');
if(frames.length===1)await eda.sch_PrimitiveComponent.delete(frames[0].getState_PrimitiveId());
const notes=[
 ['六路独立直流快充模块',24,'#222222'],
 ['设计中 / 自用样机 / 尚不可作为打样生产文件',17,'#AA2222'],
 ['C1、C2、C3、C4：各自SW3566H，目标PD3.1 EPR 28V/5A、140W。',16,'#222222'],
 ['A1、A2：各自SW3516H，仅引出A口，遵循公版默认协议；真实档位待样片确认。',16,'#222222'],
 ['六路各自转换、滤波、限流与复位，共地；不进行跨端口动态功率分配。',16,'#222222'],
 ['外部DC输入暂按32V/40A评估；板端30.4～33.6V，主输入接口/保护尚在设计。',16,'#222222'],
 ['760W为含两路A各100W余量的硬件校核包络，不代表A口协议输出100W。',16,'#222222'],
 ['100×100mm板框已建立；最多六铜层、目标1.6mm。物理叠层和铜厚尚未冻结。',16,'#222222'],
 ['USB插拔方向垂直板面；预留12V/0.5A风扇，无显示屏。',16,'#222222'],
 ['常规阻容0805/1210，分流器2512；六颗主控制器QFN，使用焊膏、热风或加热台。',16,'#222222'],
 ['C口NTC：104AT；A口NTC：103AT-2（10kΩ）串2kΩ，不能混用。',16,'#222222'],
 ['SW3516H旧库符号26脚标IDA，H版v1.7定义为GND；电路已按H版接地并注释。',16,'#AA2222'],
 ['当前：六路功率级、六路支路保护、风扇电源已绘制；已导入308个器件至PCB。',16,'#222222'],
 ['仍需完成：主输入、ESD、布局布线、ERC/DRC、散热、上电浪涌和默认固件实测。',16,'#AA2222'],
 ['验收：六口同时工作；逐口插拔/短路，其余口不掉电、不重新协商；风扇失效测试。',16,'#222222'],
];
for(let i=0;i<notes.length;i++){const [text,size,color]=notes[i];await eda.sch_PrimitiveText.create(40,40+i*70,text,0,color,undefined,size,i===0,false,false,1);}
await eda.sch_Document.save();await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
return {page:'82a8e1e205742c45',texts:(await eda.sch_PrimitiveText.getAll()).length};
