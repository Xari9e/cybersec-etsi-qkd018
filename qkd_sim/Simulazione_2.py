#!/usr/bin/env python3
"""
Simulatore Grafico Realistico di Rete QKD ETSI (GS QKD 002 -> GS QKD 018)
Zero dipendenze esterne: utilizza solo la libreria standard Python 3 + tkinter.
"""

import base64
import json
import math
import os
import random
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
import tkinter as tk
from tkinter import ttk


# =============================================================================
# 1. MOTORE FISICO E MODELLO DI RETE ETSI QKD (002 -> 018)
# =============================================================================

def binary_entropy(e: float) -> float:
    """Entropia binaria di Shannon h(e) usata nelle security proofs (GS QKD 005)."""
    if e <= 0.0 or e >= 1.0:
        return 0.0
    return -e * math.log2(e) - (1.0 - e) * math.log2(1.0 - e)


@dataclass
class QKDNode:
    node_id: str
    name: str
    domain: str               # "A" o "B"
    vendor: str               # Per evidenziare interoperabilità multi-vendor (018)
    x: float                  # Coordinate logiche su griglia 900x660
    y: float
    qkdn_uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    key_pool_kbit: float = 180.0
    max_pool_kbit: float = 400.0
    module_tamper_ok: bool = True   # GS QKD 008 security status


@dataclass
class QKDLink:
    link_id: str
    node_u: str
    node_v: str
    distance_km: float
    is_interdomain: bool = False
    qkdl_uuid: str = field(default_factory=lambda: str(uuid.uuid4()))
    # Parametri fisici GS QKD 011 / 012 (fibra SMF-28 @ 1550 nm)
    attenuation_db_per_km: float = 0.20
    extra_loss_db: float = 1.5
    pulse_rate_hz: float = 50e6       # 50 MHz
    mu: float = 0.5                   # Numero medio fotoni per impulso (decoy/BB84)
    det_efficiency: float = 0.15      # Efficienza SPAD/SNSPD (GS QKD 011)
    p_dark: float = 1.2e-6            # Probabilità dark count per gate
    e_opt: float = 0.012              # Disallineamento ottico intrinseco (~1.2%)
    # Stato dinamico / guasti / attacchi
    eve_active: bool = False
    eve_intercept_ratio: float = 0.58  # Frazione impulsi intercettati da Eve
    fiber_cut: bool = False
    qber: float = 0.014
    skr_kbps: float = 120.0
    status: str = "ACTIVE"            # ACTIVE, DEGRADED, ALARM_QBER, DOWN_FIBER
    qber_history: deque = field(default_factory=lambda: deque(maxlen=90))
    skr_history: deque = field(default_factory=lambda: deque(maxlen=90))

    def step_physics(self) -> None:
        """Calcola QBER e Secret Key Rate (GS QKD 005 / 011 / 012) con rumore realistico."""
        if self.fiber_cut:
            self.qber = 0.50
            self.skr_kbps = 0.0
            self.status = "DOWN_FIBER"
        else:
            total_loss_db = self.distance_km * self.attenuation_db_per_km + self.extra_loss_db
            eta_ch = 10.0 ** (-total_loss_db / 10.0)
            signal_prob = self.mu * eta_ch * self.det_efficiency
            q_mu = signal_prob + self.p_dark

            # QBER intrinseco + dark counts + eventuale attacco Intercept-Resend di Eve
            jitter = random.gauss(0.0, 0.0012)
            base_qber = (0.5 * self.p_dark + self.e_opt * signal_prob) / max(q_mu, 1e-12)
            eve_qber = (0.25 * self.eve_intercept_ratio) if self.eve_active else 0.0
            self.qber = min(0.50, max(0.004, base_qber + eve_qber + jitter))

            # Secret Key Rate asintotico BB84 (Shor-Preskill, f_EC = 1.16, sifting = 0.5)
            f_ec = 1.16
            secret_fraction = 1.0 - (1.0 + f_ec) * binary_entropy(self.qber)
            if self.qber >= 0.11 or secret_fraction <= 0.0:
                self.skr_kbps = 0.0
                self.status = "ALARM_QBER"
            else:
                raw_bps = 0.5 * self.pulse_rate_hz * q_mu * secret_fraction
                self.skr_kbps = max(0.0, raw_bps / 1000.0)
                self.status = "DEGRADED" if self.qber > 0.075 or self.skr_kbps < 8.0 else "ACTIVE"

        self.qber_history.append(self.qber * 100.0)
        self.skr_history.append(self.skr_kbps)


@dataclass
class AnimatedPacket:
    x1: float
    y1: float
    x2: float
    y2: float
    color: str
    label: str = ""
    radius: float = 4.5
    t: float = 0.0
    speed: float = 0.035
    glow: bool = True


# =============================================================================
# 2. SCHEDE DIDATTICHE PER LA PRESENTAZIONE (ETSI GS QKD 002 -> 018)
# =============================================================================

USE_CASES = {
    "VPN IPsec Inter-Data Center": {
        "key_size_bits": 256,
        "refresh_sec": 4.0,
        "min_skr_kbps": 10.0,
        "desc": "Tunnel IPsec AES-256-GCM tra DC Roma e DC Milano con re-keying quantistico continuo."
    },
    "Backbone Bancario (OTP / Alto SLA)": {
        "key_size_bits": 512,
        "refresh_sec": 2.5,
        "min_skr_kbps": 25.0,
        "desc": "Sincronizzazione transazioni critiche ad alta frequenza di rotazione chiavi."
    },
    "Infrastruttura Critica / Difesa": {
        "key_size_bits": 256,
        "refresh_sec": 3.0,
        "min_skr_kbps": 15.0,
        "desc": "Protezione long-term contro attacchi 'Harvest Now, Decrypt Later' (HNDL)."
    },
}

