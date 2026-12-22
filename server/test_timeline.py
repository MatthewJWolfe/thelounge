from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from history import combined, totals
from timeline import add_time, build_legacy, consume_day, record, series, Timelines


def stamp(iso):
    return datetime.fromisoformat(iso).timestamp()


class TimelineTest(unittest.TestCase):
    def test_daylight_and_midnight(self):
        days = {}
        add_time(days, stamp('2026-03-08T00:00:00-05:00'), stamp('2026-03-09T00:00:00-04:00'))
        add_time(days, stamp('2026-11-01T00:00:00-04:00'), stamp('2026-11-02T00:00:00-05:00'))
        self.assertEqual(days, {'2026-03-08': [0, 23*3600], '2026-11-01': [0, 25*3600]})

    def test_open_then_closed_no_duplicate_or_double_count(self):
        items = {}
        start = stamp('2026-01-01T04:58:00+00:00')
        record(items, '7', start, 'connected')
        for _ in range(2):
            data = series(items['7'], {}, [179], start+180, 10)
            self.assertEqual(data['days'], [['2025-12-31', 1, 120], ['2026-01-01', 0, 60]])
            self.assertEqual(data['timed'], 1)
        record(items, '7', start+180, 'disconnected')
        self.assertEqual(data, series(items['7'], {}, [], start+180, 10))

    def test_subseconds_carry_between_days_but_not_between_servers(self):
        prior = dict(days={'2026-01-02': [1, 10.75], '2026-01-01': [1, 4.75]}, timed=2)
        current = dict(days={'2026-01-02': [1, 5.75]}, timed=1)
        result = series(current, prior, [], 1800000000, 3)
        self.assertEqual(result['days'], [['2026-01-01', 1, 4], ['2026-01-02', 2, 16]])
        self.assertEqual(current['days']['2026-01-02'][1], 5.75)

    def test_undated_totals_are_never_apportioned(self):
        self.assertEqual(series({}, {}, [], 1700000000, 2000)['days'], [])
        records={'5':dict(client_unique_identifier='private',client_created=1,client_totalconnections=300)}
        data=build_legacy(records,[('2026-08-01 01:00:00','connected','5'),
                                  ('2026-08-01 02:30:00','disconnected','5'),
                                  ('2026-08-03 18:00:00','connected','5')])
        result=series({},data['private'],[],1800000000,300)
        self.assertEqual(result['days'],[['2026-07-31',1,5400],['2026-08-03',1,0]])
        self.assertEqual(result['timed'],1)
        self.assertNotIn('private',str(result))

    def test_incremental_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'tsserver_1_1.log'
            state=root/'days.json'
            def read():
                return totals(root,state,consume_day)['7']
            path.write_bytes(b"2026-08-01 01:00:00|INFO    |VirtualServer |1  |client connected 'test'(id:7)\n")
            self.assertEqual(read()['days'],{'2026-07-31':[1,0]})
            with path.open('ab') as stream:
                stream.write(b"2026-08-01 01:01:00|INFO    |VirtualServer |1  |client disconnected 'test'(id:7)\n")
            self.assertEqual(read()['days'],{'2026-07-31':[1,60]})
            self.assertEqual(read()['timed'],1)
            self.assertNotIn('test',state.read_text())

    def test_verified_links_and_archive_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=dict(nickname='same',firstConnected=1,lastSeen=5,measured=1,seconds=25,
                     connections=42,online=False,loginOnly=False)
            files=[]
            for name,data in [('legacy',{'linked':old,'offline':old}),('links',{'verified':'linked'}),
                              ('days',{'linked':dict(days={'2026-01-01':[2,25]},timed=1)})]:
                f=root/name
                f.write_text(json.dumps(data))
                files.append(f)
            t=Timelines()
            with patch('history.ARCHIVE',files[0]),patch('history.LINKS',files[1]),patch('timeline.LEGACY_DAYS',files[2]), \
                    patch('timeline.totals',return_value={'2':dict(days={'2026-12-20':[1,40]},timed=1)}):
                ref=None
                for _ in range(2):
                    p={'one':{},'two':{}}
                    rows=combined([(2,'same',1,5,5,'verified'),(4,'same',5,6,4,'different')],{}, {},
                                  {'2':'one','4':'two'},timelines=t,profiles=p,now=1800000000)
                    self.assertEqual(p['one']['timeline']['days'],[['2026-01-01',2,25],['2026-12-20',1,40]])
                    self.assertEqual(p['one']['timeline']['total'],43)
                    self.assertEqual(p['two']['timeline']['days'],[])
                    self.assertTrue(p[rows[2]['profile']]['archiveOnly'])
                    if ref:self.assertEqual(ref,rows[2]['profile'])
                    ref=rows[2]['profile']
                    self.assertNotIn('verified',str(p)+str(rows))
                    self.assertNotIn('timeline',str(rows))
