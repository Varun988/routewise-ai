"""Synthetic terminal-aware routing v0.4. No real fares or schedules."""
from dataclasses import dataclass
from datetime import date,datetime,timedelta
@dataclass(frozen=True)
class Terminal:
    code:str
    city:str
    kind:str
@dataclass(frozen=True)
class Service:
    id:str
    mode:str
    start:str
    end:str
    depart:datetime
    arrive:datetime
    fare:int
    status:str='AVAILABLE'
@dataclass(frozen=True)
class Transfer:
    start:str
    end:str
    minutes:int
    fare:int
TERMINALS={
'SBC':Terminal('SBC','BLR','RAIL'), 'BLR-AIR':Terminal('BLR-AIR','BLR','AIRPORT'),
'ADI':Terminal('ADI','AMD','RAIL'), 'AMD-BUS':Terminal('AMD-BUS','AMD','BUS'),
'NGP':Terminal('NGP','NAG','RAIL'), 'JAI-BUS':Terminal('JAI-BUS','JAI','BUS'),
'JP':Terminal('JP','JAI','RAIL'), 'NZM':Terminal('NZM','DEL','RAIL'),
'BOM-AIR':Terminal('BOM-AIR','BOM','AIRPORT'), 'DEL-AIR':Terminal('DEL-AIR','DEL','AIRPORT')}
TRANSFERS=[Transfer('ADI','AMD-BUS',55,150),Transfer('JAI-BUS','JP',35,90)]
BUFFER={'train':60,'bus':45,'flight':120}
def fixtures(day:date):
    base=datetime.combine(day,datetime.min.time())
    def s(i,m,a,b,dd,dh,dm,ad,ah,am,f,st='AVAILABLE'):
        return Service(i,m,a,b,base+timedelta(days=dd,hours=dh,minutes=dm),base+timedelta(days=ad,hours=ah,minutes=am),f,st)
    return [s('DIRECT','train','SBC','NZM',0,20,0,2,5,30,4385,'WAITLIST'),
    s('SBC-ADI','train','SBC','ADI',0,9,0,1,8,0,1550),
    s('ADI-NZM','train','ADI','NZM',1,11,0,2,0,0,990),
    s('ADI-JAI','bus','AMD-BUS','JAI-BUS',1,12,0,1,23,0,600),
    s('JAI-NZM','train','JP','NZM',2,3,0,2,9,0,450),
    s('SBC-NGP','train','SBC','NGP',0,20,0,1,14,55,3010),
    s('NGP-NZM','train','NGP','NZM',1,18,30,2,13,0,1760),
    s('BLR-BOM','flight','BLR-AIR','BOM-AIR',0,7,0,0,9,0,2600),
    s('BOM-DEL','flight','BOM-AIR','DEL-AIR',0,12,0,0,14,10,3100)]
def search(day:date,origin='BLR',destination='DEL',allow_rac=False,max_legs=3,max_hours=72):
    if origin==destination:return []
    by_start={}
    for s in fixtures(day):by_start.setdefault(s.start,[]).append(s)
    transfers={t.start:t for t in TRANSFERS}
    results=[]
    def walk(at,legs,visited,start,arrived,count):
        if legs and TERMINALS[at].city==destination:
            results.append({'total_fare_inr':sum(l['fare_inr'] for l in legs),
              'duration_minutes':int((arrived-start).total_seconds()/60),'legs':legs,'intercity_legs':count})
            return
        if count>=max_legs:return
        options=[(at,None)]
        if at in transfers:options.append((transfers[at].end,transfers[at]))
        for terminal,local in options:
            for s in by_start.get(terminal,[]):
                city=TERMINALS[s.end].city
                if city in visited or (s.status!='AVAILABLE' and not(allow_rac and s.status=='RAC')):continue
                if arrived is not None and s.depart<arrived+timedelta(minutes=(local.minutes if local else 0)+BUFFER[s.mode]):continue
                first=start or s.depart
                if s.arrive-first>timedelta(hours=max_hours):continue
                new=list(legs)
                if local:new.append({'kind':'LOCAL_TRANSFER','mode':'local','origin_terminal':local.start,'destination_terminal':local.end,'departure':arrived.isoformat(),'arrival':(arrived+timedelta(minutes=local.minutes)).isoformat(),'fare_inr':local.fare,'status':'ESTIMATED'})
                new.append({'kind':'INTERCITY','service_id':s.id,'mode':s.mode,'origin_terminal':s.start,'destination_terminal':s.end,'departure':s.depart.isoformat(),'arrival':s.arrive.isoformat(),'fare_inr':s.fare,'status':s.status})
                walk(s.end,new,visited|{city},first,s.arrive,count+1)
    for t in TERMINALS.values():
        if t.city==origin:walk(t.code,[],{origin},None,None,0)
    return sorted(results,key=lambda r:(r['total_fare_inr'],r['duration_minutes']))
