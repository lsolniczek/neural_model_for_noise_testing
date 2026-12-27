// Local logic check with a minimal DOM. This is NOT browser rendering coverage.
// Usage: node tests/public_eeg_benchmarks/check_assr2_review_ui.cjs path/to/index.html
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

async function main() {
  const file = process.argv[2];
  if (!file) throw Error('Expected the generated review index.html');
  const html = fs.readFileSync(file, 'utf8');
  const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const nodes = new Map();
  for (const match of html.matchAll(/\bid="([^"]+)"/g)) {
    nodes.set(match[1], {value:'', textContent:'', checked:false, children:[],
      append(value) {this.children.push(value);}});
  }
  let blob, downloads = 0;
  const document = {
    getElementById(id) {assert(nodes.has(id), `Missing element ${id}`); return nodes.get(id);},
    createElement(tag) {
      return {click() {assert.equal(tag,'a'); downloads++;}};
    }
  };
  const context = vm.createContext({document, Blob,
    URL:{createObjectURL(value) {blob=value; return 'blob:test';}, revokeObjectURL() {}},
    setTimeout(fn) {fn();}});
  vm.runInContext(script, context);
  const get = id => nodes.get(id);
  const count = get('jump').children.length;
  assert(count >= 2);
  const firstImage = get('trace').src;
  assert(fs.existsSync(path.join(path.dirname(file), firstImage)));
  assert.equal(get('prev').disabled, true);
  get('reviewer').value='test_reviewer';
  get('independent').checked=true;
  get('label').value='usable';
  get('comment').value='Synthetic UI test; not an expert annotation';
  get('label').oninput();
  assert.equal(get('progress').textContent, `Oceniono 1 / ${count}`);
  get('next').onclick();
  assert.notEqual(get('trace').src,firstImage);
  assert.equal(get('label').value,'');
  get('prev').onclick();
  assert.equal(get('label').value,'usable');
  assert.equal(get('comment').value,'Synthetic UI test; not an expert annotation');
  get('download').onclick();
  assert.equal(downloads,1);
  const saved = JSON.parse(await blob.text());
  assert.equal(saved.reviewer_id,'test_reviewer');
  assert.equal(saved.independent_blind_review,true);
  assert.equal(saved.ratings.filter(r=>r.label).length,1);
  const firstId=saved.ratings[0].example_id;
  saved.ratings[0].label='uncertain';
  saved.ratings.reverse();
  get('upload').files=[{text:async()=>JSON.stringify(saved)}];
  await get('upload').onchange();
  assert.equal(get('label').value,'uncertain');
  assert.equal(get('trace').src,`images/${firstId}.png`);
  saved.ratings[0].example_id='not-in-this-package';
  get('upload').files=[{text:async()=>JSON.stringify(saved)}];
  await get('upload').onchange();
  assert(get('notice').textContent.startsWith('Nie wczytano pliku'));
  assert.equal(get('label').value,'uncertain');
  get('jump').value=String(count-1);
  get('jump').onchange();
  assert.equal(get('next').disabled,true);
  assert.equal(get('prev').disabled,false);
  get('download').onclick();
  const last=JSON.parse(await blob.text());
  assert.equal(last.ratings[0].example_id,firstId);
  assert.equal(last.ratings[0].label,'uncertain');
  for (const r of last.ratings) {
    assert(fs.existsSync(path.join(path.dirname(file),'images',r.example_id+'.png')));
  }
  console.log(JSON.stringify({passed:true, examples:count,
    checks:['initialization','image_paths','navigation','rating_persistence','progress',
      'JSON_export','partial_JSON_import','reordered_import','unknown_ID_rejection','end_navigation'],
    scope:'JavaScript_logic_with_minimal_DOM_not_browser_rendering',
    writes_expert_ratings:false}, null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
