"""FarmPulse sensor simulator.

Acts as several greenhouse sensors. Every few seconds each sensor publishes its
temperature and soil moisture to AWS IoT Core over MQTT (TLS, X.509 certificate).

    python simulator/simulator.py                       # 3 sensors, every 5 s, forever
    python simulator/simulator.py --spike greenhouse-1  # push one sensor too hot for 30 s

The certificate files and endpoint come from simulator/certs/, written by infra/deploy.sh.
"""
import argparse
import json
import random
import ssl
import time
from pathlib import Path

import paho.mqtt.client as mqtt

CERTS = Path(__file__).parent / "certs"
TOPIC = "farmpulse/sensors/{sensor_id}"


class Sensor:
    """A sensor whose readings drift slowly around a normal value."""

    def __init__(self, sensor_id, temperature=24.0, moisture=45.0):
        self.sensor_id = sensor_id
        self.temperature = temperature
        self.moisture = moisture

    def read(self, spike=False):
        self.temperature += random.uniform(-0.3, 0.3)
        self.moisture += random.uniform(-0.5, 0.5)
        # Pull back toward normal so values stay realistic over a long run.
        self.temperature += (24.0 - self.temperature) * 0.05
        self.moisture += (45.0 - self.moisture) * 0.05
        temperature = self.temperature + (14.0 if spike else 0.0)
        return {
            "sensorId": self.sensor_id,
            "temperature": round(temperature, 2),
            "soilMoisture": round(self.moisture, 2),
            "sentTs": int(time.time() * 1000),
        }


def connect(client_id):
    """Open a TLS MQTT connection to this account's IoT Core endpoint."""
    endpoint = (CERTS / "endpoint.txt").read_text().strip()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    client.tls_set(
        ca_certs=str(CERTS / "AmazonRootCA1.pem"),
        certfile=str(CERTS / "device.pem.crt"),
        keyfile=str(CERTS / "private.pem.key"),
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )
    client.connect(endpoint, 8883)
    client.loop_start()
    return client


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sensors", type=int, default=3, help="number of sensors (default 3)")
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between readings (default 5)")
    parser.add_argument("--count", type=int, default=0, help="stop after this many rounds (0 = forever)")
    parser.add_argument("--spike", metavar="SENSOR_ID", help="make this sensor too hot")
    parser.add_argument("--spike-seconds", type=float, default=30.0, help="how long the spike lasts (default 30)")
    args = parser.parse_args()

    sensors = [Sensor(f"greenhouse-{i + 1}") for i in range(args.sensors)]
    client = connect("farmpulse-simulator")
    print(f"Connected. Publishing {len(sensors)} sensors every {args.interval:g} s. Ctrl+C to stop.")

    spike_until = time.time() + args.spike_seconds if args.spike else 0
    rounds = 0
    try:
        while not args.count or rounds < args.count:
            for sensor in sensors:
                spiking = sensor.sensor_id == args.spike and time.time() < spike_until
                reading = sensor.read(spike=spiking)
                client.publish(TOPIC.format(sensor_id=sensor.sensor_id), json.dumps(reading), qos=1).wait_for_publish()
                flag = "  <- spike" if spiking else ""
                print(f"{time.strftime('%H:%M:%S')}  {reading['sensorId']:<13} "
                      f"temp {reading['temperature']:5.1f} C   moisture {reading['soilMoisture']:5.1f} %{flag}")
            rounds += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
