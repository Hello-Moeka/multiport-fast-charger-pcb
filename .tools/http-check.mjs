const url='http://127.0.0.1:49630/mcp';
const headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream'};
let r=await fetch(url,{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',id:1,method:'initialize',params:{protocolVersion:'2025-11-25',capabilities:{},clientInfo:{name:'bridge-check',version:'1'}}})});const session=r.headers.get('mcp-session-id');console.log('Initialize',r.status);await r.text();if(session)headers['mcp-session-id']=session;
await fetch(url,{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',method:'notifications/initialized'})});r=await fetch(url,{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',id:2,method:'tools/call',params:{name:'easyeda_bridge_status',arguments:{}}})});console.log(await r.text());
