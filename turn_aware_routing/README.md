# Turn-Aware Routing for QGIS

Find a least-cost route on a local network of directed road segments, with prohibited and penalized turns. The output contains the traversed lines in sequence, their individual costs, turn penalties, and the cumulative cost. Sort by `sequence` to inspect traversal order.

## Install and try the example

1. In QGIS 3.44, open **Plugins → Manage and Install Plugins → Install from ZIP** and select the release ZIP.
2. Extract `examples/` from the ZIP to a local folder. Load `roads.geojson` and `turns.csv` as vector layers. Keep `turns.csvt` beside the CSV so the OGR provider reads the penalty column as numeric.
3. In the Processing Toolbox, run **Turn-Aware Routing → Road network → Shortest path with turn restrictions**. Set the origin to `A` and the destination to `D`.
4. Leave the turn table empty to get `direct → exit` at cost 2. Then choose the example table and select `in_road`, `out_road`, and `penalty` in the three turn-field selectors. The constrained route is `detour → approach → exit` at cost 8.

## Input requirements

- Use one directed road per line feature. Provide unique road IDs, start and end junction IDs, and finite, nonnegative costs. To allow reverse travel, provide a separate feature with a distinct road ID. IDs determine network topology. Crossing geometries do not create junctions.
- Each rule references two adjacent directed road IDs. A NULL penalty prohibits the turn. A nonnegative penalty adds to the total. Turns absent from the table cost zero. Use the same units for segment costs and turn penalties.
- Start and end IDs must exist in the network. If they coincide, the route has zero traversals and zero cost. If the destination is unreachable, the algorithm reports an error.

## Method and verification

The solver uses Dijkstra's algorithm with the incoming directed road as the routing state. It generates legal transitions on demand. The edge-based model is discussed by [Vanhove and Fack](https://doi.org/10.1016/j.orl.2012.06.001) and [Geisberger and Vetter](https://ae.iti.kit.edu/download/turn_ch.pdf). This version implements the edge-state baseline.

Five Python tests verify hand examples, invalid inputs, and 3,600 origin–destination pairs against a separately implemented relaxation reference. The ZIP smoke test ran in QGIS 3.44.8 on Windows using a temporary profile and the included example.

License: GPL-2.0-or-later.
