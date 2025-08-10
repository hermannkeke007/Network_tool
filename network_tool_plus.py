import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import queue
import socket
import subprocess
import ipaddress
from concurrent.futures import ThreadPoolExecutor, as_completed
import platform
import urllib.request
import time
from datetime import datetime
import requests
import json
from typing import Dict, Any, Optional
from dataclasses import dataclass
import argparse

@dataclass
class LocationData:
    """Structure pour stocker les données de géolocalisation"""
    ip: str
    country: str = ""
    country_code: str = ""
    region: str = ""
    city: str = ""
    latitude: float = 0.0
    longitude: float = 0.0
    timezone: str = ""
    isp: str = ""
    organization: str = ""
    accuracy_radius: int = 0
    postal_code: str = ""

class IPGeolocator:
    """Classe principale pour la géolocalisation IP"""

    def __init__(self):
        self.apis = {
            'ipapi': self._get_ipapi_data,
            'ipinfo': self._get_ipinfo_data,
            'geoip': self._get_geoip_data,
            'ipgeolocation': self._get_ipgeolocation_data
        }

    def validate_ip(self, ip: str) -> bool:
        """Valide si l'adresse IP est publique"""
        try:
            ip_obj = ipaddress.ip_address(ip)
            return ip_obj.is_global
        except ValueError:
            return False

    def _get_ipapi_data(self, ip: str) -> Optional[LocationData]:
        """Récupère les données depuis ip-api.com (gratuit, limité)"""
        try:
            url = f"http://ip-api.com/json/{ip}?fields=status,message,country,countryCode,region,regionName,city,lat,lon,timezone,isp,org,query"
            response = requests.get(url, timeout=10)
            data = response.json()

            if data.get('status') == 'success':
                return LocationData(
                    ip=ip,
                    country=data.get('country', ''),
                    country_code=data.get('countryCode', ''),
                    region=data.get('regionName', ''),
                    city=data.get('city', ''),
                    latitude=float(data.get('lat', 0)),
                    longitude=float(data.get('lon', 0)),
                    timezone=data.get('timezone', ''),
                    isp=data.get('isp', ''),
                    organization=data.get('org', '')
                )
        except Exception as e:
            pass
        return None

    def _get_ipinfo_data(self, ip: str) -> Optional[LocationData]:
        """Récupère les données depuis ipinfo.io (gratuit, limité)"""
        try:
            url = f"https://ipinfo.io/{ip}/json"
            response = requests.get(url, timeout=10)
            data = response.json()

            if 'error' not in data:
                loc = data.get('loc', '0,0').split(',')
                return LocationData(
                    ip=ip,
                    country=data.get('country', ''),
                    region=data.get('region', ''),
                    city=data.get('city', ''),
                    latitude=float(loc[0]) if len(loc) > 0 else 0.0,
                    longitude=float(loc[1]) if len(loc) > 1 else 0.0,
                    timezone=data.get('timezone', ''),
                    organization=data.get('org', ''),
                    postal_code=data.get('postal', '')
                )
        except Exception as e:
            pass
        return None

    def _get_geoip_data(self, ip: str) -> Optional[LocationData]:
        """Récupère les données depuis freegeoip.app"""
        try:
            url = f"https://freegeoip.app/json/{ip}"
            response = requests.get(url, timeout=10)
            data = response.json()

            return LocationData(
                ip=ip,
                country=data.get('country_name', ''),
                country_code=data.get('country_code', ''),
                region=data.get('region_name', ''),
                city=data.get('city', ''),
                latitude=float(data.get('latitude', 0)),
                longitude=float(data.get('longitude', 0)),
                timezone=data.get('time_zone', ''),
                postal_code=data.get('zip_code', '')
            )
        except Exception as e:
            pass
        return None

    def _get_ipgeolocation_data(self, ip: str) -> Optional[LocationData]:
        """Récupère les données depuis ipgeolocation.io (nécessite clé API)"""
        try:
            url = f"https://api.ipgeolocation.io/ipgeo?ip={ip}"
            response = requests.get(url, timeout=10)
            data = response.json()

            if 'message' not in data:
                return LocationData(
                    ip=ip,
                    country=data.get('country_name', ''),
                    country_code=data.get('country_code2', ''),
                    region=data.get('state_prov', ''),
                    city=data.get('city', ''),
                    latitude=float(data.get('latitude', 0)),
                    longitude=float(data.get('longitude', 0)),
                    timezone=data.get('time_zone', {}).get('name', ''),
                    isp=data.get('isp', ''),
                    postal_code=data.get('zipcode', '')
                )
        except Exception as e:
            pass
        return None

    def get_location(self, ip: str, use_multiple_sources: bool = True) -> Dict[str, Any]:
        """
        Géolocalise une adresse IP en utilisant plusieurs sources
        """
        if not self.validate_ip(ip):
            return {
                'error': 'Adresse IP invalide ou privée',
                'ip': ip,
                'is_valid': False
            }

        results = {}
        consolidated = LocationData(ip=ip)

        if use_multiple_sources:
            for api_name, api_func in self.apis.items():
                try:
                    data = api_func(ip)
                    if data:
                        results[api_name] = data
                    else:
                        pass
                except Exception as e:
                    pass

                time.sleep(0.5)
        else:
            data = self._get_ipapi_data(ip)
            if data:
                results['ipapi'] = data

        if results:
            consolidated = self._consolidate_results(results)

        return {
            'ip': ip,
            'is_valid': True,
            'consolidated': consolidated,
            'sources': results,
            'confidence': self._calculate_confidence(results)
        }

    def _consolidate_results(self, results: Dict[str, LocationData]) -> LocationData:
        """Consolide les résultats de plusieurs sources"""
        if not results:
            return LocationData(ip="")

        first_result = list(results.values())[0]
        consolidated = LocationData(ip=first_result.ip)

        fields = ['country', 'country_code', 'region', 'city', 'timezone']

        for field in fields:
            values = [getattr(result, field) for result in results.values() if getattr(result, field)]
            if values:
                consolidated.__setattr__(field, max(set(values), key=values.count))

        lats = [result.latitude for result in results.values() if result.latitude != 0]
        lons = [result.longitude for result in results.values() if result.longitude != 0]

        if lats and lons:
            consolidated.latitude = sum(lats) / len(lats)
            consolidated.longitude = sum(lons) / len(lons)

        for result in results.values():
            if result.isp and not consolidated.isp:
                consolidated.isp = result.isp
            if result.organization and not consolidated.organization:
                consolidated.organization = result.organization

        return consolidated

    def _calculate_confidence(self, results: Dict[str, LocationData]) -> str:
        """Calcule un niveau de confiance basé sur la cohérence des résultats"""
        if len(results) < 2:
            return "Faible (une seule source)"

        cities = [result.city for result in results.values() if result.city]
        countries = [result.country for result in results.values() if result.country]

        city_consistency = len(set(cities)) == 1 if cities else False
        country_consistency = len(set(countries)) == 1 if countries else False

        if city_consistency and country_consistency:
            return "Élevée (sources cohérentes)"
        elif country_consistency:
            return "Moyenne (pays cohérent)"
        else:
            return "Faible (sources incohérentes)"


class NetworkToolGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("🌐 Outil Réseau Multi-Fonctions")
        self.root.geometry("900x700")
        self.root.configure(bg='#f0f0f0')

        self.style = ttk.Style()
        self.style.theme_use('clam')

        self.message_queue = queue.Queue()
        self.os_type = platform.system().lower()
        self.running_task = False

        self.ip_geolocator = IPGeolocator()

        self.setup_ui()
        self.check_queue()

    def setup_ui(self):
        """Configuration de l'interface utilisateur"""

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(6, weight=1)

        title_label = tk.Label(main_frame, text="🌐 Outil Réseau Multi-Fonctions",
                              font=('Arial', 16, 'bold'), bg='#f0f0f0', fg='#2c3e50')
        title_label.grid(row=0, column=0, columnspan=2, pady=(0, 20))

        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))

        # Onglets (removed create_complete_scan_tab())
        self.create_ping_tab()
        self.create_port_scan_tab()
        self.create_network_scan_tab()
        self.create_dns_tab()
        self.create_info_tab()
        self.create_traceroute_tab()
        self.create_ip_geolocation_tab()

        result_label = tk.Label(main_frame, text="📊 Résultats:",
                               font=('Arial', 12, 'bold'), bg='#f0f0f0')
        result_label.grid(row=5, column=0, sticky=tk.W, pady=(10, 5))

        self.result_text = scrolledtext.ScrolledText(main_frame, height=15, width=80,
                                                    font=('Consolas', 10))
        self.result_text.grid(row=6, column=0, columnspan=2, sticky=(tk.W, tk.E, tk.N, tk.S))

        control_frame = ttk.Frame(main_frame)
        control_frame.grid(row=7, column=0, columnspan=2, pady=(10, 0))

        self.stop_button = ttk.Button(control_frame, text="⏹️ Arrêter",
                                     command=self.stop_task, state='disabled')
        self.stop_button.pack(side=tk.LEFT, padx=(0, 10))

        clear_button = ttk.Button(control_frame, text="🗑️ Effacer",
                                 command=self.clear_results)
        clear_button.pack(side=tk.LEFT, padx=(0, 10))

        save_button = ttk.Button(control_frame, text="💾 Sauvegarder",
                               command=self.save_results)
        save_button.pack(side=tk.LEFT)

    # Removed create_complete_scan_tab method entirely

    def create_ping_tab(self):
        """Onglet Ping"""
        ping_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(ping_frame, text="🏓 Ping")

        ttk.Label(ping_frame, text="Hôte à ping:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.ping_host = ttk.Entry(ping_frame, width=30)
        self.ping_host.grid(row=0, column=1, padx=(10, 0), pady=5)

        ttk.Label(ping_frame, text="Nombre de paquets:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.ping_count = ttk.Spinbox(ping_frame, from_=1, to=10, value=4, width=10)
        self.ping_count.grid(row=1, column=1, sticky=tk.W, padx=(10, 0), pady=5)

        ttk.Button(ping_frame, text="🚀 Exécuter Ping",
                  command=self.run_ping).grid(row=2, column=0, columnspan=2, pady=20)

        example_label = tk.Label(ping_frame, text="💡 Exemples: google.com, 8.8.8.8, 192.168.1.1",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=3, column=0, columnspan=2, pady=10)

    def create_port_scan_tab(self):
        """Onglet Scan de Ports"""
        port_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(port_frame, text="🔍 Ports")

        ttk.Label(port_frame, text="Hôte cible:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.port_host = ttk.Entry(port_frame, width=30)
        self.port_host.grid(row=0, column=1, padx=(10, 0), pady=5)

        ttk.Label(port_frame, text="Ports:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.port_range = ttk.Entry(port_frame, width=30)
        self.port_range.grid(row=1, column=1, padx=(10, 0), pady=5)

        ttk.Label(port_frame, text="Timeout (sec):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.port_timeout = ttk.Spinbox(port_frame, from_=0.1, to=5.0, increment=0.1,
                                       value=0.5, width=10)
        self.port_timeout.grid(row=2, column=1, sticky=tk.W, padx=(10, 0), pady=5)

        ttk.Button(port_frame, text="🚀 Scanner Ports",
                  command=self.run_port_scan).grid(row=3, column=0, columnspan=2, pady=20)

        example_label = tk.Label(port_frame, text="💡 Exemples ports: 80,443,22 ou 1-1000",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=4, column=0, columnspan=2, pady=10)

    def create_network_scan_tab(self):
        """Onglet Scan de Réseau"""
        network_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(network_frame, text="🌐 Réseau")

        ttk.Label(network_frame, text="Réseau CIDR:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.network_range = ttk.Entry(network_frame, width=30)
        self.network_range.grid(row=0, column=1, padx=(10, 0), pady=5)

        ttk.Button(network_frame, text="🚀 Scanner Réseau",
                  command=self.run_network_scan).grid(row=1, column=0, columnspan=2, pady=20)

        example_label = tk.Label(network_frame, text="💡 Exemples: 192.168.1.0/24, 10.0.0.0/16",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=2, column=0, columnspan=2, pady=10)

    def create_dns_tab(self):
        """Onglet DNS"""
        dns_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(dns_frame, text="🔍 DNS")

        ttk.Label(dns_frame, text="Domaine:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.dns_domain = ttk.Entry(dns_frame, width=30)
        self.dns_domain.grid(row=0, column=1, padx=(10, 0), pady=5)

        ttk.Button(dns_frame, text="🚀 Résoudre DNS",
                  command=self.run_dns_lookup).grid(row=1, column=0, columnspan=2, pady=20)

        example_label = tk.Label(dns_frame, text="💡 Exemples: google.com, github.com",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=2, column=0, columnspan=2, pady=10)

    def create_info_tab(self):
        """Onglet Informations Réseau"""
        info_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(info_frame, text="🖥️ Infos")

        ttk.Button(info_frame, text="🚀 Obtenir Informations Réseau",
                  command=self.run_network_info).grid(row=0, column=0, pady=20)

        info_label = tk.Label(info_frame, text="Affiche les informations sur votre configuration réseau locale",
                             font=('Arial', 10), fg='#7f8c8d')
        info_label.grid(row=1, column=0, pady=10)

    def create_traceroute_tab(self):
        """Onglet Traceroute"""
        trace_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(trace_frame, text="🛤️ Traceroute")

        ttk.Label(trace_frame, text="Hôte de destination:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.trace_host = ttk.Entry(trace_frame, width=30)
        self.trace_host.grid(row=0, column=1, padx=(10, 0), pady=5)

        ttk.Button(trace_frame, text="🚀 Exécuter Traceroute",
                  command=self.run_traceroute).grid(row=1, column=0, columnspan=2, pady=20)

        example_label = tk.Label(trace_frame, text="💡 Exemples: google.com, 8.8.8.8",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=2, column=0, columnspan=2, pady=10)

    def create_ip_geolocation_tab(self):
        """New: Onglet Géolocalisation IP"""
        geo_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(geo_frame, text="📍 IP Géo")

        ttk.Label(geo_frame, text="Adresse IP publique:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.ip_geo_target = ttk.Entry(geo_frame, width=30)
        self.ip_geo_target.grid(row=0, column=1, padx=(10, 0), pady=5)

        self.use_multiple_sources = tk.BooleanVar(value=True)
        ttk.Checkbutton(geo_frame, text="Utiliser plusieurs sources (plus précis, plus lent)",
                        variable=self.use_multiple_sources).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=5)

        ttk.Button(geo_frame, text="🚀 Géolocaliser IP",
                  command=self.run_ip_geolocation).grid(row=2, column=0, columnspan=2, pady=20)

        example_label = tk.Label(geo_frame, text="💡 Exemples: 8.8.8.8, 203.0.113.45, (votre IP publique)",
                               font=('Arial', 9), fg='#7f8c8d')
        example_label.grid(row=3, column=0, columnspan=2, pady=10)

    def log_message(self, message):
        """Ajouter un message à la queue"""
        self.message_queue.put(message)

    def check_queue(self):
        """Vérifier la queue des messages"""
        try:
            while True:
                message = self.message_queue.get_nowait()
                self.result_text.insert(tk.END, message + "\n")
                self.result_text.see(tk.END)
                self.root.update_idletasks()
        except queue.Empty:
            pass

        self.root.after(100, self.check_queue)

    def set_task_running(self, running):
        """Gérer l'état des tâches"""
        self.running_task = running
        if running:
            self.stop_button.config(state='normal')
            # self.progress_bar.start(10) # Removed progress bar for general tasks to avoid issues
        else:
            self.stop_button.config(state='disabled')
            # self.progress_bar.stop() # Removed progress bar for general tasks to avoid issues
            # self.progress_label.config(text="") # Removed progress bar for general tasks to avoid issues

    def stop_task(self):
        """Arrêter la tâche en cours"""
        self.running_task = False
        self.log_message("❌ Tâche arrêtée par l'utilisateur")
        self.set_task_running(False)

    def clear_results(self):
        """Effacer les résultats"""
        self.result_text.delete(1.0, tk.END)

    def save_results(self):
        """Sauvegarder les résultats"""
        from tkinter import filedialog
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Fichiers texte", "*.txt"), ("Tous les fichiers", "*.*")]
        )
        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(self.result_text.get(1.0, tk.END))
                self.log_message(f"✅ Résultats sauvegardés dans {filename}")
            except Exception as e:
                messagebox.showerror("Erreur", f"Impossible de sauvegarder: {e}")

    def run_ping(self):
        """Exécuter le ping"""
        host = self.ping_host.get().strip()
        count = int(self.ping_count.get())

        if not host:
            messagebox.showwarning("Attention", "Veuillez entrer un hôte")
            return

        def ping_task():
            self.set_task_running(True)
            self.log_message(f"🏓 Ping de {host} ({count} paquets)...")

            try:
                if self.os_type == 'windows':
                    cmd = ['ping', '-n', str(count), host]
                else:
                    cmd = ['ping', '-c', str(count), host]

                result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)

                if result.returncode == 0:
                    self.log_message("✅ Ping réussi")
                    lines = result.stdout.split('\n')
                    for line in lines:
                        if 'time=' in line.lower() or 'temps=' in line.lower():
                            self.log_message(f"  📊 {line.strip()}")
                else:
                    self.log_message(f"❌ Ping échoué: {host} inaccessible")

            except subprocess.TimeoutExpired:
                self.log_message(f"❌ Timeout: {host} ne répond pas")
            except Exception as e:
                self.log_message(f"❌ Erreur: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=ping_task, daemon=True).start()

    def run_port_scan(self):
        """Exécuter le scan de ports"""
        host = self.port_host.get().strip()
        ports_str = self.port_range.get().strip()
        timeout = float(self.port_timeout.get())

        if not host or not ports_str:
            messagebox.showwarning("Attention", "Veuillez remplir tous les champs")
            return

        def port_scan_task():
            self.set_task_running(True)
            self.log_message(f"🔍 Scan des ports sur {host}...")

            try:
                if '-' in ports_str:
                    start, end = map(int, ports_str.split('-'))
                    ports = list(range(start, min(end + 1, start + 1000)))
                else:
                    ports = [int(p.strip()) for p in ports_str.split(',')]

                self.log_message(f"   Ports à scanner: {len(ports)}")
                open_ports = []

                def scan_single_port(port):
                    if not self.running_task:
                        return port, 'stopped'
                    try:
                        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                        sock.settimeout(timeout)
                        result = sock.connect_ex((host, port))
                        sock.close()
                        return port, 'open' if result == 0 else 'closed'
                    except Exception:
                        return port, 'error'

                with ThreadPoolExecutor(max_workers=50) as executor:
                    future_to_port = {executor.submit(scan_single_port, port): port for port in ports}

                    for future in as_completed(future_to_port):
                        if not self.running_task:
                            break
                        port, status = future.result()
                        if status == 'open':
                            open_ports.append(port)
                            self.log_message(f"  ✅ Port {port}: OUVERT")
                        elif status == 'stopped':
                            break

                if self.running_task:
                    open_ports.sort()
                    if not open_ports:
                        self.log_message("  ❌ Aucun port ouvert trouvé")
                    else:
                        self.log_message(f"\n📊 Résumé: {len(open_ports)} ports ouverts")

            except ValueError:
                self.log_message("❌ Format de ports invalide")
            except Exception as e:
                self.log_message(f"❌ Erreur: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=port_scan_task, daemon=True).start()

    def run_network_scan(self):
        """Exécuter le scan de réseau"""
        network_str = self.network_range.get().strip()

        if not network_str:
            messagebox.showwarning("Attention", "Veuillez entrer un réseau")
            return

        def network_scan_task():
            self.set_task_running(True)
            self.log_message(f"🌐 Scan du réseau {network_str}")

            try:
                network = ipaddress.ip_network(network_str, strict=False)
                total_hosts = sum(1 for _ in network.hosts())
                self.log_message(f"   Nombre d'hôtes à tester: {total_hosts}")

                active_hosts = []

                def ping_host_quick(ip_str):
                    if not self.running_task:
                        return None
                    try:
                        if self.os_type == 'windows':
                            cmd = ['ping', '-n', '1', '-w', '500', ip_str]
                        else:
                            cmd = ['ping', '-c', '1', '-W', '1', ip_str]

                        result = subprocess.run(cmd, capture_output=True, timeout=2)
                        if result.returncode == 0:
                            return ip_str
                    except:
                        pass
                    return None

                with ThreadPoolExecutor(max_workers=30) as executor:
                    futures = {executor.submit(ping_host_quick, str(ip)): str(ip)
                              for ip in network.hosts()}

                    completed = 0
                    for future in as_completed(futures):
                        if not self.running_task:
                            break
                        completed += 1
                        result = future.result()
                        if result:
                            active_hosts.append(result)
                            self.log_message(f"  ✅ {result} - ACTIF")

                        if completed % 10 == 0 or completed == total_hosts:
                            self.log_message(f"   Progression: {completed}/{total_hosts}")

                if self.running_task:
                    active_hosts.sort(key=lambda x: ipaddress.ip_address(x))
                    self.log_message(f"\n📊 Résumé: {len(active_hosts)} hôtes actifs trouvés")

            except ValueError as e:
                self.log_message(f"❌ Réseau invalide: {e}")
            except Exception as e:
                self.log_message(f"❌ Erreur: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=network_scan_task, daemon=True).start()

    def run_dns_lookup(self):
        """Exécuter la résolution DNS"""
        domain = self.dns_domain.get().strip()

        if not domain:
            messagebox.showwarning("Attention", "Veuillez entrer un domaine")
            return

        def dns_task():
            self.set_task_running(True)
            self.log_message(f"🔍 Résolution DNS pour {domain}...")

            try:
                try:
                    ipv4 = socket.gethostbyname(domain)
                    self.log_message(f"  📍 IPv4: {ipv4}")

                    try:
                        reverse = socket.gethostbyaddr(ipv4)
                        self.log_message(f"  🏷️  Nom: {reverse[0]}")
                    except socket.herror:
                        self.log_message("  ❌ Résolution inverse: Non trouvé")

                except socket.gaierror:
                    self.log_message("  ❌ IPv4: Non trouvé")

            except Exception as e:
                self.log_message(f"❌ Erreur DNS: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=dns_task, daemon=True).start()

    def run_network_info(self):
        """Obtenir les informations réseau"""
        def info_task():
            self.set_task_running(True)
            self.log_message("🖥️ Informations réseau locales:")

            try:
                hostname = socket.gethostname()
                self.log_message(f"  🏷️  Hostname: {hostname}")

                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s.connect(("8.8.8.8", 80))
                    local_ip = s.getsockname()[0]
                    s.close()
                    self.log_message(f"  🏠 IP locale: {local_ip}")
                except:
                    self.log_message("  ❌ IP locale: Non déterminée")

                try:
                    public_ip = urllib.request.urlopen('https://api.ipify.org', timeout=3).read().decode('utf8')
                    self.log_message(f"  🌐 IP publique: {public_ip}")
                except:
                    self.log_message("  ❌ IP publique: Non accessible")

            except Exception as e:
                self.log_message(f"❌ Erreur: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=info_task, daemon=True).start()

    def run_traceroute(self):
        """Exécuter le traceroute"""
        host = self.trace_host.get().strip()

        if not host:
            messagebox.showwarning("Attention", "Veuillez entrer un hôte")
            return

        def traceroute_task():
            self.set_task_running(True)
            self.log_message(f"🛤️ Traceroute vers {host}...")

            try:
                if self.os_type == 'windows':
                    cmd = ['tracert', '-h', '15', host]
                else:
                    cmd = ['traceroute', '-m', '15', host]

                process = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True)

                self.log_message("  Saut | IP/Hostname | Temps")
                self.log_message("  -----|-------------|------")

                hop = 1
                while self.running_task and hop <= 15:
                    line = process.stdout.readline()
                    if not line:
                        break

                    line = line.strip()
                    if line and not line.startswith('traceroute') and not line.startswith('Détermination'):
                        self.log_message(f"  {hop:2d}   | {line[:50]}")
                        hop += 1

                if process.poll() is None:
                    process.terminate()

            except Exception as e:
                self.log_message(f"❌ Erreur traceroute: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=traceroute_task, daemon=True).start()

    # Removed run_complete_scan method entirely

    def run_ip_geolocation(self):
        """Exécuter la géolocalisation IP"""
        ip_address = self.ip_geo_target.get().strip()
        use_multi = self.use_multiple_sources.get()

        if not ip_address:
            messagebox.showwarning("Attention", "Veuillez entrer une adresse IP.")
            return

        def geolocation_task():
            self.set_task_running(True)
            self.log_message(f"🔍 Géolocalisation de {ip_address} en cours...")

            try:
                result = self.ip_geolocator.get_location(ip_address, use_multi)

                if result.get('error'):
                    self.log_message(f"❌ Erreur: {result['error']}")
                    return

                consolidated = result['consolidated']
                self.log_message("\n" + "="*60)
                self.log_message(f"📍 GÉOLOCALISATION DE {result['ip']}")
                self.log_message("="*60)

                if consolidated.country:
                    self.log_message(f"🌍 Pays: {consolidated.country} ({consolidated.country_code})")
                if consolidated.region:
                    self.log_message(f"🏛️  Région: {consolidated.region}")
                if consolidated.city:
                    self.log_message(f"🏙️  Ville: {consolidated.city}")
                if consolidated.postal_code:
                    self.log_message(f"📮 Code postal: {consolidated.postal_code}")
                if consolidated.latitude and consolidated.longitude:
                    self.log_message(f"📐 Coordonnées: {consolidated.latitude:.6f}, {consolidated.longitude:.6f}")
                    self.log_message(f"🗺️  Google Maps: https://maps.google.com/?q={consolidated.latitude},{consolidated.longitude}")
                if consolidated.timezone:
                    self.log_message(f"🕐 Fuseau horaire: {consolidated.timezone}")
                if consolidated.isp:
                    self.log_message(f"🌐 Fournisseur: {consolidated.isp}")
                if consolidated.organization:
                    self.log_message(f"🏢 Organisation: {consolidated.organization}")

                self.log_message(f"\n🎯 Niveau de confiance: {result['confidence']}")
                self.log_message(f"📊 Sources consultées: {len(result['sources'])}")

                if len(result['sources']) > 0:
                    self.log_message("\n" + "-"*40)
                    self.log_message("DÉTAILS PAR SOURCE:")
                    self.log_message("-"*40)
                    for source, data in result['sources'].items():
                        self.log_message(f"\n{source.upper()}:")
                        if data.city and data.country:
                            self.log_message(f"  📍 {data.city}, {data.country}")
                        if data.latitude and data.longitude:
                            self.log_message(f"  📐 {data.latitude:.4f}, {data.longitude:.4f}")
                        if data.isp:
                            self.log_message(f"  🌐 ISP: {data.isp}")
                        if data.organization:
                            self.log_message(f"  🏢 Org: {data.organization}")
                        if data.timezone:
                            self.log_message(f"  🕐 Timezone: {data.timezone}")


            except Exception as e:
                self.log_message(f"❌ Erreur de géolocalisation: {str(e)}")
            finally:
                self.set_task_running(False)

        threading.Thread(target=geolocation_task, daemon=True).start()

def main():
    """Fonction principale"""
    root = tk.Tk()
    app = NetworkToolGUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()