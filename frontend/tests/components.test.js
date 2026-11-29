import {test} from 'node:test';
import assert from 'node:assert/strict';
import {componentList} from '../src/components.js';
const data = {
  components: [
    {id:1,name:'Chain',component_type:'Drivetrain',retired:false},
    {id:2,name:'Brake',component_type:'Brakes',retired:false},
    {id:3,name:'Cable',component_type:'Brakes',retired:true},
    {id:4,name:'Saddle',component_type:'',retired:false},
  ],
  installations:[{component_id:1,asset_id:10,ended_at:null},{component_id:2,asset_id:11,ended_at:null},{component_id:3,asset_id:10,ended_at:'2025-01-01'}],
  statuses:[{component_id:1,progress:120,state:'overdue'},{component_id:2,progress:60,state:'healthy'},{component_id:4,progress:200,state:'inactive'}],
};
const ids = options => componentList(data,options).map(c => c.id);
test('component filters combine current asset, type and retirement', () => {
  assert.deepEqual(ids({asset:'10',type:'Drivetrain'}),[1]);
  assert.deepEqual(ids({asset:'unassigned',status:'all'}),[3,4]);
  assert.deepEqual(ids({asset:'10',type:'Brakes',status:'all'}),[]);
  assert.deepEqual(ids({type:''}),[4]);
});
test('sorts names in both directions and upcoming by urgency, with no rules last', () => {
  assert.deepEqual(ids({sort:'name'}),[2,1,4]);
  assert.deepEqual(ids({sort:'name',direction:'desc'}),[4,1,2]);
  assert.deepEqual(ids({sort:'upcoming'}),[1,2,4]);
  assert.deepEqual(ids({sort:'upcoming',direction:'desc'}),[2,1,4]);
});

test('multiple component types use OR within the asset and status filters', () => {
  assert.deepEqual(ids({type:['Drivetrain','Brakes']}),[1,2]);
  assert.deepEqual(ids({type:['Drivetrain','Brakes'],asset:'11'}),[2]);
  assert.deepEqual(ids({type:['Brakes',''],status:'all'}),[2,3,4]);
  assert.deepEqual(ids({type:[]}),[1,2,4]);
});
