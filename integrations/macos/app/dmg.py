# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Settings of dmgbuild for the disk image of Secretum.app (TR-02); run by build.sh.

dmgbuild writes the layout of the window itself: the Finder is not asked, so the build needs
no permission of macOS. The pictures are drawn from the SVG files beside them.
"""

from pathlib import Path

APP = Path(defines["app"])  # type: ignore[name-defined]  # noqa: F821 (given by dmgbuild)
IMAGES = Path(defines["images"])  # type: ignore[name-defined]  # noqa: F821

files = [str(APP)]
symlinks = {"Applications": "/Applications"}
format = "UDZO"
icon = defines["icon"]  # type: ignore[name-defined]  # noqa: F821
background = str(IMAGES / "background.png")  # and background@2x.png
window_rect = ((200, 300), (640, 400))
default_view = "icon-view"
show_status_bar = show_tab_view = show_toolbar = show_pathbar = show_sidebar = False
arrange_by = None
icon_size = 128
text_size = 13
icon_locations = {APP.name: (170, 200), "Applications": (470, 200)}
