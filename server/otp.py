"""Принимает коды входа от сервера и печатает их в лог владельцу."""
import hashlib, hmac, json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SECRET, seen = os.environ["OTP_SECRET"].encode(), {}
assert SECRET


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, **body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.path != "/v1/otp/deliveries" or not 0 < size <= 65536:
            return self.reply(400, accepted=False, error_code="BAD_REQUEST", retryable=False)
        raw, ts = self.rfile.read(size), self.headers.get("X-Telesrv-Timestamp", "")
        want = "sha256=" + hmac.new(SECRET, ts.encode() + b"." + raw, hashlib.sha256).hexdigest()
        if not ts.isdigit() or abs(time.time() - int(ts)) > 300 or \
                not hmac.compare_digest(want.encode(), self.headers.get("X-Telesrv-Signature", "").encode()):
            return self.reply(401, accepted=False, error_code="SIGNATURE_INVALID", retryable=False)
        d = json.loads(raw)
        if d["delivery_id"] not in seen:
            seen[d["delivery_id"]] = 1
            print(f"КОД ВХОДА  {d['recipient']}  ->  {d['code']}  (действует {d['expires_in']} с)", flush=True)
        self.reply(200, accepted=True, message_id=d["delivery_id"])

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 2800), Handler).serve_forever()
