/* Metadata-only fixtures. This does not claim a real project read or agent transition. */
const assert=require('node:assert/strict'),PA=require('../integration/project_activity.js');
const projects=[{project_id:'a'},{project_id:'b'}],at=new Date().toISOString();
const e={event_id:'e',project_id:'a',channel:'mcp',phase:'complete',stage:'search',result:'success',at,refs:[{project_id:'b',sha256:'a'.repeat(64)}],node_ids:['b:doc']};
assert.equal(PA.relationships([e],projects)[0].label,'검색 결과');
assert.equal(PA.relationships([{...e,stage:'source'}],projects).length,0,'unverified source cannot appear as read');
assert.equal(PA.relationships([{...e,stage:'source',sha_checked:true}],projects)[0].label,'원문 참고');
assert.equal(PA.relationships([{...e,stage:'canonical',sha_checked:true}],projects)[0].semantic_adoption,false);
assert.equal(PA.relationships([{...e,stage:'reuse',result:'attested',semantic_adoption:true}],projects)[0].label,'재사용 확인');
for(const patch of [{phase:'start'},{channel:'replay'},{channel:'observed-app'},{result:'rejected'},{refs:[{project_id:'a'}]},{refs:[{project_id:'unknown'}]},{at:'bad'}])assert.equal(PA.relationships([{...e,...patch}],projects).length,0);
assert.equal(PA.relationships([e,e],projects).length,1,'deduplicate by actual event and target');
console.log('cross-project result references, SHA read, review and attested adoption stay distinct; no fake agent or replay flow');
