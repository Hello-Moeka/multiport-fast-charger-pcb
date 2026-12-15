const library='9d12505a4e644070825fc7292186f23f';
const uuid=await eda.lib_Device.copy('b9a31963c07d49b5aaa61d5b053db49b','0819f05c4eef4c71ace90d822a990e87',library,undefined,'XT60PW-F_手焊修订孔径');
if(!uuid)throw Error('Private device copy failed');
const linked=await eda.lib_Device.modify(uuid,library,undefined,undefined,{footprint:{uuid:'f0386f308a504260ada3efc968dc09f4',libraryUuid:library}});
return {uuid,library,linked,device:await eda.lib_Device.get(uuid,library)};
