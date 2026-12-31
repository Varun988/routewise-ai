"""Add a single user-reported Kiwi flight quote as an unverified V2 topology hint.

This does not re-query Kiwi, confirm seats, or make fares reusable for other dates.
"""
import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

FLIGHT = {'origin':'Bengaluru','destination':'Delhi','mode':'FLIGHT',
          'estimated_fare_paise':1010100,'estimated_duration_minutes':175}
QUOTE = {'provider':'KIWI_MCP','flight_number':'AI2758','travel_date':'2027-01-05',
         'departure':'2027-01-05T00:15:00+05:30',
         'arrival':'2027-01-05T03:10:00+05:30',
         'fare_paise':1010100,'availability_status':'UNCONFIRMED',
         'verified':False,'booking_guaranteed':False,
         'source':'user-shared terminal output of guarded Kiwi search',
         'observed_at':None,
         'observation_timestamp_missing':True}


def build(source, output, *, provenance=None):
    source, output = Path(source), Path(output)
    provenance = Path(provenance) if provenance is not None else output.with_suffix('.provenance.json')
    if not source.is_file():
        raise ValueError('Multimodal seed configuration missing')
    if output.resolve() == source.resolve() or output.exists() or provenance.exists():
        raise FileExistsError('Existing configuration or provenance preserved')
    if not output.parent.is_dir() or not provenance.parent.is_dir():
        raise ValueError('Output directories must already exist')
    data=json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(data,dict) or set(data) != {'version','stops','edges','transfers'}:
        raise ValueError('Unexpected V2 configuration schema')
    stops=data['stops']
    for city,code in [('Bengaluru','BLR'),('Delhi','DEL')]:
        matches=[s for s in stops if s.get('city')==city and s.get('mode')=='FLIGHT' and s.get('provider_code')==code]
        if len(matches)!=1:
            raise ValueError('Expected exact reviewed candidate airport mapping: '+city)
    edges=data['edges']
    if any(e.get('origin')==FLIGHT['origin'] and e.get('destination')==FLIGHT['destination'] and e.get('mode')=='FLIGHT' for e in edges):
        raise ValueError('Flight topology hint already exists')
    result={'version':'v2-kiwi-user-quote-candidate-v1','stops':stops,
            'edges':[*edges,dict(FLIGHT)],'transfers':data['transfers']}
    evidence={'quote':QUOTE,'recorded_at':datetime.now(timezone.utc).isoformat(),
              'usage':'Discovery hint only; provider must be re-queried for actual search',
              'live_verified':False,'valid_for_other_dates':False}
    # Create output files exclusively, never overwrite the existing seed.
    with output.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    try:
        with provenance.open('x',encoding='utf-8') as f:
            json.dump(evidence,f,indent=2)
            f.write('\n')
    except Exception:
        output.unlink(missing_ok=True)
        raise
    return {'output':str(output),'provenance':str(provenance),
            'stops':len(stops),'edges':len(result['edges']),
            'added_flight_hints':1,'provider_requests':0,
            'availability_verified':False}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',default='data/external/multimodal_research/v2_multimodal_seed.json')
    p.add_argument('--output',default='data/external/multimodal_research/v2_kiwi_flight_candidate.json')
    args=p.parse_args()
    print(json.dumps(build(args.source,args.output),indent=2))

if __name__=='__main__':
    main()
