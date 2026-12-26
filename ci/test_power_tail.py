# SPDX-License-Identifier: GPL-2.0-only
import unittest
from unittest.mock import patch
import io
import csv

if __package__:
    from .device import power_tail as tail
else:
    from device import power_tail as tail


class PowerTail(unittest.TestCase):
    def test_units(self):
        for units, scale in [('mA-mV', 1), ('uA-uV', 1000)]:
            for sign in (-1, 1):
                self.assertEqual(tail.watts('Discharging', sign*3000*scale, 4000*scale, units), 12)
            self.assertIsNone(tail.watts('Charging', 200, 4000, units))
        self.assertIsNone(tail.watts('Discharging', 200, 4000, None))
        self.assertIsNone(tail.watts('Discharging', None, 4000, 'mA-mV'))
        self.assertIsNone(tail.watts('Discharging', 200, 4000, 'uA-uV'))

    def test_residency(self):
        old = {100: 5, 200: 10}
        self.assertEqual(tail.interval(old, {100: 8, 200: 11}), (125, 25))
        for bad in [{}, old, {100: 9}, {100: 4, 200: 12}]:
            self.assertEqual(tail.interval(old, bad), (None, None))

    def test_windows_without_device_access(self):
        data = io.StringIO()
        with patch.object(tail.Path, 'glob', return_value=[]), patch.object(tail, 'read', return_value=''), \
             patch.object(tail.time, 'monotonic', side_effect=[0, 0, 0, 10, 10, 15, 15, 35]), \
             patch.object(tail.time, 'sleep'), patch.object(tail.sys, 'argv', ['power_tail']), \
             patch.object(tail.sys, 'stdout', data), patch.object(tail.sys, 'stderr', io.StringIO()):
            tail.main()
        rows = list(csv.DictReader(io.StringIO(data.getvalue())))
        self.assertEqual([r['phase'] for r in rows], ['baseline', 'swipe', 'recovery', 'recovery'])
        self.assertTrue(all(not r['battery_w'] for r in rows))
