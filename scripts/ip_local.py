import ipaddress
import socket
import subprocess
import sys


def candidate_addresses(hostname=socket.gethostname, resolve=socket.getaddrinfo):
    # direcciones ipv4 de este PC que no son locales ni de enlace automatico
    try:
        found = {item[4][0] for item in resolve(hostname(), None, socket.AF_INET)}
    except OSError:
        found = set()
    addresses = []
    for text in found:
        address = ipaddress.ip_address(text)
        if not (address.is_loopback or address.is_link_local or address.is_unspecified):
            addresses.append(address)
    return addresses


def hostname_addresses(run=subprocess.run):
    # en ubuntu el nombre del equipo suele resolver a 127.0.1.1, hostname -I entrega las direcciones reales
    try:
        result = run(["hostname", "-I"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    addresses = []
    for text in result.stdout.split():
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            continue
        if address.version == 4 and not (address.is_loopback or address.is_link_local or address.is_unspecified):
            addresses.append(address)
    return addresses


def local_addresses(system=None, by_name=candidate_addresses, by_command=hostname_addresses):
    found = by_name()
    if not found and (system or sys.platform).startswith("linux"):
        found = by_command()
    return found


def private_first(addresses):
    # las de una red local comun, 192.168, 10 y 172.16 a 31, van primero, las 192.168 antes que las demas
    def rank(address):
        text = str(address)
        if text.startswith("192.168."):
            return 0
        return 1 if address.is_private else 2

    return [str(address) for address in sorted(addresses, key=lambda a: (rank(a), int(a)))]


def main(argv=None):
    for text in private_first(local_addresses()):
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
