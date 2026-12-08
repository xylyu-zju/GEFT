#!/usr/bin/env python3
"""End-to-end: Virtuoso current circuit -> analog-gpt circuit-type + subcircuit recognition.

Pipeline
--------
1. Read the active schematic from Virtuoso (or offline AnalogGenie .cir / Graph*.csv).
2. Build an AnalogGenie-style device/port graph.
3. Node-level model  -> subcircuit labels (0=other, 1=current_mirror, 2=diff_pair).
4. Graph-level model -> circuit type (14 classes from ogbg-analog).

Defaults point at existing supervised checkpoints under ``exp/models``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import torch
from torch_geometric.data import Data
from torch_geometric.utils import to_undirected

# ---------------------------------------------------------------------------
# Paths / imports
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

VB_SRC = Path("/home/xylv@iaclab.ic/python_code/spec/virtuoso-bridge-lite/src")
if VB_SRC.is_dir() and str(VB_SRC) not in sys.path:
    sys.path.insert(0, str(VB_SRC))

from src.data import collator, tokenizer, vocab_builder  # noqa: E402
from src.data.dataset_map import ShaDowKHopSeqMapDataset  # noqa: E402
from src.models import GraphGPTConfig, GraphGPTDoubleHeadsModel  # noqa: E402
from src.utils import nx_utils  # noqa: E402

# Prefer the standard Euler path (covers all nodes after eulerize).
# ``graph2path_v2`` → circuit_euler can hang / omit nodes on small graphs.
def _safe_graph2path(graph, prioritize=False):
    return nx_utils.graph2path_v1(graph, prioritize)


nx_utils.graph2path = _safe_graph2path

# Quiet vocab dump (default pprint of 500+ tokens floods / slows logs).
def _quiet_load_vocab(fn):
    from datetime import datetime

    print(f"[{datetime.now()}] Loading vocab from {fn} ...", flush=True)
    vocab_map: Dict[str, int] = {}
    skipped = 0
    with open(fn, "r") as fp:
        for line in fp:
            parts = line.strip().split()
            if len(parts) != 2:
                skipped += 1
                continue
            try:
                vocab_map[parts[0]] = int(parts[1])
            except ValueError:
                skipped += 1
    vocab_map["<label_pad>"] = -100
    print(
        f"[{datetime.now()}] vocab size={len(vocab_map)} skipped={skipped} (dump suppressed)",
        flush=True,
    )
    return vocab_map


vocab_builder.load_vocab = _quiet_load_vocab
# tokenizer binds names at import time — patch the module globals too
import src.data.tokenizer as _tok_mod  # noqa: E402

_tok_mod.load_vocab = _quiet_load_vocab
_tok_mod.graph2path = _safe_graph2path
if hasattr(_tok_mod, "graph2path_v1"):
    pass
# GSTTokenizer methods may close over module-level graph2path; keep attribute in sync
for _name in ("GSTTokenizer", "StackedGSTTokenizer"):
    _cls = getattr(_tok_mod, _name, None)
    if _cls is not None:
        setattr(_cls, "_e2e_graph2path", staticmethod(_safe_graph2path))

CIRCUIT_TYPE_NAMES = [
    "Basic Cell",
    "Amplifier",
    "Comparator",
    "Reference",
    "PLL",
    "Oscillator",
    "Mixer",
    "Noise",
    "Filter",
    "Switched-capacitor-circuits",
    "Converter",
    "Feedback and Stability",
    "Transceiver",
    "Others",
]

NODE_LABEL_NAMES = {
    0: "other",
    1: "current_mirror",
    2: "diff_pair",
}

DEFAULT_GRAPH_CKPT = (
    REPO_ROOT
    / "exp/models/ogbg_analog/202509/0925/mr_dfpr_node/01/eval/small/newgraphlabel/new0930/1001/contrast02"
    / "sv_ns_h128_l2_b128_mpe1024_e100_ds_gelu_tv-1_lr3e-4_wr0.3_norm1_eps1e-10_beta20.99_short_ema0_0.9999_adp0.1_pdp0.1_edp0.0_mdp0_lsi0.1_wd0.02_no_pt"
)
DEFAULT_NODE_CKPT = (
    REPO_ROOT
    / "exp/models/ogbn_products/202604/medium24/label"
    / "sv_d1n24_h512_l8_b256_mpe1024_e200_ds_gelu_tv-1_lr2e-4_wr0.3_norm1_eps1e-10_beta20.99_short_ema0_0.9999_adp0.1_pdp0.1_edp0_mdp0_lsi0_wd0.02_sfam_sum_trial_no_x"
)

# ---------------------------------------------------------------------------
# Device vocabulary (AnalogGenie / ogbgconstruct)
# ---------------------------------------------------------------------------


def create_device_vocabulary() -> Tuple[List[str], Dict[str, int]]:
    nm_pm_bases = ["{}_D", "{}_G", "{}_S", "{}_B"]
    npn_pnp_bases = ["{}_C", "{}_B", "{}_E"]
    c_r_l_i_bases = ["{}_P", "{}_N"]
    xor_bases = ["{}_A", "{}_B", "{}_VDD", "{}_VSS", "{}_Y"]
    pfd_bases = ["{}_A", "{}_B", "{}_QA", "{}_QB", "{}_VDD", "{}_VSS"]
    inverter_bases = ["{}_A", "{}_Q", "{}_VDD", "{}_VSS"]
    transmission_gate_bases = ["{}_A", "{}_B", "{}_C", "{}_VDD", "{}_VSS"]

    devices: List[str] = []
    for prefix in ["NM", "PM"]:
        for i in range(1, 35):
            devices.append(f"{prefix}{i}")
            for base in nm_pm_bases:
                devices.append(base.format(f"{prefix}{i}"))
    for prefix in ["NPN", "PNP"]:
        for i in range(1, 27):
            devices.append(f"{prefix}{i}")
            for base in npn_pnp_bases:
                devices.append(base.format(f"{prefix}{i}"))
    for i in range(1, 28):
        devices.append(f"R{i}")
        for base in c_r_l_i_bases:
            devices.append(base.format(f"R{i}"))
    for i in range(1, 16):
        devices.append(f"C{i}")
        for base in c_r_l_i_bases:
            devices.append(base.format(f"C{i}"))
    for i in range(1, 24):
        devices.append(f"L{i}")
        for base in c_r_l_i_bases:
            devices.append(base.format(f"L{i}"))
    for i in range(1, 8):
        devices.append(f"DIO{i}")
        for base in c_r_l_i_bases:
            devices.append(base.format(f"DIO{i}"))
    for i in range(1, 2):
        devices.append(f"XOR{i}")
        for base in xor_bases:
            devices.append(base.format(f"XOR{i}"))
    for i in range(1, 2):
        devices.append(f"PFD{i}")
        for base in pfd_bases:
            devices.append(base.format(f"PFD{i}"))
    for i in range(1, 11):
        devices.append(f"INVERTER{i}")
        for base in inverter_bases:
            devices.append(base.format(f"INVERTER{i}"))
    for i in range(1, 13):
        devices.append(f"TRANSMISSION_GATE{i}")
        for base in transmission_gate_bases:
            devices.append(base.format(f"TRANSMISSION_GATE{i}"))

    # Keep identical to ogbgconstruct: numbered ports (VIN1/...) map via
    # strip-to-base / <UNK>=928 so col0 stays inside ogbg_analog_1024 vocab.
    other_devices = [
        "VIN", "IIN", "VOUT", "IOUT", "VB", "IB", "VCONT", "VCLK", "VCM", "VREF",
        "IREF", "VRF", "VLO", "VIF", "VBB", "LOGICA", "LOGICB", "LOGICD", "LOGICF",
        "LOGICG", "LOGICQ", "LOGICQA", "LOGICQB", "VLATCH", "VHOLD", "VTRACK",
        "VDD", "VSS", "TRUNCATE",
    ]
    devices.extend(other_devices)
    stoi = {d: i for i, d in enumerate(devices)}
    stoi["<UNK>"] = len(devices)  # 928 — present in ogbg_analog_1024 vocab
    return devices, stoi


def resolve_device_vocab_id(name: str, stoi: Dict[str, int]) -> int:
    """Map device/port name to training vocab id (strip VIN1→VIN, else <UNK>)."""
    if name in stoi:
        return stoi[name]
    bare = re.sub(r"\d+$", "", name)
    if bare in SINGLE_NODE_TYPES and bare in stoi:
        return stoi[bare]
    return stoi["<UNK>"]


def load_allowed_node_feat_values(vocab_dir: Path, vocab_file: str = "vocab") -> Dict[int, set]:
    """Per-column allowed discrete values from StackedGST vocab."""
    path = Path(vocab_dir) / vocab_file
    allowed: Dict[int, set] = {}
    if not path.is_file():
        return allowed
    for line in path.read_text().splitlines():
        tok = line.split()[0] if line.strip() else ""
        # dataset#node#{col}#{val}
        bits = tok.split("#")
        if len(bits) < 4 or bits[1] != "node":
            continue
        try:
            col, val = int(bits[2]), int(bits[3])
        except ValueError:
            continue
        allowed.setdefault(col, set()).add(val)
    return allowed


def clamp_discrete_node_feats(
    x: torch.Tensor,
    allowed: Dict[int, set],
    *,
    unk_col0: int = 928,
) -> torch.Tensor:
    """Remap out-of-vocab discrete feats so convert_tokens_to_ids cannot KeyError."""
    if not allowed or x.numel() == 0:
        return x
    out = x.clone()
    n_cols = out.size(-1)
    for col in range(n_cols):
        ok = allowed.get(col)
        if not ok:
            continue
        col_vals = out[:, col]
        mask = torch.ones_like(col_vals, dtype=torch.bool)
        # vectorize membership via unique
        uniq = col_vals.unique().tolist()
        bad = {int(v) for v in uniq if int(v) not in ok}
        if not bad:
            continue
        fallback = unk_col0 if col == 0 else (-1 if -1 in ok else min(ok))
        if fallback not in ok:
            fallback = next(iter(ok))
        for v in bad:
            col_vals = torch.where(col_vals == v, torch.tensor(fallback, dtype=col_vals.dtype, device=col_vals.device), col_vals)
        out[:, col] = col_vals
    return out


TYPE_VOCAB = {
    "NM": 0, "PM": 1, "NPN": 2, "PNP": 3, "R": 4, "C": 5, "L": 6, "DIO": 7,
    "XOR": 8, "PFD": 9, "INVERTER": 10, "TRANSMISSION_GATE": 11,
    "VIN": 12, "IIN": 13, "VOUT": 14, "IOUT": 15, "VB": 16, "IB": 17, "VCONT": 18,
    "VCLK": 19, "VCM": 20, "VREF": 21, "IREF": 22, "VRF": 23, "VLO": 24, "VIF": 25,
    "VBB": 26, "LOGICA": 27, "LOGICB": 28, "LOGICD": 29, "LOGICF": 30, "LOGICG": 31,
    "LOGICQ": 32, "LOGICQA": 33, "LOGICQB": 34, "VLATCH": 35, "VHOLD": 36,
    "VTRACK": 37, "VDD": 38, "VSS": 39, "TRUNCATE": 40,
}

PORT_VOCAB = {
    "D": 0, "G": 1, "S": 2, "B": 3, "C": 4, "E": 5, "P": 6, "N": 7,
    "A": 8, "VDD": 9, "VSS": 10, "Y": 11, "QA": 12, "QB": 13, "Q": 14,
}

SINGLE_NODE_TYPES = {
    "VIN", "IIN", "VOUT", "IOUT", "VB", "IB", "VCONT", "VCLK", "VCM",
    "VREF", "IREF", "VRF", "VLO", "VIF", "VBB", "LOGICA", "LOGICB",
    "LOGICD", "LOGICF", "LOGICG", "LOGICQ", "LOGICQA", "LOGICQB", "VLATCH",
    "VHOLD", "VTRACK", "VDD", "VSS", "TRUNCATE",
}


def get_type_port_index(node_name: str) -> Tuple[int, int, int]:
    # strip trailing digits for single-node ports like VIN1 / VOUT2
    bare = re.sub(r"\d+$", "", node_name)
    if node_name in SINGLE_NODE_TYPES or bare in SINGLE_NODE_TYPES:
        key = node_name if node_name in TYPE_VOCAB else bare
        return TYPE_VOCAB.get(key, -1), -1, -1

    match = re.match(r"^([A-Z]+)(\d*)_?([A-Z_a-z0-9]*)$", node_name)
    if not match:
        return -1, -1, -1
    prefix, idx_str, port_name = match.groups()
    type_id = TYPE_VOCAB.get(prefix, -1)
    if type_id < 0:
        return -1, -1, -1
    idx = int(idx_str) if idx_str else -1
    port_id = PORT_VOCAB.get(port_name, -1) if port_name else -1
    return type_id, port_id, idx


# ---------------------------------------------------------------------------
# AnalogGenie netlist / adjacency builders
# ---------------------------------------------------------------------------

TYPE_PREFIX = {
    "pmos4": "PM",
    "nmos4": "NM",
    "npn": "NPN",
    "pnp": "PNP",
    "resistor": "R",
    "capacitor": "C",
    "inductor": "L",
    "diode": "DIO",
    "XOR": "XOR",
    "PFD": "PFD",
    "INVERTER": "INVERTER",
    "TRANSMISSION_GATE": "TRANSMISSION_GATE",
}

DEVICE_PORTS = {
    "pmos4": ["D", "G", "S", "B"],
    "nmos4": ["D", "G", "S", "B"],
    "npn": ["C", "B", "E"],
    "pnp": ["C", "B", "E"],
    "resistor": ["P", "N"],
    "capacitor": ["P", "N"],
    "inductor": ["P", "N"],
    "diode": ["P", "N"],
    "XOR": ["A", "B", "VDD", "VSS", "Y"],
    "PFD": ["A", "B", "QA", "QB", "VDD", "VSS"],
    "INVERTER": ["A", "Q", "VDD", "VSS"],
    "TRANSMISSION_GATE": ["A", "B", "C", "VDD", "VSS"],
}


def normalize_port_name(raw: str) -> str:
    key = raw.strip().upper()
    aliases = {
        "DRAIN": "D", "GATE": "G", "SOURCE": "S", "BULK": "B", "BODY": "B",
        "SUB": "B", "B": "B", "D": "D", "G": "G", "S": "S",
        "PLUS": "P", "MINUS": "N", "P": "P", "N": "N",
        "A": "A", "Y": "Y", "Q": "Q", "QA": "QA", "QB": "QB",
        "C": "C", "E": "E", "VDD": "VDD", "VSS": "VSS",
        "ANODE": "P", "CATHODE": "N",
    }
    return aliases.get(key, key)


def classify_cell(cell: str) -> Optional[str]:
    c = cell.lower()
    rules = [
        ("transmission", "TRANSMISSION_GATE"),
        ("tgate", "TRANSMISSION_GATE"),
        ("inverter", "INVERTER"),
        ("inv", "INVERTER"),
        ("pfd", "PFD"),
        ("xor", "XOR"),
        ("pmos", "pmos4"),
        ("pch", "pmos4"),
        ("p_", "pmos4"),
        ("nmos", "nmos4"),
        ("nch", "nmos4"),
        ("n_", "nmos4"),
        ("npn", "npn"),
        ("pnp", "pnp"),
        ("res", "resistor"),
        ("rppoly", "resistor"),
        ("cap", "capacitor"),
        ("mim", "capacitor"),
        ("ind", "inductor"),
        ("diode", "diode"),
        ("dio", "diode"),
    ]
    for needle, dtype in rules:
        if needle in c:
            return dtype
    return None


def canonicalize_port_token(name: str) -> str:
    """Map schematic pin / net names onto AnalogGenie port vocabulary when possible."""
    raw = name.strip().upper().replace("<", "").replace(">", "")
    raw = re.sub(r"[\[\]/]", "", raw)
    # strip bus bit
    raw = re.sub(r"<\d+>$", "", raw)
    raw = re.sub(r"\d+$", lambda m: m.group(0), raw)  # keep trailing digits

    # Exact / prefix match against known single-node ports
    bare = re.sub(r"\d+$", "", raw)
    if raw in SINGLE_NODE_TYPES or bare in SINGLE_NODE_TYPES:
        return raw if raw in SINGLE_NODE_TYPES else f"{bare}{raw[len(bare):]}"
    # Common globals
    if raw in {"GND", "GROUND", "0", "VSS!", "AVSS"}:
        return "VSS"
    if raw in {"VDD!", "AVDD", "VDDA"}:
        return "VDD"
    return raw


def build_connection_matrix_from_components(
    components: Sequence[Tuple[str, str, List[str]]],
    ports: Sequence[str],
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """components: list of (inst_name, device_type, terminal_nets)."""
    nodes = list(ports)
    counters = defaultdict(int)
    component_to_nodes: Dict[str, Dict[str, Any]] = {}
    component_lists: Dict[str, List[Tuple[str, Tuple[str, str, List[str]]]]] = defaultdict(list)
    inst_map: Dict[str, str] = {}  # original inst -> base_name

    for original_name, component_type, terminal_nets in components:
        if component_type not in TYPE_PREFIX:
            continue
        counters[component_type] += 1
        natural_index = counters[component_type]
        prefix = TYPE_PREFIX[component_type]
        base_name = f"{prefix}{natural_index}"
        suffixes = DEVICE_PORTS[component_type]
        node_list = [base_name] + [f"{base_name}_{s}" for s in suffixes]
        nodes.extend(node_list)
        component_lists[component_type].append((base_name, (original_name, component_type, terminal_nets)))
        component_to_nodes[f"{original_name}_{natural_index}"] = {
            "base_name": base_name,
            "type": component_type,
            "node_list": node_list,
            "original_name": original_name,
            "terminal_nets": terminal_nets,
            "suffixes": suffixes,
        }
        inst_map[original_name] = base_name

    # Unique while preserving order
    seen = set()
    ordered_nodes = []
    for n in nodes:
        if n not in seen:
            seen.add(n)
            ordered_nodes.append(n)
    nodes = ordered_nodes
    matrix = pd.DataFrame(0, index=nodes, columns=nodes, dtype=int)

    for component_type, comp_list in component_lists.items():
        for base_name, _ in comp_list:
            for suffix in DEVICE_PORTS[component_type]:
                port_node = f"{base_name}_{suffix}"
                matrix.at[base_name, port_node] = 1
                matrix.at[port_node, base_name] = 1

    processed = defaultdict(int)
    net_connections: List[Tuple[str, str]] = []
    for original_name, component_type, terminal_nets in components:
        if component_type not in TYPE_PREFIX:
            continue
        processed[component_type] += 1
        natural_index = processed[component_type]
        info = component_to_nodes.get(f"{original_name}_{natural_index}")
        if not info:
            continue
        base_name = info["base_name"]
        port_nodes = [f"{base_name}_{s}" for s in info["suffixes"]]
        for port_node, net in zip(port_nodes, terminal_nets):
            net = canonicalize_port_token(net) if net else ""
            if not net or net.upper() in {"", "NC", "UNCONNECTED"}:
                continue
            if net in matrix.index:
                matrix.at[port_node, net] = 1
                matrix.at[net, port_node] = 1
            else:
                net_connections.append((port_node, net))

    net_dict: Dict[str, List[str]] = defaultdict(list)
    for conn, net in net_connections:
        net_dict[net].append(conn)
    for _, conn_list in net_dict.items():
        for i in range(len(conn_list)):
            for j in range(i + 1, len(conn_list)):
                a, b = conn_list[i], conn_list[j]
                if a in matrix.index and b in matrix.index:
                    matrix.at[a, b] = 1
                    matrix.at[b, a] = 1

    return matrix, inst_map


def read_analoggenie_cir(cir_path: Path, port_path: Optional[Path] = None) -> Tuple[pd.DataFrame, Dict[str, str]]:
    lines = cir_path.read_text().splitlines()
    components = []
    for line in lines:
        parts = line.strip().replace("(", "").replace(")", "").split()
        if len(parts) < 3:
            continue
        components.append((parts[0], parts[-1], parts[1:-1]))

    ports: List[str] = []
    if port_path and port_path.is_file():
        ports = port_path.read_text().strip().split()
    else:
        # Infer ports from nets that look like AnalogGenie ports
        guessed = set()
        for _, _, nets in components:
            for n in nets:
                c = canonicalize_port_token(n)
                bare = re.sub(r"\d+$", "", c)
                if c in SINGLE_NODE_TYPES or bare in SINGLE_NODE_TYPES:
                    guessed.add(c)
        ports = sorted(guessed)
    return build_connection_matrix_from_components(components, ports)


def schematic_to_components(schematic: Dict[str, Any]) -> Tuple[List[Tuple[str, str, List[str]]], List[str]]:
    """Convert virtuoso-bridge schematic.read() dict to AnalogGenie components + ports."""
    # Build pin -> net map from nets.connections which are typically "inst/term"
    pin_ports = []
    for pin_name, meta in (schematic.get("pins") or {}).items():
        pin_ports.append(canonicalize_port_token(pin_name))
    # Prefer semantic ports
    ports = []
    seen = set()
    for p in pin_ports:
        bare = re.sub(r"\d+$", "", p)
        if p in SINGLE_NODE_TYPES or bare in SINGLE_NODE_TYPES:
            if p not in seen:
                ports.append(p)
                seen.add(p)
    if "VDD" not in seen:
        # still allow later if net names match
        pass

    # Invert nets: for each instance terminal, find connected net
    term_to_net: Dict[Tuple[str, str], str] = {}
    for net_name, meta in (schematic.get("nets") or {}).items():
        for conn in meta.get("connections") or []:
            # formats: "I0/D", "I0 D", or "I0.D"
            m = re.match(r"^([^/.]+)[/.](.+)$", conn.strip())
            if not m:
                parts = conn.strip().split()
                if len(parts) == 2:
                    inst, term = parts
                else:
                    continue
            else:
                inst, term = m.group(1), m.group(2)
            term_to_net[(inst, normalize_port_name(term))] = canonicalize_port_token(net_name)

    components: List[Tuple[str, str, List[str]]] = []
    for inst in schematic.get("instances") or []:
        if inst.get("nlAction") == "ignore":
            continue
        dtype = classify_cell(inst.get("cell", ""))
        if dtype is None:
            continue
        name = inst["name"]
        terms = inst.get("terms") or {}
        # Prefer explicit term->net from instance dump; fall back to nets scan
        ordered = []
        for port in DEVICE_PORTS[dtype]:
            net = None
            # match by normalized term keys
            for tname, tnet in terms.items():
                if normalize_port_name(tname) == port:
                    net = canonicalize_port_token(tnet)
                    break
            if net is None:
                net = term_to_net.get((name, port), "")
            ordered.append(net or "")
        components.append((name, dtype, ordered))

    # Ensure global supplies present when referenced
    used_nets = {n for _, _, nets in components for n in nets if n}
    for g in ("VDD", "VSS"):
        if g in used_nets and g not in seen:
            ports.append(g)
            seen.add(g)
    return components, ports


# ---------------------------------------------------------------------------
# Feature builders
# ---------------------------------------------------------------------------


@dataclass
class CircuitGraph:
    adj: pd.DataFrame
    nodes: List[str]
    inst_map: Dict[str, str] = field(default_factory=dict)
    ds_paths: Dict[str, List[int]] = field(default_factory=dict)
    node_labels: Optional[np.ndarray] = None  # [N]
    circuit_type: int = 0
    circuit_id: int = 0
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def num_nodes(self) -> int:
        return len(self.nodes)


def load_ds_paths_csv(path: Path) -> Dict[str, List[int]]:
    if not path.is_file():
        return {}
    df = pd.read_csv(path)
    out: Dict[str, List[int]] = {}
    # expect columns like mos, D_VDD, D_VSS, S_VDD, S_VSS
    for _, row in df.iterrows():
        key = str(row.iloc[0])
        feats = []
        for v in row.iloc[1:5]:
            try:
                feats.append(int(float(v)))
            except Exception:
                feats.append(0)
        while len(feats) < 4:
            feats.append(0)
        out[key] = feats[:4]
    return out


def maybe_compute_ds_paths(adj: pd.DataFrame) -> Dict[str, List[int]]:
    """Best-effort DS path features via AnalogGenie analyzer; else empty."""
    try:
        ag_src = Path("/home/xylv@iaclab.ic/python_code/try_compress/AnalogGenie/preprocess/src")
        if str(ag_src) not in sys.path:
            sys.path.insert(0, str(ag_src))
        from analyzers.circuit_path_analyzer import CircuitPathAnalyzer  # type: ignore

        analyzer = CircuitPathAnalyzer(adj)
        results = analyzer.analyze_ds_to_power_paths()
        out: Dict[str, List[int]] = {}
        if not results:
            return out
        df = pd.DataFrame(results)
        # Flexible column mapping
        name_col = df.columns[0]
        for _, row in df.iterrows():
            feats = []
            for col in df.columns[1:5]:
                try:
                    feats.append(int(float(row[col])))
                except Exception:
                    feats.append(0)
            while len(feats) < 4:
                feats.append(0)
            out[str(row[name_col])] = feats[:4]
        return out
    except Exception as exc:
        print(f"[warn] ds_path analysis skipped: {exc}")
        return {}


def build_graph_node_features(
    nodes: Sequence[str],
    stoi: Dict[str, int],
    ds_paths: Dict[str, List[int]],
    node_labels: Optional[Sequence[int]] = None,
) -> torch.Tensor:
    """9-d discrete features matching ogbg_analog newgraphlabel training."""
    feats = []
    for i, name in enumerate(nodes):
        vocab_id = resolve_device_vocab_id(name, stoi)
        type_id, port_id, idx = get_type_port_index(name)
        base = [vocab_id, type_id, port_id, idx]
        dsp = ds_paths.get(name, [0, 0, 0, 0])
        label = int(node_labels[i]) if node_labels is not None else 0
        feats.append(base + list(dsp) + [label])
    return torch.tensor(feats, dtype=torch.long)


def build_node_embed_features(
    nodes: Sequence[str],
    stoi: Dict[str, int],
    circuit_type: int,
    circuit_id: int,
    adj: pd.DataFrame,
) -> torch.Tensor:
    """4-d continuous-like embeds matching ogbn_products_label training."""
    degrees = adj.values.sum(axis=1).astype(np.int64)
    feats = []
    for i, name in enumerate(nodes):
        vocab_id = resolve_device_vocab_id(name, stoi)
        feats.append([vocab_id, circuit_type, circuit_id, int(degrees[i])])
    return torch.tensor(feats, dtype=torch.float)


def adj_to_edge_index(adj: pd.DataFrame) -> torch.Tensor:
    src, dst = np.where(adj.values > 0)
    if len(src) == 0:
        return torch.zeros((2, 0), dtype=torch.long)
    edge_index = torch.tensor(np.stack([src, dst], axis=0), dtype=torch.long)
    edge_index = to_undirected(edge_index)
    return edge_index


def circuit_to_pyg_graph(
    circuit: CircuitGraph,
    stoi: Dict[str, int],
    *,
    for_task: str,
) -> Data:
    edge_index = adj_to_edge_index(circuit.adj)
    n = circuit.num_nodes
    if for_task == "graph":
        x = build_graph_node_features(
            circuit.nodes, stoi, circuit.ds_paths, circuit.node_labels
        )
        y = torch.tensor([circuit.circuit_type], dtype=torch.long)
        data = Data(x=x, edge_index=edge_index, y=y, num_nodes=n)
        data.idx = 0
        data.idx_of_ds = 0
        return data

    # node task
    x_embed = build_node_embed_features(
        circuit.nodes, stoi, circuit.circuit_type, circuit.circuit_id, circuit.adj
    )
    # structural ids required by ShaDowKHopSeqMapDataset
    dividend = 25000
    local = torch.arange(n) % dividend
    global_id = torch.arange(n) // dividend
    x = torch.stack([global_id, local], dim=-1)
    y = torch.zeros((n, 1), dtype=torch.long)
    if circuit.node_labels is not None:
        y[:, 0] = torch.tensor(circuit.node_labels, dtype=torch.long)
    data = Data(
        x=x,
        x_embed=x_embed,
        edge_index=edge_index,
        y=y,
        id=torch.arange(n),
        num_nodes=n,
    )
    return data


# ---------------------------------------------------------------------------
# Virtuoso I/O
# ---------------------------------------------------------------------------


def connect_virtuoso(env_file: Optional[str] = None):
    from virtuoso_bridge.client import VirtuosoClient
    from virtuoso_bridge.env import set_runtime_env_file

    if env_file:
        set_runtime_env_file(env_file)
    elif Path.home().joinpath(".virtuoso-bridge/.env").is_file():
        set_runtime_env_file(str(Path.home() / ".virtuoso-bridge/.env"))
    return VirtuosoClient()


def fetch_current_schematic(client, lib: Optional[str], cell: Optional[str]) -> Tuple[Dict[str, Any], str, str]:
    if lib and cell:
        data = client.schematic.read(lib, cell)
        return data, lib, cell

    skill = (
        "let((cv) "
        "cv = geGetEditCellView() "
        'if(cv sprintf(nil "%s|%s" cv~>libName cv~>cellName) ""))'
    )
    result = client.execute_skill(skill)
    if getattr(result, "errors", None):
        raise RuntimeError(f"resolve current cellview failed: {result.errors}")
    out = (getattr(result, "output", "") or "").strip().strip('"')
    if not out or "|" not in out:
        raise RuntimeError("No active schematic cellview. Open one in Virtuoso or pass --lib/--cell.")
    lib_name, cell_name = out.split("|", 1)
    data = client.schematic.read()  # current cellview, leave open
    return data, lib_name, cell_name


# ---------------------------------------------------------------------------
# Model loading / inference
# ---------------------------------------------------------------------------


def _resolve_epoch_dir(ckpt_dir: Path) -> Path:
    epochs = sorted(
        [p for p in ckpt_dir.glob("epoch_*") if p.is_dir()],
        key=lambda p: int(p.name.split("_")[-1]) if p.name.split("_")[-1].lstrip("-").isdigit() else -1,
    )
    if epochs:
        positive = [p for p in epochs if not p.name.endswith("_-1")]
        return positive[-1] if positive else epochs[-1]
    best = ckpt_dir / "best"
    if best.is_dir():
        be = sorted([p for p in best.glob("epoch_*") if p.is_dir()])
        if be:
            return be[-1]
    return ckpt_dir


def _find_mp_rank_state(epoch_dir: Path) -> Optional[Path]:
    """Locate DeepSpeed mp_rank_00_model_states.pt under an epoch directory."""
    direct = list(epoch_dir.glob("**/mp_rank_00_model_states.pt"))
    if direct:
        # Prefer deepest global_step_* path
        direct.sort(key=lambda p: str(p))
        return direct[-1]
    return None


def _load_state_dict(epoch_dir: Path) -> Dict[str, torch.Tensor]:
    """Load weights without consolidating ZeRO optimizer shards when possible."""
    model_pt = epoch_dir / "model.pt"
    if model_pt.is_file():
        print(f"[ckpt] loading {model_pt}")
        stat = torch.load(model_pt, map_location="cpu")
        return {(k[7:] if k.startswith("module.") else k): v for k, v in stat.items()}

    mp_rank = _find_mp_rank_state(epoch_dir)
    if mp_rank is not None:
        print(f"[ckpt] loading DeepSpeed client state {mp_rank}")
        blob = torch.load(mp_rank, map_location="cpu")
        if isinstance(blob, dict) and "module" in blob:
            stat = blob["module"]
        else:
            stat = blob
        return {(k[7:] if k.startswith("module.") else k): v for k, v in stat.items()}

    # Fallback: consolidate ZeRO shards (slow)
    print(f"[ckpt] consolidating ZeRO checkpoint under {epoch_dir}")
    from deepspeed.utils.zero_to_fp32 import get_fp32_state_dict_from_zero_checkpoint

    return get_fp32_state_dict_from_zero_checkpoint(str(epoch_dir))


def load_supervised_model(
    ckpt_dir: Path,
    *,
    num_labels: int,
    device: torch.device,
    stack_method: str = "short",
) -> Tuple[GraphGPTDoubleHeadsModel, Dict[str, Any], Any]:
    ckpt_dir = ckpt_dir.resolve()
    tok_cfg_path = ckpt_dir / "tokenization_config.json"
    model_cfg_path = ckpt_dir / "config.json"
    if not tok_cfg_path.is_file():
        raise FileNotFoundError(f"missing tokenization_config.json under {ckpt_dir}")
    with open(tok_cfg_path) as f:
        tok_cfg = json.load(f)

    # Fix relative name_or_path -> absolute under REPO_ROOT/data
    name_or_path = tok_cfg.get("name_or_path", "")
    node_dim = int(tok_cfg.get("semantics", {}).get("node", {}).get("dim", 0) or 0)
    if name_or_path and not Path(name_or_path).is_absolute():
        cand = (REPO_ROOT / name_or_path).resolve()
        # Graph supervised ckpts were trained with 9-d feats; the live
        # ``ogbg_analog/vocab`` may have been overwritten by a 1-d rebuild.
        # Prefer the matching 9-d vocab when needed.
        if node_dim >= 9:
            prefer = REPO_ROOT / "data/OGB/ogbg_analog_1024"
            if prefer.is_dir() and (prefer / tok_cfg.get("vocab_file", "vocab")).is_file():
                cand = prefer
        if cand.exists():
            tok_cfg["name_or_path"] = str(cand)
        else:
            alt = REPO_ROOT / "data/OGB/ogbn_products_label"
            if "ogbn_products" in name_or_path and alt.exists():
                tok_cfg["name_or_path"] = str(alt)
    # Ignore sentinel -1 in discrete node feats (port/type placeholders)
    if tok_cfg.get("semantics", {}).get("node", {}).get("ignored_val", "unset") in (None, "unset"):
        tok_cfg.setdefault("semantics", {}).setdefault("node", {})["ignored_val"] = -1

    print(f"[ckpt] vocab @ {tok_cfg['name_or_path']}/{tok_cfg.get('vocab_file','vocab')}", flush=True)
    vocab_builder.build_vocab(None, tok_cfg, rank=0, use_cache=True)

    print("[ckpt] building tokenizer ...", flush=True)
    tokenizer_cls = getattr(tokenizer, tok_cfg["tokenizer_class"])
    gtokenizer = tokenizer_cls(
        tok_cfg,
        stack_method=stack_method,
        loss_type=None,
        num_labels=num_labels,
    )

    with open(model_cfg_path) as f:
        raw_cfg = json.load(f)
    # Drop HF-only metadata keys that GraphGPTConfig may reject
    drop = {"transformers_version", "model_type", "architectures", "_name_or_path"}
    cfg_kwargs = {k: v for k, v in raw_cfg.items() if k not in drop}
    config = GraphGPTConfig(**cfg_kwargs)
    config.num_labels = num_labels
    config.problem_type = raw_cfg.get("problem_type", "single_label_classification")
    config.use_cache = False
    if hasattr(config, "model_type"):
        config.model_type = "graphgpt"

    print("[ckpt] constructing model ...", flush=True)
    model = GraphGPTDoubleHeadsModel(config)
    epoch_dir = _resolve_epoch_dir(ckpt_dir)
    print(f"[ckpt] loading weights from {epoch_dir} ...", flush=True)
    stat_dict = _load_state_dict(epoch_dir)
    missing, unexpected = model.load_state_dict(stat_dict, strict=False)
    print(f"[ckpt] missing={len(missing)} unexpected={len(unexpected)}", flush=True)
    model.to(device)
    model.eval()
    print(f"[ckpt] ready on {device}", flush=True)
    return model, tok_cfg, gtokenizer


def _batch_from_graphs(gtokenizer, graphs: List[Data], device: torch.device):
    dc = collator.DataCollatorForGSTCausal(
        tokenizer=gtokenizer,
        is_training=False,
        padding=True,
        max_length=1024,
        pad_to_multiple_of=8,
        return_tensors="pt",
    )
    batch = dc([(i, g) for i, g in enumerate(graphs)])
    out = {}
    for k, v in batch.items():
        if torch.is_tensor(v):
            out[k] = v.to(device)
        else:
            out[k] = v
    return out


def _forward_logits(model, batch: Dict[str, Any]):
    kwargs = {
        "input_ids": batch["input_ids"],
        "attention_mask": batch.get("attention_mask"),
        "position_ids": batch.get("position_ids"),
    }
    if "cls_idx" in batch:
        kwargs["cls_idx"] = batch["cls_idx"]
    if "embed" in batch:
        kwargs["inputs_raw_embeds"] = batch["embed"]
    # dummy labels keep shapes consistent for some heads; loss is unused
    if "graph_labels" in batch:
        kwargs["task_labels"] = batch["graph_labels"]
    elif "node_labels" in batch:
        kwargs["task_labels"] = batch["node_labels"]
    outputs = model(**kwargs)
    logits = outputs.task_logits if hasattr(outputs, "task_logits") else outputs.logits
    return logits


@torch.no_grad()
def predict_circuit_type(
    model,
    gtokenizer,
    graph: Data,
    device: torch.device,
) -> Tuple[int, np.ndarray]:
    batch = _batch_from_graphs(gtokenizer, [graph], device)
    logits = _forward_logits(model, batch)
    if logits.dim() > 2:
        logits = logits.mean(dim=1)
    probs = torch.softmax(logits[0].float(), dim=-1).cpu().numpy()
    pred = int(probs.argmax())
    return pred, probs


def _per_node_full_graphs(big_graph: Data) -> List[Data]:
    """One full-graph sample per node (good for small Virtuoso schematics)."""
    import copy

    graphs = []
    for i in range(big_graph.num_nodes):
        g = copy.copy(big_graph)
        g.root_n_id = i
        g.seed_node = i
        g.idx = i
        g.idx_of_ds = 0
        graphs.append(g)
    return graphs


@torch.no_grad()
def predict_node_labels(
    model,
    gtokenizer,
    big_graph: Data,
    tok_cfg: Dict[str, Any],
    device: torch.device,
    batch_size: int = 8,
) -> np.ndarray:
    # Small circuits: full-graph per-node. Large: ShaDow ego sampling as in training.
    use_full = big_graph.num_nodes <= 256
    if use_full:
        all_graphs = _per_node_full_graphs(big_graph)
        print(f"[node] full-graph inference on {big_graph.num_nodes} nodes")
    else:
        sampling = tok_cfg.get("sampling") or {
            "node_ego": {"depth_neighbors": [[1, 24]], "replace": False, "valid": 1}
        }
        dataset = ShaDowKHopSeqMapDataset(
            big_graph,
            sampling,
            pretrain_mode=False,
            sample_idx=torch.arange(big_graph.num_nodes),
            provide_sampler=False,
        )
        all_graphs = []
        for idx in range(big_graph.num_nodes):
            g = dataset[idx]
            if isinstance(g, tuple):
                g = g[1]
            g.idx = idx
            g.idx_of_ds = 0
            all_graphs.append(g)
        print(f"[node] ShaDow ego inference on {big_graph.num_nodes} nodes")

    preds = np.zeros(big_graph.num_nodes, dtype=np.int64)
    for start in range(0, len(all_graphs), batch_size):
        chunk = all_graphs[start : start + batch_size]
        batch = _batch_from_graphs(gtokenizer, chunk, device)
        logits = _forward_logits(model, batch)
        if logits.dim() > 2:
            logits = logits[:, -1, :]
        pred = torch.softmax(logits.float(), dim=-1).argmax(dim=-1).cpu().numpy()
        for i, g in enumerate(chunk):
            preds[int(g.idx)] = int(pred[i])
    return preds


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def build_circuit_from_args(args) -> CircuitGraph:
    inst_map: Dict[str, str] = {}
    meta: Dict[str, Any] = {}

    if args.adj_csv:
        adj = pd.read_csv(args.adj_csv, index_col=0)
        nodes = list(adj.index.astype(str))
        meta["source"] = f"adj_csv:{args.adj_csv}"
    elif args.cir:
        cir = Path(args.cir)
        port = Path(args.port) if args.port else cir.with_name(f"Port{cir.stem}.txt")
        if not port.is_file():
            # AnalogGenie: Port{id}.txt next to {id}.cir
            alt = cir.parent / f"Port{cir.stem}.txt"
            port = alt if alt.is_file() else None
        adj, inst_map = read_analoggenie_cir(cir, port)
        nodes = list(adj.index.astype(str))
        meta["source"] = f"cir:{cir}"
    else:
        client = connect_virtuoso(args.env_file)
        schematic, lib, cell = fetch_current_schematic(client, args.lib, args.cell)
        components, ports = schematic_to_components(schematic)
        if not components:
            raise RuntimeError(
                f"No supported devices found in {lib}/{cell}. "
                "Check PDK cell-name mapping in classify_cell()."
            )
        adj, inst_map = build_connection_matrix_from_components(components, ports)
        nodes = list(adj.index.astype(str))
        meta.update({"source": "virtuoso", "lib": lib, "cell": cell, "n_inst": len(components)})
        print(f"[virtuoso] {lib}/{cell}: {len(components)} devices, {len(nodes)} graph nodes, ports={ports}")

    ds_paths: Dict[str, List[int]] = {}
    if args.ds_paths_csv:
        ds_paths = load_ds_paths_csv(Path(args.ds_paths_csv))
    elif args.compute_ds_paths:
        ds_paths = maybe_compute_ds_paths(adj)

    return CircuitGraph(
        adj=adj,
        nodes=nodes,
        inst_map=inst_map,
        ds_paths=ds_paths,
        circuit_id=int(args.circuit_id),
        meta=meta,
    )


def run(args) -> Dict[str, Any]:
    os.chdir(REPO_ROOT)
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    _, stoi = create_device_vocabulary()

    circuit = build_circuit_from_args(args)
    if circuit.num_nodes == 0:
        raise RuntimeError("Empty circuit graph")
    if circuit.num_nodes > 512:
        raise RuntimeError(
            f"Graph has {circuit.num_nodes} nodes > node_scope 512; "
            "truncate / hierarchicalize before inference."
        )

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    circuit.adj.to_csv(out_dir / "Graph.csv")

    result: Dict[str, Any] = {"meta": circuit.meta, "num_nodes": circuit.num_nodes}

    # ---- node-level (subcircuit) ----
    node_preds = None
    if not args.skip_node:
        print(f"[node] loading {args.node_ckpt}")
        node_model, node_tok_cfg, node_tokenizer = load_supervised_model(
            Path(args.node_ckpt),
            num_labels=3,
            device=device,
        )
        # first pass: circuit_type unknown -> 0
        node_graph = circuit_to_pyg_graph(circuit, stoi, for_task="node")
        node_preds = predict_node_labels(
            node_model, node_tokenizer, node_graph, node_tok_cfg, device, batch_size=args.batch_size
        )
        circuit.node_labels = node_preds
        # summarize device-level (core nodes only)
        device_summary = []
        for i, name in enumerate(circuit.nodes):
            if "_" in name and not name.startswith("LOGIC"):
                # port node
                continue
            if re.match(r"^(NM|PM|NPN|PNP|R|C|L|DIO|XOR|PFD|INVERTER|TRANSMISSION_GATE)\d+$", name):
                device_summary.append(
                    {
                        "node": name,
                        "label": int(node_preds[i]),
                        "label_name": NODE_LABEL_NAMES.get(int(node_preds[i]), str(node_preds[i])),
                    }
                )
        result["subcircuits"] = {
            "per_node": [
                {"node": n, "label": int(node_preds[i]), "label_name": NODE_LABEL_NAMES.get(int(node_preds[i]), "?")}
                for i, n in enumerate(circuit.nodes)
            ],
            "devices": device_summary,
            "counts": {
                NODE_LABEL_NAMES[k]: int((node_preds == k).sum()) for k in (0, 1, 2)
            },
        }
        print("[node] label counts:", result["subcircuits"]["counts"])
        del node_model
        torch.cuda.empty_cache() if device.type == "cuda" else None

    # ---- graph-level (circuit type) ----
    if not args.skip_graph:
        print(f"[graph] loading {args.graph_ckpt}")
        graph_model, graph_tok_cfg, graph_tokenizer = load_supervised_model(
            Path(args.graph_ckpt),
            num_labels=14,
            device=device,
        )
        # Ensure tokenization dim matches 9 if config says so
        node_dim = graph_tok_cfg.get("semantics", {}).get("node", {}).get("dim", 9)
        g = circuit_to_pyg_graph(circuit, stoi, for_task="graph")
        if g.x.size(-1) != node_dim:
            # pad / trim
            if g.x.size(-1) < node_dim:
                pad = torch.zeros((g.num_nodes, node_dim - g.x.size(-1)), dtype=g.x.dtype)
                g.x = torch.cat([g.x, pad], dim=-1)
            else:
                g.x = g.x[:, :node_dim]
        # Clamp discrete feats to tokens present in the training vocab
        allowed = load_allowed_node_feat_values(
            Path(graph_tok_cfg["name_or_path"]),
            graph_tok_cfg.get("vocab_file", "vocab"),
        )
        if allowed:
            g.x = clamp_discrete_node_feats(g.x, allowed, unk_col0=stoi["<UNK>"])
        pred, probs = predict_circuit_type(graph_model, graph_tokenizer, g, device)
        circuit.circuit_type = pred
        result["circuit_type"] = {
            "label": pred,
            "label_name": CIRCUIT_TYPE_NAMES[pred] if pred < len(CIRCUIT_TYPE_NAMES) else str(pred),
            "probs": {CIRCUIT_TYPE_NAMES[i]: float(probs[i]) for i in range(len(probs))},
        }
        print(
            f"[graph] circuit type = {pred} ({result['circuit_type']['label_name']}), "
            f"p={probs[pred]:.3f}"
        )
        del graph_model
        torch.cuda.empty_cache() if device.type == "cuda" else None

        # optional second pass for nodes with known circuit type
        if node_preds is not None and args.refine_node and not args.skip_node:
            print("[node] refine with predicted circuit_type ...")
            node_model, node_tok_cfg, node_tokenizer = load_supervised_model(
                Path(args.node_ckpt), num_labels=3, device=device
            )
            node_graph = circuit_to_pyg_graph(circuit, stoi, for_task="node")
            node_preds = predict_node_labels(
                node_model, node_tokenizer, node_graph, node_tok_cfg, device, batch_size=args.batch_size
            )
            circuit.node_labels = node_preds
            result["subcircuits"]["per_node"] = [
                {
                    "node": n,
                    "label": int(node_preds[i]),
                    "label_name": NODE_LABEL_NAMES.get(int(node_preds[i]), "?"),
                }
                for i, n in enumerate(circuit.nodes)
            ]
            result["subcircuits"]["counts"] = {
                NODE_LABEL_NAMES[k]: int((node_preds == k).sum()) for k in (0, 1, 2)
            }
            print("[node] refined counts:", result["subcircuits"]["counts"])

    with open(out_dir / "result.json", "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"[done] wrote {out_dir / 'result.json'}")
    return result


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_argument_group("circuit source (pick one)")
    src.add_argument("--lib", default=None, help="Virtuoso library (with --cell)")
    src.add_argument("--cell", default=None, help="Virtuoso cell (with --lib)")
    src.add_argument("--cir", default=None, help="Offline AnalogGenie .cir netlist")
    src.add_argument("--port", default=None, help="Offline Port*.txt (optional)")
    src.add_argument("--adj-csv", default=None, help="Offline AnalogGenie Graph*.csv adjacency")
    src.add_argument("--env-file", default=None, help="virtuoso-bridge .env path")

    model = p.add_argument_group("models")
    model.add_argument("--graph-ckpt", default=str(DEFAULT_GRAPH_CKPT))
    model.add_argument("--node-ckpt", default=str(DEFAULT_NODE_CKPT))
    model.add_argument("--skip-graph", action="store_true")
    model.add_argument("--skip-node", action="store_true")
    model.add_argument("--refine-node", action="store_true", help="re-run node model after graph type pred")
    model.add_argument("--batch-size", type=int, default=8)
    model.add_argument("--cpu", action="store_true")

    feat = p.add_argument_group("features")
    feat.add_argument("--ds-paths-csv", default=None, help="Graph*_ds_paths.csv")
    feat.add_argument("--compute-ds-paths", action="store_true", help="run AnalogGenie path analyzer")
    feat.add_argument("--circuit-id", type=int, default=0)

    p.add_argument("--output-dir", default=str(REPO_ROOT / "exp/virtuoso_e2e_out"))
    return p


def main():
    args = build_argparser().parse_args()
    if not (args.adj_csv or args.cir or True):
        pass
    run(args)


if __name__ == "__main__":
    main()
