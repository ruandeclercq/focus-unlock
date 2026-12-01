"""Capture a real notification request on an isolated session bus."""

import json
import subprocess
import sys

from gi.repository import Gio, GLib


interface = Gio.DBusNodeInfo.new_for_xml("""
<node>
  <interface name="org.freedesktop.Notifications">
    <method name="Notify">
      <arg type="s" direction="in"/><arg type="u" direction="in"/>
      <arg type="s" direction="in"/><arg type="s" direction="in"/>
      <arg type="s" direction="in"/><arg type="as" direction="in"/>
      <arg type="a{sv}" direction="in"/><arg type="i" direction="in"/>
      <arg type="u" direction="out"/>
    </method>
  </interface>
</node>
""").interfaces[0]
loop = GLib.MainLoop()
received = []
child = None


def on_call(connection, sender, object_path, interface_name, method, parameters, invocation):
    app, replaces_id, icon, summary, body, actions, hints, timeout = parameters.unpack()
    received.append({"app": app, "summary": summary, "body": body, "hints": hints})
    invocation.return_value(GLib.Variant("(u)", (1,)))


def on_acquired(connection, name):
    global child
    connection.register_object("/org/freedesktop/Notifications", interface, on_call)
    child = subprocess.Popen([sys.executable, sys.argv[1], "--test-notification"])


def poll_child():
    if child is not None and child.poll() is not None:
        loop.quit()
        return False
    return True


owner = Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.Notifications",
                         Gio.BusNameOwnerFlags.NONE, None, on_acquired, None)
GLib.timeout_add(20, poll_child)
loop.run()
Gio.bus_unown_name(owner)
print(json.dumps(received))
sys.exit(child.returncode)
