from lilt.ui.iconfont import FONT_ICONS
from lilt.ui.icons import SVG, icon


def test_all_icons_render(app):
    for name in sorted(set(SVG) | set(FONT_ICONS)):
        assert not icon(name, "#FFFFFF", 18).isNull()
