// Generated from Ejgood21/gaming-hub 285687a3d61c95dc0187898b38b3aaeb9ce42f54 by scripts/sync_carousel.py
(async () => {
  "use strict";
  const modules = {
"./academy": (module, require) => {
'use strict';

const {academySource, validAcademy} = require('./snapshots');

module.exports = function createAcademy({DATA, ACADEMY_BUNDLED, byId, PivotPlanner, secondaryTiers, requireLive}) {
  const coreRecipes=new Map(DATA.items.filter(i=>!i.academyOnly).map(i=>[i.id,[...i.recipe]]));
  /* Public TFT Academy data. Team codes contain champions, never item builds. */
  return {
    cacheKey:'carousel-academy-v7', snapshot:ACADEMY_BUNDLED, itemMap:new Map(),
    requireLive, live:false, revision:0, liveMetaUnit:'',
    isCurrent(){return !requireLive||this.live;},
    normalizeName(s){return String(s).toLowerCase().replace(/[^a-z0-9]/g,'');},
    decodeCode(text){
      const code=String(text).trim();
      const m=/^(01|02)([0-9a-f]+)TFTSet(\d+)(?:_(Act2|Stage2_Revival))?$/i.exec(code);
      if(!m)throw new Error('Paste the full in-game team code, starting with 01 or 02 and ending with TFTSet…');
      const width=m[1]==='01'?2:3;
      if(m[2].length!==10*width)throw new Error('That team code has the wrong length. Copy it again from TFT Academy.');
      const hex=m[2].toUpperCase().match(new RegExp('.{'+width+'}','g')).filter(v=>parseInt(v,16)!==0);
      if(!hex.length)throw new Error('This team code has no champions.');
      return {set:Number(m[3]),width,hex,signature:[...hex].sort().join('-')};
    },
    unpack(payload){
      if(!payload||!Array.isArray(payload.nodes))throw new Error('TFT Academy changed its data format. Your saved snapshot is still available.');
      return payload.nodes.filter(n=>n&&Array.isArray(n.data)).map(node=>{
        const values=node.data,seen=new Map();let reads=0;
        const read=index=>{
          if(!Number.isInteger(index)||index>=values.length||++reads>100000)throw new Error('Unexpected TFT Academy data.');
          if(index<0)return null;
          if(seen.has(index))return seen.get(index);
          const v=values[index];
          if(v===null||typeof v!=='object')return v;
          const out=Array.isArray(v)?[]:{};seen.set(index,out);
          if(Array.isArray(v))v.forEach(ref=>out.push(read(ref)));
          else for(const [key,ref] of Object.entries(v)){if(!['__proto__','constructor','prototype'].includes(key))out[key]=read(ref);}
          return out;
        };return read(0);
      });
    },
    guide(plan){return plan.activeComp?.guide||this.snapshot.guides.find(g=>g.id===plan.activeComp?.id);},
    currentGuide(plan){
      if(!this.isCurrent())return;
      if(!requireLive)return this.guide(plan);
      return this.snapshot.guides.find(g=>g.id===(plan.activeComp?.id||plan.activeComp?.guide?.id));
    },
    secondaryTier(guide){
      if(guide.tier!=='X')return null;
      const {set,patch}=this.snapshot;
      if(secondaryTiers?.set===set&&secondaryTiers.patch===patch){
        const badge=secondaryTiers.tiers[guide.id];
        if(/^[ABC]$/.test(badge))return {tier:badge,patch,fromXRow:true};
      }
      if(set!==ACADEMY_BUNDLED.set)return null;
      const saved=ACADEMY_BUNDLED.guides.find(g=>g.id===guide.id);
      return /^[SABC]$/.test(saved?.tier)?{tier:saved.tier,patch:ACADEMY_BUNDLED.patch}:null;
    },
    itemInfo(id){return this.snapshot.items.find(i=>this.itemMap.get(i.apiName)===id);},
    emblemHolders(guide, emblem, emblems){
      const holders = new Map();
      for (const unit of guide.finalComp) {
        if (unit.items.includes(emblem)) holders.set(unit.apiName, {apiName:unit.apiName, use:'final'});
      }
      for (const unit of guide.altBuilds || []) {
        if (!unit.items.includes(emblem)) continue;
        const flex = unit.items.some(item => item !== emblem && emblems.has(item));
        const prior = holders.get(unit.apiName);
        if (!prior || prior.use === 'flex' && !flex) {
          holders.set(unit.apiName, {apiName:unit.apiName, use:flex?'flex':'alternate'});
        }
      }
      return [...holders.values()];
    },
    baseItem(id, snapshot=this.snapshot){
      const src=snapshot.items.find(i=>this.itemMap.get(i.apiName)===id);
      if(src?.type!=='radiants')return id;
      const name=this.normalizeName(src.name.replace(/^Radiant\s+/i,''));
      const base=snapshot.items.find(i=>i.type==='craftables'&&this.normalizeName(i.name)===name);
      return base?this.itemMap.get(base.apiName)||id:id;
    },
    itemMatches(wanted,owned){return wanted===owned||this.baseItem(owned)===wanted;},
    slotCost(id){return this.baseItem(id)==='ThiefsGloves'?3:1;},
    canEquip(plan,name,id,excludedUid){
      if(!name)return true;
      const holders=this.equipment(plan);
      const used=plan.queue.filter(q=>q.done&&q.uid!==excludedUid&&holders.get(q.uid)===name)
        .reduce((total,q)=>total+this.slotCost(q.item),0);
      return used+this.slotCost(id)<=3;
    },
    cleanGuide(g, items=this.snapshot.items){
      if(!g||!Array.isArray(g.finalComp))return null;
      const text=v=>String(v||'').slice(0,4000);
      const unit=c=>({apiName:text(c.apiName),items:(c.items||[]).filter(i=>typeof i==='string').slice(0,6),boardIndex:Number.isInteger(c.boardIndex)&&c.boardIndex>=0&&c.boardIndex<28?c.boardIndex:null,stars:Math.max(1,Math.min(3,Number(c.stars)||1))});
      const gatedBy=this.gate(g,items);
      return {gatedBy,id:text(g.id),title:text(g.title),compSlug:text(g.compSlug),tier:text(g.tier),set:Number(g.set),updated:text(g.updated),mainChampion:{apiName:text(g.mainChampion?.apiName)},mainItem:g.mainItem?.apiName?{apiName:text(g.mainItem.apiName)}:null,mainAugment:g.mainAugment?.apiName&&!g.mainAugment.disabled?{apiName:text(g.mainAugment.apiName)}:null,style:text(g.style),difficulty:text(g.difficulty),altBuilds:(g.altBuilds||[]).slice(0,40).map(unit),carousel:(g.carousel||[]).slice(0,30).map(p=>({apiName:text(p.apiName)})),earlyComp:(g.earlyComp||[]).slice(0,28).map(unit),finalComp:g.finalComp.slice(0,28).map(unit),augments:(g.augments||[]).filter(a=>a&&!a.disabled&&typeof a.apiName==='string').slice(0,60).map(a=>({apiName:text(a.apiName)})),augmentsTip:text(g.augmentsTip),tips:(g.tips||[]).slice(0,12).map(t=>({stage:text(t.stage),tip:text(t.tip)}))};
    },
    gate(guide,items=this.snapshot.items){
      const gate=guide.gatedBy;
      if(['item','emblem','augment'].includes(gate?.type)&&typeof gate.id==='string'&&/^\w+$/.test(gate.id)){
        return {type:gate.type,id:gate.id};
      }
      if(guide.tier!=='X')return null;
      if(guide.mainAugment?.apiName&&!guide.mainAugment.disabled)return {type:'augment',id:guide.mainAugment.apiName};
      const featured=items.find(i=>i.apiName===guide.mainItem?.apiName);
      if(featured&&featured.type!=='components')return {type:featured.type==='emblems'?'emblem':'item',id:featured.apiName};
      const finalItems=new Set(guide.finalComp.flatMap(unit=>unit.items||[]));
      const emblems=items.filter(i=>i.type==='emblems'&&finalItems.has(i.apiName));
      return emblems.length===1?{type:'emblem',id:emblems[0].apiName}:null;
    },
    normalize(nodes,championData,itemData,augmentData){
      const guides=nodes.find(n=>Array.isArray(n?.guides))?.guides;
      if(!guides?.length||!Array.isArray(championData?.champions)||!Array.isArray(itemData?.items))throw new Error('The live tierlist could not be read. Your saved snapshot is still available.');
      const set=Math.max(...guides.map(g=>Number(g.set)||0));
      const sourceUpdated=String(nodes.find(n=>n?.lastUpdated)?.lastUpdated||'').replace(' ','T');
      const snapshot=this.cleanSnapshot({
        patch:String(nodes.find(n=>n?.patch)?.patch||''),set,source:academySource,sourceUpdated,
        curatedAt:null,schemaVersion:1,fetchedAt:new Date().toISOString(),
        guides:guides.filter(g=>g.isPublic&&Number(g.set)===set&&Array.isArray(g.finalComp)),
        champions:championData.champions,items:itemData.items,augments:augmentData?.augments
      });
      return snapshot;
    },
    cleanSnapshot(snapshot){
      if(!validAcademy(snapshot))throw new Error('Unexpected or empty tierlist data.');
      const champions=snapshot.champions.map(c=>({
        apiName:String(c.apiName),name:String(c.name),hexIndex:String(c.hexIndex||''),
        traits:Array.isArray(c.traits)?c.traits:[],
        traitKeys:Array.isArray(c.traitKeys)?c.traitKeys:Object.keys(c.traitContributions||{}),
        role:String(c.role||''),cost:Number(c.cost)||0
      }));
      const championIds=new Map(snapshot.champions.flatMap(c=>[[c.id,c.apiName],[c.apiName,c.apiName]]));
      const items=snapshot.items.map(i=>({
        apiName:String(i.apiName),name:String(i.name),type:String(i.type),unique:!!i.unique,
        trait:String(i.trait||i.targetRules?.grantsTrait||''),composition:Array.isArray(i.composition)?i.composition:[],
        recommendedChampions:(i.recommendedChampions||[]).map(id=>championIds.get(id)).filter(Boolean),
        filterType:(i.filterType||[]).filter(t=>typeof t==='string'),description:String(i.description||'').slice(0,2000)
      }));
      const guides=snapshot.guides.map(g=>this.cleanGuide(g,items)).filter(Boolean);
      if(!guides.length)throw new Error('Unexpected or empty tierlist data.');
      return {patch:snapshot.patch,set:snapshot.set,source:academySource,sourceUpdated:String(snapshot.sourceUpdated||snapshot.updated||''),
        curatedAt:snapshot.curatedAt||null,schemaVersion:1,fetchedAt:snapshot.fetchedAt,
        guides,champions,items,augments:this.cleanAugments(snapshot.augments)};
    },
    useSnapshot(snapshot){
      this.itemMap.clear();
      this.register(snapshot,byId);
      this.snapshot=snapshot;
    },
    cleanAugments(list){
      return (Array.isArray(list)?list:[]).filter(a=>a&&!a.disabled&&typeof a.apiName==='string'&&typeof a.name==='string').slice(0,1000).map(a=>({apiName:a.apiName.slice(0,120),name:a.name.slice(0,120),description:String(a.description||'').slice(0,2000),stages:(a.stages||[]).filter(s=>typeof s==='string'),tier:Number(a.tier)||0}));
    },
    register(snapshot,index){
      const core=DATA.items.filter(i=>!i.academyOnly),components=new Set(DATA.components.map(c=>c.id));
      for(const item of core)item.recipe=[...coreRecipes.get(item.id)];
      const embedded=new Map(ACADEMY_BUNDLED.items.map(i=>[i.apiName,i.icon]));
      for(const src of snapshot.items){
        if(src.type==='components'||!/^\w+$/.test(src.apiName))continue;
        const match=core.find(i=>this.normalizeName(i.name)===this.normalizeName(src.name));
        if(match){const recipe=src.composition.map(c=>String(c).replace(/^DA_Component_|^TFT_Item_/,''));if(recipe.length===2&&recipe.every(c=>components.has(c)))match.recipe=recipe;this.itemMap.set(src.apiName,match.id);continue;}
        const recipe=src.composition.map(c=>String(c).replace(/^DA_Component_|^TFT_Item_/,''));
        const craftable=recipe.length===2&&recipe.every(c=>components.has(c));
        const id='Academy_'+src.apiName;
        const item={id,name:src.name,recipe:craftable?recipe:[],special:!craftable,academyOnly:true,icon:embedded.get(src.apiName)||'/item-icons/'+encodeURIComponent(src.apiName)};
        const existing=DATA.items.find(i=>i.id===id);
        if(existing)Object.assign(existing,item);else DATA.items.push(item);
        if(index)index[id]=existing||item;
        this.itemMap.set(src.apiName,id);
      }
      const champions=new Map(snapshot.champions.map(c=>[c.apiName,c]));
      for(const item of snapshot.items){
        const id=this.itemMap.get(item.apiName);
        if(id&&byId[id]?.academyOnly)PivotPlanner.register(id,item,this.baseItem(id,snapshot),champions);
      }
    },
    guideHex(guide,width=3){
      const champs=new Map(this.snapshot.champions.map(c=>[c.apiName,c]));
      return guide.finalComp.map(c=>champs.get(c.apiName)).filter(c=>c?.hexIndex&&c.traits.length&&c.apiName!=='TFT16_AnnieTibbers').slice(0,10).map(c=>c.hexIndex.toUpperCase().padStart(width,'0').slice(0,width));
    },
    match(text){
      const code=this.decodeCode(text);
      if(code.set!==this.snapshot.set)throw new Error(`This code is Set ${code.set}; the loaded tierlist is Set ${this.snapshot.set}. Refresh the tierlist for Set ${code.set} to match it.`);
      const known=new Map(this.snapshot.champions.filter(c=>c.hexIndex).map(c=>[c.hexIndex.toUpperCase().padStart(code.width,'0').slice(0,code.width),c.name]));
      const unknown=code.hex.filter(h=>!known.has(h));
      if(unknown.length)throw new Error('This code contains unrecognized champions. Refresh the tierlist, or check that you copied a current team code.');
      const matches=this.snapshot.guides.map(g=>{
        const hex=this.guideHex(g,code.width),pool=[...hex];let shared=0;
        for(const id of code.hex){const at=pool.indexOf(id);if(at>=0){shared++;pool.splice(at,1);}}
        return {guide:g,exact:[...hex].sort().join('-')===code.signature,shared,total:hex.length,score:2*shared/(hex.length+code.hex.length)};
      }).filter(m=>m.shared>=Math.max(2,Math.ceil(code.hex.length*.6))).sort((a,b)=>Number(b.exact)-Number(a.exact)||b.score-a.score);
      const exact=matches.filter(m=>m.exact);
      return {code,names:code.hex.map(h=>known.get(h)),matches:exact.length?exact:matches.slice(0,5),exact:exact.length>0};
    },
    build(guide){
      const names=new Map(this.snapshot.champions.map(c=>[c.apiName,c.name]));
      const units=[...guide.finalComp].sort((a,b)=>Number(b.apiName===guide.mainChampion.apiName)-Number(a.apiName===guide.mainChampion.apiName));
      const entries=[],missing=[];
      for(const unit of units)for(const apiName of unit.items){
        const item=this.itemMap.get(apiName),champion=names.get(unit.apiName)||unit.apiName;
        if(item)entries.push({item,champion,sourceComp:guide.title,sourceURL:'https://tftacademy.com/tierlist/comps/'+encodeURIComponent(guide.compSlug)});
        else missing.push({name:this.snapshot.items.find(i=>i.apiName===apiName)?.name||apiName,champion});
      }
      // The displayed Item Priority list lives in `carousel`, independently of
      // board slot order. Promote one copy per listed item, never every duplicate.
      const priorities=this.priorities(guide),available=[...entries],chosen=new Map();
      priorities.forEach((p,n)=>{
        if(p.component)return;
        const at=available.findIndex(e=>e.item===p.id);
        if(at>=0)chosen.set(n,available.splice(at,1)[0]);
      });
      const ordered=[];
      // A component wishlist does not define a finished-item build order. Use
      // the guide's explicit early-board builds before inferring from recipes.
      if(priorities.every(p=>p.component)){
        for(const unit of guide.earlyComp||[])for(const apiName of unit.items||[]){
          const item=this.itemMap.get(apiName);if(!item)continue;
          const at=available.findIndex(e=>e.item===item);
          if(at>=0){const entry=available.splice(at,1)[0];ordered.push({...entry,earlyChampion:names.get(unit.apiName)||unit.apiName});}
        }
      }
      priorities.forEach((p,n)=>{
        if(chosen.has(n)){ordered.push(chosen.get(n));return;}
        if(!p.component)return;
        // A component preference advances an existing recipe. It does not add
        // another item or reserve a phantom extra component from the bench.
        const at=available.findIndex(e=>DATA.items.find(i=>i.id===e.item)?.recipe.includes(p.id));
        if(at>=0)ordered.push(available.splice(at,1)[0]);
      });
      return {entries:[...ordered,...available],missing,priorities};
    },
    itemizationOrder(guide){
      if(!guide||!this.priorities(guide).length)return [];
      const holders=this.build(guide).entries.map(entry=>entry.champion);
      return [...new Set(holders)].map(name=>[name]);
    },
    equipment(plan){
      const done=plan.queue.filter(q=>q.done),holders=new Map(done.map(q=>[q.uid,q.champion||'']));
      const guide=this.currentGuide(plan);
      if(!guide)return holders;
      const names=new Set(guide.finalComp.map(c=>this.snapshot.champions.find(x=>x.apiName===c.apiName)?.name));
      const entries=[...this.build(guide).entries],pool=[],slots=new Map();
      const reserve=(name,id)=>slots.set(name,(slots.get(name)||0)+this.slotCost(id));
      for(const q of done){
        if(q.champion&&names.has(q.champion)){
          reserve(q.champion,q.item);
          // Keep the actual holder, even when this item was an off-guide pivot.
          const at=entries.findIndex(e=>this.itemMatches(e.item,q.item)&&e.champion===q.champion);
          if(at>=0)entries.splice(at,1);
        }else pool.push(q);
      }
      for(const q of pool){
        const at=entries.findIndex(e=>this.itemMatches(e.item,q.item)&&(slots.get(e.champion)||0)+this.slotCost(q.item)<=3);
        if(at<0)continue;
        const [{champion}]=entries.splice(at,1);
        holders.set(q.uid,champion);reserve(champion,q.item);
      }
      return holders;
    },
    priorities(guide){
      return (guide.carousel||[]).flatMap(p=>{
        const component=String(p.apiName||'').replace(/^DA_Component_|^TFT_Item_/,'');
        if(DATA.components.some(c=>c.id===component))return [{id:component,component:true}];
        const id=this.itemMap.get(p.apiName);return id?[{id,component:false}]:[];
      });
    },
    componentPreference(plan,id){
      const ordered=requireLive?this.priorities(this.currentGuide(plan)||{}):plan.activeComp?.itemPriority||[];
      const at=ordered.findIndex(p=>p.component&&p.id===id);return at<0?999:at;
    }
  };
};

},
"./augment-advisor": (module, require) => {
'use strict';

module.exports = function createAugmentAdvisor({Academy, CompFinder, Tracker, DATA}) {
  const stages = ['2-1', '3-2', '4-2'];
  const {augmentFit} = CompFinder;

  return {
    stages,
    held(plan){return CompFinder.heldAugments(plan);},
    slots(plan){return [plan.firstAugment||plan.chosenAugments?.[0]||'',plan.chosenAugments?.[1]||'',plan.chosenAugments?.[2]||''];},
    ensure(plan){
      if(!plan.augmentOffers||!Array.isArray(plan.augmentOffers.ids))plan.augmentOffers={round:Math.max(0,this.slots(plan).findIndex(id=>!id)),ids:['','',''],seen:[]};
      return plan.augmentOffers;
    },
    eligible(augment,round){return !augment.stages?.length||augment.stages.includes(stages[round]);},
    catalog(plan,round){
      const held=this.held(plan);
      return CompFinder.augmentOptions(stages[round]).filter(a=>this.eligible(a,round)&&!a.ids.some(id=>held.includes(id)));
    },
    roundNotice(augment,round){
      return `${augment.name} is listed by Academy for ${augment.stages.join(' and ')}, not ${stages[round]}.`;
    },
    searchNotice(query){
      const term=Academy.normalizeName(query);
      if(!term)return 'Type an augment name to search.';
      const matches=(Academy.snapshot.augments||[]).some(a=>Academy.normalizeName(a.name).includes(term));
      return matches?'No remaining matches for this offer.':'Limited evidence · No TFT Academy entry matches this name.';
    },
    context(plan){
      const guide=Academy.currentGuide(plan),ranked=CompFinder.ranked(plan,{allowSparse:true});
      const routes=ranked.filter(r=>!r.blocked).slice(0,8);
      const primary=guide?ranked.find(r=>r.guide.id===guide.id):routes[0];
      const targets=guide&&plan.queue.length?plan.queue.filter(q=>!q.done):primary?.remaining||[];
      const placed=guide?plan.queue.filter(q=>q.done).map(q=>q.item):primary?.placements.map(p=>p.item)||[];
      const fitGuide=guide||primary?.guide;
      return {guide,fitGuide,routes,ranked,held:this.held(plan),urgent:plan.tempo==='urgent',
        fit:augmentFit.context(plan,fitGuide,targets,placed),
        needs:Tracker.allocate(plan,DATA.items).needs};
    },
    evaluate(augment,ctx,round){
      const {guide,fitGuide,routes,ranked,held,urgent,fit,needs}=ctx;
      if(held.includes(augment.apiName))return {augment,reasons:[{text:'Already selected'}],invalid:true};
      if(!this.eligible(augment,round))return {
        augment,reasons:[{text:this.roundNotice(augment,round)}],offRound:true,
        rounds:augment.stages.map(stage=>stages.indexOf(stage)).filter(index=>index>=0)
      };

      const {apiName:id,description:text}=augment;
      const endorses=g=>augmentFit.recommendation(g,id);
      const route=guide?null:routes.find(row=>endorses(row.guide))||
        ranked.find(row=>row.missingAugment===id&&!row.missingEmblems.length&&endorses(row.guide));
      const match=augmentFit.score(augment,route?.guide||fitGuide,fit);
      const reasons=[{text:match.academy ?
        `${match.text} for ${route?.guide.title||fitGuide.title}` :
        match.points?`Rules-based fit · ${match.text}${match.detail?' · '+match.detail:''}`:match.text}];
      let score=match.points;
      if(urgent&&/after (?:\d+|every)|next \d+ rounds|every \d+ player|hatches in/i.test(text)&&!/\bnow\b/i.test(text)){
        score-=3;reasons.push({text:'Delayed payoff while you need strength now'});
      }
      if(/cannot choose your carousel/i.test(text)&&Object.values(needs).some(n=>n.count>0)){
        score-=3;reasons.push({text:'Gives up choosing the carousel components you need'});
      }
      const prior=held.map(id=>CompFinder.augment(id)?.description||'').join(' ');
      if(/omnivamp/i.test(text)&&/omnivamp/i.test(prior)){
        score-=1;reasons.push({text:'Already have an Omnivamp augment'});
      }
      return {augment,score,academy:match.academy,contextual:!match.academy&&match.points>0,reasons};
    },
    compare(plan,offers=this.ensure(plan)){
      const ctx=this.context(plan),round=offers.round;
      const rows=offers.ids.flatMap((id,slot)=>{
        const augment=CompFinder.augment(id);
        return augment?[{...this.evaluate(augment,ctx,round),slot}]:[];
      });
      const valid=rows.filter(r=>!r.invalid&&!r.offRound).sort((a,b)=>
        Number(!!b.academy)-Number(!!a.academy)||b.score-a.score||a.slot-b.slot);
      const complete=offers.ids.every(Boolean)&&valid.length===3;
      const best=valid[0],rerolls=[];
      let action='enter',message='Enter your three offered augments.';
      if(best?.academy){
        action='take';
        message=`Take ${best.augment.name} — best Academy-backed fit${complete?'':' among the offers entered'}.`;
      }else if(complete){
        const seen=new Set([...offers.ids,...offers.seen,...ctx.held]);
        const alternatives=this.catalog(plan,round).filter(a=>!a.ids.some(id=>seen.has(id)))
          .map(a=>this.evaluate(a,ctx,round)).filter(r=>r.academy);
        for(const row of valid.filter(r=>!r.contextual)){
          const example=alternatives.find(r=>r.augment.tier===row.augment.tier);
          if(example)rerolls.push({slot:row.slot,reason:`No Academy match or item, economy or combat fit. Same-rarity Academy match in the catalog: ${example.augment.name}.`});
        }
        if(rerolls.length){
          action='reroll';
          const names=rerolls.map(r=>rows.find(row=>row.slot===r.slot).augment.name);
          message=`Consider rerolling ${names.join(' or ')} if available. See each offer for its reason.`;
        }else if(best.contextual&&best.score>0){
          action='lean';
          message=`Lean ${best.augment.name} — rules-based fit.`;
        }else{
          action='unknown';
          message='No clear pick or reroll edge from the available data.';
        }
      }else if(rows.length){
        action='partial';
        message=rows.some(r=>r.offRound)?'Check the round on the marked offer.':'Add all three offers to compare their fit.';
      }
      const academyNotice=ctx.fitGuide&&!augmentFit.hasRecommendations(ctx.fitGuide) ?
        `Academy lists no recommended augment for this comp (${ctx.fitGuide.title}). Fit uses item, economy and combat rules.` : '';
      return {rows,best,action,message,rerolls,round,academyNotice};
    },
    record(plan,slot){
      const offers=this.ensure(plan),id=offers.ids[slot],a=CompFinder.augment(id);
      if(!a||this.held(plan).includes(id))return false;
      const selected=this.slots(plan);selected[offers.round]=id;plan.chosenAugments=selected;plan.firstAugment=selected[0];
      plan.augmentOffers={round:Math.min(2,offers.round+1),ids:['','',''],seen:[]};return true;
    }
  };
};

},
"./augment-fit": (module, require) => {
'use strict';

module.exports = function createAugmentFit({Academy, DATA, byId}) {
  const manaItems = new Set(['BlueBuff', 'SpearOfShojin', 'AdaptiveHelm', 'NashorsTooth', 'ProtectorsVow']);
  const leveling = /fast\s*(8|9|10)\b/i;
  const recommendation = (guide, id) => guide?.mainAugment?.apiName === id ? 'featured' :
    guide?.augments?.some(a => a.apiName === id) ? 'listed' : '';

  function context(plan, guide, targets, placedItems) {
    const needed = {};
    for (const {item} of targets) {
      for (const part of byId[item]?.recipe || []) needed[part] = (needed[part] || 0) + 1;
    }
    for (const part of Object.keys(needed)) needed[part] = Math.max(0, needed[part] - (plan.owned[part] || 0));
    const champions = new Map(Academy.snapshot.champions.map(unit => [unit.apiName, unit]));
    const carries = (guide?.finalComp || []).flatMap(unit => {
      const champion = champions.get(unit.apiName);
      return champion&&(unit.items.length||unit.apiName===guide.mainChampion?.apiName) ?
        [{...champion,boardIndex:unit.boardIndex}] : [];
    });
    const planItems = [...new Set([...targets.map(t => t.item), ...placedItems])];
    return {needed, carries, planItems, style: `${guide?.style || ''} ${guide?.title || ''}`};
  }

  function rule(augment, {needed, carries, planItems, style}) {
    const text = augment.description || '';
    const normalized = Academy.normalizeName(text);
    const component = DATA.components.find(part => needed[part.id] && normalized.includes(Academy.normalizeName(part.name)));
    const item = planItems.map(id => byId[id]).find(item => item?.name.length > 5 && normalized.includes(Academy.normalizeName(item.name)));
    const grants = /\b(?:gain|grants?|choose|receive)\b/i.test(text);
    const casters = carries.filter(unit => /Caster/i.test(unit.role));
    const level = Number(style.match(leveling)?.[1]);

    if (component && grants) return {points: 4, text: 'Offers a component your current targets need', detail: component.name};
    if (item && /gain|grant|holders|give|receive|choose|works/i.test(text)) {
      return {points: 5, text: 'Supports an item in your build', detail: item.name};
    }
    if (/\b(?:random (?:item )?components?|component anvils?|gain \d+ (?:item )?components?|choose \d+ of \d+ components?)\b/i.test(text) && grants) {
      const breadth = Object.values(needed).filter(Boolean).length;
      if (!breadth) return;
      if (/\bmana spent\b/i.test(text) && casters.length && planItems.some(id => manaItems.has(id))) {
        return {points: Math.min(8, 3 + casters.length + Math.floor(breadth / 3)), text: 'Component generation feeds your item plan and rewards Mana spent by your casters'};
      }
      return {points: Math.min(4, Math.ceil(breadth / 2)), text: 'Random components can fill your remaining recipes'};
    }
    if (level && /\b(?:buying|buy) XP\b|\bXP costs?\b/i.test(text)) {
      return {points: 7, text: `More efficient XP purchases help you reach level ${level}`};
    }
    if (level && /\bxp\b|\blevel up\b/i.test(text)) {
      return {points: 7, text: 'Extra XP helps reach the levels your comp needs'};
    }
    if (/\bshop rerolls?\b|\bshop refresh(?:es)?\b|\bfree rerolls?\b|duplicator/i.test(text) && /reroll/i.test(style)) {
      return {points: 5, text: 'Shop rerolls or extra copies help find your upgrades'};
    }
    if (/\bgain \d+ gold\b/i.test(text) && level && !/item|component|champion|combat/i.test(text)) {
      const payoffLevel = Number(text.match(/reach level (\d+)/i)?.[1]);
      if (payoffLevel > level) return;
      return payoffLevel ? {points: 4, text: `Gold at level ${payoffLevel} rewards your leveling route`} :
        {points: 4, text: 'Extra gold helps fund leveling'};
    }
    if (/\b(?:their holders|holders of|will always give your champions ideal items)\b/i.test(text)) return;
    if (!/\b(?:gains?|gaining|grants?|gets?|deal|have|receive|increase)\b/i.test(text)) return;
    const cost = Number(text.match(/(?:your|allied) (\d)-cost champions/i)?.[1]);
    const backRow = /back row/i.test(text);
    const eligible = carries.filter(unit => (!cost||unit.cost===cost)&&(!backRow||unit.boardIndex>=21));
    const benefits = [
      [/\b(?:starting mana|mana regen|restore mana|gain \d+ mana)\b/i, unit => /Caster/i.test(unit.role), 'Mana helps your casters use their abilities'],
      [/\bability power\b/i, unit => /Magic (?!Tank)/i.test(unit.role), 'Ability Power supports your magic damage dealers'],
      [/\battack damage\b/i, unit => /Attack (?!Tank)/i.test(unit.role), 'Attack Damage supports your physical damage dealers'],
      [/\battack speed\b/i, unit => /Marksman/i.test(unit.role), 'Attack Speed supports your marksmen'],
      [/\b(?:damage amp|critical strike)\b/i, unit => !/Tank/i.test(unit.role), 'Combat stats support your damage dealers'],
      [/\b(?:armor|magic resist|durability|max health)\b/i, unit => /Tank/i.test(unit.role), 'Defensive stats support your tanks']
    ];
    const benefit = benefits.find(([effect, role]) => effect.test(text) && eligible.some(role));
    if (benefit) return {points: 4, text: benefit[2], detail: [...new Set(eligible.filter(benefit[1]).map(unit => unit.name))].join(', ')};
  }

  return {
    context,
    recommendation,
    hasRecommendations: guide => !!(guide?.mainAugment?.apiName || guide?.augments?.length),
    score(augment, guide, fitContext) {
      const academy = recommendation(guide, augment.apiName);
      if (academy === 'featured') return {points: 18, text: 'Academy featured augment', academy};
      if (academy === 'listed') return {points: 14, text: 'Academy recommends this augment', academy};
      const match = rule(augment, fitContext);
      return match ? {...match, recommended: match.points >= 3} : {points: 0, text: 'No specific item, economy or combat match'};
    }
  };
};

},
"./backup": (module, require) => {
'use strict';

const createModel = require('./model');
const {validAcademy} = require('./snapshots');

const maxBackupBytes = 5_000_000;

function exportBackup(model, state, shortcuts) {
  return JSON.stringify({
    app: 'carousel-offline', version: 1, exportedAt: new Date().toISOString(), state, shortcuts,
    academy: model.Academy.cleanSnapshot(model.Academy.snapshot)
  });
}

function reviewBackup(model, text) {
  if (new TextEncoder().encode(text).byteLength > maxBackupBytes) {
    throw new Error('Choose a backup smaller than 5 MB.');
  }
  const raw = JSON.parse(text);
  if (!raw || raw.app && raw.app !== 'carousel-offline' || raw.version && raw.version !== 1) {
    throw new Error('This is not a supported Carousel backup.');
  }
  const academy = validAcademy(raw.academy) ? model.Academy.cleanSnapshot(raw.academy) : null;
  // A review validates newer item IDs without registering them in the active game.
  const tracker = academy ? createModel({core: model.DATA, academy, meta: {units: []}}).OfflineTracker
    : model.OfflineTracker;
  return {state: tracker.cleanState(raw.state || raw), shortcuts: raw.shortcuts, academy};
}

module.exports = {exportBackup, reviewBackup, maxBackupBytes};

},
"./comp-finder": (module, require) => {
'use strict';

const createAugmentFit = require('./augment-fit');
const tierFitGap = 12;
const tierBonus = {S: 2 * tierFitGap, A: tierFitGap, B: 0};
const primaryEmblemCap = 40;
const flexEmblemCap = 8;

module.exports = function createCompFinder(model) {
  const {Academy, DATA, byId, MetaBuilds, OfflineTracker, componentOrder, academyTier} = model;
  const augmentFit = createAugmentFit(model);
  /* Personal fit is a transparent heuristic, not a performance tier or win rate.
     Academy owns the comp tier, item order and recommended augment lists. */
  return {
    augmentFit,
    tierFitGap,
    primaryEmblemCap,
    flexEmblemCap,
    heldAugments(plan){return [...new Set([plan.firstAugment||plan.chosenAugments?.[0],...(plan.chosenAugments||[]).slice(1,3)].filter(Boolean))];},
    augmentOptions(round, {uniqueNames = false} = {}){
      const order = a => a.stages?.includes(round) ? 0 : a.stages?.length ? 1 : 2;
      const displayText = text => text.replace(/\s+/g,' ').trim();
      const variants = new Map();
      for (const augment of Academy.snapshot.augments || []) {
        const name = displayText(augment.name);
        const key = uniqueNames ? name.toLowerCase() :
          JSON.stringify([name, augment.tier, displayText(augment.description)]);
        const choices = variants.get(key) || [];
        choices.push(augment);
        variants.set(key, choices);
      }
      return [...variants.values()].map(choices => {
        choices.sort((a,b) => order(a) - order(b));
        return {...choices[0], ids: choices.map(a => a.apiName)};
      }).sort((a,b) => a.name.localeCompare(b.name));
    },
    // The name-only first-augment picker represents every same-name variant once.
    augments(){return this.augmentOptions('2-1', {uniqueNames: true});},
    augment(id){return (Academy.snapshot.augments||[]).find(a=>a.apiName===id);},
    units(plan){
      const byUnit=new Map();for(const u of plan.currentUnits||[]){const c=Academy.snapshot.champions.find(c=>c.apiName===u.apiName);if(!c)continue;const stars=Math.max(1,Math.min(3,Number(u.stars)||1));if(stars>(byUnit.get(u.apiName)?.stars||0))byUnit.set(u.apiName,{...c,stars});}return [...byUnit.values()];
    },
    champions(){return Academy.snapshot.champions.filter(c=>c.cost>0&&c.traits.length).sort((a,b)=>a.cost-b.cost||a.name.localeCompare(b.name));},
    addUnit(plan,apiName){if(!this.champions().some(c=>c.apiName===apiName))return;plan.currentUnits||=[];if(!plan.currentUnits.some(u=>u.apiName===apiName)&&plan.currentUnits.length<28)plan.currentUnits.push({apiName,stars:1});},
    boardFit(plan,guide){
      const units=this.units(plan),keepers=[],early=[],bridges=[];let unitScore=0,earlyScore=0,traitScore=0;
      const finalTraits=new Set(guide.finalComp.flatMap(u=>Academy.snapshot.champions.find(c=>c.apiName===u.apiName)?.traits||[]));
      for(const unit of units){
        const target=guide.finalComp.find(u=>u.apiName===unit.apiName);
        if(target){
          const core=target.apiName===guide.mainChampion?.apiName||target.items.length>=2;
          const points=[0,2,7,15][unit.stars]*(core?1.5:1)+(core&&target.stars===3&&unit.stars===3?8:0);
          unitScore+=points;keepers.push({...unit,targetStars:target.stars||1,core});
        }else if((guide.earlyComp||[]).some(u=>u.apiName===unit.apiName)){
          earlyScore+=[0,.5,2,4][unit.stars];early.push(unit);
        }else if(unit.traits.filter(t=>finalTraits.has(t)).length>=2){
          traitScore+=unit.stars===1?.5:1;bridges.push(unit);
        }
      }
      return {keepers,early,bridges,unitScore:Math.min(44,unitScore)+Math.min(8,earlyScore)+Math.min(3,traitScore)};
    },
    ownedCatalog(){return DATA.items.map(i=>({...Academy.itemInfo(i.id),id:i.id,name:i.name,type:Academy.itemInfo(i.id)?.type||'others'})).sort((a,b)=>a.name.localeCompare(b.name));},
    slotCost(id){return Academy.slotCost(id);},
    specialCarrier(plan,guide,item,slots,placements=[]){
      const info=Academy.itemInfo(item);if(!info)return null;
      const unitStars=new Map(this.units(plan).map(u=>[u.apiName,u.stars]));
      const choices=guide.finalComp.flatMap(unit=>{
        const champ=Academy.snapshot.champions.find(c=>c.apiName===unit.apiName);
        if(!champ||(slots.get(champ.name)||0)+this.slotCost(item)>3)return [];
        if(info.unique&&placements.some(p=>p.champion===champ.name&&p.item===item))return [];
        if(info.type==='emblems'&&info.trait&&(champ.traitKeys||[]).includes(info.trait))return [];
        const alternate=(guide.altBuilds||[]).some(a=>a.apiName===unit.apiName&&a.items.some(id=>Academy.itemMatches(Academy.itemMap.get(id),item)));
        let source=alternate?'Academy alternate':(info.recommendedChampions||[]).includes(unit.apiName)?'Academy item guide':'';
        if(!source){
          const data=MetaBuilds.dataFor({champion:champ.name}),owned=plan.queue.filter(q=>q.done).map(q=>q.item);
          if(data?.unit===unit.apiName&&MetaBuilds.isCompatible(data)&&data.builds.some(b=>{
            if(!['S','A'].includes(b.tier)||b.games<100||!b.items.includes(info.apiName))return false;
            const ids=b.items.map(id=>Academy.itemMap.get(id));if(ids.some(id=>!byId[id]))return false;
            const placed=placements.filter(p=>p.champion===champ.name).map(p=>p.item);
            return MetaBuilds.fits(ids,[...placed,item])&&MetaBuilds.fits(owned,ids.filter(id=>byId[id].recipe.length!==2));
          }))source='MetaTFT S/A item build';
        }
        if(!source)return [];
        const core=unit.apiName===guide.mainChampion?.apiName||unit.items.length>=2;
        const special=['radiants','ornns','emblems'].includes(info.type);
        const points=alternate?(info.type==='emblems'?32:special?28:18):special?(core?22:12):(core?8:5);
        return [{champion:champ.name,apiName:unit.apiName,source,points:points+(unitStars.get(unit.apiName)||0),alternate}];
      }).sort((a,b)=>b.points-a.points||a.champion.localeCompare(b.champion));
      return choices[0]||null;
    },
    requirements(plan,guide){
      const bank=plan.queue.filter(q=>q.done).map(q=>q.item),pool={...plan.owned},missing=[],craftable=[];
      const groups=guide.finalComp.flatMap(u=>u.items.flatMap(api=>{
        const item=Academy.itemMap.get(api);if(Academy.itemInfo(item)?.type!=='emblems')return [];
        const alternatives=[item,...(guide.altBuilds||[]).filter(a=>a.apiName===u.apiName).flatMap(a=>a.items.map(api=>Academy.itemMap.get(api))).filter(id=>Academy.itemInfo(id)?.type==='emblems')];
        return [{item,alternatives:[...new Set(alternatives)]}];
      }));
      const gate=Academy.gate(guide),required=gate?.type==='emblem'?Academy.itemMap.get(gate.id):null;
      const validItem=gate?.type==='item'||gate?.type==='emblem';
      const gatedItem=validItem&&Academy.itemMap.get(gate.id);
      const ownedItem=!!gatedItem&&bank.includes(gatedItem);
      const missingGate=validItem&&!ownedItem;
      if(required&&!groups.some(g=>g.item===required))groups.unshift({item:required,alternatives:[required]});
      for(const group of groups){
        const at=bank.findIndex(id=>group.alternatives.includes(id));if(at>=0){bank.splice(at,1);continue;}
        const can=group.alternatives.find(id=>byId[id]?.recipe.length===2&&OfflineTracker.canCraft(pool,byId[id]));
        if(can){for(const c of byId[can].recipe)pool[c]--;craftable.push(can);}else missing.push(group.item);
      }
      const augment=gate?.type==='augment'&&!this.heldAugments(plan).includes(gate.id)?gate.id:'';
      const gateName=gate?.type==='augment'?this.augment(gate.id)?.name||gate.id:
        Academy.snapshot.items.find(i=>i.apiName===gate?.id)?.name||gate?.id;
      const conditional=academyTier(guide.tier).conditional;
      const unlocked=conditional&&!!gate&&!missingGate&&!augment;
      const gateReason=missingGate&&gate.type==='emblem'?'Only play with '+gateName.replace(/ Emblem$/,' emblem'):
        missingGate||augment?'Requires '+gateName:conditional&&!gate?'Situational · requirement unavailable':'';
      return {missingEmblems:missing,craftableEmblems:craftable,missingAugment:augment,gateReason,
        unlockReason:unlocked?'Unlocked by '+gateName:'',unlocked,
        blocked:!!augment||missingGate||!!conditional&&!gate,requirementPenalty:Math.min(60,missing.length*24)+(augment?40:0)};
    },
    execution(plan,guide){
      const owned=new Map(this.units(plan).map(u=>[u.apiName,u.stars]));
      const core=guide.finalComp.filter(u=>u.apiName===guide.mainChampion?.apiName||u.items.length>=2).sort((a,b)=>Number(b.apiName===guide.mainChampion?.apiName)-Number(a.apiName===guide.mainChampion?.apiName)).slice(0,3);
      const missingCore=[];let executionPenalty=0;
      for(const target of core){
        const c=Academy.snapshot.champions.find(c=>c.apiName===target.apiName);if(!c)continue;
        const stars=owned.get(c.apiName)||0,targetStars=target.stars||1;
        if(stars>=targetStars)continue;
        missingCore.push({...c,stars,targetStars});
        executionPenalty+=stars===0?(c.cost>=5?8:c.cost===4?5:targetStars===3?4:1):targetStars===3?(stars===2?1.5:3):1;
      }
      // Sparse item entry does not establish that the whole future board is missing.
      const boardCoverage=Math.min(1,owned.size/4);
      return {missingCore,executionPenalty:Math.round(Math.min(18,executionPenalty)*boardCoverage*100)/100};
    },
    evaluate(plan,guide){
      const build=Academy.build(guide),remaining=build.entries.map((e,n)=>({...e,priority:n}));
      const matched=[],unmatched=[],specialMatches=[],unknownSpecial=[],placements=[],slots=new Map(),earlyMatches=[];let itemScore=0;
      const completed=plan.queue.filter(q=>q.done),unplaced=[];
      const emblemIds = new Set(Academy.snapshot.items.filter(item=>item.type==='emblems').map(item=>item.apiName));
      const ownedEmblems = new Map();
      for (const q of completed) {
        const apiName = Academy.itemInfo(q.item)?.apiName;
        if (emblemIds.has(apiName) && !ownedEmblems.has(q.item)) {
          ownedEmblems.set(q.item, Academy.emblemHolders(guide, apiName, emblemIds));
        }
      }
      let primaryEmblemScore = 0, flexEmblemScore = 0;
      // An explicitly equipped pair of gloves fills the holder before any
      // suggested destination is chosen, even if the guide wants other items.
      const gloves=completed.filter(q=>q.champion&&this.slotCost(q.item)===3);
      const full=new Set(gloves.map(q=>q.champion));
      for(const q of [...gloves,...completed.filter(q=>!gloves.includes(q))]){
        const fixed=gloves.includes(q)?q.champion:'';
        const hasRoom=e=>fixed?e.champion===fixed:!full.has(e.champion);

        const info=Academy.itemInfo(q.item),at=remaining.findIndex(e=>hasRoom(e)&&Academy.itemMatches(e.item,q.item)&&(slots.get(e.champion)||0)+this.slotCost(q.item)<=3&&(!info?.unique||!placements.some(p=>p.champion===e.champion&&p.item===q.item)));
        if(at<0){if(!fixed)unplaced.push(q);else unknownSpecial.push(q.item);continue;}
        const e=remaining.splice(at,1)[0];matched.push(q.item);
        if(ownedEmblems.has(q.item))primaryEmblemScore+=40;
        else itemScore+=e.priority<3?24:18;
        placements.push({uid:q.uid,champion:e.champion,item:q.item});slots.set(e.champion,(slots.get(e.champion)||0)+this.slotCost(q.item));
        if(q.item!==e.item){itemScore+=6;specialMatches.push({item:q.item,champion:e.champion,source:'Radiant upgrade',base:e.item});}
      }
      for(const name of full)slots.set(name,3);
      for(let n=remaining.length-1;n>=0;n--)if((slots.get(remaining[n].champion)||0)>=3)remaining.splice(n,1);
      const earlyPool=(guide.earlyComp||[]).flatMap(u=>u.items.map(api=>({item:Academy.itemMap.get(api),apiName:u.apiName})));
      for(const q of unplaced){
        const info=Academy.itemInfo(q.item),carrier=this.specialCarrier(plan,guide,q.item,slots,placements);
        if(carrier){
          if(ownedEmblems.has(q.item)) {
            if(ownedEmblems.get(q.item).some(holder=>holder.apiName===carrier.apiName&&holder.use!=='flex')) primaryEmblemScore+=32;
            else flexEmblemScore+=carrier.points;
          } else itemScore+=carrier.points;
          slots.set(carrier.champion,(slots.get(carrier.champion)||0)+this.slotCost(q.item));placements.push({uid:q.uid,champion:carrier.champion,item:q.item});specialMatches.push({item:q.item,...carrier});
          // Keep the fit estimate within three item slots. An alternate occupies
          // a lower-priority slot; it is not a fourth item on top of the baseline.
          for(let n=0;n<this.slotCost(q.item);n++){const at=remaining.map(e=>e.champion).lastIndexOf(carrier.champion);if(at>=0)remaining.splice(at,1);}
          continue;
        }
        const at=earlyPool.findIndex(e=>Academy.itemMatches(e.item,q.item)&&!guide.finalComp.some(u=>u.apiName===e.apiName));
        if(at>=0){
          const e=earlyPool.splice(at,1)[0],champion=Academy.snapshot.champions.find(c=>c.apiName===e.apiName)?.name;
          earlyMatches.push({item:q.item,champion});
          if(ownedEmblems.has(q.item))flexEmblemScore+=10;
          else itemScore+=10;
          continue;
        }
        if(!info||info.type==='craftables')unmatched.push(q.item);else unknownSpecial.push(q.item);
      }
      const featured=Academy.itemMap.get(guide.mainItem?.apiName),featuredOwned=featured&&completed.some(q=>Academy.itemMatches(featured,q.item));
      // This is a comp-specific Academy endorsement, not a generic trait guess.
      const featuredEmblem = featuredOwned && ownedEmblems.has(featured);
      if(featuredEmblem)primaryEmblemScore+=12;
      else if(featuredOwned)itemScore+=12;
      const primaryEmblem = !!featuredEmblem || [...ownedEmblems.values()].some(holders=>holders.some(holder=>holder.use!=='flex'));
      const emblemBonus = Math.min(primaryEmblemCap, primaryEmblemScore) + Math.min(flexEmblemCap, flexEmblemScore);
      const appliedEmblemBonus = Math.min(emblemBonus, Math.max(0, 96-itemScore));
      itemScore+=emblemBonus;
      // Carry an evidenced full combination into both scoring and selection.
      const {DecisionPlanner}=model;
      if(DecisionPlanner)for(const name of new Set(placements.map(p=>p.champion))){
        const equipped=placements.filter(p=>p.champion===name).map(p=>p.item),targets=remaining.filter(e=>e.champion===name);
        const base=build.entries.filter(e=>e.champion===name).map(e=>e.item);
        if(DecisionPlanner.subtract(base,equipped)!==null)continue;
        const virtual={...plan,activeComp:{id:guide.id,guide},queue:[...placements.filter(p=>p.champion===name).map(p=>({...p,done:true})),...targets.map(e=>({...e,done:false}))]};
        const choice=DecisionPlanner.builds(virtual,name)[0];if(!choice)continue;
        const at=remaining.findIndex(e=>e.champion===name),rest=remaining.filter(e=>e.champion!==name);
        rest.splice(at<0?rest.length:at,0,...choice.remaining.map(item=>({item,champion:name,planSource:'meta',sourceComp:guide.title})));
        remaining.splice(0,remaining.length,...rest);
      }
      const componentFit=this.componentFit(plan,remaining),{used,ready}=componentFit,componentScore=componentFit.score;
      const heldAugments=this.heldAugments(plan);
      const heldContext=heldAugments.length&&augmentFit.context(plan,guide,remaining,[...placements,...earlyMatches].map(p=>p.item));
      const augmentMatches=heldAugments.map(id=>{
        const augment=this.augment(id);
        const match=augmentFit.score(augment||{apiName:id},guide,heldContext);
        // A held Academy recommendation is a stronger commitment signal than an offer.
        if(match.academy)match.points+=10;
        return {id,name:augment?.name||id,...match};
      });
      const requirements=this.requirements(plan,guide);
      const board=this.boardFit(plan,guide),execution=this.execution(plan,guide);
      const names=ids=>[...new Set(ids.map(id=>byId[id]?.name||id))].join(', ');
      const unitNames=[...board.keepers,...board.early,...board.bridges].map(u=>`${u.name} ${u.stars}★`).join(', ');
      const itemNames=names([...matched,...specialMatches.map(m=>m.item),...earlyMatches.map(m=>m.item),...(featuredOwned?[featured]:[])]);
      const ownedReasons=[
        {points:Math.min(96,itemScore),text:'Completed items'+(itemNames?' · '+itemNames:'')+(appliedEmblemBonus?` · +${appliedEmblemBonus} emblem fit`:'')},
        {points:board.unitScore,text:'Champions owned'+(unitNames?' · '+unitNames:'')},
        {points:Math.min(36,componentScore),text:'Loose components'+(used.length?' · '+names(used):'')},
        ...augmentMatches.map(a=>({points:a.points,text:`Augment: ${a.name} — ${a.academy?'':'Rules-based fit · '}${a.text}${a.detail?' · '+a.detail:''}`}))
      ];
      const reasons=[...ownedReasons,...[
        {points:-Math.min(18,unmatched.length*6),text:'Off-plan items: '+names(unmatched)},
        {points:-requirements.requirementPenalty,text:[requirements.gateReason,requirements.missingEmblems.length?'Missing emblems: '+names(requirements.missingEmblems):''].filter(Boolean).join(' · ')},
        {points:-execution.executionPenalty,text:'Missing core units or upgrades: '+execution.missingCore.map(u=>u.name).join(', ')}
      ].filter(reason=>reason.points)];
      if(heldAugments.length&&!augmentFit.hasRecommendations(guide))reasons.push({points:0,text:'No Academy augment data for this comp — scored from item, economy and combat rules.'});
      if(requirements.unlockReason)reasons.push({points:0,text:requirements.unlockReason});
      const fitScore=Number(reasons.reduce((sum,reason)=>sum+reason.points,0).toFixed(2));
      return {guide,build,remaining,placements,matched,unmatched,used,ready,augmentMatches,specialMatches,unknownSpecial,earlyMatches,featuredOwned:featuredOwned?featured:null,...board,...requirements,...execution,
        fitScore,componentScore,itemScore,emblemBonus,primaryEmblem,reasons,selectable:!!build.entries.length&&!build.missing.length};
    },
    tierRank(tier){return academyTier(tier).rank;},
    signalCount(plan){
      return this.units(plan).length+plan.queue.filter(q=>q.done&&byId[q.item]).length+
        this.heldAugments(plan).filter(id=>this.augment(id)).length+
        componentOrder.reduce((sum,id)=>sum+Math.max(0,Number(plan.owned[id])||0),0);
    },
    alternative(plan){
      const activeId=plan.activeComp?.id||plan.activeComp?.guide?.id;
      if(!activeId)return;
      const rows=this.ranked(plan);
      const active=rows.find(row=>row.guide.id===activeId);
      return rows.find(row=>row.guide.id!==activeId&&!row.blocked&&(row.unlocked||row.fitScore>0)&&
        (!active||active.blocked||row.fitScore>active.fitScore));
    },
    recommendations(plan){
      const rows=this.ranked(plan);
      const highest=Academy.isCurrent()?Academy.snapshot.guides.map(g=>g.tier).filter(tier=>['S','A','B'].includes(tier)).sort((a,b)=>this.tierRank(a)-this.tierRank(b))[0]:null;
      const tierNotice=highest&&highest!=='S'?`No S-tier comp in this snapshot — top band is ${academyTier(highest).label}`:'';
      return {rows,tierNotice,notice:rows.length?'':Academy.isCurrent()?'Not enough to recommend yet — add units/items/augment':'Not enough current info to recommend a comp.',
        guidance:rows.length?[]:[
          'Start with upgraded units and a frontline that can protect your carry.',
          'Record completed items and loose components to see which builds can use them.',
          'Add your first augment after choosing it to check for a more specific direction.'
        ]};
    },
    ranked(plan,{allowSparse=false}={}){
      if(!Academy.isCurrent())return [];
      const rows=Academy.snapshot.guides.filter(g=>['S','A','B','X'].includes(g.tier))
        .map(g=>this.evaluate(plan,g)).filter(r=>r.selectable);
      if(!allowSparse&&!rows.some(r=>r.unlocked||!r.blocked&&(r.primaryEmblem||r.augmentMatches.some(a=>a.academy||a.recommended)))&&
        (this.signalCount(plan)<2||!rows.some(r=>!r.blocked&&r.fitScore>0)))return [];
      const rankable=rows.filter(row=>!row.blocked).length;
      return rows.filter(row=>row.guide.tier!=='X'||!row.blocked||rankable>=3)
        .map(row=>{
          const bonus=tierBonus[row.unlocked?'A':row.guide.tier] ?? 0;
          const rankGroup=row.blocked?2:row.primaryEmblem?0:1;
          return {...row, tierBonus:bonus, rankGroup, effectiveScore:Number((row.fitScore+bonus).toFixed(2))};
        })
        // Higher fit wins an exact tie, so an adjacent tier yields at 12 points.
        .sort((a,b)=>a.rankGroup-b.rankGroup||b.effectiveScore-a.effectiveScore||
          b.fitScore-a.fitScore||a.guide.title.localeCompare(b.guide.title)||a.guide.id.localeCompare(b.guide.id));
    },
    componentFit(plan,entries){
      let beam=[{pool:{...plan.owned},score:0,used:[],ready:[]}];
      for(const [n,e] of entries.entries()){
        const recipe=byId[e.item]?.recipe||[];if(recipe.length!==2)continue;
        const next=[];for(const s of beam)for(let mask=0;mask<4;mask++){
          const pool={...s.pool},used=[],weight=Math.max(1,4-n*.5);let valid=true;
          for(let k=0;k<2;k++)if(mask&(1<<k)){const c=recipe[k];if(!(pool[c]>0)){valid=false;break;}pool[c]--;used.push(c);}
          if(valid)next.push({pool,score:s.score+weight*used.length+(used.length===2?2:0),used:[...s.used,...used],ready:used.length===2?[...s.ready,e.item]:s.ready});
        }
        const seen=new Set();beam=next.sort((a,b)=>b.score-a.score||b.used.length-a.used.length||b.ready.length-a.ready.length).filter(s=>{const key=componentOrder.map(c=>s.pool[c]||0).join(',');if(seen.has(key))return false;seen.add(key);return true;}).slice(0,40);
      }return beam[0];
    },
    choose(plan,id,{alreadyPinned=false}={}){
      if(!Academy.isCurrent())throw new Error('Refresh live data to choose a current comp.');
      const guide=Academy.snapshot.guides.find(g=>g.id===id);if(!guide)throw new Error('This comp is no longer available.');
      const fit=this.evaluate(plan,guide);if(!fit.selectable)throw new Error('This guide’s items are not available yet.');
      if(fit.blocked&&!alreadyPinned)throw new Error(fit.gateReason);
      // Preserve every physical item, and import the remaining variant scored in
      // discovery. Empty holder fields adopt the suggested destination.
      for(const p of fit.placements){const q=plan.queue.find(q=>q.uid===p.uid);if(q&&!q.champion)q.champion=p.champion;}
      const completed=plan.queue.filter(q=>q.done);
      plan.queue=[...completed,...fit.remaining.map((e,n)=>({...e,uid:crypto.randomUUID(),recommendedOrder:n,done:false,used:{},usedSources:{},academyItem:e.item,planSource:e.planSource||'academy'}))];
      plan.pivotIntents={};plan.activeComp={guide:Academy.cleanGuide(guide),id:guide.id,title:guide.title,code:'',patch:Academy.snapshot.patch,itemPriority:Academy.priorities(guide)};
      return {pending:fit.remaining.length,covered:fit.placements.length};
    }
  };
};

},
"./decision-planner": (module, require) => {
'use strict';

module.exports = function createDecisionPlanner({Academy, MetaBuilds, PlanAdvisor, CompFinder, OfflineTracker, Tracker, QueueOrder, LootTracker, DATA, byId, componentOrder}) {
  /* Bounded whole-bench search. Scores are local fit utilities, never win odds.
     Academy remains the baseline; only evidenced, compatible Meta S/A alternatives
     can change a named champion's remaining build. All writes are explicit. */
  return {
    same:(a,b)=>Academy.normalizeName(a||'')===Academy.normalizeName(b||''),
    copies:(ids,id)=>ids.filter(x=>x===id).length,
    pending(plan,name){return plan.queue.filter(q=>!q.done&&this.same(q.champion,name));},
    equipped(plan,name){return PlanAdvisor.equipped(plan,name).map(q=>q.item);},
    subtract(ids,owned){const out=[...ids];for(const id of owned){let at=out.indexOf(id);if(at<0)at=out.findIndex(x=>Academy.itemMatches(x,id));if(at<0)return null;out.splice(at,1);}return out;},
    commitments(plan,name){const pending=this.pending(plan,name).map(q=>q.item);return (plan.pivotIntents?.[Academy.normalizeName(name)]||[]).filter(id=>pending.includes(id));},
    missing(ids,pool){let n=0;pool={...pool};for(const id of ids)for(const c of byId[id].recipe){if(pool[c]>0)pool[c]--;else n++;}return n;},
    builds(plan,name,{item='',allowSpecial=false,keepIntents=true}={}){
      const data=MetaBuilds.dataFor({champion:name}),unit=MetaBuilds.champion(name);
      if(!unit||data?.unit!==unit.apiName||!MetaBuilds.isCompatible(data))return [];
      const equipped=this.equipped(plan,name),pending=this.pending(plan,name).map(q=>q.item),intents=keepIntents?this.commitments(plan,name):[];
      const seen=new Set(),result=[];
      for(const b of data.builds){
        if(!['S','A'].includes(b.tier)||b.games<100)continue;
        const ids=b.items.map(id=>Academy.itemMap.get(id));if(ids.some(id=>!byId[id]))continue;
        if(ids.reduce((n,id)=>n+CompFinder.slotCost(id),0)>3)continue;
        const rest=this.subtract(ids,equipped);if(!rest||!rest.length||!MetaBuilds.fits(rest,intents)||item&&!rest.includes(item))continue;
        if(rest.some(id=>byId[id].recipe.length!==2&&!(allowSpecial&&id===item)))continue;
        const key=[...ids].sort().join('|');if(seen.has(key))continue;seen.add(key);
        const pool=[...pending];let retained=0;for(const id of rest){const at=pool.indexOf(id);if(at>=0){pool.splice(at,1);retained++;}}
        result.push({...b,items:ids,remaining:rest,equipped,champion:name,source:'meta',updated:data.updated,retained,missing:this.missing(rest,plan.owned)});
      }
      // Keep evidence important without making every tiny statistical difference
      // more important than several missing components or an existing plan.
      const urgent=plan.tempo==='urgent';
      const utility=b=>({S:12,A:9}[b.tier])+Math.max(-1,Math.min(1,b.score))*4+b.retained*1.8-b.missing*(urgent?2.2:.65);
      return result.sort((a,b)=>utility(b)-utility(a)||b.games-a.games||a.items.join().localeCompare(b.items.join()));
    },
    pivot(plan,name,id){
      if(!byId[id])return null;
      // The newly selected item is an additional commitment beside equipment.
      // Existing unfinished intentions may be replaced by this explicit pivot.
      return this.builds(plan,name,{item:id,allowSpecial:true,keepIntents:false})[0]||null;
    },
    applyBuild(plan,choice){
      const pending=this.pending(plan,choice.champion),pool=[...pending],replacements=choice.remaining.map(id=>{
        const at=pool.findIndex(q=>q.item===id),old=at>=0?pool.splice(at,1)[0]:null;
        return old?{...old,planSource:choice.source==='academy'?'academy':'meta'}:{uid:crypto.randomUUID(),item:id,champion:choice.champion,done:false,used:{},usedSources:{},planSource:choice.source==='academy'?'academy':'meta',sourceComp:plan.activeComp?.title||''};
      });
      QueueOrder.inherit(plan,pending,replacements);
      const oldIds=new Set(pending.map(q=>q.uid)),at=plan.queue.findIndex(q=>oldIds.has(q.uid));
      plan.queue=plan.queue.filter(q=>!oldIds.has(q.uid));plan.queue.splice(at<0?plan.queue.length:at,0,...replacements);
    },
    applyPivot(plan,name,id,mode='plan'){
      const choice=this.pivot(plan,name,id);if(!choice)return false;
      if(mode==='craft'&&!OfflineTracker.canCraft(plan.owned,byId[id]))return false;
      const owned=mode==='owned'?plan.queue.find(q=>q.done&&q.item===id&&!q.champion):null;
      if(mode==='owned'&&!owned)return false;
      this.applyBuild(plan,choice);
      const q=this.pending(plan,name).find(q=>q.item===id);if(!q)return false;
      if(mode==='craft')Tracker.complete(plan,q,byId[id]);
      if(mode==='owned'){owned.champion=name;plan.queue=plan.queue.filter(x=>x.uid!==q.uid);}
      plan.pivotIntents||={};plan.pivotIntents[Academy.normalizeName(name)]=mode==='plan'?[id]:[];
      return true;
    },
    groups(plan){
      const pending=plan.queue.filter(q=>!q.done),names=[...new Set(pending.map(q=>q.champion).filter(Boolean))],groups=[];
      for(const name of names){
        const targets=this.pending(plan,name),equipped=this.equipped(plan,name),intents=this.commitments(plan,name);
        const remaining=targets.map(q=>q.item),baseline={champion:name,source:'academy',remaining,equipped,items:[...equipped,...remaining],score:0};
        const baseOptions=baseline.items.reduce((n,id)=>n+CompFinder.slotCost(id),0)<=3?[baseline]:[];
        const options=[...baseOptions,...this.builds(plan,name).slice(0,6)].filter(b=>MetaBuilds.fits(b.remaining,intents));
        const seen=new Set();groups.push({name,rank:pending.indexOf(targets[0]),targets,options:options.filter(b=>{const key=[...b.remaining].sort().join('|');if(seen.has(key))return false;seen.add(key);return true;})});
      }
      for(const q of pending.filter(q=>!q.champion))groups.push({name:'',rank:pending.indexOf(q),targets:[q],options:[{champion:'',uid:q.uid,source:'academy',remaining:[q.item],equipped:[],items:[q.item]}]});
      return groups.sort((a,b)=>a.rank-b.rank);
    },
    solve(plan,groups=this.groups(plan)){
      const urgent=plan.tempo==='urgent';let beam=[{pool:{...plan.owned},score:0,actions:[],count:0}];
      for(const group of groups){
        const variants=[];
        for(const b of group.options){
          // Only the first six targets are searched for malformed/oversized manual
          // champion plans. Normal champion builds contain at most three items.
          const ready=b.remaining.map((id,index)=>({id,index})).filter(x=>OfflineTracker.canCraft(plan.owned,byId[x.id])).slice(0,6);
          for(let mask=1;mask<(1<<ready.length);mask++){
            const crafts=ready.filter((x,n)=>mask&(1<<n)).map(x=>x.id),need={};for(const id of crafts)for(const c of byId[id].recipe)need[c]=(need[c]||0)+1;
            if(Object.entries(need).some(([c,n])=>n>(plan.owned[c]||0)))continue;
            const targetPool=group.targets.map(q=>q.item);let matching=0;
            for(const id of crafts){const at=targetPool.indexOf(id);if(at>=0){matching++;targetPool.splice(at,1);}}
            const score=crafts.length*(urgent?42:28)+crafts.length*Math.max(1,12-group.rank)+matching*4-(b.source==='meta'?(urgent?2:8):0)+Math.max(0,Math.min(2,(b.score||0)*2));
            variants.push({choice:b,crafts,need,score});
          }
        }
        const next=[...beam];for(const s of beam)for(const v of variants){
          if(Object.entries(v.need).some(([c,n])=>n>(s.pool[c]||0)))continue;
          const pool={...s.pool};for(const [c,n]of Object.entries(v.need))pool[c]-=n;
          next.push({pool,score:s.score+v.score,actions:[...s.actions,{choice:v.choice,crafts:v.crafts}],count:s.count+v.crafts.length});
        }
        const seen=new Set();beam=next.sort((a,b)=>b.score-a.score||b.count-a.count).filter(s=>{const key=componentOrder.map(c=>s.pool[c]||0).join(',');if(seen.has(key))return false;seen.add(key);return true;}).slice(0,64);
      }
      return beam[0];
    },
    execute(plan,result){
      // Validate the complete transaction against current inventory before writes.
      const copy=JSON.parse(JSON.stringify(plan));
      for(const action of result.actions){
        const b=action.choice;if(b.champion&&b.source==='meta')this.applyBuild(copy,b);
        for(const id of action.crafts){
          const q=copy.queue.find(q=>!q.done&&q.item===id&&(b.uid?q.uid===b.uid:this.same(q.champion,b.champion)));
          if(!q||!Academy.canEquip(copy,q.champion,id)||!OfflineTracker.canCraft(copy.owned,byId[id]))return false;
          Tracker.complete(copy,q,byId[id]);
        }
      }
      Object.assign(plan,copy);return true;
    },
    carouselTargets(plan){
      const allocation=Tracker.allocate(plan,DATA.items),planned={},pivots={};
      const add=(map,id,target)=>{(map[id]||=[]).push(target);};
      for(const q of allocation.rows){
        for(const id of new Set(q.slots.filter(s=>!s.have).map(s=>s.id)))
          add(planned,id,{item:q.item,champion:q.champion||'',uid:q.uid,source:'planned',rank:q.rank});
      }
      const names=[...new Set(allocation.rows.map(q=>q.champion).filter(Boolean))];
      for(const name of names){
        const pending=this.pending(plan,name).map(q=>q.item),candidates={};
        // Carousel discovery uses every eligible build, not the crafting beam's
        // six-option budget. Completed copies are subtracted by builds().
        for(const b of this.builds(plan,name)){
          const existing=[...pending],kept=[],changed=[];
          for(const item of b.remaining){const at=existing.indexOf(item);if(at>=0){existing.splice(at,1);kept.push(item);}else changed.push(item);}
          if(!changed.length)continue;
          const pool={...plan.owned};
          // Reserve components for retained targets before allocating alternatives.
          for(const item of kept)for(const id of byId[item].recipe)if(pool[id]>0)pool[id]--;
          const perBuild={};
          for(const item of changed){
            const missing=[];for(const id of byId[item].recipe){if(pool[id]>0)pool[id]--;else missing.push(id);}
            for(const id of new Set(missing)){
              const key=id+'|'+item;
              if(perBuild[key])perBuild[key].copies++;
              else perBuild[key]={id,item,champion:name,source:'pivot',tier:b.tier,score:b.score,games:b.games,missing:b.missing,build:b.items,copies:1};
            }
          }
          for(const target of Object.values(perBuild))add(candidates,target.id,target);
        }
        for(const [id,options] of Object.entries(candidates)){
          options.sort((a,b)=>'SA'.indexOf(a.tier)-'SA'.indexOf(b.tier)||b.score-a.score||a.missing-b.missing||b.games-a.games);
          const tier=options[0].tier,seen=new Set();
          // If this component can advance a compatible S build, do not present an
          // A build as the preferred route for the same champion.
          for(const target of options){if(target.tier!==tier||seen.has(target.item))continue;seen.add(target.item);add(pivots,id,target);}
        }
      }
      for(const options of Object.values(pivots))options.sort((a,b)=>'SA'.indexOf(a.tier)-'SA'.indexOf(b.tier)||b.score-a.score||a.missing-b.missing||b.games-a.games);
      return {allocation,planned,pivots};
    },
    carousel(plan,groups=this.groups(plan)){
      const {allocation,planned,pivots}=this.carouselTargets(plan),needs=allocation.needs;
      if(!allocation.rows.length)return this.discovery(plan);
      // Planned priorities must be scored exclusively against the current queue.
      // A craftable alternative must not boost a planned component's rank.
      const baselineGroups=groups.map(g=>({...g,options:g.options.filter(option=>option.source==='academy')}));
      const order=Academy.itemizationOrder(Academy.currentGuide(plan)),holderRanks=new Map(order.flatMap((names,n)=>names.map(name=>[Academy.normalizeName(name),n])));
      const rawRank=name=>order.length?(holderRanks.get(Academy.normalizeName(name||''))??order.length):0;
      // An explicit user reorder can promote another recipient group. Otherwise
      // the guide's stated carry/tank/support sequence outranks a ready craft.
      const pending=QueueOrder.pending(plan),recommended=QueueOrder.recommended(plan);
      const custom=pending.some((q,n)=>q.uid!==recommended[n]?.uid),groupRanks=new Map();
      if(order.length&&custom)for(const q of pending){const rank=rawRank(q.champion);if(!groupRanks.has(rank))groupRanks.set(rank,groupRanks.size);}
      const holderRank=name=>groupRanks.size?(groupRanks.get(rawRank(name))??groupRanks.size):rawRank(name);
      const evaluations=new Map();
      const baselineFor=rank=>{
        if(!evaluations.has(rank)){const eligible=order.length?baselineGroups.filter(g=>holderRank(g.name)<=rank):baselineGroups;evaluations.set(rank,{groups:eligible,base:this.solve(plan,eligible)});}
        return evaluations.get(rank);
      };
      return componentOrder.filter((id,n)=>n<8||needs[id]||pivots[id]?.length).map(id=>{
        const targets=(planned[id]||[]).slice().sort((a,b)=>holderRank(a.champion)-holderRank(b.champion)||a.rank-b.rank),alternatives=pivots[id]||[],baseline=needs[id],priority=Academy.componentPreference(plan,id);
        const carrierRank=targets.length?holderRank(targets[0].champion):Infinity;
        let gain=0,score=0,best={actions:[]};
        if(baseline){
          const after={...plan,owned:{...plan.owned,[id]:(plan.owned[id]||0)+1}};
          const context=baselineFor(carrierRank);
          best=this.solve(after,context.groups);gain=best.score-context.base.score;
          const reach=targets.reduce((sum,t)=>sum+3*Math.max(1,6-t.rank),0);
          score=gain+Math.min(20,reach)+3-(Number.isFinite(priority)?Math.min(priority,20)*.15:0);
        }else if(alternatives.length){
          const b=alternatives[0];score=(b.tier==='S'?20:10)+Math.max(0,Math.min(2,b.score))-Math.min(6,b.missing)*.1;
        }
        return {id,score,gain,best,carrierRank,pivot:!!alternatives.length,pivotTier:alternatives[0]?.tier||'',targets,pivotTargets:alternatives,count:baseline?.count||0,rank:baseline?.rank??99,items:baseline?.items||[],finishes:targets};
      }).sort((a,b)=>Number(b.count>0)-Number(a.count>0)||Number(plan.pins.includes(b.id))-Number(plan.pins.includes(a.id))||b.count-a.count||(a.count&&b.count?a.carrierRank-b.carrierRank:0)||b.score-a.score||LootTracker.compare(plan,a.id,b.id)||componentOrder.indexOf(a.id)-componentOrder.indexOf(b.id));
    },
    discovery(plan){
      const candidates=CompFinder.ranked(plan,{allowSparse:true}).filter(r=>!r.blocked).slice(0,8);
      return componentOrder.slice(0,8).map(id=>{
        let score=0;const items=new Set(),routes=[];
        for(const r of candidates){
          const pending=r.remaining||r.build.entries,pool={...plan.owned};let best=0;
          for(const e of pending.slice(0,6)){
            const recipe=byId[e.item]?.recipe||[];if(!recipe.includes(id))continue;
            const need=OfflineTracker.recipeCounts(byId[e.item]);if((need[id]||0)<=(pool[id]||0))continue;
            const after={...pool,[id]:(pool[id]||0)+1},ready=OfflineTracker.canCraft(after,byId[e.item]);
            const value=ready?6:1;best=Math.max(best,value);items.add(e.item);
          }
          if(best){score+=best*(1+Math.max(0,r.fitScore)/100);routes.push(r.guide.title);}
        }
        return {id,score,gain:0,count:0,rank:99,items:[],routes,discovery:true,targets:[...items].map(item=>({item,source:'discovery'})),pivotTargets:[],finishes:[...items].map(item=>({item})),best:{actions:[]}};
      }).sort((a,b)=>Number(plan.pins.includes(b.id))-Number(plan.pins.includes(a.id))||b.score-a.score||LootTracker.compare(plan,a.id,b.id)||componentOrder.indexOf(a.id)-componentOrder.indexOf(b.id));
    },
    anvil(plan,type='ornns'){
      if(type==='components')return this.carousel(plan).filter(r=>componentOrder.slice(0,8).includes(r.id)).map(r=>({...r,item:byId[r.id],component:true,champion:'',reason:r.count?r.count+' still needed for your queue':r.discovery?'Flexible component':r.pivot?'Pivot item':'Not needed'}));
      const guide=Academy.currentGuide(plan),ranked=guide?[]:CompFinder.ranked(plan,{allowSparse:true}).filter(r=>!r.blocked).slice(0,8);
      const guides=guide?[guide]:ranked.map(r=>r.guide),names=[...new Set(guides.flatMap(g=>g.finalComp.map(u=>Academy.snapshot.champions.find(c=>c.apiName===u.apiName)?.name)).filter(Boolean))];
      const bases=new Map(guides.map(g=>[g.id,Academy.build(g).entries]));
      return CompFinder.ownedCatalog().filter(i=>i.type===type).map(item=>{
        let best={score:0,champion:'',reason:'No supported match',guide:null};
        for(const g of guides){
          for(const u of g.finalComp){
            const name=Academy.snapshot.champions.find(c=>c.apiName===u.apiName)?.name;if(!name)continue;
            const eq=guide?this.equipped(plan,name):[];
            if(eq.reduce((n,id)=>n+CompFinder.slotCost(id),0)+CompFinder.slotCost(item.id)>3||item.unique&&eq.includes(item.id)||item.type==='emblems'&&item.trait&&(MetaBuilds.champion(name)?.traitKeys||[]).includes(item.trait))continue;
            const targets=bases.get(g.id).filter(e=>this.same(e.champion,name));
            const exact=targets.some(e=>Academy.itemMatches(e.item,item.id));
            const alt=(g.altBuilds||[]).some(a=>a.apiName===u.apiName&&a.items.some(api=>Academy.itemMatches(Academy.itemMap.get(api),item.id)));
            const endorsed=item.recommendedChampions?.includes(u.apiName);
            let score=exact?55:alt?47:endorsed?32:0,reason=exact?'Academy target':alt?'Academy alternate':endorsed?'Academy item guide':'No supported match';
            if(!score)continue;
            if(!guide){const fit=ranked.find(r=>r.guide.id===g.id);score+=Math.max(-15,Math.min(20,(fit?.fitScore||0)/4));}
            if(u.apiName===g.mainChampion?.apiName)score+=3;
            if(score>best.score)best={score,champion:name,reason,guide:g};
          }
        }
        if(guide)for(const name of names){const b=this.pivot(plan,name,item.id);if(b){const score=(b.tier==='S'?62:53)+Math.min(3,b.score)+b.retained; if(score>best.score)best={score,champion:name,reason:'MetaTFT '+b.tier+' combination',guide,build:b};}}
        return {item,...best};
      }).sort((a,b)=>b.score-a.score||a.item.name.localeCompare(b.item.name));
    },
    receiveAnvil(plan,row){
      if(row.component&&componentOrder.slice(0,8).includes(row.item.id)){LootTracker.gain(plan,row.item.id,'other');return;}
      const id=row.item.id,name=row.champion||'';
      // Endorsements are suggestions for holders, not fabricated equipment.
      // Reuse an exact target when possible; otherwise leave the receipt unassigned.
      const target=plan.queue.find(q=>!q.done&&q.item===id&&(!name||this.same(q.champion,name))&&Academy.canEquip(plan,q.champion,id));
      if(target)OfflineTracker.receive(plan,target);
      else plan.queue.push({uid:crypto.randomUUID(),item:id,done:true,received:true,used:{},usedSources:{},champion:''});
    }
  };
};

},
"./emblem-explorer": (module, require) => {
'use strict';

const minimumSamples = 100;

module.exports = function createEmblemExplorer({Academy, academyTier}) {
  const guideOrder = (a,b) => academyTier(a.tier).rank-academyTier(b.tier).rank || a.title.localeCompare(b.title);
  const holderOrder = ['final', 'alternate', 'flex'];
  return {
    minimumSamples,
    catalog() {
      const groups = new Map();
      const emblems = Academy.snapshot.items.filter(item=>item.type==='emblems' && Academy.itemMap.has(item.apiName))
        .sort((a,b)=>a.name.localeCompare(b.name) || a.apiName.localeCompare(b.apiName));
      for (const item of emblems) {
        // The augment version of Flora Fatalis grants the same trait.
        const id = item.trait || item.apiName;
        if (!groups.has(id)) groups.set(id, {...item, apiNames:new Set()});
        groups.get(id).apiNames.add(item.apiName);
      }
      return [...groups.values()];
    },
    academyRoutes(emblem) {
      if (!Academy.isCurrent()) return [];
      const catalog = this.catalog();
      const aliases = catalog.find(item=>item.apiNames.has(emblem))?.apiNames || new Set([emblem]);
      const otherEmblems = new Set(catalog.flatMap(item=>[...item.apiNames]).filter(id=>!aliases.has(id)));
      const names = new Map(Academy.snapshot.champions.map(unit=>[unit.apiName, unit.name]));
      return Academy.snapshot.guides.flatMap(guide=>{
        const byUnit = new Map();
        for (const alias of aliases) {
          for (const holder of Academy.emblemHolders(guide, alias, otherEmblems)) {
            const prior = byUnit.get(holder.apiName);
            if (!prior || holderOrder.indexOf(holder.use)<holderOrder.indexOf(prior.use)) {
              byUnit.set(holder.apiName, holder);
            }
          }
        }
        const holders = [...byUnit.values()].map(holder=>({...holder, name:names.get(holder.apiName) || holder.apiName}));
        if (!holders.length) return [];
        return [{guide, holders, primary:holders.some(holder=>holder.use!=='flex')}];
      }).sort((a,b)=>academyTier(a.guide.tier).rank-academyTier(b.guide.tier).rank ||
        Number(b.primary)-Number(a.primary) || a.guide.title.localeCompare(b.guide.title));
    },
    metaHolders(emblem, data) {
      if (!Academy.isCurrent() || data.patch!==Academy.snapshot.patch) return [];
      const champions = new Map(Academy.snapshot.champions.map(unit=>[unit.apiName, unit.name]));
      const guides = Academy.snapshot.guides.slice().sort(guideOrder);
      const holders = new Map();
      for (const row of data.rows) {
        // The API filters games containing the emblem. Other equipped items in
        // those games also appear, so require an exact unit and emblem pair.
        if (typeof row?.unit_items!=='string') continue;
        const [id, item, extra] = row.unit_items.split('&');
        const name = champions.get(id), counts = row.placement_count;
        if (!name || item!==emblem || extra!==undefined || !Array.isArray(counts) ||
            counts.length!==8 || counts.some(count=>!Number.isSafeInteger(count) || count<0)) continue;
        const samples = counts.reduce((sum,count)=>sum+count, 0);
        if (samples<minimumSamples || (holders.get(id)?.samples || 0)>=samples) continue;
        const avg = counts.reduce((sum,count,place)=>sum+count*(place+1), 0)/samples;
        const comps = guides.filter(guide=>guide.finalComp.some(unit=>unit.apiName===id));
        holders.set(id, {id, name, samples, avg, comps});
      }
      return [...holders.values()].sort((a,b)=>a.avg-b.avg || b.samples-a.samples || a.name.localeCompare(b.name));
    }
  };
};

},
"./loot-tracker": (module, require) => {
'use strict';

module.exports = function createLootTracker({componentOrder}) {
  /* Source history is independent of inventory. This is a conservative historical
     bag heuristic, not a verified current-set probability model. */
  return {
    clean(value, owned) {
      const sources=['loot','carousel','other'];
      const count=n=>Number.isFinite(Number(n))?Math.max(0,Math.min(9999,Math.floor(Number(n)))):0;
      return {complete:value?.complete===true,counts:Object.fromEntries(componentOrder.map(id=>[id,count(value?.counts?.[id])])),loose:Object.fromEntries(componentOrder.map(id=>[id,Array.from({length:Math.min(9999,count(owned[id]))},(_,n)=>sources.includes(value?.loose?.[id]?.[n])?value.loose[id][n]:'other')]))};
    },
    ensure(plan) {
      if(!plan.lootHistory)plan.lootHistory={complete:!plan.queue.some(q=>q.done)&&!Object.values(plan.owned).some(n=>n>0),counts:{},loose:{}};
      for(const id of componentOrder){const n=plan.owned[id]||0,arr=plan.lootHistory.loose[id]||=[];while(arr.length<n)arr.push('other');if(arr.length>n)arr.length=n;}
      return plan.lootHistory;
    },
    gain(plan,id,source='loot') {
      if((plan.owned[id]||0)>=99)return;
      const h=this.ensure(plan);if(!componentOrder.slice(0,8).includes(id))source='other';
      h.loose[id].push(source);if(source==='loot')h.counts[id]=(h.counts[id]||0)+1;
      plan.owned[id]=(plan.owned[id]||0)+1;
    },
    remove(plan,id) {
      if(!(plan.owned[id]>0))return;
      const h=this.ensure(plan),source=h.loose[id].pop();
      if(source==='loot')h.counts[id]=Math.max(0,(h.counts[id]||0)-1);
      plan.owned[id]--;
    },
    take(plan,id) {return this.ensure(plan).loose[id].shift()||'other';},
    compare(plan,x,y) {
      const h=plan.lootHistory;if(!h?.complete||plan.lootTieBreak===false||!componentOrder.slice(0,8).includes(x)||!componentOrder.slice(0,8).includes(y))return 0;
      // More prior natural drops => prefer taking this equally urgent component
      // now. No percentages, stage refill assumptions, or promised future drops.
      return (h.counts[y]||0)-(h.counts[x]||0);
    }
  };
};

},
"./meta-builds": (module, require) => {
'use strict';

const {decodeMetaSnapshot} = require('./snapshots');

module.exports = function createMetaBuilds({DATA, byId, Academy, OfflineTracker, PivotPlanner, meta}) {
  const cache=new Map();
  const freshness=15*60000;
  const key=entry=>JSON.stringify([entry.unit,entry.set,entry.patch]);
  const remember=(entry,source)=>{
    const id=key(entry),prior=cache.get(id);
    if(!prior||source==='live'||entry.updated>=prior.entry.updated)cache.set(id,{entry,source});
  };
  for(const entry of decodeMetaSnapshot(meta).units)remember(entry,'bundled');

  /* Champion build rankings from MetaTFT's public unit statistics.
     Snapshot filters: current patch, ranked, Platinum+, last 3 days, three equipped items.
     Confidence, frequency and tier normalization follow the unit page's model. */
  return {
    freshness,
    compact(overall, detail, verifiedPatch) {
      if(!overall||!detail||overall.unit!==detail.unit||overall.tft_set!==detail.tft_set||!Array.isArray(overall.levels)||!Array.isArray(detail.builds)||!Array.isArray(detail.items))throw Error('Unrecognized MetaTFT data');
      const sum=a=>a.reduce((s,n)=>s+n,0), total=p=>sum(p.map((n,i)=>n*(i+1)));
      const levels=overall.levels.filter(r=>Number(r.lvl_items[0])<=4&&Number(r.lvl_items[1])===3);
      const count=sum(levels.map(r=>sum(r.places))), mean=sum(levels.map(r=>total(r.places)))/count;
      const popular=Math.max(...detail.items.map(r=>sum(r.places)));
      if(!count||!popular||!Number.isFinite(mean))throw Error('Empty MetaTFT data');
      const builds=detail.builds.flatMap(r=>{
        if(!Array.isArray(r.places)||r.places.length!==8||r.places.some(n=>!Number.isFinite(n)||n<0)||typeof r.buildNames!=='string')return [];
        const games=sum(r.places),items=r.buildNames.split('|');
        if(!games||games>=count)return [];
        const avg=total(r.places)/games, variance=sum(r.places.map((n,i)=>n*(i+1-avg)**2))/games;
        const confidenceAvg=avg+1.282*Math.sqrt(variance/games);
        const comparison=(mean*count-avg*games)/(count-games);
        const popularity=Math.min(1,Math.sqrt(games/count/.01))*(items.length/3)**2/(r.buildNames.includes('ThiefsGloves')?30:1);
        const score=(.5-(confidenceAvg-comparison))*.7*popularity*(games/popular)**.1;
        return [{items,games,avg,score}];
      }).sort((a,b)=>b.score-a.score);
      const third=builds[Math.min(2,builds.length-1)]?.score;
      const scale=third>0&&third<.35?.35/third:1;
      for(const b of builds){b.score*=scale;b.tier=b.score>=.35?'S':b.score>=.25?'A':b.score>=.15?'B':b.score>=.05?'C':'D';b.score=+b.score.toFixed(5);b.avg=+b.avg.toFixed(3);}
      return {unit:detail.unit,set:detail.tft_set,patch:verifiedPatch||String(detail.build_games?.[0]?.patch||''),rankFilter:detail.filter_adjustment?.rank_filter||'ALL',updated:Math.min(Number(overall.updated)||0,Number(detail.updated)||0),builds:builds.filter(b=>b.items.length===3&&b.games>=30)};
    },
    isCurrentSet(data){return data?.set==='TFTSet'+Academy.snapshot.set;},
    isCompatible(data){
      return Academy.isCurrent()&&this.isCurrentSet(data)&&!!data.patch&&data.patch===Academy.snapshot.patch&&
        (!Academy.requireLive||data.revision===Academy.revision&&Date.now()-data.fetchedAt<freshness);
    },
    cache(entry,source){
      if(typeof entry?.unit!=='string'||typeof entry.set!=='string'||typeof entry.patch!=='string'||
          !Number.isFinite(entry.updated)||!Array.isArray(entry.builds)||!entry.builds.every(b=>
            Array.isArray(b.items)&&b.items.length===3&&b.items.every(i=>typeof i==='string')&&
            Number.isFinite(b.score)&&Number.isFinite(b.avg)&&Number.isFinite(b.games)&&/^[SABCD]$/.test(b.tier)))return;
      const revision=source==='live'?Academy.revision:undefined;
      remember({...entry,revision},source);
    },
    cached(){return [...cache.values()].filter(r=>r.source!=='bundled'&&this.isCurrentSet(r.entry)).map(r=>r.entry);},
    invalidate(unit){
      const entry=cache.get(key({unit,set:'TFTSet'+Academy.snapshot.set,patch:Academy.snapshot.patch}));
      if(entry?.source==='live'){
        entry.entry={...entry.entry,revision:undefined};
        entry.source='saved';
      }
    },
    find(champion,allowStale=false){
      const unit=this.champion(champion)?.apiName;
      const set='TFTSet'+Academy.snapshot.set,patch=Academy.snapshot.patch;
      const matching=cache.get(key({unit,set,patch}));
      if(this.isCompatible(matching?.entry))return matching;
      if(!allowStale)return;
      return [...cache.values()].filter(r=>r.entry.unit===unit&&this.isCurrentSet(r.entry))
        .sort((a,b)=>b.entry.updated-a.entry.updated)[0];
    },
    dataFor({champion}){return this.find(champion)?.entry;},
    referenceBuilds(name,data=this.find(name,true)?.entry){
      if(!this.isCurrentSet(data)||data.unit!==this.champion(name)?.apiName)return [];
      const seen=new Set();
      return data.builds.filter(b=>['S','A'].includes(b.tier))
        .sort((a,b)=>'SA'.indexOf(a.tier)-'SA'.indexOf(b.tier)||b.score-a.score||b.games-a.games)
        .flatMap(b=>{
          const ids=b.items.map(id=>Academy.itemMap.get(id));
          if(ids.some(id=>!byId[id]))return [];
          const signature=[...ids].sort().join('|');
          if(seen.has(signature))return [];
          seen.add(signature);
          return [{...b,ids,stalePatch:!this.isCompatible(data)}];
        });
    },
    champion(name){return name&&Academy.snapshot.champions.find(c=>Academy.normalizeName(c.name)===Academy.normalizeName(name));},
    equipment(plan){return Academy.equipment(plan);},
    fits(build,items){const remaining=[...build];for(const id of items){const at=remaining.indexOf(id);if(at<0)return false;remaining.splice(at,1);}return true;},
    ranked(plan,uid,snapshot,{craftableOnly=false,strongOnly=false}={}){
      const target=plan.queue.find(q=>q.uid===uid&&!q.done),original=target&&byId[target.item];
      const unit=target&&this.champion(target.champion||'');
      if(!original||original.special||original.academyOnly||!unit||snapshot?.unit!==unit.apiName||!this.isCompatible(snapshot))return [];
      const same=(a,b)=>Academy.normalizeName(a)===Academy.normalizeName(b),holders=this.equipment(plan);
      // Only equipped/completed items are commitments. Pending targets are plans,
      // never fabricated equipment and never a reason to fall back to role tags.
      const equipped=plan.queue.filter(q=>q.done&&same(holders.get(q.uid),target.champion)).map(q=>q.item);
      const planned=plan.queue.filter(q=>!q.done&&q.uid!==uid&&same(q.champion,target.champion)).map(q=>q.item);
      if(equipped.reduce((slots,id)=>slots+Academy.slotCost(id),0)>=3)return [];
      const count=(list,id)=>list.filter(x=>x===id).length;
      const candidates=DATA.items.filter(i=>!i.academyOnly&&i.id!==original.id&&i.recipe.length===2&&(!craftableOnly||OfflineTracker.canCraft(plan.owned,i)));
      const best=new Map();
      for(const build of snapshot.builds){
        if(strongOnly&&(!['S','A'].includes(build.tier)||build.games<100))continue;
        const mapped=build.items.map(id=>Academy.itemMap.get(id));
        if(mapped.some(id=>!id)||mapped.reduce((slots,id)=>slots+Academy.slotCost(id),0)>3||!this.fits(mapped,equipped))continue;
        // A replacement build must actually replace this copy of the target.
        if(count(mapped,original.id)>count([...equipped,...planned],original.id))continue;
        // Do not recommend a route whose strength depends on an unowned artifact,
        // radiant item or other item that cannot be crafted from components.
        if(mapped.some(id=>byId[id].recipe.length!==2&&count(mapped,id)>count(equipped,id)))continue;
        for(const item of candidates){
          if(!this.fits(mapped,[...equipped,item.id]))continue;
          // Don't duplicate a future target unless the ranked build supports it.
          if(count(mapped,item.id)<count([...equipped,...planned],item.id)+1)continue;
          const remaining=[...mapped];for(const id of [...equipped,item.id])remaining.splice(remaining.indexOf(id),1);
          let plannedMatches=0;for(const id of planned){const at=remaining.indexOf(id);if(at>=0){plannedMatches++;remaining.splice(at,1);}}
          const choice={item,source:'meta',tier:build.tier,score:build.score,games:build.games,build:mapped,equipped,plannedMatches,updated:snapshot.updated,rankFilter:snapshot.rankFilter,unit:unit.apiName};
          const prior=best.get(item.id);if(!prior||this.compare(choice,prior)<0)best.set(item.id,choice);
        }
      }
      return [...best.values()].sort((a,b)=>this.compare(a,b));
    },
    compare(a,b){const tier={S:0,A:1,B:2,C:3,D:4};return tier[a.tier]-tier[b.tier]||b.score-a.score||b.plannedMatches-a.plannedMatches||b.games-a.games||a.item.name.localeCompare(b.item.name);},
    suggest(plan,uid,snapshot){
      const target=plan.queue.find(q=>q.uid===uid&&!q.done),original=target&&byId[target.item];
      if(!original||original.special||original.academyOnly||OfflineTracker.canCraft(plan.owned,original))return null;
      if(target.champion){
        // No generic fallback for a named champion, including offline/no-match.
        return this.ranked(plan,uid,snapshot,{craftableOnly:true,strongOnly:true})[0]||null;
      }
      const roles=PivotPlanner.profile(original.id).filter(r=>r!=='flex');
      const candidates=PivotPlanner.suggest(plan,uid,DATA.items,{role:'all'}).filter(r=>!r.item.academyOnly&&OfflineTracker.canCraft(plan.owned,r.item)&&PivotPlanner.profile(r.item.id).some(role=>roles.includes(role)));
      return candidates.length?{item:candidates[0].item,source:'similar'}:null;
    }
  };
};

},
"./model": (module, require) => {
'use strict';

const academyTier = require('./tiers');
const createAcademy = require('./academy');
const createLootTracker = require('./loot-tracker');
const createTracker = require('./tracker');
const createOfflineTracker = require('./offline-tracker');
const createQueueOrder = require('./queue-order');
const createPivotPlanner = require('./pivot-planner');
const createQuickImport = require('./quick-import');
const createMetaBuilds = require('./meta-builds');
const createPlanAdvisor = require('./plan-advisor');
const createCompFinder = require('./comp-finder');
const createDecisionPlanner = require('./decision-planner');
const createAugmentAdvisor = require('./augment-advisor');
const createEmblemExplorer = require('./emblem-explorer');
const createOpenerGuidance = require('./opener-guidance');

const componentOrder = [
  'BFSword', 'RecurveBow', 'NeedlesslyLargeRod', 'TearOfTheGoddess', 'ChainVest',
  'NegatronCloak', 'GiantsBelt', 'SparringGloves', 'Spatula', 'FryingPan'
];

module.exports = function createModel({core, academy, meta, secondaryTiers, requireLive = false}) {
  const DATA = structuredClone(core);
  const byId = Object.fromEntries([...DATA.components, ...DATA.items].map(i => [i.id, i]));
  const model = {DATA, byId, componentOrder, academyTier, ACADEMY_BUNDLED: academy, requireLive};
  model.LootTracker = createLootTracker(model);
  model.Tracker = createTracker(model);
  model.PivotPlanner = createPivotPlanner(model);
  model.Academy = createAcademy({...model, secondaryTiers});
  model.QueueOrder = createQueueOrder(model);
  model.Academy.register(academy, byId);
  model.OfflineTracker = createOfflineTracker(model);
  model.QuickImport = createQuickImport(model);
  model.MetaBuilds = createMetaBuilds({...model, meta});
  model.PlanAdvisor = createPlanAdvisor(model);
  model.CompFinder = createCompFinder(model);
  model.EmblemExplorer = createEmblemExplorer(model);
  model.DecisionPlanner = createDecisionPlanner(model);
  model.AugmentAdvisor = createAugmentAdvisor(model);
  model.OpenerGuidance = createOpenerGuidance(model);
  return model;
};

},
"./offline-tracker": (module, require) => {
'use strict';

module.exports = function createOfflineTracker({DATA, byId, Academy, Tracker, LootTracker, componentOrder}) {
  /* Manual tracker helpers. No network access or game connection. */
  return {
    cleanState(value) {
      if (!value || !Array.isArray(value.queue) || typeof value.owned !== 'object' || !value.owned) throw new Error('Choose a Carousel backup or tracker state.');
      if (value.queue.length > 1000) throw new Error('This backup contains too many items.');
      const valid = new Set(DATA.items.map(i => i.id));
      if (value.queue.some(q => !q || !valid.has(q.item))) throw new Error('This backup includes an item this version does not support.');
      const count = n => Number.isFinite(Number(n)) ? Math.max(0, Math.min(9999, Math.floor(Number(n)))) : 0;
      return {
        currentUnits:[...new Map((Array.isArray(value.currentUnits)?value.currentUnits:[]).filter(u=>u&&typeof u.apiName==='string'&&Academy.snapshot.champions.some(c=>c.apiName===u.apiName)).slice(0,28).map(u=>[u.apiName,{apiName:u.apiName,stars:Math.max(1,Math.min(3,Math.floor(Number(u.stars)||1)))}])).values()],
        chosenAugments:Array.from({length:3},(_,n)=>typeof value.chosenAugments?.[n]==='string'?value.chosenAugments[n].slice(0,120):''),
        augmentOffers:value.augmentOffers&&typeof value.augmentOffers==='object'?{round:Math.max(0,Math.min(2,Math.floor(Number(value.augmentOffers.round)||0))),ids:Array.from({length:3},(_,n)=>typeof value.augmentOffers.ids?.[n]==='string'?value.augmentOffers.ids[n].slice(0,120):''),seen:(Array.isArray(value.augmentOffers.seen)?value.augmentOffers.seen:[]).filter(id=>typeof id==='string').map(id=>id.slice(0,120)).slice(0,60)}:null,
        tempo:value.tempo==='urgent'?'urgent':'balanced',
        pivotIntents:Object.fromEntries(Object.entries(value.pivotIntents||{}).filter(([name,ids])=>name.length<120&&Array.isArray(ids)).map(([name,ids])=>[name,ids.filter(id=>valid.has(id)).slice(0,3)])),
        firstAugment:typeof value.firstAugment==='string'?value.firstAugment.slice(0,120):'',
        lootHistory:LootTracker.clean(value.lootHistory,value.owned),lootTieBreak:value.lootTieBreak!==false,
        activeComp:value.activeComp&&typeof value.activeComp.title==='string'?{guide:Academy.cleanGuide(value.activeComp.guide),title:value.activeComp.title.slice(0,120),id:String(value.activeComp.id||'').slice(0,100),code:String(value.activeComp.code||'').slice(0,100),patch:String(value.activeComp.patch||'').slice(0,16),itemPriority:Array.isArray(value.activeComp.itemPriority)?value.activeComp.itemPriority.filter(p=>p&&typeof p.id==='string'&&(p.component?componentOrder.includes(p.id):valid.has(p.id))).slice(0,30).map(p=>({id:p.id,component:!!p.component})):[]}:null,
        queue:value.queue.map(q=>({uid:crypto.randomUUID(),recommendedOrder:Number.isFinite(q.recommendedOrder)&&q.recommendedOrder>=0?q.recommendedOrder:undefined,item:q.item,academyItem:valid.has(q.academyItem)?q.academyItem:'',planSource:['academy','meta','manual'].includes(q.planSource)?q.planSource:'',done:!!q.done,received:!!q.received,champion:typeof q.champion==='string'?q.champion.slice(0,100):'',earlyChampion:typeof q.earlyChampion==='string'?q.earlyChampion.slice(0,100):'',sourceComp:typeof q.sourceComp==='string'?q.sourceComp.slice(0,120):'',sourceURL:typeof q.sourceURL==='string'&&q.sourceURL.startsWith('https://tftacademy.com/tierlist/comps/')?q.sourceURL:'',usedSources:Object.fromEntries(componentOrder.map(id=>[id,(Array.isArray(q.usedSources?.[id])?q.usedSources[id]:[]).slice(0,Math.min(2,count(q.used?.[id]))).map(s=>['loot','carousel','other'].includes(s)?s:'other')])),used:Object.fromEntries(componentOrder.map(id=>[id,Math.min(2,count(q.used?.[id]))]))})),
        owned:Object.fromEntries(componentOrder.map(id=>[id,count(value.owned[id])])),
        pins:[...new Set((Array.isArray(value.pins)?value.pins:[]).filter(id=>componentOrder.includes(id)))]
      };
    },
    recipeCounts:Tracker.recipeCounts,
    canCraft:Tracker.canCraft,
    craftOptions(plan) {
      const allocated=Tracker.allocate(plan,DATA.items);
      const options=allocated.rows.filter(q=>this.canCraft(plan.owned,byId[q.item])&&Academy.canEquip(plan,q.champion,q.item));
      return options.map(q=>({
        ...q,
        reserved:q.slots.filter(s=>!s.have).map(s=>s.id),
        conflicts:options.filter(other=>{
          if(other.uid===q.uid)return false;
          const both=this.recipeCounts({recipe:[...byId[q.item].recipe,...byId[other.item].recipe]});
          return Object.entries(both).some(([id,n])=>n>(plan.owned[id]||0));
        }).map(other=>({uid:other.uid,item:other.item,rank:other.rank}))
      }));
    },
    shortlist(plan) {
      const a=Tracker.allocate(plan,DATA.items);
      return Object.entries(a.needs).sort(([x,v],[y,w])=>(Number(plan.pins.includes(y))-Number(plan.pins.includes(x)))||v.rank-w.rank||Academy.componentPreference(plan,x)-Academy.componentPreference(plan,y)||w.count-v.count||LootTracker.compare(plan,x,y)||componentOrder.indexOf(x)-componentOrder.indexOf(y)).map(([id,need])=>{
        const after=Tracker.allocate({...plan,owned:{...plan.owned,[id]:(plan.owned[id]||0)+1}},DATA.items);
        const finishes=after.rows.filter((q,n)=>q.slots.every(s=>s.have)&&!a.rows[n].slots.every(s=>s.have));
        return {id,...need,finishes};
      });
    },
    receive(plan,q) {q.done=true;q.received=true;q.used={};q.usedSources={};},
    markMade(plan,q) {
      if(q.done)return false;
      if(!Tracker.complete(plan,q,byId[q.item]))this.receive(plan,q);
      return true;
    },
    newGame(plan,keep) {
      return {queue:keep?plan.queue.map(q=>({...q,done:false,received:false,used:{}})):[],owned:{},pins:keep?[...plan.pins]:[]};
    }
  };
};

},
"./opener-guidance": (module, require) => {
'use strict';

const rules = require('./opener-rules');

module.exports = function createOpenerGuidance({Academy, CompFinder, AugmentAdvisor, Tracker, byId}) {
  return {
    label: 'Opener guide Patch ' + rules.patch,
    patch: rules.patch,
    source: rules.source,
    forPlan(plan) {
      const live = Academy.snapshot;
      if (!Academy.live || live.set !== rules.set || plan.activeComp) return [];

      const unitList = CompFinder.units(plan);
      const units = new Map(unitList.map(unit => [unit.apiName, unit]));
      const completed = plan.queue.filter(item => item.done);
      const items = new Map(live.items.map(item => [item.apiName, item]));
      const allowed = (api, type) => items.get(api)?.type === type;
      const owned = api => {
        const id = Academy.itemMap.get(api);
        return id && completed.some(item => Academy.itemMatches(id, item.item));
      };
      const slam = api => {
        if (!allowed(api, 'craftables')) return false;
        const item = byId[Academy.itemMap.get(api)];
        return item && (owned(api) || Tracker.canCraft(plan.owned, item));
      };
      const component = api => allowed(api, 'components') && plan.owned[api.slice('DA_Component_'.length)] > 0;
      const guides = new Map(live.guides.filter(guide => /^[SABC]$/.test(guide.tier))
        .map(guide => [guide.compSlug, guide]));
      const held = CompFinder.heldAugments(plan);
      const stages = AugmentAdvisor.slots(plan);
      const result = [];
      const usedComps = new Set();

      function add(rule) {
        // A historic route needs a current tier. Any named requirement must
        // resolve in the live catalog, even if it is present in a saved plan.
        const guide = rule.comp && guides.get(rule.comp);
        if (rule.comp && (!guide || usedComps.has(rule.comp))) return;
        if (rule.compUnits?.some(id => !guide.finalComp.some(unit => unit.apiName === id))) return;
        const gate = guide && Academy.gate(guide);
        if (gate?.type === 'emblem' && (!allowed(gate.id, 'emblems') || !owned(gate.id))) return;
        if (gate?.type === 'augment' && (!CompFinder.augment(gate.id) || !held.includes(gate.id))) return;
        if (gate?.type === 'item' && (!items.has(gate.id) || !owned(gate.id))) return;
        if (rule.emblem && (!allowed(rule.emblem, 'emblems') || !owned(rule.emblem))) return;
        if (rule.augment && (!CompFinder.augment(rule.augment) || !held.includes(rule.augment))) return;
        if (rule.unit && !(units.get(rule.unit)?.stars >= (rule.stars || 1))) return;
        if (rule.slam && !guide?.finalComp.find(unit => unit.apiName === rule.unit)?.items.some(slam)) return;
        if (rule.item && !slam(rule.item)) return;
        if (rule.component && !component(rule.component)) return;
        if (rule.artifact && !rules.apArtifacts.some(api => allowed(api, 'ornns') && owned(api))) return;
        if (rule.secondTrait && !unitList.some(unit => unit.apiName !== rule.unit && unit.traitKeys?.includes(rule.secondTrait))) return;

        result.push(rule.text);
        if (rule.comp) usedComps.add(rule.comp);
      }

      for (const rule of [...rules.emblems, ...rules.rerolls, ...rules.augmentRoutes]) add(rule);
      if (rules.econAugments.includes(stages[0]) && CompFinder.augment(stages[0])?.stages?.includes('2-1')) {
        if (!stages[1] && !stages[2]) result.push(rules.directional);
        if (!stages[2]) {
          const before = result.length;
          for (const rule of rules.stageFour) {
            add(rule);
            if (result.length > before) break;
          }
        }
      }
      for (const rule of rules.hardForce) add({...rule, slam: !!rule.unit});
      for (const rule of rules.slams) add(rule);

      // Academy reports the unit and cost, but does not publish hold tiers.
      // Only offer a hold when that unit still occupies the guide's cost slot.
      const holds = Object.entries(rules.holds).flatMap(([cost, tiers]) =>
        [...tiers.priority.map(id => units.get(id)), ...tiers.flexible.map(id => units.get(id)).filter(unit => unit?.stars >= 2)]
          .filter(unit => unit?.cost === Number(cost)));
      if (holds.length) {
        result.push('Hold ' + holds.slice(0, 4).map(unit => unit.name).join(', ') + ' for early tempo.');
      }
      const components = rules.components.filter(api => allowed(api, 'components'));
      const inHand = components.filter(component);
      if (inHand.length) {
        result.push('Use your ' + inHand.map(api => items.get(api).name).join(' / ') + ' for a strong early slam.');
      }
      if (components.length) {
        result.push('Prioritize ' + components.map(api => items.get(api).name).join(' / ') + ' on early carousel.');
      }
      result.push(rules.tempo);
      if (!stages[0] && !stages[1] && !stages[2]) result.push(rules.itemAugment);
      return result.slice(0, 3);
    }
  };
};

},
"./opener-rules": (module, require) => {
'use strict';

// Set 18 opener guide, https://bunnymuffins.lol/openers/
const aphelios = 'set-18-aphelios-flex';
const invoker = 'set-18-ahri-morgana';
const azir = 'set-18-azir-reroll';
const flora = 'set-18-soraka-flex';
const primal = 'set-18-invoker-nidalee-copy';
const veigar = 'set-18-dark-mages';

module.exports = {
  set: 18,
  patch: '18.3b',
  source: 'https://bunnymuffins.lol/openers/',
  hardForce: [
    {comp: aphelios, unit: 'DA_18_Aphelios', text: 'With Aphelios and an item ready for him, consider committing to Aphelios Flex.'},
    {comp: invoker, emblem: 'DA_18_EmblemInvoker', text: 'With an Invoker Emblem, consider committing to Invoker Ahri Morgana.'},
    {comp: azir, unit: 'DA_18_Azir', text: 'With Azir and an item ready for him, consider committing to Azir Reroll.'}
  ],
  emblems: [
    {emblem: 'DA_18_EmblemInvoker', comp: invoker, text: 'Invoker Emblem → Invoker Ahri Morgana'},
    {emblem: 'DA_18_EmblemExecutioner', comp: flora, text: 'Executioner Emblem → Flora Malphite'},
    {emblem: 'DA_18_EmblemExecutioner', comp: 'set-18-elderwood-executioners-copy', text: 'Executioner Emblem → Draven Fast 9'},
    {emblem: 'DA_18_EmblemJuggernaut', comp: 'set-18-6-juggernaut-ap', text: 'Juggernaut Emblem → Juggernaut Flex'},
    {emblem: 'DA_18_EmblemDefender', comp: 'set-18-defender-cassio', compUnits: ['DA_18_Cassiopeia', 'DA_18_Rengar'], text: 'Defender Emblem → Defender Cassiopeia Rengar'},
    {emblem: 'DA_18_EmblemRapidfire', comp: 'set-18-aphelios-rapidfire', text: 'Rapidfire Emblem → 5 Rapidfire Aphelios'},
    {emblem: 'DA_18_EmblemHunter', comp: primal, text: 'Hunter Emblem → Primal Malphite'},
    {emblem: 'DA_18_EmblemBrawler', comp: 'set-18-adaptor-reroll', text: 'Brawler Emblem → Adaptor Master Yi Reroll'}
  ],
  rerolls: [
    {comp: veigar, unit: 'DA_18_Veigar', stars: 2, slam: true, text: 'Veigar 2 with a slam → Veigar Reroll'},
    {comp: 'set-18-caitlyn-hunters', unit: 'DA_18_Caitlyn', item: 'DA_GuinsoosRageblade', text: 'Caitlyn + Guinsoo’s Rageblade → Caitlyn Reroll'},
    {comp: azir, unit: 'DA_18_Azir', component: 'DA_Component_NeedlesslyLargeRod', text: 'If your Azir came from an early orb, use your Rod to open Azir Reroll.'},
    {comp: 'set-18-riftbeast-reroll', unit: 'DA_Scuttlecrab18', secondTrait: 'DA_Riftbeast18', text: 'Scuttle Crab plus another Riftbeast → Riftbeast Reroll'},
    {comp: 'set-18-lunarwood-khazix', unit: 'DA_18_KhaZix', text: 'If your Kha’Zix came from an early orb, consider Kha’Zix Reroll.'},
    {comp: veigar, artifact: true, text: 'AP artifact → Veigar Reroll'}
  ],
  augmentRoutes: [
    {augment: 'DA_PrismaticTicket', comp: 'set-18-solar-kayle', text: 'Prismatic Ticket → consider Solar Kayle Reroll.'},
    {augment: 'DA_EarlyLearnings', comp: veigar, text: 'Early Learnings → consider Veigar Reroll.'},
    {augment: 'DA_SeraphimsStaff', comp: 'set-18-6-juggernaut-ap', text: 'Seraphim’s Staff → consider Zyra Juggernaut.'},
    {augment: 'DA_SoloPlate', comp: flora, text: 'Solo Plate → consider Flora Malphite.'}
  ],
  apArtifacts: [
    'DA_Artifact_Dawncore', 'DA_Artifact_Manazane', 'DA_Artifact_BlightingJewel',
    'DA_Artifact_LichBane', 'DA_Artifact_LudensTempest', 'DA_Artifact_SeekersArmguard', 'DA_Artifact_ZhonyasParadox'
  ],
  econAugments: [
    'DA_CapitalGainsI', 'DA_CapitalGainsII', 'DA_MoneyHungry_NotBroken', 'DA_CognitiveTax',
    'DA_TradeSector', 'DA_Epoch', 'DA_PatienceIsAVirtue', 'DA_LevelUp', 'DA_SilverSpoon'
  ],
  stageFour: [
    {comp: primal, text: 'If you’re loss streaking with a 2-1 econ augment, plan to stabilize on stage 4 with Primal Malphite.'},
    {comp: flora, text: 'If you’re loss streaking with a 2-1 econ augment, plan to stabilize on stage 4 with Flora Malphite.'},
    {comp: aphelios, text: 'If you’re loss streaking with a 2-1 econ augment, plan to stabilize on stage 4 with Aphelios Flex.'}
  ],
  directional: 'After 2-1 econ, look for a strong directional augment on 3-2, such as an emblem or artifact payoff.',
  slams: [
    {item: 'DA_SpearOfShojin', text: 'Spear of Shojin is the best flex slam for AD and AP holders.'},
    {item: 'DA_GargoyleStoneplate', text: 'Gargoyle Stoneplate is a top tank slam.'},
    {item: 'DA_WarmogsArmor', text: 'Warmog’s Armor is a top tank slam.'}
  ],
  components: ['DA_Component_BFSword', 'DA_Component_NeedlesslyLargeRod', 'DA_Component_GiantsBelt'],
  tempo: 'Slam useful items early to win fights and save HP.',
  itemAugment: 'Favor a 2-1 item augment when your opener can play for tempo.',
  // The guide's written priorities, grouped by cost. These are 18.3b holds.
  holds: {
    1: {
      priority: ['DA_18_Akali_AD', 'DA_18_Camille', 'DA_Cinderling18', 'DA_Karma18'],
      flexible: ['DA_18_Rakan', 'DA_18_Yorick', 'DA_18_RekSai', 'DA_18_Kobuko'],
      situational: ['DA_18_Ornn', 'DA_18_Leona', 'DA_18_Xayah', 'DA_18_Varus']
    },
    2: {
      priority: ['DA_18_LeBlanc', 'DA_18_Teemo', 'DA_Scuttlecrab18', 'DA_18_Caitlyn'],
      flexible: ['DA_18_Elise', 'DA_18_Sejuani', 'DA_18_Alistar', 'DA_Murkwolf18', 'DA_18_Warwick', 'DA_18_Yunara'],
      situational: ['DA_18_Shen']
    },
    3: {
      priority: ['DA_18_KhaZix', 'DA_18_Cassiopeia', 'DA_Krug18', 'DA_18_Diana'],
      flexible: ['DA_18_Azir', 'DA_18_Rengar'],
      situational: ['DA_18_MasterYi_AD', 'DA_KogMaw18_AD', 'DA_18_Tristana', 'DA_CrimsonRaptor18']
    }
  }
};

},
"./pivot-planner": (module, require) => {
'use strict';

module.exports = function createPivotPlanner(model) {
  const {Tracker}=model;
  /* Local role/recipe heuristics; not a tier list or a champion-specific item guide. */
  const roles={
    AdaptiveHelm:['mana','tank','AP','AD'],ArchangelsStaff:['AP','scaling'],Bloodthirster:['sustain','AD','AP','fighter'],BlueBuff:['mana','AP','AD'],BrambleVest:['tank','armor'],Crownguard:['AP','tank'],Deathblade:['AD'],DragonsClaw:['tank','magic-defense'],GuardianAngel:['AD','survival'],SpectralGauntlet:['sunder','tank'],GargoyleStoneplate:['tank','armor','magic-defense'],MadredsBloodrazor:['AD','AP','anti-tank'],GuinsoosRageblade:['attack-speed','scaling'],UnstableConcoction:['sustain','AD','AP','crit'],HextechGunblade:['sustain','AP','AD','team-heal'],InfinityEdge:['AD','crit'],IonicSpark:['shred','tank','AP'],JeweledGauntlet:['AP','crit'],RunaansHurricane:['AD','attack-speed','scaling'],LastWhisper:['sunder','AD'],Morellonomicon:['anti-heal','AP'],Leviathan:['mana','AP','attack-speed'],FrozenHeart:['tank','mana'],PowerGauntlet:['crit','AD','AP'],Quicksilver:['attack-speed','survival'],RabadonsDeathcap:['AP'],RapidFireCannon:['anti-heal','attack-speed'],SpearOfShojin:['mana','AP','AD'],Redemption:['tank','sustain'],NightHarvester:['tank','survival'],SteraksGage:['fighter','AD','survival'],RedBuff:['anti-heal','tank'],ForceOfNature:['team-size'],TacticiansRing:['team-size'],TacticiansScepter:['team-size'],ThiefsGloves:['flex'],TitansResolve:['fighter','AD','AP','scaling'],StatikkShiv:['shred','AP'],WarmogsArmor:['tank']
  };
  const labels={AD:'AD damage',AP:'AP damage',tank:'Tank',mana:'Mana',sustain:'Healing / sustain',crit:'Critical strikes',fighter:'Fighter','attack-speed':'Attack speed',scaling:'Scaling',armor:'Armor','magic-defense':'Magic defense',survival:'Survivability',sunder:'Armor reduction',shred:'Magic-resist reduction','anti-heal':'Anti-heal','anti-tank':'Anti-tank','team-heal':'Ally healing','team-size':'Team size',flex:'Flexible'};
  const important=new Set(['sunder','shred','anti-heal','mana','sustain','team-size','attack-speed','fighter']);
  const profiles=new Map();
  const profile=id=>profiles.get(id)||roles[id]||['flex'];
  const damageTags={ad:'AD',ap:'AP',tank:'tank'};
  const descriptionTags={
    mana:/\bmana\b/i, sustain:/\b(?:heal(?:s|ing)?|omnivamp)\b/i,
    'attack-speed':/\battack speed\b/i, crit:/\bcrit(?:ical)?\b/i,
    armor:/\barmor\b/i, 'magic-defense':/\bmagic resist\b/i,
    survival:/\b(?:shield|non-lethal|immunity)\b/i,
    sunder:/\bsunder\b/i, shred:/\bshred\b/i, 'anti-heal':/\bwound\b/i,
    scaling:/\bstack(?:s|ing)?\b/i
  };
  function register(id,item,base,champions){
    const tags=[];
    if(item.type==='emblems'&&item.trait)tags.push('trait:'+item.trait);
    if(item.type==='radiants'&&base!==id)tags.push(...profile(base));
    tags.push(...item.filterType.map(tag=>damageTags[tag]).filter(Boolean));
    if(item.type==='ornns'){
      for(const name of item.recommendedChampions){
        const role=champions.get(name)?.role||'';
        if(role.endsWith('Tank'))tags.push('tank');
        else if(role.startsWith('Magic'))tags.push('AP');
        else if(role.startsWith('Attack'))tags.push('AD');
        if(role.endsWith('Fighter'))tags.push('fighter');
      }
    }
    for(const [tag,pattern] of Object.entries(descriptionTags)){
      if(pattern.test(item.description))tags.push(tag);
    }
    profiles.set(id,tags.length?[...new Set(tags)]:['flex']);
  }
  function counts(recipe){const n={};for(const id of recipe)n[id]=(n[id]||0)+1;return n;}
  function available(plan,uid,items){
    const pool={...plan.owned};
    for(const q of plan.queue){if(q.uid===uid)break;if(q.done)continue;const item=items.find(i=>i.id===q.item);for(const c of item.recipe)pool[c]=Math.max(0,(pool[c]||0)-1);}
    return pool;
  }
  function candidate(plan,uid,item,items,options={}){
    const target=plan.queue.find(q=>q.uid===uid);if(!target||target.done||target.item===item.id)return null;
    const original=items.find(i=>i.id===target.item),pool=available(plan,uid,items),need=counts(item.recipe);
    const missing=[],blocked=[];let covered=0;
    for(const [id,n]of Object.entries(need)){covered+=Math.min(n,pool[id]||0);for(let k=0;k<Math.max(0,n-(pool[id]||0));k++)missing.push(id);if((options.avoid||[]).includes(id)&&n>(pool[id]||0))blocked.push(id);}
    if(blocked.length)return null; // Avoid only additional copies; owned copies remain useful.
    const sourceRoles=profile(original.id),candidateRoles=profile(item.id),shared=sourceRoles.filter(r=>candidateRoles.includes(r));
    const originCounts=counts(original.recipe);let overlap=0;for(const [id,n]of Object.entries(need))overlap+=Math.min(n,originCounts[id]||0);
    let fit=shared.reduce((n,r)=>n+(important.has(r)?5:3),0);
    if(candidateRoles.includes(sourceRoles[0]))fit+=5;
    const missingRole=sourceRoles.filter(r=>(important.has(r)||r.startsWith('trait:'))&&!candidateRoles.includes(r));
    const alreadyPlanned=plan.queue.filter(q=>q.uid!==uid&&!q.done&&q.item===item.id).length;
    const reasons=[
      {points:fit*10,text:'Shared item roles'},
      {points:covered*18,text:'Available recipe components'},
      {points:overlap*4,text:'Components shared with the original item'}
    ];
    if(missingRole.length)reasons.push({points:-10*missingRole.length,text:'Loses key roles: '+missingRole.map(r=>labels[r]||r.replace('trait:','')).join(', ')});
    if(alreadyPlanned)reasons.push({points:-8*alreadyPlanned,text:'Copies of this item already planned'});
    const score=reasons.reduce((sum,reason)=>sum+reason.points,0);
    return {item,covered,missing,shared,overlap,fit,missingRole,alreadyPlanned,pool,score,reasons};
  }
  function suggest(plan,uid,items,options={}){
    const results=items.map(i=>candidate(plan,uid,i,items,options)).filter(Boolean);
    const role=options.role||'similar';
    return results.filter(r=>role==='all'||(role==='similar'?r.shared.length>0:profile(r.item.id).includes(role)))
      .sort((a,b)=>b.score-a.score||a.item.name.localeCompare(b.item.name));
  }
  function addedQueueCopies(before,after){
    const pending=after.queue.filter(q=>!q.done);
    const previous=new Map(before.queue.filter(q=>!q.done).map(q=>[q.uid,q.item]));
    const copies=[];
    for(const id of new Set(pending.map(q=>q.item))){
      const rows=pending.filter(q=>q.item===id);
      if(rows.length<2)continue;
      const added=rows.filter(q=>previous.get(q.uid)!==id);
      if(added.length)copies.push({item:id,added,existing:rows.filter(q=>previous.get(q.uid)===id)});
    }
    return copies;
  }
  function replace(state,uid,id,items,built=false){
    const q=state.queue.find(q=>q.uid===uid),item=items.find(i=>i.id===id);
    if(!q||q.done||!item||q.item===id)return false;
    if(built&&!Tracker.canCraft(state.owned,item))return false;
    const holder=model.Academy.normalizeName(q.champion||'');
    const existing=!holder&&state.queue.find(row=>!row.done&&row.item===id&&
      !model.Academy.normalizeName(row.champion||''));
    if(existing){
      state.queue=state.queue.filter(row=>row!==q);
      if(built)Tracker.complete(state,existing,item);
      return true;
    }
    q.academyItem||=q.item;q.planSource='manual';q.pivotFrom=q.item;q.item=id;delete q.earlyChampion;q.used={};q.done=false;
    if(built)Tracker.complete(state,q,item);
    return true;
  }
  return {roles,labels,profile,register,available,candidate,suggest,addedQueueCopies,replace};
};

},
"./plan-advisor": (module, require) => {
'use strict';

module.exports = function createPlanAdvisor(model) {
  const {Academy, MetaBuilds, QuickImport} = model;
  /* Academy defines the plan. MetaTFT can propose an explicit, reversible
     adjustment around items the player has actually equipped. */
  return {
    same(a,b){return Academy.normalizeName(a)===Academy.normalizeName(b);},
    equipped(plan,name){const holders=Academy.equipment(plan);return plan.queue.filter(q=>q.done&&this.same(holders.get(q.uid)||'',name));},
    suggest(plan,name){
      const {DecisionPlanner, CompFinder}=model;
      const guide=Academy.currentGuide(plan),equipped=DecisionPlanner.equipped(plan,name),targets=DecisionPlanner.pending(plan,name);
      if(!guide||!equipped.length||!targets.length)return null;
      if(equipped.reduce((n,id)=>n+CompFinder.slotCost(id),0)>=3)return {champion:name,equipped,remaining:[],kind:'full'};
      const baseline=Academy.build(guide).entries.filter(q=>DecisionPlanner.same(q.champion,name)).map(q=>q.item);
      if(DecisionPlanner.subtract(baseline,equipped)!==null)return null;
      const options=DecisionPlanner.builds(plan,name),best=options[0];if(!best)return null;
      const ids=targets.map(q=>q.item),current=options.find(b=>b.remaining.length===ids.length&&MetaBuilds.fits(b.remaining,ids));
      if(current&&(current===best||best.missing>=current.missing-2))return null;
      return best;
    },
    apply(plan,choice){model.DecisionPlanner.applyBuild(plan,choice);return true;},
    restoreAcademy(plan){
      const guide=Academy.currentGuide(plan);if(!guide)return;
      QuickImport.replace(plan,{guide,entries:Academy.build(guide).entries,priorities:Academy.priorities(guide)},plan.activeComp.code);
    }
  };
};

},
"./queue-order": (module, require) => {
'use strict';

module.exports = function createQueueOrder({Academy}) {
  /* Recommended positions belong to item copies; drag only changes presentation order. */
  return {
    ensure(plan){
      // One-time upgrade: recover Academy's order for older files that did not
      // store recommended positions. Preserve every current target, including pivots.
      if(plan.queue.length&&!plan.queue.some(q=>Number.isFinite(q.recommendedOrder))){
        const guide=Academy.guide(plan),entries=guide?Academy.build(guide).entries.map((e,rank)=>({...e,rank})):[];
        if(entries.length){
          const remaining=[...entries],unmatched=[];
          const same=(a,b)=>Academy.normalizeName(a||'')===Academy.normalizeName(b||'');
          for(const q of [...plan.queue.filter(q=>q.done),...plan.queue.filter(q=>!q.done)]){
            const at=remaining.findIndex(e=>same(e.champion,q.champion)&&Academy.itemMatches(e.item,q.academyItem||q.item));
            if(at>=0)q.recommendedOrder=remaining.splice(at,1)[0].rank;else unmatched.push(q);
          }
          let tail=entries.length;
          for(const q of unmatched){const at=q.champion?remaining.findIndex(e=>same(e.champion,q.champion)):-1;q.recommendedOrder=at>=0?remaining.splice(at,1)[0].rank:tail++;}
        }
      }
      let next=plan.queue.reduce((n,q)=>Number.isFinite(q.recommendedOrder)?Math.max(n,q.recommendedOrder+1):n,0);
      for(const q of plan.queue)if(!Number.isFinite(q.recommendedOrder))q.recommendedOrder=next++;
    },
    pending(plan){return plan.queue.filter(q=>!q.done);},
    recommended(plan){this.ensure(plan);return this.pending(plan).slice().sort((a,b)=>a.recommendedOrder-b.recommendedOrder);},
    apply(plan,ids){
      const pending=this.pending(plan),byUid=new Map(pending.map(q=>[q.uid,q]));
      if(ids.length!==pending.length||new Set(ids).size!==pending.length||ids.some(id=>!byUid.has(id)))return false;
      if(pending.every((q,n)=>q.uid===ids[n]))return false;
      let n=0;plan.queue=plan.queue.map(q=>q.done?q:byUid.get(ids[n++]));return true;
    },
    reset(plan){return this.apply(plan,this.recommended(plan).map(q=>q.uid));},
    inherit(plan,previous,replacements){
      this.ensure(plan);
      const slots=previous.map(q=>q.recommendedOrder).sort((a,b)=>a-b);
      const tail=plan.queue.reduce((n,q)=>Math.max(n,q.recommendedOrder+1),0);
      replacements.forEach((q,n)=>q.recommendedOrder=slots[n]??tail+n);
    }
  };
};

},
"./quick-import": (module, require) => {
'use strict';

module.exports = function createQuickImport(model) {
  const {Academy, academyTier} = model;
  return {
    choose(text, currentPlan) {
      if(!Academy.isCurrent())throw new Error('Refresh live data before importing a team code.');
      const rank=guide=>academyTier(guide.tier==='X'&&currentPlan&&model.CompFinder.requirements(currentPlan,guide).unlocked?'A':guide.tier).rank;
      const result=Academy.match(text);
      if(!result.exact)throw new Error('No exact TFT Academy comp matches this code. Your current queue is unchanged.');
      const candidates=[...result.matches].sort((a,b)=>rank(a.guide)-rank(b.guide)||String(b.guide.updated).localeCompare(String(a.guide.updated))||a.guide.title.localeCompare(b.guide.title));
      const guide=candidates[0].guide,plan=Academy.build(guide);
      if(plan.missing.length)throw new Error('Some items in this guide are not recognized yet. Your current queue is unchanged.');
      if(!plan.entries.length)throw new Error('This guide has no recommended items. Your current queue is unchanged.');
      return {guide,entries:plan.entries,priorities:plan.priorities,variants:candidates.length};
    },
    replace(plan,choice,code) {
      const completed=plan.queue.filter(q=>q.done),available=[...completed];
      const holders=Academy.equipment({...plan,activeComp:{id:choice.guide.id}});
      const pending=[];let covered=0;
      for(const entry of choice.entries){
        const at=available.findIndex(q=>Academy.itemMatches(entry.item,q.item)&&holders.get(q.uid)===entry.champion);
        if(at>=0){available.splice(at,1);covered++;}
        else pending.push({...entry,academyItem:entry.item,planSource:'academy',uid:crypto.randomUUID(),recommendedOrder:pending.length,done:false,used:{}});
      }
      // Preserve physical inventory exactly, including completed items no longer
      // recommended by the new comp. Each owned copy covers only one target.
      plan.queue=[...completed,...pending];plan.pivotIntents={};
      plan.activeComp={guide:Academy.cleanGuide(choice.guide),id:choice.guide.id,title:choice.guide.title,code,patch:Academy.snapshot.patch,itemPriority:choice.priorities||Academy.priorities(choice.guide)};
      return {pending:pending.length,covered};
    }
  };
};

},
"./snapshots": (module, require) => {
'use strict';

const ACADEMY_TTL_MS = 24 * 60 * 60 * 1000;
const files = [
  ['academy', 'data/academy-18.3b.json'],
  ['meta', 'data/metatft-18.3b.json'],
  ['core', 'data/core-items.json'],
  ['secondaryTiers', 'data/academy-secondary-tiers-18.7.json']
];
const academySource = 'TFT Academy';

function validAcademy(snapshot) {
  return snapshot && typeof snapshot.patch === 'string' && snapshot.patch.trim() &&
    Number.isInteger(snapshot.set) && snapshot.set > 0 &&
    Array.isArray(snapshot.guides) && snapshot.guides.length > 0 && snapshot.guides.length <= 500 &&
    Array.isArray(snapshot.champions) && snapshot.champions.length > 0 &&
    Array.isArray(snapshot.items) && snapshot.items.length > 0 && snapshot.items.length <= 1000;
}

function readAcademyCache(raw, expectedSet, now = Date.now()) {
  const snapshot = JSON.parse(raw || 'null');
  const fetchedAt = Date.parse(snapshot?.fetchedAt);
  const age = now - fetchedAt;
  return validAcademy(snapshot) && snapshot.set === expectedSet && age >= 0 && age < ACADEMY_TTL_MS
    ? snapshot : null;
}

function decodeMetaSnapshot(snapshot) {
  if (!snapshot.itemIds) return snapshot;
  const {itemIds, buildColumns, ...metadata} = snapshot;
  return {
    ...metadata,
    units: snapshot.units.map(unit => ({
      ...unit,
      builds: unit.builds.map(([indices,games,avg,score,tier]) => ({
        items: indices.map(index => itemIds[index]), games, avg, score, tier
      }))
    }))
  };
}

async function loadSnapshots(fallback, pageURL, fetchJSON) {
  if (new URL(pageURL).protocol === 'file:') return fallback;
  const signal = AbortSignal.timeout(5000);
  const loaded = await Promise.all(files.map(async ([key, path]) => {
    try {
      const response = await fetchJSON(new URL(path, pageURL), {signal, credentials: 'omit'});
      if (!response.ok) return fallback[key];
      const snapshot = await response.json();
      const valid = key === 'academy' ? validAcademy(snapshot) :
        key === 'meta' ? Array.isArray(snapshot.units) :
        key === 'secondaryTiers' ? snapshot.tiers && Object.values(snapshot.tiers).every(tier => /^[ABC]$/.test(tier)) :
        Array.isArray(snapshot.items) && Array.isArray(snapshot.components);
      if (valid && snapshot.schemaVersion === fallback[key].schemaVersion &&
          snapshot.set === fallback[key].set && snapshot.patch === fallback[key].patch) {
        return key === 'meta' ? decodeMetaSnapshot(snapshot) : snapshot;
      }
    } catch {
      // The build contains the last known good snapshot for standalone use.
    }
    return fallback[key];
  }));
  return Object.fromEntries(files.map(([key], index) => [key, loaded[index]]));
}


const liveTimeout = 15000;
const dayMs = 24 * 60 * 60 * 1000;
const assetKinds = ['champions', 'items', 'augments'];
const academyHost = 'https://tftacademy.com';
const metaHost = 'https://api-hc.metatft.com';
const metaRankedFilters = '&queue=1100&days=3&rank=CHALLENGER,DIAMOND,EMERALD,GRANDMASTER,MASTER,PLATINUM';

async function getJSON(fetchJSON, url, signal, mode = 'cors') {
  const response = await fetchJSON(url, {signal, credentials: 'omit', cache: 'no-store', mode});
  if (response.type === 'opaque') return null;
  if (!response.ok) throw new Error(new URL(url).host + ' returned HTTP ' + response.status);
  return response.json();
}

function patchId(patch, revision = '') {
  const value = String(patch || '') + String(revision || '');
  return /^\d+\.\d+[a-z]?$/i.test(value) ? value.toLowerCase() : '';
}

function gamePatch(row) {
  return Array.isArray(row.patch) ? patchId(...row.patch) : patchId(row.patch);
}

function numericPatch(label) {
  return label.replace(/[a-z]$/, '');
}

function metaPatch(overall, items) {
  const days = (overall.games || []).filter(row => row.count > 0 && Number.isInteger(row.day) && row.day > 0);
  const newest = Math.min(...days.map(row => row.day));
  const latest = new Set(days.filter(row => row.day === newest).map(gamePatch));
  const builds = new Set((items.build_games || []).map(row => patchId(row.patch, row.b_patch_version)));
  const patch = [...latest].sort().at(-1);
  const base = numericPatch(patch || '');
  if (!base || [...latest, ...builds].some(label => numericPatch(label) !== base) ||
      [...builds].sort().at(-1) !== patch) {
    throw new Error('MetaTFT returned inconsistent current patch data');
  }
  return patch;
}

async function fetchMetaTFT(unit, {fetchJSON, signal = AbortSignal.timeout(liveTimeout)}) {
  const params = '?unit=' + encodeURIComponent(unit) + '&patch=current' + metaRankedFilters + '&permit_filter_adjustment=true';
  const unitDetail = metaHost + '/tft-stat-api/unit_detail_';
  const [overall, items] = await Promise.all([
    getJSON(fetchJSON, unitDetail + 'overall' + params, signal),
    getJSON(fetchJSON, unitDetail + 'items' + params + '&num_items=3', signal)
  ]);
  if (overall?.unit !== unit || items?.unit !== unit || overall.tft_set !== items.tft_set) {
    throw new Error('MetaTFT returned a different champion or set');
  }
  return {overall, items, patch: metaPatch(overall, items)};
}

async function fetchMetaEmblem(emblem, patch, {fetchJSON, signal = AbortSignal.timeout(liveTimeout)}) {
  if (!patchId(patch)) throw new Error('MetaTFT patch unavailable');
  const query = '?item=' + encodeURIComponent(emblem) + '&patch=' + encodeURIComponent(patch) + metaRankedFilters +
    '&formatnoarray=true&compact=true';
  const result = await getJSON(fetchJSON, metaHost + '/tft-explorer-api/unit_items' + query, signal);
  if (!Array.isArray(result?.data)) throw new Error('Unrecognized MetaTFT emblem data');
  return {patch, fetchedAt: Date.now(), rows: result.data};
}

// Academy's current guide API omits the patch ID. Require an Academy update
// inside a full day of MetaTFT's current-only patch window in that case.
function guideUpdateMatchesPatch(sourceUpdated, overall, patch) {
  const updated = Date.parse(sourceUpdated);
  const today = Math.floor(Number(overall.updated) / dayMs) * dayMs;
  const days = (overall.games || []).filter(row => row.count > 0 && Number.isInteger(row.day) && row.day > 0);
  const base = numericPatch(patch);
  const latestOther = Math.min(...days.filter(row => numericPatch(gamePatch(row)) !== base).map(row => row.day));
  const oldestCurrent = Math.max(...days.filter(row => numericPatch(gamePatch(row)) === base).map(row => row.day));
  const firstFullDay = Math.min(latestOther - 1, oldestCurrent);
  return firstFullDay >= 1 && updated >= today - (firstFullDay - 1) * dayMs &&
    updated <= Number(overall.updated);
}

function verificationUnit(guides, champions) {
  const playable = new Set(champions.filter(unit => unit.cost > 0).map(unit => unit.apiName));
  return guides.find(guide => playable.has(guide.mainChampion?.apiName))?.mainChampion.apiName ||
    playable.values().next().value;
}

async function refreshAcademy(academy, {fetchJSON, set, compactMeta, signal = AbortSignal.timeout(liveTimeout)}) {
  try {
    const get = (path, mode) => getJSON(fetchJSON, academyHost + path, signal, mode);
    const readAssets = gameSet => Promise.all(assetKinds.map(kind => get(`/api/assets/${kind}?set=${gameSet}`)));
    const previous = academy.snapshot;
    const previousUnit = verificationUnit(previous.guides, previous.champions);
    const initialAssets = readAssets(previous.set).catch(error => error);
    const initialMeta = fetchMetaTFT(previousUnit, {fetchJSON, signal}).catch(error => error);
    // The legacy route no longer allows CORS. A browser can still request it
    // without a CORS error, and same-origin clients can read its patch field.
    const legacy = await get('/tierlist/comps/__data.json', 'no-cors');
    const nodes = legacy ? academy.unpack(legacy) : [];
    let guideData = nodes.find(node => Array.isArray(node?.guides));
    if (!guideData) guideData = await get('/api/tierlist/comps');
    const guides = guideData?.guides?.filter(guide => guide.isPublic && Array.isArray(guide.finalComp)) || [];
    const guideSet = Math.max(...guides.map(guide => Number(guide.set) || 0));
    if (!Number.isInteger(guideSet) || guideSet <= 0 || set && guideSet !== set) {
      throw new Error('TFT Academy returned a different or empty set');
    }
    const currentGuides = guides.filter(guide => Number(guide.set) === guideSet);
    const assets = guideSet === previous.set ? await initialAssets : await readAssets(guideSet);
    if (assets instanceof Error) throw assets;
    const [champions, items, augments] = assets;
    for (const [kind, assets] of Object.entries({champions, items, augments})) {
      if (!Array.isArray(assets?.[kind]) || !assets[kind].length ||
          assets[kind].some(asset => asset.set != null && Number(asset.set) !== guideSet)) {
        throw new Error('TFT Academy returned missing or mismatched ' + kind);
      }
    }
    const previousUnitIsCurrent = guideSet === previous.set &&
      champions.champions.some(unit => unit.apiName === previousUnit && unit.cost > 0);
    const unit = previousUnitIsCurrent ? previousUnit : verificationUnit(currentGuides, champions.champions);
    if (!unit) throw new Error('No current champion to verify against MetaTFT');
    const meta = previousUnitIsCurrent ? await initialMeta : await fetchMetaTFT(unit, {fetchJSON, signal});
    if (meta instanceof Error) throw meta;
    if (meta.overall.tft_set !== 'TFTSet' + guideSet) throw new Error('Academy and MetaTFT sets differ');
    const academyPatch = nodes.find(node => node?.patch)?.patch || guideData.patch;
    const guideUpdated = currentGuides.map(guide => String(guide.updated || '').replace(' ', 'T'))
      .filter(date => Number.isFinite(Date.parse(date))).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
    const sourceUpdated = guideData.lastUpdated || nodes.find(node => node?.lastUpdated)?.lastUpdated || guideUpdated;
    if (academyPatch ? numericPatch(patchId(academyPatch)) !== numericPatch(meta.patch) :
        !guideUpdateMatchesPatch(String(sourceUpdated).replace(' ', 'T'), meta.overall, meta.patch)) {
      throw new Error('Academy and MetaTFT patches could not be matched');
    }
    const snapshot = academy.normalize([{guides: currentGuides, patch: meta.patch, lastUpdated: sourceUpdated}],
      champions, items, augments);
    const stats = compactMeta(meta.overall, meta.items, meta.patch);
    signal.throwIfAborted();
    return {updated: true, snapshot, stats};
  } catch (error) {
    return {updated: false, notice: error.name === 'TimeoutError' ? 'Live data refresh timed out' : error.message};
  }
}

async function refreshLiveData({Academy, MetaBuilds}, options) {
  const revision = ++Academy.revision;
  Academy.live = false;
  const result = await refreshAcademy(Academy, {...options, compactMeta: MetaBuilds.compact});
  if (revision !== Academy.revision) return {updated: false, superseded: true};
  if (result.updated) {
    Academy.useSnapshot(result.snapshot);
    MetaBuilds.cache({...result.stats, fetchedAt: Date.now()}, 'live');
    Academy.liveMetaUnit = result.stats.unit;
    Academy.live = true;
  }
  return result;
}

module.exports = {ACADEMY_TTL_MS, files, academySource, validAcademy, readAcademyCache, decodeMetaSnapshot, loadSnapshots, refreshLiveData, fetchMetaTFT, fetchMetaEmblem};

},
"./tiers": (module, require) => {
'use strict';

const tiers = {
  S: {rank: 0, score: 12, label: 'S'},
  A: {rank: 1, score: 10, label: 'A'},
  B: {rank: 2, score: 8, label: 'B'},
  C: {rank: 4, score: 6, label: 'C'},
  D: {rank: 5, score: 4, label: 'D'},
  X: {rank: 3, score: 0, label: 'Situational', conditional: true}
};

module.exports = function academyTier(tier) {
  return tiers[tier] || {rank: 6, score: 0, label: tier};
};

},
"./tracker": (module, require) => {
'use strict';

module.exports = function createTracker({LootTracker}) {
  const recipeCounts=item=>item.recipe.reduce((counts,id)=>(counts[id]=(counts[id]||0)+1,counts),{});
  const canCraft=(owned,item)=>item.recipe.length===2&&
    Object.entries(recipeCounts(item)).every(([id,count])=>(owned[id]||0)>=count);
  return {
    recipeCounts,
    canCraft,
    allocate(state, items) {
      const remaining = {...state.owned};
      const needs = {};
      const rows = state.queue.filter(q => !q.done).map((q, rank) => {
        const item = items.find(i => i.id === q.item);
        const slots = item.recipe.map(id => {
          const have = (remaining[id] || 0) > 0;
          if (have) remaining[id]--;
          else { needs[id] ||= {count:0, rank, items:[]}; needs[id].count++; if (!needs[id].items.includes(item.name)) needs[id].items.push(item.name); }
          return {id, have};
        });
        return {...q, rank, slots};
      });
      return {rows, needs, remaining};
    },
    complete(state, q, item) {
      if(q.done||!canCraft(state.owned,item))return false;
      q.used = {}; q.usedSources={}; q.received = false;
      for (const id of item.recipe) { (q.usedSources[id]||=[]).push(LootTracker.take(state,id)); state.owned[id]--; q.used[id] = (q.used[id] || 0) + 1; }
      q.done = true;
      return true;
    },
    restore(state, q) {
      const h=LootTracker.ensure(state);
      for (const [id, n] of Object.entries(q.used || {})) {for(let k=0;k<n;k++)h.loose[id].push(q.usedSources?.[id]?.[k]||'other');state.owned[id] = (state.owned[id] || 0) + n;}
      q.done = false; q.used = {}; q.usedSources={}; q.received = false;
    }
  };
};

}
  };
  const loaded = new Map();
  function require(id) {
    if (!loaded.has(id)) {
      const module = {exports: {}};
      loaded.set(id, module);
      modules[id](module, require);
    }
    return loaded.get(id).exports;
  }
  const live = window.smartTftCarousel;
  const core = {"patch":"18.7","set":18,"source":"TFT Academy","sourceUpdated":"2026-11-18","curatedAt":"2026-11-22","schemaVersion":1,"components":[{"id":"ChainVest","name":"Chain Vest","recipe":[],"icon":"data:image/webp;base64,UklGRlACAABXRUJQVlA4IEQCAACQCwCdASomACYAPpE8mEiloyIhKrqsALASCWgAuNak02Glo0Zyvy9+2XawA0vsz3yMw/eIZnrGkQFH+wQqMox+A7/NOBsHbho8yWaAF4tGVG46Q8ZvUleFzuJf16BGl/g0CTCG4AD+/s44XnHMzIzLt73t1nbnW95DcMoMBRzz9mfOY43gtHMQlP1po357dfzSv4zTyi009irz/nm53Hemd7If8kB5tooIKNzjphoh5ue806rPUO827+6E/LlBoQLvfaiuEEIuwhEn4oxD/Q3zM4T4IcHxOzGBE9M81iv0XYDTxxcvnIyuVKiVqvraNrXUqYNGeaizfZ6zKrdBEE+uOuEPCbTej6PdBYQfpi9G/LH1AwiHinXKb69BZkjvw9q4mVNA5G78XjTp9atU07rJTEiwBA46lKb/wLaNoX0z024WbT/t0eDWt2yjJ7UugKwS+KpNiMIcUwkyFKyDBoq5O2r8wwzXIKKOHi7cXptaVaz7z0c2MiM7/Z371KAuuTFlGeMzE3BSlVuTbahmnrfIFImcjEM5wF2mJdjbEsZCUs7XSa2Oyvo5gbjE0AKnr2dQvfFiKvgkyAg551RfkI5CcK44PX2s+e1ckKFfFCGiyx6mjofrA/yhfQRxnmXo3CWZW14LKdQj3S3j7b3HFr5xCXGRIA77nO+FnMcPc4OG4Kgr1g3QFDuYLdCrGHEnUx48KPr7xU1Ge3In1ZsKhreso6GtKVwgdCIuPoTt6JBoSL54qhR99bJ3fGIoDSA/3m7PAAAA"},{"id":"RecurveBow","name":"Recurve Bow","recipe":[],"icon":"data:image/webp;base64,UklGRuwBAABXRUJQVlA4IOABAABwCgCdASomACYAPpFEm0olpCIhqrVYALASCWQAvnr2iSFZt6kfobsbSzeg6pYwSe1XgAMkjkXQmHrgPfWbPA+uv1oUz9CzXvQdHGxzp/MDwGjc4h+J+6eehgQ6YAD+/uJrO1h2ZjDUexayA5+pExLoQwqt2/ZblwXiIdCY+u+BqJKN1+ScsNuX+7uln0GarjQpOiZPKt3i5OXqtwYlD8QOe+fOl1XLPP0vD1PEgrG5kb/9xfOLPCmIZ2AcXN8ul/mQK7VPyuhOvhx1mvO0/yzd1N4f99SSbAyCPWGApIZrZy0JI5Vpt3JhRmoCHUmH18RllzGI7FE8eM8kAEdzRpRSQuRfZaxlUKvukkVshTDvTeNnTRlCUgSOuBglvxUyxS0gyllYSHL5vQogSnRdPYuY4MyxZdQbIN8nkGTO6RusodNd/qkxeGFeOEtMeu75NrpO8+7rGmy29IRdcQTuAZ2wvrfs/ONIlFPPpsVXy4URnvOOHFAWaBJC8rfARG81J4+fOgj7+w/ImkRpGMkGIPk0rBfr1b2P9wngvrptgHVZ3Xv5g0xXmoO8vuwM98hJLI/vrPksyYg4L4yE7FwV7ypeYNvMMDisphlbkSjsOcubzKiqfUeXwYj7RnE6SSV6AAA="},{"id":"TearOfTheGoddess","name":"Tear of the Goddess","recipe":[],"icon":"data:image/webp;base64,UklGRsYBAABXRUJQVlA4ILoBAABwCgCdASomACYAPpE8mUglo6KhJy2wsBIJbACdM7SExsr9iewv3bhDTkQndu9dwG80f8pH/DV6GoM9byzNkM9EPgbbScwSddZlf5c1SWcQtuKykiKTtCjrBqR7aAD+/rc4xNb1zLgRcqYhSHd4/skeYQfI44zsSiyLGYWjlX/H49zAH37nqJR2+59W16zOwFIrpu4M/cHgel4J5N/LE9rZ0VSpGQUklbfrSSoCpxl7fGQfNktJ0vqssi5Ktc6LMJf+zzPiRuWmjnFyKXP0DxTfQtxvMh1I07nRlLrWCiLqgx/5+1LQGKgjyUrVQryv96l2cQ4lxOKwUAxDg0t9RehUT3QuNbNMIhyHPZ1qfrYVU6Tv1wt7h7iJdYjG2VJCRmljRHCpieHr+iEx36x3TU2PN9DAw177Ndk1HwP/W8LtkO0Cq4Jcj0hgoi6fhhP84W7E0rqNy2rIFW9H/2LPbkYOnY14AtvITepeF50zhZM1Y1kGfSpxAL6JUqH+AhfRNnJe6kiBLCVm1MnuM0CmJ+LLWgesovTDP/7hr+eW0O/d9ClRdSAoNX0OJkR9IYAFfTmpe1ywpjHUQAAA"},{"id":"NegatronCloak","name":"Negatron Cloak","recipe":[],"icon":"data:image/webp;base64,UklGRpoCAABXRUJQVlA4II4CAAAQDQCdASomACYAPpFAl0ilpCIhLjgJmLASCWwArDMJgiFhCWQeYUt6GN5m9ADpbf9VQF+U2zmYCwIuDzQxi3YN9N1UdSoshEvpXzg3PI5rxjc06E6QBpJUS9Jq50FfuxRXgTla/mPZjudO0yS9kE87AAD++257O7GnWOvL8/pF2gqmIhFABFlHig5zTnR/k5s3ewjzwTQ/7AjRHS7qQUcFWs935jJ1T5LyJj0POUCTIL+VApN20baMbePrXYY/t3rbJThYL0YCVgMT2JjrqS5x9QraDzwzi6aDyi4k9biVycGg8wO59ud2nPrklDuNWgu3yMJqOMaZWT7OQGzLQB/Py9hKJOkUFVJRmWAkvBhjEaXCmImIMgFqMcb4tp2d9sQW5Df04683ZTbnYvt9B3MpTk5fWz4Zs3BQm2gMwCHk/F2cacatFAhU8mDpbKIbNms7ZJOOJPpYbhHmULR6gBQvd0uv7voigZNWQjKdUMo+Gb05B3YQVj5SiXS5UckfTUHo0ymqBcBn+b6UwyE9f5ASp7k3fzDg2xFtbyuXQNbn+Kl6CePKAKA4XyYG8+4vgzT3SLB4lVfQvlmMa9a91BMHrkTSNr1HIqL9jEZ/S6dQCQtVPpCwxM0F4pRxfbd6uuCr5iKXjdziVL7N1BYrH0ybejGrrivmVtBens/FC7mvoV6EpOKPzQ7UgEhL/MHz8U0/6PzVlj3a3n5Hn1s0sREw18lbq6sx4gpjXCzQoSl12MvV3tTdm/+6OJp2G2s2nazZa6vz/yO/x2rbRLI/+JLICpNSZ1goPpiD8CCOcSA7jzgXV02KlAH7Npn8/gCC1E7zTH5kwtOb7pTVCZZm2w+F0LWwHXuOC0iGK4AAAAA="},{"id":"SparringGloves","name":"Sparring Gloves","recipe":[],"icon":"data:image/webp;base64,UklGRrYBAABXRUJQVlA4IKoBAAAwCQCdASomACYAPpE8lkgloyIhKrquqLASCWcAyY662GX3w6XJuNcuUZEaFjxq4qAsAbY6/xAvayyc5HV9t54PG7C0ao92Mcr5Jlh2dXoHSCgAAP7+9kecmEmUio4N4ZxCzqULEsrxkpWUgtK1IrzKJlrFSH4djVCgwxin7CcY2ZEh7z/+ihucETbXap0pCr0GtB/q+nxJA1/YTx+Za2jUfRPg1/yuXiqYvi+sBvwlPSii7j6qG+h3p1qs3otCHGjleUzi5cUbsgNtuqlG6tGXaoL4xUwbb+TEqor8w5Df6hvF7wBS4biQx9XANqIZZgHjnM6o4xG3PV56G30kXtQuAx5V7NQoQ7vYea4CH/96SE4skqZc1eC0e9Lzd7bW5A9Y09pXU3gxQ8T35n4Bm2eREQ8thuSYPzOP9Dy6QZMQBACdweelSRlpsVJEDvzXzbwBviy8SYl4iFy6xGgem6a24NGPD1g8z78kIKDr+rBEbT3OG8ukyUNg0bJecMyUzK5y4VhLyhhLRt6FSao16DXeI8M15rPe938PRtWAq9I7uhwCPlEk52DoAAA="},{"id":"Spatula","name":"Spatula","recipe":[],"icon":"data:image/webp;base64,UklGRiICAABXRUJQVlA4IBYCAACwCgCdASomACYAPpFCm0mlpCKhJypIsBIJbACdMr2Cz8B5kVh7wQciFBhSVkqkSGjgpbk+uXtv3Nj38sUXwyDfhEc993QQ0vYv0Njd+dZnzgMXDlHSZdJVd3IqTr4AAP793XAMm6RLK9z8CrmFtf3p+BEokfn3yPuj9Jkb9YwtZY6fH6Or2EhO2qlt/v46Uore7sJ6eG02iHC4mE/c2P2R+xfDQSotgS4v7B/1rqwgl5rep2o9mJmDy1vKISR9qfkybrzENJqVVNqZn6pRv/30oAgtc0vL27k05wrNRc8QkHNYp28EnJBQi4TCvMWtUGMxmfg3yZ72Urz1yKCophA+2sQld0y76nvQdYp/PnHNb/a5XP0eXSOt9nHSMjU9vLDkrhCS5zLQ2oZYc91Vcj7yIBE1f+dpnHOqvBfHoXYmX2tF6rvdEo4WvZTXBTCxaF50M/rX2HsjVOFsHIGzxjfZclgQvHNrTZgd4hdUna+LxftvY3uolsN4feoQ2m/8AYIlxXZI9p65EpfQ+cWf3Zrhhwr2QvhNi2IDGV/DWk+RsXORABHZLVdShm2t5cbvmYepRDVZtpuo55I/bQCa4gO4iKoJ5MBXL3Q4qiw8v7Wjbq8hpHmipvyr9FddGNajSKq/LTXGahjgdj9azbtKINN7L+U/8h73OAs5nmeriZAQmMCti9dlmAzcbARkcqQWxNFv28WzAAA="},{"id":"BFSword","name":"B.F. Sword","recipe":[],"icon":"data:image/webp;base64,UklGRvABAABXRUJQVlA4IOQBAADwCQCdASomACYAPpE+l0ilo6IhLjgJmLASCWwAqSeTSVlKK0JpbIkEgl3YLKdqPPnfNAJVxIRvO4+T/bMvQxCjAb7NV8nVGT/pF+yBTv1jgCVpgFM9rjAAAP716pXNyle7iXtd4mZzai67ZrFI0/mIay3vaxiHuMNgNdkfKn90ckXOCv7H6tpjigSODJ6CwCB2hw2HeUi+ZMhFdNTsRulYpotbmdMQzbIW/y0OlcPfH5eK3lXglyT7jQL3RrONZXS6fRyytWJy9A4r7PF20zV47BeG6evAvvaTg2PgxMzqxJj2u6TqSgAEJ03qG2oc6D1FelwcWWhJzBbcG8IOuSSD3HIjHlHFdYAvqGtrnXQboxXZcl9WeDpkEAJTDaNEHZf1Ev15mJRXbsHQPIl8nfzLDTkdbcEOjRArQMgKadEFJVwKxoHPwueMf83/uQaXUIJC7dcPKMvY0509n2JrG1oOKhv+OT3+tvoluOtYE5QvVaVXMiFzblPovpwFSrHO2RKYEjCTAyrusz52f+1OXPCrlygL/1T6Hem7Lu/27EeuDONcjoNZbZUz47VhpHJe3q0RZfFT2Qt2fy5yAcoteNMXih9+cfPKZt565f8bnfgj8+jepfP66D4//Bv9/7mE1ekGwAAA"},{"id":"GiantsBelt","name":"Giant's Belt","recipe":[],"icon":"data:image/webp;base64,UklGRj4CAABXRUJQVlA4IDICAADwCgCdASomACYAPpFEnEolo6KhpykgsBIJQBUk4knrAAVk59VmvuQldVghpjGkEEgYspjKHjuwkErLwnqsn9K54oEgCHJd0WlbJfTiBXRw9JOE5YvxFJ5qHT27an8XHAAA/v72NLq4FuFh0zaMUk3/fOuU/4BLOVmDrX356CbaRo0Y8ieibynHb1k18xnJPccJ3AXfJQqOQvNoNMO0dY4pmdu8XUJ8eZZUxU9MeNaoniEP6+VEABbkXn/uihaFWBoEmFq51u8hHjgB7sY/ffeWF7gq5WNPyOkWquKj35UacAZTZWdbOVfzLZ0FZ9jCRGMFDhS6HkZQ1FmOGsI0RljuCyMHvpkWKAzxuj9/J/nHH8OElAAuj9xrJw5NSmvLD7he5mYYywuA9zrygLyZMYjSDmsgdN223+/BCTcfyrcqw9GZScGozi8BJGxzS7QgqUyHLc8AJr1vhti0cX8mlfdr8p6YGxMJpdvlmnXDF3U1dvkWSRs2oBM3lsIe2g+sGYEbxZWG63LvjZehVuS8/8GNOmvm5GkaVME6jR858gsePz/dIZn52XTlec91Pvy3yFlauuCSa/07/D/MEFsyZWYVR80Q146XWQiGy7jBCDQPTwmDh5gt+zUjBecj59622oEU8As4Cz4n9C63RGOC0OahelERMwzZAaPbPVDi0EYFeJxV6ZUWMd/9pAwHxVGpe79nFuzZqd7q7dYlQVDhfhFGH8weCe8nOw4CuTMKK+IfbAAA"},{"id":"NeedlesslyLargeRod","name":"Needlessly Large Rod","recipe":[],"icon":"data:image/webp;base64,UklGRlACAABXRUJQVlA4IEQCAAAwCwCdASomACYAPpE6mEgloyKhLjv5mLASCWwAnTMvhICaPZ7dq7dt58mOJ4sma+SHUADwUF794eV6n9Amy8iq939scKMIRgbizLw7/QHPBIhvW69A6EcNdPd+1n9PC0OLgAD+9v1O+dBQL8VLIYUBAbXh0EJTofOe5mYn+j0Nla7NBNR9vD2aTQS6P/sy4BN6dsvppvPMf7VEub5yw2fBG1e/EHCS68zP0vnGdkLcQFXB6OTAI8nzbnbf3/IolykvmxbFov/DYhH/iTzGsqcs5xJHQcF7W/2XHu6AFHClUxINdmVEDu2SERMFhgIlx3ZoetWqJtjv3vhZ0GCO9E9n6vcS81WumJeLkQNcLZmWechhKmnip6017x2pF2O+wBXwl4A8AxRTj4O70uiOmNJNOpQBNDWW2TA7B7i+UIbZz1RNk0XsgVnNUejybRqLDeSm+ZVDZ0iY9soA+LBAvQjrwSIxENDMwkBlShrfcMvkta9yWEmw6jPpYj1VF1T/CStM9n0g0N+XDNrjm3TWUDMtS0DwaT0wTudT4ScrkTSAHgXFQMXYFgJhHXXXpno4mhnsWTbxUBiLgO1LKtzOYrtmGH/7mhMb6SOpEKUWJG9xFCNk2qxw3bxJEgwX7+b3b4eYfmw1YhjvzIXxKLylWzx61oPjKvEilIutI8EHeFMTOSWYDxfq1JtlLz5jNYijiHvTsEEudpmD3UO6486Sga/zH0dPUZJuLvfwZHk7iAZ01+QSlWNN+OtG5BXZqUNuq7D/AAAA"},{"id":"FryingPan","name":"Frying Pan","recipe":[],"icon":"data:image/webp;base64,UklGRj4CAABXRUJQVlA4IDICAADwCgCdASomACYAPo04lUelIyIhLjv+YKARiWwAnTLs/4e4XvdtQ9V53LTVd5S/bk4W6osri/tfJnHSkC1Kcb518iyMaCJGIq9VTgdb2C5FOSRNuRaNR0q909DC6zRIeBwA/vxLfDx+Oy7Evgn8MA4wl3OEPE8vef0lWL+Zjt5FYR3Ym8PFhoSjmL+beJXvUHb7JnwXC1JUHm4BelIICrnInCOd3q/M7/XhbtBN7BAfxytCJ3Qa9qJ0lM9LzDiSOM2j3LcxElBabfe3P8t3Urg7mBXSQIC2jJiDwCc8bBBOZkuVXMlXZrsAhEDmG7UinakMW8fHHMeDjrVlm9n+Y/VXTVjUqYykj9TWCzVDP4qK1CmC5QRTqwpJl5Fsaz4c46l4FOPfR9Wg3ZgXsLI3awJSF2Cxe4ht3iTJYF6zehj3vnoQqSAneqaRs7bS4xWKELCb1LwjCqCbbApYMKrI4B+A/eW39zCpKtYREnvBTAlbhLNW3Uy8PxIiJUx9oQUTIq4EMDfUuVxWP80PBW8HkC3V0ok2ZBIuk+xAvND+piuKubw5xMWl2JtRqKkdje+6Bf/Ta9z7L9maV334o/I+aGUv5oJmXHX8e7WYb+GcbHRlJucwGoP+d15zpzI38xUUFDH07m8/IdNDZbH+H3kUFmklTwED8ffY6Dxbphzs9+KEJaCoKI/dVEnfmWlD+pphnEzJ/8zg3S5C5T+E5x0+mKT8fWmvbafzKOjp4iU29BTUPDgA"}],"items":[{"id":"AdaptiveHelm","name":"Adaptive Helm","recipe":["NegatronCloak","TearOfTheGoddess"],"icon":"data:image/webp;base64,UklGRsICAABXRUJQVlA4ILYCAACQDQCdASomACYAPpE+mkkloyIhJytosBIJbACdMzQ/vIEp39w3q0pVdD1L/lXRGebz6Gf+vvqu8nvoMwhtZrb2AmyJ2tzw6ycGtjjc6m3LEd3yXSHXF6SQEB3LCUjH61VuopbNgMLE7hZYssVjKNgWpXnX9yAA/v5JO4LI68p445I0M6ZP7+iz3VLXXaKzB6aloaRkvNnfg81aBWI6j6LEiARCI0kdD07+UrAk0k26OfkXnNwgTTI7FTb5SluJprP8KqpvNHKoRMTL1ElLpP/6g1KsW01MqhphTbQrCzwswOqwUozrnb4VApFCRnhCpLoMSA3YZq0XbR+igzt7PipxmctzV168qFtKsUoouQ4ngA9Qk0mZ1s3gZ9g+3I1N3PoYEfhiaJ5xIbN4CqoAoRk5eE5Nf+P9zar3hN3iQcpKn+2OiPnuxSBCIbOaZHksm1CSJzGNc2OnTHNACVGErrxnPJGyHawZtXbTetwThroWVtaezT5gH+5WMDi+cLs9kQOZiOtD1AwB7WfcogJsIau9F8V5bAeckyvU/gAHwSiGpj4RKHVGMMwEaatZJZ9kGtPGXKloQ6CLPPXNtfE5HaZPToNQuPgIZowP/dUL+TIbzDdzU5ETeF+3vCi9fVu2S32agn+UDNIUkA/lg5JgA4rT0CQ0Yoy8m+vKjsF/Twl+/aBEADkwRjT3aRocJGSCyNMCu36/7P4M1eTeMab7vEtf8/7EB29+EBBd9h5fxgin7DsYOo7lMwEsN8DWCTGDKs+pRk4R/1xSbUchnb62OpefPT3DmwtGgB67hKXuqChOGvQTX8Ix7/LC7ut0mMbYGaSjcTVOeMVSq+dqDcPtJD27S3Qm4eYbX7/rjXLLYGhchVmZ9Kt/lKQNONPMaki8H8cFSUdqvm8LF/qPmu0lqBhcIo5gAAAA"},{"id":"ArchangelsStaff","name":"Archangel's Staff","recipe":["NeedlesslyLargeRod","TearOfTheGoddess"],"icon":"data:image/webp;base64,UklGRrgCAABXRUJQVlA4IKwCAACwDQCdASomACYAPpE+mEilo6IhLjQLMLASCWwAnTlBUb4N5geFLd9dXzJuWMLF5gPBA91fkzdYp6AH7Vemt7JX7fV0/os5yUw/W54T7ptbWmd7TJEaDFx+2H803b6bneCIAt2iM2B5dymcFAPkh7WEj4i6iX6AAP7tLj8ihX0mr78cv+Aeex9aJ0jdnHIS2m56qzP1cvWuylNhPY+Zs4d5OeYOTI4EddwR/gek/5/Nf2hNHse2Ob7522H+or/byTe62wqF7xhz+LkKjwc39aiK0nulOemW1yLEYJcJKjuEzOgwdqwOj/kIbFCQaOfEI3X/TKiAmFkiSfcd1/HrexIScbCfvGzl1qr/P7nHZP7flL3pdg/SZzuOkGcjqo8nLtq6881MuWMvx9m0kZExvQI+/y3ENiRyuUUyh75C9CdbN1HfRflNReXWG9eg4QFGS8ad5Q/0NfdEI7qcunT4FNP2wMQoKyXPKvZGFke3rrsSkeC3Ldk2AcIRzjEMtOiHcgb8cUuWsyBon2u6xW8P1DDLQCH2bXjP9avDcLz6XP8YcSe5Ry4M5DaPOEIkrffgN9v6W7ivXLfDa0Qlj0+W/uCFVtT5aqsWw5pOnXdQFFNmyEl0TEX0tSB9Uax4sTnKhv4lfZqy+bd2z3D1/1dfEfYlCr2lggPxLj/Hbfb5hDbEfxkzx0fFmP15/QUbctjPUz6StcRzX82LiBhKe022VT+kR1i6ElDrmve19jtnykN2E7MxjQdO9EYnMuvylDrFaBJBiFFd/15Iev1ju89pd2+NNWUwm+mMjhH//hrPJLDEgf4el1a4T+aH3JqjewvWMmTPIbea1rEVN/swfBj0OzPYEDfmS2SAa2RUFP/bk9JON6fvIBvl3oP5Feu22j56Blh1nIDRWJhdzEQyAAA="},{"id":"Bloodthirster","name":"Bloodthirster","recipe":["BFSword","NegatronCloak"],"icon":"data:image/webp;base64,UklGRr4CAABXRUJQVlA4ILICAABQDACdASomACYAPo02lUelIqIhLjv+YKARiWwAnTKEfVSBKb1xInFx/0gbcbcYbzTz7HszT7Rj97umnOL2Pct4mXh98h1Agxvjo0tgZ/AItwt0tYCT0CJ98SCJvM8qnLmuInknPQq6lfzEqAD+/Zz5+bH8PBrXe0J1MlKQxNQ3vM/5mjsoLOapU0T351BvnMg1nPiDJyEbV2CDwXG8QqmFTaD2B3Q4B4h/vzfUEFY7u/C7j/8nlbcC4v3f2Jf72me5nAfbbuUI0yqpIBXwf5xn/5SdZ8G8/7851fdNMtORX6vd/KKS156Q/e4TZ71/wgwYheJevd3OuHYwqqUpu6ogPspg2ytgLRdjDNiCAQJSWM28Jh+OOZypxoMfFefqWe29gz+JR/9J0hQW384AH0mluH5H858ofBfwaF1U4O31l/9y7wvV8MszStqiyV0AKtW+tf4iKyc/EkSnIIG6duWE75mO8saDC4oZEU82NTXQ2VU35NuAuK35Ju08WxDzJ1cz+SPZXBsfXKidgP7b90TyFhG5UtYSRAeQbaXRzwRKIAap2pohZcq6JQ6y2rVoF9hOsZFuqE2B1naQrNMtceqXFVy2teVOXX5O1Wpt1Qk/zvtZDk14WWsQ72bZs06CuUGwLgz2Q9yCQb+IORcrQ7O0Jh+TOhGPL6VZD+DJdm/5BiAVfQGmf7nR7s5ImxVS+L0/0zSCni/FtEsKeeW4J/qMPlmtlLBh3cpnXJ3JOVNKjFJN3GrVY9eqGT+2JI9z+Vv/KwaVdHDxIliRacQt+UE5Gcp8RMPK3LhFgFHrJyi5wpAX0cXRAFAlSIo4d/32RU1G0MgBW7sUhIQ2XcvO2oe1o3mBtP4DsacI3p9eK5SeFymmsM0JIwleKz2szVwzZlAfKRgAjRrqKNw6vEZEGoAAAAA="},{"id":"BlueBuff","name":"Blue Buff","recipe":["TearOfTheGoddess","TearOfTheGoddess"],"icon":"data:image/webp;base64,UklGRsgBAABXRUJQVlA4ILwBAACwCgCdASomACYAPoU4lUelI6Ihri5goBCJbACpJxL83/4jTu5Rs9uJdwG83AV7q9uh4hUfW9K2gJgCh8s3xSNhC9SpBPXJEfJHXKlKY2LfB7YnLV30efjWjmdSaE8AAP758R+1BIA1Kre+xvlH0RtbwVvQJCX1sA/7Qqs1gGWAWF90ZXk1qfP92/WTv9A48VdryjheUM+vr/jB53ftaSzlq/FE2ZSg7x/G+LK921jjXd7gN0koQ0tyZZA2zxIbB7mIppULCTQlq+e7+YxgO0a/i37RaVrnC/RzdOOAIa+iTWqJohxbm9nizqgKPpWobfkdlRh3Ewj0inDUe/sv3IQiYkP7yeeHjf0alNTeaJLD/Uvup8yKEEQ5fCdr7ThIs5RNp+VAPlAs8tLPVOzjzZiyKkeynnRH/WXfiAw9kIkOt65wqwtPBRGTfg36XJ6q4D/nt4VCgY95fqDez2bNY0MHf8tg71qmJ+aCF3ZM64x4s9ah+p8LeHXvpNhUC+SRQk7GZuuAjEMA11juS/DsrQVaIwZ/8dSKBRo5YTOOwS+VXDRCdA3EtprdLJ8D7WbtNLmPvnThRyW2r18EAAA="},{"id":"BrambleVest","name":"Bramble Vest","recipe":["ChainVest","ChainVest"],"icon":"data:image/webp;base64,UklGRmoCAABXRUJQVlA4IF4CAADwCgCdASomACYAPpE6l0gloyIhLigAsBIJYgCdMuOJh6w+ZhUbNfCgTlw8ycjrEu6I6DGBG5XHycP/Vp3yC7jMjPt54pVZ9fnnyMzfw+lU/myPAD6LUlcYEJwv7RWj0XAA/vsUEUXVaOhLw/Qhl/CEG0f6QLz6pHd/o/wUhU2dm6aHZyt8VqAPOiJVId4pM/VG1b79x48xhAjMhge1aOJOxOYbyDS/UEuSD974cpcaXtCuk6AgiUHz6ZwO8DTBIs+BusUhPk/dn30P3G8dTSq2LKkow0adCjgHtEnujd5XMaizy+VP1lIDcpexq1OW2nvMX20VE7n+8hCw5+8l4ETub+4PD+PUXZY6Ki/Ipk9HL0mZ+OQI1y0YO1v36/s7Sl++BNt2oIks9TNIR9nqbdaGYywZr3FK55Ghs1YuqouROwbe/K+w5demuwsG3fzjvMCAeqv1o2L0IKvkYbaQfzrM4NQY2v82+0BnBcNS11tUBbo17rFJYjHpakaMTsdDgnKtiO0HtGGVfPDKR+8d1+T/A8E8zU7Y632SZtTF1uTJosuPlzEY+x+OBcKHOAb+QFtxXtZQQEUqc5jnptZPmanBRr9IOWoIyEqq1w6ftXZdtdabrrn7NgaAc3pUgSdjNH9HsQTX18cmP0mSsMomjSyr+ua3ubk5Wj521YB6n8FW+nRPIGmyZmj6s8bT+GpnlEpbMoGPFWW22IEwLhXCoYVIu8MBoCtE+Wx6/CmsLHb+GODuyJ8W3aregzxGgKd1sZQBLt3NnrsTzAZF3hNwQwjIEM0ACUTT7RB0u91eAAA="},{"id":"Crownguard","name":"Crownguard","recipe":["NeedlesslyLargeRod","ChainVest"],"icon":"data:image/webp;base64,UklGRjgCAABXRUJQVlA4ICwCAACwCgCdASomACYAPpE4lUeloyIhMdmaALASCWwAtvurCKdNKk+YDz6tNA3lP/SEV+V+QTLWlzLW5IOrU37vwiQJ/1fk0jp5dmTDISgTlnxik1RZv/euqlA2JGk5Iu7AAP7+iD8I2q9BInunGNh60aTJAeocA0yb+jSWNuTbVoGRPFrMdNsJdIcZZoyI4zWQ3J9AL6AyHfPdlqn5HfpNUbE1pi53p//q/rseY8KICKuxKOzt8NrJvweZc/IkuZgtB0C4j2QEUnCRH6UlbW5B5Q8ZjTIzlX3Wud3ScLuq9aF+sArzf5NF1tEHm7wwYGKxRasBw9zdTfsXtwX6NgYlqupPqFuSk85zqP3GJ2UXPFrVI4sRbUSJoso3HdGzKehDpiQd9c2TVmxqigPwumHCv/LogtN+HOumNhe1lebXt3XKRlFvSTeT1E0oXgqdoaCXBKDLUa+BlNgYkPjZczPMT2zRyh130ZucIbHztLD6UxIeSWXVbtlpCAEXOTUq+F+Ih2nTR5lEpEE39QPCsbQQEhAhBTsKYXBoU9qnn5zUiyav4Rvwf8x4yiMOuPN63ZIW2WURw7gR15MB6cJn/0imR4RyZrxWHiKM7h6RbRxCMnTpf1Z0VhEfzhia8OSh1sp97hUf5/e/rhhRITo9+Bcg3xfGFNNXbVrmtPbYNXW9AmKVObD/OY8pKJokz5t5hhwyP/tqer6Xc2w0rzEjkeUrD3eiwKU24p7LeckAAAAA"},{"id":"Deathblade","name":"Deathblade","recipe":["BFSword","BFSword"],"icon":"data:image/webp;base64,UklGRsQCAABXRUJQVlA4ILgCAAAwDgCdASomACYAPo08lEelI6GhLjv+YKARiWwAnTKEcw+2chHWb3yN1ty+eQ6JLqdN5w/1E0kGfToZb+l0mieRj6nDrOBydQbEaAOPUAclhC1HbS5Xi0RQGyWSauQjpXE7Mz3gyD9EJsbEt1orHROMahzANH8wdzkEQADL02fNixj2j8shx02dzNMK95mVfpXZB9x12VfKhW+LsIZV9rgPuANAxntJb5J6/sJxsKz/gvCXhehu46bTle4ghaf/5S2ffXSyc6wc/nHuH7CFkzScsBsb/7/4jFZEoWFroP7PddNF6OfP9whr98Rr3hfw/lcVHO+FsRsyEO/zwkxlu7n197nsrWXxdfWCN8kHDMfXvMemnEA1P70gMnSGz+zTH/Aa/YV+03XFxg7+xTvS7XKk5/hhQe/Zpak1ve5ZlbBh0pQMi7xTFGwOmeFth+gjeo2RZy2L3hXQuRHYIHta6x29OSKl0x1ytlSCBCay2sL13T+iJRB4Wx18w/U19xshpfZkUV08Zhfq88r+1Nqr11kmr8nrGdL3uNlnujNuR0gAgYAT4v8ZWUbuG+WvTMemrYYva7Wa+lXGWAnm5nqgkAC77Hf40GuQK4Xtm2SOXH4ITBIqbXJh6EhRlHKgpd8z5Zcy9y+Nqi4i5cw5ym3hFzrGAOyAEnR0+77ct+9lz53q3Bqz6GY3GateZ2Lmy+IoKBtg8TYwUnkCdGP0NL/WxdiMw0Ll9fPFyjPsjYOSteAs7XgRae5pozU5A4nF5yFR5Jb3PUj0o9G/bgYeFslmsum6dxmF6F172zCj9OnC3sVMcuoBp+QmZFAwPCMUGd9cWzx/vVcTwpD0pBtaJgGbCMZ8q9wBTUbJvgXGzLDIcOzpGcaMwwI44+AORtO7NCLlrGW3RHqvScSHWmTwTibrN0LVeqhjok2NAAA="},{"id":"DragonsClaw","name":"Dragon's Claw","recipe":["NegatronCloak","NegatronCloak"],"icon":"data:image/webp;base64,UklGRpICAABXRUJQVlA4IIYCAABwDACdASomACYAPok6lkelI6IhLjv+YKARCWwAnTMXuEkyRCvg4GGFD6cBvNkyulIsFrCiac1bButoqr5xz5xMM3yuYXaXemIulKNQmYtyzMwmezUyxkLe2IfbIAegUBjtNqPVUWf9TM90BgAA/v2yxHfrEnkY/4tDLs5TT5InUh/kngV2NAuEHVtFSH3PYe3y/u/5gMyKLzMEAR2JOEKOomNyb4qlrMnosQDatb3pJcz6k2zEXKDlLz1zvJbArQasXOdPwrxTrzzGPh2nRdViEXkeNVgzyHCk7hdnpQDY7Ut6gI+tlmWrt0swpTQ2mGajCioO2e1A2wC22Lj6mQ30WXmbCINeZ2YGmwc3S4CVc/p+vNfM9kUmLUG3vbWGccqiQYOBBJNPeXrz2cSM4Bs9UYLvbAtoSDS+kv50mnTZQ7BHqRSLZJmPpG+mRfFgPO908dUY56W0du6dzVmI/Q982jE6/b/WDH6Qb58SPa+dXi+zK3puqOneVbxwcWK4jFiMPTNCarQXhGJHzLd9Mdjk9VqqgfRaAYeVLbGnUv3XcpRhc5A/pmnAVktMmapK+IYLN9a1O/n94G5/SA8eYcrha5J1AhYQovvylMSHihKuxQOOBYWeZp72Du+qUPaAfyeoM67vaeboCAukJTv/cQSD+yBaYZNulf/2r4NKNOKDmGUsCWlbllZXMpxA/tDf805460HcAb/i4InQuCcmEnZyeisP/l2JLh30/8G+WJrYtqjdb4OVHQVvz0OFwP6sVVr9rYu8SxlCkwuRHP3790maI/0lvHdHMgg/QFgPlFk61L92A+MixKTc1lqJB/w3iezFRJxFSmTM0YnTopMxcPaYAAdjmAAA"},{"id":"GuardianAngel","name":"Edge of Night","recipe":["BFSword","ChainVest"],"icon":"data:image/webp;base64,UklGRpQCAABXRUJQVlA4WAoAAAAQAAAAJQAAJQAAQUxQSBcAAAABUNq2AfP/y528uCAiJgCahDqpxwRNAgBWUDggVgIAABAMAJ0BKiYAJgA+kTyXSSWjIaEquqwAsBIJbADCs1V4T7JyF7zcCLbxc8zpuyg0HVhStZ6l5sU76orwESq0B8PyYtwnyvpLvEYiYv5ubkNB0jS+z2kNa2vF1h0IVQrpm6CbHGaObvNAyAD+/VVAzh+LSOWY70XrG1fHZDvssLyep8RnqtJkb35sj2QL6o1e6M31LGhO7zsvCI6smGXnGnXtNKEXfQG+CWD7A9SewuTLIfI4QOd46fXSrOnaigg+RTdnO7A/kpcbN1X/vE4aOtAtT6JfZPxLzIAGxuNkyeZDfWHnVBPS3pvWip+YWk8+lL6ymUbw7rR8Cly9es/ZYBUaqMmaG6NR6XpUYTvdS/RaLtr6BB7wsqisLJ3q/OBbZo6GXe+UDSN/N/EzhJ2euRmxt0wVgGRae73RIsd1YKRHvr3okoTYP9qXoxw77d9WvGEk/KRN1t4NIND6sw5S8CAdN+NniuNdvpRvZp2DkHtncGhXVfePS4yjNLm0cB/nCOKcvJM4OecRp/sq7FSXBkByXLU2a2T8QDWmIX0R4/tX0Bj+TBXtjTlBEHPOcogKdP5Dqs8ziWBy80bkTX2zQk9x3on5LQEdQr/CPQqt+P8vy2SHO1btAKasjSuzMY1UpvKH4NExz4NnpH1qerh11KnUkZzNJnquZlSn5RroOLwRybS3t+hAzTQtskxu/YIfbrUNyVrvxd1zWOND8O20BH2Yzaj+lGJ7DC/xJScwt0DPuUFWdROUzTikJe0iJ6LJcNUYj3JsIA/Wk1z1tBWM0S8FJd6AAAA="},{"id":"SpectralGauntlet","name":"Evenshroud","recipe":["NegatronCloak","GiantsBelt"],"icon":"data:image/webp;base64,UklGRn4CAABXRUJQVlA4IHICAADwCwCdASomACYAPpE6lkeloyIhKq1QsBIJagCxHzkCv+g7Ge3c8dpuXoAdLPPosgHdTYbUw7fiVhW6nBuI+iD9IZ/4Ij+H2Ni1HcEIIx5VcPNxfG4QbfHt+a5ygN9i/CTs9417SCbjwAD++utzhvRLbl4qaTlOajchXtBBqx+bDD4jUfnyi4uy9wKOmTK9+sh+pdU7OATfJORRdVWNBNmDbdVQKKLyl4ACFRsXfZOXtuytizBu2jD/0svJEgkB9Cq0+oE0rDRAM6GJKLtEHCLhM5zO9jz03baWt7SxGqTF74VFN2/rcigm6IabNsfiasZNb45u6vs1sZyY1Cxm8NyD3pjKgi0P7ghdUHTYgLD6+/Ou8mgAeRTibK3OmtpAIlRtX+DGND+AfJBSe+7+18GhcjLBFJ2rzapnc2hQC9ju5fyQvCDA62sGLS/1p8ZFwphn06gG/UI6yWhrm2e7aRserD/EJgSr0M32CBmGuiXNwiw9VVN794axek+iqrrP6BCZrP/TyRnc2EC99O1UCMTw12qIkEwYI6h/fb9esZCtFCBI9uMv+SDj6ge6ejwGgBvbe0u9X3812+fGzLG9R+YcYnn4oVCXoMAsRR3+tjK+m/5LZ2d1KraibzL4FSVvT37yOP3a9ziY89/RK1qvupQ//MoFQfuqWo6ZgTI1M+MLGktny5JRKL71Ka+kE2rfdnu/d8AiAycpH0bKifkz7LbmX5pbjyv7upeEw5VWqCJbdC/PSmp84x1WppsT9n+4NQlIR8BL8/8maqg1BP4iIkC7W9zEw0PfZ+8MlEafMqefY8IxeSbOSt19XDuUT2P+CO4AAA=="},{"id":"GargoyleStoneplate","name":"Gargoyle Stoneplate","recipe":["ChainVest","NegatronCloak"],"icon":"data:image/webp;base64,UklGRt4CAABXRUJQVlA4INICAACQDQCdASomACYAPpE+lUelo6IhLjv7MLASCWwAnTK4vAELr1v74Hss3egB0sNdhYuOXn2Zu7mPsDtJ3NF8meoAIVxA4zPGz8Dcv+zTpxC4g7Yl5q/WcTJqVK7um7EyavuFYF0BkINl5aSrkTfkJcYbfqO6r+AA/vNjfpAatuchyvNlIswm4LaR0l10QO8cTWz+RAR3QRkHbrnn3Qn1xhWBeiOfrqz6e3dl7b5HzXXoovnezYgutxC5xtudOJ1RXX1ulof4/HxJMfKZb2dWCRA5gWcJ/wqPuSliyGYD3afykdQjVqn/YuGZjUV1WNvoMoGmXnztc6rS/Vjww/5/W5dxkcACqzD6P4bKIQ0btYObzp3BuqCF7BOnXgUfve9YEgXn+yMTE1xe/BjDjjA9oSdzuecbnBQFC3nDc19QR74AMmHh7tMeq3E1/8uPi7WWylc2NurVy7eR8S71estBuynDhAb0A2xx3TZFMebas6BUb2sgJ3zRBoK4geLJQSG0WeBTpZrHDPj+DzzlpmGi1pw0PzKWMY1qzZcfEDsfZ9lLXwKqJENYMtcZLf7SHmo51QXL2b1jikMNK0tUNYm4cVvOa645FtS1JUZS2jNml8dpblCLuqnDQkTKx/ZSALg5xYGP70Y7Q7QsmakxPQxazKDPTGcaOzOA0QT6IUd5V+XDLNgCT1vj29PX3YF7Zwf7WgJQYHScv6rDBXMOslpKq4GtdGtb1G4dqt5xHozsiTiWVjYJbTABwrMJfSKunIp4pbfk/oZeo+guy6LY3r/aiZQHpWgf/xik+CiFl/WVSQovVfc+xhloxtai7Kf0Jm/HwTbxLEPIqAu6zUcTyxqwn0wdXMrsRPNwJvgkujXIot3RvVZ8VLWdS7eUqWi3PpI8ELtouJY6VhbE4C5o+tCHrA4x+/BeLCJ8pRE7CzfhqvoZxa4yHmwp/r8DhFQMlBS5cAAAAA=="},{"id":"MadredsBloodrazor","name":"Giant Slayer","recipe":["BFSword","RecurveBow"],"icon":"data:image/webp;base64,UklGRq4CAABXRUJQVlA4IKICAAAQDQCdASomACYAPpE6lUgloyIhLjv7MLASCWwAnTK4ws+3ch7Wb6IM3t2eeI9HH/H3xjeP/8XQLqBqCA1hRY5X8UUX3Iaeb1gFchCs05y7bs04Z0gFMyiGOrvZsdsT990LHmO8Jy2egQ6igBwTPaz+AAD++JTmUXCWE6a5/qW6oLw34iNiZ2/y8v2gRhMTIWGCuyT+88/FVFZJsgyuFxMr1PFV1u4zrk8mcjKvuVTXM+Zk5J0aWCHT/tN/d0ubfQ4GpFFmUIZ8BWmHt/d5n71T5wvAhlM/XXTpSjXZDY/+/cOHOudkqz36Kz6r5jqFniBfx/Zu2UWOxJ0GQi4m5l0HXSwS+PIvjB+vN1N0VginDHY+i70zuSwP3e31NRJWAbFt3i4d8xKIeEKdq+zgcRKsp2Tt1/mKcfEadT80Nd/4T9I+CaGXh8NmfU/0ca2XxFb2Ta03MFg3iIdKA4cVd2ggUMMa3ViiThQuAlIMcdgMfbwoCqaUwVwwAatKOPhBP0Dc5gZbbnqR8ASr7CT7YWOBKQYjckB/Ua0eq0n8uQCPGAM7yTj68dEhfuLPpuYjUTcbQrG1xZ6WO5j4O+h9pyZFDJ/bbfGiaUodteNe8Em4No1bvePYRCxHMy7L+fwHvVIr83UbgYHQkQy1sdF1xzMM4Bz2HhPMJHJrdYGMjywyLBotMNLt4J/Kg8wD0lWiAxh7vRIx6xNW+xqhmwfIvkH899wiXIBRFz3FIJhI02Yy3TAOW9RcfiHFqn33H/G1X9fU2HeuRr+trdSGIf5JgR+Nn2LKqnLRFZ/CgMxYahqTV6ntvSR//bBfEs6EWHoICLEC9tZoMWis69isdfspdlXrbqev9N+lFdUz/wB5gp1qhf8jCjx5AIyC8d7sLzvfVYAAAA=="},{"id":"GuinsoosRageblade","name":"Guinsoo's Rageblade","recipe":["RecurveBow","NeedlesslyLargeRod"],"icon":"data:image/webp;base64,UklGRrwCAABXRUJQVlA4WAoAAAAQAAAAJQAAJQAAQUxQSBcAAAABUNq2AfP/y528uCAiJgCahDqpxwRNAgBWUDggfgIAAFAMAJ0BKiYAJgA+jTaXR6UioiEuOA5goBGJbACdMoR7X7h5glTfyGMPwI9vZuQN5N3l2fVY9X0D89H0l7AqK2e2Mth+MJbxjgtXY7Piid2ID3+Ue0647qrIOwDlqTK0reIx3g50w5ZaOUIAAP7+j3M8sHnFhkeyxBorQIecy52aenxxfoo2dE7yYi6eB6xkE2GJQh+S7mbCDCdh/Kde6TJXHdx57xm/RdlCtcMxI45r9EuQalZuX9t2y1uLntHn0x44emd4RTonnQQ99sgnsXH6DOW9f/mmLb8WtZr25HIn/NoUauXyF6Mty2SsB3Zy+l32r+Jyax1ljeNJ3/+35zLM+dkBFPmdsQotAywcja//wxQ0+Drq/00nAPWSqElcxR7hAdFY0PYX05TojntGwj9zzAcvfONO8JtuI56vEDE6DyR2JY/5o2J8QEtcXCau1kb+2mgUwsP6vFKUOWfn5+2/16v5A0cVQlZkxpJh9AtkjiGTL9WqzQYG0QDnagSPy91oFxGr7A+3E9OfKzKteGN4BhI+IUfV9R33UtpOYESi8IhgtYJ8+K0z6TZ+DeIfuu+O9cSI9ynSkmZnuCEA8mSL8KpfPlNgiMFJ1/8UotlDWf5cUTklk+4Rtn3CAY19esYCmBuEMwvICKJEITkOoABMSuKCv4Bhcnz/UpLLaXRvQdqFZu4cMFhYjHDc0OPpzFYF7pokBSmV4YebASBbPCu8hauzXyh3/q3lu8UuBDKoqyyE69YOp38WTYk54/+gsolbSRJC2IE6wviZe4WWa9ndRh31hj2bhPobKXLrjAoWF6QygmHuVVnuYxTN4W0DUB9pTVdTkuE3go5A7gAA"},{"id":"UnstableConcoction","name":"Hand Of Justice","recipe":["TearOfTheGoddess","SparringGloves"],"icon":"data:image/webp;base64,UklGRgYCAABXRUJQVlA4IPoBAACwCgCdASomACYAPpE8mUoloyIhrjQIALASCWgAnTKEgsk9PQQvpA8K9DXfwyP+zRKWLRrNwU06S7NhmGF0PLCMtfwNZgV8y/I5onHQ8HiWjp5V2y2A7X8x38SbaQRAAP78yH/TOqBDNQvCIeqTMnSujukGyYjswHPTv/cPHIwZx3jVr0l/wFNd79+UDlIRgmoixCDOHN3pTVD3O6Ks7SWAITDen8NdBvrm+6DZFq2unt0inuMziD+vQmu5VLOTz83Qihd4fK2Vdp8GcSdWqwoR/QAcoYz4REKkFAcM7HRdIcC3jYjSDWa6pIO5E6ZcwrHUpP9Z4NdQpII45kWr3ZWvWeur6KEEVuqdmHU9fXg2zHurE9zxpKflW8tSPMnbYO4yPHlso2CzPgzHoCuRveB/GNfDgY48puGW48h384RR1mjyFelWGah9sqe/tw6azpZWqHsUzgM94+ZifumXFIkBuuYe3BYWwBmhf/vYVM18ei4pq1kKD3/QkOCH/8xspmWZcOXH2DxIVFhhTsTw+8neroCpmRZFGYQIqWEhIqotorh4TMR44Gq0uiE124NXBdX5FjbNT8Pk8UeZb1ev3ge8j+IEmQSzLSYL86C3rXpY0ud38H5N5lozSO+BcGkDSgDNszjeuyoIMegBW+SgJ0jCRuLtM/blewAAAA=="},{"id":"HextechGunblade","name":"Hextech Gunblade","recipe":["BFSword","NeedlesslyLargeRod"],"icon":"data:image/webp;base64,UklGRjYDAABXRUJQVlA4ICoDAABQDgCdASomACYAPokylEelIqIhNVgNUKARCWwAnTK4wJlm+Oo2ruUbnbPeYDct+pc3l2sZ+DPix9n7oTRAtCmiePT6F9gbo5nH57tfttXSMHI3VsTSd0NECAT919/PaVmOJu9OWg84B/uw3x/J2MBrsfNJcqZERiEfewAA/vbeAtaVasUpoTayEDlbvY3pSQ0g8cOUzwAe8h2O2czt3VeXwKjpIv6X0q/7O7xyn1uaPNob77VzfndPLcTcAanfoDhE5+iAA9f/5QAX/w5Y/9oHZv2vwJFV1605bzoXd6ALxAKJd8JEDlZl/CUaULUbni1bnD2pv8pb6efyhyAkXjQHLW6V1Nof/ONKWkEzX5Jcgstg2o/WpRQnQM+c/T+3lYPoRmlHiFDDXocRQ8eCSxa85pENKwOVAnX04HKng3nicgPm3kSEpezhy4GyQ40co/mcFlJpC6/opUKYj/2q0vhqGhle0GWCMhXV5FDrwC6LQNrU73bPDH38gMMj7zGTOjI2MH4I7jap72d31K5SKupJHmKTt/Wc1pRP0VqATkUUUh/HoIDmpSFl4VVuA/ve599IxLlqn/CIPksJPlxT2t1nEMhNGS/Jx597JZUua7+6AcwOwjKiZ7cz9JS26EQnBgx+mDSII3spIKLujaS7HvI8dfqPOOjn2OKNL86aQmfaE4NPY0HXsYxPYeHQuhWQ8tO2PSPLDo7N4j1hvcLyOM/FEu4HM/8/5q7mw122dwbSjjE01YlZD7T/Tc9hIKqYt9pYed3sALh0R+J7m8N6np/3PgTsFqKzdp0GUsowsy6cLlqCcxrxO+qWOCOQafDvjU7iTq3+ZsJsRqXAl59f/5K2f/qx7tgw3Wyb6Fh8ztG02rlmHOXH9B8q/XXbnTdMynPO/9zywuQ6XAmXtyryrB2HXWB+OsQW0NiEWehr7wTA+w4P+pljZItWjCGhFA85Lu5ea/H6yvqtHsS1Gmq9llR1QKNGCrrK8jJA02r61f7+34aqO298lQXr3urWpSzAYagC0ACUjkVUt1mIr7k8zKs+0wwxi+e9w3fUyK99C3rY9yORjVMzg4gAAAA="},{"id":"InfinityEdge","name":"Infinity Edge","recipe":["BFSword","SparringGloves"],"icon":"data:image/webp;base64,UklGRuICAABXRUJQVlA4INYCAABQDQCdASomACYAPo06lkelI6IhLjv8yKARiWwAqScXvxFFejQgbdG7nt5dnzRQF1b/m6/OW1pg5mPkG+pw9Pktg2YGl9UnR4UruMwgCwu7jtXZMx8xxm6EpeOEyn/dOmY/ZHmOxgGncrZXqYilaD+9N2QAAP36QQEptvPnAdt4KaexmG6HUKFaKfHl8LRRdoee8+35orfOegWwLeX2kAN10kaGJZo/x+1S82KDUEMp9Aohr0W7T5kfe+b7zQjuiHs2dbJsfcQDVka4rhhqo9yC23FKWTXkovJtldZkUa+AemqYR83cTq8jYfGBmKFkNc4fvXaQO1bkhPxP4xoY08IAJ5GR3m/E/6lffy8OVFdyYNo2JZOmqdlsXuAfPfM0KcjiQBEuiKeC6SYK4FFjXOuZzoEbfZ3PvLzz4sGdKSL0X9RFRyNKGQ1085BbHWhXCzauktBhQrujVNcvyvtSy5FJLNnyd9d5JYd8sTJUPnXZ7x/0tekowiYugyZ+TgVNGgdXn60LnZtd8g5tB3RiqEK+49mjtAZQKcQNIrYJKI5fvnl//LTjQ3lcI9fJJiTOjotErdB1Sudio+X+k2+M7ePfT6ddntALD7TQs7g0x2kC7M+Ylk3hoGtFCEXwreRmbXJWyHtfryrDMDZJpf7wqcUFWksMjWmJP7RSiQDpUVAH4+ek0yZwq+RkwZ8G07cxaaOrRL7cddx4HTX0WacSqjzKZ6TEf0osKj4BuDhnAaH8YskuKPcRSnge3K/5b+0Fp/VufDe+XIjtWIaBQK3lzXwExLEoozf75ogWGizDyM3qGhgVh3tDD43wN296j9J+I+Vkxt8pHbI37a7/hob/SplbPH1u+HXe77S3MYPg8Qf4xjU6nb/Eo/+FQ5jp/qgT8BEll/LrxHqiEXyb9ZqFQ3fM04hexffjEJdxmjg6SXjy4HxxnpU4m2C07o8mLb3Umr/EaXgcIAA="},{"id":"IonicSpark","name":"Ionic Spark","recipe":["NeedlesslyLargeRod","NegatronCloak"],"icon":"data:image/webp;base64,UklGRroCAABXRUJQVlA4IK4CAAAQDgCdASomACYAPpE4lEeloyGhLiswsBIJbACdOUFTviX9p5ErQahuha0JLqKN47/cf0o7nB4P10gQJyGw1jQvLIeG48N6i9Tnlb35TxeV7BrK9jsf8KRaZdQN4Q/ihfSdczcWmJG9doBnNO8Q9UTTRR7UA6rHdXsAAPl9araCfRbIYb5m0swWfV60L0aya/v6a0cN2xDnkDRd1wjcvjSKytkcJG7v64yxiziF1y46fj3o5hLe8rA93euFCrV8yElwgjoozpd8EUeoNT3rAq+scgzuNrOD//ycqOCOium0eJ8H9/+P5EcpzM7L1aovbnpBp8HfxttfKvqcZ1e7jo9SrXUQB7BpnRJtvXoZTF8j4OZp1eXFe0jfZhBiq+D/Iwy9uzLkh6FinhVwdzIEiOy5L/GSY595CtRz7YDy4pdOtCyHMEklCHBgJMAGLS2D7i3oN625RL/nSZOKA09JXmOhTSQbM1F/aHsjfnd8iVZKPzuycyC8mwoms/8Ibu3Ke8/sTfCHoldxJ/4R2IE6pL+2+PU0Xxb5YKvVxntFWWKkC5N3wNs1rYL4z/1xTNGh3cPxmWZTklajJQz1MENnx5Z5lQAfvzKCfZxqqqcS3baXebvEe+ByHpFefb+X1enD8LFbR6rlnc1mIuHl9DfkD3Cp3411N9GkTorLTnUsZHOfC/CemaWO7nbypFwZAXYpv1Xxi/cXRysS9IqavLkVJd1GTF080hheeaazvAV3aeH9Mx/Wb1kSE+46YR7i4J75+PnX1DuwJ8lT9XBimrrZw5Q7ffn3UicfihpQ2bkkhjQvyQ/VO+FHKoQjiCPAqaKvycglNpMI0Ezs/5+93lNCQJs+YSQBhJOlW9turiYXb0ZZyNZZusdijsT6wsZ/GTWQkcle+B1sPFBkJwLdCAAAAA=="},{"id":"JeweledGauntlet","name":"Jeweled Gauntlet","recipe":["NeedlesslyLargeRod","SparringGloves"],"icon":"data:image/webp;base64,UklGRpQCAABXRUJQVlA4IIgCAADwDACdASomACYAPpE8l0iloyIhKqqosBIJbACdMoRy167xxO/bYZ2Y3F/ndGBoQHULegB0tPkZ1iba83pTCBnA7l1EJYXvfNjvFyMF1rrenP0DLUGrCivLFvQVK8otifBvtXGvbVFi1BveQRDXp3YAAP7+FZKvRTb1ZfzH8NEMXphe9aCwVMBRF0nq7Rr+OPNs5Fb9wfbK/SW0T+MBKRJV8766iPn3pxdKZwrToyRZ4Lvp/rXt97+jFYfhjUwS28ntZaD5Xvav/EACmj+1zNUV2MXV2gn5BZAWKNm1ovxFaXPjEgE09ka3f/srI7qAN6P0Z7UisYGf1bdThboySHo/aNSd//uKjIbXItz0fZX/djlYMHJvgq5RPwDSeaQcr3y1jPCTQGiB/I2uXhNse6cSFE05QAcEPGlYGG4x47vzV4FcWbqMDld5FyWKZlC+iYCOFH5cgN6tT1s3F0n1/z31k4xdDi9GIaiyJ9IgQ2f9I4H4IMpVN3XxtrSMXzZbc1LNCF99onjoRj5xGNOWBrDkuUS6IsWNARSvyvR6lVthWUGQn4luEmYUJEVkA6NreTYt37K9pvgKKIpp2tgHWGhv2J2mUxbnHcKEdAqJmE76Lods9fFlAZMg+FZ1hGXWGHZmEDmAN+Vjpl34DN2rqxR/7E/QvbN5o4rkYjPXt+LtvuSt/GGkmZqtOhcbgyfEFcASMffq2uvKWm14btNnD3F9spHzFbacxByflVlb4D/eV3PB2AcIroZCbj8dOT3msBRX+GT/so5vN8me0cAIgKrEDJ58vDX8CSDo8lOagrU4zzmtlz28yCygsENqnwxsNElaZVapV/kPFmJA4u+yBTUfEtggZcogAAA="},{"id":"RunaansHurricane","name":"Kraken's Fury","recipe":["NegatronCloak","RecurveBow"],"icon":"data:image/webp;base64,UklGRp4DAABXRUJQVlA4WAoAAAAQAAAAJQAAJQAAQUxQSB0AAAABUNq2EbT/wr3/jgcfiIgJUCCVh8xgxJeTjFQgBQBWUDggWgMAAHAOAJ0BKiYAJgA+jTaUR6UioiEuLMigEYlsAJ0yvXrvrV3vbNDS7ZTnZdNZ9CvpZZ9ry42a+6nE3pU5oHkJ+pPYJ/V/rJCtsUhBd7zl+zWRJ1X4G/vBzbj6bV8QwcxOlxyqZzb/YoKSU8besskeU/yY7rIvuk+nTTDnIAAA/XTf79eWpJo6+5tlpvrdxHN4QwLzff2fSSl8M8tYHYFoT2oq5kxGEUpj/1Yk37Q5aKtC9iS+YbIIjsscbr/A+3AsMcrHZeb5K5HEVz0OeZI0mdUaHSu7SBmN8ypNr/VPe2poHbr4TNhNDOKNiHOjLuPFY9QjfcAGqWEf1yqKJn0lAag1+nYqdTk1HiXkHt5B/YrFMuUlc9tlJ05fPENf64Z7ZPs297mmnlAYQvOSOJgIFiudjSfAFoipRIuA57qENdBz7vXNMZ0bKYAqdJEviZFomutjX5frSEu6bzy0xbs99JlOl1VY2t4md/ZM9V+Q2t2h3gjTe+qpZER90+5SGe5P4Yudcu5fZKNQcQ2wqH6BvQ5gwjoZyiFsYi/z7YLfverlZQjfxo+Off3W08XhzPC863OCF4neLrL2t2/CZRU9/v3N1RuPm6SDtQOLu0sp7Ev5RJEO69wbRPYER0xqpcpBr93etAhYKgrutXtb/JiMZ6GfYIC/2sbyRfgfQYgZtPZ324ndsLTT3LPgpXpUd/Nc8HvzUAjogqifP8YaGoECPyG7tydU9RYQBBqku2lsF047KELkO2dL/8coi58mbRFGhJcdPwXm012Goc+U/QuVmIrckcOaVqvxMRoxnrNdW6mVFZifTMM4NFcovpxb/NV4vssvNU+fYyDut//mfiGAQQuuZ7ZJhf+71+L7MMKpqnbrGoSKHrowWz7ErAAZqRhsX88aioUcI5BCmTv7Bi3SgtOym3SH/SUmxpMEr3T1Ju0X/7AP4Y9NfAGY1TPyxKvvkPwfAOqBr6zm1K1bS7vl0vjcAfoYuXQXjWkBIVJCIo0L0J9R7z0ZD99hZL9yQFBUsP5wQ4/1kQ7sKVx4zz98Qmcm5x2/mjlxStDO+AGtV1sdX7HjAINeBGozwra9tFOqxGJkWcaaKdPY745KTak34KcWDOwfptY1mE2VGTEUX1d0MQugACcWxAAAAA=="},{"id":"LastWhisper","name":"Last Whisper","recipe":["RecurveBow","SparringGloves"],"icon":"data:image/webp;base64,UklGRgoCAABXRUJQVlA4IP4BAABQCQCdASomACYAPpFAmEolo6IhpzgMkLASCWIAgfapAiSV+huD1Ay3tavXvHI234vY9SZeMBEYZxMR8mtW98d6OqiBdgGzLLwSPXxDl0kPZOCtAAD+/m1T6Jezf8KvbYkMcWUcdI0wRYR2SP048GpMFjk3pXu02fGtLFefxfzpu5r9IFtp1g+jf27d3sxv/1q7imRhsB2NjQ4bOuiE3zCZM2nT3ahLv8GnccX6vCt2u/W4UfmYc5Z3Fu+HFEiJuOrmFp8nH6nXvyJyg8DyVtGHMyNcUHVpcPd/GCqXNnCx+87z0gY3qNUWGPB5lxgT2v9QefDLhBE/DSdihNPAcZFf+JfSwx8d6YE6xIN1L5Yxoglf2SXTxYd4/f/vWDcmQzZlLmhOpxjBw+pi7yL4x6LyZlUsY6Si+hkPtEcgf77/RTSh9H1px6qSGtCj2uGBDic2zS6mejunoj78GZVtWq/dz82dP6OgxyN6pAtIDY7+20ws0LMfxXW4imphfYbwpfj0/Q3CC331/v/RmH7aaGC/hPmrUWCHqtXTqt4ZM8JUku8szk5jfuFNznSg8YYxvElcy2k8bm4g2tkdAupuBEh75U8rDW+wSv2pUq9MGxxNnzMg0ZWszkBL4u5rVMzgQrG8cgH3A1QuBmjhP/6JTFxuSaUWqxXducjSpu1YsAA="},{"id":"Morellonomicon","name":"Morellonomicon","recipe":["NeedlesslyLargeRod","GiantsBelt"],"icon":"data:image/webp;base64,UklGRsICAABXRUJQVlA4ILYCAACQDQCdASomACYAPpE0lUeloqIhLjv8yLASCWwAnTKz/4Oosqo1Vu70Gbc/nstNA3lv/LzSkZMNflt/WPXuDMGhFZOk50Q36cSTkjhVeLtzccOBue0sV/hFw6oa/f3DL7v/yvRJ6/rbJ26rsiia2z+AWWdvf4AA/vwC76v1Er6KS+gv43bpVpKrJnz2iSaRieJzRAizsobyS5EdxRjnM7vA0glZF/nqt2xX03sYPsTOBJ+TB/LAGbvvsLZ77bldFI2lkthcoQwqCd8our9ncQHAJX+G8PH3h1TUpc8lWB68FEGDuwncUU8ZN76jXYrRQDfCPq0dY2aKYiQQ7ptfgDybt6cF3AtbfwcOuxSD9nfUPkkJRzxNFTEK6eu1h062nNheClxRlvHx16N1AyeIlC2JazFRjgsE9elvBypZ2f2kGXWRNI1/57nXuhxU/vomci4Yke68Bzk3bpudf85FxpsuiHaks5GBiRQ+1o1C/Ymh7TE9SWbfh97hi0unKwvlBTnj7cXYv9KZPCEeNrdfj7yGjtXbBb166d7qm99lr2+Ms2jJ/xk+WXX5ew8A1FQ5Swf/GW9Xp2FxLQN+mazFLrnbV/njid1RqSmxHNY30bDPRGwwhI7bL+PkTNoCJrFjzzSivQnF/iAqJi4oLQezRFGz8TH3FAt89sXEq7qcSii77YfPZdlvwEJttyhrSw7LLzcuxeG4JqKz+FqPeCHVvVJ4muB+JBQXrhHkS4Lhq8hJxKeWLe5ml/c0ZkNwGM3yuR/26xqF7jBzj6UKmTMGtvfEw1/cyNW0Zqw/4kT3AfzRX4q6L7j+pelhpcXiGs85H2o5kib0s0ZhVPEyQlrPF4wCuneVoKvsNFsVqeqV+28fJNyVMhrn9887o6wES/cf97VQKUseop/44ItHHDmi+XHzj8QQCQAA"},{"id":"Leviathan","name":"Nashor's Tooth","recipe":["RecurveBow","GiantsBelt"],"icon":"data:image/webp;base64,UklGRoICAABXRUJQVlA4WAoAAAAQAAAAJQAAJQAAQUxQSBcAAAABUNq2AfP/y528uCAiJgCahDqpxwRNAgBWUDggRAIAANALAJ0BKiYAJgA+jTqWR6UjoiEuO/zIoBGJbACdMoR+N6r5kVX6u8UTbpc8bpum8xlf3bsSNKC/e1RLu8u5CVFTfXKQ4UarHpogQLi7gRuGsH7xksfKHOpTwgIUubMdRkFJR7QLbAAA/uYBpKvPXZhxRom4jJFF2jV/lv9PapnbhkB4ebVKzcGg+H/g3fP1Et7yhq/2KfZi92aP25ODn7FM617MepYECtUIPx7ivIwE5/GdPd/+CI5zlyi/VAT/zo0F0miTOsX34exeeZqeYwJNFL57vtFGfbThsex6WoMy/TyfNfDIHmXkeUlNeanP8W22ekhkD/TyQrF2JSe/WxTzDD27ecG7fSX4hweFzMzNn2lguYaVLVE3/DdHN1DptFBln9PFftuiL/RYVPfNPG3IVubmzOOn9P/fg44SfeC0AMo/317f7T9+paFA4/fI//zkFsAXdT8mKmfmIxNST31cPjrwUtFh0lX9P8DYZFWu8nbYzQguu26ZoEN4e+LEB2vc29knF66Oy7mjPhCNF98yGp4rst9QksGS4Ssd6A8poLx8nXLbGASXAJLhHimT1cVK2DcyymGGSbxDoKCvbGh2OohsU73kjMg7OosNu1Cr5xC4gHKuYywy3WDbZ1HGMLUHIWb3k7FzUD6AWvJtvIMnkpXiahzNK6U9Wqsa3d1yzFs6l6WX8Fw48ciNEUhr0r84AyCEFfdHgRy5wvaJnzZVK1AK4040fcMQ04tmIBXXQrky/2BBvJTY2yrYSbGobrKAAAA="},{"id":"FrozenHeart","name":"Protector's Vow","recipe":["TearOfTheGoddess","ChainVest"],"icon":"data:image/webp;base64,UklGRqACAABXRUJQVlA4IJQCAADwCwCdASomACYAPok2lEelIyIhLi5goBEJbACdMoR84SRvu+/gfbeW7Vd5YK/43OHPuI6A5Xp93OuYD5eBY/Qs2LVRwxQ3kuoT5cKPYTdcu3lhQIANrzDgJiv/4zkhRxI79LoGPG0XgAD++xf2fDwZn90wF4DogNuecAqlmML4zsCEM3Kx6ZgTBX+FXoCLCllbTpc2KxDCVuDzrOQqEpzepv9VUf/UxjwtUYIquujFqT+2C+/fxKvEEC7Z0z3O0CTqQvzltpyMjPuUfbpa5snUgo7jLJGYCgzfEZjnl8AhYj8fKIjF+19SvXj3OrJWUV+1wbER+uL+k9ACcvycXgNUEzHj8isTzv1Z5NROo+vmQhCrFXx0oj9YKh8qvTnwmvx7JmTyUgLXUgverNZQ8tlmvS0YiA0frmVTNgWcpBvVO7IqXbLVhlANB/kGBHhwq80Co2w9kU411zhlwGUacT86TbKWOrmamh96yOKGWMvb9RXyT8/dMKT8Gdlzz10zFE2JyBwrgsuvh6fRxGoD1YGIqKFVFItFwSyJiVxi3myVr3JCZbwIxDj3Yf9OokuLTYnHL62Urq2BSOMQkQmc6mk7otLJQFy4U47WGNkACZtjAxxPKfWfR+iz71noyxawYUOPSmUlbKOwWiZWTmL0nT/7JZvTeC2QwFf/8Gzb3zNXX4fuRFTItdrLJHS3RfUMgWtbVtELt61MZ/pKJ0j3T2uVzVdEsaGQViebJK1dm9UWzP/pupC1M+QhW8lS+Yfzcuz/QS23V8Eljc5D0nlaMwyhuyO9m7BHoI14yKWc3EjYl+7HDRGPHtLu2NlybjXRiB4rcX31FQ7MG2IVmx/H726jmJtFoUECwkZ3gasf7VjPEvqkAAA="},{"id":"Quicksilver","name":"Quicksilver","recipe":["SparringGloves","NegatronCloak"],"icon":"data:image/webp;base64,UklGRiYCAABXRUJQVlA4IBoCAACwCgCdASomACYAPpFAl0ilpCIhLjQLMLASCWwAnTM0StLgITeFLegDeXd5RIkIUy4MKprKBysIKts6/j99zvY9CiRabpTpSXzWfjgGLMSeHUpSYiLtkY8T2yFnwpQAAP7miPIAA3Oe/q2f81uyvQcQmvkWDR+JFWPo3t5Y8lkUxOk2APHdEhFeogHkE+7UODraKinCxQwC3otfn2GWlhx0bcnU95he/+ODdf83T4KwhP2pOpYC5b5OQUNemYQRL592SSeDUX2GrcCW5i467KpmjDyyAQ5z0th6fqkNBVqBZWEqBcOOKEVLJgdNDK2JWQnSm4832N4GNIhRVPxjgwM8P+f9oliQtxVZ6W0GxHX00cyz+K32xxgxP6uv620NX8XGrMjUNv81FN39I+s8BUteA+TlxnNBobVTRkxZVDeIynfL016BNIRyflGqHNet+yw1MRl0e1orrqIugcyqryw+STGlaRRhy6R0u9URWX57qsh7hefdWOOuPwdeuJRgKUbMFfSKD9o27ozSq10QEAU5LuD5GmRn96EuOuNQWOqadP4YJjx7wIv9P4hjKRlURFQUXyV2+zwvbJggAZ4tlzprAGtdRRbpCdDIUPmW1XoyZ51FijXeaSu/S0hD3pVMgeDIH/IByWyFHH+hB6jWz/aoxdXbMh1JyWWJ+OXX3HDz2HoRah2R7Hdxl9fhPgkrX+le8vw4lTbmxMAA"},{"id":"RabadonsDeathcap","name":"Rabadon's Deathcap","recipe":["NeedlesslyLargeRod","NeedlesslyLargeRod"],"icon":"data:image/webp;base64,UklGRv4CAABXRUJQVlA4IPICAADQDgCdASomACYAPpE0lUgloqGhLjv8yLASCWwAnTKEeL+W+ZFZGohFBhifmnebeYvznPOq3zfeWJ9Exjlgac6aL5JPqomoqWQeEz8uk4Pd1NB91SD155pMKJN7yP3i0qoaIlvB97Hi1fmS8ZnZNUQt+UryHz+qoJA/u2Xf3/sAAP7+Svhglub0tT1BK2k49FVQcoQ4ATAPp93x2ocM0LH3qYjyURUruf9JB9hI2NS3w2A8qDVclgB3j1jGIkftncj+h/zyG+x110bfiOmFnz/gIvJjL/WUGfxtFY3zDtxYXp4a3ByTuQhUzXbUyJJslEaXW+2d3xYRpuE8+JA5IZcHylC2GzQS/UwtAA2b7fHssBjrcZNIMY3oN0hu9H7BM9ngA7eEUUCvJHI56Do6Z7Jg1MMVAqcO9u1FJqZu09CdiVTc+sYO8iRMxRn37YWNm9VYEzQt+krzTs6eC0I4bDXfjX1t5Vk1LJ8qGSf6ea0c4buQeYV/UHard67PBDvOecotpmYjc9C2NOvV3jdqgVcfx6DExgfgPna7Eh0tBPmXRXJY+O3wpbDTxt7PjtkRZo7AMxasSVNf/fHMKrPcAHXO2VCyZGSwOtEhB9PMpJXeSvLFqc3KXE7W8uQZEoRDpcr4ET/vEm394E9d+SSg0/xHdigct0QHe1S+CKtdXNSNuWqlzS+iaa0/FBe1yWWtLk90EC3L9IP1jIqq1qv8ddg3QB9T8BA0OalueK78zMHzo6u/5n74vi9ZvQ7xO+2MLS+PibhSgE2QqHEhbmlF9fRqx/js54vOD1tns8pUuYoaM7QT/ox9txcADOuQyfQw5Q0ylKm/H/gsGvlxAs2J8IUCVKw/N6HLrMG11YAergMmgbMzobYZzMssN5PAOEic22LvQu8Silf1ANWSn9YVf6YQYfMDDm3E+d3uIDzAzji3BZ/Clcm4m7qYhcq5sbuUaONGLpXEat1rjwQFZcf3TsLrx+siygJ94qs5W3esxGWaYAAA"},{"id":"RapidFireCannon","name":"Red Buff","recipe":["RecurveBow","RecurveBow"],"icon":"data:image/webp;base64,UklGRtYBAABXRUJQVlA4IMoBAAAwCwCdASomACYAPpFAmkmlo6IhJzgMkLASCWwAnTKEcw/M+ZFTemIH7hRbdXcV+cB1QG9AAtbcHJo6byZtt4bD+CIdsck+xxmltVuv0XXUDGvSTuDlYzS9g2eEZELzIxmkEAD+/aTh4H3MHY6OhHPlTPwiF01IksW2ZhMoX/xPkzBiwSvw7BwE7ONyf0iWKxoXPlona8jSBd1wQ85WE/HM8lTFSwi7i1N4S3NM19BIJhU+X2Y/Y+uM7zaTAfaxyWJHo55M9eFhPKqw7DrES8mLdKpSznZwn4d5UsuVdascsOD9s09CgYZpgM5b+8fev8G2SUyZG+jkIT/V27Bg3nK6Km3i7LXc6l6sHn4dc/mILRceBiYTHJSWN/ahLLzaKgHzMpiirYEpioRUvFpFFXoemSuxrFFQi7IQz14m5vLGXJOVMwnoD1ck5m3jUbhz5VyR0s+tAXb8g4l9ryK2DY5NSCc+8PQjPIm/eeiykZU22OPu9VYIF25LXdaklrZbqeUoa1qvPsSa2LOqdjBaS7uwuYYMkIqxQaGDQhYuVJ0AYTeJhnQ3813IrW2m98iz5mvvDKuC/UQus74T3+1xW12cKEXTHapv9wAAAA=="},{"id":"SpearOfShojin","name":"Spear of Shojin","recipe":["BFSword","TearOfTheGoddess"],"icon":"data:image/webp;base64,UklGRmgCAABXRUJQVlA4IFwCAACwDACdASomACYAPo0yl0elIqIhLjv8yKARiWwAnTLCOSyIq4/WKZTtlvMB51XRJdRfvIP+E83IwSUzzyJagAjXz2SxG9RSBopkHG6lXf70/1Mff+r2gOc3YpSHyej1HsZIYgngayyilpFwrEAAAAD+kZC6uDDFnE7gOwDOf1fkcqT4EkWQyYhHaHK4Qa+7IjwkcVotyZoIleWnKDaw44XwzrnI+mdZQEc6I9mHYsBfTts8jNfebos8UGnhuJnekgH9bthM8Py4Su9/+dqXGqriiTAP/psOYbnhNKTlqKqQQ8xvk6hUxdRDqA+CtIHzJjuXygpJDSXzmqIntD5Ma1PsL+IskpIqr3VamhcGkee1XToqFZRc7F9Hq3BH8e/47qBxfMN76KU4Xz0sCWh1RsBmuLZFSwNbmUY18TtceyWkSM3hn3G4K/01GGiz898KlMX5XtxppTtatBUeTR0Tsuy+CKyTsHG/iWe+BM1aUSHem35VQi6uFlTz+RHvw5Wbi41ZIkNyIW55iKxPoik3MbmwH1Pau585P/fBDMCUGHN11zZP/V3qybQWJAHcNw6XtjAWgPIC/KbjLonFr3T8DsU7KjSvZFUzNCYZ4NVWk3rGCeEGQt3sa9xG6J+/jqa3KG/EYW0iWkfhMmw/oRRSKxhK5AwTh+B+94VIwiDivxwplxPsYErYQWPXtsZS3xfYrYdSVa+90fvBg+GH75IdTW63bgMYlus23RpQ6xPhvUQHCSnAb/Kj5IqJqAzTxQ6adjyyKmb92ed+gk+cIAjXI297csYLXwxCX5BBAAAA"},{"id":"Redemption","name":"Spirit Visage","recipe":["TearOfTheGoddess","GiantsBelt"],"icon":"data:image/webp;base64,UklGRl4DAABXRUJQVlA4WAoAAAAQAAAAJQAAJQAAQUxQSB0AAAABUNq2EbT/xO39PPhAREyAMoCpOmQFI76cYpQCKQBWUDggGgMAADANAJ0BKiYAJgA+jTiTR6UjIaEuLMigEYlsALEe1U1PtfIE9F+3loqBItCXy3AynpE8JxqqlGZ+QD6lFn4kbrxoYpREqqx0zGL9bUvbupIxFdmjwZT4H3qrt1whw5d/s3ybUkQSo/zhYD/HS2AwCiYiAAD++V66TZOnNaBeXJDrE2dcWHSkKQu/ZsRqar3nwf8DnC3lBl4/OYNl7f80gPn1ExUphY0UHJXStdu48CllQ9RAVcP/+RYa+Zy6o85hk6dJU3xT6PmfjtKR8Nok72OU+D3I60+/TVtLfOrgMJWZH2CWRYF5ymrgQIHs6bXjxDn+tOqWl3gYRKkoOZzyuGF9KamNxKltYy6ycHCK/zbNtwfp5UBsUUhpeaR/NG+Ax8cFxqOXUQ94L6JdA5RUB2IGiJBBJvp8mP985DSCm+PezK68Eth46H10Qz4O2vj3bW4DbCxTDKzrFyfMTdYWwMFGoqSY1nJ7JBzfLvGd8husSeDYffnhK6G2HmxGCvyqFb1lH2xC8BpUdhXXLvwUdgMuyqNUv9r344i7VTEspU/Q60R0zf6dLoD/4asOGqi+41dPpv3M4ncO6KAzzKUKXD/8azmsi5w90Yn0QcXJDNmuOmr/J7a5zIPutRHwhCe/lXWi+Gi7Y+KIlie+Lt950jYMO9KZ+ulALUtpK8vVjtSw5In3Ze83ks2j0SwgCmzwK5BhAzasoH4gVnKg9H2NADvChpiCC/RaPHBOQQPbQgtFaVXvcC6i6qM+sig1mHpVASDmYqsJOHADt79MsUupzSpUPTXJjQLx//VFK+r/+L+GUVu8SKN3efbTOZ/XKtT0M5gQO+Hi2TB+EuX0usuqtODaQTgaqSgPHah5vWT9zuhuIBLJ8ZHDZtuvTuhCMbybs/7/cdoDwozvDdqaeZnhDAo3L3g+uhPwf6BTvrP3vb4/J/AwJEbsc2V/us8qL5ldM+iz/v4f/WabM+tYi70pqK4tA2FwR75DoMl9S/yN41Omf/aMdGrJDpwzu1mF3LvrmNDLNiRtLuCDip0vkD0aIX05VsVg0yDHqLAA"},{"id":"NightHarvester","name":"Steadfast Heart","recipe":["ChainVest","SparringGloves"],"icon":"data:image/webp;base64,UklGRlYDAABXRUJQVlA4IEoDAACQDgCdASomACYAPpE4l0gloyIhLigAsBIJbACdMoR67I7rzVqiuQ3NuHzy+mMbx/PqecEQntYSRLFUxdX5NB8iWoOKvcNGUdyGCGSRXwd0H9Bhdc8I33m2uA5ipsOyL9zuwKb4y8ddEP8hmW9lorPGWo475Q54rCfuQCpTAAD8+8lCbKvae/NbdjBqYJSNfDdM5ePRjU87A/gXaCnmLQ2URsdj/V7MhobGWiXXgx2uyzFO1ajHq0VDNuHmksx1djYaBLBQLMKLY0+WgA0qalWdoJg7oxjmP/OzObXfkoeKI5vytQNEtPIxpTcNujBEROWWaPhveN8bAu+a8KhVkSgNrq8nNQdlmQv5699rUFSSa6lia77wpH4u47+ONaoKKeb+n85cQ25NbNxt4IlyiD5Ieh65k2T9TocBntJArndmf3yXnlU5qVakxTfhxfdlfEoxFelVXzqInrngIg0+01hIal1u13+kyhgMY84dg/3gfCoDnlSLdt5x7XB2OXIAnbxUBhm5aHWtIEkchwEiklt2NtT3LM/uAnXrPnp9CccofOGdRmICZEGB6vOllEG56rFfS/ncItVphFhFoo6Nb+CIXAj+4tTSPFOTPSrHc/FbuG+llXw90m9v8PBpbBT/2Rf1Q1sQyyUDsyHSZQaQ5RjPnQcynln8Z3ZghI5N8Lu0Rny5WMHylHxtxmHb7evz83z2Im1lkbX6mFIIOIdUFM98+eXdOGOf2dRIvy37gZdPMZ4JyVgA+KZBSAyEROSw1vaMt9NNLqY6ezyGBXH9tbwgRZkGRy/fsCn+K/2Twjb7nV44/lusjdGcaEHSvqcqDSrrfycS/KWXSSr7D+hvJ2YVxFAW9ut5fhvvXRG10JldQADF0+OSnxjgo3N6hvcf6+TbddvvIojce1y3LAs4R6k/r2Cle9uZQylaZ1ZK078cXgPncKXR13H/P5MQWVDmrhv1/+xbsNe3dgtZfOTf26QFAn7uieul5mEkolpTDqH1CddJvLY/iiPv8w4mabKl0IDgzC4gj+hdIPmTY9P7XkraYWSbzKVM/T/ro9xz3joQ3FSnCNFNbYPKzxadYEd1UsA39yUtXpg9Mwjxj4unN9TSjWClDUIJuAAAAA=="},{"id":"SteraksGage","name":"Sterak's Gage","recipe":["BFSword","GiantsBelt"],"icon":"data:image/webp;base64,UklGRo4CAABXRUJQVlA4IIICAAAQDACdASomACYAPok2lEelIyIhLi5goBEJbACdMoR2jIEr/XkDuwstvxNPM+m5Q/Z7rHmbmj+Qz6nFS75nEt8QIViF3RkBq+JxPiQUk9hNaMWzm2g+aePlzBsic7sHZx5zu3mF8klWTiAA/vxkppCjP3fFnYsJbHB10aJ7Gul6Cj7WaD56ynTc9r3IxoCEpZN/JCSuhCU9ag6pfFX9Bkym200Wuy1Vm/z5S7w+UWxjNzR3epjSb8dWogakvyE1ewC38ey8c9siSviHkDZI4aqkmXmtRy24CQEGnNQF8HobVnZYPatJaF7TGpM/OopvYHyBHYD3gNOJve71YagheqXn6j5syGvWWjyM3Tm904MsWq2jm95OSbTDj6bzt/OYSm9qOFlGMKN5aiB00b7w+DyOryhANHc+2LcDWeJ2SySAcCve+a6rdHv0WxTunixXmAtTVGCDyX0smKP6sY1NKibXFJgNuXk4ZtgGcvKB++Hdkc8MYT0BlW7y4LA5W4VOQfpZ8AuoQC96B4Tk+/7dju1QpgMAFn+dkfCjE9mmne/ntYosnxpbh7wcRfufUV33T35qBvEI3odTqG7CKZ0Mc6N0J8ebFyGvh5Uk6FmEFH6I4yillkdCHdxGhVweNjISjydHOA4QTusc7f2ckwTPYPPXxyD+0NXSCAULluyX0mWrLUMQmK86/zdzwrREQ0IgYKd2xPlrfaboeLXaW7rHTXeMwf9Lips4mow0ZKt2MR1DE3IAyyY5B6oxaIjQqBASZM+WvhirXX4lHwWJeuKNjoFA8T/Kza1+a3GQHp615eu7FyaDYeiiTKxA91aD+TYW9WcIGbRbcuziAZW/t3OgzmSbQAA="},{"id":"PowerGauntlet","name":"Striker's Flail","recipe":["GiantsBelt","SparringGloves"],"icon":"data:image/webp;base64,UklGRpQDAABXRUJQVlA4IIgDAACQEACdASomACYAPpE2k0eloqGhLiswsBIJbACdMoR9VIEqbU5CoWBvUXttvMB+yXrT+gDeAPQr/UD02f2V+En9sP289nusR8zfqvgTMBYGaWiaH47vrIUOVoUsXOWL9MRdgsm9kiMWgrobLOleiXKz/TiXqy5n68JOMsaHCDLHNBmVmZ+nsbb3q6/vAgAA/sHWQKjyZtuKxGHzu7j1HxiztKEGRj+YwpUWeYfL5mmJyezijYzYhbS7dJfGzp5vA2j8ZihO0Fc+6sI6XZoWfl3tWbf1vMHuyaC2uS9FjKJI+/Kd0x/7ZNk/UpE9//hOB+ZRr4huhw7TlnJtFlfvfxg/5aHUyBOZFjxp1ssNWOpmTCib89KUtY8S747issM97IcVO5y0p+FOzeHMfX4ximiIEXkZbRCVWnIWIddIzlibywA0lu0nj2H7c5RoUXf1WXZaHb5mXNeyoly5AXcEW8rzp6rKtjj0Bvn0Ol9S+9+eo6q/jgPWwFsmQyRJaX7Dwxtu3JT/FlPdedywtJ4g5CSgS8hc0Y1vLHpIO5UPv1loXhcN/SHFTbiv5jCkrLsD7/go9nww+FHHl6MnvrXg3HlLUq1u0DxAMXSH982di6pAAEo3c/oZbFC7F0eLBgk6/WPeHqVWoaGoXS+j259WxEVlisM5TLS6FL2g93B+IKj/X6gclAK8H8LZzyoBLs/8208/jtULtF4QZLX/L4tXHJ/ZIF3gBY9RZv6JzQXawga/2EoX+gpTX0M34tSzGRd2sO8GCBfKGFA7lT7Nsp2reqpLz3n52XUgLlJC1WNtu0ybpslqUy2oQIxCga0jRE6BO4KJcNzjNe4Xjfrjr5dG5a5tOnt6A5e2FGtxnff7YZArzYfP6/ldM8FbV39vNT8zMjqtttrOoL4YdJf5fXVlOflz22ExzT3uj4Qf6ucxbI59h6iEeIeu5QfR8cczv9Qezdjbm/WXyyHr3qsRaLEPBTHYHsSPriwLLKhB/vJ6X4ArNhhuLjKsxhJqHg/bRAGeA4u1EM+ZXgadoaXAkWOdJw8Orfuy27gzu1TNr4gl5QD2bdUC7wZfFym88ll3/ZLX3j2hOMggCF7xFgN+oLYGVw6iXPJsBlskw1Iea5xAg9ID1sK/8M8uxSxqbYTUQCo538zhchyGLOy2M+YDcInZ2adO8kZzVaI7GLpcQata2DEja6qYVXdXQAAA"},{"id":"RedBuff","name":"Sunfire Cape","recipe":["ChainVest","GiantsBelt"],"icon":"data:image/webp;base64,UklGRpIDAABXRUJQVlA4IIYDAACQEACdASomACYAPo02lEelIqIhLizIoBGJbACdMoR5L8B5glX/tesIkvsAeoDbk+Y3zmfQB/jt8z3k7/L0DvjX9jn7UTs7YS84jtIvND8g2oWLcR2PgUlR1x+FgcxIU0sWu/P/omaCW2jOe5GXwl/Ux3p5Nof6J92p1V8llnPPYRPsaUHzvURJanJOrgAA/vtr0Ky0If628pz7eGqJ7QWhHnjLD91QOYh1XEuCtepsAKVv7tg0R0iLhMck9X35/DQPCehdLH7zrH6V3JBJTG/RkPt5vNAZ2Pvgp0jfCC5eJcgxdr/VxNzOcVunL/RddgHkLcZqMJCkHM68W86eJrnup8HhCK/EZvErS4VA3ZuKOMvZLQckrMt8orvqqxyCPUoaUFm4OzXZrZIfOkgZuX2wGeYE4JdJiGGlB/LTUnDtWObH6Qn3bNH2BdRMaYDJvH93NWjR5F3trhSIrKRdRjy3gM41i01fMV06/8C2RfjF+fmAng8bazpe/ARPUBjJeE3TV7l26ztJAvonzxmstlrkciB7PsIU/2jvH3RTiYHq9dDzCHVth3B/j1FatLhYBeJFBMXJNb17r0qYbRzOUW8cjUVn+RWxcMBpcmD+PPsEh+3f5cFb5AIUhLw0jp7ldAPt3GpSsv+ML/Ef5dIPhKQ4m6Py8yPeX8T8uca8SAKulXTn7P+oGI870m5+yc9a1bbbIZx0P06gwW5mtWEV73/YIGo2KVRvXQDlirt9h94vXRudCPjTTX57xpz70t8Q9qi3/LgCVbln8ZF4wxGOO2Ibh8fG8wUNzF58n2Q8tl/ytCOwjcxpvutvu6Bkr5iE3/MuCVAyVIvsPWdnYjjrq2FOOMVn7XZ0Zc/XOn8cc70p4HCuZoBT4V6q73PXV9xni4lTRAhGA1l/9XHCH2JzRkH9u/HqhBFzt6sA3iIE/cLFDL4Udoc8xF4f/LXu14qHZuk98n3P9xxqxI5orDpyEQ7iTnZ5nq5pjZnCCDTDMrGaV0OW1+Wd5HX9F2z+kvNo/o0DDeuwHrn2rmoR+9Lvoc6QQOPs7RgPxhRP/bIZunncB+lJJmfs21OlEeYVdhM/DX58Ok14rZewj3tSGHjchrZdXeFm/ZQhQlh5Tq5R1G5qmDVwwAQPhGfiXBI4N7JIm9b83jUx9X1LQl6DawDV7qIe5xDkzMDnYdVtn/1HI6ujF7WRUAAAAA=="},{"id":"TacticiansRing","name":"Tactician's Cape","recipe":["Spatula","FryingPan"],"icon":"data:image/webp;base64,UklGRq4DAABXRUJQVlA4IKIDAACQEACdASomACYAPo02lEelIqIhLizIoBGJbACdMoR6f6P5kVP/tGwcwB5O/JXOA8wDnZ+YDzc/QdvCnoc+XF7H/7t0J3lP9ZRyST9/80QK95nvjr+nfYFFyfik5WJYll+YRMHw7aAU5U5LmeS9m/np5RRx+3rtTzzvDeV7TKEeym0UOK59g71RirTpu4AA/tObqHna9haxx7/gCciDQQ8qdDZxZ1Ava+rkA0daXMp8ukbj6lMtC9J8E98FPG2tHWomzJoLZ+YIKfUD/+lDMdOOD9/96upN/8qYRou/bR+aaoJy9VtzJ6wSa7PWX+SrD6VMDRyEVCXTz0QVjt5NuOdpp5XCKoF/maK0od3DzL7PkSuchG6jyN4tFTFBa0gIxhoE7LKKO6pMr2EwKYd5Wfag+1AREoDBiUw02ZeUXxPqhaXvh3vOk7xmpAxqB2kXWPZ9giwKFzPRWcEBkTNkgVAuRwkRF2MbsbroA/rnoGUZfGsl+jj/WTOyCW5/0Tb2le3/x4eNVY/R5INsK9wpWw16RsfnxdVKDxD53UerjvoWHbtfPQ5jwfD2VeDehge+Jv/QYL8RBwtMbGTm6FYKV7yaoL1WR6SZjm8qAD7oELx1IAGRuFCKPx9qHxsBJlRbactqngE3b7qp6inLU3y/Gm88x6u50Jj0zeXxipyAtmlW+K+CgbkQIlQ5O9GNWUoV0a8lJDEjdPol/dhCXjqIYgj1AMMH/d93tKjVme/vG9AluMacxVQ2KVtnt8x9nc2/s8OZw5a94h2UaoMXN3EI6Xlilvm3FcuID3RNFnVbdpo9nzddnl7Nmt+gxm8jZHL1AaUh4+1gf1Ue7SVj2d+1b4pzuv7pkxub3PoO6MP7OPn+RhbSjCm6H1Q72TmPZrdYElFiVUxIs1monkt8j5LEMLeBOZGZAu/lxnu3o/6DIeG0McZ76A78+nvvnf33S50E833KkcLIHOc0ubLUorwZ+FSAEZPW/tKJJzIa8yhqVljrS42XUcm2Cb2Z48ap76FB47NxddY/U2YvNY3k0kiN0Wr8zFqbyJx65M8XJ9e/HOOwbOXZmXxkLfezrPs8f+PNupm19mp+5E9fzmbzSbFjkC9zk3zK0YBN5e1aZl4uBL8+p+vLF0Pby517ljfDm2N8GwL/fCfjH3SY2Jy3l7wWwUJ8SllxLeQOfbCGVne8lLxUzETcamWTUZVDpoLi8/cd7vVeGqyKU/hTEQKvjo+c2YAAAAA="},{"id":"ForceOfNature","name":"Tactician's Crown","recipe":["Spatula","Spatula"],"icon":"data:image/webp;base64,UklGRtIDAABXRUJQVlA4IMYDAACwEQCdASomACYAPoUulEelIiIhNVqtUKAQiWwAnTKEen+O8ZDv22Gdccm85D8Z+hb0ovMB+vfrD+gD0AP851C/Pw+xR+4/pM1ibkxBvpG345XHBDSlTQvHF9VewKLy/37w8npWc8wIXnXv9DJ0jePYaKE19ZnAnqEsIMLfM183UMIuoSG+VpxdAX6J8kIvO9CYjeThYwAA/GkA/vNIZQ4zkgB48EnMRvcr5kGuS1LihqMq97LlDJxpgamCYsC6exrejHZ+Zs/Poy8hOwXYZDuCGnj3wnOLLdtHRboHJfyKzZ845LQZQ6Rx+w06frNkYISLz9yQ39o/DsoeihzcPnJnLZ7eAtWRMb3u38wstSjRl9XKNfGlMwriC4P9k/yEkiTT/aenjp//zXLJ8coGyREKE/OO7nbihoTZ8K89fSVHRm73IdZIUWIpwpvx92wa/OLPItCB3Er2dE4ckvC0ACNFGPTCaFecN714ThCIUYTViHEPDuG4Ch9ot1sHH+tNH5kYncHVu9UXMr6dvv6BKdJ7tfb+n1Y/72ONmHQkCafz7R6OvuZnMsVP3+LpiJ166+ok9fyfhGdQdkx5P7gR0N9UgV9oHlI5iz5mff+tiRZL0KlamRDa0V1/AIi585ry+CwtF7v/j+H0MX9IMZo16bl6gvM1yEqSidBT4AgWJLdvEn2ot0lYwulOmYjyTq1nLZ0HtqzGDSDmOOSr4E0fPmNLp03nqBKSmC53La0P0JqWJqaiMc/5IMmZfmu51jtlGCGbagyDXwp7TkwzHwQ7QCUUqmJSQSrG+FXggJ0TAtYw+v+tjidsV8ZBQH5DfKwjA5vn/qkhSuTGay7bc0Tdqb4XZ9djRAR/j2/QZZUfyc6ool1KzX3yEze7fNzd8wnYpaAfAmaOz6N9R7hJWyShMzjyuPbWNodWyMfox3oT4Al48bSGXF0fHdi6zoYUdgK2493YKmJvJMEV7XeW7RCd+xIqN+f7ij2EC10TNjENN+cFi7ZZ3ob6z+PQvVdVwWk//5xJMxglHNh91U6R9eMag46BPhMzvgA/1LKjMBlUC9+TtN1cTvfh+4wRHwLvb7KiaBBTJaKVyP5wJddXd7jXwI5oMNWSUSm0NAn7jV8A0HHWhYU4ZU2gTXK5TjePJ7uZ41H0rRsnI3MJL+DhlUQ6noI3ozeFImL1VfOLVO/vkP5PxfaTdp0S8QuhI+KDWeGjl9H2fidR8B3j9qWYvBubwQU1LQlhB29s2IIEXsCyxCpFEQaiO6DH7dCu5a0bJkKvS9fUMLJrgAA="},{"id":"TacticiansScepter","name":"Tactician's Shield","recipe":["FryingPan","FryingPan"],"icon":"data:image/webp;base64,UklGRmoDAABXRUJQVlA4IF4DAABwEACdASomACYAPoUskkelIiGhONksAKAQiWwAnTlBUX4YfS+Q/5Dfsus2t/VPtlPMX+z36we9h6LfQA/Y7rHvQA8t72RP3GoRfIb7QQE4l/dHiN0kEz7yGagwqcJ936xV40yaoX1HQ4g9V9p0ZeUYFeNKSu19vXCLK0ygDnmHOW8u1SZUkBeZaAnRAAD4TFpbXz8pChgLumXr92qJJOCuB4w39YpRDUS1NU71/TdonBbd1oKNkUyihV7zzkESF0S5boaw8q6ChhWfKjGnWrv9JPGNOya/D2i9YSIqEnudE0AnPSDjR/1Vc6fr42CWURZY2lMOCelGivzI1TMwGqI6Hka38EgI+JRL0Qzft/NQYzFAKDFrwiNeJhsP40ac/g8ImvbYow9AMGj+vsO/FfRy3NM5tN1XaqBkzpdYxlzmxakJ3l9w2C7YvaNEA2o/S/DyjdNux17bYOyD7KeJr3hFOg4dya8OfTbGrBDBamPu2ejlc7+rDsaaTj9oDVwt7QtrKPT7S+nVBcTom7R7uaiNdpu4NX7gOdYNkzZXg+fcq/57/IsRUCBTNPE04npRpHE7yUpFd5JlfZGD4PKf7ZAyBalCYqscoGDH6Wq7ArKiTN/FGLpheW+nRLdbzJ6lyPpASkur1c0bxC4R4vqZmwIwrzuEHcs/QH3PUjH1ZhAS1wIHwHXvQm2Me86fbF83HHQdfB+K3XkVNNbiyOJ8/cX04xO/WueqiXdsljJ3H/PORPRI69dWle7YxxS9J0WcS6Q5FH+ccvJpvRGncQ+Cj1kW0dvPWcmDNCc0Mz+zY+QMsfslg1cqsgZbdaZPtQTe4TFpzS3R4ClYw4GrmRcUzp7zOyq+Yuc2fgPJrdrgH6Po3u3O96QOyAVSk2ztk09ibwFFCO/AIEe05IvnUO+Ejhb/Xtp5/+P+P+JkVVgyHsYJ0GDLgwUXNIG7AiLeZpzFx5EVRC6BUVnscWWIYx8XtruD1+ZXLHDAws5fAendsp5W1OscQRBmGz5MWkxYP+7kxBOUoVypzVH7RKeLMXoJ5+aSSDKJjprBSexnUL56wdk+8k2hxAYTEYyoEZ+0YMK/1CcZjh/nwhfgkk4tt7uLo4xb+1mbrU39ycgdWMg54N4h0C/ShSg07Q4QUSBn7AAA"},{"id":"ThiefsGloves","name":"Thief's Gloves","recipe":["SparringGloves","SparringGloves"],"icon":"data:image/webp;base64,UklGRhYCAABXRUJQVlA4IAoCAAAwCwCdASomACYAPpFAmUolo6IhpzgMkLASCWwAghKbxQujzbb891pmaguHXRGdZ68Gk58eS4Jk2aIMaKPQYUv5mhM692wRKLsfTJdDnqxX53MEfL9GE7yECqQ2gYNlJDj7BAD+/dyI1Oy2H2uQvAAtyFlLyckOkEu3UzVM6msNg7GTE0L+wolcFVWX/BdZ75V4+Uy7dAVj5Rvtkcf52lRi0MayumYG7vEHIfOqF0aWIUem3PYSKNaNUJ5N5CJ9aAQvoDcJqempq7ku/SwtKrJT8LhfV5tAD0xdU7W0P7bF+NFvjClKjrX2bpPK+dER1rufQ+rWpCKh/wNEYaQIOHU8DNgAGHXawp+uOfMy2WlAWWL8d5WpuvfJuNtkfeoQ37yP60sh/659pE63FFIR3gsdxEN1C26y+N5e56lxstocPFYgKOHSd5aHQVWsrr6rkQrlyUzhLoz8l3HxushNyvEda0EqmIucNCEilyKAx6gkUwoKv58G1nrPvxrE/bt125cGfRqYAJl7DGHMS6EW/w+BLHPn/T36PLQaLErXcq9Hznwc7cm+H3g/tmSUODs4zsf5ZOlg6Y6f/eynTE5viCDmn9vajL3t/VTUO+bRf12IG+5QKr8T10+6iEtPFhYwtIKtFxCpr1ebrGwl87B3XAcB7eRlELwGfNCP6ZmIf6qQRwRZAYoewkwMsAA="},{"id":"TitansResolve","name":"Titan's Resolve","recipe":["ChainVest","RecurveBow"],"icon":"data:image/webp;base64,UklGRroCAABXRUJQVlA4IK4CAACQDQCdASomACYAPok6lUelI6IhLjv+YKARCWgswALP2mrsmY9OBtqedu04DeeqxR4K+ID1HImdTYu0y1oB+pfYHKKCksy6CxAMjdY1xkr4X7QdUjUHhRy2fqrawmcWZRnoujyRQ3qi55Z4ACTqkO61szkhh8gA/vpn1gFCp2oMzbu/EfDWh5isgTbyNRpRcgoi/GhnEPy0KX9vyrKaj+cDo7qYhw87OxF27L44Fg4vd4Ga0ETq9/YjeNkSjy+/cBn/Y09hRlJEwC46tl73UWpeyty7//yF2mepP9Uy9R1uXG4DveFmcRzM6ovvZEb8LoNlu613z5vMFwqljB3JPrK46gDobabjaZYnv0fhhLkxCBsm4Scelwoj3zPKczW2+iCaf9MJjq0f7tCu/e1EE/s5VXuNqA5I9y9uTGAd601VssWZ+csSS54ho2Uxv24Pbcy/NM6L9dpLXmShSBR6uJMOYZhxUohTNBapnrT4C8T+QQqr3czRPxNj4CVgUX2dKQdMNEpRJh/8LwXUGS+nmJ8BleW5GhntAuwgJUUx5+0g0eYKjS0bmKxRUmRBlbVN3K3Dp/cmaLBEVn38m2+UW19Ms2cScj+DLnhGYVrYMXI/FXiu9jlEd/LdrxzJyr0VVsdqxdsG6T4UfU3hj5SQUrxVEs/IuF+6FMYFlemca9j5W9LEqu81/z/u4pKl4RDCY215o6772/zA9tNgRAaOV+wBMbh/INKu5jy/Hu2DIlSPkTMbOKIS/yZDQf8T5BxRMLR/PijyA+nnyVt35XDzWdxhmwQts32H1NhVRT9x9ygFiVSML5iUxqs+eY778ME4OnEid7me1DFZ7KIiDhD0PoVlJyyJZIOpcAHm5ofTCn7ASBsc+qSJCjw5qnvFHNZ88vxrpPmJcPfAoFzoCAAAAA=="},{"id":"StatikkShiv","name":"Void Staff","recipe":["RecurveBow","TearOfTheGoddess"],"icon":"data:image/webp;base64,UklGRogCAABXRUJQVlA4IHwCAABQDACdASomACYAPpE4lUeloyIhLiswsBIJbACdMwTAn7xxE75cC/bzXcBvNq/13dyytMkzuKzkrhTpfCHPs3zUn3eNhhA35qwCJsCj9u3l2CSp0dl3Jq9pedtNXytXFWi/yGS6QD+4zE7BBAD+2V+5SwurAHV+89YjFn7lrvfZhIWEeb1BKQ4oykEjHgtxtEjDQ3D1JS3RG9XVnHk6XfKzSyaZfuM/rPZmkzSiWdX1PHLN12dPvi9hE8qn/+JiInUhZzn5I86keYCw8LjX0Lvd1r+prTbD44KQKLG0cyM2iGVa0vV/Rn1ulgXNfNx+DqjqNb/Li8G2DYl96I6hxUqntmqxDHcO+ld9OEWSZl0VnlDHhVkXiNq3xVQgUgbFwDe6GejsjvqEyjH5i0HWjVXDvpaE80QFnWhLDzdX8fLqqenuHae9PEqTq2fVWD2VK31a+gAn+Cqxv12vu75V+v5Mbz58X9zguwrbkpnXhfbWNnRVczUl/ZAGBoZs/mh7X3A692rWtyZ1sFwzbgSXWH13OpJlnLBhP32hN3WXyO0MAHLqgKfBEM6SQkBUbyepL6FDGHZojck01T0/U11VYQNf2Jm4Dcv8k/WTc3IGjq+S7Id1XxLguZtL4ch/UOKpTwbKAVlNvPTaofcSHInURcbIhPGc3aXowwJEZQQdGcYWqE46FjHSwlgorTFzLJOr1nQOrN3opVXLSQYzy7m6igYwaFtgdqPBfw0It1b4hs+18B90TewLfRqBJ4yOJzHnNJmWWJTC5+sImc7dT2Gv4YDUdO60akKmfqZCkgXWjdrrv0UKV17w8cPb9gnozINzVzGUIhTZuREw4QxZAAA="},{"id":"WarmogsArmor","name":"Warmog's Armor","recipe":["GiantsBelt","GiantsBelt"],"icon":"data:image/webp;base64,UklGRogDAABXRUJQVlA4IHwDAADwDwCdASomACYAPo02lEelIqGhLizIoBGJbACdMrjCzIipP+N19k0MJfbwc9VpoH6zewB0qH+MoEfKr7cP14nZ2UmXxAaTuZl49/q32Dt1jF37Es5Rx/7/hJzbsKjg0VmvgwLTBfm8ZdaM3dGDq+hiMGylitg1nNfaAefFsUr84MDc75e30BQAAP6KKdCd/VzYz9a/bbt+Bmjjc8tiOguynmO9v7Nni1Q6NA3iBj/DdpjkU9uu5mxVyEtj3GQrAoED2od5nP9Y8+RTNS8He/lQ3YmuKsy35yWXjTA0g4EofgpFpnaTtJVMRvym3aaFByoMC56ULV2llNajOY/MykbphDvooH0obM5aed+eLrUeQzIR/qVOVOqhYaKyirdk9vjsoah+ertE3PxfpwxcPNykq6q+YCGd3PtKUEZDu3EBGHy0SnrQz0PZjpkFGA6tk17r18wji6B3uUk/5vojH+Ca5N7zYyjvo93EBH4cz80677iHWM0CPC3+29PqHqUWkYBUlVXHbaPv9/xjIW2vO6HHfVcX9f+JI/hx6XB3GfCUPZiCbS/Pr9/uwoZBAUqH+/Tv/OVfyhxNxNeEwnXX50w0w1VshkROKy0M6LXCKtxGrySZnfpjHSpaDrk+NGnPYnPtgIwGbiY4TJDvyK02JG5QWDdpT5rPrHkXpVBC78NhGAIeYPj+hhCNNq1fdvOTBwVmLXZhU6V7XqX9+SvQ0uRCGYefe4EtnOdeWvWkuoGo04MuI/9whCFL83dch9TryqMzSlq264LqIeOoqTtNxBCNt5KzZZMjlr5aPIyGY6Y0AUxT8GupDchdYM7GgyPw4zIwBAOMD7W/UE8fVDE1U9GRNzZ6XCVfubAlYlBYGYSVCAUepJNvAs2ov4EjxS3WqxRxs2BqyTfSXeEx9hSKFvmBq3xYsTUYVKS/uyGZJxepvuqVLPx59/Y3UHy1GcUvcQJL/fUkDuxgxNsU2u56K01LG+u6GA/o627dZSO/ij6OHPyoZEN+au17d2O4Zl5ruSIu5mD/uyxQY+o772BcSRH8uzfY+w7pmSfL9Bju75aXx8yK/J8DJCnp4ZzY9AGbTmKmQGTKbY7SMeLH+RWvfKNXU4dsKAT6EGJYAw1kBm8AZXgOoJQN79KfWI2krzsa7Xn9/N8Qb6WlkwRruHDKlccm8XV91M9uY4YgAAAA"}]};
  const initial = await live.catalog();
  const ACADEMY_BUNDLED = {patch: "", set: 0, guides: [], champions: [], items: [], augments: []};
  const META_BUNDLED = {units: []};
  const model = require("./model")({core, academy: ACADEMY_BUNDLED, meta: META_BUNDLED, requireLive: true});
  const Backup = require("./backup");
  const {fetchMetaTFT: sourceMeta, fetchMetaEmblem: sourceEmblem} = require("./snapshots");
  const {
    DATA, byId, componentOrder, academyTier, Academy, Tracker, OfflineTracker, LootTracker,
    QueueOrder, PivotPlanner, QuickImport, MetaBuilds, CompFinder, DecisionPlanner,
    PlanAdvisor, AugmentAdvisor, EmblemExplorer, OpenerGuidance
  } = model;
  function refreshLiveData(model, args) { return live.refreshCatalog(Academy, args); }
  function fetchMetaTFT(id, args) { return sourceMeta(id, {...args, fetchJSON: live.fetchMeta}); }
  function fetchMetaEmblem(id, patch, args) { return sourceEmblem(id, patch, {...args, fetchJSON: live.fetchMeta}); }
  if (initial) live.useCatalog(Academy, initial);
function augmentIcon(id){
    const src=ACADEMY_BUNDLED.augments?.find(a=>a.apiName===id)?.icon||'/augment-icons/'+encodeURIComponent(id);
    return `<img class="augment-icon" src="${esc(src)}" alt="" width="28" height="28" loading="lazy">`;
  }

/* Shared portraits and searchable icon selectors. Native selects remain the
   state/event source; visible controls support mouse and keyboard navigation. */
const IconUI = {
  champion(name,cls=''){
    const c=Academy.snapshot.champions.find(c=>c.apiName===name||Academy.normalizeName(c.name)===Academy.normalizeName(name));
    if(!c)return `<span class="champ-fallback ${cls}" aria-hidden="true">?</span>`;
    const embedded=ACADEMY_BUNDLED.champions.find(u=>u.apiName===c.apiName)?.icon;
    const src=embedded?.startsWith('data:')?embedded:c.icon||'/champion-icons/'+encodeURIComponent(c.apiName);
    return `<img class="champ-icon ${cls}" src="${esc(src)}" alt="" width="28" height="28">`;
  },
  itemLabel(id){return `<span class="inline-entity">${icon(id)}<span>${esc(byId[id].name)}</span></span>`;},
  championLabel(name){return `<span class="inline-entity">${this.champion(name)}<span>${esc(name)}</span></span>`;},
  picker(select,kind,label,noMatch=()=> 'No matches'){
    select.hidden=true;select.setAttribute('aria-hidden','true');select.tabIndex=-1;
    const wrap=document.createElement('div');wrap.className='icon-select';
    const trigger=document.createElement('button');trigger.type='button';trigger.id=select.id+'-trigger';trigger.className='icon-select-trigger';trigger.setAttribute('aria-label',label);trigger.setAttribute('aria-expanded','false');
    const pop=document.createElement('div');pop.className='icon-select-popup';pop.hidden=true;pop.id=select.id+'-choices';trigger.setAttribute('aria-controls',pop.id);
    pop.innerHTML=`<input type="search" class="icon-select-search" placeholder="Search ${kind==='champion'?'champions':kind==='augment'?'augments':'items'}…" aria-label="Search ${label.toLowerCase()}" autocomplete="off"><div class="icon-select-options" role="group" aria-label="${esc(label)} options"></div>`;
    wrap.append(trigger,pop);select.after(wrap);
    const search=pop.querySelector('input'),list=pop.querySelector('.icon-select-options');
    const picture=value=>!value?'<span class="any-icon" aria-hidden="true">✦</span>':kind==='champion'?IconUI.champion(value):kind==='augment'?augmentIcon(value):byId[value]?icon(value):'';
    const close=()=>{pop.hidden=true;trigger.setAttribute('aria-expanded','false');};
    const draw=()=>{const q=search.value.toLowerCase();list.innerHTML=[...select.querySelectorAll('option')].filter(o=>o.textContent.toLowerCase().includes(q)).map(o=>`<button type="button" data-option-value="${esc(o.value)}" class="icon-select-option" aria-pressed="${o.value===select.value}">${picture(o.value)}<span>${esc(o.textContent)}</span>${o.value===select.value?'<b>✓</b>':''}</button>`).join('')||'<span class="picker-no-match" role="status">'+esc(noMatch(search.value))+'</span>';};
    const open=()=>{search.value='';draw();pop.hidden=false;trigger.setAttribute('aria-expanded','true');search.focus();};
    const refresh=()=>{const o=[...select.querySelectorAll('option')].find(o=>o.value===select.value)||select.querySelector('option');trigger.innerHTML=picture(o?.value||'')+'<span>'+esc(o?.textContent||'Choose')+'</span><span class="picker-chevron">⌄</span>';if(!pop.hidden)draw();};
    trigger.addEventListener('click',()=>pop.hidden?open():close());
    trigger.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();open();}});
    search.addEventListener('input',draw);
    pop.addEventListener('keydown',e=>{const options=[...list.querySelectorAll('button')],at=options.indexOf(document.activeElement);if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();trigger.focus();}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();options[e.key==='Home'?0:e.key==='End'?options.length-1:e.key==='ArrowDown'?Math.min(options.length-1,at+1):Math.max(0,at-1)]?.focus();}else if(e.key==='Enter'&&document.activeElement===search){e.preventDefault();options[0]?.click();}});
    list.addEventListener('click',e=>{const b=e.target.closest('[data-option-value]');if(!b)return;select.value=b.dataset.optionValue;close();select.dispatchEvent(new Event('change',{bubbles:true}));refresh();trigger.focus();});
    document.addEventListener('click',e=>{if(!wrap.contains(e.target))close();});
    select.addEventListener('change',refresh);refresh();
    return {refresh,close};
  }
};

const KEY='smart-tft-carousel-v1';
const components=componentOrder.map(id=>byId[id]);
const shortNames={BFSword:'B.F. Sword',RecurveBow:'Bow',NeedlesslyLargeRod:'Rod',TearOfTheGoddess:'Tear',ChainVest:'Vest',NegatronCloak:'Cloak',GiantsBelt:'Belt',SparringGloves:'Gloves',Spatula:'Spatula',FryingPan:'Pan'};
let state={queue:[],owned:{},pins:[]},history=[],storageOK=true;
try {const saved=JSON.parse(localStorage.getItem(KEY));if(saved){state=OfflineTracker.cleanState(saved); state.enteredComponents=live.cleanOverrides(saved.enteredComponents); state.enteredCompleted=live.cleanCompleted(saved.enteredCompleted); state.overlayPin=saved.overlayPin===true;}} catch(e){storageOK=false;}
LootTracker.ensure(state);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon=(id,cls='')=>`<img class="icon ${cls}" src="${byId[id].icon}" alt="" width="38" height="38">`;
const btn=(action,id,label,text,cls='',disabled=false)=>`<button data-action="${action}" data-id="${id}" data-focus="${action}-${id}" aria-label="${esc(label)}" title="${esc(label)}" class="${cls}" ${disabled?'disabled':''}>${text}</button>`;
const componentRail=`<aside class="component-rail panel" aria-label="Component bench">
  <div class="component-heading"><h2>Components</h2><small><kbd>1</kbd>–<kbd>8</kbd> add · <kbd>Shift</kbd> + number removes</small></div>
  <button id="component-toggle" type="button" aria-expanded="false" aria-controls="bench">
    <strong>Components</strong><span id="component-stock"></span><span class="component-chevron" aria-hidden="true">⌃</span>
  </button>
  <div id="bench" class="benchgrid"></div>
</aside>`;
document.getElementById('app').innerHTML=`<header class="topbar"><div class="brand"><svg viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M16 2 29 9v14l-13 7L3 23V9Z" stroke="currentColor" stroke-width="1.8"/><path d="m16 8 7 4v8l-7 4-7-4v-8Z" stroke="currentColor" stroke-width="1.8"/></svg><div><h1 id="app-title">Carousel</h1><div id="comp-fit" hidden></div><small>Ctrl + V anywhere to import</small></div></div><div class="topright"><button data-action="help" class="helpbutton">How it works</button></div></header><main class="wrap"><div class="pagehead"><div class="actions"><button data-action="undo" id="undo" class="quiet" disabled>↶ Undo</button><button data-action="reset" class="quiet">New game</button></div></div><div id="storage-warning"></div><div class="climb-layout"><div class="climb-plan"><div id="next-build" hidden></div><div class="workspace"><section class="centercol" aria-labelledby="queue-title"><div class="queuehead"><div><h2 id="queue-title">Build Queue</h2></div></div><div id="queue"></div><div id="completed"></div></section><aside class="rightcol panel shopping" aria-labelledby="shopping-title"><div class="panelhead"><h2 id="shopping-title">Carousel priorities</h2></div><p class="shoppingintro">The components your builds still need.</p><div id="shopping" class="shoppinglist"></div><div class="shoppingfoot">★ Pin within planned needs or alternatives.</div></aside></div></div>${componentRail}</div><section class="bench panel" aria-labelledby="game-decisions-title"><div class="panelhead"><h2 id="game-decisions-title">Game decisions</h2></div></section><footer class="footer"><span id="saved">Saved in this browser · Export a backup before moving this file</span><span>Bundled recipes · Patch ${esc(DATA.patch)} · verified ${esc(DATA.curatedAt)} · <a href="https://tftacademy.com/api/assets/items?set=${DATA.set}" target="_blank" rel="noopener">${esc(DATA.source)}</a><span id="recipe-freshness"> · may be stale</span></span></footer></main><div class="toast" id="toast" role="status" aria-live="polite"></div><dialog id="help"><h2>A little planning. A better carousel.</h2><ol><li>Drag a card by its grip to reorder. Reset order restores the recommended sequence without changing targets. Keyboard: focus the grip, press Space, move with arrow keys, then Enter; Escape cancels. Loose components are reserved from the top down; each component counts only once.</li><li>Add components on your bench, or click <b>Got one</b> on your carousel priorities. Green ingredients are already covered. Click a missing ingredient in a build to record one.</li><li><b>Mark made</b> completes a queued item. It spends a full recipe automatically when available. Otherwise, it records the item as received and keeps your loose components.</li><li>Star a component to prioritize it within planned needs or alternatives. Stars do not change your build order.</li></ol><p>Capture fills in readings on this PC. The same item controls let you correct or record anything capture misses. Progress stays in this browser; other devices have their own tracker.</p><p>Comp plans can include emblems and special items; items without a recipe do not add component needs. Offline tracking uses saved recipes. Current comp recommendations require a successful live refresh.</p><p>Item assets belong to Riot Games. This companion is not endorsed by Riot Games.</p><div class="dialogactions"><button data-action="close-help" class="primary">Got it</button></div></dialog>`;
const componentToggle=document.getElementById('component-toggle');
componentToggle.addEventListener('click',()=>{
 componentToggle.setAttribute('aria-expanded',String(componentToggle.getAttribute('aria-expanded')==='false'));
});
function render(){
 const focus=document.activeElement?.dataset.focus;
 QueueOrder.ensure(state);
 const a=Tracker.allocate(state,DATA.items),done=state.queue.filter(q=>q.done);
 const next=a.rows[0],nextBuild=document.getElementById('next-build');
 nextBuild.hidden=!state.activeComp;
 if(next){
   const item=byId[next.item],covered=next.slots.filter(slot=>slot.have).length;
   const status=item.special?'Record when received':covered===next.slots.length?'Ready to make':covered+' / '+next.slots.length+' components';
   nextBuild.innerHTML=`<span class="next-build-label">Next item</span>${icon(item.id)}<div class="next-build-target"><strong>${esc(item.name)}</strong>${next.champion?`<span>For ${next.earlyChampion&&next.earlyChampion!==next.champion?esc(next.earlyChampion)+' → ':''}${esc(next.champion)}</span>`:''}</div><span class="next-build-status">${status}</span>`;
 }else{
   nextBuild.innerHTML='<span class="next-build-label">Next item</span><strong>Queue complete</strong>';
 }
 document.getElementById('queue').innerHTML=a.rows.map((q,n)=>{const i=byId[q.item],ready=i.recipe.length===2&&q.slots.every(c=>c.have);return `<article class="qcard" data-queue-uid="${q.uid}" aria-label="${esc(i.name)} · ${esc(q.champion||'Unassigned')}"><div class="qtop"><button class="queue-grip" aria-label="Reorder ${esc(i.name)}" aria-describedby="queue-drag-help" aria-pressed="false" data-focus="drag-${q.uid}">⠿</button>${icon(i.id)}<div class="itemtitle"><h3>${esc(i.name)}</h3>${q.champion?`<small class="item-owner">For ${q.earlyChampion&&q.earlyChampion!==q.champion?`${IconUI.championLabel(q.earlyChampion)} → `:''}${IconUI.championLabel(q.champion)}</small>`:'<small class="item-owner">Unassigned</small>'}</div><div class="recipe">${q.slots.map((c,idx)=>`${idx?'<span class="plus">+</span>':''}${c.have?`<span class="componentpill have" title="${esc(byId[c.id].name)} reserved for this item">${icon(c.id)}<span aria-hidden="true">✓</span></span>`:`<button class="componentpill" data-action="gain" data-id="${c.id}" data-focus="slot-${q.uid}-${idx}" aria-label="Record one ${esc(byId[c.id].name)} received">${icon(c.id)}<span aria-hidden="true">+</span></button>`}`).join('')}</div>${btn('remove',q.uid,`Remove ${i.name}`,'×','remove')}</div><div class="qbottom">${btn('make',q.uid,i.special?`Record ${i.name} received; no components used`:`Mark ${i.name} made`,i.special?'✓ Received':ready?'✓ Ready · Mark made':'✓ Mark made',`make ${ready?'ready':''}`)}</div></article>`;}).join('')||`<div class="empty"><div class="emptyicon" aria-hidden="true">${done.length?'✓':'+'}</div><h3>${done.length?'Every build, checked off.':'No items queued yet'}</h3><p>${done.length?'Your completed items are tracked above.':'Choose a comp in Explore builds or paste an Academy team code.'}</p></div>`;
 document.getElementById('completed').innerHTML=done.map(q=>`<div class="completeitem" role="listitem" title="${esc(byId[q.item].name)}${q.champion?' · '+esc(q.champion):''}" aria-label="${esc(byId[q.item].name)}${q.champion?' for '+esc(q.champion):''}">${icon(q.item)}${btn('restore',q.uid,`Restore ${byId[q.item].name}${q.champion?' for '+q.champion:''} to queue and return its tracked ingredients`,'Restore','quiet')}</div>`).join('');
 const needs=Object.entries(a.needs).sort(([x,v],[y,w])=>(Number(state.pins.includes(y))-Number(state.pins.includes(x)))||v.rank-w.rank||Academy.componentPreference(state,x)-Academy.componentPreference(state,y)||w.count-v.count||LootTracker.compare(state,x,y)||componentOrder.indexOf(x)-componentOrder.indexOf(y));
 document.getElementById('shopping').innerHTML=needs.map(([id,n])=>`<div class="need ${state.pins.includes(id)?'pinned':''}"><div class="needtop">${icon(id)}<div class="needname">${esc(byId[id].name)}<small title="${esc(n.items.join(', '))}">For ${esc(n.items[0])}${n.items.length>1?` +${n.items.length-1}`:''}</small></div><span class="needed" aria-label="${n.count} needed">×${n.count}</span></div><div class="needactions"><button class="pin ${state.pins.includes(id)?'active':''}" data-action="pin" data-id="${id}" data-focus="pin-${id}" aria-label="Prioritize ${esc(byId[id].name)}" aria-pressed="${state.pins.includes(id)}">${state.pins.includes(id)?'★':'☆'}</button>${btn('gain',id,`Record one ${byId[id].name} received`,'+ Got one','got')}</div></div>`).join('')||`<div class="shopempty" style="grid-column:1/-1"><b>${a.rows.some(q=>byId[q.item].special)?'No components left to chase.':a.rows.length?'You have the ingredients.':done.length?'All planned items made.':'Your shopping list starts here.'}</b>${a.rows.length?'Check off your items as you make them.':'Add a build to see which components to collect.'}</div>`;
 document.getElementById('bench').innerHTML=components.map(c=>`<div class="benchitem ${(state.owned[c.id]||0)?'has':''}">${icon(c.id)}<strong>${esc(c.name)}</strong><div class="counter">${btn('lose',c.id,`Remove one ${c.name}`,'−','',!(state.owned[c.id]>0))}<output aria-label="${esc(c.name)} owned">${state.owned[c.id]||0}</output>${btn('gain',c.id,`Add one ${c.name}`,'+','',(state.owned[c.id]||0)>=99)}</div></div>`).join('');
 document.getElementById('undo').disabled=!history.length;
 const stock=components.filter(c=>state.owned[c.id]>0);
 document.getElementById('component-stock').innerHTML=stock.map(c=>{
   const count=state.owned[c.id],label=esc(`${c.name}: ${count} in hand`);
   return `<span class="component-stock-item" role="img" aria-label="${label}" title="${label}">${icon(c.id)}<b aria-hidden="true">${count}</b></span>`;
 }).join('')||'<span class="component-stock-empty">None in hand</span>';
 document.getElementById('storage-warning').innerHTML=storageOK?'':'<p class="storagewarn">Browser storage is unavailable or could not be read. Keep this tab open and use Export backup to preserve your tracker.</p>';
 document.getElementById('saved').textContent=storageOK?'Saved in this browser · Export a backup before moving this file':'Session only · Changes may not survive closing this tab';
 if(focus) document.querySelector(`[data-focus="${CSS.escape(focus)}"]`)?.focus({preventScroll:true});
}
function save(){QueueOrder.ensure(state);try{localStorage.setItem(KEY,JSON.stringify(state));storageOK=true;}catch(e){storageOK=false;}}
let toastTimer;function toast(s){document.getElementById('toast').textContent=s;clearTimeout(toastTimer);toastTimer=setTimeout(()=>document.getElementById('toast').textContent='',2400);}
function mutate(fn,message){history.push(JSON.stringify(state));if(history.length>40)history.shift();fn();save();render();if(message)toast(message);}
const itemPivotConfirm=document.createElement('dialog');
itemPivotConfirm.setAttribute('aria-labelledby','item-pivot-confirm-title');
itemPivotConfirm.setAttribute('aria-describedby','item-pivot-confirm-message');
itemPivotConfirm.innerHTML=`<h2 id="item-pivot-confirm-title">Confirm item pivot</h2>
 <p id="item-pivot-confirm-message"></p><form method="dialog" class="dialogactions">
 <button value="cancel" autofocus>Cancel</button><button value="confirm" class="primary">Confirm</button></form>`;
document.body.append(itemPivotConfirm);
let pendingItemPivot;
itemPivotConfirm.querySelector('form').addEventListener('submit',event=>{
 event.preventDefault();
 const commit=pendingItemPivot;
 pendingItemPivot=null;
 itemPivotConfirm.close();
 if(event.submitter?.value==='confirm')commit?.();
});
itemPivotConfirm.addEventListener('close',()=>{if(!itemPivotConfirm.open)pendingItemPivot=null;});
function applyItemPivot(apply,message,onApplied){
 if(itemPivotConfirm.open)return;
 const next=structuredClone(state);
 if(!apply(next))return;
 const holders=rows=>rows.map(q=>q.champion||'an unassigned holder').join(', ');
 const warnings=PivotPlanner.addedQueueCopies(state,next).map(({item,added,existing})=>{
   const name=byId[item].name;
   return existing.length?`${name} is already queued for ${holders(existing)}. Also queue it for ${holders(added)}?`
     :`Queue ${name} for ${holders(added)}? Each assignment needs its own copy.`;
 });
 if(!warnings.length){
   mutate(()=>{state=next;},message);
   onApplied?.();
   return;
 }
 const before=JSON.stringify(state),revision=Academy.revision;
 pendingItemPivot=()=>{
   if(Academy.revision!==revision||JSON.stringify(state)!==before){
     toast('The plan changed. Review the pivot again.');
     return;
   }
   mutate(()=>{state=next;},message);
   onApplied?.();
 };
 itemPivotConfirm.querySelector('p').textContent=warnings.join('\n\n');
 itemPivotConfirm.showModal();
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-action]');if(!b||b.disabled)return;const {action,id}=b.dataset,q=state.queue.find(q=>q.uid===id);
 if(action==='help'){document.getElementById('help').showModal();return;}
 if(action==='close-help'){document.getElementById('help').close();return;}
 if(action==='reset'){componentToggle.setAttribute('aria-expanded','false');mutate(()=>state={queue:[],owned:{},pins:[]},'New game. Queue and bench cleared.');document.dispatchEvent(new Event('carousel-new-game'));return;}
 if(action==='undo'){if(history.length){state=JSON.parse(history.pop());save();render();toast('Last change undone.');}return;}
 if(action==='gain'&&(state.owned[id]||0)<99)mutate(()=>LootTracker.gain(state,id,b.closest('#shopping')?'carousel':b.closest('#bench')?'loot':'other'),`${byId[id].name} collected.`);
 if(action==='lose'&&state.owned[id]>0)mutate(()=>LootTracker.remove(state,id),`${byId[id].name} removed from bench.`);
 if(action==='pin')mutate(()=>state.pins=state.pins.includes(id)?state.pins.filter(x=>x!==id):[...state.pins,id],`${byId[id].name} priority changed.`);
 if(action==='remove'&&q)mutate(()=>state.queue=state.queue.filter(x=>x.uid!==id),`${byId[q.item].name} removed. Undo to bring it back.`);
 if(action==='make'&&q&&!q.done){
   const item=byId[q.item];
   if(!Academy.canEquip(state,q.champion,q.item)){toast(q.champion+' has no room for this item.');return;}
   const message=Tracker.canCraft(state.owned,item)
     ? `${item.name} marked made.`
     : `Received ${item.name}; loose components kept.`;
   mutate(()=>OfflineTracker.markMade(state,q),message);
 }
 if(action==='restore'&&q&&q.done)mutate(()=>Tracker.restore(state,q),`${byId[q.item].name} returned to queue${Object.values(q.used||{}).some(Boolean)?'; recorded ingredients returned to bench':''}.`);
});
render();

/* Per-item pivots. */
(() => {
  let targetId=null,pivotQuery='',lastCandidates;
  function matches(item,text){const words=text.toLowerCase().trim().split(/\s+/).filter(Boolean);const hay=[item.name,...item.recipe.map(id=>byId[id].name),...PivotPlanner.profile(item.id).flatMap(r=>[r,PivotPlanner.labels[r]])].join(' ').toLowerCase();return words.every(w=>hay.includes(w));}
  const dialog=document.createElement('dialog');dialog.id='pivot-dialog';dialog.setAttribute('aria-labelledby','pivot-title');
  dialog.innerHTML='<div class="pivot-dialog-head"><div id="pivot-original"></div><button id="close-pivot" aria-label="Close pivot chooser">×</button></div><label class="visuallyhidden" for="pivot-search">Find a replacement</label><input id="pivot-search" class="search" type="search" placeholder="Find an item…"><div id="pivot-results"></div>';
  document.body.append(dialog);
  function drawCandidates(){
    const target=state.queue.find(q=>q.uid===targetId&&!q.done);
    if(!target){if(dialog.open)dialog.close();return;}
    document.getElementById('pivot-original').innerHTML=`${icon(target.item)}<div><small>Pivot${target.champion?' · '+IconUI.championLabel(target.champion):''}</small><h2 id="pivot-title">${esc(byId[target.item].name)}</h2></div>`;
    const pool=PivotPlanner.available(state,targetId,DATA.items);
    const sourceType=Academy.itemInfo(target.item)?.type;
    const results=PivotPlanner.suggest(state,targetId,DATA.items,{role:'all'}).filter(r=>
      (!r.item.academyOnly||byId[target.item].academyOnly&&Academy.itemInfo(r.item.id)?.type===sourceType)&&
      Academy.canEquip(state,target.champion,r.item.id)&&matches(r.item,pivotQuery));
    const meta=typeof MetaBuilds!=='undefined'&&MetaBuilds.dataFor?MetaBuilds.ranked(state,targetId,MetaBuilds.dataFor(target)):[];
    const ranks=new Map(meta.map((r,n)=>[r.item.id,{...r,order:n}]));
    if(target.champion)results.sort((a,b)=>(ranks.get(a.item.id)?.order??999)-(ranks.get(b.item.id)?.order??999));
    const candidates=results.map(r=>{
      const i=r.item,costs={...pool};
      const recipe=i.recipe.map(c=>{const have=(costs[c]||0)>0;if(have)costs[c]--;return `<span class="pivot-ingredient ${have?'have':''}" aria-label="${esc(byId[c].name)} ${have?'owned':'needed'}">${icon(c)}<span>${shortNames[c]}${have?' ✓':''}</span></span>`;}).join('<b>+</b>');
      return `<article class="pivot-option"><div class="pivot-itemhead">${icon(i.id)}<h3>${esc(i.name)}</h3>${ranks.has(i.id)?`<small class="pivot-meta-tier">MetaTFT ${ranks.get(i.id).tier}${ranks.get(i.id).rankFilter==='ALL'?' · all ranks':''}</small>`:''}</div><div class="pivot-recipe">${recipe||'Received item'}<small>${esc(r.reasons.filter(reason=>reason.points).map(reason=>reason.text).join(' · '))}</small></div><div class="pivot-actions"><button data-pivot-item="${i.id}" data-pivot-kind="plan">Plan instead</button>${i.recipe.length===2?`<button class="primary" data-pivot-item="${i.id}" data-pivot-kind="built" ${Tracker.canCraft(state.owned,i)?'':'disabled title="Track both recipe components first"'}>Build instead</button>`: ''}</div></article>`;
    }).join('')||'<p class="emptysearch">No matching items.</p>';
    if(candidates!==lastCandidates){
      document.getElementById('pivot-results').innerHTML=candidates;
      lastCandidates=candidates;
    }
  }
  function openPivot(uid){targetId=uid;pivotQuery='';document.getElementById('pivot-search').value='';drawCandidates();dialog.showModal();document.getElementById('pivot-results').scrollTop=0;}
  document.addEventListener('carousel-meta-updated',()=>{if(dialog.open)drawCandidates();});
  window.PivotDialog={open:uid=>{if(state.queue.some(q=>q.uid===uid&&!q.done))openPivot(uid);}};
  document.getElementById('close-pivot').addEventListener('click',()=>dialog.close());
  document.getElementById('pivot-search').addEventListener('input',e=>{pivotQuery=e.target.value;drawCandidates();});
  dialog.addEventListener('click',e=>{
    const b=e.target.closest('[data-pivot-item]');if(!b)return;
    const target=state.queue.find(q=>q.uid===targetId&&!q.done);if(!target){dialog.close();return;}
    const id=b.dataset.pivotItem,built=b.dataset.pivotKind==='built',original=byId[target.item].name;
    if(!Academy.canEquip(state,target.champion,id)||built&&!Tracker.canCraft(state.owned,byId[id]))return;
    applyItemPivot(next=>PivotPlanner.replace(next,target.uid,id,DATA.items,built),
      `${byId[id].name} ${built?'built':'planned'} instead of ${original}.`,()=>dialog.close());
  });
  const oldRender=render;
  render=function(){
    oldRender();
    for(const card of document.querySelectorAll('.qcard')){
      const id=card.querySelector('[data-action="remove"]')?.dataset.id,q=state.queue.find(q=>q.uid===id);
      if(!q)continue;
      const b=document.createElement('button');b.className='pivot-trigger';b.textContent='Pivot';b.setAttribute('aria-label',`Pivot ${byId[q.item].name}${q.champion?' for '+q.champion:''}`);b.addEventListener('click',()=>openPivot(id));card.querySelector('.qbottom').prepend(b);
    }
    if(dialog.open)drawCandidates();
  };
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li>On a queued item, <b>Pivot</b> ranks alternatives by MetaTFT for assigned champions; unassigned items use similarity. <b>Plan instead</b> replaces its target; <b>Build instead</b> also consumes tracked ingredients. Undo reverses either action.</li>');
  render();
})();

/* Compact manual controls. Keyboard shortcuts and whole-item receipts. */
(() => {
  const PREF_KEY='carousel-offline-preferences-v1';let shortcuts=true,receiveQuery='',pendingImport=null;
  try{shortcuts=JSON.parse(localStorage.getItem(PREF_KEY)||'{}').shortcuts!==false;}catch(e){}
  const preferences=()=>{try{localStorage.setItem(PREF_KEY,JSON.stringify({shortcuts}));}catch(e){toast('Settings could not be saved in this browser.');}};
  mutate=function(fn,message='Tracker updated.') {history.push(JSON.stringify(state));if(history.length>40)history.shift();fn();save();render();toast(message);};
  document.querySelector('.topright').insertAdjacentHTML('beforeend','<button id="settings-open" class="quiet">Data & keys</button>');
  const craft=document.createElement('div');craft.id='craft-strip';craft.className='craft-strip';craft.hidden=true;
  craft.innerHTML='<span class="craft-label">Craft now</span><div id="craft-options"></div>';
  document.querySelector('.queuehead').after(craft);
  document.querySelector('.queuehead').insertAdjacentHTML('beforeend','<button id="receive-open" class="receive-open" title="Record a completed item without using loose components">+ Received item</button>');
  const dialog=(id,html)=>{const d=document.createElement('dialog');d.id=id;d.innerHTML=html;document.body.append(d);return d;};
  const receive=dialog('receive-dialog','<div class="modal-heading"><h2 id="receive-title">Received a completed item</h2><button data-close="receive-dialog" aria-label="Close item chooser">×</button></div><p>Completes the next matching target without spending loose components.</p><label class="receive-holder">For <select id="receive-champion"><option value="">Auto · next matching target</option></select></label><label for="receive-search" class="visuallyhidden">Find an item</label><input id="receive-search" class="search" type="search" placeholder="Find an item…"><div id="receive-items" class="receive-items"></div>');receive.setAttribute('aria-labelledby','receive-title');const receiveHolderPicker=IconUI.picker(document.getElementById('receive-champion'),'champion','Received item holder');
  const settings=dialog('settings-dialog','<div class="modal-heading"><h2 id="settings-title">Data & keys</h2><button data-close="settings-dialog" aria-label="Close settings">×</button></div><label class="shortcut-toggle"><input type="checkbox" id="shortcuts-enabled"> Enable component keyboard shortcuts</label><p><kbd>1</kbd>–<kbd>8</kbd> add · <kbd>Shift</kbd> + number removes.<br><kbd>Ctrl/Cmd</kbd> + <kbd>Z</kbd> undo.<br>Shortcuts pause while typing or using a dialog.</p><hr><p>Progress saves in this browser. Export a backup before moving this HTML file or switching browsers.</p><div class="backup-buttons"><button id="export-backup">Export backup</button><button id="import-open">Import backup</button></div>');settings.setAttribute('aria-labelledby','settings-title');
  const imp=dialog('import-dialog','<div class="modal-heading"><h2 id="import-title">Import tracker backup</h2><button data-close="import-dialog" aria-label="Close backup import">×</button></div><p>Import saved inventory and targets. Paste TFT Academy codes anywhere on the page.</p><label for="backup-file">Backup file</label><input id="backup-file" type="file" accept=".json,application/json"><label for="backup-text">Or paste backup JSON</label><textarea id="backup-text" rows="4" spellcheck="false"></textarea><button id="review-import">Review backup</button><p id="import-feedback" role="status"></p><div id="import-confirm" hidden><p id="import-summary"></p><button id="apply-import" class="primary">Replace tracker</button></div>');imp.setAttribute('aria-labelledby','import-title');
  function drawCraft(){
    const options=OfflineTracker.craftOptions(state);craft.hidden=!options.length;
    document.getElementById('craft-options').innerHTML=options.map(q=>`<button class="craft-chip" data-craft="${q.uid}" data-focus="craft-${q.uid}" aria-label="Craft ${esc(byId[q.item].name)}${q.champion?' for '+esc(q.champion):''}">${icon(q.item)}<span class="craft-champion">${q.champion?IconUI.championLabel(q.champion):esc(byId[q.item].name)}</span></button>`).join('');
  }
  function drawReceive(){
    const select=document.getElementById('receive-champion'),chosen=select.value;
    const names=[...new Set([...state.queue.map(q=>q.champion),...(Academy.guide(state)?.finalComp||[]).map(u=>Academy.snapshot.champions.find(c=>c.apiName===u.apiName)?.name)].filter(Boolean))];
    select.innerHTML='<option value="">Auto · next matching target</option>'+names.map(name=>`<option value="${esc(name)}">${esc(name)}</option>`).join('');select.value=chosen;receiveHolderPicker.refresh();
    const items=DATA.items.filter(i=>(!i.academyOnly||receiveQuery.trim()||state.queue.some(q=>q.item===i.id))&&i.name.toLowerCase().includes(receiveQuery.trim().toLowerCase()));
    document.getElementById('receive-items').innerHTML=items.map(i=>`<button data-receive-item="${i.id}">${icon(i.id)}<span>${esc(i.name)}<small>${state.queue.some(q=>q.item===i.id&&!q.done)?'Completes next target':'Add as completed'}</small></span></button>`).join('')||'<p>No matching items.</p>';
  }
  const oldRender=render;render=function(){oldRender();drawCraft();document.querySelectorAll('.benchitem').forEach((el,n)=>{if(n<8)el.insertAdjacentHTML('afterbegin',`<kbd class="bench-key" title="${n+1}: add · Shift + ${n+1}: remove">${n+1}</kbd>`);});if(receive.open)drawReceive();};
  document.getElementById('receive-open').addEventListener('click',()=>{receiveQuery='';document.getElementById('receive-search').value='';drawReceive();receive.showModal();document.getElementById('receive-search').focus();});
  document.getElementById('receive-search').addEventListener('input',e=>{receiveQuery=e.target.value;drawReceive();});
  document.addEventListener('click',e=>{
    const close=e.target.closest('[data-close]');if(close)document.getElementById(close.dataset.close).close();
    const rec=e.target.closest('[data-receive-item]');if(rec){const id=rec.dataset.receiveItem,holder=document.getElementById('receive-champion').value;
      if(!Academy.canEquip(state,holder,id)){toast(holder+' has no room for this item.');return;}
      mutate(()=>{let q=state.queue.find(q=>q.item===id&&!q.done&&(!holder||q.champion===holder)&&Academy.canEquip(state,q.champion,id));if(!q){q={uid:crypto.randomUUID(),item:id,champion:holder};state.queue.push(q);}OfflineTracker.receive(state,q);},`Received ${byId[id].name}; loose components kept.`);receive.close();}
    const c=e.target.closest('[data-craft]');if(c){const q=state.queue.find(q=>q.uid===c.dataset.craft&&!q.done);if(q&&Academy.canEquip(state,q.champion,q.item)&&OfflineTracker.canCraft(state.owned,byId[q.item]))mutate(()=>Tracker.complete(state,q,byId[q.item]),`${byId[q.item].name} crafted.`);}
  });
  document.getElementById('settings-open').addEventListener('click',()=>{document.getElementById('shortcuts-enabled').checked=shortcuts;settings.showModal();});
  document.getElementById('shortcuts-enabled').addEventListener('change',e=>{shortcuts=e.target.checked;preferences();});
  document.addEventListener('keydown',e=>{
    if(e.defaultPrevented||e.repeat||e.isComposing||document.querySelector('dialog[open]')||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)||document.activeElement?.isContentEditable)return;
    if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==='z'){e.preventDefault();document.getElementById('undo').click();return;}
    if(e.ctrlKey||e.metaKey||e.altKey||!shortcuts)return;
    const m=/^(?:Digit|Numpad)([1-8])$/.exec(e.code||'');if(!m)return;
    e.preventDefault();const id=componentOrder[Number(m[1])-1];
    if(e.shiftKey){if(state.owned[id]>0)mutate(()=>LootTracker.remove(state,id),`${byId[id].name} removed.`);}
    else if((state.owned[id]||0)<99)mutate(()=>LootTracker.gain(state,id,'loot'),`${byId[id].name} collected.`);
  });
  document.getElementById('export-backup').addEventListener('click',()=>{
    const backup=Backup.exportBackup(model,state,shortcuts);
    const url=URL.createObjectURL(new Blob([backup],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download='Carousel-backup-'+new Date().toISOString().slice(0,10)+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);toast('Backup download started.');
  });
  function resetImport(){pendingImport=null;document.getElementById('import-confirm').hidden=true;document.getElementById('import-feedback').textContent='';}
  function review(text){resetImport();try{
    pendingImport=Backup.reviewBackup(model,text);
    const s=pendingImport.state;document.getElementById('import-summary').textContent=`Replace your tracker with ${s.queue.length} items and ${Object.values(s.owned).reduce((a,b)=>a+b,0)} loose components? Undo can restore your previous tracker.`;document.getElementById('import-confirm').hidden=false;
  }catch(e){document.getElementById('import-feedback').textContent=e instanceof SyntaxError?'That is not valid backup JSON.':e.message;}}
  document.getElementById('import-open').addEventListener('click',()=>{settings.close();resetImport();document.getElementById('backup-text').value='';document.getElementById('backup-file').value='';imp.showModal();});
  document.getElementById('backup-text').addEventListener('input',resetImport);
  document.getElementById('backup-file').addEventListener('change',async e=>{resetImport();const f=e.target.files?.[0];if(!f)return;try{if(f.size>Backup.maxBackupBytes)throw new Error('Choose a backup smaller than 5 MB.');const text=await f.text();document.getElementById('backup-text').value=text;review(text);}catch(err){document.getElementById('import-feedback').textContent=err.message;}});
  document.getElementById('review-import').addEventListener('click',()=>review(document.getElementById('backup-text').value));
  document.getElementById('apply-import').addEventListener('click',()=>{
    if(!pendingImport)return;
    const reviewed=pendingImport;
    if(reviewed.academy){
      Academy.live=false;
      Academy.useSnapshot(reviewed.academy);
      try{localStorage.setItem(Academy.cacheKey,JSON.stringify(reviewed.academy));}catch{}
    }
    if(typeof reviewed.shortcuts==='boolean')shortcuts=reviewed.shortcuts;
    mutate(()=>state=reviewed.state,'Tracker backup imported.');
    document.dispatchEvent(new Event('carousel-backup-imported'));
    preferences();imp.close();pendingImport=null;
  });
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Craft now</b> is a compact row of ready-item shortcuts. Click an icon to craft it immediately; the name underneath is its target champion.</li><li><b>Received item</b> records completed carousel/anvil items without spending loose components.</li><li>Use <b>1–8</b> to add components, <b>Shift + number</b> to remove, and <b>Ctrl/Cmd + Z</b> to undo. Keys are shown on the bench. Manage backups in <b>Data & keys</b>.</li>');
  render();
})();

function academyTierBadges(guide,label=guide.tier){
  const primary=`<span class="academy-tier tier-${esc(guide.tier)}">${esc(label)}</span>`;
  if(guide.tier!=='X')return primary;
  const secondary=Academy.secondaryTier(guide);
  return primary+(secondary
    ?` <span class="academy-tier tier-${secondary.tier}" title="${secondary.fromXRow?'Academy Situational row badge':'Saved Academy tier'}">${secondary.tier} · Patch ${esc(secondary.patch)}</span>`
    :' <span class="academy-tier">Secondary tier unavailable</span>');
}

const AcademyUI=(() => {
  let intent=0,controller,checking=true,error='';
  const bar=document.createElement('div');bar.className='academy-bar';
  bar.innerHTML='<a id="academy-tierlist" href="https://tftacademy.com/tierlist/comps" aria-haspopup="dialog">TFT Academy ↗</a><button id="refresh-live-data" class="quiet">Refresh live data</button><span id="academy-status" role="status"></span>';
  document.querySelector('.footer').before(bar);
  const warning=document.createElement('p');warning.id='live-data-warning';warning.className='live-data-warning';warning.setAttribute('role','alert');document.querySelector('.workspace').before(warning);
  const reference=document.createElement('details');reference.className='academy-reference';
  reference.innerHTML='<summary></summary><ul id="academy-source-guides"></ul>';
  bar.after(reference);
  const feedback=document.createElement('p');feedback.id='comp-feedback';feedback.className='quick-import-feedback';feedback.setAttribute('role','status');warning.after(feedback);
  let listed;
  function status(){
    const s=Academy.snapshot,updated=new Date(s.sourceUpdated||s.fetchedAt);
    const label=Number.isNaN(updated.getTime())?'unknown time':updated.toLocaleString();
    const saved=new Date(s.fetchedAt||s.sourceUpdated);
    const date=Number.isNaN(saved.getTime())?'an unknown date':saved.toISOString().slice(0,10);
    const el=document.getElementById('academy-status');
    el.textContent='';
    document.getElementById('recipe-freshness').hidden=true;
    bar.querySelector('#refresh-live-data').disabled=checking;
    warning.hidden=true;
    const message=`Live data unavailable — showing saved Patch ${s.patch} data from ${date}. Recommendations may be wrong for the current patch.`;
    if(warning.textContent!==message)warning.textContent=message;
    warning.title=error;
    reference.hidden=!Academy.live;
    if(listed!==s){
      listed=s;
      const guides=s.guides.slice().sort((a,b)=>academyTier(a.tier).rank-academyTier(b.tier).rank||a.title.localeCompare(b.title));
      reference.querySelector('ul').innerHTML=guides.map(g=>`<li>${academyTierBadges(g)} <a href="https://tftacademy.com/tierlist/comps/${encodeURIComponent(g.compSlug)}" target="_blank" rel="noopener">${esc(g.title)}</a></li>`).join('');
    }
    reference.querySelector('summary').textContent=`${Academy.live?'Live Academy tier list':'Stale Academy tier list · reference only'} · Set ${s.set} · Patch ${s.patch}`;
  }
  const priority=document.createElement('div');priority.id='academy-priority';priority.className='academy-priority';priority.hidden=true;
  document.querySelector('.queuehead').before(priority);
  function drawPriority(){
    const current=Academy.currentGuide(state),list=current?Academy.priorities(current):[];priority.hidden=!list.length;
    priority.innerHTML=list.length?'<span>Academy priority</span>'+list.map((p,n)=>`${n?'<span aria-hidden="true">›</span>':''}<span class="academy-priority-item" title="${esc(byId[p.id]?.name||p.id)}${p.component?' · component preference':''}" aria-label="${n+1}. ${esc(byId[p.id]?.name||p.id)}${p.component?', component preference':''}">${icon(p.id)}${p.component?'<small>component</small>':''}</span>`).join(''):'';
  }
  const oldRender=render;render=function(){oldRender();document.getElementById('app-title').textContent=state.activeComp?.title||'Carousel';status();drawPriority();};
  function plannedSet(){
    try{return Academy.decodeCode(state.activeComp?.code).set;}catch{return undefined;}
  }
  async function refreshData(set){
    controller?.abort();
    const request=new AbortController();
    controller=request;checking=true;error='';
    const signal=AbortSignal.any([request.signal,AbortSignal.timeout(15000)]);
    const refresh=refreshLiveData(model,{set,signal,fetchJSON:fetch});
    render();
    const result=await refresh;
    if(controller!==request)return false;
    checking=false;error=result.notice||'';
    if(result.updated){
      try{localStorage.setItem(Academy.cacheKey,JSON.stringify(Academy.snapshot));}catch{}
    }
    render();
    return result.updated;
  }
  async function importCode(text){
    const code=text.trim(),mine=++intent;
    feedback.classList.remove('error');
    let decoded;
    try{decoded=Academy.decodeCode(code);}catch(e){feedback.textContent=e.message;feedback.classList.add('error');return;}
    feedback.textContent='';
    const ready=await refreshData(decoded.set);
    if(mine!==intent)return;
    if(!ready){
      feedback.textContent='Live data could not be verified for this team code. Your plan is still saved.';
      feedback.classList.add('error');
      return;
    }
    let choice;
    try{choice=QuickImport.choose(code,state);}catch(e){feedback.textContent=e.message;feedback.classList.add('error');return;}
    let counts;
    mutate(()=>{
      counts=QuickImport.replace(state,choice,code);
      const playable=new Set(CompFinder.champions().map(unit=>unit.apiName));
      const imported=state.activeComp.guide.finalComp.filter(unit=>playable.has(unit.apiName));
      state.currentUnits=CompFinder.units({currentUnits:imported})
        .map(({apiName,stars})=>({apiName,stars}));
    },`${choice.guide.title} imported. Current champions updated. Inventory kept.`);
    document.dispatchEvent(new Event('carousel-comp-imported'));
    feedback.textContent=`${counts.pending} targets${counts.covered?' · '+counts.covered+' already owned':''}.`+
      (choice.variants>1?` ${choice.variants} guides share this code. Using ${choice.guide.title}.`:'');
    for(const d of document.querySelectorAll('dialog[open]'))d.close();
  }
  const importGame = document.createElement('dialog');
  importGame.id = 'team-code-dialog';
  importGame.setAttribute('aria-labelledby', 'team-code-title');
  importGame.innerHTML = '<div class="modal-heading"><h2 id="team-code-title">Import a game</h2><button data-close="team-code-dialog" aria-label="Close game import">×</button></div><form><label for="team-code">TFT Academy team code</label><input id="team-code" class="search" required autofocus autocomplete="off"><button class="primary" type="submit">Import</button><p id="team-code-error" role="status"></p></form>';
  document.body.append(importGame);
  importGame.querySelector('form').addEventListener('submit',async event=>{
    event.preventDefault();
    const button = importGame.querySelector('[type="submit"]');
    button.disabled = true;
    await importCode(importGame.querySelector('input').value);
    button.disabled = false;
    importGame.querySelector('#team-code-error').textContent = feedback.textContent;
  });
  document.addEventListener('paste',e=>{
    const text=e.clipboardData?.getData('text/plain')?.trim()||'';
    // Intercept team codes only. Ordinary text/backup JSON pastes keep their
    // normal behavior, including inside search fields and textareas.
    if(e.target.closest?.('#team-code')||!/^(?:01|02)[0-9a-f]*TFTSet\d+(?:_(?:Act2|Stage2_Revival))?$/i.test(text))return;
    e.preventDefault();void importCode(text);
  },true);
  bar.querySelector('#refresh-live-data').addEventListener('click',()=>void refreshData(plannedSet()));
  document.addEventListener('carousel-backup-imported',()=>void refreshData(plannedSet()));
  document.addEventListener('carousel-new-game',()=>{intent++;feedback.textContent='';feedback.classList.remove('error');void refreshData();});
  document.addEventListener('click',e=>{if(e.target.closest('[data-action="undo"],#apply-import')){intent++;feedback.textContent='';feedback.classList.remove('error');}},true);
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li>Paste a TFT Academy team code anywhere with <b>Ctrl/Cmd + V</b>. Its final-board items immediately replace unfinished targets, ordered by Academy’s Item Priority list. Each listed item promotes one copy; component-only lists use the guide’s early-board items first, then favor recipes using its preferred components. Early holder → final holder appears on those cards. Loose components and completed items stay; matching completed items count toward the new build. Undo reverses the import.</li><li><b>New game</b> immediately clears targets, completed items, components, and pins. Live data is checked when you open Carousel, start a new game, paste a code or select <b>Refresh live data</b>. Saved tier lists remain available as stale reference during an outage.</li><li>Only exact champion matches are imported. If multiple guides use the same code, the highest-tier, most recently updated guide is used and shown in the heading.</li>');
  void refreshData(plannedSet());
  return {
    isChecking:()=>checking,
    openImport() {
      importGame.querySelector('form').reset();
      importGame.querySelector('#team-code-error').textContent = '';
      importGame.showModal();
    }
  };
})();

(() => {
  const completed=document.createElement('section');completed.id='completed-strip';completed.className='completed-strip';completed.setAttribute('aria-labelledby','completed-heading');
  completed.innerHTML='<h2 id="completed-heading">Completed <span id="completed-total"></span></h2>';
  const list=document.getElementById('completed');document.querySelector('.queuehead').before(completed);completed.append(list);list.setAttribute('role','list');
  const oldRender=render;
  render=function(){oldRender();const count=state.queue.filter(q=>q.done).length;completed.hidden=!count;document.getElementById('completed-total').textContent=count;};
  render();
})();

(() => {
  const key='carousel-metatft-v2',attempted=new Map(),waiting=[],pending=new Map(),connections=new Map();let active=0;
  const {freshness}=MetaBuilds;
  const report=()=>document.dispatchEvent(new Event('carousel-meta-updated'));
  const mark=(id,fields)=>connections.set(id,{...(connections.get(id)||{}),...fields});
  try{
    const saved=JSON.parse(localStorage.getItem(key)||'[]');
    if(Array.isArray(saved))for(const entry of saved)MetaBuilds.cache(entry,'browser cache');
  }catch{}
  const status=document.createElement('span');status.id='meta-status';status.className='meta-status';document.querySelector('.academy-bar').append(status);
  status.title='Requests go to api-hc.metatft.com. Data & keys shows last checks and errors. Academy remains the baseline.';
  const statusLink='<a href="https://www.metatft.com/units" target="_blank" rel="noopener noreferrer">MetaTFT supplement</a>';
  MetaBuilds.connection=name=>{
    const cached=MetaBuilds.find(name,true);
    return {...connections.get(MetaBuilds.champion(name)?.apiName),source:cached?.source==='live'&&!MetaBuilds.isCompatible(cached.entry)?'saved':cached?.source||'none'};
  };
  MetaBuilds.connections=()=>[...connections.entries()].filter(([id,s])=>s.checked).map(([id,s])=>({unit:id,...s}));
  MetaBuilds.request= name=>{const unit=MetaBuilds.champion(name);if(unit)request(unit);};
  function draw(){
    for(const card of document.querySelectorAll('#queue .qcard')){
      card.querySelector('.inline-pivot')?.remove();
      const uid=card.querySelector('[data-action="remove"]')?.dataset.id,q=state.queue.find(q=>q.uid===uid&&!q.done);if(!q)continue;
      const data=MetaBuilds.dataFor(q);
      const choice=MetaBuilds.suggest(state,uid,data);if(!choice)continue;
      const el=document.createElement('div');el.className='inline-pivot';
      const context=choice.source==='meta'?'<span class="pivot-build-context" aria-label="Ranked build: '+esc(choice.build.map(id=>byId[id].name).join(', '))+'">'+choice.build.map(id=>icon(id)).join('')+'</span>':'';
      const source=choice.source==='meta'?`<a href="https://www.metatft.com/units/${encodeURIComponent(q.champion)}" target="_blank" rel="noopener noreferrer">MetaTFT <b>${choice.tier}</b> build${choice.rankFilter==='ALL'?' · all ranks':''}</a>`:'<span>Similar item</span>';
      el.innerHTML=`<div class="inline-pivot-label">Build instead <span class="pivot-source">${source}${context}</span></div><button class="inline-pivot-build" data-ready-pivot="${esc(choice.item.id)}" data-queue-uid="${esc(uid)}" aria-label="Build ${esc(choice.item.name)} instead of ${esc(byId[q.item].name)}${q.champion?' for '+esc(q.champion):''}">${icon(choice.item.id)}<strong>${esc(choice.item.name)}</strong><span class="inline-pivot-recipe">${choice.item.recipe.map(id=>icon(id)).join('<span>+</span>')}</span><span class="inline-build-label">Build</span></button>`;
      card.append(el);
    }
    if(AcademyUI.isChecking()||[...pending.values()].includes(Academy.revision)){
      status.innerHTML=statusLink;
      return;
    }
    const names=[...new Set(state.queue.map(q=>q.champion).filter(Boolean))];
    const info=names.map(n=>MetaBuilds.connection(n));
    const errors=info.map(s=>s.revision===Academy.revision?s.error:'');
    const failed=!Academy.live||errors.some(Boolean);
    const staleLive=errors.some(error=>error?.startsWith('Stale patch'));
    const live=info.filter(s=>s.source==='live').length;
    const relevant=names.flatMap((name,i)=>{
      const data=MetaBuilds.find(name,true)?.entry;
      return data&&(MetaBuilds.isCompatible(data)||!Academy.live||errors[i])?[data]:[];
    });
    const currentProbe=MetaBuilds.dataFor({champion:Academy.snapshot.champions.find(c=>c.apiName===Academy.liveMetaUnit)?.name});
    const reported=relevant.length?relevant:currentProbe?[currentProbe]:failed?[META_BUNDLED]:[];
    const sources=new Map();
    for(const data of reported){
      const updated=new Date(data.sourceUpdated||data.updated);
      const date=Number.isNaN(updated.getTime())?'unknown date':updated.toISOString().slice(0,10);
      const stale=!MetaBuilds.isCompatible(data);
      const source=`Patch ${data.patch||'unknown'} · ${date}${stale?' · stale reference':''}`;
      sources.set(source,stale);
    }
    const statusText=failed?'refresh unavailable':!names.length?(currentProbe?'live check complete':'awaiting champion'):live===names.length?'live stats':live?'some live stats':'awaiting champion stats';
    const labels=[...sources].map(([label,stale])=>`<span class="${stale?'source-notice':''}">${esc(label)}</span>`).join(' / ');
    status.innerHTML=statusLink;
  }

  function request(unit){
    if(!Academy.live)return;
    const id=unit.apiName,now=Date.now(),info=connections.get(id)||{};
    const {set,patch}=Academy.snapshot,revision=Academy.revision,requestKey=JSON.stringify([id,revision]);
    if(pending.has(requestKey)||now-(attempted.get(requestKey)||0)<(info.error?5*60000:freshness))return;
    const cached=MetaBuilds.dataFor({champion:unit.name});
    if(cached&&now-Number(cached.fetchedAt||0)<freshness)return;
    attempted.set(requestKey,now);mark(id,{revision,checked:now,error:'',phase:'queued'});
    pending.set(requestKey,revision);waiting.push({id,set,patch,revision,requestKey});pump();
  }

  async function pump(){
    if(active>=3||!waiting.length)return;
    const {id,set,patch,revision,requestKey}=waiting.shift();
    if(revision!==Academy.revision){pending.delete(requestKey);pump();return;}
    active++;mark(id,{phase:'checking'});draw();report();
    try{
      const result=await fetchMetaTFT(id,{fetchJSON:fetch});
      if(revision!==Academy.revision)return;
      const data=MetaBuilds.compact(result.overall,result.items,result.patch);
      if(data.set!=='TFTSet'+set||!data.builds.length)throw Error('Stats unavailable for this set');
      if(data.patch!==patch)throw Error(`Stale patch ${data.patch} (Academy ${patch})`);
      data.fetchedAt=Date.now();MetaBuilds.cache(data,'live');mark(id,{success:Date.now(),error:''});
      try{localStorage.setItem(key,JSON.stringify(MetaBuilds.cached()));}catch{}
    }catch(e){
      if(revision===Academy.revision){
        MetaBuilds.invalidate(id);
        mark(id,{error:e.name==='TimeoutError'?'Timed out':e.message||'Network / CORS unavailable'});
      }
    }finally{
      active--;pending.delete(requestKey);
      if(revision===Academy.revision)mark(id,{phase:'idle'});
      draw();report();pump();
    }
  }
  function checkActive(){for(const q of state.queue.filter(q=>q.champion))MetaBuilds.request(q.champion);}
  if(window.addEventListener){window.addEventListener('online',()=>{attempted.clear();checkActive();});window.addEventListener('focus',checkActive);}
  if(typeof setInterval==='function')setInterval(()=>{if(!document.hidden)checkActive();},60000);
  const oldRender=render;render=function(){oldRender();checkActive();draw();};
  document.addEventListener('carousel-new-game',()=>{attempted.clear();for(const task of waiting.splice(0))pending.delete(task.requestKey);});
  document.getElementById('queue').addEventListener('click',e=>{
    const b=e.target.closest('[data-ready-pivot]');if(!b)return;
    const q=state.queue.find(q=>q.uid===b.dataset.queueUid&&!q.done);if(!q)return;
    const choice=MetaBuilds.suggest(state,q.uid,MetaBuilds.dataFor(q));
    if(!choice||choice.item.id!==b.dataset.readyPivot||!OfflineTracker.canCraft(state.owned,choice.item)){draw();return;}
    const name=byId[q.item].name;
    applyItemPivot(next=>PivotPlanner.replace(next,q.uid,choice.item.id,DATA.items,true),`${choice.item.name} built instead of ${name}.`);
  });
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Build instead</b> beneath a queued item offers a one-click, craftable pivot. MetaTFT suggestions rank three-item builds around your champion’s equipped items, then show the best craftable pivot. Only S/A builds with at least 100 games qualify. The three small icons show the full build; other unbuilt targets may differ. With no strong match, no pivot is suggested. Generic similarity is only used for items without an assigned champion. Undo restores the original item and ingredients.</li>');
  render();
})();

/* Compact champion reference and source-aware component entry. */
(() => {
  const note=document.createElement('details');note.className='loot-note';
  note.innerHTML='<summary id="loot-summary">Loot-history tie-break</summary><p>Among equally urgent needs, prefer components already dropped more often from natural PvE loot. This is a historical bag heuristic, not verified current-set odds. Pins, queue order, Academy priorities and the number needed come first. It does not predict when another component will drop.</p><p>Bench + and 1–8 record PvE loot. Choose component anvils in Anvil choices; those record Other. “Got one” always records carousel. Anvils, augments, special components and recipe clicks do not count as natural drops. − corrects the source of the last loose copy; crafting keeps the drop history. Undo corrects any recent action.</p><label><input type="checkbox" id="loot-enabled"> Use loot history to break ties</label><div id="loot-counts"></div><p id="loot-coverage"></p></details>';
  document.querySelector('.bench').append(note);
  document.querySelector('.shoppingfoot').textContent='Got one = carousel · ★ Pin to put first';
  document.getElementById('loot-enabled').addEventListener('change',e=>mutate(()=>state.lootTieBreak=e.target.checked,'Carousel ordering updated.'));
  const makeDialog=(id,html)=>{const d=document.createElement('dialog');d.id=id;d.innerHTML=html;document.body.append(d);return d;};
  const reference=makeDialog('meta-reference','<div class="modal-heading"><h2 id="reference-title">MetaTFT · S/A item builds</h2><button data-close="meta-reference" aria-label="Close builds">×</button></div><div class="reference-controls"><label>Champion <select id="reference-champion"></select></label><label>Containing item <select id="reference-item"><option value="">Any item</option></select></label></div><div class="reference-options"><label><input type="checkbox" id="reference-equipped" checked> Match completed items</label><button id="reference-pivot">Pivot to an item…</button><button id="reference-site">Open MetaTFT here ↗</button></div><div id="reference-owned" class="reference-owned"></div><div class="reference-hint"><span>Green ✓ = completed on this champion</span><button id="reference-clear">Clear item filter</button></div><details class="reference-data"><summary id="reference-data-summary">Data details</summary><p id="reference-date" class="reference-date"></p></details><div class="reference-table-heading"><span>Build</span><span>Tier</span><span>Avg place</span><span>Games</span></div><div id="reference-results"></div>');
  reference.setAttribute('aria-labelledby','reference-title');
  const site=makeDialog('meta-site','<div class="modal-heading"><h2 id="site-title">MetaTFT</h2><a id="site-external" target="_blank" rel="noopener noreferrer">Open in new tab ↗</a><button data-close="meta-site" aria-label="Close MetaTFT page">×</button></div><p class="frame-note">If the page stays blank or embedding is blocked, use the new-tab link.</p><iframe id="meta-frame" title="MetaTFT champion page" sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox" referrerpolicy="strict-origin-when-cross-origin"></iframe>');
  site.setAttribute('aria-labelledby','site-title');
  const champSelect=document.getElementById('reference-champion'),itemSelect=document.getElementById('reference-item');
  let selected='',itemFilter='',matchEquipped=true,opener=null,lastSnapshot;
  const champPicker=IconUI.picker(champSelect,'champion','Champion'),itemPicker=IconUI.picker(itemSelect,'item','Containing item');
  reference.querySelector('.reference-options').insertAdjacentHTML('afterend',
    '<p class="finder-note">S/A are relative within this champion (top builds rescaled)</p>');
  function champions(){
    lastSnapshot=Academy.snapshot;
    const all=[...new Map(Academy.snapshot.champions.filter(c=>c.name).map(c=>[c.name,c])).values()].sort((a,b)=>a.name.localeCompare(b.name));
    champSelect.innerHTML=all.map(c=>`<option value="${esc(c.name)}">${esc(c.name)}</option>`).join('');
    if(!all.some(c=>c.name===selected))selected=state.queue.find(q=>q.champion)?.champion||all[0]?.name||'';
    champSelect.value=selected;champPicker.refresh();
  }
  function drawReference(){
    const data=MetaBuilds.find(selected,true)?.entry,builds=MetaBuilds.referenceBuilds(selected,data);
    const ids=[...new Set(builds.flatMap(b=>b.ids))].sort((a,b)=>byId[a].name.localeCompare(byId[b].name));
    itemSelect.innerHTML='<option value="">Any item</option>'+ids.map(id=>`<option value="${esc(id)}">${esc(byId[id].name)}</option>`).join('');
    if(itemFilter&&!ids.includes(itemFilter))ids.push(itemFilter);itemSelect.value=itemFilter;itemPicker.refresh();
    const holders=MetaBuilds.equipment(state),equipped=state.queue.filter(q=>q.done&&Academy.normalizeName(holders.get(q.uid)||'')===Academy.normalizeName(selected)).map(q=>q.item);
    const intents=MetaBuilds.isCompatible(data)?DecisionPlanner.commitments(state,selected):[];
    const filtered=builds.filter(b=>{
      const remaining=DecisionPlanner.subtract(b.ids,equipped);
      return (!itemFilter||b.ids.includes(itemFilter))&&(!matchEquipped||remaining!==null)&&
        MetaBuilds.fits(remaining||[],intents);
    });
    document.getElementById('reference-date').textContent=MetaBuilds.isCurrentSet(data)?`${filtered.length} builds · ${data.rankFilter==='ALL'?'All ranks':'Platinum+'} · patch ${data.patch||'?'} · snapshot ${new Date(data.updated).toLocaleDateString()} · ranked by MetaTFT score${MetaBuilds.isCompatible(data)?'':' · stale data · reference only'}`:'No rankings available for this champion in the loaded set.';
    const connection=MetaBuilds.connection(selected);document.getElementById('reference-date').textContent+=' · '+connection.source+(connection.error?' · refresh failed: '+connection.error:'');
    document.getElementById('reference-title').innerHTML=IconUI.champion(selected)+'<span>'+esc(selected)+' <small>MetaTFT · S/A builds</small></span>';
    document.getElementById('reference-data-summary').textContent=`${filtered.length} builds · ${connection.source}${data&&!MetaBuilds.isCompatible(data)?' · stale data · reference only':''}${connection.error?' · refresh unavailable':''}`;
    document.getElementById('reference-owned').innerHTML=equipped.length?'<span>Equipped</span>'+equipped.map(id=>`<span class="equipped-chip" title="${esc(byId[id].name)}">${icon(id)}<b>✓</b></span>`).join(''):'<span>No completed items assigned to this champion</span>';
    document.getElementById('reference-pivot').disabled=!MetaBuilds.isCompatible(data);
    document.getElementById('reference-clear').disabled=!itemFilter;
    document.getElementById('reference-results').innerHTML=filtered.map(b=>{
      const copies=[...equipped];
      const cells=b.ids.map(id=>{const at=copies.findIndex(x=>Academy.itemMatches(id,x)),owned=at>=0;if(owned)copies.splice(at,1);
        return `<button class="build-item ${owned?'equipped':''} ${itemFilter===id?'filter-selected':''}" data-reference-filter="${esc(id)}" title="${esc(byId[id].name)}${owned?' · completed on '+esc(selected):' · not completed on '+esc(selected)} · click to filter" aria-label="${esc(byId[id].name)}${owned?', completed on '+esc(selected):', not completed on '+esc(selected)}. Filter builds containing this item">${icon(id)}${owned?'<b class="equipped-check">✓</b>':''}<span class="build-item-name">${esc(byId[id].name)}</span></button>`;
      }).join('');
      return `<article class="reference-build"><div class="reference-items">${cells}</div><b class="build-tier tier-${b.tier}">${b.tier}</b><span class="build-average">${Number(b.avg).toFixed(2)}</span><span class="build-games">${Number(b.games).toLocaleString()}</span></article>`;
    }).join('')||'<div class="reference-empty">No matching S/A builds.<br>Clear the item filter or turn off “Match completed items”. The live page may have newer data.</div>';
    document.getElementById('reference-site').innerHTML=IconUI.champion(selected)+'<span>MetaTFT page ↗</span>';
  }

  function openReference(name,button){
    opener=button;selected=name||selected;itemFilter='';champPicker.close();itemPicker.close();champions();drawReference();reference.showModal();if(button)button.setAttribute('aria-expanded','true');MetaBuilds.request(selected);
  }
  window.MetaReference={open:openReference,selected:()=>selected,filter(id){itemFilter=id;matchEquipped=true;document.getElementById('reference-equipped').checked=true;drawReference();},refresh:drawReference,openPage(url,title,portrait=''){document.getElementById('site-title').innerHTML=portrait+'<span>'+esc(title)+'</span>';document.getElementById('site-external').href=url;document.getElementById('meta-frame').title=title;site.showModal();}};
  document.getElementById('reference-pivot').addEventListener('click',()=>DecisionUI.openPivot(selected));
  document.getElementById('reference-clear').addEventListener('click',()=>{itemFilter='';drawReference();});
  document.addEventListener('click',e=>{const b=e.target.closest('[data-champion-builds]');if(b)openReference(b.dataset.championBuilds,b);});
  champSelect.addEventListener('change',()=>{selected=champSelect.value;itemFilter='';drawReference();MetaBuilds.request(selected);});
  itemSelect.addEventListener('change',()=>{itemFilter=itemSelect.value;drawReference();});
  document.getElementById('reference-equipped').addEventListener('change',e=>{matchEquipped=e.target.checked;drawReference();});
  document.getElementById('reference-results').addEventListener('click',e=>{const b=e.target.closest('[data-reference-filter]');if(b){itemFilter=b.dataset.referenceFilter;drawReference();}});
  document.getElementById('reference-site').addEventListener('click',()=>{
    MetaReference.openPage('https://www.metatft.com/units/'+encodeURIComponent(selected),selected+' · MetaTFT',IconUI.champion(selected));
  });
  site.addEventListener('close',()=>document.getElementById('meta-frame').removeAttribute('src'));
  reference.addEventListener('close',()=>{champPicker.close();itemPicker.close();if(opener){opener.setAttribute('aria-expanded','false');if(opener.isConnected)opener.focus();}});
  document.addEventListener('carousel-meta-updated',()=>{if(reference.open)drawReference();});
  document.addEventListener('carousel-new-game',()=>{reference.close();site.close();document.getElementById('meta-frame').removeAttribute('src');});
  const oldRender=render;render=function(){
    LootTracker.ensure(state);oldRender();
    for(const card of document.querySelectorAll('#queue .qcard')){
      const q=state.queue.find(q=>q.uid===card.dataset.queueUid),owner=card.querySelector('.item-owner');if(!q?.champion||!owner)continue;
      const b=document.createElement('button');b.className='queue-champion';b.dataset.championBuilds=q.champion;b.innerHTML=owner.innerHTML;b.setAttribute('aria-label',q.champion+' S/A builds');b.setAttribute('aria-haspopup','dialog');b.setAttribute('aria-expanded','false');owner.replaceChildren(b);
    }
    const h=state.lootHistory;
    document.getElementById('loot-enabled').checked=state.lootTieBreak!==false;document.getElementById('loot-enabled').disabled=!h.complete;
    document.getElementById('loot-summary').textContent='Loot-history tie-break · '+(!h.complete?'unavailable':state.lootTieBreak===false?'off':'estimate');
    document.getElementById('loot-coverage').textContent=h.complete?'Tracks natural PvE components from the start of this game.':'This game predates source tracking. Start a new game for a complete history; current inventory is preserved.';
    document.getElementById('loot-counts').innerHTML='<span>Natural drops</span>'+componentOrder.slice(0,8).map(id=>`<span title="${esc(byId[id].name)}" aria-label="${esc(byId[id].name)}: ${h.counts[id]||0} natural drops">${icon(id)} ×${h.counts[id]||0}</span>`).join('');
    for(const el of document.querySelectorAll('#shopping .need')){const id=el.querySelector('[data-action="gain"]')?.dataset.id;if(!id)continue;el.querySelector('[data-action="gain"]').setAttribute('aria-label','Got one '+byId[id].name+' from carousel');if(h.complete&&state.lootTieBreak!==false&&(h.counts[id]||0)>0)el.querySelector('.needname').insertAdjacentHTML('beforeend',`<small class="loot-history-label">${h.counts[id]} prior PvE drop${h.counts[id]===1?'':'s'} · tie-break only</small>`);}
    if(reference.open){
      if(lastSnapshot!==Academy.snapshot)champions();
      MetaBuilds.request(selected);drawReference();
    }
  };
  render();
})();

(() => {
  const center=document.querySelector('.centercol'),queueColumn=document.createElement('div');queueColumn.className='plan-queue';
  while(center.firstChild)queueColumn.append(center.firstChild);center.append(queueColumn);
  const overview=document.createElement('aside');overview.className='plan-overview';overview.setAttribute('aria-label','Academy build progress and advice');center.append(overview);
  overview.innerHTML='<section class="board-panel panel" aria-label="Final board"><div class="board-heading"><span id="board-source-status" class="source-notice"></span><a id="board-source" target="_blank" rel="noopener noreferrer">Academy original ↗</a></div><div id="position-board"></div><div class="board-legend"><span>○ Planned</span><span>◐ Components ready</span><span>✓ Completed</span><span>↔ Adjusted plan</span></div><div id="board-extras"></div></section><section class="tips-panel panel"><div class="tips-heading"><h2>Academy tips</h2></div><div id="academy-tips"></div></section>';
  const origin=document.createElement('div');origin.className='academy-order';origin.innerHTML='<button id="restore-academy" class="quiet">Reset targets to Academy</button>';overview.prepend(origin);origin.prepend(document.getElementById('academy-priority'));
  document.getElementById('restore-academy').addEventListener('click',()=>mutate(()=>PlanAdvisor.restoreAcademy(state),'Academy targets restored. Inventory kept.'));
  const diagnostics=document.createElement('details');diagnostics.className='data-diagnostics';diagnostics.innerHTML='<summary>MetaTFT connection details</summary><p>Live checks run for assigned champions after a verified refresh, on focus, and while this tab is visible. Stats can guide pivots for 15 minutes. A failed check makes prior stats stale reference.</p><p>Host: <code>api-hc.metatft.com</code><br>Endpoints: <code>unit_detail_overall</code> and <code>unit_detail_items</code>. Filters: ranked, Platinum+, current patch, last 3 days, three-item builds. No API key.</p><div id="meta-diagnostics"></div>';
  document.getElementById('settings-dialog').append(diagnostics);
  if(state.activeComp&&!state.activeComp.guide){const g=Academy.guide(state);if(g){state.activeComp.guide=Academy.cleanGuide(g);save();}}
  let assignmentUid='';
  const assign=document.createElement('dialog');assign.id='assign-holder';assign.innerHTML='<div class="modal-heading"><h2 id="holder-title">Item holder</h2><button data-close="assign-holder" aria-label="Close holder chooser">×</button></div><p>Assign this completed item so the board and suggestions use it.</p><label>Champion <select id="holder-select"></select></label><button id="holder-save">Assign item</button>';document.body.append(assign);
  assign.setAttribute('aria-labelledby','holder-title');
  const holderPicker=IconUI.picker(document.getElementById('holder-select'),'champion','Item holder');
  function champNames(){return [...new Set([...(Academy.guide(state)?.finalComp||[]).map(c=>Academy.snapshot.champions.find(u=>u.apiName===c.apiName)?.name),...state.queue.map(q=>q.champion)].filter(Boolean))];}
  function openHolder(uid){const q=state.queue.find(q=>q.uid===uid&&q.done);if(!q)return;assignmentUid=uid;document.getElementById('holder-title').innerHTML=IconUI.itemLabel(q.item)+'<span> · holder</span>';const s=document.getElementById('holder-select');s.innerHTML='<option value="">Unassigned</option>'+champNames().map(n=>`<option value="${esc(n)}">${esc(n)}</option>`).join('');s.value=Academy.equipment(state).get(uid)||'';holderPicker.refresh();holderPicker.close();assign.showModal();}
  document.getElementById('holder-save').addEventListener('click',()=>{const q=state.queue.find(q=>q.uid===assignmentUid&&q.done);const name=document.getElementById('holder-select').value;
    if(q&&!Academy.canEquip(state,name,q.item,q.uid)){toast(name+' has no room for this item.');return;}
    if(q)mutate(()=>{q.champion=name;},'Item holder updated.');assign.close();});
  document.addEventListener('click',e=>{const b=e.target.closest('[data-assign-holder]');if(b)openHolder(b.dataset.assignHolder);});
  const champIcon=(unit)=>{const c=Academy.snapshot.champions.find(c=>c.apiName===unit.apiName),embedded=ACADEMY_BUNDLED.champions.find(c=>c.apiName===unit.apiName)?.icon;return {cost:c?.cost||1,name:c?.name||unit.apiName.replace(/^DA_/,''),src:embedded?.startsWith('data:')?embedded:c?.icon||'/champion-icons/'+encodeURIComponent(unit.apiName)};};
  function renderBoard(){
    const guide=Academy.guide(state);overview.hidden=!guide;origin.hidden=!guide;if(!guide)return;
    const activePatch=state.activeComp?.patch;
    const current=Academy.live&&activePatch===Academy.snapshot.patch&&Academy.currentGuide(state);
    document.getElementById('board-source-status').textContent=current?'':`Saved plan${activePatch?' · Patch '+activePatch:''}`;
    document.getElementById('restore-academy').disabled=!Academy.currentGuide(state);
    const source=document.getElementById('board-source'),sourceGuide=Academy.currentGuide(state)||guide;
    source.href='https://tftacademy.com/tierlist/comps'+(sourceGuide.compSlug?'/'+encodeURIComponent(sourceGuide.compSlug):'');
    source.setAttribute('aria-label','View original '+guide.title+' guide on TFT Academy (opens in a new tab)');
    const holders=Academy.equipment(state),allocated=Tracker.allocate(state,DATA.items),rows=new Map(allocated.rows.map(q=>[q.uid,q]));
    const names=new Set(guide.finalComp.map(c=>champIcon(c).name));
    const plan=state.queue.filter(q=>names.has(q.done?holders.get(q.uid):q.champion));
    const cell=(u)=>{
      if(!u)return '<div class="board-cell empty-cell" aria-hidden="true"><span></span></div>';
      const c=champIcon(u),items=plan.filter(q=>(q.done?holders.get(q.uid):q.champion)===c.name);
      const baseline=u.items.map(id=>Academy.itemMap.get(id));const actual=items.map(q=>q.item);
      const adjusted=baseline.length!==actual.length||!MetaBuilds.fits(baseline,actual);
      const color=['','#a5a5a5','#19bc69','#158ee8','#a046d0','#eacb4e'][Math.min(5,c.cost)]||'#a5a5a5';
      return `<div class="board-cell unit-cell" style="--unit-color:${color}" aria-label="${esc(c.name)}, Academy target ${u.stars||1} star${u.stars===1?'':'s'}"><button class="board-champion" data-champion-builds="${esc(c.name)}" aria-label="Open ${esc(c.name)} S/A item builds" aria-haspopup="dialog" aria-expanded="false" title="${esc(c.name)} · S/A item builds"><span class="champion-hex"><img class="champion-portrait" src="${esc(c.src)}" alt="" width="64" height="64"></span><span class="board-stars">${u.stars>1?'★'.repeat(u.stars):''}</span><span class="board-name">${esc(c.name)}</span></button><div class="board-items">${items.map(q=>{
        const r=rows.get(q.uid),ready=!q.done&&r?.slots.length===2&&r.slots.every(s=>s.have),label=q.done?'Completed':ready?'Components ready':'Planned';
        return `<button class="board-item ${q.done?'is-done':ready?'is-ready':'is-planned'}" ${q.done?`data-assign-holder="${q.uid}"`:`data-board-target="${q.uid}"`} title="${esc(byId[q.item].name)} · ${label}${q.done?' · click to change holder':' · click to pivot'}" aria-label="${esc(c.name)}: ${esc(byId[q.item].name)}, ${label}">${icon(q.item)}<b>${q.done?'✓':ready?'◐':''}</b></button>`;
      }).join('')}</div>${adjusted?'<span class="board-adjusted" title="Your item plan differs from Academy">↔</span>':''}</div>`;
    };
    const occupied=new Map(),unplaced=[];for(const u of guide.finalComp){if(Number.isInteger(u.boardIndex)&&u.boardIndex>=0&&u.boardIndex<28&&!occupied.has(u.boardIndex))occupied.set(u.boardIndex,u);else unplaced.push(u);}
    document.getElementById('position-board').innerHTML=Array.from({length:4},(_,r)=>`<div class="hex-row">${Array.from({length:7},(_,c)=>cell(occupied.get(r*7+c))).join('')}</div>`).join('')+(unplaced.length?'<div class="unplaced-units"><small>Position not supplied by Academy</small>'+unplaced.map(cell).join('')+'</div>':'');
    const extras=state.queue.filter(q=>q.done&&!names.has(holders.get(q.uid)));
    document.getElementById('board-extras').innerHTML=extras.length?'<span>Assign completed items</span>'+extras.map(q=>`<button data-assign-holder="${q.uid}" title="Assign ${esc(byId[q.item].name)} to a champion">${icon(q.item)}<span>${q.champion?IconUI.championLabel(q.champion):'Choose holder'}</span></button>`).join(''):'';
    const tips=[{stage:'Build',tip:guide.augmentsTip||''},...[2,3,4].map(n=>({stage:'Stage '+n,tip:(guide.tips||[]).find(t=>String(t.stage).match(/\d+/)?.[0]===String(n))?.tip||''}))];
    document.getElementById('academy-tips').innerHTML=tips.map(t=>`<section class="academy-tip"><h3>${esc(t.stage)}</h3><p>${esc(t.tip||'No tip provided.')}</p></section>`).join('');
  }

  function drawConnections(){
    document.getElementById('meta-diagnostics').innerHTML=MetaBuilds.connections().map(s=>`<p><b>${IconUI.championLabel(Academy.snapshot.champions.find(c=>c.apiName===s.unit)?.name||s.unit)}</b> · ${esc(s.source||'no data')} · checked ${new Date(s.checked).toLocaleTimeString()}${s.error?`<br><span class="connection-error">${esc(s.error)} · saved stats are reference only</span>`:''}</p>`).join('')||'<p>No requests yet. Import a comp or choose a champion in S/A item builds.</p>';
  }
  overview.addEventListener('click',e=>{
    const target=e.target.closest('[data-board-target]');if(target)PivotDialog.open(target.dataset.boardTarget);
  });
  const oldRender=render;render=function(){oldRender();renderBoard();drawConnections();
    for(const tile of document.querySelectorAll('#completed .completeitem')){const uid=tile.querySelector('[data-action="restore"]')?.dataset.id,img=tile.querySelector('img');if(!uid||!img)continue;const button=document.createElement('button');button.className='completed-holder';button.dataset.assignHolder=uid;const q=state.queue.find(q=>q.uid===uid);button.setAttribute('aria-label',`Assign ${byId[q.item].name}; holder: ${Academy.equipment(state).get(uid)||'unassigned'}`);img.before(button);button.append(img);}
  };
  document.addEventListener('carousel-meta-updated',()=>{renderBoard();drawConnections();});
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Academy is the baseline.</b> The board uses its positioning and target stars; item slots reflect your tracked plan. Dim items are planned, amber items have reserved components, and checked items are completed. Click a planned board item to choose a pivot.</li><li><b>Assign completed items</b> with the holder selector when receiving an item, or by clicking its completed icon. MetaTFT can then propose a compatible S/A combination for the remaining slots. Use the champion’s S/A builds dialog to pivot remaining targets; inventory stays intact. Undo reverses the change. Reset targets to Academy restores the baseline around existing inventory.</li>');
  render();
})();

/* Native dialog backdrops belong to the dialog element. Only a press AND
   release outside its rectangle dismisses it; clicks in padding stay open. */
const DialogDismiss = {
  outside(dialog,event){const r=dialog.getBoundingClientRect();return Number.isFinite(event.clientX)&&Number.isFinite(event.clientY)&&(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom);}
};
(() => {
  let pressed=null;
  document.addEventListener('pointerdown',e=>{const d=e.target.closest?.('dialog[open]');pressed=d&&DialogDismiss.outside(d,e)?d:null;},true);
  document.addEventListener('pointercancel',()=>{pressed=null;},true);
  document.addEventListener('click',e=>{const d=e.target.closest?.('dialog[open]');if(d&&pressed===d&&DialogDismiss.outside(d,e))d.close();pressed=null;},true);
})();

(() => {
  let expanded=false,catalogSignature='',exploring=false,lastComp=state.activeComp?.id||'',unitCost=0,specialType='all';
  const panel=document.createElement('section');panel.id='comp-finder';panel.className='panel comp-finder';panel.setAttribute('aria-labelledby','finder-title');
  panel.innerHTML=`<div class="finder-heading"><div><h2 id="finder-title">Explore builds</h2><p>Your board, your drops → an Academy plan to aim for.</p></div></div>
  <div class="explore-inputs"><section class="explore-board"><div class="explore-label"><h3>Current champions</h3><span>Board + bench · highest star per champion</span></div><div class="unit-search-row"><label class="visuallyhidden" for="explore-unit-search">Add a champion</label><input id="explore-unit-search" class="search" placeholder="Add champion… type a name, Enter" autocomplete="off" type="search" aria-controls="explore-unit-results"><button id="explore-browse" class="quiet">Browse</button></div><div id="explore-unit-results" class="unit-search-results" hidden></div><div id="explore-current-units" class="current-units"></div></section>
  <section class="explore-inventory"><div class="finder-controls"><label for="first-augment-trigger">First augment</label><select id="first-augment"></select></div><p id="augment-note" class="finder-note"></p><div class="explore-label"><h3>Completed items</h3><button id="explore-items-open" class="quiet">Browse all</button></div><div class="owned-search-wrap"><label class="visuallyhidden" for="owned-item-search">Add an owned completed item</label><input id="owned-item-search" class="search" type="search" placeholder="Add owned item… Rageblade, emblem, radiant…" autocomplete="off" aria-controls="owned-item-results"><div id="owned-item-results" hidden></div></div><div id="explore-owned-items"></div><small class="explore-inventory-note">Track loose components on the component bench.</small></section></div>
  <p id="finder-tier-notice" class="finder-note"></p><div class="finder-list-heading"><strong>Closest routes from what you have</strong><span>Ranked by effective score within each group</span></div><div id="comp-suggestions"></div><button id="finder-more" class="quiet"></button>
  <details class="finder-method"><summary>How this is ranked</summary><p>Effective score = fit + ${CompFinder.tierFitGap} points per tier step. S adds ${2*CompFinder.tierFitGap}, A and unlocked X add ${CompFinder.tierFitGap}, and B adds 0. Ties go to the higher fit.</p><p>Academy routes for owned emblems come first. Fit includes up to +${CompFinder.primaryEmblemCap} for Academy emblem matches and +${CompFinder.flexEmblemCap} for other emblem matches. Builds that still require an unlock appear last.</p></details>`;
  document.querySelector('.plan-queue').prepend(panel);
  const paste=document.createElement('button');paste.id='paste-comp';paste.type='button';
  paste.textContent='Paste a comp';panel.querySelector('.finder-heading').append(paste);
  paste.addEventListener('click',()=>AcademyUI.openImport());
  const exploreInputs=panel.querySelector('.explore-inputs');
  const boardEditor=exploreInputs.querySelector('.explore-board');
  const planEditor=document.createElement('details');
  planEditor.className='panel plan-champions';
  planEditor.innerHTML='<summary>Edit current champions</summary>';
  panel.before(planEditor);
  const alternatives=document.createElement('section');
  alternatives.className='panel pivot-section';
  alternatives.setAttribute('aria-labelledby','comp-alternative-title');
  alternatives.innerHTML='<div><h2 id="comp-alternative-title">No better fit yet</h2><p id="comp-alternative-status"></p></div><button type="button" data-choose-comp="" hidden></button>';
  panel.after(alternatives);
  const alternativeTitle=alternatives.querySelector('h2');
  const alternativeButton=alternatives.querySelector('button');
  const compFit=document.getElementById('comp-fit');
  const alternativeStatus=alternatives.querySelector('p');
  const mode=document.createElement('button');mode.id='explore-mode';mode.className='quiet';mode.textContent='Explore builds';document.querySelector('.actions').prepend(mode);
  mode.addEventListener('click',()=>{
    exploring=!exploring;draw();
    if(exploring)panel.scrollIntoView({block:'start'});
  });
  const select=panel.querySelector('select');select.innerHTML='<option value="">Not chosen yet</option>';
  const picker=IconUI.picker(select,'augment','First augment',query=>AugmentAdvisor.searchNotice(query));
  select.addEventListener('change',()=>{
    const id=select.value,augment=CompFinder.augment(id);
    if(augment&&id!==state.firstAugment&&!AugmentAdvisor.eligible(augment,0)){
      select.value=state.firstAugment||'';
      AugmentUI.open(0,id);
      return;
    }
    mutate(()=>{state.firstAugment=id;state.chosenAugments||=['','',''];state.chosenAugments[0]=id;},'First augment updated.');
  });
  panel.querySelector('#finder-more').addEventListener('click',()=>{expanded=!expanded;draw();});
  panel.parentElement.addEventListener('click',e=>{
    const b=e.target.closest('[data-choose-comp]')||e.target.closest('.comp-suggestion')?.querySelector('[data-choose-comp]');if(!b||b.disabled||e.target.closest('details'))return;
    try{
      exploring=false;
      mutate(()=>CompFinder.choose(state,b.dataset.chooseComp),'Academy plan loaded. Board and inventory kept.');
      if(panel.contains(b))window.scrollTo(0,0);
    }catch(err){toast(err.message);}
  });
  const unitsDialog=document.createElement('dialog');unitsDialog.id='explore-unit-dialog';unitsDialog.setAttribute('aria-labelledby','unit-dialog-title');
  unitsDialog.innerHTML='<div class="modal-heading"><h2 id="unit-dialog-title">Your champions</h2><button data-close="explore-unit-dialog" aria-label="Close champion picker">×</button></div><input class="search" id="unit-dialog-search" type="search" placeholder="Find a champion…" aria-label="Find a champion"><div id="unit-costs" class="explore-tabs" role="group" aria-label="Champion cost"></div><div id="unit-dialog-list" class="unit-catalog"></div><p class="finder-note">Click to add or remove. Set stars on your board.</p>';
  document.body.append(unitsDialog);
  const itemsDialog=document.createElement('dialog');itemsDialog.id='explore-item-dialog';itemsDialog.setAttribute('aria-labelledby','explore-item-title');
  itemsDialog.innerHTML='<div class="modal-heading"><h2 id="explore-item-title">Items you own</h2><button data-close="explore-item-dialog" aria-label="Close owned item picker">×</button></div><input class="search" id="explore-item-search" type="search" placeholder="Find an item…" aria-label="Find an owned item"><div id="explore-item-tabs" class="explore-tabs" role="group" aria-label="Item type"></div><div id="explore-item-list" class="special-catalog"></div><p class="finder-note">Record items you already own. One click per copy; components stay unchanged.</p>';
  document.body.append(itemsDialog);
  const search=panel.querySelector('#explore-unit-search'),results=panel.querySelector('#explore-unit-results');
  function unitButton(c,attr='data-add-unit'){
    const selected=(state.currentUnits||[]).some(u=>u.apiName===c.apiName);
    return `<button ${attr}="${esc(c.apiName)}" class="unit-pick cost-${c.cost}" ${attr==='data-toggle-unit'?`aria-pressed="${selected}"`:''} aria-label="${attr==='data-toggle-unit'&&selected?'Remove':'Add'} ${esc(c.name)}"><span>${IconUI.champion(c.apiName)}${selected?'<b>✓</b>':''}</span><span>${esc(c.name)}</span><small>${c.cost}g</small></button>`;
  }
  function drawSearch(){const q=Academy.normalizeName(search.value);results.hidden=!q;results.innerHTML=q?CompFinder.champions().filter(c=>Academy.normalizeName(c.name).includes(q)).slice(0,12).map(c=>unitButton(c)).join('')||'<p class="finder-note">No champions found.</p>':'';}
  function drawUnitDialog(){
    const q=Academy.normalizeName(document.getElementById('unit-dialog-search').value);
    document.getElementById('unit-costs').innerHTML=[0,1,2,3,4,5].map(n=>`<button data-unit-cost="${n}" aria-pressed="${n===unitCost}">${n?n+'g':'All'}</button>`).join('');
    document.getElementById('unit-dialog-list').innerHTML=CompFinder.champions().filter(c=>(!unitCost||c.cost===unitCost)&&Academy.normalizeName(c.name).includes(q)).map(c=>unitButton(c,'data-toggle-unit')).join('')||'<p class="finder-note">No champions found.</p>';
  }
  function drawItemsDialog(){
    const q=Academy.normalizeName(document.getElementById('explore-item-search').value);
    document.getElementById('explore-item-tabs').innerHTML=[['all','All'],['craftables','Standard'],['emblems','Emblems'],['radiants','Radiant'],['ornns','Artifacts'],['others','Other']].map(([id,name])=>`<button data-special-type="${id}" aria-pressed="${specialType===id}">${name}</button>`).join('');
    const found=CompFinder.ownedCatalog().filter(i=>(specialType==='all'||i.type===specialType)&&Academy.normalizeName(i.name).includes(q));
    document.getElementById('explore-item-list').innerHTML=found.flatMap(i=>{const id=i.id;if(!byId[id])return [];const count=state.queue.filter(q=>q.done&&q.item===id).length;
      return [`<button class="special-pick" data-owned-add="${esc(id)}" aria-label="Add owned ${esc(i.name)}${count?', '+count+' already recorded':''}" title="${esc(i.name)}">${icon(id)}<span>${esc(i.name.replace(/^Radiant /,''))}</span>${count?`<b>×${count}</b>`:''}</button>`];}).join('')||'<p class="finder-note">No matching items in this category.</p>';
  }
  const ownedSearch=document.getElementById('owned-item-search'),ownedResults=document.getElementById('owned-item-results');
  function drawOwnedSearch(){
    const q=Academy.normalizeName(ownedSearch.value);ownedResults.hidden=!q;
    const labels={craftables:'Standard',radiants:'Radiant',ornns:'Artifact',emblems:'Emblem',others:'Other'};
    const found=CompFinder.ownedCatalog().filter(i=>Academy.normalizeName(i.name).includes(q)).sort((a,b)=>Number(!Academy.normalizeName(a.name).startsWith(q))-Number(!Academy.normalizeName(b.name).startsWith(q))||a.name.localeCompare(b.name)).slice(0,10);
    ownedResults.innerHTML=q?found.map(i=>`<button data-owned-quick="${esc(i.id)}" aria-label="Record owned ${esc(i.name)}">${icon(i.id)}<span>${esc(i.name)}</span><small>${labels[i.type]||'Other'}</small></button>`).join('')||'<p class="finder-note">No matching items. Try the item name or Browse all.</p>':'';
  }
  function receiveOwned(id){if(!byId[id])return;mutate(()=>{const q=state.queue.find(q=>!q.done&&q.item===id&&Academy.canEquip(state,q.champion,id));if(q)OfflineTracker.receive(state,q);else state.queue.push({uid:crypto.randomUUID(),item:id,done:true,received:true,used:{},usedSources:{},champion:''});},byId[id].name+' recorded.');}
  ownedSearch.addEventListener('input',drawOwnedSearch);
  ownedSearch.addEventListener('keydown',e=>{if(e.key==='Enter'){const b=ownedResults.querySelector('button');if(b){e.preventDefault();b.click();}}else if(e.key==='Escape'){ownedSearch.value='';drawOwnedSearch();}else if(e.key==='ArrowDown'){e.preventDefault();ownedResults.querySelector('button')?.focus();}});
  search.addEventListener('input',drawSearch);
  search.addEventListener('keydown',e=>{if(e.key==='Enter'){const b=results.querySelector('button');if(b){e.preventDefault();b.click();}}else if(e.key==='Escape'){search.value='';drawSearch();}else if(e.key==='ArrowDown'){e.preventDefault();results.querySelector('button')?.focus();}});
  panel.querySelector('#explore-browse').addEventListener('click',()=>{unitCost=0;document.getElementById('unit-dialog-search').value='';drawUnitDialog();unitsDialog.showModal();document.getElementById('unit-dialog-search').focus();});
  panel.querySelector('#explore-items-open').addEventListener('click',()=>{specialType='all';document.getElementById('explore-item-search').value='';drawItemsDialog();itemsDialog.showModal();document.getElementById('explore-item-search').focus();});
  document.getElementById('unit-dialog-search').addEventListener('input',drawUnitDialog);document.getElementById('explore-item-search').addEventListener('input',()=>{specialType='all';drawItemsDialog();});
  document.addEventListener('click',e=>{
    let b=e.target.closest('[data-add-unit]');if(b){mutate(()=>CompFinder.addUnit(state,b.dataset.addUnit),'Champion added.');search.value='';drawSearch();search.focus();}
    b=e.target.closest('[data-toggle-unit]');if(b){const id=b.dataset.toggleUnit;mutate(()=>{if((state.currentUnits||[]).some(u=>u.apiName===id))state.currentUnits=state.currentUnits.filter(u=>u.apiName!==id);else CompFinder.addUnit(state,id);},'Board updated.');}
    b=e.target.closest('[data-unit-stars]');if(b)mutate(()=>{const u=state.currentUnits?.find(u=>u.apiName===b.dataset.unit);if(u)u.stars=Number(b.dataset.unitStars);},'Star level updated.');
    b=e.target.closest('[data-unit-remove]');if(b)mutate(()=>{state.currentUnits=(state.currentUnits||[]).filter(u=>u.apiName!==b.dataset.unitRemove);},'Champion removed.');
    b=e.target.closest('[data-unit-cost]');if(b){unitCost=Number(b.dataset.unitCost);drawUnitDialog();}
    b=e.target.closest('[data-special-type]');if(b){specialType=b.dataset.specialType;drawItemsDialog();}
    b=e.target.closest('[data-owned-add]');if(b)receiveOwned(b.dataset.ownedAdd);
    b=e.target.closest('[data-owned-quick]');if(b){receiveOwned(b.dataset.ownedQuick);ownedSearch.value='';drawOwnedSearch();ownedSearch.focus();}
    if(!e.target.closest('.owned-search-wrap'))ownedResults.hidden=true;
    b=e.target.closest('[data-owned-remove]');if(b)mutate(()=>{state.queue=state.queue.filter(q=>q.uid!==b.dataset.ownedRemove);},'Owned item removed. Undo to restore.');
    if(!e.target.closest('.explore-board'))results.hidden=true;
  });
  document.addEventListener('error',e=>{if(!e.target.classList?.contains('augment-icon'))return;const fallback=document.createElement('span');fallback.className='augment-icon augment-fallback';fallback.textContent='✦';fallback.setAttribute('aria-hidden','true');e.target.replaceWith(fallback);},true);
  const chips=ids=>ids.map(id=>`<span class="finder-item" title="${esc(byId[id]?.name||id)}" aria-label="${esc(byId[id]?.name||id)}">${icon(id)}</span>`).join('');
  const unitChips=units=>units.map(u=>`<span class="fit-unit" title="${esc(u.name)} ${u.stars}★${u.targetStars&&u.targetStars>u.stars?' → target '+u.targetStars+'★':''}" aria-label="${esc(u.name)}, ${u.stars} stars">${IconUI.champion(u.apiName)}<b>${u.stars}★</b></span>`).join('');
  function drawBoard(){
    const units=CompFinder.units(state);
    document.getElementById('explore-current-units').innerHTML=units.map(u=>`<div class="current-unit"><div>${IconUI.champion(u.apiName)}<strong>${esc(u.name)}</strong><button class="unit-remove" data-unit-remove="${esc(u.apiName)}" aria-label="Remove ${esc(u.name)}">×</button></div><div class="unit-stars" role="group" aria-label="${esc(u.name)} star level">${[1,2,3].map(n=>`<button data-unit-stars="${n}" data-unit="${esc(u.apiName)}" data-focus="unit-${esc(u.apiName)}-${n}" aria-pressed="${u.stars===n}" aria-label="${esc(u.name)} ${n} star${n>1?'s':''}">${n}★</button>`).join('')}</div></div>`).join('')||'<p class="finder-note">Add a few units to see which boards you’re closest to.</p>';
    if(unitsDialog.open)drawUnitDialog();drawSearch();
  }
  function draw(){
    const comp=state.activeComp?.id||'';if(comp!==lastComp){exploring=false;lastComp=comp;}
    panel.hidden=!!state.activeComp&&!exploring;mode.hidden=!state.activeComp;mode.textContent=exploring?'Back to plan':'Explore builds';mode.setAttribute('aria-pressed',String(exploring));
    planEditor.hidden=!panel.hidden;
    const editorParent=panel.hidden?planEditor:exploreInputs;
    if(boardEditor.parentElement!==editorParent){
      if(panel.hidden)planEditor.append(boardEditor);
      else exploreInputs.prepend(boardEditor);
    }
    drawBoard();
    document.querySelector('.centercol').classList.toggle('exploring-plan',!!state.activeComp&&exploring);
    alternatives.hidden=!state.activeComp;
    const current=Academy.currentGuide(state),guide=current||Academy.guide(state);
    const fit=current&&CompFinder.evaluate(state,current);
    compFit.hidden=!state.activeComp;
    const tier=fit?.unlocked?'X · Unlocked':guide?.tier==='X'&&fit?'X · Situational':guide?.tier;
    compFit.innerHTML=`${tier?academyTierBadges(guide,tier):''}<span>${fit?.selectable?'Fit score '+Number(fit.fitScore.toFixed(2)):'Fit score unavailable'}</span>`;
    const alternative=CompFinder.alternative(state)?.guide;
    alternativeTitle.textContent=alternative?'A better fit for your board':'No better fit yet';
    alternativeStatus.textContent=alternative?'Better fit for your current board and items.':Academy.isCurrent()
      ?'No better-fitting pivot available for your board and items.'
      :'Refresh live data to compare your plan with other comps.';
    alternativeButton.hidden=!alternative;
    alternativeButton.dataset.chooseComp=alternative?.id||'';
    alternativeButton.textContent=alternative?'Pivot to '+alternative.title:'';
    if(panel.hidden){picker.close();return;}
    document.getElementById('explore-owned-items').innerHTML=state.queue.filter(q=>q.done).map(q=>{
      const name=esc(byId[q.item].name), item=Academy.itemInfo(q.item);
      const art=item?.type==='emblems'
        ? `<button class="owned-emblem" data-explore-emblem="${esc(item.apiName)}" aria-haspopup="dialog" aria-label="Explore ${name}">${icon(q.item)}</button>`
        : icon(q.item);
      return `<span class="explore-owned" title="${name}">${art}<button data-owned-remove="${esc(q.uid)}" aria-label="Remove owned ${name}">×</button></span>`;
    }).join('')||'<span class="finder-note">No completed items recorded</span>';
    if(itemsDialog.open)drawItemsDialog();
    const selected=state.firstAugment||'';
    const catalog=CompFinder.augments().map(a=>({...a,value:a.ids.includes(selected)?selected:a.apiName}));
    const signature=JSON.stringify(catalog.map(a=>[a.value,a.name]))+'|'+selected;
    if(signature!==catalogSignature){
      catalogSignature=signature;
      select.innerHTML='<option value="">Not chosen yet</option>'+catalog.map(a=>`<option value="${esc(a.value)}">${esc(a.name)}</option>`).join('');
      if(selected&&!catalog.some(a=>a.value===selected))select.insertAdjacentHTML('beforeend',`<option value="${esc(selected)}">Saved augment (unavailable)</option>`);
      select.value=selected;picker.refresh();
    }
    const {rows,tierNotice,notice,guidance}=CompFinder.recommendations(state);
    const note=panel.querySelector('#augment-note');
    const held=CompFinder.heldAugments(state).length,hasMatch=rows.some(r=>r.augmentMatches.some(a=>a.academy||a.recommended));
    note.textContent=held?(hasMatch?'★ marks an Academy recommendation or a rules-based augment fit.':'Review each fit score for your augment’s contribution.'):'Optional · select your 2-1 augment.';
    note.title=CompFinder.augment(selected)?.description||'';
    panel.querySelector('#finder-tier-notice').textContent=tierNotice;
    panel.querySelector('.finder-list-heading').hidden=!rows.length;
    const groupLabels=['Academy routes for owned emblems','Other available builds','Builds with unmet requirements'];
    const visibleRows=expanded?rows:rows.slice(0,5);
    panel.querySelector('#comp-suggestions').innerHTML=visibleRows.map((r,n)=>{
      const newGroup=r.rankGroup!==visibleRows[n-1]?.rankGroup&&(n>0||r.rankGroup!==1);
      const heading=newGroup?`<h3 class="finder-group">${groupLabels[r.rankGroup]}</h3>`:'';
      const g=r.guide,tier=r.unlocked?'X · Unlocked':g.tier==='X'?'X · Situational':academyTier(g.tier).label,carry=g.mainChampion?.apiName;
      const fit=[r.keepers.length?`<span>Keep ${unitChips(r.keepers)}</span>`:'',r.early.length?`<span>Early ${unitChips(r.early)}</span>`:'',r.bridges.length?`<span>Trait bridge ${unitChips(r.bridges)}</span>`:'',r.matched.length?`<span>Owned ${chips(r.matched)}</span>`:'',r.used.length?`<span>Fits ${chips(r.used)}</span>`:'',r.ready.length?`<span>Can build ${chips(r.ready)}</span>`:'',r.earlyMatches.length?`<span>Early items ${chips(r.earlyMatches.map(m=>m.item))}</span>`:'',r.featuredOwned?`<span>Academy key item ${chips([r.featuredOwned])}</span>`:'',r.unmatched.length?`<span class="finder-unmatched">Off-plan ${chips(r.unmatched)}</span>`:'',r.unknownSpecial.some(id=>id!==r.featuredOwned)?`<span class="finder-unmatched">No supported match ${chips(r.unknownSpecial.filter(id=>id!==r.featuredOwned))}</span>`:''].filter(Boolean).join('');
      const special=r.specialMatches.map(s=>`<span class="special-destination" title="${esc(s.source)}">${chips([s.item])}<span>→</span>${IconUI.championLabel(s.champion)}<small>${esc(s.source)}</small></span>`).join('');
      const needs=[r.missingEmblems.length?`<span>Plan needs ${chips(r.missingEmblems)}</span>`:'',r.craftableEmblems.length?`<span>Emblem ready ${chips(r.craftableEmblems)}</span>`:'',r.missingAugment?`<span>Needs ${augmentIcon(r.missingAugment)} ${esc(CompFinder.augment(r.missingAugment)?.name||'required augment')}</span>`:'',r.missingCore.length?`<span>Aim for ${unitChips(r.missingCore.map(u=>({...u,stars:u.targetStars})))}</span>`:''].filter(Boolean).join('');
      const noFit=Object.values(state.owned).some(n=>n>0)||CompFinder.units(state).length?'No strong match yet':'Add items or units to personalize';
      const stars=r.augmentMatches.filter(a=>a.academy||a.recommended).map(a=>{
        const label=a.name+' · '+(a.academy?'Academy recommendation':'Rules-based augment fit');
        return `<span class="finder-augment-match" title="${esc(label)}" aria-label="${esc(label)}">${augmentIcon(a.id)}<b aria-hidden="true">★</b></span>`;
      }).join('');
      const breakdown=[
        `<li>+${r.tierBonus} · Academy tier ${esc(tier)} ranking bonus</li>`,
        ...r.reasons.map(({points,text})=>`<li>${points>0?'+':''}${Number(points.toFixed(2))} · ${esc(text)}</li>`)
      ].join('');
      return `${heading}<article class="comp-suggestion"><span class="finder-rank">${r.blocked?'':n+1}</span><div class="finder-comp"><div class="finder-titleline">${IconUI.champion(carry)}<h3>${esc(g.title)}</h3>${academyTierBadges(g,tier)}${stars}</div><div class="finder-fit">${fit||'<span class="muted">'+(stars?'Augment fit':noFit)+'</span>'}</div>${special?'<div class="special-destinations">'+special+'</div>':''}${needs?'<div class="finder-needs">'+needs+'</div>':''}${r.gateReason||r.unlockReason?`<p class="finder-note">${esc(r.gateReason||r.unlockReason)}</p>`:''}<details class="finder-method"><summary><span class="finder-fit-score">Fit score ${r.fitScore}</span> · <span class="finder-effective-score">Effective score ${r.effectiveScore}</span></summary><ul>${breakdown}</ul></details></div><button ${r.blocked?'disabled ':''}data-choose-comp="${esc(g.id)}" aria-label="Choose ${esc(g.title)}">Aim here</button></article>`;
    }).join('')||`<div class="finder-empty"><p role="status">${esc(notice)}</p><ul>${guidance.map(text=>`<li>${esc(text)}</li>`).join('')}</ul></div>`;
    const more=panel.querySelector('#finder-more');more.hidden=rows.length<=5;more.textContent=expanded?'Show fewer':`All ${rows.length} comps`;
    const empty=document.querySelector('#queue .empty');if(empty)empty.hidden=true;
  }
  document.addEventListener('carousel-new-game',()=>{expanded=false;exploring=false;planEditor.open=false;search.value='';ownedSearch.value='';drawOwnedSearch();picker.close();unitsDialog.close();itemsDialog.close();draw();});
  document.addEventListener('carousel-comp-imported',()=>{exploring=false;draw();window.scrollTo(0,0);});
  document.addEventListener('carousel-meta-updated',draw);
  document.addEventListener('click',e=>{const b=e.target.closest('[data-pivot-item]:not([data-pivot-kind])');if(b)PivotDialog.open(b.dataset.pivotItem);});
  const previous=render;render=function(){const focus=document.activeElement?.dataset.focus;previous();draw();if(focus?.startsWith('unit-'))document.querySelector('[data-focus="'+CSS.escape(focus)+'"]')?.focus();for(const card of document.querySelectorAll('#queue .qcard')){const uid=card.querySelector('[data-action="remove"]')?.dataset.id,img=card.querySelector('.qtop > .icon');if(!uid||!img)continue;const b=document.createElement('button');b.className='queue-item-pivot';b.dataset.pivotItem=uid;b.setAttribute('aria-label','Pivot '+byId[state.queue.find(q=>q.uid===uid).item].name);b.setAttribute('aria-haspopup','dialog');img.before(b);b.append(img);}};
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Explore builds:</b> type a champion name and Enter, then set its stars. Record your first augment and any completed items using the owned-item search or Browse all. Standard items, emblems, radiants, artifacts and other items are supported; click once per owned copy. Effective score combines your fit and a bonus for the Academy tier. Unbuilt wishlist items do not count. Suggestions update from your board and inventory. Aim here loads an Academy guide and preserves everything recorded. Radiants cover the corresponding normal-item targets. Other special-item carrier suggestions do not assign equipment automatically. Explore builds can be reopened from your plan. New game clears board, augment and inventory; Undo restores them.</li><li>Click an unfinished item icon on the board or queue to pivot. Click outside any dialog to close it.</li>');
  render();
})();

/* Compact controls; no round, HP, gold, carousel position or offer transcription. */
const DecisionUI = (()=>{
  let cacheKey='',current=null,pivotChampion='',pivotQuery='';
  const dialog=(id,title)=>{const el=document.createElement('dialog');el.id=id;el.setAttribute('aria-labelledby',id+'-title');el.innerHTML=`<div class="modal-heading"><h2 id="${id}-title">${title}</h2><button data-close="${id}" aria-label="Close">×</button></div>`;document.body.append(el);return el;};
  const pivot=dialog('champion-pivot','Pivot champion');
  pivot.innerHTML+='<p class="decision-note">Choose the new item. Completed items stay; remaining targets adjust together.</p><input id="champion-pivot-search" class="search" type="search" placeholder="Find your pivot item…" aria-label="Find a pivot item"><div id="champion-pivot-results" class="decision-list"></div>';
  const controls=document.createElement('div');controls.className='decision-controls';controls.innerHTML='<div class="tempo-control" role="group" aria-label="Item planning preference"><button data-tempo="balanced">Balanced</button><button data-tempo="urgent">Need strength now</button></div><button id="anvil-open">Anvil choices</button>';
  document.querySelector('.bench .panelhead').after(controls);
  const suggestion=document.createElement('div');suggestion.id='bench-plan';suggestion.className='bench-plan';document.getElementById('craft-strip').before(suggestion);
  const intent=document.createElement('div');intent.id='reference-intents';intent.className='reference-owned';document.getElementById('reference-owned').after(intent);
  document.querySelector('.shoppingintro').textContent='×N = still missing from your queue, after your bench. Planned needs first.';
  document.querySelector('.shoppingfoot').textContent='★ Pin within planned needs or alternatives. Got one records a carousel pick.';
  document.querySelector('.loot-note p').textContent='A historical bag heuristic, not verified current-set odds. Used only after equally useful component choices and pins. It does not predict when another component will drop.';
  function signature(){
    const names=[...new Set([...state.queue.map(q=>q.champion),...Academy.snapshot.guides.map(g=>Academy.snapshot.champions.find(c=>c.apiName===g.mainChampion?.apiName)?.name)].filter(Boolean))];
    return JSON.stringify(state)+'|'+Academy.revision+'|'+Academy.live+'|'+Academy.snapshot.sourceUpdated+'|'+names.map(n=>{const d=MetaBuilds.dataFor({champion:n});return (d?.updated||0)+':'+(d?.fetchedAt||0);}).join(',');
  }
  function get(){const key=signature();if(key!==cacheKey){cacheKey=key;const groups=DecisionPlanner.groups(state);current={groups,craft:DecisionPlanner.solve(state,groups),carousel:DecisionPlanner.carousel(state,groups)};}return current;}
  const compactItem=(id)=>`<span class="decision-item" title="${esc(byId[id].name)}" aria-label="${esc(byId[id].name)}">${icon(id)}</span>`;
  function drawPlan(){
    const result=get().craft,crafts=result.actions.flatMap(a=>a.crafts.map(id=>({id,champion:a.choice.champion,source:a.choice.source})));
    suggestion.hidden=!crafts.length;
    suggestion.innerHTML=crafts.length?'<span class="decision-label">'+(state.tempo==='urgent'?'Strength now':'Good together')+'</span><div class="bench-plan-items">'+crafts.map(c=>`<span class="bench-plan-item">${compactItem(c.id)}<small>${c.champion?IconUI.championLabel(c.champion):esc(byId[c.id].name)}</small></span>`).join('')+'</div><button id="craft-plan" class="quiet">Mark made'+(crafts.length>1?' · '+crafts.length:'')+'</button>':'';
    // Inline suggestions are derived from the same compatible batch, rather
    // than independently proposing mutually exclusive replacement items.
    document.querySelectorAll('.inline-pivot').forEach(el=>el.remove());
    for(const action of result.actions.filter(a=>a.choice.source==='meta')){
      const first=DecisionPlanner.pending(state,action.choice.champion)[0];if(!first)continue;
      const card=[...document.querySelectorAll('#queue .qcard')].find(el=>el.querySelector('[data-action="remove"]')?.dataset.id===first.uid);if(!card)continue;
      const box=document.createElement('div');box.className='inline-pivot decision-pivot';
      box.innerHTML=`<span>Compatible ${esc(action.choice.tier)} pivot</span><div>${action.crafts.map(compactItem).join('')}</div><button data-batch-champion="${esc(action.choice.champion)}">Build & adjust</button>`;card.append(box);
    }
  }
  function carouselIcon(target){
    if(!target)return '';
    const label=byId[target.item].name+(target.champion?' · '+target.champion:'')+(target.tier?' · MetaTFT '+target.tier+' build':'');
    return `<span class="carousel-target" data-carousel-item="${esc(target.item)}" data-source="${esc(target.source)}" title="${esc(label)}" aria-label="${esc(label)}">${icon(target.item)}</span>`;
  }
  function drawCarousel(){
    const rows=get().carousel;
    const row=(r,n)=>{
      const target=r.targets?.[0]||r.pivotTargets?.[0];
      const label=r.count||r.discovery?'':r.pivot?'Pivot item':'Not needed';
      return `<div class="need decision-need ${state.pins.includes(r.id)?'pinned':''}"><span class="pick-rank">${n+1}</span>${icon(r.id)}<div class="needname">${esc(shortNames[r.id])} ${r.count?`<b class="component-shortage" aria-label="${r.count} still needed">×${r.count}</b>`:''}${label?`<span class="component-option">${label}</span>`:''}</div>${carouselIcon(target)}<button data-action="pin" data-id="${r.id}" class="pin" aria-pressed="${state.pins.includes(r.id)}" aria-label="Pin ${esc(byId[r.id].name)}">${state.pins.includes(r.id)?'★':'☆'}</button><button data-action="gain" data-id="${r.id}" class="got" aria-label="Got one ${esc(byId[r.id].name)} from carousel">+ Got one</button></div>`;
    };
    document.getElementById('shopping').innerHTML=rows.map(row).join('');
  }
  function drawIntents(){
    const name=MetaReference.selected(),ids=DecisionPlanner.commitments(state,name);
    intent.hidden=!ids.length;intent.innerHTML=ids.length?'<span>Pivot target</span>'+ids.map(compactItem).join('')+'<button id="clear-pivot-intent" class="quiet" aria-label="Release pivot target">×</button>':'';
  }
  function drawPivot(){
    document.getElementById('champion-pivot-title').innerHTML=IconUI.champion(pivotChampion)+'<span>Pivot '+esc(pivotChampion)+'</span>';
    const query=Academy.normalizeName(pivotQuery),rows=[];
    for(const i of DATA.items){if(!Academy.normalizeName(i.name).includes(query))continue;const choice=DecisionPlanner.pivot(state,pivotChampion,i.id);if(choice)rows.push({item:i,choice,ready:OfflineTracker.canCraft(state.owned,i)});}
    rows.sort((a,b)=>Number(b.ready)-Number(a.ready)||'SA'.indexOf(a.choice.tier)-'SA'.indexOf(b.choice.tier)||b.choice.score-a.choice.score||a.item.name.localeCompare(b.item.name));
    document.getElementById('champion-pivot-results').innerHTML=rows.map(({item:i,choice:b,ready})=>{
      const owned=state.queue.some(q=>q.done&&q.item===i.id&&!q.champion);
      return `<article class="decision-row"><div class="decision-primary">${icon(i.id)}<div><strong>${esc(i.name)}</strong><small>MetaTFT ${b.tier} · ${b.games.toLocaleString()} games</small></div></div><div class="pivot-combination">${b.items.map(id=>`<span class="${DecisionPlanner.equipped(state,pivotChampion).some(x=>Academy.itemMatches(id,x))?'is-equipped':''}">${compactItem(id)}</span>`).join('')}</div><div class="decision-actions"><button data-plan-pivot="${esc(i.id)}">Plan pivot</button>${ready?`<button data-build-pivot="${esc(i.id)}">Build now</button>`:''}${owned?`<button data-owned-pivot="${esc(i.id)}">Use owned</button>`:''}</div></article>`;
    }).join('')||'<p class="decision-note">No supported S/A combination contains that item alongside your completed items. Your current plan stays intact.</p>';
  }
  function openPivot(name){pivotChampion=name;pivotQuery='';document.getElementById('champion-pivot-search').value='';drawPivot();pivot.showModal();MetaBuilds.request(name);document.getElementById('champion-pivot-search').focus();}
  function draw(){
    for(const b of document.querySelectorAll('[data-tempo]'))b.setAttribute('aria-pressed',String(b.dataset.tempo===(state.tempo||'balanced')));
    drawPlan();drawCarousel();drawIntents();
    if(pivot.open)drawPivot();
  }
  document.getElementById('champion-pivot-search').addEventListener('input',e=>{pivotQuery=e.target.value;drawPivot();});
  document.addEventListener('click',e=>{
    let b=e.target.closest('[data-tempo]');if(b)mutate(()=>state.tempo=b.dataset.tempo,b.dataset.tempo==='urgent'?'Prioritizing useful crafts now.':'Balanced planning.');
    b=e.target.closest('#craft-plan');if(b){const result=get().craft;if(result.actions.length)applyItemPivot(next=>DecisionPlanner.execute(next,result),'Items recorded. Remaining targets updated; Undo restores the whole change.');}
    b=e.target.closest('[data-batch-champion]');if(b){const action=get().craft.actions.find(a=>a.choice.champion===b.dataset.batchChampion);if(action)applyItemPivot(next=>DecisionPlanner.execute(next,{actions:[action]}),'Pivot crafted and remaining targets adjusted.');}
    b=e.target.closest('[data-plan-pivot],[data-build-pivot],[data-owned-pivot]');if(b){
      const id=b.dataset.planPivot||b.dataset.buildPivot||b.dataset.ownedPivot,mode=b.dataset.buildPivot?'craft':b.dataset.ownedPivot?'owned':'plan';
      applyItemPivot(next=>DecisionPlanner.applyPivot(next,pivotChampion,id,mode),'Champion plan updated. Completed items kept.',()=>{
        pivot.close();MetaReference.filter(id);drawIntents();
      });
    }
    b=e.target.closest('#clear-pivot-intent');if(b)mutate(()=>{delete state.pivotIntents?.[Academy.normalizeName(MetaReference.selected())];},'Pivot target released. Current queue kept.');

  });
  const oldRender=render;render=function(){oldRender();draw();};
  document.addEventListener('carousel-meta-updated',()=>{cacheKey='';draw();});
  document.addEventListener('carousel-new-game',()=>{pivot.close();cacheKey='';draw();});
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Balanced / Need strength now:</b> one optional preference. Both compare compatible crafts across your whole bench. Strength now tolerates more deviation from Academy for immediate crafts. These are fit estimates, not win probabilities. Suggestions never rewrite your queue until you use a build/pivot action.</li><li><b>Good together:</b> a bounded search of Academy targets and supported MetaTFT S/A combinations. Mark made records the entire displayed combination and spends components once. Undo reverses the transaction. Manual Craft now shortcuts remain available.</li><li><b>Champion pivot:</b> open S/A builds from a champion, then Pivot to an item. Plan pivot preserves equipment and replaces unfinished targets with a compatible S/A combination. Build now also spends the recipe; Use owned assigns an unassigned completed copy. A pivot target stays locked until built, removed, or released.</li><li><b>Anvil choices:</b> scan ranked icons and record only the item selected. Holder names are suggestions; an exact queued target is completed, otherwise the item remains unassigned. Component anvils follow the carousel ranking and record Other automatically. Browse the full list or compare only your offers; entering offers does not add inventory.</li>');
  for(const li of document.querySelectorAll('#help li'))if(li.textContent.startsWith('Build instead'))li.textContent='Build & adjust beneath a queued champion shows a compatible S/A pivot from the whole-bench plan. It updates that champion’s unfinished targets together. Completed items stay; Undo restores the transaction.';
  render();return {openPivot,refresh:draw,get};
})();

const AugmentUI=(()=>{
  let activeSlot=0,query='',searchRows=[],variants=null,searchIndex=0,result=null,contextKey='',lastSearchResults;
  const button=document.createElement('button');button.id='augment-open';button.textContent='Augment choices';document.querySelector('.decision-controls').append(button);
  const selected=document.createElement('div');selected.id='chosen-augments';selected.className='chosen-augments';document.querySelector('.decision-controls').after(selected);
  const modal=document.createElement('dialog');modal.id='augment-dialog';modal.setAttribute('aria-labelledby','augment-title');
  modal.innerHTML='<div class="modal-heading"><h2 id="augment-title">Choose your augment</h2><button data-close="augment-dialog" aria-label="Close augment chooser">×</button></div><div class="augment-stage" role="group" aria-label="Augment round"></div><div id="augment-verdict" role="status" aria-live="polite"></div><div class="augment-search-wrap"><label id="augment-search-label" for="augment-offer-search">Offer 1</label><input id="augment-offer-search" class="search" type="search" autocomplete="off" placeholder="Type a name, Enter → next offer" aria-controls="augment-search-results"><div id="augment-search-results" hidden></div></div><div id="augment-offers"></div><details class="augment-method"><summary>How this is compared</summary><p>Academy’s comp recommendations lead. When Academy does not list an offer for your comp, its description is checked against your item recipes, leveling or reroll plan, and combat roles.</p><p>Reroll advice requires an offer with no fit and an unseen Academy match of the same rarity and round in the catalog. Actual rerolls depend on your in-game pool. Record any rewards on the bench when received.</p><p id="augment-source"></p></details>';
  document.body.append(modal);
  const input=document.getElementById('augment-offer-search'),list=document.getElementById('augment-search-results');
  const badge=a=>['','Silver','Gold','Prismatic'][a.tier]||'Augment';
  function offers(){return AugmentAdvisor.ensure(state);}
  function getResult(){const key=JSON.stringify(state)+'|'+Academy.snapshot.sourceUpdated+'|'+Academy.snapshot.augments.length;if(key!==contextKey){contextKey=key;result=AugmentAdvisor.compare(state);}return result;}
  function drawSelected(){const ids=AugmentAdvisor.slots(state);selected.hidden=!ids.some(Boolean);selected.innerHTML=ids.map((id,n)=>{const a=CompFinder.augment(id);if(!id)return '';return `<button data-edit-augment="${n}" title="${esc(a?.name||'Saved augment')} · ${AugmentAdvisor.stages[n]}" aria-label="Review ${esc(a?.name||'saved augment')} at ${AugmentAdvisor.stages[n]}">${augmentIcon(id)}<span>${esc(a?.name||'Saved augment')}</span><small>${AugmentAdvisor.stages[n]}</small></button>`;}).join('');}
  function search(){
    const o=offers(),norm=Academy.normalizeName(query);list.hidden=!norm;
    const held=AugmentAdvisor.held(state);
    const relevance=name=>name===norm?0:name.startsWith(norm)?1:2;
    const groups=new Map();
    if(norm&&!variants){
      for(const a of CompFinder.augmentOptions(AugmentAdvisor.stages[o.round])){
        const key=a.name.trim().replace(/\s+/g,' ').toLowerCase();
        if(!Academy.normalizeName(a.name).includes(norm)||a.ids.some(id=>held.includes(id)||o.ids.includes(id)))continue;
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(a);
      }
    }
    searchRows=variants||[...groups.values()].map(choices=>{
      choices.sort((a,b)=>Number(AugmentAdvisor.eligible(b,o.round))-Number(AugmentAdvisor.eligible(a,o.round)));
      return {...choices[0],choices};
    }).sort((a,b)=>relevance(Academy.normalizeName(a.name))-relevance(Academy.normalizeName(b.name))||a.name.localeCompare(b.name)).slice(0,7);
    searchIndex=Math.max(0,Math.min(searchIndex,searchRows.length-1));
    const results=searchRows.map((a,n)=>{
      const multiple=a.choices?.length>1;
      const detail=multiple?'Choose the matching effect or rarity.':AugmentAdvisor.eligible(a,o.round)?a.description:AugmentAdvisor.roundNotice(a,o.round);
      return `<button class="${n===searchIndex?'search-active':''}" data-offer-result="${n}" title="${esc(a.description)}">${augmentIcon(a.apiName)}<span>${variants?'':`<strong>${esc(a.name)}</strong>`}<small>${esc(detail)}</small></span>${multiple?'':`<b class="augment-rarity rarity-${a.tier}">${badge(a)}</b>`}</button>`;
    }).join('')||'<p role="status">'+esc(AugmentAdvisor.searchNotice(query))+'</p>';
    if(results!==lastSearchResults){list.innerHTML=results;lastSearchResults=results;}
  }
  function draw(){
    drawSelected();if(!modal.open)return;
    const o=offers(),comparison=getResult(),logged=AugmentAdvisor.slots(state)[o.round];
    modal.querySelector('.augment-stage').innerHTML=AugmentAdvisor.stages.map((s,n)=>`<button data-augment-round="${n}" aria-pressed="${o.round===n}">${n+1}${['st','nd','rd'][n]} · ${s}${AugmentAdvisor.slots(state)[n]?' ✓':''}</button>`).join('');
    const verdict=document.getElementById('augment-verdict');verdict.dataset.action=comparison.action;verdict.textContent=comparison.message;
    if(comparison.academyNotice){const hint=document.createElement('small');hint.textContent=comparison.academyNotice;verdict.append(hint);}
    if(logged){const hint=document.createElement('small');hint.textContent='This round is already recorded. Taking a different augment replaces that record.';verdict.append(hint);}
    document.getElementById('augment-search-label').textContent='Offer '+(activeSlot+1)+' · type a few letters, Enter';
    document.getElementById('augment-offers').innerHTML=o.ids.map((id,slot)=>{
      const a=CompFinder.augment(id),r=comparison.rows.find(r=>r.slot===slot),best=comparison.best?.slot===slot&&comparison.action==='take',reroll=comparison.rerolls.find(row=>row.slot===slot);
      if(!a)return `<article class="augment-offer empty-offer ${slot===activeSlot?'active-slot':''}"><button data-offer-edit="${slot}"><span>${slot+1}</span>${id?'Limited evidence · Augment unavailable':'Add offer '+(slot+1)}</button></article>`;
      const name=`<span>${augmentIcon(id)}<strong>${esc(a.name)}</strong></span>`;
      const fit=best?'Best supported pick':reroll?'Consider reroll · if available':r?.invalid||r?.offRound?'Check offer':r?.academy?'Academy match':r?.contextual?'Contextual fit':'Limited evidence';
      const reasons=reroll?[reroll.reason,...r.reasons.slice(1).map(x=>x.text)]:(r?.reasons||[]).map(x=>x.text);
      const comparisonNote=reroll||r?.contextual
        ?`<small class="augment-comparison">Reroll advice compares known ${badge(a).toLowerCase()} augments at ${AugmentAdvisor.stages[o.round]}. Your in-game pool may differ.</small>`:'';
      const rounds=(r?.rounds||[]).map(round=>`<button class="quiet" data-offer-move="${round}" data-augment-id="${esc(id)}">Enter at ${AugmentAdvisor.stages[round]}</button>`).join('');
      return `<article class="augment-offer ${slot===activeSlot?'active-slot':''} ${best?'best-offer':''}"><div class="augment-offer-heading"><button data-offer-edit="${slot}" aria-label="Change offer ${slot+1}: ${esc(a.name)}">${name}</button><span class="augment-rarity rarity-${a.tier}">${badge(a)}</span><button class="quiet" data-offer-replace="${slot}">Enter reroll</button></div><div class="augment-fit-label">${fit}</div><div class="augment-reasons">${reasons.map(text=>`<span>${esc(text)}</span>`).join('')}${rounds}</div>${comparisonNote}<details class="augment-description"><summary>Effect</summary><p>${esc(a.description)}</p></details><button class="augment-take" data-augment-take="${slot}" ${r?.invalid?'disabled':''}>${r?.offRound?'Took this at '+AugmentAdvisor.stages[o.round]:'Took this'}</button></article>`;
    }).join('');
    document.getElementById('augment-source').textContent='Academy snapshot: '+(Academy.snapshot.sourceUpdated?new Date(Academy.snapshot.sourceUpdated).toLocaleDateString():'bundled data')+'. Refreshes with the app’s Academy data.';
    search();
  }
  function open(round,id){offers();if(Number.isInteger(round)&&state.augmentOffers.round!==round){state.augmentOffers={round,ids:['','',''],seen:[]};save();}activeSlot=Math.max(0,offers().ids.findIndex(id=>!id));query='';variants=null;input.value='';contextKey='';modal.showModal();if(id)add(id);draw();input.focus();}
  function pick(result){
    if(result.choices?.length>1){
      variants=result.choices;
      searchIndex=0;
      search();
      input.focus();
    }else add(result.apiName);
  }
  function add(id){
    const o=offers(),a=CompFinder.augment(id);if(!a||o.ids.includes(id)||AugmentAdvisor.held(state).includes(id))return;
    const slot=activeSlot;query='';variants=null;input.value='';searchIndex=0;
    mutate(()=>{offers().ids[slot]=id;},'Offer '+(slot+1)+' entered.');
    const next=offers().ids.findIndex((id,n)=>n>slot&&!id);activeSlot=next>=0?next:Math.max(0,offers().ids.findIndex(id=>!id));draw();input.focus();
  }
  function enterAt(round,id){
    const a=CompFinder.augment(id);
    if(!a||!AugmentAdvisor.eligible(a,round))return;
    if(modal.open){
      query='';variants=null;input.value='';activeSlot=1;
      mutate(()=>{state.augmentOffers={round,ids:[id,'',''],seen:[]};});
      input.focus();
    }else open(round,id);
  }
  button.addEventListener('click',()=>open());
  input.addEventListener('input',e=>{query=e.target.value;variants=null;searchIndex=0;search();});
  input.addEventListener('keydown',e=>{if(e.key==='Enter'&&searchRows[searchIndex]){e.preventDefault();pick(searchRows[searchIndex]);}else if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();searchIndex+=e.key==='ArrowDown'?1:-1;search();}else if(e.key==='Escape'&&query){e.preventDefault();e.stopPropagation();if(variants){variants=null;}else{query='';input.value='';}searchIndex=0;search();}});
  document.addEventListener('click',e=>{
    let b=e.target.closest('[data-offer-result]');if(b)pick(searchRows[Number(b.dataset.offerResult)]);
    b=e.target.closest('[data-edit-augment]');if(b)open(Number(b.dataset.editAugment));
    b=e.target.closest('[data-augment-round]');if(b){const round=Number(b.dataset.augmentRound);if(round===offers().round)return;query='';variants=null;input.value='';activeSlot=0;mutate(()=>state.augmentOffers={round,ids:['','',''],seen:[]},'Augment round changed.');input.focus();}
    b=e.target.closest('[data-offer-edit]');if(b){activeSlot=Number(b.dataset.offerEdit);query='';variants=null;input.value='';draw();input.focus();}
    b=e.target.closest('[data-offer-move]');if(b)enterAt(Number(b.dataset.offerMove),b.dataset.augmentId);
    b=e.target.closest('[data-offer-replace]');if(b){activeSlot=Number(b.dataset.offerReplace);query='';variants=null;input.value='';mutate(()=>{const o=offers(),id=o.ids[activeSlot];if(id&&!o.seen.includes(id))o.seen.push(id);o.ids[activeSlot]='';},'Enter the new offer after rerolling in game.');input.focus();}
    b=e.target.closest('[data-augment-take]');if(b){let recorded=false;mutate(()=>{recorded=AugmentAdvisor.record(state,Number(b.dataset.augmentTake));},'Augment recorded. Enter any item rewards when received.');if(recorded)modal.close();}
  });
  const previous=render;render=function(){previous();contextKey='';draw();};
  document.addEventListener('carousel-new-game',()=>{modal.close();query='';variants=null;input.value='';contextKey='';drawSelected();});
  document.addEventListener('carousel-meta-updated',()=>{contextKey='';draw();});
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Augment choices:</b> type a few letters and Enter for each of the three offers. Entry advances automatically. The round defaults to your next unrecorded augment; change it if needed. Took this records the selected augment, keeps your inventory untouched and updates comp fit. Enter reroll replaces only that offer after you reroll in game. Reroll guidance is conditional; the app does not know the replacement pool or rerolls left.</li>');
  drawSelected();return {open,refresh:draw};
})();

/* Anvil entry is offer selection only. Inventory changes only on Took this.
   Numeric shortcuts are scoped to the topmost component-anvil dialog. */
const AnvilUI=(()=>{
  const types=[['components','Components'],['ornns','Artifacts'],['craftables','Completed'],['radiants','Radiant'],['emblems','Emblems']];
  let type='ornns',mode='browse',query='',rows=[],matches=[],searchIndex=0,offers={};
  const modal=document.createElement('dialog');modal.id='anvil-dialog';modal.setAttribute('aria-labelledby','anvil-dialog-title');
  modal.innerHTML='<div class="modal-heading"><h2 id="anvil-dialog-title">Anvil choices</h2><button data-close="anvil-dialog" aria-label="Close anvil choices">×</button></div><div id="anvil-tabs" class="decision-tabs" role="group" aria-label="Anvil item category"></div><div class="anvil-mode" role="group" aria-label="Browse or compare anvil offers"><button data-anvil-mode="browse">Full priority list</button><button data-anvil-mode="compare">My offers</button></div><p id="anvil-instructions" class="decision-note"></p><div id="anvil-component-keys" class="anvil-component-keys" hidden></div><div class="anvil-search-wrap"><label for="anvil-search" class="visuallyhidden">Find an offered item</label><input id="anvil-search" class="search" type="search" autocomplete="off" placeholder="Find an offered item…"><div id="anvil-search-matches" hidden></div></div><div id="anvil-offer-chips" class="anvil-offer-chips"></div><div id="anvil-verdict" role="status" aria-live="polite"></div><div id="anvil-results" class="decision-list"></div>';
  document.body.append(modal);
  const input=document.getElementById('anvil-search'),searchList=document.getElementById('anvil-search-matches');
  const picked=()=>offers[type]||[];
  function setQuery(q=''){query=q;input.value=q;searchIndex=0;}
  function matchesQuery(r,q){return Academy.normalizeName(r.item.name).includes(q)||Academy.normalizeName(shortNames[r.item.id]||'').includes(q);}
  function addOffer(id){
    if(!rows.some(r=>r.item.id===id)||picked().includes(id))return;
    offers[type]=[...picked(),id];mode='compare';setQuery();draw();input.focus();
  }
  function removeOffer(id){offers[type]=picked().filter(x=>x!==id);draw();}
  function drawSearch(){
    const q=Academy.normalizeName(query),available=rows.filter(r=>!picked().includes(r.item.id)&&matchesQuery(r,q));
    matches=q?available.sort((a,b)=>Number(!Academy.normalizeName(a.item.name).startsWith(q))-Number(!Academy.normalizeName(b.item.name).startsWith(q))).slice(0,7):[];
    searchIndex=Math.max(0,Math.min(searchIndex,matches.length-1));
    searchList.hidden=mode!=='compare'||!q;
    searchList.innerHTML=matches.map((r,n)=>`<button class="${n===searchIndex?'search-active':''}" data-anvil-offer-add="${esc(r.item.id)}">${icon(r.item.id)}<span>${esc(r.item.name)}</span><small>Add offer ↵</small></button>`).join('')||'<p>No new match in this category.</p>';
  }
  function draw(recalculate=false){
    if(recalculate)rows=DecisionPlanner.anvil(state,type);
    // A refresh can remove items from a set; never record a stale offer.
    offers[type]=picked().filter(id=>rows.some(r=>r.item.id===id));
    document.getElementById('anvil-tabs').innerHTML=types.map(([id,name])=>`<button data-anvil-type="${id}" aria-pressed="${type===id}">${name}</button>`).join('');
    for(const b of modal.querySelectorAll('[data-anvil-mode]'))b.setAttribute('aria-pressed',String(mode===b.dataset.anvilMode));
    input.placeholder=mode==='compare'?'Type an offer, Enter → add the next…':'Find an offered item… Enter adds to My offers';
    document.getElementById('anvil-instructions').textContent=mode==='compare'?'Enter the options shown in game. Use a take button to add it to inventory.':'Pick the highest-ranked item you see in game, or enter offers to compare.';
    const keys=document.getElementById('anvil-component-keys');keys.hidden=type!=='components';
    keys.innerHTML=type==='components'?'<small>1–8 add offers · Shift + number removes · no inventory changes</small><div>'+componentOrder.slice(0,8).map((id,n)=>`<button data-component-offer="${id}" aria-pressed="${picked().includes(id)}" aria-label="${n+1}: ${esc(byId[id].name)} ${picked().includes(id)?'offered, click to remove':'add offer'}"><kbd>${n+1}</kbd>${icon(id)}<span>${esc(shortNames[id])}</span></button>`).join('')+'</div>':'';
    document.getElementById('anvil-offer-chips').innerHTML=mode==='compare'?picked().map(id=>`<button data-anvil-offer-remove="${esc(id)}" title="Remove ${esc(byId[id].name)} from offers" aria-label="Remove offered ${esc(byId[id].name)}">${icon(id)}<span>${esc(byId[id].name)}</span><b>×</b></button>`).join('')+(picked().length?'<button id="anvil-clear-offers" class="quiet">Clear offers</button>':''):'';
    const q=Academy.normalizeName(query),visible=mode==='compare'?rows.filter(r=>picked().includes(r.item.id)):rows.filter(r=>matchesQuery(r,q));
    const ranked=[...visible]; // model order (including pins) is authoritative
    const best=ranked[0],second=ranked[1];
    const supported=best&&(best.component?best.score>0||state.pins.includes(best.item.id):best.score>0);
    const tied=second&&best.score===second.score&&(!best.component||(!!best.count===!!second.count&&(!best.count||best.carrierRank===second.carrierRank)&&state.pins.includes(best.item.id)===state.pins.includes(second.item.id)));
    let verdict='';
    if(mode==='compare')verdict=!ranked.length?'Add your offers to compare.':ranked.length===1?'1 offer entered — add the others to compare.':!supported?'No supported preference among these offers.':tied?'Top options are similarly supported.':'';
    document.getElementById('anvil-verdict').textContent=verdict;
    document.getElementById('anvil-verdict').hidden=!verdict;
    document.getElementById('anvil-results').innerHTML=ranked.map((r,n)=>{
      const recommended=mode==='compare'&&ranked.length>1&&n===0&&supported&&!tied;
      const count=r.component?(r.count?`<b class="component-shortage">×${r.count} needed</b>`:'<small>No queued need</small>'):'';
      const tag=r.component&&state.pins.includes(r.item.id)?'<span class="anvil-recommended">Pinned priority</span>':'';
      return `<article class="decision-row anvil-row ${r.score>0?'supported':''} ${recommended?'recommended-offer':''}">${recommended?'<span class="anvil-pick-check" role="img" aria-label="Recommended choice"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg></span>':`<span class="anvil-rank">${n+1}</span>`}<div class="decision-primary">${icon(r.item.id)}<div><strong>${esc(r.item.name)}</strong>${count}<small>${esc(r.reason)}</small>${tag}</div></div><div class="anvil-fit">${r.champion?IconUI.championLabel(r.champion):''}${!state.activeComp&&r.guide?'<small>'+esc(r.guide.title)+'</small>':''}</div>${mode==='browse'?`<button class="anvil-compare-add" data-anvil-offer-add="${esc(r.item.id)}" aria-label="Add ${esc(r.item.name)} to offers">+ Offer</button>`:''}<button data-take-anvil="${esc(r.item.id)}" ${r.component&&(state.owned[r.item.id]||0)>=99?'disabled':''} aria-label="${recommended?'Recommended: take':'Record'} ${esc(r.item.name)} from anvil">${recommended?'Take this':'Took this'}</button></article>`;
    }).join('')||(mode==='compare'?'':'<p class="decision-note">No matching items.</p>');
    drawSearch();
  }
  function open(){setQuery();draw(true);modal.showModal();if(type!=='components')input.focus();}
  document.getElementById('anvil-open').addEventListener('click',open);
  input.addEventListener('input',e=>{query=e.target.value;searchIndex=0;draw();});
  input.addEventListener('keydown',e=>{
    if(e.key==='Enter'&&matches[searchIndex]){e.preventDefault();addOffer(matches[searchIndex].item.id);}
    else if(mode==='compare'&&(e.key==='ArrowDown'||e.key==='ArrowUp')){e.preventDefault();searchIndex+=e.key==='ArrowDown'?1:-1;drawSearch();}
    else if(e.key==='Escape'&&query){e.preventDefault();e.stopPropagation();setQuery();draw();}
  });
  modal.addEventListener('click',e=>{
    let b=e.target.closest('[data-anvil-type]');if(b){type=b.dataset.anvilType;setQuery();draw(true);}
    b=e.target.closest('[data-anvil-mode]');if(b){mode=b.dataset.anvilMode;setQuery();draw();if(type!=='components')input.focus();}
    b=e.target.closest('[data-anvil-offer-add]');if(b)addOffer(b.dataset.anvilOfferAdd);
    b=e.target.closest('[data-anvil-offer-remove]');if(b)removeOffer(b.dataset.anvilOfferRemove);
    b=e.target.closest('#anvil-clear-offers');if(b){offers[type]=[];draw();}
    b=e.target.closest('[data-component-offer]');if(b){const id=b.dataset.componentOffer;if(picked().includes(id))removeOffer(id);else addOffer(id);}
    b=e.target.closest('[data-take-anvil]');if(b&&!b.disabled){const row=rows.find(r=>r.item.id===b.dataset.takeAnvil);if(!row)return;
      const component=!!row.component;mutate(()=>DecisionPlanner.receiveAnvil(state,row),component?row.item.name+' received from anvil.':row.item.name+' received; loose components kept.');
      offers={};mode='browse';setQuery();modal.close();
    }
  });
  document.addEventListener('keydown',e=>{
    if(!modal.open||type!=='components'||e.defaultPrevented||e.repeat||e.isComposing||e.ctrlKey||e.metaKey||e.altKey)return;
    const dialogs=[...document.querySelectorAll('dialog[open]')];if(dialogs[dialogs.length-1]!==modal)return;
    const match=/^(?:Digit|Numpad)([1-8])$/.exec(e.code||'');if(!match)return;
    if(document.activeElement===input&&query.trim())return;
    e.preventDefault();const id=componentOrder[Number(match[1])-1];if(e.shiftKey)removeOffer(id);else addOffer(id);
  });
  const previous=render;render=function(){previous();if(modal.open)draw(true);};
  document.addEventListener('carousel-meta-updated',()=>{if(modal.open)draw(true);});
  document.addEventListener('carousel-new-game',()=>{modal.close();offers={};mode='browse';setQuery();});
  document.querySelector('#help ol').insertAdjacentHTML('beforeend','<li><b>Anvil offers:</b> keep the full priority list, or switch to My offers. Type a few letters and Enter for each option; the chosen offers are ranked automatically. Component anvils also use the displayed 1–8 keys (Shift removes an offer). These keys only enter offers inside that dialog. Took this adds exactly one selected item; component anvils are recorded as Other, not PvE. Closing and reopening keeps unfinished offers; taking an item clears them.</li><li><b>Carousel counts:</b> ×N is the number still missing from your current queue after using your loose bench components. Planned needs rank before alternatives. Pivot item means a component supports a suggested alternative build; Not needed means no current queue shortage or supported pivot. Pins move components within these priority groups. The single item icon shows the highest-priority planned target, or the top compatible pivot when there is no planned need. Completed copies and loose components are already accounted for.</li>');
  return {open,refresh:()=>draw(true)};
})();

(() => {
  const priorities = {
    fast9: ['Econ › Item › Combat', 'Item › Combat › Econ', 'Combat › Item › Econ'],
    reroll: ['Item › Combat › Econ', 'Combat › Item › Econ', 'Combat › Item › Econ'],
    flex: ['Item › Combat › Econ', 'Item › Combat › Econ', 'Item › Combat › Econ']
  };
  const panel = document.createElement('section');
  panel.className = 'opener-banner';
  panel.setAttribute('aria-label', OpenerGuidance.label);
  panel.innerHTML = `<h2><a href="${OpenerGuidance.source}" target="_blank" rel="noopener">${OpenerGuidance.label}</a></h2><ul></ul>`;
  const rules = panel.querySelector('ul');
  const priority = document.createElement('p');
  priority.id = 'augment-priority';
  priority.className = 'augment-priority';
  const workspace = document.querySelector('.workspace');
  const shopping = document.querySelector('.shopping');
  document.getElementById('next-build').after(panel, priority);

  function draw() {
    const openers = OpenerGuidance.forPlan(state);
    panel.hidden = !openers.length;
    rules.innerHTML = openers.map(text => `<li>${esc(text)} <small>Patch ${OpenerGuidance.patch}</small></li>`).join('');
    priority.hidden = !state.activeComp;
    if (state.activeComp) {
      // Reviewing the chooser does not advance the next unrecorded round.
      const next = AugmentAdvisor.slots(state).findIndex(id => !id);
      const round = next === -1 ? AugmentAdvisor.stages.length - 1 : next;
      const guide = Academy.currentGuide(state) || Academy.guide(state);
      const style = guide?.style || guide?.title || '';
      const archetype = /reroll/i.test(style) ? 'reroll' : /fast\s*9\b/i.test(style) ? 'fast9' : 'flex';
      priority.textContent = AugmentAdvisor.stages[round] + ': ' + priorities[archetype][round];
      if (shopping.nextElementSibling !== priority) priority.before(shopping);
    } else if (shopping.previousElementSibling !== workspace) {
      workspace.after(shopping);
    }
  }

  const previous = render;
  render = function () { previous(); draw(); };
  render();
})();

(() => {
  const openButton = document.createElement('button');
  openButton.id = 'emblem-explore';
  openButton.className = 'quiet';
  openButton.textContent = 'Explore emblems';
  openButton.setAttribute('aria-haspopup', 'dialog');
  document.getElementById('explore-mode').after(openButton);

  const dialog = document.createElement('dialog');
  dialog.id = 'emblem-explorer';
  dialog.setAttribute('aria-labelledby', 'emblem-explorer-title');
  dialog.innerHTML = `<div class="modal-heading">
    <h2 id="emblem-explorer-title">Explore emblems</h2>
    <button data-close="emblem-explorer" aria-label="Close emblem explorer">×</button>
  </div><button id="emblem-back" class="quiet" hidden>All emblems</button>
  <div id="emblem-catalog"></div><div id="emblem-results" hidden></div>`;
  document.body.append(dialog);
  const title = dialog.querySelector('h2'), back = dialog.querySelector('#emblem-back');
  const catalog = dialog.querySelector('#emblem-catalog'), results = dialog.querySelector('#emblem-results');
  const cache = new Map();
  let selection, request, revision = Academy.revision;

  function drawCatalog(focus) {
    const owned = new Set(state.queue.filter(item=>item.done).map(item=>item.item));
    const items = EmblemExplorer.catalog().map(item=>({
      ...item, id:Academy.itemMap.get(item.apiName),
      owned:[...item.apiNames].some(apiName=>owned.has(Academy.itemMap.get(apiName)))
    }));
    items.sort((a,b)=>Number(b.owned)-Number(a.owned));
    catalog.innerHTML = items.map(item=>`<button class="emblem-pick" data-explore-emblem="${esc(item.apiName)}">
      ${icon(item.id)}<span>${esc(item.name)}</span>${item.owned?'<small>Owned</small>':''}
    </button>`).join('');
    const target = items.find(item=>item.apiNames.has(focus));
    if (target) catalog.querySelector(`[data-explore-emblem="${CSS.escape(target.apiName)}"]`)?.focus();
  }

  function browse(focus) {
    request?.abort();
    selection = null;
    title.textContent = 'Explore emblems';
    back.hidden = results.hidden = true;
    catalog.hidden = false;
    drawCatalog(focus);
    dialog.scrollTop = 0;
  }

  async function showMeta(emblem, target) {
    if (!Academy.live) return;
    const {patch} = Academy.snapshot;
    const current = new AbortController();
    request = current;
    target.textContent = 'Checking MetaTFT holder stats…';
    try {
      let data = cache.get(emblem);
      if (!data || Date.now()-data.fetchedAt>=MetaBuilds.freshness) {
        const signal = AbortSignal.any([current.signal, AbortSignal.timeout(15000)]);
        data = await fetchMetaEmblem(emblem, patch, {fetchJSON:fetch, signal});
        if (current.signal.aborted) return;
        cache.set(emblem, data);
      }
      const holders = EmblemExplorer.metaHolders(emblem, data);
      const checked = new Date(data.fetchedAt).toLocaleString();
      target.innerHTML = `<p class="emblem-source">Patch ${esc(data.patch)} · ranked, last 3 days · checked ${esc(checked)}</p>` + (holders.length
        ? `<p class="emblem-source">${holders.length} ${holders.length===1?'holder':'holders'} with ${EmblemExplorer.minimumSamples}+ samples, ranked by average place.</p>
        <ol class="emblem-list">${holders.map(holder=>`<li class="emblem-holder">
          <div><strong>${esc(holder.name)}</strong><span>${holder.avg.toFixed(2)} avg · ${holder.samples.toLocaleString()} samples</span></div>
          ${holder.comps.length?`<details><summary>Academy comps featuring ${esc(holder.name)} (${holder.comps.length})</summary>
          <ul>${holder.comps.map(guide=>`<li>${esc(guide.title)} ${academyTierBadges(guide)}</li>`).join('')}</ul></details>`:'<p class="emblem-source">No current Academy comp features this holder.</p>'}
        </li>`).join('')}</ol>`
        : '<p class="emblem-source">Too few MetaTFT samples to rank holders for this emblem.</p>');
    } catch {
      if (!current.signal.aborted) target.textContent = 'MetaTFT holder stats are unavailable for this patch.';
    }
  }

  function explore(emblem, moveFocus = true) {
    request?.abort();
    const id = Academy.itemMap.get(emblem), item = Academy.itemInfo(id);
    if (item?.type!=='emblems') {
      browse();
      return;
    }
    selection = emblem;
    catalog.hidden = true;
    back.hidden = results.hidden = false;
    title.innerHTML = `${icon(id)} ${esc(item.name)}`;
    const routes = EmblemExplorer.academyRoutes(emblem);
    const labels = {final:'Final board', alternate:'Alternate build', flex:'Flex option'};
    results.innerHTML = `<section aria-labelledby="emblem-academy-title">
      <h3 id="emblem-academy-title">TFT Academy comps</h3>
      ${!Academy.isCurrent() ? '<p class="emblem-source">Current Academy routes need a successful live refresh.</p>' :
        `<p class="emblem-source">Live · Patch ${esc(Academy.snapshot.patch)} · ranked by tier</p>
        ${routes.length?`<ol class="emblem-list">${routes.map(({guide,holders})=>`<li class="emblem-route">
          <div><strong>${esc(guide.title)}</strong>${academyTierBadges(guide)}</div>
          <p>${holders.map(holder=>`${esc(holder.name)} · ${labels[holder.use]}`).join(' / ')}</p>
        </li>`).join('')}</ol>`:'<p class="emblem-source">No current Academy guide lists a holder for this emblem.</p>'}`}
    </section>${Academy.live?'<section aria-labelledby="emblem-meta-title"><h3 id="emblem-meta-title">MetaTFT best holders</h3><div id="emblem-meta-results" aria-live="polite"></div></section>':''}`;
    if (moveFocus) {
      back.focus();
      dialog.scrollTop = 0;
    }
    const meta = results.querySelector('#emblem-meta-results');
    if (meta) showMeta(emblem, meta);
  }

  openButton.addEventListener('click',()=>{browse(); dialog.showModal();});
  back.addEventListener('click',()=>browse(selection));
  dialog.addEventListener('close',()=>{if (!dialog.open) request?.abort();});
  document.addEventListener('click',event=>{
    const button = event.target.closest('[data-explore-emblem]');
    if (!button) return;
    if (!dialog.open) dialog.showModal();
    explore(button.dataset.exploreEmblem);
  });

  const oldRender = render;
  let live = Academy.live;
  render = function() {
    oldRender();
    if (revision===Academy.revision && live===Academy.live) return;
    revision = Academy.revision;
    live = Academy.live;
    cache.clear();
    if (dialog.open) {
      if (selection) explore(selection, false);
      else drawCatalog();
    }
  };
})();

/* One header, compact controls, and pointer/keyboard sorting without inventory edits. */
(()=>{
  const top=document.querySelector('.topright'),actions=document.querySelector('.actions');
  const help=top.querySelector('[data-action="help"]'),settings=document.getElementById('settings-open');
  const menu=document.createElement('details');menu.id='utility-menu';menu.className='utility-menu';
  menu.innerHTML='<summary aria-label="More options" title="More options">⋯</summary><div class="utility-options"></div>';
  const options=menu.querySelector('.utility-options');
  const newGame=actions.querySelector('[data-action="reset"]');
  const shortcut=(name, run)=>{
    const button=document.createElement('button');
    button.type='button';
    button.textContent=name;
    button.addEventListener('click',()=>{
      menu.open=false;
      run();
    });
    return button;
  };
  const markMade=shortcut('Mark made',()=>document.querySelector('#queue button[data-action="make"]')?.click());
  const runChecks=shortcut('Run checks',()=>document.getElementById('refresh-live-data').click());
  const resetDialog=document.createElement('dialog');
  resetDialog.id='reset-carousel-data';
  resetDialog.setAttribute('aria-labelledby','reset-carousel-title');
  resetDialog.innerHTML='<h2 id="reset-carousel-title">Reset all saved data?</h2><p>This clears your Carousel tracker, settings and cached data in this browser.</p><form method="dialog" class="dialogactions"><button value="cancel" autofocus>Cancel</button><button value="reset">Reset saved data</button></form>';
  document.body.append(resetDialog);
  resetDialog.addEventListener('close',()=>{
    if(resetDialog.returnValue!=='reset')return;
    try {
      for(const key of [KEY, Academy.cacheKey, 'carousel-offline-preferences-v1', 'carousel-metatft-v2']) {
        localStorage.removeItem(key);
      }
    } catch {
      toast('Saved data could not be cleared in this browser.');
      return;
    }
    location.reload();
  });
  options.append(
    markMade,
    shortcut('Save a backup',()=>document.getElementById('export-backup').click()),
    shortcut('Restore a backup',()=>document.getElementById('import-open').click()),
    shortcut('Paste a comp',()=>AcademyUI.openImport()),
    newGame,
    shortcut('Reset all saved data',()=>{
      resetDialog.returnValue='';
      resetDialog.showModal();
    }),
    runChecks,
    shortcut('Diagnostics',()=>location.assign('/status')),
    help,
    settings
  );
  actions.append(menu);
  top.append(actions);
  document.querySelector('.pagehead').remove();
  menu.querySelector('summary').addEventListener('click',()=>{
    markMade.disabled=!document.querySelector('#queue button[data-action="make"]');
    runChecks.disabled=AcademyUI.isChecking();
  });
  menu.addEventListener('click',e=>{if(e.target.closest('button'))menu.open=false;});
  document.addEventListener('click',e=>{if(!menu.contains(e.target))menu.removeAttribute('open');});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.open){menu.removeAttribute('open');menu.querySelector('summary').focus();}});
  document.getElementById('academy-tierlist').addEventListener('click',e=>{e.preventDefault();MetaReference.openPage('https://tftacademy.com/tierlist/comps','TFT Academy tierlist');});
  const reset=document.createElement('button');reset.id='reset-queue-order';reset.className='quiet';reset.textContent='Reset order';reset.title='Restore recommended order; keep current targets and inventory';
  document.querySelector('.queuehead').insertBefore(reset,document.getElementById('receive-open'));
  const queue=document.getElementById('queue');
  queue.insertAdjacentHTML('beforebegin','<span id="queue-drag-help" class="visuallyhidden">Drag to reorder. Keyboard: Space to pick up, arrows to move, Enter to drop, Escape to cancel.</span><span id="queue-sort-status" class="visuallyhidden" role="status" aria-live="polite"></span>');
  const announce=text=>document.getElementById('queue-sort-status').textContent=text;
  let drag=null,frame=0;
  const cards=()=>[...queue.querySelectorAll('.qcard')];
  const cardFor=uid=>cards().find(c=>c.dataset.queueUid===uid);
  function stop(){
    if(frame&&typeof cancelAnimationFrame==='function')cancelAnimationFrame(frame);frame=0;
    if(drag){drag.card.classList.remove('queue-dragging');drag.card.querySelector('.queue-grip')?.setAttribute('aria-pressed','false');try{drag.handle?.releasePointerCapture(drag.pointer);}catch(e){}}
    drag=null;queue.classList.remove('is-sorting');
  }
  function begin(card,fields={}){
    if(drag||document.querySelector('dialog[open]'))return;
    drag={card,uid:card.dataset.queueUid,active:false,...fields};
  }
  function activate(){if(!drag||drag.active)return;drag.active=true;queue.classList.add('is-sorting');drag.card.classList.add('queue-dragging');drag.card.querySelector('.queue-grip').setAttribute('aria-pressed','true');announce('Moving '+byId[state.queue.find(q=>q.uid===drag.uid).item].name);}
  function preview(y){
    if(!drag?.active)return;
    const other=cards().filter(c=>c!==drag.card),before=other.find(c=>{const r=c.getBoundingClientRect();return y<r.top+r.height/2;});
    if(drag.card.nextElementSibling!==before&&(before||queue.lastElementChild!==drag.card))queue.insertBefore(drag.card,before||null);
  }
  function scrollTick(){
    if(!drag?.active||drag.keyboard){frame=0;return;}
    const height=window.innerHeight||document.documentElement.clientHeight,edge=65,y=drag.y;
    const amount=y<edge?-Math.ceil((edge-y)/5):y>height-edge?Math.ceil((y-height+edge)/5):0;
    if(amount&&typeof window.scrollBy==='function'){window.scrollBy(0,Math.max(-20,Math.min(20,amount)));preview(y);}
    if(typeof requestAnimationFrame==='function')frame=requestAnimationFrame(scrollTick);
  }
  function finish(commit){
    if(!drag)return;const {uid,active}=drag,ids=cards().map(c=>c.dataset.queueUid);stop();
    const current=QueueOrder.pending(state).map(q=>q.uid);
    if(commit&&active&&ids.length===current.length&&ids.some((id,n)=>id!==current[n]))mutate(()=>QueueOrder.apply(state,ids),'Queue reordered.');else render();
    cardFor(uid)?.querySelector('.queue-grip')?.focus({preventScroll:true});announce(commit&&active?'Queue order saved.':'Reorder cancelled.');
  }
  reset.addEventListener('click',()=>mutate(()=>QueueOrder.reset(state),'Recommended order restored.'));
  queue.addEventListener('pointerdown',e=>{
    if(e.button!==0||e.isPrimary===false)return;
    const card=e.target.closest('.qcard'),handle=e.target.closest('.queue-grip');
    if(!card||(!handle&&(e.pointerType!=='mouse'||!e.target.closest('.qtop')||e.target.closest('button,a,input'))))return;
    begin(card,{pointer:e.pointerId,handle:handle||card,startX:e.clientX,startY:e.clientY,y:e.clientY});
    if(!drag)return;e.preventDefault();(handle||card).focus?.({preventScroll:true});try{(handle||card).setPointerCapture(e.pointerId);}catch(error){}
  });
  document.addEventListener('pointermove',e=>{
    if(!drag||drag.keyboard||drag.pointer!==e.pointerId)return;
    if(!drag.active&&Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<6)return;
    e.preventDefault();activate();drag.y=e.clientY;preview(e.clientY);if(!frame&&typeof requestAnimationFrame==='function')frame=requestAnimationFrame(scrollTick);
  },{passive:false});
  document.addEventListener('pointerup',e=>{if(drag&&!drag.keyboard&&drag.pointer===e.pointerId){e.preventDefault();finish(true);}});
  document.addEventListener('pointercancel',e=>{if(drag&&drag.pointer===e.pointerId)finish(false);});
  queue.addEventListener('dragstart',e=>e.preventDefault());
  queue.addEventListener('keydown',e=>{
    const handle=e.target.closest('.queue-grip');if(!handle)return;
    if(!drag&&(e.key===' '||e.key==='Enter')){e.preventDefault();begin(handle.closest('.qcard'),{keyboard:true});activate();return;}
    if(!drag?.keyboard)return;
    if(e.key==='Escape'){e.preventDefault();finish(false);return;}
    if(e.key===' '||e.key==='Enter'){e.preventDefault();finish(true);return;}
    if(['ArrowUp','ArrowDown','Home','End'].includes(e.key)){
      e.preventDefault();const list=cards(),at=list.indexOf(drag.card),to=e.key==='Home'?0:e.key==='End'?list.length-1:Math.max(0,Math.min(list.length-1,at+(e.key==='ArrowUp'?-1:1)));
      if(to!==at){const other=list.filter(c=>c!==drag.card);queue.insertBefore(drag.card,other[to]||null);drag.card.querySelector('.queue-grip').focus({preventScroll:true});drag.card.scrollIntoView?.({block:'nearest'});announce('Position '+(to+1)+' of '+list.length);}
    }
  });
  document.addEventListener('keydown',e=>{if(drag&&e.key==='Escape'){e.preventDefault();finish(false);}});
  const previous=render;render=function(){if(drag)stop();previous();const pending=QueueOrder.pending(state),recommended=QueueOrder.recommended(state);reset.disabled=pending.every((q,n)=>q.uid===recommended[n]?.uid);};
  render();
})();

  live.attach({
    Academy, DATA, byId, CompFinder, DecisionPlanner, AugmentAdvisor, Tracker, LootTracker, componentOrder,
    getState: () => state, setState: value => { state = value; },
    render: () => render(), getRender: () => render, setRender: method => { render = method; },
    save: () => save(), getMutate: () => mutate, setMutate: method => { mutate = method; },
    getHistory: () => history, esc,
  });
})().catch(error => console.error("Carousel could not start", error));
