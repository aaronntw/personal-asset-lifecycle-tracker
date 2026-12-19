import {test} from 'node:test';
import assert from 'node:assert/strict';
import {initialTheme, saveTheme} from '../src/theme.js';

test('saved light/dark choice takes precedence over the system theme', () => {
  for (const theme of ['light','dark']) {
    assert.equal(initialTheme({localStorage:{getItem:() => theme},matchMedia:() => ({matches:theme === 'light'})}),theme);
  }
});

test('missing or invalid preferences fall back to the system, then light', () => {
  assert.equal(initialTheme({localStorage:{getItem:() => 'invalid'},matchMedia:() => ({matches:true})}),'dark');
  assert.equal(initialTheme({localStorage:{getItem:() => null},matchMedia:() => ({matches:false})}),'light');
  assert.equal(initialTheme({}),'light');
});

test('blocked local storage does not prevent a usable system default', () => {
  const environment={get localStorage() {throw new Error('blocked');},matchMedia:() => ({matches:true})};
  assert.equal(initialTheme(environment),'dark');
  assert.doesNotThrow(() => saveTheme('light',environment));
});

test('theme choices round-trip using an app-specific preference key', () => {
  const values=new Map();
  const environment={localStorage:{getItem:key => values.get(key),setItem:(key,value) => values.set(key,value)}};
  saveTheme('dark',environment);
  assert.equal(initialTheme(environment),'dark');
  saveTheme('light',environment);
  assert.equal(initialTheme(environment),'light');
  assert.equal(values.size,1);
  assert.ok(!values.has('ev-efficiency-theme'));
});
