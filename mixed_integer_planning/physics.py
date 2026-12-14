"""Conditional passive line physics for the one-candidate design."""

import networkx as nx
import numpy as np
import pandas as pd
import xarray as xr

from src.dispatch import require

ANGLE_SCALE = 1000  # mrad per rad
FLOW_TOL = 1e-5


def branch_graph(lines, buses):
    graph = nx.Graph()
    graph.add_nodes_from(buses)
    for name, line in lines.iterrows():
        graph.add_edge(line.bus0, line.bus1, name=name, drop=ANGLE_SCALE * line.x * line.s_nom / 115**2)
    return graph


def angle_bounds(network):
    """Bound each possible island by the sum of rated drops in its supergraph."""
    buses = network.buses.index[network.buses.carrier == "AC"]
    graph = branch_graph(network.lines, buses)
    bounds = pd.Series(0.0, index=buses)
    references = []
    for component in nx.connected_components(graph):
        bounds.loc[list(component)] = sum(d["drop"] for _, _, d in graph.subgraph(component).edges(data=True))
        references.append(min(component))
    return graph, bounds, references


def conditional_flows(network, model, built):
    """Replace PyPSA's supergraph cycle constraints with conditional angle laws."""
    if "Kirchhoff-Voltage-Law" in model.constraints:
        model.remove_constraints("Kirchhoff-Voltage-Law")
    require("Kirchhoff-Voltage-Law" not in model.constraints, "Inappropriate cycle constraints")
    graph, bounds, references = angle_bounds(network)
    bus_dim = pd.Index(bounds.index, name="angle_bus")
    limits = xr.DataArray(bounds.to_numpy(), coords=[bus_dim])
    theta = model.add_variables(lower=-limits, upper=limits,
                                coords=[network.snapshots, bus_dim], name="Bus-angle-mrad")
    model.add_constraints(theta.sel(angle_bus=references) == 0, name="Angle-reference")
    big_m = {}
    for name, line in network.lines.iterrows():
        flow = model["Line-s"].sel(name=name, drop=True)
        b = 115**2 / (ANGLE_SCALE * line.x)
        difference = (theta.sel(angle_bus=line.bus0, drop=True)
                      - theta.sel(angle_bus=line.bus1, drop=True))
        residual = flow - b * difference
        if not name.endswith("/Bypass"):
            model.add_constraints(residual == 0, name=f"Angle-law/{name}")
            continue
        rated = line.s_nom
        model.add_constraints(flow <= rated * built, name=f"Build-upper/{name}")
        model.add_constraints(flow >= -rated * built, name=f"Build-lower/{name}")
        # When off, flow is zero. A surviving path bounds the angle difference
        # more tightly than the independent bus bounds do.
        original = graph.copy()
        original.remove_edge(line.bus0, line.bus1)
        span = bounds[line.bus0] + bounds[line.bus1]
        if nx.has_path(original, line.bus0, line.bus1):
            span = min(span, nx.shortest_path_length(original, line.bus0, line.bus1, weight="drop"))
        big_m[name] = b * span
        model.add_constraints(residual <= big_m[name] * (1 - built), name=f"Angle-upper/{name}")
        model.add_constraints(residual >= -big_m[name] * (1 - built), name=f"Angle-lower/{name}")
    return big_m


def validate_flows(network, built):
    model = network.model
    angles = model["Bus-angle-mrad"].solution.to_pandas()
    _, bounds, references = angle_bounds(network)
    require((angles.abs() <= bounds + FLOW_TOL).all().all(), "Angle outside valid bounds")
    require((angles[references].abs() <= FLOW_TOL).all().all(), "Reference angle is nonzero")
    for name, line in network.lines.iterrows():
        flow = network.lines_t.p0[name]
        if name.endswith("/Bypass") and not built:
            require(flow.abs().max() <= FLOW_TOL, "Unbuilt line has flow")
        else:
            expected = 115**2 * (angles[line.bus0] - angles[line.bus1]) / (ANGLE_SCALE * line.x)
            require(np.max(np.abs(flow - expected)) <= FLOW_TOL, f"Angle mismatch: {name}")
