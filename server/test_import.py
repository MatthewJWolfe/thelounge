import unittest
from import_history import build
from history import merge

class LegacyTest(unittest.TestCase):
    def test_returning_client(self):
        records={'4':dict(client_totalconnections='5',client_nickname='old',client_unique_identifier='abc',
                          client_created='1',client_lastconnected='100')}
        archive=build(records,[('1970-01-01 00:01:40','connected','4'),
                               ('1970-01-01 00:01:50','disconnected','4')])
        fresh=dict(nickname='new',connections=2,seconds=8,measured=2,lastSeen=120,
                   firstConnected=112,online=True,loginOnly=False)
        rows=[(3,fresh)]
        result=merge(rows,archive,{3:'abc'})
        self.assertEqual(result,[dict(fresh,firstConnected=1,connections=7,seconds=18,measured=3)])
        self.assertEqual(merge(rows,archive,{3:'abc'}),result)
        self.assertEqual(len(merge([(3,dict(fresh,nickname='old'))],archive,{})),2)
        self.assertEqual(archive['abc']['lastSeen'],110)
        self.assertNotIn('abc',str(result))
    def test_partial(self):
        rec=dict(client_totalconnections='2',client_nickname='one',client_unique_identifier='uid',
                 client_created='2',client_lastconnected='55')
        data=build({'1':rec,'2':dict(rec,client_totalconnections='0')},[('1970-01-01 00:00:56','disconnected','1')])
        self.assertEqual(len(data),1)
        self.assertIsNone(data['uid']['seconds'])
        self.assertEqual(data['uid']['lastSeen'],56)
