import {test} from 'node:test';
import assert from 'node:assert/strict';
import {assetList} from '../src/filters.js';
test('asset type selection combines several categories with location', () => {
  const assets=[{id:1,category:'Smart sensor',location:'Hallway'}, {id:2,category:'Appliance',location:'Kitchen'}, {id:3,category:'Vehicle',location:''}];
  assert.deepEqual(assetList(assets,'all',['Smart sensor','Appliance']).map(a => a.id),[1,2]);
  assert.deepEqual(assetList(assets,'Kitchen',['Smart sensor','Appliance']).map(a => a.id),[2]);
  assert.deepEqual(assetList(assets,'all',[]).map(a => a.id),[1,2,3]);
});
