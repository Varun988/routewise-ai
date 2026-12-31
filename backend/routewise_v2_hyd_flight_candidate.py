"""Add a dated, unconfirmed HYD->DEL flight topology hint without transfers.

This does not re-query providers or make any airport transfer feasible.
"""
import argparse
import json
from pathlib import Path

EDGE={'origin':'Hyderabad','destination':'Delhi','mode':'FLIGHT',
      'estimated_fare_paise':968100,'estimated_duration_minutes':135}
EVIDENCE={'provider':'KIWI_MCP','flight':'AI2550','travel_date':'2027-01-06',
          'departure':'2027-01-06T22:30:00+05:30',
          'arrival':'2027-01-07T00:45:00+05:30',
          'fare_paise':968100,'availability':'UNCONFIRMED',
          'verified':False,'booking_guaranteed':False,
          'observed_at':None,'source':'user-reported guarded live Kiwi search',
          'valid_for_other_dates':False}


def build(source,output,provenance):
    source,output,provenance=map(Path,(source,output,provenance))
    if len({p.resolve() for p in (source,output,provenance)})!=3:
        raise ValueError('Paths must be distinct')
    if output.exists() or provenance.exists():
        raise FileExistsError('Outputs already exist; refusing overwrite')
    if not output.parent.is_dir() or not provenance.parent.is_dir():
        raise ValueError('Output directories must exist')
    data=json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or set(data)!={'version','stops','edges','transfers'}:
        raise ValueError('Unexpected V2 configuration schema')
    if not isinstance(data['stops'],list) or not isinstance(data['edges'],list) or not isinstance(data['transfers'],list):
        raise ValueError('Invalid V2 records')
    if not any(s.get('city')=='Hyderabad' and s.get('mode')=='FLIGHT' and s.get('provider_code')=='HYD' for s in data['stops']):
        raise ValueError('Reviewed HYD airport mapping required')
    if not any(s.get('city')=='Delhi' and s.get('mode')=='FLIGHT' and s.get('provider_code')=='DEL' for s in data['stops']):
        raise ValueError('Reviewed DEL airport mapping required')
    if any(e.get('origin')=='Hyderabad' and e.get('destination')=='Delhi' and e.get('mode')=='FLIGHT' for e in data['edges']):
        raise ValueError('Flight edge already present; refusing overwrite')
    data['edges'].append(dict(EDGE))
    data['version']=str(data['version'])+'-hyd-del-20270106-hint'
    # Preserve existing transfers exactly. Never invent KPHB->HYD road time/fare.
    from routewise.api.v2_config import load_v2_config
    import tempfile,os
    fd,temp=tempfile.mkstemp(prefix='.routewise-hyd-validation-',suffix='.json',dir=output.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(data,f)
        load_v2_config(temp)
    finally:
        Path(temp).unlink(missing_ok=True)
    with output.open('x',encoding='utf-8') as f:
        json.dump(data,f,indent=2);f.write('\n')
    try:
        with provenance.open('x',encoding='utf-8') as f:
            json.dump({'flight_hint':EVIDENCE,'transfer_evidence':None,
                       'transfer_added':False,'fare_date_specific':True},f,indent=2);f.write('\n')
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return {'network':str(output),'provenance':str(provenance),
            'stops':len(data['stops']),'edges':len(data['edges']),
            'transfers':len(data['transfers']),'new_flight_hints':1,
            'provider_requests':0,'transfer_added':False}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--provenance',required=True)
    args=p.parse_args()
    print(json.dumps(build(args.source,args.output,args.provenance),indent=2))

if __name__=='__main__':main()
