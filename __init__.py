# SPDX-FileCopyrightText: 2026 losiii
#
# SPDX-License-Identifier: GPL-3.0-or-later

# EM4 Prototype Tool by losiii: Emergency 4 prototypes (.e4p) and their
# lights in Blender. A Blender extension: name, version and licence are in
# blender_manifest.toml. Bug reports and questions go to losiii. See
# readme.txt.

if "bpy" in locals():
    # Blender runs this file again when the add-on is enabled after its files
    # changed (a new version installed over the old one without a restart).
    # Forget every module of the add-on - also those only imported inside
    # functions, like shapes - so the imports below load all of them from the
    # new files: old and new code must never run together (1.4 got the new
    # operators with the old shapes, and Recalculate failed).
    import sys as _sys
    for _name in [_n for _n in _sys.modules if _n.startswith(__name__ + ".")]:
        del _sys.modules[_name]
        globals().pop(_name[len(__name__) + 1:], None)
    del _sys

import bpy
from bpy.app.handlers import persistent

from . import e4pfile
from . import gamedata
from . import properties
from . import polygons
from . import export_e4p
from . import import_e4p
from . import preview
from . import operators
from . import ui
from . import features
from . import commands
from . import protoattrs
from . import unitfile
from . import workbench
from . import presets
from . import prototype  # noqa: F401  (New Prototype, used by export)
from . import autorig
from . import parts
from . import lighttools
from . import vehicle


def _fill_all_texture_names():
    """Older .blend files only have the legacy texture enums: copy them to
    the texture name fields once."""
    for ob in bpy.data.objects:
        ls = getattr(ob, "light_settings", None)
        if ls is not None and ls.enable and ob.library is None:
            properties.fill_texture_names(ls)


@persistent
def _on_load(_dummy=None):
    preview.clear_texture_cache()
    preview.reset_error()
    _fill_all_texture_names()


def _first_run():
    try:
        _fill_all_texture_names()
    except AttributeError:      # restricted context during start-up: retry
        return 0.5
    return None


# the older versions, installed as legacy add-ons: EM4 Blender Lights 3.x
# (em4blenderlights) and EM4 Prototype Tool 1.x (em4prototypetool). They
# register the same settings and tools, so only one may run
_OLD_MODULES = ("em4blenderlights", "em4prototypetool")


def old_versions_enabled():
    addons = bpy.context.preferences.addons
    return [m for m in _OLD_MODULES if m != __package__ and m in addons]


def register():
    old = old_versions_enabled()
    if old:
        raise RuntimeError(
            "EM4 Prototype Tool: disable the older version first - the add-on 'EM4 Blender "
            "Lights' or 'EM4 Prototype Tool 1.x' (module %s) in Preferences > Add-ons, then "
            "enable this one again. Both use the same settings, so they cannot run together; "
            "your .blend files keep all their lights" % ", ".join(old))
    if "io_scene_e4p" in bpy.context.preferences.addons:
        print("EM4 Prototype Tool: the old 'Emergency4 (.e4p)' add-on is enabled - "
              "disable it, both use the same light settings")
    properties.register()
    preview.register()
    operators.register()
    ui.register()
    features.register()
    commands.register()
    protoattrs.register()
    unitfile.register()
    workbench.register()
    presets.register()
    autorig.register()
    parts.register()
    lighttools.register()
    vehicle.register()
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_first_run, first_interval=0.1)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if bpy.app.timers.is_registered(_first_run):
        bpy.app.timers.unregister(_first_run)
    vehicle.unregister()
    lighttools.unregister()
    parts.unregister()
    autorig.unregister()
    presets.unregister()
    workbench.unregister()
    unitfile.unregister()
    protoattrs.unregister()
    commands.unregister()
    features.unregister()
    ui.unregister()
    operators.unregister()
    preview.unregister()
    properties.unregister()


if __name__ == "__main__":
    register()
