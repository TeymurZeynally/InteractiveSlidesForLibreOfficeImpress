"""A bright panel at the bottom of every screen, like the panel of a desktop. The show must cover it."""
import gi

gi.require_version('Gtk', '3.0')
gi.require_version('GtkLayerShell', '0.1')
from gi.repository import Gdk, Gtk, GtkLayerShell as Layer  # noqa: E402

display = Gdk.Display.get_default()
for i in range(display.get_n_monitors()):
    window = Gtk.Window()
    Layer.init_for_window(window)
    Layer.set_namespace(window, 'dock')
    Layer.set_layer(window, Layer.Layer.TOP)
    Layer.set_monitor(window, display.get_monitor(i))
    for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT, Layer.Edge.BOTTOM):
        Layer.set_anchor(window, edge, True)
    Layer.auto_exclusive_zone_enable(window)
    label = Gtk.Label(label='PANEL  PANEL  PANEL')
    label.set_size_request(-1, 50)
    window.add(label)
    style = Gtk.CssProvider()
    style.load_from_data(b'window { background: #c0f; color: #fff; font-size: 24px; }')
    window.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    window.show_all()
Gtk.main()
