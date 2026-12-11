from qgis.core import QgsProcessingProvider

from .shortest_path import ShortestPath


class TurnRoutingProvider(QgsProcessingProvider):
    def id(self):
        return "turnrouting"

    def name(self):
        return "Turn-Aware Routing"

    def loadAlgorithms(self):
        self.addAlgorithm(ShortestPath())
