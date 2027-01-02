// Verify the published synthetic records without starting another campaign.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {trial} from "./paired-model.mjs";

const secondary=[];
const paths=process.argv.slice(2).filter(arg=>arg!=="--secondary");
for(const path of paths){
  const {seed,cohort,eligible:n,cycles}=JSON.parse(readFileSync(path,"utf8"));
  const {population,eligible,holdout,converted}=trial(seed);
  assert.equal(population.length,cohort);
  assert.equal(eligible.length,n);
  assert.deepEqual(cycles.map(c=>c.cycle),[1,2]);
  const [first]=cycles;
  const people=population.filter(p=>p.stage==="activation");
  const copy=(c,i)=>c.variants[c.assignment[i]]??null;
  for(const c of cycles){
    let rotated=0;
    let total=0,won=0,repeat=0,changes=0,untreated=0,skipped=0;
    const arms=[{n:0,wins:0},{n:0,wins:0}];
    assert.equal(c.assignment.length,people.length);
    for(const p of eligible)if(holdout.has(p.id))untreated+=+converted(p,null,c.cycle,[]);
    people.forEach((p,i)=>{
      const key=c.assignment[i];
      if(!eligible.includes(p)||holdout.has(p.id)){assert.equal(key,"-");return}
      assert.match(key,/^[01x]$/);
      const msg=copy(c,i),original=copy(first,i);
      assert(original);
      if(c.cycle===2&&first.approved.includes("activation")){
        const best=first.variants[first.activationEvidence.winner];
        const defer=best===original&&!converted(p,original,1,first.variants);
        assert.equal(msg,defer?null:best);
      }
      // Secondary comparator, declared separately from the original repeat baseline.
      // Keep first-cycle copy for responders. Rotate other accounts to the other
      // member of the frozen copy pair. No cycle-two information selects a message.
      if(c.cycle===2){
        const previousWin=converted(p,original,1,first.variants);
        const alternative=first.variants[1-Number(first.assignment[i])];
        assert(alternative);
        rotated+=+converted(p,previousWin?original:alternative,2,first.variants);
      }
      const yes=+converted(p,msg,c.cycle,first.variants);
      if(key==="x")skipped++;
      else {assert(msg);arms[key].n++;arms[key].wins+=yes}
      total++;won+=yes;repeat+=+converted(p,original,c.cycle,first.variants);
      changes+=+(msg!==original);
    });
    assert.deepEqual(arms,c.activationEvidence.arms.map(({n,wins})=>({n,wins})));
    assert.deepEqual([total,won,repeat,changes,untreated,holdout.size],
      [c.activation,c.activationConversions,c.repeatBaseline,c.changed,c.holdoutConversions,c.holdout]);
    if(c.cycle===2)secondary.push({seed,rotated});
    if(!process.argv.includes("--secondary"))console.log({seed,cycle:c.cycle,total,won,repeat,changes,skipped,untreated});
  }
}
if(process.argv.includes("--secondary"))console.log(JSON.stringify(secondary));
assert(paths.length>0,"Specify evidence JSON files");
