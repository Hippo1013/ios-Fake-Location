import math
import unittest
from run import bd09Towgs84
from util.map_coordinates import wgs84_to_gcj02, gcj02_to_bd09


class MapCoordinatesTests(unittest.TestCase):
    def test_outside_china_keeps_wgs84(self):
        self.assertEqual(wgs84_to_gcj02(51.5, -0.1), (51.5, -0.1))

    def test_beijing_known_gcj_reference(self):
        lat, lng = wgs84_to_gcj02(39.908823, 116.397470)
        self.assertAlmostEqual(lat, 39.9102265, places=6)
        self.assertAlmostEqual(lng, 116.4037136, places=6)

    def test_route_round_trip_under_three_metres(self):
        for lat, lng in [(30.307, 120.072), (39.915, 116.404), (22.55, 114.05)]:
            with self.subTest(lat=lat, lng=lng):
                wgs = bd09Towgs84(dict(lat=lat, lng=lng))
                actual = gcj02_to_bd09(*wgs84_to_gcj02(wgs['lat'], wgs['lng']))
                metres = math.hypot((actual[0]-lat)*111320, (actual[1]-lng)*111320*math.cos(math.radians(lat)))
                self.assertLess(metres, 3)

    def test_reject_invalid(self):
        for point in [(float('nan'), 0), (0, float('inf')), (91, 0), (0, 181)]:
            with self.assertRaises(ValueError):
                wgs84_to_gcj02(*point)
