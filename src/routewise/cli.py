import argparse
from datetime import date
from .fixtures import fixtures
from .planner import rank

def main():
    p = argparse.ArgumentParser(description='RouteWise synthetic demo')
    p.add_argument('--date', default='2027-01-05')
    p.add_argument('--from-station', default='SBC')
    p.add_argument('--to-station', default='NZM')
    p.add_argument('--budget', type=int, default=25)
    p.add_argument('--candidate-limit', type=int, default=10)
    p.add_argument('--allow-rac', action='store_true')
    a = p.parse_args()
    try:
        routes, stats = rank(fixtures(date.fromisoformat(a.date)), a.from_station.upper(),
                             a.to_station.upper(), a.budget, a.candidate_limit, a.allow_rac)
    except ValueError as exc:
        p.error(str(exc))
    print('SYNTHETIC DATA ONLY: not live or bookable')
    print('Search:', stats)
    if not routes:
        print('No eligible itinerary in the checked candidates.')
    for i, route in enumerate(routes[:5], 1):
        print(f'\n#{i} INR {route.total_fare}, {route.duration_minutes/60:.1f} hours')
        for leg in route.legs:
            print(f'  {leg.mode} {leg.origin} -> {leg.destination} '
                  f'{leg.depart:%d %b %H:%M} -> {leg.arrive:%d %b %H:%M} '
                  f'INR {leg.quoted_fare} {leg.availability}')

if __name__ == '__main__':
    main()
