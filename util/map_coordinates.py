"""Local WGS-84 to GCJ-02 display conversion; never changes device coordinates."""
import math


def wgs84_to_gcj02(lat, lng):
    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError('Invalid WGS-84 coordinate')
    if not (72.004 <= lng <= 137.8347 and 0.8293 <= lat <= 55.8271):
        return lat, lng
    x, y = lng - 105, lat - 35
    pi = math.pi
    a, ee = 6378245.0, 0.00669342162296594323
    dlat = -100 + 2*x + 3*y + .2*y*y + .1*x*y + .2*math.sqrt(abs(x))
    dlng = 300 + x + 2*y + .1*x*x + .1*x*y + .1*math.sqrt(abs(x))
    wave = (20*math.sin(6*x*pi) + 20*math.sin(2*x*pi))*2/3
    dlat += wave + (20*math.sin(y*pi)+40*math.sin(y*pi/3))*2/3
    dlat += (160*math.sin(y*pi/12)+320*math.sin(y*pi/30))*2/3
    dlng += wave + (20*math.sin(x*pi)+40*math.sin(x*pi/3))*2/3
    dlng += (150*math.sin(x*pi/12)+300*math.sin(x*pi/30))*2/3
    rad = math.radians(lat)
    magic = 1-ee*math.sin(rad)**2
    return (lat+dlat*180/(a*(1-ee)/(magic*math.sqrt(magic))*pi),
            lng+dlng*180/(a/math.sqrt(magic)*math.cos(rad)*pi))


def gcj02_to_bd09(lat, lng):
    xpi = math.pi * 3000 / 180
    z = math.hypot(lng, lat) + .00002 * math.sin(lat*xpi)
    theta = math.atan2(lat, lng) + .000003 * math.cos(lng*xpi)
    return z*math.sin(theta)+.006, z*math.cos(theta)+.0065