STANDARD_NOTES = {
    "ALL": (
        "VISTA COMPLETA: DALLO STRATO FISICO ALL'ORCHESTRAZIONE (002 -> 018)\n\n"
        "Una rete QKD reale non è solo ottica quantistica: per integrarsi nelle reti telecom "
        "ETSI ha definito una pila di interfacce standardizzate.\n\n"
        "• In basso (003/005/008/011/012): fotoni su fibra generano bit grezzi e provano "
        "matematicamente l'assenza di intercettazione (QBER < 11%).\n"
        "• Al centro-basso (004/014): i Key Management Entities (KME) forniscono chiavi "
        "pronte alle applicazioni (SAE) via REST o sessione.\n"
        "• Al centro (015): ogni SDN Controller controlla i nodi del proprio dominio/vendor.\n"
        "• In cima (018): l'SDN Orchestrator astrae i domini eterogenei, crea Virtual Link "
        "end-to-end e devia automaticamente il traffico in caso di attacco o taglio fibra."
    ),
    "002": (
        "ETSI GS QKD 002 — Use Cases\n\n"
        "Definisce i requisiti operativi e gli scenari reali di impiego della QKD:\n"
        "• Protezione di collegamenti punto-punto e dorsali metropolitane/nazionali.\n"
        "• Integrazione con cifratori di rete (IPsec, MACsec, cifratura ottica Layer 1).\n"
        "• Architetture con Trusted Relay Nodes per superare il limite fisico di distanza "
        "della fibra ottica (~80-120 km per singola tratta).\n\n"
        "Nel simulatore: cambia lo scenario in basso per modificare i requisiti SLA e "
        "la velocità di consumo chiavi."
    ),
    "PHYS": (
        "ETSI GR 003 / GS 005 / 008 / 011 / 012 — Strato Fisico e Sicurezza\n\n"
        "• GR 003: Componenti interni del modulo QKD (sorgente, rivelatori, post-processing).\n"
        "• GS 005: Security Proofs (qui BB84 con soglia QBER ~11% oltre cui SKR = 0).\n"
        "• GS 008: Requisiti di sicurezza fisica del modulo (anti-tampering).\n"
        "• GS 011: Caratterizzazione componenti ottici (efficienza rivelatori, dark counts).\n"
        "• GS 012: Parametri del canale di comunicazione in fibra (attenuazione dB/km).\n\n"
        "Prova dal vivo: muovi lo slider 'Distanza Fibra L1' o attiva 'Attacco Eve' e "
        "osserva il grafico QBER/SKR nella scheda Telemetria!"
    ),
    "004_014": (
        "ETSI GS QKD 004 & GS QKD 014 — Interfacce di Consegna Chiavi (KME <-> SAE)\n\n"
        "Disaccoppiano le applicazioni crittografiche (SAE) dall'hardware quantistico:\n"
        "• GS QKD 014 (REST/HTTPS + JSON): stateless, ideale per router/VPN moderni.\n"
        "  Master SAE chiama GET /enc_keys -> riceve {key_ID, key}; Slave SAE chiama "
        "GET /dec_keys?key_ID=... e ottiene la chiave identica.\n"
        "• GS QKD 004 (Session API): orientata allo stream (OPEN_CONNECT, GET_KEY, CLOSE) "
        "con parametri QoS (KSID, key_chunk_size, TTL).\n\n"
        "Su tratte multi-hop, i KME eseguono Key Relay cifrando la chiave E2E in OTP (XOR) "
        "hop-by-hop attraverso i nodi fidati (Firenze o Bologna)."
    ),
    "015": (
        "ETSI GS QKD 015 — Control Interface for Software Defined Networks\n\n"
        "Specifica il modello dati YANG (etsi-qkd-sdn-node) tra ciascun nodo SD-QKD "
        "e il proprio SDN Controller di dominio (interfacce NETCONF/RESTCONF).\n\n"
        "Cosa scambia in tempo reale:\n"
        "• Telemetria del link fisico: qkdl_id, qkdl_status, perf_qber, perf_skr.\n"
        "• Configurazione delle interfacce quantistiche (qkdi_id) e instradamento "
        "delle chiavi nei nodi fidati all'interno del singolo dominio.\n\n"
        "Limite risolto da 018: il Controller 015 vede solo il proprio dominio/vendor."
    ),
    "018": (
        "ETSI GS QKD 018 — Orchestration Interface for Software Defined Networks\n\n"
        "È il cuore della presentazione: definisce l'interfaccia YANG northbound tra "
        "gli SDN Controller (di domini o vendor diversi) e l'SDN Orchestrator.\n\n"
        "Funzioni chiave (modello etsi-qkd-sdn-orchestrator):\n"
        "1. Astrazione topologica: i controller espongono nodi (sdqkd_nodes / qkdn_id) "
        "e capacità aggregate, nascondendo i dettagli ottici interni.\n"
        "2. Virtual Link (vlink): l'orchestrator calcola e istanzia collegamenti virtuali "
        "end-to-end multi-dominio (Roma -> Milano) rispettando i QoS (SKR minimo, TTL).\n"
        "3. Resilienza automatica: su allarme 015 (Attacco Eve o Taglio Fibra), lo 018 "
        "ricalcola il percorso ottimo (Dijkstra su SKR) e ripristina il servizio senza "
        "interrompere le applicazioni SAE."
    ),
}


# =============================================================================
# 3. APPLICAZIONE GRAFICA PRINCIPALE
# =============================================================================

