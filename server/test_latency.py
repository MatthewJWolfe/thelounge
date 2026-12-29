"""Offline tests. All echo commands and round-trip times are simulated."""
import asyncio
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch

import latency


SESSION, OTHER = 'a' * 32, 'b' * 32
IP = '93.184.216.34'


class AddressTests(unittest.TestCase):
    def test_public_literals_only(self):
        self.assertEqual(latency.public_address(IP), IP)
        self.assertEqual(latency.public_address('::ffff:' + IP), IP)
        self.assertEqual(latency.public_address('2606:4700:4700:0::1111'), '2606:4700:4700::1111')
        for value in (None, '', 'host.example', '127.0.0.1', '10.1.2.3', '100.64.0.1',
                      '169.254.169.254', '192.0.2.1', '224.0.0.1', '255.255.255.255',
                      '::1', '::ffff:192.168.0.1', 'fe80::1', 'fd00::1', 'ff02::1',
                      '2001:db8::1', '2002:a00:1::', '64:ff9b::a00:1',
                      '2606:4700:4700::1111%eth0', IP + ':9987', IP + ' -c 9'):
            with self.subTest(value=value):
                self.assertIsNone(latency.public_address(value))

    @patch('subprocess.run')
    def test_one_numeric_echo_and_unavailable_results(self, run):
        def complete(code, output):
            def fake(command, **options):
                stdout = output if options.get('text') else output.encode()
                return subprocess.CompletedProcess(command, code, stdout)
            run.side_effect = fake

        self.assertIsNone(latency.probe('127.0.0.1'))
        run.assert_not_called()
        complete(0, 'rtt min/avg/max/mdev = 12.345/12.345/12.345/0.000 ms\n')
        self.assertAlmostEqual(latency.probe(IP), 12.345)
        args = run.call_args.args[0]
        self.assertIn('-n', args)
        self.assertEqual(args[args.index('-c') + 1], '1')
        self.assertEqual(args[-1], IP)
        self.assertFalse(run.call_args.kwargs.get('shell'))
        complete(1, '100% packet loss')
        self.assertIsNone(latency.probe(IP))
        complete(0, 'unexpected reply')
        self.assertIsNone(latency.probe(IP))
        run.side_effect = subprocess.TimeoutExpired('ping', 2)
        self.assertIsNone(latency.probe(IP))


class MeterTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100
        self.sample = Mock(return_value=15)
        self.meter = latency.Meter(clock=lambda: self.now, sample=self.sample)
        self.meter.update({SESSION: IP})

    async def test_no_background_probes_or_probes_for_unknown_or_stale_sessions(self):
        self.assertIsNone(await self.meter.measure(OTHER))
        self.assertIsNone(await self.meter.measure(IP))
        self.now += 9
        self.assertIsNone(await self.meter.measure(SESSION))
        self.meter.update({SESSION: '169.254.169.254'})
        self.assertIsNone(await self.meter.measure(SESSION))
        self.sample.assert_not_called()

    async def test_visitors_share_one_probe_and_cache_timeouts(self):
        self.sample.side_effect = [15, None, 25]
        results = await asyncio.gather(*(self.meter.measure(SESSION) for _ in range(10)))
        self.assertEqual(results, [15] * 10)
        self.sample.assert_called_once_with(IP)
        for elapsed, expected in [(9, 15), (10, None), (19, None), (20, 20)]:
            self.now = 100 + elapsed
            self.meter.update({SESSION: IP})
            self.assertEqual(await self.meter.measure(SESSION), expected)
        self.assertEqual(self.sample.call_count, 3)

    async def test_same_network_shares_a_probe_but_other_networks_stay_independent(self):
        third, separate = 'c' * 32, '2606:4700:4700::1111'
        self.meter.update({SESSION: IP, OTHER: '::ffff:' + IP, third: separate})
        self.sample.side_effect = {IP: 15, separate: 44}.__getitem__
        readings = await asyncio.gather(*(self.meter.measure(s) for s in (SESSION, OTHER, third)))
        self.assertEqual(readings, [15, 15, 44])
        self.assertCountEqual([c.args[0] for c in self.sample.call_args_list], [IP, separate])

    async def test_median_of_five_recent_replies(self):
        self.sample.side_effect = [100, 5, 7, 9, 11, 13, 21]
        for expected in [100, 52.5, 7, 8, 9, 9]:
            self.meter.update({SESSION: IP})
            self.assertEqual(await self.meter.measure(SESSION), expected)
            self.now += 10
        self.now += 60
        self.meter.update({SESSION: IP})
        self.assertEqual(await self.meter.measure(SESSION), 21)

    async def test_address_cooldown_survives_reconnect_without_sharing_old_readings(self):
        self.sample.side_effect = [15, 30]
        self.assertEqual(await self.meter.measure(SESSION), 15)
        self.meter.update({})
        self.meter.update({OTHER: IP})
        self.assertIsNone(await self.meter.measure(SESSION))
        self.assertIsNone(await self.meter.measure(OTHER))
        self.sample.assert_called_once_with(IP)
        self.now += 11
        self.meter.update({OTHER: IP})
        self.assertEqual(await self.meter.measure(OTHER), 30)

    async def test_disconnect_during_probe_discards_result(self):
        started, release = asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()
        def blocking_probe(address):
            loop.call_soon_threadsafe(started.set)
            release.wait(timeout=2)
            return 17
        self.sample.side_effect = blocking_probe
        request = asyncio.create_task(self.meter.measure(SESSION))
        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            self.meter.update({})
        finally:
            release.set()
        self.assertIsNone(await request)
