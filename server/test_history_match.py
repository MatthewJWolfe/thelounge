import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import history
from history_match import scan,match


class IndependentHistory(unittest.TestCase):
    def setUp(self):
        self.key=b'synthetic test identity for a returning voice client/'*2
        self.current=base64.b64encode(hashlib.sha256(self.key).digest()).decode()
        self.old=base64.b64encode(hashlib.sha1(self.key).digest()).decode()
        self.entry=dict(client_type='0',clid='12',client_database_id='7',
                        client_unique_identifier=self.current)
        self.detail=dict(self.entry,client_public_key_raw=self.key.decode().replace('/',r'\/'))

    def test_no_groups_and_restart(self):
        queries=[]
        def run(cmd):
            queries.append(cmd)
            return {'clientlist -uid':[self.entry],'clientinfo clid=12':[self.detail]}[cmd]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'links.json'
            archive=Path(d)/'legacy.json'
            prior=dict(firstConnected=1,connections=3,seconds=9,measured=2,lastSeen=10,loginOnly=False)
            archive.write_text(json.dumps({self.old:prior}))
            scan(run,{self.old},{},set(),path)
            links=json.loads(path.read_text())
            self.assertEqual(links,{self.current:self.old})
            scan(run,{self.old},links,set(),path)
            self.assertEqual(queries,['clientlist -uid','clientinfo clid=12','clientlist -uid'])
            with patch.object(history,'ARCHIVE',archive),patch.object(history,'LINKS',path):
                rows=history.combined([(99,'Renamed',1,50,50,self.current)],{}, {'99':[3]})
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0]['connections'],4)
                self.assertEqual(rows[0]['firstConnected'],1)
                self.assertEqual(rows[0]['seconds'],12)
                self.assertNotIn(self.current,str(rows))
                self.assertNotIn(self.old,str(rows))

    def test_unverified(self):
        for change in [dict(client_database_id='8'),dict(client_unique_identifier='other'),
                       dict(client_public_key_raw=''),dict(client_public_key_raw='x'*80)]:
            self.assertIsNone(match(self.entry,dict(self.detail,**change),{self.old}))
        self.assertIsNone(match(self.entry,self.detail,set()))
        self.assertIsNone(match(dict(self.entry,client_type='1'),self.detail,{self.old}))