class QKDSimulatorApp:
    # Palette Dark Moderno (ottimizzata per proiettori e schermi HD)
    BG = "#0B1120"
    PANEL = "#111827"
    CARD = "#162033"
    BORDER = "#24324A"
    TEXT = "#F1F5F9"
    MUTED = "#94A3B8"
    C_018 = "#38BDF8"    # Cyan — GS QKD 018 Orchestrator
    C_015 = "#A78BFA"    # Viola — GS QKD 015 SDN Controller
    C_014 = "#34D399"    # Smeraldo — GS QKD 004/014 Key Delivery
    C_PHYS = "#FBBF24"   # Ambra — Strato Fisico 003-012
    C_ERR = "#F87171"    # Rosso — Allarme Eve / Taglio Fibra
    C_DOM_A = "#14223B"
    C_DOM_B = "#1D1936"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Simulatore Rete QKD ETSI (GS QKD 002 -> GS QKD 018)")
        self.root.configure(bg=self.BG)
        self.root.geometry("1340x810")
        self.root.minsize(1120, 700)

        # Stato simulazione
        self.running = True
        self.focus_layer = "ALL"
        self.api_mode = tk.StringVar(value="014")
        self.use_case_var = tk.StringVar(value="VPN IPsec Inter-Data Center")
        self.inspected_link_id = tk.StringVar(value="L1")
        self.tick_count = 0
        self.last_key_time = time.time()
        self.total_keys_delivered = 0
        self.vlink_id = str(uuid.uuid4())[:13]
        self.ksid = str(uuid.uuid4())[:13]
        self.active_path: list[str] = ["A", "B", "D"]
        self.service_state = "OPERATIONAL"  # OPERATIONAL, REROUTED, OUTAGE
        self.packets: list[AnimatedPacket] = []
        self.photon_phase = 0.0

        self._init_topology()
        self._configure_ttk_styles()
        self._build_ui()

        # Primo passo fisico + log iniziale
        for lnk in self.links.values():
            for _ in range(18):
                lnk.step_physics()
        self._emit_018_payload("INITIAL_PROVISIONING")
        self._update_standard_note()
        self._schedule_tick()

    def _init_topology(self) -> None:
        """Topologia multi-dominio (Dominio A: Vendor X, Dominio B: Vendor Y)."""
        self.nodes: dict[str, QKDNode] = {
            "A": QKDNode("A", "Roma (KME-A)", "A", "Vendor-X", 115, 515, key_pool_kbit=240.0),
            "B": QKDNode("B", "Firenze (KME-B)", "A", "Vendor-X", 350, 445, key_pool_kbit=220.0),
            "C": QKDNode("C", "Bologna (KME-C)", "B", "Vendor-Y", 550, 580, key_pool_kbit=210.0),
            "D": QKDNode("D", "Milano (KME-D)", "B", "Vendor-Y", 785, 515, key_pool_kbit=240.0),
        }
        self.links: dict[str, QKDLink] = {
            "L1": QKDLink("L1", "A", "B", distance_km=42.0, is_interdomain=False),
            "L2": QKDLink("L2", "B", "D", distance_km=52.0, is_interdomain=True),
            "L3": QKDLink("L3", "A", "C", distance_km=64.0, is_interdomain=True),
            "L4": QKDLink("L4", "C", "D", distance_km=48.0, is_interdomain=False),
            "L5": QKDLink("L5", "B", "C", distance_km=36.0, is_interdomain=True),
        }

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TNotebook", background=self.PANEL, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=self.CARD,
            foreground=self.MUTED,
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", "#1E293B")],
            foreground=[("selected", self.C_018)],
        )
        style.configure(
            "TCombobox",
            fieldbackground=self.CARD,
            background=self.CARD,
            foreground=self.TEXT,
            arrowcolor=self.C_018,
        )

    # -------------------------------------------------------------------------
    # COSTRUZIONE INTERFACCIA
    # -------------------------------------------------------------------------

    def _build_ui(self) -> None:
        # 1) Barra superiore: Titolo + Pulsanti Spotlight per la presentazione
        top = tk.Frame(self.root, bg=self.PANEL, height=54, bd=0)
        top.pack(fill=tk.X, side=tk.TOP)
        top.pack_propagate(False)

        tk.Label(
            top,
            text="ETSI QKD NETWORK SIMULATOR  |  GS QKD 002 -> 018",
            bg=self.PANEL,
            fg=self.TEXT,
            font=("Segoe UI", 12, "bold"),
        ).pack(side=tk.LEFT, padx=16)

        spotlight_frame = tk.Frame(top, bg=self.PANEL)
        spotlight_frame.pack(side=tk.RIGHT, padx=12)

        tk.Label(
            spotlight_frame,
            text="Focus Presentazione:",
            bg=self.PANEL,
            fg=self.MUTED,
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.focus_buttons: dict[str, tk.Button] = {}
        layers = [
            ("ALL", "Tutti", self.TEXT),
            ("002", "002 Use Cases", "#60A5FA"),
            ("PHYS", "003-012 Fisico", self.C_PHYS),
            ("004_014", "004/014 Key API", self.C_014),
            ("015", "015 SDN Ctrl", self.C_015),
            ("018", "018 Orchestrator", self.C_018),
        ]
        for key, label, col in layers:
            btn = tk.Button(
                spotlight_frame,
                text=label,
                command=lambda k=key: self.set_focus(k),
                bg=self.CARD,
                fg=col,
                activebackground="#1E293B",
                activeforeground=col,
                relief=tk.FLAT,
                padx=9,
                pady=4,
                font=("Segoe UI", 8, "bold"),
                cursor="hand2",
            )
            btn.pack(side=tk.LEFT, padx=3)
            self.focus_buttons[key] = btn
        self._refresh_focus_buttons()

        # 2) Corpo centrale: Canvas Architettura (sinistra) + Inspector (destra)
        body = tk.Frame(self.root, bg=self.BG)
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 6))

        left_box = tk.Frame(body, bg=self.BORDER, bd=1)
        left_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        self.canvas = tk.Canvas(
            left_box,
            bg="#090F1D",
            highlightthickness=0,
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        right_box = tk.Frame(body, bg=self.PANEL, width=410, bd=1, relief=tk.FLAT)
        right_box.pack(side=tk.RIGHT, fill=tk.Y)
        right_box.pack_propagate(False)

        self.notebook = ttk.Notebook(right_box)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # Tab 1: Live Protocol Inspector (YANG / REST JSON)
        tab_proto = tk.Frame(self.notebook, bg=self.PANEL)
        self.notebook.add(tab_proto, text="Protocollo (YANG / JSON)")

        proto_hdr = tk.Frame(tab_proto, bg=self.PANEL)
        proto_hdr.pack(fill=tk.X, padx=6, pady=(6, 4))
        self.proto_badge = tk.Label(
            proto_hdr,
            text="ETSI GS QKD 018 — etsi-qkd-sdn-orchestrator",
            bg="#0C2D48",
            fg=self.C_018,
            font=("Consolas", 8, "bold"),
            padx=8,
            pady=3,
        )
        self.proto_badge.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.proto_text = tk.Text(
            tab_proto,
            bg="#070C17",
            fg="#E2E8F0",
            insertbackground=self.C_018,
            font=("Consolas", 8),
            relief=tk.FLAT,
            wrap=tk.WORD,
            height=22,
            padx=8,
            pady=6,
        )
        self.proto_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        self.proto_text.tag_configure("key", foreground="#38BDF8")
        self.proto_text.tag_configure("str", foreground="#34D399")
        self.proto_text.tag_configure("num", foreground="#FBBF24")
        self.proto_text.tag_configure("alert", foreground="#F87171")

        # Mini log cronologico eventi di orchestrazione
        tk.Label(
            tab_proto,
            text="Log Eventi Rete (004/014/015/018):",
            bg=self.PANEL,
            fg=self.MUTED,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(fill=tk.X, padx=6)

        self.event_log = tk.Text(
            tab_proto,
            bg="#070C17",
            fg=self.MUTED,
            font=("Consolas", 8),
            relief=tk.FLAT,
            height=9,
            wrap=tk.WORD,
            padx=6,
            pady=4,
        )
        self.event_log.pack(fill=tk.X, padx=6, pady=(2, 6))
        self.event_log.tag_configure("c018", foreground=self.C_018)
        self.event_log.tag_configure("c015", foreground=self.C_015)
        self.event_log.tag_configure("c014", foreground=self.C_014)
        self.event_log.tag_configure("cerr", foreground=self.C_ERR)

        # Tab 2: Grafici fisici real-time (QBER e SKR)
        tab_phys = tk.Frame(self.notebook, bg=self.PANEL)
        self.notebook.add(tab_phys, text="Telemetria Fisica (005/012)")

        sel_bar = tk.Frame(tab_phys, bg=self.PANEL)
        sel_bar.pack(fill=tk.X, padx=8, pady=6)
        tk.Label(
            sel_bar, text="Link ispezionato:", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9)
        ).pack(side=tk.LEFT)
        link_combo = ttk.Combobox(
            sel_bar,
            textvariable=self.inspected_link_id,
            values=["L1", "L2", "L3", "L4", "L5"],
            state="readonly",
            width=8,
        )
        link_combo.pack(side=tk.LEFT, padx=8)

        self.chart_canvas = tk.Canvas(tab_phys, bg="#070C17", highlightthickness=0)
        self.chart_canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        # Tab 3: Scheda Standard per il pubblico
        tab_doc = tk.Frame(self.notebook, bg=self.PANEL)
        self.notebook.add(tab_doc, text="Guida Standard")

        self.doc_text = tk.Text(
            tab_doc,
            bg="#070C17",
            fg=self.TEXT,
            font=("Segoe UI", 9),
            relief=tk.FLAT,
            wrap=tk.WORD,
            padx=12,
            pady=12,
        )
        self.doc_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # 3) Barra controlli interattivi in basso (Regia per il relatore)
        ctrl = tk.Frame(self.root, bg=self.PANEL, height=118)
        ctrl.pack(fill=tk.X, side=tk.BOTTOM, padx=10, pady=(0, 10))
        ctrl.pack_propagate(False)

        # Riga 1 controlli: Eventi Live (Attacco Eve, Taglio Fibra, Richiesta Chiave, Reset)
        row1 = tk.Frame(ctrl, bg=self.PANEL)
        row1.pack(fill=tk.X, padx=10, pady=(8, 4))

        self.btn_eve = self._make_btn(
            row1, "Simula Attacco Eve su L1 (Roma-FI)", self.toggle_eve_l1, "#3B1822", self.C_ERR
        )
        self.btn_eve.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_cut = self._make_btn(
            row1, "Taglio Fibra su L2 (FI-Milano)", self.toggle_cut_l2, "#3B2814", self.C_PHYS
        )
        self.btn_cut.pack(side=tk.LEFT, padx=6)

        self._make_btn(
            row1, "Richiedi Chiave SAE (004/014)", self.trigger_key_request, "#103229", self.C_014
        ).pack(side=tk.LEFT, padx=6)

        self._make_btn(
            row1, "Ispeziona Telemetria 015", lambda: self._emit_015_payload("L1"), "#231B3E", self.C_015
        ).pack(side=tk.LEFT, padx=6)

        self._make_btn(
            row1, "Ispeziona YANG 018", lambda: self._emit_018_payload("MANUAL_INSPECT"), "#0C2D48", self.C_018
        ).pack(side=tk.LEFT, padx=6)

        self._make_btn(
            row1, "Ripristina Rete", self.reset_network, self.CARD, self.TEXT
        ).pack(side=tk.RIGHT, padx=(6, 0))

        self.btn_pause = self._make_btn(
            row1, "Pausa", self.toggle_pause, self.CARD, self.MUTED
        )
        self.btn_pause.pack(side=tk.RIGHT, padx=6)

        # Riga 2 controlli: Use Case (002), API (004 vs 014), Slider Distanza Fibra (012)
        row2 = tk.Frame(ctrl, bg=self.PANEL)
        row2.pack(fill=tk.X, padx=10, pady=(4, 8))

        tk.Label(
            row2, text="GS QKD 002 Use Case:", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9)
        ).pack(side=tk.LEFT)
        uc_box = ttk.Combobox(
            row2,
            textvariable=self.use_case_var,
            values=list(USE_CASES.keys()),
            state="readonly",
            width=28,
        )
        uc_box.pack(side=tk.LEFT, padx=(6, 16))
        uc_box.bind("<<ComboboxSelected>>", lambda _e: self._on_use_case_change())

        tk.Label(
            row2, text="API Consegna:", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9)
        ).pack(side=tk.LEFT)
        for val, txt in [("014", "GS QKD 014 (REST)"), ("004", "GS QKD 004 (Session)")]:
            rb = tk.Radiobutton(
                row2,
                text=txt,
                variable=self.api_mode,
                value=val,
                bg=self.PANEL,
                fg=self.C_014,
                selectcolor=self.CARD,
                activebackground=self.PANEL,
                activeforeground=self.C_014,
                font=("Segoe UI", 8, "bold"),
            )
            rb.pack(side=tk.LEFT, padx=4)

        tk.Label(
            row2, text="   Distanza Fibra L1 (GS QKD 012):", bg=self.PANEL, fg=self.MUTED, font=("Segoe UI", 9)
        ).pack(side=tk.LEFT, padx=(12, 4))

        self.dist_var = tk.DoubleVar(value=42.0)
        self.dist_label = tk.Label(
            row2, text="42 km (8.4 dB)", bg=self.PANEL, fg=self.C_PHYS, font=("Consolas", 9, "bold"), width=15
        )
        self.dist_label.pack(side=tk.RIGHT, padx=(4, 0))

        dist_slider = tk.Scale(
            row2,
            from_=10,
            to=170,
            orient=tk.HORIZONTAL,
            variable=self.dist_var,
            command=self._on_dist_change,
            bg=self.PANEL,
            fg=self.TEXT,
            troughcolor=self.CARD,
            highlightthickness=0,
            showvalue=False,
            length=190,
        )
        dist_slider.pack(side=tk.RIGHT, padx=4)

    def _make_btn(self, parent, text, cmd, bg, fg) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground="#1E293B",
            activeforeground=fg,
            relief=tk.FLAT,
            padx=10,
            pady=6,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )

    # -------------------------------------------------------------------------
    # AZIONI UTENTE / REGIA PRESENTAZIONE
    # -------------------------------------------------------------------------

    def set_focus(self, layer_key: str) -> None:
        self.focus_layer = layer_key
        self._refresh_focus_buttons()
        self._update_standard_note()
        if layer_key == "015":
            self._emit_015_payload(self.inspected_link_id.get())
        elif layer_key == "018":
            self._emit_018_payload("FOCUS_INSPECT")
        elif layer_key == "004_014":
            self.trigger_key_request()

    def _refresh_focus_buttons(self) -> None:
        for k, b in self.focus_buttons.items():
            if k == self.focus_layer:
                b.configure(bg="#1E3A5F", relief=tk.SOLID, bd=1)
            else:
                b.configure(bg=self.CARD, relief=tk.FLAT, bd=0)

    def _update_standard_note(self) -> None:
        self.doc_text.configure(state=tk.NORMAL)
        self.doc_text.delete("1.0", tk.END)
        self.doc_text.insert("1.0", STANDARD_NOTES.get(self.focus_layer, STANDARD_NOTES["ALL"]))
        self.doc_text.configure(state=tk.DISABLED)

    def _on_use_case_change(self) -> None:
        uc = self.use_case_var.get()
        self._log(f"[002] Scenario attivo: {uc} (SLA >= {USE_CASES[uc]['min_skr_kbps']} kbps)", "c018")
        self._run_orchestrator_routing(reason="USE_CASE_SLA_CHANGE")

    def _on_dist_change(self, val_str: str) -> None:
        km = float(val_str)
        self.links["L1"].distance_km = km
        loss = km * self.links["L1"].attenuation_db_per_km
        self.dist_label.configure(text=f"{km:.0f} km ({loss:.1f} dB)")

    def toggle_pause(self) -> None:
        self.running = not self.running
        self.btn_pause.configure(text="Riprendi" if not self.running else "Pausa")

    def toggle_eve_l1(self) -> None:
        l1 = self.links["L1"]
        l1.eve_active = not l1.eve_active
        if l1.eve_active:
            self.btn_eve.configure(text="Rimuovi Eve da L1", bg="#7F1D1D", fg="#FFFFFF")
            self.inspected_link_id.set("L1")
            self._log("[PHYS] Intercettazione Eve rilevata su L1! QBER in salita oltre l'11%...", "cerr")
        else:
            self.btn_eve.configure(text="Simula Attacco Eve su L1 (Roma-FI)", bg="#3B1822", fg=self.C_ERR)
            self._log("[PHYS] Attacco Eve rimosso su L1. Ripristino generazione chiavi...", "c014")

    def toggle_cut_l2(self) -> None:
        l2 = self.links["L2"]
        l2.fiber_cut = not l2.fiber_cut
        if l2.fiber_cut:
            self.btn_cut.configure(text="Ripara Fibra L2", bg="#78350F", fg="#FFFFFF")
            self.inspected_link_id.set("L2")
            self._log("[PHYS] TAGLIO FIBRA su link inter-dominio L2 (Firenze-Milano)!", "cerr")
        else:
            self.btn_cut.configure(text="Taglio Fibra su L2 (FI-Milano)", bg="#3B2814", fg=self.C_PHYS)
            self._log("[PHYS] Fibra L2 giuntata e ripristinata.", "c014")

    def reset_network(self) -> None:
        self.links["L1"].eve_active = False
        self.links["L1"].distance_km = 42.0
        self.dist_var.set(42.0)
        self.dist_label.configure(text="42 km (8.4 dB)")
        self.links["L2"].fiber_cut = False
        self.btn_eve.configure(text="Simula Attacco Eve su L1 (Roma-FI)", bg="#3B1822", fg=self.C_ERR)
        self.btn_cut.configure(text="Taglio Fibra su L2 (FI-Milano)", bg="#3B2814", fg=self.C_PHYS)
        for n in self.nodes.values():
            n.key_pool_kbit = 220.0
        self._log("[018] Reset completo rete e ripristino percorso primario Roma->Firenze->Milano.", "c018")
        self._run_orchestrator_routing(reason="NETWORK_RESET")

    # -------------------------------------------------------------------------
    # LOGICA ORCHESTRAZIONE GS QKD 018 (DIJKSTRA SU SKR) E CONSEGNA CHIAVI
    # -------------------------------------------------------------------------

    def _find_link(self, u: str, v: str) -> QKDLink | None:
        for lnk in self.links.values():
            if (lnk.node_u == u and lnk.node_v == v) or (lnk.node_u == v and lnk.node_v == u):
                return lnk
        return None

    def _run_orchestrator_routing(self, reason: str = "TELEMETRY_UPDATE") -> None:
        """Calcola il miglior percorso E2E Roma(A) -> Milano(D) tramite GS QKD 018."""
        adj: dict[str, list[tuple[str, float]]] = {nid: [] for nid in self.nodes}
        for lnk in self.links.values():
            if lnk.status in ("ACTIVE", "DEGRADED") and lnk.skr_kbps > 1.0:
                # Costo inversamente proporzionale allo SKR (favorisce link con maggior key rate)
                cost = 100.0 / max(lnk.skr_kbps, 1.0)
                adj[lnk.node_u].append((lnk.node_v, cost))
                adj[lnk.node_v].append((lnk.node_u, cost))

        # Dijkstra da A a D
        dist = {nid: float("inf") for nid in self.nodes}
        prev: dict[str, str | None] = {nid: None for nid in self.nodes}
        dist["A"] = 0.0
        unvisited = set(self.nodes.keys())

        while unvisited:
            u = min(unvisited, key=lambda n: dist[n])
            if dist[u] == float("inf"):
                break
            unvisited.remove(u)
            for v, w in adj[u]:
                if dist[u] + w < dist[v]:
                    dist[v] = dist[u] + w
                    prev[v] = u

        new_path: list[str] = []
        if dist["D"] < float("inf"):
            curr: str | None = "D"
            while curr is not None:
                new_path.append(curr)
                curr = prev[curr]
            new_path.reverse()

        old_path = list(self.active_path)
        self.active_path = new_path

        if not new_path:
            if self.service_state != "OUTAGE":
                self.service_state = "OUTAGE"
                self._log("[018] OUTAGE: Nessun percorso quantistico sicuro disponibile!", "cerr")
                self._emit_018_payload("SERVICE_OUTAGE")
        else:
            is_primary = new_path == ["A", "B", "D"]
            self.service_state = "OPERATIONAL" if is_primary else "REROUTED"
            if new_path != old_path:
                names = " -> ".join(self.nodes[n].name.split()[0] for n in new_path)
                self._spawn_control_wave(is_alarm=not is_primary)
                self._log(f"[015->018] Cambio topologia ({reason}). Nuovo vlink: {names}", "c018")
                self._emit_018_payload("AUTO_FAILOVER" if not is_primary else "PATH_RESTORED")

    def _spawn_control_wave(self, is_alarm: bool = False) -> None:
        """Anima pacchetti telemetria (015) e comandi orchestrazione (018)."""
        col_up = self.C_ERR if is_alarm else self.C_015
        # Nodi -> Controller (015)
        self.packets.append(AnimatedPacket(115, 475, 220, 235, col_up, "015", 5.0, speed=0.045))
        self.packets.append(AnimatedPacket(350, 405, 290, 235, col_up, "015", 5.0, speed=0.045))
        self.packets.append(AnimatedPacket(550, 540, 610, 235, self.C_015, "015", 5.0, speed=0.045))
        self.packets.append(AnimatedPacket(785, 475, 680, 235, col_up, "015", 5.0, speed=0.045))
        # Controller <-> Orchestrator (018)
        self.packets.append(AnimatedPacket(260, 155, 390, 110, col_up, "018", 5.5, speed=0.04))
        self.packets.append(AnimatedPacket(510, 110, 640, 155, self.C_018, "018", 5.5, speed=0.04))
        self.packets.append(AnimatedPacket(390, 110, 260, 155, self.C_018, "018", 5.5, speed=0.032))

    def trigger_key_request(self) -> None:
        """Simula consegna chiave end-to-end (GS QKD 014 REST o GS QKD 004 Session)."""
        if not self.active_path:
            self._log("[014] Richiesta chiave fallita: nessun virtual_link 018 attivo.", "cerr")
            return

        uc = USE_CASES[self.use_case_var.get()]
        key_bits = uc["key_size_bits"]
        key_kbit = key_bits / 1000.0
        # Consuma una quota simbolica dai pool lungo il percorso (Key Relay OTP)
        for nid in self.active_path:
            self.nodes[nid].key_pool_kbit = max(5.0, self.nodes[nid].key_pool_kbit - key_kbit * 8.0)

        self.total_keys_delivered += 1
        key_id = str(uuid.uuid4())
        key_b64 = base64.b64encode(os.urandom(key_bits // 8)).decode("ascii")

        # Anima consegna chiavi KME -> SAE e traffico cifrato SAE-A -> SAE-D
        self.packets.append(AnimatedPacket(115, 475, 115, 345, self.C_014, "KEY", 5.5, speed=0.055))
        self.packets.append(AnimatedPacket(785, 475, 785, 345, self.C_014, "KEY", 5.5, speed=0.055))
        # Hop-by-hop Key Relay sui nodi fidati
        for i in range(len(self.active_path) - 1):
            u = self.nodes[self.active_path[i]]
            v = self.nodes[self.active_path[i + 1]]
            self.packets.append(AnimatedPacket(u.x, u.y, v.x, v.y, self.C_014, "OTP", 5.0, speed=0.04))
        # Pacchetto applicativo cifrato nel tunnel dati
        self.packets.append(AnimatedPacket(202, 310, 698, 310, "#38BDF8", "AES", 6.0, speed=0.035))

        mode = self.api_mode.get()
        if mode == "014":
            payload = {
                "standard": "ETSI GS QKD 014 (REST Key Delivery API)",
                "request": "GET /api/v1/keys/SAE-Milano/enc_keys?number=1&size=" + str(key_bits),
                "vlink_ref_018": self.vlink_id,
                "relay_hops": [self.nodes[n].name for n in self.active_path],
                "response_200_OK": {
                    "keys": [
                        {
                            "key_ID": key_id,
                            "key": key_b64[:36] + "...",
                        }
                    ]
                },
            }
            self._show_payload("ETSI GS QKD 014 — REST JSON Key Container", self.C_014, "#103229", payload)
            self._log(f"[014] Chiave {key_bits}b consegnata a SAE-Roma/Milano (ID: {key_id[:8]}).", "c014")
        else:
            payload = {
                "standard": "ETSI GS QKD 004 (Session Application Interface)",
                "calls": [
                    f"OPEN_CONNECT(src='SAE-Roma', dst='SAE-Milano', QoS={{'Key_chunk_size': {key_bits // 8}, 'TTL': 60}})",
                    f"-> KSID = '{self.ksid}' (STATUS=0 SUCCESS)",
                    f"GET_KEY(KSID='{self.ksid}', index={self.total_keys_delivered})",
                ],
                "key_buffer_hex": os.urandom(16).hex() + "...",
                "vlink_ref_018": self.vlink_id,
            }
            self._show_payload("ETSI GS QKD 004 — OPEN_CONNECT / GET_KEY", self.C_014, "#103229", payload)
            self._log(f"[004] GET_KEY(#{self.total_keys_delivered}) completata su KSID {self.ksid[:8]}.", "c014")

    # -------------------------------------------------------------------------
    # PAYLOAD REALISTICI YANG / JSON (GS QKD 015 & GS QKD 018)
    # -------------------------------------------------------------------------

    def _emit_015_payload(self, link_id: str) -> None:
        lnk = self.links[link_id]
        u = self.nodes[lnk.node_u]
        v = self.nodes[lnk.node_v]
        payload = {
            "ietf-restconf:notification": {
                "module": "etsi-qkd-sdn-node (GS QKD 015)",
                "qkdn_id": u.qkdn_uuid,
                "qkdl": {
                    "qkdl_id": lnk.qkdl_uuid,
                    "link_alias": f"{lnk.link_id} ({u.name} <-> {v.name})",
                    "qkdl_type": "PHYS",
                    "qkdl_status": lnk.status,
                    "qkdl_local": {"qkdn_id": u.qkdn_uuid, "qkdi_id": 1},
                    "qkdl_remote": {"qkdn_id": v.qkdn_uuid, "qkdi_id": 2},
                    "phys_channel_012": {
                        "distance_km": round(lnk.distance_km, 1),
                        "loss_db": round(lnk.distance_km * lnk.attenuation_db_per_km + lnk.extra_loss_db, 2),
                    },
                    "perf": {
                        "expected_consumption": USE_CASES[self.use_case_var.get()]["min_skr_kbps"],
                        "skr_bps": int(lnk.skr_kbps * 1000),
                        "qber_percent": round(lnk.qber * 100.0, 2),
                    },
                },
            }
        }
        self._show_payload("ETSI GS QKD 015 — etsi-qkd-sdn-node (YANG)", self.C_015, "#231B3E", payload)

    def _emit_018_payload(self, event_name: str) -> None:
        e2e_skr = self._compute_e2e_skr()
        uc = USE_CASES[self.use_case_var.get()]
        payload = {
            "etsi-qkd-sdn-orchestrator:virtual_link_state": {
                "standard": "ETSI GS QKD 018 V1.1.1",
                "event": event_name,
                "vlink_id": self.vlink_id,
                "status": self.service_state,
                "abstracted_domains": ["Domain-A (Vendor-X)", "Domain-B (Vendor-Y)"],
                "endpoints": {
                    "src_qkdn_id": self.nodes["A"].qkdn_uuid,
                    "dst_qkdn_id": self.nodes["D"].qkdn_uuid,
                },
                "routed_path": [self.nodes[n].name for n in self.active_path] or ["NONE"],
                "qos_requirements": {
                    "use_case_002": self.use_case_var.get(),
                    "min_key_rate_kbps": uc["min_skr_kbps"],
                    "measured_e2e_skr_kbps": round(e2e_skr, 1),
                    "sla_met": e2e_skr >= uc["min_skr_kbps"],
                },
            }
        }
        self._show_payload("ETSI GS QKD 018 — etsi-qkd-sdn-orchestrator", self.C_018, "#0C2D48", payload)

    def _compute_e2e_skr(self) -> float:
        if len(self.active_path) < 2:
            return 0.0
        rates = []
        for i in range(len(self.active_path) - 1):
            lnk = self._find_link(self.active_path[i], self.active_path[i + 1])
            if lnk:
                rates.append(lnk.skr_kbps)
        return min(rates) if rates else 0.0

    def _show_payload(self, title: str, fg: str, bg: str, data: dict) -> None:
        self.proto_badge.configure(text=title, fg=fg, bg=bg)
        formatted = json.dumps(data, indent=2, ensure_ascii=False)
        self.proto_text.configure(state=tk.NORMAL)
        self.proto_text.delete("1.0", tk.END)
        for line in formatted.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                self.proto_text.insert(tk.END, k + ":", "key")
                tag = "alert" if ("ALARM" in v or "OUTAGE" in v or "DOWN" in v or "false" in v) else (
                    "str" if '"' in v else "num"
                )
                self.proto_text.insert(tk.END, v + "\n", tag)
            else:
                self.proto_text.insert(tk.END, line + "\n")
        self.proto_text.configure(state=tk.DISABLED)

    def _log(self, msg: str, tag: str = "") -> None:
        ts = time.strftime("%H:%M:%S")
        self.event_log.configure(state=tk.NORMAL)
        self.event_log.insert("1.0", f"[{ts}] {msg}\n", tag)
        self.event_log.configure(state=tk.DISABLED)

    # -------------------------------------------------------------------------
    # LOOP DI SIMULAZIONE E RENDERING GRAFICO (~25 FPS)
    # -------------------------------------------------------------------------

    def _schedule_tick(self) -> None:
        if self.running:
            self.tick_count += 1
            self.photon_phase = (self.photon_phase + 0.045) % 1.0

            # Ogni 8 tick (~320 ms): aggiorna fisica BB84, pool chiavi e orchestrazione
            if self.tick_count % 8 == 0:
                prev_statuses = {lid: lnk.status for lid, lnk in self.links.items()}
                for lnk in self.links.values():
                    lnk.step_physics()
                    # Accumula chiavi nei pool dei nodi connessi
                    if lnk.skr_kbps > 0:
                        gain = min(4.0, lnk.skr_kbps * 0.025)
                        for nid in (lnk.node_u, lnk.node_v):
                            nd = self.nodes[nid]
                            nd.key_pool_kbit = min(nd.max_pool_kbit, nd.key_pool_kbit + gain)

                # Se cambia lo stato di un link -> segnala 015 e ricalcola 018
                for lid, lnk in self.links.items():
                    if lnk.status != prev_statuses[lid]:
                        self._log(f"[015] Link {lid} stato: {prev_statuses[lid]} -> {lnk.status}", "c015")
                        self._emit_015_payload(lid)
                        self._run_orchestrator_routing(reason=f"LINK_{lid}_{lnk.status}")
                        break

                # Controllo periodico percorso ottimale
                if self.tick_count % 24 == 0:
                    self._run_orchestrator_routing(reason="PERIODIC_CHECK")

            # Consegna automatica chiavi secondo il ritmo del Use Case (GS QKD 002)
            uc = USE_CASES[self.use_case_var.get()]
            if time.time() - self.last_key_time >= uc["refresh_sec"]:
                self.last_key_time = time.time()
                if self.active_path:
                    self.trigger_key_request()

            # Avanza pacchetti animati
            alive = []
            for p in self.packets:
                p.t += p.speed
                if p.t < 1.0:
                    alive.append(p)
            self.packets = alive

        self._render_topology()
        self._render_charts()
        self.root.after(40, self._schedule_tick)

    # -------------------------------------------------------------------------
    # RENDERING CANVAS TOPOLOGIA ARCHITETTURALE
    # -------------------------------------------------------------------------

    def _draw_round_rect(self, c: tk.Canvas, x1, y1, x2, y2, r=10, **kwargs):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return c.create_polygon(pts, smooth=True, **kwargs)

    def _is_dimmed(self, layer_tag: str) -> bool:
        return self.focus_layer != "ALL" and self.focus_layer != layer_tag

    def _render_topology(self) -> None:
        c = self.canvas
        cw = max(c.winfo_width(), 720)
        ch = max(c.winfo_height(), 540)
        c.delete("all")

        def sx(x: float) -> float:
            return x * cw / 900.0

        def sy(y: float) -> float:
            return y * ch / 660.0

        # Fasce orizzontali dei piani architetturali
        bands = [
            (8, 128, "PIANO ORCHESTRAZIONE — ETSI GS QKD 018 & 002", self.C_018, "018"),
            (138, 248, "PIANO CONTROLLO SDN — ETSI GS QKD 015", self.C_015, "015"),
            (258, 360, "PIANO APPLICATIVO & KEY DELIVERY — ETSI GS QKD 004 / 014", self.C_014, "004_014"),
            (370, 650, "STRATO QUANTISTICO & TRUSTED NODES — ETSI GS QKD 003 / 005 / 008 / 011 / 012", self.C_PHYS, "PHYS"),
        ]
        for y1, y2, title, col, tag in bands:
            hi = self.focus_layer == tag
            outline = col if hi else "#1A253A"
            width = 2 if hi else 1
            self._draw_round_rect(
                c, sx(8), sy(y1), sx(892), sy(y2), r=10,
                fill="#0D1526" if hi else "#0A101E", outline=outline, width=width
            )
            c.create_text(
                sx(18), sy(y1 + 11),
                text=title, anchor="w",
                fill=col if not self._is_dimmed(tag) else "#3B4A66",
                font=("Segoe UI", 8, "bold"),
            )

        # Contenitori Dominio A e Dominio B
        self._draw_round_rect(
            c, sx(20), sy(392), sx(444), sy(640), r=12,
            fill=self.C_DOM_A, outline="#24406B", width=1, dash=(5, 4)
        )
        c.create_text(sx(32), sy(404), text="DOMINIO A (Centro — Vendor X)", anchor="w",
                      fill="#60A5FA", font=("Segoe UI", 8, "bold"))

        self._draw_round_rect(
            c, sx(456), sy(392), sx(880), sy(640), r=12,
            fill=self.C_DOM_B, outline="#3B2E6B", width=1, dash=(5, 4)
        )
        c.create_text(sx(868), sy(404), text="DOMINIO B (Nord — Vendor Y)", anchor="e",
                      fill="#C084FC", font=("Segoe UI", 8, "bold"))

        # --- Linee di controllo Southbound (GS QKD 015) ---
        ctrl_col = self.C_015 if not self._is_dimmed("015") else "#2A2442"
        ctrl_links = [
            (220, 235, 115, 475), (290, 235, 350, 405),
            (610, 235, 550, 540), (680, 235, 785, 475),
        ]
        for x1, y1, x2, y2 in ctrl_links:
            c.create_line(sx(x1), sy(y1), sx(x2), sy(y2), fill=ctrl_col, width=1.4, dash=(4, 4))

        # --- Linee Northbound Controller <-> Orchestrator (GS QKD 018) ---
        orch_col = self.C_018 if not self._is_dimmed("018") else "#1B3B52"
        c.create_line(sx(260), sy(156), sx(380), sy(114), fill=orch_col, width=2.2)
        c.create_line(sx(640), sy(156), sx(520), sy(114), fill=orch_col, width=2.2)
        c.create_text(sx(298), sy(133), text="GS QKD 018", fill=orch_col, font=("Consolas", 8, "bold"))
        c.create_text(sx(602), sy(133), text="GS QKD 018", fill=orch_col, font=("Consolas", 8, "bold"))

        # --- Linee Key Delivery KME <-> SAE (GS QKD 004 / 014) ---
        api_col = self.C_014 if not self._is_dimmed("004_014") else "#163D32"
        c.create_line(sx(115), sy(346), sx(115), sy(475), fill=api_col, width=2.4)
        c.create_line(sx(785), sy(346), sx(785), sy(475), fill=api_col, width=2.4)
        api_lbl = f"GS QKD {self.api_mode.get()}"
        c.create_text(sx(70), sy(412), text=api_lbl, fill=api_col, font=("Consolas", 8, "bold"))
        c.create_text(sx(830), sy(412), text=api_lbl, fill=api_col, font=("Consolas", 8, "bold"))

        # --- Tunnel Dati Cifrato SAE Roma <-> SAE Milano ---
        tun_col = self.C_014 if self.active_path else self.C_ERR
        if self._is_dimmed("004_014") and self._is_dimmed("002"):
            tun_col = "#1D3633"
        c.create_line(sx(200), sy(310), sx(700), sy(310), fill=tun_col, width=3.0, dash=(8, 4))
        self._draw_round_rect(c, sx(330), sy(295), sx(570), sy(325), r=8, fill="#0D1B2A", outline=tun_col)
        tun_txt = (
            f"Tunnel Cifrato E2E ({self.total_keys_delivered} chiavi)"
            if self.active_path else "TUNNEL SOSPESO (Nessuna Chiave QKD)"
        )
        c.create_text(sx(450), sy(310), text=tun_txt, fill=tun_col, font=("Segoe UI", 8, "bold"))

        # --- Link Ottici Quantistici (GS QKD 003 / 005 / 011 / 012) ---
        active_edges = set()
        for i in range(len(self.active_path) - 1):
            active_edges.add((self.active_path[i], self.active_path[i + 1]))
            active_edges.add((self.active_path[i + 1], self.active_path[i]))

        for lid, lnk in self.links.items():
            u = self.nodes[lnk.node_u]
            v = self.nodes[lnk.node_v]
            in_vlink = (lnk.node_u, lnk.node_v) in active_edges

            if lnk.status in ("ALARM_QBER", "DOWN_FIBER"):
                lcol = self.C_ERR
                w = 3.0
                dash = (3, 3) if lnk.fiber_cut else ()
            elif in_vlink:
                lcol = self.C_018
                w = 4.0
                dash = ()
            else:
                lcol = "#3A4D6B"
                w = 2.0
                dash = (6, 4)

            if self._is_dimmed("PHYS") and not in_vlink:
                lcol = "#1E293B"

            c.create_line(sx(u.x), sy(u.y), sx(v.x), sy(v.y), fill=lcol, width=w, dash=dash)

            # Fotoni animati sul canale quantistico
            if not lnk.fiber_cut:
                n_photons = 4 if in_vlink else 2
                for k in range(n_photons):
                    t = (self.photon_phase + k / n_photons) % 1.0
                    px = u.x + (v.x - u.x) * t
                    py = u.y + (v.y - u.y) * t
                    pcol = self.C_ERR if lnk.eve_active else (self.C_PHYS if not in_vlink else "#FEF08A")
                    if lnk.eve_active and 0.42 < t < 0.58:
                        py += random.uniform(-6, 6)
                    c.create_oval(sx(px) - 3, sy(py) - 3, sx(px) + 3, sy(py) + 3, fill=pcol, outline="")

            # Etichetta metrica al punto medio del link
            mx, my = (u.x + v.x) / 2.0, (u.y + v.y) / 2.0
            if lid == "L2":
                my -= 14
            elif lid == "L3":
                my += 16
            pill_bg = "#2A1219" if lnk.status in ("ALARM_QBER", "DOWN_FIBER") else "#0F192E"
            self._draw_round_rect(c, sx(mx - 62), sy(my - 12), sx(mx + 62), sy(my + 12),
                                  r=6, fill=pill_bg, outline=lcol, width=1)
            if lnk.fiber_cut:
                lbl = f"{lid}: TAGLIO FIBRA"
            elif lnk.eve_active:
                lbl = f"{lid}: EVE! QBER {lnk.qber * 100:.1f}%"
            else:
                lbl = f"{lid} {lnk.distance_km:.0f}km | {lnk.qber * 100:.1f}% | {lnk.skr_kbps:.0f}k"
            c.create_text(sx(mx), sy(my), text=lbl, fill=self.TEXT, font=("Consolas", 7, "bold"))

            # Badge "EVE" pulsante in caso di intercettazione
            if lnk.eve_active:
                self._draw_round_rect(c, sx(mx - 36), sy(my - 34), sx(mx + 36), sy(my - 15),
                                      r=5, fill="#991B1B", outline=self.C_ERR)
                c.create_text(sx(mx), sy(my - 24), text="EVE ATTACK", fill="#FFFFFF", font=("Segoe UI", 7, "bold"))

        # --- Box Orchestrator (GS QKD 018) + Use Case (002) + Stato E2E ---
        self._draw_card(
            c, sx(20), sy(30), sx(232), sy(114),
            "USE CASE (GS QKD 002)",
            [
                self.use_case_var.get()[:24],
                f"Chiave: {USE_CASES[self.use_case_var.get()]['key_size_bits']} bit",
                f"SLA min: {USE_CASES[self.use_case_var.get()]['min_skr_kbps']:.0f} kbps",
            ],
            "#60A5FA" if not self._is_dimmed("002") else "#25344E",
        )

        e2e_skr = self._compute_e2e_skr()
        path_str = " -> ".join(self.nodes[n].name.split()[0] for n in self.active_path) or "NESSUNO"
        self._draw_card(
            c, sx(268), sy(26), sx(632), sy(116),
            "SDN ORCHESTRATOR (ETSI GS QKD 018)",
            [
                f"vlink_id: {self.vlink_id}  |  YANG Northbound",
                f"Percorso E2E: {path_str}",
                f"SKR End-to-End: {e2e_skr:.1f} kbps  |  Multi-Dominio",
            ],
            self.C_018 if not self._is_dimmed("018") else "#1B3B52",
            fill="#0D2238",
        )

        st_col = self.C_014 if self.service_state == "OPERATIONAL" else (
            self.C_PHYS if self.service_state == "REROUTED" else self.C_ERR
        )
        self._draw_card(
            c, sx(668), sy(30), sx(880), sy(114),
            "STATO SERVIZIO E2E",
            [
                f"Stato: {self.service_state}",
                f"API SAE: GS QKD {self.api_mode.get()}",
                f"Chiavi fornite: {self.total_keys_delivered}",
            ],
            st_col,
        )

        # --- Box SDN Controllers (GS QKD 015) ---
        self._draw_card(
            c, sx(135), sy(156), sx(395), sy(236),
            "SDN CONTROLLER — DOMINIO A",
            [
                "Interfaccia: ETSI GS QKD 015 (YANG)",
                f"Nodi: Roma, Firenze  |  L1: {self.links['L1'].status}",
            ],
            ctrl_col, fill="#191632",
        )
        self._draw_card(
            c, sx(505), sy(156), sx(765), sy(236),
            "SDN CONTROLLER — DOMINIO B",
            [
                "Interfaccia: ETSI GS QKD 015 (YANG)",
                f"Nodi: Bologna, Milano  |  L2: {self.links['L2'].status}",
            ],
            ctrl_col, fill="#191632",
        )

        # --- Box SAE Applicazioni (GS QKD 004 / 014) ---
        self._draw_card(
            c, sx(28), sy(278), sx(202), sy(344),
            "SAE ROMA (Master)",
            ["Encryptor / VPN GW"],
            api_col, fill="#0D2621",
        )
        self._draw_card(
            c, sx(698), sy(278), sx(872), sy(344),
            "SAE MILANO (Slave)",
            ["Decryptor / VPN GW"],
            api_col, fill="#0D2621",
        )

        # --- Nodi Fisici SD-QKD + Barra Key Pool KMS ---
        for nid, nd in self.nodes.items():
            in_path = nid in self.active_path
            ncol = self.C_018 if in_path else "#475569"
            if self._is_dimmed("PHYS") and not in_path:
                ncol = "#24324A"

            x1, y1, x2, y2 = sx(nd.x - 68), sy(nd.y - 38), sx(nd.x + 68), sy(nd.y + 38)
            self._draw_round_rect(c, x1, y1, x2, y2, r=10, fill="#111C33", outline=ncol, width=2 if in_path else 1)
            c.create_text(sx(nd.x), sy(nd.y - 23), text=nd.name, fill=self.TEXT, font=("Segoe UI", 8, "bold"))
            c.create_text(sx(nd.x), sy(nd.y - 8), text=f"{nd.vendor} | 008 OK", fill=self.MUTED, font=("Consolas", 7))

            # Barra livello KMS Key Pool
            bx1, by1, bx2, by2 = sx(nd.x - 54), sy(nd.y + 6), sx(nd.x + 54), sy(nd.y + 18)
            c.create_rectangle(bx1, by1, bx2, by2, fill="#070C17", outline="#334155")
            ratio = nd.key_pool_kbit / nd.max_pool_kbit
            fill_col = self.C_014 if ratio > 0.35 else self.C_PHYS
            c.create_rectangle(bx1 + 1, by1 + 1, bx1 + (bx2 - bx1 - 1) * ratio, by2 - 1, fill=fill_col, outline="")
            c.create_text(
                sx(nd.x), sy(nd.y + 28),
                text=f"KMS Pool: {nd.key_pool_kbit:.0f} kbit",
                fill=fill_col, font=("Consolas", 7, "bold"),
            )

        # --- Pacchetti animati (Chiavi, OTP Relay, 015, 018) ---
        for p in self.packets:
            px = p.x1 + (p.x2 - p.x1) * p.t
            py = p.y1 + (p.y2 - p.y1) * p.t
            r = p.radius
            c.create_oval(sx(px) - r - 2, sy(py) - r - 2, sx(px) + r + 2, sy(py) + r + 2,
                          fill="", outline=p.color, width=1)
            c.create_oval(sx(px) - r, sy(py) - r, sx(px) + r, sy(py) + r, fill=p.color, outline="#FFFFFF", width=1)
            if p.label:
                c.create_text(sx(px), sy(py) - 11, text=p.label, fill=p.color, font=("Consolas", 7, "bold"))

    def _draw_card(self, c: tk.Canvas, x1, y1, x2, y2, title: str, lines: list[str],
                   accent: str, fill: str = "#111827") -> None:
        self._draw_round_rect(c, x1, y1, x2, y2, r=10, fill=fill, outline=accent, width=1.6)
        cx = (x1 + x2) / 2.0
        c.create_text(cx, y1 + 14, text=title, fill=accent, font=("Segoe UI", 8, "bold"))
        step = (y2 - y1 - 24) / max(len(lines), 1)
        for idx, txt in enumerate(lines):
            c.create_text(
                cx, y1 + 28 + idx * step + step * 0.25,
                text=txt, fill=self.TEXT, font=("Consolas", 8),
            )

    # -------------------------------------------------------------------------
    # RENDERING GRAFICI TELEMETRIA FISICA (QBER & SKR)
    # -------------------------------------------------------------------------

    def _render_charts(self) -> None:
        c = self.chart_canvas
        w = max(c.winfo_width(), 340)
        h = max(c.winfo_height(), 360)
        c.delete("all")

        lnk = self.links[self.inspected_link_id.get()]
        pad_l, pad_r = 44, 16

        # --- Grafico 1 (sopra): QBER (%) con soglia Shor-Preskill 11% ---
        y_top1, y_bot1 = 30, int(h * 0.47)
        c.create_text(pad_l, 14, text=f"QBER (%) — {lnk.link_id}  [Attuale: {lnk.qber * 100:.2f}%]",
                      anchor="w", fill=self.C_PHYS, font=("Segoe UI", 9, "bold"))
        c.create_rectangle(pad_l, y_top1, w - pad_r, y_bot1, outline=self.BORDER)

        # Soglia 11% (GS QKD 005)
        max_qber = 25.0
        y_thr = y_bot1 - (11.0 / max_qber) * (y_bot1 - y_top1)
        c.create_line(pad_l, y_thr, w - pad_r, y_thr, fill=self.C_ERR, dash=(4, 3), width=1.5)
        c.create_text(w - pad_r - 4, y_thr - 8, text="Soglia BB84 (11%)", anchor="e",
                      fill=self.C_ERR, font=("Consolas", 7, "bold"))
        c.create_text(pad_l - 6, y_top1, text="25%", anchor="e", fill=self.MUTED, font=("Consolas", 7))
        c.create_text(pad_l - 6, y_bot1, text="0%", anchor="e", fill=self.MUTED, font=("Consolas", 7))

        self._plot_series(
            c, list(lnk.qber_history), pad_l, w - pad_r, y_top1, y_bot1, max_qber,
            self.C_ERR if lnk.qber >= 0.11 else self.C_PHYS
        )

        # --- Grafico 2 (sotto): Secret Key Rate (kbps) ---
        y_top2, y_bot2 = int(h * 0.57), h - 22
        c.create_text(pad_l, y_top2 - 14, text=f"Secret Key Rate (kbps) — {lnk.link_id}  [Attuale: {lnk.skr_kbps:.1f} kbps]",
                      anchor="w", fill=self.C_014, font=("Segoe UI", 9, "bold"))
        c.create_rectangle(pad_l, y_top2, w - pad_r, y_bot2, outline=self.BORDER)

        max_skr = max(250.0, max(lnk.skr_history, default=100.0) * 1.15)
        c.create_text(pad_l - 6, y_top2, text=f"{max_skr:.0f}", anchor="e", fill=self.MUTED, font=("Consolas", 7))
        c.create_text(pad_l - 6, y_bot2, text="0", anchor="e", fill=self.MUTED, font=("Consolas", 7))
        self._plot_series(c, list(lnk.skr_history), pad_l, w - pad_r, y_top2, y_bot2, max_skr, self.C_014)

    def _plot_series(self, c: tk.Canvas, vals: list[float], x1, x2, y1, y2, vmax: float, col: str) -> None:
        if len(vals) < 2:
            return
        pts = []
        n = len(vals)
        for i, v in enumerate(vals):
            x = x1 + (x2 - x1) * (i / max(n - 1, 1))
            clamped = min(vmax, max(0.0, v))
            y = y2 - (clamped / max(vmax, 1e-6)) * (y2 - y1)
            pts.extend([x, y])
        c.create_line(*pts, fill=col, width=2.0)


def main() -> None:
    root = tk.Tk()
    QKDSimulatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()