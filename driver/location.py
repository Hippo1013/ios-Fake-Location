from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation


def set_location(dvt, lat: float, lng: float):
    LocationSimulation(dvt).set(lat, lng)


def clear_location(dvt):
    LocationSimulation(dvt).clear()
