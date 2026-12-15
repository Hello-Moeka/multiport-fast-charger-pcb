const library=await eda.lib_LibrariesList.getPersonalLibraryUuid();if(!library)throw Error('Personal library unavailable');
const uuid=await eda.lib_Footprint.copy('f9cffd07550640c2b3673408a9969404','0819f05c4eef4c71ace90d822a990e87',library,undefined,'XT60PW-F_2023V2_D2.9_SLOT1.9x0.8');
if(!uuid)throw Error('Footprint copy failed');
return {uuid,library};
