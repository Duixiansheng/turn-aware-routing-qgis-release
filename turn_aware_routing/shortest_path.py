"""QGIS Processing interface for the turn-aware shortest path solver."""

from qgis.PyQt.QtCore import QMetaType
from qgis.core import (
    QgsFeature,
    QgsFeatureRequest,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingOutputNumber,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterString,
    QgsVariantUtils,
)

from .routing import Road, RoadNetwork


def identifier(value):
    if QgsVariantUtils.isNull(value) or not str(value).strip():
        raise ValueError("Network IDs must be nonempty")
    return str(value).strip()


class ShortestPath(QgsProcessingAlgorithm):
    def name(self):
        return "shortestpath"

    def displayName(self):
        return "Shortest path with turn restrictions"

    def group(self):
        return "Road network"

    def groupId(self):
        return "roadnetwork"

    def createInstance(self):
        return ShortestPath()

    def shortHelpString(self):
        return (
            "Each line feature is one directed road segment, with unique road ID, "
            "start and end junction IDs, and a nonnegative numeric cost. Reverse travel "
            "requires a separate feature with its own ID. Geometry is preserved as stored. "
            "In the optional turn table, a NULL penalty prohibits a turn and an unlisted turn "
            "has zero penalty. Road and turn costs must use the same unit. The result contains "
            "one line per traversal, with sequence and cumulative cost fields."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterFeatureSource("ROADS", "Directed road segments", [QgsProcessing.TypeVectorLine]))
        for key, label, default in (
            ("ROAD_ID", "Road ID field", "road_id"),
            ("FROM_NODE", "Start junction field", "from_node"),
            ("TO_NODE", "End junction field", "to_node"),
            ("ROAD_COST", "Road cost field", "cost"),
        ):
            field_type = QgsProcessingParameterField.Numeric if key == "ROAD_COST" else QgsProcessingParameterField.Any
            self.addParameter(QgsProcessingParameterField(key, label, default, "ROADS", field_type))
        self.addParameter(QgsProcessingParameterString("ORIGIN", "Origin junction ID"))
        self.addParameter(QgsProcessingParameterString("DESTINATION", "Destination junction ID"))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "TURNS", "Turn rules table", [QgsProcessing.TypeVector], optional=True
        ))
        for key, label in (
            ("IN_ROAD", "Incoming road ID field"), ("OUT_ROAD", "Outgoing road ID field"),
            ("PENALTY", "Turn penalty field (NULL prohibits turn)"),
        ):
            field_type = QgsProcessingParameterField.Numeric if key == "PENALTY" else QgsProcessingParameterField.Any
            self.addParameter(QgsProcessingParameterField(
                key, label, parentLayerParameterName="TURNS", type=field_type, optional=True
            ))
        self.addParameter(QgsProcessingParameterFeatureSink("OUTPUT", "Ordered route segments", QgsProcessing.TypeVectorLine))
        self.addOutput(QgsProcessingOutputNumber("TOTAL_COST", "Total route cost"))

    def processAlgorithm(self, parameters, context, feedback):
        roads = self.parameterAsSource(parameters, "ROADS", context)
        if roads is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, "ROADS"))
        fields = [self.parameterAsString(parameters, key, context)
                  for key in ("ROAD_ID", "FROM_NODE", "TO_NODE", "ROAD_COST")]
        if any(roads.fields().lookupField(field) < 0 for field in fields):
            raise QgsProcessingException("Select four valid road fields")

        road_by_id = {}
        fid_by_id = {}
        request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
        request.setSubsetOfAttributes(fields, roads.fields())
        for feature in roads.getFeatures(request):
            if feedback.isCanceled():
                return {}
            try:
                road_id, start, end = (identifier(feature[field]) for field in fields[:3])
                if road_id in road_by_id:
                    raise ValueError(f"Duplicate road ID: {road_id}")
                road_by_id[road_id] = Road(road_id, start, end, float(feature[fields[3]]))
                fid_by_id[road_id] = feature.id()
            except (ValueError, TypeError) as error:
                raise QgsProcessingException(f"Road feature {feature.id()}: {error}") from error

        turns = self.parameterAsSource(parameters, "TURNS", context)
        penalties = {}
        if turns is not None:
            turn_fields = [self.parameterAsString(parameters, key, context)
                           for key in ("IN_ROAD", "OUT_ROAD", "PENALTY")]
            if any(turns.fields().lookupField(field) < 0 for field in turn_fields):
                raise QgsProcessingException("Select the incoming, outgoing and penalty fields for the turn table")
            request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
            request.setSubsetOfAttributes(turn_fields, turns.fields())
            for feature in turns.getFeatures(request):
                if feedback.isCanceled():
                    return {}
                try:
                    pair = tuple(identifier(feature[field]) for field in turn_fields[:2])
                    if pair in penalties:
                        raise ValueError(f"Duplicate turn rule: {pair}")
                    value = feature[turn_fields[2]]
                    penalties[pair] = None if QgsVariantUtils.isNull(value) else float(value)
                except (ValueError, TypeError) as error:
                    raise QgsProcessingException(f"Turn rule feature {feature.id()}: {error}") from error

        try:
            route = RoadNetwork(road_by_id.values(), penalties).shortest_path(
                self.parameterAsString(parameters, "ORIGIN", context).strip(),
                self.parameterAsString(parameters, "DESTINATION", context).strip(),
            )
        except (ValueError, OverflowError) as error:
            raise QgsProcessingException(str(error)) from error
        if route is None:
            raise QgsProcessingException("No route satisfies the network and turn rules")
        if feedback.isCanceled():
            return {}

        fids = {fid_by_id[road] for road in route.road_ids}
        request = QgsFeatureRequest().setFilterFids(list(fids)).setNoAttributes()
        geometries = {feature.id(): feature.geometry() for feature in roads.getFeatures(request)} if fids else {}
        for road_id in route.road_ids:
            geometry = geometries.get(fid_by_id[road_id])
            if geometry is None or geometry.isEmpty():
                raise QgsProcessingException(f"Route road {road_id!r} has no geometry")

        output_fields = QgsFields()
        for name, kind in (
            ("sequence", QMetaType.Int), ("road_id", QMetaType.QString), ("from_node", QMetaType.QString),
            ("to_node", QMetaType.QString), ("road_cost", QMetaType.Double), ("turn_cost", QMetaType.Double),
            ("total_cost", QMetaType.Double),
        ):
            output_fields.append(QgsField(name, kind))
        sink, destination = self.parameterAsSink(
            parameters, "OUTPUT", context, output_fields, roads.wkbType(), roads.sourceCrs()
        )
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "OUTPUT"))
        previous = None
        running_cost = 0.0
        for position, road_id in enumerate(route.road_ids, start=1):
            road = road_by_id[road_id]
            penalty = penalties.get((previous, road_id), 0.0)
            running_cost = running_cost + road.cost + penalty
            feature = QgsFeature(output_fields)
            feature.setGeometry(geometries[fid_by_id[road_id]])
            feature.setAttributes([position, road_id, road.start, road.end, road.cost, penalty, running_cost])
            if not sink.addFeature(feature, QgsFeatureSink.FastInsert):
                raise QgsProcessingException(self.writeFeatureError(sink, parameters, "OUTPUT"))
            previous = road_id
        sink.finalize()
        return {"OUTPUT": destination, "TOTAL_COST": route.cost}
