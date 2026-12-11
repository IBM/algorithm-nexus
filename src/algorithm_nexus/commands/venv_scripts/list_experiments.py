# Copyright IBM Corp. 2026
# SPDX-License-Identifier: Apache-2.0

"""Dump every experiment in ado's actuator registry as JSON on the last stdout line.

This script is executed with the Python interpreter of a validation venv (not of
algorithm-nexus itself), so it must only depend on ado-core and the standard library.
Registry initialisation may print to stdout, so callers must only parse the last line.
"""

import json

from ado.modules.actuators.registry import ActuatorRegistry

registry = ActuatorRegistry.globalRegistry()
experiments = [
    {
        "actuatorIdentifier": actuator_id,
        "experimentIdentifier": experiment.identifier,
        "version": experiment.version,
        "targetProperties": [t.identifier for t in experiment.targetProperties],
    }
    for actuator_id in sorted(registry.actuatorIdentifierMap)
    for experiment in registry.catalogForActuatorIdentifier(actuator_id).experiments
]
print()
print(json.dumps(experiments))
