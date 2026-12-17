"""SQLite is the single source of truth; all record access is profile scoped."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def now():
    return datetime.now(timezone.utc).isoformat()

def uid():
    return uuid.uuid4().hex

class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY,name TEXT NOT NULL,style TEXT NOT NULL,interests TEXT NOT NULL,family_background TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,profile_id TEXT NOT NULL REFERENCES profiles(id),created_at TEXT NOT NULL,channel TEXT NOT NULL DEFAULT 'web');
                CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id),role TEXT NOT NULL,content TEXT NOT NULL,sources TEXT NOT NULL DEFAULT '[]',provider TEXT NOT NULL,created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY,profile_id TEXT NOT NULL REFERENCES profiles(id),content TEXT NOT NULL,source_session_id TEXT NOT NULL,source_message_id TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS memory_profile ON memories(profile_id);
                CREATE INDEX IF NOT EXISTS message_session ON messages(session_id);
                CREATE TABLE IF NOT EXISTS channel_sessions(channel_key TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id));
            ''')
            for profile in json.loads((ROOT/'data/demo_profiles.json').read_text()):
                db.execute('INSERT OR IGNORE INTO profiles VALUES(?,?,?,?,?)', (profile['id'],profile['name'],profile['style'],json.dumps(profile['interests'],ensure_ascii=False),profile['family_background']))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def profiles(self):
        with self.connect() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM profiles ORDER BY rowid')]
        for r in rows: r['interests']=json.loads(r['interests'])
        return rows

    def profile(self, pid):
        return next((p for p in self.profiles() if p['id']==pid),None)

    def update_profile(self,pid,data):
        with self.connect() as db:
            db.execute('UPDATE profiles SET name=?,style=?,interests=?,family_background=? WHERE id=?',(data['name'],data['style'],json.dumps(data['interests'],ensure_ascii=False),data['family_background'],pid))
        return self.profile(pid)

    def new_session(self,pid,channel='web'):
        result={'id':uid(),'profile_id':pid,'created_at':now(),'channel':channel}
        with self.connect() as db:
            db.execute('INSERT INTO sessions VALUES(?,?,?,?)',tuple(result.values()))
        return result

    def session(self,sid):
        with self.connect() as db:
            row=db.execute('SELECT * FROM sessions WHERE id=?',(sid,)).fetchone()
        return dict(row) if row else None

    def messages(self,sid):
        with self.connect() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM messages WHERE session_id=? ORDER BY rowid',(sid,))]
        for r in rows:
            r['sources']=json.loads(r['sources'])
            r['generic']=r['provider'].startswith('generic:')
            r['provider']=r['provider'].removeprefix('generic:')
        return rows

    def add_message(self,sid,role,content,provider,sources=None,*,generic=False):
        # Tag comparison turns without migrating existing SQLite files.
        if generic: provider='generic:'+provider
        result={'id':uid(),'session_id':sid,'role':role,'content':content,'sources':sources or [],'provider':provider,'created_at':now()}
        with self.connect() as db:
            db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?)',(result['id'],sid,role,content,json.dumps(result['sources'],ensure_ascii=False),provider,result['created_at']))
        return result

    def memories(self,pid):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM memories WHERE profile_id=? ORDER BY rowid',(pid,))]

    def add_memory(self,pid,content,sid,mid):
        # Explicit save only; do not retain arbitrary facts without a request.
        with self.connect() as db:
            old=db.execute('SELECT * FROM memories WHERE profile_id=? AND content=?',(pid,content)).fetchone()
            if old: return dict(old)
            stamp=now()
            result={'id':uid(),'profile_id':pid,'content':content,'source_session_id':sid,'source_message_id':mid,'created_at':stamp,'updated_at':stamp}
            db.execute('INSERT INTO memories VALUES(?,?,?,?,?,?,?)',tuple(result.values()))
        return result

    def edit_memory(self,pid,mid,content):
        with self.connect() as db:
            found=db.execute('SELECT id FROM memories WHERE id=? AND profile_id=?',(mid,pid)).fetchone()
            if not found: return None
            db.execute('UPDATE memories SET content=?,updated_at=? WHERE id=? AND profile_id=?',(content,now(),mid,pid))
            # Old transcript stays visible, but stale/deleted facts are never sent to the model.
        return next(m for m in self.memories(pid) if m['id']==mid)

    def delete_memory(self,pid,mid):
        with self.connect() as db:
            return db.execute('DELETE FROM memories WHERE id=? AND profile_id=?',(mid,pid)).rowcount>0

    def channel_session(self,pid,key,reset=False):
        with self.connect() as db:
            row=db.execute('SELECT session_id FROM channel_sessions WHERE channel_key=?',(key,)).fetchone()
        if row and not reset: return self.session(row['session_id'])
        session=self.new_session(pid,'weixin')
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO channel_sessions VALUES(?,?)',(key,session['id']))
        return session
