#!/usr/bin/env python3
"""OPTIONAL: Mini-WiFi (Mininet-WiFi) topology of two hospitals on wireless networks that both reach the ledger server.
NOT TESTED in the environment where this kit was written (Mininet-WiFi needs a Linux kernel with wireless simulation, i.e. your Ubuntu VM).
Install:  https://github.com/intrig-unicamp/mininet-wifi  (util/install.sh -Wlnfv), then run:  sudo python3 mininet_wifi_hospitals.py

Layout: Hospital A (AP + doctor + patient devices) and Hospital B (AP + doctor + patient devices) are joined through one switch to
the 'ledger' host, where  python3 server.py  (HOST=0.0.0.0) serves the ledger page and the Hardhat node runs.
From a station:  curl http://10.0.0.100:5000/api/status   - a doctor's device reaching the blockchain server over Wi-Fi.
"""
from mininet.log import setLogLevel, info
from mininet.node import Controller
from mn_wifi.cli import CLI
from mn_wifi.net import Mininet_wifi


def topology():
    net = Mininet_wifi(controller=Controller)
    info("*** nodes\n")
    ledger = net.addHost("ledger", ip="10.0.0.100/8")
    sw = net.addSwitch("s1")
    apA = net.addAccessPoint("apA", ssid="HospitalA", mode="g", channel="1", position="20,40,0")
    apB = net.addAccessPoint("apB", ssid="HospitalB", mode="g", channel="6", position="80,40,0")
    docA = net.addStation("docA", ip="10.0.0.11/8", position="18,45,0")
    patA = net.addStation("patA", ip="10.0.0.12/8", position="24,35,0")
    docB = net.addStation("docB", ip="10.0.0.21/8", position="82,45,0")
    patB = net.addStation("patB", ip="10.0.0.22/8", position="76,35,0")
    c0 = net.addController("c0")
    net.configureWifiNodes()
    info("*** links\n")
    net.addLink(apA, sw); net.addLink(apB, sw); net.addLink(ledger, sw)
    net.start()
    info("*** On the ledger host start:  HOST=0.0.0.0 python3 server.py &   (and the Hardhat node)\n")
    info("*** From a doctor device:  docA curl http://10.0.0.100:5000/api/status\n")
    CLI(net)
    net.stop()


if __name__ == "__main__":
    setLogLevel("info")
    topology()
