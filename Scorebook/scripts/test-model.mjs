import assert from 'node:assert/strict';
import test from 'node:test';
import {validateEntry,validateSettings,overall,defaults,estimateBand} from '../app/model.ts';
const base=()=>({date:'2026-11-26',type:'单项练习',source:'Test 1',duration:30,note:'',method:'自评',scores:{listening:6.5,reading:null,writing:null,speaking:null},correct:{listening:28,reading:null}});
test('single skill records preserve missing scores and zero scores',()=>{const e=validateEntry(base());assert.equal(e.scores.reading,null);assert.equal(overall(e),null);const zero=base();zero.scores.listening=0;zero.correct.listening=0;assert.equal(validateEntry(zero).scores.listening,0);});
test('invalid dates, partial bands and empty records are rejected',()=>{for(const date of ['2026-02-30','2026-13-01','2026-2-1'])assert.throws(()=>validateEntry({...base(),date}));for(const listening of [-0.5,9.5,6.25,NaN,Infinity,undefined])assert.throws(()=>validateEntry({...base(),scores:{...base().scores,listening}}));assert.throws(()=>validateEntry({...base(),scores:{listening:null,reading:null,writing:null,speaking:null}}));});
test('full tests require four scores and overall rounds half bands',()=>{assert.throws(()=>validateEntry({...base(),type:'完整模考'}));for(const [speaking,expected] of [[5.5,6],[6.5,6],[7,6.5],[9,7]]){const e=validateEntry({...base(),type:'完整模考',scores:{listening:6,reading:6,writing:6,speaking}});assert.equal(overall(e),expected);}});
test('correct answers and duration stay within valid bounds',()=>{for(const n of [-1,41,2.5])assert.throws(()=>validateEntry({...base(),correct:{listening:n,reading:null}}));assert.throws(()=>validateEntry({...base(),correct:{listening:25,reading:20}}));for(const duration of [0,-1,1441,1.2])assert.throws(()=>validateEntry({...base(),duration}));assert.equal(validateEntry({...base(),duration:null}).duration,null);});
test('goals allow an unknown date and validate date, hours and target',()=>{assert.deepEqual(validateSettings(defaults),defaults);for(const v of [{...defaults,target:6.25},{...defaults,examDate:'2027-02-30'},{...defaults,weeklyHours:'169'},{...defaults,weeklyHours:'NaN'}])assert.throws(()=>validateSettings(v));});


test('listening and Academic Reading convert correct answers to reference bands', () => {
  for (const [skill, count, expected] of [
    ['listening', 0, 0], ['listening', 16, 5], ['listening', 26, 6.5],
    ['listening', 32, 7.5], ['listening', 40, 9],
    ['reading', 15, 5], ['reading', 26, 6], ['reading', 32, 7],
    ['reading', 33, 7.5], ['reading', 39, 9],
  ]) {
    assert.equal(estimateBand(skill, count), expected);
  }
  for (const skill of ['listening', 'reading']) {
    for (const count of [-1, 41, 2.5, NaN]) {
      assert.equal(estimateBand(skill, count), null);
    }
    for (let count = 1; count <= 40; count++) {
      assert.ok(estimateBand(skill, count) >= estimateBand(skill, count - 1));
    }
  }
});
