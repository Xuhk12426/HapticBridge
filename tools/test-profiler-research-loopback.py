#!/usr/bin/env python3
"""Controlled local privacy regression: no external request or sensitive payload."""
import http.server
import importlib.util
import os
import pathlib
import threading
import urllib.error

sp=importlib.util.spec_from_file_location("api",pathlib.Path(__file__).with_name("qualify-liquid-audio-api.py"))
api=importlib.util.module_from_spec(sp)
sp.loader.exec_module(api)
hits=[]

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        hits.append(self.path)
        if self.path=="/redirect":
            self.send_response(302)
            self.send_header("Location","/target")
            self.end_headers()
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
srv=http.server.HTTPServer(("127.0.0.1",0),Handler)
threading.Thread(target=srv.serve_forever,daemon=True).start()
try:
    os.environ["http_proxy"]="http://127.0.0.1:1"
    os.environ["no_proxy"]=""
    base="http://127.0.0.1:"+str(srv.server_port)
    assert api.get(base,"/health")=={"ok":True}
    try:
        api.get(base,"/redirect")
    except urllib.error.HTTPError as err:
        assert err.code==302
    else:
        raise AssertionError("redirect followed")
    for url in ("http://example.invalid:80","http://localhost:80","http://127.0.0.1","http://a@127.0.0.1:80","file:///tmp/x"):
        try:
            api.local_open(url)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted nonliteral loopback")
    assert hits==["/health","/redirect"],hits
    print("PASS explicit loopback, proxy bypass and redirect rejection; nonloopback denied")
finally:
    srv.shutdown()
    srv.server_close()
