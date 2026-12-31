"""Build a separate V2 candidate network seed without fabricating connections or fares."""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Candidate codes from RouteWise provider allowlists or recovered research; not live verified.
# One railway terminal per city keeps default unique location resolution safe.
CANDIDATE_STOPS = (
    ('rail:SBC', 'Bengaluru', 'TRAIN', 'SBC', 'Bengaluru City Junction'),
    ('rail:SC', 'Hyderabad', 'TRAIN', 'SC', 'Secunderabad Junction'),
    ('rail:LTT', 'Mumbai', 'TRAIN', 'LTT', 'Lokmanya Tilak Terminus'),
    ('air:BLR', 'Bengaluru', 'FLIGHT', 'BLR', 'Bengaluru Airport'),
    ('air:HYD', 'Hyderabad', 'FLIGHT', 'HYD', 'Hyderabad Airport'),
    ('air:BOM', 'Mumbai', 'FLIGHT', 'BOM', 'Mumbai Airport'),
    ('air:AMD', 'Ahmedabad', 'FLIGHT', 'AMD', 'Ahmedabad Airport'),
    ('air:DEL', 'Delhi', 'FLIGHT', 'DEL', 'Delhi Airport'),
)
SOURCES = {'TRAIN':'IRCTC_DEV', 'BUS':'ABHIBUS_MCP', 'FLIGHT':'KIWI_MCP'}


def _evidence_ok(row, mode, now):
    if row.get('reviewed') is not True or row.get('source') != SOURCES[mode]:
        raise ValueError('Evidence requires explicit review and matching provider source')
    try:
        observed = datetime.fromisoformat(row['observed_at'])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Evidence requires ISO observation time') from exc
    if observed.tzinfo is None or observed.utcoffset() is None or not now-timedelta(days=30) <= observed <= now+timedelta(minutes=5):
        raise ValueError('Evidence is stale, future dated, or timezone naive')


def build(source, output, evidence=None, *, now=None):
    source, output = Path(source), Path(output)
    if not source.is_file():
        raise ValueError('Source V2 configuration missing')
    if output.exists() or source.resolve() == output.resolve():
        raise FileExistsError('Refusing to overwrite existing configuration')
    data = json.loads(source.read_text(encoding='utf-8'))
    if set(data) != {'version','stops','edges','transfers'}:
        raise ValueError('Unexpected source schema')
    data = {'version':'v2-candidate-multimodal-seed-v1',
            'stops':list(data['stops']), 'edges':list(data['edges']),
            'transfers':list(data['transfers'])}
    ids = {s['stop_id'] for s in data['stops']}
    pairs = {(s['city'].casefold(),s['mode']) for s in data['stops']}
    for stop_id, city, mode, code, label in CANDIDATE_STOPS:
        if stop_id not in ids:
            if (city.casefold(),mode) in pairs:
                raise ValueError('Ambiguous default city/mode terminal')
            data['stops'].append({'stop_id':stop_id,'city':city,'mode':mode,
                                  'provider_code':code,'label':label})
            ids.add(stop_id); pairs.add((city.casefold(),mode))
    added = 0
    if evidence is not None:
        doc = json.loads(Path(evidence).read_text(encoding='utf-8'))
        if not isinstance(doc,dict) or set(doc) != {'stops','edges','transfers'}:
            raise ValueError('Evidence must contain stops, edges and transfers')
        now = now or datetime.now(timezone.utc)
        for row in doc['stops']:
            if not isinstance(row,dict) or row.get('mode') not in SOURCES:
                raise ValueError('Invalid reviewed stop')
            mode = row['mode']; _evidence_ok(row,mode,now)
            keys = ('stop_id','city','mode','provider_code','label')
            if any(not isinstance(row.get(k),str) or not row[k].strip() for k in keys):
                raise ValueError('Incomplete reviewed stop')
            if row['stop_id'] in ids or (row['city'].casefold(),mode) in pairs:
                raise ValueError('Duplicate or ambiguous reviewed stop')
            data['stops'].append({k:row[k] for k in keys})
            ids.add(row['stop_id']); pairs.add((row['city'].casefold(),mode))
        cities = {(s['city'].casefold(),s['mode']) for s in data['stops']}
        keys_seen = {(e['origin'].casefold(),e['destination'].casefold(),e['mode']) for e in data['edges']}
        for row in doc['edges']:
            if not isinstance(row,dict) or row.get('mode') not in SOURCES:
                raise ValueError('Invalid reviewed edge')
            mode = row['mode']; _evidence_ok(row,mode,now)
            a,b = row.get('origin'),row.get('destination')
            if not isinstance(a,str) or not isinstance(b,str) or a.casefold()==b.casefold() or (a.casefold(),mode) not in cities or (b.casefold(),mode) not in cities:
                raise ValueError('Edge has unsupported city or mode')
            fare,minutes = row.get('estimated_fare_paise'),row.get('estimated_duration_minutes')
            if type(fare) is not int or type(minutes) is not int or not 0 < fare <= 100000000 or not 0 < minutes <= 10080:
                raise ValueError('Invalid evidence fare or duration')
            key = (a.casefold(),b.casefold(),mode)
            if key in keys_seen:
                raise ValueError('Duplicate edge')
            data['edges'].append({'origin':a,'destination':b,'mode':mode,
                                  'estimated_fare_paise':fare,'estimated_duration_minutes':minutes})
            keys_seen.add(key); added += 1
        if doc['transfers']:
            raise ValueError('Transfer evidence requires separate terminal feasibility review')
    output.parent.mkdir(parents=True,exist_ok=True)
    # Exclusive creation; never overwrite the existing test configuration.
    with output.open('x',encoding='utf-8') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
    return {'output':str(output),'stops':len(data['stops']),
            'edges':len(data['edges']),'new_provider_backed_edges':added,
            'live_calls':0,'provider_bindings_changed':False}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',default='data/external/multimodal_research/v2_rail_candidate.json')
    p.add_argument('--output',default='data/external/multimodal_research/v2_multimodal_seed.json')
    p.add_argument('--evidence')
    args=p.parse_args()
    print(json.dumps(build(args.source,args.output,args.evidence),indent=2))

if __name__=='__main__':
    main()
