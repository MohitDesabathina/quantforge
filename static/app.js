'use strict';
const h=React.createElement,{useState:S,useEffect:E,useMemo:Memo}=React;
const pct=n=>n==null?'N/A':(n*100).toFixed(2)+'%';
const fmt=n=>n==null?'N/A':n.toFixed(2);
const usd=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'});
const money=n=>n==null?'N/A':usd.format(n);
const info=r=>r.config.market+' · Seed '+r.config.seed+' · '+r.config.bars+' bars';
const settings=r=>r.config.fee+' + '+r.config.slip+' bps · '+r.id.slice(0,8);
const option=(key,label)=>h('option',{key,value:key},label);
const p=(...body)=>h('p',null,...body);
const title=text=>h('h2',null,text);
const row=(...content)=>h('div',{className:'row'},...content);
const btn=(id,label,onClick,extra={})=>h('button',{id,type:'button',onClick,...extra},label);
const compact=n=>n.toLocaleString('en-US',{maximumFractionDigits:0});
async function request(path,body){
  const result=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Lab':'local'},body:JSON.stringify(body)}:{});
  if(!result.ok)throw Error(result.status===409?'Use the same market, seed, bar count and version.':
    'Request failed ('+result.status+'). Check settings and local storage.');
  return result.json();
}
function csv(name,rows){
  const encode=x=>'"'+String(x??'').replaceAll('"','""')+'"';
  const blob=new Blob([rows.map(r=>r.map(encode).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');
  a.href=url;
  a.download=name+'.csv';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
function table(name,headers,rows){
  return h('div',{className:'scroll',role:'region','aria-label':name,tabIndex:0},
    h('table',null,h('thead',null,h('tr',null,...headers.map(c=>h('th',{key:c,scope:'col'},c)))),
    h('tbody',null,...rows.map((r,i)=>h('tr',{key:i},...r.map((v,k)=>h('td',{key:k},v)))))));
}
function pairs(data,cls='metrics'){
  return h('dl',{className:cls},...data.map(([k,v])=>h('div',{key:k},h('dt',null,k),h('dd',null,v))));
}
function drawdown(values){
  let peak=values[0];
  return values.map(v=>{peak=Math.max(peak,v);return v/peak-1});
}
function Chart({r,candidate,index,jump,fold}){
  const [width,setWidth]=S(700);
  const frame=React.useRef(null);
  E(()=>{
    const observer=new ResizeObserver(([item])=>setWidth(Math.max(225,Math.floor(item.contentRect.width))));
    observer.observe(frame.current);
    return ()=>observer.disconnect();
  },[]);
  const start=r.folds[0].testStart;
  const end=r.curve.length-1;
  const sets=Memo(()=>[r,candidate].filter(Boolean).map(run=>({run,dd:drawdown(run.curve)})),[r,candidate]);
  const left=69,right=width-9;
  const x=i=>left+i*(right-left)/end;
  const graph=Memo(()=>{
    const values=sets.flatMap(s=>s.run.curve);
    const top=Math.max(...values),bottom=Math.min(...values),dip=Math.min(...sets.flatMap(s=>s.dd));
    const y=v=>20+(top-v)*153/(top-bottom||1);
    const d=v=>220+v*67/(dip||-1);
    function line(items,fn,key){
      return h('polyline',{key,points:items.map((v,i)=>x(i).toFixed(2)+','+fn(v).toFixed(2)).join(' '),className:key,fill:'none'});
    }
    const ticks=[[20,'$'+compact(top)],[173,'$'+compact(bottom)],[220,'0%'],[287,pct(dip)]];
    return {y,d,paths:h('g',null,
      ...ticks.map(([cy,v])=>h('g',{key:cy},h('line',{x1:left,y1:cy,x2:right,y2:cy}),h('text',{x:left-8,y:cy+4,textAnchor:'end'},v))),
      h('text',{x:left,y:207},'Drawdown'),
      h('text',{x:left,y:310},'Start'),h('text',{x:right,y:310,textAnchor:'end'},'Bar '+(start+end-1)),
      ...sets.map(({run,dd},k)=>h('g',{key:run.id},line(run.curve,y,k?'other':'base'),line(dd,d,k?'other':'loss'))))};
  },[sets,width]);
  const label=index?'Bar '+(start+index-1):'Initial capital';
  function locate(event){
    const rect=event.currentTarget.getBoundingClientRect();
    const n=((event.clientX-rect.left)*width/rect.width-left)/(right-left);
    jump(Math.max(0,Math.min(end,Math.round(n*end))));
  }
  const snapshot=sets.map(({run,dd},k)=>(k?'Comparison ':'Base ')+money(run.curve[index])+' · '+pct(dd[index]));
  function download(){
    const headers=['bar',...sets.flatMap(({run})=>[run.id+'_equity_usd',run.id+'_drawdown_fraction'])];
    csv('equity-'+r.id.slice(0,8),[headers,...r.curve.map((v,i)=>[i?start+i-1:'start',...sets.flatMap(({run,dd})=>[run.curve[i],dd[i]])])]);
  }
  return h('section',null,row(title('Out-of-sample equity'),btn('export','Export curve CSV',download)),
    p(info(r)+' · '+settings(r)+' · v'+r.version),
    h('div',{ref:frame},
      h('svg',{id:'equity',role:'img','aria-label':'Equity and drawdown. From '+money(r.curve[0])+' to '+money(r.curve.at(-1))+'. Use the slider below to inspect individual bars.',
        viewBox:'0 0 '+width+' 320',onPointerDown:locate,onPointerMove:e=>{if(e.buttons===1)locate(e)}},
        h('rect',{x:x(fold.testStart-start),width:x(fold.testEnd-start+1)-x(fold.testStart-start),y:13,height:275}),
        graph.paths,h('line',{x1:x(index),x2:x(index),y1:12,y2:289,className:'cursor'}),
        ...sets.flatMap(({run,dd},k)=>[graph.y(run.curve[index]),graph.d(dd[index])].map((cy,i)=>h('circle',{key:k+'-'+i,cx:x(index),cy,r:4,className:k?'other':i?'loss':'base'}))))),
    h('label',null,label,h('input',{type:'range',id:'cursor',min:0,max:end,value:index,'aria-label':'Inspect test bar',
      'aria-valuetext':label+' · '+snapshot.join(' · '),onChange:e=>jump(Number(e.target.value))})),
    row(...snapshot.map((s,k)=>h('b',{key:k,className:k?'candidate':'reading'},s))),
    p('Shading marks the selected test window. '+(candidate?'Dashed lines show the comparison. ':'')+'Drawdown is measured from the running peak.'));
}
function Diagnostics({r,foldIndex,choose}){
  const f=r.folds[foldIndex],m=r.foldMetrics?.[foldIndex];
  return h('section',{id:'diagnostics'},
    row(title('Walk-forward diagnostics'),h('label',null,'Test window',h('select',{id:'fold',value:foldIndex,onChange:e=>choose(+e.target.value)},
      ...r.folds.map((f,i)=>option(i,'Bars '+f.testStart+'–'+f.testEnd))))),
    p('Training bars '+f.trainStart+'–'+f.trainEnd+' · Selected lookback '+f.window+' bars'+(f.fallback?' · Fallback selection':'')),
    m&&pairs([['Net return',pct(m.net)],['Max drawdown',pct(m.drawdown)],['Annual Sharpe',fmt(m.annualSharpe)],['Fills',m.trades],
      ['Opening',money(m.opening)],['Closing',money(m.closing)],['Trading costs',money(m.cost)],['Exposure',pct(m.exposure)]]),
    f.scores&&h('div',{className:'scores'},...f.scores.map(s=>h('div',{key:s.window,className:s.window===f.window?'chosen':''},
      h('small',null,s.window+' bars'),h('b',null,s.dailySharpe==null?'N/A':s.dailySharpe.toFixed(4))))),
    f.scores&&p('Training scores use daily Sharpe. Highlighted lookback applies only to this test window.'));
}
function Risk({r}){
  if(!r.metrics)return h('section',null,title('Legacy run'),p('Run these inputs again to generate stress tests, score diagnostics and uncertainty estimates.'));
  const m=r.metrics,b=r.bootstrap;
  return h(React.Fragment,null,
    h('section',null,title('Execution and costs'),
      pairs([['Market P&L',money(m.marketPnl)],['Commission',money(m.commission)],['Slippage',money(m.slippage)],['Net P&L',money(m.pnl)],
        ['Annual volatility',pct(m.annualVol)],['Turnover',fmt(m.turnover)+'×'],['Exposure',pct(m.exposure)],['Open shares',r.shares]]),
      h('p',{className:m.reconciled?'info':'warning'},(m.reconciled?'Reconciled':'Check balances')+' · Total costs '+money(m.cost)+' across '+m.trades+' fills.')),
    h('section',{id:'bootstrap'},title('Return uncertainty'),
      pairs([['2.5th percentile',pct(b.low)],['Median',pct(b.median)],['97.5th percentile',pct(b.high)]],'quantiles'),
      p('Central 95% of '+b.draws+' cumulative returns resampled in circular blocks of '+b.block+' bars. Seed '+b.seed+'. The policy stays fixed.')),
    h('section',{id:'stress'},title('Execution stress'),
      p('Fixed selected windows with different execution costs. Commission and slippage are in basis points.'),
      table('Execution scenarios',['Scenario','Commission','Slippage','Net','Drawdown','Cost','Fills'],
        r.sensitivity.map(s=>[s.label,s.fee,s.slip,pct(s.net),pct(s.drawdown),money(s.cost),s.trades])),
      ...r.caveats.map((v,i)=>h('p',{key:i},v))));
}
function Trades({r,jump,choose}){
  const [fills,setFills]=S(true),[side,setSide]=S('all');
  const trades=r.fills.filter(f=>side==='all'||(side==='buy'?f.qty>0:f.qty<0));
  const headers=fills?['Signal','Fill','Lots','Price','Commission','Slippage','Cash']:['Train start','Train end','Test start','Test end','Lookback','Net','Drawdown','Cost'];
  const rows=fills?trades.map(f=>[f.signal,f.day,f.qty,f.price,f.commission,f.slippage,f.cash]):
    r.folds.map((f,i)=>{const m=r.foldMetrics?.[i];return [f.trainStart,f.trainEnd,f.testStart,f.testEnd,f.window,m?.net,m?.drawdown,m?.cost]});
  const display=rows.map((values,i)=>values.map((v,k)=>{
    if(k===(fills?1:2))return btn(undefined,v,()=>{
      if(fills)jump(v-r.folds[0].testStart+1);else choose(i);
      document.getElementById('cursor').focus();
    });
    if(fills)return k>=3?fmt(v):v;
    return k===7?money(v):k>=5?pct(v):v;
  }));
  return h('section',null,row(title(rows.length+(fills?' fills':' windows')),
    h('div',{className:'group'},btn('fills','Fills',()=>setFills(true),{'aria-pressed':fills}),
      btn('windows','Walk-forward windows',()=>setFills(false),{'aria-pressed':!fills}))),
    row(fills?h('label',null,'Side',h('select',{id:'side',value:side,onChange:e=>setSide(e.target.value)},option('all','All fills'),option('buy','Buy'),option('sell','Sell'))):
      p('Choose a test start to inspect the window.'),btn('rowsCsv','Export table CSV',()=>csv((fills?'fills-':'windows-')+r.id.slice(0,8),[headers,...rows]))),
    table('Execution records',headers,display));
}

function Results({r,recent}){
  const [index,jump]=S(r.curve.length-1),[comparison,set]=S({id:''});
  const start=r.folds[0].testStart;
  const foldIndex=r.folds.findIndex(f=>f.testEnd>=start+index-1);
  const choose=i=>jump(r.folds[i].testStart-start+1);
  const compatible=recent.filter(c=>c.id!==r.id&&c.version===r.version&&['market','seed','bars'].every(k=>c.config[k]===r.config[k]));
  const {candidate,diff,error}=comparison;
  async function compare(id){
    set({id});
    if(!id)return;
    try{
      const [candidate,diff]=await Promise.all([request('/runs/'+id),request('/compare?base='+r.id+'&candidate='+id)]);
      set(previous=>previous.id===id?{id,candidate,diff}:previous);
    }catch(e){set(previous=>previous.id===id?{id,error:e.message}:previous)}
  }
  const panels=Memo(()=>h(React.Fragment,null,h(Risk,{r}),h(Trades,{r,jump,choose})),[r]);
  return h('article',null,
    pairs([['Net return',pct(r.net)],['Max drawdown',pct(r.drawdown)],['Annual Sharpe',fmt(r.annualSharpe)],['Deflated Sharpe',pct(r.deflated)]],'stats'),
    h(Chart,{r,candidate,index,jump,fold:r.folds[foldIndex]}),
    h('section',null,title('Compare trading costs'),
      h('label',null,'Comparison run · commission + slippage',h('select',{id:'candidate',value:comparison.id,onChange:e=>compare(e.target.value)},
        option('','No comparison'),...compatible.map(c=>option(c.id,settings(c))))),
      h('div',{id:'delta',role:'status'},diff?h(React.Fragment,null,p('Comparison minus displayed run'),
        pairs([['Return change',pct(diff.netDelta)],['Cost change',money(diff.costDelta)],['Drawdown change',pct(diff.drawdownDelta)],['Sharpe change',fmt(diff.sharpeDelta)]])):
        p(error||(comparison.id?'Loading comparison…':'Run another fee or slippage setting with the same seed, market, bars and engine version.')))),
    h(Diagnostics,{r,foldIndex,choose}),panels);
}
function App(){
  const [r,show]=S(null),[recent,list]=S([]),[status,msg]=S('Loading…'),[busy,lock]=S(true),[q,filter]=S('');
  const [dark,theme]=S(()=>{try{return location.hash==='#dark'||(!location.hash&&localStorage.theme==='dark')}catch{return false}});
  const [cfg,edit]=S({seed:42,market:'noise',bars:1000,fee:2,slip:3});
  E(()=>{
    document.body.classList.toggle('dark',dark);
    try{localStorage.theme=dark?'dark':'light'}catch{}
  },[dark]);
  async function open(id){
    lock(true);
    msg('Loading…');
    try{
      const result=id?await request('/runs/'+id):await request('/runs',cfg);
      show(result);
      edit(result.config);
      list(await request('/runs'));
      msg('Displaying '+result.id.slice(0,8)+' · v'+result.version);
    }catch(e){msg(e.message)}
    finally{lock(false)}
  }
  E(()=>{
    request('/runs').then(rows=>{
      list(rows);
      if(rows.length)open(rows[0].id);
      else{msg('Choose inputs and run a simulation.');lock(false)}
    }).catch(e=>{msg(e.message);lock(false)});
  },[]);
  const shown=recent.filter(x=>(info(x)+' '+settings(x)+' '+x.id).toLowerCase().includes(q.trim().toLowerCase()));
  const dirty=r&&Object.keys(cfg).some(k=>cfg[k]!==r.config[k]);
  return h('main',null,
    h('header',null,h('div',{className:'brand'},'Quant',h('span',null,'Forge')),btn('theme',dark?'Light mode':'Dark mode',()=>theme(!dark))),
    h('div',{className:'intro'},h('h1',null,'Strategy lab'),p('Synthetic markets · Long or cash · Next-open execution · Research only')),
    h('div',{className:'layout'},h('aside',null,
      h('section',null,h('form',{onSubmit:e=>{e.preventDefault();if(!busy)open()}},
        title('Simulation'),
        h('label',null,'Market',h('select',{id:'market',disabled:busy,value:cfg.market,onChange:e=>edit({...cfg,market:e.target.value})},option('noise','Pure noise'),option('regime','Regime shifts'))),
        ...[['seed','Seed',0,2147483647],['bars','Daily bars',500,5000],['fee','Commission (bps)',0,100],['slip','Slippage (bps)',0,100]].map(([k,name,min,max])=>
          h('label',{key:k},name,h('input',{id:k,type:'number',required:true,min,max,disabled:busy,step:k==='fee'||k==='slip'?'any':1,
            value:cfg[k],onChange:e=>edit({...cfg,[k]:e.target.value===''?'':Number(e.target.value)})}))),
        h('button',{id:'run',className:'primary',disabled:busy},'Run backtest'),
        h('p',{id:'status',role:'status'},dirty&&!busy&&status.startsWith('Displaying')?'Inputs edited. Results still show '+r.id.slice(0,8)+'.':status))),
      h('section',null,title('Run history'),h('label',null,'Find recent runs',h('input',{id:'query',type:'search',value:q,placeholder:'Market, seed or ID',onChange:e=>filter(e.target.value)})),
        p(shown.length+' of '+recent.length+' recent runs'),
        h('ul',null,...shown.map(x=>h('li',{key:x.id},h('button',{disabled:busy,'aria-pressed':x.id===r?.id,onClick:()=>open(x.id)},
          info(x),h('small',null,settings(x)),h('small',null,'Net '+pct(x.net)+' · v'+x.version))))))),
      r?h(Results,{key:r.id,r,recent}):h('section',null,title('How the simulation works'),
        p('Every 100 bars the engine selects a momentum window using the previous 250 bars. Each signal trades at the following open. Open shares are marked at the last close.'),
        p('Run two simulations with different trading costs to compare the same synthetic path.'))));
}
ReactDOM.createRoot(document.getElementById('root')).render(h(App));
