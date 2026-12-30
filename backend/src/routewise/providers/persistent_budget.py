import sqlite3
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from .budget import BudgetExceeded
from .cost_control import Usage
class PersistentCreditLedger:
    def __init__(self,path,*,max_calls_per_search=100,max_credits_per_search=100,max_calls_daily=300,max_credits_daily=300,max_calls_monthly=3000,max_credits_monthly=3000):
        limits=(max_calls_per_search,max_credits_per_search,max_calls_daily,max_credits_daily,max_calls_monthly,max_credits_monthly)
        if any(type(x) is not int or x<0 for x in limits):raise ValueError('Nonnegative integer limits required')
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.limits=limits
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS reservations(id INTEGER PRIMARY KEY,search_id TEXT NOT NULL,provider TEXT NOT NULL,credits INTEGER NOT NULL,day TEXT NOT NULL,month TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS reservation_day ON reservations(provider,day)')
            db.execute('CREATE INDEX IF NOT EXISTS reservation_month ON reservations(provider,month)')
            db.commit()
    def reserve(self,search_id,credits=1,*,provider='generic'):
        if not isinstance(search_id,str) or not search_id or not isinstance(provider,str) or not provider or type(credits) is not int or credits<1:raise ValueError('Invalid reservation')
        day=datetime.now(timezone.utc).date().isoformat();month=day[:7]
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            db.execute('BEGIN IMMEDIATE')
            def usage(where,args):return db.execute('SELECT COUNT(*),COALESCE(SUM(credits),0) FROM reservations WHERE '+where,args).fetchone()
            a=usage('search_id=?',(search_id,));b=usage('provider=? AND day=?',(provider,day));c=usage('provider=? AND month=?',(provider,month))
            for (calls,used),maxcalls,maxcredits in zip((a,b,c),self.limits[::2],self.limits[1::2]):
                if calls+1>maxcalls or used+credits>maxcredits:
                    db.rollback();raise BudgetExceeded('Persistent provider budget exhausted')
            db.execute('INSERT INTO reservations(search_id,provider,credits,day,month) VALUES(?,?,?,?,?)',(search_id,provider,credits,day,month));db.commit()
    def snapshot(self,search_id,provider='generic'):
        day=datetime.now(timezone.utc).date().isoformat()
        with closing(sqlite3.connect(self.path,timeout=15)) as db:
            a=db.execute('SELECT COUNT(*),COALESCE(SUM(credits),0) FROM reservations WHERE search_id=?',(search_id,)).fetchone()
            b=db.execute('SELECT COUNT(*),COALESCE(SUM(credits),0) FROM reservations WHERE provider=? AND day=?',(provider,day)).fetchone()
        return Usage(*a),Usage(*b)
