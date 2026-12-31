"""Build reviewed AbhiBus V2 files from explicit, human-reviewed evidence.

Never contacts AbhiBus, activates providers, or assumes inventory remains valid.
"""
import argparse
import json
import os
import re
from datetime import date
from pathlib import Path

FIELDS={'origin','destination','date','bus_ref','seat','boarding','dropping',
        'boarding_stop_id','dropping_stop_id','boarding_code','dropping_code',
        'fare_paise','duration_minutes'}


def text(value, field):
    if not isinstance(value,str) or not value.strip() or len(value)>120:
        raise ValueError('Invalid '+field)
    return value.strip()


def build(seed_path, evidence_path, network_path, reviewed_path):
    seed_path,evidence_path,network_path,reviewed_path=map(Path,(seed_path,evidence_path,network_path,reviewed_path))
    if any(p.exists() for p in (network_path,reviewed_path)):
        raise FileExistsError('Outputs already exist; refusing overwrite')
    if network_path.resolve()==reviewed_path.resolve():
        raise ValueError('Distinct outputs required')
    if not network_path.parent.is_dir() or not reviewed_path.parent.is_dir():
        raise ValueError('Output directories must exist')
    source=json.loads(seed_path.read_text(encoding='utf-8'))
    evidence=json.loads(evidence_path.read_text(encoding='utf-8'))
    if not isinstance(source,dict) or set(source)!={'version','stops','edges','transfers'}:
        raise ValueError('Invalid V2 seed schema')
    if not isinstance(evidence,dict) or set(evidence)!={'reviewed','quotes'} or evidence['reviewed'] is not True:
        raise ValueError('Explicit reviewed=true and quotes required')
    rows=evidence['quotes']
    if not isinstance(rows,list) or not 1<=len(rows)<=20:
        raise ValueError('Require 1..20 reviewed quote records')
    config=json.loads(json.dumps(source))
    stop_ids={s['stop_id'] for s in config['stops']}
    codes={(s['mode'],s['provider_code']) for s in config['stops']}
    mappings={}; selections=[]; edge_keys={(e['origin'].casefold(),e['destination'].casefold(),e['mode']) for e in config['edges']}
    for row in rows:
        if not isinstance(row,dict) or set(row)!=FIELDS:
            raise ValueError('Incorrect reviewed quote fields')
        values={k:text(row[k],k) for k in FIELDS-{'fare_paise','duration_minutes'}}
        if type(row['fare_paise']) is not int or row['fare_paise']<=0 or row['fare_paise']>100000000:
            raise ValueError('Invalid quoted fare')
        if type(row['duration_minutes']) is not int or not 1<=row['duration_minutes']<=4320:
            raise ValueError('Invalid quoted duration')
        date.fromisoformat(values['date'])
        if values['origin'].casefold()==values['destination'].casefold():
            raise ValueError('Identical cities')
        for side,city,point in (('boarding',values['origin'],values['boarding']),('dropping',values['destination'],values['dropping'])):
            sid=values[side+'_stop_id'];code=values[side+'_code']
            if not re.fullmatch(r'bus:[A-Za-z0-9_.:-]{1,90}',sid):
                raise ValueError('Bus stop_id must begin bus:')
            if '::' in code or '::' in point:
                raise ValueError('Invalid bus point identity')
            matching=[s for s in config['stops'] if s['stop_id']==sid]
            if matching:
                s=matching[0]
                if (s['mode'],s['city'].casefold(),s['provider_code'])!=('BUS',city.casefold(),code):
                    raise ValueError('Conflicting stop identity')
            else:
                if ('BUS',code) in codes:
                    raise ValueError('Duplicate bus provider code')
                config['stops'].append({'stop_id':sid,'city':city,'mode':'BUS','provider_code':code,'label':point})
                stop_ids.add(sid);codes.add(('BUS',code))
            key=(city,point)
            if key in mappings and mappings[key]!=sid:
                raise ValueError('Conflicting point mapping')
            mappings[key]=sid
        selections.append({k:values[k] for k in ('origin','destination','date','bus_ref','seat','boarding','dropping')})
        key=(values['origin'].casefold(),values['destination'].casefold(),'BUS')
        if key not in edge_keys:
            config['edges'].append({'origin':values['origin'],'destination':values['destination'],
                'mode':'BUS','estimated_fare_paise':row['fare_paise'],
                'estimated_duration_minutes':row['duration_minutes']})
            edge_keys.add(key)
    if len(config['stops'])>10000 or len(config['edges'])>10000:
        raise ValueError('V2 limits exceeded')
    config['version']=text(config['version'],'version')+'-reviewed-bus-candidate'
    reviewed={'selections':selections,'point_mappings':[
        {'city':city,'point':point,'stop_id':sid} for (city,point),sid in mappings.items()]}
    # Validate against the actual RouteWise loader and point resolver BEFORE writing.
    # We use a temporary file in the destination directory and remove it on all paths.
    import tempfile
    from routewise.api.v2_config import load_v2_config
    from routewise.bus_identity_bridge import BusPointResolver
    fd,temp=tempfile.mkstemp(prefix='.routewise-bus-validation-',suffix='.json',dir=network_path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as handle:
            json.dump(config,handle)
        loaded=load_v2_config(temp)
        BusPointResolver(loaded.registry,mappings)
    finally:
        Path(temp).unlink(missing_ok=True)
    # Exclusive creation: never overwrite existing files.
    try:
        with network_path.open('x',encoding='utf-8') as handle:
            json.dump(config,handle,indent=2);handle.write('\n')
        with reviewed_path.open('x',encoding='utf-8') as handle:
            json.dump(reviewed,handle,indent=2);handle.write('\n')
    except Exception:
        # Do not delete a pre-existing file if another process raced us.
        if network_path.exists() and not reviewed_path.exists():
            network_path.unlink()
        raise
    return {'network':str(network_path),'reviewed_config':str(reviewed_path),
            'bus_stops':sum(s['mode']=='BUS' for s in config['stops']),
            'bus_edges':sum(e['mode']=='BUS' for e in config['edges']),
            'reviewed_selections':len(selections),'provider_requests':0,
            'live_inventory_verified':False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',required=True)
    parser.add_argument('--evidence',required=True)
    parser.add_argument('--network',required=True)
    parser.add_argument('--reviewed-config',required=True)
    args=parser.parse_args()
    print(json.dumps(build(args.seed,args.evidence,args.network,args.reviewed_config),indent=2))

if __name__=='__main__':
    main()
