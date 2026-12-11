def classFactory(iface):
    from qgis.core import QgsApplication
    from .provider import TurnRoutingProvider

    class TurnRoutingPlugin:
        def __init__(self):
            self.provider = TurnRoutingProvider()

        def initGui(self):
            QgsApplication.processingRegistry().addProvider(self.provider)

        def unload(self):
            QgsApplication.processingRegistry().removeProvider(self.provider)

    return TurnRoutingPlugin()
