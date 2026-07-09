class ConjunctionError(Exception):
    """Base error for conjunction workbench."""


class ScenarioError(ConjunctionError):
    """Invalid scenario or CDM input."""


class ManifestError(ConjunctionError):
    """Invalid or missing manifest."""
