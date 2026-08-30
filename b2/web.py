"""Password-protected local web chat, diagnostics, Wi-Fi, and data export."""
import base64, hmac, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

TEMPLATE_PATH = Path(__file__).parent / "templates" / "dashboard.html"

def load_page_template():
    try:
        return TEMPLATE_PATH.read_bytes()
    except OSError as error:
        print(f"Warning: could not read template file {TEMPLATE_PATH}: {error}")
        return b"<!doctype html><html><body><h1>B2 Control Deck Template Error</h1></body></html>"

PAGE = load_page_template()


def _session_sort_key(path):
    try:
        date, number = path.stem.rsplit("-", 1)
        return date, int(number)
    except (ValueError, TypeError):
        return "", -1

def start_web(on_message, get_status, get_memory, wifi_scan, wifi_connect, get_camera, get_audio, set_audio, get_devices, get_config, set_config, get_llm_routes=None, set_llm_routes=None):
    password=os.environ.get("B2_WEB_PASSWORD")
    if not password: print("Web dashboard disabled: B2_WEB_PASSWORD is not set."); return None
    username=os.environ.get("B2_WEB_USERNAME","admin"); host=os.environ.get("B2_WEB_HOST","0.0.0.0"); port=int(os.environ.get("B2_WEB_PORT","8088")); log_file=os.environ.get("B2_LOG_FILE","/var/log/b2-droid/app.log"); log_dir=Path(os.environ.get("B2_LOG_DIR","/var/log/b2-droid"))
    class Handler(BaseHTTPRequestHandler):
        def auth(self):
            try:
                scheme,value=self.headers.get("Authorization","").split(" ",1); user,supplied=base64.b64decode(value).decode().split(":",1)
                return scheme.lower()=="basic" and hmac.compare_digest(user,username) and hmac.compare_digest(supplied,password)
            except (ValueError,UnicodeError): return False
        def send(self,code,body,content="application/json",attachment=None):
            self.send_response(code); self.send_header("Content-Type",content); self.send_header("Cache-Control","no-store")
            if attachment:self.send_header("Content-Disposition",f'attachment; filename="{attachment}"')
            self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
        def allowed(self):
            if self.auth():return True
            self.send_response(401); self.send_header("WWW-Authenticate",'Basic realm="B2 adult dashboard"'); self.send_header("Content-Length","0"); self.end_headers(); return False
        def payload(self):return json.loads(self.rfile.read(min(int(self.headers.get("Content-Length","0")),4096)))
        def do_GET(self):
            if not self.allowed():return
            try:
                if self.path=="/":return self.send(200,PAGE,"text/html; charset=utf-8")
                if self.path=="/api/status":data=get_status()
                elif self.path=="/api/memory":data=get_memory()
                elif self.path=="/api/audio":data=get_audio()
                elif self.path=="/api/audio/devices":data=get_devices()
                elif self.path=="/api/config":data=get_config()
                elif self.path=="/api/llm/routes" and get_llm_routes:data=get_llm_routes()
                elif self.path=="/api/wifi":data={"networks":wifi_scan()}
                elif self.path.startswith("/api/camera.jpg"):
                    body=get_camera()
                    if body is None:return self.send(503,b"Camera frame unavailable","text/plain")
                    return self.send(200,body,"image/jpeg")
                elif self.path=="/api/logs/tail":
                    try:
                        with open(log_file,"rb") as f:
                            f.seek(0,2); size=f.tell(); f.seek(max(0,size-65536)); body=f.read()
                    except OSError as e:body=f"Log unavailable: {e}\n".encode()
                    return self.send(200,body,"text/plain; charset=utf-8")
                elif self.path=="/api/sessions":
                    data={"sessions":[p.name for p in sorted(log_dir.glob("????-??-??-*.log"),key=_session_sort_key,reverse=True)]}
                elif self.path.startswith("/api/session?"):
                    name=parse_qs(urlparse(self.path).query).get("name",[""])[0]
                    candidate=log_dir/name
                    if not name or Path(name).name!=name or not candidate.is_file():return self.send(404,b'{"error":"session not found"}')
                    return self.send(200,candidate.read_bytes(),"text/plain; charset=utf-8",name)
                elif self.path=="/api/logs":
                    try:
                        with open(log_file,"rb") as f:body=f.read()[-2_000_000:]
                    except OSError as e:body=f"Log unavailable: {e}\n".encode()
                    return self.send(200,body,"text/plain; charset=utf-8","b2-diagnostics.log")
                else:return self.send(404,b'{"error":"not found"}')
                self.send(200,json.dumps(data).encode())
            except Exception as e:self.send(500,json.dumps({"error":str(e)}).encode())
        def do_POST(self):
            if not self.allowed():return
            try:
                data=self.payload()
                if self.path=="/api/chat":result={"reply":on_message(str(data.get("message",""))[:500])}
                elif self.path=="/api/wifi":result=wifi_connect(str(data.get("ssid",""))[:128],str(data.get("password",""))[:256])
                elif self.path=="/api/audio":result=set_audio(data.get("volume",65),data.get("automatic",True))
                elif self.path=="/api/config":result=set_config(data.get("settings",{}))
                elif self.path=="/api/llm/routes" and set_llm_routes:result=set_llm_routes(data)
                else:return self.send(404,b'{"error":"not found"}')
                self.send(200,json.dumps(result).encode())
            except Exception as e:self.send(400,json.dumps({"error":str(e)}).encode())
        def log_message(self,format,*args):return
    server=ThreadingHTTPServer((host,port),Handler); threading.Thread(target=server.serve_forever,daemon=True).start(); print(f"Web dashboard listening on {host}:{port}."); return server
