import unittest
import tempfile
from pathlib import Path
from history import summary,totals

def event(sec,action):
    return f"2026-12-21 23:10:{sec:02}.123456|INFO    |VirtualServer |1  |{action} 'abc'(id:7) reason 'left'\n".encode()

class HistoryTest(unittest.TestCase):
    def test_incremental(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            state=root/'state.json'
            p=root/'tsserver_1_1.log'
            p.write_bytes(event(0,'query client connected')+event(1,'client connected')+event(5,'client disconnected'))
            self.assertEqual(totals(root,state)['7']['seconds'],4)
            self.assertEqual(totals(root,state)['7']['count'],1)
            with p.open('ab') as f:
                f.write(event(7,'client connected')+event(9,'client disconnected'))
            stats=totals(root,state)
            self.assertEqual(stats['7']['seconds'],6)
            self.assertNotIn('abc',state.read_text())
            row=summary([(7,'new',3,1)],stats,{'7':[12]})[0]
            self.assertEqual(row['seconds'],18)
            self.assertEqual(row['measured'],3)
            self.assertTrue(row['online'])
    def test_no_invented_time(self):
        row=summary([(1,'query',0,0),(2,'offline',5,22)],{}, {})
        self.assertEqual(len(row),1)
        self.assertIsNone(row[0]['seconds'])
        self.assertTrue(row[0]['loginOnly'])
    def test_close(self):
        row=summary([(1,'voice',2,2)],{'1':dict(last=10,count=1,seconds=8)}, {})[0]
        self.assertFalse(row['online'])
        self.assertEqual(row['lastSeen'],10)
        self.assertEqual(row['measured'],1)
        self.assertEqual(set(row),{'online','lastSeen','loginOnly','nickname','connections','seconds','measured'})

if __name__=='__main__':
    unittest.main()
