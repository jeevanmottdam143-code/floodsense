import {useEffect,useState} from 'react'
import {io} from 'socket.io-client'
import {AreaChart,Area,XAxis,YAxis,Tooltip,ResponsiveContainer} from 'recharts'
const J=(u,t,m='GET',b)=>fetch(u,{method:m,headers:{'Content-Type':'application/json',...(t?{Authorization:'Bearer '+t}:{})},
  body:b?JSON.stringify(b):undefined}).then(r=>r.json())
const arr=x=>Array.isArray(x)?x:[]
const TABS={predict:'🔮 Predict',evacuation:'🧭 Evacuation',drainage:'🚰 Drainage',incidents:'📣 Incidents',reports:'📈 Reports',admin:'🛡️ Admin'}
export default function Panels({reload}){
  const [me,setMe]=useState(null),[f,setF]=useState({username:'',password:''}),[msg,setMsg]=useState(''),
        [tab,setTab]=useState('predict'),[d,setD]=useState({}),[zid,setZid]=useState(1),[inten,setInten]=useState(60)
  const t=me?.token
  useEffect(()=>{const s=io();s.on('risk_update',()=>reload&&reload());return()=>s.close()},[])
  const login=async()=>{const r=await J('/api/auth/login',null,'POST',f);if(r.token){setMe(r);window.FS_TOKEN=r.token;setMsg('')}else setMsg(r.error)}
  const reg=async()=>{const r=await J('/api/auth/register',null,'POST',f);setMsg(r.ok?'Registered as citizen — now login.':r.error)}
  const loadAll=async()=>{if(!t)return;const g=u=>J(u,t)
    const [inc,dr,teams,rep,ev,sens]=await Promise.all([g('/api/incidents'),g('/api/drainage'),g('/api/teams'),g('/api/reports/summary'),g('/api/evacuation/'+zid),g('/api/sensors')])
    const users=me.role==='system_admin'?(await g('/api/users')).users:[]
    const audit=['system_admin','city_admin'].includes(me.role)?(await g('/api/audit')).logs:[]
    setD(p=>({...p,inc:arr(inc),dr:arr(dr),teams:arr(teams.teams),rep,ev,sens:arr(sens.sensors),users:arr(users),audit:arr(audit)}))}
  useEffect(()=>{loadAll()},[t,tab,zid])
  if(!me)return <div className="card login"><div className="ic">🛡️</div><h3 style={{justifyContent:'center'}}>Operations console</h3>
    <small>Public map works without login. Sign in for prediction, evacuation, drainage and incident tools.</small>
    <input placeholder="Username" autoComplete="username" onChange={e=>setF({...f,username:e.target.value})}/>
    <input type="password" placeholder="Password" autoComplete="current-password" onChange={e=>setF({...f,password:e.target.value})}/>
    <div className="actions" style={{marginTop:8}}><button className="pri" onClick={login}>Login</button><button onClick={reg}>Register (citizen)</button></div>
    <div style={{marginTop:8}}><small>{msg}</small></div></div>
  const act=async(u,m,b)=>{await J(u,t,m,b);loadAll();reload&&reload()}
  const Zsel=<select value={zid} onChange={e=>setZid(+e.target.value)}>{[1,2,3,4,5].map(i=><option key={i} value={i}>Zone {i}</option>)}</select>
  return <div className="card"><div className="me"><span>👤 <b>{me.user}</b> <small>· {me.role}</small></span><button onClick={()=>{setMe(null);window.FS_TOKEN=''}}>Logout</button></div>
   <div className="tabs">{Object.entries(TABS).map(([k,v])=><button key={k} className={'tab'+(tab===k?' on':'')} onClick={()=>setTab(k)}>{v}</button>)}</div>
   {tab==='predict'&&<div><div className="actions">{Zsel}<input type="number" value={inten} onChange={e=>setInten(+e.target.value)} style={{width:110}}/>
       <button className="pri" onClick={async()=>setD({...d,pred:await J('/api/predict',t,'POST',{zone_id:zid,intensity:inten,accum:inten*2})})}>Predict</button>
       <button onClick={()=>act('/api/sensors/simulate','POST')}>Simulate sensors</button></div>
     {d.pred&&!d.pred.error&&<div className={'row '+d.pred.level} style={{marginTop:10}}><div><div className="gauge">{d.pred.score}</div><small>{d.pred.zone} · ML probability {d.pred.ml_flood_probability}</small></div><span className={'badge '+d.pred.level}>{d.pred.level}</span></div>}
     {d.pred&&<small>{d.pred.disclaimer||d.pred.error}</small>}
     <h3 style={{marginTop:14}}>📡 Sensors <small>(simulated)</small></h3>{!d.sens?.length&&<div className="empty">No readings yet.</div>}
     {arr(d.sens).map((s,i)=><div className="row" key={i}><span>{s.zone}</span><b>{s.water_level_cm} cm</b></div>)}</div>}
   {tab==='evacuation'&&d.ev&&<div><div className="actions">{Zsel}</div>
     <div className="row"><b>{d.ev.zone}</b><span className={'badge '+d.ev.level}>{d.ev.level}</span></div>
     {arr(d.ev.shelters).map(s=><div className="row" key={s.id}><span>⛺ {s.name}</span><small>{s.distance_km} km · cap {s.capacity}</small></div>)}
     {!d.ev.shelters?.length&&<div className="empty">No safe shelter available.</div>}
     {arr(d.ev.closed_roads).map(r=><div className="row" key={r.id}><span>🚧 {r.name}</span><span className="badge Critical">Closed</span></div>)}
     <small>{d.ev.note}</small><div className="actions" style={{marginTop:10}}><button onClick={()=>act('/api/routes/1','PATCH',{closed:1})}>Close Riverside Rd</button><button onClick={()=>act('/api/routes/1','PATCH',{closed:0})}>Reopen</button></div></div>}
   {tab==='drainage'&&<div>{arr(d.dr).map(x=><div className="row" key={x.id}><span>🚰 Zone {x.zone_id} <small>· capacity {x.capacity}%</small></span>
     <span className="actions"><span className={'badge '+(x.blocked?'Critical':'Low')}>{x.blocked?'Blocked':'Clear'}</span><button onClick={()=>act('/api/drainage/'+x.id,'PATCH',{blocked:x.blocked?0:1})}>Toggle</button></span></div>)}</div>}
   {tab==='incidents'&&<div><div className="actions">{Zsel}<button className="pri" onClick={()=>act('/api/incidents','POST',{zone_id:zid,description:'Waterlogging reported'})}>Report incident</button></div>
     {!arr(d.inc).length&&<div className="empty">No incidents reported.</div>}
     {arr(d.inc).map(i=><div className="row" key={i.id}><span>#{i.id} · Zone {i.zone_id} · {i.description}</span>
       <span className="actions"><span className={'badge '+(i.status==='Resolved'?'Low':i.status==='Open'?'High':'Moderate')}>{i.status}</span>
       {['In Progress','Resolved'].map(s=><button key={s} onClick={()=>act('/api/incidents/'+i.id,'PATCH',{status:s})}>{s}</button>)}
       {arr(d.teams).map(tm=><button key={tm.id} onClick={()=>act('/api/incidents/'+i.id+'/assign','POST',{team_id:tm.id})}>→ {tm.name}</button>)}</span></div>)}</div>}
   {tab==='reports'&&d.rep&&<div><h3>🌧️ Rainfall history</h3><div style={{height:170}}><ResponsiveContainer><AreaChart data={arr(d.rep.rainfall_history).map((v,i)=>({i:i+1,mm:v}))}>
       <XAxis dataKey="i" stroke="#8fb0c9"/><YAxis stroke="#8fb0c9"/><Tooltip/><Area dataKey="mm" stroke="#22d3ee" fill="#22d3ee33"/></AreaChart></ResponsiveContainer></div>
     <div className="row"><span>Incidents</span><small>{Object.entries(d.rep.incidents_by_status||{}).map(([k,v])=>k+': '+v).join(' · ')||'none'}</small></div>
     <div className="row"><span>Alerts</span><small>{Object.entries(d.rep.alerts_by_level||{}).map(([k,v])=>k+': '+v).join(' · ')||'none'}</small></div></div>}
   {tab==='admin'&&<div>{!arr(d.users).length&&!arr(d.audit).length&&<div className="empty">Admin or city admin role required.</div>}
     {arr(d.users).map(u=><div className="row" key={u.id}><span>👤 {u.username}</span><small>{u.role}</small></div>)}
     {arr(d.audit).length>0&&<h3 style={{marginTop:12}}>📜 Audit log</h3>}
     {arr(d.audit).slice(0,10).map(a=><div className="row" key={a.id}><small>{a.time.slice(11,19)} · {a.user}</small><small>{a.action} {a.detail}</small></div>)}</div>}
  </div>
}
